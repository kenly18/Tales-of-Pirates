@echo off
rem Stop the world of characters: asks run_world.py to log everyone out and save their
rem memories (it watches for bot-data\STOP). If it is still running after 40 seconds
rem (an older copy without that switch), the process is ended instead.
cd /d "%~dp0"
if not exist bot-data mkdir bot-data
echo stop> bot-data\STOP
echo Asked the world to log everyone out...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$deadline = (Get-Date).AddSeconds(40);" ^
  "function Get-World { @(Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -match 'run_world' }) }" ^
  "while ((Get-World).Count -gt 0 -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 2 }" ^
  "$left = Get-World;" ^
  "if ($left.Count -eq 0) { Write-Host 'Everyone logged out.' }" ^
  "else { foreach ($p in $left) { Stop-Process -Id $p.ProcessId -Force; Write-Host ('Ended ' + $p.ProcessId + ' ' + $p.CommandLine) } }"
if exist bot-data\STOP del bot-data\STOP
timeout /t 10
