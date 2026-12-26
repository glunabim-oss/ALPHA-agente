"""Viste a LIV como en la hoja de diseno: corta el traje, hace las botas, lo ajusta todo (y el boceto del pelo) a la
   silueta de la hoja, lo pinta con la propia hoja, la peina (talla.py) y lo exporta en GLB.
   python viste.py [hasta]     hasta: 'ajuste' para parar tras ajustar y dejar solo la comparacion de siluetas"""
import json, math, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np, cv2
from PIL import Image
from comun import *
import piel, posa, registro, traje, botas, sastre, proyecta, melena, rostro, manos, cuello, talla

HASTA = sys.argv[1] if len(sys.argv) > 1 else 'todo'
ABRE, DELANTE = (26.75, 27.3), 2.1          # los brazos de la hoja: grados de la vertical (el izquierdo y el derecho: no abren igual), y hacia delante
HOMBROS, CODO = 2.5, 2.45                   # de lado, la manga de la hoja cuelga mas atras (los hombros, echados atras) y el antebrazo va algo mas adelante que el brazo
MODELO = os.path.join(SALIDA, 'modelo'); os.makedirs(MODELO, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=os.path.join(TALLER, 'liv-base.blend'))
o = bpy.data.objects; cuerpo, esq, pelo = o['cuerpo'], o['esqueleto'], o['pelo']
aspecto = json.load(open(os.path.join(SALIDA, 'base-aspecto.json')))
R = registro.Registro()

def material(nombre, color=(0.2, 0.3, 0.5)):
    m = bpy.data.materials.new(nombre); m.use_nodes = True
    m.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (*color, 1)
    return m

def compara(nombre, todo, sin_brazos):
    """Deja en salida/<nombre>.png las siluetas del modelo y de la hoja, una sobre otra: de frente, de lado y de espaldas."""
    trozos = []
    for vista, objs in (('frente', todo), ('lado', sin_brazos), ('espalda', todo)):
        hoja = R.mascara(vista); mm = R.silueta(vista, objs)
        ver = np.full(mm.shape + (3,), 255, np.uint8)
        ver[hoja & ~mm] = (40, 170, 60); ver[mm & ~hoja] = (220, 50, 50); ver[mm & hoja] = (150, 150, 160)
        trozos.append(ver); print('  %s: coinciden %.1f%%' % (vista, 100 * (mm & hoja).sum() / max(1, (mm | hoja).sum())))
    alto = max(t.shape[0] for t in trozos); lienzo = np.full((alto, sum(t.shape[1] for t in trozos) + 40, 3), 255, np.uint8); x = 0
    for t in trozos: lienzo[:t.shape[0], x:x + t.shape[1]] = t; x += t.shape[1] + 20
    Image.fromarray(lienzo).save(os.path.join(SALIDA, nombre + '.png'))

# ---- 1) el traje, cortado del cuerpo; y del cuerpo, fuera lo que queda tapado ----
chaqueta, pantalon = traje.construye(cuerpo, esq, material('chaqueta'), material('pantalon'))
traje.desnuda(cuerpo, esq)

# ---- 2) todo, puesto como en la hoja ----
posa.como_hoja(esq, ABRE, DELANTE, hombros=HOMBROS, codo=CODO)
P_cu, P_pe, P_ch, P_pa = (sastre.Prenda(x, esq) for x in (cuerpo, pelo, chaqueta, pantalon))
bi, bd = traje.de_brazo(chaqueta); cbi, cbd = traje.de_brazo(cuerpo)
torso_ch = (bi + bd) < 0.5; sin_brazo_cu = (cbi + cbd) < 0.5

# ---- 3) la vista de lado: donde cae el cuerpo y donde la cabeza ----
ppm = R.ppm['lado']; hoja_l = R.mascara('lado')
fila = lambda z: int(round(R.med['lado']['suelo'] - (z - R.z_suelo) * ppm))
m = R.silueta('lado', [P_cu.caras(sin_brazo_cu), P_ch.caras(torso_ch), P_pa.caras()])
_, corre = registro.encaja(m, hoja_l, filas=slice(fila(1.30), fila(0.40)))
R.cx['lado'] += corre
nariz = (P_cu.co[:, 2] > 1.490) & (P_cu.co[:, 2] < 1.515)
y_nariz = P_cu.co[nariz, 1].min()
col_nariz = max(np.where(f)[0].max() for f in hoja_l[fila(1.515):fila(1.490)] if f.any())
cx_cabeza = col_nariz + y_nariz * ppm                       # col = cx - y * ppm
print('de lado: el cuerpo cae en la columna %.1f y la cabeza en la %.1f; la cabeza de la hoja se corre %.1f px (%.1f cm)' % (R.cx['lado'], cx_cabeza, R.cx['lado'] - cx_cabeza, 100 * (R.cx['lado'] - cx_cabeza) / ppm))
R.endereza_lado(R.cx['lado'] - cx_cabeza)

m = R.silueta('espalda', [P_cu.caras(), P_ch.caras(), P_pa.caras()])
_, corre_e = registro.encaja(m, R.mascara('espalda'), filas=slice(int(R.med['espalda']['suelo'] - (1.40 - R.z_suelo) * R.ppm['espalda']), int(R.med['espalda']['suelo'] - (0.30 - R.z_suelo) * R.ppm['espalda'])))
R.cx['espalda'] += corre_e
print('de espaldas: la figura de la hoja esta %.1f px (%.1f cm) a un lado de donde se la suponia' % (corre_e, 100 * corre_e / R.ppm['espalda']))

# ---- 4) las botas, del perfil de la hoja ----
frente = R.mascara('frente'); ppf = R.ppm['frente']; fila_f = lambda z: int(round(R.med['frente']['suelo'] - (z - R.z_suelo) * ppf))
def tramos_bota(z):
    t = [ab for ab in registro.tramos(frente[fila_f(z)]) if (ab[1] - ab[0]) > 0.02 * ppf]
    return t if len(t) == 2 else None
t = tramos_bota(R.z_suelo + 0.125)
x_centro = float(np.mean([abs((a + b) / 2 - R.cx['frente']) for a, b in t]) / ppf)
alturas = np.arange(0.085, 0.137, 0.004); anchos = []
for h in alturas:
    t = tramos_bota(R.z_suelo + h); anchos.append(np.mean([b - a for a, b in t]) / ppf if t else np.nan)
anchos = np.array(anchos); vale = np.isfinite(anchos)
ancho_cana = lambda h: float(np.interp(h, alturas[vale], anchos[vale]))
B, paso_b, c0 = botas.perfil(R)
y_talon = (R.cx['lado'] - c0) / ppm
print('botas: eje de la cana en x=%.3f; ancho de la cana de %.3f a %.3f; el talon, en y=%.3f' % (x_centro, anchos[vale].max(), anchos[vale].min(), y_talon))
calzado = botas.construye(R, esq, material('botas', (0.1, 0.12, 0.16)), y_talon, x_centro, ancho_cana)
P_bo = sastre.Prenda(calzado, esq)

# ---- 5) el sastre ----
def figura(lado=False):
    return [P_cu.caras(), P_bo.caras()]
print('antes de ajustar:'); compara('ajuste-0', figura() + [P_pe.caras(), P_ch.caras(), P_pa.caras()], figura(True) + [P_pe.caras(), P_ch.caras(), P_pa.caras()])
# el pelo, primero: asi la cabeza ya tiene su silueta cuando se ajusta el cuello
sastre.de_frente(R, [P_pe], figura() + [P_ch.caras(), P_pa.caras()], 0.05, quien='pelo')
sastre.de_lado(R, [P_pe], figura(True) + [P_ch.caras(), P_pa.caras()], 0.05, quien='pelo')
sastre.de_frente(R, [P_pe], figura() + [P_ch.caras(), P_pa.caras()], 0.03, vueltas=1, quien='pelo')
sastre.despega(P_pe, P_cu.co, P_cu.tv, 0.004, salvo=piel.en_grupo(cuerpo, 'ears') > 0, quien='pelo')
# el traje: de frente (ancho y alto), el grueso de las mangas, y de lado (fondo)
antes = P_ch.co.copy()
sastre.de_frente(R, [P_ch, P_pa], figura() + [P_pe.caras()], 0.045, vueltas=4, quien='traje')
sastre.fondo_de_mangas(P_ch, esq, antes, bi, bd)
P_ch.mueve = np.clip(1 - (bi + bd) * (1 - piel.blando(1.21, 1.29, P_ch.co[:, 2])), 0, 1)        # la manga, solo en el hombro
sastre.de_lado(R, [P_ch, P_pa], figura(True) + [P_pe.caras()], 0.045, quien='traje')
P_ch.mueve = np.ones(len(P_ch.co))
sastre.de_frente(R, [P_ch, P_pa], figura() + [P_pe.caras()], 0.03, vueltas=2, quien='traje')
# las botas: de lado ya salen del perfil; de frente, cada una a su sitio y con su ancho
sastre.de_frente(R, [P_bo], [P_cu.caras(), P_pe.caras(), P_ch.caras(), P_pa.caras()], 0.02, vueltas=2, quien='botas')
# el pantalon, por debajo de la chaqueta, hacia dentro: no asoma
sube = piel.blando(traje.BAJO - 0.012, traje.BAJO + 0.008, P_pa.co[:, 2])
eje_y = float(np.median(P_pa.co[P_pa.co[:, 2] > traje.BAJO, 1])) if (P_pa.co[:, 2] > traje.BAJO).any() else 0.0
P_pa.co[:, 0] *= 1 - 0.07 * sube; P_pa.co[:, 1] = eje_y + (P_pa.co[:, 1] - eje_y) * (1 - 0.07 * sube)
for aro in sastre.aros(P_pa.tv, len(P_pa.co)):
    if P_pa.co[aro, 2].mean() < 0.5: P_pa.co = sastre.remata(P_pa.co, aro, (0, 0, 1))                  # los bajos del pantalon
for aro in sastre.aros(P_ch.tv, len(P_ch.co)):
    if len(aro) < 40 and abs(P_ch.co[aro, 0].mean()) > 0.2: P_ch.co = sastre.remata(P_ch.co, aro, alcance=0.035)                  # y los punos
print('despues de ajustar:'); compara('ajuste-1', figura() + [P_pe.caras(), P_ch.caras(), P_pa.caras()], figura(True) + [P_pe.caras(), P_ch.caras(), P_pa.caras()])
# el cuello, aparte y con la forma de la hoja de cabeza; la chaqueta se corta por su costura y se cose a ella
ob_cuello = cuello.construye(esq, material('cuello', (0.15, 0.22, 0.35))); P_cl = sastre.Prenda(ob_cuello, esq)
for P in (P_pe, P_ch, P_pa, P_bo): P.guarda()
cuello.cose(P_ch, esq); P_ch = sastre.Prenda(chaqueta, esq); bi, bd = traje.de_brazo(chaqueta)
if HASTA == 'ajuste':
    posa.reposo(esq); bpy.ops.wm.save_as_mainfile(filepath=os.path.join(TALLER, 'liv-ajuste.blend')); raise SystemExit(0)

# ---- 6) la pintura: la propia hoja, proyectada ----
for x in (chaqueta, pantalon): piel.aprovecha(x)
partes = {'cuerpo': P_cu.caras(), 'pelo': P_pe.caras(), 'chaqueta': P_ch.caras(), 'pantalon': P_pa.caras(), 'botas': P_bo.caras(), 'cuello': P_cl.caras()}
hoja = proyecta.Hoja(R, partes, brazos=[P_ch.caras((bi + bd) > 0.5)])
def uv_de(P):
    co, nor, tv, tl, tp, uv = piel.malla(P.obj)
    return uv[tl]
for P, nombre, N, mas in ((P_ch, 'chaqueta', 2048, dict(por_dentro=piel.blando(0.55, 0.9, bi + bd))), (P_pa, 'pantalon', 2048, dict(por_dentro=1 - piel.blando(0.80, 0.86, P_pa.co[:, 2]))),
                             (P_bo, 'botas', 1024, dict(sin_piel=False, por_dentro=np.ones(len(P_bo.co))))):
    tex, parte = proyecta.pinta(hoja, P.co, P.tv, uv_de(P), N, **mas)
    piel.guarda(tex, os.path.join(MODELO, 'liv-%s.jpg' % nombre), 90)
    if nombre == 'chaqueta': tex_ch = tex
    print('pintada la textura de %s: la hoja la ensena bien en el %.0f%%; el resto se rellena por la malla' % (nombre, 100 * parte), flush=True)
# las manos, en la textura de la piel: con la hoja (su color, las unas, los nudillos) y sin la luz que luego les pone el motor
piel_base, piel_modelo = os.path.join(SALIDA, 'base-piel.jpg'), os.path.join(MODELO, 'liv-piel.jpg')
if not os.path.exists(piel_base) or os.path.getmtime(piel_modelo) < os.path.getmtime(os.path.join(TALLER, 'liv-base.blend')):
    shutil.copyfile(piel_modelo, piel_base)                  # la piel de serie, tal como la deja la etapa 1: esta etapa la repinta
tex, parte = manos.pinta(hoja, R, cuerpo, P_cu.co, P_ch.caras(bd > 0.5), np.asarray(Image.open(piel_base).convert('RGB'), np.float32) / 255,
                         aspecto['luz'], aspecto['claridad'], ver=os.path.join(SALIDA, 'manos-peso.png'))
tex_piel = tex
# el pelo, con la hoja de cabeza (frente, perfil y nuca en grande)
junta = lambda a, b: (np.concatenate([a[0], b[0]]), np.concatenate([a[1], np.asarray(b[1]) + len(a[0])]))
de_cabeza = {'cuerpo': partes['cuerpo'], 'pelo': partes['pelo'], 'chaqueta': junta(partes['chaqueta'], partes['cuello'])}
C = melena.Cabeza(de_cabeza, ver=os.path.join(SALIDA, 'cabeza-registro.png'))
json.dump({'z_suelo': 0.0, 'vistas': {v: dict(ancho=int(C.m[v].shape[1]), alto=int(C.m[v].shape[0]), cx=float(C.col0[v]), ppm=float(C.ppm[v]), suelo=float(C.fila0[v])) for v in melena.VISTAS}},
          open(os.path.join(SALIDA, 'registro-cabeza.json'), 'w'))            # para retratar la cabeza del modelo a la escala de la hoja de cabeza
# la piel: los lados de la cara, las orejas y el cuello, con la hoja de cabeza de perfil y de espaldas
_, _, tv_c, tl_c, tp_c, uv_c = piel.malla(cuerpo); nor_c = sastre.normales(P_cu.co, tv_c); de_cara = np.array([p.material_index == 1 for p in cuerpo.data.polygons])[tp_c]
tapan = [partes['cuerpo'], de_cabeza['chaqueta']]
base_cara = np.asarray(Image.open(os.path.join(SALIDA, 'base-cara.png')).convert('RGB'), np.float32) / 255; ya = np.asarray(Image.open(os.path.join(SALIDA, 'liv-cara-peso.png')).convert('L'), np.float32) / 255
tono_c = rostro.tono_de_la_cara(base_cara); print('piel: el color del cuello (LAB), %.1f %.1f %.1f' % tuple(tono_c))
tex_cara = rostro.repasa_lados(base_cara, C, tapan, P_cu.co, nor_c, tv_c[de_cara], uv_c[tl_c[de_cara]], aspecto['luz'], aspecto['claridad'], ya, tono=tono_c)
piel.guarda(tex_cara, os.path.join(MODELO, 'liv-cara.jpg'), 90)
alto_c = ~de_cara & (P_cu.co[tv_c][:, :, 2] > 1.36).all(1)
piel.guarda(rostro.repasa_lados(np.asarray(tex_piel, np.float32), C, tapan, P_cu.co, nor_c, tv_c[alto_c], uv_c[tl_c[alto_c]], aspecto['luz'], aspecto['claridad'], tono=tono_c), piel_modelo, 90)
tex_ch, tono = cuello.repasa(tex_ch, hoja, C, P_ch, uv_de(P_ch)); piel.guarda(tex_ch, os.path.join(MODELO, 'liv-chaqueta.jpg'), 90)
piel.guarda(cuello.pinta(C, tono), os.path.join(MODELO, 'liv-cuello.jpg'), 92)
# el pelo de verdad: tallado con las tres vistas de la hoja de cabeza, con sus tarjetas y una textura por vista (talla.py).
# El de hasta aqui era su boceto: una cascara con la que el sastre ha ajustado la silueta y la hoja de cabeza se ha encajado
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(TALLER, 'liv-antes-del-pelo.blend'), copy=True)          # para probar el pelo solo (prueba_talla.py)
pelo = talla.peina(C, {k: de_cabeza[k] for k in ('cuerpo', 'chaqueta')}, piel.en_grupo(cuerpo, 'ears') > 0, pelo, esq, MODELO, ver=os.path.join(SALIDA, 'talla'))
aspecto['pelo'] = talla.aspecto_del_pelo()

# ---- 7) lo que el visor necesita saber del aspecto ----
aspecto['fondo_hoja'] = [float(c) / 255 for c in R.fondo]; aspecto['suelo'] = float(R.z_suelo)
json.dump(aspecto, open(os.path.join(MODELO, 'liv-aspecto.json'), 'w'), indent=1)
postura = {}
for pb in esq.pose.bones:
    q = (pb.matrix @ pb.bone.matrix_local.inverted()).to_quaternion()
    postura[pb.name.replace('mixamorig:', '')] = [q.x, q.z, -q.y, q.w]            # el giro en el espacio del visor (y hacia arriba)
json.dump(postura, open(os.path.join(MODELO, 'liv-postura-hoja.json'), 'w'))
json.dump({'z_suelo': R.z_suelo, 'vistas': {v: dict(ancho=int(R.mascara(v).shape[1]), alto=int(R.mascara(v).shape[0]), cx=float(R.cx[v]), ppm=float(R.ppm[v]),
           suelo=float(R.med[v]['suelo'])) for v in ('frente', 'lado', 'espalda')}}, open(os.path.join(SALIDA, 'registro.json'), 'w'), indent=1)

# ---- 8) a su postura de reposo, y fuera ----
posa.reposo(esq)
rostro.pon_normales(cuerpo)            # las normales con que se pinto la cara (los cantos de parpados y labios)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=os.path.join(MODELO, 'liv.glb'), export_format='GLB', export_morph=True, export_morph_normal=False, export_skins=True,
                          export_animations=False, export_yup=True, export_apply=False, export_image_format='NONE', export_try_sparse_sk=True)
print('glb', os.path.getsize(os.path.join(MODELO, 'liv.glb')) // 1024, 'KB')
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(TALLER, 'liv-final.blend'))
