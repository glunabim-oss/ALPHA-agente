"""Construye a LIV: cuerpo, cabeza ajustada al retrato, piel, ojos, y lo exporta en GLB."""
import json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np
from PIL import Image
import comun
from comun import *
import piel, pelo, rostro

MODELO = os.path.join(SALIDA, 'modelo'); os.makedirs(MODELO, exist_ok=True)
camara = json.load(open(os.path.join(SALIDA, 'cabeza-camara.json')))
comun.ANCHO, comun.ALTO, comun.DISTANCIA = camara.get('ancho', 576), camara.get('alto', 704), camara.get('distancia', 1.5)
desplazo = np.load(os.path.join(SALIDA, 'cabeza-desplazo.npy'))
FOTO = camara['foto']
aspecto = {}

cuerpo, s = cuerpo_base()
for v, d in zip(cuerpo.data.vertices, desplazo):
    v.co = Vector(v.co) + Vector(d)

# ---- la cabeza, al tamano y a la altura que le da la hoja de cuerpo entero: asi la escala de esa hoja no cambia ----
co = np.array([v.co for v in cuerpo.data.vertices], np.float64)
def media(grupo):
    g = cuerpo.vertex_groups[grupo].index
    return co[[v.index for v in cuerpo.data.vertices if any(x.group == g for x in v.groups)]].mean(0)
ojo_i, ojo_d = media('helper-l-eye'), media('helper-r-eye')
entre_ojos = abs(ojo_i[0] - ojo_d[0]); z_ojos = (ojo_i[2] + ojo_d[2]) / 2; ojos_barbilla = z_ojos - co[camara['v_barbilla']][2]
hoja_f = json.load(open(os.path.join(SALIDA, 'hoja-medidas.json')))['frente']; oh = np.array(hoja_f['ojos'])
k = (oh[1, 0] - oh[0, 0]) / entre_ojos / PPM_HOJA             # con lo que separa los ojos: es en lo que la hoja entera y la de cabeza coinciden (ancho del pelo / ojos: 3.11 y 3.10)
P = np.array([0.0, CUELLO_FONDO + CABEZA_ATRAS, CUELLO_ALTO]); sube = Z_OJOS_HOJA - (P[2] + k * (z_ojos - P[2]))
w = comun._blando(CUELLO_BAJO, CUELLO_ALTO, co[:, 2])[:, None]            # 0 en el cuerpo, 1 en la cabeza
co = co + w * ((k - 1) * (co - P) + np.array([0, 0, sube]))
for v, c in zip(cuerpo.data.vertices, co): v.co = c
camara['escala'] /= k; camara['centro'] = (P + k * (np.array(camara['centro']) - P) + np.array([0, 0, sube])).tolist()
barbilla = float(co[camara['v_barbilla']][2])
medidas = {'ppm': PPM_HOJA, 'z_ojos': Z_OJOS_HOJA, 'entre_ojos': float(k * entre_ojos), 'ojos_barbilla': float(k * ojos_barbilla), 'barbilla': barbilla, 'camara': camara}
json.dump(medidas, open(os.path.join(SALIDA, 'base-medidas.json'), 'w'), indent=1)
print('cabeza: entre ojos %.4f m, de ojos a barbilla %.4f m; para la hoja se escala x%.4f y sube %.1f mm; barbilla a %.4f' % (entre_ojos, ojos_barbilla, k, 1000 * sube, barbilla))

s.FaceService.load_targets(cuerpo, load_microsoft_visemes=False, load_meta_visemes=True, load_arkit_faceunits=True)
esqueleto = s.HumanService.add_builtin_rig(cuerpo, 'mixamo_unity')
piezas = pon_piezas(cuerpo, s, con_piel=False)
bpy.data.objects.remove(piezas.pop('pestanas'))          # las pestanas ya vienen pintadas en la foto
s.FaceService.interpolate_targets(cuerpo)
datos = s.LocationService.get_user_data()

def material(nombre, color=(0.8, 0.8, 0.8)):
    m = bpy.data.materials.new(nombre); m.use_nodes = True
    m.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (*color, 1)
    return m

def viste(obj, *mats):
    obj.data.materials.clear()
    for m in mats: obj.data.materials.append(m)

# ---- la piel: la cabeza con su textura propia, el resto con la general ----
cam = Camara(camara['centro'], giro=camara['giro'], escala=camara['escala'], desplaza=camara['desplaza'])
foto = np.asarray(Image.open(FOTO).convert('RGB'), np.float32) / 255
clases = np.load(os.path.join(SALIDA, os.path.basename(FOTO).rsplit('.', 1)[0] + '-rasgos-clases.npy'))
serie = np.asarray(Image.open(os.path.join(datos, 'skins/young_caucasian_female/young_lightskinned_female_diffuse.png')).convert('RGB'), np.float32) / 255

rostro.coloca_orejas(cuerpo)
boca = rostro.cierra_boca(cuerpo, [piezas['dientes'], piezas['lengua']], cam, foto, ver=os.path.join(SALIDA, 'boca-linea.png')) if camara.get('distancia', 1.5) > 5 else None      # la hoja la tiene cerrada: los labios, juntos en reposo (las formas no cambian)
co, nor, tv, tl, tp, uv = piel.malla(cuerpo)
nor, _ = rostro.normales_de_cantos(cuerpo, piezas['ojos'], boca)            # los cantos de parpados y labios, vueltos hacia delante: asi los pinta la hoja (viste.py deja estas normales en la malla)
es_cuerpo = piel.en_grupo(cuerpo, 'body') > 0
isla = piel.islas(cuerpo)
cara_de = np.array([p.vertices[0] for p in cuerpo.data.polygons])
punta = np.where(es_cuerpo & (co[:, 2] > barbilla + 0.03), co[:, 1], 1e3).argmin()            # la punta de la nariz
isla_cabeza = isla[next(p.index for p in cuerpo.data.polygons if punta in p.vertices)]
de_cabeza = isla == isla_cabeza
print('la isla de la cabeza tiene', int(de_cabeza.sum()), 'caras; la punta de la nariz esta en', co[punta].round(3))
zc = np.array([co[list(p.vertices)][:, 2].min() for p in cuerpo.data.polygons if de_cabeza[p.index] and abs(co[p.vertices[0], 0]) < 0.03 and co[p.vertices[0], 1] < -0.02])
print('la isla de la cabeza baja, por delante, hasta z = %.3f (barbilla %.3f)' % (zc.min(), barbilla))
uvc = uv[np.array([li for p in cuerpo.data.polygons if de_cabeza[p.index] for li in p.loop_indices])]
u0, v0 = uvc.min(0); u1, v1 = uvc.max(0); margen = 0.01
def a_cabeza(x):
    return np.c_[margen + (x[:, 0] - u0) / (u1 - u0) * (1 - 2 * margen), margen + (x[:, 1] - v0) / (v1 - v0) * (1 - 2 * margen)]
capa = cuerpo.data.uv_layers.active.data
uv_viejo = uv.copy()
for p in cuerpo.data.polygons:
    if de_cabeza[p.index]:
        for li in p.loop_indices:
            capa[li].uv = a_cabeza(uv[li][None])[0]
uv = np.array([d.uv[:] for d in capa])
cuero = piel.en_grupo(cuerpo, 'scalp')
orejas = piel.en_grupo(cuerpo, 'ears')
tapa = piel.fondo_de([(cuerpo, 'body'), (piezas['ojos'], None)], cam, foto.shape[1], foto.shape[0])

# la cabeza
NC = 2048
tri = de_cabeza[tp] & es_cuerpo[tv].all(1)
pos, normal, hecho, extra_t = piel.extiende(co, nor, tv[tri], uv[tl[tri]], NC, extra=np.c_[cuero, orejas])
cuero_t, oreja_t = extra_t[..., 0], extra_t[..., 1]
cuero_t = cuero_t * (1 - piel.blando(0.0, 0.02, pos[..., 1]) * (1 - piel.blando(1.484, 1.496, pos[..., 2])))         # por detras, el pelo acaba en la nuca: mas abajo es cuello
xy_viejo = uv_viejo[tl[tri]]
serie_c, _ = piel.pinta(np.stack([uv[tl[tri]][..., 0] * NC, (1 - uv[tl[tri]][..., 1]) * NC], -1), xy_viejo.astype(np.float32), NC, NC)
serie_c = piel.muestrea(serie, np.stack([serie_c[..., 0] * serie.shape[1], (1 - serie_c[..., 1]) * serie.shape[0]], -1))
DE_HOJA = camara.get('distancia', 1.5) > 5            # la cara sale de una hoja de diseno (de frente, luz plana), no de un retrato
if DE_HOJA:
    piel.GIRA = (0.22, 0.5)                             # vale tambien lo que empieza a volverse, y el cuello
    gris = piel.lum(serie)[..., None]; serie = np.repeat(gris, 3, 2)            # de la piel de serie, solo su relieve: el color (palido, malva) lo pone la hoja
    serie_c = np.repeat(piel.lum(serie_c)[..., None], 3, 2)
foto_c, clases_c = piel.piel_bajo_el_pelo(foto, clases, float(np.ptp(cam.proyecta(np.array([[-0.03, camara['centro'][1], z_ojos], [0.03, camara['centro'][1], z_ojos]]))[0][:, 0]) / 0.06)) if DE_HOJA else (foto, clases)
color, peso, de_frente, pelo_encima = piel.proyecta_foto(pos, normal, hecho, cam, foto_c, clases_c, tapa, None if DE_HOJA else barbilla)
a_luz, ganancia, error = piel.ajusta_luz(color, serie_c, peso, de_frente)
print('la luz del retrato: s0 %.3f k %.3f (error medio %.3f); la foto entra en %d puntos' % (*a_luz, error, (peso > 0.5).sum()))
if boca is not None: color, peso = rostro.boca_por_dentro(color, peso, pos, normal, hecho, boca, cam, foto, tapa)          # la raya de la boca, entera
sin_luz = color / np.maximum(piel.luz(de_frente, a_luz), 0.6 if DE_HOJA else 0.5)[..., None]
llevada, medio = piel.lleva_al_tono(serie_c, sin_luz, peso)
if DE_HOJA:             # donde la hoja no llega (las aletas de la nariz, lo de debajo de la mandibula): el color de lo de al lado, por la propia malla, y de la piel de serie solo su relieve
    import proyecta
    vecino, _ = proyecta.por_la_malla(co, tv[tri], uv[tl[tri]], NC, sin_luz.astype(np.float32), np.clip((peso - 0.6) / 0.3, 0, 1).astype(np.float32) * hecho, vueltas=400)
    relieve = piel.lum(serie_c); relieve = np.clip(relieve / np.maximum(piel.cv2.GaussianBlur(relieve, (0, 0), 14), 1e-3), 0.80, 1.08)[..., None]
    junto = (piel.blando(barbilla - 0.05, barbilla - 0.01, pos[..., 2]) * (1 - piel.blando(-0.045, -0.02, pos[..., 1])))[..., None]
    llevada = llevada * (1 - junto) + vecino * relieve * junto
textura = peso[..., None] * sin_luz + (1 - peso[..., None]) * llevada
# sin la luz, la piel pasa de blanca: se guarda mas oscura y el motor le devuelve la claridad
holgura = 0.94 / float(np.percentile(textura[peso > 0.5].max(1), 99.7))
medio = medio * holgura
aspecto['luz'] = {'s0': a_luz[0], 'k': a_luz[1]}; aspecto['claridad'] = 1 / holgura
print('tono de la piel respecto a la de serie', np.round(medio, 3), '; claridad que devuelve el motor %.3f' % (1 / holgura))
textura = np.clip(textura * holgura, 0, 1)
pelo_color = np.array((0.035, 0.07, 0.14))
bajo_pelo = (np.maximum(piel.blando(0.35, 0.9, cuero_t), piel.blando(0.3, 0.7, pelo_encima)) * (1 - piel.blando(0.05, 0.5, oreja_t)))[..., None] * (1 - peso[..., None])
textura = textura * (1 - bajo_pelo) + pelo_color * bajo_pelo
textura, _ = piel.ensancha(textura, hecho, 12)
piel.guarda(textura, os.path.join(MODELO, 'liv-cara.jpg'), 90); piel.guarda(textura, os.path.join(SALIDA, 'base-cara.png'))         # la segunda, para viste.py: le pinta los lados
Image.fromarray((peso * 255).astype('uint8')).save(os.path.join(SALIDA, 'liv-cara-peso.png'))

# el resto del cuerpo: la piel de serie, al tono medio de la cara
NP = 1024
resto, _ = piel.lleva_al_tono(piel.cv2.resize(serie, (NP, NP), interpolation=piel.cv2.INTER_AREA), None, np.zeros((NP, NP), np.float32), medio=medio)
piel.guarda(resto, os.path.join(MODELO, 'liv-piel.jpg'), 88)
m_cara, m_piel = material('cara', tuple(medio * 0.8)), material('piel', tuple(medio * 0.8))
viste(cuerpo, m_piel, m_cara)
for p in cuerpo.data.polygons:
    p.material_index = 1 if de_cabeza[p.index] else 0

# ---- los ojos ----
ojos = piezas['ojos']
oc, _, otv, otl, otp, ouv = piel.malla(ojos)
ojo_serie = np.asarray(Image.open(os.path.join(datos, 'eyes/materials/lightblue_eye.png')).convert('L'), np.float32) / 255
n, marcas, cifras, medios = piel.cv2.connectedComponentsWithStats((ojo_serie < 0.1).astype(np.uint8))
pupilas = sorted((i for i in range(1, n) if 0.1 < medios[i][0] / ojo_serie.shape[1] < 0.85 and 0.1 < medios[i][1] / ojo_serie.shape[0] < 0.85),
                 key=lambda i: -cifras[i, piel.cv2.CC_STAT_AREA])[:2]
centros = [(float(medios[i][0] / ojo_serie.shape[1]), float(medios[i][1] / ojo_serie.shape[0])) for i in pupilas]
radio_serie = float(np.mean([math.sqrt(cifras[i, piel.cv2.CC_STAT_AREA] / math.pi) / ojo_serie.shape[1] for i in pupilas]))
print('ojos: pupilas de serie en', np.round(centros, 3), 'con radio', round(radio_serie, 4))
iris_serie = float(np.mean([math.sqrt(((np.abs(ojo_serie - ojo_serie[int(c[1] * ojo_serie.shape[0]) + 30, int(c[0] * ojo_serie.shape[1])]) < 0.5)
                                               & (np.hypot(*(np.mgrid[0:ojo_serie.shape[0], 0:ojo_serie.shape[1]] - np.array([c[1] * ojo_serie.shape[0], c[0] * ojo_serie.shape[1]])[:, None, None])) < 0.16 * ojo_serie.shape[1])
                                               & (ojo_serie < 0.62)).sum() / math.pi) / ojo_serie.shape[1] for c in centros]))
print('ojos: radio del iris de serie', round(iris_serie, 4))
radios = [0.112, 0.112]             # el iris, casi tan alto como la abertura del ojo, como en el retrato
ras = np.array(json.load(open(os.path.join(SALIDA, os.path.basename(FOTO).rsplit('.', 1)[0] + '-rasgos.json')))['puntos'])[:, :2]
iris_px, blanco_px = [], []
yy, xx = np.mgrid[0:foto.shape[0], 0:foto.shape[1]]
for c, cerco, fuera, dentro in ((468, (469, 470, 471, 472), 33, 133), (473, (474, 475, 476, 477), 263, 362)):
    r = np.linalg.norm(ras[list(cerco)] - ras[c], axis=1).mean(); d = np.hypot(xx - ras[c, 0], yy - ras[c, 1])
    iris_px.append(foto[(d > 0.5 * r) & (d < 0.85 * r) & (np.abs(yy - ras[c, 1]) < 0.45 * r)])            # los lados del iris: arriba lo tapa el parpado
    for esquina in (fuera, dentro):
        q = ras[c] + (ras[esquina] - ras[c]) * 0.62; blanco_px.append(foto[int(q[1]) - 2:int(q[1]) + 3, int(q[0]) - 2:int(q[0]) + 3].reshape(-1, 3))
color_iris = np.median(np.concatenate(iris_px), 0); color_blanco = np.median(np.concatenate(blanco_px), 0)
print('ojos: el iris de la foto', color_iris.round(3), 'y el blanco', color_blanco.round(3))
if DE_HOJA: tex_ojos, _ = rostro.pinta_ojos(ojos, (co, tv[es_cuerpo[tv].all(1)]), cam, foto, ras, ver=os.path.join(SALIDA, 'ojos-ideal.png'))      # los ojos, de la propia hoja (y sus normales, las de la cornea)
else: tex_ojos = piel.pinta_ojos(512, centros, float(np.mean(radios)), color_iris=color_iris, blanco=color_blanco)
piel.guarda(tex_ojos, os.path.join(MODELO, 'liv-ojos.jpg'), 92)
aspecto['luces'] = {'ojos': {'s0': 1.0, 'k': 1.0}}              # los ojos traen su color de la foto: sin mas luz que la sombra del parpado
viste(ojos, material('ojos', (0.8, 0.86, 0.93)))

# ---- dientes y lengua ----
for clave, archivo, tam in (('dientes', 'teeth/teeth_base/teeth.png', 256), ('lengua', 'tongue/tongue01/tongue01_diffuse.png', 128)):
    img = Image.open(os.path.join(datos, archivo)).convert('RGB').resize((tam, tam), Image.LANCZOS)
    img.save(os.path.join(MODELO, 'liv-%s.jpg' % clave), quality=88)
    viste(piezas[clave], material(clave))

# ---- el pelo ----
melena, rgba = pelo.construye(cuerpo, cam, foto, clases, barbilla)
Image.fromarray((rgba * 255 + 0.5).astype('uint8'), 'RGBA').save(os.path.join(MODELO, 'liv-pelo.png'), optimize=True)
viste(melena, material('pelo', (0.05, 0.1, 0.2)))
def cuelga(obj, hueso):
    """El objeto entero va con un solo hueso."""
    obj.parent = esqueleto
    mod = obj.modifiers.new('Armature', 'ARMATURE'); mod.object = esqueleto
    obj.vertex_groups.new(name=hueso).add(list(range(len(obj.data.vertices))), 1.0, 'REPLACE')
cuelga(melena, 'mixamorig:Head')
aspecto['luces']['pelo'] = {'s0': 0.5, 'k': 1.4}

# ---- fuera las ayudas; lo demas (traje, botas, y todo a la medida de la hoja) lo hace viste.py ----
s.ExportService.bake_modifiers_remove_helpers(cuerpo, bake_masks=True, bake_subdiv=False, remove_helpers=True, also_proxy=False)
cuerpo.name = 'cuerpo'; esqueleto.name = 'esqueleto'; melena.name = 'pelo'
for clave, obj in piezas.items(): obj.name = clave
json.dump(aspecto, open(os.path.join(SALIDA, 'base-aspecto.json'), 'w'), indent=1)
np.save(os.path.join(SALIDA, 'base-pelo.npy'), rgba.astype(np.float32))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(TALLER, 'liv-base.blend'))
print('base guardada: cuerpo de %d vertices' % len(cuerpo.data.vertices))
