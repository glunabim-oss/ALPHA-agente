'use strict';
/* El panel de las conexiones: los programas de la persona (Monday, Revit, GELA...), como se
   conecta cada uno, que puede hacer LIV en el, y lo que ha hecho.

   No habla con el servidor: el puente le presta las manos. Escenas.js lo llama cuando toca.
     LivConexiones.arranca(manos)   una vez, al abrir
     LivConexiones.trae()           pedir como esta todo
     LivConexiones.mira(ve)         LIV acaba de usar un programa («Monday · create_item»): se ensena ese

   Las llaves que se escriben aqui van a este PC y no vuelven: ni se guardan en la ventana ni el
   servidor las devuelve. Lo que dice un programa entra siempre como texto (textContent). */
const LivConexiones = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => {
  const e = document.createElement(tag);
  if(clase) e.className = clase;
  if(texto !== undefined) e.textContent = texto;
  return e;
};
const boton = (clase, texto) => { const b = crea('button', clase, texto); b.type = 'button'; return b; };
const en_llano = (e, si_no) => String((e && e.message) || si_no).replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const RONDA = 1500;                              // cada cuanto se mira como va una conexion en marcha

const GRUPOS = [['puesta', 'Conectados'], ['falta', 'Para conectar'], ['liv', 'Ya lo hace LIV'], ['luego', 'Más adelante']];
const ROTULO = {puesta:'Conectado', yendo:'En ello…', fallo:'No conecta', falta:'Sin conectar', lista:'Listo para conectar',
                liv:'Ya lo hace LIV', luego:'Más adelante'};
// Con el conector puesto pero el programa cerrado no se dice «Conectado» a secas.
const rotulo = p => p.cerrado ? 'Ábrelo para usarlo' : ROTULO[p.estado] || '';
const EN_GOOGLE = [
  'Abre la consola de Google con el botón de abajo y entra con tu cuenta.',
  'Crea el cliente: elige el tipo «Desktop app» y marca que es para un agente de IA («Use this client for an AI-powered agent»).',
  'Copia el «Client ID» y el «Client secret» y pégalos aquí. Valen para Gmail y para Calendar.',
  'Se abrirá Google en tu navegador: elige tu cuenta y acepta todas las casillas.'];
const PERMISO = ['Pulsa «Conectar»: se abre Google en tu navegador.', 'Elige tu cuenta y acepta todas las casillas.'];
// Por programa: que hacer segun lo que falte (`pasos`), y que hace LIV en el.
const GUIA = {
  monday:{pasos:{token:[
      'En Monday, pulsa tu foto, arriba a la derecha, y entra en «Developers».',
      'En «API token», pulsa «Show» y copia la llave.',
      'Pégala aquí. Se guarda en este PC y no vuelve a verse.']},
    pagina:'Abrir Monday', mira:'Tableros, tareas, avances y documentos.', pide:'Crear, cambiar o borrar cualquier cosa.',
    nunca:'Órdenes libres a su API.'},
  gmail:{pasos:{cliente:EN_GOOGLE, permiso:PERMISO}, pagina:'Abrir la consola de Google',
    mira:'Buscar y leer tu correo de Gmail.', pide:'Dejar un borrador preparado.', nunca:'Enviar, responder o reenviar: el borrador lo mandas tú.'},
  calendar:{pasos:{cliente:EN_GOOGLE, permiso:PERMISO}, pagina:'Abrir la consola de Google',
    mira:'Tus citas, tus calendarios y tus huecos.', pide:'Crear, mover o borrar una cita, con su enlace de Meet. Antes te digo a quién avisará Google.'},
  revit:{pasos:{conector:[
      'Descarga «RevitMCP-Setup» con el botón de abajo. Vale para Revit 2019 a 2027.',
      'Cierra Revit, instálalo y vuelve a abrir Revit con un modelo.',
      'Vuelve aquí y pulsa «Ya lo he instalado».'], '':['Abre Revit con un modelo y pulsa «Conectar».']},
    pagina:'Descargar el conector', mira:'Elementos, familias, parámetros y vistas del modelo abierto.',
    pide:'Cualquier cambio del modelo, guardarlo y sincronizar con el central.',
    scripts:'Dejar que proponga scripts de C# en Revit'},
  autocad:{pasos:{conector:[
      'Descarga «DwgMcp.Setup», el que acaba en «win-x64.exe», con el botón de abajo.',
      'Cierra AutoCAD, instálalo para tu versión (2022 a 2027) y vuelve a abrirlo con un dibujo.',
      'Vuelve aquí y pulsa «Ya lo he instalado».'], '':['Abre AutoCAD con un dibujo y pulsa «Conectar».']},
    pagina:'Descargar el conector', mira:'Capas, bloques, textos y objetos del dibujo abierto.',
    pide:'Crear, mover o borrar objetos, y guardar.', scripts:'Dejar que proponga AutoLISP y código en AutoCAD'},
  blender:{pasos:{instalar:[
      'Pulsa «Instalar conector»: lo bajo (unos 35 MB) y pongo su complemento en Blender.',
      'Abre Blender. En Edit › Preferences › Add-ons, activa «MCP for Blender».',
      'Vuelve aquí y pulsa «Conectar».'],
      '':['Abre Blender y comprueba en Edit › Preferences › Add-ons que «MCP for Blender» está activo.', 'Pulsa «Conectar».']},
    sin_complemento:[
      'No he encontrado dónde poner el complemento. Abre Blender una vez, para que cree sus carpetas, y ciérralo.',
      'Pulsa «Poner el complemento».',
      'Abre Blender y, en Edit › Preferences › Add-ons, activa «MCP for Blender».'],
    pagina:'Descargar Blender', mira:'La escena abierta, con una vista de cómo queda.',
    pide:'Modelar. En Blender todo cambio es un script: enciéndelo aquí abajo para poder usarlo.',
    nunca:'Generadores y servicios de pago de fuera.', scripts:'Dejar que proponga scripts de Python en Blender'},
  gela:{pasos:{
      carpeta:['Elige la carpeta donde tienes GELA: la que lleva dentro «gela-mc».'],
      nodo:['Descarga Node.js (20 o más nuevo) con el botón de abajo e instálalo.', 'Cierra LIV y vuelve a abrirla.'],
      puente:['Guarda el archivo «puente-liv.cjs» dentro de la carpeta de GELA.', 'Pulsa «Ya está».'],
      '':['Pulsa «Conectar».']},
    pagina:'Descargar Node.js', mira:'Abrir tus proyectos y calcular tramos, codos, tes, secciones y proyectos enteros, con tu motor.',
    pide:'Guardar la memoria o las tablas en Documentos\\LIV\\GELA.', nunca:'Suponer un dato que falta: te lo pide.'},
};

const v = {vista:null, elegida:'', dice:'', pedido:0, ronda:0, borra:false, reloj:0, mandando:false,
           eligiendo:false, carpetas:null, carpetasDice:'', carpetasPedido:0, foto:0, url:''};
let manos = null;

/* ---------- pedir y mandar ---------- */
const filas = () => (v.vista && v.vista.programas) || [];
const la = () => filas().find(p => p.id === v.elegida) || null;
const grupo = p => p.estado === 'puesta' || p.estado === 'liv' || p.estado === 'luego' ? p.estado : 'falta';
function toma(d){
  if(!d || !Array.isArray(d.programas)) return;
  v.vista = d;
  if(!la()){
    const p = filas().find(x => x.estado === 'fallo') || filas().find(x => grupo(x) === 'falta') || filas()[0];
    v.elegida = p ? p.id : '';
  }
  pinta();
  clearTimeout(v.ronda);
  v.ronda = 0;
  if(filas().some(p => p.estado === 'yendo')) v.ronda = setTimeout(() => {
    v.ronda = 0;
    if(manos.cual() === 'conexiones') trae();
  }, RONDA);
}
async function trae(){
  const pedido = ++v.pedido;
  let d;
  try{ d = await manos.escena({cual:'conexiones'}); }
  catch(e){ return; }                            // sin respuesta se queda lo que habia
  if(pedido === v.pedido) toma(d);
}
async function manda(cuerpo){
  if(v.mandando) return null;
  const pedido = ++v.pedido, de = v.elegida;
  v.mandando = true; v.dice = ''; v.borra = false;
  pinta_ficha();
  let r = null;
  try{
    r = await manos.conexion({programa:de, ...cuerpo});
    if(v.elegida === de) v.dice = r.nota || '';
  }catch(e){ if(v.elegida === de) v.dice = en_llano(e, 'No se ha podido.'); }
  v.mandando = false;
  if(r && pedido === v.pedido) toma(r.panel); else trae();
  pinta_ficha();
  return r;
}
function elige(id){
  if(v.elegida === id) return;
  v.elegida = id; v.dice = ''; v.borra = false;
  cierra_carpetas();
  $('xTokenQue').value = $('xClienteQue').value = $('xSecretoQue').value = '';      // una llave a medias no pasa a otro
  $('xCliente').dataset.abierto = '';
  pinta();
}
function mira(ve){
  const nombre = String(ve || '').split(' · ')[0], p = filas().find(x => x.nombre === nombre);
  if(p) elige(p.id);
}

/* ---------- la lista ---------- */
function fila(p){
  const li = crea('li', 'carta cx-fila' + (p.id === v.elegida ? ' elegida' : ''));
  li.tabIndex = 0;
  const luz = crea('i', 'cx-luz cx-' + (p.cerrado ? 'cerrado' : p.estado)), de = crea('span', 'cx-de');
  luz.title = rotulo(p);
  de.append(crea('b', '', p.nombre), crea('span', 'que', p.cerrado || p.estado === 'fallo' || p.estado === 'yendo' ? rotulo(p) : p.para));
  li.append(luz, de);
  li.setAttribute('aria-label', p.nombre + ': ' + rotulo(p));
  li.onclick = () => elige(p.id);
  li.onkeydown = e => { if(e.key === 'Enter') elige(p.id); };
  return li;
}
function pinta_lista(){
  const puestas = filas().filter(p => p.estado === 'puesta').length;
  $('xCuenta').textContent = v.vista ? puestas + ' de ' + v.vista.se_conectan : '';
  $('xLista').replaceChildren(...GRUPOS.flatMap(([cual, titulo]) => {
    const suyos = filas().filter(p => grupo(p) === cual);
    if(!suyos.length) return [];
    const ul = crea('ul');
    ul.append(...suyos.map(fila));
    return [crea('h5', 'cx-grupo', titulo), ul];
  }));
}

/* ---------- la ficha ---------- */
function pinta_ficha(){
  const p = la();
  $('xFicha').hidden = !p;
  if(!p) return;
  const g = GUIA[p.id] || {}, sigue = p.estado !== 'puesta' && p.estado !== 'yendo' && !!GUIA[p.id];
  $('xNombre').textContent = p.nombre;
  $('xEstado').textContent = rotulo(p);
  $('xEstado').className = 'cx-estado cx-' + (p.cerrado ? 'cerrado' : p.estado);
  $('xPara').textContent = p.para.charAt(0).toUpperCase() + p.para.slice(1) + '.';
  $('xComo').textContent = p.dice || '';
  $('xComo').className = 'callado' + (p.estado === 'fallo' ? ' cae' : '');
  const contesta = p.estado === 'puesta' && p.contesta;
  $('xContesta').textContent = [p.aviso, contesta && 'Al probarlo ha dicho: ' + p.contesta].filter(Boolean).join(' ');
  $('xContesta').hidden = !$('xContesta').textContent;
  $('xDice').textContent = v.dice;
  $('xDice').hidden = !v.dice;
  // Los pasos: los de lo que falta. Con un fallo y nada que falte, los de abrirlo otra vez.
  // Y si el complemento no ha entrado en Blender, como ponerlo, aunque el conector ya este.
  const pasos = p.complemento === false && p.estado !== 'yendo' && p.falta !== 'instalar' ? g.sin_complemento : (sigue && g.pasos && g.pasos[p.falta || '']) || [];
  $('xPasos').replaceChildren(...pasos.map(t => crea('li', '', t)));
  $('xPasos').hidden = !pasos.length;
  const otra = $('xCliente').dataset.abierto === 'si', google = p.id === 'gmail' || p.id === 'calendar';
  $('xToken').hidden = !(p.id === 'monday' && sigue && (p.falta === 'token' || p.estado === 'fallo'));
  $('xCliente').hidden = !(google && sigue && (p.falta === 'cliente' || otra));
  for(const id of ['xTokenVa', 'xClienteVa']) $(id).disabled = v.mandando;
  $('xHacer').replaceChildren(...botones(p, g, google, otra));
  $('xScripts').hidden = p.scripts === null || p.scripts === undefined;
  $('xScriptsSi').checked = p.scripts === true;
  $('xScriptsQue').textContent = g.scripts || '';
  const puede = [['Sin preguntarte', g.mira], ['Con tu clic', g.pide], ['Nunca', g.nunca]].filter(x => x[1]);
  $('xPuede').replaceChildren(...puede.flatMap(([t, d]) => [crea('dt', '', t), crea('dd', '', d)]));
  $('xPuede').hidden = !puede.length;
  $('xPie').textContent = [p.version && 'Versión ' + p.version, p.revisada && 'Revisado: ' + p.revisada, p.carpeta].filter(Boolean).join(' · ');
  pinta_carpetas();
  pinta_vista(p);
}
function enlace(p, texto){
  const a = crea('a', 'cx-abre', texto);
  a.href = p.pagina; a.target = '_blank'; a.rel = 'noopener noreferrer';
  return a;
}
function botones(p, g, google, otra){
  const salen = [], pon = (clase, texto, hacer) => {
    const b = boton(clase, texto);
    b.disabled = v.mandando;
    b.onclick = hacer;
    salen.push(b);
  };
  if(!GUIA[p.id] || p.estado === 'yendo') return salen;
  const fuera = /^https:\/\//.test(p.pagina || '');
  if(p.complemento === false && p.falta !== 'instalar') pon('lleno', 'Poner el complemento', () => manda({hace:'instala'}));
  if(p.estado === 'puesta'){
    pon('', 'Comprobar', () => manda({hace:'conecta'}));
    if(p.id === 'gela') pon('', 'Cambiar carpeta…', abre_carpetas);
    pon(v.borra ? 'cx-seguro' : '', v.borra ? 'Pulsa otra vez' : 'Desconectar', () => dos_clics(() => manda({hace:'desconecta'})));
    return salen;
  }
  if(p.falta === 'instalar') pon('lleno', 'Instalar conector', () => manda({hace:'instala'}));
  else if(p.falta === 'carpeta'){ if(!v.eligiendo) pon('lleno', 'Elegir carpeta…', abre_carpetas); }
  else if(!p.falta || p.falta === 'permiso'){ if(!otra && $('xToken').hidden) pon('lleno', 'Conectar', () => manda({hace:'conecta'})); }
  if(fuera && ['token', 'cliente', 'conector', 'nodo'].includes(p.falta)) salen.push(enlace(p, g.pagina));
  if(p.falta === 'conector') pon('', 'Ya lo he instalado', trae);
  if(p.falta === 'puente' || p.falta === 'nodo') pon('', 'Ya está', trae);
  if(p.id === 'gela' && (p.falta === 'puente' || p.falta === 'nodo' || !p.falta) && !v.eligiendo) pon('', 'Cambiar carpeta…', abre_carpetas);
  if(google && p.falta !== 'cliente') pon('', otra ? 'Dejarlo como estaba' : 'Cambiar el cliente de Google', () => {
    $('xCliente').dataset.abierto = otra ? '' : 'si';
    pinta_ficha();
  });
  return salen;
}
// Desconectar borra la llave: pide dos clics seguidos.
function dos_clics(hacer){
  clearTimeout(v.reloj);
  if(!v.borra){
    v.borra = true;
    v.reloj = setTimeout(() => { v.borra = false; pinta_ficha(); }, 4000);
    pinta_ficha();
    return;
  }
  hacer();
}
// La ultima imagen que ha devuelto el programa: una vista de Revit, la escena de Blender.
async function pinta_vista(p){
  const w = v.vista && v.vista.vista, suya = w && w.programa === p.nombre;
  $('xVista').hidden = !suya || v.foto !== w.n;
  if(!suya || v.foto === w.n) return;
  v.foto = w.n;
  let url;
  try{ url = await manos.programaImagen(w.n); }
  catch(e){ return; }
  if(v.foto !== w.n){ manos.suelta(url); return; }
  if(v.url) manos.suelta(v.url);
  v.url = url;
  $('xVistaImg').src = url;
  $('xVistaDe').textContent = 'Lo último que me ha enseñado ' + w.programa + '.';
  $('xVista').hidden = !(la() && la().nombre === w.programa);
}

/* ---------- elegir la carpeta de GELA ---------- */
async function mira_carpetas(ruta){
  const pedido = ++v.carpetasPedido;
  try{
    const d = await manos.carpetas(ruta || '');
    if(pedido !== v.carpetasPedido || !d || !Array.isArray(d.carpetas)) return;
    v.carpetas = d; v.carpetasDice = '';
  }catch(e){
    if(pedido !== v.carpetasPedido) return;
    v.carpetasDice = en_llano(e, 'No he podido mirar esa carpeta.');
  }
  pinta_carpetas();
}
function abre_carpetas(){ v.eligiendo = true; v.carpetas = null; v.carpetasDice = ''; pinta_ficha(); mira_carpetas(''); }
function cierra_carpetas(){ v.eligiendo = false; v.carpetas = null; v.carpetasDice = ''; v.carpetasPedido++; }
function pinta_carpetas(){
  $('xElige').hidden = !v.eligiendo;
  if(!v.eligiendo) return;
  const c = v.carpetas;
  $('xMigas').replaceChildren(...(c ? c.migas.flatMap((m, i) => {
    const b = boton('miga', m.nombre);
    b.disabled = i === c.migas.length - 1;
    b.onclick = () => mira_carpetas(m.ruta);
    return i ? [crea('span', '', '›'), b] : [b];
  }) : [crea('span', '', v.carpetasDice ? '' : 'Mirando tus carpetas…')]));
  $('xAtajos').replaceChildren(...((c && c.atajos) || []).map(a => {
    const b = boton('atajo', a.nombre);
    b.onclick = () => mira_carpetas(a.ruta);
    return b;
  }));
  const hijas = (c && c.carpetas) || [], lis = hijas.map(h => {
    const li = crea('li', 'carpeta');
    li.tabIndex = 0;
    li.append(crea('span', 'que', h.nombre));
    li.onclick = () => mira_carpetas(h.ruta);
    li.onkeydown = e => { if(e.key === 'Enter') mira_carpetas(h.ruta); };
    return li;
  });
  if(c && !hijas.length) lis.push(crea('li', 'vacio', 'No tiene más carpetas dentro.'));
  $('xCarpetas').replaceChildren(...lis);
  $('xCarpetasDice').textContent = v.carpetasDice;
  $('xCarpetasDice').hidden = !v.carpetasDice;
  $('xUsa').disabled = !c || v.mandando;
}

/* ---------- lo que ha hecho ---------- */
const MES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
function cuando(texto){
  const [dia, hora] = String(texto || '').split(' '), [a, m, d] = (dia || '').split('-').map(Number);
  if(!d || !hora) return '';
  const hoy = new Date(), es_hoy = hoy.getFullYear() === a && hoy.getMonth() + 1 === m && hoy.getDate() === d;
  return (es_hoy ? '' : d + ' ' + MES[m - 1] + ', ') + hora.slice(0, 5);
}
const COMO = {lee:'solo miró', cambia:'con tu permiso', script:'script, con tu permiso', liv:''};
function pinta_actos(){
  const actos = (v.vista && v.vista.actos) || [];
  $('xActos').replaceChildren(...(actos.length ? actos.map(a => {
    const li = crea('li', 'cx-acto' + (a.bien ? '' : ' cx-mal')), de = crea('span', 'cx-de');
    de.append(crea('span', 'cx-que', a.programa + ' · ' + a.accion));
    const mas = [a.bien ? a.accion === 'gela.run_calculation' ? 'calculó' : COMO[a.como] || '' : 'falló' + (a.dice ? ': ' + a.dice : ''), a.proyecto].filter(Boolean).join(' · ');
    if(mas) de.append(crea('span', 'cx-mas', mas));
    li.append(de, crea('em', '', cuando(a.cuando)));
    return li;
  }) : [crea('li', 'vacio', 'Todavía nada. Aquí queda apuntado cada paso que dé en tus programas.')]));
}
function pinta(){ pinta_lista(); pinta_ficha(); pinta_actos(); }

function arranca(m){
  manos = m;
  $('xToken').onsubmit = async e => {
    e.preventDefault();
    const token = $('xTokenQue').value.trim();
    if(token && await manda({hace:'llave', token})) $('xTokenQue').value = '';
  };
  $('xCliente').onsubmit = async e => {
    e.preventDefault();
    const cliente = $('xClienteQue').value.trim(), secreto = $('xSecretoQue').value.trim();
    if(cliente && secreto && await manda({hace:'cliente', cliente, secreto})){
      $('xClienteQue').value = $('xSecretoQue').value = '';
      $('xCliente').dataset.abierto = '';
      pinta_ficha();
    }
  };
  $('xScriptsSi').onchange = () => manda({hace:'scripts', si:$('xScriptsSi').checked});
  $('xUsa').onclick = async () => {
    const ruta = v.carpetas && v.carpetas.ruta;
    if(ruta && await manda({hace:'carpeta', carpeta:ruta})){ cierra_carpetas(); pinta_ficha(); }
  };
  $('xEligeCierra').onclick = () => { cierra_carpetas(); pinta_ficha(); };
}
return Object.freeze({arranca, trae, mira, _:{v, GUIA}});
})();
