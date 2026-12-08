@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
title Ket noi tai khoan TikTok / YouTube / Telegram
if not exist ".venv\Scripts\python.exe" (
  echo Hay chay start.bat mot lan truoc de cai dat.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" tools\ket_noi.py %*
pause
