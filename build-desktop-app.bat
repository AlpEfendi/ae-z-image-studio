@echo off
rem AE Z-Image Studio desktop app (Rust + Tauri): builds "AE Z-Image Studio.exe" in this folder.
rem The setup program for other computers is built by studio\installer\make-release.ps1.
rem Needs Rust (https://rustup.rs) and Node.js. The exe runs the same Python Studio; it does not replace it.
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
set "PATH=%USERPROFILE%\.cargo\bin;%PATH%"
where cargo >nul 2>nul || (echo [HATA] Rust bulunamadi. Kurun: winget install Rustlang.Rustup& exit /b 1)
where npm >nul 2>nul || (echo [HATA] Node.js bulunamadi.& exit /b 1)
pushd studio\desktop
if not exist node_modules (call npm install --no-audit --no-fund || (popd & exit /b 1))
call npx tauri build || (popd & echo [HATA] Derleme basarisiz. & exit /b 1)
popd
copy /y "studio\desktop\target\release\AE Z-Image Studio.exe" "AE Z-Image Studio.exe" >nul || exit /b 1
echo.
echo HAZIR: "AE Z-Image Studio.exe" (cift tiklayin)
exit /b 0
