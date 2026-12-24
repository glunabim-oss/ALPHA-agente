"""Lo que hace falta antes de abrir ALPHA: el paquete de Claude, instalado una vez."""
import subprocess
import sys

from . import nube
from .errores import Fallo


def main() -> int:
    if nube.paquete_listo():
        return 0
    print("Instalando el paquete de Claude. Es una sola vez y necesita internet...", flush=True)
    try:
        # Algunos Python vienen sin pip: se le pide que se lo ponga.
        con_pip = subprocess.run([sys.executable, "-m", "pip", "--version"],
                                 capture_output=True, timeout=60).returncode == 0
        if not con_pip:
            subprocess.run([sys.executable, "-m", "ensurepip", "--default-pip"],
                           capture_output=True, timeout=300)
        hecho = nube.instala()
    except Fallo as fallo:
        print(f"No se ha podido: {fallo} [{fallo.code}]", flush=True)
        return 1
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"No se ha podido lanzar la instalacion ({type(exc).__name__}).", flush=True)
        return 1
    print(f"Listo: paquete de Claude {hecho['version']}.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
