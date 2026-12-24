@echo off
setlocal
title ALPHA - Reconocimiento de voz local
cd /d "%~dp0"
echo Esto instala el oido de ALPHA, para que te entienda cuando le hablas.
echo Necesita internet. Con tarjeta grafica NVIDIA baja unos 2,5 GB; sin ella, 1 GB.
echo Los audios se procesan en este PC. No se envian a ningun servicio externo.
if defined ALPHA_SIN_PREGUNTAS goto adelante
choice /C SN /M "Preparar el oido"
if errorlevel 2 exit /b 0
:adelante
call "%~dp0instalar\python.cmd"
if errorlevel 1 goto fail
set "VENV=%LOCALAPPDATA%\GELA\ALPHA\voz"
"%ALPHAPY%" -I -m venv "%VENV%"
if errorlevel 1 goto fail
"%VENV%\Scripts\python.exe" -I -m pip install --only-binary=:all: "faster-whisper==1.2.1"
if errorlevel 1 goto fail
"%VENV%\Scripts\python.exe" -I "sentidos\audio.py" --preparar
if errorlevel 1 goto fail
rem El oido mediano entiende mejor, pero sin una tarjeta NVIDIA que pueda con el
rem tarda demasiado por frase: ahi se queda el pequeno. Lo decide el plan, que
rem mira que PC es este.
if not defined ALPHA_PLAN_OIDO call "%~dp0instalar\plan.cmd"
if /i not "%ALPHA_PLAN_OIDO%"=="medium" goto sin_grafica
echo.
echo Bajando tambien el oido mediano (1,5 GB): entiende el espanol bastante mejor.
set "ALPHA_OIDO=medium"
"%VENV%\Scripts\python.exe" -I "sentidos\audio.py" --preparar
if errorlevel 1 echo No se pudo bajar el oido mediano. ALPHA usara el pequeno, que entiende peor.
goto listo
:sin_grafica
echo.
echo A este PC le va el oido pequeno: no tiene una tarjeta NVIDIA que pueda
echo con el mediano. Entiende algo peor, pero responde a tiempo.
:listo
echo Oido listo. Cierra ALPHA y vuelve a abrirla con INICIAR_ALPHA.cmd.
if not defined ALPHA_SIN_PREGUNTAS pause
exit /b 0
:fail
echo No se pudo preparar el oido. Lo de arriba dice por que. Comprueba internet.
if not defined ALPHA_SIN_PREGUNTAS pause
exit /b 1
