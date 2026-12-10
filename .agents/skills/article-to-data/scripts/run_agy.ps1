# Wrapper that runs ONE headless agy task inside an Orca terminal.
# Called by dispatch_agy.ps1; argv is ASCII only. Non-ASCII paths are read from files in -Base.
#   <Base>\boot.md      : the instruction agy reads (UTF-8, may contain non-ASCII paths)
#   <Base>\workdir.txt  : the task folder to cd into (UTF-8)
#   <Base>\out\x.json   : agy JSON result      <Base>\out\err.txt : stderr
#   <Base>\out\rc.txt   : exit code            <Base>\.done       : written when the wrapper ends
param(
    [Parameter(Mandatory)] [string] $Base,
    [string] $Model = 'gemini-4-hydrogen-low',
    [switch] $DryRun
)
$ErrorActionPreference = 'Stop'
$rc = 1
try {
    if (-not (Test-Path "$Base\boot.md")) { throw "boot.md not found in $Base" }
    $work = (Get-Content "$Base\workdir.txt" -Raw -Encoding UTF8).Trim()
    if (-not (Test-Path -LiteralPath $work)) { throw "workdir not found: $work" }
    New-Item -ItemType Directory -Force "$Base\out" | Out-Null
    Set-Location -LiteralPath $work
    if ($DryRun) {
        Set-Content -Encoding ascii "$Base\out\x.json" '{"status":"SUCCESS","response":"DRYRUN"}'
        $rc = 0
    } else {
        # cmd /c keeps the redirected output UTF-8; -p must be the last agy argument.
        cmd /c "agy --model $Model --dangerously-skip-permissions --output-format json -p ""Read $Base\boot.md and follow it exactly."" > $Base\out\x.json 2> $Base\out\err.txt"
        $rc = $LASTEXITCODE
    }
} catch {
    Add-Content -Encoding utf8 "$Base\out\err.txt" "WRAPPER ERROR: $_"
    $rc = 1
} finally {
    Set-Content -Encoding ascii "$Base\out\rc.txt" $rc
    New-Item "$Base\.done" -ItemType File -Force | Out-Null
}
exit $rc
