"""Tus archivos: buscarlos, leerlos y dejarte uno escrito.

Dos limites que no se negocian: LIV solo mira dentro de tu carpeta de usuario,
y nunca en los sitios donde viven claves y contrasenas. Leer un archivo es
mandarlo a Claude, asi que cada lectura se ve en la pantalla.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

from . import documentos, pc, redacta
from .errores import Fallo

TEXTO = {".txt", ".md", ".csv", ".json", ".log", ".ini", ".xml", ".html", ".htm",
         ".py", ".js", ".ts", ".css", ".bat", ".cmd", ".ps1", ".yaml", ".yml",
         ".toml", ".tex", ".rtf", ".srt", ".sql"}
# Donde no se entra: claves, perfiles de navegador, lo interno de los programas.
VETADO = {"appdata", ".ssh", ".gnupg", ".aws", ".azure", ".kube", ".config",
          ".docker", "application data", "cookies", "ntuser.dat"}
SALTA = VETADO | {"node_modules", ".git", "__pycache__", "$recycle.bin", ".venv", "venv"}
TOPE = documentos.TOPE     # letras que se leen de un archivo
SITIOS = ("escritorio", "documentos", "descargas")
FONDO = 8                  # carpetas dentro de carpetas que se miran al buscar
BAJA = 100                 # MB: lo que se espera a que OneDrive baje un archivo para leerlo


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
        if pc.nube_fuera(real):
            raise Fallo("Tu OneDrive está fuera de tu carpeta de usuario, y solo miro dentro de ella.", "RUTA_FUERA", 403)
        raise Fallo("Solo miro dentro de tu carpeta de usuario.", "RUTA_FUERA", 403)
    partes = {p.lower() for p in real.relative_to(raiz).parts}
    if partes & VETADO or real.name.lower().startswith(("clave", "id_rsa", "id_ed25519")):
        raise Fallo("Ahi no entro: es donde se guardan claves y datos de programas.",
                    "RUTA_VETADA", 403)
    return real


def raices(donde: str = "") -> list[Path]:
    """Las carpetas donde se busca: una, o las tres de siempre y todo lo de OneDrive."""
    if donde:
        if pc.clave_de(donde) == "onedrive" and pc.nubes():
            return pc.nubes()                         # la personal y la de empresa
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
    out += [nube for nube in pc.nubes() if nube not in out]
    return out or [casa()]


def buscar(nombre: str, donde: str = "", tope: int = 30, segundos: float = 8.0) -> str:
    """Archivos y carpetas cuyo nombre contiene todas las palabras dichas."""
    palabras = pc.plano(nombre).replace("*", " ").split()
    if not palabras:
        raise Fallo("Dime que nombre buscar.", "BUSCA_VACIO", 400)
    hallados, limite, cortado, tarde = [], time.monotonic() + segundos, False, False
    sitios = raices(donde)
    ya = {os.path.normcase(str(s)) for s in sitios}      # Documentos puede estar dentro de OneDrive: una sola vez
    for raiz in sitios:
        for actual, carpetas, ficheros in os.walk(raiz):
            carpetas[:] = [c for c in carpetas
                           if c.lower() not in SALTA and not c.startswith(".")]
            for item in carpetas + ficheros:
                if all(p in pc.plano(item) for p in palabras):
                    hallados.append(Path(actual) / item)
            carpetas[:] = [] if len(Path(actual).relative_to(raiz).parts) >= FONDO else [
                c for c in carpetas if os.path.normcase(os.path.join(actual, c)) not in ya]
            tarde = time.monotonic() > limite
            if len(hallados) >= tope * 4 or tarde:
                cortado = True
                break
        if cortado:
            break
    if not hallados:
        en = ", ".join(str(r) for r in sitios)
        if tarde:
            return (f"No he encontrado nada con «{nombre}», pero no me ha dado tiempo a mirarlo todo en {en}. "
                    "Dime en qué carpeta puede estar.")
        return f"No hay nada con «{nombre}» en {en}."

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
            if not ruta.is_dir() and pc.sin_bajar(ruta):
                cuando += " · solo en la nube"
        except OSError:
            que, cuando = "?", "?"
        lineas.append(f"{ruta} · {que} · {cuando}")
    cola = "\n(hay mas: afina el nombre)" if cortado or len(hallados) > tope else ""
    return "\n".join(lineas) + cola


def baja(real: Path) -> None:
    """Si el archivo esta solo en la nube, esperar a que OneDrive lo baje: leerlo es lo que lo trae. Asi lo
    que lo abre despues lo encuentra entero, y si no baja se dice por que en vez de «no se deja leer»."""
    if not pc.sin_bajar(real):
        return
    try:
        pesa = real.stat().st_size // (1024 * 1024)
        if pesa > BAJA:
            raise Fallo(f"Ese archivo está solo en la nube y pesa {pesa} MB. En el Explorador, con el botón derecho, "
                        "elige «Mantener siempre en este dispositivo»; cuando baje, lo leo.", "NUBE_GRANDE", 409)
        with real.open("rb") as archivo:
            while archivo.read(1024 * 1024):
                pass
    except OSError as exc:
        raise Fallo("Ese archivo está solo en la nube y OneDrive no lo ha bajado. Mira que OneDrive esté abierto y "
                    "haya internet.", "NUBE_FALLO", 502) from exc


def leer(ruta: str, al_tocar=None, paginas="", hoja="", filas="", formulas=False) -> str:
    """El texto de un archivo tuyo. Lo que devuelve sale del PC hacia Claude.
    Si alguien quiere enterarse de que archivo se leyo (los paneles), se le avisa."""
    real = _dentro(Path(str(ruta or "").strip().strip('"')))
    if not real.is_file():
        raise Fallo("Ese archivo no existe.", "LEER_NADA", 404)
    baja(real)
    tipo = real.suffix.lower()
    documento = documentos.lee(real, paginas, hoja, filas, formulas)
    if documento is not None:                 # PDF, Word, Excel, PowerPoint: ya viene medido
        if al_tocar:
            al_tocar(real, "leído")
        return documento
    if tipo in TEXTO or tipo == "":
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
        raise Fallo(f"No sé leer archivos {tipo}. Leo texto, Word, Excel, PowerPoint y PDF.",
                    "LEER_TIPO", 415)
    if al_tocar:
        al_tocar(real, "leído")
    texto = texto.strip()
    if not texto:
        return "(el archivo esta vacio)"
    if len(texto) > TOPE:
        return texto[:TOPE] + f"\n\n(cortado: el archivo tiene {len(texto)} letras y leo {TOPE})"
    return texto


def mirar(ruta: str, paginas="", al_tocar=None) -> list:
    """Una imagen o unas paginas de un PDF, tal como se ven. Salen del PC hacia Claude."""
    real = _dentro(Path(str(ruta or "").strip().strip('"')))
    if not real.is_file():
        raise Fallo("Ese archivo no existe.", "LEER_NADA", 404)
    baja(real)
    bloques = documentos.mira(real, paginas)
    if al_tocar:
        al_tocar(real, "visto")
    return bloques


def deja(nombre: str, contenido: str, al_tocar=None) -> tuple[Path, str]:
    """Un archivo nuevo en Documentos\\LIV: texto, un Word o un Excel, segun la extension del
    nombre. Nunca pisa uno que exista. Devuelve donde ha quedado y lo que haya que contar de el."""
    limpio = re.sub(r'[\\/:*?"<>|\r\n\t]', " ", str(nombre or "")).strip(" .")[:80]
    if not limpio:
        raise Fallo("Hace falta un nombre para el archivo.", "ESCRIBE_NOMBRE", 400)
    clase = Path(limpio).suffix.lower()
    if clase not in (".txt", ".md", ".csv", ".docx", ".xlsx"):
        limpio, clase = limpio + ".txt", ".txt"
    nota = ""
    if clase == ".docx":                              # antes de tocar el disco: si no vale, no deja nada
        datos = redacta.word(contenido)
    elif clase == ".xlsx":
        datos, nota = redacta.excel(contenido)
    else:
        datos = str(contenido or "").encode("utf-8")
    base = (pc.carpeta("documentos") or casa()) / "LIV"
    try:
        base.mkdir(parents=True, exist_ok=True)
        destino, n = base / limpio, 1
        while destino.exists():
            n += 1
            destino = base / f"{Path(limpio).stem}-{n}{Path(limpio).suffix}"
        destino.write_bytes(datos)
    except OSError as exc:
        raise Fallo(f"No se ha podido escribir ({type(exc).__name__}).",
                    "ESCRIBE_FALLO", 502) from exc
    if al_tocar:
        al_tocar(destino, "escrito")
    return destino, nota


def escribir(nombre: str, contenido: str, al_tocar=None) -> str:
    """Lo mismo, dicho para el modelo."""
    destino, nota = deja(nombre, contenido, al_tocar)
    return f"Guardado en {destino}." + (" " + nota if nota else "")
