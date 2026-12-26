@echo off
rem dsize Hunter launcher (1.15). Runs a saved hunt profile (a .json file in the hunts folder) in a normal,
rem visible window: the splash, a plan screen that waits for you (Enter starts, n cancels), then the report.
rem   Double-click            pick a profile from the list
rem   dsize-hunt "Tax papers"  run that profile        dsize-hunt tax-papers --auto   5-second visible countdown
rem   Drag a profile (.json) onto this file to run it.
rem Make or change profiles inside dsize:  hunt new <name>   hunt edit <name>   hunt show <name>
rem Hunter never runs hidden, minimised, at log-on, on a schedule or when a USB stick is plugged in.
setlocal
setlocal EnableDelayedExpansion
set "DSIZE_CLICK="
rem Work on a copy: replacing text in cmdcmdline itself changes it for good, and the check below then never matches.
set "DSIZE_CMDLINE=!cmdcmdline!"
set "DSIZE_CMDLINE=!DSIZE_CMDLINE:"='!"
if /i not "!DSIZE_CMDLINE:/c =!"=="!DSIZE_CMDLINE!" set "DSIZE_CLICK=1"
endlocal & set "DSIZE_CLICK=%DSIZE_CLICK%" & set "DSIZE_CMDLINE=%DSIZE_CMDLINE%"
"%~dp0python\python.exe" -I "%~dp0dsize.py" --hunt %*
if errorlevel 1 pause
