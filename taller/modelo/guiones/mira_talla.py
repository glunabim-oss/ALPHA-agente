"""Las tres vistas de la cabeza, hoja | modelo, en una sola imagen pequena.   python mira_talla.py <prefijo de la comparacion> <salida.png> [ancho]"""
import sys
from PIL import Image
prefijo, salida = sys.argv[1], sys.argv[2]; ancho = int(sys.argv[3]) if len(sys.argv) > 3 else 900
filas = [Image.open('%s-%s.png' % (prefijo, v)).convert('RGB') for v in ('frente', 'lado', 'espalda')]
filas = [f.resize((ancho, f.height * ancho // f.width), Image.LANCZOS) for f in filas]
L = Image.new('RGB', (ancho, sum(f.height for f in filas) + 8 * (len(filas) - 1)), 'white'); y = 0
for f in filas: L.paste(f, (0, y)); y += f.height + 8
L.save(salida); print(salida, L.size)
