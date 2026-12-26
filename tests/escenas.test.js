'use strict';
// node --test tests/escenas.test.js
// Las escenas de verdad (ui/escenas.js) contra una página fingida. Lo que se vigila:
// que la ventana cambia al panel del tema en el que LIV trabaja y solo a ese, que el
// calendario pinta el mes que es con sus citas, que el correo de otra gente entra como
// texto y nunca como página, que un contacto no se guarda ni se borra sin querer, y que
// un clic pide lo que dice y no otra cosa.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

const ui=name=>fs.readFileSync(path.join(__dirname,'../ui',name),'utf8');
const html=ui('index.html');
const plano=x=>JSON.parse(JSON.stringify(x));

class El{
  constructor(tag='div'){
    this.tag=tag;this.children=[];this._texto='';this.hidden=false;this.className='';this.title='';
    this.attrs={};this.dataset={};this.tabIndex=-1;this.value='';this.type='';this.open=false;this.enfocado=0;
    this.oye={};
    const clases=new Set();
    this.classList={toggle:(c,si)=>{si?clases.add(c):clases.delete(c)},contains:c=>clases.has(c)};
  }
  append(...k){this.children.push(...k.map(x=>typeof x==='string'?Object.assign(new El('#text'),{_texto:x}):x))}
  replaceChildren(...k){this.children=[...k]}
  setAttribute(k,v){this.attrs[k]=String(v)}
  addEventListener(que,fn){(this.oye[que]=this.oye[que]||[]).push(fn)}
  querySelectorAll(){return this.botones||[]}
  contains(otro){return otro===this||(this.botones||[]).includes(otro)}
  focus(){this.enfocado++}
  get textContent(){return this._texto+this.children.map(k=>k.textContent).join('')}
  set textContent(v){this._texto=String(v);this.children=[]}
  // Todas las etiquetas que hay dentro: para comprobar que un correo no ha creado ninguna de más.
  get etiquetas(){return this.children.flatMap(k=>[k.tag,...k.etiquetas])}
}

// `contesta` hace de servidor: recibe lo pedido a /api/escena y devuelve lo que la prueba quiera.
// `guarda` hace lo mismo con /api/contacto. Los relojes no corren solos: los mueve `pasaTiempo`.
// `piezas` hace de lo demás del correo: {imagen, adjunto, carpeta}, cada una lo que devuelve (o un Error).
function abre(contesta=()=>null,guarda=()=>null,piezas={}){
  const ids=Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,new El()]));
  for(const [,id] of html.matchAll(/<[^>]*\bid="([^"]+)"[^>]*\bhidden\b[^>]*>/g))ids[id].hidden=true;
  // Los botones que la página trae escritos: los que cambian de escena y las frases a un clic.
  const temas=html.slice(html.indexOf('id="temas"')), enTemas=[], deEscena=[], deFrase=[];
  for(const [etiqueta,nombre] of html.matchAll(/<button[^>]*\bdata-escena="([^"]+)"[^>]*>/g)){
    const b=new El('button');b.dataset.escena=nombre;deEscena.push(b);
    if(temas.includes(etiqueta))enTemas.push(b);
  }
  for(const [,frase] of html.matchAll(/<button[^>]*\bdata-di="([^"]+)"[^>]*>/g)){const b=new El('button');b.dataset.di=frase;deFrase.push(b)}
  ids.ajustes.botones=['nueva','clave','correo','voz','salir'].map(id=>ids[id]);
  const hecho=[], pedido=[], body=new El('body'), oye={}, relojes=[];
  const manos={
    escena:async dato=>{pedido.push(plano(dato));const r=await contesta(plano(dato));if(r instanceof Error)throw r;return r},
    di:f=>hecho.push(['di',f]),escribe:t=>hecho.push(['escribe',t]),calla:()=>hecho.push(['calla']),
    cita:n=>hecho.push(['cita',n]),ponCorreo:()=>hecho.push(['ponCorreo']),refresca:()=>hecho.push(['refresca']),
    tarea:d=>hecho.push(['tarea',plano(d)]),
    contacto:async dato=>{hecho.push(['contacto',plano(dato)]);const r=await guarda(plano(dato));if(r instanceof Error)throw r;return r},
    // Una imagen del correo llega como una dirección de la propia ventana (blob:), nunca de fuera.
    imagen:async dato=>{hecho.push(['imagen',plano(dato)]);const r=piezas.imagen?await piezas.imagen(plano(dato)):'blob:foto-'+dato.k;if(r instanceof Error)throw r;return r},
    suelta:url=>hecho.push(['suelta',url]),
    adjunto:async dato=>{
      hecho.push(['adjunto',plano(dato)]);
      const r=piezas.adjunto?await piezas.adjunto(plano(dato)):{nombre:'planos.pdf',ruta:DONDE+'\\planos.pdf',carpeta:DONDE,peso:'1,2 MB',estaba:false,abierto:!!dato.abre};
      if(r instanceof Error)throw r;return r},
    carpeta:async()=>{hecho.push(['carpeta']);const r=piezas.carpeta?await piezas.carpeta():{carpeta:DONDE};if(r instanceof Error)throw r;return r}};
  const caja={
    document:{getElementById:id=>ids[id],createElement:tag=>new El(tag),body,
      // Como en la página de verdad, <body> también lleva data-escena: solo los botones cambian de escena.
      querySelectorAll:que=>que==='#temas [data-escena]'?enTemas:que==='button[data-escena]'?deEscena:que==='[data-escena]'?[body,...deEscena]
                            :que==='[data-di]'?deFrase:[],
      addEventListener:(que,fn)=>{(oye[que]=oye[que]||[]).push(fn)}},
    Date,Math,JSON,Object,String,Number,Array,Promise,
    setTimeout:(fn,ms)=>relojes.push({fn,ms}),clearTimeout:n=>{if(relojes[n-1])relojes[n-1].fn=null},
  };
  vm.createContext(caja);
  vm.runInContext(ui('escenas.js')+'\nthis.E=LivEscenas;',caja);
  const E=caja.E;
  E.arranca(manos);
  const espera=()=>new Promise(r=>setImmediate(r));
  const pestana=nombre=>enTemas.find(b=>b.dataset.escena===nombre);
  const tecla=(key,en)=>{for(const fn of oye.keydown||[])fn({key,target:{tagName:en||'BODY'}})};
  const clic=en=>{for(const fn of oye.click||[])fn({target:en})};
  const pasaTiempo=()=>{for(const r of relojes.splice(0))if(r.fn)r.fn()};
  return {E,ids,hecho,pedido,body,espera,pestana,deEscena,deFrase,tecla,clic,relojes,pasaTiempo};
}
const DONDE='C:\\Users\\ana\\Documents\\LIV\\Adjuntos';
const dos=n=>String(n).padStart(2,'0');
const iso=d=>d.getFullYear()+'-'+dos(d.getMonth()+1)+'-'+dos(d.getDate());
const HOY=new Date();
const MES=(dias={})=>({mes:{mes:HOY.getFullYear()+'-'+dos(HOY.getMonth()+1),hoy:iso(HOY),dias}});
const CITA=(n,titulo,hora='',mas={})=>({n,titulo,hora,fin:'',lugar:'',repite:false,...mas});

// ───── Cambiar de escena ─────
test('Al abrir se ve a ella sola, y un paso con tema enseña el panel de ese tema',()=>{
  const v=abre();
  assert.equal(v.E.cual(),'ella');
  v.E.paso({tema:'agenda',ve:'agenda · hoy'});
  assert.equal(v.E.cual(),'agenda');
  assert.equal(v.body.dataset.escena,'agenda');
  assert.equal(v.pestana('agenda').attrs['aria-pressed'],'true');
  assert.equal(v.pestana('ella').attrs['aria-pressed'],'false');
  v.E.paso({tema:'pc',ve:'abrir · excel'});
  assert.equal(v.E.cual(),'pc');
});

test('Un paso sin tema, o con uno que no es un panel, deja la ventana como está',()=>{
  const v=abre();
  v.E.pon('correo');
  for(const ev of [{ve:'recordar · un dato'},{tema:''},{tema:'charla'},{tema:'ella'},{tema:'otro'},null,undefined]){
    v.E.paso(ev);
    assert.equal(v.E.cual(),'correo',JSON.stringify(ev));
  }
  assert.equal(v.E.pon('inventada'),false);
  assert.equal(v.E.cual(),'correo');
});

test('Volver con ella dice si había de dónde volver',()=>{
  const v=abre();
  assert.equal(v.E.vuelve(),false);
  v.E.pon('archivos');
  assert.equal(v.E.vuelve(),true);
  assert.equal(v.E.cual(),'ella');
});

test('Las pestañas y los botones «volver» cambian de escena, y las frases de un panel se dicen',()=>{
  const v=abre();
  assert.deepEqual([...new Set(v.deEscena.map(b=>b.dataset.escena))].sort(),['agenda','archivos','charla','contactos','correo','ella','pc']);
  v.pestana('pc').onclick();
  assert.equal(v.E.cual(),'pc');
  assert.deepEqual(v.hecho.at(-1),['refresca'],'al abrir tu PC se piden sus medidas ya, sin esperar a la ronda');
  v.deEscena.find(b=>b.dataset.escena==='ella').onclick();
  assert.equal(v.E.cual(),'ella');
  assert.ok(v.deFrase.length>=4);
  v.deFrase[0].onclick();
  assert.deepEqual(v.hecho.at(-1),['di',v.deFrase[0].dataset.di]);
});

test('Un clic en cualquier parte de la ventana no vuelve a pedir el panel que ya se ve',async()=>{
  // <body data-escena> dice qué escena se ve; si además cambiara de escena con un clic, cada clic en un panel
  // (que sube hasta <body>) lo volvería a pedir entero, y esa respuesta pisaría lo que se acaba de guardar.
  assert.match(html,/<body data-escena="ella">/);
  const v=abre(d=>d.cual==='contactos'?{contactos:[],total:0,sugeridos:[],ultimo:null}:MES());
  assert.equal(v.body.onclick,undefined);
  assert.ok(v.deEscena.every(b=>typeof b.onclick==='function'));
  for(const cual of ['agenda','correo','contactos']){
    v.pestana(cual).onclick();await v.espera();
    const pedidas=v.pedido.length, hechas=v.hecho.length;
    v.clic(v.ids.calendario);await v.espera();
    assert.deepEqual([v.pedido.length,v.hecho.length],[pedidas,hechas],cual);
  }
});

// ───── La agenda ─────
test('La agenda pide el mes de hoy y pinta sus semanas enteras, de lunes a domingo',async()=>{
  const v=abre(()=>MES());
  v.E.pon('agenda');await v.espera();
  assert.deepEqual(v.pedido,[{cual:'agenda',anio:HOY.getFullYear(),mes:HOY.getMonth()+1}]);
  const dias=v.ids.calendario.children;
  assert.equal(dias.length%7,0);
  assert.equal(v.ids.calendario.dataset.semanas,String(dias.length/7));
  const delMes=dias.filter(d=>!d.className.includes('fuera'));
  assert.equal(delMes.length,new Date(HOY.getFullYear(),HOY.getMonth()+1,0).getDate());
  assert.equal(delMes[0].children[0].textContent,'1');
  const primero=new Date(HOY.getFullYear(),HOY.getMonth(),1);
  assert.equal(dias.indexOf(delMes[0]),(primero.getDay()+6)%7,'el día 1 cae en su día de la semana');
  const hoy=dias.filter(d=>d.className.includes('es-hoy'));
  assert.equal(hoy.length,1);
  assert.equal(hoy[0].children[0].textContent,String(HOY.getDate()));
  assert.ok(hoy[0].className.includes('elegido'),'y hoy sale elegido');
  assert.ok(v.ids.diaNombre.textContent.startsWith('Hoy · '));
});

test('Cada día enseña sus citas: hasta tres, y si hay más, dos y cuántas quedan',async()=>{
  const hoy=iso(HOY);
  const otro=iso(new Date(HOY.getFullYear(),HOY.getMonth(),HOY.getDate()===10?11:10));
  const v=abre(()=>MES({[hoy]:[CITA(1,'Llamada','09:00',{fin:'09:30',lugar:'Sala 2'}),CITA(2,'Entrega')],
                         [otro]:[1,2,3,4,5].map(n=>CITA(10+n,'Cita '+n,'1'+n+':00'))}));
  v.E.pon('agenda');await v.espera();
  const casilla=dia=>v.ids.calendario.children.find(d=>!d.className.includes('fuera')&&d.children[0].textContent===String(Number(dia.slice(8))));
  assert.deepEqual(casilla(hoy).children.slice(1).map(k=>[k.tag,k.className,k.textContent]),
                   [['span','c','09:00 Llamada'],['span','c todo','Entrega']]);
  assert.deepEqual(casilla(otro).children.slice(1).map(k=>k.textContent),['11:00 Cita 1','12:00 Cita 2','+3 más']);
  // Al lado, el día elegido con todo: la hora con su fin, el sitio, y un clic la abre en el calendario del PC.
  assert.equal(v.ids.diaCuenta.textContent,'2 citas');
  assert.deepEqual(v.ids.delDia.children.map(k=>k.textContent),['09:00–09:30Llamada · Sala 2','todo el díaEntrega']);
  v.ids.delDia.children[1].onclick();
  assert.deepEqual(v.hecho.at(-1),['cita',2]);
  // Otro día: un clic en su casilla lo elige.
  casilla(otro).onclick();
  assert.equal(v.ids.diaCuenta.textContent,'5 citas');
  assert.equal(v.ids.delDia.children.length,5);
  assert.ok(casilla(otro).className.includes('elegido'));
  assert.ok(!casilla(hoy).className.includes('elegido'));
});

test('Sin citas el día lo dice; y mientras llega la agenda, que la está mirando',async()=>{
  let suelta;
  const v=abre(()=>new Promise(r=>{suelta=()=>r(MES())}));
  v.E.pon('agenda');
  assert.deepEqual(v.ids.delDia.children.map(k=>k.textContent),['Mirando la agenda…']);
  await v.espera();suelta();await v.espera();
  assert.match(v.ids.delDia.children[0].textContent,/^Nada apuntado este día/);
});

test('Pasar de mes pide ese mes, y una respuesta que llega tarde no pisa la del mes que se ve',async()=>{
  const sueltas=[];
  const v=abre(dato=>new Promise(r=>sueltas.push(()=>r({mes:{mes:dato.anio+'-'+dos(dato.mes),hoy:iso(HOY),dias:{}}}))));
  v.E.pon('agenda');
  v.ids.mesDespues.onclick();
  const sig=new Date(HOY.getFullYear(),HOY.getMonth()+1,1);
  assert.deepEqual(v.pedido.at(-1),{cual:'agenda',anio:sig.getFullYear(),mes:sig.getMonth()+1});
  assert.equal(v.ids.calendario.children.filter(d=>!d.className.includes('fuera')).length,
               new Date(sig.getFullYear(),sig.getMonth()+1,0).getDate(),'el mes nuevo se pinta ya, antes de saber sus citas');
  sueltas[1]();await v.espera();
  sueltas[0]();await v.espera();                    // la del mes anterior llega después: no cuenta
  assert.equal(v.E._.mes.datos.mes,sig.getFullYear()+'-'+dos(sig.getMonth()+1));
  v.ids.mesAntes.onclick();v.ids.mesAntes.onclick();
  const ant=new Date(HOY.getFullYear(),HOY.getMonth()-1,1);
  assert.deepEqual(v.pedido.at(-1),{cual:'agenda',anio:ant.getFullYear(),mes:ant.getMonth()+1});
  v.ids.mesHoy.onclick();
  assert.deepEqual(v.pedido.at(-1),{cual:'agenda',anio:HOY.getFullYear(),mes:HOY.getMonth()+1});
});

test('Si LIV toca la agenda con su panel ya a la vista, el mes se vuelve a pedir: acaba de cambiar',async()=>{
  const v=abre(()=>MES());
  v.E.pon('agenda');await v.espera();
  v.E.paso({tema:'agenda',ve:'apuntar cita · Visita'});await v.espera();
  assert.equal(v.pedido.length,2);
  assert.equal(v.E.cual(),'agenda');
});

// ───── El correo ─────
const CORREO=(n,quien,asunto,mas={})=>({n,quien,direccion:'x@prueba.test',asunto,cuando:'hoy 10:00',momento:0,leido:true,adjuntos:0,...mas});
const LISTA=(correos,mas={})=>({carpeta:'Bandeja de entrada',total:correos.length,sin_leer:correos.filter(c=>!c.leido).length,
                               busca:false,suyos:false,entrada:true,correos,cuando:0,...mas});
const CUENTA={puesta:true,direccion:'ana@prueba.test'};
const ABIERTO=(mas={})=>({n:2,carpeta:'Bandeja de entrada',de:'Juan Pérez <juan@acme.test>',para:'Ana Ruiz <ana@prueba.test>',
                          fecha:'jueves 24 de diciembre, 10:00',asunto:'Reunión de obra',texto:'Hola Ana:\n\n¿El jueves a las 10?',
                          cortado:false,invitacion:null,adjuntos:[],...mas});

test('El correo pide el buzón y pinta la bandeja: quién, asunto y cuándo, y lo no leído marcado',async()=>{
  const v=abre(()=>({cuenta:CUENTA,lista:LISTA([CORREO(2,'Juan Pérez','Reunión de obra',{leido:false}),
                                               CORREO(1,'María López','Presupuesto',{adjuntos:1})]),abierto:null}));
  v.E.pon('correo');
  assert.equal(v.ids.correoDice.textContent,'Mirando el buzón…');
  await v.espera();
  assert.deepEqual(v.pedido,[{cual:'correo'}]);
  assert.equal(v.ids.correoDe.textContent,'ana@prueba.test');
  assert.equal(v.ids.correoCuenta.textContent,'1 sin leer · 2 correos');
  assert.equal(v.ids.correoDice.hidden,true);
  assert.equal(v.ids.correoPon.hidden,true);
  const [juan,maria]=v.ids.correos.children;
  assert.equal(juan.className,'carta nueva');
  assert.equal(maria.className,'carta');
  assert.deepEqual(juan.children.map(k=>k.textContent),['JP','Juan PérezReunión de obra','hoy 10:00']);
  assert.equal(maria.children[1].textContent,'María LópezPresupuesto · con adjuntos');
  assert.match(v.ids.abierto.textContent,/Elige un correo de la lista/);
});

test('Un clic en un correo lo pide por su número y su carpeta, y se lee ahí con sus botones',async()=>{
  const lista=LISTA([CORREO(2,'Juan Pérez','Reunión de obra',{leido:false})]);
  const v=abre(d=>({cuenta:CUENTA,lista,abierto:d.abre?ABIERTO({adjuntos:[{i:1,nombre:'planos.pdf',peso:'1,2 MB',guarda:true}]}):null}));
  v.E.pon('correo');await v.espera();
  v.ids.correos.children[0].onclick();
  assert.equal(v.ids.correoDice.textContent,'Abriendo el correo…');
  await v.espera();
  assert.deepEqual(v.pedido.at(-1),{cual:'correo',abre:2,carpeta:'Bandeja de entrada'});
  assert.equal(v.ids.correos.children[0].className,'carta nueva elegida');
  const [sobre,adjuntos,guardado,texto,hacer]=v.ids.abierto.children;
  assert.match(sobre.textContent,/^Reunión de obraDe Juan Pérez <juan@acme\.test>Para Ana Ruiz/);
  // El adjunto, con su nombre, su peso y sus dos botones: guardarlo y abrirlo son un clic, no una frase.
  assert.deepEqual(adjuntos.children.map(a=>a.children.map(k=>[k.tag,k.textContent])),
    [[['span','planos.pdf'],['em','1,2 MB'],['button','Abrir'],['button','Guardar']]]);
  assert.equal(guardado.className,'guardado');
  assert.equal(guardado.hidden,true,'aún no se ha guardado nada');
  assert.equal(texto.textContent,'Hola Ana:\n\n¿El jueves a las 10?');
  assert.deepEqual(hacer.children.map(b=>b.textContent),['Léemelo','Resúmelo','Responder']);
  hacer.children[0].onclick();
  assert.deepEqual(v.hecho.at(-1),['di','Léeme el correo n.º 2 de «Bandeja de entrada»']);
  hacer.children[1].onclick();
  assert.deepEqual(v.hecho.at(-1),['di','Resúmeme el correo n.º 2 de «Bandeja de entrada»']);
  // Responder no manda nada: deja la frase empezada para que digas qué contestar.
  hacer.children[2].onclick();
  assert.deepEqual(v.hecho.at(-1),['escribe','Responde a el correo n.º 2 de «Bandeja de entrada» diciendo que ']);
});

// ───── Los adjuntos y las imágenes de un correo ─────
const FOTOS=[{k:0,nombre:'image001.png',ancho:800,alto:600,peso:'12 KB',adjunto:0},
             {k:1,nombre:'fachada norte.jpg',ancho:1600,alto:1200,peso:'3 KB',adjunto:1},
             {k:2,nombre:'detalle.jpg',ancho:0,alto:0,peso:'5 KB',adjunto:2}];
const ADJUNTOS=[{i:1,nombre:'fachada norte.jpg',peso:'3 KB',guarda:true},{i:2,nombre:'detalle.jpg',peso:'5 KB',guarda:true},
                {i:3,nombre:'plano.pdf',peso:'1 KB',guarda:true},{i:4,nombre:'visor.exe',peso:'1 KB',guarda:false}];
// Un buzón de dos correos: el n.º 2 trae imágenes y adjuntos; el n.º 1, nada. Lo abierto sigue abierto al refrescar.
function conFotos(piezas={},mas={}){
  let abierto=null;
  const v=abre(d=>{
    if(d.abre)abierto=d.abre===2?ABIERTO({imagenes:FOTOS,mas_imagenes:0,adjuntos:ADJUNTOS,...mas}):ABIERTO({n:1,asunto:'Otro',imagenes:[],adjuntos:[]});
    return {cuenta:CUENTA,lista:LISTA([CORREO(2,'Juan Pérez','Fotos de la obra'),CORREO(1,'María López','Otro')]),abierto};
  },()=>null,piezas);
  const abreEl=async i=>{v.ids.correos.children[i].onclick();await v.espera();await v.espera()};
  const parte=clase=>v.ids.abierto.children.find(k=>k.className.split(' ')[0]===clase);
  return {v,abreEl,parte,imagenes:()=>v.hecho.filter(h=>h[0]==='imagen').map(h=>h[1].k)};
}

test('Las imágenes de un correo se ven en su tira: se piden al PC de una en una y solo una vez',async()=>{
  const {v,abreEl,parte,imagenes}=conFotos();
  v.E.pon('correo');await v.espera();
  await abreEl(0);
  assert.deepEqual(v.ids.abierto.children.map(k=>k.className),['sobre','adjuntos','fotos','guardado','carta-texto','hacer']);
  const tira=parte('fotos');
  assert.deepEqual(tira.children.map(b=>[b.tag,b.className,b.children[0].tag,b.children[0].alt,b.children[0].src]),
    [['button','foto','img','image001.png','blob:foto-0'],['button','foto','img','fachada norte.jpg','blob:foto-1'],
     ['button','foto','img','detalle.jpg','blob:foto-2']]);
  assert.equal(tira.children[0].title,'image001.png · 12 KB · 800 × 600. Clic: verla grande.');
  assert.equal(tira.children[2].title,'detalle.jpg · 5 KB. Clic: verla grande.','sin medidas no se inventan');
  assert.deepEqual(plano(v.hecho.filter(h=>h[0]==='imagen')[0]),['imagen',{n:2,carpeta:'Bandeja de entrada',k:0}]);
  assert.deepEqual(imagenes(),[0,1,2]);
  // Volver a pintar el mismo correo (un «Actualizar», un paso de LIV) no las pide otra vez.
  v.ids.correoRefresca.onclick();await v.espera();await v.espera();
  v.E.paso({tema:'correo'});await v.espera();await v.espera();
  assert.deepEqual(imagenes(),[0,1,2]);
  assert.deepEqual(parte('fotos').children.map(b=>b.children[0].src),['blob:foto-0','blob:foto-1','blob:foto-2']);
  assert.equal(v.hecho.filter(h=>h[0]==='suelta').length,0);
});

test('Al abrir otro correo, las imágenes del anterior se sueltan; una que llega tarde no se pinta',async()=>{
  let suelta=null;
  const {v,abreEl,parte,imagenes}=conFotos({imagen:d=>d.k===1?new Promise(r=>{suelta=()=>r('blob:tarde')}):'blob:foto-'+d.k});
  v.E.pon('correo');await v.espera();
  await abreEl(0);
  assert.deepEqual(imagenes(),[0,1],'la tercera espera a que llegue la segunda');
  const vieja=parte('fotos').children[1].children[0];
  await abreEl(1);
  assert.deepEqual(v.hecho.filter(h=>h[0]==='suelta').map(h=>h[1]),['blob:foto-0']);
  assert.equal(parte('fotos'),undefined,'el otro correo no trae imágenes');
  suelta();await v.espera();await v.espera();
  assert.equal(vieja.src,undefined,'se pintó en un correo que ya no se ve');
  assert.deepEqual(v.hecho.filter(h=>h[0]==='suelta').map(h=>h[1]),['blob:foto-0','blob:tarde']);
  assert.deepEqual(imagenes(),[0,1],'y lo que quedaba por pedir de aquel correo no se pide');
});

test('Un clic en una imagen la enseña grande; las flechas pasan a la de al lado y Esc la cierra sin salir del correo',async()=>{
  const {v,abreEl,parte}=conFotos();
  v.E.pon('correo');await v.espera();
  await abreEl(0);
  assert.equal(v.ids.visor.hidden,true);
  parte('fotos').children[1].onclick();
  assert.equal(v.ids.visor.hidden,false);
  assert.equal(v.ids.visorNombre.textContent,'fachada norte.jpg · 2 de 3');
  assert.deepEqual([v.ids.visorFoto.src,v.ids.visorFoto.alt,v.ids.visorFoto.hidden],['blob:foto-1','fachada norte.jpg',false]);
  v.tecla('ArrowRight');
  assert.equal(v.ids.visorNombre.textContent,'detalle.jpg · 3 de 3');
  v.tecla('ArrowRight');
  assert.equal(v.ids.visorNombre.textContent,'image001.png · 1 de 3','da la vuelta');
  v.ids.visorAntes.onclick();
  assert.equal(v.ids.visorFoto.src,'blob:foto-2');
  // Volver (Esc) cierra la imagen y dice que había de dónde volver; el correo sigue a la vista.
  assert.equal(v.E.vuelve(),true);
  assert.deepEqual([v.ids.visor.hidden,v.E.cual()],[true,'correo']);
  assert.equal(v.E.vuelve(),true);
  assert.equal(v.E.cual(),'ella');
  // Con una sola imagen no hay flechas; y cambiar de panel con una abierta la cierra.
  v.E.pon('correo');await v.espera();
  parte('fotos').children[0].onclick();
  v.ids.visor.onclick({target:v.ids.visorNombre});
  assert.equal(v.ids.visor.hidden,false,'un clic en la barra no la cierra');
  v.ids.visor.onclick({target:v.ids.visor});
  assert.equal(v.ids.visor.hidden,true,'tocar fuera de la imagen sí');
  parte('fotos').children[0].onclick();
  v.E.pon('agenda');
  assert.equal(v.ids.visor.hidden,true);
});

test('Desde la imagen grande se guarda o se abre en el PC, y dice dónde ha quedado',async()=>{
  const {v,abreEl,parte}=conFotos({adjunto:d=>({nombre:'image001.png',ruta:DONDE+'\\image001.png',carpeta:DONDE,peso:'12 KB',estaba:false,abierto:!!d.abre})});
  v.E.pon('correo');await v.espera();
  await abreEl(0);
  parte('fotos').children[0].onclick();
  v.ids.visorGuarda.onclick();
  assert.equal(v.ids.visorDice.textContent,'Guardando «image001.png»…');
  await v.espera();
  assert.deepEqual(plano(v.hecho.at(-1)),['adjunto',{n:2,carpeta:'Bandeja de entrada',foto:0}]);
  assert.equal(v.ids.visorDice.textContent,'Guardado: «image001.png», en '+DONDE+'.');
  v.ids.visorAbre.onclick();await v.espera();
  assert.deepEqual(plano(v.hecho.at(-1)),['adjunto',{n:2,carpeta:'Bandeja de entrada',foto:0,abre:true}]);
  assert.equal(v.ids.visorDice.textContent,'Abierto: «image001.png», en '+DONDE+'.');
  // Lo mismo queda dicho en el correo, para cuando se cierre la imagen.
  assert.match(parte('guardado').textContent,/^Abierto: «image001\.png»/);
});

test('Una imagen que no se deja pintar lo dice, y las demás se ven',async()=>{
  const {v,abreEl,parte}=conFotos({imagen:d=>d.k===1?Object.assign(new Error('Esa imagen no está. [IMAGEN_NADA]'),{codigo:'IMAGEN_NADA'}):'blob:foto-'+d.k});
  v.E.pon('correo');await v.espera();
  await abreEl(0);
  const [una,rota,otra]=parte('fotos').children;
  assert.deepEqual([una.children[0].src,rota.children[0].src,otra.children[0].src],['blob:foto-0',undefined,'blob:foto-2']);
  assert.equal(rota.classList.contains('rota'),true);
  assert.equal(rota.title,'Esta imagen no se puede mostrar.');
  rota.onclick();
  assert.deepEqual([v.ids.visor.hidden,v.ids.visorFoto.hidden,v.ids.visor.classList.contains('rota')],[false,true,true]);
  v.tecla('ArrowRight');
  assert.deepEqual([v.ids.visorFoto.hidden,v.ids.visor.classList.contains('rota'),v.ids.visorFoto.src],[false,false,'blob:foto-2']);
  // Y si lo que llega no es una imagen de verdad, el navegador lo dice y se marca igual.
  una.children[0].onerror();
  assert.equal(una.classList.contains('rota'),true);
});

test('Un adjunto se guarda o se abre con un clic, y se dice dónde queda; la carpeta se abre con otro',async()=>{
  const {v,abreEl,parte}=conFotos({adjunto:d=>({nombre:'plano.pdf',ruta:DONDE+'\\plano.pdf',carpeta:DONDE,peso:'1 KB',estaba:d.adjunto===3&&!d.abre,abierto:!!d.abre})});
  v.E.pon('correo');await v.espera();
  await abreEl(0);
  const fila=parte('adjuntos');
  assert.deepEqual(fila.children.map(a=>a.tag==='button'?a.textContent:a.children.map(k=>k.textContent).join('|')),
    ['fachada norte.jpg|3 KB|Abrir|Guardar','detalle.jpg|5 KB|Abrir|Guardar','plano.pdf|1 KB|Abrir|Guardar',
     'visor.exe|1 KB|no se abre desde aquí','Guardar todos']);
  // Lo que puede ejecutar cosas no lleva botones, y dice por qué.
  assert.match(fila.children[3].children[2].title,/pueden ejecutar cosas/);
  const [,,abrir,guardar]=fila.children[2].children;
  guardar.onclick();
  assert.equal(parte('guardado').textContent,'Guardando «plano.pdf»…');
  await v.espera();
  assert.deepEqual(plano(v.hecho.at(-1)),['adjunto',{n:2,carpeta:'Bandeja de entrada',adjunto:3}]);
  assert.deepEqual([parte('guardado').hidden,parte('guardado').children[0].textContent],[false,'Ya estaba guardado: «plano.pdf», en '+DONDE+'.']);
  abrir.onclick();await v.espera();
  assert.deepEqual(plano(v.hecho.at(-1)),['adjunto',{n:2,carpeta:'Bandeja de entrada',adjunto:3,abre:true}]);
  assert.equal(parte('guardado').children[0].textContent,'Abierto: «plano.pdf», en '+DONDE+'.');
  const carpeta=parte('guardado').children[1];
  assert.deepEqual([carpeta.tag,carpeta.textContent,carpeta.title],['button','Abrir carpeta',DONDE]);
  await carpeta.onclick();
  assert.deepEqual(v.hecho.at(-1),['carpeta']);
  // No se ha pintado el correo otra vez para decirlo: las imágenes siguen siendo las mismas piezas.
  assert.equal(v.hecho.filter(h=>h[0]==='imagen').length,3);
  // «Guardar todos» pide cada uno de los que se pueden guardar, y ninguno de los que no.
  fila.children[4].onclick();await v.espera();await v.espera();
  assert.deepEqual(v.hecho.filter(h=>h[0]==='adjunto').slice(-3).map(h=>h[1].adjunto),[1,2,3]);
  assert.equal(parte('guardado').children[0].textContent,'Guardados 3 archivos en '+DONDE+'.');
});

test('Si guardar o abrir falla se dice en llano, y lo dicho no se queda para el siguiente correo',async()=>{
  const {v,abreEl,parte}=conFotos({adjunto:()=>Object.assign(new Error('Eso solo funciona en Windows. [SOLO_WINDOWS]'),{codigo:'SOLO_WINDOWS'}),
                                    carpeta:()=>new Error('No encuentro la carpeta. [NO_ESTA]')},{imagenes:[]});
  v.E.pon('correo');await v.espera();
  await abreEl(0);
  parte('adjuntos').children[0].children[2].onclick();await v.espera();
  assert.equal(parte('guardado').textContent,'Eso solo funciona en Windows.');
  assert.equal(parte('guardado').classList.contains('cae'),true);
  parte('adjuntos').children.at(-1).onclick();await v.espera();await v.espera();
  assert.equal(parte('guardado').textContent,'No he podido con: fachada norte.jpg, detalle.jpg, plano.pdf.');
  await abreEl(1);
  assert.equal(parte('guardado'),undefined,'un correo sin adjuntos ni imágenes no tiene dónde decirlo');
  await abreEl(0);
  assert.equal(parte('guardado').hidden,true);
});

test('Los nombres de las imágenes y los adjuntos entran como texto, y la ventana no crea más que sus piezas',async()=>{
  const MALO='<img src=x onerror="alert(1)"><script>alert(2)</script>';
  const {v,abreEl,parte}=conFotos({},{imagenes:[{k:0,nombre:MALO,ancho:10,alto:10,peso:'1 KB',adjunto:1}],mas_imagenes:4,
                                       adjuntos:[{i:1,nombre:MALO,peso:'1 KB',guarda:true},{i:2,nombre:MALO,peso:'1 KB',guarda:false}]});
  v.E.pon('correo');await v.espera();
  await abreEl(0);
  assert.deepEqual([...new Set(v.ids.abierto.etiquetas)].sort(),['#text','b','button','div','em','h4','img','p','span']);
  const imagen=parte('fotos').children[0].children[0];
  assert.deepEqual([imagen.alt,imagen.src,imagen.children.length],[MALO,'blob:foto-0',0]);
  assert.equal(parte('fotos').children[1].textContent,'y 4 más, entre los adjuntos');
  assert.equal(parte('adjuntos').children[0].children[0].textContent,MALO);
  parte('fotos').children[0].onclick();
  assert.equal(v.ids.visorNombre.textContent,MALO,'una sola imagen: sin «1 de 1»');
  assert.equal(v.ids.visorAntes.hidden&&v.ids.visorDespues.hidden,true);
  // La dirección de una imagen la pone la ventana: del correo no sale ninguna.
  const puestas=[...ui('escenas.js').matchAll(/\.src\s*=(?!=)\s*([^;]+);/g)].map(m=>m[1]);
  assert.deepEqual([...new Set(puestas)].sort(),['fotos.urls[k]','url']);
});

test('Lo que trae un correo entra como texto: ni su asunto ni su cuerpo crean nada en la página',async()=>{
  const MALO='<img src=x onerror="alert(1)"><script>alert(2)</script>';
  const v=abre(d=>({cuenta:CUENTA,lista:LISTA([CORREO(2,MALO,MALO)]),abierto:d.abre?ABIERTO({asunto:MALO,de:MALO,para:MALO,texto:MALO,
                    adjuntos:[{nombre:MALO,peso:'1 KB'}]}):null}));
  v.E.pon('correo');await v.espera();
  v.ids.correos.children[0].onclick();await v.espera();
  const etiquetas=[...v.ids.correos.etiquetas,...v.ids.abierto.etiquetas];
  assert.deepEqual([...new Set(etiquetas)].sort(),['#text','b','button','div','em','h4','li','p','span'],'solo las piezas de la ventana');
  assert.equal(v.ids.abierto.children[3].textContent,MALO,'el cuerpo, tal cual, como texto');
  assert.ok(v.ids.correos.children[0].textContent.includes(MALO));
  assert.doesNotMatch(ui('escenas.js'),/innerHTML|outerHTML|insertAdjacentHTML|document\.write/);
});

test('Sin cuenta puesta el panel lo dice y ofrece ponerla',async()=>{
  const v=abre(()=>({cuenta:{puesta:false},lista:null,abierto:null}));
  v.E.pon('correo');await v.espera();
  assert.match(v.ids.correoDice.textContent,/^Aún no has puesto tu correo/);
  assert.equal(v.ids.correoPon.hidden,false);
  assert.equal(v.ids.correoRefresca.hidden,true);
  v.ids.correoPon.onclick();
  assert.deepEqual(v.hecho.at(-1),['ponCorreo']);
});

test('Si el buzón no contesta se dice por qué, y «Actualizar» lo vuelve a pedir',async()=>{
  let falla=true;
  const v=abre(()=>falla?Object.assign(new Error('El servidor de correo no contesta.'),{codigo:'CORREO_RED'})
                        :{cuenta:CUENTA,lista:LISTA([]),abierto:null});
  v.E.pon('correo');await v.espera();
  assert.equal(v.ids.correoDice.textContent,'El servidor de correo no contesta.');
  assert.equal(v.ids.correoDice.classList.contains('cae'),true);
  falla=false;
  v.ids.correoRefresca.onclick();await v.espera();
  assert.deepEqual(v.pedido.at(-1),{cual:'correo',refresca:true});
  assert.equal(v.ids.correoDice.textContent,'No hay correos en esta carpeta.');
  assert.equal(v.ids.correoDice.classList.contains('cae'),false);
});

// ───── Lo que trae el tablero: las cuentas de las pestañas ─────
const AHORA=()=>Math.floor(Date.now()/1000);
test('La pestaña de la agenda cuenta las citas de hoy; las de otros días, no',()=>{
  const v=abre();
  const manana=iso(new Date(Date.now()+86400000)), lejos=iso(new Date(Date.now()+9*86400000));
  v.E.pinta({agenda:[]});
  assert.equal(v.ids.cAgenda.hidden,true);
  v.E.pinta({agenda:[{n:1,titulo:'Llamada',dia:iso(HOY),hora:'23:59',cuando:AHORA()+1200,lugar:'Sala 2'},
                     {n:2,titulo:'Entrega',dia:manana,hora:'',cuando:AHORA()+90000},
                     {n:3,titulo:'Curso',dia:lejos,hora:'09:00',cuando:AHORA()+800000}]});
  assert.equal(v.ids.cAgenda.textContent,'1','en la pestaña, las de hoy');
  assert.equal(v.ids.cAgenda.hidden,false);
  v.E.pinta({agenda:[{n:3,titulo:'Curso',dia:lejos,hora:'09:00',cuando:AHORA()+800000}]});
  assert.equal(v.ids.cAgenda.hidden,true);
});

test('La pestaña del correo cuenta los que hay sin leer; sin haber mirado el buzón no cuenta nada',()=>{
  const v=abre();
  v.E.pinta({correo:{puesta:true,sin_leer:null,ultimo:null}});          // aún no se ha mirado el buzón
  assert.equal(v.ids.cCorreo.hidden,true);
  v.E.pinta({correo:{puesta:true,sin_leer:2,ultimo:{n:5,quien:'Luis Ortega',asunto:'Mediciones de la planta 2',cuando:'hoy 09:10'}}});
  assert.equal(v.ids.cCorreo.textContent,'2');
  assert.equal(v.ids.cCorreo.hidden,false);
  v.E.pinta({correo:{puesta:true,sin_leer:0,ultimo:null}});
  assert.equal(v.ids.cCorreo.hidden,true);
  assert.deepEqual(v.hecho,[],'contar no pide nada a nadie');
});

test('La pestaña de archivos cuenta los encargos en marcha',()=>{
  const v=abre();
  v.E.pinta({encargos:[{n:1,como:'marcha'},{n:2,como:'hecho'},{n:3,como:'marcha'}]});
  assert.equal(v.ids.cArchivos.textContent,'2');
  v.E.pinta({encargos:[{n:2,como:'hecho'}]});
  assert.equal(v.ids.cArchivos.hidden,true);
  v.E.pinta(null);                                          // sin datos no rompe
});

test('En la lista, cuándo llegó un correo se dice corto: la hora si es de hoy, «ayer», o el día',()=>{
  const {llego}=abre().E._;
  const a=(dias,h=9,m=5)=>{const d=new Date();return new Date(d.getFullYear(),d.getMonth(),d.getDate()-dias,h,m).getTime()/1000};
  assert.equal(llego({momento:a(0),cuando:'x'}),'09:05');
  assert.equal(llego({momento:a(1,23,59),cuando:'x'}),'ayer');
  const antes=new Date(a(3)*1000), MESES=['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'];
  assert.equal(llego({momento:a(3),cuando:'x'}),antes.getDate()+' '+MESES[antes.getMonth()]+(antes.getFullYear()===new Date().getFullYear()?'':' '+antes.getFullYear()));
  assert.equal(llego({momento:new Date(2019,4,7,10).getTime()/1000,cuando:'x'}),'7 may 2019');
  // Sin fecha que entender, lo que dijo el servidor.
  assert.equal(llego({momento:null,cuando:'mar 07/05 10:00'}),'mar 07/05 10:00');
  assert.equal(llego({}),'');
});

test('Las siglas de quien escribe salen de su nombre, sea como sea',()=>{
  const {siglas}=abre().E._;
  assert.deepEqual(['Juan Pérez','maría','Colegio de Ingenieros','','  ','"Ana" <a@b.test>','Ñu Álvarez'].map(siglas),
                   ['JP','M','CI','·','·','AT','ÑÁ']);
});

// ───── Escribir y los ajustes ─────
test('«Escribir» abre y cierra la barra, y ponerse a teclear la abre sola',()=>{
  const v=abre();
  assert.equal(v.body.dataset.escribe,undefined);
  v.ids.escribir.onclick();
  assert.equal(v.body.dataset.escribe,'si');
  assert.equal(v.ids.escribir.attrs['aria-expanded'],'true');
  assert.equal(v.ids.dicho.enfocado,1);
  v.ids.escribir.onclick();
  assert.equal(v.body.dataset.escribe,undefined);
  assert.equal(v.ids.escribir.attrs['aria-expanded'],'false');
  // Una letra, fuera de cualquier campo: se abre. Una tecla que no escribe, o dentro de un campo: no.
  for(const [tecla,en] of [['Escape'],[' '],['Enter'],['a','INPUT'],['b','SELECT']]){v.tecla(tecla,en);assert.equal(v.body.dataset.escribe,undefined,tecla)}
  v.tecla('h');
  assert.equal(v.body.dataset.escribe,'si');
});

test('«Callar» la calla, y los ajustes se cierran al elegir uno o al tocar fuera',()=>{
  const v=abre();
  v.ids.callar.onclick();
  assert.deepEqual(v.hecho.at(-1),['calla']);
  v.ids.ajustes.open=true;
  v.clic(v.ids.clave);                                      // dentro del menú: sigue abierto hasta que el botón lo cierra
  assert.equal(v.ids.ajustes.open,true);
  for(const fn of v.ids.clave.oye.click)fn();
  assert.equal(v.ids.ajustes.open,false);
  v.ids.ajustes.open=true;
  v.clic(v.ids.hablado);
  assert.equal(v.ids.ajustes.open,false);
});

// ───── Las tareas ─────
const TAREA=(n,texto,mas={})=>({n,texto,para:'',dias:null,plazo:'',proyecto:'',hecha:false,dicho:'n.º '+n+': '+texto,...mas});
const TAREAS=(pendientes,mas={})=>({pendientes,hechas:[],total:pendientes.length,vencidas:pendientes.filter(t=>t.dias!==null&&t.dias<0).length,
                                    hoy:pendientes.filter(t=>t.dias===0).length,hechas_hoy:0,...mas});
const casillaDe=(v,dia)=>v.ids.calendario.children.find(d=>!d.className.includes('fuera')&&d.children[0].textContent===String(Number(dia.slice(8))));
const CLIC={stopPropagation(){}};

test('El calendario enseña, tras las citas de cada día, las tareas que vencen en él',async()=>{
  const hoy=iso(HOY);
  const v=abre(()=>({...MES({[hoy]:[CITA(1,'Llamada','09:00')]}),
                     tareas:{[hoy]:[TAREA(4,'Revisar mediciones',{para:hoy,dias:0,plazo:'hoy'}),TAREA(5,'Pedir presupuesto',{para:hoy,dias:0,plazo:'hoy'}),
                                    TAREA(6,'Llamar a Luis',{para:hoy,dias:0,plazo:'hoy'})]}}));
  v.E.pon('agenda');await v.espera();
  // Caben tres cosas: con cuatro, dos y cuántas quedan. Las citas, primero.
  assert.deepEqual(casillaDe(v,hoy).children.slice(1).map(k=>[k.tag,k.className,k.textContent]),
                   [['span','c','09:00 Llamada'],['span','c vence','Revisar mediciones'],['em','','+2 más']]);
  assert.ok(casillaDe(v,hoy).title.endsWith(' · 1 cita · 3 tareas'),casillaDe(v,hoy).title);
  // Al lado, el día elegido: sus citas y, debajo, sus tareas con su casilla.
  assert.equal(v.ids.diaCuenta.textContent,'1 cita · 3 tareas');
  const filas=v.ids.delDia.children;
  assert.deepEqual(filas.map(k=>k.className),['','tarea','tarea','tarea']);
  assert.deepEqual(filas[1].children.map(k=>[k.tag,k.className,k.textContent]),[['button','marca',''],['span','que','Revisar mediciones']]);
  filas[1].children[0].onclick(CLIC);
  assert.deepEqual(v.hecho.at(-1),['tarea',{n:4,hecha:true}]);
});

test('Un día con tareas y sin citas no está vacío; y un mes sin tareas se pinta igual que antes',async()=>{
  const hoy=iso(HOY);
  const v=abre(()=>({...MES(),tareas:{[hoy]:[TAREA(4,'Revisar mediciones',{para:hoy,dias:0})]}}));
  v.E.pon('agenda');await v.espera();
  assert.equal(v.ids.diaCuenta.textContent,'1 tarea');
  assert.deepEqual(v.ids.delDia.children.map(k=>k.className),['tarea']);
  // Un servidor que no manda tareas (o manda otra cosa) no rompe el calendario.
  for(const raro of [undefined,null,'x',[]]){
    const w=abre(()=>({...MES({[hoy]:[CITA(1,'Llamada','09:00')]}),tareas:raro}));
    w.E.pon('agenda');await w.espera();
    assert.deepEqual(casillaDe(w,hoy).children.slice(1).map(k=>k.textContent),['09:00 Llamada']);
    assert.equal(w.ids.diaCuenta.textContent,'1 cita');
  }
});

test('La pestaña de la agenda cuenta también lo que vence hoy y lo ya vencido',()=>{
  const v=abre();
  const cita=(n,mas={})=>({n,titulo:'Cita '+n,dia:iso(HOY),hora:'23:59',cuando:AHORA()+1200,lugar:'',...mas});
  const tres=[TAREA(3,'Mandar el acta',{para:'2026-01-01',dias:-3,plazo:'hace 3 días'}),TAREA(4,'Revisar',{para:iso(HOY),dias:0,plazo:'hoy'}),
              TAREA(5,'Sin fecha')];
  v.E.pinta({agenda:[cita(1)],tareas:TAREAS(tres)});
  assert.equal(v.ids.cAgenda.textContent,'3','la pestaña cuenta lo de hoy: la cita, lo vencido y lo que vence');
  // Lo que no tiene fecha no es de hoy: no cuenta.
  v.E.pinta({agenda:[],tareas:TAREAS([TAREA(5,'Sin fecha'),TAREA(6,'Otra')])});
  assert.equal(v.ids.cAgenda.hidden,true);
  // Y un servidor antiguo, sin tareas, no la rompe.
  v.E.pinta({agenda:[cita(1)]});
  assert.equal(v.ids.cAgenda.textContent,'1');
});

test('Si las tareas cambian con la agenda a la vista, el calendario se vuelve a pedir; si no cambian, no',async()=>{
  const v=abre(()=>MES());
  v.E.pinta({agenda:[],tareas:TAREAS([TAREA(1,'Una')])});       // lo primero que se sabe no pide nada
  v.E.pon('agenda');await v.espera();
  assert.equal(v.pedido.length,1);
  v.E.pinta({agenda:[],tareas:TAREAS([TAREA(1,'Una')])});await v.espera();
  assert.equal(v.pedido.length,1,'iguales: no se pide');
  v.E.pinta({agenda:[],tareas:TAREAS([TAREA(1,'Una'),TAREA(2,'Dos')])});await v.espera();
  assert.equal(v.pedido.length,2,'una nueva: el mes se vuelve a pedir');
  v.E.pon('ella');
  v.E.pinta({agenda:[],tareas:TAREAS([])});await v.espera();
  assert.equal(v.pedido.length,2,'fuera de la agenda no hace falta');
});

test('Al abrir la agenda, y cuando LIV la toca, se pide también lo que traen los paneles',async()=>{
  const v=abre(()=>MES());
  v.E.pon('agenda');await v.espera();
  assert.deepEqual(v.hecho,[['refresca']]);
  v.E.pon('agenda');await v.espera();                           // ya estaba a la vista
  assert.deepEqual(v.hecho,[['refresca']]);
  v.E.paso({tema:'agenda',ve:'apuntar tarea · Llamar a Luis'});await v.espera();
  assert.deepEqual(v.hecho,[['refresca'],['refresca']],'la tarea recién apuntada se ve al momento, no a los veinte segundos');
});

// ───── Los contactos ─────
const PERSONA=(n,nombre,mas={})=>({n,nombre,correo:'',empresa:'',telefono:'',nota:'',...mas});
const LUIS=PERSONA(2,'Luis Ortega',{correo:'luis@hidrotec.test',empresa:'Hidrotec',telefono:'600 111 222',nota:'instalador de la nave'});
const ANA=PERSONA(1,'Ana Ruiz',{telefono:'91 555 00 11'});
const ANGEL=PERSONA(3,'Ángel Díaz',{correo:'angel@estudio.test',empresa:'Estudio Díaz'});
const GENTE=(contactos=[ANA,ANGEL,LUIS],mas={})=>({contactos,total:contactos.length,sugeridos:[],ultimo:null,...mas});
const ficha=v=>Object.fromEntries(['pNombre','pCorreo','pTelefono','pEmpresa','pNota'].map(id=>[id,v.ids[id].value]));
const enviar=v=>v.ids.persona.onsubmit({preventDefault(){}});

test('El panel de contactos pide la lista al abrirse y la pinta por orden, con el primero en su ficha',async()=>{
  const v=abre(()=>GENTE());
  assert.match(v.ids.gente.textContent,/Mirando los contactos/);
  v.pestana('contactos').onclick();await v.espera();
  assert.equal(v.E.cual(),'contactos');
  assert.deepEqual(v.pedido,[{cual:'contactos'}]);
  assert.deepEqual(v.hecho,[],'no hace falta nada más: ni el tablero ni Claude');
  assert.equal(v.ids.genteCuenta.textContent,'3');
  const [ana,angel,luis]=v.ids.gente.children;
  assert.deepEqual([ana.className,angel.className,luis.className],['carta elegida','carta','carta']);
  assert.deepEqual(ana.children.map(k=>k.textContent),['AR','Ana Ruiz91 555 00 11']);
  assert.equal(angel.children[1].textContent,'Ángel DíazEstudio Díaz · angel@estudio.test');
  assert.equal(luis.children[1].textContent,'Luis OrtegaHidrotec · luis@hidrotec.test');
  // La ficha, con lo que se sabe de Ana: sin correo no hay a quién escribir.
  assert.deepEqual(ficha(v),{pNombre:'Ana Ruiz',pCorreo:'',pTelefono:'91 555 00 11',pEmpresa:'',pNota:''});
  assert.deepEqual([v.ids.personaSigla.textContent,v.ids.personaNombre.textContent,v.ids.personaGuarda.textContent],['AR','Ana Ruiz','Guardar']);
  assert.equal(v.ids.personaSuyos.hidden,true,'sin correos suyos a la vista, el hueco no se enseña');
  assert.deepEqual([v.ids.personaEscribe.hidden,v.ids.personaCorreos.hidden,v.ids.personaCita.hidden,v.ids.personaBorra.hidden],[true,true,false,false]);
  assert.equal(v.ids.personaDice.hidden,true);
  assert.match(v.ids.sugeridos.textContent,/saldrá aquí/);
});

test('Sin nadie apuntado el panel lo dice y la ficha está en blanco para el primero',async()=>{
  const v=abre(()=>GENTE([]));
  v.E.pon('contactos');await v.espera();
  assert.match(v.ids.gente.textContent,/Aún no hay nadie/);
  assert.equal(v.ids.genteCuenta.textContent,'');
  assert.deepEqual([v.ids.personaNombre.textContent,v.ids.personaSigla.textContent,v.ids.personaGuarda.textContent],['Nueva persona','+','Añadir']);
  assert.deepEqual([v.ids.personaEscribe.hidden,v.ids.personaCorreos.hidden,v.ids.personaCita.hidden,v.ids.personaBorra.hidden],[true,true,true,true]);
  assert.deepEqual(ficha(v),{pNombre:'',pCorreo:'',pTelefono:'',pEmpresa:'',pNota:''});
});

test('Buscar filtra lo que ya está en la ventana: sin tildes, por cualquier dato y sin pedir nada',async()=>{
  const v=abre(()=>GENTE());
  v.E.pon('contactos');await v.espera();
  const busca=texto=>{v.ids.genteBusca.value=texto;v.ids.genteBusca.oninput();return v.ids.gente.children.map(li=>li.children[1]?li.children[1].children[0].textContent:li.textContent)};
  assert.deepEqual(busca('hidro'),['Luis Ortega']);
  assert.equal(v.ids.genteCuenta.textContent,'1 de 3');
  assert.deepEqual(busca('ANGEL  estudio'),['Ángel Díaz']);
  assert.deepEqual(busca('555'),['Ana Ruiz']);
  assert.deepEqual(busca('instalador'),['Luis Ortega']);
  assert.deepEqual(busca('pepe'),['Nadie encaja con «pepe».']);
  assert.equal(v.ids.genteCuenta.textContent,'0 de 3');
  assert.equal(busca('').length,3);
  assert.equal(v.pedido.length,1);
  assert.equal(v.ids.pNombre.value,'Ana Ruiz','buscar no cambia a quién enseña la ficha');
});

test('Elegir a alguien llena su ficha, y lo que estás escribiendo no se pisa al refrescar',async()=>{
  const v=abre(()=>GENTE());
  v.E.pon('contactos');await v.espera();
  v.ids.gente.children[2].onclick();
  assert.equal(v.ids.gente.children[2].className,'carta elegida');
  assert.deepEqual(ficha(v),{pNombre:'Luis Ortega',pCorreo:'luis@hidrotec.test',pTelefono:'600 111 222',pEmpresa:'Hidrotec',pNota:'instalador de la nave'});
  assert.equal(v.ids.personaDe.textContent,'Hidrotec · instalador de la nave');
  assert.deepEqual([v.ids.personaEscribe.hidden,v.ids.personaCorreos.hidden],[false,false]);
  v.ids.pTelefono.value='600 999 999';                          // a medio escribir...
  v.E.paso({tema:'contactos',ve:'contactos'});await v.espera();  // ...y LIV mira los contactos
  assert.equal(v.pedido.length,2);
  assert.equal(v.ids.pTelefono.value,'600 999 999');
  v.ids.gente.children[0].onkeydown({key:'Enter'});              // con el teclado tambien se elige
  assert.equal(v.ids.pTelefono.value,'91 555 00 11');
});

test('Guardar manda lo que hay en la ficha, y lo que no vale se dice en ella',async()=>{
  let falla=null;
  const v=abre(()=>GENTE(),d=>falla||GENTE([{...ANA,...d.cambia},ANGEL,LUIS],{ultimo:1}));
  v.E.pon('contactos');await v.espera();
  v.ids.pCorreo.value='  ana@ruiz.test ';v.ids.pNota.value='la arquitecta';
  enviar(v);await v.espera();
  assert.deepEqual(v.hecho,[['contacto',{n:1,cambia:{nombre:'Ana Ruiz',correo:'ana@ruiz.test',telefono:'91 555 00 11',empresa:'',nota:'la arquitecta'}}]]);
  assert.equal(v.ids.gente.children[0].children[1].textContent,'Ana Ruizana@ruiz.test');
  assert.equal(v.ids.pCorreo.value,'ana@ruiz.test','la ficha queda con lo guardado, ya limpio');
  assert.equal(v.ids.personaEscribe.hidden,false);
  assert.equal(v.ids.personaDice.hidden,true);
  // El servidor dice que no: se ve junto a la ficha, y lo escrito sigue ahí para corregirlo.
  falla=new Error('«ana@» no es una dirección de correo. [CONTACTO_CORREO]');   // el puente le cuelga el código
  v.ids.pCorreo.value='ana@';
  enviar(v);await v.espera();
  assert.deepEqual([v.ids.personaDice.textContent,v.ids.personaDice.hidden],['«ana@» no es una dirección de correo.',false]);
  assert.equal(v.ids.pCorreo.value,'ana@');
  // Sin nombre no se pide nada.
  v.ids.pNombre.value='   ';
  enviar(v);await v.espera();
  assert.equal(v.hecho.length,2);
  assert.equal(v.ids.personaDice.textContent,'Hace falta su nombre.');
  assert.equal(v.ids.pNombre.enfocado,1);
});

test('«Nueva» deja la ficha en blanco, y al añadir a alguien queda elegido',async()=>{
  const MARTA=PERSONA(4,'Marta Gil',{correo:'marta@estudio.test'});
  const v=abre(()=>GENTE(),()=>GENTE([ANA,ANGEL,LUIS,MARTA],{ultimo:4}));
  v.E.pon('contactos');await v.espera();
  v.ids.personaNueva.onclick();
  assert.deepEqual(ficha(v),{pNombre:'',pCorreo:'',pTelefono:'',pEmpresa:'',pNota:''});
  assert.deepEqual([v.ids.personaNombre.textContent,v.ids.personaGuarda.textContent,v.ids.personaBorra.hidden],['Nueva persona','Añadir',true]);
  assert.equal(v.ids.pNombre.enfocado,1);
  assert.ok(v.ids.gente.children.every(li=>li.className==='carta'),'nadie elegido en la lista');
  // Un refresco no saca la ficha en blanco de donde está.
  v.E.paso({tema:'contactos'});await v.espera();
  assert.equal(v.ids.personaNombre.textContent,'Nueva persona');
  v.ids.pNombre.value='Marta Gil';v.ids.pCorreo.value='marta@estudio.test';
  enviar(v);await v.espera();
  assert.deepEqual(v.hecho.at(-1),['contacto',{pon:{nombre:'Marta Gil',correo:'marta@estudio.test',telefono:'',empresa:'',nota:''}}]);
  assert.equal(v.ids.gente.children[3].className,'carta elegida');
  assert.deepEqual([v.ids.personaNombre.textContent,v.ids.personaGuarda.textContent],['Marta Gil','Guardar']);
});

test('Borrar pide dos clics seguidos, y el primero se olvida solo',async()=>{
  const v=abre(()=>GENTE(),()=>GENTE([ANA,ANGEL]));
  v.E.pon('contactos');await v.espera();
  v.ids.personaBorra.onclick();
  assert.equal(v.ids.personaBorra.textContent,'¿Seguro? Pulsa otra vez');
  assert.deepEqual(v.hecho,[]);
  assert.equal(v.relojes.at(-1).ms,4000);
  v.pasaTiempo();
  assert.equal(v.ids.personaBorra.textContent,'Borrar','pasado el rato, vuelve a pedir los dos');
  v.ids.personaBorra.onclick();
  v.ids.gente.children[2].onclick();                             // ...y si eliges a otra persona, tampoco vale
  v.ids.personaBorra.onclick();
  assert.deepEqual(v.hecho,[]);
  v.ids.personaBorra.onclick();await v.espera();
  assert.deepEqual(v.hecho,[['contacto',{n:2,quita:true}]]);
  assert.deepEqual(v.ids.gente.children.map(li=>li.children[1].children[0].textContent),['Ana Ruiz','Ángel Díaz']);
  assert.equal(v.ids.personaNombre.textContent,'Ana Ruiz','borrado el elegido, la ficha pasa al primero');
});

test('Los botones de la ficha dicen la frase o la dejan empezada, con el nombre de esa persona',async()=>{
  const v=abre(()=>GENTE());
  v.E.pon('contactos');await v.espera();
  v.ids.gente.children[2].onclick();
  v.ids.personaEscribe.onclick();
  assert.deepEqual(v.hecho.at(-1),['escribe','Escribe un correo a Luis Ortega diciendo que ']);
  v.ids.personaCorreos.onclick();
  assert.deepEqual(v.hecho.at(-1),['di','Enséñame los últimos correos de Luis Ortega']);
  v.ids.personaCita.onclick();
  assert.deepEqual(v.hecho.at(-1),['escribe','Apunta una reunión con Luis Ortega el ']);
  assert.ok(v.hecho.every(([,frase])=>!frase.includes('@')),'la dirección no hace falta decirla: la pone LIV en este PC');
});

test('La ficha enseña lo último que te ha escrito esa persona, y un clic lo abre en el panel del correo',async()=>{
  const MALO='<img src=x onerror="alert(1)">';
  const suyos=[{n:7,carpeta:'Bandeja de entrada',asunto:'Mediciones de la planta 2',cuando:'hoy 10:00',momento:0,leido:false},
               {n:3,carpeta:'Bandeja de entrada',asunto:MALO,cuando:'ayer',momento:0,leido:true}];
  const v=abre(d=>d.cual==='contactos'?GENTE([ANA,{...LUIS,correos:suyos}]):({cuenta:CUENTA,lista:LISTA([CORREO(7,'Luis Ortega','Mediciones de la planta 2')]),
                                                                            abierto:d.abre?ABIERTO({n:7}):null}));
  v.E.pon('contactos');await v.espera();
  assert.equal(v.ids.personaSuyos.hidden,true);
  v.ids.gente.children[1].onclick();
  assert.equal(v.ids.personaSuyos.hidden,false);
  const [nuevo,viejo]=v.ids.personaUltimos.children;
  assert.deepEqual([nuevo.className,nuevo.children.map(k=>k.textContent)],['nueva',['Mediciones de la planta 2','sin leer · hoy 10:00']]);
  assert.deepEqual([viejo.className,viejo.children.map(k=>k.textContent)],['',[MALO,'ayer']]);
  assert.deepEqual([...new Set(v.ids.personaUltimos.etiquetas)].sort(),['b','em','li'],'el asunto entra como texto');
  // Escribir en la ficha y que lleguen correos nuevos no pisa lo escrito: la ficha se rellena solo si cambian sus datos.
  v.ids.pNota.value='a medias';
  v.E.paso({tema:'contactos'});await v.espera();
  assert.equal(v.ids.pNota.value,'a medias');
  nuevo.onclick();await v.espera();
  assert.equal(v.E.cual(),'correo');
  assert.deepEqual(v.pedido.at(-1),{cual:'correo',abre:7,carpeta:'Bandeja de entrada'},'se abre ese correo, no solo el buzón');
  assert.match(v.ids.abierto.textContent,/Reunión de obra/);
});

test('Quien te ha escrito se propone con su dirección a la vista y se guarda con un clic; su nombre entra como texto',async()=>{
  const MALO='<img src=x onerror="alert(1)">';
  const propone=[{nombre:'Marta Gil',correo:'marta@estudio.test'},{nombre:MALO,correo:'malo@malo.test'}];
  const v=abre(()=>GENTE([ANA],{sugeridos:propone}),()=>GENTE([ANA,PERSONA(4,'Marta Gil',{correo:'marta@estudio.test'})],{sugeridos:propone.slice(1),ultimo:4}));
  v.E.pon('contactos');await v.espera();
  const [marta,malo]=v.ids.sugeridos.children;
  assert.equal(marta.className,'carta propuesta');
  assert.deepEqual(marta.children.map(k=>k.textContent),['MG','Marta Gilmarta@estudio.test','Añadir']);
  assert.match(marta.children[2].title,/Marta Gil \(marta@estudio\.test\)/);
  assert.ok(malo.textContent.includes(MALO));
  assert.deepEqual([...new Set(v.ids.sugeridos.etiquetas)].sort(),['b','button','div','li','span'],'solo las piezas de la ventana');
  marta.children[2].onclick();await v.espera();
  assert.deepEqual(v.hecho,[['contacto',{pon:{nombre:'Marta Gil',correo:'marta@estudio.test'}}]]);
  assert.equal(v.ids.sugeridos.children.length,1);
  assert.equal(v.ids.personaNombre.textContent,'Marta Gil','recién guardada, su ficha queda abierta para completarla');
});

test('Un paso de LIV con los contactos abre su panel, y enseña elegido al que acaba de mirar',async()=>{
  let ultimo=2;
  const v=abre(()=>GENTE(undefined,{ultimo}));
  v.E.paso({tema:'contactos',ve:'contactos · Luis'});await v.espera();
  assert.equal(v.E.cual(),'contactos');
  assert.equal(v.ids.personaNombre.textContent,'Luis Ortega');
  // Si luego eliges tú a otra persona, un refresco con el mismo «último» no te la quita.
  v.ids.gente.children[0].onclick();
  v.E.paso({tema:'contactos',ve:'contactos'});await v.espera();
  assert.equal(v.ids.personaNombre.textContent,'Ana Ruiz');
  ultimo=3;
  v.E.paso({tema:'contactos',ve:'apuntar contacto · Ángel Díaz'});await v.espera();
  assert.equal(v.ids.personaNombre.textContent,'Ángel Díaz');
  assert.equal(v.pedido.length,3);
});

test('Una lista de contactos que no llega, o que llega rara, deja el panel como estaba',async()=>{
  let dice=GENTE();
  const v=abre(()=>dice);
  v.E.pon('contactos');await v.espera();
  for(const raro of [new Error('sin servidor'),null,{contactos:'muchos'},{}]){
    dice=raro;
    v.E.paso({tema:'contactos'});await v.espera();
    assert.equal(v.ids.gente.children.length,3);
    assert.equal(v.ids.personaNombre.textContent,'Ana Ruiz');
  }
});

test('En el correo abierto, a quien escribe se le guarda con un clic; y si ya es un contacto, se va a su ficha',async()=>{
  let remitente={nombre:'Juan Pérez',correo:'juan@acme.test',n:null};
  const JUAN=PERSONA(5,'Juan Pérez',{correo:'juan@acme.test'});
  const v=abre(d=>d.cual==='contactos'?GENTE([ANA,JUAN,LUIS]):({cuenta:CUENTA,lista:LISTA([CORREO(2,'Juan Pérez','Reunión de obra')]),abierto:ABIERTO(),remitente}),
               ()=>{remitente={...remitente,n:5};return GENTE([ANA,JUAN,LUIS],{ultimo:5})});
  v.E.pon('correo');await v.espera();
  let hacer=v.ids.abierto.children.at(-1);
  assert.deepEqual(hacer.children.map(b=>b.textContent),['Léemelo','Resúmelo','Responder','Guardar contacto']);
  assert.equal(hacer.children[3].title,'Guardar a Juan Pérez (juan@acme.test) en tus contactos');
  hacer.children[3].onclick();await v.espera();await v.espera();
  assert.deepEqual(v.hecho,[['contacto',{pon:{nombre:'Juan Pérez',correo:'juan@acme.test'}}]]);
  assert.deepEqual(v.pedido.at(-1),{cual:'correo'},'el buzón se vuelve a pintar: ya es un contacto');
  hacer=v.ids.abierto.children.at(-1);
  assert.deepEqual(hacer.children.map(b=>b.textContent),['Léemelo','Resúmelo','Responder','Ver su ficha']);
  hacer.children[3].onclick();await v.espera();
  assert.equal(v.E.cual(),'contactos');
  assert.equal(v.ids.personaNombre.textContent,'Juan Pérez');
});

test('Si guardar a quien escribe falla, se dice en el panel del correo',async()=>{
  const v=abre(()=>({cuenta:CUENTA,lista:LISTA([CORREO(2,'Juan Pérez','Reunión de obra')]),abierto:ABIERTO(),
                     remitente:{nombre:'Juan Pérez',correo:'juan@acme.test',n:null}}),()=>new Error('Ya hay un contacto que se llama así. [CONTACTO_YA]'));
  v.E.pon('correo');await v.espera();
  v.ids.abierto.children.at(-1).children[3].onclick();await v.espera();
  assert.deepEqual([v.ids.correoDice.textContent,v.ids.correoDice.hidden],['Ya hay un contacto que se llama así.',false]);
});


test('Una lista de contactos pedida antes de guardar no pisa lo guardado, llegue cuando llegue',async()=>{
  // La lista se pide; antes de que conteste, se guarda a alguien. La lista vieja llega después: no cuenta.
  const sueltas=[];
  const JUAN=PERSONA(5,'Juan Pérez',{correo:'juan@acme.test'});
  let primera=true;
  const v=abre(()=>{if(primera){primera=false;return GENTE([ANA,LUIS])}return new Promise(r=>sueltas.push(r))},
               ()=>GENTE([ANA,JUAN,LUIS],{ultimo:5}));
  v.E.pon('contactos');await v.espera();
  v.E.paso({tema:'contactos'});                                  // se pide otra vez, y tarda
  v.ids.personaNueva.onclick();
  v.ids.pNombre.value='Juan Pérez';v.ids.pCorreo.value='juan@acme.test';
  enviar(v);await v.espera();
  assert.equal(v.ids.personaNombre.textContent,'Juan Pérez');
  sueltas.shift()(GENTE([ANA,LUIS]));await v.espera();           // la respuesta vieja, por fin
  assert.equal(v.ids.gente.children.length,3,'Juan sigue en la lista');
  assert.equal(v.ids.personaNombre.textContent,'Juan Pérez');
  // Y al revés: si la lista se pide con un guardado a medias, al acabar se vuelve a pedir como ha quedado todo.
  const guardados=[];
  const w=abre(()=>GENTE([ANA,JUAN,LUIS]),()=>new Promise(r=>guardados.push(r)));
  w.E.pon('contactos');await w.espera();
  w.ids.pNota.value='la arquitecta';
  enviar(w);await w.espera();
  w.E.paso({tema:'contactos'});await w.espera();
  assert.equal(w.pedido.length,2);
  guardados.shift()(GENTE([ANA,LUIS]));await w.espera();await w.espera();
  assert.equal(w.pedido.length,3,'se cruzaron: se pide otra vez, ya con todo hecho');
});
