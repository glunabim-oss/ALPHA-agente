"""La conexion con Claude: el paquete, la clave, el cliente y lo que cuesta.

Aqui no se decide nada: `agente.py` decide. Esto es la parte aburrida, y la que
mas veces falla por motivos de fuera (sin paquete, sin clave, sin internet), asi
que cada fallo sale con su motivo y con lo que hay que hacer.
"""
from __future__ import annotations

import importlib
import importlib.util
import os
import subprocess
import sys
import threading
import time

from . import lugar
from .errores import Fallo

# Precio oficial por millon de tokens: (entrada, salida, lectura de cache,
# escritura de cache). La escritura cuesta 1,25 veces la entrada.
PRECIOS = {
    "claude-opus-5-6":   (4.00, 20.00, 0.20, 5.00),
    "claude-sonnet-5-6": (2.00, 10.00, 0.10, 2.50),
    "claude-haiku-5-5":  (0.10, 0.50, 0.01, 0.125),
}
NOMBRES = {"claude-opus-5-6": "Opus", "claude-sonnet-5-6": "Sonnet",
           "claude-haiku-5-5": "Haiku"}
MODELO = "claude-opus-5-6"
# «Auto»: la conversacion va con el rapido, y lo que pide pensar despacio se le
# consulta al capaz. Asi lo facil sale al momento y barato, y lo dificil no se improvisa.
AUTO, RAPIDO, CAPAZ = "auto", "claude-haiku-5-5", "claude-opus-5-6"
BUSQUEDA = 10.0 / 1000          # dolares por busqueda en internet

_CLIENTE = None


# ───── El paquete ─────────────────────────────────────────────────────────

def _con_carpeta() -> None:
    """Poner la carpeta de paquetes de ALPHA a la vista, una sola vez."""
    carpeta = str(lugar.PAQUETES)
    if lugar.PAQUETES.is_dir() and carpeta not in sys.path:
        sys.path.insert(0, carpeta)
        importlib.invalidate_caches()


def calienta() -> None:
    """Cargar el paquete de Claude al abrir: tarda uno o dos segundos, y si no
    los paga la primera frase. No llama a Claude ni gasta nada."""
    try:
        _sdk()
        if hay_clave():
            cliente()
    except Fallo:
        pass


def paquete_listo() -> bool:
    """Si el paquete de Claude se puede cargar. Mira, no carga."""
    _con_carpeta()
    try:
        return importlib.util.find_spec("anthropic") is not None
    except (ImportError, ValueError):
        return False


def _sdk():
    _con_carpeta()
    try:
        import anthropic
    except ImportError as exc:
        raise Fallo("Falta el paquete de Claude. Cierra ALPHA y vuelve a abrir "
                    "INICIAR_ALPHA.cmd con internet: lo instala solo.",
                    "SIN_PAQUETE", 409) from exc
    return anthropic


def instala() -> dict:
    """Instalar el paquete de Claude en la carpeta de ALPHA. Necesita internet."""
    lugar.PAQUETES.mkdir(parents=True, exist_ok=True)
    orden = [sys.executable, "-m", "pip", "install", "--upgrade", "--quiet",
             "--disable-pip-version-check", "--target", str(lugar.PAQUETES), "anthropic"]
    try:
        hecho = subprocess.run(orden, capture_output=True, timeout=900)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Fallo(f"No se ha podido lanzar la instalacion ({type(exc).__name__}).",
                    "INSTALA_FALLO", 500) from exc
    if hecho.returncode:
        dicho = " ".join((hecho.stderr or b"").decode("utf-8", "replace").split())[-300:]
        raise Fallo("La instalacion del paquete de Claude ha fallado. " + dicho,
                    "INSTALA_FALLO", 502)
    if not paquete_listo():
        raise Fallo("El paquete se instalo pero no se deja cargar.", "INSTALA_FALLO", 500)
    return {"version": _sdk().__version__, "donde": str(lugar.PAQUETES)}


# ───── La clave ───────────────────────────────────────────────────────────

def hay_clave() -> bool:
    """Si hay con que llamar. No devuelve la clave: solo dice si esta."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return True
    try:
        return bool(lugar.CLAVE.read_text(encoding="utf-8").strip())
    except OSError:
        return False


def _clave() -> str:
    got = os.environ.get("ANTHROPIC_API_KEY") or ""
    if not got:
        try:
            got = lugar.CLAVE.read_text(encoding="utf-8").strip()
        except OSError:
            got = ""
    if not got:
        raise Fallo("Falta tu clave de Claude. Pegala en la pantalla de ALPHA.",
                    "SIN_CLAVE", 409)
    return got


def _pulida(valor) -> str:
    valor = "".join(str(valor or "").split())
    if not valor:
        raise Fallo("La clave esta vacia.", "CLAVE_VACIA", 400)
    if not valor.startswith("sk-ant-"):
        raise Fallo("Eso no parece una clave de Claude: empiezan por sk-ant-.",
                    "CLAVE_RARA", 400)
    return valor


def comprueba_clave(valor: str, hace=None) -> bool:
    """Pregunta a Claude si esa clave vale, antes de guardarla. No gasta nada.

    Devuelve True si Claude la acepta y False si no se ha podido preguntar (sin
    internet, Claude caido): entonces se guarda igual y se dice. Si Claude la
    rechaza, lanza el fallo y NO se guarda: una clave mal copiada no se queda
    puesta sin forma de saberlo.
    """
    valor = _pulida(valor)
    a = _sdk()
    preguntador = hace(valor) if hace else a.Anthropic(api_key=valor, max_retries=0, timeout=20.0)
    try:
        preguntador.models.list(limit=1)           # la llamada mas barata que pide la clave
    except a.AuthenticationError:
        raise Fallo("Claude no acepta esa clave. Copiala entera desde platform.claude.com "
                    "(API keys) y pegala otra vez.", "CLAVE_MALA", 401) from None
    except a.PermissionDeniedError:
        return True                                # la clave existe; lo que pueda hacer se vera al usarla
    except a.APIError:
        return False
    return True


def guarda_clave(valor: str) -> dict:
    valor = _pulida(valor)
    try:
        lugar.CLAVE.parent.mkdir(parents=True, exist_ok=True)
        lugar.CLAVE.write_text(valor, encoding="utf-8")
        os.chmod(lugar.CLAVE, 0o600)
    except OSError as exc:
        raise Fallo(f"No se ha podido guardar la clave ({type(exc).__name__}).",
                    "CLAVE_DISCO", 500) from exc
    olvida_cliente()
    return {"guardada": True}


def quita_clave() -> dict:
    try:
        lugar.CLAVE.unlink()
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise Fallo(f"No se ha podido borrar la clave ({type(exc).__name__}).",
                    "CLAVE_DISCO", 500) from exc
    olvida_cliente()
    return {"guardada": False}


# ───── El cliente ─────────────────────────────────────────────────────────

def cliente():
    """El cliente, guardado entre llamadas para no abrir conexion cada vez."""
    global _CLIENTE
    if _CLIENTE is None:
        _CLIENTE = _sdk().Anthropic(api_key=_clave(), max_retries=2, timeout=120.0)
    return _CLIENTE


def olvida_cliente() -> None:
    global _CLIENTE
    _CLIENTE = None


def traduce(exc) -> Fallo:
    """El fallo del paquete, dicho de forma que se pueda arreglar."""
    if isinstance(exc, Fallo):
        return exc
    try:
        a = _sdk()
    except Fallo as sin:
        return sin
    # Lo que dice la API, sin la respuesta entera: es lo que hay que leer.
    cuerpo = getattr(exc, "body", None)
    dicho = ""
    if isinstance(cuerpo, dict):
        dicho = str((cuerpo.get("error") or {}).get("message") or "")
    dicho = " ".join((dicho or str(exc)).split())[:300]
    if isinstance(exc, a.AuthenticationError):
        return Fallo("La clave de Claude no vale. Pega otra en la pantalla de ALPHA.",
                     "CLAVE_MALA", 401)
    if isinstance(exc, a.PermissionDeniedError):
        return Fallo("Tu clave no tiene permiso para esto. " + dicho, "CLAVE_PERMISO", 403)
    if isinstance(exc, a.NotFoundError):
        return Fallo("Ese modelo no esta disponible para tu cuenta. " + dicho,
                     "MODELO_FALTA", 404)
    if isinstance(exc, a.RateLimitError):
        return Fallo("Claude va saturado o has llegado a tu limite. Prueba en un "
                     "momento. " + dicho, "NUBE_LLENA", 429)
    if isinstance(exc, a.APIConnectionError):
        return Fallo("No hay conexion con Claude. Comprueba internet.", "SIN_RED", 503)
    if isinstance(exc, a.APIStatusError):
        codigo = getattr(exc, "status_code", 0)
        if codigo >= 500:
            return Fallo("Claude ha fallado por su lado. Prueba otra vez.", "NUBE_CAIDA", 502)
        return Fallo("Claude ha rechazado la peticion: " + dicho, "NUBE_RECHAZA", 502)
    return Fallo(f"Fallo hablando con Claude ({type(exc).__name__}): {dicho}",
                 "NUBE_FALLO", 502)


# ───── Lo que cuesta ──────────────────────────────────────────────────────

def coste(uso, modelo: str) -> dict:
    """Lo que costo una llamada, en dolares, a partir de lo que dice la API."""
    def n(nombre):
        try:
            return int(getattr(uso, nombre, 0) or 0)
        except (TypeError, ValueError):
            return 0
    entra, sale = n("input_tokens"), n("output_tokens")
    lee, escribe = n("cache_read_input_tokens"), n("cache_creation_input_tokens")
    busca = 0
    servidor = getattr(uso, "server_tool_use", None)
    if servidor is not None:
        try:
            busca = int(getattr(servidor, "web_search_requests", 0) or 0)
        except (TypeError, ValueError):
            busca = 0
    p = PRECIOS.get(modelo) or PRECIOS[MODELO]
    usd = (entra * p[0] + sale * p[1] + lee * p[2] + escribe * p[3]) / 1e6 + busca * BUSQUEDA
    return {"usd": round(usd, 6), "entra": entra, "sale": sale, "cache": lee,
            "escribe": escribe, "busquedas": busca}


_SUMA = threading.Lock()


def apunta(usd: float) -> dict:
    """Sumar al gasto del mes. Es una cuenta de ALPHA: la factura la da Anthropic."""
    mes = time.strftime("%Y-%m")
    with _SUMA:                   # leer, sumar y guardar de una vez: los encargos tambien apuntan
        got = lugar.lee(lugar.GASTO, {})
        if not isinstance(got, dict) or got.get("mes") != mes:
            got = {"mes": mes, "usd": 0.0, "llamadas": 0}
        got["usd"] = round(float(got.get("usd", 0.0)) + float(usd), 6)
        got["llamadas"] = int(got.get("llamadas", 0)) + 1
        try:
            lugar.guarda(lugar.GASTO, got)
        except OSError:
            pass                  # No poder apuntar no es motivo para no contestar.
    return got


def gasto() -> dict:
    mes = time.strftime("%Y-%m")
    got = lugar.lee(lugar.GASTO, {})
    if not isinstance(got, dict) or got.get("mes") != mes:
        return {"mes": mes, "usd": 0.0, "llamadas": 0}
    return got
