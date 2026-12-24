"""Reconocer el PC: qué procesador y qué tarjetas tiene, y qué le va bien."""
import unittest
from unittest import mock

from nucleo import lugar, maquina, servidor
from tests.apoyo import casa_de_prueba

# Lo que contesta de verdad un PC con una RTX 3060 (el de quien usa ALPHA).
WINDOWS = """cpu=12th Gen Intel(R) Core(TM) i5-12400F
nucleos=6
hilos=12
ram=25559990272
grafica=NVIDIA GeForce RTX 3060
"""
NVIDIA = "NVIDIA GeForce RTX 3060, 12288\n"
# El Windows sin gráfica de GitHub.
SERVIDOR = "cpu=AMD EPYC 7763 64-Core Processor\nnucleos=2\nhilos=4\nram=17179332608\ngrafica=Microsoft Hyper-V Video\n"


def equipo(windows=WINDOWS, nvidia=NVIDIA):
    """El equipo que saldría de esas dos respuestas, sin tocar el PC de verdad."""
    def corre(orden, segundos=20):
        return nvidia if orden[0] == "nvidia-smi" else windows
    with mock.patch.object(maquina, "_corre", corre), mock.patch.object(maquina.pc, "WINDOWS", True):
        return dict(maquina.mira(de_nuevo=True))


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        self.addCleanup(maquina._VISTO.clear)
        maquina._VISTO.clear()


class ReconocerTests(Caso):
    def test_it_reads_the_processor_the_memory_and_the_nvidia_card(self):
        e = equipo()
        self.assertEqual((e["cpu"], e["nucleos"], e["hilos"], e["ram_gb"]), ("Intel Core i5-12400F", 6, 12, 23.8))
        self.assertEqual(e["graficas"], [{"nombre": "NVIDIA GeForce RTX 3060", "nvidia": True, "vram_mb": 12288}])
        self.assertEqual(maquina.texto(e), "Intel Core i5-12400F · 6 núcleos · 24 GB · NVIDIA GeForce RTX 3060 (12 GB)")

    def test_a_card_that_is_not_nvidia_is_named_and_not_used(self):
        e = equipo(SERVIDOR, "")
        self.assertEqual(e["graficas"], [{"nombre": "Microsoft Hyper-V Video", "nvidia": False, "vram_mb": None}])
        self.assertEqual(e["cpu"], "AMD EPYC 7763")
        quiere = maquina.plan(e)
        self.assertEqual((quiere["oido"], quiere["donde"], quiere["voz_natural"]), ("small", "cpu", False))
        self.assertIn("Microsoft Hyper-V Video no sirve para esto", quiere["porque"])

    def test_a_laptop_with_two_cards_uses_the_nvidia_one(self):
        e = equipo(WINDOWS.replace("grafica=NVIDIA GeForce RTX 3060", "grafica=Intel(R) UHD Graphics\ngrafica=NVIDIA GeForce RTX 4060 Laptop GPU"),
                   "NVIDIA GeForce RTX 4060 Laptop GPU, 8188\n")
        self.assertEqual([g["nombre"] for g in e["graficas"]], ["NVIDIA GeForce RTX 4060 Laptop GPU", "Intel(R) UHD Graphics"])
        self.assertEqual(maquina.la_nvidia(e)["vram_mb"], 8188)
        self.assertTrue(maquina.plan(e)["voz_natural"], "una de 8 GB puede con la voz natural")

    def test_an_nvidia_without_its_tool_is_still_recognised(self):
        e = equipo(nvidia="")
        self.assertEqual(e["graficas"], [{"nombre": "NVIDIA GeForce RTX 3060", "nvidia": True, "vram_mb": None}])
        quiere = maquina.plan(e)
        self.assertEqual((quiere["oido"], quiere["donde"], quiere["voz_natural"]), ("small", "cuda", False))

    def test_when_windows_says_nothing_it_still_answers(self):
        e = equipo("", "")
        self.assertTrue(e["nucleos"] > 0)
        self.assertEqual(e["graficas"], [])
        self.assertEqual(maquina.plan(e)["donde"], "cpu")
        self.assertIn("sin tarjeta gráfica reconocida", maquina.texto(e))


class PlanTests(Caso):
    def con(self, memoria):
        return maquina.plan({"graficas": [{"nombre": "NVIDIA X", "nvidia": True, "vram_mb": memoria}]})

    def test_what_each_card_can_carry(self):
        casos = {2048: ("small", "cuda", False), 4096: ("medium", "cuda", False), 6144: ("medium", "cuda", False),
                 8192: ("medium", "cuda", True), 12288: ("medium", "cuda", True), 24576: ("medium", "cuda", True)}
        for memoria, espera in casos.items():
            quiere = self.con(memoria)
            self.assertEqual((quiere["oido"], quiere["donde"], quiere["voz_natural"]), espera, memoria)

    def test_what_is_missing_is_only_what_the_plan_wants(self):
        nada = {"oido": False, "oidos": [], "cuda": False, "voz_natural": False}
        self.assertEqual(maquina.falta(self.con(12288), nada), ["oido", "cuda", "voz"])
        self.assertEqual(maquina.falta(maquina.plan({"graficas": []}), nada), ["oido"])
        pequeno = {"oido": True, "oidos": ["small"], "cuda": True, "voz_natural": False}
        self.assertEqual(maquina.falta(self.con(12288), pequeno), ["mediano", "voz"])
        self.assertEqual(maquina.falta(self.con(6144), pequeno), ["mediano"])
        self.assertEqual(maquina.falta(maquina.plan({"graficas": []}), pequeno), [], "sin gráfica, el pequeño es lo suyo")
        todo = {"oido": True, "oidos": ["small", "large-v3"], "cuda": True, "voz_natural": True}
        self.assertEqual(maquina.falta(self.con(12288), todo), [])

    def test_the_lines_for_the_installers_are_plain_and_carry_no_names(self):
        import contextlib
        import io
        sale, mio = io.StringIO(), equipo()
        with mock.patch.object(maquina, "mira", lambda de_nuevo=False: mio), \
                mock.patch.object(maquina.sys, "argv", ["maquina", "--cmd"]), contextlib.redirect_stdout(sale):
            self.assertEqual(maquina.main(), 0)
        lineas = sale.getvalue().splitlines()
        self.assertEqual(lineas, ['set "ALPHA_PLAN_OIDO=medium"', 'set "ALPHA_PLAN_DONDE=cuda"', 'set "ALPHA_FALTA_OIDO=1"',
                                  'set "ALPHA_FALTA_MEDIANO=0"', 'set "ALPHA_FALTA_CUDA=1"', 'set "ALPHA_FALTA_VOZ=1"',
                                  'set "ALPHA_FALTA_ALGO=1"'])
        # El nombre de un procesador lleva paréntesis y «&» posibles: en un .cmd lo rompen.
        self.assertTrue(all(c.isascii() and c not in "()&|<>^%" for linea in lineas for c in linea))


class OtroEquipoTests(Caso):
    def test_a_new_card_makes_alpha_try_the_graphics_card_again(self):
        from sentidos import voice
        olvidos, sin_tarjeta, con_tarjeta = [], equipo(SERVIDOR, ""), equipo()
        lugar.ajusta(modo="local")                          # en línea no se carga nada de este PC
        with mock.patch.object(voice, "forget_device", lambda: olvidos.append(1)), \
                mock.patch.object(voice, "warm_voice", lambda: None), mock.patch.object(voice, "audio_ready", lambda: False):
            with mock.patch.object(maquina, "mira", lambda de_nuevo=False: sin_tarjeta):
                servidor.Sentidos().calienta()                 # la primera vez no hay nada que olvidar
                servidor.Sentidos().calienta()                 # el mismo equipo
            self.assertEqual(olvidos, [])
            with mock.patch.object(maquina, "mira", lambda de_nuevo=False: con_tarjeta):
                servidor.Sentidos().calienta()                 # le han puesto una RTX 3060
                servidor.Sentidos().calienta()
        self.assertEqual(olvidos, [1])
        self.assertEqual(lugar.ajustes()["equipo"], maquina.huella(con_tarjeta))

    def test_the_window_is_told_which_pc_this_is(self):
        mio = equipo()
        with mock.patch.object(maquina, "mira", lambda de_nuevo=False: mio):
            dicho = maquina.estado()
        self.assertEqual(dicho["texto"], "Intel Core i5-12400F · 6 núcleos · 24 GB · NVIDIA GeForce RTX 3060 (12 GB)")
        self.assertEqual(dicho["falta"], ["el oído", "las bibliotecas de la gráfica", "la voz natural"])


if __name__ == "__main__":
    unittest.main()
