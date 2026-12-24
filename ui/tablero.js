'use strict';
/* Los paneles de ALPHA: lo que pasa en el equipo, a la izquierda, y lo que ella
   hace, a la derecha. Tambien el reloj, el aro que la rodea, la onda de su voz y
   las frases a un clic.

   No habla con el servidor: el puente le trae los datos y le presta las manos.
     AlphaTablero.arranca({abre, tecla, ventanas, di})   una vez, al abrir
     AlphaTablero.pinta(datos)        lo que mide el servidor, cada dos segundos
     AlphaTablero.sentidos(filas)     con que piensa, oye y habla
     AlphaTablero.orden(texto), .paso(p), .fin(ev), .tiempos(partes)   la orden en curso, paso a paso
     AlphaTablero.mes({claude, voz})  el gasto del mes
     AlphaTablero.micro(0..1)         cuanto entra por el microfono
     AlphaTablero.visible()           si los paneles estan a la vista (si no, no se mide)

   Lo que no llega no se pinta: una fila sin dato se esconde. */
const AlphaTablero = (() => {
const $ = id => document.getElementById(id);
const NS = 'http://www.w3.org/2000/svg';
const crea = (tag, clase, texto) => {
  const e = document.createElement(tag);
  if(clase) e.className = clase;
  if(texto !== undefined) e.textContent = texto;
  return e;
};
const boton = (clase, titulo) => { const b = crea('button', clase); b.type = 'button'; b.title = titulo; return b; };

/* ---------- como se dicen las cosas ---------- */
const dos = n => String(n).padStart(2, '0');
const coma = (n, d = 1) => Number(n).toFixed(d).replace('.', ',');
const gigas = n => n >= 100 ? String(Math.round(n)) : coma(n, 1).replace(/,0$/, '');
const miles = n => String(Math.round(n || 0)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
function tasa(b){                       // bytes por segundo
  if(b >= 1048576) return coma(b/1048576) + ' MB/s';
  return Math.round(Math.max(0, b)/1024) + ' KB/s';
}
const dia = d => new Date(d.getFullYear(), d.getMonth(), d.getDate());
const dias_entre = (a, b) => Math.round((dia(b) - dia(a))/86400000);
function hace(cuando, ahora){           // de cuando es un archivo: los dos en segundos
  const s = ahora - cuando;
  if(s < 90) return 'ahora';
  if(s < 3600) return 'hace ' + Math.round(s/60) + ' min';
  const d = new Date(cuando*1000), dias = dias_entre(d, new Date(ahora*1000));
  if(dias <= 0) return dos(d.getHours()) + ':' + dos(d.getMinutes());
  return dias === 1 ? 'ayer' : dos(d.getDate()) + '/' + dos(d.getMonth() + 1);
}
function cita(cuando, ahora){           // para cuando es un aviso
  const d = new Date(cuando*1000), dias = dias_entre(new Date(ahora*1000), d);
  const hora = dos(d.getHours()) + ':' + dos(d.getMinutes());
  if(cuando <= ahora) return 'ya';
  return (dias <= 0 ? 'hoy ' : dias === 1 ? 'mañ ' : dos(d.getDate()) + '/' + dos(d.getMonth() + 1) + ' ') + hora;
}
const inicial = (nombre, clase) => clase === 'carpeta' || clase === 'ruta' ? '▤' : clase === 'pagina' ? '◎'
  : (String(nombre).trim()[0] || '·').toUpperCase();
function tipo(nombre){                  // las letras de la extension, para la etiqueta
  const i = nombre.lastIndexOf('.');
  return i > 0 && nombre.length - i <= 6 ? nombre.slice(i + 1, i + 4).toUpperCase() : '···';
}
function parte(ve){                     // «abrir · Revit» -> lo que hace, y con que
  const i = String(ve).indexOf(' · ');
  return i < 0 ? [String(ve), ''] : [ve.slice(0, i), ve.slice(i + 3)];
}

let manos = null, datos = null;
const vacio = texto => crea('li', 'vacio', texto);

/* ---------- el equipo, en vivo ---------- */
const MUESTRAS = 40, ANCHO = 150, ALTO = 22;
const ROTULOS = {cpu:'Procesador', mem:'Memoria', grafica:'Gráfica', disco:'Disco', red:'Red'};
const FILAS = {};
function prepara_sistema(){
  for(const [clave, rotulo] of Object.entries(ROTULOS)){
    const f = crea('div', 'fila'), s = crea('span', '', rotulo), g = document.createElementNS(NS, 'svg'), e = crea('em');
    const area = document.createElementNS(NS, 'path'), linea = document.createElementNS(NS, 'path');
    g.setAttribute('viewBox', `0 0 ${ANCHO} ${ALTO}`); g.setAttribute('preserveAspectRatio', 'none');
    area.setAttribute('class', 'area'); linea.setAttribute('class', 'linea');
    g.append(area, linea); f.append(s, g, e);
    f.hidden = true;
    $('sistema').append(f);
    FILAS[clave] = {f, s, e, area, linea, serie:[]};
  }
}
function traza(r, valor, tope = 1){     // un punto mas en la grafica de esa fila
  r.serie.push(Math.max(0, valor));
  if(r.serie.length > MUESTRAS) r.serie.shift();
  const techo = typeof tope === 'function' ? tope(r.serie) : tope, n = r.serie.length;
  let d = '', x0 = ANCHO;
  r.serie.forEach((v, i) => {
    const x = ANCHO - (n - 1 - i)*ANCHO/(MUESTRAS - 1), y = ALTO - 2 - Math.min(1, v/techo)*(ALTO - 5);
    if(!i) x0 = x;
    d += (i ? 'L' : 'M') + x.toFixed(1) + ' ' + y.toFixed(1);
  });
  r.linea.setAttribute('d', n > 1 ? d : '');
  r.area.setAttribute('d', n > 1 ? d + ` L${ANCHO} ${ALTO} L${x0.toFixed(1)} ${ALTO} Z` : '');
}
function sistema(s){
  const pon = (clave, hay, texto, titulo, valor, tope) => {
    const r = FILAS[clave];
    r.f.hidden = !hay;
    if(!hay) return;
    r.e.textContent = texto; r.f.title = titulo || '';
    traza(r, valor, tope);
  };
  const m = s.mem, g = s.grafica, d = s.disco, red = s.red;
  pon('cpu', typeof s.cpu === 'number', Math.round(s.cpu) + ' %', '', s.cpu/100);
  pon('mem', !!m, m && gigas(m.usada) + ' de ' + gigas(m.total) + ' GB', '', m ? m.usada/m.total : 0);
  if(g){
    const memoria = gigas(g.usada) + ' de ' + gigas(g.total) + ' GB';
    const uso = typeof g.uso === 'number', grados = typeof g.grados === 'number' ? g.grados + ' °C' : '';
    pon('grafica', true, uso ? g.uso + ' %' + (grados ? ' · ' + grados : '') : memoria,
        'Memoria de la gráfica: ' + memoria, uso ? g.uso/100 : g.usada/g.total);
  } else pon('grafica', false);
  if(d) FILAS.disco.s.textContent = 'Disco ' + d.letra;
  pon('disco', !!d, d && gigas(d.libre) + ' GB libres', d ? 'De ' + gigas(d.total) + ' GB' : '', d && d.total ? 1 - d.libre/d.total : 0);
  pon('red', !!red, red && '↓ ' + tasa(red.baja), red ? 'Sube: ' + tasa(red.sube) : '', red ? red.baja : 0,
      serie => Math.max(102400, ...serie));
}

/* Una lista solo se vuelve a pintar si ha cambiado: asi no parpadea ni pierde el foco. */
const pintado = {};
function cambia(nombre, firma){
  const s = JSON.stringify(firma);
  if(pintado[nombre] === s) return false;
  pintado[nombre] = s;
  return true;
}

/* ---------- pendientes ---------- */
function pendientes(lista, ahora){
  if(!cambia('pendientes', [lista, Math.floor(ahora/30)])) return;
  $('nPendientes').textContent = lista.length ? String(lista.length) : '';
  $('pendientes').replaceChildren(...(lista.length ? lista.map(a => {
    const li = crea('li'), pronto = a.cuando - ahora < 3600;
    li.title = a.dicho || '';
    li.append(crea('span', pronto ? 'ya' : 'p', pronto ? '●' : '○'), crea('span', 'que', a.texto), crea('em', '', cita(a.cuando, ahora)));
    return li;
  }) : [vacio('Nada pendiente. Dime «recuérdame…» y lo apunto aquí.')]));
}

/* ---------- accesos rapidos ---------- */
function accesos(lista){
  if(!cambia('accesos', lista)) return;
  $('accesos').replaceChildren(...lista.map((a, n) => {
    const b = boton('tesela', 'Abrir ' + a.nombre);
    b.append(crea('b', '', inicial(a.nombre, a.clase)), crea('span', '', a.nombre));
    b.onclick = () => manos.abre('acceso', n, a.nombre);
    return b;
  }));
}

/* ---------- las ventanas abiertas ---------- */
function ventanas(v){
  $('pVentanas').hidden = !v;
  if(!v || !cambia('ventanas', v)) return;
  const caja = $('ventanas'), cambio = $('verVentanas');
  cambio.textContent = v.ver ? 'ocultar' : 'mostrar';
  cambio.onclick = () => manos.ventanas(!v.ver);
  if(!v.ver){
    $('nVentanas').textContent = 'oculto';
    caja.replaceChildren(crea('p', 'callado', 'No estoy mirando tus ventanas.'));
    return;
  }
  $('nVentanas').textContent = v.cuantas === 1 ? '1 ventana' : (v.cuantas || 0) + ' ventanas';
  if(!v.delante){ caja.replaceChildren(crea('p', 'callado', 'No hay ninguna ventana abierta.')); return; }
  const activa = crea('div', 'activa'), otras = crea('div', 'fichas');
  activa.title = v.delante;
  activa.append(crea('i'), crea('b', '', v.delante));
  for(const t of v.otras || []){ const f = crea('span', 'ficha', t); f.title = t; otras.append(f); }
  caja.replaceChildren(activa, otras);
}

/* ---------- los ultimos archivos ---------- */
function archivos(lista, ahora){
  if(!cambia('archivos', [lista, Math.floor(ahora/30)])) return;
  $('archivos').replaceChildren(...(lista.length ? lista.map((a, n) => {
    const li = crea('li');
    li.title = 'Abrir ' + a.nombre + (a.que ? ' · ' + a.que : '');
    li.tabIndex = 0;
    li.append(crea('span', 't', tipo(a.nombre)), crea('b', '', a.nombre), crea('em', '', hace(a.cuando, ahora)));
    li.onclick = () => manos.abre('archivo', n, a.nombre);
    li.onkeydown = e => { if(e.key === 'Enter') li.onclick(); };
    return li;
  }) : [vacio('Todavía no he abierto ni escrito ningún archivo.')]));
}

function pinta(d){
  if(!d || !manos) return;
  datos = d;
  const ahora = Date.now()/1000;
  sistema(d.sistema || {});
  pendientes(d.pendientes || [], ahora);
  accesos(d.accesos || []);
  ventanas(d.ventanas || null);
  archivos(d.archivos || [], ahora);
}

/* ---------- con que piensa, oye y habla ---------- */
function sentidos(filas){
  const equipo = (filas || []).find(f => f.t === 'equipo');
  $('equipo').textContent = equipo ? equipo.v : '';
  $('equipo').hidden = !equipo;
  const resto = (filas || []).filter(f => f.t !== 'equipo');
  if(!cambia('sentidos', resto)) return;
  $('sentidos').replaceChildren(...resto.map(f => {
    const li = crea('li');
    li.title = f.v;
    li.append(crea('b', '', f.t), crea('span', 'que', f.v));
    return li;
  }));
}

/* ---------- la orden en curso, paso a paso ---------- */
const PASOS = 7;
let pedido = '', pasos = [], reloj_paso = 0, acabada = '', cuenta = '';
function pinta_ahora(){
  const lista = $('ahora');
  $('ahoraQue').textContent = !pedido && !pasos.length ? 'última orden'
    : pasos.some(p => p.como === 'espera') ? 'espera tu clic' : acabada || 'en marcha';
  if(!pedido && !pasos.length){ lista.replaceChildren(vacio('Aquí verás, paso a paso, lo que hago con cada orden.')); return; }
  const filas = [];
  if(pedido){ const li = crea('li', 'pide'); li.append(crea('span', 'que', '«' + pedido + '»')); filas.push(li); }
  for(const p of pasos.slice(-PASOS)){
    const li = crea('li', p.sale ? 'sale' : ''), [que, con] = parte(p.ve);
    li.title = p.ve + (p.dice ? ' · ' + p.dice : '');
    li.append(crea('span', p.como === 'ok' ? 'ok' : p.como === 'mal' ? 'mal' : 'ya', p.como === 'ok' ? '✓' : p.como === 'mal' ? '✕' : '◌'),
              crea('b', '', que), crea('span', 'que', con),
              crea('em', '', p.como === 'espera' ? 'espera tu clic' : p.como === 'mal' ? (p.dejado ? 'lo dejaste' : 'falló') : coma(p.tarda) + ' s'));
    filas.push(li);
  }
  if(cuenta) filas.push(crea('li', 'cuenta', cuenta));
  lista.replaceChildren(...filas);
}
function orden(texto){
  pedido = String(texto || '').replace(/\s+/g, ' ').trim().slice(0, 140);
  pasos = []; acabada = ''; cuenta = ''; reloj_paso = performance.now();
  pinta_ahora();
}
function paso(p){
  const ahora = performance.now();
  if(!reloj_paso) reloj_paso = ahora;
  if(p.decide !== undefined){              // has pulsado «hazlo» o «déjalo» en lo que esperaba
    const espera = pasos.findLast(x => x.como === 'espera');
    if(espera) Object.assign(espera, {como:p.decide ? 'ok' : 'mal', dejado:!p.decide, decidido:true, tarda:(ahora - espera.desde)/1000});
  } else {
    // Lo que acabas de decidir vuelve a llegar como hecho (o como fallado): es el mismo paso, no otro.
    const previo = p.espera ? null : pasos.findLast(x => x.decidido && x.ve === p.ve);
    if(previo){
      previo.decidido = false;
      if(!previo.dejado) Object.assign(previo, {como:p.ok ? 'ok' : 'mal', dice:p.ok ? '' : p.dice});
    }
    else pasos.push({ve:String(p.ve || ''), como:p.espera ? 'espera' : p.ok ? 'ok' : 'mal', sale:!!p.sale,
                     dice:p.ok ? '' : p.dice, tarda:(ahora - reloj_paso)/1000, desde:ahora});
  }
  acabada = ''; reloj_paso = ahora;
  pinta_ahora();
}
function fin(ev){
  if(!pedido && !pasos.length) return;
  acabada = ev && typeof ev.segundos === 'number' ? 'en ' + coma(ev.segundos) + ' s' : 'hecha';
  pinta_ahora();
}

// En que se fue el tiempo de la orden: escucharte, pensar, escribir, hablar.
function tiempos(partes){
  cuenta = (partes || []).join(' · ');
  pinta_ahora();
}

/* ---------- el gasto del mes ---------- */
function mes(c){
  $('mes').textContent = new Date().toLocaleDateString('es-ES', {month:'long'});
  if(typeof c.claude === 'number') $('mesClaude').textContent = coma(c.claude, 2) + ' $';
  if(c.voz === undefined) return;
  const v = c.voz, caja = $('mesVoz');
  caja.hidden = !v;
  if(!v) return;
  $('mesVozDice').textContent = miles(v.usados) + (v.tope ? ' de ' + miles(v.tope) : '') + ' créditos';
  $('mesVozBarra').style.setProperty('--w', (v.tope ? Math.min(100, 100*v.usados/v.tope) : 0).toFixed(1) + '%');
  caja.classList.toggle('cae', v.tope > 0 && v.usados >= v.tope*.9);
}

/* ---------- el microfono ---------- */
let micro_reloj = null;
function micro(nivel){
  const v = Math.max(0, Math.min(1, +nivel || 0));
  $('micro').style.setProperty('--w', (v*100).toFixed(0) + '%');
  $('microDice').textContent = v > .06 ? 'te oigo' : 'abierto';
  clearTimeout(micro_reloj);
  micro_reloj = setTimeout(() => {       // si deja de llegar, es que se ha cerrado
    $('micro').style.setProperty('--w', '0%'); $('microDice').textContent = 'cerrado';
  }, 900);
}

/* ---------- el reloj, el aro y la onda ---------- */
function reloj(){
  const d = new Date();
  $('hora').textContent = dos(d.getHours()) + ':' + dos(d.getMinutes());
  $('fecha').textContent = d.toLocaleDateString('es-ES', {weekday:'long', day:'numeric', month:'long'});
}
function aro(){
  const s = $('aro'), c = 310;
  const pon = (tag, at) => { const e = document.createElementNS(NS, tag); for(const k in at) e.setAttribute(k, at[k]); s.append(e); };
  pon('circle', {cx:c, cy:c, r:300, 'stroke-opacity':.22});
  pon('circle', {cx:c, cy:c, r:286, 'stroke-opacity':.5, 'stroke-dasharray':'2 9'});
  pon('circle', {cx:c, cy:c, r:258, 'stroke-opacity':.10});
  const arco = (r, a, b, ancho, o) => {
    const en = t => (c + r*Math.cos(t)).toFixed(1) + ' ' + (c + r*Math.sin(t)).toFixed(1);
    pon('path', {d:`M${en(a)} A${r} ${r} 0 ${b - a > Math.PI ? 1 : 0} 1 ${en(b)}`, 'stroke-width':ancho, 'stroke-opacity':o});
  };
  arco(300, -2.5, -1.75, 3, .95); arco(300, -.5, .35, 3, .95); arco(300, 1.15, 2.3, 3, .55);
  arco(272, 2.7, 3.6, 1.5, .7); arco(272, -.9, -.2, 1.5, .7);
  for(let i = 0; i < 72; i++){
    const t = i/72*Math.PI*2, r1 = 306, r2 = r1 + (i % 6 === 0 ? 12 : 5);
    pon('line', {x1:(c + r1*Math.cos(t)).toFixed(1), y1:(c + r1*Math.sin(t)).toFixed(1),
                 x2:(c + r2*Math.cos(t)).toFixed(1), y2:(c + r2*Math.sin(t)).toFixed(1), 'stroke-opacity':i % 6 === 0 ? .6 : .25});
  }
}
const BARRAS = 56;
let barras = [], plana = true, onda_antes = 0;
function onda(ahora){
  requestAnimationFrame(onda);
  if(ahora - onda_antes < 33 || document.hidden) return;
  onda_antes = ahora;
  const nivel = typeof AlphaCara === 'object' ? AlphaCara.nivel() : 0, t = ahora/1000;
  if(nivel < .012){
    if(!plana){ for(const b of barras) b.style.height = '3px'; plana = true; }
    return;
  }
  plana = false;
  barras.forEach((b, i) => {
    const x = (i - BARRAS/2)/(BARRAS/2), forma = Math.exp(-x*x*3.2)*Math.abs(Math.sin(i*1.9 + t*7) + .55*Math.sin(i*.7 + t*4));
    b.style.height = (3 + 36*Math.min(1, nivel*1.6)*forma).toFixed(0) + 'px';
  });
}

function arranca(m){
  if(manos) return;
  manos = m;
  prepara_sistema();
  aro();
  for(let i = 0; i < BARRAS; i++){ const b = crea('i'); barras.push(b); $('onda').append(b); }
  for(const b of $('sonido').children) if(b.dataset && b.dataset.accion) b.onclick = () => manos.tecla(b.dataset.accion);
  for(const b of $('rapidas').children) b.onclick = () => manos.di(b.textContent);
  reloj(); setInterval(reloj, 10000);
  pinta_ahora();
  mes({});
  requestAnimationFrame(onda);
}
const visible = () => !document.hidden && $('izq').offsetParent !== null;

return Object.freeze({arranca, pinta, sentidos, orden, paso, fin, tiempos, mes, micro, visible,
                      _:{tasa, hace, cita, inicial, tipo, parte, gigas, miles}});
})();
