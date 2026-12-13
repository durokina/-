@echo off
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    py -3.12 -m venv .venv 2>nul || python -m venv .venv
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)

if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo.
    echo Fill in .env: BOT_TOKEN and ADMIN_IDS, save the file, then run start.bat again.
    notepad ".env"
    exit /b
)

".venv\Scripts\python.exe" -X utf8 bot.py
pause
