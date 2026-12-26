"""Los paneles de la ventana: lo que miden del equipo y lo que apuntan.

Lo que se vigila: que una lectura que falla no tumba a las demas ni a una orden;
que lo que se abre con un clic sale de la lista de este PC y no de la ventana; que
los titulos de las ventanas solo se ensenan si la persona quiere; y, en Windows de
verdad, que las llamadas al sistema contestan cosas con sentido.
"""
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from nucleo import avisos, herramientas, lugar, pc, tablero
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba


class Caso(unittest.TestCase):
    def setUp(self):
        self.casa = casa_de_prueba(self)
        vivo = mock.patch.object(tablero, "VIVO", tablero._Vivo())
        vivo.start()
        self.addCleanup(vivo.stop)


class SistemaTests(Caso):
    def test_the_processor_is_what_was_used_between_two_readings(self):
        with mock.patch.object(tablero, "_reloj_cpu", side_effect=[(1000, 4000), (1600, 5000), (1600, 5000)]):
            self.assertIsNone(tablero.procesador(), "con una sola lectura no hay nada que comparar")
            self.assertEqual(tablero.procesador(), 40.0)          # de 1000 nuevos, 600 parado
            self.assertIsNone(tablero.procesador(), "si el reloj no avanza no se inventa un numero")

    def test_the_network_is_a_rate_and_a_counter_that_restarts_is_not_a_download(self):
        with mock.patch.object(tablero, "_bytes_red", side_effect=[(1000, 500), (201000, 20500), (50, 10)]), \
                mock.patch.object(tablero.time, "monotonic", side_effect=[10.0, 12.0, 14.0]):
            self.assertIsNone(tablero.red())
            self.assertEqual(tablero.red(), {"baja": 100000, "sube": 10000})
            self.assertIsNone(tablero.red(), "un contador que vuelve a cero no es una descarga negativa")

    def test_what_nvidia_smi_says_is_read_even_with_gaps(self):
        self.assertEqual(tablero.de_grafica("18, 2150, 12288, 52\n"),
                         {"uso": 18, "usada": 2.1, "total": 12.0, "grados": 52})
        self.assertEqual(tablero.de_grafica("[N/A], 2150, 12288, [N/A]"), {"usada": 2.1, "total": 12.0})
        for nada in ("", "No devices were found", "18, [N/A], 12288, 52", "a, b, c, d", None):
            self.assertIsNone(tablero.de_grafica(nada), nada)

    def test_a_reading_that_fails_does_not_take_the_others_down(self):
        def rota():
            raise OSError("sin permiso")
        with mock.patch.object(tablero, "LECTURAS", (("cpu", lambda: 12.5), ("mem", rota), ("grafica", lambda: None),
                                                     ("disco", lambda: {"letra": "C:", "libre": 300, "total": 900}))):
            self.assertEqual(tablero.sistema(), {"cpu": 12.5, "disco": {"letra": "C:", "libre": 300, "total": 900}})

    def test_this_machine_can_really_be_measured(self):
        # En el sistema de verdad, sea Windows o Linux: son las llamadas que usara la ventana.
        tablero.sistema()
        time.sleep(0.3)
        ahora = tablero.sistema()
        self.assertIn("cpu", ahora)
        self.assertTrue(0 <= ahora["cpu"] <= 100, ahora)
        self.assertTrue(0 < ahora["mem"]["usada"] <= ahora["mem"]["total"], ahora)
        self.assertTrue(0 <= ahora["disco"]["libre"] <= ahora["disco"]["total"], ahora)
        if "red" in ahora:
            self.assertTrue(ahora["red"]["baja"] >= 0 and ahora["red"]["sube"] >= 0, ahora)

    def test_the_graphics_card_is_measured_by_a_thread_that_lets_go(self):
        llamadas = []

        def corre(orden, segundos):
            llamadas.append(orden)
            return "31, 4096, 12288, 60\n"
        with mock.patch.object(tablero.shutil, "which", return_value="nvidia-smi"), \
                mock.patch.object(tablero.maquina, "_corre", corre), \
                mock.patch.object(tablero, "CADA_GRAFICA", 0.02), mock.patch.object(tablero, "SUELTA", 0.15):
            self.assertIsNone(tablero.grafica(), "la primera vez aun no ha medido")
            for _ in range(100):
                if tablero.grafica():
                    break
                time.sleep(0.01)
            self.assertEqual(tablero.grafica(), {"uso": 31, "usada": 4.0, "total": 12.0, "grados": 60})
            self.assertEqual(llamadas[0], tablero.PIDE_GRAFICA)
            hilo = tablero.VIVO.hilo
            hilo.join(2)                                  # nadie vuelve a preguntar: deja de medir
            self.assertFalse(hilo.is_alive())
            self.assertIsNone(tablero.VIVO.hilo)

    def test_without_nvidia_smi_nothing_is_run(self):
        with mock.patch.object(tablero.shutil, "which", return_value=None), \
                mock.patch.object(tablero.maquina, "_corre", side_effect=AssertionError("no debia llamarse")):
            self.assertIsNone(tablero.grafica())
            self.assertIsNone(tablero.grafica())
            self.assertTrue(tablero.VIVO.sin_grafica)

    def test_a_card_that_never_answers_is_given_up_on(self):
        with mock.patch.object(tablero.shutil, "which", return_value="nvidia-smi"), \
                mock.patch.object(tablero.maquina, "_corre", return_value=""), \
                mock.patch.object(tablero, "CADA_GRAFICA", 0.01):
            tablero.grafica()
            tablero.VIVO.hilo.join(2)
            self.assertTrue(tablero.VIVO.sin_grafica)
            self.assertIsNone(tablero.grafica())
            self.assertIsNone(tablero.VIVO.hilo, "no se vuelve a intentar en toda la sesion")


@unittest.skipUnless(sys.platform == "win32", "las llamadas a Windows solo existen en Windows")
class EnWindowsTests(Caso):
    def test_the_network_card_table_has_the_size_windows_says(self):
        import ctypes
        self.assertEqual(ctypes.sizeof(tablero._Tarjeta), tablero.TARJETA_MIDE)
        self.assertEqual(tablero._Tarjeta.entra.offset, 1208)
        self.assertEqual(tablero._Tarjeta.sale.offset, 1280)

    def test_windows_answers_every_call(self):
        parado, total = tablero._reloj_cpu()
        self.assertTrue(0 < parado <= total)
        red = tablero._red_windows()                      # puede no haber tarjeta fisica: entonces None
        if red is not None:
            self.assertTrue(red[0] >= 0 and red[1] >= 0, red)
        titulos = tablero._titulos()
        self.assertIsInstance(titulos, list)
        self.assertTrue(all(isinstance(t, str) and t for t in titulos), titulos)
        visto = tablero.ventanas()
        self.assertTrue(visto["ver"])
        self.assertEqual(visto["cuantas"] > 0, bool(visto["delante"]))


class VentanasTests(Caso):
    def test_elsewhere_there_is_no_panel(self):
        with mock.patch.object(tablero, "WINDOWS", False):
            self.assertIsNone(tablero.ventanas())

    def test_the_window_in_front_comes_first_and_liv_is_not_counted(self):
        titulos = ["LIV", "Planta2.rvt  -  Revit", "Program Manager", "", "Excel", "LIV - Microsoft Edge"] + [
            f"Ventana {n}" for n in range(20)]
        with mock.patch.object(tablero, "WINDOWS", True), mock.patch.object(tablero, "_titulos", return_value=titulos):
            visto = tablero.ventanas()
        self.assertEqual(visto["delante"], "Planta2.rvt - Revit")
        self.assertEqual(visto["otras"][0], "Excel")
        self.assertEqual(len(visto["otras"]), tablero.TOPE_VENTANAS)
        self.assertEqual(visto["cuantas"], 22)

    def test_a_very_long_title_is_cut(self):
        with mock.patch.object(tablero, "WINDOWS", True), mock.patch.object(tablero, "_titulos", return_value=["x" * 400]):
            self.assertEqual(len(tablero.ventanas()["delante"]), tablero.TOPE_TITULO)

    def test_hidden_means_the_titles_are_not_even_read(self):
        with mock.patch.object(tablero, "WINDOWS", True), \
                mock.patch.object(tablero, "_titulos", side_effect=AssertionError("no debia mirarlas")):
            self.assertFalse(tablero.ver_ventanas(False))
            self.assertEqual(tablero.ventanas(), {"ver": False})
            self.assertFalse(lugar.ajustes()["ver_ventanas"], "y se recuerda al volver a abrir")
        with mock.patch.object(tablero, "WINDOWS", True), mock.patch.object(tablero, "_titulos", return_value=["Bloc de notas"]):
            self.assertTrue(tablero.ver_ventanas(True))
            self.assertEqual(tablero.ventanas()["delante"], "Bloc de notas")


class AccesosTests(Caso):
    def setUp(self):
        super().setUp()
        self.carpetas = {}
        for nombre in ("descargas", "documentos", "escritorio"):
            self.carpetas[nombre] = self.casa / nombre
            self.carpetas[nombre].mkdir()
        parche = mock.patch.object(pc, "carpeta", lambda n: self.carpetas.get(n))
        parche.start()
        self.addCleanup(parche.stop)

    def test_a_new_pc_shows_the_usual_folders(self):
        self.assertEqual(tablero.accesos(), [{"nombre": "Descargas", "clase": "carpeta"},
                                             {"nombre": "Documentos", "clase": "carpeta"},
                                             {"nombre": "Escritorio", "clase": "carpeta"}])

    def test_what_is_opened_most_goes_first_and_the_list_has_a_limit(self):
        for _ in range(3):
            tablero.anota("programa", "Revit 2026", r"C:\ProgramData\Menu\Revit 2026.lnk")
        tablero.anota("pagina", "https://www.youtube.com/", "https://www.youtube.com/")
        tablero.anota("pagina", "https://www.youtube.com/", "https://www.youtube.com/")
        tablero.anota("ruta", "Proyectos", str(self.casa / "descargas"))
        nombres = [a["nombre"] for a in tablero.accesos()]
        self.assertEqual(nombres[:3], ["Revit 2026", "youtube.com", "descargas"])
        self.assertNotIn("Descargas", nombres, "la carpeta que ya esta no se repite con otro nombre")
        self.assertEqual(len(nombres), 5)
        for n in range(60):
            tablero.anota("programa", f"Programa {n}", f"C:\\menu\\p{n}.lnk")
        self.assertEqual(len(tablero.accesos()), tablero.TOPE_ACCESOS)
        self.assertLessEqual(len(lugar.lee(lugar.TABLERO, {})["accesos"]), tablero.GUARDA_ACCESOS)

    def test_a_click_opens_what_this_pc_has_listed_and_nothing_else(self):
        tablero.anota("programa", "Revit 2026", r"C:\menu\Revit 2026.lnk")
        abiertos = []
        with mock.patch.object(pc, "abrir", lambda que, al_abrir=None: abiertos.append(que) or "Abierto."):
            self.assertEqual(tablero.abre("acceso", 0, "Revit 2026"), "Abierto.")
            tablero.abre("acceso", 7, "Descargas")           # la lista cambio de orden: manda el nombre
            for mal in (("acceso", 0, "format C:"), ("acceso", "x", ""), ("archivo", 0, "notas.txt"),
                        ("orden", 0, "Revit 2026"), ("", None, "")):
                with self.assertRaises(Fallo, msg=mal):
                    tablero.abre(*mal)
        self.assertEqual(abiertos, ["Revit 2026", str(self.carpetas["descargas"])])

    def test_the_last_files_are_kept_newest_first_and_without_repeats(self):
        uno, dos = self.casa / "notas.txt", self.casa / "Informe.docx"
        tablero.anota_archivo(uno, "escrito")
        tablero.anota_archivo(dos, "leído")
        tablero.anota_archivo(str(uno).upper(), "leído")
        vistos = tablero.recientes()
        self.assertEqual([(a["nombre"].lower(), a["que"]) for a in vistos], [("notas.txt", "leído"), ("informe.docx", "leído")])
        self.assertAlmostEqual(vistos[0]["cuando"], time.time(), delta=5)
        for n in range(30):
            tablero.anota_archivo(self.casa / f"a{n}.txt", "escrito")
        self.assertEqual(len(tablero.recientes()), tablero.TOPE_RECIENTES)
        self.assertEqual(len(lugar.lee(lugar.TABLERO, {})["archivos"]), tablero.GUARDA_RECIENTES)

    def test_a_file_opened_by_its_path_counts_as_a_file_not_as_a_shortcut(self):
        plano = self.casa / "plano.pdf"
        plano.write_bytes(b"%PDF")
        tablero.anota("ruta", "plano.pdf", str(plano))
        self.assertEqual([a["nombre"] for a in tablero.recientes()], ["plano.pdf"])
        self.assertNotIn("plano.pdf", [a["nombre"] for a in tablero.accesos()])

    def test_a_windows_path_keeps_only_its_last_part(self):
        self.assertEqual(tablero._hoja(r"D:\Proyectos\Planta2\clima.rvt"), "clima.rvt")
        self.assertEqual(tablero._hoja("D:\\Proyectos\\"), "Proyectos")
        self.assertEqual(tablero._hoja("/home/ana/notas.txt"), "notas.txt")

    def test_a_panel_never_breaks_an_order(self):
        with mock.patch.object(lugar, "guarda", side_effect=OSError("disco lleno")):
            tablero.anota("programa", "Revit", "C:\\x.lnk")
            tablero.anota_archivo(self.casa / "a.txt", "escrito")
        lugar.TABLERO.write_text("esto no es JSON", encoding="utf-8")
        self.assertEqual(len(tablero.accesos()), 3)
        self.assertEqual(tablero.recientes(), [])
        lugar.TABLERO.write_text('{"accesos": [1, 2], "archivos": {"a": 1}}', encoding="utf-8")
        self.assertEqual(tablero.recientes(), [])
        self.assertEqual(set(tablero.vivo()), {"sistema", "pendientes", "accesos", "ventanas", "archivos", "tiempo",
                                               "encargos", "rutinas", "agenda", "correo", "tareas", "proyectos", "reuniones"})

    def test_the_tools_tell_the_panels_what_they_touched(self):
        (self.casa / "Documents").mkdir()
        with mock.patch.object(Path, "home", return_value=self.casa):
            nota = self.casa / "Documents" / "acta.txt"
            nota.write_text("Se acuerda revisar el caudal.", encoding="utf-8")
            manos = herramientas.por_nombre(herramientas.CATALOGO)
            self.assertIn("caudal", manos["leer_archivo"].hace({"ruta": str(nota)}))
            self.assertIn("Guardado", manos["escribir_archivo"].hace({"nombre": "lista", "contenido": "uno"}))
        self.assertEqual([(a["nombre"], a["que"]) for a in tablero.recientes()], [("lista.txt", "escrito"), ("acta.txt", "leído")])
        with mock.patch.object(pc, "_lanza"), mock.patch.object(pc, "destino", return_value=("programa", "Excel", "C:\\x.lnk")):
            self.assertEqual(manos["abrir"].hace({"que": "excel"}), "Abierto Excel.")
        self.assertEqual(tablero.accesos()[0], {"nombre": "Excel", "clase": "programa"})

    def test_what_fails_to_open_is_not_listed(self):
        with mock.patch.object(pc, "destino", return_value=("programa", "Excel", "C:\\x.lnk")), \
                mock.patch.object(pc, "_lanza", side_effect=Fallo("Windows no ha podido abrir Excel.", "ABRIR_FALLO", 502)):
            with self.assertRaises(Fallo):
                pc.abrir("excel", tablero.anota)
        self.assertNotIn("Excel", [a["nombre"] for a in tablero.accesos()])


class PendientesTests(Caso):
    def test_the_nearest_reminder_comes_first(self):
        avisos.pon("Enviar los planos", en_minutos=180)
        avisos.pon("Llamar al proveedor", en_minutos=20)
        vistos = avisos.proximos()
        self.assertEqual([a["texto"] for a in vistos], ["Llamar al proveedor", "Enviar los planos"])
        self.assertLess(vistos[0]["cuando"], vistos[1]["cuando"])
        self.assertIn("a las", vistos[0]["dicho"])
        self.assertEqual(tablero.vivo()["pendientes"], vistos)

    def test_many_callers_at_once_do_not_lose_a_note(self):
        hilos = [threading.Thread(target=tablero.anota, args=("programa", f"P{n}", f"C:\\p{n}.lnk")) for n in range(12)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()
        self.assertEqual(len(lugar.lee(lugar.TABLERO, {})["accesos"]), 12)


if __name__ == "__main__":
    unittest.main()
