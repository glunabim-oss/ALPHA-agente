"""Las tareas: lo que la persona tiene pendiente de hacer.

No son citas (eso es la agenda, con su hora) ni avisos (eso salta a una hora): una tarea
es algo por hacer, con una fecha limite si la tiene y el proyecto al que pertenece si lo
dice. Se guardan en este PC, en un archivo suyo; a Claude van solo cuando LIV las mira.

La ventana las ensena en el panel de la agenda, y alli se marcan como hechas con un clic,
sin pasar por Claude.
"""
from __future__ import annotations

import datetime as dt
import threading
import time

from . import agenda, lugar
from .errores import Fallo

CERROJO = threading.Lock()
TOPE = 500                    # tareas pendientes como mucho
HECHAS = 80                   # las ultimas hechas se guardan, para verlas y poder deshacer
TEXTO = 200                   # letras de una tarea
PROYECTO = 60                 # letras del nombre de un proyecto
LISTA = 60                    # lineas que se le dan a Claude de una vez
A_LA_VISTA = 8                # pendientes que caben en la tarjeta de la ventana
RECIEN = 3                    # hechas hoy que la tarjeta sigue ensenando, tachadas
SIN_FECHA = ("", "sin fecha", "ninguna", "ninguno", "nunca", "quitar", "quitala", "sin plazo")


# ───── Guardar y leer ────────────────────────────────────────────────────
def _sana(t) -> dict | None:
    if not isinstance(t, dict):
        return None
    try:
        numero = int(t.get("id"))
    except (TypeError, ValueError):
        return None
    texto = agenda._texto(t.get("texto"), TEXTO)
    if numero < 1 or not texto:
        return None
    para = str(t.get("para") or "")
    try:
        para = dt.date.fromisoformat(para).isoformat() if para else ""
    except ValueError:
        para = ""
    numero_o = lambda v: float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    return {"id": numero, "texto": texto, "para": para, "proyecto": agenda._texto(t.get("proyecto"), PROYECTO),
            "hecha": bool(t.get("hecha")), "creada": numero_o(t.get("creada")) or 0.0,
            "acabada": numero_o(t.get("acabada")) if t.get("hecha") else None}


def _todo() -> dict:
    got = lugar.lee(lugar.TAREAS, {})
    got = got if isinstance(got, dict) else {}
    lista = [s for s in map(_sana, got.get("tareas") if isinstance(got.get("tareas"), list) else []) if s]
    try:
        siguiente = int(got.get("siguiente") or 1)
    except (TypeError, ValueError):
        siguiente = 1
    return {"siguiente": max([siguiente] + [t["id"] + 1 for t in lista]), "tareas": lista}


def _guarda(todo: dict) -> None:
    # De las hechas se guardan las ultimas: la lista no crece sin fin.
    hechas = sorted((t for t in todo["tareas"] if t["hecha"]), key=lambda t: t["acabada"] or 0)[-HECHAS:]
    todo["tareas"] = [t for t in todo["tareas"] if not t["hecha"] or t in hechas]
    try:
        lugar.guarda(lugar.TAREAS, todo)
    except OSError as exc:
        raise Fallo(f"No se han podido guardar las tareas ({type(exc).__name__}).", "TAREAS_DISCO", 500) from exc


# ───── Decirlas ──────────────────────────────────────────────────────────
def _para(dicho, hoy: dt.date) -> str:
    """La fecha limite: un dia como los de la agenda, o nada."""
    if agenda._plano(dicho) in SIN_FECHA:
        return ""
    return agenda._dia(dicho, hoy, "día de la tarea").isoformat()


def _plazo(para: str, hoy: dt.date) -> str:
    """«para hoy», «para mañana», «vencida ayer», «vencida hace 3 días», «para el viernes 2 de enero»."""
    if not para:
        return ""
    fecha = dt.date.fromisoformat(para)
    dias = (fecha - hoy).days
    if dias == 0:
        return "para hoy"
    if dias == 1:
        return "para mañana"
    if dias == -1:
        return "vencida ayer"
    if dias < 0:
        return f"vencida hace {-dias} días"
    corta = f"{agenda.DIAS[fecha.weekday()]} {fecha.day} de {agenda.MESES[fecha.month - 1]}"
    return f"para el {corta}" + (f" de {fecha.year}" if fecha.year != hoy.year else "")


def _corto(para: str, hoy: dt.date) -> str:
    """El plazo en dos palabras, para la ventana: «hoy», «mañana», «ayer», «hace 3 días», «mar 29», «6 ene 2027»."""
    if not para:
        return ""
    fecha = dt.date.fromisoformat(para)
    dias = (fecha - hoy).days
    if dias < -1:
        return f"hace {-dias} días"
    if -1 <= dias <= 1:
        return ("ayer", "hoy", "mañana")[dias + 1]
    if dias < 7:
        return f"{agenda.DIAS[fecha.weekday()][:3]} {fecha.day}"
    return f"{fecha.day} {agenda.MESES[fecha.month - 1][:3]}" + (f" {fecha.year}" if fecha.year != hoy.year else "")


def describe(t: dict, hoy: dt.date | None = None) -> str:
    hoy = hoy or dt.date.today()
    partes = [f"n.º {t['id']}: {t['texto']}"]
    if t["hecha"]:
        partes.append("hecha")
    elif t["para"]:
        partes.append(_plazo(t["para"], hoy))
    if t["proyecto"]:
        partes.append(f"proyecto «{t['proyecto']}»")
    return " · ".join(partes)


def _orden(t: dict):
    """Primero las que tienen fecha, de la mas antigua a la mas lejana; luego las demas, por orden de llegada."""
    return (0, t["para"], t["id"]) if t["para"] else (1, "", t["id"])


def _halla(todo: dict, numero=None, busca=None) -> dict:
    """Una tarea por su numero o, si no se sabe, por unas palabras de su texto (tiene que ser una sola)."""
    if numero not in (None, ""):
        try:
            n = int(str(numero).strip().lstrip("#"))
        except (TypeError, ValueError) as exc:
            raise Fallo("El número de la tarea no vale: sale al mirar las tareas.", "TAREA_NUMERO", 400) from exc
        for t in todo["tareas"]:
            if t["id"] == n:
                return t
        raise Fallo(f"No hay ninguna tarea con el número {n}. Mira las tareas para ver las que hay.", "TAREA_NADA", 404)
    palabras = agenda._plano(busca).split()
    if not palabras:
        raise Fallo("Hace falta el número de la tarea, o unas palabras de lo que dice.", "TAREA_NUMERO", 400)
    son = [t for t in todo["tareas"] if all(p in agenda._plano(t["texto"] + " " + t["proyecto"]) for p in palabras)]
    pendientes = [t for t in son if not t["hecha"]]
    son = pendientes or son                       # si hay una pendiente que encaja, es esa y no una ya hecha
    if len(son) == 1:
        return son[0]
    if not son:
        raise Fallo(f"Ninguna tarea dice «{str(busca).strip()[:40]}». Mira las tareas para ver las que hay.",
                    "TAREA_NADA", 404)
    raise Fallo("Hay varias tareas que encajan: " + "; ".join(describe(t) for t in sorted(son, key=_orden)[:6])
                + ". Di cuál por su número.", "TAREA_VARIAS", 409)


# ───── Lo que hace LIV ─────────────────────────────────────────────────
def pon(texto, para=None, proyecto=None, ahora: dt.datetime | None = None) -> str:
    """Apuntar una tarea."""
    ahora = ahora or dt.datetime.now()
    dicho = agenda._texto(texto, TEXTO)
    if not dicho:
        raise Fallo("La tarea no dice nada.", "TAREA_VACIA", 400)
    limite = _para(para, ahora.date()) if para not in (None, "") else ""
    with CERROJO:
        todo = _todo()
        if sum(1 for t in todo["tareas"] if not t["hecha"]) >= TOPE:
            raise Fallo(f"Hay {TOPE} tareas pendientes: antes de apuntar otra hay que acabar o borrar alguna.",
                        "TAREAS_LLENO", 409)
        igual = next((t for t in todo["tareas"] if not t["hecha"] and agenda._plano(t["texto"]) == agenda._plano(dicho)), None)
        if igual is not None:
            return "Esa tarea ya estaba apuntada: " + describe(igual, ahora.date()) + "."
        nueva = {"id": todo["siguiente"], "texto": dicho, "para": limite, "proyecto": agenda._texto(proyecto, PROYECTO),
                 "hecha": False, "creada": time.time(), "acabada": None}
        todo["tareas"].append(nueva)
        todo["siguiente"] += 1
        _guarda(todo)
    return "Tarea apuntada, " + describe(nueva, ahora.date()) + "."


def cambia(numero=None, busca=None, texto=None, para=None, proyecto=None, hecha=None,
           ahora: dt.datetime | None = None) -> str:
    """Cambiar una tarea: lo que no se dice (None) se queda como estaba. Con `hecha`, darla por hecha o no."""
    ahora = ahora or dt.datetime.now()
    with CERROJO:
        todo = _todo()
        t = _halla(todo, numero, busca)
        if texto is not None:
            dicho = agenda._texto(texto, TEXTO)
            if not dicho:
                raise Fallo("La tarea no puede quedarse sin texto.", "TAREA_VACIA", 400)
            t["texto"] = dicho
        if para is not None:
            t["para"] = _para(para, ahora.date())
        if proyecto is not None:
            t["proyecto"] = agenda._texto(proyecto, PROYECTO)
        if hecha is not None and bool(hecha) != t["hecha"]:
            t["hecha"] = bool(hecha)
            t["acabada"] = time.time() if t["hecha"] else None
        _guarda(todo)
        quedan = sum(1 for o in todo["tareas"] if not o["hecha"])
    if hecha is not None and bool(hecha):
        return f"Hecha, {describe(t, ahora.date())}. Quedan {quedan} pendientes." if quedan != 1 else \
            f"Hecha, {describe(t, ahora.date())}. Queda 1 pendiente."
    return "Cambiada, " + describe(t, ahora.date()) + "."


def quita(numero=None, busca=None) -> str:
    with CERROJO:
        todo = _todo()
        t = _halla(todo, numero, busca)
        todo["tareas"].remove(t)
        _guarda(todo)
    return f"Borrada la tarea n.º {t['id']}: {t['texto']}."


def renombra_proyecto(antes, despues) -> int:
    """Las tareas que decian un proyecto pasan a decir su nombre nuevo. Devuelve cuantas eran."""
    viejo, nuevo = agenda._plano(antes), agenda._texto(despues, PROYECTO)
    if not viejo or not nuevo:
        return 0
    with CERROJO:
        todo = _todo()
        suyas = [t for t in todo["tareas"] if agenda._plano(t["proyecto"]) == viejo]
        for t in suyas:
            t["proyecto"] = nuevo
        if suyas:
            _guarda(todo)
    return len(suyas)


def mira(proyecto=None, hechas=None, ahora: dt.datetime | None = None) -> str:
    """Las tareas pendientes, para decirlas: primero lo vencido y lo que tiene fecha. Con `hechas`,
    tambien las ultimas que se acabaron."""
    hoy = (ahora or dt.datetime.now()).date()
    filtro = agenda._plano(proyecto)
    todas = [t for t in _todo()["tareas"] if not filtro or filtro in agenda._plano(t["proyecto"])]
    pendientes = sorted((t for t in todas if not t["hecha"]), key=_orden)
    de = f" del proyecto «{str(proyecto).strip()[:PROYECTO]}»" if filtro else ""
    lineas = []
    if not pendientes:
        lineas.append(f"No hay tareas pendientes{de}.")
    else:
        vencidas = sum(1 for t in pendientes if t["para"] and t["para"] < hoy.isoformat())
        cabeza = f"{len(pendientes)} tarea{'s' if len(pendientes) != 1 else ''} pendiente{'s' if len(pendientes) != 1 else ''}{de}"
        lineas.append(cabeza + (f", {vencidas} vencida{'s' if vencidas != 1 else ''}" if vencidas else "")
                      + f" (hoy es {agenda.fecha_larga(hoy)}):")
        lineas += ["- " + describe(t, hoy) for t in pendientes[:LISTA]]
        if len(pendientes) > LISTA:
            lineas.append(f"… y {len(pendientes) - LISTA} más.")
    if hechas:
        ultimas = sorted((t for t in todas if t["hecha"]), key=lambda t: t["acabada"] or 0, reverse=True)[:10]
        lineas.append("Últimas hechas:" if ultimas else "No hay tareas hechas guardadas.")
        lineas += ["- " + describe(t, hoy) for t in ultimas]
    return "\n".join(lineas)


# ───── Lo que ensena la ventana ──────────────────────────────────────────
def _vista(t: dict, hoy: dt.date) -> dict:
    dias = (dt.date.fromisoformat(t["para"]) - hoy).days if t["para"] else None
    return {"n": t["id"], "texto": t["texto"], "para": t["para"], "dias": dias, "plazo": _corto(t["para"], hoy),
            "proyecto": t["proyecto"], "hecha": t["hecha"], "dicho": describe(t, hoy)}


def vistas(ahora: dt.datetime | None = None) -> dict:
    """Para la tarjeta de la ventana: las pendientes (lo mas urgente primero), las hechas hoy, y las cuentas."""
    ahora = ahora or dt.datetime.now()
    hoy = ahora.date()
    todas = _todo()["tareas"]
    pendientes = sorted((t for t in todas if not t["hecha"]), key=_orden)
    desde = dt.datetime.combine(hoy, dt.time()).timestamp()
    recien = sorted((t for t in todas if t["hecha"] and (t["acabada"] or 0) >= desde),
                    key=lambda t: t["acabada"] or 0, reverse=True)
    return {"pendientes": [_vista(t, hoy) for t in pendientes[:A_LA_VISTA]],
            "hechas": [_vista(t, hoy) for t in recien[:RECIEN]],
            "total": len(pendientes),
            "vencidas": sum(1 for t in pendientes if t["para"] and t["para"] < hoy.isoformat()),
            "hoy": sum(1 for t in pendientes if t["para"] == hoy.isoformat()),
            "hechas_hoy": len(recien)}


def del_mes(anio=None, mes=None, ahora: dt.datetime | None = None) -> dict:
    """Las tareas pendientes que vencen en un mes, por dia: lo que el calendario de la ventana ensena
    junto a las citas. Un mes que no vale es el de hoy, como en la agenda."""
    hoy = (ahora or dt.datetime.now()).date()
    try:
        primero = dt.date(int(anio), int(mes), 1)
    except (TypeError, ValueError):
        primero = hoy.replace(day=1)
    clave = primero.isoformat()[:7]
    dias: dict[str, list] = {}
    for t in sorted((t for t in _todo()["tareas"] if not t["hecha"] and t["para"][:7] == clave), key=_orden):
        dias.setdefault(t["para"], []).append(_vista(t, hoy))
    return dias


def desde_ventana(dato: dict) -> dict:
    """Lo que se hace con un clic en la tarjeta: anadir una, marcarla hecha (o deshacerlo) o borrarla.
    No pasa por Claude. Devuelve la tarjeta como queda."""
    if dato.get("pon") is not None:
        pon(dato.get("pon"), dato.get("para"))
    elif dato.get("quita"):
        quita(dato.get("n"))
    elif dato.get("hecha") is not None:
        cambia(dato.get("n"), hecha=bool(dato.get("hecha")))
    else:
        raise Fallo("No se entiende qué hacer con la tarea.", "TAREA_ORDEN", 400)
    return vistas()
