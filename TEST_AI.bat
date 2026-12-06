@echo off
cd /d "%~dp0"
python -m server.llm.selftest
pause
