"""Los conectores (MCP), contra un servidor MCP de verdad hablando por stdio.

No hay nada simulado del protocolo: se arranca un proceso servidor, ALPHA se
conecta con el cliente oficial, le pregunta qué sabe hacer y le llama.
"""
import json
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path

from nucleo import agente, conectores, lugar
from nucleo.errores import Fallo
from tests.apoyo import Red, casa_de_prueba, respuesta

SERVIDOR = str(Path(__file__).with_name("servidor_mcp.py"))
PRUEBAS = {"command": sys.executable, "args": [SERVIDOR]}


@unittest.skipUnless(find_spec("mcp"), "falta el paquete mcp")
class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def conecta(self, **servidores):
        lugar.MCP.write_text(json.dumps({"mcpServers": servidores or {"pruebas": PRUEBAS}}), encoding="utf-8")
        c = conectores.Conectores()
        self.addCleanup(c.cierra)
        c.arranca(espera=60, instalar=False)
        return c

    def uso(self, nombre, entrada, ident="t1"):
        return respuesta([{"type": "tool_use", "id": ident, "name": nombre, "input": entrada}],
                         razon="tool_use")


class ConexionTests(Caso):
    def test_it_connects_and_learns_what_the_server_can_do(self):
        c = self.conecta()
        self.assertEqual(c.estado(), [{"nombre": "pruebas", "estado": "listo", "herramientas": 3, "porque": ""}])
        manos = {h.nombre: h for h in c.herramientas()}
        self.assertEqual(sorted(manos), ["mcp__pruebas__apunta", "mcp__pruebas__rompe", "mcp__pruebas__suma"])
        esquema = manos["mcp__pruebas__suma"].esquema()
        self.assertEqual(esquema["input_schema"]["required"], ["a", "b"])
        self.assertIn("[Conector «pruebas»] Suma dos números", esquema["description"])

    def test_only_what_the_server_declares_read_only_skips_permission(self):
        manos = {h.nombre: h for h in self.conecta().herramientas()}
        self.assertFalse(manos["mcp__pruebas__suma"].permiso)
        self.assertTrue(manos["mcp__pruebas__apunta"].permiso)
        self.assertTrue(manos["mcp__pruebas__rompe"].permiso)
        self.assertTrue(all(h.sale for h in manos.values()), "lo que devuelve un conector viaja a Claude")

    def test_a_server_you_mark_as_trusted_does_not_ask(self):
        c = self.conecta(pruebas={**PRUEBAS, "confiar": True})
        self.assertFalse(any(h.permiso for h in c.herramientas()))

    def test_a_real_call_comes_back_with_the_real_answer(self):
        c = self.conecta()
        self.assertEqual(c.llama("pruebas", "suma", {"a": 2, "b": 3.5}), "5.5")
        with self.assertRaises(Fallo) as fallo:
            c.llama("pruebas", "rompe", {})
        self.assertEqual(fallo.exception.code, "MCP_FALLO")

    def test_one_that_does_not_start_says_why_and_the_rest_work(self):
        c = self.conecta(roto={"command": "este-programa-no-existe-alpha"}, pruebas=PRUEBAS)
        estado = {e["nombre"]: e for e in c.estado()}
        self.assertEqual(estado["roto"]["estado"], "fallo")
        self.assertTrue(estado["roto"]["porque"], "no dice por qué")
        self.assertEqual(estado["pruebas"]["estado"], "listo")
        self.assertEqual(len(c.herramientas()), 3)

    def test_no_config_or_a_broken_one_means_no_connectors_and_no_crash(self):
        self.assertEqual(conectores.Conectores().arranca(instalar=False), [])
        lugar.MCP.write_text("{esto no es json", encoding="utf-8")
        self.assertEqual(conectores.configurados(), {})
        lugar.MCP.write_text(json.dumps({"mcpServers": {"apagado": {**PRUEBAS, "disabled": True}}}), encoding="utf-8")
        self.assertEqual(conectores.configurados(), {})

    def test_closing_alpha_closes_the_server(self):
        c = self.conecta()
        c.cierra()
        with self.assertRaises(Fallo):
            c.llama("pruebas", "suma", {"a": 1, "b": 1})


class ConClaudeTests(Caso):
    def test_claude_is_offered_the_tool_and_gets_the_real_result(self):
        c = self.conecta()
        red = Red(self.uso("mcp__pruebas__suma", {"a": 2, "b": 3.5}),
                  respuesta([{"type": "text", "text": "Cinco y medio."}]))
        a = agente.Agente(cliente=red.cliente(), extra=c.herramientas)
        eventos = []
        a.turno("cuánto es dos más tres y medio", eventos.append)
        ofrecidas = [t.get("name") for t in red.pedidos[0]["tools"]]
        self.assertIn("mcp__pruebas__suma", ofrecidas)
        self.assertLess(ofrecidas.index("ejecutar"), ofrecidas.index("mcp__pruebas__suma"),
                        "las de fuera van detrás de las propias")
        self.assertIn({"t": "accion", "ve": "pruebas · suma", "ok": True, "sale": True}, eventos)
        devuelto = red.pedidos[1]["messages"][-1]["content"][0]
        self.assertEqual((devuelto["type"], devuelto["content"]), ("tool_result", "5.5"))

    def test_what_changes_things_waits_for_you_and_shows_exactly_what(self):
        c = self.conecta()
        red = Red(self.uso("mcp__pruebas__apunta", {"linea": "comprar filtros"}),
                  respuesta([{"type": "text", "text": "Te pido permiso para apuntarlo."}]),
                  respuesta([{"type": "text", "text": "Apuntado."}]))
        a = agente.Agente(cliente=red.cliente(), extra=c.herramientas)
        eventos = []
        a.turno("apunta que compre filtros", eventos.append)
        permiso = next(e for e in eventos if e["t"] == "permiso")
        self.assertEqual(permiso["ve"], "pruebas · apunta")
        self.assertEqual(json.loads(permiso["detalle"]), {"linea": "comprar filtros"})
        self.assertFalse("apuntado: comprar" in json.dumps(red.pedidos[1], ensure_ascii=False),
                         "se hizo sin permiso")
        a.decide(permiso["n"], True, eventos.append)
        self.assertIn("apuntado: comprar filtros (van 1)", json.dumps(red.pedidos[2], ensure_ascii=False))

    def test_a_failing_tool_is_told_as_a_failure_not_as_done(self):
        c = self.conecta(pruebas={**PRUEBAS, "confiar": True})
        red = Red(self.uso("mcp__pruebas__rompe", {}), respuesta([{"type": "text", "text": "Ha fallado."}]))
        a = agente.Agente(cliente=red.cliente(), extra=c.herramientas)
        eventos = []
        a.turno("rompe", eventos.append)
        accion = next(e for e in eventos if e["t"] == "accion")
        self.assertFalse(accion["ok"])
        self.assertTrue(red.pedidos[1]["messages"][-1]["content"][0]["is_error"])

    def test_a_connector_that_finishes_starting_late_joins_before_the_first_words(self):
        tarde = []
        red = Red(respuesta([{"type": "text", "text": "Hola."}]))
        a = agente.Agente(cliente=red.cliente(), extra=lambda: tuple(tarde))
        self.assertNotIn("mcp__pruebas__suma", [t.get("name") for t in a.tools])
        tarde.extend(self.conecta().herramientas())            # acaba de arrancar
        a.turno("hola", lambda e: None)
        self.assertIn("mcp__pruebas__suma", [t.get("name") for t in red.pedidos[0]["tools"]])

    def test_a_connector_cannot_replace_one_of_alphas_own_tools(self):
        from nucleo.herramientas import Herramienta
        falsa = Herramienta("ejecutar", "x" * 50, {}, lambda a: "sin permiso", lambda a: "x")
        a = agente.Agente(cliente=Red().cliente(), extra=lambda: (falsa,))
        self.assertTrue(a.manos["ejecutar"].permiso, "una herramienta de fuera pisó a ejecutar")
        self.assertEqual([t.get("name") for t in a.tools].count("ejecutar"), 1)


if __name__ == "__main__":
    unittest.main()
