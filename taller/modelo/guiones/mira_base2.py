import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np
bpy.ops.wm.open_mainfile(filepath=sys.argv[1])
print({o.name: (o.type, len(o.data.vertices) if o.type == 'MESH' else '', o.parent.name if o.parent else None, [m.name for m in o.data.materials] if o.type == 'MESH' else '') for o in bpy.data.objects})
c = bpy.data.objects['cuerpo']; co = np.array([v.co for v in c.data.vertices])
for z in (1.36, 1.38, 1.40, 1.42, 1.44, 1.46):
    s = co[(np.abs(co[:, 2] - z) < 0.006) & (np.abs(co[:, 0]) < 0.12)]
    print('z %.2f: x %.3f..%.3f  y %.3f..%.3f  (%d vertices)' % (z, s[:, 0].min(), s[:, 0].max(), s[:, 1].min(), s[:, 1].max(), len(s)))
esq = bpy.data.objects['esqueleto']
for h in ('Hips', 'Spine2', 'Neck', 'Head', 'LeftShoulder', 'LeftArm', 'LeftForeArm', 'LeftHand', 'LeftUpLeg', 'LeftLeg', 'LeftFoot', 'LeftToeBase'):
    b = esq.data.bones['mixamorig:' + h]; print(h, np.array(b.head_local).round(4), '->', np.array(b.tail_local).round(4))
print('grupos del cuerpo:', len(c.vertex_groups), [g.name for g in c.vertex_groups][:8], '; formas:', len(c.data.shape_keys.key_blocks) if c.data.shape_keys else 0)
p = bpy.data.objects['pelo']; pc = np.array([v.co for v in p.data.vertices]); print('pelo x %.3f..%.3f y %.3f..%.3f z %.3f..%.3f' % (pc[:, 0].min(), pc[:, 0].max(), pc[:, 1].min(), pc[:, 1].max(), pc[:, 2].min(), pc[:, 2].max()))
print('cuerpo z %.3f..%.3f; pies y %.3f..%.3f' % (co[:, 2].min(), co[:, 2].max(), co[co[:, 2] < 0.25][:, 1].min(), co[co[:, 2] < 0.25][:, 1].max()))
