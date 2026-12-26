"""Conectores: herramientas de fuera, por el protocolo MCP.

MCP (Model Context Protocol) es el estandar con el que un programa le ofrece
herramientas a un asistente: hay servidores MCP para archivos, calendarios,
correo, bases de datos, GitHub, navegadores y cientos de cosas mas. LIV se
conecta a los que tu le digas y sus herramientas se suman a las suyas.

Se declaran en un archivo tuyo, `mcp.json`, con el mismo formato que usa la
aplicacion de escritorio de Claude, asi que una configuracion que encuentres
publicada se copia tal cual:

    {"mcpServers": {
        "archivos": {"command": "npx",
                     "args": ["-y", "@modelcontextprotocol/server-filesystem", "C:\\Proyectos"]},
        "remoto":   {"url": "https://ejemplo.com/mcp"}
    }}

Tres reglas:

- Lo que un conector puede CAMBIAR pide tu permiso en pantalla, como `ejecutar`.
  Solo se libran las herramientas que el propio servidor declara de solo
  lectura, o los servidores en los que pongas `"confiar": true`.
- Lo que devuelve un conector viaja a Claude, igual que un archivo que lees.
- Un conector que no arranca no tumba LIV: se dice cual y por que, y se sigue
  con los demas.

Las herramientas se fijan al EMPEZAR cada conversacion, como todo lo demas: un
conector que termine de arrancar mas tarde aparece en la siguiente.
"""
from __future__ import annotations

import asyncio
import json
import re
import subprocess
import sys
import threading
import time

from . import lugar, nube
from .errores import Fallo
from .herramientas import Herramienta

PAQUETE = "mcp>=2,<3"      # la 2 cambio nombres respecto a la 1: no vale cualquiera
ARRANQUE = 25              # segundos que se espera a los conectores al abrir
LLAMADA = 120              # segundos por llamada a una herramienta
POR_SERVIDOR = 40          # herramientas que se toman de cada servidor
EN_TOTAL = 80
DESCRIBE = 1024
CABE = 8000                # letras de resultado que se le pasan al modelo
IMAGENES = {"image/png", "image/jpeg", "image/gif", "image/webp"}
LIMPIO = re.compile(r"[^a-zA-Z0-9_-]")


def configurados() -> dict:
    """Los servidores de tu mcp.json. Si falta o esta mal escrito, ninguno."""
    got = lugar.lee(lugar.MCP, {})
    servidores = got.get("mcpServers") if isinstance(got, dict) else None
    if not isinstance(servidores, dict):
        return {}
    return {str(nombre): conf for nombre, conf in servidores.items()
            if isinstance(conf, dict) and (conf.get("command") or conf.get("url"))
            and not conf.get("disabled")}


def paquete_listo() -> bool:
    nube.paquete_listo()                          # pone la carpeta de paquetes en el camino
    from importlib.util import find_spec
    try:
        return find_spec("mcp") is not None and find_spec("mcp.client") is not None
    except (ImportError, ValueError):
        return False


def instala() -> None:
    """Instalar el cliente de MCP en la carpeta de LIV. Solo si hay conectores."""
    lugar.PAQUETES.mkdir(parents=True, exist_ok=True)
    try:
        hecho = subprocess.run(
            [sys.executable, "-m", "pip", "install", "--upgrade", "--quiet",
             "--disable-pip-version-check", "--target", str(lugar.PAQUETES), PAQUETE],
            capture_output=True, timeout=900)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Fallo(f"No se ha podido lanzar la instalacion ({type(exc).__name__}).",
                    "INSTALA_FALLO", 500) from exc
    if hecho.returncode or not paquete_listo():
        dicho = " ".join((hecho.stderr or b"").decode("utf-8", "replace").split())[-300:]
        raise Fallo("La instalacion del cliente de MCP ha fallado. " + dicho, "INSTALA_FALLO", 502)


def _nombre(servidor: str, herramienta: str) -> str:
    return ("mcp__" + LIMPIO.sub("_", servidor) + "__" + LIMPIO.sub("_", herramienta))[:64]


def _resultado(hecho, cabe: int = CABE) -> object:
    """Lo que devuelve una herramienta MCP, en lo que entiende Claude: texto, o texto e imagenes."""
    partes, texto = [], []
    for bloque in getattr(hecho, "content", None) or []:
        tipo = getattr(bloque, "type", "")
        if tipo == "text":
            texto.append(str(getattr(bloque, "text", "")))
        elif tipo == "image" and getattr(bloque, "mime_type", "") in IMAGENES:
            partes.append({"type": "image", "source": {
                "type": "base64", "media_type": bloque.mime_type, "data": bloque.data}})
        else:
            texto.append(f"[contenido de tipo «{tipo}» que LIV no sabe pasar]")
    dicho = "\n".join(t for t in texto if t).strip()
    if not dicho and not partes:
        estructura = getattr(hecho, "structured_content", None)
        dicho = json.dumps(estructura, ensure_ascii=False) if estructura else "(sin resultado)"
    if len(dicho) > cabe:
        dicho = dicho[:cabe] + "\n[…resultado cortado: era más largo]"
    if getattr(hecho, "is_error", False):
        raise Fallo(dicho or "La herramienta ha fallado sin decir por qué.", "MCP_FALLO", 502)
    return partes + [{"type": "text", "text": dicho or "Hecho."}] if partes else dicho


class Conectores:
    """Los servidores MCP conectados mientras LIV esta abierta."""

    def __init__(self):
        self.servidores: dict[str, dict] = {}     # nombre -> {estado, porque, tools, cliente, conf}
        self._bucle: asyncio.AbstractEventLoop | None = None
        self._fin: asyncio.Event | None = None
        self._hilo: threading.Thread | None = None
        self._cerrojo = threading.Lock()

    # ───── Arrancar y cerrar ──────────────────────────────────────────────

    def arranca(self, espera: float = ARRANQUE, instalar: bool = True) -> list[dict]:
        """Conectar con todo lo configurado. Espera un rato y sigue con lo que haya."""
        conf = configurados()
        with self._cerrojo:
            if self._hilo is not None or not conf:
                return self.estado()
            if not paquete_listo():
                try:
                    if not instalar:
                        raise Fallo("Falta el cliente de MCP.", "SIN_MCP", 409)
                    instala()
                except Fallo as fallo:
                    self.servidores = {n: {"estado": "fallo", "porque": str(fallo), "tools": [],
                                           "cliente": None, "conf": c} for n, c in conf.items()}
                    return self.estado()
            self.servidores = {n: {"estado": "conectando", "porque": "", "tools": [],
                                   "cliente": None, "conf": c, "listo": threading.Event()}
                               for n, c in conf.items()}
            dentro = threading.Event()
            self._hilo = threading.Thread(target=self._corre, args=(dentro,), daemon=True,
                                          name="liv-conectores")
            self._hilo.start()
            dentro.wait(10)
        limite = espera
        for dato in list(self.servidores.values()):
            antes = time.monotonic()
            dato["listo"].wait(max(0.0, limite))
            limite -= time.monotonic() - antes
        for dato in self.servidores.values():
            if dato["estado"] == "conectando":
                dato["porque"] = "todavía está arrancando; sus herramientas llegarán en la próxima conversación"
        return self.estado()

    def _corre(self, dentro: threading.Event) -> None:
        bucle = self._bucle = asyncio.new_event_loop()
        asyncio.set_event_loop(bucle)
        self._fin = asyncio.Event()

        async def todo():
            dentro.set()
            await asyncio.gather(*(self._vive(n) for n in self.servidores), return_exceptions=True)
        try:
            bucle.run_until_complete(todo())
        finally:
            try:
                bucle.run_until_complete(bucle.shutdown_asyncgens())
            except Exception:                     # noqa: BLE001
                pass
            bucle.close()

    async def _vive(self, nombre: str) -> None:
        """Un servidor: conectar, preguntar que sabe hacer, y quedarse hasta que LIV cierre."""
        dato = self.servidores[nombre]
        conf = dato["conf"]
        try:
            from mcp import Client, StdioServerParameters
            if conf.get("url"):
                destino = str(conf["url"])
            else:
                entorno = conf.get("env") if isinstance(conf.get("env"), dict) else None
                destino = StdioServerParameters(
                    command=str(conf["command"]), args=[str(a) for a in conf.get("args") or []],
                    env={str(k): str(v) for k, v in entorno.items()} if entorno else None,
                    cwd=str(conf["cwd"]) if conf.get("cwd") else None)
            async with Client(destino) as cliente:
                lista = await cliente.list_tools()
                dato.update(cliente=cliente, tools=list(lista.tools)[:POR_SERVIDOR], estado="listo")
                dato["listo"].set()
                await self._fin.wait()
        except BaseException as exc:              # noqa: BLE001 - un conector roto no tumba nada
            interno = exc
            while getattr(interno, "exceptions", None):       # los grupos de errores de anyio
                interno = interno.exceptions[0]
            if dato["estado"] != "listo" or not self._fin.is_set():
                dato.update(estado="fallo", cliente=None,
                            porque=(type(interno).__name__ + ": "
                                    + " ".join(str(interno).split()))[:240])
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
        finally:
            dato["listo"].set()

    def cierra(self) -> None:
        with self._cerrojo:
            bucle, hilo = self._bucle, self._hilo
            self._hilo = None
        if bucle is None or hilo is None:
            return
        try:
            bucle.call_soon_threadsafe(self._fin.set)
        except RuntimeError:
            pass
        hilo.join(timeout=8)
        self._bucle = None
        for dato in self.servidores.values():
            if dato["estado"] == "listo":
                dato.update(estado="cerrado", cliente=None)

    # ───── Lo que ofrecen ─────────────────────────────────────────────────

    def estado(self) -> list[dict]:
        return [{"nombre": n, "estado": d["estado"], "herramientas": len(d["tools"]),
                 "porque": d["porque"]} for n, d in self.servidores.items()]

    def herramientas(self) -> tuple:
        """Las herramientas de los conectores listos, en orden fijo, para el catalogo."""
        salen, vistos = [], set()
        for nombre, dato in self.servidores.items():
            if dato["estado"] != "listo":
                continue
            fiable = bool(dato["conf"].get("confiar"))
            for t in dato["tools"]:
                como = _nombre(nombre, t.name)
                if como in vistos or len(salen) >= EN_TOTAL:
                    continue
                vistos.add(como)
                esquema = dict(getattr(t, "input_schema", None) or {})
                esquema.setdefault("type", "object")
                esquema.setdefault("properties", {})
                notas = getattr(t, "annotations", None)
                lee = bool(getattr(notas, "read_only_hint", False))
                describe = " ".join(str(t.description or t.name).split())[:DESCRIBE]
                salen.append(Herramienta(
                    como, f"[Conector «{nombre}»] {describe}", {},
                    (lambda a, s=nombre, h=t.name: self.llama(s, h, a)),
                    (lambda a, s=nombre, h=t.name: f"{s} · {h}"),
                    permiso=not (lee or fiable), sale=True,
                    crudo={"name": como, "description": f"[Conector «{nombre}»] {describe}",
                           "input_schema": esquema},
                    detalle=lambda a: json.dumps(a, ensure_ascii=False, indent=1),
                    # Un conector de fiar que cambia cosas vuelve a preguntar si hay algo ajeno leido.
                    recela=None if lee else (lambda a: True)))
        return tuple(salen)

    def llama(self, servidor: str, herramienta: str, args: dict):
        dato = self.servidores.get(servidor)
        if not dato or dato["estado"] != "listo" or dato["cliente"] is None or self._bucle is None:
            raise Fallo(f"El conector «{servidor}» no está conectado.", "MCP_CAIDO", 502)
        llamada = dato["cliente"].call_tool(herramienta, dict(args or {}))
        try:
            futuro = asyncio.run_coroutine_threadsafe(llamada, self._bucle)
        except RuntimeError:                      # se cerro justo ahora
            llamada.close()
            raise Fallo(f"El conector «{servidor}» no está conectado.", "MCP_CAIDO", 502) from None
        try:
            hecho = futuro.result(timeout=LLAMADA)
        except TimeoutError:
            futuro.cancel()
            raise Fallo(f"El conector «{servidor}» ha tardado más de {LLAMADA} segundos.",
                        "MCP_LENTO", 504) from None
        except Fallo:
            raise
        except Exception as exc:                  # noqa: BLE001
            raise Fallo(f"El conector «{servidor}» ha fallado ({type(exc).__name__}: "
                        f"{' '.join(str(exc).split())[:200]}).", "MCP_FALLO", 502) from exc
        return _resultado(hecho)


ACTIVOS = Conectores()


def herramientas() -> tuple:
    return ACTIVOS.herramientas()
