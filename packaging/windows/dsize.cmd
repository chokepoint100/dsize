@echo off
rem dsize portable launcher.
rem Double-click: pick drive(s) from a list.   Or run:  dsize D:\   /  dsize C:\ E:\   /  dsize C:\ --load
setlocal
"%~dp0python\python.exe" -I "%~dp0dsize.py" %*
if errorlevel 1 pause
