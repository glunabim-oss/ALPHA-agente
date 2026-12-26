r"""Cerrar los motores de voz y de oido que quedaron abiertos de otras veces.

Cada motor es un proceso aparte que ocupa memoria de la tarjeta grafica: la voz
unos 3,5 GB, el oido entre 0,6 y 3 GB. Si LIV se cierra mal, o arranca dos a
la vez, alguno se queda vivo sin que nadie le hable, y la tarjeta se va llenando
arranque tras arranque hasta que la voz deja de caber y falla sin explicarlo.

Solo se tocan procesos de Python que esten ejecutando los dos guiones de LIV
(sentidos\speak.py y sentidos\audio.py, o los del LIV anterior en motor\).
Nada mas del PC.
"""
from __future__ import annotations

import base64
import subprocess

from . import pc

# Se pasa codificada (-EncodedCommand) para no pelear con las comillas de la
# consola. Por la entrada estandar PowerShell la lee linea a linea, como si se
# tecleara, y una orden de varias lineas se queda a medias: en Windows de verdad
# no cerraba nada.
BUSCA = r"""
$ErrorActionPreference = 'SilentlyContinue'
$n = 0
Get-CimInstance Win32_Process | Where-Object {
    $_.Name -like 'python*' -and $_.ProcessId -ne $PID -and (
        $_.CommandLine -match '(sentidos|motor)[\\/](speak|audio)\.py' -or
        (($_.CommandLine -like '*GELA\LIV\voz*' -or $_.CommandLine -like '*GELA\ALPHA\voz*') -and
         $_.CommandLine -match '(speak|audio)\.py')
    )
} | ForEach-Object {
    Stop-Process -Id $_.ProcessId -Force
    $n = $n + 1
}
Write-Output "LIV_CERRADOS $n"
"""


ULTIMO = {"sale": "", "queja": ""}     # lo ultimo que contesto PowerShell, para las pruebas


def huerfanos(segundos: int = 25) -> int:
    """Cuantos motores viejos se han cerrado. Fuera de Windows, o si algo falla, cero."""
    if not pc.WINDOWS:
        return 0
    orden = base64.b64encode(BUSCA.encode("utf-16-le")).decode("ascii")
    try:
        hecho = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", orden],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=segundos,
            creationflags=pc.SIN_VENTANA)
    except (OSError, subprocess.TimeoutExpired) as exc:
        ULTIMO.update(sale="", queja=type(exc).__name__)
        return 0
    ULTIMO.update(sale=hecho.stdout.decode("ascii", "replace")[-600:],
                  queja=hecho.stderr.decode("ascii", "replace")[-600:])
    for linea in hecho.stdout.decode("ascii", "replace").splitlines():
        if linea.startswith("LIV_CERRADOS"):
            try:
                return int(linea.split()[1])
            except (IndexError, ValueError):
                return 0
    return 0


def grafica() -> dict | None:
    """La memoria de la tarjeta: {usada, total, libre} en MB. Sin tarjeta NVIDIA, None."""
    try:
        hecho = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, timeout=15, creationflags=pc.SIN_VENTANA)
        usada, total = (int(x) for x in hecho.stdout.decode("ascii", "replace").splitlines()[0].split(","))
    except (OSError, subprocess.TimeoutExpired, ValueError, IndexError):
        return None
    return {"usada": usada, "total": total, "libre": total - usada}
