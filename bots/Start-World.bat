@echo off
rem Start the world of characters with their own minds. Double-click this file.
rem Stop the bots with Ctrl+C (they log out properly), then answer Y.
setlocal
cd /d "%~dp0"
set "SECRETS="
if exist bot-accounts.toml set "SECRETS=--secrets bot-accounts.toml"
title Tales of Pirates world

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python was not found. Install it from python.org and tick "Add python.exe to PATH".
  pause
  exit /b 1
)
%PY% -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"
if errorlevel 1 (
  echo The bots need Python 3.11 or newer. You have:
  %PY% --version
  pause
  exit /b 1
)

echo Getting the one package the bots need (slow only the first time)...
%PY% -m pip install --quiet --disable-pip-version-check -r requirements-live.txt
if errorlevel 1 (
  echo Could not install it. Check your internet connection and try again.
  pause
  exit /b 1
)
if not exist world.toml (
  echo world.toml is missing: copy world.example.toml to world.toml and fill it in.
  pause
  exit /b 1
)

echo.
echo Checking the server...
%PY% run_world.py world.toml --check
if errorlevel 1 (
  echo.
  echo Start the server first, then run this again.
  pause
  exit /b 1
)

if not exist accounts-created.txt (
  echo.
  echo === First time: creating the five bot accounts on the server ===
  if not defined SECRETS echo Type the password you want for all five bot accounts.
  %PY% make_bot_accounts.py world.toml --apply --same-password %SECRETS%
  if errorlevel 1 (
    echo.
    echo The accounts could not be created; see the message above.
    pause
    exit /b 1
  )
  echo done> accounts-created.txt
)

echo.
echo === Rule 0: characters play only while an AI manager has checked in. ===
echo     (py manage.py checkin --by ChatGPT --hours 2)  Each decides for itself once in.
echo     Stop-World.bat or Ctrl+C logs them all out.
if not defined SECRETS echo Type the bot accounts' password (the same one as above).
%PY% run_world.py world.toml --same-password --create-missing %SECRETS%
echo.
echo The bots have stopped.
pause
