# 任務 d3：新台幣匯率與資金流

先讀 `C:/code/2025-12-05-MacroMicro-Data/analysis/台股落底訊號/research/_common.md` 並遵守。任務資料夾：`C:/code/2025-12-05-MacroMicro-Data/analysis/台股落底訊號/research/d3-fx/`

## 要取得的資料

**1. 美元兌新台幣（日頻）** `usdtwd.csv`，主鍵 `date`

- 欄位：`date,open,high,low,close,volume_usd`
- 收盤要用台北外匯市場的收盤價，不是國際報價源的 UTC 收盤。如果兩者都拿得到，國際報價另存 `usdtwd_intl.csv`，欄位相同。

**2. 外匯存底（來源提供的最高頻率，通常為月頻）** `fx_reserves.csv`，主鍵 `date`

- 欄位：`date,fx_reserves_usd`

**3. 外資資金匯出入（來源提供的最高頻率）** `foreign_flows.csv`，主鍵 `date,series`

- 欄位：`date,series,value,unit`
- 取得官方公布的外資淨匯入、累計淨匯入金額。若有多個序列，以 `series` 區分。

**4. 新台幣遠期與 NDF（日頻，能取得才存）** `twd_forwards.csv`，主鍵 `date,tenor,instrument`

- 欄位：`date,tenor,instrument,value`
- 無免費來源時留空，並在報告說明試過哪些來源。
