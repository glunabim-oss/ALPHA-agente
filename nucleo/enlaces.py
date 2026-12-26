"""Los enlaces: conexiones MCP que se abren cuando hacen falta y se cierran solas.

Los conectores de `mcp.json` arrancan con LIV y se quedan. Los programas del panel
«Conexiones» no: un conector de Revit o de Blender abierto todo el dia gasta
memoria para nada. Aqui cada uno se abre la primera vez que se usa, y si nadie lo
toca en un rato, se cierra. La siguiente vez se vuelve a abrir.

Los hay de dos clases: un programa de este PC, con el que se habla por su entrada
y su salida (stdio), y un servicio de internet (HTTP), al que se le ensena una
llave. La llave la da `llave.da()` cada vez, y si el servicio la rechaza,
`llave.renueva()` tiene una oportunidad de traer otra. Nunca pasa por Claude.

Una llamada que falla NO se repite: podria haberse hecho a medias.
"""
from __future__ import annotations

import asyncio
import threading
import time

from .errores import Fallo

ABRE = 45                  # segundos para abrir un enlace
LLAMADA = 120              # segundos por llamada
QUIETO = 10 * 60           # tras este rato sin usarse, se cierra
RONDA = 20                 # cada cuanto se mira si alguno lleva ese rato quieto
TOPE = 400                 # herramientas que se leen de un servidor, como mucho


def _dentro(exc: BaseException) -> BaseException:
    """El error de verdad, sin los grupos en que lo envuelve anyio."""
    while getattr(exc, "exceptions", None):
        exc = exc.exceptions[0]
    return exc


def _pase(llave, enlace: dict):
    """La llave en cada peticion. Si el servicio la rechaza, se renueva una sola vez."""
    import httpx2

    class Pase(httpx2.Auth):
        async def async_auth_flow(self, request):
            request.headers["Authorization"] = "Bearer " + await asyncio.to_thread(llave.da)
            respuesta = yield request
            if respuesta.status_code != 401:
                return
            if await asyncio.to_thread(llave.renueva):
                request.headers["Authorization"] = "Bearer " + await asyncio.to_thread(llave.da)
                respuesta = yield request
            enlace["rechazada"] = respuesta.status_code == 401
    return Pase()


class Enlaces:
    def __init__(self):
        self._vivos: dict[str, dict] = {}
        self._bucle: asyncio.AbstractEventLoop | None = None
        self._cerrojo = threading.RLock()

    # ───── El hilo que los lleva ──────────────────────────────────────────

    def _marcha(self) -> asyncio.AbstractEventLoop:
        with self._cerrojo:
            if self._bucle is None or self._bucle.is_closed():
                bucle = asyncio.new_event_loop()
                listo = threading.Event()

                def corre():
                    asyncio.set_event_loop(bucle)
                    bucle.call_soon(listo.set)
                    try:
                        bucle.run_forever()
                    finally:
                        bucle.close()
                threading.Thread(target=corre, daemon=True, name="liv-enlaces").start()
                listo.wait(5)
                self._bucle = bucle
            return self._bucle

    async def _vive(self, enlace: dict) -> None:
        """Un enlace: abrirlo, preguntar que sabe hacer y quedarse hasta que se cierre o nadie lo use."""
        receta = enlace["receta"]
        fin = enlace["fin"] = asyncio.Event()
        try:
            from mcp import Client, StdioServerParameters
            if receta.get("url"):
                from mcp.client.streamable_http import streamable_http_client
                from mcp.shared._httpx_utils import create_mcp_http_client
                async with create_mcp_http_client(auth=_pase(receta["llave"], enlace)) as http:
                    async with Client(streamable_http_client(receta["url"], http_client=http)) as cliente:
                        await self._atiende(enlace, cliente, fin)
            else:
                async with Client(StdioServerParameters(
                        command=str(receta["command"]), args=[str(a) for a in receta.get("args") or []],
                        env=receta.get("env") or None, cwd=receta.get("cwd") or None)) as cliente:
                    await self._atiende(enlace, cliente, fin)
        except BaseException as exc:              # noqa: BLE001 - un enlace roto no tumba a los demas
            dentro = _dentro(exc)
            enlace["error"] = dentro
            enlace["porque"] = (type(dentro).__name__ + ": " + " ".join(str(dentro).split()))[:300]
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
        finally:
            enlace.update(cliente=None, abierto=False)
            enlace["listo"].set()
            enlace["cerrado"].set()

    async def _atiende(self, enlace: dict, cliente, fin: asyncio.Event) -> None:
        herramientas, cursor = [], None
        while len(herramientas) < TOPE:
            hoja = await cliente.list_tools(cursor=cursor)
            herramientas += list(hoja.tools)
            cursor = hoja.next_cursor
            if not cursor:
                break
        quien = cliente.server_info
        enlace.update(cliente=cliente, herramientas=herramientas[:TOPE], abierto=True, usado=time.monotonic(),
                      servidor=str(getattr(quien, "name", "") or ""), version=str(getattr(quien, "version", "") or ""))
        enlace["listo"].set()
        while not fin.is_set():
            try:
                await asyncio.wait_for(fin.wait(), timeout=RONDA)
            except (TimeoutError, asyncio.TimeoutError):
                if not enlace["ocupado"] and time.monotonic() - enlace["usado"] > QUIETO:
                    return

    # ───── Abrir, llamar y cerrar ─────────────────────────────────────────

    def abierto(self, nombre: str) -> bool:
        enlace = self._vivos.get(nombre)
        return bool(enlace and enlace["abierto"])

    def abre(self, nombre: str, receta: dict, espera: float = ABRE) -> dict:
        """El enlace, abierto. Si ya lo estaba con la misma receta, el mismo."""
        with self._cerrojo:
            enlace = self._vivos.get(nombre)
            if enlace and enlace["receta"] != receta and not enlace["cerrado"].is_set():
                self.cierra(nombre)               # han cambiado los permisos, la carpeta o la llave
                enlace = None
            if enlace is None or enlace["cerrado"].is_set():
                enlace = self._vivos[nombre] = {
                    "receta": receta, "listo": threading.Event(), "cerrado": threading.Event(), "abierto": False,
                    "cliente": None, "herramientas": [], "porque": "", "error": None, "rechazada": False,
                    "usado": time.monotonic(), "ocupado": 0, "servidor": "", "version": "", "fin": None}
                asyncio.run_coroutine_threadsafe(self._vive(enlace), self._marcha())
        if not enlace["listo"].wait(espera):
            self.cierra(nombre)
            raise Fallo(f"El conector ha tardado más de {int(espera)} segundos en abrirse.", "ENLACE_LENTO", 504)
        if not enlace["abierto"]:
            if isinstance(enlace["error"], Fallo):
                raise enlace["error"]
            if enlace["rechazada"]:
                raise Fallo("El servicio no acepta la llave guardada.", "ENLACE_LLAVE", 401)
            raise Fallo("El conector no se ha podido abrir (" + (enlace["porque"] or "se ha cerrado solo") + ").",
                        "ENLACE_ROTO", 502)
        return enlace

    def llama(self, nombre: str, herramienta: str, datos: dict, plazo: float = LLAMADA):
        """Una llamada, tal como la contesta el servidor. Si falla, no se repite."""
        enlace = self._vivos.get(nombre)
        if not enlace or not enlace["abierto"]:
            raise Fallo("El conector no está abierto.", "ENLACE_CERRADO", 502)
        enlace["rechazada"] = False
        enlace["usado"], enlace["ocupado"] = time.monotonic(), enlace["ocupado"] + 1
        llamada = enlace["cliente"].call_tool(herramienta, dict(datos or {}))
        try:
            futuro = asyncio.run_coroutine_threadsafe(llamada, self._marcha())
            try:
                return futuro.result(timeout=plazo)
            except TimeoutError:
                futuro.cancel()
                raise Fallo(f"El conector ha tardado más de {int(plazo)} segundos en contestar. Puede que lo haya "
                            "hecho igualmente: compruébalo antes de repetirlo.", "ENLACE_LENTO", 504) from None
        except Fallo:
            raise
        except Exception as exc:                  # noqa: BLE001
            dentro = _dentro(exc)
            if isinstance(dentro, Fallo):
                raise dentro from exc
            if enlace["rechazada"]:
                raise Fallo("El servicio no acepta la llave guardada.", "ENLACE_LLAVE", 401) from exc
            raise Fallo(f"El conector ha fallado ({type(dentro).__name__}: {' '.join(str(dentro).split())[:240]}).",
                        "ENLACE_FALLO", 502) from exc
        finally:
            enlace["usado"], enlace["ocupado"] = time.monotonic(), enlace["ocupado"] - 1

    def cierra(self, nombre: str, espera: float = 6) -> None:
        with self._cerrojo:
            enlace = self._vivos.pop(nombre, None)
        if enlace is None or enlace["cerrado"].is_set():
            return
        try:
            self._bucle.call_soon_threadsafe(lambda: enlace["fin"] and enlace["fin"].set())
        except RuntimeError:
            return
        enlace["cerrado"].wait(espera)

    def cierra_todo(self) -> None:
        for nombre in list(self._vivos):
            self.cierra(nombre, 3)
        with self._cerrojo:
            bucle, self._bucle = self._bucle, None
        if bucle is not None and not bucle.is_closed():
            bucle.call_soon_threadsafe(bucle.stop)


ACTIVOS = Enlaces()
