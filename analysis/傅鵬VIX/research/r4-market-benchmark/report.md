# r4 權重龍頭風向標、市場基準與月度 OPEX 事件日曆：實作報告

日期：2026-12-08。任務資料夾：`analysis/傅鵬VIX/research/r4-market-benchmark/`。
本報告只記錄取得方式與實測事實，不做分析與結論。

## 指標可行性

| 指標 | 判定 | 來源機構與網址 | 取得方式 | 頻率 | 最新已公布期間與數值 | 抓不到或只能部分抓的原因 |
|---|---|---|---|---|---|---|
| NVIDIA 股價風向標（NVDA） | 可抓 | Yahoo Finance Chart API：`https://query1.finance.yahoo.com/v8/finance/chart/NVDA?interval=1d&period1=0` | Yahoo Chart API，`indicators.quote[0].close`（拆分調整）與 `indicators.adjclose`（拆分+配息調整）兩種口徑都存 | 日頻（美股交易日） | 2026-12-07 收盤 130.87 美元 | Yahoo 為非官方端點，不是交易所原始資料。全部歷史 1999-01-22 起。 |
| S&P 500 指數基準（`^GSPC`） | 可抓（Yahoo 段）；1927–1969 只能從專案既有檔取得 | Yahoo Chart API：`https://query1.finance.yahoo.com/v8/finance/chart/%5EGSPC?interval=1d&period1=0` | Yahoo Chart API，close 與 adjclose；另加專案既有 `data/series_2.pkl` 為獨立數列 `legacy_spx_close_pkl` | 日頻（美股交易日） | 2026-12-07 收盤 7222.54 點 | Yahoo 的 `^GSPC` 只回溯到 1970-01-02。1927-12-30 至 1969 年的資料只存在於專案既有 pkl，來源口徑不是 Yahoo。 |
| 月度 OPEX 交割日（事件日曆） | 可抓（規則產生，非網頁抓取） | 規則依據：OCC 月度標準選擇權到期規則（`https://www.theocc.com/`）；休市日依 NYSE 整日休市規則 | `fetch.py` 內建規則計算，不需網路 | 月（每月一次） | 2015-01-01 至 2027-12-31 共 156 列；全部列於 `events_r4.csv`（例如 2026 年：2026-06-18、2026-09-18、2026-11-20、2026-12-18） | OCC 官方到期日頁面（theocc.com）對腳本請求回 403，無法直接取得官方列表，因此以規則計算，並以 Yahoo NVDA 交易日做一致性核對（見「實測結果」）。 |

## 資料來源

### 數列與來源

| series | 來源 | 取得方式 | 備註 |
|---|---|---|---|
| `yf_nvda_close` | Yahoo Finance Chart API（NVDA） | Yahoo Chart API | 口徑見下節 |
| `yf_nvda_adjclose` | 同上 | Yahoo Chart API | 另存為獨立口徑 |
| `yf_spx_close` | Yahoo Finance Chart API（`^GSPC`） | Yahoo Chart API | 1970-01-02 起 |
| `yf_spx_adjclose` | 同上 | Yahoo Chart API | 與 close 逐日相同（見欄位與單位） |
| `legacy_spx_close_pkl` | 專案既有 `data/series_2.pkl`（title=sp500） | 本機 pkl 讀取（`fetch.py` 只讀不寫） | 1927-12-30 至 2026-12-07；與 Yahoo 重疊段逐日相同（因該 pkl 的重疊段已被 Yahoo 值覆寫） |
| `us_monthly_opex`（events） | 規則：OCC 月度到期日＋NYSE 整日休市日 | `fetch.py` 內建規則 | 寫入 `events_r4.csv` |

### 本專案已有資料盤點（動手前先查）

- `C:/code/2025-12-05-MacroMicro-Data/get_yfinance_series.py`：已有 `_yf_chart(symbol)`，使用同一個 Yahoo Chart API 端點與參數（`interval=1d`、`period1=0`、`period2=now`）。其 `TICKERS` 表中有 `2: ("^GSPC", "sp500")`，會寫出 `data/series_2.pkl`。**沒有 NVDA 的 Yahoo 抓取項目。** `fetch.py` 不 import 此檔，而是依同一端點格式獨立實作。
- `data/series_2.pkl`：`title=sp500`，1927-12-30 至 2026-12-07，共 14,618 點。歷史段來自先前的 M² 抓取，近年段被 Yahoo 覆寫。
- `data/series_cboe_SPX.pkl`：`title=CBOE SPX`，1975-01-02 至 2026-11-18，共 13,080 點。本次只用於交叉核對，未寫入 `series_r4.csv`。
- NVDA 相關檔案：`data/lieta_nvda_spot.pkl`（100 點，2026-07-16 至 2026-12-04，來源為 LIETA）、`data/lieta_nvda_flip_dist_pct.pkl`（同上）、`get_lieta_eod_series.py`（LIETA 來源，含 NVDA 代號）。這些都不是 NVDA 完整日線歷史，因此 NVDA 完整歷史由 Yahoo 抓取。

### 試過但未採用的來源

| 來源 | 結果 | 原因 |
|---|---|---|
| Stooq（`stooq.com/q/d/l/`） | 回傳 JavaScript 驗證頁，無 CSV | 需要執行瀏覽器端 JS 驗證，腳本無法直接取得資料，未採用。 |
| FRED（`fredgraph.csv?id=SP500`） | 連線失敗（HTTP 000） | 本次執行時無法連線，未採用。 |
| Yahoo 歷史頁（`finance.yahoo.com/quote/.../history`） | 頁面可取得，但價格列由前端 JS 渲染，原始 HTML 中找不到列資料 | 無法從 HTML 核對，未採用。 |
| Nasdaq 歷史 API（`api.nasdaq.com/api/quote/NVDA/historical`） | NVDA 可取得，但只回傳近期（約 2026-11 至 2026-12）資料；2017、2023 年的查詢回傳 0 筆；指數代號 `SPX` 回傳「Symbol not exists」 | 只用於近期 NVDA 核對，不用於歷史資料。 |
| OCC 到期日頁面（`theocc.com`） | 腳本請求回 403 | 改用規則計算。 |
| NYSE 假日頁（`nyse.com/markets/hours-calendars`） | 回 302 | 不作為資料來源。假日改以規則計算。 |

## 欄位與單位

- `series_r4.csv`：欄位 `date,series,value,unit`；日期為美股交易日（美東）；主鍵 `(date, series)` 無重複；依 `series`、`date` 升冪排序。
- `unit`：NVDA 兩個數列為 `usd`，S&P 500 三個數列（含 legacy）為 `index_pts`。
- **NVDA `yf_nvda_close`**：Yahoo `indicators.quote[0].close`。已拆分調整，未配息調整。驗證：2024-06-07 收盤 120.888、2024-06-10 收盤 121.79，拆分日前後連續、沒有約 10 倍的跳變，表示 close 已拆分調整。
- **NVDA `yf_nvda_adjclose`**：Yahoo `indicators.adjclose`。拆分與配息皆調整。與 close 在 7,012 個交易日中有 7,008 日數值不同（差異來自配息調整），其餘 4 日相同。
- **S&P 500 `yf_spx_close`** 與 **`yf_spx_adjclose`**：指數無配息調整，兩者在 14,355 個交易日中逐日相同（0 日不同）。
- `legacy_spx_close_pkl`：專案既有 pkl 的原始值，只做 round 6 位。
- 數值存為 6 位有效數字（`float(f"{v:.6g}")`），未做其他換算。原因見「缺口與異常」第 7 點。
- `events_r4.csv`：欄位 `date,event,detail,source_url`，`event` 固定為 `us_monthly_opex`，`detail` 標註季度三巫/四巫與休市調整原因。
- Yahoo 時間戳換算：以 `America/New_York` 時區將 UTC epoch 轉為美東日期，`fetch.py` 會檢查 Yahoo 回傳的 `exchangeTimezoneName` 必須為 `America/New_York`，否則報錯。

## 公布時間

- **Yahoo 日線**：美股收盤後更新，時點不固定（通常當晚至隔日）。`fetch.py` 只保證取得截至執行時已公布的交易日。本次執行時最新交易日為 2026-12-07（2026-12-08 為執行當日，當時尚未有完整收盤資料）。
- **OPEX 事件日曆**：到期日由規則預先確定，沒有公布延遲。
- 資料所屬期間與公布日期的差距：收盤價為當日收盤；Yahoo 公布時點不固定，無法精確量化延遲。

## 實測結果

### 執行與輸出

- `fetch.py` 首次執行：NVDA 與 ^GSPC 各抓一次 Yahoo 並寫入 `raw/`，再寫 `series_r4.csv`、`series_catalog.csv`、`events_r4.csv`。
- 首次執行：NVDA 與 ^GSPC 各抓一次 Yahoo，寫入 `raw/yf_NVDA.json`、`raw/yf_GSPC.json`。
- 重跑（讀取快取）：三個輸出檔逐位元一致（多次重跑 SHA-256 相同）。
- `--start 2026-01-01`：合併 234 列，三個輸出檔逐位元不變。
- `--refresh`：重新抓 Yahoo 後，`series_r4.csv` 會有少量 `yf_nvda_adjclose` 末位改變（見「缺口與異常」第 7 點）；`yf_nvda_close`、`yf_spx_*` 與 legacy 數列在本次兩次 refresh 間皆未改變。

### 各 CSV 列數與起訖日

| 檔案 | 列數 | 起訖 |
|---|---|---|
| `series_r4.csv` | 57,352 | 1927-12-30 至 2026-12-07 |
| `series_catalog.csv` | 5 數列 | — |
| `events_r4.csv` | 156 | 2015-01-16 至 2027-12-17 |

各數列列數與起訖：

| series | 列數 | 起訖 |
|---|---|---|
| `yf_nvda_close` | 7,012 | 1999-01-22 至 2026-12-07 |
| `yf_nvda_adjclose` | 7,012 | 1999-01-22 至 2026-12-07 |
| `yf_spx_close` | 14,355 | 1970-01-02 至 2026-12-07 |
| `yf_spx_adjclose` | 14,355 | 1970-01-02 至 2026-12-07 |
| `legacy_spx_close_pkl` | 14,618 | 1927-12-30 至 2026-12-07 |

### 每個數列最新 3 筆

- `yf_nvda_close`：2026-12-03 150.57；2026-12-04 138.81；2026-12-07 130.87
- `yf_nvda_adjclose`：2026-12-03 150.57；2026-12-04 138.81；2026-12-07 130.87（與 close 三筆相同）
- `yf_spx_close`：2026-12-03 7405.98；2026-12-04 7297.07；2026-12-07 7222.54
- `yf_spx_adjclose`：同上（三筆相同）
- `legacy_spx_close_pkl`：2026-12-03 7405.98；2026-12-04 7297.07；2026-12-07 7222.54

### 隨機抽 3 個數字回來源核對

抽樣方式：固定種子 `random.Random(20261208)`，從 CSV 中抽樣。

1. **NVDA**（抽樣範圍 2026-11-01 至 2026-12-07，對照 Nasdaq 歷史 API，該 API 只涵蓋約近兩個月）
   - 2026-11-24：本檔 155.38 ／ Nasdaq 155.38，相符
   - 2026-11-09：本檔 178.67 ／ Nasdaq 178.67，相符
   - 2026-12-02：本檔 151.72 ／ Nasdaq 151.72，相符
2. **S&P 500**（抽樣範圍 2015 年以後，對照 `data/series_cboe_SPX.pkl`，即 CBOE SPX 歷史）
   - 2017-09-20：本檔 2508.24 ／ CBOE 2508.24，相符
   - 2023-04-27：本檔 4135.35 ／ CBOE 4135.35，相符
   - 2025-12-18：本檔 6774.76 ／ CBOE 6774.76，相符

核對結果：3/3 與 NVDA 第二來源相符；3/3 與 S&P 500 第二來源（CBOE）相符。

### S&P 500 與 CBOE SPX 的全面比對（非抽樣）

- Yahoo `yf_spx_close` 與 CBOE SPX 於 13,079 個重疊交易日比對。
- 差異超過 0.01% 的日數：51 日（多為 1981–2021 年的個別日期）。
- 最大差異：2000-12-22，Yahoo 1305.95 ／ CBOE 1274.86，差 2.44%。
- 差異未做修正，數值保持來源值。

### 事件日曆核對

- 規則產生 156 列（2015-01-01 至 2027-12-31）。
- 以 Yahoo NVDA 交易日（1999-01-22 至 2026-12-07）核對 143 個月：規則到期日均為交易日，未調整的第三週五均為交易日，調整的第三週五均不是交易日。核對結果全部一致。
- 已知案例斷言 4/4 通過：2019-04-19→2019-04-18（Good Friday）、2022-04-15→2022-04-14（Good Friday）、2025-04-18→2025-04-17（Good Friday）、2026-06-19→2026-06-18（Juneteenth）。

## 缺口與異常

1. **S&P 500 1927–1969**：Yahoo `^GSPC` 只到 1970-01-02。1927-12-30 至 1969-12-31 的資料只在 `legacy_spx_close_pkl`，來源為先前的 M² 抓取，本次只能確認與 CBOE 的重疊段（僅覆蓋 1975 年以後）一致，無法對 1927–1969 做獨立核對。
2. **S&P 500 Yahoo 與 CBOE 的個別日差異**：如上節，51 日差異（最大 2000-12-22，2.44%），未修正。
3. **NVDA 歷史獨立核對**：本次只能以 Nasdaq 核對 2026-11 至 2026-12 的資料；1999–2026-10 的歷史段沒有可用的獨立第二來源（Stooq 與 FRED 本次不可用，Yahoo 歷史頁無列資料）。因此 1999 至 2026-10 的 NVDA 數值未經獨立核對。
4. **NVDA 拆分**：Yahoo `close` 為拆分調整後的值。拆分前的歷史已被 Yahoo 回溯調整；`fetch.py` 每次重跑會以新值覆寫同日期，符合 Yahoo 回溯改寫的情況。
5. **OPEX 規則**：本次依規則產生，未取得 OCC 官方列表。本次規則結果中，2026 年 11 月的到期日為 2026-11-20（第三個週五，無休市調整），文中提到的日期本次未與之比對。未建模臨時休市（例如特殊哀悼日、颶風停市）；這類事件若落在第三週五，交易日核對只能在 Yahoo 涵蓋期間發現。
6. **Yahoo 非官方端點**：Yahoo Chart API 不是官方公開 API，端點格式可能改變。`fetch.py` 會檢查回傳的交易所時區，並在回傳無結果時報錯（附 `chart.error` 訊息）。
7. **adjclose 浮點雜訊**：Yahoo 的 `indicators.adjclose` 在不同請求之間有約 1e-5 等級的浮點差異（同一天數值在兩次請求間不同）。兩次 `--refresh` 間，`yf_nvda_adjclose` 分別有 467、430 列（相對 6 位有效數字的值）末位不同；`yf_nvda_close`、`yf_spx_close`、`yf_spx_adjclose` 與 legacy 數列則無改變。以 `raw/` 快取重跑為逐位元一致，因此日常更新應用快取、只在需要時 `--refresh`。
8. **資料截止**：本次結果截至 2026-12-07 的交易日。2026-12-08 之後的收盤資料不在本次結果中。

## 執行方式

```
PYTHONUTF8=1 C:/code/2025-12-05-MacroMicro-Data/venv/Scripts/python.exe fetch.py
PYTHONUTF8=1 C:/code/2025-12-05-MacroMicro-Data/venv/Scripts/python.exe fetch.py --start 2026-01-01
PYTHONUTF8=1 C:/code/2025-12-05-MacroMicro-Data/venv/Scripts/python.exe fetch.py --refresh
```

- 本次未使用 `run_in_background`。執行在前景完成。
- 沒有遺留的背景程序。
