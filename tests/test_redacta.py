"""Dejarte un Word o un Excel de verdad.

Lo que se vigila: que el archivo es un paquete de Office bien formado, con cada
cosa donde Word y Excel la esperan; que lo escrito se vuelve a leer igual con el
lector de ALPHA; que los números, las fechas y los porcentajes son eso y no
texto; y que por una celda no entra una fórmula que lance un programa, lea otro
archivo o llame a internet.

Además de esto, los archivos se validaron contra los esquemas oficiales de Office
y se abrieron con LibreOffice, python-docx y openpyxl al escribir el código; eso
no se puede repetir aquí sin esas herramientas.
"""
import io
import re
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock
from xml.etree import ElementTree

from nucleo import archivos, documentos, herramientas, redacta
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
ACTA = """# Acta de reunión de obra
Asistentes: dirección facultativa, **instalador** y *propiedad*. Ver [la norma](https://www.boe.es/rite) y `CL-02`.

## Acuerdos
- Revisar el caudal del climatizador CL-02.
- Enviar planos de la planta 2.
  - Con las cotas de los conductos.

## Pasos
1. Medir el caudal: 2 * 3 = 6 y a*b*c no es cursiva.
2. Comparar con el proyecto.
   1. Si falta más del 10 %, avisar.

1. Otra lista, que vuelve a empezar.
2. Y sigue.

| Partida | Responsable | Plazo |
|---|:---:|---|
| Rejillas | Hidrotec | 15 de enero |
| Caudal & presión | 300 Pa <medidos> | "en obra" |

---
Texto final.
"""
CARGAS = """# Cargas
Zona | Superficie (m²) | Carga (W) | W/m² | Revisado | Simultaneidad | Código
Oficina 1 | 24,5 | 3120 | =C2/B2 | 2026-12-24 | 85% | 007
Oficina 2 | 31 | 4050 | =REDONDEAR(C3/B3;1) | 24/12/2026 | 12,5% | A-12
Total | =SUMA(B2:B3) | =SUM(C2:C3) | =SI(B4>0;C4/B4;"sin datos") | | | -3

# Equipos
| Equipo | Potencia (kW) |
|---|---|
| CL-02 | 12.5 |
| Malo | =WEBSERVICE("http://x.y") |
"""


def piezas(datos: bytes) -> dict:
    with zipfile.ZipFile(io.BytesIO(datos)) as paquete:
        return {nombre: paquete.read(nombre).decode("utf-8") for nombre in paquete.namelist()}


def arbol(texto: str):
    return ElementTree.fromstring(texto.encode("utf-8"))


def falla(caso, codigo, trabajo, *args):
    with caso.assertRaises(Fallo) as mal:
        trabajo(*args)
    caso.assertEqual(mal.exception.code, codigo, str(mal.exception))
    return str(mal.exception)


class WordTests(unittest.TestCase):
    def setUp(self):
        self.datos = redacta.word(ACTA)
        self.piezas = piezas(self.datos)
        self.cuerpo = arbol(self.piezas["word/document.xml"])[0]

    def test_it_is_a_complete_office_package(self):
        self.assertEqual(list(self.piezas), ["[Content_Types].xml", "_rels/.rels", "word/document.xml", "word/styles.xml",
                                             "word/numbering.xml", "word/_rels/document.xml.rels"])
        for nombre, texto in self.piezas.items():
            self.assertTrue(texto.startswith('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'), nombre)
            arbol(texto)                                              # cada pieza es XML bien formado
        tipos = self.piezas["[Content_Types].xml"]
        for parte in ("/word/document.xml", "/word/styles.xml", "/word/numbering.xml"):
            self.assertIn(f'PartName="{parte}"', tipos)
        self.assertIn('Target="word/document.xml"', self.piezas["_rels/.rels"])
        self.assertIn('Target="styles.xml"', self.piezas["word/_rels/document.xml.rels"])
        self.assertIn('Target="numbering.xml"', self.piezas["word/_rels/document.xml.rels"])
        self.assertEqual(self.cuerpo[-1].tag, W + "sectPr", "la sección va la última, o Word no abre")

    def test_reading_it_back_gives_the_same_document(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "acta.docx"
            ruta.write_bytes(self.datos)
            self.assertEqual(documentos.lee(ruta),
                             "# Acta de reunión de obra\n"
                             "Asistentes: dirección facultativa, instalador y propiedad. Ver la norma (https://www.boe.es/rite) y CL-02.\n"
                             "## Acuerdos\n"
                             "- Revisar el caudal del climatizador CL-02.\n"
                             "- Enviar planos de la planta 2.\n"
                             "- Con las cotas de los conductos.\n"
                             "## Pasos\n"
                             "- Medir el caudal: 2 * 3 = 6 y a*b*c no es cursiva.\n"
                             "- Comparar con el proyecto.\n"
                             "- Si falta más del 10 %, avisar.\n"
                             "- Otra lista, que vuelve a empezar.\n"
                             "- Y sigue.\n"
                             "Partida | Responsable | Plazo\n"
                             "Rejillas | Hidrotec | 15 de enero\n"
                             "Caudal & presión | 300 Pa <medidos> | \"en obra\"\n"
                             "Texto final.")

    def test_bold_italic_and_code_are_runs_and_stray_asterisks_are_not(self):
        primero = self.cuerpo[1]
        tramos = [("".join(t.text for t in r.iter(W + "t")), r.find(f"{W}rPr/{W}b") is not None,
                   r.find(f"{W}rPr/{W}i") is not None, r.find(f"{W}rPr/{W}rFonts") is not None) for r in primero.iter(W + "r")]
        self.assertEqual(tramos, [("Asistentes: dirección facultativa, ", False, False, False), ("instalador", True, False, False),
                                  (" y ", False, False, False), ("propiedad", False, True, False),
                                  (". Ver la norma (https://www.boe.es/rite) y ", False, False, False), ("CL-02", False, False, True),
                                  (".", False, False, False)])
        cuentas = [p for p in self.cuerpo.iter(W + "p") if "a*b*c" in "".join(t.text for t in p.iter(W + "t"))][0]
        self.assertEqual(len(list(cuentas.iter(W + "r"))), 1, "un asterisco suelto no parte la frase")

    def test_headings_use_the_styles_word_knows(self):
        estilos = [p.find(f"{W}pPr/{W}pStyle").get(W + "val") for p in self.cuerpo.iter(W + "p") if p.find(f"{W}pPr/{W}pStyle") is not None]
        self.assertEqual([e for e in estilos if e.startswith("Heading")], ["Heading1", "Heading2", "Heading2"])
        hoja = arbol(self.piezas["word/styles.xml"])
        nombres = {e.get(W + "styleId"): e.find(W + "name").get(W + "val") for e in hoja.iter(W + "style")}
        self.assertEqual(nombres, {"Normal": "Normal", "Heading1": "heading 1", "Heading2": "heading 2", "Heading3": "heading 3",
                                   "ListParagraph": "List Paragraph"})
        self.assertIn('<w:pStyle w:val="Heading3"/>', piezas(redacta.word("###### muy hondo"))["word/document.xml"],
                      "más de tres niveles se quedan en el tercero")

    def test_bullets_share_one_list_and_each_numbered_list_counts_from_one(self):
        listas = [(p.find(f"{W}pPr/{W}numPr/{W}numId").get(W + "val"), p.find(f"{W}pPr/{W}numPr/{W}ilvl").get(W + "val"))
                  for p in self.cuerpo.iter(W + "p") if p.find(f"{W}pPr/{W}numPr") is not None]
        self.assertEqual(listas, [("1", "0"), ("1", "0"), ("1", "1"), ("2", "0"), ("2", "0"), ("2", "1"), ("3", "0"), ("3", "0")])
        numeros = arbol(self.piezas["word/numbering.xml"])
        self.assertEqual([n.get(W + "numId") for n in numeros.iter(W + "num")], ["1", "2", "3"], "ni una de más ni una de menos")
        self.assertEqual([n.find(W + "abstractNumId").get(W + "val") for n in numeros.iter(W + "num")], ["0", "1", "1"])
        seguidas = arbol(piezas(redacta.word("1. uno\n\n2. dos\n\n3. tres"))["word/document.xml"])
        self.assertEqual({p.find(f"{W}pPr/{W}numPr/{W}numId").get(W + "val") for p in seguidas.iter(W + "p")}, {"2"},
                         "una línea en blanco entre puntos no vuelve a empezar la cuenta")

    def test_a_table_has_a_grid_a_header_row_and_a_paragraph_in_every_cell(self):
        tabla = self.cuerpo.find(W + "tbl")
        filas = tabla.findall(W + "tr")
        self.assertEqual([["".join(t.text or "" for t in c.iter(W + "t")) for c in f.findall(W + "tc")] for f in filas],
                         [["Partida", "Responsable", "Plazo"], ["Rejillas", "Hidrotec", "15 de enero"],
                          ["Caudal & presión", "300 Pa <medidos>", '"en obra"']])
        self.assertEqual(len(tabla.find(W + "tblGrid")), 3)
        self.assertIsNotNone(filas[0].find(f"{W}trPr/{W}tblHeader"))
        self.assertIsNone(filas[1].find(f"{W}trPr/{W}tblHeader"))
        for celda in tabla.iter(W + "tc"):
            self.assertEqual([hijo.tag for hijo in celda], [W + "tcPr", W + "p"])
        siguiente = list(self.cuerpo)[list(self.cuerpo).index(tabla) + 1]
        self.assertEqual(siguiente.tag, W + "p", "detrás de una tabla siempre hay un párrafo")
        desigual = arbol(piezas(redacta.word("| a | b | c |\n| 1 |\n| 1 | 2 | 3 | 4 |"))["word/document.xml"])
        self.assertEqual([len(f.findall(W + "tc")) for f in desigual.iter(W + "tr")], [4, 4, 4], "las filas cortas se rellenan")

    def test_nothing_the_text_carries_can_break_the_xml(self):
        raro = "# <título> & \"comillas\"\nUn \x00nulo, una campana\x07, un ]]> y un </w:t><w:br/> que no es etiqueta.\n| <a> | &amp; |"
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "raro.docx"
            ruta.write_bytes(redacta.word(raro))
            self.assertEqual(documentos.lee(ruta), "# <título> & \"comillas\"\nUn nulo, una campana, un ]]> y un </w:t><w:br/> que no es etiqueta.\n<a> | &amp;")

    def test_the_same_text_gives_the_same_file(self):
        self.assertEqual(redacta.word(ACTA), self.datos)
        with zipfile.ZipFile(io.BytesIO(self.datos)) as paquete:
            self.assertEqual({info.date_time for info in paquete.infolist()}, {(1980, 1, 1, 0, 0, 0)}, "sin la hora de hoy dentro")

    def test_empty_or_enormous_is_refused(self):
        for nada in ("", "   \n\n", None):
            falla(self, "ESCRIBE_VACIO", redacta.word, nada)
        falla(self, "ESCRIBE_GRANDE", redacta.word, "x" * (redacta.CABE + 1))
        self.assertEqual(len(list(arbol(piezas(redacta.word("---"))["word/document.xml"])[0])), 2, "una raya sola deja un párrafo y la sección")


class FormulaTests(unittest.TestCase):
    def test_ordinary_formulas_are_put_the_way_the_file_wants_them(self):
        for dicha, queda in (
                ("=C2/B2", "C2/B2"), ("=SUMA(B2:B4)", "SUM(B2:B4)"), ("=sum(b2:b4)", "SUM(b2:b4)"), ("= 1+2", "1+2"),
                ('=SI(B5>0;C5/B5;"sin; datos, (ni) paréntesis")', 'IF(B5>0,C5/B5,"sin; datos, (ni) paréntesis")'),
                ("=REDONDEAR(A1*1,15;2)", "ROUND(A1*1.15,2)"), ("=ROUND(A1*1.15,2)", "ROUND(A1*1.15,2)"),
                ("=A1*1,15", "A1*1.15"), ("=BUSCARV(A2;Equipos!A:C;3;FALSO)", "VLOOKUP(A2,Equipos!A:C,3,FALSE)"),
                ("=si(y(A1>0;B1>0);verdadero;falso)", "IF(AND(A1>0,B1>0),TRUE,FALSE)"), ("='Hoja 1'!A1*2", "'Hoja 1'!A1*2"),
                ('=CONTAR.SI(A:A;">10")', 'COUNTIF(A:A,">10")'), ("=BUSCARX(A1;B:B;C:C)", "_xlfn.XLOOKUP(A1,B:B,C:C)"),
                ("=XLOOKUP(A1,B:B,C:C)", "_xlfn.XLOOKUP(A1,B:B,C:C)"), ("=_xlfn.XLOOKUP(A1,B:B,C:C)", "_xlfn.XLOOKUP(A1,B:B,C:C)"),
                ("=DÍA(A1)", "DAY(A1)"), ("=AÑO(HOY())", "YEAR(TODAY())"), ("=SUM (A1:A2)", "SUM(A1:A2)"),
                ("=$A$1*B2^2-(C3+D4)/2", "$A$1*B2^2-(C3+D4)/2"), ('=A1&" kW"', 'A1&" kW"'), ("=A1>=B1", "A1>=B1"), ("=50%*A1", "50%*A1")):
            self.assertEqual(redacta.formula(dicha), queda, dicha)

    def test_what_could_reach_outside_the_sheet_is_not_a_formula(self):
        for mala in ("=cmd|'/c calc'!A1", "=MSEXCEL|'\\..\\..\\Windows\\System32\\cmd.exe'!''", '=HYPERLINK("http://a","b")',
                     '=WEBSERVICE("http://a")', '=_xlfn.WEBSERVICE("http://a")', '=_xlfn.webservice ("http://a")', "=[otro.xlsx]Hoja1!A1",
                     "='C:\\[otro.xlsx]Hoja1'!A1", '=RTD("a",,"b")', '=CALL("kernel32","WinExec","JCJ","calc",0)', '=A1+EXEC("calc")',
                     '=DDE("cmd","/c calc","x")', '=INDIRECTO("A1")', '=INDIRECT("A1")', "=IMPORTDATA(A1)", '=FILTERXML(A1,"//a")',
                     "=@SUM(A1)", "=Tabla1[#Todo]", "={1,2,3}", "=A1!!B", "=ÑAPA(1)", "=2(3)", "=A1(B1)", "=SUM.X(1)", "=1+SUMA.RARA(A1)"):
            self.assertIsNone(redacta.formula(mala), mala)

    def test_what_excel_could_not_parse_is_not_a_formula_either(self):
        for rota in ("=", "= ", '="abc', "=SUM(A1:A3", "=SUM(A1:A3))", "=)A1(", "=A1,B1", "=SUM(A1),5a", "=" + "A1+" * 700 + "1"):
            self.assertIsNone(redacta.formula(rota), rota[:30])


class ExcelTests(unittest.TestCase):
    def setUp(self):
        self.datos, self.nota = redacta.excel(CARGAS)
        self.piezas = piezas(self.datos)

    def celdas(self, hoja: int = 1) -> dict:
        return {c.get("r"): c for c in arbol(self.piezas[f"xl/worksheets/sheet{hoja}.xml"]).iter(S + "c")}

    def test_it_is_a_complete_office_package(self):
        self.assertEqual(list(self.piezas), ["[Content_Types].xml", "_rels/.rels", "xl/workbook.xml", "xl/_rels/workbook.xml.rels",
                                             "xl/styles.xml", "xl/worksheets/sheet1.xml", "xl/worksheets/sheet2.xml"])
        for nombre, texto in self.piezas.items():
            arbol(texto)
        for parte in ("/xl/workbook.xml", "/xl/styles.xml", "/xl/worksheets/sheet1.xml", "/xl/worksheets/sheet2.xml"):
            self.assertIn(f'PartName="{parte}"', self.piezas["[Content_Types].xml"])
        libro = arbol(self.piezas["xl/workbook.xml"])
        self.assertEqual([(h.get("name"), h.get("sheetId")) for h in libro.iter(S + "sheet")], [("Cargas", "1"), ("Equipos", "2")])
        self.assertEqual(libro.find(S + "calcPr").get("fullCalcOnLoad"), "1", "Excel calcula las fórmulas al abrir")
        enlaces = self.piezas["xl/_rels/workbook.xml.rels"]
        self.assertEqual(re.findall(r'Id="(rId\d)"[^>]*Target="([^"]+)"', enlaces),
                         [("rId1", "worksheets/sheet1.xml"), ("rId2", "worksheets/sheet2.xml"), ("rId3", "styles.xml")])

    def test_numbers_dates_and_percentages_are_values_not_text(self):
        c = self.celdas()
        valor = lambda r: (c[r].get("t"), c[r].get("s"), (c[r].find(S + "v").text if c[r].find(S + "v") is not None else None))  # noqa: E731
        self.assertEqual(valor("B2"), (None, None, "24.5"), "la coma decimal es un número")
        self.assertEqual(valor("C2"), (None, None, "3120"))
        self.assertEqual(valor("E2"), (None, str(redacta.FECHA), "46380"))
        self.assertEqual(valor("E3"), (None, str(redacta.FECHA), "46380"), "24/12/2026 es la misma fecha")
        self.assertEqual(valor("F2"), (None, str(redacta.POR_CIENTO), "0.85"))
        self.assertEqual(valor("F3"), (None, str(redacta.POR_CIENTO_FINO), "0.125"))
        self.assertEqual(valor("G4"), (None, None, "-3"))
        texto = lambda r: (c[r].get("t"), c[r].find(f"{S}is/{S}t").text)                                 # noqa: E731
        self.assertEqual(texto("G2"), ("inlineStr", "007"), "un código con ceros delante no se vuelve 7")
        self.assertEqual(texto("G3"), ("inlineStr", "A-12"))
        self.assertEqual(texto("A1"), ("inlineStr", "Zona"))
        self.assertEqual(c["A1"].get("s"), str(redacta.CABECERA))
        self.assertIsNone(c["A2"].get("s"))
        self.assertNotIn("E4", c, "una celda vacía no se escribe")

    def test_formulas_are_formulas_and_bad_ones_stay_as_text_and_are_reported(self):
        c = self.celdas()
        self.assertEqual({r: c[r].find(S + "f").text for r in ("D2", "D3", "B4", "C4", "D4")},
                         {"D2": "C2/B2", "D3": "ROUND(C3/B3,1)", "B4": "SUM(B2:B3)", "C4": "SUM(C2:C3)", "D4": 'IF(B4>0,C4/B4,"sin datos")'})
        mala = self.celdas(2)["B3"]
        self.assertIsNone(mala.find(S + "f"))
        self.assertEqual((mala.get("t"), mala.find(f"{S}is/{S}t").text), ("inlineStr", '=WEBSERVICE("http://x.y")'))
        self.assertEqual(self.nota, "Estas fórmulas no las reconozco y han quedado escritas como texto, sin calcular: «Equipos»: B3. "
                                    "Valen operaciones entre celdas y las funciones corrientes de Excel.")
        self.assertEqual(redacta.excel("a | b\n1 | =A2*2")[1], "")

    def test_reading_it_back_gives_the_same_table(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "cargas.xlsx"
            ruta.write_bytes(self.datos)
            self.assertEqual(documentos.lee(ruta),
                             "[Excel «cargas.xlsx» con 2 hojas: «Cargas», «Equipos».]\n\n"
                             "=== Hoja 1 «Cargas» · filas 1-4 · columnas A-G ===\n\tA\tB\tC\tD\tE\tF\tG\n"
                             "1\tZona\tSuperficie (m²)\tCarga (W)\tW/m²\tRevisado\tSimultaneidad\tCódigo\n"
                             "2\tOficina 1\t24.5\t3120\t=C2/B2\t2026-12-24\t85%\t007\n"
                             "3\tOficina 2\t31\t4050\t=ROUND(C3/B3,1)\t2026-12-24\t12.5%\tA-12\n"
                             "4\tTotal\t=SUM(B2:B3)\t=SUM(C2:C3)\t=IF(B4>0,C4/B4,\"sin datos\")\t\t\t-3\n\n"
                             "=== Hoja 2 «Equipos» · filas 1-3 · columnas A-B ===\n\tA\tB\n"
                             "1\tEquipo\tPotencia (kW)\n2\tCL-02\t12.5\n3\tMalo\t=WEBSERVICE(\"http://x.y\")")

    def test_rows_come_apart_by_bar_tab_semicolon_or_comma(self):
        for texto in ("a | b | c\n1 | 2 | 3", "| a | b | c |\n|---|---|---|\n| 1 | 2 | 3 |", "a\tb\tc\n1\t2\t3", "a;b;c\n1;2;3",
                      'a,b,c\n1,2,3', '"a","b","c"\n1,2,3'):
            c = {x.get("r"): x for x in arbol(piezas(redacta.excel(texto)[0])["xl/worksheets/sheet1.xml"]).iter(S + "c")}
            self.assertEqual(sorted(c), ["A1", "A2", "B1", "B2", "C1", "C2"], texto)
            self.assertEqual([c[r].find(S + "v").text for r in ("A2", "B2", "C2")], ["1", "2", "3"], texto)
        coma = {x.get("r"): x for x in arbol(piezas(redacta.excel('nombre;nota\n"Pérez; Ana";7,5')[0])["xl/worksheets/sheet1.xml"]).iter(S + "c")}
        self.assertEqual((coma["A2"].find(f"{S}is/{S}t").text, coma["B2"].find(S + "v").text), ("Pérez; Ana", "7.5"))
        barra = {x.get("r"): x for x in arbol(piezas(redacta.excel("a; b | c, d | =SI(A1>0;1;2)\n1 | 2 | 3")[0])["xl/worksheets/sheet1.xml"]).iter(S + "c")}
        self.assertEqual(sorted(barra), ["A1", "A2", "B1", "B2", "C1", "C2"], "con « | », un ; o una coma dentro no parten la celda")
        self.assertEqual(barra["C1"].find(S + "f").text, "IF(A1>0,1,2)")

    def test_what_looks_like_a_number_but_is_not_stays_text(self):
        c = {x.get("r"): x for x in arbol(piezas(redacta.excel(
            "a | b | c | d | e | f | g\n1.250,50 | 12-24 | 31/02/2026 | 1e5 | +34 600 | 3 kW | 24/12/1850")[0])["xl/worksheets/sheet1.xml"]).iter(S + "c")}
        for r, queda in (("A2", "1.250,50"), ("B2", "12-24"), ("C2", "31/02/2026"), ("D2", "1e5"), ("E2", "+34 600"), ("F2", "3 kW"), ("G2", "24/12/1850")):
            self.assertEqual((c[r].get("t"), c[r].find(f"{S}is/{S}t").text), ("inlineStr", queda), r)

    def test_sheet_names_are_made_legal_and_unique(self):
        libro = arbol(piezas(redacta.excel("# Cargas: planta [2]/3?\na | b\n# cargas  planta  2  3\nc | d\n# " + "x" * 40 + "\ne\nf | g")[0])["xl/workbook.xml"])
        nombres = [h.get("name") for h in libro.iter(S + "sheet")]
        self.assertEqual(nombres[2], "x" * 31)
        self.assertEqual(len(nombres), 3)
        for nombre in nombres:
            self.assertLessEqual(len(nombre), 31)
            self.assertIsNone(re.search(r"[\[\]:*?/\\']", nombre), nombre)
        self.assertEqual(len({n.lower() for n in nombres}), 3)
        sin = arbol(piezas(redacta.excel("a | b\n1 | 2")[0])["xl/workbook.xml"])
        self.assertEqual([h.get("name") for h in sin.iter(S + "sheet")], ["Hoja1"])

    def test_the_first_row_is_frozen_and_columns_fit_their_text(self):
        hoja = arbol(self.piezas["xl/worksheets/sheet1.xml"])
        self.assertEqual([h.tag for h in hoja], [S + "sheetViews", S + "sheetFormatPr", S + "cols", S + "sheetData"], "en el orden que pide Excel")
        panel = hoja.find(f"{S}sheetViews/{S}sheetView/{S}pane")
        self.assertEqual((panel.get("ySplit"), panel.get("state")), ("1", "frozen"))
        anchos = {c.get("min"): float(c.get("width")) for c in hoja.iter(S + "col")}
        self.assertEqual(sorted(anchos, key=int), ["1", "2", "3", "4", "5", "6", "7"])
        self.assertGreater(anchos["2"], anchos["3"], "«Superficie (m²)» pide más sitio que «Carga (W)»")
        self.assertLessEqual(max(anchos.values()), 62)
        self.assertEqual([f.get("r") for f in hoja.iter(S + "row")], ["1", "2", "3", "4"])

    def test_the_same_text_gives_the_same_file_and_too_much_is_refused(self):
        self.assertEqual(redacta.excel(CARGAS)[0], self.datos)
        for nada in ("", "\n \n", "# Solo un título"):
            falla(self, "ESCRIBE_VACIO", redacta.excel, nada)
        falla(self, "ESCRIBE_GRANDE", redacta.excel, "\n".join("1" for _ in range(redacta.FILAS_MAS + 1)))
        falla(self, "ESCRIBE_GRANDE", redacta.excel, " | ".join("1" for _ in range(redacta.COLUMNAS_MAS + 1)))
        falla(self, "ESCRIBE_GRANDE", redacta.excel, "\n".join(f"# h{n}\n1" for n in range(redacta.HOJAS_MAS + 1)))


class EscribirTests(unittest.TestCase):
    """Por la puerta de verdad: la herramienta, en la carpeta de la persona."""

    def setUp(self):
        casa_de_prueba(self)
        self.casa = Path(tempfile.mkdtemp(prefix="alpha-casa-")).resolve()
        self.addCleanup(shutil.rmtree, self.casa, True)
        (self.casa / "Documents").mkdir()
        for parche in (mock.patch.object(Path, "home", return_value=self.casa),
                       mock.patch.object(archivos.pc, "carpeta", side_effect=lambda cual: self.casa / "Documents")):
            parche.start()
            self.addCleanup(parche.stop)
        self.escribe = herramientas.por_nombre()["escribir_archivo"]
        self.lee = herramientas.por_nombre()["leer_archivo"]

    def test_the_extension_decides_what_is_written(self):
        dicho = self.escribe.hace({"nombre": "acta obra.docx", "contenido": ACTA})
        destino = self.casa / "Documents" / "ALPHA" / "acta obra.docx"
        self.assertEqual(dicho, f"Guardado en {destino}.")
        self.assertEqual(destino.read_bytes(), redacta.word(ACTA))
        self.assertIn("# Acta de reunión de obra\n", self.lee.hace({"ruta": str(destino)}), "lo que escribe, lo vuelve a leer")
        hoja = self.escribe.hace({"nombre": "cargas.XLSX", "contenido": CARGAS})
        libro = self.casa / "Documents" / "ALPHA" / "cargas.XLSX"
        self.assertEqual(hoja, f"Guardado en {libro}. " + redacta.excel(CARGAS)[1])
        self.assertIn("han quedado escritas como texto", hoja)
        self.assertIn("«Equipos»", self.lee.hace({"ruta": str(libro)}))
        self.assertEqual(self.escribe.hace({"nombre": "notas", "contenido": "# no es un Word"}),
                         f"Guardado en {self.casa / 'Documents' / 'ALPHA' / 'notas.txt'}.")
        self.assertEqual((self.casa / "Documents" / "ALPHA" / "notas.txt").read_text(encoding="utf-8"), "# no es un Word")
        self.escribe.hace({"nombre": "informe.doc", "contenido": "texto"})
        self.assertEqual((self.casa / "Documents" / "ALPHA" / "informe.doc.txt").read_bytes(), b"texto", "un .doc antiguo no se finge")

    def test_it_never_overwrites_and_never_leaves_a_broken_file(self):
        self.escribe.hace({"nombre": "acta.docx", "contenido": "primera"})
        self.escribe.hace({"nombre": "acta.docx", "contenido": "segunda"})
        carpeta = self.casa / "Documents" / "ALPHA"
        self.assertEqual(sorted(p.name for p in carpeta.iterdir()), ["acta-2.docx", "acta.docx"])
        self.assertEqual((documentos.lee(carpeta / "acta.docx"), documentos.lee(carpeta / "acta-2.docx")), ("primera", "segunda"))
        falla(self, "ESCRIBE_VACIO", self.escribe.hace, {"nombre": "vacio.docx", "contenido": "  "})
        falla(self, "ESCRIBE_VACIO", self.escribe.hace, {"nombre": "vacio.xlsx", "contenido": ""})
        self.assertEqual(sorted(p.name for p in carpeta.iterdir()), ["acta-2.docx", "acta.docx"], "lo que no vale no deja archivo")
        self.escribe.hace({"nombre": "..\\..\\fuera/malo.xlsx", "contenido": "a | b"})
        self.assertTrue((carpeta / "fuera malo.xlsx").is_file(), "el nombre no saca el archivo de su carpeta")

    def test_what_is_written_shows_in_the_recent_files_panel(self):
        with mock.patch.object(herramientas.tablero, "anota_archivo") as anota:
            self.escribe.hace({"nombre": "cargas.xlsx", "contenido": "a | b\n1 | 2"})
        self.assertEqual([(Path(a.args[0]).name, a.args[1]) for a in anota.call_args_list], [("cargas.xlsx", "escrito")])

    def test_the_tool_tells_the_model_how_to_write_each_kind(self):
        esquema = self.escribe.esquema()
        self.assertIn(".docx", esquema["description"])
        self.assertIn(".xlsx", esquema["description"])
        como = esquema["input_schema"]["properties"]["contenido"]["description"]
        for pista in ("Markdown", "| celda | celda |", "« | »", "cabecera", "# Nombre", "=SUMA(B2:B9)", "2026-12-24"):
            self.assertIn(pista, como)
        self.assertEqual(esquema["input_schema"]["required"], ["nombre", "contenido"])


if __name__ == "__main__":
    unittest.main()
