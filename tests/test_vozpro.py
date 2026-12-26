"""La voz profesional (ElevenLabs), contra un servidor que hace de ElevenLabs por HTTP de verdad.

Lo que se vigila: que la petición sale como dice su referencia, que una clave
mala no se guarda, que un fallo no deja a LIV muda ni esperando en cada
frase, y que la clave no sale nunca hacia la pantalla.
"""
import json
import os
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from nucleo import lugar, servidor, vozpro
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba
from tests.test_servidor import Caso as CasoServidor

BUENA = "sk_" + "a1b2c3d4" * 5
MP3 = b"ID3\x04" + b"\xff\xfb\x90\x00" * 120
VOCES = [
    {"voice_id": "v-ingles", "name": "Sarah", "category": "premade", "labels": {"gender": "female", "language": "en", "accent": "american"}},
    {"voice_id": "v-hombre", "name": "Mateo", "category": "premade", "labels": {"gender": "male", "language": "es"}},
    {"voice_id": "v-valeria", "name": "Valeria", "category": "professional",
     "labels": {"gender": "female", "accent": "latin american"}, "verified_languages": [{"language": "es", "model_id": "eleven_v4"}]},
    {"voice_id": "v-rara", "name": "Sin etiquetas"},
]
MODELOS = [{"model_id": m, "can_do_text_to_speech": True} for m in
           ("eleven_multilingual_v2", "eleven_flash_v2_5", "eleven_v4", "eleven_v4_turbo")] + \
          [{"model_id": "eleven_voice_changer_v2", "can_do_text_to_speech": False}]
# Con la forma de la referencia oficial (GET /v1/user/subscription), y campos que LIV no usa.
CUENTA = {"tier": "creator", "character_count": 17231, "character_limit": 100000, "status": "active",
          "next_character_count_reset_unix": 1798761600, "currency": "usd", "billing_period": "monthly_period",
          "max_credit_limit_extension": 0, "can_extend_character_limit": True, "voice_limit": 30,
          "current_overage": {"amount": "0", "currency": "usd"}, "open_invoices": [], "has_open_invoices": False}
SIN_VER = {"detail": {"status": "missing_permissions",
                      "message": "The API key you used is missing the permission user_read to execute this operation."}}


class Eleven:
    """Hace de ElevenLabs. Guarda lo que le llega y contesta lo que se le prepare."""

    def __init__(self):
        self.vistas, self.modelos, self.falla, self.tarda = [], MODELOS, None, 0
        self.cuenta = (200, dict(CUENTA))
        self.voces = VOCES               # las voces de la cuenta
        self.sin_voz = {}                # voz -> (codigo, cuerpo): las que esta cuenta no puede usar
        self.biblioteca = (200, {"voices": [], "has_more": False})      # lo que contesta /v1/shared-voices
        self.solo_nombre = False         # la biblioteca busca solo por el nombre, no por el identificador
        yo = self

        class Atiende(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _sale(self, codigo, cuerpo, tipo="application/json"):
                datos = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode()
                self.send_response(codigo)
                self.send_header("Content-Type", tipo)
                self.send_header("Content-Length", str(len(datos)))
                self.end_headers()
                self.wfile.write(datos)

            def _atiende(self):
                trozos = urlsplit(self.path)
                largo = int(self.headers.get("Content-Length") or 0)
                cuerpo = json.loads(self.rfile.read(largo)) if largo else None
                yo.vistas.append({"metodo": self.command, "ruta": trozos.path, "consulta": parse_qs(trozos.query),
                                  "clave": self.headers.get("xi-api-key"), "tipo": self.headers.get("Content-Type"),
                                  "cuerpo": cuerpo})
                if self.headers.get("xi-api-key") != BUENA:
                    return self._sale(401, {"detail": {"status": "invalid_api_key", "message": "Invalid API key"}})
                if trozos.path == "/v2/voices":
                    return self._sale(200, {"voices": yo.voces, "has_more": False})
                if trozos.path == "/v1/models":
                    return self._sale(200, yo.modelos)
                if trozos.path == "/v1/shared-voices":
                    codigo, dato = yo.biblioteca
                    if codigo == 200 and isinstance(dato, dict) and isinstance(dato.get("voices"), list):
                        # Como la de verdad: solo las que casan con lo buscado.
                        busca = (parse_qs(trozos.query).get("search") or [""])[0].lower()
                        dato = {**dato, "voices": [v for v in dato["voices"] if busca in (
                            ("" if yo.solo_nombre else str(v.get("voice_id")) + " ") + str(v.get("name"))).lower()]}
                    return self._sale(codigo, dato)
                if trozos.path == "/v1/user/subscription":
                    return self._sale(*yo.cuenta)
                if trozos.path.startswith("/v1/text-to-speech/"):
                    time.sleep(yo.tarda)
                    if yo.falla:
                        return self._sale(*yo.falla)
                    cual = trozos.path.rsplit("/", 1)[1]
                    if cual in yo.sin_voz:
                        return self._sale(*yo.sin_voz[cual])
                    return self._sale(200, MP3, "audio/mpeg")
                self._sale(404, {"detail": "Not Found"})

            do_GET = do_POST = _atiende

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Atiende)
        threading.Thread(target=self.http.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.http.server_port}"

    def cierra(self):
        self.http.shutdown()
        self.http.server_close()

    def dichas(self):
        return [v for v in self.vistas if v["ruta"].startswith("/v1/text-to-speech/")]


def con_eleven(caso, casa=False):
    """`casa`: con la voz de la casa, como en la LIV de verdad. Sin ella, LIV elige la que
    mejor encaja de la cuenta: es lo que casi todas estas pruebas miran."""
    eleven = Eleven()
    caso.addCleanup(eleven.cierra)
    if not casa:
        parche = mock.patch.dict(vozpro.CASA, clear=True)
        parche.start()
        caso.addCleanup(parche.stop)
    for parche in (mock.patch.object(vozpro, "BASE", eleven.base),
                   mock.patch.dict(os.environ, {"NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"}),
                   mock.patch.dict(vozpro.ESTADO, {"porque": "", "fallos": 0, "sin_tono": ""}),
                   mock.patch.dict(vozpro.CUENTA, {"cuando": 0.0, "dato": None, "vetada": False})):
        parche.start()
        caso.addCleanup(parche.stop)
    return eleven


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        self.eleven = con_eleven(self)


KATE = "EYBbN7OENxAX5QX56IiW"
LA_DE_CASA = {"id": KATE, "nombre": "Kate", "detalle": "la voz de LIV · mujer · en español"}
EN_USO = {"voz": KATE, "nombre": "Kate", "puesta": True, "fuera": "", "recargo": 1.0}
NO_ESTA = (404, {"detail": {"status": "voice_not_found", "message": "A voice with that id was not found."}})


class CasaTests(unittest.TestCase):
    """La voz acordada para LIV viene puesta: sin elegirla, sin anadirla a la cuenta, y sin
    dejar a nadie sin voz si su cuenta no puede usarla."""

    def setUp(self):
        casa_de_prueba(self)
        self.eleven = con_eleven(self, casa=True)

    def voces_pedidas(self):
        return [v["ruta"].rsplit("/", 1)[1] for v in self.eleven.dichas()]

    def miradas(self):
        return [v["consulta"] for v in self.eleven.vistas if v["ruta"] == "/v1/shared-voices"]

    def test_it_is_the_agreed_voice(self):
        self.assertEqual({k: vozpro.CASA[k] for k in ("id", "nombre", "detalle")}, LA_DE_CASA)

    def test_it_comes_first_and_is_the_one_chosen_without_touching_the_account(self):
        dicho = vozpro.guarda_clave(BUENA)
        self.assertEqual(dicho["voces"][0], LA_DE_CASA)
        self.assertEqual([v["id"] for v in dicho["voces"]], [KATE, "v-valeria", "v-hombre", "v-ingles", "v-rara"])
        self.assertEqual(lugar.ajustes()["voz_pro"], {
            "voz": KATE, "nombre": "Kate", "modelo": "eleven_v4_turbo", "casa": KATE,
            "reserva": {"voz": "v-valeria", "nombre": "Valeria"}})
        self.assertTrue(vozpro.de_casa())
        self.assertEqual(vozpro.di("Son las cinco."), MP3)
        self.assertEqual(self.voces_pedidas(), [KATE])
        self.assertEqual(vozpro.estado()["casa"], EN_USO)
        # Se usa por su identificador: ni se anade a la cuenta ni se le cambia nada a nadie.
        self.assertEqual([v["ruta"] for v in self.eleven.vistas if v["metodo"] != "GET"], ["/v1/text-to-speech/" + KATE])
        self.assertEqual({v["ruta"] for v in self.eleven.vistas if v["metodo"] == "GET"},
                         {"/v2/voices", "/v1/models", "/v1/shared-voices"})

    def test_saved_in_the_account_it_is_not_listed_twice(self):
        self.eleven.voces = VOCES + [{"voice_id": KATE, "name": "Kate 1 - Close and Natural", "category": "professional",
                                      "labels": {"gender": "female", "language": "es"}}]
        lista = vozpro.voces(BUENA)
        self.assertEqual([v["id"] for v in lista].count(KATE), 1)
        self.assertEqual(lista[0], LA_DE_CASA)

    def test_an_installation_from_before_gets_it_once_and_keeps_its_voice_in_reserve(self):
        lugar.CLAVE_VOZ.write_text(BUENA, encoding="utf-8")
        lugar.ajusta(voz_pro={"voz": "v-ingles", "nombre": "Sarah", "modelo": "eleven_v4_turbo", "tono": "suave"})
        self.assertTrue(vozpro.asienta())
        self.assertEqual(lugar.ajustes()["voz_pro"], {
            "voz": KATE, "nombre": "Kate", "modelo": "eleven_v4_turbo", "tono": "suave", "casa": KATE,
            "reserva": {"voz": "v-ingles", "nombre": "Sarah"}})
        self.assertFalse(vozpro.asienta(), "una vez")
        self.assertEqual(self.eleven.vistas, [], "sin preguntar nada a ElevenLabs")

    def test_a_voice_chosen_by_hand_is_never_replaced(self):
        vozpro.guarda_clave(BUENA)
        vozpro.elige("v-hombre")
        self.assertEqual((lugar.ajustes()["voz_pro"]["voz"], lugar.ajustes()["voz_pro"]["mano"]), ("v-hombre", True))
        self.assertFalse(vozpro.de_casa())
        self.assertFalse(vozpro.asienta())
        vozpro.guarda_clave(BUENA)                 # ni al volver a poner la clave
        self.assertEqual((lugar.ajustes()["voz_pro"]["voz"], lugar.ajustes()["voz_pro"]["mano"]), ("v-hombre", True))
        self.assertNotIn("casa", lugar.ajustes()["voz_pro"])
        # Elegir la de la casa a mano tambien es elegir: no se le cambia sola si falla.
        vozpro.elige(KATE)
        self.assertEqual((lugar.ajustes()["voz_pro"]["voz"], lugar.ajustes()["voz_pro"]["mano"]), (KATE, True))
        self.assertFalse(vozpro.de_casa())

    def test_without_a_key_there_is_nothing_to_set(self):
        self.assertFalse(vozpro.asienta())
        vozpro.mira_casa()
        self.assertNotIn("voz_pro", lugar.ajustes())
        self.assertEqual(self.eleven.vistas, [])

    def test_if_the_account_cannot_use_it_the_phrase_goes_out_with_the_reserve_and_it_says_why(self):
        vozpro.guarda_clave(BUENA)
        self.eleven.sin_voz[KATE] = NO_ESTA
        self.assertEqual(vozpro.di("Son las cinco."), MP3, "muda no se queda")
        self.assertEqual(self.voces_pedidas(), [KATE, "v-valeria"])
        ahora = vozpro.estado()
        self.assertEqual((ahora["voz"], ahora["nombre"], ahora["porque"]), ("v-valeria", "Valeria", ""))
        self.assertEqual(ahora["casa"]["puesta"], False)
        self.assertIn("A voice with that id was not found.", ahora["casa"]["fuera"])
        self.assertEqual(vozpro.ESTADO["fallos"], 0, "no cuenta como fallo de la voz")
        self.assertNotIn("reserva", lugar.ajustes()["voz_pro"])
        # Desde ahora habla con esa, sin volver a intentarlo en cada frase ni en cada arranque.
        vozpro.di("Y diez.")
        self.assertEqual(self.voces_pedidas(), [KATE, "v-valeria", "v-valeria"])
        self.assertFalse(vozpro.asienta())
        vozpro.guarda_clave(BUENA)                 # al poner la clave otra vez, se prueba de nuevo
        self.assertEqual(vozpro.estado()["casa"], EN_USO)

    def test_choosing_it_by_hand_tries_it_again(self):
        vozpro.guarda_clave(BUENA)
        self.eleven.sin_voz[KATE] = NO_ESTA
        vozpro.di("Hola.")
        self.assertTrue(vozpro.estado()["casa"]["fuera"])
        vozpro.elige(KATE)
        self.assertEqual(vozpro.estado()["casa"], EN_USO)

    def test_a_rejection_of_the_voice_does_not_cost_the_tone(self):
        vozpro.guarda_clave(BUENA)
        self.eleven.sin_voz[KATE] = (400, {"detail": {"status": "voice_not_fine_tuned",
                                                      "message": "The voice is not fine-tuned for this model."}})
        self.assertEqual(vozpro.di("Son las cinco."), MP3)
        self.assertEqual(self.voces_pedidas(), [KATE, KATE, "v-valeria"])
        # El rechazo era de la voz, no del tono: con la de reserva se vuelve a pedir natural.
        self.assertEqual(self.eleven.dichas()[-1]["cuerpo"]["text"], "[relaxed] Son las cinco.")
        self.assertEqual(vozpro.estado()["tono_fuera"], "")
        self.assertIn("not fine-tuned", vozpro.estado()["casa"]["fuera"])

    def test_a_free_plan_is_told_plainly(self):
        vozpro.guarda_clave(BUENA)
        self.eleven.sin_voz[KATE] = (401, {"detail": {"status": "free_users_not_allowed", "message":
                                           "Free users cannot use library voices via the API. Please upgrade."}})
        self.assertEqual(vozpro.di("Hola."), MP3)
        self.assertIn("solo se puede usar con un plan de pago", vozpro.estado()["casa"]["fuera"])
        self.assertEqual(vozpro.estado()["voz"], "v-valeria")

    def test_a_bad_key_is_still_a_bad_key(self):
        with self.assertRaises(Fallo) as mal:
            vozpro.guarda_clave("sk_" + "0" * 40)
        self.assertEqual(mal.exception.code, "CLAVE_VOZ_MALA")

    def test_a_voice_chosen_by_hand_that_fails_is_not_swapped(self):
        vozpro.guarda_clave(BUENA)
        vozpro.elige(KATE)
        self.eleven.sin_voz[KATE] = NO_ESTA
        self.assertIsNone(vozpro.di("Hola."))
        self.assertEqual(self.voces_pedidas(), [KATE])
        self.assertEqual(vozpro.estado()["voz"], KATE)
        self.assertIn("ya no esta en tu cuenta", vozpro.estado()["porque"])
        self.assertEqual(vozpro.estado()["casa"]["fuera"], "")

    def test_a_failure_that_is_not_about_the_voice_keeps_it(self):
        vozpro.guarda_clave(BUENA)
        for fallo in ((429, {"detail": {"status": "too_many_concurrent_requests", "message": "Too many requests."}}),
                      (500, {"detail": "Internal Server Error"})):
            self.eleven.falla = fallo
            vozpro.ESTADO.update(fallos=0)
            self.assertIsNone(vozpro.di("Hola."))
            self.assertEqual(vozpro.estado()["voz"], KATE, fallo)
            self.assertEqual(vozpro.estado()["casa"]["fuera"], "")
        self.assertEqual(self.voces_pedidas(), [KATE, KATE], "ni se prueba con otra")

    def test_without_a_reserve_it_takes_the_best_voice_of_the_account(self):
        lugar.CLAVE_VOZ.write_text(BUENA, encoding="utf-8")
        lugar.ajusta(voz_pro={"voz": KATE, "nombre": "Kate", "modelo": "eleven_v4_turbo", "casa": KATE})
        self.eleven.sin_voz[KATE] = NO_ESTA
        self.assertEqual(vozpro.di("Hola."), MP3)
        self.assertEqual((vozpro.estado()["voz"], vozpro.estado()["nombre"]), ("v-valeria", "Valeria"))

    def test_if_the_reserve_fails_the_same_way_it_was_not_the_voice_and_nothing_changes(self):
        vozpro.guarda_clave(BUENA)
        antes = lugar.ajustes()["voz_pro"]
        self.eleven.sin_voz[KATE] = NO_ESTA
        self.eleven.sin_voz["v-valeria"] = NO_ESTA           # por ejemplo, lo que falta es el modelo
        self.assertIsNone(vozpro.di("Hola."))
        self.assertEqual(lugar.ajustes()["voz_pro"], antes)
        self.assertEqual(vozpro.ESTADO["fallos"], 1)
        self.assertIn("ya no esta en tu cuenta", vozpro.estado()["porque"])
        self.assertEqual(vozpro.estado()["casa"], EN_USO)

    def test_a_surcharge_is_looked_up_once_and_told(self):
        self.eleven.biblioteca = (200, {"voices": [
            {"voice_id": "otra", "name": "Kate 1 de otra persona", "rate": 3.0},
            {"voice_id": KATE, "name": "Kate 1 - Close and Natural", "rate": 2.0}], "has_more": False})
        vozpro.guarda_clave(BUENA)
        self.assertEqual(self.miradas(), [{"search": [KATE], "page_size": ["100"], "include_custom_rates": ["true"]}])
        self.assertEqual(vozpro.estado()["casa"]["recargo"], 2.0)
        vozpro.mira_casa()
        vozpro.guarda_clave(BUENA)
        self.assertEqual(len(self.miradas()), 1, "una vez")

    def test_the_surcharge_is_found_by_name_when_the_library_does_not_search_by_id(self):
        self.eleven.solo_nombre = True
        self.eleven.biblioteca = (200, {"voices": [{"voice_id": KATE, "name": "Kate 1 - Close and Natural", "rate": None}],
                                        "has_more": False})
        vozpro.guarda_clave(BUENA)
        self.assertEqual([m["search"] for m in self.miradas()], [[KATE], ["Kate 1"]])
        self.assertEqual(lugar.ajustes()["voz_casa"], {"voz": KATE, "recargo": 1.0})
        self.assertEqual(vozpro.estado()["casa"]["recargo"], 1.0)

    def test_not_being_able_to_look_is_not_a_failure(self):
        self.eleven.biblioteca = (401, SIN_VER)
        vozpro.guarda_clave(BUENA)                 # ni al poner la clave estorba
        for respuesta in ((500, {"detail": "Internal Server Error"}), (200, {"voices": "raro"}), (200, ["raro"]),
                          (200, {"voices": [{"voice_id": KATE, "name": "Kate 1", "rate": "mucho"}]})):
            self.eleven.biblioteca = respuesta
            vozpro.mira_casa()
            self.assertEqual((vozpro.estado()["casa"]["recargo"], vozpro.estado()["porque"]), (1.0, ""), respuesta)
        self.assertEqual(vozpro.di("Hola."), MP3)

    def test_a_broken_surcharge_never_reaches_the_window_as_something_it_cannot_read(self):
        vozpro.guarda_clave(BUENA)
        for roto, queda in ((float("inf"), 100.0), (float("nan"), 1.0), (-3, 1.0), (1e9, 100.0)):
            lugar.ajusta(voz_casa={"voz": KATE, "recargo": roto})
            self.assertEqual(vozpro.estado()["casa"]["recargo"], queda, roto)
            json.loads(json.dumps(vozpro.estado(), allow_nan=False))        # lo que la ventana tiene que poder leer
        # Y el de otra voz que no es la de la casa no se le cuelga a esta.
        lugar.ajusta(voz_casa={"voz": "otra", "recargo": 3})
        self.assertEqual(vozpro.estado()["casa"]["recargo"], 1.0)

    def test_a_voice_chosen_by_hand_is_not_looked_up_when_saving_the_key(self):
        vozpro.guarda_clave(BUENA)
        vozpro.elige("v-hombre")
        antes = len(self.miradas())
        vozpro.guarda_clave(BUENA)
        self.assertEqual(len(self.miradas()), antes)


class CasaEnElServidorTests(CasoServidor):
    def setUp(self):
        super().setUp()
        self.eleven = con_eleven(self, casa=True)

    def test_saving_the_key_leaves_the_house_voice_on_and_the_window_knows(self):
        self.abre()
        codigo, _, crudo = self.pide("/api/voz_clave", {"clave": BUENA})
        dicho = json.loads(crudo)
        self.assertEqual(codigo, 200)
        self.assertEqual(dicho["voces"][0], LA_DE_CASA)
        self.assertEqual((dicho["voz_pro"]["voz"], dicho["voz_pro"]["nombre"]), (KATE, "Kate"))
        self.assertEqual(dicho["voz_pro"]["casa"], EN_USO)
        self.assertEqual(len(json.loads(self.pide("/api/voz_voces")[2])["voces"]), 5)
        otra = json.loads(self.pide("/api/voz_elige", {"voz": "v-hombre"})[2])["voz_pro"]
        self.assertEqual((otra["nombre"], otra["casa"]["puesta"]), ("Mateo", False))
        vuelve = json.loads(self.pide("/api/voz_elige", {"voz": KATE})[2])["voz_pro"]
        self.assertEqual((vuelve["nombre"], vuelve["casa"]["puesta"]), ("Kate", True))


class ClaveTests(Caso):
    def test_a_good_key_is_checked_saved_and_the_best_voice_is_chosen(self):
        dicho = vozpro.guarda_clave("  " + BUENA + " \n")
        self.assertEqual(lugar.CLAVE_VOZ.read_text(encoding="utf-8"), BUENA)
        # En español y de mujer primero; luego en español; luego de mujer; al final, lo demás.
        self.assertEqual([v["id"] for v in dicho["voces"]], ["v-valeria", "v-hombre", "v-ingles", "v-rara"])
        self.assertEqual(vozpro.estado(), {"clave": True, "activa": True, "voz": "v-valeria", "nombre": "Valeria",
                                           "modelo": "eleven_v4_turbo", "porque": "",
                                           "tono": "natural", "indica": True, "tono_fuera": "",
                                           # Sin voz de la casa (aqui se prueba la eleccion entre las de la cuenta).
                                           "casa": {"voz": "", "nombre": "", "puesta": False, "fuera": "", "recargo": 1.0}})
        primera = self.eleven.vistas[0]
        self.assertEqual((primera["metodo"], primera["ruta"], primera["clave"], primera["consulta"]),
                         ("GET", "/v2/voices", BUENA, {"page_size": ["100"]}))

    def test_voices_are_described_so_a_person_can_choose(self):
        lista = vozpro.guarda_clave(BUENA)["voces"]
        self.assertEqual(lista[0], {"id": "v-valeria", "nombre": "Valeria", "detalle": "mujer · en español · latin american"})
        self.assertEqual(lista[3], {"id": "v-rara", "nombre": "Sin etiquetas", "detalle": ""})

    def test_a_voice_the_person_designed_comes_first_and_says_so(self):
        # La que se disena en ElevenLabs con una descripcion (Voice Design) puede venir sin idioma.
        suya = {"voice_id": "v-suya", "name": "Liv", "category": "generated", "labels": {"gender": "female"}}
        VOCES.append(suya)
        self.addCleanup(VOCES.remove, suya)
        lista = vozpro.voces(BUENA)
        self.assertEqual([v["id"] for v in lista], ["v-suya", "v-valeria", "v-hombre", "v-ingles", "v-rara"])
        self.assertEqual(lista[0], {"id": "v-suya", "nombre": "Liv", "detalle": "diseñada por ti · mujer"})

    def test_a_key_elevenlabs_rejects_is_not_saved(self):
        with self.assertRaises(Fallo) as fallo:
            vozpro.guarda_clave("sk_" + "0" * 40)
        self.assertEqual((fallo.exception.code, fallo.exception.status), ("CLAVE_VOZ_MALA", 401))
        self.assertNotIn("0" * 40, str(fallo.exception), "la clave sale en el mensaje")
        self.assertFalse(vozpro.hay_clave())
        self.assertFalse(vozpro.estado()["activa"])

    def test_the_claude_key_pasted_here_never_leaves_the_pc(self):
        for mala, codigo in (("sk-ant-api03-la-de-claude-xxxxxxxxxxxxxxxx", "CLAVE_VOZ_RARA"), ("corta", "CLAVE_VOZ_RARA"), (" ", "CLAVE_VACIA")):
            with self.assertRaises(Fallo) as fallo:
                vozpro.guarda_clave(mala)
            self.assertEqual(fallo.exception.code, codigo)
        self.assertEqual(self.eleven.vistas, [], "mandó a ElevenLabs algo que no era su clave")

    def test_an_account_without_the_newest_models_gets_the_next_one(self):
        self.eleven.modelos = [m for m in MODELOS if m["model_id"] not in ("eleven_v4_turbo",)]
        vozpro.guarda_clave(BUENA)
        self.assertEqual(vozpro.estado()["modelo"], "eleven_flash_v2_5")

    def test_a_model_that_cannot_speak_is_not_chosen(self):
        self.eleven.modelos = [{"model_id": "eleven_v4_turbo", "can_do_text_to_speech": False},
                               {"model_id": "eleven_multilingual_v2", "can_do_text_to_speech": True}]
        vozpro.guarda_clave(BUENA)
        self.assertEqual(vozpro.estado()["modelo"], "", "eligió un modelo que no habla")

    def test_removing_the_key_turns_it_off(self):
        vozpro.guarda_clave(BUENA)
        vozpro.quita_clave()
        self.assertEqual((vozpro.hay_clave(), vozpro.estado()["activa"]), (False, False))
        self.assertIsNone(vozpro.di("hola"))
        self.assertEqual(self.eleven.dichas(), [])

    def test_choosing_another_voice(self):
        vozpro.guarda_clave(BUENA)
        vozpro.elige("v-hombre")
        self.assertEqual((vozpro.estado()["voz"], vozpro.estado()["nombre"]), ("v-hombre", "Mateo"))
        with self.assertRaises(Fallo) as fallo:
            vozpro.elige("v-que-no-existe")
        self.assertEqual(fallo.exception.code, "VOZ_FALTA")
        self.assertEqual(vozpro.estado()["voz"], "v-hombre")

    def test_saving_the_key_again_keeps_the_voice_already_chosen(self):
        vozpro.guarda_clave(BUENA)
        vozpro.elige("v-hombre")
        vozpro.guarda_clave(BUENA)
        self.assertEqual(vozpro.estado()["voz"], "v-hombre")


class DecirTests(Caso):
    def setUp(self):
        super().setUp()
        vozpro.guarda_clave(BUENA)
        self.eleven.vistas.clear()

    def test_a_phrase_goes_out_as_the_reference_says_and_comes_back_as_audio(self):
        self.assertEqual(vozpro.di("  Son las   cinco y diez.  "), MP3)
        (vista,) = self.eleven.vistas
        self.assertEqual((vista["metodo"], vista["ruta"]), ("POST", "/v1/text-to-speech/v-valeria"))
        self.assertEqual(vista["consulta"], {"output_format": ["mp3_44100_128"]})
        self.assertEqual((vista["clave"], vista["tipo"]), (BUENA, "application/json"))
        # De partida habla con el tono natural: una indicacion delante, que ni se ve ni se oye.
        self.assertEqual(vista["cuerpo"], {"text": "[relaxed] Son las cinco y diez.", "model_id": "eleven_v4_turbo",
                                           "language_code": "es"})

    def test_without_a_known_model_it_lets_elevenlabs_choose_and_sends_no_language(self):
        lugar.ajusta(voz_pro={"voz": "v-valeria", "nombre": "Valeria", "modelo": ""})
        vozpro.di("hola")
        self.assertEqual(self.eleven.vistas[0]["cuerpo"], {"text": "hola"})

    def test_no_key_or_nothing_to_say_asks_nothing(self):
        self.assertIsNone(vozpro.di("   "))
        vozpro.quita_clave()
        self.assertIsNone(vozpro.di("hola"))
        self.assertEqual(self.eleven.vistas, [])

    def test_running_out_of_characters_says_so_and_the_old_voice_speaks(self):
        self.eleven.falla = (401, {"detail": {"status": "quota_exceeded", "message": "You have 0 credits remaining."}})
        self.assertIsNone(vozpro.di("hola"))
        self.assertIn("Se han acabado los caracteres", vozpro.estado()["porque"])
        self.assertIn("0 credits remaining", vozpro.estado()["porque"])

    def test_a_plan_that_does_not_allow_the_voice_says_what_elevenlabs_said(self):
        self.eleven.falla = (403, {"detail": {"status": "voice_not_allowed", "message": "Library voices need a paid plan."}})
        self.assertIsNone(vozpro.di("hola"))
        self.assertIn("Library voices need a paid plan.", vozpro.estado()["porque"])

    def test_after_two_failures_in_a_row_it_stops_asking_this_session(self):
        self.eleven.falla = (500, {"detail": "boom"})
        for _ in range(5):
            self.assertIsNone(vozpro.di("hola"))
        self.assertEqual(len(self.eleven.dichas()), vozpro.INTENTOS, "siguió esperando a un servicio caído en cada frase")
        self.assertTrue(vozpro.estado()["porque"], "se calló el motivo")

    def test_one_failure_and_then_working_forgets_the_failure(self):
        self.eleven.falla = (429, {"detail": {"status": "too_many_concurrent_requests", "message": "Slow down."}})
        self.assertIsNone(vozpro.di("uno"))
        self.eleven.falla = None
        self.assertEqual(vozpro.di("dos"), MP3)
        self.assertEqual((vozpro.estado()["porque"], vozpro.ESTADO["fallos"]), ("", 0))

    def test_a_service_that_does_not_answer_is_not_waited_forever(self):
        self.eleven.tarda = 1.5
        with mock.patch.object(vozpro, "PLAZO", 0.3):
            empieza = time.monotonic()
            self.assertIsNone(vozpro.di("hola"))
        self.assertLess(time.monotonic() - empieza, 1.4)
        self.assertIn("ha tardado mas de 0.3 segundos", vozpro.estado()["porque"])

    def test_no_connection_is_said_as_such(self):
        with mock.patch.object(vozpro, "BASE", "http://127.0.0.1:9"):       # nadie escucha ahí
            self.assertIsNone(vozpro.di("hola"))
        self.assertIn("No hay conexion con ElevenLabs", vozpro.estado()["porque"])

    def test_an_empty_audio_counts_as_a_failure(self):
        with mock.patch.object(vozpro, "_pide", lambda *a, **k: b"x"):
            self.assertIsNone(vozpro.di("hola"))
        self.assertIn("vacio", vozpro.estado()["porque"])

    def test_the_sample_uses_the_voice_being_tried(self):
        self.assertEqual(vozpro.prueba("v-hombre"), MP3)
        vista = self.eleven.vistas[0]
        self.assertEqual((vista["ruta"], vista["cuerpo"]["text"]), ("/v1/text-to-speech/v-hombre", "[relaxed] " + vozpro.MUESTRA_VIVA))


class TonoTests(Caso):
    """Que hable tranquila: una indicacion que el modelo interpreta, la voz mas sujeta y sin exclamaciones."""

    def setUp(self):
        super().setUp()
        vozpro.guarda_clave(BUENA)
        self.eleven.vistas.clear()

    def test_as_it_is_nothing_changes_in_what_is_sent(self):
        vozpro.entona("")
        vozpro.di("¡Hecho! Ya está abierto.")
        self.assertEqual(self.eleven.vistas[0]["cuerpo"],
                         {"text": "¡Hecho! Ya está abierto.", "model_id": "eleven_v4_turbo", "language_code": "es"})
        self.assertIsNone(vozpro.firmeza())

    def test_calm_adds_the_direction_holds_the_voice_and_drops_the_exclamations(self):
        vozpro.entona("tranquila")
        self.assertEqual(vozpro.di("¡Hecho! Ya está abierto."), MP3)
        self.assertEqual(self.eleven.vistas[0]["cuerpo"],
                         {"text": "[calm] Hecho. Ya está abierto.", "model_id": "eleven_v4_turbo",
                          "language_code": "es", "voice_settings": {"stability": 0.6}})
        self.assertEqual((vozpro.tono(), vozpro.firmeza(), vozpro.estado()["tono"]), ("tranquila", 0.6, "tranquila"))

    def test_soft_is_the_other_calm_tone_and_the_sample_uses_it_too(self):
        vozpro.entona("suave")
        vozpro.prueba()
        cuerpo = self.eleven.vistas[0]["cuerpo"]
        self.assertEqual((cuerpo["text"], cuerpo["voice_settings"]), ("[softly] " + vozpro.MUESTRA, {"stability": 0.65}))

    def test_a_model_that_would_read_the_direction_aloud_does_not_get_it(self):
        lugar.ajusta(voz_pro={"voz": "v-valeria", "nombre": "Valeria", "modelo": "eleven_flash_v2_5", "tono": "tranquila"})
        vozpro.di("¡Hola!")
        self.assertEqual(self.eleven.vistas[0]["cuerpo"],
                         {"text": "Hola.", "model_id": "eleven_flash_v2_5", "language_code": "es",
                          "voice_settings": {"stability": 0.6}})
        self.assertFalse(vozpro.estado()["indica"])

    def test_exclamations_go_without_leaving_odd_punctuation(self):
        for dicha, queda in (("¡¿Qué?!", "¿Qué?"), ("¡Hola!, dime.", "Hola, dime."), ("¡Genial!!!", "Genial."),
                             ("Son las cinco… ¿sigo?", "Son las cinco… ¿sigo?"), ("Sin nada raro.", "Sin nada raro.")):
            self.assertEqual(vozpro._calmada(dicha), queda, dicha)

    def test_if_elevenlabs_refuses_the_setting_she_speaks_as_she_is_and_it_is_not_asked_again(self):
        vozpro.entona("tranquila")
        veces = []

        def pide(metodo, ruta, clave, cuerpo=None, plazo=0):
            veces.append(cuerpo)
            if "voice_settings" in cuerpo:
                raise Fallo("ElevenLabs ha rechazado la peticion (422). voice_settings", "VOZ_RECHAZA", 502)
            return MP3

        with mock.patch.object(vozpro, "_pide", pide):
            self.assertEqual(vozpro.di("¡Hola!"), MP3)
            self.assertEqual(vozpro.di("Otra frase."), MP3)
        # La primera, dos veces (con el tono y sin el); la segunda ya va directa tal cual.
        self.assertEqual([c["text"] for c in veces], ["[calm] Hola.", "¡Hola!", "Otra frase."])
        self.assertIn("422", vozpro.estado()["tono_fuera"])
        self.assertEqual(vozpro.estado()["porque"], "", "no cuenta como fallo de la voz")
        vozpro.entona("suave")                       # al elegir otro tono se vuelve a intentar
        self.assertEqual(vozpro.estado()["tono_fuera"], "")

    def test_any_other_failure_is_a_failure_as_always(self):
        vozpro.entona("tranquila")
        self.eleven.falla = (401, {"detail": {"status": "invalid_api_key", "message": "Invalid API key"}})
        self.assertIsNone(vozpro.di("hola"))
        self.assertEqual(len(self.eleven.dichas()), 1, "no reintenta sin tono lo que no es un rechazo del ajuste")

    def test_an_unknown_tone_is_refused_and_one_left_on_disk_counts_as_the_one_she_starts_with(self):
        with self.assertRaises(Fallo) as mal:
            vozpro.entona("cansada")
        self.assertEqual(mal.exception.code, "VOZ_TONO")
        lugar.ajusta(voz_pro={**lugar.ajustes()["voz_pro"], "tono": "cansada"})
        self.assertEqual((vozpro.tono(), vozpro.firmeza()), ("natural", None))

    def test_saving_the_key_again_keeps_the_tone(self):
        vozpro.entona("suave")
        vozpro.guarda_clave(BUENA)
        self.assertEqual(vozpro.tono(), "suave")
        vozpro.entona("")                            # «tal cual» tambien es una eleccion: no vuelve a la de partida
        vozpro.guarda_clave(BUENA)
        self.assertEqual(vozpro.tono(), "")


class NaturalTests(Caso):
    """De partida habla como una persona: relajada, y con lo que LIV escribe dicho como se habla."""

    def setUp(self):
        super().setUp()
        vozpro.guarda_clave(BUENA)
        self.eleven.vistas.clear()

    def dicho(self):
        return [v["cuerpo"] for v in self.eleven.dichas()]

    def test_it_is_the_tone_she_starts_with_relaxed_and_without_holding_the_voice(self):
        self.assertEqual((vozpro.tono(), vozpro.firmeza(), vozpro.estado()["tono"]), ("natural", None, "natural"))
        vozpro.di("¡Hecho! Ya está abierto.")
        self.assertEqual(self.dicho(), [{"text": "[relaxed] Hecho. Ya está abierto.", "model_id": "eleven_v4_turbo",
                                         "language_code": "es"}])

    def test_what_she_writes_for_the_voice_reaches_it_and_her_own_direction_wins(self):
        vozpro.di("[chuckles] Da tiempo de sobra.")
        vozpro.di("Mm… a ver. Listo, [warmly] ya lo tienes.")
        self.assertEqual([c["text"] for c in self.dicho()],
                         ["[chuckles] Da tiempo de sobra.", "[relaxed] Mm… a ver. Listo, [warmly] ya lo tienes."])

    def test_a_model_that_would_say_them_aloud_never_gets_them(self):
        lugar.ajusta(voz_pro={"voz": "v-valeria", "nombre": "Valeria", "modelo": "eleven_flash_v2_5"})
        vozpro.di("[chuckles] Da tiempo de sobra, [warmly] de verdad.")
        self.assertEqual(self.dicho(), [{"text": "Da tiempo de sobra, de verdad.", "model_id": "eleven_flash_v2_5",
                                         "language_code": "es"}])
        self.assertFalse(vozpro.hablada())
        vozpro.prueba()
        self.assertEqual(self.dicho()[-1]["text"], vozpro.MUESTRA)

    def test_as_she_is_keeps_the_directions_only_for_a_voice_that_plays_them(self):
        vozpro.entona("")
        vozpro.di("[chuckles] ¡Vale!")
        lugar.ajusta(voz_pro={**lugar.ajustes()["voz_pro"], "modelo": "eleven_flash_v2_5"})
        vozpro.di("[chuckles] ¡Vale!")
        self.assertEqual([c["text"] for c in self.dicho()], ["[chuckles] ¡Vale!", "¡Vale!"])

    def test_the_sample_is_said_the_way_a_person_talks(self):
        vozpro.prueba()
        self.assertEqual(self.dicho()[0]["text"], "[relaxed] " + vozpro.MUESTRA_VIVA)
        self.assertIn("[chuckles]", vozpro.MUESTRA_VIVA)
        self.assertNotIn("!", vozpro.MUESTRA_VIVA)

    def test_she_writes_like_that_only_when_a_voice_will_play_it(self):
        self.assertTrue(vozpro.hablada())
        for otro in ("", "tranquila", "suave"):
            vozpro.entona(otro)
            self.assertFalse(vozpro.hablada(), otro)
        vozpro.entona("natural")
        self.assertTrue(vozpro.hablada())
        vozpro.ESTADO["sin_tono"] = "ElevenLabs ha rechazado la peticion (422)."
        self.assertFalse(vozpro.hablada())
        vozpro.entona("natural")                     # al elegirlo otra vez se vuelve a intentar
        self.assertTrue(vozpro.hablada())
        vozpro.quita_clave()
        self.assertFalse(vozpro.hablada())

    def test_her_pace_is_the_voice_as_it_is_until_the_slider_is_touched(self):
        self.assertEqual(vozpro.ritmo(), 1.0)
        vozpro.entona("tranquila")
        self.assertEqual(vozpro.ritmo(), 1.15)               # los otros tonos, como siempre
        vozpro.entona("natural")
        lugar.ajusta(velocidad=1.3)
        self.assertEqual(vozpro.ritmo(), 1.3)                # lo que la persona puso en la barra, manda

    def test_without_an_elevenlabs_voice_the_pace_is_the_usual_one(self):
        vozpro.quita_clave()
        self.assertEqual((vozpro.tono(), vozpro.ritmo()), ("natural", 1.15))


class ConsumoTests(Caso):
    def setUp(self):
        super().setUp()
        vozpro.guarda_clave(BUENA)
        self.eleven.vistas.clear()

    def pedidas(self):
        return [v for v in self.eleven.vistas if v["ruta"] == "/v1/user/subscription"]

    def test_it_says_what_elevenlabs_counts_credits_used_the_limit_and_when_they_come_back(self):
        self.assertEqual(vozpro.consumo(), {"usados": 17231, "tope": 100000, "vuelve": 1798761600,
                                            "plan": "creator", "de_mas": 0.0, "moneda": "usd"})
        (una,) = self.pedidas()
        self.assertEqual((una["metodo"], una["clave"], una["cuerpo"]), ("GET", BUENA, None))

    def test_it_is_not_asked_again_at_every_phrase_only_when_it_matters(self):
        vozpro.consumo()
        self.eleven.cuenta = (200, {**CUENTA, "character_count": 17500})
        self.assertEqual(vozpro.consumo()["usados"], 17231)          # la guardada: aun vale
        self.assertEqual(len(self.pedidas()), 1)
        self.assertEqual(vozpro.consumo(fresco=True)["usados"], 17500)   # al colgar se pide de verdad
        self.assertEqual(len(self.pedidas()), 2)
        with mock.patch.object(vozpro, "FRESCO", 0):
            vozpro.consumo()
        self.assertEqual(len(self.pedidas()), 3)

    def test_a_key_that_may_not_see_the_usage_says_which_permission_is_missing(self):
        self.eleven.cuenta = (401, SIN_VER)
        with self.assertRaises(Fallo) as visto:
            vozpro.consumo()
        self.assertEqual(visto.exception.code, "CLAVE_VOZ_PERMISO")
        self.assertIn("user_read", str(visto.exception))
        self.assertIn("API Keys", str(visto.exception))
        self.assertNotIn(BUENA, str(visto.exception))
        # No va a cambiar sola: no se insiste a cada frase, pero al arreglarla se ve en cuanto se pide de verdad.
        with self.assertRaises(Fallo):
            vozpro.consumo()
        self.assertEqual(len(self.pedidas()), 1)
        self.eleven.cuenta = (200, dict(CUENTA))
        self.assertEqual(vozpro.consumo(fresco=True)["usados"], 17231)
        self.assertEqual(vozpro.consumo()["usados"], 17231)

    def test_a_failure_is_not_remembered_as_a_figure(self):
        self.eleven.cuenta = (500, {"detail": "boom"})
        with self.assertRaises(Fallo):
            vozpro.consumo()
        self.eleven.cuenta = (200, dict(CUENTA))
        self.assertEqual(vozpro.consumo()["usados"], 17231)

    def test_an_answer_that_is_not_the_account_is_an_error_not_a_zero(self):
        self.eleven.cuenta = (200, {"hola": 1})
        with self.assertRaises(Fallo) as visto:
            vozpro.consumo()
        self.assertEqual(visto.exception.code, "VOZ_RARA")

    def test_a_free_plan_without_renewal_date_and_odd_values_does_not_break(self):
        self.eleven.cuenta = (200, {"tier": "free", "character_count": "812", "character_limit": 10000,
                                    "next_character_count_reset_unix": None, "current_overage": None, "currency": None})
        self.assertEqual(vozpro.consumo(), {"usados": 812, "tope": 10000, "vuelve": 0, "plan": "free",
                                            "de_mas": 0.0, "moneda": "usd"})

    def test_what_is_owed_beyond_the_plan_is_told(self):
        self.eleven.cuenta = (200, {**CUENTA, "character_count": 104000, "current_overage": {"amount": "1.2"}})
        dicho = vozpro.consumo()
        self.assertEqual((dicho["usados"], dicho["tope"], dicho["de_mas"]), (104000, 100000, 1.2))

    def test_without_a_key_nothing_is_asked(self):
        vozpro.quita_clave()
        with self.assertRaises(Fallo) as visto:
            vozpro.consumo()
        self.assertEqual(visto.exception.code, "VOZ_SIN_CLAVE")
        self.assertEqual(self.pedidas(), [])

    def test_another_key_or_no_key_forgets_the_figure_of_the_old_account(self):
        vozpro.consumo()
        self.eleven.cuenta = (200, {**CUENTA, "character_count": 5})
        vozpro.guarda_clave(BUENA)
        self.assertEqual(vozpro.consumo()["usados"], 5)


class ComprobarTests(Caso):
    def test_without_a_key_it_is_optional_not_a_failure(self):
        from nucleo import comprobar
        bien, detalle = comprobar.voz_pro()
        self.assertTrue(bien)
        self.assertIn("opcional", detalle)
        self.assertEqual(self.eleven.vistas, [])

    def test_with_a_key_it_says_a_real_phrase_and_times_it(self):
        from nucleo import comprobar
        vozpro.guarda_clave(BUENA)
        paso = comprobar.prueba("Voz profesional", comprobar.voz_pro)
        self.assertTrue(paso.bien, paso.detalle)
        self.assertRegex(paso.detalle, r"Valeria · eleven_v4_turbo · una frase en \d+\.\d s, 0 KB")

    def test_a_failure_is_reported_with_what_the_service_said(self):
        from nucleo import comprobar
        vozpro.guarda_clave(BUENA)
        self.eleven.falla = (401, {"detail": {"status": "quota_exceeded", "message": "You have 0 credits remaining."}})
        paso = comprobar.prueba("Voz profesional", comprobar.voz_pro)
        self.assertFalse(paso.bien)
        self.assertIn("0 credits remaining", paso.detalle)


class EnElServidorTests(CasoServidor):
    def setUp(self):
        super().setUp()
        self.eleven = con_eleven(self)

    def test_saving_the_key_gives_the_voices_and_never_the_key(self):
        self.abre()
        codigo, _, crudo = self.pide("/api/voz_clave", {"clave": BUENA})
        dicho = json.loads(crudo)
        self.assertEqual(codigo, 200)
        self.assertEqual(dicho["voz_pro"]["nombre"], "Valeria")
        self.assertEqual(len(dicho["voces"]), 4)
        self.assertNotIn(BUENA.encode(), crudo)
        self.assertNotIn(BUENA.encode(), self.pide("/api/estado")[2])

    def test_the_usage_comes_through_the_door_without_the_key(self):
        self.abre()
        self.assertEqual(self.pide("/api/voz_consumo")[0], 409)          # sin clave no hay cuenta que dar
        self.pide("/api/voz_clave", {"clave": BUENA})
        codigo, _, crudo = self.pide("/api/voz_consumo", {"fresco": True})
        self.assertEqual(codigo, 200, crudo)
        self.assertEqual(json.loads(crudo)["usados"], 17231)
        self.assertNotIn(BUENA.encode(), crudo)
        self.eleven.cuenta = (401, SIN_VER)
        codigo, _, crudo = self.pide("/api/voz_consumo", {"fresco": True})
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (403, "CLAVE_VOZ_PERMISO"))

    def test_a_bad_key_comes_back_as_an_error_the_window_can_show(self):
        self.abre()
        codigo, _, crudo = self.pide("/api/voz_clave", {"clave": "sk_" + "9" * 40})
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (401, "CLAVE_VOZ_MALA"))
        self.assertFalse(json.loads(self.pide("/api/estado")[2])["voz_pro"]["clave"])

    def test_the_sample_comes_back_as_mp3(self):
        self.abre()
        self.pide("/api/voz_clave", {"clave": BUENA})
        codigo, cabeceras, crudo = self.pide("/api/voz_prueba", {"voz": "v-hombre"})
        self.assertEqual((codigo, cabeceras["Content-Type"], crudo), (200, "audio/mpeg", MP3))

    def test_choosing_and_removing(self):
        self.abre()
        self.pide("/api/voz_clave", {"clave": BUENA})
        self.assertEqual(json.loads(self.pide("/api/voz_elige", {"voz": "v-hombre"})[2])["voz_pro"]["nombre"], "Mateo")
        self.assertEqual(json.loads(self.pide("/api/voz_tono", {"tono": "tranquila"})[2])["voz_pro"]["tono"], "tranquila")
        codigo, _, crudo = self.pide("/api/voz_tono", {"tono": "dormida"})
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (400, "VOZ_TONO"))
        self.assertEqual(len(json.loads(self.pide("/api/voz_voces")[2])["voces"]), 4)
        self.assertFalse(json.loads(self.pide("/api/voz_quita")[2])["voz_pro"]["activa"])

    def test_the_professional_voice_speaks_first_whatever_the_mode(self):
        vozpro.guarda_clave(BUENA)
        for modo in ("linea", "local"):
            lugar.ajusta(modo=modo)
            self.assertEqual(servidor.Sentidos().di("hola"), MP3)

    def test_if_it_fails_online_the_window_speaks(self):
        vozpro.guarda_clave(BUENA)
        lugar.ajusta(modo="linea")
        self.eleven.falla = (500, {"detail": "boom"})
        self.assertIsNone(servidor.Sentidos().di("hola"))

    def test_if_it_fails_on_this_pc_the_engine_of_the_pc_speaks(self):
        from sentidos import voice
        vozpro.guarda_clave(BUENA)
        lugar.ajusta(modo="local")
        self.eleven.falla = (500, {"detail": "boom"})
        wav = lugar.AGENTE / "frase.wav"
        wav.write_bytes(b"RIFFdelpc")
        with mock.patch.object(voice, "say", lambda texto, wait=True: {"wav": str(wav), "seconds": 1, "where": "cuda"}):
            self.assertEqual(servidor.Sentidos().di("hola"), b"RIFFdelpc")

    def test_a_turn_with_it_sends_each_phrase_as_audio_of_the_right_kind(self):
        from tests.apoyo import respuesta
        vozpro.guarda_clave(BUENA)
        lugar.ajusta(modo="linea")
        self.abre(respuesta([{"type": "text", "text": "Son las cinco."}]), sentidos=servidor.Sentidos())
        codigo, _, crudo = self.pide("/api/turno", {"texto": "qué hora es"})
        eventos = [json.loads(linea) for linea in crudo.decode().splitlines() if linea.strip()]
        voces = [e for e in eventos if e["t"] == "voz"]
        self.assertEqual(len(voces), 1, eventos)
        self.assertFalse([e for e in eventos if e["t"] == "muda"])
        codigo, cabeceras, audio = self.pide("/api/voz", {"n": voces[0]["n"]})
        self.assertEqual((cabeceras["Content-Type"], audio), ("audio/mpeg", MP3))
        self.assertEqual(self.eleven.dichas()[0]["cuerpo"]["text"], "[relaxed] Son las cinco.")


if __name__ == "__main__":
    unittest.main()
