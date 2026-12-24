"""El tiempo: lo unico de los paneles que sale del PC.

Lo que se vigila: que sin ciudad no se le pide nada a nadie; que al servicio van
las coordenadas de la ciudad y nada mas; que una respuesta rara no rompe la
ventana; que un fallo no hace que se le insista sin parar; y que la ciudad no
llega a Claude salvo cuando se le pregunta por el tiempo.
"""
import json
import threading
import time
import unittest
import urllib.error
import urllib.parse
from unittest import mock

from nucleo import comprobar, herramientas, lugar, tablero, tiempo
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba

# Una respuesta de verdad de Open-Meteo (Madrid, 24 de diciembre de 2026), tal como llego.
REAL = json.loads('''{"latitude": 40.39599, "longitude": -3.6793447, "generationtime_ms": 1.48, "utc_offset_seconds": 3600,
 "timezone": "Europe/Madrid", "timezone_abbreviation": "GMT+1", "elevation": 667.0,
 "current_units": {"time": "iso8601", "interval": "seconds", "temperature_2m": "°C", "apparent_temperature": "°C",
                   "is_day": "", "weather_code": "wmo code", "wind_speed_10m": "km/h"},
 "current": {"time": "2026-12-24T12:00", "interval": 900, "temperature_2m": 8.0, "apparent_temperature": 5.9,
             "is_day": 1, "weather_code": 0, "wind_speed_10m": 3.7},
 "daily_units": {"time": "iso8601", "weather_code": "wmo code", "temperature_2m_max": "°C", "temperature_2m_min": "°C",
                 "precipitation_probability_max": "%"},
 "daily": {"time": ["2026-12-24", "2026-12-25", "2026-12-26", "2026-12-27"], "weather_code": [45, 1, 1, 45],
           "temperature_2m_max": [12.8, 13.8, 13.4, 11.8], "temperature_2m_min": [1.4, 0.9, 1.4, 0.0],
           "precipitation_probability_max": [0, 0, 0, 5]}}''')
# Y una de la busqueda de ciudades, tambien de verdad.
CIUDADES = {"results": [
    {"name": "Santiago de Chile", "admin1": "Región Metropolitana de Santiago de Chile", "country": "Chile",
     "latitude": -33.45694, "longitude": -70.64827, "population": 4837295},
    {"name": "Santiago", "admin1": "Valle del Cagayán", "country": "Filipinas", "latitude": 16.68808, "longitude": 121.5487},
    {"name": "Luxemburgo", "admin1": "Luxemburgo", "country": "Luxemburgo", "latitude": 49.61167, "longitude": 6.13},
    {"name": "Sin sitio", "country": "Ninguno"}, {"name": "", "latitude": 1, "longitude": 1}, "esto no es un sitio",
    {"name": "Fuera del mapa", "latitude": 123.0, "longitude": 5.0}]}


class Respuesta:
    def __init__(self, cuerpo):
        self.cuerpo = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode("utf-8")

    def read(self, tope=-1):
        return self.cuerpo[:tope] if tope and tope > 0 else self.cuerpo

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def espera(self, cumple, plazo=3.0):
        tope = time.monotonic() + plazo
        while time.monotonic() < tope:
            visto = tiempo.visto()
            if cumple(visto):
                return visto
            time.sleep(0.01)
        self.fail(f"no ha llegado a tiempo: {tiempo.visto()}")


class LeerTests(Caso):
    def test_a_real_answer_is_read(self):
        visto = tiempo.de_pronostico(REAL)
        self.assertEqual({k: v for k, v in visto.items() if k != "dias"},
                         {"grados": 8, "dice": "despejado", "dibujo": "sol", "siente": 6, "viento": 4})
        self.assertEqual(visto["dias"][0], {"fecha": "2026-12-24", "max": 13, "min": 1, "dice": "niebla",
                                            "dibujo": "niebla", "lluvia": 0})
        self.assertEqual([d["fecha"] for d in visto["dias"]], ["2026-12-24", "2026-12-25", "2026-12-26", "2026-12-27"])
        self.assertEqual(visto["dias"][3]["lluvia"], 5)

    def test_at_night_the_sun_is_a_moon(self):
        noche = {"current": {**REAL["current"], "is_day": 0}}
        self.assertEqual(tiempo.de_pronostico(noche)["dibujo"], "luna")
        llueve = {"current": {**REAL["current"], "is_day": 0, "weather_code": 63}}
        self.assertEqual((tiempo.de_pronostico(llueve)["dice"], tiempo.de_pronostico(llueve)["dibujo"]), ("lluvia", "lluvia"))

    def test_an_answer_with_holes_shows_what_it_has(self):
        visto = tiempo.de_pronostico({"current": {"temperature_2m": -3.4, "weather_code": 1234},
                                      "daily": {"time": ["2026-12-24", "2026-12-25", 7],
                                                "temperature_2m_max": [5, None, 9], "temperature_2m_min": [1, 2]}})
        self.assertEqual(visto, {"grados": -3, "dice": "", "dibujo": "", "dias": [{"fecha": "2026-12-24", "max": 5, "min": 1}]})
        self.assertEqual(tiempo.de_pronostico({"current": {"temperature_2m": 20}})["dias"], [])

    def test_an_answer_without_the_temperature_is_no_answer(self):
        for rara in (None, [], "hola", {}, {"current": None}, {"current": {}}, {"current": {"temperature_2m": "frío"}},
                     {"current": {"temperature_2m": float("nan")}}, {"current": {"temperature_2m": True}},
                     {"current": {"temperature_2m": 9e9}}, {"error": True, "reason": "Daily API request limit exceeded."}):
            self.assertIsNone(tiempo.de_pronostico(rara), rara)

    def test_every_code_in_the_table_has_words_and_a_drawing(self):
        dibujos = {"sol", "claros", "nubes", "niebla", "lluvia", "nieve", "tormenta"}
        for codigo, (dice, dibujo) in tiempo.CODIGOS.items():
            self.assertTrue(dice and dice == dice.lower(), codigo)
            self.assertIn(dibujo, dibujos, codigo)
        # Los que documenta Open-Meteo, todos.
        self.assertEqual(sorted(tiempo.CODIGOS), [0, 1, 2, 3, 45, 48, 51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 71, 73, 75,
                                                  77, 80, 81, 82, 85, 86, 95, 96, 97, 99])


class RedTests(Caso):
    """Lo que de verdad se manda, mirando la peticion que saldria."""

    def setUp(self):
        super().setUp()
        self.vistas = []
        parche = mock.patch.object(tiempo, "_pide", self._de_verdad)      # la de verdad, que casa_de_prueba tapa
        parche.start()
        self.addCleanup(parche.stop)

    _de_verdad = staticmethod(tiempo._pide)

    def abre(self, contesta):
        def urlopen(peticion, timeout=None):
            self.vistas.append((peticion.full_url, dict(peticion.header_items()), timeout))
            if isinstance(contesta, Exception):
                raise contesta
            return Respuesta(contesta)
        parche = mock.patch.object(tiempo.urllib.request, "urlopen", urlopen)
        parche.start()
        self.addCleanup(parche.stop)

    def test_the_forecast_request_carries_coordinates_and_nothing_else(self):
        self.abre(REAL)
        tiempo.pon("Madrid", 40.4165, -3.70256)
        donde = tiempo.sitio()
        self.assertEqual(tiempo.de_pronostico(tiempo.pronostico(donde["lat"], donde["lon"]))["grados"], 8)
        url, cabeceras, plazo = self.vistas[0]
        partes = urllib.parse.urlsplit(url)
        self.assertEqual((partes.scheme, partes.netloc, partes.path), ("https", "api.open-meteo.com", "/v1/forecast"))
        campos = dict(urllib.parse.parse_qsl(partes.query))
        self.assertEqual(set(campos), {"latitude", "longitude", "current", "daily", "timezone", "forecast_days"})
        self.assertEqual((campos["latitude"], campos["longitude"]), ("40.42", "-3.7"), "redondeadas: la ciudad, no una casa")
        self.assertNotIn("Madrid", url)
        self.assertEqual(cabeceras.get("User-agent"), "ALPHA")
        self.assertEqual(set(cabeceras), {"Accept", "User-agent"})
        self.assertEqual(plazo, tiempo.PLAZO)

    def test_searching_sends_only_the_name_typed(self):
        self.abre(CIUDADES)
        hallados = tiempo.busca("  santiago   ")
        campos = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.vistas[0][0]).query))
        self.assertEqual(urllib.parse.urlsplit(self.vistas[0][0]).netloc, "geocoding-api.open-meteo.com")
        self.assertEqual(campos, {"name": "santiago", "count": "6", "language": "es", "format": "json"})
        self.assertEqual(hallados, [
            {"nombre": "Santiago de Chile", "zona": "Región Metropolitana de Santiago de Chile · Chile", "lat": -33.46, "lon": -70.65},
            {"nombre": "Santiago", "zona": "Valle del Cagayán · Filipinas", "lat": 16.69, "lon": 121.55},
            {"nombre": "Luxemburgo", "zona": "", "lat": 49.61, "lon": 6.13}])

    def test_a_name_that_is_not_one_is_not_sent(self):
        self.abre(CIUDADES)
        for malo in ("", " ", "a", None, "x" * 61):
            with self.assertRaises(Fallo) as fallo:
                tiempo.busca(malo)
            self.assertEqual(fallo.exception.code, "TIEMPO_CIUDAD")
        self.assertEqual(self.vistas, [])

    def test_no_city_with_that_name_is_an_empty_list(self):
        self.abre({"generationtime_ms": 0.4})
        self.assertEqual(tiempo.busca("Xqzzy"), [])

    def test_every_failure_has_words_a_person_can_read(self):
        casos = ((urllib.error.HTTPError("u", 429, "Too Many", {}, None), "TIEMPO_TOPE"),
                 (urllib.error.HTTPError("u", 500, "x", {}, None), "TIEMPO_FALLO"),
                 (urllib.error.URLError("sin red"), "TIEMPO_SIN_RED"), (TimeoutError(), "TIEMPO_SIN_RED"),
                 (b"<html>no soy JSON</html>", "TIEMPO_RARO"), (b"[1, 2]", "TIEMPO_RARO"), (b"\xff\xfe", "TIEMPO_RARO"))
        for contesta, codigo in casos:
            with mock.patch.object(tiempo.urllib.request, "urlopen",
                                   side_effect=contesta if isinstance(contesta, Exception) else None,
                                   return_value=None if isinstance(contesta, Exception) else Respuesta(contesta)):
                with self.assertRaises(Fallo) as fallo:
                    tiempo.pronostico(40.42, -3.7)
            self.assertEqual(fallo.exception.code, codigo, contesta)
            self.assertNotIn("Traceback", str(fallo.exception))


class CiudadTests(Caso):
    def test_without_a_city_nobody_is_asked_anything(self):
        # casa_de_prueba hace que cualquier salida a internet reviente: aqui no debe haber ninguna.
        self.assertIsNone(tiempo.sitio())
        self.assertIsNone(tiempo.visto())
        self.assertIsNone(tablero.vivo()["tiempo"])
        self.assertIsNone(tiempo.ESTADO.hilo)
        self.assertEqual(comprobar.el_tiempo(), (True, "sin ciudad puesta: no se le pide nada a nadie"))

    def test_the_city_is_kept_rounded_and_can_be_forgotten(self):
        self.assertEqual(tiempo.pon("  Santiago   de Chile ", "-33.45694", -70.64827),
                         {"nombre": "Santiago de Chile", "lat": -33.46, "lon": -70.65})
        self.assertEqual(lugar.ajustes()["tiempo"], {"nombre": "Santiago de Chile", "lat": -33.46, "lon": -70.65})
        self.assertEqual(tiempo.sitio()["nombre"], "Santiago de Chile")
        with mock.patch.object(tiempo, "pronostico", return_value=REAL):
            self.espera(lambda v: "grados" in v)
        tiempo.quita()
        self.assertIsNone(lugar.ajustes()["tiempo"])
        self.assertIsNone(tiempo.visto())
        self.assertIsNone(tiempo.ESTADO.lectura, "lo leido de la ciudad olvidada no se guarda")

    def test_a_place_that_is_not_one_is_refused(self):
        for malo in (("Madrid", "norte", 3), ("Madrid", None, None), ("", 40, -3), ("Madrid", 91, 0), ("Madrid", 0, 181),
                     ("Madrid", float("nan"), 0), ("   ", 1, 1)):
            with self.assertRaises(Fallo, msg=malo) as fallo:
                tiempo.pon(*malo)
            self.assertEqual(fallo.exception.code, "TIEMPO_SITIO")
        self.assertNotIn("tiempo", lugar.ajustes())

    def test_broken_settings_mean_no_city(self):
        for roto in ("Madrid", 7, [], {"nombre": "Madrid"}, {"nombre": "Madrid", "lat": "x", "lon": 1},
                     {"nombre": "", "lat": 1, "lon": 1}, {"lat": 400, "lon": 1, "nombre": "x"}):
            lugar.ajusta(tiempo=roto)
            self.assertIsNone(tiempo.sitio(), roto)
            self.assertIsNone(tiempo.visto(), roto)


class PanelTests(Caso):
    def setUp(self):
        super().setUp()
        tiempo.pon("Madrid", 40.42, -3.7)
        self.pedidos = []

    def sirve(self, *contesta):
        cola = list(contesta)

        def pronostico(lat, lon):
            self.pedidos.append((lat, lon))
            ahora = cola.pop(0) if len(cola) > 1 else cola[0]
            if isinstance(ahora, Exception):
                raise ahora
            return ahora
        parche = mock.patch.object(tiempo, "pronostico", pronostico)
        parche.start()
        self.addCleanup(parche.stop)

    def test_first_it_waits_then_it_shows_the_forecast_and_does_not_ask_again(self):
        self.sirve(REAL)
        primero = tiempo.visto()
        self.assertEqual(primero["lugar"], "Madrid")
        self.assertTrue(primero.get("espera") or "grados" in primero)
        visto = self.espera(lambda v: "grados" in v)
        self.assertEqual((visto["grados"], visto["dice"], len(visto["dias"])), (8, "despejado", 4))
        self.assertAlmostEqual(visto["cuando"], time.time(), delta=5)
        for _ in range(30):                               # la ventana pregunta cada dos segundos
            tiempo.visto()
        self.assertEqual(self.pedidos, [(40.42, -3.7)], "un pronostico vale veinte minutos")
        self.assertEqual(tablero.vivo()["tiempo"]["grados"], 8)

    def test_an_old_forecast_is_asked_again_and_shown_meanwhile(self):
        self.sirve(REAL)
        self.espera(lambda v: "grados" in v)
        tiempo.ESTADO.cuando -= tiempo.CADA + 1
        tiempo.ESTADO.intento -= tiempo.REINTENTA + 1
        visto = tiempo.visto()
        self.assertEqual(visto["grados"], 8, "mientras llega el nuevo se ensena el que hay")
        self.espera(lambda v: len(self.pedidos) == 2 and tiempo.ESTADO.hilo is None)

    def test_a_failure_is_said_and_not_retried_at_once(self):
        self.sirve(Fallo("No hay conexión con el servicio del tiempo. Comprueba internet.", "TIEMPO_SIN_RED", 503))
        visto = self.espera(lambda v: "fallo" in v)
        self.assertIn("No hay conexión", visto["fallo"])
        self.assertNotIn("grados", visto)
        for _ in range(30):
            tiempo.visto()
        self.assertEqual(len(self.pedidos), 1)
        self.assertEqual(tiempo.ESTADO.espera, tiempo.REINTENTA)

    def test_when_the_service_says_too_many_it_waits_an_hour(self):
        self.sirve(Fallo("demasiado", "TIEMPO_TOPE", 503))
        self.espera(lambda v: "fallo" in v)
        self.assertEqual(tiempo.ESTADO.espera, tiempo.TOPE)
        tiempo.ESTADO.intento -= tiempo.REINTENTA + 1     # pasados tres minutos sigue sin insistir
        tiempo.visto()
        self.assertEqual(len(self.pedidos), 1)

    def test_a_strange_answer_or_a_crash_is_a_failure_not_an_exception(self):
        self.sirve({"error": True, "reason": "Daily API request limit exceeded."})
        self.assertIn("no entiendo", self.espera(lambda v: "fallo" in v)["fallo"])
        tiempo.pon("Sevilla", 37.39, -5.99)
        with mock.patch.object(tiempo, "pronostico", side_effect=RuntimeError("algo interno")):
            visto = self.espera(lambda v: v["lugar"] == "Sevilla" and "fallo" in v)
        self.assertEqual(visto["fallo"], "No he podido leer el tiempo.")

    def test_a_forecast_after_a_failure_wins_and_a_failure_after_a_forecast_keeps_it(self):
        self.sirve(Fallo("sin red", "TIEMPO_SIN_RED", 503), REAL, Fallo("sin red", "TIEMPO_SIN_RED", 503))
        self.espera(lambda v: "fallo" in v)
        tiempo.ESTADO.intento -= tiempo.REINTENTA + 1
        self.assertEqual(self.espera(lambda v: "grados" in v).get("fallo"), None)
        tiempo.ESTADO.cuando -= tiempo.CADA + 1
        tiempo.ESTADO.intento -= tiempo.REINTENTA + 1
        self.espera(lambda v: len(self.pedidos) == 3 and tiempo.ESTADO.hilo is None)
        self.assertEqual(tiempo.visto()["grados"], 8, "con internet caido se sigue viendo el ultimo")

    def test_a_forecast_too_old_is_not_shown_as_if_it_were_now(self):
        self.sirve(REAL, Fallo("sin red", "TIEMPO_SIN_RED", 503))
        self.espera(lambda v: "grados" in v)
        tiempo.ESTADO.cuando -= tiempo.CADUCA + 1
        tiempo.ESTADO.intento -= tiempo.REINTENTA + 1
        visto = self.espera(lambda v: "grados" not in v and ("fallo" in v or "espera" in v))
        self.assertNotIn("grados", visto)

    def test_changing_the_city_drops_the_old_forecast(self):
        self.sirve(REAL)
        self.espera(lambda v: "grados" in v)
        tiempo.pon("Santiago de Chile", -33.46, -70.65)
        visto = tiempo.visto()
        self.assertEqual(visto["lugar"], "Santiago de Chile")
        self.assertNotIn("grados", visto, "el tiempo de Madrid no es el de Santiago")
        self.espera(lambda v: "grados" in v)
        self.assertEqual(self.pedidos, [(40.42, -3.7), (-33.46, -70.65)])

    def test_the_self_check_asks_only_with_a_city_and_leaves_its_name_out(self):
        self.sirve(REAL)
        bien, detalle = comprobar.el_tiempo()
        self.assertTrue(bien)
        self.assertIn("8 grados, despejado · 4 dias", detalle)
        self.assertNotIn("Madrid", detalle)


class PreguntadoTests(Caso):
    """Lo que lee el modelo cuando la persona pregunta por el tiempo, en vez de buscar en internet."""

    def setUp(self):
        super().setUp()
        self.pedidos = []
        self.mano = herramientas.por_nombre()["tiempo_que_hace"]

    def sirve(self, *contesta):
        cola = list(contesta)

        def pronostico(lat, lon):
            self.pedidos.append((lat, lon))
            ahora = cola.pop(0) if len(cola) > 1 else cola[0]
            if isinstance(ahora, Exception):
                raise ahora
            return ahora
        parche = mock.patch.object(tiempo, "pronostico", pronostico)
        parche.start()
        self.addCleanup(parche.stop)

    def test_without_a_city_it_says_so_and_asks_nobody(self):
        dicho = self.mano.hace({})
        self.assertIn("No hay ninguna ciudad puesta en el panel", dicho)
        self.assertIn("búscalo en internet", dicho)
        self.assertIsNone(tiempo.ESTADO.hilo)

    def test_it_reads_the_forecast_once_and_says_it_in_sentences(self):
        self.sirve(REAL)
        tiempo.pon("Madrid", 40.42, -3.7)
        dicho = self.mano.hace({})
        lineas = dicho.splitlines()
        self.assertRegex(lineas[0], r"^El tiempo en Madrid, leído a las \d\d:\d\d\. Ahora: 8 grados, despejado, "
                                    r"sensación de 6, viento de 4 km/h\.$")
        self.assertEqual(len(lineas), 6)
        self.assertIn("niebla, máxima 13, mínima 1, probabilidad de lluvia 0 %.", lineas[1])
        self.assertIn("domingo 27: niebla, máxima 12, mínima 0, probabilidad de lluvia 5 %.", lineas[4].lower())
        self.assertIn("Open-Meteo", lineas[5])
        for _ in range(5):                                # preguntar otra vez no vuelve a pedir
            self.assertEqual(self.mano.hace({}), dicho)
        self.assertEqual(self.pedidos, [(40.42, -3.7)])
        self.assertEqual(tiempo.visto()["grados"], 8, "y el panel aprovecha lo que se leyó")
        self.assertEqual(len(self.pedidos), 1)

    def test_the_days_are_named_from_today(self):
        hoy = tiempo.date(2026, 12, 24)
        self.assertEqual([tiempo._dia(f, hoy) for f in ("2026-12-24", "2026-12-25", "2026-12-26", "2027-01-01", "ayer")],
                         ["Hoy, jueves 24", "Mañana, viernes 25", "Sábado 26", "Viernes 1", "ayer"])

    def test_it_uses_what_the_panel_already_read(self):
        self.sirve(REAL)
        tiempo.pon("Madrid", 40.42, -3.7)
        self.espera(lambda v: "grados" in v)              # el panel lo leyó
        self.assertIn("8 grados", self.mano.hace({}))
        self.assertEqual(len(self.pedidos), 1)

    def test_it_waits_for_the_panel_instead_of_asking_twice(self):
        suelta, entro = threading.Event(), threading.Event()

        def lento(lat, lon):
            self.pedidos.append((lat, lon))
            entro.set()
            suelta.wait(5)
            return REAL
        tiempo.pon("Madrid", 40.42, -3.7)
        with mock.patch.object(tiempo, "pronostico", lento):
            self.assertTrue(tiempo.visto().get("espera"))     # el panel empieza a pedirlo
            self.assertTrue(entro.wait(3))
            dichos = []
            hilo = threading.Thread(target=lambda: dichos.append(self.mano.hace({})))
            hilo.start()
            time.sleep(0.05)
            self.assertEqual(dichos, [], "espera a que llegue")
            suelta.set()
            hilo.join(5)
        self.assertIn("8 grados", dichos[0])
        self.assertEqual(len(self.pedidos), 1)

    def test_a_failure_is_told_and_not_hammered(self):
        self.sirve(Fallo("No hay conexión con el servicio del tiempo. Comprueba internet.", "TIEMPO_SIN_RED", 503))
        tiempo.pon("Madrid", 40.42, -3.7)
        for _ in range(4):
            with self.assertRaises(Fallo) as fallo:
                self.mano.hace({})
            self.assertEqual(fallo.exception.code, "TIEMPO_NADA")
            self.assertIn("No hay conexión", str(fallo.exception))
        self.assertEqual(len(self.pedidos), 1, "preguntar cuatro veces no es pedir cuatro veces")

    def test_with_the_service_down_an_older_forecast_is_given_as_old(self):
        self.sirve(REAL, Fallo("sin red", "TIEMPO_SIN_RED", 503))
        tiempo.pon("Madrid", 40.42, -3.7)
        self.mano.hace({})
        tiempo.ESTADO.cuando -= tiempo.CADA + tiempo.REINTENTA + 60
        tiempo.ESTADO.intento -= tiempo.REINTENTA + 1
        dicho = self.mano.hace({})
        self.assertIn("8 grados", dicho)
        self.assertIn("no he podido actualizarlo", dicho.splitlines()[0])
        self.assertEqual(len(self.pedidos), 2)
        tiempo.ESTADO.cuando -= tiempo.CADUCA                # y uno caducado ya no se da
        with self.assertRaises(Fallo):
            self.mano.hace({})

    def test_another_city_never_gets_the_old_forecast(self):
        self.sirve(REAL, Fallo("sin red", "TIEMPO_SIN_RED", 503))
        tiempo.pon("Madrid", 40.42, -3.7)
        self.assertIn("Madrid", self.mano.hace({}))
        tiempo.pon("Santiago de Chile", -33.46, -70.65)
        with self.assertRaises(Fallo):
            self.mano.hace({})
        self.assertEqual(self.pedidos, [(40.42, -3.7), (-33.46, -70.65)])

    def test_the_tool_is_marked_as_sending_something_out_and_can_hide_the_name(self):
        self.assertTrue(self.mano.sale, "la ciudad llega a Claude: la pantalla lo marca")
        self.assertFalse(self.mano.permiso)
        self.assertEqual(self.mano.esquema()["input_schema"]["properties"], {})
        self.sirve(REAL)
        tiempo.pon("Villanueva del Trabuco", 37.03, -4.34)
        sin_nombre = tiempo.dicho(nombra=False)
        self.assertIn("8 grados", sin_nombre)
        self.assertNotIn("Trabuco", sin_nombre)
        self.assertNotIn("37.03", sin_nombre + self.mano.hace({}), "las coordenadas no se le dan a nadie")


if __name__ == "__main__":
    unittest.main()
