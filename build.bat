@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================
echo  Skriv - gerando instalador Windows
echo  Pasta: %CD%
echo ============================================
echo.

set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

"%PY%" -m PyInstaller --version >nul 2>nul
if errorlevel 1 (
    echo PyInstaller nao encontrado. Rode instalar.bat primeiro.
    echo Se ja instalou as dependencias:
    echo   .venv\Scripts\python.exe -m pip install pyinstaller
    pause
    exit /b 1
)

if not exist "assets\Skriv.ico" (
    echo Gerando assets\Skriv.ico a partir da logo...
    "%PY%" gerar_ico.py
)

set "ICON="
if exist "assets\Skriv.ico" set "ICON=--icon assets\Skriv.ico"

set "VERSAO="
if exist "version_info.txt" set "VERSAO=--version-file version_info.txt"

echo [1/2] Gerando pasta com o executavel (onedir)...
"%PY%" -m PyInstaller --noconfirm --clean --onedir --windowed ^
  --name Skriv ^
  --collect-all faster_whisper ^
  --collect-all ctranslate2 ^
  --collect-all av ^
  --collect-all onnxruntime ^
  --collect-all tokenizers ^
  --collect-all huggingface_hub ^
  --collect-all sounddevice ^
  --collect-all webview ^
  --collect-all pythonnet ^
  --exclude-module customtkinter ^
  --exclude-module torch ^
  --exclude-module transformers ^
  --exclude-module matplotlib ^
  --add-data "src\ui\web;src\ui\web" ^
  %ICON% %VERSAO% ^
  main.py

if errorlevel 1 goto :erro_build

if not exist "dist\Skriv\Skriv.exe" (
    echo.
    echo O PyInstaller terminou, mas dist\Skriv\Skriv.exe nao existe.
    goto :erro_build
)

echo.
echo [2/2] Localizando o Inno Setup 6...
call :detectar_iscc

if not defined ISCC (
    echo.
    echo Inno Setup 6 nao encontrado nos locais habituais.
    set "RESP="
    set /p "RESP=Instalar automaticamente com winget? [S/n]: "
    if /i "%RESP%"=="n" goto :sem_inno

    where winget >nul 2>nul
    if errorlevel 1 goto :sem_winget

    winget install --id JRSoftware.InnoSetup --exact --accept-package-agreements --accept-source-agreements
    if errorlevel 1 goto :sem_inno

    echo.
    echo Procurando o ISCC novamente apos a instalacao...
    call :detectar_iscc
)

if not defined ISCC goto :sem_inno

"%ISCC%" "scripts\skriv.iss"
if errorlevel 1 (
    echo.
    echo Falha ao gerar o instalador. O executavel esta em dist\Skriv\Skriv.exe.
    goto :fim
)

echo.
echo Concluido!
echo   Inno Setup: %ISCC%
echo   Executavel: dist\Skriv\Skriv.exe
echo   Instalador: installer\SkrivSetup.exe
goto :fim

:detectar_iscc
set "ISCC="
set "_PF=%ProgramFiles%"
set "_PF86=%ProgramFiles(x86)%"
set "_LA=%LOCALAPPDATA%"

for %%P in (
    "%_PF%\Inno Setup 6\ISCC.exe"
    "%_PF86%\Inno Setup 6\ISCC.exe"
    "%_LA%\Programs\Inno Setup 6\ISCC.exe"
    "%_LA%\Programs\Inno Setup\ISCC.exe"
) do if exist %%P set "ISCC=%%~P"

if not defined ISCC (
    for /f "delims=" %%I in ('where iscc.exe 2^>nul') do set "ISCC=%%I"
)
if not defined ISCC (
    for /f "delims=" %%I in ('where /R "%_PF%" ISCC.exe 2^>nul') do if not defined ISCC set "ISCC=%%I"
)
if not defined ISCC (
    for /f "delims=" %%I in ('where /R "%_PF86%" ISCC.exe 2^>nul') do if not defined ISCC set "ISCC=%%I"
)
if not defined ISCC (
    for /f "delims=" %%I in ('where /R "%_LA%" ISCC.exe 2^>nul') do if not defined ISCC set "ISCC=%%I"
)
goto :eof

:sem_winget
echo.
echo winget nao encontrado neste Windows.
echo Instale manualmente: https://jrsoftware.org/isinfo.php
goto :sem_inno

:sem_inno
echo.
echo O executavel esta pronto em:
echo   dist\Skriv\Skriv.exe
echo Para gerar o setup.exe, instale o Inno Setup 6:
echo   https://jrsoftware.org/isinfo.php
echo Depois rode build.bat novamente.
goto :fim

:erro_build
echo.
echo Falha ao gerar o executavel.
goto :fim

:fim
echo.
pause
