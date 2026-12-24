"""Dejarte un Word o un Excel de verdad, sin tener Office ni instalar nada.

Un .docx y un .xlsx son un zip con XML dentro. Aqui se escribe ese XML a mano,
en el orden que piden los esquemas de Office: Word y Excel no perdonan un
elemento fuera de sitio. El Word sale de un texto en Markdown sencillo (titulos,
listas, negrita, tablas); el Excel, de filas con las celdas separadas.
"""
from __future__ import annotations

import csv
import io
import re
import zipfile
from datetime import date
from xml.sax.saxutils import escape

from .errores import Fallo

CABE = 400_000                  # letras de contenido que se aceptan
RARAS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")      # lo que un XML no admite

RELS = "application/vnd.openxmlformats-package.relationships+xml"
PAQUETE = "http://schemas.openxmlformats.org/package/2006"
OFICINA = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
CABEZA = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


def _x(texto) -> str:
    """Texto listo para ir dentro de un XML."""
    return escape(RARAS.sub("", str(texto)), {'"': "&quot;"})


def _zip(piezas: dict) -> bytes:
    """El paquete. Con fecha fija: el mismo contenido da siempre el mismo archivo."""
    saco = io.BytesIO()
    with zipfile.ZipFile(saco, "w", zipfile.ZIP_DEFLATED) as paquete:
        for nombre, texto in piezas.items():
            info = zipfile.ZipInfo(nombre, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            paquete.writestr(info, (CABEZA + texto).encode("utf-8"))
    return saco.getvalue()


def _tipos(partes: dict) -> str:
    return (f'<Types xmlns="{PAQUETE}/content-types"><Default Extension="rels" ContentType="{RELS}"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            + "".join(f'<Override PartName="/{parte}" ContentType="{tipo}"/>' for parte, tipo in partes.items())
            + "</Types>")


def _enlaces(destinos: list[tuple[str, str]]) -> str:
    return (f'<Relationships xmlns="{PAQUETE}/relationships">'
            + "".join(f'<Relationship Id="rId{n}" Type="{OFICINA}/{clase}" Target="{destino}"/>'
                      for n, (clase, destino) in enumerate(destinos, 1))
            + "</Relationships>")


def _medido(contenido) -> str:
    texto = str(contenido or "").replace("\r\n", "\n").replace("\r", "\n")
    if not texto.strip():
        raise Fallo("No hay nada que escribir.", "ESCRIBE_VACIO", 400)
    if len(texto) > CABE:
        raise Fallo("Eso es demasiado para un solo archivo. Pártelo en varios.", "ESCRIBE_GRANDE", 413)
    return texto


# ───── Word ──────────────────────────────────────────────────────────────

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
ANCHO_UTIL = 9072               # un A4 con 2,5 cm de margen, en veinteavos de punto
TROZO = re.compile(r"(\*\*[^*\n]+?\*\*|(?<![\w*])\*(?![\s*])[^*\n]+?(?<![\s*])\*(?![\w*])|`[^`\n]+`)")
FILA = re.compile(r"^\s*\|(.+)\|\s*$")
RAYA = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
VINETA = re.compile(r"^(\s*)(?:[-*•·]\s+)(.+)$")
NUMERO = re.compile(r"^(\s*)(\d{1,3})[.)]\s+(.+)$")
ENLACE = re.compile(r"\[([^\]\n]+)\]\((https?://[^)\s]+)\)")
TITULO = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")

ESTILOS = (
    f'<w:styles xmlns:w="{W}"><w:docDefaults><w:rPrDefault><w:rPr>'
    '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:eastAsia="Calibri" w:cs="Calibri"/>'
    '<w:sz w:val="22"/><w:szCs w:val="22"/><w:lang w:val="es-ES"/></w:rPr></w:rPrDefault>'
    '<w:pPrDefault><w:pPr><w:spacing w:after="160" w:line="259" w:lineRule="auto"/></w:pPr></w:pPrDefault>'
    '</w:docDefaults>'
    '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
    + "".join(
        f'<w:style w:type="paragraph" w:styleId="Heading{n}"><w:name w:val="heading {n}"/>'
        '<w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:uiPriority w:val="9"/><w:qFormat/>'
        f'<w:pPr><w:keepNext/><w:keepLines/><w:spacing w:before="{antes}" w:after="{tras}"/>'
        f'<w:outlineLvl w:val="{n - 1}"/></w:pPr>'
        f'<w:rPr><w:b/><w:bCs/><w:color w:val="1F3864"/><w:sz w:val="{cuerpo}"/><w:szCs w:val="{cuerpo}"/></w:rPr>'
        '</w:style>' for n, cuerpo, antes, tras in ((1, 32, 360, 120), (2, 26, 280, 100), (3, 24, 220, 80)))
    + '<w:style w:type="paragraph" w:styleId="ListParagraph"><w:name w:val="List Paragraph"/>'
    '<w:basedOn w:val="Normal"/><w:uiPriority w:val="34"/><w:qFormat/>'
    '<w:pPr><w:spacing w:after="60"/><w:contextualSpacing/></w:pPr></w:style>'
    '</w:styles>')


def _niveles(clase: str) -> str:
    """Los tres niveles de una lista: con vinetas, o numerada."""
    marcas = (("bullet", "•"), ("bullet", "–"), ("bullet", "·")) if clase == "vineta" else \
             (("decimal", "%1."), ("lowerLetter", "%2)"), ("lowerRoman", "%3."))
    return "".join(
        f'<w:lvl w:ilvl="{n}"><w:start w:val="1"/><w:numFmt w:val="{formato}"/><w:lvlText w:val="{marca}"/>'
        f'<w:lvlJc w:val="left"/><w:pPr><w:ind w:left="{720 * (n + 1)}" w:hanging="360"/></w:pPr></w:lvl>'
        for n, (formato, marca) in enumerate(marcas))


def _numeracion(numeradas: int) -> str:
    """La lista de vinetas es la 1. Cada lista numerada tiene la suya, para que vuelva a empezar en 1."""
    return (f'<w:numbering xmlns:w="{W}">'
            '<w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="hybridMultilevel"/>'
            + _niveles("vineta") + '</w:abstractNum>'
            '<w:abstractNum w:abstractNumId="1"><w:multiLevelType w:val="hybridMultilevel"/>'
            + _niveles("numero") + '</w:abstractNum>'
            '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>'
            + "".join(f'<w:num w:numId="{n + 2}"><w:abstractNumId w:val="1"/><w:lvlOverride w:ilvl="0">'
                      '<w:startOverride w:val="1"/></w:lvlOverride></w:num>' for n in range(numeradas))
            + '</w:numbering>')


def _tramos(texto: str, negrita: bool = False) -> str:
    """Una linea con sus **negritas**, *cursivas* y `codigo`, en tramos de Word."""
    texto = ENLACE.sub(lambda e: e.group(1) if e.group(1) == e.group(2) else f"{e.group(1)} ({e.group(2)})", texto)
    out = []
    for n, trozo in enumerate(TROZO.split(texto)):
        gorda, cursiva, codigo = negrita, False, False
        if n % 2:                                     # los impares son los marcados
            if trozo.startswith("**"):
                trozo, gorda = trozo[2:-2], True
            elif trozo.startswith("`"):
                trozo, codigo = trozo[1:-1], True
            else:
                trozo, cursiva = trozo[1:-1], True
        if not trozo:
            continue
        como = (('<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas" w:cs="Consolas"/>' if codigo else "")
                + ("<w:b/><w:bCs/>" if gorda else "") + ("<w:i/><w:iCs/>" if cursiva else ""))
        out.append("<w:r>" + (f"<w:rPr>{como}</w:rPr>" if como else "")
                   + f'<w:t xml:space="preserve">{_x(trozo)}</w:t></w:r>')
    return "".join(out)


def _parrafo(texto: str, como: str = "", negrita: bool = False) -> str:
    return "<w:p>" + (f"<w:pPr>{como}</w:pPr>" if como else "") + _tramos(texto, negrita) + "</w:p>"


def _celdas(linea: str) -> list[str]:
    dentro = FILA.match(linea).group(1)
    return [celda.replace("\x00", "|").strip() for celda in dentro.replace("\\|", "\x00").split("|")]


def _tabla(filas: list[list[str]]) -> str:
    columnas = max(len(fila) for fila in filas)
    filas = [fila + [""] * (columnas - len(fila)) for fila in filas]
    largos = [max(4, min(40, max(len(fila[c]) for fila in filas))) for c in range(columnas)]
    anchos = [max(400, ANCHO_UTIL * largo // sum(largos)) for largo in largos]
    borde = "".join(f'<w:{lado} w:val="single" w:sz="4" w:space="0" w:color="808080"/>'
                    for lado in ("top", "left", "bottom", "right", "insideH", "insideV"))
    out = [f'<w:tbl><w:tblPr><w:tblW w:w="{sum(anchos)}" w:type="dxa"/><w:tblBorders>{borde}</w:tblBorders></w:tblPr>'
           "<w:tblGrid>" + "".join(f'<w:gridCol w:w="{ancho}"/>' for ancho in anchos) + "</w:tblGrid>"]
    for n, fila in enumerate(filas):
        out.append("<w:tr>" + ("<w:trPr><w:tblHeader/></w:trPr>" if n == 0 else ""))
        for ancho, celda in zip(anchos, fila):
            fondo = '<w:shd w:val="clear" w:color="auto" w:fill="E7EEF7"/>' if n == 0 else ""
            out.append(f'<w:tc><w:tcPr><w:tcW w:w="{ancho}" w:type="dxa"/>{fondo}</w:tcPr>'
                       + _parrafo(celda, '<w:spacing w:after="0"/>', negrita=n == 0) + "</w:tc>")
        out.append("</w:tr>")
    return "".join(out) + "</w:tbl>" + _parrafo("")


def word(contenido) -> bytes:
    """Un .docx a partir de Markdown sencillo: # titulos, listas, **negrita**, tablas con |."""
    lineas = _medido(contenido).split("\n")
    cuerpo, numeradas, lista, i = [], 0, 0, 0
    while i < len(lineas):
        linea = lineas[i].rstrip()
        i += 1
        if not linea.strip() or re.fullmatch(r"\s*(?:-{3,}|\*{3,}|_{3,})\s*", linea):
            continue
        if FILA.match(linea):
            filas = [_celdas(linea)]
            while i < len(lineas) and lineas[i].strip() and (FILA.match(lineas[i]) or RAYA.match(lineas[i])):
                if not RAYA.match(lineas[i]):
                    filas.append(_celdas(lineas[i]))
                i += 1
            cuerpo.append(_tabla(filas))
            lista = 0
            continue
        titulo, vineta, numero = TITULO.match(linea), VINETA.match(linea), NUMERO.match(linea)
        if titulo:
            nivel = min(3, len(titulo.group(1)))
            cuerpo.append(_parrafo(titulo.group(2), f'<w:pStyle w:val="Heading{nivel}"/>'))
            lista = 0
        elif vineta or numero:
            sangria, texto = (vineta or numero).group(1), (vineta or numero).groups()[-1]
            nivel = min(2, len(sangria.expandtabs(4)) // 2)
            if numero and (not lista or (nivel == 0 and int(numero.group(2)) == 1)):
                numeradas += 1                        # un «1.» empieza lista nueva: vuelve a contar
                lista = numeradas + 1                 # la 1 es la de vinetas
            if vineta and nivel == 0:
                lista = 0                             # una vineta de primer nivel corta la numerada
            cual = lista if numero or (lista and nivel) else 1
            cuerpo.append(_parrafo(texto, '<w:pStyle w:val="ListParagraph"/><w:numPr>'
                                          f'<w:ilvl w:val="{nivel}"/><w:numId w:val="{cual}"/></w:numPr>'))
        else:
            cuerpo.append(_parrafo(linea.strip()))
            lista = 0
    if not cuerpo:
        cuerpo.append(_parrafo(""))
    documento = (f'<w:document xmlns:w="{W}"><w:body>' + "".join(cuerpo)
                 + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1417" w:right="1417" '
                   'w:bottom="1417" w:left="1417" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr>'
                   '</w:body></w:document>')
    tipo = "application/vnd.openxmlformats-officedocument.wordprocessingml."
    return _zip({
        "[Content_Types].xml": _tipos({"word/document.xml": tipo + "document.main+xml",
                                       "word/styles.xml": tipo + "styles+xml",
                                       "word/numbering.xml": tipo + "numbering+xml"}),
        "_rels/.rels": _enlaces([("officeDocument", "word/document.xml")]),
        "word/document.xml": documento,
        "word/styles.xml": ESTILOS,
        "word/numbering.xml": _numeracion(numeradas),
        "word/_rels/document.xml.rels": _enlaces([("styles", "styles.xml"), ("numbering", "numbering.xml")]),
    })


# ───── Excel ─────────────────────────────────────────────────────────────

S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NORMAL, CABECERA, FECHA, POR_CIENTO, POR_CIENTO_FINO = 0, 1, 2, 3, 4
HOJAS_MAS, FILAS_MAS, COLUMNAS_MAS = 30, 20_000, 200
ENTERO = re.compile(r"-?(?:0|[1-9]\d{0,14})")
DECIMAL = re.compile(r"-?(?:0|[1-9]\d{0,14})[.,]\d{1,10}")
PORCIENTO = re.compile(r"(-?(?:0|[1-9]\d{0,6})(?:[.,]\d{1,6})?)\s?%")
DIA = re.compile(r"(\d{4})-(\d{2})-(\d{2})|(\d{1,2})/(\d{1,2})/(\d{4})")
# Las funciones que una hoja puede traer. Nada que salga del libro, abra programas o pida datos fuera.
FUNCIONES = set("""SUM AVERAGE MIN MAX COUNT COUNTA COUNTBLANK COUNTIF COUNTIFS SUMIF SUMIFS AVERAGEIF AVERAGEIFS
SUMPRODUCT PRODUCT ROUND ROUNDUP ROUNDDOWN MROUND CEILING FLOOR INT TRUNC ABS SIGN SQRT POWER EXP LN LOG LOG10 MOD
PI SIN COS TAN ASIN ACOS ATAN ATAN2 RADIANS DEGREES IF AND OR NOT IFERROR ISBLANK ISNUMBER ISTEXT ISERROR
VLOOKUP HLOOKUP INDEX MATCH LOOKUP CHOOSE CONCATENATE TEXT LEFT RIGHT MID LEN UPPER LOWER TRIM VALUE SUBSTITUTE
TODAY NOW DATE YEAR MONTH DAY EDATE EOMONTH WEEKDAY NETWORKDAYS MEDIAN STDEV VAR LARGE SMALL RANK SUBTOTAL
TRUE FALSE""".split())
NUEVAS = {"IFNA", "IFS", "XLOOKUP", "CONCAT", "TEXTJOIN", "DAYS", "MAXIFS", "MINIFS"}   # en el archivo llevan _xlfn.
EN_ESPANOL = {
    "SUMA": "SUM", "PROMEDIO": "AVERAGE", "CONTAR": "COUNT", "CONTARA": "COUNTA", "CONTAR.SI": "COUNTIF",
    "CONTAR.SI.CONJUNTO": "COUNTIFS", "SUMAR.SI": "SUMIF", "SUMAR.SI.CONJUNTO": "SUMIFS",
    "PROMEDIO.SI": "AVERAGEIF", "SUMAPRODUCTO": "SUMPRODUCT", "PRODUCTO": "PRODUCT", "REDONDEAR": "ROUND",
    "REDONDEAR.MAS": "ROUNDUP", "REDONDEAR.MENOS": "ROUNDDOWN", "ENTERO": "INT", "TRUNCAR": "TRUNC",
    "RAIZ": "SQRT", "POTENCIA": "POWER", "RESIDUO": "MOD", "SI": "IF", "Y": "AND", "O": "OR", "NO": "NOT",
    "SI.ERROR": "IFERROR", "ESBLANCO": "ISBLANK", "ESNUMERO": "ISNUMBER", "BUSCARV": "VLOOKUP",
    "BUSCARH": "HLOOKUP", "INDICE": "INDEX", "COINCIDIR": "MATCH", "BUSCAR": "LOOKUP", "ELEGIR": "CHOOSE",
    "CONCATENAR": "CONCATENATE", "TEXTO": "TEXT", "IZQUIERDA": "LEFT", "DERECHA": "RIGHT", "EXTRAE": "MID",
    "LARGO": "LEN", "MAYUSC": "UPPER", "MINUSC": "LOWER", "ESPACIOS": "TRIM", "VALOR": "VALUE",
    "SUSTITUIR": "SUBSTITUTE", "HOY": "TODAY", "AHORA": "NOW", "FECHA": "DATE", "AÑO": "YEAR", "MES": "MONTH",
    "DIA": "DAY", "DIASEM": "WEEKDAY", "MEDIANA": "MEDIAN", "DESVEST": "STDEV", "SENO": "SIN", "RADIANES": "RADIANS",
    "GRADOS": "DEGREES", "VERDADERO": "TRUE", "FALSO": "FALSE", "SI.ND": "IFNA", "SI.CONJUNTO": "IFS",
    "BUSCARX": "XLOOKUP", "UNIRCADENAS": "TEXTJOIN", "DIAS": "DAYS", "K.ESIMO.MAYOR": "LARGE", "K.ESIMO.MENOR": "SMALL",
}
ESTILOS_HOJA = (
    f'<styleSheet xmlns="{S}">'
    '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
    '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FFE7EEF7"/><bgColor indexed="64"/></patternFill></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="5"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'
    '<xf numFmtId="14" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
    '<xf numFmtId="9" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
    '<xf numFmtId="10" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs>'
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
    '</styleSheet>')


def _letras(n: int) -> str:
    out = ""
    while n > 0:
        n, resto = divmod(n - 1, 26)
        out = chr(65 + resto) + out
    return out


def _sin_tildes(nombre: str) -> str:
    return nombre.translate(str.maketrans("ÁÉÍÓÚÜ", "AEIOUU"))


def formula(dicha: str):
    """La formula tal como va en el archivo (en ingles, con comas), o None si no es de fiar.

    Una celda que empieza por = la calcula Excel al abrir. Solo pasan operaciones entre celdas
    y funciones de la lista: nada que lea otro archivo, llame a internet o lance un programa.
    """
    cuerpo = dicha.strip()[1:].strip()
    if not cuerpo or len(cuerpo) > 2000 or cuerpo.count('"') % 2:
        return None
    trozos = re.split(r'("[^"]*")', cuerpo)            # los textos entre comillas no se tocan
    fuera = "".join(trozos[::2])
    # | es DDE (lanza programas), [] otro libro, {} matrices, @ y # tablas: nada de eso
    if not re.fullmatch(r"[\w\s.,;:()+\-*/^&<>=%'!$]*", fuera) or "!!" in fuera:
        return None
    espanola = ";" in fuera                           # 1,5 es decimal y ; separa

    def traduce(hallada):
        nombre = hallada.group(1).upper()
        nombre = EN_ESPANOL.get(nombre) or EN_ESPANOL.get(_sin_tildes(nombre)) or nombre
        return ("_xlfn." if nombre in NUEVAS else "") + nombre + "("

    for n in range(0, len(trozos), 2):
        trozo = trozos[n]
        if espanola:
            trozo = re.sub(r"(?<=\d),(?=\d)", ".", trozo).replace(";", ",")
        trozo = re.sub(r"(?<![\w.])([^\W\d_][\w.]*)\s*\(", traduce, trozo)
        for palabra, vale in (("VERDADERO", "TRUE"), ("FALSO", "FALSE")):
            trozo = re.sub(rf"(?<![\w.!]){palabra}(?![\w.(!])", vale, trozo, flags=re.I)
        trozos[n] = trozo
    # todo lo que quede pegado a un parentesis tiene que ser una funcion de la lista
    for nombre in re.findall(r"([\w.]+)\s*\(", "".join(trozos[::2])):
        nueva = nombre.startswith("_xlfn.")
        if (nombre[6:] not in NUEVAS) if nueva else (nombre not in FUNCIONES):
            return None
    # Excel da el archivo por roto si una formula no se deja leer: parentesis casados, y
    # ninguna coma suelta fuera de ellos (ahi una coma entre cifras es un decimal a la espanola)
    hondo = 0
    for n in range(0, len(trozos), 2):
        letras = list(trozos[n])
        for i, letra in enumerate(letras):
            hondo += (letra == "(") - (letra == ")")
            if hondo < 0:
                return None
            if letra == "," and hondo == 0:
                if not (0 < i < len(letras) - 1 and letras[i - 1].isdigit() and letras[i + 1].isdigit()):
                    return None
                letras[i] = "."
        trozos[n] = "".join(letras)
    return None if hondo else "".join(trozos)


def _celda(referencia: str, texto: str, cabecera: bool, avisos: list) -> tuple[str, int]:
    """Una celda en XML y lo ancho que se ve."""
    texto = RARAS.sub("", texto).strip()
    if not texto:
        return "", 0
    ancho = min(60, len(texto))
    if texto.startswith("=") and len(texto) > 1:
        limpia = formula(texto)
        if limpia is not None:
            return f'<c r="{referencia}"><f>{_x(limpia)}</f></c>', 12
        avisos.append(referencia)
    elif ENTERO.fullmatch(texto) or DECIMAL.fullmatch(texto):
        return f'<c r="{referencia}"><v>{texto.replace(",", ".")}</v></c>', ancho
    elif PORCIENTO.fullmatch(texto):
        numero = PORCIENTO.fullmatch(texto).group(1).replace(",", ".")
        fino = POR_CIENTO_FINO if "." in numero else POR_CIENTO
        return f'<c r="{referencia}" s="{fino}"><v>{float(numero) / 100:.12g}</v></c>', ancho
    elif DIA.fullmatch(texto):
        a, m, d, d2, m2, a2 = DIA.fullmatch(texto).groups()
        try:
            dia = date(int(a or a2), int(m or m2), int(d or d2))
            if dia.year >= 1900:
                return f'<c r="{referencia}" s="{FECHA}"><v>{(dia - date(1899, 12, 30)).days}</v></c>', 11
        except ValueError:
            pass
    return (f'<c r="{referencia}"' + (f' s="{CABECERA}"' if cabecera else "")
            + f' t="inlineStr"><is><t>{_x(texto)}</t></is></c>', ancho)


def _hojas(texto: str) -> list[tuple[str, list[list[str]]]]:
    """El contenido partido en hojas y filas. «# Nombre» empieza una hoja."""
    hojas, filas, nombre, separador = [], [], "", None
    for linea in texto.split("\n"):
        if not linea.strip():
            continue
        titulo = TITULO.match(linea) if "\t" not in linea and "|" not in linea else None
        if titulo:
            if filas:
                hojas.append((nombre, filas))
            filas, nombre, separador = [], titulo.group(2), None
            continue
        if FILA.match(linea) or RAYA.match(linea):
            if not RAYA.match(linea):
                filas.append(_celdas(linea))
            continue
        if separador is None:
            separador = ("\t" if "\t" in linea else "|" if " | " in linea else ";" if ";" in linea
                         else "|" if "|" in linea else ",")
        if separador == "|":
            filas.append([celda.strip() for celda in linea.split("|")])
        else:
            filas.append([celda.strip() for celda in next(csv.reader([linea], delimiter=separador))])
    if filas:
        hojas.append((nombre, filas))
    return hojas


def _nombre_hoja(dicho: str, n: int, usados: set) -> str:
    limpio = re.sub(r"[\[\]:*?/\\']", " ", RARAS.sub("", dicho)).strip()[:31].strip() or f"Hoja{n}"
    base, k = limpio, 2
    while limpio.lower() in usados:
        limpio = f"{base[:28]} {k}"
        k += 1
    usados.add(limpio.lower())
    return limpio


def excel(contenido) -> tuple[bytes, str]:
    """Un .xlsx: una fila por linea, celdas separadas por « | », tabulador, ; o coma. La primera fila
    de cada hoja es la cabecera. Lo que empieza por = es una formula. Devuelve el archivo y, si
    alguna formula no era de fiar y ha quedado como texto, una nota que lo dice."""
    hojas = _hojas(_medido(contenido))
    if not hojas:
        raise Fallo("No hay filas que escribir.", "ESCRIBE_VACIO", 400)
    if len(hojas) > HOJAS_MAS or any(len(filas) > FILAS_MAS or max(len(f) for f in filas) > COLUMNAS_MAS for _, filas in hojas):
        raise Fallo("Eso es demasiado para un solo Excel. Pártelo en varios.", "ESCRIBE_GRANDE", 413)
    usados, nombres, piezas, notas = set(), [], {}, []
    for n, (dicho, filas) in enumerate(hojas, 1):
        nombres.append(_nombre_hoja(dicho, n, usados))
        anchos, cuerpo, avisos = {}, [], []
        for f, fila in enumerate(filas, 1):
            celdas = []
            for c, texto in enumerate(fila, 1):
                xml, ancho = _celda(f"{_letras(c)}{f}", texto, f == 1, avisos)
                if xml:
                    celdas.append(xml)
                    anchos[c] = max(anchos.get(c, 0), ancho)
            if celdas:
                cuerpo.append(f'<row r="{f}">' + "".join(celdas) + "</row>")
        if avisos:
            notas.append(f"«{nombres[-1]}»: " + ", ".join(avisos[:8]) + (f" y {len(avisos) - 8} más" if len(avisos) > 8 else ""))
        columnas = "".join(f'<col min="{c}" max="{c}" width="{max(8, min(60, ancho + 2))}" customWidth="1"/>'
                           for c, ancho in sorted(anchos.items()))
        piezas[f"xl/worksheets/sheet{n}.xml"] = (
            f'<worksheet xmlns="{S}"><sheetViews><sheetView' + (' tabSelected="1"' if n == 1 else "")
            + ' workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
              '<selection pane="bottomLeft" activeCell="A2" sqref="A2"/></sheetView></sheetViews>'
              '<sheetFormatPr defaultRowHeight="15"/>'
            + (f"<cols>{columnas}</cols>" if columnas else "")
            + "<sheetData>" + "".join(cuerpo) + "</sheetData></worksheet>")
    tipo = "application/vnd.openxmlformats-officedocument.spreadsheetml."
    libro = (f'<workbook xmlns="{S}" xmlns:r="{OFICINA}"><bookViews><workbookView/></bookViews><sheets>'
             + "".join(f'<sheet name="{_x(nombre)}" sheetId="{n}" r:id="rId{n}"/>' for n, nombre in enumerate(nombres, 1))
             + '</sheets><calcPr fullCalcOnLoad="1"/></workbook>')
    nota = ("Estas fórmulas no las reconozco y han quedado escritas como texto, sin calcular: " + "; ".join(notas)
            + ". Valen operaciones entre celdas y las funciones corrientes de Excel.") if notas else ""
    return _zip({
        "[Content_Types].xml": _tipos({"xl/workbook.xml": tipo + "sheet.main+xml", "xl/styles.xml": tipo + "styles+xml",
                                       **{parte: tipo + "worksheet+xml" for parte in piezas}}),
        "_rels/.rels": _enlaces([("officeDocument", "xl/workbook.xml")]),
        "xl/workbook.xml": libro,
        "xl/_rels/workbook.xml.rels": _enlaces([("worksheet", f"worksheets/sheet{n}.xml") for n in range(1, len(nombres) + 1)]
                                               + [("styles", "styles.xml")]),
        "xl/styles.xml": ESTILOS_HOJA,
        **piezas,
    }), nota
