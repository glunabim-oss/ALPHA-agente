"""Avisos y temporizadores: lo que ALPHA te dice sin que le preguntes.

Guardados en disco, para que un aviso sobreviva a cerrar ALPHA. Si ALPHA estaba
cerrada a la hora, salta al abrirla, diciendo de cuando era.
"""
from __future__ import annotations

import datetime as dt
import threading
import time

from . import lugar
from .errores import Fallo

CERROJO = threading.Lock()


def _todos() -> list[dict]:
    got = lugar.lee(lugar.AVISOS, [])
    return [a for a in got if isinstance(a, dict) and "cuando" in a] if isinstance(got, list) else []


def _hora(cuando: float) -> str:
    momento = dt.datetime.fromtimestamp(cuando)
    hoy = dt.date.today()
    dia = ("hoy" if momento.date() == hoy else
           "mañana" if momento.date() == hoy + dt.timedelta(days=1) else
           momento.strftime("el %d/%m/%Y"))
    return f"{dia} a las {momento.strftime('%H:%M')}"


def pon(texto: str, en_minutos=None, a_las: str = "", dia: str = "", ahora=None) -> str:
    """Un aviso. O dentro de N minutos, o a una hora (de hoy, o del dia dicho)."""
    texto = " ".join(str(texto or "").split())[:300]
    if not texto:
        raise Fallo("El aviso no dice nada.", "AVISO_VACIO", 400)
    ahora = ahora or dt.datetime.now()
    if en_minutos not in (None, ""):
        try:
            minutos = float(en_minutos)
        except (TypeError, ValueError) as exc:
            raise Fallo("Los minutos no son un numero.", "AVISO_CUANDO", 400) from exc
        if not 0 < minutos <= 60 * 24 * 366:
            raise Fallo("Ese plazo no vale.", "AVISO_CUANDO", 400)
        momento = ahora + dt.timedelta(minutes=minutos)
    elif a_las:
        try:
            hora = dt.datetime.strptime(a_las.strip(), "%H:%M").time()
            fecha = dt.date.fromisoformat(dia.strip()) if dia else ahora.date()
        except ValueError as exc:
            raise Fallo("La hora va como 17:30 y el dia como 2026-12-31.",
                        "AVISO_CUANDO", 400) from exc
        momento = dt.datetime.combine(fecha, hora)
        if not dia and momento <= ahora:
            momento += dt.timedelta(days=1)           # esa hora de hoy ya paso
        if momento <= ahora:
            raise Fallo("Ese momento ya ha pasado.", "AVISO_CUANDO", 400)
    else:
        raise Fallo("Falta cuando: en cuantos minutos, o a que hora.", "AVISO_CUANDO", 400)
    with CERROJO:
        avisos = _todos()
        numero = max([int(a.get("id", 0)) for a in avisos] + [0]) + 1
        avisos.append({"id": numero, "texto": texto, "cuando": momento.timestamp()})
        lugar.guarda(lugar.AVISOS, avisos)
    return f"Aviso {numero} puesto para {_hora(momento.timestamp())}."


def lista() -> str:
    avisos = sorted(_todos(), key=lambda a: a["cuando"])
    if not avisos:
        return "No hay avisos puestos."
    return "\n".join(f"{a['id']}. {a['texto']} — {_hora(a['cuando'])}" for a in avisos)


def proximos(tope: int = 6) -> list[dict]:
    """Los avisos puestos, del mas cercano al mas lejano: lo que ensena el panel de pendientes."""
    return [{"texto": str(a.get("texto") or ""), "cuando": float(a["cuando"]), "dicho": _hora(a["cuando"])}
            for a in sorted(_todos(), key=lambda a: a["cuando"])[:tope]]


def quita(numero) -> str:
    with CERROJO:
        avisos = _todos()
        queda = [a for a in avisos if str(a.get("id")) != str(numero).strip()]
        if len(queda) == len(avisos):
            raise Fallo("No hay ningun aviso con ese numero.", "AVISO_NADA", 404)
        lugar.guarda(lugar.AVISOS, queda)
    return "Aviso quitado."


def vencidos(ahora: float | None = None) -> list[dict]:
    """Los que ya tocan. Se devuelven UNA vez: al darlos, se quitan."""
    ahora = time.time() if ahora is None else ahora
    with CERROJO:
        avisos = _todos()
        tocan = [a for a in avisos if a["cuando"] <= ahora]
        if tocan:
            lugar.guarda(lugar.AVISOS, [a for a in avisos if a["cuando"] > ahora])
    out = []
    for a in sorted(tocan, key=lambda a: a["cuando"]):
        tarde = ahora - a["cuando"] > 120
        out.append({"texto": a["texto"], "tarde": _hora(a["cuando"]) if tarde else ""})
    return out
