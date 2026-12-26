@echo off
setlocal
title LIV
cd /d "%~dp0"
if not exist "liv.py" goto falta
call "instalar\python.cmd"
if errorlevel 1 goto sinpython
rem La primera vez instala el paquete de Claude en la carpeta de LIV. Luego no hace nada.
"%LIVPY%" -E -s -B -m nucleo.prepara
if errorlevel 1 goto sinpaquete
"%LIVPY%" -E -s -B -u "liv.py"
if errorlevel 1 goto fallo
exit /b 0
:falta
echo Falta liv.py. Extrae el ZIP completo y abre este archivo desde la carpeta extraida.
pause
exit /b 1
:sinpython
echo LIV no ha podido arrancar. Lo de arriba dice por que.
pause
exit /b 1
:sinpaquete
echo.
echo No se ha podido preparar LIV. Lo de arriba dice por que.
echo Comprueba que hay internet y vuelve a abrir este archivo.
pause
exit /b 1
:fallo
echo.
echo LIV se ha cerrado con un error. Copia lo de arriba y mandaselo a Claude.
pause
exit /b 1
