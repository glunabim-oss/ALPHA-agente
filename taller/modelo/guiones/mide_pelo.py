"""Mide lo que el pelo del modelo se aparta del de la hoja de cabeza, vista por vista.
   python mide_pelo.py <prefijo de las mascaras del modelo> <prefijo de los retratos> <salida.png>
   Las mascaras del modelo: el pelo en blanco y lo demas en negro, retratado como la hoja (hoja.js con &mascara=pelo).
   La hoja con la que se compara es la que deja prueba_talla.py en salida/talla-hoja-<vista>.png y talla-pelo-<vista>.png:
   llevada a como retrata el visor (de lado, la cara del dibujo no cae donde la del modelo, y el pelo sigue a la cara).
   Dice, de cada vista, el pelo de la hoja que el modelo no ensena (falta) y el que ensena de mas (sobra), en cm2 y en
   tanto por ciento del de la hoja; lo que cambia el color donde los dos tienen pelo; y deja una imagen con lo que
   falta en verde y lo que sobra en rojo sobre el retrato."""
import os, sys
import numpy as np, cv2
from PIL import Image
SALIDA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'salida')
mascaras, retratos, salida = sys.argv[1:4]
PPM = dict(frente=3431.07, lado=3375.38, espalda=3504.67); trozos = []
for v in ('frente', 'lado', 'espalda'):
    hoja = np.array(Image.open(os.path.join(SALIDA, 'talla-pelo-%s.png' % v))) > 127
    modelo = np.array(Image.open('%s-%s.png' % (mascaras, v)).convert('L')) > 240            # el fondo de la pagina es gris claro
    falta, sobra = hoja & ~modelo, modelo & ~hoja
    # sin el filo de un pixel, que es cosa de como se redondea el borde
    nucleo = lambda m: cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)).astype(bool)
    f2, s2 = nucleo(falta), nucleo(sobra); cm2 = 1e4 / PPM[v] ** 2
    ret = np.array(Image.open('%s-%s.png' % (retratos, v)).convert('RGB')).astype(np.float32); dib = np.array(Image.open(os.path.join(SALIDA, 'talla-hoja-%s.png' % v)).convert('RGB')).astype(np.float32)
    los_dos = cv2.erode((hoja & modelo).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    suave = lambda a: cv2.GaussianBlur(a, (0, 0), 3)
    dif = np.abs(suave(ret) - suave(dib)).mean(2)[los_dos]
    print('%-8s falta %.2f cm2 (%.1f%%), sobra %.2f cm2 (%.1f%%); sin el filo: falta %.2f, sobra %.2f; el color (a 1 mm de grano) cambia %.1f de 255 de media, %.1f en el peor 5%%'
          % (v, falta.sum() * cm2, 100 * falta.sum() / hoja.sum(), sobra.sum() * cm2, 100 * sobra.sum() / hoja.sum(), f2.sum() * cm2, s2.sum() * cm2, dif.mean(), np.percentile(dif, 95)))
    ver = ret.copy(); ver[falta] = 0.25 * ver[falta] + 0.75 * np.array([0, 255, 60]); ver[sobra] = 0.25 * ver[sobra] + 0.75 * np.array([255, 30, 30])
    trozos.append(ver.astype(np.uint8))
alto = max(t.shape[0] for t in trozos); L = np.full((alto, sum(t.shape[1] for t in trozos) + 20, 3), 255, np.uint8); x = 0
for t in trozos: L[:t.shape[0], x:x + t.shape[1]] = t; x += t.shape[1] + 10
Image.fromarray(L).save(salida)
