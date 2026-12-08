@echo off
setlocal
title XPS Peak Fitting
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" -OpenBrowser
if errorlevel 1 (
    echo.
    echo XPS startup failed. See the error above.
)
pause
endlocal
