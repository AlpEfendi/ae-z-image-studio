@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
title Z-Image Studio
set "VPY=%~dp0studio\.venv\Scripts\python.exe"
if not exist "%VPY%" (
  echo Z-Image Studio henuz kurulmamis. Once setup-studio.bat dosyasini calistirin.
  pause
  exit /b 1
)
"%VPY%" "studio\backend\launcher.py" start
if errorlevel 3 (
  echo.
  echo Studio bu pencereye bagli calisiyor. Kapatmak icin bu pencereyi kapatin veya stop-studio.bat kullanin.
  pause >nul
  exit /b 0
)
if errorlevel 1 (
  echo.
  echo Baslatma basarisiz. Log: studio\logs\server.out.log ve studio\logs\studio.log
  pause
  exit /b 1
)
timeout /t 3 /nobreak >nul
exit /b 0
