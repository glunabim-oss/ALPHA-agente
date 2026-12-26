"""Poner el esqueleto como en la hoja de diseno (los brazos rectos, algo separados del cuerpo) y leer las mallas tal como quedan."""
import math
import bpy, numpy as np
from mathutils import Vector, Matrix

HIJO = {'Arm': 'ForeArm', 'ForeArm': 'Hand', 'Hand': 'HandMiddle1'}

def como_hoja(esq, abre=20.0, delante=4.0, mano=None):
    """Los brazos rectos, a `abre` grados de la vertical y `delante` grados hacia delante."""
    for pb in esq.pose.bones: pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    for lado, s in (('Left', 1), ('Right', -1)):
        a, b = math.radians(abre), math.radians(delante)
        d = Vector((s*math.sin(a), -math.sin(b), -math.cos(a)*math.cos(b))).normalized()
        for n in ('Arm', 'ForeArm', 'Hand'):
            pb = esq.pose.bones['mixamorig:' + lado + n]; hijo = esq.pose.bones['mixamorig:' + lado + HIJO[n]]
            bpy.context.view_layer.update()
            M = pb.matrix.copy(); cabeza = M.to_translation()
            ahora = (hijo.matrix.to_translation() - cabeza).normalized()
            quiere = d if n != 'Hand' or mano is None else Vector((s*mano[0], mano[1], mano[2])).normalized()
            R = ahora.rotation_difference(quiere).to_matrix().to_4x4()
            pb.matrix = Matrix.Translation(cabeza) @ R @ Matrix.Translation(-cabeza) @ M
    bpy.context.view_layer.update()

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
