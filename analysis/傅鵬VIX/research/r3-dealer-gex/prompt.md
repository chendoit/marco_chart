# 任務 r3：做市商 Gamma 敞口與暗池流量（SPX GEX / Dealer Agg Gamma / Net Delta Flow）

先讀 `C:/code/2025-12-05-MacroMicro-Data/analysis/傅鵬VIX/research/_common.md` 並遵守。
任務資料夾：`C:/code/2025-12-05-MacroMicro-Data/analysis/傅鵬VIX/research/r3-dealer-gex/`

輸出 CSV 檔名：`series_r3.csv`，另有 `series_catalog.csv`。

## 先確認本專案已有數據

動手前先查看：
- `C:/code/2025-12-05-MacroMicro-Data/get_gex_series.py`
- `C:/code/2025-12-05-MacroMicro-Data/analysis/機械性賣壓/research/04-負Gamma避險.md`（已有 lieta `gex_analysis.db` 與 SqueezeMetrics `DIX.csv` 實證研究與日期對齊說明）
- `C:/code/2025-12-05-MacroMicro-Data/data/` 下現有 `gex_spx_*.pkl`
- 本機 SQLite：`C:/code/2026-03-24-GEX-lieta/gex_analysis.db`（唯讀連線，絕對不可修改 DB）
- 本機 Lieta Goldmine 專案：`C:/code/2026-09-09-new-lieta-goldmine/SOP.md`、`AGENT-DATA-GUIDE.md`、`impulse/` 與 `pulse/`（唯讀檢查現有檔案、資料庫與 schema，確認是否已有 `aggressor_gamma` / `currents` / EOD metrics 等可對應 `SPX Dealer Agg Gamma` 或 `Estimated Net Delta Flow` 的歷史資料；**嚴禁啟動 Chrome、呼叫 `login_lieta.py` 或修改 `.pw_profile/`**）

## 要取得的數列

### A. 公開替代來源：SqueezeMetrics `DIX.csv`
來源網址：`https://squeezemetrics.com/monitor/static/DIX.csv`（日頻，2011 起；原始 CSV 存 `raw/squeezemetrics_DIX.csv`）。
1. **SqueezeMetrics SPX GEX**：`gex` 欄，日頻。series `sm_spx_gex`，單位 `usd`。
2. **SqueezeMetrics SPX DIX（暗池指數）**：`dix` 欄，日頻。series `sm_spx_dix`，單位 `ratio`。

### B. 本機既有資料庫：lieta `gex_analysis.db`（SPX 做市商 Gamma 替代）
唯讀查詢 `C:/code/2026-03-24-GEX-lieta/gex_analysis.db`（`ticker = 'spx'`，同 `get_gex_series.py` 邏輯）：
3. **SPX Net Gamma**：`daily_gamma_summary.net_gamma / 1e9`，日頻。series `lieta_spx_net_gamma`，單位 `usd_billion`。
4. **SPX Call Gamma**：`daily_gamma_summary.call_gamma / 1e9`，日頻。series `lieta_spx_call_gamma`，單位 `usd_billion`。
5. **SPX Put Gamma**：`daily_gamma_summary.put_gamma / 1e9`，日頻。series `lieta_spx_put_gamma`，單位 `usd_billion`。
6. **SPX 0DTE Net Gamma**：`daily_gamma_by_expiry` 中 `dte = 0` 加總 `/ 1e9`，日頻。series `lieta_spx_gamma_0dte`，單位 `usd_billion`。
7. **SPX Non-0DTE Net Gamma**：`daily_gamma_by_expiry` 中 `dte != 0` 加總 `/ 1e9`，日頻。series `lieta_spx_gamma_non0dte`，單位 `usd_billion`。
8. **SPX Gamma Flip (CE)**：`daily_levels.gamma_flip_ce`，日頻。series `lieta_spx_gamma_flip_ce`，單位 `index_pts`。
9. **SPX Call Wall (CE)**：`daily_levels.call_wall_ce`，日頻。series `lieta_spx_call_wall_ce`，單位 `index_pts`。
10. **SPX Put Wall (CE)**：`daily_levels.put_wall_ce`，日頻。series `lieta_spx_put_wall_ce`，單位 `index_pts`。

## 注意

- **日期對齊說明**：根據本專案既有機制驗證，lieta `gex_analysis.db` 中 `daily_levels` 與 `daily_gamma_summary` 的第 D+1 列代表 D 日收盤後的狀態。本任務在 CSV 中**保留 DB 原始日期不自行移位**，但在 `series_catalog.csv` 的 `publish_note` 與 `report.md` 必須明確標註此日期對齊規則，供後續分析正確對齊現貨。
- **勿讀停更欄位**：`gamma_snapshot.spot_price` 已確認自 2026-07-17 停更，不要輸出 `spot_price` 或 `flip_distance`。
- 同時檢索並確認原截圖三個專有口徑（SpotGamma SPX GEX、LSEG Dealer Agg Gamma、Estimated Net Delta Flow）是否有任何免費公開數據端點；若無，於 `report.md` 誠實判定為「部分可抓（僅替代口徑）」或「抓不到」並說明口徑差異。

---

## 指標可行性確認（必做，優先於其他工作）

下列指標是使用者要持續觀察的清單。對每一項判定「可抓／部分可抓／抓不到」，寫進 `report.md` 的 `## 指標可行性` 表格。

括號裡的文章數字只用來說明要查的對象。你只需確認來源能否取得，數值以官方來源為準，不要因為吻合或不吻合而修改。

1. SPX GEX 敞口（零軸翻轉，極值 `-$97B ~ -$104B`，實盤 `-$100.5B` / 壓測 `-$118.0B`；說明 SpotGamma 專有口徑 vs SqueezeMetrics / lieta 替代）
2. SPX Dealer Agg Gamma（零軸翻轉 / 歷史底線 `-8.6 $B`，實盤 `-7.3 $B` / 壓測 `-9.1 $B`；說明 LSEG 專有口徑 vs lieta 替代）
3. Estimated Net Delta Flow（零軸平衡點 `-150 ~ +150`，實盤 `-110` / 壓測 `-138`）
