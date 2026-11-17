"""階段 0 驗收：抽 5 個日期，用暴力法重算「當時已公布的最新值」，與 panel_daily 比對。"""
from pathlib import Path
import pandas as pd, numpy as np

MD = Path(__file__).resolve().parent / "data"
obs = pd.read_csv(MD / "panel_obs.csv", parse_dates=["date", "avail"])
daily = pd.read_csv(MD / "panel_daily.csv", parse_dates=["date"], index_col="date")
rng = np.random.default_rng(7)
dates = list(rng.choice(daily.loc["2016":"2025"].index, 4, replace=False)) + [pd.Timestamp("2025-05-02")]
bad = 0
for t in dates:
    t = pd.Timestamp(t)
    for n in [c for c in daily.columns if c in set(obs.series)]:
        g = obs[(obs.series == n) & (obs.avail <= t)]
        exp = g.sort_values(["avail", "date"]).iloc[-1]["value"] if len(g) else np.nan
        got = daily.at[t, n]
        if not (pd.isna(exp) and pd.isna(got)) and not np.isclose(exp, got):
            bad += 1; print("MISMATCH", t.date(), n, exp, got)
    print(t.date(), "ok")
g = obs[(obs.series == "tw_bop_ca_net_usd_m") & (obs.avail <= pd.Timestamp("2025-05-02"))]
print("2025-05-02 可用的最新國際收支期別:", g.date.max().date(), "（應為 2024-12-31）")
print("不一致筆數", bad)
