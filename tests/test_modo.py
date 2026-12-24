"""En línea o en este PC: quién oye y quién habla, y que elegirlo sea de la persona."""
import json
import os
import unittest
from unittest import mock

from nucleo import instala, lugar, servidor
from tests.apoyo import casa_de_prueba
from tests.test_servidor import Caso as CasoServidor


class ModoTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        parche = mock.patch.dict(os.environ)
        parche.start()
        self.addCleanup(parche.stop)
        os.environ.pop("ALPHA_MODO", None)

    def test_nobody_chooses_for_the_person(self):
        # Sin elegir no es ni lo uno ni lo otro: la pantalla pregunta.
        self.assertEqual(lugar.modo(), "")

    def test_what_was_chosen_is_remembered(self):
        lugar.ajusta(modo="linea")
        self.assertEqual(lugar.modo(), "linea")

    def test_rubbish_in_the_settings_counts_as_not_chosen(self):
        lugar.ajusta(modo="telepatia")
        self.assertEqual(lugar.modo(), "")

    def test_the_environment_can_force_it(self):
        lugar.ajusta(modo="linea")
        os.environ["ALPHA_MODO"] = "local"
        self.assertEqual(lugar.modo(), "local")

    def test_online_nothing_of_this_pc_is_loaded_or_asked_to_speak(self):
        """Ni se carga el oído ni la voz, ni se toca el módulo que los lanza."""
        import sys
        for elegido in ("", "linea"):
            lugar.ajusta(modo=elegido)
            with mock.patch.dict(sys.modules, {"sentidos.voice": None}):   # importarlo sería un error
                sentidos = servidor.Sentidos()
                sentidos.calienta()
                self.assertIsNone(sentidos.di("hola"))

    def test_on_this_pc_the_engine_is_asked(self):
        from sentidos import voice
        lugar.ajusta(modo="local")
        audio = lugar.AGENTE / "frase.wav"
        audio.write_bytes(b"RIFFvoz")
        with mock.patch.object(voice, "say", lambda texto: {"wav": str(audio), "seconds": 1, "where": "cuda"}):
            self.assertEqual(servidor.Sentidos().di("hola"), b"RIFFvoz")


class RutaTests(CasoServidor):
    def test_the_state_says_the_mode(self):
        self.abre()
        self.assertEqual(json.loads(self.pide("/api/estado")[2])["modo"], "")

    def test_choosing_online_saves_it_and_lets_go_of_the_engines(self):
        self.abre()
        cerrados = []
        self.alpha.sentidos.cierra = lambda: cerrados.append(1)
        with mock.patch.object(instala, "automatica", lambda *a, **k: self.fail("instaló algo en línea")):
            codigo, _, crudo = self.pide("/api/modo", {"modo": "linea"})
        self.assertEqual((codigo, json.loads(crudo)["modo"]), (200, "linea"))
        self.assertEqual(lugar.modo(), "linea")
        self.assertEqual(cerrados, [1], "no soltó los motores: seguirían cargando el PC")

    def test_choosing_this_pc_installs_what_is_missing(self):
        self.abre()
        pedidas = []
        with mock.patch.object(instala, "automatica", lambda *a, **k: pedidas.append(1) or True):
            self.pide("/api/modo", {"modo": "local"})
        self.assertEqual((lugar.modo(), pedidas), ("local", [1]))

    def test_choosing_this_pc_with_everything_installed_loads_the_engines(self):
        self.abre()
        cargas = []
        self.alpha.sentidos.recarga = lambda: cargas.append(1)
        with mock.patch.object(instala, "automatica", lambda *a, **k: False):
            self.pide("/api/modo", {"modo": "local"})
        self.assertEqual(cargas, [1])

    def test_the_browser_voice_the_person_chose_is_remembered(self):
        self.abre()
        self.assertEqual(json.loads(self.pide("/api/estado")[2])["voz_navegador"], "")
        nombre = "Microsoft Catalina Online (Natural) - Spanish (Chile)"
        dicho = json.loads(self.pide("/api/voz_navegador", {"nombre": nombre})[2])
        self.assertEqual(dicho["voz_navegador"], nombre)
        self.assertEqual(lugar.ajustes()["voz_navegador"], nombre)
        self.pide("/api/voz_navegador", {"nombre": ""})          # vacío: vuelve a elegir ALPHA
        self.assertEqual(json.loads(self.pide("/api/estado")[2])["voz_navegador"], "")

    def test_a_mode_that_does_not_exist_is_refused(self):
        self.abre()
        codigo, _, crudo = self.pide("/api/modo", {"modo": "nube"})
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (400, "MODO_RARO"))
        self.assertEqual(lugar.modo(), "")


if __name__ == "__main__":
    unittest.main()
