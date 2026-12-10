#!/usr/bin/env python3
"""任務 d5：指數、成交量值、交易日曆（台股，上市 TWSE / 上櫃 TPEx）。

輸出（任務資料夾內）：
  index.csv            date,index_name,open,high,low,close
  turnover.csv         date,market,trade_value,trade_volume,trade_count,value_unit,volume_unit
  trading_calendar.csv date
  market_cap.csv       date,market,market_cap   （目前無可程式化取得的來源，僅保留表頭，見 report.md）

用法：
  python fetch.py                  # 抓全部歷史（快取於 raw/）
  python fetch.py --start 2026-10-01   # 增量：只重抓該月起的月份，其餘讀快取

快取策略：每個（來源, 月份）回應存於 raw/。當月與上個月每次都重抓（來源會更新），
較早的月份若快取存在就不重抓。
"""
import argparse
import csv
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
UA = "Mozilla/5.0"
SLEEP = 0.6  # 每次網路請求後等待秒數，控制頻率

IDX_TWSE = "發行量加權股價指數"
IDX_TWSE_RTN = "發行量加權股價報酬指數"
IDX_TPEX = "櫃買指數"
IDX_TPEX_RTN = "櫃買報酬指數"

# 各來源最早可查月份（已實測：TWSE MI_5MINS_HIST 自 1999-01-05、MFI94U 自 2003-01、
# TPEx 自 1999 起有資料；FMTQIK 較早，1990 起嘗試，無資料的月份會略過）
START = {
    "twse_ohlc": dt.date(1999, 1, 1),
    "twse_rtn": dt.date(2003, 1, 1),
    "twse_turnover": dt.date(1990, 1, 1),
    "tpex_ohlc": dt.date(1999, 1, 1),
    "tpex_turnover": dt.date(1999, 1, 1),
}


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def fetch(url, cache_name, refresh):
    """取得 URL 內容（UTF-8 文字），有快取且不需刷新就直接讀快取。"""
    os.makedirs(RAW, exist_ok=True)
    path = os.path.join(RAW, cache_name)
    if os.path.exists(path) and not refresh:
        with open(path, encoding="utf-8") as f:
            return f.read()
    last_err = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read().decode("utf-8")
            if cache_name.endswith(".json"):
                json.loads(body)  # 非 JSON（例如錯誤頁）不寫入快取，改為重試
            with open(path, "w", encoding="utf-8") as f:
                f.write(body)
            time.sleep(SLEEP)
            return body
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"抓取失敗 {url}: {last_err}")


def months(start, end):
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        yield y, m
        m += 1
        if m == 13:
            y, m = y + 1, 1


def ym_key(y, m):
    return f"{y:04d}{m:02d}"


def refresh_flag(y, m, today):
    """當月與上個月每次重抓。"""
    cur = (today.year, today.month)
    prev = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
    return (y, m) in (cur, prev)


def roc_to_date(s):
    """'115/11/02' 或 ' 99/01/04' (民國) → date；'2026/11/02' (西元) 也接受。"""
    s = s.strip()
    a, b, c = s.split("/")
    y = int(a)
    if y < 1911:  # 民國年
        y += 1911
    return dt.date(y, int(b), int(c))


def num(s):
    if s is None:
        return None
    s = str(s).replace(",", "").strip()
    if s in ("", "--", "-", "X", "N/A"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def fmt_num(x):
    if x is None:
        return ""
    if float(x).is_integer():
        return str(int(x))
    return f"{x:.4f}".rstrip("0").rstrip(".")


def load_json(text):
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


# ---------------------------------------------------------------- 指數 OHLC
def twse_ohlc(y, m, today):
    ym = ym_key(y, m)
    url = "https://www.twse.com.tw/indicesReport/MI_5MINS_HIST?" + urllib.parse.urlencode(
        {"date": ym + "01", "response": "json"})
    body = fetch(url, f"twse_MI_5MINS_HIST_{ym}.json", refresh_flag(y, m, today))
    j = load_json(body)
    if not j or j.get("stat") != "OK":
        return []
    rows = []
    for r in j.get("data", []):
        d = roc_to_date(r[0])
        rows.append({"date": d.isoformat(), "index_name": IDX_TWSE,
                     "open": fmt_num(num(r[1])), "high": fmt_num(num(r[2])),
                     "low": fmt_num(num(r[3])), "close": fmt_num(num(r[4]))})
    return rows


def twse_rtn(y, m, today):
    ym = ym_key(y, m)
    url = "https://www.twse.com.tw/indicesReport/MFI94U?" + urllib.parse.urlencode(
        {"date": ym + "01", "response": "json"})
    body = fetch(url, f"twse_MFI94U_{ym}.json", refresh_flag(y, m, today))
    j = load_json(body)
    if not j or j.get("stat") != "OK":
        return []
    rows = []
    for r in j.get("data", []):
        d = roc_to_date(r[0])
        # 報酬指數只有收盤，開高低留空
        rows.append({"date": d.isoformat(), "index_name": IDX_TWSE_RTN,
                     "open": "", "high": "", "low": "", "close": fmt_num(num(r[1]))})
    return rows


def tpex_ohlc(y, m, today):
    ym = ym_key(y, m)
    url = "https://www.tpex.org.tw/www/zh-tw/indexInfo/inx?" + urllib.parse.urlencode(
        {"date": f"{y:04d}/{m:02d}/01", "response": "json"})
    body = fetch(url, f"tpex_indexInfo_inx_{ym}.json", refresh_flag(y, m, today))
    j = load_json(body)
    if not j or not j.get("tables"):
        return []
    rows = []
    for r in j["tables"][0].get("data", []) or []:
        d = roc_to_date(r[0])
        rows.append({"date": d.isoformat(), "index_name": IDX_TPEX,
                     "open": fmt_num(num(r[1])), "high": fmt_num(num(r[2])),
                     "low": fmt_num(num(r[3])), "close": fmt_num(num(r[4]))})
    return rows


# ---------------------------------------------------------------- 成交量值
def twse_turnover(y, m, today):
    ym = ym_key(y, m)
    url = "https://www.twse.com.tw/exchangeReport/FMTQIK?" + urllib.parse.urlencode(
        {"date": ym + "01", "response": "json"})
    body = fetch(url, f"twse_FMTQIK_{ym}.json", refresh_flag(y, m, today))
    j = load_json(body)
    if not j or j.get("stat") != "OK":
        return []
    rows = []
    for r in j.get("data", []):
        d = roc_to_date(r[0])
        rows.append({"date": d.isoformat(), "market": "上市",
                     "trade_value": fmt_num(num(r[2])),   # 元
                     "trade_volume": fmt_num(num(r[1])),  # 股
                     "trade_count": fmt_num(num(r[3])),   # 筆
                     "value_unit": "元", "volume_unit": "股"})
    return rows


def tpex_turnover(y, m, today):
    ym = ym_key(y, m)
    url = "https://www.tpex.org.tw/www/zh-tw/afterTrading/tradingIndex?" + urllib.parse.urlencode(
        {"date": f"{y:04d}/{m:02d}/01", "response": "json"})
    body = fetch(url, f"tpex_afterTrading_tradingIndex_{ym}.json", refresh_flag(y, m, today))
    j = load_json(body)
    if not j or not j.get("tables"):
        return []
    rows = []
    for r in j["tables"][0].get("data", []) or []:
        d = roc_to_date(r[0])
        rows.append({"date": d.isoformat(), "market": "上櫃",
                     "trade_value": fmt_num(num(r[2])),   # 網頁顯示為「仟元」
                     "trade_volume": fmt_num(num(r[1])),  # 網頁顯示為「仟股」
                     "trade_count": fmt_num(num(r[3])),   # 筆
                     "value_unit": "千元", "volume_unit": "千股"})
    return rows


# ---------------------------------------------------------------- OpenAPI 快照（只有最近一期）
def tpex_reward_snapshot(today):
    """櫃買報酬指數：來源 OpenAPI 只提供當期（約當月）資料，每次執行會併入既有 CSV，逐日累積。"""
    url = "https://www.tpex.org.tw/openapi/v1/tpex_reward_index"
    body = fetch(url, "tpex_openapi_tpex_reward_index_snapshot_%s.json" % today.isoformat(), True)
    j = load_json(body) or []
    rows = []
    for r in j:
        ds = r["Date"].strip()
        if len(ds) == 7:  # 民國 YYYMMDD，例如 1151102
            d = dt.date(int(ds[:3]) + 1911, int(ds[3:5]), int(ds[5:7]))
        else:  # 西元 YYYYMMDD，例如 20261102
            d = dt.datetime.strptime(ds, "%Y%m%d").date()
        rows.append({"date": d.isoformat(), "index_name": IDX_TPEX_RTN,
                     "open": "", "high": "", "low": "", "close": fmt_num(num(r["TPExTotalReturnIndex"]))})
    return rows


# ---------------------------------------------------------------- CSV 讀寫（增量合併）
def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, fields, rows, key):
    dedup = {}
    for r in rows:
        dedup[key(r)] = r
    out = [dedup[k] for k in sorted(dedup)]
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in out:
            w.writerow({k: r.get(k, "") for k in fields})
    return len(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", help="只重新抓取此日期所在月份起的資料（YYYY-MM-DD）；省略則抓全部歷史")
    args = ap.parse_args()
    today = dt.date.today()
    end = today

    def start_for(key):
        base = START[key]
        if args.start:
            s = dt.date.fromisoformat(args.start)
            return max(base, dt.date(s.year, s.month, 1))
        return base

    index_rows, turnover_rows = [], []

    jobs = [
        ("TWSE 加權指數 OHLC", "twse_ohlc", twse_ohlc, index_rows),
        ("TWSE 報酬指數", "twse_rtn", twse_rtn, index_rows),
        ("TPEx 櫃買指數 OHLC", "tpex_ohlc", tpex_ohlc, index_rows),
        ("TWSE 成交量值", "twse_turnover", twse_turnover, turnover_rows),
        ("TPEx 成交量值", "tpex_turnover", tpex_turnover, turnover_rows),
    ]
    for label, key, fn, sink in jobs:
        s = start_for(key)
        n_months = 0
        for y, m in months(s, end):
            n_months += 1
            try:
                sink.extend(fn(y, m, today))
            except Exception as e:  # noqa: BLE001
                log(f"[警告] {label} {y}-{m:02d} 失敗：{e}")
        log(f"{label}：處理 {n_months} 個月")

    # 櫃買報酬指數（OpenAPI 快照）
    try:
        index_rows.extend(tpex_reward_snapshot(today))
    except Exception as e:  # noqa: BLE001
        log(f"[警告] 櫃買報酬指數快照失敗：{e}")

    # 合併既有 CSV（增量），再依主鍵寫出
    idx_path = os.path.join(HERE, "index.csv")
    tov_path = os.path.join(HERE, "turnover.csv")
    cal_path = os.path.join(HERE, "trading_calendar.csv")
    mc_path = os.path.join(HERE, "market_cap.csv")

    idx_fields = ["date", "index_name", "open", "high", "low", "close"]
    tov_fields = ["date", "market", "trade_value", "trade_volume", "trade_count", "value_unit", "volume_unit"]

    merged_idx = read_csv(idx_path) + index_rows
    n_idx = write_csv(idx_path, idx_fields, merged_idx, key=lambda r: (r["date"], r["index_name"]))

    merged_tov = read_csv(tov_path) + turnover_rows
    n_tov = write_csv(tov_path, tov_fields, merged_tov, key=lambda r: (r["date"], r["market"]))

    # 交易日曆：來自加權指數的實際交易日
    twse_dates = sorted({r["date"] for r in read_csv(idx_path) if r["index_name"] == IDX_TWSE})
    with open(cal_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date"])
        for d in twse_dates:
            w.writerow([d])

    # 總市值：目前無可程式化取得的來源（見 report.md），僅保留表頭
    if not os.path.exists(mc_path):
        with open(mc_path, "w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerow(["date", "market", "market_cap"])

    log(f"index.csv {n_idx} 列；turnover.csv {n_tov} 列；trading_calendar.csv {len(twse_dates)} 列")
    return 0


if __name__ == "__main__":
    sys.exit(main())
