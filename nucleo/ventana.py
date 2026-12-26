"""La ventana de LIV: el navegador del sistema en modo aplicacion, con su propio perfil."""
from __future__ import annotations

import ctypes
import json
import os
import re
import subprocess
import time
import urllib.parse
from pathlib import Path

NAVEGADORES = (
    ("ProgramFiles(x86)", "Microsoft/Edge/Application/msedge.exe"),
    ("ProgramFiles", "Microsoft/Edge/Application/msedge.exe"),
    ("LOCALAPPDATA", "Microsoft/Edge/Application/msedge.exe"),
    ("ProgramFiles", "Google/Chrome/Application/chrome.exe"),
    ("ProgramFiles(x86)", "Google/Chrome/Application/chrome.exe"),
    ("LOCALAPPDATA", "Google/Chrome/Application/chrome.exe"),
)


def navegador() -> Path | None:
    """El primer navegador conocido que exista. Edge viene con Windows 11."""
    for clave, nombre in NAVEGADORES:
        base = os.environ.get(clave)
        if not base:
            continue
        programa = Path(base) / nombre
        try:
            if programa.is_file():
                return programa
        except OSError:
            continue
    return None


# Donde guarda el navegador, en el archivo de ajustes de un perfil, a que direcciones ha
# dejado usar el microfono. La clave de cada una es «direccion,*»; 1 es permitido y 2 bloqueado.
MICROFONO = ("profile", "content_settings", "exceptions", "media_stream_mic")
PERMITIDO, BLOQUEADO = 1, 2
_LOCAL = re.compile(r"^http://127\.0\.0\.1:\d+,\*$")


def origen(enlace: str) -> str:
    """La direccion de LIV sin la clave: «http://127.0.0.1:puerto». Vacia si no es la de LIV."""
    try:
        sitio = urllib.parse.urlsplit(str(enlace))
        puerto = sitio.port
    except ValueError:
        return ""
    if sitio.scheme != "http" or sitio.hostname != "127.0.0.1" or not puerto:
        return ""
    return f"http://127.0.0.1:{puerto}"


def concede_microfono(perfil: Path, direccion: str) -> str:
    """Deja el microfono permitido a la direccion de LIV en el perfil de su ventana.

    Sin esto el navegador lo pregunta, y con un puerto distinto en cada arranque lo
    preguntaba todas las veces. El perfil es solo de esta ventana: no es el navegador de la
    persona. Se permite a esa direccion exacta y a ninguna otra, y se retiran las de otros
    arranques. Si la persona lo bloqueo a mano en la ventana, se respeta.

    Devuelve «puesto», «estaba», «bloqueado» o «» si no se pudo: entonces el navegador
    pregunta, como siempre.
    """
    direccion = origen(direccion)
    if not direccion:
        return ""
    archivo = Path(perfil) / "Default" / "Preferences"
    try:
        dato = json.loads(archivo.read_text(encoding="utf-8")) if archivo.is_file() else {}
    except (OSError, ValueError):
        return ""                                  # ilegible: lo arregla el navegador, no LIV
    if not isinstance(dato, dict):
        return ""
    permisos = dato
    for parte in MICROFONO:
        if parte not in permisos:
            permisos[parte] = {}
        permisos = permisos[parte]
        if not isinstance(permisos, dict):
            return ""
    mia = direccion + ",*"
    antes = permisos.get(mia)
    if isinstance(antes, dict) and antes.get("setting") == BLOQUEADO:
        return "bloqueado"
    viejas = [clave for clave in permisos if clave != mia and _LOCAL.match(str(clave))]
    if isinstance(antes, dict) and antes.get("setting") == PERMITIDO and not viejas:
        return "estaba"
    for clave in viejas:
        del permisos[clave]
    permisos[mia] = {**(antes if isinstance(antes, dict) else {}), "setting": PERMITIDO}
    nuevo = archivo.with_name("Preferences.liv")
    try:
        archivo.parent.mkdir(parents=True, exist_ok=True)
        nuevo.write_text(json.dumps(dato, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        os.replace(nuevo, archivo)                 # entero o nada: nunca medio archivo
    except OSError:
        try:
            nuevo.unlink()
        except OSError:
            pass
        return ""
    return "puesto"


def abre(enlace: str, perfil: Path, medida: str = "1180,860"):
    """Abrir LIV en su ventana, con el microfono ya permitido. Devuelve el proceso, o None
    si no hay navegador."""
    programa = navegador()
    if programa is None:
        return None
    try:
        perfil.mkdir(parents=True, exist_ok=True)
        concede_microfono(perfil, enlace)         # antes de abrir: el navegador lo lee al arrancar
        return subprocess.Popen(
            [str(programa), "--app=" + enlace, "--user-data-dir=" + str(perfil),
             "--window-size=" + medida, "--no-first-run", "--no-default-browser-check",
             "--disable-background-mode",
             # Con la ventana minimizada el navegador duerme los relojes de la
             # pagina: LIV dejaria de oir la tecla y de dar los avisos.
             "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
             "--disable-backgrounding-occluded-windows",
             # Que pueda sonar al llamarla con la tecla, sin haber hecho clic antes.
             "--autoplay-policy=no-user-gesture-required"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, ValueError):
        return None


class Vigia:
    """La ventana que se abre y no llega a cargar: el navegador se estaba poniendo al dia, o se ha quedado
    a medias. Se cierra y se abre otra vez, una sola; si tampoco, se dice como abrirla a mano."""

    PLAZO = 75.0                                  # un PC lento, la primera vez, puede tardar medio minuto

    def __init__(self, proceso, enlace: str, perfil: Path):
        self.proceso, self.enlace, self.perfil = proceso, enlace, perfil
        self.desde, self.veces = time.monotonic(), 1

    def mira(self) -> str:
        """Lo que hay que decir, o nada. Se llama mientras la ventana no haya respondido."""
        if self.proceso is None or time.monotonic() - self.desde < self.PLAZO:
            return ""
        if self.veces > 1:
            self.proceso = None
            return "La ventana sigue sin responder. Abre esta direccion en tu navegador:\n" + self.enlace
        try:                                      # la de antes, fuera: dos ventanas hablarian a la vez
            self.proceso.kill()
            self.proceso.wait(timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            pass
        self.veces, self.desde = 2, time.monotonic()
        self.proceso = abre(self.enlace, self.perfil)
        return "La ventana no ha respondido. La abro otra vez."


def minimiza_consola() -> None:
    """Apartar la consola negra: se queda abierta por si hay que leer un error."""
    try:
        consola = ctypes.windll.kernel32.GetConsoleWindow()
        if consola:
            ctypes.windll.user32.ShowWindow(consola, 6)          # SW_MINIMIZE
    except (AttributeError, OSError):
        pass
