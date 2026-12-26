"""Las medidas de la hoja de diseno: donde tiene los ojos, la barbilla, la entrepierna, el bajo de la chaqueta, las botas...
   python mide_hoja.py  ->  salida/hoja-medidas.json   (en pixeles de cada vista recortada)"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, cv2
from PIL import Image
import rasgos

SALIDA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'salida')
H = np.load(os.path.join(SALIDA, 'hoja.npz'))

def tramos(fila):
    xs = np.where(fila)[0]
    if not len(xs): return []
    cortes = np.where(np.diff(xs) > 1)[0]
    ini = np.r_[xs[0], xs[cortes + 1]]; fin = np.r_[xs[cortes], xs[-1]]
    return [(int(a), int(b) + 1) for a, b in zip(ini, fin)]

med = {}
for vista in ('frente', 'lado', 'espalda'):
    m = H[vista + '_m']; img = H[vista + '_img']; filas = np.where(m.any(1))[0]
    d = dict(arriba=int(filas[0]), suelo=int(filas[-1]) + 1, alto=int(filas[-1] + 1 - filas[0]), ancho=int(m.shape[1]))
    if vista != 'lado':
        # la entrepierna: la fila mas alta en que se abre un hueco entre las piernas, cerca del centro
        cols = np.where(m[d['arriba'] + int(d['alto'] * 0.40)])[0]; t = tramos(m[d['arriba'] + int(d['alto'] * 0.40)])
        tronco = max(t, key=lambda ab: ab[1] - ab[0]); cx = (tronco[0] + tronco[1]) / 2
        d['centro'] = cx
        for y in range(d['arriba'] + int(d['alto'] * 0.40), d['suelo']):
            if not m[y, int(cx) - 6:int(cx) + 7].all():
                hueco = np.where(~m[y, int(cx) - 40:int(cx) + 40])[0]
                d['entrepierna'] = y; d['entrepierna_x'] = float(int(cx) - 40 + hueco.mean()); break
        # las axilas: a cada lado, la fila mas alta en que el brazo se separa del tronco
        for lado, s in (('izq', 1), ('der', -1)):          # izq: la izquierda de ELLA en la vista de frente (a la derecha de la imagen)
            if vista == 'espalda': s = -s
            for y in range(d['arriba'] + int(d['alto'] * 0.18), d['arriba'] + int(d['alto'] * 0.45)):
                t = tramos(m[y]); tr = [ab for ab in t if ab[0] <= cx < ab[1]]
                if tr and len(t) >= 2 and any((ab[0] - cx) * s > 0 and ab is not tr[0] for ab in t):
                    borde = tr[0][1] if s > 0 else tr[0][0]
                    if abs(borde - cx) < d['alto'] * 0.16:
                        d['axila_' + lado] = (y, int(borde)); break
    med[vista] = d

# ---- la cara, de frente: se amplia la cabeza y se le buscan los rasgos ----
img = H['frente_img']; d = med['frente']
y0, y1 = max(0, d['arriba'] - 10), d['arriba'] + int(d['alto'] * 0.22); x0, x1 = int(d['centro'] - d['alto'] * 0.13), int(d['centro'] + d['alto'] * 0.13)
K = 4
cab = cv2.resize(img[y0:y1, x0:x1], None, fx=K, fy=K, interpolation=cv2.INTER_CUBIC)
ruta = os.path.join(SALIDA, 'hoja-cabeza.png'); Image.fromarray(cab).save(ruta)
r = rasgos.puntos(ruta)
if r is None: raise SystemExit('no se ve la cara de la hoja')
p = r[0][:, :2] / K + (x0, y0)
ojo_d, ojo_i = p[468], p[473]                 # los iris: el de la izquierda de la imagen y el de la derecha
d['ojos'] = [ojo_d.round(2).tolist(), ojo_i.round(2).tolist()]
d['barbilla'] = p[152].round(2).tolist(); d['nariz'] = p[1].round(2).tolist(); d['frente_alta'] = p[10].round(2).tolist()
d['sienes'] = [p[234].round(2).tolist(), p[454].round(2).tolist()]; d['boca'] = ((p[13] + p[14]) / 2).round(2).tolist()
d['rasgos'] = p.round(2).tolist()
m = np.array(r[2]) if r[2] else None
if m is not None:
    import math
    d['giro_cara'] = [round(math.degrees(math.atan2(m[2][1], m[2][2])), 1), round(math.degrees(math.atan2(-m[2][0], math.hypot(m[2][1], m[2][2]))), 1), round(math.degrees(math.atan2(m[1][0], m[0][0])), 1)]
json.dump(med, open(os.path.join(SALIDA, 'hoja-medidas.json'), 'w'))
for k, v in med.items(): print(k, {a: b for a, b in v.items() if a != 'rasgos'})
f = med['frente']; ojos_y = (f['ojos'][0][1] + f['ojos'][1][1]) / 2
print('de frente, en partes del alto: ojos %.4f barbilla %.4f entrepierna %.4f; entre ojos %.1f px; sienes %.1f px; ojos-entrepierna %.1f px' % (
    (ojos_y - f['arriba']) / f['alto'], (f['barbilla'][1] - f['arriba']) / f['alto'], (f['entrepierna'] - f['arriba']) / f['alto'],
    f['ojos'][1][0] - f['ojos'][0][0], f['sienes'][1][0] - f['sienes'][0][0], f['entrepierna'] - ojos_y))
