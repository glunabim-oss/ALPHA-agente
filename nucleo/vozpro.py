"""La voz profesional: una voz de estudio, por internet y de pago (ElevenLabs).

Es opcional y la pone la persona con su propia clave. Con ella, cada frase que
LIV dice viaja a ElevenLabs y vuelve en audio; lo que la persona dice no va
alli. Si falla, habla la voz que ya habia (la del navegador o la del PC) y se
dice por que: muda no se queda.

La peticion sigue la referencia oficial (elevenlabs.io/docs/api-reference):
  POST /v1/text-to-speech/{voice_id}?output_format=...   cabecera xi-api-key
  GET  /v2/voices      las voces de la cuenta
  GET  /v1/models      los modelos que la cuenta puede usar
  GET  /v1/user/subscription   lo gastado en este periodo y el tope del plan
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from . import lugar
from .errores import Fallo
from .habla import MARCA, sin_marcas

BASE = "https://api.elevenlabs.io"
# Por orden de preferencia: los pensados para conversar (rapidos y a mitad de
# precio que los de estudio). Se usa el primero que la cuenta tenga.
MODELOS = ("eleven_v4_turbo", "eleven_v3_conversational", "eleven_flash_v2_5")
FORMATO = "mp3_44100_128"        # el que admiten todos los planes
PLAZO = 20                       # segundos por frase: mas que eso ya no es conversar
INTENTOS = 2                     # fallos seguidos antes de dejar de insistir en la sesion
MUESTRA = "Hola. Así sueno con esta voz. ¿Te gusta?"
# La misma, dicha como habla una persona: es lo que se oye con el tono natural.
MUESTRA_VIVA = "Mm… a ver. Hola, así sueno con esta voz. [chuckles] ¿Qué te parece?"
# Como habla. Cada tono es una indicacion que el modelo de voz interpreta y cuanto se sujeta a
# la voz tal cual es (stability: mas alto, menos efusiva). «natural» es como una persona
# tranquila: relajada, sin sujetar la voz, y con lo que LIV escribe dicho como se habla (dudas,
# pausas, alguna risa). Sin cansancio ni pausas largas: eso la deja con sueno.
TONOS = {"natural": ("[relaxed]", None), "": ("", None), "tranquila": ("[calm]", 0.6),
         "suave": ("[softly]", 0.65)}
PARTIDA = "natural"              # sin haber elegido nada, habla asi
# Los modelos que interpretan la indicacion. Los demas la leerian en alto: a esos no se les manda.
CON_INDICACIONES = ("eleven_v4_turbo", "eleven_v3_conversational", "eleven_v4", "eleven_v3")

ESTADO = {"porque": "", "fallos": 0, "sin_tono": ""}
FRESCO = 45                      # segundos que vale la cuenta ya pedida: no se pregunta a cada frase
CUENTA = {"cuando": 0.0, "dato": None, "vetada": False}


# ───── La clave ───────────────────────────────────────────────────────────

def hay_clave() -> bool:
    try:
        return bool(lugar.CLAVE_VOZ.read_text(encoding="utf-8").strip())
    except OSError:
        return False


def _clave() -> str:
    try:
        return lugar.CLAVE_VOZ.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _pulida(valor) -> str:
    valor = "".join(str(valor or "").split())
    if not valor:
        raise Fallo("La clave esta vacia.", "CLAVE_VACIA", 400)
    if valor.startswith("sk-ant-"):
        raise Fallo("Esa es la clave de Claude. Aqui va la de ElevenLabs: se crea en "
                    "elevenlabs.io, en Developers, API Keys.", "CLAVE_VOZ_RARA", 400)
    if len(valor) < 20:
        raise Fallo("Eso no parece una clave de ElevenLabs: es mas larga.", "CLAVE_VOZ_RARA", 400)
    return valor


# ───── Hablar con ElevenLabs ──────────────────────────────────────────────

def _dicho(cuerpo: bytes) -> tuple[str, str]:
    """Lo que ElevenLabs dice de un fallo: (estado, mensaje). Vacio si no se entiende."""
    try:
        dato = json.loads(cuerpo.decode("utf-8", "replace"))
    except ValueError:
        return "", ""
    detalle = dato.get("detail") if isinstance(dato, dict) else None
    if isinstance(detalle, dict):
        return str(detalle.get("status") or ""), " ".join(str(detalle.get("message") or "").split())[:240]
    if isinstance(detalle, str):
        return "", " ".join(detalle.split())[:240]
    if isinstance(detalle, list):
        # Un dato mal puesto: ElevenLabs dice cual y por que, uno por linea.
        dichos = []
        for uno in detalle[:3]:
            if isinstance(uno, dict):
                donde = ".".join(str(p) for p in (uno.get("loc") or []) if p != "body")
                dichos.append((donde + ": " if donde else "") + str(uno.get("msg") or ""))
        return "", " ".join(" · ".join(dichos).split())[:240]
    return "", ""


def _traduce(codigo: int, cuerpo: bytes) -> Fallo:
    estado, mensaje = _dicho(cuerpo)
    junto = (estado + " " + mensaje).lower()
    if "quota" in junto or "credit" in junto:
        return Fallo("Se han acabado los caracteres de tu plan de ElevenLabs. " + mensaje,
                     "VOZ_SIN_SALDO", 402)
    if "missing the permission" in junto or "missing_permissions" in junto:
        # La clave vale, pero se creo con permisos sueltos y este no lo tiene.
        return Fallo("A tu clave de ElevenLabs le falta un permiso para esto. En elevenlabs.io, en "
                     "Developers, API Keys, edita la clave y dale acceso a todo (o al menos a Voces, "
                     "Texto a voz y ElevenAgents), o crea otra sin restricciones. " + mensaje,
                     "CLAVE_VOZ_PERMISO", 403)
    if codigo == 401:
        return Fallo("ElevenLabs no acepta esa clave. Copiala entera desde elevenlabs.io "
                     "(Developers, API Keys) y pegala otra vez. " + mensaje, "CLAVE_VOZ_MALA", 401)
    if codigo in (402, 403):
        return Fallo("Tu plan de ElevenLabs no permite esto. " + mensaje, "VOZ_PLAN", codigo)
    if codigo == 404:
        return Fallo("Esa voz o ese modelo ya no esta en tu cuenta de ElevenLabs. " + mensaje,
                     "VOZ_FALTA", 404)
    if codigo == 429:
        return Fallo("ElevenLabs va saturado o has llegado a tu limite. " + mensaje, "VOZ_LLENA", 429)
    if codigo >= 500:
        return Fallo("ElevenLabs ha fallado por su lado.", "VOZ_CAIDA", 502)
    return Fallo(f"ElevenLabs ha rechazado la peticion ({codigo}). " + mensaje, "VOZ_RECHAZA", 502)


def _pide(metodo: str, ruta: str, clave: str, cuerpo: dict | None = None, plazo: float = 0) -> bytes:
    """Una peticion. Devuelve los bytes de la respuesta, o lanza un Fallo que se puede ensenar."""
    plazo = plazo or PLAZO
    datos = json.dumps(cuerpo, ensure_ascii=False).encode("utf-8") if cuerpo is not None else None
    cabeceras = {"xi-api-key": clave, "Accept": "*/*", "User-Agent": "LIV"}
    if datos is not None:
        cabeceras["Content-Type"] = "application/json"
    peticion = urllib.request.Request(BASE + ruta, data=datos, headers=cabeceras, method=metodo)
    try:
        with urllib.request.urlopen(peticion, timeout=plazo) as respuesta:
            return respuesta.read()
    except urllib.error.HTTPError as exc:
        raise _traduce(exc.code, exc.read() or b"") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        if isinstance(exc, TimeoutError) or "timed out" in str(exc).lower():
            raise Fallo(f"ElevenLabs ha tardado mas de {plazo:g} segundos en contestar.",
                        "VOZ_TARDE", 504) from None
        raise Fallo("No hay conexion con ElevenLabs. Comprueba internet.", "VOZ_SIN_RED", 503) from None


# ───── Las voces y el modelo ──────────────────────────────────────────────

GENERO = {"female": "mujer", "male": "hombre", "neutral": "neutra"}
DISENADA = "generated"           # la categoria de las voces hechas con Voice Design, a partir de una descripcion


def _espanola(voz: dict) -> bool:
    etiquetas = voz.get("labels") or {}
    if str(etiquetas.get("language") or "").lower() in ("es", "spa", "spanish", "español", "espanol"):
        return True
    return any(str((v or {}).get("language") or "").lower() == "es"
               for v in (voz.get("verified_languages") or []))


def _vale(voz: dict) -> int:
    """Cuanto encaja una voz con LIV: en espanol, de mujer, y antes las de la persona."""
    etiquetas = voz.get("labels") or {}
    puntos = 0
    if _espanola(voz):
        puntos += 50
    if str(etiquetas.get("gender") or "").lower() == "female":
        puntos += 20
    categoria = str(voz.get("category") or "")
    if categoria == DISENADA:
        puntos += 100                              # la que la persona ha disenado a su gusto, la primera
    elif categoria not in ("", "premade"):
        puntos += 5                                # las que la persona ha anadido o clonado
    return puntos


def _resumida(voz: dict) -> dict:
    etiquetas = voz.get("labels") or {}
    genero = GENERO.get(str(etiquetas.get("gender") or "").lower(), "")
    partes = ["diseñada por ti" if str(voz.get("category") or "") == DISENADA else "",
              genero, "en español" if _espanola(voz) else "",
              str(etiquetas.get("accent") or ""), str(etiquetas.get("descriptive") or etiquetas.get("description") or "")]
    return {"id": str(voz.get("voice_id") or ""), "nombre": str(voz.get("name") or "sin nombre")[:60],
            "detalle": " · ".join(p for p in partes if p)[:80]}


def voces(clave: str = "") -> list[dict]:
    """Las voces de la cuenta, la que mejor encaja primero."""
    crudo = _pide("GET", "/v2/voices?" + urllib.parse.urlencode({"page_size": 100}), clave or _clave())
    try:
        lista = json.loads(crudo.decode("utf-8")).get("voices") or []
    except (ValueError, AttributeError):
        raise Fallo("ElevenLabs ha contestado algo que no entiendo al pedir las voces.",
                    "VOZ_RARA", 502) from None
    lista = [v for v in lista if isinstance(v, dict) and v.get("voice_id")]
    lista.sort(key=_vale, reverse=True)            # el orden es estable: a igualdad, el de ElevenLabs
    return [_resumida(v) for v in lista]


def _modelo(clave: str) -> str:
    """El mejor modelo para conversar que esa cuenta tenga. Vacio: el que ElevenLabs ponga."""
    try:
        lista = json.loads(_pide("GET", "/v1/models", clave).decode("utf-8"))
    except (Fallo, ValueError):
        return MODELOS[-1]                         # el de siempre: lo tienen todas las cuentas
    sirven = {str(m.get("model_id")) for m in lista
              if isinstance(m, dict) and m.get("can_do_text_to_speech", True)}
    for nombre in MODELOS:
        if nombre in sirven:
            return nombre
    return ""


# ───── Guardar, elegir, quitar ────────────────────────────────────────────

def _ajustes() -> dict:
    got = lugar.ajustes().get("voz_pro")
    return got if isinstance(got, dict) else {}


def guarda_clave(valor: str) -> dict:
    """Comprueba la clave pidiendo las voces, y deja elegida la que mejor encaja."""
    valor = _pulida(valor)
    lista = voces(valor)                           # si la clave no vale, aqui salta y no se guarda
    if not lista:
        raise Fallo("Esa cuenta de ElevenLabs no tiene ninguna voz.", "VOZ_NINGUNA", 409)
    try:
        lugar.AGENTE.mkdir(parents=True, exist_ok=True)
        lugar.CLAVE_VOZ.write_text(valor, encoding="utf-8")
    except OSError as exc:
        raise Fallo(f"No se ha podido guardar la clave ({type(exc).__name__}).",
                    "CLAVE_DISCO", 500) from exc
    antes = _ajustes()
    elegida = next((v for v in lista if v["id"] == antes.get("voz")), lista[0])
    nueva = {"voz": elegida["id"], "nombre": elegida["nombre"], "modelo": _modelo(valor)}
    if isinstance(antes.get("tono"), str):
        nueva["tono"] = antes["tono"]              # como habla no depende de la clave
    lugar.ajusta(voz_pro=nueva)
    ESTADO.update(porque="", fallos=0, sin_tono="")
    CUENTA.update(cuando=0.0, dato=None, vetada=False)   # otra clave puede ser otra cuenta
    return {"voces": lista}


def quita_clave() -> dict:
    CUENTA.update(cuando=0.0, dato=None, vetada=False)
    try:
        lugar.CLAVE_VOZ.unlink()
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise Fallo(f"No se ha podido borrar la clave ({type(exc).__name__}).",
                    "CLAVE_DISCO", 500) from exc
    ESTADO.update(porque="", fallos=0)
    return {}


def elige(voz_id: str) -> dict:
    lista = voces()
    elegida = next((v for v in lista if v["id"] == str(voz_id)), None)
    if elegida is None:
        raise Fallo("Esa voz no esta en tu cuenta de ElevenLabs.", "VOZ_FALTA", 404)
    lugar.ajusta(voz_pro={**_ajustes(), "voz": elegida["id"], "nombre": elegida["nombre"]})
    ESTADO.update(porque="", fallos=0, sin_tono="")
    return {"voces": lista}


# ───── Como habla ─────────────────────────────────────────────────────

def tono() -> str:
    """Como habla: «natural» (de partida), «» (tal cual), «tranquila» o «suave»."""
    dicho = _ajustes().get("tono")
    return dicho if isinstance(dicho, str) and dicho in TONOS else PARTIDA


def firmeza():
    """Cuanto se sujeta la voz a como es (stability), o None si no se sujeta."""
    return TONOS[tono()][1]


def hablada() -> bool:
    """Si lo que LIV escribe lo va a decir, con el tono natural, una voz que interpreta
    indicaciones: entonces puede escribirlo como se habla, con dudas, pausas y alguna risa."""
    return (activa() and tono() == PARTIDA and str(_ajustes().get("modelo") or "") in CON_INDICACIONES
            and not ESTADO["sin_tono"] and ESTADO["fallos"] < INTENTOS)


def ritmo() -> float:
    """A que ritmo habla. Manda lo que la persona puso en la barra; si no la ha tocado, la voz
    de ElevenLabs con el tono natural va a su paso (x1), que es como habla una persona."""
    if "velocidad" not in lugar.ajustes() and hay_clave() and tono() == PARTIDA:
        return 1.0
    return lugar.velocidad()


def entona(cual) -> None:
    cual = str(cual or "")
    if cual not in TONOS:
        raise Fallo("No conozco ese tono de voz.", "VOZ_TONO", 400)
    lugar.ajusta(voz_pro={**_ajustes(), "tono": cual})
    ESTADO.update(porque="", fallos=0, sin_tono="")


def _calmada(texto: str) -> str:
    """Sin exclamaciones: son lo que mas empuja a una voz a sonar efusiva."""
    texto = re.sub(r"\?!+|!+\?", "?", texto.replace("¡", ""))
    texto = re.sub(r"!+\.?", ".", texto)
    return re.sub(r"\.(\s*[,;:])", r"\1", texto).strip()


# ───── Decir una frase ────────────────────────────────────────────────────

def activa() -> bool:
    return hay_clave() and bool(_ajustes().get("voz"))


# ───── Lo gastado ─────────────────────────────────────────────────────

def _entero(valor) -> int:
    try:
        return max(0, int(valor))
    except (TypeError, ValueError):
        return 0


def consumo(fresco: bool = False) -> dict:
    """Lo gastado en la cuenta de ElevenLabs en este periodo, tal como lo cuenta ElevenLabs.

    Son creditos, no dinero: la voz profesional y la conversacion fluida gastan de
    la misma bolsa. `fresco` salta la cuenta guardada (al colgar una conversacion).
    """
    clave = _clave()
    if not clave:
        raise Fallo("No hay clave de ElevenLabs puesta.", "VOZ_SIN_CLAVE", 409)
    sin_permiso = Fallo("Tu clave de ElevenLabs no tiene permiso para ver el consumo (user_read). En "
                        "elevenlabs.io, en Developers, API Keys, edita la clave y dale acceso a todo, "
                        "o añade el de lectura de usuario.", "CLAVE_VOZ_PERMISO", 403)
    if not fresco and time.monotonic() - CUENTA["cuando"] < FRESCO:
        if CUENTA["dato"] is not None:
            return CUENTA["dato"]
        if CUENTA["vetada"]:                       # no va a cambiar sola: no se insiste a cada frase
            raise sin_permiso
    try:
        crudo = _pide("GET", "/v1/user/subscription", clave)
    except Fallo as exc:
        if exc.code == "CLAVE_VOZ_PERMISO":
            CUENTA.update(cuando=time.monotonic(), dato=None, vetada=True)
            raise sin_permiso from None
        raise
    try:
        dato = json.loads(crudo.decode("utf-8", "replace"))
    except ValueError:
        dato = None
    if not isinstance(dato, dict) or "character_count" not in dato:
        raise Fallo("ElevenLabs ha contestado algo que no entiendo al pedir el consumo.", "VOZ_RARA", 502)
    de_mas = dato.get("current_overage") if isinstance(dato.get("current_overage"), dict) else {}
    try:
        extra = max(0.0, float(de_mas.get("amount") or 0))
    except (TypeError, ValueError):
        extra = 0.0
    cuenta = {"usados": _entero(dato.get("character_count")), "tope": _entero(dato.get("character_limit")),
              "vuelve": _entero(dato.get("next_character_count_reset_unix")),
              "plan": str(dato.get("tier") or "")[:40],
              "de_mas": round(extra, 2), "moneda": str(dato.get("currency") or "usd")[:8]}
    CUENTA.update(cuando=time.monotonic(), dato=cuenta, vetada=False)
    return cuenta


def _frase(texto: str, voz_id: str, modelo: str, clave: str, cual: str = "") -> bytes:
    indicacion, firme = TONOS.get(cual, TONOS[""])
    entiende = modelo in CON_INDICACIONES
    if not entiende:
        texto = sin_marcas(texto)                  # este modelo las diria en alto
    if cual:
        texto = _calmada(texto)
        if indicacion and entiende and not MARCA.match(texto):
            # No se ve ni se oye: le dice como decirlo. Si la frase ya trae la suya, manda esa.
            texto = indicacion + " " + texto
    cuerpo = {"text": texto}
    if modelo:
        cuerpo["model_id"] = modelo
        cuerpo["language_code"] = "es"             # numeros y fechas, leidos en espanol
    if firme is not None:
        cuerpo["voice_settings"] = {"stability": firme}
    ruta = ("/v1/text-to-speech/" + urllib.parse.quote(voz_id, safe="")
            + "?" + urllib.parse.urlencode({"output_format": FORMATO}))
    audio = _pide("POST", ruta, clave, cuerpo)
    if len(audio) < 200:
        raise Fallo("ElevenLabs ha devuelto un audio vacio.", "VOZ_VACIA", 502)
    return audio


def _entonada(texto: str, voz_id: str, modelo: str, clave: str) -> bytes:
    """La frase con el tono elegido. Si ElevenLabs no admite el ajuste, la dice tal cual."""
    cual = tono()
    if cual and not ESTADO["sin_tono"]:
        try:
            return _frase(texto, voz_id, modelo, clave, cual)
        except Fallo as exc:
            if exc.code != "VOZ_RECHAZA":
                raise
            ESTADO["sin_tono"] = str(exc)          # en esta sesion no se vuelve a pedir asi
    return _frase(texto, voz_id, modelo, clave)


def prueba(voz_id: str = "") -> bytes:
    """Una frase de muestra con esa voz, para oirla antes de elegirla. Cuesta entre 40 y 80 letras."""
    ahora = _ajustes()
    modelo = str(ahora.get("modelo") or "")
    viva = tono() == PARTIDA and modelo in CON_INDICACIONES and not ESTADO["sin_tono"]
    return _entonada(MUESTRA_VIVA if viva else MUESTRA, str(voz_id or ahora.get("voz") or ""), modelo, _clave())


def di(texto: str):
    """El audio de una frase, o None si no hay voz profesional o ha fallado.

    None quiere decir «que hable la voz de antes». El motivo queda en ESTADO, y
    tras INTENTOS fallos seguidos no se insiste mas en la sesion: cada intento
    fallido es una espera antes de oir la respuesta.
    """
    texto = " ".join(str(texto or "").split())[:1200]
    if not texto or not activa() or ESTADO["fallos"] >= INTENTOS:
        return None
    ahora = _ajustes()
    try:
        audio = _entonada(texto, str(ahora["voz"]), str(ahora.get("modelo") or ""), _clave())
    except Fallo as exc:
        ESTADO.update(porque=str(exc), fallos=ESTADO["fallos"] + 1)
        return None
    ESTADO.update(porque="", fallos=0)
    return audio


def estado() -> dict:
    ahora = _ajustes()
    return {"clave": hay_clave(), "activa": activa(), "voz": str(ahora.get("voz") or ""),
            "nombre": str(ahora.get("nombre") or ""), "modelo": str(ahora.get("modelo") or ""),
            "porque": ESTADO["porque"],
            # Como habla: el tono elegido, si el modelo interpreta la indicacion, y si lo han rechazado.
            "tono": tono(), "indica": str(ahora.get("modelo") or "") in CON_INDICACIONES,
            "tono_fuera": ESTADO["sin_tono"]}
