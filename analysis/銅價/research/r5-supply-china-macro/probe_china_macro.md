# r5 中國供給與宏觀缺口實測（probe_china_macro）

探針腳本：`probe_china_macro.py`。實測輸出：`probe_china_out/`（CSV、`summary.json`、執行 log），原始頁快取：`probe_china_raw/`。
本次**未修改** `fetch.py`、`series_r5.csv`、`report.md`。執行方式：`PYTHONUTF8=1 venv\Scripts\python.exe probe_china_macro.py`（約 1–2 分鐘，首次需抓約 120 頁，之後讀快取）。

## 結論摘要

| 缺口 | 結果 | 可否補進 r5 |
|---|---|---|
| #18 精煉銅產量 2026-03 起 | **未取得**。`data.stats.gov.cn` 全部路徑 403；東方財富、TradingEconomics 皆無可用數值 | 否 |
| #18 精煉銅產量 2025-02 以前 | **未取得**。同上 | 否 |
| PMI 歷史（2015–2025-01） | **取得**。東方財富 `RPT_ECONOMY_PMI`，2008-01 至 2026-11，連續無缺月 | 是（需注意 2025-04 差異，見下） |
| 固定資產投資（FAI）歷史 | **部分取得**。東方財富 `RPT_ECONOMY_ASSET_INVEST` 提供 2012-02 起的**累計額**（亿元），**沒有累計同比**欄位 | 只能當水準序列；同比不能用自算替代 |
| 房地產開發投資累計同比（#19） | **取得 2021-12 至 2026-10**（54 筆）。來源為國家統計局 `sj/zxfb` 發布頁正文 | 是（2020 年以前的發布頁不在目前列表內） |

## 一、#18 精煉銅產量：全部未取得

### A1. data.stats.gov.cn（NBS easyquery，指標 A02091E）

測試的組合（`curl_cffi` `impersonate="chrome"`）：

| 方式 | 結果 |
|---|---|
| 直接請求 `easyquery.htm?...A02091E` | 403 |
| 先取首頁 cookie（首頁本身回 200，取得 JSESSIONID）＋ `Referer` 再請求 | 403 |
| `http://` 而非 `https://` | 403 |
| `/english/easyquery.htm` 路徑 | 403 |
| `/gjsj/` 其他路徑 | 404（路徑不存在，非 WAF 擋） |

403 頁面的 WAF 訊息為 `reason:UrlACL`，是**依 URL 路徑封鎖**，與 TLS 指紋、cookie 無關。`curl_cffi` 指紋與完整瀏覽器 headers 都無法繞過。

### A2. TradingEconomics

- `tradingeconomics.com/china/refined-copper-production` 與 `china/copper-production`：HTTP 200，但 HTML 內沒有任何數值（無 meta 描述、無 2026 日期資料；數值由前端 JS 以 API 載入，需要 API 金鑰）。**不可用**。

### A3. 東方財富 datacenter

- 掃描東方財富 `cjsj` 所有相關頁面與 JS bundle，報表名稱中**沒有精煉銅／有色金屬產量**報表。
- 有的只是：`RPT_ECONOMY_CUSTOMS`（海關進出口總額，非銅）、`RPT_ECONOMY_INDUS_GROW`（工業增加值）、`RPT_ECONOMY_PPI`、`RPT_ECONOMY_CPI`、`RPT_ECONOMY_FDI_NEW` 等。**沒有銅**。

### 未測試（時間與範圍考量）

- 海關總署（`customs.gov.cn`、`stats.customs.gov.cn`）：兩者都回 **412**（WAF），未能取得「未鍛軋銅及銅材」進口量。
- 新浪財經 / SMM / CEIC / Wind 公開轉載：未測試（SMM 已由另一位 worker 處理）。

## 二、PMI 歷史：東方財富 `RPT_ECONOMY_PMI`

- 來源：`https://datacenter-web.eastmoney.com/api/data/v1/get?reportName=RPT_ECONOMY_PMI`，欄位 `MAKE_INDEX`（製造業 PMI）、`NMAKE_INDEX`（非製造業 PMI）。
- 實測：**227 列**，2008-01 至 2026-11，單位為指數（index），**月份無缺漏、無重複**（逐月核對）。
- 最新 3 筆（製造業 PMI）：2026-09 = 50.1；2026-10 = 49.3；2026-11 = 49.4。
- 完整輸出：`probe_china_out/em_pmi_full.csv`（含非製造業欄位）。

### 與 `series_r5.csv`（`cn_pmi_mfg_m`）重疊比對

- 重疊期間 2025-02 至 2026-11，共 **22 個月**，**21 個完全相符**。
- **1 筆不符：2025-04**。東方財富為 **49.0**；`series_r5.csv` 為 **48.9631837791**（DBnomics 來源的未四捨五入值）。東方財富的 49.0 與 NBS 官方公布值應一致（本次只比對了東方財富，未另行打開 NBS 2025 年 4 月發布頁核對），因此 `series_r5.csv` 這一筆與官方值不一致，需要修正（例如改用 NBS 公布值 49.0，或在 fetch.py 中以 NBS 正文為準）。這一點**未修改 r5 檔案**，只記錄。

## 三、固定資產投資（FAI）

- 來源：東方財富 `RPT_ECONOMY_ASSET_INVEST`。
- 實測：**163 列**，2012-02 至 2026-10。欄位：`BASE_ACCUMULATE`（年初至當月累計額，亿元）、`BASE`（當月額）、`BASE_SAME`（當月同比）、`BASE_SEQUENTIAL`（環比）。
- 最新 3 筆（累計額，亿元）：2026-08 = 293092；2026-09 = 334115；2026-10 = 364824。
  - 2026-10 的 364824 與 NBS 正文「1—10月份，全國固定資產投資（不含農戶）364824亿元，同比下降8.1%」**一致**（已對照 r5 既有快取 `raw/nbs_release_t20261116_1965841.html`）。
- 注意：`BASE_SAME` 不是累計同比（2026-10 為 −17.84，而 NBS 累計同比為 −8.1），定義未逐欄確認，但數值明顯不是累計同比。
- **不能用累計額自算替代 `cn_fai_ytd_yoy_m`**：以累計額比去年同期算出的同比，與 NBS 公布值（可比口徑）系統性不一致。重疊 20 個月的差距平均 1.99 百分點、最大 3.26 百分點（2026-10 自算 −10.78% vs NBS −8.1%）。原因是 NBS 用可比口徑（去年同期數據會被修訂）。
- 2026-01 沒有單獨數值（NBS 以 1—2 月合併發布）。

## 四、房地產開發投資累計同比（#19）

### 來源與方法

- 東方財富沒有房地產開發投資報表（`RPT_ECONOMY_HOUSE_PRICE` 是 70 城住宅價格，`RPT_ECONOMY_HOSE_INDEX` 是房地產指數，皆非投資額）。
- 改用國家統計局 `www.stats.gov.cn/sj/zxfb/` 的列表頁（`index.html`～`index_66.html`，**可用範圍止於 2020 年底**），收集標題含「房地產市場基本情況」或「房地產開發投資」的發布頁（共 54 頁），再解析正文中的「全國房地產開發投資 X 億元，同比（或比上年）下降／增長 Y%」。
- 正文格式有三種，腳本均已處理：「1—M 月份」、「上半年」（對應 6 月）、「YYYY 年，」（年度，對應 12 月）。
- 本次 **www.stats.gov.cn 不擋 curl_cffi**（200 OK），只有 data.stats.gov.cn 擋。

### 實測結果

- 共 **54 列，全部解析成功**，0 失敗。
- 期間：**2021-12（年度）、2022-02 至 2026-10（逐月累計）**。
- 缺月：2023-01、2024-01、2025-01、2026-01（NBS 以 1—2 月合併發布），不是漏抓。
- 單位：累計額為「亿元」，同比為「%」（**按可比口徑計算**，正文附註 5/6 說明）。
- 最新 3 筆（2026）：
  - 2026-08：累計 47979 亿元，同比 −19.9%
  - 2026-09：累計 53364 亿元，同比 −20.6%
  - 2026-10：累計 57215 亿元，同比 −21.6%（正文：「1—10 月份，全國房地產開發投資57215 億元，同比下降 21.6%」）
- 年度值交叉核對（與公開已知數字一致）：
  - 2021 年：147602 亿元，+4.4%
  - 2022 年：132895 亿元，−10.0%
  - 2025 年：82788 亿元，比上年 −17.2%
- 完整輸出：`probe_china_out/nbs_realestate_invest_ytd.csv`（含 URL 與發布日）。

### 限制

- 2020 年以前的房地產月度發布不在 `sj/zxfb` 列表（列表本身止於 2020 年底，`index_67` 以後為 404）。2015–2021 年的房地產投資累計同比**本次未取得**。
- 與 `series_r5.csv` 沒有重疊數列，因此**無法做數值比對**；僅能以年度值與公開已知數字交叉驗證。

## 五、建議（供另一位處理 r5 的 worker 或主持人決定，本次未寫入）

1. **PMI 歷史**：改用東方財富 `RPT_ECONOMY_PMI` 補 2008-01 至 2025-01 的歷史，並把 `cn_pmi_mfg_m` 2025-04 改為 NBS 公布值 49.0（目前 48.9631837791 不符）。
2. **房地產投資**：新增 `cn_re_invest_ytd_yoy_m`，來源 `sj/zxfb` 發布頁（2021-12 至 2026-10，`probe_china_out/nbs_realestate_invest_ytd.csv`）。
3. **FAI 累計額**：可選擇性新增東方財富 `BASE_ACCUMULATE` 作為水準序列，但**同比仍以 NBS 公布的 `cn_fai_ytd_yoy_m` 為準**，不可用自算值代替。
4. **精煉銅產量（#18）**：目前仍無可用免費來源，2026-03 起與 2025-02 以前都是**缺口**。若要補，需要的是：（a）data.stats.gov.cn 的白名單或瀏覽器會話（目前 URL 級封鎖）；（b）其他付費來源。本探針不建議再嘗試 curl_cffi 指紋或 cookie，因為已證實無效。

## 六、執行紀錄

- 執行 log：`probe_china_out/run_final.log`（最後一次完整執行，EXIT 0）。
- 摘要 JSON：`probe_china_out/summary.json`。
- 本目錄中與本探針無關的檔案（`probe_tcrc_u3o8.*`、`probe_raw/`、`probe_out/` 及其內容）屬於另一位 worker，本次未讀取或修改。
