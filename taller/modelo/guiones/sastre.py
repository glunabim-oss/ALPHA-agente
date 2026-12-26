"""El sastre: lleva las prendas (y el pelo) a la silueta de la hoja de diseno.
   Con el modelo puesto como en la hoja, se comparan las dos siluetas vista por vista. De cada punto del borde del modelo
   se mira, perpendicular al borde, donde tiene la hoja el suyo; esas separaciones, extendidas con suavidad hacia dentro,
   dicen cuanto hay que mover cada vertice. De frente se corrigen el ancho y el alto; de lado, el fondo."""
import numpy as np, cv2
import posa

def borde(m):
    return m & ~cv2.erode(m.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)

def muestra(img, xy):
    """img (H,W) o (H,W,k); xy (n,2) columna y fila -> valores, bilineal."""
    n = len(xy); ancho = 1024; filas = -(-n // ancho)
    mapa = np.zeros((filas * ancho, 2), np.float32); mapa[:n] = xy
    mapa = mapa.reshape(filas, ancho, 2)
    r = cv2.remap(img.astype(np.float32), mapa[..., 0], mapa[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return r.reshape((filas * ancho,) + r.shape[2:])[:n]

def campo(m_modelo, m_hoja, de_prenda, tope, sigmas=(56, 28, 14, 7), donde=None, anclas=()):
    """El campo (alto, ancho, 2), en pixeles (dx, dy), que lleva el borde de la silueta del modelo al de la hoja.
       Solo cuentan los puntos del borde que son de la prenda; tope: lo mas lejos que se busca, en pixeles.
       anclas: puntos de dentro que se sabe a donde van: (columna, fila, dx, dy, radio)."""
    suave = cv2.GaussianBlur(m_modelo.astype(np.float32), (0, 0), 2.5)
    gx = cv2.Sobel(suave, cv2.CV_32F, 1, 0, ksize=3); gy = cv2.Sobel(suave, cv2.CV_32F, 0, 1, ksize=3)
    b = borde(m_modelo) & cv2.dilate(de_prenda.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    if donde is not None: b &= donde
    ys, xs = np.nonzero(b)
    n = -np.stack([gx[ys, xs], gy[ys, xs]], 1); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)      # hacia fuera
    ss = np.arange(-tope, tope + 1, dtype=np.float32)
    px = xs[:, None] + n[:, 0:1] * ss[None]; py = ys[:, None] + n[:, 1:2] * ss[None]
    hoja_f = m_hoja.astype(np.float32)
    dentro = np.concatenate([cv2.remap(hoja_f, px[i:i + 20000].astype(np.float32), py[i:i + 20000].astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0) > 0.5 for i in range(0, len(xs), 20000)]) if len(xs) else np.zeros((0, len(ss)), bool)
    cruza = dentro[:, :-1] & ~dentro[:, 1:]                       # yendo hacia fuera, donde la hoja deja de ser figura
    s_cruce = ss[:-1] + 0.5
    coste = np.where(cruza, np.abs(s_cruce)[None], 1e9)
    k = coste.argmin(1); vale = coste[np.arange(len(k)), k] < 1e8
    d = s_cruce[k]
    D = np.zeros(m_modelo.shape + (2,), np.float32); W = np.zeros(m_modelo.shape, np.float32)
    D[ys[vale], xs[vale]] = n[vale] * d[vale, None]; W[ys[vale], xs[vale]] = 1
    for ac, af, adx, ady, radio in anclas:
        disco = np.zeros(m_modelo.shape, np.uint8); cv2.circle(disco, (int(round(ac)), int(round(af))), int(radio), 1, -1)
        D[disco > 0] = (adx, ady); W[disco > 0] = 1
    U = np.zeros_like(D)
    for sg in sigmas:
        num = cv2.GaussianBlur(D * W[..., None], (0, 0), sg); den = cv2.GaussianBlur(W, (0, 0), sg)
        fia = np.clip(den / (0.2 / sg), 0, 1)[..., None]
        U = fia * (num / np.maximum(den[..., None], 1e-6)) + (1 - fia) * U
    return U, (float(np.abs(d[vale]).mean()) if vale.any() else 0.0, float(vale.mean()) if len(vale) else 0.0)

def aros(tv, n):
    """Los bordes abiertos de una malla (n vertices, triangulos tv): cada uno, sus vertices en orden."""
    e = np.sort(np.concatenate([tv[:, [0, 1]], tv[:, [1, 2]], tv[:, [2, 0]]]), 1); u, veces = np.unique(e, axis=0, return_counts=True)
    vecinos = {}
    for a, b in u[veces == 1]: vecinos.setdefault(int(a), []).append(int(b)); vecinos.setdefault(int(b), []).append(int(a))
    visto, sale = set(), []
    for s in vecinos:
        if s in visto: continue
        aro = [s]; visto.add(s)
        while True:
            sigue = [x for x in vecinos[aro[-1]] if x not in visto]
            if not sigue: break
            aro.append(sigue[0]); visto.add(sigue[0])
        sale.append(np.array(aro))
    return sale


def remata(co, aro, eje=None, alcance=0.05, vueltas=3):
    """Deja un bajo o un puno como cortado con tijera: en un plano (perpendicular a `eje`, si se da; si no, el que mejor le
       va) y sin picos en el contorno. Lo que hay por encima lo acompana, cada vez menos, hasta `alcance` metros."""
    c = co[aro]; m = c.mean(0)
    n = np.asarray(eje, float) if eje is not None else np.linalg.svd(c - m)[2][2]
    n = n / np.linalg.norm(n); alto = np.median((c - m) @ n); r = c - m; plano = r - np.outer(r @ n, n)
    largo = np.linalg.norm(plano, axis=1).mean(); liso = plano.copy()
    for _ in range(vueltas): liso = 0.5 * liso + 0.25 * (np.roll(liso, 1, 0) + np.roll(liso, -1, 0))
    liso *= largo / np.linalg.norm(liso, axis=1).mean(); nuevo = m + liso + alto * n; mueve = nuevo - c
    d = np.linalg.norm(co[:, None] - c[None], axis=2) if len(co) * len(c) < 4e6 else np.stack([np.linalg.norm(co - q, axis=1) for q in c], 1)
    k = np.clip(1 - d.min(1) / alcance, 0, 1); k = k * k * (3 - 2 * k); w = 1 / np.maximum(d, 1e-5) ** 4
    sale = co + (w @ mueve) / w.sum(1, keepdims=True) * k[:, None]; sale[aro] = nuevo
    return sale


class Prenda:
    """Una malla con sus vertices en la postura de la hoja; al guardar, vuelven a la postura de reposo."""
    def __init__(self, obj, esq, mueve=None):
        self.obj = obj
        me = obj.data; me.calc_loop_triangles()
        self.tv = np.array([t.vertices for t in me.loop_triangles], np.int32)
        self.reposo = np.array([v.co for v in me.vertices], np.float64)
        self.M = posa.matrices(esq, obj).astype(np.float64)
        self.co = np.einsum('nij,nj->ni', self.M[:, :, :3], self.reposo) + self.M[:, :, 3]
        self.mueve = np.ones(len(self.co)) if mueve is None else mueve          # cuanto obedece cada vertice
    def guarda(self):
        r = np.einsum('nij,nj->ni', np.linalg.inv(self.M[:, :, :3]), self.co - self.M[:, :, 3])
        for v, p in zip(self.obj.data.vertices, r): v.co = p
        self.obj.data.update()
    def caras(self, vale=None):
        return (self.co, self.tv if vale is None else self.tv[vale[self.tv].all(1)])

def de_frente(R, prendas, fijos, tope_m, vueltas=3, vista='frente', donde=None, quien='prendas'):
    """Ajusta, vista de frente (o de espaldas), el ancho y el alto de las prendas a la silueta de la hoja."""
    hoja = R.mascara(vista); ppm = R.ppm[vista]; s = R.signo[vista]
    for vuelta in range(vueltas):
        figura = R.silueta(vista, fijos + [p.caras() for p in prendas])
        mias = R.silueta(vista, [p.caras() for p in prendas])
        U, (media, parte) = campo(figura, hoja, mias, int(round(tope_m * ppm)), donde=donde)
        for p in prendas:
            d = muestra(U, R.a_hoja(vista, p.co))
            p.co[:, 0] += s * d[:, 0] / ppm * p.mueve; p.co[:, 2] -= d[:, 1] / ppm * p.mueve
        print('  %s, %s, vuelta %d: el borde se separaba %.1f mm de media (hallado el %.0f%%)' % (quien, vista, vuelta + 1, 1000 * media / ppm, 100 * parte), flush=True)

def de_lado(R, prendas, fijos, tope_m, vueltas=3, caras=None, donde=None, quien='prendas'):
    """Ajusta, vista de lado, el fondo de las prendas (solo adelante y atras) a la silueta de la hoja."""
    hoja = R.mascara('lado'); ppm = R.ppm['lado']
    for vuelta in range(vueltas):
        mias_c = [p.caras(None if caras is None else caras[i]) for i, p in enumerate(prendas)]
        figura = R.silueta('lado', fijos + mias_c); mias = R.silueta('lado', mias_c)
        U, (media, parte) = campo(figura, hoja, mias, int(round(tope_m * ppm)), donde=donde)
        for p in prendas:
            d = muestra(U, R.a_hoja('lado', p.co))
            p.co[:, 1] += R.signo['lado'] * d[:, 0] / ppm * p.mueve
        print('  %s, de lado, vuelta %d: el borde se separaba %.1f mm de media (hallado el %.0f%%)' % (quien, vuelta + 1, 1000 * media / ppm, 100 * parte), flush=True)

def ancho_de_manga(co, hombro, muneca, cuales, cortes=24):
    """A lo largo del brazo (0 en el hombro, 1 en la muneca), lo ancha que se ve la manga de frente."""
    eje = (muneca - hombro); largo = np.linalg.norm(eje); eje = eje / largo
    u = np.array([eje[2], 0.0, -eje[0]]); u /= np.linalg.norm(u)
    t = ((co - hombro) @ eje) / largo; uu = (co - hombro) @ u
    ancho = np.full(cortes, np.nan)
    for i in range(cortes):
        en = cuales & (t >= i / cortes) & (t < (i + 1) / cortes)
        if en.sum() >= 4: ancho[i] = uu[en].max() - uu[en].min()
    return ancho, t, eje, u

def fondo_de_mangas(prenda, esq, antes, brazo_i, brazo_d):
    """Tras ajustar las mangas de frente, les da el mismo cambio de grueso hacia delante y hacia atras."""
    for lado, w in (('Left', brazo_i), ('Right', brazo_d)):
        hombro = np.array(esq.pose.bones['mixamorig:' + lado + 'Arm'].matrix.to_translation())
        muneca = np.array(esq.pose.bones['mixamorig:' + lado + 'Hand'].matrix.to_translation())
        cuales = w >= 0.5
        a0, t, eje, u = ancho_de_manga(antes, hombro, muneca, cuales); a1 = ancho_de_manga(prenda.co, hombro, muneca, cuales)[0]
        razon = a1 / a0; vale = np.isfinite(razon)
        if vale.sum() < 3: continue
        centros = (np.arange(len(razon)) + 0.5) / len(razon)
        razon = np.interp(centros, centros[vale], razon[vale])
        razon = np.clip(cv2.GaussianBlur(razon[None].astype(np.float32), (0, 0), 1.2)[0], 0.8, 2.2)
        r = np.interp(t, centros, razon)
        fondo = np.cross(eje, u); fondo /= np.linalg.norm(fondo)
        f = (prenda.co - hombro) @ fondo
        cuanto = np.clip((w - 0.35) / 0.4, 0, 1)                  # en la sisa entra poco a poco
        prenda.co += np.outer(f * (r - 1) * cuanto, fondo)
        print('  manga %s: de x%.2f en el hombro a x%.2f en el puno' % (lado, razon[1], razon[-2]))

def normales(co, tv):
    """Hacia donde mira cada vertice, con la malla tal como esta."""
    n = np.zeros_like(co); c = np.cross(co[tv[:, 1]] - co[tv[:, 0]], co[tv[:, 2]] - co[tv[:, 0]])
    for i in range(3): np.add.at(n, tv[:, i], c)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)

def despega(prenda, co, tv, margen, salvo=None, cerca=0.03, quien='prenda'):
    """Saca hacia fuera los vertices de la prenda que quedan por dentro de la piel o a menos de `margen` de ella.
       co, tv: la piel; salvo: vertices de la piel que no cuentan (las orejas, que asoman por el pelo)."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    caras = tv if salvo is None else tv[~salvo[tv].any(1)]
    arbol = BVHTree.FromPolygons([Vector(v) for v in co], [tuple(int(i) for i in t) for t in caras])
    movidos, lo_mas = 0, 0.0
    for i, p in enumerate(prenda.co):
        sitio, normal, _, dist = arbol.find_nearest(Vector(p))
        if sitio is None or dist > cerca: continue
        fuera = (Vector(p) - sitio).dot(normal)
        if fuera < margen:
            nuevo = np.array(sitio + normal * margen); lo_mas = max(lo_mas, float(np.linalg.norm(nuevo - p)))
            prenda.co[i] = nuevo; movidos += 1
    print('  %s: %d vertices estaban metidos en la piel o pegados a ella; se sacan (lo mas, %.1f mm)' % (quien, movidos, 1000 * lo_mas), flush=True)
