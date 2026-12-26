"""Compara la silueta del modelo, puesto como en la hoja, con la de la hoja: de frente y de lado.
   blender: python compara.py <archivo.blend> <salida.png> [abre] [delante]"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np, cv2
from PIL import Image
from comun import *
import posa

def siluetas(objs, ppm, alto_px, margen=40):
    """De frente (x, z) y de lado (y, z): mascaras con el suelo en la ultima fila y el eje en el centro."""
    res = {}
    for vista, eje, signo, ancho_m in (('frente', 0, 1, 1.5), ('lado', 1, -1, 0.9)):
        W = int(ancho_m*ppm); m = np.zeros((alto_px + margen, W), np.uint8)
        for co, tv in objs:
            p = np.stack([W/2 + signo*co[:, eje]*ppm, alto_px + margen - co[:, 2]*ppm], 1)
            for t in np.round(p[tv]).astype(np.int32): cv2.fillConvexPoly(m, t, 1)
        res[vista] = m.astype(bool)
    return res

def encaja(hoja, modelo, tope=90):
    """La hoja, movida a un lado lo que haga falta para que coincida lo mas posible con el modelo."""
    mejor = (-1, 0)
    for dx in range(-tope, tope + 1, 2):
        h = np.roll(hoja, dx, 1); k = (h & modelo).sum()/max(1, (h | modelo).sum())
        if k > mejor[0]: mejor = (k, dx)
    return np.roll(hoja, mejor[1], 1), mejor[0]

def compara(esq, mallas, abre, delante, H=None):
    H = H if H is not None else np.load(os.path.join(SALIDA, 'hoja.npz'))
    posa.como_hoja(esq, abre, delante)
    objs = [posa.posada(o)[:2] for o in mallas]
    alto = max(co[:, 2].max() for co, _ in objs); suelo = min(co[:, 2].min() for co, _ in objs)
    res = {}
    for vista in ('frente', 'lado'):
        ms = H[vista + '_m']; filas = np.where(ms.any(1))[0]; h_px = filas[-1] + 1 - filas[0]
        ppm = h_px/(alto - suelo)
        mm = siluetas([(co - [0, 0, suelo], tv) for co, tv in objs], ppm, h_px)[vista]
        lienzo = np.zeros(mm.shape, bool); rec = ms[filas[0]:filas[-1] + 1]; cols = np.where(rec.any(0))[0]
        x0 = int(round(mm.shape[1]/2 - (cols[0] + cols[-1])/2)); y0 = mm.shape[0] - h_px
        xa, xb = max(0, x0), min(mm.shape[1], x0 + rec.shape[1]); lienzo[y0:, xa:xb] = rec[:, xa - x0:xb - x0]
        lienzo, k = encaja(lienzo, mm)
        res[vista] = (lienzo, mm, k, ppm)
    return res, alto - suelo

if __name__ == '__main__':
    ruta, salida = sys.argv[1], sys.argv[2]
    bpy.ops.wm.open_mainfile(filepath=ruta)
    esq = next(o for o in bpy.data.objects if o.type == 'ARMATURE'); mallas = [o for o in bpy.data.objects if o.type == 'MESH']
    H = np.load(os.path.join(SALIDA, 'hoja.npz'))
    if len(sys.argv) > 3: pruebas = [(float(sys.argv[3]), float(sys.argv[4]))]
    else: pruebas = [(a, d) for a in (21, 23, 25) for d in (8, 14)]
    mejor = None
    for abre, delante in pruebas:
        res, alto = compara(esq, mallas, abre, delante, H)
        nota = res['frente'][2] + res['lado'][2]
        print('abre %g delante %g: de frente %.1f%%, de lado %.1f%%' % (abre, delante, 100*res['frente'][2], 100*res['lado'][2]), flush=True)
        if mejor is None or nota > mejor[0]: mejor = (nota, abre, delante, res, alto)
    _, abre, delante, res, alto = mejor
    hojas = []
    for vista in ('frente', 'lado'):
        lienzo, mm, k, ppm = res[vista]
        ver = np.full(mm.shape + (3,), 255, np.uint8)
        ver[lienzo & ~mm] = (40, 170, 60); ver[mm & ~lienzo] = (220, 50, 50); ver[mm & lienzo] = (150, 150, 160)
        hojas.append(ver); np.save(os.path.join(SALIDA, 'compara-%s.npy' % vista), np.stack([lienzo, mm]))
    alto_px = max(h.shape[0] for h in hojas)
    junta = np.full((alto_px, sum(h.shape[1] for h in hojas) + 20, 3), 255, np.uint8); x = 0
    for h in hojas: junta[:h.shape[0], x:x + h.shape[1]] = h; x += h.shape[1] + 20
    Image.fromarray(junta).save(salida)
    print('mejor: abre %g, delante %g; modelo de %.3f m' % (abre, delante, alto))
