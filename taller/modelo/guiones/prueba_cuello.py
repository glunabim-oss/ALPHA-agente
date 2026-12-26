"""Prueba del cuello solo: lo cose sobre liv-antes-del-pelo.blend y dice como queda la chaqueta a su alrededor."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np
from comun import *
import sastre, cuello
from mathutils import Vector
from mathutils.bvhtree import BVHTree
bpy.ops.wm.open_mainfile(filepath=os.path.join(TALLER, 'liv-antes-del-pelo.blend'))
o = bpy.data.objects; esq = o['esqueleto']; Ch = sastre.Prenda(o['chaqueta'], esq); Cu = sastre.Prenda(o['cuerpo'], esq)
t = np.linspace(0, 1, 25); print('angulo  punto de la costura (cm)      chaqueta a (mm)   piel, a la altura de la costura/arriba: radio (cm) y el del cuello')
arb = BVHTree.FromPolygons([Vector(p) for p in Ch.co], [tuple(int(x) for x in f) for f in Ch.tv]); arc = BVHTree.FromPolygons([Vector(p) for p in Cu.co], [tuple(int(x) for x in f) for f in Cu.tv])
for q in t:
    p, u, w = cuello.sitio(np.array([q]), np.array([0.0])); p = p[0]; a, u1, w1 = cuello.sitio(np.array([q]), np.array([1.0])); a = a[0]
    n = arb.find_nearest(Vector(p)); d = (np.array(n[0]) - p) * 1000
    eje = np.array([-0.004, -0.02, a[2] - 0.004]); h = a - np.array([0, 0, .004]) - eje; L = np.linalg.norm(h); g = arc.ray_cast(Vector(eje), Vector(h / L), 0.2)
    print('%5.0f  x %6.2f y %6.2f z %7.2f   dx %6.1f dy %6.1f dz %6.1f   piel %s  cuello %.2f' % (np.degrees(np.arctan2(u[0], -w[0])), *(p * 100), *d, '%.2f' % (g[3] * 100) if g[0] is not None else '-', L * 100))
