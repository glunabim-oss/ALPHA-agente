'use strict';
/* Las tarjetas de ALPHA, repartidas en los paneles de cada tema (la agenda, los archivos,
   tu PC), y la ficha de lo que ella esta haciendo. Tambien el reloj, el saludo, la onda de
   su voz y las frases a un clic. Que panel se ve lo decide escenas.js.

   No habla con el servidor: el puente le trae los datos y le presta las manos.
     AlphaTablero.arranca({abre, tecla, ventanas, di, tiempoBusca, tiempoPon, tiempoQuita,
                           encargoPara, encargoVer, rutinaQuita, cita})                   una vez, al abrir
     AlphaTablero.pinta(datos)        lo que mide el servidor, cada dos segundos
     AlphaTablero.sentidos(filas)     con que piensa, oye y habla
     AlphaTablero.orden(texto), .paso(p), .fin(ev), .tiempos(partes)   la orden en curso, paso a paso
     AlphaTablero.mes({claude, voz})  el gasto del mes
     AlphaTablero.micro(0..1)         cuanto entra por el microfono
     AlphaTablero.visible()           si el panel de tu PC esta a la vista (si no, no se mide)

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
  return (dias <= 0 ? 'hoy ' : dias === 1 ? 'mañana ' : dos(d.getDate()) + '/' + dos(d.getMonth() + 1) + ' ') + hora;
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
  $('pPendientes').hidden = !lista.length;          // sin avisos no ocupa sitio: la agenda dice como poner uno
  $('pendientes').replaceChildren(...(lista.length ? lista.map(a => {
    const li = crea('li'), pronto = a.cuando - ahora < 3600;
    li.title = a.dicho || '';
    li.append(crea('span', pronto ? 'ya' : 'p', pronto ? '●' : '○'), crea('span', 'que', a.texto), crea('em', '', cita(a.cuando, ahora)));
    return li;
  }) : [vacio('Nada pendiente. Dime «recuérdame…» y lo apunto aquí.')]));
}

/* ---------- agenda ---------- */
function cuando_cita(c, ahora){         // «hoy 10:00», «mañana 10:00», «jue 31 10:00», «14/01 10:00»
  const [a, m, d] = String(c.dia).split('-').map(Number);
  const dias = dias_entre(new Date(ahora*1000), new Date(a, m - 1, d));
  const dia_ = dias <= 0 ? 'hoy' : dias === 1 ? 'mañana' : dias < 7 ? que_dia(c.dia) + ' ' + d : dos(d) + '/' + dos(m);
  return c.hora ? dia_ + ' ' + c.hora : dia_;
}
function agenda(lista, ahora){
  if(!cambia('agenda', [lista, Math.floor(ahora/30)])) return;
  $('nAgenda').textContent = lista.length ? 'lo próximo' : '';
  $('agenda').replaceChildren(...(lista.length ? lista.map(c => {
    // Lo que ya ha empezado o empieza en menos de una hora va encendido.
    const li = crea('li'), ya = c.cuando <= ahora, cerca = ya || (c.hora && c.cuando - ahora < 3600);
    li.title = c.dicho + ' · clic: abrirla en tu programa de calendario';
    li.tabIndex = 0;
    li.append(crea('span', cerca ? 'ya' : 'p', cerca ? '●' : '○'), crea('span', 'que', c.titulo),
              crea('em', '', ya && c.hora ? 'ahora' : cuando_cita(c, ahora)));
    li.onclick = () => manos.cita(c.n);
    li.onkeydown = e => { if(e.key === 'Enter') li.onclick(); };
    return li;
  }) : [vacio('Nada apuntado. Dime «apúntame una reunión el jueves a las 10» o «recuérdame en 20 minutos…» y lo verás aquí.')]));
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
  const activa = crea('div', 'delante'), otras = crea('div', 'fichas');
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
  // Sin el panel de tu PC a la vista el servidor no lo mide: lo que hubiera se queda como estaba.
  if(!d.ligero){ sistema(d.sistema || {}); ventanas(d.ventanas || null); }
  agenda(d.agenda || [], ahora);
  pendientes(d.pendientes || [], ahora);
  accesos(d.accesos || []);
  archivos(d.archivos || [], ahora);
  tiempo(d.tiempo || null);
  encargos(d.encargos || []);
  rutinas(d.rutinas || []);
  tareas(d.tareas || null);
}

/* ---------- las tareas ----------
   Lo que tiene por hacer. Cada una se marca hecha con un clic en su casilla (y se deshace
   con otro), se borra con su boton y se anade escribiendola arriba: nada de eso pasa por
   Claude. Lo que dice una tarea se pinta como texto. */
function tarea(t){
  const vencida = !t.hecha && typeof t.dias === 'number' && t.dias < 0;
  const li = crea('li', 'tarea' + (t.hecha ? ' hecha' : '') + (vencida ? ' vencida' : ''));
  const marca = boton('marca', t.hecha ? 'Volver a dejarla pendiente' : 'Marcar como hecha');
  marca.setAttribute('aria-label', (t.hecha ? 'Volver a dejar pendiente «' : 'Marcar como hecha «') + t.texto + '»');
  marca.setAttribute('aria-pressed', String(!!t.hecha));
  marca.onclick = () => manos.tarea({n:t.n, hecha:!t.hecha});
  const quita = boton('quita', 'Borrar «' + t.texto + '»');
  quita.textContent = '×';
  quita.onclick = () => manos.tarea({n:t.n, quita:true});
  li.title = t.dicho || t.texto;
  li.append(marca, crea('span', 'que', t.texto), quita);
  // Debajo, de que proyecto es y para cuando: el plazo lo dice el servidor («hoy», «mar 29»).
  const datos = crea('span', 'datos');
  if(t.proyecto) datos.append(crea('i', 'proy', t.proyecto));
  if(t.plazo && !t.hecha) datos.append(crea('em', '', t.plazo));
  if(datos.children.length) li.append(datos);
  return li;
}
function tareas(v){
  v = v || {pendientes:[], hechas:[], total:0, vencidas:0, hoy:0, hechas_hoy:0};
  if(!cambia('tareas', v)) return;
  $('nTareas').textContent = [v.total ? v.total + (v.total === 1 ? ' pendiente' : ' pendientes') : '',
                              v.vencidas ? v.vencidas + (v.vencidas === 1 ? ' vencida' : ' vencidas') : '',
                              !v.total && v.hechas_hoy ? 'todo hecho' : ''].filter(Boolean).join(' · ');
  // Caben las mas urgentes: el resto se le pregunta.
  const sobran = v.total - v.pendientes.length;
  const filas = [...v.pendientes.map(tarea),
                 ...(sobran > 0 ? [vacio('y ' + sobran + ' más · pregúntame «¿qué tengo pendiente?»')] : []),
                 ...v.hechas.map(tarea)];
  $('tareas').replaceChildren(...(filas.length ? filas
    : [vacio('Nada pendiente. Escríbela arriba, o dime «apúntame llamar al proveedor para el viernes».')]));
}
function tarea_nueva(e){
  e.preventDefault();
  const campo = $('tareaTexto'), texto = campo.value.trim();
  if(!texto) return;
  campo.value = '';
  manos.tarea({pon:texto});
}

/* ---------- lo que hace sola ----------
   Las rutinas (a una hora, los dias que toque) y las carpetas que vigila. El panel
   solo existe si hay alguna; cada una se quita con su boton. */
function rutinas(lista){
  $('pRutinas').hidden = !lista.length;
  if(!cambia('rutinas', lista)) return;
  const horas = lista.filter(r => r.tipo === 'hora').length, carpetas = lista.length - horas;
  $('nRutinas').textContent = [horas ? horas + (horas === 1 ? ' rutina' : ' rutinas') : '',
                               carpetas ? carpetas + (carpetas === 1 ? ' vigilancia' : ' vigilancias') : ''].filter(Boolean).join(' · ');
  // Caben cinco: el resto se le pregunta («¿qué rutinas tengo?»).
  const sobran = lista.length - 5;
  $('rutinas').replaceChildren(...lista.slice(0, 5).map(r => {
    const li = crea('li', 'rutina'), b = boton('quita', 'Quitar «' + r.titulo + '»');
    b.textContent = '×';
    b.onclick = () => manos.rutinaQuita(r.n);
    li.title = (r.tipo === 'hora' ? 'Rutina ' : 'Vigilancia ') + r.n + ' · solo con ALPHA abierta';
    li.append(crea('span', 'p', r.tipo === 'hora' ? '↻' : '◉'), crea('span', 'que', r.titulo), crea('em', '', r.cuando), b);
    return li;
  }), ...(sobran > 0 ? [vacio('y ' + sobran + ' más · pregúntame «¿qué rutinas tengo?»')] : []));
}

/* ---------- encargos aparte ----------
   Lo que ALPHA esta haciendo en segundo plano mientras se habla con ella. El panel
   solo existe si hay alguno: en marcha (con por donde va y un boton para pararlo)
   o terminado (con lo que saco, a un clic). */
const COMO = {marcha:'en marcha', hecho:'hecho', medias:'a medias', parado:'parado', tope:'tope de gasto', fallo:'falló'};
const rato = s => s < 90 ? Math.round(s) + ' s' : Math.round(s/60) + ' min';
function encargos(lista){
  // Los que están en marcha y los dos últimos terminados: el resto ya se dijo.
  lista = lista.filter(e => e.como === 'marcha').concat(lista.filter(e => e.como !== 'marcha').slice(0, 2));
  $('pEncargos').hidden = !lista.length;
  // El tiempo de uno en marcha se repinta cada diez segundos, no cada dos: el boton de parar no baila.
  if(!cambia('encargos', lista.map(e => [e.n, e.como, e.paso, e.pasos, e.como === 'marcha' ? Math.floor(e.segundos/10) : 0]))) return;
  const vivos = lista.filter(e => e.como === 'marcha').length;
  $('nEncargos').textContent = vivos ? vivos + ' en marcha' : 'terminados';
  $('encargos').replaceChildren(...lista.map(e => {
    const li = crea('li', 'encargo ' + e.como), va = crea('div', 'va'), b = boton('mas', '');
    const marca = e.como === 'marcha' ? ['ya', '●'] : e.como === 'hecho' ? ['ok', '✓'] : ['mal', '✕'];
    const cuenta = [COMO[e.como] || e.como, rato(e.segundos)];
    if(e.usd >= 0.005) cuenta.push(coma(e.usd, 2) + ' $');
    li.title = 'Encargo ' + e.n + ' · ' + e.pasos + (e.pasos === 1 ? ' paso' : ' pasos');
    li.append(crea('span', marca[0], marca[1]), crea('span', 'que', e.titulo), crea('em', '', cuenta.join(' · ')));
    if(e.como === 'marcha'){
      b.textContent = 'parar'; b.title = 'Parar este encargo';
      b.onclick = () => manos.encargoPara(e.n);
      va.append(crea('span', '', e.paso || 'empezando'), b);
    } else {
      b.textContent = 'ver'; b.title = 'Ver lo que sacó';
      b.onclick = () => manos.encargoVer({n:e.n, titulo:e.titulo, dice:e.dice});
      va.append(crea('span', '', e.dice), b);
    }
    li.append(va);
    return li;
  }));
}

/* ---------- el tiempo ----------
   Lo unico de los paneles que sale del PC: el nombre de la ciudad, y solo si la persona
   la escribe. Hasta entonces no se pide nada: aqui solo esta la casilla para escribirla.
   A Claude le llega solo cuando se le pregunta por el tiempo, y la casilla lo dice. */
const NUBE = 'M7 15.5h10a4 4 0 0 0 .7-7.94A6 6 0 0 0 6.2 8.6 3.5 3.5 0 0 0 7 15.5z';
const DIBUJOS = {
  sol:['M12 8a4 4 0 1 0 0 8a4 4 0 0 0 0-8z', 'M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8'],
  luna:['M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z'],
  nubes:['M7 18.5h10a4 4 0 0 0 .7-7.94A6 6 0 0 0 6.2 11.6 3.5 3.5 0 0 0 7 18.5z'],
  claros:['M9.2 7.6A3.6 3.6 0 0 1 15.9 9.1', 'M12.5 2.2v1.7M6.6 4.6l1.2 1.2M18.4 4.6l-1.2 1.2',
          'M8 19.5h9a3.6 3.6 0 0 0 .6-7.15A5.4 5.4 0 0 0 7.3 13.3 3.1 3.1 0 0 0 8 19.5z'],
  niebla:['M4 8h16M7 12h13M4 16h14M8 20h8'],
  lluvia:[NUBE, 'M8.5 18l-1 3M12.5 18l-1 3M16.5 18l-1 3'],
  nieve:[NUBE, 'M8 18.6v.01M12 20.6v.01M16 18.6v.01M10 22v.01M14 22v.01'],
  tormenta:[NUBE, 'M13 16.5l-2.5 3h3L11.5 23'],
};
function dibujo(tipo){
  const s = document.createElementNS(NS, 'svg');
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('class', 'dib'); s.setAttribute('aria-hidden', 'true');
  for(const d of DIBUJOS[tipo] || DIBUJOS.nubes){ const p = document.createElementNS(NS, 'path'); p.setAttribute('d', d); s.append(p); }
  return s;
}
const SIN_CIUDAD = () => ({abierto:false, lugares:null, dice:'', busca:false, texto:''});
let clima = SIN_CIUDAD();                     // la casilla de la ciudad: abierta o no, y lo que ha encontrado
const repinta_tiempo = () => tiempo((datos && datos.tiempo) || null);
function que_dia(fecha){                      // '2026-12-25' -> «hoy», o el dia de la semana
  const [a, m, d] = String(fecha).split('-').map(Number), hoy = new Date();
  if(a === hoy.getFullYear() && m === hoy.getMonth() + 1 && d === hoy.getDate()) return 'hoy';
  return new Date(a, m - 1, d).toLocaleDateString('es-ES', {weekday:'short'}).replace('.', '');
}
async function busca_ciudad(texto){
  const ciudad = String(texto || '').replace(/\s+/g, ' ').trim();
  if(ciudad.length < 2 || clima.busca) return;
  Object.assign(clima, {busca:true, dice:'', lugares:null, texto:ciudad});
  repinta_tiempo();
  try{
    const r = await manos.tiempoBusca(ciudad);
    clima.lugares = (r && r.lugares) || [];
    if(!clima.lugares.length) clima.dice = 'No encuentro ninguna ciudad que se llame así.';
  }catch(e){ clima.dice = (e && e.message) || 'No he podido buscarla.'; }
  clima.busca = false;
  repinta_tiempo();
}
function casilla(t){                          // escribir la ciudad, y elegir entre las que se llaman asi
  const f = crea('form', 'busca'), campo = crea('input'), ir = boton('', 'Buscar esa ciudad');
  campo.type = 'text'; campo.maxLength = 60; campo.placeholder = 'tu ciudad'; campo.autocomplete = 'off';
  campo.spellcheck = false; campo.value = clima.texto; campo.setAttribute('aria-label', 'Tu ciudad');
  ir.type = 'submit'; ir.textContent = clima.busca ? 'buscando…' : 'buscar'; ir.disabled = clima.busca;
  f.append(campo, ir);
  f.onsubmit = e => { e.preventDefault(); busca_ciudad(campo.value); };
  const partes = [crea('p', 'callado', 'Dime tu ciudad y te enseño el tiempo que hace. Su nombre viaja a Open-Meteo, un servicio de internet; a Claude, solo si me preguntas por el tiempo.'), f];
  if(clima.dice) partes.push(crea('p', 'callado cae', clima.dice));
  for(const l of clima.lugares || []){
    const b = boton('sitio', 'Usar ' + l.nombre);
    b.append(crea('b', '', l.nombre), crea('span', '', l.zona || ''));
    b.onclick = () => { clima = SIN_CIUDAD(); manos.tiempoPon({nombre:l.nombre, lat:l.lat, lon:l.lon}); };
    partes.push(b);
  }
  if(t){
    const no = boton('mas', 'Dejar la ciudad como está');
    no.textContent = 'cancelar';
    no.onclick = () => { clima = SIN_CIUDAD(); repinta_tiempo(); };
    partes.push(no);
  }
  return partes;
}
function tiempo(t){
  const arriba = $('clima'), hay = !!t && typeof t.grados === 'number';
  arriba.hidden = !hay;
  if(hay && cambia('clima', [t.lugar, t.grados, t.dice, t.dibujo])){
    arriba.replaceChildren(dibujo(t.dibujo), crea('b', '', t.grados + '°'), crea('span', '', t.dice || ''));
    arriba.title = 'El tiempo en ' + t.lugar + ' · datos de Open-Meteo.com';
  }
  if(!cambia('tiempo', [t, clima])) return;
  $('tiempoDonde').textContent = t ? t.lugar : 'sin ciudad';
  if(!t || clima.abierto){ $('tiempo').replaceChildren(...casilla(t)); return; }
  const partes = [];
  if(!hay) partes.push(crea('p', 'callado' + (t.fallo ? ' cae' : ''), t.fallo || 'Preguntando qué tiempo hace en ' + t.lugar + '…'));
  else {
    const hoy = crea('div', 'hoy'), dicho = crea('div'), dias = crea('ul', 'dias');
    const mas = [typeof t.siente === 'number' ? 'sensación ' + t.siente + '°' : '', typeof t.viento === 'number' ? 'viento ' + t.viento + ' km/h' : ''];
    dicho.append(crea('span', '', t.dice || 'ahora'), crea('em', '', mas.filter(Boolean).join(' · ')));
    hoy.append(dibujo(t.dibujo), crea('b', '', t.grados + '°'), dicho);
    if(t.cuando){ const d = new Date(t.cuando*1000); hoy.title = 'Leído a las ' + dos(d.getHours()) + ':' + dos(d.getMinutes()); }
    for(const d of t.dias || []){
      // Maxima y minima a la vista; el resto (que tiempo hara y cuanta lluvia), al pasar el raton.
      const li = crea('li', typeof d.lluvia === 'number' && d.lluvia >= 40 ? 'llueve' : ''), grados = crea('p');
      li.title = [d.dice, 'máxima ' + d.max + '°', 'mínima ' + d.min + '°', typeof d.lluvia === 'number' ? 'lluvia ' + d.lluvia + ' %' : ''].filter(Boolean).join(' · ');
      grados.append(crea('b', '', d.max + '°'), crea('em', '', d.min + '°'));
      li.append(crea('span', '', que_dia(d.fecha)), dibujo(d.dibujo), grados);
      dias.append(li);
    }
    partes.push(hoy, dias);
  }
  const pie = crea('p', 'pie-tiempo'), otra = boton('mas', 'Poner otra ciudad'), fuera = boton('mas', 'Quitar la ciudad: no se vuelve a pedir nada');
  const fuente = crea('a', 'mas', 'Open-Meteo.com');
  otra.textContent = 'cambiar'; otra.onclick = () => { clima = {...SIN_CIUDAD(), abierto:true}; repinta_tiempo(); };
  fuera.textContent = 'quitar'; fuera.onclick = () => { clima = SIN_CIUDAD(); manos.tiempoQuita(); };
  // La licencia de los datos pide decir de quien son, con enlace, junto a donde se ensenan.
  fuente.href = 'https://open-meteo.com/'; fuente.target = '_blank'; fuente.rel = 'noopener noreferrer';
  fuente.title = 'Datos del tiempo de Open-Meteo.com (CC BY 4.0)';
  pie.append(otra, fuera, fuente);
  partes.push(pie);
  $('tiempo').replaceChildren(...partes);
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
const PASOS = 7, RECOGE = 20000;       // la ficha se recoge sola un rato despues de acabar
let pedido = '', pasos = [], reloj_paso = 0, acabada = '', cuenta = '', recogida = false, reloj_ficha = 0;
function pinta_ahora(){
  const lista = $('ahora');
  // La ficha solo esta mientras hay pasos que ensenar: una charla sin herramientas no la saca.
  $('fichaAhora').hidden = !pasos.length || recogida;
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
  recogida = false; clearTimeout(reloj_ficha);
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
  recogida = false; clearTimeout(reloj_ficha);
  pinta_ahora();
}
function fin(ev){
  if(!pedido && !pasos.length) return;
  acabada = ev && typeof ev.segundos === 'number' ? 'en ' + coma(ev.segundos) + ' s' : 'hecha';
  pinta_ahora();
  // Acabada la orden, la ficha se queda un rato y se recoge. Lo que espera tu clic, no.
  clearTimeout(reloj_ficha);
  reloj_ficha = setTimeout(() => {
    if(pasos.some(p => p.como === 'espera')) return;
    recogida = true; pinta_ahora();
  }, RECOGE);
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

/* ---------- el reloj, el saludo y la onda ---------- */
function reloj(){
  const d = new Date();
  $('hora').textContent = dos(d.getHours()) + ':' + dos(d.getMinutes());
  $('fecha').textContent = d.toLocaleDateString('es-ES', {weekday:'long', day:'numeric', month:'long'});
  $('hola').textContent = saludo(d.getHours());
}
const saludo = hora => hora < 6 ? 'Buenas noches.' : hora < 13 ? 'Buenos días.' : hora < 21 ? 'Buenas tardes.' : 'Buenas noches.';
const BARRAS = 28;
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
    b.style.height = (3 + 26*Math.min(1, nivel*1.6)*forma).toFixed(0) + 'px';
  });
}

function arranca(m){
  if(manos) return;
  manos = m;
  prepara_sistema();
  $('tareaNueva').onsubmit = tarea_nueva;
  for(let i = 0; i < BARRAS; i++){ const b = crea('i'); barras.push(b); $('onda').append(b); }
  for(const b of $('sonido').children) if(b.dataset && b.dataset.accion) b.onclick = () => manos.tecla(b.dataset.accion);
  for(const b of $('rapidas').children) b.onclick = () => manos.di(b.textContent);
  reloj(); setInterval(reloj, 10000);
  pinta_ahora();
  mes({});
  requestAnimationFrame(onda);
}
const visible = () => !document.hidden && $('sistema').offsetParent !== null;

return Object.freeze({arranca, pinta, sentidos, orden, paso, fin, tiempos, mes, micro, visible,
                      _:{tasa, hace, cita, inicial, tipo, parte, gigas, miles, que_dia, saludo, tarea}});
})();
