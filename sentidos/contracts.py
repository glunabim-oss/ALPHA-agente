"""El error que se puede ensenar a quien usa ALPHA. Los codigos son estables."""
import re


class Problem(Exception):
    """Solo mensajes aptos para la pantalla. Nunca incluir excepciones externas."""

    def __init__(self, message: str, code: str = "INPUT_INVALID", status: int = 400):
        if not re.fullmatch(r"[A-Z][A-Z0-9_]{1,47}", code):
            raise ValueError("Codigo de error no valido")
        self.code = code
        self.status = status
        super().__init__(message)
