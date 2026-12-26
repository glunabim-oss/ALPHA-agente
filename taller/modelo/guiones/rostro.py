"""El rostro, sacado de la hoja de cabeza: lo que la hoja ensena de los ojos (iris, pupila, blanco, lagrimal) va tal cual
   a su sitio en el globo del ojo, y lo que tapan los parpados se completa (el iris, anillo por anillo; el blanco, con el
   de al lado). La textura se guarda con la luz del motor ya quitada, como la de la piel: retratada de frente da la hoja."""
import numpy as np, cv2
import piel
from trama import pinta as pinta_tri, ensancha

# ---- la luz que el motor pone a los ojos (visor/aspecto.js y ver.html): al cenit le da 0.8, y el parpado sombrea lo que mira hacia arriba ----
CENIT, PARPADO = 0.8, 0.55

# el destello del ojo lo pone el motor donde la normal mira a medio camino entre quien mira y su foco (aspecto.js). El globo
# del ojo de serie es plano por delante y ahi no sale: se le dan las normales de una cornea (una esfera pequena tras el
# iris), puesta de modo que, retratado como la hoja, el destello caiga donde lo tiene la hoja.
FOCO = (0.32, 0.5, 1.0)                 # el foco del destello, en el espacio de la camara (derecha, arriba, hacia quien mira)
R_CORNEA = 0.008                        # radio de esa esfera: con el 220 del motor da un destello de 1.3 mm, como el de la hoja
MIRADOR = (0.0, -20.0, 0.0)             # desde donde retrata hoja.js la vista de frente

def luz_del_ojo(arriba):
    """Cuanto aclara u oscurece el motor un punto del ojo, segun cuanto mira hacia arriba su normal."""
    return (CENIT + (1 - CENIT) * piel.blando(-0.6, 0.4, arriba)) * (1 - PARPADO * piel.blando(0.02, 0.42, arriba))

def toma(img, xy, cubico=False):
    """img en los puntos xy (...,2), en pixeles (el centro del primero, en 0.5)."""
    m = xy.astype(np.float32)
    return cv2.remap(img.astype(np.float32), m[..., 0] - 0.5, m[..., 1] - 0.5, cv2.INTER_CUBIC if cubico else cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

def iris_de(foto, cerca, radios=(13, 25), busca=9):
    """El circulo del iris en la hoja, cerca de un punto: donde el color vivo del iris da paso al blanco, por los lados y
       por abajo (arriba lo tapa el parpado). Devuelve (x, y, radio), en pixeles de la hoja."""
    S = cv2.GaussianBlur((foto.max(2) - foto.min(2)) / np.maximum(foto.max(2), 1e-3), (0, 0), 0.8)
    angs = np.radians(np.arange(-12, 193, 3.0)); d = np.stack([np.cos(angs), np.sin(angs)], 1)
    ys = np.arange(cerca[1] - busca, cerca[1] + busca + 0.01, 0.5); mejor = None
    for r in np.arange(radios[0], radios[1] + 0.01, 0.25):
        for x in np.arange(cerca[0] - busca, cerca[0] + busca + 0.01, 0.5):
            cs = np.stack([np.full(len(ys), x), ys], 1)
            salto = np.median(toma(S, cs[:, None] + (r - 1.5) * d[None]) - toma(S, cs[:, None] + (r + 1.5) * d[None]), 1)
            k = salto.argmax()
            if mejor is None or salto[k] > mejor[0]: mejor = (float(salto[k]), float(x), float(ys[k]), float(r))
    return mejor[1:]

def brillo_de(foto, iris):
    """El brillo que la hoja pinta sobre el iris: (x, y) de su centro y la mascara de lo que ocupa (con su halo)."""
    ix, iy, ir = iris
    yy, xx = np.mgrid[0:foto.shape[0], 0:foto.shape[1]] + 0.5
    claro = (foto.min(2) - 0.3) * (np.hypot(xx - ix, yy - iy) < 0.75 * ir)          # blanco: sus tres colores, altos (el iris claro tiene poco rojo)
    if claro.max() <= 0: return None, np.zeros(foto.shape[:2], bool)
    n, marcas, cifras, _ = cv2.connectedComponentsWithStats((claro > 0).astype(np.uint8), 8)
    m = marcas == marcas[np.unravel_index(claro.argmax(), claro.shape)]
    w = np.where(m, claro, 0); centro = (float((w * xx).sum() / w.sum()), float((w * yy).sum() / w.sum()))
    return centro, cv2.dilate(m.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))).astype(bool)

def _por_anillos(A, vale, centro, radio, pasos=360):
    """Completa A dentro de un circulo: en cada anillo, lo que no vale toma el color de lo que si, a un lado y a otro."""
    n = int(np.ceil(radio)) + 1
    ang = np.radians(np.arange(pasos) * 360.0 / pasos); rr = np.arange(n) + 0.5
    xy = np.stack([centro[0] + rr[None] * np.cos(ang)[:, None], centro[1] + rr[None] * np.sin(ang)[:, None]], -1)      # (angulo, radio, 2)
    P = toma(A, xy); V = toma(vale.astype(np.float32), xy) > 0.98
    idx = np.arange(pasos)
    for j in range(n):
        v = V[:, j]
        if v.all() or not v.any(): continue
        buenos = idx[v]
        # el vecino valido de cada lado, dando la vuelta
        pos = np.searchsorted(buenos, idx); antes = buenos[(pos - 1) % len(buenos)]; despues = buenos[pos % len(buenos)]
        da = (idx - antes) % pasos; dd = (despues - idx) % pasos
        w = (dd / np.maximum(da + dd, 1))[:, None]
        P[~v, j] = (w * P[antes, j] + (1 - w) * P[despues, j])[~v]
    sin_dato = ~V.any(0)                                    # un anillo entero tapado: como el de dentro
    for j in np.where(sin_dato)[0]:
        if j > 0: P[:, j] = P[:, j - 1]
    # de vuelta a la imagen
    yy, xx = np.mgrid[0:A.shape[0], 0:A.shape[1]] + 0.5
    r = np.hypot(xx - centro[0], yy - centro[1]); a = (np.degrees(np.arctan2(yy - centro[1], xx - centro[0])) % 360) * pasos / 360.0
    Pc = np.concatenate([P, P[:1]], 0)                      # el angulo da la vuelta
    return toma(Pc, np.stack([np.clip(r, 0.5, n - 0.5), a + 0.5], -1))

def pinta_ojos(ojos, piel_tri, cam, foto, ras, N=512, K=4, ver=None):
    """La textura de los ojos (N,N,3) con la hoja, y sus normales (las de la cornea), que quedan puestas en la malla.
       ojos: el objeto; piel_tri: (vertices, triangulos) de la piel que los tapa; cam y foto: la camara y la imagen de la
       hoja de cabeza de frente; ras: sus rasgos (los de mediapipe)."""
    oc, onor, otv, otl, otp, ouv = piel.malla(ojos)
    co, tv = piel_tri; p_piel, z_piel = cam.proyecta(co); p_ojo, z_ojo = cam.proyecta(oc)
    der, arr, atras = (np.array(e, float) for e in cam.ejes())
    foco = FOCO[0] * der + FOCO[1] * arr + FOCO[2] * atras; foco /= np.linalg.norm(foco)
    normales = onor.copy(); ojo = {}
    # ---- por cada ojo: el iris y el brillo de la hoja, lo que de frente se ve del globo, y las normales de la cornea ----
    for lado, rasgo in ((-1, 468), (1, 473)):                 # su ojo derecho (x < 0) y el izquierdo
        iris = iris_de(foto, ras[rasgo]); brillo, m_brillo = brillo_de(foto, iris)
        x0, y0 = int(iris[0]) - 72, int(iris[1]) - 52; x1, y1 = x0 + 144, y0 + 104; W, H = (x1 - x0) * K, (y1 - y0) * K
        T = lambda p, x0=x0, y0=y0: (p - (x0, y0)) * K
        cerca = lambda xy: (xy[:, :, 0].max(1) > x0) & (xy[:, :, 0].min(1) < x1) & (xy[:, :, 1].max(1) > y0) & (xy[:, :, 1].min(1) < y1)
        to = otv[cerca(p_ojo[otv]) & (oc[otv][:, :, 0] * lado > 0).all(1)]; tc = tv[cerca(p_piel[tv])]
        sitio, hay_ojo, zo = pinta_tri(T(p_ojo[to]), oc[to].astype(np.float32), W, H, fondo_tri=z_ojo[to])
        _, hay_piel, zp = pinta_tri(T(p_piel[tc]), z_piel[tc][..., None].astype(np.float32), W, H, fondo_tri=z_piel[tc])
        abertura = hay_ojo & (zo < zp)                         # donde, de frente, se ve el ojo y no el parpado
        mios = oc[:, 0] * lado > 0
        if brillo is not None:
            q = T(np.array(brillo)).astype(int)
            if hay_ojo[q[1], q[0]]:
                P = sitio[q[1], q[0]].astype(float); hacia = np.array(MIRADOR) - P; hacia /= np.linalg.norm(hacia)
                medio = hacia + foco; medio /= np.linalg.norm(medio)
                centro = P - R_CORNEA * medio                 # la cornea: pasa por donde la hoja pinta el brillo, mirando alli al medio camino
                n = oc[mios] - centro; normales[mios] = n / np.linalg.norm(n, axis=1, keepdims=True)
        ojo[lado] = dict(iris=iris, brillo=brillo, m_brillo=m_brillo, caja=(x0, y0, x1, y1), T=T, to=to, abertura=abertura, mios=mios)
        ys, xs = np.nonzero(abertura)
        print('ojos: el iris de la hoja, en (%.1f, %.1f) con radio %.1f px (%.1f mm); su brillo, en %s; la abertura del modelo va de x %.1f a %.1f y de y %.1f a %.1f' %
              (*iris, 1000 * iris[2] / cam.escala, np.round(brillo, 1) if brillo else None, x0 + xs.min() / K, x0 + xs.max() / K, y0 + ys.min() / K, y0 + ys.max() / K))
    ojos.data.normals_split_custom_set_from_vertices([tuple(n) for n in normales])
    # ---- la textura: lo que se ve, de la hoja; lo tapado, completado ----
    pos, _, hecho, geo = piel.extiende(oc, normales, otv, ouv[otl], N, extra=onor)
    p_tex, _ = cam.proyecta(pos.reshape(-1, 3)); p_tex = p_tex.reshape(N, N, 2)
    hacia = np.array(cam.mundo)[:3, 3][None, None] - pos; hacia /= np.maximum(np.linalg.norm(hacia, axis=2, keepdims=True), 1e-6)
    de_frente = (geo * hacia).sum(2) / np.maximum(np.linalg.norm(geo, axis=2), 1e-6)
    textura = np.zeros((N, N, 3), np.float32); limpios = []
    nucleo = lambda px: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(px * K) + 1,) * 2)
    for lado, d in ojo.items():
        x0, y0, x1, y1 = d['caja']; T = d['T']; W, H = (x1 - x0) * K, (y1 - y0) * K; abertura = d['abertura']; to = d['to']
        nz, hay_ojo, _ = pinta_tri(T(p_ojo[to]), normales[to].astype(np.float32), W, H, fondo_tri=z_ojo[to])
        nz = nz / np.maximum(np.linalg.norm(nz, axis=2, keepdims=True), 1e-6)
        S = np.clip(cv2.resize(foto[y0:y1, x0:x1], (W, H), interpolation=cv2.INTER_CUBIC), 0, 1)
        A = S / luz_del_ojo(nz @ arr.astype(np.float32))[..., None]               # el color del ojo sin la luz del motor
        c = T(np.array(d['iris'][:2])); R = d['iris'][2] * K
        yy, xx = np.mgrid[0:H, 0:W] + 0.5; r = np.hypot(xx - c[0], yy - c[1])
        con_brillo = cv2.resize(d['m_brillo'][y0:y1, x0:x1].astype(np.uint8), (W, H), interpolation=cv2.INTER_LINEAR) > 0     # el brillo lo pone el motor: fuera de la textura
        vale = cv2.erode(abertura.astype(np.uint8), nucleo(1.5)).astype(bool) & ~con_brillo      # lejos del borde de los parpados
        blanco = vale & (r > 1.25 * R); l = piel.lum(A)
        limpio = np.median(A[blanco & (l > np.percentile(l[blanco], 55))], 0); limpios.append(limpio)        # el blanco limpio: lo claro del que se ve
        anillos = _por_anillos(A, vale, c, 1.2 * R)               # lo tapado del iris, anillo por anillo
        vecino, _ = ensancha(A, vale, int(7 * K))                 # lo tapado del blanco: como el de al lado y, mas lejos, limpio
        lejos = piel.blando(1.0 * K, 6.0 * K, cv2.distanceTransform((~vale).astype(np.uint8), cv2.DIST_L2, 3))[..., None]
        relleno = vecino * (1 - lejos) + limpio * lejos
        en_iris = piel.blando(1.2 * R, 1.06 * R, r)[..., None]
        relleno = anillos * en_iris + relleno * (1 - en_iris)
        directo = cv2.GaussianBlur((cv2.dilate(abertura.astype(np.uint8), nucleo(0.5)).astype(bool) & ~con_brillo).astype(np.float32), (0, 0), 0.35 * K)[..., None]
        ideal = A * directo + relleno * (1 - directo)
        mio = (pos[..., 0] * lado > 0) & hecho
        q = T(p_tex); dentro = (q[..., 0] > 1) & (q[..., 0] < W - 1) & (q[..., 1] > 1) & (q[..., 1] < H - 1)
        w = (piel.blando(0.12, 0.3, de_frente) * dentro * mio).astype(np.float32)
        textura += toma(ideal, q) * w[..., None]
        textura[mio] += limpio * (1 - w[mio])[:, None]
        d.update(S=S, ideal=ideal, limpio=limpio)
        pasa = (ideal > 1).any(2) & abertura
        print('ojos: lado %+d, blanco limpio %s; la textura se pasa de blanca en el %.1f%% de lo que se ve' % (lado, limpio.round(3), 100 * pasa.sum() / max(1, abertura.sum())))
    textura[~hecho] = np.mean(limpios, 0)
    if ver: piel.guarda(np.hstack([np.vstack([d['S'], np.clip(d['ideal'], 0, 1)]) for d in ojo.values()]), ver)
    return np.clip(textura, 0, 1), normales

GIRA_CANTO = 0.7                        # cuanto mira hacia delante, una vez vuelta, la normal de un canto

def _vuelve(nor, toca, gira=GIRA_CANTO):
    """Las normales, con las de los vertices que tocan vueltas hacia delante (hasta mirar `gira` al frente)."""
    delante = np.array([0.0, -1.0, 0.0]); fr = nor @ delante; toca = toca & (fr < gira)
    t = nor[toca] - fr[toca, None] * delante; t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-6)
    sale = nor.copy(); sale[toca] = np.sqrt(1 - gira * gira) * t + gira * delante
    return sale

def normales_de_cantos(cuerpo, ojos, linea=None, cerca=0.003, grupo='canto'):
    """Las normales de la piel, con el canto de los parpados y el de los labios vueltos hacia delante. Esos cantos se ven de
       frente, pero de refilon: el motor los dejaba a oscuras (una raya negra alrededor del ojo) y la hoja no entraba en
       su textura (quedaba la piel de serie: puntos rojos en las comisuras). Con la normal vuelta se pintan con la hoja
       y reciben la luz de lo de al lado. Los vertices quedan apuntados en un grupo de la malla, para `pon_normales`.
       linea: la de la boca, en el espacio (x, y, z por columnas), si se quiere tambien el canto de los labios."""
    from scipy.spatial import cKDTree
    co, nor, tv, tl, tp, uv = piel.malla(cuerpo); oc, _, otv, _, _, _ = piel.malla(ojos)
    # el globo del ojo, en puntos sueltos por su superficie
    k = 10; ab = np.array([(i / k, j / k) for i in range(k + 1) for j in range(k + 1 - i)])
    pesos = np.c_[ab, 1 - ab.sum(1)]; globo = np.einsum('pk,tkc->tpc', pesos, oc[otv]).reshape(-1, 3)
    cand = np.where((np.abs(co[:, 0]) < np.abs(oc[:, 0]).max() + 0.01) & (co[:, 2] > oc[:, 2].min() - 0.01) & (co[:, 2] < oc[:, 2].max() + 0.01) & (co[:, 1] < oc[:, 1].mean()))[0]
    junto = np.zeros(len(co), bool); junto[cand] = cKDTree(globo).query(co[cand])[0] < cerca
    if linea is not None:
        _, arriba, abajo = _labios(cuerpo); cand = np.where((np.maximum(arriba, abajo) > 0.0005) | (piel.en_grupo(cuerpo, 'lips') > 0))[0]
        junto[cand] |= cKDTree(np.stack(linea, 1)).query(co[cand])[0] < 0.002
    delante = np.array([0.0, -1.0, 0.0])
    cara_n = np.cross(co[tv][:, 1] - co[tv][:, 0], co[tv][:, 2] - co[tv][:, 0])
    de_frente = np.zeros(len(co), bool); de_frente[np.unique(tv[cara_n @ delante > 0])] = True        # en alguna cara que mira hacia delante
    toca = junto & de_frente & (nor @ delante < GIRA_CANTO)
    if grupo in cuerpo.vertex_groups: cuerpo.vertex_groups.remove(cuerpo.vertex_groups[grupo])
    cuerpo.vertex_groups.new(name=grupo).add([int(i) for i in np.where(toca)[0]], 1.0, 'REPLACE')
    print('rostro: %d vertices de los cantos (parpados%s) miran ahora hacia delante' % (toca.sum(), ' y labios' if linea is not None else ''))
    return _vuelve(nor, toca), toca

def pon_normales(cuerpo, grupo='canto'):
    """Deja en la malla de la piel las normales con que se pinto (las de los cantos, vueltas): justo antes de exportar."""
    if grupo not in cuerpo.vertex_groups: return
    nor = np.array([v.normal[:] for v in cuerpo.data.vertices]); toca = piel.en_grupo(cuerpo, grupo) > 0.5
    cuerpo.data.normals_split_custom_set_from_vertices([tuple(n) for n in _vuelve(nor, toca)])
    print('rostro: puestas en la malla las normales de %d vertices de los cantos' % toca.sum())

# ---- la boca ----
DE_ARRIBA = ('mouthUpperUpLeft', 'mouthUpperUpRight', 'mouthRollUpper')          # formas que solo mueven el labio de arriba
DE_ABAJO = ('mouthLowerDownLeft', 'mouthLowerDownRight', 'mouthRollLower')       # y las que solo mueven el de abajo

def _labios(cuerpo):
    """De cada vertice, cuanto es del labio de arriba y cuanto del de abajo: lo dicen las formas ARKit que mueven solo uno."""
    claves = cuerpo.data.shape_keys.key_blocks
    lee = lambda k: np.array([v.co[:] for v in k.data])
    base = lee(claves[0])
    mueve = lambda nombres: sum(np.linalg.norm(lee(claves[n]) - base, axis=1) for n in nombres)
    return base, mueve(DE_ARRIBA), mueve(DE_ABAJO)

def _solo_cuerpo(cuerpo):
    return piel.triangulos(cuerpo, 'body' if 'body' in cuerpo.vertex_groups else None)[::2]        # sin la geometria de ayuda

def linea_de_boca(cuerpo, dentro, cam, foto, K=8):
    """La boca del modelo vista por la camara de la hoja, en una trama K veces mas fina. Por columnas: donde acaba el labio
       de arriba y donde empieza el de abajo (el hueco por el que asoman los dientes, la lengua o el fondo de la boca; y,
       donde no hay hueco, por donde se tocan: lo dicen las formas que mueven un solo labio), por donde pasa la linea de la
       boca en la hoja (lo mas oscuro entre los labios) y a que fondo queda el borde. Devuelve (columnas, fila_arriba,
       fila_abajo, fila_hoja, fondo), con las filas en pixeles de la hoja, de comisura a comisura, y lo que mide el hueco."""
    co, tv = _solo_cuerpo(cuerpo)
    en_labios = piel.en_grupo(cuerpo, 'lips') > 0
    p, _ = cam.proyecta(co)
    x0, y0 = int(p[en_labios, 0].min()) - 4, int(p[en_labios, 1].min()) - 4
    W, H = (int(p[en_labios, 0].max()) + 5 - x0) * K, (int(p[en_labios, 1].max()) + 5 - y0) * K
    def trama(co, tv, de_frente):
        q, z = cam.proyecta(co); t = (q[tv] - (x0, y0)) * K
        vale = (t[..., 0].max(1) > 0) & (t[..., 0].min(1) < W) & (t[..., 1].max(1) > 0) & (t[..., 1].min(1) < H)
        if de_frente: vale &= np.cross(co[tv][:, 1] - co[tv][:, 0], co[tv][:, 2] - co[tv][:, 0])[:, 1] < 0
        y, hecho, zb = piel.pinta(t[vale], co[tv][vale][..., 1:2].astype(np.float32), W, H, fondo_tri=z[tv][vale])
        return np.where(hecho, y[..., 0], 1e3).astype(np.float32), np.where(hecho, zb, 1e3).astype(np.float32)
    y_piel, z_piel = trama(co, tv, True)
    z_dentro = np.full((H, W), 1e3, np.float32)
    for obj in dentro: z_dentro = np.minimum(z_dentro, trama(*piel.triangulos(obj)[::2], False)[1])
    n = int(1.5 * K); junto = cv2.erode(z_piel, np.ones((2 * n + 1, 1), np.uint8))              # la piel mas cercana, un poco mas arriba o mas abajo
    hueco = (z_dentro < z_piel) | (z_piel > junto + 0.004)
    if hueco.any(): hueco[np.abs(np.arange(H) - np.median(np.where(hueco)[0])) > 6 * K] = False        # solo el de entre los labios
    # donde no hay hueco: el borde de cada labio, por las caras que son de uno o de otro
    _, arriba, abajo = _labios(cuerpo)
    q = np.round((p - (x0, y0)) * K).astype(np.int32)
    sirve = en_labios[tv].any(1) & (np.cross(co[tv][:, 1] - co[tv][:, 0], co[tv][:, 2] - co[tv][:, 0])[:, 1] < 0) & (np.maximum(abajo, arriba)[tv].mean(1) > 0.0005)
    de_abajo = abajo[tv].mean(1) > arriba[tv].mean(1); M = []
    for cuales in (sirve & ~de_abajo, sirve & de_abajo):
        m = np.zeros((H, W), np.uint8)
        for t in tv[cuales]: cv2.fillConvexPoly(m, q[t], 1)
        M.append(m.astype(bool))
    ambos = M[0].any(0) & M[1].any(0); hay = hueco.any(0)
    f_arr = np.where(hay, hueco.argmax(0), np.where(ambos, H - M[0][::-1].argmax(0), 0)).astype(np.float32)
    f_aba = np.where(hay, H - hueco[::-1].argmax(0), np.where(ambos, M[1].argmax(0), 0)).astype(np.float32)
    vale = hay | (ambos & (np.abs(f_aba - f_arr) < 1.5 * K))
    vale = cv2.morphologyEx(vale.astype(np.uint8)[None], cv2.MORPH_CLOSE, np.ones((1, 2 * K + 1), np.uint8))[0] > 0
    centro = int(np.clip((cam.proyecta(np.array([[0.0, co[en_labios, 1].min(), co[en_labios, 2].mean()]]))[0][0, 0] - x0) * K, 0, W - 1))
    if not vale[centro]: centro = int(np.where(vale)[0][np.abs(np.where(vale)[0] - centro).argmin()])
    a = b = centro
    while a > 0 and vale[a - 1]: a -= 1
    while b < W - 1 and vale[b + 1]: b += 1
    cols = np.arange(a, b + 1); bueno = (hay | ambos)[cols]
    f_arr = np.interp(cols, cols[bueno], f_arr[cols][bueno]); f_aba = np.interp(cols, cols[bueno], f_aba[cols][bueno])
    y_borde = np.array([y_piel[max(0, int(f) - K):max(1, int(f)), c].min() for f, c in zip(f_arr, cols)])
    y_borde = np.where(y_borde < 100, y_borde, np.median(y_borde[y_borde < 100]))
    # la linea de la hoja: lo mas oscuro, cerca de donde se juntan los labios del modelo
    gris = cv2.GaussianBlur(piel.lum(foto), (0, 0), 1.0)
    cx = x0 + (cols + 0.5) / K; medio = y0 + (f_arr + f_aba) / 2 / K
    filas = medio[:, None] + np.arange(-6, 6.01, 0.25)[None]
    v = toma(gris, np.stack([np.repeat(cx[:, None], filas.shape[1], 1), filas], -1))
    f_hoja = filas[np.arange(len(cols)), v.argmin(1)]
    dientes = (z_dentro < z_piel) & hueco
    mide = {'px2': float(hueco.sum()) / K / K, 'alto': float(hueco.sum(0).max()) / K, 'dientes': float(dientes.sum()) / K / K, 'hay': hay[cols]}
    return cx, y0 + f_arr / K, y0 + f_aba / K, f_hoja, y_borde, mide

def cierra_boca(cuerpo, dentro, cam, foto, solape=0.00015, alcance=0.006, tope=0.001, vueltas=4, ver=None):
    """Cierra la boca en reposo. El cuerpo de serie la trae entreabierta por los lados (asoman los dientes y, en las
       comisuras, las encias): el borde de cada labio se lleva a la linea de la boca de la hoja, con un poco de solape, y lo
       de alrededor lo acompana cada vez menos. Se mueven el reposo y todas las formas a la vez: jawOpen, los visemas y
       demas siguen siendo los mismos desplazamientos respecto al reposo. Devuelve la linea de la boca, en el espacio."""
    ppm = cam.escala; K = 8
    suave = lambda v, mm=1.0: cv2.GaussianBlur(np.asarray(v, np.float32)[None], (0, 0), mm * ppm / 1000 * K)[0]       # las columnas van de octavo en octavo de pixel
    _, arriba, abajo = _labios(cuerpo)
    claro = (np.maximum(arriba, abajo) > 0.0005) & (np.maximum(arriba, abajo) > 2 * np.minimum(arriba, abajo))        # de un labio, sin duda
    claves = cuerpo.data.shape_keys.key_blocks
    linea = None
    for vuelta in range(vueltas + 1):
        cx, f_arr, f_aba, f_hoja, y_borde, mide = linea_de_boca(cuerpo, dentro, cam, foto, K)
        if vuelta == 0:
            print('boca: de la columna %.0f a la %.0f de la hoja; por entre los labios se ve un hueco de %.1f px2 de la hoja, de hasta %.2f mm de alto (dientes y encias en %.1f px2)' %
                  (cx[0], cx[-1], mide['px2'], mide['alto'] / ppm * 1000, mide['dientes']))
            medio = (f_arr + f_aba) / 2
            linea = (cx, medio + np.clip(suave(f_hoja, 1.5) - medio, -tope * ppm, tope * ppm), suave(y_borde, 1.5))       # a donde van los dos bordes
            antes = (cx, f_arr, f_aba, f_hoja)
        if vuelta == vueltas or (vuelta > 0 and mide['px2'] < 0.02): break
        meta = np.interp(cx, linea[0], linea[1])
        n = int(0.002 * ppm * K); paso = 1.0 / K
        ex = np.r_[cx[0] - paso * np.arange(n, 0, -1), cx, cx[-1] + paso * np.arange(1, n + 1)]            # las columnas, con dos milimetros mas por cada lado
        rampa = piel.blando(0, 1, np.r_[np.linspace(0, 1, n), np.ones(len(cx)), np.linspace(1, 0, n)])     # la comisura es un corte en seco: lo que se pide en ella se va perdiendo mas alla
        largo = lambda v, punta=None: np.r_[np.full(n, v[:4].max() if punta is None else v[0]), v, np.full(n, v[-4:].max() if punta is None else v[-1])]
        falta = 1.0 if vuelta == 0 else mide['hay']                               # pasada la primera vuelta, solo donde aun queda hueco
        baja = suave(largo((meta - f_arr + solape * ppm) * falta), 0.5) * rampa            # lo que baja el borde del labio de arriba (px de la hoja)
        sube = suave(largo((f_aba - meta + solape * ppm) * falta), 0.5) * rampa            # lo que sube el del de abajo
        monta = solape * ppm * rampa; meta_x = largo(meta, 0); medio_x = largo((f_arr + f_aba) / 2, 0)
        fondo_x = np.interp(ex, linea[0], linea[2])
        co = np.array([v.co[:] for v in cuerpo.data.vertices]) @ np.array(cuerpo.matrix_world)[:3, :3].T + np.array(cuerpo.matrix_world)[:3, 3]
        p, fondo = cam.proyecta(co); ppm_v = cam.f / fondo
        k = np.clip(np.searchsorted(ex, p[:, 0]), 0, len(ex) - 1)
        fuera = np.clip(ex[0] - p[:, 0], 0, None) + np.clip(p[:, 0] - ex[-1], 0, None)
        d = np.sqrt((fuera / ppm_v) ** 2 + ((p[:, 1] - medio_x[k]) / ppm_v) ** 2 + (co[:, 1] - fondo_x[k]) ** 2)
        peso = 1 - piel.blando(0.001, alcance, d)
        es_abajo = np.where(claro, abajo > arriba, p[:, 1] > medio_x[k])
        # cada borde va a la linea, y ningun vertice la cruza mas que el solape (asi la piel de mas alla de las comisuras no se pliega)
        pide = np.where(es_abajo, -sube[k], baja[k]) * peso            # en filas de la hoja (hacia abajo)
        hasta = np.where(es_abajo, np.minimum(meta_x[k] - monta[k] - p[:, 1], 0), np.maximum(meta_x[k] + monta[k] - p[:, 1], 0))       # lo mas que puede acercarse
        cierra = np.where(es_abajo, pide < 0, pide > 0)
        filas = np.where(cierra, np.where(es_abajo, np.maximum(pide, hasta), np.minimum(pide, hasta)), pide)
        dz = -filas / ppm_v * (d < alcance)
        mueve = np.where(np.abs(dz) > 1e-7)[0]
        for clave in claves:
            for i in mueve: clave.data[i].co.z += dz[i]
        for i in mueve: cuerpo.data.vertices[i].co.z += dz[i]
        cuerpo.data.update()
        print('boca: vuelta %d, el labio de arriba baja hasta %.2f mm y el de abajo sube hasta %.2f mm; se mueven %d vertices' % (vuelta + 1, baja.max() / ppm * 1000, sube.max() / ppm * 1000, len(mueve)))
    print('boca: cerrada; queda a la vista un hueco de %.2f px2 de la hoja (dientes y encias en %.2f px2)' % (mide['px2'], mide['dientes']))
    if ver:
        Z = 6; cx0, f_arr, f_aba, f_hoja = antes
        x0, y0 = int(cx0.min()) - 8, int(f_hoja.min()) - 20; x1, y1 = int(cx0.max()) + 9, int(f_hoja.max()) + 20
        g = cv2.resize((foto[y0:y1, x0:x1] * 255).astype(np.uint8), None, fx=Z, fy=Z, interpolation=cv2.INTER_CUBIC)
        for f, color in ((f_arr, (255, 255, 0)), (f_aba, (0, 255, 0)), (linea[1], (255, 0, 0))):
            pts = np.stack([(cx0 - x0) * Z, (f - y0) * Z], 1).astype(np.int32); cv2.polylines(g, [pts.reshape(-1, 1, 2)], False, color, 1)
        cv2.imwrite(ver, cv2.cvtColor(g, cv2.COLOR_RGB2BGR))
    # la linea, en el espacio: de cada columna, el punto de su rayo que queda al fondo del borde de los labios
    import comun
    ojo = np.array(cam.mundo)[:3, 3]; derecha, sube_c, atras = cam.ejes()
    rayo = derecha[None] * ((linea[0] - comun.ANCHO / 2 - cam.desplaza[0]) / cam.f)[:, None] - sube_c[None] * ((linea[1] - comun.ALTO / 2 - cam.desplaza[1]) / cam.f)[:, None] - atras[None]
    P = ojo[None] + rayo * ((linea[2] - ojo[1]) / rayo[:, 1])[:, None]
    return P[::4, 0], P[::4, 1], P[::4, 2]

def boca_por_dentro(color, peso, pos, normal, hecho, linea, cam, foto, tapa, cerca=0.0025):
    """La raya de la boca, en la textura. Junto a ella la hoja no entraba (la foto se retira de los bordes de lo que se ve,
       y lo de dentro no se ve) y quedaba mas clara que en la hoja. Aqui lo que se ve junto a la raya coge la hoja entera,
       y lo de dentro (el canto de los labios y el forro, que asoman al hablar) el color de la raya."""
    from scipy.spatial import cKDTree
    L = np.stack(linea, 1); N = pos.shape[0]
    caja = hecho & (np.abs(pos[..., 0]) < np.abs(L[:, 0]).max() + 0.01) & (np.abs(pos[..., 2] - L[:, 2].mean()) < 0.02) & (pos[..., 1] < L[:, 1].max() + 0.02)
    d, k = cKDTree(L).query(pos[caja])
    zb, K = tapa; p, z = cam.proyecta(pos[caja])
    se_ve = z < piel.muestrea(zb, p * K) + 0.0008
    hacia = np.array(cam.mundo)[:3, 3][None] - pos[caja]; hacia /= np.linalg.norm(hacia, axis=1, keepdims=True)
    directo = piel.blando(*piel.GIRA, (normal[caja] * hacia).sum(1)) * se_ve
    junto = 1 - piel.blando(0.6 * cerca, cerca, d)
    raya = piel.muestrea(foto, cam.proyecta(L)[0])
    color = color.copy(); peso = peso.copy()
    color[caja] = np.where((se_ve | (junto <= 0))[:, None], color[caja], raya[k])
    peso[caja] = np.maximum(peso[caja], junto * np.where(se_ve, directo, 1.0))
    print('boca: la raya entra en la textura en %d puntos (%d de ellos, de dentro)' % ((junto > 0.5).sum(), ((junto > 0.5) & ~se_ve).sum()))
    return color, peso


# donde pone la hoja de cabeza la oreja, de perfil (en metros del modelo): (de atras a delante) y (de abajo arriba)
OREJA_Y, OREJA_Z = (0.0014, -0.0300), (1.5126, 1.5628)
OREJA_Y0, OREJA_Z0 = (-0.0099, -0.0360), (1.5107, 1.5566)              # y donde la trae el modelo
# el escorzo de frente: el lobulo va pegado a la cara y la punta, separada
def coloca_orejas(cuerpo, alcance=0.022):
    """Lleva las orejas a donde las dibuja la hoja (el modelo las trae 1 cm mas adelante y algo mas pequenas), y la piel de
       alrededor con ellas, poco a poco. En todas las formas de la cara a la vez."""
    from scipy.spatial import cKDTree
    co = np.array([v.co[:] for v in cuerpo.data.vertices]); g = piel.en_grupo(cuerpo, 'ears') > 0.5; dentro = piel.en_grupo(cuerpo, 'body') > 0
    d = np.full(len(co), 1.0)
    for lado in (1, -1):
        o = g & (co[:, 0] * lado > 0); cerca = dentro & (co[:, 0] * lado > 0.02) & (co[:, 2] > 1.40); d[cerca] = np.minimum(d[cerca], cKDTree(co[o]).query(co[cerca])[0])
    w = 1 - piel.blando(0.0, alcance, d)
    lleva = lambda x, a, b: (x - (a[0] + a[1]) / 2) * (b[1] - b[0]) / (a[1] - a[0]) + (b[0] + b[1]) / 2
    dy = (lleva(co[:, 1], OREJA_Y0, OREJA_Y) - co[:, 1]) * w; dz = (lleva(co[:, 2], OREJA_Z0, OREJA_Z) - co[:, 2]) * w
    mueve = np.where(np.abs(dy) + np.abs(dz) > 1e-7)[0]; claves = cuerpo.data.shape_keys.key_blocks if cuerpo.data.shape_keys else []
    for clave in claves:
        for i in mueve: clave.data[i].co.y += dy[i]; clave.data[i].co.z += dz[i]
    for i in mueve: cuerpo.data.vertices[i].co.y += dy[i]; cuerpo.data.vertices[i].co.z += dz[i]
    cuerpo.data.update(); print('orejas: a su sitio; se corren %.1f mm hacia atras y %.1f hacia arriba' % (1000 * dy[g].mean(), 1000 * dz[g].mean()))


def tono_de_la_cara(tex):
    """El color (LAB) que le toca al cuello: el tono de las mejillas y la barbilla, un punto mas oscuro (le da la sombra)."""
    import cv2
    lab = cv2.cvtColor(tex.astype(np.float32), cv2.COLOR_RGB2LAB); N = tex.shape[0]
    zona = lab[int(0.33 * N):int(0.64 * N), int(0.60 * N):int(0.85 * N)].reshape(-1, 3); zona = zona[(zona[:, 0] > 55) & (zona[:, 0] < 92) & (np.abs(zona[:, 1]) < 9)]
    return np.median(zona, 0) * [0.93, 1, 1]


def cuello_al_tono(tex, pos, hecho, tono):
    """El cuello, en la hoja, esta en sombra y pintado con otros grises: con el tono de la cara y una claridad pareja."""
    import cv2
    lab = cv2.cvtColor(np.clip(tex, 0, 1).astype(np.float32), cv2.COLOR_RGB2LAB)
    techo = 1.450 + 0.050 * piel.blando(-0.010, 0.020, pos[..., 1])          # por detras, la nuca entera, hasta debajo del pelo
    k = (1 - piel.blando(0, 0.018, pos[..., 2] - techo)) * piel.blando(-0.078, -0.062, pos[..., 1]) + (1 - piel.blando(1.405, 1.425, pos[..., 2])); k = np.clip(k, 0, 1) * hecho * piel.blando(1.30, 1.34, pos[..., 2]) * 0.95
    lab[..., 1:] = lab[..., 1:] * (1 - k[..., None]) + tono[1:] * k[..., None]
    # y la claridad, casi pareja: donde se juntan los trozos de cada vista quedaban parches (la sombra la pone el motor)
    # La misma para la textura de la cara y la del cuerpo, que se juntan a media altura del cuello
    firme = k > 0.6; print('piel: la claridad del cuello, %.1f; se lleva a %.1f' % (np.median(lab[..., 0][firme]) if firme.any() else 0, tono[0]))
    lab[..., 0] = lab[..., 0] * (1 - 0.92 * k) + tono[0] * 0.92 * k
    return np.clip(cv2.cvtColor(lab, cv2.COLOR_LAB2RGB), 0, 1)


def repasa_lados(tex, C, partes, co, nor, tv, tuv, luz, claridad, de_frente_ya=None, desde=1.36, tono=None):
    """La piel que la vista de frente no ensena bien (las orejas, los lados de la cara y del cuello, la nuca), de la hoja
       de cabeza vista de lado y de espaldas; a la izquierda, la derecha en espejo. co, tv: la piel puesta como en la hoja;
       partes: todo lo que puede taparla. de_frente_ya: cuanto pinto ya la vista de frente en cada punto (None: nada, y
       entonces se pinta tambien esa). La textura va sin luz, que la pone el motor: aqui se le quita."""
    from trama import pinta as pinta_tri, muestrea, ensancha
    import cv2
    N = tex.shape[0]; pos, normal, hecho, _ = piel.extiende(co.astype(np.float32), nor.astype(np.float32), tv, tuv, N)
    ojo = hecho & (pos[..., 2] > desde); p = pos[ojo].astype(np.float64); n = normal[ojo]; ya = np.zeros(len(p)) if de_frente_ya is None else de_frente_ya[ojo].astype(np.float64)
    s0, k = luz['s0'], luz['k']; suma = np.zeros((len(p), 3)); pesos = np.zeros(len(p))
    vistas = [('lado', np.abs(n[:, 0]), lambda c: -np.abs(c[:, 0])), ('espalda', n[:, 1], lambda c: -c[:, 1])] + ([('frente', -n[:, 1], lambda c: c[:, 1])] if de_frente_ya is None else [])
    for v, cara, fondo in vistas:
        H, W = C.m[v].shape; xy, z = [], []
        for c, t in partes: q = C.a_hoja(v, c); xy.append(q[t]); z.append(fondo(c)[t])
        xy, z = np.concatenate(xy), np.concatenate(z); zb = pinta_tri(xy, z[..., None].astype(np.float32), W, H, fondo_tri=z)[2]; zb = np.where(np.isfinite(zb), zb, 1e3).astype(np.float32)
        q = C.a_hoja(v, p).astype(np.float32) + 0.5; dentro = (q[:, 0] > 1) & (q[:, 0] < W - 1) & (q[:, 1] > 1) & (q[:, 1] < H - 1)
        # el color, con la piel limpia seguida por debajo del pelo y de la chaqueta (a la izquierda, ese pelo no esta)
        color, cl = piel.piel_bajo_el_pelo(C.img[v].astype(np.float32) / 255, C.clases[v].astype(np.float32), C.ppm[v], dentro=0.040, sombra=0.90)
        cerca = muestrea(cv2.GaussianBlur((cl[..., 0] + cl[..., 1] + cl[..., 4] < 0.5).astype(np.float32), (0, 0), 6), q)
        w = piel.blando(0.25, 0.65, cara) * dentro * piel.blando(0.4, 0.9, cerca) * (fondo(p) < muestrea(zb, q) + 0.004)
        if v == 'lado': w = w * piel.blando(-0.062, -0.040, p[:, 1])            # la mejilla, el ojo, la nariz y la boca, siempre de frente
        apaga = np.maximum(piel.luz(np.clip(cara, 0, 1), (s0, k)), 0.5)
        suma += muestrea(color, q) / apaga[:, None] / claridad * w[:, None]; pesos += w
    A = np.clip(pesos, 0, 1); G = suma / np.maximum(pesos, 1e-6)[:, None]
    X = np.zeros((N, N, 3), np.float32); Y = np.zeros((N, N), np.float32); X[ojo] = G; Y[ojo] = A * (1 - piel.blando(0.55, 0.95, ya)); F = np.zeros((N, N), np.float32); F[ojo] = ya
    # el tono: donde las dos vistas pintan, la de lado se lleva al de la de frente
    ambas = ((F > 0.6) & (np.where(ojo, 1, 0) > 0)); B = np.zeros((N, N), np.float32); B[ojo] = A; ambas = ambas & (B > 0.6)
    if ambas.sum() > 500:
        razon = np.median(tex[ambas], 0) / np.maximum(np.median(X[ambas], 0), 0.02); print('piel de los lados: al tono de la de frente, por', np.round(razon, 2)); X = X * np.clip(razon, 0.75, 1.35)
    Y = cv2.GaussianBlur(Y, (0, 0), N / 700) * (Y > 0); sale = tex * (1 - Y[..., None]) + np.clip(X, 0, 1) * Y[..., None]
    print('piel: la hoja de cabeza, de lado y de espaldas, pinta %.0f cm2 de textura mas' % (1e4 * _area(co, tv, tuv, Y)))
    if tono is not None: sale = cuello_al_tono(sale, pos, hecho, tono)
    return ensancha(np.where(hecho[..., None], sale, tex).astype(np.float32), hecho, 12)[0]


def _area(co, tv, tuv, Y):
    N = Y.shape[0]; m = tuv.mean(1); y = Y[np.clip(((1 - m[:, 1]) * N).astype(int), 0, N - 1), np.clip((m[:, 0] * N).astype(int), 0, N - 1)]
    return float((np.linalg.norm(np.cross(co[tv[:, 1]] - co[tv[:, 0]], co[tv[:, 2]] - co[tv[:, 0]]), axis=1) / 2 * y).sum())
