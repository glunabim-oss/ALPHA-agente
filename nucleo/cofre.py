"""El cofre: como guarda LIV una clave en este PC.

La cifra Windows para la sesion de la persona (DPAPI): copiar el archivo a otro
PC, o abrirlo desde otra cuenta, no sirve de nada. Lo usan el correo y las
conexiones. Una clave no se escribe nunca en claro, ni en un registro, ni se le
pasa a Claude.
"""
from __future__ import annotations

import base64
import sys


def dpapi(datos: bytes, cifrar: bool) -> bytes:
    """El cifrado de Windows para datos de un usuario: solo su sesion los vuelve a abrir."""
    import ctypes
    from ctypes import wintypes

    class Trozo(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    funcion = crypt32.CryptProtectData if cifrar else crypt32.CryptUnprotectData
    funcion.argtypes = [ctypes.POINTER(Trozo), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Trozo)]
    funcion.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    tampon = ctypes.create_string_buffer(datos, len(datos))
    entra = Trozo(len(datos), ctypes.cast(tampon, ctypes.POINTER(ctypes.c_char)))
    sale = Trozo()
    if not funcion(ctypes.byref(entra), None, None, None, None, 0x1, ctypes.byref(sale)):   # 0x1: sin ventanas
        raise OSError(ctypes.get_last_error(), "Windows no ha querido cifrar")
    try:
        return ctypes.string_at(sale.pbData, sale.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(sale.pbData, ctypes.c_void_p))


def cifra(clave: str) -> dict:
    crudo = clave.encode("utf-8")
    if sys.platform == "win32":
        return {"como": "windows", "dato": base64.b64encode(dpapi(crudo, True)).decode("ascii")}
    return {"como": "claro", "dato": base64.b64encode(crudo).decode("ascii")}       # fuera de Windows: solo pruebas


def abre(secreto) -> str:
    """La clave guardada. ValueError u OSError si no se puede abrir (otro PC, otra cuenta, un archivo roto)."""
    secreto = secreto if isinstance(secreto, dict) else {}
    crudo = base64.b64decode(str(secreto.get("dato") or ""), validate=True)
    if secreto.get("como") == "windows":
        crudo = dpapi(crudo, False)
    return crudo.decode("utf-8")
