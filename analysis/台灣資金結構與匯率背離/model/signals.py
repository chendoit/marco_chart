"""急升狀態判斷（階段 4）共用函式：stage4_surge.py、stage5_backtest.py、daily_signal.py 都用這支。"""
from pathlib import Path
import numpy as np, pandas as pd, yaml

HERE = Path(__file__).resolve().parent
MD = HERE / "data"


def load_rules():
    return yaml.safe_load(open(HERE / "rules.yaml", encoding="utf-8"))


def past_pct(s: pd.Series, window: int, minp: int) -> pd.Series:
    """每日值在『過去 window 日（不含當日）』分布中的分位。"""
    arr = s.values.astype(float); out = np.full(len(arr), np.nan)
    for i in range(len(arr)):
        if np.isnan(arr[i]):
            continue
        w = arr[max(0, i - window):i]; w = w[~np.isnan(w)]
        if len(w) >= minp:
            out[i] = (w < arr[i]).mean()
    return pd.Series(out, index=s.index)


def load_daily():
    return pd.read_csv(MD / "panel_daily.csv", parse_dates=["date"], index_col="date")


def jpy_short_share(idx, weeks):
    """日圓空頭占比：公布日（報告日+3）對齊，3 年分位。回傳對齊到 idx 的 (share, pct)。"""
    c = pd.read_csv(MD / "cftc_jpy_cot.csv", encoding="utf-8-sig", parse_dates=["date"]).set_index("date")
    sh = (c["noncomm_short"] / c["open_interest"])
    pct = pd.Series([(sh.iloc[max(0, i - weeks):i] < sh.iloc[i]).mean() if i >= 52 else np.nan for i in range(len(sh))],
                    index=sh.index)
    av = sh.index + pd.Timedelta(days=3)
    f = lambda s: pd.Series(s.values, index=av).reindex(av.union(idx)).ffill().reindex(idx)
    return f(sh), f(pct)


def compute_surge(d: pd.DataFrame, R=None) -> pd.DataFrame:
    R = R or load_rules(); S = R["surge"]
    # 紐約收盤晚於台北收盤：台北 t 日只能看到紐約 t-1 日收盤（stage1 殘差回歸同日對齊，不受影響）
    d = d.copy()
    for c in ("dxy_d", "nasdaq_d", "sox_d"):
        d[c] = d[c].shift(1)
    out = pd.DataFrame(index=d.index)
    lp = np.log(d["usdtwd"])
    # --- 存量條件（各自分位，不合成）---
    m2 = d["cbc_m2_eom_twd_m"]; fxd = d["cbc_fx_deposits_eom_twd_m"]
    margin = d["twse_margin_purchase_balance_k_twd"] + d["tpex_margin_purchase_balance_k_twd"]
    fii_hold = d["sfb_fii_cum_net_inflow_usd_100m"]       # 外資持股的代理：累計淨匯入
    stocks = {"fx_deposit_to_m2": fxd / m2, "margin_balance": margin, "foreign_holding_proxy": fii_hold}
    for k, s in stocks.items():
        out[f"pct_{k}"] = past_pct(s, S["pct_window_days"], S["pct_min_days"])
    hi = S["stock_high_pct"]
    for k in stocks:
        out[f"hi_{k}"] = out[f"pct_{k}"] >= hi
    out["stock_ok"] = out[[f"hi_{k}" for k in stocks]].any(axis=1)
    out["stock_which"] = out.apply(lambda r: "、".join(k for k in stocks if r[f"hi_{k}"]), axis=1)
    # --- 觸發 ---
    F, A = S["fx_triggers"], S["asset_triggers"]
    chg = lambda s, n: (s / s.shift(n) - 1) * 100
    spread = d["us_2y_d"] - d["tw_ncd1y_auction_wavg_pct"]
    t = pd.DataFrame(index=d.index)
    t["dxy_drop"] = chg(d["dxy_d"], 20) <= -F["dxy_20d_drop_pct"]
    t["spread_shrink"] = (spread - spread.shift(20)) <= -F["spread_20d_shrink_pp"]
    t["twd_5d_up"] = (lp - lp.shift(5)) * 100 <= -F["twd_5d_appreciation_pct"]
    t["nasdaq_drop"] = chg(d["nasdaq_d"], 20) <= -A["nasdaq_20d_drop_pct"]
    t["sox_drop"] = chg(d["sox_d"], 20) <= -A["sox_20d_drop_pct"]
    t["jpy_up"] = (chg(d["usdjpy_d"], 5) <= -A["jpy_5d_appreciation_pct"]) | (chg(d["usdjpy_d"], 20) <= -A["jpy_20d_appreciation_pct"])
    t = t.fillna(False)
    fx_cols = ["dxy_drop", "spread_shrink", "twd_5d_up"]; as_cols = ["nasdaq_drop", "sox_drop", "jpy_up"]
    out = out.join(t)
    out["n_fx"] = t[fx_cols].sum(axis=1)
    # 資產端：那斯達克／費半算同一項（股市），日圓一項 → 資產端最多 2 項
    out["n_asset"] = (t["nasdaq_drop"] | t["sox_drop"]).astype(int) + t["jpy_up"].astype(int)
    out["n_trig"] = out["n_fx"] + out["n_asset"]
    out["trigger"] = (out["n_trig"] >= 2) & (out["n_fx"] >= 1)
    out["trig_which"] = out.apply(lambda r: "、".join(c for c in fx_cols + as_cols if r[c]), axis=1)
    # --- 升級條件 ---
    U = S["upgrade"]
    vol = np.log(d["usdtwd"]).diff().rolling(60).std() * np.sqrt(252) * 100
    out["vol60"] = vol
    out["pct_vol60"] = past_pct(vol, S["pct_window_days"], S["pct_min_days"])
    out["up_vol"] = out["pct_vol60"] <= U["vol_low_pct"]
    sh, shp = jpy_short_share(d.index, U["jpy_short_window_weeks"])
    out["jpy_short_share"] = sh; out["pct_jpy_short"] = shp
    out["up_jpy"] = shp >= U["jpy_short_high_pct"]
    base = (out["trigger"] & out["stock_ok"]).astype(int)
    out["level"] = np.where(base == 1, np.minimum(1 + out["up_vol"].astype(int) + out["up_jpy"].astype(int), S["max_level"]), 0)
    out["trigger_only"] = out["trigger"] & ~out["stock_ok"]
    return out
