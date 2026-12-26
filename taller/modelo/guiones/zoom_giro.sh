#!/bin/bash
# La vuelta de la cabeza y, en grande, lo que se ve al girarla hasta 45 grados.   zoom_giro.sh <modelo> <nombre> [extra]
cd "$(dirname "$0")/.." && guiones/vuelta_giro.sh "$1" "$2" "$3" && ./venv/bin/python - "$2" <<'PY'
import sys
from PIL import Image
im = Image.open('salida/%s.png' % sys.argv[1])
t = [im.crop((i*400, 0, i*400 + 400, 420)) for i in (0, 1, 2)] + [im.crop((i*400, 480, i*400 + 400, 900)) for i in (3, 4, 5)]
L = Image.new('RGB', (1200, 840), 'white')
for i, p in enumerate(t): L.paste(p, ((i % 3)*400, (i // 3)*420))
L.save('salida/mira-%s-zoom.png' % sys.argv[1])
PY
