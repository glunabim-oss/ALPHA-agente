"""El tiempo que hace en la ciudad que la persona ha dicho.

Es lo unico de los paneles que sale del PC: el nombre de la ciudad, al buscarla, y
sus coordenadas (las de la ciudad, redondeadas; no las de una casa), al pedir el
pronostico. Va a Open-Meteo, que no pide cuenta ni clave. Sin ciudad puesta no se
le pide nada a nadie.

A Claude la ciudad le llega solo cuando la persona pregunta por el tiempo: ahi el
modelo usa `dicho()` en vez de buscar en internet, que cuesta. En la conversacion
fluida, donde quien piensa es el modelo de ElevenLabs, se le da sin el nombre.

No bloquea nunca a la ventana: el pronostico se pide en un hilo aparte y los
paneles ensenan el ultimo que se tiene.

Los datos son de Open-Meteo.com (licencia CC BY 4.0) y su servicio gratuito es
para uso no comercial: por eso la ventana lo dice junto al pronostico.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime

from . import lugar
from .errores import Fallo

BUSCA = "https://geocoding-api.open-meteo.com/v1/search"
PRONOSTICO = "https://api.open-meteo.com/v1/forecast"
PLAZO = 8.0
TAMANO = 200_000
CADA = 20 * 60            # un pronostico vale veinte minutos
REINTENTA = 3 * 60        # tras un fallo, se espera antes de volver a pedir
TOPE = 60 * 60            # y si el servicio dice que se le ha pedido demasiado, una hora
CADUCA = 3 * 3600         # un pronostico de hace mas de tres horas ya no se ensena
DIAS = 4
LUGARES = 6

# Los codigos del tiempo de la OMM, como los documenta Open-Meteo: lo que se dice y que dibujo lleva.
CODIGOS = {
    0: ("despejado", "sol"), 1: ("casi despejado", "sol"), 2: ("nubes y claros", "claros"),
    3: ("nublado", "nubes"), 45: ("niebla", "niebla"), 48: ("niebla con escarcha", "niebla"),
    51: ("llovizna débil", "lluvia"), 53: ("llovizna", "lluvia"), 55: ("llovizna densa", "lluvia"),
    56: ("llovizna helada", "lluvia"), 57: ("llovizna helada densa", "lluvia"),
    61: ("lluvia débil", "lluvia"), 63: ("lluvia", "lluvia"), 65: ("lluvia fuerte", "lluvia"),
    66: ("lluvia helada", "lluvia"), 67: ("lluvia helada fuerte", "lluvia"),
    71: ("nevada débil", "nieve"), 73: ("nevada", "nieve"), 75: ("nevada fuerte", "nieve"),
    77: ("granos de nieve", "nieve"),
    80: ("chubascos débiles", "lluvia"), 81: ("chubascos", "lluvia"), 82: ("chubascos violentos", "lluvia"),
    85: ("chubascos de nieve", "nieve"), 86: ("chubascos fuertes de nieve", "nieve"),
    95: ("tormenta", "tormenta"), 96: ("tormenta con granizo", "tormenta"),
    97: ("tormenta fuerte", "tormenta"), 99: ("tormenta con granizo fuerte", "tormenta"),
}


def _pide(base: str, campos: dict) -> dict:
    """Una pregunta al servicio. Devuelve lo que contesta, o un Fallo que se puede ensenar."""
    peticion = urllib.request.Request(base + "?" + urllib.parse.urlencode(campos),
                                      headers={"Accept": "application/json", "User-Agent": "ALPHA"})
    try:
        with urllib.request.urlopen(peticion, timeout=PLAZO) as respuesta:
            dato = json.loads(respuesta.read(TAMANO).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise Fallo("El servicio del tiempo dice que se le ha pedido demasiado. Volveré a probar más tarde.",
                        "TIEMPO_TOPE", 503) from None
        raise Fallo(f"El servicio del tiempo ha contestado con un error ({exc.code}).",
                    "TIEMPO_FALLO", 502) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise Fallo("No hay conexión con el servicio del tiempo. Comprueba internet.",
                    "TIEMPO_SIN_RED", 503) from None
    except ValueError:
        raise Fallo("El servicio del tiempo ha contestado algo que no entiendo.", "TIEMPO_RARO", 502) from None
    if not isinstance(dato, dict):
        raise Fallo("El servicio del tiempo ha contestado algo que no entiendo.", "TIEMPO_RARO", 502)
    return dato


def _coordenadas(lat, lon):
    """Las dos, como numeros y dentro del mapa; o None."""
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):      # un NaN tampoco pasa de aqui
        return None
    return round(lat, 2), round(lon, 2)


# ───── La ciudad ─────────────────────────────────────────────────────────

def busca(ciudad) -> list[dict]:
    """Los sitios que se llaman asi. El nombre que se escribe viaja al servicio."""
    ciudad = " ".join(str(ciudad or "").split())
    if not 2 <= len(ciudad) <= 60:
        raise Fallo("Escribe el nombre de una ciudad.", "TIEMPO_CIUDAD", 400)
    dato = _pide(BUSCA, {"name": ciudad, "count": LUGARES, "language": "es", "format": "json"})
    lugares = []
    hallados = dato.get("results")
    for uno in hallados if isinstance(hallados, list) else []:
        if not isinstance(uno, dict):
            continue
        donde = _coordenadas(uno.get("latitude"), uno.get("longitude"))
        nombre = " ".join(str(uno.get("name") or "").split())[:60]
        if not donde or not nombre:
            continue
        zona = [" ".join(str(uno.get(campo) or "").split()) for campo in ("admin1", "country")]
        lugares.append({"nombre": nombre, "zona": " · ".join(z for z in zona if z and z != nombre)[:90],
                        "lat": donde[0], "lon": donde[1]})
    return lugares


def sitio() -> dict | None:
    """La ciudad guardada, si esta entera."""
    puesto = lugar.ajustes().get("tiempo")
    if not isinstance(puesto, dict):
        return None
    donde = _coordenadas(puesto.get("lat"), puesto.get("lon"))
    nombre = " ".join(str(puesto.get("nombre") or "").split())[:60]
    if not donde or not nombre:
        return None
    return {"nombre": nombre, "lat": donde[0], "lon": donde[1]}


def pon(nombre, lat, lon) -> dict:
    """Guardar la ciudad. Desde aqui, los paneles piden su pronostico."""
    donde = _coordenadas(lat, lon)
    nombre = " ".join(str(nombre or "").split())[:60]
    if not donde or not nombre:
        raise Fallo("Ese sitio no vale.", "TIEMPO_SITIO", 400)
    puesto = {"nombre": nombre, "lat": donde[0], "lon": donde[1]}
    lugar.ajusta(tiempo=puesto)
    return puesto


def quita() -> None:
    """Olvidar la ciudad: no se vuelve a pedir nada."""
    lugar.ajusta(tiempo=None)
    with CERROJO:
        ESTADO.para, ESTADO.lectura, ESTADO.fallo = None, None, ""


# ───── El pronostico ─────────────────────────────────────────────────────

def _entero(valor):
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    return round(numero) if abs(numero) < 1000 else None        # un NaN tampoco pasa de aqui


def de_pronostico(dato) -> dict | None:
    """De lo que contesta el servicio, lo que pintan los paneles. None si no trae la temperatura."""
    ahora = dato.get("current") if isinstance(dato, dict) else None
    if not isinstance(ahora, dict):
        return None
    grados = _entero(ahora.get("temperature_2m"))
    if grados is None or isinstance(ahora.get("temperature_2m"), bool):
        return None
    dice, dibujo = CODIGOS.get(_entero(ahora.get("weather_code")), ("", ""))
    if ahora.get("is_day") == 0 and dibujo in ("sol", "claros"):
        dibujo = "luna"
    visto = {"grados": grados, "dice": dice, "dibujo": dibujo}
    for clave, campo in (("siente", "apparent_temperature"), ("viento", "wind_speed_10m")):
        numero = _entero(ahora.get(campo))
        if numero is not None:
            visto[clave] = numero
    diario = dato.get("daily") if isinstance(dato.get("daily"), dict) else {}

    def de(campo, i):
        lista = diario.get(campo)
        return _entero(lista[i]) if isinstance(lista, list) and i < len(lista) else None

    visto["dias"] = []
    fechas = diario.get("time")
    for i, fecha in enumerate(fechas[:DIAS] if isinstance(fechas, list) else []):
        alta, baja = de("temperature_2m_max", i), de("temperature_2m_min", i)
        if alta is None or baja is None or not isinstance(fecha, str):
            continue
        dia = {"fecha": fecha[:10], "max": alta, "min": baja}
        dice, dibujo = CODIGOS.get(de("weather_code", i), ("", ""))
        if dice:
            dia["dice"], dia["dibujo"] = dice, dibujo
        lluvia = de("precipitation_probability_max", i)
        if lluvia is not None:
            dia["lluvia"] = max(0, min(100, lluvia))
        visto["dias"].append(dia)
    return visto


def pronostico(lat: float, lon: float) -> dict:
    """Preguntar por el tiempo de ahora y de los proximos dias en esas coordenadas."""
    return _pide(PRONOSTICO, {
        "latitude": lat, "longitude": lon,
        "current": "temperature_2m,apparent_temperature,is_day,weather_code,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "timezone": "auto", "forecast_days": DIAS})


class _Estado:
    def __init__(self):
        self.para = None          # la ciudad de la que es lo que se tiene
        self.lectura = None       # lo ultimo que se leyo
        self.cuando = 0.0         # y cuando (hora del reloj)
        self.intento = None       # cuando se pidio por ultima vez (reloj que no retrocede)
        self.espera = REINTENTA   # cuanto esperar antes de volver a pedir
        self.fallo = ""
        self.hilo = None


ESTADO, CERROJO = _Estado(), threading.Lock()


def _trae(donde: dict) -> None:
    lectura, fallo, espera = None, "", REINTENTA
    try:
        lectura = de_pronostico(pronostico(donde["lat"], donde["lon"]))
        if lectura is None:
            fallo = "El servicio del tiempo ha contestado algo que no entiendo."
    except Fallo as exc:
        fallo, espera = str(exc), TOPE if exc.code == "TIEMPO_TOPE" else REINTENTA
    except Exception:                                 # noqa: BLE001 - un panel no tumba nada
        fallo = "No he podido leer el tiempo."
    with CERROJO:
        ESTADO.hilo = None
        if ESTADO.para != donde:                      # cambio la ciudad mientras se preguntaba
            return
        ESTADO.espera = espera
        if lectura is None:
            ESTADO.fallo = fallo
        else:
            ESTADO.lectura, ESTADO.cuando, ESTADO.fallo = lectura, time.time(), ""


def visto() -> dict | None:
    """Lo que ensenan los paneles: None sin ciudad; si no, el ultimo pronostico, o que se espera, o el fallo.

    Si el pronostico se ha quedado viejo, pide otro en un hilo aparte y devuelve ya lo que hay.
    """
    donde = sitio()
    if not donde:
        return None
    ahora = time.time()
    with CERROJO:
        e = ESTADO
        if e.para != donde:                           # ciudad nueva: lo anterior no vale
            e.para, e.lectura, e.cuando, e.intento, e.fallo = donde, None, 0.0, None, ""
        fresca = e.lectura is not None and 0 <= ahora - e.cuando < CADA
        toca = e.intento is None or time.monotonic() - e.intento >= e.espera
        if not fresca and e.hilo is None and toca:
            e.intento = time.monotonic()
            e.hilo = threading.Thread(target=_trae, args=(donde,), daemon=True, name="alpha-tiempo")
            e.hilo.start()
        out = {"lugar": donde["nombre"]}
        if e.lectura is not None and 0 <= ahora - e.cuando < CADUCA:
            out.update(e.lectura)
            out["cuando"] = int(e.cuando)
        elif e.fallo:
            out["fallo"] = e.fallo
        else:
            out["espera"] = True
        return out


# ───── Lo que se le da al modelo ──────────────────────────────────────────
SEMANA = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
SIN_CIUDAD = ("No hay ninguna ciudad puesta en el panel «El tiempo» de la ventana. Dile a la persona que la "
              "escriba ahí y podrás decírselo al momento. Si te ha dicho de qué sitio lo quiere, búscalo en internet.")


def _al_dia(donde: dict) -> tuple[dict, float]:
    """El pronostico de la ciudad del panel: el que hay si es reciente; si no, uno recien pedido.

    Respeta las mismas esperas que el panel: preguntar muchas veces no hace que se le insista
    al servicio. Si no se puede pedir y lo que hay no ha caducado, vale lo que hay.
    """
    with CERROJO:
        e = ESTADO
        if e.para != donde:
            e.para, e.lectura, e.cuando, e.intento, e.fallo = donde, None, 0.0, None, ""
        fresca = e.lectura is not None and 0 <= time.time() - e.cuando < CADA
        toca = e.intento is None or time.monotonic() - e.intento >= e.espera
        hilo = e.hilo
        pido = not fresca and hilo is None and toca
        if pido:
            e.intento, e.hilo = time.monotonic(), threading.current_thread()
    if pido:
        _trae(donde)                                  # aqui mismo: quien pregunta espera la respuesta
    elif not fresca and hilo is not None:
        hilo.join(PLAZO + 2)                          # el panel ya lo estaba pidiendo
    with CERROJO:
        e = ESTADO
        if e.para == donde and e.lectura is not None and 0 <= time.time() - e.cuando < CADUCA:
            return e.lectura, e.cuando
        fallo = e.fallo if e.para == donde else ""
    raise Fallo(fallo or "No he podido leer el tiempo.", "TIEMPO_NADA", 503)


def _dia(fecha: str, hoy: date) -> str:
    try:
        dia = date.fromisoformat(fecha)
    except ValueError:
        return fecha
    nombre = f"{SEMANA[dia.weekday()]} {dia.day}"
    return {0: "Hoy, " + nombre, 1: "Mañana, " + nombre}.get((dia - hoy).days, nombre.capitalize())


def dicho(nombra: bool = True) -> str:
    """El tiempo de la ciudad del panel, en frases, para que el modelo conteste sin buscar en internet.

    Con `nombra` falso no se dice que ciudad es: asi se le da a quien no tiene por que saberla.
    """
    donde = sitio()
    if not donde:
        return SIN_CIUDAD
    lectura, cuando = _al_dia(donde)
    leido = datetime.fromtimestamp(cuando)
    partes = [f"{lectura['grados']} grados"]
    if lectura.get("dice"):
        partes.append(lectura["dice"])
    if "siente" in lectura:
        partes.append(f"sensación de {lectura['siente']}")
    if "viento" in lectura:
        partes.append(f"viento de {lectura['viento']} km/h")
    lugar = donde["nombre"] if nombra else "la ciudad que la persona tiene puesta en el panel (su nombre no se te da)"
    viejo = "" if time.time() - cuando < CADA + REINTENTA else " y no he podido actualizarlo"
    lineas = [f"El tiempo en {lugar}, leído a las {leido:%H:%M}{viejo}. Ahora: {', '.join(partes)}."]
    for dia in lectura.get("dias", ()):
        trozos = [dia["dice"]] if dia.get("dice") else []
        trozos += [f"máxima {dia['max']}", f"mínima {dia['min']}"]
        if "lluvia" in dia:
            trozos.append(f"probabilidad de lluvia {dia['lluvia']} %")
        lineas.append(f"{_dia(dia['fecha'], leido.date())}: {', '.join(trozos)}.")
    lineas.append("Son datos de Open-Meteo. Contesta solo lo que te han preguntado, en una o dos frases.")
    return "\n".join(lineas)
