# Schedules deploy\daily_windows.ps1 for the current user: at login and every day at 08:15.
# If the PC is off or asleep at 08:15, Windows runs it as soon as it can.
# Install:  powershell -ExecutionPolicy Bypass -File deploy\install_windows_schedule.ps1
# Run now:  Start-ScheduledTask -TaskName MandiPriceTrackerDaily
# Remove:   Unregister-ScheduledTask -TaskName MandiPriceTrackerDaily
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$script = Join-Path $PSScriptRoot 'daily_windows.ps1'
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name

$action = New-ScheduledTaskAction -Execute 'powershell.exe' -WorkingDirectory $project `
    -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`""
$atLogin = New-ScheduledTaskTrigger -AtLogOn -User $user
$atLogin.Delay = 'PT1M'
$daily = New-ScheduledTaskTrigger -Daily -At '08:15'
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -RunOnlyIfNetworkAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2)
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName 'MandiPriceTrackerDaily' -Action $action -Trigger $atLogin, $daily `
    -Settings $settings -Principal $principal -Force `
    -Description 'Loads daily mandi prices into MotherDuck for the Mandi Price Tracker app.' | Out-Null
Write-Output "Scheduled at login and daily at 08:15. Log: $project\logs\daily.log"
