"""Los paquetes de LIV: siempre en una carpeta nueva, probados antes de usarlos, y sin tocar los que están en uso."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from nucleo import lugar, paquetes, prepara
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba

VERSIONES = {"anthropic": "1.0", "pypdf": "5.0", "mcp": "2.0"}


def llena(sitio: Path, version: str = "", sin=()) -> None:
    """Paquetes de mentira, con la forma de los de verdad: lo justo para que carguen y digan su versión."""
    for nombre, suya in VERSIONES.items():
        if nombre in sin:
            continue
        dentro = sitio / nombre / "client" if nombre == "mcp" else sitio / nombre
        dentro.mkdir(parents=True, exist_ok=True)
        (sitio / nombre / "__init__.py").write_text("", encoding="utf-8")
        if nombre == "mcp":
            (dentro / "__init__.py").write_text("", encoding="utf-8")
            (dentro / "stdio.py").write_text("", encoding="utf-8")
        ficha = sitio / f"{nombre}-{version or suya}.dist-info"
        ficha.mkdir(exist_ok=True)
        (ficha / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {nombre}\nVersion: {version or suya}\n", encoding="utf-8")


class PaquetesTests(unittest.TestCase):
    def setUp(self):
        self.raiz = casa_de_prueba(self)
        self.camino = list(sys.path)
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), self.camino))
        self.vieja = lugar.PAQUETES
        self.pedidos = []

    def pip(self, llenando=llena):
        def finge(sitio, pedidos):
            self.pedidos.append((sitio, tuple(pedidos)))
            self.assertEqual([x for x in os.listdir(sitio)], [], "se instala en una carpeta que ya tenía algo")
            llenando(sitio)
        return mock.patch.object(paquetes, "en_carpeta", finge)

    def test_a_half_deleted_library_from_a_failed_install_is_repaired_at_startup(self):
        # Lo que dejó la 0.22.0 en un PC de verdad: «mcp» puesto y el paquete de Claude roto por debajo.
        llena(self.vieja, sin=("pypdf",))
        (self.vieja / "anthropic" / "__init__.py").write_text("import pydantic_core_que_ya_no_esta\n", encoding="utf-8")
        self.assertTrue(paquetes.hay("mcp"), "por fuera parece instalado")
        self.assertFalse(paquetes.listos(), "y no lo está: no carga")
        with self.pip(), mock.patch("builtins.print") as dicho:
            self.assertEqual(prepara.main(), 0)
        nueva = self.vieja.with_name(self.vieja.name + "-1")
        self.assertEqual(self.pedidos, [(nueva, ("anthropic", "pypdf>=5,<8", "mcp>=2,<3"))])
        self.assertEqual(paquetes.carpeta(), nueva)
        self.assertFalse(self.vieja.exists(), "la rota se quita")
        self.assertIn("Listo: anthropic 1.0", dicho.call_args_list[-1].args[0])
        with self.pip(), mock.patch.object(paquetes, "_prueba", side_effect=AssertionError("volvió a probar")):
            self.assertEqual(prepara.main(), 0)              # la segunda vez no instala ni prueba nada
        self.assertEqual(len(self.pedidos), 1)

    def test_installing_with_liv_open_does_not_touch_the_folder_in_use(self):
        llena(self.vieja, sin=("mcp",))
        antes = {str(p): p.stat().st_mtime_ns for p in self.vieja.rglob("*")}
        with self.pip():
            self.assertEqual(paquetes.instala()["mcp"], "2.0")
        self.assertEqual({str(p): p.stat().st_mtime_ns for p in self.vieja.rglob("*")}, antes)
        self.assertEqual(sys.path[0], str(paquetes.carpeta()), "la nueva va la primera")
        self.assertNotEqual(paquetes.carpeta(), self.vieja)

    def test_an_old_folder_that_works_is_kept_and_checked_only_once(self):
        llena(self.vieja)
        self.assertTrue(paquetes.listos())
        self.assertEqual(json.loads((self.vieja / paquetes.MARCA).read_text(encoding="utf-8"))["paquetes"], VERSIONES)
        with mock.patch.object(paquetes, "_prueba", side_effect=AssertionError("volvió a probar")):
            self.assertTrue(paquetes.listos())
        self.assertEqual(paquetes.carpeta(), self.vieja)

    def test_a_folder_that_does_not_load_is_never_used(self):
        def rota(sitio):
            llena(sitio)
            (sitio / "mcp" / "client" / "stdio.py").write_text("import nada_de_nada\n", encoding="utf-8")
        with self.pip(rota), self.assertRaises(Fallo) as fallo:
            paquetes.instala()
        self.assertIn("no carga", str(fallo.exception))
        self.assertEqual(paquetes._numeradas(), [], "se quita lo que no sirve")

    def test_a_folder_still_in_use_is_left_whole(self):
        llena(self.vieja)
        (self.vieja / "anthropic" / "nucleo.pyd").write_bytes(b"x")
        with self.pip():
            paquetes.instala()

        def windows(ruta, *a, **k):
            raise PermissionError(5, "Acceso denegado", str(ruta))
        with mock.patch.object(paquetes.os, "remove", windows):
            paquetes.limpia()
        self.assertTrue((self.vieja / "anthropic" / "__init__.py").is_file(), "borró media carpeta de otra LIV abierta")
        paquetes.limpia()                                    # cuando nadie la usa, sí
        self.assertFalse(self.vieja.exists())

    def test_an_install_going_on_in_another_window_is_not_swept_away(self):
        with self.pip():
            paquetes.instala()
        otra = self.vieja.with_name(self.vieja.name + "-7")
        otra.mkdir()
        paquetes.limpia()
        self.assertTrue(otra.is_dir())
        hace = time.time() - paquetes.ABANDONADA - 60
        os.utime(otra, (hace, hace))
        paquetes.limpia()
        self.assertFalse(otra.exists(), "la que quedó a medias hace horas sobra")

    def test_what_pip_says_is_told_in_plain_words_and_kept_whole_in_a_file(self):
        casos = {
            b"ERROR: Could not find a version that satisfies the requirement mcp (from versions: none)": "no hay internet",
            b"OSError: [Errno 28] No space left on device": "No queda sitio",
            b"PermissionError: [WinError 5] Acceso denegado: 'C:\\\\Users\\\\x\\\\a.pyd'": "antivirus",
            b"algo\nERROR: una cosa rara\n": "Ha fallado: ERROR: una cosa rara"}
        for crudo, frase in casos.items():
            hecho = mock.Mock(returncode=1, stderr=crudo)
            with mock.patch.object(paquetes.subprocess, "run", return_value=hecho) as corre, self.assertRaises(Fallo) as fallo:
                paquetes.en_carpeta(self.raiz / "x", ("mcp",))
            self.assertIn(frase, str(fallo.exception))
            self.assertNotIn("C:\\", str(fallo.exception), "una ruta entera no le dice nada a nadie")
            self.assertEqual((lugar.AGENTE / "paquetes.txt").read_bytes(), crudo.replace(b"\n", os.linesep.encode()))
            self.assertNotIn("--upgrade", corre.call_args.args[0], "con --upgrade, pip borra lo que hay")

    def test_without_internet_liv_still_opens_with_what_it_has(self):
        llena(self.vieja, sin=("mcp",))
        sin_red = mock.patch.object(paquetes, "en_carpeta", side_effect=Fallo("no hay internet", "INSTALA_FALLO", 502))
        # En esta máquina mcp puede estar en el propio Python: se mira solo la carpeta.
        real = paquetes._prueba
        solo = mock.patch.object(paquetes, "_prueba", lambda sitio, cuales: real(sitio, cuales)
                                 if "mcp" not in cuales or (sitio and (sitio / "mcp").is_dir()) else None)
        with sin_red, solo, mock.patch("builtins.print") as dicho:
            self.assertEqual(prepara.main(), 0)
            self.assertIn("todavia no podra conectar programas", dicho.call_args_list[-1].args[0])
            (self.vieja / "anthropic" / "__init__.py").write_text("import nada_de_nada\n", encoding="utf-8")
            self.assertEqual(prepara.main(), 1, "sin el de Claude no se puede abrir")
        self.assertEqual(paquetes._numeradas(), [])

    def test_a_package_that_needs_a_restart_says_so_instead_of_failing_oddly(self):
        with self.pip():
            paquetes.instala()
        with mock.patch.object(paquetes.importlib, "import_module", side_effect=ImportError("pydantic viejo")), \
                self.assertRaises(Fallo) as fallo:
            paquetes.asegura("mcp")
        self.assertEqual(fallo.exception.code, "REABRE")
        self.assertIn("vuelve a abrirla", str(fallo.exception))

    def test_a_connector_folder_is_swapped_whole_or_left_alone(self):
        destino = self.raiz / "blender"
        destino.mkdir()
        (destino / "viejo.txt").write_text("1", encoding="utf-8")

        def bien(sitio, pedidos):
            (sitio / "blender_mcp").mkdir()
        with mock.patch.object(paquetes, "en_carpeta", bien):
            paquetes.cambia(destino, ["x"], "blender_mcp")
        self.assertEqual(sorted(p.name for p in destino.iterdir()), ["blender_mcp"])
        with mock.patch.object(paquetes, "en_carpeta", lambda *a: None), self.assertRaises(Fallo):
            paquetes.cambia(destino, ["x"], "blender_mcp")
        self.assertEqual(sorted(p.name for p in destino.iterdir()), ["blender_mcp"], "se cargó el que funcionaba")
        self.assertEqual([p.name for p in self.raiz.glob("blender*")], ["blender"])

    def test_the_probe_really_loads_them_in_another_process(self):
        llena(self.vieja)
        self.assertEqual(paquetes._prueba(self.vieja, paquetes.HACEN_FALTA), VERSIONES)
        with mock.patch.object(paquetes.subprocess, "run", side_effect=subprocess.TimeoutExpired("x", 1)):
            self.assertIsNone(paquetes._prueba(self.vieja, paquetes.HACEN_FALTA))


if __name__ == "__main__":
    unittest.main()
