"""El pelo, en dos partes: un casco y unas tarjetas.
   EL CASCO es el volumen de la melena. Se parte de todo el sitio que el pelo podria ocupar alrededor de la cabeza (un
   ovalo por altura, sacado de las siluetas, y una capa pegada a la piel) y cada vista de la hoja de cabeza le quita lo
   que no puede ser pelo: donde la vista ensena fondo, nada en toda esa recta; donde ensena piel (la cara, la oreja, el
   cuello), nada por delante de la piel. Junto a la piel que se ve de frente, el pelo se afina hasta pegarse a ella. Queda
   lo que las tres vistas admiten a la vez, y solo lo macizo: lo fino no se talla bien.
   LAS TARJETAS ponen lo demas, vista por vista y por orden de voz (frente, lado, espaldas): donde la hoja de una vista
   tiene pelo y lo ya hecho no lo ensena (el borde justo de la melena, los mechones finos, las puntas, y todo aquello en
   que los tres dibujos no casan), una lamina fina de cara a esa vista, pegada a la piel si la hay detras o siguiendo el
   canto del casco si no, que la textura recorta con el dibujo: de cara a cada vista, el pelo es el de su hoja.
   La hoja pinta las dos cosas: el color, de la vista que mejor mira cada punto; y la textura quita lo que una vista
   veria de pelo donde su dibujo no lo tiene (las de mas voz, tambien a las tarjetas de las demas)."""
import math, os
import numpy as np, cv2
from scipy import ndimage
import scipy.sparse as sp
from scipy.sparse import csgraph
import melena, piel, sastre
from trama import pinta as pinta_tri, muestrea, ensancha

SALIDA = melena.SALIDA
PASO = 0.0015                                                   # el lado de cada celda, en metros
CAJA = ((-0.129, 0.129), (-0.150, 0.144), (1.370, 1.700))       # donde cabe la melena
MARGEN = 0.0015                                                 # lo que el casco se separa de la piel
CAPA = 0.007                                                    # grueso de la capa de pelo pegada a la piel, donde el ovalo no llega
OVALO = 2.6                                                     # 2: elipse; mas: mas cuadrado
HOLGURA = 0.002                                                 # lo que el ovalo se pasa de las siluetas (las siluetas mandan)
CIERRA = 0.0025                                                 # huecos del pelo mas estrechos que esto no se tallan: los abre la textura
MECHON = 0.003                                                  # mechones mas estrechos que esto no se tallan: van en tarjetas
METE = 0.0                                                      # lo que el casco se queda por dentro del borde del pelo
GRUESO = 1                                                      # el casco, sin lo que mida menos de 2*GRUESO+1 celdas de grueso
FINO0, FINO_S = 0.003, 0.6                                      # grueso del pelo junto a la piel que se ve, y cuanto engorda al alejarse de ella
MARGEN_T = 0.0012                                               # lo que una tarjeta se separa de la piel
MENUDO = 0.0014                                                 # lo que falta de pelo y mide menos que esto de ancho no lleva tarjeta
RED = 4                                                         # el lado de los cuadros de una tarjeta, en pixeles de la hoja
TESELA = 96                                                     # las tarjetas se despliegan a trozos de este lado, en pixeles de la hoja
VISTAS = ('frente', 'lado', 'espalda')                          # por orden de voz


def muestra(img, xy):
    """Como trama.muestrea, para una lista de puntos (n,2) tan larga como haga falta (cv2 no admite mas de 32767 de lado)."""
    n = len(xy); ancho = 8192; filas = -(-n // ancho)
    mapa = np.zeros((filas * ancho, 2), np.float32); mapa[:n] = xy
    r = muestrea(img, mapa.reshape(filas, ancho, 2))
    return r.reshape((filas * ancho,) + r.shape[2:])[:n]


class Rejilla:
    def __init__(self, caja=CAJA, paso=PASO):
        self.paso = paso; self.o = np.array([c[0] for c in caja], float)
        self.n = tuple(int(round((c[1] - c[0]) / paso)) + 1 for c in caja)
        self.ejes = [self.o[k] + paso * np.arange(self.n[k]) for k in range(3)]
    def indice(self, p): return (np.asarray(p, float) - self.o) / self.paso
    def en(self, vol, p, orden=1):
        """El valor de un volumen de la rejilla en unos puntos del espacio."""
        return ndimage.map_coordinates(vol, self.indice(p).T, order=orden, mode='nearest')


def tapas(objs, R):
    """Lo que ocupa el cuerpo visto a lo largo de cada eje: por donde entra (lo) y por donde sale (hi) cada recta de la
       rejilla. lo[a] y hi[a] van por los otros dos ejes, en su orden. Sin cuerpo en la recta: +inf y -inf."""
    lo, hi = [], []
    for a in range(3):
        b, c = [k for k in range(3) if k != a]
        xy, z = [], []
        for co, tv in objs:
            t = co[tv]; t = t[t[..., 2].max(1) > R.o[2] - 0.03]
            xy.append(np.stack([(t[..., b] - R.o[b]) / R.paso + 0.5, (t[..., c] - R.o[c]) / R.paso + 0.5], -1)); z.append(t[..., a])
        xy = np.concatenate(xy).astype(np.float32); z = np.concatenate(z).astype(np.float32)
        cerca = pinta_tri(xy, z[..., None], R.n[b], R.n[c], fondo_tri=z)[2]
        lejos = -pinta_tri(xy, z[..., None], R.n[b], R.n[c], fondo_tri=-z)[2]
        lo.append(cerca.T.copy()); hi.append(lejos.T.copy())
    return lo, hi


def fuera_de(lo, hi, R):
    """Cuanto queda cada punto de la rejilla fuera del cuerpo (en metros, a lo largo del eje que mas; negativo: dentro)."""
    X = R.ejes[0][:, None, None]; Y = R.ejes[1][None, :, None]; Z = R.ejes[2][None, None, :]
    with np.errstate(invalid='ignore'):
        e = np.maximum(lo[0][None] - X, X - hi[0][None])
        e = np.maximum(e, np.maximum(lo[1][:, None, :] - Y, Y - hi[1][:, None, :]))
        e = np.maximum(e, np.maximum(lo[2][:, :, None] - Z, Z - hi[2][:, :, None]))
    return np.clip(np.nan_to_num(e, nan=0.05, posinf=0.05, neginf=-0.05), -0.05, 0.05).astype(np.float32)


def campo_de_anclas(anclas, forma, sigma, resto=0.15):
    """De unas anclas (columna, fila, dx, dy, radio) el desplazamiento en cada punto de la imagen: el del ancla junto a
       ella, y nada lejos de todas."""
    alto, ancho = forma; paso = 4
    ys, xs = np.mgrid[0:alto:paso, 0:ancho:paso].astype(np.float32)
    suma = np.zeros(ys.shape + (2,), np.float32); peso = np.full(ys.shape, resto, np.float32)
    for c, f, dx, dy, _ in anclas:
        w = np.exp(-((xs - c) ** 2 + (ys - f) ** 2) / (2 * sigma ** 2)); suma[..., 0] += w * dx; suma[..., 1] += w * dy; peso += w
    U = suma / peso[..., None]
    return cv2.resize(U, (ancho, alto), interpolation=cv2.INTER_LINEAR)


def disco(radio_px):
    k = max(1, int(round(radio_px))) * 2 + 1
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))


class Vistas:
    """Lo que la hoja de cabeza dice en cada vista. De cada pixel: si es pelo (el justo, `pelo`; y `suave`, lo mismo con
       el borde blando), si el casco puede ocuparlo (`talla`: la melena maciza, con los huecos finos cerrados, sin los
       mechones sueltos y algo metida hacia dentro), si es figura sin pelo que tallar (`piel`: cara, oreja, cuello,
       traje) o fondo; y lo lejos que le queda la piel a la vista (`lejos`, en metros)."""
    def __init__(self, C, partes, orejas=None, paso=PASO):
        self.C = C; self.pelo, self.suave, self.talla, self.piel, self.lejos, self.U, self.s = ({} for _ in range(7))
        for v in VISTAS:
            pelo = melena.pelo_de(C, v); m = C.m[v].astype(bool); ppm = C.ppm[v]
            firme = cv2.morphologyEx(pelo.astype(np.uint8), cv2.MORPH_OPEN, disco(1))        # sin los pelillos sueltos de un par de pixeles
            cerrado = cv2.morphologyEx(firme, cv2.MORPH_CLOSE, disco(CIERRA * ppm / 2))
            macizo = cv2.morphologyEx(cerrado, cv2.MORPH_OPEN, disco(MECHON * ppm / 2))
            talla = (cv2.erode(macizo, disco(METE * ppm)) if METE > 0 else macizo).astype(bool)
            self.pelo[v] = pelo; self.suave[v] = cv2.GaussianBlur(pelo.astype(np.float32), (0, 0), 0.6)
            self.talla[v] = talla; self.piel[v] = m & ~talla
            self.lejos[v] = (cv2.distanceTransform((~(m & ~talla)).astype(np.uint8), cv2.DIST_L2, 5) / ppm).astype(np.float32)
            self.U[v] = None
            sg = max(0.6, 0.45 * paso * ppm)                    # lo que la rejilla alcanza a ver
            self.s[v] = dict(talla=cv2.GaussianBlur(talla.astype(np.float32), (0, 0), sg), piel=cv2.GaussianBlur(self.piel[v].astype(np.float32), (0, 0), sg))
        self.anclas = []
        if orejas is not None:
            self.anclas = melena.anclas_de_lado(C, partes, self.pelo['lado'], orejas)
            if self.anclas: self.U['lado'] = campo_de_anclas(self.anclas, C.m['lado'].shape, 0.025 * C.ppm['lado'])
    def a_hoja(self, v, p):
        """Donde cae en la hoja cada punto del modelo (en pixeles, por indice), con el corrimiento de la cara en la vista de lado."""
        xy = self.C.a_hoja(v, p)
        if self.U[v] is not None: xy = xy + muestra(self.U[v], xy + 0.5)
        return xy
    def de_hoja(self, v, xy, f):
        """Lo contrario: los puntos del espacio que caen en xy (n,2) de la hoja de la vista v y quedan al fondo f de quien la mira."""
        C = self.C; a = melena.EJE[v]; s = melena.SIGNO[v]; xy = np.asarray(xy, np.float64)
        p = np.zeros((len(xy), 3))
        if v == 'frente': p[:, 1] = f
        elif v == 'espalda': p[:, 1] = -np.asarray(f)
        else: p[:, 0] = f
        p[:, a] = s * (xy[:, 0] - C.col0[v]) / C.ppm[v]; p[:, 2] = C.z_de(v, xy[:, 1])
        for _ in range(8):
            err = self.a_hoja(v, p) - xy
            p[:, a] -= s * err[:, 0] / C.ppm[v]; p[:, 2] += err[:, 1] / C.ppm[v]
        return p


def previo(V, R, e):
    """Donde podria haber pelo: dentro del ovalo de cada altura (hasta donde llegan las siluetas), o pegado a la piel."""
    C = V.C; h = R.paso; nz = R.n[2]; xi, xd, yf, yb = (np.full(nz, np.nan) for _ in range(4))
    fila_de = lambda v, z: int(round(float(C.a_hoja(v, np.array([[0.0, 0.0, z]]))[0, 1])))
    for k, z in enumerate(R.ejes[2]):
        xs = []
        for v, signo in (('frente', 1), ('espalda', -1)):
            f = fila_de(v, z)
            if 0 <= f < V.talla[v].shape[0]:
                c = np.where(V.talla[v][f])[0]
                if len(c): xs += [signo * (c.min() - C.col0[v]) / C.ppm[v], signo * (c.max() - C.col0[v]) / C.ppm[v]]
        if xs: xi[k], xd[k] = min(xs), max(xs)
        f = fila_de('lado', z)
        if 0 <= f < V.talla['lado'].shape[0]:
            c = np.where(V.talla['lado'][f])[0]; cm = np.where(C.m['lado'][f])[0]
            if len(c): yb[k] = -(c.min() - C.col0['lado']) / C.ppm['lado']          # col = col0 - y*ppm: la columna menor es lo de mas atras
            if len(cm): yf[k] = -(cm.max() - C.col0['lado']) / C.ppm['lado']
    def liso(a):
        vale = np.isfinite(a)
        if vale.sum() < 5: return a
        b = np.interp(np.arange(nz), np.where(vale)[0], a[vale]); b = ndimage.gaussian_filter1d(ndimage.median_filter(b, 5), 1.5)
        b[~vale] = np.nan; return b
    xi, xd, yf, yb = liso(xi), liso(xd), liso(yf), liso(yb)
    X = R.ejes[0][:, None]; Y = R.ejes[1][None, :]
    P = np.zeros(R.n, np.float32)
    for k in range(nz):
        if not (np.isfinite(xi[k]) and np.isfinite(yb[k]) and np.isfinite(yf[k])): continue
        cy = (yf[k] + yb[k]) / 2; b = max((yb[k] - yf[k]) / 2, 1e-3) + HOLGURA
        a = np.where(X < 0, max(-xi[k], 1e-3), max(xd[k], 1e-3)) + HOLGURA
        q = 1 - (np.abs(X) / a) ** OVALO - (np.abs(Y - cy) / b) ** OVALO
        P[:, :, k] = np.clip(q * (np.minimum(a, b) / OVALO) / h + 0.5, 0, 1)
    return np.maximum(P, np.clip((CAPA - e) / h + 0.5, 0, 1))


def permisos(V, R, lo, hi, lo_fino):
    """Lo que cada vista deja ser pelo, en cada punto de la rejilla (de 0 a 1), y lo que cada vista quiere ver de pelo."""
    C = V.C; h = R.paso; nx, ny, nz = R.n; K = {}; quiere = {}
    paso = lambda d: np.clip(d / h + 0.5, 0, 1)
    def en_ejes(v, ejes, fondo=None):
        """Las imagenes de la vista sobre dos ejes de la rejilla; el tercero, a la altura `fondo` (por punto) o a cero."""
        A, B = np.meshgrid(R.ejes[ejes[0]], R.ejes[ejes[1]], indexing='ij'); p = np.zeros(A.shape + (3,)); p[..., ejes[0]] = A; p[..., ejes[1]] = B
        if fondo is not None: p[..., 3 - ejes[0] - ejes[1]] = fondo
        xy = (V.a_hoja(v, p.reshape(-1, 3)) + 0.5).reshape(A.shape + (2,)).astype(np.float32)
        return muestrea(V.s[v]['talla'], xy), muestrea(V.s[v]['piel'], xy), muestrea(V.lejos[v], xy)

    # ---- de frente: la camara no esta en el infinito; se mira loncha a loncha de fondo ----
    hay = np.isfinite(lo[1]); sup = np.where(hay, lo[1], 0.0)
    hay_f = np.isfinite(lo_fino); sup_f = np.where(hay_f, lo_fino, 0.0)          # la piel sin las orejas: el pelo se afina sobre la cara, no por delante de la oreja
    Xg, Zg = np.meshgrid(R.ejes[0], R.ejes[2], indexing='ij')
    Kf = np.empty(R.n, np.float32)
    for j, y in enumerate(R.ejes[1]):
        p = np.stack([Xg, np.full_like(Xg, y), Zg], -1).reshape(-1, 3)
        xy = (C.a_hoja('frente', p) + 0.5).reshape(nx, nz, 2).astype(np.float32)
        c = muestrea(V.s['frente']['talla'], xy); s = muestrea(V.s['frente']['piel'], xy); d = muestrea(V.lejos['frente'], xy)
        tras = np.where(hay, paso(y - sup), 0.0)                              # detras de lo primero que se ve
        fino = np.where(hay_f, paso(FINO0 + FINO_S * d - (sup_f - y)), 1.0)   # no mas grueso, por delante de la piel, de lo que toca
        Kf[:, j, :] = c * fino + s * tras
    K['frente'] = Kf
    quiere['frente'] = en_ejes('frente', (0, 2), np.where(hay, lo[1], -0.03))[0] > 0.5

    # ---- de lado: lo que la hoja ensena del lado derecho vale tambien para el izquierdo, en espejo. Aqui el pelo no se
    #      afina junto a la piel: la melena llega con todo su grueso hasta el borde de la oreja (de frente la tapa; de lado, la deja ver) ----
    c, s, d = en_ejes('lado', (1, 2))                                           # [y, z]
    hay = np.isfinite(lo[0]) & np.isfinite(hi[0])
    X = R.ejes[0][:, None, None].astype(np.float32)
    dD = np.where(hay, lo[0], 0.0).astype(np.float32)[None] - X                 # por delante de la piel, visto desde su derecha
    dI = X - np.where(hay, hi[0], 0.0).astype(np.float32)[None]                 # y desde su izquierda
    dentro = np.where(hay[None], paso(-dD) * paso(-dI), 0.0)
    K['lado'] = (c[None] + s[None] * dentro).astype(np.float32)
    quiere['lado'] = c > 0.5

    # ---- de espaldas ----
    c, s, d = en_ejes('espalda', (0, 2))                                        # [x, z]
    hay = np.isfinite(hi[1]); Y = R.ejes[1][None, :, None].astype(np.float32)
    tras = np.where(hay[:, None, :], paso(np.where(hay, hi[1], 0.0).astype(np.float32)[:, None, :] - Y), 0.0)
    K['espalda'] = (c[:, None, :] + s[:, None, :] * tras).astype(np.float32)
    quiere['espalda'] = c > 0.5
    return K, quiere


def visto(D, lo, hi, R):
    """Lo que de un volumen de pelo ve cada vista: las celdas con pelo que quedan por delante del cuerpo."""
    X = R.ejes[0][:, None, None]; Y = R.ejes[1][None, :, None]
    return {'frente': D & ~(Y >= lo[1][:, None, :]), 'espalda': D & ~(Y <= hi[1][:, None, :]), 'lado': D & ~(X >= lo[0][None])}


def mancha(V, R, v, celdas):
    """La silueta, en la hoja de la vista v, de unas celdas de la rejilla."""
    C = V.C; alto, ancho = C.m[v].shape; i = np.argwhere(celdas)
    m = np.zeros((alto, ancho), np.uint8)
    if not len(i): return m.astype(bool)
    p = R.o + R.paso * i; xy = np.round(V.a_hoja(v, p)).astype(int); r = int(math.ceil(R.paso * C.ppm[v])) + 1
    for dy in range(-(r // 2), r - r // 2):
        for dx in range(-(r // 2), r - r // 2):
            x = xy[:, 0] + dx; y = xy[:, 1] + dy; vale = (x >= 0) & (x < ancho) & (y >= 0) & (y < alto)
            m[y[vale], x[vale]] = 1
    return cv2.erode(m, np.ones((2, 2), np.uint8)).astype(bool)


def talla(C, partes, orejas=None, R=None, ver=None):
    """El casco: en cada punto de la rejilla, de 0 (no hay pelo) a 1 (hay). partes: las mallas del modelo ({'cuerpo':
       (vertices, triangulos), 'chaqueta': ...}), sin el pelo. Devuelve tambien lo que cada punto queda fuera del cuerpo,
       la rejilla y lo que dicen las vistas."""
    R = R or Rejilla(); V = Vistas(C, partes, orejas, R.paso)
    h = R.paso
    lo, hi = tapas(list(partes.values()), R); e = fuera_de(lo, hi, R)
    fuera = np.clip((e - MARGEN) / h + 0.5, 0, 1)
    co, tv = partes['cuerpo']
    lo_fino = tapas([(co, tv[~orejas[tv].any(1)])] + [x for k, x in partes.items() if k != 'cuerpo'], R)[0][1] if orejas is not None else lo[1]
    K, quiere = permisos(V, R, lo, hi, lo_fino)
    F = np.minimum(np.minimum(previo(V, R, e), fuera), np.minimum(np.minimum(K['frente'], K['lado']), K['espalda']))
    todo = (F > 0.5).sum()

    # ---- solo lo macizo, y de una pieza ----
    macizo = ndimage.binary_opening(F > 0.5, structure=ndimage.generate_binary_structure(3, 1), iterations=GRUESO)
    marcas, n = ndimage.label(macizo)
    if n > 1:
        tam = ndimage.sum(macizo, marcas, np.arange(1, n + 1)); macizo &= ~np.isin(marcas, np.where(tam < 1.0e-6 / h ** 3)[0] + 1)      # ni trozos de menos de 1 cm3
    F = np.where(ndimage.binary_dilation(macizo, structure=ndimage.generate_binary_structure(3, 3)), F, 0)
    F = ndimage.gaussian_filter(F, 0.5)
    print('pelo: el casco mide %.0f cm3 (lo que casa con las tres vistas, %.0f; lo fino queda para las tarjetas)' % (1e6 * (F > 0.5).sum() * h ** 3, 1e6 * todo * h ** 3), flush=True)

    # ---- como queda, visto por cada vista ----
    if ver:
        ve = visto(F > 0.5, lo, hi, R); trozos = []
        for v in VISTAS:
            m = mancha(V, R, v, ve[v]); img = C.img[v].copy()
            de_mas = m & ~cv2.dilate(V.pelo[v].astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool); de_menos = V.pelo[v] & ~m
            img[de_mas] = (0.5 * img[de_mas] + 0.5 * np.array([255, 40, 40])).astype(np.uint8); img[de_menos] = (0.5 * img[de_menos] + 0.5 * np.array([255, 230, 0])).astype(np.uint8)
            trozos.append(img)
        alto = max(t.shape[0] for t in trozos); lienzo = np.full((alto, sum(t.shape[1] for t in trozos) + 40, 3), 255, np.uint8); x = 0
        for t in trozos: lienzo[:t.shape[0], x:x + t.shape[1]] = t; x += t.shape[1] + 20
        cv2.imwrite(ver, cv2.cvtColor(lienzo, cv2.COLOR_RGB2BGR))
    return F, e, R, V


def superficie(F, R, iso=0.5):
    """La malla que envuelve el volumen (redes de superficie): un vertice por celda que el borde cruza, y un cuadro por
       cada arista de la rejilla que lo atraviesa. Devuelve vertices (en metros) y triangulos, mirando hacia fuera."""
    D = F > iso; nx, ny, nz = F.shape
    cuenta = np.zeros((nx - 1, ny - 1, nz - 1), np.uint8)
    for i in (0, 1):
        for j in (0, 1):
            for k in (0, 1): cuenta += D[i:nx - 1 + i, j:ny - 1 + j, k:nz - 1 + k]
    activa = (cuenta > 0) & (cuenta < 8); idx = np.argwhere(activa); m = len(idx)
    numero = np.full(activa.shape, -1, np.int64); numero[activa] = np.arange(m)
    suma = np.zeros((m, 3)); cruces = np.zeros(m)
    for eje in range(3):
        for u in (0, 1):
            for w in (0, 1):
                a = [0, 0, 0]; b = [0, 0, 0]; otros = [k for k in range(3) if k != eje]
                a[otros[0]] = b[otros[0]] = u; a[otros[1]] = b[otros[1]] = w; b[eje] = 1
                pa = idx + np.array(a); pb = idx + np.array(b)
                fa = F[pa[:, 0], pa[:, 1], pa[:, 2]].astype(np.float64); fb = F[pb[:, 0], pb[:, 1], pb[:, 2]].astype(np.float64)
                cruza = (fa > iso) != (fb > iso)
                t = np.where(cruza, (iso - fa) / np.where(cruza, fb - fa, 1.0), 0.0)
                suma += np.where(cruza[:, None], pa + t[:, None] * (pb - pa), 0.0); cruces += cruza
    v = R.o + R.paso * suma / np.maximum(cruces, 1)[:, None]
    cuadros = []
    for eje in range(3):
        b, c = [k for k in range(3) if k != eje]
        s1 = [slice(None)] * 3; s2 = [slice(None)] * 3
        s1[eje] = slice(0, F.shape[eje] - 1); s2[eje] = slice(1, F.shape[eje])
        s1[b] = s2[b] = slice(1, F.shape[b] - 1); s1[c] = s2[c] = slice(1, F.shape[c] - 1)
        p = np.argwhere(D[tuple(s1)] != D[tuple(s2)]); p[:, b] += 1; p[:, c] += 1
        primero = D[p[:, 0], p[:, 1], p[:, 2]]
        def celda(db, dc):
            q = p.copy(); q[:, b] -= db; q[:, c] -= dc
            return numero[q[:, 0], q[:, 1], q[:, 2]]
        q4 = np.stack([celda(1, 1), celda(0, 1), celda(0, 0), celda(1, 0)], 1)
        hacia_mas = primero if eje != 1 else ~primero            # (b-,c-),(b+,c-),(b+,c+),(b-,c+) mira hacia +eje, salvo en el eje y
        q4[~hacia_mas] = q4[~hacia_mas][:, ::-1]
        cuadros.append(q4[(q4 >= 0).all(1)])
    q = np.concatenate(cuadros)
    t = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
    return v, t


def vecinos(n, t):
    i = np.concatenate([t[:, 0], t[:, 1], t[:, 2], t[:, 1], t[:, 2], t[:, 0]]); j = np.concatenate([t[:, 1], t[:, 2], t[:, 0], t[:, 0], t[:, 1], t[:, 2]])
    A = sp.csr_matrix((np.ones(len(i)), (i, j)), shape=(n, n)); A.data[:] = 1
    return A, np.maximum(np.asarray(A.sum(1)).ravel(), 1)


def alisa(v, t, vueltas=8, lam=0.5, mu=-0.53):
    """Quita el escalon de las celdas sin encoger la forma (una pasada que encoge y otra que devuelve)."""
    A, grado = vecinos(len(v), t)
    for _ in range(vueltas):
        for f in (lam, mu): v = v + f * ((A @ v) / grado[:, None] - v)
    return v


def solo_usados(v, t):
    usados = np.zeros(len(v), bool); usados[t.reshape(-1)] = True
    nuevo = np.cumsum(usados) - 1
    return v[usados], nuevo[t]


def sin_forro(v, t, e, R):
    """Fuera las caras que dan a la piel (el forro del volumen): no se ven nunca, y si la textura abre un claro entre
       mechones, lo que debe asomar por el es la piel."""
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    n = np.cross(b - a, c - a); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12); centro = (a + b + c) / 3
    aqui = R.en(e, centro); alla = R.en(e, centro + 2.5 * R.paso * n)
    forro = (aqui < MARGEN + 3 * R.paso) & (alla < aqui - 0.8 * R.paso)
    return solo_usados(v, t[~forro])


def trozos_grandes(v, t, menor):
    """La malla sin sus trozos sueltos de menos de `menor` triangulos."""
    A, _ = vecinos(len(v), t)
    n, marca = csgraph.connected_components(A, directed=False)
    por_trozo = np.bincount(marca[t[:, 0]], minlength=n)
    return solo_usados(v, t[por_trozo[marca[t[:, 0]]] >= menor])


def malla(F, e, R, alisado=10):
    v, t = superficie(F, R)
    v = alisa(v, t, alisado)
    v, t = sin_forro(v, t, e, R)
    v, t = trozos_grandes(v, t, 60)
    return v, t


def _malla_de(me, v, t):
    me.vertices.add(len(v)); me.vertices.foreach_set('co', np.asarray(v, np.float32).reshape(-1))
    me.loops.add(len(t) * 3); me.loops.foreach_set('vertex_index', np.asarray(t, np.int32).reshape(-1))
    me.polygons.add(len(t)); me.polygons.foreach_set('loop_start', np.arange(0, len(t) * 3, 3, dtype=np.int32)); me.polygons.foreach_set('loop_total', np.full(len(t), 3, np.int32))
    me.update(calc_edges=True)


def aligera(v, t, caras):
    """La misma malla con menos triangulos (los quita Blender, donde menos se nota)."""
    import bpy
    if len(t) <= caras: return np.asarray(v, np.float64), np.asarray(t, np.int64)
    me = bpy.data.meshes.new('aligera'); _malla_de(me, v, t); me.validate()
    ob = bpy.data.objects.new('aligera', me); bpy.context.scene.collection.objects.link(ob)
    for o in bpy.context.view_layer.objects: o.select_set(False)
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    mod = ob.modifiers.new('aligera', 'DECIMATE'); mod.ratio = caras / len(t)
    bpy.ops.object.modifier_apply(modifier=mod.name)
    me.validate(); me.calc_loop_triangles()
    v2 = np.zeros(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', v2)
    t2 = np.zeros(len(me.loop_triangles) * 3, np.int32); me.loop_triangles.foreach_get('vertices', t2)
    bpy.data.objects.remove(ob, do_unlink=True); bpy.data.meshes.remove(me)
    return solo_usados(v2.reshape(-1, 3).astype(np.float64), t2.reshape(-1, 3).astype(np.int64))


def objeto(v, t, esq, material, nombre='pelo'):
    """La malla del pelo (casco y tarjetas), hecha objeto de Blender y colgada del hueso de la cabeza. Sin despliegue
       todavia. Los vertices quedan en el orden en que se dan."""
    import bpy
    me = bpy.data.meshes.new(nombre); _malla_de(me, v, t)
    if me.validate(verbose=False): print('pelo: la malla tenia fallos y se han corregido', flush=True)
    assert len(me.vertices) == len(v), 'la malla del pelo ha perdido vertices'
    ob = bpy.data.objects.new(nombre, me); bpy.context.scene.collection.objects.link(ob)
    for p in me.polygons: p.use_smooth = True
    me.materials.append(material); me.name = nombre; ob.name = nombre
    g = ob.vertex_groups.new(name='mixamorig:Head'); g.add(list(range(len(me.vertices))), 1.0, 'REPLACE')
    ob.parent = esq; mod = ob.modifiers.new('Armature', 'ARMATURE'); mod.object = esq
    print('pelo: malla de %d vertices y %d triangulos' % (len(me.vertices), sum(len(p.vertices) - 2 for p in me.polygons)), flush=True)
    return ob


def pon_despliegue(ob, tuv):
    """Guarda en la malla el despliegue de sus triangulos (m,3,2), en el orden de sus loop_triangles."""
    me = ob.data; me.calc_loop_triangles()
    tl = np.array([t.loops for t in me.loop_triangles], np.int64)
    uv = np.zeros((len(me.loops), 2), np.float32); uv[tl.reshape(-1)] = tuv.reshape(-1, 2)
    capa = me.uv_layers.new(name='UVMap') if not me.uv_layers else me.uv_layers[0]
    capa.data.foreach_set('uv', uv.reshape(-1)); me.update()


MIRAS = (('frente', 'frente', lambda c: c[:, 1], lambda n: -n[..., 1]), ('espalda', 'espalda', lambda c: -c[:, 1], lambda n: n[..., 1]),
         ('derecha', 'lado', lambda c: c[:, 0], lambda n: -n[..., 0]), ('izquierda', 'lado', lambda c: -c[:, 0], lambda n: n[..., 0]))
MIRA_DE = {nombre: (v, fondo, de_cara) for nombre, v, fondo, de_cara in MIRAS}
ORDEN = ('frente', 'derecha', 'espalda')                        # las miradas que la hoja dibuja, por orden de voz (su lado izquierdo no esta dibujado)
MARCA = {'frente': 3, 'derecha': 1, 'espalda': 2}               # hacia donde mira cada una, como en el despliegue: eje*2 + (hacia menos)
# cuanto pesa el color de cada vista segun lo de cara que mire al punto (c, de 0 a 1). La de frente manda en todo lo que
# alcanza a ver: asi el modelo, visto de frente, lleva el dibujo de frente hasta casi el canto
PESO = {'frente': lambda c: 3.0 * piel.blando(0.1, 0.5, c), 'espalda': lambda c: c ** 4, 'derecha': lambda c: c ** 4, 'izquierda': lambda c: 0.6 * c ** 4}


class Miradas:
    """Lo que tapa a que, visto desde cada lado de la hoja: a que fondo queda lo primero que se ve, sin el pelo (`sin`) y con el (`con`)."""
    def __init__(self, C, V, partes):
        self.C, self.V = C, V; self.con, self.sin, self.falta = {}, {}, {}
        self.cuerpo = [(c, t[(c[t][:, :, 2] > 1.30).all(1)]) for c, t in partes.values()]
        for nombre, v, fondo, de_cara in MIRAS:
            alto, ancho = C.m[v].shape; self.sin[nombre] = self.tapa(v, fondo, self.cuerpo, ancho, alto)
    def tapa(self, v, fondo, objs, ancho, alto):
        xy = np.concatenate([self.V.a_hoja(v, c)[t] for c, t in objs]); z = np.concatenate([fondo(c)[t] for c, t in objs])
        zb = pinta_tri((xy + 0.5).astype(np.float32), z[..., None].astype(np.float32), ancho, alto, fondo_tri=z.astype(np.float32))[2]
        return np.where(np.isfinite(zb), zb, 1e3).astype(np.float32)
    def pelo(self, nombre, co, tv):
        """A que fondo queda una malla de pelo, vista desde un lado (1000: no esta)."""
        v, fondo, _ = MIRA_DE[nombre]; alto, ancho = self.C.m[v].shape
        return self.tapa(v, fondo, [(co, tv)], ancho, alto)


def rellena(valor, sabido):
    """Lleva con suavidad a toda la imagen unos valores que solo se saben en parte (sabido: de 0 a 1)."""
    w = sabido.astype(np.float32); v = np.where(w > 0, valor, 0).astype(np.float32) * w
    pila = [(v, w)]
    while min(pila[-1][0].shape) > 4:
        v, w = pila[-1]; pila.append((cv2.pyrDown(v), cv2.pyrDown(w)))
    v, w = pila[-1]; r = v / np.maximum(w, 1e-6)
    for v, w in reversed(pila[:-1]):
        sube = cv2.pyrUp(r, dstsize=(v.shape[1], v.shape[0])); a = np.clip(w, 0, 1)
        r = a * v / np.maximum(w, 1e-6) + (1 - a) * sube
    return r


def tarjetas(C, V, miradas, co, tv, ver=None):
    """Al casco (co, tv) le anade las tarjetas: por orden de voz, cada vista pone una lamina donde su hoja tiene pelo y
       lo hecho hasta entonces no lo ensena (si hace bulto: el filo del contorno, no). La lamina va de cara a la vista:
       tendida sobre la piel si la hay detras (a poco mas de un milimetro), y si no, siguiendo el fondo de lo de al lado.
       Deja en `miradas.falta` donde hace falta cada una (la textura la quita de lo demas).
       Devuelve los vertices y triangulos de todo y, de cada vertice, de que es: 0 casco; 1, 2 y 3, tarjeta de la vista
       de frente, de lado y de espaldas. Deja en `miradas.con` a que fondo queda todo ello."""
    u8 = lambda m: m.astype(np.uint8)
    cos, tvs, etq = [np.asarray(co, np.float64)], [np.asarray(tv, np.int64)], [np.zeros(len(co), np.int8)]; n = len(co)
    D = {nombre: miradas.pelo(nombre, cos[0], tvs[0]) for nombre in miradas.sin}; trozos = []
    for k, nombre in enumerate(ORDEN, 1):
        v, fondo, de_cara = MIRA_DE[nombre]; alto, ancho = C.m[v].shape; ppm = C.ppm[v]
        Db = miradas.sin[nombre]; Dh = D[nombre]; hay = Db < 500
        H = Dh < np.minimum(Db, 500)                            # donde lo hecho ya ensena pelo
        falta = V.pelo[v] & ~H
        # solo lo que hace bulto (un mechon, unas puntas, una sien): el filo de un par de pixeles a lo largo del contorno
        # no merece una lamina, que desde los otros lados se veria como una aleta
        nucleo = cv2.morphologyEx(u8(falta), cv2.MORPH_OPEN, disco(MENUDO * ppm / 2))
        falta &= cv2.dilate(nucleo, disco(0.0015 * ppm)) > 0
        if ver:
            img = C.img[v].copy(); img[falta] = (0.4 * img[falta] + 0.6 * np.array([255, 230, 0])).astype(np.uint8)
            sobra = H & ~V.pelo[v]; img[sobra] = (0.4 * img[sobra] + 0.6 * np.array([255, 40, 40])).astype(np.uint8); trozos.append(img)
        miradas.falta[nombre] = cv2.GaussianBlur(cv2.dilate(u8(falta), np.ones((5, 5), np.uint8)).astype(np.float32), (0, 0), 0.7)      # donde hace falta la tarjeta, con un par de pixeles de solape
        if not falta.any(): continue
        zona = cv2.dilate(u8(falta), disco(0.0009 * ppm)) > 0
        banda = H & (cv2.dilate(u8(falta), disco(0.0012 * ppm)) > 0)                # el canto de lo hecho, junto a lo que falta
        S = np.where(hay, Db - MARGEN_T, 0).astype(np.float32)                      # tendida sobre la piel
        cerca = cv2.dilate(u8(zona), disco(0.003 * ppm)) > 0
        Z2 = rellena(np.where(banda, Dh, S), banda | (hay & cerca))                 # y donde no hay piel detras, sigue a lo de al lado
        Zc = cv2.GaussianBlur(np.where(hay, S, Z2).astype(np.float32), (0, 0), 1.2)
        Zc = np.where(hay, np.minimum(Zc, S), Zc).astype(np.float32)
        # la lamina: una red de cuadros sobre la hoja
        g = RED; nby, nbx = -(-alto // g), -(-ancho // g)
        Zp = np.zeros((nby * g, nbx * g), bool); Zp[:alto, :ancho] = zona
        by, bx = np.nonzero(Zp.reshape(nby, g, nbx, g).any(axis=(1, 3)))
        nodo = np.zeros((nby + 1, nbx + 1), bool)
        for dy in (0, 1):
            for dx in (0, 1): nodo[by + dy, bx + dx] = True
        num = np.full(nodo.shape, -1, np.int64); num[nodo] = np.arange(nodo.sum())
        fy, fx = np.nonzero(nodo)
        xy = np.stack([fx * g - 0.5, fy * g - 0.5], 1).astype(np.float64)           # por indice de pixel: las esquinas de los cuadros
        f = muestra(Zc, np.clip(xy + 0.5, 0.5, [ancho - 0.5, alto - 0.5]).astype(np.float32)).astype(np.float64)
        p = V.de_hoja(v, xy, f)
        q = np.stack([num[by, bx], num[by, bx + 1], num[by + 1, bx + 1], num[by + 1, bx]], 1)
        fq = f[q]; q = q[fq.max(1) - fq.min(1) < 0.025]                             # sin los cuadros que cruzan un salto de fondo de verdad (sobre piel muy de canto, el fondo cambia mucho de un cuadro a otro)
        t = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
        if de_cara(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])).sum() < 0: t = t[:, ::-1]
        p, t = solo_usados(p, t)
        print('pelo: tarjetas de %s: %.1f cm2 de pelo que lo hecho no ensenaba (el %.0f%% del de su hoja), en %d triangulos'
              % (nombre, 1e4 * falta.sum() / ppm ** 2, 100 * falta.sum() / max(V.pelo[v].sum(), 1), len(t)), flush=True)
        for otra in D: D[otra] = np.minimum(D[otra], miradas.pelo(otra, p, t))
        cos.append(p); tvs.append(t + n); etq.append(np.full(len(p), k, np.int8)); n += len(p)
    for nombre in D: miradas.con[nombre] = np.minimum(miradas.sin[nombre], D[nombre])
    if ver and trozos:
        alto = max(t.shape[0] for t in trozos); lienzo = np.full((alto, sum(t.shape[1] for t in trozos) + 40, 3), 255, np.uint8); x = 0
        for t in trozos: lienzo[:t.shape[0], x:x + t.shape[1]] = t; x += t.shape[1] + 20
        cv2.imwrite(ver, cv2.cvtColor(lienzo, cv2.COLOR_RGB2BGR))
    return np.concatenate(cos), np.concatenate(tvs), np.concatenate(etq)


def despliega(co, tv, V, N, etiqueta=None, densidad=None, margen=4):
    """El despliegue del pelo para su textura, por ejes: cada triangulo se proyecta, sin girarlo, a lo largo del eje al
       que mas mira, de modo que la textura de lo que mira de frente es la hoja de frente punto por punto (y lo mismo de
       lado y de espaldas): ni giros ni trama. Las tarjetas (etiqueta, por vertice), a lo largo del eje de su vista y a
       trozos. Las islas se empaquetan todas a la misma escala. Devuelve (m,3,2), de 0 a 1, y los pixeles por metro."""
    a, b, c = co[tv[:, 0]], co[tv[:, 1]], co[tv[:, 2]]
    n = np.cross(b - a, c - a); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12); centro = (a + b + c) / 3
    # hacia donde mira cada triangulo, alisado por la malla: islas grandes, no un mosaico
    nv = sastre.normales(co, tv); A, grado = vecinos(len(co), tv)
    for _ in range(6): nv = nv + (A @ nv) / grado[:, None]; nv /= np.maximum(np.linalg.norm(nv, axis=1, keepdims=True), 1e-12)
    ns = nv[tv].mean(1); ns = np.where((ns * n).sum(1, keepdims=True) > 0.3, ns, n)          # sin perder de vista hacia donde mira de verdad
    eje = np.abs(ns).argmax(1); marca = eje * 2 + (ns[np.arange(len(ns)), eje] < 0)
    grupo = np.zeros(len(tv), np.int64); te = np.zeros(len(tv), np.int8) if etiqueta is None else etiqueta[tv[:, 0]]
    for k, nombre in enumerate(ORDEN, 1):
        sel = te == k
        if not sel.any(): continue
        xy = V.a_hoja(MIRA_DE[nombre][0], centro[sel])
        marca[sel] = MARCA[nombre]; grupo[sel] = k * 1000000 + np.floor(xy[:, 1] / TESELA).astype(np.int64) * 1000 + np.floor(xy[:, 0] / TESELA).astype(np.int64)
    # los triangulos vecinos (comparten arista)
    ar = np.concatenate([tv[:, [0, 1]], tv[:, [1, 2]], tv[:, [2, 0]]]); ar.sort(1); de = np.tile(np.arange(len(tv)), 3)
    clave = ar[:, 0].astype(np.int64) * (len(co) + 1) + ar[:, 1]; orden = np.argsort(clave, kind='stable'); clave = clave[orden]; de = de[orden]
    igual = clave[1:] == clave[:-1]; i, j = de[:-1][igual], de[1:][igual]
    def islas(marca):
        mismo = (marca[i] == marca[j]) & (grupo[i] == grupo[j])
        A = sp.csr_matrix((np.ones(mismo.sum()), (i[mismo], j[mismo])), shape=(len(tv), len(tv)))
        return csgraph.connected_components(A, directed=False)
    for _ in range(3):                                          # las islas minimas del casco, a la marca de la vecina con la que lindan
        k, isla = islas(marca); tam = np.bincount(isla, minlength=k); chica = (tam[isla] < 8) & (te == 0)
        if not chica.any(): break
        cambia = chica[i] & ~chica[j] & (marca[i] != marca[j]) & (te[j] == 0); marca[i[cambia]] = marca[j[cambia]]
        cambia = chica[j] & ~chica[i] & (marca[i] != marca[j]) & (te[i] == 0); marca[j[cambia]] = marca[i[cambia]]
    k, isla = islas(marca)
    # cada isla, proyectada a lo largo de su eje
    otros = np.array([[1, 2], [0, 2], [0, 1]])[marca // 2]
    uv = np.stack([np.take_along_axis(co[tv], otros[:, None, :1].repeat(3, 1), 2)[..., 0], np.take_along_axis(co[tv], otros[:, None, 1:].repeat(3, 1), 2)[..., 0]], -1)     # (m,3,2), en metros
    lo = np.full((k, 2), np.inf); hi = np.full((k, 2), -np.inf)
    np.minimum.at(lo, isla, uv.min(1)); np.maximum.at(hi, isla, uv.max(1)); tam_m = hi - lo
    def empaqueta(d):
        w = np.ceil(tam_m[:, 0] * d).astype(int) + 2 * margen; h = np.ceil(tam_m[:, 1] * d).astype(int) + 2 * margen
        sitio = np.zeros((k, 2), int); x = y = alto_fila = 0
        for q in np.argsort(-h, kind='stable'):
            if w[q] > N: return None
            if x + w[q] > N: x = 0; y += alto_fila; alto_fila = 0
            sitio[q] = (x, y); x += w[q]; alto_fila = max(alto_fila, h[q])
        return sitio if y + alto_fila <= N else None
    tope = densidad or 1.25 * max(V.C.ppm.values()); d0, d1 = 0.0, tope
    sitio = empaqueta(d1)
    if sitio is None:
        for _ in range(24):
            d = (d0 + d1) / 2; s = empaqueta(d)
            if s is None: d1 = d
            else: d0 = d; sitio = s
        d1 = d0
    px = sitio[isla][:, None, :] + margen + (uv - lo[isla][:, None, :]) * d1
    print('pelo: desplegado en %d islas, a %.0f pixeles por metro (la hoja, a %.0f)' % (k, d1, V.C.ppm['frente']), flush=True)
    return np.stack([px[..., 0] / N, 1 - px[..., 1] / N], -1).astype(np.float32), d1


def pinta(C, V, miradas, co, tv, tuv, etiqueta, N=2048):
    """La textura del pelo (N,N,4), de las tres vistas de la hoja de cabeza. El color de cada punto, de la vista que
       mejor lo mira (la de frente manda en todo lo que alcanza a ver; el lado izquierdo, del derecho en espejo, con menos
       voz); lo que ninguna ve (cantos, lo de abajo) se rellena por la malla. Y es pelo todo, salvo lo que una vista
       dibujada veria de pelo donde su hoja no lo tiene, por delante del cuerpo: eso se quita. Al casco, solo en lo que
       esa vista le ve de cara (de canto abriria rayas); a las tarjetas de esa vista y de las de menos voz, siempre."""
    import proyecta
    nv = sastre.normales(co, tv); A, grado = vecinos(len(co), tv)
    for _ in range(4): nv = nv + (A @ nv) / grado[:, None]; nv /= np.maximum(np.linalg.norm(nv, axis=1, keepdims=True), 1e-12)      # hacia donde mira, sin el grano de la malla
    pos, normal, hecho, extra = piel.extiende(co.astype(np.float32), nv.astype(np.float32), tv, tuv, N, extra=etiqueta.astype(np.float32))
    tarj = np.round(extra[..., 0]).astype(np.int8); P3 = pos.reshape(-1, 3).astype(np.float64)
    alfa = np.ones((N, N), np.float32); Col = np.zeros((N, N, 3), np.float32); Wc = np.zeros((N, N), np.float32)
    for nombre, v, fondo, de_cara in MIRAS:
        alto, ancho = C.m[v].shape
        cf = (V.a_hoja(v, P3) + 0.5).reshape(N, N, 2).astype(np.float32); f = fondo(P3).reshape(N, N)
        dentro = (cf[..., 0] > 1) & (cf[..., 0] < ancho - 1) & (cf[..., 1] > 1) & (cf[..., 1] < alto - 1)
        cara = de_cara(normal); pm = muestrea(V.suave[v], cf)                       # lo que la hoja tiene de pelo donde cae el punto
        # el color
        firme = cv2.erode(V.pelo[v].astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool)
        color = ensancha(C.img[v].astype(np.float32) / 255, firme, 40)[0]
        se_ve = (f < muestrea(miradas.con[nombre], cf) + 0.004) & hecho
        w = (PESO[nombre](np.clip(cara, 0, 1)) * se_ve * dentro * pm).astype(np.float32)
        Col += muestrea(color, cf) * w[..., None]; Wc += w
        # lo que sobra
        if nombre not in ORDEN: continue
        k = ORDEN.index(nombre) + 1
        ante = f < muestrea(miradas.sin[nombre], cf) - 0.0004
        de_canto = 1 - piel.blando(0.2, 0.45, np.abs(cara))
        alfa = np.minimum(alfa, 1 - (1 - pm) * ante * dentro * np.where(tarj == 0, 1 - de_canto, tarj >= k))
        alfa = np.where(tarj == k, np.minimum(alfa, muestrea(miradas.falta[nombre], cf)), alfa)      # y cada tarjeta, solo donde hace falta: bajo el casco no esta
    fia = np.clip((Wc - 0.02) / 0.06, 0, 1) * hecho
    color = Col / np.maximum(Wc, 1e-6)[..., None]
    relleno, parte = proyecta.por_la_malla(co, tv, tuv, N, color, fia, vueltas=300)
    textura = fia[..., None] * color + (1 - fia[..., None]) * relleno
    textura, _ = ensancha(textura, hecho, 16); alfa = np.where(hecho, alfa, ensancha(alfa[..., None], hecho, 16)[0][..., 0])
    print('pelo: las vistas le dan color al %.0f%% de su textura; lo que sobra a las vistas le quita el %.1f%%' % (100 * (fia[hecho] > 0.5).mean(), 100 * (alfa[hecho] < 0.5).mean()), flush=True)
    return np.dstack([np.clip(textura, 0, 1), np.clip(alfa, 0, 1)])
