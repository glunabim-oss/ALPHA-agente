import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np
from comun import *
cuerpo, s = cuerpo_base()
piezas = pon_piezas(cuerpo, s)
esc = bpy.context.scene
# el centro de la cabeza: entre los ojos, un poco hacia dentro
gi = cuerpo.vertex_groups['helper-l-eye'].index; gd = cuerpo.vertex_groups['helper-r-eye'].index
co = np.array([v.co for v in cuerpo.data.vertices])
izq = co[[v.index for v in cuerpo.data.vertices if any(g.group == gi for g in v.groups)]].mean(0)
der = co[[v.index for v in cuerpo.data.vertices if any(g.group == gd for g in v.groups)]].mean(0)
print('ojos', izq.round(4), der.round(4), 'separacion', round(float(np.linalg.norm(izq - der)), 4))
centro = (izq + der) / 2 + np.array([0, 0.03, -0.02])
giro = tuple(float(x) for x in sys.argv[sys.argv.index('--') + 1:][:3]) if '--' in sys.argv else (0, 0, 0)
cam = Camara(centro, giro=giro)
cam.pon_en_escena(esc)
print('tarda', round(foto(esc, os.path.join(SALIDA, 'base-foto.png')), 1), 's')
print('ojo izq en la foto', cam.proyecta(np.array([izq, der]))[0].round(1))
