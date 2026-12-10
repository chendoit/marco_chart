"""Fetch macro and BOP series for r1-macro-bop."""
import argparse
import io
import json
import os
import time
from pathlib import Path

import pandas as pd
import requests

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "raw"
SERIES_CSV = BASE_DIR / "series_r1.csv"
CATALOG_CSV = BASE_DIR / "series_catalog.csv"

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; MacroResearchBot/1.0)"}


def fetch_cached(url: str, cache_name: str, refresh: bool = False) -> bytes:
    """Download URL with 60s timeout and 0.5s polite delay, caching in raw/."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = RAW_DIR / cache_name
    if cache_path.exists() and not refresh:
        return cache_path.read_bytes()
    time.sleep(0.5)
    resp = requests.get(url, headers=HEADERS, timeout=60)
    resp.raise_for_status()
    cache_path.write_bytes(resp.content)
    return resp.content


def parse_quarter_to_date(q_str: str) -> str:
    """Convert '1984Q1' to '1984-01-01'."""
    year = q_str[:4]
    q = int(q_str[-1])
    month = {1: "01", 2: "04", 3: "07", 4: "10"}[q]
    return f"{year}-{month}-01"


def fetch_cbc_bop(refresh: bool) -> tuple[list[dict], list[dict]]:
    """Fetch CBC Balance of Payments quarterly data (BPP2Q01)."""
    url = "https://cpx.cbc.gov.tw/api/DataAPI/Get?FileName=BPP2Q01"
    raw = fetch_cached(url, "cbc_bpp2q01.json", refresh)
    payload = json.loads(raw.decode("utf-8"))
    cols = [c["data"] for c in payload["data"]["structure"]["Table1"]]

    col_map = {
        "經常帳-淨額": ("tw_bop_current_account_usd_m", "國際收支-經常帳餘額"),
        "金融帳(不含準備資產)-淨額": ("tw_bop_financial_account_usd_m", "國際收支-金融帳淨流出(不含準備資產)"),
        "直接投資-淨額": ("tw_bop_fdi_net_usd_m", "國際收支-直接投資淨額(淨資產增加)"),
        "直接投資-資產": ("tw_bop_fdi_asset_usd_m", "國際收支-居民對外直接投資(資產面)"),
        "直接投資-負債": ("tw_bop_fdi_liability_usd_m", "國際收支-外資來台直接投資(負債面)"),
        "其他投資-淨額": ("tw_bop_other_inv_net_usd_m", "國際收支-其他投資淨額"),
        "其他投資-資產": ("tw_bop_other_inv_asset_usd_m", "國際收支-其他投資資產"),
        "其他投資-負債": ("tw_bop_other_inv_liability_usd_m", "國際收支-其他投資負債"),
        "其他投資-債務工具-貿易信用及預收款-淨額": ("tw_bop_trade_credit_net_usd_m", "國際收支-其他投資-貿易信用及預收款淨額"),
        "其他投資-債務工具-貿易信用及預收款-其他部門-淨額": ("tw_bop_trade_credit_private_net_usd_m", "國際收支-其他投資-民間部門貿易授信淨額"),
        "其他投資-債務工具-貿易信用及預收款-其他部門-資產": ("tw_bop_trade_credit_private_asset_usd_m", "國際收支-其他投資-民間部門貿易授信資產"),
        "其他投資-債務工具-貿易信用及預收款-其他部門-負債": ("tw_bop_trade_credit_private_liability_usd_m", "國際收支-其他投資-民間部門貿易授信負債"),
    }

    idx_to_meta = {}
    for i, name in enumerate(cols):
        if name in col_map:
            idx_to_meta[i + 1] = col_map[name]

    rows = []
    series_dates: dict[str, list[str]] = {sid: [] for sid, _ in col_map.values()}
    for rec in payload["data"]["dataSets"]:
        dt = parse_quarter_to_date(rec[0])
        for idx, (sid, _) in idx_to_meta.items():
            val_str = rec[idx]
            if val_str in ("─", "-", "", None):
                continue
            try:
                val = float(val_str)
            except ValueError:
                continue
            rows.append({"date": dt, "series": sid, "value": val, "unit": "百萬美元"})
            series_dates[sid].append(dt)

    catalog = []
    for sid, name_zh in col_map.values():
        dts = sorted(series_dates[sid])
        catalog.append({
            "series": sid,
            "name_zh": name_zh,
            "unit": "百萬美元",
            "frequency": "Q",
            "source_org": "中央銀行",
            "source_url": url,
            "method": "統計資料庫 API",
            "first_date": dts[0] if dts else "",
            "last_date": dts[-1] if dts else "",
            "publish_note": "每季結束後約50天公布（約2、5、8、11月下旬）",
        })
    return rows, catalog


def fetch_mof_trade(refresh: bool) -> tuple[list[dict], list[dict]]:
    """Fetch MOF Customs Trade (表1.xlsx, 115年10月)."""
    url = "https://service.mof.gov.tw/public/Data/statistic/trade/news/11510/%E8%A1%A81.xlsx"
    raw = fetch_cached(url, "mof_trade_11510_t1.xlsx", refresh)
    df = pd.read_excel(io.BytesIO(raw), sheet_name=0, header=None)

    rows = []
    current_year = None
    for _, r in df.iterrows():
        label = str(r[0]).strip() if pd.notna(r[0]) else ""
        if not label:
            continue
        if label.endswith("年") and label[:-1].isdigit():
            roc_y = int(label[:-1])
            ad_y = roc_y + 1911
            current_year = ad_y
            exp_val, imp_val = r[1], r[3]
            if pd.notna(exp_val):
                rows.append({"date": f"{ad_y}-01-01", "series": "tw_exports_annual_usd_m", "value": float(exp_val), "unit": "百萬美元"})
            if pd.notna(imp_val):
                rows.append({"date": f"{ad_y}-01-01", "series": "tw_imports_annual_usd_m", "value": float(imp_val), "unit": "百萬美元"})
        elif "年" in label and "1-" in label:
            roc_y = int(label.split("年")[0])
            current_year = roc_y + 1911
        elif label.endswith("月") and label[:-1].isdigit() and current_year:
            m = int(label[:-1])
            dt = f"{current_year}-{m:02d}-01"
            exp_val, imp_val = r[1], r[3]
            if pd.notna(exp_val):
                rows.append({"date": dt, "series": "tw_exports_usd_m", "value": float(exp_val), "unit": "百萬美元"})
            if pd.notna(imp_val):
                rows.append({"date": dt, "series": "tw_imports_usd_m", "value": float(imp_val), "unit": "百萬美元"})

    catalog = []
    for sid, name_zh, freq in [
        ("tw_exports_usd_m", "海關出口總值(美元計價-月)", "M"),
        ("tw_imports_usd_m", "海關進口總值(美元計價-月)", "M"),
        ("tw_exports_annual_usd_m", "海關出口總值(美元計價-年)", "Y"),
        ("tw_imports_annual_usd_m", "海關進口總值(美元計價-年)", "Y"),
    ]:
        dts = sorted([x["date"] for x in rows if x["series"] == sid])
        catalog.append({
            "series": sid,
            "name_zh": name_zh,
            "unit": "百萬美元",
            "frequency": freq,
            "source_org": "財政部統計處",
            "source_url": url,
            "method": "Excel 統計表解析",
            "first_date": dts[0] if dts else "",
            "last_date": dts[-1] if dts else "",
            "publish_note": "每月7日左右公布上月初步統計",
        })
    return rows, catalog


def fetch_moea_dir(refresh: bool) -> tuple[list[dict], list[dict]]:
    """Fetch MOEA DIR monthly report (115年9月)."""
    url = "https://www.moea.gov.tw/Mns/DIR/bulletin/wHandBulletin_File.ashx?file_id=58347&all=1"
    raw = fetch_cached(url, "moea_dir_11509.xlsx", refresh)
    xl = pd.ExcelFile(io.BytesIO(raw))

    rows = []
    for sheet, sid_cases, sid_amt in [
        ("2", "tw_approved_outbound_inv_cases", "tw_approved_outbound_inv_usd_k"),
        ("3", "tw_approved_china_inv_cases", "tw_approved_china_inv_usd_k"),
    ]:
        df = xl.parse(sheet, header=None)
        for _, r in df.iterrows():
            yr_str = str(r[0]).strip() if pd.notna(r[0]) else ""
            if yr_str.isdigit() and len(yr_str) == 4:
                dt = f"{yr_str}-01-01"
                if pd.notna(r[1]):
                    rows.append({"date": dt, "series": sid_cases, "value": float(r[1]), "unit": "件"})
                if pd.notna(r[2]):
                    rows.append({"date": dt, "series": sid_amt, "value": float(r[2]), "unit": "千美元"})

    catalog = []
    meta = [
        ("tw_approved_outbound_inv_cases", "核備對外投資件數(年)", "件"),
        ("tw_approved_outbound_inv_usd_k", "核備對外投資金額(年)", "千美元"),
        ("tw_approved_china_inv_cases", "核准對中國大陸投資件數(年)", "件"),
        ("tw_approved_china_inv_usd_k", "核准對中國大陸投資金額(年)", "千美元"),
    ]
    for sid, name_zh, unit in meta:
        dts = sorted([x["date"] for x in rows if x["series"] == sid])
        catalog.append({
            "series": sid,
            "name_zh": name_zh,
            "unit": unit,
            "frequency": "Y",
            "source_org": "經濟部投資審議司",
            "source_url": url,
            "method": "Excel 統計月報解析",
            "first_date": dts[0] if dts else "",
            "last_date": dts[-1] if dts else "",
            "publish_note": "每月20日左右公布上月統計月報",
        })
    return rows, catalog


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", type=str, default=None, help="Filter output >= YYYY-MM-DD")
    parser.add_argument("--refresh", action="store_true", help="Ignore raw/ cache and re-download")
    args = parser.parse_args()

    all_rows = []
    all_catalog = []

    for fn in [fetch_cbc_bop, fetch_mof_trade, fetch_moea_dir]:
        r, c = fn(args.refresh)
        all_rows.extend(r)
        all_catalog.extend(c)

    df = pd.DataFrame(all_rows)
    if args.start:
        df = df[df["date"] >= args.start]
    df = df.drop_duplicates(subset=["date", "series"]).sort_values(["series", "date"]).reset_index(drop=True)
    df.to_csv(SERIES_CSV, index=False, encoding="utf-8-sig")

    cat_df = pd.DataFrame(all_catalog)
    cat_df.to_csv(CATALOG_CSV, index=False, encoding="utf-8-sig")

    print(f"Saved {len(df)} rows to {SERIES_CSV.name}, {len(cat_df)} series to {CATALOG_CSV.name}")
    for _, row in cat_df.iterrows():
        cnt = len(df[df["series"] == row["series"]])
        print(f"  {row['series']}: {cnt} rows, last_date={row['last_date']}")


if __name__ == "__main__":
    main()
