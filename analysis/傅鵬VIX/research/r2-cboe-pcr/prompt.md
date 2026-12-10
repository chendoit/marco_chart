# 任務 r2：CBOE Put/Call Ratio 三層擴散（Equity / Total / Index）

先讀 `C:/code/2025-12-05-MacroMicro-Data/analysis/傅鵬VIX/research/_common.md` 並遵守。
任務資料夾：`C:/code/2025-12-05-MacroMicro-Data/analysis/傅鵬VIX/research/r2-cboe-pcr/`

輸出 CSV 檔名：`series_r2.csv`，另有 `series_catalog.csv`。歷史盡量拉長（2006 或 2015 起至最新已公布交易日）。

## 先確認本專案已有數據

動手前先查看：
- `C:/code/2025-12-05-MacroMicro-Data/get_cboe_pcr.py`（已驗證雙源管線：`totalpc.csv` 涵蓋 2006-11 ~ 2019-10-04，以及 `https://www.cboe.com/markets/us/options/market-statistics/daily/?dt=YYYY-MM-DD` 涵蓋 2019-10-07 至今，使用 `curl_cffi.requests` + `impersonate="chrome"`）
- `C:/code/2025-12-05-MacroMicro-Data/data/series_1650.pkl`（檢查本機是否已有 Total P/C 歷史資料與最新日期，寫進 `report.md`）
- 同時測試 CBOE CDN 同目錄下是否有 `equitypc.csv` 與 `indexpc.csv`（`https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/`）。

## 要取得的數列

1. **個股 Put/Call Ratio（Equity P/C，灰線）**：CBOE 歷史 CSV（若 `equitypc.csv` 可用）+ Daily Market Statistics 頁面中的 `EQUITY PUT/CALL RATIO`，日頻。series `cboe_pcr_equity`，單位 `ratio`。
2. **全市場綜合 Put/Call Ratio（Total P/C，橙線）**：CBOE `totalpc.csv` + Daily Market Statistics 頁面中的 `TOTAL PUT/CALL RATIO`，日頻。series `cboe_pcr_total`，單位 `ratio`。
3. **指數 Put/Call Ratio（Index P/C，藍線）**：CBOE 歷史 CSV（若 `indexpc.csv` 可用）+ Daily Market Statistics 頁面中的 `INDEX PUT/CALL RATIO`，日頻。series `cboe_pcr_index`，單位 `ratio`。

## 注意

- **一次請求解析三條**：2019-10-07 起抓 `daily/?dt=YYYY-MM-DD` 時，單日 SSR HTML payload 的 `optionsData.ratios` 同時包含 TOTAL / EQUITY / INDEX 三項比率。務必一次請求同時解析出全部三條，不要分開打三次！
- **只打週一至週五**（跳過週末），並快取解析出的單日 JSON（或精簡結構）至 `raw/`，重跑時讀快取不重打網路。
- **邊抓邊寫（長回補規則）**：2019-10-07 至今約 1,800 個交易日，限速 `0.3~0.4` 秒約需 10~15 分鐘。`fetch.py` 必須每處理 50 個交易日就把最新結果合併寫出一次 `series_r2.csv`，避免中斷重跑。
- 驗證 `selectedDate == 要求日期`，若頁面把日期 reset 代表當天為假日或無資料，跳過不填值。
- **必須等歷史回補完全跑完、確認 CSV 完整且無漏段後，才可寫 `task.done`**。

---

## 指標可行性確認（必做，優先於其他工作）

下列指標是使用者要持續觀察的清單。對每一項判定「可抓／部分可抓／抓不到」，寫進 `report.md` 的 `## 指標可行性` 表格。

括號裡的文章數字只用來說明要查的對象。你只需確認來源能否取得，數值以官方來源為準，不要因為吻合或不吻合而修改。

1. 個股 P/C（灰線，紅線 `> 0.80`，實盤 `~0.72` / 壓測 `0.88`）
2. 全市場綜合 P/C（橙線，紅線 `> 1.25`，實盤 `~1.05` / 壓測 `1.34`）
3. 指數 P/C（藍線，紅線 `> 1.25` 站穩，實盤 `~1.15` / 壓測 `1.42`）
