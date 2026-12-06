@echo off
cd /d "%~dp0"
echo Stopping any older DPR Saarthi server on port 8080...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8080 ^| findstr LISTENING') do taskkill /F /PID %%a >nul 2>&1
echo Starting DPR Saarthi at http://localhost:8080 (keep this window open)
start "" http://localhost:8080
python -m server.app || py -m server.app
pause
