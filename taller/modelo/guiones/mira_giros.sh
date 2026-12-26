#!/bin/bash
# La cabeza de cerca en los giros pequenos, que es donde esta casi siempre: mira_giros.sh <modelo> <salida.png> [extra]
cd "$(dirname "$0")/../visor" || exit 1
A=0,6,11,16,-6,-11,-16,-22
V=$(echo $A | sed 's/^/g/; s/,/,g/g')
node foto.js "$1/liv.glb" ../salida/giros.png "$V" '{}' '{}' "&aspecto=color&fondo=rgb(232,241,250)$3" 2>&1 | grep -v '^\[{'
../venv/bin/python - "$2" <<'PY'
import sys
from PIL import Image
a = Image.open('../salida/giros.png').convert('RGB'); n = a.width // 640; L = Image.new('RGB', (4 * 500, 2 * 560), 'white')
for i in range(n): L.paste(a.crop((i * 640 + 100, 150, i * 640 + 540, 643)).resize((500, 560), Image.LANCZOS), (i % 4 * 500, i // 4 * 560))
L.save(sys.argv[1])
PY
