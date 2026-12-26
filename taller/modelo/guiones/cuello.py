"""El cuello de la chaqueta, cosido aparte: un embudo abierto por delante, con la forma y las costuras de la hoja de
   cabeza, que es donde se ve en grande. Sus bordes estan medidos en las tres vistas de esa hoja (en centimetros del
   modelo, con el registro de melena.Cabeza): el de arriba, la costura de abajo y la abertura. La textura no se proyecta:
   cada punto del cuello busca su sitio en el dibujo entre esos mismos bordes, y asi las costuras caen en su sitio aunque
   las tres vistas no casen al milimetro."""
import math
import numpy as np
import melena
from trama import muestrea

ALTO = 0.62                     # la parte de la textura (de arriba abajo) que es la cara de fuera; lo demas, el canto y el forro
OVALO = 2.2
GRUESO = 0.0028
FORRO = np.array((0.085, 0.115, 0.165))
S5 = (0.0, 0.24, 0.48, 0.75, 1.0)               # a que altura (0 la costura, 1 el borde de arriba) van las medidas de abajo

# de frente: de x negativa (su derecha) a x positiva
F_IZ, F_DE = (-6.90, -5.95, -5.50, -5.30, -5.20), (6.10, 5.20, 4.90, 4.70, 4.60)
F_SUBE = ((0.12, 143.40), (0.22, 143.43), (0.46, 143.65), (0.60, 143.95), (0.74, 144.30), (0.86, 144.60), (0.95, 144.90), (1.0, 145.30))        # borde de arriba, segun lo lejos del centro
F_BAJA = ((0.05, 137.93), (0.29, 138.11), (0.49, 138.41), (0.67, 139.02), (0.82, 139.67), (0.94, 140.43), (1.0, 141.04))
A_IZ, A_DE = (-0.74, -0.78, -0.84, -0.95, -1.13), (0.00, 0.05, 0.18, 0.40, 0.74)     # la abertura
# de lado: de delante (y negativa) a detras
L_DE, L_AT = (-7.15, -6.85, -6.80, -6.85, -6.93), (3.72, 3.20, 2.90, 2.62, 2.43)
L_SUBE = ((-6.93, 143.29), (-6.3, 143.64), (-4.8, 144.30), (-3.2, 144.87), (-1.69, 145.40), (0, 145.76), (1.19, 145.86), (2.43, 145.70))
L_BAJA = ((-7.14, 138.20), (-5.4, 139.20), (-3.95, 140.00), (-2.5, 140.76), (-0.86, 141.37), (0.78, 141.72), (1.81, 141.74), (3.05, 141.54), (3.72, 141.13))
# de espaldas
E_IZ, E_DE = (-6.72, -6.02, -5.52, -5.40, -5.35), (5.30, 4.57, 4.10, 4.02, 3.98)
E_SUBE = ((0.0, 146.39), (0.33, 146.28), (0.66, 146.03), (0.92, 145.70), (1.0, 145.50)); E_BAJA = ((0.0, 142.00), (1.0, 142.00))

de = lambda tabla, x: np.interp(x, [p[0] for p in tabla], [p[1] for p in tabla])
en = lambda valores, s: np.interp(s, S5, valores)
suave = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))


def _potencia(c): return np.sign(c) * np.abs(c) ** (2 / OVALO)


def angulos(t, s):
    """El angulo (0 delante, creciendo hacia su izquierda, +x) de cada punto: t recorre el cuello de la solapa izquierda de
       la imagen (su derecha) a la otra, por detras."""
    a = (en(F_DE, s) - en(F_IZ, s)) / 2; xc = (en(F_DE, s) + en(F_IZ, s)) / 2
    q = lambda x: np.arcsin(np.sign(x) * np.clip(np.abs(x), 0, 1) ** (OVALO / 2))
    ini = -q((en(A_IZ, s) - xc) / a); fin = 2 * np.pi - q((en(A_DE, s) - xc) / a)       # medidos hacia su derecha
    return -(ini + (fin - ini) * t)


def sitio(t, s):
    """El punto del cuello (en metros), y (u, w): lo que cae a cada lado (de -1 a 1) y lo que mira hacia atras (de -1 a 1)."""
    th = angulos(t, s); u = _potencia(np.sin(th)); w = -_potencia(np.cos(th))
    x = (en(F_DE, s) + en(F_IZ, s)) / 2 + u * (en(F_DE, s) - en(F_IZ, s)) / 2
    y = (en(L_AT, s) + en(L_DE, s)) / 2 + w * (en(L_AT, s) - en(L_DE, s)) / 2
    yo = lambda k: (L_AT[k] + L_DE[k]) / 2 + w * (L_AT[k] - L_DE[k]) / 2
    f = suave(0.15, 0.75, -w)                                                      # delante manda lo que dice la vista de frente
    sube = f * de(F_SUBE, np.abs(u)) + (1 - f) * de(L_SUBE, yo(-1)); baja = f * de(F_BAJA, np.abs(u)) + (1 - f) * de(L_BAJA, yo(0))
    return np.stack([x, y, baja + s * (sube - baja)], -1) / 100, u, w


def construye(esq, material, vueltas=96, altos=12, dentro=6):
    """La malla del cuello, con su despliegue y colgada del esqueleto. Queda en la postura en que este el modelo."""
    import bpy
    t = np.linspace(0, 1, vueltas + 1); filas, vs = [], []
    # por debajo de la costura sigue un poco, metida bajo la chaqueta: que no quede rendija
    p0 = sitio(t, np.zeros_like(t))[0]; p1 = sitio(t, np.full_like(t, 0.12))[0]
    centro = np.stack([np.full_like(t, p0[:, 0].mean()), np.full_like(t, p0[:, 1].mean()), p0[:, 2]], -1); hacia = centro - p0; hacia /= np.linalg.norm(hacia, axis=1, keepdims=True)
    filas.append(p0 + hacia * 0.003 + np.array([0, 0, -0.008])); vs.append(0.9995)
    for s in np.linspace(0, 1, altos + 1): filas.append(sitio(t, np.full_like(t, s))[0]); vs.append(1 - ALTO * s)
    arriba = filas[-1]; c = np.stack([np.full_like(t, arriba[:, 0].mean()), np.full_like(t, arriba[:, 1].mean()), arriba[:, 2]], -1)
    h = c - arriba; h /= np.linalg.norm(h, axis=1, keepdims=True)
    filas.append(arriba + h * GRUESO * 0.5 + np.array([0, 0, 0.0009])); vs.append(0.34)
    for k in range(dentro + 1):                                                    # el forro, por dentro
        s = 1 - 0.8 * k / dentro; filas.append(sitio(t, np.full_like(t, s))[0] + h * GRUESO); vs.append(0.30 - 0.28 * k / dentro)
    v = np.concatenate(filas); nf, nt = len(filas), len(t); idx = np.arange(nf * nt).reshape(nf, nt)
    caras = [(idx[i, j], idx[i, j + 1], idx[i + 1, j + 1], idx[i + 1, j]) for i in range(nf - 1) for j in range(nt - 1)]
    uv = {int(idx[i, j]): (float(0.002 + 0.996 * t[j]), float(vs[i])) for i in range(nf) for j in range(nt)}
    for j in (0, nt - 1):                                                          # el canto de cada solapa
        for i in range(altos):
            k = 1 + i; s = i / altos; q = [m for m in range(dentro + 1) if 1 - 0.8 * m / dentro >= s]
            a = idx[altos + 3 + min(range(dentro + 1), key=lambda m: abs(1 - 0.8 * m / dentro - s)), j]; b = idx[altos + 3 + min(range(dentro + 1), key=lambda m: abs(1 - 0.8 * m / dentro - (i + 1) / altos)), j]
            caras.append((idx[k, j], idx[k + 1, j], b, a) if a != b else (idx[k, j], idx[k + 1, j], a))
    # hacia fuera
    n0 = np.cross(v[caras[0][1]] - v[caras[0][0]], v[caras[0][3]] - v[caras[0][0]])
    if (n0 * (v[caras[0][0]] - centro[0])).sum() < 0: caras = [q[::-1] for q in caras]
    me = bpy.data.meshes.new('cuello'); me.from_pydata([tuple(p) for p in v], [], [tuple(int(x) for x in q) for q in caras]); me.update()
    capa = me.uv_layers.new(name='UVMap')
    for l in me.loops: capa.data[l.index].uv = uv[l.vertex_index]
    for p in me.polygons: p.use_smooth = True
    me.materials.append(material); ob = bpy.data.objects.new('cuello', me); bpy.context.scene.collection.objects.link(ob)
    pecho = ob.vertex_groups.new(name='mixamorig:Spine2'); nuca = ob.vertex_groups.new(name='mixamorig:Neck')
    for i in range(nf):
        q = 0.22 * float(np.clip((i - 1) / altos, 0, 1)) if i <= altos + 1 else 0.22 * (1 - 0.8 * max(0, i - altos - 2) / dentro)
        for j in idx[i]: pecho.add([int(j)], 1 - q, 'REPLACE'); nuca.add([int(j)], q, 'REPLACE') if q > 0 else None
    ob.parent = esq; mod = ob.modifiers.new('Armature', 'ARMATURE'); mod.object = esq
    return ob


def pinta(C, tono=1.0, ancho=2048, alto=384):
    """La textura del cuello, de la hoja de cabeza: cada vista pinta lo que le da la cara."""
    T, V = np.meshgrid((np.arange(ancho) + 0.5) / ancho, 1 - (np.arange(alto) + 0.5) / alto)
    t = np.clip((T - 0.002) / 0.996, 0, 1); s = np.clip((1 - V) / ALTO, 0, 1); _, u, w = sitio(t.ravel(), s.ravel()); u = u.reshape(s.shape); w = w.reshape(s.shape)
    def coge(v, h, sube, baja):
        """h: el lugar a lo ancho, en centimetros del modelo; sube y baja, los dos bordes en ese punto."""
        z = (baja + (0.012 + s * 0.968) * (sube - baja)) / 100
        xy = np.stack([C.col0[v] + {'frente': 1, 'lado': -1, 'espalda': -1}[v] * h / 100 * C.ppm[v], C.fila0[v] - z * C.ppm[v]], -1) + 0.5
        return muestrea(C.img[v].astype(np.float32) / 255, xy.astype(np.float32))
    entre = lambda a, b, q: en(a, s) + (en(b, s) - en(a, s)) * q
    au = np.abs(u); uf = np.clip(u, -0.97, 0.97); wl = np.clip(w, -0.985, 0.985)
    frente = coge('frente', entre(F_IZ, F_DE, (uf + 1) / 2), de(F_SUBE, au), de(F_BAJA, au))
    yl = lambda k: (L_AT[k] + L_DE[k]) / 2 + wl * (L_AT[k] - L_DE[k]) / 2
    lado = coge('lado', entre(L_DE, L_AT, (wl + 1) / 2), de(L_SUBE, yl(-1)), de(L_BAJA, yl(0)))
    detras = coge('espalda', entre(E_IZ, E_DE, (uf + 1) / 2), de(E_SUBE, au), de(E_BAJA, au))
    g = np.degrees(np.arctan2(np.abs(u), -w))                                      # 0 delante, 90 al lado, 180 detras
    wf = 1 - suave(44, 60, g); we = suave(122, 138, g); wl_ = np.clip(1 - wf - we, 0, 1)
    fuera = wf[..., None] * frente + we[..., None] * detras + wl_[..., None] * lado
    fuera = np.clip(fuera * tono, 0, 1)
    canto = suave(0.355, 0.33, V)[..., None]                                       # el canto toma el color del ribete; el forro, oscuro
    forro = FORRO * (0.55 + 0.75 * np.clip(V / 0.3, 0, 1))[..., None]
    sale = np.where(V[..., None] >= 1 - ALTO, fuera, fuera * (1 - canto) + forro * canto)
    return np.clip(sale, 0, 1).astype(np.float32)


def _costura(co):
    """De cada punto: el radio y la altura de la costura en su direccion, su radio y el centro."""
    t = np.linspace(0, 1, 721); anillo = sitio(t, np.zeros_like(t))[0]
    c = np.array([(anillo[:, 0].min() + anillo[:, 0].max()) / 2, (anillo[:, 1].max() + anillo[:, 1].min()) / 2])
    ang = np.arctan2(anillo[:, 0] - c[0], -(anillo[:, 1] - c[1])); orden = np.argsort(ang); anillo = anillo[orden]
    a = np.arctan2(co[:, 0] - c[0], -(co[:, 1] - c[1])); X = np.stack([np.interp(a, ang[orden], anillo[:, k], period=2 * np.pi) for k in range(3)], -1)
    return X, np.hypot(X[:, 0] - c[0], X[:, 1] - c[1]), np.hypot(co[:, 0] - c[0], co[:, 1] - c[1])


def cose(P, esq, banda=0.045, vueltas=60):
    """Corta la chaqueta (sastre.Prenda, ya guardada) por la costura del cuello, cose alli su borde y alisa lo de alrededor,
       que venia subiendo hacia el cuello de antes. Cambia la malla: hay que volver a hacer la Prenda."""
    import bmesh, posa
    from mathutils import Vector
    ob = P.obj; bm = bmesh.new(); bm.from_mesh(ob.data); bm.verts.ensure_lookup_table()
    for v, c in zip(bm.verts, P.co): v.co = Vector(c)
    lee = lambda: np.array([v.co[:] for v in bm.verts])
    for _ in range(2):                                     # mas malla donde se corta
        co = lee(); X, r0, r = _costura(co); cerca = (np.linalg.norm(co - X, axis=1) < 0.03); bm.verts.index_update()
        bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if all(cerca[v.index] for v in e.verts)], cuts=1, use_grid_fill=True)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bm.verts.index_update(); co = lee(); X, r0, r = _costura(co); antes = {v for v in bm.verts if v.is_boundary and v.co.z < 1.3}
    sobra = ((co[:, 2] - X[:, 2]) - (r - r0) > -0.0005) & (r < r0 + 0.05) & (co[:, 2] > 1.36)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if sobra[v.index]], context='VERTS')
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    bm.verts.index_update(); co = lee(); X, r0, r = _costura(co); borde = np.array([v.is_boundary and v not in antes and v.co.z > 1.3 for v in bm.verts])
    lejos = np.linalg.norm(co - X, axis=1); print('cuello: el borde de la chaqueta (%d puntos) se cose a la costura; estaba a %.1f mm de media y %.1f como mucho' % (borde.sum(), 1000 * lejos[borde].mean(), 1000 * lejos[borde].max()))
    co[borde] = X[borde]; w = 1 - suave(0.4 * banda, banda, lejos); w[borde] = 0; w[co[:, 2] < 1.30] = 0
    ar = np.array([[e.verts[0].index, e.verts[1].index] for e in bm.edges]); g = np.bincount(ar.ravel(), minlength=len(co))[:, None]
    for _ in range(vueltas):
        m = np.zeros_like(co); np.add.at(m, ar[:, 0], co[ar[:, 1]]); np.add.at(m, ar[:, 1], co[ar[:, 0]]); co += (0.6 * w)[:, None] * (m / g - co)
    for f in bm.faces: f.smooth = True
    bm.to_mesh(ob.data); bm.free()
    # junto a la costura, la chaqueta se mueve con el pecho, como el cuello: que no se separen al girar la cabeza
    q = 1 - suave(0.0, 0.05, lejos); pecho = ob.vertex_groups['mixamorig:Spine2']; huesos = [x for x in ob.vertex_groups if x.name.startswith('mixamorig:')]; de = {x.index: x for x in huesos}
    for v in ob.data.vertices:
        if q[v.index] <= 0: continue
        pes = {x.group: x.weight for x in v.groups if x.group in de}; total = sum(pes.values()) or 1.0
        for k, val in pes.items(): de[k].add([v.index], val * (1 - q[v.index]), 'REPLACE')
        pecho.add([v.index], pes.get(pecho.index, 0.0) * (1 - q[v.index]) + total * q[v.index], 'REPLACE')
    M = posa.matrices(esq, ob).astype(np.float64); reposo = np.einsum('nij,nj->ni', np.linalg.inv(M[:, :, :3]), co - M[:, :, 3])
    for v, p in zip(ob.data.vertices, reposo): v.co = p
    ob.data.update()


def alinea(hoja, C, v, paso=0.0006):
    """Los dos dibujos no ponen las costuras en el mismo milimetro. Devuelve una funcion que dice, para unos puntos del
       modelo, cuantos pixeles hay que correrse en la hoja de cabeza para que sus costuras caigan donde la de cuerpo entero."""
    import cv2
    h = np.arange(-0.15, 0.15, paso); z = np.arange(1.47, 1.29, -paso); H, Z = np.meshgrid(h, z); forma = H.shape
    p = np.stack([H.ravel(), np.full(H.size, -0.06), Z.ravel()], -1) if v == 'frente' else np.stack([H.ravel(), np.full(H.size, 0.04), Z.ravel()], -1) if v == 'espalda' else np.stack([np.full(H.size, -0.08), H.ravel(), Z.ravel()], -1)
    a = hoja.R.a_hoja(v, p).astype(np.float32); a = a + muestrea(hoja.campo[v], a + 0.5); A = muestrea(hoja.color[v], a + 0.5).reshape(*forma, 3)
    q = C.a_hoja(v, p).astype(np.float32); ropa = C.clases[v].argmax(-1) == 4 if C.clases[v].ndim == 3 else C.clases[v] == 4
    B = muestrea(C.img[v].astype(np.float32) / 255, q + 0.5).reshape(*forma, 3); m = muestrea(ropa.astype(np.float32), q + 0.5).reshape(forma)
    m = m * ((q[:, 0] > 2) & (q[:, 1] > 2) & (q[:, 0] < ropa.shape[1] - 3) & (q[:, 1] < ropa.shape[0] - 3)).reshape(forma); m = (cv2.erode((m > 0.9).astype(np.uint8), np.ones((5, 5), np.uint8))).astype(np.float32)
    def fino(X):                                                                  # solo las lineas: lo que cambia en menos de 6 mm
        g = X.mean(-1) if X.ndim == 3 else X; s = 0.006 / paso; bajo = cv2.GaussianBlur(g * m, (0, 0), s) / np.maximum(cv2.GaussianBlur(m, (0, 0), s), 1e-3); d = (g - bajo) * m
        d = cv2.GaussianBlur(d, (0, 0), 1.5); return np.clip(128 + 45 * d / max(1e-4, d[m > 0].std()), 0, 255).astype(np.uint8)
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM); dis.setUseSpatialPropagation(True); F = dis.calc(fino(A), fino(B), None)
    s = 0.005 / paso; F = np.dstack([cv2.GaussianBlur(F[..., k] * m, (0, 0), s) / np.maximum(cv2.GaussianBlur(m, (0, 0), s), 1e-2) for k in (0, 1)]); F = np.clip(F, -0.010 / paso, 0.010 / paso)
    print('  %s: las costuras de la hoja de cabeza se corren %.1f mm de media' % (v, 1000 * paso * float(np.linalg.norm(F, axis=-1)[m > 0].mean())))
    F = F * paso * C.ppm[v] * (1 if v == 'frente' else 1)
    def corre(pts):
        eje = pts[:, 0] if v != 'lado' else pts[:, 1]; u = np.stack([(eje - h[0]) / paso, (z[0] - pts[:, 2]) / paso], -1).astype(np.float32)
        d = muestrea(F.astype(np.float32), u + 0.5); d[:, 0] *= {'frente': 1, 'lado': -1, 'espalda': -1}[v]
        X = _costura(pts)[0]; return d * suave(0.004, 0.022, np.linalg.norm(pts - X, axis=1))[:, None]
    return corre


def repasa(tex, hoja, C, P, tuv, liso=0.02):
    """La parte alta de la chaqueta, con la hoja de cabeza, donde el cuero y las costuras se ven en grande: su detalle, con
       el tono de la hoja de cuerpo entero (que es la que manda). Devuelve la textura y el tono (cuanto hay que multiplicar
       lo que se coja de la hoja de cabeza)."""
    import cv2, piel, proyecta, sastre
    N = tex.shape[0]; pos, normal, hecho, _ = piel.extiende(P.co.astype(np.float32), sastre.normales(P.co, P.tv).astype(np.float32), P.tv, tuv, N)
    ojo = hecho & (pos[..., 2] > 1.30); p = pos[ojo]; n = normal[ojo]; suma = np.zeros((len(p), 3)); pesos = np.zeros(len(p))
    for v, cara in (('frente', -n[:, 1]), ('espalda', n[:, 1]), ('lado', np.abs(n[:, 0]) * 0.9)):
        ropa = (C.clases[v].argmax(-1) == 4).astype(np.uint8) if C.clases[v].ndim == 3 else (C.clases[v] == 4).astype(np.uint8)
        ropa = cv2.morphologyEx(ropa, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)); ropa[proyecta.no_es_tela(C.img[v], C.m[v].astype(bool), 40)] = 0; d = cv2.distanceTransform(ropa, cv2.DIST_L2, 5)
        d[-6:] = 0; xy = (C.a_hoja(v, p) + alinea(hoja, C, v)(p)).astype(np.float32) + 0.5
        w = np.clip(cara, 0, 1) ** 2 * suave(8, 55, muestrea(d.astype(np.float32), xy)); dentro = (xy[:, 0] > 2) & (xy[:, 1] > 2) & (xy[:, 0] < d.shape[1] - 2) & (xy[:, 1] < d.shape[0] - 2)
        w = w * dentro * (1 - suave(0.018, 0.034, np.linalg.norm(p - _costura(p)[0], axis=1)))          # solo junto al cuello: las costuras del hombro, enteras, de la hoja de cuerpo
        suma += muestrea(C.img[v].astype(np.float32) / 255, xy) * w[:, None]; pesos += w
    A = np.zeros((N, N), np.float32); A[ojo] = suave(0.01, 0.14, pesos); G = np.zeros((N, N, 3), np.float32); G[ojo] = suma / np.maximum(pesos, 1e-6)[:, None]
    # el tono: lo borroso, de la hoja de cuerpo entero; lo fino, de la de cabeza
    t = P.co[P.tv]; area = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum() / 2
    e1, e2 = tuv[:, 1] - tuv[:, 0], tuv[:, 2] - tuv[:, 0]; ppm = N * np.sqrt(np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]).sum() / 2 / area); sg = liso * ppm
    bor = lambda x: cv2.GaussianBlur(x, (0, 0), sg)
    M = (A > 0.5).astype(np.float32); peso = np.maximum(bor(M), 1e-3); razon = np.stack([(bor(tex[..., k] * M) / peso) / np.maximum(bor(G[..., k] * M) / peso, 0.02) for k in range(3)], -1)
    razon = np.clip(razon, 0.6, 1.7); tono = tex[M > 0].mean(0) / np.maximum(G[M > 0].mean(0), 0.02) if M.any() else np.ones(3)
    print('chaqueta: la parte alta (%.0f%% de la textura), repasada con la hoja de cabeza; su tono, por %s' % (100 * M.sum() / max(1, hecho.sum()), np.round(tono, 2)))
    sale = tex * (1 - A[..., None]) + np.clip(G * razon, 0, 1) * A[..., None]
    from trama import ensancha
    return np.clip(ensancha(sale.astype(np.float32), hecho, 12)[0], 0, 1), tono
