@echo off
chcp 65001 >nul
cd /d "%~dp0"
title J.A.R.V.I.S - atualizando bibliotecas
set "PYTHONUTF8=1"
set "LOG=KMS\logs\atualizacao.log"
echo Atualizando as bibliotecas. Pode levar alguns minutos; nao feche esta janela.
echo Detalhes em %LOG%
echo INICIO %date% %time% > "%LOG%"
taskkill /f /im jarvis.exe >nul 2>&1
"venv\Scripts\python.exe" launcher.py --stop >> "%LOG%" 2>&1
if not exist requirements_anterior.txt "venv\Scripts\python.exe" -m pip freeze > requirements_anterior.txt
"venv\Scripts\python.exe" -m pip install --no-input -r requirements.txt pytest >> "%LOG%" 2>&1
if errorlevel 1 goto :erro
"venv\Scripts\python.exe" -m playwright install chromium >> "%LOG%" 2>&1
"venv\Scripts\python.exe" -m pytest -q tests >> "%LOG%" 2>&1
if errorlevel 1 goto :erro
echo RESULTADO OK >> "%LOG%"
echo Tudo certo. Abra o run_jarvis.bat.
pause
exit /b 0
:erro
echo RESULTADO FALHOU >> "%LOG%"
echo [ERRO] Veja %LOG%. Para voltar: venv\Scripts\pip install -r requirements_anterior.txt
pause
exit /b 1
