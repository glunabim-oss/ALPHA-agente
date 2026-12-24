"""Iniciativa propia: lo que ALPHA hace o dice sin que se lo pidan en el momento.

Dos cosas:
- una RUTINA: a una hora, los dias que toque, hace un encargo aparte y cuenta el
  resultado en voz alta. Gasta creditos cada vez que salta; hay un tope por dia.
- una VIGILANCIA: mira una carpeta y avisa cuando llega un archivo nuevo. No
  gasta: no llama al modelo.

Solo funcionan con ALPHA abierta: quien las mueve es el pulso de la ventana.
"""
from __future__ import annotations

import fnmatch
import threading
import time
from datetime import datetime
from pathlib import Path

from . import archivos, diario, encargos, lugar
from .errores import Fallo

RUTINAS_MAS, VIGILA_MAS = 10, 5
TARDE = 4 * 3600             # una rutina que no pudo saltar a su hora aun salta si no ha pasado mas que esto
TOPE_DIA = 2.00              # dolares que pueden gastar las rutinas en un dia (ajuste «tope_rutinas»)
CADA = 20.0                  # segundos entre dos miradas a las carpetas
MUCHOS = 4000                # con mas archivos que estos, una carpeta no se vigila
BASURA = (".crdownload", ".part", ".partial", ".tmp", ".download", ".opdownload")
NOMBRES_DIAS = {"lunes": 0, "martes": 1, "miercoles": 2, "jueves": 3, "viernes": 4, "sabado": 5, "domingo": 6}
ANTES = ("[RUTINA. La persona pidió que esto se haga solo a esta hora. Lo que contestes se le dirá en voz "
         "alta tal cual: contesta directamente con el resultado, sin decir que has terminado.]\n")

CERROJO = threading.RLock()
_CACHE: list = [None, None]              # de que archivo es lo cargado, y lo cargado
_ESPERA: dict[int, dict[str, int]] = {}  # archivos recien vistos, hasta que dejan de crecer
_MIRADA = [0.0]


# ───── Guardar ────────────────────────────────────────────────────────────

def _todo() -> dict:
    if _CACHE[0] != str(lugar.RUTINAS):
        got = lugar.lee(lugar.RUTINAS, {})
        got = got if isinstance(got, dict) else {}
        puestas = [r for r in got.get("rutinas", []) if isinstance(r, dict) and r.get("tipo") in ("hora", "carpeta")
                   and isinstance(r.get("n"), int)]
        gasto = got.get("gasto") if isinstance(got.get("gasto"), dict) else {}
        _CACHE[0], _CACHE[1] = str(lugar.RUTINAS), {"numero": int(got.get("numero") or 0), "rutinas": puestas, "gasto": gasto}
    return _CACHE[1]


def _guarda() -> None:
    lugar.guarda(lugar.RUTINAS, _CACHE[1])


def tope_dia() -> float:
    try:
        dicho = float(lugar.ajustes().get("tope_rutinas"))
    except (TypeError, ValueError):
        return TOPE_DIA
    return min(50.0, max(0.10, dicho)) if dicho == dicho else TOPE_DIA


# ───── Poner y quitar ─────────────────────────────────────────────────────

def _hora(dicha) -> str:
    partes = str(dicha or "").strip().lower().replace("h", ":").replace(".", ":").split(":")
    try:
        hora, minuto = int(partes[0]), int(partes[1]) if len(partes) > 1 and partes[1] else 0
    except ValueError:
        hora = minuto = -1
    if not (0 <= hora <= 23 and 0 <= minuto <= 59) or len(partes) > 2:
        raise Fallo("No entiendo esa hora. Dímela de 0 a 23 y con minutos: 9:00, 17:30.", "RUTINA_HORA", 400)
    return f"{hora:02d}:{minuto:02d}"


def _dias(dichos) -> list[int]:
    texto = diario._llano(str(dichos or "")).strip()
    if not texto or texto in ("todos", "todos los dias", "cada dia", "diario", "a diario", "siempre"):
        return list(range(7))
    if "laborable" in texto or "entre semana" in texto or "lunes a viernes" in texto:
        return [0, 1, 2, 3, 4]
    if "fin de semana" in texto or "fines de semana" in texto:
        return [5, 6]
    dias = sorted({n for nombre, n in NOMBRES_DIAS.items() if nombre in texto})
    if not dias:
        raise Fallo("No entiendo esos días. Di «todos», «laborables», «fin de semana» o días sueltos: «lunes, jueves».",
                    "RUTINA_DIAS", 400)
    return dias


def _dichos(dias: list[int]) -> str:
    if len(dias) == 7:
        return "cada día"
    if dias == [0, 1, 2, 3, 4]:
        return "de lunes a viernes"
    if dias == [5, 6]:
        return "los fines de semana"
    nombres = [diario.DIAS[n] for n in dias]
    return "los " + (nombres[0] if len(nombres) == 1 else ", ".join(nombres[:-1]) + " y " + nombres[-1])


def _hora_dicha(hora: str) -> str:
    return f"{int(hora[:2])}:{hora[3:]}"


def prepara(que, hora, dias="", titulo="") -> dict:
    """Lo que se pondria, comprobado. Falla aqui, antes de pedirle a nadie que lo apruebe."""
    que = str(que or "").strip()[:2000]
    if len(que) < 10:
        raise Fallo("La rutina no dice qué hay que hacer cada vez.", "RUTINA_VACIA", 400)
    titulo = " ".join(str(titulo or "").split())[:60] or " ".join(que.split()[:6])[:60]
    return {"tipo": "hora", "titulo": titulo, "que": que, "hora": _hora(hora), "dias": _dias(dias)}


def detalle(args: dict) -> str:
    r = prepara(args.get("que"), args.get("hora"), args.get("dias"), args.get("titulo"))
    return (f"Rutina «{r['titulo']}»: {_dichos(r['dias'])} a las {_hora_dicha(r['hora'])}, con ALPHA abierta.\n"
            f"{r['que']}\n\n"
            f"Cada vez que salte gasta créditos de Claude: como mucho {encargos.tope():.2f} $ por vez, "
            f"y {tope_dia():.2f} $ al día entre todas las rutinas.")


def pon(que, hora, dias="", titulo="", ahora: datetime | None = None) -> str:
    r = prepara(que, hora, dias, titulo)
    ahora = ahora or datetime.now()
    with CERROJO:
        todo = _todo()
        if sum(1 for x in todo["rutinas"] if x["tipo"] == "hora") >= RUTINAS_MAS:
            raise Fallo(f"Ya hay {RUTINAS_MAS} rutinas puestas. Quita alguna antes.", "RUTINA_MUCHAS", 409)
        todo["numero"] += 1
        # Si hoy ya paso su hora, empieza mañana: ponerla no la hace saltar.
        ya_paso = ahora.strftime("%H:%M") >= r["hora"]
        todo["rutinas"].append({"n": todo["numero"], **r, "ultima": ahora.date().isoformat() if ya_paso else ""})
        _guarda()
        return (f"Rutina {todo['numero']} puesta: «{r['titulo']}», {_dichos(r['dias'])} a las {_hora_dicha(r['hora'])}. "
                "Solo salta con ALPHA abierta.")


def _nombres(carpeta: Path, patron: str) -> dict[str, int] | None:
    """Los archivos de la carpeta (sin entrar en subcarpetas) y lo que pesan. None si ahora no se puede mirar."""
    hay = {}
    try:
        with_scandir = list(carpeta.iterdir())
    except OSError:
        return None
    for uno in with_scandir:
        nombre = uno.name
        bajo = nombre.lower()
        if bajo.startswith(("~$", ".")) or bajo.endswith(BASURA) or bajo in ("desktop.ini", "thumbs.db"):
            continue
        if patron and not fnmatch.fnmatch(bajo, patron.lower()):
            continue
        try:
            if uno.is_file():
                hay[nombre] = uno.stat().st_size
        except OSError:
            continue
    return hay


def vigila(carpeta, patron="") -> str:
    carpeta = str(carpeta or "").strip()
    if not carpeta:
        raise Fallo("No me has dicho qué carpeta vigilo.", "VIGILA_VACIA", 400)
    sitio = archivos.raices(carpeta)[0]
    patron = str(patron or "").strip()[:40]
    if patron and not any(c in patron for c in "*?"):
        patron = "*." + patron.lstrip(".")              # «pdf» o «.pdf» quieren decir «*.pdf»
    hay = _nombres(sitio, patron)
    if hay is None:
        raise Fallo(f"No puedo mirar dentro de «{sitio.name}».", "VIGILA_NO", 403)
    if len(hay) > MUCHOS:
        raise Fallo(f"«{sitio.name}» tiene demasiados archivos para vigilarla. Dime un tipo, como «*.pdf», o una subcarpeta.",
                    "VIGILA_LLENA", 409)
    with CERROJO:
        todo = _todo()
        for x in todo["rutinas"]:
            if x["tipo"] == "carpeta" and x["carpeta"] == str(sitio) and x.get("patron", "") == patron:
                return f"Eso ya lo vigilo: es la vigilancia {x['n']}."
        if sum(1 for x in todo["rutinas"] if x["tipo"] == "carpeta") >= VIGILA_MAS:
            raise Fallo(f"Ya vigilo {VIGILA_MAS} carpetas. Quita alguna antes.", "VIGILA_MUCHAS", 409)
        todo["numero"] += 1
        todo["rutinas"].append({"n": todo["numero"], "tipo": "carpeta", "titulo": sitio.name, "carpeta": str(sitio),
                                "patron": patron, "visto": sorted(hay)})
        _guarda()
        return (f"Vigilancia {todo['numero']} puesta: aviso cuando llegue "
                + (f"un archivo «{patron}»" if patron else "un archivo nuevo") + f" a «{sitio.name}». "
                "Solo vigilo con ALPHA abierta; lo que llegue estando cerrada lo digo al abrir.")


def quita(numero) -> str:
    try:
        numero = int(numero)
    except (TypeError, ValueError):
        raise Fallo("Dime el número de la rutina o de la vigilancia.", "RUTINA_CUAL", 400) from None
    with CERROJO:
        todo = _todo()
        fuera = [x for x in todo["rutinas"] if x["n"] == numero]
        if not fuera:
            raise Fallo("No hay ninguna rutina ni vigilancia con ese número.", "RUTINA_NADA", 404)
        todo["rutinas"] = [x for x in todo["rutinas"] if x["n"] != numero]
        _ESPERA.pop(numero, None)
        _guarda()
    return f"Quitada: «{fuera[0]['titulo']}»."


def _cuando(x: dict) -> str:
    if x["tipo"] == "hora":
        return f"{_dichos(x['dias'])} · {_hora_dicha(x['hora'])}"
    return "vigilo" + (f" · {x['patron']}" if x.get("patron") else " · lo que llegue")


def vistas() -> list[dict]:
    """Lo que ensena el panel."""
    with CERROJO:
        return [{"n": x["n"], "tipo": x["tipo"], "titulo": x["titulo"], "cuando": _cuando(x)} for x in _todo()["rutinas"]]


def lista() -> str:
    with CERROJO:
        puestas = list(_todo()["rutinas"])
        gasto = _gasto_hoy(datetime.now())
    if not puestas:
        return "No hay rutinas ni vigilancias puestas."
    lineas = []
    for x in puestas:
        if x["tipo"] == "hora":
            lineas.append(f"{x['n']}. Rutina «{x['titulo']}»: {_dichos(x['dias'])} a las {_hora_dicha(x['hora'])}. Hace: {x['que'][:300]}")
        else:
            lineas.append(f"{x['n']}. Vigilancia de «{x['titulo']}» ({x['carpeta']})"
                          + (f", solo «{x['patron']}»" if x.get("patron") else "") + ".")
    return "\n".join(lineas) + f"\nHoy las rutinas llevan gastados {gasto:.2f} de {tope_dia():.2f} dólares."


# ───── El gasto del dia ───────────────────────────────────────────────────

def _gasto_hoy(ahora: datetime) -> float:
    gasto = _todo()["gasto"]
    return float(gasto.get("usd") or 0.0) if gasto.get("dia") == ahora.date().isoformat() else 0.0


def _cobra(e) -> None:
    """Un encargo de rutina ha acabado: lo que costo cuenta para el tope del dia."""
    hoy = datetime.now()
    with CERROJO:
        todo = _todo()
        todo["gasto"] = {"dia": hoy.date().isoformat(), "usd": round(_gasto_hoy(hoy) + float(e.usd or 0.0), 5),
                         "avisado": bool(todo["gasto"].get("avisado")) and todo["gasto"].get("dia") == hoy.date().isoformat()}
        _guarda()


# ───── El pulso ───────────────────────────────────────────────────────────

def _llegados(x: dict) -> list[str]:
    """Los archivos nuevos de una carpeta vigilada que ya han dejado de crecer."""
    hay = _nombres(Path(x["carpeta"]), x.get("patron", ""))
    if hay is None or len(hay) > MUCHOS:
        return []                                # ahora no se puede mirar: no se toca lo que se sabia
    visto, espera = set(x.get("visto") or ()), _ESPERA.setdefault(x["n"], {})
    llegados = []
    for nombre, peso in hay.items():
        if nombre in visto:
            continue
        if espera.get(nombre) == peso:           # igual que en la mirada anterior: ya esta entero
            llegados.append(nombre)
        else:
            espera[nombre] = peso
    for nombre in list(espera):
        if nombre not in hay or nombre in llegados:
            del espera[nombre]
    queda = sorted((visto & set(hay)) | set(llegados))
    if queda != x.get("visto"):
        x["visto"] = queda
        _guarda()
    return sorted(llegados)


def _junta(nombres: list[str]) -> str:
    if len(nombres) > 3:
        return ", ".join(nombres[:3]) + f" y {len(nombres) - 3} más"
    return nombres[0] if len(nombres) == 1 else ", ".join(nombres[:-1]) + " y " + nombres[-1]


def toca(ahora: datetime | None = None, mira: bool | None = None) -> list[dict]:
    """Lo que hay que decir ahora. Tambien pone en marcha las rutinas a las que les ha llegado la hora."""
    ahora = ahora or datetime.now()
    hoy, novedades = ahora.date().isoformat(), []
    with CERROJO:
        todo = _todo()
        for x in [r for r in todo["rutinas"] if r["tipo"] == "hora"]:
            if x.get("ultima") == hoy or ahora.weekday() not in x["dias"]:
                continue
            suya = ahora.replace(hour=int(x["hora"][:2]), minute=int(x["hora"][3:]), second=0, microsecond=0)
            if ahora < suya:
                continue
            if (ahora - suya).total_seconds() > TARDE:
                x["ultima"] = hoy                # se le paso el dia: no salta a deshora
                _guarda()
                continue
            if _gasto_hoy(ahora) >= tope_dia():
                x["ultima"] = hoy
                if not (todo["gasto"].get("avisado") and todo["gasto"].get("dia") == hoy):
                    todo["gasto"] = {"dia": hoy, "usd": _gasto_hoy(ahora), "avisado": True}
                    novedades.append({"clase": "rutina", "titulo": x["titulo"],
                                      "texto": f"Hoy no hago más rutinas: han llegado al tope de {tope_dia():.2f} dólares del día."})
                _guarda()
                continue
            try:
                encargos.encarga(ANTES + x["que"], x["titulo"], origen="rutina", al_acabar=_cobra)
            except Fallo as exc:
                if exc.code == "ENCARGO_MUCHOS":
                    continue                     # hay dos encargos en marcha: se intenta en el pulso siguiente
                novedades.append({"clase": "rutina", "titulo": x["titulo"],
                                  "texto": f"No he podido hacer la rutina «{x['titulo']}»: {exc}"})
            x["ultima"] = hoy
            _guarda()
        if mira is None:
            mira = time.monotonic() - _MIRADA[0] >= CADA
        if mira:
            _MIRADA[0] = time.monotonic()
            for x in [r for r in todo["rutinas"] if r["tipo"] == "carpeta"]:
                nuevos = _llegados(x)
                if not nuevos:
                    continue
                uno = len(nuevos) == 1
                rutas = "; ".join(str(Path(x["carpeta"]) / n) for n in nuevos[:5])
                novedades.append({
                    "clase": "vigila", "titulo": x["titulo"],
                    "texto": (f"Ha llegado un archivo a {x['titulo']}: " if uno
                              else f"Han llegado {len(nuevos)} archivos a {x['titulo']}: ") + _junta(nuevos) + ".",
                    "nota": f"[{'Ha llegado un archivo nuevo' if uno else 'Han llegado archivos nuevos'} a una carpeta "
                            f"que vigilas, y ALPHA ya se lo ha dicho: {rutas}]"})
    return novedades
