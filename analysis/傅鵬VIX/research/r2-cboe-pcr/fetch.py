# -*- coding: utf-8 -*-
"""任務 r2：CBOE Put/Call Ratio 三層（Equity / Total / Index）公開數據抓取。

來源（皆為 CBOE 官方）：
  1. 歷史段 2006-11-01 ~ 2019-10-04：CBOE CDN 歷史 CSV
     https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/{totalpc,equitypc,indexpc}.csv
     取最後一欄 P/C Ratio。
  2. 2019-10-07 起（僅平日）：CBOE Daily Market Statistics 頁面
     https://www.cboe.com/markets/us/options/market-statistics/daily/?dt=YYYY-MM-DD
     單次請求的 SSR payload 內 optionsData.ratios 同時含 TOTAL / EQUITY / INDEX 三項。
     頁面 selectedDate 不等於要求日期時視為無資料（假日或未公布），不填值。

用法：
  fetch.py                     增量合併（raw/ 有快取就不重打網路）
  fetch.py --start 2026-01-01  只處理此日期（含）之後的資料
  fetch.py --refresh           忽略 raw/ 快取重新請求

輸出：series_r2.csv（長格式 date,series,value,unit）、series_catalog.csv。
CSV 採合併寫入：既有列不刪除；每處理 50 個平日就寫出一次，中斷後已抓資料保留。
"""
import argparse
import csv
import datetime as dt
import json
import random
import re
import sys
import time
from pathlib import Path

from curl_cffi import requests

TASK_DIR = Path(__file__).resolve().parent
RAW_DIR = TASK_DIR / "raw"
OUT_CSV = TASK_DIR / "series_r2.csv"
CATALOG_CSV = TASK_DIR / "series_catalog.csv"

TIMEOUT = 60
EARLIEST = dt.date(2006, 11, 1)
CDN_END = dt.date(2019, 10, 4)
DAILY_MIN = dt.date(2019, 10, 7)
BATCH_DAYS = 50
# 最近幾天的「無資料」不快取：CBOE 可能尚未公布，之後要能重抓
NODATA_CACHE_LAG_DAYS = 3

CDN_BASE = "https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/"
CDN_FILES = {"TOTAL": "totalpc.csv", "EQUITY": "equitypc.csv", "INDEX": "indexpc.csv"}
DAILY_URL = "https://www.cboe.com/markets/us/options/market-statistics/daily/?dt={date}"

# 序列代碼（定義後不可更改）
SERIES = {
    "EQUITY": "cboe_pcr_equity",
    "TOTAL": "cboe_pcr_total",
    "INDEX": "cboe_pcr_index",
}
NAME_ZH = {
    "EQUITY": "個股 Put/Call Ratio",
    "TOTAL": "全市場綜合 Put/Call Ratio",
    "INDEX": "指數 Put/Call Ratio",
}

# SSR payload 內形如 {\"name\":\"TOTAL PUT/CALL RATIO\",\"value\":\"0.91\"}
RATIO_RE = re.compile(r'(TOTAL|EQUITY|INDEX) PUT/CALL RATIO\\?",\\?"value\\?":\\?"([0-9]+(?:\.[0-9]+)?)')
SEL_RE = re.compile(r'selectedDate\\?":\\?"([0-9]{4}-[0-9]{2}-[0-9]{2})')
CSV_DATE_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")


def log(msg):
    print(msg, flush=True)


def http_get(url, label):
    """GET 含三次重試；全部失敗就拋例外（不寫快取）。"""
    last_err = None
    for attempt in range(1, 4):
        try:
            r = requests.get(url, impersonate="chrome", timeout=TIMEOUT)
            if r.status_code == 200:
                return r.text
            last_err = f"HTTP {r.status_code}"
        except Exception as e:  # 網路錯誤
            last_err = repr(e)
        time.sleep(3 * attempt)
    raise RuntimeError(f"{label}: 取得失敗 ({last_err})")


def parse_cdn(text, key):
    """解析 CDN CSV，回傳 {date: ratio 字串}，只留 EARLIEST ~ CDN_END。"""
    res = {}
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 5:
            continue
        m = CSV_DATE_RE.match(parts[0])
        if not m:
            continue
        d = dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2)))
        if not (EARLIEST <= d <= CDN_END):
            continue
        ratio = parts[4]
        float(ratio)  # 驗證是數字
        res[d] = ratio
    log(f"  CDN {key} ({CDN_FILES[key]}): {len(res)} 筆 {min(res)} ~ {max(res)}")
    return res


def load_cdn(refresh):
    out = {}
    for key, fname in CDN_FILES.items():
        cache = RAW_DIR / f"cdn_{fname}"
        if cache.exists() and not refresh:
            text = cache.read_text(encoding="utf-8")
        else:
            text = http_get(CDN_BASE + fname, fname)
            cache.write_text(text, encoding="utf-8")
            time.sleep(random.uniform(0.3, 0.4))
        out[key] = parse_cdn(text, key)
    return out


def fetch_daily(d, refresh, today):
    """回傳 (record, 是否真的打了網路)。record['status'] 為 ok 或 no_data。"""
    cache = RAW_DIR / f"daily_{d.isoformat()}.json"
    if cache.exists() and not refresh:
        return json.loads(cache.read_text(encoding="utf-8")), False

    text = http_get(DAILY_URL.format(date=d.isoformat()), d.isoformat())
    sel = SEL_RE.search(text)
    if sel is None:
        raise RuntimeError(f"{d}: 頁面找不到 selectedDate（頁面結構可能已改變）")
    sel_date = sel.group(1)

    ratios = {}
    for name, val in RATIO_RE.findall(text):
        if name in ratios and ratios[name] != val:
            raise RuntimeError(f"{d}: {name} 出現兩個不同數值")
        ratios[name] = val

    no_options = 'optionsData\\":null' in text
    if sel_date != d.isoformat() or (not ratios and no_options):
        # 假日或未公布：頁面被 reset 到其他日期，或 optionsData 為 null（例如 2019-11-28 感恩節）
        status = "no_data"
    elif set(ratios) == set(SERIES):
        status = "ok"
    else:
        raise RuntimeError(f"{d}: 缺少比率 {sorted(set(SERIES) - set(ratios))}")

    rec = {
        "date": d.isoformat(),
        "status": status,
        "selectedDate": sel_date,
        "ratios": ratios,
    }
    if status == "ok" or d < today - dt.timedelta(days=NODATA_CACHE_LAG_DAYS):
        cache.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return rec, True


def load_existing():
    rows = {}
    if OUT_CSV.exists():
        with open(OUT_CSV, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                rows[(r["series"], dt.date.fromisoformat(r["date"]))] = r["value"]
    return rows


def write_outputs(rows):
    items = sorted(rows.items(), key=lambda kv: (kv[0][0], kv[0][1]))
    tmp = OUT_CSV.with_name(OUT_CSV.name + ".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "series", "value", "unit"])
        for (series, d), v in items:
            w.writerow([d.isoformat(), series, v, "ratio"])
    tmp.replace(OUT_CSV)

    stats = {}
    for (series, d), _ in items:
        s = stats.setdefault(series, [d, d, 0])
        s[0] = min(s[0], d)
        s[1] = max(s[1], d)
        s[2] += 1
    catalog_rows = []
    for key, series in SERIES.items():
        first, last, n = stats.get(series, [None, None, 0])
        catalog_rows.append({
            "series": series,
            "name_zh": NAME_ZH[key],
            "unit": "ratio",
            "frequency": "日（交易日）",
            "source_org": "Cboe Global Markets",
            "source_url": f"{CDN_BASE}{CDN_FILES[key]}（歷史）；{DAILY_URL.format(date='YYYY-MM-DD')}（2019-10-07 起）",
            "method": "CBOE CDN CSV（2006-11-01~2019-10-04）＋網頁 SSR payload 解析（2019-10-07 起平日，三項一次請求）",
            "first_date": first.isoformat() if first else "",
            "last_date": last.isoformat() if last else "",
            "publish_note": "date 為交易日；CDN 歷史 CSV 結束於 2019-10-04，之後僅靠 Daily Market Statistics 頁面。頁面通常於交易日收盤後更新（延遲未實測）。假日與未公布日不填值。",
        })
    tmp_c = CATALOG_CSV.with_name(CATALOG_CSV.name + ".tmp")
    with open(tmp_c, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(catalog_rows[0].keys()))
        w.writeheader()
        w.writerows(catalog_rows)
    tmp_c.replace(CATALOG_CSV)
    return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", help="只處理此日期（含）之後，YYYY-MM-DD")
    ap.add_argument("--refresh", action="store_true", help="忽略 raw/ 快取重新請求")
    args = ap.parse_args()

    RAW_DIR.mkdir(exist_ok=True)
    start = dt.date.fromisoformat(args.start) if args.start else EARLIEST
    today = dt.date.today()
    yesterday = today - dt.timedelta(days=1)

    rows = load_existing()
    log(f"既有列數：{len(rows)}；起算日：{start}；結束日：{yesterday}")

    # 1. CDN 歷史段（2006-11-01 ~ 2019-10-04）
    if start <= CDN_END:
        log("載入 CBOE CDN 歷史 CSV …")
        cdn = load_cdn(args.refresh)
        for key, series in SERIES.items():
            for d, v in cdn[key].items():
                if d >= start:
                    rows[(series, d)] = v
        write_outputs(rows)

    # 2. 每日頁面（2019-10-07 起，平日）
    d = max(start, DAILY_MIN)
    processed = ok = nodata = 0
    failures = []
    log("逐日解析 Daily Market Statistics（平日）…")
    while d <= yesterday:
        if d.weekday() < 5:
            try:
                rec, fetched = fetch_daily(d, args.refresh, today)
                if rec["status"] == "ok":
                    for key, series in SERIES.items():
                        rows[(series, d)] = rec["ratios"][key]
                    ok += 1
                else:
                    nodata += 1
                if fetched:
                    time.sleep(random.uniform(0.3, 0.4))
            except Exception as e:
                failures.append(f"{d}: {e}")
                log(f"  失敗 {d}: {e}")
            processed += 1
            if processed % BATCH_DAYS == 0:
                write_outputs(rows)
                log(f"  進度：已處理 {processed} 個平日（有值 {ok}、無資料 {nodata}、失敗 {len(failures)}），最後 {d}")
        d += dt.timedelta(days=1)

    stats = write_outputs(rows)
    log("")
    log(f"每日段：平日 {processed}（有值 {ok}、無資料 {nodata}、失敗 {len(failures)}）")
    for key, series in SERIES.items():
        first, last, n = stats.get(series, [None, None, 0])
        last_val = rows.get((series, last), "") if last else ""
        log(f"{series}: {n} 列，{first} ~ {last}，最新值 {last_val}")
    if failures:
        log("失敗日期（未填值）：")
        for x in failures:
            log(f"  {x}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
