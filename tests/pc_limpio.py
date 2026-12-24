"""Lo que se mira en un Windows recién estrenado, sin gráfica y sin nada instalado.

No es una prueba de unittest: la lanza el CI en un Windows de GitHub después de
INICIAR_ALPHA.cmd y PREPARAR_VOZ.cmd, con el Python que ALPHA se trajo sola.
Oye de verdad: transcribe con el procesador la voz que viene en el ZIP.
"""
import sys
import time
from pathlib import Path

from nucleo import lugar, maquina, nube
from nucleo.servidor import Alpha

RAIZ = Path(__file__).resolve().parents[1]


def main() -> int:
    from sentidos import voice
    mal = []

    def mira(que, bien, detalle=""):
        print(("  BIEN  " if bien else "  MAL   ") + que + (("  ·  " + str(detalle)) if detalle else ""), flush=True)
        if not bien:
            mal.append(que)

    propio = lugar.AGENTE.parent / "python312"
    mira("Corre con el Python que ALPHA se trajo", Path(sys.executable).parent == propio, sys.executable)
    mira("Es Python 3.12 de 64 bits", sys.version_info[:2] == (3, 12) and sys.maxsize > 2 ** 32, sys.version.split()[0])
    mira("El paquete de Claude está en la carpeta de ALPHA", nube.paquete_listo())
    equipo = maquina.mira()
    quiere = maquina.plan(equipo)
    mira("Reconoce el procesador y la memoria", bool(equipo["cpu"]) and equipo["nucleos"] > 0 and equipo["ram_gb"] > 1,
         maquina.texto(equipo))
    mira("Ve que no hay tarjeta NVIDIA y planea en consecuencia",
         (quiere["oido"], quiere["donde"], quiere["voz_natural"]) == ("small", "cpu", False),
         quiere["frase"] + " (" + quiere["porque"] + ")")
    mira("Tras PREPARAR_VOZ.cmd no falta nada de lo que este PC puede usar",
         maquina.estado()["falta"] == [], maquina.estado()["falta"])
    estado = Alpha().estado()
    mira("La ventana recibe qué equipo es", estado["equipo"]["texto"] == maquina.texto(equipo))
    mira("El oído consta como instalado", estado["oido"]["listo"], estado["oido"])
    mira("Sin gráfica bajó solo el oído pequeño", voice.ears_here() == ["small"], voice.ears_here())

    voz = (RAIZ / "sentidos" / "voz-alpha.wav").read_bytes()          # 9 s de habla, a 24 kHz
    sentidos = Alpha().sentidos
    for vuelta in ("en frío, cargando el modelo", "ya cargado"):
        empezo = time.monotonic()
        try:
            dicho = sentidos.oye(voz)
        except Exception as fallo:                                    # noqa: BLE001
            dicho = f"FALLO: {fallo!r}"
        tardo = time.monotonic() - empezo
        entiende = all(palabra in dicho.lower() for palabra in ("gabriel", "reuni", "martes"))
        mira(f"Entiende 9 s de habla ({vuelta}) en {tardo:.1f} s", entiende, dicho)
    mira("Oye con el procesador", voice.chosen_device() == "cpu", voice.chosen_device())
    mira("Ya cargado, tarda menos de lo que dura el audio", tardo < 9, f"{tardo:.1f} s")
    voice.retire_hearing()
    print()
    print("TODO BIEN" if not mal else "FALLA: " + "; ".join(mal))
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
