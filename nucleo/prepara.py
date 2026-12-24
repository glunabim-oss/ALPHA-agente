"""Lo que hace falta antes de abrir ALPHA: el paquete de Claude, instalado una vez."""
import subprocess
import sys

from . import nube
from .errores import Fallo


def conectores_listos() -> None:
    """El cliente de MCP, solo si has configurado algun conector. Si falla, ALPHA abre igual."""
    from . import conectores
    if not conectores.configurados() or conectores.paquete_listo():
        return
    print("Instalando el cliente de conectores (MCP). Es una sola vez...", flush=True)
    try:
        conectores.instala()
        print("Listo: conectores.", flush=True)
    except Fallo as fallo:
        print(f"No se ha podido instalar: {fallo} [{fallo.code}]. ALPHA abre sin conectores.",
              flush=True)


def lector_listo() -> None:
    """El lector de PDF. Si no se puede instalar, ALPHA abre igual: solo no lee PDF."""
    from . import documentos
    if documentos.pdf_listo():
        return
    print("Instalando el lector de PDF. Es una sola vez...", flush=True)
    try:
        documentos.instala()
        print("Listo: lector de PDF.", flush=True)
    except Fallo as fallo:
        print(f"No se ha podido instalar: {fallo} [{fallo.code}]. ALPHA abre sin leer PDF.",
              flush=True)


def main() -> int:
    if nube.paquete_listo():
        lector_listo()
        conectores_listos()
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
    lector_listo()
    conectores_listos()
    return 0


if __name__ == "__main__":
    sys.exit(main())
