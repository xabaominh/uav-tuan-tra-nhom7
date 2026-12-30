@echo off
chcp 65001 >nul
title UAV tuan tra - Wokwi
cd /d "%~dp0"
set PYTHONUTF8=1
set "PY="
rem Thu vien nhan dien nguoi chua co ban cho Python moi hon 3.14 nen uu tien cac ban nay
set PYTHON_MANAGER_AUTOMATIC_INSTALL=false
for %%v in (3.11 3.12 3.13 3.14) do py -%%v -c "import sys" >nul 2>&1 && set "PY=py -%%v"
if not defined PY py -3 -c "import sys" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys" >nul 2>&1 && set "PY=python"
if not defined PY goto thieu
%PY% chay.py --wokwi
goto het
:thieu
echo May chua co Python. Tai ban 64-bit tai https://www.python.org/downloads/
echo Khi cai nho tick o "Add python.exe to PATH", roi bam dup lai file nay.
:het
echo.
pause
