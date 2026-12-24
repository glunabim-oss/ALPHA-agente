"""Comprobaciones de la frontera del proceso de voz, sin instalar los modelos."""
import io
import math
import struct
import subprocess
from types import SimpleNamespace
import tempfile
from pathlib import Path
import unittest
from unittest import mock
from unittest.mock import patch
import wave

from sentidos import audio, cudnn, voice
from sentidos.contracts import Problem


class VoiceTests(unittest.TestCase):
    @patch("sentidos.voice.audio_ready", return_value=True)
    @patch("sentidos.voice.subprocess.run")
    def test_probe_requires_exact_acknowledgement(self, run, ready):
        run.return_value = subprocess.CompletedProcess([], 0, b"other", b"")
        with self.assertRaises(Problem):
            voice.probe_voice()
        run.return_value = subprocess.CompletedProcess([], 0, b"ALPHA_PROBE_OK\r\n", b"")
        self.assertTrue(voice.probe_voice()["ready"])
        self.assertIn("--probar", run.call_args.args[0])
        self.assertEqual(run.call_args.kwargs["input"], b"")

    def test_error_marker_is_sanitized(self):
        result = subprocess.CompletedProcess([], 1, b"", b"path SECRET\nALPHA_STEP MODEL RuntimeError\r\n")
        error = voice.worker_failure(result)
        self.assertEqual(error.code, "VOICE_MODEL")
        self.assertIn("RuntimeError", str(error))
        self.assertNotIn("SECRET", str(error))

    def test_unexpected_worker_exit(self):
        result = subprocess.CompletedProcess([], -1, b"", b"ALPHA_STEP IMPORT\nALPHA_STEP INFER\n")
        self.assertEqual(voice.worker_failure(result).code, "VOICE_INFER")

    @patch("sentidos.voice.audio_ready", return_value=True)
    @patch("sentidos.voice.subprocess.run")
    def test_timeout_and_dictation_arguments(self, run, ready):
        run.side_effect = subprocess.TimeoutExpired([], 180)
        with self.assertRaises(Problem) as exc:
            voice.transcribe(b"audio", dictate=True)
        self.assertEqual(exc.exception.code, "VOICE_TIMEOUT")
        self.assertIn("--dictar", run.call_args.args[0])
        self.assertEqual(run.call_args.kwargs["timeout"], 180)

    def test_pcm_is_decoded_without_pyav(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("NumPy solo es necesario en el entorno de voz")
        stream = io.BytesIO()
        with wave.open(stream, "wb") as out:
            out.setparams((1, 2, 16000, 0, "NONE", ""))
            out.writeframes(b"".join(struct.pack("<h", int(16000 * math.sin(n / 8))) for n in range(8000)))
        values = audio.samples(stream.getvalue(), np)
        self.assertEqual(len(values), 8000)
        self.assertEqual(values.dtype, np.float32)
        self.assertTrue(0.40 < np.max(values) < 0.50)


class MarkTests(unittest.TestCase):
    """Las marcas [hh:mm:ss] son de las actas. En lo dictado estorban: llegaban
    a la pantalla, a la base de proyectos y a lo que lee el modelo."""

    def test_dictation_comes_without_the_meeting_marks(self):
        with mock.patch.object(voice, "_run", return_value="[00:00:00] hola hola"):
            self.assertEqual(voice.transcribe(b"x", dictate=True), "hola hola")

    def test_several_marked_lines_become_one_sentence(self):
        said = "[00:00:00] Buenos días.\n[00:00:04] Empezamos por los filtros."
        with mock.patch.object(voice, "_run", return_value=said):
            self.assertEqual(voice.transcribe(b"x", dictate=True),
                             "Buenos días. Empezamos por los filtros.")

    def test_a_meeting_keeps_its_marks(self):
        said = "[00:00:00] Buenos días.\n[00:00:04] Empezamos."
        with mock.patch.object(voice, "_run", return_value=said):
            self.assertEqual(voice.transcribe(b"x", dictate=False), said)

    def test_something_that_looks_like_a_mark_inside_the_sentence_stays(self):
        with mock.patch.object(voice, "_run", return_value="[00:00:00] son las [12:30:00] en punto"):
            self.assertEqual(voice.transcribe(b"x", dictate=True), "son las [12:30:00] en punto")


class DeviceTests(unittest.TestCase):
    """Whisper intenta la gráfica una vez y recuerda el resultado. Un CUDA a
    medias puede tumbar el proceso en cada frase, así que lo decide quien ve
    el código de salida, no el propio proceso."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        home = Path(self.folder.name) / "whisper-small"
        home.mkdir(parents=True)
        self.addCleanup(mock.patch.object(voice, "DEVICE", home / "motor").stop)
        mock.patch.object(voice, "DEVICE", home / "motor").start()
        self.addCleanup(mock.patch.object(voice, "audio_ready", return_value=True).stop)
        mock.patch.object(voice, "audio_ready", return_value=True).start()

    def ran_on(self, calls):
        return [c.args[2] for c in calls]

    def test_it_tries_the_graphics_card_first_and_remembers_it_worked(self):
        ok = SimpleNamespace(returncode=0, stdout=b"hola", stderr=b"")
        with mock.patch.object(voice, "_attempt", return_value=ok) as run:
            self.assertEqual(voice._run(b"x", "--dictar"), "hola")
        self.assertEqual(self.ran_on(run.call_args_list), ["cuda"])
        self.assertEqual(voice.chosen_device(), "cuda")

    def test_if_the_graphics_card_fails_it_falls_back_and_does_not_retry_it(self):
        bad = SimpleNamespace(returncode=1, stdout=b"", stderr=b"ALPHA_STEP MODEL RuntimeError")
        ok = SimpleNamespace(returncode=0, stdout=b"hola", stderr=b"")
        with mock.patch.object(voice, "_attempt", side_effect=[bad, ok]) as run:
            self.assertEqual(voice._run(b"x", "--dictar"), "hola")
        self.assertEqual(self.ran_on(run.call_args_list), ["cuda", "cpu"])
        self.assertEqual(voice.chosen_device(), "cpu")
        with mock.patch.object(voice, "_attempt", return_value=ok) as again:
            voice._run(b"x", "--dictar")
        self.assertEqual(self.ran_on(again.call_args_list), ["cpu"])

    def test_a_short_recording_is_not_blamed_on_the_engine(self):
        """Devolver 2 es «hablaste poco», no «la gráfica no sirve»."""
        short = SimpleNamespace(returncode=2, stdout=b"", stderr=b"ALPHA_STEP SHORT")
        with mock.patch.object(voice, "_attempt", return_value=short) as run:
            with self.assertRaises(Problem):
                voice._run(b"x", "--dictar")
        self.assertEqual(self.ran_on(run.call_args_list), ["cuda"])
        self.assertIsNone(voice.chosen_device())

    def test_a_failure_on_the_remembered_engine_is_not_retried_elsewhere(self):
        voice.remember_device("cpu")
        bad = SimpleNamespace(returncode=1, stdout=b"", stderr=b"ALPHA_STEP INFER RuntimeError")
        with mock.patch.object(voice, "_attempt", return_value=bad) as run:
            with self.assertRaises(Problem):
                voice._run(b"x", "--dictar")
        self.assertEqual(self.ran_on(run.call_args_list), ["cpu"])

    def test_nonsense_in_the_marker_is_ignored(self):
        voice.DEVICE.write_text("la grafica", encoding="utf-8")
        self.assertIsNone(voice.chosen_device())

    def test_the_probe_says_which_engine_it_used(self):
        for said, where in ((b"ALPHA_PROBE_OK cuda", "cuda"), (b"ALPHA_PROBE_OK cpu", "cpu")):
            with mock.patch.object(voice, "_attempt",
                                   return_value=SimpleNamespace(returncode=0, stdout=said, stderr=b"")):
                self.assertEqual(voice.probe_voice()["device"], where)


class CudnnTests(unittest.TestCase):
    """Qué cuDNN pide el ctranslate2 instalado. Equivocarse aquí es una descarga
    de un giga que acaba sin poder cargarse."""

    def test_the_new_ones_want_nine_and_the_old_ones_eight(self):
        self.assertEqual([cudnn.wanted(v) for v in ("4.0.0", "4.4.9", "4.5.0", "4.6.1", "5.0.0")],
                         ["8", "8", "9", "9", "9"])

    def test_something_unreadable_takes_the_usual_one(self):
        for raro in ("", "cuatro", "4", "4.x.1"):
            self.assertEqual(cudnn.wanted(raro), "9")


class CudaPathTests(unittest.TestCase):
    """Las DLL que instala pip no están donde Windows las busca. Sin esto, la
    gráfica «no funciona» por un motivo que no tiene que ver con la gráfica."""

    def test_outside_windows_it_adds_nothing(self):
        with mock.patch.object(audio.os, "add_dll_directory", None, create=True):
            self.assertEqual(audio.open_cuda_libraries(), [])

    def test_it_finds_the_folders_instead_of_guessing_their_name(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder) / "nvidia"
            for parte in ("cublas/bin", "cudnn/bin", "cuda_runtime/lib"):
                (home / parte).mkdir(parents=True)
            (home / "cudnn" / "include").mkdir()
            added = []
            with mock.patch.object(audio.os, "add_dll_directory", added.append, create=True), \
                 mock.patch("site.getsitepackages", return_value=[folder]), \
                 mock.patch("site.getusersitepackages", return_value=folder):
                audio.open_cuda_libraries()
            self.assertEqual(sorted({Path(p).parent.name for p in added}),
                             ["cublas", "cuda_runtime", "cudnn"])
            self.assertNotIn("include", [Path(p).name for p in added])

    def test_a_folder_windows_refuses_does_not_stop_the_rest(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder) / "nvidia"
            for parte in ("cublas/bin", "cudnn/bin"):
                (home / parte).mkdir(parents=True)
            def picky(path):
                if "cublas" in path:
                    raise OSError("no")
            with mock.patch.object(audio.os, "add_dll_directory", picky, create=True), \
                 mock.patch("site.getsitepackages", return_value=[folder]), \
                 mock.patch("site.getusersitepackages", return_value=folder):
                self.assertEqual(len(audio.open_cuda_libraries()), 1)


class FallbackReasonTests(unittest.TestCase):
    """Un repliegue silencioso deja ALPHA funcionando y a nadie sabiendo qué
    le faltó a la gráfica. El motivo se guarda y se enseña."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        home = Path(self.folder.name) / "whisper-small"
        home.mkdir(parents=True)
        for name, path in (("DEVICE", home / "motor"), ("WHY", home / "motor-motivo")):
            patch_ = mock.patch.object(voice, name, path)
            self.addCleanup(patch_.stop)
            patch_.start()
        ready = mock.patch.object(voice, "audio_ready", return_value=True)
        self.addCleanup(ready.stop)
        ready.start()

    def test_the_message_matters_more_than_the_type(self):
        """«RuntimeError» puede ser una DLL que falta, memoria que no alcanza
        o una tarjeta que no sirve. Sin el mensaje no se distinguen."""
        said = voice.explain(SimpleNamespace(returncode=1, stdout=b"", stderr=(
            b"ALPHA_STEP IMPORT\nALPHA_CUDA_DIRS 3\nALPHA_STEP INFER\n"
            b"ALPHA_STEP INFER RuntimeError\nALPHA_WHY Library cudnn_ops64_9.dll is not found.\n")))
        self.assertEqual(said, "[VOICE_INFER] Library cudnn_ops64_9.dll is not found. "
                               "(carpetas de CUDA encontradas: 3)")

    def test_without_a_message_it_falls_back_to_what_the_stage_means(self):
        said = voice.explain(SimpleNamespace(returncode=1, stdout=b"", stderr=(
            b"ALPHA_STEP IMPORT\nALPHA_CUDA_DIRS 0\nALPHA_STEP MODEL ImportError\n")))
        self.assertIn("carpetas de CUDA encontradas: 0", said)
        self.assertIn("VOICE_MODEL", said)

    def test_the_reason_survives_the_fallback(self):
        bad = SimpleNamespace(returncode=1, stdout=b"", stderr=(
            b"ALPHA_STEP IMPORT\nALPHA_CUDA_DIRS 0\nALPHA_STEP MODEL RuntimeError\n"
            b"RuntimeError: Library cudnn_ops64_9.dll is not found\n"))
        ok = SimpleNamespace(returncode=0, stdout=b"hola", stderr=b"")
        with mock.patch.object(voice, "_attempt", side_effect=[bad, ok]):
            self.assertEqual(voice._run(b"x", "--dictar"), "hola")
        why = voice.fallback_reason()
        self.assertIn("cudnn_ops64_9.dll", why)
        self.assertIn("VOICE_MODEL", why)
        # Cuántas carpetas de CUDA se encontraron separa «no están» de «no sirven».
        self.assertIn("carpetas de CUDA encontradas: 0", why)

    def test_trying_again_forgets_both_the_choice_and_the_reason(self):
        voice.remember_device("cpu")
        voice.WHY.write_text("lo que fuera", encoding="utf-8")
        voice.forget_device()
        self.assertIsNone(voice.chosen_device())
        self.assertIsNone(voice.fallback_reason())

    def test_forgetting_what_was_never_decided_is_not_an_error(self):
        self.assertEqual(voice.forget_device(), {"ready": True})

    def test_the_probe_carries_the_reason(self):
        voice.WHY.write_text("[VOICE_MODEL] algo (carpetas de CUDA encontradas: 3)", encoding="utf-8")
        with mock.patch.object(voice, "_attempt",
                               return_value=SimpleNamespace(returncode=0, stdout=b"ALPHA_PROBE_OK cpu", stderr=b"")):
            out = voice.probe_voice()
        self.assertEqual(out["device"], "cpu")
        self.assertIn("VOICE_MODEL", out["why"])

    def test_the_probe_says_what_was_decided_before(self):
        """Quien instala las bibliotecas después tiene que poder reintentar,
        aunque el motivo no se apuntara."""
        voice.remember_device("cpu")
        with mock.patch.object(voice, "_attempt",
                               return_value=SimpleNamespace(returncode=0, stdout=b"ALPHA_PROBE_OK cpu", stderr=b"")):
            out = voice.probe_voice()
        self.assertEqual((out["remembered"], out["why"]), ("cpu", None))


class LegsTests(unittest.TestCase):
    """En qué se va una transcripción. Decide si vale la pena mantener vivo el
    proceso entre frases, o si el tiempo se va en otra cosa."""

    SALIDA = (b"ALPHA_STEP IMPORT\nALPHA_MS IMPORT 2\nALPHA_STEP DECODE\nALPHA_MS DECODE 310\n"
              b"ALPHA_STEP MODEL\nALPHA_MS MODEL 352\nALPHA_STEP INFER\nALPHA_MS INFER 940\n"
              b"ALPHA_STEP OUTPUT\nALPHA_MS OUTPUT 1245\n")

    def test_each_leg_is_the_gap_between_two_marks(self):
        out = voice.legs(self.SALIDA, 1400)
        self.assertEqual(out["cargar las bibliotecas"], 308)
        self.assertEqual(out["cargar el modelo"], 588)
        self.assertEqual(out["transcribir"], 305)

    def test_what_the_parent_measured_extra_is_starting_python(self):
        """Ese tiempo existe y se cobra, aunque el proceso no lo vea."""
        self.assertEqual(voice.legs(self.SALIDA, 1400)["startup_ms"], 155)

    def test_the_legs_add_up_to_the_whole(self):
        out = voice.legs(self.SALIDA, 1400)
        parts = sum(v for k, v in out.items() if k != "total_ms")
        self.assertLessEqual(parts, out["total_ms"])

    def test_a_probe_has_no_audio_to_read(self):
        """Sin DECODE no hay tramo de leer audio, y su tiempo no se pierde:
        pasa a la etapa anterior, que es la que de verdad lo gasto."""
        out = voice.legs(b"ALPHA_MS IMPORT 2\nALPHA_MS MODEL 300\nALPHA_MS INFER 800\n"
                         b"ALPHA_MS OUTPUT 1000\n", 1100)
        self.assertNotIn("leer el audio", out)
        self.assertEqual(out["cargar las bibliotecas"], 298)
        self.assertEqual(out["cargar el modelo"], 500)

    def test_the_legs_add_up_whichever_stages_ran(self):
        """Si no suman, hay tiempo que nadie explica."""
        for stderr in (b"ALPHA_MS IMPORT 2\nALPHA_MS MODEL 230\nALPHA_MS INFER 886\n"
                       b"ALPHA_MS OUTPUT 1214\n",
                       b"ALPHA_MS IMPORT 2\nALPHA_MS DECODE 230\nALPHA_MS MODEL 272\n"
                       b"ALPHA_MS INFER 928\nALPHA_MS OUTPUT 1256\n"):
            out = voice.legs(stderr, 1400)
            parts = sum(v for k, v in out.items() if k != "total_ms")
            self.assertAlmostEqual(parts, out["total_ms"], delta=2)

    def test_nothing_readable_gives_nothing(self):
        self.assertEqual(voice.legs(b"ALPHA_STEP IMPORT\nbasura\n", 900), {})
        self.assertEqual(voice.legs(b"ALPHA_MS IMPORT tarde\n", 900), {})

    def test_a_clock_that_runs_backwards_does_not_make_negative_time(self):
        out = voice.legs(b"ALPHA_MS IMPORT 500\nALPHA_MS DECODE 100\n", 50)
        self.assertEqual(out["cargar las bibliotecas"], 0)
        self.assertEqual(out["startup_ms"], 0)
