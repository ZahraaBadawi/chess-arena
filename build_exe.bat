@echo off
chcp 65001 >nul
title Chess Arena - Build EXE
if not exist .venv ( echo Run setup.bat first. & pause & exit /b 1 )
call .venv\Scripts\activate.bat
pip install -r requirements-desktop.txt
python scripts\fetch_vendor.py
echo Building with PyInstaller ...
pyinstaller desktop\chess_arena.spec --noconfirm --clean || (echo [X] PyInstaller failed & pause & exit /b 1)
echo.
echo Executable: dist\ChessArena\ChessArena.exe
set ISCC="%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist %ISCC% (
  echo Building the installer with Inno Setup ...
  %ISCC% desktop\installer.iss && echo Installer: dist\installer\
) else (
  echo Inno Setup 6 not found - skipping installer. Download: https://jrsoftware.org/isdl.php
)
pause
