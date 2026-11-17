"""階段 5：逐月往前推進回測（2015 起資料、所有 z 與分位只用當時以前資料；機率只用當時已實現的標籤）。

三狀態：急升（20 日 USD/TWD 降超過 3%）優先，其次緩貶（60 日升超過 1.5%），其餘區間。
機率＝同分數桶（高 >0.5、低 <-0.5、其餘中）內過去已實現標籤的頻率，加無條件頻率當先驗（權重 5）。
基準＝同一時點只用無條件頻率。輸出 reports/stage5.md、data/backtest_monthly.csv
"""
from pathlib import Path
import numpy as np, pandas as pd
from signals import load_rules, load_daily

HERE = Path(__file__).resolve().parent
MD = HERE / "data"; RP = HERE / "reports"; RP.mkdir(exist_ok=True)
STATES = ["急升", "緩貶", "區間"]
PRIOR_W = 5; MIN_HIST = 24


def bucket(x):
    return "高" if x > 0.5 else "低" if x < -0.5 else "中"


def label_row(r, R):
    if r.fut20_total * 100 <= -R["states"]["surge_20d_down_pct"]:
        return "急升"
    if r.fut60_total * 100 >= R["states"]["drift_60d_up_pct"]:
        return "緩貶"
    return "區間"


def walk(F, sc, R, start):
    d = F[[sc, "fut20_total", "fut60_total"]].dropna()
    d = d.loc[start:]
    lab = F[["fut20_total", "fut60_total"]].dropna().apply(lambda r: label_row(r, R), axis=1)
    rows = []
    for t in d.index:
        if "realized60" in F.columns:
            known = lab[(F.loc[lab.index, "realized60"] <= t).values]   # 以實現日判斷，不用日曆月近似
        else:
            known = lab[lab.index <= t - pd.DateOffset(days=95)]
        known = known[known.index >= F[sc].dropna().index.min()]   # 與分數同樣本
        if len(known) < MIN_HIST:
            continue
        b = bucket(F.at[t, sc])
        kb = [bucket(F.at[i, sc]) for i in known.index]
        base = np.array([(known == s).mean() for s in STATES])
        sub = known[[x == b for x in kb]]
        cnt = np.array([(sub == s).sum() for s in STATES], float)
        p = (cnt + PRIOR_W * base) / (cnt.sum() + PRIOR_W)
        actual = lab.get(t)
        if actual is None:
            continue
        rows.append(dict(date=t, bucket=b, **{f"p_{s}": p[i] for i, s in enumerate(STATES)},
                         **{f"b_{s}": base[i] for i, s in enumerate(STATES)}, actual=actual, n_hist=len(known)))
    cols = ["date", "bucket"] + [f"p_{s}" for s in STATES] + [f"b_{s}" for s in STATES] + ["actual", "n_hist"]
    if not rows:
        return pd.DataFrame(columns=cols).set_index("date")
    return pd.DataFrame(rows).set_index("date")


def score_table(w):
    P = w[[f"p_{s}" for s in STATES]].values; B = w[[f"b_{s}" for s in STATES]].values
    Y = np.array([[a == s for s in STATES] for a in w.actual], float)
    brier = ((P - Y) ** 2).sum(1).mean(); brier_b = ((B - Y) ** 2).sum(1).mean()
    ll = -np.log((P * Y).sum(1).clip(1e-6)).mean(); ll_b = -np.log((B * Y).sum(1).clip(1e-6)).mean()
    pred = np.array(STATES)[P.argmax(1)]; predb = np.array(STATES)[B.argmax(1)]
    return dict(n=len(w), hit=(pred == w.actual.values).mean(), hit_b=(predb == w.actual.values).mean(),
                brier=brier, brier_b=brier_b, ll=ll, ll_b=ll_b)


def main():
    R = load_rules()
    F = pd.read_csv(MD / "monthly_score.csv", parse_dates=["date", "realized60"], index_col="date")
    d = load_daily()
    sg = pd.read_csv(MD / "surge_daily.csv", parse_dates=["date"], index_col="date")
    L = ["# 階段 5 結果：逐月回測、基準比較與事件\n",
         "機率與基準都只用「當時已實現」的標籤（月底 t 只用 t−3 個月以前的樣本）。分數桶：高 >0.5、低 <−0.5、其餘中。\n"]

    ws = {}
    for sc, nm, start in [("score_buf", "完整分數（含緩衝，2022-05 起）", "2022-05"),
                          ("score_norate_buf", "無利差版分數（含緩衝，2017 起）", "2017-01")]:
        ws[sc] = walk(F, sc, R, start)
    L.append("## 1. 三狀態回測 vs 基準\n")
    L.append("基準＝只用無條件頻率。Brier／log loss 越小越好。\n")
    L.append("| 版本 | n | 最可能狀態命中 | 基準命中 | Brier | 基準 Brier | log loss | 基準 log loss |\n|---|---|---|---|---|---|---|---|")
    for sc, nm in [("score_buf", "完整分數（2022-05 起，歷史樣本需累積後才有輸出）"), ("score_norate_buf", "無利差版（2017 起）")]:
        w = ws[sc]
        if len(w) == 0:
            L.append(f"| {nm} | 0 | — | — | — | — | — | — |"); continue
        s = score_table(w)
        L.append(f"| {nm} | {s['n']} | {s['hit']:.0%} | {s['hit_b']:.0%} | {s['brier']:.3f} | {s['brier_b']:.3f} | {s['ll']:.3f} | {s['ll_b']:.3f} |")
    L.append("")
    for sc, nm in [("score_buf", "完整分數"), ("score_norate_buf", "無利差版")]:
        w = ws[sc]
        if len(w):
            L.append(f"### 命中表（{nm}；列＝預測最可能狀態，欄＝實際）\n")
            pred = w[[f"p_{s}" for s in STATES]].idxmax(axis=1).str[2:]
            ct = pd.crosstab(pred, w.actual).reindex(index=STATES, columns=STATES, fill_value=0)
            L.append("| 預測＼實際 | " + " | ".join(STATES) + " |\n|---|---|---|---|")
            for s in STATES:
                L.append(f"| {s} | " + " | ".join(str(ct.loc[s, c]) for c in STATES) + " |")
            L.append("")
    w = pd.concat([ws["score_buf"].add_suffix("_full"), ws["score_norate_buf"].add_suffix("_norate")], axis=1)
    w.to_csv(MD / "backtest_monthly.csv", encoding="utf-8-sig", index_label="date")

    # 2) 急升預警日層級
    lp = np.log(d["usdtwd"]); fut20 = (lp.shift(-20) - lp) * 100
    fmin = pd.concat([(lp.shift(-k) - lp) * 100 for k in range(1, 21)], axis=1).min(axis=1)
    s = sg.loc["2015":].copy(); s["surge20"] = (fmin.reindex(s.index) <= -3).where(fmin.reindex(s.index).notna())
    L.append("## 2. 急升預警（日層級，2015 起）\n")
    base = s.surge20.dropna().mean()
    L.append(f"- 無條件：之後 20 日內累計升幅超過 3% 的日子占 {base*100:.1f}%")
    for nm, m in [("存量成立（任一項）", s.stock_ok), ("觸發成立", s.trigger), ("level≥1", s.level >= 1), ("level≥2", s.level >= 2)]:
        x = s.surge20[m].dropna()
        L.append(f"- {nm}：{m.sum()} 日，其中之後 20 日急升占 {x.mean()*100:.1f}%（相對無條件 ×{x.mean()/base:.1f}）" if len(x) else f"- {nm}：無樣本")
    miss = s.surge20.dropna()
    ev = miss[miss == True]
    cov = ((s.level >= 1) & (s.surge20 == True)).sum() / max(1, (s.surge20 == True).sum())
    L.append(f"- 急升日（{int((s.surge20==True).sum())} 日）中有 level≥1 的比例（召回）：{cov*100:.0f}%")
    L.append("- 存量條件成立日占大宗，等於沒有篩選力；實際篩選力幾乎全來自觸發條件（見 stage4 報告）。\n")

    # 3) 事件
    L.append("## 3. 單獨事件\n")
    for ev_date, nm in [("2025-04-30", "2025 年 5 月急升前（4 月底）"), ("2026-10-31", "2026 年 10 月（月底）")]:
        t = pd.Timestamp(ev_date)
        r = F.loc[t]; L.append(f"### {nm}\n")
        L.append(f"- 月底分數：完整 {r.score:+.2f}、含緩衝 {r.score_buf:+.2f}、無利差版 {r.score_norate:+.2f}；NCD 比例 {r.ncd_ratio:.2f}，緩衝係數 {r.buffer_mult:.2f}")
        L.append("- 因子 z（正＝美元買壓）：" + "、".join(f"{c[2:]} {r[c]:+.2f}" for c in ["f_fii", "f_energy", "g_spread", "f_settle_new", "f_struct"] if pd.notna(r[c])))
        L.append(f"- 壓力指標（當月）{r.pressure:+.2f}%（匯率 {r.usdtwd_chg_pct:+.2f}%、存底調整後 {r.reserve_chg_adj_pct:+.2f}%）")
        for sc in ("score_buf", "score_norate_buf"):
            if t in ws[sc].index:
                x = ws[sc].loc[t]
                L.append(f"- 三狀態機率（{sc}）：" + "、".join(f"{st} {x['p_'+st]:.0%}" for st in STATES) + f"；實際：{x.actual}")
        a = sg.loc[t - pd.Timedelta(days=7):t]
        L.append(f"- 月底前一週急升預警 level：{int(a.level.max())}；觸發項目：{a.trig_which.iloc[-1] or '—'}")
        fp = F.at[t, "fut20_total"] if t in F.index else np.nan
        L.append(f"- 之後 20 日 USD/TWD 變動：{fp*100:+.1f}%\n" if pd.notna(fp) else "- 之後 20 日：尚未走完\n")

    # 4) 因子貢獻拆解（回測期內）
    L.append("## 4. 因子貢獻（分數平均值與符號，2023 起）\n")
    L.append("| 因子 | 平均 z | 與分數的相關 |\n|---|---|---|")
    sc_ = F.loc["2023":]
    for c, nm in [("f_fii", "外資賣超"), ("f_energy", "能源帳單年增"), ("g_spread", "利差組"), ("f_settle_new", "貿易順差×結匯"), ("f_struct", "結構背景")]:
        x = sc_[[c, "score"]].dropna()
        L.append(f"| {nm} | {x[c].mean():+.2f} | {x[c].corr(x['score']):+.2f} |")
    (RP / "stage5.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
