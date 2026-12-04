@echo off
chcp 65001 >nul
setlocal
title Chess Arena - Setup
echo ============================================
echo   CHESS ARENA - Setup / تثبيت المشروع
echo ============================================

where python >nul 2>nul
if errorlevel 1 (
  echo [X] Python was not found. Install Python 3.12 or newer (3.14 supported) from https://www.python.org and tick "Add to PATH".
  pause & exit /b 1
)
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)"
if errorlevel 1 (
  echo [X] Python 3.12+ is required.
  pause & exit /b 1
)

if not exist .venv (
  echo [1/5] Creating virtual environment .venv ...
  python -m venv .venv || (echo [X] venv failed & pause & exit /b 1)
)
call .venv\Scripts\activate.bat

echo [2/5] Installing requirements ...
python -m pip install --upgrade pip
pip install -r requirements-dev.txt || (echo [X] pip install failed & pause & exit /b 1)
pip install -r requirements-desktop.txt

if not exist .env (
  echo [3/5] Creating .env from .env.example ...
  copy .env.example .env >nul
  for /f %%k in ('python -c "import secrets; print(secrets.token_hex(32))"') do set NEWKEY=%%k
  powershell -NoProfile -Command "(Get-Content .env) -replace '^SECRET_KEY=.*', 'SECRET_KEY=%NEWKEY%' | Set-Content .env"
)

echo [4/5] Downloading the Socket.IO browser client (needed for online play) ...
python scripts\fetch_vendor.py

echo [5/5] Creating the database ...
flask --app run.py init-db

echo.
echo Done! Next steps:
echo   run.bat            - start the web platform  (http://127.0.0.1:5000)
echo   run_desktop.bat    - start the desktop app
echo   flask --app run.py create-admin   - create an administrator account
echo   python -m pytest   - run the tests
pause
