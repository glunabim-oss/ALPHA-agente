"""Probar de una pasada todo lo que solo se puede probar en tu PC.

LIV se escribe en Linux y vive en Windows, y la API de Claude solo se puede
llamar con tu clave. Lo que falla en esos dos sitios no lo ve ninguna prueba
automatica. Esto lo prueba todo seguido y NO se para en el primer fallo: un
fallo tapado por el anterior es lo que convierte veinte minutos en un dia.

Las llamadas a Claude van por el mismo camino que usa LIV al conversar: si
aqui pasan, la peticion de verdad esta bien hecha.
"""
from __future__ import annotations

import platform
import sys
import time

from . import (VERSION, correo, herramientas, limpia, llaves, lugar, nube, pc, programas, registro, tablero, tecla,
               tiempo, ventana, vozpro)
from .agente import Agente
from .errores import Fallo


class Paso:
    def __init__(self, nombre, bien, detalle="", segundos=0.0):
        self.nombre, self.bien, self.detalle, self.segundos = nombre, bien, detalle, segundos

    def dato(self):
        return {"que": self.nombre, "bien": self.bien, "detalle": self.detalle[:500],
                "segundos": round(self.segundos, 1)}


def prueba(nombre, trabajo) -> Paso:
    """Una comprobacion, sin dejar que tumbe a las que vienen detras."""
    empezo = time.monotonic()
    try:
        bien, detalle = trabajo()
    except Fallo as fallo:
        bien, detalle = False, f"{fallo} [{fallo.code}]"
    except Exception as exc:                      # noqa: BLE001
        bien, detalle = False, f"{type(exc).__name__}: {exc}"
    return Paso(nombre, bien, " ".join(str(detalle).split()), time.monotonic() - empezo)


def _turno(pregunta, **kw):
    """Un turno de verdad contra Claude. Devuelve (lo que dijo, lo que paso, el coste)."""
    visto = []
    fin = Agente(**kw).turno(pregunta, visto.append)
    return fin["dijo"], visto, fin


def sistema():
    return True, f"{platform.platform()} · Python {sys.version.split()[0]} · LIV {VERSION}"


SIN_TARJETA = "este PC no tiene tarjeta NVIDIA: el oido usa el procesador y la voz es la de Windows"


def equipo():
    """Que PC ha reconocido y que le va bien."""
    from . import maquina
    visto = maquina.mira()
    quiere = maquina.plan(visto)
    falta = maquina.estado()["falta"]
    detalle = maquina.texto(visto) + " -> " + quiere["frase"]
    if falta:
        # Se dice, pero no es un fallo: es lo que PREPARAR_VOZ.cmd instalaria.
        detalle += " · sin instalar: " + ", ".join(falta) + " (PREPARAR_VOZ.cmd)"
    return True, detalle


def tarjeta():
    """Cuanta memoria queda en la grafica, despues de cerrar lo que quedo abierto de antes."""
    cerrados = limpia.huerfanos()
    antes = f"cerrados {cerrados} motores viejos · " if cerrados else ""
    hay = limpia.grafica()
    if hay is None:
        # No es un fallo: LIV funciona sin ella, con el procesador y la voz de Windows.
        return True, antes + SIN_TARJETA
    texto = antes + f"{hay['libre']} MB libres de {hay['total']} (en uso {hay['usada']})"
    # La voz pide unos 3,5 GB y el oido mediano 1,5.
    if hay["libre"] < 5200:
        return False, texto + " · poco sitio para la voz y el oido: cierra lo que use la grafica"
    return True, texto


def paquete():
    if not nube.paquete_listo():
        return False, "No esta instalado. Abre INICIAR_LIV.cmd con internet: lo instala solo."
    return True, "anthropic " + nube._sdk().__version__


def _pdf_minimo(frase: str) -> bytes:
    """Un PDF de una pagina con una frase, hecho a mano: para probar el lector sin depender de nada."""
    dibujo = f"BT /F1 18 Tf 72 720 Td ({frase}) Tj ET".encode("ascii")
    piezas = [b"<< /Type /Catalog /Pages 2 0 R >>",
              b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
              b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
              b"/Resources << /Font << /F1 5 0 R >> >> >>",
              b"<< /Length " + str(len(dibujo)).encode() + b" >>\nstream\n" + dibujo + b"\nendstream",
              b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    cuerpo, sitios = b"%PDF-1.4\n", []
    for n, pieza in enumerate(piezas, 1):
        sitios.append(len(cuerpo))
        cuerpo += str(n).encode() + b" 0 obj\n" + pieza + b"\nendobj\n"
    tabla = len(cuerpo)
    cuerpo += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % sitio for sitio in sitios)
    return cuerpo + b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n" + str(tabla).encode() + b"\n%%EOF\n"


def lector():
    """Que el lector de PDF esta y saca el texto de un PDF de verdad."""
    from . import documentos
    if not documentos.pdf_listo():
        return False, "No esta instalado. Abre INICIAR_LIV.cmd con internet: lo instala solo."
    lugar.CAPTURAS.mkdir(parents=True, exist_ok=True)
    ruta = lugar.CAPTURAS / "prueba-lector.pdf"
    try:
        ruta.write_bytes(_pdf_minimo("LIV lee este PDF"))
        leido = documentos.lee(ruta)
    finally:
        try:
            ruta.unlink()
        except OSError:
            pass
    if "LIV lee este PDF" not in leido:
        return False, "Esta instalado pero no ha sacado el texto de un PDF de prueba."
    import pypdf
    return True, "pypdf " + pypdf.__version__


def clave():
    if not nube.hay_clave():
        return False, "No hay clave. Abre LIV y pegala en la pantalla."
    return True, "guardada"


def contesta():
    dijo, _, fin = _turno("Responde solo con la palabra: listo.", catalogo=(), internet=False)
    return bool(dijo), f"dijo «{dijo[:40]}» · {fin['segundos']} s · {fin['usd']:.4f} $"


def catalogo():
    """Con las trece herramientas declaradas: si la API rechaza alguna, sale aqui."""
    dijo, visto, fin = _turno("¿Qué avisos tengo puestos? Míralo con tu herramienta.")
    hechas = [e["ve"] for e in visto if e["t"] == "accion" and e["ok"]]
    if "avisos puestos" not in hechas:
        return False, f"no uso la herramienta. Dijo: «{dijo[:80]}»"
    return True, f"uso «avisos puestos» y dijo «{dijo[:50]}» · {fin['segundos']} s · {fin['usd']:.4f} $"


def cache():
    """La segunda vuelta debe leer de cache lo que ya se envio: es donde esta el ahorro."""
    agente = Agente()
    agente.turno("Di solo: uno.", lambda e: None)
    usos = []
    original = agente._pide

    def espia(al_texto):
        final = original(al_texto)
        usos.append(nube.coste(getattr(final, "usage", None), agente.modelo))
        return final
    agente._pide = espia
    agente.turno("Di solo: dos.", lambda e: None)
    leido = usos[-1]["cache"]
    if not leido:
        return False, "la segunda vuelta no leyo nada de cache: cada turno se paga entero"
    return True, f"{leido} tokens leidos de cache en la segunda vuelta"


def internet():
    dijo, _, fin = _turno("Busca en internet qué tiempo hace hoy en Madrid y dilo en una frase.",
                          catalogo=())
    return bool(dijo), f"dijo «{dijo[:70]}» · {fin['segundos']} s · {fin['usd']:.4f} $"


def pantalla():
    png = pc.captura()
    return True, f"{len(png) // 1024} KB"


def mira():
    solo = tuple(h for h in herramientas.CATALOGO if h.nombre == "ver_pantalla")
    dijo, visto, fin = _turno("Mira mi pantalla y dime en cinco palabras qué ves.",
                              catalogo=solo, internet=False)
    if not any(e["t"] == "accion" and e["ok"] for e in visto):
        return False, f"no llego a mirar. Dijo: «{dijo[:80]}»"
    return bool(dijo), f"dijo «{dijo[:70]}» · {fin['segundos']} s · {fin['usd']:.4f} $"


def teclas():
    pc.tecla("subir_volumen")
    pc.tecla("bajar_volumen")
    return True, "subir y bajar volumen responden"


def paneles():
    """Lo que ensenan los paneles de la ventana: que este PC se deja medir.

    De las ventanas abiertas solo se cuenta cuantas hay: sus titulos no van al informe.
    """
    tablero.sistema()
    time.sleep(0.6)                               # el procesador y la red son diferencias entre dos lecturas
    visto = tablero.sistema()
    grafica = visto.get("grafica")
    for _ in range(12):                           # la grafica se mide aparte, y la primera vez tarda
        if grafica or tablero.VIVO.sin_grafica:
            break
        time.sleep(0.5)
        grafica = tablero.grafica()
    partes = []
    if "cpu" in visto:
        partes.append(f"procesador {visto['cpu']:.0f} %")
    if "mem" in visto:
        partes.append(f"memoria {visto['mem']['usada']} de {visto['mem']['total']} GB")
    if grafica:
        partes.append(f"grafica {grafica.get('uso', '?')} % y {grafica['usada']} de {grafica['total']} GB")
    else:
        partes.append("grafica sin lectura (no es NVIDIA o no contesta)")
    if "disco" in visto:
        partes.append(f"disco {visto['disco']['letra']} {visto['disco']['libre']} GB libres de {visto['disco']['total']}")
    partes.append(f"red {visto['red']['baja']} B/s de bajada y {visto['red']['sube']} de subida"
                  if "red" in visto else "red sin lectura")
    ventanas = tablero.ventanas()
    partes.append("ventanas: solo en Windows" if ventanas is None else
                  f"{ventanas['cuantas']} ventanas abiertas" if ventanas["ver"] else "ventanas: ocultas por ti")
    falta = [nombre for nombre in ("cpu", "mem", "disco") if nombre not in visto]
    return not falta, " · ".join(partes) + (f" · NO SE PUDO MEDIR: {', '.join(falta)}" if falta else "")


def carpetas():
    """Si LIV llega a tus carpetas y a OneDrive. Ni nombres ni rutas van al informe."""
    suyas, documentos = pc.nubes(), pc.carpeta("documentos")
    if documentos is None:
        dicho = "no encuentro Documentos"
    elif any(nube in documentos.resolve().parents for nube in suyas):
        dicho = "Documentos esta en OneDrive"
    else:
        dicho = "Documentos esta en este PC"
    if suyas:
        dicho += f" · OneDrive: {len(suyas)} dentro de tu carpeta de usuario, LIV entra"
    elif pc.nube_fuera():
        return False, dicho + " · OneDrive esta fuera de tu carpeta de usuario: LIV no entra ahi"
    else:
        dicho += " · no hay OneDrive"
    return documentos is not None, dicho


def el_tiempo():
    """El panel del tiempo. Solo pregunta si hay ciudad puesta, y la ciudad no va al informe."""
    donde = tiempo.sitio()
    if not donde:
        return True, "sin ciudad puesta: no se le pide nada a nadie"
    visto = tiempo.de_pronostico(tiempo.pronostico(donde["lat"], donde["lon"]))
    if visto is None:
        return False, "Open-Meteo ha contestado algo que no entiendo"
    return True, (f"Open-Meteo contesta: {visto['grados']} grados, {visto['dice'] or 'sin descripcion'}"
                  f" · {len(visto['dias'])} dias de pronostico")


def llamada():
    puesta = tecla.pon(lambda: None)
    estado = tecla.estado()
    tecla.quita()
    return puesta, estado["dicha"] if puesta else estado["porque"]


def navegador():
    hallado = ventana.navegador()
    return (True, str(hallado)) if hallado else (False, "No encuentro Edge ni Chrome.")


def oido_puesto():
    from sentidos import voice
    if not voice.audio_ready():
        return False, "No esta instalado. Ejecuta ACTIVAR_AUDIO.cmd."
    return True, "instalado: " + ", ".join(voice.ears_here())


def oido_va():
    from sentidos import voice
    hecho = voice.probe_voice()
    return True, "transcribe en " + str(hecho.get("device"))


def voz_puesta():
    from sentidos import voice
    if not voice.speak_ready():
        if limpia.grafica() is None:
            return True, "no instalada, y sin tarjeta NVIDIA no hace falta: habla con la voz de Windows"
        return False, "No esta instalada. Ejecuta ACTIVAR_VOZ_NATURAL.cmd."
    return True, "instalada"


def voz_va():
    from pathlib import Path
    from sentidos import voice
    if not voice.speak_ready() and limpia.grafica() is None:
        return True, "no se prueba: sin la voz natural, habla la ventana con la voz de Windows"
    try:
        hecho = voice.say("Hola. Soy LIV y ya puedo hablar.")
        if not hecho:
            return False, voice.speak_state()["why"] or "No ha salido audio."
        peso = Path(hecho["wav"]).stat().st_size
        return True, f"{hecho.get('seconds')} s de audio, {peso // 1024} KB, en {hecho.get('where')}"
    finally:
        voice.stop_speaking()


def voz_pro():
    """La voz profesional, con una frase de verdad: lo que tarda es lo que se espera al hablar."""
    if not vozpro.hay_clave():
        return True, "no puesta: es opcional y de pago (boton «voz» de la pantalla)"
    cual = vozpro.estado()
    empieza = time.monotonic()
    audio = vozpro.prueba()                       # si falla lanza un Fallo, con el motivo del servicio
    tarda = time.monotonic() - empieza
    return True, (f"{cual['nombre']} · {cual['modelo'] or 'modelo por defecto'} · una frase en "
                  f"{tarda:.1f} s, {len(audio) // 1024} KB")


def el_correo():
    """El correo. Solo si hay cuenta puesta: entra a leer y a enviar, sin leer ni enviar nada.
    Ni la direccion ni el servidor van al informe: solo el codigo de lo que falle."""
    if not correo.estado()["puesta"]:
        return True, "sin cuenta puesta: es opcional (boton «correo» de la pantalla)"
    try:
        return True, correo.comprueba()
    except Fallo as fallo:
        return False, f"no entra [{fallo.code}]: pulsa «correo» en la pantalla y pon la cuenta otra vez"


def conexiones():
    """Los programas que la persona haya conectado: que cada uno contesta. No cambia nada en ellos."""
    puestas = [p for p in programas.CONECTA if llaves.lee(p.id).get("puesta") is True]
    if not puestas:
        return True, "ninguna puesta: es opcional (pestaña «Conexiones»)"
    dichos, bien = [], True
    try:
        for p in puestas:
            try:
                programas._prueba(p)
                dichos.append(p.nombre + (": su conector va, pero el programa esta cerrado"
                                          if llaves.lee(p.id).get("cerrado") else ": bien"))
            except Fallo as fallo:
                bien = False
                dichos.append(f"{p.nombre}: no entra [{fallo.code}]")
    finally:
        programas.cierra()
    return bien, " · ".join(dichos)


# El orden importa: primero lo barato y lo que lo demas necesita. Asi un informe
# cortado a medias ya dice algo.
PASOS = (
    ("Sistema", sistema),
    ("Equipo reconocido", equipo),
    ("Memoria de la grafica", tarjeta),
    ("Paquete de Claude", paquete),
    ("Lector de PDF", lector),
    ("Clave de Claude", clave),
    ("Claude contesta", contesta),
    ("Claude usa herramientas", catalogo),
    ("La cache ahorra", cache),
    ("Buscar en internet", internet),
    ("Captura de pantalla", pantalla),
    ("Claude ve la pantalla", mira),
    ("Teclas de medios", teclas),
    ("Paneles de la ventana", paneles),
    ("Tus carpetas", carpetas),
    ("El tiempo", el_tiempo),
    ("El correo", el_correo),
    ("Programas conectados", conexiones),
    ("Tecla de llamada", llamada),
    ("Ventana (navegador)", navegador),
    ("Oido instalado", oido_puesto),
    ("Oido transcribiendo", oido_va),
    ("Voz instalada", voz_puesta),
    ("Voz hablando", voz_va),
    ("Voz profesional", voz_pro),
)


def todo(solo=None) -> list[Paso]:
    return [prueba(nombre, trabajo) for nombre, trabajo in PASOS if not solo or nombre in solo]


def texto(pasos) -> str:
    lineas = ["COMPROBACION DE LIV  ·  " + time.strftime("%d/%m/%Y %H:%M"), ""]
    mal = [p for p in pasos if not p.bien]
    for p in pasos:
        lineas.append(("  BIEN  " if p.bien else "  MAL   ") + p.nombre.ljust(26) + p.detalle[:170])
    lineas += ["", f"{len(pasos) - len(mal)} de {len(pasos)} bien.",
               f"Gasto de LIV este mes, segun su cuenta: {nube.gasto()['usd']:.4f} $"]
    if mal:
        lineas += ["", "Lo que no funciona:"] + [f"  - {p.nombre}: {p.detalle[:400]}" for p in mal]
    despues = limpia.grafica()
    if despues:
        lineas += ["", f"Grafica al terminar: {despues['libre']} MB libres de {despues['total']}."]
    lineas += turnos()
    return "\n".join(lineas)


def turnos(cuantos: int = 12) -> list[str]:
    """Los ultimos turnos de verdad: que oyo, que dijo y cuanto tardo cada parte."""
    hechos = registro.ultimos(cuantos)
    if not hechos:
        return []
    seg = lambda v: "-" if v is None else f"{v:.1f}"          # noqa: E731
    lineas = ["", "ULTIMOS TURNOS (segundos: audio / entender / pensar / voz / total)"]
    for t in hechos:
        if t.get("fluida_cuenta"):
            # Lo que costo una conversacion fluida, y de que: los minutos de linea y el modelo.
            ve = lambda v: "?" if v is None else v                    # noqa: E731
            fin = str(t.get("fin") or "")
            lineas.append(f"  {str(t.get('cuando', ''))[11:]}  fluida {str(t.get('modelo', '?')).replace('claude-', ''):11}"
                          f" {t.get('segundos', 0)} s costo {ve(t.get('creditos'))} creditos"
                          f" (linea {ve(t.get('linea'))}, modelo {ve(t.get('del_modelo'))})"
                          f"  hablo sin que le dijeran nada: {t.get('sola', 0)}" + (f"  ·  fin: {fin}" if fin else ""))
            continue
        if t.get("fluida"):
            # Una conversacion fluida entera: lo que importa es si se la pudo cortar.
            lineas.append(f"  {str(t.get('cuando', ''))[11:]}  fluida {str(t.get('modelo', '?')).replace('claude-', ''):11}"
                          f" {t.get('segundos', 0)} s por la via {t.get('via', '?')}"
                          f"  cortes {t.get('cortes', 0)}  a mano {t.get('manos', 0)}"
                          f"  bajo la voz {t.get('bajadas', 0)} (en falso {t.get('falsas', 0)})")
            # Si la ventana no consigue medir su sonido, la boca va a compas y no con la voz.
            sonido = "" if "mide" not in t else "  ·  su sonido: " + (
                f"medido (en silencio baja a {t.get('suelo', 0)})" if t["mide"] else "SIN MEDIR")
            lineas.append(f"      microfono mientras ella habla: fondo {t.get('fondo', 0)}, pico {t.get('pico', 0)}"
                          f"  ·  voz encima segun ElevenLabs: {t.get('vad', 0)}{sonido}")
            if t.get("voz"):
                # Con que voz hablo: en modo expresivo interpreta lo que se le escribe (una risa, un tono).
                lineas.append(f"      voz: {t['voz']}  ·  " + ("en modo expresivo" if t.get("viva") else "sin modo expresivo"))
            continue
        oido, voz = t.get("oido_estado") or {}, t.get("voz_estado") or {}
        lineas.append(f"  {str(t.get('cuando', ''))[11:]}  {t.get('modelo', '?').replace('claude-', ''):11}"
                      f" {seg(t.get('audio'))} / {seg(t.get('oido'))} / {seg(t.get('piensa'))}"
                      f" / {seg(t.get('voz'))} / {seg(t.get('total'))}"
                      f"  oido {oido.get('cual', '?')}@{oido.get('donde') or '?'}"
                      f"  voz {'natural' if voz.get('instalada') else 'windows'}@{voz.get('donde') or '?'}"
                      + (f"  FALLO {t['fallo']}" if t.get("fallo") else ""))
        if t.get("oyo"):
            lineas.append(f"      oyo:  {t['oyo']}")
        if t.get("dijo"):
            lineas.append(f"      dijo: {t['dijo']}")
        frases = t.get("frases") or []
        if frases:
            lineas.append("      voz, frase a frase: " + "  ".join(
                f"{f.get('s')}s{'' if f.get('ok') else ' FALLO'}" for f in frases))
        porque = voz.get("porque")
        if porque:
            lineas.append(f"      la voz dijo: {porque}")
    return lineas


def main() -> int:
    pasos = todo()
    informe = texto(pasos)
    try:
        print(informe)
    except UnicodeEncodeError:                    # una consola que no pinta tildes
        print(informe.encode("ascii", "replace").decode("ascii"))
    destino = lugar.AGENTE / "comprobacion.json"
    try:
        lugar.guarda(destino, {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                               "pasos": [p.dato() for p in pasos]})
        print("\nGuardado en", destino)
    except OSError as exc:
        print("\nNo se ha podido guardar el informe:", type(exc).__name__)
    return 0 if all(p.bien for p in pasos) else 1


if __name__ == "__main__":
    sys.exit(main())
