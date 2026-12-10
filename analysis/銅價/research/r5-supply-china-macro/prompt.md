# 任務 r5：全球銅供給、中國需求與電力配置代理

先讀 `C:/code/2025-12-05-MacroMicro-Data/analysis/銅價/research/_common.md` 並遵守。任務資料夾：`C:/code/2025-12-05-MacroMicro-Data/analysis/銅價/research/r5-supply-china-macro/`

輸出 CSV 檔名：`series_r5.csv`，另有 `series_catalog.csv`。歷史盡量從 2015-01-01 起（或來源最早）至最新。

## 要取得的數列

1. **IMF 全球銅價月均**：FRED `https://fred.stlouisfed.org/graph/fredgraph.csv?id=PCOPPUSDM`，月頻，單位 `USD/t`。series `imf_cu_price_m`。
2. **中國製造業 PMI、固定資產投資（FAI）累計年增、精煉銅產量**：
   - 先實測中國國家統計局官網（`data.stats.gov.cn` API）能否直接取得 2026-03 至 2026-10 最新月度資料；若官網無法直接抓取，則使用 DBnomics NBS（`NBS/M_A0B01/A0B0101`、`NBS/M_A0401/A040102`、`NBS/M_A02091E/A02091E02`），並在 `report.md` 誠實標明資料僅更新至何月。
   - series：`cn_pmi_mfg_m`（`index`）、`cn_fai_ytd_yoy_m`（`percent`）、`cn_cu_refined_ytd_m`（`10k_tons`）。
3. **AI 電力配置相關資產代理（核電鈾 ETF）**：
   - Yahoo Finance `URA`（Global X Uranium ETF，日頻 2015-01-01 起，單位 `USD`）。series `uranium_etf_d`。
4. **TC/RC 加工費與中國保稅區銅庫存**：
   - 確認是否有免費公開可持續抓取的來源；若無免費公開來源，**不要捏造**，在 `report.md` 的 `## 指標可行性` 與 `## 缺口與異常` 明確標為「抓不到」及原因（付費牆：SMM / Fastmarkets / ICSG）。

---

## 指標可行性確認（必做，優先於其他工作）

1. #17 銅精礦加工費 TC/RC（隱含上游銅礦短缺）
2. #18 全球上游銅礦供給 / 精煉銅產量
3. #19 中國基建、製造業與房地產投資（PMI / FAI）
4. #20 AI 電力配置資產（核電鈾 U3O8 / 電力相關代理）

完成後將 `worker_done` 回報給協調者，簡述產出檔、各 series 列數、起訖日與缺口。
Placement: this machine (local), the user named it.