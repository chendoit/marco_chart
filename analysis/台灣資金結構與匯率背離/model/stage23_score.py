"""階段 2、3：月頻淨買壓分數（等權、不擬合）與央行吸收／NCD 緩衝。

所有輸入取自 panel_monthly.csv（月底 as-of，已含公布延遲）。z 分數視窗 36 個月（min 24），只用過去資料。
正值＝美元買壓（USD/TWD 上升）。輸出：data/monthly_score.csv、reports/stage23.md
"""
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
MD = HERE / "data"; RP = HERE / "reports"; RP.mkdir(exist_ok=True)
ROOT = HERE.parent
from signals import load_rules
_R = load_rules()["score"]
NON_USD_SHARE = _R["non_usd_reserve_share"]   # 外匯存底非美元資產比重的粗估（假設，非資料）
BUF_K = _R["buffer_slope"]                    # 緩衝係數斜率（不擬合）
Z_W, Z_MP = _R["z_window_months"], _R["z_min_months"]


def z36(s, w=Z_W, mp=Z_MP):
    m = s.rolling(w, min_periods=mp).mean().shift(1)    # 只用過去：視窗不含當月，避免當月自己拉動基準
    sd = s.rolling(w, min_periods=mp).std().shift(1)
    return ((s - m) / sd).clip(-3, 3)


def quarterly_settle(obs):
    """結匯比例代理（季頻，落後 55 天）：新（商品+服務順差分母、FDI 扣再投資盈餘）與舊（經常帳分母）。"""
    q = obs[obs.series.str.startswith("tw_bop")].pivot_table(index="date", columns="series", values="value")
    av = obs[obs.series.str.startswith("tw_bop")].groupby("date")["avail"].max()
    g = lambda c: q[c]
    reinv = g("tw_bop_reinvested_earnings_credit_usd_m").fillna(0)       # 1996 前缺，不扣（分子偏高）
    asset_cash = g("tw_bop_fdi_asset_usd_m") - reinv + g("tw_bop_trade_credit_private_asset_usd_m")
    asset_raw = g("tw_bop_fdi_asset_usd_m") + g("tw_bop_trade_credit_private_asset_usd_m")
    gs = g("tw_bop_goods_net_usd_m") + g("tw_bop_services_net_usd_m")
    ca = g("tw_bop_ca_net_usd_m")
    s4 = lambda x: x.rolling(4).sum()
    out = pd.DataFrame({
        "settle_new": (1 - s4(asset_cash) / s4(gs)).clip(-1, 1.5),
        "settle_old": (1 - s4(asset_raw) / s4(ca)).clip(-1, 1.5),
        "struct_bg": (s4(asset_raw) / s4(ca)).clip(-1, 3),
    })
    out["avail"] = av
    return out.dropna(subset=["avail"])


def asof(df, idx):
    df = df.set_index("avail").sort_index()
    return df.reindex(df.index.union(idx)).ffill().reindex(idx)


def build():
    mon = pd.read_csv(MD / "panel_monthly.csv", parse_dates=["date"], index_col="date")
    daily = pd.read_csv(MD / "panel_daily.csv", parse_dates=["date"], index_col="date")
    obs = pd.read_csv(MD / "panel_obs.csv", parse_dates=["date", "avail"])
    idx = mon.index
    F = pd.DataFrame(index=idx)

    # 1) 外資月淨賣超（賣超為正）
    F["f_fii"] = z36(-mon["fii_net_twd_month"])
    # 2) 能源帳單年增（以布蘭特月均價年增當代理；缺進口量）
    br = daily["brent_d"].resample("ME").mean().reindex(idx)
    F["f_energy"] = z36(br.pct_change(12))
    # 3) 利差組
    tw = mon["tw_ncd1y_auction_wavg_pct"]
    sp = mon["us_2y_d"] - tw
    asia = (mon["jp_3m_rate_m"] + mon["kr_3m_rate_m"]) / 2
    rel = asia - tw
    F["f_sp_level"] = z36(sp)
    F["f_sp_chg3"] = z36(sp.diff(3))
    F["f_asia_rel3"] = z36(rel.diff(3))
    F["g_spread"] = F[["f_sp_level", "f_sp_chg3", "f_asia_rel3"]].mean(axis=1, skipna=False)
    F["g_spread_noasia"] = F[["f_sp_level", "f_sp_chg3"]].mean(axis=1, skipna=False)
    # 4) 結匯比例代理 × 貿易順差（反向）與結構背景
    q = asof(quarterly_settle(obs), idx)
    bal3 = mon["tw_trade_balance_usd_m"].rolling(3).mean()
    F["f_settle_new"] = z36(-(bal3 * q["settle_new"]))
    F["f_settle_old"] = z36(-(bal3 * q["settle_old"]))
    F["f_struct"] = z36(q["struct_bg"])
    F["settle_new_raw"] = q["settle_new"]; F["settle_old_raw"] = q["settle_old"]

    def score(parts):
        return pd.concat(parts, axis=1).mean(axis=1, skipna=False)

    F["score"] = score([F.f_fii, F.f_energy, F.g_spread, F.f_settle_new, F.f_struct])
    F["score_noasia"] = score([F.f_fii, F.f_energy, F.g_spread_noasia, F.f_settle_new, F.f_struct])
    F["score_oldden"] = score([F.f_fii, F.f_energy, F.g_spread, F.f_settle_old, F.f_struct])
    F["score_norate"] = score([F.f_fii, F.f_energy, F.f_settle_new, F.f_struct])   # 無利差，樣本可回到 2018

    # 階段 3：央行吸收與緩衝
    # 存底依「觀測期」對齊月底（panel_monthly 帶 7 天公布延遲，月底取到的是上月值，會與當月匯率錯位）。
    # pressure 是事後診斷指標，不進預測，故可用觀測期對齊。
    ro = obs[obs.series == "tw_fx_reserves_usd_m"].copy()
    ro["me"] = ro["date"] + pd.offsets.MonthEnd(0)
    res = ro.drop_duplicates("me", keep="last").set_index("me")["value"].sort_index().reindex(idx)
    dxy_m = mon["dxy_d"].pct_change()
    val = -NON_USD_SHARE * dxy_m * res.shift(1)               # DXY 跌 → 非美元資產評價上升
    d_res_adj = (res.diff() - val) / res.shift(1) * 100
    F["pressure"] = np.log(mon["usdtwd"]).diff() * 100 - d_res_adj   # 央行賣匯（存底降）加回為正壓力
    F["usdtwd_chg_pct"] = np.log(mon["usdtwd"]).diff() * 100
    F["reserve_chg_adj_pct"] = d_res_adj
    ncd = mon["tw_cbc_ncd_balance_twd_m"]
    # 高點只用當時已知：2021 年底前取累計最大值，2022 起固定為 2021 高點（2022 時已知）
    peak21 = ncd.where(ncd.index.year <= 2021).max()
    peak = ncd.expanding().max().where(ncd.index.year <= 2021, peak21)
    F["ncd_ratio"] = ncd / peak
    F["buffer_mult"] = 1 + BUF_K * (1 - F["ncd_ratio"]).clip(0, 1)
    for c in ["score", "score_noasia", "score_oldden", "score_norate"]:
        F[c + "_buf"] = np.where(F[c] > 0, F[c] * F["buffer_mult"], F[c])
    F.loc[F["score"].isna(), "score_buf"] = np.nan

    # 前瞻目標：月底後 20、60 交易日的殘差累積與總變動
    res1 = pd.read_csv(MD / "stage1_resid.csv", parse_dates=["date"], index_col="date")
    r_cum = res1["resid"].cumsum(); lp = np.log(daily["usdtwd"])
    for h in (20, 60):
        fr = (r_cum.shift(-h) - r_cum); ft = (lp.shift(-h) - lp)
        # 月底當日（或之前最近交易日）的值
        F[f"fut{h}_resid"] = fr.reindex(idx, method="ffill")
        F[f"fut{h}_total"] = ft.reindex(idx, method="ffill")
        # 若尚未走完 h 日，shift(-h) 為 NaN，自然剔除
    # 標籤實現日：月底後第 60 個交易日（回測只能在實現日之後使用該標籤）
    tdx = daily.index
    pos = tdx.searchsorted(idx, side="right") - 1
    F["realized60"] = [tdx[p + 60] if 0 <= p and p + 60 < len(tdx) else pd.NaT for p in pos]
    past = (r_cum - r_cum.shift(20)); F["past20_resid"] = past.reindex(idx, method="ffill")
    return F, mon


def hit(F, sc, tgt, start="2015", lo=None):
    d = F.loc[start:, [sc, tgt, "past20_resid"]].dropna()
    n = len(d)
    if n == 0:
        return dict(n=0)
    sg = np.sign(d[sc]); real = np.sign(d[tgt])
    return dict(n=n, model=(sg == real).mean(),
                always_up=(real > 0).mean(),                           # 永遠猜貶
                momentum=(np.sign(d["past20_resid"]) == real).mean(),  # 隨機漫步以外的慣性基準
                rank_corr=d[sc].rank().corr(d[tgt].rank()))


def main():
    F, mon = build()
    F.to_csv(MD / "monthly_score.csv", encoding="utf-8-sig", index_label="date")
    L = ["# 階段 2、3 結果：月頻淨買壓分數與央行緩衝\n",
         f"z 分數視窗 36 個月（至少 24），等權；利差三因子先平均成一組。非美元存底占比假設 {NON_USD_SHARE:.0%}，緩衝斜率 {BUF_K}（皆未擬合）。\n"]
    L.append(f"分數樣本：`score` 有值 {F.score.notna().sum()} 個月（{F.score.dropna().index.min().date()} ～ {F.score.dropna().index.max().date()}）；"
             f"`score_norate`（無利差）{F.score_norate.notna().sum()} 個月（{F.score_norate.dropna().index.min().date()} 起）。\n")
    L.append("## 階段 2 命中率（分數正負 vs 未來殘差正負；殘差正＝台幣特有貶值）\n")
    L.append("| 目標 | 分數版本 | n | 模型命中 | 永遠猜貶 | 慣性基準 | Spearman |\n|---|---|---|---|---|---|---|")
    for tgt in ("fut20_resid", "fut60_resid", "fut20_total", "fut60_total"):
        for sc, nm in [("score", "完整（新分母＋亞洲相對）"), ("score_oldden", "舊分母（經常帳）"),
                       ("score_noasia", "不含亞洲相對位置"), ("score_norate", "無利差組（2018 起樣本）")]:
            h = hit(F, sc, tgt)
            if h["n"]:
                L.append(f"| {tgt} | {nm} | {h['n']} | {h['model']:.0%} | {h['always_up']:.0%} | {h['momentum']:.0%} | {h['rank_corr']:+.2f} |")
    L.append("\n> 樣本很短（完整版約 40 餘月，且 20/60 日窗重疊），命中率差 10 個百分點內不能視為真差異。\n")

    # 單因子方向檢查
    L.append("## 單因子與未來 20 日殘差的 Spearman（2015 起；方向應為正）\n")
    L.append("| 因子 | n | Spearman |\n|---|---|---|")
    for c in ["f_fii", "f_energy", "f_sp_level", "f_sp_chg3", "f_asia_rel3", "f_settle_new", "f_settle_old", "f_struct"]:
        d = F.loc["2015":, [c, "fut20_resid"]].dropna()
        if len(d) > 12:
            L.append(f"| {c} | {len(d)} | {d[c].rank().corr(d["fut20_resid"].rank()):+.2f} |")
    L.append("")

    # 結匯比例
    L.append("## 結匯比例代理：換分母前後水準（四季滾動）\n")
    s = F[["settle_old_raw", "settle_new_raw"]].dropna()
    L.append("| 期間 | 舊（經常帳分母） | 新（商品＋服務順差分母，FDI 扣再投資盈餘） |\n|---|---|---|")
    for a, b in [("2018", "2022"), ("2023", "2026")]:
        x = s.loc[a:b]
        L.append(f"| {a}～{b} 平均 | {x.settle_old_raw.mean():.2f} | {x.settle_new_raw.mean():.2f} |")
    L.append("")

    # 階段 3
    L.append("## 階段 3：壓力指標與緩衝\n")
    for nm, a, b in [("2022 賣匯期", "2022-03", "2022-12"), ("2024 賣匯期", "2024-05", "2024-12"), ("2026 賣匯期", "2026-01", "2026-09")]:
        x = F.loc[a:b]
        L.append(f"- {nm}（{a}～{b}）：平均壓力 {x.pressure.mean():+.2f}%，月匯率變動 {x.usdtwd_chg_pct.mean():+.2f}%，"
                 f"存底（扣評價）變動 {x.reserve_chg_adj_pct.mean():+.2f}%，正壓力月數 {(x.pressure>0).sum()}/{x.pressure.notna().sum()}")
    ncd = F["ncd_ratio"].dropna()
    L.append(f"- NCD 餘額／2021 高點：最新 {ncd.iloc[-1]:.2f}（{ncd.index[-1].date()}），緩衝係數 {F.buffer_mult.dropna().iloc[-1]:.2f}")
    cb = pd.read_csv(ROOT / "research/r2-cbc-rates/series_r2.csv", encoding="utf-8-sig", parse_dates=["date"])
    cb = cb[cb.series == "tw_cbc_fx_net_buy_usd_100m"].set_index("date")["value"]
    L.append("\n央行買賣匯淨額（買+／賣−，億美元）與同季壓力指標方向核對：\n")
    L.append("| 季 | 央行淨額 | 該季平均壓力 | 方向一致 |\n|---|---|---|---|")
    for dt, v in cb.items():
        qx = F.loc[dt: dt + pd.offsets.QuarterEnd(0), "pressure"].mean()
        L.append(f"| {dt.date()} | {v:+.0f} | {qx:+.2f}% | {'是' if (v < 0) == (qx > 0) else '否'} |")
    L.append("\n## 緩衝係數加入前後（sign 命中率不變，因乘數只放大正分數；改看 Spearman）\n")
    L.append("| 目標 | 前 | 後 |\n|---|---|---|")
    for tgt in ("fut20_resid", "fut60_resid"):
        a = hit(F, "score", tgt); b = hit(F, "score_buf", tgt)
        L.append(f"| {tgt} | {a['rank_corr']:+.2f}（命中 {a['model']:.0%}） | {b['rank_corr']:+.2f}（命中 {b['model']:.0%}） |")
    (RP / "stage23.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
