import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np
from comun import *
import piel
bpy.ops.wm.open_mainfile(filepath=os.path.join(TALLER, 'liv.blend'))
ojos = next(o for o in bpy.data.objects if 'low-poly' in o.name)
oc, _, otv, otl, otp, ouv = piel.malla(ojos)
m = ojos.data
print('vertices', len(m.vertices), 'caras', len(m.polygons))
uv_de = {}
for l in m.loops: uv_de.setdefault(l.vertex_index, set()).add(tuple(np.round(ouv[l.index], 4)))
mios = np.nonzero(oc[:, 0] > 0)[0]
c = oc[mios].mean(0); print('centro del globo', c.round(4), 'radio medio', np.linalg.norm(oc[mios] - c, axis=1).mean().round(4))
orden = mios[np.argsort(oc[mios, 1])]
for i in orden:
    d = oc[i] - c
    print(i, 'y %.4f' % oc[i, 1], 'lateral %.4f' % np.hypot(d[0], d[2]), 'angulo al frente %.1f' % np.degrees(np.arccos(np.clip(-d[1] / np.linalg.norm(d), -1, 1))), 'uv', sorted(uv_de[i]))
