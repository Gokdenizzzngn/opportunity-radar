# Registers a Windows scheduled task that runs the radar every day.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\install_task.ps1 [-Time 09:00]
# Remove: Unregister-ScheduledTask -TaskName OpportunityRadar -Confirm:$false
param([string]$Time = "09:00")
$script = Join-Path $PSScriptRoot "run_daily.ps1"
$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`""
$trigger = New-ScheduledTaskTrigger -Daily -At $Time
# StartWhenAvailable: if the PC was off at $Time, run as soon as it is on.
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 2)
Register-ScheduledTask -TaskName "OpportunityRadar" -Action $action -Trigger $trigger `
    -Settings $settings -Description "Daily remote-job radar (Claude Code backend)" -Force | Out-Null
Write-Host "Scheduled 'OpportunityRadar' daily at $Time."
