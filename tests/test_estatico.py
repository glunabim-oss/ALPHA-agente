"""Lo que se rompe sin que nada falle: archivos que faltan, lanzadores mal escritos, la página."""
import json
import re
import unittest
from pathlib import Path

from nucleo import herramientas, servidor

RAIZ = Path(__file__).resolve().parents[1]
UI = RAIZ / "ui"


class LanzadoresTests(unittest.TestCase):
    CMD = sorted(RAIZ.glob("*.cmd")) + sorted((RAIZ / "instalar").glob("*.cmd"))
    PS1 = sorted((RAIZ / "instalar").glob("*.ps1"))

    def test_there_are_launchers(self):
        nombres = {p.name for p in self.CMD}
        self.assertLessEqual({"INICIAR_LIV.cmd", "COMPROBAR.cmd", "ACTIVAR_AUDIO.cmd",
                              "ACTIVAR_VOZ_NATURAL.cmd", "ACTIVAR_GRAFICA.cmd", "PREPARAR_VOZ.cmd",
                              "python.cmd", "plan.cmd"}, nombres)

    def test_they_are_plain_ascii_with_windows_line_endings(self):
        # cmd.exe lee con la página de códigos del PC: una tilde o un LF suelto lo rompen.
        # PowerShell 5 lee un .ps1 sin marca como ANSI: lo mismo vale para ellos.
        self.assertTrue(self.PS1)
        for ruta in self.CMD + self.PS1:
            crudo = ruta.read_bytes()
            self.assertTrue(all(b < 128 for b in crudo), ruta.name + " tiene letras fuera de ASCII")
            self.assertEqual(crudo.count(b"\r\n"), crudo.count(b"\n"), ruta.name + " tiene LF sueltos")

    def test_none_calls_a_bare_python(self):
        # «python» a secas es, en muchos Windows, el acceso a la tienda de Microsoft.
        for ruta in self.CMD:
            if ruta.name in ("python.cmd", "plan.cmd"):
                continue
            for linea in ruta.read_text(encoding="ascii").splitlines():
                if linea.strip().lower().startswith(("rem", "echo", "::")):
                    continue
                self.assertIsNone(re.search(r"(^|[\s&(])python(\.exe)?\s", linea, re.I),
                                  f"{ruta.name}: {linea.strip()}")

    def test_everything_they_name_exists(self):
        for ruta in self.CMD:
            texto = ruta.read_text(encoding="ascii")
            for citado in set(re.findall(r'(?:sentidos|instalar|nucleo)\\[\w.-]+\.(?:py|cmd|wav|ps1)', texto)):
                self.assertTrue((RAIZ / citado.replace("\\", "/")).is_file(), f"{ruta.name} nombra {citado}")
            for modulo in set(re.findall(r"-m (nucleo\.\w+)", texto)):
                self.assertTrue((RAIZ / (modulo.replace(".", "/") + ".py")).is_file(),
                                f"{ruta.name} lanza {modulo}")
            for otro in set(re.findall(r"\b([A-Z_]+\.cmd)\b", texto)):
                self.assertTrue((RAIZ / otro).is_file(), f"{ruta.name} nombra {otro}")
        self.assertTrue((RAIZ / "liv.py").is_file())

    def test_nothing_points_at_the_old_program(self):
        for ruta in self.CMD:
            texto = ruta.read_text(encoding="ascii")
            self.assertNotIn("motor\\", texto, ruta.name)
            self.assertNotIn("Equipo", texto, ruta.name)


class PaginaTests(unittest.TestCase):
    PAGINA = (UI / "index.html").read_text(encoding="utf-8")

    def test_the_policy_forbids_what_it_should(self):
        for regla in ("default-src 'self'", "frame-ancestors 'none'", "object-src 'none'",
                      "form-action 'none'", "base-uri 'none'"):
            self.assertIn(regla, servidor.NORMA)
        self.assertNotIn("unsafe", servidor.NORMA)

    def test_the_page_has_nothing_the_policy_would_block(self):
        self.assertIsNone(re.search(r"<script(?![^>]*\bsrc=)", self.PAGINA), "código dentro de la página")
        self.assertNotIn("<style", self.PAGINA)
        self.assertIsNone(re.search(r"\sstyle=", self.PAGINA), "estilos puestos a mano")
        self.assertIsNone(re.search(r"\son\w+=", self.PAGINA), "manejadores puestos a mano")
        self.assertNotIn("data:", self.PAGINA)
        self.assertIsNone(re.search(r"(src|href)=[\"']https?:", self.PAGINA), "algo traído de fuera")

    def test_everything_the_page_and_the_styles_ask_for_is_served(self):
        pedidos = set(re.findall(r'(?:src|href)="(/[^"]+)"', self.PAGINA))
        pedidos |= {"/" + r for r in re.findall(r"url\(['\"]?/?([\w.-]+)['\"]?\)",
                                               (UI / "cara.css").read_text(encoding="utf-8"))}
        pedidos |= set(re.findall(r"['\"](/[\w-]+\.(?:jpg|png|svg|js|css))['\"]",
                                  (UI / "cara.js").read_text(encoding="utf-8")))
        self.assertGreaterEqual(len(pedidos), 8, pedidos)
        for ruta in pedidos:
            self.assertIn(ruta, servidor.ARCHIVOS, ruta + " se pide y no se sirve")

    def test_the_portrait_tones_are_the_same_in_the_styles_and_in_the_code(self):
        # Los tonos del retrato se cambian en la hoja de estilos. Los de serie del código son solo
        # por si la hoja no carga: si no dicen lo mismo, el retrato cambiaría de color según el día.
        hoja = re.search(r"--retrato:([^;]+);", (UI / "cara.css").read_text(encoding="utf-8")).group(1)
        serie = re.search(r"TONOS_DE_SERIE = '([^']+)'", (UI / "cara.js").read_text(encoding="utf-8")).group(1)
        lee = lambda texto: [(c.lower(), float(k)) for c, k in re.findall(r"(#[0-9a-fA-F]{6})\s+([\d.]+)", texto)]
        self.assertGreaterEqual(len(lee(hoja)), 2)
        self.assertEqual(lee(hoja), lee(serie))
        # La ventana es clara y ella no: no se funde con el fondo por su sombra, se recorta por su
        # silueta. Sin el recorte se vería el recuadro oscuro de la foto.
        js = (UI / "cara.js").read_text(encoding="utf-8")
        self.assertIn("'/silueta.png'", js)
        self.assertIn("'destination-out'", js)
        self.assertIn("/silueta.png", servidor.ARCHIVOS)
        self.assertTrue((UI / "silueta.png").is_file())

    def test_the_tones_of_what_she_wears_are_the_same_in_the_styles_and_in_the_code(self):
        # El traje tiene sus tonos aparte de los de la piel, y pasa lo mismo que con ellos: los de serie
        # son por si la hoja no carga.
        css, js = (UI / "cara.css").read_text(encoding="utf-8"), (UI / "cara.js").read_text(encoding="utf-8")
        hoja = re.search(r"--atuendo:([^;]+);", css).group(1)
        serie = re.search(r"ATUENDO_DE_SERIE = '([^']+)'", js).group(1)
        lee = lambda texto: [(c.lower(), float(k)) for c, k in re.findall(r"(#[0-9a-fA-F]{6})\s+([\d.]+)", texto)]
        self.assertGreaterEqual(len(lee(hoja)), 2)
        self.assertEqual(lee(hoja), lee(serie))
        # Y no son los de la piel: con los mismos tonos, un hombro iluminado parecería desnudo.
        piel = re.search(r"--retrato:([^;]+);", css).group(1)
        self.assertNotEqual(lee(hoja), lee(piel))
        # La imagen que dice dónde está el traje viaja con la ventana.
        self.assertIn("/atuendo.png", servidor.ARCHIVOS)
        self.assertTrue((UI / "atuendo.png").is_file())
        self.assertIn("'/atuendo.png'", js)

    def test_the_state_of_the_whole_window_is_not_also_the_name_of_a_piece(self):
        # El puente pone en <body> como esta la ventana (activa, hablando, lee...). Hubo una fila de
        # un panel que se llamaba «activa»: mientras LIV escuchaba o hablaba, sus estilos caian
        # sobre toda la pagina (todo centrado, y cada <i> hecha un punto verde).
        puente = (UI / "puente.js").read_text(encoding="utf-8")
        estados = set(re.findall(r"document\.body\.classList\.\w+\('(\w+)'", puente))
        self.assertGreaterEqual(estados, {"activa", "hablando", "lee", "mucha", "suena"})
        hoja = re.sub(r"/\*.*?\*/", "", (UI / "cara.css").read_text(encoding="utf-8"), flags=re.S)
        for estado in estados:
            for hallado in re.finditer(r"(\S*)\.%s\b" % estado, hoja):
                self.assertIn(hallado.group(1), ("body", "body:not("), f"«.{estado}» fuera de body: {hallado.group(0)}")
        for guion in ("puente.js", "tablero.js", "cara.js", "escenas.js"):
            fuente = (UI / guion).read_text(encoding="utf-8")
            dadas = set(re.findall(r"className\s*=\s*'([\w ]+)'", fuente)) | set(re.findall(r"crea\('\w+',\s*'([\w ]+)'", fuente))
            for clase in dadas:
                self.assertEqual(set(clase.split()) & estados, set(), f"{guion} llama «{clase}» a una pieza")

    def test_the_font_travels_with_its_licence(self):
        # La letra de GELA es Segoe UI: en Windows se usa la del equipo, pedida por su nombre exacto. Donde
        # no la hay va Selawik, que tiene licencia abierta (OFL) y esta pide ir acompañada de su texto.
        hoja = (UI / "cara.css").read_text(encoding="utf-8")
        for peso, nombre in ((400, "Segoe UI"), (600, "Segoe UI Semibold"), (700, "Segoe UI Bold")):
            cara = re.search(r"@font-face\{[^}]*font-weight:%d;[^}]*\}" % peso, hoja).group(0)
            self.assertIn('local("%s")' % nombre, cara)
            self.assertIn("url(/selawik-%d.woff2)" % peso, cara)
            self.assertLess(cara.index("local("), cara.index("url("), "primero la del equipo")
            self.assertEqual((UI / ("selawik-%d.woff2" % peso)).read_bytes()[:4], b"wOF2")
        licencia = (UI / "selawik-LICENCIA.txt").read_text(encoding="utf-8")
        self.assertIn("SIL OPEN FONT LICENSE Version 1.1", licencia)
        self.assertIn("Selawik", licencia)

    def test_the_window_wears_the_brand(self):
        # La cabecera lleva el logo de GELA Engineering Lab, con su nombre para quien no ve la imagen.
        pagina = (UI / "index.html").read_text(encoding="utf-8")
        self.assertRegex(pagina, r'<div class="marca"><img src="/gela\.svg" alt="GELA Engineering Lab"[^>]*><b>LIV</b></div>')
        hoja = (UI / "cara.css").read_text(encoding="utf-8")
        self.assertIn("url(/plano.svg)", hoja)
        # Los dos colores del logo, tal cual: en el logo, en el icono y, el cian, en la hoja.
        logo = (UI / "gela.svg").read_text(encoding="utf-8")
        icono = (UI / "icono.svg").read_text(encoding="utf-8")
        for dibujo in (logo, icono):
            self.assertIn('"#002047"', dibujo)
            self.assertIn('"#03b3fe"', dibujo)
        self.assertIn("--acento-claro:#03b3fe;", hoja)
        # Un dibujo es una imagen, no una pagina: sin guiones, sin nada de fuera.
        for nombre in ("gela.svg", "icono.svg", "plano.svg"):
            dibujo = (UI / nombre).read_text(encoding="utf-8")
            self.assertTrue(dibujo.startswith("<svg "), nombre)
            for prohibido in ("<script", "href=", "http://www.w3.org/1999/xlink", "url(", "<image", "<foreignObject", "onload"):
                self.assertNotIn(prohibido, dibujo, nombre)

    def test_the_main_panel_is_only_her_and_what_is_spent(self):
        # En el panel principal solo está ella y, abajo y a un lado, en pequeño, lo gastado en Claude y en
        # ElevenLabs: ni frases de un clic, ni fichas del día o del correo, ni el gasto perdido en la cabecera.
        pagina = (UI / "index.html").read_text(encoding="utf-8")
        cabecera = pagina[pagina.index("<header>"):pagina.index("</header>")]
        self.assertNotIn('id="gasto', cabecera)
        for fuera in ("rapidas", "fichaDia", "fichaCorreo", "gastoVoz"):
            self.assertNotIn(f'id="{fuera}"', pagina)
        for dentro in ("saldos", "indClaude", "gasto", "indVoz", "vozCreditos", "vozTope", "vozBarra", "vozResto", "vozVuelve"):
            self.assertEqual(pagina.count(f'id="{dentro}"'), 1, dentro)
        # Lo gastado va fuera del escenario, justo antes de las pestañas: cuando no cabe en la esquina pasa
        # a ser una línea encima de ellas, y para eso tiene que estar ahí en la página.
        bloque = pagina[pagina.index('id="saldos"'):pagina.index('<nav class="temas"')]
        self.assertLess(pagina.index('id="cabezaCharla"'), pagina.index('id="saldos"'))
        for dentro in ("indClaude", "indVoz"):
            self.assertIn(f'id="{dentro}"', bloque)
        hoja = re.sub(r"/\*.*?\*/", "", (UI / "cara.css").read_text(encoding="utf-8"), flags=re.S)
        # Con la ventana ancha, en la esquina de abajo a la izquierda; y pequeño: ni la mitad que el saludo.
        self.assertRegex(hoja, r"\.saldos\{\s*position:fixed;left:40px;bottom:20px;")
        cifra = int(re.search(r"\.saldo \.cifra b\{font-size:(\d+)px", hoja).group(1))
        self.assertLessEqual(cifra, 18)
        # El saludo queda para cuando hay un panel a la vista; en el principal, solo ella.
        self.assertIn('body[data-escena="ella"] .saludo{display:none}', hoja)
        # Lo gastado es del panel principal: junto a un panel, o con un formulario abierto, no está.
        self.assertIn('body:not([data-escena="ella"]) .saldos{display:none}', hoja)
        self.assertIn('body:has(#hablado .llave) .saldos{display:none}', hoja)

    def test_the_tabs_are_plain_labels(self):
        # Las pestañas son rótulos: la palabra sola, sin caja ni pastilla. La que está abierta se sabe por su
        # tramo de raya, que va dentro del botón: así no se pierde cuando la fila se desliza de lado.
        hoja = re.sub(r"/\*.*?\*/", "", (UI / "cara.css").read_text(encoding="utf-8"), flags=re.S)
        boton = re.search(r"\.temas button\{([^}]*)\}", hoja).group(1)
        self.assertIn("border:0", boton)
        self.assertIn("background:none", boton)
        self.assertIn("text-transform:uppercase", boton)
        self.assertNotIn("border-radius", boton)
        marca = re.search(r"\.temas button::after\{([^}]*)\}", hoja).group(1)
        self.assertIn("top:0", marca)
        self.assertIn("transform:scaleX(0)", marca)
        self.assertIn('.temas button[aria-pressed="true"]::after{transform:scaleX(1)}', hoja)
        # Las frases a un clic de la cabeza de cada panel van igual: rótulos, no pastillas.
        frase = re.search(r"\.frases button\{([^}]*)\}", hoja).group(1)
        for trozo in ("border:0", "background:none", "text-transform:uppercase"):
            self.assertIn(trozo, frase)
        self.assertNotIn("border-radius", frase)
        # Y siguen siendo botones de verdad, uno por panel, con el suyo marcado al abrir.
        pagina = (UI / "index.html").read_text(encoding="utf-8")
        nav = pagina[pagina.index('<nav class="temas"'):pagina.index("</nav>")]
        self.assertEqual(re.findall(r'data-escena="(\w+)" aria-pressed="(\w+)"', nav),
                         [("ella", "true"), ("agenda", "false"), ("proyectos", "false"), ("reuniones", "false"),
                          ("correo", "false"), ("contactos", "false"), ("conexiones", "false"), ("archivos", "false"),
                          ("pc", "false"), ("charla", "false")])

    def test_every_served_file_exists(self):
        for ruta, (nombre, _) in servidor.ARCHIVOS.items():
            self.assertTrue((UI / nombre).is_file(), nombre)

    def test_every_element_the_scripts_look_up_is_on_the_page(self):
        ids = set(re.findall(r'\bid="([\w-]+)"', self.PAGINA))
        for guion in ("puente.js", "cara.js", "tablero.js", "escenas.js"):
            fuente = (UI / guion).read_text(encoding="utf-8")
            buscados = set(re.findall(r"\$\('([\w-]+)'\)", fuente)) | set(
                re.findall(r"getElementById\('([\w-]+)'\)", fuente))
            creados = set(re.findall(r"\.id='([\w-]+)'", fuente))
            for uno in buscados - creados:
                self.assertIn(uno, ids, f"{guion} busca #{uno} y la página no lo tiene")

    def test_every_route_the_window_calls_exists_and_the_other_way_round(self):
        fuente = (UI / "puente.js").read_text(encoding="utf-8")
        llamadas = set(re.findall(r"\b(?:dame|pide|fluye|turno)\('([\w/]+)'", fuente))
        servidas = set(re.findall(r'ruta == "(\w+)"', (RAIZ / "nucleo" / "servidor.py").read_text(encoding="utf-8")))
        self.assertGreaterEqual(len(llamadas), 10, llamadas)
        self.assertEqual(llamadas - servidas, set(), "la ventana llama a rutas que no existen")
        self.assertEqual(servidas - llamadas - {"quita_clave"}, set(), "rutas que nadie usa")

    def test_every_event_the_server_sends_is_handled_by_the_window(self):
        emitidos = set()
        for modulo in ("servidor.py", "agente.py", "habla.py"):
            emitidos |= set(re.findall(r'\{"t": "(\w+)"', (RAIZ / "nucleo" / modulo).read_text(encoding="utf-8")))
        emitidos = {e for e in emitidos if not e.startswith("_")}
        atendidos = set(re.findall(r"case '(\w+)':", (UI / "puente.js").read_text(encoding="utf-8")))
        self.assertGreaterEqual(len(emitidos), 9, emitidos)
        self.assertEqual(emitidos - atendidos, set(), "eventos que la ventana ignora")


class GraficaTests(unittest.TestCase):
    """Lo que la ventana le pide a la tarjeta gráfica (WebGL)."""
    DICHAS = json.loads((RAIZ / "tests" / "datos" / "webgl-constantes.json").read_text(encoding="utf-8"))
    WEBGL = set(" ".join(DICHAS["webgl"]).split())
    WEBGL2 = WEBGL | set(" ".join(DICHAS["webgl2"]).split())
    # Lo que no se escribe aquí: viene hecho, en un solo archivo, y no se edita a mano.
    DE_FUERA = ("three.js", "elevenlabs.js")

    @staticmethod
    def malas(fuente: str, existen: set) -> list:
        """Las constantes que un guion le pide al contexto (gl.NOMBRE) y que no existen."""
        return sorted({nombre for nombre in re.findall(r"\bgl\.([A-Z][A-Z0-9_]+)\b", fuente) if nombre not in existen})

    def test_every_webgl_constant_the_scripts_use_exists(self):
        # Una constante que no existe no da ningún error: vale undefined, y la orden que la lleva se queda
        # sin hacer. Al cambiar el nombre de ALPHA por LIV se cambiaron de paso dos de ellas
        # (UNPACK_PREMULTIPLY_ALPHA_WEBGL y ONE_MINUS_SRC_ALPHA): el retrato dejó de mezclarse bien con
        # la ventana y ninguna prueba lo dijo.
        self.assertGreater(len(self.WEBGL), 250)
        self.assertGreater(len(self.WEBGL2), len(self.WEBGL) + 200)
        # La regla caza justo aquel error...
        self.assertEqual(self.malas("gl.pixelStorei(gl.UNPACK_PREMULTIPLY_LIV_WEBGL, true); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_LIV);",
                                    self.WEBGL), ["ONE_MINUS_SRC_LIV", "UNPACK_PREMULTIPLY_LIV_WEBGL"])
        # ...y una de WebGL 2 pedida a un contexto de WebGL 1.
        self.assertEqual(self.malas("gl.bindVertexArray; gl.TEXTURE_3D", self.WEBGL), ["TEXTURE_3D"])
        self.assertEqual(self.malas("gl.TEXTURE_3D", self.WEBGL2), [])
        usadas = 0
        for ruta in sorted(UI.glob("*.js")):
            fuente = ruta.read_text(encoding="utf-8")
            pide = set(re.findall(r"getContext\(\s*['\"](webgl2?|experimental-webgl)['\"]", fuente))
            if pide and ruta.name not in self.DE_FUERA:
                # El contexto se guarda siempre en «gl»: con otro nombre, esta prueba no vería sus constantes.
                self.assertRegex(fuente, r"\bgl\s*=\s*[\w.]+\.getContext\(\s*['\"]webgl", ruta.name)
            existen = self.WEBGL2 if "webgl2" in pide else self.WEBGL
            self.assertEqual(self.malas(fuente, existen), [], f"{ruta.name} usa constantes de WebGL que no existen")
            usadas += len(re.findall(r"\bgl\.[A-Z][A-Z0-9_]+\b", fuente))
        self.assertGreaterEqual(usadas, 40, "la prueba ya no ve las constantes de la cara")

    def test_the_portrait_blends_over_the_window(self):
        # Las dos que se rompieron, por su nombre: la imagen sube con el color ya multiplicado por su
        # transparencia, y cada capa se pinta sobre la anterior (y sobre la ventana) contando con eso.
        cara = (UI / "cara.js").read_text(encoding="utf-8")
        for orden in ("gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true)", "gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA)",
                      "premultipliedAlpha:true"):
            self.assertTrue(orden in cara, "cara.js ya no dice " + orden)


class CatalogoTests(unittest.TestCase):
    def test_the_tool_list_never_changes_order(self):
        # Cambiar una palabra o el orden invalida la conversación en curso y toda la caché.
        self.assertEqual([h.nombre for h in herramientas.CATALOGO],
                         ["abrir", "equipo", "ver_pantalla", "buscar_archivos", "leer_archivo",
                          "escribir_archivo", "recordar", "olvidar", "avisar", "avisos_puestos",
                          "quitar_aviso", "ejecutar", "habilidad", "guardar_habilidad",
                          "borrar_habilidad", "cambiar_caracter", "tiempo_que_hace", "encargar",
                          "encargos", "pensar_a_fondo", "lo_hablado", "borrar_lo_hablado",
                          "rutina", "vigilar_carpeta", "rutinas", "mirar_archivo",
                          "correo", "leer_correo", "guardar_adjunto", "enviar_correo", "guardar_borrador",
                          "agenda", "apuntar_cita", "cambiar_cita", "borrar_cita", "cita_a_calendario",
                          "enviar_cita", "tareas", "apuntar_tarea", "cambiar_tarea", "borrar_tarea",
                          "contactos", "apuntar_contacto", "cambiar_contacto", "borrar_contacto",
                          "proyectos", "apuntar_proyecto", "cambiar_proyecto", "anotar_proyecto", "borrar_proyecto",
                          "reuniones", "grabar_reunion", "reunion_de_archivo", "usar_acta",
                          "programas", "usar_programa", "moverse"])
        self.assertEqual(herramientas.para_claude(herramientas.CATALOGO),
                         herramientas.para_claude(herramientas.CATALOGO))

    def test_only_what_cannot_be_undone_needs_permission(self):
        self.assertEqual([h.nombre for h in herramientas.CATALOGO if h.permiso],
                         ["ejecutar", "borrar_lo_hablado", "rutina", "enviar_correo", "enviar_cita",
                          "borrar_proyecto"])                                    # se lleva su bitácora, y no vuelve

    def test_what_leaves_the_pc_is_marked(self):
        self.assertEqual({h.nombre for h in herramientas.CATALOGO if h.sale},
                         {"ver_pantalla", "leer_archivo", "tiempo_que_hace",    # la ciudad del panel
                          "lo_hablado",                                          # lo de otro día vuelve a viajar
                          "mirar_archivo",                                       # la imagen o las páginas, tal cual
                          "correo", "leer_correo",                               # lo que hay en el buzón y lo que dice
                          "agenda",                                              # sus citas vuelven a viajar al mirarlas
                          "tareas",                                              # y lo que tiene pendiente, tambien
                          "contactos",                                           # la gente con la que trabaja, al mirarla
                          "proyectos",                                           # y sus proyectos, con lo que tienen dentro
                          "reuniones",                                           # lo que se dijo en ellas, y su acta
                          "reunion_de_archivo",                                  # su texto va a Claude, para el acta
                          "usar_programa"})                                      # lo que hay en sus programas

    def test_every_schema_is_valid_and_closed(self):
        for h in herramientas.CATALOGO:
            esquema = h.esquema()
            self.assertRegex(esquema["name"], r"^[a-z_]{3,40}$")
            self.assertGreater(len(esquema["description"]), 25, h.nombre)
            entrada = esquema["input_schema"]
            self.assertEqual(entrada["type"], "object")
            self.assertFalse(entrada.get("additionalProperties", True), h.nombre)
            for campo in entrada.get("required", []):
                self.assertIn(campo, entrada["properties"], h.nombre)

    def test_no_secret_is_written_in_the_code(self):
        for ruta in list(RAIZ.rglob("*.py")) + list(RAIZ.rglob("*.js")) + list(RAIZ.glob("*.cmd")):
            if ".git" in ruta.parts or ruta.parent.name == "tests":
                continue
            self.assertIsNone(re.search(r"sk-ant-[A-Za-z0-9_-]{20,}", ruta.read_text(encoding="utf-8", errors="replace")),
                              ruta.name)


if __name__ == "__main__":
    unittest.main()
