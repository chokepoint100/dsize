@echo off
rem dsize relock launcher (1.18.1). What "Relock with dsize" on an unlocked folder's right-click menu runs.
rem Relock-only: no scan. The usual lock screen, typed LOCK n FILES, a new passphrase twice (never saved).
rem On a folder that is locked already it just says so.   Typed:  dsize-relock "D:\Private"
setlocal
setlocal EnableDelayedExpansion
set "DSIZE_CLICK="
if /i not "!cmdcmdline:/c =!"=="!cmdcmdline!" set "DSIZE_CLICK=1"
set "DSIZE_CMDLINE=!cmdcmdline:"='!"
endlocal & set "DSIZE_CLICK=%DSIZE_CLICK%" & set "DSIZE_CMDLINE=%DSIZE_CMDLINE%"
"%~dp0python\python.exe" -I "%~dp0dsize.py" --relock %*
if errorlevel 1 pause
