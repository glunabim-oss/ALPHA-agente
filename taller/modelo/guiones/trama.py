"""Pintar triangulos a mano, con numpy: en el espacio de la textura y en el de la foto."""
import numpy as np

def pinta(tri_xy, tri_dato, ancho, alto, fondo_tri=None):
    """Rellena una imagen (alto, ancho, k) interpolando tri_dato (m,3,k) dentro de cada triangulo tri_xy (m,3,2), en pixeles.
       Devuelve la imagen y una mascara de lo pintado. Con fondo_tri (m,3) gana, en cada pixel, el triangulo mas cercano."""
    k = tri_dato.shape[2]
    img = np.zeros((alto, ancho, k), np.float32); hecho = np.zeros((alto, ancho), bool)
    zbuf = np.full((alto, ancho), np.inf, np.float32) if fondo_tri is not None else None
    x0 = np.floor(tri_xy[:, :, 0].min(1)).astype(int).clip(0, ancho - 1); x1 = np.ceil(tri_xy[:, :, 0].max(1)).astype(int).clip(0, ancho - 1)
    y0 = np.floor(tri_xy[:, :, 1].min(1)).astype(int).clip(0, alto - 1); y1 = np.ceil(tri_xy[:, :, 1].max(1)).astype(int).clip(0, alto - 1)
    a, b, c = tri_xy[:, 0], tri_xy[:, 1], tri_xy[:, 2]
    area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    for i in np.nonzero(np.abs(area) > 1e-9)[0]:
        xs = np.arange(x0[i], x1[i] + 1) + 0.5; ys = np.arange(y0[i], y1[i] + 1) + 0.5
        X, Y = np.meshgrid(xs, ys)
        w0 = ((b[i, 0] - X) * (c[i, 1] - Y) - (b[i, 1] - Y) * (c[i, 0] - X)) / area[i]
        w1 = ((c[i, 0] - X) * (a[i, 1] - Y) - (c[i, 1] - Y) * (a[i, 0] - X)) / area[i]
        w2 = 1 - w0 - w1
        dentro = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
        if not dentro.any():
            continue
        sy, sx = slice(y0[i], y1[i] + 1), slice(x0[i], x1[i] + 1)
        if zbuf is not None:
            z = w0 * fondo_tri[i, 0] + w1 * fondo_tri[i, 1] + w2 * fondo_tri[i, 2]
            dentro &= z < zbuf[sy, sx]
            zbuf[sy, sx][dentro] = z[dentro]
        val = w0[..., None] * tri_dato[i, 0] + w1[..., None] * tri_dato[i, 1] + w2[..., None] * tri_dato[i, 2]
        img[sy, sx][dentro] = val[dentro]; hecho[sy, sx][dentro] = True
    return (img, hecho, zbuf) if zbuf is not None else (img, hecho)

def muestrea(imagen, xy):
    """imagen (H,W,k) o (H,W); xy (...,2) en pixeles. Bilineal, con el borde repetido."""
    import cv2
    mapa = xy.astype(np.float32); forma = mapa.shape[:-1]
    if mapa.ndim != 3 or max(forma) >= 32000:                  # cv2 no admite mas de 32767 de lado: se trocea
        plano = mapa.reshape(-1, 2); n = len(plano); ancho = 8192; filas = -(-n // ancho)
        m2 = np.zeros((filas * ancho, 2), np.float32); m2[:n] = plano
        r = cv2.remap(imagen.astype(np.float32), m2[:, 0].reshape(filas, ancho) - 0.5, m2[:, 1].reshape(filas, ancho) - 0.5, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        return r.reshape((filas * ancho,) + r.shape[2:])[:n].reshape(forma + r.shape[2:])
    return cv2.remap(imagen.astype(np.float32), mapa[..., 0] - 0.5, mapa[..., 1] - 0.5, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

def ensancha(img, hecho, vueltas=8):
    """Extiende lo pintado hacia fuera unos pixeles, para que las costuras de la textura no cojan el fondo."""
    import cv2
    img = img.copy(); hecho = hecho.copy(); nucleo = np.ones((3, 3), np.float32)
    for _ in range(vueltas):
        suma = cv2.filter2D(img * hecho[..., None].astype(np.float32), -1, nucleo, borderType=cv2.BORDER_CONSTANT)
        cuenta = cv2.filter2D(hecho.astype(np.float32), -1, nucleo, borderType=cv2.BORDER_CONSTANT)
        nuevo = (~hecho) & (cuenta > 0)
        if suma.ndim == 2: suma = suma[..., None]
        img[nuevo] = suma[nuevo] / cuenta[nuevo][:, None]
        hecho |= nuevo
    return img, hecho
