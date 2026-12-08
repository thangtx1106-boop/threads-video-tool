@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set "PLAYWRIGHT_BROWSERS_PATH=%~dp0.venv\ms-playwright"
title Nghe lenh Telegram
rem De cua so nay mo: bam duyet tren Telegram la dang ngay. Mac dinh nghe 12 tieng.
".venv\Scripts\python.exe" src\bao_cao.py --nghe 720
pause
