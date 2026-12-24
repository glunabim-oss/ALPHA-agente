"""Llamar a ALPHA desde cualquier programa, con una combinacion de teclas.

La combinacion sale de una tabla cerrada. Si la preferida la tiene otro
programa, ALPHA coge la siguiente libre y dice cual: que este cogida no es una
noticia, es una condicion con una respuesta obvia.
"""
from __future__ import annotations

import ctypes
import threading

try:
    import ctypes.wintypes
except (ImportError, ValueError):                 # fuera de Windows no existe
    pass

ALT, CONTROL, MAYUS, SIN_REPETIR = 0x0001, 0x0002, 0x0004, 0x4000
WM_HOTKEY, WM_QUIT, IDENT = 0x0312, 0x0012, 0xA1FB

COMBINACIONES = (
    (CONTROL | ALT, 0x20, "Ctrl + Alt + Espacio"),
    (CONTROL | ALT, 0x41, "Ctrl + Alt + A"),
    (CONTROL | MAYUS, 0x20, "Ctrl + Mayús + Espacio"),
    (ALT, 0x20, "Alt + Espacio"),
)
ESTADO = {"hilo": None, "id": 0, "dicha": "", "porque": ""}


def estado() -> dict:
    hilo = ESTADO["hilo"]
    return {"puesta": bool(hilo and hilo.is_alive()), "dicha": ESTADO["dicha"],
            "porque": ESTADO["porque"]}


def _espera(mods, tecla, al_pulsar, lista, puesta):
    # Windows manda el aviso a la cola del hilo que registro la tecla: registrar
    # y esperar tienen que pasar en el mismo hilo.
    try:
        user32 = ctypes.windll.user32
        hecho = user32.RegisterHotKey(None, IDENT, mods | SIN_REPETIR, tecla)
    except (AttributeError, OSError):
        ESTADO["porque"] = "La tecla de llamada solo funciona en Windows."
        lista.set()
        return
    if not hecho:
        lista.set()
        return
    ESTADO["id"] = threading.get_ident()
    puesta.set()
    lista.set()
    try:
        mensaje = ctypes.wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(mensaje), None, 0, 0) > 0:
            if mensaje.message == WM_HOTKEY:
                try:
                    al_pulsar()
                except Exception:                 # noqa: BLE001
                    pass
    finally:
        try:
            user32.UnregisterHotKey(None, IDENT)
        except OSError:
            pass


def pon(al_pulsar) -> bool:
    """Registrar la primera combinacion libre. Devuelve si quedo alguna puesta."""
    quita()
    ESTADO.update(dicha="", porque="")
    for mods, tecla, dicha in COMBINACIONES:
        lista, puesta = threading.Event(), threading.Event()
        hilo = threading.Thread(target=_espera, args=(mods, tecla, al_pulsar, lista, puesta),
                                daemon=True, name="alpha-tecla")
        hilo.start()
        lista.wait(timeout=5)
        if puesta.is_set():
            ESTADO.update(hilo=hilo, dicha=dicha, porque="")
            return True
        if ESTADO["porque"]:
            return False                          # no es Windows: no hay mas que probar
    ESTADO["porque"] = "Las cuatro combinaciones las usan otros programas."
    return False


def quita() -> bool:
    hilo, ident = ESTADO["hilo"], ESTADO["id"]
    ESTADO.update(hilo=None, id=0)
    if hilo is None or not hilo.is_alive():
        return False
    try:
        ctypes.windll.user32.PostThreadMessageW(ident, WM_QUIT, 0, 0)
    except (AttributeError, OSError):
        return False
    hilo.join(timeout=3)
    return True
