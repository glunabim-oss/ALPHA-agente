'use strict';
/* Las escenas de la ventana. En reposo, solo ella y su voz. Cuando ALPHA trabaja en
   algo (o tocas una pestana), la ventana cambia al panel de ese tema: la agenda con su
   calendario, el correo, los contactos, los archivos, tu PC, o la conversacion entera.

   No habla con el servidor: el puente le presta las manos.
     AlphaEscenas.arranca({escena, di, escribe, calla, cita, ponCorreo, refresca, tarea, contacto})   una vez, al abrir
     AlphaEscenas.pon(nombre)     cambiar de escena: ella, agenda, correo, contactos, archivos, pc, charla
     AlphaEscenas.paso(ev)        un paso de ALPHA: si tiene tema, se ensena su panel
     AlphaEscenas.pinta(datos)    lo que trae el tablero: la ficha de tu dia y las cuentas de las pestanas
     AlphaEscenas.vuelve()        volver con ella; dice si habia de donde volver
     AlphaEscenas.cual()          la escena que se ve

   Lo que pinta del correo lo ha escrito otra gente: entra siempre como texto
   (textContent), nunca como pagina. Igual el nombre de quien te escribe, al proponerlo
   como contacto. */
const AlphaEscenas = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => {
  const e = document.createElement(tag);
  if(clase) e.className = clase;
  if(texto !== undefined) e.textContent = texto;
  return e;
};
const boton = (clase, texto) => { const b = crea('button', clase, texto); b.type = 'button'; return b; };
const vacio = texto => crea('li', 'vacio', texto);
const dos = n => String(n).padStart(2, '0');
const iso = d => d.getFullYear() + '-' + dos(d.getMonth() + 1) + '-' + dos(d.getDate());
const de_iso = texto => { const [a, m, d] = String(texto).split('-').map(Number); return new Date(a, m - 1, d); };
const mayuscula = t => t.charAt(0).toUpperCase() + t.slice(1);

const ESCENAS = ['ella', 'agenda', 'correo', 'contactos', 'archivos', 'pc', 'charla'];
const TEMAS = ['agenda', 'correo', 'contactos', 'archivos', 'pc'];      // los que ALPHA puede abrir sola
let manos = null, escena = 'ella';

/* ---------- cambiar de escena ---------- */
function pon(nombre){
  if(!ESCENAS.includes(nombre)) return false;
  const cambia = nombre !== escena;
  escena = nombre;
  document.body.dataset.escena = nombre;
  for(const b of document.querySelectorAll('#temas [data-escena]'))
    b.setAttribute('aria-pressed', String(b.dataset.escena === nombre));
  if(!manos) return true;
  if(nombre === 'agenda'){ trae_mes(); if(cambia) manos.refresca(); }
  else if(nombre === 'correo'){ if(cambia || !buzon.vista) trae_correo({}); }
  else if(nombre === 'contactos'){ if(cambia || (!gente.vista && !gente.pidiendo)) trae_contactos(); }
  else if(cambia && nombre !== 'ella') manos.refresca();
  return true;
}
const vuelve = () => escena !== 'ella' && pon('ella');
const cual = () => escena;

// Un paso de ALPHA. Si es de un tema con panel, se ensena, y se vuelve a pedir lo que ese
// panel pinta: acaba de cambiar (una cita nueva, un correo abierto).
function paso(ev){
  const tema = ev && ev.tema;
  if(!TEMAS.includes(tema)) return;
  if(tema !== escena) pon(tema);
  else if(tema === 'agenda'){ trae_mes(); manos.refresca(); }
  else if(tema === 'correo') trae_correo({});
  else if(tema === 'contactos') trae_contactos();
  else if(manos) manos.refresca();
}

/* ---------- la agenda: el mes ---------- */
const mes = {anio:0, mes:0, datos:null, tareas:{}, elegido:'', pedido:0};
const MAS = 3;                                   // citas y tareas que caben en la casilla de un dia
function este_mes(){ const hoy = new Date(); mes.anio = hoy.getFullYear(); mes.mes = hoy.getMonth() + 1; mes.elegido = iso(hoy); }
async function trae_mes(){
  if(!mes.anio) este_mes();
  const pedido = ++mes.pedido;
  pinta_mes();
  let visto;
  try{ visto = await manos.escena({cual:'agenda', anio:mes.anio, mes:mes.mes}); }
  catch(e){ return; }                            // sin respuesta se queda lo que habia
  if(pedido !== mes.pedido || !visto || !visto.mes) return;
  mes.datos = visto.mes;
  mes.tareas = visto.tareas && typeof visto.tareas === 'object' ? visto.tareas : {};
  pinta_mes();
}
function mueve(cuanto){
  if(!cuanto){ este_mes(); }
  else{
    const d = new Date(mes.anio, mes.mes - 1 + cuanto, 1);
    mes.anio = d.getFullYear(); mes.mes = d.getMonth() + 1;
    // Al cambiar de mes se elige su dia 1, salvo que sea el mes de hoy.
    const hoy = new Date();
    mes.elegido = hoy.getFullYear() === mes.anio && hoy.getMonth() + 1 === mes.mes ? iso(hoy) : iso(d);
  }
  mes.datos = null;
  mes.tareas = {};
  trae_mes();
}
const del_dia = dia => (mes.datos && mes.datos.mes === mes.anio + '-' + dos(mes.mes) && mes.datos.dias[dia]) || [];
// Las tareas que vencen un dia: van con sus citas, en el calendario y en la lista del dia.
const vencen = dia => (mes.datos && mes.datos.mes === mes.anio + '-' + dos(mes.mes) && mes.tareas[dia]) || [];
const cuantas = (n, una, varias) => n + ' ' + (n === 1 ? una : varias);
function fila_tarea(t, plazo){                  // con `plazo`, debajo va para cuando es
  const li = crea('li', 'tarea' + (t.hecha ? ' hecha' : '') + (!t.hecha && typeof t.dias === 'number' && t.dias < 0 ? ' vencida' : ''));
  const marca = boton('marca');
  marca.title = t.hecha ? 'Volver a dejarla pendiente' : 'Marcar como hecha';
  marca.setAttribute('aria-label', (t.hecha ? 'Volver a dejar pendiente «' : 'Marcar como hecha «') + t.texto + '»');
  marca.setAttribute('aria-pressed', String(!!t.hecha));
  marca.onclick = e => { e.stopPropagation(); manos.tarea({n:t.n, hecha:!t.hecha}); };
  li.title = t.dicho || t.texto;
  li.append(marca, crea('span', 'que', t.texto));
  if(plazo && t.plazo) li.append(crea('i', '', typeof t.dias === 'number' && t.dias < -1 ? 'vencida ' + t.plazo : t.plazo));
  return li;
}
function pinta_mes(){
  const primero = new Date(mes.anio, mes.mes - 1, 1), hoy = iso(new Date());
  $('mesNombre').textContent = mayuscula(primero.toLocaleDateString('es-ES', {month:'long', year:'numeric'}));
  const hueco = (primero.getDay() + 6) % 7;      // la semana empieza en lunes
  const dias = new Date(mes.anio, mes.mes, 0).getDate(), casillas = Math.ceil((hueco + dias)/7)*7;
  const todas = [];
  for(let i = 0; i < casillas; i++){
    const d = new Date(mes.anio, mes.mes - 1, 1 - hueco + i), dia = iso(d), fuera = d.getMonth() + 1 !== mes.mes;
    const citas = fuera ? [] : del_dia(dia), tareas = fuera ? [] : vencen(dia);
    const b = boton('dia' + (fuera ? ' fuera' : '') + (dia === hoy ? ' es-hoy' : '') + (dia === mes.elegido ? ' elegido' : '')
                    + (d.getDay() === 0 || d.getDay() === 6 ? ' finde' : ''));
    b.title = mayuscula(d.toLocaleDateString('es-ES', {weekday:'long', day:'numeric', month:'long'}))
      + (citas.length ? ' · ' + cuantas(citas.length, 'cita', 'citas') : '')
      + (tareas.length ? ' · ' + cuantas(tareas.length, 'tarea', 'tareas') : '');
    b.append(crea('b', '', String(d.getDate())));
    // Primero las citas y luego lo que vence ese dia; si no cabe todo, se dice cuanto falta.
    const todo = [...citas.map(c => crea('span', 'c' + (c.hora ? '' : ' todo'), (c.hora ? c.hora + ' ' : '') + c.titulo)),
                  ...tareas.map(t => crea('span', 'c vence', t.texto))];
    b.append(...todo.slice(0, todo.length > MAS ? MAS - 1 : MAS));
    if(todo.length > MAS) b.append(crea('em', '', '+' + (todo.length - MAS + 1) + ' más'));
    b.onclick = () => {
      mes.elegido = dia;
      if(fuera) mueve(d < primero ? -1 : 1), mes.elegido = dia, pinta_mes();
      else pinta_mes();
    };
    todas.push(b);
  }
  $('calendario').replaceChildren(...todas);
  $('calendario').dataset.semanas = String(casillas/7);
  pinta_dia();
}
function pinta_dia(){
  const d = de_iso(mes.elegido), citas = del_dia(mes.elegido), tareas = vencen(mes.elegido), hoy = iso(new Date());
  const largo = d.toLocaleDateString('es-ES', {weekday:'long', day:'numeric', month:'long'});
  // Hoy se dice corto («Hoy · viernes, 25»): al lado tiene que caber cuantas citas y tareas tiene.
  $('diaNombre').textContent = mes.elegido === hoy
    ? 'Hoy · ' + d.toLocaleDateString('es-ES', {weekday:'long', day:'numeric'}) : mayuscula(largo);
  $('diaCuenta').textContent = [citas.length ? cuantas(citas.length, 'cita', 'citas') : '',
                                tareas.length ? cuantas(tareas.length, 'tarea', 'tareas') : ''].filter(Boolean).join(' · ');
  $('delDia').replaceChildren(...(citas.length || tareas.length ? [...citas.map(c => {
    const li = crea('li');
    li.tabIndex = 0;
    li.title = 'Clic: abrirla en tu programa de calendario';
    li.append(crea('em', '', c.hora ? c.hora + (c.fin ? '–' + c.fin : '') : 'todo el día'),
              crea('span', 'que', c.titulo + (c.lugar ? ' · ' + c.lugar : '') + (c.repite ? ' · se repite' : '')));
    li.onclick = () => manos.cita(c.n);
    li.onkeydown = e => { if(e.key === 'Enter') li.onclick(); };
    return li;
  }), ...tareas.map(t => fila_tarea(t))] : [vacio(mes.datos ? 'Nada apuntado este día. Dime «apúntame una reunión el jueves a las 10» y aparecerá aquí.'
                        : 'Mirando la agenda…')]));
}

/* ---------- el correo ---------- */
const buzon = {vista:null, dice:'', cae:false, pedido:0};
const siglas = nombre => {
  const partes = String(nombre || '').replace(/[^\p{L}\p{N} ]/gu, ' ').trim().split(/\s+/).filter(Boolean);
  return ((partes[0] || '·')[0] + (partes.length > 1 ? partes[partes.length - 1][0] : '')).toUpperCase();
};
// Cuando llego un correo, dicho corto para la lista: la hora si es de hoy, «ayer», o el dia.
const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
function llego(c){
  if(!c.momento) return c.cuando || '';
  const d = new Date(c.momento*1000), hoy = new Date();
  const dias = Math.round((new Date(hoy.getFullYear(), hoy.getMonth(), hoy.getDate()) - new Date(d.getFullYear(), d.getMonth(), d.getDate()))/86400000);
  if(dias <= 0) return dos(d.getHours()) + ':' + dos(d.getMinutes());
  if(dias === 1) return 'ayer';
  return d.getDate() + ' ' + MESES[d.getMonth()] + (d.getFullYear() === hoy.getFullYear() ? '' : ' ' + d.getFullYear());
}
async function trae_correo(pide){
  const pedido = ++buzon.pedido;
  if(!buzon.vista || pide.refresca || pide.abre !== undefined){ buzon.dice = pide.abre !== undefined ? 'Abriendo el correo…' : 'Mirando el buzón…'; buzon.cae = false; pinta_correo(); }
  let visto;
  try{ visto = await manos.escena({cual:'correo', ...pide}); }
  catch(e){
    if(pedido !== buzon.pedido) return;
    buzon.dice = (e && e.message) || 'No he podido mirar el correo.'; buzon.cae = true;
    pinta_correo();
    return;
  }
  if(pedido !== buzon.pedido || !visto) return;
  buzon.vista = visto; buzon.dice = ''; buzon.cae = false;
  pinta_correo();
}
function pinta_correo(){
  const v = buzon.vista, cuenta = v && v.cuenta, lista = v && v.lista, abierto = v && v.abierto;
  const escribe = v && v.remitente;               // quien escribe el correo abierto, y si ya es un contacto
  const sin_cuenta = !!cuenta && !cuenta.puesta;
  $('correoDe').textContent = cuenta && cuenta.puesta ? cuenta.direccion : '';
  $('correoPon').hidden = !sin_cuenta;
  $('correoRefresca').hidden = sin_cuenta;
  const dice = buzon.dice || (sin_cuenta ? 'Aún no has puesto tu correo. Con él leo tu bandeja, te la resumo y te preparo las respuestas; nada sale sin tu clic.'
    : lista && !lista.correos.length ? (lista.busca ? 'Ningún correo cumple lo que se buscaba.' : 'No hay correos en esta carpeta.') : '');
  $('correoDice').textContent = dice;
  $('correoDice').hidden = !dice;
  $('correoDice').classList.toggle('cae', buzon.cae);
  $('correoCarpeta').textContent = lista ? lista.carpeta + (lista.busca ? ' · búsqueda' : '') : 'Bandeja de entrada';
  $('correoCuenta').textContent = lista ? (lista.sin_leer ? lista.sin_leer + ' sin leer · ' : '') + lista.total + (lista.total === 1 ? ' correo' : ' correos') : '';
  $('correos').replaceChildren(...((lista && lista.correos) || []).map(c => {
    const elegida = abierto && abierto.n === c.n && abierto.carpeta === lista.carpeta;
    const li = crea('li', 'carta' + (c.leido ? '' : ' nueva') + (elegida ? ' elegida' : '')), datos = crea('div', 'de');
    li.tabIndex = 0;
    li.title = 'Clic: leerlo aquí. No se marca como leído.';
    datos.append(crea('b', '', c.quien), crea('span', 'que', c.asunto + (c.adjuntos ? ' · con adjuntos' : '')));
    const cuando = crea('em', '', llego(c));
    cuando.title = c.cuando || '';
    li.append(crea('span', 'sigla', siglas(c.quien)), datos, cuando);
    li.onclick = () => trae_correo({abre:c.n, carpeta:lista.carpeta});
    li.onkeydown = e => { if(e.key === 'Enter') li.onclick(); };
    return li;
  }));
  const hoja = $('abierto');
  if(!abierto){
    hoja.replaceChildren(crea('p', 'callado', sin_cuenta ? 'Cuando pongas tu correo, aquí leerás cada mensaje.'
      : 'Elige un correo de la lista, o pídemelo: «léeme el último correo».'));
    return;
  }
  const cabeza = crea('div', 'sobre'), quien = crea('p', 'quien'), hacer = crea('div', 'hacer');
  quien.append(crea('b', '', 'De '), abierto.de);
  cabeza.append(crea('h4', '', abierto.asunto), quien);
  if(abierto.para){ const para = crea('p', 'quien'); para.append(crea('b', '', 'Para '), abierto.para); cabeza.append(para); }
  cabeza.append(crea('p', 'quien', mayuscula(abierto.fecha) + ' · n.º ' + abierto.n + ' de «' + abierto.carpeta + '»'));
  const partes = [cabeza];
  if(abierto.adjuntos && abierto.adjuntos.length){
    const fila = crea('div', 'adjuntos');
    for(const a of abierto.adjuntos) fila.append(crea('span', 'adjunto', a.nombre + ' · ' + a.peso));
    partes.push(fila);
  }
  // El texto del correo: tal cual, como texto. Nada de lo que traiga se interpreta.
  partes.push(crea('p', 'carta-texto', abierto.texto || '(el correo no trae texto)'));
  if(abierto.cortado) partes.push(crea('p', 'callado', 'El correo es más largo: aquí está el principio.'));
  const lee = boton('lleno', 'Léemelo'), responde = boton('', 'Responder'), resume = boton('', 'Resúmelo');
  const cual_es = 'el correo n.º ' + abierto.n + ' de «' + abierto.carpeta + '»';
  lee.onclick = () => manos.di('Léeme ' + cual_es);
  resume.onclick = () => manos.di('Resúmeme ' + cual_es);
  responde.onclick = () => manos.escribe('Responde a ' + cual_es + ' diciendo que ');
  hacer.append(lee, resume, responde);
  if(abierto.adjuntos && abierto.adjuntos.length){
    const guarda = boton('', 'Guardar adjuntos');
    guarda.onclick = () => manos.di('Guarda los adjuntos de ' + cual_es);
    hacer.append(guarda);
  }
  if(escribe && escribe.n){
    // Ya es un contacto: a su ficha.
    const ficha = boton('', 'Ver su ficha');
    ficha.title = escribe.nombre + ' está en tus contactos';
    ficha.onclick = () => { gente.elegido = escribe.n; pon('contactos'); };
    hacer.append(ficha);
  }else if(escribe){
    // No lo es: se guarda con un clic. El nombre lo puso quien escribe; se ve con su direccion antes de pulsar.
    const guarda = boton('', 'Guardar contacto');
    guarda.title = 'Guardar a ' + escribe.nombre + ' (' + escribe.correo + ') en tus contactos';
    guarda.onclick = async () => {
      try{ toma_contactos(await manos.contacto({pon:{nombre:escribe.nombre, correo:escribe.correo}})); trae_correo({}); }
      catch(e){ buzon.dice = en_llano(e, 'No he podido guardarlo.'); buzon.cae = true; pinta_correo(); }
    };
    hacer.append(guarda);
  }
  partes.push(hacer);
  hoja.replaceChildren(...partes);
}

/* ---------- los contactos ---------- */
// La gente con la que trabajas. La lista entera llega de este PC; buscar, elegir, guardar y borrar
// se hace aqui y no pasa por Claude. `elegido` es el n.o del contacto que ensena la ficha, o 0
// si la ficha esta en blanco para apuntar a alguien nuevo.
const gente = {vista:null, elegido:null, busca:'', dice:'', pintado:'', ultimo:null, borra:0, reloj:0, pedido:0, pidiendo:0};
const CAMPOS = [['pNombre', 'nombre'], ['pCorreo', 'correo'], ['pTelefono', 'telefono'], ['pEmpresa', 'empresa'], ['pNota', 'nota']];
const sin_tildes = t => String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\s+/g, ' ').trim();
// Lo que no vale se dice junto al dato, en llano: sin el codigo que el puente le cuelga al final.
const en_llano = (e, si_no) => String((e && e.message) || si_no).replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const el_elegido = () => (gente.vista && gente.elegido && gente.vista.contactos.find(c => c.n === gente.elegido)) || null;
function toma_contactos(visto){
  if(!visto || !Array.isArray(visto.contactos)) return;
  gente.vista = visto;
  // Al que ALPHA acaba de mirar o de apuntar se le ensena elegido.
  if(visto.ultimo && visto.ultimo !== gente.ultimo) gente.elegido = visto.ultimo;
  gente.ultimo = visto.ultimo || null;
  // Si el elegido ya no esta (se borro), el primero. La ficha en blanco (0) se respeta mientras haya alguien.
  if(!(gente.elegido === 0 && visto.contactos.length) && !visto.contactos.some(c => c.n === gente.elegido))
    gente.elegido = visto.contactos.length ? visto.contactos[0].n : 0;
  pinta_contactos();
}
async function trae_contactos(){
  const pedido = ++gente.pedido;
  let visto;
  gente.pidiendo++;
  try{ visto = await manos.escena({cual:'contactos'}); }
  catch(e){ return; }                            // sin respuesta se queda lo que habia
  finally{ gente.pidiendo--; }
  if(pedido === gente.pedido) toma_contactos(visto);
}
// Un clic que cambia los contactos. Lo que no vale (una direccion mal escrita, un nombre repetido) se dice en la ficha.
async function manda_contacto(cuerpo){
  // Lo que se pidio antes de este clic ya no vale: llegaria contando como estaban las cosas antes de guardar.
  const pedido = ++gente.pedido;
  gente.dice = '';
  try{
    const visto = await manos.contacto(cuerpo);
    gente.pintado = '';                          // la ficha se vuelve a llenar con lo guardado, ya limpio
    if(pedido === gente.pedido) toma_contactos(visto);
    else trae_contactos();                       // otra peticion se cruzo por medio: se pide como ha quedado todo
    return true;
  }catch(e){
    gente.dice = en_llano(e, 'No he podido guardarlo.');
    pinta_persona();
    return false;
  }
}
function elige(n){
  gente.elegido = n; gente.dice = ''; gente.borra = 0;
  pinta_contactos();
}
function pinta_contactos(){
  const v = gente.vista, todos = (v && v.contactos) || [];
  const palabras = sin_tildes(gente.busca).split(' ').filter(Boolean);
  const son = !palabras.length ? todos : todos.filter(c => {
    const texto = sin_tildes([c.nombre, c.empresa, c.correo, c.telefono, c.nota].join(' '));
    return palabras.every(p => texto.includes(p));
  });
  $('genteCuenta').textContent = palabras.length ? son.length + ' de ' + todos.length : todos.length ? String(todos.length) : '';
  $('gente').replaceChildren(...(son.length ? son.map(c => {
    const li = crea('li', 'carta' + (c.n === gente.elegido ? ' elegida' : '')), datos = crea('div', 'de');
    li.tabIndex = 0;
    datos.append(crea('b', '', c.nombre), crea('span', 'que', [c.empresa, c.correo || c.telefono].filter(Boolean).join(' · ') || 'sin correo'));
    li.append(crea('span', 'sigla', siglas(c.nombre)), datos);
    li.onclick = () => elige(c.n);
    li.onkeydown = e => { if(e.key === 'Enter') elige(c.n); };
    return li;
  }) : [vacio(!v ? 'Mirando los contactos…' : todos.length ? 'Nadie encaja con «' + gente.busca.trim() + '».'
                : 'Aún no hay nadie. Añádelo aquí al lado, o dímelo: «apunta a Luis Ortega, de Hidrotec».')]));
  // Quien te ha escrito y aun no esta. El nombre lo puso quien escribe: va como texto, con su direccion a la vista.
  const propone = (v && Array.isArray(v.sugeridos) && v.sugeridos) || [];
  $('sugeridos').replaceChildren(...(propone.length ? propone.map(s => {
    const li = crea('li', 'carta propuesta'), datos = crea('div', 'de'), guarda = boton('pon', 'Añadir');
    datos.append(crea('b', '', s.nombre), crea('span', 'que', s.correo));
    guarda.title = 'Guardar a ' + s.nombre + ' (' + s.correo + ') en tus contactos';
    guarda.onclick = () => manda_contacto({pon:{nombre:s.nombre, correo:s.correo}});
    li.title = s.nombre + ' · ' + s.correo;
    li.append(crea('span', 'sigla', siglas(s.nombre)), datos, guarda);
    return li;
  }) : [vacio('Quien te escriba y no esté en tus contactos saldrá aquí, para guardarlo con un clic.')]));
  pinta_persona();
}
function pinta_persona(){
  const c = el_elegido(), firma = c ? JSON.stringify([c.n].concat(CAMPOS.map(([, campo]) => c[campo]))) : 'nueva';
  // Lo que estas escribiendo no se pisa: la ficha solo se rellena al cambiar de persona o al guardar.
  if(firma !== gente.pintado){
    gente.pintado = firma;
    for(const [id, campo] of CAMPOS) $(id).value = c ? c[campo] || '' : '';
  }
  $('personaSigla').textContent = c ? siglas(c.nombre) : '+';
  $('personaNombre').textContent = c ? c.nombre : 'Nueva persona';
  $('personaDe').textContent = c ? [c.empresa, c.nota].filter(Boolean).join(' · ') || c.correo || c.telefono || 'Sin más datos todavía.'
    : 'Su nombre basta; con el correo, podré escribirle cuando me digas «mándale esto a…».';
  $('personaGuarda').textContent = c ? 'Guardar' : 'Añadir';
  // Lo ultimo que te ha escrito, de lo que ya se ha visto en el correo: un clic lo abre en su panel.
  // El asunto lo puso quien escribe: entra como texto.
  const suyos = (c && Array.isArray(c.correos) && c.correos) || [];
  $('personaSuyos').hidden = !suyos.length;
  $('personaUltimos').replaceChildren(...suyos.map(m => {
    const li = crea('li', m.leido ? '' : 'nueva');
    const abre = () => { pon('correo'); trae_correo({abre:m.n, carpeta:m.carpeta}); };
    li.tabIndex = 0;
    li.title = 'Abrir este correo';
    li.append(crea('b', '', m.asunto || '(sin asunto)'), crea('em', '', (m.leido ? '' : 'sin leer · ') + llego(m)));
    li.onclick = abre;
    li.onkeydown = e => { if(e.key === 'Enter') abre(); };
    return li;
  }));
  $('personaEscribe').hidden = $('personaCorreos').hidden = !c || !c.correo;
  $('personaCita').hidden = $('personaBorra').hidden = !c;
  $('personaBorra').textContent = c && gente.borra === c.n ? '¿Seguro? Pulsa otra vez' : 'Borrar';
  $('personaDice').textContent = gente.dice;
  $('personaDice').hidden = !gente.dice;
}
function guarda_persona(e){
  e.preventDefault();
  const c = el_elegido(), campos = {};
  for(const [id, campo] of CAMPOS) campos[campo] = String($(id).value || '').trim();
  if(!campos.nombre){ gente.dice = 'Hace falta su nombre.'; pinta_persona(); $('pNombre').focus(); return; }
  manda_contacto(c ? {n:c.n, cambia:campos} : {pon:campos});
}
// Borrar pide dos clics seguidos: un contacto no se pierde por un dedo que se va.
function borra_persona(){
  const c = el_elegido();
  if(!c) return;
  clearTimeout(gente.reloj);
  if(gente.borra !== c.n){
    gente.borra = c.n;
    gente.reloj = setTimeout(() => { gente.borra = 0; pinta_persona(); }, 4000);
    pinta_persona();
    return;
  }
  gente.borra = 0;
  manda_contacto({n:c.n, quita:true});
}

/* ---------- lo que trae el tablero: la ficha de tu dia y las cuentas ---------- */
function falta(cuando, ahora){                  // cuanto falta, dicho corto
  const s = cuando - ahora;
  if(s <= 0) return 'ahora';
  if(s < 3600) return 'en ' + Math.max(1, Math.round(s/60)) + ' min';
  if(s < 6*3600) return 'en ' + Math.round(s/3600) + ' h';
  return '';
}
function cuenta(id, n){
  $(id).textContent = n ? String(n) : '';
  $(id).hidden = !n;
}
let correo_nuevo = 0;                           // el n.o del correo que ensena la ficha «Correo nuevo»
let tareas_vistas = '';                         // lo ultimo que se supo de las tareas, para notar un cambio
const FILAS = 4;                                // lo que cabe en la ficha «Tu dia», entre citas y tareas
function pinta(d){
  if(!d) return;
  const ahora = Date.now()/1000, hoy = iso(new Date()), manana = iso(new Date(Date.now() + 86400000));
  const citas = Array.isArray(d.agenda) ? d.agenda : [];
  const cerca = citas.filter(c => c.dia === hoy || c.dia === manana || c.cuando <= ahora).slice(0, 3);
  // Las tareas: las mas urgentes caben en la ficha, debajo de las citas; el resto, en su tarjeta de la agenda.
  const t = d.tareas && Array.isArray(d.tareas.pendientes) ? d.tareas : {pendientes:[], total:0, vencidas:0, hoy:0};
  const urgentes = t.pendientes.slice(0, Math.min(2, FILAS - cerca.length));
  $('diaTareas').textContent = t.vencidas ? cuantas(t.vencidas, 'tarea vencida', 'tareas vencidas')
    : t.hoy ? cuantas(t.hoy, 'tarea para hoy', 'tareas para hoy') : t.total ? cuantas(t.total, 'tarea', 'tareas') : '';
  // Si las tareas han cambiado (un clic aqui, o ALPHA apunto una), el calendario se vuelve a pedir.
  const firma = JSON.stringify(d.tareas || null);
  if(firma !== tareas_vistas){
    const primera = !tareas_vistas;
    tareas_vistas = firma;
    if(!primera && escena === 'agenda' && manos) trae_mes();
  }
  $('fichaDia').hidden = !cerca.length && !urgentes.length;
  $('hoy').replaceChildren(...cerca.map(c => {
    const li = crea('li'), ya = c.cuando <= ahora;
    li.title = c.dicho || c.titulo;
    li.append(crea('em', '', c.hora || (c.dia === hoy || ya ? 'hoy' : 'mañana')),
              crea('span', 'que', c.titulo + (c.lugar ? ' · ' + c.lugar : '')),
              crea('i', '', ya && c.hora ? 'ahora' : c.dia === manana && c.hora ? 'mañana' : c.hora ? falta(c.cuando, ahora) : ''));
    return li;
  }), ...urgentes.map(t => fila_tarea(t, true)));
  // La pestana cuenta lo de hoy: sus citas y lo que vence (o ya vencio).
  cuenta('cAgenda', citas.filter(c => c.dia === hoy || c.cuando <= ahora).length + (t.vencidas || 0) + (t.hoy || 0));
  cuenta('cCorreo', d.correo && d.correo.sin_leer > 0 ? d.correo.sin_leer : 0);
  // El correo nuevo mas reciente, en su ficha. Quien escribe y el asunto son de otra gente: como texto.
  const nuevo = d.correo && d.correo.sin_leer > 0 ? d.correo.ultimo : null;
  $('fichaCorreo').hidden = !nuevo;
  correo_nuevo = nuevo ? nuevo.n : 0;
  if(nuevo){
    $('correoNuevos').textContent = d.correo.sin_leer > 1 ? d.correo.sin_leer + ' sin leer' : '';
    $('correoSigla').textContent = siglas(nuevo.quien);
    $('correoQuien').textContent = nuevo.quien;
    $('correoAsunto').textContent = nuevo.asunto;
    $('correoCuando').textContent = nuevo.cuando;
  }
  cuenta('cArchivos', (Array.isArray(d.encargos) ? d.encargos : []).filter(e => e.como === 'marcha').length);
}

/* ---------- escribir, callar y los ajustes ---------- */
function escribir(abre){
  const abierta = abre === undefined ? document.body.dataset.escribe !== 'si' : !!abre;
  if(abierta) document.body.dataset.escribe = 'si'; else delete document.body.dataset.escribe;
  $('escribir').setAttribute('aria-expanded', String(abierta));
  if(abierta) $('dicho').focus();
}
const ESCRIBE_EN = ['INPUT', 'TEXTAREA', 'SELECT'];
function tecla(e){
  // Ponerse a escribir abre la barra: no hace falta buscar el boton.
  const en = e.target && e.target.tagName;
  if(e.key && e.key.length === 1 && e.key !== ' ' && !e.ctrlKey && !e.metaKey && !e.altKey && !ESCRIBE_EN.includes(en)) escribir(true);
}

function arranca(m){
  if(manos) return;
  manos = m;
  // Solo los botones: <body> tambien lleva data-escena (dice cual se ve), y con el a cuestas cada clic en
  // cualquier parte de la ventana volvia a pedir el panel que ya estaba a la vista.
  for(const b of document.querySelectorAll('button[data-escena]')) b.onclick = () => pon(b.dataset.escena);
  for(const b of document.querySelectorAll('[data-di]')) b.onclick = () => manos.di(b.dataset.di);
  $('mesAntes').onclick = () => mueve(-1);
  $('mesDespues').onclick = () => mueve(1);
  $('mesHoy').onclick = () => mueve(0);
  $('correoRefresca').onclick = () => trae_correo({refresca:true});
  $('correoPon').onclick = () => manos.ponCorreo();
  $('correoLee').onclick = () => { if(correo_nuevo) manos.di('Léeme el correo n.º ' + correo_nuevo + ' de la bandeja de entrada'); };
  $('genteBusca').oninput = () => { gente.busca = String($('genteBusca').value || ''); pinta_contactos(); };
  $('personaNueva').onclick = () => { elige(0); $('pNombre').focus(); };
  $('persona').onsubmit = guarda_persona;
  $('personaBorra').onclick = borra_persona;
  $('personaEscribe').onclick = () => { const c = el_elegido(); if(c) manos.escribe('Escribe un correo a ' + c.nombre + ' diciendo que '); };
  $('personaCorreos').onclick = () => { const c = el_elegido(); if(c) manos.di('Enséñame los últimos correos de ' + c.nombre); };
  $('personaCita').onclick = () => { const c = el_elegido(); if(c) manos.escribe('Apunta una reunión con ' + c.nombre + ' el '); };
  $('escribir').onclick = () => escribir();
  $('callar').onclick = () => manos.calla();
  // Los ajustes se cierran al elegir uno, y al tocar fuera.
  const ajustes = $('ajustes');
  for(const b of ajustes.querySelectorAll('button')) b.addEventListener('click', () => { ajustes.open = false; });
  document.addEventListener('click', e => { if(ajustes.open && !ajustes.contains(e.target)) ajustes.open = false; });
  document.addEventListener('keydown', tecla);
  este_mes();
  pinta_mes();
  pinta_correo();
  pinta_contactos();
}

return Object.freeze({arranca, pon, paso, pinta, vuelve, cual, escribir,
                      _:{siglas, falta, llego, mes, buzon, fila_tarea, gente}});
})();
