# -*- coding: utf-8 -*-
"""d1-futures：三大法人台指期貨未平倉 + 全市場未平倉 抓取程式（可重跑、可增量）。

來源
- 三大法人（TAIFEX 官方 CSV，futContractsDateDown）：官方只提供最近三年（起日 = 今日往前推三年）。
- 三大法人（FinMind TaiwanFuturesInstitutionalInvestors，第三方）：補 TAIFEX 視窗之前的日期（TX 自 2018-06-05 起）。
- 全市場未平倉（TAIFEX 期貨每日交易行情，futDataDown）：已結束年度用年度 zip（1998 起），當年度用逐月 CSV。

用法
    venv\\Scripts\\python.exe -I fetch.py [--start YYYY-MM-DD]
    （預設 --start 1998-01-01，抓到來源能提供的最早日期）
"""
import argparse
import csv
import datetime as dt
import io
import json
import os
import sys
import time
import calendar
import zipfile
import urllib.parse
import urllib.request
import http.cookiejar

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
os.makedirs(RAW, exist_ok=True)

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
TAIFEX = "https://www.taifex.com.tw/cht/3/"
FINMIND = "https://api.finmindtrade.com/api/v4/data"
FINMIND_INST_START = dt.date(2018, 6, 5)  # FinMind TX 三大法人資料最早日期（實測）
SLEEP_SEC = 1.0  # 請求間隔，避免爆量

# (中文商品名稱, 三大法人頁代碼 commodityId, 每日行情代碼 commodity_id, FinMind data_id)
CONTRACTS = [
    ("臺股期貨", "TXF", "TX", "TX"),
    ("小型臺指期貨", "MXF", "MTX", "MTX"),
    ("微型臺指期貨", "TMF", "TMF", "TMF"),
]
CONTRACT_NAME_BY_DAILY_CODE = {c[2]: c[0] for c in CONTRACTS}
CONTRACT_CODE_BY_NAME = {c[0]: c[2] for c in CONTRACTS}
CONTRACT_ORDER = {c[0]: i for i, c in enumerate(CONTRACTS)}
INST_ORDER = {"自營商": 0, "投信": 1, "外資及陸資": 2}
# FinMind 分類名稱 -> 統一用 TAIFEX 官方分類名稱（僅改名，不改數值）
FINMIND_INST_MAP = {"自營商": "自營商", "投信": "投信", "外資": "外資及陸資", "外資及陸資": "外資及陸資"}

_jar = http.cookiejar.CookieJar()
_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_jar))
_last_req = [0.0]


def log(msg):
    print(f"[{dt.datetime.now():%H:%M:%S}] {msg}", flush=True)


def _throttle():
    wait = SLEEP_SEC - (time.time() - _last_req[0])
    if wait > 0:
        time.sleep(wait)
    _last_req[0] = time.time()


def http_request(url, data=None, referer=None, tries=3, timeout=180):
    last_err = None
    for i in range(tries):
        _throttle()
        body = urllib.parse.urlencode(data).encode("utf-8") if data is not None else None
        req = urllib.request.Request(url, data=body, headers={
            "User-Agent": UA,
            "Referer": referer or (TAIFEX + "futContractsDate"),
        })
        try:
            with _opener.open(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last_err = e
            log(f"  請求失敗（第 {i + 1} 次）{url}: {e}")
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"請求最終失敗: {url}: {last_err}")


def fmt_slash(d):
    return d.strftime("%Y/%m/%d")


def to_num(s):
    """來源數字字串 -> int；'-' 或空白回傳 None（不插補）。"""
    if s is None:
        return None
    s = s.strip().replace(",", "")
    if s in ("", "-"):
        return None
    return int(float(s))


def decode_taifex(b):
    """TAIFEX CSV 為 MS950/Big5。"""
    return b.decode("cp950")


def check_is_csv(b, url):
    head = b.lstrip()[:20]
    if head.startswith(b"<") or b"alert(" in b[:400]:
        snippet = b[:300].decode("cp950", errors="replace")
        raise RuntimeError(f"來源回傳非 CSV（{url}）: {snippet!r}")


# ---------------------------------------------------------------- 三大法人（TAIFEX）

INST_HEADER = {
    "日期": "date", "商品名稱": "contract", "身份別": "institution",
    "多方交易口數": "long_trade", "多方交易契約金額(千元)": "long_trade_value",
    "空方交易口數": "short_trade", "空方交易契約金額(千元)": "short_trade_value",
    "多空交易口數淨額": "net_trade", "多空交易契約金額淨額(千元)": "net_trade_value",
    "多方未平倉口數": "long_oi", "多方未平倉契約金額(千元)": "long_oi_value",
    "空方未平倉口數": "short_oi", "空方未平倉契約金額(千元)": "short_oi_value",
    "多空未平倉口數淨額": "net_oi", "多空未平倉契約金額淨額(千元)": "net_oi_value",
}


def fetch_taifex_inst(start, end):
    """回傳 list of dict（TAIFEX 來源，source='TAIFEX'）。start/end 必須落在官方視窗內。"""
    rows = []
    for cname, code, _, _ in CONTRACTS:
        b = http_request(
            TAIFEX + "futContractsDateDown",
            data={"queryStartDate": fmt_slash(start), "queryEndDate": fmt_slash(end), "commodityId": code},
            referer=TAIFEX + "futContractsDateView",
        )
        check_is_csv(b, f"futContractsDateDown {code}")
        tag = f"{start:%Y%m%d}_{end:%Y%m%d}"
        with open(os.path.join(RAW, f"taifex_inst_{code}_{tag}.csv"), "wb") as f:
            f.write(b)
        text = decode_taifex(b)
        reader = csv.DictReader(io.StringIO(text))
        n = 0
        for raw in reader:
            r = {k.strip(): (v or "") for k, v in raw.items() if k}
            if r.get("商品名稱", "").strip() != cname:
                raise RuntimeError(f"商品名稱不符：{code} 回傳 {r.get('商品名稱')}")
            d = dt.datetime.strptime(r["日期"].strip(), "%Y/%m/%d").date()
            rec = {"date": d.isoformat(), "contract": cname, "institution": r["身份別"].strip(),
                   "source": "TAIFEX"}
            for hk, field in INST_HEADER.items():
                if field in ("date", "contract", "institution"):
                    continue
                if hk not in r:
                    raise RuntimeError(f"TAIFEX 欄位缺少 {hk}（{code}）")
                rec[field] = to_num(r[hk])
            rows.append(rec)
            n += 1
        log(f"  TAIFEX 三大法人 {code}（{cname}）{start}~{end}：{n} 列")
    return rows


# ---------------------------------------------------------------- 三大法人（FinMind，視窗之前）

def fetch_finmind_inst(start, end):
    """回傳 list of dict（FinMind 來源，source='FinMind'）。淨額由 long-short 計算（FinMind 無淨額欄位）。"""
    rows = []
    for cname, _, _, fid in CONTRACTS:
        qs = urllib.parse.urlencode({
            "dataset": "TaiwanFuturesInstitutionalInvestors", "data_id": fid,
            "start_date": start.isoformat(), "end_date": end.isoformat(),
        })
        b = http_request(f"{FINMIND}?{qs}", referer="https://finmindtrade.com/")
        with open(os.path.join(RAW, f"finmind_inst_{fid}_{start:%Y%m%d}_{end:%Y%m%d}.json"), "wb") as f:
            f.write(b)
        j = json.loads(b.decode("utf-8"))
        if j.get("status") != 200:
            raise RuntimeError(f"FinMind 回傳異常 {fid}: {j.get('msg')}")
        n = 0
        for r in j["data"]:
            d = dt.date.fromisoformat(r["date"])
            if d < start or d > end:
                continue
            src_name = r["institutional_investors"]
            if src_name not in FINMIND_INST_MAP:
                raise RuntimeError(f"FinMind 未知身份別：{src_name!r}")
            lo, so = r["long_open_interest_balance_volume"], r["short_open_interest_balance_volume"]
            la, sa = r["long_open_interest_balance_amount"], r["short_open_interest_balance_amount"]
            lt, st = r["long_deal_volume"], r["short_deal_volume"]
            lta, sta = r["long_deal_amount"], r["short_deal_amount"]
            rows.append({
                "date": d.isoformat(), "contract": cname,
                "institution": FINMIND_INST_MAP[src_name],
                "long_oi": lo, "short_oi": so, "net_oi": lo - so,
                "long_oi_value": la, "short_oi_value": sa, "net_oi_value": la - sa,
                "long_trade": lt, "short_trade": st, "net_trade": lt - st,
                "long_trade_value": lta, "short_trade_value": sta, "net_trade_value": lta - sta,
                "source": "FinMind",
            })
            n += 1
        log(f"  FinMind 三大法人 {fid}（{cname}）{start}~{end}：{n} 列")
    return rows


# ---------------------------------------------------------------- 全市場未平倉（TAIFEX 每日行情）

def fetch_daily_zip(year, today):
    path = os.path.join(RAW, f"taifex_daily_{year}.zip")
    if os.path.exists(path) and year < today.year:
        return path  # 已結束年度，快取
    b = http_request(TAIFEX + "futDataDown", data={"down_type": "2", "his_year": str(year)},
                     referer=TAIFEX + "dlFutDailyMarketView", timeout=300)
    if not b[:2] == b"PK":
        raise RuntimeError(f"年度 zip {year} 回傳非 zip：{b[:200]!r}")
    with open(path, "wb") as f:
        f.write(b)
    return path


def fetch_daily_month(code, first, last, today):
    path = os.path.join(RAW, f"taifex_daily_{code}_{first:%Y%m}.csv")
    if os.path.exists(path) and last < today:
        return path
    b = http_request(TAIFEX + "futDataDown",
                     data={"down_type": "1", "queryStartDate": fmt_slash(first),
                           "queryEndDate": fmt_slash(last), "commodity_id": code},
                     referer=TAIFEX + "dlFutDailyMarketView")
    check_is_csv(b, f"futDataDown {code} {first:%Y%m}")
    with open(path, "wb") as f:
        f.write(b)
    return path


DAILY_HEADER_NEEDED = ["交易日期", "契約", "到期月份(週別)", "成交量", "未沖銷契約數"]


def parse_daily_text(text, source_label, agg, has_session_info):
    reader = csv.DictReader(io.StringIO(text))
    fields = [h.strip() for h in (reader.fieldnames or [])]
    for h in DAILY_HEADER_NEEDED:
        if h not in fields:
            raise RuntimeError(f"{source_label} 缺欄位 {h}")
    has_session = "交易時段" in fields
    has_session_info["any"] = has_session_info.get("any", False) or has_session
    spread_agg = has_session_info.setdefault("spread", {})
    n = 0
    for raw in reader:
        r = {(k or "").strip(): (v or "") for k, v in raw.items()}
        code = r["契約"].strip()
        if code not in CONTRACT_NAME_BY_DAILY_CODE:
            continue
        d = dt.datetime.strptime(r["交易日期"].strip(), "%Y/%m/%d").date()
        month = r["到期月份(週別)"].strip()
        session = r.get("交易時段", "").strip() if has_session else "一般"
        if has_session and session not in ("一般", "盤後"):
            raise RuntimeError(f"未知交易時段 {session!r}（{source_label}）")
        oi = to_num(r["未沖銷契約數"])
        vol = to_num(r["成交量"])
        if "/" in month:
            # 價差組合（如 202610/202611）：來源不公布未沖銷，成交量另存，不計入單式契約加總
            sp = spread_agg.setdefault((d, code), {"reg_vol": 0, "ah_vol": 0, "has_ah": False})
            if session == "一般":
                sp["reg_vol"] += vol or 0
            else:
                sp["has_ah"] = True
                sp["ah_vol"] += vol or 0
            n += 1
            continue
        key = (d, code, month)
        rec = agg.setdefault(key, {"reg_oi": None, "reg_vol": None, "ah_vol": None,
                                   "reg_rows": 0, "ah_rows": 0})
        if session == "一般":
            rec["reg_rows"] += 1
            if rec["reg_rows"] > 1:
                raise RuntimeError(f"一般時段重複列 {key}（{source_label}）")
            rec["reg_oi"] = oi
            rec["reg_vol"] = vol
        else:
            rec["ah_rows"] += 1
            if rec["ah_rows"] > 1:
                raise RuntimeError(f"盤後時段重複列 {key}（{source_label}）")
            rec["ah_vol"] = vol
        n += 1
    return n


def build_market_oi(start, end, today):
    agg = {}
    info = {}
    years = range(start.year, end.year + 1)
    for y in years:
        if y < today.year:
            path = fetch_daily_zip(y, today)
            with zipfile.ZipFile(path) as z:
                names = [n for n in z.namelist() if n.lower().endswith(".csv")]
                if len(names) != 1:
                    raise RuntimeError(f"zip {y} 內 csv 數量異常：{names}")
                text = z.read(names[0]).decode("cp950")
            n = parse_daily_text(text, f"zip {y}", agg, info)
            log(f"  每日行情 {y} 年度 zip：目標商品 {n} 列")
        else:
            # 當年度：逐月抓（每次請求上限約一個月）
            for m in range(1, today.month + 1):
                first = dt.date(y, m, 1)
                last = dt.date(y, m, calendar.monthrange(y, m)[1])
                last = min(last, today)
                for _, _, code, _ in CONTRACTS:
                    path = fetch_daily_month(code, first, last, today)
                    with open(path, "rb") as f:
                        text = decode_taifex(f.read())
                    n = parse_daily_text(text, f"{code} {first:%Y%m}", agg, info)
                    if n:
                        log(f"  每日行情 {code} {first:%Y%m}：{n} 列")
    return agg, info


def write_market_outputs(agg, spread, start, end):
    """單式契約（各到期月/週別）逐月保留；合計 = 各月加總。價差組合另列，不計入 total_oi / total_volume。"""
    by_date = {}
    month_rows = []
    for (d, code, month), rec in agg.items():
        if d < start or d > end:
            continue
        name = CONTRACT_NAME_BY_DAILY_CODE[code]
        has_ah = rec["ah_rows"] > 0
        month_rows.append({
            "date": d.isoformat(), "contract": name, "delivery_month": month,
            "oi": rec["reg_oi"], "volume_regular": rec["reg_vol"],
            "volume_afterhours": rec["ah_vol"] if has_ah else None,
        })
        t = by_date.setdefault((d, name), {"total_oi": 0, "oi_null_months": 0, "vol_reg": 0,
                                           "vol_ah": 0, "has_ah": False, "months": 0})
        t["months"] += 1
        if rec["reg_oi"] is None:
            t["oi_null_months"] += 1
        else:
            t["total_oi"] += rec["reg_oi"]
        t["vol_reg"] += rec["reg_vol"] or 0
        if has_ah:
            t["has_ah"] = True
            t["vol_ah"] += rec["ah_vol"] or 0

    market_rows = []
    for (d, name), t in by_date.items():
        if d < start or d > end:
            continue
        sp = spread.get((d, CONTRACT_CODE_BY_NAME[name]))
        market_rows.append({
            "date": d.isoformat(), "contract": name,
            "total_oi": t["total_oi"],
            "total_volume": t["vol_reg"] + (t["vol_ah"] if t["has_ah"] else 0),
            "volume_regular": t["vol_reg"],
            "volume_afterhours": t["vol_ah"] if t["has_ah"] else None,
            "spread_volume_regular": sp["reg_vol"] if sp else None,
            "spread_volume_afterhours": (sp["ah_vol"] if sp["has_ah"] else None) if sp else None,
            "months": t["months"],
            "oi_null_months": t["oi_null_months"],
        })
    market_rows.sort(key=lambda r: (r["date"], CONTRACT_ORDER[r["contract"]]))
    month_rows.sort(key=lambda r: (r["date"], CONTRACT_ORDER[r["contract"]], r["delivery_month"]))
    return market_rows, month_rows


def write_csv(path, rows, fieldnames):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="raise")
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in fieldnames})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="1998-01-01", help="最早日期（預設 1998-01-01）")
    args = ap.parse_args()
    start = dt.date.fromisoformat(args.start)
    today = dt.date.today()
    window_start = today.replace(year=today.year - 3)  # TAIFEX 官方視窗起日（實測 2026-11-05 -> 2023-11-05）

    log(f"開始抓取：start={start} today={today} TAIFEX 視窗起日={window_start}")

    # 0. 建立 cookie（TAIFEX）
    http_request(TAIFEX + "futContractsDate", tries=3)

    # 1. 三大法人：TAIFEX 視窗內 + FinMind 視窗之前
    inst_rows = []
    taifex_start = max(start, window_start)
    if taifex_start <= today:
        inst_rows += fetch_taifex_inst(taifex_start, today)
    fm_end = taifex_start - dt.timedelta(days=1)
    fm_start = max(start, FINMIND_INST_START)
    if fm_start <= fm_end:
        inst_rows += [r for r in fetch_finmind_inst(fm_start, fm_end)
                      if r["date"] < taifex_start.isoformat()]
    inst_rows.sort(key=lambda r: (r["date"], CONTRACT_ORDER[r["contract"]], INST_ORDER[r["institution"]]))
    keys = [(r["date"], r["contract"], r["institution"]) for r in inst_rows]
    if len(keys) != len(set(keys)):
        raise RuntimeError("三大法人主鍵重複")
    inst_fields = ["date", "contract", "institution", "long_oi", "short_oi", "net_oi",
                   "long_oi_value", "short_oi_value", "net_oi_value",
                   "long_trade", "short_trade", "net_trade",
                   "long_trade_value", "short_trade_value", "net_trade_value", "source"]
    write_csv(os.path.join(HERE, "institutional_futures.csv"), inst_rows, inst_fields)
    log(f"寫出 institutional_futures.csv：{len(inst_rows)} 列")

    # 2. 全市場未平倉（TAIFEX 每日行情）
    agg, info = build_market_oi(start, today, today)
    market_rows, month_rows = write_market_outputs(agg, info.get("spread", {}), start, today)
    mk_keys = [(r["date"], r["contract"]) for r in market_rows]
    if len(mk_keys) != len(set(mk_keys)):
        raise RuntimeError("market_oi 主鍵重複")
    write_csv(os.path.join(HERE, "market_oi.csv"), market_rows,
              ["date", "contract", "total_oi", "total_volume", "volume_regular",
               "volume_afterhours", "spread_volume_regular", "spread_volume_afterhours",
               "months", "oi_null_months"])
    write_csv(os.path.join(HERE, "market_oi_by_month.csv"), month_rows,
              ["date", "contract", "delivery_month", "oi", "volume_regular", "volume_afterhours"])
    log(f"寫出 market_oi.csv：{len(market_rows)} 列；market_oi_by_month.csv：{len(month_rows)} 列")
    log("DONE")


if __name__ == "__main__":
    main()
