"""Las manos de LIV en Windows: abrir cosas, las teclas, la pantalla, una orden.

Todo esto son llamadas a Windows sin dependencias. Fuera de Windows no hace
nada y lo dice: no se finge.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

from . import lugar
from .errores import Fallo

WINDOWS = sys.platform == "win32"
SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _solo_windows():
    if not WINDOWS:
        raise Fallo("Esto solo funciona en Windows.", "SOLO_WINDOWS", 501)


def plano(texto: str) -> str:
    """Sin tildes y en minusculas, para comparar lo dicho con lo instalado."""
    puro = unicodedata.normalize("NFD", str(texto).lower())
    return " ".join("".join(c for c in puro if unicodedata.category(c) != "Mn").split())


# ───── Abrir ──────────────────────────────────────────────────────────────

MENUS = (r"%ProgramData%\Microsoft\Windows\Start Menu\Programs",
         r"%APPDATA%\Microsoft\Windows\Start Menu\Programs")
# Como se dicen las carpetas de siempre, y donde suelen estar. OneDrive las
# mueve dentro de su carpeta, asi que se prueban los dos sitios.
CARPETAS = {
    "escritorio": ("Desktop", "Escritorio"), "documentos": ("Documents", "Documentos"),
    "descargas": ("Downloads", "Descargas"), "imagenes": ("Pictures", "Imágenes"),
    "musica": ("Music", "Música"), "videos": ("Videos", "Vídeos"),
}


# Donde las apunta Windows. Es lo que manda: OneDrive, otro idioma o una mudanza cambian el sitio, y la
# carpeta de antes puede seguir en el disco, vacia.
_REGISTRO = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
_APUNTADAS = {"escritorio": "Desktop", "documentos": "Personal", "descargas": "{374DE290-123F-4565-9164-39C4925E467B}",
              "imagenes": "My Pictures", "musica": "My Music", "videos": "My Video"}
# Un archivo de OneDrive que se ve en la carpeta pero no se ha bajado: Windows lo marca con uno de estos.
_SIN_BAJAR = 0x1000 | 0x40000 | 0x400000


def _segun_windows(clave: str) -> Path | None:
    if not WINDOWS or clave not in _APUNTADAS:
        return None
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _REGISTRO) as llave:
            dicho, _tipo = winreg.QueryValueEx(llave, _APUNTADAS[clave])
    except OSError:
        return None
    return Path(os.path.expandvars(str(dicho)))


def _en_casa(sitio: Path) -> bool:
    """Si es una carpeta que existe y esta dentro de la de usuario."""
    try:
        return sitio.is_dir() and Path.home().resolve() in sitio.resolve().parents
    except (OSError, RuntimeError):
        return False


def _nubes_dichas() -> list[Path]:
    """Donde dice OneDrive que tiene su carpeta: la personal y la de empresa."""
    return [Path(os.environ[n]) for n in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer") if os.environ.get(n)]


def nubes() -> list[Path]:
    """Tus carpetas de OneDrive, las que estan dentro de tu carpeta de usuario: «OneDrive», «OneDrive - Empresa»…"""
    try:
        halladas = sorted(h for h in Path.home().iterdir() if h.name.lower().startswith("onedrive"))
    except OSError:
        halladas = []
    out: list[Path] = []
    for sitio in _nubes_dichas() + halladas:
        if _en_casa(sitio) and sitio.resolve() not in out:
            out.append(sitio.resolve())
    return out


def nube_fuera(ruta: Path | None = None) -> Path | None:
    """La carpeta de OneDrive que se ha puesto fuera de la de usuario, donde LIV no entra. Con una ruta,
    solo si esa ruta esta en ella."""
    for sitio in _nubes_dichas():
        try:
            real = sitio.resolve()
            if real.is_dir() and not _en_casa(sitio) and (ruta is None or real == ruta or real in ruta.parents):
                return real
        except (OSError, RuntimeError):
            continue
    return None


def sin_bajar(ruta) -> bool:
    """Si un archivo esta solo en la nube: se ve en la carpeta, pero lo de dentro no esta en este PC."""
    try:
        return bool(getattr(os.stat(ruta), "st_file_attributes", 0) & _SIN_BAJAR)
    except OSError:
        return False


def clave_de(nombre: str) -> str:
    """Como se busca una carpeta por su nombre dicho: «la carpeta de mis documentos» es «documentos»."""
    clave = plano(nombre).removeprefix("la ").removeprefix("carpeta de ").removeprefix("carpeta ")
    for sobra in ("mis ", "mi ", "el ", "la ", "las "):
        clave = clave.removeprefix(sobra)
    return "onedrive" if clave in ("one drive", "nube") else clave


def carpeta(nombre: str) -> Path | None:
    """La carpeta conocida que se llama asi, si existe."""
    clave = clave_de(nombre)
    casa = Path.home()
    if clave in ("personal", "usuario", "inicio", "casa"):
        return casa
    if clave.startswith("onedrive"):
        suyas = nubes() if clave == "onedrive" else [n for n in nubes() if plano(n.name) == clave]
        return suyas[0] if suyas else None           # dicho a secas, la que Windows da por principal
    apuntada = _segun_windows(clave)
    if apuntada is not None and _en_casa(apuntada):
        return apuntada
    for sub in CARPETAS.get(clave, ()):
        for base in (casa, *nubes()):
            if (base / sub).is_dir():
                return base / sub
    return None


def programas() -> list[tuple[str, str]]:
    """Los programas del menu inicio: (nombre, acceso directo). Fuera de Windows, ninguno."""
    out, vistos = [], set()
    for crudo in MENUS:
        raiz = Path(os.path.expandvars(crudo))
        if crudo == os.path.expandvars(crudo) or not raiz.is_dir():
            continue
        for enlace in sorted(raiz.rglob("*.lnk")):
            clave = plano(enlace.stem)
            if clave in vistos or len(out) >= 2000:
                continue
            # Los desinstaladores y la ayuda no son lo que nadie pide abrir.
            if clave.startswith(("desinstalar", "uninstall")):
                continue
            vistos.add(clave)
            out.append((enlace.stem, str(enlace)))
    return out


def elige(dicho: str, cosas: list[tuple[str, str]]):
    """Cual es la que dijo: (elegida, parecidas). Si hay duda, ninguna.

    Abrir el programa equivocado es peor que preguntar: con empate se devuelven
    las candidatas para que LIV pregunte cual.
    """
    quiero = plano(dicho)
    if not quiero:
        return None, []
    iguales = [c for c in cosas if plano(c[0]) == quiero]
    if iguales:
        return iguales[0], []
    if len(quiero) < 3:
        return None, []
    empiezan = [c for c in cosas if plano(c[0]).startswith(quiero)]
    if len(empiezan) == 1:
        return empiezan[0], []
    dentro = [c for c in cosas if quiero in plano(c[0])]
    if len(dentro) == 1:
        return dentro[0], []
    return None, [c[0] for c in (empiezan or dentro)][:8]


def web(dicho: str) -> str | None:
    """Una direccion web, solo si lo parece. Nada de adivinar dominios."""
    palabra = dicho.strip()
    bajo = palabra.lower()
    if bajo.startswith(("https://", "http://")) and " " not in palabra:
        return palabra
    if " " in palabra or "." not in bajo or "\\" in palabra or ":" in palabra:
        return None
    sitio = bajo.split("/", 1)[0]
    cola = sitio.rsplit(".", 1)[-1]
    if len(sitio) > 4 and cola.isalpha() and 2 <= len(cola) <= 6:
        return "https://" + palabra
    return None


def _lanza(destino: str, nombre: str) -> None:
    _solo_windows()
    try:
        os.startfile(destino)                      # noqa: S606 - es la forma de Windows
    except OSError as exc:
        raise Fallo(f"Windows no ha podido abrir {nombre}.", "ABRIR_FALLO", 502) from exc


def destino(que: str) -> tuple[str, str, str]:
    """Que es lo que se pide abrir: (clase, nombre, donde esta). No abre nada."""
    que = " ".join(str(que or "").split())
    if not que:
        raise Fallo("No se que abrir.", "ABRIR_VACIO", 400)
    pagina = web(que)
    if pagina:
        return "pagina", pagina, pagina
    sitio = carpeta(que)
    if sitio:
        return "carpeta", que, str(sitio)
    ruta = Path(os.path.expandvars(que)).expanduser()
    if ruta.is_absolute() and ruta.exists():
        return "ruta", ruta.name, str(ruta)
    _solo_windows()
    elegido, parecidos = elige(que, programas())
    if elegido:
        return "programa", elegido[0], elegido[1]
    if parecidos:
        raise Fallo("Hay varios que se parecen: " + ", ".join(parecidos)
                    + ". Pregunta cual.", "ABRIR_DUDA", 409)
    raise Fallo(f"No encuentro nada que se llame «{que}» en este PC.", "ABRIR_NADA", 404)


ABIERTO = {"pagina": "Abierta la pagina {donde}.", "carpeta": "Abierta la carpeta {donde}.",
           "ruta": "Abierto {donde}.", "programa": "Abierto {nombre}."}


def abrir(que: str, al_abrir=None) -> str:
    """Abrir un programa, una carpeta, un archivo o una pagina. Dice que abrio.
    Si alguien quiere enterarse de que se abrio (los paneles), se le avisa despues."""
    clase, nombre, donde = destino(que)
    _lanza(donde, nombre)
    if al_abrir:
        al_abrir(clase, nombre, donde)
    return ABIERTO[clase].format(nombre=nombre, donde=donde)


# ───── Las teclas ─────────────────────────────────────────────────────────

TECLAS = {"subir_volumen": 0xAF, "bajar_volumen": 0xAE, "silenciar": 0xAD,
          "pausar_o_reanudar": 0xB3, "siguiente": 0xB0, "anterior": 0xB1}
SOLTAR = 0x0002


def tecla(accion: str, veces: int = 1) -> str:
    """Pulsar una tecla de medios. Solo las de la tabla, nunca una cualquiera."""
    codigo = TECLAS.get(accion)
    if codigo is None:
        raise Fallo("Esa accion no existe.", "TECLA_NO", 400)
    # Cada pulsacion de volumen mueve un 2 %: un "sube" son cinco.
    por_vez = 5 if "volumen" in accion else 1
    veces = max(1, min(int(veces or 1), 10)) * por_vez
    _solo_windows()
    pulsa = ctypes.windll.user32.keybd_event
    for _ in range(veces):
        pulsa(codigo, 0, 0, 0)
        pulsa(codigo, 0, SOLTAR, 0)
        time.sleep(0.01)
    return "Hecho."


def bloquear() -> str:
    _solo_windows()
    if not ctypes.windll.user32.LockWorkStation():
        raise Fallo("Windows no ha dejado bloquear la sesion.", "BLOQUEO_FALLO", 502)
    return "Sesion bloqueada."


# ───── La pantalla ────────────────────────────────────────────────────────

# La ruta llega por una variable de entorno, no pegada al texto: con -Command,
# PowerShell lee todo lo que sigue como parte del guion.
CAPTURA = (
    "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
    "Add-Type -AssemblyName System.Windows.Forms,System.Drawing;"
    "$p=$env:LIV_CAPTURA;"
    "$b=[System.Windows.Forms.SystemInformation]::VirtualScreen;"
    "$i=New-Object System.Drawing.Bitmap $b.Width,$b.Height;"
    "$g=[System.Drawing.Graphics]::FromImage($i);"
    "$g.CopyFromScreen($b.Left,$b.Top,0,0,$i.Size);"
    "$i.Save($p,[System.Drawing.Imaging.ImageFormat]::Png);"
    "$g.Dispose();$i.Dispose()"
)
PNG = b"\x89PNG\r\n\x1a\n"


def _legible(crudo) -> str:
    crudo = crudo or b""
    for como in ("utf-8", "cp1252"):
        try:
            return " ".join(crudo.decode(como).split())
        except UnicodeDecodeError:
            continue
    return " ".join(crudo.decode("latin-1").split())


def captura() -> bytes:
    """Lo que hay en la pantalla, en PNG. No se queda en el disco."""
    _solo_windows()
    lugar.CAPTURAS.mkdir(parents=True, exist_ok=True)
    ruta = lugar.CAPTURAS / f"pantalla-{os.getpid()}-{time.monotonic_ns()}.png"
    try:
        hecho = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", CAPTURA],
            env={**os.environ, "LIV_CAPTURA": str(ruta)},
            capture_output=True, timeout=30, creationflags=SIN_VENTANA)
        datos = ruta.read_bytes() if ruta.is_file() else b""
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Fallo(f"La captura no ha salido ({type(exc).__name__}).",
                    "CAPTURA_FALLO", 502) from exc
    finally:
        try:
            ruta.unlink()
        except OSError:
            pass
    # Un archivo vacio o que no es una imagen tambien es no tener captura.
    if hecho.returncode != 0 or not datos.startswith(PNG):
        dicho = _legible(hecho.stderr)[:200]
        raise Fallo("La captura no ha salido. " + (dicho or "PowerShell no dijo por que."),
                    "CAPTURA_FALLO", 502)
    return datos


# Una imagen demasiado grande, o de un tipo que Claude no admite, se pasa a JPEG mas pequeno.
ENCOGE = (
    "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
    "Add-Type -AssemblyName System.Drawing;"
    "$o=[System.Drawing.Image]::FromFile($env:LIV_FOTO);"
    "$f=[Math]::Min(1.0,[double]$env:LIV_LADO/[Math]::Max($o.Width,$o.Height));"
    "$w=[Math]::Max(1,[int]($o.Width*$f));$h=[Math]::Max(1,[int]($o.Height*$f));"
    "$b=New-Object System.Drawing.Bitmap $w,$h;"
    "$g=[System.Drawing.Graphics]::FromImage($b);"
    "$g.InterpolationMode=[System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic;"
    "$g.Clear([System.Drawing.Color]::White);"
    "$g.DrawImage($o,0,0,$w,$h);"
    "$c=[System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders()|Where-Object{$_.MimeType -eq 'image/jpeg'};"
    "$p=New-Object System.Drawing.Imaging.EncoderParameters 1;"
    "$p.Param[0]=New-Object System.Drawing.Imaging.EncoderParameter("
    "[System.Drawing.Imaging.Encoder]::Quality,[long]88);"
    "$b.Save($env:LIV_SALE,$c,$p);"
    "$g.Dispose();$b.Dispose();$o.Dispose()"
)
JPEG = b"\xff\xd8\xff"


def encoge(ruta, lado: int = 2576) -> bytes:
    """Una imagen tuya, en JPEG y con el lado largo en `lado` puntos como mucho. No toca el original."""
    if not WINDOWS:
        raise Fallo("Esa imagen pesa demasiado o es de un tipo que no puedo enseñar. "
                    "Enseño PNG, JPG, GIF y WebP de hasta 7 MB.", "MIRA_FOTO", 415)
    lugar.CAPTURAS.mkdir(parents=True, exist_ok=True)
    sale = lugar.CAPTURAS / f"foto-{os.getpid()}-{time.monotonic_ns()}.jpg"
    try:
        hecho = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ENCOGE],
            env={**os.environ, "LIV_FOTO": str(ruta), "LIV_SALE": str(sale), "LIV_LADO": str(int(lado))},
            capture_output=True, timeout=60, creationflags=SIN_VENTANA)
        datos = sale.read_bytes() if sale.is_file() else b""
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Fallo(f"No he podido preparar esa imagen ({type(exc).__name__}).", "MIRA_FOTO", 502) from exc
    finally:
        try:
            sale.unlink()
        except OSError:
            pass
    if hecho.returncode != 0 or not datos.startswith(JPEG):
        raise Fallo("No he podido preparar esa imagen: no es de un tipo que Windows sepa abrir.",
                    "MIRA_FOTO", 415)
    return datos


# ───── Una orden ──────────────────────────────────────────────────────────

def ejecuta(orden: str, segundos: int = 60) -> str:
    """Una orden de PowerShell. Solo se llama despues de que TU la apruebes."""
    orden = str(orden or "").strip()
    if not orden:
        raise Fallo("La orden esta vacia.", "ORDEN_VACIA", 400)
    _solo_windows()
    try:
        hecho = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + orden],
            capture_output=True, timeout=segundos, creationflags=SIN_VENTANA)
    except subprocess.TimeoutExpired as exc:
        raise Fallo(f"La orden ha tardado mas de {segundos} segundos y se ha cortado.",
                    "ORDEN_LENTA", 504) from exc
    except OSError as exc:
        raise Fallo(f"No se ha podido lanzar PowerShell ({type(exc).__name__}).",
                    "ORDEN_FALLO", 502) from exc
    sale, queja = _legible_lineas(hecho.stdout), _legible_lineas(hecho.stderr)
    texto = f"codigo de salida {hecho.returncode}\n" + (sale or "(sin salida)")
    if queja:
        texto += "\nERRORES:\n" + queja
    return texto[:4000]


def _legible_lineas(crudo) -> str:
    crudo = crudo or b""
    for como in ("utf-8", "cp1252"):
        try:
            return crudo.decode(como).strip()
        except UnicodeDecodeError:
            continue
    return crudo.decode("latin-1").strip()


# ───── La ventana de LIV ────────────────────────────────────────────────

def al_frente(titulo: str = "LIV") -> bool:
    """Traer la ventana de LIV delante. Lo usa la tecla de llamada."""
    try:
        user32 = ctypes.windll.user32
        firma = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    except (AttributeError, OSError):
        return False
    halladas = []

    def mira(ventana, _):
        largo = user32.GetWindowTextLengthW(ventana)
        if largo and user32.IsWindowVisible(ventana):
            texto = ctypes.create_unicode_buffer(largo + 1)
            user32.GetWindowTextW(ventana, texto, largo + 1)
            if texto.value.startswith(titulo):
                halladas.append(ventana)
                return False
        return True
    try:
        user32.EnumWindows(firma(mira), None)
        for ventana in halladas:
            user32.ShowWindow(ventana, 9)             # SW_RESTORE
            user32.SetForegroundWindow(ventana)
    except OSError:
        return False
    return bool(halladas)
