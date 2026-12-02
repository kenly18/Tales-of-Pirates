@echo off
setlocal
cd /d "%~dp0"
set "PROFILE=%~1"
if not defined PROFILE set "PROFILE=world.ollama-smoke.toml"
if /I not "%PROFILE%"=="world.ollama-smoke.toml" (
  echo This stop file is scoped to world.ollama-smoke.toml.
  exit /b 2
)
set "DATA=bot-data-ollama-bot4leader-20261201"
if not exist "%DATA%" mkdir "%DATA%"
echo stop> "%DATA%\STOP"
echo Requested a clean logout for the one-character Ollama test...
set /a waited=0
:wait
if not exist "%DATA%\STOP" goto heard
timeout /t 1 /nobreak >nul
set /a waited+=1
if %waited% lss 20 goto wait
echo The runner has not cleared its stop request yet.
echo Leave the runner window open; check that it is still running this profile.
pause
exit /b 1
:heard
echo The test runner acknowledged the request and is logging out.
echo Wait for it to check out the manager lease in its window.
pause
