import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np
from comun import *
from PIL import Image, ImageDraw
cuerpo, s = cuerpo_base()
m = cuerpo.data
co = np.array([v.co for v in m.vertices])
gi = {g.name: g.index for g in cuerpo.vertex_groups}
cuerpo_g = gi['body']
es_cuerpo = np.zeros(len(m.vertices), bool)
for v in m.vertices:
    es_cuerpo[v.index] = any(g.group == cuerpo_g for g in v.groups)
uv = np.array([l.uv[:] for l in m.uv_layers[0].data])
N = 1024
img = Image.new('RGB', (N, N), (20, 20, 20)); d = ImageDraw.Draw(img)
cab = 0
for p in m.polygons:
    vs = list(p.vertices)
    if not es_cuerpo[vs].all():
        continue
    z = co[vs, 2].mean(); y = co[vs, 1].mean()
    pts = [(uv[l][0] * N, (1 - uv[l][1]) * N) for l in p.loop_indices]
    color = (255, 120, 60) if z > 1.40 else (60, 160, 255) if (abs(co[vs, 0].mean()) > 0.33 and z < 1.2) else (90, 90, 90)
    d.polygon(pts, outline=color)
    cab += z > 1.40
img.save(os.path.join(SALIDA, 'uv.png'))
print('caras de cabeza', cab, 'de', len(m.polygons), 'grupos', [n for n in gi if not n.startswith(('joint', 'helper'))][:60])
cab_uv = np.array([uv[l] for p in m.polygons if es_cuerpo[list(p.vertices)].all() and co[list(p.vertices), 2].mean() > 1.40 for l in p.loop_indices])
print('uv de la cabeza: min', cab_uv.min(0).round(3), 'max', cab_uv.max(0).round(3))
import glob
d = s.LocationService.get_user_data()
for f in sorted(glob.glob(d + '/skins/young_caucasian_female/*')): print(os.path.basename(f), os.path.getsize(f) // 1024, 'KB', Image.open(f).size if f.endswith(('.png', '.jpg')) else '')
