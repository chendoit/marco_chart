# 任務 d2：三大法人現貨買賣超與外資持股

先讀 `C:/code/2025-12-05-MacroMicro-Data/analysis/台股落底訊號/research/_common.md` 並遵守。任務資料夾：`C:/code/2025-12-05-MacroMicro-Data/analysis/台股落底訊號/research/d2-spot/`

## 要取得的資料（日頻）

**1. 三大法人買賣金額** `institutional_spot.csv`，主鍵 `date,market,institution`

- 市場（`market`）：上市、上櫃，分開存。
- 身分別（`institution`）：照來源公布的全部分類，例如外資及陸資、外資自營商、投信、自營商自行買賣、自營商避險、合計。分類歷史上若有改變，保留原始名稱，並在報告列出改變日期。
- 欄位：`date,market,institution,buy_value,sell_value,net_value`

**2. 外資持股** `foreign_holdings.csv`，主鍵 `date,market`

- 欄位：`date,market,foreign_holding_value,foreign_holding_ratio`
- 全市場的外資持股市值與持股比率。頻率依來源提供。

**3. 台積電的外資買賣與持股** `foreign_tsmc.csv`，主鍵 `date`

- 欄位：`date,foreign_buy_shares,foreign_sell_shares,foreign_net_shares,foreign_holding_shares,foreign_holding_ratio,close`
