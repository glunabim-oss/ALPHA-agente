"""El agente, contra el paquete de Claude de verdad y una red de mentira.

Lo que se vigila es lo que la API rechazaria sin que aqui se note: que la
conversacion solo crezca, que lo recibido vuelva tal cual, que cada peticion de
herramienta tenga su resultado, y que lo irreversible no se ejecute solo.
"""
import unittest
from unittest import mock

from nucleo import agente, diario, herramientas, lugar, memoria, nube, pc, vozpro
from nucleo.errores import Fallo
from tests.apoyo import Red, casa_de_prueba, respuesta

PIENSA = {"type": "thinking", "thinking": "", "signature": "firma-1"}


def usa(nombre, args, ident="toolu_1"):
    return {"type": "tool_use", "id": ident, "name": nombre, "input": args}


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        self.visto = []

    def agente(self, *respuestas, **kw):
        self.red = Red(*respuestas)
        return agente.Agente(cliente=self.red.cliente(), **kw)

    def de(self, tipo):
        return [e for e in self.visto if e["t"] == tipo]


class UnaRespuestaTests(Caso):
    def test_the_request_is_what_the_api_documents(self):
        a = self.agente(respuesta([{"type": "text", "text": "Hola, Alberto."}]))
        fin = a.turno("hola", self.visto.append)
        pedido = self.red.pedidos[0]
        self.assertEqual(pedido["model"], "claude-opus-5-6")
        self.assertEqual(pedido["output_config"], {"effort": "low"})
        self.assertEqual(pedido["cache_control"], {"type": "ephemeral"})
        self.assertEqual(pedido["fallbacks"], "default")
        self.assertTrue(pedido["stream"])
        self.assertIn("server-side-fallback-2026-07-01", self.red.cabeceras[0]["anthropic-beta"])
        # Con estos modelos el pensamiento no se configura: mandarlo es un 400.
        self.assertNotIn("thinking", pedido)
        self.assertNotIn("temperature", pedido)
        self.assertEqual([t["name"] for t in pedido["tools"]][-1], "web_search")
        self.assertEqual(pedido["tools"][-1]["type"], "web_search_20260318")
        self.assertEqual(len(pedido["messages"]), 1)
        dicho = pedido["messages"][0]["content"][0]["text"]
        self.assertRegex(dicho, r"^\[\w+ \d+ de \w+ de \d{4}, \d\d:\d\d\]\nhola$")
        self.assertEqual(fin["dijo"], "Hola, Alberto.")

    def test_the_text_arrives_in_pieces_as_it_is_written(self):
        a = self.agente(respuesta([{"type": "text", "text": "Son las tres y diez."}]))
        a.turno("qué hora es", self.visto.append)
        trozos = [e["d"] for e in self.de("texto")]
        self.assertGreater(len(trozos), 1, "llegó de golpe: no se puede hablar mientras piensa")
        self.assertEqual("".join(trozos), "Son las tres y diez.")

    def test_what_it_costs_is_counted_from_what_the_api_reports(self):
        a = self.agente(respuesta([{"type": "text", "text": "Vale."}],
                                  uso={"input_tokens": 1000, "output_tokens": 500,
                                       "cache_read_input_tokens": 10000}))
        fin = a.turno("hola", self.visto.append)
        # 1000 x 4 $ + 500 x 20 $ + 10000 x 0,20 $, por millón.
        self.assertAlmostEqual(fin["usd"], 0.004 + 0.010 + 0.002, places=5)
        self.assertAlmostEqual(nube.gasto()["usd"], fin["usd"], places=5)

    def test_what_is_known_about_the_person_travels_in_the_instructions(self):
        memoria.recuerda("Se llama Alberto y es ingeniero de climatización.")
        a = self.agente(respuesta([{"type": "text", "text": "Hola."}]))
        a.turno("hola", self.visto.append)
        self.assertIn("Se llama Alberto", self.red.pedidos[0]["system"])


class HabladaTests(Caso):
    """Con una voz que interpreta lo que se le escribe, LIV escribe como se habla."""

    def con_voz(self, modelo="eleven_v4_turbo", **mas):
        lugar.CLAVE_VOZ.write_text("sk_" + "a1b2c3d4" * 5, encoding="utf-8")
        lugar.ajusta(voz_pro={"voz": "v-kate", "nombre": "Kate", "modelo": modelo, **mas})
        parche = mock.patch.dict(vozpro.ESTADO, {"porque": "", "fallos": 0, "sin_tono": ""})
        parche.start()
        self.addCleanup(parche.stop)

    def test_she_is_told_how_only_when_she_talks_to_the_person_through_such_a_voice(self):
        self.assertNotIn("CÓMO SUENAS", self.agente(diario=True).sistema)        # sin voz de ElevenLabs
        self.con_voz()
        dicho = self.agente(diario=True).sistema
        self.assertIn("CÓMO SUENAS", dicho)
        for marca, _para in agente.MARCAS:
            self.assertIn(f"[{marca}]", dicho)
        self.assertIn("Mm… a ver", dicho)
        self.assertIn("Sin signos de exclamación", dicho)
        self.assertIn("una confirmación sigue siendo de pocas palabras", dicho)
        # Va tras las reglas de cuanto habla y antes de lo que sabe de la persona.
        self.assertLess(dicho.index("CUÁNTO HABLAS"), dicho.index("CÓMO SUENAS"))
        self.assertLess(dicho.index("CÓMO SUENAS"), dicho.index("LO QUE SABES DE ESTA PERSONA"))
        # Un encargo o una consulta escriben para leer: a ellos no se les dice.
        self.assertNotIn("CÓMO SUENAS", self.agente().sistema)

    def test_not_with_another_tone_nor_with_a_voice_that_would_read_the_directions_aloud(self):
        self.con_voz(tono="tranquila")
        self.assertNotIn("CÓMO SUENAS", self.agente(diario=True).sistema)
        self.con_voz(modelo="eleven_flash_v2_5")
        self.assertNotIn("CÓMO SUENAS", self.agente(diario=True).sistema)

    def test_what_she_wrote_for_the_voice_is_not_kept_as_what_she_said(self):
        self.con_voz()
        a = self.agente(respuesta([{"type": "text", "text": "Mm… a ver. [chuckles] Da tiempo de sobra."}]),
                        respuesta([{"type": "text", "text": "Vale."}]), diario=True)
        fin = a.turno("¿llego a las dos cosas?", self.visto.append)
        # A la voz le llega tal cual lo escribio...
        self.assertEqual("".join(e["d"] for e in self.de("texto")), "Mm… a ver. [chuckles] Da tiempo de sobra.")
        # ...y lo que queda dicho, apuntado y recordado va sin la indicacion.
        self.assertEqual(fin["dijo"], "Mm… a ver. Da tiempo de sobra.")
        self.assertEqual(a.rastro[-1], ("LIV", "Mm… a ver. Da tiempo de sobra."))
        self.assertNotIn("chuckles", lugar.DIARIO.read_text(encoding="utf-8"))
        self.assertEqual(diario.rastro().count("Mm… a ver. Da tiempo de sobra."), 1)
        # La conversacion con Claude solo crece y vuelve tal cual: ahi la indicacion sigue.
        a.turno("gracias", self.visto.append)
        self.assertEqual(self.red.pedidos[1]["messages"][1]["content"][0]["text"],
                         "Mm… a ver. [chuckles] Da tiempo de sobra.")


class HerramientasTests(Caso):
    def test_a_tool_runs_here_and_its_result_goes_back(self):
        a = self.agente(
            respuesta([PIENSA, usa("recordar", {"dato": "Le gusta el café solo."})], "tool_use"),
            respuesta([{"type": "text", "text": "Apuntado."}]))
        a.turno("recuerda que me gusta el café solo", self.visto.append)
        self.assertEqual([d["texto"] for d in memoria.todo()], ["Le gusta el café solo."])
        segundo = self.red.pedidos[1]["messages"]
        self.assertEqual([m["role"] for m in segundo], ["user", "assistant", "user"])
        # Lo que la API mandó vuelve tal cual, con el pensamiento y su firma.
        self.assertEqual(segundo[1]["content"][0],
                         {"type": "thinking", "thinking": "", "signature": "firma-1"})
        self.assertEqual(segundo[1]["content"][1]["id"], "toolu_1")
        self.assertEqual(segundo[2]["content"],
                         [{"type": "tool_result", "tool_use_id": "toolu_1",
                           "content": "Apuntado."}])
        self.assertEqual(self.de("accion"),
                         [{"t": "accion", "ve": "recordar · Le gusta el café solo.",
                           "ok": True, "sale": False}])

    def test_every_request_gets_a_result_even_the_ones_that_fail(self):
        a = self.agente(
            respuesta([usa("quitar_aviso", {"numero": 99}, "toolu_a"),
                       usa("no_existe", {}, "toolu_b"),
                       usa("avisos_puestos", {}, "toolu_c")], "tool_use"),
            respuesta([{"type": "text", "text": "No había ninguno."}]))
        a.turno("quita el aviso 99", self.visto.append)
        resultados = self.red.pedidos[1]["messages"][2]["content"]
        self.assertEqual([r["tool_use_id"] for r in resultados], ["toolu_a", "toolu_b", "toolu_c"])
        self.assertEqual([r.get("is_error", False) for r in resultados], [True, True, False])
        self.assertEqual([e["ok"] for e in self.de("accion")], [False, False, True])

    def test_the_screen_travels_as_an_image(self):
        png = pc.PNG + b"imagen"
        a = self.agente(respuesta([usa("ver_pantalla", {})], "tool_use"),
                        respuesta([{"type": "text", "text": "Pone error 404."}]))
        with mock.patch.object(pc, "captura", return_value=png):
            a.turno("qué pone en la pantalla", self.visto.append)
        contenido = self.red.pedidos[1]["messages"][2]["content"][0]["content"]
        self.assertEqual(contenido[0]["type"], "image")
        self.assertEqual(contenido[0]["source"]["media_type"], "image/png")
        import base64
        self.assertEqual(base64.b64decode(contenido[0]["source"]["data"]), png)
        # Que algo tuyo sale del PC se dice en pantalla.
        self.assertTrue(self.de("accion")[0]["sale"])

    def test_a_crashing_tool_does_not_take_the_turn_down(self):
        roto = herramientas.Herramienta("rota", "Se rompe.", {}, lambda a: 1 / 0, lambda a: "rota")
        a = self.agente(respuesta([usa("rota", {})], "tool_use"),
                        respuesta([{"type": "text", "text": "No he podido."}]),
                        catalogo=(roto,))
        fin = a.turno("haz eso", self.visto.append)
        self.assertEqual(fin["dijo"], "No he podido.")
        resultado = self.red.pedidos[1]["messages"][2]["content"][0]
        self.assertTrue(resultado["is_error"])
        self.assertIn("ZeroDivisionError", resultado["content"])

    def test_a_search_made_by_the_api_goes_back_untouched(self):
        busca = {"type": "server_tool_use", "id": "srvtoolu_1", "name": "web_search",
                 "input": {"query": "tiempo en Madrid"}}
        hallado = {"type": "web_search_tool_result", "tool_use_id": "srvtoolu_1", "content": [
            {"type": "web_search_result", "url": "https://ejemplo.es", "title": "El tiempo",
             "encrypted_content": "CIFRADO-TAL-CUAL", "page_age": None}]}
        a = self.agente(
            respuesta([busca, hallado, {"type": "text", "text": "Hace sol."}]),
            respuesta([{"type": "text", "text": "De nada."}]))
        a.turno("qué tiempo hace en Madrid", self.visto.append)
        a.turno("gracias", self.visto.append)
        vuelve = self.red.pedidos[1]["messages"][1]["content"]
        self.assertEqual([b["type"] for b in vuelve],
                         ["server_tool_use", "web_search_tool_result", "text"])
        self.assertEqual(vuelve[1]["content"][0]["encrypted_content"], "CIFRADO-TAL-CUAL")

    def test_a_paused_search_is_resumed_with_the_same_message(self):
        busca = {"type": "server_tool_use", "id": "srvtoolu_1", "name": "web_search",
                 "input": {"query": "x"}}
        a = self.agente(respuesta([busca], "pause_turn"),
                        respuesta([{"type": "text", "text": "Ya está."}]))
        fin = a.turno("busca eso", self.visto.append)
        self.assertEqual(fin["dijo"], "Ya está.")
        self.assertEqual([m["role"] for m in self.red.pedidos[1]["messages"]],
                         ["user", "assistant"])

    def test_it_stops_after_too_many_steps(self):
        vueltas = [respuesta([usa("avisos_puestos", {}, f"toolu_{i}")], "tool_use")
                   for i in range(agente.PASOS)]
        a = self.agente(*vueltas, respuesta([{"type": "text", "text": "Sigo."}]))
        a.turno("da vueltas", self.visto.append)
        self.assertEqual(len(self.red.pedidos), agente.PASOS)
        self.assertIn("demasiados pasos", self.de("nota")[0]["d"])
        # Y la conversación sigue valiendo: lo nuevo va detrás de los resultados.
        a.turno("sigue", self.visto.append)
        ultimo = self.red.pedidos[-1]["messages"][-1]
        self.assertEqual(ultimo["role"], "user")
        self.assertEqual([b["type"] for b in ultimo["content"]], ["tool_result", "text"])


class PermisoTests(Caso):
    ORDEN = {"orden": "Stop-Process -Name chrome", "para_que": "cerrar Chrome"}

    def test_what_needs_permission_is_not_run_when_asked(self):
        a = self.agente(respuesta([usa("ejecutar", self.ORDEN)], "tool_use"),
                        respuesta([{"type": "text", "text": "¿Cierro Chrome?"}]))
        with mock.patch.object(pc, "ejecuta") as ejecuta:
            a.turno("cierra chrome", self.visto.append)
        ejecuta.assert_not_called()
        self.assertEqual(self.de("permiso"),
                         [{"t": "permiso", "n": 1, "ve": "cerrar Chrome",
                           "detalle": "Stop-Process -Name chrome", "tema": "pc"}])
        resultado = self.red.pedidos[1]["messages"][2]["content"][0]
        self.assertIn("NO ESTÁ HECHO", resultado["content"])

    def test_saying_yes_runs_exactly_what_was_shown_and_liv_reports_it(self):
        a = self.agente(respuesta([usa("ejecutar", self.ORDEN)], "tool_use"),
                        respuesta([{"type": "text", "text": "¿Cierro Chrome?"}]),
                        respuesta([{"type": "text", "text": "Cerrado."}]))
        with mock.patch.object(pc, "ejecuta", return_value="codigo de salida 0") as ejecuta:
            a.turno("cierra chrome", self.visto.append)
            fin = a.decide(1, True, self.visto.append)
        ejecuta.assert_called_once_with("Stop-Process -Name chrome")
        self.assertEqual(fin["dijo"], "Cerrado.")
        contado = self.red.pedidos[2]["messages"][-1]["content"][0]["text"]
        self.assertIn("APROBÓ: cerrar Chrome", contado)
        self.assertIn("codigo de salida 0", contado)

    def test_saying_no_runs_nothing_and_the_model_is_told(self):
        a = self.agente(respuesta([usa("ejecutar", self.ORDEN)], "tool_use"),
                        respuesta([{"type": "text", "text": "¿Cierro Chrome?"}]),
                        respuesta([{"type": "text", "text": "Vale."}]))
        with mock.patch.object(pc, "ejecuta") as ejecuta:
            a.turno("cierra chrome", self.visto.append)
            a.decide(1, False, self.visto.append)
            a.turno("déjalo", self.visto.append)
        ejecuta.assert_not_called()
        self.assertIn("dijo que NO a: cerrar Chrome",
                      self.red.pedidos[2]["messages"][-1]["content"][0]["text"])

    def test_a_permission_cannot_be_used_twice(self):
        a = self.agente(respuesta([usa("ejecutar", self.ORDEN)], "tool_use"),
                        respuesta([{"type": "text", "text": "¿Lo cierro?"}]))
        a.turno("cierra chrome", self.visto.append)
        a.decide(1, False, self.visto.append)
        with self.assertRaises(Fallo) as mal:
            a.decide(1, True, self.visto.append)
        self.assertEqual(mal.exception.code, "PERMISO_NADA")


class SoloCreceTests(Caso):
    """La API rechaza una conversación en la que cambie algo ya enviado."""

    def test_instructions_and_tools_never_change_and_messages_only_grow(self):
        a = self.agente(
            respuesta([PIENSA, usa("recordar", {"dato": "Se llama Alberto."})], "tool_use"),
            respuesta([{"type": "text", "text": "Encantada, Alberto."}]),
            respuesta([{"type": "text", "text": "Las cinco."}]),
            respuesta([{"type": "text", "text": "De nada."}]))
        a.turno("me llamo Alberto", self.visto.append)
        a.anota("[Saltó un aviso a las 17:00: llamar a Hidrotec]")
        a.turno("qué hora es", self.visto.append)
        a.turno("gracias", self.visto.append)
        primero = self.red.pedidos[0]
        for antes, despues in zip(self.red.pedidos, self.red.pedidos[1:]):
            # Recordar un dato a mitad NO puede tocar las instrucciones.
            self.assertEqual(despues["system"], primero["system"])
            self.assertEqual(despues["tools"], primero["tools"])
            self.assertEqual(despues["messages"][:len(antes["messages"])], antes["messages"],
                             "cambió un mensaje que la API ya había leído")
        # La nota entra en el mensaje nuevo, que es el único sitio donde cabe.
        self.assertIn("Saltó un aviso", self.red.pedidos[2]["messages"][-1]["content"][0]["text"])

    def test_a_failed_turn_leaves_the_conversation_as_it_was(self):
        a = self.agente(respuesta([{"type": "text", "text": "Hola."}]),
                        respuesta([usa("recordar", {"dato": "Tiene un perro."})], "tool_use"),
                        500,
                        respuesta([{"type": "text", "text": "Sí, un perro."}]))
        a.turno("hola", self.visto.append)
        antes = list(a.mensajes)
        a.anota("[Nota pendiente]")
        with self.assertRaises(Fallo) as mal:
            a.turno("tengo un perro", self.visto.append)
        self.assertEqual(mal.exception.code, "NUBE_CAIDA")
        self.assertEqual(a.mensajes, antes)
        a.turno("¿te acuerdas?", self.visto.append)
        ultimo = self.red.pedidos[-1]["messages"]
        self.assertEqual(len(ultimo), 3, "el turno roto dejó restos")
        texto = ultimo[-1]["content"][0]["text"]
        # Lo que sí se hizo antes de romperse se le cuenta, y la nota no se pierde.
        self.assertIn("recordar · Tiene un perro.", texto)
        self.assertIn("[Nota pendiente]", texto)

    def test_two_turns_at_once_are_refused(self):
        a = self.agente()
        a.cerrojo.acquire()
        with self.assertRaises(Fallo) as mal:
            a.turno("hola", self.visto.append)
        self.assertEqual(mal.exception.code, "OCUPADA")

    def test_a_new_conversation_carries_the_last_words_as_text(self):
        a = self.agente(respuesta([{"type": "text", "text": "El lunes."}]),
                        respuesta([{"type": "text", "text": "Sí, el lunes."}]))
        a.turno("cuándo es la reunión", self.visto.append)
        a.nueva()
        a.turno("¿qué te pregunté?", self.visto.append)
        nuevo = self.red.pedidos[1]
        self.assertEqual(len(nuevo["messages"]), 1)
        self.assertIn("Persona: cuándo es la reunión", nuevo["system"])
        self.assertIn("LIV: El lunes.", nuevo["system"])


class PausaTests(Caso):
    """Volver tras una pausa con la conversación larga se paga entera: se empieza otra."""

    LARGA = {"input_tokens": 50, "cache_read_input_tokens": 30_000}

    def dos(self, uso=None, **kw):
        a = self.agente(respuesta([{"type": "text", "text": "El lunes."}], uso=uso),
                        respuesta([{"type": "text", "text": "Sí."}]), **kw)
        a.turno("cuándo es la reunión", self.visto.append)
        del self.visto[:]
        return a

    def test_after_a_long_pause_a_heavy_conversation_starts_over(self):
        a = self.dos(self.LARGA)
        a.ultima -= agente.FRIA + 5
        a.turno("¿y a qué hora?", self.visto.append)
        nuevo = self.red.pedidos[1]
        self.assertEqual(len(nuevo["messages"]), 1, "pagó otra vez toda la conversación")
        # Lo último hablado viaja como texto, y en pantalla se dice que empezó otra.
        self.assertIn("Persona: cuándo es la reunión", nuevo["system"])
        self.assertEqual(self.visto[0], {"t": "accion", "ve": "conversación nueva · pausa larga", "ok": True})

    def test_a_short_pause_keeps_the_conversation(self):
        a = self.dos(self.LARGA)
        a.ultima -= agente.FRIA - 30
        a.turno("¿y a qué hora?", self.visto.append)
        self.assertEqual(len(self.red.pedidos[1]["messages"]), 3)
        self.assertNotIn("accion", [e["t"] for e in self.visto])

    def test_a_light_conversation_survives_a_long_pause(self):
        # Releerla entera cuesta poco: no compensa perder el hilo.
        a = self.dos({"input_tokens": 50, "cache_read_input_tokens": 3_000})
        a.ultima -= agente.FRIA + 600
        a.turno("¿y a qué hora?", self.visto.append)
        self.assertEqual(len(self.red.pedidos[1]["messages"]), 3)

    def test_what_was_just_written_to_the_cache_counts_as_weight(self):
        a = self.dos({"input_tokens": 50, "cache_creation_input_tokens": 30_000})
        a.ultima -= agente.FRIA + 5
        a.turno("¿y a qué hora?", self.visto.append)
        self.assertEqual(len(self.red.pedidos[1]["messages"]), 1)

    def test_with_something_awaiting_permission_it_is_not_cut(self):
        orden = {"type": "tool_use", "id": "toolu_1", "name": "ejecutar",
                 "input": {"orden": "Get-Date", "para_que": "ver la fecha"}}
        a = self.agente(respuesta([orden], "tool_use", uso=self.LARGA),
                        respuesta([{"type": "text", "text": "Apruébalo."}], uso=self.LARGA),
                        respuesta([{"type": "text", "text": "Sigue esperando."}]))
        a.turno("qué día es", self.visto.append)
        a.ultima -= agente.FRIA + 5
        a.turno("¿sigues ahí?", self.visto.append)
        self.assertGreater(len(self.red.pedidos[2]["messages"]), 1, "olvidó lo que esperaba permiso")

    def test_approving_after_a_pause_continues_the_same_conversation(self):
        orden = {"type": "tool_use", "id": "toolu_1", "name": "recordar_con_permiso", "input": {}}
        hecho = []
        mano = herramientas.Herramienta("recordar_con_permiso", "Una herramienta de prueba que pide permiso.",
                                        {}, lambda a: hecho.append(1) or "hecho", lambda a: "hacer algo",
                                        permiso=True)
        a = self.agente(respuesta([orden], "tool_use", uso=self.LARGA),
                        respuesta([{"type": "text", "text": "Apruébalo."}], uso=self.LARGA),
                        respuesta([{"type": "text", "text": "Hecho."}]), catalogo=(mano,))
        a.turno("hazlo", self.visto.append)
        numero = [e["n"] for e in self.visto if e["t"] == "permiso"][0]
        a.ultima -= agente.FRIA + 5
        a.decide(numero, True, self.visto.append)
        self.assertEqual(hecho, [1])
        self.assertGreater(len(self.red.pedidos[2]["messages"]), 1, "aprobó y LIV ya no sabía de qué iba")


class FallosTests(Caso):
    def test_each_failure_says_what_to_do(self):
        for codigo, espera in ((401, "CLAVE_MALA"), (429, "NUBE_LLENA"), (404, "MODELO_FALTA"),
                               (400, "NUBE_RECHAZA"), (529, "NUBE_CAIDA")):
            a = self.agente(codigo)
            with self.assertRaises(Fallo) as mal:
                a.turno("hola", self.visto.append)
            self.assertEqual(mal.exception.code, espera, codigo)

    def test_a_rejected_request_repeats_what_the_api_said(self):
        a = self.agente(400)
        with self.assertRaises(Fallo) as mal:
            a.turno("hola", self.visto.append)
        self.assertIn("fallo preparado por la prueba", str(mal.exception))

    def test_an_empty_answer_is_a_failure_not_silence(self):
        a = self.agente(respuesta([], "refusal"))
        with self.assertRaises(Fallo) as mal:
            a.turno("hola", self.visto.append)
        self.assertEqual(mal.exception.code, "SIN_RESPUESTA")
        self.assertEqual(a.mensajes, [])


if __name__ == "__main__":
    unittest.main()
