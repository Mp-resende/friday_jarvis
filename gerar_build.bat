@echo off
chcp 65001 >nul
cd /d "%~dp0jarvis-gui"
title J.A.R.V.I.S - gerando o aplicativo
set "LOG=..\KMS\logs\build.log"
echo Gerando jarvis.exe em release. Pode levar alguns minutos; nao feche esta janela.
echo INICIO %date% %time% > "%LOG%"
taskkill /f /im jarvis.exe >nul 2>&1
call npm run build >> "%LOG%" 2>&1
if errorlevel 1 goto :erro
copy /y "dist\J.A.R.V.I.S 1.0.0.exe" "..\jarvis.exe" >> "%LOG%" 2>&1
if errorlevel 1 goto :erro
copy /y "dist\J.A.R.V.I.S Setup 1.0.0.exe" "..\jarvis-setup.exe" >> "%LOG%" 2>&1
if errorlevel 1 goto :erro
echo RESULTADO OK >> "%LOG%"
echo Build concluido.
pause
exit /b 0
:erro
echo RESULTADO FALHOU >> "%LOG%"
echo [ERRO] Veja KMS\logs\build.log
pause
exit /b 1
