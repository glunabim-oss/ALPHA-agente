@echo off
rem Mira que PC es este (procesador, memoria, tarjetas graficas) y deja el plan
rem en variables: ALPHA_PLAN_OIDO (small o medium), ALPHA_PLAN_DONDE (cuda o cpu)
rem y ALPHA_FALTA_OIDO, _MEDIANO, _CUDA, _VOZ, _ALGO (1 si falta instalarlo).
rem Por un archivo y no por for /f: las comillas de las rutas ahi se rompen.
if not defined ALPHAPY call "%~dp0python.cmd"
if not defined ALPHAPY exit /b 1
set "ALPHA_PLAN_CMD=%TEMP%\alpha_plan_%RANDOM%%RANDOM%.cmd"
"%ALPHAPY%" -E -s -B -m nucleo.maquina --cmd > "%ALPHA_PLAN_CMD%"
if errorlevel 1 goto mal
call "%ALPHA_PLAN_CMD%"
del /q "%ALPHA_PLAN_CMD%" 2>nul
set "ALPHA_PLAN_CMD="
if not defined ALPHA_PLAN_OIDO exit /b 1
exit /b 0
:mal
del /q "%ALPHA_PLAN_CMD%" 2>nul
set "ALPHA_PLAN_CMD="
exit /b 1
