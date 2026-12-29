@echo off
chcp 65001 >nul
cd /d "%~dp0"
title J.A.R.V.I.S - Modo console (microfone local)
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
:: Conversa direto pelo microfone/alto-falante do PC, sem navegador nem Electron.
:: A API do painel sobe junto (opcional) para lembretes, configuracoes e logs.
"venv\Scripts\python.exe" -c "import launcher; launcher.start('api'); launcher.set_desired('api', True)"
"venv\Scripts\python.exe" -u agent.py console
pause
