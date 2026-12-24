'use strict';
/* La presencia de ALPHA: un busto vuelto holograma. Gira la cabeza sobre el cuello
   con los hombros quietos, mira antes de volverse, parpadea, respira, mueve la boca
   con la voz y sigue al raton.

   No sabe nada del motor. Recibe dos cosas de fuera y nada mas:
     AlphaCara.estado('espera' | 'oye' | 'piensa' | 'habla')
     AlphaCara.voz(0..1)          cuanto suena la voz en este instante
   y AlphaCara.lecturas([{t, v}, ...]), que solo pinta cuando la ventana es estrecha
   y el panel «Sentidos» no cabe. AlphaCara.nivel() dice cuanto suena, ya suavizado.

   La cabeza gira con WebGL. Sin WebGL se queda de frente y lo demas sigue igual.
   El retrato es una cara generada, no la de ninguna persona ni personaje. */
const AlphaCara = (() => {
const lienzo = document.getElementById('nucleo'), pincel = lienzo.getContext('2d');

/* ---------- la presencia ----------
   Dibujar una cara con codigo da, como mucho, una ilustracion. Para que sea
   realista hace falta una imagen de verdad; lo que se hace aqui es volverla
   holograma: un solo azul, bordes fundidos, barrido, interferencia y vida. */
const FUENTES = {
  base:     '/rostro.jpg',
  busto:    '/busto.jpg',
  cerrados: '/cerrados.jpg',
  boca1:    '/boca1.jpg',
  boca2:    '/boca2.jpg',
};
const CAPAS = {};                                   // cada retrato, ya hecho holograma
const capa = document.createElement('canvas');     // lo que se ve en este instante
let lista = false, faltan = Object.keys(FUENTES).length;
for(const [nombre, src] of Object.entries(FUENTES)){
  const img = new Image();
  img.onload = () => {
    CAPAS[nombre] = preparar(nombre === 'busto' ? aclara_hombros(img) : img);
    if(nombre === 'base') lista = true;
    faltan--;
  };
  img.onerror = () => { faltan--; };                // sin esa variante, no parpadea: no se rompe
  img.src = src;
}
/* El cuello y los hombros del busto salen oscuros: se les sube la luz antes de tenirlos,
   para que se vea que ellos estan quietos mientras la cabeza gira. */
function aclara_hombros(img){
  const W = lienzo.width, H = lienzo.height, lona = document.createElement('canvas'), copia = document.createElement('canvas');
  lona.width = copia.width = W; lona.height = copia.height = H;
  const g = lona.getContext('2d'), c = copia.getContext('2d');
  g.drawImage(img, 0, 0, W, H); c.drawImage(img, 0, 0, W, H);
  const baja = c.createLinearGradient(0, H*.585, 0, H*.70);
  baja.addColorStop(0, 'rgba(0,0,0,0)'); baja.addColorStop(1, 'rgba(0,0,0,1)');
  c.globalCompositeOperation = 'destination-in'; c.fillStyle = baja; c.fillRect(0, 0, W, H);
  g.globalCompositeOperation = 'lighter'; g.globalAlpha = .6; g.drawImage(copia, 0, 0);
  return lona;
}
/* Donde estan los ojos en este retrato, en fracciones del lienzo. */
const OJOS = [[.408,.478],[.694,.484]];

function preparar(img){
  const lona = document.createElement('canvas');
  const W = lona.width = lienzo.width, H = lona.height = lienzo.height;
  const g = lona.getContext('2d');
  g.drawImage(img, 0, 0, W, H);
  // Todo a un mismo azul, conservando luces y sombras: asi es luz y no piel.
  g.globalCompositeOperation = 'color';
  g.globalAlpha = .86;
  g.fillStyle = '#1f9fe6'; g.fillRect(0,0,W,H);
  g.globalAlpha = 1;
  g.globalCompositeOperation = 'source-over';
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
  // los ojos dan luz propia, y laten muy despacio: va en la cara, para que gire con ella
  const W = capa.width, H = capa.height, K = W/576;
  g.globalAlpha = 1; g.globalCompositeOperation = 'lighter';
  for(const [ox0,oy0] of OJOS){
    const ox = ox0 + cabeza.ojos*MIRA_X*K/W, oy = oy0 + cabeza.ojos_y*MIRA_Y*K/H;
    const r = W*(.027 + suave*.010), fuerte = (.34 + Math.sin(t*1.3)*.07 + suave*.3) * (1 - Math.min(1, cerrado*1.3));
    const luz = g.createRadialGradient(ox*W, oy*H, 0, ox*W, oy*H, r);
    luz.addColorStop(0,  `rgba(225,250,255,${fuerte})`);
    luz.addColorStop(.4, `rgba(120,220,255,${fuerte*.45})`);
    luz.addColorStop(1,  'rgba(77,216,255,0)');
    g.fillStyle = luz;
    g.beginPath(); g.arc(ox*W, oy*H, r, 0, 7); g.fill();
  }
  g.globalCompositeOperation = 'source-over';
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

/* Sigue un poco al raton: es lo que mas presencia da por menos. */
const mira = {x:0, y:0, hx:0, hy:0};
addEventListener('mousemove', e => {
  mira.hx = (e.clientX/innerWidth - .5)*2; mira.hy = (e.clientY/innerHeight - .5)*2;
});

const SIGNOS = '01<>/\\|[]{}=+-*#%$&@ΔΣΩλπ∴≡';
const CAIDA = [];
for(let i=0;i<40;i++){
  CAIDA.push({x:Math.random(), y:Math.random(), vel:.0016+Math.random()*.005,
              signo:SIGNOS[(Math.random()*SIGNOS.length)|0], brillo:.3+Math.random()*.7});
}
const CHISPAS = [];
for(let i=0;i<150;i++){
  CHISPAS.push({x:Math.random(), y:Math.random(), vel:.0008+Math.random()*.003,
                tam:.5+Math.random()*1.7, semilla:Math.random()*6.28});
}
let LECTURAS = [];                      // [{t:'CEREBRO', v:'NUBE'}, ...]: las pone el puente
const panel = document.getElementById('sentidos');       // si se ve, las lecturas van ahi y no aqui
let panel_visto = true, panel_mirado = -9;
// Quien pide menos movimiento en su sistema: ni interferencias ni vueltas de cabeza por su cuenta.
const CALMA = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;

let fase = 'espera', fuerza = 0, t = 0, suave = 0, falla = 0, quieta_falla = false;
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
  const g = pluma.getContext('2d');
  g.fillStyle = '#000'; g.filter = 'blur(7px)';
  g.fillRect(.22*BUSTO.w, .385*BUSTO.h, .66*BUSTO.w, .20*BUSTO.h);
  g.fillRect(.33*BUSTO.w, .615*BUSTO.h, .42*BUSTO.w, .21*BUSTO.h);
  // Y un velo que apaga el fondo de la foto alli donde no esta ella: lo que brilla es ella, no lo de detras.
  const img = new Image();
  img.onload = () => {
    velo = document.createElement('canvas'); velo.width = escena.width; velo.height = escena.height;
    const v = velo.getContext('2d'); v.drawImage(img, 0, 0, velo.width, velo.height);
    const px = v.getImageData(0, 0, velo.width, velo.height), d = px.data;
    for(let i = 0; i < d.length; i += 4){ d[i + 3] = (255 - d[i])*.90; d[i] = 2; d[i + 1] = 8; d[i + 2] = 15; }
    v.putImageData(px, 0, 0);
  };
  img.src = '/silueta.png';
})();
function compone_busto(){
  const r = recorte.getContext('2d');
  r.globalCompositeOperation = 'copy'; r.drawImage(capa, 0, 0, BUSTO.w, BUSTO.h);
  r.globalCompositeOperation = 'destination-in'; r.drawImage(pluma, 0, 0);
  const g = escena.getContext('2d');
  g.globalCompositeOperation = 'copy'; g.drawImage(CAPAS.busto, 0, 0);
  g.globalCompositeOperation = 'source-over'; g.drawImage(recorte, BUSTO.x, BUSTO.y);
  if(velo) g.drawImage(velo, 0, 0);
}

/* ---------- la cabeza gira sobre el cuello ----------
   El busto se tiende sobre una malla con su relieve (la nariz delante, las sienes y
   el cuello detras). La cabeza gira de verdad sobre el eje del cuello; el cuello se
   retuerce poco a poco hacia abajo y los hombros no se mueven: solo respiran. */
const lona_gl = document.createElement('canvas');
const GIRO = .36, CABECEO = .19, LADEO = .11;   // radianes con el gesto al maximo: unos 21, 11 y 6 grados
const RELIEVE = {de:-.06, a:.30};               // lo que significan el negro y el blanco de relieve.png, en anchos
const MALLA = [120, 147];
let gl = null, u_ang = null, relieve_listo = false, n_indices = 0;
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
    varying vec2 uv;
    const float ASP = ${(lienzo.height/lienzo.width).toFixed(4)}, CAMARA = 2.4;
    const vec2 EJE = vec2(.5135, .45);   // el eje del cuello, y la altura de las orejas
    const float NUCA = .64;              // la base del craneo: de ahi cuelga el ladeo
    void main(){
      uv = p.xy;
      float w0 = 1. - p.z/CAMARA;
      vec3 q = vec3((p.x - EJE.x)*w0, (EJE.y - p.y)*ASP*w0, p.z);
      // cuanto sigue a la cabeza cada punto: todo lo de la barbilla hacia arriba, nada los hombros
      float sigue = smoothstep(.775, .625, p.y);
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
  gl.attachShader(prog, sombra(gl.FRAGMENT_SHADER,
    'precision mediump float; varying vec2 uv; uniform sampler2D cara; void main(){ gl_FragColor = texture2D(cara, uv); }'));
  gl.linkProgram(prog);
  if(!gl.getProgramParameter(prog, gl.LINK_STATUS)){ gl = null; return; }
  gl.useProgram(prog);
  gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
  for(const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
                       [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
  gl.enable(gl.DEPTH_TEST);
  u_ang = gl.getUniformLocation(prog, 'ang');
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
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, escena);
  gl.uniform4f(u_ang, cabeza.giro*GIRO, cabeza.cabeceo*CABECEO, cabeza.ladeo*LADEO, Math.sin(t*1.05));
  gl.viewport(0, 0, lona_gl.width, lona_gl.height);
  gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  gl.drawElements(gl.TRIANGLES, n_indices, gl.UNSIGNED_SHORT, 0);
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

/* La ventana del holograma: quieta. Lo que se mueve es ella, dentro. */
function ventana(W, H){
  pincel.globalAlpha = 1;
  pincel.globalCompositeOperation = 'source-atop';       // lo de detras se hunde: lo que brilla es ella
  pincel.save(); pincel.translate(W/2, H*.46); pincel.scale(1, 1.25);
  const hunde = pincel.createRadialGradient(0, 0, W*.26, 0, 0, W*.60);
  hunde.addColorStop(0, 'rgba(3,10,18,0)'); hunde.addColorStop(.6, 'rgba(3,10,18,.35)'); hunde.addColorStop(1, 'rgba(3,10,18,.95)');
  pincel.fillStyle = hunde; pincel.fillRect(-W, -W, W*2, W*2); pincel.restore();
  pincel.globalCompositeOperation = 'destination-in';    // los bordes se funden: una proyeccion no tiene marco
  pincel.save(); pincel.translate(W/2, H*.50); pincel.scale(1, H/W*1.04);
  const m = pincel.createRadialGradient(0, 0, W*.10, 0, 0, W*.5);
  m.addColorStop(0, 'rgba(0,0,0,1)'); m.addColorStop(.55, 'rgba(0,0,0,.97)'); m.addColorStop(.82, 'rgba(0,0,0,.5)'); m.addColorStop(1, 'rgba(0,0,0,0)');
  pincel.fillStyle = m; pincel.fillRect(-W, -W, W*2, W*2); pincel.restore();
  const pie = pincel.createLinearGradient(0, H*.80, 0, H*.99);   // y hacia abajo se deshace
  pie.addColorStop(0, 'rgba(0,0,0,1)'); pie.addColorStop(1, 'rgba(0,0,0,0)');
  pincel.fillStyle = pie; pincel.fillRect(0, 0, W, H);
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
  if(Math.random() < (fase==='piensa' ? .035 : .006)*ritmo) falla = 5 + (Math.random()*5|0);
  if(falla > 0) falla -= ritmo;
  if(quieta_falla || CALMA) falla = 0;

  const W = lienzo.width, H = lienzo.height, c = W/2;
  pincel.globalCompositeOperation = 'source-over';
  pincel.globalAlpha = 1;
  pincel.clearRect(0,0,W,H);

  if(lista){
    gesto(dt);
    componer();
    // Con el busto, la cabeza gira sobre el cuello. Sin el, el retrato solo, de frente.
    const cara = CAPAS.busto ? (compone_busto(), girada()) : capa;
    // se acerca un poco al atender. La imagen no se desliza ni se ladea: la que se mueve es ella.
    const resp = 1 + cabeza.cerca;
    pincel.save();
    pincel.translate(c, H*.6); pincel.scale(resp,resp); pincel.translate(-c,-H*.6);
    pincel.globalAlpha = Math.min(1, .93 + Math.sin(t*11)*.012 + suave*.05);

    if(falla > 0){                       // la interferencia: franjas que se van de sitio
      let y = 0;
      while(y < H){
        const h = 6 + Math.random()*52;
        const d = Math.random() < .38 ? (Math.random()-.5)*W*.085 : 0;
        pincel.drawImage(cara, 0, y, W, h, d, y, W, h);
        y += h;
      }
    } else pincel.drawImage(cara, 0, 0);

    // la luz se descompone en los bordes: dos copias tenues, desplazadas
    pincel.globalCompositeOperation = 'lighter';
    pincel.globalAlpha = .07 + suave*.09 + (falla>0 ? .16 : 0);
    const ab = 2.2 + suave*3 + (falla>0 ? 7 : 0);
    pincel.drawImage(cara, -ab, 0); pincel.drawImage(cara, ab, 0);
    // y al hablar, brilla
    pincel.globalAlpha = suave*.2;
    pincel.drawImage(cara, 0, 0);
    pincel.globalAlpha = 1;
    pincel.restore();

    // las lineas del proyector, solo donde esta ella
    pincel.globalCompositeOperation = 'source-atop';
    pincel.globalAlpha = 1;
    const corre = (t*14) % 4;
    pincel.fillStyle = `rgba(2,14,30,${.2 - suave*.06})`;
    for(let y = corre; y < H; y += 4) pincel.fillRect(0, y, W, 1.4);
    // la banda que la recorre de arriba abajo
    const by = ((t*.22) % 1.3 - .15) * H;
    const banda = pincel.createLinearGradient(0, by-H*.07, 0, by+H*.012);
    banda.addColorStop(0, 'rgba(170,235,255,0)');
    banda.addColorStop(.85, `rgba(190,242,255,${.13+suave*.1})`);
    banda.addColorStop(1, 'rgba(230,252,255,.34)');
    pincel.fillStyle = banda;
    pincel.fillRect(0, by-H*.07, W, H*.082);
    if(fase === 'piensa'){               // pensando: dos bandas mas, rapidas, hacia arriba
      for(let k=0;k<2;k++){
        const y = (1 - ((t*.8 + k*.5) % 1)) * H;
        pincel.fillStyle = 'rgba(210,246,255,.22)';
        pincel.fillRect(0, y, W, 2);
      }
    }
  }

  if(lista) ventana(W, H);

  // --- por delante: halo, datos y chispas, que si suman luz ---
  pincel.globalCompositeOperation = 'lighter';
  pincel.globalAlpha = 1;
  const halo = pincel.createRadialGradient(c, H*.42, 0, c, H*.42, W*.56);
  halo.addColorStop(0,  `rgba(40,150,215,${.05+suave*.07})`);
  halo.addColorStop(1,  'rgba(20,90,150,0)');
  pincel.fillStyle = halo; pincel.fillRect(0,0,W,H);

  pincel.font = '12px "Cascadia Mono",Consolas,monospace';
  pincel.textAlign = 'center';
  for(const d of CAIDA){
    d.y += d.vel*(1+suave*2.4)*ritmo;
    if(d.y > 1){ d.y = 0; d.x = Math.random();
                 d.signo = SIGNOS[(Math.random()*SIGNOS.length)|0]; }
    pincel.fillStyle = `rgba(150,225,255,${d.brillo*(.13+suave*.3)})`;
    pincel.fillText(d.signo, d.x*W, d.y*H);
  }
  for(const sp of CHISPAS){
    sp.y -= sp.vel*(1+suave)*ritmo;
    if(sp.y < 0){ sp.y = 1; sp.x = Math.random(); }
    if(fase === 'oye') sp.x += (.5 - sp.x)*hacia(.012);      // la escucha las atrae
    const titila = .3 + Math.sin(t*2.4 + sp.semilla)*.3;
    pincel.fillStyle = `rgba(77,216,255,${titila*(.2+suave*.28)})`;
    pincel.beginPath(); pincel.arc(sp.x*W, sp.y*H, sp.tam, 0, 7); pincel.fill();
  }

  pincel.globalCompositeOperation = 'source-over';
  // Las lecturas, solo si el panel «Sentidos» no esta a la vista (ventana estrecha).
  if(t - panel_mirado > 1){ panel_mirado = t; panel_visto = !!panel && panel.offsetParent !== null; }
  if(!panel_visto){
    pincel.font = '9px "Cascadia Mono",Consolas,monospace';
    pincel.textAlign = 'left';
    LECTURAS.forEach((l,i)=>{
      const y = H*(.08 + i*.05);
      pincel.fillStyle = 'rgba(93,127,148,.5)';
      pincel.fillText(l.t, W*.89, y);
      pincel.fillStyle = 'rgba(77,216,255,.55)';
      pincel.fillText(l.v, W*.89, y + 12);
    });
  }
  // Si pintar un cuadro cuesta de verdad, se baja a 30 por segundo y ya no se sube.
  cuesta += (performance.now() - ahora - cuesta)*.05;
  if(cuesta > 13) lenta = true;
}
pintar();

return Object.freeze({
  estado(nueva){ fase = nueva; },
  gira(){ return !!gl && relieve_listo; },
  cabeza(){ return {giro:cabeza.giro, cabeceo:cabeza.cabeceo, ladeo:cabeza.ladeo, ojos:cabeza.ojos, grados:cabeza.giro*GIRO*57.3}; },
  clava(p){ clavada = p || null; },
  atiende(giro, cabeceo, segundos){ atiende = {giro, cabeceo}; atiende_hasta = t + segundos; },
  quieta(si){ quieta_falla = !!si; },
  voz(nivel){ fuerza = Math.max(0, Math.min(1, +nivel || 0)); },
  nivel(){ return suave; },
  boca(){ return boca; },                 // cuanto abre ahora, de 0 a 1
  lecturas(filas){ LECTURAS = (filas || []).map(f => ({t: String(f.t).toUpperCase(), v: String(f.v).toUpperCase()})); },
});
})();
