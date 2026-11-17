"""Fetch global factors, US Treasury yields, and energy prices via yfinance and FRED."""
from pathlib import Path
import io
import pandas as pd
import requests
import yfinance as yf

OUT_DIR = Path(__file__).resolve().parent / "data"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def fetch_yfinance_series(tickers: dict[str, tuple[str, str]], start: str = "2010-01-01") -> pd.DataFrame:
    rows = []
    for series_name, (ticker, unit) in tickers.items():
        print(f"Fetching yfinance {ticker} -> {series_name}...")
        df = yf.download(ticker, start=start, progress=False, auto_adjust=False)
        if df.empty:
            print(f"  WARNING: {ticker} returned empty")
            continue
        if isinstance(df.columns, pd.MultiIndex):
            close = df["Close"][ticker]
        else:
            close = df["Close"]
        close = close.dropna()
        tmp = pd.DataFrame({
            "date": close.index.strftime("%Y-%m-%d"),
            "series": series_name,
            "value": close.values.astype(float),
            "unit": unit,
        })
        rows.append(tmp)
        print(f"  OK: {len(tmp)} rows ({tmp['date'].min()} ~ {tmp['date'].max()})")
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=["date", "series", "value", "unit"])


def fetch_fred_csv(series_map: dict[str, tuple[str, str]], start: str = "2010-01-01") -> pd.DataFrame:
    rows = []
    for series_name, (fred_id, unit) in series_map.items():
        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={fred_id}"
        print(f"Fetching FRED {fred_id} -> {series_name}...")
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text))
        date_col = df.columns[0]
        val_col = df.columns[1]
        df = df[df[date_col] >= start].copy()
        df[val_col] = pd.to_numeric(df[val_col], errors="coerce")
        df = df.dropna(subset=[val_col])
        tmp = pd.DataFrame({
            "date": df[date_col].astype(str),
            "series": series_name,
            "value": df[val_col].astype(float),
            "unit": unit,
        })
        rows.append(tmp)
        print(f"  OK: {len(tmp)} rows ({tmp['date'].min()} ~ {tmp['date'].max()})")
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=["date", "series", "value", "unit"])


def main():
    yf_tickers = {
        "dxy_d": ("DX-Y.NYB", "index"),
        "usdjpy_d": ("JPY=X", "JPY/USD"),
        "usdcny_d": ("CNY=X", "CNY/USD"),
        "usdcnh_fut_d": ("CNH=F", "CNH/USD"),
        "usdtwd_yf_d": ("TWD=X", "TWD/USD"),
        "wti_d": ("CL=F", "USD/bbl"),
        "brent_d": ("BZ=F", "USD/bbl"),
        "natgas_d": ("NG=F", "USD/MMBtu"),
    }
    fred_series = {
        "us_2y_d": ("DGS2", "%"),
        "us_10y_d": ("DGS10", "%"),
    }
    df_yf = fetch_yfinance_series(yf_tickers, start="2010-01-01")
    df_fred = fetch_fred_csv(fred_series, start="2010-01-01")
    df_all = pd.concat([df_yf, df_fred], ignore_index=True)
    out_path = OUT_DIR / "series_supplement_global.csv"
    df_all.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"\nSaved {len(df_all)} rows to {out_path}")


if __name__ == "__main__":
    main()
