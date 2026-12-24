"""Lo que ALPHA sabe de ti entre un dia y otro. Un archivo tuyo, en tu PC.

Solo guarda lo que tu le pides recordar o lo que le dices de ti. Se le ensena
al modelo al EMPEZAR cada conversacion: a mitad no se puede cambiar lo que ya
leyo, asi que un dato nuevo vale desde la conversacion siguiente (en la actual
ya lo sabe, porque lo acaba de apuntar).
"""
from __future__ import annotations

import time

from . import lugar, pc
from .errores import Fallo

MAS = 200                  # datos como mucho
LARGO = 300                # letras por dato


def todo() -> list[dict]:
    got = lugar.lee(lugar.MEMORIA, [])
    return [d for d in got if isinstance(d, dict) and d.get("texto")] if isinstance(got, list) else []


def recuerda(dato: str) -> str:
    dato = " ".join(str(dato or "").split())[:LARGO]
    if not dato:
        raise Fallo("No hay nada que recordar.", "MEMORIA_VACIA", 400)
    datos = todo()
    if any(pc.plano(d["texto"]) == pc.plano(dato) for d in datos):
        return "Eso ya lo tenia apuntado."
    datos.append({"texto": dato, "cuando": time.strftime("%Y-%m-%d")})
    lugar.guarda(lugar.MEMORIA, datos[-MAS:])
    return "Apuntado."


def olvida(parte: str) -> str:
    """Quitar lo que contenga esas palabras. Dice cuanto quito, y que."""
    palabras = pc.plano(parte).split()
    if not palabras:
        raise Fallo("Dime que olvidar.", "MEMORIA_VACIA", 400)
    datos = todo()
    fuera = [d for d in datos if all(p in pc.plano(d["texto"]) for p in palabras)]
    if not fuera:
        return "No tenia nada apuntado sobre eso."
    lugar.guarda(lugar.MEMORIA, [d for d in datos if d not in fuera])
    return "Olvidado: " + "; ".join(d["texto"] for d in fuera)


def para_el_modelo() -> str:
    datos = todo()
    if not datos:
        return "Todavia no sabes nada de esta persona. Si te dice su nombre o algo de si, apuntalo."
    return "\n".join(f"- {d['texto']}" for d in datos)
