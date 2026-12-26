'use strict';
/* Las escenas de la ventana. En reposo, solo ella y su voz. Cuando LIV trabaja en
   algo (o tocas una pestana), la ventana cambia al panel de ese tema: la agenda con su
   calendario, tus proyectos, tus reuniones, el correo, los contactos, los archivos, tu PC, o la
   conversacion entera. El de las reuniones se pinta en reuniones.js, y el de los programas
   conectados, en conexiones.js.

   No habla con el servidor: el puente le presta las manos.
     LivEscenas.arranca({escena, di, escribe, calla, cita, ponCorreo, refresca, tarea, contacto,
                         imagen, suelta, adjunto, carpeta,
                         proyecto, carpetas, proyectoAbre})   una vez, al abrir
     LivEscenas.pon(nombre)     cambiar de escena: ella, agenda, proyectos, reuniones, correo, contactos, conexiones, archivos, pc, charla
     LivEscenas.paso(ev)        un paso de LIV: si tiene tema, se ensena su panel
     LivEscenas.pinta(datos)    lo que trae el tablero: la ficha de tu dia y las cuentas de las pestanas
     LivEscenas.vuelve()        volver con ella; dice si habia de donde volver
     LivEscenas.cual()          la escena que se ve

   Lo que pinta del correo lo ha escrito otra gente: entra siempre como texto
   (textContent), nunca como pagina. Igual el nombre de quien te escribe, al proponerlo
   como contacto. De sus imagenes solo se pintan las que vienen dentro del propio correo
   (ninguna se va a buscar a internet), y un adjunto solo se guarda o se abre con un clic. */
const LivEscenas = (() => {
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

const ESCENAS = ['ella', 'agenda', 'proyectos', 'reuniones', 'correo', 'contactos', 'conexiones', 'archivos', 'pc', 'charla'];
const TEMAS = ['agenda', 'proyectos', 'reuniones', 'correo', 'contactos', 'conexiones', 'archivos', 'pc'];      // los que LIV puede abrir sola
let manos = null, escena = 'ella';

/* ---------- cambiar de escena ---------- */
function pon(nombre){
  if(!ESCENAS.includes(nombre)) return false;
  const cambia = nombre !== escena;
  if(cambia) cierra_visor();
  escena = nombre;
  document.body.dataset.escena = nombre;
  for(const b of document.querySelectorAll('#temas [data-escena]'))
    b.setAttribute('aria-pressed', String(b.dataset.escena === nombre));
  if(!manos) return true;
  if(nombre === 'agenda'){ trae_mes(); if(cambia) manos.refresca(); }
  else if(nombre === 'correo'){ if(cambia || !buzon.vista) trae_correo({}); }
  else if(nombre === 'contactos'){ if(cambia || (!gente.vista && !gente.pidiendo)) trae_contactos(); }
  else if(nombre === 'proyectos'){ if(cambia || (!obras.vista && !obras.pidiendo)) trae_proyectos(); }
  else if(nombre === 'reuniones'){ if(cambia) LivReuniones.trae(); }
  else if(nombre === 'conexiones'){ if(cambia) LivConexiones.trae(); }
  else if(cambia && nombre !== 'ella') manos.refresca();
  return true;
}
// Con una imagen abierta en grande, volver es cerrarla.
const vuelve = () => cierra_visor() || (escena !== 'ella' && pon('ella'));
const cual = () => escena;

// Un paso de LIV. Si es de un tema con panel, se ensena, y se vuelve a pedir lo que ese
// panel pinta: acaba de cambiar (una cita nueva, un correo abierto).
function paso(ev){
  const tema = ev && ev.tema;
  // Una tarea apuntada o marcada mientras se mira un proyecto es de la agenda, pero lo que cambia
  // es la ficha que se ve: la ventana se queda en ella.
  if(ev && ev.tarea && escena === 'proyectos'){ trae_proyectos(); return; }
  if(!TEMAS.includes(tema)) return;
  // Si LIV toca un proyecto, se ensena ese: lo que se estuviera escribiendo en el formulario se deja.
  if(tema === 'proyectos'){ obras.nueva = false; obras.forma = false; }
  if(tema === 'conexiones') LivConexiones.mira(ev.ve);          // y de los programas, el que acaba de usar
  if(tema !== escena) pon(tema);
  else if(tema === 'agenda'){ trae_mes(); manos.refresca(); }
  else if(tema === 'proyectos') trae_proyectos();
  else if(tema === 'reuniones') LivReuniones.trae();
  else if(tema === 'conexiones') LivConexiones.trae();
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
const buzon = {vista:null, dice:'', cae:false, pedido:0, guardado:null, aviso:null};
// Las imagenes del correo que se ve: la direccion (blob:) de cada una, y las que no se dejan pintar.
const fotos = {llave:'', urls:{}, rotas:{}, cola:Promise.resolve()};
const visor = {i:-1};                             // cual se ve grande; -1, ninguna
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
  // Otro correo a la vista, o ninguno: lo que se pinto del anterior se suelta.
  const llave = abierto ? abierto.n + '|' + abierto.carpeta : '';
  if(llave !== fotos.llave){ suelta_fotos(); fotos.llave = llave; buzon.guardado = null; cierra_visor(); }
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
  const adjuntos = abierto.adjuntos || [], imagenes = abierto.imagenes || [];
  if(adjuntos.length){
    // Cada adjunto, con sus dos botones. Lo que puede ejecutar cosas (o viene vacio) no los lleva.
    const fila = crea('div', 'adjuntos');
    for(const a of adjuntos){
      const uno = crea('div', 'adjunto');
      uno.title = a.nombre + ' · ' + a.peso;
      uno.append(crea('span', 'que', a.nombre), crea('em', '', a.peso));
      if(a.guarda){
        const abre = boton('', 'Abrir'), guarda = boton('', 'Guardar');
        abre.title = 'Guardarlo en Documentos\\LIV\\Adjuntos y abrirlo con el programa de tu PC';
        guarda.title = 'Guardarlo en Documentos\\LIV\\Adjuntos';
        abre.onclick = () => toma_pieza({adjunto:a.i, abre:true}, a.nombre);
        guarda.onclick = () => toma_pieza({adjunto:a.i}, a.nombre);
        uno.append(abre, guarda);
      }else{
        const no = crea('span', 'no', 'no se abre desde aquí');
        no.title = 'LIV no guarda ni abre este archivo: viene vacío o es de los que pueden ejecutar cosas. Si te fías de quien lo manda, bájalo con tu programa de correo.';
        uno.append(no);
      }
      fila.append(uno);
    }
    if(adjuntos.filter(a => a.guarda).length > 1){
      const todos = boton('', 'Guardar todos');
      todos.title = 'Guardar todos los adjuntos en Documentos\\LIV\\Adjuntos';
      todos.onclick = guarda_todos;
      fila.append(todos);
    }
    partes.push(fila);
  }
  if(imagenes.length){
    // Las imagenes que el correo trae dentro (pegadas en el texto o adjuntas). Ninguna se pide a internet.
    const tira = crea('div', 'fotos');
    tira.setAttribute('aria-label', 'Imágenes del correo');
    imagenes.forEach((f, i) => {
      const marco = boton('foto', ''), img = crea('img');
      marco.title = f.nombre + ' · ' + f.peso + (f.ancho ? ' · ' + f.ancho + ' × ' + f.alto : '') + '. Clic: verla grande.';
      img.alt = f.nombre;
      img.draggable = false;
      marco.append(img);
      marco.onclick = () => abre_visor(i);
      tira.append(marco);
      pon_foto(img, marco, abierto, f.k);
    });
    if(abierto.mas_imagenes) tira.append(crea('span', 'no', 'y ' + abierto.mas_imagenes + ' más, entre los adjuntos'));
    partes.push(tira);
  }
  if(adjuntos.length || imagenes.length){
    // Donde queda lo que se guarda: se dice aqui, sin volver a pintar el correo.
    buzon.aviso = crea('div', 'guardado');
    pinta_guardado();
    partes.push(buzon.aviso);
  }else buzon.aviso = null;
  // El texto del correo: tal cual, como texto. Nada de lo que traiga se interpreta.
  partes.push(crea('p', 'carta-texto', abierto.texto || '(el correo no trae texto)'));
  if(abierto.cortado) partes.push(crea('p', 'callado', 'El correo es más largo: aquí está el principio.'));
  const lee = boton('lleno', 'Léemelo'), responde = boton('', 'Responder'), resume = boton('', 'Resúmelo');
  const cual_es = 'el correo n.º ' + abierto.n + ' de «' + abierto.carpeta + '»';
  lee.onclick = () => manos.di('Léeme ' + cual_es);
  resume.onclick = () => manos.di('Resúmeme ' + cual_es);
  responde.onclick = () => manos.escribe('Responde a ' + cual_es + ' diciendo que ');
  hacer.append(lee, resume, responde);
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

// Lo que se ha guardado o abierto, y donde. Se escribe en su sitio sin repintar el correo entero.
function pinta_guardado(){
  const en = buzon.aviso, g = buzon.guardado;
  if(!en) return;
  en.hidden = !g;
  en.classList.toggle('cae', !!(g && g.cae));
  if(!g){ en.replaceChildren(); return; }
  const partes = [crea('span', '', g.texto)];
  if(g.carpeta){
    const abre = boton('', 'Abrir carpeta');
    abre.title = g.carpeta;
    abre.onclick = async () => {
      try{ await manos.carpeta(); }
      catch(e){ di_guardado(en_llano(e, 'No he podido abrir la carpeta.'), true); }
    };
    partes.push(abre);
  }
  en.replaceChildren(...partes);
}
function di_guardado(texto, cae, carpeta){
  buzon.guardado = {texto, cae:!!cae, carpeta:carpeta || ''};
  pinta_guardado();
  if(visor.i >= 0) pinta_visor();
}
// Un clic en «Abrir» o en «Guardar»: el archivo va a Documentos\LIV\Adjuntos y, si se pide, se abre.
async function toma_pieza(pide, nombre){
  const abierto = buzon.vista && buzon.vista.abierto, llave = fotos.llave;
  if(!abierto) return;
  di_guardado((pide.abre ? 'Abriendo «' : 'Guardando «') + nombre + '»…');
  let hecho;
  try{ hecho = await manos.adjunto({n:abierto.n, carpeta:abierto.carpeta, ...pide}); }
  catch(e){ if(fotos.llave === llave) di_guardado(en_llano(e, 'No he podido guardarlo.'), true); return; }
  if(fotos.llave !== llave || !hecho) return;
  di_guardado((hecho.abierto ? 'Abierto' : hecho.estaba ? 'Ya estaba guardado' : 'Guardado') + ': «' + hecho.nombre + '», en ' + hecho.carpeta + '.',
              false, hecho.carpeta);
}
async function guarda_todos(){
  const abierto = buzon.vista && buzon.vista.abierto, llave = fotos.llave;
  if(!abierto) return;
  const los = (abierto.adjuntos || []).filter(a => a.guarda), mal = [];
  let bien = 0, donde = '';
  di_guardado('Guardando ' + los.length + ' archivos…');
  for(const a of los){
    try{ const hecho = await manos.adjunto({n:abierto.n, carpeta:abierto.carpeta, adjunto:a.i}); bien++; donde = hecho.carpeta; }
    catch(e){ mal.push(a.nombre); }
    if(fotos.llave !== llave) return;
  }
  di_guardado((bien ? 'Guardados ' + bien + (bien === 1 ? ' archivo' : ' archivos') + ' en ' + donde + '.' : '')
              + (mal.length ? (bien ? ' ' : '') + 'No he podido con: ' + mal.join(', ') + '.' : ''), !bien, donde);
}

// Las imagenes. Se piden de una en una y se guardan mientras se vea ese correo; al cambiar, se sueltan.
function suelta_fotos(){
  for(const k of Object.keys(fotos.urls)) manos.suelta(fotos.urls[k]);
  fotos.urls = {}; fotos.rotas = {};
}
function pon_foto(img, marco, cual, k){
  const llave = fotos.llave;
  const rota = () => {
    fotos.rotas[k] = true;
    marco.classList.toggle('rota', true);
    marco.title = 'Esta imagen no se puede mostrar.';
    if(visor.i >= 0) pinta_visor();
  };
  img.onerror = rota;
  if(fotos.rotas[k]){ rota(); return; }
  if(fotos.urls[k]){ img.src = fotos.urls[k]; return; }
  fotos.cola = fotos.cola.then(async () => {
    if(fotos.llave !== llave) return;                    // ya se ve otro correo
    if(!fotos.urls[k] && !fotos.rotas[k]){
      let url;
      try{ url = await manos.imagen({n:cual.n, carpeta:cual.carpeta, k}); }
      catch(e){ if(fotos.llave === llave) rota(); return; }
      if(fotos.llave !== llave){ manos.suelta(url); return; }
      fotos.urls[k] = url;
    }
    if(fotos.rotas[k]){ rota(); return; }
    img.src = fotos.urls[k];
    if(visor.i >= 0) pinta_visor();
  });
}
// La imagen en grande, encima de todo. Las flechas pasan a la de al lado.
const las_fotos = () => (buzon.vista && buzon.vista.abierto && buzon.vista.abierto.imagenes) || [];
function abre_visor(i){
  const lista = las_fotos();
  if(!lista.length) return;
  visor.i = ((i % lista.length) + lista.length) % lista.length;
  if(buzon.guardado && !buzon.guardado.cae){ buzon.guardado = null; pinta_guardado(); }
  pinta_visor();
}
function pinta_visor(){
  const lista = las_fotos(), f = lista[visor.i], caja = $('visor'), img = $('visorFoto');
  if(!f){ cierra_visor(); return; }
  caja.hidden = false;
  $('visorNombre').textContent = f.nombre + (lista.length > 1 ? ' · ' + (visor.i + 1) + ' de ' + lista.length : '');
  $('visorAntes').hidden = $('visorDespues').hidden = lista.length < 2;
  const url = fotos.urls[f.k], rota = !!fotos.rotas[f.k];
  caja.classList.toggle('rota', rota);
  img.hidden = rota || !url;
  img.alt = f.nombre;
  if(url && !rota && img.src !== url) img.src = url;
  $('visorDice').textContent = (buzon.guardado && buzon.guardado.texto) || (rota ? '' : url ? '' : 'Cargando la imagen…');
}
function cierra_visor(){
  const estaba = visor.i >= 0;
  visor.i = -1;
  $('visor').hidden = true;
  return estaba;
}
function del_visor(pide){
  const f = las_fotos()[visor.i];
  if(f) toma_pieza({foto:f.k, ...pide}, f.nombre);
}

/* ---------- los contactos ---------- */
// La gente con la que trabajas. La lista entera llega de este PC; buscar, elegir, guardar y borrar
// se hace aqui y no pasa por Claude. `elegido` es el n.o del contacto que ensena la ficha, o 0
// si la ficha esta en blanco para apuntar a alguien nuevo.
const gente = {vista:null, elegido:null, busca:'', dice:'', pintado:'', ultimo:null, borra:0, reloj:0, pedido:0, pidiendo:0, fija:0};
const CAMPOS = [['pNombre', 'nombre'], ['pCorreo', 'correo'], ['pTelefono', 'telefono'], ['pEmpresa', 'empresa'], ['pNota', 'nota']];
const sin_tildes = t => String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\s+/g, ' ').trim();
// Lo que no vale se dice junto al dato, en llano: sin el codigo que el puente le cuelga al final.
const en_llano = (e, si_no) => String((e && e.message) || si_no).replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const el_elegido = () => (gente.vista && gente.elegido && gente.vista.contactos.find(c => c.n === gente.elegido)) || null;
function toma_contactos(visto){
  if(!visto || !Array.isArray(visto.contactos)) return;
  gente.vista = visto;
  // Al que LIV acaba de mirar o de apuntar se le ensena elegido. Si se viene de un clic en una
  // persona (en la ficha de un proyecto), manda ese clic.
  if(gente.fija){ gente.elegido = gente.fija; gente.fija = 0; }
  else if(visto.ultimo && visto.ultimo !== gente.ultimo) gente.elegido = visto.ultimo;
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

/* ---------- los proyectos ---------- */
// Cada obra o encargo con lo suyo: lo pendiente, su bitacora, las citas que lo nombran, su gente y su
// carpeta. La lista y la ficha llegan de este PC; lo que se hace aqui con un clic se guarda en el y
// no pasa por Claude. La ficha que se ve es la que mando el servidor, y cada clic dice su proyecto
// por su numero. `nueva` es el formulario en blanco; `forma`, el formulario a la vista.
const obras = {vista:null, elegido:null, vez:null, busca:'', cerradas:false, dice:'', forma:false, nueva:false, pintado:'',
               borra:'', reloj:0, pedido:0, pidiendo:0, eligiendo:false, carpetas:null, carpetasDice:'', carpetasPedido:0,
               gentePintada:'', alavista:null};
const O_CAMPOS = [['oNombre', 'nombre'], ['oCliente', 'cliente'], ['oCodigo', 'codigo'], ['oEntrega', 'entrega'],
                  ['oEstado', 'estado'], ['oNota', 'nota']];
// Sin ningun proyecto apuntado, o al pulsar «Nuevo», la ficha es el formulario en blanco.
const en_blanco = () => obras.nueva || !(obras.vista && obras.vista.ficha);
const la_obra = () => en_blanco() ? null : obras.vista.ficha;
const falta = dias => dias === 0 ? 'hoy' : dias === 1 ? 'mañana' : dias === -1 ? 'ayer'
  : dias > 0 ? 'en ' + dias + ' días' : 'hace ' + (-dias) + ' días';
function toma_proyectos(visto){
  if(!visto || !Array.isArray(visto.proyectos)) return;
  const antes = obras.vista && obras.vista.ficha, f = visto.ficha || null;
  obras.vista = visto;
  obras.vez = visto.vez;
  // Otro proyecto a la vista: lo que se hacia con el anterior (editarlo, elegirle carpeta) se deja.
  if(!f || !antes || antes.n !== f.n){
    obras.borra = '';
    cierra_carpetas();
    if(!obras.nueva) obras.forma = false;
  }
  obras.elegido = f ? f.n : 0;
  pinta_proyectos();
}
async function trae_proyectos(){
  const pedido = ++obras.pedido;
  let visto;
  obras.pidiendo++;
  // `visto` es la ultima vez que la ventana supo que proyecto habia tocado LIV: si ha tocado otro, llega ese.
  try{ visto = await manos.escena({cual:'proyectos', n:obras.elegido || undefined, visto:obras.vez === null ? undefined : obras.vez}); }
  catch(e){ return; }                            // sin respuesta se queda lo que habia
  finally{ obras.pidiendo--; }
  if(pedido === obras.pedido) toma_proyectos(visto);
}
// Un clic que cambia un proyecto. Lo que no vale (un nombre repetido, una carpeta que no sirve) se dice
// en la ficha. Con `cierra`, al guardarse se vuelve del formulario a la ficha.
async function manda_proyecto(cuerpo, cierra){
  // Lo que se pidio antes de este clic ya no vale: llegaria contando como estaban las cosas antes de guardar.
  const pedido = ++obras.pedido;
  obras.dice = '';
  try{
    const visto = await manos.proyecto(cuerpo);
    obras.carpetasDice = '';
    if(cierra){ obras.nueva = false; obras.forma = false; obras.pintado = ''; }
    if(pedido === obras.pedido) toma_proyectos(visto);
    else trae_proyectos();                       // otra peticion se cruzo por medio: se pide como ha quedado todo
    manos.refresca();                            // la cuenta de la pestana y la tarjeta de tareas, al dia
    return true;
  }catch(e){
    obras.dice = en_llano(e, 'No he podido guardarlo.');
    pinta_obra();
    return false;
  }
}
function elige_obra(n){
  const ya = !obras.nueva && obras.vista && obras.vista.ficha && obras.vista.ficha.n === n;
  obras.nueva = false; obras.forma = false; obras.dice = ''; obras.borra = '';
  cierra_carpetas();
  obras.elegido = n;
  pinta_proyectos();                             // el elegido se marca ya; su ficha llega enseguida
  if(!ya) trae_proyectos();
}
// Lo que no se puede deshacer pide dos clics seguidos: no se pierde por un dedo que se va.
function dos_clics(llave, hacer){
  clearTimeout(obras.reloj);
  if(obras.borra !== llave){
    obras.borra = llave;
    obras.reloj = setTimeout(() => { obras.borra = ''; pinta_obra(); }, 4000);
    pinta_obra();
    return;
  }
  obras.borra = '';
  hacer();
}
// Hasta donde hay que mover una lista para que se vea entera la fila que va de `arriba` a `abajo`:
// lo justo, y nada si ya se ve. `rueda` es por donde va ahora y `cabe`, lo que se ve de una vez.
const hasta = (arriba, abajo, rueda, cabe) => arriba < rueda ? arriba : abajo > rueda + cabe ? abajo - cabe : rueda;
function pinta_proyectos(){
  const v = obras.vista, todos = (v && v.proyectos) || [];
  let suyo = null;
  const palabras = sin_tildes(obras.busca).split(' ').filter(Boolean);
  const cerrados = todos.filter(p => p.estado === 'cerrado').length;
  const elegido = obras.nueva ? 0 : obras.elegido;
  // Los cerrados se guardan aparte: salen si se piden, si se busca, o si es el que se esta viendo.
  const son = todos.filter(p => palabras.length
    ? palabras.every(x => sin_tildes([p.nombre, p.cliente, p.codigo, p.nota].join(' ')).includes(x))
    : obras.cerradas || p.estado !== 'cerrado' || p.n === elegido);
  $('obrasCuenta').textContent = palabras.length ? son.length + ' de ' + todos.length
    : todos.length ? String(todos.length - cerrados) : '';
  $('obras').replaceChildren(...(son.length ? son.map(p => {
    const li = crea('li', 'carta' + (p.n === elegido ? ' elegida' : '') + (p.atencion ? ' urge' : '') + (p.estado === 'activo' ? '' : ' quieta'));
    const datos = crea('div', 'de'), arriba = crea('div', 'obra-arriba');
    const de = [p.estado === 'activo' ? '' : p.estado_dice, p.cliente].filter(Boolean).join(' · ');
    li.tabIndex = 0;
    li.title = [p.nombre, p.codigo, p.cliente, p.estado_dice].filter(Boolean).join(' · ');
    // Arriba, el nombre y para cuando es; debajo, de quien es y, en su renglon, lo que tiene pendiente.
    arriba.append(crea('b', '', p.nombre));
    if(p.estado !== 'cerrado' && p.plazo){
      const cuando = crea('em', p.estado === 'activo' && typeof p.dias === 'number' && p.dias < 0 ? 'tarde' : '', p.plazo);
      cuando.title = 'Entrega: ' + p.plazo;
      arriba.append(cuando);
    }
    datos.append(arriba);
    if(de || !p.pendientes) datos.append(crea('span', 'que', de || 'sin nada pendiente'));
    if(p.pendientes){
      const pende = crea('span', 'que obra-pende', cuantas(p.pendientes, 'pendiente', 'pendientes'));
      if(p.vencidas) pende.append(' · ', crea('i', '', cuantas(p.vencidas, 'vencida', 'vencidas')));
      datos.append(pende);
    }
    li.append(crea('span', 'sigla', siglas(p.nombre)), datos);
    if(p.n === elegido) suyo = li;
    li.onclick = () => elige_obra(p.n);
    li.onkeydown = e => { if(e.key === 'Enter') elige_obra(p.n); };
    return li;
  }) : [vacio(!v ? 'Mirando los proyectos…'
              : palabras.length ? 'Ninguno encaja con «' + obras.busca.trim() + '».'
              : todos.length ? 'Todos están cerrados.'
              : 'Aún no hay ninguno. Apúntalo aquí al lado, o dímelo: «apunta el proyecto Hospital de Talca, de Constructora Andes».')]));
  // El elegido, a la vista: cuando cambia (un clic, o LIV toco otro) y la lista no lo ensena, se mueve lo
  // justo hasta el. Solo se mueve la lista, no la ventana; y si lo que cambia no es el elegido, no se toca.
  if(suyo && elegido !== obras.alavista){
    obras.alavista = elegido;
    const ul = $('obras');
    if(suyo.getBoundingClientRect && ul.scrollHeight > ul.clientHeight){
      const arriba = suyo.getBoundingClientRect().top - ul.getBoundingClientRect().top + ul.scrollTop;
      ul.scrollTop = hasta(arriba, arriba + suyo.offsetHeight, ul.scrollTop, ul.clientHeight);
    }
  }
  const ver = $('obrasCerradas');
  ver.hidden = !cerrados || !!palabras.length;
  ver.textContent = obras.cerradas ? 'Ocultar los cerrados' : cerrados === 1 ? 'Ver el cerrado' : 'Ver los ' + cerrados + ' cerrados';
  pinta_obra();
}
function pinta_obra(){
  const f = la_obra(), forma = obras.forma || !f;
  $('obraVista').hidden = forma;
  $('obraForma').hidden = !forma;
  if(forma) pinta_forma(f);
  else pinta_ficha(f);
  pinta_lado(f);
}
// Una tarea del proyecto: su casilla, lo que dice, el boton de borrarla y, debajo, para cuando es.
function fila_obra(t){
  const li = fila_tarea(t), quita = boton('quita', '×');
  quita.title = 'Borrar esta tarea';
  quita.setAttribute('aria-label', 'Borrar «' + t.texto + '»');
  quita.onclick = e => { e.stopPropagation(); manos.tarea({n:t.n, quita:true}); };
  li.append(quita);
  if(t.plazo && !t.hecha){
    const datos = crea('span', 'datos');
    datos.append(crea('em', '', typeof t.dias === 'number' && t.dias < -1 ? 'vencida ' + t.plazo : t.plazo));
    li.append(datos);
  }
  return li;
}
function pinta_ficha(f){
  const dias = typeof f.dias === 'number' ? f.dias : null, vivo = f.estado === 'activo';
  $('obraNombre').textContent = f.nombre;
  $('obraDe').textContent = [f.cliente, f.codigo].filter(Boolean).join(' · ') || 'Sin cliente apuntado.';
  $('obraQue').textContent = f.nota || '';
  $('obraQue').hidden = !f.nota;
  $('obraEstado').textContent = mayuscula(f.estado_dice || '');
  $('obraEstado').dataset.estado = f.estado;
  const entrega = $('obraEntrega');
  entrega.textContent = !f.entrega ? 'Sin fecha de entrega.'
    : f.estado === 'cerrado' ? 'Se entregaba el ' + f.entrega_larga + '.'
    : dias !== null && dias < 0 ? 'La entrega era el ' + f.entrega_larga + ' · ' + falta(dias)
    : 'Entrega el ' + f.entrega_larga + (dias === null ? '' : ' · ' + falta(dias));
  entrega.classList.toggle('tarde', vivo && dias !== null && dias < 0);
  entrega.classList.toggle('pronto', vivo && dias !== null && dias >= 0 && dias <= 7);
  $('obraDice').textContent = obras.dice;
  $('obraDice').hidden = !obras.dice;
  // Lo pendiente, lo mas urgente primero; debajo, tachado, lo ultimo que se hizo.
  const pendientes = f.tareas || [], hechas = f.hechas || [];
  $('obraTareasCuenta').textContent = [pendientes.length ? String(pendientes.length) : '',
                                       f.vencidas ? cuantas(f.vencidas, 'vencida', 'vencidas') : ''].filter(Boolean).join(' · ');
  $('obraTareas').replaceChildren(...(pendientes.length || hechas.length ? [...pendientes, ...hechas].map(fila_obra)
    : [vacio('Nada pendiente. Añádelo arriba, o dímelo: «apunta en ' + f.nombre + ' que hay que pedir el presupuesto».')]));
  // La bitacora, lo ultimo arriba. Lo que dice una nota entra como texto.
  const notas = f.bitacora || [];
  $('obraNotasCuenta').textContent = f.notas ? String(f.notas) : '';
  const filas = notas.map(a => {
    const llave = 'nota' + a.k, seguro = obras.borra === llave;
    const li = crea('li', 'apunte'), quita = boton('quita' + (seguro ? ' seguro' : ''), seguro ? '¿quitar?' : '×');
    quita.title = 'Quitar esta nota de la bitácora';
    quita.setAttribute('aria-label', 'Quitar la nota de ' + a.cuando);
    quita.onclick = () => dos_clics(llave, () => manda_proyecto({n:f.n, nota_quita:a.k}));
    li.append(crea('em', '', a.cuando), crea('span', 'que', a.texto), quita);
    return li;
  });
  if(f.notas > notas.length) filas.push(vacio('y ' + (f.notas - notas.length) + ' más antiguas, guardadas en este PC'));
  $('obraNotas').replaceChildren(...(filas.length ? filas
    : [vacio('Lo que pasa y lo que se decide, con su fecha. Escríbelo arriba, o dímelo: «apunta en la bitácora de ' + f.nombre + ' que el cliente aprobó el cambio».')]));
}
function pinta_forma(f){
  const firma = f ? JSON.stringify([f.n].concat(O_CAMPOS.map(([, campo]) => f[campo]))) : 'nueva';
  // Lo que estas escribiendo no se pisa: el formulario solo se rellena al abrirlo o si el proyecto cambia.
  if(firma !== obras.pintado){
    obras.pintado = firma;
    for(const [id, campo] of O_CAMPOS) $(id).value = f ? f[campo] || '' : campo === 'estado' ? 'activo' : '';
  }
  $('obraFormaTitulo').textContent = f ? 'Editar «' + f.nombre + '»' : 'Proyecto nuevo';
  $('oEstadoFila').hidden = !f;                  // uno nuevo nace en marcha
  $('obraGuarda').textContent = f ? 'Guardar' : 'Apuntar';
  $('obraCancela').hidden = !(obras.vista && obras.vista.ficha);      // sin ninguno apuntado no hay a donde volver
  $('obraBorra').hidden = !f;
  $('obraBorra').textContent = f && obras.borra === 'obra' ? '¿Seguro? Pulsa otra vez' : 'Borrar';
  $('obraFormaDice').textContent = obras.dice;
  $('obraFormaDice').hidden = !obras.dice;
}
function guarda_obra(e){
  e.preventDefault();
  const f = la_obra(), campos = {};
  for(const [id, campo] of O_CAMPOS) campos[campo] = String($(id).value || '').trim();
  if(!campos.nombre){ obras.dice = 'Hace falta el nombre del proyecto.'; pinta_obra(); $('oNombre').focus(); return; }
  if(f) manda_proyecto({n:f.n, cambia:campos}, true);
  else{ delete campos.estado; manda_proyecto({pon:campos}, true); }
}
// Anadir una tarea o una nota desde su casilla. Si falla, lo escrito se queda para corregirlo.
async function anade_obra(e, id, que){
  e.preventDefault();
  const f = la_obra(), campo = $(id), texto = String(campo.value || '').trim();
  if(!f || !texto) return;
  if(await manda_proyecto({n:f.n, [que]:texto}) && String(campo.value || '').trim() === texto) campo.value = '';
}
function pinta_lado(f){
  const v = obras.vista;
  // Las citas que lo nombran. Un clic la abre en tu programa de calendario, como en la agenda.
  const citas = (f && f.citas) || [];
  $('obraCitasCuenta').textContent = citas.length ? String(citas.length) : '';
  $('obraCitas').replaceChildren(...(citas.length ? citas.map(c => {
    const li = crea('li');
    li.tabIndex = 0;
    li.title = (c.dicho || c.titulo) + ' · clic: abrirla en tu programa de calendario';
    li.append(crea('em', '', c.cuando + (c.hora ? ' · ' + c.hora : '')), crea('span', 'que', c.titulo + (c.lugar ? ' · ' + c.lugar : '')));
    li.onclick = () => manos.cita(c.n);
    li.onkeydown = e => { if(e.key === 'Enter') manos.cita(c.n); };
    return li;
  }) : [vacio(f ? 'Ninguna cita próxima lo nombra. Si su título dice el proyecto, sale aquí: «apunta una reunión de ' + f.nombre + ' el jueves a las 10».'
                : 'Las citas que nombren el proyecto saldrán aquí.')]));
  // Su gente: contactos tuyos. Un clic lleva a su ficha; el aspa lo saca del proyecto, no de tus contactos.
  const suya = (f && f.gente) || [], todos = (v && Array.isArray(v.contactos) && v.contactos) || [];
  const dentro = suya.map(c => c.n), libres = todos.filter(c => !dentro.includes(c.n));
  $('obraGenteCuenta').textContent = suya.length ? String(suya.length) : '';
  $('obraGente').replaceChildren(...(suya.length ? suya.map(c => {
    const li = crea('li', 'carta'), datos = crea('div', 'de'), quita = boton('quita', '×');
    const ve = () => { gente.fija = c.n; elige(c.n); pon('contactos'); };
    li.tabIndex = 0;
    li.title = 'Ver a ' + c.nombre + ' en tus contactos';
    datos.append(crea('b', '', c.nombre), crea('span', 'que', [c.empresa, c.nota].filter(Boolean).join(' · ') || c.correo || c.telefono || 'sin más datos'));
    quita.title = 'Quitar a ' + c.nombre + ' de este proyecto. Sigue en tus contactos.';
    quita.setAttribute('aria-label', 'Quitar a ' + c.nombre + ' de este proyecto');
    quita.onclick = e => { e.stopPropagation(); manda_proyecto({n:f.n, gente_quita:c.n}); };
    li.append(crea('span', 'sigla', siglas(c.nombre)), datos, quita);
    li.onclick = ve;
    li.onkeydown = e => { if(e.key === 'Enter' && e.target === li) ve(); };
    return li;
  }) : [vacio(!f ? 'Quien trabaje en el proyecto saldrá aquí.'
              // El ejemplo se dice con alguien que si esta en tus contactos: asi la frase sirve tal cual.
              : libres.length ? 'Nadie todavía. Añade aquí abajo a quien trabaja en él, o dímelo: «pon a ' + libres[0].nombre + ' en ' + f.nombre + '».'
              : 'Nadie todavía. Se añade desde tus contactos, y aún no hay ninguno apuntado.')]));
  const mas = $('obraGenteMas');
  const firma = JSON.stringify([f ? f.n : 0, todos.length, libres.map(c => [c.n, c.nombre, c.empresa])]);
  mas.hidden = !f;
  mas.disabled = !libres.length;
  // La lista solo se rehace si ha cambiado: no se cierra mientras la tienes desplegada.
  if(firma !== obras.gentePintada){
    obras.gentePintada = firma;
    const primera = crea('option', '', !todos.length ? 'Aún no hay nadie en tus contactos'
      : libres.length ? 'Añadir a alguien de tus contactos…' : 'Ya está toda tu gente');
    primera.value = '';
    mas.replaceChildren(primera, ...libres.map(c => {
      const o = crea('option', '', c.nombre + (c.empresa ? ' · ' + c.empresa : ''));
      o.value = String(c.n);
      return o;
    }));
    mas.value = '';
  }
  // Su carpeta: lo ultimo que se ha tocado en ella. Un clic abre el archivo con el programa de este PC.
  const vale = !!(f && f.carpeta && f.carpeta_vale), eligiendo = obras.eligiendo && !!f;
  $('obraCarpetaDonde').textContent = f && f.carpeta ? String(f.carpeta).split(/[\\/]/).filter(Boolean).pop() || f.carpeta : '';
  $('obraCarpetaDonde').title = (f && f.carpeta) || '';
  const cae = !!obras.carpetasDice || !!(f && f.carpeta && !f.carpeta_vale && !eligiendo);
  const aviso = obras.carpetasDice || (!f ? 'Cuando lo apuntes, podrás darle su carpeta.'
    : eligiendo ? ''
    : !f.carpeta ? 'Sin carpeta todavía. Dale la suya y aquí verás lo último que se ha tocado en ella.'
    : !f.carpeta_vale ? f.carpeta_dice || 'Esa carpeta ya no está donde estaba.' : '');
  $('obraCarpetaDice').textContent = aviso;
  $('obraCarpetaDice').hidden = !aviso;
  $('obraCarpetaDice').classList.toggle('cae', cae);
  const archivos = (vale && f.archivos) || [];
  const filas = archivos.map(a => {
    const li = crea('li', 'carta'), datos = crea('div', 'de'), cuando = crea('em', '', llego({momento:a.cuando}));
    const abre = () => abre_obra(a.rel);
    li.tabIndex = 0;
    li.title = a.rel + ' · ' + a.kb + ' KB · ' + a.fecha + ' · clic: abrirlo';
    datos.append(crea('b', '', a.nombre), crea('span', 'que', a.donde || 'en la carpeta del proyecto'));
    cuando.title = a.fecha;
    li.append(datos, cuando);
    li.onclick = abre;
    li.onkeydown = e => { if(e.key === 'Enter') abre(); };
    return li;
  });
  if(vale && !archivos.length) filas.push(vacio('La carpeta está vacía.'));
  if(vale && archivos.length && f.archivos_todos === false) filas.push(vacio('Es una carpeta grande: puede haber otros más recientes que no he llegado a mirar.'));
  $('obraArchivos').replaceChildren(...filas);
  $('obraArchivos').hidden = eligiendo || !vale;
  $('obraCarpetaHacer').hidden = eligiendo || !f;
  $('obraCarpetaAbre').hidden = !vale;
  $('obraCarpetaElige').textContent = f && f.carpeta ? 'Cambiar' : 'Elegir carpeta';
  $('obraCarpetaQuita').hidden = !(f && f.carpeta);
  $('obraElige').hidden = !eligiendo;
  if(eligiendo) pinta_carpetas();
}
// Elegir la carpeta de un proyecto: se anda por las de tu carpeta de usuario. Lo que se ve lo manda
// este PC, que no deja salir de ella ni entrar donde viven las claves.
function pinta_carpetas(){
  const c = obras.carpetas;
  $('obraMigas').replaceChildren(...(c ? c.migas.flatMap((m, i) => {
    const b = boton('miga', m.nombre);
    b.disabled = i === c.migas.length - 1;       // donde ya se esta
    b.onclick = () => mira_carpetas(m.ruta);
    return i ? [crea('span', '', '›'), b] : [b];
  }) : [crea('span', '', obras.carpetasDice ? '' : 'Mirando tus carpetas…')]));
  $('obraAtajos').replaceChildren(...((c && c.atajos) || []).map(a => {
    const b = boton('atajo', a.nombre);
    b.title = a.ruta;
    b.onclick = () => mira_carpetas(a.ruta);
    return b;
  }));
  const hijas = (c && c.carpetas) || [];
  const filas = hijas.map(h => {
    const li = crea('li', 'carpeta');
    li.tabIndex = 0;
    li.title = 'Entrar en ' + h.nombre;
    li.append(crea('span', 'que', h.nombre));
    li.onclick = () => mira_carpetas(h.ruta);
    li.onkeydown = e => { if(e.key === 'Enter') mira_carpetas(h.ruta); };
    return li;
  });
  if(c && !hijas.length) filas.push(vacio('No tiene más carpetas dentro.'));
  if(c && c.mas) filas.push(vacio('y ' + c.mas + ' más, que no caben aquí'));
  $('obraCarpetas').replaceChildren(...filas);
  // Tu carpeta de usuario entera no es la de un proyecto: hay que entrar en alguna.
  $('obraEligeUsa').disabled = !c || !c.sube;
  $('obraEligeUsa').textContent = c && c.sube ? 'Usar «' + c.nombre + '»' : 'Usar esta carpeta';
}
async function mira_carpetas(ruta){
  const pedido = ++obras.carpetasPedido;
  let visto;
  try{ visto = await manos.carpetas(ruta || ''); }
  catch(e){
    if(pedido !== obras.carpetasPedido) return;
    // Si la carpeta que tenia ya no se puede mirar, se empieza por la tuya.
    if(ruta && !obras.carpetas){ mira_carpetas(''); return; }
    obras.carpetasDice = en_llano(e, 'No he podido mirar esa carpeta.');
    pinta_lado(la_obra());
    return;
  }
  if(pedido !== obras.carpetasPedido || !visto || !Array.isArray(visto.carpetas)) return;
  obras.carpetas = visto;
  obras.carpetasDice = '';
  pinta_lado(la_obra());
}
function abre_carpetas(){
  const f = la_obra();
  if(!f) return;
  obras.eligiendo = true; obras.carpetas = null; obras.carpetasDice = '';
  pinta_lado(f);
  // Se empieza donde esta la carpeta de ahora; si no tiene, o ya no vale, en tu carpeta de usuario.
  mira_carpetas(f.carpeta && f.carpeta_vale ? f.carpeta : '');
}
function cierra_carpetas(){
  obras.eligiendo = false; obras.carpetas = null; obras.carpetasDice = '';
  obras.carpetasPedido++;                        // lo que estuviera de camino ya no se pinta
}
// Abrir la carpeta del proyecto (sin `rel`) o uno de sus archivos. Lo hace este PC; si no puede, se dice al lado.
async function abre_obra(rel){
  const f = la_obra();
  if(!f) return;
  try{ await manos.proyectoAbre(f.n, rel); obras.carpetasDice = ''; }
  catch(e){ obras.carpetasDice = en_llano(e, 'No he podido abrirlo.'); }
  pinta_lado(la_obra());
}

/* ---------- lo que trae el tablero: las cuentas de las pestanas ---------- */
function cuenta(id, n){
  $(id).textContent = n ? String(n) : '';
  $(id).hidden = !n;
}
let tareas_vistas = '';                         // lo ultimo que se supo de las tareas, para notar un cambio
function pinta(d){
  if(!d) return;
  const ahora = Date.now()/1000, hoy = iso(new Date());
  const citas = Array.isArray(d.agenda) ? d.agenda : [];
  const t = d.tareas && Array.isArray(d.tareas.pendientes) ? d.tareas : {pendientes:[], total:0, vencidas:0, hoy:0};
  // Si las tareas han cambiado (un clic en su tarjeta, o LIV apunto una), el calendario se vuelve a pedir.
  const firma = JSON.stringify(d.tareas || null);
  if(firma !== tareas_vistas){
    const primera = !tareas_vistas;
    tareas_vistas = firma;
    if(!primera && manos){
      if(escena === 'agenda') trae_mes();
      else if(escena === 'proyectos') trae_proyectos();      // la ficha lleva las tareas del proyecto
    }
  }
  // La pestana cuenta lo de hoy: sus citas y lo que vence (o ya vencio).
  cuenta('cAgenda', citas.filter(c => c.dia === hoy || c.cuando <= ahora).length + (t.vencidas || 0) + (t.hoy || 0));
  cuenta('cCorreo', d.correo && d.correo.sin_leer > 0 ? d.correo.sin_leer : 0);
  // La de proyectos, los que piden que se les mire: algo vencido, o la entrega encima.
  cuenta('cProyectos', d.proyectos && d.proyectos.atencion > 0 ? d.proyectos.atencion : 0);
  LivReuniones.pinta(d);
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
  // Con una imagen en grande, las flechas pasan a la de al lado.
  if(visor.i >= 0 && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')){ abre_visor(visor.i + (e.key === 'ArrowLeft' ? -1 : 1)); return; }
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
  $('visorCierra').onclick = cierra_visor;
  $('visorAntes').onclick = () => abre_visor(visor.i - 1);
  $('visorDespues').onclick = () => abre_visor(visor.i + 1);
  $('visorGuarda').onclick = () => del_visor({});
  $('visorAbre').onclick = () => del_visor({abre:true});
  $('visor').onclick = e => { if(e.target === $('visor') || e.target === $('visorLienzo')) cierra_visor(); };
  $('visorFoto').onerror = () => { const f = las_fotos()[visor.i]; if(f){ fotos.rotas[f.k] = true; pinta_visor(); } };
  $('genteBusca').oninput = () => { gente.busca = String($('genteBusca').value || ''); pinta_contactos(); };
  $('personaNueva').onclick = () => { elige(0); $('pNombre').focus(); };
  $('persona').onsubmit = guarda_persona;
  $('personaBorra').onclick = borra_persona;
  $('personaEscribe').onclick = () => { const c = el_elegido(); if(c) manos.escribe('Escribe un correo a ' + c.nombre + ' diciendo que '); };
  $('personaCorreos').onclick = () => { const c = el_elegido(); if(c) manos.di('Enséñame los últimos correos de ' + c.nombre); };
  $('personaCita').onclick = () => { const c = el_elegido(); if(c) manos.escribe('Apunta una reunión con ' + c.nombre + ' el '); };
  $('obrasBusca').oninput = () => { obras.busca = String($('obrasBusca').value || ''); pinta_proyectos(); };
  $('obraNueva').onclick = () => {
    obras.nueva = true; obras.forma = true; obras.pintado = ''; obras.dice = ''; obras.borra = '';
    cierra_carpetas();
    pinta_proyectos();
    $('oNombre').focus();
  };
  $('obrasCerradas').onclick = () => { obras.cerradas = !obras.cerradas; pinta_proyectos(); };
  $('obraForma').onsubmit = guarda_obra;
  $('obraCancela').onclick = () => { obras.nueva = false; obras.forma = false; obras.dice = ''; obras.borra = ''; pinta_proyectos(); };
  $('obraBorra').onclick = () => { const f = la_obra(); if(f) dos_clics('obra', () => manda_proyecto({n:f.n, quita:true}, true)); };
  $('obraEdita').onclick = () => {
    if(!la_obra()) return;
    obras.forma = true; obras.pintado = ''; obras.dice = ''; obras.borra = '';
    pinta_obra();
    $('oNombre').focus();
  };
  $('obraCuenta').onclick = () => { const f = la_obra(); if(f) manos.di('¿Cómo va el proyecto «' + f.nombre + '»?'); };
  $('obraCorreos').onclick = () => { const f = la_obra(); if(f) manos.di('Busca en mi correo lo último sobre «' + f.nombre + '»'); };
  $('obraCita').onclick = () => { const f = la_obra(); if(f) manos.escribe('Apunta una reunión de ' + f.nombre + ' el '); };
  $('obraTareaNueva').onsubmit = e => anade_obra(e, 'obraTareaTexto', 'tarea');
  $('obraNotaNueva').onsubmit = e => anade_obra(e, 'obraNotaTexto', 'nota');
  $('obraGenteMas').onchange = () => {
    const f = la_obra(), n = Number($('obraGenteMas').value);
    $('obraGenteMas').value = '';
    if(f && n) manda_proyecto({n:f.n, gente_pon:n});
  };
  $('obraCarpetaAbre').onclick = () => abre_obra();
  $('obraCarpetaElige').onclick = abre_carpetas;
  $('obraCarpetaQuita').onclick = () => { const f = la_obra(); if(f) manda_proyecto({n:f.n, carpeta:''}); };
  $('obraEligeUsa').onclick = () => {
    const f = la_obra(), c = obras.carpetas;
    if(!f || !c || !c.sube) return;
    cierra_carpetas();
    manda_proyecto({n:f.n, carpeta:c.ruta});
  };
  $('obraEligeCierra').onclick = () => { cierra_carpetas(); pinta_lado(la_obra()); };
  $('escribir').onclick = () => escribir();
  $('callar').onclick = () => manos.calla();
  // Los ajustes se cierran al elegir uno, y al tocar fuera.
  const ajustes = $('ajustes');
  for(const b of ajustes.querySelectorAll('button')) b.addEventListener('click', () => { ajustes.open = false; });
  document.addEventListener('click', e => { if(ajustes.open && !ajustes.contains(e.target)) ajustes.open = false; });
  document.addEventListener('keydown', tecla);
  LivReuniones.arranca({...m, cual});
  LivConexiones.arranca({...m, cual});
  este_mes();
  pinta_mes();
  pinta_correo();
  pinta_contactos();
  pinta_proyectos();
}

return Object.freeze({arranca, pon, paso, pinta, vuelve, cual, escribir,
                      _:{siglas, llego, mes, buzon, fila_tarea, gente, fotos, visor, obras, hasta}});
})();
