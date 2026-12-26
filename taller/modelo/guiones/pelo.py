"""El pelo: una melena lisa por la boca, con la raya a un lado. Es una cascara sobre el craneo que luego cae recta;
   su anchura, su largo, su contorno y su color salen del retrato, y lo que el retrato no ensena se pinta a juego."""
import math
import bpy, numpy as np, cv2
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import piel
from trama import pinta, muestrea, ensancha

COLUMNAS, FILAS_CRANEO, FILAS_CAIDA = 96, 26, 14
ABRE_IZQUIERDA, ABRE_DERECHA = 60, 80          # hasta que giro, en grados, puede la foto abrir hueco en el pelo, por cada lado
blando = piel.blando

def construye(cuerpo, cam, foto, clases, barbilla, N=1024):
    co, nor, tv, tl, tp, uv = piel.malla(cuerpo)
    es_cuerpo = piel.en_grupo(cuerpo, 'body') > 0
    caras = tv[es_cuerpo[tv].all(1)]
    arbol = BVHTree.FromPolygons([Vector(v) for v in co], [tuple(int(i) for i in t) for t in caras])
    de_oreja = (piel.en_grupo(cuerpo, 'ears') > 0)[caras].all(1)
    cuero = piel.en_grupo(cuerpo, 'scalp') > 0.5
    ojos = (co[piel.en_grupo(cuerpo, 'helper-l-eye') > 0].mean(0) + co[piel.en_grupo(cuerpo, 'helper-r-eye') > 0].mean(0)) / 2
    C = np.array([0.0, (co[cuero, 1].min() + co[cuero, 1].max()) / 2, ojos[2] + 0.012])
    cima = co[cuero, 2].max()
    H, W = foto.shape[:2]
    pelo_foto = cv2.GaussianBlur(clases[..., 1].astype(np.float32), (0, 0), 1.2)

    def radio(d, origen=C, lejos=0.6):
        """Hasta donde llega la cabeza desde el origen en la direccion d, y si lo que se toca es una oreja."""
        toca = arbol.ray_cast(Vector(origen + d * lejos), Vector(-d))
        return (lejos - toca[3], bool(de_oreja[toca[2]])) if toca[0] is not None else (0.0, False)

    alfas = (np.arange(COLUMNAS) / COLUMNAS) * 2 * math.pi - math.pi           # 0: delante; +: hacia su izquierda (+X)
    def direccion(alfa, fi):
        return np.array([math.sin(alfa) * math.cos(fi), -math.cos(alfa) * math.cos(fi), math.sin(fi)])
    grados = np.abs(np.degrees(alfas))
    delante = blando(62, 36, grados); detras = blando(110, 150, grados)
    fi_fin = np.radians(delante * 3 + (1 - delante) * ((1 - detras) * -3 + detras * -7))

    # ---- lo que dice la foto: la anchura del pelo a cada altura y hasta donde baja, por cada lado ----
    def ancho_en_foto(lado, z):
        xs = np.arange(0.05, 0.17, 0.0008)
        pts = np.c_[lado * xs, np.full_like(xs, C[1] + 0.01), np.full_like(xs, z)]
        p, _ = cam.proyecta(pts)
        dentro = (p[:, 0] > 2) & (p[:, 0] < W - 2) & (p[:, 1] > 2) & (p[:, 1] < H - 2)
        if dentro.sum() < 5: return np.nan
        es = muestrea(pelo_foto, p[None].astype(np.float32))[0] > 0.5
        es &= dentro
        return xs[es].max() if es.any() else np.nan
    alturas = np.arange(barbilla - 0.01, cima + 0.03, 0.004)
    ancho = {lado: np.array([ancho_en_foto(lado, z) for z in alturas]) for lado in (-1, 1)}
    fin = {}
    for lado in (-1, 1):
        hay = np.isfinite(ancho[lado]) & (alturas < C[2])
        fin[lado] = float(np.clip(alturas[hay].min() if hay.any() else barbilla + 0.03, barbilla + 0.005, barbilla + 0.05))
    print('pelo: centro', C.round(3), 'cima', round(float(cima), 3), '; baja hasta', {k: round(v, 3) for k, v in fin.items()}, '(barbilla %.3f)' % barbilla)

    # ---- la cascara ----
    grueso_arriba, grueso_lado = 0.011, 0.017
    R = np.zeros((FILAS_CRANEO + 1, COLUMNAS)); FI = np.zeros_like(R); oreja = np.zeros(R.shape, bool)
    for j, a in enumerate(alfas):
        for i in range(FILAS_CRANEO + 1):
            fi = math.pi / 2 + (fi_fin[j] - math.pi / 2) * i / FILAS_CRANEO
            FI[i, j] = fi; R[i, j], es = radio(direccion(a, fi))
            oreja[i, j] = es and a < 0                                    # solo la derecha: la izquierda queda bajo el pelo
    if oreja.any():                                                         # alli, el craneo de al lado
        R = ensancha(np.where(oreja, 0, R)[..., None].astype(np.float32), ~oreja, 12)[0][..., 0].astype(float)
    junto_oreja = cv2.GaussianBlur(cv2.dilate(oreja.astype(np.float32), np.ones((3, 3), np.uint8)), (0, 0), 1.2)
    grueso = grueso_arriba + (grueso_lado - grueso_arriba) * blando(math.radians(70), math.radians(5), FI) * (1 - 0.45 * delante[None])
    grueso = grueso * (1 - 0.6 * np.clip(junto_oreja, 0, 1))
    liso = cv2.GaussianBlur(np.pad(R + grueso, ((0, 0), (12, 12)), mode='wrap').astype(np.float32), (0, 0), 2.2)[:, 12:-12]
    R = np.maximum(liso, R + 0.004)
    R = cv2.GaussianBlur(np.pad(R, ((0, 0), (12, 12)), mode='wrap').astype(np.float32), (0, 0), 0.9)[:, 12:-12]
    filas = FILAS_CRANEO + FILAS_CAIDA
    P = np.zeros((filas + 1, COLUMNAS, 3))
    for j, a in enumerate(alfas):
        for i in range(FILAS_CRANEO + 1):
            P[i, j] = C + direccion(a, FI[i, j]) * R[i, j]
        borde = P[FILAS_CRANEO, j]
        lado = 1 if a > 0 else -1
        f_lado = blando(math.radians(100), math.radians(140), abs(a))
        z_fin_lado = fin[lado] * (1 - f_lado) + (min(fin.values()) - 0.004) * f_lado
        cae = blando(30, 52, grados[j])                                  # delante no cae: acaba en la frente
        z_fin = borde[2] * (1 - cae) + min(z_fin_lado, borde[2]) * cae
        for k in range(1, FILAS_CAIDA + 1):
            u = k / FILAS_CAIDA
            z = borde[2] + (z_fin - borde[2]) * u
            escala = 1 + 0.035 * math.sin(math.pi * min(u * 1.3, 1)) - 0.15 * u ** 2.6        # se abre un poco y las puntas vuelven hacia dentro
            r_xy = np.hypot(borde[0] - C[0], borde[1] - C[1]) * escala
            d = np.array([math.sin(a), -math.cos(a), 0.0])
            r_cabeza, es_oreja = radio(d, origen=np.array([C[0], C[1], z]))
            if r_cabeza > 0 and not (es_oreja and a < 0):
                r_xy = max(r_xy, r_cabeza + 0.006)
            P[FILAS_CRANEO + k, j] = borde + (np.array((C[0] + d[0] * r_xy, C[1] + d[1] * r_xy, z)) - borde) * blando(0.0, 0.15, cae)
    for _ in range(5):                                                      # la union del craneo con la caida, sin escalon
        zona = slice(FILAS_CRANEO - 5, filas)
        medio_xy = 0.25 * P[FILAS_CRANEO - 6:filas - 1, :, :2] + 0.5 * P[zona, :, :2] + 0.25 * P[FILAS_CRANEO - 4:filas + 1, :, :2]
        cuanto = (blando(30, 52, grados) * 1.0)[None, :, None]
        P[zona, :, :2] = P[zona, :, :2] * (1 - cuanto) + medio_xy * cuanto
    # la anchura de la foto, a cada altura y por cada lado
    for lado in (-1, 1):
        mios = P[..., 0] * lado > 0
        ahora = np.array([np.max(np.where(mios & (np.abs(P[..., 2] - z) < 0.006), np.abs(P[..., 0]), 0)) for z in alturas])
        razon = np.where(np.isfinite(ancho[lado]) & (ahora > 0.03), ancho[lado] / np.maximum(ahora, 1e-6), np.nan)
        vale = np.isfinite(razon)
        if vale.sum() < 3: continue
        razon = np.interp(alturas, alturas[vale], razon[vale])
        razon = np.clip(cv2.GaussianBlur(razon[None].astype(np.float32), (0, 0), 3)[0], 0.86, 1.32)
        print('pelo: lado', lado, 'se ensancha entre x%.2f y x%.2f' % (razon.min(), razon.max()))
        g = np.interp(P[..., 2], alturas, razon)
        P[..., 0] = np.where(mios, P[..., 0] * (1 + (g - 1) * np.abs(np.sin(alfas))[None] ** 0.6), P[..., 0])

    # ---- la malla ----
    vs = P.reshape(-1, 3)
    idx = lambda i, j: i * COLUMNAS + (j % COLUMNAS)
    caras, uvs = [], []
    for i in range(filas):
        for j in range(COLUMNAS):
            caras.append((idx(i, j), idx(i + 1, j), idx(i + 1, j + 1), idx(i, j + 1)))
            uvs.append(((j / COLUMNAS, 1 - i / filas), (j / COLUMNAS, 1 - (i + 1) / filas), ((j + 1) / COLUMNAS, 1 - (i + 1) / filas), ((j + 1) / COLUMNAS, 1 - i / filas)))
    m = bpy.data.meshes.new('pelo'); m.from_pydata([tuple(v) for v in vs], [], caras); m.update()
    capa = m.uv_layers.new(name='UVMap')
    for p, us in zip(m.polygons, uvs):
        for li, u in zip(p.loop_indices, us): capa.data[li].uv = u
    for p in m.polygons: p.use_smooth = True
    obj = bpy.data.objects.new('pelo', m); bpy.context.scene.collection.objects.link(obj)
    if np.mean([p.normal.dot(p.center - Vector(C)) for p in m.polygons]) < 0:
        m.flip_normals()
    m.update()

    # ---- su textura ----
    c2, n2, tv2, tl2, _, uv2 = piel.malla(obj)
    pos, normal, hecho, _ = piel.extiende(c2, n2, tv2, uv2[tl2], N)
    tapa, K = piel.fondo_de([(cuerpo, 'body'), (obj, None)], cam, W, H)
    p, z = cam.proyecta(pos.reshape(-1, 3)); p = p.reshape(N, N, 2); z = z.reshape(N, N)
    margen = np.minimum.reduce([p[..., 0], W - p[..., 0], p[..., 1], H - p[..., 1]])
    se_ve = (z < muestrea(tapa, p * K) + 0.006) & (margen > 1)
    ojo = np.array(cam.mundo)[:3, 3]
    hacia = ojo[None, None] - pos; hacia /= np.maximum(np.linalg.norm(hacia, axis=2, keepdims=True), 1e-6)
    de_frente = (normal * hacia).sum(2)
    color = muestrea(foto, p); es_pelo = muestrea(pelo_foto, p)
    # Donde hay pelo y donde no. La foto solo manda donde la cascara se ve bien de frente; lo que queda de canto se
    # rellena con lo de al lado. Y solo puede abrir hueco delante de la cara y, a su derecha, hasta detras de la oreja,
    # que lleva al aire: a su izquierda el pelo la tapa.
    fiable = (de_frente > 0.3) & se_ve & (margen > 3) & hecho
    hay = blando(0.25, 0.55, es_pelo).astype(np.float32)
    hay, _ = ensancha(np.where(fiable, hay, 0)[..., None], fiable, 90)
    hay = hay[..., 0]
    grados_t = ((np.arange(N) + 0.5) / N * 360 - 180)[None, :]                    # el giro de cada columna de la textura
    abre = np.where(grados_t > 0, blando(ABRE_IZQUIERDA + 12, ABRE_IZQUIERDA - 12, grados_t), blando(ABRE_DERECHA + 10, ABRE_DERECHA - 10, -grados_t))
    opaco = 1 - abre * (1 - hay)
    opaco = np.maximum(opaco, blando(0.2, 0.1, (np.arange(N) + 0.5) / N)[:, None]).astype(np.float32)      # la coronilla, siempre
    for valor, minimo in ((0, N * N // 250), (1, N * N // 2500)):          # fuera los agujeros sueltos; fuera los mechones sueltos
        n, marcas, datos, _ = cv2.connectedComponentsWithStats(((opaco > 0.5) == bool(valor)).astype(np.uint8), connectivity=8)
        for i in range(1, n):
            if datos[i, cv2.CC_STAT_AREA] < minimo:
                opaco[marcas == i] = 1 - valor
    opaco = cv2.GaussianBlur(opaco, (0, 0), 1.0)
    # la oreja derecha, al aire: donde la cascara la tendria debajo, no hay pelo
    M = N // 4
    pm = pos[2::4, 2::4]; hueco = np.zeros((M, M), np.float32)
    for i, j in zip(*np.nonzero((pm[..., 0] < -0.03) & (np.abs(pm[..., 2] - C[2]) < 0.06) & hecho[2::4, 2::4])):
        o = pm[i, j].astype(float); eje = np.array([C[0], C[1], o[2]]); d = eje - o; largo_d = np.linalg.norm(d)
        toca = arbol.ray_cast(Vector(o), Vector(d / largo_d), largo_d)
        if toca[0] is not None and de_oreja[toca[2]]:
            hueco[i, j] = 1
    if hueco.any():
        hueco = cv2.dilate(hueco, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
        hueco = cv2.GaussianBlur(cv2.resize(hueco, (N, N), interpolation=cv2.INTER_LINEAR), (0, 0), 2.0)
        opaco = opaco * (1 - np.clip(hueco * 1.6, 0, 1))
        print('pelo: la oreja derecha asoma por un hueco de', int((hueco > 0.5).sum()), 'puntos de la textura')
    peso = (blando(0.12, 0.4, de_frente) * se_ve * blando(2, 14, margen) * blando(0.55, 0.9, es_pelo)).astype(np.float32)
    peso = np.minimum(peso, blando(0.5, 0.98, cv2.GaussianBlur(peso, (0, 0), 4)))
    # lo que la foto no ensena: hebras de la raiz a la punta, con el color de la foto de al lado
    rng = np.random.default_rng(11)
    hebras = np.zeros((N, N), np.float32)
    for ancho_h, alto_h, fuerza in ((N, 10, 0.5), (N // 2, 6, 0.3), (N // 5, 4, 0.2)):
        ruido = rng.random((alto_h, ancho_h)).astype(np.float32)
        ruido = np.concatenate([ruido, ruido[:, :8]], 1)
        hebras += fuerza * cv2.resize(ruido, (N + int(8 * N / ancho_h), N), interpolation=cv2.INTER_CUBIC)[:, :N]
    fila = (np.arange(N) + 0.5) / N                                               # 0 arriba (la coronilla), 1 en las puntas
    brillo = 1 + 0.55 * np.exp(-((fila - 0.30) / 0.07) ** 2) + 0.25 * np.exp(-((fila - 0.72) / 0.09) ** 2)
    w3 = peso[..., None]
    medio = (color * w3).sum((0, 1)) / max(float(peso.sum()), 1.0)
    oscuro = np.percentile(piel.lum(color)[peso > 0.9], 35) / max(piel.lum(medio[None])[0], 1e-3)
    base = np.broadcast_to(medio * oscuro, color.shape).astype(np.float32).copy()
    for sigma in (N / 7, N / 20):
        num = cv2.GaussianBlur(color * w3, (0, 0), sigma); den = cv2.GaussianBlur(peso, (0, 0), sigma)[..., None]
        sabe = np.clip(den / 0.25, 0, 1)
        base = sabe * (num / np.maximum(den, 1e-6)) * 0.9 + (1 - sabe) * base
    pintado = np.clip(base * (0.55 + 0.9 * hebras)[..., None] * brillo[:, None, None], 0, 1)
    textura = w3 * color + (1 - w3) * pintado
    largo = cv2.GaussianBlur(hebras[N // 2:N // 2 + 1], (0, 0), 1.5)[0]; largo = (largo - largo.min()) / max(float(np.ptp(largo)), 1e-6)
    grueso_m = cv2.GaussianBlur(hebras[N // 3:N // 3 + 1], (0, 0), 14)[0]; grueso_m = (grueso_m - grueso_m.min()) / max(float(np.ptp(grueso_m)), 1e-6)
    acaba = 1 - 0.012 - 0.05 * (0.55 * largo + 0.45 * grueso_m)               # cada mechon acaba a su altura
    opaco = opaco * blando(0.004, -0.004, fila[:, None] - acaba[None, :])
    rgba = np.dstack([np.clip(textura, 0, 1), np.clip(opaco, 0, 1)])
    falta = ~hecho
    ultimo = np.maximum.accumulate(np.where(falta, 0, np.arange(N)[:, None]), axis=0)
    rgba = np.where(falta[..., None], rgba[ultimo, np.arange(N)[None, :]], rgba)
    print('pelo: %d vertices; la foto entra en el %.0f%% de la textura; color medio %s' % (len(vs), 100 * (peso > 0.5).mean(), np.round(medio, 3)))
    return obj, rgba
