@echo off
setlocal EnableExtensions
if "%~1"==":main" goto :main
chcp 65001 >nul
cd /d "%~dp0"
title Z-Image - Blackwell (sm_120) + cuDNN motor derlemesi
set "LOG=%~dp0build-sm120-cudnn.log"
echo Z-Image - Blackwell (sm_120) + cuDNN motor derlemesi> "%LOG%"
echo Tum cikti ayni zamanda engines\build-sm120-cudnn.log dosyasina yazilir.
echo bin\ ve engines\sm120 klasorlerine DOKUNULMAZ; sonuc engines\sm120-cudnn\bin klasorune yazilir.
echo.
call "%~f0" :main 2>&1 | powershell -NoProfile -Command "$input | ForEach-Object { $_; Add-Content -LiteralPath '%LOG%' -Value $_ -Encoding UTF8 }"
echo.
if exist "%~dp0sm120-cudnn\bin\sd-cli.exe" (
  echo  DERLEME TAMAM: engines\sm120-cudnn\bin\sd-cli.exe
) else (
  echo  Derleme tamamlanamadi. Ayrintilar: engines\build-sm120-cudnn.log
)
echo.
pause
exit /b 0

:main
cd /d "%~dp0"
set "SRC=%~dp0src\sdcpp"
set "BUILD=%~dp0src\build-sm120-cudnn"
set "OUT=%~dp0sm120-cudnn\bin"
set "DL=%~dp0downloads"
set "CUDNN_ZIP=cudnn-windows-x86_64-9.28.1.4_cuda13-archive.zip"
set "CUDNN_URL=https://developer.download.nvidia.com/compute/cudnn/redist/cudnn/windows-x86_64/%CUDNN_ZIP%"
set "CUDNN_SHA=5963a8776803a2c3772a5b71ecbb27cba81977321612f5d794c0468af4e5e66b"
set "CUDNN_DIR=%~dp0cudnn\cudnn-windows-x86_64-9.28.1.4_cuda13-archive"

if not exist "%SRC%\.zimage_patched" (
  echo [HATA] Once build-sm120.bat calistirilmali; yamali kaynak kodu bulunamadi.
  exit /b 1
)

echo [1/5] Visual Studio ve CUDA ortami...
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
set "VSDIR="
if exist "%VSWHERE%" for /f "usebackq delims=" %%i in (`"%VSWHERE%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VSDIR=%%i"
if not defined VSDIR (echo [HATA] Visual Studio Build Tools bulunamadi & exit /b 1)
call "%VSDIR%\VC\Auxiliary\Build\vcvars64.bat" >nul
set "PATH=%CUDA_PATH%\bin;%PATH%"
where cmake >nul 2>nul || (echo [HATA] CMake bulunamadi & exit /b 1)
where ninja >nul 2>nul || (echo [HATA] Ninja bulunamadi & exit /b 1)

echo [2/5] NVIDIA cuDNN 9.28.1 (CUDA 13) indiriliyor - yaklasik 1.3 GB...
echo       Lisans: https://docs.nvidia.com/deeplearning/cudnn/backend/latest/reference/eula.html
if exist "%CUDNN_DIR%\include\cudnn.h" (echo       Daha once acilmis. & goto :have_cudnn)
if not exist "%DL%" mkdir "%DL%"
if exist "%DL%\%CUDNN_ZIP%" goto :verify
curl.exe -L --fail --retry 3 -C - -o "%DL%\%CUDNN_ZIP%.part" "%CUDNN_URL%" || (echo [HATA] Indirme basarisiz; tekrar calistirirsaniz kaldigi yerden devam eder. & exit /b 1)
move /y "%DL%\%CUDNN_ZIP%.part" "%DL%\%CUDNN_ZIP%" >nul
:verify
echo       sha256 dogrulaniyor...
set "GOT="
for /f "skip=1 tokens=* delims=" %%h in ('certutil -hashfile "%DL%\%CUDNN_ZIP%" SHA256 ^| findstr /v /c:"CertUtil"') do if not defined GOT set "GOT=%%h"
set "GOT=%GOT: =%"
if /i not "%GOT%"=="%CUDNN_SHA%" (
  echo [HATA] sha256 uyusmuyor: %GOT%
  del "%DL%\%CUDNN_ZIP%"
  exit /b 1
)
echo       sha256 dogru.
if not exist "%~dp0cudnn" mkdir "%~dp0cudnn"
tar -xf "%DL%\%CUDNN_ZIP%" -C "%~dp0cudnn" || (echo [HATA] Arsiv acilamadi & exit /b 1)
:have_cudnn
set "CUDNN_LIB="
for /f "delims=" %%l in ('dir /s /b "%CUDNN_DIR%\lib\cudnn.lib" 2^>nul') do if not defined CUDNN_LIB set "CUDNN_LIB=%%l"
if not defined CUDNN_LIB (echo [HATA] cudnn.lib bulunamadi & exit /b 1)
echo       cudnn.lib: %CUDNN_LIB%

echo [3/5] Derleniyor (sm_120 + cuDNN F32 conv2d)...
cmake -S "%SRC%" -B "%BUILD%" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSD_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=120 -DGGML_NATIVE=OFF -DGGML_BACKEND_DL=ON -DSD_BUILD_SHARED_LIBS=ON -DSD_BUILD_SHARED_GGML_LIB=ON -DSD_WEBP=OFF -DSD_WEBM=OFF -DSD_BUILD_EXAMPLES=ON -DGGML_BUILD_TESTS=OFF -DSD_CUDA_CUTLASS_PATH= -DGGML_CUDA_CUDNN_CONV2D_F32=ON "-DCUDNN_INCLUDE_DIR=%CUDNN_DIR%\include" "-DCUDNN_LIBRARY=%CUDNN_LIB%" || exit /b 1
cmake --build "%BUILD%" --target sd-cli sd-server stable-diffusion ggml ggml-base ggml-cpu ggml-cuda || exit /b 1

echo [4/5] Motor klasoru hazirlaniyor: engines\sm120-cudnn\bin
if not exist "%OUT%" mkdir "%OUT%"
copy /y "%BUILD%\bin\*.exe" "%OUT%\" >nul
copy /y "%BUILD%\bin\*.dll" "%OUT%\" >nul
for %%d in ("%CUDA_PATH%\bin" "%CUDA_PATH%\bin\x64") do (
  if exist "%%~d\cudart64_*.dll" copy /y "%%~d\cudart64_*.dll" "%OUT%\" >nul
  if exist "%%~d\cublas64_*.dll" copy /y "%%~d\cublas64_*.dll" "%OUT%\" >nul
  if exist "%%~d\cublasLt64_*.dll" copy /y "%%~d\cublasLt64_*.dll" "%OUT%\" >nul
)
for /f "delims=" %%f in ('dir /s /b "%CUDNN_DIR%\bin\cudnn*64_9.dll"') do copy /y "%%f" "%OUT%\" >nul
if exist "%CUDNN_DIR%\LICENSE" copy /y "%CUDNN_DIR%\LICENSE" "%OUT%\NVIDIA_cuDNN_LICENSE.txt" >nul
for /f "tokens=5 delims=, " %%v in ('nvcc --version ^| findstr /C:"release"') do set "CUDAVER=%%v"
> "%OUT%\.engine_installed.json" echo {"local-build-sm120-cudnn9.28.1-cuda%CUDAVER%": "stable-diffusion.cpp 32d516c + ggml d803c23 + repo patches + cuDNN 9.28.1.4 (cuda13)"}

echo [5/5] Kontrol
dir /b "%OUT%\cudnn*64_9.dll"
"%OUT%\sd-cli.exe" --help >nul 2>nul && (echo   sd-cli.exe --help calisti.) || (echo   [UYARI] sd-cli.exe --help calismadi; DLL eksik olabilir.)
exit /b 0
