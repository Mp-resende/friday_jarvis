@echo off
:: Muda para o diretório do próprio .bat (evita problemas com caracteres especiais no caminho)
cd /d "%~dp0"

TITLE Ouvinte Jarvis (Wake Word)
echo ---------------------------------------------------
echo     [OUVINTE] Iniciando Monitoramento...
echo ---------------------------------------------------

if exist venv\Scripts\activate (
    call venv\Scripts\activate
    python wake_word.py
    if errorlevel 1 timeout /t 30
) else (
    echo [ERRO] venv nao encontrado em: %cd%
    echo Certifique-se de que o arquivo .bat esta na raiz do projeto.
    pause
)
