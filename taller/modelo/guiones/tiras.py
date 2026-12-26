"""La hoja de diseno y el modelo por franjas, ampliados, para mirarlos de cerca.
   python tiras.py <prefijo de los retratos del modelo> <carpeta de salida>
   De frente y de espaldas: la hoja arriba y el modelo debajo. De lado: la hoja a la izquierda y el modelo a la derecha."""
import os, sys
import numpy as np
from PIL import Image
SALIDA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'salida')
prefijo, carpeta = sys.argv[1], sys.argv[2]; os.makedirs(carpeta, exist_ok=True)
H = np.load(os.path.join(SALIDA, 'hoja.npz'))
FRANJAS = (('1-cabeza-hombros', 0, 380), ('2-pecho-brazos', 250, 620), ('3-cintura-manos', 520, 880), ('4-muslos-rodillas', 800, 1140), ('5-piernas-botas', 1040, 1379))
for v in ('frente', 'lado', 'espalda'):
    hoja = Image.fromarray(H[v + '_img']); modelo = Image.open('%s-%s.png' % (prefijo, v)).convert('RGB')
    for nombre, f0, f1 in FRANJAS:
        f1 = min(f1, hoja.height, modelo.height); k = 3 if v == 'lado' else 2
        a = hoja.crop((0, f0, hoja.width, f1)); b = modelo.crop((0, f0, modelo.width, f1))
        a = a.resize((a.width * k, a.height * k), Image.LANCZOS); b = b.resize((b.width * k, b.height * k), Image.LANCZOS)
        if v == 'lado': L = Image.new('RGB', (a.width + b.width + 12, a.height), 'white'); L.paste(a, (0, 0)); L.paste(b, (a.width + 12, 0))
        else: L = Image.new('RGB', (max(a.width, b.width), a.height + b.height + 12), 'white'); L.paste(a, (0, 0)); L.paste(b, (0, a.height + 12))
        L.save(os.path.join(carpeta, '%s-%s.png' % (v, nombre)))
print('franjas en', carpeta)
