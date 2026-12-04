@echo off
chcp 65001 >nul
title Chess Arena - Web
if not exist .venv ( echo Run setup.bat first. & pause & exit /b 1 )
call .venv\Scripts\activate.bat
set APP_ENV=development
python run.py
pause
