@echo off
chcp 65001 >nul
cd /d "%~dp0"
title J.A.R.V.I.S

if not exist "venv\Scripts\python.exe" (
  echo [ERRO] Ambiente virtual Python nao encontrado na pasta venv!
  echo Crie com:  python -m venv venv  e depois  venv\Scripts\pip install -r requirements.txt
  pause
  exit /b 1
)

:: Modo debug: mostra todos os logs no terminal
if /i "%~1"=="debug" (
  "venv\Scripts\python.exe" -u launcher.py
  pause
  exit /b
)

set "PORT=8002"
if exist ".env" (
  for /f "usebackq tokens=1,* delims==" %%A in (".env") do (
    if /i "%%A"=="PORT" set "PORT=%%B"
  )
)

echo ====================================================
echo             J.A.R.V.I.S  -  Iniciando               
echo ====================================================
echo.
echo [1/3] Iniciando supervisor e servicos em segundo plano...
start "" "venv\Scripts\pythonw.exe" launcher.py

echo [2/3] Aguardando a API responder na porta %PORT%...
set "API_ONLINE=0"
for /l %%N in (1,1,25) do (
  curl -s -m 1 "http://127.0.0.1:%PORT%/api/ping" >nul 2>&1
  if not errorlevel 1 (
    set "API_ONLINE=1"
    goto :api_pronta
  )
  ping 127.0.0.1 -n 2 >nul
)

:api_pronta
if "%API_ONLINE%"=="0" (
  echo.
  echo [AVISO] A API demorou para responder.
  echo Ultimos logs do launcher:
  echo ---------------------------------------------------------------
  if exist "KMS\logs\launcher.log" powershell -NoProfile -Command "Get-Content 'KMS\logs\launcher.log' -Tail 15"
  if exist "KMS\logs\api.out.log" powershell -NoProfile -Command "Get-Content 'KMS\logs\api.out.log' -Tail 15"
  echo ---------------------------------------------------------------
  echo Para ver os logs em tempo real, execute:  run_jarvis.bat debug
  pause
  exit /b 1
)

echo [3/3] Backend online com sucesso!
echo.
echo Abrindo interface desktop...
if exist "jarvis.exe" (
  start "" "jarvis.exe"
) else (
  start "" "http://127.0.0.1:%PORT%"
)

echo.
echo ====================================================
echo     J.A.R.V.I.S rodando em http://127.0.0.1:%PORT%
echo ====================================================
ping 127.0.0.1 -n 3 >nul
exit /b 0
