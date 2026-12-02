@echo off
setlocal
cd /d "%~dp0"
set "PROFILE=%~1"
if not defined PROFILE set "PROFILE=world.play-with-me.toml"
set "MINUTES=%~2"
if not defined MINUTES set "MINUTES=60"
set "MANAGER=Play-With-Me"
if /I not "%PROFILE%"=="world.play-with-me.toml" (
  echo This launcher only accepts world.play-with-me.toml: one character to play with.
  pause
  exit /b 2
)
title Tales of Pirates - play with one AI character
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
  echo Copy world.play-with-me.example.toml to world.play-with-me.toml and edit it first.
  pause
  exit /b 1
)
if not exist "bot-accounts.toml" (
  echo bot-accounts.toml is missing. Keep this private file beside the profile.
  pause
  exit /b 1
)
%PY% -c "import sys,tomllib,pathlib; p=pathlib.Path(sys.argv[1]); w=tomllib.loads(p.read_text(encoding='utf-8')); s=tomllib.loads(pathlib.Path(sys.argv[2]).read_text(encoding='utf-8')); bs=w.get('bot',[]); m=w.get('mind',{}); prov=str(m.get('provider','')); k=pathlib.Path(str(m.get('api_key_file',''))); k=k if k.is_absolute() else p.parent/k; missing=[b.get('account','') for b in bs if not s.get('accounts',{}).get(b.get('account',''))]; keyok=prov=='ollama' or (k.is_file() and k.stat().st_size>0); ok=len(bs)==1 and m.get('enabled') is True and all(b.get('account') and b.get('character') for b in bs) and not missing and keyok; print('Profile, mind ('+prov+') and credentials are ready.' if ok else 'Profile must have exactly one existing bot, [mind] enabled, a matching local account secret, and for a hosted model a non-empty key file.'); open('.mind-provider','w').write(prov); sys.exit(0 if ok else 1)" "%PROFILE%" "bot-accounts.toml"
if errorlevel 1 (
  pause
  exit /b 1
)
set /p PROVIDER=<.mind-provider
del .mind-provider >nul 2>nul
if /I not "%PROVIDER%"=="ollama" goto ready
where ollama >nul 2>nul
if errorlevel 1 (
  echo Ollama was not found. Install Ollama for Windows, then reopen this window.
  pause
  exit /b 1
)
ollama list >nul 2>nul
if errorlevel 1 (
  echo The Ollama service is closed. Open Ollama, then run this again.
  pause
  exit /b 1
)
:ready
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
echo Starting your AI character for %MINUTES% minutes. Talk to it in game: say its name.
%PY% manage.py --world "%PROFILE%" checkin --by "%MANAGER%" --hours 1 --note "Owner playing with one AI character"
if errorlevel 1 (
  echo Could not acquire the local manager lease.
  pause
  exit /b 1
)
%PY% run_world.py "%PROFILE%" --secrets bot-accounts.toml --minutes %MINUTES%
set "RUN_EXIT=%ERRORLEVEL%"
%PY% manage.py --world "%PROFILE%" checkout --by "%MANAGER%"
echo.
echo Your AI character logged out. Exit code %RUN_EXIT%. Its memory is kept in bot-data-play-with-me\minds.
pause
exit /b %RUN_EXIT%
