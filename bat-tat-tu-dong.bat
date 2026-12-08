@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
title Bat / tat tu dong
".venv\Scripts\python.exe" tools\bat_tat.py %*
timeout /t 5 >nul
