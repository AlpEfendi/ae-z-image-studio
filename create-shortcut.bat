@echo off
rem AE Z-Image Studio: desktop and Start menu shortcuts with the app icon (no admin rights needed).
rem The shortcut starts "AE Z-Image Studio.exe" (desktop app, build-desktop-app.bat) if it exists, else start-studio.bat minimised.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ico='%~dp0studio\frontend\dist\app.ico'; $sh=New-Object -ComObject WScript.Shell; foreach($d in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))){ $old=Join-Path $d 'Z-Image Studio.lnk'; if(Test-Path $old){Remove-Item $old}; $s=$sh.CreateShortcut((Join-Path $d 'AE Z-Image Studio.lnk')); $exe='%~dp0AE Z-Image Studio.exe'; $s.TargetPath=$(if(Test-Path $exe){$exe}else{'%~dp0start-studio.bat'}); $s.WorkingDirectory='%~dp0'; $s.WindowStyle=7; $s.Description='AE Z-Image Studio - by Alp Efendi'; if(Test-Path $ico){$s.IconLocation=$ico}; $s.Save() }"
if errorlevel 1 (echo [UYARI] Kisayol olusturulamadi. / Could not create the shortcut.& exit /b 1)
echo Kisayollar olusturuldu: Masaustu ve Baslat menusu. / Shortcuts created: Desktop and Start menu.
if /I not "%~1"=="/quiet" pause
exit /b 0
