"""Arranca LIV: el servidor local, la tecla de llamada, la voz y la ventana."""
from __future__ import annotations

import sys
import threading
import time

from nucleo import VERSION, conectores, correo, instala, limpia, lugar, nube, pc, personalidad, tecla, ventana
from nucleo.servidor import Liv, Servidor

SIN_VENTANA = 150          # segundos sin noticias de la ventana para darla por cerrada


def main() -> int:
    for salida in (sys.stdout, sys.stderr):       # una consola que no pinta tildes no tumba LIV
        try:
            salida.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    # Antes de cargar nada: los motores que quedaron vivos de otras veces ocupan la
    # tarjeta y hacen que la voz no quepa.
    viejos = limpia.huerfanos()
    if viejos:
        print(f"He cerrado {viejos} motor(es) de voz que quedaron abiertos de antes.")
    personalidad.siembra()                        # deja a la vista el archivo del caracter
    # Los conectores (MCP) arrancan aparte: uno lento no retrasa la ventana.
    threading.Thread(target=conectores.ACTIVOS.arranca, daemon=True, name="liv-mcp").start()
    liv = Liv()
    servidor = Servidor(liv)
    threading.Thread(target=servidor.serve_forever, daemon=True, name="liv-servidor").start()

    def llamada():
        liv.llamada.set()
        pc.al_frente("LIV")
    tecla.pon(llamada)
    try:
        # El paquete de Claude, cargado antes de la primera frase y sin retrasar la ventana.
        threading.Thread(target=nube.calienta, daemon=True, name="liv-nube").start()
        # Y una mirada a la bandeja de entrada, si hay cuenta puesta: la ventana dice si hay correo nuevo.
        threading.Thread(target=correo.ronda, args=(liv.salir,), daemon=True, name="liv-correo").start()
        liv.sentidos.calienta()                 # la voz tarda en cargar: que no lo pague la primera frase
    except Exception:                             # noqa: BLE001
        pass
    proceso = ventana.abre(servidor.enlace, lugar.VENTANA)
    print(f"LIV {VERSION} en marcha.")
    # Solo si se ha elegido oir y hablar con los motores de este PC: si falta el
    # oido, se instala solo, con la ventana ya abierta. En linea no se instala nada.
    try:
        if lugar.modo() == "local":
            instala.automatica(liv.sentidos.cierra, liv.sentidos.recarga,
                               lambda texto: print(texto, flush=True))
    except Exception as exc:                      # noqa: BLE001
        print(f"No he podido empezar la instalacion del oido: {exc!r}")
    if proceso is None:
        # No se imprime el enlace con su clave salvo que no quede otra.
        print("No encuentro Edge ni Chrome. Abre esta direccion en tu navegador:")
        print(servidor.enlace)
    else:
        print("Esta ventana negra puede quedarse minimizada. Para cerrar LIV, usa «cerrar».")
        ventana.minimiza_consola()
    vista = False
    try:
        while not liv.salir.wait(timeout=2):
            if liv.pulso and not vista:
                vista = True
                print("La ventana de LIV esta abierta y responde.", flush=True)
            # La ventana da señales cada segundo y medio. Si deja de darlas, se cerro.
            if liv.pulso and time.monotonic() - liv.pulso > SIN_VENTANA:
                break
    except KeyboardInterrupt:
        pass
    tecla.quita()
    try:
        liv.sentidos.cierra()
    except Exception:                             # noqa: BLE001
        pass
    try:
        conectores.ACTIVOS.cierra()
    except Exception:                             # noqa: BLE001
        pass
    servidor.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
