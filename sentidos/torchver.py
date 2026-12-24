"""Que PyTorch acaba de instalarse. Imprime "2.6.0 2.6.0".

Vive aparte porque va dentro de un `set /p` de batch, y una linea de Python con
comillas dentro de un `for /f` se parte en seco. Mismo truco que motor/cudnn.py.

Por que hace falta: chatterbox-tts fija la version de torch al dedillo
(torch==2.6.0 hoy). Si el instalador baja primero el torch mas nuevo del indice
de CUDA, pip lo tira despues para poner la version fijada desde PyPI, que en
Windows es la de procesador. Son gigas tirados y una voz lenta sin que nada lo
diga. Asi que primero se instala el motor, se mira que torch dejo puesto, y ESA
version se vuelve a traer del indice de CUDA.
"""

import sys


def installed():
    """Las versiones puestas, o cadenas vacias si no hay nada."""
    try:
        import importlib.metadata as data
    except ImportError:
        return "", ""
    out = []
    for name in ("torch", "torchaudio"):
        try:
            out.append(data.version(name))
        except Exception:
            out.append("")
    return out[0], out[1]


def plain(version):
    """La version sin la marca de la compilacion: 2.6.0+cu126 -> 2.6.0."""
    return version.split("+", 1)[0]


def flavour(version):
    """Que compilacion es: cu126, o "cpu" si no lleva marca.

    pip mira solo el numero, asi que con torch 2.6.0 de procesador ya puesto,
    pedir "torch==2.6.0" del indice de CUDA le parece satisfecho y no cambia
    nada. Hay que pedir "torch==2.6.0+cu126", que SI es otra version.
    """
    marca = version.split("+", 1)
    return marca[1] if len(marca) > 1 else "cpu"


def main():
    torch, audio = installed()
    if not torch or not audio:
        return 1
    print(plain(torch), plain(audio), flavour(torch))
    return 0


if __name__ == "__main__":
    sys.exit(main())
