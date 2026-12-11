@echo off
setlocal
cd /d "%~dp0"
set "PYTHON=%~dp0..\ai-training\.venv\Scripts\python.exe"
if not exist "%PYTHON%" set "PYTHON=py"
if not exist world-50.toml (
  echo world-50.toml is missing. Copy world-50.example.toml and set resource_dir.
  pause
  exit /b 1
)
if not exist bot-accounts.toml (
  echo bot-accounts.toml is missing. The 50 existing bot credentials are required.
  pause
  exit /b 1
)
"%PYTHON%" run_world.py world-50.toml --secrets bot-accounts.toml --check
if errorlevel 1 (
  echo The game server check failed. Start the game services first.
  pause
  exit /b 1
)
echo World ready. Open Start-Control-Room.bat; this window holds the Owner lease.
"%PYTHON%" run_world.py world-50.toml --secrets bot-accounts.toml --create-missing --supervisor Owner
echo The 50-character world has stopped.
pause
