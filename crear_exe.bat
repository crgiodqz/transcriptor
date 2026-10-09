@echo off
rem Doble clic para generar la app empaquetada en dist\Transcriptor\Transcriptor.exe
cd /d "%~dp0"
title Transcriptor - crear .exe
call _comun.bat requirements-dev.txt || exit /b 1
echo.
echo  1/3 Corriendo pruebas...
".venv\Scripts\python.exe" -m pytest -q
if errorlevel 1 (
  echo  Las pruebas fallaron: no genero el .exe. Mandale a Claude lo que aparece arriba.
  pause
  exit /b 1
)
echo.
echo  2/3 Empaquetando (tarda unos minutos)...
".venv\Scripts\python.exe" -m PyInstaller transcriptor.spec --noconfirm --clean --log-level WARN
if errorlevel 1 (
  echo  No se pudo generar el .exe. Mandale a Claude lo que aparece arriba.
  pause
  exit /b 1
)
echo.
echo  3/3 Instalando...
".venv\Scripts\python.exe" herramientas\instalar.py
if errorlevel 1 (
  pause
  exit /b 1
)
echo.
echo  LISTO. Desde ahora abri la app con el icono "Transcriptor" del Escritorio
echo  o buscandola en el menu Inicio. Ya no hace falta usar los .bat.
echo  (Para pasarla a otra PC: copia la carpeta dist\Transcriptor completa.)
pause
