"""Que version de cuDNN pide el ctranslate2 instalado. Imprime 8 o 9.

Vive aparte porque va dentro de un for /f de batch, y ahi una comilla simple
cortaria la orden en seco. Un archivo no tiene ese problema.
"""
import sys


def wanted(version: str) -> str:
    """ctranslate2 4.5 y posteriores piden cuDNN 9; las anteriores, la 8."""
    try:
        major, minor = (int(part) for part in version.split(".")[:2])
    except ValueError:
        return "9"  # Lo normal hoy; si se equivoca, pip lo rechaza y se ve.
    return "9" if (major, minor) >= (4, 5) else "8"


def main() -> int:
    try:
        import ctranslate2
    except ImportError:
        return 1
    # Con salto de linea, porque "set /p" de batch lee una linea.
    sys.stdout.write(wanted(str(ctranslate2.__version__)) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
