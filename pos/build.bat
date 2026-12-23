@echo off
rem Builds dist\GreenPOS.exe on Windows 11. Needs Python 3.11 or newer.
cd /d "%~dp0"
py -m pip install -r requirements.txt pyinstaller || exit /b 1
py -m PyInstaller --noconfirm --onefile --console --name GreenPOS --collect-all textual run.py || exit /b 1
echo Built dist\GreenPOS.exe
