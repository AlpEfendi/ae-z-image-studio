@echo off
setlocal EnableExtensions
if "%~1"==":main" goto :main
chcp 65001 >nul
cd /d "%~dp0"
title Z-Image - Turing-Ada (RTX 20/30/40, GTX 16) motor derlemesi
set "LOG=%~dp0build-turing-ada.log"
echo Z-Image - Turing-Ada (RTX 20/30/40, GTX 16) motor derlemesi> "%LOG%"
echo Tum cikti ayni zamanda engines\build-turing-ada.log dosyasina yazilir.
echo Mevcut bin\ klasorune DOKUNULMAZ; sonuc engines\turing-ada\bin klasorune yazilir.
echo.
call "%~f0" :main 2>&1 | powershell -NoProfile -Command "$input | ForEach-Object { $_; Add-Content -LiteralPath '%LOG%' -Value $_ -Encoding UTF8 }"
echo.
if exist "%~dp0turing-ada\bin\sd-cli.exe" (
  echo  DERLEME TAMAM: engines\turing-ada\bin\sd-cli.exe
  echo  Studio'da Benchmark Merkezi'nden bu motoru secip test edebilirsiniz.
) else (
  echo  Derleme tamamlanamadi. Ayrintilar: engines\build-turing-ada.log
)
echo.
if /I not "%~1"=="/quiet" pause
exit /b 0

:main
cd /d "%~dp0"
set "SRC=%~dp0src\sdcpp"
set "BUILD=%~dp0src\build-turing-ada"
set "OUT=%~dp0turing-ada\bin"
set "PATCHES=%~dp0..\patches"
rem the patches apply to LF files: every git process here checks out with LF
set "GIT_CONFIG_COUNT=1"
set "GIT_CONFIG_KEY_0=core.autocrlf"
set "GIT_CONFIG_VALUE_0=false"

echo [1/6] Araclar kontrol ediliyor...
set "MISSING="
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
set "VSDIR="
if exist "%VSWHERE%" for /f "usebackq delims=" %%i in (`"%VSWHERE%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VSDIR=%%i"
if not defined VSDIR (
  echo   [EKSIK] Visual Studio Build Tools - C++ x64 araclari
  echo           winget install --id Microsoft.VisualStudio.2022.BuildTools -e --override "--wait --passive --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
  set "MISSING=1"
)
rem the Visual Studio environment also puts its own CMake and Ninja on the PATH when they are installed
if defined VSDIR call "%VSDIR%\VC\Auxiliary\Build\vcvars64.bat" >nul
where git >nul 2>nul || (echo   [EKSIK] Git & echo           winget install --id Git.Git -e & set "MISSING=1")
where cmake >nul 2>nul || (echo   [EKSIK] CMake & echo           winget install --id Kitware.CMake -e & set "MISSING=1")
where ninja >nul 2>nul || (echo   [EKSIK] Ninja & echo           winget install --id Ninja-build.Ninja -e & set "MISSING=1")
if not defined CUDA_PATH (echo   [EKSIK] CUDA Toolkit - CUDA_PATH tanimli degil & set "MISSING=1")
if defined CUDA_PATH if not exist "%CUDA_PATH%\bin\nvcc.exe" (echo   [EKSIK] nvcc.exe: %CUDA_PATH%\bin & set "MISSING=1")
if defined MISSING goto :missing
echo   Git, CMake, Ninja, MSVC ve CUDA bulundu.
set "PATH=%CUDA_PATH%\bin;%PATH%"
nvcc --version | findstr /C:"release"
cmake --version | findstr /C:"version"

echo [2/6] Visual Studio ortami yuklendi: %VSDIR%

echo [3/6] Kaynak kod (stable-diffusion.cpp 32d516c + ggml d803c23)...
if exist "%SRC%\.git" goto :have_src
git clone https://github.com/leejet/stable-diffusion.cpp.git "%SRC%" || exit /b 1
git -C "%SRC%" checkout 32d516c || exit /b 1
git -C "%SRC%" submodule update --init --recursive || exit /b 1
git -C "%SRC%\ggml" checkout d803c23 || exit /b 1
:have_src

echo [4/6] Depodaki yamalar uygulaniyor...
if exist "%SRC%\.zimage_patched" (echo   Yamalar daha once uygulanmis. & goto :configure)
pushd "%SRC%\ggml"
for %%p in (0001 0002 0003 0006 0009) do for %%f in ("%PATCHES%\ggml\%%p-*.patch") do (git apply "%%f" || (popd & echo   [HATA] %%~nxf uygulanamadi & exit /b 1))
popd
pushd "%SRC%"
for %%p in (0004 0012 0022b 0025 0027 0028b 0029 0030) do for %%f in ("%PATCHES%\sdcpp\%%p-*.patch") do (git apply "%%f" || (popd & echo   [HATA] %%~nxf uygulanamadi & exit /b 1))
popd
echo patched> "%SRC%\.zimage_patched"

:configure
echo [5/6] Derleniyor (sm_75 sm_80 sm_86 sm_89, cuDNN olmadan; bu adim uzun surebilir)...
cmake -S "%SRC%" -B "%BUILD%" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSD_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES="75-real;80-real;86-real;89" -DGGML_NATIVE=OFF -DGGML_BACKEND_DL=ON -DSD_BUILD_SHARED_LIBS=ON -DSD_BUILD_SHARED_GGML_LIB=ON -DSD_WEBP=OFF -DSD_WEBM=OFF -DSD_BUILD_EXAMPLES=ON -DGGML_BUILD_TESTS=OFF -DSD_CUDA_CUTLASS_PATH= || exit /b 1
cmake --build "%BUILD%" --target sd-cli sd-server stable-diffusion ggml ggml-base ggml-cpu ggml-cuda || exit /b 1

echo [6/6] Motor klasoru hazirlaniyor: engines\turing-ada\bin
if not exist "%OUT%" mkdir "%OUT%"
copy /y "%BUILD%\bin\*.exe" "%OUT%\" >nul
copy /y "%BUILD%\bin\*.dll" "%OUT%\" >nul
for %%d in ("%CUDA_PATH%\bin" "%CUDA_PATH%\bin\x64") do (
  if exist "%%~d\cudart64_*.dll" copy /y "%%~d\cudart64_*.dll" "%OUT%\" >nul
  if exist "%%~d\cublas64_*.dll" copy /y "%%~d\cublas64_*.dll" "%OUT%\" >nul
  if exist "%%~d\cublasLt64_*.dll" copy /y "%%~d\cublasLt64_*.dll" "%OUT%\" >nul
)
for /f "tokens=5 delims=, " %%v in ('nvcc --version ^| findstr /C:"release"') do set "CUDAVER=%%v"
> "%OUT%\.engine_installed.json" echo {"local-build-turing-ada-cuda%CUDAVER%": "stable-diffusion.cpp 32d516c + ggml d803c23 + repo patches (no cuDNN)"}
"%OUT%\sd-cli.exe" --help >nul 2>nul && (echo   sd-cli.exe --help calisti.) || (echo   [UYARI] sd-cli.exe --help calismadi; DLL eksik olabilir.)
exit /b 0

:missing
echo.
echo Yukarida [EKSIK] yazan araclari, yanlarindaki winget komutuyla kurun (yonetici onayi isteyebilir).
echo Kurulumdan sonra YENI bir pencerede bu dosyayi tekrar calistirin.
exit /b 1
