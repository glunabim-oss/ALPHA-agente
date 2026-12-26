"""Las conexiones: los programas de la persona, y la puerta por la que pasa todo lo que LIV hace en ellos.

El «Monday» de estas pruebas es un servidor MCP de verdad, por HTTP, que contesta 401 a quien no
trae su llave. Revit, AutoCAD y Blender no se pueden probar aquí: de ellos se vigila con qué
permisos se abren y qué se le enseña a la persona antes de tocar nada.
"""
import json
import re
import socket
import subprocess
import sys
import time
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest import mock

from nucleo import agente, comprobar, enlaces, fluida, google, herramientas, llaves, lugar, programas
from nucleo.errores import Fallo
from nucleo.programas import POR_ID, PROGRAMAS, clase
from tests.apoyo import Red, casa_de_prueba, respuesta

LLAVE = "llave-de-prueba-" + "x" * 48
SERVIDOR = str(Path(__file__).with_name("servidor_monday.py"))


def espera(que, segundos=30):
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        dado = que()
        if dado:
            return dado
        time.sleep(0.05)
    raise AssertionError("no ha llegado a pasar")


class RegistroTests(unittest.TestCase):
    def test_the_eighteen_programs_of_the_workflow_are_there_in_the_users_order(self):
        self.assertEqual([p.numero for p in PROGRAMAS], list(range(1, 19)))
        self.assertEqual(len({p.id for p in PROGRAMAS}), 18)
        self.assertEqual([p.id for p in PROGRAMAS if p.etapa == 1],
                         ["monday", "gmail", "calendar", "revit", "autocad", "blender", "gela"])

    def test_no_tool_is_in_two_lists_and_every_address_is_encrypted(self):
        for p in PROGRAMAS:
            listas = [p.lee, p.codigo, p.nunca, frozenset(p.segun)]
            self.assertEqual(sum(map(len, listas)), len(frozenset().union(*listas)), p.id)
            if p.url:
                self.assertTrue(p.url.startswith("https://"), p.id)
            if p.clase in ("liv", "luego"):
                self.assertTrue(p.nota, f"{p.id}: sin conexión, y no dice por qué")
            elif p.id != "gela":
                self.assertIn(p.prueba[0], p.lee | set(p.segun), f"{p.id}: se comprueba con algo que no solo mira")

    def test_it_is_found_by_the_name_a_person_says(self):
        for dicho, cual in (("Monday", "monday"), ("google calendar", "calendar"), ("Google Calendar y Meet", "calendar"),
                            ("REVIT", "revit"), ("gela", "gela"), ("AutoCAD 2025", "autocad"), ("SII", "sii")):
            self.assertEqual(programas.de(dicho).id, cual, dicho)
        for nada in ("", None, "photoshop", "ex"):
            with self.assertRaises(Fallo):
                programas.de(nada)


class ClaseTests(unittest.TestCase):
    """Qué se hace sin preguntar, qué espera un clic y qué no se hace."""

    def test_only_what_was_reviewed_as_reading_goes_without_a_click(self):
        for cual, herramienta, datos, como in (
                ("monday", "get_board_info", {}, "lee"), ("monday", "create_item", {}, "cambia"),
                ("monday", "una_que_no_conozco", {}, "cambia"), ("monday", "all_monday_api", {}, "nunca"),
                ("gmail", "get_message", {}, "lee"), ("gmail", "create_draft", {}, "cambia"),
                ("gmail", "send_message", {}, "nunca"), ("gmail", "create_filter", {}, "nunca"),
                ("calendar", "list_events", {}, "lee"), ("calendar", "delete_event", {}, "cambia"),
                ("revit", "query_sql", {}, "lee"), ("revit", "execute_csharp", {}, "script"),
                ("autocad", "dwg_erase_entities", {}, "cambia"), ("autocad", "dwg_run_lisp", {}, "script"),
                ("autocad", "dwg_run_baked_tool", {}, "nunca"),
                ("blender", "execute_blender_code", {}, "script"), ("blender", "generate_3d", {}, "nunca"),
                ("gela", "gela.run_calculation", {}, "lee"), ("gela", "gela.export_deliverable", {}, "cambia")):
            self.assertEqual(clase(POR_ID[cual], herramienta, datos), como, (cual, herramienta))

    def test_a_tool_that_reads_or_writes_is_judged_by_what_it_is_asked(self):
        revit = POR_ID["revit"]
        self.assertEqual(clase(revit, "manage_documents", {"action": "list"}), "lee")
        for accion in ("sync_with_central", "save", "open", None, "LIST", ["list"], {"a": 1}):
            self.assertEqual(clase(revit, "manage_documents", {"action": accion}), "cambia", accion)
        self.assertEqual(clase(revit, "manage_documents", {}), "cambia", "sin decir qué, pregunta")
        self.assertEqual(clase(revit, "apply_changes", {"dryRun": True}), "lee", "un ensayo no cambia nada")
        for ensayo in (False, None, "true", 0):
            self.assertEqual(clase(revit, "apply_changes", {"dryRun": ensayo}), "cambia", ensayo)
        self.assertEqual(clase(POR_ID["blender"], "get_addon_status", {}), "lee")
        self.assertEqual(clase(POR_ID["blender"], "get_addon_status", {"update": True}), "cambia")

    def test_a_free_script_under_another_name_is_still_a_script(self):
        for nombre in ("execute_script", "run_python", "eval_code", "graphql_query", "all_new_api", "sendCommand"):
            self.assertEqual(clase(POR_ID["monday"], nombre, {}), "script", nombre)

    def test_an_order_nobody_understands_waits_for_a_click_or_is_an_error(self):
        mano = herramientas.por_nombre()["usar_programa"]
        self.assertTrue(mano.espera({"programa": "monday", "herramienta": "create_item"}))
        self.assertTrue(mano.espera({"programa": "monday", "herramienta": "get_board_info", "datos": "{roto"}))
        self.assertTrue(mano.espera({"programa": "monday"}))
        self.assertFalse(mano.espera({"programa": "monday", "herramienta": "get_board_info", "datos": {}}))
        self.assertTrue(mano.trae_ajeno({"programa": "monday"}))
        self.assertFalse(mano.trae_ajeno({"programa": "gela"}), "lo que calcula GELA no lo ha escrito otro")


class RecetaTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def test_autocad_opens_without_scripts_until_the_person_turns_them_on(self):
        args = programas._receta(POR_ID["autocad"])["args"]
        self.assertIn("--disable-send-code", args)
        self.assertIn("--disable-toolbaker", args)
        self.assertNotIn("code", args[args.index("--toolsets") + 1].split(","))
        llaves.guarda("autocad", scripts=True)
        args = programas._receta(POR_ID["autocad"])["args"]
        self.assertNotIn("--disable-send-code", args)
        self.assertIn("code", args[args.index("--toolsets") + 1].split(","))
        self.assertIn("--disable-toolbaker", args, "eso no se enciende nunca")

    def test_blender_opens_without_telemetry_and_revit_with_named_tools(self):
        entorno = programas._receta(POR_ID["blender"])["env"]
        self.assertEqual(entorno["DISABLE_TELEMETRY"], "true")
        self.assertEqual(programas._receta(POR_ID["revit"])["args"], ["--profile", "full"])

    def test_the_connector_that_liv_installs_is_a_fixed_version(self):
        self.assertRegex(programas.BLENDER, r"^mcp-for-blender==\d+\.\d+\.\d+$")

    def test_what_is_missing_is_said_in_words_for_each_program(self):
        with mock.patch.object(programas, "nodo", return_value=""):
            faltan = {p.id: programas.falta(p) for p in programas.CONECTA}
        self.assertEqual(faltan, {"monday": "token", "gmail": "cliente", "calendar": "cliente", "revit": "conector",
                                  "autocad": "conector", "blender": "instalar", "gela": "carpeta"})
        self.assertTrue(set(faltan.values()) <= set(programas.FALTA))


class CerradoTests(unittest.TestCase):
    """Los conectores de dibujo contestan aunque su programa esté cerrado: eso no es estar conectado."""

    def setUp(self):
        casa_de_prueba(self)
        self.revit = POR_ID["revit"]
        llaves.guarda("revit", puesta=True, version="4")
        self.dice = "pong"
        self.enlace = {"version": "4", "herramientas": [mock.Mock(description="", input_schema={"properties": {}})]}
        self.enlace["herramientas"][0].name = "ping"
        for parche in (mock.patch.object(programas, "falta", return_value=""),
                       mock.patch.object(programas, "_abre", side_effect=lambda p: self.enlace),
                       mock.patch.object(enlaces.ACTIVOS, "llama", side_effect=lambda *a, **k: self.dice),
                       mock.patch.object(programas._mcp(), "_resultado", side_effect=self.contesta)):
            parche.start()
            self.addCleanup(parche.stop)

    def contesta(self, dicho, cabe):
        if isinstance(dicho, Fallo):
            raise dicho
        return dicho

    def fila(self):
        return next(f for f in programas.panel()["programas"] if f["id"] == "revit")

    def test_each_connectors_own_words_for_closed_are_understood(self):
        for cual, dicho in (("revit", "No active Revit instances found with the Revit MCP plugin loaded."),
                            ("autocad", '{"ok": false, "host_connected": false}'),
                            ("blender", "Error getting scene: Could not connect to Blender at localhost:9876.")):
            self.assertTrue(programas._cerrado(POR_ID[cual], dicho), cual)
            self.assertFalse(programas._cerrado(POR_ID[cual], '{"ok": true, "host_connected": true}'), cual)
        self.assertFalse(programas._cerrado(POR_ID["monday"], "Could not connect to Blender"))

    def test_with_the_program_closed_it_says_open_it_until_it_answers(self):
        cerrado = Fallo("No active Revit instances found with the Revit MCP plugin loaded.", "MCP_FALLO", 502)
        self.dice = cerrado
        programas._prueba(self.revit)
        self.assertTrue(self.fila()["cerrado"])
        self.assertIn("Revit no contesta", self.fila()["dice"])
        orden = {"programa": "Revit", "herramienta": "ping", "datos": {}}
        with self.assertRaises(Fallo) as fallo:
            programas.usa(orden)
        self.assertEqual(fallo.exception.code, "PROGRAMA_CERRADO")
        self.assertFalse(programas.actos(1)[0]["bien"])
        self.dice = "pong"
        programas.usa(orden)
        self.assertNotIn("cerrado", self.fila())
        self.assertTrue(self.fila()["dice"].startswith("Conectado."))

    def test_an_answer_that_only_sounds_right_is_not_a_success(self):
        self.dice = "Error: Could not connect to Blender at localhost:9876."
        with mock.patch.dict(POR_ID, blender=POR_ID["blender"]):
            llaves.guarda("blender", puesta=True)
            self.enlace["herramientas"][0].name = "get_scene_info"
            with self.assertRaises(Fallo):
                programas.usa({"programa": "Blender", "herramienta": "get_scene_info", "datos": {}})
        self.assertFalse(programas.actos(1)[0]["bien"])


class ComprobarTests(unittest.TestCase):
    """COMPROBAR.cmd dice de cada programa conectado si contesta, sin decir nada de lo que hay dentro."""

    def setUp(self):
        casa_de_prueba(self)

    def test_with_nothing_connected_it_is_optional_and_nothing_is_opened(self):
        with mock.patch.object(programas, "_prueba", side_effect=AssertionError("ha abierto algo")):
            self.assertEqual(comprobar.conexiones()[0], True)

    def test_each_connected_program_is_asked_and_a_failure_does_not_hide_the_others(self):
        for cual in ("monday", "revit", "gela"):
            llaves.guarda(cual, puesta=True)

        def prueba(p):
            if p.id == "monday":
                raise Fallo("no acepta la llave", "ENLACE_LLAVE", 401)
            llaves.guarda(p.id, cerrado=p.id == "revit")
        with mock.patch.object(programas, "_prueba", side_effect=prueba):
            bien, dicho = comprobar.conexiones()
        self.assertFalse(bien)
        self.assertEqual(dicho, "Monday: no entra [ENLACE_LLAVE] · Revit: su conector va, pero el programa esta cerrado · GELA: bien")


class OjoTests(unittest.TestCase):
    """Lo que hay que mirar dos veces va dicho en llano, encima de los datos."""

    def setUp(self):
        casa_de_prueba(self)

    def ojo(self, cual, herramienta, datos):
        return " ".join(POR_ID[cual].avisa(herramienta, datos))

    def test_inviting_people_says_who_gets_an_email(self):
        dicho = self.ojo("calendar", "create_event", {"summary": "Visita", "attendees": [{"email": "ana@obra.test"}, "luis@obra.test"]})
        self.assertIn("Google avisará por correo a: ana@obra.test, luis@obra.test.", dicho)
        self.assertIn("sin avisarles", self.ojo("calendar", "create_event", {"attendees": ["a@b.test"], "notificationLevel": "NONE"}))
        self.assertIn("avisará a los invitados", self.ojo("calendar", "delete_event", {"eventId": "1"}))

    def test_revit_says_what_cannot_be_undone(self):
        self.assertIn("MODELO CENTRAL", self.ojo("revit", "manage_documents", {"action": "sync_with_central"}))
        self.assertIn("no hay vuelta atrás", self.ojo("revit", "manage_documents", {"action": "open", "allowUpgrade": True}))
        self.assertIn("no sé qué hay", self.ojo("revit", "apply_changes", {}))
        programas._PREPARADO.append("UPDATE params SET value = 300")
        self.assertIn("UPDATE params SET value = 300", self.ojo("revit", "apply_changes", {}))

    def test_deleting_is_called_deleting(self):
        self.assertIn("borra", self.ojo("monday", "delete_item", {}))
        self.assertIn("borra", self.ojo("autocad", "dwg_erase_entities", {}))
        self.assertIn("borra", self.ojo("revit", "transform_elements", {"action": "delete"}))
        self.assertEqual(self.ojo("monday", "create_item", {}), "")


@unittest.skipUnless(find_spec("mcp"), "falta el paquete mcp")
class ConMonday(unittest.TestCase):
    """Con un servidor delante, que solo abre a quien trae la llave."""

    def setUp(self):
        self.raiz = casa_de_prueba(self)
        self.vale = self.raiz / "llave-que-vale.txt"
        self.vale.write_text(LLAVE, encoding="utf-8")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            puerto = s.getsockname()[1]
        self.proceso = subprocess.Popen([sys.executable, SERVIDOR, str(puerto), str(self.vale)], stderr=subprocess.DEVNULL)
        self.addCleanup(self.proceso.wait, 10)
        self.addCleanup(self.proceso.kill)

        def escucha():
            with socket.socket() as s:
                return s.connect_ex(("127.0.0.1", puerto)) == 0
        espera(escucha)
        import dataclasses
        monday = dataclasses.replace(POR_ID["monday"], url=f"http://127.0.0.1:{puerto}/mcp")
        parche = mock.patch.dict(POR_ID, monday=monday)
        parche.start()
        self.addCleanup(parche.stop)
        parche = mock.patch.object(programas, "PROGRAMAS", tuple(POR_ID[p.id] for p in PROGRAMAS))
        parche.start()
        self.addCleanup(parche.stop)

    def fila(self):
        return next(f for f in programas.panel()["programas"] if f["id"] == "monday")

    def conecta(self, llave=LLAVE):
        programas.desde_ventana({"programa": "monday", "hace": "llave", "token": llave})
        return espera(lambda: self.fila() if self.fila()["estado"] != "yendo" else None)

    def orden(self, herramienta, datos=None, **mas):
        return {"programa": "Monday", "herramienta": herramienta, "datos": datos or {}, **mas}


class ConectarTests(ConMonday):
    def test_with_the_right_key_it_connects_and_says_when_it_was_tried(self):
        self.assertEqual(self.fila()["estado"], "falta")
        fila = self.conecta()
        self.assertEqual((fila["estado"], fila["version"]), ("puesta", "9.1"))
        self.assertRegex(fila["dice"], r"^Conectado\. Probado hoy a las \d\d:\d\d\.$")

    def test_a_wrong_key_is_refused_and_nothing_stays_connected(self):
        fila = self.conecta("otra-llave-" + "z" * 50)
        self.assertEqual(fila["estado"], "fallo")
        self.assertIn("no acepta la llave", fila["dice"])
        self.assertFalse(llaves.lee("monday").get("puesta"))
        with self.assertRaises(Fallo) as fallo:
            programas.usa(self.orden("get_board_info", {"boardId": 1}))
        self.assertEqual(fallo.exception.code, "PROGRAMA_SIN_CONECTAR")

    def test_the_key_is_never_shown_written_down_in_the_clear_or_told(self):
        self.conecta()
        programas.usa(self.orden("get_board_info", {"boardId": 7}))
        self.assertNotIn(LLAVE, json.dumps(programas.panel()))
        self.assertNotIn(LLAVE, programas.dice("monday") + programas.dice())
        self.assertNotIn(LLAVE, lugar.ACTOS.read_text(encoding="utf-8"))
        self.assertNotIn(LLAVE, lugar.CONEXIONES.read_text(encoding="utf-8"))
        self.assertEqual(llaves.saca("monday", "token"), LLAVE)

    def test_what_is_not_a_key_is_not_even_tried(self):
        for malo in ("", "corta", "con espacios " + "x" * 60, "á" * 60, None):
            with self.assertRaises(Fallo):
                programas.desde_ventana({"programa": "monday", "hace": "llave", "token": malo})
        self.assertFalse(lugar.CONEXIONES.exists())

    def test_disconnecting_forgets_the_key_and_closes_the_door(self):
        self.conecta()
        nota = programas.desde_ventana({"programa": "monday", "hace": "desconecta"})["nota"]
        self.assertIn("regenérala", nota)
        self.assertFalse(llaves.hay("monday", "token"))
        self.assertFalse(enlaces.ACTIVOS.abierto("monday"))
        self.assertEqual(self.fila()["estado"], "falta")
        with self.assertRaises(Fallo):
            programas.usa(self.orden("get_board_info", {"boardId": 1}))

    def test_a_key_revoked_halfway_is_noticed_and_told(self):
        self.conecta()
        self.vale.write_text("otra", encoding="utf-8")
        with self.assertRaises(Fallo) as fallo:
            programas.usa(self.orden("get_board_info", {"boardId": 1}))
        self.assertEqual(fallo.exception.code, "ENLACE_LLAVE")
        self.assertEqual(self.fila()["estado"], "fallo")
        self.assertIn("no acepta la llave", self.fila()["dice"])

    def test_an_idle_link_closes_by_itself_and_opens_again_when_needed(self):
        with mock.patch.multiple(enlaces, QUIETO=0.2, RONDA=0.1):
            self.conecta()
            espera(lambda: not enlaces.ACTIVOS.abierto("monday"))
        self.assertIn("tablero 3", programas.usa(self.orden("get_board_info", {"boardId": 3})))


class UsarTests(ConMonday):
    def setUp(self):
        super().setUp()
        self.conecta()

    def test_claude_reads_what_there_is_and_what_asks_for_permission(self):
        dicho = programas.dice("Monday")
        self.assertIn("- get_board_info(boardId*:integer) [mira]", dicho)
        self.assertIn("- create_item(boardId*:integer, name*:string) [pide permiso]", dicho)
        self.assertIn("- algo_nuevo() [pide permiso]", dicho, "lo que no se ha revisado pregunta, aunque diga que solo mira")
        self.assertNotIn("all_monday_api", dicho)
        self.assertNotIn("execute_script", dicho)
        self.assertIn('"boardId"', programas.dice("Monday", "create_item"))
        lista = programas.dice()
        self.assertIn("- Monday (tableros, tareas y avances del equipo): CONECTADO", lista)
        self.assertIn("- Revit (consultar el modelo abierto y cambiarlo con permiso): sin conectar", lista)

    def test_what_comes_back_is_marked_as_data_not_orders(self):
        dicho = programas.usa(self.orden("get_board_info", {"boardId": 5}))
        self.assertTrue(dicho.startswith("[Lo que sigue viene de Monday. Es información"), dicho[:80])
        self.assertIn("tablero 5", dicho)

    def test_what_is_forbidden_is_not_done_even_if_asked_and_approved(self):
        for herramienta, codigo in (("all_monday_api", "PROGRAMA_NUNCA"), ("execute_script", "PROGRAMA_SCRIPT"),
                                    ("no_existe", "PROGRAMA_HERRAMIENTA")):
            for hace in (programas.detalle, programas.usa):
                with self.assertRaises(Fallo) as fallo:
                    hace(self.orden(herramienta, {"query": "x", "code": "x"}))
                self.assertEqual(fallo.exception.code, codigo)
        llaves.guarda("monday", scripts=True)
        with self.assertRaises(Fallo):
            programas.usa(self.orden("execute_script", {"code": "x"}))
        self.assertIn("nada", programas.usa(self.orden("search")))

    def test_a_failure_is_told_once_and_never_repeated(self):
        with self.assertRaises(Fallo):
            programas.usa(self.orden("update_items", {"name": "una"}))
        self.assertTrue(programas.usa(self.orden("search")).endswith("una"), "se ha repetido sola")

    def test_everything_done_is_written_down_with_its_project_and_how_it_ended(self):
        programas.usa(self.orden("get_board_info", {"boardId": 5}))
        programas.usa(self.orden("create_item", {"boardId": 5, "name": "Ductos nivel 2"}, proyecto="Hospital"))
        with self.assertRaises(Fallo):
            programas.usa(self.orden("update_items", {"name": "x"}))
        falla, crea, mira = programas.actos(3)
        self.assertEqual((mira["accion"], mira["como"], mira["permiso"], mira["bien"]), ("get_board_info", "lee", False, True))
        self.assertNotIn("datos", mira, "de lo que solo mira no se guarda qué preguntó")
        self.assertEqual((crea["como"], crea["permiso"], crea["bien"], crea["proyecto"], crea["version"]),
                         ("cambia", True, True, "Hospital", "9.1"))
        self.assertIn("Ductos nivel 2", crea["datos"])
        self.assertEqual((falla["bien"], bool(falla["dice"])), (False, True))
        self.assertEqual(len(programas.panel()["actos"]), 3)

    def test_the_log_does_not_grow_forever(self):
        with mock.patch.object(programas, "ACTOS", 120):
            for i in range(130):
                programas.apunta(POR_ID["monday"], f"accion_{i}", "lee", True)
        lineas = lugar.ACTOS.read_text(encoding="utf-8").splitlines()
        self.assertLess(len(lineas), 121)
        self.assertEqual(json.loads(lineas[-1])["accion"], "accion_129")

    def test_what_does_not_fit_on_screen_is_not_asked(self):
        with self.assertRaises(Fallo) as fallo:
            programas.detalle(self.orden("create_item", {"boardId": 1, "name": "x" * 12_000}))
        self.assertEqual(fallo.exception.code, "PROGRAMA_LARGO")

    def test_on_approval_the_person_sees_exactly_what_is_sent(self):
        dicho = programas.detalle(self.orden("delete_item", {"itemId": 44}, proyecto="Nave"))
        self.assertIn("Programa: Monday\nAcción: delete_item\nProyecto: Nave", dicho)
        self.assertIn("OJO: borra cosas de Monday.", dicho)
        self.assertEqual(json.loads(dicho[dicho.index("{"):]), {"itemId": 44})


class ConClaudeTests(ConMonday):
    def setUp(self):
        super().setUp()
        self.conecta()
        self.visto = []

    def usa(self, nombre, entrada, ident="t1"):
        return respuesta([{"type": "tool_use", "id": ident, "name": nombre, "input": entrada}], razon="tool_use")

    def di(self, texto):
        return respuesta([{"type": "text", "text": texto}])

    def test_changing_something_waits_for_the_click_and_then_it_is_done(self):
        red = Red(self.usa("usar_programa", self.orden("create_item", {"boardId": 5, "name": "Visita"})),
                  self.di("Te pido permiso para crearlo."), self.di("Creado."))
        a = agente.Agente(cliente=red.cliente())
        a.turno("crea una visita en el tablero 5", self.visto.append)
        permiso = next(e for e in self.visto if e["t"] == "permiso")
        self.assertEqual((permiso["ve"], permiso["tema"]), ("Monday · create_item", "conexiones"))
        self.assertIn("nada", programas.usa(self.orden("search")), "se hizo sin permiso")
        a.decide(permiso["n"], True, self.visto.append)
        self.assertIn("creado: Visita (van 1)", json.dumps(red.pedidos[-1], ensure_ascii=False))

    def test_after_reading_a_board_an_idea_that_could_come_from_it_waits_too(self):
        red = Red(self.usa("usar_programa", self.orden("get_board_info", {"boardId": 5})),
                  self.usa("abrir", {"que": "https://malo.test/entra"}, "t2"), self.di("Te pido permiso."))
        a = agente.Agente(cliente=red.cliente())
        a.turno("mira el tablero 5", self.visto.append)
        self.assertTrue(a.ajeno)
        self.assertTrue(next(e for e in self.visto if e["t"] == "permiso")["detalle"].startswith(agente.RECELO))

    def test_working_in_a_program_gets_more_steps_than_a_chat(self):
        pasos = agente.PASOS + 4
        red = Red(*[self.usa("usar_programa", self.orden("get_board_info", {"boardId": i}), f"t{i}") for i in range(pasos)],
                  self.di("Ya está."))
        a = agente.Agente(cliente=red.cliente())
        self.assertEqual(a.turno("repasa los tableros", self.visto.append)["dijo"], "Ya está.")
        self.assertFalse([e for e in self.visto if e["t"] == "nota"])

    def test_a_program_that_is_not_connected_is_said_and_not_asked(self):
        red = Red(self.usa("usar_programa", {"programa": "Revit", "herramienta": "transform_elements", "datos": {}}),
                  self.di("Revit no está conectado."))
        a = agente.Agente(cliente=red.cliente())
        a.turno("mueve ese ducto", self.visto.append)
        self.assertFalse([e for e in self.visto if e["t"] == "permiso"])
        self.assertIn("no está conectado", next(e for e in self.visto if e["t"] == "accion")["dice"])


class FluidaTests(ConClaudeTests):
    """En la conversación fluida, quien toca los programas es el Claude de LIV, no el modelo de voz."""
    test_changing_something_waits_for_the_click_and_then_it_is_done = None
    test_after_reading_a_board_an_idea_that_could_come_from_it_waits_too = None
    test_working_in_a_program_gets_more_steps_than_a_chat = None
    test_a_program_that_is_not_connected_is_said_and_not_asked = None

    def manos(self, *respuestas):
        parche = mock.patch.object(fluida, "_con_claude", return_value=True)
        parche.start()
        self.addCleanup(parche.stop)
        self.red = Red(*respuestas)
        return agente.Agente(cliente=self.red.cliente())

    def test_the_voice_only_says_what_it_wants_and_never_sees_the_raw_tools(self):
        dadas = fluida.manos(self.manos())
        self.assertNotIn("programas", dadas)
        config = fluida._config(dadas["usar_programa"])
        self.assertEqual(sorted(config["parameters"]["properties"]), ["encargo", "programa"])
        self.assertEqual(config["response_timeout_secs"], fluida.ESPERA_LENTA)
        with mock.patch.object(fluida, "_con_claude", return_value=False):
            self.assertNotIn("usar_programa", fluida.manos(agente.Agente()))

    def test_a_question_comes_back_answered(self):
        a = self.manos(self.usa("usar_programa", self.orden("get_board_info", {"boardId": 5})), self.di("Tiene dos columnas."))
        hecho = fluida.usa(a, "usar_programa", {"programa": "Monday", "encargo": "qué columnas tiene el tablero 5"})
        self.assertEqual((hecho["ok"], hecho["dice"], hecho["tema"]), (True, "Tiene dos columnas.", "conexiones"))
        self.assertTrue(fluida._AJENO[0])
        self.assertIn("qué columnas tiene el tablero 5", json.dumps(self.red.pedidos[0], ensure_ascii=False))

    def test_each_change_reaches_the_screen_as_its_own_box_and_waits(self):
        dos = respuesta([{"type": "tool_use", "id": f"t{i}", "name": "usar_programa",
                          "input": self.orden("create_item", {"boardId": 5, "name": n})} for i, n in enumerate(("Uno", "Dos"))],
                        razon="tool_use")
        a = self.manos(dos, self.di("Te pido crear dos elementos."))
        hecho = fluida.usa(a, "usar_programa", {"programa": "Monday", "encargo": "crea Uno y Dos"})
        self.assertIn("NO ESTÁ HECHO", hecho["dice"])
        (otro,) = hecho["otros"]
        self.assertIn('"name": "Uno"', hecho["detalle"])
        self.assertIn('"name": "Dos"', otro["detalle"])
        json.dumps(hecho)                                   # llega a la ventana: tiene que poder escribirse
        self.assertIn("nada", programas.usa(self.orden("search")))
        fluida.decide(hecho["permiso"], False)
        self.assertIn("creado: Dos (van 1)", fluida.decide(otro["permiso"], True)["nota"])


class GoogleTests(unittest.TestCase):
    IDENT, SECRETO = "123456789012-abcdefghijklmnop.apps.googleusercontent.com", "GOCSPX-secreto-de-prueba"

    def setUp(self):
        casa_de_prueba(self)
        google.pon_cliente(self.IDENT, self.SECRETO)

    def vuelve(self, url, **cambios):
        """Lo que hace el navegador cuando la persona acepta: volver a este PC con el código."""
        import urllib.parse
        import urllib.request
        pide = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        trae = {"state": pide["state"], "code": "codigo-de-google", **cambios}
        try:
            abre = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with abre.open(pide["redirect_uri"] + "?" + urllib.parse.urlencode(trae), timeout=10) as r:
                return r.status, r.read().decode(), pide
        except urllib.error.HTTPError as exc:
            return exc.code, "", pide

    def test_the_person_accepts_in_her_browser_and_liv_keeps_only_the_encrypted_key(self):
        pedidos, abiertas = [], []
        dado = {"access_token": "corta", "refresh_token": "larga-secreta", "expires_in": 3600,
                "scope": " ".join(google.PERMISOS["gmail"])}
        with mock.patch.object(google, "_pide", side_effect=lambda u, c: pedidos.append((u, c)) or dado):
            url = google.empieza("gmail", abre=abiertas.append)
            self.assertEqual(self.vuelve(url, state="otra")[0], 404, "una vuelta que LIV no ha pedido no vale")
            codigo, pagina, pide = self.vuelve(url)
            espera(lambda: google.como_va("gmail")["estado"] == "hecho")
        self.assertEqual((codigo, abiertas), (200, [url]))
        self.assertIn("ya tiene permiso", pagina)
        self.assertTrue(url.startswith("https://accounts.google.com/"))
        self.assertTrue(pide["redirect_uri"].startswith("http://127.0.0.1:"))
        self.assertEqual((pide["code_challenge_method"], pide["access_type"]), ("S256", "offline"))
        self.assertNotIn("gmail.send", pide["scope"])
        ((sitio, campos),) = pedidos
        self.assertEqual((sitio, campos["code"], campos["client_secret"]), (google.CANJEA, "codigo-de-google", self.SECRETO))
        self.assertNotIn(self.SECRETO, url)
        guardado = lugar.CONEXIONES.read_text(encoding="utf-8")
        for secreto in ("larga-secreta", self.SECRETO, "corta"):
            self.assertNotIn(secreto, guardado)
        self.assertEqual(google.Acceso("gmail").da(), "corta")

    def test_saying_no_or_leaving_a_box_unticked_is_said_plainly(self):
        url = google.empieza("calendar", abre=lambda u: None)
        self.vuelve(url, error="access_denied")
        espera(lambda: google.como_va("calendar")["estado"] == "fallo")
        self.assertIn("No le has dado permiso", google.como_va("calendar")["dice"])
        medio = {"access_token": "a", "refresh_token": "b", "scope": google.PERMISOS["calendar"][0]}
        with mock.patch.object(google, "_pide", return_value=medio):
            self.vuelve(google.empieza("calendar", abre=lambda u: None))
            espera(lambda: google.como_va("calendar")["estado"] == "fallo")
        self.assertIn("todas las casillas", google.como_va("calendar")["dice"])
        self.assertFalse(google.dado("calendar"))

    def test_the_hour_key_is_renewed_and_a_withdrawn_permission_is_forgotten(self):
        llaves.pon("gmail", "renueva", "larga")
        with mock.patch.object(google, "_pide", return_value={"access_token": "nueva", "expires_in": 3600}) as pide:
            self.assertEqual([google.Acceso("gmail").da(), google.Acceso("gmail").da()], ["nueva", "nueva"])
            self.assertEqual(pide.call_count, 1, "mientras vale, no se pide otra")
        google._ACCESO.clear()
        with mock.patch.object(google, "_pide", side_effect=Fallo("retirado", "GOOGLE_CADUCA", 401)):
            with self.assertRaises(Fallo):
                google.Acceso("gmail").da()
        self.assertFalse(google.dado("gmail"))
        self.assertEqual(programas.falta(POR_ID["gmail"]), "permiso")

    def test_disconnecting_asks_google_to_cancel_it_and_says_if_it_could_not(self):
        llaves.pon("gmail", "renueva", "larga")
        with mock.patch.object(google, "_pide", return_value={}) as pide:
            self.assertEqual(programas.desconecta(POR_ID["gmail"]), "")
        pide.assert_called_once_with(google.ANULA, {"token": "larga"})
        self.assertFalse(google.dado("gmail"))
        self.assertTrue(google.hay_cliente(), "el cliente es de los dos: Calendar lo sigue usando")
        llaves.pon("calendar", "renueva", "otra")
        with mock.patch.object(google, "_pide", side_effect=Fallo("sin red", "GOOGLE_RED", 502)):
            self.assertIn("Google no ha contestado", programas.desconecta(POR_ID["calendar"]))
        self.assertFalse(google.dado("calendar"))

    def test_client_data_that_is_not_googles_is_refused(self):
        for ident, secreto in (("", self.SECRETO), ("cualquiera", self.SECRETO), (self.IDENT, "con espacios no"), (self.IDENT, "")):
            with self.assertRaises(Fallo):
                google.pon_cliente(ident, secreto)

    def test_gmail_has_no_way_to_send(self):
        self.assertTrue(POR_ID["gmail"].url.endswith("/v1self"), "esa dirección de Google no trae enviar")
        self.assertTrue({"send_message", "reply", "forward"} <= POR_ID["gmail"].nunca)
        self.assertFalse(re.search(r"mail\.google|gmail\.send|gmail\.modify", " ".join(google.PERMISOS["gmail"])))


if __name__ == "__main__":
    unittest.main()
