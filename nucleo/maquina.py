"""Qué PC es este y qué le va bien.

ALPHA mira el procesador, la memoria y las tarjetas gráficas del PC donde se
abre, y de ahí saca un plan: con qué oído escuchar, si usar la gráfica y si
merece la pena la voz natural. Nadie tiene que saber qué tarjeta lleva.

Solo las NVIDIA aceleran el oído y la voz: es lo que admiten los motores que
usa (CTranslate2 y PyTorch con CUDA). Una AMD o una Intel se reconocen y se
dice claro que no se usan.
"""
import base64
import hashlib
import os
import platform
import re
import subprocess
import sys
from pathlib import Path

from . import pc

# Lo que pide cada cosa, en MB de memoria de la tarjeta. El oído mediano ocupa
# 1,5 GB y la voz natural 3,5; con Windows y un navegador delante, la voz
# natural junto al oído necesita una tarjeta de 8 GB.
VOZ_NATURAL = 7500
OIDO_MEDIANO = 3500

MIRA = r"""
$ErrorActionPreference = 'SilentlyContinue'
$c = Get-CimInstance Win32_Processor | Select-Object -First 1
Write-Output ('cpu=' + $c.Name)
Write-Output ('nucleos=' + $c.NumberOfCores)
Write-Output ('hilos=' + $c.NumberOfLogicalProcessors)
Write-Output ('ram=' + (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory)
Get-CimInstance Win32_VideoController | ForEach-Object { Write-Output ('grafica=' + $_.Name) }
"""
_VISTO: dict = {}


def _corre(orden: list[str], segundos: int = 20) -> str:
    try:
        hecho = subprocess.run(orden, stdin=subprocess.DEVNULL, capture_output=True, timeout=segundos,
                               creationflags=pc.SIN_VENTANA)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return hecho.stdout.decode("utf-8", "replace")


def limpia_nombre(nombre: str) -> str:
    """«12th Gen Intel(R) Core(TM) i5-12400F» → «Intel Core i5-12400F»."""
    nombre = re.sub(r"\((R|TM|tm|r|C)\)", "", nombre or "")
    nombre = re.sub(r"\b\d+(st|nd|rd|th) Gen\b|\bCPU\b|\bProcessor\b|@.*$|\b\d+-Core\b", "", nombre)
    return " ".join(nombre.split())


def de_windows(salida: str) -> dict:
    """Lo que contestó Windows, línea a línea. Lo que falte se queda vacío."""
    visto = {"cpu": "", "nucleos": 0, "hilos": 0, "ram_gb": 0.0, "nombres": []}
    for linea in salida.splitlines():
        clave, _, valor = linea.strip().partition("=")
        valor = valor.strip()
        if clave == "cpu":
            visto["cpu"] = limpia_nombre(valor)
        elif clave in ("nucleos", "hilos") and valor.isdigit():
            visto[clave] = int(valor)
        elif clave == "ram" and valor.isdigit():
            visto["ram_gb"] = round(int(valor) / 2 ** 30, 1)
        elif clave == "grafica" and valor:
            visto["nombres"].append(" ".join(valor.split()))
    return visto


def de_nvidia(salida: str) -> list[dict]:
    """Las tarjetas NVIDIA con su memoria, según nvidia-smi."""
    tarjetas = []
    for linea in salida.splitlines():
        nombre, _, memoria = linea.rpartition(",")
        memoria = memoria.strip()
        if nombre.strip() and memoria.isdigit():
            tarjetas.append({"nombre": " ".join(nombre.split()), "nvidia": True, "vram_mb": int(memoria)})
    return tarjetas


def _sin_windows() -> dict:
    visto = {"cpu": limpia_nombre(platform.processor()), "nucleos": os.cpu_count() or 0,
             "hilos": os.cpu_count() or 0, "ram_gb": 0.0, "nombres": []}
    try:
        for linea in Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace").splitlines():
            if linea.startswith("model name"):
                visto["cpu"] = limpia_nombre(linea.partition(":")[2])
                break
        for linea in Path("/proc/meminfo").read_text(encoding="utf-8", errors="replace").splitlines():
            if linea.startswith("MemTotal"):
                visto["ram_gb"] = round(int(linea.split()[1]) / 2 ** 20, 1)
                break
    except (OSError, ValueError, IndexError):
        pass
    return visto


def mira(de_nuevo: bool = False) -> dict:
    """El equipo: procesador, memoria y tarjetas gráficas. Se mira una vez por arranque."""
    if _VISTO and not de_nuevo:
        return _VISTO
    if pc.WINDOWS:
        orden = base64.b64encode(MIRA.encode("utf-16-le")).decode("ascii")
        visto = de_windows(_corre(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", orden]))
        if not visto["cpu"]:
            visto.update(cpu=limpia_nombre(platform.processor()))
        if not visto["nucleos"]:
            visto.update(nucleos=os.cpu_count() or 0, hilos=os.cpu_count() or 0)
    else:
        visto = _sin_windows()
    nvidia = de_nvidia(_corre(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], 15))
    tarjetas = list(nvidia)
    for nombre in visto.pop("nombres"):
        es_nvidia = "nvidia" in nombre.lower()
        if es_nvidia and nvidia:
            continue                               # ya está, con su memoria
        # Una NVIDIA sin nvidia-smi: está, pero no se sabe cuánta memoria tiene.
        tarjetas.append({"nombre": nombre, "nvidia": es_nvidia, "vram_mb": None})
    visto["graficas"] = tarjetas
    _VISTO.clear()
    _VISTO.update(visto)
    return _VISTO


def la_nvidia(equipo: dict) -> dict | None:
    """La mejor NVIDIA del equipo, si hay alguna."""
    las = [g for g in equipo.get("graficas", []) if g.get("nvidia")]
    return max(las, key=lambda g: g.get("vram_mb") or 0) if las else None


def plan(equipo: dict) -> dict:
    """Qué le va bien a este PC: oído, dónde corre y si puede con la voz natural."""
    tarjeta = la_nvidia(equipo)
    if tarjeta is None:
        otras = [g["nombre"] for g in equipo.get("graficas", [])]
        porque = "no tiene tarjeta NVIDIA" + (f" (la {otras[0]} no sirve para esto)" if otras else "")
        return {"oido": "small", "donde": "cpu", "voz_natural": False,
                "frase": "oído pequeño con el procesador y la voz de Windows", "porque": porque}
    memoria = tarjeta.get("vram_mb") or 0
    if memoria >= VOZ_NATURAL:
        return {"oido": "medium", "donde": "cuda", "voz_natural": True,
                "frase": "oído mediano y voz natural, los dos en la gráfica",
                "porque": f"la {tarjeta['nombre']} tiene {memoria / 1024:.0f} GB"}
    if memoria >= OIDO_MEDIANO:
        return {"oido": "medium", "donde": "cuda", "voz_natural": False,
                "frase": "oído mediano en la gráfica y la voz de Windows",
                "porque": f"la {tarjeta['nombre']} tiene {memoria / 1024:.0f} GB y la voz natural pide 8"}
    cuanta = f"tiene {memoria / 1024:.0f} GB" if memoria else "no dice cuánta memoria tiene"
    return {"oido": "small", "donde": "cuda", "voz_natural": False,
            "frase": "oído pequeño en la gráfica y la voz de Windows",
            "porque": f"la {tarjeta['nombre']} {cuanta}"}


def texto(equipo: dict) -> str:
    """«Intel Core i5-12400F · 6 núcleos · 24 GB · NVIDIA GeForce RTX 3060 (12 GB)»."""
    partes = [equipo.get("cpu") or "procesador sin identificar"]
    if equipo.get("nucleos"):
        partes.append(f"{equipo['nucleos']} núcleos")
    if equipo.get("ram_gb"):
        partes.append(f"{equipo['ram_gb']:.0f} GB")
    for g in equipo.get("graficas", []):
        partes.append(g["nombre"] + (f" ({g['vram_mb'] / 1024:.0f} GB)" if g.get("vram_mb") else ""))
    if not equipo.get("graficas"):
        partes.append("sin tarjeta gráfica reconocida")
    return " · ".join(partes)


def huella(equipo: dict) -> str:
    """Cambia si cambia el procesador o las tarjetas: sirve para volver a probar la gráfica."""
    dato = equipo.get("cpu", "") + "|" + "|".join(
        f"{g['nombre']}:{g.get('vram_mb')}" for g in equipo.get("graficas", []))
    return hashlib.sha256(dato.encode("utf-8")).hexdigest()[:16]


def instalado() -> dict:
    """Lo que ya hay puesto en este PC."""
    from sentidos import voice
    cuda = voice.PYVOICE.parent.parent / "Lib" / "site-packages" / "nvidia" / "cudnn"
    return {"oido": voice.audio_ready(), "oidos": voice.ears_here() if voice.audio_ready() else [],
            "cuda": cuda.is_dir(), "voz_natural": voice.speak_ready()}


def falta(quiere: dict, hay: dict) -> list[str]:
    """Lo que el plan recomienda y todavía no está: «oido», «mediano», «cuda», «voz»."""
    pendiente = []
    if not hay["oido"]:
        pendiente.append("oido")
    elif quiere["oido"] == "medium" and not {"medium", "large-v3"} & set(hay["oidos"]):
        pendiente.append("mediano")
    if quiere["donde"] == "cuda" and not hay["cuda"]:
        pendiente.append("cuda")
    if quiere["voz_natural"] and not hay["voz_natural"]:
        pendiente.append("voz")
    return pendiente


NOMBRES = {"oido": "el oído", "mediano": "el oído mediano", "cuda": "las bibliotecas de la gráfica",
           "voz": "la voz natural"}


def estado() -> dict:
    """Lo que ve la ventana: qué PC es, qué le va bien y qué falta por instalar."""
    equipo = mira()
    quiere = plan(equipo)
    pendiente = falta(quiere, instalado())
    return {"texto": texto(equipo), "plan": quiere, "falta": [NOMBRES[f] for f in pendiente]}


def cambio() -> bool:
    """¿Es otro equipo que la última vez (otra tarjeta, otro procesador)? Lo apunta."""
    from . import lugar
    ahora = huella(mira())
    antes = lugar.ajustes().get("equipo")
    if antes == ahora:
        return False
    lugar.ajusta(equipo=ahora)
    return antes is not None


def main() -> int:
    for salida in (sys.stdout, sys.stderr):
        try:
            salida.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    equipo = mira()
    quiere = plan(equipo)
    pendiente = falta(quiere, instalado())
    if "--cmd" in sys.argv:
        # Para los .cmd: solo letras ASCII y sin nombres de nada, que ahí rompen.
        print(f'set "ALPHA_PLAN_OIDO={quiere["oido"]}"')
        print(f'set "ALPHA_PLAN_DONDE={quiere["donde"]}"')
        for clave in ("oido", "mediano", "cuda", "voz"):
            print(f'set "ALPHA_FALTA_{clave.upper()}={1 if clave in pendiente else 0}"')
        print(f'set "ALPHA_FALTA_ALGO={1 if pendiente else 0}"')
        return 0
    print()
    print("  Este PC:   " + texto(equipo))
    print("  Le va:     " + quiere["frase"] + " (" + quiere["porque"] + ")")
    print("  Falta:     " + (", ".join(NOMBRES[f] for f in pendiente) if pendiente else "nada, esta todo instalado"))
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
