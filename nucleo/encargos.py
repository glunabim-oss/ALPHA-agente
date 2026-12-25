"""Encargos: lo que ALPHA hace aparte mientras tu sigues hablando con ella.

Un encargo es otro agente, con su propia conversacion, trabajando en un hilo.
La conversacion contigo no espera por el: cuando acaba, ALPHA te lo dice.

Lo que un encargo NO puede, a proposito, porque nadie lo esta mirando:
- nada que pida tu permiso (ejecutar ordenes), ni abrir programas, ni tocar el
  volumen, ni mirar la pantalla, ni cambiar lo que ALPHA sabe de ti;
- preguntarte: si le falta algo, termina y lo dice;
- gastar sin limite: tiene un tope de pasos y otro de dinero.
Lo que si: buscar y leer tus archivos, mirar y leer tu correo (sin enviar nada),
dejar archivos nuevos en Documentos\\ALPHA, buscar en internet, y usar los conectores
que no piden permiso.

Viven mientras ALPHA esta abierta: al cerrarla, lo que estuviera a medias se pierde.
"""
from __future__ import annotations

import threading
import time

from . import lugar, nube, registro
from .errores import Fallo

A_LA_VEZ = 2               # encargos en marcha a la vez
PASOS = 30                 # vueltas de herramientas por encargo, como mucho
TOPE = 1.00                # dolares por encargo, si la persona no ha dicho otro
GUARDA = 12                # encargos de los que se acuerda la sesion
LARGO = 4000               # letras de un encargo
PUEDE = ("buscar_archivos", "leer_archivo", "mirar_archivo", "escribir_archivo", "habilidad", "tiempo_que_hace",
         "avisos_puestos", "correo", "leer_correo", "agenda", "tareas")
ANTES = ("[ENCARGO APARTE. La persona te lo ha encargado y sigue con otra cosa: no puedes "
         "preguntarle ni pedirle permiso, y no puedes abrir programas ni ejecutar órdenes. Hazlo "
         "entero con las herramientas que tienes. Si el resultado es largo (un resumen, una lista, "
         "un informe), déjalo en un archivo con escribir_archivo. Al acabar contesta en dos o tres "
         "frases, para decirlas en voz alta: qué has hecho, qué has sacado en claro y dónde está el "
         "archivo si lo hay. Si no has podido terminar, di qué falta.]\n")
COMO = {"marcha": "en marcha", "hecho": "terminado", "medias": "a medias", "parado": "parado",
        "tope": "parado por el tope de gasto", "fallo": "ha fallado"}


class Encargo:
    def __init__(self, numero: int, titulo: str, encargo: str, tope: float, origen: str = "", al_acabar=None):
        self.numero, self.titulo, self.encargo, self.tope = numero, titulo, encargo, tope
        self.origen = origen               # «rutina» si lo ha puesto en marcha una rutina; si no, la persona
        self.al_acabar = al_acabar
        self.como = "marcha"
        self.paso = "empezando"            # lo ultimo que ha hecho
        self.pasos = 0
        self.hechos: list[str] = []
        self.usd = 0.0
        self.empezo = time.time()
        self.acabo = 0.0
        self.dice = ""
        self.nota = ""
        self.para = threading.Event()
        self.contado = False               # si ya se le ha dicho a la persona que acabo


CERROJO = threading.Lock()
TODOS: list[Encargo] = []
_NUMERO = [0]
_PRINCIPAL = [None]                        # de donde sale el agente de ALPHA, para copiar sus ajustes


def conecta(principal) -> None:
    """Quien hace los encargos trabaja con la clave, el modelo y los conectores del agente de ALPHA."""
    _PRINCIPAL[0] = principal


def tope() -> float:
    try:
        dicho = float(lugar.ajustes().get("tope_encargo"))
    except (TypeError, ValueError):
        return TOPE
    return min(20.0, max(0.05, dicho)) if dicho == dicho else TOPE


def _obrero(principal):
    from . import agente as cerebro            # aqui, que agente importa las herramientas y estas a este modulo
    de_fuera = (lambda: tuple(h for h in principal.extra() if not h.permiso)) if principal.extra else None
    return cerebro.Agente(cliente=principal._cliente,
                          catalogo=tuple(h for h in principal.base if h.nombre in PUEDE),
                          modelo=principal.fondo, esfuerzo=principal.esfuerzo,
                          internet=principal.internet, extra=de_fuera, pasos=PASOS)


FONDO = ("[CONSULTA. Eres la parte de ALPHA que piensa despacio. La parte rápida, que es la que habla con "
         "la persona, te pregunta esto para contestarle bien. Piénsalo con cuidado y contesta con lo "
         "esencial —el resultado, los datos de partida y el criterio— en pocas frases y sin listas, "
         "porque se dirá en voz alta. Si falta un dato para contestar, di cuál.]\n")


def piensa(pregunta: str) -> str:
    """Una consulta a la parte capaz, dentro del turno: quien pregunta espera la respuesta."""
    pregunta = str(pregunta or "").strip()[:LARGO]
    if len(pregunta) < 5:
        raise Fallo("La consulta no pregunta nada.", "FONDO_VACIO", 400)
    principal = _PRINCIPAL[0]() if _PRINCIPAL[0] else None
    if principal is None or not (principal._cliente or nube.hay_clave()):
        raise Fallo("Ahora no puedo pensarlo a fondo: hace falta la clave de Claude.", "FONDO_NO", 503)
    from . import agente as cerebro
    otro = cerebro.Agente(cliente=principal._cliente, catalogo=(), modelo=principal.fondo,
                          esfuerzo="medium", internet=principal.internet)
    fin = otro.turno(FONDO + pregunta, lambda _ev: None)
    principal.de_mas += float(fin.get("usd") or 0.0)
    return str(fin.get("dijo") or "").strip() or "No he sacado nada en claro."


def _corre(e: Encargo, obrero) -> None:
    def emite(ev):
        if e.para.is_set():
            raise Fallo("Parado.", "ENCARGO_PARADO", 409)
        que = ev.get("t")
        if que == "accion":
            with CERROJO:
                e.pasos += 1
                e.paso = str(ev.get("ve") or "")[:120]
                if ev.get("ok") and len(e.hechos) < 40:
                    e.hechos.append(e.paso)
        elif que == "sigue":
            with CERROJO:
                e.usd = max(e.usd, float(ev.get("usd") or 0.0))
            if e.usd >= e.tope:
                raise Fallo("Tope de gasto.", "ENCARGO_TOPE", 402)
        elif que == "nota":
            e.nota = str(ev.get("d") or "")
        elif que == "permiso":                 # no deberia: no lleva herramientas que lo pidan
            raise Fallo("Eso necesitaba tu permiso, y un encargo no puede pedirlo.", "ENCARGO_PERMISO", 403)

    try:
        fin = obrero.turno(ANTES + e.encargo, emite)
        dice = str(fin.get("dijo") or "").strip() or "He terminado, pero no tengo nada que contar."
        como = "hecho"
        if e.nota:                             # se quedo sin pasos, o se corto la respuesta
            como, dice = "medias", (dice + " " + e.nota).strip()
    except Fallo as exc:
        hecho = ("Hasta ahí llegué a: " + "; ".join(e.hechos[-6:]) + ".") if e.hechos else "No llegué a hacer nada."
        if exc.code == "ENCARGO_PARADO":
            como, dice = "parado", "Lo has parado. " + hecho
        elif exc.code == "ENCARGO_TOPE":
            como, dice = "tope", (f"He parado al llegar al tope de gasto de un encargo "
                                  f"({e.tope:.2f} dólares). " + hecho)
        else:
            como, dice = "fallo", str(exc)
    except Exception as exc:                   # noqa: BLE001 - un encargo no tumba nada
        como, dice = "fallo", f"Ha fallado por dentro ({type(exc).__name__})."
    acabo = time.time()
    with CERROJO:
        e.usd = max(e.usd, float(getattr(obrero, "gastado", 0.0) or 0.0))
    # Primero se apunta y se cobra, y lo ultimo es darlo por acabado: quien lo vea terminado (la ventana, la
    # conversacion) ya lo encuentra en el registro y en la cuenta del dia. Al reves quedaba un instante en que
    # estaba «hecho» y no constaba en ningun sitio.
    registro.apunta({"encargo": e.titulo, "fin": como, "pasos": e.pasos, "usd": round(e.usd, 5),
                     "segundos": round(acabo - e.empezo, 1)})
    if e.al_acabar:
        try:
            e.al_acabar(e)
        except Exception:                      # noqa: BLE001 - llevar la cuenta no tumba el encargo
            pass
    with CERROJO:
        e.como, e.dice, e.acabo = como, dice[:6000], acabo


def encarga(encargo: str, titulo: str = "", origen: str = "", al_acabar=None) -> str:
    """Poner en marcha un encargo. Devuelve lo que se le dice al modelo."""
    encargo = str(encargo or "").strip()[:LARGO]
    if len(encargo) < 10:
        raise Fallo("El encargo no dice qué hay que hacer.", "ENCARGO_VACIO", 400)
    titulo = " ".join(str(titulo or "").split())[:60] or " ".join(encargo.split()[:6])[:60]
    principal = _PRINCIPAL[0]() if _PRINCIPAL[0] else None
    if principal is None or not (principal._cliente or nube.hay_clave()):
        raise Fallo("Ahora no puedo hacer encargos aparte: hace falta la clave de Claude.", "ENCARGO_NO", 503)
    with CERROJO:
        if sum(1 for e in TODOS if e.como == "marcha") >= A_LA_VEZ:
            raise Fallo(f"Ya hay {A_LA_VEZ} encargos en marcha. Espera a que acabe uno, o para alguno.",
                        "ENCARGO_MUCHOS", 409)
        _NUMERO[0] += 1
        e = Encargo(_NUMERO[0], titulo, encargo, tope(), origen, al_acabar)
        TODOS.append(e)
        acabados = [x for x in TODOS if x.como != "marcha"]
        for viejo in acabados[:max(0, len(TODOS) - GUARDA)]:
            TODOS.remove(viejo)
    try:
        obrero = _obrero(principal)
    except Exception:
        with CERROJO:
            TODOS.remove(e)
        raise
    threading.Thread(target=_corre, args=(e, obrero), daemon=True, name=f"alpha-encargo-{e.numero}").start()
    return (f"Encargo {e.numero} en marcha: «{titulo}». Se hace aparte y la persona se enterará cuando "
            "acabe. Dile en una frase que te pones con ello y sigue atendiéndola.")


def _busca(numero) -> Encargo:
    with CERROJO:
        if numero in (None, ""):
            if len(TODOS) == 1:
                return TODOS[0]
            en_marcha = [e for e in TODOS if e.como == "marcha"]
            if len(en_marcha) == 1:
                return en_marcha[0]
            raise Fallo("Dime el número del encargo.", "ENCARGO_CUAL", 400)
        for e in TODOS:
            if str(e.numero) == str(numero).strip():
                return e
    raise Fallo("No hay ningún encargo con ese número.", "ENCARGO_NADA", 404)


def _duro(e: Encargo) -> str:
    segundos = int((e.acabo or time.time()) - e.empezo)
    return f"{segundos} s" if segundos < 90 else f"{round(segundos / 60)} min"


def lista() -> str:
    with CERROJO:
        todos = list(TODOS)
    if not todos:
        return "No hay encargos, ni en marcha ni terminados."
    return "\n".join(f"{e.numero}. «{e.titulo}»: {COMO[e.como]}"
                     + (f", va por: {e.paso}" if e.como == "marcha" else "")
                     + f" ({_duro(e)}, {e.pasos} pasos)" for e in todos)


def resultado(numero=None) -> str:
    e = _busca(numero)
    if e.como == "marcha":
        return f"El encargo {e.numero} «{e.titulo}» sigue en marcha. Va por: {e.paso}."
    return f"Encargo {e.numero} «{e.titulo}», {COMO[e.como]}:\n{e.dice}"


def para(numero=None) -> str:
    e = _busca(numero)
    if e.como != "marcha":
        raise Fallo("Ese encargo ya no está en marcha.", "ENCARGO_QUIETO", 409)
    e.para.set()
    return f"Parando el encargo {e.numero} «{e.titulo}»."


def cierra() -> None:
    """Al cerrar ALPHA: que ninguno siga gastando."""
    with CERROJO:
        for e in TODOS:
            e.para.set()


def vistos() -> list[dict]:
    """Lo que ensena el panel: del mas nuevo al mas viejo."""
    with CERROJO:
        return [{"n": e.numero, "titulo": e.titulo, "como": e.como, "paso": e.paso if e.como == "marcha" else "",
                 "pasos": e.pasos, "usd": round(e.usd, 4), "segundos": int((e.acabo or time.time()) - e.empezo),
                 "dice": e.dice[:900], "origen": e.origen} for e in reversed(TODOS)]


def acabados() -> list[dict]:
    """Los que han terminado y aun no se han contado. Se devuelven UNA vez."""
    out = []
    with CERROJO:
        for e in TODOS:
            if e.como != "marcha" and not e.contado:
                e.contado = True
                if e.como != "parado":         # el que lo paro ya lo sabe
                    out.append({"n": e.numero, "titulo": e.titulo, "como": e.como, "dice": e.dice[:900],
                                "origen": e.origen})
    return out
