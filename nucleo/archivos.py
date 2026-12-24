"""Tus archivos: buscarlos, leerlos y dejarte uno escrito.

Dos limites que no se negocian: ALPHA solo mira dentro de tu carpeta de usuario,
y nunca en los sitios donde viven claves y contrasenas. Leer un archivo es
mandarlo a Claude, asi que cada lectura se ve en la pantalla.
"""
from __future__ import annotations

import os
import re
import time
import zipfile
from pathlib import Path

from . import pc
from .errores import Fallo

TEXTO = {".txt", ".md", ".csv", ".json", ".log", ".ini", ".xml", ".html", ".htm",
         ".py", ".js", ".ts", ".css", ".bat", ".cmd", ".ps1", ".yaml", ".yml",
         ".toml", ".tex", ".rtf", ".srt", ".sql"}
# Donde no se entra: claves, perfiles de navegador, lo interno de los programas.
VETADO = {"appdata", ".ssh", ".gnupg", ".aws", ".azure", ".kube", ".config",
          ".docker", "application data", "cookies", "ntuser.dat"}
SALTA = VETADO | {"node_modules", ".git", "__pycache__", "$recycle.bin", ".venv", "venv"}
TOPE = 60_000              # letras que se leen de un archivo
SITIOS = ("escritorio", "documentos", "descargas")


def casa() -> Path:
    return Path.home().resolve()


def _dentro(ruta: Path) -> Path:
    """La ruta, comprobada: dentro de tu carpeta y fuera de lo vetado."""
    try:
        real = Path(os.path.expandvars(str(ruta))).expanduser().resolve()
    except (OSError, RuntimeError) as exc:
        raise Fallo("Esa ruta no se puede leer.", "RUTA_MALA", 400) from exc
    raiz = casa()
    if real != raiz and raiz not in real.parents:
        raise Fallo("Solo miro dentro de tu carpeta de usuario.", "RUTA_FUERA", 403)
    partes = {p.lower() for p in real.relative_to(raiz).parts}
    if partes & VETADO or real.name.lower().startswith(("clave", "id_rsa", "id_ed25519")):
        raise Fallo("Ahi no entro: es donde se guardan claves y datos de programas.",
                    "RUTA_VETADA", 403)
    return real


def raices(donde: str = "") -> list[Path]:
    """Las carpetas donde se busca: una, o las tres de siempre."""
    if donde:
        sitio = pc.carpeta(donde)
        if sitio is None:
            ruta = Path(os.path.expandvars(donde)).expanduser()
            sitio = ruta if ruta.is_absolute() and ruta.is_dir() else None
        if sitio is None:
            raise Fallo(f"No encuentro la carpeta «{donde}».", "CARPETA_NADA", 404)
        return [_dentro(sitio)]
    out = []
    for nombre in SITIOS:
        sitio = pc.carpeta(nombre)
        if sitio is not None and sitio.resolve() not in out:
            out.append(sitio.resolve())
    return out or [casa()]


def buscar(nombre: str, donde: str = "", tope: int = 30, segundos: float = 8.0) -> str:
    """Archivos y carpetas cuyo nombre contiene todas las palabras dichas."""
    palabras = pc.plano(nombre).replace("*", " ").split()
    if not palabras:
        raise Fallo("Dime que nombre buscar.", "BUSCA_VACIO", 400)
    hallados, limite, cortado = [], time.monotonic() + segundos, False
    for raiz in raices(donde):
        for actual, carpetas, ficheros in os.walk(raiz):
            carpetas[:] = [c for c in carpetas
                           if c.lower() not in SALTA and not c.startswith(".")]
            if len(Path(actual).relative_to(raiz).parts) >= 6:
                carpetas[:] = []
            for item in carpetas + ficheros:
                if all(p in pc.plano(item) for p in palabras):
                    hallados.append(Path(actual) / item)
            if len(hallados) >= tope * 4 or time.monotonic() > limite:
                cortado = True
                break
        if cortado:
            break
    if not hallados:
        return f"No hay nada con «{nombre}» en " + ", ".join(str(r) for r in raices(donde)) + "."

    def fecha(ruta):
        try:
            return ruta.stat().st_mtime
        except OSError:
            return 0.0
    hallados.sort(key=fecha, reverse=True)           # lo mas reciente, primero
    lineas = []
    for ruta in hallados[:tope]:
        try:
            dato = ruta.stat()
            que = "carpeta" if ruta.is_dir() else f"{max(1, dato.st_size // 1024)} KB"
            cuando = time.strftime("%d/%m/%Y", time.localtime(dato.st_mtime))
        except OSError:
            que, cuando = "?", "?"
        lineas.append(f"{ruta} · {que} · {cuando}")
    cola = "\n(hay mas: afina el nombre)" if cortado or len(hallados) > tope else ""
    return "\n".join(lineas) + cola


def _docx(ruta: Path) -> str:
    """El texto de un Word, sin abrir Word: es un zip con un XML dentro."""
    try:
        with zipfile.ZipFile(ruta) as paquete:
            crudo = paquete.read("word/document.xml").decode("utf-8", "replace")
    except (OSError, KeyError, zipfile.BadZipFile) as exc:
        raise Fallo("Ese Word no se deja leer.", "LEER_FALLO", 422) from exc
    crudo = re.sub(r"</w:p>", "\n", crudo)
    crudo = re.sub(r"<w:tab/>", "\t", crudo)
    texto = re.sub(r"<[^>]+>", "", crudo)
    for marca, letra in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'),
                         ("&apos;", "'")):
        texto = texto.replace(marca, letra)
    return texto


def leer(ruta: str, al_tocar=None) -> str:
    """El texto de un archivo tuyo. Lo que devuelve sale del PC hacia Claude.
    Si alguien quiere enterarse de que archivo se leyo (los paneles), se le avisa."""
    real = _dentro(Path(str(ruta or "").strip().strip('"')))
    if not real.is_file():
        raise Fallo("Ese archivo no existe.", "LEER_NADA", 404)
    tipo = real.suffix.lower()
    if tipo == ".docx":
        texto = _docx(real)
    elif tipo in TEXTO or tipo == "":
        try:
            crudo = real.read_bytes()[:TOPE * 4]
        except OSError as exc:
            raise Fallo(f"No se ha podido leer ({type(exc).__name__}).",
                        "LEER_FALLO", 502) from exc
        if b"\x00" in crudo[:2000]:
            raise Fallo("Eso no es un archivo de texto.", "LEER_TIPO", 415)
        for como in ("utf-8-sig", "cp1252"):
            try:
                texto = crudo.decode(como)
                break
            except UnicodeDecodeError:
                continue
        else:
            texto = crudo.decode("latin-1")
    else:
        raise Fallo(f"No se leer archivos {tipo}. Leo texto y Word (.docx).",
                    "LEER_TIPO", 415)
    if al_tocar:
        al_tocar(real, "leído")
    texto = texto.strip()
    if not texto:
        return "(el archivo esta vacio)"
    if len(texto) > TOPE:
        return texto[:TOPE] + f"\n\n(cortado: el archivo tiene {len(texto)} letras y leo {TOPE})"
    return texto


def escribir(nombre: str, contenido: str, al_tocar=None) -> str:
    """Dejarte un archivo de texto nuevo en Documentos\\ALPHA. Nunca pisa uno que exista."""
    limpio = re.sub(r'[\\/:*?"<>|\r\n\t]', " ", str(nombre or "")).strip(" .")[:80]
    if not limpio:
        raise Fallo("Hace falta un nombre para el archivo.", "ESCRIBE_NOMBRE", 400)
    if Path(limpio).suffix.lower() not in (".txt", ".md", ".csv"):
        limpio += ".txt"
    base = (pc.carpeta("documentos") or casa()) / "ALPHA"
    try:
        base.mkdir(parents=True, exist_ok=True)
        destino, n = base / limpio, 1
        while destino.exists():
            n += 1
            destino = base / f"{Path(limpio).stem}-{n}{Path(limpio).suffix}"
        destino.write_text(str(contenido or ""), encoding="utf-8")
    except OSError as exc:
        raise Fallo(f"No se ha podido escribir ({type(exc).__name__}).",
                    "ESCRIBE_FALLO", 502) from exc
    if al_tocar:
        al_tocar(destino, "escrito")
    return f"Guardado en {destino}."
