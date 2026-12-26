"""Hablar mientras se escribe: la respuesta se corta en frases y cada una se dice en cuanto esta.

Esperar a tener la respuesta entera para empezar a hablar es lo que hace que un
asistente parezca lento. Aqui la primera frase suena mientras el modelo sigue
escribiendo las demas.
"""
from __future__ import annotations

import queue
import re
import threading
import time

FIN_DE_FRASE = re.compile(r"(?<=[.!?…])[\"»)]?\s+|\n+")
CORTA = 12                 # una frase mas corta que esto se junta con la siguiente
LARGA = 280                # y una mas larga se parte: la voz admite 600 letras
SOBRA = re.compile(r"https?://\S+|[*_#`>|\[\]]")
NOMBRE = re.compile(r"\bLIV\b")


def nombra(texto: str) -> str:
    """El nombre, como se dice. Escrito en mayusculas, una voz puede deletrearlo o leerlo como
    el numero romano (cincuenta y cuatro): a la voz le llega siempre «Liv»."""
    return NOMBRE.sub("Liv", str(texto))


def limpia(texto: str) -> str:
    """Lo que se puede decir en voz alta: sin direcciones web ni marcas, y con el nombre como se dice."""
    return " ".join(SOBRA.sub(" ", nombra(texto)).split())


def parte(frase: str) -> list[str]:
    """Trozos de un largo que la voz diga bien, cortando por las comas si hace falta."""
    frase = limpia(frase)
    out = []
    while len(frase) > LARGA:
        corte = max(frase.rfind(", ", 0, LARGA), frase.rfind(" ", 0, LARGA))
        corte = corte if corte > 40 else LARGA
        out.append(frase[:corte + 1].strip())
        frase = frase[corte + 1:].strip()
    return out + [frase] if frase else out


class Hablador:
    """Recibe el texto a trozos y va emitiendo el audio de cada frase, en orden.

    `di(texto)` devuelve los bytes del audio, o None si no hay voz. `emite`
    recibe {"t":"voz","n":k} por cada frase lista y {"t":"_voz_fin"} al acabar.
    """

    def __init__(self, emite, di, guarda):
        self.emite, self.di, self.guarda = emite, di, guarda
        self.resto = ""
        self.cola: queue.Queue = queue.Queue()
        self.callada = threading.Event()
        self.muda = False
        self.hilo = threading.Thread(target=self._habla, daemon=True, name="liv-habla")
        self.hilo.start()

    def alimenta(self, trozo: str) -> None:
        self.resto += trozo
        while True:
            corte = None
            for hallado in FIN_DE_FRASE.finditer(self.resto):
                if hallado.start() >= CORTA:
                    corte = hallado
                    break
            if corte is None:
                return
            frase, self.resto = self.resto[:corte.start()], self.resto[corte.end():]
            self._encola(frase)

    def corta(self) -> None:
        """Lo que quede, aunque no acabe en punto: el modelo ha parado de escribir."""
        frase, self.resto = self.resto, ""
        self._encola(frase)

    def _encola(self, frase: str) -> None:
        for trozo in parte(frase):
            if re.search(r"\w", trozo):
                self.cola.put(trozo)

    def cierra(self) -> None:
        self.corta()
        self.cola.put(None)

    def calla(self) -> None:
        self.callada.set()

    def _habla(self) -> None:
        while True:
            frase = self.cola.get()
            if frase is None:
                break
            if self.callada.is_set():
                continue
            audio = None
            if not self.muda:
                empezo = time.monotonic()
                try:
                    audio = self.di(frase)
                except Exception:                 # noqa: BLE001 - la voz no tumba el turno
                    audio = None
                # Cuanto tardo esa frase y si salio: para la caja negra, no para la pantalla.
                self.emite({"t": "_dicha", "s": round(time.monotonic() - empezo, 1),
                            "ok": audio is not None, "letras": len(frase)})
            if audio is None:
                # Sin voz natural no se insiste: desde aqui, cada frase se le pasa a la
                # pantalla para que la diga con la voz del sistema. Solo las que faltan:
                # mandar el texto entero repetia en otra voz lo que ya habia sonado.
                self.muda = True
                self.emite({"t": "muda", "d": frase})
                continue
            if not self.callada.is_set():
                self.emite({"t": "voz", "n": self.guarda(audio)})
        self.emite({"t": "_voz_fin"})
