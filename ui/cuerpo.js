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
   siempre el rostro. Al cambiar, la camara viaja.

   El aspecto es el de la hoja de diseno: lo pintado (la chaqueta, el pantalon, las botas, el pelo)
   va con sus colores tal cual, sin luz; la piel, los ojos y la boca, con una luz que no esta en la
   escena, la lleva cada material: claro lo que mira a quien la ve (ui/liv-aspecto.json).

   three.js viaja con LIV en un solo archivo (ui/three.js, que deja LivTres): la ventana no pide nada
   a internet. El modelo puede cambiar (mas o menos puntos, imagenes de otro tamano, el pelo hecho de
   otra manera): aqui todo se mide del esqueleto y de la caja que ocupa, nada va de memoria. */
const LivCuerpo = (() => {
const lienzo = document.getElementById('figura'), selector = document.getElementById('encuadres');
const MALLA = '/liv.glb', ASPECTO = '/liv-aspecto.json', POSTURA = '/liv-postura-hoja.json';
// De cada material del modelo, su imagen. Un material que no este aqui no se pinta.
const IMAGENES = {
  cara: '/liv-cara.jpg', piel: '/liv-piel.jpg', ojos: '/liv-ojos.jpg', dientes: '/liv-dientes.jpg', lengua: '/liv-lengua.jpg',
  pelo: '/liv-pelo.png', chaqueta: '/liv-chaqueta.jpg', pantalon: '/liv-pantalon.jpg', botas: '/liv-botas.jpg',
};
const RECORTADO = /pelo|pestanas/, TELA = /chaqueta|pantalon|botas/, PINTADO = /chaqueta|pantalon|botas|pelo/;
const ENCUADRES = ['rostro', 'medio', 'entero'], RECUERDO = 'liv-encuadre';
const ESPERA = 25000;                   // ms: lo mas que se espera al modelo; si tarda mas, se queda el retrato
const DENSIDAD = 2, PUNTOS = 2.4e6;     // puntos del lienzo por punto de pantalla, como mucho; y puntos en total
const LENTISIMA = 58, AGUANTE = 8;      // ms entre cuadros (menos de 17 por segundo) que ya no valen, y los segundos seguidos que se aguantan asi
const ANGULO = 22;                      // grados que abarca la camara de arriba abajo: un objetivo largo, que no deforma
const VIAJE = .95;                      // segundos que tarda la camara de un encuadre a otro
const FRASE_VALE = 20000;               // ms: lo que se guarda una frase que aun no ha empezado a decir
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
void main(){
  vUv = uv;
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
varying vec2 vUv;
varying vec3 vNormal;
varying vec3 vPos;
varying vec3 vArriba;
void main(){
  vec4 t = texture2D(mapa, vUv);
  if(t.a < corte) discard;
  vec3 n = normalize(vNormal);
  float cara = gl_FrontFacing ? 1. : reves;
  if(!gl_FrontFacing) n = -n;
  vec3 v = normalize(-vPos);
  float frente = clamp(dot(n, v), 0., 1.);
  float l = (luz.x + (1. - luz.x)*pow(frente, luz.y))*(luz.z + (1. - luz.z)*smoothstep(-.6, .4, dot(n, vArriba)));
  l *= claridad*cara*(1. - parpado*smoothstep(.02, .42, dot(n, vArriba)));
  float destello = brillo*pow(max(dot(n, normalize(v + normalize(vec3(.32, .5, 1.)))), 0.), 220.);
  gl_FragColor = vec4(t.rgb*l + destello, 1.);
}`;
function material(T, nombre, mapa, aspecto){
  const pintado = PINTADO.test(nombre), recortado = RECORTADO.test(nombre);
  const l = (aspecto.luces || {})[nombre] || aspecto.luz;
  return new T.ShaderMaterial({
    name: nombre, vertexShader: VERTICES, fragmentShader: COLORES, side: recortado || TELA.test(nombre) ? T.DoubleSide : T.FrontSide,
    uniforms: {
      mapa: {value: mapa},
      luz: {value: pintado ? new T.Vector3(1, 1, 1) : new T.Vector3(+l.s0, +l.k, nombre === 'cara' ? 1 : .8)},
      corte: {value: recortado ? .5 : 0},
      brillo: {value: nombre === 'ojos' ? .9 : 0}, parpado: {value: nombre === 'ojos' ? .55 : 0},
      claridad: {value: !pintado && /cara|piel/.test(nombre) ? +aspecto.claridad || 1 : 1},
      reves: {value: nombre === 'pelo' ? .8 : .62},
    },
  });
}

/* ---------- traer el modelo ---------- */
const plazo = typeof AbortController === 'function' ? new AbortController() : null;
async function trae(ruta, como){
  const r = await fetch(ruta, plazo ? {signal: plazo.signal} : undefined);
  if(!r.ok) throw new Error(ruta + ': ' + r.status);
  return r[como]();
}
function imagen(ruta){
  return new Promise((si, no) => {
    const img = new Image();
    img.onload = () => si(img);
    img.onerror = () => no(new Error(ruta));
    img.src = ruta;
  });
}
const sin_prefijo = n => String(n || '').replace(/^mixamorig:?/, '');

/* ---------- lo que hay cuando esta lista ---------- */
let T = null, pintor = null, escena = null, camara = null, animador = null, reposo = null, postura = null, punto = null;
let huesos = {}, cadera = null, cadera0 = null, con_formas = [];
let medidas = null;                     // el suelo, la cadera, los ojos y la coronilla: de ahi salen los encuadres
let viva = false, rendida = false, a_mano = false, pide = 0;
let fase = 'espera', fuerza = 0, mira = {x: 0, y: 0};
let frase = {texto: '', servida: true, llego: 0};      // lo que va diciendo: por si su principio pide un gesto
let elegido = 'rostro', toma = 'rostro', toma_vista = 0;
const vista = {arriba: 0, alto: 1}, viaje = {de: null, a: null, t: 1};
let fija = null;                        // una camara puesta a mano (para retratarla de lado): {desde, hacia}
let ancho = 0, alto = 0, densidad = DENSIDAD;
let antes = 0, lenta = false, cuesta = 0, rato = 0, tarda = 16, visto = 0, mal = 0;

/* Los encuadres, de arriba abajo: de donde a donde se ve. `m` es un metro de ella (el modelo puede venir
   en otra medida): lo que hay del suelo a los ojos, entre 1,414. */
function encuadre(nombre){
  const {suelo, cadera: c, tope, m} = medidas;
  if(nombre === 'entero') return {arriba: tope + .07*m, alto: tope - suelo + .20*m};
  if(nombre === 'medio') return {arriba: tope + .07*m, alto: tope - c + .13*m};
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

function avanza(dt){
  // El gesto que pida la frase, al empezar a decirla y una sola vez (si se quedo sin decir, ya no viene a cuento).
  if(!frase.servida && fase === 'habla'){
    frase.servida = true;
    if(performance.now() - frase.llego < FRASE_VALE) animador.dice(frase.texto);
  }
  const pose = animador.paso(dt, {fase, voz: fuerza, mira, encuadre: lejania()});
  for(const n in pose.giros){ const h = huesos[n]; if(h) h.quaternion.fromArray(pose.giros[n]); }
  cadera.position.set(cadera0.x + pose.cadera[0], cadera0.y + pose.cadera[1], cadera0.z + pose.cadera[2]);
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
    const dicha = lee_toma();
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
  // Lo que va diciendo. Llega a trozos (la misma frase, cada vez mas larga): cuenta su principio, y una vez.
  dice(texto){
    texto = String(texto || '').slice(0, 120);
    if(texto && frase.texto && texto.startsWith(frase.texto)){ frase.texto = texto; return; }      // sigue la misma
    frase = {texto, servida: !texto, llego: performance.now()};
  },
  cabeza: () => animador.cabeza(),
  boca: () => animador.boca(),
  rostro(){                             // donde tiene la cara en la ventana: desde ahi se mide a donde atiende
    const r = lienzo.getBoundingClientRect(), p = punto.set(medidas.x, medidas.ojos, medidas.z).project(camara);
    return {x: r.left + (p.x + 1)/2*r.width, y: r.top + (1 - p.y)/2*r.height};
  },
});
function ocupa(){
  if(viva || rendida || !pintor) return;
  if(typeof LivCara !== 'object' || typeof LivCara.cuerpo !== 'function' || !LivCara.cuerpo(motor)) return;
  viva = true; antes = 0; visto = 0;
  document.body.dataset.encuadre = elegido;                // la hoja de estilos le da su forma a la lente y ensena el selector
  encuadra(lee_toma(), true);
  if(!pide) cuadro();
}
function deja(){
  if(!viva) return;
  viva = false;
  delete document.body.dataset.encuadre;
  if(typeof LivCara === 'object' && typeof LivCara.cuerpo === 'function') LivCara.cuerpo(null);
}
function rinde(){                       // el equipo no puede con ella: se suelta todo y sigue el retrato
  rendida = true;
  deja();
  if(pide){ cancelAnimationFrame(pide); pide = 0; }
  suelta();
}
function suelta(){
  if(plazo) plazo.abort();
  if(!pintor) return;
  try{
    if(escena) escena.traverse(o => {
      if(o.geometry) o.geometry.dispose();
      if(o.material){ if(o.material.uniforms && o.material.uniforms.mapa.value) o.material.uniforms.mapa.value.dispose(); o.material.dispose(); }
    });
    pintor.dispose(); pintor.forceContextLoss();
  }catch(e){}
  pintor = null; escena = null;
}

/* ---------- el encuadre que elige la persona ---------- */
function elige(nombre){
  if(!ENCUADRES.includes(nombre)) return elegido;
  elegido = nombre;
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
    lienzo.addEventListener('webglcontextlost', e => { e.preventDefault(); deja(); });
    lienzo.addEventListener('webglcontextrestored', () => { ancho = 0; ocupa(); });
    // Un clic en ella la calla, como en el retrato: se le pasa al lienzo de debajo, que es quien lo atiende.
    lienzo.addEventListener('click', () => { const retrato = document.getElementById('nucleo'); if(retrato) retrato.click(); });

    const [aspecto, dicha, crudo] = await Promise.all([trae(ASPECTO, 'json'), trae(POSTURA, 'json').catch(() => null), trae(MALLA, 'arrayBuffer')]);
    postura = dicha;
    const gltf = await new Promise((si, no) => new LivTres.GLTFLoader().parse(crudo, '', si, no));
    escena = new T.Scene(); escena.add(gltf.scene);
    const mallas = [];
    gltf.scene.traverse(o => { if(o.isMesh) mallas.push(o); else if(o.isBone) huesos[sin_prefijo(o.name)] = o; });
    // Cada material, con su imagen. Los que comparten nombre, el mismo.
    const hechos = {}, esperan = [];
    for(const malla of mallas){
      const n = malla.material && malla.material.name;
      malla.frustumCulled = false;                         // al moverse sale de la caja que tenia en reposo
      if(!IMAGENES[n]){ malla.visible = false; continue; }
      if(!hechos[n]){
        const mapa = new T.Texture();
        mapa.flipY = false; mapa.colorSpace = T.NoColorSpace; mapa.anisotropy = 4;
        esperan.push(imagen(IMAGENES[n]).then(img => { mapa.image = img; mapa.needsUpdate = true; }));
        hechos[n] = material(T, n, mapa, aspecto);
      }
      malla.material = hechos[n];
      if(malla.morphTargetDictionary){
        const nombres = [];
        for(const [nombre, i] of Object.entries(malla.morphTargetDictionary)) nombres[i] = nombre;
        con_formas.push({nombres, pesos: malla.morphTargetInfluences});
      }
    }
    if(!Object.keys(hechos).length) throw new Error('sin materiales');
    await Promise.all(esperan);

    // El esqueleto en reposo, para quien la mueve; y sus medidas, para la camara.
    escena.updateMatrixWorld(true);
    reposo = Object.entries(huesos).map(([nombre, o]) => ({nombre, local: o.quaternion.toArray(), pos: o.position.toArray(),
      mundo: o.getWorldQuaternion(new T.Quaternion()).toArray(), sitio: o.getWorldPosition(new T.Vector3()).toArray()}));
    cadera = huesos.Hips;
    if(!cadera) throw new Error('sin esqueleto');
    cadera0 = cadera.position.clone();
    crea_animador(Math.random);
    if(!animador) throw new Error('no se como mover este esqueleto');
    const sitio = n => huesos[n] ? huesos[n].getWorldPosition(new T.Vector3()) : null;
    // La caja que ocupa, medida punto por punto y con su esqueleto: vale venga como venga el modelo (en metros
    // o en centimetros, con el armazon a escala). De ella salen el suelo y la coronilla.
    const caja = new T.Box3().setFromObject(gltf.scene, true), pc = sitio('Hips'), ojo = sitio('LeftEye') || sitio('Head'), otro = sitio('RightEye') || ojo;
    if(!(caja.max.y > caja.min.y)) throw new Error('sin malla');
    const ojos = (ojo.y + otro.y)/2;
    medidas = {suelo: caja.min.y, tope: caja.max.y, cadera: pc.y, ojos, x: (ojo.x + otro.x)/2, z: (ojo.z + otro.z)/2, m: (ojos - caja.min.y)/1.414};
    camara = new T.PerspectiveCamera(ANGULO, 1, .05*medidas.m, 60*medidas.m);
    punto = new T.Vector3();

    // Todo montado antes de ensenarla: los programas de la grafica, hechos sin parar la ventana, y un primer cuadro.
    mide();
    encuadra(lee_toma(), true);
    avanza(0);
    if(gl.getExtension('KHR_parallel_shader_compile')) await pintor.compileAsync(escena, camara);
    else pintor.compile(escena, camara);
    pinta();
    clearTimeout(tope_de_espera);
    if(!rendida) ocupa();
  }catch(e){
    clearTimeout(tope_de_espera);
    rinde();
  }
}
function crea_animador(azar){
  animador = LivGestos.crea(reposo, {azar, calma: CALMA, postura});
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
