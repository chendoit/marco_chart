# 任務 d4：融資融券與維持率

先讀 `C:/code/2025-12-05-MacroMicro-Data/analysis/台股落底訊號/research/_common.md` 並遵守。任務資料夾：`C:/code/2025-12-05-MacroMicro-Data/analysis/台股落底訊號/research/d4-margin/`

## 要取得的資料（日頻）

**1. 全市場融資融券** `margin.csv`，主鍵 `date,market`

- 市場（`market`）：上市、上櫃，分開存，不要自行加總。
- 欄位：`date,market,margin_buy,margin_sell,margin_repay,margin_prev_balance,margin_balance,short_sell,short_cover,short_repay,short_prev_balance,short_balance,margin_buy_value,margin_sell_value,margin_repay_value,margin_prev_balance_value,margin_balance_value`
  - 來源通常同時公布張數（交易單位）與金額（融資金額），兩者都要。
  - 不要自行換算；來源未提供的欄位留空。

**2. 大盤融資維持率** `margin_maintenance.csv`，主鍵 `date,market,source`

- 欄位：`date,market,maintenance_ratio,source`
- 這項可能沒有官方數字。不同來源的算法可能不同，每個來源分開存，並在報告寫明它的公開算法。
