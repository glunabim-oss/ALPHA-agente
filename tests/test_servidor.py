"""La puerta, por HTTP de verdad: quién entra, qué se sirve y cómo se cuenta un turno."""
import datetime
import email
import email.policy
import json
import re
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path

from nucleo import (agenda, agente, archivos, avisos, correo, diario, encargos, fluida, lugar, nube, pc, rutinas,
                    servidor, tablero, tiempo)
from nucleo.errores import Fallo
from tests.apoyo import Red, casa_de_prueba, png, respuesta
from tests.test_tiempo import REAL

RAIZ = Path(__file__).resolve().parents[1]


rutinas._toca_de_verdad = rutinas.toca            # la de verdad, para las pruebas que cambian la hora

class Falsos:
    """El oído y la voz de mentira. Tienen que parecerse a los de verdad: ver abajo."""

    def __init__(self, oido="¿Qué hora es?", voz=True):
        self.oido, self.voz, self.dichas = oido, voz, []

    def oye(self, audio):
        if isinstance(self.oido, Exception):
            raise self.oido
        return self.oido

    def di(self, texto):
        self.dichas.append(texto)
        return b"RIFF" + texto.encode("utf-8") if self.voz else None

    def estado(self):
        return {"voz": {"instalada": self.voz, "viva": self.voz, "donde": "cuda", "porque": ""},
                "oido": {"listo": True, "porque": "", "cual": "medium", "donde": "cuda"}}

    def calienta(self):
        pass

    def cierra(self):
        pass

    def recarga(self):
        self.recargas = getattr(self, "recargas", 0) + 1


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def abre(self, *respuestas, sentidos=None):
        self.red = Red(*respuestas)
        self.sentidos = sentidos or Falsos()
        self.liv = servidor.Liv(agente=agente.Agente(cliente=self.red.cliente()),
                                    sentidos=self.sentidos)
        self.servidor = servidor.Servidor(self.liv)
        hilo = threading.Thread(target=self.servidor.serve_forever, daemon=True)
        hilo.start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)

    def pide(self, ruta, dato=None, llave=True, audio=None, origen=None, metodo="POST", archivo=None, mas=None):
        cabeceras = {"X-Liv": self.liv.clave} if llave else {}
        cuerpo = audio if audio is not None else archivo if archivo is not None else json.dumps(dato or {}).encode("utf-8")
        cabeceras["Content-Type"] = ("audio/wav" if audio is not None else "application/octet-stream" if archivo is not None
                                     else "application/json")
        cabeceras.update(mas or {})
        if origen:
            cabeceras["Origin"] = origen
        with closing(HTTPConnection("127.0.0.1", self.servidor.server_port, timeout=10)) as c:
            c.request(metodo, ruta, body=cuerpo if metodo == "POST" else None, headers=cabeceras)
            r = c.getresponse()
            return r.status, dict(r.getheaders()), r.read()

    def turno(self, ruta="/api/turno", **kw):
        codigo, _, crudo = self.pide(ruta, **kw)
        self.assertEqual(codigo, 200, crudo)
        return [json.loads(linea) for linea in crudo.decode("utf-8").splitlines() if linea]

    def dice(self, ruta, dato=None):
        codigo, _, crudo = self.pide("/api/" + ruta, dato)
        return codigo, json.loads(crudo)


class QuienEntraTests(Caso):
    def test_without_the_window_key_nothing_is_answered(self):
        self.abre()
        for ruta in ("estado", "turno", "salir", "clave", "voz"):
            codigo, _, crudo = self.pide("/api/" + ruta, llave=False)
            self.assertEqual((codigo, json.loads(crudo)["codigo"]), (403, "SIN_LLAVE"), ruta)
        self.assertFalse(self.liv.salir.is_set())

    def test_another_site_cannot_drive_liv(self):
        self.abre()
        codigo, _, crudo = self.pide("/api/estado", origen="https://malo.example")
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (403, "ORIGEN"))
        propio = f"http://127.0.0.1:{self.servidor.server_port}"
        self.assertEqual(self.pide("/api/estado", origen=propio)[0], 200)

    def test_only_listed_files_are_served_and_with_the_policy(self):
        self.abre()
        for ruta, (nombre, tipo) in servidor.ARCHIVOS.items():
            codigo, cabeceras, crudo = self.pide(ruta, metodo="GET")
            self.assertEqual(codigo, 200, ruta)
            self.assertTrue(cabeceras["Content-Type"].startswith(tipo), ruta)
            self.assertEqual(crudo, (RAIZ / "ui" / nombre).read_bytes(), ruta)
            self.assertIn("default-src 'self'", cabeceras["Content-Security-Policy"])
        for fuera in ("/../liv.py", "/nucleo/nube.py", "/ui/index.html", "/clave.txt"):
            self.assertEqual(self.pide(fuera, metodo="GET")[0], 404, fuera)

    def test_a_picture_is_not_labelled_as_text(self):
        self.abre()
        self.assertEqual(self.pide("/rostro.jpg", metodo="GET")[1]["Content-Type"], "image/jpeg")
        for peso in (400, 600, 700):
            self.assertEqual(self.pide("/selawik-%d.woff2" % peso, metodo="GET")[1]["Content-Type"], "font/woff2")
        for dibujo in ("/gela.svg", "/plano.svg", "/icono.svg"):
            self.assertEqual(self.pide(dibujo, metodo="GET")[1]["Content-Type"], "image/svg+xml; charset=utf-8")

    def test_the_key_never_leaves_in_the_state(self):
        self.abre()
        with mock.patch.object(nube, "comprueba_clave", lambda valor: True):   # sin salir a la red
            self.pide("/api/clave", {"clave": "sk-ant-secreta-de-prueba"})
        codigo, _, crudo = self.pide("/api/estado")
        self.assertTrue(json.loads(crudo)["clave"])
        self.assertNotIn(b"secreta", crudo)
        self.assertNotIn(self.liv.clave.encode(), crudo)

    def test_something_that_is_not_a_key_is_refused(self):
        self.abre()
        codigo, _, crudo = self.pide("/api/clave", {"clave": "hola"})
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (400, "CLAVE_RARA"))
        self.assertFalse(nube.hay_clave())

    def test_too_big_a_request_is_refused_before_reading_it(self):
        self.abre()
        with closing(HTTPConnection("127.0.0.1", self.servidor.server_port, timeout=10)) as c:
            c.putrequest("POST", "/api/turno")
            c.putheader("X-Liv", self.liv.clave)
            c.putheader("Content-Length", str(servidor.CABE + 1))
            c.endheaders()
            self.assertEqual(c.getresponse().status, 413)


class TurnoTests(Caso):
    def test_what_she_writes_for_the_voice_is_heard_and_never_shown(self):
        escrito = "Mm… a ver. Listo, ya está abierto. [chuckles] Da tiempo de sobra. Queda la nota [1] y un [cabo"
        self.abre(respuesta([{"type": "text", "text": escrito}]))
        eventos = self.turno(dato={"texto": "abre autocad"})
        visto = "".join(e["d"] for e in eventos if e["t"] == "texto")
        # En la pantalla, las palabras; lo que no era una indicacion, como llego.
        self.assertEqual(visto, "Mm… a ver. Listo, ya está abierto. Da tiempo de sobra. Queda la nota [1] y un [cabo")
        self.assertFalse([e for e in eventos if e["t"] == "texto" and not e["d"]], "un trozo vacio no se manda")
        # A la voz, con su indicacion delante de la frase que colorea.
        self.assertEqual(self.sentidos.dichas, ["Mm… a ver. Listo, ya está abierto.", "[chuckles] Da tiempo de sobra.",
                                                "Queda la nota 1 y un cabo"])
        self.assertEqual(eventos[-1]["t"], "fin")

    def test_a_written_turn_is_told_line_by_line_and_spoken_by_sentences(self):
        self.abre(respuesta([{"type": "text", "text": "Son las cinco. ¿Necesitas algo más?"}]))
        eventos = self.turno(dato={"texto": "qué hora es"})
        tipos = [e["t"] for e in eventos]
        self.assertEqual(tipos[-1], "fin")
        self.assertEqual("".join(e["d"] for e in eventos if e["t"] == "texto"),
                         "Son las cinco. ¿Necesitas algo más?")
        self.assertEqual(self.sentidos.dichas, ["Son las cinco.", "¿Necesitas algo más?"])
        numeros = [e["n"] for e in eventos if e["t"] == "voz"]
        self.assertEqual(len(numeros), 2)
        # Cada audio se recoge una vez, y es el de su frase.
        codigo, cabeceras, audio = self.pide("/api/voz", {"n": numeros[0]})
        self.assertEqual((codigo, cabeceras["Content-Type"]), (200, "audio/wav"))
        self.assertEqual(audio, "RIFFSon las cinco.".encode("utf-8"))
        self.assertEqual(self.pide("/api/voz", {"n": numeros[0]})[0], 404)
        # Lo que LIV dijo no viaja dos veces: ya llegó a trozos.
        self.assertNotIn("dijo", eventos[-1])
        self.assertIn("usd", eventos[-1])

    def test_a_spoken_turn_says_what_it_heard_first(self):
        self.abre(respuesta([{"type": "text", "text": "Las cinco."}]))
        # Tres segundos de audio a 16 kHz, con su cabecera.
        eventos = self.turno(audio=b"RIFF\x00\x00\x00\x00WAVE" + b"\x00" * (32 + 96000))
        self.assertEqual({k: v for k, v in eventos[0].items() if k != "s"},
                         {"t": "oido", "d": "¿Qué hora es?", "audio": 3.0})
        self.assertIsInstance(eventos[0]["s"], float)
        self.assertIn("¿Qué hora es?", self.red.pedidos[0]["messages"][0]["content"][0]["text"])

    def test_silence_costs_nothing(self):
        self.abre(sentidos=Falsos(oido="   "))
        eventos = self.turno(audio=b"RIFF-silencio")
        self.assertEqual([e["t"] for e in eventos], ["nada", "fin"])
        self.assertEqual(self.red.pedidos, [], "llamó a Claude sin que nadie dijera nada")

    def test_a_deaf_ear_is_a_failure_with_its_reason(self):
        self.abre(sentidos=Falsos(oido=Fallo("Activa primero el motor con ACTIVAR_AUDIO.cmd.",
                                              "VOICE_MISSING", 409)))
        eventos = self.turno(audio=b"RIFF")
        self.assertEqual(eventos[0]["t"], "fallo")
        self.assertEqual(eventos[0]["codigo"], "VOICE_MISSING")
        self.assertEqual(eventos[-1]["t"], "fin")

    def test_a_failure_from_claude_arrives_as_a_line_and_the_turn_still_ends(self):
        self.abre(401)
        eventos = self.turno(dato={"texto": "hola"})
        self.assertEqual([e["t"] for e in eventos], ["fallo", "fin"])
        self.assertEqual(eventos[0]["codigo"], "CLAVE_MALA")
        # Y LIV no se queda ocupada para siempre.
        self.assertFalse(json.loads(self.pide("/api/estado")[2])["ocupada"])

    def test_without_a_voice_it_says_so_once(self):
        self.abre(respuesta([{"type": "text", "text": "Primera frase. Segunda frase larga."}]),
                  sentidos=Falsos(voz=False))
        eventos = self.turno(dato={"texto": "hola"})
        self.assertEqual([e["d"] for e in eventos if e["t"] == "muda"],
                         ["Primera frase.", "Segunda frase larga."])
        self.assertEqual(len(self.sentidos.dichas), 1, "siguió pidiendo una voz que no hay")
        self.assertIs(eventos[-1]["tiempos"]["muda"], True)
        self.assertNotIn("_dicha", [e["t"] for e in eventos], "lo de la caja negra salió a la pantalla")
        self.assertEqual([e for e in eventos if e["t"] == "voz"], [])

    def test_permission_runs_through_the_same_door(self):
        orden = {"type": "tool_use", "id": "toolu_1", "name": "ejecutar",
                 "input": {"orden": "Get-Date", "para_que": "ver la fecha"}}
        self.abre(respuesta([orden], "tool_use"),
                  respuesta([{"type": "text", "text": "Apruébalo en pantalla."}]))
        eventos = self.turno(dato={"texto": "qué día es"})
        permiso = [e for e in eventos if e["t"] == "permiso"][0]
        self.assertEqual(permiso["detalle"], "Get-Date")
        eventos = self.turno("/api/permiso", dato={"n": permiso["n"], "si": False})
        self.assertEqual([e["t"] for e in eventos], ["accion", "fin"])
        eventos = self.turno("/api/permiso", dato={"n": permiso["n"], "si": False})
        self.assertEqual(eventos[0]["codigo"], "PERMISO_NADA")


class PuertoTests(Caso):
    """La misma direccion en cada arranque: es lo que deja al navegador recordar el microfono."""

    def libres(self, cuantos):
        import socket
        abiertos = [socket.socket() for _ in range(cuantos)]
        for s in abiertos:
            s.bind(("127.0.0.1", 0))
        puertos = tuple(s.getsockname()[1] for s in abiertos)
        for s in abiertos:
            s.close()
        return puertos

    def casa(self):
        nuevo = servidor.Servidor.en_casa(servidor.Liv(agente=agente.Agente(cliente=Red().cliente()), sentidos=Falsos()))
        self.addCleanup(nuevo.server_close)
        return nuevo

    def test_the_house_port_first_and_the_next_one_when_it_is_taken(self):
        primero, segundo = self.libres(2)
        with mock.patch.object(servidor, "PUERTOS", (primero, segundo)):
            uno, dos, tres = self.casa(), self.casa(), self.casa()
        self.assertEqual((uno.server_port, dos.server_port), (primero, segundo))
        # Dos LIV abiertas no escuchan en el mismo puerto (en Windows, reutilizar la direccion lo permitiria).
        self.assertNotIn(tres.server_port, (0, primero, segundo))
        self.assertEqual(uno.enlace, f"http://127.0.0.1:{primero}/#{uno.liv.clave}")

    def test_the_house_ports_are_fixed_and_ordinary(self):
        self.assertEqual(len(set(servidor.PUERTOS)), len(servidor.PUERTOS))
        for puerto in servidor.PUERTOS:
            self.assertTrue(1024 < puerto < 49152, puerto)      # ni de sistema ni de los que Windows reparte


class PulsoTests(Caso):
    def test_the_window_tells_which_microphone_permission_it_sees(self):
        self.abre()
        self.assertEqual(self.liv.micro, "")
        self.pide("/api/pulso", {"mic": "granted"})
        self.assertEqual(self.liv.micro, "granted")
        self.pide("/api/pulso", {"mic": "cualquier cosa"})
        self.pide("/api/pulso", {})
        self.assertEqual(self.liv.micro, "granted", "lo que no es un permiso no cuenta")
        self.pide("/api/pulso", {"mic": "denied"})
        self.assertEqual(self.liv.micro, "denied")

    def test_the_hotkey_call_is_delivered_once(self):
        self.abre()
        self.liv.llamada.set()
        self.assertTrue(json.loads(self.pide("/api/pulso")[2])["llamada"])
        self.assertFalse(json.loads(self.pide("/api/pulso")[2])["llamada"])

    def test_an_appointment_about_to_start_is_told_once_and_the_model_knows(self):
        import datetime as dt
        self.abre(respuesta([{"type": "text", "text": "Sí, a las y cinco."}]))
        empieza = dt.datetime.now() + dt.timedelta(minutes=5)
        agenda.pon("Reunión de obra", empieza.date().isoformat(), empieza.strftime("%H:%M"), donde="Sala 2")
        agenda.pon("La de mañana", "mañana", "10:00")
        (aviso,) = json.loads(self.pide("/api/pulso")[2])["avisos"]
        self.assertRegex(aviso.pop("texto"), r"^En [45] minutos: Reunión de obra, en Sala 2\.$")
        self.assertEqual(aviso, {"tarde": "", "cita": True})
        self.assertEqual(json.loads(self.pide("/api/pulso")[2])["avisos"], [], "una vez")
        codigo, visto = self.dice("tablero")
        self.assertEqual([(c["n"], c["titulo"], c["hora"]) for c in visto["agenda"]],
                         [(1, "Reunión de obra", empieza.strftime("%H:%M")), (2, "La de mañana", "10:00")])
        self.turno(dato={"texto": "¿tengo algo ahora?"})
        self.assertIn("[LIV le ha avisado de una cita de su agenda: En ", json.dumps(self.red.pedidos[-1]["messages"], ensure_ascii=False))

    def test_a_click_on_an_appointment_opens_it_in_the_calendar_program(self):
        self.abre()
        agenda.pon("Reunión de obra", "mañana", "10:00")
        abiertos = []
        with mock.patch.object(pc, "_lanza", side_effect=lambda donde, nombre: abiertos.append(donde)), \
                mock.patch.object(pc, "carpeta", return_value=lugar.AGENTE / "Documentos"):
            codigo, visto = self.dice("agenda_abre", {"n": 1})
            self.assertEqual(codigo, 200, visto)
            self.assertEqual((self.dice("agenda_abre", {"n": 8})[0], self.dice("agenda_abre", {})[0]), (404, 400))
        (abierto,) = abiertos
        self.assertTrue(abierto.endswith("Reunión de obra.ics"), abierto)
        self.assertIn("pulsar guardar", visto["dice"])
        self.assertEqual([a["nombre"] for a in tablero.recientes()], ["Reunión de obra.ics"])

    def test_a_broken_agenda_does_not_stop_the_other_alerts(self):
        self.abre()
        avisos.pon("llamar a Hidrotec", en_minutos=0.0001)
        import time
        time.sleep(0.05)
        with mock.patch.object(agenda, "vencidas", side_effect=RuntimeError("rota")):
            self.assertEqual(json.loads(self.pide("/api/pulso")[2])["avisos"], [{"texto": "llamar a Hidrotec", "tarde": ""}])

    def test_a_due_alert_is_delivered_and_the_model_is_told(self):
        self.abre(respuesta([{"type": "text", "text": "Sí, te lo dije."}]))
        avisos.pon("llamar a Hidrotec", en_minutos=0.0001)
        import time
        time.sleep(0.05)
        self.assertEqual(json.loads(self.pide("/api/pulso")[2])["avisos"],
                         [{"texto": "llamar a Hidrotec", "tarde": ""}])
        self.assertEqual(json.loads(self.pide("/api/pulso")[2])["avisos"], [])
        self.turno(dato={"texto": "¿me avisaste?"})
        self.assertIn("llamar a Hidrotec",
                      self.red.pedidos[0]["messages"][0]["content"][0]["text"])

    def test_the_window_can_ask_for_the_natural_voice_and_sees_the_install(self):
        from nucleo import instala
        pedidos = []
        self.abre()
        with mock.patch.object(instala, "empieza", lambda *a: pedidos.append(a) or True):
            codigo, _, crudo = self.pide("/api/instala", {"voz": True})
        self.assertEqual(codigo, 200, crudo)
        con_voz, antes, despues = pedidos[0]
        self.assertTrue(con_voz)
        self.assertTrue(callable(antes) and callable(despues), "no suelta ni recarga el oído")
        dicho = json.loads(crudo)["instalando"]
        self.assertEqual(sorted(dicho), ["acabo", "activa", "error", "linea", "minutos", "que"])
        self.assertFalse(dicho["activa"])
        self.assertEqual(self.pide("/api/instala", {"voz": True}, llave=False)[0], 403)

    def test_the_state_says_what_is_missing(self):
        self.abre()
        estado = json.loads(self.pide("/api/estado")[2])
        self.assertFalse(estado["clave"])
        self.assertEqual(estado["modelo"], "claude-opus-5-6")
        self.assertEqual([m["id"] for m in estado["modelos"]], ["auto"] + list(nube.PRECIOS))
        self.assertEqual(estado["cerebros"], {"charla": "Opus", "fondo": "Opus"})
        self.assertEqual(estado["voz"]["instalada"], True)

    def test_changing_the_model_starts_a_new_conversation_and_is_kept(self):
        self.abre(respuesta([{"type": "text", "text": "Hola."}]),
                  respuesta([{"type": "text", "text": "Hola otra vez."}]))
        self.turno(dato={"texto": "hola"})
        codigo, _, crudo = self.pide("/api/modelo", {"modelo": "claude-sonnet-5-6"})
        self.assertEqual(json.loads(crudo)["modelo"], "claude-sonnet-5-6")
        self.turno(dato={"texto": "hola"})
        self.assertEqual(self.red.pedidos[1]["model"], "claude-sonnet-5-6")
        self.assertEqual(len(self.red.pedidos[1]["messages"]), 1)
        self.assertEqual(agente.Agente(cliente=self.red.cliente()).modelo, "claude-sonnet-5-6")
        self.assertEqual(self.pide("/api/modelo", {"modelo": "gpt-inventado"})[0], 400)

    def test_auto_is_a_choice_like_any_other_and_says_which_two_it_uses(self):
        self.abre(respuesta([{"type": "text", "text": "Hola."}]))
        codigo, _, crudo = self.pide("/api/modelo", {"modelo": "auto"})
        estado = json.loads(crudo)
        self.assertEqual((codigo, estado["modelo"]), (200, "auto"))
        self.assertEqual(estado["cerebros"], {"charla": "Haiku", "fondo": "Opus"})
        self.turno(dato={"texto": "hola"})
        self.assertEqual(self.red.pedidos[0]["model"], "claude-haiku-5-5")
        self.assertIn("pensar_a_fondo", [t["name"] for t in self.red.pedidos[0]["tools"]])
        self.assertEqual(lugar.ajustes()["modelo"], "auto", "se recuerda la próxima vez")

    def test_closing_is_asked_through_the_door(self):
        self.abre()
        self.assertEqual(self.pide("/api/salir")[0], 200)
        self.assertTrue(self.liv.salir.wait(2))


class PanelesTests(Caso):
    """Lo que piden los paneles de la ventana: medir, y abrir lo que ya esta en su lista."""

    def test_the_panels_need_the_window_key_like_everything_else(self):
        self.abre()
        for ruta in ("tablero", "tablero_abre", "tablero_ventanas", "sonido"):
            codigo, _, crudo = self.pide("/api/" + ruta, llave=False)
            self.assertEqual((codigo, json.loads(crudo)["codigo"]), (403, "SIN_LLAVE"), ruta)

    def test_the_panels_get_what_this_pc_measures(self):
        self.abre()
        avisos.pon("Llamar al proveedor", en_minutos=30)
        codigo, visto = self.dice("tablero")
        self.assertEqual(codigo, 200)
        self.assertEqual(set(visto), {"sistema", "pendientes", "accesos", "ventanas", "archivos", "tiempo", "encargos",
                                      "rutinas", "agenda", "correo", "tareas", "proyectos", "reuniones"})
        self.assertEqual(visto["tareas"]["total"], 0)
        self.assertEqual(visto["reuniones"], {"grabando": 0, "en_ello": 0, "total": 0})
        self.assertEqual(visto["correo"], {"puesta": False, "sin_leer": None, "ultimo": None})
        self.assertEqual(visto["agenda"], [])
        self.assertEqual((visto["encargos"], visto["rutinas"]), ([], []))
        self.assertIsNone(visto["tiempo"], "sin ciudad puesta no hay tiempo, ni se pide")
        self.assertEqual(visto["pendientes"][0]["texto"], "Llamar al proveedor")
        self.assertIn("mem", visto["sistema"])

    def test_a_click_opens_only_what_is_on_the_list(self):
        self.abre()
        tablero.anota("programa", "Revit 2026", "C:\\menu\\Revit 2026.lnk")
        abiertos = []
        with mock.patch.object(pc, "abrir", lambda que, al_abrir=None: abiertos.append(que) or "Abierto Revit 2026."):
            self.assertEqual(self.dice("tablero_abre", {"que": "acceso", "n": 0, "nombre": "Revit 2026"}),
                             (200, {"dice": "Abierto Revit 2026."}))
            # Lo que la ventana mande y no este en la lista de este PC no se abre: ni una ruta, ni una orden.
            for mal in ({"que": "acceso", "n": 0, "nombre": "C:\\Windows\\System32\\cmd.exe"},
                        {"que": "archivo", "n": 0, "nombre": "secreto.txt"}, {"que": "orden", "n": 0}, {}):
                codigo, visto = self.dice("tablero_abre", mal)
                self.assertIn((codigo, visto["codigo"]), ((400, "TABLERO_NO"), (404, "TABLERO_NADA")), mal)
        self.assertEqual(abiertos, ["Revit 2026"])

    def test_the_sound_buttons_press_media_keys_and_nothing_else(self):
        self.abre()
        pulsadas = []
        with mock.patch.object(pc, "tecla", lambda accion, veces=1: pulsadas.append(accion) or "Hecho."):
            self.assertEqual(self.dice("sonido", {"accion": "silenciar"}), (200, {"dice": "Hecho."}))
        self.assertEqual(pulsadas, ["silenciar"])
        codigo, visto = self.dice("sonido", {"accion": "apagar"})          # la de verdad: no es una tecla de medios
        self.assertEqual((codigo, visto["codigo"]), (400, "TECLA_NO"))
        pagina = (RAIZ / "ui" / "index.html").read_text(encoding="utf-8")
        botones = re.findall(r'data-accion="([^"]+)"', pagina)
        self.assertEqual(len(botones), 6)
        self.assertLessEqual(set(botones), set(pc.TECLAS), "un boton de sonido pide una tecla que no existe")

    def test_hiding_the_windows_is_remembered(self):
        self.abre()
        with mock.patch.object(tablero, "WINDOWS", True), mock.patch.object(tablero, "_titulos", return_value=["Excel", "Bloc"]):
            codigo, visto = self.dice("tablero_ventanas", {"ver": False})
            self.assertEqual((codigo, visto["ventanas"]), (200, {"ver": False}))
            self.assertFalse(lugar.ajustes()["ver_ventanas"])
            self.assertEqual(self.dice("tablero")[1]["ventanas"], {"ver": False})
            visto = self.dice("tablero_ventanas", {"ver": True})[1]["ventanas"]
            self.assertEqual((visto["delante"], visto["otras"], visto["cuantas"]), ("Excel", ["Bloc"], 2))

    def test_an_errand_runs_apart_is_seen_in_the_panels_and_announced_once(self):
        encarga = {"type": "tool_use", "id": "toolu_e", "name": "encargar",
                   "input": {"encargo": "Resume los informes de Documentos en un archivo.", "titulo": "Resumir informes"}}
        self.abre(respuesta([encarga], "tool_use"),                              # la conversación: lo encarga
                  respuesta([{"type": "text", "text": "Me pongo con ello y te aviso."}]),
                  respuesta([{"type": "text", "text": "Sí, salió bien."}]))
        # El encargo habla con Claude a la vez que la conversación: aquí, cada uno con su red de mentira.
        aparte, de_verdad = Red(respuesta([{"type": "text", "text": "Resumen hecho: está en Documentos, LIV."}])), encargos._obrero

        def obrero(principal):
            hecho = de_verdad(principal)
            hecho._cliente = aparte.cliente()
            return hecho
        parche = mock.patch.object(encargos, "_obrero", obrero)
        parche.start()
        self.addCleanup(parche.stop)
        eventos = self.turno(dato={"texto": "resume los informes"})
        self.assertEqual([e["ve"] for e in eventos if e["t"] == "accion"], ["encargo aparte · Resumir informes"])
        self.assertEqual(eventos[-1]["t"], "fin")
        for _ in range(300):
            visto = self.dice("tablero")[1]["encargos"]
            if visto and visto[0]["como"] != "marcha":
                break
            time.sleep(0.01)
        self.assertEqual((visto[0]["n"], visto[0]["titulo"], visto[0]["como"]), (1, "Resumir informes", "hecho"))
        codigo, pulso = self.dice("pulso")
        self.assertEqual(pulso["encargos"], [{"n": 1, "titulo": "Resumir informes", "como": "hecho",
                                              "dice": "Resumen hecho: está en Documentos, LIV.", "origen": ""}])
        self.assertEqual(self.dice("pulso")[1]["encargos"], [], "se anuncia una sola vez")
        # Y el modelo se entera en el turno siguiente, sin que nadie se lo repita.
        self.turno(dato={"texto": "¿salió bien?"})
        llego = json.dumps(self.red.pedidos[-1]["messages"][-1], ensure_ascii=False)
        self.assertIn("El encargo 1 «Resumir informes» ha acabado (terminado)", llego)
        self.assertIn("Resumen hecho", llego)
        self.assertIn("ENCARGO APARTE", aparte.pedidos[0]["messages"][0]["content"][0]["text"])

    def test_an_errand_is_stopped_from_the_window_and_closing_stops_them_all(self):
        self.abre()
        codigo, _, crudo = self.pide("/api/encargo_para", {"n": 1}, llave=False)
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (403, "SIN_LLAVE"))
        self.assertEqual((self.dice("encargo_para", {"n": 9})[0], self.dice("encargo_para", {"n": 9})[1]["codigo"]),
                         (404, "ENCARGO_NADA"))
        suelta = threading.Event()
        en_marcha = encargos.Encargo(1, "Uno lento", "Un encargo que no acaba.", 1.0)
        encargos.TODOS.append(en_marcha)
        codigo, visto = self.dice("encargo_para", {"n": 1})
        self.assertEqual(codigo, 200)
        self.assertTrue(en_marcha.para.is_set())
        self.assertEqual(visto["encargos"][0]["titulo"], "Uno lento")
        otro = encargos.Encargo(2, "Otro", "Otro encargo que no acaba.", 1.0)
        encargos.TODOS.append(otro)
        self.dice("salir")
        self.assertTrue(otro.para.is_set(), "con LIV cerrada nada sigue gastando")
        suelta.set()

    def test_a_watched_folder_speaks_up_through_the_pulse_and_the_model_is_told(self):
        self.abre(respuesta([{"type": "text", "text": "Lo abro."}]))
        nueva = {"clase": "vigila", "titulo": "Descargas", "texto": "Ha llegado un archivo a Descargas: oferta.pdf.",
                 "nota": "[Ha llegado un archivo nuevo a una carpeta que vigilas, y LIV ya se lo ha dicho: C:\\Descargas\\oferta.pdf]"}
        with mock.patch.object(rutinas, "toca", side_effect=[[dict(nueva)], []]):
            codigo, pulso = self.dice("pulso")
            self.assertEqual(pulso["novedades"], [{"clase": "vigila", "titulo": "Descargas",
                                                   "texto": "Ha llegado un archivo a Descargas: oferta.pdf."}])
            self.assertEqual(self.dice("pulso")[1]["novedades"], [])
        self.turno(dato={"texto": "ábrelo"})
        llego = json.dumps(self.red.pedidos[0]["messages"][-1], ensure_ascii=False)
        self.assertIn("oferta.pdf]", llego, "la nota lleva la ruta, para que «ábrelo» se entienda")

    def test_a_broken_routine_does_not_take_the_pulse_down(self):
        self.abre()
        avisos.pon("llamar al proveedor", en_minutos=0.0001)
        time.sleep(0.05)
        with mock.patch.object(rutinas, "toca", side_effect=RuntimeError("roto")):
            codigo, pulso = self.dice("pulso")
        self.assertEqual((codigo, pulso["novedades"]), (200, []))
        self.assertEqual([a["texto"] for a in pulso["avisos"]], ["llamar al proveedor"], "los avisos siguen saltando")

    def test_a_routine_is_shown_in_the_panels_and_removed_from_the_window(self):
        self.abre()
        rutinas.pon("Dime el tiempo de hoy y los avisos puestos.", "9:00", "laborables", "Parte de la mañana")
        visto = self.dice("tablero")[1]["rutinas"]
        self.assertEqual(visto, [{"n": 1, "tipo": "hora", "titulo": "Parte de la mañana", "cuando": "de lunes a viernes · 9:00"}])
        codigo, _, crudo = self.pide("/api/rutina_quita", {"n": 1}, llave=False)
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (403, "SIN_LLAVE"))
        self.assertEqual(self.dice("rutina_quita", {"n": 7})[1]["codigo"], "RUTINA_NADA")
        codigo, queda = self.dice("rutina_quita", {"n": 1})
        self.assertEqual((codigo, queda["rutinas"]), (200, []))

    def test_a_routine_that_fires_is_told_as_a_routine(self):
        self.abre(respuesta([{"type": "text", "text": "De nada."}]))
        aparte = Red(respuesta([{"type": "text", "text": "Hoy hay 8 grados y tienes un aviso a las 12."}]))
        de_verdad = encargos._obrero

        def obrero(principal):
            hecho = de_verdad(principal)
            hecho._cliente = aparte.cliente()
            return hecho
        parche = mock.patch.object(encargos, "_obrero", obrero)
        parche.start()
        self.addCleanup(parche.stop)
        ayer = datetime.datetime.now() - datetime.timedelta(days=1)
        rutinas.pon("Dime el tiempo de hoy y los avisos puestos.", "0:00", "", "Parte de la mañana", ahora=ayer)
        hora = datetime.datetime.now().replace(hour=0, minute=30)
        with mock.patch.object(rutinas, "toca", side_effect=lambda: rutinas.__dict__["_toca_de_verdad"](hora, mira=False)):
            self.dice("pulso")                                      # le llega la hora: se pone en marcha
        for _ in range(1500):                                       # con la maquina cargada tarda: espera hasta 15 s
            if encargos.vistos() and encargos.vistos()[0]["como"] != "marcha":
                break
            time.sleep(0.01)
        acabado = self.dice("pulso")[1]["encargos"]
        self.assertEqual([(e["titulo"], e["como"], e["origen"]) for e in acabado], [("Parte de la mañana", "hecho", "rutina")])
        self.turno(dato={"texto": "gracias"})
        llego = json.dumps(self.red.pedidos[0]["messages"][-1], ensure_ascii=False)
        self.assertIn("La rutina «Parte de la mañana» ha saltado (terminado) y LIV ya se lo ha dicho: Hoy hay 8 grados", llego)

    def test_what_is_said_is_kept_and_found_another_day(self):
        self.abre(respuesta([{"type": "text", "text": "Apuntado: la planta 2 va con conducto de fibra."}]),
                  respuesta([{"type": "tool_use", "id": "toolu_h", "name": "lo_hablado", "input": {"busca": "planta 2"}}], "tool_use"),
                  respuesta([{"type": "text", "text": "Quedamos en conducto de fibra."}]))
        self.assertEqual(self.dice("estado")[1]["diario"], {"turnos": 0, "desde": ""})
        self.turno(dato={"texto": "en la planta 2 quedamos en fibra"})
        self.assertEqual(self.dice("estado")[1]["diario"]["turnos"], 1)
        self.dice("nueva")                                            # otra conversación: lo anterior ya no está delante
        eventos = self.turno(dato={"texto": "¿en qué quedamos de la planta 2?"})
        paso = [e for e in eventos if e["t"] == "accion"][0]
        self.assertEqual((paso["ve"], paso["ok"], paso["sale"]), ("lo hablado · planta 2", True, True))
        vuelta = json.dumps(self.red.pedidos[2]["messages"][-1], ensure_ascii=False)
        self.assertIn("en la planta 2 quedamos en fibra", vuelta)
        self.assertIn("LO ÚLTIMO QUE HABLASTEIS", json.dumps(self.red.pedidos[1]["system"], ensure_ascii=False))
        self.assertEqual(self.dice("estado")[1]["diario"]["turnos"], 2)

    def test_what_is_said_in_the_fluid_conversation_is_kept_too(self):
        self.abre()
        fluida.ULTIMO.update(cuando=0.0, hablado=[])
        codigo, _, crudo = self.pide("/api/fluida_dicho", {"pides": "¿qué hora es?", "dice": "Las nueve."}, llave=False)
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (403, "SIN_LLAVE"))
        self.assertEqual(self.dice("fluida_dicho", {"pides": "¿qué hora es?", "dice": "Las nueve y cuarto."}), (200, {"apuntado": True}))
        self.assertEqual(self.dice("fluida_dicho", {"pides": None, "dice": ["raro"]})[0], 200)
        self.assertEqual(self.dice("fluida_dicho", {})[0], 200)
        self.assertEqual([(e["p"], e["d"]) for e in diario._lineas()],
                         [("¿qué hora es?", "Las nueve y cuarto."), ("", "['raro']")])
        # Y queda a mano por si la conversación se cuelga y se reabre enseguida.
        self.assertEqual(fluida.ULTIMO["hablado"][0], ("¿qué hora es?", "Las nueve y cuarto."))

    def test_the_weather_needs_the_key_and_refuses_nonsense(self):
        self.abre()
        for ruta in ("tiempo_busca", "tiempo_pon", "tiempo_quita"):
            codigo, _, crudo = self.pide("/api/" + ruta, llave=False)
            self.assertEqual((codigo, json.loads(crudo)["codigo"]), (403, "SIN_LLAVE"), ruta)
        for ruta, dato, codigo in (("tiempo_busca", {"ciudad": "a"}, "TIEMPO_CIUDAD"), ("tiempo_busca", {}, "TIEMPO_CIUDAD"),
                                   ("tiempo_pon", {"nombre": "Madrid", "lat": "norte", "lon": 1}, "TIEMPO_SITIO"),
                                   ("tiempo_pon", {}, "TIEMPO_SITIO")):
            self.assertEqual((self.dice(ruta, dato)[0], self.dice(ruta, dato)[1]["codigo"]), (400, codigo), dato)
        self.assertNotIn("tiempo", lugar.ajustes())

    def test_a_city_is_searched_set_shown_and_forgotten(self):
        self.abre()
        hallado = {"results": [{"name": "Madrid", "admin1": "Comunidad de Madrid", "country": "España",
                                "latitude": 40.4165, "longitude": -3.70256}]}
        with mock.patch.object(tiempo, "_pide", return_value=hallado) as pedido:
            codigo, visto = self.dice("tiempo_busca", {"ciudad": "madrid"})
        self.assertEqual(pedido.call_args.args[1]["name"], "madrid")
        self.assertEqual((codigo, visto), (200, {"lugares": [
            {"nombre": "Madrid", "zona": "Comunidad de Madrid · España", "lat": 40.42, "lon": -3.7}]}))
        with mock.patch.object(tiempo, "pronostico", return_value=REAL):
            codigo, visto = self.dice("tiempo_pon", visto["lugares"][0])
            self.assertEqual((codigo, visto["tiempo"]["lugar"]), (200, "Madrid"))
            for _ in range(200):
                visto = self.dice("tablero")[1]["tiempo"]
                if "grados" in visto:
                    break
                time.sleep(0.01)
        self.assertEqual((visto["grados"], visto["dice"], len(visto["dias"])), (8, "despejado", 4))
        codigo, visto = self.dice("tiempo_quita")
        self.assertEqual((codigo, visto["tiempo"]), (200, None))
        self.assertIsNone(lugar.ajustes()["tiempo"])

    def test_a_search_that_fails_says_why(self):
        self.abre()
        with mock.patch.object(tiempo, "_pide", side_effect=Fallo("No hay conexión con el servicio del tiempo. Comprueba internet.",
                                                                 "TIEMPO_SIN_RED", 503)):
            codigo, visto = self.dice("tiempo_busca", {"ciudad": "madrid"})
        self.assertEqual((codigo, visto["codigo"]), (503, "TIEMPO_SIN_RED"))
        self.assertIn("No hay conexión", visto["error"])

    def test_the_city_reaches_claude_only_when_asked_about_the_weather(self):
        pregunta = {"type": "tool_use", "id": "toolu_t", "name": "tiempo_que_hace", "input": {}}
        self.abre(respuesta([{"type": "text", "text": "Hola."}]),
                  respuesta([pregunta], "tool_use"), respuesta([{"type": "text", "text": "Ocho grados y despejado."}]))
        tiempo.pon("Villanueva del Trabuco", 37.03, -4.34)
        with mock.patch.object(tiempo, "pronostico", return_value=REAL):
            self.assertEqual(self.dice("tablero")[1]["tiempo"]["lugar"], "Villanueva del Trabuco")
            self.turno(dato={"texto": "hola"})
            # Una orden cualquiera, con el panel a la vista: la ciudad no viaja.
            enviado = json.dumps(self.red.pedidos, ensure_ascii=False)
            self.assertNotIn("Trabuco", enviado)
            self.assertNotIn("37.03", enviado)
            # Preguntar por el tiempo: Claude lo lee del panel, y la pantalla marca que ha salido.
            eventos = self.turno(dato={"texto": "¿qué tiempo hace?"})
        hecho = [e for e in eventos if e["t"] == "accion"]
        self.assertEqual([(e["ve"], e["ok"], e["sale"]) for e in hecho], [("el tiempo · del panel", True, True)])
        vuelta = json.dumps(self.red.pedidos[-1]["messages"][-1], ensure_ascii=False)
        self.assertIn("El tiempo en Villanueva del Trabuco", vuelta)
        self.assertIn("8 grados, despejado", vuelta)
        self.assertNotIn("37.03", json.dumps(self.red.pedidos, ensure_ascii=False), "las coordenadas, nunca")
        self.assertEqual(eventos[-1]["t"], "fin")

    def test_the_window_titles_stay_in_this_pc(self):
        # Se ensenan en la ventana y nada mas: ni van a Claude ni se guardan en el registro de turnos.
        self.abre(respuesta([{"type": "text", "text": "Hola."}]))
        with mock.patch.object(tablero, "WINDOWS", True), \
                mock.patch.object(tablero, "_titulos", return_value=["Nóminas diciembre.xlsx - Excel"]):
            self.assertEqual(self.dice("tablero")[1]["ventanas"]["delante"], "Nóminas diciembre.xlsx - Excel")
            self.turno(dato={"texto": "hola"})
        self.assertNotIn("Nóminas", json.dumps(self.red.pedidos, ensure_ascii=False))
        for guardado in lugar.AGENTE.rglob("*"):
            if guardado.is_file():
                self.assertNotIn("Nóminas", guardado.read_text(encoding="utf-8", errors="replace"), guardado.name)


class CorreoTests(Caso):
    """La cuenta de correo se pone por la puerta de la ventana, y la contraseña no vuelve a salir."""
    CLAVE = "abcd efgh ijkl mnop"

    def setUp(self):
        super().setUp()
        from tests import buzon
        self.s = buzon.Servidores(self, buzon.Buzon("ana@gmail.com", "abcdefghijklmnop"),
                                  buzon.Salida("ana@gmail.com", "abcdefghijklmnop"))
        for nombre, valor in (("_abre_imap", self.s.abre_imap), ("_abre_smtp", self.s.abre_smtp)):
            parche = mock.patch.object(correo, nombre, valor)
            parche.start()
            self.addCleanup(parche.stop)
        self.abre()

    def test_the_account_is_checked_saved_and_shown_without_its_password(self):
        codigo, _, crudo = self.pide("/api/estado")
        self.assertEqual(json.loads(crudo)["correo"], {"puesta": False, "direccion": "", "proveedor": "", "firma": None})
        codigo, _, crudo = self.pide("/api/correo_pon", {"direccion": "ana@gmail.com", "clave": self.CLAVE, "nombre": "Ana Ruiz"})
        self.assertEqual(codigo, 200, crudo)
        self.assertEqual(json.loads(crudo)["correo"], {"puesta": True, "direccion": "ana@gmail.com", "proveedor": "Gmail",
                                                       "firma": None})
        self.assertEqual(self.s.salida.entradas, [("ana@gmail.com", "abcdefghijklmnop")], "se entró de verdad a enviar")
        for respuesta_ in (crudo, self.pide("/api/estado")[2]):
            for secreto in (self.CLAVE, "abcdefghijklmnop", "secreto"):
                self.assertNotIn(secreto, respuesta_.decode())
        # Ni en lo que LIV apunta de si misma: la caja negra, los ajustes, el diario.
        for archivo in lugar.AGENTE.rglob("*"):
            if archivo.is_file() and archivo != lugar.CORREO:
                self.assertNotIn("abcdefghijklmnop", archivo.read_text(encoding="utf-8", errors="replace"), archivo.name)
        codigo, _, crudo = self.pide("/api/correo_quita")
        self.assertEqual(json.loads(crudo)["correo"]["puesta"], False)
        self.assertFalse(lugar.CORREO.exists())

    def test_an_account_that_does_not_get_in_is_refused_with_the_reason_and_nothing_is_saved(self):
        codigo, _, crudo = self.pide("/api/correo_pon", {"direccion": "ana@gmail.com", "clave": "la de siempre"})
        dato = json.loads(crudo)
        self.assertEqual((codigo, dato["codigo"]), (401, "CORREO_CLAVE"))
        self.assertIn("contraseña de aplicación", dato["error"])
        self.assertNotIn("la de siempre", crudo.decode())
        self.assertFalse(lugar.CORREO.exists())
        codigo, _, crudo = self.pide("/api/correo_pon", {"direccion": "ana@hotmail.com", "clave": "x"})
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (422, "CORREO_MICROSOFT"))
        codigo, _, crudo = self.pide("/api/correo_pon", {})
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (422, "CORREO_DIRECCION"))

    def test_the_door_is_only_for_the_window(self):
        codigo, _, _ = self.pide("/api/correo_pon", {"direccion": "ana@gmail.com", "clave": self.CLAVE}, llave=False)
        self.assertEqual(codigo, 403)
        codigo, _, _ = self.pide("/api/correo_quita", llave=False)
        self.assertEqual(codigo, 403)
        self.assertEqual(self.s.buzon.entradas, [])


class PiezasDelCorreoTests(Caso):
    """Lo que la ventana hace con un correo sin pasar por el modelo: pintar sus imágenes, guardar y abrir
    sus adjuntos, poner lo que se adjunta al escribir y la imagen de la firma."""
    ENTRADA = "Bandeja de entrada"

    def setUp(self):
        super().setUp()
        from tests import buzon
        from tests.test_adjuntos import con_fotos
        self.s = buzon.Servidores(self)
        for nombre, valor in (("_abre_imap", self.s.abre_imap), ("_abre_smtp", self.s.abre_smtp)):
            parche = mock.patch.object(correo, nombre, valor)
            parche.start()
            self.addCleanup(parche.stop)
        self.casa = Path(tempfile.mkdtemp(prefix="liv-casa-")).resolve()
        self.addCleanup(shutil.rmtree, self.casa, True)
        (self.casa / "Documents").mkdir()
        self.lanzado = []
        for parche in (mock.patch.object(archivos, "casa", return_value=self.casa),
                       mock.patch.object(pc, "carpeta", side_effect=lambda n: self.casa / "Documents"),
                       mock.patch.object(pc, "_lanza", side_effect=lambda destino, nombre: self.lanzado.append(destino))):
            parche.start()
            self.addCleanup(parche.stop)
        correo.pon("ana@prueba.test", "clave de app", "Ana Ruiz", "imap.prueba.test", "smtp.prueba.test")
        self.s.buzon.pon(con_fotos())
        self.donde = self.casa / "Documents" / "LIV" / "Adjuntos"

    def abre_el_correo(self, *respuestas):
        self.abre(*respuestas)
        codigo, vista = self.dice("escena", {"cual": "correo", "abre": 1, "carpeta": self.ENTRADA})
        self.assertEqual(codigo, 200, vista)
        return vista["abierto"]

    def test_the_open_mail_tells_the_window_its_pictures_and_serves_them_as_what_they_are(self):
        abierto = self.abre_el_correo()
        self.assertEqual([(f["k"], f["nombre"], f["adjunto"]) for f in abierto["imagenes"]],
                         [(0, "image001.png", 0), (1, "fachada norte.jpg", 1), (2, "sin tipo.dat", 4)])
        self.assertNotIn("parte", json.dumps(abierto), "a la ventana van datos, no las tripas del correo")
        codigo, cabeceras, cuerpo = self.pide("/api/correo_imagen", {"n": 1, "carpeta": self.ENTRADA, "k": 0})
        self.assertEqual((codigo, cabeceras["Content-Type"], cuerpo), (200, "image/png", png(800, 600)))
        # Como todo lo que sale por la puerta: sin adivinar de qué es, sin guardarse y con la norma puesta.
        self.assertEqual((cabeceras["X-Content-Type-Options"], cabeceras["Cache-Control"]), ("nosniff", "no-store"))
        self.assertIn("default-src 'self'", cabeceras["Content-Security-Policy"])
        codigo, cabeceras, cuerpo = self.pide("/api/correo_imagen", {"n": 1, "carpeta": self.ENTRADA, "k": 2})
        self.assertEqual((codigo, cabeceras["Content-Type"]), (200, "image/png"), "dice ser un archivo cualquiera y es un PNG")
        for mala in (3, -1, "x", None):
            codigo, dicho = self.dice("correo_imagen", {"n": 1, "carpeta": self.ENTRADA, "k": mala})
            self.assertEqual((codigo, dicho["codigo"]), (404, "IMAGEN_NADA"), mala)
        self.assertEqual(self.pide("/api/correo_imagen", {"n": 1, "carpeta": self.ENTRADA, "k": 0}, llave=False)[0], 403)
        self.assertEqual(self.pide("/api/correo_imagen", {"n": 1, "carpeta": self.ENTRADA, "k": 0},
                                   origen="http://malo.test")[0], 403)

    def test_the_window_may_paint_its_own_pictures_and_none_from_outside(self):
        self.abre()
        norma = self.pide("/", metodo="GET")[1]["Content-Security-Policy"]
        reglas = {r.split()[0]: r.split()[1:] for r in norma.split(";") if r.strip()}
        self.assertEqual(reglas["img-src"], ["'self'", "blob:"])
        self.assertEqual(reglas["default-src"], ["'self'"])
        for nombre, valores in reglas.items():
            if nombre != "connect-src":
                self.assertFalse([v for v in valores if "http" in v or "*" in v or v == "data:"], nombre)

    def test_a_click_saves_an_attachment_and_another_opens_it(self):
        self.abre_el_correo()
        codigo, hecho = self.dice("correo_adjunto", {"n": 1, "carpeta": self.ENTRADA, "adjunto": 2})
        self.assertEqual((codigo, hecho["nombre"], hecho["abierto"]), (200, "plano.pdf", False))
        self.assertEqual(Path(hecho["ruta"]).read_bytes(), b"%PDF-1.4 plano")
        self.assertEqual(Path(hecho["ruta"]).parent, self.donde)
        self.assertEqual(self.lanzado, [])
        codigo, hecho = self.dice("correo_adjunto", {"n": 1, "carpeta": self.ENTRADA, "adjunto": 2, "abre": True})
        self.assertEqual((hecho["estaba"], hecho["abierto"], self.lanzado), (True, True, [str(self.donde / "plano.pdf")]))
        # Una imagen pegada en el texto se guarda por su número de imagen.
        codigo, hecho = self.dice("correo_adjunto", {"n": 1, "carpeta": self.ENTRADA, "foto": 0})
        self.assertEqual((codigo, hecho["nombre"]), (200, "image001.png"))
        # Lo guardado sale en el panel de archivos, como lo que guarda LIV.
        self.assertIn("plano.pdf", json.dumps(tablero.vivo(True), ensure_ascii=False))
        codigo, dicho = self.dice("correo_adjunto", {"n": 1, "carpeta": self.ENTRADA, "adjunto": 9})
        self.assertEqual((codigo, dicho["codigo"]), (404, "ADJUNTO_NADA"))
        codigo, dicho = self.dice("correo_carpeta")
        self.assertEqual((codigo, dicho["carpeta"], self.lanzado[-1]), (200, str(self.donde), str(self.donde)))
        self.assertEqual(self.pide("/api/correo_adjunto", {"n": 1, "carpeta": self.ENTRADA, "adjunto": 2}, llave=False)[0], 403)
        self.assertEqual(self.pide("/api/correo_carpeta", llave=False)[0], 403)

    def test_what_can_run_is_refused_at_the_door_too(self):
        from tests import buzon
        self.s.buzon.pon(buzon.correo(("Juan Pérez", "juan@acme.test"), "Programa", "Ahí va.", adjuntos=[("visor.exe", b"MZ")]))
        self.abre()
        codigo, dicho = self.dice("correo_adjunto", {"n": 2, "carpeta": self.ENTRADA, "adjunto": 1, "abre": True})
        self.assertEqual((codigo, dicho["codigo"]), (403, "ADJUNTO_PELIGRO"))
        self.assertEqual((self.lanzado, self.donde.exists()), ([], False))

    def test_files_to_attach_come_in_as_bytes_with_their_name_in_a_header(self):
        self.abre()
        self.assertEqual(self.dice("correo_bandeja")[1]["archivos"], [])
        codigo, _, crudo = self.pide("/api/correo_bandeja", archivo=b"%PDF-1.4 plano",
                                     mas={"X-Nombre": "plano%20planta%202%20%E2%80%94%20climatizaci%C3%B3n.pdf"})
        self.assertEqual(codigo, 200, crudo)
        self.assertEqual(json.loads(crudo)["archivos"], [{"n": 1, "nombre": "plano planta 2 — climatización.pdf", "peso": "1 KB"}])
        self.pide("/api/correo_bandeja", archivo=b"x", mas={"X-Nombre": "..%2F..%2Fsecreto%5Cnotas.txt"})
        self.pide("/api/correo_bandeja", archivo=b"y")
        self.assertEqual([a["nombre"] for a in self.dice("correo_bandeja")[1]["archivos"]],
                         ["plano planta 2 — climatización.pdf", "notas.txt", "adjunto"])
        self.assertEqual([a["n"] for a in self.dice("correo_bandeja", {"quita": 2})[1]["archivos"]], [1, 3])
        self.assertEqual(self.dice("correo_bandeja", {"todos": True})[1]["archivos"], [])
        codigo, dicho = self.dice("correo_bandeja", {})
        self.assertEqual((codigo, dicho["archivos"], dicho["caben"]), (200, [], "20,0 MB"))
        codigo, _, crudo = self.pide("/api/correo_bandeja", archivo=b"")
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (422, "ADJUNTO_VACIO"))
        self.assertEqual(self.pide("/api/correo_bandeja", archivo=b"x", llave=False)[0], 403)
        self.assertEqual(self.dice("correo_bandeja")[1]["archivos"], [])

    def test_a_file_bigger_than_a_request_but_not_than_a_mail_fits_only_through_that_door(self):
        self.abre()
        grande = bytes(servidor.CABE + 1000)
        codigo, _, crudo = self.pide("/api/correo_bandeja", archivo=grande, mas={"X-Nombre": "planos.zip"})
        self.assertEqual((codigo, json.loads(crudo)["archivos"][0]["peso"]), (200, "8,0 MB"))
        # Lo que no cabe se rechaza por lo que anuncia, antes de leerlo: por las demás puertas, lo de siempre.
        def anuncia(ruta, largo):
            with closing(HTTPConnection("127.0.0.1", self.servidor.server_port, timeout=10)) as c:
                c.putrequest("POST", ruta)
                c.putheader("X-Liv", self.liv.clave)
                c.putheader("Content-Type", "application/octet-stream")
                c.putheader("Content-Length", str(largo))
                c.endheaders()
                return c.getresponse().status
        self.assertEqual(anuncia("/api/correo_firma", len(grande)), 413)
        self.assertEqual(anuncia("/api/turno", len(grande)), 413)
        self.assertEqual(anuncia("/api/correo_bandeja", servidor.SUBE + 1), 413)
        self.assertEqual(len(self.dice("correo_bandeja")[1]["archivos"]), 1)

    def test_the_signature_image_is_set_seen_resized_and_removed_through_the_door(self):
        self.abre()
        logo = png(640, 200)
        codigo, _, crudo = self.pide("/api/correo_firma", archivo=logo)
        self.assertEqual(codigo, 200, crudo)
        self.assertEqual(json.loads(crudo)["correo"]["firma"], {"ancho": 640, "alto": 200, "muestra": 320, "peso": "1 KB"})
        codigo, cabeceras, cuerpo = self.pide("/api/correo_firma_ve")
        self.assertEqual((codigo, cabeceras["Content-Type"], cuerpo), (200, "image/png", logo))
        self.assertEqual(self.dice("correo_firma", {"ancho": 200})[1]["correo"]["firma"]["muestra"], 200)
        self.assertEqual(self.dice("estado")[1]["correo"]["firma"]["muestra"], 200)
        codigo, _, crudo = self.pide("/api/correo_firma", archivo=b"<html>no soy una imagen</html>")
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (415, "FIRMA_TIPO"))
        self.assertEqual(self.dice("estado")[1]["correo"]["firma"]["ancho"], 640, "la que había sigue puesta")
        self.assertIsNone(self.dice("correo_firma", {"quita": True})[1]["correo"]["firma"])
        self.assertEqual(self.dice("correo_firma_ve")[0], 404)
        self.assertEqual(self.pide("/api/correo_firma", archivo=logo, llave=False)[0], 403)
        self.assertEqual(self.pide("/api/correo_firma_ve", llave=False)[0], 403)

    def test_the_mail_she_approves_says_it_takes_her_files_and_takes_them(self):
        pide = {"para": "luis@prueba.test", "asunto": "Planos", "texto": "Hola Luis:\n\nAhí van.\n\nAna"}
        self.abre(respuesta([{"type": "tool_use", "id": "toolu_1", "name": "enviar_correo", "input": pide}], "tool_use"),
                  respuesta([{"type": "text", "text": "Te pido aprobar el correo a Luis."}]),
                  respuesta([{"type": "text", "text": "Enviado."}]))
        self.pide("/api/correo_bandeja", archivo=b"%PDF-1.4 plano", mas={"X-Nombre": "plano.pdf"})
        sucesos = self.turno(dato={"texto": "mándale los planos a Luis"})
        (permiso,) = [s for s in sucesos if s["t"] == "permiso"]
        self.assertEqual((permiso["bandeja"], permiso["tema"]), (True, "correo"))
        self.assertNotIn("plano.pdf", permiso["detalle"], "lo que ella puso lo enseña la ventana, vivo")
        # Mientras espera el clic puede poner otro y quitar el primero: sale lo que hay al aprobar.
        self.pide("/api/correo_bandeja", archivo=b"notas", mas={"X-Nombre": "notas.txt"})
        self.dice("correo_bandeja", {"quita": 1})
        sucesos = self.turno("/api/permiso", dato={"n": permiso["n"], "si": True})
        (hecho,) = [s for s in sucesos if s["t"] == "accion"]
        self.assertEqual((hecho["ok"], hecho["bandeja"]), (True, True))
        llego = email.message_from_bytes(self.s.salida.enviados[-1]["crudo"], policy=email.policy.default)
        self.assertEqual([a.get_filename() for a in llego.iter_attachments()], ["notas.txt"])
        self.assertEqual(self.dice("correo_bandeja")[1]["archivos"], [])
        self.assertIn("Lleva lo que ella puso en la ventana para adjuntar: notas.txt.",
                      json.dumps(self.red.pedidos[2]["messages"][-1], ensure_ascii=False))


class TiemposTests(Caso):
    """«Va lento» no dice dónde. Cada turno dice cuánto tardó cada parte, y lo deja apuntado."""

    def test_a_turn_reports_how_long_each_part_took(self):
        self.abre(respuesta([{"type": "text", "text": "Son las cinco de la tarde."}]))
        fin = self.turno(audio=b"RIFF-un-wav")[-1]
        self.assertEqual(sorted(fin["tiempos"]),
                         ["audio", "escribe", "muda", "oido", "piensa", "total", "voz"])
        self.assertIs(fin["tiempos"]["muda"], False)
        for parte in ("oido", "piensa", "escribe", "voz", "total"):
            self.assertIsInstance(fin["tiempos"][parte], float, parte)
        self.assertGreaterEqual(fin["tiempos"]["total"], fin["tiempos"]["piensa"])

    def test_the_black_box_keeps_what_was_heard_said_and_how_long(self):
        from nucleo import registro
        self.abre(respuesta([{"type": "text", "text": "Son las cinco de la tarde."}]))
        self.turno(audio=b"RIFF-un-wav")
        ultimo = registro.ultimos(5)[-1]
        self.assertEqual(ultimo["oyo"], "¿Qué hora es?")
        self.assertEqual(ultimo["dijo"], "Son las cinco de la tarde.")
        self.assertEqual(ultimo["modelo"], "claude-opus-5-6")
        self.assertEqual(ultimo["oido_estado"]["cual"], "medium")
        self.assertEqual(ultimo["voz_estado"]["donde"], "cuda")
        self.assertIsInstance(ultimo["oido"], float)          # el tiempo no pisa al estado
        self.assertEqual(ultimo["fallo"], "")
        self.assertIn("total", ultimo)
        # Frase a frase: cuánto tardó cada una y si salió.
        self.assertEqual([(f["ok"], f["letras"]) for f in ultimo["frases"]], [(True, 26)])

    def test_a_failed_turn_is_in_the_black_box_with_its_code(self):
        from nucleo import registro
        self.abre(401)
        self.turno(dato={"texto": "hola"})
        self.assertEqual(registro.ultimos(1)[0]["fallo"], "CLAVE_MALA")

    def test_silence_leaves_no_line(self):
        from nucleo import registro
        self.abre(sentidos=Falsos(oido=""))
        self.turno(audio=b"RIFF-silencio")
        self.assertEqual(registro.ultimos(5), [])

    def test_the_black_box_does_not_grow_for_ever(self):
        from nucleo import lugar, registro
        casa_de_prueba(self)
        for n in range(registro.GUARDA + 25):
            registro.apunta({"n": n})
        lineas = lugar.TURNOS.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lineas), registro.GUARDA)
        self.assertEqual(registro.ultimos(1)[0]["n"], registro.GUARDA + 24)


class OidoDeVerdadTests(unittest.TestCase):
    """La clase de verdad, con el motor de voz sustituido: qué oído elige y cómo oye."""

    def setUp(self):
        casa_de_prueba(self)
        from sentidos import voice
        self.voice = voice
        self.elegidos, self.pedidos = [], []
        self.bajados = ["small", "medium"]
        self.respuestas = {}
        self.donde = "cuda"
        self.tarjeta = 12288                       # MB de la NVIDIA; None es un PC sin ella
        from nucleo import maquina
        parche = mock.patch.object(maquina, "mira", lambda de_nuevo=False: {"graficas": [
            {"nombre": "NVIDIA X", "nvidia": True, "vram_mb": self.tarjeta}] if self.tarjeta else []})
        parche.start()
        self.addCleanup(parche.stop)
        for nombre, falso in (("ears_here", lambda: list(self.bajados)),
                              ("chosen_device", lambda: self.donde),
                              ("ear_size", lambda cual=None: self.elegidos.append(cual) or cual),
                              ("transcribe", self._transcribe)):
            parche = mock.patch.object(voice, nombre, falso)
            parche.start()
            self.addCleanup(parche.stop)

    def _transcribe(self, audio, dictate=False):
        self.pedidos.append(dictate)
        sale = self.respuestas.get(dictate, "hola")
        if isinstance(sale, Exception):
            raise sale
        return sale

    def test_it_picks_the_best_ear_that_is_downloaded(self):
        servidor.Sentidos().oye(b"x")
        self.assertEqual(self.elegidos, ["medium"], "se quedó con el oído pequeño")
        self.elegidos.clear()
        self.bajados = ["small", "medium", "large-v3"]
        servidor.Sentidos().oye(b"x")
        self.assertEqual(self.elegidos, ["large-v3"])

    def test_without_a_graphics_card_it_takes_the_small_one(self):
        # En el procesador el mediano tarda segundos por frase: no sirve para conversar.
        self.donde = "cpu"
        servidor.Sentidos().oye(b"x")
        self.assertEqual(self.elegidos, ["small"])

    def test_before_the_first_try_it_goes_by_the_card_this_pc_has(self):
        self.donde = None                           # todavía no se ha probado la gráfica
        for tarjeta in (None, 2048, 6144, 12288):   # sin tarjeta, pequeña, media, grande
            self.tarjeta = tarjeta
            servidor.Sentidos().oye(b"x")
        self.assertEqual(self.elegidos, ["small", "small", "medium", "medium"])

    def test_without_a_card_your_own_choice_still_wins(self):
        from nucleo import lugar
        self.donde = "cpu"
        lugar.ajusta(oido="medium")
        servidor.Sentidos().oye(b"x")
        self.assertEqual(self.elegidos, ["medium"])

    def test_it_chooses_once_and_respects_a_saved_choice(self):
        from nucleo import lugar
        lugar.ajusta(oido="small")
        s = servidor.Sentidos()
        s.oye(b"x")
        s.oye(b"x")
        self.assertEqual(self.elegidos, ["small"])

    def test_it_listens_with_the_voice_filter_and_strips_the_time_marks(self):
        self.respuestas[False] = "[00:00:00] Hola, ¿qué tal?\n[00:00:03] ¿Me oyes?"
        self.assertEqual(servidor.Sentidos().oye(b"x"), "Hola, ¿qué tal? ¿Me oyes?")
        self.assertEqual(self.pedidos, [False])

    def test_nobody_speaking_is_nothing_not_a_failure(self):
        self.respuestas[False] = self.voice.Problem("No se detectó voz.", "VOICE_NO_SPEECH", 422)
        self.assertEqual(servidor.Sentidos().oye(b"x"), "")
        self.assertEqual(self.pedidos, [False], "volvió a transcribir un silencio sin filtro")

    def test_if_the_filter_breaks_on_this_pc_it_falls_back_and_stays_there(self):
        self.respuestas[False] = self.voice.Problem("El motor ha fallado.", "VOICE_ENGINE", 502)
        self.respuestas[True] = "hola sin filtro"
        s = servidor.Sentidos()
        self.assertEqual(s.oye(b"x"), "hola sin filtro")
        self.assertEqual(s.oye(b"x"), "hola sin filtro")
        self.assertEqual(self.pedidos, [False, True, True], "probó el filtro roto en cada frase")

    def test_a_missing_ear_is_said_as_such(self):
        self.respuestas[False] = self.voice.Problem("Activa primero el motor.", "VOICE_MISSING", 409)
        with self.assertRaises(Fallo) as mal:
            servidor.Sentidos().oye(b"x")
        self.assertEqual(mal.exception.code, "VOICE_MISSING")
        self.assertEqual(self.pedidos, [False])


class LosDoblesSeParecenTests(unittest.TestCase):
    """Un doble más permisivo que lo de verdad hace pasar pruebas que fallan en el PC."""

    def test_the_fake_senses_have_exactly_the_real_methods(self):
        publicos = lambda clase: sorted(n for n in vars(clase) if not n.startswith("_"))  # noqa: E731
        self.assertEqual(publicos(Falsos), publicos(servidor.Sentidos))

    def test_the_real_senses_call_things_the_carried_module_has(self):
        from sentidos import voice
        fuente = (RAIZ / "nucleo" / "servidor.py").read_text(encoding="utf-8")
        usados = set(re.findall(r"\bvoice\.(\w+)\(", fuente))
        self.assertGreater(len(usados), 5)
        for nombre in usados:
            self.assertTrue(callable(getattr(voice, nombre, None)), nombre)


if __name__ == "__main__":
    unittest.main()
