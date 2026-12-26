"""Lo hablado: el diario de conversaciones que LIV guarda en este PC.

Lo que se vigila: que solo apunta quien habla con la persona; que una conversación
nueva —también tras cerrar LIV— sabe de qué se hablaba; que la búsqueda encuentra
lo de días atrás sin importar acentos ni plurales; que un diario roto no tumba nada;
y que borrarlo pide permiso.
"""
import json
import unittest
import unittest.mock
from datetime import datetime

from nucleo import agente, diario, encargos, herramientas, lugar
from nucleo.errores import Fallo
from tests.apoyo import Red, casa_de_prueba, respuesta

T = lambda texto: {"type": "text", "text": texto}                                     # noqa: E731
HOY = datetime(2026, 12, 24, 12, 0)
A = lambda dia, hora=10, minuto=0: datetime(2026, 12, dia, hora, minuto).timestamp()   # noqa: E731


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def hablado(self):
        diario.apunta("el proyecto de la planta 2 lleva conductos de chapa", "Apuntado: planta 2, conductos de chapa.", A(3, 9, 5))
        diario.apunta("¿qué caudal lleva la UTA del hospital?", "Doce mil metros cúbicos por hora.", A(15, 17, 40))
        diario.apunta("la reunión con Climatización Norte es el jueves", "Te lo recuerdo el miércoles.", A(22, 11, 30))
        diario.apunta("en la planta 2 al final quedamos en fibra, no chapa", "Entendido: planta 2 con conducto de fibra.", A(23, 16, 20))
        diario.apunta("abre las descargas", "Abiertas.", A(24, 9, 0))


class ApuntarTests(Caso):
    def test_only_who_talks_to_the_person_keeps_the_diary(self):
        red = Red(respuesta([T("Hola.")]), respuesta([T("Hola otra vez.")]))
        agente.Agente(cliente=red.cliente()).turno("hola", lambda ev: None)
        self.assertFalse(lugar.DIARIO.exists(), "un agente cualquiera (un encargo, una consulta) no apunta")
        agente.Agente(cliente=red.cliente(), diario=True).turno("hola de nuevo", lambda ev: None)
        linea = json.loads(lugar.DIARIO.read_text(encoding="utf-8"))
        self.assertEqual((linea["p"], linea["d"]), ("hola de nuevo", "Hola otra vez."))
        self.assertEqual(set(linea), {"t", "p", "d"})

    def test_how_she_said_it_is_not_part_of_what_she_said(self):
        diario.apunta("¿llego?", "Mm… a ver. [chuckles] Da tiempo   de sobra, [warmly] de verdad.")
        linea = json.loads(lugar.DIARIO.read_text(encoding="utf-8"))
        self.assertEqual((linea["p"], linea["d"]), ("¿llego?", "Mm… a ver. Da tiempo de sobra, de verdad."))

    def test_an_errand_and_a_consultation_leave_no_trace_in_it(self):
        red = Red(respuesta([{"type": "tool_use", "id": "toolu_1", "name": "pensar_a_fondo",
                              "input": {"pregunta": "Caudal para 12 kW con salto de 10 K."}}], "tool_use"),
                  respuesta([T("Unos 3.600.")]), respuesta([T("Unos 3.600 metros cúbicos por hora.")]))
        a = agente.Agente(cliente=red.cliente(), modelo="auto", diario=True)
        encargos.conecta(lambda: a)
        a.turno("¿qué caudal?", lambda ev: None)
        lineas = lugar.DIARIO.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lineas), 1)
        self.assertEqual(json.loads(lineas[0])["p"], "¿qué caudal?")

    def test_what_follows_a_permission_is_not_put_in_the_persons_mouth(self):
        red = Red(respuesta([{"type": "tool_use", "id": "toolu_1", "name": "borrar_lo_hablado", "input": {}}], "tool_use"),
                  respuesta([T("Te pido permiso para borrarlo.")]), respuesta([T("Borrado.")]))
        a = agente.Agente(cliente=red.cliente(), diario=True)
        diario.apunta("algo viejo", "Vale.", A(1))
        vistos = []
        a.turno("olvida todo lo hablado", vistos.append)
        permiso = [e for e in vistos if e["t"] == "permiso"][0]
        self.assertEqual((permiso["ve"], permiso["detalle"]),
                         ("borrar todo lo hablado", "Borrar de este PC el diario de conversaciones. No se puede deshacer."))
        self.assertEqual(len(diario._lineas()), 2, "sin el clic no se borra nada")
        a.decide(permiso["n"], True, vistos.append)
        quedan = diario._lineas()
        self.assertEqual([(e["p"], e["d"]) for e in quedan], [("", "Borrado.")], "lo de antes se fue; lo de después empieza limpio")

    def test_long_things_are_cut_and_empty_ones_skipped(self):
        diario.apunta("", "   ")
        self.assertFalse(lugar.DIARIO.exists())
        diario.apunta("a" * 5000, "b  \n  c")
        linea = diario._lineas()[0]
        self.assertEqual((len(linea["p"]), linea["d"]), (diario.LARGO, "b c"))

    def test_it_can_be_turned_off_in_the_settings(self):
        lugar.ajusta(diario=False)
        diario.apunta("hola", "Hola.")
        self.assertFalse(lugar.DIARIO.exists())
        self.assertEqual(diario.resumen(), {"turnos": 0, "desde": ""})

    def test_a_broken_line_or_a_missing_file_breaks_nothing(self):
        self.assertEqual(diario.busca("planta"), "Todavía no hay nada apuntado de conversaciones anteriores.")
        self.assertEqual(diario.rastro(), "")
        self.hablado()
        with lugar.DIARIO.open("a", encoding="utf-8") as archivo:
            archivo.write("{esto no es json\n[1, 2]\n{\"t\": \"ayer\"}\n")
        self.assertEqual(len(diario._lineas()), 5)
        self.assertIn("fibra", diario.busca("planta 2", ahora=HOY))

    def test_it_does_not_grow_without_end(self):
        gordo = "x" * 1000
        with unittest.mock.patch.object(diario, "PESO", 30_000):
            for n in range(60):
                diario.apunta(f"pregunta {n}", gordo, A(1) + n)
        quedan = diario._lineas()
        self.assertLess(lugar.DIARIO.stat().st_size, 31_500)
        self.assertEqual(quedan[-1]["p"], "pregunta 59", "lo nuevo se queda")
        self.assertGreater(int(quedan[0]["p"].split()[1]), 20, "lo que se tira es lo más viejo")

    def test_the_summary_for_the_window_counts_without_reading_it_all(self):
        self.hablado()
        self.assertEqual(diario.resumen(), {"turnos": 5, "desde": "3 de diciembre"})


class RastroTests(Caso):
    def test_a_new_conversation_knows_what_was_being_said_even_after_closing_liv(self):
        self.hablado()
        red = Red(respuesta([T("En fibra.")]))
        a = agente.Agente(cliente=red.cliente(), diario=True)        # como recién abierta: no ha oído nada
        self.assertIn("LO ÚLTIMO QUE HABLASTEIS", a.sistema)
        self.assertIn("Persona: en la planta 2 al final quedamos en fibra, no chapa", a.sistema)
        self.assertIn("LIV: Abiertas.", a.sistema)
        self.assertNotIn("planta 2 lleva conductos de chapa", a.sistema, "solo lo último: lo de antes se busca")
        self.assertIn("`lo_hablado`", a.sistema)
        a.turno("¿en qué quedamos de la planta 2?", lambda ev: None)
        self.assertIn("quedamos en fibra", red.pedidos[0]["system"][0]["text"] if isinstance(red.pedidos[0]["system"], list)
                      else red.pedidos[0]["system"])

    def test_with_nothing_said_before_nothing_is_added(self):
        a = agente.Agente(cliente=Red().cliente(), diario=True)
        self.assertNotIn("LO ÚLTIMO QUE HABLASTEIS", a.sistema)

    def test_the_instructions_do_not_change_in_the_middle_of_a_conversation(self):
        self.hablado()
        red = Red(respuesta([T("Uno.")]), respuesta([T("Dos.")]))
        a = agente.Agente(cliente=red.cliente(), diario=True)
        a.turno("primera", lambda ev: None)
        a.turno("segunda", lambda ev: None)
        self.assertEqual(red.pedidos[0]["system"], red.pedidos[1]["system"], "si cambiaran, la caché no serviría")
        self.assertEqual(len(diario._lineas()), 7)

    def test_each_thing_says_when_it_was(self):
        self.hablado()
        dicho = diario.rastro(cuantos=5, ahora=HOY)
        for cuando in ("— el 3 de diciembre a las 9:05", "— el 15 de diciembre a las 17:40", "— el martes a las 11:30",
                       "— ayer a las 16:20", "— hoy a las 9:00"):
            self.assertIn(cuando, dicho)
        diario.apunta("del año pasado", "Sí.", datetime(2025, 11, 2, 8, 0).timestamp())
        self.assertIn("el 2 de noviembre de 2025 a las 8:00", diario.rastro(cuantos=1, ahora=HOY))


class BuscarTests(Caso):
    def setUp(self):
        super().setUp()
        self.hablado()

    def test_it_finds_what_was_agreed_days_ago_oldest_first(self):
        dicho = diario.busca("proyecto planta 2", ahora=HOY)
        self.assertIn("conductos de chapa", dicho)
        self.assertIn("quedamos en fibra", dicho)
        self.assertLess(dicho.index("conductos de chapa"), dicho.index("quedamos en fibra"), "se ve qué fue lo último")
        self.assertNotIn("hospital", dicho)
        self.assertNotIn("descargas", dicho)

    def test_accents_capitals_and_plurals_do_not_matter(self):
        for pregunta in ("REUNION", "reuniones", "climatizacion norte", "Climatización"):
            self.assertIn("es el jueves", diario.busca(pregunta, ahora=HOY), pregunta)
        self.assertIn("Doce mil", diario.busca("caudales UTA", ahora=HOY))
        self.assertIn("conductos de chapa", diario.busca("conducto chapa", ahora=HOY))

    def test_a_number_is_matched_whole(self):
        diario.apunta("la planta 25 es otra obra", "Vale.", A(24, 10))
        dicho = diario.busca("planta 2", ahora=HOY)
        self.assertNotIn("planta 25", dicho)
        self.assertIn("planta 25", diario.busca("planta 25", ahora=HOY))

    def test_a_number_dictated_in_words_is_the_same_number(self):
        diario.apunta("la planta siete lleva dos climatizadores", "Apuntado.", A(24, 10))
        self.assertIn("dos climatizadores", diario.busca("planta 7", ahora=HOY))
        self.assertIn("quedamos en fibra", diario.busca("planta dos", ahora=HOY))
        self.assertNotIn("planta siete", diario.busca("planta dos", "ayer", ahora=HOY))

    def test_with_several_words_most_of_them_are_enough(self):
        dicho = diario.busca("proyecto planta 2 hospital fibra", ahora=HOY)          # cinco palabras: bastan tres
        self.assertIn("quedamos en fibra", dicho)
        self.assertIn("conductos de chapa", dicho)
        self.assertNotIn("Doce mil", dicho, "«hospital» solo no basta, y además le falta el 2")

    def test_the_question_words_are_not_what_is_searched(self):
        self.assertIn("Doce mil", diario.busca("¿qué quedamos sobre el caudal de la UTA?", ahora=HOY))
        self.assertEqual(diario._claves("¿qué te dije ayer de los conductos de la planta 2?"), ["conducto", "planta", "2"])

    def test_a_day_alone_gives_that_day_and_nothing_gives_the_last_things(self):
        ayer = diario.busca(dia="ayer", ahora=HOY)
        self.assertIn("Lo hablado ese día (1 de 1", ayer)
        self.assertIn("quedamos en fibra", ayer)
        self.assertNotIn("descargas", ayer)
        self.assertEqual(diario.busca(dia="2026-12-23", ahora=HOY), ayer)
        self.assertIn("abre las descargas", diario.busca(ahora=HOY))
        self.assertIn("planta 2 con conducto de fibra", diario.busca("planta", "ayer", ahora=HOY))
        self.assertNotIn("chapa.", diario.busca("planta", "ayer", ahora=HOY))

    def test_nothing_found_says_so_and_since_when_it_remembers(self):
        self.assertEqual(diario.busca("bomba de calor geotérmica", ahora=HOY),
                         "No encuentro nada hablado sobre «bomba calor geotermica». El diario empieza el 3 de diciembre. "
                         "Prueba con otras palabras.")
        self.assertEqual(diario.busca(dia="2026-12-10", ahora=HOY), "Ese día no hay nada apuntado. El diario empieza el 3 de diciembre.")
        with self.assertRaises(Fallo) as fallo:
            diario.busca("planta", "el martes pasado", ahora=HOY)
        self.assertEqual(fallo.exception.code, "DIARIO_DIA")

    def test_many_matches_give_the_closest_few(self):
        for n in range(20):
            diario.apunta(f"apunta otra medida de la planta {n + 30}", "Apuntada.", A(24, 10, n))
        dicho = diario.busca("medida planta", ahora=HOY)
        self.assertIn("Salió 20 veces; estas son las 6 que más se parecen", dicho)
        self.assertEqual(dicho.count("— "), 6)
        self.assertIn("planta 49", dicho, "a igualdad, lo más nuevo")

    def test_the_tool_searches_and_says_that_it_leaves_the_pc(self):
        mano = herramientas.por_nombre()["lo_hablado"]
        self.assertTrue(mano.sale)
        self.assertFalse(mano.permiso)
        self.assertIn("quedamos en fibra", mano.hace({"busca": "planta 2"}))
        self.assertEqual(mano.ve({"busca": "planta 2"}), "lo hablado · planta 2")
        self.assertEqual(mano.ve({"dia": "ayer"}), "lo hablado · ayer")
        self.assertEqual(mano.ve({}), "lo hablado · lo último")
        borrar = herramientas.por_nombre()["borrar_lo_hablado"]
        self.assertTrue(borrar.permiso)
        self.assertEqual(borrar.hace({}), "Borrado: 5 intercambios.")
        self.assertEqual(borrar.hace({}), "No había nada apuntado.")

    def test_an_errand_apart_cannot_read_or_erase_the_diary(self):
        self.assertNotIn("lo_hablado", encargos.PUEDE)
        self.assertNotIn("borrar_lo_hablado", encargos.PUEDE)


if __name__ == "__main__":
    unittest.main()
