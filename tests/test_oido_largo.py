"""El oído de este PC con un audio largo: una reunión entera, de un archivo.

No va por el oído vivo (ese contesta frases): se arranca un proceso para el audio,
que lo lee por tramos y dice cada frase en cuanto la tiene.
"""
import sys
import threading
import types
import unittest
from unittest import mock

from sentidos import audio, voice
from sentidos.contracts import Problem


class Tubo:
    """Una salida del proceso de mentira: da sus líneas y luego se cierra (o se queda colgada)."""

    def __init__(self, lineas, cuelga, proceso):
        self.lineas, self.cuelga, self.proceso = [x.encode("utf-8") for x in lineas], cuelga, proceso

    def readline(self):
        if self.lineas:
            return self.lineas.pop(0)
        if self.cuelga:
            self.proceso.suelta.wait(5)
        return b""

    def close(self):
        pass


class Largo:
    """Un proceso de mentira: lo que escribe por cada salida y con qué código acaba."""

    def __init__(self, dice=(), errores=(), codigo=0, cuelga=False):
        self.suelta = threading.Event()
        self.stdout, self.stderr = Tubo(dice, cuelga, self), Tubo(errores, False, self)
        self.codigo, self.matado, self.acabado = codigo, False, False

    def poll(self):
        return self.codigo if self.acabado or self.matado else None

    def wait(self, timeout=None):
        self.acabado = True
        return self.codigo

    def kill(self):
        self.matado = True
        self.suelta.set()


class LongAudioTests(unittest.TestCase):
    def setUp(self):
        self.procesos, self.ordenes = [], []
        self.recordado = []

        def arranca(orden, **mas):
            self.ordenes.append((orden, mas))
            return self.procesos.pop(0)

        for donde, nombre, valor in (
                (voice.subprocess, "Popen", arranca), (voice, "audio_ready", lambda: True),
                (voice, "chosen_device", lambda: "cuda"), (voice, "ears_here", lambda: ["small", "large-v3"]),
                (voice, "retire_hearing", mock.Mock()), (voice, "remember_device", self.recordado.append)):
            parche = mock.patch.object(donde, nombre, valor)
            parche.start()
            self.addCleanup(parche.stop)

    def test_each_phrase_is_reported_as_it_comes_and_the_text_keeps_its_times(self):
        self.procesos = [Largo(dice=["[00:00:01] Buenos días a todos.\n", "[00:01:05] Empezamos por la planta 2.\n"],
                               errores=["LIV_STEP IMPORT\n", "LIV_SECS 120\n", "LIV_STEP MODEL\n", "LIV_AT 60\n"])]
        visto = []
        hecho = voice.transcribe_long("C:/reuniones/r1.webm", on_line=lambda *a: visto.append(a))
        self.assertEqual(hecho, {"text": "[00:00:01] Buenos días a todos.\n[00:01:05] Empezamos por la planta 2.",
                                 "device": "cuda", "ear": "large-v3"})
        self.assertIn(("secs", 120, ""), visto)
        self.assertIn(("at", 60, ""), visto)
        self.assertIn(("line", 65, "[00:01:05] Empezamos por la planta 2."), visto)

    def test_the_worker_reads_the_file_itself_with_the_best_ear_for_the_card(self):
        self.procesos = [Largo(dice=["[00:00:01] Hola.\n"])]
        voice.transcribe_long("C:/reuniones/r1.webm")
        orden, mas = self.ordenes[0]
        self.assertEqual(orden[-2:], ["--archivo", "C:/reuniones/r1.webm"])
        self.assertIn("-I", orden)                          # aislado: no carga nada de la carpeta del audio
        self.assertEqual((mas["env"]["LIV_WHISPER_DEVICE"], mas["env"]["LIV_OIDO"]), ("cuda", "large-v3"))
        self.assertIs(mas["stdin"], voice.subprocess.DEVNULL)

    def test_on_the_processor_it_takes_the_ear_that_finishes_sooner(self):
        self.assertEqual(voice.long_ear("cuda"), "large-v3")
        self.assertEqual(voice.long_ear("cpu"), "small")
        with mock.patch.object(voice, "ears_here", lambda: ["medium"]):
            self.assertEqual(voice.long_ear("cpu"), "medium")

    def test_the_living_ear_leaves_the_card_before_the_long_one_loads(self):
        self.procesos = [Largo(dice=["[00:00:01] Hola.\n"])]
        voice.transcribe_long("r.webm")
        voice.retire_hearing.assert_called_once_with(force=True)

    def test_a_card_that_does_not_start_is_tried_once_on_the_processor_and_remembered(self):
        self.procesos = [Largo(errores=["LIV_STEP MODEL\n", "LIV_STEP MODEL RuntimeError\n"], codigo=1),
                         Largo(dice=["[00:00:02] Ahora sí.\n"])]
        with mock.patch.object(voice, "chosen_device", lambda: None):
            hecho = voice.transcribe_long("r.webm")
        self.assertEqual((hecho["device"], hecho["ear"]), ("cpu", "small"))
        self.assertEqual(self.recordado, ["cpu"])
        self.assertEqual([o[1]["env"]["LIV_WHISPER_DEVICE"] for o in self.ordenes], ["cuda", "cpu"])

    def test_a_card_that_works_the_first_time_is_remembered(self):
        self.procesos = [Largo(dice=["[00:00:02] Bien.\n"])]
        with mock.patch.object(voice, "chosen_device", lambda: None):
            voice.transcribe_long("r.webm")
        self.assertEqual(self.recordado, ["cuda"])

    def test_a_failure_halfway_says_which_step_and_keeps_what_was_already_heard(self):
        self.procesos = [Largo(dice=["[00:00:01] Hasta aquí llegó.\n"],
                               errores=["LIV_STEP INFER\n", "LIV_STEP INFER RuntimeError\n"], codigo=1)]
        with self.assertRaises(Problem) as fallo:
            voice.transcribe_long("r.webm")
        self.assertEqual(fallo.exception.code, "VOICE_INFER")
        self.assertEqual(fallo.exception.partial, "[00:00:01] Hasta aquí llegó.")
        self.assertEqual(len(self.ordenes), 1)              # con el motor ya sabido, no se repite a ciegas

    def test_what_whisper_makes_up_in_silence_is_dropped(self):
        self.procesos = [Largo(dice=["[00:00:01] Vemos el plazo.\n",
                                     "[00:03:10] Subtítulos realizados por la comunidad de Amara.org\n",
                                     "[00:03:40] ¡Suscríbete al canal!\n", "esto no es una frase\n",
                                     "[00:04:00] \n", "[00:04:02] Seguimos.\n"])]
        self.assertEqual(voice.transcribe_long("r.webm")["text"],
                         "[00:00:01] Vemos el plazo.\n[00:04:02] Seguimos.")

    def test_stopping_kills_the_worker_and_says_so(self):
        proceso = Largo(dice=["[00:00:01] Uno.\n"], cuelga=True)
        self.procesos = [proceso]
        oidas = []
        with self.assertRaises(Problem) as fallo:
            voice.transcribe_long("r.webm", on_line=lambda *a: oidas.append(a), stopped=lambda: bool(oidas))
        self.assertEqual(fallo.exception.code, "VOICE_STOPPED")
        self.assertTrue(proceso.matado)

    def test_a_worker_that_stops_talking_is_given_up_on(self):
        proceso = Largo(cuelga=True)
        self.procesos = [proceso]
        with mock.patch.object(voice, "LONG_STALL", 0), self.assertRaises(Problem) as fallo:
            voice.transcribe_long("r.webm")
        self.assertEqual(fallo.exception.code, "VOICE_TIMEOUT")
        self.assertTrue(proceso.matado)

    def test_an_audio_where_nobody_speaks_is_said_not_returned_empty(self):
        self.procesos = [Largo(errores=["LIV_STEP OUTPUT\n"])]
        with self.assertRaises(Problem) as fallo:
            voice.transcribe_long("r.webm")
        self.assertEqual(fallo.exception.code, "VOICE_NO_SPEECH")

    def test_without_the_engine_it_says_how_to_get_it_and_starts_nothing(self):
        with mock.patch.object(voice, "audio_ready", lambda: False), self.assertRaises(Problem) as fallo:
            voice.transcribe_long("r.webm")
        self.assertEqual(fallo.exception.code, "VOICE_MISSING")
        self.assertEqual(self.ordenes, [])


class WindowsTests(unittest.TestCase):
    """El motor lee el audio por tramos, y corta cada uno donde menos se habla."""

    def setUp(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("NumPy solo es necesario en el entorno de voz")
        self.np = np

    def _av(self, trozos, dura=None):
        """Un PyAV de mentira: un archivo cuyo audio son esos trozos de muestras."""
        np = self.np

        class Hecho:
            def __init__(self, datos):
                self.datos = datos

            def to_ndarray(self):
                return self.datos.reshape(1, -1)

        class Ajusta:
            def __init__(self, **_como):
                pass

            def resample(self, cuadro):
                return [] if cuadro is None else [Hecho(cuadro)]

        class Caja:
            duration = dura

            def __enter__(self):
                return self

            def __exit__(self, *_a):
                return False

            def decode(self, audio=0):
                return iter(np.asarray(t, dtype=np.int16) for t in trozos)

        return types.SimpleNamespace(open=lambda _ruta, mode="r": Caja(), AudioResampler=Ajusta)

    def test_the_cut_falls_on_the_quietest_moment_after_the_mark(self):
        np = self.np
        ruido = (np.random.default_rng(1).integers(-8000, 8000, 16000 * 6)).astype(np.int16)
        ruido[16000 * 4:16000 * 4 + 6400] = 0            # 0,4 s de silencio a los 4 s
        corte = audio.quiet_cut(ruido, 16000 * 2, 16000 * 4, np)
        self.assertTrue(16000 * 4 <= corte <= 16000 * 4 + 6400, corte)

    def test_a_block_shorter_than_the_mark_is_cut_at_its_end(self):
        np = self.np
        self.assertEqual(audio.quiet_cut(np.zeros(1000, dtype=np.int16), 5000, 3200, np), 1000)

    def test_a_long_audio_comes_in_windows_that_lose_and_repeat_nothing(self):
        np = self.np
        total = 16000 * 75                                 # 75 s, en cuadros de 1 s
        entero = np.arange(total, dtype=np.int64).astype(np.int16)
        trozos = [entero[i:i + 16000] for i in range(0, total, 16000)]
        with mock.patch.dict(sys.modules, {"av": self._av(trozos)}):
            tramos = list(audio.windows("reunion.webm", np, seconds=20, slack=5))
        self.assertGreaterEqual(len(tramos), 3)
        self.assertTrue(np.array_equal(np.concatenate([t for _e, t in tramos]), entero))
        empieza = 0
        for cuando, tramo in tramos:
            self.assertAlmostEqual(cuando, empieza / 16000)
            self.assertLessEqual(len(tramo), 16000 * 25)
            empieza += len(tramo)

    def test_a_short_audio_is_one_window(self):
        np = self.np
        with mock.patch.dict(sys.modules, {"av": self._av([np.ones(8000), np.ones(8000)])}):
            tramos = list(audio.windows("nota.m4a", np))
        self.assertEqual([(c, len(t)) for c, t in tramos], [(0.0, 16000)])

    def test_the_length_the_file_declares_is_announced(self):
        np = self.np
        with mock.patch.dict(sys.modules, {"av": self._av([np.ones(1600)], dura=125_000_000)}), \
                mock.patch.object(audio.sys, "stderr") as salida:
            list(audio.windows("llamada.mp4", np))
        dicho = "".join(str(c.args[0]) for c in salida.write.call_args_list)
        self.assertIn("LIV_SECS 125", dicho)


if __name__ == "__main__":
    unittest.main()
