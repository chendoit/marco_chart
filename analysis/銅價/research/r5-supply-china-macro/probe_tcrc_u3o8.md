# r5 缺口探測：銅精礦 TC/RC（#17）與 U3O8 現貨（#20）

探測日期：2026-12-08（任務日期 2026-12-07 之後）
腳本：`probe_tcrc_u3o8.py`（可重跑；`--refresh` 強制重抓）
輸出：`probe_out/`（`cameco_uranium_monthly.csv`、`fred_puranusdm.csv`、`tc_benchmark_annual.csv`、`tc_cspt_quarterly.csv`、`smm_tc_list_titles.csv`、`summary.json`）
原始回應快取：`probe_raw/`

本次未修改 `fetch.py`、`series_r5.csv`、`report.md`。`probe_out/` 內的 `em_pmi_full.csv`、`em_fai_full.csv` 不是本腳本產出，未動。

---

## 結論摘要

| 缺口 | 結果 | 可否寫入自動抓取 |
|---|---|---|
| #17 TC/RC **年度 Benchmark**（2015–2026） | 2016–2026 共 11 年**已由原文核對**；2015 年未核對 | 可以做成事件表／年度錨點（人工維護來源表，不是每日序列） |
| #17 TC/RC **季度 CSPT 指導價** | 只核對到 2025Q1（$25/t）與 2025Q2「不設指導」；其餘季度找不到數值 | 不足以成為序列 |
| #17 TC/RC **現貨指數（周／月）** | 免費來源只有標題與日期，數值由 JS 載入且有驗證碼；**未找到可機器讀取的免費數列** | 否 |
| #20 U3O8 **Cameco 月底均價** | 頁面 HTML 內嵌完整月度表，**1988-01 至 2026-11，467 列**，可直接解析 | **可以**，但需確認使用條款與抓取頻率 |
| #20 **FRED PURANUSDM** | 可抓，1992-01 至 2026-10，418 列，但與 Cameco **水準差距大**（2026 年約 20%） | 可作交叉比對，不能替代 |
| #20 **TradingEconomics** | 只有當日 CFD 追蹤價（2026-12-04 為 90 USD/lb），無免費歷史 | 僅當日參考 |

---

## A. #17 銅精礦加工費 TC/RC

### A1. 年度 Benchmark TC/RC（2015–2026）

「已核對」指：腳本抓取來源 URL 原文，並以正則確認數字出現在原文中。

| 年度 | TC（US$/t） | RC（¢/lb） | 狀態 | 來源 URL（原文核對處） |
|---|---|---|---|---|
| 2015 | 107 | 10.7 | **未核對**（只見於搜尋摘要；指定的 Fastmarkets 頁面原文未出現該數字） | 搜尋摘要引用 Fastmarkets（[comment-what-next](https://www.fastmarkets.com/insights/comment-what-next-for-copper-tc-rc-benchmark-as-antofagasta-begins-breakaway/)）；此頁不能證實 |
| 2016 | 97.35 | 9.735 | 已核對 | [Fastmarkets, LME WEEK 2016](https://www.fastmarkets.com/insights/lme-week-2016-2017-copper-concs-tc-rcs-seen-rising-smelters-have-upper-hand/)：「settled at $97.35/9.735 cents between Jiangxi Copper and Antofagasta」 |
| 2017 | 92.5 | 9.25 | 已核對 | [SMM, 2017 Freeport term TCs](https://news.metal.com/newscontent/100710736/Freeport-Settles-Copper-Concentrate-Term-TCs-at-925-per-tonne-for-Chinese-Buyers-in-2017-SMM-Reports)：「set TCs ... at $92.5 per tonne for Chinese buyers in 2017」（Freeport–中國買家；非 Antofagasta 版本） |
| 2018 | 82.25 | 8.225 | 已核對 | [SMM, Tongling–Freeport 2018](https://news.metal.com/newscontent/100773578/Tongling-Freeport-set-2018-TCRCs-at-82258225-cents)：「$82.25/8.225 cents」 |
| 2019 | 80.8 | 8.08 | 已核對 | [Mining.com, Andy Home 2018-11-22](https://www.mining.com/web/copper-benchmark-deal-signals-shifting-supply-dynamics-2019-andy-home/)：Jiangxi 2019 TC $80.80/t、RC 8.08¢/lb |
| 2020 | 62 | 6.2 | 已核對 | [SMM, Jiangxi–Freeport 2020](https://news.metal.com/newscontent/100996097/Jiangxi-Copper-and-Freeport-set-2020-copper-concentrate-TC-at-62mt)（標題）；另 [Engineering News 2021-12-15](https://www.engineeringnews.co.za/article/freeport-lower-2021-copper-charges-signal-sixth-drop-for-benchmark-2020-12-15) 文中「2020 benchmark of $62 a tonne」 |
| 2021 | 59.5 | 5.95 | 已核對 | [Engineering News, 2020-12-15](https://www.engineeringnews.co.za/article/freeport-lower-2021-copper-charges-signal-sixth-drop-for-benchmark-2020-12-15)：「$59.50 a tonne and 5.95 cents」 |
| 2022 | 65 | 6.5 | 已核對 | [Mining.com, Freeport 2023 settlement](https://www.mining.com/web/freeport-settles-six-year-high-copper-charges-for-2023-with-chinese-smelters/)：「This year the benchmark was set at $65 per tonne and 6.5 cents」 |
| 2023 | 88 | 8.8 | 已核對 | 同上（Mining.com）：Freeport 與中國冶煉廠 2023 年 TC/RC $88/t、8.8¢/lb（2022 年 11 月談定） |
| 2024 | 80 | 8.0 | 已核對 | [Mining.com, Antofagasta 2024](https://www.mining.com/web/antofagasta-agrees-lower-2024-copper-charges-with-chinese-smelter-at-80-per-ton-sources/)：「$80 a metric ton and 8 cents per pound」 |
| 2025 | 21.25 | 2.125 | 已核對 | [Kitco/Reuters, 2025-12-19](https://www.kitco.com/news/off-the-wire/2025-12-19/antofagasta-agrees-zero-copper-processing-charges-2026-chinese-smelter)：「compares to charges of $21.25 a ton and 2.125 cents per lb. for 2025」 |
| 2026 | 0 | 0 | 已核對 | 同上（Kitco/Reuters, 2025-12-19）：Antofagasta 與中國冶煉廠 2026 年 TC/RC「$0 per ton and 0 cents per pound」 |

注意事項：
- 2022 年的來源是 2023 年的文章，句子中以「This year」指稱 2022 年，語意上是 2022 年基準。
- 2017 與 2019 的交易對象不同（Freeport／Antofagasta、Jiangxi／Tongling 等）。Benchmark 在 2015 年後由不同礦企與冶煉廠輪流談定，同一年可能有多組結果，表中只列各年被廣泛引用的一組。
- 2015 年 $107 的數字只見於搜尋摘要，**不應作為事實使用**，需另找原文（例如 Fastmarkets 或 SMM 當年新聞）。

### A2. 季度 CSPT 現貨採購指導加工費

| 期間 | TC（US$/t） | RC（¢/lb） | 狀態 | 來源 |
|---|---|---|---|---|
| 2025Q1 | 25 | 2.5 | 已核對 | [SMM（metal.com）](https://www.metal.com/en/newscontent/103110733)：「processing fee for spot copper concentrates procurement in Q1 2025 was finalised at $25/mt and 2.5¢/lb」 |
| 2025Q2 | 不設指導 | — | 已核對 | [SMM, CSPT Team Skips Q2 Guidance](https://news.metal.com/newscontent/103255444-CSPT-Team-Skips-Second-Quarter-Copper-Concentrate-Spot-Purchase-Guidance)：2025-03-31 會議「decide not to set a second quarter ... guidance」 |
| 2026Q1–Q3 | 未取得 | — | 搜尋摘要稱 Hudbay 表示 CSPT 未發布 2026Q2 現貨指導；未找到 Q3 CSPT 指導 | 搜尋摘要，未核對原文 |

季度指導價數列從 2019Q3 起在 SMM 列表頁有標題（見 A4），但數值未能取得。

### A3. 現貨 TC 市場價（參考，非 CSPT 指導）

以下皆來自搜尋摘要，**未核對原文**（S&P Global 頁面回傳 403，無法直接抓取）：
- Platts CIF China 現貨 TC：2026-07-09 為 −$132/t（記錄低點）；2026-10-08 為 −$235/t（S&P 網頁搜尋摘要）。
- 搜尋摘要引用 Argus：現貨 TC 約 −$126.80/t（時點為該文發表前一週，未核對原文）。

以上為負值現貨 TC，與 Benchmark（$0）與季度指導價不同口徑，不宜直接合併。

### A4. 免費網站測試結果

| 來源 | 結果 |
|---|---|
| SMM 列表頁（`hq.smm.cn/copper/list/194`、`212`、`216`、`218`） | 200。列表只有**標題與日期**（周度進口銅精礦指數 20 筆、月度 20 筆、長單半年度 18 筆、季度採購指導 20 筆；每頁約 20 筆，未逐頁抓取）。詳情頁（`hq.smm.cn/copper/content/...`）的靜態 HTML 無數值，且頁面含驗證碼（NetEase `captcha` 元件）。**本腳本不繞過驗證碼，也不逆向 JS API。** |
| SMM 首頁 | 200。有銅加工費等分類連結，但首頁本身無 TC 數值。 |
| metal.com | 200，首頁無 TC/RC 關鍵字命中。 |
| 長江有色（ccmn.cn） | 200，首頁無「加工費」「TC/RC」命中。 |
| Mysteel | 200，未深入搜尋（首頁大小 751 KB，未檢查 TC 頁面）。 |
| 生意社（100ppi.com） | 回應 681 bytes，疑似被擋，未深入。 |
| Investing.com（銅精礦頁） | 404。 |
| TradingEconomics（銅頁） | 無法連線（000）。 |
| Platts／CRU／Fastmarkets | 付費；S&P 網頁 403。 |

結論：**免費可機器讀取的現貨 TC/RC 數列未找到。** 年度 Benchmark 與 2025Q1 季度指導可以人工整理成事件表，但不是每日或每週序列。

### A5. 2026 年 Benchmark 的來源補充

- 2026 年 Benchmark $0 來自 Antofagasta 與中國冶煉廠的交易，Kitco/Reuters 報導，**非 CSPT 官方公告**。
- Freeport 表示將脫離 Benchmark 體系（[Mining.com](https://www.mining.com/web/freeport-to-break-away-from-copper-benchmark-it-set-for-decades)，搜尋摘要）；未找到 Freeport 2026 年具體條款。
- 2027 年 Benchmark 尚在談判或未公布（搜尋摘要）。

---

## B. #20 U3O8 現貨價格

### B1. Cameco 月底均價（主要候選）

- 頁面：`https://www.cameco.com/invest/markets/uranium-price`（HTTP 200，約 328 KB）
- 方法：**HTML 內嵌的 Drupal 表格**（`data-table-chart-config-value="uraniumPrice"`，隱藏表格；圖表由此表格生成）。不需要 JS，不需要 API。
- 欄位：日期、Uranium Spot Price（US$/lb）、Long-term Uranium Price（US$/lb）。
- 頁面文字說明：Cameco 以 UxC 與 TradeTech 月底價的平均計算行業平均值；2004 年 5 月前的長期價格只來自 TradeTech。
- 覆蓋：1988-01 至 2026-11，解析後 **467 列**（原表有 2 列完全相同的重複，已去除：2019-06-30、2026-10-30）。
- 日期標籤：1988 年列為月初（`1988/01/01`），之後列為月底（如 `2026/10/30`）。**使用時應以年月對齊。**
- 最新值（與搜尋摘要交叉比對）：

| 月份 | Spot（US$/lb） | Long-term（US$/lb） | 交叉比對 |
|---|---|---|---|
| 2026-09 | 89.63 | 96.50 | 搜尋摘要：Farmonaut「spot 89.63、LT 96.50」相符 |
| 2026-10 | 91.55 | 98.00 | 搜尋摘要：Skillings「spot 91.55、LT 98.00」相符 |
| 2026-11 | 89.78 | 98.50 | 搜尋未找到，只見於 Cameco 表格 |

- 無 CSV 下載連結（腳本檢查 HTML 內 `.csv` 字串，為 False）。
- 使用條款未檢查。若要定期抓取，應先確認 Cameco 的使用條款，並控制頻率。

### B2. FRED PURANUSDM

- 來源：`https://fred.stlouisfed.org/graph/fredgraph.csv?id=PURANUSDM`（**不帶自訂 UA 才能取得**；帶 UA 會卡住）。
- 標題：Global price of Uranium（PURANUSDM），月頻，US$/lb；FRED 說明為 IMF 來源。
- 覆蓋：1992-01 至 2026-10，418 列；**最新期比 Cameco 晚一個月**（缺 2026-11）。
- 與 Cameco 比對（重疊 418 個月，以年月對齊）：

| 指標 | 數值 |
|---|---|
| 平均絕對水準差 | 5.22% |
| 最大絕對水準差 | 32.02% |
| 月報酬相關係數 | 0.70 |
| 2026-09 | Cameco 89.63 ／ FRED 72.47 |
| 2026-10 | Cameco 91.55 ／ FRED 72.89 |

結論：兩者**方向大致一致（月報酬相關 0.70），但水準不同，近期差距約 20%**，不能替代，只能作交叉檢查。FRED 在 2026 年的水準明顯偏低，是需要注意的異常。

### B3. TradingEconomics 鈾頁

- 200，約 442 KB。
- meta 描述：「Uranium traded flat at 90 USD/Lbs on December 4, 2026 ...」，並註明為追蹤基準市場的 CFD（差價合約）。
- 只提供當日價格，**無免費月度歷史**。不能作為 Cameco 的替代，也不能用於月底比對。

### B4. UxC／TradeTech 原始資料

- UxC 與 TradeTech 的日價與月價為訂閱內容，本次未找到免費公開頁面。Cameco 表格即為它們的月底平均。

---

## C. 建議（給 r5 主任務參考，本次未修改任何檔案）

1. **U3O8**：可把 Cameco 表格列為正式來源，解析 `views-field-field-spot-price` 與 `views-field-field-long-term-price`，依月份存 CSV。FRED 作交叉比對，不作為主序列。
2. **TC/RC**：免費來源不足以建立連續序列。建議把年度 Benchmark（2016–2026 已核對）與 2025Q1 季度指導做成「事件表」，並標示來源 URL；2015 年與 2017 年的交易對象不同，使用時需註明。
3. 若要補足季度指導價，需要人工逐篇讀取 SMM 詳情頁，或取得付費資料。本次沒有繞過 SMM 的驗證碼。
4. 2026 年 Platts 現貨 TC 數值（−132、−235）只來自搜尋摘要，若要用於報告，需要原文或付費資料確認。

---

## D. 限制與未完成項目

- 2015 年 Benchmark（$107）未能核對原文。
- 2026Q1–Q3 CSPT 季度指導價未找到數值。
- Platts、CRU、Fastmarkets 為付費，未能驗證其數列。
- SMM 周度、月度、季度、長單 TC 的數值未能取得（驗證碼）。
- Cameco 使用條款未檢查。
- FRED 與 Cameco 的水準差異原因未確認（推測為 IMF 的計算方式不同，需進一步查證）。
