"""階段 4：急升狀態規則與個案核對（不做統計檢定，事件太少）。輸出 data/surge_daily.csv、reports/stage4.md"""
from pathlib import Path
import numpy as np, pandas as pd
from signals import compute_surge, load_daily, load_rules

HERE = Path(__file__).resolve().parent
MD = HERE / "data"; RP = HERE / "reports"; RP.mkdir(exist_ok=True)


def episodes(mask: pd.Series, gap=10):
    idx = mask[mask].index
    if len(idx) == 0:
        return []
    grp = (idx.to_series().diff().dt.days > gap).cumsum()
    return [(g.min(), g.max()) for _, g in idx.to_series().groupby(grp.values)]


def main():
    R = load_rules(); d = load_daily()
    sg = compute_surge(d, R)
    ny = d[["dxy_d", "nasdaq_d", "sox_d"]].shift(1)    # 與 compute_surge 一致：台北 t 日只看到紐約 t-1 收盤
    sg = sg.join(d[["usdtwd", "usdjpy_d"]]).join(ny)
    sg.to_csv(MD / "surge_daily.csv", encoding="utf-8-sig", index_label="date")
    lp = np.log(d["usdtwd"])
    fwd20 = (lp.shift(-20) - lp) * 100                 # 負＝台幣升
    fwd_min20 = pd.concat([(lp.shift(-k) - lp) * 100 for k in range(1, 21)], axis=1).min(axis=1)
    thr = -R["states"]["surge_20d_down_pct"]
    L = ["# 階段 4 結果：急升狀態規則與個案核對\n",
         "規則門檻見 `rules.yaml`（先驗設定、未調參）。存量三項各自算滾動 5 年分位；觸發＝任兩項且至少一項匯率端；日圓空頭與低波動只升級。",
         "「外資持股」無直接序列，以證期局外資累計淨匯入當代理（口徑差異見計畫 3.3）。\n"]

    # 1) 觸發／預警日分布
    s = sg.loc["2015":]
    L.append("## 1. 訊號日數（2015 起）\n")
    L.append(f"- 存量條件成立：{s.stock_ok.mean()*100:.0f}% 的日子（分項：" +
             "、".join(f"{k} {s['hi_'+k].mean()*100:.0f}%" for k in ["fx_deposit_to_m2", "margin_balance", "foreign_holding_proxy"]) + "）")
    L.append(f"- 觸發成立：{s.trigger.mean()*100:.1f}%；觸發但存量不成立：{s.trigger_only.mean()*100:.1f}%")
    L.append(f"- 預警（level≥1）：{(s.level>=1).sum()} 日；level 2：{(s.level>=2).sum()} 日；level 3：{(s.level>=3).sum()} 日")
    L.append(f"- 低波動升級條件成立：{s.up_vol.mean()*100:.0f}%；日圓擁擠升級成立：{s.up_jpy.mean()*100:.0f}%\n")

    # 2) episode 與誤報
    L.append("## 2. 預警 episode 列表（level≥1，間隔超過 10 日視為新一段）\n")
    L.append("真正急升＝預警首日後 20 日內台幣累計升幅超過 3%。\n")
    L.append("| 起～迄 | 最高 level | 觸發項目（首日） | 存量成立項目 | 之後 20 日最大升幅 | 判定 |\n|---|---|---|---|---|---|")
    eps = episodes(sg.loc["2015":, "level"] >= 1)
    nh = 0
    for a, b in eps:
        r = sg.loc[a]; mx = int(sg.loc[a:b, "level"].max())
        best = fwd_min20.loc[a]
        ok = best <= thr; nh += int(ok)
        L.append(f"| {a.date()}～{b.date()} | {mx} | {r.trig_which} | {r.stock_which} | {best:.1f}% | {'命中' if ok else '誤報'} |")
    L.append(f"\n共 {len(eps)} 段，命中 {nh}、誤報 {len(eps)-nh}。\n")
    L.append("### 誤報當時的市場狀況（首日；20 日變動 %）\n")
    L.append("| 日期 | DXY | 那斯達克 | 費半 | USD/JPY | 台幣 5 日 | 之後 20 日台幣 |\n|---|---|---|---|---|---|---|")
    chg = lambda c, n: (sg[c] / sg[c].shift(n) - 1) * 100
    for a, b in eps:
        if fwd_min20.loc[a] <= thr:
            continue
        L.append(f"| {a.date()} | {chg('dxy_d',20).loc[a]:+.1f} | {chg('nasdaq_d',20).loc[a]:+.1f} | {chg('sox_d',20).loc[a]:+.1f} | "
                 f"{chg('usdjpy_d',20).loc[a]:+.1f} | {((lp-lp.shift(5))*100).loc[a]:+.1f} | {fwd20.loc[a]:+.1f} |")
    L.append("")

    # 3) 事件核對
    def window(a, b, title, note=""):
        x = sg.loc[a:b]
        L.append(f"### {title}\n")
        if note: L.append(note + "\n")
        L.append("| 日期 | USD/TWD | level | 存量 | 觸發項目 | DXY 20日 | 那指 20日 | USD/JPY 5日 |\n|---|---|---|---|---|---|---|---|")
        for dt, r in x.iloc[::3].iterrows():
            L.append(f"| {dt.date()} | {r.usdtwd:.2f} | {int(r.level)} | {r.stock_which or '—'} | {r.trig_which or '—'} | "
                     f"{chg('dxy_d',20).loc[dt]:+.1f}% | {chg('nasdaq_d',20).loc[dt]:+.1f}% | {((sg.usdjpy_d/sg.usdjpy_d.shift(5)-1)*100).loc[dt]:+.1f}% |")
        L.append("")

    L.append("## 3. 個案核對\n")
    window("2025-04-15", "2025-05-20", "2025 年 5 月急升（約 4/30～5/5）",
           f"台幣 4/28 ～ 5/5 之 USD/TWD：{d.usdtwd.loc['2025-04-28']:.2f} → {d.usdtwd.loc['2025-05-05']:.2f}（接近 5 日 {((d.usdtwd.loc['2025-05-05']/d.usdtwd.loc['2025-04-28'])-1)*100:.1f}%）。")
    first = sg.loc["2025-03-01":"2025-05-31"]
    f1 = first[first.level >= 1].index.min()
    L.append(f"- 2025 年 3～5 月第一次 level≥1：{f1.date() if pd.notna(f1) else '無'}；"
             f"第一次觸發（含存量不成立）：{first[first.trigger].index.min().date() if first.trigger.any() else '無'}\n")
    window("2024-07-20", "2024-08-30", "2024 年 8 月日圓套息平倉",
           f"USD/TWD 7/31 {d.usdtwd.loc['2024-07-31']:.2f}、8/5 {d.usdtwd.loc['2024-08-05']:.2f}、8/30 {d.usdtwd.loc['2024-08-30']:.2f}；USD/JPY 7/31 {d.usdjpy_d.loc['2024-07-31']:.1f} → 8/5 {d.usdjpy_d.loc['2024-08-05']:.1f}。")
    window("2026-09-20", "2026-11-16", "2026 年 10 月（最近事件）")

    L.append("## 4. 這一段能與不能說的\n")
    L.append("- 急升事件只有個位數，僅能逐案核對，不宣稱統計顯著。")
    L.append("- 門檻未調參。若要改門檻，須同時重列誤報表，並在結果 WN 註明。")
    (RP / "stage4.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
