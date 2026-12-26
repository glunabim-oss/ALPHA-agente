"""Coloca la hoja de cabeza sobre el modelo ya ajustado y deja ver como cae.   blender-python prueba_melena.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np, cv2
from comun import *
import sastre, posa, melena, piel
bpy.ops.wm.open_mainfile(filepath=os.path.join(TALLER, 'liv-final.blend'))
o = bpy.data.objects; esq = o['esqueleto']
P = {n: sastre.Prenda(o[n], esq) for n in ('cuerpo', 'pelo', 'chaqueta')}
partes = {n: p.caras() for n, p in P.items()}
C = melena.Cabeza(partes, ver=os.path.join(SALIDA, 'cabeza-registro.png'))
print({v: (round(C.ppm[v], 1), round(float(C.col0[v]), 1), round(float(C.fila0[v]), 1)) for v in melena.VISTAS})
print('grupos del cuerpo:', [g.name for g in o['cuerpo'].vertex_groups if not g.name.startswith('mixamorig')][:40])
co = P['cuerpo'].co
orejas = piel.en_grupo(o['cuerpo'], 'ears') > 0 if 'ears' in o['cuerpo'].vertex_groups else np.zeros(len(co), bool)
for v in melena.VISTAS:
    d = C.img[v].copy()
    for masc, color in ((C.silueta(v, [partes['cuerpo']]), (255, 220, 0)), (C.silueta(v, [partes['pelo']]), (0, 255, 255))):
        b = masc & ~cv2.erode(masc.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool); d[b] = color
    lado_ok = orejas & ((co[:, 0] < 0) if v == 'lado' else np.ones(len(co), bool))
    for x, y in np.round(C.a_hoja(v, co[lado_ok])).astype(int):
        if 0 <= x < d.shape[1] and 0 <= y < d.shape[0]: cv2.circle(d, (int(x), int(y)), 2, (255, 0, 0), -1)
    cv2.imwrite(os.path.join(SALIDA, 'cabeza-registro-%s.png' % v), cv2.cvtColor(d, cv2.COLOR_RGB2BGR))
