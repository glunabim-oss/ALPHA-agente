"""Ajusta la cabeza base al retrato.
   1) Busca la postura de la foto: gira la camara hasta que el detector vea en la cabeza 3D el mismo giro que en el retrato.
   2) Encaja escala y sitio, y mide cuanto se separa cada rasgo de la cabeza 3D del mismo rasgo de la foto.
   3) De esas separaciones saca cuanto hay que mover cada vertice (sin cambiar su fondo) y lo guarda."""
import json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np
from scipy.interpolate import RBFInterpolator
import comun
from comun import *
from PIL import Image

# python cabeza.py -- <foto> [nivel]      nivel: la foto es una hoja de diseno, dibujada de frente y sin perspectiva
ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
FOTO = ARGS[0] if ARGS else '/home/user/LIV-agente/ui/rostro.jpg'
NIVEL = 'nivel' in ARGS
comun.ANCHO, comun.ALTO = Image.open(FOTO).size
if NIVEL: comun.DISTANCIA = 12.0
ANCHO, ALTO = comun.ANCHO, comun.ALTO
PY = sys.executable

def rasgos(imagen):
    sal = os.path.join(SALIDA, os.path.basename(imagen).rsplit('.', 1)[0] + '-rasgos.json')
    r = subprocess.run([PY, os.path.join(TALLER, 'guiones', 'rasgos.py'), imagen, sal], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit('el detector no ve una cara en ' + imagen + '\n' + r.stderr[-400:])
    d = json.load(open(sal)); m = np.array(d['matriz'])
    giro = (math.degrees(math.atan2(m[2][1], m[2][2])), math.degrees(math.atan2(-m[2][0], math.hypot(m[2][1], m[2][2]))), math.degrees(math.atan2(m[1][0], m[0][0])))
    return np.array(d['puntos']), np.array(giro)

def centro_cabeza(cuerpo):
    co = np.array([v.co for v in cuerpo.data.vertices])
    def media(grupo):
        g = cuerpo.vertex_groups[grupo].index
        return co[[v.index for v in cuerpo.data.vertices if any(x.group == g for x in v.groups)]].mean(0)
    return (media('helper-l-eye') + media('helper-r-eye')) / 2 + np.array([0, 0.03, -0.02])

def escena_base(desplazo=None):
    cuerpo, s = cuerpo_base()
    if desplazo is not None:
        for v, d in zip(cuerpo.data.vertices, desplazo):
            v.co = Vector(v.co) + Vector(d)
    pon_piezas(cuerpo, s)
    return cuerpo

p_foto, giro_foto = rasgos(FOTO)
print('retrato: cabeceo %.1f guinada %.1f ladeo %.1f' % tuple(giro_foto))

# 1) la postura
cuerpo = escena_base()
centro = centro_cabeza(cuerpo)
if NIVEL:
    giro = np.zeros(3)
    cam = Camara(centro, giro=giro); obj = cam.pon_en_escena(bpy.context.scene)
    foto(bpy.context.scene, os.path.join(SALIDA, 'cabeza-postura.png'))
    q, visto = rasgos(os.path.join(SALIDA, 'cabeza-postura.png'))
    bpy.data.objects.remove(obj)
    print('camara a nivel y a %.0f m; el detector ve en la cabeza 3D el giro %s y en la hoja %s' % (comun.DISTANCIA, visto.round(1), giro_foto.round(1)))
else:
    giro = np.array([giro_foto[0], giro_foto[1], -giro_foto[2]])
    SIGNO = np.array([1, 1, -1])            # el ladeo de la camara va al reves que el que mide el detector
    for vuelta in range(5):
        cam = Camara(centro, giro=giro); obj = cam.pon_en_escena(bpy.context.scene)
        foto(bpy.context.scene, os.path.join(SALIDA, 'cabeza-postura.png'))
        q, visto = rasgos(os.path.join(SALIDA, 'cabeza-postura.png'))
        falta = giro_foto - visto
        print('vuelta', vuelta, 'camara', giro.round(2), 've', visto.round(2), 'falta', falta.round(2))
        bpy.data.objects.remove(obj)
        if np.abs(falta).max() < 0.5:
            break
        giro = giro + SIGNO * falta

# 2) escala y sitio: p = s*q + t, sin los iris (la mirada no es forma)
CARA = np.arange(468)
qm, pm = q[CARA, :2].mean(0), p_foto[CARA, :2].mean(0)
s = float(np.sqrt(((p_foto[CARA, :2] - pm) ** 2).sum() / ((q[CARA, :2] - qm) ** 2).sum()))
t = pm - s * qm
escala = 2650.0 * s
principal = s * np.array([ANCHO / 2, ALTO / 2]) + t
cam = Camara(centro, giro=giro, escala=escala, desplaza=principal - np.array([ANCHO / 2, ALTO / 2]))
obj = cam.pon_en_escena(bpy.context.scene)
foto(bpy.context.scene, os.path.join(SALIDA, 'cabeza-antes.png'))
q, visto = rasgos(os.path.join(SALIDA, 'cabeza-antes.png'))
separa = p_foto[CARA, :2] - q[CARA, :2]
print('escala %.0f px/m, separacion media %.1f px, maxima %.1f px' % (escala, np.linalg.norm(separa, axis=1).mean(), np.linalg.norm(separa, axis=1).max()))

# 3) cuanto se mueve cada vertice. Primero la forma general, con todos los rasgos; luego, dos retoques
#    solo de ojos, cejas, nariz y boca, que no tocan el contorno. Lejos de la cara (craneo, orejas) solo
#    llega el cambio de proporciones, que es liso: asi nada se abolla.
OVALO = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
DENTRO = np.setdiff1d(CARA, OVALO)
OJOS = [33, 133, 246, 161, 160, 159, 158, 157, 173, 7, 163, 144, 145, 153, 154, 155, 263, 362, 466, 388, 387, 386, 385, 384, 398, 249, 390, 373, 374, 380, 381, 382]
BOCA = [61, 291, 0, 17, 13, 14, 37, 267, 84, 314, 78, 308]
from scipy.spatial import cKDTree
der, arr, _ = cam.ejes()
blando = lambda a, b, x: np.clip((x - a) / (b - a), 0, 1) ** 2 * (3 - 2 * np.clip((x - a) / (b - a), 0, 1))
co0 = np.array([v.co for v in cuerpo.data.vertices])
uv0, fondo0 = cam.proyecta(co0)
v_barbilla = int(np.argmin(np.abs(uv0[:, 0] - q[152, 0]) + np.abs(uv0[:, 1] - q[152, 1]) + (fondo0 - fondo0.min()) * 2000 / comun.DISTANCIA * 1.5)); barbilla = co0[v_barbilla][2]
peso = blando(barbilla - 0.085, barbilla - 0.02, co0[:, 2])          # la cabeza entera; el cuello, de menos a mas; los hombros, nada
desplazo = np.zeros_like(co0)
def aplica(d_px, fondo):
    return (d_px[:, :1] * der[None] - d_px[:, 1:] * arr[None]) * (fondo / cam.f)[:, None] * peso[:, None]
def mide(desplazo, etiqueta):
    global cuerpo
    cuerpo = escena_base(desplazo)
    cam.pon_en_escena(bpy.context.scene)
    foto(bpy.context.scene, os.path.join(SALIDA, 'cabeza-despues.png'))
    q, visto = rasgos(os.path.join(SALIDA, 'cabeza-despues.png'))
    separa = p_foto[CARA, :2] - q[CARA, :2]; queda = np.linalg.norm(separa, axis=1)
    print('%s: separacion media %.2f px, maxima %.1f; en los ojos %.2f, en la boca %.2f; giro que se ve %s' % (
        etiqueta, queda.mean(), queda.max(), queda[OJOS].mean(), queda[BOCA].mean(), visto.round(1)))
    return q, separa
# la forma general
PX = np.ptp(p_foto[CARA, 0]) / 380.0            # las medidas en pixeles que siguen se pensaron para una cara de 380 px de ancho
uv, fondo = cam.proyecta(co0)
X = np.c_[q[CARA, :2], np.ones(len(CARA))]
afin = np.linalg.lstsq(X, separa, rcond=None)[0]
d_afin = np.c_[uv, np.ones(len(uv))] @ afin
d_tps = RBFInterpolator(q[CARA, :2], separa, kernel='thin_plate_spline', smoothing=2.0 * PX * PX)(uv)
cerca = blando(70 * PX, 20 * PX, cKDTree(q[CARA, :2]).query(uv)[0])[:, None]
d_px = cerca * d_tps + (1 - cerca) * d_afin
print('cambio de proporciones: ancho x%.3f, alto x%.3f' % (1 + afin[0, 0], 1 + afin[1, 1]))
desplazo += aplica(d_px, fondo)
q, separa = mide(desplazo, 'forma general')
# los retoques de los rasgos
for pasada in range(2):
    uv, fondo = cam.proyecta(co0 + desplazo)
    campo = RBFInterpolator(q[DENTRO, :2], separa[DENTRO], kernel='gaussian', epsilon=1 / (22.0 * PX), smoothing=0.5, degree=-1)
    d_px = campo(uv)
    norma = np.linalg.norm(d_px, axis=1, keepdims=True)
    d_px = d_px * np.minimum(1, 7.0 * PX / np.maximum(norma, 1e-6)) * blando(45 * PX, 12 * PX, cKDTree(q[DENTRO, :2]).query(uv)[0])[:, None]
    desplazo += aplica(d_px, fondo)
    q, separa = mide(desplazo, 'retoque %d' % (pasada + 1))
print('barbilla a %.3f m; se mueve, de media en la cara, %.1f mm; lo mas, %.1f mm' % (
    barbilla, 1000 * np.linalg.norm(desplazo[peso > 0.9], axis=1).mean(), 1000 * np.linalg.norm(desplazo, axis=1).max()))
np.save(os.path.join(SALIDA, 'cabeza-desplazo.npy'), desplazo)
json.dump({'centro': centro.tolist(), 'giro': giro.tolist(), 'escala': escala, 'desplaza': (principal - np.array([ANCHO / 2, ALTO / 2])).tolist(),
           'foto': FOTO, 'barbilla': float(barbilla), 'v_barbilla': v_barbilla, 'distancia': comun.DISTANCIA, 'ancho': ANCHO, 'alto': ALTO}, open(os.path.join(SALIDA, 'cabeza-camara.json'), 'w'), indent=1)

# comprobacion: por donde asoma el ojo de la cabeza 3D, dibujado sobre la foto
sys.path.insert(0, os.path.join(TALLER, 'guiones'))
import piel, cv2
from trama import pinta
K = 4
def fondo_de(objs):
    xy, z = [], []
    for o, g in objs:
        c, _, t, _ = piel.triangulos(o, g); p, zz = cam.proyecta(c); xy.append(p[t] * K); z.append(zz[t])
    xy, z = np.concatenate(xy), np.concatenate(z)
    cerca = (xy[..., 0].max(1) > 0) & (xy[..., 0].min(1) < ANCHO * K) & (xy[..., 1].max(1) > 0) & (xy[..., 1].min(1) < ALTO * K)
    return pinta(xy[cerca], z[cerca][..., None].astype(np.float32), ANCHO * K, ALTO * K, fondo_tri=z[cerca])[2]
ojos_obj = [o for o in bpy.data.objects if 'low-poly' in o.name]
z_cuerpo = fondo_de([(cuerpo, 'body')]); z_ojo = fondo_de([(o, None) for o in ojos_obj])
asoma = (z_ojo < z_cuerpo).astype('uint8')
from PIL import Image
grande = np.asarray(Image.open(FOTO).convert('RGB').resize((ANCHO * K, ALTO * K), Image.LANCZOS)).copy()
borde = cv2.morphologyEx(asoma, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0
grande[borde] = (255, 40, 40)
ox0, ox1 = p_foto[234, 0], p_foto[454, 0]; oy = p_foto[[33, 263], 1].mean(); oh = (ox1 - ox0) * 0.2
Image.fromarray(grande).crop((int(ox0 * K), int((oy - oh) * K), int(ox1 * K), int((oy + oh) * K))).save(os.path.join(SALIDA, 'cabeza-ojos.png'))
from PIL import Image
a, b, c = (Image.open(x).convert('RGB') for x in (FOTO, os.path.join(SALIDA, 'cabeza-antes.png'), os.path.join(SALIDA, 'cabeza-despues.png')))
mezcla = Image.blend(a, c, 0.5)
lado = Image.new('RGB', (ANCHO * 4, ALTO)); [lado.paste(im, (ANCHO * i, 0)) for i, im in enumerate((a, b, c, mezcla))]
lado.save(os.path.join(SALIDA, 'cabeza-ajuste.png'))
