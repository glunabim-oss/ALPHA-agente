@echo off
setlocal
title ALPHA - Whisper en la grafica
cd /d "%~dp0"
where nvidia-smi >nul 2>&1
if not errorlevel 1 goto hay_grafica
echo Este PC no tiene tarjeta grafica NVIDIA: esto no le sirve.
echo El oido de ALPHA ya funciona con el procesador.
if not defined ALPHA_SIN_PREGUNTAS pause
exit /b 0
:hay_grafica
echo Opcional. Hoy Whisper transcribe en el procesador: unos 3 segundos por frase.
echo En una NVIDIA puede ir bastante mas rapido, pero hacen falta las bibliotecas
echo de CUDA, que ocupan cerca de 1 GB y se descargan ahora.
echo.
echo Si no funciona no se rompe nada: ALPHA lo intenta una vez, lo apunta y
echo vuelve al procesador solo.
if defined ALPHA_SIN_PREGUNTAS goto baja
choice /C SN /M "Descargar las bibliotecas de CUDA"
if errorlevel 2 exit /b 0
:baja
set "VENV=%LOCALAPPDATA%\GELA\ALPHA\voz"
if not exist "%VENV%\Scripts\python.exe" goto sinaudio
rem La version de cuDNN depende de ctranslate2: la 4.5 y posteriores piden la 9,
rem las anteriores la 8. Se lee la instalada en vez de suponerla. Por un archivo
rem y no por for /f: ahi las comillas de la ruta se vuelven un campo de minas.
set "RESP=%TEMP%\alpha_cudnn.txt"
"%VENV%\Scripts\python.exe" -I "sentidos\cudnn.py" > "%RESP%"
if errorlevel 1 goto sinaudio
set "CUDNN="
set /p CUDNN=<"%RESP%"
del /q "%RESP%" 2>nul
if not defined CUDNN goto sinaudio
echo Usando cuDNN %CUDNN%, segun la version de ctranslate2 instalada.
"%VENV%\Scripts\python.exe" -I -m pip install --only-binary=:all: "nvidia-cublas-cu12" "nvidia-cudnn-cu12==%CUDNN%.*"
if errorlevel 1 goto fail
rem Olvidar lo que se decidio antes, para que vuelva a probar la grafica.
del /q "%LOCALAPPDATA%\GELA\ALPHA\whisper-small\motor" 2>nul
echo.
echo Listo. Ejecuta COMPROBAR.cmd: dira si el oido usa la grafica.
if not defined ALPHA_SIN_PREGUNTAS pause
exit /b 0
:sinaudio
echo Prepara primero el motor de voz con ACTIVAR_AUDIO.cmd.
if not defined ALPHA_SIN_PREGUNTAS pause
exit /b 1
:fail
echo No se pudieron descargar las bibliotecas. Comprueba Internet.
echo ALPHA sigue funcionando en el procesador.
if not defined ALPHA_SIN_PREGUNTAS pause
exit /b 1
