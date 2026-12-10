# r2：銅庫存、美國精煉銅進口與政策事件 — 報告

執行日：2026-12-08（系統日期）。所有數字均為執行當下來源公布的內容，未做分析。

## 指標可行性

| 指標 | 判定 | 來源機構與網址 | 取得方式 | 頻率 | 最新已公布期間與數值 | 抓不到或只能部分抓的原因 |
|---|---|---|---|---|---|---|
| #8 COMEX 銅庫存 | 部分可抓 | CME Group `https://www.cmegroup.com/delivery_reports/Copper_Stocks.xls`（現行檔）；歷史快照來自 Wayback Machine（`web.archive.org`，CDX 每日一筆） | 現行檔：curl_cffi（chrome）+ xlrd。歷史：Wayback 快照逐份下載、同法解析 | 日（交易日） | Activity Date 2026-12-04：Registered 453,769、Eligible 378,902、TOTAL COPPER 832,671（short tons） | CME 官網**無歷史歸檔**。Wayback 共 173 份快照、解析出 119 個交易日（2014-07-02 ～ 2026-12-03），但**不連續**：2026-06-11 起為連續段（108 日）；2014、2015、2016、2017、2024、2025 僅零星 1–4 日；**2018–2023 完全無快照**，2026-01-01 至 06-10 亦無快照。缺口無法回補。 |
| #9 LME 銅庫存 | 可抓 | Westmetall `https://www.westmetall.com/en/markdaten.php?action=table&field=LME_Cu_cash&year=<YYYY>`（LME 數據轉載） | HTML 表格逐年解析（2015–2026） | 日（LME 交易日） | 2026-12-07：340,650（metric_tons） | 無。2015-01-02 起逐日可得。 |
| #10 SHFE 銅庫存（及保稅區庫存） | 部分可抓 | (a) 99期货 / fx168api 週頻長歷史（第三方轉載）；(b) 上期所官方逐倉庫明細 `stock_cu_{YYYYMMDD}.dat`（僅約三個月）；(c) 既有：新浪 CU0 收盤價、東方財富倉單 | JSON API | 週（a）；日（b、c） | (a) 2026-12-04：2,020 噸；(b) 2026-12-07：2,125 噸；(c) 2026-12-07：2,120 噸 | (1) 官方**週**庫存 JSON 路徑仍未找到（探測：`weeklydata/{date}weeklystock.dat` 等路徑 2026-08 至 12 每日掃描皆 404）。(2) 官方逐日明細只保留約三個月（2026-09-09 起）。(3) 99期货 2005–2025 口徑未與官方核對（見缺口）。(4) **保稅區庫存**無結構化免費來源，SMM 新聞僅零星週點，未納入。 |
| #11 美國精煉銅進口量 | 金額與數量皆可抓 | US Census International Trade API `https://api.census.gov/data/timeseries/intltrade/imports/hs`（金鑰取自 `.env`） | 金額：HS4 7403、HS6 740311（`GEN_VAL_MO`）。數量：HS10 逐子目 `GEN_QY1_MO`（KG）加總 | 月 | 2026-09：HS4 7403 金額 2,787,233,956 USD；數量 194,284.273 公噸（7403 八子目合計）；陰極 192,134.074 公噸 | **HS4 與 HS6 的數量欄永遠遮罩**（`GEN_QY1_MO`=0、旗標 `M`，官方未說明原因），因此改抓 HS10 子目。API 最新月為 2026-09，2026-10 查無資料。 |
| #21 美國精煉銅進口關稅政策（事件） | 可整理（部分） | Federal Register Proclamation 10962；白宮 fact sheet 2025-07、2026-04、2026-06；Mining.com 轉載 Bloomberg 2026-06-03 | 人工整理事件表，見 `events_r2.csv` | 事件 | 11 列事件（2025-07-30 至 2028-01-01 預定日） | 精煉銅是否課稅的**最終決定**：截至次級來源 2026-09-11 仍為「待決、未課徵」；本次未找到 2026-09 之後的官方決定公告。 |
| #22 美國期中選舉與貿易政策動向（事件） | 可整理（部分） | NPR（KUT 轉載）2026-11-03 | 人工整理事件表 | 事件 | 2026-11-03 民主黨奪得眾議院與參議院（初步：眾議院 228–139；參議院 54–44，部分選區未定） | 選舉**初步結果**，部分席次未定；本次未找到與關稅直接相關之投票或法案結果。 |

本次任務範圍：#8、#10、#11 的數列整合進 `fetch.py`（本次）；#21、#22 事件表與 `events_r2.csv` 本次未變動。

## 資料來源

| series | 來源 URL | 取得方式 | 試過但不用 / 說明 |
|---|---|---|---|
| `comex_cu_stock_reg_d` / `_elig_d` / `_tot_d` | 現行：`https://www.cmegroup.com/delivery_reports/Copper_Stocks.xls`；歷史：`https://web.archive.org/web/{timestamp}id_/https://www.cmegroup.com/delivery_reports/Copper_Stocks.xls`（時間戳來自 CDX `https://web.archive.org/cdx/search/cdx?url=cmegroup.com/delivery_reports/Copper_Stocks.xls&collapse=timestamp:8`） | 快照逐份存於 `raw/wayback_cme_{timestamp}.xls`；有快取就不重下。同一交易日有多份快照時取時間最晚者（本次同日快照數值不一致 0 次）。現行檔覆寫同日值。 | CME 無歷史端點：`?date=` 參數被忽略（回傳與現行檔位元組相同）；`Copper_Stocks_20250102.xls` 等猜測路徑皆 403/404。Westmetall 的 COMEX 頁是 LME 內容，不採用。metalcharts / thevaultreport 僅即時值或付費，不採用。 |
| `lme_cu_stock_d` | `https://www.westmetall.com/en/markdaten.php?action=table&field=LME_Cu_cash&year=<YYYY>` | 逐年（2015–2026）抓 HTML，取 `LME Copper stock` 欄 | 未採用 cash / 3M 價格（屬 r1 範圍）。 |
| `shfe_cu_close_d` | `https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_kline=/InnerFuturesNewService.getDailyKLine?symbol=CU0` | JSON（去除 jsonp 外殼），取 `c` 收盤價 | 新浪 CU0 為連續主力合約，非 SHFE 官方檔，屬轉載來源。 |
| `shfe_cu_warrant_d`（既有，不變） | `https://datacenter-web.eastmoney.com/api/data/v1/get?reportName=RPT_FUTU_STOCKDATA&filter=(SECURITY_CODE="CU")…` | JSON 分頁，取 `ON_WARRANT_NUM` | 語意見「缺口與異常」。 |
| `shfe_cu_warrant_99qh_w`（新） | `https://centerapi.fx168api.com/app/qh/api/stock/trend`（productId=1，type=1，pageSize=5000）；權杖 `_pcc` 取自 `https://centerapi.fx168api.com/app/common/v.js` 回應標頭；產品清單取自 `https://www.99qh.com/data/stockIn` 的 `__NEXT_DATA__` | JSON API，回傳 `[日期, 價格, 庫存]`。權杖只在記憶體使用，不寫入 `raw/`。快取 `99qh_cu_stock_trend_{日期}.json`。 | 與 akshare `futures_inventory_99` 同端點。第三方轉載，**使用條款未確認**。`type=2` 回傳空，不採用。 |
| `shfe_cu_warrant_official_d`（新） | `https://www.shfe.com.cn/data/tradedata/future/dailydata/stock_cu_{YYYYMMDD}.dat?params=1`；日清單 `…/dailydata/stock_data_list.dat?params=1` | JSON（`StockOutData` 陣列），加總各列 `WRTWEIGHT`。檔內 `SETTDATE` 與檔名日期逐檔核對一致（不符即失敗）。逐日快取 `raw/shfe_stock_cu_{YYYYMMDD}.json`。 | 官方**週**庫存路徑（`weeklydata/...`、`stockdata/weeklystock_...`）全部 404，不採用。`dailystock_{date}/ZH/all.html` 僅到約三個月，且為網頁表格，未採用。 |
| `us_cu_imports_val_m`（既有，不變） | `https://api.census.gov/data/timeseries/intltrade/imports/hs`（COMM_LVL=HS4，I_COMMODITY=7403，CTY_CODE=-） | 統計資料庫 API，欄位 `GEN_VAL_MO` | HS4 7403 含所有精煉銅與合金（未鍛軋），與 HS6 之範圍不同，故分開保留。 |
| `us_cu_cathode_imports_val_m`（既有，不變） | 同上（COMM_LVL=HS6，I_COMMODITY=740311，CTY_CODE=-） | 同上 | 740311 為精煉銅陰極及陰極截段。 |
| `us_cu_imports_qty_m`（新） | 同上（COMM_LVL=HS10，逐子目 `I_COMMODITY`） | 子目代碼：以 2015-01、2018-01、2022-01、2026-01 四個基準月的 HS10 清單取**聯集**（8 個：7403110000、7403120000、7403130000、7403190000、7403210000、7403220000、7403290110、7403290180）。逐子目取 `GEN_QY1_MO`（KG）與 `UNIT_QY1`，月加總後 ÷1000 轉公噸。 | HS4 與 HS6 的 `GEN_QY1_MO` 永遠遮罩，不採用。單一基準月（如 2025-01）會漏掉 7403120000。 |
| `us_cu_cathode_imports_qty_m`（新） | 同上（COMM_LVL=HS10，I_COMMODITY=7403110000） | `GEN_QY1_MO`（KG）÷1000 | 同上。 |
| 事件 | 見 `events_r2.csv` 各列 `source_url` | 人工整理 | 次級來源（tariffcalculator2026.com、energynews.pro、Mining.com 轉載）已標註，決定性陳述以 Federal Register / 白宮為準。 |

## 欄位與單位

| series | 單位 | 來源原始名稱 | 口徑 |
|---|---|---|---|
| `comex_cu_stock_reg_d` | short_tons | Total Registered (warranted)（TOTAL TODAY 欄） | 全部交割點合計，註冊（warranted）倉單。 |
| `comex_cu_stock_elig_d` | short_tons | Total Eligible (non-warranted)（TOTAL TODAY 欄） | 全部交割點合計，合格非註冊。 |
| `comex_cu_stock_tot_d` | short_tons | TOTAL COPPER（TOTAL TODAY 欄） | Registered + Eligible（程式內每筆核對一致）。 |
| `lme_cu_stock_d` | metric_tons | LME Copper stock | LME 官方庫存（Westmetall 轉載）。 |
| `shfe_cu_close_d` | CNY/t | 新浪 CU0 `c` 欄 | SHFE 銅主力連續合約日收盤價（非官方來源）。 |
| `shfe_cu_warrant_d` | metric_tons（來源 UNIT="吨"） | ON_WARRANT_NUM | 東方財富整理之倉單欄位，口徑未見官方定義。 |
| `shfe_cu_warrant_99qh_w` | metric_tons | 庫存（list 第三欄） | 99期货整理之 SHFE 銅庫存週序列。2026 年與東方財富 ON_WARRANT_NUM 逐週相等（探測報告 `probe_stocks.md` 記錄，重疊 14 週）；2005–2025 口徑未核對。 |
| `shfe_cu_warrant_official_d` | metric_tons | 逐倉庫 `WRTWEIGHT` 加總 | 上期所官方逐倉庫倉單重量合計。與東方財富 ON_WARRANT_NUM 差值 −86～+45（探測記錄，58 個重疊日，僅 2 日完全相等），口徑不完全一致。 |
| `us_cu_imports_val_m` | USD | GEN_VAL_MO（General Imports，Total Value） | HS 7403，全球合計。 |
| `us_cu_cathode_imports_val_m` | USD | GEN_VAL_MO | HS 740311，全球合計。 |
| `us_cu_imports_qty_m` | metric_tons | GEN_QY1_MO（HS10 子目，UNIT_QY1=KG）加總 ÷1000 | HS 7403 八個 HS10 子目合計（General Imports）。2026-07 合計 225,094.392 公噸，與 Kitco（2026-09-04）引述之 Census 數字 225,094 公噸相符（探測記錄）。 |
| `us_cu_cathode_imports_qty_m` | metric_tons | GEN_QY1_MO（HS10 7403110000，KG）÷1000 | 精煉銅陰極（General Imports）。 |

## 公布時間

| series | 資料所屬期間（date） | 公布頻率 / 延遲 | 備註 |
|---|---|---|---|
| COMEX 三列 | 交易日（Activity Date） | 每交易日；前次實測 Activity Date 12-03、Report Date 12-04（晚 1 日） | date 採 Activity Date。Wayback 快照同此規則。 |
| LME 庫存 | LME 交易日 | Westmetall 更新時點來源未標明；本次執行時最新列為 12-07 | 不推估延遲。 |
| SHFE 收盤價 | 交易日 | 當日收盤後可得 | 本次最新列為 12-07。 |
| SHFE 倉單（東方財富） | 交易日 | 更新時點未標明 | 本次最新列為 12-07。 |
| SHFE 倉單（99期货） | 週（多為週五） | 更新時點未標明 | 最新列為 12-04（週五）；2026-12-07 尚未出現於此來源。 |
| SHFE 倉單（官方逐倉庫） | 交易日 | 官方逐日檔，當日收盤後公布 | 本次最新列為 12-07。 |
| Census 進口（金額與數量） | 月（date = 該月 1 日） | 公布時程以 Census 排程為準；本次 API 最新為 2026-09 | 2026-10 查無資料，未推估原因。 |

## 實測結果

CSV 產出：
- `series_r2.csv`：**8,148 列**（主鍵 `(date, series)` 無重複，依 series、date 升冪排序；經程式與獨立腳本雙重核對）。
- `series_catalog.csv`：12 個 series。
- `events_r2.csv`：11 列，本次未變動。

各 series 列數與起訖（來自 `fetch.py` 最終一次執行）：

| series | 列數 | first | last |
|---|---|---|---|
| comex_cu_stock_reg_d | 120 | 2014-07-02 | 2026-12-04 |
| comex_cu_stock_elig_d | 120 | 2014-07-02 | 2026-12-04 |
| comex_cu_stock_tot_d | 120 | 2014-07-02 | 2026-12-04 |
| lme_cu_stock_d | 3,017 | 2015-01-02 | 2026-12-07 |
| shfe_cu_close_d | 2,899 | 2015-01-05 | 2026-12-07 |
| shfe_cu_warrant_99qh_w | 1,185 | 2005-01-14 | 2026-12-04 |
| shfe_cu_warrant_d | 65 | 2026-08-31 | 2026-12-07 |
| shfe_cu_warrant_official_d | 58 | 2026-09-09 | 2026-12-07 |
| us_cu_imports_val_m | 141 | 2015-01-01 | 2026-09-01 |
| us_cu_cathode_imports_val_m | 141 | 2015-01-01 | 2026-09-01 |
| us_cu_imports_qty_m | 141 | 2015-01-01 | 2026-09-01 |
| us_cu_cathode_imports_qty_m | 141 | 2015-01-01 | 2026-09-01 |

COMEX 列數分布（依年）：2014:1、2015:1、2016:2、2017:4、2024:1、2025:2、2026:109（其中 108 日來自 Wayback、1 日 12-04 來自現行檔）。2026 年內的 108 個 Wayback 日期全部落在 2026-06-11 之後。

99期货列數分布（依年）：2005:48、2006:49、2007:49、2008–2013:50–51、2014:54、2015:58、2016–2021:50–52、2022:47、2023:49、**2024:121**、2025:52、2026:46。1,056 列為週五，其餘為週一至週四的非週五日期。2024 年列數偏高（121 列），未核對原因。

各數列最新 3 筆：
- comex_cu_stock_reg_d：2026-11-27 457,318；2026-12-03 454,243；2026-12-04 453,769。
- comex_cu_stock_elig_d：2026-11-27 350,546；2026-12-03 366,754；2026-12-04 378,902。
- comex_cu_stock_tot_d：2026-11-27 807,864；2026-12-03 820,997；2026-12-04 832,671。
- lme_cu_stock_d：2026-12-03 347,525；2026-12-04 343,825；2026-12-07 340,650。
- shfe_cu_close_d：2026-12-03 94,690；2026-12-04 91,540；2026-12-07 93,580。
- shfe_cu_warrant_99qh_w：2026-11-20 6,053；2026-11-27 2,044；2026-12-04 2,020。
- shfe_cu_warrant_d：2026-12-03 2,020；2026-12-04 2,020；2026-12-07 2,120。
- shfe_cu_warrant_official_d：2026-12-03 2,025；2026-12-04 2,025；2026-12-07 2,125。
- us_cu_imports_val_m：2026-07-01 3,066,155,492；2026-08-01 2,791,998,533；2026-09-01 2,787,233,956。
- us_cu_cathode_imports_val_m：2026-07-01 3,037,242,267；2026-08-01 2,760,087,708；2026-09-01 2,755,674,039。
- us_cu_imports_qty_m：2026-07-01 225,094.392；2026-08-01 200,518.859；2026-09-01 194,284.273（公噸）。
- us_cu_cathode_imports_qty_m：2026-07-01 223,105.336；2026-08-01 198,318.43；2026-09-01 192,134.074（公噸）。

隨機抽樣核對（本次，對照 `raw/` 原始回應，以獨立腳本重新解析／重算）：
1. comex_cu_stock_reg_d 2026-09-09：CSV 477,721；原始 Wayback 快照 `wayback_cme_20260910234617.xls` 內 Total Registered 477,721。一致。
2. comex_cu_stock_reg_d 2026-06-30：CSV 446,067；原始 `wayback_cme_20260702045437.xls` 446,067。一致。
3. comex_cu_stock_reg_d 2026-10-14：CSV 470,921；原始 `wayback_cme_20261016082624.xls` 470,921。一致。
4. shfe_cu_warrant_99qh_w 2006-05-12：CSV 38,390；原始 99期货 JSON 38,390。一致。
5. shfe_cu_warrant_99qh_w 2025-03-14：CSV 157,649；原始 JSON 157,649。一致。
6. shfe_cu_warrant_99qh_w 2019-08-23：CSV 156,573；原始 JSON 156,573。一致。
7. shfe_cu_warrant_official_d 2026-10-15：CSV 34,850；原始 `shfe_stock_cu_20261015.json` 逐列 WRTWEIGHT 加總 34,850（1,394 列）。一致。
8. shfe_cu_warrant_official_d 2026-09-18：CSV 26,700；原始加總 26,700（1,068 列）。一致。
9. shfe_cu_warrant_official_d 2026-11-11：CSV 2,525；原始加總 2,525（101 列）。一致。
10. us_cu_imports_qty_m 2024-07：CSV 107,669.451 公噸；原始 8 子目 KG 加總 107,669,451 kg ÷1000 = 107,669.451。一致。
11. us_cu_imports_qty_m 2019-12：CSV 62,879.049；原始 62,879.049。一致。
12. us_cu_imports_qty_m 2026-01：CSV 200,378.956；原始 200,378.956。一致。
13. us_cu_cathode_imports_qty_m 2026-04：CSV 123,923.17；原始 7403110000 ÷1000 = 123,923.17。一致。
14. us_cu_cathode_imports_qty_m 2020-08：CSV 62,587.847；原始 62,587.847。一致。
15. us_cu_cathode_imports_qty_m 2024-05：CSV 69,804.44；原始 69,804.44。一致。

既有列保護檢查（與執行前備份逐列比對）：舊 6,265 列全部保留、數值與單位無變動；`shfe_cu_close_d`（2,899 列）、`shfe_cu_warrant_d`（65 列）、`us_cu_imports_val_m` / `us_cu_cathode_imports_val_m`（各 141 列）皆與舊版完全相同。LME 由 3,016 增為 3,017 列（新增 2026-12-07）。前次執行的抽查（LME 2022-04-29、SHFE CU0 2024-06-07、Census 2024-12-01 與 2024-08-01、COMEX 2026-12-03）在舊列未變動的前提下仍然成立。

Census 金額驗證（執行時程式內強制檢查，不通過即失敗、不寫入）：
- 八個子目的月金額加總 = HS4 7403 金額：**141／141 個月一致**。
- 7403110000 金額 = HS6 740311 金額：**141／141 個月一致**。
- 子目在某月無列（7403120000 自 2015-09 起僅 104 個月有列，中間缺 29 個月；7403290110 缺 3 個月）時視為該月無此子目，加總為 0；金額驗證通過，表示該月該子目金額為 0。

冪等檢查：同日連續執行 `fetch.py` 兩次，`series_r2.csv` 與 `series_catalog.csv` 位元組完全相同（`cmp` 無差異），exit code 皆為 0，無「失敗的來源」區段。第一次執行時 CDX 清單與 99期货、SHFE 日清單為實際請求；第二次皆為快取命中。

## 缺口與異常

1. **COMEX 歷史大段缺口**：Wayback 快照僅覆蓋 2014–2017、2024–2025 零星日與 2026-06-11 起的連續段。**2018–2023、2026-01-01 至 06-10 無任何快照**，無法回補。每次執行的 CME 現行檔會持續累積新日，但不會補回已缺的日期。
2. **Wayback 舊版快照 9 份解析失敗**：皆為 2012 年快照（`wayback_cme_2012*.xls`），標籤 `Total Registered (warranted)` 不存在，屬舊版格式。未採用、未插補。
3. **SHFE 官方週庫存路徑未找到**：`weeklydata/...`、`stockdata/weeklystock_...` 等候選路徑全部 404。目前只有官方**逐日**倉庫明細，且只保留約三個月（2026-09-09 起）。
4. **99期货長歷史的口徑未核對**：
   - 2026 年與東方財富 ON_WARRANT_NUM 逐週相等（探測記錄），但 2005–2025 未與官方核對。
   - 2025-07-18 的 99期货值 38,239 與 Wayback 舊格式官方快照（WRTWGHTS 加總 152,956）相差恰為 4 倍，原因未明，未採用該快照。
   - 2024 年列數 121 列，為其他年份的兩倍以上，未核對。
   - 第三方轉載，使用條款未確認。
5. **官方逐日與東方財富口徑不完全一致**：兩者在 58 個重疊日僅 2 日完全相等，差值 −86 ～ +45（探測記錄）。兩條序列皆保留，不互相取代。
6. **東方財富倉單（既有）**：API 僅回傳 2026-08-31 起 65 列，無更早資料。數值規模與語意未與 SHFE 官方公告核對，本次未改動。
7. **保稅區庫存未取得**：無結構化免費來源；SMM 新聞僅零星週點。未納入，未自動化。
8. **進口數量的遮罩原因未明**：HS4 與 HS6 的 `GEN_QY1_MO` 永遠為 0、旗標 `M`，官方未說明。目前改以 HS10 子目加總取得；子目 kg 與 UN Comtrade 預覽在 2026-07 相符（探測記錄）。但 Comtrade 與 Census 陰極逐月重量在 116 個共同月中，僅 11 月完全相同、93 月相差 <1%，其餘差距較大（探測記錄）；因此 Comtrade 只作為抽查參考，不作為主來源。
9. **Census 最新期**：API 最新為 2026-09，2026-10 無資料。
10. **Census 子目缺列**：7403120000 自 2015-09 起有列但中間缺 29 個月；7403290110 缺 3 個月。如上述視為 0，金額已驗證。
11. **精煉銅關稅決定未確認**（事件，沿用前次）：Proclamation 10962 規定商務部 2026-06-30 前提交更新；次級來源 2026-09-11 仍稱待決、未課徵；之後未找到決定。事件表 2027-01-01 與 2028-01-01 為**預定日，未確認實施**。
12. **2026 年 4 月與 6 月公告**（事件，沿用前次）：僅以白宮 fact sheet 與 Mining.com 轉載摘要整理，未取得公告全文逐條核對。
13. **選舉結果**（事件，沿用前次）：為初步報導，部分席次未定。

## 產出檔

- `fetch.py`：可重跑、增量。`--start` 未指定時各數列依其歷史起點（COMEX 2014、99期货 2005、其餘 2015）；`--refresh` 重抓（含 Wayback 快照與 CDX）。只覆寫本次成功抓到的 (date, series)，既有列保留。失敗的來源會列出並以 exit code 1 結束。
- `series_r2.csv`、`series_catalog.csv`、`events_r2.csv`。
- `raw/`：約 269 個原始回應檔（約 20 MB）：
  - Wayback CME 快照 173 份（`wayback_cme_{timestamp}.xls`）與 CDX 清單（`wayback_cdx_cme_copper_stocks.json`）；
  - SHFE 逐日倉庫明細 58 份（`shfe_stock_cu_{YYYYMMDD}.json`）與日清單；
  - 99期货 `99qh_cu_stock_trend_{日期}.json`；
  - Census HS4、HS6、HS10 子目與子目清單（`census_*`）；
  - CME 現行檔、Westmetall LME 逐年、Sina JS、東方財富 JSON。
  - 當年度與變動來源檔名帶執行日期（`_20261208`）。
- `probe_stocks.py` / `probe_stocks.md` / `probe_stocks.log`、`probe_imports_qty.py` / `probe_imports_qty.md`、`probe_raw/`：探測階段的腳本、報告與快取，保留作為依據，本次未刪除。
- `prompt.md`（任務原文）。
