"""Las botas: botines de tacon ancho, sacados del perfil que ensena la hoja de diseno de lado.
   Cada bota es un tubo en abanico: de la cana (cortes casi horizontales) va girando hasta la punta (cortes de arriba
   abajo), y cada corte es un ovalo entre el empeine y la suela. El tacon y el arco salen solos del perfil."""
import math
import bpy, bmesh, numpy as np, cv2

# El empeine de la bota de delante, leido de la hoja: (distancia desde el talon, altura sobre el suelo), en metros.
# Hace falta porque en la hoja, por encima del empeine, asoma la otra bota.
EMPEINE = [(0.109, 0.1385), (0.121, 0.1085), (0.142, 0.0885), (0.169, 0.0685), (0.202, 0.0485), (0.227, 0.0385), (0.2345, 0.0235)]
ALTO = 0.158              # hasta donde sube la cana (acaba bajo el pantalon)
ANCHO_PLANTA = [(0.0, 0.056), (0.03, 0.058), (0.07, 0.062), (0.10, 0.066), (0.13, 0.073), (0.165, 0.078), (0.20, 0.074), (0.222, 0.058), (0.24, 0.034)]
CORTES, PUNTOS = 30, 20

def perfil(R, K=4):
    """La silueta de lado de la bota en una rejilla fina: B[altura, hacia la punta]; cuantos metros es un pixel; y la
       columna de la hoja donde esta el talon."""
    m = R.mascara('lado'); ppm = R.ppm['lado']; suelo = R.med['lado']['suelo']
    filas = int(round(ALTO * ppm)) + 3
    trozo = m[suelo - filas:suelo]
    cols = np.where(trozo[-int(0.03 * ppm):].any(0))[0]
    c0 = int(cols[0]); ancho = int(round(0.27 * ppm))
    B = trozo[::-1, c0:c0 + ancho].astype(np.float32)             # fila 0: el suelo; columna 0: el talon
    B = cv2.resize(B, None, fx=K, fy=K, interpolation=cv2.INTER_LINEAR) > 0.5
    paso = 1.0 / (ppm * K)
    s = (np.arange(B.shape[1]) + 0.5) * paso; h = (np.arange(B.shape[0]) + 0.5) * paso
    es, eh = zip(*EMPEINE)
    tope = np.interp(s, es, eh, left=1.0, right=0.0)
    B &= h[:, None] <= tope[None, :]
    B &= h[:, None] <= ALTO
    n, marcas, datos, _ = cv2.connectedComponentsWithStats(B.astype(np.uint8), 4)          # solo la bota: fuera motas sueltas
    if n > 2: B = marcas == (1 + int(np.argmax(datos[1:, cv2.CC_STAT_AREA])))
    return B, paso, c0

def cortes(B, paso, n=CORTES):
    """Los cortes del abanico: de cada uno, el punto de entrada (empeine o delantera de la cana) y el de salida (suela,
       tacon o trasera de la cana), en metros (hacia la punta, altura)."""
    Q = np.array([0.31, ALTO - 0.0015])
    finos = []
    for fi in np.linspace(math.pi, math.pi + math.radians(75), 900):
        d = np.array([math.cos(fi), math.sin(fi)])
        t = np.arange(0.0, 0.40, paso * 0.5)
        p = Q[None] + t[:, None] * d[None]
        c = np.floor(p[:, 0] / paso).astype(int); f = np.floor(p[:, 1] / paso).astype(int)
        vale = (c >= 0) & (c < B.shape[1]) & (f >= 0) & (f < B.shape[0])
        dentro = np.zeros(len(t), bool); dentro[vale] = B[f[vale], c[vale]]
        if not dentro.any(): continue
        i0 = int(np.argmax(dentro)); resto = np.where(~dentro[i0:])[0]
        i1 = i0 + (int(resto[0]) - 1 if len(resto) else len(dentro) - i0 - 1)             # solo el primer tramo: el arco queda hueco
        if t[i1] - t[i0] < 0.004: continue
        finos.append((fi, p[i0], p[i1]))
    N = np.array([x[1] for x in finos]); F = np.array([x[2] for x in finos])
    paso_borde = np.linalg.norm(np.diff(F, axis=0), axis=1) + np.linalg.norm(np.diff(N, axis=0), axis=1)
    salto = np.where(np.linalg.norm(np.diff(F, axis=0), axis=1) > 0.008)[0]                 # el frente del tacon: un corte a cada lado
    largo = np.r_[0, np.cumsum(np.minimum(paso_borde, 0.004))]
    elegidos = set(int(np.argmin(np.abs(largo - x))) for x in np.linspace(0, largo[-1], n))
    for i in salto: elegidos |= {int(i), int(i) + 1}
    orden = sorted(elegidos)
    return N[orden], F[orden]

def construye(R, esqueleto, mat, y_talon, x_centro, ancho_cana, abre=8.0):
    """y_talon: donde queda la trasera del tacon (metros, hacia atras positivo); x_centro: el eje de la cana;
       ancho_cana(h): lo ancha que se ve la cana de frente a cada altura sobre el suelo."""
    B, paso, _ = perfil(R)
    N, F = cortes(B, paso)
    px, pa = zip(*ANCHO_PLANTA)
    anillos = []
    for k, (a, b) in enumerate(zip(N, F)):
        c = (a + b) / 2; medio_largo = np.linalg.norm(b - a) / 2; d = (b - a) / (2 * medio_largo)
        echado = abs(d[0])                                             # 1: corte horizontal (la cana); 0: de arriba abajo (el pie)
        w_pie = float(np.interp(c[0], px, pa)); w_cana = float(ancho_cana(c[1]))
        cuanto_cana = float(np.clip((echado - 0.55) / 0.35, 0, 1)) * float(np.clip((b[1] - 0.045) / 0.03, 0, 1))
        medio_ancho = 0.5 * (cuanto_cana * w_cana + (1 - cuanto_cana) * w_pie)
        if c[1] > 0.133: medio_ancho *= 0.86; medio_largo *= 0.86         # lo que queda bajo el pantalon, por dentro
        anillo = []
        for j in range(PUNTOS):
            th = 2 * math.pi * j / PUNTOS; co, si = math.cos(th), math.sin(th)
            e = 2.0 + (1.6 * (1 - cuanto_cana) if co > 0 else 0.25 * (1 - cuanto_cana))        # la suela, mas plana que el empeine
            u = medio_largo * math.copysign(abs(co) ** (2 / e), co); v = medio_ancho * math.copysign(abs(si) ** (2 / e), si)
            anillo.append((c[0] + u * d[0], v, c[1] + u * d[1]))                                # (hacia la punta, hacia fuera, altura)
        anillos.append(anillo)
    punta = (N[-1] + F[-1]) / 2
    verts, grupos, uvs = [], [], []
    alfa = math.radians(abre); s0 = 0.055
    for lado, nombre in ((1, 'Left'), (-1, 'Right')):
        for anillo in anillos + [[(punta[0] + 0.004, 0.0, punta[1])]]:
            for (s, v, h) in anillo:
                s2 = s0 + (s - s0) * math.cos(alfa) - v * math.sin(alfa); v2 = (s - s0) * math.sin(alfa) + v * math.cos(alfa)
                verts.append((lado * (x_centro + v2), y_talon - s2, R.z_suelo + h))
                dedos = float(np.clip((s - 0.165) / 0.03, 0, 1)); pierna = 0.6 * float(np.clip((h - 0.10) / 0.05, 0, 1))
                grupos.append((nombre, dedos * (1 - pierna), pierna))
    por_bota = len(anillos) * PUNTOS + 1
    caras = []
    for b in range(2):
        o = b * por_bota
        for k in range(len(anillos) - 1):
            for j in range(PUNTOS):
                j2 = (j + 1) % PUNTOS
                cara = (o + k * PUNTOS + j, o + k * PUNTOS + j2, o + (k + 1) * PUNTOS + j2, o + (k + 1) * PUNTOS + j)
                caras.append(cara if b == 0 else cara[::-1])
        k = len(anillos) - 1
        for j in range(PUNTOS):
            cara = (o + k * PUNTOS + j, o + k * PUNTOS + (j + 1) % PUNTOS, o + por_bota - 1)
            caras.append(cara if b == 0 else cara[::-1])
    me = bpy.data.meshes.new('botas'); me.from_pydata(verts, [], caras); me.update()
    capa = me.uv_layers.new(name='UVMap')
    por_bota_caras = len(anillos) * PUNTOS
    for p in me.polygons:
        j = (p.index % por_bota_caras) % PUNTOS                   # la columna del tubo a la que pertenece la cara
        for li in p.loop_indices:
            vi = me.loops[li].vertex_index; b = vi // por_bota; r = vi % por_bota
            if r == por_bota - 1: u, v = (j + 0.5) / PUNTOS, 1.0
            else:
                k, jj = divmod(r, PUNTOS); u = 1.0 if (jj == 0 and j == PUNTOS - 1) else jj / PUNTOS; v = k / len(anillos)
            capa.data[li].uv = (0.02 + 0.46 * u + 0.5 * b, 0.02 + 0.96 * v)
        p.use_smooth = True
    obj = bpy.data.objects.new('botas', me); bpy.context.scene.collection.objects.link(obj)
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces)); bm.to_mesh(me); bm.free()
    me.materials.append(mat)
    obj.parent = esqueleto
    mod = obj.modifiers.new('Armature', 'ARMATURE'); mod.object = esqueleto
    vg = {}
    for i, (nombre, dedos, pierna) in enumerate(grupos):
        for hueso, w in ((nombre + 'Foot', 1 - dedos - pierna), (nombre + 'ToeBase', dedos), (nombre + 'Leg', pierna)):
            if w > 1e-4:
                g = vg.get(hueso) or vg.setdefault(hueso, obj.vertex_groups.new(name='mixamorig:' + hueso))
                g.add([i], float(w), 'REPLACE')
    print('botas: %d cortes, %d vertices; de %.3f de largo y %.3f de alto' % (len(anillos), len(verts), float(F[:, 0].max()), float(max(N[:, 1].max(), F[:, 1].max()))))
    return obj
