@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo 找不到 Python。請先安裝 Python 3.10 以上，並勾選 "Add python.exe to PATH"。
  pause
  exit /b 1
)
python -m pip install -r requirements.txt
python main.py
if errorlevel 1 pause
