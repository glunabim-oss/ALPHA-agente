import bpy, os, numpy as np
taller = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
bpy.ops.wm.open_mainfile(filepath=os.path.join(taller, 'base.blend'))
cuerpo = bpy.data.objects['Human']
dg = bpy.context.evaluated_depsgraph_get()
def centro(obj, grupo=None, evaluado=True):
    o = obj.evaluated_get(dg) if evaluado else obj
    m = o.data
    co = np.array([o.matrix_world @ v.co for v in m.vertices])
    if grupo:
        gi = obj.vertex_groups[grupo].index
        idx = [v.index for v in obj.data.vertices if any(g.group == gi for g in v.groups)]
        co = np.array([obj.matrix_world @ obj.data.vertices[i].co for i in idx]) if not evaluado else co[idx] if len(co) == len(obj.data.vertices) else None
    return None if co is None else (co.min(0).round(3), co.max(0).round(3))
for mod in cuerpo.modifiers: print('mod', mod.name, mod.type, mod.show_viewport)
for mod in cuerpo.modifiers:
    if mod.type == 'MASK': mod.show_viewport = False
dg = bpy.context.evaluated_depsgraph_get()
print('ojo izq ayuda (evaluado):', centro(cuerpo, 'helper-l-eye'))
print('ojo izq ayuda (basis)   :', centro(cuerpo, 'helper-l-eye', evaluado=False))
ojos = bpy.data.objects['Human.low-poly']
print('ojos pieza (evaluado):', centro(ojos), ' (basis):', centro(ojos, evaluado=False))
print('escalas', cuerpo.scale[:], ojos.scale[:], cuerpo.parent.scale[:], ojos.parent and ojos.parent.name, ojos.matrix_world.to_translation()[:])
print('formas con valor', [(k.name, round(k.value, 2)) for k in cuerpo.data.shape_keys.key_blocks if abs(k.value) > 1e-4])
