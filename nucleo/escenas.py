"""Lo que ensena cada panel de la ventana.

La ventana tiene una escena por tema: la agenda con su calendario, el correo, los archivos, el PC.
Casi todo lo que pintan llega con el tablero. Aqui esta lo que se pide aparte, al abrir un panel:
el mes de la agenda, dia a dia (con las tareas que vencen en el), el buzon, los contactos, los
proyectos y las reuniones. Sale del disco de este PC y de su servidor de correo y va a la ventana: nada de esto pasa
por el modelo ni se guarda.
"""
from __future__ import annotations

from . import agenda, contactos, correo, programas, proyectos, reuniones, tareas
from .errores import Fallo

ABIERTO = "[La persona ha abierto en la ventana el correo"


def datos(dato: dict) -> dict:
    """Lo que pide un panel. `cual` dice cual: «agenda» (con `anio` y `mes`), «correo», «contactos»,
    «proyectos» o «reuniones» (con `n`, el que la ventana tiene elegido, y `visto`, lo ultimo que supo de LIV)."""
    cual = str(dato.get("cual") or "")
    if cual == "agenda":
        # Con las citas del mes van las tareas que vencen en el: el calendario ensena las dos cosas.
        return {"mes": agenda.del_mes(dato.get("anio"), dato.get("mes")),
                "tareas": tareas.del_mes(dato.get("anio"), dato.get("mes"))}
    if cual == "conexiones":
        return programas.panel()
    if cual == "correo":
        cuenta = correo.estado()
        if not cuenta["puesta"]:
            return {"cuenta": cuenta, "lista": None, "abierto": None}
        if dato.get("abre") is not None:
            # Un clic en un correo de la lista: se baja y se ensena. No se marca como leido.
            correo.lee(dato.get("abre"), str(dato.get("carpeta") or ""))
        elif dato.get("refresca") or correo.visto()["lista"] is None:
            correo.mira()
        visto = correo.visto()
        # Con el correo abierto va quien lo escribe y si ya es un contacto: la ventana ofrece guardarlo.
        return {"cuenta": cuenta, **visto, "remitente": contactos.remitente(visto.get("abierto"))}
    if cual == "contactos":
        return contactos.panel()
    if cual == "proyectos":
        return proyectos.panel(dato.get("n"), dato.get("visto"))
    if cual == "reuniones":
        return reuniones.panel(dato.get("n"), dato.get("visto"))
    raise Fallo("Ese panel no tiene datos aparte.", "ESCENA", 400)


def nota_de_abierto(vista: dict) -> str:
    """Lo que se le cuenta al modelo cuando la persona abre un correo con un clic: solo cual es,
    nada de lo que dice. Asi «contesta a este» tiene a que referirse."""
    abierto = vista.get("abierto") or {}
    return f"{ABIERTO} n.º {abierto.get('n')} de «{abierto.get('carpeta')}». Si habla de «este correo», es ese.]"
