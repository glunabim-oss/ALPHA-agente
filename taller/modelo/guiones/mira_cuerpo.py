import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np
from comun import *
import piel
bpy.ops.wm.open_mainfile(filepath=os.path.join(TALLER, 'liv.blend'))
esq = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
cuerpo = next(o for o in bpy.data.objects if o.type == 'MESH' and 'body' in o.vertex_groups and 'scalp' in o.vertex_groups)
print('objetos', [(o.name, o.type) for o in bpy.data.objects])
for n in ('Hips', 'Spine', 'Spine1', 'Spine2', 'Neck', 'Head', 'LeftShoulder', 'LeftArm', 'LeftForeArm', 'LeftHand', 'LeftUpLeg', 'LeftLeg', 'LeftFoot', 'LeftToeBase', 'LeftBreast'):
    b = esq.data.bones['mixamorig:' + n]
    print('%-14s cabeza %s cola %s' % (n, np.round(b.head_local, 3), np.round(b.tail_local, 3)))
co = np.array([v.co for v in cuerpo.data.vertices]); es = piel.en_grupo(cuerpo, 'body') > 0
c = co[es]
for z in (1.44, 1.42, 1.40, 1.38, 1.36, 1.30, 1.20, 1.10, 1.00, 0.95, 0.90, 0.85, 0.80):
    f = c[(np.abs(c[:, 2] - z) < 0.008) & (np.abs(c[:, 0]) < 0.22)]
    t = f[np.abs(f[:, 0]) < 0.16]
    print('z %.2f: x %.3f..%.3f, y %.3f..%.3f (n=%d)' % (z, t[:, 0].min(), t[:, 0].max(), t[:, 1].min(), t[:, 1].max(), len(t)))
print('grupos', [g.name for g in cuerpo.vertex_groups if 'mixamo' in g.name][:80])
