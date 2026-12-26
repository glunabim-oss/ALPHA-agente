#!/bin/bash
# El modelo entero, de principio a fin, y lo que se ve de el: todo.sh [nombre de las imagenes] [desde: 1 cuerpo y cara, 2 ropa y pelo]
cd "$(dirname "$0")/.." || exit 1
N=${1:-prueba}
if [ "${2:-1}" = 1 ]; then ./venv/bin/python guiones/construye.py > salida/construye.log 2>&1 || { grep -E "Error|Traceback" -A8 salida/construye.log | tail -10; exit 1; }; fi
./venv/bin/python guiones/viste.py > salida/viste.log 2>&1 || { grep -E "Error|Traceback" -A8 salida/viste.log | tail -10; exit 1; }
rm -rf salida/modelo-talla && cp -r salida/modelo salida/modelo-talla && guiones/vuelta_talla.sh ver 2>&1 | tail -3 | cut -c1-110
guiones/zoom_giro.sh salida/modelo "$N" 2>&1 | tail -3
