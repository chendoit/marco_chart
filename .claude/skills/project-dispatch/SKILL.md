---
name: project-dispatch
description: 本專案（MacroMicro-Data）專用的 agy 派工通用流程：把「上網調研＋實測」（資料源／API／主題、多條論點查證、批次平行調研）派給 ADF taskq 的 agy 背景執行，起 timer 約一小時回收，收件後寫 WN。使用者說「派 agy」「起 taskq」「派工調研」「查這個 API／資料源能做什麼」「survey」「批次派幾份 WP」「timer 去回收」「寫 WN 存專案」「有疑問再派一次」時使用，即使沒提到 taskq。全域 adf-dispatch 講 taskq 指令，這份講本專案的固定做法與踩坑。
---

# 本專案的 agy 派工（調研型）

taskq 指令與狀態見全域 skill `adf-dispatch`。這份是本專案累積的做法，範例：
- 單份：`analysis/日本地產/mlit-api/`（reinfolib API 調研）
- 批次平行：`analysis/日本地產/wp/`（9 份）、`analysis/鋁價/wp/`（4 份）；收件位置由各主題的 `.agent-dispatch.yaml` 決定

ADF 規範以 `C:\code\2026-10-07-agent-dispatch-framework\docs\WN-2026-10-07-跨專案Agent使用ADF派工SOP.md` 為準（§3.2 B/C、範本 C）。本份若與它衝突，以 SOP 為準並回頭修這份。

## 0. 先判斷要不要派
有明確機械驗收、耗時 >5 分鐘、唯讀調研／實測 → 派。需要反覆對話、美感／架構決策、正式寫入 → 不派。本專案目前只派 **`mode: readonly` 的調研**；寫程式（ETL、爬蟲）是另一種做法，要 `mode: write` 與 worktree，先問使用者。

## 1. 工作目錄：一律 `workspace: scratch`
- 每個主題目錄放一份 `.agent-dispatch.yaml`（`project`、`workspace: scratch`、`deliver_to`、`archive_tasks`），例如：
  ```yaml
  project: MacroMicro-Data
  workspace: scratch                    # readonly 任務在 ADF 建的空目錄跑，可並行
  deliver_to: research/                 # 收件 → research/<id>/
  archive_tasks: research/_agent-tasks/ # WP 與 DELIVERY.md → research/_agent-tasks/<日期>-<id>/
  ```
- `scratch` 的行為（2026-10-15 ADF 起）：ADF 在 `data/worktrees/_ro/<id>/` 建空目錄當 cwd，只放 `.agent-run/`，attempt 結束即刪；同一 workdir 的任務不排隊，只受 `max_concurrent`、`per_model_max` 限制（agy 不受 per_model_max）；**不做前後比對**，因此專案裡你照常編輯、收件都不會觸發 `needs_human`。
- **不要再自己建 `_ws*` 目錄、`git init`、複製 verify 腳本。** 舊的 `analysis/日本地產/_ws2c2`、`_ws3` 等是過去的做法，收件後可刪。
- `workdir` 填專案的主題目錄（有 `.agent-dispatch.yaml` 的那層），它只用來找設定與決定收件位置；ADF 會把專案目錄寫進 prompt 與 `ADF_WORKDIR` 環境變數。
- 因為 cwd 不在專案內，**WP 裡所有輸入與腳本路徑一律寫絕對路徑**（包含 `_common.md` 內提到的 `analysis/澳元/…`、`analysis/鋁價/…` 參考檔）。

## 2. WP 結構
檔案 `analysis/<主題>/wp/WP-<id>.md`。批次時拆成：
- `wp/_common.md`：共通規範（見 §3），所有 WP 共用，改一處即可。
- `wp/_body/<id>.md`：每份獨有的背景、問題清單、候選來源。
- `WP-<id>.md` = front matter + body + common（組裝成單檔再 `taskq add`，Worker 只看得到這一份）。
- `wp/verify_wp.py <id>`：共用驗收，內有各 id 的門檻（來源列數、實測數、samples 數）。它用相對路徑 `.agent-run/out/`，在 scratch 空目錄內執行沒有問題，但**腳本本身要用絕對路徑呼叫**。

Front matter 固定值：
```yaml
id: <唯一，先 taskq list --all 確認>
workdir: '<主題目錄絕對路徑，即 .agent-dispatch.yaml 所在處>'
mode: readonly
workspace: scratch          # 也可不寫，由 .agent-dispatch.yaml 決定；寫了比較明確
agent: agy:gemini-3.8-flash-high
fallback: [agy:gemini-3.8-flash-medium]   # 批次可加 agy:claude-sonnet-4-6
priority: 2
timeout_min: 50
max_attempts: 3             # ADF 預設 4；本專案統一 3，舊 WP 曾用 5
verify: 'C:\code\2025-12-05-MacroMicro-Data\venv\Scripts\python.exe C:\code\2025-12-05-MacroMicro-Data\analysis\<主題>\wp\verify_wp.py <id>'
handoff:                    # 必填，否則 taskq 拒收
  why: 為什麼派
  ref: '<絕對路徑，指向 WP 或相關 WN>'
  after_accept: 收件後下一步
outputs: [.agent-run/out/report.md, .agent-run/out/sources.csv, .agent-run/out/samples/, .agent-run/out/probe_*.py]
```

## 3. 共通規範（寫進 `_common.md`）
- 產出一律寫 `.agent-run/out/`，cwd 其他位置不得寫檔（含 `__pycache__`；執行 Python 加 `-B`）。讀專案檔一律用絕對路徑（可用 `ADF_WORKDIR` 組出）。
- Python 用 `C:\code\2025-12-05-MacroMicro-Data\venv\Scripts\python.exe`（已有 requests、pandas、openpyxl、xlrd、curl_cffi、yfinance、bs4、lxml、pypdf、playwright），不得 pip install，設 `PYTHONUTF8=1`。不用 `uv run`（空目錄找不到 pyproject）。
- 四件產出：`report.md`（繁中、≥4000 bytes，標題 `## 結論`／`## 來源清單`／`## 實測`／`## 踩坑`／`## 建議抓法`）、`sources.csv`（欄位 `category,series,source,url,frequency,history_start,latest_date,access,method,tested,notes`；`access`=free/registration/paid）、`samples/*.csv`（第一欄 `date` ISO、≥10 列、欄名帶單位）、`probe_<主題>.py`（輸出到 `Path(__file__).parent/"samples"`，timeout=60，單源失敗不中斷）。API 型調研改用 `endpoints.csv`（見 mlit-api 範本）。
- 付費來源只列不抓並寫免費替代；不登入、不註冊、不繞驗證碼／Cloudflare；403 就記錄換源，可試 `curl_cffi impersonate="chrome"`。需金鑰的標 `registration` 且不要申請（本專案已有金鑰者除外，見 §4）。
- 數字附網址＋資料日期，推測要標明。
- 已知事實直接寫進 WP（FRED csv、Yahoo chart、CFTC Socrata、DBnomics、BIS API 等實測過的端點），並指向既有寫法參考 `C:\code\2025-12-05-MacroMicro-Data\analysis\澳元\scripts\fetch_data.py`、`...\analysis\鋁價\scripts\fetch_data.py`（絕對路徑）。
- 禁止段只禁破壞性行為並說理由（批量爬取、改工作區外檔案、推送）；請求用預算管（例如總請求 ≤300、間隔 ≥1 秒），不全面禁止連網。
- 寫入今天日期。需要查證論點時加 `claims.csv`（`claim_id,claim,verdict,evidence,source_url,as_of`，verdict 限 成立／部分成立／不成立／無法驗證，source_url 不可只有網域首頁）。

## 4. 金鑰
放專案根目錄 `.env`（已 gitignore）。WP 只寫「從 `.env` 讀 `<KEY名>`，不得印出或寫進任何產出」。`verify_wp.py` 要掃描 `.agent-run/out/` 比對金鑰值，外洩就 fail。**金鑰值不進對話、WP、日誌**；使用者貼的信件若含金鑰也別複述。

## 5. 派出與回收
1. 在 `analysis/<主題>` 下：`C:\code\2026-10-07-agent-dispatch-framework\taskq.cmd add wp/WP-<id>.md --kick`（批次用迴圈逐份 add；拒收訊息照做）。
2. 告知使用者 id，並 `CronCreate`（recurring，每小時，非 0/30 分，如 `17 * * * *`）。prompt 要完整寫：`taskq show <id>` → done 則讀 `DELIVERY.md`＋產出、確認 verify 通過與金鑰未外洩 → 寫 WN → 使用者已同意收件才 `taskq accept` → `CronDelete`；未完成就簡報；`needs_human` 看原因，改 WP 後 `taskq retry`（`--reset-attempts`）；唯讀任務若產出已齊但 verify 失敗，可用 `taskq rescue` 不重跑 agent 直接補驗。timer 只存在本 session，7 天失效，要告知。
3. 批次追蹤：`taskq list`，非 done 的逐一 `taskq show`，繁中簡報（狀態、第幾次 attempt、卡在哪、下一步）。
4. 不要自己寫 sleep 迴圈空等。

## 6. 收件與 WN
- `taskq accept <id>`：產出依 `.agent-dispatch.yaml` 複製到 `deliver_to/<id>/`，WP＋DELIVERY 歸檔到 `archive_tasks/<日期>-<id>/`。**不用再手動搬**。accept 前先報告交件結果（除非使用者已說「收」）。
- 收件後把 `deliver_to` 下的檔案與 `DELIVERY.md` 的 ⚠ 警告（若有）一起檢查，確認 `.agent-run/out` 內容符合 WP。
- WN 存專案根目錄 `WN-<YYYY-MM-DD>-<主題>.md`，繁中，固定結構：結論（先講）→ 來源／API 一覽 → 實測結果 → 踩坑 → 規約與限額 → 對 MacroMicro 可做的指標清單（序列名、來源、頻率、算法、難度）→ 未解疑問與下一步。批次則另寫一份「總結與追蹤」WN 整合各份（哪些成立、現在階段、機會、追蹤指標）。
- 引用 Worker 的數字前抽查：打開它給的網址或重跑 probe，不盲信 report；reviewer 發現的矛盾要在 WN 標出。
- 有未解疑問：派第二輪（新 id，如 `<id>-2`，body 帶上第一輪結論與待補問題），同樣起 timer。本專案慣例也會用 `_pro` 後綴做複查（如 `al-claims-companies_pro`）。

## 7. 常見故障
| 現象 | 處理 |
|---|---|
| 拒收：handoff 必填／ref 不存在 | 補 `handoff`，`ref` 用絕對路徑 |
| 拒收或 verify 失敗：找不到 verify 腳本 | verify 寫成 `…\venv\Scripts\python.exe` ＋腳本絕對路徑；scratch 的 cwd 是空目錄 |
| `needs_human`：agent 輸入路徑找不到 | WP 內用了相對路徑讀專案檔，改絕對路徑後 `taskq retry` |
| `needs_human`：工作目錄有檔案變更（舊版） | 2026-10-15 前的現象。現行 scratch 不比對；若仍出現，確認該任務真的是 `workspace: scratch` |
| 卡 `ready` | agy 額度不足會刻意等重置，`taskq kick` 試喚醒；同 workdir 的 inplace 任務會排隊，改 scratch |
| verify 一直失敗 | `taskq show` 看 verify 輸出尾段；多半是門檻太高（如 tested 列數）或 CSV 欄名不符，修 WP／verify 後 retry |
| 403／反爬 | 記入踩坑換來源，勿繞過 |
