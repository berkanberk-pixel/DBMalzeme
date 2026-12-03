<#
.SYNOPSIS
  Register Windows Task Scheduler job for weekly Talep Kontrol data → GitHub Release backup.

.DESCRIPTION
  Run once on the domain ops PC (same class of machine as Sync-AktifFromGitHub).
  Default: every Sunday 22:00 local time (Europe/Istanbul on CEDAS PCs).

  Task user must already read UNC data paths and have GH_TOKEN (contents:write) in env.
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [string]$TaskName = 'TalepKontrol-Weekly-Data-Backup',
    [string]$OpsRepoRoot = 'C:\TalepKontrol-ops',
    [string]$TimeOfDay = '22:00',
    [ValidateSet('Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday')]
    [string]$DayOfWeek = 'Sunday',
    [switch]$AllowUnconfirmed,
    [switch]$Unregister
)

$ErrorActionPreference = 'Stop'

if ($Unregister) {
    if ($PSCmdlet.ShouldProcess($TaskName, 'Unregister-ScheduledTask')) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
        Write-Host "Removed task: $TaskName"
    }
    return
}

$script = Join-Path $OpsRepoRoot 'tools\data_backup\Backup-TalepDataToGitHub.ps1'
if (-not (Test-Path -LiteralPath $script)) {
    throw "Backup script not found: $script — clone/sync repo to $OpsRepoRoot first."
}

$arg = "-NoProfile -ExecutionPolicy Bypass -File `"$script`" -Mode Full"
if ($AllowUnconfirmed) {
    $arg += ' -AllowUnconfirmed'
}

$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arg
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $DayOfWeek -At $TimeOfDay
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Highest

if ($PSCmdlet.ShouldProcess($TaskName, 'Register-ScheduledTask')) {
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
        -Settings $settings -Principal $principal -Force `
        -Description 'Weekly UNC data folders → GitHub Release data-backup-YYYYMMDD (no secrets; not git history)'
    Write-Host "Registered: $TaskName ($DayOfWeek $TimeOfDay)"
    Write-Host "Ensure GH_TOKEN (contents:write) is set for this user. See docs/data-backup/OPS_RUNBOOK.md"
}
