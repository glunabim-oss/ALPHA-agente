"""Lo hablado: un diario de las conversaciones, guardado en este PC.

Cada vez que LIV contesta se apunta lo que se le pidio y lo que dijo. Sirve
para dos cosas: que una conversacion nueva sepa de que se hablaba antes, aunque
LIV se haya cerrado entre medias, y que se pueda buscar en lo de dias atras.

No sale del PC por si solo: al modelo le llega lo ultimo hablado al empezar una
conversacion, y lo que el mismo busque con su herramienta.
"""
from __future__ import annotations

import json
import re
import threading
import time
import unicodedata
from datetime import date, datetime, timedelta

from . import lugar
from .errores import Fallo
from .habla import sin_marcas

DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre")
LARGO = 1500                 # letras que se guardan de cada cosa dicha
PESO = 8 * 1024 * 1024       # al pasar de aqui se tira el tercio mas viejo
DA = 6                       # intercambios que devuelve una busqueda
TROZO = 500                  # letras de cada uno al devolverlos
_ESCRIBE = threading.Lock()


def _lineas() -> list[dict]:
    try:
        crudo = lugar.DIARIO.read_text(encoding="utf-8")
    except OSError:
        return []
    todo = []
    for linea in crudo.splitlines():
        try:
            dato = json.loads(linea)
        except ValueError:
            continue                              # una linea rota no tumba el diario
        if isinstance(dato, dict) and isinstance(dato.get("t"), (int, float)):
            todo.append({"t": float(dato["t"]), "p": str(dato.get("p") or ""), "d": str(dato.get("d") or "")})
    return todo


def apunta(pides: str, dice: str, cuando: float | None = None) -> None:
    """Un intercambio. Si no se puede escribir, LIV sigue: es memoria, no un requisito."""
    # Lo que LIV dijo, sin las indicaciones para la voz: son como lo dijo, no lo que dijo.
    pides, dice = " ".join(str(pides or "").split())[:LARGO], " ".join(sin_marcas(dice).split())[:LARGO]
    if not (pides or dice) or lugar.ajustes().get("diario") is False:
        return
    linea = json.dumps({"t": int(cuando if cuando is not None else time.time()), "p": pides, "d": dice},
                       ensure_ascii=False)
    with _ESCRIBE:
        try:
            lugar.DIARIO.parent.mkdir(parents=True, exist_ok=True)
            with lugar.DIARIO.open("a", encoding="utf-8") as archivo:
                archivo.write(linea + "\n")
            if lugar.DIARIO.stat().st_size > PESO:
                viejas = lugar.DIARIO.read_text(encoding="utf-8").splitlines()
                lugar.DIARIO.write_text("\n".join(viejas[len(viejas) // 3:]) + "\n", encoding="utf-8")
        except OSError:
            pass


def borra() -> str:
    with _ESCRIBE:
        cuantos = len(_lineas())
        try:
            lugar.DIARIO.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            raise Fallo("No he podido borrar el diario de lo hablado.", "DIARIO_NO", 500) from None
    return f"Borrado: {cuantos} intercambios." if cuantos else "No había nada apuntado."


def resumen() -> dict:
    """Para la ventana: cuanto hay y desde cuando. Barato: no lee el diario entero."""
    try:
        with lugar.DIARIO.open("rb") as archivo:
            primera = archivo.readline()
            cuantos = (1 if primera.strip() else 0) + sum(trozo.count(b"\n") for trozo in iter(lambda: archivo.read(1 << 16), b""))
        desde = datetime.fromtimestamp(float(json.loads(primera)["t"]))
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return {"turnos": 0, "desde": ""}
    return {"turnos": cuantos, "desde": f"{desde.day} de {MESES[desde.month - 1]}" + ("" if desde.year == date.today().year else f" de {desde.year}")}


# ───── Decir cuando ───────────────────────────────────────────────────────

def _cuando(t: float, ahora: datetime) -> str:
    m = datetime.fromtimestamp(t)
    lejos = (ahora.date() - m.date()).days
    if lejos <= 0:
        dia = "hoy"
    elif lejos == 1:
        dia = "ayer"
    elif lejos < 7:
        dia = "el " + DIAS[m.weekday()]
    else:
        dia = f"el {m.day} de {MESES[m.month - 1]}" + ("" if m.year == ahora.year else f" de {m.year}")
    return f"{dia} a las {m.hour}:{m:%M}"


def _dicho(e: dict, ahora: datetime, largo: int) -> str:
    corta = lambda texto: texto if len(texto) <= largo else texto[:largo - 1] + "…"      # noqa: E731
    partes = [f"— {_cuando(e['t'], ahora)}"]
    if e["p"]:
        partes.append("  Persona: " + corta(e["p"]))
    if e["d"]:
        partes.append("  LIV: " + corta(e["d"]))
    return "\n".join(partes)


def rastro(cuantos: int = 4, ahora: datetime | None = None) -> str:
    """Lo ultimo hablado, para que una conversacion nueva no empiece de cero."""
    ultimos = _lineas()[-cuantos:]
    ahora = ahora or datetime.now()
    return "\n".join(_dicho(e, ahora, 300) for e in ultimos)


# ───── Buscar ─────────────────────────────────────────────────────────────

PALABRA = re.compile(r"[a-z0-9]+")
VACIAS = frozenset("""que del las los una uno unos unas con por para como pero mas sus esto esta este eso esa ese
    hay fue era son ser estar esta estan muy sin sobre entre cuando donde quien cual cuales tambien
    algo nada todo toda todos todas hace hacer dije dijiste dijo hablamos hablar quedamos quedo dime
    liv alpha ayer hoy otro otra dia vez the and""".split())


# Dictado, un numero llega unas veces en letra y otras en cifra: «planta dos» y «planta 2» son lo mismo.
NUMEROS = {palabra: str(n) for n, palabra in enumerate(
    "dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince".split(), 2)}


def _palabras(texto: str) -> list[str]:
    return [NUMEROS.get(p) or _raiz(p) for p in PALABRA.findall(_llano(texto))]


def _llano(texto: str) -> str:
    partido = unicodedata.normalize("NFD", str(texto).lower())
    return "".join(c for c in partido if not unicodedata.combining(c))


def _raiz(palabra: str) -> str:
    if len(palabra) > 5 and palabra.endswith("es"):
        return palabra[:-2]
    if len(palabra) > 4 and palabra.endswith("s"):
        return palabra[:-1]
    return palabra


def _claves(texto: str) -> list[str]:
    vistas, claves = set(), []
    for palabra in PALABRA.findall(_llano(texto)):
        raiz = NUMEROS.get(palabra) or _raiz(palabra)
        if palabra in VACIAS or (len(palabra) < 3 and not raiz.isdigit()):
            continue
        if raiz not in vistas:
            vistas.add(raiz)
            claves.append(raiz)
    return claves


def _que_dia(dia: str, ahora: datetime) -> date | None:
    dia = _llano(dia).strip()
    if not dia:
        return None
    if dia in ("hoy", "ayer", "anteayer"):
        return ahora.date() - timedelta(days=("hoy", "ayer", "anteayer").index(dia))
    try:
        return date.fromisoformat(dia[:10])
    except ValueError:
        raise Fallo("No entiendo ese día. Dímelo como AAAA-MM-DD, «hoy» o «ayer».", "DIARIO_DIA", 400) from None


def busca(texto: str = "", dia: str = "", ahora: datetime | None = None) -> str:
    """Lo que se hablo de algo, de un dia, o lo ultimo. En texto, para el modelo."""
    ahora = ahora or datetime.now()
    todo = _lineas()
    if not todo:
        return "Todavía no hay nada apuntado de conversaciones anteriores."
    empieza = _cuando(todo[0]["t"], ahora).split(" a las ")[0]
    fecha = _que_dia(dia, ahora)
    if fecha:
        todo = [e for e in todo if datetime.fromtimestamp(e["t"]).date() == fecha]
        if not todo:
            return f"Ese día no hay nada apuntado. El diario empieza {empieza}."
    claves = _claves(texto)
    if not claves:
        # Sin tema: lo de ese dia, o lo ultimo que se hablo.
        dados = todo[-(12 if fecha else DA):]
        cabeza = (f"Lo hablado ese día ({len(dados)} de {len(todo)} intercambios, los últimos):" if fecha
                  else "Lo último que se habló:")
        return cabeza + "\n" + "\n".join(_dicho(e, ahora, 300 if fecha else TROZO) for e in dados)
    # Con una o dos palabras tienen que estar las dos; con mas, la mayoria. Los numeros, siempre:
    # «planta 2» no es «planta 25».
    hace_falta = len(claves) if len(claves) <= 2 else -(-len(claves) * 3 // 5)
    hallados = []
    for n, e in enumerate(todo):
        suyo = " " + " ".join(_palabras(e["p"] + " " + e["d"])) + " "
        # Una palabra larga vale tambien como principio de otra («conducto» en «conductos»); un numero, entero.
        esta = [(f" {c}" if len(c) >= 4 and not c.isdigit() else f" {c} ") in suyo for c in claves]
        if sum(esta) >= hace_falta and all(si for c, si in zip(claves, esta) if c.isdigit()):
            hallados.append((sum(esta), n, e))
    if not hallados:
        return (f"No encuentro nada hablado sobre «{' '.join(claves)}»"
                + (" ese día" if fecha else "") + f". El diario empieza {empieza}. Prueba con otras palabras.")
    mejores = sorted(sorted(hallados, key=lambda h: (-h[0], -h[1]))[:DA], key=lambda h: h[1])
    cabeza = (f"Salió {len(hallados)} veces; estas son las {len(mejores)} que más se parecen, de la más vieja a la más nueva:"
              if len(hallados) > len(mejores) else "Esto es lo que se habló de eso:")
    return cabeza + "\n" + "\n".join(_dicho(e, ahora, TROZO) for _, _, e in mejores)
