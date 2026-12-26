"""Las manos de LIV: lo que abre, lo que lee de tus archivos, lo que recuerda y lo que avisa."""
import datetime as dt
import os
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from nucleo import archivos, avisos, lugar, memoria, pc
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba

COSAS = [("Revit 2025", "r.lnk"), ("Revit Viewer 2025", "v.lnk"), ("Excel", "e.lnk"),
         ("Bloc de notas", "b.lnk"), ("Calculadora", "c.lnk"), ("AutoCAD 2025", "a.lnk")]


class AbrirTests(unittest.TestCase):
    def test_the_exact_name_wins(self):
        self.assertEqual(pc.elige("excel", COSAS)[0], ("Excel", "e.lnk"))
        self.assertEqual(pc.elige("Bloc de Notas", COSAS)[0][0], "Bloc de notas")

    def test_accents_and_case_do_not_matter(self):
        self.assertEqual(pc.elige("CALCULADORA", COSAS)[0][0], "Calculadora")
        self.assertEqual(pc.plano("  Música   Nueva "), "musica nueva")

    def test_a_tie_opens_nothing_and_lists_the_candidates(self):
        # Abrir el programa equivocado es peor que preguntar.
        elegido, parecidos = pc.elige("revit", COSAS)
        self.assertIsNone(elegido)
        self.assertEqual(parecidos, ["Revit 2025", "Revit Viewer 2025"])

    def test_one_partial_match_is_enough(self):
        self.assertEqual(pc.elige("autocad", COSAS)[0][0], "AutoCAD 2025")
        self.assertEqual(pc.elige("notas", COSAS)[0][0], "Bloc de notas")

    def test_two_letters_are_not_a_name(self):
        self.assertEqual(pc.elige("ex", COSAS), (None, []))

    def test_only_what_looks_like_a_web_address_is_one(self):
        self.assertEqual(pc.web("youtube.com"), "https://youtube.com")
        self.assertEqual(pc.web("https://www.aemet.es/es"), "https://www.aemet.es/es")
        for no in ("revit", "el plano.dwg de ayer", r"C:\Users\x\a.txt", "a.b", "hola."):
            self.assertIsNone(pc.web(no), no)

    def test_outside_windows_it_says_so_instead_of_pretending(self):
        if pc.WINDOWS:
            self.skipTest("esta regla es para cuando no es Windows")
        for hace in (lambda: pc.abrir("calculadora"), pc.bloquear, pc.captura,
                     lambda: pc.tecla("silenciar"), lambda: pc.ejecuta("Get-Date")):
            with self.assertRaises(Fallo) as mal:
                hace()
            self.assertEqual(mal.exception.code, "SOLO_WINDOWS")

    def test_only_the_listed_keys_can_be_pressed(self):
        with self.assertRaises(Fallo) as mal:
            pc.tecla("borrar_todo")
        self.assertEqual(mal.exception.code, "TECLA_NO")


class GuardarTests(unittest.TestCase):
    """Lo que LIV guarda no se pierde porque otro lo este leyendo, ni porque no se deje leer un instante."""

    def setUp(self):
        self.ruta = casa_de_prueba(self) / "cosas.json"
        for parche in (mock.patch.object(lugar, "_SIN_LEER", set()), mock.patch.object(lugar, "PAUSA", 0.005)):
            parche.start()
            self.addCleanup(parche.stop)

    def test_reading_while_saving_never_sees_an_empty_house_nor_makes_saving_fail(self):
        lugar.guarda(self.ruta, {"n": 0})
        malas, fin = [], threading.Event()

        def mira():
            while not fin.is_set():
                visto = lugar.lee(self.ruta, None)
                if visto is None:
                    malas.append("vacio")

        def suma():
            try:
                for n in range(150):
                    lugar.guarda(self.ruta, {"n": n, "relleno": "x" * 4000})
            except OSError as exc:
                malas.append(type(exc).__name__)
        hilos = [threading.Thread(target=mira) for _ in range(3)] + [threading.Thread(target=suma) for _ in range(2)]
        for hilo in hilos:
            hilo.start()
        for hilo in hilos[3:]:
            hilo.join(60)
        fin.set()
        for hilo in hilos[:3]:
            hilo.join(10)
        self.assertEqual(malas, [])
        self.assertEqual(lugar.lee(self.ruta, {})["n"], 149)

    def test_a_file_held_for_a_moment_by_someone_else_is_tried_again(self):
        lugar.guarda(self.ruta, {"n": 1})
        de_verdad, veces = os.replace, []

        def ocupado(origen, destino):
            veces.append(1)
            if len(veces) < 4:
                raise PermissionError(13, "ocupado")
            de_verdad(origen, destino)
        with mock.patch.object(lugar.os, "replace", side_effect=ocupado):
            lugar.guarda(self.ruta, {"n": 2})
        self.assertEqual((len(veces), lugar.lee(self.ruta, {})), (4, {"n": 2}))

    def test_what_could_not_be_read_is_never_written_over(self):
        lugar.guarda(self.ruta, {"citas": [1, 2, 3]})
        with mock.patch.object(Path, "read_text", side_effect=PermissionError(13, "ocupado")):
            visto = lugar.lee(self.ruta, {})
        self.assertEqual(visto, {})
        with self.assertRaises(PermissionError):
            lugar.guarda(self.ruta, {**visto, "nueva": 4})
        self.assertEqual(lugar.lee(self.ruta, {}), {"citas": [1, 2, 3]}, "lo que habia sigue ahi")
        lugar.guarda(self.ruta, {"citas": [1, 2, 3, 4]})
        self.assertEqual(lugar.lee(self.ruta, {}), {"citas": [1, 2, 3, 4]}, "y despues se guarda con normalidad")


class NubeTests(unittest.TestCase):
    """OneDrive: donde estan de verdad las carpetas, buscar en todo y los archivos que no se han bajado."""

    def setUp(self):
        self.fuera = Path(tempfile.mkdtemp(prefix="liv-nube-")).resolve()
        self.addCleanup(__import__("shutil").rmtree, self.fuera, True)
        self.casa = self.fuera / "casa"
        self.nube = self.casa / "OneDrive - Estudio"
        (self.nube / "Proyectos/Hospital/03 Planos").mkdir(parents=True)
        self.plano = self.nube / "Proyectos/Hospital/03 Planos/Planta 2 rejillas.txt"
        self.plano.write_text("VEX-03: 1200 m3/h", encoding="utf-8")
        for parche in (mock.patch.object(Path, "home", return_value=self.casa),
                       mock.patch.dict(os.environ), mock.patch.object(pc, "_segun_windows", return_value=None)):
            parche.start()
            self.addCleanup(parche.stop)
        for nombre in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer"):
            os.environ.pop(nombre, None)

    def test_a_search_with_no_folder_looks_in_all_of_onedrive(self):
        (self.casa / "Documents").mkdir()
        self.assertIn(str(self.plano), archivos.buscar("rejillas planta"))
        self.assertIn(str(self.plano), archivos.buscar("rejillas", "onedrive"))
        self.assertIn(str(self.plano), archivos.buscar("rejillas", "OneDrive - Estudio"))
        self.assertIn("No hay nada", archivos.buscar("rejillas", "documentos"))

    def test_documents_inside_onedrive_are_found_and_only_once(self):
        documentos = self.nube / "Documentos"
        documentos.mkdir()
        (documentos / "memoria ventilacion.txt").write_text("x", encoding="utf-8")
        self.assertEqual(pc.carpeta("mis documentos").resolve(), documentos)
        self.assertEqual(archivos.buscar("memoria ventilacion").count("memoria ventilacion.txt"), 1)
        self.assertIn("Documentos", archivos.buscar("documentos"), "la carpeta en si tambien sale")

    def test_what_windows_says_wins_over_an_old_empty_folder(self):
        vieja, buena = self.casa / "Documents", self.nube / "Documentos"
        vieja.mkdir()
        buena.mkdir()
        self.assertEqual(pc.carpeta("documentos"), vieja, "sin Windows que lo diga, la de siempre")
        with mock.patch.object(pc, "_segun_windows", return_value=buena):
            self.assertEqual(pc.carpeta("documentos"), buena)
        otra = self.fuera / "Otro disco"
        otra.mkdir()
        with mock.patch.object(pc, "_segun_windows", return_value=otra):
            self.assertEqual(pc.carpeta("documentos"), vieja, "fuera de su carpeta de usuario no se entra")

    def test_personal_and_work_onedrive_are_both_there_and_none_twice(self):
        personal = self.casa / "OneDrive"
        personal.mkdir()
        os.environ["OneDrive"] = os.environ["OneDriveCommercial"] = str(self.nube)
        self.assertEqual(pc.nubes(), [self.nube, personal])
        self.assertEqual(pc.carpeta("onedrive"), self.nube, "la que Windows da por principal")
        self.assertEqual(archivos.raices("mi OneDrive"), [self.nube, personal])

    def test_a_onedrive_on_another_disk_stays_outside_and_it_says_so(self):
        lejos = self.fuera / "D" / "OneDrive"
        (lejos / "Proyectos").mkdir(parents=True)
        os.environ["OneDrive"] = str(lejos)
        self.assertEqual(pc.nubes(), [self.nube])
        self.assertEqual(pc.nube_fuera(), lejos)
        with self.assertRaises(Fallo) as mal:
            archivos._dentro(lejos / "Proyectos")
        self.assertEqual(mal.exception.code, "RUTA_FUERA")
        self.assertIn("OneDrive está fuera", str(mal.exception))
        with self.assertRaises(Fallo) as mal:
            archivos._dentro(self.fuera / "otra")
        self.assertNotIn("OneDrive", str(mal.exception))

    def test_a_search_that_ran_out_of_time_does_not_say_there_is_nothing(self):
        dicho = archivos.buscar("no existe esto", segundos=-1)
        self.assertIn("no me ha dado tiempo", dicho)
        self.assertNotIn("No hay nada", dicho)

    def test_a_file_only_in_the_cloud_is_marked_and_read_once_it_comes_down(self):
        with mock.patch.object(pc, "sin_bajar", return_value=True):
            self.assertIn("solo en la nube", archivos.buscar("rejillas"))
            self.assertIn("1200 m3/h", archivos.leer(str(self.plano)))
        self.assertNotIn("solo en la nube", archivos.buscar("rejillas"))

    def test_if_onedrive_does_not_bring_it_she_says_why(self):
        with mock.patch.object(pc, "sin_bajar", return_value=True), \
                mock.patch.object(Path, "open", side_effect=OSError(22, "el proveedor de nube no se ejecuta")):
            with self.assertRaises(Fallo) as mal:
                archivos.leer(str(self.plano))
        self.assertEqual(mal.exception.code, "NUBE_FALLO")
        self.assertIn("OneDrive esté abierto", str(mal.exception))

    def test_a_huge_file_in_the_cloud_is_not_waited_for(self):
        with mock.patch.object(pc, "sin_bajar", return_value=True), mock.patch.object(archivos, "BAJA", -1):
            with self.assertRaises(Fallo) as mal:
                archivos.mirar(str(self.plano))
        self.assertEqual(mal.exception.code, "NUBE_GRANDE")

    @unittest.skipUnless(pc.WINDOWS, "las marcas de archivo son de Windows")
    def test_windows_marks_are_read_for_real(self):
        self.assertFalse(pc.sin_bajar(self.plano))
        ctypes = __import__("ctypes")
        self.assertTrue(ctypes.windll.kernel32.SetFileAttributesW(str(self.plano), 0x1000))
        self.assertTrue(pc.sin_bajar(self.plano))
        self.assertIn("1200 m3/h", archivos.leer(str(self.plano)))


@unittest.skipUnless(pc.WINDOWS, "el registro es de Windows")
class CarpetasDeWindowsTests(unittest.TestCase):
    def test_windows_says_where_the_usual_folders_are(self):
        for clave in pc._APUNTADAS:
            sitio = pc._segun_windows(clave)
            if clave in ("escritorio", "documentos"):
                self.assertIsNotNone(sitio, clave)
            if sitio is not None:
                self.assertTrue(sitio.is_absolute(), f"{clave}: {sitio}")
                self.assertNotIn("%", str(sitio))


class ArchivosTests(unittest.TestCase):
    def setUp(self):
        self.casa = Path(tempfile.mkdtemp(prefix="liv-casa-")).resolve()
        self.addCleanup(__import__("shutil").rmtree, self.casa, True)
        for sub in ("Desktop", "Documents/Obras/Torre Norte", "Downloads", "AppData/Roaming", ".ssh"):
            (self.casa / sub).mkdir(parents=True)
        (self.casa / "Documents/Obras/Torre Norte/Acta reunión VEX-03.txt").write_text(
            "Se acuerda revisar el caudal.", encoding="utf-8")
        (self.casa / "Downloads/presupuesto torre.csv").write_text("a;b\n1;2\n", encoding="utf-8")
        (self.casa / "AppData/Roaming/acta secreta.txt").write_text("no", encoding="utf-8")
        (self.casa / ".ssh/id_rsa").write_text("CLAVE PRIVADA", encoding="utf-8")
        parche = mock.patch.object(Path, "home", return_value=self.casa)
        parche.start()
        self.addCleanup(parche.stop)

    def test_it_finds_by_words_without_accents_in_the_usual_folders(self):
        hallado = archivos.buscar("acta reunion")
        self.assertIn("Acta reunión VEX-03.txt", hallado)
        self.assertNotIn("secreta", hallado, "buscó dentro de los datos de los programas")

    def test_every_word_has_to_be_there(self):
        self.assertIn("presupuesto torre.csv", archivos.buscar("torre presupuesto"))
        self.assertIn("No hay nada", archivos.buscar("torre inexistente"))

    def test_a_named_folder_narrows_the_search(self):
        self.assertIn("No hay nada", archivos.buscar("acta", "descargas"))
        with self.assertRaises(Fallo) as mal:
            archivos.buscar("acta", "carpeta que no existe")
        self.assertEqual(mal.exception.code, "CARPETA_NADA")

    def test_it_reads_text_inside_the_home_folder(self):
        ruta = self.casa / "Documents/Obras/Torre Norte/Acta reunión VEX-03.txt"
        self.assertEqual(archivos.leer(str(ruta)), "Se acuerda revisar el caudal.")

    def test_it_never_reads_outside_the_home_folder(self):
        fuera = Path(tempfile.mkdtemp(prefix="liv-fuera-"))
        self.addCleanup(__import__("shutil").rmtree, fuera, True)
        (fuera / "a.txt").write_text("x", encoding="utf-8")
        for ruta in (fuera / "a.txt", self.casa / ".." / fuera.name / "a.txt"):
            with self.assertRaises(Fallo) as mal:
                archivos.leer(str(ruta))
            self.assertEqual(mal.exception.code, "RUTA_FUERA", ruta)

    def test_it_never_reads_where_keys_live(self):
        for ruta in (self.casa / ".ssh/id_rsa", self.casa / "AppData/Roaming/acta secreta.txt"):
            with self.assertRaises(Fallo) as mal:
                archivos.leer(str(ruta))
            self.assertEqual(mal.exception.code, "RUTA_VETADA", ruta)

    def test_a_link_pointing_outside_does_not_get_around_it(self):
        fuera = Path(tempfile.mkdtemp(prefix="liv-fuera-"))
        self.addCleanup(__import__("shutil").rmtree, fuera, True)
        (fuera / "secreto.txt").write_text("x", encoding="utf-8")
        enlace = self.casa / "Desktop/atajo.txt"
        try:
            os.symlink(fuera / "secreto.txt", enlace)
        except (OSError, NotImplementedError):
            self.skipTest("aquí no se pueden crear enlaces")
        with self.assertRaises(Fallo) as mal:
            archivos.leer(str(enlace))
        self.assertEqual(mal.exception.code, "RUTA_FUERA")

    def test_it_reads_a_word_document_without_word(self):
        ruta = self.casa / "Documents/informe.docx"
        with zipfile.ZipFile(ruta, "w") as paquete:
            paquete.writestr("word/document.xml",
                             '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                             "<w:body><w:p><w:r><w:t>Caudal &amp; presión</w:t></w:r></w:p>"
                             "<w:p><w:r><w:t>300 Pa</w:t></w:r></w:p></w:body></w:document>")
        self.assertEqual(archivos.leer(str(ruta)), "Caudal & presión\n300 Pa")

    def test_what_it_cannot_read_it_says(self):
        (self.casa / "Documents/plano.dwg").write_bytes(b"\x00\x01binario")
        (self.casa / "Documents/raro").write_bytes(b"\x00\x01\x02")
        for nombre, codigo in (("plano.dwg", "LEER_TIPO"), ("raro", "LEER_TIPO"),
                               ("no-esta.txt", "LEER_NADA")):
            with self.assertRaises(Fallo) as mal:
                archivos.leer(str(self.casa / "Documents" / nombre))
            self.assertEqual(mal.exception.code, codigo, nombre)

    def test_a_huge_file_is_cut_and_says_so(self):
        ruta = self.casa / "Documents/largo.txt"
        ruta.write_text("a" * (archivos.TOPE + 500), encoding="utf-8")
        leido = archivos.leer(str(ruta))
        self.assertIn("cortado", leido)
        self.assertLess(len(leido), archivos.TOPE + 200)

    def test_writing_never_overwrites_and_never_leaves_its_folder(self):
        uno = archivos.escribir("notas", "primera")
        dos = archivos.escribir("notas", "segunda")
        tres = archivos.escribir("..\\..\\fuera/malo.txt", "x")
        carpeta = self.casa / "Documents" / "LIV"
        self.assertEqual((carpeta / "notas.txt").read_text(encoding="utf-8"), "primera")
        self.assertEqual((carpeta / "notas-2.txt").read_text(encoding="utf-8"), "segunda")
        self.assertIn("notas.txt", uno)
        self.assertIn("notas-2.txt", dos)
        self.assertEqual(sorted(p.name for p in carpeta.iterdir()),
                         ["fuera malo.txt", "notas-2.txt", "notas.txt"], tres)


class MemoriaTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def test_it_remembers_across_openings_and_not_twice(self):
        self.assertEqual(memoria.recuerda("Se llama Alberto."), "Apuntado.")
        self.assertEqual(memoria.recuerda("  se llama   ALBERTO. "), "Eso ya lo tenia apuntado.")
        self.assertEqual([d["texto"] for d in memoria.todo()], ["Se llama Alberto."])
        self.assertIn("- Se llama Alberto.", memoria.para_el_modelo())

    def test_forgetting_says_what_it_removed(self):
        memoria.recuerda("Se llama Alberto.")
        memoria.recuerda("Le gusta el café solo.")
        self.assertEqual(memoria.olvida("cafe"), "Olvidado: Le gusta el café solo.")
        self.assertEqual(memoria.olvida("perro"), "No tenia nada apuntado sobre eso.")
        self.assertEqual(len(memoria.todo()), 1)

    def test_a_broken_file_does_not_stop_liv(self):
        from nucleo import lugar
        lugar.MEMORIA.parent.mkdir(parents=True, exist_ok=True)
        lugar.MEMORIA.write_text("{esto no es json", encoding="utf-8")
        self.assertEqual(memoria.todo(), [])
        self.assertEqual(memoria.recuerda("Dato nuevo."), "Apuntado.")


class AvisosTests(unittest.TestCase):
    AHORA = dt.datetime(2026, 12, 24, 16, 0)

    def setUp(self):
        casa_de_prueba(self)

    def test_minutes_from_now(self):
        avisos.pon("sacar la pizza", en_minutos=10, ahora=self.AHORA)
        antes = (self.AHORA + dt.timedelta(minutes=9)).timestamp()
        despues = (self.AHORA + dt.timedelta(minutes=10, seconds=1)).timestamp()
        self.assertEqual(avisos.vencidos(antes), [])
        self.assertEqual(avisos.vencidos(despues), [{"texto": "sacar la pizza", "tarde": ""}])

    def test_an_alert_is_given_once(self):
        avisos.pon("una vez", en_minutos=1, ahora=self.AHORA)
        tarde = (self.AHORA + dt.timedelta(minutes=2)).timestamp()
        self.assertEqual(len(avisos.vencidos(tarde)), 1)
        self.assertEqual(avisos.vencidos(tarde), [], "lo dio dos veces")

    def test_an_hour_that_already_passed_today_means_tomorrow(self):
        dicho = avisos.pon("llamar", a_las="09:30", ahora=self.AHORA)
        self.assertIn("09:30", dicho)
        hoy = dt.datetime(2026, 12, 24, 23, 59).timestamp()
        manana = dt.datetime(2026, 12, 25, 9, 31).timestamp()
        self.assertEqual(avisos.vencidos(hoy), [])
        self.assertEqual(len(avisos.vencidos(manana)), 1)

    def test_a_named_day_is_respected_and_the_past_is_refused(self):
        avisos.pon("entrega", a_las="08:00", dia="2026-12-31", ahora=self.AHORA)
        self.assertEqual(avisos.vencidos(dt.datetime(2026, 12, 30, 12).timestamp()), [])
        with self.assertRaises(Fallo) as mal:
            avisos.pon("ayer", a_las="08:00", dia="2026-12-01", ahora=self.AHORA)
        self.assertEqual(mal.exception.code, "AVISO_CUANDO")

    def test_without_a_when_it_is_refused(self):
        for kw in ({}, {"a_las": "las cinco"}, {"en_minutos": "pronto"}, {"en_minutos": -3}):
            with self.assertRaises(Fallo, msg=kw) as mal:
                avisos.pon("algo", ahora=self.AHORA, **kw)
            self.assertEqual(mal.exception.code, "AVISO_CUANDO", kw)

    def test_one_that_fired_while_liv_was_closed_says_when_it_was_for(self):
        avisos.pon("reunión", en_minutos=5, ahora=self.AHORA)
        mucho = (self.AHORA + dt.timedelta(hours=3)).timestamp()
        tocan = avisos.vencidos(mucho)
        self.assertEqual(tocan[0]["texto"], "reunión")
        self.assertIn("16:05", tocan[0]["tarde"])

    def test_listing_and_removing_by_number(self):
        avisos.pon("uno", en_minutos=5, ahora=self.AHORA)
        avisos.pon("dos", en_minutos=9, ahora=self.AHORA)
        self.assertRegex(avisos.lista(), r"1\. uno — .*\n2\. dos — ")
        self.assertEqual(avisos.quita(1), "Aviso quitado.")
        self.assertNotIn("uno", avisos.lista())
        with self.assertRaises(Fallo):
            avisos.quita(1)
        # Un número nuevo no reutiliza el de uno que sigue puesto.
        self.assertIn("Aviso 3", avisos.pon("tres", en_minutos=1, ahora=self.AHORA))


if __name__ == "__main__":
    unittest.main()
