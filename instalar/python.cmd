@echo off
set "ALPHAPY="
for %%V in (3.12 3.11 3.13 3.14) do (
 for /f "delims=" %%P in ('py -%%V -I -c "import sys; print(sys.executable)" 2^>nul') do if exist "%%P" if not defined ALPHAPY set "ALPHAPY=%%P"
 if defined ALPHAPY goto found
)
:paths
for %%V in (312 311 313 314) do (
 if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" set "ALPHAPY=%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"
 if defined ALPHAPY goto found
 if exist "%ProgramFiles%\Python%%V\python.exe" set "ALPHAPY=%ProgramFiles%\Python%%V\python.exe"
 if defined ALPHAPY goto found
)
if defined ALPHA_TRIED goto manual
set "ALPHA_TRIED=1"
echo ALPHA necesita Python de 64 bits. No se encontro en las rutas habituales.
choice /C SN /M "Instalar Python 3.12 con WinGet desde Internet"
if errorlevel 2 goto manual
winget install --id Python.Python.3.12 -e --scope user --source winget
goto paths
:manual
echo Instala Python 3.12 para Windows desde https://www.python.org/downloads/windows/
echo Luego abre nuevamente el iniciador.
exit /b 1
:found
"%ALPHAPY%" -I -c "import struct,sys,sqlite3; sys.exit(0 if struct.calcsize('P') == 8 and sys.version_info >= (3,11) else 1)"
if errorlevel 1 goto manual
exit /b 0
