# r1：CBOE 波動率、期限結構、偏度、離散度與相關性數列（實測報告）

抓取日：2026-12-08（本機執行）。本報告只記錄事實，不做分析結論。

## 指標可行性

| 指標 | 判定 | 來源機構與網址 | 取得方式 | 頻率 | 最新已公布期間與數值 | 抓不到或只能部分抓的原因 |
|---|---|---|---|---|---|---|
| 1. VIXEQ / VIX 比值 | 可抓 | Cboe：`https://cdn-api.cboe.com/api/global/delayed_quotes/charts/historical/_VIXEQ.json`、`_VIX.json` | CBOE CDN JSON，兩數列相除（衍生） | 日 | 2026-12-07：`cboe_vixeq_vix_ratio` = 2.0529（VIXEQ 47.75 / VIX 23.26） | 無。CBOE 直接提供 VIXEQ，不需 COR1M 替代。COR1M 也已一併抓取為 `cboe_cor1m`。 |
| 2. DSPX 官方離散度指數 | 可抓 | Cboe：`https://cdn-api.cboe.com/api/global/delayed_quotes/charts/historical/_DSPX.json` | CBOE CDN JSON（第一優先，本次即成功，未用 Yahoo 備援） | 日 | 2026-12-07：41.68 | 無。 |
| 3. 30 天基準 VIX | 可抓 | Cboe：`https://cdn-api.cboe.com/api/global/delayed_quotes/charts/historical/_VIX.json` | CBOE CDN JSON | 日 | 2026-12-07：23.26 | 無。 |
| 4. VVIX | 可抓 | Cboe：`https://cdn-api.cboe.com/api/global/delayed_quotes/charts/historical/_VVIX.json` | CBOE CDN JSON | 日 | 2026-12-07：105.57 | 無。 |
| 5. VIX / VIX3M 倒掛比率 | 可抓 | Cboe：`_VIX.json`、`_VIX3M.json` | CBOE CDN JSON，兩數列相除（衍生） | 日 | 2026-12-07：`cboe_vix_vix3m_ratio` = 0.9773（VIX 23.26 / VIX3M 23.80） | 無。VIX3M 即舊稱 VXV。 |
| 6. VIX9D / VIX 短端爆發斜率 | 可抓 | Cboe：`_VIX9D.json`、`_VIX.json` | CBOE CDN JSON，兩數列相除（衍生） | 日 | 2026-12-07：`cboe_vix9d_vix_ratio` = 1.0911（VIX9D 25.38 / VIX 23.26） | 無。 |
| 7. CBOE SKEW 偏度指數 | 可抓 | Cboe：`https://cdn-api.cboe.com/api/global/delayed_quotes/charts/historical/_SKEW.json` | CBOE CDN JSON | 日 | 2026-12-07：146.93 | 無。 |

補充（任務 prompt 列出的數列，不在上表 7 項內）：VIX9D、VIX3M、COR1M、VIXEQ 皆為 CBOE CDN JSON 可抓，最新列同為 2026-12-07（數值見 `## 實測結果`）。

## 資料來源

**抓取端點與實測**

- CBOE CDN 歷史 JSON 的正確主機是 `cdn-api.cboe.com`，路徑為 `/api/global/delayed_quotes/charts/historical/_{SYMBOL}.json`。
- `cdn.cboe.com` 同路徑會回 HTTP 307，轉址到 `cdn-api.cboe.com`（已實測）。
- 以 curl 預設 User-Agent 請求 `cdn-api.cboe.com` 會回 HTTP 403（Cloudflare "Attention Required" 頁）。
- 加上瀏覽器 User-Agent 與 `Referer: https://www.cboe.com/` 後回 HTTP 200，8 個 symbol 全部成功。`fetch.py` 採用此做法。
- 本次抓取的 8 個 CBOE 端點皆回 200，未使用備援。

**逐數列來源**

| series | CBOE symbol | URL | 取得方式 |
|---|---|---|---|
| cboe_vix | VIX | https://cdn-api.cboe.com/api/global/delayed_quotes/charts/historical/_VIX.json | CBOE CDN JSON |
| cboe_vix9d | VIX9D | .../_VIX9D.json | CBOE CDN JSON |
| cboe_vix3m | VIX3M | .../_VIX3M.json | CBOE CDN JSON |
| cboe_vvix | VVIX | .../_VVIX.json | CBOE CDN JSON |
| cboe_skew | SKEW | .../_SKEW.json | CBOE CDN JSON |
| cboe_dspx | DSPX | .../_DSPX.json | CBOE CDN JSON（備援 Yahoo `^DSPX`，本次未用） |
| cboe_cor1m | COR1M | .../_COR1M.json | CBOE CDN JSON |
| cboe_vixeq | VIXEQ | .../_VIXEQ.json | CBOE CDN JSON（備援 Yahoo `^VIXEQ`，本次未用） |
| cboe_vix_vix3m_ratio | — | 由 cboe_vix / cboe_vix3m 計算 | 衍生 |
| cboe_vix9d_vix_ratio | — | 由 cboe_vix9d / cboe_vix 計算 | 衍生 |
| cboe_vixeq_vix_ratio | — | 由 cboe_vixeq / cboe_vix 計算 | 衍生 |

**本專案既有資料盤點（`C:/code/2025-12-05-MacroMicro-Data/data/`）**

- 已存在（`series_cboe_<SYM>.pkl`）：VIX、VIX9D、VIX3M、VVIX、SKEW、COR1M（另有 VIX1D、VIX6M 等，與本任務無關）。
- 這些 pkl 的最後日期皆為 **2026-11-18**，檔案修改時間為 2026-11-19。它們比本次抓取落後約 3 週，不能作為最新資料來源。
- **不存在**：DSPX、VIXEQ（本專案沒有這兩個 pkl）。
- 本專案的 `get_cboe_index.py` 使用 `https://cdn.cboe.com/...`，沒有加瀏覽器 User-Agent。依上面的 curl 實測，這個主機會回 307，轉址後的主機會回 403；本次未直接執行該腳本驗證。本任務的 `fetch.py` 不依賴它。
- 本任務的 `fetch.py` 獨立抓取，未讀取或修改 `data/` 與根目錄的 `get_*.py`。

**試過但未採用的來源**

- Yahoo Finance Chart API `range=max&interval=1d`：對 `^VIX` 等回傳的是**月頻**（每月 1 日一筆），不可用於日頻比對，因此只用 `range=5y&interval=1d` 做核對。
- Yahoo `^COR1M`：僅回 1 根 bar，無歷史，不可用。COR1M 的核對改用本專案既有 pkl。
- `fetch.py` 內建的備援來源（Yahoo `^DSPX`、`^VIXEQ`）只在 CBOE 請求失敗時才會啟用。本次 CBOE 皆成功，備援未被執行。`raw/` 內的 `yahoo_check_*` 檔案是另外的核對腳本抓的，不是 `fetch.py` 的輸出。

## 欄位與單位

| series | 中文名 | 單位 | 來源原始名稱 | 口徑 |
|---|---|---|---|---|
| cboe_vix | 30天基準 VIX | index_pts | VIX | CBOE 30 天波動率指數收盤價（JSON `close`） |
| cboe_vix9d | 9天超短端 VIX9D | index_pts | VIX9D | 同上，9 天期 |
| cboe_vix3m | 3個月 VIX3M（舊稱 VXV） | index_pts | VIX3M | 同上，3 個月期 |
| cboe_vvix | VVIX | index_pts | VVIX | VIX 期權的隱含波動率指數 |
| cboe_skew | CBOE SKEW 偏度指數 | index_pts | SKEW | CBOE SKEW 指數 |
| cboe_dspx | DSPX 官方離散度指數 | index_pts | DSPX | Cboe S&P 500 Dispersion Index（名稱取自 Yahoo meta 的 longName，該欄位被截斷，全名以此推定） |
| cboe_cor1m | COR1M 1個月隱含相關性指數 | index_pts | COR1M | CBOE 1 個月隱含相關性指數 |
| cboe_vixeq | VIXEQ 個股波動率指數 | index_pts | VIXEQ | CBOE S&P 500 Constituent Volatility Index（JSON `longName`） |
| cboe_vix_vix3m_ratio | VIX / VIX3M | ratio | 衍生 | 同交易日 cboe_vix ÷ cboe_vix3m，小數 4 位 |
| cboe_vix9d_vix_ratio | VIX9D / VIX | ratio | 衍生 | 同交易日 cboe_vix9d ÷ cboe_vix，小數 4 位 |
| cboe_vixeq_vix_ratio | VIXEQ / VIX | ratio | 衍生 | 同交易日 cboe_vixeq ÷ cboe_vix，小數 4 位 |

- 基礎數列的值保留來源精度（來源 JSON 為 6 位小數字串，寫出時去除尾端 0）。
- 衍生比率只在同一交易日兩個數列皆有值且分母 > 0 時計算。
- 所有數列的 `close` 皆使用收盤價。來源 JSON 的 `null` 或空字串不填值。

## 公布時間

- 來源 JSON 頂層有 `timestamp` 欄位（本次為 `2026-12-08 14:08:32`～`14:09:07`）。來源文件未載明時區，本報告不假設其含義。
- 來源文件本身未載明各指數的公布時間與延遲。本次沒有另行測量延遲，不在此寫出「通常幾點公布」之類的說法。
- 本次抓取時，每個數列的最新列都是 **2026-12-07**（週一），沒有 2026-12-08 的資料。資料所屬期間（交易日）與抓取時間的差距，以後每次重跑時再以 `series_r1.csv` 的最新列與 raw 的 `timestamp` 比對即可。
- 衍生比率沒有獨立的公布時間，其時間對齊依賴兩個基礎數列的同日期列。

## 實測結果

**CSV 概況**

- `series_r1.csv`：共 **55,124 列**，欄位 `date,series,value,unit`。
- 主鍵 `(date, series)` 重複數：**0**。依 `series`、再依 `date` 升冪排序（已驗證）。
- `series_catalog.csv`：11 列（8 個基礎數列 + 3 個衍生數列）。

| series | 列數 | 起訖日 |
|---|---|---|
| cboe_cor1m | 5,265 | 2006-01-03 ～ 2026-12-07 |
| cboe_dspx | 3,136 | 2014-06-19 ～ 2026-12-07 |
| cboe_skew | 9,285 | 1990-01-02 ～ 2026-12-07 |
| cboe_vix | 9,332 | 1990-01-02 ～ 2026-12-07 |
| cboe_vix3m | 4,331 | 2009-09-18 ～ 2026-12-07 |
| cboe_vix9d | 4,005 | 2011-01-04 ～ 2026-12-07 |
| cboe_vixeq | 3,136 | 2014-06-19 ～ 2026-12-07 |
| cboe_vvix | 5,162 | 2006-03-06 ～ 2026-12-07 |
| cboe_vix_vix3m_ratio | 4,331 | 2009-09-18 ～ 2026-12-07 |
| cboe_vix9d_vix_ratio | 4,005 | 2011-01-04 ～ 2026-12-07 |
| cboe_vixeq_vix_ratio | 3,136 | 2014-06-19 ～ 2026-12-07 |

**每個數列最新 3 筆**（`date`：值）

- cboe_vix：2026-12-03：18.46、2026-12-04：21.67、2026-12-07：23.26
- cboe_vix9d：2026-12-03：17.99、2026-12-04：22.55、2026-12-07：25.38
- cboe_vix3m：2026-12-03：20.31、2026-12-04：22.54、2026-12-07：23.8
- cboe_vvix：2026-12-03：88.18、2026-12-04：101.44、2026-12-07：105.57
- cboe_skew：2026-12-03：155.07、2026-12-04：152.23、2026-12-07：146.93
- cboe_dspx：2026-12-03：39.01、2026-12-04：40.19、2026-12-07：41.68
- cboe_cor1m：2026-12-03：11.36、2026-12-04：15、2026-12-07：18.4
- cboe_vixeq：2026-12-03：43.14、2026-12-04：45.71、2026-12-07：47.75
- cboe_vix_vix3m_ratio：2026-12-03：0.9089、2026-12-04：0.9614、2026-12-07：0.9773
- cboe_vix9d_vix_ratio：2026-12-03：0.9745、2026-12-04：1.0406、2026-12-07：1.0911
- cboe_vixeq_vix_ratio：2026-12-03：2.3369、2026-12-04：2.1094、2026-12-07：2.0529

**隨機抽樣核對（每個數列 3 筆，各自以固定亂數種子抽樣）**

核對對象：Yahoo Finance 日頻 5 年 bar（`range=5y&interval=1d`，原始回應存於 `raw/yahoo_check_*_5y_1d.json`），以及本專案既有 pkl（`data/series_cboe_*.pkl`，快照至 2026-11-18）。

| series | 抽樣日期（CSV 值 vs 核對值） | 核對來源 |
|---|---|---|
| cboe_vix | 2026-02-10：17.79 vs 17.790001；2023-04-20：17.17 vs 17.17；2022-03-11：30.75 vs 30.75 | Yahoo ^VIX |
| cboe_vix9d | 2026-04-24：16.71 vs 16.709999；2024-11-27：10.75 vs 10.75；2024-07-10：12 vs 12 | Yahoo ^VIX9D |
| cboe_vix3m | 2022-11-21：24.72 vs 24.719999；2025-08-06：19.47 vs 19.469999；2023-11-03：17.22 vs 17.219999 | Yahoo ^VIX3M |
| cboe_vvix | 2026-11-03：107.4 vs 107.400002；2026-03-04：106.94 vs 106.940002；2026-03-31：116.05 vs 116.050003 | Yahoo ^VVIX |
| cboe_skew | 2024-03-13：144.17 vs 144.169998；2026-09-29：144.58 vs 144.580002；2025-08-28：152.5 vs 152.500000 | Yahoo ^SKEW |
| cboe_dspx | 2026-03-30：33.56 vs 33.560001；2026-09-04：32.73 vs 32.730000；2026-04-17：36.62 vs 36.619999 | Yahoo ^DSPX |
| cboe_vixeq | 2025-08-18：33.01 vs 33.009998；2026-02-03：41.22 vs 41.220001；2026-09-25：38.46 vs 38.459999 | Yahoo ^VIXEQ |
| cboe_cor1m | 2008-04-14：38 vs 38.0；2013-10-31：41.52 vs 41.52；2008-12-15：68.86 vs 68.86 | 本專案 pkl（Yahoo 無此數列） |

- 另外，VIX、VIX9D、VIX3M、VVIX、SKEW、COR1M 與本專案既有 pkl 在**所有重疊日期**逐日比對，差距皆在 0.006 以內的筆數為全部（mismatch 數皆為 0）。pkl 為兩位小數，容差 0.006 即視為相同。
- 最新三列（12-03、12-04、12-07）中，VIX、VIX9D、VIX3M、VVIX、SKEW 與 Yahoo 一致。DSPX 12-07 的 41.68 與 Yahoo `regularMarketPrice` 相同；VIXEQ 12-07 的 47.75 也與 Yahoo `regularMarketPrice` 相同。
- 衍生比率沒有外部來源，未做抽樣核對。它們的基礎數列已逐一核對。

## 缺口與異常

**CBOE 原始資料**

- 8 個 CBOE JSON 的 `close` 為 `null` 或空字串的筆數：**0**。沒有需要留空的日期。
- 本次抓到的各數列起點由來源決定。CBOE 沒有提供更早的歷史，因此沒有缺的期間。DSPX、VIXEQ 起於 2014-06-19；VIX3M 起於 2009-09-18；VIX9D 起於 2011-01-04；COR1M 起於 2006-01-03；VVIX 起於 2006-03-06。
- 沒有發現單位變更。所有數列都是 `index_pts`。口徑變更的日期來源沒有標示，本報告無法列出。

**與 Yahoo 核對時的不一致（已記錄，未修改 CSV）**

依任務規定，不因核對結果修改數值。以下為不一致的日期：

- cboe_vix，5 年內重疊 1,257 個日期中 5 個不一致（|差| > 0.006）：
  - 2026-02-06：CSV 17.76，Yahoo 20.37
  - 2026-11-27：CSV 23.76，Yahoo 23.81
  - 2026-11-30：CSV 21.85，Yahoo 21.96
  - 2026-12-01：CSV 19.08，Yahoo 19.26
  - 2026-12-02：CSV 18.21，Yahoo 18.38
- cboe_skew，5 年內重疊 1,217 個日期中 6 個不一致：
  - 2023-11-30、12-01、12-04、12-05、12-06：Yahoo 這 5 天皆為 144.54（同一值，疑似 Yahoo 資料停滯），CSV 分別為 140.91、138.04、136.04、134.76、132.5
  - 2025-12-24：CSV 161.3，Yahoo 160.53
- cboe_dspx，5 年內重疊 638 個日期中 1 個不一致：2024-05-22，CSV 26.05，Yahoo 26.72。
- cboe_vix9d、cboe_vix3m、cboe_vvix、cboe_vixeq 在 5 年內所有重疊日期皆一致。
- 上述不一致的原因無法從本次資料判定：可能是 Yahoo 的資料問題，也可能是 CBOE CDN 的修訂。兩者都沒有明確說明。後續若要查明，需要另一個獨立來源。

**其他**

- COR1M 無 Yahoo 歷史，本次只能以本專案既有 pkl 核對（pkl 最後日期為 2026-11-18，2026-11-18 之後的 COR1M 只有 CBOE 來源）。
- 本次未另外比對美國交易日曆，因此沒有檢查交易日缺口。來源 JSON 的列數與 null 筆數如上。
- `raw/` 內另有 `yahoo_check_*` 檔案，是核對用的 Yahoo 原始回應，不是 `fetch.py` 的輸出。

## 重跑與可重現性

- `fetch.py` 以 `raw/` 快取重跑一次，`series_r1.csv` 與 `series_catalog.csv` 的 SHA-256 與第一次執行完全一致。
- 第一次執行是完整抓取（約 8 次 CBOE 請求，每次間隔 0.5 秒）。執行 `--refresh` 會忽略快取重新請求，未在本次執行。
- `--start YYYY-MM-DD` 會只處理該日期之後的來源列，既有 CSV 的列不會被刪除。本次未另行測試 `--start`。
