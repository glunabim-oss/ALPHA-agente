"""LIV se llamó ALPHA: lo que cambia de nombre y lo que se conserva para quien ya la tenía."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from nucleo import agente, habla, lugar, servidor
from sentidos import voice

RAIZ = Path(__file__).resolve().parents[1]


def pc(*carpetas) -> Path:
    """Un %LOCALAPPDATA% de mentira con las carpetas de GELA que se digan ya creadas."""
    base = Path(tempfile.mkdtemp(prefix="liv-casa-")).resolve()
    for nombre in carpetas:
        (base / "GELA" / nombre).mkdir(parents=True)
    return base


# Cada caso: lo que ya hay en el PC, y la carpeta que LIV usa.
CASOS = [((), "LIV"),                    # un PC donde nunca estuvo
         (("ALPHA",), "ALPHA"),          # la tenía cuando se llamaba ALPHA: se queda donde está
         (("LIV",), "LIV"),
         (("ALPHA", "LIV"), "LIV")]      # la nueva manda en cuanto existe


class DondeGuardaTests(unittest.TestCase):
    def test_a_new_pc_gets_the_new_folder_and_an_old_install_keeps_its_own(self):
        for hay, usa in CASOS:
            with self.subTest(hay=hay):
                base = pc(*hay)
                self.assertEqual(lugar.casa(base), base / "GELA" / usa)

    def test_the_ear_and_the_voice_look_in_the_same_folder_as_the_rest(self):
        # Si no coincidieran, LIV buscaría la voz instalada en una carpeta y sus datos en otra.
        for hay, usa in CASOS:
            with self.subTest(hay=hay):
                base = pc(*hay)
                self.assertEqual(voice.liv_home(base), lugar.casa(base))
                with mock.patch.dict(os.environ, {"LOCALAPPDATA": str(base)}):
                    self.assertEqual(voice.ear_folder("small"), base / "GELA" / usa / "whisper-small")
                    self.assertEqual(lugar.casa(), base / "GELA" / usa)

    def test_looking_never_creates_a_folder(self):
        # Mirar dónde va no puede dejar hecha la carpeta nueva: en el PC de quien viene de ALPHA
        # pasaría a mandar ella, vacía, y parecería que lo ha perdido todo.
        base = pc("ALPHA")
        lugar.casa(base), voice.liv_home(base)
        self.assertEqual(sorted(p.name for p in (base / "GELA").iterdir()), ["ALPHA"])

    def test_the_isolated_ear_engine_does_the_same_sum(self):
        # Corre aislado y no puede importar a los demás: lleva la cuenta escrita.
        motor = (RAIZ / "sentidos" / "audio.py").read_text(encoding="utf-8")
        self.assertIn('("ALPHA" if (store / "ALPHA").is_dir() and not (store / "LIV").is_dir() else "LIV")', motor)

    def test_only_one_script_knows_the_folder_and_the_installers_ask_it(self):
        sabe = (RAIZ / "instalar" / "casa.cmd").read_bytes().decode("ascii")
        self.assertIn(r'set "LIV_CASA=%LOCALAPPDATA%\GELA\LIV"', sabe)
        self.assertIn(r'if exist "%LOCALAPPDATA%\GELA\ALPHA\" set "LIV_CASA=%LOCALAPPDATA%\GELA\ALPHA"', sabe)
        for guion in list(RAIZ.glob("*.cmd")) + list((RAIZ / "instalar").glob("*.cmd")):
            if guion.name == "casa.cmd":
                continue
            texto = guion.read_bytes().decode("ascii")
            with self.subTest(guion=guion.name):
                self.assertNotIn("GELA\\", texto)           # ninguno la escribe por su cuenta
                if "%LIV_CASA%" in texto:
                    self.assertLess(texto.index("casa.cmd"), texto.index("%LIV_CASA%"))

    @unittest.skipUnless(sys.platform == "win32", "los .cmd solo corren en Windows")
    def test_the_installers_script_picks_the_same_folder_on_a_real_windows(self):
        for hay, usa in CASOS:
            with self.subTest(hay=hay):
                base = pc(*hay)
                guion = base / "prueba.cmd"
                guion.write_bytes(('@echo off\r\ncall "%s"\r\necho %%LIV_CASA%%\r\n'
                                   % (RAIZ / "instalar" / "casa.cmd")).encode("mbcs"))
                hecho = subprocess.run(["cmd", "/d", "/c", str(guion)], capture_output=True, text=True, timeout=30,
                                       env={**os.environ, "LOCALAPPDATA": str(base)})
                self.assertEqual(hecho.stdout.strip(), str(base / "GELA" / usa), hecho.stderr)
                self.assertEqual(sorted(p.name for p in (base / "GELA").iterdir()) if hay else [], sorted(hay))

    def test_what_she_writes_goes_to_a_folder_with_her_name(self):
        guia = (RAIZ / "LEEME.txt").read_bytes().decode("utf-8")
        self.assertIn("Documentos\\LIV", guia)
        self.assertIn("SI VIENES DE ALPHA", guia)
        self.assertTrue((RAIZ / "INICIAR_LIV.cmd").is_file() and (RAIZ / "liv.py").is_file())
        self.assertFalse((RAIZ / "INICIAR_ALPHA.cmd").exists() or (RAIZ / "alpha.py").exists())


class ComoSeDiceTests(unittest.TestCase):
    def test_she_is_told_her_name_how_to_write_it_and_what_she_was_called(self):
        self.assertTrue(agente.ERES.startswith("Eres Liv, "))
        self.assertIn("escríbelo siempre «Liv»", agente.ERES)
        self.assertIn("te llamabas ALPHA", agente.ERES)

    def test_a_voice_is_never_given_the_name_in_capitals(self):
        # «LIV» en mayúsculas es también el 54 en números romanos, y hay voces que lo deletrean.
        self.assertEqual(habla.limpia("Soy LIV. LIV, a tu lado."), "Soy Liv. Liv, a tu lado.")
        self.assertEqual(habla.nombra("OLIVA, LIVE y Liv se quedan como están"), "OLIVA, LIVE y Liv se quedan como están")

    def test_whatever_voice_speaks_gets_it_as_it_is_said(self):
        dichas = []
        with mock.patch.object(servidor.vozpro, "di", side_effect=lambda texto: dichas.append(texto) or b"audio"):
            self.assertEqual(servidor.Sentidos().di("Aquí LIV."), b"audio")
        self.assertEqual(dichas, ["Aquí Liv."])


if __name__ == "__main__":
    unittest.main()
