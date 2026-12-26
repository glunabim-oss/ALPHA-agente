"""Que es pelo, piel y ropa en cada vista de la hoja de cabeza (el segmentador y, a su lado, la regla del color)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, cv2
from PIL import Image
import rasgos, proyecta
S = rasgos.aqui + '/salida'
H = np.load(S + '/cabeza.npz'); trozos = []
for v in ('frente', 'lado', 'espalda'):
    c = rasgos.clases('%s/cabeza-%s.png' % (S, v)); np.save('%s/cabeza-%s-clases.npy' % (S, v), c)
    img = H[v + '_img']; m = H[v + '_m']
    seg = np.dstack([c[..., 3] + c[..., 2], c[..., 4], c[..., 1]])                # rojo piel, verde ropa, azul pelo
    lab = cv2.cvtColor(img, cv2.COLOR_RGB2LAB).astype(np.float32)
    piel = proyecta.piel_de(img) & m
    regla = np.dstack([piel, np.zeros_like(piel), m & ~piel]).astype(np.float32)
    fila = np.hstack([img, (seg * 255).astype(np.uint8), (regla * 255).astype(np.uint8)])
    trozos.append(fila); print(v, 'clases medias', c.reshape(-1, c.shape[-1]).mean(0).round(3))
alto = min(t.shape[0] for t in trozos)
Image.fromarray(np.vstack([t[:alto, :2280] for t in trozos])).resize((1140, alto * 3 // 2), Image.LANCZOS).save(S + '/cabeza-clases.png')
