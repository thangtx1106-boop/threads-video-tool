@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
title Studio video thread
set PY=python
where python >nul 2>nul || set PY=py
%PY% --version >nul 2>nul || (
  echo Chua co Python. Hay cai Python 3.12 tu https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^) roi chay lai file nay.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo Dang tao moi truong Python lan dau...
  %PY% -m venv .venv
)
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements-local.txt
if not exist ".venv\chromium-ok" (
  echo Dang tai trinh duyet de lay binh luan Threads...
  ".venv\Scripts\python.exe" -m playwright install chromium && echo ok> ".venv\chromium-ok"
)
".venv\Scripts\python.exe" tools\setup_fonts.py
".venv\Scripts\python.exe" server.py
pause
