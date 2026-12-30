@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo ========================================================
echo   LOJAS NORDESTINA - COMPILAÇÃO DO ANALISADOR DE CLIENTES
echo ========================================================
echo.

set "PASTA_ATUAL=%~dp0"
cd /d "%PASTA_ATUAL%"

set "NOME_SCRIPT=app_analise_clientes.py"
set "NOME_APP=Analise_Clientes_Convites"
set "ICONE=clientes.ico"
set "EXTRA_DATA=--add-data logo_header.png;. --add-data clientes.ico;. --add-data clientes.png;. --add-data DATA_MYSOFT/mysoft_historico.db;DATA_MYSOFT"

set "EXCLUDES=--exclude-module torch --exclude-module torchaudio --exclude-module torchcodec --exclude-module scipy --exclude-module PySide6 --exclude-module PyQt5 --exclude-module PyQt6 --exclude-module IPython --exclude-module pytest"

echo [1/3] Encerrando processos antigos...
taskkill /f /im "%NOME_APP%.exe" >nul 2>&1

echo.
echo [2/3] Compilando executável com PyInstaller...
py -3.11 -m PyInstaller --clean --noconsole --onefile --icon="%ICONE%" %EXTRA_DATA% %EXCLUDES% --name "%NOME_APP%" "%NOME_SCRIPT%"

if not exist "dist\%NOME_APP%.exe" (
    echo.
    echo [ERRO] Falha na compilação.
    pause
    exit /b 1
)

echo.
echo [3/3] Abrindo pasta com o executável compilado...
explorer "dist"

echo.
echo ========================================================
echo   COMPILAÇÃO CONCLUÍDA COM SUCESSO!
echo ========================================================
pause
exit /b 0

