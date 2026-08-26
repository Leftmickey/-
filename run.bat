@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo AV over IP scanner
echo.

set "PYLAUNCH="

where py >nul 2>&1
if not errorlevel 1 (
  py -3 -c "import sys; raise SystemExit(0 if sys.hexversion >= 0x030A0000 else 1)" >nul 2>&1
  if not errorlevel 1 set "PYLAUNCH=py -3"
)

if not defined PYLAUNCH (
  where python >nul 2>&1
  if not errorlevel 1 (
    python -c "import sys; raise SystemExit(0 if sys.hexversion >= 0x030A0000 else 1)" >nul 2>&1
    if not errorlevel 1 set "PYLAUNCH=python"
  )
)

if not defined PYLAUNCH (
  where python3 >nul 2>&1
  if not errorlevel 1 (
    python3 -c "import sys; raise SystemExit(0 if sys.hexversion >= 0x030A0000 else 1)" >nul 2>&1
    if not errorlevel 1 set "PYLAUNCH=python3"
  )
)

if not defined PYLAUNCH (
  echo ERROR: Python 3.10+ was not found.
  echo Install it from https://www.python.org/downloads/
  echo and check "Add python.exe to PATH".
  echo If Windows opens the Microsoft Store, turn off the python
  echo App execution alias under Settings - Apps - Advanced app settings.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment .venv ...
  %PYLAUNCH% -m venv .venv
  if errorlevel 1 (
    echo ERROR: Failed to create .venv
    pause
    exit /b 1
  )
)

set "VENVPY=%~dp0.venv\Scripts\python.exe"
if not exist "%VENVPY%" (
  echo ERROR: .venv\Scripts\python.exe is missing
  pause
  exit /b 1
)

echo Installing dependencies ...
"%VENVPY%" -m pip install -r "%~dp0requirements.txt"
if errorlevel 1 (
  echo ERROR: pip install failed
  pause
  exit /b 1
)

echo Starting app ...
"%VENVPY%" "%~dp0main.py"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  echo.
  echo App exited with code %RC%
  pause
)
endlocal & exit /b %RC%
