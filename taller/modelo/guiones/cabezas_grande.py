"""La hoja de cabeza y la cabeza del modelo retratada a su misma escala, vista por vista (hoja a la izquierda, modelo a la derecha).
   python cabezas_grande.py <prefijo de los retratos de cabeza> <prefijo de salida>   ->  <salida>-frente.png, -lado.png, -espalda.png"""
import os, sys
import numpy as np
from PIL import Image
SALIDA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'salida')
prefijo, salida = sys.argv[1], sys.argv[2]
H = np.load(os.path.join(SALIDA, 'cabeza.npz'))
for v in ('frente', 'lado', 'espalda'):
    hoja = Image.fromarray(H[v + '_img']); modelo = Image.open('%s-%s.png' % (prefijo, v)).convert('RGB')
    L = Image.new('RGB', (hoja.width + modelo.width + 12, max(hoja.height, modelo.height)), 'white')
    L.paste(hoja, (0, 0)); L.paste(modelo, (hoja.width + 12, 0)); L.save('%s-%s.png' % (salida, v)); print('%s-%s.png' % (salida, v), L.size)
