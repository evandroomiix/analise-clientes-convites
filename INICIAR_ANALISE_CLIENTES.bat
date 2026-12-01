@echo off
chcp 65001 >nul
title Lojas Nordestina - Análise de Clientes para Campanhas
cd /d "%~dp0"
echo Iniciando o Sistema de Análise de Clientes...
py -3.11 app_analise_clientes.py
if errorlevel 1 (
    echo.
    echo Ocorreu um erro ao iniciar a aplicação.
    pause
)

