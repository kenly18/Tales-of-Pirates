@echo off
cd /d "%~dp0"
set "PROFILES=%~dp0live-100-profiles"
if not exist "%PROFILES%\party.toml" set "PROFILES=%~dp0."
if not "%~1"=="" set "PROFILES=%~1"
py -3 run_scripted_parties.py --root "%PROFILES%" --stop
if errorlevel 1 pause
