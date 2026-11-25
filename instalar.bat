@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================
echo  Skriv - instalacao
echo  Pasta: %CD%
echo ============================================
echo.

python --version
if errorlevel 1 (
    echo Python nao encontrado no PATH.
    echo Instale o Python 3.12+ em https://www.python.org/downloads/
    echo e marque "Add Python to PATH".
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Criando ambiente virtual. Pode demorar 1-2 minutos...
    python -m venv .venv
    if errorlevel 1 (
        echo.
        echo O venv padrao falhou. Tentando com virtualenv...
        python -m pip install --upgrade pip
        python -m pip install virtualenv
        python -m virtualenv .venv
    )
)

if not exist ".venv\Scripts\python.exe" (
    echo Falha ao criar o ambiente virtual.
    pause
    exit /b 1
)

call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

echo.
echo ============================================
echo  Instalacao concluida!
echo  Para iniciar:        python main.py
echo  Para validar:        validar.bat
echo  Para gerar setup.exe: build.bat (Inno Setup 6)
echo.
echo  Requisitos do Windows: WebView2 Runtime e
echo  Visual C++ 2015-2022 x64. O setup.exe verifica ambos.
echo ============================================
pause
