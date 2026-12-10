# r3：美國科技巨頭 CapEx / OCF / FCF 與 10 年期公債殖利率 — 取得報告

日期：2026-12-07（執行日）

## 指標可行性

| 指標 | 判定 | 來源機構與網址 | 取得方式 | 頻率 | 最新已公布期間與數值 | 抓不到或只能部分抓的原因 |
|---|---|---|---|---|---|---|
| #12 美國科技巨頭資本支出 CapEx（MSFT, GOOGL, AMZN, META） | 可抓 | SEC EDGAR companyfacts：https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json | 10-Q/10-K 的 XBRL 現金流項目；Q2、Q3 以 YTD 差分還原單季 | 季（財報） | 2026 Q3（期末 2026-09-30，日曆季 `2026-07-01`）：MSFT 39,367,000,000、GOOGL 51,355,000,000、AMZN 77,259,000,000、META 33,942,000,000 USD | 無。AMZN 2017 Q2 單季缺值（見「缺口與異常」）。 |
| #13 美國科技巨頭自由現金流 FCF（OCF − CapEx） | 可抓 | 同上（FCF 為衍生值） | OCF 與 CapEx 相減 | 季（財報） | 2026 Q3：MSFT +18,633,000,000、GOOGL −9,065,000,000、AMZN −34,837,000,000、META −1,157,000,000 USD；四家合計 −26,426,000,000 USD | FCF 為衍生值；缺值時不計算。 |
| #14 美國 10 年期公債殖利率（DGS10） | 可抓 | FRED DGS10：https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10 | 直接下載 CSV | 日（交易日） | 2026-12-03：5.08 %（最新列） | 無。假日無列，未插補。 |

指標 #14 的 2026-07-01 至 2026-12-03 期間：收盤值高於 5 % 的交易日共 33 筆，最後一筆為 2026-12-03（5.08）；期間最高值 5.31（2026-10-05）。以上為數列內容的整理，不做判斷。

## 資料來源

- **SEC EDGAR companyfacts**（MSFT CIK 0000789019、GOOGL CIK 0001652044、AMZN CIK 0001018724、META CIK 0001326801）。User-Agent：`MacroMicroResearch/1.0 (research use)`。原始回應存於 `raw/sec_companyfacts_*.json`。
- **FRED DGS10**（`cosd=2015-01-01`）。原始回應存於 `raw/fred_DGS10.csv`。
- **yfinance `quarterly_cashflow`**：僅用於交叉核對最新 5 季，未寫入 CSV。
- 試過但未採用：無。

單季還原方法（`fetch.py` 的 `quarterly_from_concept`）：
1. 優先採用 10-Q 原生的 3 個月期間值（起迄日相差 80–100 天）。
2. 沒有 3 個月值時，以同一會計年度起日的累計值相減：Q2 = YTD6M − YTD3M、Q3 = YTD9M − YTD6M、Q4 = FY − YTD9M。差分只在相鄰季末之間進行，且只使用同一 XBRL 概念內的值（不跨概念相減）。
3. 同一期間有多次申報時（例如後續 10-K 重編），取申報日最新者。

## 欄位與單位

- 檔案格式：`date,series,value,unit`，`date` 為該財報季所屬日曆季第一天（Q1 = `01-01`、Q2 = `04-01`、Q3 = `07-01`、Q4 = `10-01`）。
- 單位：CapEx、OCF、FCF 與合計皆為 `USD`（整數，未換算為百萬）。CapEx 為正值（即 XBRL `PaymentsToAcquirePropertyPlantAndEquipment` 或 `PaymentsToAcquireProductiveAssets` 的申報值）。FCF = OCF − CapEx，可為負。
- 殖利率單位 `percent`。
- XBRL 概念與原始名稱：
  - CapEx：`PaymentsToAcquirePropertyPlantAndEquipment`（MSFT「Additions to property and equipment」；GOOGL、META、AMZN 2015–2017Q1「Purchases of property and equipment」）；`PaymentsToAcquireProductiveAssets`（AMZN 2017Q3 起，「Purchases of property and equipment」）。
  - OCF：`NetCashProvidedByUsedInOperatingActivities`；MSFT 2015Q1–2016Q3 改用 `NetCashProvidedByUsedInOperatingActivitiesContinuingOperations`（見下）。
- 合計（`hyperscaler4_*`）：僅在四家同季皆有值時加總。

## 公布時間

| 來源 | 通常公布時間 | 資料所屬期間與公布日期的差距 |
|---|---|---|
| SEC 10-Q（季） | 季末後約 3–4 週（依 raw 申報日：META 2026-10-22、MSFT 2026-10-28、GOOGL 2026-10-29、AMZN 2026-10-30，皆為 2026 Q3） | 2026 Q3 期末 2026-09-30，申報日距期末 22–30 天 |
| SEC 10-K（年） | 年度結束後約 4–5 週（依 raw 申報日：MSFT FY2026 為 2026-07-29；META CY2025 為 2026-01-29；GOOGL CY2025 為 2026-02-05） | 用於 Q4 差分 |
| FRED DGS10 | 美國財政部於交易日收盤後公布，FRED 更新時間未在本次驗證 | 日期即交易日；本次未驗證 FRED 實際延遲 |

MSFT 財年為 7 月至次年 6 月。MSFT 的季末為 3/6/9/12 月，與日曆季末一致，因此 `date` 不需位移；只是財年編號不同（例如 2026-09-30 為 FY2027 Q1）。

## 實測結果

- `series_r3.csv`：總列數 3,682（不含表頭）。主鍵 `(date, series)` 無重複；依 `series`、`date` 升冪排序。
- `series_catalog.csv`：16 列（不含表頭）。

各數列列數與起訖（`date` 為日曆季第一天；FRED 為交易日）：

| series | 列數 | 起 | 迄 |
|---|---|---|---|
| msft_capex_q | 47 | 2015-01-01 | 2026-07-01 |
| googl_capex_q | 47 | 2015-01-01 | 2026-07-01 |
| amzn_capex_q | 46 | 2015-01-01 | 2026-07-01 |
| meta_capex_q | 47 | 2015-01-01 | 2026-07-01 |
| msft_ocf_q | 47 | 2015-01-01 | 2026-07-01 |
| googl_ocf_q | 47 | 2015-01-01 | 2026-07-01 |
| amzn_ocf_q | 47 | 2015-01-01 | 2026-07-01 |
| meta_ocf_q | 47 | 2015-01-01 | 2026-07-01 |
| msft_fcf_q | 47 | 2015-01-01 | 2026-07-01 |
| googl_fcf_q | 47 | 2015-01-01 | 2026-07-01 |
| amzn_fcf_q | 46 | 2015-01-01 | 2026-07-01 |
| meta_fcf_q | 47 | 2015-01-01 | 2026-07-01 |
| hyperscaler4_capex_q | 46 | 2015-01-01 | 2026-07-01 |
| hyperscaler4_ocf_q | 47 | 2015-01-01 | 2026-07-01 |
| hyperscaler4_fcf_q | 46 | 2015-01-01 | 2026-07-01 |
| us_10y_yield_d | 2,981 | 2015-01-02 | 2026-12-03 |

每個數列最新 3 筆（單位：USD；殖利率為 %）：

| series | 2026-01-01 | 2026-04-01 | 2026-07-01 |
|---|---|---|---|
| msft_capex_q | 30,876,000,000 | 35,802,000,000 | 39,367,000,000 |
| googl_capex_q | 35,674,000,000 | 44,924,000,000 | 51,355,000,000 |
| amzn_capex_q | 44,203,000,000 | 54,208,000,000 | 77,259,000,000 |
| meta_capex_q | 18,997,000,000 | 30,116,000,000 | 33,942,000,000 |
| msft_ocf_q | 46,679,000,000 | 55,441,000,000 | 58,000,000,000 |
| googl_ocf_q | 45,790,000,000 | 39,069,000,000 | 42,290,000,000 |
| amzn_ocf_q | 26,032,000,000 | 45,387,000,000 | 42,422,000,000 |
| meta_ocf_q | 32,226,000,000 | 31,862,000,000 | 32,785,000,000 |
| msft_fcf_q | 15,803,000,000 | 19,639,000,000 | 18,633,000,000 |
| googl_fcf_q | 10,116,000,000 | −5,855,000,000 | −9,065,000,000 |
| amzn_fcf_q | −18,171,000,000 | −8,821,000,000 | −34,837,000,000 |
| meta_fcf_q | 13,229,000,000 | 1,746,000,000 | −1,157,000,000 |
| hyperscaler4_capex_q | 129,750,000,000 | 165,050,000,000 | 201,923,000,000 |
| hyperscaler4_ocf_q | 150,727,000,000 | 171,759,000,000 | 175,497,000,000 |
| hyperscaler4_fcf_q | 20,977,000,000 | 6,709,000,000 | −26,426,000,000 |

`us_10y_yield_d` 最新 3 筆（日期：%）：2026-12-01 5.06、2026-12-02 5.07、2026-12-03 5.08。

### 交叉核對（yfinance，最新 5 季）

yfinance 的 CapEx 為負值，比對時取絕對值。MSFT、GOOGL、META、AMZN 的 OCF 與 CapEx 最新 5 季（2025 Q3 至 2026 Q3，AMZN 的 2026 Q2 不在 yfinance 回傳的前 5 欄，改由 SEC 值保留）全部與 CSV 一致。

### 隨機抽樣回到原始 SEC 回應核對（3 筆）

1. `meta_ocf_q` 2023-10-01 = 19,404,000,000：原始回應 FY2023（2023-01-01 至 2023-12-31）= 71,113,000,000；Q3 YTD（2023-01-01 至 2023-09-30）= 51,709,000,000；差分 = 19,404,000,000 ✓
2. `amzn_ocf_q` 2024-07-01 = 25,971,000,000：原始回應 10-Q 單季（2024-07-01 至 2024-09-30）= 25,971,000,000 ✓
3. `msft_ocf_q` 2016-10-01 = 6,293,000,000：原始回應 10-Q 單季（2016-10-01 至 2016-12-31）= 6,293,000,000 ✓

### 重跑一致性

`fetch.py` 於既有 `raw/` 快取下重跑一次，`series_r3.csv` 與重跑前的內容逐位元組相同（`cmp` 無差異）。

## 缺口與異常

1. **AMZN 2017 Q2（date `2017-04-01`）CapEx 缺值**：SEC companyfacts 中 2017 年 6 個月與 3 個月的 PaymentsToAcquirePropertyPlantAndEquipment 皆無 2017-06-30 期末值；PaymentsToAcquireProductiveAssets 在 2017-09-30 前也沒有值。因此 `amzn_capex_q`、`amzn_fcf_q`、`hyperscaler4_capex_q`、`hyperscaler4_fcf_q` 在此季留空（不插補）。`amzn_ocf_q` 在此季有值。
2. **概念交接點（AMZN）**：`PaymentsToAcquirePropertyPlantAndEquipment` 最後一季為 2017-03-31；`PaymentsToAcquireProductiveAssets` 最早一季為 2017-09-30。兩者在 2017 年間沒有重疊期間可比對，交接前後的口徑（是否包含無形資產、是否扣除其他項目）未在 SEC 原文中逐項核對。2017-09-30 之後的 PaymentsToAcquireProductiveAssets 與 yfinance 最新 5 季一致。
3. **MSFT OCF 概念切換（2015 Q1 至 2016 Q3）**：此期間 MSFT 的總額概念 `NetCashProvidedByUsedInOperatingActivities` 沒有單季或累計值，改用 `NetCashProvidedByUsedInOperatingActivitiesContinuingOperations`（續營部門現金流）。該期間的數字為續營口徑；FY2016 年度（2015-07-01 至 2016-06-30）總額概念亦有申報值 33,325,000,000 USD。此段 MSFT OCF 與後續 FCF 為續營口徑，未與總額口徑比對；口徑差異的幅度未量化。
4. **MSFT 重編**：2015–2016 年期間有多次申報（例如 Q1 FY2016 的 2015-07-01 至 2015-09-30 CapEx 在 2015 年原申報與 2016-10 申報的 OCF 不同），依「取最新申報」原則採用後續重編值。原始申報值未另存。
5. **資料期間尚未公布**：2026 Q4（2026-10-01）及之後的財報在執行日尚未公布，故未收。FRED DGS10 2026-12-03 為最新已公布交易日。
6. **FRED 空值列**：FRED 原始回應中無值的交易日（假日）未寫入 CSV，共約 129 列（原始 CSV 行數 3,111 扣除表頭與 2,981 筆有值列）。
7. **殖利率無插補**：假日與無值日期皆未填補。
