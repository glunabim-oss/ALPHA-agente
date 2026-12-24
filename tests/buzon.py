"""Un servidor de correo de mentira, para las pruebas: IMAP y SMTP de verdad, por un puerto.

Hablan el protocolo de verdad (lo justo), asi que lo que se comprueba es lo que
`imaplib` y `smtplib` mandan y entienden, no un doble de sus funciones. Lo unico que
falta es el cifrado: las pruebas cambian las dos funciones que abren la conexion.
Apuntan todo lo que se les pide, para poder mirar despues que ALPHA no ha tocado nada.
"""
import base64
import datetime as dt
import email
import email.policy
import imaplib
import re
import smtplib
import socket
import socketserver
import threading
from email.headerregistry import Address
from email.message import EmailMessage

TROZO = re.compile(rb'"(?:[^"\\]|\\.)*"|\([^)]*\)|\S+')


def correo(de, asunto, texto="", para=None, html=None, adjuntos=(), cabeceras=None, senas=None) -> bytes:
    """Un correo hecho, en bytes. `de` y `para` son (nombre, direccion)."""
    c = EmailMessage()
    c["From"] = Address(de[0], *de[1].split("@"))
    para = para or ("Ana Ruiz", "ana@prueba.test")
    c["To"] = Address(para[0], *para[1].split("@"))
    if asunto is not None:
        c["Subject"] = asunto
    if senas:
        c["Message-ID"] = senas
    for nombre, valor in (cabeceras or {}).items():
        c[nombre] = valor
    if html is not None and not texto:
        c.set_content(html, subtype="html")
    else:
        c.set_content(texto)
        if html is not None:
            c.add_alternative(html, subtype="html")
    for nombre, datos in adjuntos:
        c.add_attachment(datos, maintype="application", subtype="octet-stream", filename=nombre)
    return c.as_bytes()


class Buzon:
    """Lo que hay en el servidor: carpetas con correos, y el registro de lo pedido."""

    def __init__(self, usuario="ana@prueba.test", clave="clave de app", marcas=True, despues=False):
        self.usuario, self.clave = usuario, clave
        self.marcas = marcas              # si LIST dice que carpeta es la de enviados, borradores...
        self.despues = despues            # si el numero y las marcas van detras del cuerpo, como hace Gmail
        self.carpetas = {"INBOX": [], "Enviados": [], "Borradores": [], "Papelera": [], "Obra Hospital": [],
                         "Dise&APE-o": []}
        self.clases = {"Enviados": "\\Sent", "Borradores": "\\Drafts", "Papelera": "\\Trash"}
        self.pedido: list[str] = []       # cada orden que llega, sin su etiqueta
        self.entradas: list[tuple] = []   # (usuario, clave) de cada intento de entrar
        self.corta_en = ""                # una orden en la que el servidor cuelga sin contestar
        self.cerrojo = threading.Lock()

    def pon(self, crudo: bytes, carpeta="INBOX", leido=False, hace_horas=1.0) -> int:
        lista = self.carpetas[carpeta]
        numero = (lista[-1]["uid"] if lista else 0) + 1
        cuando = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hace_horas)
        lista.append({"uid": numero, "marcas": {"\\Seen"} if leido else set(), "cuando": cuando,
                      "crudo": crudo.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")})
        return numero

    def marcas_de(self, carpeta="INBOX") -> dict:
        return {m["uid"]: set(m["marcas"]) for m in self.carpetas[carpeta]}

    def pidio(self, palabra: str) -> list[str]:
        return [linea for linea in self.pedido if palabra in linea]


def _suelta(trozo: bytes) -> str:
    texto = trozo.decode("utf-8", "replace")
    if texto.startswith('"') and texto.endswith('"') and len(texto) >= 2:
        return re.sub(r"\\(.)", r"\1", texto[1:-1])
    return texto


class _Imap(socketserver.StreamRequestHandler):
    def _di(self, texto):
        self.wfile.write((texto if isinstance(texto, bytes) else texto.encode("utf-8")) + b"\r\n")
        self.wfile.flush()

    def _orden(self):
        """Una orden entera: su etiqueta y sus trozos. Lo que llega aparte (literal) es un trozo mas."""
        linea = self.rfile.readline()
        if not linea:
            return None, []
        partes, crudo = [], linea.rstrip(b"\r\n")
        self.cruda = crudo.decode("utf-8", "replace")          # la linea tal cual, para lo que lleva parentesis dentro
        while True:
            aparte = re.search(rb"\{(\d+)\}$", crudo)
            partes += TROZO.findall(crudo[:aparte.start()] if aparte else crudo)
            if not aparte:
                break
            self._di("+ adelante")
            partes.append(b'"' + self.rfile.read(int(aparte.group(1))).replace(b"\\", b"\\\\").replace(b'"', b'\\"') + b'"')
            self.buzon.aparte += 1
            crudo = self.rfile.readline().rstrip(b"\r\n")
        return partes[0].decode(), partes[1:]

    def handle(self):
        self.buzon = buzon = self.server.buzon
        buzon.aparte = getattr(buzon, "aparte", 0)
        dentro, abierta = False, None
        self._di("* OK servidor de prueba")
        while True:
            try:
                etiqueta, trozos = self._orden()
            except OSError:
                return
            if etiqueta is None or not trozos:
                return
            orden = _suelta(trozos[0]).upper()
            if orden == "UID" and len(trozos) > 1:
                orden += " " + _suelta(trozos[1]).upper()
                args = trozos[2:]
            else:
                args = trozos[1:]
            with buzon.cerrojo:
                buzon.pedido.append(orden if orden == "LOGIN" else self.cruda.split(" ", 1)[-1] if orden == "UID FETCH"
                                    else orden + " " + " ".join(a.decode("utf-8", "replace") for a in args))
            if buzon.corta_en and orden.startswith(buzon.corta_en):
                self.connection.close()
                return
            if orden == "CAPABILITY":
                self._di("* CAPABILITY IMAP4rev1 AUTH=PLAIN SPECIAL-USE UIDPLUS")
            elif orden == "LOGOUT":
                self._di("* BYE adios")
                self._di(f"{etiqueta} OK fuera")
                return
            elif orden in ("LOGIN", "AUTHENTICATE"):
                if orden == "LOGIN":
                    quien, clave = _suelta(args[0]), _suelta(args[1])
                else:
                    self._di("+ ")
                    _, quien, clave = base64.b64decode(self.rfile.readline().strip()).decode("utf-8").split("\0")
                buzon.entradas.append((quien, clave))
                if (quien, clave) != (buzon.usuario, buzon.clave):
                    self._di(f"{etiqueta} NO [AUTHENTICATIONFAILED] Invalid credentials (Failure)")
                    continue
                dentro = True
            elif not dentro:
                self._di(f"{etiqueta} BAD primero hay que entrar")
                continue
            elif orden == "LIST":
                for nombre in buzon.carpetas:
                    clase = buzon.clases.get(nombre) if buzon.marcas else None
                    visto = nombre if " " not in nombre else f'"{nombre}"'
                    self._di(f'* LIST (\\HasNoChildren{" " + clase if clase else ""}) "/" {visto}')
            elif orden in ("SELECT", "EXAMINE"):
                nombre = _suelta(args[0])
                if nombre not in buzon.carpetas:
                    self._di(f"{etiqueta} NO no existe esa carpeta")
                    continue
                abierta, solo_lee = nombre, orden == "EXAMINE"
                self._di(f"* {len(buzon.carpetas[nombre])} EXISTS")
                self._di("* 0 RECENT")
                self._di(f"{etiqueta} OK [{'READ-ONLY' if solo_lee else 'READ-WRITE'}] abierta")
                continue
            elif orden == "UID SEARCH":
                hallados = self._busca(buzon.carpetas[abierta], [_suelta(a) for a in args])
                self._di("* SEARCH " + " ".join(str(n) for n in hallados))
            elif orden == "UID FETCH":
                self._trae(buzon.carpetas[abierta], _suelta(args[0]), self.cruda.split(" ", 4)[-1].upper())
            elif orden == "APPEND":
                nombre = _suelta(args[0])
                marcas = set(args[1].decode().strip("()").split()) if args[1].startswith(b"(") else set()
                crudo = re.sub(rb'\\(.)', rb"\1", args[-1][1:-1])
                numero = buzon.pon(crudo, nombre, hace_horas=0)
                buzon.carpetas[nombre][-1]["marcas"] = marcas
                self._di(f"{etiqueta} OK [APPENDUID 1 {numero}] guardado")
                continue
            else:
                self._di(f"{etiqueta} BAD no entiendo {orden}")
                continue
            self._di(f"{etiqueta} OK hecho")

    @staticmethod
    def _busca(lista, claves):
        hallados, i = [], 0
        pruebas = []
        while i < len(claves):
            clave = claves[i].upper()
            if clave == "HEADER":
                pruebas.append((clave, (claves[i + 1], claves[i + 2])))
                i += 3
            elif clave in ("CHARSET", "FROM", "TO", "SUBJECT", "TEXT", "SINCE", "BEFORE"):
                pruebas.append((clave, claves[i + 1]))
                i += 2
            else:
                pruebas.append((clave, ""))
                i += 1
        for m in lista:
            c = email.message_from_bytes(m["crudo"], policy=email.policy.default)
            try:
                cuerpo = c.get_body(preferencelist=("plain", "html")).get_content()
            except Exception:                     # noqa: BLE001 - un correo raro no tumba al servidor de mentira
                cuerpo = m["crudo"].decode("utf-8", "replace")
            todo = " ".join(str(v) for v in c.values()) + " " + cuerpo
            vale = True
            for clave, valor in pruebas:
                if clave == "HEADER":
                    vale &= valor[1].lower() in str(c[valor[0]] or "").lower()
                    continue
                bajo = valor.lower()
                if clave == "UNSEEN":
                    vale &= "\\Seen" not in m["marcas"]
                elif clave == "FROM":
                    vale &= bajo in str(c["From"] or "").lower()
                elif clave == "TO":
                    vale &= bajo in str(c["To"] or "").lower()
                elif clave == "SUBJECT":
                    vale &= bajo in str(c["Subject"] or "").lower()
                elif clave == "TEXT":
                    vale &= bajo in todo.lower()
                elif clave in ("SINCE", "BEFORE"):
                    dia = dt.datetime.strptime(valor, "%d-%b-%Y").date()
                    suyo = m["cuando"].astimezone().date()
                    vale &= suyo >= dia if clave == "SINCE" else suyo < dia
            if vale:
                hallados.append(m["uid"])
        return hallados

    def _trae(self, lista, cuales, que):
        pedidos = set()
        for trozo in cuales.split(","):
            a, _, b = trozo.partition(":")
            pedidos.update(range(int(a), int(b or a) + 1))
        for puesto, m in enumerate(lista, 1):
            if m["uid"] not in pedidos:
                continue
            cuerpo, nombre = None, ""
            campos = re.search(r"BODY(\.PEEK)?\[HEADER\.FIELDS \(([^)]*)\)\]", que)
            entero = re.search(r"BODY(\.PEEK)?\[\](<0\.(\d+)>)?", que)
            if campos:
                c = email.message_from_bytes(m["crudo"], policy=email.policy.compat32)
                pide = campos.group(2).split()
                cuerpo = b"".join(f"{n}: {v}\r\n".encode("utf-8", "surrogateescape")
                                  for n, v in c.items() if n.upper() in pide) + b"\r\n"
                nombre = f"BODY[HEADER.FIELDS ({campos.group(2)})]"
            elif entero:
                cuerpo = m["crudo"][:int(entero.group(3))] if entero.group(3) else m["crudo"]
                nombre = "BODY[]" + ("<0>" if entero.group(3) else "")
            if (campos or entero) and not (campos or entero).group(1):
                m["marcas"].add("\\Seen")                     # leer sin PEEK marca el correo: asi se nota
            sueltos = [f"UID {m['uid']}"]
            if "FLAGS" in que:
                sueltos.append("FLAGS (" + " ".join(sorted(m["marcas"])) + ")")
            if "INTERNALDATE" in que:
                sueltos.append('INTERNALDATE "' + m["cuando"].strftime("%d-%b-%Y %H:%M:%S +0000") + '"')
            if "RFC822.SIZE" in que:
                sueltos.append(f"RFC822.SIZE {len(m['crudo'])}")
            sueltos = " ".join(sueltos)
            if cuerpo is None:
                self._di(f"* {puesto} FETCH ({sueltos})")
            elif self.buzon.despues:
                self.wfile.write(f"* {puesto} FETCH ({nombre} {{{len(cuerpo)}}}\r\n".encode() + cuerpo)
                self._di(f" {sueltos})")
            else:
                self.wfile.write(f"* {puesto} FETCH ({sueltos} {nombre} {{{len(cuerpo)}}}\r\n".encode() + cuerpo)
                self._di(")")


class Salida:
    """Lo que ve el servidor de salida: quien entra, y cada correo con su sobre."""

    def __init__(self, usuario="ana@prueba.test", clave="clave de app"):
        self.usuario, self.clave = usuario, clave
        self.saludos, self.entradas, self.enviados = [], [], []
        self.corta_en = ""


class _Smtp(socketserver.StreamRequestHandler):
    def _di(self, texto):
        self.wfile.write(texto.encode("utf-8") + b"\r\n")
        self.wfile.flush()

    def handle(self):
        salida = self.server.salida
        dentro, de, para = False, "", []
        self._di("220 servidor de prueba ESMTP")
        while True:
            try:
                linea = self.rfile.readline()
            except OSError:
                return
            if not linea:
                return
            texto = linea.decode("utf-8", "replace").rstrip("\r\n")
            orden = texto.split(" ", 1)[0].upper()
            if salida.corta_en and orden == salida.corta_en:
                self.connection.close()
                return
            if orden in ("EHLO", "HELO"):
                salida.saludos.append(texto.split(" ", 1)[-1])
                self._di("250-prueba")
                self._di("250-AUTH PLAIN")
                self._di("250 SMTPUTF8")
            elif orden == "AUTH":
                _, quien, clave = base64.b64decode(texto.split(" ")[2]).decode("utf-8").split("\0")
                salida.entradas.append((quien, clave))
                dentro = (quien, clave) == (salida.usuario, salida.clave)
                self._di("235 dentro" if dentro else "535 5.7.8 Username and Password not accepted")
            elif orden == "QUIT":
                self._di("221 adios")
                return
            elif not dentro:
                self._di("530 primero hay que entrar")
            elif orden == "MAIL":
                de, para = re.search(r"<([^>]*)>", texto).group(1), []
                self._di("250 vale")
            elif orden == "RCPT":
                quien = re.search(r"<([^>]*)>", texto).group(1)
                if quien.endswith("@rechaza.test"):
                    self._di("550 5.1.1 ese no existe")
                else:
                    para.append(quien)
                    self._di("250 vale")
            elif orden == "DATA":
                self._di("354 venga")
                crudo = b""
                while not crudo.endswith(b"\r\n.\r\n"):
                    trozo = self.rfile.readline()
                    if not trozo:
                        return
                    crudo += trozo
                salida.enviados.append({"de": de, "para": list(para),
                                        "crudo": crudo[:-5].replace(b"\r\n..", b"\r\n.") + b"\r\n"})
                self._di("250 recibido")
            elif orden == "RSET":
                self._di("250 vale")
            else:
                self._di("502 no entiendo")


class _Hilos(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


class Servidores:
    """Los dos servidores en marcha en este PC, y las dos funciones que ALPHA usara para abrirlos."""

    def __init__(self, caso, buzon=None, salida=None):
        self.buzon, self.salida = buzon or Buzon(), salida or Salida()
        self.pedidas = []                 # (que puerta, sitio, puerto[, manera]) tal como ALPHA las pidio
        self.falla_manera = set()         # maneras de cifrar la salida que este servidor «no habla»
        self._imap = _Hilos(("127.0.0.1", 0), _Imap)
        self._imap.buzon = self.buzon
        self._smtp = _Hilos(("127.0.0.1", 0), _Smtp)
        self._smtp.salida = self.salida
        for servidor in (self._imap, self._smtp):
            threading.Thread(target=servidor.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
            caso.addCleanup(servidor.server_close)
            caso.addCleanup(servidor.shutdown)

    def abre_imap(self, sitio, puerto):
        self.pedidas.append(("imap", sitio, puerto))
        return imaplib.IMAP4("127.0.0.1", self._imap.server_address[1], timeout=5)

    def abre_smtp(self, sitio, puerto, manera):
        self.pedidas.append(("smtp", sitio, puerto, manera))
        if manera in self.falla_manera:
            raise smtplib.SMTPServerDisconnected("Connection unexpectedly closed")
        return smtplib.SMTP("127.0.0.1", self._smtp.server_address[1], timeout=5, local_hostname="localhost")


def libre() -> int:
    """Un puerto en el que no escucha nadie."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]
