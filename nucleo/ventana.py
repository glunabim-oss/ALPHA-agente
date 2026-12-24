"""La ventana de ALPHA: el navegador del sistema en modo aplicacion, con su propio perfil."""
from __future__ import annotations

import ctypes
import os
import subprocess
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


def abre(enlace: str, perfil: Path, medida: str = "1180,860"):
    """Abrir ALPHA en su ventana. Devuelve el proceso, o None si no hay navegador."""
    programa = navegador()
    if programa is None:
        return None
    try:
        perfil.mkdir(parents=True, exist_ok=True)
        return subprocess.Popen(
            [str(programa), "--app=" + enlace, "--user-data-dir=" + str(perfil),
             "--window-size=" + medida, "--no-first-run", "--no-default-browser-check",
             "--disable-background-mode",
             # Con la ventana minimizada el navegador duerme los relojes de la
             # pagina: ALPHA dejaria de oir la tecla y de dar los avisos.
             "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
             "--disable-backgrounding-occluded-windows",
             # Que pueda sonar al llamarla con la tecla, sin haber hecho clic antes.
             "--autoplay-policy=no-user-gesture-required"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, ValueError):
        return None


def minimiza_consola() -> None:
    """Apartar la consola negra: se queda abierta por si hay que leer un error."""
    try:
        consola = ctypes.windll.kernel32.GetConsoleWindow()
        if consola:
            ctypes.windll.user32.ShowWindow(consola, 6)          # SW_MINIMIZE
    except (AttributeError, OSError):
        pass
