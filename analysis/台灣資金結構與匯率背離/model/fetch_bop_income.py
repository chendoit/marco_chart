"""Fetch Taiwan BOP current account & primary income detail series from CBC (BPP2Q01)."""
import json
from pathlib import Path

import pandas as pd
import requests

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "raw"
OUT_CSV = BASE_DIR / "bop_income_tw.csv"

SOURCE_URL = "https://cpx.cbc.gov.tw/api/DataAPI/Get?FileName=BPP2Q01"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; MacroResearchBot/1.0)"}

# Mapping: CBC column name -> (series_id, series_name)
COL_MAP: dict[str, tuple[str, str]] = {
    "經常帳-淨額": ("tw_bop_ca_net_usd_m", "國際收支-經常帳-淨額"),
    "商品-淨額": ("tw_bop_goods_net_usd_m", "國際收支-商品-淨額"),
    "商品-收入": ("tw_bop_goods_credit_usd_m", "國際收支-商品-出口(收入)"),
    "商品-支出": ("tw_bop_goods_debit_usd_m", "國際收支-商品-進口(支出)"),
    "服務-淨額": ("tw_bop_services_net_usd_m", "國際收支-服務-淨額"),
    "服務-收入": ("tw_bop_services_credit_usd_m", "國際收支-服務-收入"),
    "服務-支出": ("tw_bop_services_debit_usd_m", "國際收支-服務-支出"),
    "服務-運輸-淨額": ("tw_bop_services_transport_net_usd_m", "國際收支-服務-運輸-淨額"),
    "服務-旅行-淨額": ("tw_bop_services_travel_net_usd_m", "國際收支-服務-旅行-淨額"),
    "服務-其他服務-淨額": ("tw_bop_services_other_net_usd_m", "國際收支-服務-其他服務-淨額"),
    "服務-加工服務-淨額": ("tw_bop_services_manufacturing_net_usd_m", "國際收支-服務-加工服務-淨額"),
    "服務-維修服務-淨額": ("tw_bop_services_maintenance_net_usd_m", "國際收支-服務-維修服務-淨額"),
    "初次所得-淨額": ("tw_bop_primary_income_net_usd_m", "國際收支-初次所得-淨額"),
    "初次所得-收入": ("tw_bop_primary_income_credit_usd_m", "國際收支-初次所得-收入"),
    "初次所得-支出": ("tw_bop_primary_income_debit_usd_m", "國際收支-初次所得-支出"),
    "初次所得-投資所得-淨額": ("tw_bop_inv_income_net_usd_m", "國際收支-初次所得-投資所得-淨額"),
    "初次所得-投資所得-收入": ("tw_bop_inv_income_credit_usd_m", "國際收支-初次所得-投資所得-收入"),
    "初次所得-投資所得-支出": ("tw_bop_inv_income_debit_usd_m", "國際收支-初次所得-投資所得-支出"),
    "初次所得-投資所得-直接投資所得-淨額": ("tw_bop_fdi_income_net_usd_m", "國際收支-初次所得-直接投資所得-淨額"),
    "初次所得-投資所得-直接投資所得-收入": ("tw_bop_fdi_income_credit_usd_m", "國際收支-初次所得-直接投資所得-收入"),
    "初次所得-投資所得-直接投資所得-支出": ("tw_bop_fdi_income_debit_usd_m", "國際收支-初次所得-直接投資所得-支出"),
    "初次所得-投資所得-直接投資所得-股權及投資基金所得-再投資盈餘-淨額": (
        "tw_bop_reinvested_earnings_net_usd_m",
        "國際收支-初次所得-直接投資-再投資盈餘-淨額",
    ),
    "初次所得-投資所得-直接投資所得-股權及投資基金所得-再投資盈餘-收入": (
        "tw_bop_reinvested_earnings_credit_usd_m",
        "國際收支-初次所得-直接投資-再投資盈餘-收入",
    ),
    "初次所得-投資所得-直接投資所得-股權及投資基金所得-再投資盈餘-支出": (
        "tw_bop_reinvested_earnings_debit_usd_m",
        "國際收支-初次所得-直接投資-再投資盈餘-支出",
    ),
    "初次所得-投資所得-證券投資所得-淨額": ("tw_bop_portfolio_income_net_usd_m", "國際收支-初次所得-證券投資所得-淨額"),
    "初次所得-投資所得-其他投資所得-淨額": ("tw_bop_other_inv_income_net_usd_m", "國際收支-初次所得-其他投資所得-淨額"),
    "二次所得-淨額": ("tw_bop_secondary_income_net_usd_m", "國際收支-二次所得-淨額"),
}


def parse_quarter_to_end_date(q_str: str) -> str:
    """Convert '1984Q1' to quarter-end ISO date '1984-03-31'."""
    year = q_str[:4]
    q = int(q_str[-1])
    end_md = {1: "03-31", 2: "06-30", 3: "09-30", 4: "12-31"}[q]
    return f"{year}-{end_md}"


def fetch_raw() -> dict:
    """Download BPP2Q01 JSON from CBC API and overwrite raw/cbc_bpp2q01.json."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    resp = requests.get(SOURCE_URL, headers=HEADERS, timeout=60)
    resp.raise_for_status()
    cache_path = RAW_DIR / "cbc_bpp2q01.json"
    cache_path.write_bytes(resp.content)
    return json.loads(resp.content.decode("utf-8"))


def verify_identity(df: pd.DataFrame) -> None:
    """Verify Goods + Services + Primary + Secondary == Current Account within 1%."""
    wide = df.pivot(index="date", columns="series_id", values="value")
    required = [
        "tw_bop_ca_net_usd_m",
        "tw_bop_goods_net_usd_m",
        "tw_bop_services_net_usd_m",
        "tw_bop_primary_income_net_usd_m",
        "tw_bop_secondary_income_net_usd_m",
    ]
    sub = wide[required].dropna()
    comp_sum = (
        sub["tw_bop_goods_net_usd_m"]
        + sub["tw_bop_services_net_usd_m"]
        + sub["tw_bop_primary_income_net_usd_m"]
        + sub["tw_bop_secondary_income_net_usd_m"]
    )
    abs_diff = (comp_sum - sub["tw_bop_ca_net_usd_m"]).abs()
    pct_diff = (abs_diff / sub["tw_bop_ca_net_usd_m"].abs()) * 100.0
    max_abs = float(abs_diff.max())
    max_pct = float(pct_diff.max())
    print(f"Identity check ({len(sub)} quarters): max_abs_diff={max_abs:.6f}, max_pct_diff={max_pct:.6f}%")
    if max_pct > 1.0:
        raise AssertionError(f"Current account identity failed: max_pct_diff={max_pct:.4f}% > 1%")


def main() -> None:
    payload = fetch_raw()
    cols = [c["data"] for c in payload["data"]["structure"]["Table1"]]

    missing_cols = [c for c in COL_MAP if c not in cols]
    if missing_cols:
        raise KeyError(f"Expected columns missing from BPP2Q01: {missing_cols}")

    idx_to_meta = {i + 1: COL_MAP[name] for i, name in enumerate(cols) if name in COL_MAP}

    rows = []
    for rec in payload["data"]["dataSets"]:
        dt = parse_quarter_to_end_date(rec[0])
        for idx, (sid, sname) in idx_to_meta.items():
            val_str = rec[idx]
            if val_str in ("─", "-", "", None):
                continue
            try:
                val = float(val_str)
            except ValueError:
                continue
            rows.append(
                {
                    "date": dt,
                    "series_id": sid,
                    "series_name": sname,
                    "value": val,
                    "unit": "百萬美元",
                    "source_url": SOURCE_URL,
                }
            )

    df = pd.DataFrame(rows, columns=["date", "series_id", "series_name", "value", "unit", "source_url"])
    df = df.sort_values(["series_id", "date"]).reset_index(drop=True)

    dups = df.duplicated(subset=["series_id", "date"]).sum()
    if dups > 0:
        raise AssertionError(f"Duplicate (series_id, date) rows found: {dups}")

    verify_identity(df)
    df.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")

    print(
        f"Wrote {len(df)} rows across {df['series_id'].nunique()} series "
        f"({df['date'].min()} to {df['date'].max()}) -> {OUT_CSV}"
    )


if __name__ == "__main__":
    main()
