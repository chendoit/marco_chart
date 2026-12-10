# 任務 r4：CFTC COMEX 銅期貨持倉結構（COT）

先讀 `C:/code/2025-12-05-MacroMicro-Data/analysis/銅價/research/_common.md` 並遵守。任務資料夾：`C:/code/2025-12-05-MacroMicro-Data/analysis/銅價/research/r4-cftc-cot/`

輸出 CSV 檔名：`series_r4.csv`，另有 `series_catalog.csv`。歷史盡量從 2015-01-01 起（或來源最早）至最新（2026-12-01+）。

## 要取得的數列

目標合約：COMEX 銅 #1（`cftc_contract_market_code=085692`），週頻（`date` 用資料基準日 `report_date_as_yyyy_mm_dd`，即每週二），單位 `contracts`。

1. **CFTC Disaggregated Futures Only（Socrata `https://publicreporting.cftc.gov/resource/kh3c-gbw2.json`）**：
   - `cftc_cu_oi_w`：`open_interest_all`
   - `cftc_cu_mm_long_w`：`m_money_positions_long_all`（Managed Money 投機多頭）
   - `cftc_cu_mm_short_w`：`m_money_positions_short_all`（Managed Money 投機空頭）
   - `cftc_cu_mm_spread_w`：`m_money_positions_spread_all`
   - `cftc_cu_pm_long_w`：`prod_merc_positions_long_all`（Producer/Merchant 商業多頭）
   - `cftc_cu_pm_short_w`：`prod_merc_positions_short_all`（Producer/Merchant 商業空頭）
   - `cftc_cu_swap_long_w`、`cftc_cu_swap_short_w`：Swap Dealer 多空
   - **本項允許計算衍生值**：`cftc_cu_mm_net_w` = `m_money_positions_long_all - m_money_positions_short_all`；`cftc_cu_pm_net_w` = `prod_merc_positions_long_all - prod_merc_positions_short_all`。
2. **CFTC Legacy Futures Only（Socrata `https://publicreporting.cftc.gov/resource/6dca-aqww.json`）**：
   - `cftc_cu_leg_noncomm_long_w`：`noncomm_positions_long_all`
   - `cftc_cu_leg_noncomm_short_w`：`noncomm_positions_short_all`
   - `cftc_cu_leg_comm_long_w`：`comm_positions_long_all`
   - `cftc_cu_leg_comm_short_w`：`comm_positions_short_all`
   - **本項允許計算衍生值**：`cftc_cu_leg_noncomm_net_w` = `noncomm_positions_long_all - noncomm_positions_short_all`。

## 注意

- Socrata API 預設 `$limit` 僅 1000 筆，分頁拉取時請設 `$limit=5000` 或用 `$offset` 確保 2015 至今全部取回。
- 檢查 2026-10-02 至 2026-10-07 附近及最新一期的持倉變化，並在 `report.md` `## 實測結果` 列出核對結果。

---

## 指標可行性確認（必做，優先於其他工作）

1. #15 CFTC / COMEX 銅投機性持倉（2024 起幾乎無投機空頭；2026 年 10 月初大幅減倉、小幅增空）
2. #16 CFTC / COMEX 銅商業性多頭持倉（商業多頭大幅上升、近期部分減倉）

完成後將 `worker_done` 回報給協調者，簡述產出檔、各 series 列數、起訖日與缺口。
Placement: this machine (local), the user named it.