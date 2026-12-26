'use strict';
/* Como se mueve LIV de cuerpo entero. Aqui no se pinta nada: de lo que pasa (en que esta, cuanto
   suena su voz, donde anda el raton) sale, cuadro a cuadro, el giro de cada hueso y el peso de cada
   forma de la cara. Lo pinta ui/cuerpo.js sobre el modelo (ui/liv.glb).

     const a = LivGestos.crea(reposo, {azar, calma, postura, suelo})
     a.paso(dt, {fase, voz, mira, encuadre, ancho})    un cuadro: devuelve {giros, cadera, formas, boca}
     a.gesto(nombre)                                   un gesto suelto: uno de LivGestos.GESTOS
     a.dice(texto, lado)                               lo que va a decir: si pide un gesto, lo hace
     LivGestos.pista(texto, lado)                      que gesto pide una frase (o '')

   `reposo` son los huesos del modelo en su postura de partida: de cada uno, {nombre, local, mundo, sitio,
   pos}: su giro respecto de su padre y en el mundo, donde esta en el mundo y, si se sabe, su posicion
   respecto de su padre. `postura` es la de la hoja de diseno (ui/liv-postura-hoja.json), por si trae los
   dedos; `suelo`, la altura a la que pisa (si no se dice, la del hueso mas bajo). De cada cuadro salen
   `giros` (de cada hueso, su giro respecto de su padre), `cadera` (lo que hay que sumarle a la posicion de
   la cadera, en sus mismas unidades) y `formas` (el peso de cada forma de la cara).

   `lado` dice hacia donde cae lo que ensena la ventana: 1, a la izquierda de ella; -1, a su derecha; 0, a ningun
   lado (y entonces no lo senala).

   Ella mira hacia +Z, con +Y arriba y +X a su izquierda; los giros van en radianes. Las medidas de las
   posturas van en metros de una figura con un brazo de 46,5 cm: se llevan a la talla del modelo, que puede
   venir en metros, en centimetros o con el armazon a escala (todo se mide del propio esqueleto). Los brazos
   se piden como se dirian: donde va la muneca, hacia donde apunta la mano y hacia donde mira la palma, en
   [fuera, arriba, delante] desde el hombro de ese lado; el codo y los giros de cada hueso salen solos. Asi
   un gesto nuevo es una funcion corta en GESTOS, y sirve para cualquier modelo con los huesos de Mixamo.

   Las capas, de abajo arriba: la postura (el peso en los pies, la respiracion), la cabeza y la mirada
   (los ojos llegan antes, la cabeza los sigue con su peso), la cara (parpadeo, expresion, labios), los
   brazos de lo que esta haciendo (reposo, hablar, pensar) y, encima, el gesto suelto que se pida.

   Los gestos se hacen donde se vean. `encuadre` dice cuanto se ve de ella (de 0, el rostro, a 1, entera) y
   `ancho`, cuanto se ve a cada lado de ella a la altura de los hombros (en las medidas del mundo): la mano
   que saluda o senala no sale del cuadro, y si se la ve tan de cerca que no cabria, el gesto se queda en la
   cara y la cabeza (y al pensar no se lleva la mano a la barbilla: asomaria cortada por el borde).

   Es una asistente, no un dibujo animado: los gestos son cortos y contenidos, al hablar las manos no
   suben del pecho, y casi siempre te mira a ti. */
const LivGestos = (() => {

/* ---------- cuentas ---------- */
const suma = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const resta = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const por = (a, k) => [a[0]*k, a[1]*k, a[2]*k];
const punto = (a, b) => a[0]*b[0] + a[1]*b[1] + a[2]*b[2];
const cruz = (a, b) => [a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0]];
const largo = a => Math.hypot(a[0], a[1], a[2]);
const uno = a => { const l = largo(a); return l > 1e-9 ? [a[0]/l, a[1]/l, a[2]/l] : [0, 1, 0]; };
const tope = (v, a, b) => Math.max(a, Math.min(b, v));
const blando = k => { k = tope(k, 0, 1); return k*k*(3 - 2*k); };
const entre = (a, b, v) => blando((v - a)/(b - a));
const mezcla = (a, b, k) => a + (b - a)*k;
// los giros, como cuaterniones [x, y, z, w]
const Q0 = [0, 0, 0, 1];
const q_por = (a, b) => [
  a[3]*b[0] + a[0]*b[3] + a[1]*b[2] - a[2]*b[1],
  a[3]*b[1] - a[0]*b[2] + a[1]*b[3] + a[2]*b[0],
  a[3]*b[2] + a[0]*b[1] - a[1]*b[0] + a[2]*b[3],
  a[3]*b[3] - a[0]*b[0] - a[1]*b[1] - a[2]*b[2]];
const q_inv = q => [-q[0], -q[1], -q[2], q[3]];
const q_uno = q => { const l = Math.hypot(q[0], q[1], q[2], q[3]) || 1; return [q[0]/l, q[1]/l, q[2]/l, q[3]/l]; };
const q_eje = (eje, ang) => { const s = Math.sin(ang/2); return [eje[0]*s, eje[1]*s, eje[2]*s, Math.cos(ang/2)]; };
function q_gira(q, v){                                 // el vector v, girado
  const [x, y, z, w] = q;
  const tx = 2*(y*v[2] - z*v[1]), ty = 2*(z*v[0] - x*v[2]), tz = 2*(x*v[1] - y*v[0]);
  return [v[0] + w*tx + y*tz - z*ty, v[1] + w*ty + z*tx - x*tz, v[2] + w*tz + x*ty - y*tx];
}
function q_entre(a, b, k){                             // de un giro a otro, por el camino corto
  if(k <= 0) return a;
  if(k >= 1) return b;
  let c = a[0]*b[0] + a[1]*b[1] + a[2]*b[2] + a[3]*b[3], s = 1;
  if(c < 0){ c = -c; s = -1; }
  let ka = 1 - k, kb = k;
  if(c < .9995){ const o = Math.acos(c), so = Math.sin(o); ka = Math.sin((1 - k)*o)/so; kb = Math.sin(k*o)/so; }
  return q_uno([a[0]*ka + b[0]*kb*s, a[1]*ka + b[1]*kb*s, a[2]*ka + b[2]*kb*s, a[3]*ka + b[3]*kb*s]);
}
function q_de_a(u, v){                                 // el giro mas corto que lleva u a v
  const c = punto(u, v);
  if(c < -.99999){ const e = uno(Math.abs(u[0]) < .9 ? cruz(u, [1, 0, 0]) : cruz(u, [0, 1, 0])); return [e[0], e[1], e[2], 0]; }
  const e = cruz(u, v);
  return q_uno([e[0], e[1], e[2], 1 + c]);
}
function q_bases(a0, b0, a1, b1){                      // el giro que lleva el par (a0, b0) al par (a1, b1)
  const base = (a, b) => {
    const e1 = uno(a); let e3 = cruz(e1, b);
    if(largo(e3) < 1e-5) e3 = cruz(e1, Math.abs(e1[1]) < .9 ? [0, 1, 0] : [1, 0, 0]);
    e3 = uno(e3);
    return [e1, cruz(e3, e1), e3];
  };
  const m0 = base(a0, b0), m1 = base(a1, b1), r = [[0, 0, 0], [0, 0, 0], [0, 0, 0]];
  for(let i = 0; i < 3; i++) for(let j = 0; j < 3; j++) for(let k = 0; k < 3; k++) r[i][j] += m1[k][i]*m0[k][j];
  const tr = r[0][0] + r[1][1] + r[2][2];
  let q;
  if(tr > 0){ const s = Math.sqrt(tr + 1)*2; q = [(r[2][1] - r[1][2])/s, (r[0][2] - r[2][0])/s, (r[1][0] - r[0][1])/s, s/4]; }
  else if(r[0][0] > r[1][1] && r[0][0] > r[2][2]){ const s = Math.sqrt(1 + r[0][0] - r[1][1] - r[2][2])*2; q = [s/4, (r[0][1] + r[1][0])/s, (r[0][2] + r[2][0])/s, (r[2][1] - r[1][2])/s]; }
  else if(r[1][1] > r[2][2]){ const s = Math.sqrt(1 + r[1][1] - r[0][0] - r[2][2])*2; q = [(r[0][1] + r[1][0])/s, s/4, (r[1][2] + r[2][1])/s, (r[0][2] - r[2][0])/s]; }
  else { const s = Math.sqrt(1 + r[2][2] - r[0][0] - r[1][1])*2; q = [(r[0][2] + r[2][0])/s, (r[1][2] + r[2][1])/s, s/4, (r[1][0] - r[0][1])/s]; }
  return q_uno(q);
}
const EJE_X = [1, 0, 0], EJE_Y = [0, 1, 0], EJE_Z = [0, 0, 1];
// cabeceo (hacia delante), giro (hacia su izquierda) y ladeo: primero se ladea, luego cabecea, luego gira
const q_gesto = (cabeceo, giro, ladeo) => q_por(q_eje(EJE_Y, giro), q_por(q_eje(EJE_X, cabeceo), q_eje(EJE_Z, ladeo)));

/* ---------- lo que pide una frase ---------- */
// Las tildes cuentan: el si de una condicion (si quieres...) no es el de decir que si, ni el no se de otra cosa (no se lo he
// dicho) es el de no saber. Sin su tilde valen solo si ahi acaba la frase o hay una pausa; donde la tilde no decide, da igual.
const FIN = '(?![\\p{L}\\p{N}])', CORTA = '\\s*(?:[,.;:!?\u2026)\u00bb"]|$)';      // que acabe la palabra; y que ahi haya una pausa
const empieza_por = (...frases) => new RegExp('^[^\\p{L}\\p{N}]*(?:' + frases.join('|') + ')', 'u');
const PISTAS = [
  ['saluda', empieza_por('hola' + FIN, 'buenos d[ií]as', 'buenas tardes', 'buenas noches', 'buenas' + CORTA, 'bienvenid[oa]', 'adi[oó]s',
                         'hasta (?:luego|pronto|ma[nñ]ana|la vista)', 'nos vemos', 'que descanses')],
  ['reverencia', empieza_por('gracias', 'muchas gracias', 'de nada' + FIN, 'no hay de qu[eé]', 'un placer', 'encantada', 'a ti' + FIN)],
  ['encoge', empieza_por('no lo s[eé]' + FIN, 'no sé' + FIN, 'no se' + CORTA, 'no se puede', 'no estoy segura', 'no puedo', 'no he podido', 'no lo encuentro',
                         'no lo he encontrado', 'no encuentro', 'no he encontrado', 'lo siento', 'perdona', 'vaya' + FIN, 'me temo')],
  ['pulgar', empieza_por('hecho' + FIN, 'listo' + FIN, 'ya está' + FIN, 'ya esta' + CORTA, 'perfecto', 'estupendo', 'genial', 'conseguido')],
  ['asiente', empieza_por('sí' + FIN, 'si' + CORTA, 'claro' + FIN, 'por supuesto', 'de acuerdo', 'entendido', 'vale' + FIN, 'exacto', 'eso es' + FIN, 'ahora mismo',
                          'enseguida', 'voy' + FIN)],
  ['niega', empieza_por('no' + FIN, 'qu[eé] va' + FIN, 'para nada', 'en absoluto', 'todav[ií]a no' + FIN, 'a[uú]n no' + FIN)],
  ['senala', empieza_por('mira' + FIN, 'aqu[ií] (?:l[oa]s? )?(?:tienes|est[aá]n?|va)' + FIN, 'ah[ií] (?:l[oa]s? )?(?:tienes|est[aá]n?|va)' + FIN,
                         'te l[oa]s? (?:enseño|muestro|pongo|dejo)' + FIN)],
];
function pista(texto, lado = 0){
  const t = String(texto || '').slice(0, 80).normalize('NFC').toLowerCase();
  for(const [nombre, patron] of PISTAS) if(patron.test(t)) return nombre !== 'senala' ? nombre : lado > 0 ? 'senala_izquierda' : lado < 0 ? 'senala_derecha' : '';
  return '';
}

/* ---------- las posturas de los brazos ----------
   En [fuera, arriba, delante], desde el hombro de ese lado (o desde `desde`: 'barbilla', 'cabeza', 'pecho'...).
   muneca: donde va; codo: hacia donde tira el codo; mano: hacia donde apunta; palma: hacia donde mira;
   dedos, indice y pulgar: cuanto se cierran, de 0 (la mano abierta del modelo) a 1 (el puno); hombro: cuanto
   sube, de 0 a 1; por: la postura por la que pasa de camino, si por el camino corto quedaria mal. */
const REPOSO = {muneca: [.096, -.438, .040], codo: [.35, -.2, -1], mano: [.05, -.98, .15], palma: [-1, 0, -.1], dedos: .15, pulgar: .45};
// Las dos manos bajas, delante del vientre: cada una se mece por su cuenta, y entre las yemas de una y otra quedan siempre unos centimetros.
const HABLA_BAJO = {muneca: [-.018, -.292, .225], codo: [.7, -1, -.6], mano: [-.23, -.02, .97], palma: [-.8, .58, -.15], dedos: .14, pulgar: .3};
const HABLA_ALTO = {muneca: [.03, -.215, .275], codo: [.75, -1, -.45], mano: [-.2, .14, .97], palma: [-.6, .8, 0], dedos: .08, pulgar: .22};
// Pensando: los nudillos de la derecha junto a la barbilla, y el otro brazo cruzado por delante, con la mano bajo ese codo.
const PIENSA = {desde: 'barbilla', muneca: [.036, -.070, .098], codo: [.35, -1, .3], mano: [-.26, .6, -.75], palma: [.1, -.3, -.95], dedos: .7, indice: .55, pulgar: .3};
const PIENSA_APOYO = {muneca: [-.185, -.18, .25], codo: [.8, -1, .5], mano: [-.97, .1, .05], palma: [0, .25, -.97], dedos: .3, pulgar: .3};

// Al saludar, la mano sube (y baja) por delante del hombro, como si doblara el codo: no a un lado, en arco.
const SALUDA_POR = {muneca: [-.02, -.18, .30], codo: [.35, -1, -.3], mano: [-.1, .75, .65], palma: [-.75, .1, .6], dedos: .1};

/* ---------- los gestos sueltos ----------
   Cada uno dice cuanto dura y, para un momento k (de 0 a 1; t, en segundos), que pide: los brazos D e I
   (una postura, como arriba) y cuanto mandan sobre lo que hubiera (peso), lo que suma a la cabeza y al
   torso [cabeceo, giro, ladeo], y las formas de la cara. `c.cerca` dice si se la ve de cerca (1) o entera (0),
   y `c.fuera`, cuanto puede separarse la muneca del hombro, hacia fuera, sin que una mano levantada salga del
   cuadro. Cada gesto le quita ademas lo suyo: lo que inclina la mano hacia fuera, y lo que se la ve mas grande
   por adelantarla hacia la camara. */
const sube_baja = (k, entra, sale) => entre(0, entra, k)*(1 - entre(1 - sale, 1, k));
const GESTOS = {
  // Saluda con la mano derecha: la sube junto a la cara y la mueve de lado a lado.
  saluda: {dura: 2.7, hace(k, t, c){
    const p = sube_baja(k, .2, .24), va = Math.sin(t*13.2)*entre(.12, .3, k)*(1 - entre(.72, .9, k));
    const x = tope(c.fuera - .08, .04, .215);            // con poco sitio a los lados, la mano mas cerca de la cara y el codo mas pegado
    return {peso: p, D: {muneca: [x + va*.022, mezcla(.19, .215, c.cerca), mezcla(.17, .2, c.cerca)], codo: [mezcla(.3, .75, entre(.04, .215, x)), -1, .1],
                         mano: [va*.42 + .06, 1, .08], palma: [0, .05, 1], dedos: .06, por: SALUDA_POR},
            cabeza: [0, 0, -.09*p], formas: {mouthSmileLeft: .5*p, mouthSmileRight: .5*p, cheekSquintLeft: .3*p, cheekSquintRight: .3*p,
                                            browOuterUpLeft: .3*p, browOuterUpRight: .3*p, browInnerUp: .2*p}};
  }},
  // Asiente: dos cabezadas, la segunda mas corta.
  asiente: {dura: .95, hace(k){ return {cabeza: [(1 - Math.cos(k*Math.PI*4))/2*(k < .5 ? .16 : .09), 0, 0]}; }},
  // Niega: la cabeza a un lado y a otro.
  niega: {dura: 1.25, hace(k){
    const p = sube_baja(k, .15, .3);
    return {cabeza: [.02*p, Math.sin(k*Math.PI*3)*.21*p, 0], formas: {browDownLeft: .2*p, browDownRight: .2*p, mouthPressLeft: .3*p, mouthPressRight: .3*p}};
  }},
  // Se encoge de hombros: los sube, abre las manos hacia arriba y ladea la cabeza.
  encoge: {dura: 1.9, hace(k, t, c){
    const p = sube_baja(k, .22, .3), brazo = {muneca: [tope(c.fuera - .08, .04, .135), -.262, .2], codo: [.55, -1, -.35], mano: [.5, .12, .86], palma: [.1, 1, .12], dedos: .12, hombro: 1};
    return {peso: p, D: brazo, I: brazo, cabeza: [.03*p, 0, .11*p], torso: [-.02*p, 0, 0],
            formas: {browInnerUp: .55*p, browOuterUpLeft: .3*p, browOuterUpRight: .3*p, mouthShrugLower: .45*p, mouthFrownLeft: .18*p, mouthFrownRight: .18*p}};
  }},
  // El pulgar hacia arriba, con la derecha.
  pulgar: {dura: 2, hace(k, t, c){
    const p = sube_baja(k, .2, .25);
    return {peso: p, D: {muneca: [.05, mezcla(-.115, -.02, c.cerca), .3 + Math.sin(k*Math.PI)*.025], codo: [.75, -1, -.1], mano: [-.05, .22, .97], palma: [-1, 0, 0],
                         dedos: 1, pulgar: -.2},
            cabeza: [.05*p, 0, -.05*p], formas: {mouthSmileLeft: .45*p, mouthSmileRight: .45*p, cheekSquintLeft: .25*p, cheekSquintRight: .25*p}};
  }},
  // Senala a un lado con la mano de ese lado, sin estirar el brazo: el codo junto al cuerpo; la cabeza acompana.
  senala_izquierda: {dura: 2.2, hace(k, t, c){ return senala(k, 'I', 1, c); }},
  senala_derecha: {dura: 2.2, hace(k, t, c){ return senala(k, 'D', -1, c); }},
  // Una reverencia corta: inclina el torso y la cabeza.
  reverencia: {dura: 1.7, hace(k){
    const p = sube_baja(k, .3, .35);
    return {torso: [.2*p, 0, 0], cabeza: [.14*p, 0, 0], formas: {eyeBlinkLeft: .5*p, eyeBlinkRight: .5*p, mouthSmileLeft: .3*p, mouthSmileRight: .3*p}};
  }},
};
function senala(k, lado, signo, c){
  /* El antebrazo sube y se abre hacia ese lado, con el codo junto al cuerpo: si fuera hacia delante se veria de punta, y la
     mano pareceria salir del codo. Con poco sitio a los lados, la mano va mas alta y apunta menos de lado: no se dobla de mas. */
  const p = sube_baja(k, .22, .28), x = tope(c.fuera - .10, 0, .2), abre = entre(0, .2, x);
  return {peso: p, [lado]: {muneca: [x, mezcla(-.11, -.15, abre), .17], codo: [.12, -1, -.35], mano: [mezcla(.66, .84, abre), mezcla(.34, .16, abre), mezcla(.67, .5, abre)], palma: [.1, -.75, .65],
                            dedos: .9, indice: 0, pulgar: .55},
          cabeza: [0, signo*.3*p, 0], torso: [0, signo*.08*p, 0]};
}

const DEDOS = ['Thumb', 'Index', 'Middle', 'Ring', 'Pinky'];
const HACEN_FALTA = ['Hips', 'Spine', 'Spine1', 'Spine2', 'Neck', 'Head'].concat(
  ...['Left', 'Right'].map(l => ['Shoulder', 'Arm', 'ForeArm', 'Hand', 'HandMiddle1', 'HandIndex1', 'HandPinky1'].map(h => l + h)));
const GIRO = .50, CABECEO = .24, LADEO = .13;       // radianes de la cabeza con el gesto al maximo
const DURA_PARPADO = .34, SUELO = .07;
const MANO = .09;                                   // lo que ocupa una mano levantada, de la muneca hacia fuera
const SUBE_ACENTO = .11;                            // segundos que tarda en llegar el golpe de mano de una silaba fuerte
const LLEGA = {piensa: 2, sube: 3.4, baja: 2.6};    // lo deprisa que se va a una postura de brazos (la mano a la barbilla, sin prisa) y se vuelve
const DESCANSA = 1.5;                               // segundos, desde que acaba un gesto, en los que lo que dice no le pide otro
const SE_OYE = .035, AGUANTA = 1.1;                 // desde que nivel suena su voz, y los segundos que aguanta las manos en alto cuando calla: entre frases no las baja
const TE_OYO = 1;                                   // segundos oyendo para que, al acabar, asienta: menos es una pausa suya mientras habla, no algo que le hayas dicho
const DESCANSAN = 1.2;                              // y los que, una vez que las baja, las deja abajo aunque la voz vuelva
const PORTE = 3.6;                                  // lo deprisa que el torso va a la postura de cada fase (echarse hacia delante al oir, girarse al pensar)
const CODO = .66, MUNECA = 1.05;                    // lo que mas cierra el codo (el angulo que queda entre brazo y antebrazo) y lo que mas dobla la muneca
const ABANICO = .04, JUNTOS = .75;                  // con la mano suelta, cada dedo algo mas cerrado que el anterior, y casi juntos
// Las vocales y las consonantes de una frase cualquiera en espanol, por lo que se ven en la boca y cuanto salen. De
// cada vocal: su forma, lo que sale, cuanto pesa su forma con la boca abierta del todo y cuanto baja con ella la mandibula
// (la forma sola apenas separa los labios: de lejos no se la veria hablar).
const VOCALES = [['viseme_aa', .30, .78, .36], ['viseme_E', .29, .85, .26], ['viseme_O', .20, .9, .26], ['viseme_I', .13, .85, .14], ['viseme_U', .08, .85, .12]];
const CONSONANTES = [['', .24], ['viseme_DD', .17], ['viseme_SS', .13], ['viseme_nn', .13], ['viseme_RR', .09], ['viseme_PP', .11], ['viseme_kk', .08],
                     ['viseme_FF', .02], ['viseme_TH', .02], ['viseme_CH', .01]];
const LABIOS = ['jawOpen', ...VOCALES.map(v => v[0]), ...CONSONANTES.map(c => c[0]).filter(Boolean)];
// Todas las formas de la cara que pueden salir de aqui: el modelo ha de traerlas (lo miran las pruebas).
const FORMAS = LABIOS.concat(['eyeBlinkLeft', 'eyeBlinkRight', 'eyeSquintLeft', 'eyeSquintRight',
  'eyeLookInLeft', 'eyeLookOutLeft', 'eyeLookUpLeft', 'eyeLookDownLeft', 'eyeLookInRight', 'eyeLookOutRight', 'eyeLookUpRight', 'eyeLookDownRight',
  'browInnerUp', 'browOuterUpLeft', 'browOuterUpRight', 'browDownLeft', 'browDownRight', 'cheekSquintLeft', 'cheekSquintRight',
  'mouthSmileLeft', 'mouthSmileRight', 'mouthPressLeft', 'mouthPressRight', 'mouthFrownLeft', 'mouthFrownRight', 'mouthShrugLower', 'mouthLeft']);

function crea(reposo, opciones = {}){
  const azar = opciones.azar || Math.random, calma = !!opciones.calma, hoja = opciones.postura || null;
  const H = {};
  for(const h of reposo || []) H[h.nombre] = h;
  if(HACEN_FALTA.some(n => !H[n])) return null;       // no es un esqueleto de los que sabe mover
  const elige = lista => { let r = azar(); for(const x of lista){ r -= x[1]; if(r <= 0) return x; } return lista[0]; };
  // Un giro dicho en los ejes de ella, puesto en un hueso que cuelga de su padre: lo arrastra lo de arriba.
  const sobre = (n, D) => q_por(H[n].local, q_por(q_inv(H[n].mundo), q_por(D, H[n].mundo)));

  /* ---------- los brazos, medidos en reposo ---------- */
  const brazos = {};
  for(const [clave, L, s] of [['I', 'Left', 1], ['D', 'Right', -1]]){
    const sitio = n => H[L + n].sitio;
    const pC = sitio('Shoulder'), pA = sitio('Arm'), pF = sitio('ForeArm'), pH = sitio('Hand');
    const u0 = uno(resta(pF, pA)), f0 = uno(resta(pH, pF)), h0 = uno(resta(sitio('HandMiddle1'), pH));
    const n0 = por(uno(cruz(resta(sitio('HandIndex1'), pH), resta(sitio('HandPinky1'), pH))), -s);     // hacia donde mira la palma
    const dedos = [], en_la_palma = v => resta(v, por(n0, punto(v, n0)));
    const corazon = H[L + 'HandMiddle2'] ? uno(en_la_palma(resta(sitio('HandMiddle2'), sitio('HandMiddle1')))) : null;
    for(const d of DEDOS){
      const hacia_el_menique = uno(resta(sitio('HandPinky1'), H[L + 'Hand' + d + '1'] ? sitio('Hand' + d + '1') : pH));
      let antes = null;
      for(let j = 1; j <= 3; j++){
        const n = L + 'Hand' + d + j, sig = H[L + 'Hand' + d + (j + 1)];
        if(!H[n]) continue;
        const dir = sig ? uno(resta(sig.sitio, H[n].sitio)) : antes || h0;
        antes = dir;
        // la mano del modelo viene con los dedos abiertos en abanico: cuanto habria que girar este para ponerlo junto al corazon
        let junta = 0;
        if(j === 1 && corazon && d !== 'Thumb' && d !== 'Middle'){ const suyo = uno(en_la_palma(dir)); junta = Math.atan2(punto(cruz(suyo, corazon), n0), punto(suyo, corazon)); }
        dedos.push({n, dedo: d, j, eje: uno(cruz(dir, d === 'Thumb' ? hacia_el_menique : n0)), junta: q_eje(n0, junta), padre: j > 1 ? L + 'Hand' + d + (j - 1) : L + 'Hand',
                    tope: d === 'Thumb' ? [.42, .6, .9][j - 1] : [1.4, 1.75, 1.2][j - 1], mas: Math.max(0, DEDOS.indexOf(d) - 1)*ABANICO});
      }
    }
    brazos[clave] = {L, s, pC, pA, pF, pH, u0, f0, h0, n0, a0: uno(cruz(u0, f0)), l1: largo(resta(pF, pA)), l2: largo(resta(pH, pF)), dedos};
  }

  /* Las medidas del esqueleto. `talla`: cuanto mide ella frente a la figura con la que se midieron las posturas.
     `suyas`: cuantas unidades de las de sus huesos (las de `pos`: en ellas se mueve la cadera) caben en una del
     mundo; no es 1 cuando el armazon viene a escala (los huesos en centimetros y la figura en metros). */
  const talla = (brazos.I.l1 + brazos.I.l2)/.4651;
  const hombros = largo(resta(brazos.I.pA, brazos.D.pA))/2/talla;     // del centro a cada hombro, en las medidas de las posturas
  const tramo = largo(resta(H.Spine.sitio, H.Hips.sitio));
  const suyas = H.Spine.pos && tramo > 1e-9 && largo(H.Spine.pos) > 1e-9 ? largo(H.Spine.pos)/tramo : 1;
  const lleva_cadera = q_por(H.Hips.mundo, q_inv(H.Hips.local));      // como esta girado lo que lleva la cadera
  // Donde apoya: en el suelo, entre los dos pies. El peso va de un pie a otro girando sobre ese punto.
  const suelo = Number.isFinite(opciones.suelo) ? +opciones.suelo : Math.min(...reposo.map(h => h.sitio[1]));
  const pies = ['LeftFoot', 'RightFoot'].filter(n => H[n]).map(n => H[n].sitio);
  const apoyo = pies.length === 2 ? [(pies[0][0] + pies[1][0])/2, suelo, (pies[0][2] + pies[1][2])/2] : [H.Hips.sitio[0], suelo, H.Hips.sitio[2]];
  // La barbilla no tiene hueso: se mide desde los ojos (o, si no los hay, desde la base de la cabeza).
  const ojos = H.LeftEye && H.RightEye ? por(suma(H.LeftEye.sitio, H.RightEye.sitio), .5) : null;
  const barbilla = ojos ? suma(ojos, por([0, -.105, .016], talla)) : suma(H.Head.sitio, por([0, -.067, .094], talla));
  const anclas = {cabeza: H.Head.sitio, pecho: H.Spine2.sitio, cadera: H.Hips.sitio, barbilla};

  /* Los dedos. Cada falange se cierra sobre su eje: 0 es la mano abierta del modelo y 1 el puno; y, al cerrarse,
     los dedos se juntan. En reposo van como en la hoja de diseno, si su postura trae los dedos (de cada hueso,
     lo que gira en el mundo desde la postura de partida); si no los trae (van con la mano, sin giro propio),
     con una curva suave: la mano suelta, los dedos casi juntos y algo mas cerrados hacia el menique. */
  let de_la_hoja = false;
  for(const B of Object.values(brazos)) for(const d of B.dedos){
    const suyo = hoja && hoja[d.n], del_padre = hoja && hoja[d.padre];
    d.hoja = suyo && del_padre ? q_uno(q_por(q_inv(del_padre), suyo)) : null;
    if(d.hoja && Math.abs(d.hoja[3]) < Math.cos(.0175)) de_la_hoja = true;       // alguno gira por su cuenta mas de dos grados
  }
  for(const B of Object.values(brazos)) for(const d of B.dedos){
    // lo cerrado que va en reposo, y como queda entonces y en el puno
    d.c0 = d.dedo === 'Thumb' ? (REPOSO.pulgar === undefined ? REPOSO.dedos*.5 : REPOSO.pulgar) : REPOSO.dedos + (d.dedo === 'Index' ? 0 : d.mas);
    d.reposo = de_la_hoja ? d.hoja || Q0 : q_por(q_entre(Q0, d.junta, JUNTOS), q_eje(d.eje, d.c0*d.tope));
    d.puno = q_por(d.junta, q_eje(d.eje, d.tope));
  }
  function falange(d, cierra){
    if(cierra <= 0) return q_eje(d.eje, cierra*d.tope);                         // mas abierta que la mano del modelo
    if(cierra <= d.c0) return q_entre(Q0, d.reposo, cierra/d.c0);
    return q_entre(d.reposo, d.puno, (cierra - d.c0)/(1 - d.c0));
  }

  /* Una postura de brazo, resuelta: los giros del hombro, el brazo, el antebrazo y la mano. */
  function resuelve(B, e){
    const s = B.s, lado = v => [v[0]*s, v[1], v[2]];
    // lo mas cerca del hombro que llega la muneca: el codo no cierra mas de lo que cierra un codo
    const corto = Math.sqrt(B.l1*B.l1 + B.l2*B.l2 - 2*B.l1*B.l2*Math.cos(CODO));
    let u, f, Dc = Q0, sube = 0;
    for(let vuelta = 0; vuelta < 2; vuelta++){
      const S = vuelta ? suma(B.pC, q_gira(Dc, resta(B.pA, B.pC))) : B.pA;
      if(e.muneca){
        const ancla = e.desde && anclas[e.desde] || B.pA, T = suma(ancla, por(lado(e.muneca), talla));
        const st = resta(T, S), d = tope(largo(st), corto, (B.l1 + B.l2)*.9985), dir = uno(st);
        const a = (B.l1*B.l1 - B.l2*B.l2 + d*d)/(2*d), alto = Math.sqrt(Math.max(0, B.l1*B.l1 - a*a));
        let polo = lado(e.codo || [.3, -1, -.4]);
        polo = resta(polo, por(dir, punto(polo, dir)));
        if(largo(polo) < 1e-4) polo = cruz(dir, EJE_X);
        const E = suma(suma(S, por(dir, a)), por(uno(polo), alto));
        u = uno(resta(E, S)); f = uno(resta(suma(S, por(dir, d)), E));
      } else { u = uno(lado(e.brazo)); f = uno(lado(e.antebrazo)); }
      // El hombro acompana: sube al levantar el brazo, y cuando se encoge.
      sube = tope((u[1] + .25)*.42, 0, .4) + (e.hombro || 0)*.24;
      Dc = q_eje(EJE_Z, s*sube);
    }
    // El brazo: su eje del codo es el que dobla hacia donde va el antebrazo.
    const sin_doblar = q_gira(q_de_a(B.u0, u), B.a0);
    const eje = uno(suma(cruz(u, f), por(sin_doblar, .06)));
    const Du = q_bases(B.u0, B.a0, u, eje);
    // El antebrazo: dobla el codo y gira, a medias, hacia donde tiene que mirar la palma.
    let Df = q_por(q_de_a(q_gira(Du, B.f0), f), Du);
    let h = uno(e.mano ? lado(e.mano) : q_gira(Df, B.h0));
    // La muneca dobla hasta donde dobla: si se le pide mas, la mano se queda en su tope.
    if(punto(h, f) < Math.cos(MUNECA)){ const fuera = uno(resta(h, por(f, punto(h, f)))); h = suma(por(f, Math.cos(MUNECA)), por(fuera, Math.sin(MUNECA))); }
    const palma = e.palma ? lado(e.palma) : q_gira(Df, B.n0);
    const plano = v => uno(resta(v, por(f, punto(v, f))));
    const de = plano(q_gira(Df, B.n0)), a_ = plano(palma);
    const torsion = Math.atan2(punto(cruz(de, a_), f), punto(de, a_));
    Df = q_por(q_eje(f, torsion*.6), Df);
    const Dm = q_bases(B.h0, B.n0, h, palma);
    const W = n => H[B.L + n].mundo;
    const Wc = q_por(Dc, W('Shoulder')), Wa = q_por(Du, W('Arm')), Wf = q_por(Df, W('ForeArm')), Wm = q_por(Dm, W('Hand'));
    return {Shoulder: sobre(B.L + 'Shoulder', Dc), Arm: q_por(q_inv(Wc), Wa), ForeArm: q_por(q_inv(Wa), Wf), Hand: q_por(q_inv(Wf), Wm),
            dedos: e.dedos === undefined ? REPOSO.dedos : e.dedos, indice: e.indice === undefined ? null : e.indice, pulgar: e.pulgar === undefined ? null : e.pulgar};
  }
  function mezcla_brazo(a, b, k){
    if(k <= .0005) return a;
    const r = {dedos: mezcla(a.dedos, b.dedos, k),
               indice: mezcla(a.indice === null ? a.dedos : a.indice, b.indice === null ? b.dedos : b.indice, k),
               pulgar: mezcla(a.pulgar === null ? a.dedos*.5 : a.pulgar, b.pulgar === null ? b.dedos*.5 : b.pulgar, k)};
    for(const n of ['Shoulder', 'Arm', 'ForeArm', 'Hand']) r[n] = q_entre(a[n], b[n], k);
    return r;
  }
  // De como esta el brazo a la postura de un gesto. Por el camino corto la mano sale a un lado en arco (y, de medio
  // cuerpo, se sale de lo que se ve): si la postura dice por donde pasar (`por`), el camino se curva hacia alli.
  function lleva_brazo(B, b, e, k){
    const llega = resuelve(B, e);
    if(!e.por) return mezcla_brazo(b, llega, k);
    const paso = resuelve(B, e.por);
    return mezcla_brazo(mezcla_brazo(b, paso, k), mezcla_brazo(paso, llega, k), k);
  }
  const mueve = (e, dm) => Object.assign({}, e, {muneca: suma(e.muneca, dm)});

  /* ---------- lo que cambia de un cuadro a otro ---------- */
  let t = 0, ritmo = 1, fase = 'espera', fase_antes = 'espera', fuerza = 0, suave = 0, desde_fase = 0, sono = -9;
  const hacia = f => 1 - Math.pow(1 - f, ritmo);
  const cabeza = {giro: 0, cabeceo: 0, ladeo: 0, ojos: 0, ojos_y: 0, vg: 0, vc: 0, vl: 0};
  const porte = {cabeceo: 0, giro: 0, vc: 0, vg: 0};  // como lleva el torso
  let atiende = {giro: 0, cabeceo: 0}, atiende_hasta = 0, aparte = false, clavada = null, mira_antes = 0, tic = {x: 0, y: 0, hasta: 0};
  let cabezada = -1, cabezada_prox = 3;
  let prox_parpado = 2.5, cierre = -1;
  let boca = 0, techo = .3, media = 0, cerrada = true, silaba = {desde: 0, hasta: 0, abre: 0, vocal: VOCALES[0], consonante: ''};
  let acento = 0, marca = {desde: -9, base: 0}, charla = {modo: 0, hasta: 0}, pesos = {bajoD: 0, bajoI: 0, altoD: 0, altoI: 0, piensa: 0};
  let actual = null, ultimo_gesto = -9, entiende = -9, expresion = {}, respira = 1;
  const labios = {}, quiere_labios = {};
  const formas = {}, giros = {}, cadera = [0, 0, 0], salida = {giros, cadera, formas, boca: 0};

  function curva_parpado(k){                           // cierra deprisa, se queda un instante y abre mas despacio
    if(k <= 0 || k >= 1) return 0;
    if(k < .3) return blando(k/.3);
    if(k < .4) return 1;
    return 1 - blando((k - .4)/.6);
  }
  function parpadeo(){
    if(cierre < 0 && t > prox_parpado){ cierre = t; prox_parpado = t + (azar() < .06 ? .9 : 3.2 + azar()*4.6); }
    if(cierre < 0) return 0;
    const k = (t - cierre)/DURA_PARPADO;
    if(k >= 1){ cierre = -1; return 0; }
    return curva_parpado(k);
  }

  /* La boca. Cuanto abre lo dice el compas de silabas de ui/cara.js (el nivel de la voz dice cuando se
     mueve; como, no: no baja entre silabas). Aqui cada silaba lleva ademas su vocal y su consonante. */
  function apertura(dt){
    if(fase !== 'habla'){ cerrada = true; return 0; }
    techo = Math.max(SUELO, fuerza, techo*(1 - dt*.25));
    media += (fuerza - media)*Math.min(1, dt/.2);
    if(fuerza < techo*.14 || fuerza < media*.5){ cerrada = true; return 0; }
    if(cerrada || t >= silaba.hasta){
      const calla = !cerrada && azar() < .1;
      silaba = {desde: t, hasta: t + (calla ? .12 + azar()*.10 : .17 + azar()*.10), abre: calla ? 0 : .6 + azar()*.4,
                vocal: elige(VOCALES), consonante: elige(CONSONANTES)[0]};
      if(silaba.abre > .86 && fuerza > media*1.05) marca = {desde: t, base: acento};      // una silaba fuerte: la marca con las manos y las cejas
      cerrada = false;
    }
    const k = (t - silaba.desde)/(silaba.hasta - silaba.desde);
    return k > .74 ? 0 : Math.min(1, (.65 + .35*fuerza/techo)*silaba.abre*Math.sin(Math.PI*k/.74)*1.3);
  }

  /* La cabeza y la mirada: lo mismo que hace el retrato (ui/cara.js), con el cuello de verdad. */
  function mueve_cabeza(dt, mira){
    let giro, cabeceo, ladeo, brio = 5;
    if(fase === 'oye'){
      giro = 0; cabeceo = .28; ladeo = .55;
      if(!calma && cabezada < 0 && t > cabezada_prox){ cabezada = 0; cabezada_prox = t + 2.2 + azar()*2.5; }
    } else if(fase === 'piensa'){
      giro = -.42; cabeceo = -.38; ladeo = -.3; brio = 3.8;
    } else if(fase === 'habla' && calma){
      giro = 0; cabeceo = .05; ladeo = 0;
    } else if(fase === 'habla'){
      giro = Math.sin(t*.83)*.26 + Math.sin(t*1.9)*.09;
      cabeceo = .05 + (suave - .3)*.5 + Math.sin(t*1.31)*.08 - acento*.12; ladeo = Math.sin(t*.57)*.35; brio = 7;
    } else {
      // En espera esta contigo; de vez en cuando mira un momento a un lado, y vuelve.
      if(t > atiende_hasta){
        aparte = !calma && !aparte && azar() < .3;
        atiende = calma ? {giro: 0, cabeceo: 0} : aparte ? {giro: (azar() < .5 ? -1 : 1)*(.3 + azar()*.3), cabeceo: (azar() - .5)*.3}
                : {giro: (azar() - .5)*.16, cabeceo: (azar() - .5)*.14};
        atiende_hasta = t + (aparte ? 1.2 + azar()*1.6 : 3 + azar()*4);
      }
      giro = atiende.giro; cabeceo = atiende.cabeceo; ladeo = 0; brio = 4.2;
    }
    giro += mira.x*.5; cabeceo += mira.y*.3;
    if(!calma){ giro += Math.sin(t*.37)*.035 + Math.sin(t*.91 + 1)*.02; cabeceo += Math.sin(t*.29 + 2)*.04; ladeo += Math.sin(t*.23 + 4)*.10; }
    if(Math.abs(giro - mira_antes) > .45 && cierre < 0) cierre = t;      // un cambio grande de mirada: parpadea
    mira_antes = giro;
    let empuje = 0;
    if(cabezada >= 0){ cabezada += dt; const k = cabezada/.7; if(k >= 1 || fase !== 'oye') cabezada = -1; else { empuje += Math.sin(k*Math.PI)*.28; brio = 8; } }
    const mira_giro = tope(giro, -1.15, 1.15), mira_cab = tope(cabeceo, -1.1, 1.1);
    const a_giro = mira_giro*.86, a_cab = mira_cab*.86 + empuje, a_lad = ladeo - cabeza.giro*.22;
    if(clavada){ Object.assign(cabeza, clavada, {vg: 0, vc: 0, vl: 0}); return; }
    cabeza.vg += ((a_giro - cabeza.giro)*brio*brio - cabeza.vg*2*brio)*dt; cabeza.giro += cabeza.vg*dt;
    cabeza.vc += ((a_cab - cabeza.cabeceo)*brio*brio - cabeza.vc*2*brio)*dt; cabeza.cabeceo += cabeza.vc*dt;
    cabeza.vl += ((a_lad - cabeza.ladeo)*16 - cabeza.vl*8)*dt; cabeza.ladeo += cabeza.vl*dt;
    if(t > tic.hasta) tic = calma || azar() < .5 ? {x: 0, y: 0, hasta: t + .8 + azar()*2}
                                                  : {x: (azar() - .5)*.4, y: (azar() - .5)*.3, hasta: t + .25 + azar()*.6};
    let ox, oy;
    if(fase === 'oye' || fase === 'habla'){
      // Te mira a ti: lo que la cabeza se aparta, lo deshacen los ojos.
      ox = -cabeza.giro*GIRO/.5 + mira.x*.25 + tic.x*.4; oy = -(cabeza.cabeceo - empuje)*CABECEO/.42 + mira.y*.2 + tic.y*.4;
    } else {
      ox = (mira_giro - cabeza.giro)*1.7 + tic.x + (fase === 'piensa' ? -.3 : 0);
      oy = (mira_cab - (cabeza.cabeceo - empuje))*1.4 + tic.y + (fase === 'piensa' ? -.55 : 0);
    }
    cabeza.ojos += (tope(ox, -1, 1) - cabeza.ojos)*hacia(.42); cabeza.ojos_y += (tope(oy, -1, 1) - cabeza.ojos_y)*hacia(.42);
  }

  const haciendo_que_si = () => t - entiende < GESTOS.asiente.dura;     // el asentir de cuando acaba de oirte
  function gesto(nombre){
    if(!GESTOS[nombre] || actual) return false;
    actual = {nombre, t0: t, dura: GESTOS[nombre].dura};
    return true;
  }

  function paso(dt, entrada = {}){
    dt = tope(+dt || 0, 0, .1);
    ritmo = dt/.016; t += dt;
    fase = entrada.fase || 'espera';
    fuerza = tope(+entrada.voz || 0, 0, 1);
    const mira = entrada.mira || {x: 0, y: 0}, cerca = 1 - tope(entrada.encuadre === undefined ? 0 : +entrada.encuadre, 0, 1);
    // cuanto puede separarse la muneca del hombro sin que la mano salga de lo que se ve (si no se dice cuanto se ve, de sobra)
    const fuera = Number.isFinite(entrada.ancho) ? entrada.ancho/talla - hombros - MANO : 1;
    const cabe = entre(0, .05, fuera);                                  // de 0 a 1: si las manos en alto caben en lo que se ve
    suave += (fuerza - suave)*hacia(.16);
    // El acento de una silaba fuerte: sube en una decima de segundo (un golpe de mano no es un salto) y se va apagando.
    const hace = t - marca.desde;
    acento = hace < SUBE_ACENTO ? marca.base + (1 - marca.base)*blando(hace/SUBE_ACENTO) : Math.exp(-(hace - SUBE_ACENTO)*6);
    if(fase !== fase_antes){
      // Te ha entendido: asiente. Es cosa de la cabeza y va por su lado: no le quita el sitio al gesto que pida lo que conteste.
      if(fase_antes === 'oye' && fase !== 'espera' && !calma && t - desde_fase > TE_OYO) entiende = t;
      desde_fase = t; fase_antes = fase;
    }
    if(fase === 'habla' && suave >= SE_OYE) sono = t;                   // (oyendo, lo que suena es la voz de quien le habla)
    mueve_cabeza(dt, mira);

    /* --- el gesto suelto --- */
    let g = null;
    if(actual){
      const k = (t - actual.t0)/actual.dura;
      if(k >= 1){ actual = null; ultimo_gesto = t; } else g = GESTOS[actual.nombre].hace(k, t - actual.t0, {cerca, fuera});
      // tan de cerca que la mano no cabria en lo que se ve: los brazos no hacen el gesto (asomaria a medias por el borde)
      if(g && g.peso) g.peso *= cabe;
    }

    const asiente = haciendo_que_si() ? GESTOS.asiente.hace((t - entiende)/GESTOS.asiente.dura).cabeza : null;

    /* --- la postura: el peso de un pie a otro, y la respiracion --- */
    const vaiven = calma ? 0 : .010*Math.sin(t*.52) + .004*Math.sin(t*1.13 + 1.3), balanceo = calma ? 0 : .005*Math.sin(t*.41 + .7);
    respira += ((fase === 'habla' ? 1.5 : 1) - respira)*hacia(.02);
    const aire = Math.sin(t*1.55)*respira;                              // de -1 (sin aire) a 1 (lleno)
    // Al oir se echa un poco hacia delante, al pensar se gira y al hablar el torso acompana a la cabeza: de lo uno a lo otro va, no salta.
    const quiere_cab = fase === 'oye' ? .045 : 0, quiere_giro = fase === 'habla' ? cabeza.giro*GIRO*.18 : fase === 'piensa' ? -.05 : 0;
    porte.vc += ((quiere_cab - porte.cabeceo)*PORTE*PORTE - porte.vc*2*PORTE)*dt; porte.cabeceo += porte.vc*dt;
    porte.vg += ((quiere_giro - porte.giro)*PORTE*PORTE - porte.vg*2*PORTE)*dt; porte.giro += porte.vg*dt;
    const torso = [porte.cabeceo + balanceo*-.8, porte.giro, -vaiven*.8];
    if(g && g.torso) for(let i = 0; i < 3; i++) torso[i] += g.torso[i];
    // La cadera gira sobre el apoyo y, con ella, todo lo de arriba. Lo que se desplaza va en los ejes y en las unidades de quien la lleva.
    const Dr = q_gesto(balanceo, 0, vaiven), ph = H.Hips.sitio;
    const va = q_gira(q_inv(lleva_cadera), resta(suma(apoyo, q_gira(Dr, resta(ph, apoyo))), ph));
    cadera[0] = va[0]*suyas; cadera[1] = va[1]*suyas; cadera[2] = va[2]*suyas;
    giros.Hips = q_por(q_inv(lleva_cadera), q_por(Dr, H.Hips.mundo));
    for(const pie of ['LeftFoot', 'RightFoot']) if(H[pie]) giros[pie] = sobre(pie, q_inv(Dr));      // los pies, planos en el suelo
    const reparto = {Spine: .3, Spine1: .35, Spine2: .35};
    for(const n in reparto){
      const k = reparto[n], pecho = n === 'Spine' ? 0 : -aire*.012;
      giros[n] = sobre(n, q_gesto(torso[0]*k + pecho, torso[1]*k, torso[2]*k));
    }

    /* --- la cabeza sobre el cuello --- */
    const gc = (g && g.cabeza || [0, 0, 0]).map((x, i) => x + (asiente ? asiente[i] : 0));
    const cab = [cabeza.cabeceo*CABECEO + gc[0] + aire*.006, cabeza.giro*GIRO + gc[1], cabeza.ladeo*LADEO + gc[2]];
    const Dn = q_gesto(cab[0]*.4, cab[1]*.4, cab[2]*.4), Dh = q_gesto(cab[0]*.6, cab[1]*.6, cab[2]*.6);
    giros.Neck = sobre('Neck', Dn);
    giros.Head = sobre('Head', Dh);
    // la barbilla, alli donde la deja la cabeza: la mano que piensa va con ella
    anclas.barbilla = suma(suma(H.Neck.sitio, q_gira(Dn, resta(H.Head.sitio, H.Neck.sitio))), q_gira(q_por(Dn, Dh), resta(barbilla, H.Head.sitio)));

    /* --- los brazos: el reposo, lo que hace al hablar o al pensar, y encima el gesto --- */
    // En la conversacion fluida una pausa suya algo larga pasa por oir: mientras aguanta, las manos siguen donde estaban.
    const calla = calma || (fase !== 'habla' && fase !== 'oye') || t - sono > AGUANTA;
    if(calla){
      if(charla.modo) charla = {modo: 0, hasta: t + DESCANSAN};          // ya las baja: si la voz vuelve enseguida, acaban de bajar
      else if(fase !== 'habla') charla.hasta = Math.max(charla.hasta, t + .4);
    } else if(fase === 'habla' && t > charla.hasta && suave >= SE_OYE){
      const r = azar(); charla = {modo: r < .34 ? 0 : r < .66 ? 1 : r < .86 ? 2 : 3, hasta: t + 1.6 + azar()*2.6};
    }
    const quiere = {bajoD: !calla && charla.modo === 1 ? 1 : 0, bajoI: !calla && (charla.modo === 1 || charla.modo === 2) ? 1 : 0,
                    altoD: !calla && charla.modo === 2 ? 1 : 0, altoI: !calla && charla.modo === 3 ? 1 : 0,
                    piensa: fase === 'piensa' && t - desde_fase > 1.6 && !calma ? cabe : 0};
    if(charla.modo === 3 && !calla) quiere.bajoD = .6;
    for(const n in pesos){
      pesos[n] += (quiere[n] - pesos[n])*(1 - Math.exp(-dt*(n === 'piensa' ? LLEGA.piensa : quiere[n] > pesos[n] ? LLEGA.sube : LLEGA.baja)));
      if(!quiere[n] && pesos[n] < .001) pesos[n] = 0;                    // de lo que ya no hace no queda ni rastro
    }
    for(const clave of ['D', 'I']){
      const B = brazos[clave], fase_b = clave === 'D' ? 0 : 1.7;
      // nunca del todo quietos: los brazos cuelgan y se mecen un poco con la respiracion
      const mece = calma ? [0, 0, 0] : [Math.sin(t*.45 + fase_b)*.004 - aire*.002, aire*.003, Math.sin(t*.33 + fase_b*2)*.006];
      let b = resuelve(B, Object.assign({}, mueve(REPOSO, mece), {hombro: aire*.07}));
      const deriva = [Math.sin(t*1.1 + fase_b)*.012, Math.sin(t*1.7 + fase_b*1.3)*.012 - acento*.022, Math.sin(t*.9 + fase_b*.7)*.012 + acento*.018];
      if(pesos['bajo' + clave] > .001) b = mezcla_brazo(b, resuelve(B, Object.assign(mueve(HABLA_BAJO, deriva), {dedos: HABLA_BAJO.dedos - acento*.06})), blando(pesos['bajo' + clave]));
      if(pesos['alto' + clave] > .001) b = mezcla_brazo(b, resuelve(B, Object.assign(mueve(HABLA_ALTO, deriva), {dedos: HABLA_ALTO.dedos - acento*.05})), blando(pesos['alto' + clave]));
      if(pesos.piensa > .001) b = mezcla_brazo(b, resuelve(B, clave === 'D' ? PIENSA : PIENSA_APOYO), blando(pesos.piensa));
      if(g && g[clave] && g.peso > .001) b = lleva_brazo(B, b, g[clave], g.peso);
      for(const n of ['Shoulder', 'Arm', 'ForeArm', 'Hand']) giros[B.L + n] = b[n];
      const indice = b.indice === null ? b.dedos : b.indice, pulgar = b.pulgar === null ? b.dedos*.5 : b.pulgar;
      const abanico = 1 - entre(.45, .75, b.dedos);                     // en el puno, todos los dedos a una
      for(const d of B.dedos) giros[d.n] = sobre(d.n, falange(d, d.dedo === 'Thumb' ? pulgar : d.dedo === 'Index' ? indice : b.dedos + d.mas*abanico));
    }

    /* --- la cara --- */
    for(const n in formas) formas[n] = 0;
    const pon = (n, v) => { formas[n] = (formas[n] || 0) + v; };
    // la expresion de cada momento, a la que se llega poco a poco
    const quiere_cara = fase === 'oye' ? {browInnerUp: .22, browOuterUpLeft: .1, browOuterUpRight: .1, mouthSmileLeft: .2, mouthSmileRight: .2}
      : fase === 'piensa' ? {browDownLeft: .28, browOuterUpRight: .34, mouthPressLeft: .22, mouthPressRight: .22, mouthLeft: .14, eyeSquintLeft: .12, eyeSquintRight: .12}
      : fase === 'habla' ? {mouthSmileLeft: .1, mouthSmileRight: .1, browInnerUp: .05 + suave*.16}
      : {mouthSmileLeft: .13, mouthSmileRight: .13};
    for(const n of new Set([...Object.keys(expresion), ...Object.keys(quiere_cara)])){
      expresion[n] = (expresion[n] || 0) + ((quiere_cara[n] || 0) - (expresion[n] || 0))*hacia(.07);
      if(expresion[n] > .001) pon(n, expresion[n]);
    }
    pon('browInnerUp', acento*.16); pon('browOuterUpLeft', acento*.1); pon('browOuterUpRight', acento*.1);
    // los ojos: en reposo, el parpado algo caido; miran con las formas de la mirada, y el parpado los sigue
    const c = parpadeo(), abajo = Math.max(0, cabeza.ojos_y), caido = .11 + abajo*.16;
    pon('eyeBlinkLeft', caido + (1 - caido)*c); pon('eyeBlinkRight', caido + (1 - caido)*c);
    pon('eyeSquintLeft', .16*(1 - c)); pon('eyeSquintRight', .16*(1 - c));
    const ox = cabeza.ojos*.72, oy = cabeza.ojos_y*.62;
    if(ox > 0){ pon('eyeLookOutLeft', ox); pon('eyeLookInRight', ox); } else { pon('eyeLookInLeft', -ox); pon('eyeLookOutRight', -ox); }
    if(oy > 0){ pon('eyeLookDownLeft', oy); pon('eyeLookDownRight', oy); } else { pon('eyeLookUpLeft', -oy); pon('eyeLookUpRight', -oy); }
    /* Los labios. La silaba dice que formas quiere (su consonante al entrar, luego su vocal) y cada forma va
       hacia lo suyo sin saltos: al cambiar de vocal, una se va mientras llega la otra. Al callar no queda nada. */
    const pide = apertura(dt);
    boca += (pide - boca)*hacia(pide > boca ? .5 : .38);
    if(pide === 0 && boca < .004) boca = 0;
    for(const n of LABIOS) quiere_labios[n] = 0;
    if(boca > 0){
      const k = cerrada ? 1 : (t - silaba.desde)/(silaba.hasta - silaba.desde);
      const al_entrar = silaba.consonante ? 1 - entre(.04, .3, k) : 0;
      quiere_labios[silaba.vocal[0]] = boca*silaba.vocal[2]*(1 - al_entrar*.75);
      if(silaba.consonante) quiere_labios[silaba.consonante] = Math.min(1, boca*1.6)*al_entrar*.8;
      quiere_labios.jawOpen = boca*silaba.vocal[3]*(1 - al_entrar*.5);
    }
    const llega = 1 - Math.exp(-dt/.04);
    for(const n of LABIOS){
      const v = (labios[n] || 0) + (quiere_labios[n] - (labios[n] || 0))*llega;
      labios[n] = v < .003 && !quiere_labios[n] ? 0 : v;
      if(labios[n]) pon(n, labios[n]);
    }
    if(g && g.formas) for(const n in g.formas) pon(n, g.formas[n]);
    for(const n in formas) formas[n] = tope(formas[n], 0, 1);
    salida.boca = boca;
    return salida;
  }

  return {
    paso, gesto,
    dice(texto, lado){                                 // lo que va a decir: si la frase pide un gesto y no acaba de hacer otro
      const nombre = pista(texto, lado);
      if(nombre === 'asiente' && !actual && haciendo_que_si()) return nombre;        // ya esta diciendo que si
      return nombre && !calma && t - ultimo_gesto > DESCANSA && gesto(nombre) ? nombre : '';
    },
    haciendo: () => actual ? actual.nombre : haciendo_que_si() ? 'asiente' : '',
    clava(p){ clavada = p || null; },
    atiende(giro, cabeceo, segundos){ atiende = {giro, cabeceo}; atiende_hasta = t + segundos; aparte = false; },
    cabeza: () => ({giro: cabeza.giro, cabeceo: cabeza.cabeceo, ladeo: cabeza.ladeo, ojos: cabeza.ojos, grados: cabeza.giro*GIRO*57.3}),
    boca: () => boca,
    brazos: () => Object.assign({}, pesos),
    medidas: () => ({talla, suyas, dedos_de_la_hoja: de_la_hoja}),
  };
}

return Object.freeze({
  crea, pista, GESTOS: Object.freeze(Object.keys(GESTOS)), HACEN_FALTA: Object.freeze(HACEN_FALTA.slice()), FORMAS: Object.freeze(FORMAS.slice()),
  // Para las pruebas, y para afinar las posturas mirandolas: las tablas de verdad, que aqui si se pueden tocar.
  _: {GESTOS, POSTURAS: {REPOSO, HABLA_BAJO, HABLA_ALTO, PIENSA, PIENSA_APOYO, SALUDA_POR}},
});
})();
