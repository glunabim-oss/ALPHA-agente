"""El servidor MCP de GELA, con un motor de mentira detrás.

El motor de verdad es privado y no está aquí: el que contesta es `puente_falso.cjs`, con la misma
forma y números inventados. Lo que se vigila es lo que pone LIV alrededor: que sin datos no se
calcula, que nada se supone a escondidas, que cada resultado lleva unidades, versión y avisos, y
que ningún informe se escribe encima de otro.
"""
import json
import os
import shutil
import tempfile
import time
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest import mock

from nucleo import enlaces, gela_mcp, llaves, pc, programas
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba

FALSO = Path(__file__).with_name("puente_falso.cjs")
TRAMO = {"diametro_mm": 110, "caudal_m3h": 90, "largo_m": 3, "rugosidad_mm": 0.09}
SOBRE = {"project_id", "module_id", "engine_version", "input_hash", "units", "result", "assumptions", "warnings",
         "status", "artifact_ids"}


@unittest.skipUnless(shutil.which("node"), "falta Node.js")
class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        self.casa = Path(tempfile.mkdtemp(prefix="liv-gela-")).resolve()
        self.addCleanup(shutil.rmtree, self.casa, True)
        self.gela = self.casa / "GELA"
        (self.gela / "gela-mc" / "engine").mkdir(parents=True)
        (self.gela / "gela-mc" / "liv").mkdir()
        shutil.copy(FALSO, self.gela / "gela-mc" / "liv" / "puente-liv.cjs")
        self.obra = self.casa / "Baño.glex"
        self.obra.write_text("{}", encoding="utf-8")
        entorno = {"LIV_GELA_NODO": shutil.which("node"), "LIV_GELA_CARPETA": str(self.gela),
                   "LIV_GELA_PUENTE": str(self.gela / "gela-mc" / "liv" / "puente-liv.cjs")}
        for parche in (mock.patch.object(Path, "home", return_value=self.casa),
                       mock.patch.object(pc, "carpeta", return_value=self.casa / "Documentos"),
                       mock.patch.object(gela_mcp, "_VERSION", [""]), mock.patch.dict(os.environ, entorno)):
            parche.start()
            self.addCleanup(parche.stop)

    def falla(self, codigo, hace, *args):
        with self.assertRaises(Fallo) as fallo:
            hace(*args)
        self.assertEqual(fallo.exception.code, codigo, str(fallo.exception))
        return str(fallo.exception)


class CalcularTests(Caso):
    def test_every_result_has_the_common_shape_with_units_version_and_what_was_assumed(self):
        dado = gela_mcp.calcula("tramo", TRAMO)
        self.assertEqual(set(dado), SOBRE)
        self.assertEqual((dado["module_id"], dado["engine_version"], dado["status"]), ("tramo", "9.9-prueba", "preview"))
        self.assertEqual((dado["units"]["airflow"], dado["units"]["pressure"]), ("m3/h", "Pa"))
        self.assertEqual(dado["result"]["velocidad_m_s"], 2.63066)
        self.assertEqual([s.split(":")[0] for s in dado["assumptions"]], ["Densidad del aire", "Viscosidad cinemática del aire"])
        recibido = dado["result"]["recibido"]
        self.assertEqual((recibido["op"], recibido["caudal_m3h"], recibido["densidad_kg_m3"]), ("tramo", 90, 1.204))

    def test_what_the_person_gives_is_not_listed_as_assumed(self):
        dado = gela_mcp.calcula("tramo", {**TRAMO, "densidad_kg_m3": 1.1, "viscosidad_m2_s": 1.6e-5})
        self.assertEqual(dado["assumptions"], [])
        self.assertEqual(dado["result"]["recibido"]["densidad_kg_m3"], 1.1)

    def test_the_same_question_leaves_the_same_fingerprint(self):
        uno, otro = gela_mcp.calcula("tramo", TRAMO), gela_mcp.calcula("tramo", dict(reversed(TRAMO.items())))
        self.assertEqual(uno["input_hash"], otro["input_hash"])
        self.assertNotEqual(uno["input_hash"], gela_mcp.calcula("tramo", {**TRAMO, "largo_m": 4})["input_hash"])

    def test_without_the_data_it_does_not_calculate_and_says_which(self):
        with mock.patch.object(gela_mcp, "_puente", side_effect=AssertionError("ha llamado al motor")):
            dicho = self.falla("GELA_DATOS", gela_mcp.calcula, "tramo", {"caudal_m3h": 90})
            for falta in ("largo_m", "rugosidad_mm", "la sección"):
                self.assertIn(falta, dicho)
            self.assertIn("un límite", self.falla("GELA_DATOS", gela_mcp.calcula, "dimensionar",
                                                  {"caudal_m3h": 900, "rugosidad_mm": 0.09}))
            self.assertIn("radio_ancho", self.falla("GELA_DATOS", gela_mcp.calcula, "Codo",
                                                    {"caudal_m3h": 90, "angulo": 90, "ancho_mm": 300, "alto_mm": 200}))
            self.assertIn("las dos temperaturas", self.falla("GELA_DATOS", gela_mcp.calcula, "proyecto",
                                                             {"archivo": str(self.obra), "interior_c": 20}))

    def test_data_that_makes_no_sense_is_refused(self):
        for cambia, dicho in (({"caudal_m3h": "90"}, "tiene que ser un número"), ({"caudal_m3h": True}, "tiene que ser un número"),
                              ({"caudal_m3h": float("nan")}, "tiene que ser un número"), ({"largo_m": -3}, "se sale de lo razonable"),
                              ({"ancho_mm": 300}, "no las dos cosas"), ({"inventado": 1}, "no es un dato de este módulo")):
            self.assertIn(dicho, self.falla("GELA_DATOS", gela_mcp.calcula, "tramo", {**TRAMO, **cambia}))
        self.falla("GELA_MODULO", gela_mcp.calcula, "cargas térmicas", {})

    def test_checking_says_the_same_without_calculating(self):
        dado = gela_mcp.valida(" TEE ", {"colector_mm": 200})
        self.assertEqual((dado["module_id"], dado["valid"], len(dado["missing"])), ("tee", False, 3))
        self.assertTrue(any("90 grados" in s for s in dado["assumptions_if_run"]))
        self.assertTrue(gela_mcp.valida("tramo", TRAMO)["valid"])
        self.assertFalse(gela_mcp.valida("proyecto", {"archivo": str(self.casa / "no-esta.glex")})["valid"])

    def test_estimates_warnings_and_no_solution_are_told_not_hidden(self):
        codo = gela_mcp.calcula("codo", {"caudal_m3h": 90, "angulo": 170, "diametro_mm": 110})
        self.assertIn("es una estimación", codo["warnings"][0])
        tee = {"colector_mm": 200, "ramal_mm": 110, "caudal_paso_m3h": 360, "caudal_ramal_m3h": 90}
        self.assertEqual(gela_mcp.calcula("tee", tee)["warnings"], ["un aviso"])
        nada = gela_mcp.calcula("dimensionar", {"caudal_m3h": 9000, "rugosidad_mm": 0.09, "velocidad_max_m_s": 1})
        self.assertEqual((nada["status"], nada["result"]["seccion"]), ("failed", None))

    def test_when_the_engine_breaks_it_is_said_and_no_number_is_given(self):
        self.falla("GELA_RARO", gela_mcp.calcula, "tramo", {**TRAMO, "caudal_m3h": 666})
        self.assertIn("no converge [RED]", self.falla("GELA_ERROR", gela_mcp.calcula, "tramo", {**TRAMO, "caudal_m3h": 667}))
        with mock.patch.dict(os.environ, {"LIV_GELA_NODO": str(self.casa / "no-hay-node")}):
            self.falla("GELA_NODO", gela_mcp.calcula, "tramo", TRAMO)
        with mock.patch.object(gela_mcp.subprocess, "run", side_effect=gela_mcp.subprocess.TimeoutExpired("node", 1)):
            self.falla("GELA_LENTO", gela_mcp.calcula, "tramo", TRAMO)
        self.assertLess(gela_mcp.PLAZO, 120, "LIV deja de esperar antes de que GELA se pare")


class ProyectoTests(Caso):
    def test_a_project_comes_back_short_with_its_hypotheses_and_its_grade(self):
        dado = gela_mcp.calcula("proyecto", {"archivo": str(self.obra), "interior_c": 20, "exterior_c": 5})
        self.assertEqual((dado["project_id"], dado["status"]), ("Baño", "preview"))
        self.assertEqual(dado["result"]["ventiladores"][0]["caudal_m3h"], 124.04)
        self.assertEqual((dado["result"]["elementos_total"], len(dado["result"]["elementos_que_mas_pierden"])), (60, 40))
        self.assertEqual(dado["result"]["elementos_que_mas_pierden"][0]["perdida_pa"], 59, "primero, lo que más pierde")
        self.assertEqual(dado["assumptions"], ["Toma: PRESSURE a 0 Pa (hipótesis de ensayo)"])
        self.assertEqual(dado["warnings"], ["Preliminar · datos de prueba"])
        self.assertEqual(dado["result"]["chimenea"], {"interior_c": 20, "exterior_c": 5})

    def test_a_project_that_does_not_close_is_a_failure_with_its_reason(self):
        self.obra.write_text("roto", encoding="utf-8")
        dado = gela_mcp.calcula("proyecto", {"archivo": str(self.obra)})
        self.assertEqual((dado["status"], dado["result"]["errores"][0]["codigo"]), ("failed", "END"))

    def test_only_a_gela_project_inside_the_persons_folder_can_be_opened(self):
        self.falla("GELA_ARCHIVO", gela_mcp.contexto, "")
        self.falla("GELA_ARCHIVO", gela_mcp.contexto, str(self.casa / "notas.txt"))
        self.falla("GELA_ARCHIVO", gela_mcp.contexto, str(self.casa / "otro.glex"))
        with self.assertRaises(Fallo):
            gela_mcp.contexto(str(self.casa.parent / "fuera.glex"))
        self.assertNotIn("elementos_que_mas_pierden", gela_mcp.contexto(str(self.obra))["result"])

    def test_a_report_never_overwrites_another(self):
        uno, dos = (gela_mcp.exporta(str(self.obra), "Comprobación") for _ in range(2))
        rutas = [Path(d["artifact_ids"][0]) for d in (uno, dos)]
        self.assertEqual([r.name for r in rutas], ["Baño - comprobacion.csv", "Baño - comprobacion (2).csv"])
        self.assertTrue(all(r.is_file() and r.parent == self.casa / "Documentos" / "LIV" / "GELA" for r in rutas))
        self.falla("GELA_INFORME", gela_mcp.exporta, str(self.obra), "factura")

    def test_previewing_writes_nothing(self):
        gela_mcp.informe(str(self.obra))
        self.assertFalse((self.casa / "Documentos").exists())

    def test_what_it_does_not_calculate_is_said_by_the_engine(self):
        dado = gela_mcp.modulos()
        self.assertEqual((dado["not_available"], dado["duct_series"]), (["cargas térmicas"], ["A", "B"]))
        self.assertEqual([m["id"] for m in dado["modules"]], list(gela_mcp.MODULOS))


@unittest.skipUnless(find_spec("mcp"), "falta el paquete mcp")
class DesdeLivTests(Caso):
    """El camino entero: la ventana elige la carpeta, LIV abre el servidor y le pregunta."""

    def fila(self):
        return next(f for f in programas.panel()["programas"] if f["id"] == "gela")

    def conecta(self):
        programas.desde_ventana({"programa": "gela", "hace": "carpeta", "carpeta": str(self.gela)})
        limite = time.monotonic() + 40
        while self.fila()["estado"] == "yendo" and time.monotonic() < limite:
            time.sleep(0.05)
        return self.fila()

    def test_an_engine_that_onedrive_has_not_brought_down_is_said_before_calculating(self):
        llaves.guarda("gela", carpeta=str(self.gela))
        self.assertNotIn("aviso", self.fila())
        motor = self.gela / "gela-mc" / "engine" / "index.js"
        motor.write_text("", encoding="utf-8")
        with mock.patch.object(pc, "sin_bajar", side_effect=lambda ruta: Path(ruta) == motor):
            self.assertIn("solo en la nube", self.fila()["aviso"])

    def test_choosing_the_folder_connects_and_the_version_shown_is_the_engines(self):
        fila = self.conecta()
        self.assertEqual((fila["estado"], fila["version"]), ("puesta", "9.9-prueba"), fila["dice"])
        dado = json.loads(programas.usa({"programa": "GELA", "herramienta": "gela.run_calculation",
                                         "datos": {"modulo": "tramo", "datos": TRAMO}}))
        self.assertEqual(dado["result"]["perdida_pa"], 3.15757)
        with self.assertRaises(Fallo) as fallo:
            programas.usa({"programa": "GELA", "herramienta": "gela.run_calculation", "datos": {"modulo": "tramo", "datos": {}}})
        self.assertIn("Falta: caudal_m3h", str(fallo.exception), "el motivo tiene que llegar hasta la persona")

    def test_a_folder_that_is_not_gela_or_has_no_bridge_is_said(self):
        with self.assertRaises(Fallo) as fallo:
            programas.desde_ventana({"programa": "gela", "hace": "carpeta", "carpeta": str(self.casa)})
        self.assertEqual(fallo.exception.code, "GELA_CARPETA")
        (self.gela / "gela-mc" / "liv" / "puente-liv.cjs").unlink()
        fila = self.conecta()
        self.assertEqual((fila["estado"], fila["falta"]), ("falta", "puente"))
        self.assertFalse(enlaces.ACTIVOS.abierto("gela"))


if __name__ == "__main__":
    unittest.main()
