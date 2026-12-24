"""Habilidades: instrucciones guardadas para tareas concretas.

Una habilidad es una carpeta con un SKILL.md dentro, en el mismo formato que
las «Agent Skills» de Anthropic: arriba, entre dos lineas `---`, su nombre y
para que sirve; debajo, las instrucciones. Asi sirven tal cual las que ya hay
publicadas, y las que escribas tu o escriba ALPHA.

    habilidades/
      buenos-dias/
        SKILL.md

Al modelo se le ensena solo el nombre y la descripcion de cada una (pocas
palabras, siempre las mismas). Las instrucciones enteras las pide con la
herramienta `habilidad` cuando le hacen falta: una habilidad que no se usa no
cuesta nada.

Hay dos carpetas: la que trae ALPHA y la tuya, en tu PC. Si dos se llaman
igual, gana la tuya.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import lugar
from .errores import Fallo

DE_FABRICA = Path(__file__).resolve().parent.parent / "habilidades"
NOMBRE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
CUANTAS = 40               # las que se anuncian al modelo
DESCRIBE = 300             # letras de descripcion
CABE = 12000               # letras de instrucciones que se entregan de una vez
ANEXO = 20000


def _carpetas() -> list[Path]:
    return [DE_FABRICA, lugar.HABILIDADES]       # la tuya despues: pisa a la de fabrica


def _lee(skill: Path) -> tuple[dict, str] | None:
    """La cabecera y el cuerpo de un SKILL.md. None si no es una habilidad legible."""
    try:
        crudo = skill.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return None
    lineas = crudo.splitlines()
    if not lineas or lineas[0].strip() != "---":
        return None
    try:
        fin = next(i for i, l in enumerate(lineas[1:], 1) if l.strip() == "---")
    except StopIteration:
        return None
    cabecera = {}
    for linea in lineas[1:fin]:
        clave, dos, valor = linea.partition(":")
        if dos and clave.strip() and not clave.startswith((" ", "\t", "#")):
            cabecera[clave.strip().lower()] = valor.strip().strip("\"'")
    return cabecera, "\n".join(lineas[fin + 1:]).strip()


def todas() -> dict[str, dict]:
    """Las habilidades que hay, por nombre: {descripcion, carpeta, tuya}."""
    hay: dict[str, dict] = {}
    for carpeta in _carpetas():
        try:
            dentro = sorted(p for p in carpeta.iterdir() if p.is_dir())
        except OSError:
            continue
        for sitio in dentro:
            leida = _lee(sitio / "SKILL.md")
            if leida is None:
                continue
            cabecera, _ = leida
            nombre = (cabecera.get("name") or sitio.name).strip().lower()
            if not NOMBRE.fullmatch(nombre):
                continue
            hay[nombre] = {"descripcion": " ".join(cabecera.get("description", "").split())[:DESCRIBE],
                           "carpeta": sitio, "tuya": carpeta == lugar.HABILIDADES}
    return hay


def para_el_modelo() -> str:
    """El trozo de instrucciones que las anuncia. Vacio si no hay ninguna."""
    hay = todas()
    if not hay:
        return ""
    lineas = [f"- {nombre}: {dato['descripcion'] or 'sin descripción'}"
              for nombre, dato in sorted(hay.items())[:CUANTAS]]
    return ("\n\nHABILIDADES\nTienes instrucciones guardadas para tareas concretas. Cuando lo "
            "que te piden encaje con una, cárgala con la herramienta `habilidad` antes de "
            "actuar y síguela. No la leas en voz alta.\n" + "\n".join(lineas))


def carga(nombre: str, archivo: str = "") -> str:
    """Las instrucciones de una habilidad, o uno de los archivos que la acompanan."""
    nombre = str(nombre or "").strip().lower()
    dato = todas().get(nombre)
    if dato is None:
        hay = ", ".join(sorted(todas())) or "ninguna"
        raise Fallo(f"No hay ninguna habilidad llamada «{nombre}». Las que hay: {hay}.",
                    "HABILIDAD_NO", 404)
    carpeta: Path = dato["carpeta"]
    archivo = str(archivo or "").strip()
    if archivo:
        pedido = (carpeta / archivo).resolve()
        if carpeta.resolve() not in pedido.parents or not pedido.is_file():
            raise Fallo(f"Esa habilidad no tiene ningún archivo «{archivo}».", "HABILIDAD_ARCHIVO", 404)
        try:
            return pedido.read_text(encoding="utf-8-sig")[:ANEXO]
        except (OSError, UnicodeError):
            raise Fallo("Ese archivo no es de texto.", "HABILIDAD_ARCHIVO", 415) from None
    _, cuerpo = _lee(carpeta / "SKILL.md")
    otros = sorted(str(p.relative_to(carpeta)).replace("\\", "/") for p in carpeta.rglob("*")
                   if p.is_file() and p.name != "SKILL.md")[:30]
    texto = cuerpo[:CABE]
    if otros:
        texto += ("\n\n[Esta habilidad trae además estos archivos; pídelos con `habilidad` y su "
                  "nombre en `archivo` si las instrucciones los mencionan: " + ", ".join(otros) + "]")
    return texto or "Esta habilidad no tiene instrucciones escritas."


def guarda(nombre: str, descripcion: str, instrucciones: str) -> str:
    """Escribir una habilidad tuya. Si ya existe una tuya con ese nombre, la reemplaza."""
    nombre = str(nombre or "").strip().lower()
    if not NOMBRE.fullmatch(nombre) or len(nombre) > 40:
        raise Fallo("El nombre de una habilidad va en minúsculas, con letras, números y guiones: "
                    "por ejemplo «informe-semanal».", "HABILIDAD_NOMBRE", 400)
    descripcion = " ".join(str(descripcion or "").split())[:DESCRIBE]
    instrucciones = str(instrucciones or "").strip()
    if len(descripcion) < 15:
        raise Fallo("La descripción tiene que decir para qué sirve y cuándo usarla, en una frase.",
                    "HABILIDAD_DESCRIPCION", 400)
    if len(instrucciones) < 30:
        raise Fallo("Las instrucciones están casi vacías.", "HABILIDAD_VACIA", 400)
    if len(instrucciones) > CABE:
        raise Fallo(f"Las instrucciones no pueden pasar de {CABE} letras.", "HABILIDAD_LARGA", 400)
    sitio = lugar.HABILIDADES / nombre
    sitio.mkdir(parents=True, exist_ok=True)
    (sitio / "SKILL.md").write_text(
        f"---\nname: {nombre}\ndescription: {descripcion}\n---\n\n{instrucciones}\n", encoding="utf-8")
    return (f"Guardada la habilidad «{nombre}». Puedes usarla ya cargándola con `habilidad`; "
            "aparecerá en tu lista desde la próxima conversación.")


def borra(nombre: str) -> str:
    """Quitar una habilidad tuya. Las que trae ALPHA no se borran."""
    nombre = str(nombre or "").strip().lower()
    dato = todas().get(nombre)
    if dato is None:
        raise Fallo(f"No hay ninguna habilidad llamada «{nombre}».", "HABILIDAD_NO", 404)
    if not dato["tuya"]:
        raise Fallo("Esa habilidad viene con ALPHA y no se puede borrar.", "HABILIDAD_FIJA", 400)
    import shutil
    shutil.rmtree(dato["carpeta"], ignore_errors=True)
    return f"Borrada la habilidad «{nombre}»."
