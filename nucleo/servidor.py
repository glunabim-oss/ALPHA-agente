"""La puerta entre la pantalla y el agente. Solo escucha en este PC.

Dos clases de respuesta: las normales, que contestan y acaban, y los turnos, que
van contando lo que pasa linea a linea mientras pasa (texto, acciones, audio).

Lo que protege la puerta: solo atiende a 127.0.0.1, solo a quien trae la clave
de la ventana —que viaja en la direccion, tras la almohadilla, y nunca llega al
servidor en una peticion de pagina—, y solo sirve los archivos de una lista.
"""
from __future__ import annotations

import json
import os
import queue
import secrets
import socket
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import (VERSION, agenda, avisos, conectores, contactos, correo, diario, encargos, escenas, fluida, habilidades, instala, lugar, maquina, nube, programas, proyectos, registro, reuniones, rutinas, tareas,
               tablero,
               tecla, tiempo, vozpro)
from .agente import Agente
from .errores import Fallo
from .habla import Hablador, SinMarcas, nombra, sin_marcas

WEB = Path(__file__).resolve().parent.parent / "ui"
ARCHIVOS = {
    "/": ("index.html", "text/html"), "/cara.css": ("cara.css", "text/css"),
    "/cara.js": ("cara.js", "text/javascript"), "/oido.js": ("oido.js", "text/javascript"),
    "/puente.js": ("puente.js", "text/javascript"), "/tablero.js": ("tablero.js", "text/javascript"),
    "/escenas.js": ("escenas.js", "text/javascript"),
    # Las reuniones: grabarlas con el microfono de la ventana, y su panel.
    "/graba.js": ("graba.js", "text/javascript"), "/reuniones.js": ("reuniones.js", "text/javascript"),
    # Las conexiones con los programas de la persona, y su panel.
    "/conexiones.js": ("conexiones.js", "text/javascript"),
    # La libreria oficial de ElevenLabs para la conversacion fluida, y su audio. Solo se pide en ese modo.
    "/elevenlabs.js": ("elevenlabs.js", "text/javascript"),
    "/elevenlabs-entra.js": ("elevenlabs-entra.js", "text/javascript"),
    "/elevenlabs-sale.js": ("elevenlabs-sale.js", "text/javascript"),
    "/rostro.jpg": ("rostro.jpg", "image/jpeg"), "/cerrados.jpg": ("cerrados.jpg", "image/jpeg"),
    "/boca1.jpg": ("boca1.jpg", "image/jpeg"), "/boca2.jpg": ("boca2.jpg", "image/jpeg"),
    # El busto sobre el que va la cara, su relieve (para que la cabeza gire) y su silueta.
    "/busto.jpg": ("busto.jpg", "image/jpeg"), "/relieve.png": ("relieve.png", "image/png"),
    "/silueta.png": ("silueta.png", "image/png"),
    "/icono.svg": ("icono.svg", "image/svg+xml"),
    # La marca de GELA Engineering Lab (la cabecera) y los trazos de plano de detras del retrato.
    "/gela.svg": ("gela.svg", "image/svg+xml"), "/plano.svg": ("plano.svg", "image/svg+xml"),
    # La letra de la ventana donde no hay Segoe UI (Selawik, con licencia abierta): viaja con LIV, no se pide a internet.
    "/selawik-400.woff2": ("selawik-400.woff2", "font/woff2"),
    "/selawik-600.woff2": ("selawik-600.woff2", "font/woff2"),
    "/selawik-700.woff2": ("selawik-700.woff2", "font/woff2"),
    "/atuendo.png": ("atuendo.png", "image/png"),
    # LIV de cuerpo entero (ui/cuerpo.js): como se mueve (gestos.js), three.js, que viaja con ella en un solo
    # archivo, y el modelo: la malla con su esqueleto y las formas de la cara (sin imagenes dentro), una imagen
    # por material (y del pelo, ademas, su color visto de frente, de lado y de espaldas), la luz de la piel y la
    # postura de la hoja de diseno. El modelo lo trae taller/trae_modelo.py.
    "/gestos.js": ("gestos.js", "text/javascript"), "/cuerpo.js": ("cuerpo.js", "text/javascript"),
    "/three.js": ("three.js", "text/javascript"),
    "/liv.glb": ("liv.glb", "model/gltf-binary"),
    "/liv-cara.jpg": ("liv-cara.jpg", "image/jpeg"), "/liv-piel.jpg": ("liv-piel.jpg", "image/jpeg"),
    "/liv-ojos.jpg": ("liv-ojos.jpg", "image/jpeg"), "/liv-dientes.jpg": ("liv-dientes.jpg", "image/jpeg"),
    "/liv-lengua.jpg": ("liv-lengua.jpg", "image/jpeg"), "/liv-pelo.png": ("liv-pelo.png", "image/png"),
    "/liv-pelo-frente.jpg": ("liv-pelo-frente.jpg", "image/jpeg"), "/liv-pelo-lado.jpg": ("liv-pelo-lado.jpg", "image/jpeg"),
    "/liv-pelo-espalda.jpg": ("liv-pelo-espalda.jpg", "image/jpeg"),
    "/liv-chaqueta.jpg": ("liv-chaqueta.jpg", "image/jpeg"), "/liv-cuello.jpg": ("liv-cuello.jpg", "image/jpeg"),
    "/liv-pantalon.jpg": ("liv-pantalon.jpg", "image/jpeg"), "/liv-botas.jpg": ("liv-botas.jpg", "image/jpeg"),
    "/liv-aspecto.json": ("liv-aspecto.json", "application/json"),
    "/liv-postura-hoja.json": ("liv-postura-hoja.json", "application/json"),
}
# La ventana solo habla con este servidor y, en la conversacion fluida, con ElevenLabs.
NORMA = ("default-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
         "form-action 'none'; media-src blob:; img-src 'self' blob:; object-src 'none'; "
         "connect-src 'self' https://api.elevenlabs.io wss://api.elevenlabs.io "
         "https://livekit.rtc.elevenlabs.io wss://livekit.rtc.elevenlabs.io")
CABE = 8 * 1024 * 1024     # lo mas que se acepta en una peticion
SUBE = correo.ENVIA + 4096 # ...salvo un archivo para adjuntar a un correo: lo que cabe en un correo
MICROS = ("granted", "prompt", "denied")       # lo que un navegador dice de un permiso
GUARDA = 40                # audios que se tienen listos a la vez


# De mejor a peor entendiendo español. El pequeño lo entiende a medias.
OIDOS = ("large-v3", "medium", "small")


class Sentidos:
    """El oido y la voz, tal como los usa el servidor. Las pruebas ponen otros."""

    def __init__(self):
        self._elegido = False
        self._sin_filtro = False

    def _elige_oido(self) -> None:
        """El mejor oído que tengas bajado, una vez. Sin esto se quedaba en el pequeño."""
        if self._elegido:
            return
        self._elegido = True
        from sentidos import voice
        bajados = voice.ears_here()
        quiere = lugar.ajustes().get("oido")
        orden = OIDOS
        if voice.chosen_device() == "cpu" or maquina.plan(maquina.mira())["oido"] == "small":
            # Sin una grafica que pueda con el, el mediano tarda varios segundos por
            # frase y el grande mucho mas: para conversar vale el pequeno. Lo dice
            # el plan del equipo, o que la grafica ya fallo. Salvo que tu pidas otro.
            orden = tuple(reversed(OIDOS))
        for cual in ([quiere] if quiere in bajados else []) + [o for o in orden if o in bajados]:
            try:
                voice.ear_size(cual)
                return
            except Fallo:
                continue

    def oye(self, audio: bytes) -> str:
        from sentidos import voice
        self._elige_oido()
        if not self._sin_filtro:
            # Con el filtro de voz, el silencio y el ruido se quitan antes de
            # transcribir. Sin él, Whisper se inventa frases donde no hay nadie
            # hablando, y LIV contestaba a cosas que nadie dijo.
            try:
                return " ".join(voice.MARK.sub("", voice.transcribe(audio, dictate=False)).split())
            except Fallo as fallo:
                if fallo.code in ("VOICE_NO_SPEECH", "VOICE_EMPTY"):
                    return ""
                if fallo.code in ("VOICE_MISSING", "VOICE_TIMEOUT"):
                    raise
                self._sin_filtro = True           # si el filtro no va en este PC, se oye como antes
        return voice.transcribe(audio, dictate=True)

    def di(self, texto: str):
        texto = nombra(texto)                      # «LIV» en mayusculas, una voz lo deletrea
        # La voz profesional, si la persona ha puesto una. Si falla, sigue la de antes.
        audio = vozpro.di(texto)
        if audio is not None:
            return audio
        aqui = lugar.modo() == "local"
        if not aqui and not lugar.voz_pc():
            return None                            # habla la ventana, con la voz en línea
        from sentidos import voice
        # Escuchando en línea la ventana tiene una voz con la que seguir: si la
        # de este PC aún está cargando no se espera, habla la ventana.
        hecho = voice.say(sin_marcas(texto), wait=aqui)   # la voz del PC diria las indicaciones en alto
        if not aqui:
            # Tras un rato callada suelta la gráfica; al volver a hablarle recarga,
            # y mientras tanto habla la ventana. En este PC no: ahí no hay otra voz buena.
            voice.rest_after()
        if not hecho:
            return None
        try:
            # El motor borra cada audio al hacer el siguiente: se lee ya.
            return Path(hecho["wav"]).read_bytes()
        except OSError:
            return None

    def estado(self) -> dict:
        from sentidos import voice
        voz = voice.speak_state()
        oido = voice.hear_state()
        return {"voz": {"instalada": voz["installed"], "viva": voz["alive"],
                        "donde": voz["where"], "porque": voz["why"],
                        "cargando": bool(voz.get("loading")), "justa": bool(voz.get("tight")),
                        "reposo": bool(voz.get("rested")),
                        "sitio": voz.get("room")},
                "oido": {"listo": voice.audio_ready(), "porque": oido["why"],
                         "cual": oido["size"], "donde": oido["where"] or voice.chosen_device() or ""}}

    def calienta(self) -> None:
        """Cargar la voz y el oído al abrir, para que no lo pague la primera frase."""
        if lugar.modo() != "local":
            # En línea no se carga nada en este PC, salvo que la persona quiera
            # hablar con la voz de aquí: entonces la voz sí, y el oído no.
            if lugar.voz_pc():
                from sentidos import voice
                if voice.warm_voice():
                    voice.rest_after()             # si nadie le habla, no se queda ocupando la gráfica
            return
        from sentidos import voice
        if maquina.cambio():
            # Otra tarjeta u otro procesador que la ultima vez: lo que se apunto de
            # si la grafica servia ya no vale. Se vuelve a probar.
            voice.forget_device()
        voice.warm_voice()
        if not voice.audio_ready():
            return
        self._elige_oido()
        sabido = voice.chosen_device()
        if sabido:
            threading.Thread(target=voice.start_hearing, args=(sabido,), daemon=True,
                             name="liv-oido").start()

    def cierra(self) -> None:
        from sentidos import voice
        voice.forget_rest()
        voice.stop_speaking()
        voice.retire_hearing(force=True)

    def recarga(self) -> None:
        """Tras instalar algo: volver a elegir el oído y cargarlo, sin cerrar LIV."""
        self._elegido = False
        self._sin_filtro = False
        threading.Thread(target=self.calienta, daemon=True, name="liv-recarga").start()


class Liv:
    """Lo que vive mientras LIV esta abierta: el agente, los audios listos y la tecla."""

    def __init__(self, agente=None, sentidos=None):
        self.clave = secrets.token_urlsafe(32)
        self._agente = agente
        if agente is not None:
            agente.lleva_diario = True     # quien atiende a la persona es quien apunta lo hablado
        self.sentidos = sentidos or Sentidos()
        self.audios: dict[int, bytes] = {}
        self.cuenta = 0
        self.cerrojo = threading.Lock()
        self.llamada = threading.Event()
        self.salir = threading.Event()
        self.pulso = 0.0
        self.micro = ""                            # «granted», «prompt» o «denied», cuando la ventana lo cuenta
        self.hablador = None
        # Los encargos aparte trabajan con la clave, el modelo y los conectores de este agente.
        encargos.conecta(self.agente)

    def agente(self) -> Agente:
        if self._agente is None:
            self._agente = Agente(extra=conectores.herramientas, diario=True)
        return self._agente

    def guarda(self, audio: bytes) -> int:
        with self.cerrojo:
            self.cuenta += 1
            self.audios[self.cuenta] = audio
            for viejo in sorted(self.audios)[:-GUARDA]:
                del self.audios[viejo]
            return self.cuenta

    def audio(self, numero) -> bytes:
        with self.cerrojo:
            try:
                return self.audios.pop(int(numero))
            except (KeyError, TypeError, ValueError):
                raise Fallo("Ese audio ya no esta.", "AUDIO_NADA", 404) from None

    def estado(self) -> dict:
        agente = self.agente()
        out = {"version": VERSION, "clave": nube.hay_clave(), "paquete": nube.paquete_listo(),
               "modelo": agente.elegido, "esfuerzo": agente.esfuerzo,
               "modelos": [{"id": nube.AUTO, "nombre": "Auto"}]
                          + [{"id": m, "nombre": nube.NOMBRES[m]} for m in nube.PRECIOS],
               # Con que piensa de verdad: quien lleva la conversacion y a quien se le consulta lo dificil.
               "cerebros": {"charla": nube.NOMBRES.get(agente.modelo, agente.modelo),
                            "fondo": nube.NOMBRES.get(agente.fondo, agente.fondo)},
               "gasto": nube.gasto(), "tecla": tecla.estado(),
               "internet": agente.internet, "ocupada": agente.cerrojo.locked(),
               "conectores": conectores.ACTIVOS.estado(),
               "equipo": maquina.estado(),
               "modo": lugar.modo(),
               "voz_pro": vozpro.estado(),
               "voz_navegador": str(lugar.ajustes().get("voz_navegador") or ""),
               "voz_pc": lugar.voz_pc(),
               "velocidad": vozpro.ritmo(),
               "fluida": fluida.estado(),
               "instalando": instala.estado(),
               "habilidades": sorted(habilidades.todas()),
               # Cuanto recuerda de lo hablado, y desde cuando.
               "diario": diario.resumen(),
               # Si hay cuenta de correo puesta y cual. La contrasena no sale de su archivo.
               "correo": correo.estado()}
        out.update(self.sentidos.estado())
        return out


def _dura(audio: bytes):
    """Los segundos de un WAV de 16 kHz, que es lo que manda la ventana. Otra cosa, None."""
    if audio[:4] != b"RIFF" or audio[8:12] != b"WAVE" or len(audio) <= 44:
        return None
    return round((len(audio) - 44) / 32000, 1)


def _json(dato) -> bytes:
    return json.dumps(dato, ensure_ascii=False).encode("utf-8")


class Puerta(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "LIV"
    sys_version = ""

    def log_message(self, *_):                    # nada a la consola: llevaria lo que dices
        pass

    @property
    def liv(self) -> Liv:
        return self.server.liv

    def _cabeceras(self, codigo, tipo, largo=None):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", NORMA)
        if largo is None:
            # Un turno no sabe cuanto va a ocupar: acaba cuando se cierra.
            self.send_header("Connection", "close")
            self.close_connection = True
        else:
            self.send_header("Content-Length", str(largo))
        self.end_headers()

    def _responde(self, datos: bytes, tipo="application/json; charset=utf-8", codigo=200):
        self._cabeceras(codigo, tipo, len(datos))
        self.wfile.write(datos)

    def _falla(self, fallo: Fallo):
        self._responde(_json({"error": str(fallo), "codigo": fallo.code}), codigo=fallo.status)

    def do_GET(self):
        ruta = self.path.split("?", 1)[0]
        hallado = ARCHIVOS.get(ruta)
        if hallado is None:
            self._responde(b"No existe.", "text/plain; charset=utf-8", 404)
            return
        nombre, tipo = hallado
        texto = not tipo.startswith(("image/", "font/", "model/")) or tipo == "image/svg+xml"
        self._responde((WEB / nombre).read_bytes(), tipo + ("; charset=utf-8" if texto else ""))

    def do_POST(self):
        try:
            self._atiende()
        except Fallo as fallo:
            self._falla(fallo)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:                  # noqa: BLE001 - la puerta no se cae
            self._falla(Fallo(f"LIV ha fallado por dentro ({type(exc).__name__}).",
                              "INTERNO", 500))

    def _cuerpo(self) -> bytes:
        try:
            largo = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            largo = -1
        if not 0 <= largo <= (SUBE if self.path == "/api/correo_bandeja" else CABE):
            self.close_connection = True
            raise Fallo("Eso es demasiado grande.", "GRANDE", 413)
        return self.rfile.read(largo) if largo else b""

    def _atiende(self):
        cuerpo = self._cuerpo()
        if not self.path.startswith("/api/"):
            raise Fallo("No existe.", "NO_EXISTE", 404)
        if not secrets.compare_digest(self.headers.get("X-Liv") or "", self.liv.clave):
            raise Fallo("Abre LIV desde INICIAR_LIV.cmd.", "SIN_LLAVE", 403)
        origen = self.headers.get("Origin")
        if origen and origen != f"http://127.0.0.1:{self.server.server_port}":
            raise Fallo("Esa peticion no viene de la ventana de LIV.", "ORIGEN", 403)
        ruta = self.path[len("/api/"):]
        # Un cuerpo que no es JSON sino bytes tal cual: lo dicho al microfono, un archivo para adjuntar
        # o la imagen de la firma.
        en_bytes = (self.headers.get("Content-Type") or "").startswith(("audio/", "application/octet"))
        if en_bytes:
            dato = {}
        else:
            try:
                dato = json.loads(cuerpo or b"{}")
            except ValueError:
                raise Fallo("Peticion ilegible.", "ILEGIBLE", 400) from None
            if not isinstance(dato, dict):
                raise Fallo("Peticion ilegible.", "ILEGIBLE", 400)
        a = self.liv
        if ruta == "turno":
            self._turno(cuerpo if en_bytes else None, str(dato.get("texto") or ""))
        elif ruta == "permiso":
            self._fluye(lambda emite: a.agente().decide(dato.get("n"), bool(dato.get("si")), emite))
        elif ruta == "voz":
            audio = a.audio(dato.get("n"))
            self._responde(audio, _tipo(audio))
        elif ruta == "voz_navegador":
            # Que voz del navegador prefiere la persona. Vacio: la que LIV elija.
            lugar.ajusta(voz_navegador=str(dato.get("nombre") or "")[:160])
            self._responde(_json(a.estado()))
        elif ruta == "velocidad":
            # A qué ritmo habla. Se guarda entre los límites; lo que no es un número, se dice.
            try:
                pedida = float(dato.get("valor"))
            except (TypeError, ValueError):
                raise Fallo("Esa velocidad no es un número.", "VELOCIDAD_RARA", 400) from None
            if pedida != pedida:
                raise Fallo("Esa velocidad no es un número.", "VELOCIDAD_RARA", 400)
            lugar.ajusta(velocidad=round(min(lugar.VELOCIDAD_MAX, max(lugar.VELOCIDAD_MIN, pedida)), 2))
            self._responde(_json(a.estado()))
        elif ruta == "voz_pc":
            # Hablar con la voz de este PC aunque se escuche en línea: la voz se
            # carga en la gráfica y el oído sigue fuera. Al quitarla, se suelta.
            usar = bool(dato.get("usar"))
            lugar.ajusta(voz_pc=usar)
            if usar:
                a.sentidos.recarga()
            elif lugar.modo() != "local":
                a.sentidos.cierra()
            self._responde(_json(a.estado()))
        elif ruta == "voz_clave":
            lista = vozpro.guarda_clave(dato.get("clave"))
            self._responde(_json({**a.estado(), **lista}))
        elif ruta == "voz_voces":
            self._responde(_json({"voces": vozpro.voces()}))
        elif ruta == "voz_elige":
            lista = vozpro.elige(dato.get("voz"))
            self._responde(_json({**a.estado(), **lista}))
        elif ruta == "voz_tono":
            # Como habla la voz de ElevenLabs: natural, tal cual, tranquila o suave.
            vozpro.entona(dato.get("tono"))
            fluida.reintenta()
            self._responde(_json(a.estado()))
        elif ruta == "voz_quita":
            vozpro.quita_clave()
            self._responde(_json(a.estado()))
        elif ruta == "voz_consumo":
            # Lo gastado en ElevenLabs, contado por ElevenLabs: creditos usados y tope del plan.
            self._responde(_json(vozpro.consumo(bool(dato.get("fresco")))))
        elif ruta == "fluida_dicho":
            # En la conversacion fluida quien contesta es el agente de ElevenLabs: la ventana
            # cuenta aqui lo que se dijo, para que tambien quede en el diario.
            diario.apunta(str(dato.get("pides") or ""), str(dato.get("dice") or ""))
            fluida.dicho(dato.get("pides"), dato.get("dice"))       # y por si cuelga y reabre enseguida
            self._responde(_json({"apuntado": True}))
        elif ruta == "fluida_apunta":
            self._responde(_json(fluida.apunta(dato)))
        elif ruta == "fluida_cuenta":
            self._responde(_json(fluida.cuenta(dato.get("conversacion"))))
        elif ruta == "voz_prueba":
            audio = vozpro.prueba(str(dato.get("voz") or ""))
            self._responde(audio, _tipo(audio))
        elif ruta == "fluida_pase":
            self._responde(_json(fluida.pase(a.agente(), str(dato.get("via") or ""))))
        elif ruta == "fluida_mano":
            self._responde(_json(fluida.usa(a.agente(), dato.get("nombre"), dato.get("args"))))
        elif ruta == "fluida_decide":
            self._responde(_json(fluida.decide(dato.get("n"), bool(dato.get("si")))))
        elif ruta == "fluida_cerebro":
            fluida.elige(str(dato.get("cerebro") or ""))
            self._responde(_json(a.estado()))
        elif ruta == "di":
            audio = a.sentidos.di(str(dato.get("texto") or "")[:600])
            if audio is None:
                raise Fallo("La voz natural no esta disponible.", "SIN_VOZ", 409)
            self._responde(audio, _tipo(audio))
        elif ruta == "estado":
            self._responde(_json(a.estado()))
        elif ruta == "tablero":
            # Lo que pintan los paneles: se lee en este PC y no sale de el. Con «ligero», sin medir el PC.
            self._responde(_json(tablero.vivo(bool(dato.get("ligero")))))
        elif ruta == "escena":
            # Lo que ensena el panel de un tema: el mes de la agenda o el buzon. Va a la ventana, no al modelo.
            vista = escenas.datos(dato)
            if dato.get("cual") == "correo" and dato.get("abre") is not None and vista.get("abierto"):
                # Al modelo solo se le dice cual ha abierto, por si luego habla de «este correo».
                quien = a.agente()
                quien.notas[:] = [n for n in quien.notas if not n.startswith(escenas.ABIERTO)]
                quien.anota(escenas.nota_de_abierto(vista))
            self._responde(_json(vista))
        elif ruta == "tablero_abre":
            self._responde(_json({"dice": tablero.abre(str(dato.get("que") or ""), dato.get("n"),
                                                       str(dato.get("nombre") or ""))}))
        elif ruta == "tablero_ventanas":
            tablero.ver_ventanas(bool(dato.get("ver")))
            self._responde(_json(tablero.vivo()))
        elif ruta == "sonido":
            self._responde(_json({"dice": tablero.tecla(str(dato.get("accion") or ""))}))
        elif ruta == "tiempo_busca":
            # Lo unico de los paneles que sale del PC, y solo cuando la persona escribe su ciudad.
            self._responde(_json({"lugares": tiempo.busca(dato.get("ciudad"))}))
        elif ruta == "tiempo_pon":
            tiempo.pon(dato.get("nombre"), dato.get("lat"), dato.get("lon"))
            self._responde(_json(tablero.vivo()))
        elif ruta == "tiempo_quita":
            tiempo.quita()
            self._responde(_json(tablero.vivo()))
        elif ruta == "pulso":
            a.pulso = time.monotonic()
            if dato.get("mic") in MICROS:
                a.micro = dato["mic"]              # el permiso de microfono que ve la ventana
            llamada = a.llamada.is_set()
            a.llamada.clear()
            tocan = avisos.vencidos()
            for aviso in tocan:
                a.agente().anota(f"[Saltó un aviso y ya se lo has dicho: {aviso['texto']}]")
            try:
                citas = agenda.vencidas()
            except Exception:                  # noqa: BLE001 - una agenda rota no tumba la tecla ni los avisos
                citas = []
            for cita in citas:
                a.agente().anota(f"[LIV le ha avisado de una cita de su agenda: {cita['texto']}]")
            tocan = tocan + [c | {"cita": True} for c in citas]
            # Lo que hace sola: las rutinas a las que les llega la hora y las carpetas que vigila.
            try:
                novedades = rutinas.toca()
            except Exception:                  # noqa: BLE001 - lo que hace sola no tumba la tecla ni los avisos
                novedades = []
            novedades = novedades + reuniones.acabadas()       # y las actas que ya estan
            for novedad in novedades:
                a.agente().anota(novedad.pop("nota", "") or f"[LIV le ha dicho por su cuenta: {novedad['texto']}]")
            hechos = encargos.acabados()
            for hecho in hechos:
                que = (f"La rutina «{hecho['titulo']}» ha saltado" if hecho.get("origen") == "rutina"
                       else f"El encargo {hecho['n']} «{hecho['titulo']}» ha acabado")
                a.agente().anota(f"[{que} ({encargos.COMO[hecho['como']]}) y LIV ya se lo ha dicho: "
                                 f"{hecho['dice'][:340]}]")
            self._responde(_json({"llamada": llamada, "avisos": tocan, "encargos": hechos, "novedades": novedades,
                                  # Si LIV ha pedido grabar una reunion: el microfono lo tiene la ventana.
                                  "graba": reuniones.pedido()}))
        elif ruta == "calla":
            if a.hablador is not None:
                a.hablador.calla()
            self._responde(_json({"callada": True}))
        elif ruta == "modo":
            elegido = str(dato.get("modo") or "")
            if elegido not in lugar.MODOS:
                raise Fallo("Ese modo no existe.", "MODO_RARO", 400)
            lugar.ajusta(modo=elegido)
            if elegido == "local":
                # Con los motores de este PC: se instala lo que falte y se cargan.
                if not instala.automatica(a.sentidos.cierra, a.sentidos.recarga):
                    a.sentidos.recarga()
            else:
                a.sentidos.cierra()                # se sueltan: dejan libre el procesador y la gráfica
            self._responde(_json(a.estado()))
        elif ruta == "instala":
            # Lo pide la persona con un clic: aquí sí entra la voz natural.
            instala.empieza(bool(dato.get("voz")), a.sentidos.cierra, a.sentidos.recarga)
            self._responde(_json(a.estado()))
        elif ruta == "clave":
            # Primero se pregunta a Claude si vale: una clave rechazada no se guarda
            # y la que habia sigue puesta.
            comprobada = nube.comprueba_clave(dato.get("clave"))
            nube.guarda_clave(dato.get("clave"))
            self._responde(_json({**a.estado(), "clave_comprobada": comprobada}))
        elif ruta == "quita_clave":
            nube.quita_clave()
            self._responde(_json(a.estado()))
        elif ruta == "correo_pon":
            # Se entra de verdad a leer y a enviar antes de guardar: lo que no entra, no se guarda.
            correo.pon(dato.get("direccion"), dato.get("clave"), dato.get("nombre"),
                       dato.get("imap"), dato.get("smtp"))
            self._responde(_json(a.estado()))
        elif ruta == "correo_quita":
            correo.quita()
            self._responde(_json(a.estado()))
        elif ruta == "correo_imagen":
            # Una imagen del correo que se esta viendo, para pintarla. Va a la ventana y no al modelo;
            # de que clase es se mira en sus bytes, y no se guarda en ningun sitio.
            imagen, clase = correo.imagen(dato.get("n"), str(dato.get("carpeta") or ""), dato.get("k"))
            self._responde(imagen, clase)
        elif ruta == "correo_adjunto":
            # Un clic de la persona sobre un adjunto: guardarlo y, si lo pide, abrirlo con el programa del PC.
            self._responde(_json(correo.guarda_pieza(dato.get("n"), str(dato.get("carpeta") or ""), dato.get("adjunto"),
                                                     dato.get("foto"), bool(dato.get("abre")), tablero.anota_archivo)))
        elif ruta == "correo_carpeta":
            self._responde(_json(correo.abre_carpeta()))
        elif ruta == "correo_bandeja":
            # Lo que la persona adjunta al proximo correo. Con un archivo en el cuerpo, se pone (su nombre
            # viene en una cabecera); con `quita`, se quita ese; con `todos`, todos; sin nada, se dice que hay.
            if en_bytes:
                correo.adjunta(urllib.parse.unquote(self.headers.get("X-Nombre") or ""), cuerpo)
            elif dato.get("todos"):
                correo.desadjunta()
            elif dato.get("quita") is not None:
                correo.desadjunta(dato.get("quita"))
            # Con la nota que se le da al modelo (los nombres): en la conversacion fluida la pasa la ventana.
            self._responde(_json({**correo.bandeja(), "nota": correo.nota_bandeja()}))
        elif ruta == "correo_firma":
            # La imagen que va al pie de los correos. Con la imagen en el cuerpo, se pone; con `ancho`,
            # se cambia a que ancho se ensena; con `quita`, se quita.
            if en_bytes:
                correo.pon_firma(cuerpo)
            elif dato.get("quita"):
                correo.quita_firma()
            elif dato.get("ancho") is not None:
                correo.ajusta_firma(dato.get("ancho"))
            self._responde(_json(a.estado()))
        elif ruta == "correo_firma_ve":
            imagen, clase = correo.firma_imagen()
            self._responde(imagen, clase)
        elif ruta == "modelo":
            a.agente().cambia(str(dato.get("modelo") or ""), str(dato.get("esfuerzo") or ""))
            self._responde(_json(a.estado()))
        elif ruta == "nueva":
            if not a.agente().cerrojo.acquire(blocking=False):
                raise Fallo("Todavia estoy con lo anterior.", "OCUPADA", 409)
            try:
                a.agente().nueva()
            finally:
                a.agente().cerrojo.release()
            self._responde(_json({"nueva": True}))
        elif ruta == "agenda_abre":
            self._responde(_json({"dice": agenda.al_calendario(dato.get("n"), tablero.anota_archivo)}))
        elif ruta == "rutina_quita":
            rutinas.quita(dato.get("n"))
            self._responde(_json(tablero.vivo()))
        elif ruta == "tarea":
            # Un clic en la tarjeta de tareas: anadir una, marcarla hecha o borrarla. No pasa por Claude.
            tareas.desde_ventana(dato)
            self._responde(_json(tablero.vivo(True)))
        elif ruta == "contacto":
            # Un clic en el panel de contactos: anadir a alguien, cambiar sus datos o borrarlo. No pasa por Claude.
            self._responde(_json(contactos.desde_ventana(dato)))
        elif ruta == "proyecto":
            # Un clic en el panel de proyectos: apuntar uno, cambiar sus datos, su gente o su carpeta, darle
            # una tarea o una nota, o borrarlo. No pasa por Claude.
            self._responde(_json(proyectos.desde_ventana(dato)))
        elif ruta == "proyecto_carpetas":
            # Para elegir la carpeta de un proyecto: las carpetas de dentro de la del usuario. No sale del PC.
            self._responde(_json(proyectos.carpetas(dato.get("ruta"))))
        elif ruta == "proyecto_abre":
            # Un clic en la carpeta de un proyecto o en uno de sus archivos: lo abre este PC.
            self._responde(_json({"dice": proyectos.abre(proyectos._solo_numero(dato.get("n")), dato.get("rel"),
                                                         tablero.anota_archivo)}))
        elif ruta == "conexion":
            # Lo que la persona pulsa en «Conexiones»: conectar, poner una llave, encender scripts.
            self._responde(_json(programas.desde_ventana(dato)))
        elif ruta == "conexion_imagen":
            crudo, tipo = programas.imagen(dato.get("n"))
            self._responde(crudo, tipo)
        elif ruta == "reunion":
            # Un clic en el panel de reuniones: grabar, traer un audio, pasarlo a texto, o usar su acta.
            self._responde(_json(reuniones.desde_ventana(dato, tablero.anota_archivo)))
        elif ruta == "reunion_audio":
            # Un trozo de la grabacion (o del audio que se trae), en orden: de que reunion es y cual hace.
            if not en_bytes:
                raise Fallo("Falta el audio.", "REUNION_TROZO", 400)
            self._responde(_json(reuniones.trozo(reuniones._solo_numero(self.headers.get("X-Reunion")),
                                                 self.headers.get("X-Parte"), cuerpo)))
        elif ruta == "encargo_para":
            encargos.para(dato.get("n"))
            self._responde(_json(tablero.vivo()))
        elif ruta == "salir":
            encargos.cierra()                      # que nada siga gastando con LIV cerrada
            reuniones.cierra()
            self._responde(_json({"adios": True}))
            a.salir.set()
        else:
            raise Fallo("No existe.", "NO_EXISTE", 404)

    # ───── Los turnos ─────────────────────────────────────────────────────

    def _turno(self, audio, texto):
        a = self.liv

        def trabajo(emite):
            dicho = texto
            if audio is not None:
                empezo = time.monotonic()
                try:
                    dicho = a.sentidos.oye(audio)
                except Fallo as fallo:
                    if fallo.code not in ("VOICE_NO_SPEECH", "VOICE_EMPTY"):
                        raise
                    dicho = ""
                dicho = " ".join(str(dicho or "").split())
                if not dicho:
                    emite({"t": "nada"})
                    return {}
                emite({"t": "oido", "d": dicho, "s": round(time.monotonic() - empezo, 1),
                       "audio": _dura(audio)})
            return a.agente().turno(dicho, emite)
        self._fluye(trabajo)

    def _linea(self, evento) -> bool:
        try:
            self.wfile.write(_json(evento) + b"\n")
            self.wfile.flush()
            return True
        except OSError:
            return False

    def _fluye(self, trabajo):
        """Un turno: el agente trabaja en su hilo y aqui se va contando lo que pasa."""
        a = self.liv
        if a.agente().cerrojo.locked():
            raise Fallo("Todavia estoy con lo anterior.", "OCUPADA", 409)
        self._cabeceras(200, "application/x-ndjson; charset=utf-8")
        cola: queue.Queue = queue.Queue()
        hablador = a.hablador = Hablador(cola.put, a.sentidos.di, a.guarda)
        visto = SinMarcas()                       # a la pantalla no van las indicaciones para la voz

        def corre():
            try:
                fin = trabajo(cola.put) or {}
            except Fallo as fallo:
                cola.put({"t": "fallo", "d": str(fallo), "codigo": fallo.code})
                fin = {}
            except Exception as exc:              # noqa: BLE001
                cola.put({"t": "fallo", "d": f"LIV ha fallado por dentro "
                                             f"({type(exc).__name__}).", "codigo": "INTERNO"})
                fin = {}
            cola.put({"t": "_fin", "fin": fin})
        threading.Thread(target=corre, daemon=True, name="liv-turno").start()
        fin, sigue = {}, True
        # Cuánto tarda cada parte: sin esto, «va lento» no dice dónde.
        empezo, oido_s, primera, voz, oyo, fallo = time.monotonic(), 0.0, None, None, "", ""
        audio_s, acabo, frases = None, None, []
        while True:
            evento = cola.get()
            tipo = evento["t"]
            if tipo == "oido":
                oido_s, oyo, audio_s = float(evento.get("s") or 0), evento["d"], evento.get("audio")
            elif tipo == "fallo":
                fallo = evento.get("codigo", "")
            elif tipo in ("voz", "muda") and voz is None:
                voz = time.monotonic()
            if tipo == "_dicha":
                frases.append({k: v for k, v in evento.items() if k != "t"})
                continue
            suelto = ""
            if tipo == "texto":
                if primera is None:
                    primera = time.monotonic()
                hablador.alimenta(evento["d"])
                evento = {**evento, "d": visto.pasa(evento["d"])}
                if not evento["d"]:
                    continue                      # era una indicacion, o un trozo de una
            elif tipo == "sigue":
                hablador.corta()
                suelto = visto.resto()
            elif tipo == "_fin":
                fin, acabo = evento["fin"], time.monotonic()
                hablador.cierra()
                suelto = visto.resto()
            # Un corchete que se quedo abierto no era una indicacion: sale como texto.
            if suelto and sigue and not self._linea({"t": "texto", "d": suelto}):
                sigue = False
                hablador.calla()
            if tipo == "_fin":
                continue
            elif tipo == "_voz_fin":
                break
            # Si la ventana se fue, se deja de escribir pero el turno se termina:
            # cortarlo a medias dejaria al agente a mitad de una accion.
            if sigue and not self._linea(evento):
                sigue = False
                hablador.calla()
        tiempos = {"audio": audio_s, "oido": round(oido_s, 1),
                   "piensa": round(max(0.0, primera - empezo - oido_s), 1) if primera else None,
                   # de la primera palabra a la ultima: lo que tarda Claude en escribirlo todo
                   "escribe": round(acabo - primera, 1) if acabo and primera else None,
                   "voz": round(voz - primera, 1) if voz and primera else None,
                   "muda": any(not f["ok"] for f in frases),
                   "total": round(time.monotonic() - empezo, 1)}
        if fin or fallo:
            agente = a.agente()
            registro.apunta({"modelo": agente.modelo, **tiempos, "usd": fin.get("usd", 0),
                             "oyo": oyo[:200], "dijo": str(fin.get("dijo", ""))[:200],
                             "fallo": fallo, "frases": frases,
                             **{k + "_estado": v for k, v in a.sentidos.estado().items()}})
        if sigue:
            fin = {k: v for k, v in fin.items() if k != "dijo"}
            if fin:
                fin["tiempos"] = tiempos
            self._linea({"t": "fin", **fin})


def _tipo(audio: bytes) -> str:
    """De que clase es un audio. La voz del PC da WAV; la profesional, MP3."""
    return "audio/wav" if audio[:4] == b"RIFF" else "audio/mpeg"


# Los puertos de casa. Con el mismo puerto, la ventana tiene siempre la misma direccion y el
# navegador le guarda lo que se le permite (el microfono). Si estan ocupados, uno cualquiera.
PUERTOS = (47821, 47822, 47823)


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    # En Windows, reutilizar la direccion deja que dos programas escuchen en el mismo puerto:
    # con un puerto fijo, dos LIV abiertas se pisarian. Alli se pide el puerto en exclusiva.
    allow_reuse_address = os.name != "nt"

    def __init__(self, liv: Liv | None = None, puerto: int = 0):
        super().__init__(("127.0.0.1", puerto), Puerta)
        self.liv = liv or Liv()

    def server_bind(self):
        exclusivo = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        if exclusivo is not None and not self.allow_reuse_address:
            self.socket.setsockopt(socket.SOL_SOCKET, exclusivo, 1)
        super().server_bind()

    @classmethod
    def en_casa(cls, liv: Liv | None = None) -> "Servidor":
        """El servidor en el primer puerto de casa que este libre, o en uno cualquiera."""
        liv = liv or Liv()
        for puerto in (*PUERTOS, 0):
            try:
                return cls(liv, puerto)
            except OSError:
                if not puerto:
                    raise
        raise OSError("sin puerto")                # no se llega: el 0 siempre da uno o lanza

    @property
    def enlace(self) -> str:
        return f"http://127.0.0.1:{self.server_port}/#{self.liv.clave}"
