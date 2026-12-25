"""Donde guarda ALPHA sus cosas. Todo en la carpeta del usuario, nada en el programa."""
import json
import os
import sys
import threading
from pathlib import Path

# La misma raiz que usan el oido y la voz ya instalados: no hay que reinstalarlos.
CASA = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".local/share"))) / "GELA" / "ALPHA"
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
AGENDA = AGENTE / "agenda.json"           # las citas de la persona
TAREAS = AGENTE / "tareas.json"           # lo que tiene pendiente de hacer
CONTACTOS = AGENTE / "contactos.json"     # la gente con la que trabaja: su correo y su telefono
PERSONALIDAD = AGENTE / "personalidad.txt"
HABILIDADES = AGENTE / "habilidades"
MCP = AGENTE / "mcp.json"
CAPTURAS = AGENTE / "capturas"
VENTANA = AGENTE / "ventana"
TABLERO = AGENTE / "tablero.json"        # lo que mas se abre y los ultimos archivos, para los paneles
# El paquete de la nube va en una carpeta propia, una por version de Python:
# ALPHA arranca sin mirar los paquetes del usuario, y un paquete compilado para
# 3.12 no carga en 3.13.
PAQUETES = AGENTE / "paquetes" / f"py{sys.version_info.major}{sys.version_info.minor}"


def lee(ruta: Path, defecto):
    """Un JSON del disco. Si falta o esta roto, lo de por defecto: nunca revienta."""
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defecto


_ESCRIBE = threading.Lock()


def guarda(ruta: Path, dato) -> None:
    """Escribir entero o no escribir: primero a un archivo al lado, luego se cambia.

    De uno en uno: un encargo aparte y la conversacion pueden querer guardar a la vez.
    """
    with _ESCRIBE:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        nuevo = ruta.with_suffix(ruta.suffix + ".nuevo")
        nuevo.write_text(json.dumps(dato, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(nuevo, ruta)


def ajustes() -> dict:
    got = lee(AJUSTES, {})
    return got if isinstance(got, dict) else {}


# Cómo oye y habla ALPHA. «linea»: con el servicio de voz del navegador; no
# instala nada ni carga el PC, y lo que se dice pasa por ese servicio. «local»:
# con los motores de este PC; nada de la voz sale de él, pero pesan y tardan.
# «fluida»: una conversación de verdad, que se puede interrumpir, con el servicio
# de agentes de ElevenLabs; es de pago por minuto y la voz pasa por ElevenLabs.
# Vacío: la persona todavía no ha elegido, y la pantalla se lo pregunta.
MODOS = ("linea", "local", "fluida")


def modo() -> str:
    dicho = os.environ.get("ALPHA_MODO") or ajustes().get("modo") or ""
    return dicho if dicho in MODOS else ""


# A qué ritmo habla ALPHA. 1 es la voz tal cual sale; al natural las voces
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
    """La persona quiere que ALPHA hable con la voz de este PC aunque escuche en línea."""
    return bool(ajustes().get("voz_pc"))


def ajusta(**cambios) -> dict:
    now = ajustes()
    now.update(cambios)
    guarda(AJUSTES, now)
    return now
