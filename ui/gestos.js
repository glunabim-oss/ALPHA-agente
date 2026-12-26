'use strict';
/* Como se mueve LIV de cuerpo entero. Aqui no se pinta nada: de lo que pasa (en que esta, cuanto
   suena su voz, donde anda el raton) sale, cuadro a cuadro, el giro de cada hueso y el peso de cada
   forma de la cara. Lo pinta ui/cuerpo.js sobre el modelo (ui/liv.glb).

     const a = LivGestos.crea(reposo, {azar, calma, postura, suelo})
     a.paso(dt, {fase, voz, mira, encuadre, ancho})    un cuadro: devuelve {giros, cadera, formas, boca}
     a.gesto(nombre)                                   un gesto suelto: uno de LivGestos.GESTOS
     a.pide(nombre)                                    el mismo, pero pedido por la persona: manda sobre el que hubiera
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
   `ancho`, cuanto se ve a cada lado de ella, en las medidas del mundo: una funcion ancho(y, z) que lo dice a
   cada altura y a cada distancia (la ventana es un arco: arriba se ve menos), o un numero, si es igual a todas.
   La mano que saluda o senala no sale del cuadro, y si se la ve tan de cerca que no cabria, el gesto se queda en
   la cara y la cabeza (y al pensar no se lleva la mano a la barbilla: asomaria cortada por el borde).

   Lo que la persona pide (`pide`) manda sobre lo que hubiera por lo que va diciendo: aquello se apaga mientras
   esto empieza, y al acabar pasa un rato antes de que una frase le pida otro. Con "menos movimiento" (`calma`)
   lo pedido se hace corto y suave, salvo lo que es puro movimiento (la vuelta y el baile), que no se hace.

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
// La mano derecha sobre el pecho, en la reverencia que se le pide: la palma hacia ella, sin tocarla.
const AL_PECHO = {muneca: [-.03, -.135, .202], codo: [.9, -1, .1], mano: [-.93, .30, .12], palma: [0, .05, -1], dedos: .14, pulgar: .3};

/* ---------- los gestos sueltos ----------
   Cada uno dice cuanto dura y, para un momento k (de 0 a 1; t, en segundos), que pide: los brazos D e I
   (una postura, como arriba) y cuanto mandan sobre lo que hubiera (peso), lo que suma a la cabeza y al
   torso [cabeceo, giro, ladeo], y las formas de la cara. `c.cerca` dice si se la ve de cerca (1) o entera (0),
   y `c.fuera`, cuanto puede separarse la muneca del hombro, hacia fuera, sin que una mano levantada salga del
   cuadro. Cada gesto le quita ademas lo suyo: lo que inclina la mano hacia fuera, y lo que se la ve mas grande
   por adelantarla hacia la camara. `c.saluda` es el sitio de la mano que saluda, ya medido; `c.pedido` (1 o 0), si
   se lo ha pedido la persona: entonces se hace mas grande que el que acompana a una frase; y `c.calma`, si quiere
   menos movimiento: entonces dura lo que diga `calma`, va y vuelve mas despacio y se mueve menos.
   Los que mueven el cuerpo entero dan ademas `cuerpo`, lo que hacen la cadera y los pies (se cuenta en `planta`), y
   `frente`, cuanto sigue pendiente de quien la mira (de espaldas, nada), y los ojos [de lado, de arriba abajo].
   `se_ve` dice desde que encuadre se ve el gesto: si no se dice, de medio cuerpo. */
const sube_baja = (k, entra, sale) => entre(0, entra, k)*(1 - entre(1 - sale, 1, k));
const va_viene = (k, entra, sale, c) => c.calma ? sube_baja(k, Math.max(entra, .36), Math.max(sale, .4)) : sube_baja(k, entra, sale);
const AGITA = .36, AGITA_MUNECA = .024;             // al saludar: lo que se ladea la mano a cada lado (la tangente) y lo que va la muneca
const GESTOS = {
  // Saluda con la mano derecha: la sube junto a la cara y la mueve de lado a lado.
  saluda: {dura: 2.7, calma: 2.3, hace(k, t, c){
    const p = va_viene(k, .2, .24, c), {x, y} = c.saluda;
    const va = c.calma ? .5*Math.sin(k*Math.PI*2)*p : Math.sin(t*13.2)*entre(.12, .3, k)*(1 - entre(.72, .9, k));
    // con poco sitio a los lados, la mano mas cerca de la cara y el codo mas pegado
    return {peso: p, D: {muneca: [x + va*AGITA_MUNECA, y, .17 + .03*c.cerca], codo: [mezcla(.3, .75, entre(.04, .215, x)), -1, .1],
                         mano: [va*AGITA + .05, 1, .08], palma: [0, .05, 1], dedos: .06, por: SALUDA_POR},
            cabeza: [0, 0, -.09*p], formas: {mouthSmileLeft: .5*p, mouthSmileRight: .5*p, cheekSquintLeft: .3*p, cheekSquintRight: .3*p,
                                            browOuterUpLeft: .3*p, browOuterUpRight: .3*p, browInnerUp: .2*p}};
  }},
  // Asiente: dos cabezadas, la segunda mas corta (con menos movimiento, una).
  asiente: {se_ve: 'rostro', dura: .95, calma: 1.1, hace(k, t, c){
    if(c.calma) return {cabeza: [(1 - Math.cos(k*Math.PI*2))/2*.12, 0, 0]};
    return {cabeza: [(1 - Math.cos(k*Math.PI*4))/2*(k < .5 ? .16 : .09)*(c.pedido ? 1.35 : 1), 0, 0]};
  }},
  // Niega: la cabeza a un lado y a otro.
  niega: {se_ve: 'rostro', dura: 1.25, calma: 1.5, hace(k, t, c){
    const p = va_viene(k, .15, .3, c);
    return {cabeza: [.02*p, Math.sin(k*Math.PI*(c.calma ? 2 : 3))*(c.calma ? .15 : .21 + .06*c.pedido)*p, 0],
            formas: {browDownLeft: .2*p, browDownRight: .2*p, mouthPressLeft: .3*p, mouthPressRight: .3*p}};
  }},
  // Se encoge de hombros: los sube, abre las manos hacia arriba y ladea la cabeza.
  encoge: {dura: 1.9, calma: 2, hace(k, t, c){
    const p = va_viene(k, .22, .3, c), brazo = {muneca: [tope(c.fuera - .08, .04, .135), -.262, .2], codo: [.55, -1, -.35], mano: [.5, .12, .86], palma: [.1, 1, .12], dedos: .12, hombro: c.calma ? .6 : 1};
    return {peso: p, D: brazo, I: brazo, cabeza: [.03*p, 0, .11*p], torso: [-.02*p, 0, 0],
            formas: {browInnerUp: .55*p, browOuterUpLeft: .3*p, browOuterUpRight: .3*p, mouthShrugLower: .45*p, mouthFrownLeft: .18*p, mouthFrownRight: .18*p}};
  }},
  // El pulgar hacia arriba, con la derecha.
  pulgar: {dura: 2, calma: 2.1, hace(k, t, c){
    const p = va_viene(k, .2, .25, c);
    return {peso: p, D: {muneca: [.05, mezcla(-.115, -.02, c.cerca), .3 + Math.sin(k*Math.PI)*.025], codo: [.75, -1, -.1], mano: [-.05, .22, .97], palma: [-1, 0, 0],
                         dedos: 1, pulgar: -.2},
            cabeza: [.05*p, 0, -.05*p], formas: {mouthSmileLeft: .45*p, mouthSmileRight: .45*p, cheekSquintLeft: .25*p, cheekSquintRight: .25*p}};
  }},
  // Senala a un lado con la mano de ese lado, sin estirar el brazo: el codo junto al cuerpo; la cabeza acompana.
  senala_izquierda: {dura: 2.2, calma: 2.3, hace(k, t, c){ return senala(k, 'I', 1, c); }},
  senala_derecha: {dura: 2.2, calma: 2.3, hace(k, t, c){ return senala(k, 'D', -1, c); }},
  // Una reverencia corta: inclina el torso y la cabeza. Pedida, la hace entera: se inclina mas, con la mano derecha al pecho.
  reverencia: {dura: 1.7, dura_pedida: 2.8, calma: 2.4, hace(k, t, c){
    const p = va_viene(k, .3, .35, c), ojos = {eyeBlinkLeft: .5*p, eyeBlinkRight: .5*p, mouthSmileLeft: .3*p, mouthSmileRight: .3*p};
    if(!c.pedido) return {torso: [.2*p, 0, 0], cabeza: [.14*p, 0, 0], formas: ojos};
    const mano = va_viene(k, .2, .26, c), q = p*(c.calma ? .6 : 1);
    return {peso: mano, D: AL_PECHO, torso: [.30*q, 0, 0], cabeza: [.20*q, 0, 0], formas: ojos,
            cuerpo: {manda: p, cadera: [0, -.004*q, -.045*q], inclina: [.17*q, 0, 0]}};
  }},
  // Una vuelta entera sobre si misma, para que se la vea por todos los lados. Es puro movimiento: con calma, no.
  gira: {se_ve: 'entero', dura: 4.4, hace: (k, t) => vuelta(t)},
  // Aplaude: unas palmadas delante del pecho.
  aplaude: {dura: 2.9, calma: 2.4, hace(k, t, c){
    const p = va_viene(k, .17, .2, c), {abre, golpe} = palmada(t, c), alto = golpe*.006;
    const mano = lado => ({muneca: [-c.hombros + abre + lado.x, lado.y + alto, lado.z], codo: [.85, -1, -.25], mano: lado.mano, palma: lado.palma, dedos: PALMAS.dedos, pulgar: PALMAS.pulgar, hombro: .06});
    return {peso: p, D: mano(PALMAS.D), I: mano(PALMAS.I), cabeza: [.05*p + golpe*.012*p, 0, -.05*p], torso: [.015*p, 0, 0],
            formas: {mouthSmileLeft: .55*p, mouthSmileRight: .55*p, cheekSquintLeft: .35*p, cheekSquintRight: .35*p, browInnerUp: .2*p, browOuterUpLeft: .2*p, browOuterUpRight: .2*p}};
  }},
  // Un baile corto y contenido: el peso de un pie a otro, con las rodillas, y los brazos a su aire delante de la cintura.
  baila: {se_ve: 'entero', dura: 5.4, hace: (k, t) => baile(t)},
};
function senala(k, lado, signo, c){
  /* El antebrazo sube y se abre hacia ese lado, con el codo junto al cuerpo: si fuera hacia delante se veria de punta, y la
     mano pareceria salir del codo. Con poco sitio a los lados, la mano va mas alta y apunta menos de lado: no se dobla de mas. */
  const p = va_viene(k, .22, .28, c), x = tope(c.fuera - .10, 0, .2), abre = entre(0, .2, x);
  return {peso: p, [lado]: {muneca: [x, mezcla(-.11, -.15, abre), .17], codo: [.12, -1, -.35], mano: [mezcla(.66, .84, abre), mezcla(.34, .16, abre), mezcla(.67, .5, abre)], palma: [.1, -.75, .65],
                            dedos: .9, indice: 0, pulgar: .55},
          cabeza: [0, signo*.3*p, 0], torso: [0, signo*.08*p, 0]};
}

/* Donde pone la mano al saludar: tan arriba y tan a un lado como quepa entera. `sitio(y, z)` es lo que se ve hacia fuera desde
   el hombro a esa altura y a esa distancia, y `yemas`, donde le caen las puntas de los dedos con la mano abierta: [hacia
   fuera, hacia arriba] desde la muneca. Con la mano echada del todo hacia fuera, ninguna ha de pasar del borde: para eso
   primero la baja (la ventana es un arco: arriba se ve menos) y, si aun asi no, la acerca a la cara: en una ventana muy
   estrecha saluda por delante del hombro. */
const SALUDO = {bajo: -.09, alto: .19, cerca: -.05, lejos: .19, margen: .034};
function donde_saluda(sitio, yemas, z){
  const a = Math.atan(AGITA + .05), s = Math.sin(a), co = Math.cos(a);
  const holgura = y => Math.min(...yemas.map(([fuera, arriba]) => sitio(y + arriba*co - fuera*s, z + .015) - arriba*s - fuera*co)) - AGITA_MUNECA - SALUDO.margen;
  const hay = holgura(SALUDO.bajo), x = tope(Math.min(hay, hay*.72), SALUDO.cerca, .15);
  let y = SALUDO.bajo, techo = SALUDO.alto;
  if(holgura(techo) >= x) y = techo;
  else for(let i = 0; i < 12; i++){ const m = (y + techo)/2; if(holgura(m) >= x) y = m; else techo = m; }
  return {x: tope(holgura(y), x, SALUDO.lejos), y, cabe: entre(SALUDO.cerca - .04, SALUDO.cerca, hay)};
}

/* Las palmadas. La derecha cae sobre la izquierda, algo cruzada: palma con palma, sin meterse una en otra. `abre` es lo que se
   separa cada palma del centro. */
const PALMAS = {dedos: .02, pulgar: .15, D: {x: .027, y: -.175, z: .262, mano: [.15, .80, .60], palma: [-1, 0, 0]}, I: {x: .027, y: -.155, z: .250, mano: [.15, .42, .90], palma: [-1, 0, 0]}};
const PALMADA = .32;                                // segundos de una palmada a la siguiente
function palmada(t, c){
  const cada = c.calma ? PALMADA*1.5 : PALMADA, u = (t/cada) % 1;
  const junta = Math.pow((1 + Math.cos(u*Math.PI*2))/2, 1.6);       // 1, juntas; se quedan menos de lo que tardan en abrirse
  return {abre: (c.calma ? .045 : .07)*(1 - junta), golpe: junta};
}

/* ---------- la vuelta ----------
   Gira hacia su izquierda, en segundos. La cadera arranca y frena con su peso y no se para entre medias; cada pie esta
   plantado o en el aire, y plantado no se mueve: da pasos cortos, primero uno y luego el otro, y pisa por delante de donde
   va la cadera, que lo alcanza y lo deja atras. La cabeza sale la ultima (se queda mirando a quien la mira) y llega la
   primera; el pecho, a medias; y los brazos, que cuelgan, se quedan atras al arrancar y siguen un poco al parar. */
const VUELTA = {sale: .30, frena: 3.05, arranque: .8, paso: .43, desde: .14, pasos: 8, abre: .74, cabeza_sale: .72, cabeza_frena: 2.62, cabeza_arranque: .62};
// Lo andado, de 0 a 1, por algo que arranca en `a`, empieza a frenar en `b` y tarda `r` en cada cosa; y lo deprisa que va, de 0 a 1.
const tramo_de = (x, r) => { const u = tope(x/r, 0, 1); return r*(u*u*u - u*u*u*u/2) + Math.max(0, x - r); };
const andado = (t, a, b, r) => (tramo_de(t - a, r) - tramo_de(t - b, r))/(b - a);
const marcha = (t, a, b, r) => entre(a, a + r, t) - entre(b, b + r, t);
const giro_de_la_cadera = t => Math.PI*2*andado(t, VUELTA.sale, VUELTA.frena, VUELTA.arranque);
const giro_de_la_cabeza = t => Math.PI*2*andado(t, VUELTA.cabeza_sale, VUELTA.cabeza_frena, VUELTA.cabeza_arranque);
const AIRE = .34;                                   // lo que dura un pie en el aire
// Donde pisa cada paso: hacia donde mira el pie (a mitad de lo que va a estar plantado, la cadera pasa por ahi) y lo que se separan.
const PISADAS = Array.from({length: VUELTA.pasos}, (_, i) => {
  const sale = VUELTA.desde + i*VUELTA.paso, llega = sale + AIRE, ultima = i >= VUELTA.pasos - 2;
  return {pie: i % 2 ? 'D' : 'I', sale, llega, giro: ultima ? Math.PI*2 : giro_de_la_cadera((llega + sale + VUELTA.paso*2)/2), abre: ultima ? 1 : VUELTA.abre};
});
function pie_en(pie, t){
  let antes = {giro: 0, abre: 1};
  for(const p of PISADAS){
    if(p.pie !== pie) continue;
    if(t < p.llega){
      const u = tope((t - p.sale)/AIRE, 0, 1), k = blando(u);
      const talon = .42*entre(-.13, .05, t - p.sale)*(1 - entre(.25, .8, u)) - .10*sube_baja(tope((u - .55)/.45, 0, 1), .6, .4);
      return {giro: mezcla(antes.giro, p.giro, k), abre: mezcla(antes.abre, p.abre, k), alza: .036*Math.sin(Math.PI*u)*Math.sin(Math.PI*u), talon};
    }
    antes = p;
  }
  return {giro: antes.giro, abre: antes.abre, alza: 0, talon: 0};
}
function vuelta(t){
  const V = VUELTA, dura = GESTOS.gira.dura, giro = giro_de_la_cadera(t), aparta = giro_de_la_cabeza(t) - giro;      // cuanto se adelanta la cabeza a la cadera
  const anda = entre(0, .32, t)*(1 - entre(3.5, 4, t)), compas = Math.PI*(t + .05 - V.desde)/V.paso;
  const p = entre(0, .3, t)*(1 - entre(dura - .45, dura, t)), va = x => marcha(x, V.sale, V.frena, V.arranque);
  const atras = va(t - .06) - va(t - .42), vuelo = va(t - .18);     // lo que se quedan atras los brazos, y lo que se abren
  const cuelga = s => ({muneca: [.102 + .034*vuelo, -.432 + .012*vuelo, .045 + s*.075*atras + .012*vuelo], codo: [.35 + .2*vuelo, -.2, -1], mano: [.05 + .1*vuelo, -.98, .15 + s*.12*atras], palma: [-1, 0, -.1],
                        dedos: REPOSO.dedos, pulgar: REPOSO.pulgar});
  const mira = giro + aparta, de_cara = Math.cos(mira), frente = entre(.35, .95, de_cara), rumbo = Math.atan2(Math.sin(mira), de_cara);
  const pestanea = sube_baja(tope((t - V.cabeza_sale - .02)/.34, 0, 1), .35, .5), risa = p*(.25 + .35*entre(2.6, 3.4, t));
  return {peso: entre(0, .6, t)*(1 - entre(dura - .45, dura, t)), D: cuelga(-1), I: cuelga(1), frente, ojos: [-tope(rumbo/.62, -1, 1)*entre(-.1, .6, de_cara), 0],
          torso: [.02*anda, aparta*.38, .03*Math.sin(compas)*anda], cabeza: [0, aparta*.62, -.02*Math.sin(compas)*anda],
          cuerpo: {manda: entre(0, .12, t)*(1 - entre(dura - .3, dura, t)), giro, cadera: [-.026*Math.sin(compas)*anda, (-.024 + .008*Math.sin(compas)*Math.sin(compas))*anda, 0],
                   inclina: [0, 0, .022*Math.sin(compas)*anda], pies: {I: pie_en('I', t), D: pie_en('D', t)}},
          formas: {eyeBlinkLeft: pestanea, eyeBlinkRight: pestanea, mouthSmileLeft: risa, mouthSmileRight: risa, cheekSquintLeft: risa*.5, cheekSquintRight: risa*.5}};
}

/* ---------- el baile ----------
   Un paso a cada lado, a compas: el peso se va a un pie, el otro se despega, toca con la punta junto a el y vuelve a su sitio
   a recoger el peso. La cadera va delante, y las rodillas ceden en cada golpe; el pecho y la cabeza llegan un poco despues, a la
   contra. Los brazos, sueltos, se turnan: sube el del lado que descarga mientras el otro cae hacia la cadera. */
const COMPAS = 1.1, ENTRA_BAILE = .6, SALE_BAILE = .75;        // segundos: de un lado al otro y vuelta (dos golpes); lo que tarda en entrar y en salir
const BAILA_ARRIBA = {muneca: [-.005, -.115, .235], codo: [.75, -1, -.35], mano: [-.32, .74, .58], palma: [-.92, -.05, -.3]};
const BAILA_ABAJO = {muneca: [.125, -.345, .095], codo: [.55, -.6, -1], mano: [-.02, -.42, .9], palma: [-1, -.1, 0]};
function baile(t){
  const dura = GESTOS.baila.dura, p = entre(0, ENTRA_BAILE, t)*(1 - entre(dura - SALE_BAILE, dura, t)), f = Math.PI*2*(t - .08)/COMPAS;
  const va = d => { const x = Math.sin(f - d); return x*(1.25 - .25*x*x); };      // de lado a lado, quedandose un poco en cada uno
  const lado = va(0), golpe = (1 + Math.cos(2*f - .5))/2, crece = .72 + .28*entre(.6, 2.4, t);
  const brazo = s => {
    const k = .5 - .5*va(.35)*s*crece, e = {dedos: mezcla(.38, .5, k), pulgar: .3, hombro: .22*k*k};
    for(const n of ['muneca', 'codo', 'mano', 'palma']) e[n] = BAILA_ABAJO[n].map((x, i) => mezcla(x, BAILA_ARRIBA[n][i], k));
    return e;
  };
  const pie = s => {                                   // u: por donde va el medio compas en que ese pie esta sin peso
    const u = Math.sin(f)*s < 0 ? ((f/Math.PI) % 1 + 1) % 1 : 0, dentro = entre(.04, .36, u)*(1 - entre(.62, .94, u))*p;
    return {giro: 0, abre: 1 - .42*dentro, alza: .030*p*(sube_baja(tope(u/.4, 0, 1), .5, .5) + sube_baja(tope((u - .58)/.4, 0, 1), .5, .5)), talon: .40*dentro};
  };
  return {peso: p, D: brazo(-1), I: brazo(1), torso: [.03*p, .13*va(.35)*p, -.075*va(.3)*p], cabeza: [.045*golpe*p, -.07*va(.5)*p, -.06*va(.8)*p],
          cuerpo: {manda: entre(0, .12, t)*(1 - entre(dura - .3, dura, t)), giro: -.09*va(.15)*p, cadera: [.058*lado*p, (-.022 - .016*golpe)*p, 0], inclina: [0, 0, .055*lado*p], pies: {I: pie(1), D: pie(-1)}},
          formas: {mouthSmileLeft: .5*p, mouthSmileRight: .5*p, cheekSquintLeft: .3*p, cheekSquintRight: .3*p, browInnerUp: .12*p*golpe}};
}

const DEDOS = ['Thumb', 'Index', 'Middle', 'Ring', 'Pinky'];
const HACEN_FALTA = ['Hips', 'Spine', 'Spine1', 'Spine2', 'Neck', 'Head'].concat(
  ...['Left', 'Right'].map(l => ['Shoulder', 'Arm', 'ForeArm', 'Hand', 'HandMiddle1', 'HandIndex1', 'HandPinky1'].map(h => l + h)));
const GIRO = .50, CABECEO = .24, LADEO = .13;       // radianes de la cabeza con el gesto al maximo
const DURA_PARPADO = .34, SUELO = .07;
const MANO = .09;                                   // lo que ocupa una mano levantada, de la muneca hacia fuera
const SUBE_ACENTO = .11;                            // segundos que tarda en llegar el golpe de mano de una silaba fuerte
const LLEGA = {piensa: 2, sube: 3.4, baja: 2.6};    // lo deprisa que se va a una postura de brazos (la mano a la barbilla, sin prisa) y se vuelve
const DESCANSA = 1.5, DESCANSA_PEDIDO = 6;          // segundos, desde que acaba un gesto (o uno pedido), en los que lo que dice no le pide otro
const APAGA = .5;                                   // lo que tarda en irse el gesto al que otro le quita el sitio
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
    // Las puntas de los dedos con la mano abierta, desde la muneca: [hacia el lado del menique, a lo largo de la mano]. La yema no tiene hueso.
    let ancha = resta(sitio('HandPinky1'), sitio('HandIndex1')); ancha = uno(resta(ancha, por(h0, punto(ancha, h0))));
    const puntas = [];
    for(const d of DEDOS){
      const n = [3, 2, 1].map(j => 'Hand' + d + j).filter(n => H[L + n]);
      if(!n.length) continue;
      const v = resta(suma(sitio(n[0]), n[1] ? resta(sitio(n[0]), sitio(n[1])) : [0, 0, 0]), pH);
      puntas.push([punto(v, ancha), punto(v, h0)]);
    }
    brazos[clave] = {L, s, pC, pA, pF, pH, u0, f0, h0, n0, a0: uno(cruz(u0, f0)), l1: largo(resta(pF, pA)), l2: largo(resta(pH, pF)), dedos, puntas};
  }

  /* ---------- las piernas, medidas en reposo (si el modelo las trae) ---------- */
  const piernas = {};
  for(const [clave, L, s] of [['I', 'Left', 1], ['D', 'Right', -1]]){
    if(['UpLeg', 'Leg', 'Foot', 'ToeBase'].some(n => !H[L + n])) continue;
    const [pU, pL, pF, pT] = ['UpLeg', 'Leg', 'Foot', 'ToeBase'].map(n => H[L + n].sitio), recta = uno(resta(pF, pU));
    let rodilla = resta(pL, pU); rodilla = resta(rodilla, por(recta, punto(rodilla, recta)));       // hacia donde saca la rodilla: casi nada, y hacia delante
    piernas[clave] = {L, s, pU, pF, pT, u0: uno(resta(pL, pU)), f0: uno(resta(pF, pL)), l1: largo(resta(pL, pU)), l2: largo(resta(pF, pL)),
                      rodilla: rodilla[2] > .2*largo(rodilla) && largo(rodilla) > 1e-6 ? uno(rodilla) : EJE_Z};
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
  const pies = ['LeftFoot', 'RightFoot'].filter(n => H[n]).map(n => H[n].sitio), HUESOS_PIERNAS = Object.values(piernas).flatMap(P => ['UpLeg', 'Leg', 'Foot', 'ToeBase'].map(n => P.L + n));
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
    const paso = resuelve(B, e.por), {dedos, indice, pulgar} = mezcla_brazo(b, llega, k);        // los dedos no dan ese rodeo: se abren a su paso
    return Object.assign({}, mezcla_brazo(mezcla_brazo(b, paso, k), mezcla_brazo(paso, llega, k), k), {dedos, indice, pulgar});
  }
  const mueve = (e, dm) => Object.assign({}, e, {muneca: suma(e.muneca, dm)});

  /* La cadera y los pies de un gesto que mueve el cuerpo entero (`cuerpo`). `giro`: hacia donde mira la cadera; `cadera`: lo que
     se va de su sitio, en los ejes de ella y en las medidas de las posturas; `inclina`: [cabeceo, giro, ladeo]; `pies`: de cada
     uno, hacia donde mira (giro), cuanto de lo que se separan en reposo guardan (abre: 1, todo), lo que se alza y lo que levanta el talon
     sobre la punta (radianes); y `manda`, de 0 a 1, cuanto cuenta todo ello frente a como estaria sin el gesto. Los pies van
     donde se les dice, plantados en el mundo, y las rodillas doblan lo que haga falta. */
  function planta(P, pie, cadera_en, Dc, giro){
    const eje_x = v => q_gira(q_eje(EJE_Y, pie.giro), v), separa = (P.pF[0] - apoyo[0])*(pie.abre - 1);
    const punta = suma(suma(apoyo, eje_x(suma(resta(P.pT, apoyo), [separa, 0, 0]))), [0, pie.alza*talla, 0]);
    const Dp = q_por(q_eje(EJE_Y, pie.giro), q_eje(EJE_X, pie.talon)), tobillo = suma(punta, q_gira(Dp, resta(P.pF, P.pT)));
    const ingle = suma(cadera_en, q_gira(Dc, resta(P.pU, H.Hips.sitio))), st = resta(tobillo, ingle);
    const d = Math.min(largo(st), (P.l1 + P.l2)*.9995), dir = uno(st), a = (P.l1*P.l1 - P.l2*P.l2 + d*d)/(2*d), alto = Math.sqrt(Math.max(0, P.l1*P.l1 - a*a));
    // la rodilla mira entre donde mira la cadera y donde mira el pie; la espinilla, mas hacia el pie
    const hacia_alli = k => q_eje(EJE_Y, mezcla(giro, pie.giro, k)), Q1 = hacia_alli(.5), Q2 = hacia_alli(.8);
    let saca = q_gira(Q1, P.rodilla); saca = uno(resta(saca, por(dir, punto(saca, dir))));
    const rodilla = suma(suma(ingle, por(dir, a)), por(saca, alto)), u = uno(resta(rodilla, ingle)), f = uno(resta(suma(ingle, por(dir, d)), rodilla));
    const W = n => H[P.L + n].mundo;
    const Wu = q_por(q_bases(P.u0, EJE_Z, u, q_gira(Q1, EJE_Z)), W('UpLeg')), Wl = q_por(q_bases(P.f0, EJE_Z, f, q_gira(Q2, EJE_Z)), W('Leg')), Wp = q_por(Dp, W('Foot'));
    // en el aire, la punta va con el pie; apoyada, plana en el suelo
    const Wt = q_por(q_eje(EJE_Y, pie.giro), q_por(q_eje(EJE_X, Math.min(pie.talon, 0)), W('ToeBase')));
    return {UpLeg: q_por(q_inv(q_por(Dc, H.Hips.mundo)), Wu), Leg: q_por(q_inv(Wu), Wl), Foot: q_por(q_inv(Wl), Wp), ToeBase: q_por(q_inv(Wp), Wt)};
  }
  const QUIETO = {giro: 0, abre: 1, alza: 0, talon: 0};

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
  let actual = null, saliente = null, saludo = null, descansa_hasta = -9, entiende = -9, expresion = {}, respira = 1;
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
  function empieza(nombre, pedido){
    const G = GESTOS[nombre];
    actual = {nombre, t0: t, dura: calma && G.calma || pedido && G.dura_pedida || G.dura, pedido: pedido ? 1 : 0};
    return true;
  }
  const sabe = nombre => typeof nombre === 'string' && Object.prototype.hasOwnProperty.call(GESTOS, nombre);
  const gesto = nombre => sabe(nombre) && !actual && empieza(nombre, false);
  /* Lo que pide la persona manda sobre lo que hubiera por lo que va diciendo: aquello se apaga mientras esto empieza. Si ya
     estaba empezando a hacer ese mismo, sigue con el. A otro que tambien se le haya pedido no le quita el sitio: es false, y
     se le vuelve a pedir cuando acabe (la cola la lleva ui/cuerpo.js). */
  const puede = nombre => sabe(nombre) && !(calma && !GESTOS[nombre].calma);
  function pide(nombre){
    if(!puede(nombre) || actual && actual.pedido) return false;
    if(actual && actual.nombre === nombre && !GESTOS[nombre].dura_pedida && t - actual.t0 < actual.dura*.3){ actual.pedido = 1; return true; }
    if(actual) saliente = Object.assign({}, actual, {desde: t, lleva: t - actual.t0});       // `lleva`: por donde iba
    return empieza(nombre, true);
  }
  // Lo que pide en este momento un gesto que esta en marcha. `cabe`, cuanto caben en lo que se ve las manos en alto.
  function momento(que, c){
    const va = que.lleva === undefined ? t - que.t0 : que.lleva;
    const g = GESTOS[que.nombre].hace(tope(va/que.dura, 0, 1), va, Object.assign({}, c, {pedido: que.pedido}));
    // tan de cerca que la mano no cabria en lo que se ve: los brazos no hacen el gesto (asomaria a medias por el borde)
    if(g.peso) g.peso *= que.nombre === 'saluda' ? c.saluda.cabe : que.nombre === 'gira' ? 1 : c.cabe;
    return g;
  }

  function paso(dt, entrada = {}){
    dt = tope(+dt || 0, 0, .1);
    ritmo = dt/.016; t += dt;
    fase = entrada.fase || 'espera';
    fuerza = tope(+entrada.voz || 0, 0, 1);
    const mira = entrada.mira || {x: 0, y: 0}, cerca = 1 - tope(entrada.encuadre === undefined ? 0 : +entrada.encuadre, 0, 1);
    // cuanto puede separarse la muneca del hombro sin que la mano salga de lo que se ve (si no se dice cuanto se ve, de sobra)
    const se_ve = typeof entrada.ancho === 'function' ? entrada.ancho : Number.isFinite(entrada.ancho) ? () => entrada.ancho : null;
    const fuera = se_ve ? se_ve(brazos.D.pA[1], barbilla[2])/talla - hombros - MANO : 1;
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
    if(actual && t - actual.t0 >= actual.dura){ descansa_hasta = t + (actual.pedido ? DESCANSA_PEDIDO : DESCANSA); actual = null; }
    if(saliente && t - saliente.desde >= APAGA) saliente = null;
    if((actual && actual.nombre) === 'saluda' || (saliente && saliente.nombre) === 'saluda'){
      // hacia fuera desde el hombro, lo que se ve a esa altura y a esa distancia, en las medidas de las posturas (con un numero, a ojo: lo adelantado se ve mas grande)
      const hombro = brazos.D.pA, desde_el_hombro = !se_ve ? () => 1 : typeof entrada.ancho === 'function'
        ? (y, z) => se_ve(hombro[1] + y*talla, hombro[2] + z*talla)/talla - hombros : (y, z) => entrada.ancho/talla - hombros - .16*z;
      const quiere = donde_saluda(desde_el_hombro, brazos.D.puntas.map(p => [p[0]/talla, p[1]/talla]), .17 + .03*cerca);
      // si la ventana cambia de forma o la camara viaja mientras saluda, la mano va hacia su nuevo sitio: no salta
      if(!saludo) saludo = quiere; else for(const n in quiere) saludo[n] += (quiere[n] - saludo[n])*hacia(.08);
    } else saludo = null;
    const c_gesto = {cerca, fuera, cabe, saluda: saludo, hombros, calma: calma ? 1 : 0};
    const queda = saliente ? 1 - blando((t - saliente.desde)/APAGA) : 0;     // lo que queda del gesto al que otro le ha quitado el sitio
    if(saliente) saliente.lleva += dt*queda;                            // se va parando donde estaba: si siguiera, se iria por dos lados a la vez
    const g = actual ? momento(actual, c_gesto) : null, ido = saliente ? momento(saliente, c_gesto) : null;
    // lo que suman a la cabeza y al torso: lo del uno y lo que quede del otro
    const suman = que => [0, 1, 2].map(i => (g && g[que] ? g[que][i] : 0) + (ido && ido[que] ? ido[que][i]*queda : 0));

    const asiente = haciendo_que_si() ? GESTOS.asiente.hace((t - entiende)/GESTOS.asiente.dura, 0, {}).cabeza : null;

    /* --- la postura: el peso de un pie a otro, y la respiracion --- */
    const vaiven = calma ? 0 : .010*Math.sin(t*.52) + .004*Math.sin(t*1.13 + 1.3), balanceo = calma ? 0 : .005*Math.sin(t*.41 + .7);
    respira += ((fase === 'habla' ? 1.5 : 1) - respira)*hacia(.02);
    const aire = Math.sin(t*1.55)*respira;                              // de -1 (sin aire) a 1 (lleno)
    // Al oir se echa un poco hacia delante, al pensar se gira y al hablar el torso acompana a la cabeza: de lo uno a lo otro va, no salta.
    const quiere_cab = fase === 'oye' ? .045 : 0, quiere_giro = fase === 'habla' ? cabeza.giro*GIRO*.18 : fase === 'piensa' ? -.05 : 0;
    porte.vc += ((quiere_cab - porte.cabeceo)*PORTE*PORTE - porte.vc*2*PORTE)*dt; porte.cabeceo += porte.vc*dt;
    porte.vg += ((quiere_giro - porte.giro)*PORTE*PORTE - porte.vg*2*PORTE)*dt; porte.giro += porte.vg*dt;
    const torso = [porte.cabeceo + balanceo*-.8, porte.giro, -vaiven*.8], del_gesto = suman('torso');
    for(let i = 0; i < 3; i++) torso[i] += del_gesto[i];
    // La cadera gira sobre el apoyo y, con ella, todo lo de arriba. Lo que se desplaza va en los ejes y en las unidades de quien la lleva.
    // Con un gesto que mueve el cuerpo entero, el vaiven se para: los pies estan donde diga el.
    const cu = g && g.cuerpo && g.cuerpo.manda > 0 ? g.cuerpo : null, libre = cu ? 1 - cu.manda : 1, ph = H.Hips.sitio;
    const Dv = q_gesto(balanceo*libre, 0, vaiven*libre), giro_c = cu && cu.giro || 0, Dg = q_eje(EJE_Y, giro_c), inclina = cu && cu.inclina || [0, 0, 0];
    const Dr = q_por(Dg, q_por(Dv, q_gesto(...inclina)));
    const esta = suma(apoyo, q_gira(Dg, suma(q_gira(Dv, resta(ph, apoyo)), por(cu && cu.cadera || [0, 0, 0], talla))));
    const va = q_gira(q_inv(lleva_cadera), resta(esta, ph));
    cadera[0] = va[0]*suyas; cadera[1] = va[1]*suyas; cadera[2] = va[2]*suyas;
    giros.Hips = q_por(q_inv(lleva_cadera), q_por(Dr, H.Hips.mundo));
    for(const n of HUESOS_PIERNAS) giros[n] = H[n].local;
    for(const pie of ['LeftFoot', 'RightFoot']) if(H[pie]) giros[pie] = sobre(pie, q_inv(Dv));      // los pies, planos en el suelo
    if(cu) for(const clave in piernas){
      const P = piernas[clave], pisa = planta(P, cu.pies ? cu.pies[clave] : QUIETO, esta, Dr, giro_c);
      for(const n in pisa) giros[P.L + n] = q_entre(giros[P.L + n], pisa[n], cu.manda);
    }
    const reparto = {Spine: .3, Spine1: .35, Spine2: .35};
    for(const n in reparto){
      const k = reparto[n], pecho = n === 'Spine' ? 0 : -aire*.012;
      giros[n] = sobre(n, q_gesto(torso[0]*k + pecho, torso[1]*k, torso[2]*k));
    }

    /* --- la cabeza sobre el cuello --- */
    const gc = suman('cabeza').map((x, i) => x + (asiente ? asiente[i] : 0)), pendiente = g && g.frente !== undefined ? g.frente : 1;      // de espaldas no se tuerce hacia quien la mira
    const cab = [cabeza.cabeceo*CABECEO*pendiente + gc[0] + aire*.006, cabeza.giro*GIRO*pendiente + gc[1], cabeza.ladeo*LADEO*pendiente + gc[2]];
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
      if(ido && ido[clave] && ido.peso*queda > .001) b = lleva_brazo(B, b, ido[clave], ido.peso*queda);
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
    const de_ojos = g && g.ojos || [0, 0], ox = tope(cabeza.ojos*pendiente + de_ojos[0], -1, 1)*.72, oy = tope(cabeza.ojos_y*pendiente + de_ojos[1], -1, 1)*.62;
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
    if(ido && ido.formas) for(const n in ido.formas) pon(n, ido.formas[n]*queda);
    for(const n in formas) formas[n] = tope(formas[n], 0, 1);
    salida.boca = boca;
    return salida;
  }

  return {
    paso, gesto, pide, puede,
    dice(texto, lado){                                 // lo que va a decir: si la frase pide un gesto y no acaba de hacer otro
      const nombre = pista(texto, lado);
      if(nombre === 'asiente' && !actual && haciendo_que_si()) return nombre;        // ya esta diciendo que si
      return nombre && !calma && t > descansa_hasta && gesto(nombre) ? nombre : '';
    },
    pedido: () => !!(actual && actual.pedido),          // si lo que hace se lo ha pedido la persona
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
  crea, pista, GESTOS: Object.freeze(Object.keys(GESTOS)),
  // Desde que encuadre se ve bien un gesto: 'rostro', 'medio' o 'entero'.
  se_ve: nombre => (GESTOS[nombre] || {}).se_ve || 'medio',
  HACEN_FALTA: Object.freeze(HACEN_FALTA.slice()), FORMAS: Object.freeze(FORMAS.slice()),
  // Para las pruebas, y para afinar las posturas mirandolas: las tablas de verdad, que aqui si se pueden tocar.
  _: {GESTOS, POSTURAS: {REPOSO, HABLA_BAJO, HABLA_ALTO, PIENSA, PIENSA_APOYO, SALUDA_POR, AL_PECHO}, PALMAS, SALUDO, VUELTA, PISADAS},
});
})();
