# 04 負 Gamma 避險（野村：指數每跌 1% 多約 70 億美元賣壓）——第二輪，以 lieta 為主軸

## 1. 結論
- **主軸用 lieta（`gex_analysis.db` → `gex_*` pkl）。** 每日、有 SPX/SPY/QQQ/SMH/NVDA/NQ 的淨 gamma、flip、call/put wall，歷史夠長，已在 repo 內。
- **單位（實證，非官方文件）：lieta 的 net_gamma 大約是「現貨每動 1 點的美元 delta 變化（$/pt）」的量級，不是 $/1%。** 換成野村口徑要乘 `現貨×1%`（SPX 約 ×74）。換算後 SPX 11/5 收盤狀態約 **−640 億美元／每 1%**，比野村 70 億大約 9 倍；單位判斷可信度中，金額對照可信度低。
- 所以 **不要拿 lieta 的絕對美元去比野村 70 億**，要用：①符號與「現貨 vs flip」②淨 gamma 的歷史分位數③距 put wall。這三項在 11/4→11/6 都明確抓到了轉折（見 §5）。
- SqueezeMetrics、自建 CBOE 鏈降為交叉驗證（§4），不再展開。

## 2. 券商怎麼算
- 野村方法論全文查不到（事實）。推論：「每跌 1% 多賣 70 億」= dealer 淨 GEX（$/1% 口徑）。
- GEX 概念：SqueezeMetrics 2017 白皮書，假設 dealer 長 call、短 put（外部說法，搜尋結果轉述）。https://spotgamma.com/best-gamma-exposure-tool-comparison/
- 付費價（外部說法，未對官網確認）：SqueezeMetrics 約 $720/月、SpotGamma 約 $74–224/月。https://flashalpha.com/articles/options-data-pricing-comparison-flashalpha-thetadata-polygon-spotgamma-squeezemetrics

## 3. lieta 單位釐清（本輪重點）
**文件面（事實）**
- goldmine 的 `research/gex-screener/RESEARCH-gex-screener.md` 第 84 行把 `net_gex` 標為「淨 gamma exposure（美元）」，沒寫以什麼為基準（每 1 點、每 1%）。
- `C:\code\2026-03-24-GEX-lieta` 的 schema 與 builder 只有 `gamma_value`、`gex_total`、`gex_unit`（'M'／'k'）、`gex_percent`，沒有定義。`daily_gamma_summary.net_gamma` = 各 strike `gamma_value` 加總（`gex_db_builder.py:589-596`）。`get_gex_series.py` 再除以 1e9 存成 $B。
- 我沒找到 lieta 官方公式（查不到）。

**實證（用 CBOE 當天鏈 × Black-Scholes 反推比例）**
- 我用 CBOE 鏈（OI×100×BS gamma，排除當日到期、±50% 履約價）算「每 $1 變動的股數 gamma」，再乘現貨得 $/pt，對 lieta 11/10 的 call／put 加總：

| 標的 | lieta call／put（$B） | 自建 $/pt call／put（$B） | 比值 |
|---|---|---|---|
| SPX | 0.758／−1.082 | 2.95／3.88 | 3.9／3.6 |
| QQQ | 0.514／−0.862 | 1.43／（put 約 1.95） | 2.8／2.3 |
| NVDA | 0.190／−0.246 | 0.59／（put 約 0.84） | 3.1／3.4 |

  （QQQ、NVDA put 的 $/pt 是由 $/1% 值 ÷（現貨×1%）換算，非單獨重跑。）
- 三個價位差 40 倍的標的，比值都落在 2.3–3.9，所以 lieta 與「gamma×OI×100×現貨」同階，不是 ×現貨² 的 $/1%（那樣比值會隨現貨放大百倍）。逐 strike 比對則散得很開（1,000–5,000 倍），代表 lieta 用的是不同的 dealer 部位／範圍，不是單純 OI。（事實：比值；推論：單位為 $/pt 量級。）
- 同口徑下我的自建淨值 −684 億／1% ÷ 75.2 ≈ −9.1 億／點，lieta 同日 −3.2 億，量級相近（約 3 倍）。

**換算成「每 1% 多少美元」**
```
GEX_1pct(億美元) = net_gamma($B) × 現貨 × 0.01 × 10
```
- SPX 11/5 收盤狀態（lieta 11/6 列 −0.865B，現貨 7353.73）：−0.865 × 73.54 ≈ **−63.6B ≈ −636 億／1%**；11/10 列 −0.324B × 75.2 ≈ −24B。
- 與野村 70 億：lieta 換算值大 3–9 倍。可能原因（推論）：野村可能指「額外增加的」賣壓而非整體淨暴露；dealer 部位假設不同；lieta 範圍含全部到期日。
- 另一種讀法：若 net_gamma 本身就是 $/1%，則 11/5 為 −8.7 億，比野村小 8 倍。兩種讀法都差一個量級，所以結論是「用相對指標」。

**日期對齊（重要，事實）**：`daily_levels`／`daily_gamma_summary` 的第 D+1 列代表 D 日收盤後的狀態。驗證：`lieta_spx_flip_dist_pct` 與「(D 日收盤 − 第 D+1 列 flip)/收盤」平均誤差 0.014 個百分點，不對齊的話誤差 0.4。因此 **用 `gex_*` pkl 時，要把日期往前移一個交易日，才能和 D 日現貨對**。

## 4. 資料來源與交叉驗證
| 來源 | 內容 | 頻率／歷史 | 費用 | 實測 |
|---|---|---|---|---|
| **lieta `gex_analysis.db`**（`get_gex_series.py` 讀） | 淨／call／put gamma、0DTE 拆分、flip、flip_ce、call/put wall（含 _ce）；到 2026-11-10 | 日／SPX 約 575 日 | 已有 | ✅ |
| lieta `lieta_*_spot`、`lieta_*_flip_dist_pct`（`get_lieta_eod_series.py`） | 收盤價、距 flip % | 日，到 11-09 | 已有 | ✅ |
| `gex_spx_spot_price`／`gex_spx_flip_distance` | | 停在 2026-07-17 | | ✅ 確認停更，勿用 |
| SqueezeMetrics `DIX.csv` | SPX GEX（$）、DIX、價格 | 日／2011 起，到 11-10 | 免費 | ✅ |
| CBOE delayed quotes `_SPX.json` | 全鏈 iv／OI | 當下快照 | 免費 | ✅（歷史要自存） |

三者差異（11/10）：lieta −3.2 億/點（≈ −24B/1%）、自建全 OI −684 億/1%、SqueezeMetrics +45 億/1%。原因：dealer 部位假設不同（全 OI 當 dealer 部位會高估；SqueezeMetrics 只假設 call 長、put 短）、範圍（到期日、0DTE）、lieta 的部位模型未公開。**交叉驗證結論**：flip 位置三者一致（自建 ≈7,640、lieta 7,600），方向訊號可互相印證；金額不可互換。

## 5. lieta 序列（2026-10-28 至最新）
SPX（net 單位 $B，原始 lieta 值；「列」= DB 日期，**對應 D−1 收盤狀態**；現貨距 flip % 為 D 日收盤對 D+1 列 flip）：

| 日期 D | D 收盤 | D+1 列 net | D+1 列 flip | 距 flip % | put wall_ce（D+1 列）| call wall_ce |
|---|---|---|---|---|---|---|
| 10-30 | 7580.07 | −0.327 | 7640 | −0.79 | 7500 | 7660 |
| 11-02 | 7541.40 | −1.011 | 7675 | −1.77 | 7520 | 7620 |
| 11-03 | 7568.92 | +0.046 | 7645 | −1.01 | 7520 | 7690 |
| **11-04** | 7688.62 | **+0.319** | **7685** | **+0.05** | 7595 | 7750 |
| **11-05** | 7353.73 | **−0.865** | **7690** | **−4.37**（對照第 D+1 列算 −4.57） | 7400 | 7475 |
| **11-06** | 7376.86 | −0.962 | 7690 | −4.24 | 7350 | 7550 |
| 11-09 | 7549.94 | −0.324 | 7600 | −0.66 | 7500 | 7615 |

- 若按 DB 原日期看（未位移）：11/4 列 +0.046、11/5 列 +0.319、11/6 列 −0.865；用原日期很容易誤讀成「11/5 當天是正 gamma」，實際 11/5 開盤前的狀態是「貼在 flip 上、微正」，收盤後轉為負。
- 11/4 收盤時現貨 7688.6 貼著 flip 7685（距 +0.05%），淨 gamma 微正：緩衝剛好耗盡。11/5 跌 4.4%；收盤後 flip 仍 7690、現貨低於它 4.4%，淨 gamma −0.865B，put wall_ce 退到 7400（現貨 7353 已跌破）。
- 換算 SPX 每 1%：11/4 收盤 +0.319B×76.9 ≈ +245 億（正）；11/5 收盤 −0.865B×73.5 ≈ −636 億；11/6 收盤 −0.962B×73.8 ≈ −710 億；11/9 收盤 −0.324B×75.5 ≈ −245 億（**單位為推論**）。

QQQ（淨 $B；D+1 列）：

| D | 收盤 | D+1 列 net | D+1 列 flip | 距 flip % |
|---|---|---|---|---|
| 11-04 | 691.95 | −0.809 | 700 | −1.16 |
| 11-05 | 647.05 | −0.707 | 691 | −6.79 |
| 11-06 | 656.10 | −0.654 | 691 | −5.32 |
| 11-09 | 679.35 | −0.347 | 680 | −0.10 |

SMH：11/4 收盤 504.27、距 flip −5.10%；11/5 收盤 447.73、距 −21.7%（對 11/6 列 flip 545）；net −0.123→−0.149→−0.084→−0.066 全程負。
NVDA：11/4 距 −2.43%、11/5 −7.38%、11/6 −2.87%；net 11/5 列 +0.024、11/6 列 −0.058（單檔，轉負較晚）。
SPY（無對應 lieta 現貨 pkl，只列 net）：11/4 列 −1.314、11/5 列 −0.274、11/6 列 −1.327、11/9 列 −1.750、11/10 列 −0.724，flip 760→768→760→763→752。
NQ（期貨選擇權）：net 約 −0.001～−0.003（單位不同，不可與 SPX 相加；只用 flip／wall）；flip 11/4 列 29000、11/5 列 29000、11/10 列 28250；put wall_ce 11/10 列 27500。

## 6. 每日判讀規則
1. **取值**：取最新列（D+1 列）的 net、flip、flip_ce、put_wall_ce、call_wall_ce，配 D 日收盤。
2. **區域**：現貨 < flip 且 net < 0 → 負 gamma 區；現貨距 flip < 1% 且 net 由正轉負 → 警戒（11/4 就是這個狀態）。
3. **每 1% 下跌賣壓估算**：net<0 時 ≈ |net|($B)×現貨×0.01（SPX 約 |net|×74 十億美元）；net>0 時視為「跌會被買回」，不估賣壓。
4. **水位而非金額**：用 net 的 1 年分位數（`gex_spx_net_gamma_pctrank` 已有）；SPX 近一個月 29 日中 12 日為負，最低 −1.01B，中位數 +0.16B，可定「≤ −0.7B」為深度負 gamma。
5. **距 put wall**：(現貨 − put_wall_ce)/現貨；<1% 視為接近支撐，跌破則 dealer 賣壓可能加速（11/5 現貨已穿 7400）。
6. **轉正條件**：現貨收復 flip 且 net>0（SPX 11/10 列 flip 7600；11/9 收 7549.94，仍差 0.66%）。
7. **例外**：flip 與 flip_ce 常差很多（11/6 列 7690 vs 7450），解讀以 `gamma_flip`（strike 版）為主，`flip_ce` 當第二參考。0DTE 部位另看 `gex_spx_gamma_0dte`（11/10 列 +0.05B，影響小）。

## 7. 建議接進 repo（沿用 `lieta_{ticker}_*` 命名）
- **P0**：在 `get_lieta_eod_series.py`（或新腳本）從 gex DB 產出**已位移一日、對齊 D 日收盤**的序列，避免 `gex_*` 與 `lieta_*_spot` 錯位：
  - `lieta_{spx,spy,qqq,smh,nvda}_gex_net_b`（原始 $B，as-of D）
  - `lieta_{t}_gex_flip`、`lieta_{t}_gex_flip_ce`、`lieta_{t}_gex_put_wall_ce`、`lieta_{t}_gex_call_wall_ce`
  - `lieta_{t}_gex_net_1pct_busd` = net × 現貨 × 0.01（推論單位，標註「需確認」）
  - `lieta_{t}_put_wall_dist_pct` = (現貨 − put_wall_ce)/現貨
  - `lieta_{t}_gex_net_pctrank_1y`
- **P0**：`lieta_spx_flip_dist_pct` 已存在，沿用。
- **P1**：`sqz_spx_gex`、`sqz_spx_dix`（`get_squeezemetrics.py`，免費 CSV）當第二意見。
- **P1**：每日存 CBOE SPX 鏈快照，自建 flip 供驗證 lieta。
- **P2**：向 lieta 作者或看其前端說明確認 gamma_value 單位（本報告最大不確定性）。
- 更新頻率：日，台灣時間隔日早上，與 `left-tail-eod` 排程同步。

## 8. 事實／推論／外部說法
- 事實：所有序列與比值、日期對齊的檢定、`net_gex` 在 goldmine 文件寫「美元」、sqz 與 CBOE 抓取結果。
- 推論：lieta 單位為 $/pt 量級（由三檔比值 2.3–3.9 推得）；換算 −636 億為在此假設下的值；野村 70 億與其差距的原因。
- 外部說法：價格、白皮書假設。
- 查不到：lieta 官方公式；野村確切算法。
- 本檔數字腳本：`.orca-sub/gamma/unit.py`、`unit2.py`、`unit3.py`、`align.py`、`final.py`、`ser2.py`、`own3.py`。
