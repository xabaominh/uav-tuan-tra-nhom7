@echo off
chcp 65001 >nul
title UAV tuan tra - Webots
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto thieu
".venv\Scripts\python.exe" webots\mo_webots.py
if errorlevel 1 pause
exit /b
:thieu
echo Hay chay CHAY-DEMO.bat truoc va doi website hien len, roi bam dup lai file nay.
pause
