# Runs the radar once and appends output to output/run.log.
# Used by the Windows scheduled task; can also be run by hand.
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
New-Item -ItemType Directory -Force -Path "$root\output" | Out-Null
$log = "$root\output\run.log"
"=== $(Get-Date -Format 'yyyy-MM-dd HH:mm') ===" | Out-File -Append -Encoding utf8 $log
$env:PYTHONIOENCODING = "utf-8"
& "$root\.venv\Scripts\python.exe" -m radar.main --backend claude-code --max-llm 25 --open *>&1 |
    Out-File -Append -Encoding utf8 $log
