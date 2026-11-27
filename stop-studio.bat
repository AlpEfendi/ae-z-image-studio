@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
title Z-Image Studio - Durdur
set "VPY=%~dp0studio\.venv\Scripts\python.exe"
if not exist "%VPY%" (
  echo Z-Image Studio kurulu degil.
  exit /b 0
)
"%VPY%" "studio\backend\launcher.py" stop
timeout /t 3 /nobreak >nul
