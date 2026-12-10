"""CFTC COMEX 銅 #1 (cftc_contract_market_code=085692) 週頻持倉結構 (COT).

來源：
  - Disaggregated Futures Only  https://publicreporting.cftc.gov/resource/kh3c-gbw2.json
  - Legacy Futures Only         https://publicreporting.cftc.gov/resource/6dca-aqww.json

用法：
  venv\\Scripts\\python.exe fetch.py                 # 增量（讀 raw/ 快取，只抓 CSV 最新日之後）
  venv\\Scripts\\python.exe fetch.py --start 2015-01-01
  venv\\Scripts\\python.exe fetch.py --refresh       # 忽略 raw/ 快取重抓

輸出：series_r4.csv（date,series,value,unit），series_catalog.csv
"""
import argparse
import csv
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
OUT_CSV = os.path.join(HERE, "series_r4.csv")
CATALOG = os.path.join(HERE, "series_catalog.csv")
CODE = "085692"
UNIT = "contracts"
PAGE = 5000  # Socrata 上限 50000，設小一點避免超時
TIMEOUT = 60
SLEEP = 0.5

DISAGG_URL = "https://publicreporting.cftc.gov/resource/kh3c-gbw2.json"
LEGACY_URL = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"

# series 代碼 -> (欄位候選清單，依序嘗試；取第一個存在於回應的欄位)
# 欄位名稱在歷史期間可能不同（例如 spread 欄位有無 _all 後綴，swap 欄位有雙底線），
# 所以給多個候選，並在 log 記錄實際使用的欄位。
DISAGG_FIELDS = {
    "cftc_cu_oi_w": ["open_interest_all"],
    "cftc_cu_mm_long_w": ["m_money_positions_long_all"],
    "cftc_cu_mm_short_w": ["m_money_positions_short_all"],
    "cftc_cu_mm_spread_w": ["m_money_positions_spread_all", "m_money_positions_spread"],
    "cftc_cu_pm_long_w": ["prod_merc_positions_long_all", "prod_merc_positions_long"],
    "cftc_cu_pm_short_w": ["prod_merc_positions_short_all", "prod_merc_positions_short"],
    "cftc_cu_swap_long_w": ["swap_positions_long_all", "swap__positions_long_all"],
    "cftc_cu_swap_short_w": ["swap__positions_short_all", "swap_positions_short_all"],
}
LEGACY_FIELDS = {
    "cftc_cu_leg_noncomm_long_w": ["noncomm_positions_long_all"],
    "cftc_cu_leg_noncomm_short_w": ["noncomm_positions_short_all"],
    "cftc_cu_leg_comm_long_w": ["comm_positions_long_all"],
    "cftc_cu_leg_comm_short_w": ["comm_positions_short_all"],
}
# 衍生數列（任務明確允許）
DERIVED = {
    "cftc_cu_mm_net_w": ("cftc_cu_mm_long_w", "cftc_cu_mm_short_w"),
    "cftc_cu_pm_net_w": ("cftc_cu_pm_long_w", "cftc_cu_pm_short_w"),
    "cftc_cu_leg_noncomm_net_w": ("cftc_cu_leg_noncomm_long_w", "cftc_cu_leg_noncomm_short_w"),
}

CATALOG_ROWS = {
    "cftc_cu_oi_w": ("COMEX 銅 #1 未平倉量（Disaggregated）", "Open Interest (All)"),
    "cftc_cu_mm_long_w": ("COMEX 銅 #1 投機基金 (Managed Money) 多頭", "M_Money Positions Long (All)"),
    "cftc_cu_mm_short_w": ("COMEX 銅 #1 投機基金 (Managed Money) 空頭", "M_Money Positions Short (All)"),
    "cftc_cu_mm_spread_w": ("COMEX 銅 #1 投機基金 (Managed Money) 跨月價差", "M_Money Positions Spread"),
    "cftc_cu_pm_long_w": ("COMEX 銅 #1 生產者/商業 (Producer/Merchant) 多頭", "Prod_Merc Positions Long"),
    "cftc_cu_pm_short_w": ("COMEX 銅 #1 生產者/商業 (Producer/Merchant) 空頭", "Prod_Merc Positions Short"),
    "cftc_cu_swap_long_w": ("COMEX 銅 #1 Swap Dealer 多頭", "Swap Positions Long (All)"),
    "cftc_cu_swap_short_w": ("COMEX 銅 #1 Swap Dealer 空頭", "Swap Positions Short (All)"),
    "cftc_cu_mm_net_w": ("COMEX 銅 #1 投機基金淨多空（衍生：MM 多 − MM 空）", "衍生 M_Money Long − Short"),
    "cftc_cu_pm_net_w": ("COMEX 銅 #1 生產者/商業淨多空（衍生：PM 多 − PM 空）", "衍生 Prod_Merc Long − Short"),
    "cftc_cu_leg_noncomm_long_w": ("COMEX 銅 #1 非商業多頭（Legacy）", "Noncommercial Positions Long (All)"),
    "cftc_cu_leg_noncomm_short_w": ("COMEX 銅 #1 非商業空頭（Legacy）", "Noncommercial Positions Short (All)"),
    "cftc_cu_leg_comm_long_w": ("COMEX 銅 #1 商業多頭（Legacy）", "Commercial Positions Long (All)"),
    "cftc_cu_leg_comm_short_w": ("COMEX 銅 #1 商業空頭（Legacy）", "Commercial Positions Short (All)"),
    "cftc_cu_leg_noncomm_net_w": ("COMEX 銅 #1 非商業淨多空（Legacy，衍生：Noncomm 多 − 空）", "衍生 Noncomm Long − Short"),
}


def log(msg):
    print(msg, flush=True)


def fetch_all(base_url, start, cache_name, refresh):
    """分頁抓取 2015 起的全部列，結果快取到 raw/。"""
    os.makedirs(RAW, exist_ok=True)
    cache_path = os.path.join(RAW, cache_name)
    if os.path.exists(cache_path) and not refresh:
        with open(cache_path, encoding="utf-8") as f:
            rows = json.load(f)
        log(f"  [cache] {cache_name}: {len(rows)} rows")
        return rows
    rows, offset = [], 0
    where = (f"cftc_contract_market_code='{CODE}' AND "
             f"report_date_as_yyyy_mm_dd >= '{start}T00:00:00.000'")
    while True:
        params = {
            "$where": where,
            "$order": "report_date_as_yyyy_mm_dd ASC",
            "$limit": PAGE,
            "$offset": offset,
        }
        url = base_url + "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={"User-Agent": "research-fetcher/1.0"})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            page = json.loads(resp.read().decode("utf-8"))
        rows.extend(page)
        log(f"  [fetch] {cache_name} offset={offset} got={len(page)}")
        if len(page) < PAGE:
            break
        offset += PAGE
        time.sleep(SLEEP)
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False)
    return rows


def pick_field(rows, candidates):
    """回傳第一個在任一列出現的候選欄位名稱。"""
    for c in candidates:
        for r in rows:
            if c in r:
                return c
    return None


def to_num(v):
    if v is None or str(v).strip() == "":
        return None
    try:
        return float(v)
    except ValueError:
        return None


def build_long(rows, field_map, used_fields):
    out = {}  # series -> {date: value}
    for series, cands in field_map.items():
        fld = pick_field(rows, cands)
        used_fields[series] = fld
        out[series] = {}
        if fld is None:
            log(f"  [WARN] {series}: 找不到欄位候選 {cands}")
            continue
        for r in rows:
            d = str(r.get("report_date_as_yyyy_mm_dd", ""))[:10]
            v = to_num(r.get(fld))
            if d and v is not None:
                out[series][d] = v
    return out


def load_existing():
    existing = {}
    if os.path.exists(OUT_CSV):
        with open(OUT_CSV, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                existing[(row["date"], row["series"])] = (row["value"], row["unit"])
    return existing


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2006-01-01")
    ap.add_argument("--refresh", action="store_true")
    args = ap.parse_args()

    log("抓取 Disaggregated ...")
    disagg = fetch_all(DISAGG_URL, args.start, f"disagg_{CODE}_from_{args.start}.json", args.refresh)
    log("抓取 Legacy ...")
    legacy = fetch_all(LEGACY_URL, args.start, f"legacy_{CODE}_from_{args.start}.json", args.refresh)

    used = {}
    series_data = {}
    series_data.update(build_long(disagg, DISAGG_FIELDS, used))
    series_data.update(build_long(legacy, LEGACY_FIELDS, used))

    # 衍生數列：兩端都有值的日期才算（不插補）
    for derived, (a, b) in DERIVED.items():
        da, db = series_data.get(a, {}), series_data.get(b, {})
        series_data[derived] = {d: da[d] - db[d] for d in da if d in db}
        used[derived] = f"{a} - {b}"

    # 合併既有 CSV（不刪既有列）
    merged = load_existing()
    for s, dmap in series_data.items():
        for d, v in dmap.items():
            merged[(d, s)] = (format_val(v), UNIT)

    keys = sorted(merged.keys(), key=lambda k: (k[1], k[0]))
    with open(OUT_CSV, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "series", "value", "unit"])
        for (d, s) in keys:
            val, unit = merged[(d, s)]
            w.writerow([d, s, val, unit])

    # catalog
    dates = {}
    for (d, s) in keys:
        dates.setdefault(s, []).append(d)
    with open(CATALOG, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["series", "name_zh", "unit", "frequency", "source_org", "source_url",
                    "method", "first_date", "last_date", "publish_note"])
        for s in sorted(CATALOG_ROWS):
            name_zh, _src_name = CATALOG_ROWS[s]
            ds = sorted(dates.get(s, []))
            is_legacy = s.startswith("cftc_cu_leg_")
            is_derived = s in DERIVED
            src_url = LEGACY_URL if is_legacy else DISAGG_URL
            if is_derived:
                method = "衍生（" + ("Legacy" if is_legacy else "Disaggregated") + " 兩數列相減）"
            else:
                method = "Socrata JSON API（publicreporting.cftc.gov）"
            w.writerow([
                s, name_zh, UNIT, "週（資料基準日為每週二）",
                "CFTC (Commodity Futures Trading Commission)", src_url, method,
                ds[0] if ds else "", ds[-1] if ds else "",
                "CFTC COT 報告通常於資料基準日後的週五美東 15:30 公布（遇假日順延）；"
                "資料基準日為週二，公布延遲約 3 天。",
            ])

    log("欄位使用：")
    for s in sorted(used):
        log(f"  {s}: {used[s]}")
    log("結果：")
    counts = {}
    for (d, s) in keys:
        counts.setdefault(s, []).append(d)
    for s in sorted(counts):
        ds = counts[s]
        log(f"  {s}: rows={len(ds)} first={ds[0]} last={ds[-1]}")
    log(f"total rows={len(keys)}")


def format_val(v):
    if float(v).is_integer():
        return str(int(v))
    return repr(float(v))


if __name__ == "__main__":
    sys.exit(main())
