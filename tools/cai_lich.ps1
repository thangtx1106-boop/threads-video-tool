# Cài / gỡ lịch chạy tự động (Task Scheduler) cho tu-dong.bat. Không cần quyền quản trị.
param([string]$Gio = "")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$name = "ThreadsVideoTuDong"
if ($Gio -eq "") {
  Write-Host "Nhap cac gio chay trong ngay, cach nhau bang dau cach. Vi du: 08:00 12:00 19:30"
  Write-Host "Nhap  tat  de go lich."
  $Gio = Read-Host "Gio chay"
}
if ($Gio.Trim() -eq "") { $Gio = "08:00 12:00 19:30" }
if ($Gio.Trim().ToLower() -eq "tat") {
  Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue
  Write-Host "Da go lich chay tu dong."
  exit 0
}
$triggers = @()
foreach ($g in ($Gio -split "\s+" | Where-Object { $_ })) { $triggers += New-ScheduledTaskTrigger -Daily -At $g }
$bat = Join-Path $root "tu-dong.bat"
$action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"`"$bat`" lich`"" -WorkingDirectory $root
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 2)
Register-ScheduledTask -TaskName $name -Trigger $triggers -Action $action -Settings $settings -Force | Out-Null
Write-Host "Da cai lich: moi ngay luc $Gio"
Write-Host "May tinh can dang bat va da dang nhap Windows vao cac gio do (bo lo thi se chay bu khi bat may)."
