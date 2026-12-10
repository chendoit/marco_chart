# r5：全球銅供給、中國需求與電力配置代理 — 取數報告

執行日期：2026-12-08（任務日期 2026-12-07 之後）

產出檔：
- `series_r5.csv`：7,730 列，欄位 `date,series,value,unit`，主鍵 `(date, series)` 無重複，依 `series`、再依 `date` 升冪。
- `series_catalog.csv`：10 個數列。
- `events_r5.csv`：13 筆事件（欄位 `date,event,detail,source_url`）。
- `fetch.py`：可重跑、可增量、合併寫入（不刪除既有列）。
- `raw/`：來源原始回應快取。
- `probe_*`：探測腳本與輸出（本次整合前的探測紀錄，未修改）。

## 指標可行性

| 指標 | 判定 | 來源機構與網址 | 取得方式 | 頻率 | 最新已公布期間與數值 | 抓不到或只能部分抓的原因 |
|---|---|---|---|---|---|---|
| #17 銅精礦加工費 TC/RC | **部分可抓**：年度 Benchmark 2016–2026 以事件表收錄；季度指導 2025Q1、2025Q2 以事件表收錄；無連續數列 | Benchmark 與 CSPT 指導價來自各新聞報導（見 `events_r5.csv` 的 `source_url`）；SMM、Platts、CRU、Fastmarkets 為付費 | 人工核對原文後寫入事件表（非自動抓取數列） | 年度（Benchmark）、季度（CSPT）、周／月（現貨指數，未取得） | 2026 年 Benchmark TC US$0/t、RC 0¢/lb（Kitco/Reuters 2025-12-19 報導） | 免費來源無可機器讀取的現貨 TC/RC 數列（SMM 詳情頁數值由 JS 載入且有驗證碼，本次不繞過）；Platts 現貨 TC 只在搜尋摘要中見到，未核對原文，未寫入 |
| #18 全球上游銅礦供給／精煉銅產量 | **部分可抓** | 中國精煉銅：NBS，經 DBnomics `NBS/M_A02091E/A02091E02`；`data.stats.gov.cn` 被 WAF 封鎖（403） | DBnomics API | 月（累計） | 2026-02（1—2 月累計）247.3 萬噸（即 `10k_tons` 單位 247.3） | DBnomics 只保留滾動 13 個月（2025-02～2026-02）；NBS 發布頁與附件未單列精煉銅，2026-03 起無免費來源；東方財富與 TradingEconomics 無可用數值 |
| #19 中國基建、製造業與房地產投資（PMI／FAI／房地產） | **可抓** | 國家統計局 `www.stats.gov.cn/sj/zxfb/` 發布頁正文；東方財富 datacenter（`RPT_ECONOMY_PMI`、`RPT_ECONOMY_ASSET_INVEST`）；DBnomics NBS 鏡像 | 網頁正文解析＋JSON API＋DBnomics | PMI 月、FAI 累計月、房地產累計月 | PMI 2026-11 = 49.4；FAI 累計同比 2026-10 = −8.1%；FAI 累計額 2026-10 = 364,824 億元；房地產開發投資累計同比 2026-10 = −21.6% | `data.stats.gov.cn` 被 WAF 封鎖（URL 路徑級，與指紋、cookie 無關）；東方財富無累計同比欄位；2020 年以前的房地產發布頁不在 `sj/zxfb` 列表內，未取得 2015–2021 年房地產數列 |
| #20 AI 電力配置資產（核電鈾 U3O8／電力代理） | **可抓**（Cameco 月價）＋代理 | Cameco 官網 `https://www.cameco.com/invest/markets/uranium-price` 內嵌表格（UxC＋TradeTech 月底價平均）；URA（Yahoo Finance）作為電力／核電代理 | 網頁內嵌表格解析；JSON API（URA） | 月（U3O8）；日（URA） | U3O8 現貨 2026-11 = 89.78 USD/lb；長約 2026-11 = 98.5 USD/lb；URA 2026-12-07 收盤 29.45 USD | Cameco 使用條款未檢查（見缺口）；FRED PURANUSDM 與 Cameco 水準差距大（2026 年約 20%），未作為替代來源 |

## 資料來源

| 數列 | 來源 | 網址 | 取得方式 | 試過但不用的來源與原因 |
|---|---|---|---|---|
| `imf_cu_price_m` | IMF 全球銅價（經 FRED PCOPPUSDM） | `https://fred.stlouisfed.org/graph/fredgraph.csv?id=PCOPPUSDM` | CSV（curl，不帶 UA） | — |
| `cn_pmi_mfg_m` | NBS 製造業 PMI（經季節調整） | 2008-01～2025-01：東方財富 `RPT_ECONOMY_PMI`（`MAKE_INDEX`）；2025-02 起：DBnomics `NBS/M_A0B01/A0B0101`、www 發布頁正文，覆寫同月份 | JSON API＋網頁正文＋DBnomics | `data.stats.gov.cn/easyquery.htm`：403 WAF 封鎖 |
| `cn_fai_ytd_yoy_m` | NBS 全國固定資產投資（不含農戶）年初至當月累計同比 | DBnomics `NBS/M_A0401/A040102`；www 發布頁正文 | DBnomics＋網頁正文 | 東方財富無累計同比欄位；以累計額自算與 NBS 可比口徑不一致（見實測附註） |
| `cn_fai_ytd_amt_m` | 同上，累計額（億元） | 東方財富 `https://datacenter-web.eastmoney.com/api/data/v1/get?reportName=RPT_ECONOMY_ASSET_INVEST`（欄位 `BASE_ACCUMULATE`） | JSON API | — |
| `cn_re_invest_ytd_yoy_m` | NBS 全國房地產開發投資年初至當月累計同比（可比口徑） | `https://www.stats.gov.cn/sj/zxfb/` 發布頁正文（標題含「房地產市場基本情況」「房地產開發投資」） | 網頁正文解析（54 篇發布頁） | 東方財富無房地產投資報表（`RPT_ECONOMY_HOUSE_PRICE` 為 70 城房價）；`data.stats.gov.cn` 封鎖 |
| `cn_cu_refined_ytd_m` | NBS 規模以上工業精煉銅產量年初至當月累計 | DBnomics `NBS/M_A02091E/A02091E02` | DBnomics API | www 發布頁與工業產品附件無精煉銅單列；TradingEconomics 無數值 |
| `u3o8_spot_cameco_m` | Cameco U3O8 現貨月底均價（UxC＋TradeTech） | `https://www.cameco.com/invest/markets/uranium-price` | 網頁內嵌 Drupal 表格（非 JS、無 CSV 下載） | FRED PURANUSDM（IMF 來源）：可抓（1992 起，2026-10 為最新）但與 Cameco 水準差距大，僅供交叉檢查，未收錄 |
| `u3o8_lt_cameco_m` | Cameco U3O8 長期合約月底均價 | 同上 | 同上 | 同上 |
| `uranium_etf_d` | Global X Uranium ETF（URA）收盤價 | Yahoo chart（query2） | JSON API | query1 回 429 |
| `uranium_etf_adjclose_d` | 同上，調整後收盤價 | 同上 | JSON API | — |

事件表來源（`events_r5.csv`，逐筆對照原文）：Fastmarkets、SMM（metal.com／news.metal.com）、Mining.com、Engineering News、Kitco/Reuters。每筆的原文片段寫在 `detail` 欄。

來源探測紀錄：
- `data.stats.gov.cn` 任何路徑皆回 403（`UrlACL`），`www.stats.gov.cn` 可正常取得。
- Yahoo `query1` 回 429，`query2` 正常。
- FRED 在請求帶自訂 User-Agent 時會卡住，故只對非 FRED 主機帶 UA。
- Cameco 頁面與 NBS 發布頁以 curl 帶 UA 抓取即可。
- SMM 列表頁只有標題與日期，詳情頁數值需通過驗證碼，本任務不繞過。

## 欄位與單位

| 數列 | 單位 | 來源原始名稱 | 口徑 |
|---|---|---|---|
| `imf_cu_price_m` | USD/t | Global price of Copper（PCOPPUSDM） | 月均，未季調；日期為該月第一天 |
| `cn_pmi_mfg_m` | index | 制造业采购经理指数（PMI） | 經季節調整；指數值（%） |
| `cn_fai_ytd_yoy_m` | percent | 固定资产投资（不含农户）累计增长率 | 年初至當月累計同比；2026 年正文標示「按可比口径计算」；`date` 為累計期間末月 |
| `cn_fai_ytd_amt_m` | 100m_cny（億元） | 固定资产投资（不含农户）累计额（東方財富 `BASE_ACCUMULATE`） | 年初至當月累計額；水準值 |
| `cn_re_invest_ytd_yoy_m` | percent | 全国房地产开发投资累计同比 | 年初至當月累計同比（可比口徑，正文附註說明）；年度發布（12 月）與上半年發布（6 月）分別對應 12、6 月 |
| `cn_cu_refined_ytd_m` | 10k_tons（萬噸） | 精炼铜产量（累计） | 規模以上工業；年初至當月累計；2026-01 無單獨值（NBS 以 1—2 月合併發布） |
| `u3o8_spot_cameco_m` | USD/lb | Uranium Spot Price | 月底價平均（UxC＋TradeTech）；1988 年原表為月初，其後為月底；統一為該月第一天 |
| `u3o8_lt_cameco_m` | USD/lb | Long-term Uranium Price | 同上；2004 年 5 月前長期價格只來自 TradeTech（Cameco 頁面說明） |
| `uranium_etf_d` | USD | URA close | 收盤價，未做股息調整 |
| `uranium_etf_adjclose_d` | USD | URA adjclose | 含股息與拆股調整 |

## 公布時間

| 數列 | 通常公布 | 資料所屬期間與公布日期差距 | 實測發布日（正文） |
|---|---|---|---|
| `imf_cu_price_m` | 依 FRED 更新 | 月均，次月或更晚 | 最新列 2026-10 |
| `cn_pmi_mfg_m` | 當月月底（NBS） | 同月，當月月底發布 | 2026-11 於 2026-11-30；2026-10 於 2026-10-31 |
| `cn_fai_ytd_yoy_m`、`cn_fai_ytd_amt_m` | 次月中旬（NBS） | 約 15～19 日後發布 | 1—10 月：2026-11-16 |
| `cn_re_invest_ytd_yoy_m` | 次月中旬（NBS） | 同上 | 1—9 月（2026 年）發布日未逐篇核對；2025 年 1—9 月：2025-10-20；年度（12 月）：2025-01-17 發布 2024 年值 |
| `cn_cu_refined_ytd_m` | 次月中旬前後（NBS 數據庫） | — | 無發布頁可驗證 |
| `u3o8_spot_cameco_m`、`u3o8_lt_cameco_m` | Cameco 每月更新 | 月底價，當月或次月揭露 | 最新列為 2026-11（發布日未逐筆核對） |
| `uranium_etf_d`、`uranium_etf_adjclose_d` | 美股交易日收盤後 | 當日 | 最新列 2026-12-07 |

## 實測結果

CSV 列數與範圍（`series_r5.csv`，共 7,730 列，不含表頭）：

| 數列 | 列數 | 最早 | 最新 |
|---|---|---|---|
| `imf_cu_price_m` | 418 | 1992-01-01 | 2026-10-01 |
| `cn_pmi_mfg_m` | 227 | 2008-01-01 | 2026-11-01 |
| `cn_fai_ytd_yoy_m` | 20 | 2025-02-01 | 2026-10-01 |
| `cn_fai_ytd_amt_m` | 163 | 2012-02-01 | 2026-10-01 |
| `cn_re_invest_ytd_yoy_m` | 54 | 2021-12-01 | 2026-10-01 |
| `cn_cu_refined_ytd_m` | 12 | 2025-02-01 | 2026-02-01 |
| `u3o8_spot_cameco_m` | 467 | 1988-01-01 | 2026-11-01 |
| `u3o8_lt_cameco_m` | 369 | 1996-03-01 | 2026-11-01 |
| `uranium_etf_d` | 3,000 | 2015-01-02 | 2026-12-07 |
| `uranium_etf_adjclose_d` | 3,000 | 2015-01-02 | 2026-12-07 |

`events_r5.csv`：13 筆（2016–2026 年度 Benchmark 11 筆、2025Q1 CSPT 1 筆、2025Q2 不設指導 1 筆）。

每個數列最新 3 筆：

- `imf_cu_price_m`：2026-08-01 14331.26；2026-09-01 14473.06；2026-10-01 14507.97（USD/t）
- `cn_pmi_mfg_m`：2026-09-01 50.1；2026-10-01 49.3；2026-11-01 49.4
- `cn_fai_ytd_yoy_m`：2026-08-01 −7.2；2026-09-01 −7.2；2026-10-01 −8.1（%）
- `cn_fai_ytd_amt_m`：2026-08-01 293,092；2026-09-01 334,115；2026-10-01 364,824（億元）
- `cn_re_invest_ytd_yoy_m`：2026-08-01 −19.9；2026-09-01 −20.6；2026-10-01 −21.6（%）
- `cn_cu_refined_ytd_m`：2025-11-01 1332.3；2025-12-01 1472.0；2026-02-01 247.3（萬噸）
- `u3o8_spot_cameco_m`：2026-09-01 89.63；2026-10-01 91.55；2026-11-01 89.78（USD/lb）
- `u3o8_lt_cameco_m`：2026-09-01 96.5；2026-10-01 98.0；2026-11-01 98.5（USD/lb）
- `uranium_etf_d`：2026-12-03 31.29；2026-12-04 30.13；2026-12-07 29.45（USD）
- `uranium_etf_adjclose_d`：2026-12-03 31.29；2026-12-04 30.13；2026-12-07 29.45（USD，近期與 close 相同）

核對與檢查：

- 主鍵 `(date, series)`：7,730 列、0 重複。排序依 `series` 再依 `date` 升冪，已驗證。
- `cn_pmi_mfg_m` 2025-04：DBnomics 原值 48.9631837791 已以東方財富（與 NBS 公布值一致）的 49.0 取代；2025-02～2026-11 重疊月份的 DBnomics 與東方財富數值逐筆相符，除 2025-04 外無不一致。注意：本次未另行打開 NBS 2025-04 發布頁核對，「與 NBS 一致」是依探測紀錄，以東方財富 49.0 為準。
- 隨機抽樣回來源核對（各數列隨機抽 3 筆，`random.seed(20261208)`）：
  1. `cn_pmi_mfg_m`：2010-07 = 51.2、2021-02 = 50.6、2017-07 = 51.4，與東方財富快取（`raw/em_RPT_ECONOMY_PMI_p*.json`）相符。
  2. `cn_fai_ytd_amt_m`：2017-06 = 280,605、2025-12 = 485,186、2024-02 = 50,847，與東方財富快取（`raw/em_RPT_ECONOMY_ASSET_INVEST_p*.json`）相符。
  3. `cn_re_invest_ytd_yoy_m`：2024-12 = −10.6（對照 2025-01-17 年度發布正文）、2025-06 = −11.2（對照 2025-07-15 發布正文「1—6 月」）、2025-09 = −13.9（對照 2025-10-20 發布正文「1—9 月」）。三筆數值與正文相符。
  4. `u3o8_spot_cameco_m`：2003-04 = 10.88、2009-01 = 47.5、2023-09 = 71.58，與 `raw/cameco_uranium_price.html` 內嵌表格相符。
  5. `u3o8_lt_cameco_m`：2015-06 = 46.0、2017-06 = 33.0、2024-10 = 81.5，與同一表格相符。
  6. 既有 `cn_fai_ytd_yoy_m` 2026-10 = −8.1，對照 `raw/nbs_release_t20261116_1965841.html`「1—10月份，全國固定資產投資（不含農戶）364824亿元，同比下降8.1%」，相符。
- 回填列重跑：`fetch.py` 第一次執行後以相同指令再執行一次（讀快取），輸出與第一次 `cmp` 完全相同；既有數列列數（`imf_cu_price_m` 418、`uranium_etf_*` 各 3,000、`cn_fai_ytd_yoy_m` 20、`cn_cu_refined_ytd_m` 12）維持不變，未有列遺失。

FAI 累計同比與自算值的差異（附註）：以 `cn_fai_ytd_amt_m` 的累計額比去年同期自算，與 NBS 公布的累計同比在重疊 20 個月的平均差距約 2 個百分點（最大約 3.3 個百分點，2026-10 自算約 −10.8% 對 NBS −8.1%）。原因為 NBS 採可比口徑。因此同比維持以 NBS 為準，不用自算值替代。

## 缺口與異常

1. **TC/RC 現貨指數與季度指導（#17）**：無免費可機器讀取的連續數列。事件表只收錄已逐筆核對原文的項目。
   - **2015 年 Benchmark**（$107／10.7¢）：只見於搜尋摘要，原文未能核對，**未寫入事件表**。
   - **2017 年 Benchmark** 為 Freeport 與中國買家的談定，**2016 年為 Jiangxi–Antofagasta**，兩年的交易對象不同；同一年可能有多組結果，事件表只列各年被廣泛引用的一組。
   - **2026Q1–Q3 CSPT 季度指導**：未找到數值（搜尋摘要稱 2026Q2 未發布，未核對原文）。
   - **2026 年 Benchmark US$0**：為 Antofagasta 與中國冶煉廠的交易（Kitco/Reuters 報導），非 CSPT 官方公告。
   - **Platts 現貨 TC**（2026-07 −$132、2026-10 −$235）與 Argus 現貨 TC：只來自搜尋摘要，未核對原文，未寫入。
   - 事件表的日期：年度 Benchmark 以 `YYYY-01-01` 表示基準年度（談定日未逐筆核對）；CSPT Q1 以 2025-01-01 表示季度開始；CSPT Q2「不設指導」以 2025-03-31 會議日表示。
2. **中國保稅區銅庫存（任務第 4 項）**：抓不到。SMM 免費週報為私人價格評估的文章，無連續可下載序列，且日期標示不一致，未寫入。
3. **精煉銅產量（#18）2026-03 起**：抓不到。NBS 發布頁與附件未單列精煉銅；`data.stats.gov.cn` 被 WAF 封鎖；DBnomics 只保留滾動 13 個月，2026-01 無值。2025-02 以前亦無免費來源（僅 DBnomics 滾動窗口）。
4. **房地產開發投資（#19）2020 年以前**：`sj/zxfb` 列表止於 2020 年底之前的頁面，2015–2021 年的月度累計同比未取得。`cn_re_invest_ytd_yoy_m` 目前只有 2021-12 起，2022-01、2023-01、2024-01、2025-01、2026-01 無獨立值（1—2 月合併發布）。
5. **PMI 歷史**：2008-01～2025-01 來自東方財富（非 NBS 原始發布頁）。2025-02 起 NBS 與 DBnomics 為主，東方財富與 NBS 逐月核對一致。
6. **FAI 2026 年起口徑**：NBS 正文標示「按可比口径计算」，與舊口徑可能不可直接比較；`cn_fai_ytd_amt_m` 為東方財富的累計額，口徑與 NBS 同比未必一致，只作水準序列。
7. **U3O8 長期合約（`u3o8_lt_cameco_m`）**：Cameco 表格長期價格自 1996-03 起有值，較現貨（1988 起）短。原表日期為月底（1988 年為月初），統一改為月初；同月份無重複。
8. **Cameco 使用條款未檢查**：若要定期抓取，應先確認 Cameco 的使用條款與抓取頻率。
9. **FRED PURANUSDM 與 Cameco 水準差距**：FRED 2026 年水準約低 20%，兩者月報酬相關約 0.70。未採用 FRED 作為 U3O8 數列，原因見探測紀錄。
10. **IMF 銅價 2026-11**：FRED 檔案最新為 2026-10，來源尚未發布 2026-11，未補值。
11. **URA 調整後與未調整收盤價**：近期兩者相同；歷史期間有差異，兩者分開保留。

## 公布時間與 fetch.py 注意事項

- `fetch.py` 合併寫入：既有列保留，每次只覆寫同一鍵的列（同月份依來源優先序：NBS 發布頁 > 東方財富 > DBnomics）。
- DBnomics 的 PMI、FAI、精煉銅為滾動窗口，歷史由東方財富與 NBS 補齊後，DBnomics 只作交叉核對。
- `events_r5.csv` 以 `(date, event)` 為鍵合併，不刪除既有列。
- 每次請求間隔至少 0.5 秒，逾時重試 2 次（退避 5、10 秒）；HTTP 錯誤不重試。
