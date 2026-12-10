# 任務 r2：CBOE Put/Call Ratio 三層（Equity / Total / Index）報告

資料截止：2026-12-07（最新已公布交易日）。產出日：2026-12-08 ~ 12-09。

## 指標可行性

| 指標 | 判定 | 來源機構與網址 | 取得方式 | 頻率 | 最新已公布期間與數值 | 抓不到或只能部分抓的原因 |
|---|---|---|---|---|---|---|
| 個股 P/C（Equity P/C，series `cboe_pcr_equity`） | 可抓 | Cboe：`https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/equitypc.csv`（2006-11-01~2019-10-04）；`https://www.cboe.com/markets/us/options/market-statistics/daily/?dt=YYYY-MM-DD`（2019-10-07 起） | CDN CSV 的 `P/C Ratio` 欄，加上頁面 SSR payload 的 `EQUITY PUT/CALL RATIO` | 日（交易日） | 2026-12-07：0.60 | 無。2019-10-05、10-06 為週末，2019-10-07 起由頁面接續，無缺段 |
| 全市場綜合 P/C（Total P/C，series `cboe_pcr_total`） | 可抓 | Cboe：`.../totalpc.csv`（2006-11-01~2019-10-04）；Daily Market Statistics 頁面（2019-10-07 起） | CDN CSV 的 `P/C Ratio` 欄，加上頁面 `TOTAL PUT/CALL RATIO` | 日（交易日） | 2026-12-07：0.92 | 無 |
| 指數 P/C（Index P/C，series `cboe_pcr_index`） | 可抓 | Cboe：`.../indexpc.csv`（2006-11-01~2019-10-04）；Daily Market Statistics 頁面（2019-10-07 起） | CDN CSV 的 `P/C Ratio` 欄，加上頁面 `INDEX PUT/CALL RATIO` | 日（交易日） | 2026-12-07：1.03 | 無 |

## 資料來源

- **歷史段 2006-11-01 ~ 2019-10-04**：CBOE CDN 歷史 CSV（`totalpc.csv`、`equitypc.csv`、`indexpc.csv`），三支檔案皆可取得，結尾皆為 2019-10-04。原始檔存於 `raw/cdn_*.csv`。
- **2019-10-07 起**：CBOE Daily Market Statistics 頁面，每個平日請求一次，從 SSR payload 的 `optionsData.ratios` 同時解析三項比率。單日解析結果快取於 `raw/daily_YYYY-MM-DD.json`。
- **本專案既有資料盤點**：
  - `data/series_1650.pkl`（Total P/C，`us-put-call-ratio-total`）共 5,056 筆，2006-11-01 ~ 2026-12-07。
  - 其 Total 值與 CDN `totalpc.csv` 歷史段 3,253 筆逐筆一致（0 差異）。
  - 2019-10-07 起的 Total 值與本次抓取結果也一致（見〈實測結果〉）。
  - `get_cboe_pcr.py` 的管線與本任務使用同樣的兩個來源；本任務沒有改動它。
- **未使用的來源**：無。本次沒有用 Yahoo、SqueezeMetrics 等第三方來源補值。
- **未抓的項目**：同一頁面的 `EXCHANGE TRADED PRODUCTS PUT/CALL RATIO`、CDN CSV 的成交量欄位（CALLS / PUTS / TOTAL），因為任務只要求三條 P/C 比率。

## 欄位與單位

- 單位：`ratio`（比率，無單位）。
- 數值精度與來源相同，保留來源公布的字串（CDN 歷史段多為 2 位小數）。
- 來源原始名稱：
  - CDN CSV：`P/C Ratio`（最後一欄）。
  - 頁面：`TOTAL PUT/CALL RATIO`、`EQUITY PUT/CALL RATIO`、`INDEX PUT/CALL RATIO`。
- 口徑：CBOE 公布的 put/call 比率，統計範圍依 CBOE 定義（個股、指數、全市場）。本任務沒有自行計算任何比率。

## 公布時間

- 資料所屬期間為交易日（`date` 欄），不是公布日。
- 歷史 CDN CSV 結束於 2019-10-04，之後 CDN 檔案不再更新。
- 2019-10-07 起的資料依 Daily Market Statistics 頁面，通常於交易日收盤後更新。實際延遲未實測，`series_catalog.csv` 已註明。
- 假日與未公布日不填值。

## 實測結果

### CSV 狀態

- 檔案：`series_r2.csv`，總列數 15,168（每條序列 5,056 列）。
- 主鍵 `(date, series)` 重複數：0。
- 期間：每條序列 2006-11-01 ~ 2026-12-07。
- 排序：依 `series`、再依 `date` 升冪。
- 每條序列的最後 3 筆：

| 序列 | 2026-12-03 | 2026-12-04 | 2026-12-07 |
|---|---|---|---|
| cboe_pcr_equity | 0.47 | 0.64 | 0.60 |
| cboe_pcr_total | 0.80 | 0.91 | 0.92 |
| cboe_pcr_index | 0.93 | 1.08 | 1.03 |

- 可重跑性：`fetch.py --start 2026-11-01` 重跑，列數維持 15,168、重複數 0、結果與前次一致。
- 完整全歷史重跑（不加 `--start`）在收尾時因系統記憶體不足被中止，未完成。CSV 在中止前已由前一次完整回補寫入完成，不受影響。

### 隨機抽樣核對（直接打 CBOE 頁面，非快取）

| 日期 | 序列 | CSV 值 | CBOE 頁面值 | 結果 |
|---|---|---|---|---|
| 2020-06-15 | cboe_pcr_total | 0.88 | 0.88 | 一致 |
| 2020-06-15 | cboe_pcr_equity | 0.51 | 0.51 | 一致 |
| 2020-06-15 | cboe_pcr_index | 1.22 | 1.22 | 一致 |
| 2024-03-01 | cboe_pcr_total | 0.97 | 0.97 | 一致 |
| 2024-03-01 | cboe_pcr_equity | 0.60 | 0.60 | 一致 |
| 2024-03-01 | cboe_pcr_index | 1.13 | 1.13 | 一致 |
| 2026-12-04 | cboe_pcr_total | 0.91 | 0.91 | 一致 |
| 2026-12-04 | cboe_pcr_equity | 0.64 | 0.64 | 一致 |
| 2026-12-04 | cboe_pcr_index | 1.08 | 1.08 | 一致 |

- 另外，`data/series_1650.pkl` 的 Total 值與本次 CSV 的 `cboe_pcr_total` 在 2019-10-07 起的 1,803 個重疊日逐日比對：差異 0，且兩邊的日期集合完全相同（pkl 獨有 0 日、CSV 獨有 0 日）。
- 抽樣日期：3 個，每個日期核對 3 條序列，共 9 筆，全部一致。

## 缺口與異常

- **無資料的平日（2019-10-07 ~ 2026-12-07）**：共 68 個平日沒有值。
  - 這 68 日的頁面都是 `optionsData: null`，且 `selectedDate` 被重設，是美股休市日（聖誕、元旦、感恩節、獨立日、陣亡將士紀念日、勞動節等）。
  - 例如：2019-11-28、2020-02-17、2021-04-02、2025-06-19、2026-07-03、2026-11-26。
  - 這些日子在 CSV 中沒有列，不填值。
- **失敗日誌中的錯誤**：
  - 回補期間共有 67 筆出現「缺少比率」錯誤，原因是 `fetch.py` 初版把 `optionsData: null` 的休市日當成解析錯誤。
  - 修正後（判為無資料）的重跑沒有再出現失敗（最後 `--start 2026-11-01` 的重跑為 0 失敗；全歷史的收尾重跑在 2024-05-10 前為 0 失敗，之後被中止）。
- **口徑或單位變更**：CDN 歷史段與頁面段的欄位與單位一致（皆為比率）。兩段交界處（2019-10-04 與 2019-10-07 之間）只隔一個週末，沒有缺段。
- **歷史段仍需注意**：CDN 歷史 CSV 結束於 2019-10-04，之後 CDN 不再更新。未來的增量更新只能依賴頁面，要持續留意頁面結構是否改變（`fetch.py` 會在 `selectedDate` 找不到或比率缺漏時報錯，不會靜默填值）。
- **未完成項目**：
  - 完整全歷史收尾重跑（記憶體不足中止）。
  - 收尾重跑的完整結果比對。
  - 上述兩項不影響 CSV 內容的完整性（已由增量寫入與 2026-11-01 起的重跑驗證），但尚未以完整重跑證實。
