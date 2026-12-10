# r3 做市商 Gamma 敞口與暗池流量：數據取得報告

日期：2026-12-08。本報告只記錄取得結果與事實，不做分析、不比對文章數字。

## 指標可行性

| 指標 | 判定 | 來源機構與網址 | 取得方式 | 頻率 | 最新已公布期間與數值 | 抓不到或只能部分抓的原因 |
|---|---|---|---|---|---|---|
| 1. SPX GEX 敞口（零軸翻轉） | 部分可抓（僅替代口徑） | SpotGamma 免費 SPX Gamma Exposure 圖表 https://spotgamma.com/free-tools/spx-gamma-exposure ；替代：SqueezeMetrics `DIX.csv`（https://squeezemetrics.com/monitor/static/DIX.csv）、lieta `gex_analysis.db` | 替代：CSV 下載（`gex` 欄）；lieta 為本機 SQLite 唯讀 | 日 | SqueezeMetrics 最新 2026-12-07，`sm_spx_gex` = 1,433,798,631.19 USD；lieta `lieta_spx_net_gamma` 最新 2026-12-08，−0.6692 $B | SpotGamma 的數值不在可取得的公開 API 內（網路搜尋未找到公開端點；SpotGamma 圖表是網頁，不是 API，此點來自第三方文章轉述，未對官網 FAQ 確認）。替代口徑的計算假設不同，金額不可互換。 |
| 2. SPX Dealer Agg Gamma（零軸翻轉／底線） | 抓不到（替代口徑可抓） | LSEG 相關來源：網路搜尋未找到任何 LSEG 公開 SPX dealer gamma 端點 | 替代：lieta `daily_gamma_summary`、`daily_levels` | 日 | lieta 淨 Gamma 最新 2026-12-08（見上） | LSEG 口徑無免費來源可驗證。替代的 lieta 淨 Gamma 單位未確認（見「欄位與單位」）。 |
| 3. Estimated Net Delta Flow（零軸平衡點） | 抓不到 | 網路搜尋：HIRO（SpotGamma 付費）、MarketChameleon SPX 期權情緒（付費）、Barchart delta imbalance（未驗證口徑與可得性） | 無免費歷史序列可用 | 不明 | 無 | 搜尋結果找不到與此定義相同的免費日序列；付費產品方法論未能確認。本專案 goldmine `impulse/lake` 的 `agg.delta` 為 0DTE 盤中 3 分鐘快照，本次未實測是否能彙總為日序列，歷史起點亦未驗證。 |

## 資料來源

| 數列 | 來源網址／路徑 | 取得方式 | 備註 |
|---|---|---|---|
| `sm_spx_gex`、`sm_spx_dix` | https://squeezemetrics.com/monitor/static/DIX.csv | `fetch.py` 下載，原始檔存 `raw/squeezemetrics_DIX.csv` | 2011-05-02 起，日頻。 |
| `lieta_spx_*`（10 條） | `C:/code/2026-03-24-GEX-lieta/gex_analysis.db`（唯讀，`mode=ro`） | SQLite 查詢，ticker='spx' | 查詢快照存 `raw/gex_analysis_spx_*.csv`。 |
| `lieta_eod_spx_*`（4 條） | `C:/code/2026-09-09-new-lieta-goldmine/impulse/eod_metrics.db`（唯讀，`mode=ro`），表 `gex_screener`，ticker='SPX' | SQLite 查詢 | 注意：任務指定的路徑是 goldmine 根目錄，但檔案實際位於 `impulse/eod_metrics.db`（已確認 `get_lieta_eod_series.py` 的 `EOD_DB_PATH` 也指向 impulse）。快照存 `raw/eod_metrics_gex_screener_SPX.csv`。 |

本專案既有資料盤點：
- `get_gex_series.py` 讀 `gex_analysis.db` 並輸出 `data/gex_spx_*.pkl`（含 net/call/put gamma、0DTE、flip、wall 等）。本任務以相同來源、相同 ticker 與欄位重新輸出為 CSV，未修改該腳本。
- `data/` 下已有 `gex_spx_*.pkl` 與 `lieta_spx_*.pkl`（如 `lieta_spx_flip_dist_pct`、`lieta_spx_spot`）。本任務未讀取 pkl 內容，只確認檔案存在。
- `analysis/機械性賣壓/research/04-負Gamma避險.md` 記載：`gex_*` 的 D+1 列對應 D 日收盤後狀態；`gamma_snapshot.spot_price` 自 2026-07-17 停更。本任務未輸出 `spot_price`、`flip_distance`。
- goldmine `eod_metrics.db` 的 `gex_screener` 已有 SPX 欄位（見 `get_lieta_eod_series.py` 註解：screener 列日期 D 的現貨為 D 前一交易日收盤，落地時 `date` 已換成 as-of）。

試過但不用的來源：
- SpotGamma、LSEG、HIRO、MarketChameleon：無免費公開可程式化端點（見指標可行性）。
- goldmine `impulse/lake`（`agg`、`currents`）：盤中資料，本次未納入。

## 欄位與單位

| 數列 | 單位 | 來源原始名稱 | 口徑 |
|---|---|---|---|
| `sm_spx_gex` | usd | `gex` | SqueezeMetrics SPX GEX，美元，口徑依其白皮書（dealer 假設：長 call、短 put）。 |
| `sm_spx_dix` | ratio | `dix` | SqueezeMetrics 暗池指數（比率，原值）。 |
| `lieta_spx_net_gamma` / `call_gamma` / `put_gamma` | usd_billion | `daily_gamma_summary.net_gamma` / `call_gamma` / `put_gamma` ÷ 1e9 | 原值經 ÷1e9。lieta 原值的實際單位（每點 $ 或每 1% $）未確認，依 `04-負Gamma避險.md` 判斷為 $/pt 量級（推論，未驗證）。 |
| `lieta_spx_gamma_0dte` | usd_billion | `daily_gamma_by_expiry` 中 `dte = 0` 的 `net_gamma` 加總 ÷ 1e9 | 當日無 dte=0 列則不輸出該日。 |
| `lieta_spx_gamma_non0dte` | usd_billion | 同上，`dte != 0` | `dte` 為 NULL 的 2 列不計入（SQL 條件排除）。 |
| `lieta_spx_gamma_flip_ce` / `call_wall_ce` / `put_wall_ce` | index_pts | `daily_levels` 同名欄位（CE 口徑） | 原值。 |
| `lieta_eod_spx_net_gex` | usd | `gex_screener.net_gex` | 單位依 goldmine 文件標為美元，基準未確認。 |
| `lieta_eod_spx_gamma_flip` | index_pts | `gex_screener.gamma_flip` | 原值。 |
| `lieta_eod_spx_flip_dist_pct` | pct | `gex_screener.flip_distance_pct` | 原值（正負號依來源）。 |
| `lieta_eod_spx_regime` | category_label | `gex_screener.regime_raw` | 文字標籤原樣保留（`-GEX`、`NEUTRAL`、`+GEX` 等），**不是數值**，value 欄為文字。 |

CSV 格式：`date,series,value,unit`，主鍵 `(date, series)` 已檢查無重複，依 `series` 再依 `date` 升冪排序。

## 公布時間

| 數列 | 通常公布時間 | 資料所屬期間與公布日差距 |
|---|---|---|
| `sm_spx_gex`、`sm_spx_dix` | 未實測（頁面更新節奏未確認） | 本次下載時最新列為 2026-12-07；DB 最新列為 2026-12-08，SqueezeMetrics 比 lieta 少一日。 |
| `lieta_spx_*`（gex_analysis.db） | 未實測（依本專案 `get_gex_series.py` 每日更新） | DB 最新 date = 2026-12-08。依 `04-負Gamma避險.md`，`daily_levels`、`daily_gamma_summary` 的第 D+1 列代表 D 日收盤後狀態；**本 CSV 未位移，使用時需注意**。 |
| `lieta_eod_spx_*`（eod_metrics.db） | 未實測 | 最新列 2026-12-04（src_date 2026-12-07），比 lieta gex_analysis.db 少數日。 |

日期對齊規則（需寫進後續分析）：
- `lieta_spx_*`：DB 的 date 保留原值。依 `04-負Gamma避險.md`，第 D+1 列是 D 日收盤後狀態，對 D 日現貨時需往前移一個交易日。
- `lieta_eod_spx_*`：`date` 已是 as-of（goldmine 落地時換算），`src_date` 為原始快照日，未寫入 CSV，保留在 `raw/eod_metrics_gex_screener_SPX.csv`。現貨為 as-of 前一個 NYSE 交易日收盤（依 `get_lieta_eod_series.py` 註解）。
- `sm_*`：SqueezeMetrics 原始 date，未位移。

## 實測結果

### CSV 列數、起訖日

| 數列 | 列數 | 起日 | 訖日 |
|---|---|---|---|
| sm_spx_dix | 3,924 | 2011-05-02 | 2026-12-07 |
| sm_spx_gex | 3,924 | 2011-05-02 | 2026-12-07 |
| lieta_spx_net_gamma | 594 | 2024-08-01 | 2026-12-08 |
| lieta_spx_call_gamma | 594 | 2024-08-01 | 2026-12-08 |
| lieta_spx_put_gamma | 594 | 2024-08-01 | 2026-12-08 |
| lieta_spx_gamma_0dte | 585 | 2024-08-01 | 2026-12-08 |
| lieta_spx_gamma_non0dte | 594 | 2024-08-01 | 2026-12-08 |
| lieta_spx_gamma_flip_ce | 591 | 2024-08-01 | 2026-12-08 |
| lieta_spx_call_wall_ce | 591 | 2024-08-01 | 2026-12-08 |
| lieta_spx_put_wall_ce | 591 | 2024-08-01 | 2026-12-08 |
| lieta_eod_spx_net_gex | 100 | 2026-07-16 | 2026-12-04 |
| lieta_eod_spx_gamma_flip | 100 | 2026-07-16 | 2026-12-04 |
| lieta_eod_spx_flip_dist_pct | 100 | 2026-07-16 | 2026-12-04 |
| lieta_eod_spx_regime | 100 | 2026-07-16 | 2026-12-04 |

合計 12,982 列（`series_r3.csv` 共 12,982 筆資料列，不含表頭）。

### 每個數列最新 3 筆

- `sm_spx_gex`：2026-12-03 2,868,214,114.89；2026-12-04 2,604,207,907.72；2026-12-07 1,433,798,631.19
- `sm_spx_dix`：2026-12-03 0.45419；2026-12-04 0.43511；2026-12-07 0.41970
- `lieta_spx_net_gamma`：2026-12-04 −0.38764；2026-12-07 −0.64634；2026-12-08 −0.66920
- `lieta_spx_call_gamma`：2026-12-04 0.46657；2026-12-07 0.36446；2026-12-08 0.34374
- `lieta_spx_put_gamma`：2026-12-04 −0.85421；2026-12-07 −1.01080；2026-12-08 −1.01294
- `lieta_spx_gamma_0dte`：2026-12-04 −0.06047；2026-12-07 −0.04691；2026-12-08 +0.00127
- `lieta_spx_gamma_non0dte`：2026-12-04 −0.32717；2026-12-07 −0.59944；2026-12-08 −0.67047
- `lieta_spx_gamma_flip_ce`：2026-12-04 7400；2026-12-07 7350；2026-12-08 7230
- `lieta_spx_call_wall_ce`：2026-12-04 7440；2026-12-07 7360；2026-12-08 7310
- `lieta_spx_put_wall_ce`：2026-12-04 7300；2026-12-07 7250；2026-12-08 7200
- `lieta_eod_spx_net_gex`：2026-12-02 −793,738,784；2026-12-03 −498,954,364；2026-12-04 −908,394,989
- `lieta_eod_spx_gamma_flip`：2026-12-02 7405；2026-12-03 7400；2026-12-04 7350
- `lieta_eod_spx_flip_dist_pct`：2026-12-02 −0.0505；2026-12-03 0.0807；2026-12-04 −0.7254
- `lieta_eod_spx_regime`：2026-12-02 NEUTRAL；2026-12-03 NEUTRAL；2026-12-04 −GEX

### 抽樣回源核對（隨機抽 3 個）

- `sm_spx_gex`：2018-09-10（CSV 2,217,879,823.06；獨立重新下載 2,217,879,823.06，一致）；2025-06-06（6,770,754,218.76，一致）；2020-06-10（9,662,665,164.955，一致）。
- `sm_spx_dix`：2025-04-14（0.484153377，一致）；2026-05-20（0.434262087，一致）；2024-01-18（0.481645719，一致）。
- `lieta_spx_net_gamma`（與 gex_analysis.db 直接查詢比對，同一來源 DB，非獨立來源）：2026-06-23（−0.718841，一致）；2026-06-02（+0.642992，一致）；2026-08-25（+0.151881，一致）。

## 缺口與異常

- **SpotGamma、LSEG、Net Delta Flow**：無可程式化的免費歷史序列（見指標可行性）。
- **`lieta_spx_gamma_0dte`**：585 列，少於 `net_gamma` 的 594 列。無 dte=0 列的日期 9 天（例：2024-08-10、2024-09-02、2024-09-07、2024-09-22、2024-12-20、2025-01-11、2025-01-12、2025-02-15、2025-09-05 等，未列完）。依規則不補 0。
- **`lieta_spx_gamma_non0dte`**：`daily_gamma_by_expiry` 有 2 列 dte 為 NULL，不計入。
- **`lieta_spx_*_wall_ce`、`gamma_flip_ce`**：591 列，`daily_levels` 有 3 天未與 `daily_gamma_summary` 對應：2024-08-20、2024-10-02、2026-06-24（以 summary 為準的 594 列中，這 3 天沒有 levels）。
- **`lieta_eod_spx_*`**：`gex_screener` 中 2026-10-26（src_date 2026-10-27）標記 `is_stale=1`，該列數值仍輸出，使用時需注意。
- **`lieta_eod_spx_*` 時間範圍**：只有 2026-07-16 起，且最新只到 2026-12-04（與 lieta gex_analysis.db 最新 2026-12-08 不同步）。
- **`sm_spx_gex` 與 `sm_spx_dix`**：SqueezeMetrics 最新為 2026-12-07，比 lieta 少一日。
- **口徑與單位變更**：未檢查 lieta 或 goldmine 的歷史口徑變動日期。
- **`lieta_spx_net_gamma` 單位**：未確認（見欄位與單位）。

## 執行與可重跑性

- `fetch.py`（僅標準函式庫）：`python fetch.py` 增量合併；`--refresh` 重新下載 DIX.csv；`--start` 篩選日期。
- 重跑測試：`--refresh` 執行後 `series_r3.csv` 與前次相同（cmp 一致）；再次執行（讀快取）結果也一致。
- 主鍵 `(date, series)` 檢查：0 重複。排序檢查：依 series、date 升冪，通過。
- 沒有背景回補程序在跑（本次為同步執行，約數秒完成）。
