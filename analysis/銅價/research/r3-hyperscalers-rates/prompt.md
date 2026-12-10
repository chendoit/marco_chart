# 任務 r3：美國科技巨頭 CapEx / FCF 與 10 年期美債殖利率

先讀 `C:/code/2025-12-05-MacroMicro-Data/analysis/銅價/research/_common.md` 並遵守。任務資料夾：`C:/code/2025-12-05-MacroMicro-Data/analysis/銅價/research/r3-hyperscalers-rates/`

輸出 CSV 檔名：`series_r3.csv`，另有 `series_catalog.csv`。歷史從 2015 年起至最新（2026 Q3 / 2026-12）。

## 要取得的數列

1. **美國科技巨頭（MSFT, GOOGL, AMZN, META）單季 CapEx 與營業現金流 OCF**：
   - 優先使用 SEC EDGAR `companyfacts` API（`https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json`，加合規 User-Agent 如 `MacroMicroResearch/1.0`）拉長歷史（2015–2026）；可用 `yfinance` `quarterly_cashflow` 交叉核對最新 4–5 季。
   - **重要口徑**：SEC 10-Q 的 Q2、Q3 現金流量表數字常為年初至今累計（YTD），務必用 YTD 差分還原為**單季**數字（如 Q2 = YTD_Q2 - Q1；Q3 = YTD_Q3 - YTD_Q2；Q4 = FY - YTD_Q3），並注意 AMZN 的 CapEx XBRL 標籤（如 `PaymentsToAcquirePropertyPlantAndEquipment` 若無最新值，改查 `PaymentsToAcquirePropertyPlantAndEquipmentAndIntangibleAssets` 或 `PaymentsToAcquireProductiveAssets` 等並與 `yfinance` 核對一致）。
   - 各公司個別保留：
     - `msft_capex_q`, `googl_capex_q`, `amzn_capex_q`, `meta_capex_q`（正值表示資本支出金額，單位 `USD`）
     - `msft_ocf_q`, `googl_ocf_q`, `amzn_ocf_q`, `meta_ocf_q`（單位 `USD`）
   - **本項允許計算衍生值**：
     - 各公司單季自由現金流 `msft_fcf_q`, `googl_fcf_q`, `amzn_fcf_q`, `meta_fcf_q` = `OCF - CapEx`（單位 `USD`）
     - 四大巨頭合計單季 `hyperscaler4_capex_q`、`hyperscaler4_ocf_q`、`hyperscaler4_fcf_q`（僅在四家同季皆有值時加總，單位 `USD`）。
   - `date` 填該財報季對應日曆季第一天（或結束日對齊後註明，統一用 `YYYY-MM-01` 如 `2026-07-01` 代表 Q3，並在 `report.md` 註明 MSFT 財年錯位處理方式）。
2. **美國 10 年期公債殖利率**：FRED `https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10`（2015-01-01 起至最新），日頻，單位 `percent`。series `us_10y_yield_d`。

---

## 指標可行性確認（必做，優先於其他工作）

1. #12 美國科技巨頭資本支出 CapEx（2026 年 10 月後增速與敘事放緩疑慮）
2. #13 美國科技巨頭自由現金流 FCF（2026 年 6 月起下跌／轉 0 疑慮）
3. #14 美國 10 年期公債殖利率（2026 年下半年利率升破 5%）

完成後將 `worker_done` 回報給協調者，簡述產出檔、各 series 列數、起訖日與缺口。
Placement: this machine (local), the user named it.