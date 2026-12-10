# r4：CFTC COMEX 銅期貨持倉結構（COT）

合約：COMEX 銅 #1，`cftc_contract_market_code=085692`，週頻，資料基準日 `report_date_as_yyyy_mm_dd`（每週二），單位 `contracts`。

## 指標可行性

| 指標 | 判定 | 來源機構與網址 | 取得方式 | 頻率 | 最新已公布期間與數值 | 抓不到或部分抓的原因 |
|---|---|---|---|---|---|---|
| #15 CFTC / COMEX 銅投機性持倉 | 可抓 | CFTC Public Reporting：Disaggregated Futures Only `https://publicreporting.cftc.gov/resource/kh3c-gbw2.json`（Managed Money 欄位） | Socrata JSON API | 週（資料基準日週二） | 2026-12-01：MM 多頭 43,649；MM 空頭 25,434；MM 淨多 18,215 | 無。2024-01-01 之後 MM 空頭列的最小值為 6,691（非 0）；本項只記錄數值，不作判斷。 |
| #16 CFTC / COMEX 銅商業性多頭持倉 | 可抓 | 同上 Disaggregated（Producer/Merchant 欄位）；Legacy Futures Only `https://publicreporting.cftc.gov/resource/6dca-aqww.json`（Commercial 欄位） | Socrata JSON API | 週（資料基準日週二） | Disaggregated 2026-12-01：PM 多頭 71,314；Legacy 2026-12-01：Commercial 多頭 135,954 | 無。兩種口徑數值不同（分類方式不同），皆分開保留為不同 series。 |

## 資料來源

- **Disaggregated Futures Only**：`https://publicreporting.cftc.gov/resource/kh3c-gbw2.json`，篩選 `cftc_contract_market_code='085692'`，依 `report_date_as_yyyy_mm_dd` 升冪，`$limit=5000` 分頁。
  - 產出 series：`cftc_cu_oi_w`、`cftc_cu_mm_long_w`、`cftc_cu_mm_short_w`、`cftc_cu_mm_spread_w`、`cftc_cu_pm_long_w`、`cftc_cu_pm_short_w`、`cftc_cu_swap_long_w`、`cftc_cu_swap_short_w`。
  - 衍生（任務允許）：`cftc_cu_mm_net_w`（MM 多 − MM 空）、`cftc_cu_pm_net_w`（PM 多 − PM 空）。
- **Legacy Futures Only**：`https://publicreporting.cftc.gov/resource/6dca-aqww.json`，同樣篩選與分頁。
  - 產出 series：`cftc_cu_leg_noncomm_long_w`、`cftc_cu_leg_noncomm_short_w`、`cftc_cu_leg_comm_long_w`、`cftc_cu_leg_comm_short_w`。
  - 衍生（任務允許）：`cftc_cu_leg_noncomm_net_w`（Noncomm 多 − 空）。
- 試過但未用：無。CFTC 官方 Socrata 已提供全部所需欄位，不需其他來源。
- 原始回應快取：`raw/disagg_085692_from_2006-01-01.json`、`raw/legacy_085692_from_2006-01-01.json`。

## 欄位與單位

| series | 來源欄位（實際使用） | 來源口徑 |
|---|---|---|
| cftc_cu_oi_w | `open_interest_all` | Disaggregated，全部 |
| cftc_cu_mm_long_w | `m_money_positions_long_all` | Disaggregated，Managed Money 多頭 |
| cftc_cu_mm_short_w | `m_money_positions_short_all` | Disaggregated，Managed Money 空頭 |
| cftc_cu_mm_spread_w | `m_money_positions_spread`（無 `_all` 後綴） | Disaggregated，Managed Money 跨月價差 |
| cftc_cu_pm_long_w | `prod_merc_positions_long`（無 `_all` 後綴） | Disaggregated，Producer/Merchant 多頭 |
| cftc_cu_pm_short_w | `prod_merc_positions_short`（無 `_all` 後綴） | Disaggregated，Producer/Merchant 空頭 |
| cftc_cu_swap_long_w | `swap_positions_long_all` | Disaggregated，Swap Dealer 多頭 |
| cftc_cu_swap_short_w | `swap__positions_short_all`（雙底線為來源原始拼法） | Disaggregated，Swap Dealer 空頭 |
| cftc_cu_leg_noncomm_long_w | `noncomm_positions_long_all` | Legacy，Noncommercial 多頭 |
| cftc_cu_leg_noncomm_short_w | `noncomm_positions_short_all` | Legacy，Noncommercial 空頭 |
| cftc_cu_leg_comm_long_w | `comm_positions_long_all` | Legacy，Commercial 多頭 |
| cftc_cu_leg_comm_short_w | `comm_positions_short_all` | Legacy，Commercial 空頭 |

- 注意：任務原文寫的 `prod_merc_positions_long_all`、`prod_merc_positions_short_all`、`m_money_positions_spread_all` 在此 API 實際欄位不存在，改用上表的無後綴欄位（fetch.py 以候選清單依序嘗試，log 會列出實際使用欄位）。Swap 欄位同理。
- 單位：contracts（來源為口數）。
- 衍生數列只在兩端都有值的日期計算，未插補。
- Disaggregated 與 Legacy 為 CFTC 不同分類口徑，不可直接相加或互換。

## 公布時間

- CFTC COT 資料基準日為每週二（美東），通常於該基準日後的週五美東下午 3:30 左右公布（遇美國假日順延），即資料所屬期間與公布日相差約 3 天。
- 本次抓取時（2026-12-07）最新已公布期間為 2026-12-01；其公布日應為 2026-12-04 左右，之後的 2026-12-08 基準日報告尚未公布。

## 實測結果

**列數與起訖（`series_r4.csv`，共 16,150 列，無重複 `(date, series)`）**

| series | 列數 | 起 | 迄 |
|---|---|---|---|
| cftc_cu_oi_w | 1,069 | 2006-06-13 | 2026-12-01 |
| cftc_cu_mm_long_w | 1,069 | 2006-06-13 | 2026-12-01 |
| cftc_cu_mm_short_w | 1,069 | 2006-06-13 | 2026-12-01 |
| cftc_cu_mm_spread_w | 1,069 | 2006-06-13 | 2026-12-01 |
| cftc_cu_mm_net_w | 1,069 | 2006-06-13 | 2026-12-01 |
| cftc_cu_pm_long_w | 1,069 | 2006-06-13 | 2026-12-01 |
| cftc_cu_pm_short_w | 1,069 | 2006-06-13 | 2026-12-01 |
| cftc_cu_pm_net_w | 1,069 | 2006-06-13 | 2026-12-01 |
| cftc_cu_swap_long_w | 1,069 | 2006-06-13 | 2026-12-01 |
| cftc_cu_swap_short_w | 1,069 | 2006-06-13 | 2026-12-01 |
| cftc_cu_leg_noncomm_long_w | 1,092 | 2006-01-03 | 2026-12-01 |
| cftc_cu_leg_noncomm_short_w | 1,092 | 2006-01-03 | 2026-12-01 |
| cftc_cu_leg_noncomm_net_w | 1,092 | 2006-01-03 | 2026-12-01 |
| cftc_cu_leg_comm_long_w | 1,092 | 2006-01-03 | 2026-12-01 |
| cftc_cu_leg_comm_short_w | 1,092 | 2006-01-03 | 2026-12-01 |

（Disaggregated 來源最早列為 2006-06-13；Legacy 最早列為 2006-01-03，各為來源起點。）

**每個數列最新 3 筆（2026-11-17、11-24、12-01）**

- cftc_cu_oi_w：339,628 / 313,530 / 308,034
- cftc_cu_mm_long_w：51,623 / 47,786 / 43,649
- cftc_cu_mm_short_w：24,276 / 24,638 / 25,434
- cftc_cu_mm_net_w：27,347 / 23,148 / 18,215
- cftc_cu_mm_spread_w：46,728 / 40,289 / 43,702
- cftc_cu_pm_long_w：79,952 / 74,532 / 71,314
- cftc_cu_pm_short_w：113,882 / 102,284 / 100,084
- cftc_cu_pm_net_w：−33,930 / −27,752 / −28,770
- cftc_cu_swap_long_w：53,728 / 53,613 / 56,651
- cftc_cu_swap_short_w：38,555 / 37,036 / 35,927
- cftc_cu_leg_noncomm_long_w：76,467 / 66,808 / 63,659
- cftc_cu_leg_noncomm_short_w：58,690 / 57,201 / 55,460
- cftc_cu_leg_noncomm_net_w：17,777 / 9,607 / 8,199
- cftc_cu_leg_comm_long_w：143,035 / 137,450 / 135,954
- cftc_cu_leg_comm_short_w：161,426 / 147,771 / 143,844

**2026-10 初核對窗口（來源 CSV 值）**

| 日期 | MM 多 | MM 空 | PM 多 | OI |
|---|---|---|---|---|
| 2026-09-29 | 92,872 | 14,163 | 30,734 | 318,376 |
| 2026-10-06 | 77,381 | 15,916 | 41,075 | 318,808 |
| 2026-10-13 | 78,147 | 16,977 | 43,439 | 328,963 |

10-06 與 09-29 相比：MM 多減 15,491、MM 空增 1,753。

**隨機核對 3 筆（與 CFTC Socrata 即時 API 回應比對，2026-12-07 查詢）**

1. Disaggregated 2026-10-06：MM 多 77,381、MM 空 15,916、PM 多 41,075 → 與 CSV 相同。
2. Disaggregated 2026-11-24：MM 多 47,786、MM 空 24,638、PM 多 74,532 → 與 CSV 相同。
3. Legacy 2026-12-01：Commercial 多 135,954 → 與 CSV 相同。

**可重跑檢查**：執行 `fetch.py` 兩次，第二次 `series_r4.csv` 與第一次位元組相同（cmp IDENTICAL）。

## 缺口與異常

- 無缺週：Disaggregated 1,069 列、Legacy 1,092 列，與起點至 2026-12-01 的週數完全相同。
- 日期非全為週二：來源 `report_date_as_yyyy_mm_dd` 在美國假日週會落在週一或週三（例如 2006-06-27 → 2006-07-03 → 2006-07-11），本次依來源原樣保留，未改為週二。使用時若要週二對齊，需另行處理。
- 欄位名稱與任務原文不一致（見「欄位與單位」）；口徑與單位未見變更紀錄，但未另行逐期核對欄位定義變更。
- 歷史起點：任務要求 2015-01-01 起或來源最早，本次取來源最早（Legacy 2006-01-03、Disaggregated 2006-06-13）。
