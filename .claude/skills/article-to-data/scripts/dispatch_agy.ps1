# Launch one local headless agy per task folder, in parallel, each in its own Orca terminal.
# Usage (PowerShell tool):
#   & .agents\skills\article-to-data\scripts\dispatch_agy.ps1 `
#       -ResearchDir 'C:\code\2025-12-05-MacroMicro-Data\analysis\<topic>\research' `
#       -Tasks r1-xxx,r2-yyy -ScratchRoot '<session scratchpad>\a2d-<topic-ascii>'
# Optional: -Model gemini-4-hydrogen-low  -Round 2  -BootText '<extra instruction>'  -DryRun
# Then wait on each handle:  orca terminal wait --terminal <handle> --for exit --timeout-ms 900000 --json
param(
    [Parameter(Mandatory)] [string]   $ResearchDir,
    [Parameter(Mandatory)] [string[]] $Tasks,
    [Parameter(Mandatory)] [string]   $ScratchRoot,
    [string] $Model = 'gemini-4-hydrogen-low',
    [int]    $Round = 1,
    [string] $BootText = '',
    [switch] $DryRun
)
$ErrorActionPreference = 'Stop'
if ($ScratchRoot -match '[^\x21-\x7E]') { throw "ScratchRoot must be ASCII without spaces: $ScratchRoot" }
$runner = Join-Path $PSScriptRoot 'run_agy.ps1'
if ($runner -match '[^\x21-\x7E]') { throw "runner path must be ASCII without spaces: $runner" }
$utf8 = New-Object System.Text.UTF8Encoding($false)

foreach ($t in $Tasks) {
    if ($t -match '[^A-Za-z0-9_-]') { throw "task name must be ASCII [A-Za-z0-9_-]: $t" }
    $work = Join-Path $ResearchDir $t
    if (-not (Test-Path -LiteralPath (Join-Path $work 'prompt.md'))) { throw "prompt.md missing: $work" }
    $base = Join-Path $ScratchRoot ("{0}-round{1}" -f $t, $Round)
    New-Item -ItemType Directory -Force (Join-Path $base 'out') | Out-Null
    # clear leftovers of a previous attempt so a stale rc/.done is never read as success
    foreach ($f in 'out\rc.txt', 'out\x.json', 'out\err.txt', '.done', 'handle.txt') {
        $p = Join-Path $base $f
        if (Test-Path $p) { Remove-Item $p -Force }
    }
    $workFwd = $work -replace '\\', '/'
    $boot = "Read $workFwd/prompt.md and follow it exactly. It tells you to read _common.md first; obey both."
    if ($Round -gt 1) {
        $boot += " This is round $Round`: do the section for round $Round in prompt.md, keep every existing series and file, then overwrite task.done."
    }
    if ($BootText) { $boot += " $BootText" }
    [IO.File]::WriteAllText((Join-Path $base 'boot.md'), $boot, $utf8)
    [IO.File]::WriteAllText((Join-Path $base 'workdir.txt'), $work, $utf8)

    $cmd = "pwsh -NoProfile -File $runner -Base $base -Model $Model"
    if ($DryRun) { $cmd += ' -DryRun' }
    # --command is typed into the terminal's shell; without the trailing exit the shell stays
    # open and `orca terminal wait --for exit` never returns.
    $cmd += '; exit $LASTEXITCODE'
    $json = orca terminal create --worktree active --shell pwsh.exe --title "agy-$t" --command $cmd --json
    if ($LASTEXITCODE -ne 0) { throw "orca terminal create failed for $t`: $json" }
    $handle = ([regex]::Match(($json -join ' '), 'term_[0-9a-f-]+')).Value
    if (-not $handle) { throw "no terminal handle in orca output for $t`: $json" }
    Set-Content -Encoding ascii (Join-Path $base 'handle.txt') $handle
    "{0}  handle={1}  base={2}" -f $t, $handle, $base
}
