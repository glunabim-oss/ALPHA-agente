"""Los documentos de trabajo: PDF, Excel, PowerPoint, Word e imagenes.

Leer es sacar el texto: barato. Mirar es mandar la pagina o la imagen tal como
se ve: mas caro, pero llega a las tablas, los planos y lo escaneado. Word, Excel
y PowerPoint son un zip con XML dentro y se leen sin instalar nada; el PDF
necesita un lector (pypdf) que ALPHA instala en su carpeta al abrir.
"""
from __future__ import annotations

import base64
import importlib.util
import io
import logging
import posixpath
import re
import subprocess
import sys
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET

from . import lugar, nube, pc
from .errores import Fallo

TOPE = 60_000                  # letras que se leen de un archivo
MIRA = 8                       # paginas de PDF que se ensenan por vez
PESO_PDF = 24 * 1024 * 1024    # lo mas que pesan las paginas que se ensenan
PESO_FOTO = 7 * 1024 * 1024    # la API admite 10 MB ya en base64: unos 7 en el disco
LADO = 8000                    # y 8000 puntos de lado
PIEZA = 80 * 1024 * 1024       # lo mas que se abre de una pieza de un zip
ANCHO = 60                     # columnas de Excel que se ensenan
PAQUETE = "pypdf>=5,<8"

FOTOS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff"}
VIEJOS = {".doc": ".docx", ".xls": ".xlsx", ".xlsb": ".xlsx", ".ppt": ".pptx"}
LEE = {".pdf", ".docx", ".docm", ".xlsx", ".xlsm", ".pptx", ".pptm"}


# ───── Que paginas, que filas ────────────────────────────────────────────

def _rangos(dicho, que: str) -> list[tuple[int, int]]:
    """«1-5, 8» o «3 a 7» -> [(1, 5), (8, 8)]. Vacio: todo."""
    texto = str(dicho or "").strip().lower()
    if not texto or texto in ("todas", "todos", "todo"):
        return []
    texto = re.sub(r"\s+(?:a|al|hasta)\s+|\s*[–—-]\s*", "-", texto)
    texto = re.sub(r"[a-záéíóúñ.]{3,}", " ", texto)          # «páginas 3 a 7», «pág. 4»
    out = []
    for parte in re.split(r"\s*(?:,|;|\by\b)\s*|\s+", texto):
        if not parte:
            continue
        hallado = re.fullmatch(r"(\d{1,7})(?:-(\d{1,7}))?", parte)
        desde = int(hallado.group(1)) if hallado else 0
        hasta = int(hallado.group(2) or desde) if hallado else 0
        if desde < 1 or hasta < desde:
            raise Fallo(f"No entiendo esas {que}. Dilas así: «1-10» o «3, 7-9».", "PARTE_MAL", 400)
        out.append((desde, hasta))
    if not out:                                   # dijo algo, pero ningun numero
        raise Fallo(f"No entiendo esas {que}. Dilas así: «1-10» o «3, 7-9».", "PARTE_MAL", 400)
    return out


def trozos(dicho, total: int, uno: str = "página", varios: str = "páginas") -> list[int]:
    """Los numeros pedidos que existen, en orden. Sin pedir nada, todos."""
    rangos = _rangos(dicho, varios)
    if not rangos:
        return list(range(1, total + 1))
    dentro = sorted({n for desde, hasta in rangos for n in range(desde, min(hasta, total) + 1)})
    if not dentro:
        raise Fallo(f"Ese archivo solo tiene {total} {uno if total == 1 else varios}.", "PARTE_FUERA", 400)
    return dentro


def _dice(numeros: list[int], uno: str = "la página", varios: str = "las páginas") -> str:
    """[1, 2, 3, 5] -> «las páginas 1-3, 5»."""
    tramos, i = [], 0
    while i < len(numeros):
        j = i
        while j + 1 < len(numeros) and numeros[j + 1] == numeros[j] + 1:
            j += 1
        tramos.append(str(numeros[i]) if i == j else f"{numeros[i]}-{numeros[j]}")
        i = j + 1
    return f"{uno if len(numeros) == 1 else varios} {', '.join(tramos)}"


# ───── PDF ───────────────────────────────────────────────────────────────

def pdf_listo() -> bool:
    """Si el lector de PDF se puede cargar. Mira, no carga."""
    nube.paquete_listo()                          # pone la carpeta de paquetes en el camino
    try:
        return importlib.util.find_spec("pypdf") is not None
    except (ImportError, ValueError):
        return False


def instala() -> None:
    """Instalar el lector de PDF en la carpeta de ALPHA. Necesita internet."""
    lugar.PAQUETES.mkdir(parents=True, exist_ok=True)
    try:
        hecho = subprocess.run(
            [sys.executable, "-m", "pip", "install", "--upgrade", "--quiet",
             "--disable-pip-version-check", "--target", str(lugar.PAQUETES), PAQUETE],
            capture_output=True, timeout=900)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Fallo(f"No se ha podido lanzar la instalacion ({type(exc).__name__}).",
                    "INSTALA_FALLO", 500) from exc
    if hecho.returncode or not pdf_listo():
        dicho = " ".join((hecho.stderr or b"").decode("utf-8", "replace").split())[-300:]
        raise Fallo("La instalacion del lector de PDF ha fallado. " + dicho, "INSTALA_FALLO", 502)


def _lector(ruta: Path):
    """El PDF abierto y cuantas paginas tiene."""
    if not pdf_listo():
        raise Fallo("Falta el lector de PDF. Cierra ALPHA y vuelve a abrir INICIAR_ALPHA.cmd "
                    "con internet: lo instala solo.", "SIN_LECTOR_PDF", 409)
    import pypdf
    logging.getLogger("pypdf").setLevel(logging.ERROR)        # sus avisos no son para la consola de ALPHA
    try:
        lector = pypdf.PdfReader(str(ruta))
        if lector.is_encrypted:
            try:
                abierto = bool(lector.decrypt(""))
            except Exception:                     # noqa: BLE001 - cifrados que el lector no sabe abrir
                abierto = False
            if not abierto:
                raise Fallo("Ese PDF está protegido con contraseña: no puedo abrirlo.", "PDF_CLAVE", 422)
        return lector, len(lector.pages)
    except Fallo:
        raise
    except Exception as exc:                      # noqa: BLE001 - un PDF roto puede fallar de mil maneras
        raise Fallo(f"Ese PDF no se deja leer ({type(exc).__name__}).", "LEER_FALLO", 422) from exc


def _limpio(texto: str) -> str:
    """Sin los huecos de la maqueta. Dos espacios seguidos se quedan: separan las columnas de una tabla."""
    lineas = [re.sub(r"[ \t\xa0]{2,}", "  ", linea.replace("\t", " ")).strip() for linea in str(texto or "").splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lineas)).strip()


def _texto_pagina(pagina) -> str:
    """El texto de una pagina con cada fila de una tabla en su linea. Ese modo se deja fuera el
    texto girado (los cajetines de los planos): si pierde letras, vale mas el corriente."""
    corriente = _limpio(pagina.extract_text())
    try:
        maqueta = _limpio(pagina.extract_text(extraction_mode="layout"))
    except Exception:                             # noqa: BLE001
        return corriente
    letras = lambda texto: sum(1 for letra in texto if not letra.isspace())       # noqa: E731
    return maqueta if letras(maqueta) >= 0.9 * letras(corriente) else corriente


def _pdf(ruta: Path, paginas) -> str:
    lector, total = _lector(ruta)
    pedidas = trozos(paginas, total)
    partes, leidas, mudas, letras = [], [], [], 0
    for n in pedidas:
        try:
            texto = _texto_pagina(lector.pages[n - 1])
        except Exception:                         # noqa: BLE001 - una pagina rota no tumba las demas
            texto = ""
        if leidas and letras + len(texto) > TOPE:
            break
        texto = texto[:TOPE]
        leidas.append(n)
        letras += len(texto)
        if len(texto) < 20:
            mudas.append(n)
        partes.append(f"--- página {n} ---\n{texto or '(sin texto)'}")
    resto = [n for n in pedidas if n not in leidas]
    cuantas = "1 página" if total == 1 else f"{total} páginas"
    if not letras:
        return (f"[PDF de {cuantas}. En {_dice(leidas)} no hay texto: está escaneado o son planos y figuras. "
                f"Para verlo, usa mirar_archivo con las páginas que hagan falta (hasta {MIRA} por vez).]")
    cabeza = f"[PDF de {cuantas}. Texto de {_dice(leidas)}.]"
    cola = []
    if mudas:
        una = len(mudas) == 1
        cola.append(f"({_dice(mudas).capitalize()} casi no trae{'' if una else 'n'} texto: si {'es un plano o está escaneada' if una else 'son planos o están escaneadas'}, "
                    f"mírala{'' if una else 's'} con mirar_archivo.)")
    if resto:
        cola.append(f"(Queda{'n' if len(resto) > 1 else ''} por leer {_dice(resto)}: pídelas con "
                    f"paginas=«{resto[0]}-{resto[-1]}».)")
    return "\n\n".join([cabeza] + partes + cola)


def _mira_pdf(ruta: Path, paginas) -> list:
    lector, total = _lector(ruta)
    pedidas = trozos(paginas, total)
    ahora, resto = pedidas[:MIRA], pedidas[MIRA:]
    try:
        if len(ahora) == total and ruta.stat().st_size <= PESO_PDF and not lector.is_encrypted:
            datos = ruta.read_bytes()             # entero y pequeno: tal cual esta
        else:
            import pypdf
            escritor = pypdf.PdfWriter()
            for n in ahora:
                escritor.add_page(lector.pages[n - 1])
            saco = io.BytesIO()
            escritor.write(saco)
            datos = saco.getvalue()
    except Exception as exc:                      # noqa: BLE001
        raise Fallo(f"No he podido separar esas páginas ({type(exc).__name__}).", "LEER_FALLO", 422) from exc
    if len(datos) > PESO_PDF:
        raise Fallo("Esas páginas pesan demasiado para enseñarlas de una vez. Pide menos páginas.",
                    "MIRA_PESA", 413)
    dicho = f"Aquí tienes {_dice(ahora)} de «{ruta.name}», que tiene {total}."
    if resto:
        dicho += f" Queda{'n' if len(resto) > 1 else ''} por ver {_dice(resto)}: pídelas solo si hacen falta."
    return [{"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                            "data": base64.b64encode(datos).decode("ascii")}},
            {"type": "text", "text": dicho}]


# ───── Imagenes ──────────────────────────────────────────────────────────

def _clase(datos: bytes):
    """De que tipo es una imagen y cuanto mide, por sus primeros bytes. (tipo, ancho, alto) o None."""
    if datos[:8] == b"\x89PNG\r\n\x1a\n" and len(datos) >= 24:
        return "image/png", int.from_bytes(datos[16:20], "big"), int.from_bytes(datos[20:24], "big")
    if datos[:6] in (b"GIF87a", b"GIF89a") and len(datos) >= 10:
        return "image/gif", int.from_bytes(datos[6:8], "little"), int.from_bytes(datos[8:10], "little")
    if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return "image/webp", 0, 0
    if datos[:3] == b"\xff\xd8\xff":
        i = 2
        while i + 9 < len(datos):                 # de marca en marca hasta la que dice el tamano
            if datos[i] != 0xFF:
                i += 1
                continue
            marca = datos[i + 1]
            if marca in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                return ("image/jpeg", int.from_bytes(datos[i + 7:i + 9], "big"),
                        int.from_bytes(datos[i + 5:i + 7], "big"))
            if marca in (0xD8, 0x01) or 0xD0 <= marca <= 0xD7:
                i += 2
                continue
            i += 2 + int.from_bytes(datos[i + 2:i + 4], "big")
        return "image/jpeg", 0, 0
    return None


def _mira_foto(ruta: Path) -> list:
    try:
        peso = ruta.stat().st_size
        datos = ruta.read_bytes() if peso <= PESO_FOTO else b""
    except OSError as exc:
        raise Fallo(f"No se ha podido leer ({type(exc).__name__}).", "LEER_FALLO", 502) from exc
    clase = _clase(datos) if datos else None
    if clase is None or max(clase[1], clase[2]) > LADO:
        # Demasiado grande, o de un tipo que Claude no admite (BMP, TIFF): se pasa a JPEG mas pequeno.
        datos, clase = pc.encoge(ruta), ("image/jpeg", 0, 0)
    return [{"type": "image", "source": {"type": "base64", "media_type": clase[0],
                                         "data": base64.b64encode(datos).decode("ascii")}},
            {"type": "text", "text": f"Esta es la imagen «{ruta.name}»."}]


# ───── Lo comun de Word, Excel y PowerPoint: un zip con XML ──────────────

def _local(etiqueta) -> str:
    return etiqueta.rsplit("}", 1)[-1] if isinstance(etiqueta, str) else ""


def _pieza(paquete: zipfile.ZipFile, nombre: str) -> bytes:
    info = paquete.getinfo(nombre)                # KeyError si no esta
    if info.file_size > PIEZA:
        raise Fallo("Ese archivo es demasiado grande para leerlo.", "LEER_GRANDE", 413)
    return paquete.read(info)


def _rels(paquete: zipfile.ZipFile, parte: str) -> dict:
    """Lo que enlaza una pieza: id -> (clase, donde esta)."""
    carpeta, nombre = posixpath.split(parte)
    try:
        raiz = ET.fromstring(_pieza(paquete, f"{carpeta}/_rels/{nombre}.rels"))
    except KeyError:
        return {}
    out = {}
    for enlace in raiz:
        destino = enlace.get("Target", "")
        if enlace.get("TargetMode") == "External" or not destino:
            continue
        destino = destino[1:] if destino.startswith("/") else posixpath.normpath(posixpath.join(carpeta, destino))
        out[enlace.get("Id", "")] = (enlace.get("Type", "").rsplit("/", 1)[-1], destino)
    return out


def _rid(elemento) -> str:
    return next((valor for clave, valor in elemento.attrib.items() if clave.endswith("}id")), "")


def _abre(ruta: Path, que: str) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(ruta)
    except (OSError, zipfile.BadZipFile) as exc:
        raise Fallo(f"Ese {que} no se deja leer.", "LEER_FALLO", 422) from exc


def _cabe(partes: list[str], cuantas, uno: str, varios: str, como: str) -> str:
    """Junta las partes que quepan y dice cuales se quedan fuera. `cuantas` son sus numeros."""
    dentro, letras = [], 0
    for parte in partes:
        if dentro and letras + len(parte) > TOPE:
            break
        dentro.append(parte[:TOPE])
        letras += len(parte)
    resto = list(cuantas[len(dentro):])
    if resto:
        dentro.append(f"(Queda{'n' if len(resto) > 1 else ''} por leer {_dice(resto, uno, varios)}: "
                      f"pídelas con {como}=«{resto[0]}-{resto[-1]}».)")
    return "\n\n".join(dentro)


# ───── Word ──────────────────────────────────────────────────────────────

TITULO = re.compile(r"(?i)^(?:heading|t[ií]?tulo|titre|berschrift|überschrift)\s*([1-9])$")
LISTA = re.compile(r"(?i)^lista?(?!.*(?:paragraph|prrafo|parrafo))")        # ListBullet, Listaconvietas
CALLA = {"pPr", "rPr", "del", "delText", "instrText", "Fallback", "moveFrom"}


def _parrafo_word(parrafo) -> str:
    partes = []

    def baja(elemento):
        for hijo in elemento:
            clase = _local(hijo.tag)
            if clase == "t":
                partes.append(hijo.text or "")
            elif clase == "tab":
                partes.append("\t")
            elif clase in ("br", "cr"):
                partes.append("\n")
            elif clase not in CALLA:
                baja(hijo)
    baja(parrafo)
    texto = "".join(partes).strip()
    if not texto:
        return ""
    estilo = lista = ""
    for propiedades in parrafo:
        if _local(propiedades.tag) != "pPr":
            continue
        for hijo in propiedades:
            if _local(hijo.tag) == "pStyle":
                estilo = next((v for k, v in hijo.attrib.items() if _local(k) == "val"), "")
            elif _local(hijo.tag) == "numPr":
                lista = "- "
    titulo = TITULO.match(estilo)
    if not lista and LISTA.match(estilo):
        lista = "- "
    return ("#" * int(titulo.group(1)) + " " if titulo else lista) + texto


def _cuerpo_word(elemento, lineas: list[str]) -> None:
    for hijo in elemento:
        clase = _local(hijo.tag)
        if clase == "p":
            texto = _parrafo_word(hijo)
            if texto:
                lineas.append(texto)
        elif clase == "tbl":
            for fila in hijo:
                if _local(fila.tag) != "tr":
                    continue
                celdas = []
                for celda in fila:
                    if _local(celda.tag) == "tc":
                        dentro: list[str] = []
                        _cuerpo_word(celda, dentro)
                        celdas.append(" ".join(" ".join(dentro).split()))
                if any(celdas):
                    lineas.append(" | ".join(celdas))
        elif clase not in CALLA and clase != "sectPr":
            _cuerpo_word(hijo, lineas)


def _docx(ruta: Path) -> str:
    """El texto de un Word, sin abrir Word: parrafos, titulos, listas y tablas."""
    try:
        with _abre(ruta, "Word") as paquete:
            raiz = ET.fromstring(_pieza(paquete, "word/document.xml"))
    except (KeyError, ET.ParseError, zipfile.BadZipFile, OSError) as exc:
        raise Fallo("Ese Word no se deja leer.", "LEER_FALLO", 422) from exc
    lineas: list[str] = []
    _cuerpo_word(raiz, lineas)
    return "\n".join(lineas)


# ───── Excel ─────────────────────────────────────────────────────────────

FECHAS_DE_SERIE = set(range(14, 23)) | set(range(27, 37)) | set(range(45, 48)) | set(range(50, 59))


def _es_fecha(formato: str) -> bool:
    if re.search(r"\[(?:h+|m+|s+)\]", formato, re.I):
        return True                               # tiempo transcurrido: [h]:mm
    limpio = re.sub(r'"[^"]*"|\\.|_.|\*.|\[[^\]]*\]', "", formato)
    return limpio.lower() != "general" and bool(re.search(r"[dmyhs]", limpio, re.I))


def _estilos(paquete: zipfile.ZipFile) -> tuple[set, set]:
    """Que estilos de celda son fechas y cuales porcentajes."""
    try:
        raiz = ET.fromstring(_pieza(paquete, "xl/styles.xml"))
    except (KeyError, ET.ParseError):
        return set(), set()
    propios, fechas, porcientos = {}, set(), set()
    for grupo in raiz:
        if _local(grupo.tag) == "numFmts":
            for formato in grupo:
                propios[formato.get("numFmtId", "")] = formato.get("formatCode", "")
        elif _local(grupo.tag) == "cellXfs":
            for n, estilo in enumerate(grupo):
                numero = estilo.get("numFmtId", "0")
                codigo = propios.get(numero, "")
                if (numero.isdigit() and int(numero) in FECHAS_DE_SERIE) or (codigo and _es_fecha(codigo)):
                    fechas.add(n)
                elif numero in ("9", "10") or "%" in re.sub(r'"[^"]*"|\\.', "", codigo):
                    porcientos.add(n)
    return fechas, porcientos


def _textos(paquete: zipfile.ZipFile) -> list[str]:
    """Los textos del libro: las celdas guardan el numero de orden, no el texto."""
    try:
        info = paquete.getinfo("xl/sharedStrings.xml")
    except KeyError:
        return []
    if info.file_size > PIEZA:
        raise Fallo("Ese Excel es demasiado grande para leerlo.", "LEER_GRANDE", 413)
    out = []
    with paquete.open(info) as flujo:
        for _, elemento in ET.iterparse(flujo):
            if _local(elemento.tag) != "si":
                continue
            partes = []
            for hijo in elemento:
                if _local(hijo.tag) == "t":
                    partes.append(hijo.text or "")
                elif _local(hijo.tag) == "r":
                    partes.extend(nieto.text or "" for nieto in hijo if _local(nieto.tag) == "t")
            out.append("".join(partes))
            elemento.clear()
    return out


def _numero(valor: float) -> str:
    if valor == int(valor) and abs(valor) < 1e15:
        return str(int(valor))
    return format(valor, ".12g")


def _fecha(valor: float, desde1904: bool) -> str:
    try:
        if 0 <= valor < 1:
            segundos = round(valor * 86400)
            return f"{segundos // 3600:02d}:{segundos % 3600 // 60:02d}" + (f":{segundos % 60:02d}" if segundos % 60 else "")
        cuando = (datetime(1904, 1, 1) if desde1904 else datetime(1899, 12, 30)) + timedelta(seconds=round(valor * 86400))
    except (OverflowError, ValueError):
        return _numero(valor)
    dia = f"{cuando.year:04d}-{cuando.month:02d}-{cuando.day:02d}"
    if cuando.hour or cuando.minute or cuando.second:
        return f"{dia} {cuando.hour:02d}:{cuando.minute:02d}"
    return dia


def _columna(referencia: str) -> int:
    """«BC12» -> 55."""
    n = 0
    for letra in referencia:
        if not letra.isalpha():
            break
        n = n * 26 + ord(letra.upper()) - 64
    return n


def _letras(n: int) -> str:
    out = ""
    while n > 0:
        n, resto = divmod(n - 1, 26)
        out = chr(65 + resto) + out
    return out


def _celda(celda, textos, fechas, porcientos, desde1904, formulas) -> str:
    clase, estilo = celda.get("t", "n"), celda.get("s", "")
    crudo = formula = None
    for hijo in celda:
        local = _local(hijo.tag)
        if local == "v":
            crudo = hijo.text or ""
        elif local == "f":
            formula = hijo.text or ""
        elif local == "is":
            crudo = "".join(t.text or "" for t in hijo.iter() if _local(t.tag) == "t")
    if crudo is None or (crudo == "" and clase != "inlineStr"):
        valor = ""
    elif clase == "s":
        try:
            valor = textos[int(crudo)]
        except (ValueError, IndexError):
            valor = ""
    elif clase in ("str", "inlineStr", "e", "d"):
        valor = crudo
    elif clase == "b":
        valor = "VERDADERO" if crudo == "1" else "FALSO"
    else:
        try:
            numero = float(crudo)
            indice = int(estilo) if estilo.isdigit() else -1
            valor = (_fecha(numero, desde1904) if indice in fechas else
                     _numero(round(numero * 100, 10)) + "%" if indice in porcientos else _numero(numero))
        except ValueError:
            valor = crudo
    valor = " ".join(valor.split())
    if formula and (formulas or not valor):
        return f"{valor} {{={formula}}}".strip() if valor else f"={formula}"
    return valor


def _hoja(paquete, parte, textos, fechas, porcientos, desde1904, rangos, formulas, cabe: int):
    """Las filas de una hoja que quepan: ({fila: {columna: texto}}, fila donde se corto o 0, si era mas ancha)."""
    filas, letras, cortada, ancha = {}, 0, 0, False
    ultima = max((hasta for _, hasta in rangos), default=0)
    try:
        flujo = paquete.open(parte)
    except KeyError:
        return filas, 0, False
    with flujo:
        fila, numero, columna = None, 0, 0
        for suceso, elemento in ET.iterparse(flujo, events=("start", "end")):
            local = _local(elemento.tag)
            if suceso == "start":
                if local == "row":
                    numero = int(elemento.get("r") or numero + 1)
                    fila, columna = {}, 0
                continue
            if local == "c" and fila is not None:
                columna = _columna(elemento.get("r", "")) or columna + 1
                if not rangos or any(desde <= numero <= hasta for desde, hasta in rangos):
                    texto = _celda(elemento, textos, fechas, porcientos, desde1904, formulas)
                    if texto and columna <= ANCHO:
                        fila[columna] = texto
                    elif texto:
                        ancha = True
            elif local == "row" and fila is not None:
                if fila:
                    peso = sum(len(t) + 1 for t in fila.values()) + 8
                    if filas and letras + peso > cabe:
                        cortada = numero
                        break
                    filas[numero] = fila
                    letras += peso
                fila = None
                elemento.clear()
                if ultima and numero >= ultima:
                    break
    return filas, cortada, ancha


def _xlsx(ruta: Path, hoja, filas, formulas: bool) -> str:
    rangos = _rangos(filas, "filas")
    try:
        with _abre(ruta, "Excel") as paquete:
            libro = ET.fromstring(_pieza(paquete, "xl/workbook.xml"))
            enlaces = _rels(paquete, "xl/workbook.xml")
            desde1904 = any(_local(e.tag) == "workbookPr" and e.get("date1904") in ("1", "true") for e in libro.iter())
            hojas = [(e.get("name", ""), enlaces.get(_rid(e), ("", ""))[1], e.get("state", "") in ("hidden", "veryHidden"))
                     for e in libro.iter() if _local(e.tag) == "sheet"]
            if not hojas:
                raise Fallo("Ese Excel no tiene hojas.", "LEER_FALLO", 422)
            nombres = ", ".join(f"«{n}»" + (" (oculta)" if oculta else "") for n, _, oculta in hojas)
            elegidas = list(enumerate(hojas, 1))
            pedida = str(hoja or "").strip()
            if pedida:
                elegidas = [(n, h) for n, h in elegidas
                            if pc.plano(h[0]) == pc.plano(pedida) or (pedida.isdigit() and int(pedida) == n)]
                if not elegidas:
                    raise Fallo(f"No hay ninguna hoja «{pedida}». Las hojas son: {nombres}.", "HOJA_NADA", 404)
            textos = _textos(paquete)
            fechas, porcientos = _estilos(paquete)
            una = "1 hoja" if len(hojas) == 1 else f"{len(hojas)} hojas"
            partes, queda, sin_leer = [f"[Excel «{ruta.name}» con {una}: {nombres}.]"], TOPE, []
            for n, (nombre, parte, oculta) in elegidas:
                if queda < 200:
                    sin_leer.append(nombre)
                    continue
                datos, cortada, ancha = _hoja(paquete, parte, textos, fechas, porcientos, desde1904,
                                              rangos, formulas, queda)
                cabeza = f"=== Hoja {n} «{nombre}»" + (" (oculta)" if oculta else "")
                if not datos:
                    partes.append(cabeza + " · sin datos" + (" en esas filas" if rangos else "") + " ===")
                    continue
                ancho = max(max(fila) for fila in datos.values())
                cabeza += (f" · fila {min(datos)}" if len(datos) == 1 else f" · filas {min(datos)}-{max(datos)}")
                cabeza += f" · columnas A-{_letras(ancho)} ==="
                lineas = [cabeza, "\t" + "\t".join(_letras(c) for c in range(1, ancho + 1))]
                for numero in sorted(datos):
                    fila = datos[numero]
                    lineas.append(f"{numero}\t" + "\t".join(fila.get(c, "") for c in range(1, max(fila) + 1)))
                if ancha:
                    lineas.append(f"(La hoja es más ancha: enseño hasta la columna {_letras(ANCHO)}.)")
                if cortada:
                    lineas.append(f"(Cortada en la fila {cortada}: para seguir, hoja=«{nombre}» y filas=«{cortada}-{cortada + 500}».)")
                texto = "\n".join(lineas)
                queda -= len(texto)
                partes.append(texto)
            if sin_leer:
                partes.append("(No cabían más hojas. Quedan por leer: " + ", ".join(f"«{n}»" for n in sin_leer)
                              + ". Pídelas con hoja=«nombre».)")
            return "\n\n".join(partes)
    except Fallo:
        raise
    except (KeyError, ET.ParseError, zipfile.BadZipFile, OSError, ValueError) as exc:
        raise Fallo(f"Ese Excel no se deja leer ({type(exc).__name__}).", "LEER_FALLO", 422) from exc


# ───── PowerPoint ────────────────────────────────────────────────────────

def _texto_dibujo(raiz, lineas: list[str]) -> None:
    """Los parrafos de una diapositiva, y las tablas por filas."""
    for hijo in raiz:
        clase = _local(hijo.tag)
        if clase == "tbl":
            for fila in hijo:
                if _local(fila.tag) != "tr":
                    continue
                celdas = []
                for celda in fila:
                    if _local(celda.tag) == "tc":
                        dentro: list[str] = []
                        _texto_dibujo(celda, dentro)
                        celdas.append(" ".join(" ".join(dentro).split()))
                if any(celdas):
                    lineas.append(" | ".join(celdas))
        elif clase == "p":
            partes = []

            def baja(elemento):
                for trozo in elemento:
                    local = _local(trozo.tag)
                    if local == "t":
                        partes.append(trozo.text or "")
                    elif local == "br":
                        partes.append("\n")
                    elif local != "fld":          # el numero de diapositiva, la fecha: no son texto
                        baja(trozo)
            baja(hijo)
            texto = "".join(partes).strip()
            if texto:
                lineas.append(texto)
        elif clase not in ("Fallback", "fld"):
            _texto_dibujo(hijo, lineas)


def _pptx(ruta: Path, paginas) -> str:
    try:
        with _abre(ruta, "PowerPoint") as paquete:
            enlaces = _rels(paquete, "ppt/presentation.xml")
            raiz = ET.fromstring(_pieza(paquete, "ppt/presentation.xml"))
            orden = [enlaces[_rid(e)][1] for e in raiz.iter() if _local(e.tag) == "sldId" and _rid(e) in enlaces]
            if not orden:
                raise Fallo("Esa presentación no tiene diapositivas.", "LEER_FALLO", 422)
            pedidas = trozos(paginas, len(orden), "diapositiva", "diapositivas")
            partes = []
            for n in pedidas:
                lineas: list[str] = []
                _texto_dibujo(ET.fromstring(_pieza(paquete, orden[n - 1])), lineas)
                notas: list[str] = []
                for clase, destino in _rels(paquete, orden[n - 1]).values():
                    if clase == "notesSlide":
                        try:
                            crudas: list[str] = []
                            _texto_dibujo(ET.fromstring(_pieza(paquete, destino)), crudas)
                            notas = [linea for linea in crudas if not linea.isdigit()]
                        except (KeyError, ET.ParseError):
                            pass
                cuerpo = "\n".join(lineas) or "(sin texto)"
                if notas:
                    cuerpo += "\nNotas: " + " ".join(notas)
                partes.append(f"--- diapositiva {n} ---\n{cuerpo}")
    except Fallo:
        raise
    except (KeyError, ET.ParseError, zipfile.BadZipFile, OSError) as exc:
        raise Fallo(f"Esa presentación no se deja leer ({type(exc).__name__}).", "LEER_FALLO", 422) from exc
    cuantas = "1 diapositiva" if len(orden) == 1 else f"{len(orden)} diapositivas"
    cabeza = f"[PowerPoint de {cuantas}. Texto de {_dice(pedidas, 'la diapositiva', 'las diapositivas')}.]"
    return cabeza + "\n\n" + _cabe(partes, pedidas, "la diapositiva", "las diapositivas", "paginas")


# ───── Las dos puertas ───────────────────────────────────────────────────

def lee(ruta: Path, paginas="", hoja="", filas="", formulas: bool = False):
    """El texto de un documento, o None si no es de los que se leen aqui."""
    tipo = ruta.suffix.lower()
    if tipo in VIEJOS:
        raise Fallo(f"Ese es el formato antiguo de Office ({tipo}). Ábrelo y guárdalo como "
                    f"{VIEJOS[tipo]} para que pueda leerlo.", "LEER_TIPO", 415)
    if tipo in FOTOS:
        raise Fallo("Eso es una imagen: no se lee, se mira. Usa mirar_archivo.", "LEER_TIPO", 415)
    if tipo == ".pdf":
        return _pdf(ruta, paginas)
    if tipo in (".docx", ".docm"):
        texto = _docx(ruta).strip()
        if len(texto) > TOPE:
            return texto[:TOPE] + f"\n\n(cortado: el documento tiene {len(texto)} letras y leo {TOPE})"
        return texto or "(el documento esta vacio)"
    if tipo in (".xlsx", ".xlsm"):
        return _xlsx(ruta, hoja, filas, bool(formulas))
    if tipo in (".pptx", ".pptm"):
        return _pptx(ruta, paginas)
    return None


def mira(ruta: Path, paginas="") -> list:
    """Un PDF o una imagen, tal como se ven: bloques para Claude."""
    tipo = ruta.suffix.lower()
    if tipo == ".pdf":
        return _mira_pdf(ruta, paginas)
    if tipo in FOTOS:
        return _mira_foto(ruta)
    if tipo in LEE or tipo in VIEJOS:
        raise Fallo("Eso se lee con leer_archivo. Mirar es para imágenes y para páginas de un PDF.",
                    "MIRA_TIPO", 415)
    raise Fallo(f"No sé mirar archivos {tipo or 'sin extensión'}. Miro imágenes y PDF.", "MIRA_TIPO", 415)
