"""El perfil y la oreja del modelo junto a los de la hoja de cabeza, a la misma escala.   blender-python prueba_perfil.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np, cv2
from comun import *
import sastre, melena, piel
from trama import pinta as pinta_tri
bpy.ops.wm.open_mainfile(filepath=os.path.join(TALLER, 'liv-final.blend'))
o = bpy.data.objects; esq = o['esqueleto']
P = {n: sastre.Prenda(o[n], esq) for n in ('cuerpo', 'pelo', 'chaqueta')}
partes = {n: p.caras() for n, p in P.items()}
C = melena.Cabeza(partes)
co, tv = partes['cuerpo']; nor = sastre.normales(co, tv)
for v, eje_fondo, signo_fondo in (('lado', 0, 1), ('frente', 1, 1)):
    img = C.img[v]; H, W = img.shape[:2]
    xy = C.a_hoja(v, co)[tv]; z = (signo_fondo * co[:, eje_fondo])[tv]
    cerca = (co[tv][:, :, 2] > 1.40).all(1) & (xy[..., 0].min(1) < W) & (xy[..., 0].max(1) > 0)
    luz = np.clip(-signo_fondo * nor[:, eje_fondo], 0, 1)[tv][..., None] * 0.75 + 0.25
    sombra, hecho, zb = pinta_tri(xy[cerca], luz[cerca].astype(np.float32), W, H, fondo_tri=z[cerca])
    gris = np.where(hecho[..., None], np.repeat(sombra, 3, 2) * 255, 60).astype(np.uint8)
    junto = np.hstack([img, gris])
    for f in range(0, H, 100):
        cv2.line(junto, (0, f), (junto.shape[1], f), (255, 255, 0), 1); cv2.putText(junto, str(f), (4, f + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 1)
    for c in range(0, W, 100):
        for dx in (0, W): cv2.line(junto, (c + dx, 0), (c + dx, H), (255, 255, 0), 1)
    cv2.imwrite(os.path.join(SALIDA, 'perfil-%s.png' % v), cv2.cvtColor(junto, cv2.COLOR_RGB2BGR))
ojo = np.array([[-0.031, -0.08, 1.5437]]); print('el ojo derecho del modelo cae, de lado, en', C.a_hoja('lado', ojo).round(1))
