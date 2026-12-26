"""Lo que comparten las pruebas: una carpeta de datos de usar y tirar, y una API de mentira.

La API falsa no sustituye al paquete de Claude: lo usa entero. Lo unico falso
es la red. Asi lo que se comprueba es lo que el paquete de verdad enviaria.
"""
import json
import queue
import shutil
import struct
import tempfile
import zlib
from pathlib import Path
from unittest import mock

from nucleo import (contactos, correo, encargos, enlaces, fluida, google, lugar, programas, proyectos, reuniones, rutinas,
                    tiempo)


def _http():
    """La biblioteca de red que usa el paquete de Claude instalado. Ha cambiado de nombre
    entre versiones, asi que se le pregunta al paquete en vez de suponerla."""
    import importlib
    for nombre in ("httpx2", "httpx"):
        try:
            return importlib.import_module(nombre)
        except ImportError:
            continue
    raise ImportError("el paquete de Claude no trae su biblioteca de red")


def casa_de_prueba(caso):
    """Mandar todo lo que LIV guarda a una carpeta que se borra al acabar."""
    raiz = Path(tempfile.mkdtemp(prefix="liv-prueba-"))
    caso.addCleanup(shutil.rmtree, raiz, True)
    for nombre, valor in (("AGENTE", raiz), ("CLAVE", raiz / "clave.txt"), ("CLAVE_VOZ", raiz / "clave-voz.txt"),
                          ("MEMORIA", raiz / "memoria.json"), ("AVISOS", raiz / "avisos.json"),
                          ("AJUSTES", raiz / "ajustes.json"), ("GASTO", raiz / "gasto.json"), ("TURNOS", raiz / "turnos.jsonl"),
                          ("DIARIO", raiz / "diario.jsonl"), ("RUTINAS", raiz / "rutinas.json"),
                          ("CORREO", raiz / "correo.json"), ("FIRMA", raiz / "firma.json"),
                          ("AGENDA", raiz / "agenda.json"),
                          ("TAREAS", raiz / "tareas.json"),
                          ("CONTACTOS", raiz / "contactos.json"),
                          ("PROYECTOS", raiz / "proyectos.json"),
                          ("REUNIONES", raiz / "reuniones.json"), ("SALA", raiz / "reuniones"),
                          ("PERSONALIDAD", raiz / "personalidad.txt"), ("HABILIDADES", raiz / "habilidades"),
                          ("MCP", raiz / "mcp.json"), ("CONEXIONES", raiz / "conexiones.json"),
                          ("ACTOS", raiz / "conexiones.jsonl"), ("PROGRAMAS", raiz / "programas"),
                          ("CAPTURAS", raiz / "capturas"), ("VENTANA", raiz / "ventana"),
                          ("TABLERO", raiz / "tablero.json"),
                          ("PAQUETES", raiz / "paquetes")):
        parche = mock.patch.object(lugar, nombre, valor)
        parche.start()
        caso.addCleanup(parche.stop)
    # Los encargos aparte: los de otra prueba no cuentan, y al acabar esta se paran los suyos.
    for nombre, valor in (("TODOS", []), ("_NUMERO", [0]), ("_PRINCIPAL", [None])):
        parche = mock.patch.object(encargos, nombre, valor)
        parche.start()
        caso.addCleanup(parche.stop)
    caso.addCleanup(encargos.cierra)
    # Las rutinas y vigilancias: lo cargado y lo que esperaba de otra prueba no vale aqui.
    for nombre, valor in (("_CACHE", [None, None]), ("_ESPERA", {}), ("_MIRADA", [0.0])):
        parche = mock.patch.object(rutinas, nombre, valor)
        parche.start()
        caso.addCleanup(parche.stop)
    # Lo ultimo mirado del correo y el ultimo contacto tocado viven en memoria: los de otra prueba no valen aqui.
    for modulo, nombre, valor in ((correo, "_VISTO", {}), (contactos, "_ULTIMO", {"n": None}),
                                  (proyectos, "_ULTIMO", {"n": None, "vez": 0})):
        parche = mock.patch.object(modulo, nombre, valor)
        parche.start()
        caso.addCleanup(parche.stop)
    # Las reuniones: su cola, lo que se estaba grabando y lo que quedaba por contar son de otra prueba.
    for nombre, valor in (("_GRABA", {}), ("_COLA", queue.Queue()), ("_HILO", [None]), ("_EN_ELLO", set()), ("_PARA", set()),
                          ("_BORRADAS", {}), ("_VA", {}), ("_NUEVAS", []), ("_PEDIDO", [None]),
                          ("_ULTIMA", {"n": None, "vez": 0})):
        parche = mock.patch.object(reuniones, nombre, valor)
        parche.start()
        caso.addCleanup(parche.stop)
    caso.addCleanup(reuniones.cierra)
    # Las conexiones: ni una abierta ni una llave de otra prueba, y ninguna llega a Google ni abre el navegador.
    abiertos = enlaces.Enlaces()
    for donde, nombre, valor in (
            (enlaces, "ACTIVOS", abiertos), (programas, "_HACE", {}), (programas, "_FALLO", {}), (programas, "_VISTA", {}),
            (programas, "_PREPARADO", []), (google, "_ACCESO", {}), (google, "_CURSO", {}),
            (google, "_pide", mock.Mock(side_effect=AssertionError("una prueba ha intentado llamar a Google"))),
            (google.webbrowser, "open", mock.Mock(side_effect=AssertionError("una prueba ha abierto el navegador")))):
        parche = mock.patch.object(donde, nombre, valor)
        parche.start()
        caso.addCleanup(parche.stop)
    caso.addCleanup(abiertos.cierra_todo)
    # El tiempo: lo que se tenga leido es de otra prueba, y ninguna sale a internet por descuido.
    for nombre, valor in (("ESTADO", tiempo._Estado()), ("_pide", mock.Mock(side_effect=AssertionError(
            "una prueba ha intentado salir a internet a por el tiempo")))):
        parche = mock.patch.object(tiempo, nombre, valor)
        parche.start()
        caso.addCleanup(parche.stop)
    # El correo: ninguna prueba sale a un servidor de verdad por descuido, y lo bajado es de otra prueba.
    no_sale = mock.Mock(side_effect=AssertionError("una prueba ha intentado salir a internet a por el correo"))
    for donde, nombre, valor in ((correo, "_abre_imap", no_sale), (correo, "_abre_smtp", no_sale),
                                 (correo, "_ULTIMO", {}), (correo, "_HOJA", {}), (correo, "_BANDEJA", []),
                                 (correo, "_ORDEN", [0]), (fluida, "_AJENO", [False])):
        parche = mock.patch.object(donde, nombre, valor)
        parche.start()
        caso.addCleanup(parche.stop)
    return raiz


# ───── Imagenes de prueba ─────────────────────────────────────────────────

def png(ancho=4, alto=3, color=(30, 120, 200)) -> bytes:
    """Un PNG de verdad, de un solo color y del tamano que se pida: un navegador lo pinta."""
    def trozo(clase, datos):
        return struct.pack(">I", len(datos)) + clase + datos + struct.pack(">I", zlib.crc32(clase + datos) & 0xFFFFFFFF)
    fila = b"\x00" + bytes(color) * ancho
    return (b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0))
            + trozo(b"IDAT", zlib.compress(fila * alto, 9)) + trozo(b"IEND", b""))


def jpeg(ancho=1600, alto=1200, relleno=3000) -> bytes:
    """La cabecera de un JPEG de ese tamano, con una nota larga delante: dice cuanto mide, aunque no
    hay dibujo detras. Vale para lo que mira los bytes sin pintarlos."""
    nota = b"\xff\xfe" + struct.pack(">H", relleno + 2) + b"x" * relleno
    return (b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + nota
            + b"\xff\xc0\x00\x11\x08" + struct.pack(">HH", alto, ancho) + b"\x03\x01\x22\x00\x02\x11\x01\x03\x11\x01"
            + b"\xff\xd9")


# Un GIF de verdad de un punto: lo que mete en un correo quien quiere saber si se ha abierto.
GIF_PUNTO = (b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,"
             b"\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;")


def gif(ancho=120, alto=80) -> bytes:
    """Un GIF que dice medir eso."""
    return b"GIF89a" + struct.pack("<HH", ancho, alto) + GIF_PUNTO[10:]


def _evento(nombre, dato):
    return f"event: {nombre}\ndata: {json.dumps(dato)}\n\n"


def respuesta(bloques, razon="end_turn", uso=None):
    """Una respuesta de la API, en el formato en que llega por la red (SSE).

    `bloques` son los bloques de contenido tal como los devuelve la API.
    """
    uso = {"input_tokens": 100, "output_tokens": 20, **(uso or {})}
    out = _evento("message_start", {"type": "message_start", "message": {
        "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-6",
        "content": [], "stop_reason": None, "stop_sequence": None,
        "usage": {"input_tokens": uso["input_tokens"], "output_tokens": 0,
                  **{k: v for k, v in uso.items() if k.startswith("cache")}}}})
    for i, bloque in enumerate(bloques):
        tipo = bloque["type"]
        if tipo == "text":
            inicio, deltas = {"type": "text", "text": ""}, [
                {"type": "text_delta", "text": trozo} for trozo in _trozos(bloque["text"])]
        elif tipo == "thinking":
            inicio = {"type": "thinking", "thinking": "", "signature": ""}
            deltas = [{"type": "signature_delta", "signature": bloque["signature"]}]
        elif tipo in ("tool_use", "server_tool_use"):
            inicio = {**bloque, "input": {}}
            deltas = [{"type": "input_json_delta", "partial_json": json.dumps(bloque["input"])}]
        else:                                     # llega entero: resultados de busqueda
            inicio, deltas = bloque, []
        out += _evento("content_block_start", {"type": "content_block_start", "index": i,
                                               "content_block": inicio})
        for delta in deltas:
            out += _evento("content_block_delta", {"type": "content_block_delta", "index": i,
                                                   "delta": delta})
        out += _evento("content_block_stop", {"type": "content_block_stop", "index": i})
    out += _evento("message_delta", {"type": "message_delta",
                                     "delta": {"stop_reason": razon, "stop_sequence": None},
                                     "usage": {"output_tokens": uso["output_tokens"]}})
    return out + _evento("message_stop", {"type": "message_stop"})


def _trozos(texto, largo=7):
    return [texto[i:i + largo] for i in range(0, len(texto), largo)] or [""]


class Red:
    """La red de mentira: contesta por orden lo que se le prepare, y guarda lo que le llega."""

    def __init__(self, *respuestas):
        self.respuestas = list(respuestas)
        self.pedidos, self.cabeceras = [], []

    def atiende(self, peticion):
        httpx = _http()
        self.pedidos.append(json.loads(peticion.content))
        self.cabeceras.append(dict(peticion.headers))
        if not self.respuestas:
            raise AssertionError("LIV llamó a la API más veces de las previstas")
        siguiente = self.respuestas.pop(0)
        if isinstance(siguiente, int):
            return httpx.Response(siguiente, json={"type": "error", "error": {
                "type": "api_error", "message": "fallo preparado por la prueba"}})
        return httpx.Response(200, content=siguiente.encode("utf-8"),
                              headers={"content-type": "text/event-stream"})

    def cliente(self):
        import anthropic
        httpx = _http()
        return anthropic.Anthropic(
            api_key="sk-ant-prueba", max_retries=0,
            http_client=httpx.Client(transport=httpx.MockTransport(self.atiende)))
