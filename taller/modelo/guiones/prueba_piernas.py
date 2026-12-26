import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np
import comun
from comun import *
BASE = {'neck-scale-horiz-decr': 0.75, 'neck-scale-depth-decr': 0.5, 'measure-neck-circ-decr': 0.35}
for extra in ({}, {'measure-shoulder-dist-decr': 1.0}, {'torso-vshape-decr': 0.35}, {'buttocks-volume-decr': 0.8}, {'measure-shoulder-dist-decr': 1.0, 'torso-vshape-decr': 0.35, 'buttocks-volume-decr': 0.8}):
    comun.DETALLES = dict(BASE); comun.DETALLES.update(extra)
    cuerpo, s = cuerpo_base()
    esq = s.HumanService.add_builtin_rig(cuerpo, 'mixamo_unity')
    b = esq.data.bones
    print(list(extra), 'cadera', np.array(b['mixamorig:LeftUpLeg'].head_local).round(3), 'rodilla', np.array(b['mixamorig:LeftLeg'].head_local).round(3), 'tobillo', np.array(b['mixamorig:LeftFoot'].head_local).round(3), 'hombro', np.array(b['mixamorig:LeftArm'].head_local).round(3), flush=True)
