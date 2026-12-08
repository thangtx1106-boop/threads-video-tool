@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set "PLAYWRIGHT_BROWSERS_PATH=%~dp0.venv\ms-playwright"
title Bao cao cuoi ngay
if not exist ".venv\Scripts\python.exe" (
  echo Hay chay start.bat mot lan truoc de cai dat.
  pause
  exit /b 1
)
if not exist "auto\log" mkdir "auto\log"
".venv\Scripts\python.exe" src\bao_cao.py %* > "auto\log\bao-cao.txt" 2>&1
type "auto\log\bao-cao.txt"
if /i not "%~1"=="lich" pause
