@echo off
rem Deja en LIV_CASA la carpeta donde LIV guarda lo suyo en este PC.
rem
rem Es %LOCALAPPDATA%\GELA\LIV. Pero LIV se llamo ALPHA: quien ya la tenia
rem instalada guarda en GELA\ALPHA el oido, la voz y sus datos, y ahi se
rem quedan, sin mover ni volver a bajar nada. La carpeta nueva manda en
rem cuanto existe. Es la misma cuenta que hace nucleo\lugar.py.
set "LIV_CASA=%LOCALAPPDATA%\GELA\LIV"
if exist "%LIV_CASA%\" exit /b 0
if exist "%LOCALAPPDATA%\GELA\ALPHA\" set "LIV_CASA=%LOCALAPPDATA%\GELA\ALPHA"
exit /b 0
