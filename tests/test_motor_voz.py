"""El motor de voz de verdad (sentidos/speak.py), como proceso, con el modelo cambiado por uno de pega.

Lo que se vigila aqui es lo que el guion hace alrededor del modelo: preparar la
voz de referencia una sola vez, calentar en la tarjeta antes de decir que esta
listo, negarse a cargar si en la tarjeta no cabe, y contestar cada frase con su
numero y con lo que tardo.
"""

import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

GUION = Path(__file__).resolve().parents[1] / "sentidos" / "speak.py"

PEGAS = {
    "torch.py": '''
        import os
        class cuda:
            @staticmethod
            def is_available():
                return os.environ.get("PEGA_CUDA") == "1"
            @staticmethod
            def mem_get_info():
                return int(os.environ.get("PEGA_LIBRES", "9000")) * 2**20, 12288 * 2**20
    ''',
    "torchaudio.py": '''
        def save(path, wav, sr):
            with open(path, "wb") as f:
                f.write(b"RIFFpega")
    ''',
    "chatterbox/__init__.py": "",
    "chatterbox/mtl_tts.py": '''
        import json, os
        print("loaded PerthNet (Implicit) at step 250,000")      # la biblioteca de verdad escribe esto por la salida
        def apunta(dato):
            with open(os.environ["PEGA_REGISTRO"], "a", encoding="utf-8") as f:
                f.write(json.dumps(dato) + "\\n")
        class Audio:
            shape = (1, 36000)
        class ChatterboxMultilingualTTS:
            sr = 24000
            @classmethod
            def from_pretrained(cls, device):
                apunta({"carga": device})
                return cls()
            def prepare_conditionals(self, path, exaggeration=0.5):
                apunta({"prepara": os.path.basename(path), "emocion": exaggeration})
            def generate(self, text, language_id, audio_prompt_path=None, exaggeration=0.5,
                         cfg_weight=0.5, temperature=0.8):
                apunta({"frase": text, "idioma": language_id, "referencia": audio_prompt_path,
                        "emocion": exaggeration, "suelta": cfg_weight})
                return Audio()
    ''',
}


class MotorDeVozTests(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory(prefix="alpha-pega-")
        self.addCleanup(self.carpeta.cleanup)
        raiz = Path(self.carpeta.name)
        for nombre, codigo in PEGAS.items():
            (raiz / nombre).parent.mkdir(parents=True, exist_ok=True)
            (raiz / nombre).write_text(textwrap.dedent(codigo), encoding="utf-8")
        self.registro = raiz / "registro.jsonl"
        self.registro.write_text("", encoding="utf-8")
        self.lanza = ("import sys, runpy; sys.path.insert(0, %r); sys.argv = ['speak.py'] + sys.argv[1:]; "
                      "runpy.run_path(%r, run_name='__main__')" % (str(raiz), str(GUION)))

    def _corre(self, frases=(), cuda=False, libres=9000, extra=()):
        entorno = dict(os.environ, PEGA_REGISTRO=str(self.registro), PEGA_CUDA="1" if cuda else "0",
                       PEGA_LIBRES=str(libres))
        entrada = "".join(json.dumps({"id": n + 1, "text": t}) + "\n" for n, t in enumerate(frases))
        hecho = subprocess.run([sys.executable, "-E", "-s", "-B", "-c", self.lanza, *extra], input=entrada,
                               capture_output=True, text=True, encoding="utf-8", env=entorno, timeout=60)
        apuntes = [json.loads(linea) for linea in self.registro.read_text(encoding="utf-8").splitlines()]
        respuestas = [json.loads(linea) for linea in hecho.stdout.splitlines()]
        return hecho, apuntes, respuestas

    def test_the_reference_voice_is_prepared_once_not_in_every_phrase(self):
        hecho, apuntes, respuestas = self._corre(["Son las cinco.", "¿Algo más?"])
        self.assertEqual(hecho.returncode, 0, hecho.stderr)
        self.assertEqual([a for a in apuntes if "prepara" in a], [{"prepara": "voz-alpha.wav", "emocion": 0.8}])
        frases = [a for a in apuntes if "frase" in a]
        self.assertEqual([f["frase"] for f in frases], ["Son las cinco.", "¿Algo más?"])
        # Antes se pasaba el archivo en cada frase, y el motor lo volvia a leer y analizar.
        self.assertEqual({f["referencia"] for f in frases}, {None})
        self.assertEqual({(f["idioma"], f["emocion"], f["suelta"]) for f in frases}, {("es", 0.8, 0.3)})
        # La voz se prepara antes de la primera frase, no despues.
        self.assertLess(apuntes.index({"prepara": "voz-alpha.wav", "emocion": 0.8}), apuntes.index(frases[0]))

    def test_each_answer_carries_its_number_and_how_long_it_took(self):
        hecho, _, respuestas = self._corre(["Una.", "Dos."])
        # La linea que la biblioteca escribe por la salida no se cuela entre las respuestas.
        self.assertEqual([r["id"] for r in respuestas], [1, 2])
        for r in respuestas:
            self.assertTrue(r["ok"])
            self.assertEqual(r["seconds"], 1.5)
            self.assertGreaterEqual(r["took"], 0)
            self.assertTrue(Path(r["wav"]).name.endswith(".wav"))
        self.assertIn("ALPHA_SPEAK_READY cpu", hecho.stderr)

    def test_on_the_processor_it_does_not_warm_up(self):
        """En el procesador una frase son muchos segundos: calentar seria esperar para nada."""
        hecho, apuntes, _ = self._corre([])
        self.assertEqual([a for a in apuntes if "frase" in a], [])
        self.assertNotIn("ALPHA_WARM", hecho.stderr)
        self.assertNotIn("ALPHA_VRAM", hecho.stderr)

    def test_on_the_card_it_says_a_phrase_before_saying_it_is_ready(self):
        hecho, apuntes, respuestas = self._corre(["Hola, Alberto."], cuda=True)
        self.assertEqual(hecho.returncode, 0, hecho.stderr)
        self.assertEqual([a["frase"] for a in apuntes if "frase" in a], ["Hola.", "Hola, Alberto."])
        avisos = [linea.split()[0] for linea in hecho.stderr.splitlines() if linea.startswith("ALPHA_")]
        self.assertLess(avisos.index("ALPHA_WARM"), avisos.index("ALPHA_SPEAK_READY"))
        self.assertIn("ALPHA_VRAM 9000 12288", hecho.stderr)
        self.assertIn("ALPHA_SPEAK_READY cuda", hecho.stderr)
        # La frase de calentar no se contesta a nadie: nadie la pidio.
        self.assertEqual([r["id"] for r in respuestas], [1])

    def test_without_room_on_the_card_it_refuses_instead_of_crawling(self):
        hecho, apuntes, _ = self._corre(["Hola."], cuda=True, libres=812)
        self.assertEqual(hecho.returncode, 1)
        self.assertEqual(apuntes, [], "cargó el modelo en una tarjeta donde no cabe")
        self.assertIn("ALPHA_WHY La grafica solo tiene 812 MB libres de 12288 y la voz necesita unos 3700.",
                      hecho.stderr)
        motivo = [linea for linea in hecho.stderr.splitlines() if linea.startswith("ALPHA_WHY")][0]
        self.assertLessEqual(len(motivo) - len("ALPHA_WHY "), 200, "quien lo lee corta a 200 letras")
        self.assertTrue(motivo.isascii(), "por la tuberia de Windows los acentos se rompen")

    def test_the_installer_check_speaks_once_and_stops(self):
        hecho, apuntes, respuestas = self._corre([], cuda=True, extra=["--probar"])
        self.assertEqual(hecho.returncode, 0, hecho.stderr)
        self.assertEqual([a["frase"] for a in apuntes if "frase" in a], ["Hola. Ya puedo hablar."])
        self.assertEqual(respuestas, [{"ok": True, "where": "cuda", "seconds": 1.5}])


if __name__ == "__main__":
    unittest.main()
