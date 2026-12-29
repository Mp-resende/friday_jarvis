@echo off
cd /d "%~dp0"
taskkill /f /im jarvis.exe 2>nul
taskkill /f /im electron.exe 2>nul
"venv\Scripts\python.exe" launcher.py --stop
echo J.A.R.V.I.S encerrado.
ping 127.0.0.1 -n 2 >nul
