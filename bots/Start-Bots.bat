@echo off
rem The leader/follow party runner no longer runs (Rule 0: a bot not managed by an AI
rem does not run). Use Start-World.bat, and have Claude or ChatGPT check in with manage.py.
cd /d "%~dp0"
echo Rule 0: a bot that is not managed by an AI does not run.
echo The old leader/follow party is retired. Start the world instead: Start-World.bat
echo Then an AI manager checks in:  py manage.py checkin --by ChatGPT --hours 2
pause
