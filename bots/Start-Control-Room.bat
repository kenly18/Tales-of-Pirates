@echo off
setlocal
set "PYTHON=%~dp0..\ai-training\.venv\Scripts\python.exe"
if not exist "%PYTHON%" set "PYTHON=py"
set "WORLD=%~dp0world-50.toml"
if not exist "%WORLD%" set "WORLD=%~dp0world.toml"
"%PYTHON%" -m streamlit run "%~dp0control_room.py" --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false -- --world "%WORLD%"
pause
