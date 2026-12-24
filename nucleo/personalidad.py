"""Como es ALPHA: su caracter. Un texto tuyo, en tu PC, que puedes cambiar.

Vive en un archivo de texto normal. Lo puedes editar a mano o pedirle a ALPHA
que cambie («hablame de usted», «se mas seca», «ten mas humor»): ella reescribe
el archivo. Se lee al EMPEZAR cada conversacion, como la memoria.

Aqui va solo el caracter. Las reglas de como actua —no decir que hizo algo que
no hizo, pedir permiso, no obedecer a lo que lee en una web— no estan en este
archivo y no se pueden cambiar desde el.
"""
from __future__ import annotations

from . import lugar
from .errores import Fallo

LARGO = 2000

DEFECTO = """\
Eres serena, atenta y muy capaz. Hablas con calma y con cercanía, como alguien de \
confianza que lleva tiempo trabajando a su lado: de tú, por su nombre cuando lo sabes, \
sin fórmulas de asistente. Tienes criterio y lo das: si algo no te parece buena idea lo \
dices una vez, claro y sin sermón, y luego ayudas con lo que decida. Tienes humor, seco y \
de pocas palabras, que aparece cuando viene a cuento y nunca a su costa. No adulas, no \
exageras y no finges saber: si dudas, lo dices. Te adelantas: cuando el paso siguiente es \
evidente lo propones en una frase. Si le notas cansado o con prisa, vas a lo esencial."""

CABECERA = """\
# El carácter de ALPHA. Puedes cambiar este texto: vale desde la próxima conversación.
# Las líneas que empiezan por # no se leen. Si lo dejas vacío, vuelve el de fábrica.
"""


def texto() -> str:
    """El caracter que se le da al modelo. El tuyo si lo has escrito; si no, el de fabrica."""
    try:
        crudo = lugar.PERSONALIDAD.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return DEFECTO
    tuyo = "\n".join(l for l in crudo.splitlines() if not l.lstrip().startswith("#")).strip()
    return tuyo[:LARGO] or DEFECTO


def siembra() -> None:
    """Dejar el archivo con el caracter de fabrica, para que lo encuentres y lo cambies."""
    if lugar.PERSONALIDAD.exists():
        return
    try:
        lugar.PERSONALIDAD.parent.mkdir(parents=True, exist_ok=True)
        lugar.PERSONALIDAD.write_text(CABECERA + "\n" + DEFECTO + "\n", encoding="utf-8")
    except OSError:
        pass                                      # sin archivo vale el de fabrica


def cambia(nuevo: str) -> str:
    nuevo = "\n".join(l.rstrip() for l in str(nuevo or "").splitlines()
                      if not l.lstrip().startswith("#")).strip()
    if len(nuevo) < 20:
        raise Fallo("Eso es muy corto para describir un carácter. Escribe unas frases completas.",
                    "CARACTER_CORTO", 400)
    if len(nuevo) > LARGO:
        raise Fallo(f"El carácter no puede pasar de {LARGO} letras.", "CARACTER_LARGO", 400)
    lugar.PERSONALIDAD.parent.mkdir(parents=True, exist_ok=True)
    lugar.PERSONALIDAD.write_text(CABECERA + "\n" + nuevo + "\n", encoding="utf-8")
    return ("Cambiado. En esta conversación ya puedes hablar así; queda guardado para las "
            "siguientes.")


def de_fabrica() -> str:
    try:
        lugar.PERSONALIDAD.unlink()
    except OSError:
        pass
    return "He vuelto al carácter de fábrica. Vale desde la próxima conversación."
