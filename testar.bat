@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Rode instalar.bat primeiro para criar o ambiente virtual.
  pause
  exit /b 1
)

call .venv\Scripts\activate.bat
python main.py
pause
