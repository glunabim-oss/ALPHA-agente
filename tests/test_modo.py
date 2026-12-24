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
        esperas = []
        def dice(texto, wait=True):
            esperas.append(wait)
            return {"wav": str(audio), "seconds": 1, "where": "cuda"}
        with mock.patch.object(voice, "say", dice), \
             mock.patch.object(voice, "rest_after", lambda: self.fail("en este PC la voz no descansa: no hay otra buena")):
            self.assertEqual(servidor.Sentidos().di("hola"), b"RIFFvoz")
        self.assertEqual(esperas, [True], "en este PC se espera a la voz: no hay otra buena")

    def test_online_with_the_voice_of_this_pc_the_engine_speaks_without_making_anyone_wait(self):
        """Escuchar en línea y hablar con la voz de aquí: el oído no carga la gráfica."""
        from sentidos import voice
        lugar.ajusta(modo="linea", voz_pc=True)
        audio = lugar.AGENTE / "frase.wav"
        audio.write_bytes(b"RIFFmia")
        esperas = []
        def dice(texto, wait=True):
            esperas.append(wait)
            return {"wav": str(audio), "seconds": 1, "where": "cuda"}
        descansos = []
        with mock.patch.object(voice, "say", dice), mock.patch.object(voice, "rest_after", lambda: descansos.append(1)):
            self.assertEqual(servidor.Sentidos().di("hola"), b"RIFFmia")
            # Si aún está cargando no se espera: la ventana tiene su voz en línea.
            self.assertEqual(esperas, [False])
            # Y cada frase aplaza el descanso: tras un rato callada suelta la gráfica.
            self.assertEqual(descansos, [1])
            with mock.patch.object(voice, "say", lambda texto, wait=True: None):
                self.assertIsNone(servidor.Sentidos().di("hola"))

    def test_online_with_the_voice_of_this_pc_only_the_voice_is_loaded(self):
        from sentidos import voice
        lugar.ajusta(modo="linea", voz_pc=True)
        hecho = []
        with mock.patch.object(voice, "warm_voice", lambda: hecho.append("voz") or True), \
             mock.patch.object(voice, "rest_after", lambda: hecho.append("descanso")), \
             mock.patch.object(voice, "start_hearing", lambda *a: hecho.append("oido")):
            servidor.Sentidos().calienta()
        self.assertEqual(hecho, ["voz", "descanso"])
        lugar.ajusta(voz_pc=False)
        hecho.clear()
        with mock.patch.object(voice, "warm_voice", lambda: hecho.append("voz")):
            servidor.Sentidos().calienta()
        self.assertEqual(hecho, [], "en línea y sin pedirlo no se carga nada")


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

    def test_asking_for_the_voice_of_this_pc_loads_it_and_dropping_it_lets_go(self):
        self.abre()
        self.pide("/api/modo", {"modo": "linea"})
        hecho = []
        self.alpha.sentidos.recarga = lambda: hecho.append("recarga")
        self.alpha.sentidos.cierra = lambda: hecho.append("cierra")
        self.assertFalse(json.loads(self.pide("/api/estado")[2])["voz_pc"])
        dicho = json.loads(self.pide("/api/voz_pc", {"usar": True})[2])
        self.assertTrue(dicho["voz_pc"])
        self.assertTrue(lugar.voz_pc())
        self.assertEqual(hecho, ["recarga"])
        dicho = json.loads(self.pide("/api/voz_pc", {"usar": False})[2])
        self.assertFalse(dicho["voz_pc"])
        self.assertEqual(hecho, ["recarga", "cierra"], "al quitarla no soltó la gráfica")

    def test_dropping_the_voice_of_this_pc_in_this_pc_mode_keeps_the_engines(self):
        self.abre()
        with mock.patch.object(instala, "automatica", lambda *a, **k: False):
            self.pide("/api/modo", {"modo": "local"})
        hecho = []
        self.alpha.sentidos.cierra = lambda: hecho.append("cierra")
        self.pide("/api/voz_pc", {"usar": False})
        self.assertEqual(hecho, [], "en este PC el oído y la voz siguen haciendo falta")

    def test_the_speaking_pace_starts_brisk_and_is_remembered_within_limits(self):
        self.abre()
        # De partida, algo más deprisa que la voz tal cual: al natural suena a lectura.
        self.assertEqual(json.loads(self.pide("/api/estado")[2])["velocidad"], 1.15)
        self.assertEqual(json.loads(self.pide("/api/velocidad", {"valor": 1.3})[2])["velocidad"], 1.3)
        self.assertEqual(lugar.ajustes()["velocidad"], 1.3)
        self.assertEqual(json.loads(self.pide("/api/velocidad", {"valor": 9})[2])["velocidad"], 1.6)
        self.assertEqual(json.loads(self.pide("/api/velocidad", {"valor": 0.1})[2])["velocidad"], 0.8)
        codigo, _, crudo = self.pide("/api/velocidad", {"valor": "rápida"})
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (400, "VELOCIDAD_RARA"))
        self.assertEqual(lugar.velocidad(), 0.8, "un valor que no vale cambió lo guardado")

    def test_a_broken_saved_pace_falls_back_to_the_default(self):
        lugar.ajusta(velocidad="deprisa")
        self.assertEqual(lugar.velocidad(), 1.15)
        lugar.ajusta(velocidad=float("nan"))
        self.assertEqual(lugar.velocidad(), 1.15)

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
