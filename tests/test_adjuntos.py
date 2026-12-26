"""Lo que un correo trae y lo que lleva: imágenes, adjuntos y la firma.

Contra el mismo servidor de correo de mentira que `test_correo`. Lo que se vigila:
que una imagen se reconoce por sus bytes y no por lo que diga quien la manda, que
ninguna imagen se va a buscar a internet, que guardar o abrir un adjunto solo pasa
con un clic de la persona y nunca con algo que pueda ejecutar cosas, que lo que ella
adjunta va en el correo que aprueba y solo en ese, y que la imagen de su firma no
cambia ni una letra de lo que el correo dice.
"""
import email
import email.policy
import re
import struct
from email.message import EmailMessage
from pathlib import Path
from unittest import mock

from nucleo import agenda, agente, correo, lugar, pc
from tests import buzon as B
from tests.apoyo import GIF_PUNTO, Red, gif, jpeg, png, respuesta
from tests.test_correo import JUAN, Caso

ENTRADA = "Bandeja de entrada"


def con_fotos() -> bytes:
    """Un correo como los de verdad: una captura pegada en el texto, el punto que avisa de que se ha
    abierto, el icono de una firma, una foto adjunta, un PDF, algo que dice ser una imagen y no lo
    es, y una imagen que no dice serlo."""
    c = EmailMessage()
    c["From"], c["To"], c["Subject"] = "Juan Pérez <juan@acme.test>", "ana@prueba.test", "Fotos de la obra"
    c.set_content("Te pego la captura y te adjunto la foto.")
    c.add_alternative("<p>Te pego la captura:</p><img src='cid:captura'><img src='cid:punto'>"
                      "<img src='https://rastreo.test/abierto.gif'>", subtype="html")
    pagina = c.get_payload()[1]
    pagina.add_related(png(800, 600), maintype="image", subtype="png", cid="<captura>", filename="image001.png",
                       disposition="inline")
    pagina.add_related(GIF_PUNTO, maintype="image", subtype="gif", cid="<punto>", disposition="inline")
    pagina.add_related(png(20, 20), maintype="image", subtype="png", cid="<icono>", filename="logo.png",
                       disposition="inline")
    c.add_attachment(jpeg(1600, 1200), maintype="image", subtype="jpeg", filename="fachada norte.jpg")
    c.add_attachment(b"%PDF-1.4 plano", maintype="application", subtype="pdf", filename="plano.pdf")
    c.add_attachment(b"<html><script>alert(1)</script></html>", maintype="image", subtype="png", filename="trampa.png")
    c.add_attachment(png(300, 200), maintype="application", subtype="octet-stream", filename="sin tipo.dat")
    return c.as_bytes()


class QueImagenTests(Caso):
    def test_an_image_is_known_by_its_bytes_with_its_size(self):
        webp = lambda clase, resto: b"RIFF" + struct.pack("<I", 100) + b"WEBP" + clase + struct.pack("<I", 50) + resto  # noqa: E731
        casos = {
            "png": (png(800, 600), ("image/png", 800, 600)),
            "jpeg con una nota delante": (jpeg(1600, 1200), ("image/jpeg", 1600, 1200)),
            "gif": (gif(120, 80), ("image/gif", 120, 80)),
            "webp con pérdida": (webp(b"VP8 ", b"\x00\x00\x00\x9d\x01\x2a" + struct.pack("<HH", 640, 480)),
                                 ("image/webp", 640, 480)),
            "webp sin pérdida": (webp(b"VP8L", b"\x2f" + struct.pack("<I", 299 | (199 << 14))), ("image/webp", 300, 200)),
            "webp extendido": (webp(b"VP8X", b"\x10\x00\x00\x00" + (1023).to_bytes(3, "little") + (767).to_bytes(3, "little")),
                               ("image/webp", 1024, 768)),
            "bmp": (b"BM" + bytes(12) + struct.pack("<I", 40) + struct.pack("<ii", 320, -240) + bytes(20),
                    ("image/bmp", 320, 240)),
        }
        for nombre, (datos, esperado) in casos.items():
            self.assertEqual(correo._que_imagen(datos), esperado, nombre)

    def test_what_is_not_one_of_those_images_is_nothing(self):
        for nombre, datos in {"vacío": b"", "una página": b"<html><img src=x>", "un dibujo que puede llevar código":
                              b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>",
                              "un pdf": b"%PDF-1.7", "un programa": b"MZ\x90\x00", "un png a medias": b"\x89PNG\r\n\x1a\n\x00\x00",
                              "un gif a medias": b"GIF89a\x01", "texto que empieza por BM": b"BMW serie 3, presupuesto adjunto",
                              "un tiff": b"II*\x00" + bytes(40)}.items():
            self.assertIsNone(correo._que_imagen(datos), nombre)

    def test_an_image_that_does_not_say_its_size_is_still_an_image(self):
        self.assertEqual(correo._que_imagen(b"\xff\xd8\xff\xe0\x00\x10JFIF" + bytes(11) + b"\xff\xda\x00\x08" + bytes(40)),
                         ("image/jpeg", 0, 0))
        self.assertEqual(correo._que_imagen(b"RIFF" + bytes(4) + b"WEBPALPH" + bytes(20)), ("image/webp", 0, 0))
        self.assertEqual(correo._que_imagen(gif(0, 0)), ("image/gif", 0, 0))


class ImagenesTests(Caso):
    def setUp(self):
        super().setUp()
        self.cuenta()
        self.buzon.pon(con_fotos())

    def test_the_open_mail_lists_what_can_be_shown_and_skips_the_trinkets(self):
        dicho = correo.lee(1)
        abierto = correo.visto()["abierto"]
        self.assertEqual([(f["k"], f["nombre"], f["ancho"], f["alto"], f["adjunto"]) for f in abierto["imagenes"]],
                         [(0, "image001.png", 800, 600, 0), (1, "fachada norte.jpg", 1600, 1200, 1),
                          (2, "sin tipo.dat", 300, 200, 4)])
        self.assertEqual(abierto["mas_imagenes"], 0)
        self.assertTrue(all(re.fullmatch(r"\d+ KB", f["peso"]) for f in abierto["imagenes"]))
        # Los adjuntos, con el mismo número con que los ve el modelo; el punto y el icono no cuentan.
        self.assertEqual([(a["i"], a["nombre"], a["guarda"]) for a in abierto["adjuntos"]],
                         [(1, "fachada norte.jpg", True), (2, "plano.pdf", True), (3, "trampa.png", True),
                          (4, "sin tipo.dat", True)])
        self.assertIn("Adjuntos: 1) fachada norte.jpg (3 KB); 2) plano.pdf (1 KB); 3) trampa.png (1 KB); "
                      "4) sin tipo.dat (1 KB). Se guardan con guardar_adjunto.", dicho)
        self.assertIn("Imágenes dentro del texto: 1. Tú no las ves", dicho)
        # Al modelo no le llega ninguna imagen: solo el texto de siempre.
        self.assertNotIn("PNG", dicho)

    def test_an_image_comes_from_memory_with_the_kind_its_bytes_say(self):
        correo.lee(1)
        antes = len(self.buzon.pedido)
        self.assertEqual(correo.imagen(1, ENTRADA, 0), (png(800, 600), "image/png"))
        self.assertEqual(correo.imagen(1, ENTRADA, 1), (jpeg(1600, 1200), "image/jpeg"))
        # Dice ser un archivo cualquiera y es un PNG: se enseña como lo que es.
        self.assertEqual(correo.imagen(1, ENTRADA, "2"), (png(300, 200), "image/png"))
        self.assertEqual(len(self.buzon.pedido), antes, "no se ha vuelto al servidor de correo")
        for mala in (3, -1, 99, "x", None):
            self.falla("IMAGEN_NADA", correo.imagen, 1, ENTRADA, mala)

    def test_nothing_that_is_not_in_the_list_can_be_asked_for_as_an_image(self):
        correo.lee(1)
        # Ni el PDF ni lo que dice ser un PNG y es una página tienen número de imagen.
        self.assertEqual(len(correo.visto()["abierto"]["imagenes"]), 3)
        self.assertNotIn("trampa.png", [f["nombre"] for f in correo.visto()["abierto"]["imagenes"]])

    def test_a_mail_that_is_no_longer_the_open_one_is_fetched_again(self):
        self.buzon.pon(B.correo(JUAN, "Otro", "Sin nada."))
        correo.lee(1)
        correo.lee(2)
        self.assertEqual(correo.visto()["abierto"]["imagenes"], [])
        antes = len(self.buzon.pedido)
        self.assertEqual(correo.imagen(1, ENTRADA, 0)[1], "image/png")
        self.assertGreater(len(self.buzon.pedido), antes)
        # ...y pedir una imagen no cambia cuál es el correo que la ventana enseña.
        self.assertEqual(correo.visto()["abierto"]["n"], 2)
        self.falla("CORREO_NADA", correo.imagen, 77, ENTRADA, 0)

    def test_pictures_that_would_have_to_be_fetched_are_never_shown(self):
        self.buzon.pon(B.correo(JUAN, "Boletín", html="<p>Hola</p><img src='https://rastreo.test/abierto.gif'>"
                                                      "<img src='http://tienda.test/oferta.png' width=600>"))
        correo.lee(2)
        self.assertEqual(correo.visto()["abierto"]["imagenes"], [])
        self.assertNotIn("Imágenes", correo.lee(2))

    def test_only_so_many_are_shown_and_the_rest_are_counted(self):
        self.buzon.pon(B.correo(JUAN, "Reportaje", "Todas.", adjuntos=[(f"foto {i}.png", png(60 + i, 50)) for i in range(34)]))
        correo.lee(2)
        abierto = correo.visto()["abierto"]
        self.assertEqual((len(abierto["imagenes"]), abierto["mas_imagenes"], len(abierto["adjuntos"])), (correo.VISIBLES, 4, 34))

    def test_what_is_on_show_goes_with_the_account(self):
        correo.lee(1)
        self.assertTrue(correo._HOJA)
        correo.quita()
        self.assertEqual(correo._HOJA, {})
        self.falla("CORREO_SIN_CUENTA", correo.imagen, 1, ENTRADA, 0)


class ClicTests(Caso):
    """Guardar y abrir desde la ventana: lo pide la persona con un clic, no el modelo ni un correo."""

    def setUp(self):
        super().setUp()
        self.cuenta()
        self.buzon.pon(con_fotos())
        self.buzon.pon(B.correo(JUAN, "Programas", "Ahí van.", adjuntos=[
            ("visor.exe", b"MZ"), ("pagina.HTML", b"<script>"), ("acceso.lnk", b"L"), ("dibujo.svg", b"<svg/>"),
            ("vacio.pdf", b""), ("informe.pdf", b"%PDF-1.4 informe")]))
        self.donde = self.casa / "Documents" / "LIV" / "Adjuntos"
        self.lanzado = []
        parche = mock.patch.object(pc, "_lanza", side_effect=lambda destino, nombre: self.lanzado.append((destino, nombre)))
        parche.start()
        self.addCleanup(parche.stop)
        correo.lee(1)

    def test_a_click_saves_an_attachment_where_they_always_go_without_going_back_to_the_server(self):
        antes, tocados = len(self.buzon.pedido), []
        hecho = correo.guarda_pieza(1, ENTRADA, adjunto=2, al_tocar=lambda ruta, que: tocados.append((Path(ruta).name, que)))
        ruta = self.donde / "plano.pdf"
        self.assertEqual(hecho, {"nombre": "plano.pdf", "ruta": str(ruta), "carpeta": str(self.donde), "peso": "1 KB",
                                 "estaba": False, "abierto": False})
        self.assertEqual(ruta.read_bytes(), b"%PDF-1.4 plano")
        self.assertEqual(tocados, [("plano.pdf", "guardado")])
        self.assertEqual(len(self.buzon.pedido), antes)
        self.assertEqual(self.lanzado, [], "guardar no abre nada")

    def test_the_same_file_twice_is_one_file_and_a_different_one_never_replaces_it(self):
        correo.guarda_pieza(1, ENTRADA, adjunto=2)
        otra = correo.guarda_pieza(1, ENTRADA, adjunto="2")
        self.assertEqual((otra["nombre"], otra["estaba"]), ("plano.pdf", True))
        self.assertEqual(sorted(p.name for p in self.donde.iterdir()), ["plano.pdf"])
        (self.donde / "plano.pdf").write_bytes(b"lo que ya habia")
        tercera = correo.guarda_pieza(1, ENTRADA, adjunto=2)
        self.assertEqual((tercera["nombre"], tercera["estaba"]), ("plano-2.pdf", False))
        self.assertEqual((self.donde / "plano.pdf").read_bytes(), b"lo que ya habia")
        self.assertEqual(correo.guarda_pieza(1, ENTRADA, adjunto=2)["nombre"], "plano-2.pdf")
        # El modelo, por su lado, tampoco deja copias repetidas del mismo.
        self.assertIn(str(self.donde / "plano-2.pdf"), correo.guarda_adjunto(1, "plano"))
        self.assertEqual(sorted(p.name for p in self.donde.iterdir()), ["plano-2.pdf", "plano.pdf"])

    def test_opening_saves_it_first_and_hands_that_very_file_to_the_pc(self):
        hecho = correo.guarda_pieza(1, ENTRADA, adjunto=2, abre=True)
        self.assertTrue(hecho["abierto"])
        self.assertEqual(self.lanzado, [(str(self.donde / "plano.pdf"), "«plano.pdf»")])
        self.assertEqual((self.donde / "plano.pdf").read_bytes(), b"%PDF-1.4 plano")

    def test_what_can_run_is_neither_saved_nor_opened_and_she_is_told_so(self):
        correo.lee(2)
        abierto = correo.visto()["abierto"]
        self.assertEqual([(a["nombre"], a["guarda"]) for a in abierto["adjuntos"]],
                         [("visor.exe", False), ("pagina.HTML", False), ("acceso.lnk", False), ("dibujo.svg", False),
                          ("vacio.pdf", False), ("informe.pdf", True)])
        for i in (1, 2, 3, 4):
            dicho = self.falla("ADJUNTO_PELIGRO", correo.guarda_pieza, 2, ENTRADA, adjunto=i, abre=True)
            self.assertIn("ni se guarda ni se abre", dicho)
            self.assertIn("bájalo con tu programa de correo", dicho)
        self.falla("ADJUNTO_VACIO", correo.guarda_pieza, 2, ENTRADA, adjunto=5)
        self.assertEqual(self.lanzado, [])
        self.assertFalse(self.donde.exists(), "no se ha escrito nada")
        self.assertEqual(correo.guarda_pieza(2, ENTRADA, adjunto=6, abre=True)["nombre"], "informe.pdf")

    def test_a_picture_pasted_in_the_text_is_saved_as_the_image_it_is(self):
        hecho = correo.guarda_pieza(1, ENTRADA, foto=0)
        self.assertEqual((hecho["nombre"], (self.donde / "image001.png").read_bytes()), ("image001.png", png(800, 600)))
        # Una imagen adjunta se guarda con su nombre de adjunto, se pida por donde se pida.
        self.assertEqual(correo.guarda_pieza(1, ENTRADA, foto=2)["nombre"], "sin tipo.dat")
        self.assertEqual(correo.guarda_pieza(1, ENTRADA, foto=1)["nombre"], "fachada norte.jpg")
        # Y si su nombre dice que es otra cosa, la extensión es la de lo que es.
        c = EmailMessage()
        c["From"], c["To"], c["Subject"] = "x@acme.test", "ana@prueba.test", "Rara"
        c.set_content("Mira.")
        c.add_alternative("<img src='cid:a'><img src='cid:b'>", subtype="html")
        c.get_payload()[1].add_related(png(100, 90), maintype="image", subtype="png", cid="<a>", filename="pagina.html",
                                       disposition="inline")
        c.get_payload()[1].add_related(jpeg(500, 400), maintype="image", subtype="jpeg", cid="<b>", disposition="inline")
        numero = self.buzon.pon(c.as_bytes())
        correo.lee(numero)
        self.assertEqual([f["nombre"] for f in correo.visto()["abierto"]["imagenes"]], ["pagina.html.png", "imagen 2.jpg"])
        self.assertEqual(correo.guarda_pieza(numero, ENTRADA, foto=0)["nombre"], "pagina.html.png")
        self.assertEqual(correo.guarda_pieza(numero, ENTRADA, foto=1)["nombre"], "imagen 2.jpg")

    def test_a_number_that_is_not_there_does_nothing(self):
        for mal in ({"adjunto": 0}, {"adjunto": 5}, {"adjunto": -1}, {"adjunto": "x"}, {"adjunto": None}, {"foto": 3},
                    {"foto": -1}, {"foto": "x"}, {}):
            self.falla("ADJUNTO_NADA", correo.guarda_pieza, 1, ENTRADA, **mal)
        self.assertFalse(self.donde.exists())

    def test_the_folder_can_be_opened_even_before_anything_was_saved(self):
        self.assertEqual(correo.abre_carpeta(), {"carpeta": str(self.donde)})
        self.assertTrue(self.donde.is_dir())
        self.assertEqual(self.lanzado, [(str(self.donde), "la carpeta de los adjuntos")])

    def test_a_saved_file_is_marked_as_come_from_outside(self):
        with mock.patch.object(correo, "_de_internet") as marca:
            hecho = correo.guarda_pieza(1, ENTRADA, adjunto=2)
            correo.guarda_pieza(1, ENTRADA, adjunto=2)
        self.assertEqual([llamada.args[0] for llamada in marca.call_args_list], [Path(hecho["ruta"])] * 2)


class BandejaTests(Caso):
    """Lo que la persona adjunta en la ventana: va en el próximo correo, y solo en ese."""

    def setUp(self):
        super().setUp()
        self.cuenta()
        self.informe = self.casa / "Documents" / "informe caudales.txt"
        self.informe.write_text("Informe de caudales.\n", encoding="utf-8")

    def nombres(self):
        return [a["nombre"] for a in correo.bandeja()["archivos"]]

    def test_what_she_puts_is_listed_with_its_weight_and_a_seal_that_changes_with_it(self):
        vacia = correo.bandeja()
        self.assertEqual((vacia["archivos"], vacia["pesan"], vacia["caben"]), ([], "", "20,0 MB"))
        una = correo.adjunta("plano planta 2.pdf", b"%PDF-1.4" + bytes(3000))
        self.assertEqual(una["archivos"], [{"n": 1, "nombre": "plano planta 2.pdf", "peso": "3 KB"}])
        dos = correo.adjunta("foto.jpg", jpeg())
        self.assertEqual([(a["n"], a["nombre"]) for a in dos["archivos"]], [(1, "plano planta 2.pdf"), (2, "foto.jpg")])
        self.assertEqual(dos["pesan"], "6 KB")
        self.assertEqual(len({vacia["sello"], una["sello"], dos["sello"]}), 3)
        self.assertEqual(correo.bandeja()["sello"], dos["sello"], "sin cambios, el mismo sello")

    def test_the_same_file_is_not_put_twice_and_two_with_one_name_are_told_apart(self):
        correo.adjunta("plano.pdf", b"uno")
        correo.adjunta("plano.pdf", b"uno")
        self.assertEqual(self.nombres(), ["plano.pdf"])
        correo.adjunta("plano.pdf", b"otro distinto")
        correo.adjunta("plano.pdf", b"y otro mas")
        correo.adjunta("LEEME", b"a")
        correo.adjunta("LEEME", b"b")
        self.assertEqual(self.nombres(), ["plano.pdf", "plano-2.pdf", "plano-3.pdf", "LEEME", "LEEME-2"])

    def test_a_name_is_only_a_name(self):
        correo.adjunta("C:\\Users\\ana\\Desktop\\..\\secreto\\plano.pdf", b"x")
        correo.adjunta("../../etc/passwd", b"x")
        correo.adjunta("a\r\nBcc: ladron@malo.test.pdf", b"x")
        correo.adjunta("", b"x")
        self.assertEqual(self.nombres(), ["plano.pdf", "passwd", "a Bcc ladron@malo.test.pdf", "adjunto"])

    def test_what_does_not_fit_is_said_and_not_put(self):
        self.falla("ADJUNTO_VACIO", correo.adjunta, "nada.pdf", b"")
        correo.adjunta("grande.zip", bytes(correo.ENVIA - 10))
        dicho = self.falla("ADJUNTO_GRANDE", correo.adjunta, "otro.zip", bytes(11))
        self.assertIn("por correo caben 20,0 MB", dicho)
        self.assertEqual(self.nombres(), ["grande.zip"])
        correo.desadjunta()
        for i in range(correo.ADJUNTOS):
            correo.adjunta(f"{i}.txt", str(i).encode())
        self.falla("ADJUNTO_MUCHOS", correo.adjunta, "uno más.txt", b"x")
        self.assertEqual(len(self.nombres()), 10)

    def test_one_can_be_taken_out_or_all_of_them(self):
        correo.adjunta("a.txt", b"a")
        correo.adjunta("b.txt", b"b")
        correo.adjunta("c.txt", b"c")
        self.assertEqual([a["nombre"] for a in correo.desadjunta(2)["archivos"]], ["a.txt", "c.txt"])
        self.assertEqual(len(correo.desadjunta("x")["archivos"]), 2, "un número que no es no quita nada")
        self.assertEqual(len(correo.desadjunta(99)["archivos"]), 2)
        self.assertEqual(correo.desadjunta()["archivos"], [])
        # Los números no se repiten: el que se pone después de quitar no hereda el de otro.
        self.assertEqual(correo.adjunta("d.txt", b"d")["archivos"][0]["n"], 4)

    def test_without_an_account_nothing_can_be_put_and_the_tray_goes_with_it(self):
        correo.adjunta("a.txt", b"a")
        correo.quita()
        self.falla("CORREO_SIN_CUENTA", correo.adjunta, "a.txt", b"a")
        self.cuenta()
        self.assertEqual(correo.bandeja()["archivos"], [])

    def test_the_mail_she_approves_carries_them_after_the_ones_the_model_named(self):
        correo.adjunta("plano planta 2.pdf", b"%PDF-1.4 plano")
        correo.adjunta("notas.txt", "Caudal: 12.500 m³/h\n".encode("utf-8"))
        mostrado = correo.detalle({"para": "luis@prueba.test", "asunto": "Planos", "texto": "Ahí van.",
                                   "adjuntos": [str(self.informe)]})
        # Lo que ella puso no va en el texto de la orden: la ventana lo enseña al lado, vivo.
        self.assertIn("Adjuntos: informe caudales.txt (1 KB)\n", mostrado)
        self.assertNotIn("plano planta 2", mostrado)
        self.assertEqual(self.nombres(), ["plano planta 2.pdf", "notas.txt"], "enseñarlo no gasta la bandeja")
        dicho = correo.envia("luis@prueba.test", "Planos", "Ahí van.", adjuntos=[str(self.informe)])
        self.assertTrue(dicho.endswith("Lleva lo que ella puso en la ventana para adjuntar: plano planta 2.pdf, notas.txt."), dicho)
        adjuntos = list(self.enviado().iter_attachments())
        self.assertEqual([a.get_filename() for a in adjuntos], ["informe caudales.txt", "plano planta 2.pdf", "notas.txt"])
        self.assertEqual(adjuntos[1].get_content(), b"%PDF-1.4 plano")
        self.assertEqual(adjuntos[1].get_content_type(), "application/pdf")
        # Un texto dice en qué letras va: quien lo abra desde su correo no ve las tildes rotas.
        self.assertEqual(adjuntos[2].get_content().replace("\r\n", "\n"), "Caudal: 12.500 m³/h\n")
        self.assertEqual(adjuntos[2].get_content_charset(), "utf-8")
        self.assertEqual(self.enviado().get_body(("plain",)).get_content().replace("\r\n", "\n"), "Ahí van.\n")
        # Ya salieron: el siguiente correo no los lleva.
        self.assertEqual(correo.bandeja()["archivos"], [])
        self.assertEqual(correo.envia("luis@prueba.test", "Otro", "Sin nada."),
                         "Enviado a luis@prueba.test. Queda copia en «Enviados».")
        self.assertEqual(list(self.enviado().iter_attachments()), [])

    def test_a_draft_takes_them_too(self):
        correo.adjunta("plano.pdf", b"%PDF-1.4 plano")
        dicho = correo.borrador("luis@prueba.test", "Planos", "Ahí van.")
        self.assertIn("Lleva lo que ella puso en la ventana para adjuntar: plano.pdf.", dicho)
        guardado = email.message_from_bytes(self.buzon.carpetas["Borradores"][-1]["crudo"], policy=email.policy.default)
        self.assertEqual([a.get_filename() for a in guardado.iter_attachments()], ["plano.pdf"])
        self.assertEqual(self.salida.enviados, [])
        self.assertEqual(correo.bandeja()["archivos"], [])

    def test_a_mail_that_did_not_go_keeps_them_for_the_next_try(self):
        correo.adjunta("plano.pdf", b"%PDF-1.4 plano")
        self.falla("CORREO_DESTINO", correo.envia, "alguien@rechaza.test", "Planos", "Ahí van.")
        self.assertEqual(self.nombres(), ["plano.pdf"])
        self.falla("CORREO_DIRECCION", correo.envia, "", "Planos", "Ahí van.")
        self.assertEqual(self.nombres(), ["plano.pdf"])

    def test_together_with_the_models_they_must_still_fit(self):
        correo.adjunta("grande.zip", bytes(correo.ENVIA - 5))
        base = {"para": "luis@prueba.test", "asunto": "x", "texto": "y"}
        self.assertIn("y", correo.detalle(base))
        dicho = self.falla("ADJUNTO_GRANDE", correo.detalle, {**base, "adjuntos": [str(self.informe)]})
        self.assertIn("por correo caben 20,0 MB", dicho)
        correo.desadjunta()
        for i in range(correo.ADJUNTOS):
            correo.adjunta(f"{i}.txt", str(i).encode())
        self.falla("ADJUNTO_MUCHOS", correo.envia, **base, adjuntos=[str(self.informe)])
        self.assertEqual(self.salida.enviados, [])
        self.assertEqual(len(self.nombres()), 10)

    def test_an_invitation_goes_as_always_without_them(self):
        correo.adjunta("plano.pdf", b"%PDF-1.4 plano")
        correo.pon_firma(png(400, 120))
        cita = agenda.pon("Reunión de obra", "2031-03-12", "10:00")
        self.assertIn("luis@prueba.test", agenda.invita(re.search(r"n\.º (\d+)", cita).group(1), "luis@prueba.test"))
        llego = self.enviado()
        self.assertEqual([p.get_content_type() for p in llego.walk() if not p.is_multipart()],
                         ["text/plain", "text/calendar", "application/ics"])
        self.assertEqual(self.nombres(), ["plano.pdf"], "siguen esperando al próximo correo")

    def test_the_model_is_told_the_names_and_never_what_they_say(self):
        self.assertEqual(correo.nota_bandeja(), "")
        correo.adjunta("plano planta 2.pdf", b"SECRETO-DEL-PLANO")
        correo.adjunta("notas.txt", b"OTRO-SECRETO")
        nota = correo.nota_bandeja()
        self.assertTrue(nota.startswith(correo.NOTA_BANDEJA))
        self.assertIn("plano planta 2.pdf, notas.txt", nota)
        self.assertIn("no los pongas en `adjuntos`", nota)
        self.assertNotIn("SECRETO", nota)
        self.assertLess(len(nota), 500, "cabe entera en una nota")

    def test_a_saved_mail_travels_as_a_plain_file(self):
        correo.adjunta("hilo.eml", b"From: a@b.test\r\nSubject: x\r\n\r\nhola\r\n")
        correo.envia("luis@prueba.test", "Te reenvío el hilo", "Ahí va.")
        (adjunto,) = list(self.enviado().iter_attachments())
        self.assertEqual((adjunto.get_filename(), adjunto.get_content_type()), ("hilo.eml", "application/octet-stream"))
        self.assertEqual(adjunto.get_content(), b"From: a@b.test\r\nSubject: x\r\n\r\nhola\r\n")


class ModeloTests(Caso):
    """Lo que el modelo sabe de lo que ella adjunta: que hay y cómo se llama, y solo quien habla con ella."""

    def setUp(self):
        super().setUp()
        self.cuenta()

    def dicho_al_modelo(self, red, i):
        return red.pedidos[i]["messages"][-1]["content"][0]["text"]

    def test_it_is_told_at_the_start_of_the_turn_and_only_when_it_changes(self):
        T = lambda texto: respuesta([{"type": "text", "text": texto}])      # noqa: E731
        red = Red(T("Hola."), T("Vale."), T("Sigo."), T("Ya."), T("Bien."))
        a = agente.Agente(cliente=red.cliente(), diario=True)
        a.turno("hola", lambda _ev: None)
        self.assertNotIn("adjuntar", self.dicho_al_modelo(red, 0), "sin nada puesto no se dice nada")
        correo.adjunta("plano planta 2.pdf", b"SECRETO-DEL-PLANO")
        a.turno("escríbele a Luis", lambda _ev: None)
        dicho = self.dicho_al_modelo(red, 1)
        self.assertIn(correo.NOTA_BANDEJA + " al próximo correo: plano planta 2.pdf.", dicho)
        self.assertNotIn("SECRETO", dicho)
        a.turno("sigue", lambda _ev: None)
        self.assertNotIn("adjuntar", self.dicho_al_modelo(red, 2), "lo mismo no se repite en cada turno")
        correo.desadjunta()
        a.turno("ya no", lambda _ev: None)
        self.assertIn("[La persona ya no tiene archivos puestos para adjuntar.]", self.dicho_al_modelo(red, 3))
        # En una conversación nueva se le vuelve a contar lo que haya.
        correo.adjunta("otro.pdf", b"x")
        a.turno("uno", lambda _ev: None)
        a.nueva()
        red.respuestas.append(T("De nuevo."))
        a.turno("otra vez", lambda _ev: None)
        self.assertIn("otro.pdf", self.dicho_al_modelo(red, 5))

    def test_whoever_works_aside_is_told_nothing(self):
        red = Red(respuesta([{"type": "text", "text": "Hecho."}]))
        correo.adjunta("plano.pdf", b"x")
        agente.Agente(cliente=red.cliente()).turno("resume esto", lambda _ev: None)
        self.assertNotIn("adjuntar", self.dicho_al_modelo(red, 0))


class FirmaTests(Caso):
    """La imagen que va al pie de sus correos."""

    def setUp(self):
        super().setUp()
        self.cuenta()
        self.logo = png(640, 200)

    def partes(self, mensaje):
        return [(p.get_content_type(), p.get_content_disposition()) for p in mensaje.walk() if not p.is_multipart()]

    def test_it_is_kept_on_this_pc_for_this_account_and_can_be_seen_again(self):
        self.assertIsNone(correo.estado()["firma"])
        self.falla("FIRMA_NADA", correo.firma_imagen)
        hecho = correo.pon_firma(self.logo)
        self.assertEqual(hecho["firma"], {"ancho": 640, "alto": 200, "muestra": 320, "peso": "1 KB"})
        self.assertEqual(correo.firma_imagen(), (self.logo, "image/png"))
        self.assertEqual(lugar.FIRMA.with_name("firma.png").read_bytes(), self.logo)
        self.assertEqual(lugar.FIRMA.parent, lugar.AGENTE)
        # Otra de otra clase la sustituye, y de la anterior no queda nada.
        correo.pon_firma(gif(200, 60))
        self.assertEqual(correo.estado()["firma"]["muestra"], 200, "nunca más ancha de lo que es")
        self.assertEqual(sorted(p.name for p in lugar.AGENTE.glob("firma.*")), ["firma.gif", "firma.json"])

    def test_only_a_real_image_of_the_kinds_every_mail_program_shows(self):
        webp = b"RIFF" + struct.pack("<I", 100) + b"WEBPVP8X" + struct.pack("<I", 10) + bytes(4) + (99).to_bytes(3, "little") * 2
        for nombre, datos in {"una página": b"<html>", "un svg": b"<svg xmlns='http://www.w3.org/2000/svg'/>", "nada": b"",
                              "un webp": webp, "un pdf": b"%PDF-1.4", "un jpeg que no dice cuánto mide":
                              b"\xff\xd8\xff\xe0\x00\x10JFIF" + bytes(30)}.items():
            self.falla("FIRMA_TIPO", correo.pon_firma, datos)
            self.assertIsNone(correo.estado()["firma"], nombre)
        self.falla("FIRMA_TIPO", correo.pon_firma, png(correo.FIRMA_LADO + 1, 10))
        grande = self.logo + bytes(correo.FIRMA_PESO)
        self.assertIn("viaja en cada correo", self.falla("FIRMA_GRANDE", correo.pon_firma, grande))
        self.assertEqual(list(lugar.AGENTE.glob("firma*")), [])
        correo.quita()
        self.falla("CORREO_SIN_CUENTA", correo.pon_firma, self.logo)

    def test_how_wide_it_shows_stays_within_reason(self):
        correo.pon_firma(self.logo)
        for pedido, queda in ((160, 160), (480, 480), (5, 60), (9999, 600), ("240", 240)):
            self.assertEqual(correo.ajusta_firma(pedido)["firma"]["muestra"], queda, pedido)
        self.falla("FIRMA_ANCHO", correo.ajusta_firma, "ancha")
        correo.pon_firma(png(40, 40))
        self.assertEqual(correo.estado()["firma"]["muestra"], 40)
        self.assertEqual(correo.ajusta_firma(600)["firma"]["muestra"], 40)
        correo.quita_firma()
        self.falla("FIRMA_NADA", correo.ajusta_firma, 200)

    def test_a_mail_goes_as_plain_text_and_as_a_page_with_the_image_under_the_same_words(self):
        correo.pon_firma(self.logo)
        texto = ("Hola Luis:\n\nSon 12.500 m³/h <aprox.> & la ficha está en https://acme.test/ficha?a=1&b=2.\n"
                 "<script>alert(1)</script>\n\nUn saludo,\nAna")
        mostrado = correo.detalle({"para": "luis@prueba.test", "asunto": "Caudales", "texto": texto})
        self.assertIn("\nFirma: al pie va tu imagen de firma.\n\nHola Luis:", mostrado)
        dicho = correo.envia("luis@prueba.test", "Caudales", texto)
        self.assertTrue(dicho.endswith(" Al pie va su imagen de firma."), dicho)
        llego = self.enviado()
        self.assertEqual(self.partes(llego), [("text/plain", None), ("text/html", None), ("image/png", "inline")])
        self.assertEqual(llego.get_content_type(), "multipart/alternative")
        self.assertEqual(llego.get_payload()[1].get_content_type(), "multipart/related")
        # El texto llano, el de siempre, letra por letra.
        self.assertEqual(llego.get_body(("plain",)).get_content().replace("\r\n", "\n"), texto + "\n")
        pagina = llego.get_body(("html",)).get_content().replace("\r\n", "\n")
        imagen = llego.get_payload()[1].get_payload()[1]
        self.assertEqual(imagen.get_content(), self.logo)
        self.assertEqual(imagen.get_filename(), "firma.png")
        sena = str(imagen["Content-ID"])
        self.assertRegex(sena, r"^<[0-9.]+@prueba\.test>$", "la seña no lleva el nombre de este PC")
        self.assertIn(f'<img src="cid:{sena[1:-1]}" width="320" height="100" alt="Ana Ruiz"', pagina)
        # Lo que el texto trae va escapado: en la página no hay más etiquetas que las de LIV.
        self.assertIn("12.500 m³/h &lt;aprox.&gt; &amp; la ficha", pagina)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;<br>", pagina)
        self.assertEqual(sorted(set(re.findall(r"<(\w+)", pagina))), ["a", "body", "br", "div", "html", "img", "p"])
        self.assertEqual(re.findall(r"<a [^>]*>[^<]*</a>", pagina),
                         ['<a href="https://acme.test/ficha?a=1&amp;b=2">https://acme.test/ficha?a=1&amp;b=2</a>'])
        self.assertNotIn("http", re.sub(r'<a href="[^"]*">[^<]*</a>', "", pagina), "ninguna dirección más que la suya")
        # Dicho con las mismas palabras: quitando las etiquetas, la página es el texto.
        solo = re.sub(r"<br>\n", "\n", pagina.split("<div", 1)[1].split(">", 1)[1].split("</div>")[0])
        solo = re.sub(r"<[^>]+>", "", solo)
        self.assertEqual(solo.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&"), texto)

    def test_with_attachments_the_page_and_the_files_each_keep_their_place(self):
        correo.pon_firma(self.logo)
        correo.adjunta("plano.pdf", b"%PDF-1.4 plano")
        correo.envia("luis@prueba.test", "Planos", "Ahí van.")
        llego = self.enviado()
        self.assertEqual(llego.get_content_type(), "multipart/mixed")
        self.assertEqual(self.partes(llego), [("text/plain", None), ("text/html", None), ("image/png", "inline"),
                                              ("application/pdf", "attachment")])
        self.assertEqual([a.get_filename() for a in llego.iter_attachments()], ["plano.pdf"])
        # Quien lo recibe con LIV ve un adjunto, no dos: la imagen de la firma no cuenta como adjunto.
        self.buzon.pon(self.salida.enviados[-1]["crudo"])
        self.assertIn("Adjuntos: 1) plano.pdf", correo.lee(1))
        self.assertEqual([a["nombre"] for a in correo.visto()["abierto"]["adjuntos"]], ["plano.pdf"])
        self.assertEqual([(f["nombre"], f["adjunto"]) for f in correo.visto()["abierto"]["imagenes"]], [("firma.png", 0)])

    def test_a_draft_carries_it_and_without_it_mail_is_what_it_always_was(self):
        correo.pon_firma(jpeg(900, 300))
        correo.ajusta_firma(450)
        correo.borrador("luis@prueba.test", "Planos", "Ahí van.")
        guardado = email.message_from_bytes(self.buzon.carpetas["Borradores"][-1]["crudo"], policy=email.policy.default)
        self.assertEqual(self.partes(guardado), [("text/plain", None), ("text/html", None), ("image/jpeg", "inline")])
        self.assertIn('width="450" height="150"', guardado.get_body(("html",)).get_content())
        self.assertEqual(correo.quita_firma()["firma"], None)
        self.assertEqual(list(lugar.AGENTE.glob("firma*")), [])
        self.assertNotIn("Firma:", correo.detalle({"para": "luis@prueba.test", "asunto": "x", "texto": "y"}))
        self.assertEqual(correo.envia("luis@prueba.test", "Sin firma", "Texto."),
                         "Enviado a luis@prueba.test. Queda copia en «Enviados».")
        self.assertEqual((self.enviado().get_content_type(), self.enviado().is_multipart()), ("text/plain", False))

    def test_a_reply_stays_in_its_thread_with_the_image(self):
        self.buzon.pon(B.correo(("Carmen Ortiz", "carmen@ingenieria.test"), "Caudales", "¿Cuánto es?", senas="<c-1@ingenieria.test>"))
        correo.pon_firma(self.logo)
        correo.envia(asunto="", texto="Son 12.500.", responde_a=1)
        llego = self.enviado()
        self.assertEqual((str(llego["Subject"]), str(llego["In-Reply-To"])), ("Re: Caudales", "<c-1@ingenieria.test>"))
        self.assertEqual(self.partes(llego)[-1], ("image/png", "inline"))

    def test_it_belongs_to_the_account_it_was_set_for(self):
        correo.pon_firma(self.logo)
        # Quitar la cuenta y volver a ponerla (una contraseña cambiada) no la pierde...
        correo.quita()
        self.assertIsNone(correo.estado()["firma"])
        self.assertIsNone(correo.firma())
        self.cuenta()
        self.assertEqual(correo.estado()["firma"]["ancho"], 640)
        # ...pero otra cuenta no la hereda: se borra al ponerla.
        correo.quita()
        self.cuenta("otra@prueba.test")
        self.assertIsNone(correo.estado()["firma"])
        self.assertEqual(list(lugar.AGENTE.glob("firma*")), [])
        correo.envia("luis@prueba.test", "x", "y")
        self.assertFalse(self.enviado().is_multipart())

    def test_a_file_that_is_no_longer_that_image_is_not_sent(self):
        correo.pon_firma(self.logo)
        lugar.FIRMA.with_name("firma.png").write_bytes(b"<html>ya no soy una imagen</html>")
        self.falla("FIRMA_ROTA", correo.firma_imagen)
        self.assertNotIn("Firma:", correo.detalle({"para": "luis@prueba.test", "asunto": "x", "texto": "y"}))
        self.assertEqual(correo.envia("luis@prueba.test", "x", "y"), "Enviado a luis@prueba.test. Queda copia en «Enviados».")
        self.assertFalse(self.enviado().is_multipart())
        # Unos datos rotos tampoco tumban nada: es como no tener firma.
        lugar.FIRMA.write_text('{"de": "ana@prueba.test", "tipo": "image/x", "ancho": "mucho"}', encoding="utf-8")
        self.assertIsNone(correo.estado()["firma"])
        lugar.FIRMA.write_text("esto no es json", encoding="utf-8")
        self.assertIsNone(correo.estado()["firma"])
