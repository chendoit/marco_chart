# r1：銅價、期限結構與跨資產公開數列 — 取得報告

抓取日：2026-12-07。產出：`series_r1.csv`（30,583 列）、`series_catalog.csv`（14 個數列）、`fetch.py`（可重跑、增量）。原始回應快取在 `raw/`。

## 指標可行性

| 指標 | 判定 | 來源機構與網址 | 取得方式 | 頻率 | 最新已公布期間與數值 | 抓不到或只能部分抓的原因 |
|---|---|---|---|---|---|---|
| #1 LME 銅現貨與 3 個月期貨 | 可抓 | Westmetall（彙整 LME 結算價）`https://www.westmetall.com/en/markdaten.php?action=table&field=LME_Cu_cash&year=<YYYY>` | 網頁表格解析 | 日 | 2026-12-04：現貨 12,106.50 USD/t、3M 12,175.00 USD/t | 未直接取自 LME 官方頁面；LME 官方資料需授權 |
| #2 COMEX 銅連續期貨 | 可抓 | Yahoo Finance `HG=F` | Yahoo chart v8 API | 日 | 2026-12-04：5.578 USD/lb | 第三方彙整，非 CME 官方 |
| #3 COMEX–LME 銅價差 | 可抓（衍生） | 由 #1、#2 同日計算 | 衍生 | 日 | 2026-12-04：190.87 USD/t | 兩地收盤時間不同，見「缺口與異常」 |
| #4 費城半導體指數 SOX | 可抓 | Yahoo Finance `^SOX` | Yahoo chart v8 API | 日 | 2026-12-04：9,362.48 | 第三方彙整 |
| #5 黃金、白銀期貨與金銀比 | 可抓（金銀比為衍生） | Yahoo Finance `GC=F`、`SI=F` | Yahoo chart v8 API；比值為衍生 | 日 | 2026-12-04：黃金 3,783.30 USD/oz、白銀 45.683 USD/oz、金銀比 82.82 | 第三方彙整 |
| #6 COMEX 銅期限結構 | 部分可抓 | Yahoo Finance `HGZ26.CMX`、`HGH27.CMX`、`HGK27.CMX`、`HGN27.CMX`、`HGZ27.CMX` | Yahoo chart v8 API；價差為衍生 | 日 | 2026-12-04：HGZ26 5.578、HGZ27 5.9035 USD/lb，近減遠 −0.3255 USD/lb | 各遠月合約歷史只涵蓋其存續期間（最早 2021-09-28 起）；價差序列僅在 HGZ26 與 HGZ27 同日有值的期間（2022-09-28 起）；遠月成交量低，缺值未插補 |

## 資料來源

| 數列 | 來源 | 取得方式 |
|---|---|---|
| `lme_cu_cash_d`、`lme_cu_3m_d` | Westmetall 年度表 2015–2026（逐年請求） | 解析 HTML 表格，欄位 1、2 |
| `comex_cu_front_d` | Yahoo `HG=F` | chart v8，`close` 欄 |
| `comex_cu_hgz26_d`、`hgh27`、`hgk27`、`hgn27`、`hgz27` | Yahoo `HGZ26.CMX` 等 | chart v8，`close` 欄 |
| `sox_d` | Yahoo `^SOX` | chart v8，`close` 欄 |
| `gold_fut_d`、`silver_fut_d` | Yahoo `GC=F`、`SI=F` | chart v8，`close` 欄 |
| `comex_cu_term_spread_d`、`comex_lme_spread_d`、`gold_silver_ratio_d` | 衍生，由上列同日數值計算 | `fetch.py` 內計算 |

試過但未採用：LME 官方網站資料需授權，故以 Westmetall 作為 LME 結算價來源。

## 欄位與單位

- `lme_cu_cash_d`、`lme_cu_3m_d`：USD/t。Westmetall 原欄位名稱為 "LME Copper Cash-Settlement"、"LME Copper 3-month"。
- `comex_cu_front_d` 與各遠月合約：USD/lb。Yahoo 連續合約 `HG=F`；遠月為指定到期月的單一合約。
- `sox_d`：index，Yahoo 名稱 `^SOX`（費城半導體指數）。
- `gold_fut_d`、`silver_fut_d`：USD/oz，Yahoo `GC=F`、`SI=F` 連續合約。
- `comex_lme_spread_d` = `comex_cu_front_d × 2204.62 − lme_cu_cash_d`，單位 USD/t（2204.62 lb/公噸）。
- `comex_cu_term_spread_d` = `comex_cu_hgz26_d − comex_cu_hgz27_d`，單位 USD/lb。定義採 HGZ26 與 HGZ27（同一來源、均有日資料），未改用 `HG=F` 連續合約。負值表示 HGZ27 價格高於 HGZ26。
- `gold_silver_ratio_d` = `gold_fut_d ÷ silver_fut_d`，CSV 存原始比值（ratio）。

## 公布時間

- LME 結算價：LME 每個交易日公布。Westmetall 更新延遲通常為當日或次一交易日，**未逐一驗證**。
- Yahoo 各數列：交易日收盤後當日可取得。Yahoo 為第三方彙整，非交易所官方公布時間。
- 資料所屬期間與公布日期差距：日頻數列，所屬日期即交易日；公布延遲約為收盤後數小時至一日（依來源，未逐一驗證）。

## 實測結果

| 檔案 | 列數 | 起訖 |
|---|---|---|
| `series_r1.csv` | 30,583 | 2015-01-02 至 2026-12-04 |
| `series_catalog.csv` | 14 數列 | — |

各數列（列數、起訖、最新值）：

| 數列 | 列數 | 起 | 迄 | 最新值 |
|---|---|---|---|---|
| `comex_cu_front_d` | 2,998 | 2015-01-02 | 2026-12-04 | 5.578 |
| `comex_cu_hgz26_d` | 1,303 | 2021-09-28 | 2026-12-04 | 5.578 |
| `comex_cu_hgh27_d` | 1,239 | 2021-12-30 | 2026-12-04 | 5.6555 |
| `comex_cu_hgk27_d` | 1,200 | 2022-02-25 | 2026-12-04 | 5.708 |
| `comex_cu_hgn27_d` | 1,157 | 2022-04-27 | 2026-12-04 | 5.763 |
| `comex_cu_hgz27_d` | 1,051 | 2022-09-28 | 2026-12-04 | 5.9035 |
| `comex_cu_term_spread_d` | 1,051 | 2022-09-28 | 2026-12-04 | −0.3255 |
| `comex_lme_spread_d` | 2,561 | 2015-01-02 | 2026-12-04 | 190.87 |
| `lme_cu_cash_d` | 3,016 | 2015-01-02 | 2026-12-04 | 12,106.5 |
| `lme_cu_3m_d` | 3,016 | 2015-01-02 | 2026-12-04 | 12,175.0 |
| `sox_d` | 2,999 | 2015-01-02 | 2026-12-04 | 9,362.48 |
| `gold_fut_d` | 2,998 | 2015-01-02 | 2026-12-04 | 3,783.30 |
| `silver_fut_d` | 2,997 | 2015-01-02 | 2026-12-04 | 45.683 |
| `gold_silver_ratio_d` | 2,997 | 2015-01-02 | 2026-12-04 | 82.82 |

每個數列最新 3 筆：

- `lme_cu_cash_d`：2026-12-02 12,296.50；2026-12-03 12,276.50；2026-12-04 12,106.50
- `sox_d`：2026-12-02 9,626.80；2026-12-03 10,002.29；2026-12-04 9,362.48
- `comex_cu_front_d`：2026-12-02 5.589；2026-12-03 5.618；2026-12-04 5.578

隨機抽 3 筆回原始回應核對（`raw/` 快取，非即時重抓）：

1. `lme_cu_cash_d` 2020-03-30 = 4763.0：`raw/westmetall_LME_Cu_cash_2020.html` 表格列 "30. March 2020 … 4,763.00"，一致。
2. `sox_d` 2017-06-15 = 1070.76：`raw/yahoo__SOX_20261207.json` 收盤 1070.760009765625，一致。
3. `comex_cu_hgz27_d` 2025-12-17 = 5.841：`raw/yahoo_HGZ27_CMX_20261207.json` 收盤 5.841000080108643，一致。

檢查結果：主鍵 `(date, series)` 無重複（30,583 列）；排序為 series 再 date 升冪；重跑 `fetch.py` 後各數列列數與最新日期與前次相同（未做逐列 hash 比對，因前次 CSV 快照未成功保存）。

## 缺口與異常

- **Yahoo 當日未收盤 bar 已排除**：2026-12-07 的盤中價格不納入。所有 Yahoo 數列的最新日期為 2026-12-04（12-05、12-06 為週末）。
- **遠月合約歷史較短**：各遠月僅有存續期間資料，缺值未插補。`comex_cu_hgz27_d` 最早為 2022-09-28，因此 `comex_cu_term_spread_d` 也從該日起。
- **近月合約 HGZ26 接近到期**：目前距到期約 3 週，`regularMarketVolume` 為低量（抓取當日盤中 87 口），其收盤價是否穩定有待觀察。依交易所慣例應於 2026 年 12 月底到期（確切日未驗證）。若到期後，`comex_cu_term_spread_d` 須改用其他近月定義，需在後續更新時另行說明。
- **COMEX–LME 時間不對齊**：LME 結算在倫敦時間，COMEX 收盤在紐約時間，兩者同一日期的時點不同。`comex_lme_spread_d` 依同一日曆日配對，未做時區調整。
- **LME 與 COMEX 資料為第三方彙整**：LME 來源為 Westmetall，COMEX/SOX/黃金/白銀來源為 Yahoo Finance；非官方交易所 feed。
- **Westmetall 2026 年表列數較少（236 列）**：為當年度未滿一年的正常情況，非缺漏。
- **口徑或單位變更**：本次抓取未檢出單位變更（LME 為 USD/t、COMEX 為 USD/lb）；未逐一比對來源端的口徑公告。
