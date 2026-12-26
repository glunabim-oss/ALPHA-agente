"""La piel: el retrato proyectado sobre la cabeza y, donde la foto no llega, la piel de serie llevada al mismo tono.
   La foto trae su luz pintada (de frente claro, de lado oscuro). Se le quita aqui, y el motor la vuelve a poner
   segun por donde se mire: asi la cabeza girada sigue pareciendo el retrato y no una careta."""
import numpy as np, cv2
from PIL import Image
from scipy.optimize import least_squares
from trama import pinta, muestrea, ensancha

def blando(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)

def lum(c):
    return c[..., 0] * 0.299 + c[..., 1] * 0.587 + c[..., 2] * 0.114

def malla(obj):
    m = obj.data; m.calc_loop_triangles()
    mw = np.array(obj.matrix_world)
    co = np.array([v.co for v in m.vertices]) @ mw[:3, :3].T + mw[:3, 3]
    nor = np.array([v.normal for v in m.vertices]) @ mw[:3, :3].T
    tv = np.array([t.vertices for t in m.loop_triangles]); tl = np.array([t.loops for t in m.loop_triangles])
    tp = np.array([t.polygon_index for t in m.loop_triangles])
    uv = np.array([d.uv[:] for d in m.uv_layers.active.data])
    return co, nor, tv, tl, tp, uv

def en_grupo(obj, nombre):
    g = obj.vertex_groups[nombre].index
    return np.array([next((x.weight for x in v.groups if x.group == g), 0.0) for v in obj.data.vertices])

def triangulos(obj, grupo=None):
    co, nor, tv, tl, tp, uv = malla(obj)
    if grupo is not None:
        sirve = (en_grupo(obj, grupo) > 0)[tv].all(1); tv, tl = tv[sirve], tl[sirve]
    return co, nor, tv, uv[tl]

def islas(obj):
    """A que isla de la textura pertenece cada cara del objeto."""
    m = obj.data
    clave, padre = {}, []
    def raiz(i):
        while padre[i] != i:
            padre[i] = padre[padre[i]]; i = padre[i]
        return i
    uv = m.uv_layers.active.data
    de_cara = np.zeros(len(m.polygons), int)
    for p in m.polygons:
        ids = []
        for li in p.loop_indices:
            k = (m.loops[li].vertex_index, round(uv[li].uv[0], 5), round(uv[li].uv[1], 5))
            if k not in clave:
                clave[k] = len(padre); padre.append(len(padre))
            ids.append(clave[k])
        for i in ids[1:]:
            a, b = raiz(ids[0]), raiz(i)
            if a != b: padre[b] = a
        de_cara[p.index] = ids[0]
    return np.array([raiz(i) for i in de_cara])

def fondo_de(objs, cam, W, H, K=2):
    """Lo que tapa, visto por la camara del retrato: a que distancia queda lo primero que se ve en cada punto."""
    xy, z = [], []
    for o, g in objs:
        c, _, t, _ = triangulos(o, g); p, zz = cam.proyecta(c); xy.append(p[t] * K); z.append(zz[t])
    xy, z = np.concatenate(xy), np.concatenate(z)
    cerca = (xy[..., 0].max(1) > 0) & (xy[..., 0].min(1) < W * K) & (xy[..., 1].max(1) > 0) & (xy[..., 1].min(1) < H * K)
    zb = pinta(xy[cerca], z[cerca][..., None].astype(np.float32), W * K, H * K, fondo_tri=z[cerca])[2]
    return np.where(np.isfinite(zb), zb, 1e3), K

def extiende(co, nor, tv, tuv, N, extra=None):
    """Lleva la malla a su textura: de cada punto de la textura, su sitio en el espacio y hacia donde mira."""
    xy = tuv.copy(); xy[..., 0] *= N; xy[..., 1] = (1 - xy[..., 1]) * N
    if extra is not None and extra.ndim == 1: extra = extra[:, None]
    capas = [co[tv], nor[tv]] + ([extra[tv]] if extra is not None else [])
    mapa, hecho = pinta(xy, np.concatenate(capas, 2).astype(np.float32), N, N)
    pos, normal = mapa[..., :3], mapa[..., 3:6]
    normal = normal / np.maximum(np.linalg.norm(normal, axis=2, keepdims=True), 1e-6)
    return pos, normal, hecho, (mapa[..., 6:] if extra is not None else None)

def aprovecha(obj, margen=0.008):
    """El despliegue de MakeHuman es el del cuerpo entero: cada prenda, cortada de el, llena un cuarto de su textura. Aqui
       la isla mas grande se estira hasta llenarla, y las demas (si las hay) van en una franja, por debajo."""
    import scipy.sparse as sp
    from scipy.sparse import csgraph
    me = obj.data; capa = me.uv_layers.active.data; uv = np.array([d.uv[:] for d in capa], np.float64); vert = np.array([l.vertex_index for l in me.loops])
    _, punto = np.unique(np.column_stack([vert, np.round(uv * 1e5)]).astype(np.int64), axis=0, return_inverse=True); punto = punto.ravel()
    i, j = [], []
    for p in me.polygons:
        q = punto[list(p.loop_indices)]; i += list(q); j += list(np.roll(q, 1))
    n = punto.max() + 1; _, isla = csgraph.connected_components(sp.coo_matrix((np.ones(len(i)), (i, j)), shape=(n, n)), directed=False); isla = isla[punto]
    cuantos = np.bincount(isla); gorda = cuantos.argmax(); chicas = [k for k in np.argsort(-cuantos) if k != gorda and cuantos[k]]
    q = isla == gorda; lo, hi = uv[q].min(0), uv[q].max(0); suelo = 0.07 if chicas else margen
    caja = lambda k: (uv[isla == k].min(0), uv[isla == k].max(0)); nuevo = uv.copy()
    nuevo[q] = (uv[q] - lo) / (hi - lo) * [1 - 2 * margen, 1 - margen - suelo] + [margen, suelo]
    for k, c in enumerate(chicas):
        a, b = caja(c); ancho = 1 / max(8, len(chicas)); nuevo[isla == c] = (uv[isla == c] - a) / np.maximum(b - a, 1e-6) * [ancho - 2 * margen, suelo - 3 * margen] + [k * ancho + margen, margen]
    for d, x in zip(capa, nuevo): d.uv = x
    me.update()
    print('%s: su despliegue llenaba el %.0f%% de la textura en una caja de %.2f x %.2f; %d islas sueltas' % (obj.name, 100 * np.prod(hi - lo), *(hi - lo), len(chicas)))


def luz(de_frente, a):
    """La luz del retrato: clara lo que mira a la camara, oscura lo que se vuelve."""
    s0, k = a
    return s0 + (1 - s0) * np.clip(de_frente, 0, 1) ** k

GIRA = (0.34, 0.66)            # cuanto ha de mirar a la camara un punto para coger el color de la foto

def piel_bajo_el_pelo(foto, clases, ppm, dentro=0.030, cerca=0.0045, sombra=0.60):
    """La hoja, con la piel seguida por debajo del pelo: junto a su nacimiento no se sabe de que color es la piel que el
       pelo tapa (y se ve en cuanto se gira la cabeza): se lleva hacia dentro el de la piel limpia de al lado. De lo dibujado
       en el filo (los pelillos, la sombra de la melena) queda lo claro y lo oscuro, sin pasar de `sombra`, pero no el azul.
       Devuelve la hoja y las clases asi, listas para proyecta_foto."""
    es = (clases[..., 0] + clases[..., 1] + clases[..., 4] < 0.5).astype(np.uint8)
    es = cv2.morphologyEx(es, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    hondo = cv2.distanceTransform(es, cv2.DIST_L2, 5) / ppm; fuera = cv2.distanceTransform(1 - es, cv2.DIST_L2, 5) / ppm
    limpia = (hondo > cerca).astype(np.float32)
    pila = [(foto * limpia[..., None], limpia)]
    while min(pila[-1][1].shape) > 4: pila.append((cv2.pyrDown(pila[-1][0]), cv2.pyrDown(pila[-1][1])))
    r = pila[-1][0] / np.maximum(pila[-1][1], 1e-5)[..., None]
    for c, w in reversed(pila[:-1]):
        a = np.clip(w, 0, 1)[..., None]; r = a * c / np.maximum(w, 1e-5)[..., None] + (1 - a) * cv2.pyrUp(r, dstsize=(c.shape[1], c.shape[0]))
    mete = (1 - blando(cerca * 0.45, cerca, hondo))[..., None].astype(np.float32)
    raya = np.clip(lum(foto) / np.maximum(lum(r), 1e-3), sombra, 1.06)[..., None]
    raya = raya + (sombra + 0.12 - raya) * blando(0.004, 0.012, fuera)[..., None]          # mas adentro ya no hay dibujo que seguir: sombra, y lisa
    foto = foto * (1 - mete) + r * raya * mete; clases = clases.copy()
    alcanza = (es == 0) & (fuera < dentro) & (clases[..., 0] < 0.5); clases[alcanza] = 0; clases[alcanza, 3] = 1
    filo = (es > 0) & (hondo < cerca); clases[filo] = 0; clases[filo, 3] = 1
    return foto.astype(np.float32), clases

def proyecta_foto(pos, normal, hecho, cam, foto, clases, tapa, barbilla):
    zb, K = tapa; H, W = foto.shape[:2]; N = pos.shape[0]
    p, z = cam.proyecta(pos.reshape(-1, 3)); p = p.reshape(N, N, 2); z = z.reshape(N, N)
    dentro = (p[..., 0] > 1) & (p[..., 0] < W - 1) & (p[..., 1] > 1) & (p[..., 1] < H - 1)
    se_ve = (z < muestrea(zb, p * K) + 0.004) & dentro & hecho
    ojo = np.array(cam.mundo)[:3, 3]
    hacia = ojo[None, None] - pos; hacia /= np.maximum(np.linalg.norm(hacia, axis=2, keepdims=True), 1e-6)
    de_frente = (normal * hacia).sum(2)
    color = muestrea(foto, p)
    es_piel = muestrea(cv2.GaussianBlur((1 - clases[..., 0] - clases[..., 1] - clases[..., 4]).astype(np.float32), (0, 0), 2.5), p)       # ni pelo ni fondo, y lejos de los mechones
    peso = blando(*GIRA, de_frente) * se_ve * blando(0.72, 0.95, es_piel)
    if barbilla is not None: peso = peso * blando(barbilla - 0.03, barbilla + 0.008, pos[..., 2])        # un retrato: de la barbilla para abajo no vale
    suave = cv2.GaussianBlur(peso.astype(np.float32), (0, 0), N / 400)
    peso = np.minimum(peso, blando(0.5, 0.98, suave)).astype(np.float32)          # se retira de los bordes
    bajo_pelo = (muestrea(cv2.GaussianBlur(clases[..., 1].astype(np.float32), (0, 0), 1.5), p) * se_ve * blando(0.1, 0.4, de_frente)).astype(np.float32)
    return color, peso, de_frente, bajo_pelo

def ajusta_luz(color, serie, peso, de_frente):
    """Que luz explica mejor lo claro y lo oscuro de la foto, comparada con una piel lisa."""
    sirve = peso > 0.9
    r = lum(color)[sirve] / np.maximum(lum(serie)[sirve], 1e-3); c = de_frente[sirve]
    med = np.median(r); cuenta = (r > 0.5 * med) & (r < 1.8 * med)            # fuera cejas, ojos, labios y brillos
    r, c = r[cuenta], c[cuenta]
    paso = max(1, len(r) // 40000); r, c = r[::paso], c[::paso]
    def falta(x):
        return np.log(x[0] * luz(c, x[1:])) - np.log(r)
    sol = least_squares(falta, [float(np.clip(med, 0.2, 4)), 0.4, 1.5], bounds=([0.1, 0.05, 0.3], [5, 0.95, 6]), loss='soft_l1', f_scale=0.15)
    return tuple(float(v) for v in sol.x[1:]), float(sol.x[0]), float(np.abs(sol.fun).mean())

def lleva_al_tono(serie, color, peso, medio=None):
    """La piel de serie con el tono de la foto: junto a ella, el de al lado; lejos, el medio."""
    w3 = peso[..., None]; N = serie.shape[0]
    if medio is None:
        medio = (color * w3).sum((0, 1)) / np.maximum((serie * w3).sum((0, 1)), 1e-6)
    razon = np.broadcast_to(medio, serie.shape).astype(np.float32).copy()
    if peso.max() > 0:
        for sigma in (N / 9, N / 28, N / 90):
            num = cv2.GaussianBlur(color * w3, (0, 0), sigma); den = cv2.GaussianBlur(serie * w3, (0, 0), sigma)
            sabe = np.clip(cv2.GaussianBlur(peso, (0, 0), sigma) / 0.2, 0, 1)[..., None]
            razon = sabe * (num / np.maximum(den, 1e-6)) + (1 - sabe) * razon
    tono = lum(np.asarray(medio, np.float32)); razon = razon * np.minimum(1, 1.15 * tono / np.maximum(lum(razon), 1e-6))[..., None]        # sin pasarse de clara junto a un brillo
    sale = serie * razon
    return np.clip(sale / np.maximum(sale.max(-1, keepdims=True), 1), 0, 1), medio            # y si se pasa, baja entera: recortar solo el azul la pone amarilla

def guarda(textura, ruta, calidad=90):
    img = Image.fromarray((np.clip(textura, 0, 1) * 255 + 0.5).astype('uint8'))
    img.save(ruta, quality=calidad) if ruta.endswith('.jpg') else img.save(ruta, optimize=True)

def pinta_ojos(N, centros, radio_iris, color_iris=None, blanco=None):
    """Los dos ojos: blanco azulado, iris azul con su cerco oscuro y sus hebras, y la pupila."""
    rng = np.random.default_rng(7)
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) + 0.5
    img = np.empty((N, N, 3), np.float32); img[:] = (0.66, 0.73, 0.83) if blanco is None else np.clip(np.asarray(blanco) * 1.06, 0, 1)
    for cx, cy in centros:
        dx, dy = xx - cx * N, yy - cy * N
        r = np.hypot(dx, dy) / (radio_iris * N); ang = np.arctan2(dy, dx)
        # venillas y sombra del blanco hacia fuera
        img *= (1 - 0.05 * blando(1.2, 3.2, r))[..., None]
        hebras = np.zeros_like(r)
        for f, a in ((37, 0.5), (71, 0.3), (113, 0.2)):
            hebras += a * np.sin(ang * f + rng.uniform(0, 6.28) + 2.0 * np.sin(ang * 5 + rng.uniform(0, 6.28)))
        hebras = 0.5 + 0.5 * hebras
        claro = np.array((0.26, 0.52, 0.84)); medio = np.array((0.11, 0.32, 0.66)); oscuro = np.array((0.03, 0.09, 0.24))
        if color_iris is not None:
            claro = np.clip(np.asarray(color_iris) * 1.22, 0, 1); medio = np.asarray(color_iris) * 0.86; oscuro = np.asarray(color_iris) * 0.22
        t = blando(0.30, 0.75, r)[..., None]
        iris = (claro * (1 - t) + medio * t) * (0.80 + 0.32 * hebras[..., None])
        iris = iris * (1 - 0.35 * blando(0.52, 0.40, r))[..., None]                                # sombra junto a la pupila
        cerco = blando(0.80, 0.99, r)[..., None]; iris = iris * (1 - cerco) + oscuro * cerco      # el cerco
        pupila = blando(0.43, 0.36, r)[..., None]; iris = iris * (1 - pupila) + np.array((0.015, 0.03, 0.07)) * pupila
        borde = blando(1.06, 0.97, r)[..., None]
        img = img * (1 - borde) + iris * borde
    return np.clip(img, 0, 1)
