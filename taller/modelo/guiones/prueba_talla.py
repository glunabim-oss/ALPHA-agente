"""Prueba del pelo tallado sobre el modelo ya vestido (liv-final.blend): lo talla, lo pinta y deja un modelo de
   prueba en salida/modelo-talla para retratarlo.     python prueba_talla.py [solo]   (solo: nada mas que tallar)"""
import os, shutil, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np, cv2
from PIL import Image
from comun import *
import sastre, posa, melena, piel, talla
SOLO = len(sys.argv) > 1 and sys.argv[-1] == 'solo'
bpy.ops.wm.open_mainfile(filepath=os.path.join(TALLER, 'liv-final.blend'))
o = bpy.data.objects; esq = o['esqueleto']; viejo = o['pelo']
P = {n: sastre.Prenda(o[n], esq) for n in ('cuerpo', 'pelo', 'chaqueta')}
partes = {n: p.caras() for n, p in P.items()}
C = melena.Cabeza(partes)
orejas = piel.en_grupo(o['cuerpo'], 'ears') > 0
sin_pelo = {k: partes[k] for k in ('cuerpo', 'chaqueta')}
t0 = time.time()
F, e, R, V = talla.talla(C, sin_pelo, orejas, ver=os.path.join(SALIDA, 'talla-vistas.png'))
print('tallado en %.0f s; rejilla' % (time.time() - t0), R.n, flush=True); t0 = time.time()
v, t = talla.malla(F, e, R)
print('malla: %d vertices, %d triangulos, en %.0f s' % (len(v), len(t), time.time() - t0), flush=True)
if SOLO: raise SystemExit(0)
material = viejo.data.materials[0]; malla_vieja = viejo.data
bpy.data.objects.remove(viejo, do_unlink=True); bpy.data.meshes.remove(malla_vieja)
t0 = time.time()
v, t = talla.aligera(v, t, 36000)
miradas = talla.Miradas(C, V, sin_pelo)
v, t, etiqueta = talla.tarjetas(C, V, miradas, v, t, ver=os.path.join(SALIDA, 'talla-tarjetas.png'))
print('casco aligerado y tarjetas en %.0f s' % (time.time() - t0), flush=True); t0 = time.time()
nuevo = talla.objeto(v, t, esq, material)
Pn = sastre.Prenda(nuevo, esq)
assert len(Pn.co) == len(etiqueta) and np.abs(Pn.co - v).max() < 1e-4
tuv, densidad = talla.despliega(Pn.co, Pn.tv, V, 2048, etiqueta)
talla.pon_despliegue(nuevo, tuv)
rgba = talla.pinta(C, V, miradas, Pn.co, Pn.tv, tuv, etiqueta, 2048)
print('desplegado y pintado en %.0f s' % (time.time() - t0), flush=True)
MODELO = os.path.join(SALIDA, 'modelo-talla'); os.makedirs(MODELO, exist_ok=True)
for f in os.listdir(os.path.join(SALIDA, 'modelo')):
    if f not in ('liv.glb', 'liv-pelo.png'): shutil.copy(os.path.join(SALIDA, 'modelo', f), os.path.join(MODELO, f))
Image.fromarray((rgba * 255 + 0.5).astype('uint8'), 'RGBA').save(os.path.join(MODELO, 'liv-pelo.png'), optimize=True)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=os.path.join(MODELO, 'liv.glb'), export_format='GLB', export_morph=True, export_morph_normal=False, export_skins=True,
                          export_animations=False, export_yup=True, export_apply=False, export_image_format='NONE', export_try_sparse_sk=True)
print('glb', os.path.getsize(os.path.join(MODELO, 'liv.glb')) // 1024, 'KB; textura del pelo', os.path.getsize(os.path.join(MODELO, 'liv-pelo.png')) // 1024, 'KB')
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(TALLER, 'liv-talla.blend'))
