"""El servidor MCP de GELA: el motor de ventilacion y ductos de la persona, para LIV.

    gela.get_project_context   que hay en un archivo de proyecto
    gela.list_modules          que sabe calcular este GELA, y que no
    gela.validate_inputs       si los datos estan completos y tienen sentido, sin calcular
    gela.run_calculation       calcular, con el motor de GELA
    gela.preview_report        lo que diria el informe, sin escribir nada
    gela.export_deliverable    escribir la memoria o las tablas (pide permiso en LIV)

Aqui no hay ni una formula: los numeros los da el motor, que es privado y vive en la carpeta de
GELA. Se habla con el por un puente, `puente-liv.cjs`, que esta en esa misma carpeta: LIV le
pasa una pregunta en JSON y el contesta en JSON. Si falta un dato se dice cual, y no se supone.

Tambien vale para otros asistentes: es un servidor MCP normal, por stdio.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from . import archivos, pc
from .errores import Fallo

PLAZO = 110                       # un edificio grande tarda; algo menos de lo que LIV espera (enlaces.llama)
ELEMENTOS = 40                    # de un proyecto grande, los tramos que mas pierden
EXTENSIONES = (".glex", ".gela-project")
UNIDADES = {"airflow": "m3/h", "pressure": "Pa", "velocity": "m/s", "length": "m", "section": "mm",
            "friction": "Pa/m"}
DENSIDAD, VISCOSIDAD = 1.204, 1.5e-5

# Cada dato: que es, su unidad, y entre que valores tiene sentido.
_CAUDAL = ("caudal", "m3/h", 0.1, 500_000)
_LADO = ("mm", 20, 5000)
_AIRE = {"densidad_kg_m3": ("densidad del aire", "kg/m3", 0.5, 2.0),
         "viscosidad_m2_s": ("viscosidad cinemática del aire", "m2/s", 1e-6, 1e-4)}
_SECCION = {"diametro_mm": ("diámetro, si es circular", *_LADO), "ancho_mm": ("ancho, si es rectangular", *_LADO),
            "alto_mm": ("alto, si es rectangular", *_LADO)}
MODULOS: dict[str, dict] = {
    "proyecto": {"para": "abrir un proyecto de GELA y calcularlo entero", "obligados": ("archivo",),
                 "datos": {"archivo": ("ruta del .glex o .gela-project", "", None, None),
                           "presion_requerida": ("true para saber qué presión hace falta en cada extractor", "", None, None),
                           "interior_c": ("temperatura interior, para el tiro térmico", "°C", -30, 60),
                           "exterior_c": ("temperatura exterior, para el tiro térmico", "°C", -40, 60)}},
    "tramo": {"para": "velocidad y pérdida de carga de un tramo recto de ducto",
              "obligados": ("caudal_m3h", "largo_m", "rugosidad_mm"), "seccion": True,
              "datos": {"caudal_m3h": _CAUDAL, "largo_m": ("largo", "m", 0.01, 5000),
                        "rugosidad_mm": ("rugosidad del material", "mm", 0, 10), **_SECCION, **_AIRE}},
    "codo": {"para": "pérdida de carga de un codo", "obligados": ("caudal_m3h", "angulo"), "seccion": True,
             "datos": {"caudal_m3h": _CAUDAL, "angulo": ("ángulo del codo", "grados", 5, 180),
                       "radio_ancho": ("radio de giro partido por el ancho; obligado si es rectangular", "", 0.3, 5),
                       **_SECCION, **_AIRE}},
    "tee": {"para": "pérdidas de paso y de ramal en una Tee circular que junta dos caudales",
            "obligados": ("colector_mm", "ramal_mm", "caudal_paso_m3h", "caudal_ramal_m3h"),
            "datos": {"colector_mm": ("diámetro del colector", *_LADO), "ramal_mm": ("diámetro del ramal", *_LADO),
                      "caudal_paso_m3h": ("caudal que ya viene por el colector", *_CAUDAL[1:]),
                      "caudal_ramal_m3h": ("caudal que entra por el ramal", *_CAUDAL[1:]),
                      "angulo": ("ángulo del ramal; 90 si no se dice", "grados", 15, 90), **_AIRE}},
    "dimensionar": {"para": "la primera sección de una serie comercial que cumple velocidad y pérdida",
                    "obligados": ("caudal_m3h", "rugosidad_mm"),
                    "datos": {"caudal_m3h": _CAUDAL, "rugosidad_mm": ("rugosidad del material", "mm", 0, 10),
                              "velocidad_max_m_s": ("velocidad máxima", "m/s", 0.1, 60),
                              "perdida_max_pa_m": ("pérdida máxima por metro", "Pa/m", 0.001, 200),
                              "forma": ("circular o rectangular", "", None, None),
                              "serie": ("serie de diámetros; las que hay, en list_modules", "", None, None), **_AIRE}},
}
INFORMES = {"memoria": ("la memoria de cálculo en PDF", ".pdf"),
            "comprobacion": ("la tabla de comprobación normativa en CSV", ".csv"),
            "cubicacion": ("la cubicación de ductos en CSV", ".csv")}


# ───── Hablar con el motor ────────────────────────────────────────────────

def _puente(op: str, **datos) -> Any:
    nodo, puente, carpeta = (os.environ.get(c, "") for c in ("LIV_GELA_NODO", "LIV_GELA_PUENTE", "LIV_GELA_CARPETA"))
    if not (nodo and puente and carpeta):
        raise Fallo("Falta decirle a LIV dónde está GELA.", "GELA_SIN", 409)
    try:
        hecho = subprocess.run([nodo, puente, carpeta], input=json.dumps({"op": op, **datos}).encode("utf-8"),
                               capture_output=True, timeout=PLAZO,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        raise Fallo("GELA lleva casi dos minutos calculando y lo he parado.", "GELA_LENTO", 504) from None
    except OSError as exc:
        raise Fallo(f"No he podido arrancar el motor de GELA ({type(exc).__name__}).", "GELA_NODO", 500) from exc
    try:
        dicho = json.loads(hecho.stdout.decode("utf-8"))
    except ValueError:
        porque = " ".join(hecho.stderr.decode("utf-8", "replace").split())[-300:]
        raise Fallo("GELA no ha contestado nada que se entienda. " + porque, "GELA_RARO", 502) from None
    if not isinstance(dicho, dict) or dicho.get("ok") is not True:
        error = (dicho.get("error") if isinstance(dicho, dict) else None) or {}
        raise Fallo(f"GELA dice: {str(error.get('mensaje') or 'error')[:500]} [{error.get('codigo') or '?'}]",
                    "GELA_ERROR", 422)
    return dicho.get("resultado")


def _archivo(dicho) -> Path:
    """El proyecto que se dice, dentro de la carpeta de la persona."""
    texto = str(dicho or "").strip().strip('"')
    if not texto:
        raise Fallo("Falta decir qué proyecto: la ruta del archivo .glex o .gela-project.", "GELA_ARCHIVO", 400)
    ruta = archivos._dentro(Path(os.path.expandvars(texto)).expanduser())
    if ruta.suffix.lower() not in EXTENSIONES:
        raise Fallo("Eso no es un proyecto de GELA: tiene que ser un .glex o un .gela-project.", "GELA_ARCHIVO", 400)
    if not ruta.is_file():
        raise Fallo(f"No encuentro «{ruta.name}».", "GELA_ARCHIVO", 404)
    archivos.baja(ruta)
    return ruta


# ───── Mirar los datos antes de calcular ──────────────────────────────────

def _modulo(dicho) -> str:
    modulo = pc.plano(str(dicho or "")).strip()
    if modulo not in MODULOS:
        raise Fallo(f"GELA no tiene un módulo «{str(dicho)[:60]}». Los que hay: {', '.join(MODULOS)}.", "GELA_MODULO", 404)
    return modulo


def _revisa(modulo: str, datos: dict) -> tuple[dict, list[str], list[str]]:
    """Los datos limpios, lo que falta y lo que no tiene sentido. No supone nada."""
    que = MODULOS[modulo]
    datos = datos if isinstance(datos, dict) else {}
    limpios, faltan, mal = {}, [], []
    for campo in datos:
        if campo not in que["datos"]:
            mal.append(f"«{campo}» no es un dato de este módulo")
    for campo, (nombre, unidad, menos, mas) in que["datos"].items():
        valor = datos.get(campo)
        if valor in (None, ""):
            if campo in que["obligados"]:
                faltan.append(f"{campo}: {nombre}" + (f" ({unidad})" if unidad else ""))
            continue
        if menos is None:
            limpios[campo] = valor
            continue
        if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not math.isfinite(valor):
            mal.append(f"{campo} tiene que ser un número" + (f" en {unidad}" if unidad else ""))
        elif not menos <= valor <= mas:
            mal.append(f"{campo} = {valor:g} {unidad} se sale de lo razonable (de {menos:g} a {mas:g})")
        else:
            limpios[campo] = valor
    if que.get("seccion"):
        redondo, lados = "diametro_mm" in limpios, [c for c in ("ancho_mm", "alto_mm") if c in limpios]
        if redondo and lados:
            mal.append("la sección es circular (diametro_mm) o rectangular (ancho_mm y alto_mm), no las dos cosas")
        elif not redondo and len(lados) < 2 and not any(c in datos for c in ("diametro_mm",)):
            faltan.append("la sección: diametro_mm, o ancho_mm y alto_mm (mm)")
    if modulo == "codo" and "ancho_mm" in limpios and "radio_ancho" not in limpios:
        faltan.append("radio_ancho: radio de giro partido por el ancho")
    if modulo == "dimensionar":
        if not {"velocidad_max_m_s", "perdida_max_pa_m"} & set(limpios):
            faltan.append("un límite: velocidad_max_m_s (m/s), perdida_max_pa_m (Pa/m) o los dos")
        if limpios.get("forma", "circular") not in ("circular", "rectangular"):
            mal.append("forma tiene que ser circular o rectangular")
    if modulo == "proyecto" and ("interior_c" in limpios) != ("exterior_c" in limpios):
        faltan.append("las dos temperaturas, interior_c y exterior_c, o ninguna")
    return limpios, faltan, mal


def _sobre(modulo: str, datos: dict, resultado, estado: str, *, proyecto=None, supuestos=(), avisos=(),
           artefactos=(), version: str = "") -> dict:
    """La forma comun de todo lo que devuelve GELA."""
    crudo = json.dumps({"modulo": modulo, "datos": datos}, ensure_ascii=False, sort_keys=True)
    return {"project_id": proyecto, "module_id": modulo, "engine_version": version or _version(),
            "input_hash": hashlib.sha256(crudo.encode("utf-8")).hexdigest(), "units": UNIDADES, "result": resultado,
            "assumptions": list(supuestos), "warnings": list(avisos), "status": estado,
            "artifact_ids": list(artefactos)}


_VERSION: list[str] = [""]


def _version() -> str:
    if not _VERSION[0]:
        _VERSION[0] = str((_puente("version") or {}).get("motor") or "?")
    return _VERSION[0]


def _redonda(valor):
    """Seis cifras: de sobra para ingenieria, y sin colas de decimales que nadie lee."""
    if isinstance(valor, float):
        return float(f"{valor:.6g}")
    if isinstance(valor, dict):
        return {k: _redonda(v) for k, v in valor.items()}
    return [_redonda(v) for v in valor] if isinstance(valor, list) else valor


def _proyecto(datos: dict) -> tuple[dict, dict]:
    """Un proyecto calculado: el resumen para leer y lo que ha dicho el motor."""
    archivo = _archivo(datos["archivo"])
    pide: dict[str, Any] = {"archivo": str(archivo)}
    if datos.get("presion_requerida") is True:
        pide["presion_requerida"] = True
    if "interior_c" in datos:
        pide["chimenea"] = {"interior_c": datos["interior_c"], "exterior_c": datos["exterior_c"]}
    dicho = _puente("calcular", **pide) or {}
    elementos = [e for e in dicho.get("elementos") or [] if isinstance(e, dict)]
    elementos.sort(key=lambda e: -abs(e.get("perdida_pa") or 0))
    resumen = {k: v for k, v in dicho.items()
               if k not in ("elementos", "avisos", "condiciones", "errores", "sha256_archivo", "huella_calculo")}
    resumen["archivo"] = archivo.name
    resumen["elementos_total"] = len(elementos)
    resumen["elementos_que_mas_pierden"] = [
        {k: v for k, v in e.items() if v not in (None, [], "")} for e in elementos[:ELEMENTOS]]
    if dicho.get("errores"):
        resumen["errores"] = dicho["errores"][:20]
    return _redonda(resumen), dicho


# ───── Las seis herramientas ──────────────────────────────────────────────

def contexto(archivo: str) -> dict:
    resumen, dicho = _proyecto({"archivo": archivo})
    corto = {k: v for k, v in resumen.items() if k != "elementos_que_mas_pierden"}
    return _sobre("proyecto", {"archivo": resumen["archivo"], "sha256": dicho.get("sha256_archivo")}, corto,
                  _estado(dicho), proyecto=dicho.get("proyecto") or resumen["archivo"],
                  supuestos=_supuestos(dicho), avisos=_avisos(dicho))


def modulos() -> dict:
    version = _puente("version") or {}
    return {"engine_version": version.get("motor"), "application_version": version.get("version_aplicacion"),
            "source_hash": version.get("huella_nucleo"), "duct_series": version.get("series") or [], "units": UNIDADES,
            "modules": [{"id": n, "para": m["para"], "obligados": list(m["obligados"])
                         + (["diametro_mm, o ancho_mm y alto_mm"] if m.get("seccion") else []),
                         "datos": {c: " ".join(x for x in (d[0], f"({d[1]})" if d[1] else "") if x)
                                   for c, d in m["datos"].items()}} for n, m in MODULOS.items()],
            "reports": {n: que for n, (que, _ext) in INFORMES.items()}, "not_available": version.get("no_calcula") or []}


def valida(modulo: str, datos: dict) -> dict:
    modulo = _modulo(modulo)
    limpios, faltan, mal = _revisa(modulo, datos)
    if modulo == "proyecto" and "archivo" in limpios:
        try:
            _archivo(limpios["archivo"])
        except Fallo as fallo:
            mal.append(str(fallo))
    return {"module_id": modulo, "valid": not faltan and not mal, "missing": faltan, "invalid": mal,
            "assumptions_if_run": _aire(modulo, limpios)}


def _aire(modulo: str, limpios: dict) -> list[str]:
    if modulo == "proyecto":
        return ["Si el proyecto no declara las condiciones de sus extremos, GELA pone hipótesis de ensayo y las lista."]
    sale = []
    if "densidad_kg_m3" not in limpios:
        sale.append(f"Densidad del aire: {DENSIDAD} kg/m3 (no se ha dicho otra).")
    if "viscosidad_m2_s" not in limpios:
        sale.append(f"Viscosidad cinemática del aire: {VISCOSIDAD:g} m2/s (no se ha dicho otra).")
    if modulo == "tee" and "angulo" not in limpios:
        sale.append("Ángulo del ramal: 90 grados (no se ha dicho otro).")
    return sale


def _estado(dicho: dict) -> str:
    """«preview» si hay resultado. Nunca «verificado»: eso lo firma una persona."""
    return "preview" if dicho.get("estado") in ("CURRENT", "CONVERGED") else "failed"


def _supuestos(dicho: dict) -> list[str]:
    sale = []
    for c in (dicho.get("condiciones") or [])[:30]:
        presion = c.get("presion_pa")
        sale.append(f"{c.get('nombre') or 'extremo'}: {c.get('tipo') or c.get('rol')}"
                    + (f" a {presion:g} Pa" if isinstance(presion, (int, float)) else "")
                    + (f" ({c.get('origen')})" if c.get("origen") else ""))
    return sale


def _avisos(dicho: dict) -> list[str]:
    sale = [str(dicho["calificacion"])] if dicho.get("calificacion") else []
    for a in (dicho.get("avisos") or [])[:20]:
        sale.append(str(a.get("mensaje") or a.get("message") or a) if isinstance(a, dict) else str(a))
    return sale


def calcula(modulo: str, datos: dict) -> dict:
    modulo = _modulo(modulo)
    limpios, faltan, mal = _revisa(modulo, datos)
    if faltan or mal:
        raise Fallo("No se ha calculado nada. " + ("Falta: " + "; ".join(faltan) + ". " if faltan else "")
                    + ("No vale: " + "; ".join(mal) + "." if mal else ""), "GELA_DATOS", 422)
    if modulo == "proyecto":
        resumen, dicho = _proyecto(limpios)
        return _sobre(modulo, {**limpios, "archivo": resumen["archivo"], "sha256": dicho.get("sha256_archivo")}, resumen,
                      _estado(dicho), proyecto=dicho.get("proyecto") or resumen["archivo"],
                      supuestos=_supuestos(dicho), avisos=_avisos(dicho), version=str(dicho.get("motor") or ""))
    completos = {**limpios, "densidad_kg_m3": limpios.get("densidad_kg_m3", DENSIDAD),
                 "viscosidad_m2_s": limpios.get("viscosidad_m2_s", VISCOSIDAD)}
    dicho = _puente(modulo, **completos) or {}
    avisos = [str(a.get("mensaje") or a.get("message") or a) if isinstance(a, dict) else str(a)
              for a in dicho.pop("avisos", None) or []]
    mal_dicho = dicho.get("valido") is False or dicho.get("estado") not in (None, "CONVERGED", "CURRENT", "OK")
    if dicho.get("estimaciones"):
        avisos.append("Algún valor se sale de la tabla del método y es una estimación: " + json.dumps(
            dicho["estimaciones"], ensure_ascii=False)[:400])
    return _sobre(modulo, completos, _redonda(dicho), "failed" if mal_dicho else "preview",
                  supuestos=_aire(modulo, limpios), avisos=avisos)


def informe(archivo: str, tipo: str = "memoria") -> dict:
    tipo = _tipo(tipo)
    ruta = _archivo(archivo)
    dicho = _puente("informe", archivo=str(ruta), tipo=tipo) or {}
    return _sobre("proyecto", {"archivo": ruta.name, "informe": tipo}, _redonda(dicho),
                  "preview" if dicho.get("estado") == "OK" else "failed", proyecto=ruta.name, avisos=_avisos(dicho))


def _tipo(tipo) -> str:
    tipo = pc.plano(str(tipo or "memoria")).strip()
    if tipo not in INFORMES:
        raise Fallo("Los informes que hay: " + ", ".join(INFORMES) + ".", "GELA_INFORME", 404)
    return tipo


def exporta(archivo: str, tipo: str = "memoria", proyectista: str = "") -> dict:
    """Escribe el informe en Documentos\\LIV\\GELA. Nunca encima de otro."""
    tipo = _tipo(tipo)
    ruta = _archivo(archivo)
    carpeta = (pc.carpeta("documentos") or archivos.casa()) / "LIV" / "GELA"
    carpeta.mkdir(parents=True, exist_ok=True)
    base, ext = f"{ruta.stem} - {tipo}", INFORMES[tipo][1]
    salida, n = carpeta / (base + ext), 1
    while salida.exists():
        n += 1
        salida = carpeta / f"{base} ({n}){ext}"
    dicho = _puente("informe", archivo=str(ruta), tipo=tipo, salida=str(salida),
                    fecha=time.strftime("%Y-%m-%d"), proyectista=str(proyectista or "")[:120]) or {}
    if dicho.get("estado") != "OK" or not salida.is_file():
        raise Fallo("No hay informe: el proyecto no tiene un cálculo que valga. "
                    + json.dumps(dicho.get("errores") or [], ensure_ascii=False)[:500], "GELA_INFORME", 422)
    return _sobre("proyecto", {"archivo": ruta.name, "informe": tipo}, {"guardado_en": str(salida)}, "preview",
                  proyecto=ruta.name, artefactos=[str(salida)], avisos=_avisos(dicho))


# ───── El servidor ────────────────────────────────────────────────────────

def servidor():
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.types import ToolAnnotations
    mira, escribe = ToolAnnotations(read_only_hint=True), ToolAnnotations(read_only_hint=False, destructive_hint=False)
    gela = MCPServer("GELA", version="1.0")

    def dice(hace, *args):
        try:
            return json.dumps(hace(*args), ensure_ascii=False)
        except Fallo as fallo:
            # ToolError: con otra clase de error, el servidor se calla el motivo y dice solo que ha fallado.
            raise ToolError(f"{fallo} [{fallo.code}]") from None

    @gela.tool(name="gela.get_project_context", annotations=mira, description=(
        "Abre un proyecto de GELA (.glex o .gela-project) y dice qué es: nombre, estado del cálculo, extractores con "
        "su caudal y su presión, condiciones de los extremos y avisos. No cambia el archivo."))
    def get_project_context(archivo: str) -> str:
        return dice(contexto, archivo)

    @gela.tool(name="gela.list_modules", annotations=mira, description=(
        "Los módulos de cálculo que tiene este GELA, los datos que pide cada uno con sus unidades, los informes que "
        "sabe sacar, y lo que no calcula."))
    def list_modules() -> str:
        return dice(modulos)

    @gela.tool(name="gela.validate_inputs", annotations=mira, description=(
        "Comprueba los datos de un módulo sin calcular: qué falta, qué no tiene sentido y qué se supondría."))
    def validate_inputs(modulo: str, datos: dict[str, Any]) -> str:
        return dice(valida, modulo, datos)

    @gela.tool(name="gela.run_calculation", annotations=mira, description=(
        "Calcula con el motor de GELA. `modulo`: proyecto, tramo, codo, tee o dimensionar; `datos`: los de ese módulo, "
        "con el nombre exacto y la unidad que lleva (caudal_m3h, largo_m, diametro_mm…). Si falta un dato no calcula y "
        "dice cuál. Devuelve resultado, unidades, versión, hipótesis y avisos."))
    def run_calculation(modulo: str, datos: dict[str, Any]) -> str:
        return dice(calcula, modulo, datos)

    @gela.tool(name="gela.preview_report", annotations=mira, description=(
        "Lo que diría un informe de un proyecto, sin escribir nada. `tipo`: memoria, comprobacion o cubicacion."))
    def preview_report(archivo: str, tipo: str = "memoria") -> str:
        return dice(informe, archivo, tipo)

    @gela.tool(name="gela.export_deliverable", annotations=escribe, description=(
        "Escribe un informe de un proyecto en Documentos\\LIV\\GELA: memoria (PDF), comprobacion (CSV) o cubicacion "
        "(CSV). `proyectista`: el nombre que va en la memoria, si la persona lo da. No pisa otro archivo."))
    def export_deliverable(archivo: str, tipo: str = "memoria", proyectista: str = "") -> str:
        return dice(exporta, archivo, tipo, proyectista)
    return gela


def main() -> int:
    for salida in (sys.stdout, sys.stderr):
        try:
            salida.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    servidor().run("stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
