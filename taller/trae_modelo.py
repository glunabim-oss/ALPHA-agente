"""Trae a ui/ el modelo de LIV que sale del taller: la malla, sus imagenes y sus dos apuntes.

    python -m taller.trae_modelo <carpeta donde esta el modelo>      (desde la carpeta del programa)

El modelo de LIV se hace fuera de este programa, en Blender. De alli sale una carpeta con:

    liv.glb                  la malla con su esqueleto y las formas de la cara, sin imagenes dentro
    liv-<material>.jpg       la imagen de cada material
    liv-pelo.png             del pelo, lo que lo es y lo que no, visto desde cada lado (sus recortes)
    liv-pelo-<vista>.jpg     y su color visto de frente, de lado y de espaldas
    liv-aspecto.json         la luz con la que se pinta la piel, y si el pelo va por vistas
    liv-postura-hoja.json    la postura de la hoja de diseno (de ahi salen los dedos en reposo)

Esto los copia a ui/ con esos mismos nombres, que son los que sirve nucleo/servidor.py (ARCHIVOS) y
los que pide ui/cuerpo.js. Antes mira que sea un modelo que LIV sabe pintar y mover; si no lo es,
no copia nada y dice por que. Lo mismo se mira en las pruebas sobre lo que ya hay en ui/
(tests/test_cuerpo.py), asi que un modelo que no vale no llega lejos.

Lo que puede cambiar de un modelo a otro sin tocar nada: cuantos puntos tiene, el tamano de las
imagenes, o si el pelo es una cascara o un volumen. Lo que no: los nombres de los archivos, de los
materiales, de los huesos (los de Mixamo) y de las formas de la cara (las 52 de ARKit y los 15
visemas). Un material nuevo necesita su imagen en servidor.ARCHIVOS y en IMAGENES de ui/cuerpo.js.

El pelo puede venir de dos maneras, y lo dice liv-aspecto.json: con "pelo": {"vistas": ["frente", "lado",
"espalda"]} lleva un color por vista (las tres imagenes) y liv-pelo.png son sus recortes; sin ello,
liv-pelo.png es su color, con su transparencia, y las otras tres no se usan (pero han de estar).
"""
from __future__ import annotations

import json
import shutil
import struct
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
UI = RAIZ / "ui"
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from nucleo import servidor  # noqa: E402

MALLA = "liv.glb"
# Lo que es del modelo, de entre lo que sirve la ventana: la malla y todo lo que empieza por «liv-».
SUYOS = tuple(sorted(nombre for nombre, _ in servidor.ARCHIVOS.values()
                     if nombre == MALLA or nombre.startswith("liv-")))
# Los huesos sin los que ui/gestos.js no sabe moverla (LivGestos.HACEN_FALTA; lo vigila tests/cuerpo.test.js).
HUESOS = ("Hips", "Spine", "Spine1", "Spine2", "Neck", "Head",
          "LeftShoulder", "LeftArm", "LeftForeArm", "LeftHand", "LeftHandMiddle1", "LeftHandIndex1", "LeftHandPinky1",
          "RightShoulder", "RightArm", "RightForeArm", "RightHand", "RightHandMiddle1", "RightHandIndex1", "RightHandPinky1")
# Las formas de la cara sin las que no parpadea ni mueve los labios.
FORMAS = ("eyeBlinkLeft", "eyeBlinkRight", "jawOpen",
          "viseme_aa", "viseme_E", "viseme_I", "viseme_O", "viseme_U")
# Las vistas de la hoja de las que el pelo lleva un color cada una (VISTAS de ui/cuerpo.js; lo vigila tests/test_cuerpo.py).
VISTAS = ("frente", "lado", "espalda")
# Comprimida no vale: descomprimir pide wasm, y la ventana no lo admite (servidor.NORMA).
COMPRIMEN = ("KHR_draco_mesh_compression", "EXT_meshopt_compression", "KHR_meshopt_compression")


def lee_glb(ruta: Path) -> dict:
    """Lo que un .glb dice de si mismo (su parte de texto). ValueError si no es un glTF 2 binario."""
    crudo = ruta.read_bytes()
    if len(crudo) < 20 or crudo[:4] != b"glTF":
        raise ValueError("no es un archivo .glb")
    version, _, largo, tipo = struct.unpack_from("<IIII", crudo, 4)
    if version != 2 or tipo != 0x4E4F534A or 20 + largo > len(crudo):
        raise ValueError("no es un glTF 2 binario")
    try:
        dicho = json.loads(crudo[20:20 + largo].decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise ValueError("no se entiende lo que dice de si mismo") from None
    if not isinstance(dicho, dict):
        raise ValueError("no se entiende lo que dice de si mismo")
    return dicho


def sin_prefijo(nombre: str) -> str:
    """El nombre de un hueso de Mixamo, sin su prefijo: «mixamorig:Hips» es «Hips»."""
    nombre = str(nombre or "")
    return nombre[len("mixamorig"):].lstrip(":") if nombre.startswith("mixamorig") else nombre


def pegas(carpeta: Path) -> list[str]:
    """Por que el modelo de esa carpeta no vale. Vacio: vale."""
    carpeta = Path(carpeta)
    out = [f"falta {nombre}" for nombre in SUYOS if not (carpeta / nombre).is_file()]
    if not (carpeta / MALLA).is_file():
        return out
    try:
        g = lee_glb(carpeta / MALLA)
    except (OSError, ValueError) as exc:
        return out + [f"{MALLA}: {exc}"]
    # Dentro no puede llevar imagenes (la ventana no admite imagenes blob:) ni pedir archivos aparte.
    if g.get("images"):
        out.append(f"{MALLA} lleva {len(g['images'])} imagenes dentro: van aparte, una por material")
    if any(b.get("uri") for b in g.get("buffers") or []):
        out.append(f"{MALLA} pide archivos aparte: tiene que ir entero en un solo archivo")
    usa = set(g.get("extensionsRequired") or []) | set(g.get("extensionsUsed") or [])
    for cual in sorted(usa & set(COMPRIMEN)):
        out.append(f"{MALLA} va comprimido ({cual}): la ventana no puede descomprimirlo")
    for cual in sorted(set(g.get("extensionsRequired") or []) - set(COMPRIMEN)):
        out.append(f"{MALLA} exige {cual}, que LIV no usa")
    # El esqueleto y las formas de la cara.
    nodos = g.get("nodes") or []
    huesos = {sin_prefijo(nodos[i].get("name")) for piel in g.get("skins") or [] for i in piel.get("joints") or []
              if isinstance(i, int) and 0 <= i < len(nodos)}
    faltan = [h for h in HUESOS if h not in huesos]
    if faltan:
        out.append(f"{MALLA} no trae los huesos {', '.join(faltan)}")
    formas = set()
    for malla in g.get("meshes") or []:
        formas |= set((malla.get("extras") or {}).get("targetNames") or [])
    faltan = [f for f in FORMAS if f not in formas]
    if faltan:
        out.append(f"{MALLA} no trae las formas de la cara {', '.join(faltan)}")
    # Cada material que se pinta, con su imagen.
    materiales = g.get("materials") or []
    usados = sorted({str(materiales[p["material"]].get("name") or "") for malla in g.get("meshes") or []
                     for p in malla.get("primitives") or []
                     if isinstance(p.get("material"), int) and 0 <= p["material"] < len(materiales)})
    if not usados:
        out.append(f"{MALLA} no tiene materiales")
    for material in usados:
        if not any(f"liv-{material}.{ext}" in SUYOS for ext in ("jpg", "png")):
            out.append(f"el material «{material}» no tiene imagen entre las que sirve la ventana: "
                       "hay que ponerla en servidor.ARCHIVOS y en IMAGENES de ui/cuerpo.js")
    # Los dos apuntes.
    for nombre in ("liv-aspecto.json", "liv-postura-hoja.json"):
        if not (carpeta / nombre).is_file():
            continue
        try:
            dicho = json.loads((carpeta / nombre).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            out.append(f"{nombre} no se entiende")
            continue
        if not isinstance(dicho, dict):
            out.append(f"{nombre} no se entiende")
        elif nombre == "liv-aspecto.json":
            luz = dicho.get("luz")
            if not (isinstance(luz, dict) and all(isinstance(luz.get(k), (int, float)) for k in ("s0", "k"))
                    and isinstance(dicho.get("claridad"), (int, float))):
                out.append(f"{nombre} no dice la luz de la piel (luz.s0, luz.k, claridad)")
            pelo = dicho.get("pelo")
            if pelo is not None and not (isinstance(pelo, dict) and isinstance(pelo.get("vistas"), list)
                                         and sorted(map(str, pelo["vistas"])) == sorted(VISTAS)):
                out.append(f"{nombre} habla del pelo por vistas, pero no de las tres que hay ({', '.join(VISTAS)})")
        elif not all(isinstance(q, list) and len(q) == 4 for q in dicho.values()):
            out.append(f"{nombre} no es un giro [x, y, z, w] por hueso")
    return out


def trae(origen: Path, destino: Path = UI) -> list[str]:
    """Copia el modelo de `origen` a `destino`. Devuelve lo copiado; ValueError, con las pegas, si no vale."""
    origen, destino = Path(origen), Path(destino)
    malas = pegas(origen)
    if malas:
        raise ValueError("\n".join(malas))
    for nombre in SUYOS:
        shutil.copyfile(origen / nombre, destino / nombre)
    return list(SUYOS)


def main(argumentos: list[str]) -> int:
    if len(argumentos) != 1:
        print(__doc__.strip().split("\n\n")[0] + "\n\n    python -m taller.trae_modelo <carpeta donde esta el modelo>")
        return 2
    origen = Path(argumentos[0])
    if not origen.is_dir():
        print(f"No encuentro la carpeta {origen}.")
        return 2
    try:
        copiados = trae(origen)
    except ValueError as exc:
        print("Este modelo no vale, y no he copiado nada:")
        for pega in str(exc).splitlines():
            print("  - " + pega)
        return 1
    g = lee_glb(UI / MALLA)
    puntos = sum(g["accessors"][p["attributes"]["POSITION"]]["count"] for m in g["meshes"] for p in m["primitives"])
    print(f"Copiado a {UI}:")
    for nombre in copiados:
        print(f"  {nombre:24} {(UI / nombre).stat().st_size / 1024:8.0f} KB")
    print(f"El modelo: {puntos} puntos, {len(g['skins'][0]['joints'])} huesos, "
          f"{len(g.get('materials') or [])} materiales.")
    de_mas = sorted(p.name for p in origen.glob("liv-*") if p.name not in SUYOS)
    if de_mas:
        print("En esa carpeta hay ademas, y no se usa: " + ", ".join(de_mas))
    print("Ahora pasa las pruebas: python -E -s -B -m unittest discover -s tests -t .  y  node --test tests/*.test.js")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
