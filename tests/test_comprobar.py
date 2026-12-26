"""La comprobación de una pasada: que no se pare, que no mienta y que pida bien."""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from nucleo import comprobar, nube, pc
from nucleo.errores import Fallo
from tests.apoyo import Red, casa_de_prueba, respuesta


def T(texto):
    return {"type": "text", "text": texto}


class CarpetasTests(unittest.TestCase):
    def test_it_says_whether_she_reaches_onedrive_without_names_or_paths(self):
        casa = Path(tempfile.mkdtemp(prefix="liv-casa-")).resolve()
        self.addCleanup(shutil.rmtree, casa, True)
        nube_suya = casa / "OneDrive - Estudio"
        (nube_suya / "Documentos").mkdir(parents=True)
        with mock.patch.object(pc, "carpeta", return_value=nube_suya / "Documentos"), \
                mock.patch.object(pc, "nubes", return_value=[nube_suya]):
            bien, dicho = comprobar.carpetas()
        self.assertTrue(bien)
        self.assertIn("en OneDrive", dicho)
        self.assertNotIn("Estudio", dicho)
        self.assertNotIn(str(casa), dicho)
        with mock.patch.object(pc, "carpeta", return_value=casa), mock.patch.object(pc, "nubes", return_value=[]), \
                mock.patch.object(pc, "nube_fuera", return_value=nube_suya):
            bien, dicho = comprobar.carpetas()
        self.assertFalse(bien)
        self.assertIn("fuera de tu carpeta de usuario", dicho)


class NoSeParaTests(unittest.TestCase):
    def test_a_step_that_crashes_does_not_stop_the_next(self):
        def revienta():
            raise ZeroDivisionError("pum")

        def falla():
            raise Fallo("No hay clave.", "SIN_CLAVE", 409)
        with mock.patch.object(comprobar, "PASOS",
                               (("uno", revienta), ("dos", falla), ("tres", lambda: (True, "va")))):
            pasos = comprobar.todo()
        self.assertEqual([(p.nombre, p.bien) for p in pasos],
                         [("uno", False), ("dos", False), ("tres", True)])
        self.assertIn("ZeroDivisionError", pasos[0].detalle)
        self.assertEqual(pasos[1].detalle, "No hay clave. [SIN_CLAVE]")

    def test_the_report_counts_and_lists_what_failed(self):
        pasos = [comprobar.Paso("Oido", True, "en cuda"), comprobar.Paso("Voz", False, "No ha salido audio.")]
        casa_de_prueba(self)
        informe = comprobar.texto(pasos)
        self.assertIn("1 de 2 bien.", informe)
        self.assertIn("  - Voz: No ha salido audio.", informe)

    def test_the_report_shows_the_last_turns_with_their_times(self):
        from nucleo import registro
        casa_de_prueba(self)
        self.assertEqual(comprobar.turnos(), [])
        registro.apunta({"modelo": "claude-opus-5-6", "audio": 3.2, "oido": 0.8, "piensa": 2.1,
                         "voz": None, "total": 6.4, "oyo": "qué hora es", "dijo": "Las cinco.",
                         "fallo": "", "oido_estado": {"cual": "medium", "donde": "cuda"},
                         "voz_estado": {"instalada": True, "donde": "cpu"}})
        informe = comprobar.texto([comprobar.Paso("Sistema", True, "va")])
        self.assertIn("3.2 / 0.8 / 2.1 / - / 6.4", informe)
        self.assertIn("oido medium@cuda  voz natural@cpu", informe)
        self.assertIn("oyo:  qué hora es", informe)
        self.assertIn("dijo: Las cinco.", informe)

    def test_every_step_has_a_distinct_name(self):
        nombres = [nombre for nombre, _ in comprobar.PASOS]
        self.assertEqual(len(nombres), len(set(nombres)))
        self.assertGreaterEqual(len(nombres), 17)

    def test_a_full_card_is_reported_as_the_problem_it_is(self):
        from nucleo import limpia
        with mock.patch.object(limpia, "huerfanos", return_value=2), \
                mock.patch.object(limpia, "grafica", return_value={"usada": 10900, "total": 12288, "libre": 1388}):
            bien, detalle = comprobar.tarjeta()
        self.assertFalse(bien)
        self.assertIn("cerrados 2 motores viejos", detalle)
        self.assertIn("1388 MB libres de 12288", detalle)
        with mock.patch.object(limpia, "huerfanos", return_value=0), \
                mock.patch.object(limpia, "grafica", return_value={"usada": 900, "total": 12288, "libre": 11388}):
            self.assertEqual(comprobar.tarjeta(), (True, "11388 MB libres de 12288 (en uso 900)"))

    def test_a_pc_without_a_graphics_card_is_not_a_failure(self):
        # LIV funciona ahí con el procesador y la voz de Windows: nada de eso es «MAL».
        from nucleo import limpia
        from sentidos import voice
        with mock.patch.object(limpia, "huerfanos", return_value=0), mock.patch.object(limpia, "grafica", return_value=None), \
                mock.patch.object(voice, "speak_ready", return_value=False), \
                mock.patch.object(voice, "say", side_effect=AssertionError("no hay voz que probar")):
            self.assertEqual(comprobar.tarjeta(), (True, comprobar.SIN_TARJETA))
            self.assertTrue(comprobar.voz_puesta()[0])
            self.assertTrue(comprobar.voz_va()[0])

    def test_with_a_card_a_missing_natural_voice_is_still_reported(self):
        from nucleo import limpia
        from sentidos import voice
        with mock.patch.object(limpia, "grafica", return_value={"usada": 900, "total": 12288, "libre": 11388}), \
                mock.patch.object(voice, "speak_ready", return_value=False):
            bien, detalle = comprobar.voz_puesta()
        self.assertFalse(bien)
        self.assertIn("ACTIVAR_VOZ_NATURAL.cmd", detalle)


class ContraClaudeTests(unittest.TestCase):
    """Los pasos que llaman a Claude, contra una red de mentira: que la petición sea la de LIV."""

    def setUp(self):
        casa_de_prueba(self)

    def con(self, *respuestas):
        red = Red(*respuestas)
        parche = mock.patch.object(nube, "cliente", red.cliente)
        parche.start()
        self.addCleanup(parche.stop)
        return red

    def test_the_plain_call_sends_no_tools(self):
        red = self.con(respuesta([T("listo")]))
        bien, detalle = comprobar.contesta()
        self.assertTrue(bien)
        self.assertIn("listo", detalle)
        self.assertNotIn("tools", red.pedidos[0])

    def test_the_tool_step_fails_if_claude_did_not_use_the_tool(self):
        self.con(respuesta([T("No tienes ninguno.")]))
        bien, detalle = comprobar.catalogo()
        self.assertFalse(bien)
        self.assertIn("no uso la herramienta", detalle)

    def test_the_tool_step_passes_when_the_tool_ran(self):
        red = self.con(respuesta([{"type": "tool_use", "id": "toolu_1", "name": "avisos_puestos",
                                   "input": {}}], "tool_use"),
                       respuesta([T("No tienes avisos.")]))
        bien, detalle = comprobar.catalogo()
        self.assertTrue(bien, detalle)
        # Va con el catálogo entero, internet incluido: es la petición de verdad.
        nombres = [h.get("name") for h in red.pedidos[0]["tools"]]
        self.assertIn("web_search", nombres)
        self.assertIn("ejecutar", nombres)

    def test_the_cache_step_reads_the_second_round(self):
        con_cache = {"input_tokens": 20, "output_tokens": 3, "cache_read_input_tokens": 1800}
        self.con(respuesta([T("uno")]), respuesta([T("dos")], uso=con_cache))
        self.assertEqual(comprobar.cache(), (True, "1800 tokens leidos de cache en la segunda vuelta"))

    def test_the_cache_step_fails_when_nothing_was_read(self):
        self.con(respuesta([T("uno")]), respuesta([T("dos")]))
        bien, detalle = comprobar.cache()
        self.assertFalse(bien)
        self.assertIn("se paga entero", detalle)

    def test_looking_at_the_screen_needs_the_capture_to_work(self):
        self.con(respuesta([{"type": "tool_use", "id": "toolu_1", "name": "ver_pantalla",
                             "input": {}}], "tool_use"),
                 respuesta([T("No he podido mirar.")]))
        with mock.patch("nucleo.pc.captura", side_effect=Fallo("Sin escritorio.", "CAPTURA", 500)):
            bien, detalle = comprobar.mira()
        self.assertFalse(bien)
        self.assertIn("no llego a mirar", detalle)

    def test_looking_at_the_screen_sends_the_picture(self):
        red = self.con(respuesta([{"type": "tool_use", "id": "toolu_1", "name": "ver_pantalla",
                                   "input": {}}], "tool_use"),
                       respuesta([T("Un escritorio con una ventana.")]))
        with mock.patch("nucleo.pc.captura", return_value=b"\x89PNG\r\n\x1a\n" + b"0" * 64):
            bien, detalle = comprobar.mira()
        self.assertTrue(bien, detalle)
        resultado = red.pedidos[1]["messages"][-1]["content"][0]
        self.assertEqual(resultado["type"], "tool_result")
        self.assertEqual(resultado["content"][0]["source"]["media_type"], "image/png")


if __name__ == "__main__":
    unittest.main()
