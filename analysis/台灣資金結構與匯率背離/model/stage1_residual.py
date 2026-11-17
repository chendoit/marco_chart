"""階段 1：全球因素與台幣特有殘差。

- 滾動 250 日 OLS：USD/TWD 日對數報酬 ~ DXY、USDKRW、USDJPY、USDCNY 日對數報酬。
  殘差用「前一日為止」的係數計算（無前視），累積成台幣特有指數。
- 時區不同步（DXY 為紐約收盤、台幣為台北收盤），另報 5 日報酬的 R²。
- 外資買賣超與殘差的關係，分 2015～2022 與 2023 以後。
- 輸出門檻分布：標籤比例、波動率分位、日圓空頭占比分位。
"""
from pathlib import Path
import numpy as np, pandas as pd

MD = Path(__file__).resolve().parent / "data"
RP = Path(__file__).resolve().parent / "reports"; RP.mkdir(exist_ok=True)
W = 250


def main():
    d = pd.read_csv(MD / "panel_daily.csv", parse_dates=["date"], index_col="date")
    cols = {"usdtwd": "TWD", "dxy_d": "DXY", "kr_usdkrw_d": "KRW", "usdjpy_d": "JPY", "usdcny_d": "CNY"}
    px = d[list(cols)].rename(columns=cols).dropna()
    r = np.log(px).diff().dropna()
    y = r["TWD"].values; X = r[["DXY", "KRW", "JPY", "CNY"]].values
    n = len(r)
    beta = np.full((n, 4), np.nan); alpha = np.full(n, np.nan)
    for t in range(W, n):
        Xi = np.c_[np.ones(W), X[t - W:t]]
        b = np.linalg.lstsq(Xi, y[t - W:t], rcond=None)[0]
        alpha[t] = b[0]; beta[t] = b[1:]
    fit = np.nansum(beta * X, axis=1)
    fit[np.isnan(alpha)] = np.nan
    res = pd.Series(y - fit, index=r.index, name="resid")          # 不含截距（台幣特有漂移也算特有）
    out = pd.DataFrame({"ret": r["TWD"], "fit": fit, "resid": res})
    out["resid_cum"] = out["resid"].fillna(0).cumsum()
    out["fii"] = d["fii_net_twd_daily"].reindex(out.index)
    out.to_csv(MD / "stage1_resid.csv", encoding="utf-8-sig", index_label="date")

    L = []
    ok = out.dropna(subset=["resid"])
    L.append("# 階段 1 結果：全球因素與台幣特有殘差\n")
    L.append(f"樣本 {ok.index.min().date()} ~ {ok.index.max().date()}，滾動視窗 {W} 日、係數用前一日為止（無前視）。\n")

    # 1) 全球因素解釋力
    def r2(df):
        e = df["resid"]; yv = df["ret"]
        return 1 - (e ** 2).sum() / ((yv - yv.mean()) ** 2).sum()
    L.append("## 1. 全球因素解釋多少變異（樣外 R²，用前期係數）\n")
    L.append("| 期間 | 日 R² | 5 日 R² |\n|---|---|---|")
    for name, a, b in [("2011～2022", "2011", "2022"), ("2023 以後", "2023", "2026"), ("全部", "2011", "2026")]:
        s = ok.loc[a:b]
        s5 = s[["ret", "resid"]].resample("W-FRI").sum()
        L.append(f"| {name} | {r2(s):.3f} | {r2(s5):.3f} |")
    L.append("")

    # 2) 殘差 20 / 60 日標準差
    L.append("## 2. 殘差的 20 日、60 日累積波動（標準差，%）\n")
    L.append("| 期間 | 20 日累積殘差 std | 60 日累積殘差 std | 60 日台幣總變動 std |\n|---|---|---|---|")
    for name, a, b in [("2011～2022", "2011", "2022"), ("2023 以後", "2023", "2026")]:
        s = ok.loc[a:b]
        s20 = s["resid"].rolling(20).sum().dropna().std() * 100
        s60 = s["resid"].rolling(60).sum().dropna().std() * 100
        t60 = s["ret"].rolling(60).sum().dropna().std() * 100
        L.append(f"| {name} | {s20:.2f} | {s60:.2f} | {t60:.2f} |")
    s60_all = ok["resid"].rolling(60).sum().dropna().std() * 100
    verdict = "高於 1%，台灣特有因素值得做進一步模型" if s60_all >= 1 else "低於 1%，應簡化成只做急升預警"
    L.append(f"\n全樣本 60 日殘差 std = {s60_all:.2f}%，{verdict}（計畫門檻 1%）。\n")

    # 3) 外資 vs 殘差
    L.append("## 3. 外資買賣超對殘差的解釋力（2015 起；外資為買超正，殘差為 USD/TWD 上升正）\n")
    L.append("| 期間 | 日相關 | 5 日累計 同期相關 | 20 日累計 同期相關 | 過去 20 日外資 → 未來 20 日殘差 相關 |\n|---|---|---|---|---|")
    z = ok.dropna(subset=["fii"]).copy()
    for name, a, b in [("2015～2022", "2015", "2022"), ("2023 以後", "2023", "2026")]:
        s = z.loc[a:b]
        c1 = s["fii"].corr(s["resid"])
        c5 = s["fii"].rolling(5).sum().corr(s["resid"].rolling(5).sum())
        c20 = s["fii"].rolling(20).sum().corr(s["resid"].rolling(20).sum())
        f20 = s["fii"].rolling(20).sum(); fut = s["resid"].rolling(20).sum().shift(-20)
        cp = f20.corr(fut)
        L.append(f"| {name} | {c1:.3f} | {c5:.3f} | {c20:.3f} | {cp:.3f} |")
    L.append("\n（買超應使 USD/TWD 下降，預期同期相關為負。兩段符號與大小是否一致，即為穩定性判斷。）\n")

    # 4) 標籤分布
    lp = np.log(d["usdtwd"])
    ch60 = (lp.shift(-60) - lp); ch20 = (lp.shift(-20) - lp)
    L.append("## 4. 狀態標籤門檻檢視（2015 起）\n")
    c60 = ch60.loc["2015":].dropna(); c20 = ch20.loc["2015":].dropna()
    L.append(f"- 60 日 USD/TWD 上升超過 1.5%（緩貶）：{(c60 > 0.015).mean()*100:.1f}% 的日子")
    L.append(f"- 20 日 USD/TWD 下降超過 3%（急升）：{(c20 < -0.03).mean()*100:.1f}% 的日子（{(c20 < -0.03).sum()} 日，分幾段見 events）")
    for lo in (0.02, 0.025):
        L.append(f"  - 若急升門檻改 {lo*100:.1f}%：{(c20 < -lo).mean()*100:.1f}%")
    L.append(f"- 其餘（區間）：{((c60 <= 0.015)).mean()*100:.1f}%（以 60 日為準的粗估）\n")
    ev = c20[c20 < -0.03]
    if len(ev):
        grp = (ev.index.to_series().diff().dt.days > 30).cumsum()
        L.append("急升 episode（20 日跌超過 3% 的連續段，起日～迄日）：")
        for _, g in ev.groupby(grp.values):
            L.append(f"  - {g.index.min().date()} ~ {g.index.max().date()}（最大 20 日降幅 {g.min()*100:.1f}%）")
        L.append("")

    # 5) 波動率分位
    vol60 = np.log(d["usdtwd"]).diff().rolling(60).std() * np.sqrt(252) * 100
    v = vol60.loc["2012":].dropna()
    L.append("## 5. 台幣 60 日實現波動率（年化 %）分布\n")
    L.append(f"- 分位 10/25/50/75/90：{', '.join(f'{v.quantile(q):.1f}' for q in (.1,.25,.5,.75,.9))}；最新 {v.iloc[-1]:.1f}")
    pct = v.expanding(500).apply(lambda s: (s.iloc[:-1] < s.iloc[-1]).mean(), raw=False)
    L.append(f"- 「低分位（<20%）」佔 2015 起日子的 {(pct.loc['2015':] < 0.2).mean()*100:.1f}%（若長期成立、無區辨力，就拿掉此條件）")
    low_by_year = (pct.loc['2015':] < 0.2).groupby(pct.loc['2015':].index.year).mean() * 100
    L.append("- 各年低分位天數占比：" + "、".join(f"{y}:{x:.0f}%" for y, x in low_by_year.items()) + "\n")

    # 6) 日圓 CFTC
    c = pd.read_csv(MD / "cftc_jpy_cot.csv", encoding="utf-8-sig", parse_dates=["date"]).set_index("date")
    share = (c["noncomm_short"] / c["open_interest"]).loc["2010":]
    L.append("## 6. 日圓 CFTC 非商業空頭占未平倉量（窗口定義）\n")
    L.append("- 定義：空頭／未平倉量，滾動 3 年（156 週）百分位；高分位門檻 80%。")
    L.append(f"- 最新（{share.index[-1].date()}）空頭占比 {share.iloc[-1]*100:.1f}%，近 3 年分位 {(share.iloc[-156:] < share.iloc[-1]).mean()*100:.0f}%")
    L.append(f"- 2010 以來占比範圍 {share.min()*100:.1f}%～{share.max()*100:.1f}%\n")

    (RP / "stage1.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
