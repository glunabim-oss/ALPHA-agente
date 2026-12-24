"""La voz de ALPHA. Un proceso que vive mientras ALPHA viva.

Whisper arranca y muere en cada frase a proposito: libera la tarjeta y un
fallo no se lleva nada. Aqui no se puede hacer igual. Cargar este modelo
tarda unos segundos, y ALPHA habla muchas veces por minuto: arrancar un
proceso por frase significaria esperar esos segundos CADA VEZ.

Asi que este vive. Lee una linea de JSON por la entrada, escribe el WAV y
dice donde lo dejo. Quien lo arranca vigila que siga vivo.

Se habla con el por lineas, no por argumentos, porque el texto es del usuario
y de su modelo: por la linea de ordenes acabaria en un shell.
"""

import json
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
VOICE = HERE / "voz-alpha.wav"      # De quien es la voz. Sintetica, de nadie real.
MOST = 600                          # Caracteres por frase.
# Lo que se escogio escuchando, no a ojo: referencia expresiva y emocion alta.
# Con una referencia plana la voz sale plana, por mucho que subas esto.
WARMTH = 0.8
LOOSE = 0.3                         # Cuanto se deja llevar: mas bajo, mas suelta.
VARIED = 0.8
# Lo que ocupa en la tarjeta. Medido: los pesos son 3.206 MB (2.144 + 1.056 + 6),
# mas lo que necesita para trabajar. Con menos memoria libre que esto no cabe, y
# Windows no falla: la reparte con la memoria normal y cada frase tarda minutos.
NEEDS = 3700
TIGHT = 300                         # Con menos MB libres tras cargar, ira a tirones.


def speak(engine, text):
    """Una frase, con la voz ya preparada. La referencia NO se vuelve a leer aqui."""
    return engine.generate(text, language_id="es", exaggeration=WARMTH,
                           cfg_weight=LOOSE, temperature=VARIED)


def card_room(torch):
    """(libres, totales) en MB de la tarjeta, o None si no se puede saber."""
    try:
        free, total = torch.cuda.mem_get_info()
        return int(free // 2**20), int(total // 2**20)
    except Exception:                             # noqa: BLE001
        return None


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


def mark(stage, detail=""):
    print("ALPHA_STEP", stage, *([detail] if detail else []),
          file=sys.stderr, flush=True)


def main():
    channel = own_channel()                       # antes de importar nada que pueda escribir

    def answer(said):
        channel.write((json.dumps(said) + "\n").encode("utf-8"))
        channel.flush()

    stage = "IMPORT"
    try:
        mark(stage)
        # audio.py se ejecuta como guion suelto con -I, asi que el import
        # relativo no sirve: se trae por su carpeta, que es la de al lado.
        sys.path.insert(0, str(HERE))
        from audio import open_cuda_libraries
        found = open_cuda_libraries()
        print("ALPHA_CUDA_DIRS", found, file=sys.stderr, flush=True)
        import torch
        import torchaudio
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS

        stage = "MODEL"
        mark(stage)
        where = "cuda" if torch.cuda.is_available() else "cpu"
        room = card_room(torch) if where == "cuda" else None
        if room and room[0] < NEEDS:
            # Mejor decirlo que cargar: sin sitio, cada frase tardaria minutos.
            raise RuntimeError(f"La grafica solo tiene {room[0]} MB libres de {room[1]} y la voz "
                               f"necesita unos {NEEDS}. Cierra lo que la este usando (un juego, "
                               "otro programa de IA) y vuelve a abrir ALPHA.")
        engine = ChatterboxMultilingualTTS.from_pretrained(device=where)
        stage = "VOICE"
        mark(stage)
        # La voz de referencia se prepara UNA vez. Antes se volvia a leer y a
        # analizar el mismo archivo en cada frase: casi un segundo cada vez.
        engine.prepare_conditionals(str(VOICE), exaggeration=WARMTH)
        if where == "cuda" and "--probar" not in sys.argv:
            # La primera frase en la tarjeta paga su puesta en marcha. Se paga
            # aqui, al cargar, y no cuando alguien espera una respuesta. Y si la
            # tarjeta no va a poder, se sabe ahora.
            stage = "WARM"
            mark(stage)
            began = time.monotonic()
            speak(engine, "Hola.")
            print("ALPHA_WARM", round(time.monotonic() - began, 1), file=sys.stderr, flush=True)
            room = card_room(torch)
        if room:
            print("ALPHA_VRAM", room[0], room[1], file=sys.stderr, flush=True)
        print("ALPHA_SPEAK_READY", where, file=sys.stderr, flush=True)
    except BaseException as exc:                  # noqa: BLE001
        mark(stage, type(exc).__name__)
        print("ALPHA_WHY", " ".join(str(exc).split())[:400], file=sys.stderr, flush=True)
        return 1

    if "--probar" in sys.argv:
        # El instalador lo usa para bajar el modelo y ver que habla de verdad.
        wav = speak(engine, "Hola. Ya puedo hablar.")
        seconds = round(wav.shape[-1] / engine.sr, 2)
        print("ALPHA_SPEAK_OK", where, seconds, file=sys.stderr, flush=True)
        answer({"ok": True, "where": where, "seconds": seconds})
        return 0

    folder = Path(tempfile.mkdtemp(prefix="alpha-voz-"))
    count = 0
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        ident = None
        try:
            said = json.loads(line)
            # Cada respuesta lleva el numero de su peticion: quien escucha no
            # puede confundir la de esta frase con la de otra.
            ident = said.get("id")
            text = str(said.get("text", "")).strip()[:MOST]
            if not text:
                raise ValueError("sin texto")
            count += 1
            began = time.monotonic()
            wav = speak(engine, text)
            # Un archivo por frase, borrando el anterior: no se acumulan.
            path = folder / f"{count}.wav"
            torchaudio.save(str(path), wav, engine.sr)
            old = folder / f"{count - 1}.wav"
            if old.exists():
                os.unlink(old)
            answer({"ok": True, "id": ident, "wav": str(path),
                    "seconds": round(wav.shape[-1] / engine.sr, 2),
                    "took": round(time.monotonic() - began, 2)})
        except BaseException as exc:              # noqa: BLE001
            # Una frase que falla no mata la voz: se dice y se sigue.
            # Con el mensaje, no solo el tipo: «RuntimeError» a secas no dice si fue
            # la memoria de la grafica, el archivo de la voz u otra cosa.
            answer({"ok": False, "id": ident,
                    "why": (type(exc).__name__ + ": " + " ".join(str(exc).split()))[:300]})
    return 0


if __name__ == "__main__":
    sys.exit(main())
