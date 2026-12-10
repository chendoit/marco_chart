# 任務 r1：銅價、期限結構與跨資產共振公開數列

先讀 `C:/code/2025-12-05-MacroMicro-Data/analysis/銅價/research/_common.md` 並遵守。任務資料夾：`C:/code/2025-12-05-MacroMicro-Data/analysis/銅價/research/r1-prices-cross-asset/`

輸出 CSV 檔名：`series_r1.csv`，另有 `series_catalog.csv`。歷史盡量從 2015-01-01 起至最新（2026-12-07）。

## 要取得的數列

1. **LME 銅現貨價與 3 個月期貨價**：Westmetall 年度表 `https://www.westmetall.com/en/markdaten.php?action=table&field=LME_Cu_cash&year=<YYYY>`（逐年 2015–2026），日頻，單位 `USD/t`。series `lme_cu_cash_d`、`lme_cu_3m_d`。
2. **COMEX 銅連續期貨價**：Yahoo Finance chart v8 API `HG=F`，日頻，單位 `USD/lb`。series `comex_cu_front_d`。
3. **COMEX 銅特定遠月合約與期限結構**：Yahoo Finance 抓取目前活躍近月與遠月合約（例如 `HGZ26.CMX`、`HGH27.CMX`、`HGK27.CMX`、`HGN27.CMX`、`HGZ27.CMX`，至少含近月、3M/6M、12M），日頻，單位 `USD/lb`。series `comex_cu_hgz26_d`、`comex_cu_hgh27_d`、`comex_cu_hgk27_d`、`comex_cu_hgn27_d`、`comex_cu_hgz27_d`。
   - **本項允許計算衍生值**：`comex_cu_term_spread_d` = 近月減遠月（例如 `comex_cu_hgz26_d - comex_cu_hgz27_d`，若 `HGZ26` 已近到期可改用 `comex_cu_front_d - comex_cu_hgz27_d`，並在 `report.md` 說明定義），單位 `USD/lb`。
4. **COMEX–LME 銅價差**：**本項允許計算衍生值**：依同日 `comex_cu_front_d * 2204.62 - lme_cu_cash_d` 計算，日頻，單位 `USD/t`。series `comex_lme_spread_d`。
5. **費城半導體指數（SOX）**：Yahoo Finance `^SOX`，日頻，單位 `index`。series `sox_d`。
6. **黃金與白銀期貨價格**：Yahoo Finance `GC=F`（`USD/oz`，series `gold_fut_d`）與 `SI=F`（`USD/oz`，series `silver_fut_d`），日頻。
7. **金銀比**：**本項允許計算衍生值**：同日 `gold_fut_d / silver_fut_d`（繪圖時可倒軸，CSV 存原始比值），日頻，單位 `ratio`。series `gold_silver_ratio_d`。

## 注意

- Yahoo Finance 直接 requests 可能 403，請加標準 `Mozilla/5.0` User-Agent 或使用 `curl_cffi`。
- 遠月合約成交量較低、歷史較短（僅存續期間），缺值勿插補。
- 單位寫在 `unit` 欄；`comex_lme_spread_d` 必須做磅轉公噸（`× 2204.62`）。

---

## 指標可行性確認（必做，優先於其他工作）

1. #1 LME 銅價（近幾週自高點回撤約 10%；2022–2023 水準為基本面區間）
2. #2 COMEX 銅期貨價格（2025–2026 高溢價；近期破位下跌約 10%）
3. #3 COMEX–LME 銅價差 / 溢價（COMEX 維持高升水）
4. #4 費城半導體指數 SOX（2026 年 6 月見頂、10 月第二波加速下跌）
5. #5/#6 黃金、白銀與金銀比（與 LME 銅、SOX 共振）
6. #7 COMEX 銅期限結構（近月升水 Backwardation 是否快速消退）

完成後將 `worker_done` 回報給協調者，簡述產出檔、各 series 列數、起訖日與缺口。
Placement: this machine (local), the user named it.