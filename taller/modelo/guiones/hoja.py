"""La hoja de diseno: separa sus tres vistas (de frente, de lado y de espaldas), cada una con su recorte y su silueta.
   python hoja.py <hoja.png> [recorte.png]   (recorte: la misma hoja sin fondo, si se tiene)
   Deja en salida/hoja.npz, por vista: la imagen, la silueta (0..1), los pixeles por metro y donde pisa."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, cv2
from PIL import Image

SALIDA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'salida')
ALTURA = 1.72            # lo que mide ella con las botas puestas, del suelo a lo alto del pelo: fija la escala

def silueta(img):
    """Lo que no es fondo. El fondo es un gris liso; la sombra del suelo, el mismo gris algo mas oscuro."""
    a = img.astype(np.float32)
    borde = np.concatenate([a[:12].reshape(-1, 3), a[:, :12].reshape(-1, 3), a[:, -12:].reshape(-1, 3)])
    fondo = np.median(borde, 0)
    lab = cv2.cvtColor(img, cv2.COLOR_RGB2LAB).astype(np.float32); lab_f = cv2.cvtColor(np.uint8([[fondo]]), cv2.COLOR_RGB2LAB)[0, 0].astype(np.float32)
    croma = np.hypot(lab[..., 1] - lab_f[1], lab[..., 2] - lab_f[2]); luz = lab[..., 0] - lab_f[0]
    # color distinto del fondo, o bastante mas oscuro o mas claro que el (la sombra es gris: no cambia de color y oscurece poco)
    m = (croma > 5.5) | (luz < -42) | (luz > 16)
    m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    return m.astype(bool), fondo

def vistas(img, m, hueco_menor=0.004):
    n, etiquetas, datos, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), 8)
    orden = sorted(range(1, n), key=lambda i: -datos[i, cv2.CC_STAT_AREA])[:3]
    orden.sort(key=lambda i: datos[i, cv2.CC_STAT_LEFT])
    res = {}
    for nombre, i in zip(('frente', 'lado', 'espalda'), orden):
        x, y, w, h = datos[i, :4]; mg = 12
        x0, y0, x1, y1 = max(0, x - mg), max(0, y - mg), min(img.shape[1], x + w + mg), min(img.shape[0], y + h + mg)
        mk = (etiquetas[y0:y1, x0:x1] == i)
        mk = cv2.morphologyEx(mk.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8)).astype(bool)
        # los huecos de dentro (un reflejo claro en la bota) son figura; el hueco entre brazo y cuerpo llega al borde y no se rellena
        relleno = mk.copy().astype(np.uint8); cv2.floodFill(relleno, np.zeros((mk.shape[0] + 2, mk.shape[1] + 2), np.uint8), (0, 0), 2)
        huecos = (relleno == 0); nh, eh, dh, _ = cv2.connectedComponentsWithStats(huecos.astype(np.uint8), 4)
        for k in range(1, nh):
            if dh[k, cv2.CC_STAT_AREA] < mk.sum()*hueco_menor: mk |= (eh == k)
        filas = np.where(mk.any(1))[0]
        res[nombre] = dict(img=img[y0:y1, x0:x1], m=mk, arriba=int(filas[0]), suelo=int(filas[-1]) + 1, ppm=(filas[-1] + 1 - filas[0])/ALTURA, x0=int(x0), y0=int(y0))
    return res

if __name__ == '__main__':
    # python hoja.py <hoja.png> [recorte.png o -] [nombre de salida: hoja]
    img = np.asarray(Image.open(sys.argv[1]).convert('RGB'))
    nombre = sys.argv[3] if len(sys.argv) > 3 else 'hoja'
    m, fondo = silueta(img)
    if len(sys.argv) > 2 and sys.argv[2] != '-':
        alfa = np.asarray(Image.open(sys.argv[2]).convert('RGBA').resize((img.shape[1], img.shape[0]), Image.LANCZOS))[..., 3]
        m = alfa > 96
    v = vistas(img, m, 0.004 if nombre == 'hoja' else 1.0)
    print('fondo', fondo.round(1), {k: (d['img'].shape[1], d['img'].shape[0], round(d['ppm'], 1)) for k, d in v.items()})
    np.savez_compressed(os.path.join(SALIDA, nombre + '.npz'), fondo=fondo, **{'%s_%s' % (k, c): np.asarray(d[c]) for k, d in v.items() for c in d})
    # para verlo: el borde de cada silueta, en rojo, sobre la hoja
    ver = img.copy(); b = cv2.dilate(m.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool) & ~m; ver[b] = (255, 0, 0)
    Image.fromarray(ver).save(os.path.join(SALIDA, nombre + '-siluetas.png'))
