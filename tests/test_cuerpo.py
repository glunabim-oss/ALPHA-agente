"""LIV de cuerpo entero: que su modelo sea uno que sabe pintar y mover, y que nadie pida un archivo que no está."""
import contextlib
import io
import json
import re
import shutil
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from nucleo import servidor
from taller import trae_modelo

RAIZ = Path(__file__).resolve().parents[1]
UI = RAIZ / "ui"
CUERPO = (UI / "cuerpo.js").read_text(encoding="utf-8")


def tabla(nombre: str) -> dict:
    """Una de las tablas de archivos de ui/cuerpo.js (IMAGENES, VISTAS): {nombre: ruta}."""
    cuerpo = re.search(r"const %s = \{(.*?)\};" % nombre, CUERPO, re.S).group(1)
    return dict(re.findall(r"(\w+): '(/[\w.-]+)'", cuerpo))


def cambia_glb(ruta: Path, cambio) -> None:
    """Rehace un .glb con lo que dice de sí mismo cambiado: `cambio` recibe el diccionario y lo toca."""
    crudo = ruta.read_bytes()
    largo = struct.unpack_from("<I", crudo, 12)[0]
    dicho = json.loads(crudo[20:20 + largo])
    cambio(dicho)
    texto = json.dumps(dicho).encode("utf-8")
    texto += b" " * (-len(texto) % 4)
    resto = crudo[20 + largo:]
    ruta.write_bytes(b"glTF" + struct.pack("<IIII", 2, 20 + len(texto) + len(resto), len(texto), 0x4E4F534A) + texto + resto)


class ArchivosTests(unittest.TestCase):
    IMAGENES, VISTAS = tabla("IMAGENES"), tabla("VISTAS")

    def test_everything_the_body_asks_for_is_served_and_nothing_of_hers_is_left_over(self):
        pedidos = set(re.findall(r"'(/[\w.-]+\.\w+)'", CUERPO))
        self.assertLessEqual(set(self.IMAGENES.values()) | set(self.VISTAS.values()) | {"/liv.glb"}, pedidos)
        self.assertGreaterEqual(len(pedidos), 16, pedidos)
        for ruta in pedidos:
            self.assertIn(ruta, servidor.ARCHIVOS, ruta + " se pide y no se sirve")
        suyos = {ruta for ruta in servidor.ARCHIVOS if ruta.startswith("/liv-") or ruta == "/liv.glb"}
        self.assertEqual(suyos, pedidos, "se sirve algo del modelo que nadie pide")
        # Los que trae el taller son esos mismos: ni uno se queda sin renovar al cambiar de modelo.
        self.assertEqual({"/" + nombre for nombre in trae_modelo.SUYOS}, suyos)
        # Y en ui/ no queda ninguno de un modelo de antes.
        self.assertEqual({p.name for p in UI.glob("liv-*")} | {"liv.glb"}, set(trae_modelo.SUYOS))

    def test_each_image_is_served_as_what_it_is(self):
        firmas = {"image/jpeg": b"\xff\xd8\xff", "image/png": b"\x89PNG\r\n\x1a\n", "model/gltf-binary": b"glTF"}
        for nombre in trae_modelo.SUYOS:
            _, tipo = servidor.ARCHIVOS["/" + nombre]
            if tipo in firmas:
                self.assertTrue((UI / nombre).read_bytes().startswith(firmas[tipo]), nombre)

    def test_every_material_of_the_model_has_its_image(self):
        g = trae_modelo.lee_glb(UI / "liv.glb")
        materiales = {m["name"] for m in g["materials"]}
        self.assertIn("cuello", materiales)
        # Uno sin imagen no se pinta (cuerpo.js lo esconde): sería un trozo de ella que falta, sin ningún error.
        self.assertEqual(materiales - set(self.IMAGENES), set())
        for malla in g["meshes"]:
            for trozo in malla["primitives"]:
                self.assertIn("NORMAL", trozo["attributes"], malla.get("name"))       # la cara y los ojos se pintan con ellas
                self.assertIn("TEXCOORD_0", trozo["attributes"], malla.get("name"))

    def test_the_hair_views_are_the_same_everywhere(self):
        self.assertEqual(tuple(self.VISTAS), trae_modelo.VISTAS)
        for vista, ruta in self.VISTAS.items():
            self.assertEqual(ruta, f"/liv-pelo-{vista}.jpg")
        aspecto = json.loads((UI / "liv-aspecto.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(aspecto["pelo"]["vistas"]), sorted(self.VISTAS))
        # Los recortes son cuatro canales (de frente, de lado, de espaldas y qué pieza es): sin el cuarto,
        # todo sería melena y las láminas sueltas se verían desde cualquier lado.
        self.assertEqual((UI / "liv-pelo.png").read_bytes()[25], 6, "liv-pelo.png no lleva color y opacidad")

    def test_every_element_the_body_looks_up_is_on_the_page(self):
        ids = set(re.findall(r'\bid="([\w-]+)"', (UI / "index.html").read_text(encoding="utf-8")))
        buscados = set(re.findall(r"getElementById\('([\w-]+)'\)", CUERPO))
        self.assertGreaterEqual(buscados, {"figura", "encuadres", "nucleo"})
        self.assertEqual(buscados - ids, set())

    def test_the_whole_of_her_is_not_too_big(self):
        # Se lee del disco cada vez que se abre la ventana, y viaja en el paquete con el que se instala.
        total = sum((UI / nombre).stat().st_size for nombre in trae_modelo.SUYOS)
        self.assertLess(total, 12_000_000, f"el modelo ocupa {total / 1e6:.1f} MB")


class ModeloTests(unittest.TestCase):
    """El modelo que hay en ui/ vale, y uno que no vale no se trae."""

    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.origen, self.destino = Path(carpeta.name) / "modelo", Path(carpeta.name) / "ui"
        self.origen.mkdir()
        self.destino.mkdir()
        for nombre in trae_modelo.SUYOS:
            shutil.copyfile(UI / nombre, self.origen / nombre)

    def no_vale(self, por_que: str):
        malas = trae_modelo.pegas(self.origen)
        self.assertEqual(len(malas), 1, malas)
        self.assertIn(por_que, malas[0])
        with self.assertRaises(ValueError):
            trae_modelo.trae(self.origen, self.destino)
        self.assertEqual(list(self.destino.iterdir()), [], "no vale, y aun así ha copiado algo")

    def test_the_one_she_wears_is_good(self):
        self.assertEqual(trae_modelo.pegas(UI), [])

    def test_a_good_one_is_copied_whole(self):
        self.assertEqual(sorted(trae_modelo.trae(self.origen, self.destino)), sorted(trae_modelo.SUYOS))
        for nombre in trae_modelo.SUYOS:
            self.assertEqual((self.destino / nombre).read_bytes(), (UI / nombre).read_bytes(), nombre)

    def test_a_missing_image_stops_it(self):
        for nombre in ("liv-cuello.jpg", "liv-pelo-lado.jpg"):
            with self.subTest(nombre):
                (self.origen / nombre).unlink()
                self.no_vale("falta " + nombre)
                shutil.copyfile(UI / nombre, self.origen / nombre)

    def test_an_unknown_material_stops_it(self):
        def cambio(g):
            next(m for m in g["materials"] if m["name"] == "cuello")["name"] = "capa"
        cambia_glb(self.origen / "liv.glb", cambio)
        self.no_vale("«capa» no tiene imagen")

    def test_a_missing_bone_or_a_missing_face_shape_stops_it(self):
        def sin_codo(g):
            next(n for n in g["nodes"] if trae_modelo.sin_prefijo(n.get("name")) == "LeftForeArm")["name"] = "otro"
        cambia_glb(self.origen / "liv.glb", sin_codo)
        self.no_vale("no trae los huesos LeftForeArm")
        shutil.copyfile(UI / "liv.glb", self.origen / "liv.glb")

        def sin_mandibula(g):
            for malla in g["meshes"]:
                nombres = (malla.get("extras") or {}).get("targetNames") or []
                nombres[:] = ["otra" if n == "jawOpen" else n for n in nombres]
        cambia_glb(self.origen / "liv.glb", sin_mandibula)
        self.no_vale("no trae las formas de la cara jawOpen")

    def test_what_the_window_policy_would_block_stops_it(self):
        def con_imagen(g):
            g["images"] = [{"bufferView": 0, "mimeType": "image/png"}]
        cambia_glb(self.origen / "liv.glb", con_imagen)
        self.no_vale("lleva 1 imagenes dentro")
        shutil.copyfile(UI / "liv.glb", self.origen / "liv.glb")

        def comprimido(g):
            g["extensionsRequired"] = ["KHR_draco_mesh_compression"]
        cambia_glb(self.origen / "liv.glb", comprimido)
        self.no_vale("va comprimido")

    def test_hair_views_that_are_not_the_three_stop_it(self):
        ruta = self.origen / "liv-aspecto.json"
        aspecto = json.loads(ruta.read_text(encoding="utf-8"))
        for vistas in (["frente", "lado"], ["frente", "lado", "arriba"], "frente", None):
            with self.subTest(vistas):
                ruta.write_text(json.dumps({**aspecto, "pelo": {"vistas": vistas}}), encoding="utf-8")
                self.no_vale("habla del pelo por vistas")
        del aspecto["pelo"]                             # sin decir nada del pelo sí vale: el de una sola imagen
        ruta.write_text(json.dumps(aspecto), encoding="utf-8")
        self.assertEqual(trae_modelo.pegas(self.origen), [])

    def test_the_command_says_why_not(self):
        (self.origen / "liv-cuello.jpg").unlink()
        dicho = io.StringIO()
        with mock.patch.object(trae_modelo, "UI", self.destino), contextlib.redirect_stdout(dicho):
            self.assertEqual(trae_modelo.main([str(self.origen)]), 1)
        self.assertIn("no he copiado nada", dicho.getvalue())
        self.assertIn("falta liv-cuello.jpg", dicho.getvalue())


if __name__ == "__main__":
    unittest.main()
