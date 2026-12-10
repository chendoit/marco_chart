# Read-only acceptance check for dispatched tasks. Never deletes or kills anything.
# Usage:
#   & .agents\skills\article-to-data\scripts\collect.ps1 -ResearchDir '<...>\research' -Tasks r1-xxx,r2-yyy `
#       -ScratchRoot '<same as dispatch>' [-Round 1]
# Prints per task: wrapper rc, agy status/error, task.done/blocked, raw file count, CSV rows,
# per-series row count and first/last date, and fetch processes still alive.
# Keeps a snapshot in ScratchRoot and prints the delta against the previous run:
# "delta 0" on rows AND raw files while a fetch is supposed to be running means it is stuck.
param(
    [Parameter(Mandatory)] [string]   $ResearchDir,
    [Parameter(Mandatory)] [string[]] $Tasks,
    [Parameter(Mandatory)] [string]   $ScratchRoot,
    [int] $Round = 1
)
$snapFile = Join-Path $ScratchRoot '_collect_snapshot.json'
$prev = @{}
if (Test-Path $snapFile) { (Get-Content $snapFile -Raw | ConvertFrom-Json).PSObject.Properties | ForEach-Object { $prev[$_.Name] = $_.Value } }
$now = @{}
"checked at " + (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')

foreach ($t in $Tasks) {
    $work = Join-Path $ResearchDir $t
    $base = Join-Path $ScratchRoot ("{0}-round{1}" -f $t, $Round)
    ""
    "===== $t ====="
    $rc = if (Test-Path "$base\out\rc.txt") { (Get-Content "$base\out\rc.txt" -Raw).Trim() } else { '(none: wrapper not finished)' }
    $status = '(no x.json)'; $err = ''
    if ((Test-Path "$base\out\x.json") -and (Get-Item "$base\out\x.json").Length -gt 0) {
        try { $j = Get-Content "$base\out\x.json" -Raw -Encoding UTF8 | ConvertFrom-Json; $status = $j.status; $err = $j.error }
        catch { $status = '(x.json unparsable)' }
    }
    $errLen = if (Test-Path "$base\out\err.txt") { (Get-Item "$base\out\err.txt").Length } else { 0 }
    "wrapper rc=$rc | agy status=$status | agy error=$err | err.txt bytes=$errLen"
    $done = Test-Path -LiteralPath (Join-Path $work 'task.done')
    $blocked = Test-Path -LiteralPath (Join-Path $work 'task.blocked')
    "task.done=$done | task.blocked=$blocked | fetch.py=$(Test-Path -LiteralPath (Join-Path $work 'fetch.py')) | report.md=$(Test-Path -LiteralPath (Join-Path $work 'report.md'))"
    if ($done) { Get-Content -LiteralPath (Join-Path $work 'task.done') -Encoding UTF8 -TotalCount 5 | ForEach-Object { "  done> $_" } }

    $rawDir = Join-Path $work 'raw'
    $rawCount = if (Test-Path -LiteralPath $rawDir) { @(Get-ChildItem -LiteralPath $rawDir -Recurse -File).Count } else { 0 }
    $rows = 0
    foreach ($csv in Get-ChildItem -LiteralPath $work -Filter 'series_*.csv' -File -ErrorAction SilentlyContinue) {
        if ($csv.Name -eq 'series_catalog.csv') { continue }
        $data = Import-Csv -LiteralPath $csv.FullName -Encoding UTF8
        $rows += @($data).Count
        "  $($csv.Name): $(@($data).Count) rows, $([math]::Round($csv.Length/1KB,1)) KB"
        $dup = @($data | Group-Object date, series | Where-Object Count -gt 1).Count
        if ($dup) { "  !! duplicate (date,series) keys: $dup" }
        $data | Group-Object series | Sort-Object Name | ForEach-Object {
            $d = $_.Group.date | Sort-Object
            "    {0,-45} n={1,-6} {2} .. {3}" -f $_.Name, $_.Count, $d[0], $d[-1]
        }
    }
    $p = $prev[$t]
    $dRows = if ($p) { $rows - $p.rows } else { 'n/a' }
    $dRaw = if ($p) { $rawCount - $p.raw } else { 'n/a' }
    "rows=$rows (delta $dRows) | raw files=$rawCount (delta $dRaw)"
    $now[$t] = @{ rows = $rows; raw = $rawCount }

    # A backfill started as "python fetch.py" has no task name in its command line, so activity is
    # detected by the newest file write inside the task folder instead of by process lookup.
    $newest = Get-ChildItem -LiteralPath $work -Recurse -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime | Select-Object -Last 1
    $idleMin = if ($newest) { [math]::Round(((Get-Date) - $newest.LastWriteTime).TotalMinutes, 1) } else { 9999 }
    $active = $idleMin -lt 3
    "last file write: $($newest.Name) at $($newest.LastWriteTime.ToString('HH:mm:ss')) ($idleMin min ago)" + $(if ($active) { '  !! still being written - a fetch is running' } else { '' })
    $procs = @(if ($active) { 1 })

    $verdict = 'OK'
    if ($rc -ne '0' -or $status -ne 'SUCCESS') { $verdict = 'CHECK (rc/status)' }
    if (-not $done) { $verdict = if ($blocked) { 'BLOCKED' } else { 'INCOMPLETE (no task.done)' } }
    if ($procs.Count) { $verdict = 'RUNNING (files written in the last 3 minutes)' }
    if ($done -and $rows -eq 0) { $verdict = 'SUSPECT (task.done but 0 rows)' }
    "VERDICT: $verdict"
}
New-Item -ItemType Directory -Force $ScratchRoot | Out-Null
$now | ConvertTo-Json | Set-Content -Encoding utf8 $snapFile
