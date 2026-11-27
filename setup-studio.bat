@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
title Z-Image Studio - Kurulum
echo.
echo  ==========================================
echo   Z-Image Studio - Kurulum / Setup
echo  ==========================================
echo.

set "VENV=%~dp0studio\.venv"
set "VPY=%VENV%\Scripts\python.exe"

echo [1/5] Python kontrol ediliyor...
set "PY="
where py >nul 2>nul
if not errorlevel 1 py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul && set "PY=py -3"
if defined PY goto :have_py
where python >nul 2>nul
if not errorlevel 1 python -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul && set "PY=python"
if defined PY goto :have_py
echo [HATA] Python 3.10 veya ustu bulunamadi. https://www.python.org adresinden kurun ve tekrar deneyin.
goto :fail
:have_py
for /f "delims=" %%v in ('%PY% -c "import sys; print(sys.version.split()[0])"') do echo       Python %%v bulundu.

echo [2/5] Izole Python ortami hazirlaniyor (studio\.venv) - sistem Python'u degistirilmez...
if exist "%VPY%" goto :have_venv
%PY% -m venv "%VENV%"
if errorlevel 1 (
  echo [HATA] Sanal ortam olusturulamadi.
  goto :fail
)
:have_venv
"%VPY%" -m pip install --disable-pip-version-check -q --upgrade pip
"%VPY%" -m pip install --disable-pip-version-check -q -r "studio\backend\requirements.txt"
if errorlevel 1 (
  echo [HATA] Python paketleri kurulamadi. Internet baglantinizi kontrol edip tekrar deneyin.
  goto :fail
)
echo       Python paketleri hazir.

echo [3/5] Arayuz hazirlaniyor...
where npm >nul 2>nul
if errorlevel 1 goto :no_node
pushd "studio\frontend"
call npm ci --no-audit --no-fund --loglevel=error
if errorlevel 1 call npm install --no-audit --no-fund --loglevel=error
if errorlevel 1 (
  popd
  goto :node_failed
)
call npm run build
if errorlevel 1 (
  popd
  goto :node_failed
)
popd
echo       Arayuz derlendi (production build).
goto :verify
:node_failed
echo [UYARI] Arayuz derlenemedi; hazir derlenmis surum kullanilacak.
:no_node
if exist "studio\frontend\dist\index.html" (
  echo       Node.js bulunamadi veya derleme yapilmadi; hazir derlenmis arayuz kullanilacak.
  goto :verify
)
echo [HATA] Node.js bulunamadi ve hazir arayuz da yok. https://nodejs.org adresinden Node.js LTS kurun.
goto :fail

:verify
echo [4/5] Model ve motor dosyalari dogrulaniyor (indirme yapilmaz)...
"%VPY%" "studio\backend\verify.py"
if errorlevel 1 (
  echo [UYARI] Bazi dosyalar eksik. Studio acilir ama uretim calismayabilir.
)

echo [5/5] Masaustu ve Baslat menusu kisayolu
choice /C EH /N /T 30 /D H /M "      (30 sn icinde secim yapilmazsa Hayir) Masaustune ve Baslat menusune 'Z-Image Studio' kisayolu olusturulsun mu? [E/H]: "
if errorlevel 2 goto :done
call "%~dp0create-shortcut.bat" /quiet
if errorlevel 1 (echo [UYARI] Kisayol olusturulamadi.) else (echo       Kisayol olusturuldu.)

:done
echo.
echo  KURULUM TAMAM. Baslatmak icin: start-studio.bat
echo.
timeout /t 30
exit /b 0

:fail
echo.
echo  Kurulum tamamlanamadi. Yukaridaki mesaji okuyun.
echo.
pause
exit /b 1
