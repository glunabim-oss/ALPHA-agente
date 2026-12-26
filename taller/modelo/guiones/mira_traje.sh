#!/bin/bash
# Las vistas del traje que la hoja no ensena: mira_traje.sh <letras de foto.js: h hombros, m manos, p pies>
cd "$(dirname "$0")/../visor" || exit 1
for x in $(echo "${1:-m p}"); do node foto.js salida/modelo/liv.glb ../salida/v-$x.png ${x}0,${x}40,${x}90,${x}140,${x}180 '{}' '{}' '&aspecto=color' 2>&1 | grep -v '^\[{'
  ../venv/bin/python -c "
from PIL import Image
a=Image.open('../salida/v-$x.png').convert('RGB'); a=a.crop((0,100,a.width,540 if '$x'=='p' else 740)); a.resize((2000,a.height*2000//a.width),Image.LANCZOS).save('../salida/mira-v-$x.png')"; done
