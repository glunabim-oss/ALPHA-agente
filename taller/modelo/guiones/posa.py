"""Poner el esqueleto como en la hoja de diseno (los brazos rectos, algo separados del cuerpo) y leer las mallas tal como quedan."""
import math
import bpy, numpy as np
from mathutils import Vector, Matrix

HIJO = {'Arm': 'ForeArm', 'ForeArm': 'Hand', 'Hand': 'HandMiddle1'}
DEDOS = ('Index', 'Middle', 'Ring', 'Pinky')
# La mano de la hoja cuelga relajada: los dedos juntos y algo curvados (mas cuanto mas cerca del menique) y el pulgar
# caido junto al indice. De serie el cuerpo los trae tiesos, abiertos en abanico, y el pulgar apuntando hacia delante.
# Todo en grados y en el marco de la propia mano (su eje, de la muneca a los nudillos; su ancho, del menique al indice;
# y hacia donde mira la palma), para que valga igual en las dos manos y con el brazo puesto de cualquier manera.
MANO = dict(
    gira=0.0,                    # la mano entera, alrededor de su eje: positivo, el dorso se vuelve hacia delante
    dobla=-3.0,                  # la muneca, hacia la palma
    ladea=4.0,                   # la muneca, hacia el lado del pulgar
    abanico=dict(Index=-3.5, Middle=-5.5, Ring=-9.5, Pinky=-16.75),             # cada dedo, en el plano de la palma: grados desde el eje de la mano hacia el pulgar
    cierra=dict(Index=(7.5, 10.5, 5.25), Middle=(5.5, 12.0, 6.0), Ring=(18.0, 10.0, 5.0), Pinky=(19.0, 4.5, 2.25)),      # lo que se dobla hacia la palma en el nudillo y en las dos falanges
    pulgar=(34.0, 69.0, -4.0),   # (grados que se aparta del eje de la mano, hacia donde: 0 al lado del indice y 90 delante de la palma, giro sobre si mismo)
    cierra_pulgar=(-9.0, 6.5),   # lo que se doblan sus dos ultimas falanges
)
# Los valores estan hallados comparando la silueta de las manos del modelo con las de la hoja en las tres vistas (la de
# frente cuenta doble; de lado, la mano de la hoja cuelga unos 15 px mas baja que de frente y se compara solo la forma).

def gira(pb, eje, grados):
    """Gira un hueso (y lo que cuelga de el) alrededor de un eje del espacio que pasa por su cabeza."""
    if abs(grados) < 1e-9: return
    bpy.context.view_layer.update()
    M = pb.matrix.copy(); cabeza = M.to_translation()
    pb.matrix = Matrix.Translation(cabeza) @ Matrix.Rotation(math.radians(grados), 4, Vector(eje).normalized()) @ Matrix.Translation(-cabeza) @ M
    bpy.context.view_layer.update()

def marco_de_mano(esq, lado):
    """El marco de una mano con la postura puesta: (muneca, eje hacia los dedos, ancho del menique al indice, hacia donde mira la palma)."""
    s = 1 if lado == 'Left' else -1
    sitio = lambda n: esq.pose.bones['mixamorig:' + lado + n].matrix.to_translation()
    muneca = sitio('Hand'); largo = (sitio('HandMiddle1') - muneca).normalized()
    ancho = sitio('HandIndex1') - sitio('HandPinky1'); ancho = (ancho - ancho.dot(largo) * largo).normalized()
    return muneca, largo, ancho, s * largo.cross(ancho)

def relaja_manos(esq, mano=None):
    """Los dedos, como cuelgan en la hoja. mano: lo que cambia de MANO."""
    m = dict(MANO); m.update(mano or {})
    bpy.context.view_layer.update()
    for lado, s in (('Left', 1), ('Right', -1)):
        hueso = lambda n: esq.pose.bones['mixamorig:' + lado + n]
        muneca, largo, ancho, palma = marco_de_mano(esq, lado)
        gira(hueso('Hand'), largo, s * m['gira']); gira(hueso('Hand'), largo.cross(palma), m['dobla']); gira(hueso('Hand'), palma, s * m['ladea'])
        muneca, largo, ancho, palma = marco_de_mano(esq, lado)
        for d in DEDOS:
            h = [hueso('Hand' + d + str(i)) for i in (1, 2, 3)]
            f = h[2].tail - h[0].head; f = f - f.dot(palma) * palma                    # el dedo entero, visto sobre la palma
            ahora = math.degrees(math.atan2(largo.cross(f).dot(palma), largo.dot(f))) * s            # lo que se aparta del eje, hacia el pulgar
            gira(h[0], palma, s * (m['abanico'][d] - ahora))
            f = h[2].tail - h[0].head; f = f - f.dot(palma) * palma
            eje = f.cross(palma).normalized()                                          # el eje de sus nudillos: doblarse es ir hacia la palma
            for hi, g in zip(h, m['cierra'][d]): gira(hi, eje, g)
        if m['pulgar'] is not None:
            h = [hueso('HandThumb' + str(i)) for i in (1, 2, 3)]
            aparta, hacia, sobre_si = m['pulgar']; a, b = math.radians(aparta), math.radians(hacia)
            quiere = (largo * math.cos(a) + (ancho * math.cos(b) + palma * math.sin(b)) * math.sin(a)).normalized()
            ahora = (h[2].tail - h[0].head).normalized()
            bpy.context.view_layer.update()
            M = h[0].matrix.copy(); cabeza = M.to_translation()
            h[0].matrix = Matrix.Translation(cabeza) @ ahora.rotation_difference(quiere).to_matrix().to_4x4() @ Matrix.Translation(-cabeza) @ M
            bpy.context.view_layer.update()
            gira(h[0], quiere, -s * sobre_si)
            yema = palma - ancho; yema = (yema - yema.dot(quiere) * quiere).normalized()          # la yema del pulgar mira a la palma y al indice
            for hi, g in zip(h[1:], m['cierra_pulgar']): gira(hi, quiere.cross(yema), g)
    bpy.context.view_layer.update()

def como_hoja(esq, abre=20.0, delante=4.0, mano=None, dedos=True, hombros=0.0, codo=0.0):
    """Los brazos rectos, a `abre` grados de la vertical y `delante` grados hacia delante; y las manos, relajadas.
       abre: un numero, o uno por brazo (izquierdo, derecho): en la hoja no estan abiertos igual.
       hombros: grados que se echan atras los hombros (las claviculas); codo: grados que el antebrazo va mas adelante que
       el brazo. De lado, la manga de la hoja cuelga mas atras y menos echada adelante que la del cuerpo de serie.
       dedos: False los deja como vienen de serie; un diccionario cambia lo que diga de MANO."""
    for pb in esq.pose.bones: pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    abres = dict(zip(('Left', 'Right'), abre)) if isinstance(abre, (tuple, list)) else {'Left': abre, 'Right': abre}
    for lado, s in (('Left', 1), ('Right', -1)):
        gira(esq.pose.bones['mixamorig:' + lado + 'Shoulder'], (0, 0, 1), s * hombros)
        for n in ('Arm', 'ForeArm', 'Hand'):
            a, b = math.radians(abres[lado]), math.radians(delante + (codo if n != 'Arm' else 0.0))
            d = Vector((s*math.sin(a), -math.sin(b), -math.cos(a)*math.cos(b))).normalized()
            pb = esq.pose.bones['mixamorig:' + lado + n]; hijo = esq.pose.bones['mixamorig:' + lado + HIJO[n]]
            bpy.context.view_layer.update()
            M = pb.matrix.copy(); cabeza = M.to_translation()
            ahora = (hijo.matrix.to_translation() - cabeza).normalized()
            quiere = d if n != 'Hand' or mano is None else Vector((s*mano[0], mano[1], mano[2])).normalized()
            R = ahora.rotation_difference(quiere).to_matrix().to_4x4()
            pb.matrix = Matrix.Translation(cabeza) @ R @ Matrix.Translation(-cabeza) @ M
    bpy.context.view_layer.update()
    if dedos: relaja_manos(esq, dedos if isinstance(dedos, dict) else None)

def reposo(esq):
    for pb in esq.pose.bones: pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()

def posada(obj):
    """Los vertices y los triangulos de una malla tal como queda con la postura puesta."""
    dg = bpy.context.evaluated_depsgraph_get(); ev = obj.evaluated_get(dg); me = ev.to_mesh()
    me.calc_loop_triangles()
    co = np.empty(len(me.vertices)*3, np.float32); me.vertices.foreach_get('co', co)
    tv = np.empty(len(me.loop_triangles)*3, np.int32); me.loop_triangles.foreach_get('vertices', tv)
    nor = np.empty(len(me.vertices)*3, np.float32); me.vertices.foreach_get('normal', nor)
    co = co.reshape(-1, 3).copy(); tv = tv.reshape(-1, 3).copy(); nor = nor.reshape(-1, 3).copy()
    ev.to_mesh_clear()
    return co, tv, nor

def matrices(esq, obj):
    """Para cada vertice, la matriz 3x4 que lo lleva de su sitio en reposo a su sitio con la postura puesta."""
    nombres = [g.name for g in obj.vertex_groups]
    M = np.zeros((len(obj.data.vertices), 3, 4), np.float32); total = np.zeros(len(obj.data.vertices), np.float32)
    mats = {}
    for pb in esq.pose.bones:
        mats[pb.name] = np.array(pb.matrix @ pb.bone.matrix_local.inverted(), np.float32)[:3]
    for v in obj.data.vertices:
        for g in v.groups:
            m = mats.get(nombres[g.group])
            if m is not None and g.weight > 0: M[v.index] += m*g.weight; total[v.index] += g.weight
    sin = total < 1e-6
    M[~sin] /= total[~sin, None, None]; M[sin] = np.eye(4, dtype=np.float32)[:3]
    return M
