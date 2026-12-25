"""Las tareas: lo que la persona tiene pendiente de hacer.

Lo que se vigila: que una tarea se apunte una vez y con la fecha que se dijo, que
«ya lo hice» encuentre la tarea sin tener que saberse su numero (y que, si encajan
varias, pregunte en vez de adivinar), que lo vencido salga lo primero, que un clic
en la ventana no pase por Claude, y que un archivo estropeado no rompa nada.
"""
import datetime as dt
import json
import unittest

from nucleo import agente, encargos, herramientas, lugar, tablero, tareas
from nucleo.errores import Fallo
from tests.apoyo import Red, casa_de_prueba, respuesta
from tests.test_servidor import Caso as CasoServidor

# Un jueves por la tarde: «viernes» es el dia siguiente y «jueves», el de la semana que viene.
AHORA = dt.datetime(2026, 12, 24, 18, 0)
HOY = AHORA.date()


class Base(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def falla(self, codigo, trabajo, *args, **kw):
        with self.assertRaises(Fallo) as visto:
            trabajo(*args, **kw)
        self.assertEqual(visto.exception.code, codigo, str(visto.exception))
        return str(visto.exception)

    def pon(self, *args, **kw):
        return tareas.pon(*args, ahora=AHORA, **kw)

    def todas(self):
        return tareas._todo()["tareas"]


class ApuntarTests(Base):
    def test_a_task_is_written_down_with_its_number_and_said_back(self):
        dicho = self.pon("Revisar las mediciones de la planta 2")
        self.assertEqual(dicho, "Tarea apuntada, n.º 1: Revisar las mediciones de la planta 2.")
        (t,) = self.todas()
        self.assertEqual((t["id"], t["texto"], t["para"], t["proyecto"], t["hecha"], t["acabada"]),
                         (1, "Revisar las mediciones de la planta 2", "", "", False, None))

    def test_the_deadline_is_understood_like_the_days_of_the_agenda(self):
        self.assertIn("para mañana", self.pon("Pedir presupuesto", "mañana"))
        self.assertIn("para hoy", self.pon("Llamar a Luis", "hoy"))
        self.assertIn("para el jueves 31 de diciembre", self.pon("Entregar el informe", "jueves"))
        self.assertIn("para el lunes 4 de enero de 2027", self.pon("Renovar la licencia", "2027-01-04"))
        self.assertIn("vencida hace 3 días", self.pon("Mandar el acta", "2026-12-21"))
        self.assertEqual([t["para"] for t in self.todas()],
                         ["2026-12-25", "2026-12-24", "2026-12-31", "2027-01-04", "2026-12-21"])

    def test_the_project_goes_with_it(self):
        self.assertTrue(self.pon("Revisar conductos", proyecto="  Planta   2 ").endswith("proyecto «Planta 2»."))

    def test_what_says_nothing_or_has_no_real_date_is_refused(self):
        self.falla("TAREA_VACIA", self.pon, "   ")
        self.falla("TAREA_VACIA", self.pon, None)
        self.falla("AGENDA_DIA", self.pon, "Llamar", "el día del juicio")
        self.assertEqual(self.todas(), [], "nada a medias")

    def test_the_text_is_cleaned_and_cut(self):
        self.pon("  Llamar \n al\tproveedor\u200b  " + "x" * 400)
        (t,) = self.todas()
        self.assertTrue(t["texto"].startswith("Llamar al proveedor x"))
        self.assertEqual(len(t["texto"]), tareas.TEXTO)

    def test_the_same_task_is_not_written_twice(self):
        self.pon("Pedir presupuesto de la enfriadora")
        dicho = self.pon("pedir  PRESUPUESTO de la enfriadora")
        self.assertTrue(dicho.startswith("Esa tarea ya estaba apuntada: n.º 1"), dicho)
        self.assertEqual(len(self.todas()), 1)
        # Una ya hecha no cuenta: se puede volver a apuntar.
        tareas.cambia(1, hecha=True)
        self.assertIn("n.º 2", self.pon("Pedir presupuesto de la enfriadora"))

    def test_there_is_a_limit_to_what_is_pending(self):
        tope, tareas.TOPE = tareas.TOPE, 3
        self.addCleanup(setattr, tareas, "TOPE", tope)
        for n in range(3):
            self.pon(f"Tarea {n}")
        self.falla("TAREAS_LLENO", self.pon, "Una más")
        tareas.cambia(1, hecha=True)
        self.pon("Una más")                       # al acabar una, cabe otra


class CambiarTests(Base):
    def setUp(self):
        super().setUp()
        self.pon("Revisar las mediciones de la planta 2", "viernes", "Planta 2")
        self.pon("Pedir presupuesto de la enfriadora")
        self.pon("Pedir presupuesto de las rejillas")

    def test_done_by_number_and_it_says_how_many_are_left(self):
        dicho = tareas.cambia(2, hecha=True, ahora=AHORA)
        self.assertEqual(dicho, "Hecha, n.º 2: Pedir presupuesto de la enfriadora · hecha. Quedan 2 pendientes.")
        t = self.todas()[1]
        self.assertTrue(t["hecha"] and t["acabada"] > 0)
        self.assertTrue(tareas.cambia(1, hecha=True, ahora=AHORA).endswith("Queda 1 pendiente."))

    def test_done_by_a_few_words_without_knowing_the_number(self):
        dicho = tareas.cambia(busca="enfriadora", hecha=True, ahora=AHORA)
        self.assertIn("n.º 2", dicho)
        # Sin tildes ni mayusculas, y con las palabras en cualquier orden.
        self.assertIn("n.º 1", tareas.cambia(busca="MEDICIONES revisar", hecha=True, ahora=AHORA))
        # El nombre del proyecto tambien sirve para decir cual.
        self.pon("Dibujar el esquema", proyecto="Nave Hidrotec")
        self.assertIn("n.º 4", tareas.cambia(busca="hidrotec", hecha=True, ahora=AHORA))

    def test_if_several_fit_it_asks_instead_of_guessing(self):
        dicho = self.falla("TAREA_VARIAS", tareas.cambia, busca="presupuesto", hecha=True)
        self.assertIn("n.º 2", dicho)
        self.assertIn("n.º 3", dicho)
        self.assertFalse(any(t["hecha"] for t in self.todas()))
        self.falla("TAREA_NADA", tareas.cambia, busca="ascensor", hecha=True)
        self.falla("TAREA_NADA", tareas.cambia, 99, hecha=True)
        self.falla("TAREA_NUMERO", tareas.cambia, "la tercera", hecha=True)
        self.falla("TAREA_NUMERO", tareas.cambia, hecha=True)

    def test_a_pending_one_wins_over_one_already_done(self):
        tareas.cambia(2, hecha=True)
        self.pon("Pedir presupuesto de la enfriadora nueva")
        self.assertIn("n.º 4", tareas.cambia(busca="enfriadora", hecha=True, ahora=AHORA))
        # Y si solo queda la hecha, se puede volver a dejar pendiente por sus palabras.
        dicho = tareas.cambia(busca="rejillas", hecha=True, ahora=AHORA)
        self.assertIn("n.º 3", dicho)
        self.assertEqual(tareas.cambia(busca="rejillas", hecha=False, ahora=AHORA),
                         "Cambiada, n.º 3: Pedir presupuesto de las rejillas.")
        self.assertEqual((self.todas()[2]["hecha"], self.todas()[2]["acabada"]), (False, None))

    def test_only_what_is_said_changes(self):
        tareas.cambia(1, texto="Revisar las mediciones de la planta 3", ahora=AHORA)
        t = self.todas()[0]
        self.assertEqual((t["texto"], t["para"], t["proyecto"]), ("Revisar las mediciones de la planta 3", "2026-12-25", "Planta 2"))
        tareas.cambia(1, para="lunes", ahora=AHORA)
        self.assertEqual((self.todas()[0]["para"], self.todas()[0]["proyecto"]), ("2026-12-28", "Planta 2"))
        tareas.cambia(1, proyecto="", ahora=AHORA)
        self.assertEqual((self.todas()[0]["para"], self.todas()[0]["proyecto"]), ("2026-12-28", ""))
        for dicho in ("sin fecha", "", "Ninguna"):
            tareas.cambia(1, para="lunes", ahora=AHORA)
            tareas.cambia(1, para=dicho, ahora=AHORA)
            self.assertEqual(self.todas()[0]["para"], "", dicho)
        self.falla("TAREA_VACIA", tareas.cambia, 1, texto="  ")

    def test_deleting_takes_it_off_the_list(self):
        self.assertEqual(tareas.quita(2), "Borrada la tarea n.º 2: Pedir presupuesto de la enfriadora.")
        self.assertEqual([t["id"] for t in self.todas()], [1, 3])
        self.assertIn("n.º 3", tareas.quita(busca="rejillas"))
        self.falla("TAREA_NADA", tareas.quita, 2)
        # El numero de una borrada no se vuelve a usar.
        self.assertIn("n.º 4", self.pon("Otra cosa"))


class MirarTests(Base):
    def test_with_nothing_pending_it_says_so(self):
        self.assertEqual(tareas.mira(ahora=AHORA), "No hay tareas pendientes.")
        self.assertEqual(tareas.mira("Planta 2", ahora=AHORA), "No hay tareas pendientes del proyecto «Planta 2».")
        self.assertEqual(tareas.mira(hechas=True, ahora=AHORA), "No hay tareas pendientes.\nNo hay tareas hechas guardadas.")

    def test_what_is_overdue_comes_first_then_by_date_then_the_rest_as_they_came(self):
        self.pon("Sin fecha, la primera")
        self.pon("Para el lunes", "lunes")
        self.pon("Vencida", "2026-12-20")
        self.pon("Para hoy", "hoy")
        self.pon("Sin fecha, la segunda")
        lineas = tareas.mira(ahora=AHORA).split("\n")
        self.assertEqual(lineas[0], "5 tareas pendientes, 1 vencida (hoy es jueves 24 de diciembre de 2026):")
        self.assertEqual([l.split(": ", 1)[1].split(" · ")[0] for l in lineas[1:]],
                         ["Vencida", "Para hoy", "Para el lunes", "Sin fecha, la primera", "Sin fecha, la segunda"])
        self.assertEqual(lineas[1], "- n.º 3: Vencida · vencida hace 4 días")

    def test_one_project_and_the_last_done(self):
        self.pon("Revisar conductos", proyecto="Planta 2")
        self.pon("Dibujar el esquema", proyecto="Nave Hidrotec")
        self.pon("Llamar al banco")
        tareas.cambia(1, hecha=True)
        visto = tareas.mira("planta", hechas=True, ahora=AHORA)
        self.assertEqual(visto, "No hay tareas pendientes del proyecto «planta».\nÚltimas hechas:\n"
                                "- n.º 1: Revisar conductos · hecha · proyecto «Planta 2»")
        self.assertEqual(tareas.mira("hidrotec", ahora=AHORA).split("\n")[0],
                         "1 tarea pendiente del proyecto «hidrotec» (hoy es jueves 24 de diciembre de 2026):")
        self.assertNotIn("hecha", tareas.mira(ahora=AHORA), "sin pedirlas, las hechas no salen")

    def test_a_long_list_is_cut_and_says_so(self):
        for n in range(tareas.LISTA + 5):
            self.pon(f"Tarea {n}")
        lineas = tareas.mira(ahora=AHORA).split("\n")
        self.assertEqual(len(lineas), tareas.LISTA + 2)
        self.assertEqual(lineas[-1], "… y 5 más.")


class VentanaTests(Base):
    def test_with_nothing_the_card_is_empty(self):
        self.assertEqual(tareas.vistas(AHORA), {"pendientes": [], "hechas": [], "total": 0, "vencidas": 0, "hoy": 0,
                                                "hechas_hoy": 0})

    def test_what_the_card_gets(self):
        self.pon("Para hoy", "hoy", "Planta 2")
        self.pon("Vencida", "2026-12-22")
        self.pon("Sin fecha")
        visto = tareas.vistas(AHORA)
        self.assertEqual(visto["pendientes"], [
            {"n": 2, "texto": "Vencida", "para": "2026-12-22", "dias": -2, "plazo": "hace 2 días", "proyecto": "",
             "hecha": False, "dicho": "n.º 2: Vencida · vencida hace 2 días"},
            {"n": 1, "texto": "Para hoy", "para": "2026-12-24", "dias": 0, "plazo": "hoy", "proyecto": "Planta 2",
             "hecha": False, "dicho": "n.º 1: Para hoy · para hoy · proyecto «Planta 2»"},
            {"n": 3, "texto": "Sin fecha", "para": "", "dias": None, "plazo": "", "proyecto": "", "hecha": False,
             "dicho": "n.º 3: Sin fecha"}])
        self.assertEqual((visto["total"], visto["vencidas"], visto["hoy"], visto["hechas_hoy"]), (3, 1, 1, 0))
        json.dumps(visto)                         # todo lo que va a la ventana se puede mandar

    def test_the_deadline_is_said_in_two_words_for_the_window(self):
        dichos = {"2026-12-20": "hace 4 días", "2026-12-23": "ayer", "2026-12-24": "hoy", "2026-12-25": "mañana",
                  "2026-12-26": "sáb 26", "2026-12-30": "mié 30", "2026-12-31": "31 dic", "2027-01-04": "4 ene 2027",
                  "2025-12-24": "hace 365 días"}
        for para, dicho in dichos.items():
            self.assertEqual(tareas._corto(para, HOY), dicho, para)
        self.assertEqual(tareas._corto("", HOY), "")

    def test_the_calendar_gets_what_is_due_each_day_of_a_month(self):
        self.pon("Entregar el informe", "2026-12-31")
        self.pon("Revisar", "hoy", "Planta 2")
        self.pon("Otra de hoy", "hoy")
        self.pon("La de enero", "2027-01-04")
        self.pon("Sin fecha")
        self.pon("Ya hecha", "hoy")
        tareas.cambia(busca="ya hecha", hecha=True)
        mes = tareas.del_mes(2026, 12, AHORA)
        self.assertEqual(list(mes), ["2026-12-24", "2026-12-31"], "solo los días con algo pendiente, en orden")
        self.assertEqual([(t["n"], t["texto"], t["proyecto"], t["plazo"]) for t in mes["2026-12-24"]],
                         [(2, "Revisar", "Planta 2", "hoy"), (3, "Otra de hoy", "", "hoy")])
        self.assertEqual([t["texto"] for t in tareas.del_mes(2027, 1, AHORA)["2027-01-04"]], ["La de enero"])
        self.assertEqual(tareas.del_mes(2026, 11, AHORA), {})
        # Un mes que no vale es el de hoy, como en la agenda.
        for anio, mes_ in ((None, None), ("x", 3), (2026, 13), (2026, 0)):
            self.assertEqual(list(tareas.del_mes(anio, mes_, AHORA)), ["2026-12-24", "2026-12-31"], (anio, mes_))
        json.dumps(mes)

    def test_only_the_most_urgent_fit_but_the_count_is_of_all(self):
        for n in range(tareas.A_LA_VISTA + 4):
            self.pon(f"Tarea {n}")
        visto = tareas.vistas(AHORA)
        self.assertEqual((len(visto["pendientes"]), visto["total"]), (tareas.A_LA_VISTA, tareas.A_LA_VISTA + 4))

    def test_what_was_done_today_stays_in_sight_crossed_out_and_yesterdays_does_not(self):
        for texto in ("Una", "Dos", "Tres"):
            self.pon(texto)
        tareas.cambia(1, hecha=True)
        tareas.cambia(2, hecha=True)
        todo = tareas._todo()
        todo["tareas"][0]["acabada"] = (dt.datetime.now() - dt.timedelta(days=1, hours=1)).timestamp()
        tareas._guarda(todo)
        visto = tareas.vistas()
        self.assertEqual([t["n"] for t in visto["hechas"]], [2])
        self.assertEqual((visto["hechas"][0]["hecha"], visto["hechas_hoy"], visto["total"]), (True, 1, 1))

    def test_a_click_adds_ticks_unticks_and_deletes_without_claude(self):
        visto = tareas.desde_ventana({"pon": "Llamar al proveedor"})
        self.assertEqual([t["texto"] for t in visto["pendientes"]], ["Llamar al proveedor"])
        visto = tareas.desde_ventana({"n": 1, "hecha": True})
        self.assertEqual((visto["pendientes"], [t["n"] for t in visto["hechas"]]), ([], [1]))
        visto = tareas.desde_ventana({"n": 1, "hecha": False})
        self.assertEqual(([t["n"] for t in visto["pendientes"]], visto["hechas"]), ([1], []))
        visto = tareas.desde_ventana({"n": 1, "quita": True})
        self.assertEqual(visto["total"], 0)
        self.falla("TAREA_ORDEN", tareas.desde_ventana, {"n": 1})
        self.falla("TAREA_VACIA", tareas.desde_ventana, {"pon": ""})
        self.falla("TAREA_NADA", tareas.desde_ventana, {"n": 5, "hecha": True})

    def test_the_panels_carry_the_tasks(self):
        self.pon("Revisar conductos")
        self.assertEqual(tablero.vivo(True)["tareas"]["total"], 1)


class ArchivoTests(Base):
    def test_the_file_is_hers_and_readable(self):
        self.pon("Revisar conductos", "hoy", "Planta 2")
        guardado = json.loads(lugar.TAREAS.read_text(encoding="utf-8"))
        self.assertEqual(guardado["siguiente"], 2)
        self.assertEqual(guardado["tareas"][0]["texto"], "Revisar conductos")

    def test_a_broken_file_breaks_nothing(self):
        for malo in ("{", "[]", '"hola"', '{"tareas": 5}', '{"tareas": [1, "x", {"id": "no"}, {"id": 2}], "siguiente": "y"}',
                     '{"tareas": [{"id": 3, "texto": "Sigue aquí", "para": "ayer", "hecha": "sí", "acabada": "nunca"}]}'):
            lugar.TAREAS.parent.mkdir(parents=True, exist_ok=True)
            lugar.TAREAS.write_text(malo, encoding="utf-8")
            tareas.mira()
            tareas.vistas()
        (t,) = self.todas()
        self.assertEqual((t["id"], t["texto"], t["para"], t["hecha"], t["acabada"]), (3, "Sigue aquí", "", True, None))
        self.assertIn("n.º 4", self.pon("La siguiente"), "el número sigue al más alto que hubiera")

    def test_only_the_last_done_are_kept(self):
        tope, tareas.HECHAS = tareas.HECHAS, 3
        self.addCleanup(setattr, tareas, "HECHAS", tope)
        for n in range(6):
            self.pon(f"Tarea {n}")
        for n in range(1, 6):
            tareas.cambia(n, hecha=True)
            todo = tareas._todo()
            for t in todo["tareas"]:
                if t["id"] == n:
                    t["acabada"] = 1000.0 + n     # cada una acabada despues de la anterior
            tareas._guarda(todo)
        self.assertEqual([t["id"] for t in self.todas()], [3, 4, 5, 6], "las tres últimas hechas y la pendiente")


class HerramientasTests(Base):
    def mano(self, nombre):
        return herramientas.por_nombre()[nombre]

    def test_alpha_writes_looks_ticks_and_deletes(self):
        self.assertIn("n.º 1", self.mano("apuntar_tarea").hace({"texto": "Pedir presupuesto de la enfriadora", "para": "mañana"}))
        self.assertIn("n.º 2", self.mano("apuntar_tarea").hace({"texto": "Revisar conductos", "proyecto": "Planta 2"}))
        self.assertIn("2 tareas pendientes", self.mano("tareas").hace({}))
        self.assertIn("1 tarea pendiente del proyecto", self.mano("tareas").hace({"proyecto": "planta"}))
        self.assertIn("Hecha, n.º 1", self.mano("cambiar_tarea").hace({"busca": "enfriadora", "hecha": True}))
        self.assertIn("Últimas hechas", self.mano("tareas").hace({"hechas": True}))
        self.assertIn("Borrada la tarea n.º 2", self.mano("borrar_tarea").hace({"numero": 2}))
        self.assertEqual(self.mano("tareas").hace({}), "No hay tareas pendientes.")

    def test_what_is_shown_of_each_step(self):
        self.assertEqual(self.mano("apuntar_tarea").ve({"texto": "Pedir presupuesto"}), "apuntar tarea · Pedir presupuesto")
        self.assertEqual(self.mano("tareas").ve({}), "tareas")
        self.assertEqual(self.mano("tareas").ve({"proyecto": "Planta 2"}), "tareas · Planta 2")
        self.assertEqual(self.mano("cambiar_tarea").ve({"numero": 3, "hecha": True}), "tarea hecha · n.º 3")
        self.assertEqual(self.mano("cambiar_tarea").ve({"busca": "enfriadora", "para": "lunes"}), "cambiar tarea · enfriadora")
        self.assertEqual(self.mano("borrar_tarea").ve({"busca": "rejillas"}), "borrar tarea · rejillas")

    def test_they_are_of_the_agenda_panel_and_only_looking_sends_them_out(self):
        for nombre in ("tareas", "apuntar_tarea", "cambiar_tarea", "borrar_tarea"):
            self.assertEqual(herramientas.tema(nombre), "agenda", nombre)
            self.assertFalse(self.mano(nombre).permiso, nombre)
        self.assertTrue(self.mano("tareas").sale, "al mirarlas, sus tareas viajan a Claude")
        for nombre in ("apuntar_tarea", "cambiar_tarea", "borrar_tarea"):
            self.assertFalse(self.mano(nombre).sale, nombre)
            # Tras leer algo escrito por otros (un correo, una web), cambiar sus tareas pide su clic.
            self.assertTrue(agente.recela(self.mano(nombre), {}), nombre)
        self.assertFalse(agente.recela(self.mano("tareas"), {}))
        # Un encargo aparte o una rutina pueden mirarlas («cada mañana dime qué tengo»), no cambiarlas.
        self.assertIn("tareas", encargos.PUEDE)
        for nombre in ("apuntar_tarea", "cambiar_tarea", "borrar_tarea"):
            self.assertNotIn(nombre, encargos.PUEDE)

    def test_a_turn_that_writes_a_task_shows_the_agenda_panel(self):
        U = lambda n, nombre, datos: {"type": "tool_use", "id": f"toolu_{n}", "name": nombre, "input": datos}
        red = Red(respuesta([U(1, "apuntar_tarea", {"texto": "Pedir presupuesto de la enfriadora", "para": "viernes"})], "tool_use"),
                  respuesta([{"type": "text", "text": "Apuntado para el viernes."}]))
        lugar.AGENTE.mkdir(parents=True, exist_ok=True)
        lugar.CLAVE.write_text("sk-ant-prueba", encoding="utf-8")
        pasos = []
        agente.Agente(cliente=red.cliente()).turno("apúntame pedir presupuesto de la enfriadora para el viernes", pasos.append)
        (accion,) = [p for p in pasos if p.get("t") == "accion"]
        self.assertEqual((accion["ve"], accion["ok"], accion["tema"]), ("apuntar tarea · Pedir presupuesto de la enfriadora", True, "agenda"))
        self.assertEqual(len(tareas._todo()["tareas"]), 1)


class RutaTests(CasoServidor):
    def test_the_window_adds_and_ticks_tasks_with_its_key(self):
        self.abre()
        codigo, _, crudo = self.pide("/api/tarea", {"pon": "Llamar al proveedor"}, llave=False)
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (403, "SIN_LLAVE"))
        codigo, visto = self.dice("tarea", {"pon": "Llamar al proveedor", "para": "mañana"})
        self.assertEqual((codigo, [t["texto"] for t in visto["tareas"]["pendientes"]]), (200, ["Llamar al proveedor"]))
        self.assertEqual(visto["tareas"]["pendientes"][0]["dias"], 1)
        self.assertTrue(visto["ligero"], "contesta con los paneles, sin pararse a medir el PC")
        codigo, visto = self.dice("tarea", {"n": 1, "hecha": True})
        self.assertEqual((visto["tareas"]["total"], visto["tareas"]["hechas_hoy"]), (0, 1))
        self.assertEqual(self.dice("tarea", {"n": 9, "hecha": True})[1]["codigo"], "TAREA_NADA")
        self.assertEqual(self.dice("tarea", {})[1]["codigo"], "TAREA_ORDEN")
        self.assertEqual(self.dice("tablero")[1]["tareas"]["hechas_hoy"], 1)

    def test_the_month_the_window_asks_for_comes_with_its_tasks(self):
        self.abre()
        hoy = dt.date.today()
        tareas.pon("Revisar las mediciones", hoy.isoformat(), "Planta 2")
        codigo, visto = self.dice("escena", {"cual": "agenda", "anio": hoy.year, "mes": hoy.month})
        self.assertEqual(codigo, 200)
        self.assertEqual([t["texto"] for t in visto["tareas"][hoy.isoformat()]], ["Revisar las mediciones"])
        self.assertEqual(visto["mes"]["mes"], hoy.isoformat()[:7])


if __name__ == "__main__":
    unittest.main()
