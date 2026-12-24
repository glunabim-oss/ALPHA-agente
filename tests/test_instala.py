"""ALPHA se instala sola el oído: lo que hace falta, en segundo plano, y diciendo cómo va."""
import sys
import textwrap
import time
import unittest
from unittest import mock

from nucleo import instala, lugar, maquina
from tests.apoyo import casa_de_prueba

SIN_TARJETA = {"cpu": "Intel Core i3", "nucleos": 4, "ram_gb": 8.0, "graficas": []}
CON_TARJETA = {"cpu": "Intel Core i5", "nucleos": 6, "ram_gb": 24.0,
               "graficas": [{"nombre": "NVIDIA GeForce RTX 3060", "nvidia": True, "vram_mb": 12288}]}


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        self.equipo = SIN_TARJETA
        self.hay = {"oido": False, "oidos": [], "cuda": False, "voz_natural": False}
        self.dicho = []
        for nombre, falso in (("mira", lambda de_nuevo=False: self.equipo), ("instalado", lambda: dict(self.hay))):
            parche = mock.patch.object(maquina, nombre, falso)
            parche.start()
            self.addCleanup(parche.stop)
        instala.ESTADO.update(activa=False, que="", linea="", empezo=0.0, error="", acabo="")
        self.addCleanup(lambda: instala.ESTADO.update(activa=False, error="", acabo=""))

    def instalador(self, guion: str):
        """Pone en lugar de PREPARAR_VOZ.cmd un programa que hace lo que diga el guion."""
        ruta = lugar.AGENTE.parent / "instalador_de_prueba.py"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(textwrap.dedent(guion), encoding="utf-8")
        parche = mock.patch.object(instala, "ORDEN", [sys.executable, "-I", str(ruta)])
        parche.start()
        self.addCleanup(parche.stop)

    def espera(self, segundos=20):
        limite = time.monotonic() + segundos
        while instala.ESTADO["activa"] and time.monotonic() < limite:
            time.sleep(0.02)
        self.assertFalse(instala.ESTADO["activa"], "la instalación no acaba")


class SolaTests(Caso):
    def test_it_installs_what_is_missing_and_says_how_it_goes(self):
        self.instalador("""
            import os, sys, time
            print("Collecting faster-whisper==1.2.1", flush=True)
            print("sin voz natural:", os.environ.get("ALPHA_SIN_VOZ_NATURAL"), "- sin preguntas:", os.environ.get("ALPHA_SIN_PREGUNTAS"), flush=True)
            sys.stdout.write("bajando 10%\\rbajando 55%\\rbajando 100%\\n"); sys.stdout.flush()
            time.sleep(0.4)
            print("Oido listo.", flush=True)
        """)
        orden = []
        vistas = set()

        def despues():
            orden.append("despues")
        self.assertTrue(instala.empieza(False, lambda: orden.append("antes"), despues, self.dicho.append))
        self.assertFalse(instala.empieza(False), "arrancó dos instalaciones a la vez")
        while instala.ESTADO["activa"]:
            vistas.add(instala.estado()["linea"])
            if instala.ESTADO["linea"] == "bajando 100%":
                self.hay.update(oido=True, oidos=["small"])        # el instalador «ha instalado» el oído
            time.sleep(0.01)
        self.assertEqual(orden, ["antes", "despues"], "se suelta el oído antes y se recarga después")
        self.assertEqual(instala.estado(), {"activa": False, "que": "el oído", "linea": "", "minutos": 0,
                                           "error": "", "acabo": "el oído"})
        self.assertIn("bajando 100%", vistas, "el progreso de pip (con retornos de carro) no se ve")
        self.assertIn("Instalando el oído para este PC", self.dicho[0])
        self.assertEqual(self.dicho[-1], "Instalacion terminada: el oído.")
        apunte = (lugar.AGENTE / "instalacion.txt").read_text(encoding="utf-8")
        self.assertIn("sin voz natural: 1 - sin preguntas: 1", apunte, "bajaría 9 GB sin que nadie lo pida")

    def test_a_failed_install_says_why_and_leaves_the_log(self):
        self.instalador("""
            import sys
            print("ERROR: Could not find a version that satisfies the requirement faster-whisper", flush=True)
            sys.exit(1)
        """)
        instala.empieza(False, dice=self.dicho.append)
        self.espera()
        dicho = instala.estado()
        self.assertIn("No se ha podido instalar el oído: ERROR: Could not find a version", dicho["error"])
        self.assertEqual(dicho["acabo"], "")
        self.assertTrue(any("instalacion.txt" in d for d in self.dicho))

    def test_an_installer_that_ends_well_but_installs_nothing_is_a_failure(self):
        self.instalador('print("todo bien", flush=True)')
        instala.empieza(False, dice=self.dicho.append)
        self.espera()
        self.assertIn("ha terminado sin instalarlo", instala.estado()["error"])

    def test_nothing_missing_means_nothing_starts(self):
        self.hay.update(oido=True, oidos=["small"])
        self.assertFalse(instala.empieza(False, dice=self.dicho.append))
        self.assertEqual(self.dicho, [])

    def test_the_natural_voice_is_never_downloaded_unasked(self):
        # Una tarjeta que puede con todo y con solo la voz natural por instalar: 9 GB.
        self.equipo = CON_TARJETA
        self.hay.update(oido=True, oidos=["small", "medium"], cuda=True)
        self.assertEqual(instala.pendiente(), ["voz"])
        self.assertFalse(instala.empieza(False, dice=self.dicho.append), "empezó a bajar la voz natural sola")
        self.instalador("""
            import os
            print("sin voz natural:", os.environ.get("ALPHA_SIN_VOZ_NATURAL"), flush=True)
        """)
        self.assertTrue(instala.empieza(True, dice=self.dicho.append))      # con el clic de la persona, sí
        self.espera()
        self.assertEqual(instala.ESTADO["que"], "la voz natural")
        self.assertIn("sin voz natural: None", (lugar.AGENTE / "instalacion.txt").read_text(encoding="utf-8"))

    def test_with_a_capable_card_it_also_fetches_the_medium_ear_and_the_gpu_libraries(self):
        self.equipo = CON_TARJETA
        self.instalador('print("x", flush=True)')
        instala.empieza(False, dice=self.dicho.append)
        self.assertEqual(instala.ESTADO["que"], "el oído y las bibliotecas de la gráfica")
        self.espera()

    def test_on_its_own_it_only_runs_on_windows(self):
        self.instalador('print("x", flush=True)')
        with mock.patch.object(instala.pc, "WINDOWS", False):
            self.assertFalse(instala.automatica(dice=self.dicho.append))
        with mock.patch.object(instala.pc, "WINDOWS", True):
            self.assertTrue(instala.automatica(dice=self.dicho.append))
        self.espera()


if __name__ == "__main__":
    unittest.main()
