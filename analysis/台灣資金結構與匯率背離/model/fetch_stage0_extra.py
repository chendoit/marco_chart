"""階段 0 補抓：那斯達克／費半日線（yfinance）、日本短率（FRED 月頻 3M 銀行間）、美國 3M。"""
from pathlib import Path
import io, requests, pandas as pd, yfinance as yf

OUT = Path(__file__).resolve().parent / "data" / "series_supplement_extra.csv"
rows = []

for tkr, name in [("^IXIC", "nasdaq_d"), ("^SOX", "sox_d")]:
    h = yf.download(tkr, start="2010-01-01", progress=False, auto_adjust=False)
    s = h["Close"].squeeze().dropna()
    rows += [{"date": d.strftime("%Y-%m-%d"), "series": name, "value": float(v), "unit": "index"} for d, v in s.items()]
    print(name, len(s), s.index.min().date(), s.index.max().date())

# FRED 免 key CSV
for sid, name in [("IR3TIB01JPM156N", "jp_3m_rate_m"), ("IR3TIB01KRM156N", "kr_3m_rate_m"),
                  ("IRSTCI01JPM156N", "jp_call_rate_m"), ("DGS3MO", "us_3m_d")]:
    try:
        r = requests.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}", timeout=60)
        r.raise_for_status()
        d = pd.read_csv(io.StringIO(r.text))
        d.columns = ["date", "v"]
        d["v"] = pd.to_numeric(d["v"], errors="coerce")
        d = d.dropna()
        d = d[d.date >= "2010-01-01"]
        rows += [{"date": a, "series": name, "value": float(b), "unit": "%"} for a, b in zip(d.date, d.v)]
        print(name, len(d), d.date.min(), d.date.max())
    except Exception as e:
        print("FAIL", sid, e)

pd.DataFrame(rows).to_csv(OUT, index=False, encoding="utf-8-sig")
print("saved", OUT)
