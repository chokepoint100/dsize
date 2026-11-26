@echo off
rem dsize portable launcher. Double-click to scan C:\  or run:  dsize D:\   /  dsize C:\ --load
setlocal
set "PY=%~dp0python\python.exe"
if "%~1"=="" (
  "%PY%" -I "%~dp0dsize.py" C:\
) else (
  "%PY%" -I "%~dp0dsize.py" %*
)
if errorlevel 1 pause
