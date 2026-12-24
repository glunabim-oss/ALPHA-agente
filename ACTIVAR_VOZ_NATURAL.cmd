@echo off
setlocal enabledelayedexpansion
title ALPHA - Instalar la voz natural
cd /d "%~dp0"
echo.
echo   Esto instala la voz natural de ALPHA.
echo.
echo   Son unos 9 GB en total y tarda un buen rato: el motor de voz,
echo   PyTorch para tu grafica (unos 3 GB) y el modelo (otros 3 GB).
echo   Necesitas ese espacio libre en el disco del sistema.
echo   Sin esto ALPHA habla con la voz de Windows, que suena a robot.
echo.
echo   La voz corre en tu PC. No sale nada a internet al hablar.
echo.
where nvidia-smi >nul 2>&1
if not errorlevel 1 goto con_grafica
echo   AVISO: este PC no tiene tarjeta grafica NVIDIA. La voz natural
echo   funcionaria con el procesador y tarda unos 15 segundos por frase:
echo   no sirve para conversar. Mejor quedate con la voz de Windows.
echo.
if defined ALPHA_SIN_PREGUNTAS goto con_grafica
choice /C SN /M "Instalarla de todas formas"
if errorlevel 2 exit /b 0
:con_grafica
if not defined ALPHA_SIN_PREGUNTAS pause
echo.

set "VENV=%LOCALAPPDATA%\GELA\ALPHA\voz"
set "LISTO=%LOCALAPPDATA%\GELA\ALPHA\voz-natural"
set "PY=%VENV%\Scripts\python.exe"
set "APUNTE=%TEMP%\alpha-torch.txt"
set "SALIDA=%TEMP%\alpha-voz-prueba.txt"
if not exist "%PY%" (
  echo   Falta el motor de voz. Ejecuta antes ACTIVAR_AUDIO.cmd.
  if not defined ALPHA_SIN_PREGUNTAS pause
  exit /b 1
)

echo   [1/4] El motor de voz y lo que necesita...
rem  Primero el motor, para que sea EL quien diga que PyTorch quiere. Fija la
rem  version al dedillo, y en Windows esa version sale de PyPI sin grafica.
"%PY%" -m pip install chatterbox-tts resemble-perth "setuptools<81"
if errorlevel 1 goto :malo

echo.
echo   [2/4] Cambiando PyTorch por el mismo, pero para tu grafica...
"%PY%" -I sentidos\torchver.py > "%APUNTE%"
if errorlevel 1 (
  echo   No se ha podido leer que PyTorch quedo puesto. Sigo sin grafica.
  goto :modelo
)
set /p VERSIONES=<"%APUNTE%"
del "%APUNTE%" >nul 2>&1
for /f "tokens=1,2,3" %%a in ("!VERSIONES!") do (
  set "TORCH=%%a"
  set "AUDIO=%%b"
  set "SABOR=%%c"
)
echo   PyTorch !TORCH! es el que pide el motor, y el puesto es de !SABOR!.
if not "!SABOR!"=="cpu" (
  echo   Ya es el de la grafica. No hay nada que cambiar.
  goto :modelo
)
rem  Se pide la version CON la marca (torch==2.6.0+cu126). Pedir "torch==2.6.0"
rem  a secas no sirve: pip mira solo el numero, ve que ya hay un 2.6.0 puesto,
rem  dice "already satisfied" y deja el de procesador. Pasaba en MOONBIM.
rem  cu128 y posteriores no traen las versiones que fija el motor hoy, asi que
rem  se prueban de la mas nueva a la mas vieja y se queda la primera que exista.
for %%I in (cu126 cu124 cu118) do (
  if not defined PUESTO (
    echo   Probando el indice %%I...
    "%PY%" -m pip install --index-url https://download.pytorch.org/whl/%%I torch==!TORCH!+%%I torchaudio==!AUDIO!+%%I
    if not errorlevel 1 set "PUESTO=%%I"
  )
)
if not defined PUESTO echo   Ningun indice de CUDA tiene esa version. La voz ira por el procesador.

:modelo
echo.
echo   [3/4] Descargando el modelo de voz (unos 3 GB). Esto tarda.
"%PY%" -I sentidos\speak.py --probar 2> "%SALIDA%"
if errorlevel 1 (
  type "%SALIDA%"
  goto :malo
)

echo.
echo   [4/4] Comprobando donde ha hablado...
set "DONDE=el procesador"
findstr /c:"ALPHA_SPEAK_OK cuda" "%SALIDA%" >nul && set "DONDE=la grafica"
del "%SALIDA%" >nul 2>&1
if not exist "%LISTO%" mkdir "%LISTO%"
echo listo> "%LISTO%\listo"
echo.
echo   ------------------------------------------------------------
echo   La voz natural esta lista, y habla en %DONDE%.
echo.
if "%DONDE%"=="el procesador" (
  echo   En el procesador tarda bastante en cada frase. Si tienes una
  echo   NVIDIA, ejecuta antes ACTIVAR_GRAFICA.cmd y vuelve a lanzar esto.
) else (
  echo   Ejecuta COMPROBAR.cmd para ver por que.
)
echo   ------------------------------------------------------------
echo.
if not defined ALPHA_SIN_PREGUNTAS pause
exit /b 0

:malo
echo.
echo   Algo ha fallado. Copia lo de arriba y pegaselo a Claude.
if not defined ALPHA_SIN_PREGUNTAS pause
exit /b 1
