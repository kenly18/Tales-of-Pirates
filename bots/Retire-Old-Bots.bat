@echo off
setlocal
cd /d "%~dp0"
set "PYTHON=%~dp0..\ai-training\.venv\Scripts\python.exe"
if not exist "%PYTHON%" set "PYTHON=py"
echo Deletes every character on the bot accounts that is not the one world-50.toml names.
echo Stop the world first (close Start-World-50). Nothing is deleted until you say yes below.
echo.
"%PYTHON%" retire_characters.py world-50.toml --secrets bot-accounts.toml
echo.
choice /M "Delete the characters listed above"
if errorlevel 2 (
  echo Nothing was deleted.
  pause
  exit /b 0
)
"%PYTHON%" retire_characters.py world-50.toml --secrets bot-accounts.toml --yes
echo Start-World-50.bat creates the new characters the next time it starts.
pause
