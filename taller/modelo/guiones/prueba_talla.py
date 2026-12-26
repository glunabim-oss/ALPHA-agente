"""Prueba del pelo solo, sin volver a vestirla: sobre lo que viste.py deja justo antes de peinarla (liv-antes-del-pelo.blend,
   con la postura de la hoja y el boceto del pelo), la peina como lo hace viste.py y deja un modelo de prueba en
   salida/modelo-talla para retratarlo (guiones/vuelta_talla.sh lo hace todo y lo mide).     python prueba_talla.py"""
import json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from comun import *
import sastre, posa, melena, piel, talla
bpy.ops.wm.open_mainfile(filepath=os.path.join(TALLER, 'liv-antes-del-pelo.blend'))
o = bpy.data.objects; esq = o['esqueleto']
partes = {n: sastre.Prenda(o[n], esq).caras() for n in ('cuerpo', 'pelo', 'chaqueta', 'cuello')}
ch, cl = partes['chaqueta'], partes.pop('cuello')
partes['chaqueta'] = (np.concatenate([ch[0], cl[0]]), np.concatenate([ch[1], np.asarray(cl[1]) + len(ch[0])]))
C = melena.Cabeza(partes)
MODELO = os.path.join(SALIDA, 'modelo-talla'); os.makedirs(MODELO, exist_ok=True)
for f in os.listdir(os.path.join(SALIDA, 'modelo')):
    if f != 'liv.glb' and not f.startswith('liv-pelo'): shutil.copy(os.path.join(SALIDA, 'modelo', f), os.path.join(MODELO, f))
talla.peina(C, {k: partes[k] for k in ('cuerpo', 'chaqueta')}, piel.en_grupo(o['cuerpo'], 'ears') > 0, o['pelo'], esq, MODELO, ver=os.path.join(SALIDA, 'talla'))
aspecto = json.load(open(os.path.join(MODELO, 'liv-aspecto.json'))); aspecto['pelo'] = talla.aspecto_del_pelo()
json.dump(aspecto, open(os.path.join(MODELO, 'liv-aspecto.json'), 'w'), indent=1)
posa.reposo(esq)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=os.path.join(MODELO, 'liv.glb'), export_format='GLB', export_morph=True, export_morph_normal=False, export_skins=True,
                          export_animations=False, export_yup=True, export_apply=False, export_image_format='NONE', export_try_sparse_sk=True)
print('glb', os.path.getsize(os.path.join(MODELO, 'liv.glb')) // 1024, 'KB')
