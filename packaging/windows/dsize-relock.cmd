@echo off
rem dsize relock launcher (1.18.1). What "Relock with DSIZE" on an unlocked folder's right-click menu runs.
rem Relock-only: no scan. The usual lock screen, typed LOCK n FILES, a new passphrase twice (never saved).
rem On a folder that is locked already it just says so.   Typed:  dsize-relock "D:\Private"
setlocal
setlocal EnableDelayedExpansion
set "DSIZE_CLICK="
rem Work on a copy: replacing text in cmdcmdline itself changes it for good, and the check below then never matches.
set "DSIZE_CMDLINE=!cmdcmdline!"
set "DSIZE_CMDLINE=!DSIZE_CMDLINE:"='!"
if /i not "!DSIZE_CMDLINE:/c =!"=="!DSIZE_CMDLINE!" set "DSIZE_CLICK=1"
endlocal & set "DSIZE_CLICK=%DSIZE_CLICK%" & set "DSIZE_CMDLINE=%DSIZE_CMDLINE%"
"%~dp0python\python.exe" -I "%~dp0dsize.py" --relock %*
if errorlevel 1 pause
