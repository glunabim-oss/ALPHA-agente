#!/bin/bash
# Una vuelta de prueba del pelo: lo talla y lo pinta (salvo con "ver": solo retratar), retrata la cabeza desde las tres
# vistas, lo mide contra la hoja y deja salida/mira-talla.png (hoja | modelo) y salida/mide-pelo.png (falta, sobra)
T="$(cd "$(dirname "$0")/.." && pwd)"; cd "$T" || exit 1
if [ "$1" != "ver" ]; then ./venv/bin/python guiones/prueba_talla.py 2>&1 | grep -E "^pelo:|Error|Traceback|error|assert|glb " | cut -c1-230; fi
(cd visor && node hoja.js salida/modelo-talla ../salida/talla-cabeza '' liv-postura-hoja.json registro-cabeza.json 2>&1 | tail -3
 node hoja.js salida/modelo-talla ../salida/talla-mascara '&mascara=pelo' liv-postura-hoja.json registro-cabeza.json 2>&1 | tail -3)
./venv/bin/python guiones/cabezas_grande.py salida/talla-cabeza salida/talla-compara >/dev/null && ./venv/bin/python guiones/mira_talla.py salida/talla-compara salida/mira-talla.png 900
./venv/bin/python guiones/mide_pelo.py salida/talla-mascara salida/talla-cabeza salida/mide-pelo.png
