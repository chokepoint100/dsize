@echo off
rem Runs dsize as Administrator (complete scan). Windows will ask for permission.
rem Not an administrator account? Windows asks for an administrator's name and password. Without one,
rem choose No, and use dsize.cmd instead: it works the same, but folders it can't read are listed as unreadable.
rem 1.10.3: the Administrator window opens in Windows Terminal when it is installed (see dsize.cmd).
net session >nul 2>&1
if not errorlevel 1 goto run
if "%~1"=="" (
  powershell -NoProfile -Command "Start-Process -FilePath '%~dp0dsize.cmd' -Verb RunAs"
) else (
  powershell -NoProfile -Command "Start-Process -FilePath '%~dp0dsize.cmd' -ArgumentList '%*' -Verb RunAs"
)
exit /b
:run
call "%~dp0dsize.cmd" %*
