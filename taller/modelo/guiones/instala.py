"""Deja MPFB instalado como extension de este Blender y sus paquetes de recursos en su carpeta."""
import os, shutil, sys, zipfile
import bpy, addon_utils

taller = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ext = bpy.utils.user_resource('EXTENSIONS', path='user_default', create=True)
destino = os.path.join(ext, 'mpfb')
if not os.path.isdir(destino):
    shutil.copytree(os.path.join(taller, 'mpfb_src'), destino)
print('extension en', destino)
import importlib
bpy.ops.preferences.addon_enable(module='bl_ext.user_default.mpfb')
bpy.ops.wm.save_userpref()
from bl_ext.user_default.mpfb.services import LocationService
datos = LocationService.get_user_data()
print('datos de usuario en', datos)
for nombre in sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []:
    with zipfile.ZipFile(os.path.join(taller, 'descargas', nombre, nombre + '.zip')) as z:
        z.extractall(datos)
    print('paquete', nombre, 'extraido')
for raiz, carpetas, archivos in os.walk(datos):
    hondo = raiz[len(datos):].count(os.sep)
    if hondo <= 1:
        print(raiz[len(datos):] or '/', len(carpetas), 'carpetas', len(archivos), 'archivos')
