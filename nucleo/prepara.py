"""Lo que hace falta antes de abrir LIV: sus paquetes, instalados una vez y comprobados.

Se hace aqui, en un proceso aparte y antes de abrir, para que con LIV abierta no haya que instalar
nada. Si lo que hay no carga (una instalacion a medias), se instala de nuevo en otra carpeta.
"""
import subprocess
import sys

from . import paquetes
from .errores import Fallo

SIN = {"pypdf": "leer PDF", "mcp": "conectar programas"}


def main() -> int:
    if paquetes.listos():
        paquetes.limpia()
        return 0
    print("Preparando lo que LIV necesita. Tarda un minuto, es una sola vez y hace falta internet...", flush=True)
    try:
        # Algunos Python vienen sin pip: se le pide que se lo ponga.
        con_pip = subprocess.run([sys.executable, "-m", "pip", "--version"],
                                 capture_output=True, timeout=60).returncode == 0
        if not con_pip:
            subprocess.run([sys.executable, "-m", "ensurepip", "--default-pip"],
                           capture_output=True, timeout=300)
        versiones = paquetes.instala()
    except (Fallo, OSError, subprocess.TimeoutExpired) as exc:
        dicho = f"{exc} [{exc.code}]" if isinstance(exc, Fallo) else f"No se ha podido lanzar ({type(exc).__name__})."
        print(dicho, flush=True)
        if not paquetes.abre_sin("anthropic"):
            print("Sin el paquete de Claude, LIV no puede abrir.", flush=True)
            return 1
        faltan = [que for nombre, que in SIN.items() if not paquetes.abre_sin(nombre)]
        print("LIV abre igual, pero todavia no podra " + " ni ".join(faltan or ["actualizarse"])
              + ". Lo intentara otra vez la proxima.", flush=True)
        return 0
    print("Listo: " + ", ".join(f"{n} {v}" for n, v in versiones.items()) + ".", flush=True)
    paquetes.limpia()
    return 0


if __name__ == "__main__":
    sys.exit(main())
