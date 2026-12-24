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
from pathlib import Path

HERE = Path(__file__).resolve().parent
VOICE = HERE / "voz-alpha.wav"      # De quien es la voz. Sintetica, de nadie real.
MOST = 600                          # Caracteres por frase.
# Lo que se escogio escuchando, no a ojo: referencia expresiva y emocion alta.
# Con una referencia plana la voz sale plana, por mucho que subas esto.
WARMTH = 0.8
LOOSE = 0.3                         # Cuanto se deja llevar: mas bajo, mas suelta.
VARIED = 0.8


def mark(stage, detail=""):
    print("ALPHA_STEP", stage, *([detail] if detail else []),
          file=sys.stderr, flush=True)


def main():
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
        engine = ChatterboxMultilingualTTS.from_pretrained(device=where)
        print("ALPHA_SPEAK_READY", where, file=sys.stderr, flush=True)
    except BaseException as exc:                  # noqa: BLE001
        mark(stage, type(exc).__name__)
        print("ALPHA_WHY", " ".join(str(exc).split())[:400], file=sys.stderr, flush=True)
        return 1

    if "--probar" in sys.argv:
        # El instalador lo usa para bajar el modelo y ver que habla de verdad.
        wav = engine.generate("Hola. Ya puedo hablar.", language_id="es",
                              audio_prompt_path=str(VOICE),
                              exaggeration=WARMTH, cfg_weight=LOOSE,
                              temperature=VARIED)
        seconds = round(wav.shape[-1] / engine.sr, 2)
        print("ALPHA_SPEAK_OK", where, seconds, file=sys.stderr, flush=True)
        print(json.dumps({"ok": True, "where": where, "seconds": seconds}), flush=True)
        return 0

    folder = Path(tempfile.mkdtemp(prefix="alpha-voz-"))
    count = 0
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            said = json.loads(line)
            text = str(said.get("text", "")).strip()[:MOST]
            if not text:
                raise ValueError("sin texto")
            count += 1
            wav = engine.generate(text, language_id="es",
                                  audio_prompt_path=str(VOICE),
                                  exaggeration=WARMTH, cfg_weight=LOOSE,
                                  temperature=VARIED)
            # Un archivo por frase, borrando el anterior: no se acumulan.
            path = folder / f"{count}.wav"
            torchaudio.save(str(path), wav, engine.sr)
            old = folder / f"{count - 1}.wav"
            if old.exists():
                os.unlink(old)
            print(json.dumps({"ok": True, "wav": str(path),
                              "seconds": round(wav.shape[-1] / engine.sr, 2)}),
                  flush=True)
        except BaseException as exc:              # noqa: BLE001
            # Una frase que falla no mata la voz: se dice y se sigue.
            # Con el mensaje, no solo el tipo: «RuntimeError» a secas no dice si fue
            # la memoria de la grafica, el archivo de la voz u otra cosa.
            print(json.dumps({"ok": False, "why": (type(exc).__name__ + ": "
                                                   + " ".join(str(exc).split()))[:300]}),
                  flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
