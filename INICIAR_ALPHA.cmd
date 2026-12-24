@echo off
setlocal
title ALPHA
cd /d "%~dp0"
if not exist "alpha.py" goto falta
call "instalar\python.cmd"
if errorlevel 1 goto sinpython
rem La primera vez instala el paquete de Claude en la carpeta de ALPHA. Luego no hace nada.
"%ALPHAPY%" -E -s -B -m nucleo.prepara
if errorlevel 1 goto sinpaquete
"%ALPHAPY%" -E -s -B -u "alpha.py"
if errorlevel 1 goto fallo
exit /b 0
:falta
echo Falta alpha.py. Extrae el ZIP completo y abre este archivo desde la carpeta extraida.
pause
exit /b 1
:sinpython
echo ALPHA necesita Python. Instalalo y vuelve a abrir este archivo.
pause
exit /b 1
:sinpaquete
echo.
echo No se ha podido preparar ALPHA. Lo de arriba dice por que.
echo Comprueba que hay internet y vuelve a abrir este archivo.
pause
exit /b 1
:fallo
echo.
echo ALPHA se ha cerrado con un error. Copia lo de arriba y mandaselo a Claude.
pause
exit /b 1
