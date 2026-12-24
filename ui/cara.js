'use strict';
/* La presencia de ALPHA: un retrato de verdad vuelto holograma, que respira,
   parpadea, mueve la boca con la voz y sigue al raton.

   No sabe nada del motor. Recibe dos cosas de fuera y nada mas:
     AlphaCara.estado('espera' | 'oye' | 'piensa' | 'habla')
     AlphaCara.voz(0..1)          cuanto suena la voz en este instante
   y, para las lecturas de al lado, AlphaCara.lecturas([{t, v}, ...]).

   El retrato es una cara generada, no la de ninguna persona ni personaje. */
const AlphaCara = (() => {
const lienzo = document.getElementById('nucleo'), pincel = lienzo.getContext('2d');

/* ---------- la presencia ----------
   Dibujar una cara con codigo da, como mucho, una ilustracion. Para que sea
   realista hace falta una imagen de verdad; lo que se hace aqui es volverla
   holograma: un solo azul, bordes fundidos, barrido, interferencia y vida. */
const FUENTES = {
  base:     '/rostro.jpg',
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
    CAPAS[nombre] = preparar(img);
    if(nombre === 'base') lista = true;
    faltan--;
  };
  img.onerror = () => { faltan--; };                // sin esa variante, no parpadea: no se rompe
  img.src = src;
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
  // El fondo del retrato se hunde: lo que brilla es ella, no lo de detras.
  g.globalCompositeOperation = 'multiply';
  g.save();
  g.translate(W/2, H*.46); g.scale(1, 1.18);
  const hunde = g.createRadialGradient(0,0,W*.26, 0,0,W*.56);
  hunde.addColorStop(0,'rgb(255,255,255)'); hunde.addColorStop(.55,'rgb(150,170,190)');
  hunde.addColorStop(1,'rgb(8,16,30)');
  g.fillStyle = hunde; g.fillRect(-W,-W,W*2,W*2);
  g.restore();
  // Los bordes se funden: una proyeccion no tiene marco.
  g.globalCompositeOperation = 'destination-in';
  g.save();
  g.translate(W/2, H*.50); g.scale(1, H/W*.96);
  const m = g.createRadialGradient(0,0,W*.10, 0,0,W*.5);
  m.addColorStop(0,'rgba(0,0,0,1)'); m.addColorStop(.5,'rgba(0,0,0,.97)');
  m.addColorStop(.8,'rgba(0,0,0,.5)'); m.addColorStop(1,'rgba(0,0,0,0)');
  g.fillStyle = m; g.fillRect(-W,-W,W*2,W*2);
  g.restore();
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

/* La boca sigue a la voz: no a un reloj. */
let boca = 0;
function componer(){
  capa.width = lienzo.width; capa.height = lienzo.height;
  const g = capa.getContext('2d');
  g.drawImage(CAPAS.base, 0, 0);
  const pide = fase === 'habla' ? Math.min(1, suave*1.5) : 0;
  boca += (pide - boca) * hacia(.45);
  zona(g, CAPAS.boca1, ZONA_BOCA, boca * 2.4);
  zona(g, CAPAS.boca2, ZONA_BOCA, (boca - .5) * 2.6);
  cerrado = parpadeo();
  ojos(g, cerrado);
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

let fase = 'espera', fuerza = 0, t = 0, suave = 0, falla = 0;
let antes = performance.now(), ritmo = 1;      // ritmo: cuantos cuadros de 60 Hz han pasado
const hacia = f => 1 - Math.pow(1 - f, ritmo); // un acercamiento que no depende de los hercios

function pintar(){
  const ahora = performance.now();
  const dt = Math.min(.05, Math.max(0, (ahora - antes)/1000)); antes = ahora;
  ritmo = dt / .016; t += dt;
  suave += (fuerza - suave)*hacia(.16);
  mira.x += (mira.hx - mira.x)*hacia(.05); mira.y += (mira.hy - mira.y)*hacia(.05);
  if(Math.random() < (fase==='piensa' ? .035 : .006)*ritmo) falla = 5 + (Math.random()*5|0);
  if(falla > 0) falla -= ritmo;

  const W = lienzo.width, H = lienzo.height, c = W/2;
  pincel.globalCompositeOperation = 'source-over';
  pincel.globalAlpha = 1;
  pincel.clearRect(0,0,W,H);

  if(lista){
    componer();
    // respira, se mece, y sigue al raton
    const resp = 1 + Math.sin(t*.8)*.005 + suave*.01;
    const dx = mira.x*W*.014 + Math.sin(t*.31)*W*.004;
    const dy = mira.y*H*.008 + Math.sin(t*.23)*H*.003;
    pincel.save();
    pincel.translate(c+dx, H/2+dy); pincel.scale(resp,resp); pincel.translate(-c,-H/2);
    pincel.globalAlpha = Math.min(1, .93 + Math.sin(t*11)*.012 + suave*.05);

    if(falla > 0){                       // la interferencia: franjas que se van de sitio
      let y = 0;
      while(y < H){
        const h = 6 + Math.random()*52;
        const d = Math.random() < .38 ? (Math.random()-.5)*W*.085 : 0;
        pincel.drawImage(capa, 0, y, W, h, d, y, W, h);
        y += h;
      }
    } else pincel.drawImage(capa, 0, 0);

    // la luz se descompone en los bordes: dos copias tenues, desplazadas
    pincel.globalCompositeOperation = 'lighter';
    pincel.globalAlpha = .07 + suave*.09 + (falla>0 ? .16 : 0);
    const ab = 2.2 + suave*3 + (falla>0 ? 7 : 0);
    pincel.drawImage(capa, -ab, 0); pincel.drawImage(capa, ab, 0);
    // y al hablar, brilla
    pincel.globalAlpha = suave*.2;
    pincel.drawImage(capa, 0, 0);
    // los ojos dan luz propia, y laten muy despacio
    pincel.globalAlpha = 1;
    const parpadeoAhora = cerrado;
    for(const [ox,oy] of OJOS){
      const r = W*(.027 + suave*.010), fuerte = (.34 + Math.sin(t*1.3)*.07 + suave*.3) * (1 - Math.min(1, parpadeoAhora*1.3));
      const luz = pincel.createRadialGradient(ox*W, oy*H, 0, ox*W, oy*H, r);
      luz.addColorStop(0,  `rgba(225,250,255,${fuerte})`);
      luz.addColorStop(.4, `rgba(120,220,255,${fuerte*.45})`);
      luz.addColorStop(1,  'rgba(77,216,255,0)');
      pincel.fillStyle = luz;
      pincel.beginPath(); pincel.arc(ox*W, oy*H, r, 0, 7); pincel.fill();
    }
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
  pincel.font = '9px "Cascadia Mono",Consolas,monospace';
  pincel.textAlign = 'left';
  LECTURAS.forEach((l,i)=>{
    const y = H*(.08 + i*.05);
    pincel.fillStyle = 'rgba(93,127,148,.5)';
    pincel.fillText(l.t, W*.89, y);
    pincel.fillStyle = 'rgba(77,216,255,.55)';
    pincel.fillText(l.v, W*.89, y + 12);
  });

  requestAnimationFrame(pintar);
}
pintar();

return Object.freeze({
  estado(nueva){ fase = nueva; },
  voz(nivel){ fuerza = Math.max(0, Math.min(1, +nivel || 0)); },
  lecturas(filas){ LECTURAS = (filas || []).map(f => ({t: String(f.t).toUpperCase(), v: String(f.v).toUpperCase()})); },
});
})();
