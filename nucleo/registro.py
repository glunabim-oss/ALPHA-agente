"""La caja negra: que paso en cada turno y cuanto tardo cada parte.

Existe porque «va lento y no entiende» no se arregla adivinando. Cada turno
deja una linea con lo que se oyo, lo que se contesto y los segundos del oido,
de Claude y de la voz. Vive en tu PC, junto a la memoria; no se manda a nadie
salvo que tu lo copies. COMPROBAR.cmd ensena las ultimas.
"""
from __future__ import annotations

import json
import time

from . import lugar

GUARDA = 300          # turnos que se conservan


def apunta(dato: dict) -> None:
    """Una linea por turno. Si no se puede escribir, ALPHA sigue: es un registro, no un requisito."""
    linea = json.dumps({"cuando": time.strftime("%Y-%m-%d %H:%M:%S"), **dato}, ensure_ascii=False)
    try:
        lugar.TURNOS.parent.mkdir(parents=True, exist_ok=True)
        previas = []
        if lugar.TURNOS.is_file():
            previas = lugar.TURNOS.read_text(encoding="utf-8").splitlines()
        lugar.TURNOS.write_text("\n".join(previas[-(GUARDA - 1):] + [linea]) + "\n", encoding="utf-8")
    except OSError:
        pass


def ultimos(cuantos: int = 10) -> list[dict]:
    try:
        lineas = lugar.TURNOS.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for linea in lineas[-cuantos:]:
        try:
            out.append(json.loads(linea))
        except ValueError:
            continue
    return out
