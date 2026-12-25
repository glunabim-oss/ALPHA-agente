"""Encargos aparte: otro agente trabaja en segundo plano mientras se sigue hablando.

Lo que se vigila: que la conversación no espera por el encargo; que quien lo hace
no lleva nada que pida permiso ni que toque el PC; que se puede parar; que no gasta
sin límite; que al acabar se cuenta una sola vez; y que un fallo no tumba nada.
"""
import json
import threading
import time
import unittest
from unittest import mock

from nucleo import agente, encargos, herramientas, lugar, nube, registro
from nucleo.errores import Fallo
from tests.apoyo import Red, casa_de_prueba, respuesta

U = lambda n, nombre, datos: {"type": "tool_use", "id": f"toolu_{n}", "name": nombre, "input": datos}   # noqa: E731
T = lambda texto: {"type": "text", "text": texto}                                                         # noqa: E731
ENCARGA = tuple(h for h in herramientas.CATALOGO if h.nombre in ("encargar", "encargos"))
PIDE = {"encargo": "Resume los informes de la carpeta Documentos y déjalo en un archivo.", "titulo": "Resumir informes"}


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def monta(self, *respuestas, **kw):
        self.red = Red(*respuestas)
        self.principal = agente.Agente(cliente=self.red.cliente(), **kw)
        encargos.conecta(lambda: self.principal)
        return herramientas.por_nombre()

    def acaba(self, numero=1, plazo=5.0):
        tope = time.monotonic() + plazo
        while time.monotonic() < tope:
            visto = [e for e in encargos.vistos() if e["n"] == numero]
            if visto and visto[0]["como"] != "marcha":
                return visto[0]
            time.sleep(0.01)
        self.fail(f"el encargo no ha acabado: {encargos.vistos()}")


class HacerTests(Caso):
    def test_it_starts_at_once_works_apart_and_is_told_once(self):
        manos = self.monta(respuesta([U(1, "buscar_archivos", {"nombre": "informe"})], "tool_use"),
                           respuesta([T("He resumido tres informes; el resumen está en Documentos, ALPHA.")]))
        dicho = manos["encargar"].hace(PIDE)
        self.assertIn("Encargo 1 en marcha: «Resumir informes»", dicho)
        self.assertIn("sigue atendiéndola", dicho)
        hecho = self.acaba()
        self.assertEqual((hecho["como"], hecho["pasos"], hecho["titulo"]), ("hecho", 1, "Resumir informes"))
        self.assertEqual(hecho["dice"], "He resumido tres informes; el resumen está en Documentos, ALPHA.")
        self.assertGreater(hecho["usd"], 0)
        self.assertEqual(encargos.acabados(), [{"n": 1, "titulo": "Resumir informes", "como": "hecho", "dice": hecho["dice"],
                                                "origen": ""}])
        self.assertEqual(encargos.acabados(), [], "se cuenta una sola vez")
        # Quien lo hace no ha oído la conversación: recibe el encargo entero, y sabe que está solo.
        pregunta = self.red.pedidos[0]["messages"][0]["content"][0]["text"]
        self.assertIn("ENCARGO APARTE", pregunta)
        self.assertTrue(pregunta.endswith(PIDE["encargo"]))
        self.assertEqual(self.principal.mensajes, [], "la conversación con la persona no se ha tocado")
        self.assertEqual(registro.ultimos(1)[0]["encargo"], "Resumir informes")
        self.assertAlmostEqual(nube.gasto()["usd"], hecho["usd"], places=3)

    def test_it_is_written_down_and_charged_before_it_shows_as_finished(self):
        # Quien ve un encargo acabado ya lo encuentra en el registro y cobrado. Si se diera por acabado antes,
        # habría un instante en que está «hecho» y no consta en ningún sitio (en Windows, esta carrera se perdía).
        orden = []
        de_verdad = registro.apunta

        def apunta(dato):
            orden.append(("registro", encargos.vistos()[0]["como"]))
            de_verdad(dato)

        self.monta(respuesta([T("Hecho.")]))
        with mock.patch.object(registro, "apunta", apunta):
            encargos.encarga(PIDE["encargo"], "Algo", al_acabar=lambda e: orden.append(("cobro", encargos.vistos()[0]["como"])))
            hecho = self.acaba()
        self.assertEqual(hecho["como"], "hecho")
        self.assertEqual(orden, [("registro", "marcha"), ("cobro", "marcha")])
        self.assertEqual(registro.ultimos(1)[0]["encargo"], "Algo")

    def test_whoever_does_it_carries_nothing_that_asks_permission_or_touches_the_pc(self):
        de_fuera = (herramientas.Herramienta("mcp_leer", "Lee.", {}, lambda a: "ok", lambda a: "leer"),
                    herramientas.Herramienta("mcp_borrar", "Borra.", {}, lambda a: "ok", lambda a: "borrar", permiso=True))
        manos = self.monta(respuesta([T("Hecho.")]), extra=lambda: de_fuera)
        manos["encargar"].hace(PIDE)
        self.acaba()
        dadas = [t["name"] for t in self.red.pedidos[0]["tools"]]
        self.assertEqual(dadas, ["buscar_archivos", "leer_archivo", "escribir_archivo", "avisos_puestos", "habilidad",
                                 "tiempo_que_hace", "mirar_archivo", "correo", "leer_correo", "agenda", "tareas", "mcp_leer",
                                 "web_search"])
        for prohibida in ("ejecutar", "abrir", "equipo", "ver_pantalla", "recordar", "olvidar", "encargar", "avisar",
                          "quitar_aviso", "rutina", "vigilar_carpeta", "rutinas", "lo_hablado", "borrar_lo_hablado",
                          "cambiar_caracter", "guardar_habilidad", "mcp_borrar", "apuntar_tarea", "cambiar_tarea",
                          "borrar_tarea"):
            self.assertNotIn(prohibida, dadas)
        todas = herramientas.por_nombre()
        self.assertFalse(any(todas[n].permiso for n in encargos.PUEDE))

    def test_the_conversation_goes_on_while_it_works(self):
        entro, suelta = threading.Event(), threading.Event()

        def lenta(a):
            entro.set()
            suelta.wait(5)
            return "tres archivos"
        lento = herramientas.Herramienta("buscar_archivos", "Busca.", {}, lenta, lambda a: "buscar archivos · informe")
        with mock.patch.object(encargos, "PUEDE", ("buscar_archivos",)):
            manos = self.monta(respuesta([U(1, "buscar_archivos", {})], "tool_use"),      # el encargo
                               respuesta([T("Claro, dime.")]),                             # la conversación
                               respuesta([T("Encontré tres archivos.")]),                  # el encargo, al acabar
                               catalogo=(lento,) + ENCARGA)
            self.assertIn("en marcha", herramientas.por_nombre()["encargar"].hace(PIDE))
            self.assertTrue(entro.wait(3))
            en_marcha = encargos.vistos()[0]
            self.assertEqual((en_marcha["como"], en_marcha["paso"]), ("marcha", "empezando"))
            fin = self.principal.turno("¿sigues ahí?", lambda ev: None)       # no espera por el encargo
            self.assertEqual(fin["dijo"], "Claro, dime.")
            self.assertIn("va por: empezando", manos["encargos"].hace({"accion": "ver"}))
            self.assertIn("sigue en marcha", manos["encargos"].hace({"accion": "resultado"}))
            suelta.set()
            self.assertEqual(self.acaba()["dice"], "Encontré tres archivos.")
        self.assertIn("Encontré tres archivos.", manos["encargos"].hace({"accion": "resultado", "numero": 1}))

    def test_it_can_be_stopped(self):
        entro, suelta = threading.Event(), threading.Event()

        def lenta(a):
            entro.set()
            suelta.wait(5)
            return "ok"
        lento = herramientas.Herramienta("buscar_archivos", "Busca.", {}, lenta, lambda a: "buscar archivos · informe")
        with mock.patch.object(encargos, "PUEDE", ("buscar_archivos",)):
            manos = self.monta(respuesta([U(1, "buscar_archivos", {})], "tool_use"), catalogo=(lento,) + ENCARGA)
            manos["encargar"].hace(PIDE)
            self.assertTrue(entro.wait(3))
            self.assertIn("Parando el encargo 1", manos["encargos"].hace({"accion": "parar"}))
            suelta.set()
            parado = self.acaba()
        self.assertEqual(parado["como"], "parado")
        self.assertIn("Lo has parado", parado["dice"])
        self.assertEqual(len(self.red.pedidos), 1, "no volvió a llamar a Claude")
        self.assertEqual(encargos.acabados(), [], "quien lo paró ya lo sabe: no se anuncia")
        with self.assertRaises(Fallo) as fallo:
            encargos.para(1)
        self.assertEqual(fallo.exception.code, "ENCARGO_QUIETO")

    def test_it_stops_at_the_spending_cap(self):
        lugar.ajusta(tope_encargo=0.05)
        vueltas = [respuesta([U(n, "buscar_archivos", {"nombre": "x"})], "tool_use", {"input_tokens": 40_000}) for n in range(1, 9)]
        manos = self.monta(*vueltas, modelo="claude-opus-5-6")
        manos["encargar"].hace(PIDE)
        parado = self.acaba()
        self.assertEqual(parado["como"], "tope")
        self.assertIn("tope de gasto de un encargo (0.05 dólares)", parado["dice"])
        self.assertIn("Hasta ahí llegué a: buscar archivos", parado["dice"])
        self.assertLess(len(self.red.pedidos), 8, "no siguió gastando")
        self.assertGreaterEqual(parado["usd"], 0.05)
        self.assertAlmostEqual(nube.gasto()["usd"], parado["usd"], places=3, msg="lo gastado se apunta aunque se pare")

    def test_the_cap_is_bounded_whatever_the_settings_say(self):
        for dicho, queda in ((None, 1.0), ("mucho", 1.0), (0, 0.05), (-3, 0.05), (500, 20.0), (2.5, 2.5), (float("nan"), 1.0)):
            lugar.ajusta(tope_encargo=dicho)
            self.assertEqual(encargos.tope(), queda, dicho)

    def test_running_out_of_steps_is_told_as_half_done(self):
        with mock.patch.object(encargos, "PASOS", 2):
            manos = self.monta(respuesta([T("Voy."), U(1, "buscar_archivos", {"nombre": "a"})], "tool_use"),
                               respuesta([U(2, "buscar_archivos", {"nombre": "b"})], "tool_use"))
            manos["encargar"].hace(PIDE)
            medias = self.acaba()
        self.assertEqual(medias["como"], "medias")
        self.assertIn("demasiados pasos", medias["dice"])

    def test_a_failure_is_told_and_breaks_nothing(self):
        manos = self.monta(500, respuesta([T("Sigo aquí.")]))
        manos["encargar"].hace(PIDE)
        roto = self.acaba()
        self.assertEqual(roto["como"], "fallo")
        self.assertNotIn("Traceback", roto["dice"])
        self.assertEqual(encargos.acabados()[0]["como"], "fallo")
        self.assertEqual(self.principal.turno("hola", lambda ev: None)["dijo"], "Sigo aquí.")


class LimitesTests(Caso):
    def test_an_empty_errand_or_no_key_is_refused(self):
        manos = self.monta()
        for vacio in ({}, {"encargo": ""}, {"encargo": "hazlo"}):
            with self.assertRaises(Fallo) as fallo:
                manos["encargar"].hace(vacio)
            self.assertEqual(fallo.exception.code, "ENCARGO_VACIO")
        encargos.conecta(None)
        with self.assertRaises(Fallo) as fallo:
            manos["encargar"].hace(PIDE)
        self.assertEqual(fallo.exception.code, "ENCARGO_NO")
        encargos.conecta(lambda: agente.Agente())                  # sin clave de Claude puesta
        with self.assertRaises(Fallo) as fallo:
            manos["encargar"].hace(PIDE)
        self.assertEqual(fallo.exception.code, "ENCARGO_NO")
        self.assertEqual(encargos.vistos(), [])

    def test_only_two_at_a_time(self):
        suelta = threading.Event()
        lento = herramientas.Herramienta("buscar_archivos", "Busca.", {}, lambda a: suelta.wait(5) and "ok",
                                         lambda a: "buscar")
        with mock.patch.object(encargos, "PUEDE", ("buscar_archivos",)):
            manos = self.monta(*[respuesta([U(n, "buscar_archivos", {})], "tool_use") for n in (1, 2)],
                               respuesta([T("Uno.")]), respuesta([T("Dos.")]), respuesta([T("Tres.")]),
                               catalogo=(lento,) + ENCARGA)
            manos = herramientas.por_nombre()
            manos["encargar"].hace(PIDE)
            manos["encargar"].hace({**PIDE, "titulo": "Otro"})
            with self.assertRaises(Fallo) as fallo:
                manos["encargar"].hace({**PIDE, "titulo": "El tercero"})
            self.assertEqual(fallo.exception.code, "ENCARGO_MUCHOS")
            with self.assertRaises(Fallo) as fallo:               # con dos en marcha hay que decir cuál
                manos["encargos"].hace({"accion": "parar"})
            self.assertEqual(fallo.exception.code, "ENCARGO_CUAL")
            suelta.set()
            self.acaba(1), self.acaba(2)
            self.assertIn("Encargo 3 en marcha", manos["encargar"].hace({**PIDE, "titulo": "El tercero"}))
            self.acaba(3)
        self.assertEqual([e["n"] for e in encargos.vistos()], [3, 2, 1], "el más nuevo, primero")

    def test_a_number_that_does_not_exist_is_said(self):
        manos = self.monta()
        self.assertEqual(manos["encargos"].hace({"accion": "ver"}), "No hay encargos, ni en marcha ni terminados.")
        for accion in ("resultado", "parar"):
            with self.assertRaises(Fallo) as fallo:
                manos["encargos"].hace({"accion": accion, "numero": 7})
            self.assertEqual(fallo.exception.code, "ENCARGO_NADA")

    def test_closing_alpha_stops_them(self):
        suelta = threading.Event()
        lento = herramientas.Herramienta("buscar_archivos", "Busca.", {}, lambda a: suelta.wait(5) and "ok",
                                         lambda a: "buscar")
        with mock.patch.object(encargos, "PUEDE", ("buscar_archivos",)):
            manos = self.monta(respuesta([U(1, "buscar_archivos", {})], "tool_use"), catalogo=(lento,) + ENCARGA)
            manos["encargar"].hace(PIDE)
            encargos.cierra()
            suelta.set()
            self.assertEqual(self.acaba()["como"], "parado")

    def test_the_month_total_survives_two_writers(self):
        hilos = [threading.Thread(target=lambda: [nube.apunta(0.001) for _ in range(40)]) for _ in range(4)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()
        self.assertEqual(nube.gasto()["llamadas"], 160)
        self.assertAlmostEqual(nube.gasto()["usd"], 0.16, places=6)
        self.assertEqual(json.loads(lugar.GASTO.read_text(encoding="utf-8"))["llamadas"], 160)


if __name__ == "__main__":
    unittest.main()
