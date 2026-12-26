import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np
from comun import *
import sastre, cuello, posa, bmesh
bpy.ops.wm.open_mainfile(filepath=os.path.join(TALLER, 'liv-antes-del-pelo.blend'))
o = bpy.data.objects; ch = o['chaqueta']; P = sastre.Prenda(ch, o['esqueleto'])
print(len(P.co), len(P.tv), [m.type for m in ch.modifiers], [g.name for g in ch.vertex_groups][:40])
bm = bmesh.new(); bm.from_mesh(ch.data); bm.verts.ensure_lookup_table()
bor = [e for e in bm.edges if e.is_boundary]; L = [e.calc_length() for e in bm.edges if P.co[e.verts[0].index, 2] > 1.33 and abs(P.co[e.verts[0].index, 0]) < .1]
print('aristas cerca del cuello: %d, largo medio %.1f mm' % (len(L), 1000*np.mean(L)), 'bordes', len(bor))
v = sorted({x.index for e in bor for x in e.verts if P.co[x.index, 2] > 1.33}, key=lambda i: np.arctan2(P.co[i, 0], -P.co[i, 1]-.02))
for i in v[::3]: print(i, (P.co[i]*100).round(2))
