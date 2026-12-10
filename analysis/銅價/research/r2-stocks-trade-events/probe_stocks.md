# r2 庫存缺口探測結果（#8 COMEX、#10 SHFE / 保稅區）

- 探測腳本：`probe_stocks.py`（實測輸出：`probe_stocks.log`，2026-12-08 08:45 執行）
- 快取：`probe_raw/`（CME 快照 173 份 `wayback_cme_*.xls`、SHFE 逐日 JSON、Wayback 舊格式 JSON）
- 未修改：`fetch.py`、`series_r2.csv`、`report.md`、`events_r2.csv`。
- 注意：`probe_raw/` 內另有 `census_*`、`comtrade_*` 檔案，不是本探測產生，屬於同時進行的進口數量任務，請勿刪除。

## 結論摘要

| 缺口 | 結果 | 可用長度 | 建議 |
|---|---|---|---|
| #8 COMEX 銅庫存 | CME 官網無歷史歸檔；**Wayback 可抓到 173 份快照，解析出 119 個不同 Activity Date** | 連續段僅 2026-06-11 ～ 2026-12-03（108 日）；其餘為零星點（2014–2017、2024、2025） | 用 Wayback 回填 2026 年中起的日資料；2015–2025 大段空白無法補 |
| #10 SHFE 官方庫存 | 官方日明細（逐倉庫）可抓，但**只保留約三個月** | 2026-09-09 ～ 2026-12-07（58 日） | 官方資料僅作近期驗證 |
| #10 SHFE 長歷史（倉單） | **99期货（fx168 API，akshare 同端點）有銅週序列 2005–2026** | 2005-01-14 ～ 2026-12-04，1185 列 | 可作長歷史來源，但屬非官方轉載 |
| #10 保稅區銅庫存 | 無結構化免費 API；SMM 新聞摘要含水位 | 零星週點 | 需逐篇定位，難以自動化 |

## #8 COMEX（CME Group）

**有效來源：**
- CME 現行檔 `https://www.cmegroup.com/delivery_reports/Copper_Stocks.xls`：HTTP 200，18432 bytes。解析：Activity Date=2026-12-04，Registered=453,769、Eligible=378,902、Total=832,671（short tons）。
- Wayback CDX：`https://web.archive.org/cdx/search/cdx?url=cmegroup.com/delivery_reports/Copper_Stocks.xls&output=json&collapse=timestamp:8` 回 HTTP 200，共 173 筆（每日一筆）。逐一以 `web.archive.org/web/{ts}id_/...` 下載，**173/173 成功、0 失敗**。
  - 解析後 119 個不同 Activity Date（多個快照可能對應同一交易日），範圍 2014-07-02 ～ 2026-12-03。
  - 各年日期數：2014:1、2015:1、2016:2、2017:4、2024:1、2025:2（2025-07-11、2025-12-23）、2026:108（2026-06-11 起）。
  - 解析失敗 9 筆，全為 2012 年舊格式（標籤 `Total Registered (warranted)` 不存在），不影響後段。
  - 最新 3 筆（Wayback 快照，Registered / Eligible / Total）：
    - 2026-11-25：456,434 / 350,364 / 806,798
    - 2026-11-27：457,318 / 350,546 / 807,864
    - 2026-12-03：454,243 / 366,754 / 820,997
- 這個序列是**有缺口的**：2018–2023 無任何快照，2026-06 以前除零星點外也無資料。Wayback 是目前唯一免費能取得歷史的途徑。

**不可用／無歷史的嘗試（實測）：**
- `Copper_Stocks.xls?date=20250102`：HTTP 200 但位元組與現行檔完全相同（參數被忽略）。
- `Copper_Stocks_20250102.xls`、`Copper_Stocks_2025.xls`、`copper_stocks_archive.xls`、`copper_stocks.xls`：HTTP 403（AccessDenied）。
- `clearing/metals/copper-stocks.html`：HTTP 404。
- `market-data/datamine-historical-data/`：HTTP 200，但頁面中無銅庫存檔案。
- Wayback CDX 的 `Copper_Stocks.xls*`（萬用字元）：第一次回 HTTP 503（暫時離線），之後以非萬用字元查詢正常。
- Westmetall `markdaten.php?action=table&field=COMEX_Cu_stock`：HTTP 200，但內容是 LME 頁面，無 COMEX 數據。
- metalcharts.org：`/api/comex/copper/inventory` HTTP 403；`/comex/inventory` 與 `/copper-historical-data` 頁面 HTTP 200，但僅顯示即時或付費說明（搜尋摘要稱 COMEX 庫存需 Pro，未實測付費內容）。
- thevaultreport.com：HTTP 200，只有最新值（頁面：2026-12-04 Registered 453.8K，與 CME 一致）；無歷史下載。
- TrendForce datatrack：HTTP 200，圖表頁，未找到可下載序列。
- Nasdaq Data Link CFTC、MacroMicro：HTTP 403。

## #10 SHFE（上期所官網）

**官方網站結構（由 `https://www.shfe.com.cn/images/api.js` 與頁面 JS 找到）：**
- 日庫存清單：`/data/tradedata/future/dailydata/stock_data_list.dat` → HTTP 200，59 個日期，2026-09-08 ～ 2026-12-07。
- **逐倉庫日明細（有效）**：`/data/tradedata/future/dailydata/stock_cu_{YYYYMMDD}.dat?params=1`（JSON，`StockOutData` 陣列，欄位含 `WRTWEIGHT` 倉單、`CRGWEIGHT`）。
  - 58 個日期 HTTP 200（20260908 為 404），範圍 2026-09-09 ～ 2026-12-07。
  - 最新 3 個交易日（倉單合計 = Σ WRTWEIGHT）：
    - 2026-12-03：2,025 噸（81 列）
    - 2026-12-04：2,025 噸（81 列）
    - 2026-12-07：2,125 噸（85 列）
  - 與東方財富 `ON_WARRANT_NUM` 逐日比對（58 個重疊日）：差值範圍 −86 ～ +45，只有 2 日完全相等。**口徑不完全一致，不能直接取代東方財富。**
- `dailystock_{date}/ZH/all.html`：2026-09-15、2026-11-25、2026-12-07 為 HTTP 200（約 14 萬 bytes，含銅）；2025-07-18、2020-01-03、2015-01-05 為 404。歷史深度同樣只到約三個月。

**已確認不存在（HTTP 404）的路徑：**
- `weeklydata/{date}weeklystock.dat`：2026-08-01 ～ 12-07 每日掃描 129 次，全 404。
- `weeklydata/{date}weeklystock.html`、`stockdata/weeklystock_{date}/ZH/cu.html`：2015-01-02 起每個週五（623 個）全 404。
- `dailydata/{date}dailystock.dat`（舊格式）：2026-12-07 等 404。
- `stock_cu_f_{date}.dat`、`stock_cu_{date}.dat` 於 2026-06-01、2025-01-02、2015-01-05：404。

**Wayback（SHFE 舊格式）：**
- CDX（prefix `shfe.com.cn/data/tradedata/future/dailydata/`）：73 筆，只有一筆庫存檔 `20250718dailystock.dat`（快照時間 2026-05-04）。
- 解析：`o_tradingday=20250718`，cu 倉庫列數 38，`WRTWGHTS` 合計 **152,956**。
- 與 99期货同日數值 38,239 相差恰為 4 倍，**原因未明**，因此不採用此快照。
- 其他 SHFE 庫存路徑在 Wayback 無快照（stockdata 前綴僅 `dailystock_20261125/ZH/all.html` 一筆）。

**99期货（fx168 API）— 本次最重要的發現：**
- 端點：`https://centerapi.fx168api.com/app/qh/api/stock/trend`，需要 `_pcc` 標頭（由 `https://centerapi.fx168api.com/app/common/v.js` 回應標頭取得，HTTP 200）。產品清單來自 `https://www.99qh.com/data/stockIn` 的 `__NEXT_DATA__`。這和 akshare `futures_inventory_99` 相同。
- 銅：`productId=1`，name=铜，code=cu，交易所=上海期货交易所。
- 參數 `type=1`、`startDate=""`、`pageSize=5000` → HTTP 200，**1185 列**，範圍 **2005-01-14 ～ 2026-12-04**（多為週五，部分週別有更密集資料；2024 年有 121 列）。`type=2` 回傳空。
- 各年列數（2015 起）：2015:58、2016:50、2017:51、2018:51、2019:51、2020:52、2021:52、2022:47、2023:49、2024:121、2025:52、2026:46。
- 最新 3 筆（日期、價格、庫存）：
  - 2026-11-20：92,400、6,053
  - 2026-11-27：93,660、2,044
  - 2026-12-04：91,540、2,020
- **與東方財富 ON_WARRANT_NUM 比對：重疊 14 個週五（2026-09-04 ～ 12-04），全部完全相等。** 因此這個「庫存」欄位在 2026 年可視為 SHFE 註冊倉單（ON_WARRANT_NUM）。
- 限制：2005–2025 的口徑未與官方核對；2025-07-18 的 38,239 與上述舊快照 152,956 衝突，未解決。端點屬非官方轉載，使用條款未確認。

**東方財富 RPT_FUTU_STOCKDATA（其他品種與歷史）：**
- 全報表 4825 列，79 個代號；每個代號都是**滾動 65 個交易日視窗**（`CU`：2026-08-31 ～ 2026-12-07）。無更長歷史。
- `SECURITY_CODE="HG"`（COMEX）：返回數據為空。
- `RPT_FUTU_STOCKDATA_HIS`、`RPT_FUTU_WAREHOUSE`、`RPT_FUTU_WARRANT`、`RPT_FUTU_STOCK`、`RPT_FUTU_SHFESTOCK`：報表配置不存在。

**保稅區銅庫存：**
- 無結構化免費 API。99期货 stockIn 頁面中無「保税」字樣。
- SMM（news.metal.com）文章 JSON-LD 的 `description` 含國內保稅區總庫存水位，例如：「2026-02-25 起上升 19,500 mt，至 2026-03-04 為 320,100 mt」（文章 101767657）。
- 缺點：需逐篇定位週報文章，沒有列表 API；上海/廣東分項未實測；2015 起的覆蓋未驗證；SMM 完整資料庫需訂閱（搜尋摘要）。
- 結論：只能取得零星週點，**無法自動化成長序列**。

**其他 SHFE/中文站（HTTP 探測）：**
- 100ppi、99qh、smm.cn、mysteel.com、metal.com、sge.com.cn/sjzx/mrhq：首頁 HTTP 200，但未找到庫存數據頁。
- `smm.cn/cu/stock`、`smm.cn/copper/stock`：404；`mysteel.com/market/copper-stock`：404。
- `hq.sinajs.cn`：403；`futures.sina.com.cn`：DNS 失敗。
- 東方財富 `data.eastmoney.com/qihuo/`、`quote.eastmoney.com/qihuo/`：404。

## 對 series_r2.csv 的建議（未修改，僅供協調者決定）

1. **#8 COMEX**：可新增 Wayback 回填（CDX 列表 → `web/{ts}id_/` 下載 → 解析），涵蓋 2026-06 起的日資料與 2014–2017、2024、2025 的零星點，並保留 CME 現行檔每日累積。注意**無法填補 2018–2023 與 2025-12 至 2026-06 的缺口**，報告中須標示覆蓋範圍。
2. **#10 SHFE 長歷史**：可把 99期货週序列（2005–2026）作為「SHFE 銅註冊倉單（第三方轉載）」，並以官方 `stock_cu` 日明細做近期驗證（差值 −86 ～ +45，需在報告中說明）。
3. **保稅區**：目前無法自動化，建議保留為人工補充或 SMM 訂閱後再處理。

## 未完成或待確認

- 99期货 2005–2025 的口徑、以及 2024 年 121 列的異常密度，未核對。
- SMM 保稅區分項（上海/廣東）未實測。
- metalcharts 付費內容、99期货與 fx168 的使用條款未確認。
- 未修改任何既有 r2 檔案。
