# Taller de LIV: notas para quien entra a trabajar

## Que es esto
LIV es un asistente personal para Windows (repositorio en `/home/user/LIV-agente`: servidor en Python y una pagina local en `ui/`).
Hoy su cara es un retrato animado con trucos de foto. Se esta construyendo su figura 3D completa (cuerpo, cabeza, pelo, traje)
para animarla entera dentro de la app. La referencia es una **hoja de diseno** de cuerpo entero con tres vistas (de frente,
de lado -su lado derecho- y de espaldas) y, para la cabeza, una **hoja de cabeza** en grande (frente, perfil derecho y nuca).
La duena lo ha dicho asi: "la necesito identica". Lo que no se parezca a la hoja es un defecto.

Como es ella en la hoja: piel palida azulada, labios malva, ojos azul claro; melena corta azul marino con mechas azules, raya a un
lado y un mechon largo sobre su mejilla derecha; chaqueta de cuero azul pizarra con cuello alto abierto en pico, costuras y
vivos, hombros armados y bajo con algo de vuelo; pantalon recto con costuras; botines azul marino de tacon ancho. En la hoja esta
de pie con los brazos rectos y algo separados (postura en A).

## Donde esta cada cosa (dentro de la carpeta de un taller)
- `guiones/`       guiones de Python. Blender va como modulo (`bpy`), sin ventana. MakeHuman (MPFB) pone el cuerpo base.
- `salida/`        lo que producen: datos intermedios, texturas e imagenes de comprobacion.
- `salida/modelo/` lo que se entrega: `liv.glb` (sin imagenes dentro), `liv-*.jpg|png` (texturas), `liv-aspecto.json`
                   (luces y claridad que usa el visor) y `liv-postura-hoja.json` (la postura de la hoja, giro por hueso).
- `visor/`         visor de prueba con three.js (`ver.html`, `aspecto.js`) y `hoja.js`, que retrata el modelo desde donde
                   lo mira la hoja, sin perspectiva y a su misma escala (cada imagen cae punto por punto sobre la hoja).
- `liv-base.blend` lo que deja la etapa 1; `liv-final.blend`, lo que deja la etapa 2.
- `salida/hoja.npz`   la hoja de cuerpo entero partida en vistas: `frente_img`, `lado_img`, `espalda_img` (RGB), `*_m` (silueta).
- `salida/cabeza.npz` lo mismo para la hoja de cabeza. `salida/cabeza-<vista>-clases.npy`: lo que dice el segmentador
                      (fondo, pelo, piel-cuerpo, piel-cara, ropa, otros) en cada pixel.
- Las hojas originales: `taller/modelo/hoja/liv-hoja-2x.png` (2560x1440) y
  `taller/modelo/hoja/liv-cabeza-2x.png` (2560x1440).

## Las etapas y como se lanzan
```
PY=<taller>/venv/bin/python     # el unico Python con bpy, numpy, scipy, cv2, PIL y mediapipe
cd <la carpeta de TU taller>
$PY guiones/construye.py > salida/construye.log 2>&1    # etapa 1 (unos 9 min si va sola): cuerpo, cabeza ajustada, piel, ojos, pelo base -> liv-base.blend
$PY guiones/viste.py     > salida/viste.log 2>&1        # etapa 2 (unos 2 min): traje, botas, ajuste a la silueta de la hoja, pintura con la hoja, pelo -> salida/modelo/
(cd visor && node hoja.js salida/modelo ../salida/retrato)                                                        # cuerpo entero a la escala de la hoja (874 px/m) -> salida/retrato-<vista>.png
(cd visor && node hoja.js salida/modelo ../salida/retrato-cabeza '' liv-postura-hoja.json registro-cabeza.json)    # la cabeza a la escala de la hoja de cabeza (~3400 px/m)
$PY -I guiones/compone.py salida/retrato salida/comparacion.png 1600           # la hoja arriba y el modelo abajo
$PY -I guiones/cabezas_grande.py salida/retrato-cabeza salida/cabeza-compara   # hoja de cabeza | modelo, por vista -> salida/cabeza-compara-<vista>.png
$PY -I guiones/tiras.py salida/retrato salida/critica                          # el cuerpo por franjas, ampliado
```
La etapa 0 (`cabeza.py`, que ajusta la forma de la cabeza a la cara de la hoja) y el troceado de las hojas (`hoja.py`,
`clases_cabeza.py`) ya estan hechos: no hace falta repetirlos. Los guiones hallan su taller por donde estan ellos mismos
(`TALLER = carpeta de guiones/..`), asi que una copia del taller trabaja sola con sus propios `salida/` y `.blend`.
La maquina tiene 4 nucleos y hay mas gente trabajando a la vez: no lances varias etapas en paralelo, y prueba las ideas
con guiones pequenos sobre el `.blend` guardado antes que rehaciendolo todo.

## Ejes, medidas y registro
- Metros. `z` hacia arriba; ella mira hacia `-y`; `+x` es SU izquierda (de frente, la derecha de la imagen).
- Los ojos estan a z = 1.5437; el suelo de la hoja, a z ≈ 0.129.
- `registro.Registro` (hoja de cuerpo entero, 874 px/m): `a_hoja(vista, puntos)` da columna y fila; de frente col = cx + x·ppm,
  de espaldas col = cx − x·ppm, de lado col = cx − y·ppm (la camara esta a su derecha, en −x, y ella mira a la derecha de la imagen).
- `melena.Cabeza` (hoja de cabeza): lo mismo para las tres vistas de la cabeza (`a_hoja`, `silueta`, `img`, `m`, `clases`,
  `ppm`, `col0`, `fila0`). De frente la coloca la camara con que se ajusto la cara; de lado y de espaldas, la silueta.
- Las dos hojas son dibujos generados y no casan del todo entre si: de lado, la cara de la hoja de cabeza queda unos 11 mm
  mas arriba, dentro del pelo, que en el modelo (lo mide `melena.anclas_de_lado`), y la oreja unos 12 mm mas atras.
  Para la cara manda la vista de frente; lo de lado hay que llevarlo con esos desplazamientos.

## Como se ve en el visor
- Con `aspecto=color` (lo que usa `hoja.js`) el visor ensena los colores tal cual. Lo pintado con la hoja (chaqueta, pantalon,
  botas, pelo) va SIN luz: trae la suya de la hoja. La piel (cara, cuerpo), los ojos y la boca llevan la luz del motor
  (`liv-aspecto.json`: `luz`, `luces`, `claridad`); sus texturas se guardan con la luz ya quitada (`piel.luz`, `piel.ajusta_luz`).
- Materiales por nombre: `cara`, `piel`, `ojos`, `dientes`, `lengua`, `pestanas`, `pelo`, `chaqueta`, `pantalon`, `botas`.
- Esqueleto `mixamorig:*` (el de Mixamo); la cara lleva 52 formas ARKit y 15 visemas.

## Normas de la casa
- Nombres y comentarios en espanol, comentarios sin acentos, lineas largas como las que ya hay. Cambios pequenos y con su porque.
- Nada de generar imagenes ni de usar conectores que gasten creditos (ElevenLabs y similares). Nada de `git commit` ni `git push`.
- Mira siempre el resultado: retrata el modelo y comparalo con la hoja antes de dar algo por hecho. Di lo que no quedo bien.
