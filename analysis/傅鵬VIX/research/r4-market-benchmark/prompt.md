# 任務 r4：權重龍頭風向標、市場基準與月度 OPEX 事件日曆

先讀 `C:/code/2025-12-05-MacroMicro-Data/analysis/傅鵬VIX/research/_common.md` 並遵守。
任務資料夾：`C:/code/2025-12-05-MacroMicro-Data/analysis/傅鵬VIX/research/r4-market-benchmark/`

輸出 CSV 檔名：`series_r4.csv`、`series_catalog.csv`，以及事件型資料 `events_r4.csv`。歷史至少從 2015-01-01 起（來源有更早則全抓）。

## 先確認本專案已有數據

動手前先查看：
- `C:/code/2025-12-05-MacroMicro-Data/get_yfinance_series.py`（已驗證 Yahoo Finance Chart API：`https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1d&period1=0&period2=...`）
- `C:/code/2025-12-05-MacroMicro-Data/data/series_2.pkl`（`^GSPC` S&P 500 既有資料）與是否已有 `NVDA` 相關檔案，將盤點結果寫進 `report.md`。
- `fetch.py` 仍需獨立透過 Yahoo Finance Chart API 抓取並寫入 `raw/` 與 `series_r4.csv`，確保可獨立重跑與增量更新。

## 要取得的數列與事件

1. **NVIDIA 股價風向標（NVDA）**：Yahoo Finance Chart API `NVDA`，日頻收盤價（確認為拆分調整後 `close` 還是 `adjclose`，並在 `report.md` 說明口徑；建議以 Yahoo chart `indicators.quote[0].close`，即已按拆分調整之收盤價）。series `yf_nvda_close`，單位 `usd`。
2. **S&P 500 指數基準（`^GSPC`）**：Yahoo Finance Chart API `^GSPC`，日頻收盤價。series `yf_spx_close`，單位 `index_pts`。
3. **月度 OPEX 交割日事件檔（`events_r4.csv`）**：
   - 欄位：`date,event,detail,source_url`
   - 範圍：2015-01-01 至 2027-12-31 的所有美股月度標準期權到期日（每月第三個週五；若遇美股休市日如 Good Friday 耶穌受難日，則依 OCC 規則提前至前一個交易日週四）。
   - `event` 欄統一填 `us_monthly_opex`；`detail` 標註是否為季度三巫／四巫日（3、6、9、12 月標註 `Quarterly Triple/Quadruple Witching`）以及若因假日提前則註明原因（例如 `Adjusted to Thursday due to Good Friday`）。
   - 規則與假日處理必須寫在 `fetch.py` 中自動生成，並核對至少 3 個已知假日調整案例（如 Good Friday 落在第三個週五的年份，例如 2019-04-19→2019-04-18、2022-04-15→2022-04-14、2025-04-18→2025-04-17）。

## 注意

- 原始 Yahoo JSON 回應快取在 `raw/`（例如 `raw/yf_NVDA.json`、`raw/yf_GSPC.json`）。
- 檢查並記錄 Yahoo Chart API 時間戳轉交易日的時區處理（美東交易日 `America/New_York`，避免 UTC 換算造成跨日偏移）。

---

## 指標可行性確認（必做，優先於其他工作）

下列指標是使用者要持續觀察的清單。對每一項判定「可抓／部分可抓／抓不到」，寫進 `report.md` 的 `## 指標可行性` 表格。

括號裡的文章數字只用來說明要查的對象。你只需確認來源能否取得，數值以官方來源為準，不要因為吻合或不吻合而修改。

1. NVIDIA 股價風向標（通道考驗位 `~150`，壓測 `$132.0`）
2. S&P 500 指數基準（輔助對齊 Gamma Flip 與下跌幅度）
3. 月度 OPEX 交割日（文中「11/19 OPEX 前」及每月 OPEX 重置時間窗）
