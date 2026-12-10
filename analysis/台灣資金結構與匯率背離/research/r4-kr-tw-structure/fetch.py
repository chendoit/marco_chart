import argparse
import csv
import io
import os
import time
from datetime import datetime
import requests
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RAW_DIR = os.path.join(BASE_DIR, "raw")
SERIES_CSV = os.path.join(BASE_DIR, "series_r4.csv")
CATALOG_CSV = os.path.join(BASE_DIR, "series_catalog.csv")

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
TIMEOUT = 60


def fetch_cached(url: str, cache_name: str, refresh: bool = False) -> str:
    os.makedirs(RAW_DIR, exist_ok=True)
    cache_path = os.path.join(RAW_DIR, cache_name)
    if not refresh and os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            return f.read()
    time.sleep(0.5)
    resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    resp.raise_for_status()
    resp.encoding = "utf-8"
    with open(cache_path, "w", encoding="utf-8") as f:
        f.write(resp.text)
    return resp.text


def parse_bis_cpi_kr(refresh: bool = False):
    url = "https://stats.bis.org/api/v1/data/WS_LONG_CPI/M.KR.771?format=csv"
    text = fetch_cached(url, "bis_ws_long_cpi_kr_771.csv", refresh=refresh)
    df = pd.read_csv(io.StringIO(text))
    rows = []
    for _, r in df.iterrows():
        tp = str(r["TIME_PERIOD"]).strip()
        val = r["OBS_VALUE"]
        if pd.isna(val) or not tp:
            continue
        date_str = f"{tp}-01" if len(tp) == 7 else tp
        rows.append((date_str, "kr_cpi_yoy_m", round(float(val), 4), "%"))
    meta = {
        "series": "kr_cpi_yoy_m",
        "name_zh": "韓國消費者物價指數(CPI)年增率",
        "unit": "%",
        "frequency": "M",
        "source_org": "BIS (republishing KOSTAT)",
        "source_url": url,
        "method": "統計資料庫 API (CSV)",
        "publish_note": "每月月初公布上月數據，延遲約1個月",
    }
    return rows, meta


def parse_bis_cbpol_kr(refresh: bool = False):
    url = "https://stats.bis.org/api/v1/data/WS_CBPOL/D.KR?format=csv"
    text = fetch_cached(url, "bis_ws_cbpol_d_kr.csv", refresh=refresh)
    df = pd.read_csv(io.StringIO(text))
    rows = []
    for _, r in df.iterrows():
        tp = str(r["TIME_PERIOD"]).strip()
        val = r["OBS_VALUE"]
        if pd.isna(val) or not tp:
            continue
        rows.append((tp, "kr_policy_rate_d", float(val), "%"))
    meta = {
        "series": "kr_policy_rate_d",
        "name_zh": "韓國央行基準利率(日頻)",
        "unit": "%",
        "frequency": "D",
        "source_org": "BIS (republishing Bank of Korea)",
        "source_url": url,
        "method": "統計資料庫 API (CSV)",
        "publish_note": "韓國央行貨幣政策會議決定日生效，BIS每日更新，延遲約1-2週",
    }
    return rows, meta


def parse_fred_usdkrw(refresh: bool = False):
    url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DEXKOUS"
    text = fetch_cached(url, "fred_dexkous.csv", refresh=refresh)
    df = pd.read_csv(io.StringIO(text))
    rows = []
    for _, r in df.iterrows():
        dt = str(r["observation_date"]).strip()
        val = str(r["DEXKOUS"]).strip()
        if not dt or val in ("", ".", "nan", "NaN"):
            continue
        rows.append((dt, "kr_usdkrw_d", float(val), "KRW/USD"))
    meta = {
        "series": "kr_usdkrw_d",
        "name_zh": "韓元兌美元匯率(日頻)",
        "unit": "KRW/USD",
        "frequency": "D",
        "source_org": "FRED (Federal Reserve Board H.10)",
        "source_url": url,
        "method": "統計資料庫 CSV",
        "publish_note": "每個營業日更新，延遲約1週",
    }
    return rows, meta


def main():
    parser = argparse.ArgumentParser(description="Fetch r4 Korea & Taiwan series")
    parser.add_argument("--start", type=str, default=None, help="Filter output >= YYYY-MM-DD")
    parser.add_argument("--refresh", action="store_true", help="Ignore raw/ cache and re-fetch")
    args = parser.parse_args()

    all_rows = []
    catalog = []

    for fn in [parse_bis_cpi_kr, parse_bis_cbpol_kr, parse_fred_usdkrw]:
        rows, meta = fn(refresh=args.refresh)
        if args.start:
            rows = [r for r in rows if r[0] >= args.start]
        rows.sort(key=lambda x: x[0])
        if rows:
            meta["first_date"] = rows[0][0]
            meta["last_date"] = rows[-1][0]
        else:
            meta["first_date"] = ""
            meta["last_date"] = ""
        all_rows.extend(rows)
        catalog.append(meta)

    # Deduplicate by (date, series) and sort by series, date
    df_out = pd.DataFrame(all_rows, columns=["date", "series", "value", "unit"])
    df_out = df_out.drop_duplicates(subset=["date", "series"], keep="last")
    df_out = df_out.sort_values(["series", "date"]).reset_index(drop=True)
    df_out.to_csv(SERIES_CSV, index=False, encoding="utf-8")

    cat_cols = [
        "series", "name_zh", "unit", "frequency",
        "source_org", "source_url", "method",
        "first_date", "last_date", "publish_note",
    ]
    df_cat = pd.DataFrame(catalog)[cat_cols]
    df_cat.to_csv(CATALOG_CSV, index=False, encoding="utf-8")

    print(f"Saved {len(df_out)} rows to {SERIES_CSV}")
    for s, g in df_out.groupby("series"):
        print(f"  {s}: {len(g)} rows, {g['date'].min()} ~ {g['date'].max()}")


if __name__ == "__main__":
    main()
