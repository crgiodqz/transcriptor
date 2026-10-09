@echo off
rem Prepara el entorno de Python (.venv). Lo usan los otros .bat; no hace falta abrirlo.
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto listo
echo.
echo  Primera vez: preparando la app. Puede tardar unos minutos...
echo.
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo  No encuentro Python. Instalalo desde https://www.python.org/downloads/
  echo  y marca la casilla "Add Python to PATH" durante la instalacion.
  pause
  exit /b 1
)
%PY% -m venv .venv
if errorlevel 1 (
  echo  No se pudo crear el entorno de Python.
  pause
  exit /b 1
)
:listo
".venv\Scripts\python.exe" herramientas\preparar.py %1
if errorlevel 1 (
  pause
  exit /b 1
)
exit /b 0
