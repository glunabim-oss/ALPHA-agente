@echo off
rem Mira que PC es este (procesador, memoria, tarjetas graficas) y deja el plan
rem en variables: LIV_PLAN_OIDO (small o medium), LIV_PLAN_DONDE (cuda o cpu)
rem y LIV_FALTA_OIDO, _MEDIANO, _CUDA, _VOZ, _ALGO (1 si falta instalarlo).
rem Por un archivo y no por for /f: las comillas de las rutas ahi se rompen.
if not defined LIVPY call "%~dp0python.cmd"
if not defined LIVPY exit /b 1
set "LIV_PLAN_CMD=%TEMP%\liv_plan_%RANDOM%%RANDOM%.cmd"
"%LIVPY%" -E -s -B -m nucleo.maquina --cmd > "%LIV_PLAN_CMD%"
if errorlevel 1 goto mal
call "%LIV_PLAN_CMD%"
del /q "%LIV_PLAN_CMD%" 2>nul
set "LIV_PLAN_CMD="
if not defined LIV_PLAN_OIDO exit /b 1
exit /b 0
:mal
del /q "%LIV_PLAN_CMD%" 2>nul
set "LIV_PLAN_CMD="
exit /b 1
