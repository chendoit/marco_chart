# 任務 r3：台股內資、外資進出與槓桿籌碼公開數列報告

## 指標可行性

| 指標 | 判定 | 來源機構與網址 | 取得方式 | 頻率 | 最新已公布期間與數值 | 抓不到或只能部分抓的原因 |
|---|---|---|---|---|---|---|
| 1. 外資賣超台股（年累計、單週、單日） | 可抓 | 臺灣證券交易所 `https://www.twse.com.tw/rwd/zh/fund/BFI82U`<br>櫃買中心 `https://www.tpex.org.tw/www/zh-tw/insti/summary` | API JSON（`type=day` / `type=week`） | 日頻（亦可查週頻） | 2026-10-12~16 單週外資及陸資(不含外資自營商)買賣超 `-586,228,642,064` 元（約 -5,862.29 億元新台幣）；最新交易日為 2026-11-13 | 官方公布單位為新台幣「元」，非美元；年累計可由日頻加總。 |
| 2. 外資淨匯出（央行口徑 vs 金管會口徑） | 部分可抓 | 金管會證期局 `https://www.sfb.gov.tw/ch/home.jsp?id=95&parentpath=0,2`<br>中央銀行 `https://www.cbc.gov.tw/` | 金管會每月外資新聞稿（網頁/PDF）；央行無週/月頻外資淨匯出獨立序列 | 月頻（金管會） | 金管會口徑 2026 年 10 月單月外陸資淨匯出約 `64.61 億美元`（累計至 10 月底淨匯入 `1,019.29 億美元`） | 無週頻（如 10/12~16 單週）官方公開結構化序列；金管會僅公布月頻新聞稿，央行未單獨公布日/週頻外資淨匯出入序列。 |
| 3. 證券劃撥存款餘額 | 可抓 | 中央銀行《金融情況》新聞稿與金融統計月報 `https://www.cbc.gov.tw/tw/lp-683-1.html`、`https://cpx.cbc.gov.tw/` | 網頁新聞稿／統計資料庫查詢 | 月頻（每月 24 日前後公布上月） | 2026 年 9 月底 `4 兆 6,981 億元`（46,981 億元新台幣） | 2026 年 10 月尚未公布（截至 2026-11-15）；無單一直接開放 JSON API，需解析新聞稿或統計表。 |
| 4. 台股集中市場融資餘額 | 可抓 | 臺灣證券交易所 `https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN` | API JSON | 日頻 | 2026-09-30 集中市場融資金額餘額 `622,252,453 仟元`（約 6,222.52 億元新台幣）；最新交易日為 2026-11-13 | 無（央行新聞稿所稱 8,343 億元係含上櫃或全體市場口徑）。 |
| 5. 國銀外幣存款餘額 | 可抓 | 金管會銀行局《金融業務統計輯要》2-5 一般銀行外匯存款餘額 `https://www.banking.gov.tw/ch/home.jsp?id=190&parentpath=0,6`<br>中央銀行《金融情況》 | 月度 Excel/ODS 報表下載或動態查詢 | 月頻 | 央行公布 2026 年 9 月底全體貨幣機構外匯存款期底餘額為 `10 兆 591 億元`；銀行局 2-5 表含國內總分行及全行口徑按月發布 | 需下載並解析每月 Excel/ODS 報表，無單一 JSON API。 |
| 6. 壽險業外匯避險部位（會計新制後的減少規模） | 抓不到 | 金管會保險局統計專區 `https://www.ib.gov.tw/ch/home.jsp?id=139&parentpath=0,4`、保險局新聞稿（《保險業損益、淨值，以及兌換損益、避險損益與外匯價格變動準備金情形》） | 已搜尋統計專區與新聞稿 | 無官方公開序列 | 無 | 保險局每月僅公布「兌換損益、避險損益、避險工具換匯成本與外匯價格變動準備金餘額」，未公布全體壽險業「外匯避險部位（名目本金）規模」或「會計新制後減少規模」之官方統計序列。 |

## 資料來源

### 已取得之官方公開數列
1. **上市三大法人買賣超金額（日頻）**
   - 來源機構：臺灣證券交易所（TWSE）
   - 來源網址：`https://www.twse.com.tw/rwd/zh/fund/BFI82U`
   - 取得方式：API JSON（`response=json&dayDate=YYYYMMDD&type=day`）
   - 說明：涵蓋外資及陸資(不含外資自營商)、投信、自營商(自行買賣+避險)、合計之買賣超金額（元）。
2. **上櫃三大法人買賣超金額（日頻）**
   - 來源機構：證券櫃檯買賣中心（TPEx）
   - 來源網址：`https://www.tpex.org.tw/www/zh-tw/insti/summary`
   - 取得方式：API JSON（`type=Daily&date=YYYY/MM/DD&response=json`）
   - 說明：涵蓋外資及陸資(不含自營商)、投信、自營商合計、三大法人合計之買賣超金額（元）。
3. **集中市場融資融券餘額（上市，日頻）**
   - 來源機構：臺灣證券交易所（TWSE）
   - 來源網址：`https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN`
   - 取得方式：API JSON（`response=json&date=YYYYMMDD&selectType=MS`）
   - 說明：涵蓋融資餘額(張)、融資金額餘額(仟元)、融券餘額(張)。
4. **上櫃市場融資融券餘額（上櫃，日頻）**
   - 來源機構：證券櫃檯買賣中心（TPEx）
   - 來源網址：`https://www.tpex.org.tw/www/zh-tw/margin/balance`
   - 取得方式：API JSON（`date=YYYY/MM/DD&id=&response=json`），讀取 `tables[0].summary` 彙總列。
   - 說明：涵蓋融資餘額(張)、融資金(仟元)、融券餘額(張)。

### 略過與未取得之項目說明
- **外資及陸資期貨未平倉**：依 `prompt.md` 指示不屬於本任務範圍，略過。
- **外資及陸資淨匯出入（本金／股利等）**：金管會證期局（`https://www.sfb.gov.tw/ch/home.jsp?id=95&parentpath=0,2`）每月以 PDF 新聞稿（如「115年10月外資新聞稿」）發布，無結構化 CSV/JSON 歷史長序列 API，列為缺口。
- **證券劃撥存款餘額、本國銀行外幣存款餘額、本國銀行外幣放款餘額**：中央銀行（`https://www.cbc.gov.tw/tw/lp-683-1.html`、`https://cpx.cbc.gov.tw/`）及金管會銀行局（`https://www.banking.gov.tw/ch/home.jsp?id=157&parentpath=0,4`）之統計表多為互動式動態查詢或個別 Excel/ODS 報表，無單一直接開放 API，列為缺口。
- **融資融券維持率**：證交所與櫃買中心均未公布全市場日頻官方維持率序列，列為缺口。
- **保險業外幣資產與衍生性商品部位**：已搜尋金管會保險局統計專區（`https://www.ib.gov.tw/ch/home.jsp?id=139&parentpath=0,4`），未提供可直接程式化抓取之月頻／季頻結構化序列，列為缺口。

## 欄位與單位

- `series_r3.csv` 欄位：`date,series,value,unit`
  - `twse_insti_*_net_twd`、`tpex_insti_*_net_twd`：單位為「元」。
  - `twse_margin_purchase_balance_lots`、`twse_short_sale_balance_lots`、`tpex_margin_purchase_balance_lots`、`tpex_short_sale_balance_lots`：單位為「張」。
  - `twse_margin_purchase_balance_k_twd`、`tpex_margin_purchase_balance_k_twd`：保留來源原始單位「仟元」。

## 公布時間

- **三大法人買賣超（上市／上櫃）**：每個交易日盤後約 15:00–16:00 公布當日資料。資料所屬期間與公布日期為同一交易日。
- **信用交易融資融券餘額（上市／上櫃）**：每個交易日盤後約 21:00 前公布當日資料。資料所屬期間與公布日期為同一交易日。

## 實測結果

（待背景歷史抓取完成後更新）

## 缺口與異常

- 上市三大法人（`BFI82U`）與上櫃三大法人（`insti/summary`）官方彙總表僅提供「買賣超金額（元）」，未提供全市場彙總「買賣超股數」。
- 外資淨匯出入、證券劃撥存款餘額、本國銀行外幣存款／放款餘額、融資融券維持率、保險業外幣資產與衍生性商品部位等 6 項因無官方結構化長序列 API 或無官方序列而列為缺口。

---

## 回補結果（第二輪，2026-11-16）

執行 `fetch.py --start 2015-01-01`（沿用 `raw/` 快取）。結果寫入 `series_r3.csv`，共 **37,666 列、14 個 series**。真實請求失敗：**0 筆**。

### 第二輪修正的問題

1. **TWSE 靜默失敗（HTTP 428 限流）**：第一次回補時 TWSE 大量日期沒有寫入快取，程式卻跑完。原因是 `fetch_json_cached` 遇錯直接回傳 `None`、沒有重試，加上 4 個執行緒同時打 TWSE。修正：退避重試（5、10、20、40 秒）、失敗寫入 `fetch_failures.log`、請求間隔 1 秒、併發降為 2。
2. **TPEx 三大法人崩潰**：2017-01-03 的表格有一個空列 `[]`，程式直接讀 `row[0]` 而中止。修正：空列略過；欄位不足的非空列記錄為失敗。
3. **TWSE 2015-01-29 快取缺一天**：該日在限流後重試失敗、之後沒有再補。重跑已補上。

舊版程式另外留下 251 筆 `malformed row skipped: []` 記錄，全部是 TPEx 表尾的空佔位列，不是缺漏。這些記錄已刪除；修正後的程式不再把空列記為失敗。

### 覆蓋範圍

| series | 列數 | 起始 | 結束 |
|---|---:|---|---|
| `twse_insti_foreign_ex_dealer_net_twd` | 2,882 | 2015-01-05 | 2026-11-13 |
| `twse_insti_trust_net_twd` | 2,882 | 2015-01-05 | 2026-11-13 |
| `twse_insti_dealer_net_twd` | 2,882 | 2015-01-05 | 2026-11-13 |
| `twse_insti_total_net_twd` | 2,882 | 2015-01-05 | 2026-11-13 |
| `twse_margin_purchase_balance_lots` | 2,882 | 2015-01-05 | 2026-11-13 |
| `twse_margin_purchase_balance_k_twd` | 2,882 | 2015-01-05 | 2026-11-13 |
| `twse_short_sale_balance_lots` | 2,882 | 2015-01-05 | 2026-11-13 |
| `tpex_insti_trust_net_twd` | 2,396 | 2017-01-03 | 2026-11-13 |
| `tpex_insti_foreign_ex_dealer_net_twd` | 2,145 | 2018-01-15 | 2026-11-13 |
| `tpex_insti_dealer_net_twd` | 2,145 | 2018-01-15 | 2026-11-13 |
| `tpex_insti_total_net_twd` | 2,145 | 2018-01-15 | 2026-11-13 |
| `tpex_margin_purchase_balance_lots` | 2,887 | 2015-01-05 | 2026-11-13 |
| `tpex_margin_purchase_balance_k_twd` | 2,887 | 2015-01-05 | 2026-11-13 |
| `tpex_short_sale_balance_lots` | 2,887 | 2015-01-05 | 2026-11-13 |

### 來源限制（缺口，不是程式漏抓）

- **TPEx 三大法人端點 2015 至 2016 年無資料**：522 個快取檔，全部沒有任何真實列。因此 `tpex_insti_*` 全部從 2017 年起算。
- **TPEx 外資及陸資(不含自營商)、自營商合計、三大法人合計 2018-01-15 才出現**：2017 年的表格只有投信列。所以 `tpex_insti_foreign_ex_dealer_net_twd` 在 2018-01-15 以前沒有值。
- 2015-01-01、01-02 等假日沒有資料，屬正常。

### 抽樣核對（對照來源原始回應）

| series | 日期 | CSV 值 | 來源值 | 結果 |
|---|---|---:|---:|---|
| `twse_insti_total_net_twd` | 2026-11-13 | 45,268,332,497 | 45,268,332,497（買賣差額，合計列） | 一致 |
| `tpex_insti_foreign_ex_dealer_net_twd` | 2020-06-01 | -304,238,800 | -304,238,800（買賣超） | 一致 |
| `twse_margin_purchase_balance_k_twd` | 2025-10-31 | 301,750,958 | 301,750,958（融資金額今日餘額，仟元） | 一致 |

### 與文章說法的口徑對照（待確認，未判定）

- **融資餘額 8,343 億元（文章）**：2026-09-30 上市 `twse_margin_purchase_balance_k_twd` = 622,252,453 仟元（6,222.5 億），上櫃 `tpex_margin_purchase_balance_k_twd` = 215,878,925 仟元（2,158.8 億），兩者合計 8,381.3 億。與 8,343 億相差約 38 億（0.5%），口徑或日期待確認。

### 公布時間

每個交易日盤後公布當日資料（TWSE 約 15:00 至 16:00 三大法人、約 21:00 融資；TPEx 同時段）。
