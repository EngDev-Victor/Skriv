@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================
echo  Skriv - preparar repositorio no GitHub
echo ============================================
echo.

git --version >nul 2>nul
if errorlevel 1 (
    echo Git nao encontrado no PATH. Instale: https://git-scm.com/download/win
    pause
    exit /b 1
)

if not exist ".git" (
    echo Criando repositorio local...
    git init
)

echo Conferindo o que sera enviado...
git status --short

git add .
git commit -m "Skriv 1.0: interface pywebview, instalador e documentacao"
if errorlevel 1 (
    echo.
    echo Nada para commitar ou o commit falhou.
    pause
    exit /b 1
)

set "REMOTO="
set /p REMOTO="URL do repositorio no GitHub (deixe vazio para nao enviar): "
if defined REMOTO (
    git remote remove origin 2>nul
    git remote add origin "%REMOTO%"
    git branch -M main
    git push -u origin main
    if errorlevel 1 (
        echo.
        echo Falha no push. Confira a URL e suas credenciais do GitHub.
    ) else (
        echo.
        echo Publicado com sucesso.
    )
) else (
    echo.
    echo Commit local criado. Quando quiser, rode novamente com a URL.
)

echo.
echo Dica: antes de publicar, rode validar.bat e build.bat.
pause
