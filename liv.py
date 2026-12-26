"""Arranca LIV: el servidor local, la tecla de llamada, la voz y la ventana."""
from __future__ import annotations

import sys
import threading
import time

from nucleo import VERSION, conectores, correo, instala, limpia, lugar, nube, pc, personalidad, programas, tecla, ventana, vozpro
from nucleo.servidor import Liv, Servidor

SIN_VENTANA = 150          # segundos sin noticias de la ventana para darla por cerrada
# Lo que la ventana cuenta de su permiso de microfono.
MICRO = {"granted": "El microfono ya esta permitido en la ventana.",
         "prompt": "La ventana pedira permiso para usar el microfono la primera vez.",
         "denied": "El microfono esta bloqueado en la ventana: se permite en el candado, arriba a la izquierda."}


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
    try:
        if vozpro.asienta():                      # la voz de la casa, si no se eligio otra a mano
            print(f"LIV habla con su voz ({vozpro.CASA['nombre']}).")
        # Si esa voz tiene recargo de creditos, que se sepa. Aparte: no retrasa la ventana.
        threading.Thread(target=vozpro.mira_casa, daemon=True, name="liv-voz-casa").start()
    except Exception:                             # noqa: BLE001
        pass
    # Los conectores (MCP) arrancan aparte: uno lento no retrasa la ventana.
    threading.Thread(target=conectores.ACTIVOS.arranca, daemon=True, name="liv-mcp").start()
    liv = Liv()
    servidor = Servidor.en_casa(liv)             # misma direccion cada vez: el microfono queda permitido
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
    vista, micro, vigia = False, "", ventana.Vigia(proceso, servidor.enlace, lugar.VENTANA)
    try:
        while not liv.salir.wait(timeout=2):
            if liv.pulso and not vista:
                vista = True
                print("La ventana de LIV esta abierta y responde.", flush=True)
            elif not vista:
                aviso = vigia.mira()
                if aviso:
                    print(aviso, flush=True)
            if liv.micro and liv.micro != micro:
                micro = liv.micro
                print(MICRO.get(micro, ""), flush=True)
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
        programas.cierra()
    except Exception:                             # noqa: BLE001
        pass
    servidor.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
