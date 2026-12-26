"""El fallo que tuvo la 0.22.0 en un PC de verdad, repetido: instalar con LIV abierta y sus librerias cargadas.

No entra en las pruebas normales porque baja los paquetes de internet. Lo lanza el CI, en Windows y
en Linux, con un Python limpio y una casa vacia:

    LOCALAPPDATA=<carpeta vacia> python -E -s -B -m tests.paquetes_de_verdad
"""
import importlib
import subprocess
import sys

from nucleo import lugar, paquetes


def prepara() -> str:
    hecho = subprocess.run([sys.executable, "-E", "-s", "-B", "-m", "nucleo.prepara"], capture_output=True, text=True)
    print(hecho.stdout.strip() or "(prepara no ha tenido que hacer nada)", hecho.stderr.strip())
    assert hecho.returncode == 0, "prepara ha fallado"
    return hecho.stdout


def main() -> None:
    # 1. Como un PC con una version de antes: solo Claude y el lector, sin marca, en la carpeta de siempre.
    lugar.PAQUETES.mkdir(parents=True, exist_ok=True)
    paquetes.en_carpeta(lugar.PAQUETES, ["anthropic", "pypdf>=5,<8"])
    paquetes.al_camino()
    import pydantic_core                          # LIV abierta: Windows ya no deja borrar este archivo
    print("en uso:", pydantic_core.__file__)
    assert str(lugar.PAQUETES) in pydantic_core.__file__

    # 2. Con LIV abierta se conecta el primer programa: tiene que instalarse y poder usarse sin cerrar.
    paquetes.asegura("mcp")
    importlib.import_module("mcp.client.stdio")
    print("cliente de conectores:", sys.modules["mcp"].__file__)
    assert (lugar.PAQUETES / "pydantic_core" / "__init__.py").is_file(), "ha tocado la carpeta en uso"

    # 3. Al abrir la proxima vez, la vieja no se puede quitar mientras esta LIV la use; en Windows, entera.
    if sys.platform == "win32":
        prepara()
        assert (lugar.PAQUETES / "pydantic_core" / "__init__.py").is_file(), "ha borrado media carpeta en uso"

    # 4. Y el PC que ya quedo roto: una carpeta a medias tiene que repararse sola al abrir.
    rota = subprocess.run([sys.executable, "-E", "-s", "-B", "-c", """
import json, shutil
from nucleo import lugar, paquetes
buena = paquetes.carpeta()
(buena / paquetes.MARCA).unlink()
(buena / 'pydantic_core' / '__init__.py').unlink()
shutil.rmtree(buena / 'starlette', ignore_errors=True)
assert not paquetes.listos(), 'da por buena una carpeta rota'
"""], capture_output=True, text=True)
    assert rota.returncode == 0, rota.stderr
    assert "Listo: anthropic" in prepara(), "no la ha reparado"
    dicho = subprocess.run([sys.executable, "-E", "-s", "-B", "-c",
                            "from nucleo import nube, paquetes; paquetes.asegura('mcp'); paquetes.asegura('pypdf'); "
                            "print('reparada:', nube._sdk().__version__, paquetes.carpeta().name)"],
                           capture_output=True, text=True)
    assert dicho.returncode == 0, dicho.stderr
    print(dicho.stdout.strip())


if __name__ == "__main__":
    main()
    print("BIEN: se puede instalar con LIV abierta, y lo roto se repara solo.")
