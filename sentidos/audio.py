"""Proceso efímero de voz. Se ejecuta con -I en el entorno virtual de Windows."""
import io
import json
import os
from pathlib import Path
import sys
import time
import wave

# Tope de un audio en el modo vivo. Un tramo de reunion de dos minutos son unos
# 3,8 MB; esto deja sitio de sobra y corta una cabecera disparatada.
MOST_AUDIO = 64 * 1024 * 1024


BEGAN = time.monotonic()


# Los oidos que LIV sabe bajar, de peor a mejor. El numero es lo que ocupa en
# la tarjeta; el acierto en espanol sube con el tamano.
SIZES = {"small": "0,6 GB. Entiende el espanol a medias.",
         "medium": "1,5 GB. Bastante mejor en espanol.",
         "large-v3": "3,1 GB. El que mejor entiende."}


def mark(stage, detail=""):
    print("LIV_STEP", stage, *([detail] if detail else []), file=sys.stderr, flush=True)
    # En una linea aparte, para no estorbar a quien lee las etapas. Es el reloj
    # desde que arranco el proceso: la diferencia entre dos marcas es lo que
    # costo lo que hay en medio.
    print("LIV_MS", stage, round((time.monotonic() - BEGAN) * 1000),
          file=sys.stderr, flush=True)


def samples(data, np):
    """El audio como lo quiere Whisper: mono, 16 kHz, de -1 a 1.

    Un WAV de 16 bits se lee aqui mismo, tenga los canales y el ritmo que tenga:
    es lo que manda la ventana, y asi no depende de ninguna biblioteca. Lo demas
    (webm, mp3...) pasa por el decodificador.
    """
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        try:
            with wave.open(io.BytesIO(data), "rb") as wav:
                canales, ancho, ritmo = wav.getnchannels(), wav.getsampwidth(), wav.getframerate()
                if ancho == 2 and canales >= 1 and ritmo >= 8000:
                    pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
                    return to_16k(pcm.astype(np.float32) / 32768.0, canales, ritmo, np)
        except (wave.Error, EOFError):
            pass
    return decode(data, np)


def to_16k(pcm, canales, ritmo, np):
    """Mezcla los canales y lleva el ritmo a 16 kHz."""
    if canales > 1:
        pcm = pcm[: len(pcm) - len(pcm) % canales].reshape(-1, canales).mean(axis=1)
    if ritmo == 16000 or not len(pcm):
        return pcm.astype(np.float32)
    if ritmo % 16000 == 0:
        # 32, 48 kHz: promediar cada grupo quita lo agudo que sobra antes de quedarse con uno.
        paso = ritmo // 16000
        return pcm[: len(pcm) - len(pcm) % paso].reshape(-1, paso).mean(axis=1).astype(np.float32)
    largo = int(len(pcm) * 16000 / ritmo)
    donde = np.linspace(0, len(pcm) - 1, largo)
    return np.interp(donde, np.arange(len(pcm)), pcm).astype(np.float32)


def decode(data, np):
    """Cualquier otro audio, con PyAV.

    No se usa el decodificador de faster-whisper: la 1.2.1 llama a PyAV con un
    argumento que las versiones nuevas de PyAV ya no aceptan, y fallaba siempre.
    """
    import av
    trozos = []
    with av.open(io.BytesIO(data), mode="r") as contenedor:
        ajusta = av.AudioResampler(format="s16", layout="mono", rate=16000)
        for cuadro in contenedor.decode(audio=0):
            trozos += [hecho.to_ndarray().reshape(-1) for hecho in ajusta.resample(cuadro)]
        trozos += [hecho.to_ndarray().reshape(-1) for hecho in ajusta.resample(None)]
    if not trozos:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(trozos).astype(np.float32) / 32768.0


WINDOW = 600      # segundos de cada tramo de un audio largo
SLACK = 20        # y lo que se puede alargar buscando un rato callado donde cortar


def quiet_cut(block, first, slack, np):
    """Donde cortar un tramo sin partir una palabra: el rato mas callado de los
    segundos que siguen a `first`. Devuelve el indice de la muestra."""
    step = 3200                                   # 0,2 s a 16 kHz
    best, where = None, min(first, len(block))
    for at in range(first, min(len(block), first + slack) - step + 1, step):
        piece = block[at:at + step].astype(np.float32)
        loud = float(np.sqrt(np.mean(piece * piece)))
        if best is None or loud < best:
            best, where = loud, at + step // 2
    return where


def windows(path, np, seconds=WINDOW, slack=SLACK):
    """Un audio de archivo, por tramos: (segundo en que empieza, muestras a 16 kHz).

    Un tramo cada vez. Una reunion de tres horas entera en memoria es mas de un
    giga, y aqui no hace falta: cada tramo se transcribe y se suelta.
    """
    import av
    rate = 16000
    with av.open(str(path), mode="r") as box:
        if box.duration:
            # Lo que dice el archivo que dura, si lo dice (un mp3, un mp4). Lo que
            # graba la ventana no lo trae: ahi quien escucha ya sabe cuanto duro.
            print("LIV_SECS", int(box.duration / 1_000_000), file=sys.stderr, flush=True)
        fit = av.AudioResampler(format="s16", layout="mono", rate=rate)

        def pieces():
            for frame in box.decode(audio=0):
                for done in fit.resample(frame):
                    yield done.to_ndarray().reshape(-1)
            for done in fit.resample(None):
                yield done.to_ndarray().reshape(-1)

        held, size, start = [], 0, 0
        for piece in pieces():
            held.append(piece)
            size += len(piece)
            if size >= (seconds + slack) * rate:
                block = np.concatenate(held)
                cut = quiet_cut(block, seconds * rate, slack * rate, np)
                yield start / rate, block[:cut]
                start += cut
                held, size = [block[cut:]], len(block) - cut
        if size:
            yield start / rate, np.concatenate(held)


def open_cuda_libraries():
    """Las DLL de CUDA que instala pip no estan donde Windows las busca.

    Van a site-packages\\nvidia\\<algo>\\bin, que no esta en la ruta de busqueda
    de DLL. Sin esto, ctranslate2 no las encuentra y la grafica «no funciona»
    por un motivo que no tiene nada que ver con la grafica. No se adivina la
    carpeta: se busca la que haya.
    """
    add = getattr(os, "add_dll_directory", None)
    if add is None:
        return []  # Fuera de Windows el enlazador ya sabe donde mirar.
    import site
    bases = list(site.getsitepackages())
    try:
        bases.append(site.getusersitepackages())
    except Exception:
        pass
    found = []
    seen = set()
    for base in bases:
        home = Path(base) / "nvidia"
        if not home.is_dir():
            continue
        for folder in sorted(home.glob("*/bin")) + sorted(home.glob("*/lib")):
            # Las rutas de paquetes se solapan: la misma carpeta puede salir
            # dos veces, y contarla dos veces engana al diagnostico.
            key = os.path.normcase(str(folder))
            if key in seen:
                continue
            seen.add(key)
            try:
                add(str(folder))
            except OSError:
                continue
            # add_dll_directory solo lo ve quien carga con la busqueda
            # extendida. ctranslate2 pide cuDNN ya empezada la transcripcion,
            # y si lo hace con LoadLibrary a secas, mira el PATH.
            os.environ["PATH"] = str(folder) + os.pathsep + os.environ.get("PATH", "")
            found.append(folder)
    return found


def kind(device: str, wanted: str) -> str:
    """Que formato de numero admite esta tarjeta.

    Preguntarlo en vez de suponerlo. Una 3060 hace float16; una tarjeta vieja
    no, y pedirselo revienta al transcribir, no al cargar el modelo, que es
    donde cuesta entender por que. Idea tomada de OpenJarvis (Apache 2.0),
    citado en NOTICE.
    """
    try:
        import ctranslate2
        allowed = set(ctranslate2.get_supported_compute_types(device))
    except Exception:
        return wanted
    if wanted in allowed:
        return wanted
    for other in ("float16", "int8_float16", "float32", "int8_float32", "int8", "int16"):
        if other in allowed:
            print("LIV_COMPUTE", other, file=sys.stderr, flush=True)
            return other
    return wanted


def own_channel():
    """Un canal de respuestas que solo usa este guion.

    Las respuestas van por la salida estandar, una linea de JSON cada una. Pero
    las bibliotecas tambien escriben ahi cuando les parece: el motor de voz
    suelta «loaded PerthNet (Implicit) at step 250,000» al cargar. Quien escucha
    tomaba esa linea por la respuesta a la primera frase, la daba por fallida, y
    la respuesta de verdad se quedaba en la tuberia: desde ahi cada frase sonaba
    con el audio de la anterior. La voz iba una frase por detras del texto.

    Asi que la salida de verdad se guarda aparte para las respuestas, y lo que
    cualquier otro escriba «por la salida» se desvia a la de errores.
    """
    try:
        mine = os.fdopen(os.dup(1), "wb", buffering=0)
        os.dup2(2, 1)
    except (OSError, ValueError):
        return sys.stdout.buffer
    sys.stdout = sys.stderr
    return mine


ASKED = {"id": None}                # el numero de la peticion que se esta atendiendo


def listen(engine, np, dictate):
    """Una peticion del modo vivo: cabecera JSON, luego los bytes del audio.

    Se enmarca asi porque el audio es binario y la entrada es una sola: sin
    decir cuantos bytes vienen no se sabe donde acaba uno y empieza el
    siguiente. Devuelve el texto, o None si no habia nada que oir.
    """
    head = sys.stdin.buffer.readline()
    if not head:
        return False, ""                      # Se cerro la entrada: a casa.
    ASKED["id"] = None
    order = json.loads(head.decode("utf-8"))
    ASKED["id"] = order.get("id")
    size = int(order["bytes"])
    if not 0 <= size <= MOST_AUDIO:
        raise ValueError("tamano de audio fuera de rango")
    raw = sys.stdin.buffer.read(size) if size else b""
    if len(raw) != size:
        raise ValueError("el audio llego cortado")
    audio = samples(raw, np)
    if len(audio) < 4000:
        return True, "\x00corto"
    if order.get("dictate") and np.max(np.abs(audio)) < 0.001:
        return True, "\x00silencio"
    pieces, _ = engine.transcribe(audio, language="es",
                                  vad_filter=not order.get("dictate"),
                                  beam_size=3, condition_on_previous_text=False)
    lines = []
    for part in pieces:
        text = part.text.strip()
        if text:
            h, rest = divmod(int(part.start), 3600)
            m, sec = divmod(rest, 60)
            lines.append(f"[{h:02}:{m:02}:{sec:02}] {text}")
    return True, "\n".join(lines)


def main():
    channel = own_channel()                       # antes de importar nada que pueda escribir

    def tell(said):
        channel.write((json.dumps(said) + "\n").encode("utf-8"))
        channel.flush()

    setup = sys.argv[1:] == ["--preparar"]
    dictate = sys.argv[1:] == ["--dictar"]
    probe = sys.argv[1:] == ["--probar"]
    # Vivo: el modelo se carga UNA vez y se atienden frases hasta que cierren la
    # entrada. Lo medido en MOONBIM: de 1,4 s por frase, 1,07 s era preparacion.
    living = sys.argv[1:] == ["--vivo"]
    # Un audio largo (una reunion), de un archivo: se lee por tramos y cada frase
    # sale en cuanto esta, para que quien espera sepa por donde va.
    long = len(sys.argv) == 3 and sys.argv[1] == "--archivo"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    if not setup:
        os.environ["HF_HUB_OFFLINE"] = "1"
    cuda = os.environ.get("LIV_WHISPER_DEVICE") == "cuda"
    stage = "IMPORT"
    mark(stage)
    try:
        if cuda:
            # Antes de importar: ctranslate2 carga sus DLL al importarse. No se
            # anuncia como etapa, o se colaria en el mensaje de un fallo que la
            # etapa real describe mejor.
            print("LIV_CUDA_DIRS", len(open_cuda_libraries()), file=sys.stderr, flush=True)
        import numpy as np
        from faster_whisper import WhisperModel
        # Cual oir. "small" entiende el espanol a medias y eso se nota en cada
        # frase: lo que no transcribe bien, LIV no puede entenderlo por mucho
        # que piense. "medium" y "large-v3" aciertan bastante mas, a cambio de
        # tarjeta y de unos cientos de ms. Lo elige el usuario en Equipo.
        size = os.environ.get("LIV_OIDO", "small")
        if size not in SIZES:
            size = "small"
        # La carpeta de LIV, o la de antes (GELA\\ALPHA) si es la que hay: la misma cuenta
        # que sentidos/voice.py, escrita aqui porque este motor corre aislado.
        store = Path(os.environ["LOCALAPPDATA"]) / "GELA"
        store = store / ("ALPHA" if (store / "ALPHA").is_dir() and not (store / "LIV").is_dir() else "LIV")
        model = store / ("whisper-" + size)
        if setup:
            from faster_whisper.utils import download_model
            download_model(size, output_dir=str(model))
        elif probe:
            audio = np.zeros(16000, dtype=np.float32)
        elif living:
            # Nada que leer todavia: el audio llega con cada peticion. Leerlo
            # aqui con read() seria esperar a que cierren la entrada, que es
            # justo lo que no va a pasar: quien arranca la deja abierta para
            # mandar frases. Los dos esperandose, para siempre.
            pass
        elif long:
            pass                                  # se lee por tramos, con el modelo ya cargado
        else:
            stage = "DECODE"
            mark(stage)
            audio = samples(sys.stdin.buffer.read(), np)
            if len(audio) < 4000:
                mark("SHORT")
                return 2
            if dictate and np.max(np.abs(audio)) < 0.001:
                mark("SILENCE")
                return 2
        stage = "MODEL"
        mark(stage)
        # El padre decide el motor y recuerda el resultado: aqui no se adivina.
        # En la grafica faltan a veces las bibliotecas de CUDA, y eso puede
        # tumbar el proceso entero, no lanzar una excepcion. Por eso lo decide
        # quien puede ver el codigo de salida.
        engine = WhisperModel(str(model), local_files_only=True,
                              **({"device": "cuda", "compute_type": kind("cuda", "float16")}
                                 if cuda else
                                 {"device": "cpu", "compute_type": kind("cpu", "int8"),
                                  "cpu_threads": 4}))
        if setup:
            (model / "listo").write_text(size + " CPU int8", encoding="utf-8")
            return 0
        if living:
            # A partir de aqui el modelo ya esta en la tarjeta. Decirlo es lo que
            # permite a quien lo arranco saber que la espera termino.
            print("LIV_HEAR_READY", "cuda" if cuda else "cpu",
                  file=sys.stderr, flush=True)
            while True:
                try:
                    more, said = listen(engine, np, dictate)
                except BaseException as exc:          # noqa: BLE001
                    # Una frase que falla no mata el oido: se dice y se sigue.
                    tell({"ok": False, "id": ASKED["id"], "why": type(exc).__name__})
                    continue
                if not more:
                    return 0
                if said.startswith("\x00"):
                    tell({"ok": False, "id": ASKED["id"], "why": said[1:]})
                    continue
                tell({"ok": True, "id": ASKED["id"], "said": said})
        if long:
            stage = "DECODE"
            mark(stage)
            for begins, block in windows(sys.argv[2], np):
                stage = "INFER"
                pieces, _ = engine.transcribe(block.astype(np.float32) / 32768.0, language="es",
                                              vad_filter=True, beam_size=5,
                                              condition_on_previous_text=False)
                for part in pieces:
                    text = " ".join(part.text.split())
                    if text:
                        h, rest = divmod(int(begins + part.start), 3600)
                        m, s = divmod(rest, 60)
                        channel.write(f"[{h:02}:{m:02}:{s:02}] {text}\n".encode("utf-8"))
                # Hasta donde se ha llegado: con esto se pinta el avance aunque el
                # tramo fuese todo silencio.
                print("LIV_AT", int(begins + len(block) / 16000), file=sys.stderr, flush=True)
                stage = "DECODE"
            stage = "OUTPUT"
            mark(stage)
            return 0
        stage = "INFER"
        mark(stage)
        pieces, _ = engine.transcribe(audio, language="es", vad_filter=not (dictate or probe),
                                      beam_size=3, condition_on_previous_text=False)
        # El motor produce un generador. La inferencia también puede fallar al iterar.
        for part in pieces:
            if probe:
                continue
            text = part.text.strip()
            if text:
                h, rest = divmod(int(part.start), 3600)
                m, s = divmod(rest, 60)
                channel.write(f"[{h:02}:{m:02}:{s:02}] {text}\n".encode("utf-8"))
        stage = "OUTPUT"
        mark(stage)
        if probe:
            channel.write(b"LIV_PROBE_OK " + (b"cuda" if cuda else b"cpu") + b"\n")
        channel.flush()
        return 0
    except Exception as exc:
        if setup:
            raise
        mark("MEMORY" if isinstance(exc, MemoryError) else stage, type(exc).__name__)
        # El tipo solo no dice nada: «RuntimeError» puede ser una DLL que falta,
        # memoria que no alcanza o una tarjeta que no sirve. El mensaje si.
        print("LIV_WHY", " ".join(str(exc).split())[:400], file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
