@echo off
rem Deja en LIVPY el Python con el que corre LIV.
rem
rem Vale el de LIV (el que ella misma se trae), o un Python 3.12 de 64 bits
rem que ya este instalado. Solo el 3.12: es con el que estan probados el oido
rem y la voz. Si no lo hay, se trae el suyo: unos 15 MB, sin preguntar, sin
rem permisos de administrador y sin tocar Windows.
rem Con LIV_PYTHON_PROPIO=1 se usa siempre el suyo, aunque haya otro.
set "LIVPY="
call "%~dp0casa.cmd"
set "LIV_CASA_PY=%LIV_CASA%\python312"
if exist "%LIV_CASA_PY%\python.exe" goto propio
if defined LIV_PYTHON_PROPIO goto trae
for /f "delims=" %%P in ('py -3.12 -I -c "import sys; print(sys.executable)" 2^>nul') do if exist "%%P" if not defined LIVPY set "LIVPY=%%P"
if defined LIVPY goto mira
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "LIVPY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if defined LIVPY goto mira
if exist "%ProgramFiles%\Python312\python.exe" set "LIVPY=%ProgramFiles%\Python312\python.exe"
if defined LIVPY goto mira
goto trae
:mira
"%LIVPY%" -I -c "import struct,sys,ssl,sqlite3,venv; sys.exit(0 if struct.calcsize('P') == 8 and sys.version_info[:2] == (3,12) else 1)" >nul 2>&1
if not errorlevel 1 exit /b 0
set "LIVPY="
:trae
echo.
echo   LIV se trae su propio Python: unos 15 MB, una sola vez.
echo   No instala nada en Windows ni pide permisos. Necesita internet.
echo.
powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "%~dp0python.ps1" "%LIV_CASA_PY%"
if errorlevel 1 goto manual
if not exist "%LIV_CASA_PY%\python.exe" goto manual
:propio
set "LIVPY=%LIV_CASA_PY%\python.exe"
"%LIVPY%" -I -c "import struct,sys,ssl,sqlite3,venv; sys.exit(0 if struct.calcsize('P') == 8 else 1)" >nul 2>&1
if not errorlevel 1 exit /b 0
if defined LIV_REINTENTO goto manual
rem El suyo esta roto (una descarga a medias, un antivirus): se trae otra vez.
set "LIV_REINTENTO=1"
rmdir /s /q "%LIV_CASA_PY%" >nul 2>&1
goto trae
:manual
set "LIVPY="
echo.
echo   No se ha podido preparar Python. Comprueba que hay internet y que este
echo   PC es Windows 10 u 11 de 64 bits, y vuelve a abrir el iniciador.
echo   Si sigue igual, instala Python 3.12 desde https://www.python.org/downloads/windows/
exit /b 1
