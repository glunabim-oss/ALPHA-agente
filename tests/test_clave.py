"""La clave de Claude: se comprueba con Claude antes de guardarla, y siempre se puede cambiar."""
import json
import unittest
from unittest import mock

from nucleo import nube
from nucleo.errores import Fallo
from tests.apoyo import _http, casa_de_prueba
from tests.test_servidor import Caso as CasoServidor


COMPRUEBA = nube.comprueba_clave                   # la de verdad, antes de que ninguna prueba la sustituya


def preguntador(contesta):
    """Un cliente de Claude de verdad con la red sustituida: `contesta` es el código HTTP o un fallo de red."""
    vistas = []

    def hace(valor):
        import anthropic
        httpx = _http()

        def atiende(peticion):
            # El paquete manda la clave en una cabecera u otra según su versión.
            lleva = peticion.headers.get("x-api-key") or (peticion.headers.get("authorization") or "").removeprefix("Bearer ")
            vistas.append((peticion.method, peticion.url.path, lleva))
            if isinstance(contesta, Exception):
                raise contesta
            if contesta == 200:
                return httpx.Response(200, json={"data": [], "has_more": False, "first_id": None, "last_id": None})
            return httpx.Response(contesta, json={"type": "error", "error": {
                "type": "authentication_error", "message": "invalid x-api-key"}})
        return anthropic.Anthropic(api_key=valor, max_retries=0,
                                   http_client=httpx.Client(transport=httpx.MockTransport(atiende)))
    hace.vistas = vistas
    return hace


class ComprobarTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def test_it_asks_claude_with_that_key_and_spends_nothing(self):
        hace = preguntador(200)
        self.assertTrue(nube.comprueba_clave("  sk-ant-buena \n", hace))
        # Lista de modelos: pide la clave y no genera nada, así que no cuesta.
        self.assertEqual(hace.vistas, [("GET", "/v1/models", "sk-ant-buena")])

    def test_a_key_claude_rejects_is_an_error_that_says_what_to_do(self):
        with self.assertRaises(Fallo) as fallo:
            nube.comprueba_clave("sk-ant-mal-copiada", preguntador(401))
        self.assertEqual((fallo.exception.code, fallo.exception.status), ("CLAVE_MALA", 401))
        self.assertIn("Copiala entera", str(fallo.exception))
        self.assertNotIn("sk-ant-mal-copiada", str(fallo.exception), "la clave sale en el mensaje")

    def test_without_internet_it_cannot_tell_and_says_so(self):
        httpx = _http()
        self.assertFalse(nube.comprueba_clave("sk-ant-x", preguntador(httpx.ConnectError("sin red"))))
        self.assertFalse(nube.comprueba_clave("sk-ant-x", preguntador(500)))

    def test_what_is_not_a_key_never_reaches_claude(self):
        hace = preguntador(200)
        for malo, codigo in (("", "CLAVE_VACIA"), ("hola", "CLAVE_RARA")):
            with self.assertRaises(Fallo) as fallo:
                nube.comprueba_clave(malo, hace)
            self.assertEqual(fallo.exception.code, codigo)
        self.assertEqual(hace.vistas, [])


class EnElServidorTests(CasoServidor):
    def con(self, contesta):
        hace = preguntador(contesta)
        parche = mock.patch.object(nube, "comprueba_clave", lambda valor: COMPRUEBA(valor, hace))
        parche.start()
        self.addCleanup(parche.stop)

    def test_a_rejected_key_is_not_saved_and_the_old_one_stays(self):
        self.abre()
        self.con(200)
        self.pide("/api/clave", {"clave": "sk-ant-la-buena"})
        self.con(401)
        codigo, _, crudo = self.pide("/api/clave", {"clave": "sk-ant-la-mala"})
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (401, "CLAVE_MALA"))
        self.assertEqual(nube._clave(), "sk-ant-la-buena", "la clave rechazada pisó a la que funcionaba")

    def test_a_wrong_first_key_leaves_no_key_so_the_window_asks_again(self):
        self.abre()
        self.con(401)
        self.pide("/api/clave", {"clave": "sk-ant-la-mala"})
        self.assertFalse(nube.hay_clave())
        self.assertFalse(json.loads(self.pide("/api/estado")[2])["clave"])

    def test_a_good_key_is_saved_and_said_to_be_checked(self):
        self.abre()
        self.con(200)
        codigo, _, crudo = self.pide("/api/clave", {"clave": "sk-ant-la-buena"})
        dicho = json.loads(crudo)
        self.assertEqual((codigo, dicho["clave"], dicho["clave_comprobada"]), (200, True, True))
        self.assertNotIn(b"la-buena", crudo)

    def test_without_internet_the_key_is_kept_and_marked_as_unchecked(self):
        self.abre()
        self.con(_http().ConnectError("sin red"))
        dicho = json.loads(self.pide("/api/clave", {"clave": "sk-ant-sin-red"})[2])
        self.assertEqual((dicho["clave"], dicho["clave_comprobada"]), (True, False))
        self.assertEqual(nube._clave(), "sk-ant-sin-red")


if __name__ == "__main__":
    unittest.main()
