"""每日輸出一列：日期、壓力分數、三狀態機率、主要貢獻因子、急升預警、資料新鮮度、事件旗標。

前置：build_panel.py → stage1_residual.py → stage23_score.py（月分數）。本檔不抓資料，只讀 panel。
用法：  venv\\Scripts\\python.exe daily_signal.py [--date YYYY-MM-DD]
輸出：  data/daily_signal.csv（以日期 upsert）、stdout 摘要。推播未接（rules.yaml notify.enabled=false）。
"""
import argparse
from pathlib import Path
import numpy as np, pandas as pd
from signals import compute_surge, load_daily, load_rules
from stage5_backtest import walk, STATES, bucket

HERE = Path(__file__).resolve().parent
MD = HERE / "data"
FRESH = {"國際收支": "tw_bop_ca_net_usd_m", "外匯存底": "tw_fx_reserves_usd_m", "NCD餘額": "tw_cbc_ncd_balance_twd_m",
         "外幣存款": "cbc_fx_deposits_eom_twd_m", "貿易": "tw_trade_balance_usd_m", "NCD標售利率": "tw_ncd1y_auction_wavg_pct",
         "日本短率": "jp_3m_rate_m", "韓國短率": "kr_3m_rate_m", "日圓CFTC": "cftc_jpy_nc_short"}


def event_flag(date, R):
    ev = R["events"]; end = date + pd.tseries.offsets.BDay(ev["lookahead_trading_days"])
    hits = []
    for nm, key in [("FOMC", "fomc"), ("台灣央行理監事會(推估)", "cbc_tw")]:
        for s in ev[key]:
            t = pd.Timestamp(s)
            if date < t <= end:
                hits.append(f"{nm} {t.date()}")
    return "；".join(hits)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--date"); a = ap.parse_args()
    R = load_rules(); d = load_daily()
    date = pd.Timestamp(a.date) if a.date else d.index.max()
    d = d.loc[:date]; date = d.index.max()
    F = pd.read_csv(MD / "monthly_score.csv", parse_dates=["date"], index_col="date")
    obs = pd.read_csv(MD / "panel_obs.csv", parse_dates=["date", "avail"])

    # 月頻因子：取「已完整的最後一個月底」；外資因子改用每日更新的近 21 日累計
    last_me = F.index[F.index <= date - pd.Timedelta(days=1)].max()
    row = F.loc[last_me]
    S = R["score"]
    f = d["fii_net_twd_daily"].fillna(0)
    roll = -f.rolling(S["daily_fii_window_days"]).sum()
    hist = roll.iloc[-S["daily_fii_z_days"] - 1:-1]
    z_fii = float(np.clip((roll.iloc[-1] - hist.mean()) / hist.std(), -3, 3))
    fac = {"外資賣超(近21日)": z_fii, "能源帳單": row.f_energy, "利差組": row.g_spread,
           "結匯×順差": row.f_settle_new, "結構背景": row.f_struct}
    ok = {k: v for k, v in fac.items() if pd.notna(v)}
    score = np.mean(list(ok.values())) if len(ok) == len(fac) else np.nan
    mult = row.buffer_mult
    score_buf = score * mult if score > 0 else score
    # 機率：用最近月底以前、已實現的標籤；桶用今日分數
    F2 = F.copy(); F2.loc[date, ["score_buf"]] = score_buf    # 讓 walk 能為今日算桶
    p = {s: np.nan for s in STATES}
    lab_hist = F.dropna(subset=["fut20_total", "fut60_total"]).copy()
    if pd.notna(score_buf):
        tmp = F.copy(); tmp.loc[date] = np.nan; tmp.loc[date, "score_buf"] = score_buf
        tmp.loc[date, ["fut20_total", "fut60_total"]] = 0.0     # 佔位，只為通過 dropna；標籤不被使用
        w = walk(tmp, "score_buf", R, str(date.date())[:7] + "-01")
        if date in w.index:
            p = {s: float(w.loc[date, f"p_{s}"]) for s in STATES}
    # 急升預警
    sg = compute_surge(d, R).iloc[-1]
    if sg["level"] >= 1:
        sg_all = compute_surge(d, R)
        lp = np.log(d["usdtwd"]); fmin = pd.concat([(lp.shift(-k) - lp) * 100 for k in range(1, 21)], axis=1).min(axis=1)
        hist_ok = sg_all[(sg_all.level >= 1)].index.intersection(fmin.dropna().index)
        p_alert = float((fmin.loc[hist_ok] <= -R["states"]["surge_20d_down_pct"]).mean()) if len(hist_ok) else np.nan
        if pd.notna(p_alert) and pd.notna(p["急升"]):
            rest = 1 - p["急升"]; p = {s: (p[s] * (1 - p_alert) / rest if s != "急升" else p_alert) for s in STATES}
    top = sorted(ok.items(), key=lambda kv: -abs(kv[1]))[:2]
    fresh = {}
    for nm, sname in FRESH.items():
        g = obs[(obs.series == sname) & (obs.avail <= date)]
        fresh[nm] = str(g.date.max().date())[:7] if len(g) else "無"
    out = {"date": date.date(), "usdtwd": round(float(d.usdtwd.iloc[-1]), 3),
           "score": round(score, 2) if pd.notna(score) else np.nan, "score_buf": round(score_buf, 2) if pd.notna(score_buf) else np.nan,
           "buffer_mult": round(mult, 2),
           "p_surge": round(p["急升"], 3) if pd.notna(p["急升"]) else np.nan, "p_drift": round(p["緩貶"], 3) if pd.notna(p["緩貶"]) else np.nan,
           "p_range": round(p["區間"], 3) if pd.notna(p["區間"]) else np.nan,
           "surge_level": int(sg.level), "surge_trigger": sg.trig_which, "surge_stock": sg.stock_which,
           "surge_upgrade": "、".join(x for x, c in [("低波動", sg.up_vol), ("日圓空頭擁擠", sg.up_jpy)] if c),
           "top_factors": "；".join(f"{k} {v:+.2f}" for k, v in top),
           "event_flag": event_flag(date, R), "freshness": "；".join(f"{k}:{v}" for k, v in fresh.items()),
           "blind_spot": "壽險避險部位無序列；央行容忍區間未知"}
    path = MD / "daily_signal.csv"
    df = pd.DataFrame([out])
    if path.exists():
        old = pd.read_csv(path, encoding="utf-8-sig"); old = old[old.date != str(out["date"])]
        df = pd.concat([old, df], ignore_index=True)
    df.to_csv(path, index=False, encoding="utf-8-sig")
    print(f"[{out['date']}] USD/TWD {out['usdtwd']}  壓力分數 {out['score']}（含緩衝 {out['score_buf']}，×{out['buffer_mult']}）")
    print(f"  三狀態機率：急升 {out['p_surge']}／緩貶 {out['p_drift']}／區間 {out['p_range']}")
    print(f"  急升預警 level {out['surge_level']}  觸發：{out['surge_trigger'] or '—'}  存量：{out['surge_stock'] or '—'}  升級：{out['surge_upgrade'] or '—'}")
    print(f"  主要貢獻：{out['top_factors']}")
    print(f"  事件旗標：{out['event_flag'] or '—'}")
    print(f"  資料新鮮度：{out['freshness']}")


if __name__ == "__main__":
    main()
