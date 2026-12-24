"""La voz que habla: un proceso que vive, y que nunca deja a ALPHA muda.

Lo que se vigila: que un fallo del motor de voz NO sea un fallo de ALPHA. Si
la voz natural no esta, no arranca, se cae o tarda, say() devuelve None y la
ventana usa la del navegador. Mudo nunca.
"""

import json
import subprocess
import io
import time
import threading
import unittest
from types import SimpleNamespace
from unittest import mock

from sentidos import voice


def con_numero(linea, pedido):
    """El motor de verdad devuelve con cada respuesta el numero de su peticion.
    El de mentira tambien: a la que no lo traiga se le pone el de la ultima."""
    try:
        dato = json.loads(linea)
    except ValueError:
        return linea
    if isinstance(dato, dict) and "id" not in dato:
        dato["id"] = pedido.get("asked")
        return json.dumps(dato) + "\n"
    return linea


def _settle():
    """Esperar al hilo que vacia stderr: si sobrevive, escribe en la prueba
    siguiente y la hace fallar por algo que no es suyo."""
    thread = voice.TALK.get("drain")
    if thread is not None:
        thread.join(timeout=5)


class FakeProcess:
    """Un motor de voz de mentira, con su entrada y su salida."""

    def __init__(self, boot=("ALPHA_SPEAK_READY cuda\n",), answers=(), dies=False):
        self.boot = list(boot)
        self.answers = list(answers)
        self.dies = dies
        self.written = []
        self.killed = self.waited = self.closed = False
        self.stdin = self
        self.stdout = self
        self.stderr = self

    # Lo que ALPHA le escribe
    def write(self, text):
        if self.dies:
            raise OSError("roto")
        self.written.append(text)

    def flush(self):
        pass

    def close(self):
        self.closed = True

    # Lo que el contesta
    def readline(self):
        if self.boot:
            return self.boot.pop(0)
        if self.answers:
            return con_numero(self.answers.pop(0), voice.TALK)
        return ""

    def read(self):
        return "".join(self.boot)

    def __iter__(self):
        # El hilo que vacia stderr lo recorre como un fichero.
        return iter([])

    def poll(self):
        return 1 if self.dies and not self.written else None

    def kill(self):
        self.killed = True

    def wait(self, timeout=0):
        self.waited = True


class SpeakTests(unittest.TestCase):
    def setUp(self):
        voice.TALK.update(process=None, where="", why="", spoke=False, tired=False, drain=None)
        self.old_popen = subprocess.Popen
        self.old_ready = voice.speak_ready

    def tearDown(self):
        subprocess.Popen = self.old_popen
        voice.speak_ready = self.old_ready
        _settle()
        voice.TALK.update(process=None, where="", why="", spoke=False, tired=False, drain=None)

    def _engine(self, fake):
        voice.speak_ready = lambda: True
        subprocess.Popen = lambda *a, **k: fake
        return fake

    def test_a_phrase_comes_back_with_its_audio(self):
        fake = self._engine(FakeProcess(answers=[
            json.dumps({"ok": True, "wav": "C:/tmp/1.wav", "seconds": 2.4}) + "\n"]))
        said = voice.say("Buenos días, Gabriel.")
        self.assertEqual(said["wav"], "C:/tmp/1.wav")
        self.assertEqual(said["where"], "cuda")
        # El texto viaja como JSON por la entrada, nunca por la linea de ordenes.
        self.assertEqual(json.loads(fake.written[0])["text"], "Buenos días, Gabriel.")

    def test_the_process_is_reused_not_restarted(self):
        fake = self._engine(FakeProcess(answers=[
            json.dumps({"ok": True, "wav": "a.wav"}) + "\n",
            json.dumps({"ok": True, "wav": "b.wav"}) + "\n"]))
        starts = []
        subprocess.Popen = lambda *a, **k: (starts.append(1), fake)[1]
        voice.say("una")
        voice.say("dos")
        self.assertEqual(len(starts), 1)   # Cargar el modelo se paga una vez.

    def test_without_the_natural_voice_it_falls_back(self):
        voice.speak_ready = lambda: False
        self.assertIsNone(voice.say("hola"))
        self.assertIn("no está instalada", voice.speak_state()["why"])

    def test_a_failed_phrase_does_not_kill_the_voice(self):
        self._engine(FakeProcess(answers=[
            json.dumps({"ok": False, "why": "RuntimeError"}) + "\n"]))
        self.assertIsNone(voice.say("hola"))
        self.assertTrue(voice.speak_state()["alive"])

    def test_a_dead_engine_is_reported_not_hidden(self):
        self._engine(FakeProcess(boot=["ALPHA_WHY no hay torch\n"]))
        self.assertIsNone(voice.say("hola"))
        self.assertIn("torch", voice.speak_state()["why"])

    def test_empty_text_asks_for_nothing(self):
        fake = self._engine(FakeProcess())
        self.assertIsNone(voice.say("   "))
        self.assertEqual(fake.written, [])

    def test_closing_alpha_buries_the_process(self):
        fake = self._engine(FakeProcess(answers=[
            json.dumps({"ok": True, "wav": "a.wav"}) + "\n"]))
        voice.say("hola")
        self.assertTrue(voice.stop_speaking())
        self.assertTrue(fake.closed and fake.waited)
        self.assertFalse(voice.speak_state()["alive"])

    def test_stopping_twice_is_harmless(self):
        self.assertFalse(voice.stop_speaking())


class BootTests(unittest.TestCase):
    """Arrancar el motor: lo que tarda y lo que se le dice al usuario."""

    def setUp(self):
        voice.TALK.update(process=None, where="", why="", spoke=False, tired=False)
        self.old_popen, self.old_ready = subprocess.Popen, voice.speak_ready
        voice.speak_ready = lambda: True

    def tearDown(self):
        subprocess.Popen = self.old_popen
        voice.speak_ready = self.old_ready
        _settle()
        voice.TALK.update(process=None, where="", why="", spoke=False, tired=False, drain=None)

    def test_a_silent_engine_does_not_spin_for_ninety_seconds(self):
        # Un motor que sigue vivo pero deja de hablar tenia a ALPHA leyendo
        # lineas vacias hasta agotar la espera, con el procesador al maximo.
        import time as clock
        fake = FakeProcess(boot=[])
        subprocess.Popen = lambda *a, **k: fake
        began = clock.monotonic()
        self.assertFalse(voice.start_speaking())
        self.assertLess(clock.monotonic() - began, 2)
        self.assertTrue(fake.killed)

    def test_it_says_where_it_is_running(self):
        subprocess.Popen = lambda *a, **k: FakeProcess(boot=["ALPHA_SPEAK_READY cpu\n"])
        self.assertTrue(voice.start_speaking())
        self.assertEqual(voice.speak_state()["where"], "cpu")

    def test_it_cannot_be_launched_if_python_is_missing(self):
        def refuse(*a, **k):
            raise OSError("no existe")
        subprocess.Popen = refuse
        self.assertFalse(voice.start_speaking())
        self.assertIn("No arranca", voice.speak_state()["why"])


class ArranqueConRelojTests(unittest.TestCase):
    """Un motor que se cuelga callado al arrancar no deja a ALPHA esperando para siempre.

    La lectura de sus avisos no tenia reloj: si el motor se quedaba parado
    cargando en la grafica, quien arrancaba la voz no volvia nunca, y toda
    frase posterior se quedaba detras, esperando el cerrojo.
    """

    def setUp(self):
        limpio = dict(process=None, where="", why="", spoke=False, tired=False, room=None, warm=None)
        voice.TALK.update(limpio)
        self.old_popen, self.old_ready = subprocess.Popen, voice.speak_ready
        voice.speak_ready = lambda: True
        self.limpio = limpio

    def tearDown(self):
        subprocess.Popen = self.old_popen
        voice.speak_ready = self.old_ready
        _settle()
        voice.TALK.update(self.limpio, drain=None)

    def _colgado(self, boot):
        class Colgado(FakeProcess):
            def __init__(self):
                super().__init__(boot=boot)
                self.muerto = threading.Event()

            def readline(self):
                if self.boot:
                    return self.boot.pop(0)
                self.muerto.wait(5)                # callado hasta que lo matan
                return ""

            def kill(self):
                self.killed = True
                self.muerto.set()
        return Colgado()

    def test_a_hung_engine_is_killed_says_where_it_stopped_and_is_not_retried(self):
        fake = self._colgado(["ALPHA_STEP MODEL\n", "ALPHA_STEP WARM\n"])
        lanzados = []
        subprocess.Popen = lambda *a, **k: lanzados.append(1) or fake
        began = time.monotonic()
        with mock.patch.object(voice, "WAIT", 0.2):
            self.assertFalse(voice.start_speaking())
        self.assertLess(time.monotonic() - began, 3)
        self.assertTrue(fake.killed)
        self.assertIn("diciendo la primera frase en la grafica", voice.speak_state()["why"])
        self.assertTrue(voice.TALK["tired"])
        # Y la siguiente frase no vuelve a esperar: habla la ventana, ya.
        self.assertIsNone(voice.say("hola"))
        self.assertEqual(len(lanzados), 1, "volvio a arrancar un motor que se cuelga")

    def test_an_engine_that_closes_by_itself_is_not_a_hung_one(self):
        subprocess.Popen = lambda *a, **k: FakeProcess(boot=["ALPHA_STEP MODEL\n"])
        self.assertFalse(voice.start_speaking())
        self.assertIn("se ha cerrado al arrancar", voice.speak_state()["why"])
        self.assertFalse(voice.TALK["tired"], "un cierre se puede reintentar")

    def test_the_reason_the_engine_gives_is_kept(self):
        motivo = "La grafica solo tiene 812 MB libres de 8192 y la voz necesita unos 3700."
        subprocess.Popen = lambda *a, **k: FakeProcess(boot=["ALPHA_STEP MODEL RuntimeError\n", "ALPHA_WHY " + motivo + "\n"])
        self.assertFalse(voice.start_speaking())
        self.assertEqual(voice.speak_state()["why"], motivo)

    def test_warming_up_makes_the_first_phrase_a_warm_one(self):
        subprocess.Popen = lambda *a, **k: FakeProcess(
            boot=["ALPHA_STEP WARM\n", "ALPHA_WARM 2.4\n", "ALPHA_VRAM 5120 12288\n", "ALPHA_SPEAK_READY cuda\n"])
        self.assertTrue(voice.start_speaking())
        self.assertTrue(voice.TALK["spoke"], "tras calentar, la primera frase ya no paga el arranque")
        self.assertEqual(voice.TALK["warm"], 2.4)
        estado = voice.speak_state()
        self.assertEqual(estado["room"], [5120, 12288])
        self.assertFalse(estado["tight"])

    def test_a_card_left_almost_full_is_said(self):
        subprocess.Popen = lambda *a, **k: FakeProcess(
            boot=["ALPHA_WARM 9.0\n", "ALPHA_VRAM 120 8192\n", "ALPHA_SPEAK_READY cuda\n"])
        self.assertTrue(voice.start_speaking())
        self.assertTrue(voice.speak_state()["tight"])

    def test_without_waiting_a_loading_engine_is_not_waited_for(self):
        cargando = threading.Event()
        arrancados = []
        def lento():
            arrancados.append(1)
            cargando.wait(5)
        self.addCleanup(cargando.set)             # si algo falla, que el cerrojo no se quede cogido
        with mock.patch.object(voice, "_start_speaking", lento):
            # No hay motor: se pone a cargar para la proxima, y esta frase no espera.
            began = time.monotonic()
            self.assertIsNone(voice.say("hola", wait=False))
            for _ in range(100):
                if voice.loading_voice():
                    break
                time.sleep(0.01)
            self.assertTrue(voice.loading_voice())
            self.assertTrue(voice.speak_state()["loading"])
            # Sigue cargando: ni espera ni arranca otro.
            self.assertIsNone(voice.say("otra", wait=False))
            self.assertLess(time.monotonic() - began, 2)
            self.assertEqual(voice.speak_state()["why"], "", "cargar no es un fallo")
            cargando.set()
            for _ in range(200):
                if not voice.loading_voice():
                    break
                time.sleep(0.01)
        self.assertEqual(arrancados, [1])

    def test_without_waiting_a_living_engine_is_asked(self):
        fake = FakeProcess(boot=[], answers=[json.dumps({"ok": True, "wav": "AAA", "seconds": 1.2, "took": 0.8}) + "\n"])
        voice.TALK.update(process=fake, where="cuda")
        dicho = voice.say("hola", wait=False)
        self.assertEqual((dicho["wav"], dicho["took"]), ("AAA", 0.8))


class DescansoTests(unittest.TestCase):
    """Tras un rato sin hablar, la voz suelta la grafica; al hablarle, vuelve.

    Son mas de 3 GB de tarjeta. Ocupados mientras se conversa, bien; ocupados
    toda la tarde porque ALPHA esta abierta, no.
    """

    def setUp(self):
        limpio = dict(process=None, where="", why="", spoke=False, tired=False, room=None, warm=None, rested=False)
        voice.TALK.update(limpio)
        voice.forget_rest()
        self.addCleanup(lambda: (voice.forget_rest(), voice.TALK.update(limpio, drain=None)))

    def _espera(self, cosa, veces=200):
        for _ in range(veces):
            if cosa():
                return True
            time.sleep(0.01)
        return False

    def test_after_the_rest_time_the_engine_is_stopped_and_it_is_not_a_failure(self):
        fake = FakeProcess(boot=[])
        voice.TALK.update(process=fake, where="cuda", spoke=True)
        voice.rest_after(0.05)
        self.assertTrue(self._espera(lambda: voice.TALK["process"] is None), "no solto la grafica")
        self.assertTrue(fake.closed or fake.killed)
        estado = voice.speak_state()
        self.assertTrue(estado["rested"])
        self.assertEqual(estado["why"], "", "descansar no es fallar")
        self.assertFalse(voice.TALK["tired"], "tras descansar tiene que poder volver")

    def test_speaking_again_puts_the_rest_off(self):
        fake = FakeProcess(boot=[])
        voice.TALK.update(process=fake, where="cuda", spoke=True)
        voice.rest_after(0.15)
        time.sleep(0.08)
        voice.rest_after(0.15)                    # se ha vuelto a hablar: el reloj empieza otra vez
        time.sleep(0.1)
        self.assertIs(voice.TALK["process"], fake, "se durmio aunque se le acababa de hablar")
        self.assertTrue(self._espera(lambda: voice.TALK["process"] is None))

    def test_it_does_not_stop_in_the_middle_of_a_phrase(self):
        fake = FakeProcess(boot=[])
        voice.TALK.update(process=fake, where="cuda", spoke=True)
        with mock.patch.object(voice, "REST", 0.05):
            with voice.TALK_TURN:                 # hay una frase a medias
                voice.rest_after(0.02)
                time.sleep(0.12)
                self.assertIs(voice.TALK["process"], fake, "paro el motor con una frase a medias")
            self.assertTrue(self._espera(lambda: voice.TALK["process"] is None), "no lo volvio a mirar despues")

    def test_after_resting_the_next_phrase_reloads_without_making_anyone_wait(self):
        voice.TALK.update(rested=True)
        cargas = []
        with mock.patch.object(voice, "warm_voice", lambda: cargas.append(1)):
            self.assertIsNone(voice.say("hola", wait=False))
        self.assertEqual(cargas, [1])

    def test_resting_waits_for_the_engine_to_be_gone_before_anyone_loads_another(self):
        """Dos motores a la vez no caben en la tarjeta: el nuevo no arranca hasta que el viejo se ha ido."""
        orden = []

        class Lento(FakeProcess):
            def kill(self):
                orden.append("matar")
                self.killed = True

            def wait(self, timeout=0):
                time.sleep(0.15)                  # tarda en irse
                orden.append("se fue")

        voice.TALK.update(process=Lento(boot=[]), where="cuda", spoke=True)
        with mock.patch.object(voice, "_start_speaking", lambda: orden.append("arranca otro") or True), \
             mock.patch.object(voice, "speak_ready", lambda: True):
            voice.rest_after(0.01)
            self.assertTrue(self._espera(lambda: "matar" in orden))
            # Llega una frase justo ahora: no espera, y no arranca otro mientras el viejo se va.
            self.assertIsNone(voice.say("hola", wait=False))
            self.assertTrue(self._espera(lambda: "se fue" in orden))
            self.assertNotIn("arranca otro", orden[:orden.index("se fue")])
            self.assertTrue(self._espera(lambda: voice.speak_state()["rested"]))
            self.assertFalse(voice.speak_state()["loading"], "descansar no es cargar")
            # La siguiente si lo arranca.
            self.assertIsNone(voice.say("otra", wait=False))
            self.assertTrue(self._espera(lambda: "arranca otro" in orden))

    def test_closing_while_the_engine_is_still_loading_kills_it_and_is_not_a_failure(self):
        """Cerrar ALPHA con la voz a medio cargar dejaba el motor vivo, ocupando la tarjeta."""
        class Cargando(FakeProcess):
            def __init__(self):
                super().__init__(boot=["ALPHA_STEP MODEL\n"])
                self.muerto = threading.Event()

            def readline(self):
                if self.boot:
                    return self.boot.pop(0)
                self.muerto.wait(5)
                return ""

            def kill(self):
                self.killed = True
                self.muerto.set()

        fake = Cargando()
        with mock.patch.object(subprocess, "Popen", lambda *a, **k: fake), \
             mock.patch.object(voice, "speak_ready", lambda: True):
            hilo = threading.Thread(target=voice.start_speaking, daemon=True)
            hilo.start()
            self.assertTrue(self._espera(lambda: voice.TALK.get("starting") is fake))
            self.assertTrue(voice.speak_state()["loading"])
            voice.stop_speaking()
            hilo.join(3)
        self.assertFalse(hilo.is_alive(), "quien arrancaba la voz se quedo esperando")
        self.assertTrue(fake.killed, "el motor a medio cargar sobrevivio al cierre")
        self.assertEqual(voice.speak_state()["why"], "", "pararlo nosotros no es un fallo")
        self.assertFalse(voice.TALK["tired"])
        self.assertIsNone(voice.TALK["starting"])

    def test_closing_forgets_the_rest(self):
        voice.rest_after(30)
        self.assertIsNotNone(voice.RESTING["timer"])
        voice.forget_rest()
        self.assertIsNone(voice.RESTING["timer"])


class DrainTests(unittest.TestCase):
    """Vaciar stderr. Sin esto el motor se bloquea escribiendo y ALPHA enmudece."""

    def setUp(self):
        voice.TALK.update(process=None, where="", why="", spoke=False, tired=False, drain=None)
        self.old_popen, self.old_ready = subprocess.Popen, voice.speak_ready
        voice.speak_ready = lambda: True

    def tearDown(self):
        subprocess.Popen = self.old_popen
        voice.speak_ready = self.old_ready
        _settle()
        voice.TALK.update(process=None, where="", why="", spoke=False, tired=False, drain=None)

    def test_the_progress_bar_is_turned_off_when_launching(self):
        seen = {}

        def spy(*args, **kw):
            seen.update(kw)
            return FakeProcess()

        subprocess.Popen = spy
        voice.start_speaking()
        self.assertEqual(seen["env"]["TQDM_DISABLE"], "1")

    def test_stderr_is_read_once_it_is_up(self):
        chatty = FakeProcess()
        noisy = ["ALPHA_WHY una frase rara\n"]
        chatty.__class__.__iter__ = lambda self: iter(noisy)
        subprocess.Popen = lambda *a, **k: chatty
        self.assertTrue(voice.start_speaking())
        voice.TALK["drain"].join(timeout=2)
        self.assertIn("frase rara", voice.speak_state()["why"])


class TorchVersionTests(unittest.TestCase):
    """Qué PyTorch pide el motor de voz.

    chatterbox-tts fija la versión al dedillo. Si el instalador trae primero el
    torch más nuevo del índice de CUDA, pip lo tira después para poner la
    versión fijada desde PyPI, que en Windows es la de procesador: gigas
    tirados y una voz lenta sin que nada lo diga.
    """

    def _said(self, torch, audio):
        from sentidos import torchver
        with mock.patch.object(torchver, "installed", lambda: (torch, audio)):
            with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                code = torchver.main()
        return code, out.getvalue().strip()

    def test_it_says_the_versions_and_which_build(self):
        self.assertEqual(self._said("2.6.0", "2.6.0"), (0, "2.6.0 2.6.0 cpu"))

    def test_a_graphics_build_says_so(self):
        # Sin esto el instalador rehacía el paso cada vez, y pip contestaba
        # «already satisfied» dejando el de procesador puesto.
        self.assertEqual(self._said("2.6.0+cu126", "2.6.0+cu126"),
                         (0, "2.6.0 2.6.0 cu126"))

    def test_with_nothing_installed_it_fails_instead_of_printing_half(self):
        # El instalador lee esa línea con set /p: media línea le daría una
        # versión vacía y pip instalaría cualquier cosa.
        from sentidos import torchver
        with mock.patch.object(torchver, "installed", lambda: ("2.6.0", "")):
            with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                self.assertEqual(torchver.main(), 1)
        self.assertEqual(out.getvalue(), "")


class PhraseClockTests(unittest.TestCase):
    """Una frase que no vuelve colgaba el turno para siempre.

    `say()` escribía la frase y hacía `readline()`, que espera sin límite. En
    el procesador una frase tarda decenas de segundos, así que esto no es una
    formalidad: `PHRASE` estaba declarado y no se usaba en ninguna parte.
    """

    def setUp(self):
        from sentidos import voice
        self.voice = voice
        voice.TALK.update(spoke=False, tired=False)
        self.addCleanup(voice.TALK.update, dict(voice.TALK))

    def _engine(self, answer, killed):
        class Fake:
            def __init__(self):
                self.stdin = io.StringIO()
                lines = io.StringIO(answer)
                self.stdout = SimpleNamespace(
                    readline=lambda: con_numero(lines.readline(), voice.TALK))
            def kill(self):
                killed.append(True)
            def poll(self):
                return None
        return Fake()

    def _say(self, answer, wait=0.05):
        killed = []
        self.voice.TALK.update(process=self._engine(answer, killed),
                               where="cpu", why="")
        with mock.patch.object(self.voice, "start_speaking", lambda: True):
            with mock.patch.object(self.voice, "PHRASE", wait):
                out = self.voice.say("hola")
        return out, killed

    def test_a_phrase_that_never_comes_back_kills_the_engine(self):
        out, killed = self._say("")        # readline() devuelve vacío: no contestó
        self.assertIsNone(out, "sin audio se usa la voz del navegador")
        self.assertTrue(self.voice.TALK["why"], "se calló el motivo")

    def test_on_the_processor_the_reason_names_the_wait(self):
        self._say("")
        self.assertIn("segundos", self.voice.TALK["why"])

    def test_a_phrase_that_does_come_back_is_not_killed(self):
        out, killed = self._say(json.dumps({"ok": True, "wav": "AAA", "seconds": 1.2}) + "\n")
        self.assertEqual(out["wav"], "AAA")
        self.assertEqual(killed, [], "mató un motor que sí contestó")

    def test_the_clock_is_a_real_number_of_seconds(self):
        # Declararlo y no usarlo fue el fallo. Que siga siendo usable.
        self.assertGreater(self.voice.PHRASE, 0)
        self.assertLess(self.voice.PHRASE, 300)


class WarmTests(unittest.TestCase):
    """La voz se calienta al abrir ALPHA.

    Cargar el modelo son decenas de segundos y se pagaban en la PRIMERA frase.
    Esa frase salía por la voz de Windows, y como la ventana se rendía tras un
    fallo, se quedaba con ella hasta recargar: de ahí el F5 de cada arranque.
    """

    def test_it_does_not_make_anyone_wait(self):
        from sentidos import voice
        lento = threading.Event()
        with mock.patch.object(voice, "speak_ready", lambda: True):
            with mock.patch.object(voice, "start_speaking", lento.wait):
                began = time.monotonic()
                self.assertTrue(voice.warm_voice())
                self.assertLess(time.monotonic() - began, 0.5,
                                "calentar la voz bloqueó el arranque de ALPHA")
        lento.set()

    def test_without_the_voice_installed_it_does_nothing(self):
        from sentidos import voice
        arrancado = []
        with mock.patch.object(voice, "speak_ready", lambda: False):
            with mock.patch.object(voice, "start_speaking",
                                   lambda: arrancado.append(True)):
                self.assertFalse(voice.warm_voice())
        self.assertEqual(arrancado, [], "arrancó un motor que no está")

    def test_it_really_starts_the_engine(self):
        from sentidos import voice
        arrancado = threading.Event()
        with mock.patch.object(voice, "speak_ready", lambda: True):
            with mock.patch.object(voice, "start_speaking", arrancado.set):
                voice.warm_voice()
        self.assertTrue(arrancado.wait(2), "no llegó a arrancar la voz")


class NoSilentFailureTests(unittest.TestCase):
    """Ningún fallo al hablar puede quedarse sin motivo.

    En MOONBIM el informe dijo «No ha salido audio.» y nada más: el único
    camino de `say()` que devolvía None sin apuntar por qué. El dato que
    faltaba —63,6 segundos— estaba en el JSON, no en el mensaje.
    """

    def setUp(self):
        voice.TALK.update(process=None, where="", why="", spoke=False, tired=False)
        self.addCleanup(voice.TALK.update, process=None, where="", why="")

    def _engine(self, answers):
        """Un motor de mentira que contesta lo que se le diga."""
        class Fake:
            def __init__(self):
                self.lines = list(answers)
                self.stdin = SimpleNamespace(write=lambda text: None,
                                             flush=lambda: None)
                self.stdout = SimpleNamespace(readline=self._next)
                self.stderr = SimpleNamespace(readline=lambda: "",
                                              read=lambda: "",
                                              __iter__=lambda s: iter(()))

            def _next(inner):
                return con_numero(inner.lines.pop(0), voice.TALK) if inner.lines else ""

            def poll(self):
                return None

            def kill(self):
                pass

        return Fake()

    def test_a_line_from_a_library_is_skipped_and_the_phrase_is_still_said(self):
        # Lo que pasaba de verdad: el motor de voz escribe esta línea al cargar,
        # por el mismo sitio que las respuestas. La primera frase salía muda.
        voice.TALK.update(process=self._engine([
            "loaded PerthNet (Implicit) at step 250,000\n",
            json.dumps({"ok": True, "wav": "uno.wav", "seconds": 1}) + "\n"]), where="cuda")
        self.assertEqual(voice.say("Sí, te escucho bien.")["wav"], "uno.wav")
        self.assertEqual(voice.TALK["why"], "")

    def test_an_answer_to_an_older_phrase_is_never_played_for_this_one(self):
        # Y lo que venía después: la respuesta de la frase anterior se quedaba en
        # la tubería y sonaba con la siguiente. La voz iba una frase por detrás.
        voice.TALK["asked"] = 7
        voice.TALK.update(process=self._engine([
            json.dumps({"ok": True, "id": 7, "wav": "la-de-antes.wav", "seconds": 1}) + "\n",
            json.dumps({"ok": True, "id": 8, "wav": "la-de-ahora.wav", "seconds": 1}) + "\n"]),
            where="cuda")
        self.assertEqual(voice.say("Son las cinco y diez.")["wav"], "la-de-ahora.wav")

    def test_something_that_is_not_json_says_what_came_back(self):
        # Una biblioteca que escribe por donde no debe, o media línea de un
        # proceso al que se mató a mitad.
        voice.TALK.update(process=self._engine(["loaded PerthNet at step 250000\n"]),
                          where="cuda")
        self.assertIsNone(voice.say("hola"))
        why = voice.TALK["why"]
        self.assertTrue(why, "se perdió el motivo")
        self.assertIn("PerthNet", why, "no dice qué llegó")

    def test_an_engine_that_goes_quiet_says_how_long_it_waited(self):
        voice.TALK.update(process=self._engine([]), where="cpu")
        self.assertIsNone(voice.say("hola"))
        self.assertIn(str(voice.PHRASE), voice.TALK["why"])
        self.assertIn("cpu", voice.TALK["why"], "no dice dónde hablaba")

    def test_a_phrase_gets_longer_than_a_minute(self):
        # Estuvo en 60 y en MOONBIM una frase tardó 63,6: con la gráfica llena
        # la voz cae al procesador, donde una frase son decenas de segundos.
        self.assertGreaterEqual(voice.PHRASE, 120)

    def test_every_way_of_failing_leaves_a_reason(self):
        """Recorre el código: ningún `return None` sin apuntar el motivo."""
        import re
        from pathlib import Path
        source = Path(voice.__file__).read_text(encoding="utf-8")
        cuerpo = source[source.index("def say("):source.index("def stop_speaking(")]
        # Vale apuntarlo aqui, o delegar en start_speaking(), que apunta el
        # suyo en cada salida y tiene sus propias pruebas. Y una frase vacia no
        # es un fallo: no hay nada que explicar.
        # Ni lo es que el motor aun este cargando cuando no se quiere esperar:
        # habla la ventana mientras, y eso no es un fallo que explicar.
        excusas = r'TALK\[.why.\]|why=|start_speaking\(\)|not text|loading_voice\(\)'
        for trozo in cuerpo.split("return None")[:-1]:
            ultimas = [line for line in trozo.splitlines()[-12:] if line.strip()]
            self.assertTrue(any(re.search(excusas, line) for line in ultimas),
                            "un return None sin motivo tras:\n" + "\n".join(ultimas[-4:]))


class NoEsperaDosVecesTests(unittest.TestCase):
    """Una voz colgada se espera una vez, no en cada frase.

    En el PC la respuesta salía escrita y luego venían tres minutos de silencio
    por frase: 192 segundos para decir «Hola, y adiós».
    """

    def setUp(self):
        voice.TALK.update(process=None, where="", why="", spoke=False, tired=False)
        self.addCleanup(lambda: voice.TALK.update(process=None, where="", why="", spoke=False, tired=False))

    def _motor(self, lineas):
        vivo = iter(lineas)
        return SimpleNamespace(stdin=io.StringIO(), kill=lambda: None, poll=lambda: None,
                               stdout=SimpleNamespace(readline=lambda: con_numero(next(vivo, ""), voice.TALK)))

    def test_on_the_graphics_card_the_first_phrase_waits_a_minute_not_three(self):
        self.assertLessEqual(voice.PHRASE_COLD_GPU, 60)
        self.assertLess(voice.PHRASE_WARM, voice.PHRASE_COLD_GPU + 1)
        voice.TALK.update(process=self._motor([]), where="cuda")
        with mock.patch.object(voice, "start_speaking", lambda: True):
            self.assertIsNone(voice.say("hola"))
        self.assertIn(str(voice.PHRASE_COLD_GPU), voice.TALK["why"])

    def test_after_hanging_once_it_is_not_asked_again_this_session(self):
        arranques = []
        voice.TALK.update(process=self._motor([]), where="cuda")
        with mock.patch.object(voice, "start_speaking", lambda: arranques.append(1) or True):
            self.assertIsNone(voice.say("uno"))
            self.assertIsNone(voice.say("dos"))
            self.assertIsNone(voice.say("tres"))
        self.assertEqual(arranques, [1], "volvió a esperar al motor colgado en cada frase")
        self.assertTrue(voice.TALK["why"], "se calló el motivo")

    def test_closing_alpha_gives_the_voice_another_chance(self):
        voice.TALK.update(tired=True, spoke=True)
        voice.stop_speaking()
        self.assertFalse(voice.TALK["tired"] or voice.TALK["spoke"])

    def test_once_it_has_spoken_a_phrase_gets_less_time(self):
        buena = json.dumps({"ok": True, "wav": "x.wav", "seconds": 1})
        voice.TALK.update(process=self._motor([buena + "\n"]), where="cuda")
        relojes = []
        real = voice.threading.Timer
        with mock.patch.object(voice, "start_speaking", lambda: True), \
                mock.patch.object(voice.threading, "Timer", lambda s, f: relojes.append(s) or real(s, f)):
            voice.say("uno")
            voice.TALK.update(process=self._motor([buena + "\n"]))
            voice.say("dos")
        self.assertEqual(relojes, [voice.PHRASE_COLD_GPU, voice.PHRASE_WARM])


class AlAbrirTests(unittest.TestCase):
    """La voz se carga al abrir ALPHA. Quien pide una frase con la carga a medias
    tiene que ESPERARLA, no arrancar otro motor.

    En el PC pasaba justo eso: dos motores de 3,5 GB cargando a la vez en la
    tarjeta, la primera frase tardando mucho y saliendo sin voz.
    """

    def setUp(self):
        voice.TALK.update(process=None, where="", why="", spoke=False, tired=False)
        self.addCleanup(lambda: voice.TALK.update(process=None, where="", why="", spoke=False, tired=False))
        self.addCleanup(_settle)

    def test_a_phrase_that_arrives_while_loading_waits_instead_of_loading_again(self):
        arrancados, cargando = [], threading.Event()

        class Lento(FakeProcess):
            def readline(self):
                if self.boot:
                    cargando.set()
                    time.sleep(0.3)               # lo que tarda en cargar el modelo
                return super().readline()

        def popen(*a, **k):
            arrancados.append(1)
            return Lento(answers=[json.dumps({"ok": True, "wav": "x.wav", "seconds": 1}) + "\n"])
        with mock.patch.object(voice, "speak_ready", return_value=True), \
                mock.patch.object(subprocess, "Popen", popen):
            calentando = threading.Thread(target=voice.start_speaking)
            calentando.start()
            self.assertTrue(cargando.wait(2))
            dicho = voice.say("Hola, ya estoy aquí.")   # llega con la carga a medias
            calentando.join(2)
        self.assertEqual(len(arrancados), 1, "arrancó un segundo motor de voz")
        self.assertEqual(dicho["wav"], "x.wav")

    def test_two_phrases_at_once_do_not_mix_their_answers(self):
        dentro, a_la_vez = [0], []

        class Estricto(FakeProcess):
            def write(self, text):
                dentro[0] += 1
                a_la_vez.append(dentro[0])
                time.sleep(0.05)
                super().write(text)

            def readline(self):
                if self.boot:
                    return self.boot.pop(0)
                dentro[0] -= 1
                return con_numero(json.dumps({"ok": True, "wav": "x.wav", "seconds": 1}) + "\n", voice.TALK)
        with mock.patch.object(voice, "speak_ready", return_value=True), \
                mock.patch.object(subprocess, "Popen", lambda *a, **k: Estricto()):
            hilos = [threading.Thread(target=voice.say, args=(f"Frase número {n}.",)) for n in range(4)]
            for h in hilos:
                h.start()
            for h in hilos:
                h.join(5)
        self.assertEqual(max(a_la_vez), 1, "dos frases escribieron a la vez por la misma tubería")

    def test_a_phrase_that_fails_keeps_its_reason_and_a_good_one_clears_it(self):
        respuestas = [json.dumps({"ok": False, "why": "RuntimeError: CUDA out of memory"}) + "\n",
                      json.dumps({"ok": True, "wav": "x.wav", "seconds": 1}) + "\n"]
        with mock.patch.object(voice, "speak_ready", return_value=True), \
                mock.patch.object(subprocess, "Popen", lambda *a, **k: FakeProcess(answers=respuestas)):
            self.assertIsNone(voice.say("Primera frase."))
            self.assertIn("CUDA out of memory", voice.speak_state()["why"])
            self.assertIsNotNone(voice.say("Segunda frase."))
            self.assertEqual(voice.speak_state()["why"], "")


class OidoAlAbrirTests(unittest.TestCase):
    def test_the_ear_is_started_under_a_lock(self):
        # Mientras un hilo lo carga, otro que pregunta espera a que acabe.
        orden = []

        def lento(device):
            orden.append("empieza")
            time.sleep(0.2)
            orden.append("acaba")
            return True
        with mock.patch.object(voice, "_start_hearing", lento):
            hilos = [threading.Thread(target=voice.start_hearing, args=("cuda",)) for _ in range(2)]
            for h in hilos:
                h.start()
            for h in hilos:
                h.join(3)
        self.assertEqual(orden, ["empieza", "acaba", "empieza", "acaba"])
