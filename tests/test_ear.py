"""El oído vivo: el proceso de Whisper que no muere en cada frase.

Lo medido en MOONBIM: de 1,4 s por transcripción, 1,07 s era preparación
—arrancar Python, cargar las bibliotecas, subir el modelo— y solo 328 ms
transcribir. Esta pieza deja de pagar esa preparación en cada frase.

Lo que se vigila aquí es casi todo lo que NO debe pasar: que no se use antes de
saber qué motor va, que un oído muerto no deje a ALPHA sorda, que se suelte la
tarjeta, y que se pueda apagar.
"""

import json
import unittest
from unittest import mock

from sentidos import voice


class Fake:
    """Un oído de mentira. `answers` son las líneas que contesta, en orden."""

    def __init__(self, answers=(), dead=False):
        self.answers = list(answers)
        self.written = []
        self._dead = dead
        self.killed = False

        class Pipe:
            def __init__(self, outer):
                self.outer = outer

            def write(self, data):
                self.outer.written.append(data)

            def flush(self):
                pass

            def close(self):
                pass

            def readline(self):
                if not self.outer.answers:
                    return b""
                line = self.outer.answers.pop(0)
                try:                              # como el de verdad: devuelve el número
                    said = json.loads(line)
                    if isinstance(said, dict) and "id" not in said:
                        said["id"] = voice.HEAR.get("asked")
                        line = json.dumps(said) + "\n"
                except ValueError:
                    pass
                return line.encode("utf-8")
        self.stdin = Pipe(self)
        self.stdout = Pipe(self)
        self.stderr = Pipe(self)

    def poll(self):
        return 1 if self._dead else None

    def kill(self):
        self.killed = True
        self._dead = True

    def wait(self, timeout=None):
        return 0


class LivingTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(voice.HEAR.update, dict(voice.HEAR))
        self.addCleanup(voice.LIVING.update, dict(voice.LIVING))
        voice.HEAR.update(process=None, where="", why="", used=0.0)
        voice.LIVING["on"] = True

    def test_a_phrase_goes_to_the_living_ear(self):
        voice.HEAR.update(process=Fake([json.dumps({"ok": True, "said": "hola"})]),
                          where="cuda", used=1.0)
        self.assertEqual(voice._ask_living(b"audio", True), "hola")

    def test_the_header_says_how_many_bytes_come(self):
        fake = Fake([json.dumps({"ok": True, "said": "x"})])
        voice.HEAR.update(process=fake, where="cuda", used=1.0)
        voice._ask_living(b"12345", False)
        head, _, rest = fake.written[0].partition(b"\n")
        # Sin decir cuántos bytes vienen no se sabe dónde acaba un audio y
        # empieza el siguiente: la entrada es una sola y el audio es binario.
        self.assertEqual(json.loads(head)["bytes"], 5)
        self.assertEqual(rest, b"12345")

    def test_a_dead_ear_does_not_leave_alpha_deaf(self):
        voice.HEAR.update(process=Fake([]), where="cuda", used=1.0)
        self.assertIsNone(voice._ask_living(b"audio", True),
                          "debería decir «óyelo como antes», no inventarse nada")
        self.assertIsNone(voice.HEAR["process"], "no se dio por muerto")

    def test_rubbish_from_the_ear_is_not_taken_as_words(self):
        voice.HEAR.update(process=Fake(["esto no es json\n"]), where="cuda", used=1.0)
        self.assertIsNone(voice._ask_living(b"audio", True))

    def test_short_or_silent_is_not_a_failure(self):
        # No haber dicho nada no es que el oído falle: es que no había nada.
        for why in ("corto", "silencio"):
            voice.HEAR.update(process=Fake([json.dumps({"ok": False, "why": why})]),
                              where="cuda", used=1.0)
            self.assertEqual(voice._ask_living(b"audio", True), "", why)

    def test_it_is_not_used_before_knowing_which_engine_runs(self):
        # El baile de probar la gráfica y replegarse mira el código de salida, y
        # un proceso que vive no tiene código de salida hasta que muere.
        started = []
        with mock.patch.object(voice, "chosen_device", lambda: ""), \
             mock.patch.object(voice, "audio_ready", lambda: True), \
             mock.patch.object(voice, "start_hearing", lambda d: started.append(d)), \
             mock.patch.object(voice, "_attempt") as attempt:
            attempt.return_value = mock.Mock(returncode=0, stdout=b"hola\n", stderr=b"")
            voice._run(b"audio", "--dictar")
        self.assertEqual(started, [], "arrancó el oído vivo sin saber qué motor va")

    def test_probing_whisper_never_uses_the_living_ear(self):
        # Probar existe justo para ver que el motor arranca de cero.
        started = []
        with mock.patch.object(voice, "chosen_device", lambda: "cuda"), \
             mock.patch.object(voice, "audio_ready", lambda: True), \
             mock.patch.object(voice, "start_hearing", lambda d: started.append(d)), \
             mock.patch.object(voice, "_attempt") as attempt:
            attempt.return_value = mock.Mock(
                returncode=0, stdout=b"ALPHA_PROBE_OK cuda\n", stderr=b"")
            voice._run(b"", "--probar")
        self.assertEqual(started, [])


class RetireTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(voice.HEAR.update, dict(voice.HEAR))
        self.addCleanup(voice.LIVING.update, dict(voice.LIVING))

    def test_it_holds_while_it_is_being_used(self):
        fake = Fake()
        voice.HEAR.update(process=fake, where="cuda", used=voice.time.monotonic())
        self.assertFalse(voice.retire_hearing(), "soltó la tarjeta estando en uso")
        self.assertIs(voice.HEAR["process"], fake)

    def test_it_lets_the_card_go_after_a_while_quiet(self):
        fake = Fake()
        voice.HEAR.update(process=fake, where="cuda",
                          used=voice.time.monotonic() - voice.IDLE - 1)
        self.assertTrue(voice.retire_hearing())
        self.assertIsNone(voice.HEAR["process"])

    def test_turning_it_off_frees_the_card_now_not_later(self):
        # Si lo apagas es porque quieres ese sitio para otra cosa.
        fake = Fake()
        voice.HEAR.update(process=fake, where="cuda", used=voice.time.monotonic())
        voice.Ear().prefer(False)
        self.assertFalse(voice.LIVING["on"])
        self.assertIsNone(voice.HEAR["process"])

    def test_off_it_never_starts(self):
        started = []
        voice.LIVING["on"] = False
        with mock.patch.object(voice, "chosen_device", lambda: "cuda"), \
             mock.patch.object(voice, "audio_ready", lambda: True), \
             mock.patch.object(voice, "start_hearing", lambda d: started.append(d)), \
             mock.patch.object(voice, "_attempt") as attempt:
            attempt.return_value = mock.Mock(returncode=0, stdout=b"hola\n", stderr=b"")
            voice._run(b"audio", "--dictar")
        self.assertEqual(started, [])

    def test_retiring_nothing_is_not_an_error(self):
        voice.HEAR.update(process=None)
        self.assertFalse(voice.retire_hearing(force=True))


class ReportTests(unittest.TestCase):
    """Que la medición diga de dónde salen los números."""

    def setUp(self):
        self.addCleanup(voice.HEAR.update, dict(voice.HEAR))
        self.addCleanup(voice.LIVING.update, dict(voice.LIVING))
        self.addCleanup(voice.LAST_VOICE.update, dict(voice.LAST_VOICE))

    def test_a_living_transcription_says_so(self):
        voice.LIVING["on"] = True
        voice.HEAR.update(process=Fake([json.dumps({"ok": True, "said": "hola"})]),
                          where="cuda", used=voice.time.monotonic())
        with mock.patch.object(voice, "chosen_device", lambda: "cuda"), \
             mock.patch.object(voice, "audio_ready", lambda: True), \
             mock.patch.object(voice, "start_hearing", lambda d: True):
            self.assertEqual(voice._run(b"audio", "--dictar"), "hola")
        self.assertTrue(voice.LAST_VOICE["living"],
                        "sin esto la pantalla enseñaría un desglose que no existe")
        self.assertEqual(voice.LAST_VOICE["device"], "cuda")


class EarSizeTests(unittest.TestCase):
    """Qué oído escucha. «small» entiende el español a medias, y eso no lo
    arregla el modelo después: lo que no se transcribe bien no se puede
    entender por mucho que se piense.
    """

    def setUp(self):
        from sentidos import voice
        self.voice = voice
        self.addCleanup(voice.EAR_SIZE.update, dict(voice.EAR_SIZE))
        voice.EAR_SIZE["size"] = "small"
        # Aquí no hay oídos bajados: se finge que sí, porque lo que se mira es
        # la elección, no la descarga. Hay pruebas aparte para lo que falta.
        puesto = mock.patch.object(voice, "ear_downloaded", lambda size: True)
        puesto.start()
        self.addCleanup(puesto.stop)

    def test_small_is_what_comes_from_the_factory(self):
        self.assertEqual(self.voice.Ear().size(), "small")

    def test_a_better_ear_can_be_chosen(self):
        self.assertEqual(self.voice.Ear().size("medium"), "medium")

    def test_an_ear_that_does_not_exist_is_refused(self):
        from sentidos.contracts import Problem
        with self.assertRaises(Problem) as caught:
            self.voice.Ear().size("gigante")
        self.assertEqual(caught.exception.status, 400)

    def test_changing_it_retires_the_one_loaded(self):
        # Si no, seguirías oyendo con el viejo hasta cerrar ALPHA.
        retired = []
        with mock.patch.object(self.voice, "retire_hearing",
                               lambda force=False: retired.append(force)):
            self.voice.Ear().size("large-v3")
        self.assertEqual(retired, [True])

    def test_choosing_the_same_one_does_not_retire_anything(self):
        retired = []
        with mock.patch.object(self.voice, "retire_hearing",
                               lambda force=False: retired.append(force)):
            self.voice.Ear().size("small")
        self.assertEqual(retired, [], "no hay nada que recargar")

    def test_the_worker_is_told_which_ear_to_load(self):
        from sentidos import audio
        self.assertIn("medium", audio.SIZES)
        self.assertIn("large-v3", audio.SIZES)

    def test_the_state_says_which_ear(self):
        self.voice.Ear().size("medium")
        self.assertEqual(self.voice.Ear().state()["size"], "medium")


class DoubleMatchesRealTests(unittest.TestCase):
    """Los dobles de prueba se quedaban cortos y tapaban fallos reales.

    Hoy pasó tres veces: el oído de la demo sin release(), el de esta prueba
    sin size(), y el servidor de mentira listando el modelo de vista donde el
    de verdad no lo lista. Un doble más permisivo que la realidad hace que las
    pruebas pasen justo donde el producto falla.
    """

    def test_every_method_the_harness_uses_exists_in_the_real_ear(self):
        from sentidos.voice import Ear
        for name in ("state", "prefer", "size", "release"):
            self.assertTrue(callable(getattr(Ear(), name, None)),
                            "el oído de verdad no tiene " + name)


class EarMissingTests(unittest.TestCase):
    """Elegir un oído que no está bajado dejaba a ALPHA sin dictado.

    Whisper abre con local_files_only, así que uno que no esté no se descarga
    solo: revienta al transcribir, mucho después de elegirlo, y con un mensaje
    que habla de ACTIVAR_AUDIO.cmd en vez de decir que el oído elegido no
    está. Esto lo rompí yo al añadir el selector.
    """

    def setUp(self):
        from sentidos import voice
        self.voice = voice
        self.addCleanup(voice.EAR_SIZE.update, dict(voice.EAR_SIZE))
        voice.EAR_SIZE["size"] = "small"

    def _only(self, *bajados):
        return mock.patch.object(self.voice, "ear_downloaded",
                                 lambda size: size in bajados)

    def test_choosing_one_that_is_not_there_is_refused(self):
        from sentidos.contracts import Problem
        with self._only("small"):
            with self.assertRaises(Problem) as caught:
                self.voice.Ear().size("large-v3")
        self.assertEqual(caught.exception.status, 409)
        self.assertIn("descargado", str(caught.exception))

    def test_the_refusal_leaves_the_working_ear_alone(self):
        from sentidos.contracts import Problem
        with self._only("small"):
            with self.assertRaises(Problem):
                self.voice.Ear().size("large-v3")
        self.assertEqual(self.voice.EAR_SIZE["size"], "small",
                         "un intento fallido no puede cambiar el oído")

    def test_a_saved_choice_that_vanished_falls_back(self):
        # Si no, ALPHA abriría sin dictado y sin forma de arreglarlo dentro.
        with self._only("small"):
            self.assertEqual(self.voice.Ear().settle("large-v3"), "small")

    def test_a_saved_choice_that_is_there_is_kept(self):
        with self._only("small", "medium"):
            self.assertEqual(self.voice.Ear().settle("medium"), "medium")

    def test_the_state_says_which_ones_are_downloaded(self):
        with self._only("small"):
            self.assertEqual(self.voice.hear_state()["here"], ["small"])

    def test_downloading_one_that_does_not_exist_is_refused(self):
        from sentidos.contracts import Problem
        with self.assertRaises(Problem) as caught:
            self.voice.Ear().pull("gigante")
        self.assertEqual(caught.exception.status, 400)

    def test_two_downloads_at_once_are_refused(self):
        from sentidos.contracts import Problem
        self.addCleanup(self.voice.EAR_PULL.update, dict(self.voice.EAR_PULL))
        self.voice.EAR_PULL.update(running=True)
        with mock.patch.object(type(self.voice.PYVOICE), "is_file", lambda s: True):
            with self.assertRaises(Problem) as caught:
                self.voice.Ear().pull("medium")
        self.assertEqual(caught.exception.status, 409)


class NoStrayAnswersTests(unittest.TestCase):
    """El oído vivo, igual que la voz: solo vale la respuesta a ESTA frase."""

    def setUp(self):
        self.addCleanup(voice.HEAR.update, dict(voice.HEAR))

    def test_noise_and_an_old_answer_are_skipped(self):
        voice.HEAR["asked"] = 4
        fake = Fake(["una biblioteca escribiendo donde no debe\n",
                     json.dumps({"ok": True, "id": 4, "said": "[00:00:00] lo de antes"}) + "\n",
                     json.dumps({"ok": True, "id": 5, "said": "[00:00:00] lo de ahora"}) + "\n"])
        voice.HEAR.update(process=fake, where="cuda", why="")
        self.assertEqual(voice._ask_living(b"x" * 10, False), "[00:00:00] lo de ahora")

    def test_only_noise_closes_that_ear_so_the_next_one_starts_clean(self):
        fake = Fake(["ruido\n"] * 3)
        voice.HEAR.update(process=fake, where="cuda", why="")
        self.assertIsNone(voice._ask_living(b"x" * 10, False))
        self.assertIsNone(voice.HEAR["process"])
