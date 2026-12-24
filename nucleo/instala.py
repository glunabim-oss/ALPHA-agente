"""Instalar el oído y la voz desde la propia ALPHA, sin abrir ningún archivo.

Al abrirse, ALPHA mira qué le falta a este PC para poder oír y lo instala sola,
en segundo plano, mientras ya se le puede escribir. Lanza el mismo instalador
que se puede abrir a mano (PREPARAR_VOZ.cmd), así que hay un solo camino, y es
el que se prueba en cada subida en un Windows vacío.

La voz natural son 9 GB: esa no se baja sin que la persona lo pida.
"""
import os
import subprocess
import threading
import time
from pathlib import Path

from . import lugar, maquina, pc

RAIZ = Path(__file__).resolve().parents[1]
ORDEN = ["cmd", "/d", "/c", "PREPARAR_VOZ.cmd"]
LIMITE = 90 * 60                                   # una descarga colgada no se queda ahí para siempre
SOLAS = ("oido", "mediano", "cuda")                # lo que se instala sin preguntar
CERROJO = threading.Lock()
ESTADO = {"activa": False, "que": "", "linea": "", "empezo": 0.0, "error": "", "acabo": ""}
_COLA: list[str] = []


def pendiente() -> list[str]:
    """Lo que falta en este PC, con sus claves: oido, mediano, cuda, voz."""
    return maquina.falta(maquina.plan(maquina.mira()), maquina.instalado())


def _nombres(claves) -> str:
    cosas = [maquina.NOMBRES[c] for c in claves]
    return cosas[0] if len(cosas) == 1 else ", ".join(cosas[:-1]) + " y " + cosas[-1]


def estado() -> dict:
    hace = ESTADO["empezo"] and time.monotonic() - ESTADO["empezo"]
    return {"activa": ESTADO["activa"], "que": ESTADO["que"], "linea": ESTADO["linea"],
            "minutos": round(hace / 60, 1) if ESTADO["activa"] else 0,
            "error": ESTADO["error"], "acabo": ESTADO["acabo"]}


def empieza(con_voz: bool = False, antes=None, despues=None, dice=print) -> bool:
    """Arranca la instalación de lo que falte. False si no hay nada que hacer o ya hay una."""
    if not CERROJO.acquire(blocking=False):
        return False
    try:
        if ESTADO["activa"]:
            return False
        toca = [c for c in pendiente() if c in SOLAS or (con_voz and c == "voz")]
        if not toca:
            return False
        ESTADO.update(activa=True, que=_nombres(toca), linea="", empezo=time.monotonic(), error="", acabo="")
    finally:
        CERROJO.release()
    threading.Thread(target=_trabaja, args=(toca, con_voz, antes, despues, dice),
                     daemon=True, name="alpha-instala").start()
    return True


def _limpia(linea: str) -> str:
    """Una línea del instalador, como se puede enseñar: corta y sin la barra de progreso."""
    linea = " ".join(linea.replace("\x08", " ").split())
    return linea[:140]


def _trabaja(toca, con_voz, antes, despues, dice) -> None:
    dice(f"Instalando {ESTADO['que']} para este PC. Tarda unos minutos; ALPHA ya se puede usar escribiendo.")
    fallo = ""
    try:
        if antes:
            antes()                                # soltar el oído y la voz: sus archivos van a cambiar
        fallo = _lanza(con_voz)
    except Exception as exc:                       # noqa: BLE001
        fallo = f"{type(exc).__name__}: {exc}"
    queda = [c for c in pendiente() if c in toca]
    hecho = [c for c in toca if c not in queda]
    if queda:
        fallo = fallo or "el instalador ha terminado sin instalarlo"
        ESTADO.update(error=f"No se ha podido instalar {_nombres(queda)}: {fallo}")
        dice("La instalacion ha fallado: " + ESTADO["error"])
        dice("Lo que dijo el instalador esta en " + str(lugar.AGENTE / "instalacion.txt"))
    ESTADO.update(activa=False, linea="", acabo=_nombres(hecho) if hecho else "")
    if hecho:
        dice(f"Instalacion terminada: {_nombres(hecho)}.")
    if despues:
        try:
            despues()
        except Exception:                          # noqa: BLE001
            pass


def _lanza(con_voz: bool) -> str:
    """Corre el instalador y va guardando lo último que dice. Devuelve por qué falló, o ''."""
    entorno = {**os.environ, "ALPHA_SIN_PREGUNTAS": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    entorno.pop("ALPHA_SIN_VOZ_NATURAL", None)
    if not con_voz:
        entorno["ALPHA_SIN_VOZ_NATURAL"] = "1"
    registro = lugar.AGENTE / "instalacion.txt"
    registro.parent.mkdir(parents=True, exist_ok=True)
    cola = _COLA
    cola.clear()
    try:
        proceso = subprocess.Popen(ORDEN, cwd=str(RAIZ), env=entorno, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   creationflags=pc.SIN_VENTANA)
    except OSError as exc:
        return f"no se ha podido lanzar el instalador ({exc})"
    reloj = threading.Timer(LIMITE, proceso.kill)
    reloj.daemon = True
    reloj.start()
    try:
        with registro.open("w", encoding="utf-8", errors="replace") as apunte:
            apunte.write(time.strftime("%d/%m/%Y %H:%M") + "  " + " ".join(ORDEN) + "\n")
            # pip pinta su progreso con retornos de carro: se parte también por ellos.
            for cruda in iter(proceso.stdout.readline, b""):
                for trozo in cruda.decode("utf-8", "replace").replace("\r", "\n").split("\n"):
                    linea = _limpia(trozo)
                    if not linea:
                        continue
                    apunte.write(linea + "\n")
                    apunte.flush()
                    cola.append(linea)
                    del cola[:-12]
                    ESTADO["linea"] = linea
        codigo = proceso.wait()
    finally:
        reloj.cancel()
    if codigo:
        return (cola[-1] if cola else "") + f" (el instalador salió con {codigo})"
    return ""


def automatica(antes=None, despues=None, dice=print) -> bool:
    """Lo que ALPHA hace sola al abrirse: instalar lo que le falta para oír. Solo en Windows."""
    if not pc.WINDOWS:
        return False
    return empieza(False, antes, despues, dice)
