@echo off
rem dsize portable launcher.
rem Double-click: pick drive(s) from a list.   Or run:  dsize D:\   /  dsize C:\ E:\   /  dsize C:\ --load
rem 2.1.3: a double-click opens dsize in its own window (the terminal folder). If that can't start: the PC's
rem         Windows Terminal, then this window.
rem         Typed in an open cmd or PowerShell window, dsize stays in that window.
rem         To always stay in the classic window: type  terminal classic  inside dsize, or add --no-wt.
setlocal
rem DSIZE_CLICK=1 when cmd.exe was started just to run this file (double-click, or the admin launchers)
setlocal EnableDelayedExpansion
set "DSIZE_CLICK="
rem Work on a copy: replacing text in cmdcmdline itself changes it for good, and the check below then never matches.
set "DSIZE_CMDLINE=!cmdcmdline!"
set "DSIZE_CMDLINE=!DSIZE_CMDLINE:"='!"
if /i not "!DSIZE_CMDLINE:/c =!"=="!DSIZE_CMDLINE!" set "DSIZE_CLICK=1"
endlocal & set "DSIZE_CLICK=%DSIZE_CLICK%" & set "DSIZE_CMDLINE=%DSIZE_CMDLINE%"
"%~dp0python\python.exe" -I "%~dp0dsize.py" %*
if errorlevel 1 pause
