"""Fetch Taiwan FX reserves monthly series from CBC DataAPI (EF07M01)."""
from pathlib import Path
import pandas as pd
import requests

OUT_DIR = Path(__file__).resolve().parent / "data"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main():
    url = "https://cpx.cbc.gov.tw/api/DataAPI/Get?FileName=EF07M01"
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    data = r.json()
    ds = data["data"]["dataSets"]
    rows = []
    for row in ds:
        ym = str(row[0])
        if "M" not in ym:
            continue
        y, m = ym.split("M")
        dt = f"{y}-{int(m):02d}-01"
        val_str = str(row[4]).strip()
        if val_str in ("", "-", "..."):
            continue
        rows.append({
            "date": dt,
            "series": "tw_fx_reserves_usd_m",
            "value": float(val_str.replace(",", "")),
            "unit": "百萬美元",
        })
    df = pd.DataFrame(rows)
    out_path = OUT_DIR / "series_supplement_cbc.csv"
    df.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"Saved {len(df)} rows ({df['date'].min()} ~ {df['date'].max()}) to {out_path}")


if __name__ == "__main__":
    main()
