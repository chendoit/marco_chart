# 03 槓桿 ETF 收盤再平衡量（野村估 11/5 約 470 億美元賣出）

## 1. 結論
- **可以自己算，而且是四項裡最可行的。** 我用免費的 yfinance（價格 + totalAssets）對 52 檔槓桿／反向 ETF 實算 2026-11-05，賣出需求合計約 **561 億美元**，野村為 470 億，同一數量級、落差約 +19%。
- 52 檔裡只有 3 檔（SOXL、TQQQ、SOXS）就占約 384 億（約 68%）。11/5 半導體跌 12.9%、那斯達克 100 跌 6.3% 是主因，單一個股 ETF（NVDL、TSLL 等）合計只有約 30 億，不是主要來源。
- 可信度：**中**。數量級與方向可信；精確值受 AUM 近似影響（見 §4）。要提高精度須改用發行商每日 NAV／流通股數檔。
- 原型：`analysis/機械性賣壓/.orca-sub/letf/letf_rebalance.py`，輸出 `letf_rebalance_2026-11-05.csv`。

## 2. 券商怎麼算
- 野村方法論細節：**查不到**（只有彭博引述數字）。
- 公式為業界／學術通則（推論，來自 Cheng & Madhavan 2009〈The Dynamics of Leveraged and Inverse Exchange-Traded Funds〉，出處我未在本次逐頁重驗，僅憑記憶）：
  再平衡金額 = AUM(t-1) × L × (L−1) × 標的當日報酬 r。
  推導：收盤要把曝險調回 L×AUM_t。曝險變動 = L×AUM(t-1)×(1+L·r) − L×AUM(t-1)×(1+r) = L(L−1)·AUM(t-1)·r。
  L=3、r<0 → 賣；L=−3（反向）、r<0 → 也是賣（ETF 賺錢、需加空）。2x：L(L−1)=2；3x：6；−3x：12；−2x：6；−1x：2。

## 3. 資料來源表
| 來源 | 內容 | 頻率 | 歷史 | 費用 | 實測 |
|---|---|---|---|---|---|
| yfinance 價格 | 各 ETF 收盤價 | 日 | 長 | 免費 | ✅ 52 檔 11/5 皆取得 |
| yfinance `Ticker.info['totalAssets']` | 最新 AUM（僅當下快照，無歷史） | 即時快照 | 無 | 免費 | ✅ 52 檔皆有值（但只有最新一天） |
| Direxion `https://www.direxion.com/holdings/<TICKER>.csv` | 流通股數 + 持股明細（含 swap） | 日 | 僅最新（需每日自存） | 免費 | ✅ SOXL 抓到，Shares Outstanding 315,100,060，日期 2026-11-10 |
| ProShares 產品頁 `.../leveraged-and-inverse/tqqq` | 頁面含 netAssets 等 | 日 | 僅最新 | 免費 | 🟡 頁面可抓（200）、看到 netAssets 欄位但未寫解析；`globalassets/.../TQQQ_holdings.csv` 路徑 404 |
| GraniteShares／Tradr／Defiance／T-Rex／Leverage Shares 官網 | 預期有 NAV／股數 | 日 | — | 免費 | 🟡 未測 |
| ETF.com／ETFdb | AUM、flows | 日 | 部分 | 免費頁／付費 API | 🟡 未測 |
| 付費（Bloomberg、FactSet、ETF Global 等） | 歷史每日 shares outstanding | 日 | 長 | 付費（價格未查） | 🟡 未查價 |

本 repo 既有的 `etf_TQQQ/SQQQ/SOXL/SOXS_close` 只有價格，沒有 AUM，不能直接算；需要補 AUM。

## 4. 自建估計方法
- 輸入：L（人工維護表）、當日 ETF 報酬、前一日 AUM。
- 標的報酬 r ≈ ETF 報酬 / L（忽略費用、融資成本，單日誤差小；3x 大跌日有複利偏差，<1%）。
- **AUM(t−1) 近似**：`totalAssets(最新) ÷ 最新價 × t−1 收盤價`，即假設區間內流通股數不變。這是主要誤差來源：11/5 後有資金流動（抄底申購／贖回）會讓估計偏離，這次估計取的是 11/11 的 AUM，已含 11/5–11/10 的流量。**方向無法判斷，我不知道偏高或偏低。**
- 與 470 億落差的可能來源（推論，未驗證）：(a) 我的 ETF 清單 52 檔，野村涵蓋範圍未知；(b) AUM 近似；(c) 野村是「收盤前預期量」，用盤中估算報酬，而我用實際收盤報酬（-12.9% 的半導體尾段可能不同）；(d) 單日報酬基準（各檔實際追蹤指數不同，我以 ETF 報酬/L 反推）。
- 期貨／swap vs 現股：槓桿 ETF 主要以 total return swap 與期貨建立曝險，再平衡由 swap 交易對手（銀行）在收盤時對沖，實際落在現股、期貨或選擇權的比例**查不到公開資料**。Direxion 檔案有 swap 明細可看（SOXL 持股檔含個股與 swap），但未量化分類。

## 5. 實測（2026-11-05，yfinance）
指令：`PYTHONUTF8=1 venv\Scripts\python.exe analysis\機械性賣壓\.orca-sub\letf\letf_rebalance.py 2026-11-05`

| 排名 | ETF | L | 前日 AUM（十億） | ETF 報酬 | 再平衡（十億，負=賣） |
|---|---|---|---|---|---|
| 1 | SOXL | 3 | 21.75 | −38.7% | −16.84 |
| 2 | TQQQ | 3 | 35.28 | −18.9% | −13.34 |
| 3 | SOXS | −3 | 5.22 | +39.2% | −8.19 |
| 4 | TECL | 3 | 5.97 | −23.9% | −2.85 |
| 5 | SPXL | 3 | 7.19 | −13.1% | −1.88 |
| 6 | QLD | 2 | 14.04 | −12.7% | −1.79 |
| 7 | SQQQ | −3 | 1.95 | +19.2% | −1.50 |
| 8 | UPRO | 3 | 5.61 | −13.2% | −1.48 |

合計 −56.13（賣方 −56.17、買方 +0.04）；單一個股 ETF（NVDL、TSLL、MSTU、AMDL、MULL、CONL、PLTU…）合計約 −2.9～−3.0。完整 52 檔見 CSV。

⚠️ 事實提醒：ETF 單日 −38.7%（SOXL）等數字是 yfinance 回傳資料，我沒用第二來源交叉驗證；若有錯誤報價會被 L(L−1) 放大。

## 6. 建議接進本 repo
- **P0**：新增 `get_letf_rebalance.py`，每日收盤後跑（台北時間早上），把 `letf_rebalance.py` 邏輯化；**同時每天存當日 totalAssets 與 Direxion／ProShares 股數**到 `data/letf_aum_snapshot.pkl`，之後才有真正歷史 AUM 可用（現在 yfinance 沒有歷史 AUM，不存就永遠補不到）。
- 序列 id：`letf_rebal_total`、`letf_rebal_index`、`letf_rebal_single_stock`、`letf_rebal_<ticker>`。
- **P1**：改用發行商股數 × 前日 NAV 取代 totalAssets 近似；補 ProShares 頁面解析與其他發行商。
- **P2**：L 表自動校驗（用 ETF 報酬對標的報酬回歸）；新 ETF 偵測；與野村數字對照回測。

## 7. 事實／推論／外部說法
- 事實（本次實測）：價格、AUM、Direxion 檔案內容與合計 −561 億為本機運算結果。
- 推論：公式推導、落差來源、複利偏差 <1%。
- 外部說法：野村 470 億（引自 prompt 描述，未另行查證）。
- 查不到：野村方法論細節、各發行商完整歷史股數、swap/期貨/現股拆分。
