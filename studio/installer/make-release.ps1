# AE Z-Image Studio: builds the release files and the setup exe.
#
#   .\make-release.ps1 -Repo https://github.com/<user>/<repo> -Version 1.0.0
#       -> studio\installer\dist\  ae-studio.zip, engine-sm120.zip, engine-turing-ada.zip (upload these to the
#          GitHub release v<Version>), release.json (pinned addresses + sha256) and "AE Z-Image Studio Setup.exe".
#   .\make-release.ps1 -Local
#       -> same files with file:/// addresses in dist\release.local.json, for a test install before publishing:
#          $env:AE_RELEASE_JSON = "<that file>"; & "dist\AE Z-Image Studio Setup.exe"
param(
  [string]$Repo = "https://github.com/AlpEfendi/ae-z-image-studio",
  [string]$Version = "1.0.0",
  [switch]$Local,
  [switch]$SkipBuild
)
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path "$PSScriptRoot\..\..").Path
$Inst = $PSScriptRoot
$Dist = Join-Path $Inst "dist"
$env:PATH = "$env:USERPROFILE\.cargo\bin;$env:PATH"
New-Item -ItemType Directory -Force $Dist | Out-Null

# Same files -> same zip (and sha256): only names, contents and modified times go in. tar.exe also stores the
# access time, which changes whenever the engine runs, so every release made users download the engine again.
$ZipPy = @'
import os, sys, time, zipfile
out, base, items = sys.argv[1], sys.argv[2], sys.argv[3:]
files = []
for it in items:
    p = os.path.join(base, it)
    if os.path.isfile(p):
        files.append(it)
    for d, dirs, names in os.walk(p):
        dirs.sort()
        files += sorted(os.path.relpath(os.path.join(d, n), base) for n in names)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for rel in files:
        full = os.path.join(base, rel)
        zi = zipfile.ZipInfo(rel.replace(os.sep, "/"), time.localtime(max(os.stat(full).st_mtime, 315532800))[:6])
        zi.compress_type, zi.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
        with open(full, "rb") as f:
            z.writestr(zi, f.read())
'@
function Zip($out, $from, [string[]]$items) {
  if (Test-Path $out) { Remove-Item $out }
  $ZipPy | python -I - $out $from @items
  if ($LASTEXITCODE) { throw "zip failed for $out" }
}

if (-not $SkipBuild) {
  Push-Location "$Root\studio\frontend"; npm run build; if ($LASTEXITCODE) { throw "frontend build" }; Pop-Location
  & cmd /c "$Root\build-desktop-app.bat"; if ($LASTEXITCODE) { throw "desktop app build" }
}

# 1. Studio package: only what runs on the user's computer (no venv, data, settings, logs, build folders)
$Stage = Join-Path $Dist "stage"
if (Test-Path $Stage) { Remove-Item -Recurse -Force $Stage }
New-Item -ItemType Directory -Force "$Stage\studio\frontend", "$Stage\engines" | Out-Null
robocopy "$Root\studio\backend" "$Stage\studio\backend" /E /XD __pycache__ /NFL /NDL /NJH /NJS | Out-Null
robocopy "$Root\studio\frontend\dist" "$Stage\studio\frontend\dist" /E /NFL /NDL /NJH /NJS | Out-Null
Copy-Item "$Root\studio\README.md" "$Stage\studio\"
foreach ($f in "setup-studio.bat", "start-studio.bat", "stop-studio.bat", "create-shortcut.bat", "build-desktop-app.bat",
               "AE Z-Image Studio.exe", "AE-NOTICE.md") { Copy-Item "$Root\$f" "$Stage\" }
Copy-Item "$Root\engines\README.md", "$Root\engines\build-sm120.bat", "$Root\engines\build-turing-ada.bat" "$Stage\engines\"
Zip "$Dist\ae-studio.zip" $Stage @((Get-ChildItem $Stage).Name)
Remove-Item -Recurse -Force $Stage

# 2. engines (bin\ folders); the NVIDIA DLLs inside are redistributable under the CUDA EULA
$notice = "This folder contains NVIDIA CUDA runtime and cuBLAS DLLs, redistributed under the NVIDIA CUDA Toolkit EULA: https://docs.nvidia.com/cuda/eula/`r`nThe engine is stable-diffusion.cpp 32d516c + ggml d803c23 (MIT) with the z-image-turbo-pascal-4gb patches. See AE-NOTICE.md.`r`n"
$names = @{ studio = "ae-studio.zip" }
foreach ($e in "sm120", "turing-ada") {
  $bin = "$Root\engines\$e\bin"
  if (-not (Test-Path "$bin\sd-cli.exe")) { Write-Warning "engines\$e\bin is missing; engine-$e is left out"; continue }
  # written once: a new file date would change the zip's sha256 and make every user download the engine again
  if (-not (Test-Path "$bin\NVIDIA-NOTICE.txt")) { Set-Content -Path "$bin\NVIDIA-NOTICE.txt" -Value $notice -NoNewline -Encoding ascii }
  Zip "$Dist\engine-$e.zip" "$Root\engines\$e" @("bin")
  $names["engine-$e"] = "engine-$e.zip"
}

# 3. release.json: address, size and sha256 of every file
$assets = [ordered]@{}
foreach ($k in $names.Keys) {
  $p = Join-Path $Dist $names[$k]
  $url = if ($Local) { "file:///" + ($p -replace '\\', '/') } else { "$Repo/releases/download/v$Version/$($names[$k])" }
  $assets[$k] = [ordered]@{ url = $url; size = (Get-Item $p).Length; sha256 = (Get-FileHash -Algorithm SHA256 $p).Hash.ToLower() }
}
$rel = [ordered]@{ note = "Written by make-release.ps1. Download addresses and sha256 of every file the setup fetches from this app's GitHub release."; repo = $Repo; version = $Version; assets = $assets }
$json = $rel | ConvertTo-Json -Depth 5
if ($Local) {
  [IO.File]::WriteAllText("$Dist\release.local.json", $json)
  Write-Host "Test: `$env:AE_RELEASE_JSON = '$Dist\release.local.json'"
} else {
  [IO.File]::WriteAllText("$Inst\release.json", $json)   # baked into the setup exe
}

# 4. the setup exe (small: it carries only the wizard; everything else is downloaded)
if (-not $SkipBuild -or -not $Local) {
  Push-Location $Inst
  & "$Root\studio\desktop\node_modules\.bin\tauri.cmd" build; if ($LASTEXITCODE) { throw "setup build" }
  Pop-Location
  Copy-Item "$Inst\target\release\AE Z-Image Studio Setup.exe" "$Dist\" -Force
}
# 5. SHA256SUMS.txt for the release page: the setup is not code-signed, so users can check the file they downloaded
$sums = Get-ChildItem $Dist -File | Where-Object { $_.Extension -in ".exe", ".zip" } |
  ForEach-Object { "$((Get-FileHash -Algorithm SHA256 $_.FullName).Hash.ToLower())  $($_.Name)" }
[IO.File]::WriteAllText("$Dist\SHA256SUMS.txt", ($sums -join "`n") + "`n")
Get-ChildItem $Dist | Select-Object Name, @{ n = "MB"; e = { [math]::Round($_.Length / 1MB, 1) } } | Format-Table -AutoSize
