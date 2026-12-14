@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
echo 当前目录: %CD%
echo.
python run.py
echo.
pause
