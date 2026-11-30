@echo off
rem Stops the old leader/follow party runners (run_party.py) and ChatGPT's pilot
rem script, so their accounts are free for the world of characters (Start-World.bat).
rem Only Python processes whose command line names run_party or pilot are touched.
cd /d "%~dp0"
if not exist logs mkdir logs
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$out = 'logs\stop-party-bots.txt';" ^
  "$found = @(Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -match 'run_party|pilot' });" ^
  "('Stop-Party-Bots ' + (Get-Date -Format s) + ': found ' + $found.Count) | Set-Content $out;" ^
  "foreach ($p in $found) {" ^
  "  $line = '' + $p.ProcessId + ' ' + $p.CommandLine;" ^
  "  try { Stop-Process -Id $p.ProcessId -Force -ErrorAction Stop; $line = 'stopped ' + $line }" ^
  "  catch { $line = 'FAILED  ' + $line + ' :: ' + $_.Exception.Message }" ^
  "  Write-Host $line; Add-Content $out $line" ^
  "}"
echo.
echo Done. Details are in logs\stop-party-bots.txt
timeout /t 15
