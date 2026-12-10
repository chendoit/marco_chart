# 任務 d1：三大法人台指期貨未平倉部位

先讀 `C:/code/2025-12-05-MacroMicro-Data/analysis/台股落底訊號/research/_common.md` 並遵守。任務資料夾：`C:/code/2025-12-05-MacroMicro-Data/analysis/台股落底訊號/research/d1-futures/`

## 要取得的資料（日頻）

**1. 三大法人部位** `institutional_futures.csv`，主鍵 `date,contract,institution`

- 商品（`contract`）：臺股期貨、小型臺指期貨、微型臺指期貨。
- 身分別（`institution`）：外資、投信、自營商，照來源的分類名稱。
- 欄位：`date,contract,institution,long_oi,short_oi,net_oi,long_oi_value,short_oi_value,net_oi_value,long_trade,short_trade,net_trade`
  - `*_oi`：未平倉口數
  - `*_oi_value`：未平倉金額
  - `*_trade`：當日交易口數

**2. 全市場未平倉** `market_oi.csv`，主鍵 `date,contract`

- 欄位：`date,contract,total_oi,total_volume`
- 同樣三個商品。若來源按到期月份分列，同時保留各月份加總值，並在報告說明算法。

## 另外記錄

三個商品的契約乘數與上市日期，寫進 `report.md`。
