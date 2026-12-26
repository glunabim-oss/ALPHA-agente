"""El traje, cortado por donde lo corta la hoja de diseno: chaqueta de cuello alto hasta la cadera y pantalon recto al tobillo.
   Sale del propio cuerpo (su misma malla, separada unos milimetros), y por eso se dobla con el. La forma exacta (los hombros
   armados, el vuelo del bajo, el ancho de mangas y perneras) se la da despues el sastre, sobre la silueta de la hoja."""
import re
import bpy, bmesh, numpy as np
from mathutils import Vector
import piel

blando = piel.blando
BAJO = 0.978             # donde acaba la chaqueta
PUNO = 0.985             # donde acaba la manga, del codo (0) a la muneca (1)
PERNERA = 0.268          # donde acaba el pantalon
CUELLO_BASE = 1.405      # donde arranca el cuello de la chaqueta
CUELLO_ALTO = 1.455      # hasta donde sube
ESCOTE = 1.414           # hasta donde baja el pico que deja abierto delante
PICO = 0.015             # medio ancho del pico, arriba

def pesos(obj):
    nombres = [g.name for g in obj.vertex_groups]
    W = np.zeros((len(obj.data.vertices), len(nombres)), np.float32)
    for v in obj.data.vertices:
        for g in v.groups: W[v.index, g.group] = g.weight
    return W, nombres

def de_brazo(obj):
    """Cuanto es de cada brazo cada vertice: (izquierdo, derecho)."""
    W, nombres = pesos(obj)
    cols = lambda patron: [i for i, n in enumerate(nombres) if re.search(patron, n)]
    return W[:, cols(r'Left(Arm|ForeArm|Hand)')].sum(1), W[:, cols(r'Right(Arm|ForeArm|Hand)')].sum(1)

def indices(obj, patron):
    return [g.index for g in obj.vertex_groups if re.search(patron, g.name)]

def copia(cuerpo, nombre, mat):
    o = cuerpo.copy(); o.data = cuerpo.data.copy(); o.name = nombre; o.data.name = nombre
    bpy.context.scene.collection.objects.link(o)
    o.shape_key_clear()
    o.data.materials.clear(); o.data.materials.append(mat)
    for p in o.data.polygons: p.material_index = 0
    return o

def corta(bm, caras, punto, normal):
    geom = list({v for f in caras for v in f.verts}) + list({e for f in caras for e in f.edges}) + list(caras)
    bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-6, plane_co=Vector(punto), plane_no=Vector(normal))

def construye(cuerpo, esqueleto, mat_chaqueta, mat_pantalon):
    hueso = lambda n: np.array(esqueleto.data.bones['mixamorig:' + n].head_local)
    BRAZO = {'Left': indices(cuerpo, r'Left(Arm|ForeArm|Hand)'), 'Right': indices(cuerpo, r'Right(Arm|ForeArm|Hand)')}
    BRAZOS = BRAZO['Left'] + BRAZO['Right']
    def peso(v, dv, idx):
        w = v[dv]
        return sum(w.get(i, 0.0) for i in idx)
    cuello_y = lambda z: float(np.interp(z, [hueso('Neck')[2], hueso('Head')[2]], [hueso('Neck')[1], hueso('Head')[1]]))

    # ---- la chaqueta ----
    chaqueta = copia(cuerpo, 'chaqueta', mat_chaqueta)
    bm = bmesh.new(); bm.from_mesh(chaqueta.data); dv = bm.verts.layers.deform.verify()
    corta(bm, [f for f in bm.faces if any(peso(v, dv, BRAZOS) < 0.5 for v in f.verts)], (0, 0, BAJO), (0, 0, 1))
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if peso(v, dv, BRAZOS) < 0.5 and v.co.z < BAJO - 1e-4], context='VERTS')
    for lado in ('Left', 'Right'):
        codo, muneca = hueso(lado + 'ForeArm'), hueso(lado + 'Hand')
        eje = (muneca - codo) / np.linalg.norm(muneca - codo); corte = codo + (muneca - codo) * PUNO
        corta(bm, [f for f in bm.faces if all(peso(v, dv, BRAZO[lado]) >= 0.5 for v in f.verts)], corte, eje)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if peso(v, dv, BRAZO[lado]) >= 0.5 and (np.array(v.co) - corte) @ eje > 1e-4], context='VERTS')
    arriba = lambda v: v.co.z > 1.37 and abs(v.co.x) < 0.11
    corta(bm, [f for f in bm.faces if any(arriba(v) for v in f.verts)], (0, 0, CUELLO_BASE), (0, 0, 1))
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if arriba(v) and v.co.z > CUELLO_BASE + 1e-4], context='VERTS')
    # lisa: sin pezones ni ombligo
    for _ in range(4):
        dentro = [v for v in bm.verts if not v.is_boundary and peso(v, dv, BRAZOS) < 0.5 and v.co.z < 1.36]
        bmesh.ops.smooth_vert(bm, verts=dentro, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    for lado in (1, -1):                 # el pecho: en cada lado, alrededor de lo que mas sobresale, se alisa del todo
        pecho = [v for v in bm.verts if 1.17 < v.co.z < 1.31 and 0.03 < v.co.x * lado < 0.13 and v.co.y < -0.07]
        if not pecho: continue
        punta = min(pecho, key=lambda v: v.co.y).co.copy()
        cerca = [v for v in bm.verts if not v.is_boundary and (v.co - punta).length < 0.034]
        for _ in range(60):
            bmesh.ops.smooth_vert(bm, verts=cerca, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.normal_update()
    for v in bm.verts: v.co += v.normal * 0.005
    # el cuello: el borde de arriba sube, recto, hasta su altura; delante deja un pico abierto
    borde = [e for e in bm.edges if e.is_boundary and all(v.co.z > CUELLO_BASE - 0.006 and abs(v.co.x) < 0.11 for v in e.verts)]
    base = {v: v.co.copy() for e in borde for v in e.verts}
    def alto_en(p):
        if p.y < cuello_y(CUELLO_BASE) - 0.012:
            arriba = CUELLO_ALTO - 0.014 * float(blando(0.045, 0.012, abs(p.x)))          # hacia el centro, el borde baja un poco
            return ESCOTE + (arriba - ESCOTE) * min(1.0, abs(p.x) / PICO)                  # y en el centro se abre el pico, recto
        return CUELLO_ALTO
    delante = [e for e in borde if all(abs(v.co.x) < 0.035 and v.co.y < cuello_y(CUELLO_BASE) - 0.012 for v in e.verts)]
    if delante:                                        # mas puntos delante, para que el pico salga limpio
        bmesh.ops.subdivide_edges(bm, edges=delante, cuts=3)
        borde = [e for e in bm.edges if e.is_boundary and all(v.co.z > CUELLO_BASE - 0.006 and abs(v.co.x) < 0.11 for v in e.verts)]
        base = {v: v.co.copy() for e in borde for v in e.verts}
    for parte in (0.5, 1.0):
        r = bmesh.ops.extrude_edge_only(bm, edges=borde)
        nuevos = [g for g in r['geom'] if isinstance(g, bmesh.types.BMVert)]
        borde = [g for g in r['geom'] if isinstance(g, bmesh.types.BMEdge) and g.is_boundary and all(v in nuevos for v in g.verts)]
        for v in nuevos:
            origen = min(base.values(), key=lambda p: (p.x - v.co.x) ** 2 + (p.y - v.co.y) ** 2)
            v.co.z = origen.z + (alto_en(origen) - origen.z) * parte
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.normal_update(); bm.to_mesh(chaqueta.data); bm.free()

    # ---- el pantalon: sube por debajo de la chaqueta, para que no se abra un hueco al doblarse ----
    pantalon = copia(cuerpo, 'pantalon', mat_pantalon)
    bm = bmesh.new(); bm.from_mesh(pantalon.data); dv = bm.verts.layers.deform.verify()
    tope = BAJO + 0.05
    sin_brazo = [f for f in bm.faces if any(peso(v, dv, BRAZOS) < 0.5 for v in f.verts)]
    corta(bm, sin_brazo, (0, 0, tope), (0, 0, 1))
    corta(bm, [f for f in bm.faces if any(peso(v, dv, BRAZOS) < 0.5 for v in f.verts)], (0, 0, PERNERA), (0, 0, 1))
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if peso(v, dv, BRAZOS) >= 0.5 or v.co.z > tope + 1e-4 or v.co.z < PERNERA - 1e-4], context='VERTS')
    for _ in range(3):
        bmesh.ops.smooth_vert(bm, verts=[v for v in bm.verts if not v.is_boundary and v.co.z > 0.80], factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.normal_update()
    for v in bm.verts: v.co += v.normal * 0.003
    bm.normal_update(); bm.to_mesh(pantalon.data); bm.free()
    for o in (chaqueta, pantalon):
        for p in o.data.polygons: p.use_smooth = True
        o.data.update()
    print('traje: chaqueta %d vertices, pantalon %d' % (len(chaqueta.data.vertices), len(pantalon.data.vertices)))
    return chaqueta, pantalon

def desnuda(cuerpo, esqueleto):
    """Quita del cuerpo lo que el traje y las botas tapan: quedan la cabeza con el cuello y las manos."""
    hueso = lambda n: np.array(esqueleto.data.bones['mixamorig:' + n].head_local)
    BRAZO = {'Left': indices(cuerpo, r'Left(Arm|ForeArm|Hand)'), 'Right': indices(cuerpo, r'Right(Arm|ForeArm|Hand)')}
    bm = bmesh.new(); bm.from_mesh(cuerpo.data); dv = bm.verts.layers.deform.verify()
    cuello_y = lambda z: float(np.interp(z, [hueso('Neck')[2], hueso('Head')[2]], [hueso('Neck')[1], hueso('Head')[1]]))
    def queda(v):
        w = v[dv]
        if abs(v.co.x) < 0.085 and v.co.z > CUELLO_ALTO - 0.03: return True                 # la cabeza y el cuello que asoma sobre la chaqueta
        if abs(v.co.x) < PICO + 0.012 and v.co.z > ESCOTE - 0.03 and v.co.y < cuello_y(v.co.z): return True      # y el que se ve por el pico
        for l in ('Left', 'Right'):
            if sum(w.get(i, 0.0) for i in BRAZO[l]) >= 0.5:
                codo, muneca = hueso(l + 'ForeArm'), hueso(l + 'Hand')
                if (np.array(v.co) - codo) @ (muneca - codo) / ((muneca - codo) @ (muneca - codo)) > PUNO - 0.13: return True
        return False
    antes = len(bm.verts)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not queda(v)], context='VERTS')
    print('cuerpo: de %d vertices quedan %d a la vista (cabeza, cuello y manos)' % (antes, len(bm.verts)))
    bm.to_mesh(cuerpo.data); bm.free(); cuerpo.data.update()
