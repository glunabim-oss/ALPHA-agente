"""Los documentos de trabajo: leer PDF, Excel, PowerPoint y Word, y mirar imágenes y páginas.

Los archivos de tests/datos son de verdad: los PDF salen de ReportLab, y cada
Word, Excel y PowerPoint está dos veces, tal como lo guarda una biblioteca de
Python y tal como lo guarda LibreOffice, que no escriben el mismo XML.

Lo que se vigila: que el texto sale completo y en orden, con las filas de las
tablas juntas; que lo largo se lee por partes y dice cómo seguir; que lo que no
trae texto manda a mirarlo; y que mirar entrega a Claude justo las páginas
pedidas, y nada que no esté en la carpeta de la persona.
"""
import base64
import io
import json
import shutil
import struct
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest import mock

from nucleo import agente, comprobar, documentos, encargos, fluida, herramientas, pc, prepara
from nucleo.errores import Fallo
from tests.apoyo import Red, casa_de_prueba, respuesta

DATOS = Path(__file__).parent / "datos"
CON_LECTOR = unittest.skipUnless(documentos.pdf_listo(), "falta pypdf")
T = lambda texto: {"type": "text", "text": texto}                                     # noqa: E731


def png(ancho: int, alto: int) -> bytes:
    """Un PNG blanco del tamaño que se pida, hecho a mano."""
    def trozo(clase, datos):
        return struct.pack(">I", len(datos)) + clase + datos + struct.pack(">I", zlib.crc32(clase + datos))
    crudo = b"".join(b"\x00" + b"\xff" * ancho for _ in range(alto))
    return (b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 0, 0, 0, 0))
            + trozo(b"IDAT", zlib.compress(crudo)) + trozo(b"IEND", b""))


def bmp(ancho: int, alto: int) -> bytes:
    """Un BMP gris de 24 bits: un tipo que Claude no admite."""
    fila = b"\x80\x80\x80" * ancho + b"\x00" * (-3 * ancho % 4)
    cuerpo = fila * alto
    return (b"BM" + struct.pack("<IHHI", 54 + len(cuerpo), 0, 0, 54)
            + struct.pack("<IiiHHIIiiII", 40, ancho, alto, 1, 24, 0, len(cuerpo), 2835, 2835, 0, 0) + cuerpo)


def falla(caso, codigo, trabajo, *args, **kw):
    with caso.assertRaises(Fallo) as mal:
        trabajo(*args, **kw)
    caso.assertEqual(mal.exception.code, codigo, str(mal.exception))
    return str(mal.exception)


class PartesTests(unittest.TestCase):
    def test_pages_are_understood_the_ways_people_say_them(self):
        for dicho, quedan in (("", [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]), ("todas", list(range(1, 11))), ("3", [3]),
                              ("2-4", [2, 3, 4]), ("2 a 4", [2, 3, 4]), ("2 – 4", [2, 3, 4]), ("1, 3 y 7-9", [1, 3, 7, 8, 9]),
                              ("páginas 3 a 5", [3, 4, 5]), ("pág. 4", [4]), ("8-40", [8, 9, 10]), ("7;7;6", [6, 7])):
            self.assertEqual(documentos.trozos(dicho, 10), quedan, dicho)

    def test_what_is_not_a_page_is_refused_instead_of_reading_everything(self):
        for mala in ("las del final", "0", "5-2", "3-", "x"):
            falla(self, "PARTE_MAL", documentos.trozos, mala, 10)
        self.assertIn("solo tiene 10 páginas", falla(self, "PARTE_FUERA", documentos.trozos, "12-15", 10))
        self.assertIn("solo tiene 1 diapositiva", falla(self, "PARTE_FUERA", documentos.trozos, "2", 1, "diapositiva", "diapositivas"))

    def test_ranges_are_said_short(self):
        self.assertEqual(documentos._dice([4]), "la página 4")
        self.assertEqual(documentos._dice([1, 2, 3, 5, 8, 9]), "las páginas 1-3, 5, 8-9")


@CON_LECTOR
class PdfTests(unittest.TestCase):
    def test_the_text_comes_out_page_by_page_with_table_rows_together(self):
        leido = documentos.lee(DATOS / "informe.pdf")
        self.assertTrue(leido.startswith("[PDF de 3 páginas. Texto de las páginas 1-3.]\n\n--- página 1 ---\nInforme de climatización - Planta 2"))
        self.assertIn("La carga térmica total de la planta 2 es de 48,6 kW en refrigeración.", leido)
        tabla = leido[leido.index("--- página 2 ---"):leido.index("--- página 3 ---")]
        self.assertIn("Zona  Superficie (m2)  Carga (W)\nOficina 1  24,5  3120\nOficina 2  31,0  4050\nSala de reuniones  18,2  2890", tabla)
        self.assertTrue(leido.rstrip().endswith("Pendiente: confirmar con Hidrotec el plazo de las rejillas."))

    def test_only_the_pages_asked_for(self):
        leido = documentos.lee(DATOS / "informe.pdf", "3")
        self.assertTrue(leido.startswith("[PDF de 3 páginas. Texto de la página 3.]"))
        self.assertIn("El climatizador CL-02 queda en la cubierta", leido)
        self.assertNotIn("Tabla de cargas", leido)
        falla(self, "PARTE_FUERA", documentos.lee, DATOS / "informe.pdf", "9")
        falla(self, "PARTE_MAL", documentos.lee, DATOS / "informe.pdf", "la última")

    def test_a_long_one_is_read_in_parts_and_following_the_hint_reads_it_all(self):
        vistos, pide, vueltas = [], "", 0
        while vueltas < 10:
            vueltas += 1
            leido = documentos.lee(DATOS / "largo.pdf", pide)
            self.assertLess(len(leido), documentos.TOPE + 400)
            vistos += [int(n) for n in __import__("re").findall(r"--- página (\d+) ---", leido)]
            sigue = __import__("re").search(r"pídelas con paginas=«(\d+-\d+)»", leido)
            if not sigue:
                break
            pide = sigue.group(1)
        self.assertEqual(vistos, list(range(1, 41)), "ni se salta ni repite ninguna")
        self.assertGreater(vueltas, 2)
        self.assertIn("Línea 35 del capítulo 40", leido)

    def test_a_scanned_one_says_to_look_at_it_instead(self):
        leido = documentos.lee(DATOS / "escaneado.pdf")
        self.assertEqual(leido, "[PDF de 2 páginas. En las páginas 1-2 no hay texto: está escaneado o son planos y figuras. "
                                "Para verlo, usa mirar_archivo con las páginas que hagan falta (hasta 8 por vez).]")
        mixto = documentos.lee(DATOS / "mixto.pdf")
        self.assertIn("--- página 2 ---\n(sin texto)", mixto)
        self.assertIn("conducto de 300 x 200 mm", mixto)
        self.assertTrue(mixto.endswith("(La página 2 casi no trae texto: si es un plano o está escaneada, mírala con mirar_archivo.)"))

    def test_a_short_page_is_still_shown(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "portada.pdf"
            ruta.write_bytes(comprobar._pdf_minimo("ANEXO 3"))
            self.assertIn("--- página 1 ---\nANEXO 3", documentos.lee(ruta))

    def test_a_password_stops_it_and_mere_restrictions_do_not(self):
        self.assertIn("contraseña", falla(self, "PDF_CLAVE", documentos.lee, DATOS / "protegido.pdf"))
        falla(self, "PDF_CLAVE", documentos.mira, DATOS / "protegido.pdf")
        self.assertIn("El climatizador CL-02", documentos.lee(DATOS / "solo-permisos.pdf", "3"))

    def test_a_broken_one_is_an_answer_not_a_crash(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "roto.pdf"
            ruta.write_bytes(b"%PDF-1.4\nesto no es un PDF de verdad")
            falla(self, "LEER_FALLO", documentos.lee, ruta)
            falla(self, "LEER_FALLO", documentos.mira, ruta)

    def test_without_the_reader_it_says_how_to_get_it(self):
        with mock.patch.object(documentos, "pdf_listo", return_value=False):
            self.assertIn("INICIAR_ALPHA.cmd", falla(self, "SIN_LECTOR_PDF", documentos.lee, DATOS / "informe.pdf"))

    def test_looking_sends_exactly_the_pages_asked_for(self):
        import pypdf
        documento, nota = documentos.mira(DATOS / "largo.pdf", "3-5")
        self.assertEqual((documento["type"], documento["source"]["type"], documento["source"]["media_type"]),
                         ("document", "base64", "application/pdf"))
        dentro = pypdf.PdfReader(io.BytesIO(base64.b64decode(documento["source"]["data"])))
        self.assertEqual(len(dentro.pages), 3)
        self.assertEqual([p.extract_text().splitlines()[0] for p in dentro.pages], ["Capítulo 3", "Capítulo 4", "Capítulo 5"])
        self.assertEqual(nota, {"type": "text", "text": "Aquí tienes las páginas 3-5 de «largo.pdf», que tiene 40."})

    def test_looking_is_capped_and_says_what_is_left(self):
        import pypdf
        documento, nota = documentos.mira(DATOS / "largo.pdf")
        self.assertEqual(len(pypdf.PdfReader(io.BytesIO(base64.b64decode(documento["source"]["data"]))).pages), documentos.MIRA)
        self.assertEqual(nota["text"], "Aquí tienes las páginas 1-8 de «largo.pdf», que tiene 40. "
                                       "Quedan por ver las páginas 9-40: pídelas solo si hacen falta.")

    def test_a_small_one_goes_as_it_is(self):
        documento, _ = documentos.mira(DATOS / "escaneado.pdf")
        self.assertEqual(base64.b64decode(documento["source"]["data"]), (DATOS / "escaneado.pdf").read_bytes())

    def test_pages_too_heavy_are_refused(self):
        with mock.patch.object(documentos, "PESO_PDF", 2000):
            self.assertIn("Pide menos páginas", falla(self, "MIRA_PESA", documentos.mira, DATOS / "largo.pdf", "1-8"))


class ExcelTests(unittest.TestCase):
    def test_a_workbook_saved_by_libreoffice_comes_out_with_its_values(self):
        leido = documentos.lee(DATOS / "cargas.xlsx")
        self.assertTrue(leido.startswith("[Excel «cargas.xlsx» con 4 hojas: «Cargas», «Equipos», «Auxiliar» (oculta), «Vacía».]"))
        self.assertIn("=== Hoja 1 «Cargas» · filas 1-7 · columnas A-H ===\n\tA\tB\tC\tD\tE\tF\tG\tH\n"
                      "1\tZona\tSuperficie (m²)\tCarga (W)\tW/m²\tOcupación\tRevisado\tSimultaneidad\n"
                      "2\tOficina 1\t24.5\t3120\t127.346938776\t4\t2026-12-24\t85%\t2026-12-24 09:30\n"
                      "3\tOficina 2\t31\t4050\t130.64516129\t6\t2026-12-24\t85%\t07:45\n"
                      "4\tSala de reuniones\t18.2\t2890\t158.791208791\t12\t2026-12-24\t85%\tVERDADERO\n"
                      "5\tTotal\t73.7\t10060\t136.499321574\t22\n"
                      "7\tNota: con salto de línea\n", leido)
        self.assertIn("=== Hoja 2 «Equipos» · filas 1-3 · columnas A-C ===\n\tA\tB\tC\n1\tEquipo\tModelo\tPotencia (kW)\n"
                      "2\tCL-02\tTopVent 5\t12.5\n3\tVEX-03\tRotoMax\t3.2", leido)
        self.assertIn("=== Hoja 3 «Auxiliar» (oculta) · fila 1 · columnas A-B ===\n\tA\tB\n1\tfactor\t1.15", leido)
        self.assertTrue(leido.endswith("=== Hoja 4 «Vacía» · sin datos ==="))

    def test_one_never_calculated_shows_the_formula_where_the_value_would_be(self):
        leido = documentos.lee(DATOS / "cargas-openpyxl.xlsx", hoja="Cargas")
        self.assertIn("2\tOficina 1\t24.5\t3120\t=C2/B2\t4\t2026-12-24\t85%\t2026-12-24 09:30\n", leido)
        self.assertIn("5\tTotal\t=SUM(B2:B4)\t=SUM(C2:C4)\t=C5/B5\t=SUM(E2:E4)\n", leido)

    def test_formulas_come_with_the_value_when_asked(self):
        leido = documentos.lee(DATOS / "cargas.xlsx", hoja="cargas", formulas=True)
        self.assertIn("5\tTotal\t73.7 {=SUM(B2:B4)}\t10060 {=SUM(C2:C4)}\t136.499321574 {=C5/B5}\t22 {=SUM(E2:E4)}\n", leido)
        self.assertNotIn("{=", documentos.lee(DATOS / "cargas.xlsx", hoja="cargas"))

    def test_a_sheet_is_picked_by_name_or_number(self):
        for pedida in ("Equipos", "EQUIPOS", "equipos", "2"):
            leido = documentos.lee(DATOS / "cargas.xlsx", hoja=pedida)
            self.assertIn("=== Hoja 2 «Equipos»", leido, pedida)
            self.assertNotIn("«Cargas» ·", leido, pedida)
        self.assertIn("=== Hoja 4 «Vacía» · sin datos", documentos.lee(DATOS / "cargas.xlsx", hoja="vacia"))
        dicho = falla(self, "HOJA_NADA", documentos.lee, DATOS / "cargas.xlsx", hoja="Presupuesto")
        self.assertIn("Las hojas son: «Cargas», «Equipos», «Auxiliar» (oculta), «Vacía».", dicho)

    def test_a_wide_sheet_says_it_was_cut_on_the_right(self):
        leido = documentos.lee(DATOS / "cargas.xlsx", hoja="1")
        self.assertNotIn("muy a la derecha", leido)
        self.assertIn("(La hoja es más ancha: enseño hasta la columna BH.)", leido)

    def test_rows_are_picked_and_a_long_sheet_says_how_to_go_on(self):
        leido = documentos.lee(DATOS / "largo.xlsx")
        self.assertLess(len(leido), documentos.TOPE + 400)
        sigue = __import__("re").search(r"\(Cortada en la fila (\d+): para seguir, hoja=«Mediciones» y filas=«(\d+-\d+)».\)$", leido)
        self.assertTrue(sigue, leido[-200:])
        cortada = int(sigue.group(1))
        self.assertIn(f"\n{cortada - 1}\t{cortada - 2}\tPartida número {cortada - 2} de", leido)
        siguiente = documentos.lee(DATOS / "largo.xlsx", hoja="Mediciones", filas=sigue.group(2))
        self.assertIn(f"· filas {cortada}-{cortada + 500} ·", siguiente)
        self.assertIn(f"\n{cortada}\t{cortada - 1}\tPartida número {cortada - 1} de", siguiente, "sigue justo donde se cortó")
        final = documentos.lee(DATOS / "largo.xlsx", filas="2999-3010")
        self.assertIn("· filas 2999-3001 ·", final)
        self.assertTrue(final.endswith("3001\t3000\tPartida número 3000 de la medición de conductos y rejillas\t4500"))
        self.assertIn("sin datos en esas filas", documentos.lee(DATOS / "largo.xlsx", filas="5000-5010"))
        falla(self, "PARTE_MAL", documentos.lee, DATOS / "largo.xlsx", filas="las últimas")

    def test_numbers_dates_and_percentages_read_as_a_person_sees_them(self):
        self.assertEqual([documentos._numero(v) for v in (3120.0, 24.5, 0.1 + 0.2, -7.0, 1e20)], ["3120", "24.5", "0.3", "-7", "1e+20"])
        self.assertEqual(documentos._fecha(46380.0, False), "2026-12-24")
        self.assertEqual(documentos._fecha(46380.395833333, False), "2026-12-24 09:30")
        self.assertEqual(documentos._fecha(0.5, False), "12:00")
        self.assertEqual(documentos._fecha(44918.0, True), "2026-12-24", "los libros hechos en un Mac antiguo cuentan desde 1904")
        for formato, es in (("dd/mm/yyyy", True), ("d-mmm-yy", True), ("[h]:mm", True), ("hh:mm:ss", True), ("0.00", False),
                            ("#,##0.00 \"días\"", False), ("General", False), ("0.00E+00", False), ("[Red]0.0", False), ("@", False)):
            self.assertEqual(documentos._es_fecha(formato), es, formato)
        self.assertEqual((documentos._columna("A1"), documentos._columna("BC12"), documentos._letras(55), documentos._letras(26)), (1, 55, "BC", "Z"))

    def test_what_is_not_a_workbook_is_an_answer(self):
        with tempfile.TemporaryDirectory() as carpeta:
            roto = Path(carpeta) / "roto.xlsx"
            roto.write_bytes(b"esto no es un zip")
            falla(self, "LEER_FALLO", documentos.lee, roto)
            sin_libro = Path(carpeta) / "otro.xlsx"
            with zipfile.ZipFile(sin_libro, "w") as paquete:
                paquete.writestr("hola.txt", "hola")
            falla(self, "LEER_FALLO", documentos.lee, sin_libro)
            dicho = falla(self, "LEER_TIPO", documentos.lee, Path(carpeta) / "viejo.xls")
            self.assertIn("guárdalo como .xlsx", dicho)


W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


class WordTests(unittest.TestCase):
    def test_headings_lists_and_tables_survive_from_both_writers(self):
        for nombre in ("acta.docx", "acta-lo.docx"):
            self.assertEqual(documentos.lee(DATOS / nombre),
                             "# Acta de reunión de obra\n"
                             "Asistentes: dirección facultativa, instalador y propiedad.\n"
                             "## Acuerdos\n"
                             "- Revisar el caudal del climatizador CL-02.\n"
                             "- Enviar planos de la planta 2 antes del viernes.\n"
                             "Partida | Responsable | Plazo\n"
                             "Rejillas | Hidrotec | 15 de enero\n"
                             "Conductos | Climasur | 30 de enero\n"
                             "Caudal & presión: 300 Pa <medidos> en obra.", nombre)

    def test_deleted_text_and_duplicated_boxes_are_not_read(self):
        cuerpo = (f'<w:document {W} xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"><w:body>'
                  '<w:p><w:r><w:t>El plazo es de </w:t></w:r><w:del><w:r><w:delText>dos</w:delText></w:r></w:del>'
                  '<w:ins><w:r><w:t>tres</w:t></w:r></w:ins><w:r><w:t xml:space="preserve"> semanas.</w:t></w:r></w:p>'
                  '<w:p><w:r><mc:AlternateContent><mc:Choice Requires="wps"><w:txbxContent><w:p><w:r><w:t>Cuadro</w:t></w:r></w:p>'
                  '</w:txbxContent></mc:Choice><mc:Fallback><w:txbxContent><w:p><w:r><w:t>Cuadro</w:t></w:r></w:p></w:txbxContent>'
                  '</mc:Fallback></mc:AlternateContent></w:r></w:p>'
                  '<w:p><w:r><w:t>Uno</w:t><w:tab/><w:t>dos</w:t><w:br/><w:t>tres</w:t></w:r></w:p>'
                  '<w:sectPr/></w:body></w:document>')
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "cambios.docx"
            with zipfile.ZipFile(ruta, "w") as paquete:
                paquete.writestr("word/document.xml", cuerpo)
            self.assertEqual(documentos.lee(ruta), "El plazo es de tres semanas.\nCuadro\nUno\tdos\ntres")
            vacio = Path(carpeta) / "vacio.docx"
            with zipfile.ZipFile(vacio, "w") as paquete:
                paquete.writestr("word/document.xml", f"<w:document {W}><w:body/></w:document>")
            self.assertEqual(documentos.lee(vacio), "(el documento esta vacio)")
            roto = Path(carpeta) / "roto.docx"
            roto.write_bytes(b"PK esto no es un zip")
            falla(self, "LEER_FALLO", documentos.lee, roto)
            self.assertIn("guárdalo como .docx", falla(self, "LEER_TIPO", documentos.lee, Path(carpeta) / "viejo.doc"))

    def test_a_long_document_is_cut_and_says_so(self):
        parrafo = "<w:p><w:r><w:t>" + "caudal " * 30 + "</w:t></w:r></w:p>"
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "largo.docx"
            with zipfile.ZipFile(ruta, "w") as paquete:
                paquete.writestr("word/document.xml", f"<w:document {W}><w:body>{parrafo * 400}</w:body></w:document>")
            leido = documentos.lee(ruta)
            self.assertIn("(cortado: el documento tiene", leido)
            self.assertLess(len(leido), documentos.TOPE + 200)


class PowerPointTests(unittest.TestCase):
    def test_slides_come_in_order_with_tables_and_notes_from_both_writers(self):
        for nombre in ("propuesta.pptx", "propuesta-lo.pptx"):
            self.assertEqual(documentos.lee(DATOS / nombre),
                             "[PowerPoint de 3 diapositivas. Texto de las diapositivas 1-3.]\n\n"
                             "--- diapositiva 1 ---\nPropuesta de climatización\nTorre Norte · Planta 2\n\n"
                             "--- diapositiva 2 ---\nSistema propuesto\nVRF con recuperación de calor\n"
                             "Climatizador de aire primario\nControl por zonas\n"
                             "Notas: Recordar el plazo de entrega de las rejillas.\n\n"
                             "--- diapositiva 3 ---\nCargas por zona\nZona | Carga (W)\nOficina 1 | 3120\nOficina 2 | 4050", nombre)

    def test_only_the_slides_asked_for(self):
        leido = documentos.lee(DATOS / "propuesta.pptx", "3")
        self.assertTrue(leido.startswith("[PowerPoint de 3 diapositivas. Texto de la diapositiva 3.]\n\n--- diapositiva 3 ---\nCargas por zona"))
        self.assertIn("solo tiene 3 diapositivas", falla(self, "PARTE_FUERA", documentos.lee, DATOS / "propuesta.pptx", "7"))
        with tempfile.TemporaryDirectory() as carpeta:
            self.assertIn("guárdalo como .pptx", falla(self, "LEER_TIPO", documentos.lee, Path(carpeta) / "vieja.ppt"))
            roto = Path(carpeta) / "rota.pptx"
            roto.write_bytes(b"nada")
            falla(self, "LEER_FALLO", documentos.lee, roto)


class ImagenTests(unittest.TestCase):
    def test_the_kind_and_size_are_read_from_the_file_itself(self):
        self.assertEqual(documentos._clase((DATOS / "plano.png").read_bytes()), ("image/png", 600, 400))
        self.assertEqual(documentos._clase((DATOS / "plano.jpg").read_bytes()), ("image/jpeg", 600, 400))
        self.assertEqual(documentos._clase((DATOS / "plano.gif").read_bytes()), ("image/gif", 600, 400))
        self.assertEqual(documentos._clase((DATOS / "plano.webp").read_bytes())[0], "image/webp")
        self.assertEqual(documentos._clase(png(8200, 3)), ("image/png", 8200, 3))
        for otra in (bmp(4, 4), b"", b"hola", (DATOS / "informe.pdf").read_bytes()):
            self.assertIsNone(documentos._clase(otra))

    def test_an_image_goes_to_claude_untouched_whatever_its_name_says(self):
        with tempfile.TemporaryDirectory() as carpeta:
            for nombre, tipo in (("plano.png", "image/png"), ("plano.jpg", "image/jpeg"), ("plano.gif", "image/gif"), ("plano.webp", "image/webp")):
                imagen, nota = documentos.mira(DATOS / nombre)
                self.assertEqual((imagen["type"], imagen["source"]["type"], imagen["source"]["media_type"]), ("image", "base64", tipo))
                self.assertEqual(base64.b64decode(imagen["source"]["data"]), (DATOS / nombre).read_bytes())
                self.assertEqual(nota, {"type": "text", "text": f"Esta es la imagen «{nombre}»."})
            disfrazada = Path(carpeta) / "foto.png"                   # un JPEG con nombre de PNG
            shutil.copy(DATOS / "plano.jpg", disfrazada)
            self.assertEqual(documentos.mira(disfrazada)[0]["source"]["media_type"], "image/jpeg")

    def test_too_big_or_of_a_kind_claude_does_not_take_is_converted_first(self):
        with tempfile.TemporaryDirectory() as carpeta, mock.patch.object(pc, "encoge", return_value=b"\xff\xd8\xff-jpeg-") as encoge:
            casos = {"mapa.bmp": bmp(8, 8), "ancha.png": png(8200, 3), "pesada.png": png(40, 40), "plano.tif": b"II*\x00resto"}
            for nombre, datos in casos.items():
                (Path(carpeta) / nombre).write_bytes(datos)
            with mock.patch.object(documentos, "PESO_FOTO", len(casos["pesada.png"]) - 1):
                imagen, _ = documentos.mira(Path(carpeta) / "pesada.png")
            self.assertEqual((imagen["source"]["media_type"], base64.b64decode(imagen["source"]["data"])), ("image/jpeg", b"\xff\xd8\xff-jpeg-"))
            for nombre in ("mapa.bmp", "ancha.png", "plano.tif"):
                self.assertEqual(documentos.mira(Path(carpeta) / nombre)[0]["source"]["media_type"], "image/jpeg", nombre)
            self.assertEqual(encoge.call_count, 4)

    @unittest.skipIf(pc.WINDOWS, "en Windows se convierte de verdad")
    def test_where_it_cannot_be_converted_it_says_what_it_takes(self):
        with tempfile.TemporaryDirectory() as carpeta:
            (Path(carpeta) / "mapa.bmp").write_bytes(bmp(8, 8))
            self.assertIn("PNG, JPG, GIF y WebP de hasta 7 MB", falla(self, "MIRA_FOTO", documentos.mira, Path(carpeta) / "mapa.bmp"))

    @unittest.skipUnless(pc.WINDOWS, "la conversión la hace Windows")
    def test_windows_really_shrinks_and_converts(self):
        casa_de_prueba(self)
        with tempfile.TemporaryDirectory() as carpeta:
            for nombre, datos, mide in (("mapa.bmp", bmp(2800, 100), (2576, 92)), ("ancha.png", png(8200, 30), (2576, 9)), ("chica.bmp", bmp(300, 200), (300, 200))):
                ruta = Path(carpeta) / nombre
                ruta.write_bytes(datos)
                imagen, _ = documentos.mira(ruta)
                clase = documentos._clase(base64.b64decode(imagen["source"]["data"]))
                self.assertEqual(imagen["source"]["media_type"], "image/jpeg", nombre)
                self.assertEqual(clase[0], "image/jpeg", nombre)
                self.assertLessEqual(abs(clase[1] - mide[0]) + abs(clase[2] - mide[1]), 2, (nombre, clase))
                self.assertEqual(ruta.read_bytes(), datos, "el original no se toca")
            roto = Path(carpeta) / "rota.bmp"
            roto.write_bytes(b"BM esto no es una imagen")
            falla(self, "MIRA_FOTO", documentos.mira, roto)

    def test_what_is_neither_an_image_nor_a_pdf_is_sent_to_the_right_tool(self):
        self.assertIn("leer_archivo", falla(self, "MIRA_TIPO", documentos.mira, DATOS / "acta.docx"))
        self.assertIn("leer_archivo", falla(self, "MIRA_TIPO", documentos.mira, DATOS / "cargas.xlsx"))
        self.assertIn("Miro imágenes y PDF", falla(self, "MIRA_TIPO", documentos.mira, Path("plano.dwg")))
        self.assertIn("mirar_archivo", falla(self, "LEER_TIPO", documentos.lee, DATOS / "plano.png"))


class ManosTests(unittest.TestCase):
    """Por la puerta de verdad: las herramientas, con la carpeta de la persona."""

    def setUp(self):
        casa_de_prueba(self)
        self.casa = Path(tempfile.mkdtemp(prefix="alpha-casa-")).resolve()
        self.addCleanup(shutil.rmtree, self.casa, True)
        (self.casa / "Documents").mkdir()
        (self.casa / "AppData").mkdir()
        for nombre in ("informe.pdf", "largo.pdf", "escaneado.pdf", "cargas.xlsx", "propuesta.pptx", "acta.docx", "plano.png"):
            shutil.copy(DATOS / nombre, self.casa / "Documents" / nombre)
        shutil.copy(DATOS / "plano.png", self.casa / "AppData" / "plano.png")
        parche = mock.patch.object(Path, "home", return_value=self.casa)
        parche.start()
        self.addCleanup(parche.stop)
        self.manos = herramientas.por_nombre()
        self.fuera = Path(tempfile.mkdtemp(prefix="alpha-fuera-")).resolve()
        self.addCleanup(shutil.rmtree, self.fuera, True)
        shutil.copy(DATOS / "informe.pdf", self.fuera / "informe.pdf")

    def ruta(self, nombre):
        return str(self.casa / "Documents" / nombre)

    @CON_LECTOR
    def test_the_reading_tool_takes_pages_sheets_and_rows(self):
        leer = self.manos["leer_archivo"]
        self.assertIn("Texto de la página 2.", leer.hace({"ruta": self.ruta("informe.pdf"), "paginas": "2"}))
        self.assertIn("«Equipos»", leer.hace({"ruta": self.ruta("cargas.xlsx"), "hoja": "equipos"}))
        self.assertIn("· fila 2 ·", leer.hace({"ruta": self.ruta("cargas.xlsx"), "hoja": "1", "filas": "2"}))
        self.assertIn("{=SUM(B2:B4)}", leer.hace({"ruta": self.ruta("cargas.xlsx"), "formulas": True}))
        self.assertNotIn("{=", leer.hace({"ruta": self.ruta("cargas.xlsx"), "formulas": "sí"}), "solo un true de verdad")
        self.assertIn("--- diapositiva 2 ---", leer.hace({"ruta": self.ruta("propuesta.pptx"), "paginas": "2"}))
        self.assertIn("# Acta de reunión de obra", leer.hace({"ruta": self.ruta("acta.docx")}))
        self.assertEqual(leer.ve({"ruta": self.ruta("informe.pdf")}), "archivo enviado a Claude · " + herramientas._corta(self.ruta("informe.pdf"), 60))
        self.assertEqual(set(leer.esquema()["input_schema"]["properties"]), {"ruta", "paginas", "hoja", "filas", "formulas"})
        self.assertEqual(leer.esquema()["input_schema"]["required"], ["ruta"])

    @CON_LECTOR
    def test_the_looking_tool_hands_blocks_and_stays_inside_the_home_folder(self):
        mirar = self.manos["mirar_archivo"]
        self.assertTrue(mirar.sale)
        self.assertFalse(mirar.permiso)
        self.assertEqual([b["type"] for b in mirar.hace({"ruta": self.ruta("escaneado.pdf")})], ["document", "text"])
        self.assertEqual([b["type"] for b in mirar.hace({"ruta": self.ruta("plano.png")})], ["image", "text"])
        self.assertEqual(mirar.ve({"ruta": "C:\\Users\\yo\\plano.pdf", "paginas": "3-6"}), "archivo enseñado a Claude · C:\\Users\\yo\\plano.pdf · pág. 3-6")
        self.assertEqual(mirar.ve({"ruta": "C:\\Users\\yo\\foto.jpg"}), "archivo enseñado a Claude · C:\\Users\\yo\\foto.jpg")
        falla(self, "RUTA_FUERA", mirar.hace, {"ruta": str(self.fuera / "informe.pdf")})
        falla(self, "RUTA_FUERA", self.manos["leer_archivo"].hace, {"ruta": str(self.fuera / "informe.pdf")})
        falla(self, "RUTA_VETADA", mirar.hace, {"ruta": str(self.casa / "AppData" / "plano.png")})
        falla(self, "LEER_NADA", mirar.hace, {"ruta": self.ruta("no-esta.pdf")})

    @CON_LECTOR
    def test_what_is_read_or_looked_at_shows_in_the_recent_files_panel(self):
        with mock.patch.object(herramientas.tablero, "anota_archivo") as anota:
            self.manos["leer_archivo"].hace({"ruta": self.ruta("informe.pdf")})
            self.manos["mirar_archivo"].hace({"ruta": self.ruta("plano.png")})
            with self.assertRaises(Fallo):
                self.manos["mirar_archivo"].hace({"ruta": self.ruta("acta.docx")})
        self.assertEqual([(Path(a.args[0]).name, a.args[1]) for a in anota.call_args_list], [("informe.pdf", "leído"), ("plano.png", "visto")])

    @CON_LECTOR
    def test_the_pages_reach_claude_inside_the_tool_result_and_it_is_flagged(self):
        pide = {"type": "tool_use", "id": "toolu_1", "name": "mirar_archivo", "input": {"ruta": self.ruta("escaneado.pdf"), "paginas": "2"}}
        red = Red(respuesta([pide], "tool_use"), respuesta([T("Es el plano escaneado número 2.")]))
        alpha = agente.Agente(cliente=red.cliente())
        vistos = []
        fin = alpha.turno("mira la página 2 del escaneado", vistos.append)
        self.assertEqual(fin["dijo"], "Es el plano escaneado número 2.")
        paso = [e for e in vistos if e["t"] == "accion"][0]
        self.assertEqual((paso["ok"], paso["sale"]), (True, True))
        self.assertTrue(paso["ve"].startswith("archivo enseñado a Claude · "))
        resultado = red.pedidos[1]["messages"][-1]["content"][0]
        self.assertEqual((resultado["type"], resultado["tool_use_id"]), ("tool_result", "toolu_1"))
        self.assertEqual([b["type"] for b in resultado["content"]], ["document", "text"])
        self.assertEqual(resultado["content"][0]["source"]["media_type"], "application/pdf")
        self.assertEqual(resultado["content"][1]["text"], "Aquí tienes la página 2 de «escaneado.pdf», que tiene 2.")
        json.dumps(red.pedidos[1]["messages"])                       # lo que se manda se puede mandar

    @CON_LECTOR
    def test_an_errand_can_read_and_look_at_documents(self):
        self.assertIn("leer_archivo", encargos.PUEDE)
        self.assertIn("mirar_archivo", encargos.PUEDE)

    def test_the_voice_agent_looks_through_alphas_own_claude(self):
        sin = fluida.manos(agente.Agente())
        self.assertIn("leer_archivo", sin)
        self.assertNotIn("mirar_archivo", sin, "el modelo de ElevenLabs no ve imágenes")
        with mock.patch.object(fluida, "_con_claude", return_value=True), \
                mock.patch.object(fluida, "_aparte", return_value="Es un plano de la planta 2.") as aparte:
            mirar = fluida.manos(agente.Agente())["mirar_archivo"]
            self.assertEqual(set(mirar.esquema()["input_schema"]["properties"]), {"ruta", "paginas", "pregunta"})
            self.assertEqual(mirar.esquema()["input_schema"]["required"], ["ruta", "pregunta"])
            self.assertTrue(mirar.sale)
            dicho = mirar.hace({"ruta": self.ruta("escaneado.pdf"), "paginas": "2", "pregunta": "¿qué cota tiene el conducto?"})
        self.assertEqual(dicho, "Es un plano de la planta 2.")
        _, catalogo, internet, encargo = aparte.call_args.args
        self.assertEqual(([m.nombre for m in catalogo], internet), (["mirar_archivo"], False))
        self.assertEqual(encargo, "Mira con mirar_archivo este archivo: " + self.ruta("escaneado.pdf") + " (páginas 2). "
                                  "Contesta en dos o tres frases, para decirlo en voz alta: ¿qué cota tiene el conducto?")
        self.assertEqual(fluida._config(mirar)["response_timeout_secs"], fluida.ESPERA_LENTA)


class InstalarTests(unittest.TestCase):
    def test_the_reader_is_installed_once_and_a_failure_does_not_stop_alpha(self):
        with mock.patch.object(documentos, "pdf_listo", return_value=True), mock.patch.object(documentos, "instala") as instala:
            prepara.lector_listo()
            instala.assert_not_called()
        with mock.patch.object(documentos, "pdf_listo", return_value=False), mock.patch.object(documentos, "instala") as instala, \
                mock.patch("builtins.print") as dicho:
            prepara.lector_listo()
            instala.assert_called_once()
            self.assertIn("Listo: lector de PDF.", [c.args[0] for c in dicho.call_args_list])
        with mock.patch.object(documentos, "pdf_listo", return_value=False), \
                mock.patch.object(documentos, "instala", side_effect=Fallo("sin internet", "INSTALA_FALLO", 502)), \
                mock.patch("builtins.print") as dicho:
            prepara.lector_listo()                                    # no levanta nada
            self.assertIn("ALPHA abre sin leer PDF.", dicho.call_args_list[-1].args[0])

    def test_opening_alpha_gets_the_reader_whether_or_not_claude_was_already_there(self):
        for ya_estaba in (True, False):
            with mock.patch.object(prepara.nube, "paquete_listo", return_value=ya_estaba), \
                    mock.patch.object(prepara.nube, "instala", return_value={"version": "1"}), \
                    mock.patch.object(prepara, "lector_listo") as lector, mock.patch.object(prepara, "conectores_listos"), \
                    mock.patch.object(prepara.subprocess, "run"), mock.patch("builtins.print"):
                self.assertEqual(prepara.main(), 0)
                lector.assert_called_once()

    def test_the_install_asks_pip_for_the_reader_into_alphas_own_folder(self):
        casa_de_prueba(self)
        hecho = mock.Mock(returncode=0, stderr=b"")
        with mock.patch.object(documentos.subprocess, "run", return_value=hecho) as corre, \
                mock.patch.object(documentos, "pdf_listo", return_value=True):
            documentos.instala()
        orden = corre.call_args.args[0]
        self.assertEqual(orden[1:4], ["-m", "pip", "install"])
        self.assertEqual((orden[-3], orden[-2], orden[-1]), ("--target", str(documentos.lugar.PAQUETES), "pypdf>=5,<8"))
        with mock.patch.object(documentos.subprocess, "run", return_value=mock.Mock(returncode=1, stderr=b"No matching distribution")), \
                mock.patch.object(documentos, "pdf_listo", return_value=False):
            self.assertIn("No matching distribution", falla(self, "INSTALA_FALLO", documentos.instala))

    @CON_LECTOR
    def test_the_self_check_reads_a_real_pdf(self):
        casa_de_prueba(self)
        bien, dicho = comprobar.lector()
        self.assertTrue(bien, dicho)
        self.assertTrue(dicho.startswith("pypdf "))
        self.assertEqual(list(documentos.lugar.CAPTURAS.glob("*.pdf")), [], "no deja el PDF de prueba")
        with mock.patch.object(documentos, "pdf_listo", return_value=False):
            self.assertEqual(comprobar.lector(), (False, "No esta instalado. Abre INICIAR_ALPHA.cmd con internet: lo instala solo."))
        self.assertIn("Lector de PDF", [nombre for nombre, _ in comprobar.PASOS])


if __name__ == "__main__":
    unittest.main()
