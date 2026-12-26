'use strict';
/* La presencia de LIV: un retrato que vive. Gira la cabeza sobre el cuello con los
   hombros quietos, mira antes de volverse, parpadea, respira, mueve la boca con la voz
   y atiende a donde esta el raton.

   No sabe nada del motor. Recibe dos cosas de fuera y nada mas:
     LivCara.estado('espera' | 'oye' | 'piensa' | 'habla')
     LivCara.voz(0..1)          cuanto suena la voz en este instante
   y LivCara.lecturas([{t, v}, ...]), que escribe junto al retrato: solo se leen cuando
   la ventana es estrecha y el panel «Sentidos» no cabe. LivCara.nivel() dice cuanto
   suena, ya suavizado.

   La cabeza gira con WebGL. Sin WebGL se queda de frente y lo demas sigue igual.
   El retrato es una cara generada, no la de ninguna persona ni personaje.

   Si el equipo puede, LIV se ve de cuerpo entero: ui/cuerpo.js pinta su figura en tres dimensiones
   encima del retrato y se lo dice aqui (LivCara.cuerpo(motor)). Desde ese momento el retrato deja de
   pintarse, lo que llega de fuera se le pasa a ella y lo que se pregunta (la boca, la cabeza) lo
   contesta ella. Hacia fuera no cambia nada: todos siguen hablando con LivCara. Si su figura se va
   (LivCara.cuerpo(null)), sigue el retrato, que no ha dejado de estar al tanto. LivCara.dice(texto)
   le cuenta lo que va diciendo, por si lo acompana con un gesto; el retrato no hace nada con ello.

   Y lo que la persona le pide que haga:
     LivCara.gesto(nombre)      uno de LivGestos.GESTOS (saluda, gira, reverencia...): true si su figura lo va a hacer
     LivCara.encuadre(nombre)   'rostro', 'medio' o 'entero', como con los botones: devuelve el que queda elegido
   Las dos dan false si quien esta es el retrato: ni hace gestos ni se le puede ver mas que la cara. */
const LivCara = (() => {
const lienzo = document.getElementById('nucleo'), pincel = lienzo.getContext('2d');

/* ---------- el retrato ----------
   Dibujar una cara con codigo da, como mucho, una ilustracion. Para que sea realista
   hace falta una imagen de verdad. Aqui se le dan los tonos de la ventana: cada punto
   conserva su claridad y toma el color que le toca entre la sombra y la luz. Como las
   cinco fotos pasan por la misma tabla, casan entre si al parpadear y al hablar. */
const FUENTES = {
  base:     '/rostro.jpg',
  busto:    '/busto.jpg',
  cerrados: '/cerrados.jpg',
  boca1:    '/boca1.jpg',
  boca2:    '/boca2.jpg',
};
/* Los tonos, de la sombra a la luz: cada uno, un color y a que claridad le toca (de 0 a 1).
   Los pone la hoja de estilos en --retrato, para que el color de la ventana se cambie en
   un solo sitio; si no los da, valen estos. Van claros, sin sombras duras: la sombra mas
   honda de la foto se queda en un azul medio. No se funde con el fondo por su sombra: se
   recorta por su silueta (silueta.png). */
const TONOS_DE_SERIE = '#2b5a9f 0, #5282c2 .11, #8fb6e3 .35, #cfe2f6 .67, #ffffff 1';
const NEGRO = 5, BLANCO = 222;         // la claridad de la foto que se toma por sombra y por luz
function lee_tonos(texto){
  const paradas = [];
  for(const trozo of String(texto || '').split(',')){
    const m = /#([0-9a-f]{6})\s+([\d.]+)/i.exec(trozo);
    if(m) paradas.push([+m[2], [0, 2, 4].map(i => parseInt(m[1].slice(i, i + 2), 16))]);
  }
  return paradas.length >= 2 ? paradas.sort((a, b) => a[0] - b[0]) : null;
}
/* Lo que lleva puesto (el traje) toma otros tonos, los de la tela: con los de la piel, un
   hombro bien iluminado pareceria desnudo. Donde esta lo dice atuendo.png (blanco = traje)
   y sus tonos, --atuendo en la hoja de estilos. */
const ATUENDO_DE_SERIE = '#0d3f80 0, #1757ac .12, #3f83d6 .36, #93bfec .68, #e3f0fb 1';
const de_la_hoja = nombre => typeof getComputedStyle === 'function'
  ? getComputedStyle(document.documentElement).getPropertyValue(nombre) : '';
function tabla(tonos){                               // de cada claridad, su color
  const t = new Uint8ClampedArray(256*3);
  for(let v = 0; v < 256; v++){
    const k = Math.min(1, Math.max(0, (v - NEGRO)/(BLANCO - NEGRO)));
    let i = 1;
    while(i < tonos.length - 1 && k > tonos[i][0]) i++;
    const [a, ca] = tonos[i - 1], [b, cb] = tonos[i], f = b > a ? Math.min(1, Math.max(0, (k - a)/(b - a))) : 0;
    for(let c = 0; c < 3; c++) t[v*3 + c] = ca[c] + (cb[c] - ca[c])*f;
  }
  return t;
}
const TONOS = lee_tonos(de_la_hoja('--retrato')) || lee_tonos(TONOS_DE_SERIE);
const FONDO = TONOS[0][1];
const TABLA = tabla(TONOS);
const TABLA_ATUENDO = tabla(lee_tonos(de_la_hoja('--atuendo')) || lee_tonos(ATUENDO_DE_SERIE));
const CAPAS = {};                                   // cada foto, ya con los tonos de la ventana
const capa = document.createElement('canvas');     // lo que se ve en este instante
let lista = false;
function carga(nombre, src, atuendo){
  const img = new Image();
  img.onload = () => {
    CAPAS[nombre] = preparar(img, atuendo);
    if(nombre === 'base') lista = true;
  };
  img.onerror = () => {};                           // sin esa variante, no parpadea: no se rompe
  img.src = src;
}
for(const [nombre, src] of Object.entries(FUENTES)) if(nombre !== 'busto') carga(nombre, src);
let corte = null;                                   // el traje, como recorte: para que nada de la cara lo pise
{ // El busto espera a saber donde esta el traje; si esa imagen no llega, va entero con los tonos de la piel.
  const donde = new Image();
  donde.onload = () => {
    const lona = document.createElement('canvas');
    lona.width = lienzo.width; lona.height = lienzo.height;
    const g = lona.getContext('2d');
    g.drawImage(donde, 0, 0, lona.width, lona.height);
    const px = g.getImageData(0, 0, lona.width, lona.height), d = px.data;
    for(let i = 0; i < d.length; i += 4){ d[i + 3] = d[i]; d[i] = d[i + 1] = d[i + 2] = 0; }
    g.putImageData(px, 0, 0);
    corte = lona;
    carga('busto', FUENTES.busto, donde);
  };
  donde.onerror = () => carga('busto', FUENTES.busto);
  donde.src = '/atuendo.png';
}
function preparar(img, atuendo){
  const lona = document.createElement('canvas');
  const W = lona.width = lienzo.width, H = lona.height = lienzo.height;
  const g = lona.getContext('2d');
  let m = null;                                     // cuanto de traje hay en cada punto, de 0 a 255
  if(atuendo){
    g.drawImage(atuendo, 0, 0, W, H);
    m = g.getImageData(0, 0, W, H).data;
  }
  g.drawImage(img, 0, 0, W, H);
  const px = g.getImageData(0, 0, W, H), d = px.data;
  for(let i = 0; i < d.length; i += 4){
    const k = Math.round(d[i]*.299 + d[i + 1]*.587 + d[i + 2]*.114)*3, f = m ? m[i]/255 : 0;
    for(let c = 0; c < 3; c++) d[i + c] = TABLA[k + c] + (TABLA_ATUENDO[k + c] - TABLA[k + c])*f;
  }
  g.putImageData(px, 0, 0);
  return lona;
}

/* Donde se cambia la imagen, en fracciones del lienzo: x, y, ancho, alto. */
const ZONA_OJOS = [.26, .40, .58, .17];
const ZONA_BOCA = [.36, .63, .36, .18];
function zona(g, lona, [x,y,w,h], alfa){
  if(!lona || alfa <= .01) return;
  const W = capa.width, H = capa.height;
  g.globalAlpha = Math.min(1, alfa);
  g.drawImage(lona, x*W, y*H, w*W, h*H, x*W, y*H, w*W, h*H);
  g.globalAlpha = 1;
}

/* El parpadeo. Dos cosas lo hacen natural: que el parpado BAJE (un borde que
   recorre el ojo de arriba abajo, no un fundido entre dos fotos) y el ritmo:
   baja con calma, se queda un instante, y sube todavia mas despacio. */
const DURA = .62;                       // segundos, de principio a fin
let prox = 3.5, cierre = -1, cerrado = 0;
const blando = k => k*k*(3 - 2*k);      // arranca y frena suave
function curva_parpado(k){
  if(k <= 0 || k >= 1) return 0;
  if(k < .36) return blando(k/.36);               // baja
  if(k < .44) return 1;                           // un instante cerrado
  return 1 - blando((k - .44)/.56);               // sube, mas lento
}
function parpadeo(){
  if(cierre < 0 && t > prox){ cierre = t; prox = t + (Math.random() < .06 ? .9 : 4 + Math.random()*5); }
  if(cierre < 0) return 0;
  const k = (t - cierre) / DURA;
  if(k >= 1){ cierre = -1; return 0; }
  return curva_parpado(k);
}
/* La forma de cada ojo, medida sobre el retrato (en pixeles de la foto, 576 de
   ancho): las dos comisuras, cuanto sube el borde del parpado con el ojo abierto,
   cuanto baja la linea de pestanas al cerrar, y donde empieza la piel del parpado. */
const FORMA = [
  {a:[203,337], b:[277,348], abre:-17.5, cierra:7.5, ancla:310},
  {a:[363,350], b:[432,341], abre:-17.5, cierra:6.5, ancla:314},
];
const PESTANAS = 12;                    // lo que cuelgan las pestanas bajo el borde
/* El parpado no es una cortina: es la piel del parpado cerrado, plegada. En cada
   columna del ojo se toma esa piel y se encoge hasta donde llega el borde en ese
   instante. El borde es un arco que se va aplanando y bajando, y las pestanas
   viajan en el. Al final lo que queda es, exactamente, la foto de ojos cerrados. */
function ojos(g, c){
  const piel = CAPAS.cerrados;
  if(!piel || c <= .004) return;
  const K = capa.width / 576, entra = Math.min(1, c / .1);
  for(const o of FORMA){
    const x0 = Math.min(o.a[0], o.b[0]) * K, x1 = Math.max(o.a[0], o.b[0]) * K;
    const ya = (o.a[0] < o.b[0] ? o.a[1] : o.b[1]) * K, yb = (o.a[0] < o.b[0] ? o.b[1] : o.a[1]) * K;
    const ancla = o.ancla * K;
    for(let x = Math.floor(x0); x < x1; x += 2){
      const u = ((x + 1) - (x0 + x1)/2) / ((x1 - x0)/2), f = 1 - u*u;
      if(f <= 0) continue;
      const cuerda = ya + (yb - ya) * (u + 1)/2;
      const abierto = cuerda + o.abre * K * f, cerrado_y = cuerda + o.cierra * K * f;
      const borde = abierto + (cerrado_y - abierto) * c;
      g.globalAlpha = entra * Math.min(1, (1 - Math.abs(u)) * 7);     // en las comisuras no hay costura
      // la piel: desde donde nace el parpado hasta el borde
      g.drawImage(piel, x, ancla, 2, cerrado_y - ancla, x, ancla, 2, borde - ancla);
      // las pestanas: cortas con el ojo abierto, largas al cerrarse
      const largo = PESTANAS * K;
      g.drawImage(piel, x, cerrado_y, 2, largo, x, borde, 2, largo * (.3 + .7*c));
    }
  }
  g.globalAlpha = 1;
  // Y en el ultimo tramo, todo lo demas que cambia al cerrar (el parpado de abajo,
  // las pestanas de fuera) entra fundido: ahi ya casi no hay diferencia.
  zona(g, piel, ZONA_OJOS, (c - .78) / .22);
}

/* La boca. Abre con la voz y cierra en las pausas.
   El nivel de la voz dice CUANDO se mueve; como se mueve lo pone un compas de silabas,
   porque el nivel solo no articula: el de un archivo que suena se queda pegado arriba,
   el que da ElevenLabs llega tan suavizado que no baja entre silabas, y la voz del
   navegador no se deja medir.
   El nivel llega ademas muy distinto segun de donde venga, asi que se mide contra lo mas
   alto que ha sonado hace poco: una voz floja tambien abre la boca del todo. Antes se
   media en absoluto y sin compas: una voz normal no pasaba de la boca entreabierta, que
   apenas se distingue de la cerrada, y parecia que no movia los labios. */
let boca = 0, techo = .3, media = 0, cerrada = true;
let silaba = {desde: 0, hasta: 0, abre: 0};
const SUELO = .07;                       // por debajo de esto no se sube mas el volumen: seria abrir la boca con ruido
function apertura(){
  if(fase !== 'habla'){ cerrada = true; return 0; }
  const dt = ritmo*.016;
  techo = Math.max(SUELO, fuerza, techo*(1 - dt*.25));     // lo mas alto reciente: baja despacio
  media += (fuerza - media)*Math.min(1, dt/.2);            // lo de los ultimos 200 ms
  // Calla, o el sonido se viene abajo (el final de una silaba, una consonante): cierra.
  if(fuerza < techo*.14 || fuerza < media*.5){ cerrada = true; return 0; }
  // Una silaba: abre, cierra y deja un instante la boca cerrada antes de la siguiente.
  // Tras un cierre empieza otra en el acto: la boca abre cuando vuelve el sonido.
  if(cerrada || t >= silaba.hasta){
    const calla = !cerrada && Math.random() < .1;
    silaba = {desde: t, hasta: t + (calla ? .12 + Math.random()*.10 : .17 + Math.random()*.10),
              abre: calla ? 0 : .6 + Math.random()*.4};
    cerrada = false;
  }
  const k = (t - silaba.desde)/(silaba.hasta - silaba.desde);
  return k > .74 ? 0 : Math.min(1, (.65 + .35*fuerza/techo)*silaba.abre*Math.sin(Math.PI*k/.74)*1.3);
}
function componer(){
  capa.width = lienzo.width; capa.height = lienzo.height;
  const g = capa.getContext('2d');
  g.drawImage(CAPAS.base, 0, 0);
  mirada(g);
  const pide = apertura();
  boca += (pide - boca) * hacia(pide > boca ? .5 : .38);   // abre de golpe, cierra algo mas despacio
  zona(g, CAPAS.boca1, ZONA_BOCA, boca * 3.2);
  zona(g, CAPAS.boca2, ZONA_BOCA, (boca - .28) * 1.9);
  cerrado = parpadeo();
  ojos(g, cerrado);
}

/* La mirada: lo de dentro de cada ojo (el iris, el blanco, los reflejos) se desplaza
   dentro de su abertura, que no se mueve. Asi los ojos miran a un lado sin tocar la cara. */
const MIRA_X = 6.5, MIRA_Y = 3.5, PARPADO_BAJO = 9;      // pixeles de la foto con la mirada al maximo
function mirada(g){
  if(Math.abs(cabeza.ojos) < .02 && Math.abs(cabeza.ojos_y) < .02) return;
  const K = capa.width / 576, dx = cabeza.ojos*MIRA_X*K, dy = cabeza.ojos_y*MIRA_Y*K;
  for(const o of FORMA){
    const [a, b] = o.a[0] < o.b[0] ? [o.a, o.b] : [o.b, o.a];
    const arco = (cuanto) => { for(let i = 0; i <= 12; i++){ const u = i/6 - 1, f = 1 - u*u;
      const x = (a[0] + (b[0]-a[0])*i/12)*K, y = (a[1] + (b[1]-a[1])*i/12 + cuanto*f)*K; puntos.push([x, y]); } };
    const puntos = []; arco(o.abre + 1.5);
    const arriba = puntos.splice(0); arco(PARPADO_BAJO);
    g.save(); g.beginPath();
    arriba.forEach(([x,y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y));
    puntos.reverse().forEach(([x,y]) => g.lineTo(x, y));
    g.closePath(); g.clip();
    const x0 = (a[0] - 12)*K, y0 = (Math.min(a[1], b[1]) + o.abre - 8)*K, w = (b[0] - a[0] + 24)*K, h = (PARPADO_BAJO - o.abre + 22)*K;
    g.drawImage(CAPAS.base, x0, y0, w, h, x0 + dx, y0 + dy, w, h);
    g.restore();
  }
}

/* Atiende un poco a donde esta el raton: es lo que mas presencia da por menos. Se mide
   desde ella, que esta a un lado de la ventana: con el raton en lo que dice, mira hacia alli. */
const mira = {x:0, y:0, hx:0, hy:0};
let cuerpo = null;                      // su figura de cuerpo entero (ui/cuerpo.js), cuando esta lista: entonces pinta ella
addEventListener('mousemove', e => {
  const tope = v => Math.max(-1, Math.min(1, v));
  let x, y;                             // donde tiene la cara en la ventana
  if(cuerpo && cuerpo.rostro){ const c = cuerpo.rostro(); x = c.x; y = c.y; }
  else { const r = lienzo.getBoundingClientRect(); x = r.left + r.width/2; y = r.top + r.height*.4; }
  mira.hx = tope((e.clientX - x)/innerWidth*1.2);
  mira.hy = tope((e.clientY - y)/innerHeight*1.6);
});

const lista_lecturas = document.getElementById('lecturas');   // solo se lee con la ventana estrecha
// Quien pide menos movimiento en su sistema: ni interferencias ni vueltas de cabeza por su cuenta.
const CALMA = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;

let fase = 'espera', fuerza = 0, t = 0, suave = 0;
let antes = performance.now(), ritmo = 1;      // ritmo: cuantos cuadros de 60 Hz han pasado
const hacia = f => 1 - Math.pow(1 - f, ritmo); // un acercamiento que no depende de los hercios

/* ---------- el busto ----------
   La cara compuesta (con su parpadeo, su boca y su mirada) se pone en su sitio sobre
   el busto: el mismo rostro, con cuello y hombros alrededor. */
const BUSTO = {x:130, y:88, w:461, h:563};     // donde cae el retrato dentro del busto de 720x880
let velo = null;
const escena = document.createElement('canvas'), recorte = document.createElement('canvas'), pluma = document.createElement('canvas');
(function prepara_busto(){
  escena.width = lienzo.width; escena.height = lienzo.height;
  recorte.width = pluma.width = BUSTO.w; recorte.height = pluma.height = BUSTO.h;
  // Del retrato compuesto solo se toman los ojos y la boca: es lo unico que cambia. Lo demas ya esta en el busto.
  // La boca, justa: al abrirse cambia de .44 a .64 a lo ancho y de .71 a .83 a lo alto. Mas ancho, el parche
  // traeria el cuello y el fondo del retrato, que ya no son los del busto (ahora ahi esta el cuello del traje).
  const g = pluma.getContext('2d');
  g.fillStyle = '#000'; g.filter = 'blur(7px)';
  g.fillRect(.22*BUSTO.w, .385*BUSTO.h, .66*BUSTO.w, .20*BUSTO.h);
  g.fillRect(.40*BUSTO.w, .66*BUSTO.h, .28*BUSTO.w, .20*BUSTO.h);
  // Y un velo que tapa el fondo de la foto alli donde no esta ella: detras solo queda el color de la ventana.
  const img = new Image();
  img.onload = () => {
    velo = document.createElement('canvas'); velo.width = escena.width; velo.height = escena.height;
    const v = velo.getContext('2d'); v.drawImage(img, 0, 0, velo.width, velo.height);
    const px = v.getImageData(0, 0, velo.width, velo.height), d = px.data;
    for(let i = 0; i < d.length; i += 4){
      // Se entra un poco en la silueta: el borde de la foto es claro y dejaria un cerco de luz.
      const k = Math.min(1, Math.max(0, (d[i]/255 - .45)/.40)), dentro = k*k*(3 - 2*k);
      d[i + 3] = 255*(1 - dentro); d[i] = FONDO[0]; d[i + 1] = FONDO[1]; d[i + 2] = FONDO[2];
    }
    v.putImageData(px, 0, 0);
  };
  img.src = '/silueta.png';
})();
function compone_busto(){
  const r = recorte.getContext('2d');
  r.globalCompositeOperation = 'copy'; r.drawImage(capa, 0, 0, BUSTO.w, BUSTO.h);
  r.globalCompositeOperation = 'destination-in'; r.drawImage(pluma, 0, 0);
  // Y por debajo de la barbilla manda el traje: la cara no lo pisa.
  if(corte){ r.globalCompositeOperation = 'destination-out'; r.drawImage(corte, -BUSTO.x, -BUSTO.y); }
  const g = escena.getContext('2d');
  g.globalCompositeOperation = 'copy'; g.drawImage(CAPAS.busto, 0, 0);
  g.globalCompositeOperation = 'source-over'; g.drawImage(recorte, BUSTO.x, BUSTO.y);
  // El fondo de la foto se quita: queda transparente y detras se ve la ventana. Asi, al girar,
  // la cabeza no arrastra un trozo de fondo por encima del traje.
  if(velo){ g.globalCompositeOperation = 'destination-out'; g.drawImage(velo, 0, 0); g.globalCompositeOperation = 'source-over'; }
}

/* ---------- la cabeza gira dentro del cuello del traje ----------
   El busto se tiende sobre una malla con su relieve (la nariz delante, las sienes y
   el cuello detras) y se pinta en dos capas. Primero el traje, quieto: los hombros no
   se retuercen, solo suben y bajan al respirar. Encima la cabeza, que gira de verdad sobre
   el eje del cuello, entera, y asoma del cuello alto. Cual es cual lo dice atuendo.png; sin
   esa imagen se pinta de una vez, y el cuello se retuerce poco a poco hacia los hombros. */
const lona_gl = document.createElement('canvas');
const GIRO = .36, CABECEO = .19, LADEO = .11;   // radianes con el gesto al maximo: unos 21, 11 y 6 grados
const RELIEVE = {de:-.06, a:.30};               // lo que significan el negro y el blanco de relieve.png, en anchos
const MALLA = [120, 147];
let gl = null, u_ang = null, u_capa = null, relieve_listo = false, atuendo_listo = false, n_indices = 0;
(function prepara_giro(){
  lona_gl.width = lienzo.width; lona_gl.height = lienzo.height;
  try{ gl = lona_gl.getContext('webgl', {premultipliedAlpha:true, alpha:true, antialias:true, depth:true}); }
  catch(e){ gl = null; }
  if(!gl) return;
  // Si la grafica retira el contexto (pasa al suspender el equipo), se queda de frente: no se rompe.
  lona_gl.addEventListener('webglcontextlost', e => { e.preventDefault(); relieve_listo = false; gl = null; });
  const sombra = (tipo, fuente) => { const x = gl.createShader(tipo); gl.shaderSource(x, fuente); gl.compileShader(x); return x; };
  const prog = gl.createProgram();
  gl.attachShader(prog, sombra(gl.VERTEX_SHADER, `
    attribute vec3 p;                    // donde cae en el busto (x, y) y cuanto sobresale (z)
    uniform vec4 ang;                    // giro, cabeceo, ladeo (radianes) y respiracion
    uniform mediump float capa;          // que se pinta: 0 el traje, 1 la cabeza, -1 todo de una vez
    varying vec2 uv;
    const float ASP = ${(lienzo.height/lienzo.width).toFixed(4)}, CAMARA = 2.4;
    const vec2 EJE = vec2(.5135, .45);   // el eje del cuello, y la altura de las orejas
    const float NUCA = .64;              // la base del craneo: de ahi cuelga el ladeo
    void main(){
      uv = p.xy;
      float w0 = 1. - p.z/CAMARA;
      vec3 q = vec3((p.x - EJE.x)*w0, (EJE.y - p.y)*ASP*w0, p.z);
      // cuanto sigue a la cabeza cada punto: la capa de la cabeza, del todo; la del traje, nada.
      // De una vez: todo lo de la barbilla hacia arriba, nada los hombros, y el cuello a medias.
      float sigue = capa < -.5 ? smoothstep(.775, .625, p.y) : capa;
      float a = ang.x*sigue, b = ang.y*sigue, c = ang.z*sigue;
      float yn = (EJE.y - NUCA)*ASP;
      vec2 r = vec2(q.x, q.y - yn);
      q.x = r.x*cos(c) - r.y*sin(c); q.y = r.x*sin(c) + r.y*cos(c) + yn;
      q = vec3(q.x*cos(a) + q.z*sin(a), q.y, q.z*cos(a) - q.x*sin(a));
      q = vec3(q.x, q.y*cos(b) - q.z*sin(b), q.z*cos(b) + q.y*sin(b));
      q.y += ang.w*(.0016 + .0050*(1. - sigue));          // al respirar suben los hombros, y un poco todo
      float w = 1. - q.z/CAMARA;
      gl_Position = vec4((q.x/w + EJE.x - .5)*2., (q.y/w/ASP + .5 - EJE.y)*2., -q.z, 1.);
    }`));
  gl.attachShader(prog, sombra(gl.FRAGMENT_SHADER, `
    precision mediump float;
    varying vec2 uv;
    uniform sampler2D cara, donde;       // el busto, y donde esta el traje (blanco)
    uniform mediump float capa;
    void main(){
      vec4 c = texture2D(cara, uv);
      float m = texture2D(donde, uv).r;
      // En el corte, el traje llega entero hasta la mitad y la cabeza se desvanece despues:
      // de frente no queda costura, y al girar la barbilla tiene el borde suave.
      float a = capa < -.5 ? 1. : capa < .5 ? smoothstep(0., .5, m) : 1. - smoothstep(.5, 1., m);
      if(c.a*a < .004) discard;          // lo que no se ve no tapa a lo de detras
      gl_FragColor = c*a;
    }`));
  gl.linkProgram(prog);
  if(!gl.getProgramParameter(prog, gl.LINK_STATUS)){ gl = null; return; }
  gl.useProgram(prog);
  gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
  for(const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
                       [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
  gl.enable(gl.DEPTH_TEST);
  gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);     // una capa sobre otra, y sobre la ventana
  u_ang = gl.getUniformLocation(prog, 'ang'); u_capa = gl.getUniformLocation(prog, 'capa');
  gl.uniform1i(gl.getUniformLocation(prog, 'cara'), 0); gl.uniform1i(gl.getUniformLocation(prog, 'donde'), 1);
  const donde = new Image();
  donde.onload = () => {
    if(!gl) return;
    gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    for(const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
                         [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, donde);
    gl.activeTexture(gl.TEXTURE0);
    atuendo_listo = true;
  };
  donde.src = '/atuendo.png';
  const sitio = gl.getAttribLocation(prog, 'p');
  const img = new Image();
  img.onload = () => {
    const [nx, ny] = MALLA, lee = document.createElement('canvas');
    lee.width = nx + 1; lee.height = ny + 1;
    const g = lee.getContext('2d'); g.drawImage(img, 0, 0, nx + 1, ny + 1);
    const gris = g.getImageData(0, 0, nx + 1, ny + 1).data;
    const puntos = new Float32Array((nx + 1)*(ny + 1)*3), caras = new Uint16Array(nx*ny*6);
    for(let j = 0, k = 0; j <= ny; j++) for(let i = 0; i <= nx; i++, k++){
      puntos[k*3] = i/nx; puntos[k*3 + 1] = j/ny;
      puntos[k*3 + 2] = RELIEVE.de + gris[k*4]/255*(RELIEVE.a - RELIEVE.de);
    }
    for(let j = 0, k = 0; j < ny; j++) for(let i = 0; i < nx; i++){
      const a = j*(nx + 1) + i, b = a + 1, c = a + nx + 1, d = c + 1;
      caras[k++] = a; caras[k++] = c; caras[k++] = b; caras[k++] = b; caras[k++] = c; caras[k++] = d;
    }
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, puntos, gl.STATIC_DRAW);
    gl.enableVertexAttribArray(sitio); gl.vertexAttribPointer(sitio, 3, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, caras, gl.STATIC_DRAW);
    n_indices = caras.length; relieve_listo = true;
  };
  img.src = '/relieve.png';
})();
function girada(){
  if(!gl || !relieve_listo) return escena;             // sin WebGL se queda de frente
  try{ return gira_gl(); }
  catch(e){ gl = null; return escena; }
}
function gira_gl(){
  gl.activeTexture(gl.TEXTURE0);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, escena);
  gl.uniform4f(u_ang, cabeza.giro*GIRO, cabeza.cabeceo*CABECEO, cabeza.ladeo*LADEO, Math.sin(t*1.05));
  gl.viewport(0, 0, lona_gl.width, lona_gl.height);
  gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  if(!atuendo_listo){                                  // sin saber donde esta el traje, todo de una vez
    gl.uniform1f(u_capa, -1); gl.drawElements(gl.TRIANGLES, n_indices, gl.UNSIGNED_SHORT, 0);
    return lona_gl;
  }
  gl.uniform1f(u_capa, 0); gl.drawElements(gl.TRIANGLES, n_indices, gl.UNSIGNED_SHORT, 0);     // el traje, quieto
  gl.clear(gl.DEPTH_BUFFER_BIT);                                                              // la cabeza va siempre encima
  gl.uniform1f(u_capa, 1); gl.drawElements(gl.TRIANGLES, n_indices, gl.UNSIGNED_SHORT, 0);
  return lona_gl;
}

/* ---------- los gestos ----------
   Hay un sitio al que atiende (a donde mira). Los ojos llegan primero, de un salto; la
   cabeza los sigue con su peso, y al llegar los ojos vuelven al centro. Con un cambio
   grande de mirada, parpadea. Y nunca esta del todo quieta. */
const cabeza = {giro:0, cabeceo:0, ladeo:0, cerca:0, ojos:0, ojos_y:0, vg:0, vc:0, vl:0};
let atiende = {giro:0, cabeceo:0}, atiende_hasta = 0, asiente = -1, fase_antes = 'espera', clavada = null;
let mira_antes = 0, tic = {x:0, y:0, hasta:0}, cabezada = -1, cabezada_prox = 3;
function gesto(dt){
  let giro, cabeceo, ladeo, cerca, brio = 5;
  if(fase === 'oye'){             // te atiende: de frente, la cabeza un poco ladeada, la barbilla baja, y asiente de vez en cuando
    giro = 0; cabeceo = .28; ladeo = .55; cerca = .035;
    if(cabezada < 0 && t > cabezada_prox){ cabezada = 0; cabezada_prox = t + 2.2 + Math.random()*2.5; }
  } else if(fase === 'piensa'){   // aparta la mirada a un lado y arriba, como quien busca la respuesta
    giro = -.78; cabeceo = -.48; ladeo = -.35; cerca = 0; brio = 3.8;
  } else if(fase === 'habla'){    // te habla a ti: acompana lo que dice con la cabeza y marca los acentos
    giro = Math.sin(t*.83)*.30 + Math.sin(t*1.9)*.10;
    cabeceo = .05 + (suave - .3)*.55 + Math.sin(t*1.31)*.08; ladeo = Math.sin(t*.57)*.35; cerca = .015 + suave*.02; brio = 7;
  } else {                        // en espera: mira al frente y, cada poco, se vuelve hacia un lado
    if(t > atiende_hasta){
      atiende = CALMA ? {giro:0, cabeceo:0} : Math.random() < .4 ? {giro:(Math.random() - .5)*.2, cabeceo:(Math.random() - .5)*.2}
              : {giro:(Math.random() < .5 ? -1 : 1)*(.45 + Math.random()*.5), cabeceo:(Math.random() - .5)*.6};
      atiende_hasta = t + 2.5 + Math.random()*4;
    }
    giro = atiende.giro; cabeceo = atiende.cabeceo; ladeo = 0; cerca = 0; brio = 4.2;
  }
  giro += mira.x*.5; cabeceo += mira.y*.3;             // y atiende a donde esta el raton
  // nunca del todo quieta: un vaiven lento, distinto en cada eje
  giro += Math.sin(t*.37)*.035 + Math.sin(t*.91 + 1)*.02; cabeceo += Math.sin(t*.29 + 2)*.04; ladeo += Math.sin(t*.23 + 4)*.10;
  if(Math.abs(giro - mira_antes) > .45 && cierre < 0) cierre = t;      // un cambio grande de mirada: parpadea
  mira_antes = giro;
  if(fase_antes === 'oye' && fase !== 'oye' && fase !== 'espera') asiente = 0;      // te ha entendido: asiente
  fase_antes = fase;
  let empuje = 0;
  if(asiente >= 0){ asiente += dt; const k = asiente/.9; if(k >= 1) asiente = -1; else { empuje = Math.sin(k*Math.PI*2)*.8*(1 - k); brio = 11; } }
  if(cabezada >= 0){ cabezada += dt; const k = cabezada/.7; if(k >= 1 || fase !== 'oye') cabezada = -1; else { empuje += Math.sin(k*Math.PI)*.28; brio = 8; } }
  const mira_giro = Math.max(-1.15, Math.min(1.15, giro)), mira_cab = Math.max(-1.1, Math.min(1.1, cabeceo));
  // la cabeza no llega del todo a donde miran los ojos, y se ladea un poco al volverse
  const a_giro = mira_giro*.86, a_cab = mira_cab*.86 + empuje, a_lad = ladeo - cabeza.giro*.22;
  if(clavada){ Object.assign(cabeza, clavada, {vg:0, vc:0, vl:0}); return; }
  cabeza.vg += ((a_giro - cabeza.giro)*brio*brio - cabeza.vg*2*brio)*dt; cabeza.giro += cabeza.vg*dt;
  cabeza.vc += ((a_cab - cabeza.cabeceo)*brio*brio - cabeza.vc*2*brio)*dt; cabeza.cabeceo += cabeza.vc*dt;
  cabeza.vl += ((a_lad - cabeza.ladeo)*16 - cabeza.vl*8)*dt; cabeza.ladeo += cabeza.vl*dt;
  cabeza.cerca += (cerca - cabeza.cerca)*hacia(.06);
  // los ojos: van a donde atiende antes que la cabeza, y de vez en cuando dan un saltito
  if(t > tic.hasta) tic = Math.random() < .5 ? {x:0, y:0, hasta:t + .8 + Math.random()*2}
                                              : {x:(Math.random() - .5)*.5, y:(Math.random() - .5)*.4, hasta:t + .25 + Math.random()*.6};
  const ox = Math.max(-1, Math.min(1, (mira_giro - cabeza.giro)*1.7 + tic.x + (fase === 'piensa' ? -.25 : 0)));
  const oy = Math.max(-1, Math.min(1, (mira_cab - (cabeza.cabeceo - empuje))*1.4 + tic.y + (fase === 'piensa' ? -.5 : 0)));
  cabeza.ojos += (ox - cabeza.ojos)*hacia(.42); cabeza.ojos_y += (oy - cabeza.ojos_y)*hacia(.42);
}

let lenta = false, cuesta = 0;
function pintar(){
  requestAnimationFrame(pintar);
  const ahora = performance.now();
  if(ahora - antes < (lenta || fase === 'espera' ? 31 : 15)) return;
  const dt = Math.min(.05, Math.max(0, (ahora - antes)/1000)); antes = ahora;
  ritmo = dt / .016; t += dt;
  suave += (fuerza - suave)*hacia(.16);
  mira.x += (mira.hx - mira.x)*hacia(.05); mira.y += (mira.hy - mira.y)*hacia(.05);
  // Con su figura delante, el retrato no se pinta: aqui solo se lleva la cuenta de la voz y del raton.
  if(cuerpo){ cuerpo.mira(mira.x, mira.y); return; }
  if(!lista) return;

  const W = lienzo.width, H = lienzo.height, c = W/2;
  gesto(dt);
  componer();
  // Con el busto, la cabeza gira sobre el cuello. Sin el, el retrato solo, de frente.
  const cara = CAPAS.busto ? (compone_busto(), girada()) : capa;
  pincel.globalCompositeOperation = 'source-over';
  pincel.globalAlpha = 1;
  pincel.clearRect(0, 0, W, H);
  // Se acerca un poco al atender. La imagen no se desliza ni se ladea: la que se mueve es ella.
  const cerca = 1 + cabeza.cerca;
  pincel.save();
  pincel.translate(c, H*.6); pincel.scale(cerca, cerca); pincel.translate(-c, -H*.6);
  pincel.drawImage(cara, 0, 0);
  if(suave > .02){                       // al hablar le sube un punto la luz, con la voz
    pincel.globalCompositeOperation = 'lighter';
    pincel.globalAlpha = Math.min(.12, suave*.14);
    pincel.drawImage(cara, 0, 0);
  }
  pincel.restore();
  // Si pintar un cuadro cuesta de verdad, se baja a 30 por segundo y ya no se sube.
  cuesta += (performance.now() - ahora - cuesta)*.05;
  if(cuesta > 13) lenta = true;
}
pintar();

// Lo que ha de saber hacer su figura para ocupar el sitio del retrato.
const DEL_CUERPO = ['estado', 'voz', 'mira', 'atiende', 'clava', 'cabeza', 'boca'];
return Object.freeze({
  estado(nueva){ fase = nueva; if(cuerpo) cuerpo.estado(nueva); },
  gira(){ return !!cuerpo || (!!gl && relieve_listo); },
  cabeza(){ return cuerpo ? cuerpo.cabeza() : {giro:cabeza.giro, cabeceo:cabeza.cabeceo, ladeo:cabeza.ladeo, ojos:cabeza.ojos, grados:cabeza.giro*GIRO*57.3}; },
  clava(p){ clavada = p || null; if(cuerpo) cuerpo.clava(clavada); },
  atiende(giro, cabeceo, segundos){ atiende = {giro, cabeceo}; atiende_hasta = t + segundos; if(cuerpo) cuerpo.atiende(giro, cabeceo, segundos); },
  voz(nivel){ fuerza = Math.max(0, Math.min(1, +nivel || 0)); if(cuerpo) cuerpo.voz(fuerza); },
  nivel(){ return suave; },
  boca(){ return cuerpo ? cuerpo.boca() : boca; },      // cuanto abre ahora, de 0 a 1
  dice(texto){ if(cuerpo && typeof cuerpo.dice === 'function') cuerpo.dice(texto); },
  gesto(nombre){ return !!cuerpo && typeof cuerpo.gesto === 'function' && cuerpo.gesto(nombre) === true; },
  encuadre(nombre){ return cuerpo && typeof cuerpo.encuadre === 'function' ? cuerpo.encuadre(nombre) : false; },
  // Su figura de cuerpo entero ocupa el sitio del retrato (o, con null, lo deja). Dice si se la ha aceptado.
  cuerpo(motor){
    if(!motor){ cuerpo = null; return true; }
    if(DEL_CUERPO.some(n => typeof motor[n] !== 'function')) return false;
    cuerpo = motor;
    motor.estado(fase); motor.voz(fuerza); motor.mira(mira.x, mira.y); motor.clava(clavada);
    return true;
  },
  lecturas(filas){
    if(!lista_lecturas) return;
    lista_lecturas.replaceChildren(...(filas || []).filter(f => f.t !== 'equipo').map(f => {
      const li = document.createElement('li');
      li.textContent = f.t + ' · ' + f.v;
      return li;
    }));
  },
});
})();
