"""Cerebro según la tarea: con «Auto», lo fácil lo contesta el rápido y lo difícil se consulta.

Lo que se vigila: que la conversación va con el modelo rápido; que la consulta va
al capaz, entera y una sola vez; que lo que cuesta se suma; que elegir un modelo a
mano sigue siendo elegir ese modelo y nada más; y que un fallo de la consulta no
deja a la persona sin respuesta.
"""
import json
import unittest

from nucleo import agente, encargos, herramientas, lugar, nube
from nucleo.errores import Fallo
from tests.apoyo import Red, casa_de_prueba, respuesta

T = lambda texto: {"type": "text", "text": texto}                                                         # noqa: E731
CONSULTA = "Caudal de aire para 12 kW sensibles con un salto de 10 K, en metros cúbicos por hora."
PIENSA = {"type": "tool_use", "id": "toolu_f", "name": "pensar_a_fondo", "input": {"pregunta": CONSULTA}}


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        self.visto = []

    def agente(self, *respuestas, **kw):
        self.red = Red(*respuestas)
        hecho = agente.Agente(cliente=self.red.cliente(), **kw)
        encargos.conecta(lambda: hecho)
        return hecho


class RepartoTests(Caso):
    def test_auto_talks_with_the_fast_one_and_keeps_the_capable_one_for_later(self):
        a = self.agente(modelo="auto")
        self.assertEqual((a.elegido, a.modelo, a.fondo), ("auto", "claude-haiku-5-5", "claude-opus-5-6"))
        self.assertIn("pensar_a_fondo", [t["name"] for t in a.tools])
        self.assertIn("PENSAR A FONDO", a.sistema)

    def test_a_model_chosen_by_hand_is_that_model_and_nothing_else(self):
        for modelo in nube.PRECIOS:
            a = self.agente(modelo=modelo)
            self.assertEqual((a.elegido, a.modelo, a.fondo), (modelo, modelo, modelo))
            self.assertNotIn("pensar_a_fondo", [t["name"] for t in a.tools])
            self.assertNotIn("pensar_a_fondo", a.manos)
            self.assertNotIn("PENSAR A FONDO", a.sistema)

    def test_the_choice_is_kept_and_a_made_up_one_is_refused(self):
        a = self.agente()
        self.assertEqual(a.elegido, "claude-opus-5-6", "sin haber elegido, el de siempre")
        a.cambia(modelo="auto")
        self.assertEqual((a.modelo, a.fondo), ("claude-haiku-5-5", "claude-opus-5-6"))
        self.assertIn("pensar_a_fondo", [t["name"] for t in a.tools], "vale desde la conversación nueva")
        self.assertEqual(lugar.ajustes()["modelo"], "auto")
        self.assertEqual(agente.Agente(cliente=self.red.cliente()).elegido, "auto")
        a.cambia(modelo="claude-sonnet-5-6")
        self.assertEqual((a.modelo, a.fondo), ("claude-sonnet-5-6", "claude-sonnet-5-6"))
        self.assertNotIn("pensar_a_fondo", [t["name"] for t in a.tools])
        with self.assertRaises(Fallo) as fallo:
            a.cambia(modelo="gpt-inventado")
        self.assertEqual(fallo.exception.code, "MODELO_NO")

    def test_the_two_models_are_real_ones_with_a_price(self):
        self.assertIn(nube.RAPIDO, nube.PRECIOS)
        self.assertIn(nube.CAPAZ, nube.PRECIOS)
        self.assertNotIn(nube.AUTO, nube.PRECIOS, "«auto» no es un modelo: nunca viaja a la API")


class ConsultaTests(Caso):
    def test_an_easy_question_never_reaches_the_capable_one(self):
        a = self.agente(respuesta([T("Las once y media.")]), modelo="auto")
        fin = a.turno("¿qué hora es?", self.visto.append)
        self.assertEqual([p["model"] for p in self.red.pedidos], ["claude-haiku-5-5"])
        self.assertEqual(fin["dijo"], "Las once y media.")

    def test_a_hard_question_is_asked_whole_to_the_capable_one_and_its_cost_is_added(self):
        a = self.agente(respuesta([T("Lo calculo."), PIENSA], "tool_use"),
                        respuesta([T("Unos 3.600 metros cúbicos por hora, con aire a 1,2 kg/m³ y 1,0 kJ/kg·K.")],
                                  uso={"input_tokens": 2000, "output_tokens": 300}),
                        respuesta([T("Necesitas unos 3.600 metros cúbicos por hora.")]),
                        modelo="auto")
        fin = a.turno("¿qué caudal necesito para 12 kW con salto de 10?", self.visto.append)
        self.assertEqual([p["model"] for p in self.red.pedidos],
                         ["claude-haiku-5-5", "claude-opus-5-6", "claude-haiku-5-5"])
        consulta = self.red.pedidos[1]
        pregunta = consulta["messages"][0]["content"][0]["text"]
        self.assertIn("\n[CONSULTA. Eres la parte de ALPHA que piensa despacio.", pregunta)
        self.assertTrue(pregunta.endswith(CONSULTA), "le llega entera: no ha oído la conversación")
        self.assertEqual(len(consulta["messages"]), 1)
        self.assertEqual([t["name"] for t in consulta["tools"]], ["web_search"], "piensa y busca; no toca el PC")
        self.assertEqual(consulta["output_config"], {"effort": "medium"})
        # Lo que contesta vuelve como resultado de la herramienta, y con eso responde la rápida.
        vuelta = json.dumps(self.red.pedidos[2]["messages"][-1], ensure_ascii=False)
        self.assertIn("tool_result", vuelta)
        self.assertIn("3.600 metros cúbicos por hora, con aire", vuelta)
        self.assertEqual(fin["dijo"], "Lo calculo. Necesitas unos 3.600 metros cúbicos por hora.")
        paso = [e for e in self.visto if e["t"] == "accion"][0]
        self.assertEqual((paso["ok"], paso["ve"]), (True, "pensar a fondo · Caudal de aire para 12 kW sensibles con un salto …"))
        # 2000 de entrada y 300 de salida en Opus son 1,4 centavos; lo de Haiku casi no pesa.
        self.assertGreater(fin["usd"], 0.014)
        self.assertLess(fin["usd"], 0.0145)
        self.assertAlmostEqual(fin["usd"], nube.gasto()["usd"], places=4, msg="el turno cuenta todo lo que costó")
        self.assertEqual(nube.gasto()["llamadas"], 2, "la orden y la consulta")
        self.assertEqual(len(a.mensajes), 4, "la consulta no ensucia la conversación")

    def test_the_cost_of_one_turn_does_not_leak_into_the_next(self):
        a = self.agente(respuesta([PIENSA], "tool_use"),
                        respuesta([T("3.600.")], uso={"input_tokens": 2000, "output_tokens": 300}),
                        respuesta([T("Unos 3.600.")]), respuesta([T("De nada.")]), modelo="auto")
        a.turno("¿qué caudal?", self.visto.append)
        fin = a.turno("gracias", self.visto.append)
        self.assertLess(fin["usd"], 0.001)

    def test_a_failed_consultation_is_told_to_the_model_and_the_turn_goes_on(self):
        a = self.agente(respuesta([PIENSA], "tool_use"), 500,
                        respuesta([T("Ahora no puedo calcularlo con cuidado; a ojo, unos 3.600.")]), modelo="auto")
        fin = a.turno("¿qué caudal?", self.visto.append)
        paso = [e for e in self.visto if e["t"] == "accion"][0]
        self.assertFalse(paso["ok"])
        self.assertNotIn("Traceback", paso["dice"])
        self.assertIn("a ojo", fin["dijo"])
        self.assertEqual(len(self.red.pedidos), 3)

    def test_nothing_to_ask_or_no_key_is_refused(self):
        self.agente(modelo="auto")
        for vacia in ("", "   ", "¿eh?"):
            with self.assertRaises(Fallo) as fallo:
                encargos.piensa(vacia)
            self.assertEqual(fallo.exception.code, "FONDO_VACIO")
        encargos.conecta(lambda: agente.Agente(modelo="auto"))       # sin clave de Claude puesta
        with self.assertRaises(Fallo) as fallo:
            encargos.piensa(CONSULTA)
        self.assertEqual(fallo.exception.code, "FONDO_NO")
        encargos.conecta(None)
        with self.assertRaises(Fallo) as fallo:
            herramientas.por_nombre()["pensar_a_fondo"].hace({"pregunta": CONSULTA})
        self.assertEqual(fallo.exception.code, "FONDO_NO")

    def test_errands_apart_are_done_by_the_capable_one(self):
        a = self.agente(respuesta([T("Hecho: el resumen está en Documentos, ALPHA.")]), modelo="auto")
        herramientas.por_nombre()["encargar"].hace({"encargo": "Resume los informes de Documentos en un archivo.",
                                                    "titulo": "Resumir informes"})
        import time
        for _ in range(500):
            if encargos.vistos()[0]["como"] != "marcha":
                break
            time.sleep(0.01)
        self.assertEqual(encargos.vistos()[0]["como"], "hecho")
        self.assertEqual(self.red.pedidos[0]["model"], "claude-opus-5-6")
        self.assertNotIn("pensar_a_fondo", [t["name"] for t in self.red.pedidos[0]["tools"]])
        self.assertEqual(a.mensajes, [])


if __name__ == "__main__":
    unittest.main()
