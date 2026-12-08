@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set "PLAYWRIGHT_BROWSERS_PATH=%~dp0.venv\ms-playwright"
title Tu dong lay bai va dang video
if not exist ".venv\Scripts\python.exe" (
  echo Hay chay start.bat mot lan truoc de cai dat.
  pause
  exit /b 1
)
set NOPAUSE=
set ARGS=%*
if /i "%~1"=="lich" (
  set NOPAUSE=1
  set ARGS=--scheduled
)
if not exist "auto\log" mkdir "auto\log"
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd-HHmm"') do set STAMP=%%i
echo Dang tim bai hot, tao video va dang... (co the mat vai phut)
".venv\Scripts\python.exe" src\auto_run.py %ARGS% > "auto\log\%STAMP%.txt" 2>&1
type "auto\log\%STAMP%.txt"
if not defined NOPAUSE pause
