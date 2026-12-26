"""Lo que LIV guarda de cada conexion: si esta puesta, sus ajustes y sus llaves.

Va en `conexiones.json`, junto a la memoria. Las llaves (el token de Monday, el
permiso de Google) van cifradas por Windows, igual que la contrasena del correo.
Nunca se escriben en un registro, ni en un error, ni se le pasan a Claude.
"""
from __future__ import annotations

import threading

from . import cofre, lugar
from .errores import Fallo

_CERROJO = threading.RLock()


def _todo() -> dict:
    got = lugar.lee(lugar.CONEXIONES, {})
    return got if isinstance(got, dict) else {}


def lee(cual: str) -> dict:
    """Los ajustes guardados de una conexion. Las llaves van dentro, cifradas."""
    dato = _todo().get(cual)
    return dict(dato) if isinstance(dato, dict) else {}


def guarda(cual: str, **cambios) -> dict:
    with _CERROJO:
        todo = _todo()
        dato = todo.get(cual) if isinstance(todo.get(cual), dict) else {}
        todo[cual] = {**dato, **cambios}
        lugar.guarda(lugar.CONEXIONES, todo)
        return dict(todo[cual])


def olvida(cual: str) -> None:
    """Todo lo de esa conexion, fuera: tambien sus llaves."""
    with _CERROJO:
        todo = _todo()
        if todo.pop(cual, None) is not None:
            lugar.guarda(lugar.CONEXIONES, todo)


def pon(cual: str, campo: str, valor: str) -> None:
    llaves = dict(lee(cual).get("llaves") or {})
    llaves[campo] = cofre.cifra(valor)
    guarda(cual, llaves=llaves)


def hay(cual: str, campo: str) -> bool:
    llaves = lee(cual).get("llaves")
    return isinstance(llaves, dict) and bool(llaves.get(campo))


def saca(cual: str, campo: str) -> str:
    llaves = lee(cual).get("llaves")
    secreto = llaves.get(campo) if isinstance(llaves, dict) else None
    if not secreto:
        return ""
    try:
        return cofre.abre(secreto)
    except (OSError, ValueError) as exc:
        raise Fallo("No puedo abrir la llave guardada en este PC. Ponla otra vez en «Conexiones».",
                    "LLAVE_ROTA", 409) from exc


def quita(cual: str, campo: str) -> None:
    llaves = dict(lee(cual).get("llaves") or {})
    if llaves.pop(campo, None) is not None:
        guarda(cual, llaves=llaves)


class Fija:
    """Una llave que no caduca: la que la persona ha pegado en la ventana."""

    def __init__(self, cual: str, campo: str = "token"):
        self.cual, self.campo = cual, campo

    def __eq__(self, otra):
        return type(otra) is type(self) and (otra.cual, otra.campo) == (self.cual, self.campo)

    def __hash__(self):
        return hash((self.cual, self.campo))

    def da(self) -> str:
        llave = saca(self.cual, self.campo)
        if not llave:
            raise Fallo("Falta la llave de esa conexión. Ponla en «Conexiones».", "LLAVE_FALTA", 409)
        return llave

    def renueva(self) -> bool:
        return False
