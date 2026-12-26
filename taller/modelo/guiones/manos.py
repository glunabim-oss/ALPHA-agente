"""Las manos, pintadas con la propia hoja de diseno (el color de porcelana, las unas, los nudillos y los tendones).
   Van en la textura de la piel, que el motor alumbra: a lo que se coge de la hoja se le quita esa luz, y asi desde donde
   mira la hoja la mano sale con sus colores. Lo que ninguna vista ensena (la palma, entre los dedos) se queda con la piel
   de serie, llevada al tono de lo pintado. En la textura, cada mano pasa a ocupar mucho mas sitio (del cuerpo ya solo
   quedan a la vista el cuello y las manos): asi caben las unas y las lineas finas de la hoja."""
import numpy as np, cv2
from scipy import ndimage
import piel, sastre, traje, proyecta
from trama import pinta as pinta_tri, muestrea, ensancha

SITIO = {'Right': (0.17, 0.21), 'Left': (0.585, 0.21)}       # la esquina de cada mano en la textura de la piel (un hueco que el cuello y las munecas dejan libre)
LADO = 0.405                                                 # y lo que ocupa, de lado: el doble que de serie, 1.6 puntos por milimetro (la hoja trae 0.9)
DE_CARA = 0.75                                               # una vista pinta lo que le da la cara al menos asi (el coseno): lo demas, de refilon, no
LINEA = 0.75                                                 # una linea del dibujo es perfil (y no piel) si es mas oscura que esto, de lo que la rodea
SOMBRA = (0.72, 1.25)                                        # lo pintado no se aparta de la piel de serie mas que esto: la sombra que la hoja pinta en una vista no ha de verse como una mancha desde otra
FINO = 4                                                     # los dedos no llegan a 6 px de ancho en la hoja: lo que se tapan unos a otros se mira con este aumento
CENIT = 0.8                                                  # cuanto cuenta mirar al suelo en la luz de la piel (visor/aspecto.js)

def luz_del_motor(de_frente, arriba, luz, claridad):
    """La luz que el motor pone a la piel (aspecto.js): clara lo que mira a quien la ve, algo menos lo que mira al suelo."""
    t = np.clip((arriba + 0.6) / 1.0, 0, 1); t = t * t * (3 - 2 * t)
    return (luz['s0'] + (1 - luz['s0']) * np.clip(de_frente, 0, 1) ** luz['k']) * (CENIT + (1 - CENIT) * t) * claridad

def islas_de_mano(cuerpo):
    """Las caras de cada mano: su isla de la textura (la mano entera, hasta la muneca). {'Left': caras, 'Right': caras}."""
    me = cuerpo.data; isla = piel.islas(cuerpo)
    W, nombres = traje.pesos(cuerpo)
    r = {}
    for lado in ('Left', 'Right'):
        mano = W[:, [i for i, n in enumerate(nombres) if (lado + 'Hand') in n]].sum(1)
        de_mano = np.array([mano[list(p.vertices)].mean() for p in me.polygons]) > 0.5
        cuenta = {i: int((isla == i).sum()) for i in np.unique(isla[de_mano])}
        r[lado] = np.where(isla == max(cuenta, key=cuenta.get))[0]
    return r

def agranda(cuerpo, caras, base, N):
    """Lleva cada mano a su sitio nuevo, mas grande, en la textura de la piel. Devuelve la textura (N, N, 3) con la piel de
       serie de cada mano ya copiada alli."""
    me = cuerpo.data; capa = me.uv_layers.active.data
    tex = cv2.resize(base, (N, N), interpolation=cv2.INTER_AREA) if base.shape[0] != N else base.copy()
    for lado, cs in caras.items():
        li = np.array([l for c in cs for l in me.polygons[c].loop_indices])
        uv = np.array([capa[l].uv[:] for l in li]); u0, v0 = uv.min(0); u1, v1 = uv.max(0)
        k = LADO / max(u1 - u0, v1 - v0); a, b = SITIO[lado]
        if abs(k - 1) < 1e-3 and abs(u0 - a) < 1e-3 and abs(v0 - b) < 1e-3: continue          # ya estaba en su sitio
        for l, (u, v) in zip(li, uv): capa[l].uv = (a + (u - u0) * k, b + (v - v0) * k)
        # la piel de serie de esa isla, a su sitio nuevo: cada punto nuevo mira de donde viene (con un margen alrededor)
        m = 12 / N
        xs = np.arange(max(int((a - m) * N), 0), min(int(np.ceil((a + (u1 - u0) * k + m) * N)), N)); ys = np.arange(max(int((1 - b - (v1 - v0) * k - m) * N), 0), min(int(np.ceil((1 - b + m) * N)), N))
        X, Y = np.meshgrid((xs + 0.5) / N, 1 - (ys + 0.5) / N)
        viene = np.stack([(u0 + (X - a) / k) * base.shape[1], (1 - (v0 + (Y - b) / k)) * base.shape[0]], -1)
        tex[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1] = cv2.remap(base, viene[..., 0].astype(np.float32) - 0.5, viene[..., 1].astype(np.float32) - 0.5, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    me.update()
    return np.clip(tex, 0, 1)

def de_lado(R, es_piel, visible):
    """De lado la mano cae sobre el muslo, dentro de la silueta, y ademas la hoja la dibuja mas baja que de frente. Aqui
       se halla lo que hay que correr la mano del modelo para dar con la de la hoja (dx, dy), el campo que acaba de casar
       sus bordes, y la mano de la hoja. visible: lo que se ve de la mano derecha del modelo."""
    nada = (0, 0), np.zeros(visible.shape + (2,), np.float32), np.zeros(visible.shape, bool)
    ys, xs = np.nonzero(visible)
    if not len(ys): return nada
    zona = np.zeros_like(visible); zona[max(ys.min() - 20, 0):ys.max() + 45, max(xs.min() - 30, 0):xs.max() + 30] = True
    n, marcas, datos, _ = cv2.connectedComponentsWithStats((es_piel & zona).astype(np.uint8), 8)
    if n < 2: return nada
    hoja = marcas == (1 + int(np.argmax(datos[1:, cv2.CC_STAT_AREA])))
    mejor = (-1.0, 0, 0)
    for dy in range(0, 31):
        for dx in range(-10, 11):
            a = np.roll(np.roll(visible, dy, 0), dx, 1); k = (a & hoja).sum() / max(1, (a | hoja).sum())
            if k > mejor[0]: mejor = (float(k), dx, dy)
    _, dx, dy = mejor
    corrida = np.roll(np.roll(visible, dy, 0), dx, 1)
    U, (media, parte) = sastre.campo(corrida, hoja, corrida, 9, sigmas=(12, 6, 3))
    print('manos, de lado: la de la hoja cuelga %d px mas abajo y %d mas adelante que la del modelo; corrida, coinciden el %.0f%% y sus bordes quedan a %.1f px' % (dy, dx, 100 * mejor[0], media))
    return (dx, dy), U, hoja

def tapa_fina(xy, z):
    """Lo que la mano se tapa a si misma en una vista, con FINO veces el detalle de la hoja. xy (m,3,2), en pixeles de la
       hoja; z (m,3), el fondo. Devuelve una funcion: de un sitio de la hoja, el fondo de lo primero que alli se ve."""
    o = np.floor(xy.reshape(-1, 2).min(0)) - 2; fin = np.ceil(xy.reshape(-1, 2).max(0)) + 2
    ancho, alto = ((fin - o) * FINO).astype(int)
    zb = pinta_tri(((xy - o) * FINO).astype(np.float32), z[..., None].astype(np.float32), int(ancho), int(alto), fondo_tri=z.astype(np.float32))[2]
    zb = np.where(np.isfinite(zb), zb, 1e3).astype(np.float32)
    zb = cv2.erode(zb, np.ones((3, 3), np.uint8))                              # lo mas cercano de alrededor: un punto del borde de un dedo no se da por visto si lo tapa el de al lado
    return lambda cf: muestrea(zb, (cf - o.astype(np.float32)) * FINO)

def sin_islotes(fia, menor):
    """Lo pintado, sin sus trozos sueltos de menos de `menor` puntos (un resquicio entre dos dedos, visto de refilon)."""
    n, marcas, datos, _ = cv2.connectedComponentsWithStats((fia > 0.5).astype(np.uint8), 8)
    grandes = np.zeros(n, bool); grandes[1:] = datos[1:, cv2.CC_STAT_AREA] >= menor
    return np.where((fia > 0.5) & ~grandes[marcas], 0, fia).astype(np.float32)

def perfiles(img):
    """Las lineas oscuras del dibujo (el perfil de cada dedo, de hasta 4 px): no son piel, y pintadas sobre los dedos se ven
       como manchas en cuanto la mano se mira desde otro lado. Las lineas suaves (las unas, los tendones) se quedan."""
    l = piel.lum(img.astype(np.float32) / 255)
    return l < LINEA * cv2.morphologyEx(l, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))

_PIEL = {}
def piel_de_hoja(R, v):
    """Lo que en una vista de la hoja tiene color de piel (sin motas sueltas)."""
    if v not in _PIEL: _PIEL[v] = proyecta.sin_motas(proyecta.piel_de(R.imagen(v)) & R.mascara(v), 60)
    return _PIEL[v]

def pinta(hoja, R, cuerpo, co, manga_derecha, base, luz, claridad, N=1024, ver=None):
    """La textura de la piel (N, N, 3) con las manos pintadas, y la parte de las manos que la hoja ensena bien.
       hoja: proyecta.Hoja; co: los vertices del cuerpo puesto como en la hoja; manga_derecha: (vertices, triangulos) de
       la manga derecha, puesta igual; base: la textura de la piel de serie; luz, claridad: como alumbra el motor la piel."""
    me = cuerpo.data
    caras = islas_de_mano(cuerpo)
    tex = agranda(cuerpo, caras, base, N)
    _, _, tv, tl, tp, uv = piel.malla(cuerpo)                                   # la malla en reposo: de aqui salen los triangulos y su sitio en la textura
    es_mano = np.zeros(len(me.polygons), bool)
    for cs in caras.values(): es_mano[cs] = True
    tri = es_mano[tp]
    normales = sastre.normales(co, tv)
    pos, normal, hecho, _ = piel.extiende(co.astype(np.float32), normales.astype(np.float32), tv[tri], uv[tl[tri]], N)
    fuera = np.sign(pos[..., 0])                                                # hacia fuera del cuerpo: en la mano izquierda, +x
    de_mano = {s: tv[tri & (np.sign(co[tv][..., 0].mean(1)) == s)] for s in (1, -1)}          # los triangulos de cada mano: la izquierda (+x) y la derecha
    # de lado: donde tiene la hoja la mano (la derecha, la que se ve)
    visible = R.silueta('lado', [(co, de_mano[-1])]) & ~R.silueta('lado', [manga_derecha])
    (dx, dy), U_l, mano_hoja = de_lado(R, piel_de_hoja(R, 'lado'), visible)
    albedo, fiable, cara_a = {}, {}, {}                                         # por vista: el color sin la luz del motor, cuanto se fia de el, y cuanto le da la cara cada punto
    for v in hoja.vistas:
        cf0 = R.a_hoja(v, pos.reshape(-1, 3)).reshape(N, N, 2).astype(np.float32)          # donde cae cada punto de la mano del modelo
        en_v = R.a_hoja(v, co)
        if v == 'lado':
            cf1 = cf0 + np.array([dx, dy], np.float32); cf = cf1 + muestrea(U_l, cf1 + 0.5)
            de_cara = normal[..., 0] * fuera                                    # el dorso mira hacia fuera
            fondo = -np.abs(pos[..., 0]); finas = {s: tapa_fina(en_v[de_mano[s]], -np.abs(co[:, 0])[de_mano[s]]) for s in (1, -1)}      # la izquierda, en espejo
            cerca = np.where(fuera > 0, finas[1](cf0), finas[-1](cf0)); se_ve = fondo < cerca + 0.0015
            img = R.imagen(v).astype(np.float32) / 255; es_piel = mano_hoja     # aqui la mano no esta en el borde de la figura: vale la hoja tal cual
        else:
            cf = cf0 + muestrea(hoja.campo[v], cf0 + 0.5)
            de_cara = -normal[..., 1] if v == 'frente' else normal[..., 1]
            fondo = hoja.fondo_de[v](pos.reshape(-1, 3)).reshape(N, N); z = hoja.fondo_de[v](co)
            finas = {s: tapa_fina(en_v[de_mano[s]], z[de_mano[s]]) for s in (1, -1)}
            cerca = np.where(fuera > 0, finas[1](cf0), finas[-1](cf0))
            se_ve = (fondo < cerca + 0.0015) & (fondo < muestrea(hoja.tapa[v], cf0 + 0.5) + 0.008)          # ni la tapa la propia mano ni el puno o el muslo
            img = hoja.color[v]; es_piel = piel_de_hoja(R, v)
        # la mano de la hoja con su dibujo de dentro (las unas, los pliegues), pero sin el perfil oscuro de cada dedo ni el cuero de al lado
        llena = ndimage.binary_fill_holes(cv2.morphologyEx(es_piel.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))) & ~perfiles(R.imagen(v))
        piel_alli = muestrea(cv2.erode(llena.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(np.float32), cf + 0.5) > 0.8
        de_cara = np.clip(de_cara, 0, 1)
        # la luz del motor se quita casi del todo a lo que da la cara a la vista; a lo que se ve de refilon, no: alli el motor pone poca luz, y sin ella el punto saldria casi blanco visto desde otro lado
        l = luz_del_motor(np.maximum(de_cara, DE_CARA), normal[..., 2], luz, claridad)
        albedo[v] = muestrea(img, cf + 0.5) / l[..., None]; cara_a[v] = de_cara
        fiable[v] = (piel.blando(DE_CARA - 0.15, DE_CARA + 0.05, de_cara) * se_ve * piel_alli * hecho).astype(np.float32)
    pesos = sum(fiable.values()); color = sum(albedo[v] * fiable[v][..., None] for v in hoja.vistas) / np.maximum(pesos, 1e-6)[..., None]
    fia = sin_islotes((np.clip(pesos / 0.6, 0, 1) * hecho).astype(np.float32), 400 * (N / 1024) ** 2)
    liso = 3.0 * N / 1024                                                       # y se retira con suavidad de sus bordes (no de los de la isla)
    fia = np.minimum(fia, np.clip(2 * cv2.GaussianBlur(fia, (0, 0), liso) / np.maximum(cv2.GaussianBlur(hecho.astype(np.float32), (0, 0), liso), 1e-3) - 0.6, 0, 1))
    # la piel de serie, al tono de lo pintado: el de cada vista, para lo que le da la cara (y la media para lo que no mira a ninguna: la palma)
    razones = {}
    for v in hoja.vistas:
        sirve = fiable[v] > 0.9
        if sirve.sum() > 200 * (N / 1024) ** 2: razones[v] = np.median(albedo[v][sirve] / np.maximum(tex[sirve], 1e-3), 0).astype(np.float32)
    media = np.mean(list(razones.values()), 0) if razones else np.ones(3, np.float32)
    razon = 0.05 * media[None, None] * np.ones((N, N, 1), np.float32); cuanto = np.full((N, N), 0.05, np.float32)
    for v in hoja.vistas:
        razon += (cara_a[v] ** 2)[..., None] * razones.get(v, media); cuanto += cara_a[v] ** 2
    razon /= cuanto[..., None]
    parte = float((fia[hecho] > 0.5).mean())
    print('manos: la hoja las ensena bien en el %.0f%% de su textura; la piel de serie se lleva a su tono (%s)' % (100 * parte, ', '.join('%s x %s' % (v, np.round(r, 2)) for v, r in razones.items())))
    llevada = np.clip(tex * np.where(hecho[..., None], razon, media), 0, 1)
    color = np.clip(color, SOMBRA[0] * llevada, SOMBRA[1] * llevada)
    mano, _ = ensancha(fia[..., None] * color + (1 - fia[..., None]) * llevada, hecho, 10)
    zona = cv2.dilate(hecho.astype(np.uint8), np.ones((21, 21), np.uint8)).astype(bool)
    tex[zona] = np.clip(np.where(cv2.dilate(hecho.astype(np.uint8), np.ones((19, 19), np.uint8)).astype(bool)[..., None], mano, llevada), 0, 1)[zona]
    razon = media
    # la muneca que queda bajo el puno (otra isla, pequena): al mismo tono
    isla = piel.islas(cuerpo); brazo = sum(traje.de_brazo(cuerpo)); capa = me.uv_layers.active.data
    mat_piel = me.polygons[caras['Left'][0]].material_index
    for i in np.unique(isla):
        cs = np.where(isla == i)[0]
        if es_mano[cs].any() or me.polygons[cs[0]].material_index != mat_piel: continue
        if np.mean([brazo[list(me.polygons[c].vertices)].mean() for c in cs]) < 0.5: continue
        q = np.array([capa[l].uv[:] for c in cs for l in me.polygons[c].loop_indices])
        x0, x1 = max(int(q[:, 0].min() * N) - 4, 0), int(np.ceil(q[:, 0].max() * N)) + 4; y0, y1 = max(int((1 - q[:, 1].max()) * N) - 4, 0), int(np.ceil((1 - q[:, 1].min()) * N)) + 4
        tex[y0:y1, x0:x1] = np.clip(tex[y0:y1, x0:x1] * razon, 0, 1)
    if ver:
        from PIL import Image
        Image.fromarray((np.dstack([fiable[v] for v in ('frente', 'lado', 'espalda')]) * 200 + hecho[..., None] * 55).astype('uint8')).save(ver)          # que vista pinta cada punto: rojo de frente, verde de lado, azul de espaldas
    return tex, parte
