# Cài / gỡ lịch chạy tự động (Task Scheduler) cho tu-dong.bat. Không cần quyền quản trị.
param([string]$Gio = "", [string]$BaoCao = "")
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
  Unregister-ScheduledTask -TaskName "ThreadsVideoBaoCao" -Confirm:$false -ErrorAction SilentlyContinue
  Write-Host "Da go lich chay tu dong va lich bao cao."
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

# Bao cao cuoi ngay qua Telegram
if ($BaoCao -eq "") { $BaoCao = Read-Host "Gio gui bao cao cuoi ngay qua Telegram (Enter = 21:30, khong = bo qua)" }
if ($BaoCao.Trim() -eq "") { $BaoCao = "21:30" }
if ($BaoCao.Trim().ToLower() -ne "khong") {
  $bc = Join-Path $root "bao-cao.bat"
  $a2 = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"`"$bc`" lich`"" -WorkingDirectory $root
  $t2 = New-ScheduledTaskTrigger -Daily -At $BaoCao
  $s2 = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
  Register-ScheduledTask -TaskName "ThreadsVideoBaoCao" -Trigger $t2 -Action $a2 -Settings $s2 -Force | Out-Null
  Write-Host "Da cai bao cao cuoi ngay luc $BaoCao"
}
