"""Las mismas medidas de la hoja, tomadas en el modelo."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np
from comun import *
bpy.ops.wm.open_mainfile(filepath=sys.argv[1])
o = {x.name: x for x in bpy.data.objects}
print(sorted(o))
def co(n): return np.array([v.co for v in o[n].data.vertices])
ojos = co(next(n for n in o if 'low-poly' in n or 'eye' in n.lower() or n.startswith('ojos')))
izq, der = ojos[ojos[:, 0] > 0], ojos[ojos[:, 0] < 0]
print('ojos: izq', izq.mean(0).round(4), 'der', der.mean(0).round(4), 'entre pupilas %.4f' % (izq[:, 0].mean() - der[:, 0].mean()))
pant = co('pantalon'); print('entrepierna z %.4f' % pant[np.abs(pant[:, 0]) < 0.012][:, 2].min(), '; pantalon de z %.3f a %.3f' % (pant[:, 2].min(), pant[:, 2].max()))
cuerpo = co(next(n for n in o if o[n].type == 'MESH' and len(o[n].data.vertices) > 5000))
print('cuerpo: z de %.4f a %.4f; ancho de cabeza %.4f' % (cuerpo[:, 2].min(), cuerpo[:, 2].max(), np.ptp(cuerpo[cuerpo[:, 2] > 1.5][:, 0])))
for n in ('pelo', 'botas', 'chaqueta'):
    c = co(n); print(n, 'x %.3f..%.3f y %.3f..%.3f z %.3f..%.3f' % (c[:, 0].min(), c[:, 0].max(), c[:, 1].min(), c[:, 1].max(), c[:, 2].min(), c[:, 2].max()))
esq = next(x for x in bpy.data.objects if x.type == 'ARMATURE')
for h in ('Hips', 'Spine', 'Spine1', 'Spine2', 'Neck', 'Head', 'LeftShoulder', 'LeftArm', 'LeftForeArm', 'LeftHand', 'LeftHandMiddle1', 'LeftUpLeg', 'LeftLeg', 'LeftFoot', 'LeftToeBase'):
    b = esq.data.bones['mixamorig:' + h]; print(h, np.array(b.head_local).round(4), '->', np.array(b.tail_local).round(4))
