"""Las cabezas de la hoja y del modelo, ampliadas, una fila sobre otra.  python cabezas.py <prefijo> <salida.png> [fila0 fila1]"""
import os, sys
import numpy as np
from PIL import Image
SALIDA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'salida')
prefijo, salida = sys.argv[1], sys.argv[2]; f0, f1 = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (0, 330)
H = np.load(os.path.join(SALIDA, 'hoja.npz')); k = 2 if f1 - f0 <= 420 else 1
filas = []
for origen in ('hoja', 'modelo'):
    trozos = []
    for v, (c0, c1) in (('frente', (170, 510)), ('lado', (0, 249)), ('espalda', (170, 510))):
        im = Image.fromarray(H[v + '_img']) if origen == 'hoja' else Image.open('%s-%s.png' % (prefijo, v)).convert('RGB')
        if f0 > 400: c0, c1 = 0, im.width
        trozos.append(im.crop((c0, f0, c1, f1)).resize(((c1 - c0) * k, (f1 - f0) * k), Image.LANCZOS))
    fila = Image.new('RGB', (sum(t.width for t in trozos) + 20, trozos[0].height), 'white'); x = 0
    for t in trozos: fila.paste(t, (x, 0)); x += t.width + 10
    filas.append(fila)
L = Image.new('RGB', (filas[0].width, filas[0].height * 2 + 10), 'white'); L.paste(filas[0], (0, 0)); L.paste(filas[1], (0, filas[0].height + 10)); L.save(salida); print(L.size)
