---
name: article-to-data
description: 本專案（MacroMicro-Data）專用：從財經文章或研究主題出發，做成可以持續觀察的公開數據。四個階段：(1) 文章分析，拆出論點、傳導鏈與指標表；(2) 整理每個指標的數據資訊與應用方式（官方來源、口徑、頻率、公布延遲、怎麼看、可不可抓）；(3) 寫數據取得爬蟲 fetch.py，預設用 orca 在本機平行派 agy（gemini-4-hydrogen-low）去找來源、抓資料；(4) 收件、交叉驗證、寫 WN。使用者說「分析這篇文章」「這篇文章用了哪些指標」「整理指標表」「這些指標抓得到嗎」「收集相關數據」「取得公開數據」「我之後要持續觀察」「寫爬蟲」「寫 fetch.py」「派 agy 去抓」「主持這個研究主題」「補第二輪」「檢查 r3 結果」，或在 analysis/<主題>/ 底下開新的數據研究時使用。只做其中一個階段也用這份。
---

# 文章 → 指標 → 可持續觀察的數據

使用者要的成品是**可以重跑的 `fetch.py` 加上長格式 CSV**，之後能持續更新觀察。一次性的文字報告、把文章數字抄成表格，都不是成品。

範例：`analysis/台灣資金結構與匯率背離/research/`（4 個任務）、`analysis/台股落底訊號/research/`（5 個任務）。

使用者可能只要其中一個階段（例如只要分析文章，或指標表已經有了只要派工）。從使用者要的那個階段開始，不要從頭重做。

## 資料夾結構

```
analysis/<主題>/
  素材/                  文章原文或摘要（有的話）
  指標清單.md            階段一、二的產出，之後持續更新
  research/
    _common.md           所有任務共用的規則（產物契約）
    r1-<ascii-name>/     一個任務一個資料夾，名稱只用英數與連字號
      prompt.md          任務內容
      fetch.py           可重跑、可增量
      series_r1.csv      長格式 date,series,value,unit
      series_catalog.csv
      events_r1.csv      事件型資料（有的話）
      raw/               原始回應快取
      report.md          來源、口徑、公布時間、指標可行性、缺口
      task.done          或 task.blocked
```

範本在這個 skill 的 `templates/`：`指標清單.md`、`_common.md`、`task-prompt.md`。

## 階段一：文章分析

產出 `analysis/<主題>/指標清單.md` 的第 1 到 3 節。

1. 讀完所有文章，寫出每篇的主張，以及文章之間一致、互補、矛盾的地方。
2. 畫出傳導鏈（因果箭頭），每一段對應到指標。沒有指標能驗證的環節要標出來，這通常是論點最弱的地方。
3. 列指標表：指標、文中數字與所屬期間、來源文章、性質、觀測意義。
   - 性質分三種：文章引用的官方數字、作者估算的數字、沒有數字的說法。後兩種多半沒有公開數列，先標出來，使用者才知道哪些觀察不到。
   - 協議金額、政策公告是事件，不是數列，另外標記。
4. 文章數字只是「要去查的對象」。這個階段不判斷文章對錯。

指標表先給使用者看過再往下做。指標有沒有漏、分組合不合理，由使用者決定。

## 階段二：數據資訊與應用方式

產出 `指標清單.md` 第 4 節，並把指標分成任務包。

1. **先查本機已經有什麼**，有的直接重用端點，不要讓 agent 重找：
   - `analysis/*/research/*/fetch.py` 與 `series_catalog.csv`（用 Grep 搜機構名稱或網域）
   - 專案根目錄的 `get_*.py`、`data/`、根目錄的 `WN-*.md`
2. 每個指標填：series 代碼、官方來源與口徑、頻率、公布延遲、可行性、怎麼看、搭配哪個指標一起看、什麼情況代表論點不成立。
   - 可行性在還沒實測前寫「待確認」。不要憑印象寫「可抓」，交給階段三的 agent 實測後回填。
   - 「怎麼看」要具體：看水位、看變化量、還是看轉折；和哪個數列放在一起才有意義。
3. 分任務包：3 到 5 個，按資料來源機構分組（同一個機構的 API 放同一包），每包 5 到 10 個數列。任務之間不共用檔案，才能平行跑。
4. 寫 `research/_common.md`（從範本複製，填主題與今天日期）與每個任務的 `prompt.md`。
   - prompt 裡所有路徑寫絕對路徑。
   - 每份 prompt 最後一定要有「指標可行性確認」一節，把這個任務負責的指標逐項列出，要求 agent 在 `report.md` 回報可抓／部分可抓／抓不到。
   - 允許計算衍生值的地方要明講（例如「本項允許計算月增額」），否則共通規則禁止衍生計算。

## 階段三：寫爬蟲（派 agy）

### 模型與執行位置

- 預設 `gemini-4-hydrogen-low`，在本機跑。**使用者當次指定的模型與 effort 優先**，高於 README 或舊 prompt 裡寫的。
- 使用者沒提遠端就是本機。遠端（Mac mini、old_PC）的做法見全域 skill `orca-claude-subagent` 的 R8。
- 任務很小（一兩個數列、來源已知）時自己直接寫 `fetch.py`，不必派工。

### 派工

用 skill 內的腳本，不要現場拼 wrapper。上次現場拼的 wrapper 出過變數沒展開、反斜線被吃掉的問題，4 個終端全部 exit 1。

```powershell
$S = '<本次 session 的 scratchpad>\a2d-<主題的英文代稱>'     # 只能是 ASCII、不能有空白
& .agents\skills\article-to-data\scripts\dispatch_agy.ps1 `
    -ResearchDir 'C:\code\2025-12-05-MacroMicro-Data\analysis\<主題>\research' `
    -Tasks r1-xxx,r2-yyy,r3-zzz -ScratchRoot $S
```

- 每個任務開一個 Orca 終端，印出 handle。中文路徑寫在 `boot.md` 與 `workdir.txt` 裡，argv 只有 ASCII。
- `-Model` 換模型；`-Round 2` 派第二輪；`-BootText` 追加一句指示；`-DryRun` 不呼叫 agy，只測流程（不花額度）。
- 接著對每個 handle 等待，可以平行發出：

```bash
orca terminal wait --terminal <handle> --for exit --timeout-ms 900000 --json
```

Bash 工具的 timeout 要跟著設長。`wait` 逾時不代表失敗，終端還在就再等一次。

### 收件

**exit 0 不等於完成。** 每次都跑收件腳本：

```powershell
& .agents\skills\article-to-data\scripts\collect.ps1 -ResearchDir '<...>\research' -Tasks r1-xxx,r2-yyy,r3-zzz -ScratchRoot $S
```

它是唯讀的，會列出：wrapper 的 rc、agy 的 status 與 error、`task.done`／`task.blocked`、raw 檔數、每個 series 的列數與起訖日、主鍵重複數、任務資料夾最後一次寫入檔案的時間（3 分鐘內有寫入就視為還有 fetch 在跑），以及和上次檢查相比的增量。

回補程序常用相對路徑啟動（`python fetch.py --start ...`），命令列裡沒有任務名稱，所以用檔案寫入時間判斷，不用程序名稱找。

判定規則：

| 情況 | 處理 |
|---|---|
| rc=0、status=SUCCESS、有 `task.done`、列數與起訖日合理 | 收件，讀 `report.md` |
| 沒有 `task.done` | 不算完成，即使 rc=0 |
| agy 結束了，但它啟動的 python 回補還在跑 | 還沒完成。隔幾分鐘再跑一次 `collect.ps1` 看增量 |
| 回補在跑，但 rows 與 raw 的增量都是 0 | 卡住了，要處理（看 `fetch.log`，修 `fetch.py` 或重派） |
| CSV 很小、起訖日只有幾天，但 raw 有上千個檔 | `fetch.py` 是跑完才寫 CSV，或回補沒跑完。不收件 |
| 有 `task.done` 但 0 列 | 當成失敗 |
| rc=1 且 `x.json` 是空的 | wrapper 或 agy 啟動失敗。先看 `err.txt`，不要直接重啟 |

啟動失敗時的順序：看 `err.txt` → 用 `-DryRun` 派一個任務確認流程 → 再派真的。不要連續盲目重啟。

### 補第 N 輪

第一輪常見的未完成項目：需要逐期解析檔案的（標售結果 ODT／PDF）、要從個別機構檔案拆出來的、彙總表只留最近幾期的。

1. 在該任務的 `prompt.md` **最後追加**「第 N 輪補充」一節（範本在 `task-prompt.md` 的註解裡）。不改前面的內容。
2. 寫清楚：第一輪 report 指出的入口網址、每一期要哪些欄位、series 命名、驗收條件。要求新增 series，不改既有代碼與數值。
3. `dispatch_agy.ps1 -Tasks <該任務> -Round N` 派新的 agy。
4. 收件時加 `-Round N`，確認新 series 出現，而且舊 series 的列數沒有減少。

## 階段四：交叉驗證與整合

1. 把各任務 `report.md` 的 `## 指標可行性` 彙整回 `指標清單.md` 第 4 節，「待確認」全部換成實測結果。
2. 自己抽查：每個任務挑 2 到 3 個數字回官方網頁核對。agent 的回報在核對前要標明「agent 回報，尚未獨立核對」。
3. 文章數字和官方數字不同時，填第 5 節口徑差異表。常見原因：上市與上櫃合計、全體銀行與本國銀行、中央政府與各級政府、月底值與月均值、不同機構的統計（央行與金管會）。原因沒查清楚前不判定文章對錯。
4. 抓不到的指標填第 6 節，寫替代觀察方式。
5. 使用者要總結時寫 WN（專案根目錄，`WN-YYYY-MM-DD-主題.md`）。

回報給使用者時，開頭先講：幾個指標可抓、幾個部分、幾個抓不到，以及哪些任務還沒完成。

## 之後的持續觀察

每個任務資料夾執行 `venv\Scripts\python.exe fetch.py`（設 `PYTHONUTF8=1`）就會增量更新。要定時跑時用全域 skill `cron-task`。

## 規則與踩過的坑

- **不要碰別人的 agy。** 機器上常有其他工作的 `agy.exe` 在跑（實測同時 16 個也不影響新的啟動）。不要因為自己的任務失敗就殺 agy 程序。
- **刪除要小心。** shell 裡 `rm` 的路徑含變數時用 `"${VAR:?}/..."`，或直接用腳本。暫存檔放 session 的 scratchpad，不放 `/tmp`，也不放進專案。
- **使用者中途改需求時，先停下來照新的做**，不要繼續完成上一個動作。重啟或刪除前先做唯讀檢查並回報現況。
- 派工會花 agy 額度。同一批任務重派前，先確認上一批真的失敗了，而不是還在跑。
- `fetch.py` 的長回補用 `launch_hidden.ps1`，不用 `run_in_background`（見全域 CLAUDE.md）。
- 和 `project-dispatch` 的差別：那份是用 ADF taskq 派唯讀調研；這份用 orca 派 agy 直接在任務資料夾裡寫 `fetch.py` 與資料。
