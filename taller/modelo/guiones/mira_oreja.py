import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np, json
from PIL import Image, ImageDraw
from comun import *
import sastre, piel
bpy.ops.wm.open_mainfile(filepath=os.path.join(TALLER, 'liv-antes-del-pelo.blend'))
o = bpy.data.objects; cu = o['cuerpo']; P = sastre.Prenda(cu, o['esqueleto']); g = piel.en_grupo(cu, 'ears') > 0.5
d = P.co[g & (P.co[:, 0] < 0)]; i = P.co[g & (P.co[:, 0] > 0)]
print('oreja derecha', d.min(0).round(4), d.max(0).round(4)); print('oreja izquierda', i.min(0).round(4), i.max(0).round(4))
H = np.load('salida/cabeza.npz'); reg = json.load(open('salida/registro-cabeza.json'))['vistas']
def rejilla(v, eje, sg, h0, h1, z0, z1, nombre, puntos):
    r = reg[v]; im = Image.fromarray(H[v + '_img']); col = lambda h: r['cx'] + sg * h * r['ppm']; fil = lambda z: r['suelo'] - z * r['ppm']
    a, b = sorted((col(h0), col(h1))); k = 900 / (b - a); c = im.crop((int(a), int(fil(z1)), int(b), int(fil(z0)))); k = 900 / c.width; c = c.resize((900, int(c.height * k)), Image.LANCZOS); D = ImageDraw.Draw(c); X = lambda h: (col(h) - int(a)) * k; Y = lambda z: (fil(z) - int(fil(z1))) * k
    for n in range(int(round(h0 * 1000)), int(round(h1 * 1000)) + 1, 5): D.line([(X(n / 1000), 0), (X(n / 1000), c.height)], fill=(255, 80, 80) if n % 10 == 0 else (110, 60, 60)); D.text((X(n / 1000) + 1, 1), str(n), fill=(255, 255, 0))
    for n in range(int(round(z0 * 1000)), int(round(z1 * 1000)) + 1, 5): D.line([(0, Y(n / 1000)), (900, Y(n / 1000))], fill=(255, 80, 80) if n % 10 == 0 else (110, 60, 60)); D.text((1, Y(n / 1000)), str(n), fill=(255, 255, 0))
    for p in puntos: x, y = X(p[eje]), Y(p[2]); D.ellipse([x - 1, y - 1, x + 1, y + 1], fill=(60, 255, 60))
    c.save('salida/' + nombre); print(nombre, c.size)
rejilla('lado', 1, -1, -0.045, 0.025, 1.495, 1.580, 'mira-oreja-lado.png', d)
rejilla('frente', 0, 1, 0.045, 0.095, 1.495, 1.580, 'mira-oreja-frente.png', i)
