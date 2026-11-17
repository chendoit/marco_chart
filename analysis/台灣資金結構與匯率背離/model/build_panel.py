"""階段 0：合併所有 series 成日頻／月頻寬表，依公布延遲位移，只用當時已公布的數字。

產出（model/data/）：
  panel_daily.csv     index=台北交易日（以 USD/TWD 有報價日為準），欄=各 series，值=該日收盤時已公布的最新值
  panel_monthly.csv   index=月底，值=月底當天已公布的最新值（as-of），另含月加總欄
  panel_manifest.csv  每欄起訖日、缺值率、公布延遲天數
  panel_obs.csv       原始觀測 + avail_date（核對用）
"""
from pathlib import Path
import pandas as pd, numpy as np

ROOT = Path(__file__).resolve().parents[1]
MD = Path(__file__).resolve().parent / "data"
R = ROOT / "research"
START = "2010-01-01"

# 公布延遲：avail = 觀測期末日 + lag（天）。日資料 lag=0（盤後訊號，隔日才動作）。
LAG = {
    "usdtwd_close_cbc": 0, "usdtwd_yf_d": 0, "kr_usdkrw_d": 0, "dxy_d": 0, "usdjpy_d": 0, "usdcny_d": 0,
    "usdcnh_fut_d": 0, "us_2y_d": 1, "us_10y_d": 1, "us_3m_d": 1, "wti_d": 0, "brent_d": 0, "natgas_d": 0,
    "nasdaq_d": 0, "sox_d": 0,
    "twse_insti_foreign_ex_dealer_net_twd": 0, "tpex_insti_foreign_ex_dealer_net_twd": 0,
    "twse_margin_purchase_balance_k_twd": 0, "tpex_margin_purchase_balance_k_twd": 0,
    "kr_policy_rate_d": 7, "tw_ncd1y_auction_wavg_pct": 0, "tw_gov10y_auction_wavg_yield_pct": 0,
    "bot_usdtwd_implied_cost_90d_pct": 0, "bot_usdtwd_implied_cost_30d_pct": 0, "bot_usdtwd_swap_90d": 0,
    "tv_gomarkets_usdtwd_ndf_d": 0,
    "tw_fx_reserves_usd_m": 7, "tw_cbc_ncd_balance_twd_m": 25, "cbc_m2_eom_twd_m": 25,
    "cbc_fx_deposits_eom_twd_m": 25, "banking_db_fx_deposits_twd_m": 50, "tw_neer_bis_broad": 40,
    "tw_exports_usd_m": 9, "tw_imports_usd_m": 9, "tw_trade_balance_usd_m": 9,
    "sfb_fii_net_inflow_usd_100m": 12, "sfb_fii_cum_net_inflow_usd_100m": 12, "kr_cpi_yoy_m": 35,
    "jp_3m_rate_m": 45, "kr_3m_rate_m": 45, "jp_call_rate_m": 45,
    "bop": 55,    # 國際收支：季末 + 55 天
    "cftc": 3,    # 週二報告、週五公布
}
MONTHLY = {"tw_fx_reserves_usd_m", "tw_cbc_ncd_balance_twd_m", "cbc_m2_eom_twd_m", "cbc_fx_deposits_eom_twd_m",
           "banking_db_fx_deposits_twd_m", "tw_neer_bis_broad", "tw_exports_usd_m", "tw_imports_usd_m",
           "tw_trade_balance_usd_m", "sfb_fii_net_inflow_usd_100m", "sfb_fii_cum_net_inflow_usd_100m", "kr_cpi_yoy_m", "jp_3m_rate_m",
           "kr_3m_rate_m", "jp_call_rate_m"}
# 面板只保留模型會用到的 series（其餘 r1~r4 細項不進寬表）
KEEP = set(LAG) - {"bop", "cftc"}


def load_obs() -> pd.DataFrame:
    parts = []
    for f in list(R.glob("*/series_r*.csv")) + list(MD.glob("series_supplement_*.csv")):
        parts.append(pd.read_csv(f, encoding="utf-8-sig", usecols=["date", "series", "value"]))
    d = pd.concat(parts, ignore_index=True)
    d["date"] = pd.to_datetime(d["date"])
    d = d.dropna(subset=["value"]).drop_duplicates(["series", "date"], keep="last")
    d["src"] = ""

    # 國際收支細項（季末日、series_id 欄）。既有 tw_bop_*（季初日）改季末；經常帳只留新檔一條。
    b = pd.read_csv(MD / "bop_income_tw.csv", encoding="utf-8-sig", usecols=["date", "series_id", "value"])
    b = b.rename(columns={"series_id": "series"}).dropna(subset=["value"])
    b["date"] = pd.to_datetime(b["date"]); b["src"] = "bop"
    old = d[d.series.str.startswith("tw_bop_")].copy()
    d = d[~d.series.str.startswith("tw_bop_")]
    old["date"] = old["date"] + pd.offsets.QuarterEnd(0)
    old = old[~old.series.isin(set(b.series)) & (old.series != "tw_bop_current_account_usd_m")]
    old["src"] = "bop"
    d = d[d.series.isin(KEEP)]
    d = pd.concat([d, old, b], ignore_index=True)

    c = pd.read_csv(MD / "cftc_jpy_cot.csv", encoding="utf-8-sig")
    c["date"] = pd.to_datetime(c["date"])
    for col, name in [("noncomm_long", "cftc_jpy_nc_long"), ("noncomm_short", "cftc_jpy_nc_short"),
                      ("open_interest", "cftc_jpy_oi")]:
        x = c[["date", col]].rename(columns={col: "value"}); x["series"] = name; x["src"] = "cftc"
        d = pd.concat([d, x], ignore_index=True)
    return d


def avail_date(series, dates, src):
    if src == "bop":
        return dates + pd.Timedelta(days=LAG["bop"])
    if src == "cftc":
        return dates + pd.Timedelta(days=LAG["cftc"])
    if series in MONTHLY:
        dates = dates + pd.offsets.MonthEnd(0)   # 月資料日期為月初，期末=月底
    return dates + pd.Timedelta(days=LAG.get(series, 0))


def asof(g: pd.DataFrame, idx):
    g = g.sort_values(["avail", "date"]).drop_duplicates("avail", keep="last").set_index("avail")["value"]
    return g.reindex(g.index.union(idx)).ffill().reindex(idx)


def main():
    d = load_obs()
    out = []
    for (s, src), g in d.groupby(["series", "src"]):
        g = g.copy(); g["avail"] = avail_date(s, g["date"], src); out.append(g)
    obs = pd.concat(out, ignore_index=True)
    obs.to_csv(MD / "panel_obs.csv", index=False, encoding="utf-8-sig")

    cbc = obs[obs.series == "usdtwd_close_cbc"].set_index("date")["value"].sort_index()
    yf_ = obs[obs.series == "usdtwd_yf_d"].set_index("date")["value"].sort_index()
    ov = cbc.index.intersection(yf_.index)[-120:]
    ratio = float((cbc[ov] / yf_[ov]).median())
    tail = yf_[yf_.index > cbc.index.max()] * ratio
    spot = pd.concat([cbc, tail]).loc[START:]
    spot = spot[~spot.index.duplicated()]
    print(f"USD/TWD 央行收盤至 {cbc.index.max().date()}，Yahoo 接續 {len(tail)} 日（比例 {ratio:.4f}）")

    idx = spot.index
    names = sorted(n for n in obs.series.unique() if n not in ("usdtwd_close_cbc", "usdtwd_yf_d"))
    daily = pd.DataFrame(index=idx)
    daily["usdtwd"] = spot
    for n in names:
        daily[n] = asof(obs[obs.series == n], idx)
    fii = obs[obs.series == "twse_insti_foreign_ex_dealer_net_twd"].set_index("date")["value"].reindex(idx)
    fii2 = obs[obs.series == "tpex_insti_foreign_ex_dealer_net_twd"].set_index("date")["value"].reindex(idx)
    daily["fii_net_twd_daily"] = (fii.fillna(0) + fii2.fillna(0)).where(fii.notna())  # 當日值，不 ffill；2018 前不含上櫃
    daily.to_csv(MD / "panel_daily.csv", encoding="utf-8-sig", index_label="date")

    me = pd.date_range(START, idx.max(), freq="ME")
    mon = pd.DataFrame(index=me)
    mon["usdtwd"] = spot.reindex(spot.index.union(me)).ffill().reindex(me)
    for n in names:
        mon[n] = asof(obs[obs.series == n], me)
    mon["fii_net_twd_month"] = daily["fii_net_twd_daily"].resample("ME").sum(min_count=5).reindex(me)
    mon.to_csv(MD / "panel_monthly.csv", encoding="utf-8-sig", index_label="date")

    rows = []
    for n in names:
        g = obs[obs.series == n]; src = g.src.iloc[0]
        lag = LAG["bop"] if src == "bop" else LAG["cftc"] if src == "cftc" else LAG.get(n)
        rows.append({"series": n, "first": g.date.min().date(), "last": g.date.max().date(), "n_obs": len(g),
                     "lag_days": lag, "daily_missing_pct": round(daily[n].isna().mean() * 100, 1)})
    rows.append({"series": "usdtwd", "first": spot.index.min().date(), "last": spot.index.max().date(),
                 "n_obs": len(spot), "lag_days": 0, "daily_missing_pct": 0.0})
    man = pd.DataFrame(rows)
    man.to_csv(MD / "panel_manifest.csv", index=False, encoding="utf-8-sig")
    print(f"daily {daily.shape}  monthly {mon.shape}")
    print("未設定延遲:", list(man[man.lag_days.isna()].series))


if __name__ == "__main__":
    main()
