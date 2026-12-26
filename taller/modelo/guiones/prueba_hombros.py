import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np
import comun
from comun import *
for nombre, peso in ((None, 0), ('measure-shoulder-dist-decr', 1.0), ('torso-vshape-decr', 1.0), ('torso-scale-horiz-decr', 1.0), ('l-upperarm-shoulder-muscle-decr', 1.0)):
    comun.DETALLES = dict(DET0 if 'DET0' in globals() else comun.DETALLES); DET0 = dict(comun.DETALLES) if 'DET0' not in globals() else DET0
    if nombre: comun.DETALLES[nombre] = peso
    cuerpo, s = cuerpo_base()
    esq = s.HumanService.add_builtin_rig(cuerpo, 'mixamo_unity')
    b = esq.data.bones
    co = np.array([v.co for v in cuerpo.data.vertices]); g = cuerpo.vertex_groups['body'].index
    es = np.array([any(x.group == g for x in v.groups) for v in cuerpo.data.vertices]); c = co[es]
    fila = lambda z: np.abs(c[(np.abs(c[:, 2] - z) < 0.01) & (np.abs(c[:, 0]) < 0.17), 0]).max()
    print(nombre, peso, 'hombro', np.array(b['mixamorig:LeftArm'].head_local).round(3), 'codo', np.array(b['mixamorig:LeftForeArm'].head_local).round(3), 'muneca', np.array(b['mixamorig:LeftHand'].head_local).round(3),
          'cadera', np.array(b['mixamorig:LeftUpLeg'].head_local).round(3), '; medio ancho del tronco a z=1.20: %.3f, 1.10: %.3f' % (fila(1.20), fila(1.10)), flush=True)
