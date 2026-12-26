"""Los proyectos: cada obra o encargo, con lo suyo a mano.

Un proyecto junta lo que LIV ya lleva por separado: sus tareas (las que dicen ese proyecto),
sus citas (las que lo nombran), su gente (contactos), una carpeta de este PC y una bitacora
de notas con fecha. Se guardan en este PC, en un archivo suyo; a Claude van solo cuando LIV
los mira.

Tres cosas a proposito:
- La carpeta de un proyecto pasa por los limites de siempre (archivos._dentro): dentro de la
  carpeta de usuario y fuera de donde viven las claves. Enlazar una carpeta no ensancha lo
  que LIV puede leer.
- De la gente del proyecto, a Claude va el nombre, la empresa y quien es. Su correo y su
  telefono siguen en los contactos.
- Una tarea es de un proyecto por lo que dice su etiqueta, y una cita, por nombrarlo. No se
  guardan dos veces: al cambiar una tarea o una cita, la ficha del proyecto cambia sola.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import threading
import time
from pathlib import Path

from . import agenda, archivos, contactos, correo, lugar, pc, tareas
from .errores import Fallo

CERROJO = threading.Lock()
TOPE = 200                    # proyectos como mucho
NOMBRE = tareas.PROYECTO      # el nombre tiene que caber en la etiqueta de una tarea
CLIENTE = 80
CODIGO = 24
NOTA = 300                    # que es, en una o dos lineas
APUNTE = 600                  # letras de una nota de la bitacora
BITACORA = 300                # notas que se guardan de cada proyecto: las ultimas
GENTE = 30                    # personas de un proyecto
RUTA = 400
LISTA = 40                    # proyectos que se le dan a Claude de una vez
DE_TAREAS = 20                # tareas que lleva la ficha que lee Claude
DE_NOTAS = 10                 # y notas de la bitacora
A_LA_VISTA = 80               # notas de la bitacora que ensena la ventana
HECHAS = 5                    # tareas acabadas que la ventana sigue ensenando, tachadas
CITAS = 6                     # proximas citas de un proyecto
DIAS_CITAS = 90               # hasta donde se miran
ARCHIVOS = 8                  # ultimos archivos de su carpeta
MIRA = 6000                   # archivos y carpetas que se miran, como mucho, buscando los ultimos
SEGUNDOS = 1.2                # y tiempo que se les dedica
FONDO = 5                     # niveles de carpetas que se bajan
CARPETAS = 300                # carpetas que ensena de una vez el elegir carpeta
PRONTO = 7                    # dias antes de la entrega en los que un proyecto pide atencion
ESTADOS = {"activo": "en marcha", "pausa": "en pausa", "cerrado": "cerrado"}
_ESTADO_DICHO = {
    "activo": "activo", "activa": "activo", "en marcha": "activo", "abierto": "activo", "abierta": "activo",
    "en curso": "activo", "reabierto": "activo", "vivo": "activo",
    "pausa": "pausa", "en pausa": "pausa", "pausado": "pausa", "pausada": "pausa", "parado": "pausa",
    "parada": "pausa", "en espera": "pausa", "detenido": "pausa",
    "cerrado": "cerrado", "cerrada": "cerrado", "terminado": "cerrado", "terminada": "cerrado",
    "acabado": "cerrado", "acabada": "cerrado", "entregado": "cerrado", "entregada": "cerrado",
    "finalizado": "cerrado", "finalizada": "cerrado", "hecho": "cerrado",
}
# Palabras que se dicen alrededor del nombre y no lo distinguen: «el proyecto del hospital».
_RELLENO = frozenset({"el", "la", "los", "las", "de", "del", "proyecto", "obra", "un", "una"})
_BASURA = frozenset({"desktop.ini", "thumbs.db"})
_ULTIMO = {"n": None, "vez": 0}   # el ultimo que LIV miro o toco: la ventana lo ensena elegido


# ───── Lo que se dice de un proyecto ─────────────────────────────────────
def _palabras(texto) -> list[str]:
    return re.findall(r"[a-z0-9]+", agenda._plano(texto))


def _utiles(texto) -> list[str]:
    """Las palabras que distinguen: sin las de relleno, salvo que no quede ninguna."""
    todas = _palabras(texto)
    return [p for p in todas if p not in _RELLENO] or todas


def _nombre(dicho) -> str:
    return agenda._texto(str(dicho or "").strip(" «»\"'"), NOMBRE)


def _estado(dicho) -> str:
    estado = _ESTADO_DICHO.get(agenda._plano(dicho))
    if estado is None:
        raise Fallo(f"No entiendo el estado «{str(dicho or '').strip()[:30]}». Un proyecto está en marcha, "
                    "en pausa o cerrado.", "PROYECTO_ESTADO", 400)
    return estado


def _entrega(dicho, hoy: dt.date) -> str:
    """La fecha de entrega: un dia como los de la agenda, o nada."""
    if agenda._plano(dicho) in tareas.SIN_FECHA:
        return ""
    return agenda._dia(dicho, hoy, "día de entrega").isoformat()


def _cuanto(dias: int) -> str:
    if -1 <= dias <= 1:
        return ("ayer", "hoy", "mañana")[dias + 1]
    return f"en {dias} días" if dias > 0 else f"hace {-dias} días"


def _plazo(entrega: str, hoy: dt.date) -> str:
    """«entrega el lunes 15 de marzo de 2027, en 79 días» o «la entrega era el …, hace 3 días»."""
    fecha = dt.date.fromisoformat(entrega)
    dias = (fecha - hoy).days
    if dias < 0:
        return f"la entrega era el {agenda.fecha_larga(fecha)}, {_cuanto(dias)}"
    return f"entrega el {agenda.fecha_larga(fecha)}, {_cuanto(dias)}"


def _numeros(n: int, una: str, varias: str) -> str:
    return f"{n} {una if n == 1 else varias}"


# ───── Guardar y leer ────────────────────────────────────────────────────
def _real(valor) -> float | None:
    return float(valor) if isinstance(valor, (int, float)) and not isinstance(valor, bool) else None


def _sana(p) -> dict | None:
    """Un proyecto del disco, comprobado. Lo que venga roto se deja fuera: nunca revienta."""
    if not isinstance(p, dict):
        return None
    try:
        numero = int(p.get("id"))
    except (TypeError, ValueError):
        return None
    nombre = _nombre(p.get("nombre"))
    if numero < 1 or not nombre:
        return None
    entrega = str(p.get("entrega") or "")
    try:
        entrega = dt.date.fromisoformat(entrega).isoformat() if entrega else ""
    except ValueError:
        entrega = ""
    gente = []
    for g in p.get("gente") if isinstance(p.get("gente"), list) else []:
        if isinstance(g, int) and not isinstance(g, bool) and g > 0 and g not in gente:
            gente.append(g)
    notas, usados = [], set()
    for a in p.get("bitacora") if isinstance(p.get("bitacora"), list) else []:
        if not isinstance(a, dict):
            continue
        texto, cuando = agenda._texto(a.get("texto"), APUNTE, lineas=True), _real(a.get("cuando"))
        if not texto or cuando is None:
            continue
        k = a.get("id")
        if not isinstance(k, int) or isinstance(k, bool) or k < 1 or k in usados:
            k = max(usados, default=0) + 1
        usados.add(k)
        notas.append({"id": k, "cuando": cuando, "texto": texto})
    return {"id": numero, "nombre": nombre, "codigo": agenda._texto(p.get("codigo"), CODIGO),
            "cliente": agenda._texto(p.get("cliente"), CLIENTE), "nota": agenda._texto(p.get("nota"), NOTA),
            "estado": p.get("estado") if p.get("estado") in ESTADOS else "activo", "entrega": entrega,
            "carpeta": str(p.get("carpeta") or "")[:RUTA] if isinstance(p.get("carpeta"), str) else "",
            "gente": gente[:GENTE], "bitacora": notas, "creado": _real(p.get("creado")) or 0.0}


def _todo() -> dict:
    got = lugar.lee(lugar.PROYECTOS, {})
    got = got if isinstance(got, dict) else {}
    lista, vistos = [], set()
    for s in map(_sana, got.get("proyectos") if isinstance(got.get("proyectos"), list) else []):
        if s and s["id"] not in vistos:
            vistos.add(s["id"])
            lista.append(s)
    try:
        siguiente = int(got.get("siguiente") or 1)
    except (TypeError, ValueError):
        siguiente = 1
    return {"siguiente": max([siguiente] + [p["id"] + 1 for p in lista]), "proyectos": lista}


def _guarda(todo: dict) -> None:
    for p in todo["proyectos"]:
        p["bitacora"] = sorted(p["bitacora"], key=lambda a: (a["cuando"], a["id"]))[-BITACORA:]
    try:
        lugar.guarda(lugar.PROYECTOS, todo)
    except OSError as exc:
        raise Fallo(f"No se han podido guardar los proyectos ({type(exc).__name__}).", "PROYECTOS_DISCO", 500) from exc


def _apunta_ultimo(numero) -> None:
    _ULTIMO["n"] = numero
    _ULTIMO["vez"] += 1


# ───── Encontrarlos ──────────────────────────────────────────────────────
def _encajan(lista: list[dict], dicho, cliente: bool = True) -> list[dict]:
    """A que proyecto se refiere lo dicho: primero el que se llama justo asi, o tiene ese codigo; si
    no, los que llevan todas esas palabras en el nombre; si no, en el cliente. Palabras enteras."""
    plano = agenda._plano(dicho)
    palabras = _utiles(dicho)
    if not palabras:
        return []
    justo = [p for p in lista if agenda._plano(p["nombre"]) == plano
             or (p["codigo"] and _palabras(p["codigo"]) == _palabras(dicho))]
    if justo:
        return justo
    casi = [p for p in lista if _utiles(p["nombre"]) == palabras]     # «el hospital» es «Hospital»
    if casi:
        return casi
    por_nombre = [p for p in lista if all(w in _palabras(p["nombre"]) for w in palabras)]
    if por_nombre or not cliente:
        return por_nombre
    return [p for p in lista if all(w in _palabras(p["cliente"]) for w in palabras)]


def _orden(p: dict):
    """En la lista: primero los que estan en marcha (antes, el que antes se entrega), luego los parados
    y al final los cerrados."""
    return (("activo", "pausa", "cerrado").index(p["estado"]), 0 if p["entrega"] else 1, p["entrega"],
            agenda._plano(p["nombre"]), p["id"])


def _halla(todo: dict, cual) -> dict:
    """Un proyecto por su numero o por su nombre, su codigo o su cliente (tiene que ser uno solo).
    Un numero entero es el de la ventana, que dice cual por su numero y nada mas: si ya no esta, no
    se busca otro que se le parezca."""
    if isinstance(cual, int) and not isinstance(cual, bool):
        for p in todo["proyectos"]:
            if p["id"] == cual:
                return p
        raise Fallo("Ese proyecto ya no está.", "PROYECTO_NADA", 404)
    texto = str(cual if cual is not None else "").strip()
    numero = re.fullmatch(r"(?:n\.?\s*[ºo°]\.?\s*|#)?(\d{1,9})", texto, re.IGNORECASE)
    if numero:
        for p in todo["proyectos"]:
            if p["id"] == int(numero[1]):
                return p
    if not _palabras(texto):
        raise Fallo("Hace falta decir qué proyecto: su nombre o su número.", "PROYECTO_CUAL", 400)
    son = _encajan(todo["proyectos"], texto)
    if len(son) > 1:
        # Si solo uno sigue abierto, es de ese del que se habla.
        vivos = [p for p in son if p["estado"] != "cerrado"]
        son = vivos if len(vivos) == 1 else son
    if len(son) == 1:
        return son[0]
    if not son:
        raise Fallo(f"No hay ningún proyecto que se llame «{texto[:40]}». Mira los proyectos para ver los que hay.",
                    "PROYECTO_NADA", 404)
    raise Fallo("Hay varios proyectos que encajan: " + "; ".join(_corto(p) for p in sorted(son, key=_orden)[:6])
                + ". Di cuál por su número.", "PROYECTO_VARIOS", 409)


def _corto(p: dict) -> str:
    return f"n.º {p['id']}: {p['nombre']}" + (f" ({p['codigo']})" if p["codigo"] else "") \
        + ("" if p["estado"] == "activo" else f", {ESTADOS[p['estado']]}")


def _de_tarea(dicho, estricto: bool):
    """El proyecto que dice una tarea: (su nombre tal como esta apuntado, el proyecto). Si ninguno
    encaja, (lo dicho, None). Si encajan varios, con `estricto` se pregunta."""
    if dicho is None or not _palabras(dicho):
        return dicho, None
    son = _encajan(_todo()["proyectos"], dicho, cliente=False)
    if len(son) > 1:
        vivos = [p for p in son if p["estado"] != "cerrado"]
        son = vivos if len(vivos) == 1 else son
    if len(son) == 1:
        return son[0]["nombre"], son[0]
    if not son or not estricto:
        return dicho, None
    raise Fallo(f"Hay varios proyectos que encajan con «{str(dicho).strip()[:40]}»: "
                + "; ".join(_corto(p) for p in sorted(son, key=_orden)[:6]) + ". Di cuál.", "PROYECTO_VARIOS", 409)


def canonico(dicho, estricto: bool = True):
    """El proyecto de una tarea, con el nombre tal como esta apuntado: «hospital» pasa a ser
    «Hospital de Talca» si solo ese encaja. Si no hay ninguno asi, se queda como se dijo: una tarea
    puede decir un proyecto que no esta apuntado. Si encajan varios, con `estricto` se pregunta."""
    return _de_tarea(dicho, estricto)[0]


def para_tarea(dicho, estricto: bool = True):
    """Lo mismo que `canonico`, para las tareas que apunta o mira LIV: si el proyecto es uno de los
    apuntados, queda como el ultimo tocado, y la ventana ensena su ficha, que es donde cae la tarea."""
    nombre, p = _de_tarea(dicho, estricto)
    if p is not None:
        _apunta_ultimo(p["id"])
    return nombre


def de_texto(texto) -> int:
    """El numero del proyecto que nombra un texto (el titulo de una reunion), por su nombre o por su
    codigo. 0 si no nombra ninguno, o si nombra varios que siguen abiertos: no se adivina."""
    dichas = _palabras(texto)
    son = []
    for p in _todo()["proyectos"]:
        todas = _palabras(p["nombre"])
        clave = [w for w in todas if w not in _RELLENO]
        nombrado = (_seguidas(clave, [w for w in dichas if w not in _RELLENO]) if clave else _seguidas(todas, dichas))
        if nombrado or _seguidas(_palabras(p["codigo"]), dichas):
            son.append(p)
    vivos = [p for p in son if p["estado"] != "cerrado"]
    son = vivos if vivos else son
    return son[0]["id"] if len(son) == 1 else 0


def _choca(todo: dict, nombre: str, codigo: str, salvo: dict | None = None) -> None:
    """Dos proyectos no se llaman igual ni comparten codigo: asi un nombre lleva a uno solo."""
    for otro in todo["proyectos"]:
        if otro is salvo:
            continue
        if agenda._plano(otro["nombre"]) == agenda._plano(nombre):
            raise Fallo(f"Ya hay un proyecto que se llama así: {_corto(otro)}.", "PROYECTO_YA", 409)
        if codigo and otro["codigo"] and _palabras(otro["codigo"]) == _palabras(codigo):
            raise Fallo(f"Ese código ya lo tiene otro proyecto: {_corto(otro)}.", "PROYECTO_YA", 409)


# ───── Lo suyo: tareas, citas, gente y carpeta ───────────────────────────
def _reparto(lista: list[dict]) -> dict:
    """Las tareas de cada proyecto: las que lo dicen en su etiqueta."""
    de, memo = {p["id"]: [] for p in lista}, {}
    for t in tareas._todo()["tareas"]:
        etiqueta = agenda._plano(t["proyecto"])
        if not etiqueta:
            continue
        if etiqueta not in memo:
            memo[etiqueta] = [p["id"] for p in _encajan(lista, etiqueta, cliente=False)]
        for n in memo[etiqueta]:
            de[n].append(t)
    return de


def _cuenta(suyas: list[dict], hoy: dt.date) -> dict:
    pendientes = [t for t in suyas if not t["hecha"]]
    return {"pendientes": len(pendientes),
            "vencidas": sum(1 for t in pendientes if t["para"] and t["para"] < hoy.isoformat())}


def _seguidas(aguja: list[str], pajar: list[str]) -> bool:
    """Si esas palabras salen juntas y en ese orden."""
    largo = len(aguja)
    return bool(largo) and any(pajar[i:i + largo] == aguja for i in range(len(pajar) - largo + 1))


def _citas(p: dict, ahora: dt.datetime, tope: int = CITAS) -> list[tuple]:
    """Las proximas citas que nombran el proyecto, por su nombre o por su codigo, en el titulo, el
    lugar o las notas. Una que se repite sale una vez, con su proxima vez."""
    todas = _palabras(p["nombre"])
    clave = [w for w in todas if w not in _RELLENO]
    codigo = _palabras(p["codigo"])
    out, vistas = [], set()
    for inicio, fin, c in agenda._entre(agenda._todo()["citas"], ahora, ahora + dt.timedelta(days=DIAS_CITAS)):
        if c["id"] in vistas:
            continue
        dichas = _palabras(" ".join((c["titulo"], c["lugar"], c["notas"])))
        nombrado = (_seguidas(clave, [w for w in dichas if w not in _RELLENO]) if clave else _seguidas(todas, dichas))
        if nombrado or _seguidas(codigo, dichas):
            vistas.add(c["id"])
            out.append((inicio, fin, c))
            if len(out) >= tope:
                break
    return out


def _gente(p: dict) -> list[dict]:
    """Los contactos del proyecto que siguen existiendo, en el orden en que se anadieron."""
    por_numero = {c["id"]: c for c in contactos._todo()["contactos"]}
    return [por_numero[n] for n in p["gente"] if n in por_numero]


def _personas(dichas) -> list[dict]:
    """A quien se refiere una lista de nombres (o numeros) de contactos. Tienen que estar apuntados."""
    if dichas in (None, "", [], ()):
        return []
    lista = dichas if isinstance(dichas, (list, tuple)) else re.split(r"\s*[;\n]\s*", str(dichas))
    todo, out = contactos._todo(), []
    for dicha in lista:
        texto = str(dicha if dicha is not None else "").strip()
        if not texto:
            continue
        solo_numero = re.fullmatch(r"(?:n\.?\s*[ºo°]\.?\s*|#)?(\d{1,9})", texto, re.IGNORECASE)
        try:
            c = contactos._halla(todo, solo_numero[1] if solo_numero else None, None if solo_numero else texto)
        except Fallo as fallo:
            if fallo.code != "CONTACTO_NADA":
                raise
            raise Fallo(f"«{texto[:40]}» no está en los contactos. Apúntalo antes con sus datos y vuelve a "
                        "añadirlo al proyecto.", "PROYECTO_GENTE", 404) from None
        if c not in out:
            out.append(c)
    return out


def _quien(c: dict) -> str:
    """Una persona, para Claude: su nombre, su empresa y quien es. Ni su correo ni su telefono."""
    return c["nombre"] + (f" ({c['empresa']})" if c["empresa"] else "") + (f", {c['nota']}" if c["nota"] else "")


def _resuelve(dicho) -> Path:
    """La carpeta que se dice, comprobada: existe, esta dentro de la carpeta de usuario y no es de
    las vetadas. Vale una ruta entera, una de las de siempre («documentos») o una dentro de ellas."""
    texto = str(dicho or "").strip().strip('"')
    if not texto:
        raise Fallo("Hace falta la ruta de la carpeta.", "PROYECTO_CARPETA", 400)
    ruta = Path(os.path.expandvars(texto)).expanduser()
    candidatas = [ruta] if ruta.is_absolute() else []
    if not ruta.is_absolute():
        partes = [p for p in re.split(r"[\\/]+", texto) if p]
        conocida = pc.carpeta(partes[0]) if partes else None
        if conocida is not None:
            candidatas.append(conocida.joinpath(*partes[1:]))
        if partes:
            candidatas.append(archivos.casa().joinpath(*partes))
    for candidata in candidatas:
        try:
            es = candidata.is_dir()
        except OSError:
            es = False
        if es:
            return archivos._dentro(candidata)
    for candidata in candidatas:                  # si esta fuera o vetada, que se diga eso y no «no existe»
        archivos._dentro(candidata)
    raise Fallo(f"No encuentro la carpeta «{texto[:80]}». Tiene que existir y estar dentro de tu carpeta de "
                "usuario.", "PROYECTO_CARPETA", 404)


def _carpeta(p: dict) -> tuple[Path | None, str]:
    """La carpeta del proyecto si sigue valiendo y, si no, por que no."""
    if not p["carpeta"]:
        return None, ""
    try:
        real = archivos._dentro(Path(p["carpeta"]))
    except Fallo as fallo:
        return None, str(fallo)
    try:
        if real.is_dir():
            return real, ""
    except OSError:
        pass
    return None, "Esa carpeta ya no está donde estaba."


def _enlace(hijo) -> bool:
    """Si una entrada de carpeta apunta a otro sitio (un enlace o una union de Windows): no se sigue."""
    try:
        return hijo.is_symlink() or bool(getattr(hijo, "is_junction", lambda: False)())
    except OSError:
        return True


def _recientes(base: Path, tope: int = ARCHIVOS, segundos: float = SEGUNDOS) -> tuple[list[dict], bool]:
    """Los ultimos archivos tocados en la carpeta del proyecto, y si se ha mirado todo. No sigue
    enlaces, no entra en lo vetado y no pasa de un tiempo: una carpeta enorme no para la ventana."""
    limite, vistos, completo = time.monotonic() + segundos, 0, True
    hallados, pila = [], [(base, 0)]
    while pila and completo:
        actual, nivel = pila.pop()
        try:
            with os.scandir(actual) as hijos:
                for hijo in hijos:
                    nombre = hijo.name
                    if nombre.startswith((".", "~$")) or nombre.lower() in _BASURA or _enlace(hijo):
                        continue
                    vistos += 1
                    try:
                        if hijo.is_dir(follow_symlinks=False):
                            if nombre.lower() not in archivos.SALTA and nivel < FONDO:
                                pila.append((Path(hijo.path), nivel + 1))
                        elif hijo.is_file(follow_symlinks=False):
                            dato = hijo.stat(follow_symlinks=False)
                            hallados.append((dato.st_mtime, hijo.path, dato.st_size))
                    except OSError:
                        continue
        except OSError:
            continue
        if vistos > MIRA or time.monotonic() > limite:
            completo = False
    hallados.sort(reverse=True)
    out = []
    for cuando, ruta, pesa in hallados[:tope]:
        relativa = Path(ruta).relative_to(base)
        out.append({"nombre": relativa.name, "donde": str(relativa.parent) if relativa.parent != Path(".") else "",
                    "rel": relativa.as_posix(), "cuando": cuando, "kb": max(1, pesa // 1024),
                    "fecha": time.strftime("%d/%m/%Y", time.localtime(cuando))})
    return out, completo


# ───── Decirlos ──────────────────────────────────────────────────────────
def describe(p: dict, hoy: dt.date, cuenta: dict | None = None) -> str:
    """Un proyecto en una linea: quien es el cliente, como esta, cuando se entrega y que tiene pendiente."""
    partes = [f"n.º {p['id']}: {p['nombre']}" + (f" ({p['codigo']})" if p["codigo"] else "")]
    if p["cliente"]:
        partes.append("cliente " + p["cliente"])
    partes.append(ESTADOS[p["estado"]])
    if p["entrega"] and p["estado"] != "cerrado":
        partes.append(_plazo(p["entrega"], hoy))
    if cuenta and cuenta["pendientes"]:
        partes.append(_numeros(cuenta["pendientes"], "tarea pendiente", "tareas pendientes")
                      + (f", {_numeros(cuenta['vencidas'], 'vencida', 'vencidas')}" if cuenta["vencidas"] else ""))
    return " · ".join(partes)


def mira(cerrados=None, ahora: dt.datetime | None = None) -> str:
    """La lista de proyectos, para decirla: los que estan en marcha primero. Los cerrados, solo si se piden."""
    hoy = (ahora or dt.datetime.now()).date()
    todos = sorted(_todo()["proyectos"], key=_orden)
    if not todos:
        return "No hay ningún proyecto apuntado."
    reparto = _reparto(todos)
    a_la_vista = [p for p in todos if cerrados or p["estado"] != "cerrado"]
    callados = len(todos) - len(a_la_vista)
    cuantos = {estado: sum(1 for p in todos if p["estado"] == estado) for estado in ESTADOS}
    partes = [_numeros(cuantos["activo"], "proyecto en marcha", "proyectos en marcha") if cuantos["activo"]
              else "Ningún proyecto en marcha"]
    if cuantos["pausa"]:
        partes.append(f"{cuantos['pausa']} en pausa")
    if cuantos["cerrado"]:
        partes.append(_numeros(cuantos["cerrado"], "cerrado", "cerrados"))
    lineas = [", ".join(partes) + f" (hoy es {agenda.fecha_larga(hoy)})" + (":" if a_la_vista else ".")]
    lineas += ["- " + describe(p, hoy, _cuenta(reparto[p["id"]], hoy)) for p in a_la_vista[:LISTA]]
    if len(a_la_vista) > LISTA:
        lineas.append(f"… y {len(a_la_vista) - LISTA} más.")
    if callados:
        lineas.append(f"(Los {callados} cerrados no salen: pídelos con `cerrados`.)" if callados != 1
                      else "(El cerrado no sale: pídelo con `cerrados`.)")
    return "\n".join(lineas)


def ficha(cual, ahora: dt.datetime | None = None) -> str:
    """Un proyecto entero, para decirlo: sus datos, lo pendiente, lo proximo, la bitacora y sus archivos."""
    ahora = ahora or dt.datetime.now()
    hoy = ahora.date()
    todo = _todo()
    p = _halla(todo, cual)
    _apunta_ultimo(p["id"])
    suyas = _reparto(todo["proyectos"])[p["id"]]
    lineas = [f"Proyecto n.º {p['id']}: {p['nombre']}" + (f" (código {p['codigo']})" if p["codigo"] else "")
              + f" · {ESTADOS[p['estado']]} (hoy es {agenda.fecha_larga(hoy)})"]
    if p["cliente"]:
        lineas.append("Cliente: " + p["cliente"])
    if p["nota"]:
        lineas.append("Qué es: " + p["nota"])
    lineas.append("Entrega: " + (_plazo(p["entrega"], hoy).removeprefix("entrega ").removeprefix("la entrega ")
                                 if p["entrega"] else "sin fecha."))
    gente = _gente(p)
    if gente:
        lineas.append("Gente: " + "; ".join(_quien(c) for c in gente) + ".")
    pendientes = sorted((t for t in suyas if not t["hecha"]), key=tareas._orden)
    cuenta = _cuenta(suyas, hoy)
    if pendientes:
        lineas.append(_numeros(len(pendientes), "tarea pendiente", "tareas pendientes")
                      + (f", {_numeros(cuenta['vencidas'], 'vencida', 'vencidas')}" if cuenta["vencidas"] else "") + ":")
        lineas += ["- " + _sin_proyecto(tareas.describe(t, hoy)) for t in pendientes[:DE_TAREAS]]
        if len(pendientes) > DE_TAREAS:
            lineas.append(f"… y {len(pendientes) - DE_TAREAS} más.")
    else:
        lineas.append("No tiene tareas pendientes.")
    citas = _citas(p, ahora)
    if citas:
        lineas.append("Próximas citas que lo nombran:")
        lineas += [f"- n.º {c['id']}: " + agenda.describe(c, inicio.date()) for inicio, _fin, c in citas]
    else:
        lineas.append("No hay citas próximas que lo nombren.")
    notas = sorted(p["bitacora"], key=lambda a: (a["cuando"], a["id"]), reverse=True)
    if notas:
        lineas.append(f"Bitácora (las últimas {min(len(notas), DE_NOTAS)} de {len(notas)}):" if len(notas) > DE_NOTAS
                      else "Bitácora:")
        lineas += [f"- {time.strftime('%d/%m/%Y', time.localtime(a['cuando']))}: {a['texto']}" for a in notas[:DE_NOTAS]]
    base, por_que = _carpeta(p)
    if base is not None:
        archivos_, completo = _recientes(base)
        lineas.append(f"Carpeta: {base}")
        if archivos_:
            lineas.append("Lo último tocado en ella:")
            lineas += [f"- {a['rel']} · {a['fecha']}" for a in archivos_]
        elif completo:
            lineas.append("La carpeta está vacía.")
    elif p["carpeta"]:
        lineas.append(f"Carpeta: {p['carpeta']} — no se puede usar: {por_que}")
    return "\n".join(lineas)


def _sin_proyecto(linea: str) -> str:
    """La tarea dicha sin repetir de que proyecto es: en su ficha ya se sabe."""
    return re.sub(r" · proyecto «[^»]*»$", "", linea)


def dice(cual=None, cerrados=None) -> str:
    """Lo que ve Claude: sin decir cual, la lista; con un nombre o un numero, la ficha de ese."""
    return ficha(cual) if cual not in (None, "") and _palabras(cual) else mira(cerrados)


# ───── Apuntar, cambiar y borrar ─────────────────────────────────────────
def pon(nombre, cliente=None, codigo=None, entrega=None, nota=None, carpeta=None, gente=None,
        ahora: dt.datetime | None = None) -> str:
    """Apuntar un proyecto nuevo."""
    ahora = ahora or dt.datetime.now()
    hoy = ahora.date()
    dicho = _nombre(nombre)
    if not _palabras(dicho):
        raise Fallo("El proyecto necesita un nombre.", "PROYECTO_VACIO", 400)
    limite = _entrega(entrega, hoy) if entrega not in (None, "") else ""
    sitio = str(_resuelve(carpeta)) if carpeta not in (None, "") else ""
    personas = _personas(gente)
    with CERROJO:
        todo = _todo()
        if len(todo["proyectos"]) >= TOPE:
            raise Fallo(f"Ya hay {TOPE} proyectos: antes de apuntar otro hay que borrar alguno.", "PROYECTOS_LLENO", 409)
        marca = agenda._texto(codigo, CODIGO)
        _choca(todo, dicho, marca)
        nuevo = {"id": todo["siguiente"], "nombre": dicho, "codigo": marca, "cliente": agenda._texto(cliente, CLIENTE),
                 "nota": agenda._texto(nota, NOTA), "estado": "activo", "entrega": limite, "carpeta": sitio,
                 "gente": [c["id"] for c in personas][:GENTE], "bitacora": [], "creado": time.time()}
        todo["proyectos"].append(nuevo)
        todo["siguiente"] += 1
        _guarda(todo)
    _apunta_ultimo(nuevo["id"])
    suyas = _reparto(todo["proyectos"])[nuevo["id"]]
    ya = sum(1 for t in suyas if not t["hecha"])
    return "Proyecto apuntado, " + describe(nuevo, hoy) + "." + (
        f" Ya tenía {_numeros(ya, 'tarea pendiente', 'tareas pendientes')} con ese nombre: "
        + ("queda dentro." if ya == 1 else "quedan dentro.") if ya else "")


def cambia(cual, nombre=None, cliente=None, codigo=None, entrega=None, estado=None, nota=None, carpeta=None,
           mas_gente=None, menos_gente=None, ahora: dt.datetime | None = None) -> str:
    """Cambiar un proyecto: lo que no se dice (None) se queda como estaba; lo que se dice vacio, se quita."""
    ahora = ahora or dt.datetime.now()
    hoy = ahora.date()
    entran, salen = _personas(mas_gente), _personas(menos_gente)
    sitio = None if carpeta is None else str(_resuelve(carpeta)) if str(carpeta).strip() else ""
    antes = None
    with CERROJO:
        todo = _todo()
        p = _halla(todo, cual)
        nuevo_nombre, marca = p["nombre"], p["codigo"]
        if nombre is not None:
            nuevo_nombre = _nombre(nombre)
            if not _palabras(nuevo_nombre):
                raise Fallo("El proyecto no puede quedarse sin nombre.", "PROYECTO_VACIO", 400)
        if codigo is not None:
            marca = agenda._texto(codigo, CODIGO)
        _choca(todo, nuevo_nombre, marca, salvo=p)
        if nuevo_nombre != p["nombre"]:
            antes = p["nombre"]
        p["nombre"], p["codigo"] = nuevo_nombre, marca
        if cliente is not None:
            p["cliente"] = agenda._texto(cliente, CLIENTE)
        if nota is not None:
            p["nota"] = agenda._texto(nota, NOTA)
        if entrega is not None:
            p["entrega"] = _entrega(entrega, hoy)
        if estado is not None:
            p["estado"] = _estado(estado)
        if sitio is not None:
            p["carpeta"] = sitio
        vivos = {c["id"] for c in contactos._todo()["contactos"]}
        fuera = {c["id"] for c in salen}
        p["gente"] = [n for n in p["gente"] if n in vivos and n not in fuera]
        for c in entran:
            if c["id"] not in p["gente"]:
                p["gente"].append(c["id"])
        if len(p["gente"]) > GENTE:
            raise Fallo(f"En un proyecto caben {GENTE} personas.", "PROYECTO_GENTE", 409)
        _guarda(todo)
    if antes is not None:
        # Las tareas que decian el nombre de antes pasan a decir el nuevo: siguen siendo suyas.
        tareas.renombra_proyecto(antes, p["nombre"])
    _apunta_ultimo(p["id"])
    return "Cambiado, " + describe(p, hoy) + "."


def anota(cual, texto, ahora: dt.datetime | None = None) -> str:
    """Una nota en la bitacora del proyecto, con la fecha de ahora."""
    dicho = agenda._texto(texto, APUNTE, lineas=True)
    if not dicho:
        raise Fallo("La nota no dice nada.", "PROYECTO_NOTA", 400)
    cuando = (ahora.timestamp() if ahora else time.time())
    with CERROJO:
        todo = _todo()
        p = _halla(todo, cual)
        p["bitacora"].append({"id": max((a["id"] for a in p["bitacora"]), default=0) + 1, "cuando": cuando, "texto": dicho})
        _guarda(todo)
    _apunta_ultimo(p["id"])
    return f"Apuntado en la bitácora de «{p['nombre']}»."


def desanota(cual, nota) -> None:
    """Quitar una nota de la bitacora, por su numero. Solo lo hace la ventana, con un clic."""
    with CERROJO:
        todo = _todo()
        p = _halla(todo, cual)
        quedan = [a for a in p["bitacora"] if str(a["id"]) != str(nota).strip()]
        if len(quedan) == len(p["bitacora"]):
            raise Fallo("Esa nota ya no está.", "PROYECTO_NOTA", 404)
        p["bitacora"] = quedan
        _guarda(todo)


def detalle_quita(args: dict) -> str:
    """Lo que se ensena al pedir permiso para borrar un proyecto: cual es y que se pierde."""
    p = _halla(_todo(), args.get("proyecto"))
    notas = len(p["bitacora"])
    return (f"Borrar el proyecto n.º {p['id']}: {p['nombre']}"
            + (f" y su bitácora ({_numeros(notas, 'nota', 'notas')})" if notas else "") + ".\n"
            "Sus tareas, sus citas, sus contactos y los archivos de su carpeta no se tocan.")


def quita(cual) -> str:
    with CERROJO:
        todo = _todo()
        p = _halla(todo, cual)
        todo["proyectos"].remove(p)
        _guarda(todo)
    if _ULTIMO["n"] == p["id"]:
        _apunta_ultimo(None)
    return f"Borrado el proyecto n.º {p['id']}: {p['nombre']}. Sus tareas siguen en la lista."


# ───── Abrir su carpeta y sus archivos ───────────────────────────────────
def abre(cual, rel=None, al_tocar=None) -> str:
    """Abrir en el PC la carpeta del proyecto o, con `rel`, un archivo de dentro de ella. La ventana
    solo dice cual: de la carpeta del proyecto no se sale, y un programa no se lanza desde aqui."""
    p = _halla(_todo(), cual)
    base, por_que = _carpeta(p)
    if base is None:
        raise Fallo(por_que or "Este proyecto no tiene carpeta puesta.", "PROYECTO_CARPETA", 404)
    if rel in (None, ""):
        pc._lanza(str(base), "la carpeta del proyecto")
        return f"Abierta la carpeta de «{p['nombre']}»."
    destino = archivos._dentro(base / str(rel))
    if destino != base and base not in destino.parents:
        raise Fallo("Ese archivo no es de la carpeta del proyecto.", "RUTA_FUERA", 403)
    if not destino.exists():
        raise Fallo("Ese archivo ya no está.", "PROYECTO_ARCHIVO", 404)
    if destino.is_file() and destino.suffix.lower().lstrip(".") in correo.PELIGROSOS:
        raise Fallo("Eso puede ejecutar cosas: ábrelo tú desde su carpeta.", "PROYECTO_PROGRAMA", 403)
    pc._lanza(str(destino), destino.name)
    if al_tocar and destino.is_file():
        al_tocar(destino, "abierto")
    return f"Abierto {destino.name}."


def carpetas(ruta=None) -> dict:
    """Lo que ensena la ventana para elegir la carpeta de un proyecto: donde se esta, por donde se
    ha llegado y que carpetas hay dentro. No sale de la carpeta de usuario ni entra en lo vetado."""
    casa = archivos.casa()
    actual = casa if ruta in (None, "") else archivos._dentro(Path(str(ruta)))
    hijos = []
    try:
        if not actual.is_dir():
            raise Fallo("Esa carpeta ya no está.", "PROYECTO_CARPETA", 404)
        with os.scandir(actual) as dentro:
            for hijo in dentro:
                if hijo.name.startswith(".") or hijo.name.lower() in archivos.SALTA or _enlace(hijo):
                    continue
                try:
                    if hijo.is_dir(follow_symlinks=False):
                        hijos.append(hijo.name)
                except OSError:
                    continue
    except OSError as exc:
        raise Fallo(f"No se puede leer esa carpeta ({type(exc).__name__}).", "PROYECTO_CARPETA", 502) from exc
    hijos.sort(key=pc.plano)
    migas, paso = [{"nombre": "Tu carpeta", "ruta": str(casa)}], casa
    for parte in actual.relative_to(casa).parts:
        paso = paso / parte
        migas.append({"nombre": parte, "ruta": str(paso)})
    atajos = []
    for nombre, rotulo in (("escritorio", "Escritorio"), ("documentos", "Documentos"), ("descargas", "Descargas")):
        sitio = pc.carpeta(nombre)
        if sitio is not None:
            atajos.append({"nombre": rotulo, "ruta": str(sitio.resolve())})
    try:
        nubes = sorted(h for h in casa.iterdir() if h.name.lower().startswith("onedrive") and h.is_dir())
    except OSError:
        nubes = []
    atajos += [{"nombre": nube.name, "ruta": str(nube)} for nube in nubes[:3]]
    return {"ruta": str(actual), "nombre": migas[-1]["nombre"], "migas": migas,
            "sube": str(actual.parent) if actual != casa else "",
            "carpetas": [{"nombre": nombre, "ruta": str(actual / nombre)} for nombre in hijos[:CARPETAS]],
            "mas": max(0, len(hijos) - CARPETAS), "atajos": atajos}


# ───── Lo que ensena la ventana ──────────────────────────────────────────
def _fila(p: dict, suyas: list[dict], hoy: dt.date) -> dict:
    dias = (dt.date.fromisoformat(p["entrega"]) - hoy).days if p["entrega"] else None
    cuenta = _cuenta(suyas, hoy)
    return {"n": p["id"], "nombre": p["nombre"], "codigo": p["codigo"], "cliente": p["cliente"], "nota": p["nota"],
            "estado": p["estado"], "estado_dice": ESTADOS[p["estado"]], "entrega": p["entrega"], "dias": dias,
            "plazo": tareas._corto(p["entrega"], hoy), **cuenta,
            "atencion": _atencion(p, cuenta, dias)}


def _atencion(p: dict, cuenta: dict, dias) -> bool:
    """Si un proyecto en marcha pide que se le mire: algo vencido, o la entrega encima o ya pasada."""
    return p["estado"] == "activo" and (cuenta["vencidas"] > 0 or (dias is not None and dias <= PRONTO))


def _cuando_nota(cuando: float, hoy: dt.date) -> str:
    """«hoy 18:05», «ayer», «24 dic», «24 dic 2025»."""
    momento = dt.datetime.fromtimestamp(cuando)
    dias = (momento.date() - hoy).days
    if dias == 0:
        return f"hoy {momento:%H:%M}"
    if dias == -1:
        return "ayer"
    corta = f"{momento.day} {agenda.MESES[momento.month - 1][:3]}"
    return corta + (f" {momento.year}" if momento.year != hoy.year else "")


def _ficha_vista(p: dict, suyas: list[dict], ahora: dt.datetime) -> dict:
    hoy = ahora.date()
    pendientes = sorted((t for t in suyas if not t["hecha"]), key=tareas._orden)
    hechas = sorted((t for t in suyas if t["hecha"]), key=lambda t: t["acabada"] or 0, reverse=True)[:HECHAS]
    base, por_que = _carpeta(p)
    archivos_, completo = _recientes(base) if base is not None else ([], True)
    notas = sorted(p["bitacora"], key=lambda a: (a["cuando"], a["id"]), reverse=True)
    return {**_fila(p, suyas, hoy),
            "entrega_larga": agenda.fecha_larga(dt.date.fromisoformat(p["entrega"])) if p["entrega"] else "",
            "tareas": [tareas._vista(t, hoy) for t in pendientes], "hechas": [tareas._vista(t, hoy) for t in hechas],
            "citas": [{"n": c["id"], "titulo": c["titulo"], "dia": inicio.date().isoformat(),
                       "hora": f"{inicio:%H:%M}" if c["hora"] else "", "lugar": c["lugar"],
                       "cuando": tareas._corto(inicio.date().isoformat(), hoy), "dicho": agenda.describe(c, inicio.date())}
                      for inicio, _fin, c in _citas(p, ahora)],
            "gente": [{"n": c["id"], "nombre": c["nombre"], "empresa": c["empresa"], "nota": c["nota"],
                       "correo": c["correo"], "telefono": c["telefono"]} for c in _gente(p)],
            "bitacora": [{"k": a["id"], "cuando": _cuando_nota(a["cuando"], hoy), "texto": a["texto"]}
                         for a in notas[:A_LA_VISTA]],
            "notas": len(notas),
            "carpeta": str(base) if base is not None else p["carpeta"], "carpeta_vale": base is not None,
            "carpeta_dice": por_que, "archivos": archivos_, "archivos_todos": completo}


def panel(elegido=None, visto=None, ahora: dt.datetime | None = None) -> dict:
    """Para el panel de la ventana: todos los proyectos en orden y la ficha de uno. De cual: el que
    LIV acaba de mirar o tocar si la ventana aun no lo sabia (`visto` es la ultima vez que supo); si
    no, el que la ventana tenia elegido; si no, el primero."""
    ahora = ahora or dt.datetime.now()
    hoy = ahora.date()
    lista = sorted(_todo()["proyectos"], key=_orden)
    reparto = _reparto(lista)
    por_numero = {p["id"]: p for p in lista}
    try:
        pedido = int(elegido)
    except (TypeError, ValueError):
        pedido = None
    cual = None
    if _ULTIMO["n"] in por_numero and str(visto) != str(_ULTIMO["vez"]):
        cual = por_numero[_ULTIMO["n"]]
    elif pedido in por_numero:
        cual = por_numero[pedido]
    elif pedido != 0 and lista:                   # 0 es la ficha en blanco, para apuntar uno nuevo
        cual = lista[0]
    gente = sorted(contactos._todo()["contactos"], key=lambda c: (agenda._plano(c["nombre"]), c["id"]))
    return {"proyectos": [_fila(p, reparto[p["id"]], hoy) for p in lista], "total": len(lista),
            "vez": _ULTIMO["vez"],
            "ficha": _ficha_vista(cual, reparto[cual["id"]], ahora) if cual else None,
            "contactos": [{"n": c["id"], "nombre": c["nombre"], "empresa": c["empresa"]} for c in gente]}


def resumen(ahora: dt.datetime | None = None) -> dict:
    """Para la pestana de la ventana: cuantos hay en marcha y cuantos piden atencion."""
    hoy = (ahora or dt.datetime.now()).date()
    lista = _todo()["proyectos"]
    reparto = _reparto(lista) if lista else {}
    filas = [_fila(p, reparto[p["id"]], hoy) for p in lista]
    return {"activos": sum(1 for f in filas if f["estado"] == "activo"),
            "atencion": sum(1 for f in filas if f["atencion"])}


_CAMPOS = ("nombre", "cliente", "codigo", "entrega", "nota")


def desde_ventana(dato: dict) -> dict:
    """Lo que se hace con un clic en el panel: apuntar un proyecto, cambiar sus datos, su estado, su
    gente o su carpeta, anadirle una tarea o una nota, o borrarlo. No pasa por Claude. Devuelve el
    panel como queda, con ese proyecto elegido."""
    n = dato.get("n")
    if isinstance(dato.get("pon"), dict):
        campos = dato["pon"]
        pon(*(campos.get(k) for k in _CAMPOS))
        n = _ULTIMO["n"]
    elif dato.get("quita"):
        quita(_solo_numero(n))
        n = None
    elif isinstance(dato.get("cambia"), dict):
        campos = dato["cambia"]
        cambia(_solo_numero(n), *(None if campos.get(k) is None else str(campos[k]) for k in _CAMPOS[:4]),
               None if campos.get("estado") is None else str(campos["estado"]),
               None if campos.get("nota") is None else str(campos["nota"]))
    elif dato.get("nota") is not None:
        anota(_solo_numero(n), dato.get("nota"))
    elif dato.get("nota_quita") is not None:
        desanota(_solo_numero(n), dato.get("nota_quita"))
    elif dato.get("tarea") is not None:
        p = _halla(_todo(), _solo_numero(n))
        tareas.pon(dato.get("tarea"), dato.get("para"), p["nombre"])
    elif dato.get("gente_pon") is not None:
        cambia(_solo_numero(n), mas_gente=[str(dato.get("gente_pon"))])
    elif dato.get("gente_quita") is not None:
        cambia(_solo_numero(n), menos_gente=[str(dato.get("gente_quita"))])
    elif dato.get("carpeta") is not None:
        cambia(_solo_numero(n), carpeta=str(dato.get("carpeta")))
    else:
        raise Fallo("No se entiende qué hacer con el proyecto.", "PROYECTO_ORDEN", 400)
    # Lo que se ha tocado con un clic es lo que la ventana ya tiene delante: no hay nada nuevo que ensenarle.
    return panel(n, _ULTIMO["vez"])


def _solo_numero(n) -> int:
    """Desde la ventana un proyecto se dice por su numero y nada mas: un clic no adivina nombres."""
    if isinstance(n, bool) or not isinstance(n, (int, str)):
        raise Fallo("Falta decir qué proyecto.", "PROYECTO_CUAL", 400)
    try:
        return int(n)
    except ValueError:
        raise Fallo("Falta decir qué proyecto.", "PROYECTO_CUAL", 400) from None
