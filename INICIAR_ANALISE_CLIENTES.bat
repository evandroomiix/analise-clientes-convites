@echo off
title Lojas Nordestina - Analise de Clientes para Campanhas
cd /d "%~dp0"
echo Iniciando o Sistema de Analise de Clientes...
py app_analise_clientes.py
if errorlevel 1 (
    echo.
    echo Ocorreu um erro ao iniciar a aplicacao.
    pause
)

