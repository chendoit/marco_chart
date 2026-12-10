# 任務 d5：指數、成交值與總市值

先讀 `C:/code/2025-12-05-MacroMicro-Data/analysis/台股落底訊號/research/_common.md` 並遵守。任務資料夾：`C:/code/2025-12-05-MacroMicro-Data/analysis/台股落底訊號/research/d5-index/`

## 要取得的資料

**1. 指數（日頻）** `index.csv`，主鍵 `date,index_name`

- 指數（`index_name`）：發行量加權股價指數、發行量加權股價報酬指數、櫃買指數、櫃買報酬指數。
- 欄位：`date,index_name,open,high,low,close`
- 報酬指數若沒有開高低，只存收盤。

**2. 成交量值（日頻）** `turnover.csv`，主鍵 `date,market`

- 市場（`market`）：上市、上櫃。
- 欄位：`date,market,trade_value,trade_volume,trade_count`

**3. 總市值（來源提供的最高頻率）** `market_cap.csv`，主鍵 `date,market`

- 欄位：`date,market,market_cap`

**4. 交易日曆** `trading_calendar.csv`，主鍵 `date`

- 欄位：`date`
- 來自 `index.csv` 中加權指數的實際交易日。
