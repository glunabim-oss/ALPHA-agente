"""Arranca ALPHA: el servidor local, la tecla de llamada, la voz y la ventana."""
from __future__ import annotations

import sys
import threading
import time

from nucleo import VERSION, conectores, correo, instala, limpia, lugar, nube, pc, personalidad, tecla, ventana
from nucleo.servidor import Alpha, Servidor

SIN_VENTANA = 150          # segundos sin noticias de la ventana para darla por cerrada


def main() -> int:
    for salida in (sys.stdout, sys.stderr):       # una consola que no pinta tildes no tumba ALPHA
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
    threading.Thread(target=conectores.ACTIVOS.arranca, daemon=True, name="alpha-mcp").start()
    alpha = Alpha()
    servidor = Servidor(alpha)
    threading.Thread(target=servidor.serve_forever, daemon=True, name="alpha-servidor").start()

    def llamada():
        alpha.llamada.set()
        pc.al_frente("ALPHA")
    tecla.pon(llamada)
    try:
        # El paquete de Claude, cargado antes de la primera frase y sin retrasar la ventana.
        threading.Thread(target=nube.calienta, daemon=True, name="alpha-nube").start()
        # Y una mirada a la bandeja de entrada, si hay cuenta puesta: la ventana dice si hay correo nuevo.
        threading.Thread(target=correo.ronda, args=(alpha.salir,), daemon=True, name="alpha-correo").start()
        alpha.sentidos.calienta()                 # la voz tarda en cargar: que no lo pague la primera frase
    except Exception:                             # noqa: BLE001
        pass
    proceso = ventana.abre(servidor.enlace, lugar.VENTANA)
    print(f"ALPHA {VERSION} en marcha.")
    # Solo si se ha elegido oir y hablar con los motores de este PC: si falta el
    # oido, se instala solo, con la ventana ya abierta. En linea no se instala nada.
    try:
        if lugar.modo() == "local":
            instala.automatica(alpha.sentidos.cierra, alpha.sentidos.recarga,
                               lambda texto: print(texto, flush=True))
    except Exception as exc:                      # noqa: BLE001
        print(f"No he podido empezar la instalacion del oido: {exc!r}")
    if proceso is None:
        # No se imprime el enlace con su clave salvo que no quede otra.
        print("No encuentro Edge ni Chrome. Abre esta direccion en tu navegador:")
        print(servidor.enlace)
    else:
        print("Esta ventana negra puede quedarse minimizada. Para cerrar ALPHA, usa «cerrar».")
        ventana.minimiza_consola()
    vista = False
    try:
        while not alpha.salir.wait(timeout=2):
            if alpha.pulso and not vista:
                vista = True
                print("La ventana de ALPHA esta abierta y responde.", flush=True)
            # La ventana da señales cada segundo y medio. Si deja de darlas, se cerro.
            if alpha.pulso and time.monotonic() - alpha.pulso > SIN_VENTANA:
                break
    except KeyboardInterrupt:
        pass
    tecla.quita()
    try:
        alpha.sentidos.cierra()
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
