@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set "PLAYWRIGHT_BROWSERS_PATH=%~dp0.venv\ms-playwright"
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
rem Moi lan mo deu kiem tra trinh duyet (nhanh neu da co; tu tai lai khi Playwright duoc cap nhat)
".venv\Scripts\python.exe" -m playwright install chromium chromium-headless-shell
".venv\Scripts\python.exe" tools\setup_fonts.py
".venv\Scripts\python.exe" server.py
pause
