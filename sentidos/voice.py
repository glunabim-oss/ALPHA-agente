"""Puente con el intérprete aislado de voz. El audio solo viaja por stdin."""
import os
from pathlib import Path
import queue
import re
import json
import subprocess
import threading
import time

from .contracts import Problem



def liv_home(base=None):
    """La carpeta de LIV: GELA\\LIV, o la de antes (GELA\\ALPHA) si es la que hay en este PC.

    La misma cuenta que nucleo.lugar.casa: quien ya tenia el oido y la voz instalados con
    el nombre anterior los conserva, sin mover ni volver a bajar nada.
    """
    base = Path(base or os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share") / "GELA"
    new, old = base / "LIV", base / "ALPHA"
    return old if old.is_dir() and not new.is_dir() else new


ROOT = liv_home()
PYVOICE = ROOT / "voz" / "Scripts" / "python.exe"
WORKER = Path(__file__).with_name("audio.py")
TALKER = Path(__file__).with_name("speak.py")
SPEAK_READY = ROOT / "voz-natural" / "listo"   # Lo deja el instalador.
FAILURES = {
    "IMPORT": "No se pudieron cargar las bibliotecas de voz. Revisa el entorno de ACTIVAR_AUDIO.cmd.",
    "MODEL": "Whisper no pudo abrir el modelo local. Comprueba que terminó ACTIVAR_AUDIO.cmd.",
    "DECODE": "No se pudo decodificar el audio. Prueba un WAV PCM o vuelve a grabar.",
    "SHORT": "La grabación es muy corta. Habla durante unos segundos antes de detenerla.",
    "SILENCE": "La entrada es casi silenciosa. Revisa el dispositivo y el volumen del micrófono.",
    "INFER": "Whisper no pudo transcribir. Prueba una frase corta con memoria disponible.",
    "OUTPUT": "No se pudo recuperar el texto de Whisper.",
    "MEMORY": "No hay memoria suficiente. Cierra programas o divide el audio en tramos.",
}
ERROR_TYPES = {"ImportError", "ModuleNotFoundError", "RuntimeError", "TypeError",
               "FileNotFoundError", "ValueError", "PermissionError", "MemoryError",
               "InvalidDataError", "OSError", "AttributeError", "EOFError", "IndexError"}


# Donde corre Whisper. Se decide probando una vez y se recuerda, porque un
# CUDA a medias puede tumbar el proceso en cada frase.
DEVICE = ROOT / "whisper-small" / "motor"
# SHORT y SILENCE no son culpa del motor: son la grabacion.
NOT_THE_ENGINE = (2,)


# Por que se replegó. Sin esto el repliegue es silencioso: LIV funciona,
# pero nadie puede saber que le falto a la grafica.
WHY = ROOT / "whisper-small" / "motor-motivo"


def fallback_reason():
    try:
        return WHY.read_text(encoding="utf-8").strip()[:300] or None
    except OSError:
        return None


# En que se fue la ultima transcripcion. Diagnostico: si se pierde, da igual.
LAST_VOICE = {}
# Las etapas en el orden en que ocurren, y que se hace en cada una. No todas
# aparecen siempre: una prueba no tiene audio que leer.
LEGS = (("IMPORT", "cargar las bibliotecas"), ("DECODE", "leer el audio"),
        ("MODEL", "cargar el modelo"), ("INFER", "transcribir"), ("OUTPUT", None))
KINDS = {"--probar": "prueba", "--dictar": "dictado"}


def legs(stderr: bytes, total_ms: int) -> dict:
    """Los tramos de un proceso de voz, a partir de sus marcas de reloj.

    Cada marca es el reloj al empezar esa etapa, asi que un tramo es la resta
    de dos. Lo que el padre midio de mas es arrancar Python: ese tiempo existe
    y se cobra, aunque el proceso no lo vea.
    """
    clock = {}
    for line in stderr.decode("utf-8", "replace").splitlines():
        if line.startswith("LIV_MS"):
            parts = line.split()
            if len(parts) == 3 and parts[2].isdigit():
                clock.setdefault(parts[1], int(parts[2]))
    if "IMPORT" not in clock:
        return {}
    out = {"total_ms": total_ms, "startup_ms": max(0, total_ms - max(clock.values()))}
    # Emparejar etapas fijas perdia tiempo cuando una faltaba. Se emparejan las
    # que hay, en orden, y asi los tramos suman siempre el total.
    seen = [(stage, name) for stage, name in LEGS if stage in clock]
    for (stage, name), (following, _) in zip(seen, seen[1:]):
        out[name] = max(0, clock[following] - clock[stage])
    return out


def last_voice() -> dict:
    return dict(LAST_VOICE)


def explain(result):
    """La etapa en que murio, lo que dijo, y cuantas carpetas de CUDA habia.

    Ese ultimo numero separa dos causas que se parecen: que las bibliotecas no
    esten donde se buscan, y que esten pero no carguen.
    """
    problem = worker_failure(result)
    said = picked = None
    found = "?"
    for line in result.stderr.decode("utf-8", "replace").splitlines():
        if line.startswith("LIV_WHY"):
            said = line[len("LIV_WHY"):].strip()
        elif line.startswith("LIV_CUDA_DIRS"):
            found = line.split()[-1]
        elif line.strip() and not line.startswith("LIV_STEP"):
            picked = line.strip()
    return f"[{problem.code}] {said or picked or problem.args[0]} " \
           f"(carpetas de CUDA encontradas: {found})"


def chosen_device():
    try:
        said = DEVICE.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return said if said in ("cuda", "cpu") else None


def remember_device(name):
    try:
        DEVICE.write_text(name, encoding="utf-8")
    except OSError:
        pass  # Sin memoria del motor se vuelve a probar: lento, no roto.


def forget_device():
    """Volver a probar la grafica, por ejemplo tras instalar las bibliotecas."""
    for path in (DEVICE, WHY):
        try:
            path.unlink()
        except OSError:
            pass
    return {"ready": True}


def audio_ready():
    return PYVOICE.is_file() and (ROOT / "whisper-small" / "listo").is_file()


def worker_failure(result):
    # Nunca copiar stderr libre, que puede incluir rutas, nombres o contenido.
    markers = re.findall(rb"(?m)^LIV_STEP ([A-Z]+)(?: ([a-zA-Z]+))?\r?$", result.stderr)
    stage, kind = (s.decode("ascii") for s in markers[-1]) if markers else ("START", "")
    if stage not in FAILURES:
        stage = "START"
    detail = kind if kind in ERROR_TYPES else f"salida 0x{result.returncode & 0xffffffff:08X}"
    message = FAILURES.get(stage, "El proceso local de voz no pudo iniciarse.")
    return Problem(f"{message} ({detail})", "VOICE_" + stage, 422)


MARK = re.compile(r"(?m)^\[\d\d:\d\d:\d\d\]\s*")


def transcribe(data: bytes, *, dictate: bool = False) -> str:
    if not data:
        raise Problem("No llegó audio. Vuelve a grabar.", "VOICE_EMPTY")
    said = _run(data, "--dictar" if dictate else "")
    # Las marcas de tiempo solo sirven en un acta. En lo dictado y en lo hablado
    # acabarían en la pantalla, en la base y en lo que lee el modelo.
    return " ".join(MARK.sub("", said).split()) if dictate else said


def probe_voice() -> dict:
    """Ejercita la ruta local de inferencia sin abrir el micrófono."""
    said = _run(b"", "--probar")
    if not said.startswith("LIV_PROBE_OK"):
        raise Problem("El motor no confirmó la comprobación.", "VOICE_OUTPUT", 502)
    return {"ready": True, "device": said.split()[-1] if " " in said else "cpu",
            "why": fallback_reason(), "remembered": chosen_device()}


def _attempt(data: bytes, mode: str, device: str):
    command = [str(PYVOICE), "-I", str(WORKER)]
    if mode:
        command.append(mode)
    try:
        return subprocess.run(command, input=data, capture_output=True,
                              timeout=180 if mode else 1800,
                              env={**os.environ, "LIV_WHISPER_DEVICE": device,
                                   "LIV_OIDO": EAR_SIZE["size"]},
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        raise Problem("Se agotó el tiempo. Prueba un audio más corto.", "VOICE_TIMEOUT", 504) from None
    except OSError:
        raise Problem("No se pudo iniciar Python para voz.", "VOICE_START", 503) from None


# ── Un audio largo: una reunion ─────────────────────────────────────────
# No va por el oido vivo: ese contesta frases y tiene tres minutos por cada una.
# Aqui se arranca un proceso para el audio entero, que lo lee del archivo por
# tramos y va diciendo cada frase en cuanto la tiene.
LONG_STALL = 1800      # sin una linea nueva en media hora, se da por colgado
LONG_BEST = ("large-v3", "medium", "small")     # en la grafica, el que mejor entiende
LONG_LIGHT = ("small", "medium", "large-v3")    # en el procesador, el que acaba antes
TIMED = re.compile(r"^\[(\d\d):(\d\d):(\d\d)\]\s*(.*)$")
# Lo que Whisper «oye» en el silencio: frases de los subtitulos con que aprendio.
GHOSTS = re.compile(r"amara\.org|subt[ií]tulos? (realizados? |hechos? )?por|suscr[ií]bete|gracias por ver", re.I)


def long_ear(device: str) -> str:
    """El oido con que se transcribe una reunion: de los bajados, el mejor para donde va a correr."""
    here = ears_here()
    for size in (LONG_BEST if device == "cuda" else LONG_LIGHT):
        if size in here:
            return size
    return "small"


def _read_lines(stream, tag, box):
    try:
        for raw in iter(stream.readline, b""):
            box.put((tag, raw))
    except (OSError, ValueError):
        pass
    box.put((tag, None))


def _long_attempt(path, device, size, on_line, stopped):
    """Una pasada. Devuelve (codigo de salida, lineas dichas, lo escrito por la salida de errores)."""
    command = [str(PYVOICE), "-I", str(WORKER), "--archivo", str(path)]
    try:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE,
                                   env={**os.environ, "LIV_WHISPER_DEVICE": device, "LIV_OIDO": size},
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        raise Problem("No se pudo iniciar Python para voz.", "VOICE_START", 503) from None
    box, lines, errors, open_ends, last = queue.Queue(), [], [], 2, time.monotonic()
    for stream, tag in ((process.stdout, "out"), (process.stderr, "err")):
        threading.Thread(target=_read_lines, args=(stream, tag, box), daemon=True).start()
    try:
        while open_ends:
            if stopped and stopped():
                raise Problem("Se ha parado la transcripción.", "VOICE_STOPPED", 409)
            try:
                tag, raw = box.get(timeout=0.5)
            except queue.Empty:
                if time.monotonic() - last > LONG_STALL:
                    raise Problem("El oído de este PC lleva media hora sin avanzar. Se ha parado.",
                                  "VOICE_TIMEOUT", 504) from None
                continue
            last = time.monotonic()
            if raw is None:
                open_ends -= 1
                continue
            if tag == "err":
                errors.append(raw)
                found = re.match(rb"LIV_(AT|SECS) (\d+)", raw)
                if found and on_line:
                    on_line(found.group(1).decode("ascii").lower(), int(found.group(2)), "")
                continue
            text = raw.decode("utf-8", "replace").strip()
            found = TIMED.match(text)
            if not found or not found.group(4) or GHOSTS.search(found.group(4)):
                continue
            lines.append(text)
            if on_line:
                h, m, s = (int(found.group(n)) for n in (1, 2, 3))
                on_line("line", h * 3600 + m * 60 + s, text)
        return process.wait(), lines, b"".join(errors)
    finally:
        if process.poll() is None:
            process.kill()
        for stream in (process.stdout, process.stderr):
            try:
                stream.close()
            except OSError:
                pass


def transcribe_long(path, on_line=None, stopped=None) -> dict:
    """Transcribe un audio largo de un archivo, en este PC. Devuelve el texto, con la hora de
    cada frase, y con que se ha hecho.

    `on_line(que, segundo, texto)` se llama con cada frase («line»), con el punto por el
    que va («at») y con lo que dura el audio si el archivo lo dice («secs»).
    `stopped()` dice si hay que dejarlo.
    """
    if not audio_ready():
        raise Problem("Activa primero el motor con ACTIVAR_AUDIO.cmd.", "VOICE_MISSING", 409)
    known = chosen_device()
    device = known or "cuda"
    # El oido vivo y esta pasada no caben a la vez en una tarjeta justa: el vivo se retira.
    retire_hearing(force=True)
    size = long_ear(device)
    code, lines, errors = _long_attempt(path, device, size, on_line, stopped)
    if code and not known and code not in NOT_THE_ENGINE and not lines:
        # La grafica no ha arrancado: se apunta y se repite en el procesador, como con las frases.
        remember_device("cpu")
        device, size = "cpu", long_ear("cpu")
        code, lines, errors = _long_attempt(path, device, size, on_line, stopped)
    elif not code and not known:
        remember_device("cuda")
    if code:
        failure = worker_failure(subprocess.CompletedProcess([], code, b"", errors))
        if lines:
            # Se corto a medias: lo ya dicho no se tira, y se dice que falta.
            failure.partial = "\n".join(lines)
        raise failure
    if not lines:
        raise Problem("No se ha oído a nadie hablar en ese audio.", "VOICE_NO_SPEECH", 422)
    return {"text": "\n".join(lines), "device": device, "ear": size}


# ── El oido, vivo ────────────────────────────────────────────────────────────
# Medido en MOONBIM: de 1,4 s por frase, 1,07 s era preparacion (arrancar
# Python, cargar las bibliotecas y subir el modelo a la tarjeta) y solo 328 ms
# transcribir. Esa preparacion se paga UNA vez si el proceso vive.
#
# Lo que cuesta: el modelo se queda en la tarjeta. Whisper small ocupa poco al
# lado de Qwen, pero en una 3060 de 12 GB, con el modelo de la vista tambien
# cargado, el sitio no sobra. Por eso se retira solo tras un rato sin usarse.
HEAR = {"process": None, "where": "", "why": "", "used": 0.0}
STRAY = 40             # Lineas ajenas que se saltan buscando una respuesta antes de rendirse.
LIVING = {"on": True}          # Se puede apagar: lo decides tu, en Equipo.
HEAR_WAIT = 120        # Lo que se le da para cargar el modelo.
HEAR_PHRASE = 180      # Lo que se le da por frase.
IDLE = 300             # Tras cinco minutos sin hablarle, se retira y suelta la tarjeta.


class Ear:
    """El oido vivo, en una pieza.

    Va junto porque Engines ya tiene diez campos y esto son dos cosas de lo
    mismo: como esta y si lo quieres.
    """

    def state(self):
        return hear_state()

    def prefer(self, on: bool) -> bool:
        LIVING["on"] = bool(on)
        if not on:
            retire_hearing(force=True)      # Suelta la tarjeta ahora, no luego.
        return LIVING["on"]

    def size(self, size=None) -> str:
        return ear_size(size)

    def pull(self, size: str) -> dict:
        return pull_ear(size)

    def pull_state(self) -> dict:
        return ear_pull_state()

    def settle(self, size: str) -> str:
        """Al arrancar: usa el guardado si esta, y si no vuelve al pequeno.

        Un guardado que ya no este dejaria a LIV sin dictado nada mas abrir,
        y sin forma de arreglarlo desde dentro.
        """
        if size and ear_downloaded(size):
            return ear_size(size)
        return ear_size("small") if ear_downloaded("small") else EAR_SIZE["size"]

    def release(self) -> bool:
        """Suelta la tarjeta sin dejar de quererlo: vuelve en la siguiente frase."""
        return retire_hearing(force=True)


# Cual de los oidos quiere. Vive aqui porque lo leen el que arranca el proceso
# y el que lo cuenta en Equipo, y tener dos copias seria tener dos ajustes.
EAR_SIZE = {"size": "small"}


def ear_folder(size):
    """Donde vive un oido. Fuera de la funcion que lo carga porque hay que
    poder preguntar si esta ANTES de intentar cargarlo."""
    return liv_home(os.environ.get("LOCALAPPDATA") or str(Path.home())) / ("whisper-" + size)


def ear_downloaded(size):
    """Si ese oido esta bajado. Whisper abre con local_files_only, asi que uno
    que no este no se baja solo: revienta al transcribir."""
    folder = ear_folder(size)
    return folder.is_dir() and any(folder.glob("model*.bin"))


def ears_here():
    from .audio import SIZES
    return [s for s in SIZES if ear_downloaded(s)]


def ear_size(size=None):
    """Lee o cambia el oido. Cambiarlo retira el que haya: el nuevo se carga
    en la siguiente frase, que es cuando se nota y cuando toca pagarlo.

    Uno que no este bajado se rechaza aqui. Dejarlo pasar dejaba a LIV sin
    dictado hasta que alguien volviese a Equipo: el fallo salia mucho despues,
    al transcribir, y hablaba de ACTIVAR_AUDIO.cmd en vez de decir que el oido
    elegido no estaba.
    """
    if size is not None:
        from .audio import SIZES
        if size not in SIZES:
            raise Problem("Ese oído no existe: " + str(size), "EAR_SIZE", 400)
        if not ear_downloaded(size):
            raise Problem("Ese oído todavía no está descargado. Descárgalo con "
                          "ACTIVAR_AUDIO.cmd antes de elegirlo.", "EAR_MISSING", 409)
        if size != EAR_SIZE["size"]:
            EAR_SIZE["size"] = size
            retire_hearing(force=True)
    return EAR_SIZE["size"]


# La descarga de un oido, que son gigas y no puede bloquear la ventana.
EAR_PULL = {"size": "", "running": False, "ok": False, "why": ""}
EAR_LOCK = threading.Lock()


def ear_pull_state():
    with EAR_LOCK:
        return dict(EAR_PULL)


def _ear_pull(size):
    try:
        done = subprocess.run(
            [str(PYVOICE), "-I", str(WORKER), "--preparar"],
            env={**os.environ, "LIV_OIDO": size, "TQDM_DISABLE": "1"},
            capture_output=True, timeout=3600,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        why = "" if done.returncode == 0 else " ".join(
            (done.stderr or b"").decode("utf-8", "replace").split())[-300:]
        ok = done.returncode == 0 and ear_downloaded(size)
        if not ok and not why:
            why = "La descarga terminó pero el oído no está."
    except (OSError, subprocess.TimeoutExpired) as exc:
        ok, why = False, "No se ha podido descargar: " + str(exc)
    with EAR_LOCK:
        EAR_PULL.update(running=False, ok=ok, why=why)


def pull_ear(size):
    """Baja un oido en segundo plano. La ventana pregunta como va."""
    from .audio import SIZES
    if size not in SIZES:
        raise Problem("Ese oído no existe: " + str(size), "EAR_SIZE", 400)
    if not PYVOICE.is_file():
        raise Problem("Falta el Python del audio. Ejecuta ACTIVAR_AUDIO.cmd.",
                      "NO_VENV", 409)
    with EAR_LOCK:
        if EAR_PULL["running"]:
            raise Problem("Ya se está descargando un oído.", "EAR_BUSY", 409)
        EAR_PULL.update(size=size, running=True, ok=False, why="")
    thread = threading.Thread(target=_ear_pull, args=(size,), daemon=True)
    thread.start()
    return {"size": size, "running": True}


def hear_state():
    alive = HEAR["process"] is not None and HEAR["process"].poll() is None
    return {"alive": alive, "where": HEAR["where"], "why": HEAR["why"],
            "size": EAR_SIZE["size"], "here": ears_here()}


def retire_hearing(force=False):
    """Suelta la tarjeta si lleva un rato sin usarse. Lo llama quien va a oir."""
    process = HEAR["process"]
    if process is None or process.poll() is not None:
        HEAR["process"] = None
        return False
    if not force and time.monotonic() - HEAR["used"] < IDLE:
        return False
    HEAR.update(process=None, why="")
    try:
        process.stdin.close()
    except OSError:
        pass
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
    return True


# Al abrir LIV el oido se carga en segundo plano. Sin este cerrojo, la primera
# frase llegaba con la carga a medias, no lo veia listo y cargaba OTRO a la vez:
# dos modelos en la tarjeta y trece segundos para entender una frase.
HEAR_START = threading.Lock()


def start_hearing(device: str):
    """Levanta el oido vivo. Devuelve si quedo listo; si no, se oye como antes."""
    with HEAR_START:
        return _start_hearing(device)


def _start_hearing(device: str):
    if HEAR["process"] is not None and HEAR["process"].poll() is None:
        return HEAR["where"] == device
    HEAR.update(process=None, where="", why="")
    try:
        process = subprocess.Popen(
            [str(PYVOICE), "-I", str(WORKER), "--vivo"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            bufsize=0,
            env={**os.environ, "LIV_WHISPER_DEVICE": device, "TQDM_DISABLE": "1",
                 "LIV_OIDO": EAR_SIZE["size"]},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError as exc:
        HEAR["why"] = f"No arranca el oído ({type(exc).__name__})."
        return False
    # readline() espera sin limite: un hijo que se cuelga antes de decir nada
    # dejaria a LIV colgada con el. El limite lo pone un reloj que lo mata, y
    # entonces la tuberia se cierra y readline() vuelve.
    alarm = threading.Timer(HEAR_WAIT, process.kill)
    alarm.daemon = True
    alarm.start()
    try:
        while True:
            if process.poll() is not None:
                HEAR["why"] = HEAR["why"] or "El oído se ha cerrado al arrancar."
                return False
            line = process.stderr.readline().decode("utf-8", "replace")
            if not line:
                break
            if line.startswith("LIV_HEAR_READY"):
                HEAR.update(process=process, where=line.split()[-1], why="",
                            used=time.monotonic())
                _drain_hearing(process)
                return True
            if line.startswith("LIV_WHY"):
                HEAR["why"] = line[len("LIV_WHY"):].strip()[:200]
    finally:
        alarm.cancel()
    process.kill()
    if not HEAR["why"]:
        HEAR["why"] = "El oído ha tardado demasiado en cargar."
    return False


def _drain_hearing(process):
    """Vaciar stderr sin parar: una tuberia llena deja el proceso bloqueado."""
    def read():
        try:
            for raw in process.stderr:
                line = raw.decode("utf-8", "replace")
                if line.startswith("LIV_WHY"):
                    HEAR["why"] = line[len("LIV_WHY"):].strip()[:200]
        except (OSError, ValueError):
            pass
    thread = threading.Thread(target=read, daemon=True, name="liv-oido-stderr")
    thread.start()
    HEAR["drain"] = thread
    return thread


def _ask_living(data: bytes, dictate: bool):
    """Una frase al oido vivo. None quiere decir «oyelo como antes»."""
    process = HEAR["process"]
    HEAR["asked"] = ident = HEAR.get("asked", 0) + 1
    head = json.dumps({"id": ident, "bytes": len(data), "dictate": bool(dictate)}) + "\n"
    answer, said = None, ""
    try:
        process.stdin.write(head.encode("utf-8") + data)
        process.stdin.flush()
        # Igual que con la voz: se salta lo que no sea la respuesta a ESTA frase.
        for _ in range(STRAY):
            said = process.stdout.readline().decode("utf-8", "replace")
            if not said:
                break
            try:
                heard = json.loads(said)
            except ValueError:
                continue
            if isinstance(heard, dict) and heard.get("id") == ident:
                answer = heard
                break
    except (OSError, ValueError):
        HEAR.update(process=None, why="El oido se ha caido.")
        return None
    if not said:
        HEAR.update(process=None, why="El oido ha dejado de contestar.")
        return None
    if answer is None:
        process.kill()
        HEAR.update(process=None, why="El oido ha contestado algo ilegible.")
        return None
    HEAR["used"] = time.monotonic()
    if not answer.get("ok"):
        why = str(answer.get("why", "?"))
        # Corto o en silencio no es un fallo del oido: es que no habia nada.
        if why in ("corto", "silencio"):
            return ""
        HEAR["why"] = "Esa frase no ha salido (" + why + ")."
        return None
    return answer.get("said", "")


def _run(data: bytes, mode: str) -> str:
    if not audio_ready():
        raise Problem("Activa primero el motor con ACTIVAR_AUDIO.cmd.", "VOICE_MISSING", 409)
    started = time.monotonic()
    known = chosen_device()
    # El oido vivo solo entra cuando ya se sabe que motor va: el baile de probar
    # la grafica y replegarse mira el codigo de salida, y un proceso que vive no
    # tiene codigo de salida hasta que muere.
    # Vale para lo hablado y lo dictado, no para probar ni preparar: esos dos
    # existen justo para ver que el motor arranca de cero.
    if known and mode in ("", "--dictar") and LIVING["on"]:
        retire_hearing()
        if start_hearing(known):
            said = _ask_living(data, mode == "--dictar")
            if said is not None:
                LAST_VOICE.clear()
                LAST_VOICE.update(
                    total_ms=round((time.monotonic() - started) * 1000),
                    device=known, kind=KINDS.get(mode, "reunión"), living=True)
                return said
    # Sin respuesta previa se prueba la grafica una vez. Si no sale, se apunta
    # el repliegue y se repite en el procesador: lo peor que pasa es lo de antes.
    result = _attempt(data, mode, known or "cuda")
    if result.returncode and not known and result.returncode not in NOT_THE_ENGINE:
        remember_device("cpu")
        try:
            WHY.write_text(explain(result), encoding="utf-8")
        except OSError:
            pass
        result = _attempt(data, mode, "cpu")
    elif not result.returncode and not known:
        remember_device("cuda")
    if result.returncode:
        raise worker_failure(result)
    LAST_VOICE.clear()
    LAST_VOICE.update(legs(result.stderr, round((time.monotonic() - started) * 1000)),
                      device=known or chosen_device() or "cpu",
                      kind=KINDS.get(mode, "reunión"))
    try:
        words = result.stdout.decode("utf-8").strip()
    except UnicodeError:
        raise Problem("Respuesta ilegible del motor de voz.", "VOICE_OUTPUT", 502) from None
    if not words:
        raise Problem("No se detectó voz. Revisa el micrófono.", "VOICE_NO_SPEECH", 422)
    return words


# ───────── La voz que habla ─────────
#
# A diferencia de Whisper, este proceso VIVE. Cargar el modelo tarda segundos
# y LIV habla muchas veces por minuto: arrancarlo en cada frase seria pagar
# esa carga entera cada vez. Asi que se arranca una vez y se vigila.

TALK = {"process": None, "where": "", "why": "", "spoke": False, "tired": False,
        "room": None, "warm": None, "rested": False,
        # El motor que aun esta arrancando. Sin apuntarlo aqui, cerrar LIV con la
        # voz a medio cargar lo dejaba vivo: 3 GB de tarjeta ocupados por nadie.
        "starting": None, "stopped": False}
# Tras este rato sin decir nada, la voz suelta la grafica: son mas de 3 GB que
# no tienen por que estar ocupados mientras nadie conversa. Solo se usa cuando
# la ventana tiene otra voz con la que seguir mientras esta vuelve a cargar.
REST = 600
RESTING = {"timer": None}
TIGHT = 300        # MB libres en la tarjeta, con la voz ya cargada, por debajo de los cuales ira a tirones.
# Despues de la primera frase el modelo ya esta caliente: una frase son segundos.
# Si pasa de esto, la grafica esta ahogada y no merece la pena esperar.
PHRASE_WARM = 40
# La primera frase en la grafica: si en este tiempo no ha salido, no va a salir.
# Esperar PHRASE entero dejaba la respuesta escrita y tres minutos de silencio.
PHRASE_COLD_GPU = 60
WAIT = 150         # Lo que se le da para cargar el modelo y decir una frase de calentamiento.
# Lo que se le da por frase. Estuvo en 60 y era poco: en MOONBIM, con Ollama y
# el modelo de vista ocupando la grafica, una frase tardo mas de eso y LIV
# mato el motor a mitad. Una frase en el procesador son decenas de segundos, y
# con la tarjeta llena la voz cae al procesador sin avisar. Tres minutos no es
# una espera que nadie aguante mirando: es el plazo a partir del cual se da por
# muerto el motor. Quien espera de verdad ya tiene la voz del navegador.
PHRASE = 180


def speak_ready():
    """Si la voz natural esta instalada. Sin ella LIV usa la del navegador."""
    return PYVOICE.is_file() and SPEAK_READY.is_file()


def speak_state():
    alive = TALK["process"] is not None and TALK["process"].poll() is None
    room = TALK.get("room")
    return {"installed": speak_ready(), "alive": alive,
            "where": TALK["where"], "why": TALK["why"],
            # Arrancando: hay un motor a medias, o alguien tiene el cerrojo de arranque
            # y no es el descanso (que tambien lo coge, para irse sin que nadie cargue otro).
            "loading": not alive and (TALK.get("starting") is not None
                                      or (loading_voice() and not TALK.get("rested"))),
            "rested": bool(TALK.get("rested")) and not alive and TALK.get("starting") is None,
            # La tarjeta casi llena con la voz dentro: ira a tirones, y conviene decirlo.
            "room": list(room) if room else None,
            "tight": bool(alive and room and room[0] < TIGHT)}


# Lo mismo que con el oido: la voz se carga al abrir, y la primera frase llegaba
# con la carga a medias y arrancaba un SEGUNDO motor de 3,5 GB. Con el cerrojo,
# quien llega espera al que ya esta cargando.
TALK_START = threading.Lock()
TALK_TURN = threading.Lock()       # una frase cada vez: dos a la vez mezclan sus respuestas


def start_speaking():
    """Arranca la voz si no esta en pie. Devuelve si quedo lista."""
    with TALK_START:
        return _start_speaking()


def _start_speaking():
    if TALK["process"] is not None and TALK["process"].poll() is None:
        return True
    if not speak_ready():
        TALK["why"] = "La voz natural no está instalada."
        return False
    TALK.update(process=None, where="", why="", room=None, warm=None, rested=False)
    try:
        process = subprocess.Popen(
            [str(PYVOICE), "-I", str(TALKER)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", bufsize=1,
            # El motor pinta una barra de progreso por stderr en cada frase. Sin
            # esto son miles de bytes que nadie lee: la tuberia se llena y el
            # proceso se queda bloqueado escribiendo, mudo para siempre.
            env=dict(os.environ, TQDM_DISABLE="1"),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError as exc:
        TALK["why"] = f"No arranca el motor de voz ({type(exc).__name__})."
        return False
    TALK.update(starting=process, stopped=False)
    try:
        return _wait_until_ready(process)
    finally:
        TALK["starting"] = None


def _wait_until_ready(process):
    # Esperar a que diga que esta listo, leyendo sus avisos de arranque. Con
    # reloj: un motor que se cuelga callado dejaba esta lectura esperando para
    # siempre, y con ella a toda frase que llegara despues.
    began = time.monotonic()
    late = threading.Event()

    def give_up():
        late.set()
        process.kill()

    alarm = threading.Timer(WAIT, give_up)
    alarm.daemon = True
    alarm.start()
    stage = ""
    try:
        while time.monotonic() - began < WAIT:
            line = process.stderr.readline()
            if not line:
                # Se acabo lo que tenia que decir y no dijo que estuviera listo:
                # se cerro solo, o lo cerro el reloj.
                break
            if line.startswith("LIV_SPEAK_READY"):
                TALK.update(process=process, where=line.split()[-1], why="")
                _drain(process)
                return True
            if line.startswith("LIV_STEP"):
                stage = " ".join(line.split()[1:2])
            elif line.startswith("LIV_WARM"):
                # Ya dijo una frase al cargar: la primera de verdad no paga el arranque.
                TALK.update(warm=_number(line), spoke=True)
            elif line.startswith("LIV_VRAM"):
                parts = line.split()
                if len(parts) >= 3 and parts[1].isdigit() and parts[2].isdigit():
                    TALK["room"] = (int(parts[1]), int(parts[2]))
            elif line.startswith("LIV_WHY"):
                TALK["why"] = line[len("LIV_WHY"):].strip()[:200]
        else:
            late.set()                            # habla sin parar y no llega a estar listo
    finally:
        alarm.cancel()
    late = late.is_set()
    process.kill()
    if TALK.get("stopped"):
        # Lo hemos parado nosotros (se cerro LIV, o se quito esta voz): no es un fallo.
        TALK.update(stopped=False, why="")
        return False
    if not TALK["why"]:
        if late:
            where = {"MODEL": "cargando el modelo", "VOICE": "preparando la voz",
                     "WARM": "diciendo la primera frase en la grafica"}.get(stage, "arrancando")
            TALK["why"] = (f"El motor de voz lleva mas de {WAIT} segundos {where} y no ha terminado. "
                           "Cierra lo que este usando la grafica y vuelve a abrir LIV.")
        else:
            TALK["why"] = "El motor de voz se ha cerrado al arrancar."
    if late:
        # No se reintenta en cada frase: cada intento serian otros minutos de silencio.
        TALK["tired"] = True
    return False


def _number(line):
    try:
        return float(line.split()[1])
    except (IndexError, ValueError):
        return None


def loading_voice():
    """Hay un motor de voz arrancando ahora mismo."""
    return TALK_START.locked()


def rest_after(seconds=None):
    """(Re)arma el descanso: si en ese rato nadie habla, la voz suelta la grafica."""
    forget_rest()
    timer = threading.Timer(REST if seconds is None else seconds, _rest)
    timer.daemon = True
    timer.start()
    RESTING["timer"] = timer


def forget_rest():
    timer = RESTING.get("timer")
    RESTING["timer"] = None
    if timer is not None:
        timer.cancel()


def _rest():
    if not TALK_TURN.acquire(blocking=False):
        rest_after()                              # esta diciendo una frase: se mira luego
        return
    try:
        RESTING["timer"] = None
        # Con el cerrojo de arranque: nadie carga otro motor hasta que este se
        # ha ido del todo. Dos a la vez no caben en la tarjeta.
        with TALK_START:
            if TALK["process"] is not None and TALK["process"].poll() is None:
                # No ha fallado: descansa, y vuelve al hablarle.
                stop_speaking(now=True, rested=True)
    finally:
        TALK_TURN.release()


def warm_voice():
    """Arranca la voz al abrir LIV, sin que nadie espere.

    Cargar el modelo son decenas de segundos y hasta ahora se pagaban en la
    PRIMERA frase. Esa frase caia en la voz de Windows, y como la ventana se
    rendia tras un fallo, se quedaba con ella hasta recargar: de ahi el F5.
    """
    if not speak_ready():
        return False
    thread = threading.Thread(target=start_speaking, daemon=True)
    thread.start()
    return True


def _drain(process):
    """Vaciar stderr sin parar, para que el motor nunca se bloquee escribiendo.

    Apagar la barra de progreso ya quita casi todo, pero el motor tambien suelta
    avisos propios. Si alguno vuelve a llenar la tuberia, LIV se queda mudo sin
    decir por que. Asi que se lee siempre, y de paso se guarda el ultimo motivo.
    """
    def read():
        # Si la tuberia se cierra mientras se lee, esto revienta en un hilo y
        # Python lo imprime entero en la consola del usuario. No vale de nada:
        # que el motor haya muerto ya se ve al hablarle.
        try:
            for line in process.stderr:
                if line.startswith("LIV_WHY"):
                    TALK["why"] = line[len("LIV_WHY"):].strip()[:200]
        except (OSError, ValueError):
            pass
    thread = threading.Thread(target=read, daemon=True, name="liv-voz-stderr")
    thread.start()
    TALK["drain"] = thread
    return thread


def _read_why(process):
    rest = (process.stderr.read() or "")
    for line in rest.splitlines():
        if line.startswith("LIV_WHY"):
            return line[len("LIV_WHY"):].strip()[:200]
    return "El motor de voz se ha cerrado al arrancar."


def say(text, wait=True):
    """El audio de una frase. Devuelve {"wav", "seconds", "where", "took"} o None.

    None quiere decir "usa la voz del navegador": nunca se queda muda.

    Con wait=False no se espera a un motor que aun esta cargando: se devuelve
    None ya, y mientras tanto habla la ventana. Es para cuando la ventana tiene
    una voz buena con la que seguir (en linea); esperar ahi seria silencio.
    """
    text = " ".join(str(text or "").split())[:600]
    if not text:
        return None
    if not wait:
        alive = TALK["process"] is not None and TALK["process"].poll() is None
        if not alive:
            if not loading_voice() and not TALK.get("tired"):
                warm_voice()                     # se cayo o nunca arranco: que cargue para la proxima
            return None
    with TALK_TURN:
        if TALK.get("tired"):
            # Ya se colgo una vez en esta sesion: no se espera otra vez por cada
            # frase. Habla la ventana hasta que se cierre y abra LIV.
            TALK["why"] = TALK["why"] or "El motor de voz se colgo antes y no se ha vuelto a intentar."
            return None
        return _say(text)


def _say(text):
    if not start_speaking():
        return None
    process = TALK["process"]
    # Sin reloj, una frase que no vuelve cuelga el turno para siempre: readline
    # espera sin limite. En el procesador una frase tarda decenas de segundos,
    # asi que PHRASE no es una formalidad. Estaba declarado y sin usar.
    if TALK.get("spoke"):
        limit = PHRASE_WARM
    else:
        limit = PHRASE_COLD_GPU if TALK.get("where") == "cuda" else PHRASE
    alarm = threading.Timer(limit, process.kill)
    alarm.daemon = True
    alarm.start()
    TALK["asked"] = ident = TALK.get("asked", 0) + 1
    answer, said, stray = None, "", ""
    try:
        process.stdin.write(json.dumps({"id": ident, "text": text}) + "\n")
        process.stdin.flush()
        # Se lee hasta dar con la respuesta a ESTA frase. Lo que no sea suyo se
        # salta: una linea de una biblioteca, o la respuesta a una frase vieja.
        # Tomar la primera linea que llegara dejaba la voz una frase por detras.
        for _ in range(STRAY):
            said = process.stdout.readline()
            if not said:
                break
            try:
                heard = json.loads(said)
            except ValueError:
                stray = said
                continue
            if isinstance(heard, dict) and heard.get("id") == ident:
                answer = heard
                break
            stray = said
    except (OSError, ValueError):
        TALK.update(process=None, why="El motor de voz se ha caido.")
        return None
    finally:
        alarm.cancel()
    if answer is None and stray:
        # Ruido y ninguna respuesta: ese motor no es de fiar. Se cierra y la
        # proxima frase arranca uno limpio, sin restos en la tuberia.
        process.kill()
        TALK.update(process=None,
                    why=("El motor de voz ha contestado algo que no entiendo: "
                         + " ".join(stray.split())[:120]))
        return None
    if answer is None:
        TALK.update(process=None, spoke=False, tired=True,
                    why=("El motor de voz ha tardado mas de " + str(limit)
                         + " segundos en decir una frase, hablando en "
                         + (TALK["where"] or "?")
                         + ". Cierra lo que este usando la grafica y vuelve a hablar."))
        return None
    if not answer.get("ok"):
        TALK["why"] = "Esa frase no ha salido (" + str(answer.get("why", "?")) + ")."
        return None
    TALK["why"] = ""                  # hablo: lo que fallara antes ya no es verdad
    TALK["spoke"] = True
    return {"wav": answer["wav"], "seconds": answer.get("seconds", 0),
            "where": TALK["where"], "took": answer.get("took")}


def stop_speaking(now=False, rested=False):
    """Al cerrar LIV. Un proceso que vive hay que enterrarlo.

    Tambien el que aun esta arrancando. Con now=True no se le pide por las
    buenas: se cierra ya. Devuelve cuando el proceso se ha ido.
    """
    process = TALK["process"]
    starting = TALK.get("starting")
    TALK.update(process=None, spoke=False, tired=False, room=None, warm=None, rested=rested)
    if starting is not None and starting is not process and starting.poll() is None:
        TALK["stopped"] = True
        starting.kill()
    if process is None or process.poll() is not None:
        return False
    if not now:
        try:
            process.stdin.close()
        except OSError:
            pass
        try:
            process.wait(timeout=5)
            return True
        except subprocess.TimeoutExpired:
            pass
    process.kill()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass
    return True
