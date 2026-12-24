"""Cerrar los motores que quedaron abiertos de otras veces, y solo esos."""
import subprocess
import sys
import time
import unittest

from nucleo import limpia, pc

DUERME = "import time; time.sleep(120)"


class HuerfanosTests(unittest.TestCase):
    def lanza(self, *marcas):
        proceso = subprocess.Popen([sys.executable, "-c", DUERME, *marcas])
        self.addCleanup(proceso.kill)
        return proceso

    def muerto(self, proceso, espera=8.0):
        limite = time.monotonic() + espera
        while time.monotonic() < limite:
            if proceso.poll() is not None:
                return True
            time.sleep(0.1)
        return False

    @unittest.skipUnless(pc.WINDOWS, "los procesos se buscan con PowerShell")
    def test_it_closes_engines_left_from_before_and_nothing_else(self):
        voz = self.lanza(r"C:\x\GELA\ALPHA\voz\Scripts", "speak.py")
        oido = self.lanza(r"C:\x\GELA\ALPHA\voz\Scripts", "audio.py", "--vivo")
        sin_carpeta = self.lanza(r"D:\ALPHA-main\sentidos\speak.py")   # el hijo del lanzador
        otro_python = self.lanza("mi-programa.py")
        mismo_nombre = self.lanza(r"C:\otra\carpeta", "speak.py")       # un speak.py que no es de ALPHA
        time.sleep(1.0)
        self.assertEqual(limpia.huerfanos(), 3, f"PowerShell contestó: {limpia.ULTIMO}")
        self.assertTrue(self.muerto(sin_carpeta), "dejó vivo el motor que no nombra la carpeta de voz")
        self.assertTrue(self.muerto(voz), "dejó vivo un motor de voz viejo")
        self.assertTrue(self.muerto(oido), "dejó vivo un oído viejo")
        self.assertIsNone(otro_python.poll(), "cerró un Python que no era de ALPHA")
        self.assertIsNone(mismo_nombre.poll(), "cerró un speak.py que no era de ALPHA")
        self.assertEqual(limpia.huerfanos(), 0)

    def test_outside_windows_it_does_nothing(self):
        if pc.WINDOWS:
            self.skipTest("esta regla es para cuando no es Windows")
        self.assertEqual(limpia.huerfanos(), 0)

    def test_without_an_nvidia_card_it_says_none(self):
        import unittest.mock as mock
        with mock.patch.object(subprocess, "run", side_effect=OSError("no existe")):
            self.assertIsNone(limpia.grafica())

    def test_it_reads_what_the_card_reports(self):
        import unittest.mock as mock
        from types import SimpleNamespace
        with mock.patch.object(subprocess, "run", return_value=SimpleNamespace(stdout=b"3120, 12288\r\n")):
            self.assertEqual(limpia.grafica(), {"usada": 3120, "total": 12288, "libre": 9168})


if __name__ == "__main__":
    unittest.main()
