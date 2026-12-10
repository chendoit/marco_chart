# -*- coding: utf-8 -*-
"""任務 d2-spot：三大法人現貨買賣超、外資持股、台積電外資買賣與持股。

用法：
  python fetch.py                    抓全部（已快取者略過）→ 重建 CSV → 抽樣核對
  python fetch.py --start 2020-01-01 只抓指定起日之後
  python fetch.py --build-only       只用 raw/ 快取重建 CSV
  python fetch.py --verify-only      只做抽樣核對（會對 TWSE T86 發請求，每筆約 30 秒）
  python fetch.py --no-cat           不抓 TWSE 產業彙總持股表（MI_QFIIS_cat）

限流處理：
  - 不自動跟隨 307；307／3xx／403／429 或安全頁 HTML 一律視為 Blocked。
  - Blocked 時該 host 冷卻（5 分鐘起跳，逐次加長），不扣該筆的重試次數。
  - 連續封鎖超過 MAX_STREAK 次就結束本輪（已快取資料保留，之後可續跑）。
  - 每個 host 的請求間隔從上一筆完成時算起，INTERVAL 加抖動。
  - 每次請求寫入 raw/_requests.jsonl。
"""
import argparse
import csv
import gzip
import json
import os
import random
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
REQ_LOG = os.path.join(RAW, "_requests.jsonl")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
TWSE_REF = "https://www.twse.com.tw/"
TPEX_REF = "https://www.tpex.org.tw/"
FM_REF = "https://finmindtrade.com/"
TWSE_INST_START = date(2004, 3, 31)   # BFI82U 最早可查日（來源回應：093/03/31）
TSMC_PRICE_START = (1994, 9)          # 2330 上市月份起算
TODAY = date.today()
TIMEOUT = 120

INTERVAL = {"www.twse.com.tw": 6.0, "www.tpex.org.tw": 6.0, "api.finmindtrade.com": 2.0}
COOLDOWNS = [300, 900, 1800, 3600]    # 第 N 次連續封鎖的冷卻秒數
MAX_STREAK = 4                        # 連續封鎖超過此數就結束本輪
OK_RESET = 20                         # 連續成功這麼多筆才把封鎖次數歸零
RETRY_GAP = [10, 60, 300]             # 非封鎖類錯誤的退避秒數
MAX_ATTEMPTS = 3
BLOCK_STATUS = (301, 302, 303, 307, 308, 403, 429)
SEC_MARK = "安全性考量".encode("utf-8")  # TWSE 安全頁的特徵字串

URL = {
    "twse_bfi": "https://www.twse.com.tw/rwd/zh/fund/BFI82U?dayDate={ymd}&type=day&response=json",
    "twse_qfii": "https://www.twse.com.tw/rwd/zh/fund/MI_QFIIS?date={ymd}&response=json&selectType=ALLBUT0999",
    "twse_cat": "https://www.twse.com.tw/rwd/zh/fund/MI_QFIIS_cat?date={ymd}&response=json",
    "twse_t86": "https://www.twse.com.tw/rwd/zh/fund/T86?date={ymd}&selectType=ALL&response=json",
    "twse_stockday": "https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY?date={ymd}&stockNo=2330&response=json",
    "tpex_sum": "https://www.tpex.org.tw/www/zh-tw/insti/summary?date={slash}&response=json",
    "tpex_qfii": "https://www.tpex.org.tw/www/zh-tw/insti/qfii?date={slash}&response=json",
    "fm_inst": "https://api.finmindtrade.com/api/v4/data?dataset=TaiwanStockInstitutionalInvestorsBuySell&data_id=2330&start_date=2004-01-01",
    "fm_sh": "https://api.finmindtrade.com/api/v4/data?dataset=TaiwanStockShareholding&data_id=2330&start_date=2004-01-01",
    "fm_total": "https://api.finmindtrade.com/api/v4/data?dataset=TaiwanStockTotalInstitutionalInvestors&start_date=2004-01-01",
}
TWSE_HOST = urlparse(URL["twse_bfi"]).netloc

LOCK = threading.Lock()
STOP = threading.Event()
STATE = {}        # host -> 節奏與封鎖狀態
FAILURES = []     # (kind, key, reason)


# ---------- HTTP、限流、紀錄 ----------

class NoRedirect(HTTPRedirectHandler):
    """不跟隨轉址：3xx 會以 HTTPError 回傳，才能看見 307 而不是默默跟過去。"""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = build_opener(NoRedirect)


class Blocked(Exception):
    pass


def host_state(host):
    with LOCK:
        return STATE.setdefault(host, {"last_done": 0.0, "blocked_until": 0.0,
                                       "streak": 0, "ok_since": 0})


def log_req(**kw):
    kw["t"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    os.makedirs(RAW, exist_ok=True)
    line = json.dumps(kw, ensure_ascii=False) + "\n"
    with LOCK:
        with open(REQ_LOG, "a", encoding="utf-8") as f:
            f.write(line)


def http_get(url, referer, kind, key, attempt):
    host = urlparse(url).netloc
    st = host_state(host)
    gap = INTERVAL.get(host, 6.0) * random.uniform(0.7, 1.3)
    # 從「上一筆完成」起算間隔，且不早於冷卻結束時間
    wait = max(st["blocked_until"], st["last_done"] + gap) - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    req = Request(url, headers={"User-Agent": UA, "Referer": referer,
                                "Accept": "application/json, text/plain, */*"})
    status, raw = 0, b""
    t1 = time.monotonic()
    try:
        try:
            with OPENER.open(req, timeout=TIMEOUT) as r:
                status, raw = r.status, r.read()
        except HTTPError as e:
            status = e.code
            try:
                raw = e.read()
            except Exception:
                raw = b""
        return status, raw
    finally:
        now = time.monotonic()
        st["last_done"] = now
        log_req(host=host, kind=kind, key=key, attempt=attempt, status=status,
                bytes=len(raw), sec=round(now - t1, 2))


def classify(status, raw):
    if status in BLOCK_STATUS or SEC_MARK in raw[:3000]:
        return "blocked"
    if status != 200:
        return "http%d" % status
    return "ok"


def on_block(host):
    st = host_state(host)
    with LOCK:
        st["ok_since"] = 0
        st["streak"] += 1
        n = st["streak"]
        if n > MAX_STREAK:
            STOP.set()
        wait = COOLDOWNS[min(n - 1, len(COOLDOWNS) - 1)] * random.uniform(1.0, 1.25)
        st["blocked_until"] = time.monotonic() + wait
    if STOP.is_set():
        print("[%s] 連續封鎖 %d 次，結束本輪（已快取資料保留，可續跑）" % (host, n), flush=True)
    else:
        print("[%s] BLOCKED streak=%d cooldown=%.0fs" % (host, n, wait), flush=True)


def on_ok(host):
    st = host_state(host)
    with LOCK:
        st["ok_since"] += 1
        if st["ok_since"] >= OK_RESET:
            st["streak"] = 0


def write_cache(path, raw):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with gzip.open(tmp, "wb") as f:
        f.write(raw)
    os.replace(tmp, path)


def read_cache(path):
    with gzip.open(path, "rb") as f:
        return f.read()


def _json(raw):
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return None


def v_twse(raw):
    j = _json(raw)
    if not isinstance(j, dict):
        return "bad", None
    stat = str(j.get("stat", ""))
    if stat == "OK":
        return ("ok" if j.get("data") else "empty"), j
    if "沒有符合條件" in stat:          # 假日或無資料
        return "empty", j
    return "bad", j


def v_tpex(raw):
    j = _json(raw)
    if not isinstance(j, dict) or "tables" not in j:
        return "bad", None
    tables = j.get("tables") or []
    rows = tables[0].get("data") if tables else None
    return ("ok" if rows else "empty"), j


def v_finmind(raw):
    j = _json(raw)
    if not isinstance(j, dict) or j.get("msg") != "success":
        return "bad", None
    return ("ok" if j.get("data") else "empty"), j


VALID = {"twse_bfi": v_twse, "twse_qfii": v_twse, "twse_cat": v_twse,
         "twse_t86": v_twse, "twse_stockday": v_twse,
         "tpex_sum": v_tpex, "tpex_qfii": v_tpex, "finmind": v_finmind}


def get_raw(kind, key, url, referer, validate, cache_ok=True, cache_empty=True):
    """回傳 (verdict, obj)，verdict ∈ ok / empty / fail。

    cache_ok / cache_empty 控制是否寫快取：近期資料可能尚未公布，
    空回應不應被永久記成非交易日；當月 STOCK_DAY 的 ok 也可能是部分資料。
    """
    path = os.path.join(RAW, kind, key + ".json.gz")
    if os.path.exists(path):
        return validate(read_cache(path))
    host = urlparse(url).netloc
    attempts = 0
    last = ""
    while not STOP.is_set():
        try:
            status, raw = http_get(url, referer, kind, key, attempts + 1)
            cls = classify(status, raw)
            if cls == "blocked":
                on_block(host)
                last = "blocked %s" % status
                continue                      # 封鎖不扣次數，冷卻後同一筆再試
            if cls != "ok":
                last = cls
                attempts += 1
            else:
                verdict, obj = validate(raw)
                if verdict in ("ok", "empty"):
                    if (verdict == "ok" and cache_ok) or (verdict == "empty" and cache_empty):
                        write_cache(path, raw)
                    on_ok(host)
                    return verdict, obj
                last = "bad content: %r" % raw[:120]
                attempts += 1
        except Exception as e:
            last = repr(e)[:200]
            attempts += 1
        if attempts >= MAX_ATTEMPTS:
            break
        if attempts:
            time.sleep(RETRY_GAP[min(attempts - 1, len(RETRY_GAP) - 1)])
    FAILURES.append((kind, key, last if not STOP.is_set() else "stopped: " + last))
    return "fail", None


def load(kind, key):
    path = os.path.join(RAW, kind, key + ".json.gz")
    if not os.path.exists(path):
        return "missing", None
    return VALID[kind](read_cache(path))


def keys_in(kind):
    d = os.path.join(RAW, kind)
    if not os.path.isdir(d):
        return []
    return sorted(f[:-8] for f in os.listdir(d) if f.endswith(".json.gz"))


# ---------- 工具 ----------

def ymd(d):
    return d.strftime("%Y%m%d")


def slash(d):
    return d.strftime("%Y/%m/%d")


def iso_of(key):
    return "%s-%s-%s" % (key[:4], key[4:6], key[6:8])


def roc_to_iso(s):
    y, m, d = s.split("/")
    return "%04d-%02d-%02d" % (int(y) + 1911, int(m), int(d))


def clean(s):
    return str(s).replace("　", " ").strip()


def num(s):
    t = str(s).replace(",", "").replace("　", "").strip()
    return int(t)


def idx(fields, sub):
    hits = [i for i, f in enumerate(fields) if sub in f]
    if not hits:
        raise KeyError("欄位找不到: %s in %s" % (sub, fields))
    return hits[0]


def weekdays(start, end):
    d = start
    while d <= end:
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


def is_settled(d):
    """距今超過 3 天的資料視為已公布完成，空回應可以快取。"""
    return d <= TODAY - timedelta(days=3)


# ---------- 抓取 ----------

def task_bfi(d):
    k = ymd(d)
    try:
        st, _ = get_raw("twse_bfi", k, URL["twse_bfi"].format(ymd=k), TWSE_REF, v_twse,
                        cache_ok=True, cache_empty=is_settled(d))
    except Exception as e:
        FAILURES.append(("twse_bfi", k, repr(e)[:300]))
        st = "fail"
    return d, st


def task_daily(kind, d):
    k = ymd(d)
    ref = TPEX_REF if kind.startswith("tpex") else TWSE_REF
    try:
        st, _ = get_raw(kind, k, URL[kind].format(ymd=k, slash=slash(d)), ref, VALID[kind],
                        cache_ok=True, cache_empty=is_settled(d))
    except Exception as e:
        FAILURES.append((kind, k, repr(e)[:300]))
        st = "fail"
    return kind, d, st


def task_month(y, m):
    k = "%04d%02d" % (y, m)
    settled = (y, m) < (TODAY.year, TODAY.month)
    try:
        # 當月檔每次執行前已被刪除並重抓（見 fetch 階段 C），寫入快取供建 CSV 讀取
        st, _ = get_raw("twse_stockday", k, URL["twse_stockday"].format(ymd=k + "01"),
                        TWSE_REF, v_twse, cache_ok=True, cache_empty=settled)
    except Exception as e:
        FAILURES.append(("twse_stockday", k, repr(e)[:300]))
        st = "fail"
    return k, st


def task_fm(name):
    try:
        st, _ = get_raw("finmind", name, URL[name], FM_REF, v_finmind)
    except Exception as e:
        FAILURES.append(("finmind", name, repr(e)[:300]))
        st = "fail"
    return name, st


def run_pool(fn, args_list, host_of, label):
    """每個 host 一條單線程佇列，不同 host 之間並行。"""
    execs = {}
    futs = []
    for args in args_list:
        h = host_of(args)
        if h not in execs:
            execs[h] = ThreadPoolExecutor(1)
        futs.append(execs[h].submit(fn, *args))
    counts, results = {}, []
    t0 = time.time()
    for n, f in enumerate(as_completed(futs), 1):
        r = f.result()
        results.append(r)
        counts[r[-1]] = counts.get(r[-1], 0) + 1
        if n % 50 == 0 or n == len(futs):
            print("[%s] %d/%d %s 耗時=%.0fs" % (label, n, len(futs), counts, time.time() - t0),
                  flush=True)
    for e in execs.values():
        e.shutdown(wait=True)
    return results


def write_failures():
    path = os.path.join(HERE, "fetch_failures.txt")
    if FAILURES:
        with open(path, "w", encoding="utf-8") as f:
            for kind, key, reason in FAILURES:
                f.write("%s\t%s\t%s\n" % (kind, key, reason))
        print("失敗 %d 筆，已寫入 fetch_failures.txt" % len(FAILURES), flush=True)
    elif os.path.exists(path):
        os.remove(path)


def fetch(start, end, with_cat):
    days = list(weekdays(start, end))
    print("階段 A：BFI82U 逐週一至週五 %d 天" % len(days), flush=True)
    res = run_pool(task_bfi, [(d,) for d in days], lambda a: TWSE_HOST, "A")
    trading = sorted(d for d, st in res if st == "ok")
    print("交易日（BFI82U 有資料）：%d 天" % len(trading), flush=True)
    if STOP.is_set():
        return

    kinds = ["tpex_sum", "twse_qfii", "tpex_qfii"] + (["twse_cat"] if with_cat else [])
    print("階段 B：每個交易日抓 %s（上櫃與上市兩條佇列並行）" % kinds, flush=True)
    run_pool(task_daily, [(k, d) for d in trading for k in kinds],
             lambda a: urlparse(URL[a[0]]).netloc, "B")
    if STOP.is_set():
        return

    print("階段 C：台積電（2330）月收盤價 STOCK_DAY", flush=True)
    cur = os.path.join(RAW, "twse_stockday", "%04d%02d.json.gz" % (TODAY.year, TODAY.month))
    if os.path.exists(cur):
        os.remove(cur)   # 當月收盤價每次重抓
    months = []
    y, m = max(TSMC_PRICE_START, (start.year, start.month))
    while (y, m) <= (end.year, end.month):
        months.append((y, m))
        m += 1
        if m > 12:
            y, m = y + 1, 1
    run_pool(task_month, months, lambda a: TWSE_HOST, "C")
    if STOP.is_set():
        return

    print("階段 D：FinMind 2330 三大法人買賣、持股；全市場三大法人合計（第三方，供核對）", flush=True)
    shutil.rmtree(os.path.join(RAW, "finmind"), ignore_errors=True)   # FinMind 每次重抓
    run_pool(task_fm, [(n,) for n in ("fm_inst", "fm_sh", "fm_total")],
             lambda a: urlparse(URL[a[0]]).netloc, "D")


# ---------- 建 CSV ----------

def trading_keys():
    out = []
    for k in keys_in("twse_bfi"):
        st, _ = load("twse_bfi", k)
        if st == "ok":
            out.append(k)
    return out


def build():
    summary = {}
    tk = trading_keys()
    tk_set = set(tk)

    # 1) 三大法人買賣金額
    inst = []
    for k in keys_in("twse_bfi"):
        st, obj = load("twse_bfi", k)
        if st != "ok":
            continue
        for r in obj["data"]:
            inst.append((iso_of(k), "上市", clean(r[0]), num(r[1]), num(r[2]), num(r[3])))
    tpex_empty_on_trading = []
    for k in keys_in("tpex_sum"):
        st, obj = load("tpex_sum", k)
        if st != "ok":
            if k in tk_set:
                tpex_empty_on_trading.append(iso_of(k))
            continue
        for r in obj["tables"][0]["data"]:
            inst.append((iso_of(k), "上櫃", clean(r[0]), num(r[1]), num(r[2]), num(r[3])))
    market_order = {"上市": 0, "上櫃": 1}
    inst.sort(key=lambda x: (x[0], market_order[x[1]]))
    seen = set()
    for x in inst:
        key = (x[0], x[1], x[2])
        assert key not in seen, "重複主鍵 %s" % (key,)
        seen.add(key)
    mismatch = [(x[0], x[1], x[2]) for x in inst if x[3] - x[4] != x[5]]
    with open(os.path.join(HERE, "institutional_spot.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "market", "institution", "buy_value", "sell_value", "net_value"])
        for x in inst:
            w.writerow([x[0], x[1], x[2], x[3], x[4], x[5]])

    name_hist = {}
    for d_, mk, name, *_ in inst:
        name_hist.setdefault(mk, {}).setdefault(d_, set()).add(name)
    changes = {}
    for mk, by_date in name_hist.items():
        prev = None
        ch = []
        for d_ in sorted(by_date):
            cur = by_date[d_]
            if prev is not None and cur != prev:
                ch.append({"date": d_, "added": sorted(cur - prev), "removed": sorted(prev - cur)})
            prev = cur
        changes[mk] = ch
    summary["institutional_spot"] = {
        "rows": len(inst), "net_mismatch": len(mismatch), "mismatch_sample": mismatch[:10],
        "tpex_empty_on_trading_day": tpex_empty_on_trading,
        "name_changes": changes,
        "names_by_market_first_last": {
            mk: {n: [min(dd for dd, s in by_date.items() if n in s),
                     max(dd for dd, s in by_date.items() if n in s)]
                 for n in sorted({n for s in by_date.values() for n in s})}
            for mk, by_date in name_hist.items()},
    }

    # 2) 外資持股（上市 MI_QFIIS 逐股加總；上櫃 TPEx qfii 逐股加總）
    hold_rows = []
    tsmc_hold = {}
    tw_cat_rows = []
    for k in tk:
        st, obj = load("twse_qfii", k)
        if st == "ok":
            f = obj["fields"]
            ic, ii, ih, ir = idx(f, "證券代號"), idx(f, "發行股數"), idx(f, "持有股數"), idx(f, "持股比率")
            hold = iss = n = 0
            for r in obj["data"]:
                h, i = num(r[ih]), num(r[ii])
                hold += h
                iss += i
                n += 1
                if r[ic].strip() == "2330":
                    tsmc_hold[iso_of(k)] = (h, str(r[ir]).strip())
            hold_rows.append((iso_of(k), "上市", hold, iss, n))
        st, obj = load("twse_cat", k)
        if st == "ok":
            f = obj["fields"]
            ii, ih = idx(f, "總發行股數"), idx(f, "持有總股數")
            rows = [r for r in obj["data"] if "合計" not in r[0]]
            tw_cat_rows.append((iso_of(k), sum(num(r[ih]) for r in rows),
                                sum(num(r[ii]) for r in rows), len(rows)))
    for k in keys_in("tpex_qfii"):
        st, obj = load("tpex_qfii", k)
        if st != "ok":
            continue
        f = obj["tables"][0]["fields"]
        ii, ih = idx(f, "發行股數"), idx(f, "持有股數")
        rows = obj["tables"][0]["data"]
        hold = sum(num(r[ih]) for r in rows)
        iss = sum(num(r[ii]) for r in rows)
        hold_rows.append((iso_of(k), "上櫃", hold, iss, len(rows)))
    hold_rows.sort(key=lambda x: (x[0], market_order[x[1]]))
    with open(os.path.join(HERE, "foreign_holdings.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "market", "foreign_holding_value", "foreign_holding_ratio",
                    "foreign_holding_shares", "foreign_issued_shares", "n_securities"])
        for d_, mk, hold, iss, n in hold_rows:
            ratio = "%.6f" % (hold / iss * 100) if iss else ""
            w.writerow([d_, mk, "", ratio, hold, iss, n])
    if tw_cat_rows:
        with open(os.path.join(HERE, "foreign_holdings_twse_by_industry.csv"), "w",
                  encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["date", "market", "foreign_holding_shares", "foreign_issued_shares",
                        "foreign_holding_ratio", "n_industries"])
            for d_, hold, iss, n in tw_cat_rows:
                w.writerow([d_, "上市", hold, iss, "%.6f" % (hold / iss * 100), n])

    # 3) 台積電
    fm_inst = {}
    st, obj = load("finmind", "fm_inst")
    if st == "ok":
        for r in obj["data"]:
            if r["name"] == "Foreign_Investor":
                fm_inst[r["date"]] = (r["buy"], r["sell"])
    close = {}
    for k in keys_in("twse_stockday"):
        st, obj = load("twse_stockday", k)
        if st != "ok":
            continue
        f = obj["fields"]
        ic, icl = idx(f, "日期"), idx(f, "收盤價")
        for r in obj["data"]:
            close[roc_to_iso(r[ic].strip())] = r[icl].replace(",", "").strip()
    tk_iso = {iso_of(k) for k in tk}
    dates = sorted(d_ for d_ in (set(tsmc_hold) | set(fm_inst) | set(close)) if d_ in tk_iso)
    with open(os.path.join(HERE, "foreign_tsmc.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "foreign_buy_shares", "foreign_sell_shares", "foreign_net_shares",
                    "foreign_holding_shares", "foreign_holding_ratio", "close"])
        for d_ in dates:
            b, s_ = fm_inst.get(d_, ("", ""))
            net = (b - s_) if b != "" else ""
            h, ratio = tsmc_hold.get(d_, ("", ""))
            w.writerow([d_, b, s_, net, h, ratio, close.get(d_, "")])
    summary["foreign_tsmc"] = {"fm_inst_days": len(fm_inst), "holding_days": len(tsmc_hold),
                               "close_days": len(close)}
    summary["foreign_holdings"] = {
        "twse_rows": sum(1 for x in hold_rows if x[1] == "上市"),
        "tpex_rows": sum(1 for x in hold_rows if x[1] == "上櫃"),
        "twse_cat_days": len(tw_cat_rows),
    }
    with open(os.path.join(HERE, "build_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    print("CSV 已重建。institutional_spot 列數 %d；net 不符 %d 列" % (len(inst), len(mismatch)),
          flush=True)


# ---------- 抽樣核對 ----------

def verify():
    tk = trading_keys()
    tw_ok = [k for k in tk if load("twse_qfii", k)[0] == "ok"]
    if not tw_ok:
        print("無可核對的交易日，略過 verify", flush=True)
        return
    latest = tw_ok[-1]
    rnd = random.Random(20261105)
    t86_start = "20120502"  # T86 最早可查日（來源回應：101/05/02）
    flow_pool = [k for k in tw_ok[:-1] if k >= t86_start]
    old_pool = [k for k in tw_ok if k < t86_start]
    sample = [(k, True) for k in rnd.sample(flow_pool, min(3, len(flow_pool)))]
    if latest >= t86_start:
        sample.append((latest, True))
    else:
        old_pool.append(latest)
    if old_pool:
        sample.append((rnd.choice(old_pool), False))

    _, fi = load("finmind", "fm_inst")
    _, fs = load("finmind", "fm_sh")
    _, ft = load("finmind", "fm_total")
    fm_inst = ({r["date"]: (r["buy"], r["sell"]) for r in fi["data"] if r["name"] == "Foreign_Investor"}
               if fi else {})
    fm_sh = {r["date"]: r["ForeignInvestmentShares"] for r in fs["data"]} if fs else {}
    fm_tot = {r["date"]: (r["buy"], r["sell"]) for r in ft["data"] if r["name"] == "total"} if ft else {}

    out = []
    for k, flows in sample:
        d_ = iso_of(k)
        item = {"date": d_}
        if flows:
            st, t86 = get_raw("twse_t86", k, URL["twse_t86"].format(ymd=k), TWSE_REF, v_twse)
            if st == "ok":
                r = [x for x in t86["data"] if x[0].strip() == "2330"][0]
                item["official_T86_2330_foreign_buy_sell_net"] = [num(r[2]), num(r[3]), num(r[4])]
            item["finmind_2330_foreign_buy_sell"] = list(fm_inst.get(d_, ()))
        _, qf = load("twse_qfii", k)
        f = qf["fields"]
        ic, ih, ir = idx(f, "證券代號"), idx(f, "持有股數"), idx(f, "持股比率")
        for r in qf["data"]:
            if r[ic].strip() == "2330":
                item["official_MI_QFIIS_2330_holding_shares_ratio"] = [num(r[ih]), r[ir]]
        item["finmind_2330_holding_shares"] = fm_sh.get(d_)
        _, bfi = load("twse_bfi", k)
        tot = [r for r in bfi["data"] if r[0].strip() == "合計"][0]
        item["official_TWSE_BFI_total_buy_sell"] = [num(tot[1]), num(tot[2])]
        item["finmind_total_buy_sell"] = list(fm_tot.get(d_, ()))
        out.append(item)
        print(json.dumps(item, ensure_ascii=False), flush=True)
    with open(os.path.join(HERE, "verify.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default=TWSE_INST_START.isoformat())
    ap.add_argument("--end", default=TODAY.isoformat())
    ap.add_argument("--no-cat", action="store_true")
    ap.add_argument("--build-only", action="store_true")
    ap.add_argument("--verify-only", action="store_true")
    ap.add_argument("--skip-verify", action="store_true")
    a = ap.parse_args()
    start, end = date.fromisoformat(a.start), date.fromisoformat(a.end)
    os.makedirs(RAW, exist_ok=True)
    if a.verify_only:
        verify()
        return
    try:
        if not a.build_only:
            fetch(start, end, with_cat=not a.no_cat)
    finally:
        write_failures()
    build()
    if not a.build_only and not a.skip_verify and not STOP.is_set():
        verify()


if __name__ == "__main__":
    main()
