"""Prueba de proporciones: el cuerpo base, puesto como en la hoja, sobre la silueta de la hoja (con la cabeza en su sitio).
   python prueba_cuerpo.py <salida.png> [json talla] [abre] [delante]"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np, cv2
from PIL import Image
from comun import *
import posa, registro

salida = sys.argv[1]; talla = json.loads(sys.argv[2]) if len(sys.argv) > 2 else None
abre = float(sys.argv[3]) if len(sys.argv) > 3 else 23.0; delante = float(sys.argv[4]) if len(sys.argv) > 4 else 8.0
cuerpo, s = cuerpo_base(talla)
desplazo = np.load(os.path.join(SALIDA, 'cabeza-desplazo.npy'))
for v, d in zip(cuerpo.data.vertices, desplazo): v.co = Vector(v.co) + Vector(d)
esq = s.HumanService.add_builtin_rig(cuerpo, 'mixamo_unity')
g = cuerpo.vertex_groups['body'].index
es_cuerpo = np.array([any(x.group == g for x in v.groups) for v in cuerpo.data.vertices])
R = registro.Registro()
posa.como_hoja(esq, abre, delante)
co, tv, _ = posa.posada(cuerpo)
tv = tv[es_cuerpo[tv].all(1)]
junta = []
for vista in ('frente', 'lado'):
    hoja = R.mascara(vista); mm = R.silueta(vista, [(co, tv)])
    if vista == 'lado':
        mm, dx = registro.encaja(mm, hoja, filas=slice(int(hoja.shape[0] * 0.25), int(hoja.shape[0] * 0.80))); print('de lado, el modelo se corre', dx, 'px')
    ver = np.full(mm.shape + (3,), 255, np.uint8)
    ver[hoja & ~mm] = (40, 170, 60); ver[mm & ~hoja] = (220, 50, 50); ver[mm & hoja] = (150, 150, 160)
    if vista == 'frente':
        for h in ('LeftArm', 'LeftForeArm', 'LeftHand', 'RightArm', 'RightForeArm', 'RightHand', 'LeftUpLeg', 'LeftLeg', 'LeftFoot', 'RightUpLeg', 'RightLeg', 'RightFoot', 'Neck', 'Head', 'Hips'):
            p = esq.pose.bones['mixamorig:' + h].matrix.to_translation(); c, f = R.a_hoja('frente', np.array([p]))[0]
            cv2.circle(ver, (int(round(c)), int(round(f))), 5, (255, 200, 0), -1); cv2.circle(ver, (int(round(c)), int(round(f))), 5, (0, 0, 0), 1)
    junta.append(ver)
    print(vista, 'coinciden %.1f%%' % (100 * (mm & hoja).sum() / max(1, (mm | hoja).sum())))
alto = max(j.shape[0] for j in junta); lienzo = np.full((alto, sum(j.shape[1] for j in junta) + 20, 3), 255, np.uint8); x = 0
for j in junta: lienzo[:j.shape[0], x:x + j.shape[1]] = j; x += j.shape[1] + 20
Image.fromarray(lienzo).save(salida)
# las medidas, en metros del modelo
m = R.silueta('frente', [(co, tv)]); med = registro.medidas(m)
h = registro.medidas(R.mascara('frente'))
fila_a_z = lambda f: R.z_ojos - (f - R.fila_ojos) / R.ppm['frente']
for k in ('entrepierna', 'axila_izq', 'axila_der', 'suelo', 'arriba', 'mano_izq', 'mano_der'):
    if k in med and k in h:
        a, b = med[k], h[k]
        print('%-12s modelo z %.3f (x %s)   hoja z %.3f (x %s)' % (k, fila_a_z(a[0]), '%.3f' % ((a[1] - R.cx['frente']) / R.ppm['frente']) if a[1] is not None else '-', fila_a_z(b[0]), '%.3f' % ((b[1] - R.cx['frente']) / R.ppm['frente']) if b[1] is not None else '-'))
print('huesos:', {h_: np.array(esq.pose.bones['mixamorig:' + h_].matrix.to_translation()).round(3).tolist() for h_ in ('LeftArm', 'LeftForeArm', 'LeftHand', 'LeftUpLeg', 'LeftLeg', 'LeftFoot')})
