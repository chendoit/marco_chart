"""Fetch long-history Taiwan monthly customs trade statistics from MOF (web02.mof.gov.tw, table i9101)."""
import argparse
import csv
import io
import re
from pathlib import Path

import pandas as pd
import requests

OUT_DIR = Path(__file__).resolve().parent / "data"
OUT_CSV = OUT_DIR / "series_supplement_trade.csv"

FORM_URL = "https://web02.mof.gov.tw/njswww/WebMain.aspx?sys=210&kind=21&type=1&funid=i9101&cycle=4&outmode=0"
EXPORT_URL_TEMPLATE = (
    "https://web02.mof.gov.tw/njswww/webMain.aspx"
    "?sys=220&ym={ym_start}&ymt={ym_end}&kind=21&type=1&funid=i9101"
    "&cycle=1&outmode=2&compmode=0&outkind=1"
    "&fldlst=11&codlst0=11001001"
)
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; MacroResearchBot/1.0)"}

# CSV columns (outkind=1, fldlst=11, codlst0=11001001):
# col 0: 統計期 (e.g. "99年 1月")
# col 1..4: 按美元計算 -> 貿易總值, 出口總值, 進口總值, 出(入)超 (單位: 百萬美元)
# col 5..8: 按新臺幣計算 -> 貿易總值, 出口總值, 進口總值, 出(入)超 (單位: 百萬新台幣)
COLUMN_SPECS = [
    (2, "tw_exports_usd_m", "百萬美元"),
    (3, "tw_imports_usd_m", "百萬美元"),
    (4, "tw_trade_balance_usd_m", "百萬美元"),
    (6, "tw_exports_twd_m", "百萬新台幣"),
    (7, "tw_imports_twd_m", "百萬新台幣"),
    (8, "tw_trade_balance_twd_m", "百萬新台幣"),
]


def discover_latest_ym(timeout: int = 30) -> str:
    """Fetch the i9101 query form to discover the latest available ROC year-month (e.g. '11510')."""
    resp = requests.get(FORM_URL, headers=HEADERS, timeout=timeout)
    resp.raise_for_status()
    m = re.search(r"setYmList\([^,]+,[^,]+,'[^']+','(\d+)'", resp.text)
    if not m:
        raise RuntimeError("Could not discover latest ym from MOF i9101 form page")
    return m.group(1)


def ad_to_roc_ym(date_str: str) -> str:
    """Convert 'YYYY-MM' or 'YYYY-MM-DD' to ROC 'YYYMM' (e.g. '2010-01-01' -> '9901')."""
    parts = date_str.split("-")
    ad_y, m = int(parts[0]), int(parts[1])
    roc_y = ad_y - 1911
    return f"{roc_y}{m:02d}"


def parse_roc_ym_label(label: str) -> str | None:
    """Parse '99年 1月' or '115年 10月' to 'YYYY-MM-01'."""
    m = re.match(r"^\s*(\d+)\s*年\s*(\d+)\s*月\s*$", label)
    if not m:
        return None
    roc_y, month = int(m.group(1)), int(m.group(2))
    ad_y = roc_y + 1911
    return f"{ad_y:04d}-{month:02d}-01"


def fetch_mof_trade_long(ym_start: str = "6001", ym_end: str | None = None, timeout: int = 60) -> pd.DataFrame:
    """Download and parse MOF i9101 monthly customs trade statistics (general trade system)."""
    if ym_end is None:
        ym_end = discover_latest_ym(timeout=timeout)
    url = EXPORT_URL_TEMPLATE.format(ym_start=ym_start, ym_end=ym_end)
    resp = requests.get(url, headers=HEADERS, timeout=timeout)
    resp.raise_for_status()

    text = resp.content.decode("cp950", errors="replace")
    reader = csv.reader(io.StringIO(text))

    rows = []
    for row in reader:
        if not row or len(row) < 9:
            continue
        dt = parse_roc_ym_label(row[0])
        if dt is None:
            continue
        for col_idx, series_name, unit in COLUMN_SPECS:
            raw_val = row[col_idx].strip().replace(",", "")
            if raw_val in ("", "-", "─", "...", "NA"):
                continue
            rows.append({
                "date": dt,
                "series": series_name,
                "value": float(raw_val),
                "unit": unit,
            })

    df = pd.DataFrame(rows, columns=["date", "series", "value", "unit"])
    if not df.empty:
        df = df.drop_duplicates(subset=["date", "series"]).sort_values(["series", "date"]).reset_index(drop=True)
    return df


def check_quality(df: pd.DataFrame) -> None:
    """Print data quality summary including date range, row counts, and missing months."""
    print(f"Total rows: {len(df)}")
    for series_name, grp in df.groupby("series", sort=False):
        dts = pd.to_datetime(grp["date"]).sort_values()
        expected = pd.date_range(dts.min(), dts.max(), freq="MS")
        missing = sorted(set(expected) - set(dts))
        unit = grp["unit"].iloc[0]
        print(
            f"  {series_name} ({unit}): {len(grp)} rows, "
            f"{dts.min().strftime('%Y-%m-%d')} ~ {dts.max().strftime('%Y-%m-%d')}, "
            f"missing_months={len(missing)}"
        )
        if missing:
            print(f"    Missing: {[d.strftime('%Y-%m-%d') for d in missing[:10]]}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch long-history Taiwan monthly trade data from MOF i9101.")
    parser.add_argument("--start", type=str, default=None, help="Optional filter start date (YYYY-MM-DD), e.g. 2010-01-01")
    args = parser.parse_args()

    ym_start = ad_to_roc_ym(args.start) if args.start else "6001"
    df = fetch_mof_trade_long(ym_start=ym_start)
    if args.start:
        df = df[df["date"] >= args.start].reset_index(drop=True)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")
    print(f"Saved {OUT_CSV}")
    check_quality(df)


if __name__ == "__main__":
    main()
