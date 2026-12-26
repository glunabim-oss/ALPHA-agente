'use strict';
/* El puente entre la pantalla y el agente.

   La cara (cara.js) solo dibuja y el oído (oido.js) solo escucha. Aquí se
   juntan con el servidor: se manda lo que dices, se va leyendo lo que pasa
   línea a línea, y se enseña y se dice según llega.

   Tres reglas:
   · Lo que LIV hace se ve, y lo que sale de tu PC se marca.
   · Un fallo se dice con su motivo. Quedarse muda es peor que fallar.
   · Lo que no se deshace no se hace sin que tú pulses. */
const $=id=>document.getElementById(id);
const llave=location.hash.slice(1)||sessionStorage.getItem('liv-llave')||'';
sessionStorage.setItem('liv-llave',llave);
history.replaceState(null,'','/');

const PULSO=1500, SILENCIOS=6;
let estado=null, viva=false, ocupada=false, cerrada=false, etapa='reposo';
// La conversación fluida abierta: cómo va lo de cortarla. Al colgar se apunta en la caja negra.
let marcha=null;
let parrafo=null, callada=false;
let pista=Promise.resolve(), sonando=null, salida=null, avisoReloj=null;

// ───── Hablar con el servidor ─────────────────────
// `audio` dice que el cuerpo son bytes tal cual: `true` es lo dicho al micrófono; un texto, la clase de lo que va
// (un archivo para adjuntar, la imagen de la firma). `mas`, cabeceras de más.
async function pide(ruta,cuerpo={},audio=false,mas={}){
  let r;
  try{
    r=await fetch('/api/'+ruta,{method:'POST',
      headers:{'X-Liv':llave,'Content-Type':audio===true?'audio/wav':audio||'application/json',...mas},
      body:audio?cuerpo:JSON.stringify(cuerpo)});
  }catch(e){throw Error('LIV no contesta. Si la cerraste, vuelve a abrir INICIAR_LIV.cmd.')}
  if(!r.ok){
    let d={};
    try{d=await r.json()}catch(e){}
    const mal=Error((d.error||'No se ha podido.')+(d.codigo?' ['+d.codigo+']':''));
    mal.codigo=d.codigo||'';
    throw mal;
  }
  return r;
}
const dame=async(ruta,cuerpo)=>(await pide(ruta,cuerpo)).json();

// Un turno llega a líneas: cada una es algo que acaba de pasar.
async function fluye(ruta,cuerpo,audio){
  const r=await pide(ruta,cuerpo,audio);
  const lector=r.body.getReader(), letras=new TextDecoder();
  let resto='';
  for(;;){
    const {done,value}=await lector.read();
    if(done)break;
    resto+=letras.decode(value,{stream:true});
    let corte;
    while((corte=resto.indexOf('\n'))>=0){
      const linea=resto.slice(0,corte).trim();
      resto=resto.slice(corte+1);
      if(linea)pasa(JSON.parse(linea));
    }
  }
}

// ───── Lo que se ve ─────────────────────
const CARA={escuchando:'oye',entendiendo:'piensa',pensando:'piensa',respondiendo:'habla',reposo:'espera'};
function enReposo(){
  if(cerrada)return 'cerrada';
  if(LivGraba.activa())return 'grabando la reunión';
  const tecla=estado&&estado.tecla&&estado.tecla.puesta?' · '+estado.tecla.dicha:'';
  return 'en espera'+tecla;
}
// Lo que se lee bajo la cara. Mientras habla, cómo callarla; y si ya se le bajó la voz, que te escucha.
function rotulo(nombre){
  if(nombre==='reposo')return enReposo();
  if(marcha&&marcha.baja)return marcha.baja==='mano'?'callada · te escucho':'te escucho';
  return nombre==='respondiendo'?'respondiendo · Esc la calla':nombre;
}
const LARGA=320, MUCHA=600;
const oyeNivel=v=>{LivCara.voz(v);LivTablero.micro(v)};
// Lo que LIV va diciendo, entero hasta aquí: por si su figura lo acompaña con un gesto (un saludo, un «no lo sé»).
const acompana=texto=>{if(typeof LivCara.dice==='function')LivCara.dice(String(texto||'').slice(0,120))};
// Lo que le has pedido que haga con su cuerpo («date la vuelta», «ponte de cuerpo entero»): primero cuánto se ve de ella
// y luego el gesto, que así se hace donde se va a ver. Junto a un panel está siempre en pequeño y de cara: para verla de
// medio cuerpo o entera hay que volver con ella; por un gesto solo, el panel se queda. Si no se ha podido ver, no se ha
// hecho: devuelve el paso ya como fallado, y así se lee en la pantalla y así se le cuenta a quien habla.
const SIN_FIGURA='ahora mismo solo se ve mi retrato, y el retrato no hace eso';
const EN_CALMA='con los efectos de animación de Windows quitados, eso no lo hago';
const NO_CABE='en una ventana tan pequeña solo se me ve el rostro: agrándala';
function noPuede(){                 // por qué ha dicho que no: su figura, si está, lo dice en <body data-encuadre>
  if(!(document.body.dataset||{}).encuadre)return SIN_FIGURA;
  return typeof matchMedia==='function'&&matchMedia('(prefers-reduced-motion: reduce)').matches?EN_CALMA:'aún estoy con lo que me has pedido antes';
}
function muevete(ev){
  if(!ev.ok||!(ev.gesto||ev.encuadre))return ev;
  const hace=(cual,nombre)=>!nombre||(typeof LivCara[cual]==='function'&&!!LivCara[cual](nombre));
  const no=dice=>({...ev,ok:false,dice});
  if(!hace('encuadre',ev.encuadre))return no(SIN_FIGURA);
  const lejos=!!ev.encuadre&&ev.encuadre!=='rostro';
  if(lejos&&LivEscenas.cual()!=='ella')LivEscenas.pon('ella');
  if(!hace('gesto',ev.gesto))return no(noPuede());
  return lejos&&$('encuadres').offsetHeight===0?no(NO_CABE):ev;      // sin sitio, la hoja de estilos esconde el selector y deja el rostro
}
function pon(nombre){
  etapa=nombre;
  LivCara.estado(CARA[nombre]||'espera');
  if(nombre!=='escuchando'&&nombre!=='respondiendo')LivCara.voz(nombre==='reposo'?0:.14);
  $('estado').textContent=rotulo(nombre);
  $('estado').classList.toggle('vivo',nombre!=='reposo');
  $('mic').classList.toggle('oyendo',viva);
  document.body.classList.toggle('suena',nombre==='respondiendo');
  document.body.classList.toggle('activa',nombre!=='reposo');
  lecturas();
}
// Lo que LIV escribe para su voz —una risa [chuckles], un tono [warmly]— se oye, no se lee:
// en la pantalla y en lo que se apunta, solo las palabras. Un enlace [así](…) no es una indicación.
const INDICACION=/\[[A-Za-z][A-Za-z ]{0,28}[A-Za-z]\](?!\()[ \t]?/g;
const sinMarcas=t=>String(t==null?'':t).replace(INDICACION,'').replace(/[ \t]{2,}/g,' ').trim();
function di(texto,clase='dice'){
  document.body.classList.add('hablando');
  const p=document.createElement('p');
  p.className=clase;
  p.textContent=texto;
  const hilo=$('hablado');
  hilo.append(p);
  while(hilo.childElementCount>80)hilo.firstElementChild.remove();
  hilo.scrollTop=hilo.scrollHeight;
  if(clase==='pides')LivTablero.orden(texto);
  if(clase==='dice')acompana(texto);
  return p;
}
function aviso(msg='',fijo=false,botones=[]){
  clearTimeout(avisoReloj);
  $('aviso').hidden=!msg;
  $('aviso').textContent=msg;
  // Un aviso puede ofrecer algo: entonces lleva sus botones.
  for(const b of msg?botones:[]){
    const boton=document.createElement('button');
    boton.type='button';boton.textContent=b.texto;boton.onclick=b.hace;
    $('aviso').append(' ',boton);
  }
  if(msg&&!fijo)avisoReloj=setTimeout(()=>aviso(),12000);
}
const fallo=e=>aviso((e&&e.message)||String(e),true);
const ensena=filas=>{LivCara.lecturas(filas);LivTablero.sentidos(filas)};
function lecturas(){
  if(!estado)return;
  let nombre=(estado.modelos.find(m=>m.id===estado.modelo)||{}).nombre||estado.modelo;
  // En «Auto» se dice con cuáles: el que conversa y el que se consulta para lo difícil.
  if(estado.modelo==='auto'&&estado.cerebros)nombre='Auto · '+estado.cerebros.charla+' y '+estado.cerebros.fondo;
  if(esFluida()){
    // En la conversación fluida todo pasa por ElevenLabs: el oído, la voz y el modelo que piensa.
    ensena([
      {t:'cerebro',v:cerebroFluido()+' · vía ElevenLabs'},
      {t:'oído',v:'ElevenLabs · se puede interrumpir'},
      {t:'voz',v:((estado.voz_pro&&estado.voz_pro.nombre)||'la de tu cuenta')+' · ElevenLabs'},
      {t:'internet',v:estado.fluida.claude&&estado.internet?'sí':'no'},
      ...extras(),
      ...(estado.equipo?[{t:'equipo',v:estado.equipo.texto}]:[]),
    ]);
    return;
  }
  ensena([
    {t:'cerebro',v:nombre},
    {t:'oído',v:estado.modo==='linea'?'en línea':(NOMBRE_OIDO[estado.oido.cual]||'—')+donde(estado.oido.donde)},
    {t:'voz',v:proActiva()?estado.voz_pro.nombre+' · ElevenLabs'
      :vozMiaPuesta()?(estado.voz.viva?'natural, la mía'+donde(estado.voz.donde)
        :estado.voz.porque?(vozDicha()||'en línea')
        // Tras un rato callada suelta la gráfica: vuelve a cargar al hablarle.
        :estado.voz.reposo?'natural, la mía · en reposo':'natural, la mía · cargando')
      :estado.modo==='linea'?(vozDicha()||'en línea'):estado.voz.instalada?'natural'+donde(estado.voz.donde):'de Windows'},
    {t:'internet',v:estado.internet?'sí':'no'},
    ...extras(),
    ...(estado.equipo?[{t:'equipo',v:estado.equipo.texto}]:[]),
  ]);
}
// Lo que se le ha añadido: habilidades y conectores (MCP). Solo si hay.
function extras(){
  const mas=[], con=estado.conectores||[], listos=con.filter(c=>c.estado==='listo');
  if((estado.habilidades||[]).length)mas.push({t:'habilidades',v:String(estado.habilidades.length)});
  // Lo hablado otros días, que guarda en este PC y puede buscar.
  if(estado.diario&&estado.diario.turnos)mas.push({t:'recuerda',v:'lo hablado desde el '+estado.diario.desde});
  if(con.length)mas.push({t:'conectores',v:listos.length+' de '+con.length+' · '
    +listos.reduce((n,c)=>n+c.herramientas,0)+' herramientas'});
  return mas;
}
// Escuchando en línea, pero hablando con la voz de este PC: la persona lo ha
// pedido y la voz está instalada. La gráfica carga solo con la voz.
const esFluida=()=>!!(estado&&estado.modo==='fluida'&&estado.fluida);
const cerebroFluido=()=>((estado.fluida.cerebros||[]).find(c=>c.id===estado.fluida.cerebro)||{}).nombre||estado.fluida.cerebro;
const vozMiaPuesta=()=>!!(estado&&estado.modo==='linea'&&estado.voz_pc&&estado.voz.instalada);
const NOMBRE_OIDO={small:'pequeño',medium:'mediano','large-v3':'grande'};
const donde=d=>d==='cuda'?' · gráfica':d==='cpu'?' · procesador':'';
const seg=s=>s.toFixed(1).replace('.',',')+' s';
// Cuánto tardó cada parte del turno. «Va lento» sin esto no dice dónde.
function tiempos(ev){
  const t=ev.tiempos;
  if(!t)return;
  const partes=[];
  if(t.audio)partes.push('te escuché '+seg(t.audio));
  if(t.oido)partes.push('entenderte '+seg(t.oido));
  if(t.piensa!=null)partes.push('pensar '+seg(t.piensa));
  if(t.escribe!=null)partes.push('escribir '+seg(t.escribe));
  // En línea y sin voz profesional habla la ventana: eso no es un fallo.
  if(t.muda&&(proActiva()||estado.modo==='local'||vozMiaPuesta()))
    partes.push(proActiva()?'voz profesional: falló'
      // Cargar no es fallar: mientras carga, habla la del navegador.
      :vozMiaPuesta()&&!estado.voz.viva&&!estado.voz.porque?'mi voz del PC: aún cargando':'voz natural: falló');
  else if(t.voz!=null)partes.push('voz '+seg(t.voz));
  partes.push('total '+seg(t.total));
  if(ev.usd)partes.push(ev.usd.toFixed(3).replace('.',',')+' $');
  di(partes.join(' · '),'hace').classList.add('tiempos');
  LivTablero.tiempos(partes);
}
// La voz de LIV (la que trae puesta) no ha servido con esta cuenta y hablo con otra: se dice
// una vez, cuando pasa. Después queda escrito en la caja de la voz.
let casaFuera=null;
function miraCasa(){
  const pro=(estado&&estado.voz_pro)||{}, fuera=(pro.casa&&pro.casa.fuera)||'';
  if(casaFuera!==null&&fuera&&fuera!==casaFuera)
    di('No he podido usar la voz de LIV ('+pro.casa.nombre+') con tu cuenta de ElevenLabs, y hablo con '+pro.nombre
      +'. Motivo: '+fuera+' La puedes volver a elegir en «Voz y oído».','hace');
  casaFuera=fuera;
}
// Lo que hace a LIV lenta o sorda sin que nada falle: se dice, una vez.
let avisado='';
function lentitud(){
  let msg='';
  // La voz profesional no ha hablado: se dice por qué, con las palabras del servicio.
  if(estado.voz_pro&&estado.voz_pro.porque){
    msg='La voz profesional ha fallado y he hablado con la otra. Motivo: '+estado.voz_pro.porque;
    if(msg!==avisado){avisado=msg;aviso(msg,true)}
    return;
  }
  if(estado.modo!=='local'){
    if(instalando()){sigueInstalacion();return}
    // En línea nada corre en este PC, salvo la voz si la persona la ha pedido.
    // Aparte de eso, lo único que puede estar roto es un conector.
    const cae=(estado.conectores||[]).find(c=>c.estado==='fallo');
    if(vozMiaPuesta()&&estado.voz.porque)
      msg='Mi voz de este PC ha fallado y he hablado con la del navegador. Motivo: '+estado.voz.porque;
    else if(vozMiaPuesta()&&estado.voz.viva&&estado.voz.justa)
      msg='La gráfica se ha quedado casi llena con mi voz cargada'+(estado.voz.sitio?' ('+estado.voz.sitio[0]+' MB libres de '+estado.voz.sitio[1]+')':'')
        +': irá a tirones. Cierra lo que la esté usando, o usa la voz del navegador (botón «voz»).';
    else if(vozMiaPuesta()&&estado.voz.viva&&estado.voz.donde==='cpu')
      msg='Mi voz de este PC está funcionando con el procesador y no con la gráfica: cada frase tarda mucho. Usa la del navegador (botón «voz»), o cierra LIV y ejecuta PREPARAR_VOZ.cmd.';
    else if(vozMiaPuesta()&&cargaVoz()&&!esperando){esperaVoz();return}   // ha vuelto a cargar tras el reposo
    else if(cae)msg='El conector «'+cae.nombre+'» no ha arrancado ('+cae.porque+'). El error del programa está en la ventana negra de LIV. El resto funciona.';
    if(msg&&msg!==avisado){avisado=msg;aviso(msg,true)}
    return;
  }
  // La voz natural está instalada y no ha hablado: se dice por qué, con sus palabras.
  // Esto se repite cada vez que pasa: es lo que hay que ver para arreglarlo.
  if(estado.voz.instalada&&estado.voz.porque){
    aviso('La voz natural ha fallado y he hablado con la de Windows. Motivo: '+estado.voz.porque,true);
    return;
  }
  const roto=(estado.conectores||[]).find(c=>c.estado==='fallo');
  // Lo que este PC podría usar y no está usando. Qué puede lo dice el plan del
  // equipo: en un PC sin tarjeta NVIDIA, ir con el procesador no es un fallo.
  const eq=estado.equipo||{plan:{},falta:[]}, puede=eq.plan.donde==='cuda';
  if(instalando()){sigueInstalacion();return}
  // Solo falta la voz natural: son 9 GB, así que se ofrece en vez de bajarla sin preguntar.
  if(!roto&&estado.oido.listo&&eq.falta.length===1&&eq.falta[0]==='la voz natural'){
    if(avisado!=='voz'){
      avisado='voz';
      aviso('Este PC puede con la voz natural, que suena como una persona en vez de como la de Windows. Son unos 9 GB y tarda un buen rato.',true,
        [{texto:'instalarla',hace:ponVoz},{texto:'ahora no',hace:()=>aviso()}]);
    }
    return;
  }
  if(roto)
    msg='El conector «'+roto.nombre+'» no ha arrancado ('+roto.porque+'). El error del programa está en la ventana negra de LIV. El resto funciona.';
  else if(eq.falta.length&&estado.oido.listo)
    msg='Este PC puede con más: '+eq.plan.frase+'. Falta instalar '+lista(eq.falta)+'. Cierra LIV y ejecuta PREPARAR_VOZ.cmd: reconoce el equipo e instala solo eso.';
  else if(estado.voz.instalada&&estado.voz.donde==='cpu')
    msg=puede?'La voz natural está funcionando con el procesador y no con la gráfica: cada frase tarda mucho. Cierra LIV y ejecuta ACTIVAR_VOZ_NATURAL.cmd.'
      :'La voz natural está funcionando con el procesador, porque este PC no tiene una tarjeta NVIDIA: cada frase tarda mucho.';
  else if(estado.oido.listo&&estado.oido.donde==='cpu'&&puede)
    msg='El oído no está usando la gráfica de este PC y tarda en entenderte. Cierra LIV y ejecuta ACTIVAR_GRAFICA.cmd; si sigue igual, actualiza el controlador de NVIDIA.';
  if(msg&&msg!==avisado){avisado=msg;aviso(msg,true)}
}
const lista=cosas=>cosas.length>1?cosas.slice(0,-1).join(', ')+' y '+cosas.at(-1):cosas[0];
function pintaEstado(){
  miraCasa();
  const lista=$('modelo');
  if(!lista.childElementCount)for(const m of estado.modelos){
    const o=document.createElement('option');
    o.value=m.id;o.textContent=m.nombre;
    lista.append(o);
  }
  lista.value=estado.modelo;
  gasto(estado.gasto.usd);
  $('pie').textContent=esFluida()?'tu voz y lo que digo pasan por ElevenLabs, que cobra por minuto de conversación · lo marcado con ↗ va a Claude'
    :(estado.modo==='linea'?'tu voz pasa por el servicio de voz del navegador':'tu voz no sale de este PC')
    +(proActiva()?' · lo que digo pasa por ElevenLabs':vozMiaPuesta()?' · lo que digo se genera en este PC':'')
    +' · a Claude va el texto, y lo marcado con ↗';
  pideLlave();
  if(estado.clave&&!estado.modo)pideModo();
  // Lo que impide funcionar se dice al abrir, no al primer intento.
  if(!estado.paquete)aviso('Falta el paquete de Claude. Cierra LIV y abre INICIAR_LIV.cmd con internet: lo instala solo.',true);
  else if(esFluida()){
    if(!estado.fluida.clave)aviso('Para la conversación fluida falta tu clave de ElevenLabs. Pulsa «voz» y ponla en «voz profesional».',true);
  }
  else if(estado.modo!=='local'){
    if(estado.modo==='linea'&&!LivOido.dictable)
      aviso('Este navegador no trae reconocimiento de voz en línea: puedes escribirme, o elegir «en este PC» con el botón «voz».',true);
  }
  else if(instalando())sigueInstalacion();
  else if(estado.instalando&&estado.instalando.error)aviso(estado.instalando.error+REINTENTA,true);
  else if(!estado.oido.listo)aviso('Para hablarme falta instalar el oído: de momento puedes escribirme. Cierra LIV y ejecuta PREPARAR_VOZ.cmd: reconoce este PC e instala lo que le va bien.');
  lecturas();
  consumoVoz();
}
// Lo gastado en Claude este mes: la cifra, en su lectura de abajo (y en el panel de tu PC).
const gasto=usd=>{$('gasto').textContent=(usd||0).toFixed(2).replace('.',',');LivTablero.mes({claude:usd||0})};

// ───── Lo gastado en ElevenLabs ─────────────────────
// La cuenta la lleva ElevenLabs y va en créditos, no en dinero: de la misma bolsa
// salen la voz profesional y la conversación fluida. Aquí se enseña tal cual la da.
const miles=n=>String(Math.round(n||0)).replace(/\B(?=(\d{3})+(?!\d))/g,'.');
const dura=s=>s<60?s+' s':Math.floor(s/60)+' min'+(s%60?' '+String(s%60).padStart(2,'0')+' s':'');
function consumoDicho(c){
  const partes=[miles(c.usados)+(c.tope?' de '+miles(c.tope):'')+' créditos en este periodo'
    +(c.tope?' ('+Math.round(100*c.usados/c.tope)+' %)':'')];
  if(c.vuelve)partes.push('se renuevan el '+new Date(c.vuelve*1000).toLocaleDateString('es-ES',{day:'numeric',month:'long'}));
  if(c.plan)partes.push('plan '+c.plan);
  if(c.de_mas)partes.push('y '+c.de_mas.toFixed(2).replace('.',',')+' '+(c.moneda||'usd').toUpperCase()+' por encima del plan');
  return partes.join(' · ');
}
let consumoVisto=null, consumoFallo='';
// Su lectura, abajo y a un lado: lo usado, de cuánto, la barra, lo que queda y cuándo se renueva.
// Sin dato (la clave no deja verlo, o no hay red) se dice, y el motivo queda al pasar el ratón.
function pintaConsumo(c){
  const caja=$('indVoz'), barra=$('vozBarra'), lleno=!!c&&c.tope>0&&c.usados>=c.tope;
  $('vozCreditos').textContent=c?miles(c.usados):'—';
  $('vozTope').textContent=c&&c.tope?'de '+miles(c.tope):'';
  barra.hidden=!(c&&c.tope);
  barra.style.setProperty('--w',(c&&c.tope?Math.min(100,100*c.usados/c.tope):0).toFixed(1)+'%');
  $('vozResto').textContent=!c?'sin dato':!c.tope?'créditos en este periodo'
    :lleno?'créditos agotados'+(c.de_mas?' · '+c.de_mas.toFixed(2).replace('.',',')+' '+(c.moneda||'usd').toUpperCase()+' de más':'')
    :'quedan '+miles(c.tope-c.usados)+' créditos';
  $('vozVuelve').textContent=c&&c.vuelve?'se renuevan el '+new Date(c.vuelve*1000).toLocaleDateString('es-ES',{day:'numeric',month:'short'}):'';
  // Cuando queda poco se nota antes de que se corte a media frase.
  caja.classList.toggle('cae',!!c&&c.tope>0&&c.usados>=c.tope*.9);
  caja.title=c?'Lo que ElevenLabs cuenta que llevas gastado: '+consumoDicho(c)+'. De ahí salen la voz profesional y la conversación fluida.':consumoFallo;
  caja.hidden=false;
}
async function consumoVoz(fresco){
  if(!(estado&&estado.voz_pro&&estado.voz_pro.clave)){$('indVoz').hidden=true;consumoVisto=null;consumoFallo='';LivTablero.mes({voz:null});return null}
  try{
    const c=await dame('voz_consumo',fresco?{fresco:true}:{});
    consumoVisto=c;consumoFallo='';
    pintaConsumo(c);
    LivTablero.mes({voz:c});
  }catch(e){
    consumoVisto=null;consumoFallo=(e&&e.message)||String(e);
    pintaConsumo(null);
    LivTablero.mes({voz:null});
  }
  return consumoVisto;
}

// ───── Lo que LIV se instala sola ─────────────────────
// Al abrirse en un PC nuevo instala el oído sin que nadie abra nada. Aquí se ve
// que lo está haciendo, por dónde va, y cuándo acaba: entonces ya se le puede hablar.
const REINTENTA=' Para reintentarlo, cierra LIV y vuelve a abrirla. Mientras, puedes escribirme.';
const instalando=()=>!!(estado&&estado.instalando&&estado.instalando.activa);
let siguiendo=false;
async function sigueInstalacion(cada=2000){
  if(siguiendo)return;
  siguiendo=true;
  while(instalando()){
    const i=estado.instalando;
    aviso('Estoy instalando '+i.que+' para este PC. Tarda unos minutos y no hay que hacer nada: mientras, puedes escribirme.'
      +(i.minutos>=1?' · van '+Math.round(i.minutos)+' min':'')+(i.linea?' · '+i.linea:''),true);
    await new Promise(r=>setTimeout(r,cada));
    try{estado=await dame('estado')}catch(e){break}
  }
  siguiendo=false;
  const i=estado.instalando||{};
  if(i.error)aviso(i.error+REINTENTA,true);
  else{
    aviso();
    if(i.acabo)di('He instalado '+i.acabo+'.'+(estado.oido.listo?' Ya puedes hablarme.':''),'hace');
  }
  avisado='';
  lecturas();
  if(!i.error){lentitud();if(cargaVoz())esperaVoz()}
}
async function ponVoz(){
  try{estado=await dame('instala',{voz:true})}catch(e){fallo(e);return}
  if(instalando())sigueInstalacion();else aviso();
}

// ───── La clave ─────────────────────
// Sale sola cuando no hay clave. Con `motivo` sale aunque haya una: para cambiarla
// con el botón «clave», o porque Claude ha rechazado la que estaba puesta.
function pideLlave(motivo=''){
  const vieja=$('llave');
  if(estado.clave&&!motivo){if(vieja)vieja.remove();return}
  if(vieja){if(!motivo)return;vieja.remove()}
  const caja=document.createElement('form');
  caja.className='llave';caja.id='llave';
  const texto=document.createElement('p');
  const fuerte=document.createElement('b');
  fuerte.textContent=motivo||'Falta tu clave de Claude.';
  texto.append(fuerte,' Entra en platform.claude.com, abre «API keys», crea una y pégala aquí. '
    +'Se guarda solo en este PC y no se vuelve a enseñar.');
  const campo=document.createElement('input');
  campo.type='password';campo.placeholder='sk-ant-…';campo.autocomplete='off';
  campo.setAttribute('aria-label','Clave de Claude');
  const boton=document.createElement('button');
  boton.type='submit';boton.textContent='guardar';
  caja.append(texto,campo,boton);
  if(estado.clave){
    // Hay una puesta: se puede dejar como está.
    const deja=document.createElement('button');
    deja.type='button';deja.textContent='cancelar';
    deja.onclick=()=>{caja.remove();if(!$('hablado').childElementCount)document.body.classList.remove('hablando')};
    caja.append(deja);
  }
  caja.onsubmit=async e=>{
    e.preventDefault();
    boton.disabled=true;
    try{
      // El servidor pregunta a Claude si vale antes de guardarla. Si la rechaza,
      // el fallo sale aquí, la caja sigue abierta y la clave anterior sigue puesta.
      estado=await dame('clave',{clave:campo.value});
      campo.value='';
      caja.remove();
      aviso();
      pintaEstado();
      di((estado.clave_comprobada?'Clave guardada: Claude la acepta.'
          :'Clave guardada, pero no he podido comprobarla: no hay conexión con Claude.')
        +(estado.modo?' Ya puedes '+(estado.modo==='linea'||estado.oido.listo?'hablarme':'escribirme')+'.':''),'hace');
    }catch(err){fallo(err)}
    finally{boton.disabled=false}
  };
  $('hablado').append(caja);
  document.body.classList.add('hablando');
}

// ───── El correo ───────────────────────────────────────────────────
// La cuenta se pone aquí, nunca hablando: la contraseña no pasa por Claude ni por
// el micrófono. Va de esta ventana a LIV, que entra de verdad antes de guardarla.
const CORREOS_SABIDOS=/@(gmail\.com|googlemail\.com|yahoo\.[a-z.]+|ymail\.com|rocketmail\.com|icloud\.com|me\.com|mac\.com)$/i;
// ───── Lo que adjuntas al próximo correo ──────────────────────────────
// Los archivos los pones tú, aquí: con el botón o soltándolos en el panel de correo. Van en el próximo correo
// que apruebes (o que LIV deje en borradores) y solo en ese. El modelo sabe cómo se llaman; no los abre ni los pone.
let lleva={archivos:[],pesan:'',caben:'',sello:'',nota:''}, subiendo=0;
const tirasVivas=new Set();            // cada sitio donde se ven: el panel de correo y la caja de permiso de un correo
const SIN_ADJUNTOS='[La persona ya no tiene archivos puestos para adjuntar.]';
const correoPuesto=()=>!!(estado&&estado.correo&&estado.correo.puesta);
const pesoDe=n=>n>=1048576?(n/1048576).toFixed(1).replace('.',',')+' MB':Math.max(1,Math.round(n/1024))+' KB';
const sinCodigo=e=>String((e&&e.message)||e).replace(/\s*\[[A-Z][A-Z0-9_]+\]$/,'');
function pintaLleva(){for(const pinta of [...tirasVivas])pinta()}
async function miraLleva(){
  try{lleva=await dame('correo_bandeja',{})}catch(e){}
  pintaLleva();
}
// En la conversación fluida, al agente de voz se le dice qué hay puesto (los nombres). Al de Claude se lo cuenta
// LIV al empezar su turno.
function cuentaLleva(){if(sesion){try{sesion.sendContextualUpdate(lleva.nota||SIN_ADJUNTOS)}catch(e){}}}
async function adjunta(lista){
  const archivos=[...(lista||[])];
  if(!archivos.length)return;
  if(!correoPuesto()){aviso('Para adjuntar archivos, pon antes tu correo: botón «correo».');return}
  const mal=[];
  subiendo+=archivos.length;pintaLleva();
  for(const a of archivos){
    const nombre=a.name||'adjunto';
    try{
      // Lo que no cabe se dice sin mandarlo: un archivo enorme tardaría en subir para nada.
      if(lleva.tope&&a.size>lleva.tope-(lleva.usado||0))throw Error('«'+nombre+'» pesa '+pesoDe(a.size)+', y por correo caben '+lleva.caben+' entre todos los adjuntos.');
      lleva=await(await pide('correo_bandeja',a,'application/octet-stream',{'X-Nombre':encodeURIComponent(nombre)})).json();
    }catch(e){mal.push(sinCodigo(e))}
    subiendo--;pintaLleva();
  }
  if(mal.length)aviso('No se ha adjuntado: '+mal.join(' '),true);
  cuentaLleva();
}
async function quitaLleva(n){
  try{lleva=await dame('correo_bandeja',n===undefined?{todos:true}:{quita:n})}catch(e){fallo(e);return}
  pintaLleva();cuentaLleva();
}
// Una tira con lo que hay puesto, que se pinta sola cada vez que cambia. Devuelve cómo dejar de pintarla.
function tiraLleva(caja,{en='panel',alPintar=()=>{}}={}){
  const elige=document.createElement('input');
  elige.type='file';elige.multiple=true;elige.hidden=true;
  elige.setAttribute('aria-label','Archivos para adjuntar');
  elige.onchange=()=>{const elegidos=[...(elige.files||[])];elige.value='';adjunta(elegidos)};
  let vista=false;
  const pinta=()=>{
    // Una caja que ya no está en la ventana (se decidió, o se borró la conversación) deja de pintarse.
    if(caja.isConnected)vista=true;
    else if(vista&&caja.isConnected===false){tirasVivas.delete(pinta);return}
    const hay=lleva.archivos.length, panel=en==='panel';
    if(panel)caja.hidden=!correoPuesto();
    const partes=[];
    if(hay||!panel){
      const rotulo=document.createElement('b');
      rotulo.textContent=panel?'Para el próximo correo':'Tus adjuntos';
      partes.push(rotulo);
    }
    for(const a of lleva.archivos){
      const uno=document.createElement('span'), nombre=document.createElement('span'), fuera=document.createElement('button');
      uno.className='lleva-uno';
      uno.title=a.nombre+' · '+a.peso;
      nombre.textContent=a.nombre+' · '+a.peso;
      fuera.type='button';fuera.textContent='✕';fuera.title='No adjuntar «'+a.nombre+'»';
      fuera.setAttribute('aria-label','No adjuntar '+a.nombre);
      fuera.onclick=()=>quitaLleva(a.n);
      uno.append(nombre,fuera);
      partes.push(uno);
    }
    if(subiendo){
      const sube=document.createElement('span');
      sube.className='lleva-sube';sube.textContent=subiendo===1?'subiendo un archivo…':'subiendo '+subiendo+' archivos…';
      partes.push(sube);
    }
    const pon=document.createElement('button');
    pon.type='button';pon.className='lleva-pon';pon.textContent=hay?'Añadir otro':'Adjuntar archivos';
    pon.title='Elegir archivos de tu PC para adjuntar. También puedes soltarlos aquí.';
    pon.onclick=()=>elige.click();
    partes.push(pon);
    if(panel&&hay>1){
      const todos=document.createElement('button');
      todos.type='button';todos.className='lleva-pon';todos.textContent='Quitar todos';
      todos.onclick=()=>quitaLleva();
      partes.push(todos);
    }
    const nota=document.createElement('span');
    nota.className='lleva-nota';
    nota.textContent=panel
      ?(hay?(hay===1?'1 archivo':hay+' archivos')+' · '+lleva.pesan+' de '+lleva.caben+'. Dime a quién se lo mando: irán en ese correo.'
           :'O suéltalos aquí. Irán en el próximo correo que me pidas enviar.')
      :(hay?'Salen con este correo.':'Ninguno. Puedes adjuntar archivos antes de aprobar.');
    partes.push(nota,elige);
    caja.replaceChildren(...partes);
    alPintar();
  };
  tirasVivas.add(pinta);
  pinta();
  return ()=>{tirasVivas.delete(pinta)};
}
// Soltar archivos en la ventana: en el panel de correo, o con un correo esperando tu clic, se adjuntan. En cualquier
// otro sitio no hacen nada; sin esto el navegador abriría el archivo y LIV desaparecería de su ventana.
const traeArchivos=e=>!!(e.dataTransfer&&[...(e.dataTransfer.types||[])].includes('Files'));
// ¿Hay un correo esperando tu clic? Su caja de permiso lleva la tira de adjuntos.
const esperaUnCorreo=()=>[...$('hablado').children].some(c=>c.className==='permiso'&&[...c.children].some(k=>k.className==='lleva'));
const aceptaSueltos=()=>correoPuesto()&&(LivEscenas.cual()==='correo'||esperaUnCorreo());
function sobreLaVentana(e){
  if(!traeArchivos(e))return;
  e.preventDefault();
  e.dataTransfer.dropEffect=aceptaSueltos()?'copy':'none';
  document.body.classList.toggle('soltar',aceptaSueltos());
}
function sueltaEnLaVentana(e){
  if(!traeArchivos(e))return;
  e.preventDefault();
  document.body.classList.remove('soltar');
  if(!aceptaSueltos()){
    aviso(correoPuesto()?'Para adjuntar un archivo a un correo, suéltalo en el panel de Correo.':'Para adjuntar archivos, pon antes tu correo: botón «correo».');
    return;
  }
  const archivos=[];
  let carpetas=0;
  const cosas=[...(e.dataTransfer.items||[])];
  for(const cosa of cosas){
    if(cosa.kind!=='file')continue;
    const entrada=cosa.webkitGetAsEntry?cosa.webkitGetAsEntry():null;
    if(entrada&&entrada.isDirectory){carpetas++;continue}
    const a=cosa.getAsFile();
    if(a)archivos.push(a);
  }
  if(!cosas.length)archivos.push(...(e.dataTransfer.files||[]));
  if(carpetas)aviso('Una carpeta no se puede adjuntar: comprímela en un ZIP y suelta el ZIP.',true);
  adjunta(archivos);
}

// ───── La imagen de la firma ──────────────────────────────────────────
// Se rehace aquí antes de guardarla: más pequeña (viaja en cada correo) y sin los datos que una foto lleva
// escondidos (dónde y con qué se hizo). Un GIF pequeño pasa tal cual, por si se mueve.
const FIRMA_PESO=1024*1024, FIRMA_ANCHO=960, FIRMA_TALLAS=[['pequeña',160],['mediana',320],['grande',480]];
async function paraFirma(archivo){
  if(archivo.type==='image/gif'&&archivo.size<=FIRMA_PESO)return archivo;
  let dibujo;
  try{dibujo=await createImageBitmap(archivo)}
  catch(e){throw Error('Eso no es una imagen que pueda usar de firma. Vale un PNG o un JPG.')}
  const pinta=(lienzo,tipo,calidad)=>new Promise(listo=>lienzo.toBlob(listo,tipo,calidad));
  let escala=Math.min(1,FIRMA_ANCHO/dibujo.width);
  for(let vuelta=0;vuelta<6;vuelta++,escala*=.75){
    const lienzo=document.createElement('canvas');
    lienzo.width=Math.max(1,Math.round(dibujo.width*escala));
    lienzo.height=Math.max(1,Math.round(dibujo.height*escala));
    const pincel=lienzo.getContext('2d');
    pincel.drawImage(dibujo,0,0,lienzo.width,lienzo.height);
    // ¿Tiene partes transparentes? Entonces PNG; si no, lo que menos pese entre PNG y JPG.
    const puntos=pincel.getImageData(0,0,lienzo.width,lienzo.height).data;
    let hueca=false;
    for(let i=3;i<puntos.length;i+=4)if(puntos[i]<250){hueca=true;break}
    const png=await pinta(lienzo,'image/png');
    let mejor=png;
    if(!hueca){
      const jpg=await pinta(lienzo,'image/jpeg',.9);
      if(jpg&&(!png||jpg.size<png.size))mejor=jpg;
    }
    if(mejor&&mejor.size<=FIRMA_PESO)return mejor;
  }
  throw Error('No he podido dejar esa imagen en menos de 1 MB. Prueba con una más pequeña.');
}
let firmaVista='';                     // la dirección (blob:) de la imagen de firma que se está enseñando
function sueltaFirmaVista(){if(firmaVista){try{URL.revokeObjectURL(firmaVista)}catch(e){}firmaVista=''}}
function cajaFirma(){
  const caja=document.createElement('div');
  caja.className='firma';
  const elige=document.createElement('input');
  elige.type='file';elige.accept='image/png,image/jpeg,image/gif,image/webp,image/bmp';elige.hidden=true;
  elige.setAttribute('aria-label','Imagen de firma');
  let vez=0;
  const pinta=async(dicho='')=>{
    const mio=++vez, f=estado.correo&&estado.correo.firma;
    const dice=document.createElement('p'), pon=document.createElement('button');
    pon.type='button';pon.textContent=f?'cambiar la imagen':'poner imagen de firma';
    pon.onclick=()=>elige.click();
    if(!f){
      sueltaFirmaVista();
      dice.textContent=dicho||'Firma: sin imagen. Puedes poner una —tu logo, tu firma escaneada— y la pondré al pie de cada correo que envíe por ti.';
      caja.replaceChildren(dice,pon,elige);
      return;
    }
    dice.textContent=dicho||'Firma: esta imagen va al pie de cada correo que envío por ti, a '+f.muestra+' píxeles de ancho ('+f.peso+'). Se guarda en este PC.';
    const img=document.createElement('img');
    img.alt='Tu imagen de firma';img.width=f.muestra;
    const tallas=document.createElement('div');
    tallas.className='anchos';
    // Solo las tallas que la imagen da de sí: no se estira.
    for(const [nombre,ancho] of FIRMA_TALLAS.filter(([,ancho],i)=>ancho<=f.ancho||i===0)){
      const b=document.createElement('button'), queda=Math.min(ancho,f.ancho);
      b.type='button';b.textContent=nombre;b.title=queda+' píxeles de ancho';
      if(f.muestra===queda)b.className='anchoactivo';
      b.onclick=async()=>{
        try{estado=await dame('correo_firma',{ancho:queda})}catch(err){fallo(err)}
        pinta();
      };
      tallas.append(b);
    }
    const quita=document.createElement('button');
    quita.type='button';quita.textContent='quitar la imagen';
    quita.onclick=async()=>{
      try{estado=await dame('correo_firma',{quita:true})}catch(err){fallo(err)}
      pinta();
    };
    caja.replaceChildren(dice,img,tallas,pon,quita,elige);
    try{
      const blob=await(await pide('correo_firma_ve',{})).blob();
      if(mio!==vez)return;
      sueltaFirmaVista();
      firmaVista=URL.createObjectURL(blob);
      img.src=firmaVista;
    }catch(err){if(mio===vez)dice.textContent='La imagen de la firma no se puede leer: ponla otra vez.'}
  };
  elige.onchange=async()=>{
    const archivo=elige.files&&elige.files[0];
    elige.value='';
    if(!archivo)return;
    await pinta('Preparando la imagen…');
    let dicho='';
    try{
      const lista=await paraFirma(archivo);
      estado=await(await pide('correo_firma',lista,'application/octet-stream')).json();
    }catch(err){dicho='No se ha puesto: '+sinCodigo(err)}
    pinta(dicho);
  };
  pinta();
  return caja;
}

function pideCorreo(){
  const vieja=$('buzon');
  if(vieja)vieja.remove();
  sueltaFirmaVista();
  const puesto=estado.correo&&estado.correo.puesta;
  const caja=document.createElement('form');
  caja.className='llave';caja.id='buzon';
  const texto=document.createElement('p');
  const fuerte=document.createElement('b');
  const cierra=()=>{caja.remove();if(!$('hablado').childElementCount)document.body.classList.remove('hablando')};
  const deja=document.createElement('button');
  deja.type='button';deja.textContent='cerrar';deja.onclick=cierra;
  if(puesto){
    fuerte.textContent='Correo puesto: '+estado.correo.direccion+'.';
    texto.append(fuerte,' LIV puede mirarlo, leerlo y prepararte respuestas. Enviar un correo espera siempre tu clic, '
      +'con el correo entero en la pantalla. Leer un correo es mandárselo a Claude.');
    const quita=document.createElement('button');
    quita.type='button';quita.textContent='quitar la cuenta';
    quita.onclick=async()=>{
      quita.disabled=true;
      try{estado=await dame('correo_quita');cierra();pintaEstado();miraLleva();di('Cuenta de correo quitada de este PC.','hace')}
      catch(err){fallo(err)}
      finally{quita.disabled=false}
    };
    caja.append(texto,cajaFirma(),quita,deja);
    $('hablado').append(caja);
    document.body.classList.add('hablando');
    return;
  }
  fuerte.textContent='Pon tu correo.';
  texto.append(fuerte,' LIV lo leerá y te preparará respuestas; ningún correo sale sin tu clic. Da igual con qué '
    +'programa lo leas (Outlook, el móvil, la web): LIV habla con el servidor de tu correo. Con un correo de tu '
    +'dominio o de tu empresa (Hostinger y parecidos) vale la contraseña de ese buzón. Con Gmail, Yahoo e iCloud no vale '
    +'la de siempre: hace falta una «contraseña de aplicación» (en Gmail, myaccount.google.com/apppasswords, con la '
    +'verificación en dos pasos activada). Se guarda cifrada en este PC y solo viaja a tu servidor de correo. '
    +'Las cuentas @outlook y @hotmail todavía no.');
  const campo=(tipo,pista,nombre)=>{
    const c=document.createElement('input');
    c.type=tipo;c.placeholder=pista;c.autocomplete='off';c.spellcheck=false;c.setAttribute('aria-label',nombre);
    return c;
  };
  const direccion=campo('email','tu dirección de correo','Dirección de correo');
  const clave=campo('password','contraseña del correo, o la de aplicación','Contraseña del correo');
  const nombre=campo('text','tu nombre, para firmar','Tu nombre');
  const entra=campo('text','servidor de entrada (IMAP), p. ej. imap.tuempresa.com','Servidor de entrada');
  const sale=campo('text','servidor de salida (SMTP), p. ej. smtp.tuempresa.com','Servidor de salida');
  // Los dos servidores solo hacen falta si el correo no es de los que LIV ya conoce. Quien tiene su
  // dominio en Hostinger no tiene por qué saberse los nombres: un botón los pone.
  const hostinger=document.createElement('button');
  hostinger.type='button';hostinger.textContent='mi correo es de Hostinger';
  hostinger.onclick=()=>{entra.value='imap.hostinger.com';sale.value='smtp.hostinger.com';clave.focus()};
  const servidores=()=>{
    const propio=direccion.value.includes('@')&&!CORREOS_SABIDOS.test(direccion.value.trim());
    entra.hidden=sale.hidden=hostinger.hidden=!propio;
  };
  direccion.oninput=servidores;servidores();
  const boton=document.createElement('button');
  boton.type='submit';boton.textContent='entrar y guardar';
  caja.append(texto,direccion,clave,nombre,hostinger,entra,sale,boton,deja);
  caja.onsubmit=async e=>{
    e.preventDefault();
    boton.disabled=true;boton.textContent='entrando…';
    try{
      // LIV entra a leer y a enviar antes de guardar. Si no entra, el motivo sale aquí y no se guarda nada.
      estado=await dame('correo_pon',{direccion:direccion.value,clave:clave.value,nombre:nombre.value,
        imap:entra.hidden?'':entra.value,smtp:sale.hidden?'':sale.value});
      clave.value='';
      cierra();aviso();pintaEstado();
      di('Correo puesto: he entrado a leer y a enviar. Ya puedes preguntarme qué correo tienes.','hace');
      miraLleva();
    }catch(err){fallo(err)}
    finally{boton.disabled=false;boton.textContent='entrar y guardar'}
  };
  $('hablado').append(caja);
  document.body.classList.add('hablando');
  direccion.focus();
}

// ───── Cómo oye y habla: en línea o en este PC ─────────────────────
// Se pregunta la primera vez, y el botón «voz» deja cambiarlo. No se elige por
// la persona: en línea su voz pasa por un servicio de fuera, y eso lo decide ella.
function pideModo(){
  const vieja=$('modos');
  if(vieja)vieja.remove();
  const caja=document.createElement('div');
  caja.className='llave';caja.id='modos';
  const texto=document.createElement('p');
  const fuerte=document.createElement('b');
  fuerte.textContent='¿Cómo quieres que te escuche y te hable?';
  texto.append(fuerte,' «En línea» usa la voz y el reconocimiento del navegador: no instala nada, no carga el PC '
    +'y responde al momento; lo que dices pasa por el servicio de voz del navegador (el de Microsoft, en Edge). '
    +'«En este PC» no saca tu voz de la máquina, pero instala de 1 a 9 GB y usa el procesador o la gráfica: va más lenta y pesada.'
    // La primera pregunta va sola, con lo que es gratis. Lo de pago se ofrece después, con el botón «voz».
    +(estado.modo?' «Fluida» es una conversación de verdad: contesta enseguida y puedes interrumpirla hablando. La lleva ElevenLabs con tu clave: '
      +'cobra por minuto de conversación (unos 0,08 $, más el modelo) y tu voz pasa por sus servidores.':''));
  caja.append(texto);
  for(const [modo,nombre] of [['linea','rápida · en línea'],['local','privada · en este PC'],
      ...(estado.modo?[['fluida','fluida · se puede interrumpir']]:[])]){
    const b=document.createElement('button');
    b.type='button';b.textContent=nombre+(estado.modo===modo?' ✓':'');
    b.onclick=async()=>{
      if(ocupada||viva||abriendo){aviso('Espera a que termine lo que estoy haciendo.');return}
      try{estado=await dame('modo',{modo})}catch(e){fallo(e);return}
      caja.remove();
      if(!$('hablado').childElementCount)document.body.classList.remove('hablando');
      sinDictado=false;avisado='';
      aviso();
      pintaEstado();
      if(modo==='fluida'){
        if(estado.fluida.clave)di('Conversación fluida. Pulsa el micrófono y háblame; puedes interrumpirme cuando quieras.','hace');
        else pideModo();                       // falta la clave de ElevenLabs: se pide aquí mismo
        return;
      }
      di(modo==='linea'?'Te escucho y te hablo en línea. Ya puedes hablarme.'
        :'Te escucho y te hablo con este PC.'+(estado.oido.listo?' Ya puedes hablarme.':''),'hace');
      // En este PC los motores se cargan ahora: se dice mientras dura. En línea no hay nada que cargar.
      if(modo==='local'){if(instalando())sigueInstalacion();else esperaVoz()}
    };
    caja.append(b);
  }
  // La voz profesional se ofrece una vez elegido el modo: la primera pregunta, sola.
  if(esFluida()){
    // En este modo la voz es la de ElevenLabs: solo cuentan el ritmo, la clave y el modelo.
    vozRitmo(caja);
    vozPro(caja);
    cerebroDeFluida(caja);
  }
  if(estado.modo&&!esFluida()){
    vozRitmo(caja);
    vozGratis(caja);
    vozMia(caja);
    vozPro(caja);
  }
  if(estado.modo){
    const cierra=document.createElement('button');
    cierra.type='button';cierra.textContent='cerrar';
    cierra.onclick=()=>{caja.remove();if(!$('hablado').childElementCount)document.body.classList.remove('hablando')};
    caja.append(cierra);
  }
  $('hablado').append(caja);
  document.body.classList.add('hablando');
}
// A qué ritmo hablo. Vale para cualquier voz: la del navegador, la del PC o la profesional.
const comoSuena=v=>'×'+Number(v).toFixed(2).replace('.',',')
  +(v<.95?' · pausada':v<1.08?' · la voz tal cual':v<1.25?' · de conversación':v<1.45?' · rápida':' · muy rápida');
function vozRitmo(caja){
  const texto=document.createElement('p');
  const fuerte=document.createElement('b');
  fuerte.textContent='Ritmo al hablar.';
  const cuanto=document.createElement('span');
  cuanto.textContent=comoSuena(velocidad());
  texto.append(fuerte,' Mueve la barra a la derecha para que hable más deprisa. Vale para cualquier voz. Ahora: ',cuanto);
  const barra=document.createElement('input');
  barra.type='range';barra.min='0.8';barra.max='1.6';barra.step='0.05';barra.value=String(velocidad());
  barra.oninput=()=>{cuanto.textContent=comoSuena(barra.value)};
  barra.onchange=async()=>{
    try{estado=await dame('velocidad',{valor:Number(barra.value)})}catch(e){fallo(e)}
    barra.value=String(velocidad());
    cuanto.textContent=comoSuena(velocidad());
  };
  const oye=document.createElement('button');
  oye.type='button';oye.textContent='oír a este ritmo';
  oye.onclick=async()=>{
    if(ocupada||viva){aviso('Espera a que termine lo que estoy haciendo.');return}
    oye.disabled=true;
    callada=false;
    try{await diEnAlto('Así hablo a este ritmo. Si quieres que vaya más deprisa, mueve la barra.')}
    finally{oye.disabled=false;if(!viva&&!ocupada)pon('reposo')}
  };
  caja.append(texto,barra,oye);
}
// La voz del navegador: gratis. Edge trae voces naturales en línea; aquí se
// elige cuál y se oye antes. Lo elegido se guarda en este PC.
const MUESTRA='Hola. Así sueno con esta voz. ¿Te gusta?';
function vozGratis(caja){
  const texto=document.createElement('p');
  const fuerte=document.createElement('b');
  fuerte.textContent='Voz del navegador (gratis).';
  const hay=vocesEnEspanol(), naturales=hay.filter(v=>/natural/i.test(v.name)).length;
  if(!hay.length){
    texto.append(fuerte,' Este navegador no tiene ninguna voz en español. Las naturales gratis vienen con Microsoft Edge.');
    caja.append(texto);
    return;
  }
  texto.append(fuerte,naturales
    ?' Edge trae '+(naturales===1?'una voz natural':naturales+' voces naturales')+' en español: en línea, gratis y sin límite. Elige la que más te guste y pulsa «oír».'
    :' Aquí solo está la voz de Windows, la que suena a robot. Las naturales gratis vienen con Microsoft Edge: si LIV se abre con Edge y no salen, comprueba que hay internet.');
  const lista=document.createElement('select');
  for(const v of hay){
    const o=document.createElement('option');
    o.value=v.name;o.textContent=etiqueta(v);
    lista.append(o);
  }
  lista.value=(mejorVoz()||hay[0]).name;
  lista.onchange=async()=>{
    try{estado=await dame('voz_navegador',{nombre:lista.value});lecturas()}
    catch(e){fallo(e)}
  };
  const oye=document.createElement('button');
  oye.type='button';oye.textContent='oír';
  oye.onclick=async()=>{
    if(ocupada||viva){aviso('Espera a que termine lo que estoy haciendo.');return}
    const voz=vocesWin.find(v=>v.name===lista.value);
    if(!voz)return;
    oye.disabled=true;
    callada=false;
    const sono=await suenaCon(voz,MUESTRA);
    oye.disabled=false;
    if(!viva&&!ocupada)pon('reposo');
    if(!sono)aviso('Esa voz no ha sonado en este PC. Si es de las naturales, necesita internet. Prueba otra.',true);
  };
  caja.append(texto,lista,oye);
}
// La voz de LIV, generada en este PC: gratis y con carácter, pero pide una
// gráfica. Escuchando en línea se puede usar igual: así la gráfica solo carga
// con la voz, y el oído no compite con ella.
function vozMia(caja){
  if(estado.modo!=='linea')return;                 // «en este PC» ya habla con ella
  const texto=document.createElement('p');
  const fuerte=document.createElement('b');
  fuerte.textContent='Mi voz, generada en este PC (gratis).';
  const plan=(estado.equipo||{}).plan||{};
  const b=document.createElement('button');
  b.type='button';
  const cambia=async usar=>{
    if(ocupada||viva){aviso('Espera a que termine lo que estoy haciendo.');return false}
    b.disabled=true;
    try{estado=await dame('voz_pc',{usar});avisado='';aviso();pintaEstado();return true}
    catch(e){fallo(e);return false}
    finally{b.disabled=false}
  };
  if(estado.voz.instalada){
    texto.append(fuerte,' La voz con carácter que elegiste para mí. Se genera en la gráfica de este PC: no cuesta nada y lo que digo no sale de aquí. '
      +'A ti te sigo escuchando en línea, así que la gráfica solo carga con la voz. Va más lenta que la del navegador: cuánto, lo dice la línea de tiempos tras cada respuesta.');
    b.textContent=estado.voz_pc?'dejar de usar mi voz del PC ✓':'usar mi voz del PC';
    b.onclick=async()=>{
      const usar=!estado.voz_pc;
      if(!await cambia(usar))return;
      pideModo();
      if(usar){di('Voy a hablar con mi voz de este PC. Mientras carga, sigo con la del navegador.','hace');esperaVoz()}
      else di('Vuelvo a hablar con la voz del navegador.','hace');
    };
  }else if(plan.voz_natural){
    texto.append(fuerte,' Una voz con carácter, generada en la gráfica de este PC: no cuesta nada y lo que digo no sale de aquí. '
      +'Hay que instalarla: son unos 9 GB y tarda un buen rato.');
    b.textContent='instalar mi voz del PC';
    b.onclick=async()=>{
      if(!await cambia(true))return;
      caja.remove();
      if(!$('hablado').childElementCount)document.body.classList.remove('hablando');
      ponVoz();
    };
  }else{
    texto.append(fuerte,' Una voz con carácter, generada en la gráfica. Este PC no puede con ella'
      +(plan.porque?': '+plan.porque:'')+'. Pide una tarjeta NVIDIA con 8 GB o más.');
    caja.append(texto);
    return;
  }
  caja.append(texto,b);
}
// La voz profesional: de pago y opcional. Sin clave, dónde pegarla; con clave,
// qué voz, oírla y quitarla. La clave no vuelve del servidor ni se queda escrita.
const proActiva=()=>!!(estado&&estado.voz_pro&&estado.voz_pro.activa);
let vocesPro=null;
function vozPro(caja){
  const pro=estado.voz_pro||{};
  const texto=document.createElement('p');
  const fuerte=document.createElement('b');
  fuerte.textContent='Voz profesional (de pago, opcional).';
  texto.append(fuerte,' Una voz de estudio de ElevenLabs, en lugar de la del navegador o la del PC. Lo que yo digo viaja a ElevenLabs; lo que dices tú, no. '
    +'Cuesta unos 4 céntimos de dólar por cada mil letras, y tiene un plan gratis para probarla. La clave se crea en elevenlabs.io → Developers → API Keys.');
  caja.append(texto);
  if(!pro.clave){
    const campo=document.createElement('input');
    campo.type='password';campo.placeholder='clave de ElevenLabs';campo.autocomplete='off';campo.spellcheck=false;
    const pone=document.createElement('button');
    pone.type='button';pone.textContent='poner voz profesional';
    pone.onclick=async()=>{
      if(!campo.value.trim())return;
      pone.disabled=true;
      try{
        // El servidor pide las voces con esa clave: si no vale, no se guarda y se dice aquí.
        const r=await dame('voz_clave',{clave:campo.value});
        campo.value='';
        estado=r;vocesPro=r.voces||null;avisado='';
        aviso();pintaEstado();
        pideModo();
        di('Voz profesional puesta: '+estado.voz_pro.nombre+'. Pulsa «probar» para oírla, o elige otra.','hace');
      }catch(e){fallo(e)}
      finally{pone.disabled=false}
    };
    caja.append(campo,pone);
    return;
  }
  const lista=document.createElement('select');
  let puesta=pro.voz;                        // la que está en uso: a ella se vuelve si elegir otra falla
  const llena=voces=>{
    lista.replaceChildren();
    for(const v of voces){
      const o=document.createElement('option');
      o.value=v.id;o.textContent=v.nombre+(v.detalle?' — '+v.detalle:'');
      lista.append(o);
    }
    lista.value=puesta;
  };
  if(vocesPro)llena(vocesPro);
  else{
    llena([{id:pro.voz,nombre:pro.nombre||'…',detalle:''}]);
    dame('voz_voces').then(r=>{vocesPro=r.voces;llena(vocesPro)}).catch(fallo);
  }
  lista.onchange=async()=>{
    try{estado=await dame('voz_elige',{voz:lista.value});puesta=lista.value;avisado='';aviso();pintaEstado()}
    catch(e){fallo(e);lista.value=puesta}
  };
  const prueba=document.createElement('button');
  prueba.type='button';prueba.textContent='probar';
  prueba.onclick=async()=>{
    if(ocupada||viva){aviso('Espera a que termine lo que estoy haciendo.');return}
    prueba.disabled=true;
    try{
      despierta();
      const audio=await (await pide('voz_prueba',{voz:lista.value})).blob();
      callada=false;
      await suena(audio);
    }catch(e){fallo(e)}
    finally{prueba.disabled=false;if(!viva&&!ocupada)pon('reposo')}
  };
  // Cómo habla: natural (como una persona), tal cual, tranquila o suave. Se oye al momento con «probar».
  const tonos=document.createElement('div');
  tonos.className='tonos';
  tonos.setAttribute('role','group');tonos.setAttribute('aria-label','Cómo habla');
  const calma=document.createElement('p');
  calma.className='tononota';
  const botonesTono=[];
  const pintaTono=()=>{
    const p=estado.voz_pro||{};
    const elegido=typeof p.tono==='string'?p.tono:'natural';     // sin elegir nada, habla natural
    for(const [valor,b] of botonesTono){
      const puesto=valor===elegido;
      b.className=puesto?'tonoactivo':'';
      b.setAttribute('aria-pressed',String(puesto));
    }
    const deprisa=velocidad()>1;
    calma.textContent=!elegido?''
      :p.tono_fuera?'ElevenLabs no ha admitido ese ajuste: de momento habla tal cual.'
      :elegido==='natural'
        ?(p.indica===false?'El modelo de voz de tu cuenta no interpreta las dudas ni las risas: habla relajada, sin ellas. ':'')
          +(deprisa?'Para que suene como una persona, pon el ritmo en 1.':'')
        :(p.indica===false?'El modelo de voz de tu cuenta no entiende la indicación de calma: solo la sujeto y le quito las exclamaciones. ':'')
          +(deprisa?'Para que suene calmada, baja también el ritmo a 1 o menos.':'');
    calma.hidden=!calma.textContent;
  };
  for(const [valor,dicho,como] of [['natural','natural','Como una persona: duda un instante, hace pausas y se ríe bajito'],
      ['','tal cual','La voz sin ninguna indicación'],['tranquila','tranquila','Más sujeta y sin exclamaciones'],
      ['suave','suave','En voz baja']]){
    const b=document.createElement('button');
    b.type='button';b.textContent=dicho;b.title=como;
    b.onclick=async()=>{
      try{estado=await dame('voz_tono',{tono:valor});avisado='';aviso();pintaEstado()}
      catch(e){fallo(e)}
      pintaTono();
    };
    botonesTono.push([valor,b]);
    tonos.append(b);
  }
  pintaTono();
  // Una voz recién diseñada o añadida en ElevenLabs: se vuelve a pedir la lista sin cerrar LIV.
  const nuevas=document.createElement('button');
  nuevas.type='button';nuevas.textContent='buscar voces nuevas';
  nuevas.onclick=async()=>{
    nuevas.disabled=true;
    try{vocesPro=(await dame('voz_voces')).voces;llena(vocesPro)}
    catch(e){fallo(e)}
    finally{nuevas.disabled=false}
  };
  const quita=document.createElement('button');
  quita.type='button';quita.textContent='quitar voz profesional';
  quita.onclick=async()=>{
    try{estado=await dame('voz_quita');vocesPro=null;avisado='';aviso();pintaEstado();pideModo()}
    catch(e){fallo(e)}
  };
  const cuenta=document.createElement('p');
  cuenta.className='consumo';
  cuenta.textContent='Mirando lo que llevas gastado…';
  consumoVoz().then(c=>{
    cuenta.textContent=c?'Llevas gastados '+consumoDicho(c)+'.':'No puedo ver lo que llevas gastado: '+consumoFallo;
  });
  // La voz de LIV: si esta cuenta no ha podido usarla, o si gasta más créditos de lo normal.
  const casa=pro.casa||{};
  const notaCasa=document.createElement('p');
  notaCasa.className='casanota';
  notaCasa.textContent=casa.fuera
    ?'La voz de LIV ('+casa.nombre+') no se ha podido usar con tu cuenta de ElevenLabs y hablo con '+pro.nombre
      +'. Motivo: '+casa.fuera+' Si la eliges en la lista, la vuelvo a probar.'
    :casa.puesta&&casa.recargo>1
      ?'Esta voz gasta '+String(casa.recargo).replace('.',',')+' veces los créditos normales: es un recargo que le pone su dueña en ElevenLabs.'
      :'';
  notaCasa.hidden=!notaCasa.textContent;
  caja.append(lista,notaCasa,tonos,calma,prueba,nuevas,quita,cuenta);
}

// ───── La voz de LIV ─────────────────────
function despierta(){
  try{
    if(!salida&&window.AudioContext)salida=new AudioContext();
    if(salida&&salida.state==='suspended')salida.resume().catch(()=>{});
  }catch(e){salida=null}
}
// Cuánto suena lo que se reproduce, para mover la boca con la voz de verdad.
function nivelDe(sonido){
  try{
    if(!salida||salida.state!=='running')return null;
    const fuente=salida.createMediaElementSource(sonido), oido=salida.createAnalyser();
    oido.fftSize=512;
    fuente.connect(oido);oido.connect(salida.destination);
    const datos=new Float32Array(oido.fftSize);
    return ()=>{
      oido.getFloatTimeDomainData(datos);
      let s=0;
      for(const x of datos)s+=x*x;
      return Math.min(1,Math.sqrt(s/datos.length)*4.5);
    };
  }catch(e){return null}
}
const ritmo=()=>.2+Math.random()*.42;
// A qué ritmo hablo: 1 es la voz tal cual sale. De partida algo más, que al
// natural las voces sintéticas suenan a lectura y no a conversación.
const VELOCIDAD=1.15;
const velocidad=()=>{const v=Number(estado&&estado.velocidad);return v>=.5&&v<=2?v:VELOCIDAD};
// Decir algo en alto con la voz que esté puesta: la profesional o la del PC si
// están, y si no (o si fallan) la del navegador.
async function diEnAlto(texto){
  let audio=null;
  if(proActiva()||((estado.modo==='local'||vozMiaPuesta())&&estado.voz.viva)){
    try{audio=await (await pide('di',{texto})).blob()}catch(e){}
  }
  if(callada)return;
  if(audio)await suena(audio);else await vozSistema(texto);
}
function suena(blob){
  return new Promise(resuelve=>{
    const url=URL.createObjectURL(blob), sonido=new Audio(url);
    // Más deprisa sin subir el tono: sirve igual para la voz del PC y la profesional.
    try{sonido.preservesPitch=true;sonido.defaultPlaybackRate=velocidad();sonido.playbackRate=velocidad()}catch(e){}
    sonando=sonido;
    pon('respondiendo');
    const mide=nivelDe(sonido);
    const late=setInterval(()=>LivCara.voz(mide?mide():ritmo()),mide?33:90);
    let hecho=false;
    const fin=()=>{
      if(hecho)return;
      hecho=true;
      clearInterval(late);LivCara.voz(0);
      URL.revokeObjectURL(url);
      if(sonando===sonido)sonando=null;
      resuelve();
    };
    sonido.onended=fin;sonido.onerror=fin;
    // Callarla es pausar, y pausar no avisa del final: sin esto el turno se queda colgado.
    sonido.onpause=()=>{if(callada)fin()};
    sonido.play().catch(fin);
  });
}
// Cada frase se pide en cuanto está lista y suena en su orden.
function encola(traeBlob){
  const blob=traeBlob().catch(()=>null);
  pista=pista.then(async()=>{
    if(callada)return;
    const b=await blob;
    if(b&&!callada)await suena(b);
  });
}
// Las voces de Windows llegan un rato después de pedirlas: la primera vez la
// lista viene vacía. Se piden al abrir, y quien las necesita las espera un poco.
// Antes, con la lista vacía, se quedaba callada sin decir nada.
let vocesWin=[];
function traeVoces(){
  if(!window.speechSynthesis)return;
  const hay=speechSynthesis.getVoices();
  if(hay&&hay.length)vocesWin=Array.from(hay);
}
// Las voces llegan un poco después de abrir: cuando llegan, se enseña cuál se usa.
if(window.speechSynthesis){traeVoces();speechSynthesis.onvoiceschanged=()=>{traeVoces();if(estado)lecturas()}}
// Con qué voz habla la ventana, dicho para que se entienda: su nombre, su idioma,
// y si es de las naturales en línea o la de Windows de siempre.
function etiqueta(v){
  const nombre=String(v.name||'voz sin nombre').replace(/^(Microsoft|Google)\s+/i,'').replace(/\s+-\s+.*$/,'').replace(/\s*Online\s*/i,' ').replace(/\s+/g,' ').trim();
  const clase=/natural/i.test(v.name||'')?'natural, en línea':v.localService===false?'en línea':'de Windows';
  return nombre+' · '+v.lang+' · '+clase;
}
// Las voces en español de este navegador, la que mejor encaja primero.
const vocesEnEspanol=()=>vocesWin.filter(v=>vale(v)>0).sort((a,b)=>vale(b)-vale(a));
// Con cuál se habla: la que la persona eligió, si este PC la tiene y suena; si
// no, la que mejor encaja; y si no hay ninguna en español, la que haya.
function mejorVoz(){
  const pedida=estado&&estado.voz_navegador;
  const suya=pedida?vocesWin.find(v=>v.name===pedida&&!vocesRotas.has(v.name)):null;
  return suya||vocesEnEspanol()[0]||vocesWin.find(v=>!vocesRotas.has(v.name))||null;
}
function vozDicha(){
  const v=mejorVoz();
  return v&&v.name?etiqueta(v):'';
}
// Cuánto vale una voz para LIV. Las «Natural» de Edge suenan como una persona
// y corren en línea, sin cargar el PC: van primero. Luego, que sea de mujer y de
// un español neutro. La voz de siempre de Windows (Helena, Sabina) es la robótica.
const MUJERES=/dalia|paloma|elvira|salome|ximena|catalina|elena|camila|karla|lorena|marta|sabina|helena|laura|monica|paulina/i;
function vale(v){
  if(!/^es/i.test(v.lang))return 0;
  if(vocesRotas.has(v.name))return -1;
  let n=10;
  if(/natural/i.test(v.name))n+=100;
  if(v.localService===false||/online/i.test(v.name))n+=40;
  if(/^es[-_](MX|US|419|CO)/i.test(v.lang))n+=20;
  if(MUJERES.test(v.name))n+=8;
  return n;
}
const vocesRotas=new Set();
let vocesEsperadas=false;
async function vozDeWindows(){
  // Las voces tardan en aparecer al abrir: se las espera una vez, no en cada frase.
  if(!vocesWin.length&&!vocesEsperadas){
    vocesEsperadas=true;
    for(let n=0;n<15&&!vocesWin.length;n++){await new Promise(r=>setTimeout(r,100));traeVoces()}
  }
  // En español si la hay; si no, la que haya: peor acento, pero muda no.
  return mejorVoz();
}
let sinVocesDicho=false;
async function vozSistema(texto){
  const voz=await vozDeWindows();
  if(!voz){
    if(!sinVocesDicho){sinVocesDicho=true;aviso('Este navegador no tiene ninguna voz instalada, así que no puedo hablar en voz alta. Lo que digo está escrito arriba.',true)}
    return;
  }
  if(callada)return;
  const sono=await suenaCon(voz,texto);
  if(sono||callada)return;
  // Esa voz no suena en este PC: se aparta y se prueba con la siguiente, una vez por voz.
  vocesRotas.add(voz.name);
  if(vocesWin.some(v=>!vocesRotas.has(v.name)))return vozSistema(texto);
  if(!sinVocesDicho){sinVocesDicho=true;aviso('Ninguna voz de este PC consigue sonar. Lo que digo está escrito arriba.',true)}
}
// Dice un texto con una voz concreta del navegador. Resuelve con si sonó.
function suenaCon(voz,texto){
  return new Promise(resuelve=>{
    let u;
    // Si el navegador no acepta esa voz, no ha sonado: se dice, no se cuelga.
    // «LIV» en mayúsculas, una voz de Windows lo deletrea o lo lee como el número romano: se le da «Liv».
    try{u=new SpeechSynthesisUtterance(texto.replace(/\bLIV\b/g,'Liv').slice(0,3000));u.voice=voz;u.lang=voz.lang;u.rate=velocidad()}
    catch(e){resuelve(false);return}
    pon('respondiendo');
    const late=setInterval(()=>LivCara.voz(ritmo()),90);
    let hecho=false, empezo=false;
    function fin(bien){
      if(hecho)return;
      hecho=true;
      clearTimeout(arranque);clearTimeout(rescate);clearInterval(late);LivCara.voz(0);
      resuelve(bien);
    }
    // Una voz que no ha empezado a sonar en seis segundos no va a sonar: antes
    // se esperaba hasta minuto y medio por cada frase, con LIV parada.
    const arranque=setTimeout(()=>{if(!empezo){try{speechSynthesis.cancel()}catch(e){}fin(false)}},ARRANCA);
    const rescate=setTimeout(()=>fin(true),Math.min(60000,4000+110*texto.length));
    u.onstart=()=>{empezo=true};
    u.onboundary=()=>{empezo=true};
    u.onend=()=>fin(true);
    u.onerror=e=>fin(e&&(e.error==='interrupted'||e.error==='canceled'));
    try{speechSynthesis.resume()}catch(e){}       // a veces se queda en pausa y no suena
    try{speechSynthesis.speak(u)}catch(e){fin(false)}
  });
}
const ARRANCA=window.LIV_ARRANCA||6000;
function calla(){
  callada=true;
  if(window.speechSynthesis)speechSynthesis.cancel();
  if(sonando){try{sonando.pause()}catch(e){}}
  pide('calla').catch(()=>{});
}

// ───── Lo que va pasando en un turno ─────────────────────
function pasa(ev){
  switch(ev.t){
    case 'oido': di(ev.d,'pides'); pon('pensando'); break;
    case 'nada': break;                                   // no se oyó nada: se sigue escuchando
    case 'texto':
      if(!parrafo)parrafo=di('','dice');
      parrafo.textContent+=ev.d;
      acompana(parrafo.textContent);
      // Una respuesta que no cabe entera bajo ella es para leerla: se hace a un lado y deja sitio.
      // Y si es de verdad larga, la letra baja a tamaño de lectura.
      if(parrafo.textContent.length>LARGA||parrafo.offsetHeight>$('hablado').clientHeight-48)document.body.classList.add('lee');
      if(parrafo.textContent.length>MUCHA)document.body.classList.add('mucha');
      $('hablado').scrollTop=$('hablado').scrollHeight;
      break;
    case 'sigue': parrafo=null; break;
    case 'accion': {
      ev=muevete(ev);
      const linea=di(ev.ve+(ev.ok?'':' · '+(ev.dice||'falló')),'hace');
      if(!ev.ok)linea.classList.add('falla');
      if(ev.sale)linea.classList.add('sale');
      if(ev.bandeja)miraLleva();                       // un correo se ha llevado lo que adjuntaste
      LivTablero.paso(ev);
      LivEscenas.paso(ev);                             // si el paso es de un tema, se enseña su panel
      parrafo=null;
      break;
    }
    case 'permiso': LivTablero.paso({ve:ev.ve,espera:true}); LivEscenas.paso(ev); permiso(ev); parrafo=null; break;
    case 'nota': di(ev.d,'hace').classList.add('falla'); parrafo=null; break;
    case 'voz': if(LivGraba.activa())break; encola(async()=>(await pide('voz',{n:ev.n})).blob()); break;
    case 'muda': if(ev.d)pista=pista.then(()=>callada?null:vozSistema(ev.d)); break;  // esa frase, con la voz de Windows
    case 'fallo':
      aviso(ev.d+(ev.codigo?' ['+ev.codigo+']':''),true);
      // Claude no acepta la clave guardada: se pide otra aquí mismo.
      if(ev.codigo==='CLAVE_MALA')pideLlave('Claude no acepta la clave guardada.');
      break;
    case 'fin': if(typeof ev.mes==='number')gasto(ev.mes); tiempos(ev); LivTablero.fin(ev); if(proActiva())consumoVoz(); break;
  }
}
function permiso(ev,alDecidir){
  const caja=document.createElement('div');
  caja.className='permiso';
  const que=document.createElement('p');
  que.textContent='LIV pide permiso · '+ev.ve;
  const si=document.createElement('button'), no=document.createElement('button');
  si.type=no.type='button';
  si.textContent='hazlo';no.textContent='déjalo';
  const partes=[que];
  if(ev.detalle){
    // La orden exacta, entera: lo que apruebas es lo que se ejecuta.
    const orden=document.createElement('pre');
    orden.textContent=ev.detalle;
    partes.push(orden);
  }
  let sueltaTira=()=>{};
  if(ev.bandeja){
    // Un correo: lo que tú adjuntas se ve aquí, vivo, y sale con él. Mientras sube un archivo no se puede aprobar.
    const tira=document.createElement('div');
    tira.className='lleva';
    partes.push(tira);
    sueltaTira=tiraLleva(tira,{en:'permiso',alPintar:()=>{si.disabled=subiendo>0}});
  }
  const decide=async quiere=>{
    if(!alDecidir&&ocupada){aviso('Espera a que termine lo que estoy haciendo.');return}
    if(quiere&&ev.bandeja&&subiendo){aviso('Espera a que termine de subir lo que adjuntas.');return}
    si.disabled=no.disabled=true;
    sueltaTira();
    caja.remove();
    LivTablero.paso({decide:quiere});
    if(alDecidir)await alDecidir(quiere);else await turno('permiso',{n:ev.n,si:quiere});
  };
  si.onclick=()=>decide(true);
  no.onclick=()=>decide(false);
  caja.append(...partes,si,no);
  $('hablado').append(caja);
  $('hablado').scrollTop=$('hablado').scrollHeight;
}

// Un turno entero: mandar, leer lo que pasa, y esperar a que acabe de hablar.
async function turno(ruta,cuerpo,audio=false){
  if(ocupada||cerrada)return;
  // Grabando una reunión se le puede escribir, pero contesta por escrito: su voz saldría en la grabación.
  ocupada=true;callada=LivGraba.activa();parrafo=null;
  document.body.classList.remove('lee');document.body.classList.remove('mucha');
  despierta();
  aviso();
  pon(audio?'entendiendo':'pensando');
  try{
    await fluye(ruta,cuerpo,audio);
    await pista;
  }catch(e){fallo(e)}
  finally{
    ocupada=false;
    if(!viva)pon('reposo');
    // Tras un turno ya se sabe con qué corre la voz y el oído: se enseña, y se avisa si va mal.
    dame('estado').then(e=>{estado=e;lecturas();lentitud();miraCasa()}).catch(()=>{});
  }
}

// ───── Conversar hablando ─────────────────────
// En línea se oye con el reconocimiento de voz del navegador: no carga el PC.
// Si ese servicio no responde y este PC tiene su propio oído, se sigue con él.
let sinDictado=false;
const enLinea=()=>estado.modo==='linea'&&LivOido.dictable&&!sinDictado;
const IDIOMA=/^es/i.test(navigator.language||'')?navigator.language:'es-ES';
async function conversaEnLinea(){
  viva=true;
  let callada_desde=performance.now();
  try{
    while(viva&&enLinea()){
      if(ocupada){await new Promise(r=>setTimeout(r,120));callada_desde=performance.now();continue}
      pon('escuchando');
      let texto;
      try{
        texto=await LivOido.dicta(()=>viva&&!ocupada,oyeNivel,
          medio=>{$('dicho').placeholder=medio||'habla, o escribe'},IDIOMA);
      }catch(e){
        $('dicho').placeholder='habla, o escribe';
        if(e.codigo==='DICTADO'&&estado.oido.listo){
          // El servicio en línea no va: se sigue con el oído de este PC, sin colgar.
          sinDictado=true;
          aviso(e.message+' Te escucho con el oído de este PC.',true);
          viva=false;
          return conversa();
        }
        fallo(Error(e.message+(e.codigo==='DICTADO'?' Puedes escribirme, o elegir «en este PC» con el botón «voz».':'')));
        break;
      }
      $('dicho').placeholder='habla, o escribe';
      if(!viva)break;
      if(!texto){
        // Dos minutos sin oír nada: cuelga sola, para no dejar el micrófono abierto.
        if(!ocupada&&performance.now()-callada_desde>=SILENCIOS*20000){di('micrófono cerrado por silencio','hace');break}
        continue;
      }
      di(texto,'pides');
      await turno('turno',{texto});
      callada_desde=performance.now();
    }
  }catch(e){fallo(e)}
  viva=false;
  LivOido.suelta_dictado();
  pon('reposo');
}
async function conversa(){
  if(viva||cerrada)return;
  if(LivGraba.activa()){aviso('Estoy grabando la reunión: hasta que la termines no escucho órdenes. Puedes escribirme.');return}
  despierta();
  if(!estado.modo){pideModo();return}
  if(esFluida())return conversaFluida();
  if(enLinea())return conversaEnLinea();
  if(estado.modo==='linea'&&!estado.oido.listo){
    // Ni el servicio en línea ni un oído en este PC: no hay con qué escuchar.
    aviso('El reconocimiento de voz en línea no está disponible en esta ventana. Puedes escribirme, o elegir «en este PC» con el botón «voz».',true);
    return;
  }
  try{await LivOido.abre()}
  catch(e){fallo(e);return}
  viva=true;
  let vacios=0;
  try{
    while(viva){
      // Mientras contesta no escucha: si no, se oiría a sí misma.
      if(ocupada){await new Promise(r=>setTimeout(r,120));continue}
      pon('escuchando');
      const clip=await LivOido.escucha(()=>viva&&!ocupada,oyeNivel);
      if(!viva)break;
      if(!clip){
        // Dos minutos sin oír nada: cuelga sola, para no dejar el micrófono abierto.
        if(!ocupada&&++vacios>=SILENCIOS){di('micrófono cerrado por silencio','hace');break}
        continue;
      }
      vacios=0;
      await turno('turno',clip,true);
    }
  }catch(e){fallo(e)}
  viva=false;
  LivOido.suelta();
  pon('reposo');
}
// ───── La conversación fluida (ElevenLabs Agents) ─────────────────────
// El oído, los turnos y la interrupción los pone el servicio de ElevenLabs, con su
// librería oficial. Aquí se le da el pase, se mueve la cara y se le prestan las manos:
// cuando el agente quiere hacer algo en el PC, se lo pide a esta ventana.
let sesion=null, abriendo=false, bocaReloj=null, ultimoDicho=null, ultimoTuyo='';
let dicen=false;                 // lo que la librería dice de quién habla ahora: true si es ella
// La conexión directa (WebRTC) es la rápida. Hay redes que no la dejan pasar: ahí se sigue
// por la otra vía (WebSocket), y ya no se vuelve a intentar la directa mientras dure la ventana.
let sinDirecta=false;
const NOTA='[Nota de LIV';
// ───── Cortarla a media frase ─────────────────────
// Con altavoces el micrófono oye también su voz, y a ElevenLabs le cuesta oírte encima.
// Por eso, en cuanto se nota tu voz mientras suena la suya, se le baja: se te oye limpio y
// ElevenLabs la corta. Si nadie la corta era ruido: se le sube y hace falta más para la próxima;
// a la tercera en falso seguida ya no se intenta más en esta ventana.
// Y a mano se la calla siempre: Esc, un clic en la cara o la tecla de llamada.
// Cuándo «suena» lo dice el sonido que sale, no la librería: en la vía directa su «está
// hablando» cambia en cada pausa y también cuando hablas tú más alto que ella.
const BAJA=.15, BAJA_DURA=1500, BAJA_DESCANSO=1200, CALIENTA=6, SUENA=.02, COLA=400, EN_FALSO=3;
// Recién cortada ya no suena, pero la medida de su sonido tarda un segundo en caer (viene
// suavizada): durante este rato no se la da por sonando, o tu voz, que sigue, contaría como
// dicha encima de la suya. Si vuelve a hablar antes, la librería lo dice y se acaba la espera.
const CORTADA=1200;
// Para la boca hace falta saber cuándo calla de verdad, y esa medida no lo dice: viene tan
// suavizada que casi no baja entre frases y tarda un segundo en apagarse al acabar. Lo que sí
// se le nota es la caída: cuando ya no suena nada, baja en cada lectura un paso fijo, de al
// menos CAE de lo más alto que ha sonado; y por debajo de APAGADA de eso ya solo queda el
// final de la caída. En esos dos casos no es su voz, y la boca se cierra. La cara deja de
// hablar cuando lleva SIGUE sin su voz: lo bastante para no dejarlo en cada pausa entre
// frases, y mucho menos que el segundo largo que tarda la medida en apagarse.
const CAE=.035, APAGADA=.35, SIGUE=700;
const fino={margen:.10,falsas:0};               // lo aprendido de este micrófono; dura lo que la ventana
const nuevaMarcha=via=>({via,cortes:0,manos:0,bajadas:0,falsas:0,fondo:0,pico:0,vad:0,
  baja:'',desde:0,seguidas:0,calienta:CALIENTA,descanso:0,sono:-1e9,mide:false,suelo:1,calla:0,tope:0,antes:0,voz:-1e9});
const ellaSuena=()=>!!marcha&&!marcha.baja&&performance.now()>=marcha.calla&&performance.now()-marcha.sono<COLA;
function vuelveVoz(){
  if(!marcha||!marcha.baja)return;
  marcha.baja='';
  try{if(sesion)sesion.setVolume({volume:1})}catch(e){}
  if(etapa!=='reposo')$('estado').textContent=rotulo(etapa);
}
function bajaVoz(por){             // por: 'mano', 'nivel' (tu voz en el micrófono) o 'vad' (ElevenLabs oye una voz)
  const m=marcha;
  if(!sesion||!m)return false;
  if(m.baja==='mano'||(m.baja&&por!=='mano'))return true;
  if(por==='mano')m.manos++;else m.bajadas++;
  m.baja=por;m.desde=performance.now();m.seguidas=0;
  try{sesion.setVolume({volume:por==='mano'?0:BAJA})}catch(e){}
  $('estado').textContent=rotulo(etapa);
  return true;
}
// Cada 50 ms con la conversación abierta: mueve la boca y mira si se te oye encima de ella.
function oyeLaConversacion(){
  const m=marcha;
  if(!sesion||!m)return;
  let sale=0, entra=0;
  try{sale=Number(sesion.getOutputVolume())||0;entra=Number(sesion.getInputVolume())||0}catch(e){}
  const ahora=performance.now();
  if(sale>SUENA)m.mide=true;
  if(m.mide)m.suelo=Math.min(m.suelo,sale);             // a cuánto baja cuando calla: todo esto cuenta con que sea a cero
  m.tope=Math.max(sale,m.tope*.995);
  const viva=sale>SUENA&&m.antes-sale<=CAE*m.tope&&sale>=APAGADA*m.tope;      // suena su voz, no su cola
  m.antes=sale;
  // Hay equipos donde la librería no consigue medir lo que suena y da siempre cero. Mientras
  // no haya llegado ninguna medida en esta conversación, vale lo que la librería dice de quién habla.
  if(!m.baja&&ahora>=m.calla&&(sale>SUENA||(!m.mide&&dicen))){
    if(ahora-m.sono>=COLA){m.calienta=CALIENTA;m.seguidas=0}      // frase nueva: se mide otra vez el fondo
    m.sono=ahora;
  }
  // La cara dice lo que pasa de verdad: habla mientras su voz está viva, y te atiende cuando
  // calla o le bajas la voz.
  const libre=!m.baja&&ahora>=m.calla;
  if(libre&&m.mide&&viva)m.voz=ahora;
  const habla=libre&&(m.mide?ahora-m.voz<SIGUE:dicen);      // sin medida de su sonido, lo que diga la librería
  if(habla&&etapa!=='respondiendo')pon('respondiendo');
  else if(!habla&&etapa==='respondiendo')pon('escuchando');
  // La boca y el aro, con el sonido de verdad: el suyo al hablar (nada mientras se apaga), el
  // tuyo al escuchar. Sin medida de su sonido, la boca lleva un compás.
  LivCara.voz(habla?(m.mide?(viva?Math.min(1,sale*2.6):0):ritmo()):Math.min(1,entra*2.6));
  LivTablero.micro(Math.min(1,entra*2.6));
  if(m.baja){
    if(m.baja!=='mano'&&ahora-m.desde>BAJA_DURA){
      // Le bajé la voz y nadie la cortó: era ruido, o su propio eco.
      m.falsas++;fino.falsas++;fino.margen=Math.min(.4,fino.margen+.06);
      m.descanso=ahora+BAJA_DESCANSO;
      vuelveVoz();
    }
    return;
  }
  if(!habla)return;
  if(entra>m.pico)m.pico=entra;
  if(m.calienta>0||ahora<m.descanso){
    // Al empezar cada frase se aprende cuánto suena el micrófono con solo su voz.
    m.fondo=m.calienta===CALIENTA?entra:m.fondo*.8+entra*.2;
    if(m.calienta>0)m.calienta--;
    m.seguidas=0;
    return;
  }
  if(entra>Math.max(.12,m.fondo+fino.margen)){
    if(++m.seguidas>=3&&fino.falsas<EN_FALSO)bajaVoz('nivel');
  }else{
    m.seguidas=0;
    m.fondo=m.fondo*.92+entra*.08;
  }
}
function callaYa(){                 // el gesto de callarla, en cualquier modo
  if(sesion)return (etapa==='respondiendo'||ellaSuena()||dicen)&&bajaVoz('mano');
  if(etapa!=='respondiendo')return false;
  calla();
  return true;
}
function cargaAgentes(){
  if(window.ElevenLabsAgents)return Promise.resolve(window.ElevenLabsAgents);
  return new Promise((si,no)=>{
    const guion=document.createElement('script');
    guion.src='/elevenlabs.js';
    guion.onload=()=>window.ElevenLabsAgents?si(window.ElevenLabsAgents):no(Error('La librería de ElevenLabs no se ha cargado bien.'));
    guion.onerror=()=>no(Error('No se ha podido cargar la librería de ElevenLabs. Cierra LIV y vuelve a abrirla.'));
    document.head.append(guion);
  });
}
function hechoFluido(r){
  if(r.bandeja)miraLleva();                            // un correo se ha llevado lo que adjuntaste
  LivTablero.paso(r);
  LivEscenas.paso(r);
  const linea=di(r.ve+(r.ok?'':' · '+(r.dice||'falló')),'hace');
  if(!r.ok)linea.classList.add('falla');
  if(r.sale)linea.classList.add('sale');
}
// Lo que el agente pide hacer. Devuelve lo que se le cuenta de vuelta.
function manoFluida(nombre){
  return async args=>{
    let r;
    try{r=await dame('fluida_mano',{nombre,args:args||{}})}
    catch(e){di(nombre+' · '+e.message,'hace').classList.add('falla');return 'Ha fallado: '+e.message}
    if(r.permiso){
      // No se hace: espera tu clic con la orden a la vista. Al decidir, se le cuenta al agente.
      LivTablero.paso({ve:r.ve,espera:true});
      LivEscenas.paso(r);
      // En un programa puede pedir varios cambios de una vez: cada uno, su caja y su clic.
      for(const o of [r,...(r.otros||[])])permiso({ve:o.ve,detalle:o.detalle,bandeja:o.bandeja},async quiere=>{
        let d;
        try{d=await dame('fluida_decide',{n:o.permiso,si:quiere})}catch(e){fallo(e);return}
        hechoFluido(d);
        if(sesion&&d.nota){try{sesion.sendUserMessage(d.nota)}catch(e){}}
      });
      return r.dice;
    }
    r=muevete(r);
    hechoFluido(r);
    return r.ok?r.dice:'Ha fallado: '+r.dice;
  };
}
function falloFluido(e){
  const nombre=e&&e.name||'', dicho=(e&&e.message)||String(e);
  if(nombre==='NotAllowedError'||nombre==='SecurityError')
    aviso('No tengo permiso para usar el micrófono. Dáselo a esta ventana en el candado de la barra de direcciones.',true);
  else if(nombre==='NotFoundError')aviso('No encuentro ningún micrófono en este PC.',true);
  // Lo que dice LIV ya viene explicado; lo que dice la librería llega en inglés: se dice de dónde viene.
  else aviso(e&&e.codigo?dicho:'No he podido abrir la conversación con ElevenLabs: '+dicho+'. Pulsa el micrófono para reintentarlo.',true);
  // La clave no vale o le falta permiso para Agents: se enseña dónde ponerla.
  if(e&&/^(CLAVE_VOZ|FLUIDA_SIN_CLAVE)/.test(e.codigo||''))pideModo();
}
// ElevenLabs tarda unos segundos en apuntar una conversación recién colgada: se le
// pregunta unas pocas veces y, si no llega, se dice al menos lo que duró.
const CUENTA_ESPERAS=[2000,4000,8000,14000];
// De qué es el gasto: los minutos de línea y el modelo que piensa van aparte. Y si habló sin
// que le dijeras nada, se dice: rompe el silencio, que casi no se cobra, y es gasto que sobra.
function gastoFluido(c){
  let dicho='';
  if(c.linea!=null&&c.modelo!=null)dicho+=' · '+miles(c.linea)+' la línea y '+miles(c.modelo)+' el modelo';
  if(c.sola>0)dicho+=' · habló '+c.sola+(c.sola===1?' vez':' veces')+' sin que le dijeras nada';
  return dicho;
}
async function cuentaFluida(cual,segundos){
  let dicha=null;
  if(/^conv_[A-Za-z0-9]+$/.test(cual||''))for(const espera of CUENTA_ESPERAS){
    await new Promise(r=>setTimeout(r,espera));
    if(cerrada)return;
    try{
      const c=await dame('fluida_cuenta',{conversacion:cual});
      if(c.lista){dicha=c;break}
    }catch(e){break}
  }
  if(cerrada)return;
  const duro=dicha&&dicha.segundos?dicha.segundos:segundos;
  if(duro>0||dicha)di('conversación de '+dura(duro)
    +(dicha&&dicha.creditos!=null?' · '+miles(dicha.creditos)+' créditos de ElevenLabs':'')
    +(dicha&&dicha.usd?' ('+dicha.usd.toFixed(2).replace('.',',')+' $)':'')
    +(dicha?gastoFluido(dicha):'')
    +(dicha?'':' · ElevenLabs aún no ha dicho lo que costó'),'hace');
  consumoVoz(true);
}
let empezoFluida=null;
function cuelgaFluida(como){
  const estaba=viva||!!sesion;
  let cual='';
  try{cual=String(sesion&&sesion.getId&&sesion.getId()||'')}catch(e){}
  viva=false;sesion=null;ultimoDicho=null;dicen=false;
  clearInterval(bocaReloj);bocaReloj=null;
  if(!estaba)return;
  pon('reposo');
  if(como&&como.reason==='error')aviso('La conversación se ha cortado: '+(como.message||'se perdió la conexión')+'. Pulsa el micrófono para seguir.',true);
  else if(como&&como.reason==='agent')di('conversación cerrada · pulsa el micrófono para seguir','hace');
  dame('estado').then(e=>{estado=e;lecturas()}).catch(()=>{});
  if(empezoFluida!==null){
    const segundos=Math.round((performance.now()-empezoFluida)/1000), m=marcha, dos=n=>Math.round(n*100)/100;
    empezoFluida=null;marcha=null;
    // Para no adivinar: por dónde fue, cuántas veces la cortaste y cuánto se oía el micrófono mientras hablaba.
    if(m)dame('fluida_apunta',{conversacion:cual,via:m.via,segundos,cortes:m.cortes,manos:m.manos,bajadas:m.bajadas,
      falsas:m.falsas,fondo:dos(m.fondo),pico:dos(m.pico),vad:dos(m.vad),mide:m.mide,suelo:m.mide?dos(m.suelo):0}).catch(()=>{});
    cuentaFluida(cual,segundos);
  }
}
async function conversaFluida(){
  if(viva||abriendo||cerrada)return;
  if(ocupada){aviso('Espera a que termine lo que estoy haciendo.');return}
  if(!estado.fluida.clave){
    aviso('Para la conversación fluida falta tu clave de ElevenLabs. Ponla en «voz profesional».',true);
    pideModo();
    return;
  }
  abriendo=true;
  aviso();
  pon('entendiendo');
  $('estado').textContent=estado.fluida.lista?'conectando':'preparando la conversación';
  try{
    // El servidor deja el agente al día en ElevenLabs (la primera vez tarda unos segundos) y da el pase.
    const dado=await dame('fluida_pase',sinDirecta?{via:'websocket'}:{});
    // El agente no ha podido hablar con la voz de LIV y se le ha puesto la de reserva: se dice.
    if(dado.voz_cambio){try{estado=await dame('estado');lecturas()}catch(e){}miraCasa()}
    const libreria=await cargaAgentes();
    if(dado.fuera&&dado.fuera.length)di('en la conversación fluida no puedo usar: '+dado.fuera.join(', '),'hace');
    const con=via=>libreria.Conversation.startSession({
      ...(via.firmada?{signedUrl:via.firmada,connectionType:'websocket'}:{conversationToken:via.pase,connectionType:'webrtc'}),
      clientTools:Object.fromEntries(dado.manos.map(n=>[n,manoFluida(n)])),
      // El audio de la librería se sirve desde aquí: la ventana no ejecuta código de fuera.
      workletPaths:{rawAudioProcessor:'/elevenlabs-entra.js',audioConcatProcessor:'/elevenlabs-sale.js'},
      onDisconnect:como=>cuelgaFluida(como),
      onError:dicho=>aviso('ElevenLabs: '+dicho,true),
      onModeChange:({mode})=>{
        dicen=mode==='speaking';
        if(dicen&&marcha)marcha.calla=0;                // vuelve a hablar: lo de «recién cortada» se acabó
        // Con su sonido medido manda el sonido (lo lleva el reloj de la conversación); sin él, esto.
        if(sesion&&!(marcha&&(marcha.mide||marcha.baja)))pon(dicen?'respondiendo':'escuchando');
      },
      // La cortó ElevenLabs: te oyó. Su voz vuelve a su sitio para lo siguiente que diga.
      onInterruption:()=>{
        if(!marcha)return;
        marcha.cortes++;
        if(marcha.baja&&marcha.baja!=='mano')fino.falsas=0;         // bajarle la voz sirvió
        vuelveVoz();
        marcha.calla=performance.now()+CORTADA;dicen=false;         // la han cortado: ya no suena
        if(etapa==='respondiendo')pon('escuchando');
      },
      // Lo que ElevenLabs cree que oye: si mientras ella suena oye una voz, se le baja la suya.
      onVadScore:v=>{
        const m=marcha, nota=Number(v&&v.vadScore)||0;
        if(!m||!ellaSuena())return;
        if(nota>m.vad)m.vad=nota;
        if(nota>=.6&&fino.falsas<EN_FALSO&&m.calienta<=0&&performance.now()>=m.descanso)bajaVoz('vad');
      },
      onMessage:m=>{
        const crudo=String(m&&m.message||'').trim();
        if(!crudo||crudo.startsWith(NOTA))return;
        const suyo=(m.role||m.source)==='user';
        const texto=suyo?crudo:sinMarcas(crudo);        // lo que ella escribe para su voz no se lee
        // Te entendió con su voz bajada: cuenta como haberla cortado, aunque ElevenLabs no lo llame así.
        if(suyo&&marcha&&marcha.baja){marcha.cortes++;if(marcha.baja!=='mano')fino.falsas=0}
        vuelveVoz();                                    // te entendió, o empieza a decir otra cosa
        if(!texto)return;                               // solo una risa o un tono: nada que escribir
        const linea=di(texto,suyo?'pides':'dice');
        ultimoDicho=suyo?null:linea;
        // Al diario de lo hablado, para que otro día se acuerde también de esto.
        if(suyo)ultimoTuyo=texto;
        else{dame('fluida_dicho',{pides:ultimoTuyo,dice:texto}).catch(()=>{});ultimoTuyo=''}
      },
      // La cortaste a media frase: se deja escrito solo lo que llegó a decir.
      onAgentResponseCorrection:c=>{
        if(ultimoDicho&&c&&c.corrected_agent_response)
          ultimoDicho.textContent=sinMarcas(c.corrected_agent_response).replace(/[\s.…]+$/,'')+'…';
      },
      onUnhandledClientToolCall:c=>di(((c&&c.tool_name)||'?')+' · no sé hacer eso','hace').classList.add('falla'),
    });
    let abierta, via='directa';
    try{abierta=await con(dado);if(dado.firmada)via='otra'}
    catch(e){
      // Sin micrófono no hay vía que valga, y lo que dice LIV ya viene explicado: eso no se reintenta.
      if(dado.firmada||(e&&e.codigo)||/^(NotAllowedError|NotFoundError|SecurityError)$/.test((e&&e.name)||''))throw e;
      sinDirecta=true;
      $('estado').textContent='conectando por otra vía';
      abierta=await con(await dame('fluida_pase',{via:'websocket'}));
      via='otra';
      di('por esta red no pasa la conexión directa: sigo por la otra vía','hace');
    }
    if(cerrada){try{abierta.endSession()}catch(e){}return}
    sesion=abierta;viva=true;empezoFluida=performance.now();marcha=nuevaMarcha(via);
    if(dado.nota){try{sesion.sendContextualUpdate(dado.nota)}catch(e){}}
    if(lleva.nota){try{sesion.sendContextualUpdate(lleva.nota)}catch(e){}}    // lo que ya tenías puesto para adjuntar
    pon('escuchando');
    bocaReloj=setInterval(oyeLaConversacion,50);
  }catch(e){
    cuelgaFluida();
    pon('reposo');
    falloFluido(e);
  }finally{abriendo=false}
}
// El modelo que piensa en la conversación fluida: lo pone ElevenLabs, de entre los suyos.
function cerebroDeFluida(caja){
  const texto=document.createElement('p');
  const fuerte=document.createElement('b');
  fuerte.textContent='Quién piensa en la conversación fluida.';
  texto.append(fuerte,' Un Claude servido por ElevenLabs y cobrado de tus créditos de ElevenLabs, aparte de los minutos '
    +'de línea; no con tu clave de Claude. El rápido contesta antes y casi no gasta. Los otros razonan mejor, pero tardan '
    +'más y, por cada respuesta, Sonnet cuesta unas 20 veces más y Opus unas 40: con ellos el modelo puede costar más '
    +'que la propia línea. Vale desde la próxima conversación.');
  caja.append(texto);
  for(const c of estado.fluida.cerebros||[]){
    const b=document.createElement('button');
    b.type='button';b.textContent=c.nombre+(estado.fluida.cerebro===c.id?' ✓':'');
    b.onclick=async()=>{
      try{estado=await dame('fluida_cerebro',{cerebro:c.id})}catch(e){fallo(e);return}
      lecturas();
      pideModo();
    };
    caja.append(b);
  }
}
function cuelga(){
  if(sesion){
    // La conversación fluida se cierra en ElevenLabs: deja de contar minutos.
    const abierta=sesion;
    cuelgaFluida({reason:'user'});
    try{Promise.resolve(abierta.endSession()).catch(()=>{})}catch(e){}
    return;
  }
  viva=false;
  LivOido.suelta_dictado();
  if(etapa==='respondiendo')calla();
}
$('mic').onclick=()=>{viva?cuelga():conversa()};
// Tocar la cara mientras habla la hace callar.
$('nucleo').onclick=()=>{callaYa()};
// Esc la calla; si no había nada que callar, vuelve con ella desde el panel que se esté viendo.
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!callaYa())LivEscenas.vuelve()});
document.addEventListener('dragover',sobreLaVentana);
document.addEventListener('dragleave',e=>{if(!e.relatedTarget)document.body.classList.remove('soltar')});
document.addEventListener('drop',sueltaEnLaVentana);

// ───── Conversar escribiendo ─────────────────────
$('barra').onsubmit=async e=>{
  e.preventDefault();
  const q=$('dicho').value.trim();
  if(!q||cerrada)return;
  if(sesion){
    // Con la conversación fluida abierta, lo escrito entra en ella como si lo hubieras dicho.
    $('dicho').value='';
    di(q,'pides');
    try{sesion.sendUserMessage(q)}catch(e){fallo(e)}
    return;
  }
  if(ocupada||abriendo){aviso('Espera a que termine lo que estoy haciendo.');return}
  $('dicho').value='';
  di(q,'pides');
  await turno('turno',{texto:q});
};

// ───── Cabecera ─────────────────────
$('modelo').onchange=async()=>{
  try{estado=await dame('modelo',{modelo:$('modelo').value});pintaEstado();
      di('modelo cambiado · conversación nueva','hace')}
  catch(e){fallo(e);if(estado)$('modelo').value=estado.modelo}
};
$('nueva').onclick=async()=>{
  try{await dame('nueva');$('hablado').replaceChildren();document.body.classList.remove('hablando');
      document.body.classList.remove('lee');document.body.classList.remove('mucha');LivTablero.orden('');
      LivEscenas.pon('ella');pideLlave()}
  catch(e){fallo(e)}
};
// Los formularios necesitan sitio: se abren con ella, no al lado de un panel.
$('clave').onclick=()=>{if(estado){LivEscenas.pon('ella');pideLlave('Cambiar la clave de Claude.')}};
$('correo').onclick=()=>{if(estado){LivEscenas.pon('ella');pideCorreo()}};
$('voz').onclick=()=>{if(estado){LivEscenas.pon('ella');pideModo()}};
$('salir').onclick=async()=>{
  if(cerrada)return;
  cuelga();calla();
  if(LivGraba.activa())await LivGraba.termina();           // lo grabado se guarda antes de cerrar
  try{await dame('salir')}catch(e){}
  cerrada=true;
  $('hablado').replaceChildren();
  di('LIV se ha cerrado. Ya puedes cerrar esta ventana.','dice');
  pon('reposo');
};

// ───── La tecla, los avisos y los encargos que acaban ─────────────────────
// Lo que LIV dice sin que le pregunten. Con la voz natural si está; si no está o
// falla, con la de Windows: un aviso mudo no avisa.
function anuncia(dicho){
  if(LivGraba.activa())return;             // en plena reunión se queda en la pantalla
  callada=false;
  pista=pista.then(async()=>{
    let audio=null;
    if(estado.voz.instalada){
      try{audio=await (await pide('di',{texto:dicho})).blob()}catch(e){}
    }
    if(callada)return;
    if(audio)await suena(audio);else await vozSistema(dicho);
  }).then(()=>{if(!viva&&!ocupada)pon('reposo')});
}
const ACABO={hecho:'He terminado un encargo: ',medias:'Un encargo se ha quedado a medias: ',
             tope:'He parado un encargo por el tope de gasto: ',fallo:'No he podido terminar un encargo: '};
// El permiso de micrófono que ve esta ventana. LIV lo deja concedido antes de abrirla; con el
// pulso se cuenta lo que el navegador dice de verdad, y así se sabe si lo ha respetado.
let micro='';
function miraMicro(){
  try{
    navigator.permissions.query({name:'microphone'}).then(p=>{
      micro=p.state;
      p.onchange=()=>{micro=p.state};
    },()=>{});
  }catch(e){}                                             // un navegador que no lo cuenta: no pasa nada
}
async function late(){
  if(cerrada)return;
  let d;
  try{d=await dame('pulso',micro?{mic:micro}:{})}catch(e){return}   // sin servidor se reintenta solo
  for(const a of d.avisos||[]){
    di(a.cita?'agenda':'aviso'+(a.tarde?' · era para '+a.tarde:''),'hace');
    di(a.texto,'dice');
    // Una cita de la agenda, en plena conversación fluida, la dice quien está hablando.
    if(a.cita&&sesion){try{sesion.sendUserMessage('[Nota de LIV, no de la persona: tiene una cita de su agenda. '+a.texto+' Díselo en una frase.]')}catch(err){}}
    else if(!ocupada)anuncia(a.cita?a.texto:'Aviso. '+a.texto);
    if(a.cita)vigila();
  }
  // Lo que hace sola: un archivo que llega a una carpeta vigilada, o una rutina que no ha podido saltar.
  for(const x of d.novedades||[]){
    di((x.clase==='vigila'?'vigilancia · ':x.clase==='reunion'?'reunión · ':'rutina · ')+x.titulo,'hace');
    if(x.clase==='reunion')cuentaReunion();
    di(x.texto,'dice');
    if(sesion){try{sesion.sendUserMessage('[Nota de LIV, no de la persona: '+x.texto+' Díselo en una frase.]')}catch(err){}}
    else if(!ocupada)anuncia(x.texto);
    vigila();
  }
  for(const e of d.encargos||[]){
    const suya=e.origen==='rutina';
    di((suya?'rutina · ':'encargo · ')+e.titulo+(e.como==='hecho'?'':' · '+(e.como==='fallo'?'falló':'a medias')),'hace');
    di(e.dice,'dice');
    // Una rutina que sale bien no se anuncia: se dice lo que tenía que decir.
    const dicho=suya?(e.como==='hecho'?e.dice:'No he podido terminar la rutina '+e.titulo+'. '+e.dice)
      :(ACABO[e.como]||ACABO.hecho)+e.titulo+'. '+e.dice;
    // En plena conversación fluida lo cuenta quien está hablando; si no, la voz de LIV.
    if(sesion){try{sesion.sendUserMessage('[Nota de LIV, no de la persona: '+dicho+' Cuéntaselo en una o dos frases.]')}catch(err){}}
    else if(!ocupada)anuncia(dicho);
    vigila();
  }
  // LIV ha pedido grabar una reunión, o cerrar la que se graba: el micrófono lo tiene esta ventana.
  if(d.graba){if(d.graba.termina)LivGraba.termina();else grabaPedida(d.graba)}
  if(d.llamada&&!viva)conversa();
  else if(d.llamada&&sesion)callaYa();                // con la conversación abierta, la tecla de llamada la calla
}

// ───── Grabar una reunión ─────────────────────
// Graba esta ventana, que es quien tiene el micrófono. Mientras graba, LIV no escucha ni habla: si no,
// contestaría a lo que se dice en la reunión, y su voz saldría en ella.
async function grabaReunion(o){
  if(cerrada)return null;
  cuelga();
  if(etapa==='respondiendo'||sonando)calla();
  const d=await LivGraba.empieza(o);
  di('grabando · '+(LivGraba.estado()||{}).titulo,'hace');
  pon('reposo');vigila();
  return d;
}
// Pedida por voz o por escrito: se deja que LIV acabe de decirlo, y entonces se empieza.
async function grabaPedida(p){
  for(let n=0;n<40&&(n<6||ocupada||dicen||etapa==='respondiendo');n++)await new Promise(r=>setTimeout(r,250));
  LivEscenas.pon('reuniones');
  try{await grabaReunion({titulo:p.titulo,proyecto:p.proyecto})}catch(e){fallo(e)}
}
function pintaGraba(e){
  $('grabando').hidden=!e;
  if(e){
    const s=e.segundos, dos=n=>String(n).padStart(2,'0');
    $('grabandoReloj').textContent=(s>=3600?Math.floor(s/3600)+':'+dos(Math.floor(s/60)%60):Math.floor(s/60))+':'+dos(s%60);
    $('grabandoFin').disabled=!!e.cerrando;
  }
  LivReuniones.graba(e);
  if(!e&&!viva&&!ocupada)pon('reposo');
}
LivGraba.conecta({
  reunion:cuerpo=>dame('reunion',cuerpo),
  trozo:async(n,parte,datos)=>(await pide('reunion_audio',datos,'application/octet-stream',{'X-Reunion':String(n),'X-Parte':String(parte)})).json(),
  cambia:pintaGraba,
  fin:f=>{
    di(f.guardada?'reunión grabada':'reunión sin guardar','hace');
    if(f.porque)aviso(sinCodigo(f.porque),true);
    else if(f.faltan)aviso('LIV no ha contestado a tiempo y faltan los últimos segundos de la reunión.',true);
    vigila();
  },
});
$('grabandoVer').onclick=()=>LivEscenas.pon('reuniones');
$('grabandoFin').onclick=()=>LivGraba.termina();
// Lo que cuesta un acta se gasta aparte, sin turno que lo cuente: se vuelve a mirar.
function cuentaReunion(){
  dame('estado').then(e=>{estado=e;gasto(e.gasto.usd)}).catch(()=>{});
  if(estado&&estado.voz_pro&&estado.voz_pro.clave)consumoVoz(true);
  if(LivEscenas.cual()==='reuniones')LivReuniones.trae();
}
// El Word del acta, puesto para adjuntar, y el correo empezado: a quién va lo dices tú.
async function actaCorreo(n,titulo){
  await dame('reunion',{correo:n});
  await miraLleva();
  cuentaLleva();
  LivEscenas.pon('correo');
  MANOS.escribe('Mándale el acta de «'+titulo+'» a ');
}

// Lo que pintan los paneles. Con el de tu PC a la vista se mide cada dos segundos; sin él,
// el PC no se mide y lo demás (tus citas, tus avisos, el tiempo) se mira de tarde en tarde.
// Con la ventana minimizada no se pide nada.
const PANELES=2000, CALMA=window.LIV_CALMA||20000;
let vista=0;
async function vigila(){
  if(cerrada||!llave||document.hidden)return;
  vista=Date.now();
  let d;
  try{d=await dame('tablero',LivTablero.visible()?{}:{ligero:true})}catch(e){return}
  LivTablero.pinta(d);
  LivEscenas.pinta(d);
}
function ronda(){return LivTablero.visible()||Date.now()-vista>=CALMA?vigila():null}
const MANOS={
  // Un clic en un acceso o en un archivo: lo abre este PC, de su propia lista.
  abre:async(que,n,nombre)=>{try{await dame('tablero_abre',{que,n,nombre})}catch(e){fallo(e)}vigila()},
  tecla:async accion=>{try{await dame('sonido',{accion})}catch(e){fallo(e)}},
  ventanas:async ver=>{try{LivTablero.pinta(await dame('tablero_ventanas',{ver}))}catch(e){fallo(e)}},
  // Una frase a un clic entra como si la hubieras escrito.
  di:frase=>{$('dicho').value=frase;$('barra').onsubmit({preventDefault(){}})},
  // El tiempo: lo unico de los paneles que sale del PC, y solo cuando escribes tu ciudad.
  tiempoBusca:ciudad=>dame('tiempo_busca',{ciudad}),
  tiempoPon:async sitio=>{try{LivTablero.pinta(await dame('tiempo_pon',sitio))}catch(e){fallo(e)}},
  tiempoQuita:async()=>{try{LivTablero.pinta(await dame('tiempo_quita'))}catch(e){fallo(e)}},
  // Los encargos aparte: parar uno en marcha, o leer lo que sacó uno terminado.
  encargoPara:async n=>{try{LivTablero.pinta(await dame('encargo_para',{n}))}catch(e){fallo(e)}},
  encargoVer:e=>{di('encargo · '+e.titulo,'hace');di(e.dice,'dice')},
  // Quitar una rutina o una vigilancia de carpeta.
  rutinaQuita:async n=>{try{LivTablero.pinta(await dame('rutina_quita',{n}))}catch(e){fallo(e)}},
  // Las tareas: añadir una, marcarla hecha o borrarla con un clic. Se guardan en este PC; no pasa por Claude.
  tarea:async cuerpo=>{try{const d=await dame('tarea',cuerpo);LivTablero.pinta(d);LivEscenas.pinta(d)}catch(e){fallo(e)}},
  // Los contactos: añadir a alguien, cambiar sus datos o borrarlo. Se guardan en este PC; no pasa por Claude.
  // Lo que falle se devuelve, para que la ficha lo diga junto al dato que no vale.
  contacto:cuerpo=>dame('contacto',cuerpo),
  // Los proyectos: apuntar uno, cambiarlo, añadirle una tarea, una nota, gente o su carpeta. Se guardan
  // en este PC; no pasa por Claude. Lo que falle se devuelve, para que la ficha lo diga.
  proyecto:cuerpo=>dame('proyecto',cuerpo),
  // Elegir la carpeta de un proyecto: se anda por las que hay dentro de tu carpeta de usuario.
  carpetas:ruta=>dame('proyecto_carpetas',{ruta}),
  // Un clic en la carpeta de un proyecto o en uno de sus archivos: lo abre este PC.
  proyectoAbre:async(n,rel)=>{const r=await dame('proyecto_abre',{n,rel});di('proyecto · '+r.dice,'hace');vigila();return r},
  // Las reuniones: grabar, traer un audio, y lo que se hace con su acta. El audio va de la ventana a este PC.
  reunion:cuerpo=>dame('reunion',cuerpo),
  graba:o=>grabaReunion(o),
  grabaTermina:()=>LivGraba.termina(),
  grabaDescarta:()=>LivGraba.descarta(),
  traeAudio:(archivo,proyecto,avance)=>LivGraba.trae(archivo,proyecto,avance),
  actaCorreo:(n,titulo)=>actaCorreo(n,titulo),
  // Un clic en una cita de la agenda: se abre en el programa de calendario de este PC, para guardarla allí.
  cita:async n=>{try{await dame('agenda_abre',{n});di('cita n.º '+n+' · abierta en tu calendario','hace')}catch(e){fallo(e)}},
  // Lo que pide el panel de un tema: el mes de la agenda o el buzón. Va del PC a la ventana, no al modelo.
  escena:cuerpo=>dame('escena',cuerpo),
  // Dejar una frase empezada en la barra, para que la acabes tú.
  escribe:texto=>{LivEscenas.escribir(true);$('dicho').value=texto;$('dicho').focus()},
  calla:()=>callaYa(),
  ponCorreo:()=>{if(estado){LivEscenas.pon('ella');pideCorreo()}},
  // Las imágenes y los adjuntos del correo que se ve. Van del PC a la ventana; no pasan por el modelo.
  imagen:async cuerpo=>URL.createObjectURL(await(await pide('correo_imagen',cuerpo)).blob()),
  suelta:url=>{try{URL.revokeObjectURL(url)}catch(e){}},
  adjunto:cuerpo=>dame('correo_adjunto',cuerpo),
  carpeta:()=>dame('correo_carpeta'),
  // Los programas conectados: lo que se pulsa en su panel, y la última imagen que ha devuelto uno.
  conexion:cuerpo=>dame('conexion',cuerpo),
  programaImagen:async n=>URL.createObjectURL(await(await pide('conexion_imagen',{n})).blob()),
  refresca:()=>vigila(),
};
async function arranca(){
  LivTablero.arranca(MANOS);
  LivEscenas.arranca(MANOS);
  pon('reposo');
  if(!llave){aviso('Abre LIV con INICIAR_LIV.cmd y usa la ventana que aparece.',true);return}
  try{estado=await dame('estado')}
  catch(e){fallo(e);return}
  pintaEstado();
  tiraLleva($('correoLleva'));
  if(correoPuesto())miraLleva();
  pon('reposo');
  miraMicro();
  setInterval(late,PULSO);
  setInterval(ronda,PANELES);
  vigila();
  esperaVoz();
}
// Al abrir, la voz y el oído tardan unos segundos en cargarse en la gráfica. Si
// hablas antes, esa primera respuesta espera a que acaben: mejor decirlo.
const CARGANDO='Cargando la voz y el oído en la gráfica… Si me hablas ya, la primera respuesta tarda más.';
const CARGANDO_MIA='Cargando mi voz en la gráfica… Mientras tanto hablo con la del navegador.';
const cargandoDice=()=>estado.modo==='local'?CARGANDO:CARGANDO_MIA;
// Solo en el modo «en este PC»: en línea no se carga nada, aunque la voz natural
// esté instalada. Decir «cargando» ahí era mentira, y asustaba para nada.
const cargaVoz=()=>estado&&(estado.modo==='local'||vozMiaPuesta())&&estado.voz.instalada&&!estado.voz.viva&&!estado.voz.porque&&!estado.voz.reposo;
let esperando=0;
async function esperaVoz(cada=2000,veces=90){
  esperando++;
  for(let n=0;n<veces&&cargaVoz();n++){
    if($('aviso').hidden)aviso(cargandoDice(),true);
    await new Promise(r=>setTimeout(r,cada));
    try{estado=await dame('estado')}catch(e){break}
  }
  esperando--;
  if([CARGANDO,CARGANDO_MIA].includes($('aviso').textContent))aviso();
  lecturas();lentitud();
}
arranca();
