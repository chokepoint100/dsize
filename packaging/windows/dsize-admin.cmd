@echo off
rem Runs dsize as Administrator (complete scan). Windows will ask for permission.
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
