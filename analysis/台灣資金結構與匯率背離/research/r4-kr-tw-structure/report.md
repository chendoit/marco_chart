# 任務 r4：台灣與韓國債市結構、政策利率與能源國營事業公開數列

## 指標可行性

| 指標 | 判定 | 來源機構與網址 | 取得方式 | 頻率 | 最新已公布期間與數值 | 抓不到或只能部分抓的原因 |
|---|---|---|---|---|---|---|
| 1. 韓國 30 年期公債發行佔比 | 部分可抓 | 韓國企劃財政部 KTB Portal (https://ktb.moef.go.kr/eng/ktbYieldCurve.do) | 網頁 AJAX / 報表下載 | 月頻/年頻 | 2025-12（需動態查詢各期別發行量） | 網頁為動態載入，無直接開放 CSV API，本期先列為缺口 |
| 2. 富時世界政府債券指數（WGBI）納入韓國的進度（事件） | 可抓 | FTSE Russell / 韓國企劃財政部 (https://www.lseg.com/en/ftse-russell) | 人工摘錄官方公告 | 事件型 | 2026-11-01 完成第 8/8 批次納入（預估權重約 2.05%） | 已完整收錄於 `events_r4.csv` |
| 3. 韓國國民年金（NPS）換匯額度（事件） | 可抓 | 韓國央行 / 韓國企劃財政部 (https://www.bok.or.kr) | 人工摘錄新聞稿 | 事件型 | 2025-12-15 公告延長 650 億美元額度至 2026 年底 | 已完整收錄於 `events_r4.csv` |
| 4. 台灣政府一般負債佔 GDP 比率 | 部分可抓 | 財政部國庫署 (https://www.nta.gov.tw) | 網頁統計表 / 財政統計年報 | 年頻 | 113 年度（2024）中央政府長期債務比率約 27.05% | 國庫署網頁表格與檔案需進一步解析 ODF/XLS，本期先列為缺口 |
| 5. 央行盈餘繳庫佔稅入比例 | 部分可抓 | 財政部國庫署 / 中央銀行年報 (https://www.cbc.gov.tw) | 預決算書表 / 年報 PDF | 年頻 | 113-116 年度預算繳庫數均逾 2,000 億元 | 佔稅入比例非單一公開 CSV 欄位，需從決算書表逐年彙整 |
| 6. 台電：3~8 月吸收燃料成本、前 8 月虧損 | 部分可抓 | 台灣電力公司 (https://www.taipower.com.tw) / 行政院追加預算案 | 財報 PDF / 預算案新聞稿 | 季頻/事件型 | 2026-09-10 行政院通過 711 億元追加預算案撥補台電（對應 3~8 月吸收天然氣成本） | 季報為 PDF/網頁揭露，未有直接 CSV API；預算撥補事件已收錄於 `events_r4.csv` |
| 7. 中油：累計虧損、增資計畫 | 部分可抓 | 台灣中油 (https://www.cpc.com.tw) / 經濟部 | 財報 PDF / 追加預算案新聞稿 | 季頻/事件型 | 2026-09-10 行政院通過中油現金增資 2,338.34 億元及營運補助 1,014.31 億元 | 季報為 PDF/網頁揭露，未有直接 CSV API；增資計畫事件已收錄於 `events_r4.csv` |
| 8. 韓國 CPI 年增率與韓國央行基準利率 | 可抓 | BIS（轉載 KOSTAT 與 Bank of Korea）(https://stats.bis.org) | 統計資料庫 API (CSV) | 月頻 / 日頻 | CPI: 2026-09 (2.8789%)；基準利率: 2026-11-02 (3.0%) | 無缺口，已透過 `fetch.py` 自動抓取 |

## 資料來源

- `kr_cpi_yoy_m`: BIS Long-term CPI (`https://stats.bis.org/api/v1/data/WS_LONG_CPI/M.KR.771?format=csv`)，轉載韓國統計廳 (KOSTAT) 數據，CSV API 直接下載。曾測試 FRED `CPALTT01KRM659N`，但該數列於 2023-11 停止更新，故改用 BIS。
- `kr_policy_rate_d`: BIS Central bank policy rates (`https://stats.bis.org/api/v1/data/WS_CBPOL/D.KR?format=csv`)，轉載韓國央行 (Bank of Korea) 數據，CSV API 直接下載。
- `kr_usdkrw_d`: FRED (`https://fred.stlouisfed.org/graph/fredgraph.csv?id=DEXKOUS`)，來源為 Federal Reserve Board H.10，CSV 直接下載。
- 事件型資料 (`events_r4.csv`): 人工摘錄自 FTSE Russell、韓國央行 (BOK)、韓國企劃財政部 (MOEF)、行政院、立法院與經濟部公開公告。

## 欄位與單位

- `series_r4.csv`: `date,series,value,unit`
  - `kr_cpi_yoy_m`: 韓國消費者物價指數年增率，單位 `%`
  - `kr_policy_rate_d`: 韓國央行基準利率，單位 `%`
  - `kr_usdkrw_d`: 韓元兌美元匯率，單位 `KRW/USD`
- `events_r4.csv`: `date,event,detail,source_url`

## 公布時間

- `kr_cpi_yoy_m`: 韓國統計廳每月月初公布上月數據，BIS 延遲約 1 個月同步。
- `kr_policy_rate_d`: 韓國央行貨幣政策會議決定日生效，BIS 每日更新，延遲約 1-2 週。
- `kr_usdkrw_d`: 每個營業日更新，FRED 延遲約 1 週。

## 實測結果

- `series_r4.csv`: 總計 18,977 列
  - `kr_cpi_yoy_m`: 729 列，1966-01-01 ~ 2026-09-01；最新 3 筆：`2026-07-01` (2.7892%)、`2026-08-01` (3.0915%)、`2026-09-01` (2.8789%)
  - `kr_policy_rate_d`: 6,857 列，1999-05-06 ~ 2026-11-02；最新 3 筆：`2026-10-29` (3.0%)、`2026-10-30` (3.0%)、`2026-11-02` (3.0%)
  - `kr_usdkrw_d`: 11,391 列，1981-04-13 ~ 2026-11-06；最新 3 筆：`2026-11-04` (1341.60)、`2026-11-05` (1352.95)、`2026-11-06` (1361.89)
- `events_r4.csv`: 總計 20 筆事件（含 NPS FX swap 5 筆、WGBI 納入進度 10 筆、台電與中油預算/增資 5 筆）。
- 隨機抽樣核對 3 筆數值（直接比對 `raw/` 原始 CSV）：
  - `kr_cpi_yoy_m` `2026-09-01`: `2.8789`（原始 `2.878866`）— 吻合
  - `kr_policy_rate_d` `2026-11-02`: `3.0`（原始 `3`）— 吻合
  - `kr_usdkrw_d` `2026-11-06`: `1361.89`（原始 `1361.89`）— 吻合

## 缺口與異常

- 韓國國庫債 (KTB) 依年限發行結構、韓國 30 年期公債殖利率、台灣政府負債佔 GDP 比率、台灣央行盈餘繳庫、台電與中油季損益，因官方來源為動態網頁或 PDF/ODF 報表，尚未納入 `fetch.py` 自動化抓取，已於 `## 指標可行性` 標明來源與限制。
