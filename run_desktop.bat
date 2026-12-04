@echo off
chcp 65001 >nul
title Chess Arena - Desktop
if not exist .venv ( echo Run setup.bat first. & pause & exit /b 1 )
call .venv\Scripts\activate.bat
python desktop\desktop_launcher.py
