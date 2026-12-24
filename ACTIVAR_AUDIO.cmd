@echo off
setlocal
title ALPHA - Reconocimiento de voz local
cd /d "%~dp0"
echo Opcional. Necesitas Internet para instalar faster-whisper y el modelo small.
echo Los audios se procesaran en este PC. No se enviaran a un servicio externo.
choice /C SN /M "Preparar el motor de audio"
if errorlevel 2 exit /b 0
call "%~dp0instalar\python.cmd"
if errorlevel 1 goto fail
set "VENV=%LOCALAPPDATA%\GELA\ALPHA\voz"
"%ALPHAPY%" -I -m venv "%VENV%"
if errorlevel 1 goto fail
"%VENV%\Scripts\python.exe" -I -m pip install --only-binary=:all: "faster-whisper==1.2.1"
if errorlevel 1 goto fail
"%VENV%\Scripts\python.exe" -I "sentidos\audio.py" --preparar
if errorlevel 1 goto fail
echo Motor listo. Cierra ALPHA y vuelve a abrirla con INICIAR_ALPHA.cmd.
pause
exit /b 0
:fail
echo No se pudo preparar el audio. Comprueba Internet y Python 3.12 x64.
pause
exit /b 1
