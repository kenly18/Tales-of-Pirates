@echo off
rem Stop the world of characters: asks run_world.py to log everyone out and save their
rem memories. The runner deletes bot-data\STOP the moment it sees it, so if the file is
rem still there after 15 seconds, no runner is listening (an older copy) and any
rem run_world process is ended instead.
cd /d "%~dp0"
if not exist bot-data mkdir bot-data
echo stop> bot-data\STOP
echo Asked the world to log everyone out...
set /a waited=0
:wait
if not exist bot-data\STOP goto heard
timeout /t 1 /nobreak >nul
set /a waited+=1
if %waited% lss 15 goto wait

del bot-data\STOP
echo Nobody picked up the request; ending any run_world process.
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -match 'run_world' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force; Write-Host ('Ended ' + $_.ProcessId) }"
goto done

:heard
echo The world heard it: everyone is logging out and saving (see the world window).

:done
timeout /t 10
