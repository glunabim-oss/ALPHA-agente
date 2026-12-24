@echo off
setlocal
title ALPHA - comprobacion
cd /d "%~dp0"
echo.
echo   Esto prueba de una pasada todo lo que solo se puede probar en tu PC:
echo   la conexion con Claude, las herramientas, la pantalla, la tecla de
echo   llamada, el oido y la voz. No cambia nada tuyo.
echo.
echo   Hace unas pocas llamadas de verdad a Claude: cuesta unos centimos.
echo   Tarda un par de minutos. Cierra ALPHA antes de empezar.
echo.
pause
call "instalar\python.cmd"
if errorlevel 1 goto sinpython
"%ALPHAPY%" -E -s -B -m nucleo.comprobar
echo.
echo   Copia todo lo de arriba y mandaselo a Claude, o manda el archivo
echo   comprobacion.json de la carpeta que se indica.
echo.
pause
exit /b 0
:sinpython
echo ALPHA necesita Python. Instalalo y vuelve a abrir este archivo.
pause
exit /b 1
