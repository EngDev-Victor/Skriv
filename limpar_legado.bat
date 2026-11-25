@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================
echo  Skriv - removendo interface legada
echo ============================================
echo.
echo Esta etapa remove apenas arquivos que NAO sao mais usados
echo pela interface HTML/pywebview. Seus dados em %%USERPROFILE%%\RakTarks
echo nao sao afetados.
echo.

for %%F in (
  "src\ui\theme.py"
  "src\ui\layout.py"
  "src\ui\skriv_theme.json"
  "src\ui\tray.py"
) do if exist "%%~F" (
  del /q "%%~F"
  echo Removido: %%~F
)

for %%D in (
  "src\ui\views"
  "src\ui\widgets"
) do if exist "%%~D" (
  rmdir /s /q "%%~D"
  echo Removida: %%~D
)

for /d /r "src" %%D in (__pycache__) do if exist "%%~D" rmdir /s /q "%%~D"
if exist "__pycache__" rmdir /s /q "__pycache__"

echo.
echo Limpeza concluida. Rode build.bat em seguida.
pause
