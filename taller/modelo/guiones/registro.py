"""El registro entre la hoja de diseno y el modelo: que pixel de cada vista es que punto del espacio (en metros, con la
   postura de la hoja). La escala la da la cabeza (lo que separa los ojos y lo que va de los ojos a la barbilla); la altura,
   la linea de los ojos; el centro, el eje del cuerpo."""
import json, os
import numpy as np, cv2

SALIDA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'salida')
Z_OJOS, ENTRE_OJOS, OJOS_BARBILLA = 1.5437, 0.0620, 1.5437 - 1.4478        # la cabeza del modelo

def tramos(fila):
    xs = np.where(fila)[0]
    if not len(xs): return []
    cortes = np.where(np.diff(xs) > 1)[0]
    ini = np.r_[xs[0], xs[cortes + 1]]; fin = np.r_[xs[cortes], xs[-1]]
    return [(int(a), int(b) + 1) for a, b in zip(ini, fin)]

def medidas(m):
    """De una silueta de frente: (fila, columna) de la entrepierna, las axilas, las puntas de las manos, y el suelo."""
    filas = np.where(m.any(1))[0]; arriba, suelo = int(filas[0]), int(filas[-1]) + 1; alto = suelo - arriba
    d = {'arriba': (arriba, None), 'suelo': (suelo, None)}
    y_m = arriba + int(alto * 0.40); t = tramos(m[y_m])
    tronco = max(t, key=lambda ab: ab[1] - ab[0]); cx = (tronco[0] + tronco[1]) / 2
    for y in range(y_m, suelo):
        if not m[y, int(cx) - 6:int(cx) + 7].all():
            d['entrepierna'] = (y, cx); break
    for lado, s in (('izq', 1), ('der', -1)):
        for y in range(arriba + int(alto * 0.15), arriba + int(alto * 0.50)):
            t = tramos(m[y]); tr = [ab for ab in t if ab[0] <= cx < ab[1]]
            if tr and any((ab[0] - cx) * s > 0 and ab is not tr[0] for ab in t):
                borde = tr[0][1] if s > 0 else tr[0][0]
                if abs(borde - cx) < alto * 0.16:
                    d['axila_' + lado] = (y, borde); break
        # la punta de la mano: lo mas bajo de lo que queda fuera del tronco y las piernas
        mitad = m[:, int(cx) + 1:] if s > 0 else m[:, :int(cx)][:, ::-1]
        if 'entrepierna' in d:
            ye = d['entrepierna'][0]; t = tramos(mitad[ye])
            if t:
                x_pierna = t[0][1] + 12                                     # donde acaba la pierna en la fila de la entrepierna
                fuera = mitad[:, x_pierna:]
                ff = np.where(fuera[:arriba + int(alto * 0.75)].any(1))[0]
                if len(ff):
                    y_mano = int(ff[-1]); xs = np.where(fuera[y_mano])[0]
                    d['mano_' + lado] = (y_mano, cx + s * (x_pierna + xs.mean()))
    return d

def encaja(m, hoja, tope=120, filas=slice(None)):
    """Corre la silueta m a un lado lo que haga falta para que coincida lo mas posible con la de la hoja."""
    mejor = (-1, 0)
    for dx in range(-tope, tope + 1):
        h = np.roll(m, dx, 1); k = (h[filas] & hoja[filas]).sum() / max(1, (h[filas] | hoja[filas]).sum())
        if k > mejor[0]: mejor = (k, dx)
    return np.roll(m, mejor[1], 1), mejor[1]

class Registro:
    def __init__(self, z_ojos=None, entre_ojos=None, ojos_barbilla=None):
        ruta = os.path.join(SALIDA, 'base-medidas.json')                  # la cabeza del modelo, medida al construirlo
        med = json.load(open(ruta)) if os.path.exists(ruta) else {}
        z_ojos = z_ojos or med.get('z_ojos', Z_OJOS); entre_ojos = entre_ojos or med.get('entre_ojos', ENTRE_OJOS); ojos_barbilla = ojos_barbilla or med.get('ojos_barbilla', OJOS_BARBILLA)
        H = np.load(os.path.join(SALIDA, 'hoja.npz')); self.med = json.load(open(os.path.join(SALIDA, 'hoja-medidas.json')))
        self.m = {v: H[v + '_m'].copy() for v in ('frente', 'lado', 'espalda')}; self.img = {v: H[v + '_img'].copy() for v in ('frente', 'lado', 'espalda')}; self.fondo = H['fondo']
        f = self.med['frente']; ojos = np.array(f['ojos'])
        self.fila_ojos = float(ojos[:, 1].mean()); self.z_ojos = z_ojos
        ppm_a = (ojos[1, 0] - ojos[0, 0]) / entre_ojos; ppm_b = (f['barbilla'][1] - self.fila_ojos) / ojos_barbilla
        ppm = med.get('ppm', (ppm_a + ppm_b) / 2)                # la escala con que se tallo el cuerpo
        self.ppm = {'frente': ppm, 'lado': ppm * self.med['lado']['alto'] / f['alto'], 'espalda': ppm * self.med['espalda']['alto'] / f['alto']}
        self.cx = {'frente': float(ojos[:, 0].mean() * 0.5 + f['centro'] * 0.5), 'espalda': float(self.med['espalda']['centro']), 'lado': self.med['lado']['ancho'] / 2}
        self.z_suelo = z_ojos - (f['suelo'] - self.fila_ojos) / ppm             # donde pisa, en metros del modelo
        self.signo = {'frente': 1, 'espalda': -1, 'lado': -1}; self.eje = {'frente': 0, 'espalda': 0, 'lado': 1}
    def mascara(self, vista): return self.m[vista]
    def imagen(self, vista): return self.img[vista]
    def endereza_lado(self, corre, z0=1.40, z1=1.47):
        """La hoja, de lado, lleva la cabeza algo mas atras o adelante que el modelo: se corre la cabeza de la hoja esos
           pixeles (y el cuello, poco a poco), y asi una sola medida sirve para el cuerpo y para la cabeza."""
        m, img = self.m['lado'], self.img['lado']
        filas = np.arange(m.shape[0]); z = self.z_de('lado', filas)
        t = np.clip((z - z0) / (z1 - z0), 0, 1); t = t * t * (3 - 2 * t)
        xs, ys = np.meshgrid(np.arange(m.shape[1], dtype=np.float32), filas.astype(np.float32))
        xs = xs - (corre * t)[:, None].astype(np.float32)
        borde = tuple(float(c) for c in self.fondo)
        self.img['lado'] = cv2.remap(img, xs, ys, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=borde)
        self.m['lado'] = cv2.remap(m.astype(np.uint8), xs, ys, cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT, borderValue=0).astype(bool)
    def a_hoja(self, vista, p):
        """Puntos (n,3) del espacio -> (n,2) columna y fila de la vista."""
        ppm = self.ppm[vista]
        col = self.cx[vista] + self.signo[vista] * p[:, self.eje[vista]] * ppm
        fila = self.med[vista]['suelo'] - (p[:, 2] - self.z_suelo) * ppm
        return np.stack([col, fila], 1)
    def silueta(self, vista, objs):
        m = np.zeros(self.mascara(vista).shape, np.uint8)
        for co, tv in objs:
            p = np.round(self.a_hoja(vista, co)).astype(np.int32)
            for t in p[tv]: cv2.fillConvexPoly(m, t, 1)
        return m.astype(bool)
    def x_de(self, vista, col): return self.signo[vista] * (np.asarray(col, float) - self.cx[vista]) / self.ppm[vista]
    def z_de(self, vista, fila): return self.z_suelo + (self.med[vista]['suelo'] - np.asarray(fila, float)) / self.ppm[vista]
