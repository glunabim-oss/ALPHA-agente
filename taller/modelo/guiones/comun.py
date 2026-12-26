"""Lo comun del taller: el cuerpo base, la camara del retrato y la foto que hace Cycles."""
import math, os, sys, time
import bpy, numpy as np
from mathutils import Matrix, Vector

TALLER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SALIDA = os.path.join(TALLER, 'salida')

def mpfb():
    bpy.ops.preferences.addon_enable(module='bl_ext.user_default.mpfb')
    from bl_ext.user_default.mpfb import services
    return services

MACRO = dict(gender=0.0, age=0.5, muscle=0.45, weight=0.38, proportions=0.75, height=0.55, cupsize=0.4, firmness=0.6)
RAZA = {'asian': 0.1, 'caucasian': 0.9, 'african': 0.0}
DETALLES = {'neck-scale-horiz-decr': 0.75, 'neck-scale-depth-decr': 0.5, 'measure-neck-circ-decr': 0.35,      # el cuello, esbelto
            'measure-shoulder-dist-decr': 1.0, 'torso-vshape-decr': 0.35,                                          # los hombros, estrechos
            'buttocks-volume-decr': 0.8}
# La hoja de diseno la dibuja con la cabeza grande para su cuerpo: del cuello para abajo, el cuerpo se encoge
# (ancho, fondo, alto) hacia el cuello; las piernas, algo mas largas, y los brazos, a su medida.
TALLA = dict(ancho=0.92, fondo=0.92, alto=0.85, piernas=1.05, brazos=1.045)
CUELLO_ALTO, CUELLO_BAJO, CUELLO_FONDO = 1.45, 1.37, -0.019
ERGUIDA, Z_CADERA = 0.035, 0.95
PPM_HOJA, Z_OJOS_HOJA = 874.0, 1.5437        # la escala de la hoja de cuerpo entero (px por metro) y la altura de los ojos: con ellas se tallo el cuerpo
CABEZA_ATRAS = ERGUIDA * (CUELLO_ALTO - Z_CADERA)        # lo que la cabeza queda mas atras que en el cuerpo de serie (la camara del retrato va con ella)

def _blando(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)

def a_la_talla(cuerpo, talla=None):
    """Lleva el cuerpo a las proporciones de la hoja. Es una deformacion suave de todo (ayudas incluidas), y el esqueleto,
       que se pone despues, sale ya en su sitio."""
    t = dict(TALLA); t.update(talla or {})
    co = np.array([v.co for v in cuerpo.data.vertices], np.float64)
    # las piernas: se alargan desde la cadera hacia abajo
    z_cadera = 0.86
    bajo = co[:, 2] < z_cadera
    co[bajo, 2] = z_cadera + (co[bajo, 2] - z_cadera) * t['piernas']
    # los brazos: se alargan a lo largo de su eje, del hombro a la mano
    if abs(t['brazos'] - 1) > 1e-6:
        for lado in (1, -1):
            hombro = np.array([0.159 * lado, -0.021, 1.311]); mano = np.array([0.480 * lado, -0.200, 0.9575])
            eje = (mano - hombro) / np.linalg.norm(mano - hombro)
            lo = (co - hombro) @ eje
            radio = np.linalg.norm((co - hombro) - np.outer(lo, eje), axis=1)
            cerca = (co[:, 0] * lado > 0.12) & (lo > 0) & (lo < 0.80) & (radio < 0.11)          # solo el brazo: las piernas quedan lejos de su eje
            cuanto = _blando(0.0, 0.06, lo) * cerca
            co += np.outer(cuanto * lo * (t['brazos'] - 1), eje)
    # del cuello para abajo, todo se encoge hacia el cuello
    c = np.array([0.0, CUELLO_FONDO, CUELLO_ALTO])
    f = _blando(CUELLO_ALTO, CUELLO_BAJO, co[:, 2])[:, None]              # 0 en la cabeza, 1 en el cuerpo
    escala = 1 + (np.array([t['ancho'], t['fondo'], t['alto']]) - 1) * f
    co = c + (co - c) * escala
    # mas erguida, como en la hoja: de la cadera para arriba se echa un poco hacia atras; la cabeza, entera y sin girar
    co[:, 1] += np.clip(ERGUIDA * (co[:, 2] - Z_CADERA), 0, CABEZA_ATRAS)
    for v, p in zip(cuerpo.data.vertices, co): v.co = p
    cuerpo.data.update()

def cuerpo_base(talla=None):
    """El cuerpo de mujer, con su forma ya fija (sin sumas de formas) y todavia con sus ayudas."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = mpfb()
    macro = s.TargetService.get_default_macro_info_dict(); macro.update(MACRO); macro['race'] = dict(RAZA)
    cuerpo = s.HumanService.create_human(macro_detail_dict=macro)
    for nombre, peso in DETALLES.items():
        s.TargetService.load_target(cuerpo, s.TargetService.target_full_path(nombre), weight=peso, name=nombre)
    s.TargetService.bake_targets(cuerpo)
    a_la_talla(cuerpo, talla)
    return cuerpo, s

def pon_piezas(cuerpo, s, con_piel=True):
    datos = s.LocationService.get_user_data()
    pone = lambda tipo, ruta: s.HumanService.add_mhclo_asset(os.path.join(datos, ruta), cuerpo, asset_type=tipo, subdiv_levels=0, material_type='MAKESKIN')
    piezas = {'ojos': pone('Eyes', 'eyes/low-poly/low-poly.mhclo'), 'pestanas': pone('Eyelashes', 'eyelashes/eyelashes01/eyelashes01.mhclo'),
              'dientes': pone('Teeth', 'teeth/teeth_base/teeth_base.mhclo'), 'lengua': pone('Tongue', 'tongue/tongue01/tongue01.mhclo')}
    if con_piel:
        s.HumanService.set_character_skin(os.path.join(datos, 'skins/young_caucasian_female/young_caucasian_female.mhmat'), cuerpo, skin_type='MAKESKIN', material_instances=False)
    return piezas

# ---- la camara del retrato ----
ANCHO, ALTO = 576, 704
DISTANCIA = 1.5                    # metros: un retrato, sin la nariz agrandada de una foto de cerca

class Camara:
    """Una camara de agujero que mira a la cabeza. giro: (cabeceo, guinada, ladeo) de la CABEZA, en grados, vistos por ella."""
    def __init__(self, centro, giro=(0, 0, 0), escala=2650.0, desplaza=(0, 0)):
        self.centro, self.giro, self.escala, self.desplaza = Vector(centro), tuple(giro), escala, tuple(desplaza)
        self.f = escala * DISTANCIA            # focal en pixeles
        cab, gui, lad = (math.radians(g) for g in giro)
        # La cabeza baja la barbilla = la camara sube. La camara parte de delante (-Y), mirando a +Y.
        rot = Matrix.Rotation(-gui, 4, 'Z') @ Matrix.Rotation(-cab, 4, 'X')
        pos = self.centro + (rot @ Vector((0, -DISTANCIA, 0)))
        mira = (self.centro - pos).normalized()
        arriba = Vector((0, 0, 1))
        der = mira.cross(arriba).normalized(); arr = der.cross(mira).normalized()
        base = Matrix((der, arr, -mira)).transposed().to_4x4()          # columnas: X, Y, Z de la camara en el mundo
        base = base @ Matrix.Rotation(lad, 4, 'Z')
        self.mundo = Matrix.Translation(pos) @ base
        self.vista = np.array(self.mundo.inverted())
    def proyecta(self, puntos):
        """puntos (n,3) del mundo -> (n,2) en pixeles de la foto y (n,) de fondo (metros delante de la camara)."""
        p = np.c_[puntos, np.ones(len(puntos))] @ self.vista.T
        fondo = -p[:, 2]
        x = ANCHO / 2 + self.desplaza[0] + self.f * p[:, 0] / fondo
        y = ALTO / 2 + self.desplaza[1] - self.f * p[:, 1] / fondo
        return np.c_[x, y], fondo
    def ejes(self):
        m = np.array(self.mundo)
        return m[:3, 0], m[:3, 1], m[:3, 2]           # derecha, arriba y hacia atras de la camara, en el mundo
    def pon_en_escena(self, escena):
        dato = bpy.data.cameras.new('retrato'); obj = bpy.data.objects.new('retrato', dato)
        escena.collection.objects.link(obj); obj.matrix_world = self.mundo
        dato.sensor_fit = 'HORIZONTAL'; dato.sensor_width = 36.0; dato.lens = self.f / ANCHO * 36.0
        dato.shift_x = -self.desplaza[0] / ANCHO; dato.shift_y = self.desplaza[1] / ANCHO
        dato.clip_start, dato.clip_end = 0.1, DISTANCIA + 10
        escena.camera = obj
        escena.render.resolution_x, escena.render.resolution_y, escena.render.resolution_percentage = ANCHO, ALTO, 100
        return obj

def foto(escena, ruta, muestras=24, fondo=(0.45, 0.47, 0.5)):
    escena.render.engine = 'CYCLES'; escena.cycles.device = 'CPU'; escena.cycles.samples = muestras
    escena.cycles.use_denoising = False; escena.render.threads_mode = 'AUTO'
    escena.view_settings.view_transform = 'Standard'
    if escena.world is None:
        escena.world = bpy.data.worlds.new('mundo')
    escena.world.use_nodes = True
    escena.world.node_tree.nodes['Background'].inputs[0].default_value = (*fondo, 1); escena.world.node_tree.nodes['Background'].inputs[1].default_value = 1.0
    if 'luz' not in bpy.data.objects:
        luz = bpy.data.objects.new('luz', bpy.data.lights.new('luz', 'SUN')); escena.collection.objects.link(luz)
        luz.data.energy = 2.2; luz.data.angle = math.radians(25)
        luz.rotation_euler = (math.radians(75), 0, math.radians(8))      # desde delante y un poco arriba
    escena.render.image_settings.file_format = 'PNG'; escena.render.filepath = ruta
    t = time.time(); bpy.ops.render.render(write_still=True)
    return time.time() - t
