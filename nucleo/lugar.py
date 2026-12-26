"""Donde guarda LIV sus cosas. Todo en la carpeta del usuario, nada en el programa."""
import json
import os
import sys
import threading
import time
from pathlib import Path

ANTES = "ALPHA"                           # como se llamaba LIV hasta la version 0.13


def casa(base: Path | str | None = None) -> Path:
    """La carpeta de LIV dentro de la del usuario: GELA\\LIV.

    Pero LIV se llamo ALPHA, y quien ya la tenia guarda en GELA\\ALPHA el oido y la voz
    instalados (unos 9 GB) y todo lo suyo: la clave, lo que recuerda, la agenda. En ese PC
    se sigue usando esa carpeta, sin mover nada. La nueva manda en cuanto existe.
    Hacen la misma cuenta sentidos/voice.py, sentidos/audio.py e instalar/casa.cmd.
    """
    base = Path(base or os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share") / "GELA"
    nueva, vieja = base / "LIV", base / ANTES
    return vieja if vieja.is_dir() and not nueva.is_dir() else nueva


# La misma raiz que usan el oido y la voz ya instalados: no hay que reinstalarlos.
CASA = casa()
AGENTE = CASA / "agente"
CLAVE = AGENTE / "clave.txt"
CLAVE_VOZ = AGENTE / "clave-voz.txt"       # la de la voz profesional, si la persona pone una
MEMORIA = AGENTE / "memoria.json"
AVISOS = AGENTE / "avisos.json"
AJUSTES = AGENTE / "ajustes.json"
GASTO = AGENTE / "gasto.json"
TURNOS = AGENTE / "turnos.jsonl"
DIARIO = AGENTE / "diario.jsonl"          # lo hablado, para recordarlo otro dia
RUTINAS = AGENTE / "rutinas.json"         # lo que hace sola a su hora, y las carpetas que vigila
CORREO = AGENTE / "correo.json"           # la cuenta de correo; la contrasena va cifrada por Windows
FIRMA = AGENTE / "firma.json"             # la imagen que va al pie de los correos: cual es y a que ancho
AGENDA = AGENTE / "agenda.json"           # las citas de la persona
TAREAS = AGENTE / "tareas.json"           # lo que tiene pendiente de hacer
CONTACTOS = AGENTE / "contactos.json"     # la gente con la que trabaja: su correo y su telefono
PROYECTOS = AGENTE / "proyectos.json"     # sus proyectos: cliente, entrega, gente, carpeta y bitacora
REUNIONES = AGENTE / "reuniones.json"     # sus reuniones: cuando fueron, de que proyecto y su acta
SALA = AGENTE / "reuniones"               # y la carpeta con su audio y lo que se dijo
PERSONALIDAD = AGENTE / "personalidad.txt"
HABILIDADES = AGENTE / "habilidades"
MCP = AGENTE / "mcp.json"
CONEXIONES = AGENTE / "conexiones.json"   # los programas conectados; sus llaves van cifradas por Windows
ACTOS = AGENTE / "conexiones.jsonl"       # lo que LIV ha hecho en ellos: que, cuando y como acabo
PROGRAMAS = AGENTE / "programas"          # los conectores que instala LIV, cada uno en su carpeta
CAPTURAS = AGENTE / "capturas"
VENTANA = AGENTE / "ventana"
TABLERO = AGENTE / "tablero.json"        # lo que mas se abre y los ultimos archivos, para los paneles
# El paquete de la nube va en una carpeta propia, una por version de Python:
# LIV arranca sin mirar los paquetes del usuario, y un paquete compilado para
# 3.12 no carga en 3.13.
PAQUETES = AGENTE / "paquetes" / f"py{sys.version_info.major}{sys.version_info.minor}"


_ESCRIBE = threading.RLock()
_SIN_LEER: set[Path] = set()       # lo que esta en el disco pero no se dejo leer la ultima vez
INSISTE, PAUSA = 40, 0.025         # un segundo en total


def insiste(trabajo):
    """Windows niega un archivo mientras otro lo tiene abierto (la ventana que lo lee, el antivirus). Dura
    un instante: se vuelve a probar un segundo antes de darlo por fallado."""
    for vez in range(INSISTE):
        try:
            return trabajo()
        except PermissionError:
            if vez == INSISTE - 1:
                raise
            time.sleep(PAUSA)


def lee(ruta: Path, defecto):
    """Un JSON del disco. Si falta o esta roto, lo de por defecto: nunca revienta.

    Con el mismo cerrojo que guardar: leer a la vez que otro guarda daria «no hay nada», y quien
    guardase despues partiendo de eso borraria lo que habia.
    """
    with _ESCRIBE:
        try:
            crudo = insiste(lambda: ruta.read_text(encoding="utf-8"))
        except (FileNotFoundError, NotADirectoryError):
            _SIN_LEER.discard(ruta)
            return defecto
        except ValueError:                        # no es texto: esta roto
            _SIN_LEER.discard(ruta)
            return defecto
        except OSError:
            _SIN_LEER.add(ruta)
            return defecto
        _SIN_LEER.discard(ruta)
    try:
        return json.loads(crudo)
    except ValueError:
        return defecto


def guarda(ruta: Path, dato) -> None:
    """Escribir entero o no escribir: primero a un archivo al lado, luego se cambia.

    De uno en uno: un encargo aparte y la conversacion pueden querer guardar a la vez. Y nunca encima
    de algo que esta ahi y no se ha podido leer: lo que se iba a guardar no lo tendria.
    """
    with _ESCRIBE:
        if ruta in _SIN_LEER:
            _SIN_LEER.discard(ruta)               # la proxima vez se lee de nuevo
            raise PermissionError(f"{ruta.name} no se ha podido leer, asi que no se escribe encima")
        ruta.parent.mkdir(parents=True, exist_ok=True)
        nuevo = ruta.with_suffix(ruta.suffix + ".nuevo")
        insiste(lambda: nuevo.write_text(json.dumps(dato, ensure_ascii=False, indent=1), encoding="utf-8"))
        insiste(lambda: os.replace(nuevo, ruta))


def ajustes() -> dict:
    got = lee(AJUSTES, {})
    return got if isinstance(got, dict) else {}


# Cómo oye y habla LIV. «linea»: con el servicio de voz del navegador; no
# instala nada ni carga el PC, y lo que se dice pasa por ese servicio. «local»:
# con los motores de este PC; nada de la voz sale de él, pero pesan y tardan.
# «fluida»: una conversación de verdad, que se puede interrumpir, con el servicio
# de agentes de ElevenLabs; es de pago por minuto y la voz pasa por ElevenLabs.
# Vacío: la persona todavía no ha elegido, y la pantalla se lo pregunta.
MODOS = ("linea", "local", "fluida")


def modo() -> str:
    dicho = os.environ.get("LIV_MODO") or ajustes().get("modo") or ""
    return dicho if dicho in MODOS else ""


# A qué ritmo habla LIV. 1 es la voz tal cual sale; al natural las voces
# sintéticas van despacio y suenan a lectura, no a conversación.
VELOCIDAD = 1.15
VELOCIDAD_MIN, VELOCIDAD_MAX = 0.8, 1.6


def velocidad() -> float:
    try:
        dicha = float(ajustes().get("velocidad", VELOCIDAD))
    except (TypeError, ValueError):
        return VELOCIDAD
    if dicha != dicha:                             # NaN
        return VELOCIDAD
    return min(VELOCIDAD_MAX, max(VELOCIDAD_MIN, dicha))


def voz_pc() -> bool:
    """La persona quiere que LIV hable con la voz de este PC aunque escuche en línea."""
    return bool(ajustes().get("voz_pc"))


def ajusta(**cambios) -> dict:
    now = ajustes()
    now.update(cambios)
    guarda(AJUSTES, now)
    return now
