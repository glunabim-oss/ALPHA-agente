"""El permiso de Google: entrar con tu cuenta en tu navegador, sin que LIV vea tu contrasena.

Es el camino que Google pide a los programas de escritorio (OAuth 2.0 con PKCE y
vuelta a 127.0.0.1). La persona crea en su consola de Google un «cliente» propio
y le da a LIV sus dos datos. Al conectar se abre Google en el navegador, ella
acepta, y Google devuelve un codigo a este PC. Con el, LIV pide dos llaves: una
de una hora, que solo vive en memoria, y otra para renovarla, que se guarda
cifrada. Al desconectar se le pide a Google que las anule.

Gmail y Calendar se conceden por separado, y cada uno pide lo justo: Gmail, leer
y escribir borradores; Calendar, ver y apuntar citas.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

from . import llaves
from .errores import Fallo

ENTRA = "https://accounts.google.com/o/oauth2/v2/auth"
CANJEA = "https://oauth2.googleapis.com/token"
ANULA = "https://oauth2.googleapis.com/revoke"
CLIENTE = "google"                    # donde se guardan los dos datos del cliente: los comparten Gmail y Calendar
_BASE = "https://www.googleapis.com/auth/"
PERMISOS = {
    "gmail": (_BASE + "gmail.readonly", _BASE + "gmail.compose"),
    "calendar": (_BASE + "calendar.calendarlist.readonly", _BASE + "calendar.events.freebusy",
                 _BASE + "calendar.events"),
}
ESPERA = 5 * 60                       # lo que se espera a que la persona acepte
PLAZO = 25
IDENT = re.compile(r"[0-9]{4,20}-[a-z0-9]{8,64}\.apps\.googleusercontent\.com")
SECRETO = re.compile(r"[A-Za-z0-9_-]{10,200}")

_ACCESO: dict[str, tuple[str, float]] = {}     # la llave de una hora de cada uno: solo en memoria
_CURSO: dict[str, dict] = {}                   # como va cada permiso que se esta pidiendo
_CERROJO = threading.RLock()

PAGINA = ("<!doctype html><html lang=es><meta charset=utf-8><title>LIV</title>"
          "<body style='font:18px system-ui;margin:15vh auto;max-width:32em;text-align:center;color:#12304f'>"
          "<h1 style='font-weight:600'>%s</h1><p>%s</p>")


def _pide(url: str, campos: dict) -> dict:
    """Una peticion a Google. Los errores salen sin los datos que se mandaron."""
    peticion = urllib.request.Request(url, data=urllib.parse.urlencode(campos).encode("ascii"),
                                      headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(peticion, timeout=PLAZO) as respuesta:
            crudo = respuesta.read(200_000)
    except urllib.error.HTTPError as exc:
        try:
            dicho = json.loads(exc.read(20_000).decode("utf-8", "replace"))
        except ValueError:
            dicho = {}
        cual = str(dicho.get("error") or "") if isinstance(dicho, dict) else ""
        if cual == "invalid_grant":
            raise Fallo("Google ya no acepta el permiso que le diste a LIV. Pulsa «Conectar» otra vez en "
                        "«Conexiones».", "GOOGLE_CADUCA", 401) from None
        if cual in ("invalid_client", "unauthorized_client"):
            raise Fallo("Google no reconoce el ID de cliente o su secreto. Vuelve a copiarlos de tu consola de "
                        "Google.", "GOOGLE_CLIENTE", 401) from None
        raise Fallo(f"Google ha contestado con un error ({cual or exc.code}).", "GOOGLE_FALLO", 502) from None
    except (OSError, ValueError) as exc:
        raise Fallo(f"No he podido hablar con Google ({type(exc).__name__}).", "GOOGLE_RED", 502) from None
    try:
        dato = json.loads(crudo.decode("utf-8") or "{}")
    except ValueError:
        dato = {}
    return dato if isinstance(dato, dict) else {}


def pon_cliente(ident, secreto) -> None:
    ident, secreto = str(ident or "").strip(), str(secreto or "").strip()
    if not IDENT.fullmatch(ident):
        raise Fallo("Ese ID de cliente no tiene la forma de los de Google: acaba en "
                    ".apps.googleusercontent.com.", "GOOGLE_IDENT", 400)
    if not SECRETO.fullmatch(secreto):
        raise Fallo("Ese secreto de cliente no tiene la forma de los de Google.", "GOOGLE_SECRETO", 400)
    llaves.guarda(CLIENTE, cliente=ident)
    llaves.pon(CLIENTE, "secreto", secreto)


def hay_cliente() -> bool:
    return bool(llaves.lee(CLIENTE).get("cliente")) and llaves.hay(CLIENTE, "secreto")


def _cliente() -> dict:
    ident, secreto = str(llaves.lee(CLIENTE).get("cliente") or ""), llaves.saca(CLIENTE, "secreto")
    if not (ident and secreto):
        raise Fallo("Faltan los datos de tu cliente de Google. Ponlos en «Conexiones».", "GOOGLE_SIN_CLIENTE", 409)
    return {"client_id": ident, "client_secret": secreto}


def dado(cual: str) -> bool:
    return llaves.hay(cual, "renueva")


def como_va(cual: str) -> dict:
    return dict(_CURSO.get(cual) or {})


# ───── Pedir el permiso ───────────────────────────────────────────────────

def empieza(cual: str, al_acabar=None, abre=None) -> str:
    """Abre Google en el navegador y se queda esperando la vuelta. Devuelve la direccion abierta."""
    datos = _cliente()
    estado, prueba = secrets.token_urlsafe(24), secrets.token_urlsafe(64)
    reto = base64.urlsafe_b64encode(hashlib.sha256(prueba.encode("ascii")).digest()).decode("ascii").rstrip("=")
    curso = {"estado": "esperando", "dice": "", "llave": estado}

    class Vuelta(BaseHTTPRequestHandler):
        timeout = 20

        def log_message(self, *_a):               # la direccion trae el codigo: no se escribe en ningun sitio
            pass

        def do_GET(self):
            partes = urllib.parse.urlsplit(self.path)
            pide = {k: v[0] for k, v in urllib.parse.parse_qs(partes.query).items()}
            # Solo vale la vuelta de la peticion que ha abierto LIV: cualquier otra se ignora.
            if partes.path != "/" or not secrets.compare_digest(str(pide.get("state") or ""), estado):
                self.send_error(404)
                return
            try:
                if pide.get("error") or not pide.get("code"):
                    raise Fallo("No le has dado permiso a LIV en Google.", "GOOGLE_NO", 403)
                _canjea(cual, datos, pide["code"], prueba, vuelve)
                curso.update(estado="hecho", dice="")
                titulo, cuerpo = "Listo", "LIV ya tiene permiso. Puedes cerrar esta pestaña y volver a LIV."
            except Fallo as fallo:
                curso.update(estado="fallo", dice=str(fallo))
                titulo, cuerpo = "No ha podido ser", "Vuelve a LIV: ahí dice qué ha pasado."
            dentro = (PAGINA % (titulo, cuerpo)).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(dentro)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(dentro)

    servidor = HTTPServer(("127.0.0.1", 0), Vuelta)
    servidor.timeout = 1
    vuelve = f"http://127.0.0.1:{servidor.server_address[1]}/"
    with _CERROJO:
        _CURSO[cual] = curso                      # uno nuevo deja sin valor al anterior

    def espera():
        limite = time.monotonic() + ESPERA
        try:
            while curso["estado"] == "esperando" and _CURSO.get(cual) is curso and time.monotonic() < limite:
                servidor.handle_request()
        finally:
            servidor.server_close()
        if curso["estado"] == "esperando":
            curso.update(estado="fallo", dice="No ha llegado la respuesta de Google. Pulsa «Conectar» otra vez.")
        if curso["estado"] == "hecho" and al_acabar is not None:
            al_acabar()
    url = ENTRA + "?" + urllib.parse.urlencode({
        "client_id": datos["client_id"], "redirect_uri": vuelve, "response_type": "code",
        "scope": " ".join(PERMISOS[cual]), "state": estado, "code_challenge": reto,
        "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent"})
    threading.Thread(target=espera, daemon=True, name="liv-google").start()
    (abre or webbrowser.open)(url)
    return url


def _canjea(cual: str, datos: dict, codigo: str, prueba: str, vuelve: str) -> None:
    got = _pide(CANJEA, {**datos, "code": codigo, "code_verifier": prueba, "redirect_uri": vuelve,
                         "grant_type": "authorization_code"})
    if not got.get("access_token") or not got.get("refresh_token"):
        raise Fallo("Google no ha dado un permiso que dure. Pulsa «Conectar» otra vez.", "GOOGLE_CORTO", 502)
    dados = set(str(got.get("scope") or "").split())
    if dados and not set(PERMISOS[cual]) <= dados:
        raise Fallo("En la página de Google hay que marcar todas las casillas de permiso. Pulsa «Conectar» otra vez.",
                    "GOOGLE_CASILLAS", 403)
    llaves.pon(cual, "renueva", str(got["refresh_token"]))
    _apunta(cual, got)


def _apunta(cual: str, got: dict) -> None:
    try:
        dura = max(60, int(got.get("expires_in") or 3600))
    except (TypeError, ValueError):
        dura = 3600
    _ACCESO[cual] = (str(got["access_token"]), time.time() + dura - 60)


class Acceso:
    """La llave de una hora, renovada cuando toca."""

    def __init__(self, cual: str):
        self.cual = cual

    def __eq__(self, otra):
        return type(otra) is type(self) and otra.cual == self.cual

    def __hash__(self):
        return hash(self.cual)

    def da(self) -> str:
        with _CERROJO:
            llave, vence = _ACCESO.get(self.cual) or ("", 0.0)
            if not llave or time.time() >= vence:
                self._otra()
                llave = _ACCESO[self.cual][0]
            return llave

    def renueva(self) -> bool:
        with _CERROJO:
            self._otra()
            return True

    def _otra(self) -> None:
        guardada = llaves.saca(self.cual, "renueva")
        if not guardada:
            raise Fallo("LIV no tiene permiso de Google para eso. Pulsa «Conectar» en «Conexiones».",
                        "GOOGLE_SIN_PERMISO", 409)
        try:
            got = _pide(CANJEA, {**_cliente(), "refresh_token": guardada, "grant_type": "refresh_token"})
        except Fallo as fallo:
            if fallo.code == "GOOGLE_CADUCA":
                llaves.quita(self.cual, "renueva")          # ya no vale: que la ventana lo diga
                _ACCESO.pop(self.cual, None)
            raise
        if not got.get("access_token"):
            raise Fallo("Google no ha renovado el permiso.", "GOOGLE_FALLO", 502)
        if got.get("refresh_token"):
            llaves.pon(self.cual, "renueva", str(got["refresh_token"]))
        _apunta(self.cual, got)


def quita(cual: str) -> bool:
    """Olvida el permiso y le pide a Google que lo anule. Falso si Google no ha contestado."""
    with _CERROJO:
        _CURSO.pop(cual, None)
        _ACCESO.pop(cual, None)
        try:
            guardada = llaves.saca(cual, "renueva")
        except Fallo:
            guardada = ""
        llaves.quita(cual, "renueva")
    if not guardada:
        return True
    try:
        _pide(ANULA, {"token": guardada})
    except Fallo:
        return False
    return True
