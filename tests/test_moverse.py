"""Pedirle a LIV que se mueva: «salúdame», «date la vuelta», «ponte de cuerpo entero».

Lo que se vigila: que los movimientos que se le ofrecen al modelo son los que su figura sabe hacer,
que lo pedido llega entero a la ventana por los dos caminos (el turno de siempre y la conversación
fluida), y que lo que no sabe hacer se dice en vez de darse por hecho.
"""
import re
import unittest
from pathlib import Path

from nucleo import agente, encargos, fluida, herramientas
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba, respuesta
from tests.test_agente import Caso as CasoAgente, usa

UI = Path(__file__).resolve().parents[1] / "ui"
MOVERSE = herramientas.por_nombre()["moverse"]
HOLA = {"type": "text", "text": "¡Hola!"}


class NombresTests(unittest.TestCase):
    """El mismo nombre en los dos lados: si no, se le pide a su figura algo que no existe."""

    def test_the_gestures_offered_are_the_ones_her_figure_knows(self):
        gestos = (UI / "gestos.js").read_text(encoding="utf-8")
        cuerpo = re.search(r"^const GESTOS = \{\n(.*?)^\};", gestos, re.S | re.M).group(1)
        sabe = re.findall(r"^  (\w+): ?\{", cuerpo, re.M)
        self.assertGreaterEqual(len(sabe), 8, sabe)
        self.assertEqual(sorted(herramientas.GESTOS), sorted(sabe))
        self.assertEqual(MOVERSE.pide["gesto"]["enum"], list(herramientas.GESTOS))

    def test_the_framings_offered_are_the_buttons_of_the_window(self):
        botones = re.findall(r'data-encuadre="(\w+)"', (UI / "index.html").read_text(encoding="utf-8"))
        self.assertEqual(list(herramientas.ENCUADRES), botones)
        self.assertEqual(MOVERSE.pide["encuadre"]["enum"], botones)


class HerramientaTests(unittest.TestCase):
    def test_it_is_told_when_to_use_it_and_when_not(self):
        for dicho in ("cuerpo entero", "«salúdame»", "«date la vuelta»", "No la uses por tu cuenta", "no digas que lo has hecho"):
            self.assertIn(dicho, MOVERSE.para)
        self.assertLess(len(MOVERSE.para), 700, "viaja en cada petición")

    def test_it_asks_for_nothing_and_nothing_leaves_the_pc(self):
        self.assertEqual((MOVERSE.permiso, MOVERSE.sale, MOVERSE.obligado, herramientas.tema("moverse")), (False, False, (), ""))
        self.assertFalse(MOVERSE.espera({"gesto": "saluda"}))
        # Tras leer un correo tampoco: lo peor que puede conseguir quien lo escribió es que LIV salude.
        self.assertFalse(agente.recela(MOVERSE, {"gesto": "saluda"}))
        # Un encargo aparte trabaja donde nadie la ve.
        self.assertNotIn("moverse", encargos.PUEDE)

    def test_what_she_can_do_is_accepted_alone_or_together(self):
        for gesto in herramientas.GESTOS:
            self.assertIn("lo hace ahora", MOVERSE.hace({"gesto": gesto}))
        for encuadre in herramientas.ENCUADRES:
            MOVERSE.hace({"encuadre": encuadre})
        MOVERSE.hace({"gesto": "gira", "encuadre": "entero"})
        MOVERSE.hace({"gesto": "gira", "encuadre": ""})              # quien habla por la línea a veces rellena lo que no pide
        MOVERSE.hace({"gesto": " Gira ", "encuadre": None})

    def test_what_she_cannot_do_is_said(self):
        for args, codigo in (({"gesto": "voltereta"}, "MOVERSE_GESTO"), ({"encuadre": "pies"}, "MOVERSE_ENCUADRE"),
                             ({"gesto": "gira", "encuadre": "pies"}, "MOVERSE_ENCUADRE"),
                             ({}, "MOVERSE_QUE"), ({"gesto": " ", "encuadre": None}, "MOVERSE_QUE")):
            with self.subTest(args), self.assertRaises(Fallo) as mal:
                MOVERSE.hace(args)
            self.assertEqual(mal.exception.code, codigo)

    def test_the_step_reads_as_what_was_asked(self):
        self.assertEqual(MOVERSE.ve({"gesto": "saluda"}), "moverse · saludar")
        self.assertEqual(MOVERSE.ve({"gesto": "gira", "encuadre": "entero"}), "moverse · de cuerpo entero, dar una vuelta")
        self.assertEqual(MOVERSE.ve({"gesto": "voltereta"}), "moverse · voltereta")
        self.assertEqual(MOVERSE.ve({}), "moverse · sin decir cómo")


class TurnoTests(CasoAgente):
    """El camino de siempre: el suceso del turno lleva a la ventana el gesto y el encuadre."""

    def mueve(self, args):
        a = self.agente(respuesta([usa("moverse", args)], "tool_use"), respuesta([HOLA]))
        a.turno("salúdame", self.visto.append)
        return self.de("accion")[0], self.red.pedidos[1]["messages"][2]["content"][0]

    def test_the_step_carries_the_gesture_and_the_framing_and_no_panel(self):
        paso, resultado = self.mueve({"gesto": "saluda", "encuadre": "medio"})
        self.assertEqual(paso, {"t": "accion", "ve": "moverse · de medio cuerpo, saludar", "ok": True, "sale": False,
                                "gesto": "saluda", "encuadre": "medio"})
        self.assertNotIn("is_error", resultado)
        # Llega antes que lo que dice al acompañarlo: la ventana la mueve y luego suena.
        self.assertLess([e["t"] for e in self.visto].index("accion"), [e["t"] for e in self.visto].index("texto"))

    def test_what_was_not_asked_is_not_there(self):
        self.assertNotIn("encuadre", self.mueve({"gesto": "gira", "encuadre": ""})[0])

    def test_only_the_framing(self):
        paso, _ = self.mueve({"encuadre": "entero"})
        self.assertEqual((paso["encuadre"], "gesto" in paso), ("entero", False))

    def test_a_movement_that_does_not_exist_moves_nothing_and_she_is_told(self):
        paso, resultado = self.mueve({"gesto": "voltereta", "encuadre": "entero"})
        self.assertEqual((paso["ok"], "gesto" in paso, "encuadre" in paso), (False, False, False))
        self.assertTrue(resultado["is_error"])
        self.assertIn("no lo sé hacer", resultado["content"])

    def test_the_other_steps_do_not_carry_it(self):
        a = self.agente(respuesta([usa("avisos_puestos", {"gesto": "gira"})], "tool_use"), respuesta([HOLA]))
        a.turno("qué avisos hay", self.visto.append)
        self.assertNotIn("gesto", self.de("accion")[0])


class FluidaTests(unittest.TestCase):
    """La conversación fluida: lo que contesta el servidor a la mano lo lleva igual."""

    def setUp(self):
        casa_de_prueba(self)
        self.agente = agente.Agente(cliente=None)

    def test_she_has_it_there_too_even_without_the_key(self):
        mano = fluida.manos(self.agente)["moverse"]
        config = fluida._config(mano)
        self.assertEqual(config["parameters"]["properties"]["gesto"]["enum"], list(herramientas.GESTOS))
        self.assertEqual(config["parameters"]["required"], [])
        self.assertIn("No la uses por tu cuenta", config["description"])

    def test_what_was_asked_reaches_the_window(self):
        hecho = fluida.usa(self.agente, "moverse", {"gesto": "gira", "encuadre": "entero"})
        self.assertEqual((hecho["ok"], hecho["gesto"], hecho["encuadre"], hecho["sale"]), (True, "gira", "entero", False))
        self.assertNotIn("tema", hecho)
        self.assertNotIn("permiso", hecho)
        self.assertNotIn("encuadre", fluida.usa(self.agente, "moverse", {"gesto": "saluda", "encuadre": ""}))

    def test_a_movement_that_does_not_exist_is_a_failure(self):
        hecho = fluida.usa(self.agente, "moverse", {"gesto": "voltereta"})
        self.assertEqual((hecho["ok"], "gesto" in hecho), (False, False))
        self.assertIn("no lo sé hacer", hecho["dice"])


if __name__ == "__main__":
    unittest.main()
