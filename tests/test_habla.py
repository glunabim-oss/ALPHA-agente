"""Hablar por frases: que la primera suene pronto y que ninguna se pierda ni se repita."""
import threading
import unittest

from nucleo.habla import MARCAS, Hablador, SinMarcas, limpia, parte, sin_marcas


def habla(trozos, di=None, cortes=()):
    """Lo que acaba diciendo, dado el texto a trozos como llega del modelo."""
    dichas, eventos, listo = [], [], threading.Event()

    def emite(ev):
        if ev["t"] == "_dicha":                   # lo de la caja negra se prueba aparte
            return
        eventos.append(ev)
        if ev["t"] == "_voz_fin":
            listo.set()
    h = Hablador(emite, di or (lambda t: dichas.append(t) or b"wav"), lambda audio: len(eventos) + 1)
    for i, trozo in enumerate(trozos):
        h.alimenta(trozo)
        if i in cortes:
            h.corta()
    h.cierra()
    assert listo.wait(5), "la voz no llegó a terminar"
    return dichas, eventos


class FrasesTests(unittest.TestCase):
    def test_each_sentence_is_said_once_and_in_order(self):
        dichas, _ = habla(["Hola, Alb", "erto. Son las ci", "nco y diez. ¿Algo", " más?"])
        self.assertEqual(dichas, ["Hola, Alberto.", "Son las cinco y diez.", "¿Algo más?"])

    def test_the_first_sentence_does_not_wait_for_the_rest(self):
        primera = threading.Event()
        h = Hablador(lambda ev: None, lambda t: primera.set() or b"wav", lambda a: 1)
        h.alimenta("Ya está hecho, Alberto. Y además ")
        self.assertTrue(primera.wait(2), "esperó a tener la respuesta entera")
        h.cierra()

    def test_numbers_and_short_bits_are_not_cut_apart(self):
        dichas, _ = habla(["Mide 3.5 metros. Sí. Eso es lo que pone en el plano."])
        self.assertEqual(dichas, ["Mide 3.5 metros.", "Sí. Eso es lo que pone en el plano."])

    def test_a_colon_does_not_break_the_sentence(self):
        # Cortar ahí dejaba «No he podido abrirla:» sola, con entonación de final.
        dichas, _ = habla(["No he podido abrirla: eso solo funciona en Windows."])
        self.assertEqual(dichas, ["No he podido abrirla: eso solo funciona en Windows."])

    def test_text_before_a_tool_is_said_without_waiting_for_a_full_stop(self):
        dichas, _ = habla(["Voy a mirarlo", "Aquí lo tienes."], cortes=(0,))
        self.assertEqual(dichas, ["Voy a mirarlo", "Aquí lo tienes."])

    def test_what_cannot_be_spoken_is_left_out(self):
        self.assertEqual(limpia("Mira **esto** en https://ejemplo.es/a?b=1 `ya`"), "Mira esto en ya")
        dichas, _ = habla(["**Hecho.** Lo tienes en https://ejemplo.es ahora mismo."])
        self.assertEqual(dichas, ["Hecho. Lo tienes en ahora mismo."])

    def test_a_very_long_sentence_is_split_at_a_pause(self):
        larga = "uno, " * 120
        trozos = parte(larga)
        self.assertGreater(len(trozos), 1)
        self.assertTrue(all(len(t) <= 281 for t in trozos), [len(t) for t in trozos])
        self.assertEqual(" ".join(trozos).replace(" ", ""), larga.strip().replace(" ", ""))


MUESTRA = ("[relaxed] Mm… a ver. Listo, ya tienes AutoCAD abierto. Oye, mañana tienes dos cosas: la llamada "
           "a las diez… y la visita de obra a las cuatro. [chuckles] Da tiempo de sobra. Y si quieres, después "
           "hablamos un rato — hoy no tengo prisa.")


class IndicacionesTests(unittest.TestCase):
    """Lo que LIV escribe para la voz ([chuckles], [relaxed]) le llega a la voz y a nada mas."""

    def test_they_reach_the_voice_whole_and_each_one_leads_its_phrase(self):
        dichas, _ = habla([MUESTRA[i:i + 7] for i in range(0, len(MUESTRA), 7)])
        self.assertEqual(dichas, [
            "[relaxed] Mm… a ver.", "Listo, ya tienes AutoCAD abierto.",
            "Oye, mañana tienes dos cosas: la llamada a las diez… y la visita de obra a las cuatro.",
            "[chuckles] Da tiempo de sobra.", "Y si quieres, después hablamos un rato — hoy no tengo prisa."])

    def test_a_pause_in_the_middle_of_a_sentence_does_not_cut_it_in_two(self):
        # Partida ahi serian dos audios, y entre uno y otro se oye el corte.
        dichas, _ = habla(["La llamada es a las diez… y la visita, a las cuatro. No sé... quizá mañana."])
        self.assertEqual(dichas, ["La llamada es a las diez… y la visita, a las cuatro.", "No sé... quizá mañana."])
        # Si lo que sigue es otra frase, si se corta; y lo ultimo no se queda esperando.
        dichas, _ = habla(["No lo tengo claro… ", "Déjame mirarlo un momento…"])
        self.assertEqual(dichas, ["No lo tengo claro…", "Déjame mirarlo un momento…"])
        dichas, _ = habla(["Estaba pensando en eso… ", "[chuckles] Vale, lo apunto."])
        self.assertEqual(dichas, ["Estaba pensando en eso…", "[chuckles] Vale, lo apunto."])

    def test_only_the_real_ones_are_kept_other_brackets_go_as_before(self):
        self.assertEqual(limpia("**Hecho** [chuckles] ya está en https://a.b/c [nota 3] LIV"),
                         "Hecho [chuckles] ya está en nota 3 Liv")
        self.assertEqual(limpia("Pulsa [aquí](https://ejemplo.es) o [short pause] espera"),
                         "Pulsa aquí ( o [short pause] espera")

    def test_one_alone_is_not_a_phrase(self):
        dichas, _ = habla(["Da tiempo de sobra. [chuckles]"])
        self.assertEqual(dichas, ["Da tiempo de sobra."])

    def test_a_long_sentence_is_never_split_inside_one(self):
        larga = ("palabra " * 33) + "[short pause] " + ("y sigue " * 12)
        trozos = parte(larga)
        self.assertGreater(len(trozos), 1)
        self.assertEqual(sum(t.count("[short pause]") for t in trozos), 1, trozos)

    def test_without_a_voice_that_plays_them_the_window_gets_the_words_only(self):
        _, eventos = habla([MUESTRA], di=lambda t: None)
        mudas = [e["d"] for e in eventos if e["t"] == "muda"]
        self.assertEqual(mudas[0], "Mm… a ver.")
        self.assertIn("Da tiempo de sobra.", mudas)
        self.assertFalse([m for m in mudas if "[" in m], mudas)

    def test_they_come_out_of_what_is_read_and_kept(self):
        self.assertEqual(sin_marcas("Hecho. [chuckles] Da tiempo.\nOtra línea."), "Hecho. Da tiempo.\nOtra línea.")
        self.assertEqual(sin_marcas("[relaxed] Mm… a ver."), "Mm… a ver.")
        for igual in ("Sin  nada que quitar.", "La nota [1] y la [2026-12-26 10:00].", "Mira [aquí](https://ejemplo.es).",
                      "[Saltó un aviso: reunión]", "[x]", ""):
            self.assertEqual(sin_marcas(igual), igual)
        self.assertEqual(sin_marcas(None), "")

    def test_text_that_arrives_in_pieces_never_shows_half_of_one(self):
        for largo in (1, 2, 3, 5, 7, 11, 400):
            visto = SinMarcas()
            trozos = [visto.pasa(MUESTRA[i:i + largo]) for i in range(0, len(MUESTRA), largo)] + [visto.resto()]
            self.assertFalse([t for t in trozos if "[" in t or "]" in t], (largo, trozos))
            self.assertEqual("".join(trozos), sin_marcas(MUESTRA), largo)

    def test_a_bracket_that_is_not_one_comes_out_as_it_came(self):
        for texto in ("La nota [1] sigue.", "Mira [aquí](https://ejemplo.es) y ya.", "Queda [esto no es una indicación] así.",
                      "Se quedó abierto [sin cerr", "Un corchete [ suelto y otro ] también."):
            for largo in (1, 4, 9):
                visto = SinMarcas()
                junto = "".join(visto.pasa(texto[i:i + largo]) for i in range(0, len(texto), largo)) + visto.resto()
                self.assertEqual(junto, texto, largo)

    def test_the_ones_she_is_offered_are_few_and_none_makes_her_sound_sleepy(self):
        nombres = [marca for marca, _para in MARCAS]
        self.assertIn("chuckles", nombres)
        self.assertLessEqual(len(nombres), 6)
        self.assertFalse({"tired", "sleepy", "whispers", "sighs", "excited"} & set(nombres))
        for marca, para in MARCAS:                   # lo que admite ElevenLabs: hasta 30 letras y 200 de descripcion
            self.assertRegex(marca, r"^[a-z ]{2,30}$")
            self.assertLessEqual(len(para), 200)


class SinVozTests(unittest.TestCase):
    def test_without_a_voice_it_says_so_once_and_stops_trying(self):
        intentos = []
        _, eventos = habla(["Una frase larga. Otra frase larga. Y una tercera frase."],
                           di=lambda t: intentos.append(t))
        self.assertEqual(len(intentos), 1, "siguió pidiendo una voz que no hay")
        # Cada frase se le pasa a la pantalla, para que la diga con la voz del sistema.
        self.assertEqual(eventos, [{"t": "muda", "d": "Una frase larga."},
                                   {"t": "muda", "d": "Otra frase larga."},
                                   {"t": "muda", "d": "Y una tercera frase."}, {"t": "_voz_fin"}])

    def test_if_the_voice_breaks_halfway_only_the_rest_goes_to_the_system_voice(self):
        veces = []

        def di(texto):
            veces.append(texto)
            return b"wav" if len(veces) == 1 else None
        _, eventos = habla(["Primera frase larga. Segunda frase larga. Tercera frase larga."], di=di)
        self.assertEqual([(e["t"], e.get("d")) for e in eventos],
                         [("voz", None), ("muda", "Segunda frase larga."),
                          ("muda", "Tercera frase larga."), ("_voz_fin", None)])

    def test_a_voice_that_crashes_is_treated_as_no_voice(self):
        _, eventos = habla(["Una frase larga y completa."], di=lambda t: 1 / 0)
        self.assertEqual(eventos, [{"t": "muda", "d": "Una frase larga y completa."}, {"t": "_voz_fin"}])

    def test_once_hushed_nothing_more_is_said(self):
        dichas, callar = [], threading.Event()
        fin, empezo = threading.Event(), threading.Event()

        def di(texto):
            dichas.append(texto)
            empezo.set()
            callar.wait(2)
            return b"wav"
        eventos = []
        h = Hablador(lambda ev: ev["t"] != "_dicha" and (eventos.append(ev), ev["t"] == "_voz_fin" and fin.set()), di,
                     lambda a: 1)
        h.alimenta("Primera frase completa. Segunda frase completa. Tercera frase completa. ")
        self.assertTrue(empezo.wait(2))           # ya está diciendo la primera
        h.calla()
        callar.set()
        h.cierra()
        self.assertTrue(fin.wait(5))
        self.assertEqual(dichas, ["Primera frase completa."])
        self.assertEqual([e["t"] for e in eventos], ["_voz_fin"], "sonó después de callarla")


if __name__ == "__main__":
    unittest.main()
