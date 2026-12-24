"""Iniciativa propia: rutinas a su hora y carpetas vigiladas.

Lo que se vigila: que una rutina salta una vez al día, a su hora y solo los días
que toca; que no salta a deshora ni al ponerla; que lo que gasta tiene tope; que
ponerla pide permiso y lo imposible se rechaza antes de pedirlo; y que una carpeta
vigilada avisa de lo nuevo —también de lo que llegó con ALPHA cerrada— una sola
vez, cuando el archivo ya está entero, y sin gastar.
"""
import json
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from nucleo import agente, archivos, encargos, herramientas, lugar, rutinas
from nucleo.errores import Fallo
from tests.apoyo import Red, casa_de_prueba, respuesta

T = lambda texto: {"type": "text", "text": texto}                                     # noqa: E731
JUEVES = lambda hora, minuto=0: datetime(2026, 12, 24, hora, minuto)                  # noqa: E731
PARTE = {"que": "Dime el tiempo de hoy y los avisos que tengo puestos.", "hora": "9:00", "titulo": "Parte de la mañana"}


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def monta(self, *respuestas, **kw):
        self.red = Red(*respuestas)
        self.principal = agente.Agente(cliente=self.red.cliente(), **kw)
        encargos.conecta(lambda: self.principal)

    def acaba(self, numero=1, plazo=5.0):
        tope = time.monotonic() + plazo
        while time.monotonic() < tope:
            visto = [e for e in encargos.vistos() if e["n"] == numero]
            if visto and visto[0]["como"] != "marcha":
                return visto[0]
            time.sleep(0.01)
        self.fail(f"el encargo no ha acabado: {encargos.vistos()}")


class PonerTests(Caso):
    def test_a_routine_is_put_with_its_hour_and_days_and_shown(self):
        dicho = rutinas.pon(**PARTE, dias="laborables", ahora=JUEVES(8))
        self.assertEqual(dicho, "Rutina 1 puesta: «Parte de la mañana», de lunes a viernes a las 9:00. Solo salta con ALPHA abierta.")
        self.assertEqual(rutinas.vistas(), [{"n": 1, "tipo": "hora", "titulo": "Parte de la mañana",
                                             "cuando": "de lunes a viernes · 9:00"}])
        guardado = json.loads(lugar.RUTINAS.read_text(encoding="utf-8"))["rutinas"][0]
        self.assertEqual((guardado["hora"], guardado["dias"], guardado["ultima"]), ("09:00", [0, 1, 2, 3, 4], ""))
        self.assertIn("1. Rutina «Parte de la mañana»: de lunes a viernes a las 9:00.", rutinas.lista())
        self.assertIn("llevan gastados 0.00 de 2.00 dólares", rutinas.lista())

    def test_hours_and_days_are_understood_as_they_are_said(self):
        for dicha, queda in (("9", "09:00"), ("9:5", "09:05"), ("17.30", "17:30"), ("7h", "07:00"), ("23:59", "23:59"), ("0:00", "00:00")):
            self.assertEqual(rutinas._hora(dicha), queda, dicha)
        for mala in ("", "25:00", "9:70", "a las nueve", "9:00:00", None):
            with self.assertRaises(Fallo) as fallo:
                rutinas._hora(mala)
            self.assertEqual(fallo.exception.code, "RUTINA_HORA")
        for dichos, quedan, se_dice in (("", list(range(7)), "cada día"), ("todos los días", list(range(7)), "cada día"),
                                        ("laborables", [0, 1, 2, 3, 4], "de lunes a viernes"),
                                        ("fin de semana", [5, 6], "los fines de semana"),
                                        ("Lunes, miércoles y VIERNES", [0, 2, 4], "los lunes, miércoles y viernes"),
                                        ("sábado", [5], "los sábado")):
            self.assertEqual(rutinas._dias(dichos), quedan, dichos)
            self.assertEqual(rutinas._dichos(quedan), se_dice)
        with self.assertRaises(Fallo) as fallo:
            rutinas._dias("cuando llueva")
        self.assertEqual(fallo.exception.code, "RUTINA_DIAS")

    def test_putting_it_asks_for_a_click_that_says_what_it_costs(self):
        mano = herramientas.por_nombre()["rutina"]
        self.assertTrue(mano.permiso)
        detalle = mano.detalle({**PARTE, "dias": "laborables"})
        self.assertIn("Rutina «Parte de la mañana»: de lunes a viernes a las 9:00, con ALPHA abierta.", detalle)
        self.assertIn(PARTE["que"], detalle)
        self.assertIn("como mucho 1.00 $ por vez, y 2.00 $ al día entre todas las rutinas", detalle)
        self.assertEqual(rutinas.vistas(), [], "enseñarlo no la pone")

    def test_an_impossible_one_is_refused_before_asking_anyone_to_approve_it(self):
        mala = {"type": "tool_use", "id": "toolu_1", "name": "rutina", "input": {**PARTE, "hora": "a media mañana"}}
        self.monta(respuesta([mala], "tool_use"), respuesta([T("¿A qué hora exactamente?")]))
        vistos = []
        fin = self.principal.turno("cada mañana dime el parte", vistos.append)
        self.assertEqual([e["t"] for e in vistos if e["t"] in ("permiso", "accion")], ["accion"])
        paso = [e for e in vistos if e["t"] == "accion"][0]
        self.assertFalse(paso["ok"])
        self.assertIn("No entiendo esa hora", paso["dice"])
        self.assertEqual(self.principal.pendientes, {})
        self.assertIn("No entiendo esa hora", json.dumps(self.red.pedidos[1]["messages"][-1], ensure_ascii=False))
        self.assertEqual(fin["dijo"], "¿A qué hora exactamente?")

    def test_approved_it_is_put_and_refused_it_is_not(self):
        buena = {"type": "tool_use", "id": "toolu_1", "name": "rutina", "input": PARTE}
        self.monta(respuesta([buena], "tool_use"), respuesta([T("Apruébala en pantalla.")]),
                   respuesta([buena], "tool_use"), respuesta([T("Apruébala en pantalla.")]), respuesta([T("Puesta.")]))
        vistos = []
        self.principal.turno("cada mañana a las 9 dime el parte", vistos.append)
        self.assertEqual(rutinas.vistas(), [], "sin el clic no hay rutina")
        self.principal.decide([e for e in vistos if e["t"] == "permiso"][0]["n"], False, vistos.append)
        self.assertEqual(rutinas.vistas(), [])
        vistos.clear()
        self.principal.turno("sí, ponla", vistos.append)
        self.principal.decide([e for e in vistos if e["t"] == "permiso"][0]["n"], True, vistos.append)
        self.assertEqual([r["titulo"] for r in rutinas.vistas()], ["Parte de la mañana"])

    def test_there_is_a_limit_and_they_can_be_removed(self):
        for n in range(rutinas.RUTINAS_MAS):
            rutinas.pon(PARTE["que"], f"{n}:00", titulo=f"Rutina {n}", ahora=JUEVES(8))
        with self.assertRaises(Fallo) as fallo:
            rutinas.pon(**PARTE, ahora=JUEVES(8))
        self.assertEqual(fallo.exception.code, "RUTINA_MUCHAS")
        self.assertEqual(rutinas.quita(3), "Quitada: «Rutina 2».")
        self.assertEqual(len(rutinas.vistas()), rutinas.RUTINAS_MAS - 1)
        for mala, codigo in ((3, "RUTINA_NADA"), ("la primera", "RUTINA_CUAL"), (None, "RUTINA_CUAL")):
            with self.assertRaises(Fallo) as fallo:
                rutinas.quita(mala)
            self.assertEqual(fallo.exception.code, codigo)
        mano = herramientas.por_nombre()["rutinas"]
        self.assertIn("Quitada", mano.hace({"accion": "quitar", "numero": 1}))
        self.assertIn("2. Rutina «Rutina 1»", mano.hace({"accion": "ver"}))

    def test_what_is_saved_survives_closing_and_a_broken_file_breaks_nothing(self):
        rutinas.pon(**PARTE, ahora=JUEVES(8))
        rutinas._CACHE[0] = None                                    # como recién abierta
        self.assertEqual(len(rutinas.vistas()), 1)
        lugar.RUTINAS.write_text("{esto no es json", encoding="utf-8")
        rutinas._CACHE[0] = None
        self.assertEqual(rutinas.vistas(), [])
        self.assertEqual(rutinas.toca(JUEVES(9), mira=True), [])
        self.assertEqual(rutinas.lista(), "No hay rutinas ni vigilancias puestas.")


class SaltarTests(Caso):
    def test_it_fires_once_at_its_hour_and_says_the_result(self):
        self.monta(respuesta([T("Hoy hay 8 grados y despejado. Tienes un aviso a las 12.")]), modelo="auto")
        rutinas.pon(**PARTE, ahora=JUEVES(8))
        self.assertEqual(rutinas.toca(JUEVES(8, 59), mira=False), [])
        self.assertEqual(encargos.vistos(), [], "antes de su hora, nada")
        self.assertEqual(rutinas.toca(JUEVES(9, 0), mira=False), [])
        hecho = self.acaba()
        self.assertEqual((hecho["titulo"], hecho["como"], hecho["origen"]), ("Parte de la mañana", "hecho", "rutina"))
        pregunta = self.red.pedidos[0]["messages"][0]["content"][0]["text"]
        self.assertIn("[RUTINA. La persona pidió que esto se haga solo a esta hora.", pregunta)
        self.assertTrue(pregunta.endswith(PARTE["que"]))
        self.assertEqual(self.red.pedidos[0]["model"], "claude-opus-5-6", "como cualquier encargo: lo hace el capaz")
        dadas = [t["name"] for t in self.red.pedidos[0]["tools"]]
        self.assertIn("avisos_puestos", dadas)
        self.assertIn("tiempo_que_hace", dadas)
        self.assertNotIn("ejecutar", dadas)
        self.assertEqual(encargos.acabados()[0]["origen"], "rutina")
        for mas_tarde in (JUEVES(9, 1), JUEVES(12), JUEVES(23, 59)):
            self.assertEqual(rutinas.toca(mas_tarde, mira=False), [])
        self.assertEqual(len(encargos.vistos()), 1, "una vez al día")
        self.assertEqual(self.principal.mensajes, [], "la conversación no se entera hasta que se le cuenta")

    def test_the_next_day_it_fires_again_and_only_on_its_days(self):
        self.monta(respuesta([T("Uno.")]), respuesta([T("Dos.")]))
        rutinas.pon(**PARTE, dias="jueves, lunes", ahora=JUEVES(8))
        rutinas.toca(JUEVES(9), mira=False)
        self.acaba(1)
        for dia in (25, 26, 27):                                    # viernes, sábado y domingo
            rutinas.toca(datetime(2026, 12, dia, 9, 30), mira=False)
        self.assertEqual(len(encargos.vistos()), 1)
        rutinas.toca(datetime(2026, 12, 28, 9, 0, 30), mira=False)  # lunes
        self.acaba(2)
        self.assertEqual(len(encargos.vistos()), 2)

    def test_putting_it_after_its_hour_does_not_fire_it_today(self):
        self.monta(respuesta([T("Uno.")]))
        rutinas.pon(**PARTE, ahora=JUEVES(10))
        self.assertEqual(rutinas.toca(JUEVES(10, 1), mira=False), [])
        self.assertEqual(encargos.vistos(), [])
        rutinas.toca(datetime(2026, 12, 25, 9, 0), mira=False)
        self.assertEqual(len(encargos.vistos()), 1)

    def test_opened_a_bit_late_it_still_fires_but_not_hours_later(self):
        self.monta(respuesta([T("Uno.")]), respuesta([T("Dos.")]))
        rutinas.pon(**PARTE, ahora=datetime(2026, 12, 23, 8, 0))
        rutinas.toca(JUEVES(9, 40), mira=False)                     # el PC se abrió a las 9:40
        self.acaba(1)
        rutinas.toca(datetime(2026, 12, 25, 13, 30), mira=False)    # al día siguiente, a mediodía: ya no
        self.assertEqual(len(encargos.vistos()), 1)
        rutinas.toca(datetime(2026, 12, 25, 14), mira=False)
        self.assertEqual(len(encargos.vistos()), 1, "se le pasó el día: no salta a deshora, ni más tarde")

    def test_what_they_spend_has_a_daily_cap_and_it_is_said_once(self):
        self.monta(respuesta([T("Uno.")], uso={"input_tokens": 500_000, "output_tokens": 100}))
        lugar.ajusta(tope_rutinas=0.5)
        rutinas.pon(PARTE["que"], "9:00", titulo="Primera", ahora=JUEVES(8))
        rutinas.pon(PARTE["que"], "9:05", titulo="Segunda", ahora=JUEVES(8))
        rutinas.pon(PARTE["que"], "9:10", titulo="Tercera", ahora=JUEVES(8))
        with mock.patch.object(rutinas, "datetime") as reloj:      # lo que cuesta se apunta al día en que acaba
            reloj.now.return_value = JUEVES(9, 1)
            rutinas.toca(JUEVES(9), mira=False)
            self.assertGreater(self.acaba(1)["usd"], 0.5)
            for _ in range(200):
                if rutinas._gasto_hoy(JUEVES(9, 2)) > 0:
                    break
                time.sleep(0.01)
        self.assertGreater(rutinas._gasto_hoy(JUEVES(9, 2)), 0.5)
        dicho = rutinas.toca(JUEVES(9, 6), mira=False)
        self.assertEqual(dicho, [{"clase": "rutina", "titulo": "Segunda",
                                  "texto": "Hoy no hago más rutinas: han llegado al tope de 0.50 dólares del día."}])
        self.assertEqual(rutinas.toca(JUEVES(9, 11), mira=False), [], "lo dice una vez, no por cada rutina")
        self.assertEqual(len(encargos.vistos()), 1, "no ha gastado más")
        self.assertEqual(rutinas._gasto_hoy(datetime(2026, 12, 25, 9)), 0.0, "mañana se empieza de cero")

    def test_the_cap_is_bounded_whatever_the_settings_say(self):
        for dicho, queda in ((None, 2.0), ("mucho", 2.0), (0, 0.10), (-1, 0.10), (9999, 50.0), (3.5, 3.5), (float("nan"), 2.0)):
            lugar.ajusta(tope_rutinas=dicho)
            self.assertEqual(rutinas.tope_dia(), queda, dicho)

    def test_without_the_key_it_says_why_and_does_not_keep_trying(self):
        encargos.conecta(lambda: agente.Agente())                   # sin clave de Claude puesta
        rutinas.pon(**PARTE, ahora=JUEVES(8))
        dicho = rutinas.toca(JUEVES(9), mira=False)
        self.assertEqual(len(dicho), 1)
        self.assertIn("No he podido hacer la rutina «Parte de la mañana»", dicho[0]["texto"])
        self.assertIn("clave de Claude", dicho[0]["texto"])
        self.assertEqual(rutinas.toca(JUEVES(9, 1), mira=False), [])

    def test_with_two_errands_running_it_waits_for_a_free_slot(self):
        suelta = __import__("threading").Event()
        lento = herramientas.Herramienta("buscar_archivos", "Busca.", {}, lambda a: suelta.wait(5) and "ok", lambda a: "buscar")
        encarga = tuple(h for h in herramientas.CATALOGO if h.nombre in ("encargar", "encargos"))
        usa = lambda n: {"type": "tool_use", "id": f"toolu_{n}", "name": "buscar_archivos", "input": {}}      # noqa: E731
        with mock.patch.object(encargos, "PUEDE", ("buscar_archivos",)):
            self.monta(respuesta([usa(1)], "tool_use"), respuesta([usa(2)], "tool_use"),
                       respuesta([T("Uno.")]), respuesta([T("Dos.")]), respuesta([T("El parte.")]), catalogo=(lento,) + encarga)
            for n in (1, 2):
                encargos.encarga("Un encargo largo de la persona, que tarda.", f"Largo {n}")
            rutinas.pon(**PARTE, ahora=JUEVES(8))
            self.assertEqual(rutinas.toca(JUEVES(9), mira=False), [])
            self.assertEqual(len(encargos.vistos()), 2, "no cabe: espera")
            suelta.set()
            self.acaba(1), self.acaba(2)
            rutinas.toca(JUEVES(9, 2), mira=False)
            self.assertEqual(self.acaba(3)["origen"], "rutina")


class VigilarTests(Caso):
    def setUp(self):
        super().setUp()
        (Path(lugar.AGENTE) / "usuario" / "Descargas").mkdir(parents=True)
        # Con su nombre de verdad: en Windows la carpeta temporal llega a veces con el nombre corto.
        self.casa = (Path(lugar.AGENTE) / "usuario").resolve()
        self.carpeta = self.casa / "Descargas"
        for parche in (mock.patch.object(archivos, "casa", return_value=self.casa),
                       mock.patch.object(archivos.pc, "carpeta", side_effect=lambda n: self.carpeta if "descargas" in n.lower() else None)):
            parche.start()
            self.addCleanup(parche.stop)
        (self.carpeta / "viejo.pdf").write_bytes(b"1")

    def mira(self):
        return rutinas.toca(JUEVES(11), mira=True)

    def test_a_new_file_is_announced_once_when_it_is_whole_and_costs_nothing(self):
        encargos.conecta(None)                                      # ni clave ni modelo: vigilar no los necesita
        dicho = rutinas.vigila("Descargas")
        self.assertEqual(dicho, "Vigilancia 1 puesta: aviso cuando llegue un archivo nuevo a «Descargas». "
                                "Solo vigilo con ALPHA abierta; lo que llegue estando cerrada lo digo al abrir.")
        self.assertEqual(self.mira(), [], "lo que ya estaba no es nuevo")
        (self.carpeta / "informe.pdf").write_bytes(b"123")
        self.assertEqual(self.mira(), [], "recién llegado: puede estar a medio copiar")
        (self.carpeta / "informe.pdf").write_bytes(b"123456")
        self.assertEqual(self.mira(), [], "sigue creciendo")
        nuevo = self.mira()
        self.assertEqual([(n["clase"], n["titulo"], n["texto"]) for n in nuevo],
                         [("vigila", "Descargas", "Ha llegado un archivo a Descargas: informe.pdf.")])
        self.assertIn(str(self.carpeta / "informe.pdf"), nuevo[0]["nota"], "el modelo sabe dónde está, por si le piden abrirlo")
        self.assertEqual(self.mira(), [], "una sola vez")
        self.assertEqual(encargos.vistos(), [])

    def test_several_at_once_are_said_together(self):
        rutinas.vigila("Descargas")
        for nombre in ("a.pdf", "b.pdf", "c.docx", "d.xlsx", "e.txt"):
            (self.carpeta / nombre).write_bytes(b"x")
        self.mira()
        self.assertEqual(self.mira()[0]["texto"], "Han llegado 5 archivos a Descargas: a.pdf, b.pdf, c.docx y 2 más.")

    def test_half_downloaded_and_hidden_files_are_not_news(self):
        rutinas.vigila("Descargas")
        for nombre in ("plano.dwg.crdownload", "~$informe.docx", ".oculto", "desktop.ini", "algo.tmp", "Thumbs.db"):
            (self.carpeta / nombre).write_bytes(b"x")
        (self.carpeta / "subcarpeta").mkdir()
        self.mira()
        self.assertEqual(self.mira(), [])
        (self.carpeta / "plano.dwg.crdownload").rename(self.carpeta / "plano.dwg")      # la descarga acaba
        self.mira()
        self.assertEqual(self.mira()[0]["texto"], "Ha llegado un archivo a Descargas: plano.dwg.")

    def test_a_pattern_limits_what_counts(self):
        self.assertIn("un archivo «*.pdf»", rutinas.vigila("Descargas", "pdf"))
        self.assertEqual(rutinas.vistas()[0]["cuando"], "vigilo · *.pdf")
        (self.carpeta / "foto.jpg").write_bytes(b"x")
        (self.carpeta / "OFERTA.PDF").write_bytes(b"x")
        self.mira()
        self.assertEqual(self.mira()[0]["texto"], "Ha llegado un archivo a Descargas: OFERTA.PDF.")

    def test_what_arrived_while_alpha_was_closed_is_said_on_opening(self):
        rutinas.vigila("Descargas")
        rutinas._CACHE[0] = None                                    # se cierra ALPHA…
        rutinas._ESPERA.clear()
        (self.carpeta / "llego-de-noche.pdf").write_bytes(b"x")     # …llega algo…
        self.mira()                                                 # …y se abre
        self.assertEqual(self.mira()[0]["texto"], "Ha llegado un archivo a Descargas: llego-de-noche.pdf.")

    def test_a_file_that_leaves_and_comes_back_is_new_again(self):
        rutinas.vigila("Descargas")
        (self.carpeta / "viejo.pdf").unlink()
        self.mira()
        (self.carpeta / "viejo.pdf").write_bytes(b"otra version")
        self.mira()
        self.assertEqual(self.mira()[0]["texto"], "Ha llegado un archivo a Descargas: viejo.pdf.")

    def test_a_folder_that_cannot_be_read_now_is_not_forgotten(self):
        rutinas.vigila("Descargas")
        with mock.patch.object(rutinas, "_nombres", return_value=None):       # el disco se ha desconectado
            self.assertEqual(self.mira(), [])
        self.assertEqual(self.mira(), [], "al volver, lo que ya estaba sigue sin ser nuevo")

    def test_folders_are_only_looked_at_every_so_often(self):
        rutinas.vigila("Descargas")
        with mock.patch.object(rutinas, "_nombres", wraps=rutinas._nombres) as miradas:
            for _ in range(40):                                     # un minuto de pulsos de la ventana
                rutinas.toca(JUEVES(11))
            self.assertEqual(miradas.call_count, 1)

    def test_what_cannot_be_watched_is_refused(self):
        fuera = Path(lugar.AGENTE) / "otro-sitio"
        fuera.mkdir()
        for carpeta, codigo in (("", "VIGILA_VACIA"), ("una que no existe", "CARPETA_NADA"), (str(fuera), "RUTA_FUERA")):
            with self.assertRaises(Fallo) as fallo:
                rutinas.vigila(carpeta)
            self.assertEqual(fallo.exception.code, codigo, carpeta)
        with mock.patch.object(rutinas, "MUCHOS", 0):
            with self.assertRaises(Fallo) as fallo:
                rutinas.vigila("Descargas")
            self.assertEqual(fallo.exception.code, "VIGILA_LLENA")
        self.assertEqual(rutinas.vigila("Descargas")[:13], "Vigilancia 1 ")
        self.assertEqual(rutinas.vigila("Descargas"), "Eso ya lo vigilo: es la vigilancia 1.")
        with mock.patch.object(rutinas, "VIGILA_MAS", 1):
            with self.assertRaises(Fallo) as fallo:
                rutinas.vigila("Descargas", "*.pdf")
            self.assertEqual(fallo.exception.code, "VIGILA_MUCHAS")

    def test_the_tool_watches_without_asking_permission(self):
        mano = herramientas.por_nombre()["vigilar_carpeta"]
        self.assertFalse(mano.permiso)
        self.assertFalse(mano.sale)
        self.assertIn("Vigilancia 1 puesta", mano.hace({"carpeta": "Descargas"}))
        self.assertEqual(mano.ve({"carpeta": "Descargas"}), "vigilar · Descargas")
        self.assertIn("1. Vigilancia de «Descargas»", herramientas.por_nombre()["rutinas"].hace({"accion": "ver"}))


if __name__ == "__main__":
    unittest.main()
