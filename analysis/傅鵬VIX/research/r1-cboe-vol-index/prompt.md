# 任務 r1：CBOE 波動率、期限結構、偏度與離散／相關性指數

先讀 `C:/code/2025-12-05-MacroMicro-Data/analysis/傅鵬VIX/research/_common.md` 並遵守。
任務資料夾：`C:/code/2025-12-05-MacroMicro-Data/analysis/傅鵬VIX/research/r1-cboe-vol-index/`

輸出 CSV 檔名：`series_r1.csv`，另有 `series_catalog.csv`。歷史盡量拉到來源最早（日頻至少從 2015-01-01 起，來源有更早則全抓）。

## 先確認本專案已有數據

動手前先查看：
- `C:/code/2025-12-05-MacroMicro-Data/get_cboe_index.py`（已驗證可用 CBOE CDN JSON 端點：`https://cdn.cboe.com/api/global/delayed_quotes/charts/historical/_{symbol}.json`）
- `C:/code/2025-12-05-MacroMicro-Data/data/` 下是否已有 `series_cboe_*.pkl`（確認涵蓋範圍與最新日期，寫進 `report.md`）
- `fetch.py` 仍需獨立透過官方公開 API 抓取並寫入 `raw/` 與 `series_r1.csv`，確保可獨立重跑與增量更新。

## 要取得的數列

1. **30 天基準 VIX**：CBOE `_VIX.json`，日頻收盤價。series `cboe_vix`，單位 `index_pts`。
2. **9 天超短端 VIX9D**：CBOE `_VIX9D.json`，日頻收盤價。series `cboe_vix9d`，單位 `index_pts`。
3. **3 個月 VIX3M（舊稱 VXV）**：CBOE `_VIX3M.json`，日頻收盤價。series `cboe_vix3m`，單位 `index_pts`。
4. **VVIX（波動率的波動率）**：CBOE `_VVIX.json`，日頻收盤價。series `cboe_vvix`，單位 `index_pts`。
5. **CBOE SKEW 偏度指數**：CBOE `_SKEW.json`，日頻收盤價。series `cboe_skew`，單位 `index_pts`。
6. **DSPX 官方離散度指數**：先實測 CBOE `_DSPX.json`，若不可用則改抓 Yahoo Finance Chart API `^DSPX`，日頻收盤價。series `cboe_dspx`，單位 `index_pts`。
7. **COR1M（CBOE 1 個月隱含相關性指數）**：CBOE `_COR1M.json`，作為 VIXEQ/VIX 的免費公開替代指標，日頻收盤價。series `cboe_cor1m`，單位 `index_pts`。
8. **VIXEQ（CBOE 個股波動率指數）**：實測 CBOE CDN `_VIXEQ.json` 及 Yahoo Finance `^VIXEQ` 是否公開可得；若可得則存為 `cboe_vixeq`（單位 `index_pts`），若確實抓不到則在 `report.md` 標明抓不到及已測試過的端點。
9. **【本項明文允許衍生計算】期限結構倒掛比率 `VIX / VIX3M`**：同交易日 `cboe_vix / cboe_vix3m`，取小數點後 4 位。series `cboe_vix_vix3m_ratio`，單位 `ratio`。
10. **【本項明文允許衍生計算】短端爆發斜率 `VIX9D / VIX`**：同交易日 `cboe_vix9d / cboe_vix`，取小數點後 4 位。series `cboe_vix9d_vix_ratio`，單位 `ratio`。
11. **【本項明文允許衍生計算，僅在 `cboe_vixeq` 可抓時計算】`VIXEQ / VIX`**：同交易日 `cboe_vixeq / cboe_vix`，取小數點後 4 位。series `cboe_vixeq_vix_ratio`，單位 `ratio`。

## 注意

- 每個數列皆使用收盤價（`close`），缺值或 `null` 不填值。
- 衍生比率僅在分子與分母同一交易日皆有值且分母 > 0 時計算，並在 `series_catalog.csv` 的 `method` 標明 `衍生`。
- 原始 JSON 回應快取在 `raw/`（例如 `raw/cboe_VIX.json`）。

---

## 指標可行性確認（必做，優先於其他工作）

下列指標是使用者要持續觀察的清單。對每一項判定「可抓／部分可抓／抓不到」，寫進 `report.md` 的 `## 指標可行性` 表格。

括號裡的文章數字只用來說明要查的對象。你只需確認來源能否取得，數值以官方來源為準，不要因為吻合或不吻合而修改。

1. VIXEQ / VIX 比值（紅線 `< 2.00`，壓測 `1.35x`；並說明 COR1M 替代可得性）
2. DSPX 官方離散度指數（壓測 `31.5`）
3. 30 天基準 VIX（紅線 `> 28.0`，實盤 `28.4` / 壓測 `35.8`）
4. VVIX（紅線 `110~120`，壓測 `142.0`）
5. VIX / VXV（VIX3M）倒掛比率（紅線 `> 1.00`，實盤 `1.05` / 壓測 `1.14x`）
6. VIX9D / VIX 短端爆發斜率（紅線 `> 1.00`，實盤 `1.03` / 壓測 `1.11x`）
7. CBOE SKEW 偏度指數（警戒區 `160~170`，壓測 `132.0`）
