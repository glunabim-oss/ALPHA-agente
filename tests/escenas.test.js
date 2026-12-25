'use strict';
// node --test tests/escenas.test.js
// Las escenas de verdad (ui/escenas.js) contra una página fingida. Lo que se vigila:
// que la ventana cambia al panel del tema en el que ALPHA trabaja y solo a ese, que el
// calendario pinta el mes que es con sus citas, que el correo de otra gente entra como
// texto y nunca como página, y que un clic pide lo que dice y no otra cosa.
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
function abre(contesta=()=>null){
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
  const hecho=[], pedido=[], body=new El('body'), oye={};
  const manos={
    escena:async dato=>{pedido.push(plano(dato));const r=await contesta(plano(dato));if(r instanceof Error)throw r;return r},
    di:f=>hecho.push(['di',f]),escribe:t=>hecho.push(['escribe',t]),calla:()=>hecho.push(['calla']),
    cita:n=>hecho.push(['cita',n]),ponCorreo:()=>hecho.push(['ponCorreo']),refresca:()=>hecho.push(['refresca']),
    tarea:d=>hecho.push(['tarea',plano(d)])};
  const caja={
    document:{getElementById:id=>ids[id],createElement:tag=>new El(tag),body,
      querySelectorAll:que=>que==='#temas [data-escena]'?enTemas:que==='[data-escena]'?deEscena:que==='[data-di]'?deFrase:[],
      addEventListener:(que,fn)=>{(oye[que]=oye[que]||[]).push(fn)}},
    Date,Math,JSON,Object,String,Number,Array,Promise,
  };
  vm.createContext(caja);
  vm.runInContext(ui('escenas.js')+'\nthis.E=AlphaEscenas;',caja);
  const E=caja.E;
  E.arranca(manos);
  const espera=()=>new Promise(r=>setImmediate(r));
  const pestana=nombre=>enTemas.find(b=>b.dataset.escena===nombre);
  const tecla=(key,en)=>{for(const fn of oye.keydown||[])fn({key,target:{tagName:en||'BODY'}})};
  const clic=en=>{for(const fn of oye.click||[])fn({target:en})};
  return {E,ids,hecho,pedido,body,espera,pestana,deEscena,deFrase,tecla,clic};
}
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
  assert.deepEqual([...new Set(v.deEscena.map(b=>b.dataset.escena))].sort(),['agenda','archivos','charla','correo','ella','pc']);
  v.pestana('pc').onclick();
  assert.equal(v.E.cual(),'pc');
  assert.deepEqual(v.hecho.at(-1),['refresca'],'al abrir tu PC se piden sus medidas ya, sin esperar a la ronda');
  v.deEscena.find(b=>b.dataset.escena==='ella').onclick();
  assert.equal(v.E.cual(),'ella');
  assert.ok(v.deFrase.length>=4);
  v.deFrase[0].onclick();
  assert.deepEqual(v.hecho.at(-1),['di',v.deFrase[0].dataset.di]);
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

test('Si ALPHA toca la agenda con su panel ya a la vista, el mes se vuelve a pedir: acaba de cambiar',async()=>{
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
  const v=abre(d=>({cuenta:CUENTA,lista,abierto:d.abre?ABIERTO({adjuntos:[{nombre:'planos.pdf',peso:'1,2 MB'}]}):null}));
  v.E.pon('correo');await v.espera();
  v.ids.correos.children[0].onclick();
  assert.equal(v.ids.correoDice.textContent,'Abriendo el correo…');
  await v.espera();
  assert.deepEqual(v.pedido.at(-1),{cual:'correo',abre:2,carpeta:'Bandeja de entrada'});
  assert.equal(v.ids.correos.children[0].className,'carta nueva elegida');
  const [sobre,adjuntos,texto,hacer]=v.ids.abierto.children;
  assert.match(sobre.textContent,/^Reunión de obraDe Juan Pérez <juan@acme\.test>Para Ana Ruiz/);
  assert.equal(adjuntos.textContent,'planos.pdf · 1,2 MB');
  assert.equal(texto.textContent,'Hola Ana:\n\n¿El jueves a las 10?');
  assert.deepEqual(hacer.children.map(b=>b.textContent),['Léemelo','Resúmelo','Responder','Guardar adjuntos']);
  hacer.children[0].onclick();
  assert.deepEqual(v.hecho.at(-1),['di','Léeme el correo n.º 2 de «Bandeja de entrada»']);
  hacer.children[1].onclick();
  assert.deepEqual(v.hecho.at(-1),['di','Resúmeme el correo n.º 2 de «Bandeja de entrada»']);
  // Responder no manda nada: deja la frase empezada para que digas qué contestar.
  hacer.children[2].onclick();
  assert.deepEqual(v.hecho.at(-1),['escribe','Responde a el correo n.º 2 de «Bandeja de entrada» diciendo que ']);
  hacer.children[3].onclick();
  assert.deepEqual(v.hecho.at(-1),['di','Guarda los adjuntos de el correo n.º 2 de «Bandeja de entrada»']);
});

test('Lo que trae un correo entra como texto: ni su asunto ni su cuerpo crean nada en la página',async()=>{
  const MALO='<img src=x onerror="alert(1)"><script>alert(2)</script>';
  const v=abre(d=>({cuenta:CUENTA,lista:LISTA([CORREO(2,MALO,MALO)]),abierto:d.abre?ABIERTO({asunto:MALO,de:MALO,para:MALO,texto:MALO,
                    adjuntos:[{nombre:MALO,peso:'1 KB'}]}):null}));
  v.E.pon('correo');await v.espera();
  v.ids.correos.children[0].onclick();await v.espera();
  const etiquetas=[...v.ids.correos.etiquetas,...v.ids.abierto.etiquetas];
  assert.deepEqual([...new Set(etiquetas)].sort(),['#text','b','button','div','em','h4','li','p','span'],'solo las piezas de la ventana');
  assert.equal(v.ids.abierto.children[2].textContent,MALO,'el cuerpo, tal cual, como texto');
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

// ───── Lo que trae el tablero: las fichas junto a ella y las cuentas de las pestañas ─────
const AHORA=()=>Math.floor(Date.now()/1000);
test('La ficha de tu día enseña lo de hoy y lo de mañana, y sin nada cerca no existe',()=>{
  const v=abre();
  const manana=iso(new Date(Date.now()+86400000)), lejos=iso(new Date(Date.now()+9*86400000));
  v.E.pinta({agenda:[]});
  assert.equal(v.ids.fichaDia.hidden,true);
  v.E.pinta({agenda:[{n:1,titulo:'Llamada',dia:iso(HOY),hora:'23:59',cuando:AHORA()+1200,lugar:'Sala 2'},
                     {n:2,titulo:'Entrega',dia:manana,hora:'',cuando:AHORA()+90000},
                     {n:3,titulo:'Curso',dia:lejos,hora:'09:00',cuando:AHORA()+800000}]});
  assert.equal(v.ids.fichaDia.hidden,false);
  assert.deepEqual(v.ids.hoy.children.map(k=>k.children.map(x=>x.textContent)),
                   [['23:59','Llamada · Sala 2','en 20 min'],['mañana','Entrega','']]);
  assert.equal(v.ids.cAgenda.textContent,'1','en la pestaña, las de hoy');
  assert.equal(v.ids.cAgenda.hidden,false);
  v.E.pinta({agenda:[{n:3,titulo:'Curso',dia:lejos,hora:'09:00',cuando:AHORA()+800000}]});
  assert.equal(v.ids.fichaDia.hidden,true);
  assert.equal(v.ids.cAgenda.hidden,true);
});

test('La ficha de correo nuevo enseña el último sin leer, y «Léemelo» pide ese correo',()=>{
  const v=abre();
  v.E.pinta({correo:{puesta:true,sin_leer:null,ultimo:null}});          // aún no se ha mirado el buzón
  assert.equal(v.ids.fichaCorreo.hidden,true);
  assert.equal(v.ids.cCorreo.hidden,true);
  v.ids.correoLee.onclick();
  assert.deepEqual(v.hecho,[],'sin correo que leer, el botón no pide nada');
  v.E.pinta({correo:{puesta:true,sin_leer:2,ultimo:{n:5,quien:'Luis Ortega',asunto:'Mediciones de la planta 2',cuando:'hoy 09:10'}}});
  assert.equal(v.ids.fichaCorreo.hidden,false);
  assert.deepEqual(['correoNuevos','correoSigla','correoQuien','correoAsunto','correoCuando'].map(id=>v.ids[id].textContent),
                   ['2 sin leer','LO','Luis Ortega','Mediciones de la planta 2','hoy 09:10']);
  assert.equal(v.ids.cCorreo.textContent,'2');
  v.ids.correoLee.onclick();
  assert.deepEqual(v.hecho.at(-1),['di','Léeme el correo n.º 5 de la bandeja de entrada']);
  v.E.pinta({correo:{puesta:true,sin_leer:0,ultimo:null}});
  assert.equal(v.ids.fichaCorreo.hidden,true);
  assert.equal(v.ids.cCorreo.hidden,true);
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

test('La ficha de tu día enseña, bajo las citas, las tareas más urgentes con su casilla',()=>{
  const v=abre();
  const cita=(n,mas={})=>({n,titulo:'Cita '+n,dia:iso(HOY),hora:'23:59',cuando:AHORA()+1200,lugar:'',...mas});
  const tres=[TAREA(3,'Mandar el acta',{para:'2026-01-01',dias:-3,plazo:'hace 3 días'}),TAREA(4,'Revisar',{para:iso(HOY),dias:0,plazo:'hoy'}),
              TAREA(5,'Sin fecha')];
  v.E.pinta({agenda:[cita(1)],tareas:TAREAS(tres)});
  assert.equal(v.ids.fichaDia.hidden,false);
  assert.deepEqual(v.ids.hoy.children.map(k=>[k.className,k.children.at(-1).textContent]),
                   [['','en 20 min'],['tarea vencida','vencida hace 3 días'],['tarea','hoy']]);
  assert.equal(v.ids.diaTareas.textContent,'1 tarea vencida');
  assert.equal(v.ids.cAgenda.textContent,'3','la pestaña cuenta lo de hoy: la cita, lo vencido y lo que vence');
  v.ids.hoy.children[1].children[0].onclick(CLIC);
  assert.deepEqual(v.hecho.at(-1),['tarea',{n:3,hecha:true}]);
  // Con tres citas cerca solo cabe una tarea: la ficha no crece sin fin.
  v.E.pinta({agenda:[cita(1),cita(2),cita(3)],tareas:TAREAS(tres)});
  assert.deepEqual(v.ids.hoy.children.map(k=>k.className),['','','','tarea vencida']);
  // Sin citas, las tareas bastan para que la ficha exista; y sin fecha, se cuentan a secas.
  v.E.pinta({agenda:[],tareas:TAREAS([TAREA(5,'Sin fecha'),TAREA(6,'Otra')])});
  assert.equal(v.ids.fichaDia.hidden,false);
  assert.deepEqual(v.ids.hoy.children.map(k=>k.children.length),[2,2],'sin plazo no hay segunda línea');
  assert.equal(v.ids.diaTareas.textContent,'2 tareas');
  assert.equal(v.ids.cAgenda.hidden,true);
  v.E.pinta({agenda:[],tareas:TAREAS([TAREA(4,'Revisar',{para:iso(HOY),dias:0,plazo:'hoy'}),TAREA(7,'Otra de hoy',{para:iso(HOY),dias:0,plazo:'hoy'})])});
  assert.equal(v.ids.diaTareas.textContent,'2 tareas para hoy');
  // Sin nada de nada, no existe.
  v.E.pinta({agenda:[],tareas:TAREAS([])});
  assert.equal(v.ids.fichaDia.hidden,true);
  assert.equal(v.ids.diaTareas.textContent,'');
  // Y un servidor antiguo, sin tareas, no la rompe.
  v.E.pinta({agenda:[cita(1)]});
  assert.deepEqual(v.ids.hoy.children.map(k=>k.className),['']);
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

test('Al abrir la agenda, y cuando ALPHA la toca, se pide también lo que traen los paneles',async()=>{
  const v=abre(()=>MES());
  v.E.pon('agenda');await v.espera();
  assert.deepEqual(v.hecho,[['refresca']]);
  v.E.pon('agenda');await v.espera();                           // ya estaba a la vista
  assert.deepEqual(v.hecho,[['refresca']]);
  v.E.paso({tema:'agenda',ve:'apuntar tarea · Llamar a Luis'});await v.espera();
  assert.deepEqual(v.hecho,[['refresca'],['refresca']],'la tarea recién apuntada se ve al momento, no a los veinte segundos');
});
