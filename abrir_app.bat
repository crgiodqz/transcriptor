@echo off
rem Doble clic para abrir la app durante el desarrollo.
cd /d "%~dp0"
title Transcriptor
call _comun.bat requirements.txt || exit /b 1
start "" ".venv\Scripts\pythonw.exe" iniciar.py
