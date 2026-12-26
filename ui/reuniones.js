'use strict';
/* El panel de las reuniones: grabar una (o traer su audio), la lista, y la ficha de la elegida con
   su acta, lo que se dijo y lo que se puede hacer con ella.

   No habla con el servidor: el puente le presta las manos. Escenas.js lo llama cuando toca.
     LivReuniones.arranca(manos)   una vez, al abrir
     LivReuniones.trae()           pedir la lista y la ficha
     LivReuniones.pinta(datos)     lo que trae el tablero: la cuenta de su pestana
     LivReuniones.graba(estado)    como va la grabacion (null, si no se graba)
     LivReuniones.dice(texto)      algo que decir junto a los botones de grabar

   Lo que se dijo en una reunion, y el acta que sale de ahi, son palabras de otra gente: entran
   siempre como texto (textContent), nunca como pagina. */
const LivReuniones = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => {
  const e = document.createElement(tag);
  if(clase) e.className = clase;
  if(texto !== undefined) e.textContent = texto;
  return e;
};
const boton = (clase, texto) => { const b = crea('button', clase, texto); b.type = 'button'; return b; };
const cuantas = (n, una, varias) => n + ' ' + (n === 1 ? una : varias);
const sin_tildes = t => String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\s+/g, ' ').trim();
const en_llano = (e, si_no) => String((e && e.message) || si_no).replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const reloj = s => {
  const h = Math.floor(s/3600), m = Math.floor(s/60)%60, dos = n => String(n).padStart(2, '0');
  return (h ? h + ':' + dos(m) : m) + ':' + dos(s%60);
};
const RONDA = 2500;                              // cada cuanto se mira como va lo que se esta trabajando
const TRABAJA = ['cola', 'transcribiendo', 'redactando', 'subiendo'];
const FRASES = 400;                              // frases de lo dicho que se pintan de una vez

const v = {vista:null, elegida:null, vez:null, busca:'', dice:'', forma:false, borra:'', reloj:0, pedido:0, pidiendo:0,
           ronda:0, modo:'acta', dicho:null, dicho_de:0, dicho_busca:'', dicho_pide:0, graba:null, sube:null, avisa:'',
           proyectos:'', mandando:false};
let manos = null;

/* ---------- pedir y mandar ---------- */
const la = () => (v.vista && v.vista.ficha) || null;
function toma(d){
  if(!d || !Array.isArray(d.reuniones)) return;
  const antes = la(), f = d.ficha || null;
  v.vista = d;
  v.vez = d.vez;
  if(!f || !antes || antes.id !== f.id){         // otra reunion a la vista: lo que se hacia con la anterior se deja
    v.borra = ''; v.forma = false; v.modo = 'acta'; v.dicho = null; v.dicho_busca = '';
    $('jDichoBusca').value = '';
  }else if(antes.estado !== f.estado) v.dicho = null;
  v.elegida = f ? f.id : null;
  pinta_todo();
  // Mientras se trabaja en alguna, se mira como va; al acabar, se deja de mirar.
  clearTimeout(v.ronda);
  v.ronda = 0;
  if(d.reuniones.some(r => TRABAJA.includes(r.estado)) || (d.grabando && !v.graba)) v.ronda = setTimeout(() => {
    v.ronda = 0;
    if(manos.cual() === 'reuniones') trae();
  }, RONDA);
}
async function trae(){
  const pedido = ++v.pedido;
  let d;
  v.pidiendo++;
  try{ d = await manos.escena({cual:'reuniones', n:v.elegida || undefined, visto:v.vez === null ? undefined : v.vez}); }
  catch(e){ return; }                            // sin respuesta se queda lo que habia
  finally{ v.pidiendo--; }
  if(pedido === v.pedido) toma(d);
}
async function manda(cuerpo){
  const pedido = ++v.pedido;                     // lo pedido antes de este clic ya no vale
  v.dice = ''; v.borra = ''; v.mandando = true;
  try{
    const d = await manos.reunion(cuerpo);
    if(pedido === v.pedido) toma(d); else trae();
    manos.refresca();
    return d;
  }catch(e){
    v.dice = en_llano(e, 'No se ha podido.');
    pinta_ficha();
    return null;
  }finally{ v.mandando = false; }
}
function elige(n){
  const ya = la() && la().id === n;
  v.elegida = n; v.dice = '';
  pinta_lista();
  if(!ya) trae();
}
// Lo que no se puede deshacer pide dos clics seguidos.
function dos_clics(llave, hacer){
  clearTimeout(v.reloj);
  if(v.borra !== llave){
    v.borra = llave;
    v.reloj = setTimeout(() => { v.borra = ''; pinta_todo(); }, 4000);
    pinta_todo();
    return;
  }
  v.borra = '';
  hacer();
}

/* ---------- grabar, o traer un audio ---------- */
function dice(texto){ v.avisa = texto || ''; pinta_graba(); }
async function empieza(){
  dice('');
  const o = {titulo:String($('jTitulo').value || '').trim(), proyecto:Number($('jProyecto').value) || 0, pc:!!$('jPc').checked};
  $('jEmpieza').disabled = true;
  try{
    const d = await manos.graba(o);
    $('jTitulo').value = ''; $('jProyecto').value = '0'; $('jPc').checked = false;      // eran de esta, no de la siguiente
    if(d) toma(d);
  }catch(e){ dice(en_llano(e, 'No he podido empezar a grabar.')); }
  $('jEmpieza').disabled = false;
}
async function sube(archivo){
  if(!archivo || v.sube) return;
  v.sube = {nombre:archivo.name || 'audio', va:0};
  dice('');
  try{
    const d = await manos.traeAudio(archivo, Number($('jProyecto').value) || 0, va => { if(v.sube){ v.sube.va = va; pinta_graba(); } });
    v.sube = null;
    if(d) toma(d);
  }catch(e){ v.sube = null; dice(en_llano(e, 'No he podido traer ese audio.')); trae(); }
  pinta_graba();
}
function graba(estado){
  const habia = !!v.graba;
  v.graba = estado || null;
  pinta_graba();
  if(habia && !estado && manos && manos.cual() === 'reuniones') trae();
}
function pinta_graba(){
  const g = v.graba;
  $('jGraba').hidden = !!g;
  $('jViva').hidden = !g;
  $('jGrabaDice').textContent = v.avisa;
  $('jGrabaDice').hidden = !v.avisa;
  if(g){
    $('jReloj').textContent = reloj(g.segundos);
    $('jVivaTitulo').textContent = g.titulo;
    $('jNivel').style.setProperty('--w', Math.round(100*(g.nivel || 0)) + '%');
    // Unos trozos en espera son normales; muchos, que este PC no contesta. No se pierden.
    $('jVivaDice').textContent = g.cerrando ? 'Guardando lo último…'
      : g.espera > 3 ? 'LIV tarda en guardar; lo grabado espera aquí y se manda solo.'
      : (g.pc ? 'Grabo el micrófono y el sonido del PC. ' : 'Grabo con el micrófono de este PC. ') + 'Mientras tanto no escucho órdenes ni hablo.';
    $('jTermina').disabled = $('jDescarta').disabled = !!g.cerrando;
    $('jDescarta').textContent = v.borra === 'graba' ? '¿Tirar lo grabado?' : 'Descartar';
    return;
  }
  const s = v.sube;
  $('jTrae').disabled = $('jEmpieza').disabled = !!s;
  $('jTrae').textContent = s ? 'Trayendo «' + s.nombre + '» · ' + Math.round(100*s.va) + ' %' : 'Traer audio…';
}
// Los proyectos para elegir, y con que se pasa a texto. Se vuelven a pintar solo si cambian: si no, se
// cerraria la lista que se esta mirando.
function pinta_elecciones(){
  const d = v.vista;
  if(!d) return;
  const firma = JSON.stringify([d.proyectos, d.motores, d.ficha && d.ficha.n_proyecto, d.ficha && d.ficha.proyecto]);
  if(firma === v.proyectos) return;
  v.proyectos = firma;
  const opcion = (valor, texto) => { const o = crea('option', '', texto); o.value = String(valor); return o; };
  const suyos = (d.proyectos || []).map(p => opcion(p.id, p.nombre));
  const antes = $('jProyecto').value;
  $('jProyecto').replaceChildren(opcion(0, 'Sin proyecto'), ...suyos);
  $('jProyecto').value = (d.proyectos || []).some(p => String(p.id) === antes) ? antes : '0';
  const f = d.ficha;
  // Uno cerrado no sale entre los que se ofrecen, pero si la reunion es de el, tiene que verse.
  const falta = f && f.n_proyecto && !(d.proyectos || []).some(p => p.id === f.n_proyecto) ? [opcion(f.n_proyecto, f.proyecto)] : [];
  $('jFProyecto').replaceChildren(opcion(0, 'Sin proyecto'), ...(d.proyectos || []).map(p => opcion(p.id, p.nombre)), ...falta);
  const m = d.motores, pc = opcion('pc', 'Este PC'), nube = opcion('elevenlabs', 'ElevenLabs');
  pc.disabled = !m.pc.listo; nube.disabled = !m.elevenlabs.listo;
  $('jMotor').replaceChildren(...(m.elegido ? [] : [opcion('', 'Elige con qué…')]), pc, nube);
  $('jMotor').value = m.elegido || '';
  $('jMotorFila').hidden = !m.pc.listo && !m.elevenlabs.listo;
  $('jMotorDice').textContent =
    m.elegido === 'pc' ? 'Gratis; el audio no sale del PC.' + (m.pc.donde === 'cpu' ? ' Sin gráfica, despacio.' : '')
    : m.elegido === 'elevenlabs' ? 'Distingue quién habla. El audio sale de tu PC y gasta de tus créditos de ElevenLabs.'
    : m.elevenlabs.listo ? 'El oído de este PC no está instalado (ACTIVAR_AUDIO.cmd). Con ElevenLabs el audio sale de tu PC y gasta créditos.'
    : 'Para pasarla a texto hace falta el oído de este PC: se instala con ACTIVAR_AUDIO.cmd. Grabar, puedes ya.';
}

/* ---------- la lista ---------- */
const como_va = r => r.estado === 'transcribiendo' && r.avance && r.avance.parte !== null && r.avance.parte !== undefined
  ? r.dicho + ' · ' + Math.round(100*r.avance.parte) + ' %' : r.dicho;
function pinta_lista(){
  const d = v.vista, todas = (d && d.reuniones) || [], palabras = sin_tildes(v.busca).split(' ').filter(Boolean);
  const son = todas.filter(r => palabras.every(p => sin_tildes([r.titulo, r.proyecto, r.cuando].join(' ')).includes(p)));
  $('jCuenta').textContent = palabras.length ? son.length + ' de ' + todas.length : todas.length ? String(todas.length) : '';
  $('jBusca').hidden = todas.length < 6 && !palabras.length;
  $('jLista').replaceChildren(...(son.length ? son.map(r => {
    const li = crea('li', 'carta' + (r.id === v.elegida ? ' elegida' : '') + (r.fallo ? ' urge' : ''));
    const datos = crea('div', 'de');
    li.tabIndex = 0;
    li.title = [r.titulo, r.proyecto, r.cuando].filter(Boolean).join(' · ');
    datos.append(crea('b', '', r.titulo), crea('span', 'que', [r.cuando, r.dura, r.proyecto].filter(Boolean).join(' · ')));
    // Con acta es lo normal y no se dice; lo demas, si.
    if(r.estado !== 'lista') datos.append(crea('span', 'que junta-va', como_va(r)));
    li.append(datos);
    li.onclick = () => elige(r.id);
    li.onkeydown = e => { if(e.key === 'Enter') elige(r.id); };
    return li;
  }) : [crea('li', 'vacio', !d ? 'Mirando las reuniones…' : palabras.length ? 'Ninguna encaja con «' + v.busca.trim() + '».'
             : 'Aún no hay ninguna. Graba la primera aquí arriba, o trae el audio de una que ya tuviste.')]));
}

/* ---------- la ficha ---------- */
const parte = (titulo, cuenta) => { const h = crea('h5', '', titulo + ' '); h.append(crea('i', '', cuenta || '')); return h; };
const lista_de = (cosas, clase) => { const ul = crea('ul', clase || ''); ul.append(...cosas); return ul; };
function pinta_acta(a){
  const uno = [], otro = [];
  if(a.resumen) uno.push(parte('Resumen'), crea('p', 'junta-resumen', a.resumen));
  if(a.asistentes.length) uno.push(parte('Asistentes'), crea('p', 'junta-resumen', a.asistentes.join(', ')));
  if(a.temas.length) uno.push(parte('Temas', String(a.temas.length)), lista_de(a.temas.map(t => {
    const li = crea('li', 'junta-punto');
    li.append(crea('b', '', t.tema), crea('span', '', t.dicho));
    return li;
  })));
  otro.push(parte('Acuerdos', a.acuerdos.length ? String(a.acuerdos.length) : ''),
    lista_de(a.acuerdos.length ? a.acuerdos.map(x => crea('li', 'junta-punto', x)) : [crea('li', 'vacio', 'No quedó nada acordado.')]));
  otro.push(parte('Pendientes', a.pendientes.length ? String(a.pendientes.length) : ''),
    lista_de(a.pendientes.length ? a.pendientes.map((p, i) => {
      const li = crea('li', 'junta-pende' + (p.tarea ? ' hecha' : '')), datos = crea('div', 'de');
      datos.append(crea('span', '', p.que));
      if(p.quien || p.dia) datos.append(crea('em', '', [p.quien, p.dia].filter(Boolean).join(' · ')));
      const b = boton('mas', p.tarea ? 'en tus tareas' : 'a tareas');
      b.disabled = p.tarea;
      if(!p.tarea) b.setAttribute('aria-label', 'Apuntar como tarea: ' + p.que);
      b.onclick = () => manda({tareas:la().id, cuales:[i]});
      li.append(datos, b);
      return li;
    }) : [crea('li', 'vacio', 'Nadie quedó en hacer nada.')]));
  if(a.dudas.length) otro.push(parte('Por confirmar'), lista_de(a.dudas.map(x => crea('li', 'junta-punto duda', x))));
  $('jActaUno').replaceChildren(...uno);
  $('jActaOtro').replaceChildren(...otro);
}
// Lo dicho, frase a frase con su minuto. Se pide solo al abrirlo.
async function pinta_dicho(f){
  if(v.dicho === null || v.dicho_de !== f.id){
    if(v.dicho_pide === f.id) return;
    v.dicho_pide = f.id;
    $('jDichoLineas').replaceChildren(crea('li', 'vacio', 'Trayendo lo que se dijo…'));
    try{ const d = await manos.reunion({texto:f.id}); v.dicho = String(d.texto || ''); v.dicho_de = f.id; }
    catch(e){ v.dicho = ''; v.dicho_de = f.id; }
    v.dicho_pide = 0;
    if(!la() || la().id !== f.id || v.modo !== 'dicho') return;
  }
  const palabras = sin_tildes(v.dicho_busca).split(' ').filter(Boolean);
  const lineas = v.dicho.split('\n').filter(Boolean), son = lineas.filter(l => palabras.every(p => sin_tildes(l).includes(p)));
  const filas = son.slice(0, FRASES).map(l => {
    const m = /^\[(\d\d):(\d\d):(\d\d)\]\s*(.*)$/.exec(l), li = crea('li', '');
    li.append(crea('em', '', m ? reloj(+m[1]*3600 + +m[2]*60 + +m[3]) : ''), crea('span', '', m ? m[4] : l));
    return li;
  });
  if(son.length > FRASES) filas.push(crea('li', 'vacio', 'y ' + (son.length - FRASES) + ' frases más: busca unas palabras para encontrar las que quieras.'));
  $('jDichoCuenta').textContent = palabras.length ? son.length + ' de ' + lineas.length : cuantas(lineas.length, 'frase', 'frases');
  $('jDichoLineas').replaceChildren(...(filas.length ? filas : [crea('li', 'vacio', lineas.length ? 'No se dijo nada con eso.' : 'No hay nada escrito.')]));
}
function pinta_ficha(){
  const f = la(), d = v.vista;
  $('jNada').hidden = !!f;
  $('jVista').hidden = !f;
  if(!f) return;
  const trabaja = TRABAJA.includes(f.estado), graba_ = f.estado === 'grabando';
  $('jForma').hidden = !v.forma;
  $('jCabeza').hidden = v.forma;
  $('jNombre').textContent = f.titulo;
  $('jDe').textContent = [f.largo, f.dura, f.proyecto].filter(Boolean).join(' · ');
  $('jEstado').textContent = f.dicho.charAt(0).toUpperCase() + f.dicho.slice(1);
  $('jEstado').dataset.estado = f.estado === 'lista' ? 'activo' : f.fallo ? 'pausa' : 'cerrado';
  // Lo que ha pasado con ella, si algo no ha ido bien; y lo que acaba de fallar aqui.
  const mal = v.dice || f.aviso || (f.cortada && f.estado !== 'lista' ? 'La grabación se cortó antes de terminarla. Hasta ahí, está guardada.' : '');
  $('jDice').textContent = mal;
  $('jDice').hidden = !mal;
  $('jVa').hidden = !trabaja;
  if(trabaja){
    const a = f.avance, sabe = a && a.parte !== null && a.parte !== undefined;
    $('jVaDice').textContent = f.estado === 'transcribiendo'
        ? 'Pasándola a texto con ' + (d.motores.elegido === 'elevenlabs' ? 'ElevenLabs' : 'el oído de este PC')
          + (sabe ? ' · ' + reloj(a.va) + ' de ' + reloj(a.de) : '') + '. Puedes seguir con otra cosa: te aviso al acabar.'
      : f.estado === 'redactando' ? 'Escribiendo el acta. Te aviso en cuanto esté.'
      : f.estado === 'subiendo' ? 'Trayendo el audio…' : 'Esperando su turno.';
    $('jVaBarra').hidden = !sabe;
    $('jVaBarra').style.setProperty('--w', sabe ? (100*a.parte).toFixed(1) + '%' : '0%');
    $('jPara').hidden = f.estado !== 'transcribiendo' && f.estado !== 'cola';
  }
  const dicho = v.modo === 'dicho' && f.texto;
  $('jModos').hidden = !f.texto;
  $('jVerActa').setAttribute('aria-pressed', String(!dicho));
  $('jVerDicho').setAttribute('aria-pressed', String(!!dicho));
  $('jActa').hidden = dicho || !f.acta;
  $('jDicho').hidden = !dicho;
  if(f.acta) pinta_acta(f.acta);
  if(dicho) pinta_dicho(f);
  // Lo que falta para tener el acta, en grande si no la hay.
  const sin = !f.acta && !trabaja && !dicho;
  $('jSin').hidden = !sin;
  if(sin) $('jSin').textContent = graba_ ? 'Se está grabando. Al terminar la paso a texto, y aquí sale el acta.'
    : f.texto ? (d.claude ? 'Ya está pasada a texto. Falta el acta.' : 'Ya está pasada a texto. Para el acta hace falta la clave de Claude: Ajustes, «Clave de Claude».')
    : !f.audio.hay ? 'El audio de esta reunión ya no está.'
    : d.motores.elegido ? 'Aún no está pasada a texto.' : 'Está grabada. Cuando haya con qué pasarla a texto, te levanto el acta.';
  // Los botones: el que toca ahora, lleno.
  const quedan = f.acta ? f.acta.pendientes.filter(p => !p.tarea).length : 0;
  const b = [];
  const pon = (texto, hace, lleno, titulo) => { const x = boton(lleno ? 'lleno' : '', texto); x.onclick = hace; if(titulo) x.title = titulo; b.push(x); };
  if(!trabaja && !graba_){
    if(!f.texto && f.audio.hay && d.motores.elegido) pon('Pasar a texto y levantar el acta', () => manda({transcribe:f.id}), true);
    if(f.texto && !f.acta && d.claude) pon('Levantar el acta', () => manda({redacta:f.id}), true);
    if(f.acta){
      if(quedan) pon(quedan === 1 ? 'El pendiente, a tareas' : 'Los ' + quedan + ' pendientes, a tareas', () => manda({tareas:f.id}), true,
                     'Se apuntan en tus tareas' + (f.proyecto ? ', en ' + f.proyecto : ''));
      pon('Guardar en Word', () => manda({word:f.id}), !quedan, 'En Documentos, LIV');
      if(d.correo) pon('Preparar correo', () => manos.actaCorreo(f.id, f.titulo).catch(e => { v.dice = en_llano(e, 'No se ha podido.'); pinta_ficha(); }), false, 'Deja el Word puesto para adjuntar; tú dices a quién');
      if(f.n_proyecto && !f.bitacora) pon('A la bitácora', () => manda({bitacora:f.id}), false, 'Los acuerdos, en la bitácora de ' + f.proyecto);
      pon('Que me lo cuente LIV', () => manos.di('¿Qué quedamos en la reunión n.º ' + f.id + '?'));
    }
  }
  $('jHacer').replaceChildren(...b);
  const m = [];
  const mas = (texto, hace) => { const x = boton('mas', texto); x.onclick = hace; m.push(x); };
  if(!graba_){
    mas('Cambiar título o proyecto', () => { v.forma = true; $('jFTitulo').value = f.titulo; $('jFProyecto').value = String(f.n_proyecto || 0); pinta_ficha(); $('jFTitulo').focus(); });
    if(f.audio.hay) mas('Oír el audio', () => manda({oye:f.id}));
    if(!trabaja && f.acta && d.claude) mas(v.borra === 'acta' ? '¿Rehacer el acta? Se pierde esta' : 'Rehacer el acta', () => dos_clics('acta', () => manda({redacta:f.id})));
    if(!trabaja && f.texto && f.audio.hay && d.motores.elegido) mas(v.borra === 'texto' ? '¿Volver a pasarla a texto?' : 'Volver a pasar a texto', () => dos_clics('texto', () => manda({transcribe:f.id})));
    if(!trabaja && f.texto && f.audio.hay && !f.audio.fuera) mas(v.borra === 'audio' ? '¿Borrar el audio?' : 'Borrar el audio' + (f.audio.pesa ? ' · ' + f.audio.pesa : ''), () => dos_clics('audio', () => manda({quita_audio:f.id})));
    mas(v.borra === 'todo' ? '¿Borrar la reunión entera?' : 'Borrar la reunión', () => dos_clics('todo', () => manda({quita:f.id})));
  }
  $('jMas').replaceChildren(...m);
  $('jPie').textContent = $('jPie').title = [f.motor && f.texto ? 'Pasada a texto con ' + f.motor : '', f.word ? 'Word: ' + f.word : '', f.bitacora ? 'apuntada en la bitácora' : '',
    f.gasto.creditos ? cuantas(f.gasto.creditos, 'crédito', 'créditos') + ' de ElevenLabs' : '',
    f.gasto.usd ? 'el acta ha costado ' + (f.gasto.usd < .01 ? 'menos de 0,01' : f.gasto.usd.toFixed(2).replace('.', ',')) + ' $' : ''].filter(Boolean).join(' · ');
}
function pinta_todo(){ pinta_elecciones(); pinta_graba(); pinta_lista(); pinta_ficha(); }

/* ---------- lo que trae el tablero, y arrancar ---------- */
function pinta(d){
  const r = d && d.reuniones, c = $('cReuniones');
  const texto = !r ? '' : r.grabando ? '●' : r.en_ello ? '…' : '';
  c.textContent = texto;
  c.hidden = !texto;
}
function arranca(m){
  if(manos) return;
  manos = m;
  $('jEmpieza').onclick = empieza;
  $('jTrae').onclick = () => $('jArchivo').click();
  $('jArchivo').onchange = () => { const a = ($('jArchivo').files || [])[0]; sube(a); $('jArchivo').value = ''; };
  $('jTermina').onclick = () => manos.grabaTermina();
  $('jDescarta').onclick = () => dos_clics('graba', async () => { try{ await manos.grabaDescarta(); }catch(e){ dice(en_llano(e, 'No se ha podido.')); } trae(); });
  $('jMotor').onchange = () => { if($('jMotor').value) manda({motor:$('jMotor').value, elige:v.elegida || undefined}); };
  $('jBuscaTexto').oninput = () => { v.busca = String($('jBuscaTexto').value || ''); pinta_lista(); };
  $('jDichoBusca').oninput = () => { v.dicho_busca = String($('jDichoBusca').value || ''); const f = la(); if(f) pinta_dicho(f); };
  $('jVerActa').onclick = () => { v.modo = 'acta'; pinta_ficha(); };
  $('jVerDicho').onclick = () => { v.modo = 'dicho'; pinta_ficha(); };
  $('jPara').onclick = () => { const f = la(); if(f) manda({para:f.id}); };
  $('jForma').onsubmit = async e => {
    e.preventDefault();
    const f = la();
    if(!f) return;
    const cuerpo = {cambia:f.id, titulo:$('jFTitulo').value}, p = Number($('jFProyecto').value) || 0;
    if(p !== (f.n_proyecto || 0)) cuerpo.proyecto = p;
    if(await manda(cuerpo)){ v.forma = false; pinta_ficha(); }
  };
  $('jFCancela').onclick = () => { v.forma = false; v.dice = ''; pinta_ficha(); };
  pinta_todo();
}

return Object.freeze({arranca, trae, pinta, graba, dice, _:{v, reloj, toma}});
})();
