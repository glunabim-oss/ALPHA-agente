"""La conversación fluida (ElevenLabs Agents), contra un servidor que hace de ElevenLabs por HTTP de verdad.

Lo que se vigila: que el agente y sus herramientas se crean como dice la
referencia y una sola vez, que solo se toca lo que ha cambiado, que la clave
no llega a la ventana, que lo que pide permiso no se hace sin un clic, y que
cuando ElevenLabs rechaza algo se dice por qué en vez de quedarse a medias.
"""
import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from nucleo import agente, comprobar, diario, fluida, habla, herramientas as caja, lugar, memoria, registro, tiempo, vozpro
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba
from tests.test_servidor import Caso as CasoServidor

BUENA = "sk_" + "a1b2c3d4" * 5
VOCES = [{"voice_id": "v-valeria", "name": "Valeria", "labels": {"gender": "female", "language": "es"}},
         {"voice_id": "v-ingles", "name": "Sarah", "labels": {"gender": "female", "language": "en"}}]


class Eleven:
    """Hace de ElevenLabs Agents. Guarda lo que le llega y lo que tiene creado."""

    def __init__(self):
        self.vistas, self.manos, self.agentes = [], {}, {}
        self.sin_permiso = False
        self.voces_malas = set()         # modelos de voz que esta cuenta no admite
        self.sin_ajustes = False         # rechaza los ajustes finos (turnos, ritmo)
        self.sin_sistema = False         # rechaza las herramientas del sistema (callar, colgar)
        self.sin_viva = False            # rechaza el modo expresivo
        self.sin_voz = {}                # voz -> codigo: las voces que esta cuenta no puede poner a un agente
        self.firmada = ""                # otra direccion firmada que la de costumbre
        self.conversaciones = {}         # id -> lo que ElevenLabs cuenta de ella
        yo = self

        class Atiende(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _sale(self, codigo, cuerpo):
                datos = json.dumps(cuerpo).encode()
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(datos)))
                self.end_headers()
                self.wfile.write(datos)

            def _atiende(self):
                trozos = urlsplit(self.path)
                largo = int(self.headers.get("Content-Length") or 0)
                cuerpo = json.loads(self.rfile.read(largo)) if largo else None
                ruta, consulta = trozos.path, parse_qs(trozos.query)
                yo.vistas.append({"metodo": self.command, "ruta": ruta, "consulta": consulta,
                                  "clave": self.headers.get("xi-api-key"), "cuerpo": cuerpo})
                if self.headers.get("xi-api-key") != BUENA:
                    return self._sale(401, {"detail": {"status": "invalid_api_key", "message": "Invalid API key"}})
                if ruta == "/v2/voices":
                    return self._sale(200, {"voices": VOCES, "has_more": False})
                if yo.sin_permiso:
                    return self._sale(401, {"detail": {"status": "missing_permissions", "message":
                                      "The API key you used is missing the permission convai_write to execute this operation."}})
                if ruta == "/v1/convai/tools" and self.command == "POST":
                    nueva = f"tool_{len(yo.manos) + 1}"
                    yo.manos[nueva] = cuerpo["tool_config"]
                    return self._sale(200, {"id": nueva, "tool_config": cuerpo["tool_config"]})
                if ruta.startswith("/v1/convai/tools/") and self.command == "PATCH":
                    cual = ruta.rsplit("/", 1)[1]
                    if cual not in yo.manos:
                        return self._sale(404, {"detail": {"status": "tool_not_found", "message": "Tool not found"}})
                    yo.manos[cual] = cuerpo["tool_config"]
                    return self._sale(200, {"id": cual, "tool_config": cuerpo["tool_config"]})
                crea = ruta == "/v1/convai/agents/create" and self.command == "POST"
                if crea or (ruta.startswith("/v1/convai/agents/") and self.command == "PATCH"):
                    ficha = cuerpo["conversation_config"]
                    if ficha["tts"]["voice_id"] in yo.sin_voz:
                        codigo = yo.sin_voz[ficha["tts"]["voice_id"]]
                        if codigo == 422:
                            return self._sale(422, {"detail": [{"loc": ["body", "conversation_config", "tts", "voice_id"],
                                                                "msg": "Voice is not available for this workspace",
                                                                "type": "value_error"}]})
                        return self._sale(codigo, {"detail": {"status": "voice_not_found",
                                                              "message": "A voice with that id was not found."}})
                    if ficha["tts"]["model_id"] in yo.voces_malas:
                        return self._sale(422, {"detail": [{"loc": ["body", "conversation_config", "tts", "model_id"],
                                                            "msg": "Model not available for this agent", "type": "value_error"}]})
                    if yo.sin_ajustes and "turn" in ficha:
                        return self._sale(422, {"detail": [{"loc": ["body", "conversation_config", "turn", "turn_timeout"],
                                                            "msg": "Input should be less than or equal to 20", "type": "less_than_equal"}]})
                    if yo.sin_viva and "expressive_mode" in ficha["tts"]:
                        return self._sale(422, {"detail": [{"loc": ["body", "conversation_config", "tts", "expressive_mode"],
                                                            "msg": "Expressive mode is not available on your plan",
                                                            "type": "value_error"}]})
                    if yo.sin_sistema and "built_in_tools" in ficha["agent"]["prompt"]:
                        return self._sale(422, {"detail": [{"loc": ["body", "conversation_config", "agent", "prompt",
                                                                    "built_in_tools", "skip_turn"],
                                                            "msg": "Extra inputs are not permitted", "type": "extra_forbidden"}]})
                    if any(t not in yo.manos for t in ficha["agent"]["prompt"]["tool_ids"]):
                        return self._sale(400, {"detail": {"status": "tool_not_found", "message": "Unknown tool id"}})
                    if crea:
                        cual = f"agent_{len(yo.agentes) + 1}"
                    else:
                        cual = ruta.rsplit("/", 1)[1]
                        if cual not in yo.agentes:
                            return self._sale(404, {"detail": {"status": "agent_not_found", "message": "Agent not found"}})
                    yo.agentes[cual] = cuerpo
                    return self._sale(200, {"agent_id": cual})
                if ruta.startswith("/v1/convai/conversations/") and self.command == "GET":
                    cual = ruta.rsplit("/", 1)[1]
                    if cual not in yo.conversaciones:
                        return self._sale(404, {"detail": {"status": "not_found", "message": "Conversation not found"}})
                    return self._sale(200, yo.conversaciones[cual])
                if ruta == "/v1/convai/conversation/token" and self.command == "GET":
                    cual = (consulta.get("agent_id") or [""])[0]
                    if cual not in yo.agentes:
                        return self._sale(404, {"detail": {"status": "agent_not_found", "message": "Agent not found"}})
                    return self._sale(200, {"token": "pase-" + cual, "conversation_id": "conv_1"})
                if ruta == "/v1/convai/conversation/get-signed-url" and self.command == "GET":
                    cual = (consulta.get("agent_id") or [""])[0]
                    if cual not in yo.agentes:
                        return self._sale(404, {"detail": {"status": "agent_not_found", "message": "Agent not found"}})
                    return self._sale(200, {"signed_url": yo.firmada or
                                            f"wss://api.elevenlabs.io/v1/convai/conversation?agent_id={cual}&conversation_signature=cvtkn_1"})
                self._sale(404, {"detail": "Not Found"})

            do_GET = do_POST = do_PATCH = _atiende

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Atiende)
        threading.Thread(target=self.http.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.http.server_port}"

    def cierra(self):
        self.http.shutdown()
        self.http.server_close()

    def hechas(self, metodo=None, empieza="/v1/convai"):
        return [(v["metodo"], v["ruta"]) for v in self.vistas
                if v["ruta"].startswith(empieza) and (metodo is None or v["metodo"] == metodo)]


def con_eleven(caso, clave=True, casa=False):
    """`casa`: con la voz de la casa, como en la LIV de verdad. Sin ella, la de la cuenta."""
    eleven = Eleven()
    caso.addCleanup(eleven.cierra)
    if not casa:
        parche = mock.patch.dict(vozpro.CASA, clear=True)
        parche.start()
        caso.addCleanup(parche.stop)
    for parche in (mock.patch.object(vozpro, "BASE", eleven.base),
                   mock.patch.dict(vozpro.ESTADO, {"porque": "", "fallos": 0, "sin_tono": ""}),
                   mock.patch.dict(os.environ, {"NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"}),
                   mock.patch.dict(fluida.PENDIENTES, clear=True)):
        parche.start()
        caso.addCleanup(parche.stop)
    if clave:
        lugar.CLAVE_VOZ.write_text(BUENA, encoding="utf-8")
        lugar.ajusta(voz_pro={"voz": "v-valeria", "nombre": "Valeria", "modelo": "eleven_v4_turbo"})
    return eleven


HECHAS = []
SUMA = caja.Herramienta(
    "sumar", "Suma dos números.", {"a": {"type": "integer", "description": "El primero."}, "b": {"type": "integer"}},
    lambda args: str(int(args["a"]) + int(args["b"])), lambda args: "sumar", obligado=("a", "b"))
BORRA = caja.Herramienta(
    "ejecutar", "Ejecuta una orden.", {"orden": {"type": "string", "description": "La orden."}},
    lambda args: HECHAS.append(args["orden"]) or "hecho", lambda args: "ejecutar · " + args.get("orden", ""),
    obligado=("orden",), permiso=True)
ROTA = caja.Herramienta(
    "rota", "Falla siempre.", {}, lambda args: (_ for _ in ()).throw(Fallo("No se puede.", "NO", 409)), lambda args: "rota")
RARA = caja.Herramienta(
    "rara", "Un esquema que ElevenLabs no admite.", {}, lambda args: "", lambda args: "rara",
    crudo={"name": "rara", "description": "Rara.",
           "input_schema": {"type": "object", "properties": {"x": {"anyOf": [{"type": "string"}, {"type": "null"}]}}}})


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        HECHAS.clear()
        fluida.ULTIMO.update(cuando=0.0, hablado=[])
        fluida.CONTADAS.clear()
        self.eleven = con_eleven(self)
        self.agente = agente.Agente(catalogo=(SUMA, BORRA, ROTA))


KATE = "EYBbN7OENxAX5QX56IiW"
CON_KATE = {"voz": KATE, "nombre": "Kate", "modelo": "eleven_v4_turbo", "casa": KATE,
            "reserva": {"voz": "v-valeria", "nombre": "Valeria"}}


class CasaTests(unittest.TestCase):
    """La voz de la casa en la conversacion fluida: el agente habla con ella, y si la cuenta
    no puede ponersela a un agente, sigue con la de reserva en vez de quedarse sin conversar."""

    def setUp(self):
        casa_de_prueba(self)
        HECHAS.clear()
        fluida.ULTIMO.update(cuando=0.0, hablado=[])
        fluida.CONTADAS.clear()
        self.eleven = con_eleven(self, clave=False, casa=True)
        lugar.CLAVE_VOZ.write_text(BUENA, encoding="utf-8")
        lugar.ajusta(voz_pro=dict(CON_KATE))
        self.agente = agente.Agente(catalogo=(SUMA,))

    def voz_del_agente(self):
        return list(self.eleven.agentes.values())[-1]["conversation_config"]["tts"]["voice_id"]

    def test_the_agent_speaks_with_the_house_voice(self):
        dado = fluida.pase(self.agente)
        self.assertEqual(dado["pase"], "pase-agent_1")
        self.assertNotIn("voz_cambio", dado)
        self.assertEqual(self.voz_del_agente(), KATE)
        self.assertEqual(vozpro.estado()["casa"]["fuera"], "")

    def test_an_agent_from_before_gets_the_house_voice_in_place(self):
        lugar.ajusta(voz_pro={"voz": "v-valeria", "nombre": "Valeria", "modelo": "eleven_v4_turbo"})
        fluida.pase(self.agente)                       # el agente de antes, con la voz de antes
        self.assertEqual(self.voz_del_agente(), "v-valeria")
        self.assertTrue(vozpro.asienta())              # LIV se pone al dia: la voz de la casa
        manos = len(self.eleven.manos)
        self.assertEqual(fluida.pase(self.agente)["pase"], "pase-agent_1")
        self.assertEqual((len(self.eleven.agentes), len(self.eleven.manos)), (1, manos), "el mismo agente")
        self.assertEqual(self.voz_del_agente(), KATE)

    def test_if_the_account_cannot_give_it_to_an_agent_the_reserve_takes_over(self):
        for codigo in (422, 404, 400, 403):
            with self.subTest(codigo=codigo):
                self.eleven.agentes.clear()
                self.eleven.sin_voz = {KATE: codigo}
                lugar.ajusta(fluida={}, voz_pro=dict(CON_KATE))
                dado = fluida.pase(self.agente)
                self.assertEqual((dado["pase"], dado["voz_cambio"]), ("pase-agent_1", True), "se puede conversar")
                self.assertEqual(self.voz_del_agente(), "v-valeria")
                ahora = vozpro.estado()
                self.assertEqual((ahora["voz"], ahora["nombre"], ahora["casa"]["puesta"]), ("v-valeria", "Valeria", False))
                self.assertTrue(ahora["casa"]["fuera"], "queda dicho por que")
        # Y la vez siguiente va derecha con la de reserva: no se vuelve a intentar con la de la casa.
        antes = len(self.eleven.vistas)
        otra = fluida.pase(self.agente)
        self.assertNotIn("voz_cambio", otra)
        self.assertEqual([(v["metodo"], v["ruta"]) for v in self.eleven.vistas[antes:]],
                         [("GET", "/v1/convai/conversation/token")])

    def test_an_agent_from_before_is_kept_and_only_its_voice_stays(self):
        lugar.ajusta(voz_pro={"voz": "v-valeria", "nombre": "Valeria", "modelo": "eleven_v4_turbo"})
        fluida.pase(self.agente)
        self.assertTrue(vozpro.asienta())
        self.eleven.sin_voz = {KATE: 422}
        manos = len(self.eleven.manos)
        dado = fluida.pase(self.agente)
        self.assertEqual((dado["pase"], dado["voz_cambio"]), ("pase-agent_1", True))
        self.assertEqual((len(self.eleven.agentes), len(self.eleven.manos)), (1, manos),
                         "ni otro agente ni otras herramientas")
        self.assertEqual(self.voz_del_agente(), "v-valeria")
        self.assertIn("Voice is not available for this workspace", vozpro.estado()["casa"]["fuera"])

    def test_a_voice_chosen_by_hand_is_not_swapped_in_an_agent(self):
        lugar.ajusta(voz_pro={"voz": KATE, "nombre": "Kate", "modelo": "eleven_v4_turbo", "mano": True})
        self.eleven.sin_voz = {KATE: 422}
        with self.assertRaises(Fallo) as mal:
            fluida.pase(self.agente)
        self.assertEqual(mal.exception.code, "VOZ_RECHAZA")
        self.assertEqual(vozpro.estado()["voz"], KATE)
        self.assertEqual(self.eleven.agentes, {})

    def test_when_the_reserve_is_rejected_too_it_was_not_the_voice(self):
        self.eleven.sin_voz = {KATE: 422, "v-valeria": 422}
        with self.assertRaises(Fallo) as mal:
            fluida.pase(self.agente)
        self.assertEqual(mal.exception.code, "VOZ_RECHAZA")
        self.assertEqual(lugar.ajustes()["voz_pro"], CON_KATE)
        self.assertEqual(vozpro.estado()["casa"]["fuera"], "")

    def test_tools_deleted_in_the_dashboard_do_not_blame_the_voice(self):
        fluida.pase(self.agente)
        self.eleven.manos.clear()
        memoria.recuerda("Algo nuevo.")               # obliga a poner el agente al día: ahí se nota que faltan
        dado = fluida.pase(self.agente)
        self.assertNotIn("voz_cambio", dado)
        self.assertEqual(self.voz_del_agente(), KATE)
        self.assertEqual(lugar.ajustes()["voz_pro"], CON_KATE)

    def test_a_failure_that_is_not_about_the_voice_keeps_it(self):
        self.eleven.sin_permiso = True
        with self.assertRaises(Fallo) as mal:
            fluida.pase(self.agente)
        self.assertEqual(mal.exception.code, "CLAVE_VOZ_PERMISO")
        self.assertEqual((vozpro.estado()["voz"], vozpro.estado()["casa"]["fuera"]), (KATE, ""))


class PrepararTests(Caso):
    def test_the_first_time_it_creates_one_client_tool_per_hand_and_a_private_spanish_agent(self):
        memoria.recuerda("Se llama Alberto y es ingeniero de climatización.")
        dado = fluida.pase(self.agente)
        self.assertEqual(dado["pase"], "pase-agent_1")
        self.assertEqual(dado["manos"], ["sumar", "ejecutar", "rota", "fecha_y_hora"])
        self.assertEqual(dado["fuera"], [])
        self.assertRegex(dado["nota"], r"^\[\w+ \d+ de \w+ de \d{4}, \d\d:\d\d\]")
        # Las herramientas: del lado del cliente, esperando respuesta, con su esquema.
        suma = self.eleven.manos["tool_1"]
        self.assertEqual((suma["type"], suma["name"], suma["expects_response"]), ("client", "sumar", True))
        self.assertEqual(suma["parameters"], {"type": "object", "required": ["a", "b"], "properties": {
            "a": {"type": "integer", "description": "El primero."},
            "b": {"type": "integer", "description": "b"}}})        # sin descripción propia, se le pone una
        self.assertNotIn("parameters", self.eleven.manos["tool_3"])   # la que no pide nada, sin esquema
        # El agente: en español, con las herramientas en orden, y privado.
        ficha = self.eleven.agentes["agent_1"]
        charla = ficha["conversation_config"]
        self.assertEqual(ficha["name"], "LIV")
        self.assertEqual(charla["agent"]["language"], "es")
        self.assertEqual(charla["agent"]["prompt"]["llm"], "claude-haiku-5-5")
        self.assertEqual(charla["agent"]["prompt"]["tool_ids"], ["tool_1", "tool_2", "tool_3", "tool_4"])
        # La voz, en modo expresivo (por la API viene apagado) y a su paso: asi habla de partida.
        self.assertEqual(charla["tts"], {"voice_id": "v-valeria", "model_id": "eleven_v4_turbo", "speed": 1.0,
                                         "expressive_mode": True,
                                         "suggested_audio_tags": [{"tag": marca, "description": para}
                                                                  for marca, para in habla.MARCAS]})
        self.assertIn("interruption", charla["conversation"]["client_events"])
        # Lo que ElevenLabs cree oir: con eso la ventana le baja la voz cuando se le habla encima.
        self.assertIn("vad_score", charla["conversation"]["client_events"])
        self.assertIn("client_tool_call", charla["conversation"]["client_events"])
        self.assertTrue(ficha["platform_settings"]["auth"]["enable_auth"])
        # Lo que LIV es y lo que sabe de la persona va en sus instrucciones.
        dicho = charla["agent"]["prompt"]["prompt"]
        self.assertIn("Eres Liv", dicho)
        self.assertIn("ingeniero de climatización", dicho)
        self.assertIn("Si te interrumpe", dicho)

    def test_the_key_travels_in_the_header_and_never_reaches_the_window(self):
        dado = fluida.pase(self.agente)
        self.assertTrue(all(v["clave"] == BUENA for v in self.eleven.vistas))
        self.assertNotIn(BUENA, json.dumps(dado))
        self.assertNotIn(BUENA, json.dumps(fluida.estado()))
        self.assertNotIn(BUENA, lugar.AJUSTES.read_text(encoding="utf-8"))

    def test_the_second_time_nothing_is_created_again_only_the_pass_is_asked(self):
        fluida.pase(self.agente)
        antes = len(self.eleven.vistas)
        self.assertEqual(fluida.pase(self.agente)["pase"], "pase-agent_1")
        self.assertEqual(self.eleven.hechas()[antes:], [("GET", "/v1/convai/conversation/token")])
        self.assertEqual((len(self.eleven.manos), len(self.eleven.agentes)), (4, 1))

    def test_what_liv_learns_reaches_the_agent_without_touching_its_tools(self):
        fluida.pase(self.agente)
        antes = len(self.eleven.vistas)
        memoria.recuerda("Prefiere que le hablen de tú.")
        fluida.pase(self.agente)
        self.assertEqual(self.eleven.hechas()[antes:], [("PATCH", "/v1/convai/agents/agent_1"),
                                                        ("GET", "/v1/convai/conversation/token")])
        self.assertIn("Prefiere que le hablen de tú", self.eleven.agentes["agent_1"]["conversation_config"]["agent"]["prompt"]["prompt"])

    def test_when_the_direct_connection_does_not_get_through_it_gives_the_other_way_in(self):
        fluida.pase(self.agente)
        antes = len(self.eleven.vistas)
        dado = fluida.pase(self.agente, "websocket")
        self.assertNotIn("pase", dado)
        self.assertTrue(dado["firmada"].startswith("wss://api.elevenlabs.io/v1/convai/conversation?agent_id=agent_1"))
        self.assertEqual(dado["manos"], ["sumar", "ejecutar", "rota", "fecha_y_hora"])
        self.assertEqual(self.eleven.hechas()[antes:], [("GET", "/v1/convai/conversation/get-signed-url")])
        self.assertNotIn(BUENA, json.dumps(dado))

    def test_an_address_that_is_not_elevenlabs_is_never_handed_to_the_window(self):
        for mala in ("wss://otro.sitio.example/conversation", "https://api.elevenlabs.io/x", "wss://elevenlabs.io.malo.example/x", ""):
            self.eleven.firmada = mala or "x"
            with self.assertRaises(Fallo, msg=mala):
                fluida.pase(self.agente, "websocket")

    def test_she_starts_out_talking_like_a_person_and_is_told_how(self):
        fluida.pase(self.agente)
        ficha = self.eleven.agentes["agent_1"]["conversation_config"]
        dicho = ficha["agent"]["prompt"]["prompt"]
        self.assertTrue(ficha["tts"]["expressive_mode"])
        self.assertNotIn("stability", ficha["tts"])
        self.assertEqual(dicho.count("CÓMO SUENAS"), 1)
        self.assertIn("[chuckles] una risa corta", dicho)
        self.assertIn("Mm… a ver", dicho)
        self.assertIn("tampoco voz de sueño", dicho)
        self.assertLess(dicho.index("CUÁNTO HABLAS"), dicho.index("CÓMO SUENAS"))
        self.assertEqual((lugar.ajustes()["fluida"]["viva"], lugar.ajustes()["fluida"]["expresiva"]), (True, True))
        self.assertEqual(self.eleven.hechas("PATCH"), [], "a la primera")
        # Solo se le proponen esas: nada de susurros ni suspiros, que la dejan con voz de sueno.
        self.assertIn("No uses otras", dicho)

    def test_if_the_account_refuses_the_expressive_mode_she_keeps_the_same_voice_and_everything_else(self):
        self.eleven.sin_viva = True
        fluida.pase(self.agente)
        ficha = self.eleven.agentes["agent_1"]["conversation_config"]
        self.assertEqual(ficha["tts"], {"voice_id": "v-valeria", "model_id": "eleven_v4_turbo", "speed": 1.0})
        self.assertIn("built_in_tools", ficha["agent"]["prompt"])
        self.assertIn("turn", ficha)
        # Sin una voz que las interprete no se le habla de indicaciones: las diria en alto.
        dicho = ficha["agent"]["prompt"]["prompt"]
        self.assertNotIn("[chuckles]", dicho)
        self.assertIn("sin signos de exclamación", dicho)          # pero tranquila, si
        self.assertEqual(lugar.ajustes()["fluida"]["viva"], False)
        # Queda aprendido: la siguiente vez va directa, sin volver a pedirlo.
        antes = len(self.eleven.vistas)
        memoria.recuerda("Otra cosa.")
        fluida.pase(self.agente)
        self.assertEqual(self.eleven.hechas()[antes:], [("PATCH", "/v1/convai/agents/agent_1"),
                                                        ("GET", "/v1/convai/conversation/token")])
        # Al elegir otra vez como habla se prueba de nuevo, por si la cuenta ya lo admite.
        self.eleven.sin_viva = False
        fluida.reintenta()
        fluida.pase(self.agente)
        self.assertTrue(self.eleven.agentes["agent_1"]["conversation_config"]["tts"]["expressive_mode"])
        self.assertEqual(lugar.ajustes()["fluida"]["viva"], True)

    def test_a_voice_that_would_read_the_directions_aloud_never_gets_the_expressive_mode(self):
        self.eleven.voces_malas = {"eleven_v4_turbo", "eleven_v3_conversational"}
        fluida.pase(self.agente)
        ficha = self.eleven.agentes["agent_1"]["conversation_config"]
        self.assertEqual(ficha["tts"]["model_id"], "eleven_flash_v2_5")
        self.assertNotIn("expressive_mode", ficha["tts"])
        self.assertNotIn("[chuckles]", ficha["agent"]["prompt"]["prompt"])
        self.assertNotIn("viva", lugar.ajustes()["fluida"], "no se ha podido probar: no hay nada aprendido")

    def test_a_calm_tone_holds_the_agent_voice_and_tells_the_one_who_writes(self):
        vozpro.entona("")
        fluida.pase(self.agente)
        ficha = self.eleven.agentes["agent_1"]["conversation_config"]
        self.assertEqual(ficha["tts"], {"voice_id": "v-valeria", "model_id": "eleven_v4_turbo", "speed": 1.15})
        self.assertNotIn("CÓMO SUENAS", ficha["agent"]["prompt"]["prompt"])
        vozpro.entona("tranquila")
        fluida.pase(self.agente)                     # cambia la ficha: se pone al dia sola
        ficha = self.eleven.agentes["agent_1"]["conversation_config"]
        self.assertEqual(ficha["tts"]["stability"], 0.6)
        self.assertNotIn("expressive_mode", ficha["tts"])
        self.assertIn("CÓMO SUENAS", ficha["agent"]["prompt"]["prompt"])
        self.assertIn("sin signos de exclamación", ficha["agent"]["prompt"]["prompt"])
        self.assertNotIn("[chuckles]", ficha["agent"]["prompt"]["prompt"])
        self.assertNotIn("viva", lugar.ajustes()["fluida"], "con otro tono no se pide: no se aprende nada")
        self.assertEqual(lugar.ajustes()["fluida"]["expresiva"], False)
        # Lo que la cuenta admite no se olvida por cambiar de tono: al volver a «natural», vuelve.
        vozpro.entona("natural")
        fluida.pase(self.agente)
        self.assertTrue(self.eleven.agentes["agent_1"]["conversation_config"]["tts"]["expressive_mode"])
        vozpro.entona("suave")
        fluida.pase(self.agente)
        guardado = lugar.ajustes()["fluida"]
        self.assertEqual((guardado["viva"], guardado["expresiva"]), (True, False))
        fluida.apunta({"via": "directa"})
        self.assertIs(registro.ultimos()[-1]["viva"], False, "apunta como hablaba, no lo que la cuenta admite")
        # En la conversacion fluida no va la indicacion entre corchetes: ahi solo tine unas palabras.
        self.assertNotIn("[calm]", ficha["agent"]["prompt"]["prompt"])

    def test_the_pace_follows_the_slider_within_what_an_agent_voice_allows(self):
        lugar.ajusta(velocidad=1.6)
        fluida.pase(self.agente)
        self.assertEqual(self.eleven.agentes["agent_1"]["conversation_config"]["tts"]["speed"], 1.2)

    def test_the_chosen_model_is_the_one_that_thinks(self):
        fluida.elige("claude-sonnet-5-5")
        fluida.pase(self.agente)
        self.assertEqual(self.eleven.agentes["agent_1"]["conversation_config"]["agent"]["prompt"]["llm"], "claude-sonnet-5-5")
        with self.assertRaises(Fallo):
            fluida.elige("gpt-4o")

    def test_a_tool_whose_shape_elevenlabs_cannot_take_is_left_out_and_said(self):
        dado = fluida.pase(agente.Agente(catalogo=(SUMA, RARA)))
        self.assertEqual((dado["manos"], dado["fuera"]), (["sumar", "fecha_y_hora"], ["rara"]))
        self.assertEqual([m["name"] for m in self.eleven.manos.values()], ["sumar", "fecha_y_hora"])

    def test_without_a_voice_chosen_it_takes_the_best_spanish_one_of_the_account(self):
        lugar.ajusta(voz_pro={})
        fluida.pase(self.agente)
        self.assertEqual(self.eleven.agentes["agent_1"]["conversation_config"]["tts"]["voice_id"], "v-valeria")


class CuandoFallaTests(Caso):
    def test_without_a_key_it_says_where_to_put_it(self):
        lugar.CLAVE_VOZ.unlink()
        with self.assertRaises(Fallo) as visto:
            fluida.pase(self.agente)
        self.assertEqual(visto.exception.code, "FLUIDA_SIN_CLAVE")
        self.assertEqual(self.eleven.vistas, [])

    def test_a_key_without_permission_for_agents_is_explained_and_nothing_is_half_saved(self):
        self.eleven.sin_permiso = True
        with self.assertRaises(Fallo) as visto:
            fluida.pase(self.agente)
        self.assertEqual(visto.exception.code, "CLAVE_VOZ_PERMISO")
        self.assertIn("ElevenAgents", str(visto.exception))
        self.assertIn("convai_write", str(visto.exception))
        self.assertFalse(fluida.estado()["lista"])
        # Con el permiso dado, la misma petición funciona sin más.
        self.eleven.sin_permiso = False
        self.assertEqual(fluida.pase(self.agente)["pase"], "pase-agent_1")

    def test_a_voice_model_the_account_lacks_is_skipped_and_the_working_one_is_remembered(self):
        self.eleven.voces_malas = {"eleven_v4_turbo", "eleven_v3_conversational"}
        fluida.pase(self.agente)
        self.assertEqual(self.eleven.agentes["agent_1"]["conversation_config"]["tts"]["model_id"], "eleven_flash_v2_5")
        antes = len(self.eleven.vistas)
        memoria.recuerda("Otra cosa.")
        fluida.pase(self.agente)                      # la segunda vez va directa a la que funcionó
        self.assertEqual(self.eleven.hechas()[antes:], [("PATCH", "/v1/convai/agents/agent_1"),
                                                        ("GET", "/v1/convai/conversation/token")])

    def test_if_the_fine_settings_are_refused_it_still_works_with_the_essentials(self):
        self.eleven.sin_ajustes = True
        fluida.pase(self.agente)
        ficha = self.eleven.agentes["agent_1"]["conversation_config"]
        self.assertNotIn("turn", ficha)
        self.assertNotIn("vad_score", ficha["conversation"]["client_events"])
        self.assertIn("interruption", ficha["conversation"]["client_events"])
        self.assertEqual(ficha["agent"]["language"], "es")
        self.assertEqual(len(ficha["agent"]["prompt"]["tool_ids"]), 4)

    def test_she_can_stay_quiet_and_hang_up_and_is_told_when(self):
        fluida.pase(self.agente)
        cabeza = self.eleven.agentes["agent_1"]["conversation_config"]["agent"]["prompt"]
        # Como lo pide la referencia de ElevenLabs: nombre, tipo del sistema y cuando usarla.
        self.assertEqual(cabeza["built_in_tools"], {
            "skip_turn": {"name": "skip_turn", "description": fluida.DEL_SISTEMA["skip_turn"],
                          "params": {"system_tool_type": "skip_turn"}},
            "end_call": {"name": "end_call", "description": fluida.DEL_SISTEMA["end_call"],
                         "params": {"system_tool_type": "end_call"}}})
        self.assertIn("CUÁNDO CALLAS Y CUÁNDO CUELGAS", cabeza["prompt"])
        self.assertIn("no la llames ni le preguntes si sigue ahí", cabeza["prompt"])
        # Colgar, solo cuando la persona se despide: no por su cuenta al acabar una orden.
        self.assertIn("solo cuando la persona se despide", cabeza["built_in_tools"]["end_call"]["description"])
        self.assertEqual(lugar.ajustes()["fluida"]["calla"], True)

    def test_if_the_account_refuses_those_two_tools_she_keeps_everything_else(self):
        self.eleven.sin_sistema = True
        lugar.ajusta(velocidad=1.15)
        fluida.pase(self.agente)
        ficha = self.eleven.agentes["agent_1"]["conversation_config"]
        self.assertNotIn("built_in_tools", ficha["agent"]["prompt"])
        # Sin las herramientas no se le habla de ellas: no puede usar lo que no tiene.
        self.assertNotIn("skip_turn", ficha["agent"]["prompt"]["prompt"])
        self.assertNotIn("end_call", ficha["agent"]["prompt"]["prompt"])
        # Y los ajustes finos siguen: cuelga sola tras el silencio, con su ritmo.
        self.assertEqual(ficha["turn"]["silence_end_call_timeout"], fluida.CALLADA)
        self.assertEqual(ficha["tts"]["speed"], 1.15)
        self.assertTrue(ficha["tts"]["expressive_mode"], "rechazar las herramientas no le quita el modo expresivo")
        self.assertEqual((lugar.ajustes()["fluida"]["calla"], lugar.ajustes()["fluida"]["viva"]), (False, True))
        # Queda aprendido: la siguiente vez no vuelve a intentarlo.
        antes = len(self.eleven.vistas)
        memoria.recuerda("Otra cosa.")
        fluida.pase(self.agente)
        self.assertEqual(self.eleven.hechas()[antes:], [("PATCH", "/v1/convai/agents/agent_1"),
                                                        ("GET", "/v1/convai/conversation/token")])

    def test_an_agent_made_before_she_could_stay_quiet_gets_it_in_one_step(self):
        fluida.pase(self.agente)
        guardado = dict(lugar.ajustes()["fluida"])
        del guardado["calla"]                         # como lo dejaba una version anterior
        guardado["agente_huella"] = "otra"
        lugar.ajusta(fluida=guardado)
        antes = len(self.eleven.vistas)
        fluida.pase(self.agente)
        self.assertEqual(self.eleven.hechas()[antes:], [("PATCH", "/v1/convai/agents/agent_1"),
                                                        ("GET", "/v1/convai/conversation/token")])
        self.assertIn("built_in_tools", self.eleven.agentes["agent_1"]["conversation_config"]["agent"]["prompt"])
        # Y si la cuenta no las admite, se queda como estaba, con sus ajustes finos.
        lugar.ajusta(fluida=guardado)
        self.eleven.sin_sistema = True
        antes = len(self.eleven.vistas)
        fluida.pase(self.agente)
        # Con ellas (con el modo expresivo y sin el), y a la tercera sin ellas.
        self.assertEqual(self.eleven.hechas()[antes:], [("PATCH", "/v1/convai/agents/agent_1"),
                                                        ("PATCH", "/v1/convai/agents/agent_1"),
                                                        ("PATCH", "/v1/convai/agents/agent_1"),
                                                        ("GET", "/v1/convai/conversation/token")])
        ficha = self.eleven.agentes["agent_1"]["conversation_config"]
        self.assertNotIn("built_in_tools", ficha["agent"]["prompt"])
        self.assertIn("turn", ficha)

    def test_without_the_fine_settings_there_are_no_system_tools_either(self):
        self.eleven.sin_ajustes = True
        fluida.pase(self.agente)
        ficha = self.eleven.agentes["agent_1"]["conversation_config"]
        self.assertNotIn("turn", ficha)
        self.assertNotIn("built_in_tools", ficha["agent"]["prompt"])
        self.assertEqual((lugar.ajustes()["fluida"]["entera"], lugar.ajustes()["fluida"]["calla"]), (False, False))

    def test_she_is_told_to_say_little_for_orders_and_talk_normally_in_conversation(self):
        fluida.pase(self.agente)
        dicho = self.eleven.agentes["agent_1"]["conversation_config"]["agent"]["prompt"]["prompt"]
        self.assertEqual(dicho.count("CUÁNTO HABLAS"), 1)
        self.assertLess(dicho.index("CÓMO HABLAS"), dicho.index("CUÁNTO HABLAS"))
        self.assertLess(dicho.index("CUÁNTO HABLAS"), dicho.index("CÓMO ACTÚAS"))
        self.assertIn("confírmalo con lo mínimo", dicho)
        self.assertIn("no lo leas entero: di cuántos son y lo que más importa", dicho)

    def test_a_conversation_reopened_soon_picks_up_the_thread(self):
        self.assertNotIn("Persona:", fluida.pase(self.agente)["nota"])          # la primera: nada que retomar
        fluida.dicho("apunta una   reunión con Luis mañana a las diez", "Apuntada.")
        fluida.dicho("", "Te aviso media hora antes.")
        fluida.dicho(None, None)                                                # nada dicho: no cuenta
        fluida.dicho("", "[chuckles]")                                          # solo una indicacion: tampoco
        nota = fluida.pase(self.agente)["nota"]
        self.assertRegex(nota, r"^\[\w+ \d+ de \w+ de \d{4}, \d\d:\d\d\]")
        self.assertIn("Persona: apunta una reunión con Luis mañana a las diez\nTú: Apuntada.\nTú: Te aviso media hora antes.\n",
                      nota)
        self.assertIn("no lo repitas ni lo resumas", nota)
        self.assertTrue(nota.endswith(" Empieza la conversación."))
        # Solo lo ultimo, y recortado: es contexto, no la conversacion entera.
        for n in range(20):
            fluida.dicho(f"pregunta {n} " + "x" * 400, f"respuesta {n}")
        nota = fluida.pase(self.agente)["nota"]
        self.assertEqual(nota.count("Persona: "), fluida.HILO)
        self.assertIn("respuesta 19", nota)
        self.assertNotIn("respuesta 13", nota)
        self.assertNotIn("x" * 301, nota)

    def test_after_a_while_it_is_a_new_conversation(self):
        fluida.dicho("apunta una reunión", "Apuntada.")
        fluida.ULTIMO["cuando"] -= fluida.RETOMA + 1
        self.assertNotIn("Persona:", fluida.pase(self.agente)["nota"])

    def test_when_nothing_is_accepted_the_reason_elevenlabs_gave_is_shown(self):
        self.eleven.voces_malas = set(fluida.VOCES)
        with self.assertRaises(Fallo) as visto:
            fluida.pase(self.agente)
        self.assertIn("Model not available for this agent", str(visto.exception))
        self.assertIn("tts.model_id", str(visto.exception))

    def test_an_agent_deleted_in_the_dashboard_is_made_again(self):
        fluida.pase(self.agente)
        self.eleven.agentes.clear()
        self.assertEqual(fluida.pase(self.agente)["pase"], "pase-agent_1")
        self.assertEqual(len(self.eleven.agentes), 1)

    def test_tools_deleted_in_the_dashboard_are_made_again(self):
        fluida.pase(self.agente)
        self.eleven.manos.clear()
        memoria.recuerda("Algo nuevo.")               # obliga a poner el agente al día: ahí se nota que faltan
        dado = fluida.pase(self.agente)
        self.assertEqual(dado["manos"], ["sumar", "ejecutar", "rota", "fecha_y_hora"])
        self.assertEqual(sorted(m["name"] for m in self.eleven.manos.values()), ["ejecutar", "fecha_y_hora", "rota", "sumar"])

    def test_a_changed_tool_is_updated_in_place_not_duplicated(self):
        fluida.pase(self.agente)
        otra = caja.Herramienta("sumar", "Suma dos números enteros y dice el total.", SUMA.pide, SUMA.hace, SUMA.ve,
                                obligado=("a", "b"))
        fluida.pase(agente.Agente(catalogo=(otra, BORRA, ROTA)))
        self.assertEqual(len(self.eleven.manos), 4)
        self.assertIn("dice el total", self.eleven.manos["tool_1"]["description"])


class ManosTests(Caso):
    def test_it_does_what_the_agent_asks_and_tells_it_the_result(self):
        self.assertEqual(fluida.usa(self.agente, "sumar", {"a": 2, "b": 3}),
                         {"ok": True, "ve": "sumar", "dice": "5", "sale": False})

    def test_the_time_is_asked_to_the_pc_not_guessed_from_when_the_conversation_began(self):
        dicho = fluida.usa(self.agente, "fecha_y_hora", {})
        self.assertTrue(dicho["ok"])
        self.assertRegex(dicho["dice"], r"^\w+ \d+ de \w+ de \d{4}, \d\d:\d\d$")
        self.assertIn("fecha_y_hora", fluida.instrucciones())

    def test_a_failure_is_told_not_hidden(self):
        hecho = fluida.usa(self.agente, "rota", {})
        self.assertEqual((hecho["ok"], hecho["dice"]), (False, "No se puede."))
        self.assertFalse(fluida.usa(self.agente, "sumar", {"a": "x", "b": 1})["ok"])
        self.assertFalse(fluida.usa(self.agente, "volar", None)["ok"])

    def test_what_needs_permission_waits_for_a_click_with_the_exact_order_shown(self):
        pedido = fluida.usa(self.agente, "ejecutar", {"orden": "Remove-Item C:\\tmp\\x"})
        self.assertEqual(HECHAS, [], "se ejecutó sin permiso")
        self.assertEqual(pedido["detalle"], "Remove-Item C:\\tmp\\x")
        self.assertIn("NO ESTÁ HECHO", pedido["dice"])
        hecho = fluida.decide(pedido["permiso"], True)
        self.assertEqual(HECHAS, ["Remove-Item C:\\tmp\\x"])
        self.assertTrue(hecho["ok"] and hecho["hecho"])
        self.assertIn("ha aprobado", hecho["nota"])
        with self.assertRaises(Fallo):                 # un permiso vale una vez
            fluida.decide(pedido["permiso"], True)

    def test_saying_no_does_nothing_and_the_agent_is_told(self):
        pedido = fluida.usa(self.agente, "ejecutar", {"orden": "format C:"})
        dicho = fluida.decide(pedido["permiso"], False)
        self.assertEqual(HECHAS, [])
        self.assertFalse(dicho["hecho"])
        self.assertIn("ha dicho que NO", dicho["nota"])

    def test_errands_apart_need_livs_own_claude(self):
        de_verdad = agente.Agente()
        sin = fluida.manos(de_verdad)
        self.assertNotIn("encargar", sin)
        self.assertNotIn("encargos", sin)
        self.assertIn("hacer encargos aparte ni poner rutinas", fluida.instrucciones())
        with mock.patch.object(fluida, "_con_claude", return_value=True):
            con = fluida.manos(de_verdad)
            self.assertIn("encargar", con)
            self.assertIn("encargos", con)
            self.assertIn("encárgalo con `encargar`", fluida.instrucciones())
            self.assertEqual(fluida._config(con["encargar"])["name"], "encargar")

    def test_watching_a_folder_is_free_and_a_routine_needs_livs_own_claude(self):
        sin = fluida.manos(agente.Agente())
        self.assertIn("vigilar_carpeta", sin)
        self.assertIn("rutinas", sin)
        self.assertNotIn("rutina", sin)
        self.assertIn("ni poner rutinas", fluida.instrucciones())
        with mock.patch.object(fluida, "_con_claude", return_value=True):
            con = fluida.manos(agente.Agente())
            self.assertIn("rutina", con)
            self.assertIn("ponle una `rutina`", fluida.instrucciones())
            mala = fluida.usa(agente.Agente(), "rutina", {"que": "Dime el tiempo de hoy.", "hora": "luego", "titulo": "Parte"})
            self.assertEqual((mala["ok"], "permiso" in mala), (False, False), "lo imposible no se pide aprobar")
            self.assertIn("No entiendo esa hora", mala["dice"])
            self.assertEqual(fluida.PENDIENTES, {})
            buena = fluida.usa(agente.Agente(), "rutina", {"que": "Dime el tiempo de hoy.", "hora": "9:00", "titulo": "Parte"})
            self.assertIn("Cada vez que salte gasta créditos", buena["detalle"])

    def test_the_diary_can_be_searched_and_erasing_it_waits_for_a_click(self):
        con = fluida.manos(agente.Agente())                          # sin la clave de Claude: el diario es del PC
        self.assertIn("lo_hablado", con)
        self.assertIn("búscalo con `lo_hablado`", fluida.instrucciones())
        diario.apunta("la planta 2 va en fibra", "Apuntado.")
        hecho = fluida.usa(agente.Agente(), "lo_hablado", {"busca": "planta 2"})
        self.assertEqual((hecho["ok"], hecho["ve"], hecho["sale"]), (True, "lo hablado · planta 2", True))
        self.assertIn("la planta 2 va en fibra", hecho["dice"])
        pide = fluida.usa(agente.Agente(), "borrar_lo_hablado", {})
        self.assertTrue(pide["permiso"])
        self.assertIn("No se puede deshacer", pide["detalle"])
        self.assertEqual(len(diario._lineas()), 1, "sin el clic no se borra")

    def test_what_needs_slow_thinking_is_asked_to_livs_own_claude(self):
        de_verdad = agente.Agente(modelo="claude-sonnet-5-6")        # aunque el selector no esté en «Auto»
        self.assertNotIn("pensar_a_fondo", fluida.manos(de_verdad))
        self.assertNotIn("pensar_a_fondo", fluida.instrucciones())
        with mock.patch.object(fluida, "_con_claude", return_value=True):
            con = fluida.manos(de_verdad)
            self.assertIn("pensar_a_fondo", con)
            self.assertIn("consúltalo antes con `pensar_a_fondo`", fluida.instrucciones())
            self.assertEqual(fluida._config(con["pensar_a_fondo"])["parameters"]["required"], ["pregunta"])

    def test_the_weather_is_read_from_the_panel_without_the_name_of_the_city(self):
        # Aquí quien piensa es el modelo de ElevenLabs: le llegan los grados, no dónde vive la persona.
        from tests.test_tiempo import REAL
        de_verdad = agente.Agente()
        mano = fluida.manos(de_verdad)["tiempo_que_hace"]
        self.assertIn("No te dice el nombre de la ciudad", mano.para)
        self.assertEqual(fluida._config(mano)["name"], "tiempo_que_hace")
        self.assertIn("tiempo_que_hace", fluida.instrucciones())
        tiempo.pon("Villanueva del Trabuco", 37.03, -4.34)
        with mock.patch.object(tiempo, "pronostico", return_value=REAL):
            dicho = fluida.usa(de_verdad, "tiempo_que_hace", {})
        self.assertTrue(dicho["ok"])
        self.assertFalse(dicho["sale"])
        self.assertIn("8 grados, despejado", dicho["dice"])
        self.assertNotIn("Trabuco", json.dumps(dicho, ensure_ascii=False))
        self.assertNotIn("37.03", json.dumps(dicho))
        # Sin ciudad puesta, lo dice; no se pide nada (cualquier salida a internet haría fallar la prueba).
        tiempo.quita()
        self.assertIn("No hay ninguna ciudad puesta", fluida.usa(de_verdad, "tiempo_que_hace", {})["dice"])
        # Y la herramienta de serie, la de Claude, sigue nombrándola: el cambio es solo aquí.
        self.assertTrue(caja.por_nombre()["tiempo_que_hace"].sale)

    def test_screen_and_internet_only_exist_with_the_claude_key_and_ask_livs_own_claude(self):
        de_verdad = agente.Agente()
        self.assertNotIn("ver_pantalla", fluida.manos(de_verdad))
        self.assertNotIn("buscar_en_internet", fluida.manos(de_verdad))
        self.assertIn("No puedes buscar en internet", fluida.instrucciones())
        preguntas = []
        with mock.patch.object(fluida, "_con_claude", return_value=True), \
             mock.patch.object(fluida, "_aparte", side_effect=lambda a, cat, internet, dicho: preguntas.append(
                 ([h.nombre for h in cat], internet, dicho)) or "Hace sol."):
            dadas = fluida.manos(de_verdad)
            self.assertEqual(fluida._config(dadas["ver_pantalla"])["response_timeout_secs"], fluida.ESPERA_LENTA)
            self.assertEqual(fluida.usa(de_verdad, "buscar_en_internet", {"pregunta": "tiempo en Madrid"})["dice"], "Hace sol.")
            self.assertTrue(fluida.usa(de_verdad, "ver_pantalla", {"pregunta": "¿qué error sale?"})["sale"])
            self.assertIn("buscar_en_internet", fluida.instrucciones())
        self.assertEqual([p[:2] for p in preguntas], [([], True), (["ver_pantalla"], False)])
        self.assertIn("tiempo en Madrid", preguntas[0][2])
        self.assertIn("¿qué error sale?", preguntas[1][2])

    def test_every_real_tool_of_liv_can_be_given_to_the_agent(self):
        de_verdad = agente.Agente()
        for nombre, mano in fluida.manos(de_verdad).items():
            config = fluida._config(mano)
            self.assertRegex(config["name"], r"^[a-zA-Z0-9_-]{1,64}$")
            for campo in (config.get("parameters") or {}).get("properties", {}).values():
                self.assertTrue(campo["description"], nombre)


# Con la forma de la referencia oficial (GET /v1/convai/conversations/{id}), recortada.
def conversacion(estado="done", **datos):
    return {"agent_id": "agent_1", "conversation_id": "conv_0701makew42ce1aadrb68dd8968j", "status": estado,
            "transcript": [], "has_audio": True,
            "metadata": {"start_time_unix_secs": 1798000000, "call_duration_secs": 66, "cost": 412, "cost_fiat": 0.0931,
                         "termination_reason": "", "charging": {"tier": "free", "llm_charge": 12, "call_charge": 400,
                                                                "free_minutes_consumed": 1.1}, **datos}}


class CuentaTests(Caso):
    CUAL = "conv_0701makew42ce1aadrb68dd8968j"

    def test_it_says_how_long_a_conversation_lasted_and_what_elevenlabs_charged(self):
        self.eleven.conversaciones[self.CUAL] = conversacion()
        self.assertEqual(fluida.cuenta(self.CUAL), {"lista": True, "segundos": 66, "creditos": 412, "usd": 0.0931,
                                                    "linea": 400, "modelo": 12, "sola": 0})
        self.assertEqual(self.eleven.hechas(), [("GET", "/v1/convai/conversations/" + self.CUAL)])

    def test_it_says_what_went_to_the_line_and_what_to_the_model_and_how_often_she_spoke_unasked(self):
        hecha = conversacion()
        hecha["metadata"]["charging"].update(call_charge=300, llm_charge=112)
        hecha["transcript"] = [{"role": "user", "message": "apunta una reunión"},
                               {"role": "agent", "message": "Apuntada."},
                               {"role": "agent", "message": "¿Sigues ahí?", "platform_event": "user_turn_timeout"},
                               {"role": "agent", "message": "Aquí estoy.", "platform_event": "user_turn_timeout"},
                               {"role": "user", "message": "…", "platform_event": "turn_stopped"}, "raro"]
        self.eleven.conversaciones[self.CUAL] = hecha
        cuenta = fluida.cuenta(self.CUAL)
        self.assertEqual((cuenta["linea"], cuenta["modelo"], cuenta["sola"]), (300, 112, 2))

    def test_the_cost_of_each_conversation_goes_to_the_black_box_once(self):
        hecha = conversacion()
        hecha["metadata"]["termination_reason"] = "end_call tool was called."
        self.eleven.conversaciones[self.CUAL] = hecha
        fluida.cuenta(self.CUAL)
        fluida.cuenta(self.CUAL)                              # la ventana puede preguntar dos veces
        lineas = [d for d in registro.ultimos() if d.get("fluida_cuenta")]
        self.assertEqual(len(lineas), 1)
        self.assertEqual({k: lineas[0][k] for k in ("conversacion", "modelo", "segundos", "creditos", "usd", "linea",
                                                    "del_modelo", "sola", "fin")},
                         {"conversacion": self.CUAL, "modelo": "claude-haiku-5-5", "segundos": 66, "creditos": 412,
                          "usd": 0.0931, "linea": 400, "del_modelo": 12, "sola": 0, "fin": "end_call tool was called."})

    def test_the_self_check_shows_what_each_conversation_cost_and_of_what(self):
        hecha = conversacion()
        hecha["metadata"]["termination_reason"] = "end_call tool was called."
        self.eleven.conversaciones[self.CUAL] = hecha
        fluida.cuenta(self.CUAL)
        visto = "\n".join(comprobar.turnos())
        self.assertIn("fluida haiku-5-5   66 s costo 412 creditos (linea 400, modelo 12)"
                      "  hablo sin que le dijeran nada: 0  ·  fin: end_call tool was called.", visto)
        # Sin precio todavia, no se inventa.
        registro.apunta({"fluida_cuenta": True, "conversacion": "conv_abc12345", "modelo": "claude-opus-5-5",
                         "segundos": 30, "creditos": None, "linea": None, "del_modelo": None, "sola": 1, "fin": ""})
        self.assertIn("fluida opus-5-5    30 s costo ? creditos (linea ?, modelo ?)  hablo sin que le dijeran nada: 1",
                      "\n".join(comprobar.turnos()))

    def test_a_conversation_still_being_counted_is_not_written_down(self):
        self.eleven.conversaciones[self.CUAL] = conversacion("processing", cost=None, cost_fiat=None)
        fluida.cuenta(self.CUAL)
        self.assertEqual([d for d in registro.ultimos() if d.get("fluida_cuenta")], [])

    def test_just_after_hanging_up_it_is_not_ready_and_says_so_instead_of_zero(self):
        self.assertEqual(fluida.cuenta(self.CUAL), {"lista": False, "segundos": 0, "creditos": None, "usd": None, "linea": None, "modelo": None, "sola": 0})
        self.eleven.conversaciones[self.CUAL] = conversacion("processing", cost=None, cost_fiat=None, call_duration_secs=66,
                                                             charging={})
        self.assertEqual(fluida.cuenta(self.CUAL), {"lista": False, "segundos": 66, "creditos": None, "usd": None, "linea": None, "modelo": None, "sola": 0})

    def test_a_conversation_without_a_price_yet_gives_the_time_and_no_made_up_cost(self):
        hecha = conversacion()
        del hecha["metadata"]["cost"], hecha["metadata"]["cost_fiat"], hecha["metadata"]["charging"]
        self.eleven.conversaciones[self.CUAL] = hecha
        self.assertEqual(fluida.cuenta(self.CUAL), {"lista": True, "segundos": 66, "creditos": None, "usd": None, "linea": None, "modelo": None, "sola": 0})
        fluida.CONTADAS.clear()
        self.eleven.conversaciones[self.CUAL] = {"status": "failed", "metadata": "raro", "transcript": "raro"}
        self.assertEqual(fluida.cuenta(self.CUAL), {"lista": True, "segundos": 0, "creditos": None, "usd": None, "linea": None, "modelo": None, "sola": 0})

    def test_only_a_conversation_id_goes_into_the_address(self):
        for malo in ("", None, "agent_1", "conv_1/../../agents", "conv_abc?x=1", "../v1/user", "conv_" + "a" * 200):
            with self.assertRaises(Fallo, msg=malo) as visto:
                fluida.cuenta(malo)
            self.assertEqual(visto.exception.code, "FLUIDA_CUAL")
        self.assertEqual(self.eleven.hechas(), [])

    def test_without_permission_or_without_a_key_it_is_said(self):
        self.eleven.sin_permiso = True
        with self.assertRaises(Fallo) as visto:
            fluida.cuenta(self.CUAL)
        self.assertEqual(visto.exception.code, "CLAVE_VOZ_PERMISO")
        lugar.CLAVE_VOZ.unlink()
        with self.assertRaises(Fallo) as visto:
            fluida.cuenta(self.CUAL)
        self.assertEqual(visto.exception.code, "FLUIDA_SIN_CLAVE")


class CajaNegraTests(Caso):
    def test_a_fluid_conversation_leaves_what_happened_with_interrupting(self):
        self.assertEqual(fluida.apunta({"conversacion": "conv_abc12345", "via": "directa", "segundos": 66, "cortes": 0,
                                        "manos": 2, "bajadas": 3, "falsas": 3, "fondo": 0.214, "pico": 0.31, "vad": 0.92,
                                        "mide": True, "suelo": 0.004}),
                         {"apuntado": True})
        (linea,) = registro.ultimos()
        self.assertEqual({k: linea[k] for k in ("fluida", "via", "conversacion", "segundos", "cortes", "manos",
                                                "bajadas", "falsas", "fondo", "pico", "vad", "modelo", "mide", "suelo")},
                         {"fluida": True, "via": "directa", "conversacion": "conv_abc12345", "segundos": 66,
                          "cortes": 0, "manos": 2, "bajadas": 3, "falsas": 3, "fondo": 0.21, "pico": 0.31,
                          "vad": 0.92, "modelo": "claude-haiku-5-5", "mide": True, "suelo": 0.0})
        # Con que voz hablaba y si iba en modo expresivo: sin agente hecho todavia, nada.
        self.assertEqual((linea["voz"], linea["viva"]), ("", False))
        fluida.pase(self.agente)
        fluida.apunta({"via": "directa"})
        self.assertEqual((registro.ultimos()[-1]["voz"], registro.ultimos()[-1]["viva"]), ("eleven_v4_turbo", True))
        self.assertIn("voz: eleven_v4_turbo  ·  en modo expresivo", "\n".join(comprobar.turnos()))
        visto = "\n".join(comprobar.turnos())
        self.assertIn("fluida haiku-5-5", visto)
        self.assertIn("66 s por la via directa  cortes 0  a mano 2  bajo la voz 3 (en falso 3)", visto)
        self.assertIn("microfono mientras ella habla: fondo 0.21, pico 0.31  ·  voz encima segun ElevenLabs: 0.92"
                      "  ·  su sonido: medido (en silencio baja a 0.0)", visto)

    def test_it_says_when_her_sound_could_not_be_measured(self):
        # La boca y lo de bajarle la voz dependen de medir lo que suena: si no se pudo, que se vea.
        fluida.apunta({"conversacion": "conv_abc12345", "via": "directa", "segundos": 20, "mide": False})
        self.assertIs(registro.ultimos()[-1]["mide"], False)
        self.assertIn("su sonido: SIN MEDIR", "\n".join(comprobar.turnos()))
        # Y si en silencio la medida no baja a cero, se ve: la boca y lo de cortarla cuentan con que si.
        fluida.apunta({"via": "directa", "mide": True, "suelo": 0.216})
        self.assertIn("su sonido: medido (en silencio baja a 0.22)", "\n".join(comprobar.turnos()))
        fluida.apunta({"via": "directa", "mide": True, "suelo": "mucho"})
        self.assertEqual(registro.ultimos()[-1]["suelo"], 0.0)
        # Solo vale un si de verdad: cualquier otra cosa que mande la ventana es un no.
        for raro in ("true", 1, None, [True]):
            fluida.apunta({"via": "directa", "mide": raro})
            self.assertIs(registro.ultimos()[-1]["mide"], False, raro)

    def test_an_older_record_without_that_fact_still_prints(self):
        registro.apunta({"fluida": True, "modelo": "claude-haiku-5-5", "via": "directa", "segundos": 5})
        visto = "\n".join(comprobar.turnos())
        self.assertIn("5 s por la via directa", visto)
        self.assertNotIn("su sonido", visto)

    def test_whatever_the_window_sends_only_numbers_and_known_words_are_written(self):
        fluida.apunta({"conversacion": "../../etc", "via": "<script>", "segundos": "muchos", "cortes": -4,
                       "manos": 1e9, "fondo": "x", "pico": 7, "vad": None, "otra": "cosa " * 500})
        fluida.apunta(None)
        primera, segunda = registro.ultimos()
        self.assertEqual({k: primera[k] for k in ("via", "conversacion", "segundos", "cortes", "manos", "fondo", "pico", "vad")},
                         {"via": "?", "conversacion": "", "segundos": 0, "cortes": 0, "manos": 9999, "fondo": 0.0,
                          "pico": 1.0, "vad": 0.0})
        self.assertNotIn("otra", primera)
        self.assertEqual(segunda["segundos"], 0)

    def test_the_usual_turns_and_the_fluid_ones_are_listed_together(self):
        registro.apunta({"modelo": "claude-opus-5-6", "audio": 1.0, "oido": 0.5, "piensa": 0.8, "voz": 1.1, "total": 3.0,
                         "oyo": "hola", "dijo": "Hola."})
        fluida.apunta({"via": "otra", "segundos": 12})
        visto = comprobar.turnos()
        self.assertTrue(any("oyo:  hola" in l for l in visto))
        self.assertTrue(any("12 s por la via otra" in l for l in visto))


class PuertaTests(CasoServidor):
    def setUp(self):
        super().setUp()
        self.eleven = con_eleven(self)
        self.abre()

    def test_fluid_is_a_mode_and_the_state_says_whether_it_can_be_used(self):
        codigo, _, crudo = self.pide("/api/modo", {"modo": "fluida"})
        self.assertEqual(codigo, 200, crudo)
        estado = json.loads(crudo)
        self.assertEqual(estado["modo"], "fluida")
        self.assertEqual(estado["fluida"]["clave"], True)
        self.assertEqual(estado["fluida"]["lista"], False)
        self.assertEqual(estado["fluida"]["cerebro"], "claude-haiku-5-5")
        self.assertNotIn(BUENA, crudo.decode())

    def test_the_window_gets_a_pass_and_runs_the_hands_through_the_door(self):
        codigo, _, crudo = self.pide("/api/fluida_pase")
        self.assertEqual(codigo, 200, crudo)
        dado = json.loads(crudo)
        self.assertEqual(dado["pase"], "pase-agent_1")
        self.assertIn("recordar", dado["manos"])
        codigo, _, crudo = self.pide("/api/fluida_mano", {"nombre": "recordar", "args": {"dato": "Le gusta el café solo."}})
        self.assertEqual(codigo, 200, crudo)
        self.assertTrue(json.loads(crudo)["ok"])
        self.assertIn("café solo", memoria.para_el_modelo())
        codigo, _, crudo = self.pide("/api/fluida_cerebro", {"cerebro": "claude-opus-5-5"})
        self.assertEqual(json.loads(crudo)["fluida"]["cerebro"], "claude-opus-5-5")
        self.assertEqual(self.pide("/api/fluida_cerebro", {"cerebro": "otro"})[0], 400)
        self.assertEqual(self.pide("/api/fluida_decide", {"n": 99, "si": True})[0], 404)

    def test_the_window_can_ask_what_a_conversation_cost(self):
        self.eleven.conversaciones["conv_abc12345"] = conversacion()
        codigo, _, crudo = self.pide("/api/fluida_cuenta", {"conversacion": "conv_abc12345"})
        self.assertEqual(codigo, 200, crudo)
        self.assertEqual(json.loads(crudo), {"lista": True, "segundos": 66, "creditos": 412, "usd": 0.0931,
                                             "linea": 400, "modelo": 12, "sola": 0})
        self.assertEqual(self.pide("/api/fluida_cuenta", {"conversacion": "room_1"})[0], 400)
        self.assertNotIn(BUENA, crudo.decode())

    def test_the_window_leaves_the_conversation_in_the_black_box(self):
        codigo, _, crudo = self.pide("/api/fluida_apunta", {"via": "directa", "segundos": 30, "cortes": 1})
        self.assertEqual((codigo, json.loads(crudo)), (200, {"apuntado": True}))
        self.assertEqual(registro.ultimos()[-1]["cortes"], 1)

    def test_the_hands_need_the_key_of_the_window_like_everything_else(self):
        self.assertEqual(self.pide("/api/fluida_mano", {"nombre": "recordar", "args": {"dato": "x"}}, llave=False)[0], 403)
        self.assertEqual(self.pide("/api/fluida_pase", llave=False)[0], 403)

    def test_the_library_is_served_from_here_and_the_window_may_only_talk_to_elevenlabs(self):
        for ruta in ("/elevenlabs.js", "/elevenlabs-entra.js", "/elevenlabs-sale.js"):
            codigo, cabeceras, cuerpo = self.pide(ruta, metodo="GET")
            self.assertEqual(codigo, 200, ruta)
            self.assertIn("javascript", cabeceras["Content-Type"])
            self.assertGreater(len(cuerpo), 1000)
        norma = self.pide("/", metodo="GET")[1]["Content-Security-Policy"]
        self.assertIn("default-src 'self'", norma)
        donde = norma.split("connect-src", 1)[1].split(";")[0].split()
        self.assertEqual(donde[0], "'self'")
        self.assertTrue(all(d.endswith(".elevenlabs.io") for d in donde[1:]), donde)
        self.assertNotIn("unsafe", norma)
        self.assertNotIn("blob:", norma.replace("media-src blob:", "").replace("img-src 'self' blob:", ""))


if __name__ == "__main__":
    unittest.main()
