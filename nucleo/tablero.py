"""Lo que ensenan los paneles de la ventana: el equipo en vivo, lo pendiente, lo que
mas se abre, las ventanas abiertas y los ultimos archivos.

Todo se lee en este PC y se queda en el: la ventana se lo pide a este servidor y
lo pinta. Nada de esto va a Claude, salvo que se le pregunte con una herramienta.
Cada lectura es opcional: lo que no se puede medir no sale, y la ventana oculta
esa fila. Un panel nunca puede romper una orden."""
from __future__ import annotations

import ctypes
import shutil
import sys
import threading
import time
from pathlib import Path

from . import agenda, avisos, correo, encargos, lugar, maquina, pc, proyectos, reuniones, rutinas, tareas, tiempo
from .errores import Fallo

WINDOWS = sys.platform == "win32"
GB = 1024 ** 3
FALLOS = (OSError, ValueError, AttributeError, IndexError, KeyError, TypeError, ZeroDivisionError)


def _seguro(mide):
    """Una lectura, o None si no se ha podido tomar."""
    try:
        return mide()
    except FALLOS:
        return None


# ───── El equipo, en vivo ────────────────────────────────────────────────

class _Vivo:
    """Lo que hay que recordar entre una lectura y la siguiente."""

    def __init__(self):
        self.cpu = None             # (parado, total) de la vez anterior
        self.red = None             # (cuando, bajado, subido) de la vez anterior
        self.grafica = None         # la ultima lectura de nvidia-smi
        self.pedida = 0.0           # cuando se pidio la grafica por ultima vez
        self.hilo = None            # quien la esta midiendo
        self.sin_grafica = False    # no hay nvidia-smi, o no contesta: no se insiste


VIVO = _Vivo()
CERROJO = threading.Lock()


class _Tiempo(ctypes.Structure):
    _fields_ = [("bajo", ctypes.c_uint32), ("alto", ctypes.c_uint32)]


def _reloj_cpu():
    """(parado, total): lo que lleva el procesador desde que arranco el equipo."""
    if WINDOWS:
        parado, nucleo, usuario = _Tiempo(), _Tiempo(), _Tiempo()
        if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(parado), ctypes.byref(nucleo),
                                                     ctypes.byref(usuario)):
            return None
        junta = lambda x: (x.alto << 32) | x.bajo      # noqa: E731
        return junta(parado), junta(nucleo) + junta(usuario)    # el tiempo de nucleo ya cuenta el parado
    with open("/proc/stat", encoding="ascii") as f:
        campos = [int(x) for x in f.readline().split()[1:9]]
    return campos[3] + campos[4], sum(campos)


def procesador():
    """El tanto por ciento de procesador usado desde la lectura anterior."""
    ahora = _seguro(_reloj_cpu)
    antes, VIVO.cpu = VIVO.cpu, ahora
    if not ahora or not antes or ahora[1] <= antes[1]:
        return None
    usado = 1 - (ahora[0] - antes[0]) / (ahora[1] - antes[1])
    return round(max(0.0, min(1.0, usado)) * 100, 1)


class _Memoria(ctypes.Structure):
    _fields_ = [("largo", ctypes.c_uint32), ("carga", ctypes.c_uint32)] + [
        (nombre, ctypes.c_uint64) for nombre in
        ("total", "libre", "pag_total", "pag_libre", "virt_total", "virt_libre", "extra")]


def memoria():
    if WINDOWS:
        m = _Memoria()
        m.largo = ctypes.sizeof(m)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return None
        total, libre = m.total, m.libre
    else:
        datos = {}
        with open("/proc/meminfo", encoding="ascii") as f:
            for linea in f:
                nombre, _, resto = linea.partition(":")
                datos[nombre] = int(resto.split()[0]) * 1024
        total, libre = datos["MemTotal"], datos.get("MemAvailable", datos.get("MemFree", 0))
    if total <= 0:
        return None
    return {"usada": round((total - libre) / GB, 1), "total": round(total / GB, 1)}


def disco():
    """El disco donde esta la carpeta de la persona."""
    casa = Path.home()
    raiz = casa.anchor or "/"
    uso = shutil.disk_usage(raiz)
    return {"letra": casa.drive or raiz, "libre": round(uso.free / GB), "total": round(uso.total / GB)}


class _Tarjeta(ctypes.Structure):
    """MIB_IF_ROW2 de Windows: una tarjeta de red con sus contadores."""
    _fields_ = [
        ("luid", ctypes.c_uint64), ("indice", ctypes.c_uint32), ("guid", ctypes.c_ubyte * 16),
        ("alias", ctypes.c_uint16 * 257), ("descripcion", ctypes.c_uint16 * 257),
        ("largo_mac", ctypes.c_uint32), ("mac", ctypes.c_ubyte * 32), ("mac_fija", ctypes.c_ubyte * 32),
        ("mtu", ctypes.c_uint32), ("tipo", ctypes.c_uint32), ("tunel", ctypes.c_uint32),
        ("medio", ctypes.c_uint32), ("medio_fisico", ctypes.c_uint32), ("acceso", ctypes.c_uint32),
        ("sentido", ctypes.c_uint32), ("banderas", ctypes.c_ubyte), ("estado", ctypes.c_uint32),
        ("admin", ctypes.c_uint32), ("conectada", ctypes.c_uint32), ("red", ctypes.c_ubyte * 16),
        ("conexion", ctypes.c_uint32), ("vel_sube", ctypes.c_uint64), ("vel_baja", ctypes.c_uint64),
        ("entra", ctypes.c_uint64)] + [(f"e{n}", ctypes.c_uint64) for n in range(8)] + [
        ("sale", ctypes.c_uint64)] + [(f"s{n}", ctypes.c_uint64) for n in range(8)]


TARJETA_MIDE = 1352         # lo que ocupa MIB_IF_ROW2: si no cuadra, no se lee nada
DE_VERDAD, EN_MARCHA = 1, 1  # la bandera de tarjeta fisica, y el estado «funcionando»


def _red_windows():
    if ctypes.sizeof(_Tarjeta) != TARJETA_MIDE:
        return None
    api = ctypes.WinDLL("iphlpapi")
    api.GetIfTable2.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
    api.GetIfTable2.restype = ctypes.c_uint32
    api.FreeMibTable.argtypes = [ctypes.c_void_p]
    api.FreeMibTable.restype = None
    tabla = ctypes.c_void_p()
    if api.GetIfTable2(ctypes.byref(tabla)) != 0 or not tabla.value:
        return None
    try:
        cuantas = ctypes.c_uint32.from_address(tabla.value).value
        if not 0 < cuantas < 4096:
            return None
        baja = sube = 0
        hay = False
        for fila in (_Tarjeta * cuantas).from_address(tabla.value + 8):
            # Solo las tarjetas fisicas: las de filtro y las virtuales repiten lo mismo.
            if fila.banderas & DE_VERDAD and fila.estado == EN_MARCHA:
                baja, sube, hay = baja + fila.entra, sube + fila.sale, True
        return (baja, sube) if hay else None
    finally:
        api.FreeMibTable(tabla)


def _bytes_red():
    """(bajado, subido) desde que arranco el equipo, sumando las tarjetas de verdad."""
    if WINDOWS:
        return _red_windows()
    baja = sube = 0
    with open("/proc/net/dev", encoding="ascii") as f:
        for linea in f.readlines()[2:]:
            nombre, _, resto = linea.partition(":")
            if nombre.strip() == "lo":
                continue
            campos = resto.split()
            baja, sube = baja + int(campos[0]), sube + int(campos[8])
    return baja, sube


def red():
    """Lo que baja y sube por segundo desde la lectura anterior."""
    ahora, cuando = _seguro(_bytes_red), time.monotonic()
    antes, VIVO.red = VIVO.red, ((cuando, *ahora) if ahora else None)
    if not ahora or not antes or cuando - antes[0] < 0.2:
        return None
    baja, sube = ahora[0] - antes[1], ahora[1] - antes[2]
    if baja < 0 or sube < 0:                # un contador ha vuelto a cero: esta vez no se sabe
        return None
    paso = cuando - antes[0]
    return {"baja": round(baja / paso), "sube": round(sube / paso)}


PIDE_GRAFICA = ["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu",
                "--format=csv,noheader,nounits"]
CADA_GRAFICA = 4.0      # nvidia-smi es un programa aparte: no conviene llamarlo mas a menudo
SUELTA = 12.0           # si nadie mira los paneles este tiempo, se deja de medir
AGUANTA = 3             # veces seguidas sin respuesta antes de dejarlo por hoy


def _numero(texto):
    try:
        return float(texto)
    except ValueError:
        return None


def de_grafica(salida: str):
    """Lo que dice nvidia-smi de la primera tarjeta: uso, memoria y temperatura."""
    for linea in str(salida or "").splitlines():
        campos = [_numero(c.strip()) for c in linea.split(",")]
        if len(campos) < 4 or campos[1] is None or not campos[2]:
            continue
        lectura = {"usada": round(campos[1] / 1024, 1), "total": round(campos[2] / 1024, 1)}
        if campos[0] is not None:
            lectura["uso"] = round(campos[0])
        if campos[3] is not None:
            lectura["grados"] = round(campos[3])
        return lectura
    return None


def _mide_grafica():
    mudas = 0
    while True:
        with CERROJO:
            if time.monotonic() - VIVO.pedida > SUELTA or mudas >= AGUANTA:
                VIVO.hilo, VIVO.grafica = None, None
                VIVO.sin_grafica = VIVO.sin_grafica or mudas >= AGUANTA
                return
        lectura = de_grafica(maquina._corre(PIDE_GRAFICA, 6))
        mudas = 0 if lectura else mudas + 1
        with CERROJO:
            VIVO.grafica = lectura
        time.sleep(CADA_GRAFICA)


def grafica():
    """La tarjeta NVIDIA, si la hay. La mide un hilo aparte: aqui solo se lee lo ultimo."""
    with CERROJO:
        VIVO.pedida = time.monotonic()
        if VIVO.hilo is None and not VIVO.sin_grafica:
            if not shutil.which("nvidia-smi"):
                VIVO.sin_grafica = True
            else:
                VIVO.hilo = threading.Thread(target=_mide_grafica, daemon=True, name="liv-grafica")
                VIVO.hilo.start()
        return VIVO.grafica


LECTURAS = (("cpu", procesador), ("mem", memoria), ("grafica", grafica), ("disco", disco), ("red", red))


def sistema() -> dict:
    """Lo que se ha podido medir ahora mismo. Lo que no, no esta."""
    out = {}
    for nombre, mide in LECTURAS:
        valor = _seguro(mide)
        if valor is not None:
            out[nombre] = valor
    return out


# ───── Las ventanas abiertas ─────────────────────────────────────────────

_API = None
TOPE_VENTANAS, TOPE_TITULO = 8, 90


def _ventanas_api():
    global _API
    if _API is None:
        user32, dwm = ctypes.WinDLL("user32"), ctypes.WinDLL("dwmapi")
        asa = ctypes.c_void_p
        firma = ctypes.WINFUNCTYPE(ctypes.c_bool, asa, ctypes.c_void_p)
        user32.EnumWindows.argtypes = [firma, ctypes.c_void_p]
        user32.IsWindowVisible.argtypes = [asa]
        user32.GetWindow.argtypes, user32.GetWindow.restype = [asa, ctypes.c_uint], asa
        user32.GetWindowLongW.argtypes, user32.GetWindowLongW.restype = [asa, ctypes.c_int], ctypes.c_long
        user32.GetWindowTextLengthW.argtypes = [asa]
        user32.GetWindowTextW.argtypes = [asa, ctypes.c_wchar_p, ctypes.c_int]
        dwm.DwmGetWindowAttribute.argtypes = [asa, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
        _API = (user32, dwm, firma)
    return _API


def _titulos() -> list[str]:
    """Los titulos de las ventanas de la barra de tareas, de la de delante hacia atras."""
    user32, dwm, firma = _ventanas_api()
    titulos = []

    def mira(ventana, _):
        try:
            if not user32.IsWindowVisible(ventana) or user32.GetWindow(ventana, 4):     # con duena: un dialogo
                return True
            if user32.GetWindowLongW(ventana, -20) & 0x80:                              # de herramientas
                return True
            tapada = ctypes.c_int(0)
            dwm.DwmGetWindowAttribute(ventana, 14, ctypes.byref(tapada), 4)             # apps dormidas de Windows
            largo = user32.GetWindowTextLengthW(ventana)
            if tapada.value or not largo:
                return True
            texto = ctypes.create_unicode_buffer(largo + 1)
            user32.GetWindowTextW(ventana, texto, largo + 1)
            titulos.append(texto.value)
        except FALLOS:
            pass
        return len(titulos) < 60

    user32.EnumWindows(firma(mira), None)
    return titulos


def _propia(titulo: str) -> bool:
    return titulo == "LIV" or titulo.startswith("LIV - ") or titulo == "Program Manager"


def ver_ventanas(ver=None) -> bool:
    """Si el panel ensena las ventanas abiertas. Con un valor, lo cambia."""
    if ver is not None:
        lugar.ajusta(ver_ventanas=bool(ver))
    return lugar.ajustes().get("ver_ventanas") is not False


def ventanas():
    """La ventana que se estaba usando y las demas. Solo los titulos, y solo en la pantalla."""
    if not WINDOWS:
        return None
    if not ver_ventanas():
        return {"ver": False}
    titulos = [" ".join(t.split())[:TOPE_TITULO] for t in _titulos()]
    titulos = [t for t in titulos if t and not _propia(t)]
    return {"ver": True, "delante": titulos[0] if titulos else "",
            "otras": titulos[1:1 + TOPE_VENTANAS], "cuantas": len(titulos)}


# ───── Lo que mas se abre, y los ultimos archivos ───────────────────────

TOPE_ACCESOS, TOPE_RECIENTES = 6, 5
GUARDA_ACCESOS, GUARDA_RECIENTES = 40, 12
DE_SIEMPRE = (("descargas", "Descargas"), ("documentos", "Documentos"), ("escritorio", "Escritorio"))
DISCO = threading.Lock()


def _guardado() -> dict:
    got = lugar.lee(lugar.TABLERO, {})
    got = got if isinstance(got, dict) else {}
    accesos, archivos = got.get("accesos"), got.get("archivos")
    return {"accesos": {k: v for k, v in accesos.items() if isinstance(v, dict)} if isinstance(accesos, dict) else {},
            "archivos": [a for a in archivos if isinstance(a, dict) and a.get("ruta")] if isinstance(archivos, list) else []}


def _hoja(ruta: str) -> str:
    """El nombre de un archivo o carpeta, sin el camino. Vale para rutas de Windows y de las otras."""
    return str(ruta).replace("\\", "/").rstrip("/").rsplit("/", 1)[-1] or str(ruta)


def _rotulo(clase: str, nombre: str, donde: str) -> str:
    if clase == "programa":
        return nombre
    if clase == "pagina":
        return donde.split("://", 1)[-1].removeprefix("www.").strip("/").split("/")[0]
    return _hoja(donde)


def _apunta_archivo(todo: dict, ruta: str, que: str) -> None:
    igual = ruta.lower()
    todo["archivos"] = ([{"ruta": ruta, "que": que, "cuando": time.time()}]
                        + [a for a in todo["archivos"] if str(a["ruta"]).lower() != igual])[:GUARDA_RECIENTES]


def anota(clase: str, nombre: str, donde: str) -> None:
    """Apuntar lo que se acaba de abrir. Nunca falla: un panel no puede romper una orden."""
    try:
        with DISCO:
            todo = _guardado()
            if clase == "ruta" and Path(donde).is_file():
                _apunta_archivo(todo, donde, "abierto")
            else:
                clave = donde.lower()
                uno = todo["accesos"].get(clave) or {"veces": 0}
                # Para volver a abrirlo: un programa por su nombre, lo demas por donde esta.
                uno.update(clase=clase, nombre=_rotulo(clase, nombre, donde),
                           que=nombre if clase == "programa" else donde,
                           veces=int(uno.get("veces") or 0) + 1, ultima=time.time())
                todo["accesos"][clave] = uno
                if len(todo["accesos"]) > GUARDA_ACCESOS:
                    sobran = sorted(todo["accesos"], key=lambda k: _orden(todo["accesos"][k]))[GUARDA_ACCESOS:]
                    for k in sobran:
                        del todo["accesos"][k]
            lugar.guarda(lugar.TABLERO, todo)
    except FALLOS:
        pass


def anota_archivo(ruta, que: str) -> None:
    """Apuntar un archivo que LIV acaba de leer o de escribir. Tampoco falla nunca."""
    try:
        with DISCO:
            todo = _guardado()
            _apunta_archivo(todo, str(ruta), que)
            lugar.guarda(lugar.TABLERO, todo)
    except FALLOS:
        pass


def _orden(uno: dict):
    return (-int(uno.get("veces") or 0), -float(uno.get("ultima") or 0))


def _accesos() -> list[dict]:
    """Los que mas se abren; y hasta llenar, las carpetas de siempre."""
    usados = sorted(_guardado()["accesos"].values(), key=_orden)
    lista = [{"nombre": str(u.get("nombre") or ""), "clase": str(u.get("clase") or ""), "que": str(u.get("que") or "")}
             for u in usados if u.get("nombre") and u.get("que")][:TOPE_ACCESOS]
    puestos = {a["que"].lower() for a in lista}
    for clave, nombre in DE_SIEMPRE:
        if len(lista) >= TOPE_ACCESOS:
            break
        sitio = _seguro(lambda: pc.carpeta(clave))
        if sitio and str(sitio).lower() not in puestos:
            lista.append({"nombre": nombre, "clase": "carpeta", "que": str(sitio)})
    return lista


def accesos() -> list[dict]:
    return [{"nombre": a["nombre"], "clase": a["clase"]} for a in _accesos()]


def _recientes() -> list[dict]:
    return _guardado()["archivos"][:TOPE_RECIENTES]


def recientes() -> list[dict]:
    return [{"nombre": _hoja(a["ruta"]), "que": str(a.get("que") or ""),
             "cuando": float(a.get("cuando") or 0)} for a in _recientes()]


def abre(que: str, n, nombre: str) -> str:
    """Abrir, con un clic, un acceso o un archivo de los que ensena el panel.
    La ventana solo dice cual: lo que se abre sale de la lista de aqui, nunca de ella."""
    if que == "acceso":
        lista = [(a["nombre"], a["que"]) for a in _accesos()]
    elif que == "archivo":
        lista = [(_hoja(a["ruta"]), str(a["ruta"])) for a in _recientes()]
    else:
        raise Fallo("Eso no se puede abrir desde aqui.", "TABLERO_NO", 400)
    try:
        elegido = lista[int(n)]
    except (IndexError, TypeError, ValueError):
        elegido = None
    if elegido is None or elegido[0] != nombre:        # la lista ha cambiado entre que se pinto y el clic
        elegido = next((uno for uno in lista if uno[0] == nombre), None)
    if elegido is None:
        raise Fallo("Eso ya no esta en la lista.", "TABLERO_NADA", 404)
    return pc.abrir(elegido[1], anota)


def tecla(accion: str) -> str:
    """Una tecla de sonido, de las de la tabla."""
    return pc.tecla(accion)


def vivo(ligero: bool = False) -> dict:
    """Todo lo que pintan los paneles, de una vez. Con `ligero`, sin medir el PC ni mirar sus
    ventanas: lo que pide la ventana cuando el panel del PC no esta a la vista."""
    out = {"pendientes": _seguro(avisos.proximos) or [],
           "accesos": _seguro(accesos) or [],
           "archivos": _seguro(recientes) or [], "tiempo": _seguro(tiempo.visto),
           "encargos": _seguro(encargos.vistos) or [], "rutinas": _seguro(rutinas.vistas) or [],
           "agenda": _seguro(agenda.proximas) or [], "correo": _seguro(correo.resumen),
           "tareas": _seguro(tareas.vistas), "proyectos": _seguro(proyectos.resumen),
           "reuniones": _seguro(reuniones.resumen)}
    if ligero:
        return out | {"ligero": True}
    return out | {"sistema": sistema(), "ventanas": _seguro(ventanas)}
