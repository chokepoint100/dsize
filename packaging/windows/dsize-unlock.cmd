@echo off
rem dsize unlock launcher (1.17). What "Unlock with DSIZE" on a folder's right-click menu runs (lock register adds it).
rem Unlock-only: no scan, no drive list. Asks the passphrase, puts the folder's files back, opens the folder.
rem On a folder that isn't locked by dsize it just says so.   Typed:  dsize-unlock "D:\Private"
setlocal
setlocal EnableDelayedExpansion
set "DSIZE_CLICK="
rem Work on a copy: replacing text in cmdcmdline itself changes it for good, and the check below then never matches.
set "DSIZE_CMDLINE=!cmdcmdline!"
set "DSIZE_CMDLINE=!DSIZE_CMDLINE:"='!"
if /i not "!DSIZE_CMDLINE:/c =!"=="!DSIZE_CMDLINE!" set "DSIZE_CLICK=1"
endlocal & set "DSIZE_CLICK=%DSIZE_CLICK%" & set "DSIZE_CMDLINE=%DSIZE_CMDLINE%"
"%~dp0python\python.exe" -I "%~dp0dsize.py" --unlock %*
if errorlevel 1 pause
