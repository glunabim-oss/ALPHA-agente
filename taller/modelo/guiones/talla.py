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
   La hoja pinta las dos cosas, y lo hace vista por vista (los tres dibujos no casan del todo: una textura de color por
   vista, y de cada una lo que le sobra; quien pinta el pelo las mezcla segun desde donde se mire la cabeza): asi, desde
   cada lado de la hoja, el pelo es el de su dibujo."""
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
SOBRA_FONDO = 0.42                                              # en liv-pelo.png, lo que se sale del contorno de un dibujo por arriba: menos de 0.5 (no es pelo) pero mas de 0.3
MECHON_MARCA = 0.78                                             # y, en el cuarto canal, el mechon de la mejilla: girada la cabeza, manda en el el dibujo de frente
SUELTA_MARCA = (0.30, 0.42, 0.54)      # en el cuarto canal, las tarjetas: de que vista es cada una (de frente, de lado, de espaldas); solo se ensenan desde ella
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
        self.C = C; self.pelo, self.suave, self.talla, self.maciza, self.piel, self.lejos, self.U, self.s = ({} for _ in range(8))
        for v in VISTAS:
            m = C.m[v].astype(bool); ppm = C.ppm[v]; pelo = melena.sin_motas(melena.pelo_de(C, v), int(4e-5 * ppm ** 2))        # sin lo que parece pelo suelto en medio de la mejilla
            firme = cv2.morphologyEx(pelo.astype(np.uint8), cv2.MORPH_OPEN, disco(1))        # sin los pelillos sueltos de un par de pixeles
            cerrado = cv2.morphologyEx(firme, cv2.MORPH_CLOSE, disco(CIERRA * ppm / 2))
            macizo = cv2.morphologyEx(cerrado, cv2.MORPH_OPEN, disco(MECHON * ppm / 2))
            talla = (cv2.erode(macizo, disco(METE * ppm)) if METE > 0 else macizo).astype(bool)
            self.pelo[v] = pelo; self.suave[v] = cv2.GaussianBlur(pelo.astype(np.float32), (0, 0), 0.6)
            self.talla[v] = talla; self.piel[v] = m & ~talla
            self.maciza[v] = cv2.GaussianBlur(talla.astype(np.float32), (0, 0), 0.6)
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


def cada_vista_a_su_altura(C):
    """Deja las vistas de lado y de espaldas con la coronilla a la altura a la que cada una la dibuja (melena.casa_alturas
       las subia o bajaba a la de frente para que el volumen no quedara cortado). Con una textura por vista ya no hace
       falta: el casco se queda con lo que admiten las tres, y cada vista pone con sus tarjetas lo que a ella le falta."""
    for v in ('lado', 'espalda'): C.sube[v] = (C.sube[v][0], C.sube[v][1], 0.0)


def como_la_ve_el_visor(V, v, imagen, orden=cv2.INTER_LINEAR):
    """Una imagen de la hoja (o una mascara suya) de la vista v, llevada a como la retrata el visor: sin la perspectiva
       ni los corrimientos con los que la hoja se lleva al modelo. Asi se compara punto por punto con el retrato."""
    C = V.C; alto, ancho = C.m[v].shape; a = melena.EJE[v]; s = melena.SIGNO[v]
    col, fila = np.meshgrid(np.arange(ancho, dtype=np.float64), np.arange(alto, dtype=np.float64))
    p = np.zeros((alto * ancho, 3)); p[:, 1] = C.cam['centro'][1] if v == 'frente' else 0.0
    p[:, a] = s * (col.ravel() - C.col0[v]) / C.ppm[v]; p[:, 2] = (C.fila0[v] - fila.ravel()) / C.ppm[v]
    xy = V.a_hoja(v, p).reshape(alto, ancho, 2).astype(np.float32)
    return cv2.remap(np.ascontiguousarray(imagen), xy[..., 0], xy[..., 1], orden, borderMode=cv2.BORDER_REPLICATE)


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
PESO = {'frente': lambda c: 1.5 * c ** 3, 'espalda': lambda c: c ** 3, 'derecha': lambda c: c ** 3, 'izquierda': lambda c: 0.6 * c ** 3}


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
       Devuelve los vertices y triangulos de todo y, de cada vertice, de que es (0 casco; 1, 2 y 3, tarjeta de la vista
       de frente, de lado y de espaldas) y si va suelto (1: sin piel detras). Deja en `miradas.con` a que fondo queda todo."""
    u8 = lambda m: m.astype(np.uint8)
    cos, tvs, etq = [np.asarray(co, np.float64)], [np.asarray(tv, np.int64)], [np.zeros(len(co), np.int8)]; n = len(co)
    sueltas = [np.zeros(len(co), np.float32)]
    D = {nombre: miradas.pelo(nombre, cos[0], tvs[0]) for nombre in miradas.sin}; trozos = []
    for k, nombre in enumerate(ORDEN, 1):
        v, fondo, de_cara = MIRA_DE[nombre]; alto, ancho = C.m[v].shape; ppm = C.ppm[v]
        Db = miradas.sin[nombre]; Dh = D[nombre]; hay = Db < 500
        H = Dh < np.minimum(Db, 500)                            # donde lo hecho ya ensena pelo
        falta = V.pelo[v] & ~H
        # todo, salvo el filo de un pixel (eso es redondeo): cada lamina solo se ensena a su vista, asi que no estorba a las demas
        falta = cv2.morphologyEx(u8(falta), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)) > 0
        if ver:
            img = C.img[v].copy(); img[falta] = (0.4 * img[falta] + 0.6 * np.array([255, 230, 0])).astype(np.uint8)
            sobra = H & ~V.pelo[v]; img[sobra] = (0.4 * img[sobra] + 0.6 * np.array([255, 40, 40])).astype(np.uint8); trozos.append(img)
        miradas.falta[nombre] = cv2.GaussianBlur(cv2.dilate(u8(falta), np.ones((5, 5), np.uint8)).astype(np.float32), (0, 0), 0.7)      # donde hace falta la tarjeta, con un par de pixeles de solape
        if not falta.any(): continue
        zona = cv2.dilate(u8(falta), disco(0.0009 * ppm)) > 0
        banda = H & (cv2.dilate(u8(falta), disco(0.0012 * ppm)) > 0)                # el canto de lo hecho, junto a lo que falta
        # tendida sobre la piel, a MARGEN_T de ella medido de traves: donde la piel se ve de canto, el fondo ha de
        # apartarse mas para que la lamina no la roce
        gy, gx = np.gradient(np.where(hay, Db, 0).astype(np.float32)); cuesta = np.hypot(gx, gy) * ppm
        cuesta = cv2.erode(np.where(hay, cuesta, 1e3).astype(np.float32), np.ones((3, 3), np.uint8))       # en el filo de la figura el salto al vacio no es cuesta
        S = np.where(hay, Db - MARGEN_T * np.clip(np.sqrt(1 + cuesta ** 2), 1, 4), 0).astype(np.float32)
        cerca = cv2.dilate(u8(zona), disco(0.003 * ppm)) > 0
        cuelga = np.zeros((alto, ancho), bool)
        if nombre == 'frente':                              # la punta del mechon de la mejilla cuelga de la melena: no se tiende sobre la mandibula ni el cuello
            hz = C.fila0[v] - (V.z_ojos - 0.035) * ppm; cuelga[max(0, int(hz)):, :max(0, int(C.col0[v] - 0.030 * ppm))] = True
        sabido = banda | (hay & cerca & ~cuelga); valor = np.where(banda, Dh, S)
        Z2 = rellena(valor, sabido)                                                 # donde no hay piel detras, sigue a lo de al lado...
        suelto = zona & ~hay
        if suelto.any():                                                            # ...y plana, trozo a trozo: de canto no se ve
            nt, trozo = cv2.connectedComponents(u8(suelto))
            junto = ndimage.grey_dilation(trozo, footprint=disco(0.003 * ppm).astype(bool))
            junto = np.where(sabido, junto, 0); idx = np.arange(1, nt)
            med = np.atleast_1d(ndimage.median(valor, labels=junto, index=idx)); tiene = np.atleast_1d(ndimage.sum(sabido, labels=junto, index=idx)) > 0
            tabla = np.full(nt, np.nan, np.float32); tabla[1:][tiene] = med[tiene]
            plano = tabla[trozo]; Z2 = np.where(suelto & np.isfinite(plano), plano, Z2).astype(np.float32)
        Zc = cv2.GaussianBlur(np.where(hay & ~cuelga, S, Z2).astype(np.float32), (0, 0), 1.2)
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
        al_aire = muestra(hay.astype(np.float32), np.clip(xy + 0.5, 0.5, [ancho - 0.5, alto - 0.5]).astype(np.float32)) < 0.5
        q = np.stack([num[by, bx], num[by, bx + 1], num[by + 1, bx + 1], num[by + 1, bx]], 1)
        fq = f[q]; q = q[fq.max(1) - fq.min(1) < 0.025]                             # sin los cuadros que cruzan un salto de fondo de verdad (sobre piel muy de canto, el fondo cambia mucho de un cuadro a otro)
        t = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
        if de_cara(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])).sum() < 0: t = t[:, ::-1]
        usados = np.unique(t); al_aire = al_aire[usados]
        p, t = solo_usados(p, t)
        assert len(p) == len(al_aire)
        print('pelo: tarjetas de %s: %.1f cm2 de pelo que lo hecho no ensenaba (el %.0f%% del de su hoja), en %d triangulos'
              % (nombre, 1e4 * falta.sum() / ppm ** 2, 100 * falta.sum() / max(V.pelo[v].sum(), 1), len(t)), flush=True)
        for otra in D: D[otra] = np.minimum(D[otra], miradas.pelo(otra, p, t))
        cos.append(p); tvs.append(t + n); etq.append(np.full(len(p), k, np.int8)); sueltas.append(al_aire.astype(np.float32)); n += len(p)
    for nombre in D: miradas.con[nombre] = np.minimum(miradas.sin[nombre], D[nombre])
    if ver and trozos:
        alto = max(t.shape[0] for t in trozos); lienzo = np.full((alto, sum(t.shape[1] for t in trozos) + 40, 3), 255, np.uint8); x = 0
        for t in trozos: lienzo[:t.shape[0], x:x + t.shape[1]] = t; x += t.shape[1] + 20
        cv2.imwrite(ver, cv2.cvtColor(lienzo, cv2.COLOR_RGB2BGR))
    return np.concatenate(cos), np.concatenate(tvs), np.concatenate(etq), np.concatenate(sueltas)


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


LAMINAS = False                                                 # las laminas sueltas clavaban el ultimo 1% del contorno justo desde el sitio de cada dibujo, pero al girar un poco la cabeza flotaban junto a la oreja
VISTAS_DE_COLOR = ('frente', 'lado', 'espalda')                 # una textura de color por cada una
AFILA = 2                                                       # lo deprisa que manda la vista desde la que se mira (cuerpo.js y el visor lo leen de liv-aspecto.json)


def densidad_de(co, tv, tuv, N):
    """Cuantos pixeles de la textura caben en un metro de malla."""
    p = co[tv]; area = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1).sum(); a, b = tuv[:, 1] - tuv[:, 0], tuv[:, 2] - tuv[:, 0]
    return N * math.sqrt(np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum() / area)


def sin_agujeritos(a, hecho, menor):
    """Un recorte del pelo sin agujeros sueltos en medio de la melena ni motas de pelo en medio de lo que no lo es (de menos
       de `menor` pixeles)."""
    a = np.where(hecho, cv2.morphologyEx(np.where(hecho, a, 0).astype(np.float32), cv2.MORPH_CLOSE, disco(0.09 * math.sqrt(menor))), a).astype(np.float32)          # las rendijas de menos de un milimetro y medio, cerradas
    for hay, pon in ((a < 0.55, 1.0), (a > 0.45, 0.0)):
        n, marcas, datos, _ = cv2.connectedComponentsWithStats((hay & hecho).astype(np.uint8), connectivity=8)
        borde = cv2.dilate((~hecho).astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
        toca = np.zeros(n, bool); toca[np.unique(marcas[borde & hecho])] = True                       # lo que llega al filo de la isla puede seguir en la de al lado
        fuera = (datos[:, cv2.CC_STAT_AREA] < menor) & ~toca; fuera[0] = False
        quita = cv2.dilate(fuera[marcas].astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool) & hecho; a[quita] = pon
    return a


def color_de_pelo(img, m, pelo, desde=None):
    """El dibujo, solo con color de pelo: el suyo donde lo hay y en el filo (un par de milimetros de piel, para que el borde
       sea el del dibujo); en lo demas (la cara, el fondo, y el gris del fondo que se cuela entre los pelillos del
       contorno), el del pelo mas cercano."""
    import proyecta
    lab = cv2.cvtColor(img, cv2.COLOR_RGB2LAB).astype(np.float32); L, b = lab[..., 0] * 100 / 255, lab[..., 2] - 128
    borde = cv2.distanceTransform(m.astype(np.uint8), cv2.DIST_L2, 5)
    gris = (borde < 26) & ((L > 40) & (b > -16) | (L > 24) & (b > -8)) | (borde < 3)
    if desde is not None: gris[desde:] |= ((L > 42) & (b > -13))[desde:]         # de los ojos para abajo no hay raya: lo gris y claro es fondo entre los pelillos
    vale = cv2.dilate(pelo.astype(np.uint8), disco(5)) .astype(bool) & m & ~cv2.dilate(gris.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    vale = proyecta.sin_motas(vale, 200); c = img.astype(np.float32) / 255
    firme = vale & (cv2.erode(pelo.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0)
    lejos, cual = cv2.distanceTransformWithLabels((~firme).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    de = np.zeros(cual.max() + 1, np.int64); de[cual[firme]] = np.flatnonzero(firme); relleno = c.reshape(-1, 3)[de[cual]]
    for sg, desde in ((2.0, 3), (6.0, 12), (16.0, 36)):               # cuanto mas lejos del pelo, mas liso
        k = np.clip((lejos - desde) / desde, 0, 1)[..., None]; relleno = relleno * (1 - k) + cv2.GaussianBlur(relleno, (0, 0), sg) * k
    k = cv2.GaussianBlur(vale.astype(np.float32), (0, 0), 0.7)[..., None] * vale[..., None]
    return (c * k + relleno * (1 - k)).astype(np.float32)


def pinta(C, V, miradas, co, tv, tuv, etiqueta, suelta, N=2048):
    """Las texturas del pelo. Los tres dibujos de la hoja no casan del todo (son dibujos), y una sola textura no puede dar
       la razon a los tres; asi que el pelo lleva una textura de color POR VISTA y quien lo pinta las mezcla segun desde
       donde se mire la cabeza: de frente se ve el dibujo de frente; de lado, el de lado; de espaldas, el de espaldas.
       Devuelve {'frente', 'lado', 'espalda'} (N,N,3) y 'corte' (N,N,4):
       - el color de cada vista es su propio dibujo, proyectado tal cual sobre todo el pelo (casco y tarjetas, de cualquier
         vista y miren hacia donde miren: todo lo que cae en un punto del dibujo lleva el color de ese punto). La mitad
         izquierda de la cabeza no esta dibujada: de lado lleva el dibujo del derecho donde este tiene pelo, y donde no, el
         color comun (el de la vista que mejor mira cada punto; lo que ninguna ve, relleno por la malla).
       - 'corte' dice, en rojo, verde y azul, lo que es pelo visto de frente, por su derecha y de espaldas (por su izquierda
         lo es todo): no lo es lo que esa vista veria de pelo donde su dibujo no lo tiene, por delante del cuerpo. Al casco,
         solo en lo que esa vista le ve de cara (de canto abriria rayas) y fuera de la silueta con que se tallo; a las
         tarjetas, siempre, y la de cada vista solo esta donde a su vista le hace falta. En el cuarto canal, las tarjetas
         sueltas (sin piel detras) van a media opacidad: quien las pinta las ensena solo por su cara y no de canto."""
    import casco, proyecta
    nv = sastre.normales(co, tv); A, grado = vecinos(len(co), tv)
    for _ in range(4): nv = nv + (A @ nv) / grado[:, None]; nv /= np.maximum(np.linalg.norm(nv, axis=1, keepdims=True), 1e-12)      # hacia donde mira, sin el grano de la malla
    pos, normal, hecho, extra = piel.extiende(co.astype(np.float32), nv.astype(np.float32), tv, tuv, N, extra=np.stack([etiqueta, suelta], 1).astype(np.float32))
    tarj = np.round(extra[..., 0]).astype(np.int8); al_aire = tarj > 0; P3 = pos.reshape(-1, 3).astype(np.float64)
    # la raya del pelo ensena piel, pero no es la cara: por encima de donde empieza la frente, todo es melena
    cl = C.clases['frente'].argmax(-1); piel_f = cv2.morphologyEx(((cl == 2) | (cl == 3)).astype(np.uint8), cv2.MORPH_OPEN, np.ones((19, 19), np.uint8)); cima_f = int(np.where(piel_f.any(1))[0].min())
    melena_f = C.m['frente'].astype(np.float32).copy(); melena_f[cima_f - 2:] = 0
    Col = np.zeros((N, N, 3), np.float32); Wc = np.zeros((N, N), np.float32); proy, mira_a, corte = {}, {}, {}
    for nombre, v, fondo, de_cara in MIRAS:
        alto, ancho = C.m[v].shape
        cf = (V.a_hoja(v, P3) + 0.5).reshape(N, N, 2).astype(np.float32); f = fondo(P3).reshape(N, N)
        dentro = (cf[..., 0] > 1) & (cf[..., 0] < ancho - 1) & (cf[..., 1] > 1) & (cf[..., 1] < alto - 1)
        if v == 'lado':
            gordo = cv2.dilate(cv2.morphologyEx(V.pelo[v].astype(np.uint8), cv2.MORPH_OPEN, disco(0.0030 * C.ppm[v])), np.ones((5, 5), np.uint8)); alante_l = np.zeros_like(gordo); alante_l[:, int(C.col0[v] + 0.058 * C.ppm[v]):] = 1
            fino_l = ((alante_l > 0) & (gordo == 0)).astype(np.float32)
        cara = de_cara(normal); pm = muestrea(np.maximum(V.suave[v], melena_f) if v == 'frente' else V.suave[v] * (1 - fino_l) if v == 'lado' else V.suave[v], cf)                       # lo que la hoja tiene de pelo donde cae el punto
        # el color: el del dibujo, tal cual, en toda la figura (tambien donde el pelo se deshace sobre la piel: asi su
        # borde es el del dibujo); donde el dibujo es fondo (y en su mismo filo), el del pelo de al lado
        color = color_de_pelo(C.img[v], C.m[v].astype(bool), V.pelo[v].astype(bool) | ((melena_f > 0) if v == 'frente' else False), int(C.a_hoja(v, np.array([[0.0, 0.0, V.z_ojos]]))[0, 1]))
        proy[nombre] = muestrea(color, cf)
        # a quien le toca el color de esta vista: a todo lo que cae en su dibujo, mire hacia donde mire (el canto del casco
        # y lo que se ve por su reves, tambien). Del dibujo de lado, a la mitad izquierda de la cabeza (que no esta
        # dibujada) solo le toca donde el dibujo tiene pelo
        detras = 1 - np.clip((f < muestrea(miradas.sin[nombre], cf) + 0.003) + pm, 0, 1) if v == 'frente' else 0          # el pelo que la cara tapa no lleva el color de la cara
        mira_a[nombre] = (1 - detras) * (dentro * (1 - piel.blando(-0.01, 0.01, pos[..., 0]) * (1 - pm)) if v == 'lado' else dentro).astype(np.float32)
        se_ve = (f < muestrea(miradas.con[nombre], cf) + 0.004) & hecho
        w = (PESO[nombre](np.clip(cara, 0, 1)) * se_ve * dentro * pm).astype(np.float32)
        Col += proy[nombre] * w[..., None]; Wc += w
        if nombre not in ORDEN: continue
        # lo que sobra a esta vista
        k = ORDEN.index(nombre) + 1; sin = muestrea(miradas.sin[nombre], cf)
        delante = (pos[..., 1] < V.y_oreja + 0.002)
        if v == 'frente':               # lo que cae sobre la mejilla no es la melena de detras que se ve por el hueco
            quita = delante & ((muestrea(cv2.dilate(V.atras.astype(np.uint8), np.ones((7, 7), np.uint8)).astype(np.float32), cf) > 0.5) | ((pos[..., 0] > 0) & (pos[..., 2] < V.z_oreja - 0.040)))
            pc = np.where(quita, 0, np.where(delante, pm, np.maximum(pm, muestrea(C.m[v].astype(np.float32), cf))))        # y la de detras no se corta donde el dibujo ensena piel: la piel va por delante
        else: pc = pm
        # lo que se pasa del contorno por arriba (los tres dibujos no tienen la coronilla a la misma altura) solo sobra
        # visto justo desde el sitio de ese dibujo: a medias, para que quien pinta el pelo lo sepa (ver SOBRA_FONDO)
        fondo_ = (1 - muestrea(cv2.dilate(C.m[v].astype(np.uint8), np.ones((3, 3), np.uint8)).astype(np.float32), cf)) > 0.5
        pc = np.where(fondo_ & (pos[..., 2] > V.z_ojos - 0.02), np.maximum(pc, SOBRA_FONDO), pc)
        al_casco = (1 - pc) * (f < sin - 0.0004)
        a_tarjeta = (1 - pm) * (f < sin + 0.003)
        a = 1 - dentro * np.where(tarj == 0, al_casco, a_tarjeta)
        if nombre == 'derecha':         # su lado izquierdo, que no esta dibujado: por detras de la oreja, el derecho en espejo; por delante, lo que dice el de frente
            alante = piel.blando(0.0, 0.008, V.y_oreja + 0.002 - pos[..., 1])
            no_piel = cv2.GaussianBlur((V.pelo['frente'] | ~C.m['frente'].astype(bool) | (melena_f > 0)).astype(np.float32), (0, 0), 0.6)          # el fondo, tambien: el canto de la melena no se recorta
            de_frente = muestrea(no_piel, (V.a_hoja('frente', P3) + 0.5).reshape(N, N, 2).astype(np.float32))
            dentro_p, hay_p = casco.patilla(V, pos[..., 1], pos[..., 2]); de_frente = np.where(hay_p, piel.blando(-0.0012, 0.0012, dentro_p) * np.maximum(de_frente, piel.blando(V.y_oreja - 0.047, V.y_oreja - 0.044, pos[..., 1])), de_frente)
            a = np.where((pos[..., 0] > 0) & (tarj == 0), (1 - alante) * pc + alante * de_frente, a)
        corte[nombre] = (np.where(tarj == k, np.minimum(a, muestrea(miradas.falta[nombre], cf)), a) if LAMINAS else a).astype(np.float32)
    fia = np.clip((Wc - 0.02) / 0.06, 0, 1) * hecho
    comun = Col / np.maximum(Wc, 1e-6)[..., None]
    relleno, parte = proyecta.por_la_malla(co, tv, tuv, N, comun, fia, vueltas=300)
    comun = fia[..., None] * comun + (1 - fia[..., None]) * relleno
    # el forro no lo dibuja ninguna vista: pelo en sombra, entero, se mire desde donde se mire
    forro = hecho & (extra[..., 1] > 0.5) & (tarj == 0); sombra = 0.42 * np.median(comun[hecho & ~forro & (fia > 0.5)], 0)
    for n in ORDEN: corte[n] = np.where(forro, 0.0 if n == 'espalda' else 1.0, corte[n]).astype(np.float32)          # desde atras no: seria un bloque negro junto a la oreja
    sale = {}
    for vista, miras in (('frente', ('frente',)), ('lado', ('derecha',)), ('espalda', ('espalda',))):
        t = comun
        for nombre in miras: t = t + mira_a[nombre][..., None] * (proy[nombre] - t)
        sale[vista] = np.clip(ensancha(np.where(forro[..., None], sombra, t).astype(np.float32), hecho, 16)[0], 0, 1)
    for n in ORDEN: corte[n] = sin_agujeritos(corte[n], hecho, int(6e-5 * densidad_de(co, tv, tuv, N) ** 2))
    canales = [np.where(hecho, corte[n], ensancha(corte[n][..., None], hecho, 16)[0][..., 0]) for n in ORDEN]
    de_quien = np.rint(ensancha(np.where(tarj > 0, tarj, 0)[..., None].astype(np.float32), hecho, 16)[0][..., 0]).astype(int); marca = np.array([1.0, *SUELTA_MARCA])[np.clip(de_quien, 0, 3)]
    mechon = hecho & (tarj == 0) & (pos[..., 0] < 0) & (pos[..., 1] < V.y_oreja - 0.004) & (pos[..., 2] < V.z_ojos + 0.01)
    marca = np.where((ensancha(mechon[..., None].astype(np.float32), hecho, 16)[0][..., 0] > 0.5), MECHON_MARCA, marca)
    sale['corte'] = np.clip(np.dstack(canales + [marca]), 0, 1).astype(np.float32)
    print('pelo: las vistas le dan color comun al %.0f%% de su textura; a cada vista le sobra: %s' % (100 * (fia[hecho] > 0.5).mean(),
          ', '.join('%s el %.1f%%' % (n, 100 * (corte[n][hecho] < 0.5).mean()) for n in ORDEN)), flush=True)
    return sale


def guarda_texturas(tex, carpeta, calidad=90):
    """Deja en la carpeta del modelo las texturas del pelo: liv-pelo-<vista>.jpg y liv-pelo.png (lo que es pelo desde cada lado)."""
    from PIL import Image
    for vista in VISTAS_DE_COLOR:
        Image.fromarray((tex[vista] * 255 + 0.5).astype('uint8'), 'RGB').save(os.path.join(carpeta, 'liv-pelo-%s.jpg' % vista), quality=calidad, subsampling=0)
    Image.fromarray((tex['corte'] * 255 + 0.5).astype('uint8'), 'RGBA').save(os.path.join(carpeta, 'liv-pelo.png'), optimize=True)
    return {v: os.path.getsize(os.path.join(carpeta, 'liv-pelo-%s.jpg' % v)) // 1024 for v in VISTAS_DE_COLOR} | {'corte': os.path.getsize(os.path.join(carpeta, 'liv-pelo.png')) // 1024}


def peina(C, sin_pelo, orejas, viejo, esq, carpeta, caras=24000, N=2048, ver=None):
    """Todo el pelo de una vez: lo talla, le pone las tarjetas, lo despliega, lo pinta y deja sus texturas en la carpeta
       del modelo. Quita el pelo viejo (con el que el sastre ajusto la silueta) y devuelve el nuevo, ya en el esqueleto.
       C: la hoja de cabeza ya encajada con el modelo; sin_pelo: las partes del modelo que no son pelo ({nombre: (co, tv)});
       orejas: los vertices del cuerpo que son oreja. ver: prefijo para dejar imagenes de comprobacion."""
    import bpy
    from PIL import Image
    cada_vista_a_su_altura(C)
    import casco
    V = Vistas(C, sin_pelo, orejas)
    if ver:                 # para medir despues: el pelo de la hoja y la hoja misma, como las retrata el visor
        for v in VISTAS:
            Image.fromarray(como_la_ve_el_visor(V, v, V.pelo[v].astype('uint8') * 255, cv2.INTER_NEAREST)).save('%s-pelo-%s.png' % (ver, v))
            Image.fromarray(como_la_ve_el_visor(V, v, C.img[v])).save('%s-hoja-%s.png' % (ver, v))
    material = viejo.data.materials[0]; malla_vieja = viejo.data
    bpy.data.objects.remove(viejo, do_unlink=True); bpy.data.meshes.remove(malla_vieja)
    v, t = casco.casco(C, V, sin_pelo, orejas, caras); t = casco.sin_huecos(v, t); v, t, de_forro = casco.forro(V, sin_pelo, orejas, v, t)
    miradas = Miradas(C, V, sin_pelo)
    if LAMINAS: v, t, etiqueta, suelta = tarjetas(C, V, miradas, v, t, ver=ver and ver + '-tarjetas.png')
    else:
        etiqueta, suelta = np.zeros(len(v)), np.where(de_forro, 1.0, 0.0)
        for nombre in miradas.sin: miradas.con[nombre] = np.minimum(miradas.sin[nombre], miradas.pelo(nombre, v, t))
    nuevo = objeto(v, t, esq, material)
    P = sastre.Prenda(nuevo, esq)
    assert len(P.co) == len(etiqueta) and np.abs(P.co - v).max() < 1e-4, 'el pelo nuevo no ha quedado donde se tallo'
    tuv, densidad = despliega(P.co, P.tv, V, N, etiqueta)
    pon_despliegue(nuevo, tuv)
    pesan = guarda_texturas(pinta(C, V, miradas, P.co, P.tv, tuv, etiqueta, suelta, N), carpeta)
    print('pelo: sus texturas pesan, en KB:', pesan, flush=True)
    return nuevo


def aspecto_del_pelo():
    """Lo que liv-aspecto.json dice del pelo a quien lo pinta: que lleva un color por vista, y lo deprisa que cambia de una a otra."""
    return dict(vistas=list(VISTAS_DE_COLOR), afila=AFILA)
