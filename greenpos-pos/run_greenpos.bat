@echo off
rem ---------------------------------------------------------------------------
rem  GREENPOS launcher for Windows 11
rem
rem  Runs the app from source when Python is installed, otherwise falls back to
rem  the standalone build in dist\GreenPOS.exe.  Any arguments are passed on,
rem  e.g.  run_greenpos.bat --seed  or  run_greenpos.bat --ascii
rem ---------------------------------------------------------------------------
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if not errorlevel 1 (
    python -m greenpos %*
    goto :done
)

if exist "dist\GreenPOS.exe" (
    "dist\GreenPOS.exe" %*
    goto :done
)

echo.
echo   GREENPOS could not start.
echo.
echo   Neither Python nor dist\GreenPOS.exe was found.
echo   Install Python 3.10 or newer from https://www.python.org/downloads/
echo   and run:  pip install -r requirements.txt
echo.
pause

:done
endlocal
