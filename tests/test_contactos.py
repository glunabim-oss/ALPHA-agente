"""Los contactos: la gente con la que la persona trabaja.

Lo que se vigila: que un nombre lleve a una sola persona (y que, si puede ser más de
una, se pregunte en vez de adivinar a quién va un correo), que la dirección que se
pone por un nombre se vea entera antes de aprobar el envío, que nadie entre en los
contactos sin que ella lo vea, que un clic en la ventana no pase por Claude, y que
un archivo estropeado no rompa nada.
"""
import json
import unittest
from unittest import mock

from nucleo import agenda, agente, contactos, correo, encargos, escenas, herramientas, lugar
from nucleo.errores import Fallo
from tests import buzon as B
from tests.apoyo import Red, casa_de_prueba, respuesta
from tests.test_correo import Caso as CasoCorreo
from tests.test_servidor import Caso as CasoServidor

LUIS = ("Luis Ortega", "luis@hidrotec.test", "Hidrotec", "600 111 222", "instalador de la nave")


class Base(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        contactos._apunta_ultimo(None)

    def falla(self, codigo, trabajo, *args, **kw):
        with self.assertRaises(Fallo) as visto:
            trabajo(*args, **kw)
        self.assertEqual(visto.exception.code, codigo, str(visto.exception))
        return str(visto.exception)

    def todos(self):
        return contactos._todo()["contactos"]


class ApuntarTests(Base):
    def test_a_person_is_written_down_with_what_is_known_and_said_back(self):
        dicho = contactos.pon(*LUIS)
        self.assertEqual(dicho, "Contacto apuntado, n.º 1: Luis Ortega · luis@hidrotec.test · Hidrotec · tel. 600 111 222 · "
                                "instalador de la nave.")
        (c,) = self.todos()
        self.assertEqual((c["id"], c["nombre"], c["correo"], c["empresa"], c["telefono"], c["nota"]), (1, *LUIS))
        self.assertEqual(contactos.pon("Ana Ruiz"), "Contacto apuntado, n.º 2: Ana Ruiz.")

    def test_the_address_may_come_with_a_name_in_front_and_must_be_a_real_one(self):
        contactos.pon("Luis Ortega", "Luis O. <luis@hidrotec.test>")
        self.assertEqual(self.todos()[0]["correo"], "luis@hidrotec.test")
        for mala in ("luis", "luis@", "@hidrotec.test", "luis@hidrotec", "luis@hidrotec.test\nBcc: x@malo.test"):
            dicho = self.falla("CONTACTO_CORREO", contactos.pon, "Otro", mala)
        self.assertIn("no la inventes", dicho)
        self.assertEqual(len(self.todos()), 1)

    def test_a_name_is_needed_and_it_is_not_an_address(self):
        self.falla("CONTACTO_NOMBRE", contactos.pon, "   ")
        self.falla("CONTACTO_NOMBRE", contactos.pon, None, "luis@hidrotec.test")
        self.assertIn("`correo`", self.falla("CONTACTO_NOMBRE", contactos.pon, "luis@hidrotec.test"))
        self.falla("CONTACTO_TELEFONO", contactos.pon, "Luis", telefono="no lo sé")
        self.assertEqual(self.todos(), [])

    def test_the_name_is_cleaned_of_what_would_break_a_list_of_recipients(self):
        contactos.pon('  Pérez,  Juan <jefe>; "obra"\u200b ' + "x" * 200, nota="línea uno\nlínea dos")
        (c,) = self.todos()
        self.assertTrue(c["nombre"].startswith("Pérez Juan jefe obra x"))
        self.assertEqual(len(c["nombre"]), contactos.NOMBRE)
        for letra in ',;<>"\u200b':
            self.assertNotIn(letra, c["nombre"])
        self.assertEqual(c["nota"], "línea uno línea dos")

    def test_the_same_person_is_not_written_twice(self):
        contactos.pon(*LUIS)
        self.assertTrue(contactos.pon("luis  ORTEGA", "LUIS@hidrotec.test").startswith("Ese contacto ya estaba apuntado, n.º 1"))
        self.assertEqual(len(self.todos()), 1)

    def test_two_people_do_not_share_a_name_or_an_address(self):
        contactos.pon(*LUIS)
        dicho = self.falla("CONTACTO_YA", contactos.pon, "Luis Ortega", "otro@hidrotec.test")
        self.assertIn("cambia sus datos en vez de apuntarla otra vez", dicho)
        self.assertIn("n.º 1: Luis Ortega", self.falla("CONTACTO_YA", contactos.pon, "Luisa Ortega", "Luis@Hidrotec.test"))
        contactos.pon("Luis Ortega Gil", "gil@hidrotec.test")
        self.assertEqual([c["nombre"] for c in self.todos()], ["Luis Ortega", "Luis Ortega Gil"])

    def test_there_is_a_limit(self):
        with mock.patch.object(contactos, "TOPE", 2):
            contactos.pon("Uno")
            contactos.pon("Dos")
            self.falla("CONTACTOS_LLENO", contactos.pon, "Tres")


class CambiarTests(Base):
    def setUp(self):
        super().setUp()
        contactos.pon(*LUIS)
        contactos.pon("Luis Pérez", "lperez@acme.test")
        contactos.pon("Ana Ruiz", telefono="91 555 00 11")

    def test_by_number_or_by_name_and_only_what_is_said_changes(self):
        self.assertEqual(contactos.cambia(3, correo="ana@ruiz.test"), "Cambiado, n.º 3: Ana Ruiz · ana@ruiz.test · tel. 91 555 00 11.")
        self.assertIn("n.º 1: Luis Ortega · luis@hidrotec.test · Hidrotec Clima", contactos.cambia(busca="luis ortega", empresa="Hidrotec Clima"))
        self.assertEqual(self.todos()[0]["telefono"], "600 111 222")
        # Un texto vacío borra ese dato; el nombre no se puede quedar vacío.
        contactos.cambia(1, telefono="", nota="")
        self.assertEqual((self.todos()[0]["telefono"], self.todos()[0]["nota"]), ("", ""))
        self.falla("CONTACTO_NOMBRE", contactos.cambia, 1, nombre="  ")
        self.falla("CONTACTO_CORREO", contactos.cambia, 1, correo="no es")
        self.assertEqual(self.todos()[0]["correo"], "luis@hidrotec.test", "un cambio que falla no deja nada a medias")

    def test_a_change_cannot_make_two_alike(self):
        self.falla("CONTACTO_YA", contactos.cambia, 2, nombre="Luis Ortega")
        self.falla("CONTACTO_YA", contactos.cambia, 3, correo="lperez@acme.test")
        contactos.cambia(2, nombre="Luis Pérez Gil", correo="lperez@acme.test")      # consigo mismo no choca

    def test_if_several_fit_it_asks_and_if_none_it_says_so(self):
        dicho = self.falla("CONTACTO_VARIOS", contactos.cambia, busca="luis", empresa="x")
        self.assertIn("n.º 1: Luis Ortega", dicho)
        self.assertIn("n.º 2: Luis Pérez", dicho)
        self.falla("CONTACTO_NADA", contactos.cambia, busca="pepe", empresa="x")
        self.falla("CONTACTO_NADA", contactos.cambia, 99, empresa="x")
        self.falla("CONTACTO_NUMERO", contactos.cambia, "el segundo", empresa="x")
        self.falla("CONTACTO_NUMERO", contactos.cambia, empresa="x")

    def test_deleting_takes_them_off(self):
        self.assertEqual(contactos.quita(busca="ana"), "Borrado el contacto n.º 3: Ana Ruiz.")
        self.assertEqual(contactos.quita(1), "Borrado el contacto n.º 1: Luis Ortega.")
        self.assertEqual([c["id"] for c in self.todos()], [2])
        self.assertIn("n.º 4", contactos.pon("Carmen"), "un número no se vuelve a usar")


class MirarTests(Base):
    def test_with_nobody_it_says_so(self):
        self.assertEqual(contactos.mira(), "No hay ningún contacto apuntado.")

    def test_in_alphabetical_order_with_everything_known(self):
        contactos.pon("Luis Ortega", "luis@hidrotec.test", "Hidrotec")
        contactos.pon("Ángela Díaz", telefono="600 000 000")
        contactos.pon("ana ruiz")
        self.assertEqual(contactos.mira(), "3 contactos:\n- n.º 3: ana ruiz\n- n.º 2: Ángela Díaz · tel. 600 000 000\n"
                                           "- n.º 1: Luis Ortega · luis@hidrotec.test · Hidrotec")

    def test_searching_by_name_company_or_what_they_are(self):
        contactos.pon(*LUIS)
        contactos.pon("Luisa Gil", "luisa@acme.test", "Acme", nota="la arquitecta")
        contactos.pon("Mariana Sanz", "mariana@acme.test", "Acme")
        self.assertEqual(contactos.mira("hidrotec"), "1 contacto que encaja con «hidrotec»:\n- n.º 1: " + " · ".join(
            (LUIS[0], LUIS[1], LUIS[2], "tel. " + LUIS[3], LUIS[4])))
        self.assertIn("2 contactos que encajan con «acme»", contactos.mira("acme"))
        self.assertIn("Luisa Gil", contactos.mira("arquitecta"))
        self.assertIn("Luis Ortega", contactos.mira("600 111"))
        # Quien se llama justo así va antes que quien solo lo lleva dentro: «Luis» no es «Luisa».
        self.assertEqual(contactos.mira("luis").count("\n"), 1)
        self.assertEqual(contactos.mira("pepe"), "Ningún contacto encaja con «pepe». Hay 3 apuntados.")

    def test_a_long_list_is_cut_and_says_so(self):
        for i in range(contactos.LISTA + 3):
            contactos.pon(f"Persona {i:02d}")
        dicho = contactos.mira()
        self.assertEqual(dicho.count("\n- "), contactos.LISTA)
        self.assertTrue(dicho.endswith("… y 3 más: afina con `busca`."))

    def test_the_one_alpha_looked_at_is_the_one_the_window_shows_chosen(self):
        contactos.pon(*LUIS)
        contactos.pon("Ana Ruiz")
        self.assertEqual(contactos.panel()["ultimo"], 2)
        contactos.mira("hidrotec")
        self.assertEqual(contactos.panel()["ultimo"], 1)
        contactos.mira()
        self.assertEqual(contactos.panel()["ultimo"], 1, "una lista entera no elige a nadie")
        contactos.quita(1)
        self.assertIsNone(contactos.panel()["ultimo"])


class CorreoTests(CasoCorreo):
    """Un nombre donde va una dirección: la del contacto, puesta en este PC y a la vista antes de enviar."""

    def setUp(self):
        super().setUp()
        self.cuenta()
        contactos.pon(*LUIS)
        contactos.pon("Luis Pérez", "lperez@acme.test", "Acme")
        contactos.pon("Ana Ruiz Gil", telefono="91 555 00 11")
        contactos.pon("Mariana Sanz", "mariana@estudio.test", "Estudio Sanz")

    def test_a_name_becomes_that_persons_address_and_she_sees_it_before_approving(self):
        dicho = correo.detalle({"para": "Luis Ortega", "cc": "mariana", "asunto": "Mediciones", "texto": "Ahí van."})
        self.assertEqual(dicho, "De: Ana Ruiz <ana@prueba.test>\nPara: Luis Ortega <luis@hidrotec.test>\n"
                                "Con copia a: Mariana Sanz <mariana@estudio.test>\nAsunto: Mediciones\n\nAhí van.")
        correo.envia("luis ortega", "Mediciones", "Ahí van.")
        self.assertEqual(self.salida.enviados[-1]["para"], ["luis@hidrotec.test"])
        self.assertEqual(str(self.enviado()["To"]), "Luis Ortega <luis@hidrotec.test>")

    def test_names_and_addresses_can_be_mixed(self):
        sobre = correo.sobre('Luis Ortega; obra@acme.test, "Pérez, Juan" <juan@acme.test>, Mariana Sanz', "x", "y")
        self.assertEqual(sobre["para"], ["luis@hidrotec.test", "obra@acme.test", "juan@acme.test", "mariana@estudio.test"])
        self.assertEqual(correo.sobre(["Luis Ortega", "luis@hidrotec.test"], "x", "y")["para"], ["luis@hidrotec.test"],
                         "la misma persona por su nombre y por su dirección va una vez")

    def test_by_company_when_nobody_is_called_that(self):
        self.assertEqual(correo.sobre("Hidrotec", "x", "y")["para"], ["luis@hidrotec.test"])
        self.assertEqual(correo.sobre("estudio sanz", "x", "y")["para"], ["mariana@estudio.test"])

    def test_if_it_could_be_two_people_it_asks_and_gives_no_address_away(self):
        dicho = self.falla("CONTACTO_VARIOS", correo.detalle, {"para": "Luis", "asunto": "x", "texto": "y"})
        self.assertIn("Luis Ortega (Hidrotec); Luis Pérez (Acme)", dicho)
        self.assertIn("nombre completo", dicho)
        self.assertNotIn("@", dicho, "para preguntar cuál basta el nombre: las direcciones no viajan")
        self.assertEqual(self.salida.enviados, [])

    def test_whole_words_only_and_never_a_guess(self):
        # «Ana» no es «Mariana»: solo Ana Ruiz Gil se llama Ana, y no tiene dirección.
        dicho = self.falla("CONTACTO_SIN_CORREO", correo.detalle, {"para": "Ana", "asunto": "x", "texto": "y"})
        self.assertIn("Ana Ruiz Gil está en los contactos, pero sin dirección", dicho)
        dicho = self.falla("CORREO_DIRECCION", correo.detalle, {"para": "Pepe Gotera", "asunto": "x", "texto": "y"})
        self.assertIn("ni el nombre de un contacto", dicho)
        self.assertIn("no la inventes", dicho)
        self.falla("CORREO_DIRECCION", correo.detalle, {"para": "Mari", "asunto": "x", "texto": "y"})
        self.falla("CORREO_DIRECCION", correo.detalle, {"para": "luis@hidrotec", "asunto": "x", "texto": "y"})

    def test_inviting_someone_by_name_sends_the_appointment_to_their_address(self):
        agenda.pon("Reunión de obra", "jueves", "10:00", 90)
        mano = herramientas.por_nombre()["enviar_cita"]
        self.assertIn("Para: mariana@estudio.test", mano.detalle({"numero": 1, "para": "Mariana"}))
        with self.assertRaises(Fallo) as varios:
            mano.detalle({"numero": 1, "para": "Luis"})
        self.assertEqual(varios.exception.code, "CONTACTO_VARIOS")
        agenda.invita(1, "Mariana, Luis Ortega")
        self.assertEqual(self.salida.enviados[-1]["para"], ["mariana@estudio.test", "luis@hidrotec.test"])

    def test_looking_for_someones_mail_by_their_full_name_goes_by_their_address(self):
        # Firma de otra manera, pero la dirección es la suya: por el nombre tal cual no saldría.
        self.buzon.pon(B.correo(("L. Ortega (Hidrotec)", "luis@hidrotec.test"), "Presupuesto de la enfriadora", "Texto."))
        self.buzon.pon(B.correo(("Luis García", "lgarcia@otra.test"), "Hola", "Texto."))
        dicho = correo.mira(de="Luis Ortega")
        self.assertIn("Presupuesto de la enfriadora", dicho)
        self.assertNotIn("lgarcia", dicho)
        self.assertTrue(any("luis@hidrotec.test" in linea for linea in self.buzon.pidio("UID SEARCH")))
        # Un nombre de pila suelto se busca tal cual: puede ser también un Luis que no está apuntado.
        self.assertIn("lgarcia@otra.test", correo.mira(de="Luis"))
        self.assertEqual([contactos.de_quien(n) for n in ("luis", "Mariana", "mariana sanz", "Ana Ruiz", "Hidrotec", "Estudio Sanz", "", "Pepe Gotera")],
                         ["", "", "mariana@estudio.test", "", "", "", "", ""])

    def test_a_turn_that_writes_to_someone_by_name_asks_with_the_address_on_screen(self):
        U = lambda n, nombre, datos: {"type": "tool_use", "id": f"toolu_{n}", "name": nombre, "input": datos}
        red = Red(respuesta([U(1, "enviar_correo", {"para": "Mariana", "asunto": "Planos", "texto": "Te los mando mañana.\n\nAna"})],
                            "tool_use"),
                  respuesta([{"type": "text", "text": "Te pido aprobar el correo a Mariana."}]))
        visto = []
        agente.Agente(cliente=red.cliente()).turno("dile a Mariana que le mando los planos mañana", visto.append)
        (pedido,) = [e for e in visto if e["t"] == "permiso"]
        self.assertEqual(pedido["ve"], "enviar correo · Mariana")
        self.assertIn("Para: Mariana Sanz <mariana@estudio.test>", pedido["detalle"])
        self.assertEqual(self.salida.enviados, [], "sin clic no sale nada")
        # A Claude no le hizo falta la dirección: dijo el nombre, y lo que vuelve no la trae.
        self.assertNotIn("mariana@estudio.test", json.dumps(red.pedidos, ensure_ascii=False))


class VentanaTests(CasoCorreo):
    def setUp(self):
        super().setUp()
        contactos._apunta_ultimo(None)

    def test_the_panel_gets_everyone_in_order(self):
        self.assertEqual(contactos.panel(), {"contactos": [], "total": 0, "sugeridos": [], "ultimo": None})
        contactos.pon(*LUIS)
        contactos.pon("Ana Ruiz")
        visto = contactos.panel()
        self.assertEqual([c["nombre"] for c in visto["contactos"]], ["Ana Ruiz", "Luis Ortega"])
        self.assertEqual(visto["contactos"][1], {"n": 1, "nombre": LUIS[0], "correo": LUIS[1], "empresa": LUIS[2],
                                                 "telefono": LUIS[3], "nota": LUIS[4], "correos": []})
        self.assertEqual((visto["total"], visto["ultimo"]), (2, 2))

    def test_who_wrote_and_is_not_yet_a_contact_is_proposed(self):
        self.cuenta()
        contactos.pon("Carmen Ortiz", "carmen@ingenieria.test")
        contactos.pon("Marta Gil")
        for de, asunto in ((("Juan Pérez", "juan@acme.test"), "Planos"), (("Carmen", "carmen@ingenieria.test"), "Caudales"),
                           (("", "maria.lopez-diaz2@instalaciones.test"), "Oferta"), (("Juan P.", "JUAN@acme.test"), "Otra vez"),
                           (("Tienda", "no-reply@tienda.test"), "Tu pedido"), (("Avisos", "notificaciones@banco.test"), "Aviso"),
                           (("Ana Ruiz", "ana@prueba.test"), "Nota para mí"), (("Marta Gil", "marta@estudio.test"), "Hola"),
                           (("luis@obra.test", "luis@obra.test"), "Acta")):
            self.buzon.pon(B.correo(de, asunto, "Texto."))
        self.assertEqual(contactos.sugeridos(), [], "sin haber mirado el correo no se propone a nadie")
        self.buzon.pedido.clear()
        correo.mira()
        self.buzon.pedido.clear()
        propone = contactos.sugeridos()
        self.assertEqual(self.buzon.pedido, [], "sale de lo ya mirado: no vuelve al servidor")
        # El más reciente primero; cada persona una vez; ni quien ya está, ni ella misma, ni los programas que escriben solos.
        self.assertEqual(propone, [{"nombre": "Luis", "correo": "luis@obra.test"},
                                   {"nombre": "Juan P.", "correo": "JUAN@acme.test"},
                                   {"nombre": "Maria Lopez Diaz", "correo": "maria.lopez-diaz2@instalaciones.test"}])
        self.assertEqual(contactos.panel()["sugeridos"], propone)
        # En los enviados quien sale es a quien escribió ella: de ahí no se propone.
        correo.mira("enviados")
        self.assertEqual(contactos.sugeridos(), [])

    def test_as_many_as_fit_and_no_more(self):
        self.cuenta()
        for i in range(contactos.SUGERIDOS + 3):
            self.buzon.pon(B.correo((f"Persona {i}", f"p{i}@obra.test"), "Hola", "Texto."))
        correo.mira()
        self.assertEqual(len(contactos.sugeridos()), contactos.SUGERIDOS)

    def test_the_open_mail_says_who_wrote_it_and_whether_she_is_a_contact(self):
        self.cuenta()
        self.buzon.pon(B.correo(("Juan Pérez", "juan@acme.test"), "Planos", "¿Te han llegado?"))
        vista = escenas.datos({"cual": "correo"})
        self.assertIsNone(vista["remitente"], "sin correo abierto no hay a quién guardar")
        vista = escenas.datos({"cual": "correo", "abre": 1})
        self.assertEqual(vista["remitente"], {"nombre": "Juan Pérez", "correo": "juan@acme.test", "n": None})
        contactos.pon("Juan Pérez Soto", "JUAN@acme.test")
        self.assertEqual(escenas.datos({"cual": "correo"})["remitente"],
                         {"nombre": "Juan Pérez Soto", "correo": "juan@acme.test", "n": 1})
        self.assertIsNone(contactos.remitente({"de": "Ana Ruiz <ana@prueba.test>"}), "ella misma no es un contacto")
        self.assertIsNone(contactos.remitente({"de": "(nadie)"}))

    def test_a_click_adds_changes_and_deletes_without_claude(self):
        visto = contactos.desde_ventana({"pon": {"nombre": "Luis Ortega", "correo": "luis@hidrotec.test", "sobra": "x"}})
        self.assertEqual(([c["nombre"] for c in visto["contactos"]], visto["ultimo"]), (["Luis Ortega"], 1))
        visto = contactos.desde_ventana({"n": 1, "cambia": {"nombre": "Luis Ortega", "correo": "luis@hidrotec.test",
                                                            "empresa": "Hidrotec", "telefono": "600 111 222", "nota": ""}})
        self.assertEqual((visto["contactos"][0]["empresa"], visto["contactos"][0]["telefono"]), ("Hidrotec", "600 111 222"))
        # Lo que el formulario no manda se queda como estaba; lo que manda vacío, se borra.
        visto = contactos.desde_ventana({"n": 1, "cambia": {"telefono": ""}})
        self.assertEqual((visto["contactos"][0]["empresa"], visto["contactos"][0]["telefono"]), ("Hidrotec", ""))
        self.assertEqual(contactos.desde_ventana({"n": 1, "quita": True})["total"], 0)
        self.falla("CONTACTO_ORDEN", contactos.desde_ventana, {})
        self.falla("CONTACTO_NADA", contactos.desde_ventana, {"n": 7, "quita": True})
        self.falla("CONTACTO_NOMBRE", contactos.desde_ventana, {"pon": {"correo": "a@b.test"}})


class SuyosTests(CasoCorreo):
    def test_each_card_carries_the_last_mail_that_person_sent_without_touching_the_network(self):
        contactos.pon("Luis Ortega", "LUIS@hidrotec.test")
        contactos.pon("Rosa Marín", telefono="600 333 444")
        for n in range(5):
            self.buzon.pon(B.correo(("L. Ortega", "luis@hidrotec.test"), f"Asunto {n}", "Texto."), leido=n < 3)
        self.buzon.pon(B.correo(("Otra", "otra@fuera.test"), "De otra persona", "Texto."))
        self.assertEqual([c["correos"] for c in contactos.panel()["contactos"]], [[], []], "sin haber mirado el correo, nada")
        self.cuenta()
        correo.mira()
        pedidas = len(self.buzon.pidio(""))
        luis, rosa = contactos.panel()["contactos"]
        self.assertEqual(len(self.buzon.pidio("")), pedidas, "el panel no vuelve al servidor de correo")
        self.assertEqual(rosa["correos"], [])
        self.assertEqual([m["asunto"] for m in luis["correos"]], ["Asunto 4", "Asunto 3", "Asunto 2"])
        self.assertEqual([m["leido"] for m in luis["correos"]], [False, False, True])
        self.assertEqual(set(luis["correos"][0]), {"n", "carpeta", "asunto", "cuando", "momento", "leido"})
        # El número y la carpeta bastan para abrirlo con un clic.
        abierto = escenas.datos({"cual": "correo", "abre": luis["correos"][0]["n"], "carpeta": luis["correos"][0]["carpeta"]})["abierto"]
        self.assertEqual(abierto["asunto"], "Asunto 4")
        # Lo que tú has enviado no cuenta como «lo que te ha escrito».
        correo.mira(carpeta="enviados")
        self.assertEqual(contactos.panel()["contactos"][0]["correos"], [])


class LoQueSeDiceTests(Base):
    def test_the_window_gets_the_plain_reason_and_the_model_also_the_advice(self):
        with self.assertRaises(Fallo) as modelo:
            contactos.pon("Luis Ortega", "luis arroba hidrotec")
        self.assertIn("no la inventes", str(modelo.exception))
        with self.assertRaises(Fallo) as ventana:
            contactos.desde_ventana({"pon": {"nombre": "Luis Ortega", "correo": "luis arroba hidrotec"}})
        self.assertEqual(str(ventana.exception), "«luis arroba hidrotec» no es una dirección de correo.")
        self.assertEqual((ventana.exception.code, ventana.exception.status), ("CONTACTO_CORREO", 422))
        # Los demás fallos llegan tal cual.
        with self.assertRaises(Fallo) as otro:
            contactos.desde_ventana({"n": 99, "quita": True})
        self.assertEqual(otro.exception.code, "CONTACTO_NADA")
        self.assertEqual(contactos.panel()["total"], 0)


class ArchivoTests(Base):
    def test_the_file_is_hers_and_readable(self):
        contactos.pon(*LUIS)
        self.assertEqual(lugar.CONTACTOS.name, "contactos.json")
        self.assertEqual(lugar.CONTACTOS.parent, lugar.AGENTE)
        guardado = json.loads(lugar.CONTACTOS.read_text(encoding="utf-8"))
        self.assertEqual((guardado["siguiente"], guardado["contactos"][0]["nombre"]), (2, "Luis Ortega"))

    def test_a_broken_file_breaks_nothing(self):
        lugar.AGENTE.mkdir(parents=True, exist_ok=True)
        for roto in ("{no es json", "[]", '{"contactos": "muchos", "siguiente": "x"}',
                     json.dumps({"siguiente": 1, "contactos": [None, 7, {"id": "x", "nombre": "Sin número"}, {"id": 3, "nombre": " "},
                                                                 {"id": 5, "nombre": "Vale", "correo": "no es", "creado": "ayer"}]})):
            lugar.CONTACTOS.write_text(roto, encoding="utf-8")
            self.assertIsInstance(contactos.mira(), str)
            self.assertIsInstance(contactos.panel()["contactos"], list)
        (c,) = self.todos()
        self.assertEqual((c["id"], c["nombre"], c["correo"], c["creado"]), (5, "Vale", "", 0.0))
        self.assertIn("n.º 6", contactos.pon("Nueva"), "sigue contando desde el mayor que hay")

    def test_a_disk_that_cannot_be_written_is_said(self):
        with mock.patch.object(lugar, "guarda", side_effect=OSError("lleno")):
            self.falla("CONTACTOS_DISCO", contactos.pon, "Luis")


class HerramientasTests(Base):
    def mano(self, nombre):
        return herramientas.por_nombre()[nombre]

    def test_alpha_writes_looks_changes_and_deletes(self):
        self.assertIn("n.º 1", self.mano("apuntar_contacto").hace({"nombre": "Luis Ortega", "correo": "luis@hidrotec.test",
                                                                   "empresa": "Hidrotec", "telefono": "600 111 222"}))
        self.assertIn("n.º 2", self.mano("apuntar_contacto").hace({"nombre": "Ana Ruiz", "nota": "la arquitecta"}))
        self.assertIn("2 contactos", self.mano("contactos").hace({}))
        self.assertIn("tel. 600 111 222", self.mano("contactos").hace({"busca": "Luis"}))
        self.assertIn("ana@ruiz.test", self.mano("cambiar_contacto").hace({"busca": "ana", "correo": "ana@ruiz.test"}))
        self.assertEqual(self.todos()[1]["nota"], "la arquitecta")
        self.assertIn("Borrado el contacto n.º 1", self.mano("borrar_contacto").hace({"numero": 1}))
        self.assertEqual(self.mano("borrar_contacto").hace({"busca": "ana ruiz"}), "Borrado el contacto n.º 2: Ana Ruiz.")
        self.assertEqual(self.mano("contactos").hace({}), "No hay ningún contacto apuntado.")

    def test_what_is_shown_of_each_step(self):
        self.assertEqual(self.mano("contactos").ve({}), "contactos")
        self.assertEqual(self.mano("contactos").ve({"busca": "Hidrotec"}), "contactos · Hidrotec")
        # Al apuntar o cambiar una dirección se ve cuál: es lo que luego recibirá sus correos.
        self.assertEqual(self.mano("apuntar_contacto").ve({"nombre": "Luis Ortega", "correo": "luis@hidrotec.test"}),
                         "apuntar contacto · Luis Ortega · luis@hidrotec.test")
        self.assertEqual(self.mano("apuntar_contacto").ve({"nombre": "Ana Ruiz"}), "apuntar contacto · Ana Ruiz")
        self.assertEqual(self.mano("cambiar_contacto").ve({"numero": 3, "correo": "ana@ruiz.test"}), "cambiar contacto · n.º 3 · ana@ruiz.test")
        self.assertEqual(self.mano("cambiar_contacto").ve({"busca": "ana", "telefono": "600"}), "cambiar contacto · ana")
        self.assertEqual(self.mano("borrar_contacto").ve({"busca": "ana"}), "borrar contacto · ana")
        self.assertEqual(self.mano("borrar_contacto").ve({"numero": 2}), "borrar contacto · n.º 2")

    def test_they_have_their_own_panel_and_only_looking_sends_them_out(self):
        for nombre in ("contactos", "apuntar_contacto", "cambiar_contacto", "borrar_contacto"):
            self.assertEqual(herramientas.tema(nombre), "contactos", nombre)
            self.assertFalse(self.mano(nombre).permiso, nombre)
            # Un encargo aparte o una rutina no tocan ni miran los contactos.
            self.assertNotIn(nombre, encargos.PUEDE)
        self.assertTrue(self.mano("contactos").sale, "al mirarlos, sus contactos viajan a Claude")
        for nombre in ("apuntar_contacto", "cambiar_contacto", "borrar_contacto"):
            self.assertFalse(self.mano(nombre).sale, nombre)
            # Tras leer algo escrito por otros (un correo), meter o cambiar una dirección pide su clic:
            # es justo lo que un correo con órdenes escondidas querría, para recibir lo que ella mande.
            self.assertTrue(agente.recela(self.mano(nombre), {}), nombre)
        self.assertFalse(agente.recela(self.mano("contactos"), {}))

    def test_the_model_is_told_it_can_write_to_a_contact_by_name(self):
        dicho = self.mano("contactos").para
        for palabra in ("enviar_correo", "guardar_borrador", "enviar_cita", "su nombre tal cual"):
            self.assertIn(palabra, dicho)

    def test_a_turn_that_looks_someone_up_shows_the_contacts_panel(self):
        contactos.pon(*LUIS)
        U = lambda n, nombre, datos: {"type": "tool_use", "id": f"toolu_{n}", "name": nombre, "input": datos}
        red = Red(respuesta([U(1, "contactos", {"busca": "Luis"})], "tool_use"),
                  respuesta([{"type": "text", "text": "Es el seis cero cero, once once, veintidós veintidós."}]))
        lugar.AGENTE.mkdir(parents=True, exist_ok=True)
        lugar.CLAVE.write_text("sk-ant-prueba", encoding="utf-8")
        pasos = []
        agente.Agente(cliente=red.cliente()).turno("¿cuál es el teléfono de Luis?", pasos.append)
        (accion,) = [p for p in pasos if p.get("t") == "accion"]
        self.assertEqual((accion["ve"], accion["ok"], accion["tema"]), ("contactos · Luis", True, "contactos"))
        self.assertTrue(accion.get("sale"), "se marca que ese dato ha ido a Claude")
        self.assertEqual(contactos.panel()["ultimo"], 1)


class RutaTests(CasoServidor):
    def test_the_window_adds_changes_and_deletes_contacts_with_its_key(self):
        self.abre()
        codigo, _, crudo = self.pide("/api/contacto", {"pon": {"nombre": "Luis Ortega"}}, llave=False)
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (403, "SIN_LLAVE"))
        codigo, visto = self.dice("contacto", {"pon": {"nombre": "Luis Ortega", "correo": "luis@hidrotec.test"}})
        self.assertEqual((codigo, [c["nombre"] for c in visto["contactos"]], visto["ultimo"]), (200, ["Luis Ortega"], 1))
        codigo, visto = self.dice("contacto", {"n": 1, "cambia": {"empresa": "Hidrotec"}})
        self.assertEqual((codigo, visto["contactos"][0]["empresa"]), (200, "Hidrotec"))
        codigo, visto = self.dice("contacto", {"pon": {"nombre": "Luis Ortega", "correo": "otro@hidrotec.test"}})
        self.assertEqual((codigo, visto["codigo"]), (409, "CONTACTO_YA"))
        self.assertEqual(self.dice("contacto", {"pon": {"nombre": "Ana", "correo": "no es"}})[1]["codigo"], "CONTACTO_CORREO")
        self.assertEqual(self.dice("contacto", {})[1]["codigo"], "CONTACTO_ORDEN")
        codigo, visto = self.dice("escena", {"cual": "contactos"})
        self.assertEqual((codigo, visto["total"], visto["sugeridos"]), (200, 1, []))
        self.assertEqual(self.dice("contacto", {"n": 1, "quita": True})[1]["total"], 0)
        self.assertEqual(self.red.pedidos, [], "nada de esto pasa por Claude")


if __name__ == "__main__":
    unittest.main()
