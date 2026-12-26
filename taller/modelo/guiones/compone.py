"""La hoja de diseno y el modelo 3D, vista por vista y a la misma escala, en una sola imagen.
   python compone.py <prefijo de los retratos del modelo> <salida.png> [ancho final]"""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

TALLER = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); SALIDA = os.path.join(TALLER, 'salida')
prefijo, salida = sys.argv[1], sys.argv[2]; ancho_final = int(sys.argv[3]) if len(sys.argv) > 3 else 1600
H = np.load(os.path.join(SALIDA, 'hoja.npz')); fondo = tuple(int(c) for c in H['fondo'])
vistas = ('frente', 'lado', 'espalda')
hoja = [Image.fromarray(H[v + '_img']) for v in vistas]
modelo = [Image.open('%s-%s.png' % (prefijo, v)).convert('RGB') for v in vistas]
margen, rotulo = 40, 70
ancho = sum(h.width for h in hoja) + margen * (len(vistas) + 1); alto = max(h.height for h in hoja)
L = Image.new('RGB', (ancho, 2 * (alto + rotulo) + margen), fondo); d = ImageDraw.Draw(L)
try: letra = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 34)
except OSError: letra = ImageFont.load_default()
for fila, (imgs, texto) in enumerate(((hoja, 'HOJA DE DISEÑO'), (modelo, 'MODELO 3D'))):
    y = fila * (alto + rotulo + margen // 2); x = margen
    d.text((margen, y + 16), texto, fill=(30, 45, 70), font=letra)
    for im in imgs:
        L.paste(im, (x, y + rotulo)); x += im.width + margen
if ancho_final and ancho_final < L.width: L = L.resize((ancho_final, L.height * ancho_final // L.width), Image.LANCZOS)
L.save(salida); print(salida, L.size)
