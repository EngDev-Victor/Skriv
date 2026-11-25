@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

echo [1/3] Checando sintaxe...
"%PY%" -m py_compile main.py src\ui\app.py src\ui\bridge.py src\ui\js_api.py src\transcription\engine.py src\utils\crypto.py src\utils\preferencias.py src\services\recording_service.py src\services\storage_service.py src\core\api.py src\audio\wav_utils.py src\database\repository.py
if errorlevel 1 goto :erro

echo [2/3] Checando dependencias...
"%PY%" -m pip check
if errorlevel 1 goto :erro

echo [3/3] Checando arquivos da interface...
if not exist "src\ui\web\mockup.html" goto :erro
if not exist "src\ui\web\app.js" goto :erro

echo.
echo Validacao concluida.
pause
exit /b 0

:erro
echo.
echo Validacao falhou. Corrija o erro acima antes de gerar o instalador.
pause
exit /b 1
