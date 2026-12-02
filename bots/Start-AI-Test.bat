@echo off
setlocal
cd /d "%~dp0"
set "PROFILE=%~1"
if not defined PROFILE set "PROFILE=world.ollama-smoke.toml"
set "MINUTES=%~2"
if not defined MINUTES set "MINUTES=15"
set "MODEL=qwen3.5:4b"
set "MANAGER=Local-Ollama-Test"
if /I not "%PROFILE%"=="world.ollama-smoke.toml" (
  echo This launcher only accepts world.ollama-smoke.toml.
  echo The initial live smoke test is limited to one character.
  pause
  exit /b 2
)
title Tales of Pirates AI smoke test
set "PY="
where py >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo Python 3.11 or newer was not found.
  pause
  exit /b 1
)
%PY% -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"
if errorlevel 1 (
  echo The AI runtime needs Python 3.11 or newer.
  %PY% --version
  pause
  exit /b 1
)
if not exist "%PROFILE%" (
  echo Copy world.ollama-smoke.example.toml to world.ollama-smoke.toml and edit it first.
  pause
  exit /b 1
)
if not exist "bot-accounts.toml" (
  echo bot-accounts.toml is missing. Keep this private file beside the profile.
  pause
  exit /b 1
)
%PY% -c "import sys,tomllib,pathlib; w=tomllib.loads(pathlib.Path(sys.argv[1]).read_text(encoding='utf-8')); s=tomllib.loads(pathlib.Path(sys.argv[2]).read_text(encoding='utf-8')); bs=w.get('bot',[]); m=w.get('mind',{}); missing=[b.get('account','') for b in bs if not s.get('accounts',{}).get(b.get('account',''))]; ok=(len(bs)==1 and m.get('enabled') is True and m.get('provider')=='ollama' and m.get('model')==sys.argv[3] and all(b.get('account') and b.get('character') for b in bs) and not missing); print('Private profile and credentials are ready.' if ok else 'Profile must have one existing bot, Ollama mind enabled with qwen3.5:4b, and a matching local account secret.'); sys.exit(0 if ok else 1)" "%PROFILE%" "bot-accounts.toml" "%MODEL%"
if errorlevel 1 (
  pause
  exit /b 1
)
where ollama >nul 2>nul
if errorlevel 1 (
  echo Ollama was not found. Install Ollama for Windows, then reopen this window.
  pause
  exit /b 1
)
ollama show "%MODEL%" >nul 2>nul
if errorlevel 1 (
  echo Ollama cannot find the local model or its service is closed.
  echo Open Ollama, then run: ollama pull %MODEL%
  pause
  exit /b 1
)
echo Installing/checking the live adapter dependency...
%PY% -m pip install --quiet --disable-pip-version-check -r requirements-live.txt
if errorlevel 1 (
  echo Dependency setup failed. Check the Python installation and network connection.
  pause
  exit /b 1
)
echo.
echo Checking resource files and GateServer; this does not start the game or server.
%PY% run_world.py "%PROFILE%" --secrets bot-accounts.toml --check
if errorlevel 1 (
  echo Fix the checks above before starting this test.
  pause
  exit /b 1
)
echo.
echo Starting the one-character, %MINUTES%-minute Ollama smoke run.
%PY% manage.py --world "%PROFILE%" checkin --by "%MANAGER%" --hours 1 --note "User-started one-character Ollama smoke test"
if errorlevel 1 (
  echo Could not acquire the local manager lease.
  pause
  exit /b 1
)
%PY% run_world.py "%PROFILE%" --secrets bot-accounts.toml --minutes %MINUTES%
set "RUN_EXIT=%ERRORLEVEL%"
%PY% manage.py --world "%PROFILE%" checkout --by "%MANAGER%"
echo.
echo AI test runner stopped. Exit code %RUN_EXIT%. Review bot-data-ollama-bot4leader-20261201 before any longer run.
pause
exit /b %RUN_EXIT%
