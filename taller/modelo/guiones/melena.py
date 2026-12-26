"""La hoja de cabeza (frente, perfil y nuca, en grande) puesta sobre la cabeza del modelo, y el pelo pintado con ella.
   De frente la coloca la camara con que se ajusto la cara; de lado y de espaldas, la silueta de la cabeza."""
import json, os
import numpy as np, cv2
from scipy.signal import fftconvolve
import piel, sastre
from trama import pinta as pinta_tri, muestrea, ensancha

SALIDA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'salida')
VISTAS = ('frente', 'espalda', 'lado')
EJE = {'frente': 0, 'espalda': 0, 'lado': 1}; SIGNO = {'frente': 1, 'espalda': -1, 'lado': -1}
CORTE = {'lado': 1.455, 'espalda': 1.485}          # por encima de esta altura se comparan las siluetas (cabeza sin cuello)

def medidas():
    return json.load(open(os.path.join(SALIDA, 'base-medidas.json')))

def piel_de(img):
    lab = cv2.cvtColor(img, cv2.COLOR_RGB2LAB).astype(np.float32)
    return (lab[..., 1] - 128) + 0.12 * (lab[..., 0] * 100 / 255) > 7

def silueta_en(co_tv, eje, signo, ppm, col0, fila0, forma):
    m = np.zeros(forma, np.uint8)
    for co, tv in co_tv:
        p = np.round(np.stack([col0 + signo * co[:, eje] * ppm, fila0 - co[:, 2] * ppm], 1)).astype(np.int32)
        for t in p[tv]: cv2.fillConvexPoly(m, t, 1)
    return m.astype(bool)

def mejor_sitio(M, ventana, S):
    """Donde poner la silueta S (de la hoja) sobre la M (del modelo) para que, dentro de la ventana, coincidan lo mas posible.
       Devuelve (coincidencia, dx, dy): S[y, x] cae en M[y + dy, x + dx]."""
    Mw = (M & ventana).astype(np.float32); V = ventana.astype(np.float32); Sf = S.astype(np.float32)[::-1, ::-1]
    comun = fftconvolve(Mw, Sf, mode='full'); en_ventana = fftconvolve(V, Sf, mode='full')
    iou = comun / np.maximum(Mw.sum() + en_ventana - comun, 1.0)
    k = np.unravel_index(np.argmax(iou), iou.shape)
    return float(iou[k]), int(k[1] - (S.shape[1] - 1)), int(k[0] - (S.shape[0] - 1))

class Cabeza:
    def __init__(self, partes, ver=None):
        """partes: las mallas del modelo, por nombre: {'cuerpo': (vertices, triangulos), 'pelo': ..., 'chaqueta': ...}."""
        H = np.load(os.path.join(SALIDA, 'cabeza.npz')); cam = json.load(open(os.path.join(SALIDA, 'base-medidas.json')))['camara']
        self.img = {v: H[v + '_img'] for v in VISTAS}; self.m = {v: H[v + '_m'] for v in VISTAS}; self.fondo = H['fondo']
        self.clases = {v: np.load(os.path.join(SALIDA, 'cabeza-%s-clases.npy' % v)) for v in VISTAS}
        e = cam['escala']; self.cam = cam
        self.ppm = {'frente': e}; self.col0 = {'frente': cam['ancho'] / 2 + cam['desplaza'][0] - e * cam['centro'][0]}
        self.fila0 = {'frente': cam['alto'] / 2 + cam['desplaza'][1] + e * cam['centro'][2]}
        todo = [(c, t[(c[t][:, :, 2] > 1.25).all(1)]) for c, t in partes.values()]; self.encaje = {}
        self.sube = {v: (0.0, 1.0, 0.0) for v in VISTAS}        # de z0 a z1, la vista dibuja las cosas hasta d mas arriba
        for v in ('lado', 'espalda'):
            # el modelo, a la escala de la vista de frente, en un lienzo con margen
            pts = np.concatenate([co for co, tv in todo]); pts = pts[pts[:, 2] > 1.30]
            u = SIGNO[v] * pts[:, EJE[v]] * e; c0 = 60 - u.min(); f0 = 60 + pts[:, 2].max() * e
            forma = (int(f0 - 1.30 * e) + 1, int(u.max() + c0) + 60)
            M = silueta_en([(co, tv[(co[tv][:, :, 2] > 1.30).all(1)]) for co, tv in todo], EJE[v], SIGNO[v], e, c0, f0, forma)
            ventana = np.zeros(forma, bool); ventana[:int(f0 - CORTE[v] * e)] = True
            mejor = None
            for paso, escalas in ((4, np.arange(0.90, 1.101, 0.01)), (2, None), (1, None)):
                if escalas is None: escalas = mejor[1] + np.arange(-3, 4) * (0.0025 if paso == 2 else 0.001)
                for r in escalas:                               # r: lo que hay que agrandar la hoja para ponerla a la escala del modelo
                    S = cv2.resize(self.m[v].astype(np.uint8), None, fx=r / paso, fy=r / paso, interpolation=cv2.INTER_AREA) > 0
                    Mp = cv2.resize(M.astype(np.uint8), None, fx=1 / paso, fy=1 / paso, interpolation=cv2.INTER_AREA) > 0
                    Vp = cv2.resize(ventana.astype(np.uint8), (Mp.shape[1], Mp.shape[0]), interpolation=cv2.INTER_NEAREST) > 0
                    k, dx, dy = mejor_sitio(Mp, Vp, S)
                    if mejor is None or k > mejor[0] or paso < mejor[4]: mejor = (k, float(r), dx * paso, dy * paso, paso) if (mejor is None or paso < mejor[4] or k > mejor[0]) else mejor
            k, r, dx, dy, _ = mejor
            # un punto del modelo cae en el lienzo en (c0 + u*e, f0 - z*e); la hoja, agrandada r, esta corrida (dx, dy)
            self.ppm[v] = e / r; self.col0[v] = (c0 - dx) / r; self.fila0[v] = (f0 - dy) / r
            self.encaje[v] = (k, r)
            print('hoja de cabeza, %s: coincide el %.1f%% con la cabeza del modelo; la hoja esta dibujada a %.1f%% de la escala de frente' % (v, 100 * k, 100 / r))
        self.casa_alturas()
        if ver:
            trozos = []
            for v in VISTAS:
                mm = self.silueta(v, todo); cab = self.silueta(v, [partes['cuerpo'], partes['pelo']])
                d = self.img[v].copy()
                for masc, color in ((mm, (255, 40, 40)), (cab, (255, 220, 0))):
                    b = masc & ~cv2.erode(masc.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool); d[b] = color
                trozos.append(d)
            alto = max(t.shape[0] for t in trozos); lienzo = np.full((alto, sum(t.shape[1] for t in trozos) + 40, 3), 255, np.uint8); x = 0
            for t in trozos: lienzo[:t.shape[0], x:x + t.shape[1]] = t; x += t.shape[1] + 20
            cv2.imwrite(ver, cv2.cvtColor(lienzo, cv2.COLOR_RGB2BGR))
    def casa_alturas(self):
        """Los tres dibujos no miden igual de alta la melena (son dibujos). Para que el volumen del pelo no quede cortado
           por el que la pinta mas baja, las vistas de lado y de espaldas ponen su coronilla donde la de frente: solo de
           la frente para arriba, y poco a poco; la cara y la nuca no se mueven."""
        z_ojos = medidas()['z_ojos']
        cima = {v: self.z_de(v, np.where(pelo_de(self, v).sum(1) > 0.02 * self.ppm[v])[0].min()) for v in VISTAS}      # donde la melena ya mide 2 cm de ancho: los pelillos sueltos no cuentan
        for v in ('lado', 'espalda'): self.sube[v] = (z_ojos + 0.05, cima['frente'], cima[v] - cima['frente'])
        print('hoja de cabeza: la coronilla esta a %.1f mm sobre los ojos de frente, %.1f de lado y %.1f de espaldas' % tuple(1000 * (cima[v] - z_ojos) for v in ('frente', 'lado', 'espalda')))
    def sube_a(self, v, z):
        """La altura a la que la vista v dibuja lo que en el modelo esta a la altura z."""
        z0, z1, d = self.sube[v]
        return z + d * np.clip((z - z0) / (z1 - z0), 0, 1)
    def imagen(self, v): return self.img[v]
    def mascara(self, v): return self.m[v]
    def a_hoja(self, v, p):
        col = self.col0[v] + SIGNO[v] * p[:, EJE[v]] * self.ppm[v]; fila = self.fila0[v] - self.sube_a(v, p[:, 2]) * self.ppm[v]
        if v == 'frente':                              # la camara de frente no esta en el infinito: lo de mas atras se ve algo menor
            c = self.cam; k = c['distancia'] / (c['distancia'] + p[:, 1] - c['centro'][1])
            col = c['ancho'] / 2 + c['desplaza'][0] + (col - c['ancho'] / 2 - c['desplaza'][0]) * k
            fila = c['alto'] / 2 + c['desplaza'][1] + (fila - c['alto'] / 2 - c['desplaza'][1]) * k
            col, fila = col - 0.5, fila - 0.5
        return np.stack([col, fila], 1)
    def silueta(self, v, objs):
        m = np.zeros(self.m[v].shape, np.uint8)
        for co, tv in objs:
            p = np.round(self.a_hoja(v, co)).astype(np.int32)
            for t in p[tv]: cv2.fillConvexPoly(m, t, 1)
        return m.astype(bool)
    def z_de(self, v, fila):
        """La altura, en el modelo, de lo que la vista v dibuja en una fila."""
        zz = (self.fila0[v] - np.asarray(fila, float)) / self.ppm[v]; z0, z1, d = self.sube[v]
        return np.where(zz <= z0, zz, np.where(zz >= z1 + d, zz - d, z0 + (zz - z0) * (z1 - z0) / (z1 - z0 + d)))

FONDO = {'frente': lambda c: c[:, 1], 'espalda': lambda c: -c[:, 1], 'lado': lambda c: c[:, 0]}      # lo que crece al alejarse de quien mira

def sin_motas(m, menor):
    """La mascara sin sus trozos sueltos de menos de `menor` pixeles."""
    n, marcas, datos, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), 8)
    grandes = np.zeros(n, bool); grandes[1:] = datos[1:, cv2.CC_STAT_AREA] >= menor
    return grandes[marcas]

def pelo_de(C, v):
    """Donde hay pelo en una vista de la hoja: lo dice el segmentador y lo afina el color (la piel tira a malva)."""
    seg = C.clases[v][..., 1].astype(np.float32); m = C.m[v]
    lab = cv2.cvtColor(C.img[v], cv2.COLOR_RGB2LAB).astype(np.float32); L = lab[..., 0] * 100 / 255; a = lab[..., 1] - 128; b = lab[..., 2] - 128
    de_pelo = (L < 33) | (a < -3.2) | (b < -21)          # oscuro, o con el azul vivo de sus brillos (el cuero claro y el cuello en sombra son mas grises)
    pelo = m & ((seg > 0.85) | ((seg > 0.3) & ~piel_de(C.img[v]) & de_pelo))
    return ~sin_motas(~sin_motas(pelo, 400), 800)          # ni motas sueltas ni agujeros pequenos (un brillo mal leido)

def tramos(fila):
    xs = np.where(fila)[0]
    if not len(xs): return []
    cortes = np.where(np.diff(xs) > 1)[0]
    return list(zip(np.r_[xs[0], xs[cortes + 1]], np.r_[xs[cortes], xs[-1]] + 1))

def anclas_de_lado(C, partes, pelo, orejas):
    """De lado, la cara de la hoja no cae justo sobre la del modelo (cada dibujo tiene sus proporciones). Aqui se halla
       cuanto: el perfil (de la frente a la barbilla) y la oreja. Devuelve anclas (columna, fila, dx, dy, radio)."""
    v = 'lado'; m = C.m[v]; alto, ancho = m.shape
    med = json.load(open(os.path.join(SALIDA, 'base-medidas.json')))
    co, tv = partes['cuerpo']; cuerpo = C.silueta(v, [(co, tv[(co[tv][:, :, 2] > 1.40).all(1)])])
    fila = lambda z: int(round(C.fila0[v] - z * C.ppm[v]))
    ya, yb = fila(med['z_ojos'] + 0.012), fila(med['barbilla'] + 0.004)
    filas = np.arange(ya, yb)
    delante = lambda masc, y: (np.where(masc[y])[0].max() if 0 <= y < alto and masc[y].any() else -1)
    xm = np.array([delante(cuerpo, y) for y in filas], float)
    mejor = None
    for dy in range(-90, 91):
        xs = np.array([delante(m, y + dy) for y in filas], float)
        vale = (xs >= 0) & (xm >= 0)
        if vale.sum() < len(filas) * 0.8: continue
        d = xs[vale] - xm[vale]; dx = np.median(d); coste = np.sort(np.abs(d - dx))[:int(len(d) * 0.9)].mean()
        if mejor is None or coste < mejor[0]: mejor = (coste, dx, dy)
    anclas = []
    if mejor:
        coste, dx, dy = mejor
        print('hoja de cabeza, lado: el perfil de la hoja queda %.1f mm mas adelante y %.1f mm mas arriba que el del modelo (se parecen a %.1f mm)' % (1000 * dx / C.ppm[v], -1000 * dy / C.ppm[v], 1000 * coste / C.ppm[v]))
        anclas += [(xm[i] - 15, filas[i], dx, dy, 6) for i in range(0, len(filas), 20) if xm[i] >= 0]
    # la oreja: en la hoja, lo que no es pelo y tiene pelo a los dos lados
    pm = C.a_hoja(v, co[orejas & (co[:, 0] < 0)])
    if len(pm):
        x0m, y0m = pm[:, 0].min(), pm[:, 1].min(); cm = pm.mean(0)
        no_pelo = m & ~pelo; entre = np.zeros(m.shape, np.uint8)
        for y in range(max(0, int(y0m) - 130), min(alto, int(y0m) + 170)):
            for a, b in tramos(no_pelo[y]):
                if 20 <= b - a <= 220 and a >= 4 and b + 4 < ancho and pelo[y, a - 4:a].any() and pelo[y, b:b + 4].any(): entre[y, a:b] = 1
        n, marcas, datos, centros = cv2.connectedComponentsWithStats(entre, 8)
        cand = [i for i in range(1, n) if np.hypot(*(centros[i] - cm)) < 170 and datos[i, cv2.CC_STAT_AREA] > 1500]
        if cand:
            i = max(cand, key=lambda i: datos[i, cv2.CC_STAT_AREA]); y0s = int(datos[i, cv2.CC_STAT_TOP])
            x0s = int(np.where((marcas[y0s:y0s + 110] == i).any(0))[0].min())
            dx, dy = x0s - x0m, y0s - y0m
            print('hoja de cabeza, lado: la oreja de la hoja queda %.1f mm mas atras y %.1f mm mas arriba que la del modelo' % (-1000 * dx / C.ppm[v], -1000 * dy / C.ppm[v]))
            anclas += [(cm[0] + a, cm[1] + b, dx, dy, 8) for a, b in ((0, 0), (0, -45), (0, 45), (-28, 0), (28, 0))]
        else:
            print('hoja de cabeza, lado: no se halla la oreja en la hoja')
    return anclas

def rellena_columnas(img, vale):
    """Lo que falta, con lo que hay mas arriba o mas abajo en su misma columna (en la textura del pelo, las hebras bajan por las columnas)."""
    N = img.shape[0]; y = np.arange(N); sale = img.copy(); hay = vale.any(0)
    for j in np.where(hay)[0]:
        f = np.where(vale[:, j])[0]
        for k in range(img.shape[2]): sale[:, j, k] = np.interp(y, f, img[f, j, k])
    if not hay.all() and hay.any():
        cols = np.where(hay)[0]; cerca = cols[np.abs(np.arange(N)[:, None] - cols[None]).argmin(1)]
        sale[:, ~hay] = sale[:, cerca[~hay]]
    return sale

def pinta_pelo(C, partes, tuv, N=1024, orejas=None, potencia=4.0, ver=None):
    """La textura del pelo (N,N,4): su color y donde lo hay, de las tres vistas de la hoja de cabeza. Cada punto de la
       cascara obedece a la vista que mejor lo mira; el lado izquierdo, que la hoja no ensena, al derecho en espejo
       (con menos voz: de frente si se le ve)."""
    co, tv = partes['pelo']
    pos, normal, hecho, _ = piel.extiende(co.astype(np.float32), sastre.normales(co, tv).astype(np.float32), tv, tuv, N)
    P3 = pos.reshape(-1, 3).astype(np.float64)
    todo = [(c, t[(c[t][:, :, 2] > 1.30).all(1)]) for c, t in partes.values()]
    A = np.zeros((N, N), np.float32); Wt = np.zeros((N, N), np.float32); Col = np.zeros((N, N, 3), np.float32); Wc = np.zeros((N, N), np.float32)
    vistas = {}
    for v in VISTAS:
        m = C.m[v]; alto, ancho = m.shape
        pelo = pelo_de(C, v)
        firme = cv2.erode(pelo.astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool)
        color = ensancha(C.img[v].astype(np.float32) / 255, firme, 40)[0]
        pelo_s = cv2.GaussianBlur(pelo.astype(np.float32), (0, 0), 1.2)
        figura = C.silueta(v, todo); mia = C.silueta(v, [todo[list(partes).index('pelo')]])
        anclas = anclas_de_lado(C, partes, pelo, orejas) if (v == 'lado' and orejas is not None) else ()
        U, (media, parte) = sastre.campo(figura, m, mia, 70, sigmas=(120, 60, 30, 15), anclas=anclas)
        print('hoja de cabeza, %s: el borde del pelo de la hoja queda a %.1f mm de media del del modelo' % (v, 1000 * media / C.ppm[v]))
        fondo = FONDO[v]
        xy = np.concatenate([C.a_hoja(v, c)[t] for c, t in todo]); z = np.concatenate([fondo(c)[t] for c, t in todo])
        zb = pinta_tri(xy, z[..., None].astype(np.float32), ancho, alto, fondo_tri=z)[2]; zb = np.where(np.isfinite(zb), zb, 1e3).astype(np.float32)
        cf = C.a_hoja(v, P3).reshape(N, N, 2).astype(np.float32)
        f = fondo(P3).reshape(N, N)
        if v == 'lado': f = -np.abs(f)
        se_ve = (f < muestrea(zb, cf + 0.5) + (0.02 if v == 'lado' else 0.012)) & hecho
        cf2 = cf + muestrea(U, cf + 0.5)
        dentro = (cf2[..., 0] > 0) & (cf2[..., 0] < ancho - 1) & (cf2[..., 1] > 0) & (cf2[..., 1] < alto - 1)
        h = muestrea(pelo_s, cf2 + 0.5); c = muestrea(color, cf2 + 0.5)
        if v == 'frente': cara, voz = -normal[..., 1], 1.0
        elif v == 'espalda': cara, voz = normal[..., 1], 1.0
        else: cara, voz = np.where(pos[..., 0] < 0, -normal[..., 0], normal[..., 0]), np.where(pos[..., 0] < 0, 1.0, 0.5)
        w = (np.clip(cara, 0, 1) ** potencia * se_ve * dentro * voz).astype(np.float32)
        A += w * h; Wt += w; Col += c * (w * h)[..., None]; Wc += w * h
        vistas[v] = dict(pelo=pelo, campo=U, anclas=anclas)
    sabe = (Wt > 1e-5) & hecho
    alfa = np.where(sabe, A / np.maximum(Wt, 1e-6), 0).astype(np.float32)
    alfa = ensancha(alfa[..., None], sabe, 80)[0][..., 0]                        # lo que ninguna vista ve bien: como lo de al lado
    z_ojos = json.load(open(os.path.join(SALIDA, 'base-medidas.json')))['z_ojos']
    alfa = np.maximum(alfa, piel.blando(z_ojos + 0.085, z_ojos + 0.10, pos[..., 2]))      # la coronilla, entera: por encima de donde nace el flequillo no hay claros
    duro = ~sin_motas(~sin_motas(alfa > 0.5, N * N // 3000), N * N // 1500)       # ni mechones sueltos ni agujeritos
    alfa = np.clip((alfa - 0.3) / 0.4, 0, 1); alfa = np.where(duro, np.maximum(alfa, 0.5 + 0.5 * duro), np.minimum(alfa, 0.5))
    alfa = np.where(duro != (alfa > 0.5), duro.astype(np.float32), alfa)
    alfa = cv2.GaussianBlur(alfa.astype(np.float32), (0, 0), 0.8)
    tiene = (Wc > 1e-5) & hecho
    col = rellena_columnas(Col / np.maximum(Wc, 1e-6)[..., None], tiene)
    rgba = np.dstack([np.clip(col, 0, 1), np.clip(alfa, 0, 1)])
    print('pelo: lo ven bien las vistas en el %.0f%% de su textura; hay pelo en el %.0f%%' % (100 * sabe.mean(), 100 * (alfa > 0.5).mean()))
    if ver:
        for v, d in vistas.items():
            img = C.img[v].copy(); b = d['pelo'] & ~cv2.erode(d['pelo'].astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool); img[b] = (255, 40, 40)
            for ac, af, adx, ady, r in d['anclas']:
                cv2.circle(img, (int(ac), int(af)), 4, (255, 220, 0), -1); cv2.line(img, (int(ac), int(af)), (int(ac + adx), int(af + ady)), (0, 255, 0), 2)
            cv2.imwrite(ver + '-%s.png' % v, cv2.cvtColor(img, cv2.COLOR_RGB2BGR))
    return rgba
