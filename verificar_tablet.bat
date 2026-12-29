@echo off
title Jarvis - verificar tablet
rem Mudar o firewall exige administrador: pede a permissao e reabre
net session >nul 2>&1
if errorlevel 1 (
  set "JARVIS_BAT=%~f0"
  powershell -NoProfile -Command "Start-Process -FilePath $env:JARVIS_BAT -Verb RunAs"
  exit /b
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\verificar_tablet.ps1"
pause
