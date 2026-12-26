@echo off
setlocal
title LIV - preparar el oido y la voz
cd /d "%~dp0"
if not exist "liv.py" goto falta
set "LIV_PREPARAR_CALLADO="
if defined LIV_SIN_PREGUNTAS set "LIV_PREPARAR_CALLADO=1"
echo.
echo   LIV mira que PC es este y le instala el oido y la voz que le van bien.
echo   No hay que saber que tarjeta lleva: lo reconoce sola.
call "instalar\python.cmd"
if errorlevel 1 goto mal
"%LIVPY%" -E -s -B -m nucleo.maquina
call "instalar\plan.cmd"
if errorlevel 1 goto mal
if "%LIV_FALTA_ALGO%"=="0" goto nada
set "LIV_PONER_VOZ=%LIV_FALTA_VOZ%"
rem LIV, cuando instala sola al abrirse, no baja la voz natural (9 GB) sin que se lo pidan.
if defined LIV_SIN_VOZ_NATURAL set "LIV_PONER_VOZ=0"
if defined LIV_SIN_PREGUNTAS goto adelante
choice /C SN /M "Instalar ahora lo que falta"
if errorlevel 2 exit /b 0
if "%LIV_FALTA_VOZ%"=="0" goto adelante
echo.
echo   La voz natural son unos 9 GB y tarda un buen rato en bajar.
echo   Sin ella LIV habla con la voz de Windows.
choice /C SN /M "Instalar tambien la voz natural"
if errorlevel 2 set "LIV_PONER_VOZ=0"
:adelante
rem A partir de aqui las piezas no preguntan: ya se ha decidido.
set "LIV_SIN_PREGUNTAS=1"
set "LIV_HECHO_MAL="
if "%LIV_FALTA_OIDO%%LIV_FALTA_MEDIANO%"=="00" goto grafica
call "%~dp0ACTIVAR_AUDIO.cmd"
if errorlevel 1 goto mal
:grafica
if "%LIV_FALTA_CUDA%"=="0" goto voz
call "%~dp0ACTIVAR_GRAFICA.cmd"
if errorlevel 1 set "LIV_HECHO_MAL=las bibliotecas de la grafica"
:voz
if "%LIV_PONER_VOZ%"=="0" goto fin
call "%~dp0ACTIVAR_VOZ_NATURAL.cmd"
if errorlevel 1 set "LIV_HECHO_MAL=la voz natural"
:fin
cd /d "%~dp0"
echo.
echo   ---------------------------------------------------------------
"%LIVPY%" -E -s -B -m nucleo.maquina
if defined LIV_HECHO_MAL echo   No se ha podido instalar: %LIV_HECHO_MAL%. Lo de arriba dice por que.
if defined LIV_HECHO_MAL echo   LIV funciona igual, sin eso.
echo   Cierra LIV si estaba abierta y vuelve a abrirla con INICIAR_LIV.cmd.
echo   ---------------------------------------------------------------
if not defined LIV_PREPARAR_CALLADO pause
exit /b 0
:nada
echo   Ya esta todo instalado para este PC. No hay nada que hacer.
if not defined LIV_SIN_PREGUNTAS pause
exit /b 0
:falta
echo Falta liv.py. Extrae el ZIP completo y abre este archivo desde la carpeta extraida.
pause
exit /b 1
:mal
echo.
echo   No se ha podido preparar. Lo de arriba dice por que. Comprueba internet.
if not defined LIV_SIN_PREGUNTAS pause
exit /b 1
