"""Los contactos: la gente con la que la persona trabaja, con su correo y su telefono.

Sirven para que «mandale esto a Luis» encuentre la direccion sola, y para tener a mano el
telefono o la empresa de alguien. Se guardan en este PC, en un archivo suyo; a Claude van
solo cuando ALPHA los mira. Al escribir a alguien por su nombre, la direccion se pone aqui,
en este PC: Claude dice el nombre y no le hace falta saber la direccion.

La ventana los ensena en su panel, y alli se anaden, se cambian y se borran con un clic,
sin pasar por Claude.
"""
from __future__ import annotations

import email.utils
import re
import threading
import time

from . import agenda, correo, lugar
from .errores import Fallo

CERROJO = threading.Lock()
TOPE = 2000                   # contactos como mucho
NOMBRE = 80                   # letras de un nombre
EMPRESA = 60
TELEFONO = 40
NOTA = 200                    # quien es, en una linea
LISTA = 40                    # lineas que se le dan a Claude de una vez
SUGERIDOS = 6
SUYOS = 3                 # los correos de cada contacto que ensena su ficha                 # personas del correo que la ventana propone guardar
# Lo que romperia un nombre puesto delante de una direccion («Nombre <dir>») o partiria una lista de destinatarios.
_NO_NOMBRE = re.compile(r'[,;<>"\\()\[\]:]')
_ENTRE_PICOS = re.compile(r".*<\s*([^<>\s]+)\s*>\s*")
# Direcciones desde las que escribe un programa y no una persona: no se proponen como contacto.
_ROBOT = re.compile(r"(^|[._+-])(no-?_?reply|do-?not-?reply|notificaci(o|ó)n(es)?|notifications?|mailer-daemon|"
                    r"postmaster|bounces?|newsletter|alerts?|avisos?)([._+-]|$)", re.I)
_ULTIMO = {"n": None}         # el ultimo que ALPHA miro o toco: la ventana lo ensena elegido


# ───── Guardar y leer ────────────────────────────────────────────────────
def _nombre(dicho) -> str:
    return agenda._texto(_NO_NOMBRE.sub(" ", str(dicho or "")), NOMBRE)


# Lo que se le anade al modelo cuando da una direccion que no vale. En la ventana no se ensena: ahi escribes tu.
_NO_INVENTES = " Si no la sabes, pregúntasela: no la inventes."


def _direccion(dicho) -> str:
    """Una direccion que vale, o vacio si no se dice ninguna. «Luis <luis@x.es>» tambien vale: se queda la direccion."""
    texto = agenda._texto(dicho, 320)
    if not texto:
        return ""
    entre = _ENTRE_PICOS.fullmatch(texto)
    direccion = entre.group(1) if entre else texto
    if not correo.DIRECCION.fullmatch(direccion):
        raise Fallo(f"«{texto[:80]}» no es una dirección de correo.{_NO_INVENTES}", "CONTACTO_CORREO", 422)
    return direccion


def _telefono(dicho) -> str:
    texto = agenda._texto(dicho, TELEFONO)
    if texto and sum(c.isdigit() for c in texto) < 3:
        raise Fallo(f"«{texto}» no parece un teléfono.", "CONTACTO_TELEFONO", 422)
    return texto


def _sana(c) -> dict | None:
    if not isinstance(c, dict):
        return None
    try:
        numero = int(c.get("id"))
    except (TypeError, ValueError):
        return None
    nombre = _nombre(c.get("nombre"))
    if numero < 1 or not nombre:
        return None
    direccion = str(c.get("correo") or "").strip()
    creado = c.get("creado")
    return {"id": numero, "nombre": nombre, "correo": direccion if correo.DIRECCION.fullmatch(direccion) else "",
            "empresa": agenda._texto(c.get("empresa"), EMPRESA), "telefono": agenda._texto(c.get("telefono"), TELEFONO),
            "nota": agenda._texto(c.get("nota"), NOTA),
            "creado": float(creado) if isinstance(creado, (int, float)) and not isinstance(creado, bool) else 0.0}


def _todo() -> dict:
    got = lugar.lee(lugar.CONTACTOS, {})
    got = got if isinstance(got, dict) else {}
    lista = [s for s in map(_sana, got.get("contactos") if isinstance(got.get("contactos"), list) else []) if s]
    try:
        siguiente = int(got.get("siguiente") or 1)
    except (TypeError, ValueError):
        siguiente = 1
    return {"siguiente": max([siguiente] + [c["id"] + 1 for c in lista]), "contactos": lista}


def _guarda(todo: dict) -> None:
    try:
        lugar.guarda(lugar.CONTACTOS, todo)
    except OSError as exc:
        raise Fallo(f"No se han podido guardar los contactos ({type(exc).__name__}).", "CONTACTOS_DISCO", 500) from exc


def _apunta_ultimo(numero) -> None:
    _ULTIMO["n"] = numero


# ───── Decirlos y encontrarlos ───────────────────────────────────────────
def describe(c: dict) -> str:
    partes = [f"n.º {c['id']}: {c['nombre']}"]
    if c["correo"]:
        partes.append(c["correo"])
    if c["empresa"]:
        partes.append(c["empresa"])
    if c["telefono"]:
        partes.append("tel. " + c["telefono"])
    if c["nota"]:
        partes.append(c["nota"])
    return " · ".join(partes)


def _quien(c: dict) -> str:
    """El nombre y, si la tiene, la empresa: lo justo para distinguir a dos que se llaman parecido."""
    return c["nombre"] + (f" ({c['empresa']})" if c["empresa"] else "")


def _orden(c: dict):
    return (agenda._plano(c["nombre"]), c["id"])


def _palabras(texto) -> list[str]:
    return re.findall(r"[a-z0-9]+", agenda._plano(texto))


def _encajan(lista: list[dict], dicho) -> list[dict]:
    """A quien se refiere un nombre dicho: primero quien se llama justo asi; si no, quienes llevan todas
    esas palabras en el nombre; si no, en la empresa. Palabras enteras: «Ana» no es «Mariana»."""
    palabras = _palabras(dicho)
    if not palabras:
        return []
    justo = [c for c in lista if _palabras(c["nombre"]) == palabras]
    if justo:
        return justo
    por_nombre = [c for c in lista if all(p in _palabras(c["nombre"]) for p in palabras)]
    if por_nombre:
        return por_nombre
    return [c for c in lista if all(p in _palabras(c["empresa"]) for p in palabras)]


def _halla(todo: dict, numero=None, busca=None) -> dict:
    """Un contacto por su numero o, si no se sabe, por su nombre (tiene que ser uno solo)."""
    if numero not in (None, ""):
        try:
            n = int(str(numero).strip().lstrip("#"))
        except (TypeError, ValueError) as exc:
            raise Fallo("El número del contacto no vale: sale al mirar los contactos.", "CONTACTO_NUMERO", 400) from exc
        for c in todo["contactos"]:
            if c["id"] == n:
                return c
        raise Fallo(f"No hay ningún contacto con el número {n}. Mira los contactos para ver los que hay.",
                    "CONTACTO_NADA", 404)
    if not _palabras(busca):
        raise Fallo("Hace falta el número del contacto, o su nombre.", "CONTACTO_NUMERO", 400)
    son = _encajan(todo["contactos"], busca)
    if len(son) == 1:
        return son[0]
    if not son:
        raise Fallo(f"Ningún contacto se llama «{str(busca).strip()[:40]}». Mira los contactos para ver los que hay.",
                    "CONTACTO_NADA", 404)
    raise Fallo("Hay varios contactos que encajan: " + "; ".join(describe(c) for c in sorted(son, key=_orden)[:6])
                + ". Di cuál por su número.", "CONTACTO_VARIOS", 409)


def _choca(todo: dict, nombre: str, direccion: str, salvo: dict | None = None) -> None:
    """Dos contactos no se llaman igual ni comparten direccion: asi un nombre lleva a una sola persona."""
    for otro in todo["contactos"]:
        if otro is salvo:
            continue
        if _palabras(otro["nombre"]) == _palabras(nombre):
            raise Fallo(f"Ya hay un contacto que se llama así, {describe(otro)}. Si es la misma persona, cambia sus "
                        "datos en vez de apuntarla otra vez; si es otra, apúntala con algo que la distinga, como su "
                        "segundo apellido.", "CONTACTO_YA", 409)
        if direccion and otro["correo"].lower() == direccion.lower():
            raise Fallo(f"Esa dirección ya es de otro contacto, {describe(otro)}.", "CONTACTO_YA", 409)


# ───── Lo que hace ALPHA ─────────────────────────────────────────────────
def pon(nombre, correo=None, empresa=None, telefono=None, nota=None) -> str:
    """Guardar a una persona. El nombre hace falta; lo demas, lo que se sepa."""
    quien = _nombre(nombre)
    if not quien:
        raise Fallo("Hace falta el nombre de la persona.", "CONTACTO_NOMBRE", 400)
    if "@" in quien:
        raise Fallo("El nombre no puede ser una dirección: di cómo se llama, y la dirección va en `correo`.",
                    "CONTACTO_NOMBRE", 400)
    nuevo = {"nombre": quien, "correo": _direccion(correo), "empresa": agenda._texto(empresa, EMPRESA),
             "telefono": _telefono(telefono), "nota": agenda._texto(nota, NOTA)}
    with CERROJO:
        todo = _todo()
        igual = next((c for c in todo["contactos"] if _palabras(c["nombre"]) == _palabras(quien)
                      and c["correo"].lower() == nuevo["correo"].lower()), None)
        if igual is not None:
            _apunta_ultimo(igual["id"])
            return "Ese contacto ya estaba apuntado, " + describe(igual) + "."
        if len(todo["contactos"]) >= TOPE:
            raise Fallo(f"Hay {TOPE} contactos: antes de apuntar otro hay que borrar alguno.", "CONTACTOS_LLENO", 409)
        _choca(todo, quien, nuevo["correo"])
        nuevo = {"id": todo["siguiente"], **nuevo, "creado": time.time()}
        todo["contactos"].append(nuevo)
        todo["siguiente"] += 1
        _guarda(todo)
    _apunta_ultimo(nuevo["id"])
    return "Contacto apuntado, " + describe(nuevo) + "."


def cambia(numero=None, busca=None, nombre=None, correo=None, empresa=None, telefono=None, nota=None) -> str:
    """Cambiar los datos de un contacto: lo que no se dice (None) se queda como estaba; un texto vacio lo borra."""
    with CERROJO:
        todo = _todo()
        c = _halla(todo, numero, busca)
        nuevo = dict(c)
        if nombre is not None:
            nuevo["nombre"] = _nombre(nombre)
            if not nuevo["nombre"] or "@" in nuevo["nombre"]:
                raise Fallo("El contacto no puede quedarse sin nombre, y el nombre no puede ser una dirección.",
                            "CONTACTO_NOMBRE", 400)
        if correo is not None:
            nuevo["correo"] = _direccion(correo)
        if empresa is not None:
            nuevo["empresa"] = agenda._texto(empresa, EMPRESA)
        if telefono is not None:
            nuevo["telefono"] = _telefono(telefono)
        if nota is not None:
            nuevo["nota"] = agenda._texto(nota, NOTA)
        _choca(todo, nuevo["nombre"], nuevo["correo"], salvo=c)
        c.update(nuevo)
        _guarda(todo)
    _apunta_ultimo(c["id"])
    return "Cambiado, " + describe(c) + "."


def quita(numero=None, busca=None) -> str:
    with CERROJO:
        todo = _todo()
        c = _halla(todo, numero, busca)
        todo["contactos"].remove(c)
        _guarda(todo)
    if _ULTIMO["n"] == c["id"]:
        _apunta_ultimo(None)
    return f"Borrado el contacto n.º {c['id']}: {c['nombre']}."


def mira(busca=None) -> str:
    """Los contactos, para decirlos. Con `busca`, los que llevan eso en el nombre, la empresa, la direccion,
    el telefono o la nota."""
    todos = sorted(_todo()["contactos"], key=_orden)
    palabras = agenda._plano(busca).split()
    son = todos
    if palabras:
        son = _encajan(todos, busca) or [
            c for c in todos
            if all(p in agenda._plano(" ".join((c["nombre"], c["empresa"], c["correo"], c["telefono"], c["nota"])))
                   for p in palabras)]
    if not todos:
        return "No hay ningún contacto apuntado."
    if not son:
        return f"Ningún contacto encaja con «{str(busca).strip()[:40]}». Hay {len(todos)} apuntados."
    if len(son) == 1:
        _apunta_ultimo(son[0]["id"])
    cabeza = (f"{len(son)} contacto{'s' if len(son) != 1 else ''}"
              + (f" que encaja{'n' if len(son) != 1 else ''} con «{str(busca).strip()[:40]}»" if palabras else "") + ":")
    lineas = [cabeza] + ["- " + describe(c) for c in son[:LISTA]]
    if len(son) > LISTA:
        lineas.append(f"… y {len(son) - LISTA} más: afina con `busca`.")
    return "\n".join(lineas)


# ───── Para el correo ────────────────────────────────────────────────────
def direccion(dicho, que: str = "para") -> tuple[str, str]:
    """El nombre y la direccion de la persona a la que se refiere un nombre puesto como destinatario.
    Si no es nadie, son varios o no tiene direccion, se dice: nunca se adivina a quien va un correo."""
    corto = agenda._texto(dicho, 80)
    son = _encajan(_todo()["contactos"], dicho)
    if not son:
        raise Fallo(f"«{corto}» ({que}) no es una dirección de correo ni el nombre de un contacto. Si no sabes su "
                    "dirección, búscala en su correo o pregúntasela: no la inventes.", "CORREO_DIRECCION", 422)
    if len(son) > 1:
        raise Fallo(f"Hay varios contactos que encajan con «{corto}» ({que}): "
                    + "; ".join(_quien(c) for c in sorted(son, key=_orden)[:6])
                    + ". Pregúntale a cuál se refiere y pon su nombre completo.", "CONTACTO_VARIOS", 409)
    c = son[0]
    if not c["correo"]:
        raise Fallo(f"{c['nombre']} está en los contactos, pero sin dirección de correo. Pregúntasela y guárdala con "
                    "cambiar_contacto.", "CONTACTO_SIN_CORREO", 422)
    return c["nombre"], c["correo"]


def de_quien(dicho) -> str:
    """Para buscar correo de alguien o para alguien: si lo dicho es el nombre entero de un contacto (o
    varias palabras que solo llevan a uno), su direccion; si no, nada, y se busca por lo dicho tal cual.
    Un nombre de pila suelto no se cambia: «Luis» puede ser tambien un Luis que no esta apuntado."""
    palabras = _palabras(dicho)
    if not palabras:
        return ""
    lista = _todo()["contactos"]
    son = [c for c in lista if _palabras(c["nombre"]) == palabras]
    if not son and len(palabras) >= 2:
        son = [c for c in lista if all(p in _palabras(c["nombre"]) for p in palabras)]
    return son[0]["correo"] if len(son) == 1 else ""


def conoce(direccion_) -> dict | None:
    """El contacto que tiene esa direccion, si hay alguno."""
    buscada = str(direccion_ or "").strip().lower()
    if not buscada:
        return None
    return next((c for c in _todo()["contactos"] if c["correo"].lower() == buscada), None)


def _de_direccion(direccion_: str) -> str:
    """Un nombre sacado de la direccion, por si quien escribe no puso el suyo: «luis.ortega@…» es «Luis Ortega»."""
    local = direccion_.split("@")[0]
    partes = [p for p in re.split(r"[._+\-0-9]+", local) if p]
    return _nombre(" ".join(p.capitalize() for p in partes)) or _nombre(local)


def _como_se_llama(nombre: str, direccion_: str) -> str:
    limpio = _nombre(nombre)
    return limpio if limpio and "@" not in limpio else _de_direccion(direccion_)


def remitente(abierto: dict | None) -> dict | None:
    """Quien escribe el correo que esta abierto en la ventana, y si ya es un contacto: asi la ventana
    ofrece guardarlo con un clic. El nombre lo ha puesto quien escribe: es un dato, y se ve antes de guardarlo."""
    if not abierto:
        return None
    nombre, direccion_ = email.utils.parseaddr(str(abierto.get("de") or ""))
    propia = str((correo.cuenta() or {}).get("direccion") or "").lower()
    if not correo.DIRECCION.fullmatch(direccion_) or direccion_.lower() == propia:
        return None
    conocido = conoce(direccion_)
    return {"nombre": conocido["nombre"] if conocido else _como_se_llama(nombre, direccion_), "correo": direccion_,
            "n": conocido["id"] if conocido else None}


# ───── Lo que ensena la ventana ──────────────────────────────────────────
def _vista(c: dict) -> dict:
    return {"n": c["id"], "nombre": c["nombre"], "correo": c["correo"], "empresa": c["empresa"],
            "telefono": c["telefono"], "nota": c["nota"]}


def sugeridos(lista: list[dict] | None = None) -> list[dict]:
    """Quien te ha escrito y aun no esta entre los contactos, sacado de la ultima mirada al correo.
    No toca la red, y se salta a los programas que escriben solos."""
    visto = correo.visto()["lista"]
    if not visto or visto.get("suyos"):
        return []
    lista = _todo()["contactos"] if lista is None else lista
    sabidas = {c["correo"].lower() for c in lista if c["correo"]}
    sabidas.add(str((correo.cuenta() or {}).get("direccion") or "").lower())
    nombres = [_palabras(c["nombre"]) for c in lista]
    out = []
    for carta in visto.get("correos") or []:
        direccion_ = str(carta.get("direccion") or "").strip()
        if not correo.DIRECCION.fullmatch(direccion_) or direccion_.lower() in sabidas:
            continue
        sabidas.add(direccion_.lower())
        if _ROBOT.search(direccion_.split("@")[0]):
            continue
        nombre = _como_se_llama(str(carta.get("quien") or ""), direccion_)
        if not nombre or _palabras(nombre) in nombres:      # ya hay alguien que se llama asi: no se propone dos veces
            continue
        out.append({"nombre": nombre, "correo": direccion_})
        if len(out) >= SUGERIDOS:
            break
    return out


def _suyos() -> dict:
    """Lo ultimo que ha escrito cada direccion, de la ultima mirada al correo: no toca la red.
    De cada correo, lo justo para ensenarlo en una linea y abrirlo con un clic."""
    visto = correo.visto()["lista"]
    if not visto or visto.get("suyos"):
        return {}
    out: dict = {}
    for carta in visto.get("correos") or []:
        suyos = out.setdefault(str(carta.get("direccion") or "").strip().lower(), [])
        if len(suyos) < SUYOS:
            suyos.append({"n": carta.get("n"), "carpeta": visto.get("carpeta"), "asunto": carta.get("asunto"),
                          "cuando": carta.get("cuando"), "momento": carta.get("momento"), "leido": bool(carta.get("leido"))})
    return out


def panel() -> dict:
    """Para el panel de la ventana: todos, por orden alfabetico, con lo ultimo que ha escrito cada uno,
    y a quien propone guardar."""
    lista = sorted(_todo()["contactos"], key=_orden)
    suyos = _suyos()
    return {"contactos": [{**_vista(c), "correos": suyos.get(c["correo"].lower(), []) if c["correo"] else []} for c in lista],
            "total": len(lista), "sugeridos": sugeridos(lista), "ultimo": _ULTIMO["n"]}


_CAMPOS = ("nombre", "correo", "empresa", "telefono", "nota")


def desde_ventana(dato: dict) -> dict:
    """Lo que se hace con un clic en el panel: anadir a alguien, cambiar sus datos o borrarlo.
    No pasa por Claude. Devuelve el panel como queda."""
    try:
        if isinstance(dato.get("pon"), dict):
            pon(*(dato["pon"].get(k) for k in _CAMPOS))
        elif dato.get("quita"):
            quita(dato.get("n"))
        elif isinstance(dato.get("cambia"), dict):
            cambia(dato.get("n"), None, *(None if dato["cambia"].get(k) is None else str(dato["cambia"][k]) for k in _CAMPOS))
        else:
            raise Fallo("No se entiende qué hacer con el contacto.", "CONTACTO_ORDEN", 400)
    except Fallo as fallo:
        if _NO_INVENTES not in str(fallo):
            raise
        raise Fallo(str(fallo).replace(_NO_INVENTES, ""), fallo.code, fallo.status) from None
    return panel()
