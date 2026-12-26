"""Los paquetes de Python que LIV se trae: el de Claude, el lector de PDF y el cliente de los conectores.

Se instalan juntos y SIEMPRE en una carpeta nueva. Cuando esta entera y se ha comprobado que
carga, se marca, y a partir de ahi es la buena. La que esta en uso no se toca nunca: Windows no
deja borrar un archivo que un programa tiene cargado, y una instalacion encima se queda a medias
(ya ha pasado: medio `pydantic_core` borrado con LIV abierta, y ninguna conexion funcionaba).

    paquetes/py312      la carpeta de las versiones de antes; sirve mientras cargue
    paquetes/py312-1    la primera hecha asi, con su marca
    paquetes/py312-2    la siguiente, si hace falta otra
"""
from __future__ import annotations

import importlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import lugar
from .errores import Fallo

# Lo que se importa -> lo que se le pide a pip.
HACEN_FALTA = {"anthropic": "anthropic", "pypdf": "pypdf>=5,<8", "mcp": "mcp>=2,<3"}
MARCA = "liv-listo.json"
PLAZO = 900
PROBAR = 90                       # segundos: la primera carga, con un antivirus mirando, es lenta
ABANDONADA = 6 * 3600             # una carpeta sin marca mas vieja que esto es una instalacion a medias
_CERROJO = threading.RLock()

_PRUEBA = """import sys
if sys.argv[1]: sys.path.insert(0, sys.argv[1])
import json, importlib, importlib.metadata as m
for n in sys.argv[2].split(','): importlib.import_module({'mcp': 'mcp.client.stdio'}.get(n, n))
print(json.dumps({n: m.version(n) for n in sys.argv[2].split(',')}))"""


# ───── Donde estan ────────────────────────────────────────────────────────

def _numeradas() -> list[tuple[int, Path]]:
    """Las carpetas hechas asi, de la mas nueva a la mas vieja."""
    base, sale = lugar.PAQUETES, []
    try:
        for sitio in base.parent.glob(base.name + "-*"):
            numero = sitio.name[len(base.name) + 1:]
            if numero.isdigit() and sitio.is_dir():
                sale.append((int(numero), sitio))
    except OSError:
        pass
    return sorted(sale, reverse=True)


def _marcada(sitio: Path) -> bool:
    try:
        dato = json.loads((sitio / MARCA).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(dato, dict) and set(HACEN_FALTA) <= set(dato.get("paquetes") or {})


def carpeta() -> Path:
    """La carpeta buena: la ultima comprobada, o la de antes si no hay otra."""
    return next((sitio for _, sitio in _numeradas() if _marcada(sitio)), lugar.PAQUETES)


def al_camino() -> None:
    """Poner la carpeta buena a la vista de Python, la primera."""
    buena = carpeta()
    if buena.is_dir() and str(buena) not in sys.path:
        sys.path.insert(0, str(buena))
        importlib.invalidate_caches()


def hay(nombre: str) -> bool:
    """Si un paquete se puede cargar. Mira, no carga."""
    al_camino()
    try:
        return importlib.util.find_spec(nombre) is not None
    except (ImportError, ValueError):
        return False


# ───── Comprobar que cargan ───────────────────────────────────────────────

def _prueba(sitio: Path | None, cuales) -> dict | None:
    """Cargarlos de verdad en otro proceso: sus versiones, o None. Que la carpeta exista no quiere decir nada."""
    try:
        hecho = subprocess.run([sys.executable, "-E", "-s", "-B", "-c", _PRUEBA, str(sitio or ""), ",".join(cuales)],
                               capture_output=True, timeout=PROBAR, stdin=subprocess.DEVNULL,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return json.loads(hecho.stdout) if hecho.returncode == 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def _marca(sitio: Path, versiones: dict) -> None:
    (sitio / MARCA).write_text(json.dumps({"paquetes": versiones, "cuando": time.strftime("%Y-%m-%d %H:%M:%S")}),
                               encoding="utf-8")


def listos() -> bool:
    """Si estan todos y cargan. Lo ya marcado no se vuelve a probar: nadie lo ha tocado desde entonces."""
    buena = carpeta()
    if _marcada(buena):
        return True
    esta = buena if buena.is_dir() else None
    versiones = _prueba(esta, HACEN_FALTA)
    if versiones is None:
        return False
    if esta is not None:
        try:
            _marca(esta, versiones)
        except OSError:
            pass                                  # se probara otra vez la proxima: solo tarda mas
    return True


def abre_sin(nombre: str) -> bool:
    """Si al menos ese carga, aunque falten otros."""
    buena = carpeta()
    return _prueba(buena if buena.is_dir() else None, (nombre,)) is not None


# ───── Instalar ───────────────────────────────────────────────────────────

_PORQUES = (
    (r"getaddrinfo|Max retries|NewConnectionError|ConnectTimeout|ReadTimeout|Temporary failure|ProxyError|"
     r"CERTIFICATE_VERIFY|No matching distribution|from versions: none",
     "No he podido descargarlo: no hay internet, o un cortafuegos lo corta."),
    (r"No space left|Errno 28|WinError 112|Espacio en disco|not enough space", "No queda sitio en el disco."),
    (r"WinError (5|32)\b|Errno 13|PermissionError|Acceso denegado|Access is denied",
     "Windows no me ha dejado escribir los archivos. Suele ser el antivirus: cierra LIV y vuelve a abrirla."),
    (r"No module named pip", "A este Python le falta «pip»."),
)


def _porque(crudo: bytes) -> str:
    """El final de lo que ha dicho pip, en una frase para una persona. Lo demas queda en paquetes.txt."""
    texto = (crudo or b"").decode("utf-8", "replace")
    try:
        lugar.AGENTE.mkdir(parents=True, exist_ok=True)
        (lugar.AGENTE / "paquetes.txt").write_text(texto[-20_000:], encoding="utf-8")
    except OSError:
        pass
    for pista, dicho in _PORQUES:
        if re.search(pista, texto, re.I):
            return dicho
    lineas = [linea.strip() for linea in texto.splitlines() if linea.strip()]
    return "Ha fallado" + (": " + lineas[-1][:200] if lineas else " sin decir por qué") + "."


def en_carpeta(sitio: Path, pedidos) -> None:
    """pip, en una carpeta que nadie esta usando."""
    try:
        hecho = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--no-input",
                                "--disable-pip-version-check", "--target", str(sitio), *pedidos],
                               capture_output=True, timeout=PLAZO, stdin=subprocess.DEVNULL,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Fallo(f"No se ha podido lanzar la instalación ({type(exc).__name__}).", "INSTALA_FALLO", 500) from exc
    if hecho.returncode:
        raise Fallo(_porque(hecho.stderr), "INSTALA_FALLO", 502)


def _suelta(sitio: Path) -> bool:
    """Borrar una carpeta, solo si nadie la usa: primero lo que Windows no deja borrar si esta cargado."""
    try:
        for pieza in sitio.rglob("*.pyd"):
            os.remove(pieza)
    except OSError:
        return False
    shutil.rmtree(sitio, ignore_errors=True)
    return not sitio.exists()


def cambia(destino: Path, pedidos, mira: str) -> None:
    """Llenar la carpeta de un conector: aparte, y si sale bien, en el sitio de la que hubiera."""
    nueva = destino.with_name(destino.name + "-nueva")
    try:
        _suelta(nueva)
        nueva.mkdir(parents=True, exist_ok=True)
        en_carpeta(nueva, pedidos)
        if not (nueva / mira).exists():
            raise Fallo("Se ha instalado, pero no trae lo que esperaba.", "INSTALA_FALLO", 502)
        if destino.exists() and not _suelta(destino):
            raise Fallo("Windows tiene en uso el conector de antes. Cierra LIV, vuelve a abrirla y prueba otra vez.",
                        "INSTALA_EN_USO", 409)
        os.replace(nueva, destino)
    except OSError as exc:
        raise Fallo(f"No se ha podido guardar ({type(exc).__name__}).", "INSTALA_FALLO", 500) from exc
    finally:
        if nueva.exists():
            _suelta(nueva)


def instala() -> dict:
    """Todos, en una carpeta nueva. Se puede hacer con LIV abierta: no toca nada de lo que esta usando."""
    with _CERROJO:
        base, usadas = lugar.PAQUETES, _numeradas()
        nueva = base.with_name(f"{base.name}-{(usadas[0][0] if usadas else 0) + 1}")
        try:
            nueva.mkdir(parents=True)
        except OSError as exc:
            raise Fallo(f"No se puede crear la carpeta de LIV ({type(exc).__name__}).", "INSTALA_FALLO", 500) from exc
        try:
            en_carpeta(nueva, HACEN_FALTA.values())
            versiones = _prueba(nueva, HACEN_FALTA)
            if versiones is None:
                raise Fallo("Se ha instalado, pero no carga. Suele ser el antivirus: cierra LIV y vuelve a abrirla.",
                            "INSTALA_FALLO", 500)
            _marca(nueva, versiones)
        except OSError as exc:
            _suelta(nueva)
            raise Fallo(f"No se ha podido guardar ({type(exc).__name__}).", "INSTALA_FALLO", 500) from exc
        except Fallo:
            _suelta(nueva)
            raise
        al_camino()
        return versiones


def asegura(nombre: str) -> None:
    """Que un paquete se pueda usar ahora mismo, instalandolo si falta."""
    with _CERROJO:
        modulo = {"mcp": "mcp.client.stdio"}.get(nombre, nombre)
        for intento in (0, 1):
            if hay(nombre):
                try:
                    importlib.import_module(modulo)
                    return
                except Exception:                 # noqa: BLE001 - a medias, puede fallar de cualquier manera
                    pass
            if intento == 0 and not _marcada(carpeta()):
                instala()
                continue
            break
        # Instalado y probado aparte, pero este proceso ya tenia cargada una version que no casa.
        raise Fallo("Ya está instalado. Cierra LIV y vuelve a abrirla para que lo use.", "REABRE", 409)


def limpia() -> None:
    """Quitar las carpetas que ya no son la buena. Solo al abrir, antes de cargar nada; si otra LIV las usa, se quedan."""
    buena = carpeta()
    if not _marcada(buena):
        return
    for sitio in [lugar.PAQUETES] + [s for _, s in _numeradas()]:
        try:
            if sitio == buena or not sitio.is_dir():
                continue
            if sitio != lugar.PAQUETES and not _marcada(sitio) and time.time() - sitio.stat().st_mtime < ABANDONADA:
                continue                          # puede que otra LIV la este llenando ahora
            _suelta(sitio)
        except OSError:
            continue
