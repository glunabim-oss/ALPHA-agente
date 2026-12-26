'use strict';
/* LIV de cuerpo entero: su figura en tres dimensiones, de pie en la ventana. Respira, escucha,
   piensa, habla moviendo los labios con la voz y acompana lo que dice con los brazos y las manos.

   Aqui no se decide nada de lo que hace: como se mueve lo dice ui/gestos.js (LivGestos), cuadro a
   cuadro. Esto carga el modelo (ui/liv.glb y sus imagenes), le pone su aspecto y lo pinta en su
   lienzo (#figura), encima del retrato. Hacia fuera no cambia nada: todos siguen hablando con
   LivCara. Cuando el cuerpo esta listo se lo dice (LivCara.cuerpo(motor)), y es ella quien le pasa
   en que esta, cuanto suena la voz y a donde atiende, y deja de pintar el retrato. Si el equipo no
   puede (sin WebGL2), o el modelo no llega o tarda, no pasa nada: sigue el retrato de siempre.

   Que se ve de ella (el encuadre): el rostro, medio cuerpo o entera. Lo elige la persona con los
   botones de #encuadres y se recuerda. La forma de la lente la pone la hoja de estilos, que dice
   ademas que toma le toca en cada momento (--toma, en .lente): junto a un panel, por ejemplo,
   siempre el rostro. Al cambiar, la camara viaja. La lente recorta lo que se ve (es un circulo, o un arco):
   su forma se mide aqui, y se le dice a quien la mueve para que una mano en alto no salga de ella.

   Lo que la persona le pide que haga (LivCara.gesto) se hace por orden y donde se vea: si se la ve
   demasiado cerca, la camara se aparta lo justo mientras dura, y vuelve. La lente y lo elegido no cambian.

   El aspecto es el de la hoja de diseno: lo pintado (la chaqueta, el cuello, el pantalon, las botas, el
   pelo) va con sus colores tal cual, sin luz; la piel, los ojos y la boca, con una luz que no esta en la
   escena, la lleva cada material: claro lo que mira a quien la ve (ui/liv-aspecto.json). El pelo lleva un
   dibujo por cada vista de la hoja (de frente, de lado y de espaldas) y se mezclan segun desde donde se
   mire su cabeza: asi, vista desde cada sitio, es la hoja. El mismo aspecto, con los mismos numeros, es el
   del visor del taller (taller/modelo/visor/aspecto.js): si se toca uno, se toca el otro. Aqui hay tres cosas
   de mas, porque ella se mueve y alli esta quieta: no se pintan las laminas sueltas del pelo, sus claros
   dejan ver pelo y no la ventana, y dentro de la boca hay sombra.

   three.js viaja con LIV en un solo archivo (ui/three.js, que deja LivTres): la ventana no pide nada
   a internet. El modelo puede cambiar (mas o menos puntos, imagenes de otro tamano, el pelo hecho de
   otra manera): aqui todo se mide del esqueleto y de la caja que ocupa, nada va de memoria. */
const LivCuerpo = (() => {
const lienzo = document.getElementById('figura'), selector = document.getElementById('encuadres');
const MALLA = '/liv.glb', ASPECTO = '/liv-aspecto.json', POSTURA = '/liv-postura-hoja.json';
// De cada material del modelo, su imagen. Un material que no este aqui no se pinta.
const IMAGENES = {
  cara: '/liv-cara.jpg', piel: '/liv-piel.jpg', ojos: '/liv-ojos.jpg', dientes: '/liv-dientes.jpg', lengua: '/liv-lengua.jpg',
  pelo: '/liv-pelo.png', chaqueta: '/liv-chaqueta.jpg', cuello: '/liv-cuello.jpg', pantalon: '/liv-pantalon.jpg', botas: '/liv-botas.jpg',
};
// El pelo por vistas (si ui/liv-aspecto.json lo dice): el color de cada una. Entonces liv-pelo.png no lleva color, sino los recortes.
const VISTAS = {frente: '/liv-pelo-frente.jpg', lado: '/liv-pelo-lado.jpg', espalda: '/liv-pelo-espalda.jpg'};
const RECORTADO = /pelo|pestanas/, TELA = /chaqueta|cuello|pantalon|botas/, PINTADO = /chaqueta|cuello|pantalon|botas|pelo/, BOCA = /dientes|lengua/;
const ENCUADRES = ['rostro', 'medio', 'entero'], RECUERDO = 'liv-encuadre';
const ESPERA = 25000;                   // ms: lo mas que se espera al modelo; si tarda mas, se queda el retrato
const DENSIDAD = 2, PUNTOS = 2.4e6;     // puntos del lienzo por punto de pantalla, como mucho; y puntos en total
const LENTISIMA = 58, AGUANTE = 8;      // ms entre cuadros (menos de 17 por segundo) que ya no valen, y los segundos seguidos que se aguantan asi
const ANGULO = 22;                      // grados que abarca la camara de arriba abajo: un objetivo largo, que no deforma
const VIAJE = .95;                      // segundos que tarda la camara de un encuadre a otro
const FRASE_VALE = 20000;               // ms: lo que se guarda una frase que aun no ha empezado a decir
const PEDIDO_VALE = 30000, A_LA_VEZ = 3; // ms: lo que se guarda un gesto pedido que no ha podido empezar (la ventana, oculta); y cuantos esperan, como mucho
const REPITE = 1.5;                     // segundos: el mismo gesto pedido otra vez antes de esto es el mismo encargo, dicho dos veces
const APARTADA = .6, SE_QUEDA = .45;    // cuanto del viaje de la camara ha de llevar para empezar un gesto pedido, y los segundos que se queda al acabar
const HACEN_FALTA = {rostro: 0, medio: 100, entero: 190};      // puntos de alto que ha de tener la lente para apartarse a ese encuadre: mas chica, ella se quedaria en nada
const FRASE_CALLA = .4, FRASE_TARDE = 1.6;      // segundos sin que crezca una frase a medias para darla por buena, y los que hay, ya hablando, para hacer su gesto
// Quien pide menos movimiento en su sistema: ni vaivenes ni gestos por su cuenta, y la camara no viaja: cambia.
const CALMA = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;

/* ---------- el aspecto ----------
   Cada punto toma el color de su imagen y la luz que le toca: s0 es lo que queda en lo que se vuelve de
   lado, k lo deprisa que cae, y la tercera, cuanto cuenta mirar al suelo. Lo pintado lleva [1, 1, 1]: sin luz. */
const VERTICES = `
#include <common>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
varying vec2 vUv;
varying vec3 vNormal;
varying vec3 vPos;
varying vec3 vArriba;
#ifdef BOCA
attribute float hondo;     // de los dientes de delante (0) a donde ya no llega la luz (1)
varying float vHondo;
#endif
void main(){
  vUv = uv;
#ifdef BOCA
  vHondo = hondo;
#endif
  #include <beginnormal_vertex>
  #include <morphinstance_vertex>
  #include <morphnormal_vertex>
  #include <skinbase_vertex>
  #include <skinnormal_vertex>
  #include <defaultnormal_vertex>
  #include <begin_vertex>
  #include <morphtarget_vertex>
  #include <skinning_vertex>
  #include <project_vertex>
  vNormal = normalize(transformedNormal);
  vPos = mvPosition.xyz;
  vArriba = normalize((viewMatrix*vec4(0., 1., 0., 0.)).xyz);
}`;
const COLORES = `
uniform sampler2D mapa;
uniform vec3 luz;          // s0, k, y cuanto cuenta mirar al suelo
uniform float corte;       // por debajo de esta opacidad, no se pinta
uniform float brillo;      // el destello del ojo
uniform float parpado;     // la sombra del parpado sobre el ojo
uniform float claridad;
uniform float reves;       // cuanto se oscurece la cara de dentro
#ifdef PELO
// El pelo lleva un color por cada vista de la hoja (mapa: de frente; mapa_lado; mapa_espalda) y, en cortes, lo que es
// pelo visto de frente (rojo), por su derecha (verde) y de espaldas (azul); por su izquierda vale lo de su derecha.
uniform sampler2D mapa_lado;
uniform sampler2D mapa_espalda;
uniform sampler2D cortes;
uniform vec4 pesos;           // desde donde se mira la cabeza: de frente, por su derecha, de espaldas, por su izquierda; suman 1
uniform vec3 hacia_frente;    // hacia donde mira la cabeza y hacia donde cae su derecha, vistos desde la camara
uniform vec3 hacia_derecha;
uniform float encara;         // cuanto manda, en cada punto, el dibujo al que ese punto mira
uniform float tapa;           // 0: el pelo; 1: la segunda pasada, la que lo deja opaco; 2: la tercera, lo que asoma por sus claros
#endif
varying vec2 vUv;
varying vec3 vNormal;
varying vec3 vPos;
varying vec3 vArriba;
#ifdef BOCA
varying float vHondo;
#endif
void main(){
  vec3 n = normalize(vNormal);
  float cara = gl_FrontFacing ? 1. : reves;
  if(!gl_FrontFacing) n = -n;
  vec3 v = normalize(-vPos);
  float cubre = 1.;                              // cuanto del punto de la pantalla ocupa: el borde del pelo va a medias
#ifdef PELO
  vec4 q = texture2D(cortes, vUv);
  q.a = textureLod(cortes, vUv, 0.).a;           // que pieza es, sin mezclarla con la de al lado al verse de lejos
  vec4 es = step(.5, q.rgbg);                    // de este punto, si es pelo para cada dibujo
  // De cada punto manda el dibujo al que ese punto mira, afinado por desde donde se mira: justo de frente, todo es el
  // dibujo de frente. Eso dice que se ve (lo que para el que manda es pelo) y de que color.
  float nf = dot(n, hacia_frente), nr = dot(n, hacia_derecha);
  vec4 w = pesos*(pow(max(vec4(nf, nr, -nf, -nr), 0.), vec4(encara)) + .003);
  w /= w.x + w.y + w.z + w.w;
  // El cuarto canal dice que es cada cosa: 1, la melena; .78, el mechon de la mejilla; por debajo de .64, una lamina
  // suelta. Esas laminas son planas y solo casan con la melena desde el sitio justo de su dibujo: sirven para medirla
  // contra la hoja (el visor del taller). Aqui la cabeza no esta quieta nunca y, en cuanto gira un par de grados, se
  // despegan y se ven flotando junto a la oreja y sobre la mejilla: no se pintan.
  if(q.a < .64) discard;
  float de_mechon = 1. - smoothstep(.84, .95, q.a);
  // Por su derecha, junto a la cara es pelo lo que lo es de frente o de lado (en el mechon, mire hacia donde mire).
  float lado = mix(max(q.g, q.r*max(smoothstep(.15, .45, nf), de_mechon)), q.g, smoothstep(.8, .97, pesos.y));
  // Lo que se sale del contorno de un dibujo solo se corta desde el sitio justo de ese dibujo.
  float manda = max(max(pesos.x, pesos.y), max(pesos.z, pesos.w));
  if(!gl_FrontFacing) cara *= mix(.42, 1., smoothstep(.88, .985, manda));       // por dentro, en sombra (salvo desde el sitio justo de un dibujo, que ya la trae)
  float hay = w.x*q.r + w.y*lado + w.z*q.b + w.w*q.g;
  cubre = clamp((hay - mix(.3, corte, smoothstep(.9, .985, manda)))/max(fwidth(hay), .03) + .5, 0., 1.);
  if(tapa > 1.5){
    if(cubre > .99 || de_mechon > .01 || max(es.y, es.z) < .5 || !gl_FrontFacing) discard;
    cara *= .4;
  } else if(cubre < .12) discard;
  vec4 wc = w*(es + .0001);
  wc /= wc.x + wc.y + wc.z + wc.w;
  vec4 t = vec4(wc.x*texture2D(mapa, vUv).rgb + (wc.y + wc.w)*texture2D(mapa_lado, vUv).rgb + wc.z*texture2D(mapa_espalda, vUv).rgb, 1.);
#else
  vec4 t = texture2D(mapa, vUv);
  if(t.a < corte) discard;
#endif
#ifdef BOCA
  t.rgb *= mix(vec3(.60, .63, .74), vec3(.035, .04, .075), smoothstep(0., 1., vHondo));      // dentro de la boca hay sombra, y azulada, como las suyas
#endif
  float frente = clamp(dot(n, v), 0., 1.);
  float l = (luz.x + (1. - luz.x)*pow(frente, luz.y))*(luz.z + (1. - luz.z)*smoothstep(-.6, .4, dot(n, vArriba)));
  l *= claridad*cara*(1. - parpado*smoothstep(.02, .42, dot(n, vArriba)));
  float destello = brillo*pow(max(dot(n, normalize(v + normalize(vec3(.32, .5, 1.)))), 0.), 220.);
#ifdef PELO
  cubre = max(cubre, tapa);
#endif
  gl_FragColor = vec4(t.rgb*l + destello, cubre);
}`;
// Si el pelo de este modelo va por vistas: lo dice su aspecto, con los nombres de las tres.
const por_vistas = aspecto => !!(aspecto.pelo && Array.isArray(aspecto.pelo.vistas) && Object.keys(VISTAS).every(v => aspecto.pelo.vistas.includes(v)));
// `textura(ruta)` da la textura de esa imagen: aqui se pide y se queda apuntada, y su imagen llega luego (viste).
function material(T, nombre, textura, aspecto){
  const pintado = PINTADO.test(nombre), recortado = RECORTADO.test(nombre), vistas = nombre === 'pelo' && por_vistas(aspecto);
  const l = (aspecto.luces || {})[nombre] || aspecto.luz;
  const m = new T.ShaderMaterial({
    name: nombre, vertexShader: VERTICES, fragmentShader: COLORES, side: recortado || TELA.test(nombre) ? T.DoubleSide : T.FrontSide,
    uniforms: {
      mapa: {value: textura(vistas ? VISTAS.frente : IMAGENES[nombre])},
      luz: {value: pintado ? new T.Vector3(1, 1, 1) : new T.Vector3(+l.s0, +l.k, nombre === 'cara' ? 1 : .8)},
      corte: {value: recortado ? .5 : 0},
      brillo: {value: nombre === 'ojos' ? .9 : 0}, parpado: {value: nombre === 'ojos' ? .55 : 0},
      claridad: {value: !pintado && /cara|piel/.test(nombre) ? +aspecto.claridad || 1 : 1},
      reves: {value: vistas ? 1 : nombre === 'pelo' ? .8 : .62},
    },
  });
  if(BOCA.test(nombre)) m.defines = {BOCA: 1};
  if(vistas){
    m.defines = {PELO: 1};
    // El borde del pelo va a medias, y el suavizado de bordes del lienzo reparte ese a medias entre sus muestras. La
    // opacidad que queda es la mayor de las dos (la suya o la de lo que ya hubiera): asi no abre un hueco en la cara de detras.
    Object.assign(m, {alphaToCoverage: true, blending: T.CustomBlending, blendEquation: T.AddEquation, blendSrc: T.OneFactor, blendDst: T.ZeroFactor,
                      blendEquationAlpha: T.MaxEquation, blendSrcAlpha: T.OneFactor, blendDstAlpha: T.OneFactor});
    Object.assign(m.uniforms, {
      mapa_lado: {value: textura(VISTAS.lado)}, mapa_espalda: {value: textura(VISTAS.espalda)}, cortes: {value: textura(IMAGENES[nombre])},
      pesos: {value: [1, 0, 0, 0]}, hacia_frente: {value: new T.Vector3(0, 0, 1)}, hacia_derecha: {value: new T.Vector3(-1, 0, 0)},
      tapa: {value: 0}, encara: {value: +aspecto.pelo.encara || 4},
    });
  }
  return m;
}
/* La boca por dentro. La luz de cada punto sale de hacia donde mira, y con eso solo la lengua y los dientes saldrian
   tan claros como la piel: una mancha plana al abrir. A cada punto suyo se le apunta lo hondo que esta, detras de los
   dientes de delante: a un par de centimetros ya no llega la luz. `m` es un metro de ella. */
const HONDO = .024;
function ahonda(T, mallas, m){
  const punto = new T.Vector3(), z = mallas.map(malla => {
    const sale = new Float32Array(malla.geometry.attributes.position.count);
    for(let i = 0; i < sale.length; i++) sale[i] = malla.getVertexPosition(i, punto).applyMatrix4(malla.matrixWorld).z;
    return sale;
  });
  const delante = z.reduce((mas, suyos) => suyos.reduce((a, b) => Math.max(a, b), mas), -Infinity);
  mallas.forEach((malla, k) => malla.geometry.setAttribute('hondo', new T.BufferAttribute(z[k].map(v => Math.min(1, (delante - v)/(HONDO*m))), 1)));
}
/* El reparto del borde del pelo se hace con la opacidad, y esa opacidad a medias se queda en el lienzo, que es
   transparente: donde un mechon acaba encima de otro, por ahi se colaria el fondo de la ventana (puntos claros en el
   pelo oscuro). Una segunda pasada, solo sobre lo que ya es pelo, deja su opacidad entera sin tocar el color. Es el
   mismo material con otra mezcla: asi cada punto cae justo donde cayo en la primera. */
function tapa_de(T, pelo){
  const m = pelo.clone();
  m.uniforms = Object.assign({}, pelo.uniforms, {tapa: {value: 1}});      // las imagenes y los pesos, los mismos y no una copia
  return Object.assign(m, {alphaToCoverage: false, depthFunc: T.EqualDepth, depthWrite: false, blendSrc: T.ZeroFactor, blendDst: T.OneFactor,
                           blendEquationAlpha: T.AddEquation, blendSrcAlpha: T.OneFactor, blendDstAlpha: T.ZeroFactor});
}
/* Los claros del pelo: donde el dibujo de frente ensena la oreja, la melena que le pasa por delante se corta. Al girar,
   la oreja se va de ahi y por el claro se veria la ventana, como si por dentro no hubiera nada. Una tercera pasada pinta
   lo cortado, en sombra, por detras de todo (solo donde el lienzo sigue vacio): lo que se ve es el pelo de dentro. */
function fondo_de(T, pelo){
  const m = pelo.clone();
  m.uniforms = Object.assign({}, pelo.uniforms, {tapa: {value: 2}});
  return Object.assign(m, {alphaToCoverage: false, depthWrite: false, blendEquationAlpha: T.AddEquation,
                           blendSrc: T.OneMinusDstAlphaFactor, blendDst: T.OneFactor, blendSrcAlpha: T.OneMinusDstAlphaFactor, blendDstAlpha: T.OneFactor});
}
/* Desde donde se mira la cabeza, para el pelo por vistas: cuanto pesa cada dibujo (de frente, por su derecha, de
   espaldas, por su izquierda; suman 1) y hacia donde mira ella y cae su derecha, vistos desde la camara. En reposo
   mira a +z y su derecha cae en -x; `reposo` es el inverso del giro que tenia entonces la cabeza en el mundo, y
   `afila`, lo deprisa que manda la vista desde la que se mira. Se llama en cada cuadro: no crea nada. */
function mira_el_pelo(u, camara, cabeza, reposo, afila, {giro, frente, derecha, hacia, sitio}){
  cabeza.getWorldQuaternion(giro).multiply(reposo);
  frente.set(0, 0, 1).applyQuaternion(giro); derecha.set(-1, 0, 0).applyQuaternion(giro);
  hacia.setFromMatrixPosition(camara.matrixWorld).sub(cabeza.getWorldPosition(sitio)).normalize();
  let f = hacia.dot(frente), d = hacia.dot(derecha);
  const h = Math.hypot(f, d);
  if(h < 1e-4){ f = 1; d = 0; } else { f /= h; d /= h; }              // justo desde arriba: vale el de frente
  const p = u.pesos.value;
  p[0] = Math.max(f, 0)**afila; p[1] = Math.max(d, 0)**afila; p[2] = Math.max(-f, 0)**afila; p[3] = Math.max(-d, 0)**afila;
  const suma = p[0] + p[1] + p[2] + p[3];
  for(let i = 0; i < 4; i++) p[i] /= suma;
  u.hacia_frente.value.copy(frente).transformDirection(camara.matrixWorldInverse);
  u.hacia_derecha.value.copy(derecha).transformDirection(camara.matrixWorldInverse);
}

/* ---------- traer el modelo ---------- */
const plazo = typeof AbortController === 'function' ? new AbortController() : null;
async function trae(ruta, como){
  const r = await fetch(ruta, plazo ? {signal: plazo.signal} : undefined);
  if(!r.ok) throw new Error(ruta + ': ' + r.status);
  return r[como]();
}
// Que la grafica acabe lo que tiene encargado, sin esperarla parados: mientras, la ventana sigue a lo suyo. Con la
// ventana oculta no se espera: no hay a quien estorbar, y alli los relojes van a uno por segundo (no llegaria a tiempo).
async function acaba(gl){
  const senal = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0);
  gl.flush();
  // se le pregunta (getSyncParameter); clientWaitSync, aun sin plazo, para la ventana hasta que la grafica contesta
  while(senal && !document.hidden && !gl.isContextLost() && gl.getSyncParameter(senal, gl.SYNC_STATUS) === gl.UNSIGNALED) await new Promise(si => setTimeout(si, 0));
  if(senal) gl.deleteSync(senal);
}
/* Las imagenes, una a una y sin parar la ventana: descomprimirlas, que es lo que cuesta, se hace fuera de su hilo
   (createImageBitmap), y hasta que la grafica no ha digerido una no se le sube otra. Los colores, tal cual vienen:
   sin convertirlos ni multiplicarlos por su transparencia. Una vez en la grafica, la copia suelta se tira: son
   muchas y grandes. Si deja de valer la pena (`vale`), se deja a medias. */
async function viste(vale = () => true){
  const llegan = [...texturas].map(([ruta, mapa]) => ({mapa, crudo: trae(ruta, 'blob')}));
  for(const {crudo} of llegan) crudo.catch(() => {});       // si falla una, se dice al llegarle el turno, no antes
  for(const {mapa, crudo} of llegan){
    const img = await createImageBitmap(await crudo, {imageOrientation: 'none', premultiplyAlpha: 'none', colorSpaceConversion: 'none'});
    if(!vale()){ img.close(); return; }
    mapa.image = img; mapa.needsUpdate = true;
    pintor.initTexture(mapa);
    mapa.image = null; img.close();                         // sin imagen: si se pintara antes de subirle otra, saldria vacia y no estropeada
    await acaba(pintor.getContext());
  }
}
const sin_prefijo = n => String(n || '').replace(/^mixamorig:?/, '');

/* ---------- lo que hay cuando esta lista ---------- */
let T = null, pintor = null, escena = null, camara = null, animador = null, reposo = null, postura = null, punto = null;
let huesos = {}, cadera = null, cadera0 = null, con_formas = [], suelo = 0;
const texturas = new Map();             // de cada imagen que lleva el modelo, su textura
let medidas = null;                     // el suelo, la cadera, los ojos y la coronilla: de ahi salen los encuadres
let montada = false, viva = false, rendida = false, a_mano = false, pide = 0;
let fase = 'espera', fuerza = 0, mira = {x: 0, y: 0};
let reloj = 0;                          // los segundos que lleva moviendose
let frase = {texto: '', servida: true, crece: false, llego: 0, cambio: 0, empezo: -1};      // lo que va diciendo: por si su principio pide un gesto
let elegido = 'rostro', toma = 'rostro', toma_vista = 0;
const vista = {arriba: 0, alto: 1}, viaje = {de: null, a: null, t: 1};
let pedidos = [], prestada = '', acabo = 0;     // lo que se le ha pedido hacer y aun espera; el encuadre que se toma mientras lo hace; y cuando acabo
let ultimo = {nombre: '', cuando: -9};
let forma = null, forma_vista = -9;     // lo que recorta la lente (recorte), y cuando se midio
let fija = null;                        // una camara puesta a mano (para retratarla de lado): {desde, hacia}
let ancho = 0, alto = 0, densidad = DENSIDAD;
let antes = 0, lenta = false, cuesta = 0, rato = 0, tarda = 16, visto = 0, mal = 0;

/* Los encuadres, de arriba abajo: de donde a donde se ve. `m` es un metro de ella (el modelo puede venir
   en otra medida): lo que hay del suelo a los ojos, entre 1,414. */
function encuadre(nombre){
  const {suelo, cadera: c, manos, tope, m} = medidas;
  if(nombre === 'entero') return {arriba: tope + .07*m, alto: tope - suelo + .20*m};
  if(nombre === 'medio') return {arriba: tope + .06*m, alto: tope - Math.min(c, manos) + .10*m};      // hasta debajo de las manos: que no las corte por la muneca
  return {arriba: tope + .03*m, alto: .37*m};
}
function lee_toma(){                    // lo que diga la hoja de estilos; si no dice nada, el rostro
  const lente = lienzo.closest ? lienzo.closest('.lente') : null;
  const dicho = lente && typeof getComputedStyle === 'function' ? getComputedStyle(lente).getPropertyValue('--toma').trim() : '';
  return ENCUADRES.includes(dicho) ? dicho : 'rostro';
}
function mueve_camara(dt){
  if(viaje.t < 1){
    viaje.t = Math.min(1, viaje.t + dt/VIAJE);
    const k = viaje.t*viaje.t*(3 - 2*viaje.t);
    vista.arriba = viaje.de.arriba + (viaje.a.arriba - viaje.de.arriba)*k;
    vista.alto = viaje.de.alto*Math.pow(viaje.a.alto/viaje.de.alto, k);      // el acercamiento, parejo a la vista
  }
  if(fija){
    camara.position.set(fija.desde[0], fija.desde[1], fija.desde[2]);
    camara.lookAt(fija.hacia[0], fija.hacia[1], fija.hacia[2]);
    return;
  }
  const y = vista.arriba - vista.alto/2, lejos = vista.alto/2/Math.tan(ANGULO*Math.PI/360);
  camara.position.set(medidas.x, y, medidas.z + lejos);
  camara.lookAt(medidas.x, y, medidas.z);
}
function encuadra(nombre, de_golpe){
  const a = encuadre(nombre);
  toma = nombre;
  if(de_golpe || CALMA){ vista.arriba = a.arriba; vista.alto = a.alto; viaje.t = 1; return; }
  viaje.de = {arriba: vista.arriba, alto: vista.alto}; viaje.a = a; viaje.t = 0;
}
// De 0 (se la ve de cerca) a 1 (entera): los gestos se hacen donde se vean.
const lejania = () => { const a = encuadre('rostro').alto, b = encuadre('entero').alto; return Math.max(0, Math.min(1, Math.log(vista.alto/a)/Math.log(b/a))); };

/* La forma de la lente: quien recorta el lienzo (el primero de sus mayores que esconde lo que se le sale) y lo redondas que
   son sus esquinas, tal y como las calcula la ventana. Devuelve media(y): lo que se ve a cada lado del centro del lienzo a `y`
   puntos de su borde de arriba (con las dos mitades desiguales, la que menos). Sin nadie que recorte, el lienzo entero. */
function recorte(){
  if(typeof getComputedStyle !== 'function') return null;
  let quien = lienzo.parentElement, e = null;
  while(quien && (e = getComputedStyle(quien)) && (!e.overflowX || e.overflowX === 'visible')) quien = quien.parentElement;
  if(!quien || !e) return null;
  const w = quien.clientWidth, h = quien.clientHeight, suya = quien.getBoundingClientRect(), mia = lienzo.getBoundingClientRect();
  if(!w || !h) return null;
  const x0 = suya.left + quien.clientLeft - mia.left, y0 = suya.top + quien.clientTop - mia.top;      // su esquina, desde la del lienzo
  // cada esquina, [de ancho, de alto]; en puntos o en tanto por ciento de la caja, y por dentro del borde
  const esquina = (lado, bx, by) => {
    const [a, b = a] = String(e['border' + lado + 'Radius'] || '0').trim().split(/\s+/), en = (v, de) => (parseFloat(v) || 0)*(/%$/.test(v) ? de/100 : 1);
    return [Math.max(0, en(a, quien.offsetWidth || w) - bx), Math.max(0, en(b, quien.offsetHeight || h) - by)];
  };
  const bx = quien.clientLeft || 0, by = quien.clientTop || 0;
  const [ai, ad, bd, bi] = ['TopLeft', 'TopRight', 'BottomRight', 'BottomLeft'].map(lado => esquina(lado, bx, by));
  // dos esquinas que no caben en un lado se encogen todas a una: asi las pinta la ventana
  const f = Math.min(1, w/(ai[0] + ad[0] || 1), w/(bi[0] + bd[0] || 1), h/(ai[1] + bi[1] || 1), h/(ad[1] + bd[1] || 1));
  const muerde = ([rx, ry], hondo) => { rx *= f; ry *= f; return hondo >= ry || !ry ? 0 : rx*(1 - Math.sqrt(Math.max(0, 1 - ((ry - hondo)/ry)**2))); };
  const centro = mia.width/2 - x0;
  return y => {
    y -= y0;
    if(y < 0 || y > h) return 0;
    return Math.max(0, Math.min(centro - Math.max(muerde(ai, y), muerde(bi, h - y)), w - Math.max(muerde(ad, y), muerde(bd, h - y)) - centro));
  };
}
// Cuanto se ve a cada lado de ella, en el mundo, a una altura y a una distancia: por la camara, y por lo que recorta la lente.
function se_ve(y, z){
  const t = Math.tan(ANGULO*Math.PI/360), medio = Math.max(1e-6, vista.alto/2 - (z - medidas.z)*t), baja = vista.arriba - vista.alto/2 + medio - y;
  if(baja < 0 || baja > medio*2) return 0;
  return (forma ? Math.min(ancho/2, forma(baja/(medio*2)*alto)) : ancho/2)/alto*medio*2;
}

/* El lienzo, a la medida de su sitio: con la densidad de la pantalla, acotada. */
function mide(){
  const w = lienzo.clientWidth, h = lienzo.clientHeight;
  if(!w || !h) return false;
  if(w === ancho && h === alto) return false;
  ancho = w; alto = h;
  const k = Math.min(densidad, typeof devicePixelRatio === 'number' ? devicePixelRatio : 1, Math.sqrt(PUNTOS/(w*h)));
  pintor.setSize(Math.max(1, Math.round(w*k)), Math.max(1, Math.round(h*k)), false);
  camara.aspect = w/h; camara.updateProjectionMatrix();
  return true;
}

/* El gesto que pida la frase, al empezar a decirla y una sola vez (si se quedo sin decir, ya no viene a cuento). La que
   llega a trozos no se juzga por el primero (con un "No" no se sabe si niega o si no lo sabe): se espera a la primera
   pausa, o a que deje de crecer. Y si justo entonces esta acabando otro gesto, se le da un momento. */
function atiende_la_frase(){
  if(pedidos.length || animador.pedido()) frase.servida = true;       // hace lo que se le ha pedido: lo que diga mientras tanto no le pide otra cosa
  if(frase.servida || fase !== 'habla') return;
  if(frase.empezo < 0) frase.empezo = reloj;
  const tarde = reloj - frase.empezo > FRASE_TARDE;
  if(performance.now() - frase.llego > FRASE_VALE){ frase.servida = true; return; }
  if(frase.crece && !tarde && reloj - frase.cambio < FRASE_CALLA && !/[^\s.,;:!?\u2026][.,;:!?\u2026]/.test(frase.texto)) return;
  const lado = hacia_lo_que_ensena();
  frase.servida = !LivGestos.pista(frase.texto, lado) || !!animador.dice(frase.texto, lado) || tarde;
}
// Hacia que lado de ella cae lo que ensena la ventana (lo que dice, un panel): hacia donde hay mas sitio. Con ella en medio, a ninguno.
function hacia_lo_que_ensena(){
  const r = lienzo.getBoundingClientRect(), todo = typeof innerWidth === 'number' ? innerWidth : 0;
  if(!todo) return 0;
  const sobra = (todo - r.left - r.width - r.left)/todo;      // su izquierda es la derecha de la ventana
  return sobra > .15 ? 1 : sobra < -.15 ? -1 : 0;
}
/* Lo que le pide la persona. De uno en uno y por orden: cada gesto espera a que acabe el de antes. Si desde donde se la ve no se
   veria, la camara se aparta primero, y el gesto empieza cuando ya va llegando; al acabar el ultimo, vuelve a lo elegido. */
function toma_para(nombre, tiene){
  const quiere = ENCUADRES.indexOf(LivGestos.se_ve(nombre)), ya = ENCUADRES.indexOf(tiene);
  let k = Math.max(quiere, ya);
  while(k > ya && alto < HACEN_FALTA[ENCUADRES[k]]) k--;
  return ENCUADRES[k];
}
function atiende_lo_pedido(){
  if(animador.pedido()){ acabo = reloj; return; }
  while(pedidos.length && performance.now() - pedidos[0].llego > PEDIDO_VALE) pedidos.shift();
  if(!pedidos.length){
    if(!prestada || reloj - acabo < SE_QUEDA) return;
    prestada = '';
    const suya = lee_toma();
    if(suya !== toma) encuadra(suya);
    return;
  }
  const suya = lee_toma(), donde = toma_para(pedidos[0].nombre, suya);
  prestada = donde === suya ? '' : donde;
  if(donde !== toma) encuadra(donde);
  if(viaje.t < APARTADA) return;
  acabo = reloj;
  animador.pide(pedidos.shift().nombre);
}
function pon_postura(pose){
  for(const n in pose.giros){ const h = huesos[n]; if(h) h.quaternion.fromArray(pose.giros[n]); }
  cadera.position.set(cadera0.x + pose.cadera[0], cadera0.y + pose.cadera[1], cadera0.z + pose.cadera[2]);
}
function avanza(dt){
  reloj += dt;
  atiende_lo_pedido();
  atiende_la_frase();
  if(reloj - forma_vista > .1){ forma_vista = reloj; forma = recorte(); }
  const pose = animador.paso(dt, {fase, voz: fuerza, mira, encuadre: lejania(), ancho: se_ve});
  pon_postura(pose);
  for(const m of con_formas) for(let i = 0; i < m.nombres.length; i++) m.pesos[i] = pose.formas[m.nombres[i]] || 0;
  mueve_camara(dt);
}
const pinta = () => pintor.render(escena, camara);

/* Un cuadro. Como el retrato: en espera, a 30 por segundo; al atender, a 60; y si el equipo no da, a 30
   siempre. Con la ventana oculta no se pinta. Si ni a 30 llega, y no es cosa de un momento (el equipo
   ocupado en otra cosa), primero se pinta con menos puntos y, si tampoco, se le deja el sitio al retrato. */
function cuadro(){
  pide = requestAnimationFrame(cuadro);
  if(!viva || a_mano) return;
  if(document.hidden){ antes = 0; return; }
  const ahora = performance.now();
  if(!antes){ antes = rato = ahora; return; }
  // lo que tarda la pantalla en pedir otro cuadro dice si el equipo puede con ella
  tarda += (Math.min(250, ahora - rato) - tarda)*.08; rato = ahora; visto++;
  const cambia = mide();
  if(ahora - toma_vista > 140){
    toma_vista = ahora;
    const dicha = prestada || lee_toma();
    if(dicha !== toma) encuadra(dicha);
  }
  if(!cambia && ahora - antes < (lenta || (fase === 'espera' && viaje.t >= 1) ? 31 : 15)) return;
  const pasado = Math.max(0, (ahora - antes)/1000), dt = Math.min(.05, pasado); antes = ahora;
  avanza(dt);
  pinta();
  cuesta += (performance.now() - ahora - cuesta)*.05;
  if(visto < 90) return;                                   // los primeros cuadros no cuentan: se esta montando todo
  if(!lenta && (cuesta > 13 || tarda > 26)){ lenta = true; visto = 0; mal = 0; return; }
  if(lenta && tarda > LENTISIMA){
    mal += Math.min(.25, pasado);                          // segundos seguidos sin llegar ni a esos cuadros
    if(mal > (densidad > 1 ? 3 : AGUANTE)){
      mal = 0; visto = 0; tarda = 34;
      if(densidad > 1){ densidad = 1; ancho = 0; }          // con menos puntos
      else rinde();                                         // ni asi: el retrato de siempre
    }
  } else mal = Math.max(0, mal - pasado);
}

/* ---------- ocupar el sitio del retrato, y dejarlo ---------- */
const motor = Object.freeze({
  estado(nueva){ fase = nueva; },
  voz(nivel){ fuerza = Math.max(0, Math.min(1, +nivel || 0)); },
  mira(x, y){ mira.x = +x || 0; mira.y = +y || 0; },
  atiende(giro, cabeceo, segundos){ animador.atiende(giro, cabeceo, segundos); },
  clava(p){ animador.clava(p || null); },
  // Lo que va diciendo. La que llega a trozos empieza por uno vacio y crece: es una sola frase, y cuenta una vez. La que
  // llega entera (en la conversacion fluida) es siempre otra, aunque diga lo mismo que la de antes.
  dice(texto){
    texto = String(texto || '').slice(0, 120);
    const nueva = {texto, servida: !texto, crece: !texto, llego: performance.now(), cambio: reloj, empezo: -1};
    if(!texto || !frase.crece || !texto.startsWith(frase.texto)){ frase = nueva; return; }
    if(!frase.texto) frase = Object.assign(nueva, {crece: true});                // su primer trozo
    else if(texto !== frase.texto){ frase.texto = texto; frase.cambio = reloj; }
  },
  // Lo que la persona pide que haga: true si lo va a hacer. Con "menos movimiento", los que son puro movimiento no.
  gesto(nombre){
    if(!viva || !animador.puede(nombre)) return false;
    if(nombre === ultimo.nombre && reloj - ultimo.cuando < REPITE) return true;
    if(pedidos.length >= A_LA_VEZ) return false;
    ultimo = {nombre, cuando: reloj};
    pedidos.push({nombre, llego: performance.now()});
    return true;
  },
  encuadre: nombre => nombre === undefined ? elegido : elige(nombre),
  cabeza: () => animador.cabeza(),
  boca: () => animador.boca(),
  rostro(){                             // donde tiene la cara en la ventana: desde ahi se mide a donde atiende
    const r = lienzo.getBoundingClientRect(), p = punto.set(medidas.x, medidas.ojos, medidas.z).project(camara);
    return {x: r.left + (p.x + 1)/2*r.width, y: r.top + (1 - p.y)/2*r.height};
  },
});
function ocupa(){
  if(viva || rendida || !pintor || pintor.getContext().isContextLost()) return;
  if(typeof LivCara !== 'object' || typeof LivCara.cuerpo !== 'function' || !LivCara.cuerpo(motor)) return;
  viva = true; antes = 0; visto = 0;
  document.body.dataset.encuadre = elegido;                // la hoja de estilos le da su forma a la lente y ensena el selector
  encuadra(lee_toma(), true);
  if(!pide) cuadro();
}
function deja(){
  if(!viva) return;
  viva = false;
  pedidos = []; prestada = ''; ultimo = {nombre: '', cuando: -9};
  delete document.body.dataset.encuadre;
  if(typeof LivCara === 'object' && typeof LivCara.cuerpo === 'function') LivCara.cuerpo(null);
}
function rinde(){                       // el equipo no puede con ella: se suelta todo y sigue el retrato
  rendida = true;
  deja();
  if(pide){ cancelAnimationFrame(pide); pide = 0; }
  suelta();
}
// La grafica retira el contexto, o lo devuelve vacio: entonces se le suben otra vez las imagenes, y vuelve ella. Puede
// volver a retirarlo a medio subirlas: esa vuelta no vale (lo subido se ha perdido), y se empieza de cero con la siguiente.
let vuelta = 0;
function pierde(e){
  e.preventDefault();                   // sin esto no lo devolveria nunca
  vuelta++;
  if(montada) deja(); else rinde();     // a medio montar no se espera: se queda el retrato
}
async function revive(){
  if(!montada || rendida) return;
  const esta = ++vuelta, vale = () => esta === vuelta && !rendida && !pintor.getContext().isContextLost();
  try{
    await viste(vale);
    if(vale()){ ancho = 0; ocupa(); }
  }catch(e){ if(vale()) rinde(); }
}
function suelta(){
  if(plazo) plazo.abort();
  if(!pintor) return;
  try{
    if(escena) escena.traverse(o => { if(o.geometry) o.geometry.dispose(); if(o.material) o.material.dispose(); });
    for(const mapa of texturas.values()) mapa.dispose();
    pintor.dispose(); pintor.forceContextLoss();
  }catch(e){}
  pintor = null; escena = null;
}

/* ---------- el encuadre que elige la persona ---------- */
function elige(nombre){
  if(!ENCUADRES.includes(nombre)) return elegido;
  elegido = nombre;
  prestada = '';                        // si se habia apartado para hacer algo, manda lo que elija
  try{ localStorage.setItem(RECUERDO, nombre); }catch(e){}                  // sin sitio donde recordarlo, vale hasta cerrar
  if(selector) for(const b of selector.querySelectorAll('button')) b.setAttribute('aria-pressed', String(b.dataset.encuadre === nombre));
  if(viva) document.body.dataset.encuadre = nombre;
  toma_vista = 0;                       // que la camara se entere ya
  return elegido;
}
try{ elige(localStorage.getItem(RECUERDO) || 'rostro'); }catch(e){ elige('rostro'); }
if(selector) selector.addEventListener('click', e => {
  const b = e.target && e.target.closest ? e.target.closest('button') : null;
  if(b && b.dataset.encuadre) elige(b.dataset.encuadre);
});

/* ---------- el arranque ---------- */
async function arranca(){
  if(!lienzo || typeof LivTres !== 'object' || typeof LivGestos !== 'object' || typeof fetch !== 'function') return;
  T = LivTres.THREE;
  let gl = null;
  try{ gl = lienzo.getContext('webgl2', {alpha: true, antialias: true, premultipliedAlpha: true, depth: true, stencil: false}); }
  catch(e){ gl = null; }
  if(!gl) return;                                          // sin WebGL2, el retrato de siempre
  pintor = new T.WebGLRenderer({canvas: lienzo, context: gl, alpha: true, antialias: true, premultipliedAlpha: true});
  pintor.setClearColor(0x000000, 0);
  const tope_de_espera = setTimeout(() => { if(!viva) rinde(); }, ESPERA);
  try{
    // Si la grafica retira el contexto (pasa al suspender el equipo), vuelve el retrato; si lo devuelve, vuelve ella.
    // A medio montar no: lo que ya se le hubiera subido se ha perdido, y se queda el retrato.
    lienzo.addEventListener('webglcontextlost', pierde);
    lienzo.addEventListener('webglcontextrestored', revive);
    // Un clic en ella la calla, como en el retrato: se le pasa al lienzo de debajo, que es quien lo atiende.
    lienzo.addEventListener('click', () => { const retrato = document.getElementById('nucleo'); if(retrato) retrato.click(); });

    const [aspecto, dicha, crudo] = await Promise.all([trae(ASPECTO, 'json'), trae(POSTURA, 'json').catch(() => null), trae(MALLA, 'arrayBuffer')]);
    postura = dicha;
    const gltf = await new Promise((si, no) => new LivTres.GLTFLoader().parse(crudo, '', si, no));
    escena = new T.Scene(); escena.add(gltf.scene);
    const mallas = [];
    gltf.scene.traverse(o => { if(o.isMesh) mallas.push(o); else if(o.isBone) huesos[sin_prefijo(o.name)] = o; });
    // Cada material, con su imagen (o las suyas). Los que comparten nombre, el mismo.
    const textura = ruta => {
      if(!texturas.has(ruta)){
        const mapa = new T.Texture();
        mapa.flipY = false; mapa.colorSpace = T.NoColorSpace; mapa.anisotropy = 4;
        texturas.set(ruta, mapa);
      }
      return texturas.get(ruta);
    };
    const hechos = {};
    for(const malla of mallas){
      const n = malla.material && malla.material.name;
      malla.frustumCulled = false;                         // al moverse sale de la caja que tenia en reposo
      if(!IMAGENES[n]){ malla.visible = false; continue; }
      if(!hechos[n]) hechos[n] = material(T, n, textura, aspecto);
      malla.material = hechos[n];
      if(malla.morphTargetDictionary){
        const nombres = [];
        for(const [nombre, i] of Object.entries(malla.morphTargetDictionary)) nombres[i] = nombre;
        con_formas.push({nombres, pesos: malla.morphTargetInfluences});
      }
    }
    if(!Object.keys(hechos).length) throw new Error('sin materiales');
    await viste();

    // El esqueleto en reposo, para quien la mueve; y sus medidas, para la camara.
    escena.updateMatrixWorld(true);
    reposo = Object.entries(huesos).map(([nombre, o]) => ({nombre, local: o.quaternion.toArray(), pos: o.position.toArray(),
      mundo: o.getWorldQuaternion(new T.Quaternion()).toArray(), sitio: o.getWorldPosition(new T.Vector3()).toArray()}));
    cadera = huesos.Hips;
    if(!cadera) throw new Error('sin esqueleto');
    cadera0 = cadera.position.clone();
    const sitio = n => huesos[n] ? huesos[n].getWorldPosition(new T.Vector3()) : null;
    // La caja que ocupa, medida punto por punto y con su esqueleto: vale venga como venga el modelo (en metros
    // o en centimetros, con el armazon a escala). De ella salen el suelo que pisa y la coronilla.
    const caja = new T.Box3().setFromObject(gltf.scene, true), pc = sitio('Hips'), ojo = sitio('LeftEye') || sitio('Head'), otro = sitio('RightEye') || ojo;
    if(!(caja.max.y > caja.min.y)) throw new Error('sin malla');
    suelo = caja.min.y;
    crea_animador(Math.random);
    if(!animador) throw new Error('no se como mover este esqueleto');
    const ojos = (ojo.y + otro.y)/2;
    medidas = {suelo, tope: caja.max.y, cadera: pc.y, manos: pc.y, ojos, x: (ojo.x + otro.x)/2, z: (ojo.z + otro.z)/2, m: (ojos - caja.min.y)/1.414};
    ahonda(T, mallas.filter(malla => malla.visible && BOCA.test(malla.material.name)), medidas.m);
    camara = new T.PerspectiveCamera(ANGULO, 1, .05*medidas.m, 60*medidas.m);
    punto = new T.Vector3();
    // El pelo por vistas se pinta segun desde donde se mire la cabeza: se mira justo antes de pintarlo.
    if(hechos.pelo && hechos.pelo.defines && hechos.pelo.defines.PELO && huesos.Head){
      const pelo = hechos.pelo, afila = +aspecto.pelo.afila || 4, reposo_cabeza = huesos.Head.getWorldQuaternion(new T.Quaternion()).invert();
      const cuentas = {giro: new T.Quaternion(), frente: new T.Vector3(), derecha: new T.Vector3(), hacia: new T.Vector3(), sitio: new T.Vector3()};
      const pasadas = [tapa_de(T, pelo), fondo_de(T, pelo)];
      for(const malla of mallas) if(malla.material === pelo){
        malla.onBeforeRender = (_pintor, _escena, desde) => {
          mira_el_pelo(pelo.uniforms, desde, huesos.Head, reposo_cabeza, afila, cuentas);
          pelo.uniformsNeedUpdate = true;
        };
        pasadas.forEach((otra, i) => {
          const suya = malla.clone();
          suya.material = otra; suya.renderOrder = i + 1; suya.frustumCulled = false;       // cuando ya esta todo lo demas
          malla.parent.add(suya);
        });
      }
    }

    medidas.manos = donde_cuelgan() - .03*medidas.m;       // hasta la yema, que no tiene hueso (y al final: la saca de su postura de partida)

    // Todo montado antes de ensenarla: los programas de la grafica, hechos sin parar la ventana, y un primer cuadro,
    // que es el que mas cuesta. Se pinta con el lienzo escondido: la ventana no lo espera para pintarse ella.
    await acaba(gl);
    mide();
    encuadra(lee_toma(), true);
    avanza(0);
    if(gl.getExtension('KHR_parallel_shader_compile')) await pintor.compileAsync(escena, camara);
    else pintor.compile(escena, camara);
    await acaba(gl);
    lienzo.style.visibility = 'hidden';
    pinta();
    await acaba(gl);
    lienzo.style.visibility = '';
    clearTimeout(tope_de_espera);
    montada = true;
    if(!rendida) ocupa();
  }catch(e){
    clearTimeout(tope_de_espera);
    rinde();
  }
}
// Hasta donde le llegan las manos con los brazos colgando: a lo que baje el hueso mas bajo de sus dedos, en reposo.
function donde_cuelgan(){
  pon_postura(animador.paso(0, {fase: 'espera'}));
  escena.updateMatrixWorld(true);
  const donde = new T.Vector3();
  return Math.min(...Object.keys(huesos).filter(n => /Hand/.test(n)).map(n => huesos[n].getWorldPosition(donde).y));
}
function crea_animador(azar){
  animador = LivGestos.crea(reposo, {azar, calma: CALMA, postura, suelo});
}
arranca();

return Object.freeze({
  lista: () => viva,
  encuadre(nombre){ return nombre === undefined ? elegido : elige(nombre); },
  ENCUADRES: Object.freeze(ENCUADRES.slice()),
  // Para las pruebas, y para retratarla cuadro a cuadro: el reloj lo lleva quien llama.
  _: {
    a_mano(si = true){ a_mano = !!si; antes = 0; },
    cuadro(dt, quieta){ mide(); if(!quieta) avanza(dt); else mueve_camara(dt); pinta(); },
    semilla(n){ let s = n >>> 0 || 1; crea_animador(() => { s = (s*1103515245 + 12345) % 2147483648; return s/2147483648; }); return animador; },
    animador: () => animador,
    camara(desde, hacia){ fija = desde ? {desde, hacia} : null; },
    encuadra(nombre, de_golpe){ encuadra(nombre, de_golpe); },
    medidas: () => medidas && Object.assign({ancho, alto, densidad, lenta, toma, vista: Object.assign({}, vista)}, medidas),
    motor,
  },
});
})();
