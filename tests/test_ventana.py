"""La ventana de LIV: el micrófono queda permitido a su dirección, y a ninguna otra.

Dos cosas se prueban aquí. La primera, el archivo de ajustes del perfil de la ventana:
se permite a la dirección exacta de LIV, no se pisa nada de lo que el navegador tenía,
y un bloqueo puesto a mano se respeta. La segunda, con un navegador de verdad si lo hay
(Edge en Windows, Chrome en Linux): que el navegador lo respeta. La dirección de LIV abre
el micrófono sin preguntar y otra cualquiera sigue teniendo que pedirlo.
"""
import http.server
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

from nucleo import ventana

LIV = "http://127.0.0.1:47821"
MIA = LIV + ",*"


def permisos(perfil: Path) -> dict:
    dato = json.loads((perfil / "Default" / "Preferences").read_text(encoding="utf-8"))
    return dato["profile"]["content_settings"]["exceptions"]["media_stream_mic"]


class Caso(unittest.TestCase):
    def setUp(self):
        self.perfil = Path(tempfile.mkdtemp(prefix="liv-ventana-"))
        self.addCleanup(shutil.rmtree, self.perfil, True)
        self.archivo = self.perfil / "Default" / "Preferences"

    def guarda(self, dato) -> bytes:
        self.archivo.parent.mkdir(parents=True, exist_ok=True)
        crudo = dato if isinstance(dato, bytes) else json.dumps(dato).encode("utf-8")
        self.archivo.write_bytes(crudo)
        return crudo


class PermisoTests(Caso):
    def test_the_address_of_the_window_goes_without_its_key(self):
        self.assertEqual(ventana.origen("http://127.0.0.1:47821/#clave-secreta"), LIV)
        self.assertEqual(ventana.origen(LIV), LIV)
        for otra in ("https://127.0.0.1:47821/", "http://localhost:47821/", "http://127.0.0.1/",
                     "http://ejemplo.test:47821/", "http://127.0.0.1:puerto/", "", None, "about:blank"):
            self.assertEqual(ventana.origen(otra), "", otra)

    def test_a_new_profile_gets_the_microphone_for_that_address_only(self):
        self.assertEqual(ventana.concede_microfono(self.perfil, LIV + "/#clave-secreta"), "puesto")
        dato = json.loads(self.archivo.read_text(encoding="utf-8"))
        self.assertEqual(dato, {"profile": {"content_settings": {"exceptions": {"media_stream_mic": {
            MIA: {"setting": 1}}}}}})
        self.assertNotIn("clave-secreta", self.archivo.read_text(encoding="utf-8"))
        self.assertEqual([p.name for p in self.archivo.parent.iterdir()], ["Preferences"], "sin restos")

    def test_what_the_browser_had_saved_stays(self):
        self.guarda({"browser": {"window_placement": {"left": 10, "top": 20}},
                     "profile": {"name": "LIV", "content_settings": {"exceptions": {
                         "sound": {"https://otra.test:443,*": {"setting": 2}},
                         "media_stream_mic": {"https://otra.test:443,*": {"setting": 1}}}}},
                     "intl": {"accept_languages": "es-ES,es"}})
        self.assertEqual(ventana.concede_microfono(self.perfil, LIV), "puesto")
        dato = json.loads(self.archivo.read_text(encoding="utf-8"))
        self.assertEqual(dato["browser"], {"window_placement": {"left": 10, "top": 20}})
        self.assertEqual(dato["intl"], {"accept_languages": "es-ES,es"})
        self.assertEqual(dato["profile"]["name"], "LIV")
        self.assertEqual(dato["profile"]["content_settings"]["exceptions"]["sound"],
                         {"https://otra.test:443,*": {"setting": 2}})
        self.assertEqual(permisos(self.perfil), {"https://otra.test:443,*": {"setting": 1}, MIA: {"setting": 1}})

    def test_it_is_written_once(self):
        ventana.concede_microfono(self.perfil, LIV)
        antes = self.archivo.read_bytes()
        with mock.patch.object(ventana.os, "replace", side_effect=AssertionError("no hacia falta escribir")):
            self.assertEqual(ventana.concede_microfono(self.perfil, LIV), "estaba")
        self.assertEqual(self.archivo.read_bytes(), antes)

    def test_the_addresses_of_other_starts_are_retired(self):
        # Antes cada arranque tenia un puerto distinto: lo permitido a aquellos ya no es de nadie.
        self.guarda({"profile": {"content_settings": {"exceptions": {"media_stream_mic": {
            "http://127.0.0.1:53412,*": {"last_used": "13400000000000000", "setting": 1},
            "http://127.0.0.1:61000,*": {"setting": 2},
            MIA: {"last_used": "13442741742562655", "setting": 1},
            "http://127.0.0.1.otra.test:80,*": {"setting": 1}}}}}})
        self.assertEqual(ventana.concede_microfono(self.perfil, LIV), "puesto")
        self.assertEqual(permisos(self.perfil), {
            MIA: {"last_used": "13442741742562655", "setting": 1},        # lo que el navegador apunto, se queda
            "http://127.0.0.1.otra.test:80,*": {"setting": 1}})           # no es una direccion de LIV: no se toca

    def test_a_block_set_by_hand_is_respected(self):
        crudo = self.guarda({"profile": {"content_settings": {"exceptions": {"media_stream_mic": {
            MIA: {"last_modified": "13442741743252356", "setting": 2},
            "http://127.0.0.1:53412,*": {"setting": 1}}}}}})
        self.assertEqual(ventana.concede_microfono(self.perfil, LIV), "bloqueado")
        self.assertEqual(self.archivo.read_bytes(), crudo, "no se toca nada")

    def test_a_file_it_does_not_understand_is_left_alone(self):
        for raro in (b"{esto no es json", b"[1, 2, 3]", b"\xff\xfe\x00",
                     json.dumps({"profile": {"content_settings": "no"}}).encode(),
                     json.dumps({"profile": {"content_settings": {"exceptions": {"media_stream_mic": []}}}}).encode()):
            crudo = self.guarda(raro)
            self.assertEqual(ventana.concede_microfono(self.perfil, LIV), "", raro)
            self.assertEqual(self.archivo.read_bytes(), crudo)

    def test_it_is_only_for_the_address_of_liv(self):
        for otra in ("https://otra.test/", "http://localhost:47821/", "http://127.0.0.1/"):
            self.assertEqual(ventana.concede_microfono(self.perfil, otra), "")
        self.assertFalse(self.archivo.exists())

    def test_if_it_cannot_be_written_nothing_is_left_half_done(self):
        crudo = self.guarda({"profile": {"name": "LIV"}})
        with mock.patch.object(ventana.os, "replace", side_effect=PermissionError("en uso")):
            self.assertEqual(ventana.concede_microfono(self.perfil, LIV), "")
        self.assertEqual(self.archivo.read_bytes(), crudo)
        self.assertEqual([p.name for p in self.archivo.parent.iterdir()], ["Preferences"])


class VigiaTests(unittest.TestCase):
    """Una ventana que se abre y no carga: se cierra, se abre otra vez, y si tampoco, se dice cómo seguir."""

    def test_it_waits_then_reopens_once_and_then_gives_the_address(self):
        primera, segunda, hora = mock.Mock(), mock.Mock(), [100.0]
        with mock.patch.object(ventana.time, "monotonic", side_effect=lambda: hora[0]), \
                mock.patch.object(ventana, "abre", return_value=segunda) as abre:
            vigia = ventana.Vigia(primera, LIV + "/#k=x", Path("perfil"))
            hora[0] += ventana.Vigia.PLAZO - 1
            self.assertEqual(vigia.mira(), "", "un PC lento no es una ventana rota")
            hora[0] += 2
            self.assertIn("La abro otra vez", vigia.mira())
            primera.kill.assert_called_once_with()
            abre.assert_called_once_with(LIV + "/#k=x", Path("perfil"))
            self.assertEqual(vigia.mira(), "", "a la nueva se le da el mismo tiempo")
            hora[0] += ventana.Vigia.PLAZO + 1
            self.assertIn(LIV, vigia.mira())
            hora[0] += 1000
            self.assertEqual(vigia.mira(), "", "se dice una vez")
        self.assertEqual(abre.call_count, 1)
        segunda.kill.assert_not_called()

    def test_with_no_browser_there_is_nothing_to_reopen(self):
        vigia = ventana.Vigia(None, LIV, Path("perfil"))
        vigia.desde -= 10_000
        self.assertEqual(vigia.mira(), "")


class AbreTests(Caso):
    def test_the_permission_is_in_place_before_the_browser_starts(self):
        visto = {}

        def lanza(orden, **_):
            visto["orden"] = orden
            visto["permisos"] = permisos(self.perfil)          # lo que el navegador leera al arrancar
            return "proceso"

        enlace = LIV + "/#clave-secreta"
        with mock.patch.object(ventana, "navegador", return_value=Path("navegador.exe")), \
                mock.patch.object(ventana.subprocess, "Popen", side_effect=lanza):
            self.assertEqual(ventana.abre(enlace, self.perfil), "proceso")
        self.assertEqual(visto["permisos"], {MIA: {"setting": 1}})
        self.assertIn("--app=" + enlace, visto["orden"])
        self.assertIn("--user-data-dir=" + str(self.perfil), visto["orden"])
        # Nada que deje el microfono abierto a cualquier pagina: solo la direccion de LIV, en su perfil.
        for bandera in visto["orden"]:
            self.assertNotIn("fake-ui", bandera)
            self.assertNotIn("auto-accept", bandera)

    def test_without_a_browser_nothing_is_written(self):
        with mock.patch.object(ventana, "navegador", return_value=None):
            self.assertIsNone(ventana.abre(LIV + "/#clave", self.perfil))
        self.assertFalse(self.archivo.exists())


# ───── Con un navegador de verdad ─────────────────────────────────────────

PAGINA = b"""<!doctype html><meta charset="utf-8"><title>prueba</title><script>
const di=q=>fetch('/dice?'+q).catch(()=>{});
(async()=>{
  await di('vivo=1&ua='+encodeURIComponent(navigator.userAgent));
  try{const p=await navigator.permissions.query({name:'microphone'});await di('estado='+p.state)}
  catch(e){await di('estado=error-'+e.name)}
  const mic=navigator.mediaDevices.getUserMedia({audio:true}).then(
    s=>{s.getTracks().forEach(t=>t.stop());return 'ok'},e=>e.name);
  const tarde=new Promise(r=>setTimeout(()=>r('sin-respuesta'),5000));
  await di('mic='+await Promise.race([mic,tarde]));
  const sigue=new URLSearchParams(location.search).get('sigue');
  if(sigue)location.href=sigue;
})();
</script>"""


def _sitio(dichos: dict):
    """Una pagina local que cuenta, por su propio servidor, que permiso de microfono ve."""
    class Puerta(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            partes = urllib.parse.urlsplit(self.path)
            if partes.path == "/dice":
                dichos.update(dict(urllib.parse.parse_qsl(partes.query)))
                self.send_response(204)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(PAGINA)))
            self.end_headers()
            self.wfile.write(PAGINA)
    sitio = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Puerta)
    threading.Thread(target=sitio.serve_forever, daemon=True).start()
    return sitio


def _navegador():
    programa = ventana.navegador()                 # en Windows, el que LIV usaria
    if programa is not None:
        return str(programa)
    for nombre in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge"):
        hallado = shutil.which(nombre)
        if hallado:
            return hallado
    return ""


class NavegadorDeVerdadTests(Caso):
    def test_a_real_browser_opens_the_microphone_for_liv_and_still_asks_anyone_else(self):
        programa = _navegador()
        if not programa:
            self.skipTest("no hay Edge ni Chrome en esta maquina")
        con, sin = {}, {}
        suya, otra = _sitio(con), _sitio(sin)
        for sitio in (suya, otra):
            self.addCleanup(sitio.server_close)
            self.addCleanup(sitio.shutdown)
        direccion = f"http://127.0.0.1:{suya.server_port}"
        self.assertEqual(ventana.concede_microfono(self.perfil, direccion + "/#clave"), "puesto")
        orden = [programa, "--headless=new", "--user-data-dir=" + str(self.perfil), "--no-first-run",
                 "--no-default-browser-check", "--disable-gpu",
                 # Solo en la prueba: un microfono de mentira, porque estas maquinas no tienen ninguno.
                 # El permiso lo sigue decidiendo el navegador.
                 "--use-fake-device-for-media-stream"]
        if os.name != "nt":
            orden.append("--no-sandbox")           # en un contenedor de Linux no arranca sin esto
        orden.append(direccion + "/?sigue=" + urllib.parse.quote(f"http://127.0.0.1:{otra.server_port}/", safe=""))
        proceso = subprocess.Popen(orden, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
        try:
            tope = time.monotonic() + 120
            while time.monotonic() < tope and not ("mic" in con and "mic" in sin):
                if proceso.poll() is not None and "vivo" not in con:
                    break
                time.sleep(0.3)
        finally:
            proceso.terminate()
            try:
                proceso.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proceso.kill()
        if "vivo" not in con:
            self.skipTest("el navegador de esta maquina no ha llegado a cargar una pagina")
        partes = con.get("ua", "").split()
        marca = next((p for p in partes if p.startswith("Edg/")), "") or next(
            (p for p in partes if p.startswith(("Chrome/", "HeadlessChrome/"))), "?")
        print(f"\nmicrofono, con un navegador de verdad ({Path(programa).name} {marca}): "
              f"la direccion de LIV ve «{con.get('estado')}» y al abrirlo «{con.get('mic')}»; "
              f"otra direccion ve «{sin.get('estado')}» y «{sin.get('mic')}».", flush=True)
        self.assertEqual((con.get("estado"), con.get("mic")), ("granted", "ok"))
        self.assertEqual(sin.get("estado"), "prompt", "a otra direccion no se le ha dado nada")
        self.assertNotEqual(sin.get("mic"), "ok")


if __name__ == "__main__":
    unittest.main()
