#!/bin/bash
# La cabeza vista desde doce lados (cada 20 o 25 grados), para comprobar que el pelo aguanta entre un dibujo y otro
# de la hoja, y no solo de frente, de perfil y de nuca.     guiones/vuelta_giro.sh [carpeta del modelo] [nombre] [extra de la direccion]
cd "$(dirname "$0")/.." || exit 1
MODELO=${1:-salida/modelo}; NOMBRE=${2:-giro}; EXTRA=${3:-}
(cd visor && node foto.js $MODELO/liv.glb ../salida/$NOMBRE-a.png g0,g-20,g-45,g-70,g-90,g-135 '{}' '{}' "&aspecto=color$EXTRA" 2>&1 | grep -v "^\[{" | tail -3
 node foto.js $MODELO/liv.glb ../salida/$NOMBRE-b.png g180,g135,g90,g70,g45,g20 '{}' '{}' "&aspecto=color$EXTRA" 2>&1 | grep -v "^\[{" | tail -3)
./venv/bin/python - "$NOMBRE" <<'PY'
import sys
from PIL import Image
n = sys.argv[1]
a = Image.open('salida/%s-a.png' % n).convert('RGB'); b = Image.open('salida/%s-b.png' % n).convert('RGB')
P = [im.crop((i*640 + 120, 130, i*640 + 520, 610)) for im in (a, b) for i in range(im.width // 640)]
L = Image.new('RGB', (400*6, 480*2), 'white')
for i, p in enumerate(P): L.paste(p, ((i % 6)*400, (i // 6)*480))
L.save('salida/%s.png' % n); L.resize((1200, 480), Image.LANCZOS).save('salida/mira-%s.png' % n)
PY
