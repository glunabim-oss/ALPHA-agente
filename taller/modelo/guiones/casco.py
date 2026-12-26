"""La forma de la melena: una sola lamina lisa y continua alrededor de la cabeza, que nace pegada a la piel en el
   borde de la cara y va cogiendo cuerpo hasta el ovalo que marcan las siluetas de la hoja de cabeza.
   Tallarla quitando lo que cada vista no admite (talla.talla) daba una capucha con escalones: clavada de frente, de
   perfil y de nuca, y rota en cuanto se giraba la cabeza, porque los tres dibujos no casan entre si. Aqui las siluetas
   solo dicen hasta donde llega el volumen; por donde se corta el pelo lo dice, vista por vista, la textura.
   Todo se mide desde un punto del centro de la cabeza: de cada direccion, a que distancia queda el pelo."""
import math
import numpy as np, cv2
import scipy.sparse as sp
import melena

OVALO = 2.45                    # 2: elipse; mas: mas cuadrado
SEPARA = 0.0018                 # lo que el nacimiento del pelo se separa de la piel
CUERPO = 0.0040                 # lo menos que levanta el pelo de la piel, ya lejos del borde
CUELGA = 0.024                  # donde no hay piel cerca detras (los mechones que cuelgan), el borde se mete hacia dentro esto
CARA_T, CANTO_T = 0.026, 0.006  # en cuantos metros coge todo su cuerpo: desde el borde de la cara; desde la oreja y las puntas
HOLGURA = 0.0008                # lo que la melena se pasa de las siluetas: el contorno justo, mechon a mechon, lo recorta la textura
PASA = 0.0035                   # lo que la malla se pasa del borde del pelo (la textura la recorta)

# El borde de dentro del mechon que le cae por la mejilla derecha, calcado de la hoja de cabeza de frente (columna y fila,
# en partes del ancho y del alto de la figura recortada). Lo oscuro que hay entre ese borde y la mandibula es melena de
# detras, que se ve por el hueco: no es del mechon.
MECHON = ((0.258, 0.456), (0.243, 0.500), (0.240, 0.526), (0.243, 0.570), (0.253, 0.605), (0.270, 0.649), (0.292, 0.692), (0.297, 0.720))


def de_atras(C):
    """Lo que en la hoja de frente es pelo pero esta detras de la mandibula: entre el mechon de la mejilla y la cara."""
    alto, ancho = C.m['frente'].shape; m = np.zeros((alto, ancho), np.uint8)
    borde = [(int(a * ancho), int(b * alto)) for a, b in MECHON]
    cv2.fillPoly(m, [np.array(borde + [(ancho // 2, borde[-1][1]), (ancho // 2, borde[0][1])], np.int32)], 1)
    return m.astype(bool)


def patilla(V, y, z):
    """El pelo que le cae por delante de la oreja izquierda (ese lado no esta dibujado de perfil): se va estrechando hasta
       acabar en punta a la altura del lobulo. Devuelve lo que cada punto queda por dentro de el (en metros; negativo,
       fuera) y si el punto esta a la altura en que hay patilla."""
    baja = np.clip((V.z_oreja - 0.006 - z) / 0.042, 0, 1)
    hasta = V.y_oreja - 0.064 * (1 - baja) ** 1.15 + 0.0022 * np.sin(z * 900 + 2.0 * np.sin(z * 310)) * baja
    return np.where(baja < 1, y - hasta, -0.01), baja > 0


def recoge_mechon(V, p, arboles, A):
    """La punta del mechon de la mejilla, algo mas atras: la hoja de frente dice por donde baja, pero no a que fondo, y
       siguiendo el ovalo de la melena se le mete hacia la barbilla. De frente no cambia nada."""
    from mathutils import Vector
    k = np.clip((1.535 - p[:, 2]) / 0.05, 0, 1) * np.clip((-0.02 - p[:, 0]) / 0.01, 0, 1) * (p[:, 1] < V.y_oreja); tope = np.interp(p[:, 2], [1.43, 1.50, 1.535], [-0.040, -0.043, -0.060])
    y = np.maximum(p[:, 1], tope); nuevo = p.copy(); nuevo[:, 1] += (y - p[:, 1]) * k
    for i in np.where(np.abs(nuevo[:, 1] - p[:, 1]) > 1e-5)[0]:                    # sin meterse en la piel ni en el cuello de la chaqueta
        for a in arboles:
            g = a.ray_cast(Vector((nuevo[i, 0], p[i, 1] - 0.001, p[i, 2])), Vector((0, 1, 0)), float(nuevo[i, 1] - p[i, 1]) + 0.003)
            if g[0] is not None: nuevo[i, 1] = min(nuevo[i, 1], max(p[i, 1], g[0].y - 0.002))
    corre = nuevo[:, 1] - p[:, 1]; nuevo[:, 1] = p[:, 1] + np.minimum(corre, lisa(corre, A, 12))           # sin picos entre un punto que topa y su vecino
    return nuevo


def esfera(partes=7):
    import bmesh
    b = bmesh.new(); bmesh.ops.create_icosphere(b, subdivisions=partes, radius=1.0); b.verts.ensure_lookup_table()
    v = np.array([q.co[:] for q in b.verts], np.float64); t = np.array([[q.index for q in f.verts] for f in b.faces], np.int64); b.free()
    return v / np.linalg.norm(v, axis=1, keepdims=True), t


def vecindad(n, t):
    i = np.concatenate([t[:, 0], t[:, 1], t[:, 2], t[:, 1], t[:, 2], t[:, 0]]); j = np.concatenate([t[:, 1], t[:, 2], t[:, 0], t[:, 0], t[:, 1], t[:, 2]])
    A = sp.csr_matrix((np.ones(len(i)), (i, j)), shape=(n, n)); A.data[:] = 1
    return sp.diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A


def lisa(r, A, vueltas):
    for _ in range(vueltas): r = 0.5 * r + 0.5 * (A @ r)
    return r


def normales(v, t):
    f = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]); n = np.zeros_like(v)
    for k in range(3): np.add.at(n, t[:, k], f)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def ovalo(V):
    """De cada altura, hasta donde llega la melena: por sus lados (de frente y de espaldas) y por detras (de lado). Por
       delante llega hasta la frente. Donde una silueta falta (por debajo de las puntas), lo de la altura mas cercana."""
    C = V.C; zs = np.arange(1.36, 1.72, 0.001); fila = lambda v, z: int(round(float(C.a_hoja(v, np.array([[0.0, 0.0, z]]))[0, 1])))
    xi, xd, yf, yb = (np.full(len(zs), np.nan) for _ in range(4))
    for k, z in enumerate(zs):
        for v, s in (('frente', 1), ('espalda', -1)):
            f = fila(v, z)
            if not 0 <= f < V.talla[v].shape[0]: continue
            c = np.where(V.talla[v][f])[0]
            if len(c) < 4: continue
            a, b = sorted((s * (c.min() - C.col0[v]) / C.ppm[v], s * (c.max() - C.col0[v]) / C.ppm[v]))
            arriba = z > V.z_ojos + 0.06
            if a < (0 if arriba else -0.05): xi[k] = a if np.isnan(xi[k]) else (xi[k] if v == 'espalda' else a)
            if b > (0 if arriba else 0.05): xd[k] = b if np.isnan(xd[k]) else (xd[k] if v == 'espalda' else b)
        f = fila('lado', z)
        if 0 <= f < V.talla['lado'].shape[0]:
            c = np.where(V.talla['lado'][f])[0]; m = np.where(C.m['lado'][f])[0]
            if len(c) > 4: yb[k] = -(c.min() - C.col0['lado']) / C.ppm['lado']
            if len(c) > 4 and len(m): yf[k] = -(m.max() - C.col0['lado']) / C.ppm['lado']
    todas = np.isfinite(xi) & np.isfinite(xd) & np.isfinite(yb) & np.isfinite(yf); tope = zs[todas].max()
    def sigue(a, suave):
        q = np.isfinite(a) & todas; b = np.interp(zs, zs[q], a[q]); n = int(suave) | 1
        return cv2.GaussianBlur(cv2.medianBlur(b.astype(np.float32)[None], 5)[0][None], (0, 0), suave, borderType=cv2.BORDER_REPLICATE)[0].astype(np.float64)
    yb_, yf_ = sigue(yb, 3), sigue(yf, 8)
    # el perfil de la cara entra y sale (la nariz, la barbilla): por delante, la melena sigue la frente
    q = zs < V.z_ojos + 0.035; yf_[q] = yf_[np.argmax(~q)]
    return dict(z=zs, xi=sigue(xi, 3), xd=sigue(xd, 3), yb=yb_, yf=yf_, tope=tope)


def radio_del_ovalo(O, c0, d, y_ancha=None, z_ancha=0.0):
    """A que distancia de c0 sale del ovalo cada direccion. Por su izquierda, a la altura de la oreja y por debajo, el pelo
       que se ve de frente es el de detras de ella: alli lo mas ancho del ovalo no cae en su mitad sino en y_ancha."""
    rs = np.arange(0.02, 0.26, 0.0008); r = np.full(len(d), 0.02)
    for q in rs:
        p = c0 + d * q; de = lambda n: np.interp(p[:, 2], O['z'], O[n])
        yf, yb = de('yf'), de('yb'); cy = (yf + yb) / 2; b = np.maximum((yb - yf) / 2, 1e-4)
        if y_ancha is not None:
            k = np.clip((z_ancha - p[:, 2]) / 0.03, 0, 1) * (p[:, 0] > 0) * (p[:, 1] > cy); k = k * k * (3 - 2 * k)
            cy2 = np.maximum(cy, np.minimum(y_ancha, yb - 0.03)); b = np.where(p[:, 1] > cy, b + k * (yb - cy2 - b), b); cy = cy + k * (cy2 - cy)
        a = np.where(p[:, 0] < 0, np.maximum(-de('xi'), 1e-4), np.maximum(de('xd'), 1e-4))
        dentro = ((np.abs(p[:, 0]) / a) ** OVALO + (np.abs(p[:, 1] - cy) / b) ** OVALO < 1) & (p[:, 2] < O['tope'])
        r[dentro] = q
    return r


def casco(C, V, partes, orejas, caras=24000):
    import bpy, talla
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    V.z_ojos = melena.medidas()['z_ojos']; O = ovalo(V)
    k = np.argmin(np.abs(O['z'] - V.z_ojos - 0.02)); c0 = np.array([0.0, (O['yf'][k] + O['yb'][k]) / 2, V.z_ojos + 0.02])
    d, t = esfera(); A = vecindad(len(d), t); de_oreja = np.asarray(partes['cuerpo'][0], float)[orejas]
    print('pelo: la mitad del ovalo, en y=%.3f; la oreja, de y=%.3f a %.3f y de z=%.3f a %.3f; la nuca, en y=%.3f' % (c0[1], de_oreja[:, 1].min(), de_oreja[:, 1].max(), de_oreja[:, 2].min(), de_oreja[:, 2].max(), O['yb'][k]))
    fuera = lisa(radio_del_ovalo(O, c0, d, de_oreja[:, 1].max() + 0.004, de_oreja[:, 2].max() - 0.005), A, 26) + HOLGURA
    # la piel (sin las orejas) y la chaqueta, desde fuera hacia el centro
    co, tv = partes['cuerpo']; co = np.asarray(co, float); tv = np.asarray(tv); tv = tv[~orejas[tv].any(1)]
    arboles = [BVHTree.FromPolygons([Vector(p) for p in q], [tuple(int(x) for x in f) for f in g]) for q, g in ((co, tv), partes['chaqueta'])]
    piel = np.zeros(len(d))
    for i, q in enumerate(d):
        for a in arboles:
            g = a.ray_cast(Vector(c0 + q * 0.4), Vector(-q), 0.4)
            if g[0] is not None: piel[i] = max(piel[i], 0.4 - g[3])
    piel = np.where(piel > fuera + 0.008, 0, piel)          # los hombros y el cuello del traje no empujan las puntas hacia fuera
    piel = np.maximum(piel, lisa(piel, A, 4))
    n_o = normales(c0 + d * fuera[:, None], t)
    # lo que dice cada vista: lo lejos que queda, dentro del pelo, la piel que esa vista ensena; y el borde del pelo
    lejos, borde = {}, {}; V.atras = de_atras(C); V.y_oreja = y_oreja = float(co[orejas][:, 1].min()); V.z_oreja = float(co[orejas][:, 2].max())
    for v in talla.VISTAS:
        pelo = cv2.morphologyEx(V.pelo[v].astype(np.uint8), cv2.MORPH_CLOSE, talla.disco(0.002 * C.ppm[v])); m = C.m[v].astype(bool)
        if v == 'frente': pelo[V.atras & (pelo > 0)] = 0; m = m & ~(V.atras & V.pelo[v])
        lejos[v] = (cv2.distanceTransform((~(m & (pelo == 0))).astype(np.uint8), cv2.DIST_L2, 5) / C.ppm[v]).astype(np.float32)
        borde[v] = ((cv2.distanceTransform(pelo, cv2.DIST_L2, 5) - cv2.distanceTransform(1 - pelo, cv2.DIST_L2, 5)) / C.ppm[v]).astype(np.float32)
    mira = {'frente': np.maximum(-n_o[:, 1], 0), 'espalda': np.maximum(n_o[:, 1], 0), 'lado': np.abs(n_o[:, 0])}
    w = {v: mira[v] ** 3 + 1e-4 for v in mira}; suma = sum(w.values())
    base = np.minimum(np.maximum(piel + SEPARA, fuera - CUELGA), np.maximum(fuera, piel + SEPARA)); llena = np.maximum(fuera, piel + CUERPO)
    r = llena.copy()
    for vuelta in range(6):
        p = c0 + d * r[:, None]; cuanto = np.zeros(len(d)); s = np.full(len(d), -1.0)
        for v in talla.VISTAS:
            xy = V.a_hoja(v, p) + 0.5; q = talla.muestra(lejos[v], xy); e = talla.muestra(borde[v], xy)
            # junto a la cara, el pelo nace pegado a la piel y coge cuerpo poco a poco; en la oreja, la nuca y las puntas
            # apenas se redondea el canto (pasa por fuera de la oreja, y cuelga)
            cara = 1.0 if v == 'frente' else np.clip((y_oreja - 0.004 - p[:, 1]) / 0.022, 0, 1) if v == 'lado' else 0.0
            cara = cara * np.clip((p[:, 2] - V.z_ojos + 0.075) / 0.03, 0, 1)
            T = CANTO_T + (CARA_T - CANTO_T) * cara; mete = 0.12 + 0.88 * cara
            cuanto += w[v] / suma * (1 - mete * (1 - np.sin(np.pi / 2 * np.clip(q / T, 0, 1)) ** 0.85))
            # donde hay melena: donde la tiene algun dibujo que mire a ese sitio. Su lado izquierdo no esta dibujado: por
            # detras de la oreja vale el derecho en espejo; por delante, solo lo que ensena el dibujo de frente
            sirve = mira[v] > 0.3; a_su_izquierda = (p[:, 0] > 0) & (p[:, 1] < y_oreja + 0.002)
            if v == 'lado': sirve = sirve & ~a_su_izquierda
            if v == 'frente': sirve = sirve | ((p[:, 0] < -0.02) & (p[:, 1] < y_oreja) & (p[:, 2] < V.z_ojos + 0.01))        # el mechon de la mejilla, entero como lo ensena el de frente: el de perfil deja huecos en medio
            if v == 'frente': sirve = (sirve | (a_su_izquierda & (n_o[:, 1] < 0.3))) & ~(a_su_izquierda & (p[:, 2] < V.z_oreja - 0.040))       # por debajo de la oreja, el pelo que ensena es el de detras
            s = np.maximum(s, np.where(sirve, e, -1.0))
        dentro, hay = patilla(V, p[:, 1], p[:, 2]); s = np.where((p[:, 0] > 0.03) & (p[:, 1] < y_oreja + 0.002) & hay & (dentro > -PASA), np.maximum(s, dentro), s)
        nuevo = base + (llena - base) * np.clip(cuanto, 0, 1)
        r = np.maximum(lisa(0.35 * r + 0.65 * nuevo if vuelta else nuevo, A, 10), piel + SEPARA)
    p = recoge_mechon(V, c0 + d * r[:, None], arboles, A)
    s = np.where(n_o[:, 2] > 0.6, 1.0, s)          # la coronilla, entera: ningun dibujo la mira de cara
    vale = s > -PASA; tt = t[vale[t].all(1)]
    v, tt = talla.solo_usados(p, tt); v, tt = talla.trozos_grandes(v, tt, 200)
    print('pelo: la melena, una lamina de %d triangulos; sube hasta %.1f mm sobre los ojos y se separa de la piel %.1f mm de media'
          % (len(tt), 1000 * (v[:, 2].max() - V.z_ojos), 1000 * float((r - np.maximum(piel, 0.03))[vale & (piel > 0.05)].mean())), flush=True)
    return talla.aligera(v, tt, caras)


def sin_huecos(v, t, hasta=16):
    """Tapa los agujeros pequenos de la malla (los que rodean `hasta` aristas o menos): por ellos se veia el fondo."""
    lados = np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]); _, cual, veces = np.unique(np.sort(lados, 1), axis=0, return_inverse=True, return_counts=True)
    sigue = {}
    for a, b in lados[veces[cual.ravel()] == 1]: sigue.setdefault(int(b), []).append(int(a))          # al reves: asi la tapa mira hacia el mismo lado que lo de al lado
    nuevas = []; vistos = set()
    for a0 in list(sigue):
        if a0 in vistos: continue
        vuelta = [a0]; vistos.add(a0)
        while len(vuelta) <= hasta and len(sigue.get(vuelta[-1], [])) == 1 and sigue[vuelta[-1]][0] not in vistos: vuelta.append(sigue[vuelta[-1]][0]); vistos.add(vuelta[-1])
        if 3 <= len(vuelta) <= hasta and sigue.get(vuelta[-1]) == [a0]: nuevas += [(vuelta[0], vuelta[i], vuelta[i + 1]) for i in range(1, len(vuelta) - 1)]
    print('pelo: %d triangulos para tapar los agujeros pequenos de la malla' % len(nuevas), flush=True)
    return np.concatenate([t, np.array(nuevas, dtype=t.dtype)]) if nuevas else t


def forro(V, partes, orejas, v, t):
    """La melena es una sola lamina, y por el hueco de su oreja derecha se ve a traves de ella: al girar un poco la cabeza,
       entre la sien y el mechon asoma el fondo. Una tira cose el canto de delante de ese hueco a la piel. Devuelve la
       malla con la tira y, de cada vertice, si es de ella."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    co, tv = partes['cuerpo']; co = np.asarray(co, float); tv = np.asarray(tv); tv = tv[~orejas[tv].any(1)]
    arbol = BVHTree.FromPolygons([Vector(p) for p in co], [tuple(int(x) for x in f) for f in tv])
    lados = np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]); _, cual, veces = np.unique(np.sort(lados, 1), axis=0, return_inverse=True, return_counts=True)
    canto = lados[veces[cual.ravel()] == 1]; m = v[canto].mean(1); de_dentro = np.asarray([np.cross(v[b] - v[a], [0, 0, 1.0]) for a, b in canto])
    arriba, abajo = V.z_oreja + 0.026, V.z_oreja - 0.044
    # el canto de delante del hueco: por delante de la oreja, y con la melena hacia delante (el hueco le queda detras)
    tri = {tuple(sorted(e)): f for f in t for e in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0]))}
    hacia = np.array([v[tri[tuple(sorted(e))]].mean(0)[1] for e in canto]) - m[:, 1]
    son = canto[(m[:, 0] < -0.03) & (m[:, 1] > V.y_oreja - 0.035) & (m[:, 1] < V.y_oreja + 0.030) & (m[:, 2] < arriba) & (m[:, 2] > abajo) & (hacia < 0)]
    if not len(son): print('pelo: sin forro, no hay canto que coser'); return v, t, np.zeros(len(v), bool)
    usados, inv = np.unique(son, return_inverse=True); inv = inv.reshape(-1, 2); base = v[usados] + [0, -0.006, 0]          # un poco por delante del canto, debajo de la melena: de perfil no asoma
    piel_ = np.array([(lambda g: np.array(g[0]) - 0.0008 * np.array(g[1]))(arbol.find_nearest(Vector(p))) for p in base])
    base = base + (piel_ - base) * (0.0025 / np.maximum(np.linalg.norm(piel_ - base, axis=1, keepdims=True), 0.004))
    n, m_ = len(v), len(usados); capas = [base, (base + piel_) / 2, piel_]; nuevos = np.concatenate(capas); caras = []
    for a, b in inv:
        for c in (0, 1): i, j = n + c * m_, n + (c + 1) * m_; caras += [(i + b, i + a, j + a), (i + b, j + a, j + b)]
    print('pelo: el forro, %d triangulos; cose %d puntos del canto, de z=%.3f a %.3f, separados de la piel %.1f mm de media' % (len(caras), m_, base[:, 2].min(), base[:, 2].max(), 1000 * np.linalg.norm(piel_ - base, axis=1).mean()), flush=True)
    return np.concatenate([v, nuevos]), np.concatenate([t, np.array(caras, dtype=t.dtype)]), np.r_[np.zeros(n, bool), np.ones(len(nuevos), bool)]
