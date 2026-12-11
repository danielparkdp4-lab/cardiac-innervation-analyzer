@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 goto use_python
py -3.12 -c "import sys" >nul 2>nul
if errorlevel 1 goto use_py_default
py -3.12 launch_local.py
 goto finished
:use_py_default
py -3 launch_local.py
 goto finished
:use_python
python launch_local.py
:finished
if errorlevel 1 (
  echo.
  echo Analyzer did not start or exited with an error. Install 64-bit Python 3.12 if needed and see LOCAL_SETUP.md.
  pause
  exit /b 1
)
exit /b 0
