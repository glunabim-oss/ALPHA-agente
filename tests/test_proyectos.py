"""Los proyectos: cada obra o encargo, con sus tareas, sus citas, su gente, su carpeta y su bitácora.

Lo que se vigila: que «el hospital» encuentre el proyecto sin saberse su número (y que, si
encajan varios, pregunte en vez de adivinar), que una tarea caiga en la ficha del proyecto que
dice, que la carpeta de un proyecto no saque a LIV de la carpeta de usuario ni la meta donde
viven las claves, que un clic en la ventana no pase por Claude ni toque otro proyecto que se
le parezca, que borrar uno pida permiso, y que un archivo estropeado no rompa nada.
"""
import datetime as dt
import json
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from nucleo import agenda, agente, contactos, encargos, escenas, herramientas, lugar, pc, proyectos, tablero, tareas
from nucleo.errores import Fallo
from tests.apoyo import Red, casa_de_prueba, respuesta
from tests.test_servidor import Caso as CasoServidor

# Un jueves por la tarde: «martes» es el de la semana que viene.
AHORA = dt.datetime(2026, 12, 24, 18, 0)
HOY = AHORA.date()
LUIS = ("Luis Ortega", "luis@hidrotec.test", "Hidrotec", "600 111 222", "instalador de la nave")
ANA = ("Ana Ruiz", "ana@ruiz.test", "", "", "la arquitecta")


class Base(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        # Una carpeta de usuario de mentira: lo que LIV puede mirar y lo que no.
        self.casa = Path(tempfile.mkdtemp(prefix="liv-casa-")).resolve()
        self.addCleanup(shutil.rmtree, self.casa, True)
        for sub in ("Desktop", "Documents/Obras/Hospital/Planos", "Documents/Obras/Nave", "Downloads",
                    "AppData/Roaming", ".ssh"):
            (self.casa / sub).mkdir(parents=True)
        parche = mock.patch.object(Path, "home", return_value=self.casa)
        parche.start()
        self.addCleanup(parche.stop)
        self.obra = self.casa / "Documents" / "Obras" / "Hospital"

    def falla(self, codigo, trabajo, *args, **kw):
        with self.assertRaises(Fallo) as visto:
            trabajo(*args, **kw)
        self.assertEqual(visto.exception.code, codigo, str(visto.exception))
        return str(visto.exception)

    def pon(self, *args, **kw):
        return proyectos.pon(*args, ahora=AHORA, **kw)

    def todos(self):
        return proyectos._todo()["proyectos"]

    def hospital(self, **kw):
        return self.pon("Hospital de Talca", "Constructora Andes", "P-2026-014", "2027-03-15",
                        "Climatización de quirófanos", **kw)

    def ficha(self, n=1):
        """La ficha que ve la ventana con ese proyecto elegido, ya al tanto de lo último que tocó LIV."""
        return proyectos.panel(n, proyectos._ULTIMO["vez"], ahora=AHORA)["ficha"]

    def archivo(self, relativo, hace=0, texto="x"):
        """Un archivo en la carpeta de la obra, tocado hace tantos segundos."""
        ruta = self.obra / relativo
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(texto, encoding="utf-8")
        cuando = time.time() - hace
        os.utime(ruta, (cuando, cuando))
        return ruta


class ApuntarTests(Base):
    def test_a_project_is_written_down_with_what_is_known_and_said_back(self):
        self.assertEqual(self.hospital(),
                         "Proyecto apuntado, n.º 1: Hospital de Talca (P-2026-014) · cliente Constructora Andes · "
                         "en marcha · entrega el lunes 15 de marzo de 2027, en 81 días.")
        (p,) = self.todos()
        self.assertEqual((p["id"], p["nombre"], p["codigo"], p["cliente"], p["nota"], p["estado"], p["entrega"]),
                         (1, "Hospital de Talca", "P-2026-014", "Constructora Andes", "Climatización de quirófanos",
                          "activo", "2027-03-15"))
        self.assertEqual((p["carpeta"], p["gente"], p["bitacora"]), ("", [], []))

    def test_a_name_is_enough_and_the_delivery_is_understood_like_the_days_of_the_agenda(self):
        self.assertEqual(self.pon("Nave Hidrotec"), "Proyecto apuntado, n.º 1: Nave Hidrotec · en marcha.")
        self.assertIn("entrega el martes 29 de diciembre de 2026, en 5 días", self.pon("Torre Norte", entrega="martes"))
        self.assertIn("entrega el viernes 25 de diciembre de 2026, mañana", self.pon("Clínica", entrega="mañana"))
        self.assertIn("la entrega era el lunes 21 de diciembre de 2026, hace 3 días", self.pon("Viejo", entrega="21/12/2026"))
        self.falla("AGENDA_DIA", self.pon, "Otro", entrega="cuando se pueda")

    def test_it_needs_a_name_and_no_two_share_a_name_or_a_code(self):
        self.falla("PROYECTO_VACIO", self.pon, "  «» ")
        self.hospital()
        self.assertIn("n.º 1: Hospital de Talca", self.falla("PROYECTO_YA", self.pon, "hospital de TALCA"))
        self.falla("PROYECTO_YA", self.pon, "Otro hospital", None, "p 2026 014")
        self.assertEqual(len(self.todos()), 1)

    def test_tasks_that_already_said_that_project_fall_inside(self):
        tareas.pon("Revisar mediciones", "lunes", "hospital", ahora=AHORA)
        tareas.pon("Pedir presupuesto", None, "Hospital", ahora=AHORA)
        tareas.pon("Llamar al gestor", None, "Nave", ahora=AHORA)
        self.assertTrue(self.hospital().endswith(" Ya tenía 2 tareas pendientes con ese nombre: quedan dentro."))

    def test_the_folder_must_exist_inside_her_user_folder_and_out_of_where_keys_live(self):
        self.assertIn("n.º 1", self.pon("Hospital", carpeta=str(self.obra)))
        self.assertEqual(self.todos()[0]["carpeta"], str(self.obra))
        # Una de las de siempre, o una de dentro, dicha como se dice.
        self.pon("Nave", carpeta="documentos/Obras/Nave")
        self.assertEqual(self.todos()[1]["carpeta"], str(self.casa / "Documents" / "Obras" / "Nave"))
        self.falla("PROYECTO_CARPETA", self.pon, "Sin carpeta", carpeta=str(self.casa / "Documents" / "No está"))
        fuera = Path(tempfile.mkdtemp(prefix="liv-fuera-")).resolve()
        self.addCleanup(shutil.rmtree, fuera, True)
        self.falla("RUTA_FUERA", self.pon, "Fuera", carpeta=str(fuera))
        self.falla("RUTA_VETADA", self.pon, "Claves", carpeta=str(self.casa / ".ssh"))
        self.falla("RUTA_VETADA", self.pon, "Programas", carpeta=str(self.casa / "AppData" / "Roaming"))
        self.assertEqual([p["nombre"] for p in self.todos()], ["Hospital", "Nave"])

    def test_its_people_are_contacts_and_someone_unknown_is_said(self):
        contactos.pon(*LUIS)
        contactos.pon(*ANA)
        self.hospital(gente=["Luis Ortega", "ana"])
        self.assertEqual(self.todos()[0]["gente"], [1, 2])
        dicho = self.falla("PROYECTO_GENTE", self.pon, "Nave", gente=["Marta Gil"])
        self.assertIn("«Marta Gil» no está en los contactos", dicho)
        self.assertEqual(len(self.todos()), 1, "no se apunta a medias")

    def test_there_is_a_limit(self):
        with mock.patch.object(proyectos, "TOPE", 2):
            self.pon("Uno")
            self.pon("Dos")
            self.falla("PROYECTOS_LLENO", self.pon, "Tres")


class EncontrarTests(Base):
    def setUp(self):
        super().setUp()
        self.hospital()
        self.pon("Nave Hidrotec", "Hidrotec")
        self.pon("Hospital de Curicó", "Constructora Andes")

    def cual(self, dicho):
        return proyectos._halla(proyectos._todo(), dicho)["id"]

    def test_by_number_name_code_or_the_words_people_put_around(self):
        for dicho in ("1", "n.º 1", "#1", "Hospital de Talca", "hospital talca", "el proyecto del hospital de Talca",
                      "P-2026-014", "p 2026 014", "talca"):
            self.assertEqual(self.cual(dicho), 1, dicho)
        self.assertEqual(self.cual("la nave"), 2)
        self.assertEqual(self.cual("curico"), 3)

    def test_by_client_when_no_name_says_that(self):
        self.assertEqual(self.cual("hidrotec"), 2, "está en el nombre")
        proyectos.cambia("nave", nombre="Nave industrial", ahora=AHORA)
        self.assertEqual(self.cual("hidrotec"), 2, "ahora solo en el cliente")

    def test_if_several_fit_it_asks_and_if_none_it_says_so(self):
        dicho = self.falla("PROYECTO_VARIOS", self.cual, "hospital")
        self.assertIn("n.º 1: Hospital de Talca (P-2026-014)", dicho)
        self.assertIn("n.º 3: Hospital de Curicó", dicho)
        self.assertIn("Di cuál por su número", dicho)
        self.falla("PROYECTO_VARIOS", self.cual, "andes")
        self.falla("PROYECTO_NADA", self.cual, "aeropuerto")
        self.falla("PROYECTO_NADA", self.cual, "9")
        self.falla("PROYECTO_CUAL", self.cual, "  ")
        self.falla("PROYECTO_CUAL", self.cual, None)

    def test_whole_words_only(self):
        self.falla("PROYECTO_NADA", self.cual, "hosp")
        self.falla("PROYECTO_NADA", self.cual, "naves")

    def test_the_one_called_just_like_that_wins_over_the_ones_that_contain_it(self):
        self.pon("Hospital")
        self.assertEqual(self.cual("hospital"), 4)
        self.assertEqual(self.cual("el hospital"), 4)

    def test_when_only_one_is_still_open_it_is_that_one(self):
        proyectos.cambia("3", estado="cerrado", ahora=AHORA)
        self.assertEqual(self.cual("hospital"), 1)
        self.assertEqual(self.cual("hospital de curicó"), 3, "por su nombre entero se llega al cerrado")

    def test_the_window_says_which_by_number_and_a_gone_one_is_not_guessed(self):
        # Un proyecto que se llama «3»: un clic sobre el n.º 9, que no existe, no puede caer en él.
        self.pon("3")
        self.assertEqual(self.cual("3"), 3, "dicho de palabra, un número es primero el n.º")
        self.falla("PROYECTO_NADA", proyectos._halla, proyectos._todo(), 9)
        self.assertEqual(proyectos._halla(proyectos._todo(), 3)["nombre"], "Hospital de Curicó")
        for malo in (None, "", "tres", True, 1.5, [1]):
            self.falla("PROYECTO_CUAL", proyectos._solo_numero, malo)
        self.assertEqual(proyectos._solo_numero("4"), 4)


class CambiarTests(Base):
    def setUp(self):
        super().setUp()
        self.hospital()

    def uno(self):
        return self.todos()[0]

    def test_only_what_is_said_changes_and_empty_takes_it_off(self):
        dicho = proyectos.cambia("hospital", cliente="Andes SpA", entrega="2027-04-01", ahora=AHORA)
        self.assertEqual(dicho, "Cambiado, n.º 1: Hospital de Talca (P-2026-014) · cliente Andes SpA · en marcha · "
                                "entrega el jueves 1 de abril de 2027, en 98 días.")
        p = self.uno()
        self.assertEqual((p["nombre"], p["codigo"], p["nota"]), ("Hospital de Talca", "P-2026-014", "Climatización de quirófanos"))
        proyectos.cambia("1", cliente="", codigo="", nota="", entrega="sin fecha", ahora=AHORA)
        p = self.uno()
        self.assertEqual((p["cliente"], p["codigo"], p["nota"], p["entrega"]), ("", "", "", ""))
        self.falla("PROYECTO_VACIO", proyectos.cambia, "1", nombre="  ")

    def test_the_state_is_said_as_people_say_it(self):
        for dicho, queda in (("en pausa", "pausa"), ("parado", "pausa"), ("entregado", "cerrado"), ("terminado", "cerrado"),
                             ("en marcha", "activo"), ("Cerrado", "cerrado"), ("reabierto", "activo")):
            proyectos.cambia("1", estado=dicho, ahora=AHORA)
            self.assertEqual(self.uno()["estado"], queda, dicho)
        self.falla("PROYECTO_ESTADO", proyectos.cambia, "1", estado="regular")
        proyectos.cambia("1", estado="cerrado", ahora=AHORA)
        self.assertEqual(proyectos.cambia("1", nota="x", ahora=AHORA),
                         "Cambiado, n.º 1: Hospital de Talca (P-2026-014) · cliente Constructora Andes · cerrado.")

    def test_a_new_name_takes_its_tasks_along_and_cannot_be_another_ones(self):
        tareas.pon("Revisar mediciones", None, "Hospital de Talca", ahora=AHORA)
        tareas.pon("Otra cosa", None, "Nave", ahora=AHORA)
        self.pon("Nave")
        self.falla("PROYECTO_YA", proyectos.cambia, "hospital", nombre="nave")
        self.assertEqual(self.uno()["nombre"], "Hospital de Talca")
        proyectos.cambia("hospital", nombre="Hospital Regional", ahora=AHORA)
        self.assertEqual([t["proyecto"] for t in tareas._todo()["tareas"]], ["Hospital Regional", "Nave"])
        self.assertIn("Revisar mediciones", proyectos.ficha("regional", ahora=AHORA))

    def test_people_come_in_and_go_out_and_a_deleted_contact_is_gone_from_the_project(self):
        contactos.pon(*LUIS)
        contactos.pon(*ANA)
        proyectos.cambia("1", mas_gente=["Luis Ortega", "Ana Ruiz"], ahora=AHORA)
        proyectos.cambia("1", mas_gente=["luis ortega"], ahora=AHORA)
        self.assertEqual(self.uno()["gente"], [1, 2], "nadie está dos veces")
        proyectos.cambia("1", menos_gente=["Ana Ruiz"], ahora=AHORA)
        self.assertEqual(self.uno()["gente"], [1])
        contactos.quita(1)
        self.assertEqual(self.ficha(1)["gente"], [])
        self.assertNotIn("Gente:", proyectos.ficha("1", ahora=AHORA))
        with mock.patch.object(proyectos, "GENTE", 1):
            contactos.pon("Marta Gil")
            self.falla("PROYECTO_GENTE", proyectos.cambia, "1", mas_gente=["Ana Ruiz", "Marta Gil"])

    def test_the_folder_can_be_set_changed_and_taken_off(self):
        proyectos.cambia("1", carpeta=str(self.obra), ahora=AHORA)
        self.assertEqual(self.uno()["carpeta"], str(self.obra))
        self.falla("RUTA_VETADA", proyectos.cambia, "1", carpeta=str(self.casa / ".ssh"))
        self.assertEqual(self.uno()["carpeta"], str(self.obra), "un cambio que no vale no toca nada")
        proyectos.cambia("1", carpeta="", ahora=AHORA)
        self.assertEqual(self.uno()["carpeta"], "")

    def test_deleting_takes_it_off_and_leaves_its_tasks(self):
        tareas.pon("Revisar mediciones", None, "Hospital de Talca", ahora=AHORA)
        proyectos.anota("1", "Arranca la obra.", ahora=AHORA)
        self.assertEqual(proyectos.detalle_quita({"proyecto": "hospital"}),
                         "Borrar el proyecto n.º 1: Hospital de Talca y su bitácora (1 nota).\n"
                         "Sus tareas, sus citas, sus contactos y los archivos de su carpeta no se tocan.")
        self.assertEqual(proyectos.quita("hospital"),
                         "Borrado el proyecto n.º 1: Hospital de Talca. Sus tareas siguen en la lista.")
        self.assertEqual(self.todos(), [])
        self.assertEqual(len(tareas._todo()["tareas"]), 1)
        self.falla("PROYECTO_NADA", proyectos.detalle_quita, {"proyecto": "hospital"})
        self.assertEqual(self.pon("Otro"), "Proyecto apuntado, n.º 2: Otro · en marcha.", "un número no se reutiliza")


class TareasYCitasTests(Base):
    def setUp(self):
        super().setUp()
        self.hospital()
        self.pon("Nave Hidrotec", codigo="N-7")

    def suyas(self, cual):
        return [t["texto"] for t in self.ficha(cual)["tareas"]]

    def test_a_task_belongs_to_the_project_its_label_says(self):
        tareas.pon("Con el nombre entero", None, "Hospital de Talca", ahora=AHORA)
        tareas.pon("Con una palabra", None, "hospital", ahora=AHORA)
        tareas.pon("Con el código", None, "p-2026-014", ahora=AHORA)
        tareas.pon("De la nave", None, "nave", ahora=AHORA)
        tareas.pon("De ninguno", None, "Aeropuerto", ahora=AHORA)
        tareas.pon("Sin proyecto", ahora=AHORA)
        self.assertEqual(self.suyas(1), ["Con el nombre entero", "Con una palabra", "Con el código"])
        self.assertEqual(self.suyas(2), ["De la nave"])

    def test_a_task_liv_writes_or_looks_at_leaves_its_project_as_the_one_to_show(self):
        vez = proyectos._ULTIMO["vez"]
        self.assertEqual(proyectos.canonico("hospital"), "Hospital de Talca")
        self.assertEqual(proyectos._ULTIMO["vez"], vez, "preguntar el nombre no toca nada")
        self.assertEqual(proyectos.para_tarea("nave"), "Nave Hidrotec")
        self.assertEqual((proyectos._ULTIMO["n"], proyectos._ULTIMO["vez"]), (2, vez + 1))
        self.assertEqual(proyectos.panel(1, vez, ahora=AHORA)["ficha"]["n"], 2, "la ventana enseña donde cae la tarea")
        # Una tarea de un proyecto sin apuntar, o sin proyecto, no cambia lo que se ve.
        self.assertEqual(proyectos.para_tarea("Aeropuerto"), "Aeropuerto")
        self.assertIsNone(proyectos.para_tarea(None))
        self.assertEqual(proyectos.para_tarea(""), "")
        self.assertEqual(proyectos._ULTIMO["vez"], vez + 1)
        self.pon("Hospital de Curicó")
        self.falla("PROYECTO_VARIOS", proyectos.para_tarea, "hospital")
        self.assertEqual(proyectos.para_tarea("hospital", estricto=False), "hospital")
        self.assertEqual(proyectos._ULTIMO["n"], 3, "el último sigue siendo el que se acaba de apuntar")

    def test_the_most_urgent_first_and_the_done_ones_crossed_out_apart(self):
        tareas.pon("Sin fecha", None, "hospital", ahora=AHORA)
        tareas.pon("Para el martes", "martes", "hospital", ahora=AHORA)
        tareas.pon("Vencida", "2026-12-20", "hospital", ahora=AHORA)
        tareas.pon("Ya hecha", None, "hospital", ahora=AHORA)
        tareas.cambia(busca="ya hecha", hecha=True, ahora=AHORA)
        ficha = self.ficha(1)
        self.assertEqual([t["texto"] for t in ficha["tareas"]], ["Vencida", "Para el martes", "Sin fecha"])
        self.assertEqual([t["texto"] for t in ficha["hechas"]], ["Ya hecha"])
        self.assertEqual((ficha["pendientes"], ficha["vencidas"]), (3, 1))

    def test_what_liv_writes_on_a_task_becomes_the_projects_own_name(self):
        self.assertEqual(proyectos.canonico("hospital"), "Hospital de Talca")
        self.assertEqual(proyectos.canonico("el proyecto de la nave"), "Nave Hidrotec")
        self.assertEqual(proyectos.canonico("N 7"), "Nave Hidrotec")
        self.assertEqual(proyectos.canonico("Aeropuerto"), "Aeropuerto", "una tarea puede decir un proyecto sin apuntar")
        self.assertIsNone(proyectos.canonico(None))
        self.assertEqual(proyectos.canonico(""), "", "vacío es quitarle el proyecto")
        self.pon("Hospital de Curicó")
        self.assertIn("Di cuál", self.falla("PROYECTO_VARIOS", proyectos.canonico, "hospital"))
        self.assertEqual(proyectos.canonico("hospital", estricto=False), "hospital", "al mirar no se pregunta")
        proyectos.cambia("curicó", estado="cerrado", ahora=AHORA)
        self.assertEqual(proyectos.canonico("hospital"), "Hospital de Talca", "el que sigue abierto")

    def test_the_appointments_are_the_ones_that_name_it(self):
        agenda.pon("Reunión de obra hospital Talca", "2026-12-28", "10:00", ahora=AHORA)
        agenda.pon("Visita", "2026-12-29", "16:00", donde="Hospital de Talca, planta 2", ahora=AHORA)
        agenda.pon("Entrega parcial", "2027-01-11", notas="Expediente P-2026-014", ahora=AHORA)
        agenda.pon("Talca: comida con el hospital", "2026-12-30", "14:00", ahora=AHORA)       # no lo nombra seguido
        agenda.pon("Reunión nave Hidrotec", "2026-12-28", "12:00", ahora=AHORA)
        agenda.pon("Hospital de Talca, lejos", "2027-06-01", ahora=AHORA)                     # más allá de lo que se mira
        citas = self.ficha(1)["citas"]
        self.assertEqual([c["titulo"] for c in citas], ["Reunión de obra hospital Talca", "Visita", "Entrega parcial"])
        self.assertEqual((citas[0]["dia"], citas[0]["hora"], citas[0]["cuando"]), ("2026-12-28", "10:00", "lun 28"))
        self.assertEqual([c["titulo"] for c in self.ficha(2)["citas"]], ["Reunión nave Hidrotec"])

    def test_one_that_repeats_comes_once_with_its_next_time(self):
        agenda.pon("Seguimiento Hospital de Talca", "2026-12-21", "09:00", repite="semana", ahora=AHORA)
        (cita,) = self.ficha(1)["citas"]
        self.assertEqual((cita["dia"], cita["hora"]), ("2026-12-28", "09:00"))


class BitacoraTests(Base):
    def setUp(self):
        super().setUp()
        self.hospital()

    def test_a_note_is_kept_with_its_date_and_the_newest_comes_first(self):
        self.assertEqual(proyectos.anota("el hospital", "  El cliente aprobó   el cambio de enfriadora. ",
                                         ahora=AHORA - dt.timedelta(days=3)),
                         "Apuntado en la bitácora de «Hospital de Talca».")
        proyectos.anota("1", "Se retrasa el suministro\nde los fancoils.", ahora=AHORA - dt.timedelta(days=1))
        proyectos.anota("1", "Visita hecha.", ahora=AHORA.replace(hour=9, minute=5))
        notas = self.ficha(1)["bitacora"]
        self.assertEqual([(n["k"], n["cuando"], n["texto"]) for n in notas],
                         [(3, "hoy 09:05", "Visita hecha."), (2, "ayer", "Se retrasa el suministro\nde los fancoils."),
                          (1, "21 dic", "El cliente aprobó el cambio de enfriadora.")])
        dicha = proyectos.ficha("1", ahora=AHORA)
        self.assertIn("Bitácora:\n- 24/12/2026: Visita hecha.\n- 23/12/2026: Se retrasa", dicha)
        self.falla("PROYECTO_NOTA", proyectos.anota, "1", "   ")
        self.falla("PROYECTO_NADA", proyectos.anota, "aeropuerto", "algo")

    def test_claude_gets_the_last_ones_and_the_file_keeps_only_so_many(self):
        with mock.patch.object(proyectos, "BITACORA", 4), mock.patch.object(proyectos, "DE_NOTAS", 2):
            for i in range(6):
                proyectos.anota("1", f"Nota {i}", ahora=AHORA - dt.timedelta(hours=10 - i))
            self.assertEqual([a["texto"] for a in self.todos()[0]["bitacora"]], ["Nota 2", "Nota 3", "Nota 4", "Nota 5"])
            dicha = proyectos.ficha("1", ahora=AHORA)
        self.assertIn("Bitácora (las últimas 2 de 4):\n- 24/12/2026: Nota 5\n- 24/12/2026: Nota 4", dicha)
        self.assertNotIn("Nota 3", dicha)

    def test_the_window_takes_one_off_by_its_number(self):
        for texto in ("Una", "Dos", "Tres"):
            proyectos.anota("1", texto, ahora=AHORA)
        proyectos.desanota(1, 2)
        self.assertEqual([a["texto"] for a in self.todos()[0]["bitacora"]], ["Una", "Tres"])
        self.falla("PROYECTO_NOTA", proyectos.desanota, 1, 2)
        proyectos.anota("1", "Cuatro", ahora=AHORA)
        self.assertEqual([a["id"] for a in self.todos()[0]["bitacora"]], [1, 3, 4], "un número no se reutiliza mientras haya mayores")


class CarpetaTests(Base):
    def setUp(self):
        super().setUp()
        self.hospital(carpeta=str(self.obra))

    def test_the_last_files_touched_come_first_and_the_rest_are_left_out(self):
        self.archivo("Memoria.docx", hace=300)
        self.archivo("Planos/H-CL-01.dwg", hace=60)
        self.archivo("Planos/Rev B/H-CL-02.dwg", hace=10)
        self.archivo("~$Memoria.docx")                          # el de bloqueo de Word
        self.archivo(".oculto/secreto.txt")
        self.archivo("node_modules/x/paquete.json")
        self.archivo("desktop.ini")
        ficha = self.ficha()
        self.assertEqual([(a["nombre"], a["donde"], a["rel"]) for a in ficha["archivos"]],
                         [("H-CL-02.dwg", str(Path("Planos") / "Rev B"), "Planos/Rev B/H-CL-02.dwg"),
                          ("H-CL-01.dwg", "Planos", "Planos/H-CL-01.dwg"), ("Memoria.docx", "", "Memoria.docx")])
        self.assertTrue(ficha["carpeta_vale"])
        self.assertTrue(ficha["archivos_todos"])
        self.assertEqual(ficha["carpeta"], str(self.obra))
        dicha = proyectos.ficha("1", ahora=AHORA)
        self.assertIn(f"Carpeta: {self.obra}\nLo último tocado en ella:\n- Planos/Rev B/H-CL-02.dwg · ", dicha)

    def test_only_so_many_and_a_huge_folder_does_not_hold_the_window(self):
        for i in range(12):
            self.archivo(f"plano-{i:02d}.dwg", hace=100 - i)
        self.assertEqual([a["nombre"] for a in self.ficha()["archivos"]][:2], ["plano-11.dwg", "plano-10.dwg"])
        self.assertEqual(len(self.ficha()["archivos"]), proyectos.ARCHIVOS)
        with mock.patch.object(proyectos, "MIRA", 3):
            self.assertFalse(self.ficha()["archivos_todos"], "se dice que no se ha mirado todo")

    def test_a_link_to_somewhere_else_is_not_followed(self):
        fuera = Path(tempfile.mkdtemp(prefix="liv-fuera-")).resolve()
        self.addCleanup(shutil.rmtree, fuera, True)
        (fuera / "ajeno.txt").write_text("x", encoding="utf-8")
        try:
            os.symlink(fuera, self.obra / "enlace", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("este sistema no deja hacer enlaces")
        self.archivo("propio.txt")
        self.assertEqual([a["nombre"] for a in self.ficha()["archivos"]], ["propio.txt"])
        self.assertNotIn("enlace", [c["nombre"] for c in proyectos.carpetas(str(self.obra))["carpetas"]])
        self.falla("RUTA_FUERA", proyectos.abre, 1, "enlace/ajeno.txt")

    def test_a_folder_that_is_gone_is_said_and_breaks_nothing(self):
        shutil.rmtree(self.obra)
        ficha = self.ficha()
        self.assertEqual((ficha["carpeta_vale"], ficha["carpeta_dice"], ficha["archivos"]),
                         (False, "Esa carpeta ya no está donde estaba.", []))
        self.assertIn("no se puede usar: Esa carpeta ya no está donde estaba.", proyectos.ficha("1", ahora=AHORA))
        self.falla("PROYECTO_CARPETA", proyectos.abre, 1)

    def test_a_folder_written_by_hand_outside_her_user_folder_is_never_walked(self):
        fuera = Path(tempfile.mkdtemp(prefix="liv-fuera-")).resolve()
        self.addCleanup(shutil.rmtree, fuera, True)
        (fuera / "ajeno.txt").write_text("x", encoding="utf-8")
        todo = proyectos._todo()
        todo["proyectos"][0]["carpeta"] = str(fuera)
        lugar.guarda(lugar.PROYECTOS, todo)
        ficha = self.ficha()
        self.assertEqual((ficha["carpeta_vale"], ficha["archivos"]), (False, []))
        self.assertIn("Solo miro dentro de tu carpeta de usuario", ficha["carpeta_dice"])
        self.assertNotIn("ajeno.txt", proyectos.ficha("1", ahora=AHORA))
        self.falla("PROYECTO_CARPETA", proyectos.abre, 1)

    def test_a_click_opens_the_folder_or_one_of_its_files_and_nothing_else(self):
        plano = self.archivo("Planos/H-CL-01.dwg")
        self.archivo("instalar.exe")
        (self.casa / "Documents" / "otro.txt").write_text("x", encoding="utf-8")
        tocados = []
        with mock.patch.object(pc, "_lanza") as lanza:
            self.assertEqual(proyectos.abre(1), "Abierta la carpeta de «Hospital de Talca».")
            self.assertEqual(proyectos.abre(1, "Planos/H-CL-01.dwg", lambda ruta, que: tocados.append((ruta, que))),
                             "Abierto H-CL-01.dwg.")
            self.assertEqual([llamada.args[0] for llamada in lanza.call_args_list], [str(self.obra), str(plano)])
            self.falla("RUTA_FUERA", proyectos.abre, 1, "../../otro.txt")
            self.falla("RUTA_FUERA", proyectos.abre, 1, str(self.casa / "Documents" / "otro.txt"))
            self.falla("RUTA_VETADA", proyectos.abre, 1, str(self.casa / ".ssh"))
            self.falla("PROYECTO_ARCHIVO", proyectos.abre, 1, "Planos/no-esta.dwg")
            self.falla("PROYECTO_PROGRAMA", proyectos.abre, 1, "instalar.exe")
            self.assertEqual(lanza.call_count, 2)
        self.assertEqual(tocados, [(plano, "abierto")])
        proyectos.cambia("1", carpeta="", ahora=AHORA)
        self.assertIn("no tiene carpeta", self.falla("PROYECTO_CARPETA", proyectos.abre, 1))

    def test_choosing_a_folder_never_leaves_her_user_folder_nor_enters_where_keys_live(self):
        (self.casa / "Documents" / "Zeta").mkdir()
        (self.casa / "Documents" / "álbum").mkdir()
        (self.casa / "Documents" / "suelto.txt").write_text("x", encoding="utf-8")
        (self.casa / "OneDrive - GELA").mkdir()
        raiz = proyectos.carpetas()
        self.assertEqual((raiz["ruta"], raiz["nombre"], raiz["sube"]), (str(self.casa), "Tu carpeta", ""))
        nombres = [c["nombre"] for c in raiz["carpetas"]]
        self.assertEqual(nombres, ["Desktop", "Documents", "Downloads", "OneDrive - GELA"], "ni AppData ni .ssh")
        self.assertEqual([a["nombre"] for a in raiz["atajos"]], ["Escritorio", "Documentos", "Descargas", "OneDrive - GELA"])
        dentro = proyectos.carpetas(str(self.casa / "Documents"))
        self.assertEqual([c["nombre"] for c in dentro["carpetas"]], ["álbum", "Obras", "Zeta"], "solo carpetas, en orden")
        self.assertEqual(dentro["carpetas"][1]["ruta"], str(self.casa / "Documents" / "Obras"))
        self.assertEqual(dentro["sube"], str(self.casa))
        self.assertEqual([m["nombre"] for m in proyectos.carpetas(str(self.obra))["migas"]],
                         ["Tu carpeta", "Documents", "Obras", "Hospital"])
        self.falla("RUTA_FUERA", proyectos.carpetas, str(self.casa.parent))
        self.falla("RUTA_VETADA", proyectos.carpetas, str(self.casa / "AppData"))
        self.falla("PROYECTO_CARPETA", proyectos.carpetas, str(self.casa / "Documents" / "No está"))
        with mock.patch.object(proyectos, "CARPETAS", 2):
            corta = proyectos.carpetas(str(self.casa / "Documents"))
        self.assertEqual((len(corta["carpetas"]), corta["mas"]), (2, 1))


class DecirTests(Base):
    def test_with_none_it_says_so(self):
        self.assertEqual(proyectos.mira(ahora=AHORA), "No hay ningún proyecto apuntado.")
        self.assertEqual(proyectos.dice(), "No hay ningún proyecto apuntado.")

    def test_the_list_starts_with_what_is_delivered_first_and_keeps_the_closed_ones_back(self):
        self.hospital()
        self.pon("Nave Hidrotec", entrega="martes")
        self.pon("Sin fecha")
        self.pon("Parado")
        self.pon("Viejo")
        proyectos.cambia("parado", estado="en pausa", ahora=AHORA)
        proyectos.cambia("viejo", estado="cerrado", ahora=AHORA)
        tareas.pon("Vencida", "2026-12-20", "nave", ahora=AHORA)
        tareas.pon("Pendiente", None, "nave", ahora=AHORA)
        lineas = proyectos.mira(ahora=AHORA).split("\n")
        self.assertEqual(lineas[0], "3 proyectos en marcha, 1 en pausa, 1 cerrado (hoy es jueves 24 de diciembre de 2026):")
        self.assertEqual(lineas[1], "- n.º 2: Nave Hidrotec · en marcha · entrega el martes 29 de diciembre de 2026, en 5 días"
                                    " · 2 tareas pendientes, 1 vencida")
        self.assertEqual([linea.split(":")[1].split(" · ")[0].strip() for linea in lineas[2:5]],
                         ["Hospital de Talca (P-2026-014)", "Sin fecha", "Parado"])
        self.assertEqual(lineas[5], "(El cerrado no sale: pídelo con `cerrados`.)")
        self.assertIn("- n.º 5: Viejo · cerrado", proyectos.mira(cerrados=True, ahora=AHORA))

    def test_only_closed_ones_is_said_too(self):
        self.pon("Viejo")
        proyectos.cambia("viejo", estado="cerrado", ahora=AHORA)
        self.assertEqual(proyectos.mira(ahora=AHORA),
                         "Ningún proyecto en marcha, 1 cerrado (hoy es jueves 24 de diciembre de 2026).\n"
                         "(El cerrado no sale: pídelo con `cerrados`.)")

    def test_a_long_list_is_cut_and_says_so(self):
        with mock.patch.object(proyectos, "LISTA", 2):
            for nombre in ("Uno", "Dos", "Tres"):
                self.pon(nombre)
            self.assertTrue(proyectos.mira(ahora=AHORA).endswith("… y 1 más."))

    def test_the_sheet_says_everything_of_one_and_of_its_people_neither_mail_nor_phone(self):
        contactos.pon(*LUIS)
        contactos.pon(*ANA)
        self.hospital(gente=["Luis Ortega", "Ana Ruiz"])
        tareas.pon("Pedir presupuesto de la enfriadora", "2026-12-20", "hospital", ahora=AHORA)
        agenda.pon("Reunión de obra hospital Talca", "2026-12-28", "10:00", donde="Sala 2", ahora=AHORA)
        self.assertEqual(proyectos.ficha("el hospital", ahora=AHORA), "\n".join([
            "Proyecto n.º 1: Hospital de Talca (código P-2026-014) · en marcha (hoy es jueves 24 de diciembre de 2026)",
            "Cliente: Constructora Andes",
            "Qué es: Climatización de quirófanos",
            "Entrega: el lunes 15 de marzo de 2027, en 81 días",
            "Gente: Luis Ortega (Hidrotec), instalador de la nave; Ana Ruiz, la arquitecta.",
            "1 tarea pendiente, 1 vencida:",
            "- n.º 1: Pedir presupuesto de la enfriadora · vencida hace 4 días",
            "Próximas citas que lo nombran:",
            "- n.º 1: lunes 28 de diciembre de 2026, de 10:00 a 11:00 · «Reunión de obra hospital Talca» · en Sala 2"]))
        for dato in ("luis@hidrotec.test", "600 111 222", "ana@ruiz.test"):
            self.assertNotIn(dato, proyectos.ficha("1", ahora=AHORA))

    def test_an_empty_one_says_what_it_lacks(self):
        self.pon("Nave")
        self.assertEqual(proyectos.ficha("nave", ahora=AHORA), "\n".join([
            "Proyecto n.º 1: Nave · en marcha (hoy es jueves 24 de diciembre de 2026)",
            "Entrega: sin fecha.",
            "No tiene tareas pendientes.",
            "No hay citas próximas que lo nombren."]))

    def test_without_saying_which_it_is_the_list_and_with_a_name_its_sheet(self):
        self.hospital()
        self.assertTrue(proyectos.dice().startswith("1 proyecto en marcha"))
        self.assertTrue(proyectos.dice("").startswith("1 proyecto en marcha"))
        self.assertTrue(proyectos.dice("hospital").startswith("Proyecto n.º 1: Hospital de Talca"))
        self.assertTrue(proyectos.dice(1).startswith("Proyecto n.º 1: Hospital de Talca"))


class VentanaTests(Base):
    def setUp(self):
        super().setUp()
        contactos.pon(*LUIS)
        contactos.pon(*ANA)
        self.hospital()
        self.pon("Nave Hidrotec", entrega="martes")

    def test_the_panel_gets_all_in_order_and_the_sheet_of_one(self):
        visto = proyectos.panel(ahora=AHORA)
        self.assertEqual([(p["n"], p["nombre"], p["estado_dice"], p["plazo"], p["dias"]) for p in visto["proyectos"]],
                         [(2, "Nave Hidrotec", "en marcha", "mar 29", 5), (1, "Hospital de Talca", "en marcha", "15 mar 2027", 81)])
        self.assertEqual(visto["total"], 2)
        self.assertEqual(visto["contactos"], [{"n": 2, "nombre": "Ana Ruiz", "empresa": ""},
                                              {"n": 1, "nombre": "Luis Ortega", "empresa": "Hidrotec"}])
        ficha = visto["ficha"]
        self.assertEqual((ficha["n"], ficha["entrega_larga"], ficha["notas"]), (2, "martes 29 de diciembre de 2026", 0))
        self.assertEqual(proyectos.panel(1, visto["vez"], ahora=AHORA)["ficha"]["n"], 1)
        self.assertIsNone(proyectos.panel(0, visto["vez"], ahora=AHORA)["ficha"], "0 es la ficha en blanco")
        self.assertEqual(proyectos.panel(9, visto["vez"], ahora=AHORA)["ficha"]["n"], 2, "uno que ya no está: el primero")

    def test_the_one_liv_just_touched_is_shown_until_the_window_knows(self):
        vez = proyectos.panel(ahora=AHORA)["vez"]
        self.assertEqual(proyectos.panel(2, vez, ahora=AHORA)["ficha"]["n"], 2)
        proyectos.ficha("hospital", ahora=AHORA)                        # LIV mira el hospital
        visto = proyectos.panel(2, vez, ahora=AHORA)
        self.assertEqual(visto["ficha"]["n"], 1, "aunque la ventana tuviera elegido otro")
        self.assertEqual(proyectos.panel(2, visto["vez"], ahora=AHORA)["ficha"]["n"], 2, "una vez sabido, manda la ventana")
        proyectos.mira(ahora=AHORA)                                     # mirar la lista no elige ninguno
        self.assertEqual(proyectos.panel(2, visto["vez"], ahora=AHORA)["ficha"]["n"], 2)

    def test_a_click_does_everything_without_claude_and_stays_on_that_project(self):
        visto = proyectos.desde_ventana({"pon": {"nombre": "Torre Norte", "cliente": "Inmobiliaria Sur", "entrega": "2027-02-01"}})
        self.assertEqual((visto["ficha"]["n"], visto["ficha"]["cliente"], visto["ficha"]["entrega"]), (3, "Inmobiliaria Sur", "2027-02-01"))
        visto = proyectos.desde_ventana({"n": 1, "cambia": {"cliente": "Andes SpA", "estado": "pausa", "entrega": ""}})
        self.assertEqual((visto["ficha"]["n"], visto["ficha"]["cliente"], visto["ficha"]["estado"], visto["ficha"]["entrega"]),
                         (1, "Andes SpA", "pausa", ""))
        self.assertEqual(visto["ficha"]["nota"], "Climatización de quirófanos", "lo que no se manda no cambia")
        visto = proyectos.desde_ventana({"n": 1, "nota": "Visita hecha."})
        self.assertEqual([n["texto"] for n in visto["ficha"]["bitacora"]], ["Visita hecha."])
        visto = proyectos.desde_ventana({"n": 1, "nota_quita": visto["ficha"]["bitacora"][0]["k"]})
        self.assertEqual(visto["ficha"]["bitacora"], [])
        visto = proyectos.desde_ventana({"n": 1, "tarea": "Revisar mediciones", "para": "2026-12-29"})
        self.assertEqual([(t["texto"], t["para"], t["proyecto"]) for t in visto["ficha"]["tareas"]],
                         [("Revisar mediciones", "2026-12-29", "Hospital de Talca")])
        visto = proyectos.desde_ventana({"n": 1, "gente_pon": 2})
        self.assertEqual([(g["n"], g["nombre"], g["correo"]) for g in visto["ficha"]["gente"]], [(2, "Ana Ruiz", "ana@ruiz.test")])
        self.assertEqual(proyectos.desde_ventana({"n": 1, "gente_quita": 2})["ficha"]["gente"], [])
        visto = proyectos.desde_ventana({"n": 1, "carpeta": str(self.obra)})
        self.assertEqual((visto["ficha"]["carpeta"], visto["ficha"]["carpeta_vale"]), (str(self.obra), True))
        self.assertEqual(proyectos.desde_ventana({"n": 1, "carpeta": ""})["ficha"]["carpeta"], "")
        visto = proyectos.desde_ventana({"n": 3, "quita": True})
        self.assertEqual(([p["n"] for p in visto["proyectos"]], visto["ficha"]["n"]), ([2, 1], 2))

    def test_the_form_sends_every_field_and_the_empty_ones_are_just_empty(self):
        # El formulario de la ventana manda todos sus campos, también los que se dejan en blanco.
        visto = proyectos.desde_ventana({"pon": {"nombre": "Torre Norte", "cliente": "", "codigo": "", "entrega": "", "nota": ""}})
        ficha = visto["ficha"]
        self.assertEqual((ficha["n"], ficha["nombre"], ficha["cliente"], ficha["codigo"], ficha["entrega"], ficha["nota"], ficha["estado"]),
                         (3, "Torre Norte", "", "", "", "", "activo"))
        for estado, dice in (("pausa", "en pausa"), ("cerrado", "cerrado"), ("activo", "en marcha")):
            visto = proyectos.desde_ventana({"n": 3, "cambia": {"nombre": "Torre Norte", "cliente": "Inmobiliaria Sur", "codigo": "T-1",
                                                                "entrega": "2027-02-01", "estado": estado, "nota": ""}})
            self.assertEqual((visto["ficha"]["estado"], visto["ficha"]["estado_dice"], visto["ficha"]["entrega"], visto["ficha"]["codigo"]),
                             (estado, dice, "2027-02-01", "T-1"))

    def test_what_is_not_understood_or_points_nowhere_is_refused(self):
        self.falla("PROYECTO_ORDEN", proyectos.desde_ventana, {"n": 1})
        self.falla("PROYECTO_CUAL", proyectos.desde_ventana, {"nota": "sin decir cuál"})
        self.falla("PROYECTO_CUAL", proyectos.desde_ventana, {"n": "hospital", "nota": "por nombre no"})
        self.falla("PROYECTO_NADA", proyectos.desde_ventana, {"n": 9, "nota": "a uno que no está"})
        self.falla("PROYECTO_VACIO", proyectos.desde_ventana, {"pon": {"nombre": ""}})
        self.falla("PROYECTO_YA", proyectos.desde_ventana, {"n": 2, "cambia": {"nombre": "Hospital de Talca"}})
        self.falla("RUTA_VETADA", proyectos.desde_ventana, {"n": 1, "carpeta": str(self.casa / ".ssh")})
        self.falla("PROYECTO_GENTE", proyectos.desde_ventana, {"n": 1, "gente_pon": 99})
        self.assertEqual(self.todos()[0]["bitacora"], [])

    def test_the_tab_counts_the_ones_that_need_a_look(self):
        self.assertEqual(proyectos.resumen(ahora=AHORA), {"activos": 2, "atencion": 1}, "la nave se entrega en 5 días")
        tareas.pon("Vencida", "2026-12-20", "hospital", ahora=AHORA)
        self.assertEqual(proyectos.resumen(ahora=AHORA), {"activos": 2, "atencion": 2})
        proyectos.cambia("nave", estado="en pausa", ahora=AHORA)
        self.assertEqual(proyectos.resumen(ahora=AHORA), {"activos": 1, "atencion": 1}, "uno parado no pide nada")
        self.assertEqual([p["atencion"] for p in proyectos.panel(ahora=AHORA)["proyectos"]], [True, False])
        self.assertEqual(tablero.vivo(True)["proyectos"], proyectos.resumen())

    def test_the_panel_asks_for_it_as_a_scene(self):
        visto = escenas.datos({"cual": "proyectos", "n": 1, "visto": proyectos._ULTIMO["vez"]})
        self.assertEqual((visto["ficha"]["n"], visto["total"]), (1, 2))


class ArchivoTests(Base):
    def test_the_file_is_hers_and_readable(self):
        self.hospital()
        proyectos.anota("1", "Arranca la obra.", ahora=AHORA)
        guardado = json.loads(lugar.PROYECTOS.read_text(encoding="utf-8"))
        self.assertEqual(guardado["siguiente"], 2)
        self.assertEqual(guardado["proyectos"][0]["nombre"], "Hospital de Talca")
        self.assertEqual(guardado["proyectos"][0]["bitacora"][0]["texto"], "Arranca la obra.")
        self.assertIn("Climatización de quirófanos", lugar.PROYECTOS.read_text(encoding="utf-8"), "las tildes, tal cual")

    def test_a_broken_file_breaks_nothing(self):
        for roto in ("esto no es JSON", "[1, 2]", '{"proyectos": "no"}', '{"proyectos": [1, null, {"id": "x"}], "siguiente": "z"}',
                     '{"proyectos": [{"id": 1, "nombre": ""}, {"id": 0, "nombre": "Cero"}]}'):
            lugar.PROYECTOS.parent.mkdir(parents=True, exist_ok=True)
            lugar.PROYECTOS.write_text(roto, encoding="utf-8")
            self.assertEqual(proyectos.mira(ahora=AHORA), "No hay ningún proyecto apuntado.", roto)
            self.assertEqual(proyectos.panel(ahora=AHORA)["proyectos"], [])
            self.assertEqual(proyectos.canonico("hospital"), "hospital")
        lugar.PROYECTOS.write_text(json.dumps({"siguiente": 1, "proyectos": [
            {"id": 4, "nombre": "  Nave   Hidrotec ", "estado": "raro", "entrega": "ayer", "carpeta": 7, "gente": [1, "dos", 1, True, -3],
             "bitacora": [{"texto": "vale", "cuando": 1798000000}, {"texto": "", "cuando": 1}, {"texto": "sin fecha"}, "x",
                          {"id": 1, "texto": "repite número", "cuando": 1798000001.5}]},
            {"id": 4, "nombre": "Repetido"}]}), encoding="utf-8")
        (p,) = self.todos()
        self.assertEqual((p["nombre"], p["estado"], p["entrega"], p["carpeta"], p["gente"]), ("Nave Hidrotec", "activo", "", "", [1]))
        self.assertEqual([(a["id"], a["texto"]) for a in p["bitacora"]], [(1, "vale"), (2, "repite número")])
        self.assertEqual(self.pon("Otro"), "Proyecto apuntado, n.º 5: Otro · en marcha.")

    def test_a_disk_that_cannot_be_written_is_said(self):
        with mock.patch.object(lugar, "guarda", side_effect=OSError("disco lleno")):
            self.assertIn("OSError", self.falla("PROYECTOS_DISCO", self.pon, "Hospital"))


class HerramientasTests(Base):
    NUEVAS = ("proyectos", "apuntar_proyecto", "cambiar_proyecto", "anotar_proyecto", "borrar_proyecto")

    def mano(self, nombre):
        return herramientas.por_nombre()[nombre]

    def test_liv_writes_looks_changes_notes_and_deletes(self):
        contactos.pon(*LUIS)
        self.assertIn("n.º 1: Hospital de Talca", self.mano("apuntar_proyecto").hace({
            "nombre": "Hospital de Talca", "cliente": "Constructora Andes", "entrega": "2027-03-15", "gente": ["Luis Ortega"],
            "carpeta": str(self.obra)}))
        self.assertTrue(self.mano("proyectos").hace({}).startswith("1 proyecto en marcha"))
        self.assertIn("Gente: Luis Ortega (Hidrotec)", self.mano("proyectos").hace({"proyecto": "hospital"}))
        self.assertIn("en pausa", self.mano("cambiar_proyecto").hace({"proyecto": "hospital", "estado": "en pausa"}))
        self.assertEqual(self.todos()[0]["estado"], "pausa")
        self.assertEqual(self.mano("anotar_proyecto").hace({"proyecto": "el hospital", "nota": "El cliente aprobó el cambio."}),
                         "Apuntado en la bitácora de «Hospital de Talca».")
        self.assertIn("Borrado el proyecto n.º 1", self.mano("borrar_proyecto").hace({"proyecto": "1"}))
        self.assertEqual(self.mano("proyectos").hace({}), "No hay ningún proyecto apuntado.")

    def test_a_task_liv_writes_for_a_project_lands_in_its_sheet(self):
        self.hospital()
        self.pon("Hospital de Curicó")
        dicho = self.mano("apuntar_tarea").hace({"texto": "Revisar mediciones", "proyecto": "talca"})
        self.assertTrue(dicho.endswith("proyecto «Hospital de Talca»."), dicho)
        # Si podría ser de dos, no se adivina: se le dice a LIV, que pregunta.
        self.assertIn("Di cuál", self.falla("PROYECTO_VARIOS", self.mano("apuntar_tarea").hace,
                                           {"texto": "Otra", "proyecto": "hospital"}))
        self.assertEqual(len(tareas._todo()["tareas"]), 1)
        self.mano("apuntar_tarea").hace({"texto": "Suelta", "proyecto": "Aeropuerto"})
        self.mano("cambiar_tarea").hace({"busca": "suelta", "proyecto": "curico"})
        self.assertEqual([t["proyecto"] for t in tareas._todo()["tareas"]], ["Hospital de Talca", "Hospital de Curicó"])
        self.assertIn("1 tarea pendiente del proyecto «Hospital de Talca»", self.mano("tareas").hace({"proyecto": "talca"}))
        self.assertIn("2 tareas pendientes del proyecto «hospital»", self.mano("tareas").hace({"proyecto": "hospital"}))

    def test_what_is_shown_of_each_step(self):
        self.assertEqual(self.mano("proyectos").ve({}), "proyectos")
        self.assertEqual(self.mano("proyectos").ve({"proyecto": "Hospital de Talca"}), "proyectos · Hospital de Talca")
        self.assertEqual(self.mano("apuntar_proyecto").ve({"nombre": "Hospital de Talca"}), "apuntar proyecto · Hospital de Talca")
        self.assertEqual(self.mano("cambiar_proyecto").ve({"proyecto": "hospital", "cliente": "X"}), "cambiar proyecto · hospital")
        self.assertEqual(self.mano("cambiar_proyecto").ve({"proyecto": "hospital", "estado": "cerrado"}),
                         "cambiar proyecto · hospital · cerrado")
        self.assertEqual(self.mano("anotar_proyecto").ve({"proyecto": "hospital", "nota": "El cliente aprobó el cambio."}),
                         "bitácora · hospital · El cliente aprobó el cambio.")
        self.assertEqual(self.mano("borrar_proyecto").ve({"proyecto": "hospital"}), "borrar proyecto · hospital")

    def test_they_have_their_own_panel_and_only_looking_sends_them_out(self):
        for nombre in self.NUEVAS:
            self.assertEqual(herramientas.tema(nombre), "proyectos", nombre)
            # Un encargo aparte o una rutina no miran ni tocan los proyectos: su ficha nombra a la gente.
            self.assertNotIn(nombre, encargos.PUEDE)
            self.assertEqual(self.mano(nombre).sale, nombre == "proyectos", nombre)
            self.assertFalse(self.mano(nombre).ajeno, nombre)
        for nombre in ("apuntar_proyecto", "cambiar_proyecto", "anotar_proyecto"):
            self.assertFalse(self.mano(nombre).permiso, nombre)
            # Tras leer algo escrito por otros (un correo), cambiar un proyecto pide su clic.
            self.assertTrue(agente.recela(self.mano(nombre), {}), nombre)
        self.assertFalse(agente.recela(self.mano("proyectos"), {}))

    def test_deleting_one_waits_for_her_click_with_what_is_lost_on_screen(self):
        self.hospital()
        proyectos.anota("1", "Arranca la obra.", ahora=AHORA)
        borrar = self.mano("borrar_proyecto")
        self.assertTrue(borrar.permiso)
        self.assertIs(borrar.detalle, proyectos.detalle_quita)
        U = lambda n, nombre, datos: {"type": "tool_use", "id": f"toolu_{n}", "name": nombre, "input": datos}
        red = Red(respuesta([U(1, "borrar_proyecto", {"proyecto": "hospital"})], "tool_use"),
                  respuesta([{"type": "text", "text": "Te pido que apruebes borrar el hospital."}]),
                  respuesta([{"type": "text", "text": "Borrado."}]))
        lugar.AGENTE.mkdir(parents=True, exist_ok=True)
        lugar.CLAVE.write_text("sk-ant-prueba", encoding="utf-8")
        pasos = []
        quien = agente.Agente(cliente=red.cliente())
        quien.turno("borra el proyecto del hospital", pasos.append)
        (pide,) = [p for p in pasos if p.get("t") == "permiso"]
        self.assertEqual((pide["ve"], pide["tema"]), ("borrar proyecto · hospital", "proyectos"))
        self.assertIn("Hospital de Talca y su bitácora (1 nota)", pide["detalle"])
        self.assertEqual(len(self.todos()), 1, "sin su clic no se borra")
        quien.decide(pide["n"], True, pasos.append)
        self.assertEqual(self.todos(), [])

    def test_a_turn_that_looks_at_one_shows_its_panel_and_chooses_it(self):
        self.hospital()
        self.pon("Nave Hidrotec")
        U = lambda n, nombre, datos: {"type": "tool_use", "id": f"toolu_{n}", "name": nombre, "input": datos}
        red = Red(respuesta([U(1, "proyectos", {"proyecto": "nave"}), U(2, "apuntar_tarea", {"texto": "Medir", "proyecto": "nave"})],
                            "tool_use"),
                  respuesta([{"type": "text", "text": "Va bien, sin nada vencido."}]))
        lugar.AGENTE.mkdir(parents=True, exist_ok=True)
        lugar.CLAVE.write_text("sk-ant-prueba", encoding="utf-8")
        pasos = []
        agente.Agente(cliente=red.cliente()).turno("¿cómo va la nave?", pasos.append)
        mira, apunta = [p for p in pasos if p.get("t") == "accion"]
        self.assertEqual((mira["ve"], mira["ok"], mira["tema"]), ("proyectos · nave", True, "proyectos"))
        self.assertTrue(mira.get("sale"), "se marca que ese dato ha ido a Claude")
        self.assertNotIn("tarea", mira)
        # La tarea es del tema de la agenda, pero dice que es una tarea: la ventana no se va de la ficha.
        self.assertEqual((apunta["tema"], apunta["tarea"]), ("agenda", True))
        vez = proyectos._ULTIMO["vez"]
        self.assertEqual(proyectos.panel(1, vez - 1, ahora=AHORA)["ficha"]["n"], 2)

    def test_the_model_is_told_how_tasks_and_appointments_hang_from_a_project(self):
        dicho = self.mano("proyectos").para
        for palabra in ("apuntar_tarea", "apuntar_cita", "no la leas entera"):
            self.assertIn(palabra, dicho)
        self.assertIn("`anotar_proyecto`", agente.QUIEN)
        self.assertIn("ciérralo", self.mano("borrar_proyecto").para)


class RutaTests(CasoServidor):
    def setUp(self):
        super().setUp()
        self.casa = Path(tempfile.mkdtemp(prefix="liv-casa-")).resolve()
        self.addCleanup(shutil.rmtree, self.casa, True)
        (self.casa / "Documents" / "Obras" / "Hospital").mkdir(parents=True)
        (self.casa / ".ssh").mkdir()
        (self.casa / "Documents" / "Obras" / "Hospital" / "Memoria.docx").write_text("x", encoding="utf-8")
        parche = mock.patch.object(Path, "home", return_value=self.casa)
        parche.start()
        self.addCleanup(parche.stop)

    def test_the_window_works_on_projects_with_its_key_and_without_claude(self):
        self.abre()
        obra = self.casa / "Documents" / "Obras" / "Hospital"
        codigo, _, crudo = self.pide("/api/proyecto", {"pon": {"nombre": "Hospital de Talca"}}, llave=False)
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (403, "SIN_LLAVE"))
        codigo, visto = self.dice("proyecto", {"pon": {"nombre": "Hospital de Talca", "cliente": "Constructora Andes"}})
        self.assertEqual((codigo, [p["nombre"] for p in visto["proyectos"]], visto["ficha"]["n"]), (200, ["Hospital de Talca"], 1))
        codigo, visto = self.dice("proyecto", {"n": 1, "tarea": "Revisar mediciones"})
        self.assertEqual((codigo, [t["texto"] for t in visto["ficha"]["tareas"]]), (200, ["Revisar mediciones"]))
        codigo, visto = self.dice("proyecto", {"pon": {"nombre": "hospital de talca"}})
        self.assertEqual((codigo, visto["codigo"]), (409, "PROYECTO_YA"))
        self.assertEqual(self.dice("proyecto", {})[1]["codigo"], "PROYECTO_ORDEN")
        codigo, visto = self.dice("escena", {"cual": "proyectos", "n": 1})
        self.assertEqual((codigo, visto["total"], visto["ficha"]["pendientes"]), (200, 1, 1))
        # Elegir carpeta: dentro de la del usuario, y nunca donde viven las claves.
        codigo, visto = self.dice("proyecto_carpetas", {"ruta": str(self.casa / "Documents" / "Obras")})
        self.assertEqual((codigo, [c["nombre"] for c in visto["carpetas"]]), (200, ["Hospital"]))
        self.assertEqual(self.dice("proyecto_carpetas", {})[1]["ruta"], str(self.casa))
        self.assertEqual(self.dice("proyecto_carpetas", {"ruta": str(self.casa / ".ssh")}), (403, mock.ANY))
        self.assertEqual(self.dice("proyecto_carpetas", {"ruta": str(self.casa.parent)})[1]["codigo"], "RUTA_FUERA")
        codigo, visto = self.dice("proyecto", {"n": 1, "carpeta": str(obra)})
        self.assertEqual((codigo, [a["nombre"] for a in visto["ficha"]["archivos"]]), (200, ["Memoria.docx"]))
        with mock.patch.object(pc, "_lanza") as lanza:
            self.assertEqual(self.dice("proyecto_abre", {"n": 1}), (200, {"dice": "Abierta la carpeta de «Hospital de Talca»."}))
            self.assertEqual(self.dice("proyecto_abre", {"n": 1, "rel": "Memoria.docx"}), (200, {"dice": "Abierto Memoria.docx."}))
            self.assertEqual(self.dice("proyecto_abre", {"n": 1, "rel": "../../../.ssh"})[1]["codigo"], "RUTA_VETADA")
            self.assertEqual(self.dice("proyecto_abre", {"n": "hospital"})[1]["codigo"], "PROYECTO_CUAL")
            self.assertEqual([llamada.args[0] for llamada in lanza.call_args_list], [str(obra), str(obra / "Memoria.docx")])
        self.assertEqual([a["nombre"] for a in tablero.recientes()], ["Memoria.docx"], "lo abierto sale en los últimos archivos")
        self.assertEqual(self.dice("tablero", {"ligero": True})[1]["proyectos"], {"activos": 1, "atencion": 0})
        self.assertEqual(self.dice("proyecto", {"n": 1, "quita": True})[1]["total"], 0)
        self.assertEqual(self.red.pedidos, [], "nada de esto pasa por Claude")


if __name__ == "__main__":
    unittest.main()
