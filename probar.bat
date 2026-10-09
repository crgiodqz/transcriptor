@echo off
rem Doble clic para correr las pruebas automaticas (no gastan credito de OpenAI).
cd /d "%~dp0"
title Transcriptor - pruebas
call _comun.bat requirements-dev.txt || exit /b 1
echo.
echo  Corriendo pruebas...
echo.
".venv\Scripts\python.exe" -m pytest -q
set "RESULTADO=%errorlevel%"
echo.
if not "%RESULTADO%"=="0" (
  echo  ALGUNA PRUEBA FALLO (codigo %RESULTADO%). Mandale a Claude lo que aparece arriba.
) else (
  echo  TODO OK.
)
pause
