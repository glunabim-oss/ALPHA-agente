"""Pinta las prendas, las botas y el pelo con la propia hoja de diseno.
   Con el modelo puesto como en la hoja, cada punto de la textura mira a que vista da (de frente, de espaldas o de lado)
   y si desde ella se le ve; de ahi coge su color. Lo que ninguna vista ensena (el interior del brazo, la entrepierna,
   el muslo bajo la mano) se rellena desde lo que si se ve, por la propia malla."""
import numpy as np, cv2
import scipy.sparse as sp
import piel, sastre
from trama import pinta as pinta_tri, muestrea, ensancha

VISTAS = ('frente', 'espalda', 'lado')
PELO_DESDE = {'frente': 1.447, 'espalda': 1.468, 'lado': 1.462}        # por debajo, en cada vista, ya no hay pelo sino cuello y chaqueta
MANOS_BAJO = 1.2                                                       # por debajo de esta altura, la piel que se ve es de las manos

def piel_de(img):
    """Lo que en la hoja tiene color de piel. La piel tira a malva y el pelo y el cuero a azul verdoso: los separa
       el eje rojo-verde junto con la claridad (medido sobre la hoja: acierta el 87% de la piel y falla el 1% del resto)."""
    lab = cv2.cvtColor(img, cv2.COLOR_RGB2LAB).astype(np.float32)
    return (lab[..., 1] - 128) + 0.12 * (lab[..., 0] * 100 / 255) > 7

def no_es_tela(img, m, ancho=9):
    """El halo claro con que la hoja recorta la figura y el fondo que se cuela entre el tacon y la suela: junto al borde de
       la figura, lo que es gris y claro. El cuero es azul, y sus brillos caen lejos del borde."""
    lab = cv2.cvtColor(img, cv2.COLOR_RGB2LAB).astype(np.float32); L, b = lab[..., 0] * 100 / 255, lab[..., 2] - 128
    claro = (L > 50) & (b > -17) | (L > 66) | (L > 26) & (b > -7)
    borde = m & (cv2.distanceTransform(m.astype(np.uint8), cv2.DIST_L2, 5) < ancho)
    semilla = claro & (borde | ~m)                                         # y lo que sigue a eso sin salir de lo claro
    n, marcas = cv2.connectedComponents((claro & (cv2.distanceTransform(m.astype(np.uint8), cv2.DIST_L2, 5) < 2.2 * ancho)).astype(np.uint8), connectivity=8)
    toca = np.zeros(n, bool); toca[np.unique(marcas[semilla])] = True; toca[0] = False
    return cv2.dilate(toca[marcas].astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)

def sin_motas(m, menor):
    """La mascara sin sus trozos sueltos de menos de `menor` pixeles."""
    n, marcas, datos, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), 8)
    grandes = np.zeros(n, bool); grandes[1:] = datos[1:, cv2.CC_STAT_AREA] >= menor
    return grandes[marcas]

def tras_el_brazo(color, vale, liso=7):
    """Lo que la manga y la mano tapan en la vista de lado: en cada fila, de la tela que se ve a un lado a la que se ve al
       otro (cada prenda con lo suyo: el bajo de la chaqueta es casi horizontal)."""
    alto, ancho = vale.shape; sale = np.zeros((alto, ancho, 3), np.float32); hay = np.zeros((alto, 1, 1), np.float32); x = np.arange(ancho)
    suave = cv2.blur((color * vale[..., None]).astype(np.float32), (9, 3)) / np.maximum(cv2.blur(vale.astype(np.float32), (9, 3)), 1e-3)[..., None]
    for f in range(alto):
        col = np.where(vale[f])[0]
        if len(col) < 4: continue
        hay[f] = 1
        for k in range(3): sale[f, :, k] = np.interp(x, col, suave[f, col, k])
    peso = cv2.GaussianBlur(np.repeat(hay, ancho, 1), (0, 0), sigmaX=1, sigmaY=liso)
    return cv2.GaussianBlur(sale, (0, 0), sigmaX=4, sigmaY=liso) / np.maximum(peso.reshape(alto, ancho, 1), 1e-3)


class Hoja:
    def __init__(self, R, partes, vistas=VISTAS, pelo_desde=PELO_DESDE, brazos=None):
        """partes: las mallas del modelo puestas como en la hoja, por nombre: {'cuerpo': (vertices, triangulos), ...}."""
        self.R = R; self.vistas = vistas
        self.color, self.campo, self.tapa, self.piel, self.pelo, self.fondo_de = {}, {}, {}, {}, {}, {}
        todo = list(partes.values())
        for v in vistas:
            img = R.imagen(v); m = R.mascara(v)
            firme = cv2.erode(m.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)          # lejos del halo del borde
            figura = R.silueta(v, todo)
            self.campo[v] = sastre.campo(figura, m, figura, 22, sigmas=(28, 14, 7, 3.5))[0]
            fondo = (lambda c: c[:, 1]) if v == 'frente' else (lambda c: -c[:, 1]) if v == 'espalda' else (lambda c: c[:, 0])
            xy, z = [], []
            for co, tv in todo:
                p = R.a_hoja(v, co); xy.append(p[tv]); z.append(fondo(co)[tv])
            xy, z = np.concatenate(xy), np.concatenate(z)
            zb = pinta_tri(xy, z[..., None].astype(np.float32), m.shape[1], m.shape[0], fondo_tri=z)[2]
            self.tapa[v] = np.where(np.isfinite(zb), zb, 1e3).astype(np.float32); self.fondo_de[v] = fondo
            # la piel: su color, y cerca de donde el modelo tiene piel (cabeza, cuello y manos)
            filas = np.arange(m.shape[0])[:, None]
            piel_modelo = R.silueta(v, [partes['cuerpo']])
            cerca = cv2.dilate(piel_modelo.astype(np.uint8), np.ones((33, 33), np.uint8)).astype(bool)
            if v == 'lado':                                    # de lado la mano de la hoja cuelga hasta 2 cm mas baja que de frente (la hoja no casa consigo misma): se la busca tambien mas abajo
                cerca |= cv2.dilate((piel_modelo & (R.z_de(v, filas) < MANOS_BAJO)).astype(np.uint8), np.ones((65, 33), np.uint8)).astype(bool)
            es_piel = sin_motas(piel_de(img) & m & cerca, 60)
            self.piel[v] = cv2.dilate(es_piel.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(np.float32)
            if v == 'lado':                                    # y su perfil oscuro, que cae sobre el muslo, no es del pantalon: alli la mano se quita con mas margen
                self.piel[v] = np.maximum(self.piel[v], cv2.dilate((es_piel & (R.z_de(v, filas) < MANOS_BAJO)).astype(np.uint8), np.ones((11, 11), np.uint8)).astype(np.float32))
            # el pelo: por encima del cuello de la chaqueta, lo que no es piel ni chaqueta
            chaqueta = R.silueta(v, [partes['chaqueta']]) if 'chaqueta' in partes else np.zeros(m.shape, bool)
            pelo = m & ~es_piel & ~chaqueta & (R.z_de(v, filas) > pelo_desde[v])
            halo = no_es_tela(img, m) & ~cv2.dilate(es_piel.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool) & ~pelo
            self.color[v] = ensancha(img.astype(np.float32) / 255, firme & ~halo, 28)[0]
            if v == 'lado':                                    # el hueco entre el tacon y la suela, que en el modelo va macizo: en sombra
                hueco = halo & cv2.erode(m.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool) & (R.z_de(v, filas) < R.z_suelo + 0.06)
                hueco = sin_motas(hueco, 40); suave = cv2.GaussianBlur(cv2.dilate(hueco.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(np.float32), (0, 0), 1.2)[..., None]
                self.color[v] = self.color[v] * (1 - suave) + np.float32([0.035, 0.055, 0.095]) * suave
                tapado = self.piel[v] > 0 if brazos is None else (self.piel[v] > 0) | R.silueta(v, brazos)
                self.detras = tras_el_brazo(self.color[v], firme & ~halo & ~cv2.dilate(tapado.astype(np.uint8), np.ones((13, 13), np.uint8)).astype(bool))
            self.pelo[v] = cv2.GaussianBlur(pelo.astype(np.float32), (0, 0), 1.0)

    def mira(self, v, pos, normal, hecho):
        """De una vista: el color de cada punto de la textura, cuanto le da la cara, si se le ve, y si alli la hoja ensena piel o pelo."""
        R = self.R; N = pos.shape[0]
        cf = R.a_hoja(v, pos.reshape(-1, 3)).reshape(N, N, 2).astype(np.float32)
        cf = cf + muestrea(self.campo[v], cf + 0.5)
        if v == 'frente': de_cara = -normal[..., 1]
        elif v == 'espalda': de_cara = normal[..., 1]
        else: de_cara = np.abs(normal[..., 0])
        fondo = self.fondo_de[v](pos.reshape(-1, 3)).reshape(N, N)
        if v == 'lado': fondo = -np.abs(fondo)                    # el lado izquierdo se pinta como el derecho, en espejo
        # de lado, la manga y la mano caen sobre la cadera y el muslo: su contorno oscuro, unos pixeles mas alla, tampoco es de lo que hay detras
        tapa = cv2.erode(self.tapa[v], np.ones((13, 13), np.uint8)) if v == 'lado' else self.tapa[v]
        cerca = muestrea(tapa, cf + 0.5)
        se_ve = (fondo < cerca + 0.015) if v != 'lado' else (fondo < cerca + 0.02)
        color = muestrea(self.color[v], cf + 0.5)
        if v == 'lado': self.color_detras = muestrea(self.detras, cf + 0.5)
        return color, np.clip(de_cara, 0, 1), se_ve & hecho, muestrea(self.piel[v], cf + 0.5), muestrea(self.pelo[v], cf + 0.5)

def por_la_malla(co, tv, tuv, N, color, fia, vueltas=500):
    """Lleva a toda la textura el color de lo que es de fiar, por la propia malla: cada vertice sin color coge el de sus
       vecinos, y asi el relleno no salta de una isla de la textura a otra que en el espacio queda lejos."""
    n = len(co)
    dentro = 0.75 * tuv + 0.25 * tuv.mean(1, keepdims=True)              # cada esquina, algo hacia dentro de su triangulo
    xy = np.stack([dentro[..., 0] * N, (1 - dentro[..., 1]) * N], -1).reshape(-1, 2)
    c = muestrea(np.dstack([color * fia[..., None], fia]), xy[None])[0]
    suma = np.zeros((n, 4)); np.add.at(suma, tv.reshape(-1), c)
    sabe = suma[:, 3] > 0.5
    col = np.zeros((n, 3)); col[sabe] = suma[sabe, :3] / suma[sabe, 3:4]
    if not sabe.any(): return np.zeros((N, N, 3), np.float32), 0.0
    col[~sabe] = col[sabe].mean(0)
    i = np.concatenate([tv[:, 0], tv[:, 1], tv[:, 2], tv[:, 1], tv[:, 2], tv[:, 0]]); j = np.concatenate([tv[:, 1], tv[:, 2], tv[:, 0], tv[:, 0], tv[:, 1], tv[:, 2]])
    A = sp.csr_matrix((np.ones(len(i)), (i, j)), shape=(n, n)); A.data[:] = 1
    grado = np.maximum(np.asarray(A.sum(1)).ravel(), 1)
    for _ in range(vueltas):
        nuevo = (A @ col) / grado[:, None]
        col[~sabe] = nuevo[~sabe]
    relleno = piel.extiende(co.astype(np.float32), sastre.normales(co, tv).astype(np.float32), tv, tuv, N, extra=col.astype(np.float32))[3]
    return relleno, float(sabe.mean())

def pinta(hoja, co, tv, tuv, N, sin_piel=True, usa_lado=True, potencia=3.0, por_dentro=None):
    """La textura (N,N,3) de una prenda. co, tv: la malla puesta como en la hoja; tuv: su sitio en la textura, por triangulo.
       sin_piel: no coger color donde la hoja ensena piel (la mano sobre el muslo, el cuello sobre el cuello de la chaqueta).
       por_dentro: de cada vertice, cuanto es de una pierna, una bota o una manga: su cara de dentro, que ninguna vista ensena,
       se pinta como la de fuera."""
    extra = np.zeros((len(co), 1), np.float32) if por_dentro is None else np.asarray(por_dentro, np.float32).reshape(-1, 1)
    pos, normal, hecho, dentro = piel.extiende(co.astype(np.float32), sastre.normales(co, tv).astype(np.float32), tv, tuv, N, extra=np.repeat(extra, 3, 1)); dentro = np.clip(dentro[..., 0], 0, 1)
    suma = np.zeros((N, N, 3), np.float32); pesos = np.zeros((N, N), np.float32)
    for v in hoja.vistas:
        if v == 'lado' and not usa_lado: continue
        color, de_cara, se_ve, es_piel, _ = hoja.mira(v, pos, normal, hecho)
        w = de_cara ** potencia * se_ve
        if sin_piel: w = w * (es_piel < 0.1)
        if v == 'lado':
            w = w * 0.9
            fuera = normal[..., 0] * np.sign(pos[..., 0])                      # hacia fuera del cuerpo (1) o hacia dentro (-1)
            w = np.maximum(w, dentro * np.clip(-fuera, 0, 1) ** 2 * hecho * ((es_piel < 0.1) if sin_piel else 1))
            if sin_piel:                                        # y lo que tapan la manga y la mano, como la tela de alrededor
                w = piel.blando(0, 1, cv2.GaussianBlur(w.astype(np.float32), (0, 0), 2.0) / np.maximum(cv2.GaussianBlur((np.abs(normal[..., 0]) ** potencia * hecho).astype(np.float32), (0, 0), 2.0), 1e-3) / 0.5) * w
                w2 = 0.5 * (np.clip(fuera, 0, 1) + np.clip(-fuera, 0, 1) * dentro) ** potencia * hecho * (pos[..., 2] < 1.33); w2 = np.maximum(w2 - w, 0) * (w < 0.5 * w2 + 1e-6)
                suma += hoja.color_detras * w2[..., None]; pesos += w2
        suma += color * w[..., None]; pesos += w
    color = suma / np.maximum(pesos, 1e-6)[..., None]
    fia = np.clip((pesos - 0.01) / 0.04, 0, 1) * hecho                      # de fiar: alguna vista lo ve sin mucho escorzo
    relleno, parte = por_la_malla(co, tv, tuv, N, color, fia)
    textura = fia[..., None] * color + (1 - fia[..., None]) * relleno
    textura, _ = ensancha(textura, hecho, 12)
    return np.clip(textura, 0, 1), float((fia[hecho] > 0.5).mean())

def a_escalon(alfa, banda=7, liso=9):
    """El pelo, en su textura, baja de la coronilla (arriba) hasta donde acaba, columna a columna: sin agujeros dentro
       (los brillos que parecian piel) ni motas sueltas debajo. Junto al borde se respeta lo que dice la hoja."""
    N = alfa.shape[0]
    d = alfa - 0.5
    arriba = np.vstack([np.zeros((1, N), np.float32), np.cumsum(d, 0)])       # lo que suma el pelo por encima de cada fila
    fin = (2 * arriba - arriba[-1]).argmax(0).astype(np.float32)               # hasta que fila hay pelo, en cada columna
    vuelta = np.concatenate([fin[-liso:], fin, fin[:liso]])                    # la textura da la vuelta a la cabeza
    vuelta = np.array([np.median(vuelta[i - liso // 2:i + liso // 2 + 1]) for i in range(liso, liso + N)], np.float32)
    y = np.arange(N, dtype=np.float32)[:, None]
    escalon = np.clip((vuelta[None] - y) / 2 + 0.5, 0, 1)
    return np.where(np.abs(y - vuelta[None]) < banda, alfa, escalon), vuelta

def pinta_pelo(hoja, co, tv, tuv, N, potencia=2.0):
    """El pelo: su color y, ademas, donde lo hay (lo que la hoja ensena como piel, chaqueta o fondo, no es pelo)."""
    pos, normal, hecho, _ = piel.extiende(co.astype(np.float32), sastre.normales(co, tv).astype(np.float32), tv, tuv, N)
    suma = np.zeros((N, N, 4), np.float32); pesos = np.zeros((N, N), np.float32)
    for v in hoja.vistas:
        color, de_cara, se_ve, es_piel, es_pelo = hoja.mira(v, pos, normal, hecho)
        w = np.maximum(de_cara, 0.02) ** potencia * se_ve
        suma += np.dstack([color, es_pelo]) * w[..., None]; pesos += w
    fia = (pesos > 1e-4) & hecho
    rgba = suma / np.maximum(pesos, 1e-6)[..., None]
    rgba, _ = ensancha(rgba, fia, 40)
    rgba[..., 3], fin = a_escalon(rgba[..., 3])
    return np.clip(rgba, 0, 1), fin
