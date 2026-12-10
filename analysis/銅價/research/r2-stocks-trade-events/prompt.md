# 任務 r2：銅庫存、美國精煉銅進口與政策事件

先讀 `C:/code/2025-12-05-MacroMicro-Data/analysis/銅價/research/_common.md` 並遵守。任務資料夾：`C:/code/2025-12-05-MacroMicro-Data/analysis/銅價/research/r2-stocks-trade-events/`

輸出 CSV 檔名：`series_r2.csv`、`series_catalog.csv`，以及事件型資料 `events_r2.csv`。

## 要取得的數列與事件

1. **COMEX 銅庫存**：CME Group `https://www.cmegroup.com/delivery_reports/Copper_Stocks.xls`（需 `curl_cffi` `impersonate="chrome"` 與 `xlrd` 解析），日頻，單位 `short_tons`。
   - 取出 `COPPER - HIGH GRADE` 下的 `Registered`（`comex_cu_stock_reg_d`）、`Eligible`（`comex_cu_stock_elig_d`）與 `TOTAL TODAY`（`comex_cu_stock_tot_d`），`date` 用 `Activity Date`（或 `Report Date`，並在 `report.md` 註明）。
   - 注意此檔僅有單日快照，每次執行 `fetch.py` 必須**合併保留既有歷史列**，絕不覆寫刪除過去累積的日期！
2. **LME 銅庫存**：Westmetall `https://www.westmetall.com/en/markdaten.php?action=table&field=LME_Cu_cash&year=<YYYY>`（2015–2026），日頻，單位 `metric_tons`。series `lme_cu_stock_d`。
3. **SHFE 銅期貨主力價格與倉單/庫存代理**：
   - Sina `https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_kline=/InnerFuturesNewService.getDailyKLine?symbol=CU0`（2015–2026 日收盤價，單位 `CNY/t`）。series `shfe_cu_close_d`。
   - Eastmoney 倉單 `https://datacenter-web.eastmoney.com/api/data/v1/get?reportName=RPT_FUTU_STOCKDATA&columns=ALL&filter=(SECURITY_CODE%3D%22CU%22)&pageSize=500&sortColumns=TRADE_DATE&sortTypes=-1`（`ON_WARRANT_NUM`，單位 `metric_tons`）。series `shfe_cu_warrant_d`（在 `report.md` 說明其數值規模與語意限制）。
   - 若能確認 SHFE 官方週庫存 JSON 路徑可一併補抓，否則在 `report.md` 標明官方路徑缺口。
4. **美國精煉銅進口（US Census International Trade API）**：
   - 從 `C:/code/2025-12-05-MacroMicro-Data/.env` 讀取 `US_CENSUS_API_KEY`（勿印出 key）。
   - 查詢 `https://api.census.gov/data/timeseries/intltrade/imports/hs`（HS 7403 精煉銅，`COMM_LVL=HS4` `I_COMMODITY=7403` 及/或 HS6 `740311` 陰極銅，`CTY_CODE=-` 或 `0000` 全球總計，月頻 2015-01 起至最新）。
   - 取得進口金額 `GEN_VAL_MO`（`USD`，series `us_cu_imports_val_m`）與進口數量（如 `GEN_QY1_MO` / `QY1_MO_FLAG` 若有提供，單位依 Census 回傳如 `kg`，series `us_cu_imports_qty_m`）。
5. **事件資料 `events_r2.csv`**：
   - 整理 2025–2026 年與本次分析相關的關鍵政策與選舉事件（如：川普精煉銅 Section 232 調查／15%+ 關稅提案與實施或豁免公告、2026 年 11 月美國期中選舉結果與貿易政策動向），附官方/可靠來源 URL。

---

## 指標可行性確認（必做，優先於其他工作）

1. #8 COMEX 銅庫存（2024 起激增、2025–2026 大量集中至 COMEX）
2. #9 LME 銅庫存（被遷移至美國而處於低庫存）
3. #10 SHFE 銅庫存（及中國保稅區庫存）
4. #11 美國精煉銅進口量（2024 年起激增、2025–2026 大量進口）
5. #21 美國精煉銅進口關稅政策（事件）
6. #22 美國期中選舉與貿易政策動向（事件）

完成後將 `worker_done` 回報給協調者，簡述產出檔、各 series 列數、起訖日與缺口。
Placement: this machine (local), the user named it.