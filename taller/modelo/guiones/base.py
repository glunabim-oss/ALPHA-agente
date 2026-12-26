"""Primer cuerpo: mujer, esqueleto con nombres de Mixamo, formas de cara y lo que lleva la cabeza dentro."""
import os, sys, time
import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.preferences.addon_enable(module='bl_ext.user_default.mpfb')
from bl_ext.user_default.mpfb.services import (HumanService, TargetService, FaceService, LocationService, ExportService)

taller = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
datos = LocationService.get_user_data()
t0 = time.time()

macro = TargetService.get_default_macro_info_dict()
macro.update(gender=0.0, age=0.5, muscle=0.45, weight=0.38, proportions=0.75, height=0.55, cupsize=0.4, firmness=0.6)
macro['race'] = {'asian': 0.1, 'caucasian': 0.9, 'african': 0.0}
cuerpo = HumanService.create_human(macro_detail_dict=macro)
TargetService.bake_targets(cuerpo)                 # la forma del cuerpo queda fija: ya no es una suma de formas
FaceService.load_targets(cuerpo, load_microsoft_visemes=False, load_meta_visemes=True, load_arkit_faceunits=True)
print('formas', [k.name for k in cuerpo.data.shape_keys.key_blocks][:6], len(cuerpo.data.shape_keys.key_blocks))
esqueleto = HumanService.add_builtin_rig(cuerpo, 'mixamo_unity')

def pone(tipo, ruta):
    return HumanService.add_mhclo_asset(os.path.join(datos, ruta), cuerpo, asset_type=tipo, subdiv_levels=0, material_type='MAKESKIN')
piezas = {
    'ojos': pone('Eyes', 'eyes/low-poly/low-poly.mhclo'),
    'pestanas': pone('Eyelashes', 'eyelashes/eyelashes01/eyelashes01.mhclo'),
    'dientes': pone('Teeth', 'teeth/teeth_base/teeth_base.mhclo'),
    'lengua': pone('Tongue', 'tongue/tongue01/tongue01.mhclo'),
}
FaceService.interpolate_targets(cuerpo)
HumanService.set_character_skin(os.path.join(datos, 'skins/young_caucasian_female/young_caucasian_female.mhmat'), cuerpo, skin_type='MAKESKIN', material_instances=False)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(taller, 'base.blend'))
ExportService.bake_modifiers_remove_helpers(cuerpo, bake_masks=True, bake_subdiv=False, remove_helpers=True, also_proxy=False)
print('cuerpo', len(cuerpo.data.vertices), 'vertices', len(cuerpo.data.polygons), 'caras; huesos', len(esqueleto.data.bones))
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=os.path.join(taller, 'salida', 'base.glb'), export_format='GLB', export_morph=True, export_skins=True,
                          export_animations=False, export_yup=True, export_apply=False, export_image_format='JPEG', export_jpeg_quality=85)
print('glb', os.path.getsize(os.path.join(taller, 'salida', 'base.glb')) // 1024, 'KB en', round(time.time() - t0, 1), 's')
