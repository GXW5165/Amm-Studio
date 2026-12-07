@echo off
cd /d "%~dp0"
echo AMM Studio: http://127.0.0.1:8765
powershell.exe -NoProfile -File "%~dp0start-lab.ps1"
if errorlevel 1 pause
