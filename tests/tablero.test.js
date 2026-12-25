'use strict';
// node --test tests/tablero.test.js
// Los paneles de verdad (ui/tablero.js) contra una página fingida. Lo que se vigila:
// que lo que no se mide no se pinta, que un clic pide abrir lo que dice y no otra
// cosa, que un permiso que esperaba y luego se hace es UN paso y no dos, y que una
// lista que no cambia no se vuelve a pintar (si no, parpadea y pierde el foco).
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

const ui=name=>fs.readFileSync(path.join(__dirname,'../ui',name),'utf8');
const html=ui('index.html');

class El{
  constructor(tag='div'){
    this.tag=tag;this.children=[];this._texto='';this.hidden=false;this.className='';this.title='';
    this.attrs={};this.dataset={};this.offsetParent={};this.tabIndex=-1;this.value='';this.disabled=false;
    const vars={};
    this.style={vars,setProperty:(k,v)=>{vars[k]=v},height:''};
    const clases=new Set();
    this.classList={toggle:(c,si)=>{si?clases.add(c):clases.delete(c)},contains:c=>clases.has(c)};
  }
  append(...k){this.children.push(...k)}
  replaceChildren(...k){this.children=[...k]}
  setAttribute(k,v){this.attrs[k]=String(v)}
  get textContent(){return this._texto+this.children.map(k=>k.textContent).join('')}
  set textContent(v){this._texto=String(v);this.children=[]}
}

function abre(){
  const ids=Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,new El()]));
  for(const [,id] of html.matchAll(/<[^>]*\bid="([^"]+)"[^>]*\bhidden\b[^>]*>/g))ids[id].hidden=true;
  // Los botones que la página trae ya escritos: las teclas de sonido y las frases a un clic.
  for(const [,accion] of html.matchAll(/data-accion="([^"]+)"/g)){const b=new El('button');b.dataset.accion=accion;ids.sonido.append(b)}
  const frases=html.slice(html.indexOf('id="rapidas"'));
  for(const [,frase] of frases.slice(0,frases.indexOf('</div>')).matchAll(/<button[^>]*>([^<]+)<\/button>/g)){
    const b=new El('button');b.textContent=frase;ids.rapidas.append(b)}
  const hecho=[];
  const manos={abre:(...a)=>hecho.push(['abre',...a]),tecla:a=>hecho.push(['tecla',a]),
               ventanas:v=>hecho.push(['ventanas',v]),di:f=>hecho.push(['di',f]),
               // El tiempo: lo que la búsqueda contesta lo pone cada prueba en `ciudades`.
               tiempoBusca:async c=>{hecho.push(['busca',c]);if(caja.ciudades instanceof Error)throw caja.ciudades;return {lugares:caja.ciudades||[]}},
               tiempoPon:s=>hecho.push(['pon',JSON.parse(JSON.stringify(s))]),tiempoQuita:()=>hecho.push(['quita']),
               encargoPara:n=>hecho.push(['para',n]),encargoVer:e=>hecho.push(['ver',e]),
               rutinaQuita:n=>hecho.push(['quita-rutina',n]),cita:n=>hecho.push(['cita',n]),
               tarea:d=>hecho.push(['tarea',JSON.parse(JSON.stringify(d))])};
  let reloj=1000;
  const caja={
    document:{getElementById:id=>ids[id],createElement:tag=>new El(tag),createElementNS:(_,tag)=>new El(tag),hidden:false},
    performance:{now:()=>reloj},Date,Math,JSON,Object,String,Number,Array,
    setTimeout:()=>0,clearTimeout(){},setInterval:()=>0,requestAnimationFrame:()=>0,
    AlphaCara:{nivel:()=>0},
  };
  vm.createContext(caja);
  vm.runInContext(ui('tablero.js')+'\nthis.T=AlphaTablero;',caja);
  const T=caja.T;
  T.arranca(manos);
  const textos=id=>ids[id].children.map(k=>k.textContent);
  return {T,ids,hecho,textos,pasa:ms=>{reloj+=ms},caja};
}
const AHORA=()=>Math.floor(Date.now()/1000);
const VIVO=()=>({
  sistema:{cpu:23.4,mem:{usada:14.2,total:23.8},grafica:{uso:18,usada:2.1,total:12,grados:52},
           disco:{letra:'C:',libre:312,total:930},red:{baja:2516582,sube:40960}},
  pendientes:[{texto:'Llamar al proveedor',cuando:AHORA()+600,dicho:'hoy a las 10:10'},
              {texto:'Enviar planos',cuando:AHORA()+90000,dicho:'mañana'}],
  accesos:[{nombre:'Revit 2026',clase:'programa'},{nombre:'Proyectos',clase:'ruta'},{nombre:'youtube.com',clase:'pagina'}],
  ventanas:{ver:true,delante:'Planta2.rvt - Revit',otras:['Excel','Outlook'],cuantas:3},
  archivos:[{nombre:'Planta2_clima.rvt',que:'abierto',cuando:AHORA()-30},{nombre:'notas',que:'escrito',cuando:AHORA()-600}],
});

test('Las cifras se dicen como las lee una persona',()=>{
  const {tasa,hace,cita,inicial,tipo,parte,gigas,miles}=abre().T._;
  assert.deepEqual([tasa(0),tasa(40960),tasa(2516582),tasa(-5)],['0 KB/s','40 KB/s','2,4 MB/s','0 KB/s']);
  assert.deepEqual([gigas(14.2),gigas(12),gigas(312.4),gigas(0.84)],['14,2','12','312','0,8']);
  assert.deepEqual([miles(17231),miles(100000),miles(950),miles(undefined)],['17.231','100.000','950','0']);
  assert.deepEqual([tipo('Planta2_clima.rvt'),tipo('Cálculo.xlsx'),tipo('notas'),tipo('.gitignore'),tipo('a.b.docx')],
                   ['RVT','XLS','···','···','DOC']);
  assert.deepEqual([inicial('Revit 2026','programa'),inicial('Proyectos','ruta'),inicial('youtube.com','pagina'),inicial('','programa')],
                   ['R','▤','◎','·']);
  assert.deepEqual([...parte('abrir · Revit')],['abrir','Revit']);
  assert.deepEqual([...parte('mirar la pantalla')],['mirar la pantalla','']);
  const s=d=>d.getTime()/1000, hoy=new Date(2026,11,24,10,0);
  assert.equal(hace(s(new Date(2026,11,24,9,59,30)),s(hoy)),'ahora');
  assert.equal(hace(s(new Date(2026,11,24,9,48)),s(hoy)),'hace 12 min');
  assert.equal(hace(s(new Date(2026,11,24,7,5)),s(hoy)),'07:05');
  assert.equal(hace(s(new Date(2026,11,23,23,30)),s(hoy)),'ayer');
  assert.equal(hace(s(new Date(2026,11,3,12,0)),s(hoy)),'03/12');
  assert.equal(cita(s(new Date(2026,11,24,11,13)),s(hoy)),'hoy 11:13');
  assert.equal(cita(s(new Date(2026,11,25,9,0)),s(hoy)),'mañana 09:00');
  assert.equal(cita(s(new Date(2027,0,4,17,30)),s(hoy)),'04/01 17:30');
  assert.equal(cita(s(new Date(2026,11,24,9,0)),s(hoy)),'ya');
});

test('El equipo se pinta con lo que se mide, y lo que no se mide no aparece',()=>{
  const v=abre();
  const filas=v.ids.sistema.children;
  assert.equal(filas.length,5);
  assert.ok(filas.every(f=>f.hidden),'antes de medir no hay ninguna fila');
  v.T.pinta(VIVO());
  assert.deepEqual(filas.map(f=>[f.children[0].textContent,f.children[2].textContent]),
    [['Procesador','23 %'],['Memoria','14,2 de 23,8 GB'],['Gráfica','18 % · 52 °C'],['Disco C:','312 GB libres'],['Red','↓ 2,4 MB/s']]);
  assert.equal(filas[2].title,'Memoria de la gráfica: 2,1 de 12 GB');
  assert.equal(filas[4].title,'Sube: 40 KB/s');
  // Un PC sin NVIDIA y una primera lectura sin procesador ni red: esas filas se esconden, las otras siguen.
  v.T.pinta({...VIVO(),sistema:{mem:{usada:6,total:8},disco:{letra:'C:',libre:40,total:240}}});
  assert.deepEqual(filas.map(f=>f.hidden),[true,false,true,false,true]);
  // Una tarjeta que no dice su uso: se enseña su memoria.
  v.T.pinta({...VIVO(),sistema:{grafica:{usada:2.1,total:12}}});
  assert.equal(filas[2].children[2].textContent,'2,1 de 12 GB');
});

test('La gráfica de cada fila crece con cada lectura y no pasa de cuarenta',()=>{
  const v=abre();
  const linea=()=>v.ids.sistema.children[0].children[1].children[1].attrs.d||'';
  v.T.pinta(VIVO());
  assert.equal(linea(),'','con un solo punto no hay línea');
  v.T.pinta(VIVO());
  assert.equal(linea().split('L').length,2);
  for(let i=0;i<60;i++)v.T.pinta(VIVO());
  assert.equal(linea().split('L').length,40);
  assert.ok(!/NaN|Infinity/.test(linea()));
});

test('Pendientes, accesos y archivos: lo que hay, y un clic pide abrir justo eso',()=>{
  const v=abre();
  const vivo=VIVO();
  v.T.pinta(vivo);
  assert.equal(v.ids.nPendientes.textContent,'2');
  assert.equal(v.ids.pPendientes.hidden,false);
  // El primer aviso es para dentro de diez minutos: casi siempre «hoy», pero si la prueba corre en los
  // diez minutos antes de medianoche ya cae en «mañ». Se espera el día que de verdad le toca.
  const toca=new Date(vivo.pendientes[0].cuando*1000).toDateString()===new Date().toDateString()?'hoy':'mañana';
  assert.match(v.textos('pendientes')[0],new RegExp('^●Llamar al proveedor'+toca+' \\d\\d:\\d\\d$'));
  assert.match(v.textos('pendientes')[1],/^○Enviar planos/);
  assert.deepEqual(v.textos('accesos'),['RRevit 2026','▤Proyectos','◎youtube.com']);
  v.ids.accesos.children[1].onclick();
  assert.deepEqual(v.textos('archivos'),['RVTPlanta2_clima.rvtahora','···notashace 10 min']);
  v.ids.archivos.children[1].onclick();
  v.ids.archivos.children[0].onkeydown({key:'Enter'});
  v.ids.archivos.children[0].onkeydown({key:'a'});
  assert.deepEqual(v.hecho,[['abre','acceso',1,'Proyectos'],['abre','archivo',1,'notas'],['abre','archivo',0,'Planta2_clima.rvt']]);
});

test('La agenda: lo próximo, con su día y su hora, y un clic la abre en el calendario del PC',()=>{
  const v=abre();
  const hoy=new Date(),dia=n=>{const d=new Date(hoy.getFullYear(),hoy.getMonth(),hoy.getDate()+n);
    return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0')};
  const lejos=dia(20).split('-');
  v.T.pinta({...VIVO(),agenda:[
    {n:4,titulo:'Vacaciones',dia:dia(0),hora:'',fin:'',cuando:AHORA()-90000,dicho:'del lunes al viernes · «Vacaciones»'},
    {n:1,titulo:'Reunión de obra',dia:dia(0),hora:'10:00',fin:'11:00',cuando:AHORA()-600,dicho:'hoy, de 10:00 a 11:00 · «Reunión de obra»'},
    {n:2,titulo:'Dentista',dia:dia(0),hora:'12:30',fin:'13:15',cuando:AHORA()+1800,dicho:'x'},
    {n:5,titulo:'Visita',dia:dia(0),hora:'19:00',fin:'20:00',cuando:AHORA()+7200,dicho:'x'},
    {n:3,titulo:'Entrega',dia:dia(1),hora:'',fin:'',cuando:AHORA()+50000,dicho:'x'},
    {n:6,titulo:'Revisión',dia:dia(1),hora:'09:00',fin:'10:00',cuando:AHORA()+60000,dicho:'x'},
    {n:7,titulo:'Lejana',dia:dia(20),hora:'08:15',fin:'09:15',cuando:AHORA()+20*86400,dicho:'x'}]});
  assert.equal(v.ids.nAgenda.textContent,'lo próximo');
  assert.deepEqual(v.textos('agenda').slice(0,6),['●Vacacioneshoy','●Reunión de obraahora','●Dentistahoy 12:30',
    '○Visitahoy 19:00','○Entregamañana','○Revisiónmañana 09:00']);
  assert.equal(v.textos('agenda')[6],'○Lejana'+lejos[2]+'/'+lejos[1]+' 08:15');
  assert.match(v.ids.agenda.children[1].title,/^hoy, de 10:00 a 11:00 · «Reunión de obra» · clic: abrirla en tu programa de calendario$/);
  v.ids.agenda.children[1].onclick();
  v.ids.agenda.children[4].onkeydown({key:'Enter'});
  v.ids.agenda.children[4].onkeydown({key:'a'});
  assert.deepEqual(v.hecho,[['cita',1],['cita',3]]);
  v.T.pinta({...VIVO(),agenda:[]});
  assert.equal(v.ids.nAgenda.textContent,'');
  assert.match(v.textos('agenda')[0],/Nada apuntado/);
  v.T.pinta(VIVO());
  assert.match(v.textos('agenda')[0],/Nada apuntado/,'un servidor viejo que no manda agenda no rompe el panel');
});

test('Sin nada que enseñar lo dice, en vez de dejar un hueco',()=>{
  const v=abre();
  v.T.pinta({sistema:{},pendientes:[],accesos:[],ventanas:null,archivos:[]});
  assert.equal(v.ids.nPendientes.textContent,'');
  assert.equal(v.ids.pPendientes.hidden,true,'sin avisos, su panel no ocupa sitio');
  assert.match(v.textos('agenda')[0],/Nada apuntado\. Dime «apúntame una reunión el jueves a las 10» o «recuérdame en 20 minutos…»/);
  assert.match(v.textos('archivos')[0],/Todavía no he abierto/);
  assert.equal(v.ids.pVentanas.hidden,true,'fuera de Windows no hay panel de ventanas');
  assert.match(v.textos('ahora')[0],/paso a paso/);
  assert.equal(v.ids.ahoraQue.textContent,'última orden');
});

test('Las ventanas: la de delante primero, y un botón para dejar de mirarlas',()=>{
  const v=abre();
  v.T.pinta(VIVO());
  assert.equal(v.ids.pVentanas.hidden,false);
  assert.equal(v.ids.nVentanas.textContent,'3 ventanas');
  assert.deepEqual(v.textos('ventanas'),['Planta2.rvt - Revit','ExcelOutlook']);
  assert.equal(v.ids.verVentanas.textContent,'ocultar');
  v.ids.verVentanas.onclick();
  v.T.pinta({...VIVO(),ventanas:{ver:false}});
  assert.equal(v.ids.nVentanas.textContent,'oculto');
  assert.deepEqual(v.textos('ventanas'),['No estoy mirando tus ventanas.']);
  assert.equal(v.ids.verVentanas.textContent,'mostrar');
  v.ids.verVentanas.onclick();
  assert.deepEqual(v.hecho,[['ventanas',false],['ventanas',true]]);
  v.T.pinta({...VIVO(),ventanas:{ver:true,delante:'',otras:[],cuantas:0}});
  assert.deepEqual(v.textos('ventanas'),['No hay ninguna ventana abierta.']);
  v.T.pinta({...VIVO(),ventanas:{ver:true,delante:'Bloc de notas',otras:[],cuantas:1}});
  assert.equal(v.ids.nVentanas.textContent,'1 ventana');
});

test('Una lista que no ha cambiado no se vuelve a pintar',()=>{
  const v=abre();
  const datos=VIVO();
  v.T.pinta(datos);
  const antes=[v.ids.accesos.children[0],v.ids.archivos.children[0],v.ids.pendientes.children[0],v.ids.ventanas.children[0]];
  v.T.pinta(JSON.parse(JSON.stringify(datos)));
  assert.deepEqual([v.ids.accesos.children[0]===antes[0],v.ids.archivos.children[0]===antes[1],
                    v.ids.pendientes.children[0]===antes[2],v.ids.ventanas.children[0]===antes[3]],[true,true,true,true]);
  v.T.pinta({...datos,accesos:[{nombre:'Excel',clase:'programa'}]});
  assert.notEqual(v.ids.accesos.children[0],antes[0]);
  assert.equal(v.ids.archivos.children[0],antes[1]);
});

test('Una orden se cuenta paso a paso, con lo que tardó cada uno',()=>{
  const v=abre();
  v.T.orden('  abre revit   y mira la pantalla ');
  assert.equal(v.ids.ahoraQue.textContent,'en marcha');
  assert.deepEqual(v.textos('ahora'),['«abre revit y mira la pantalla»']);
  v.pasa(1200);v.T.paso({ve:'abrir · Revit',ok:true,sale:false});
  v.pasa(2600);v.T.paso({ve:'mirar la pantalla',ok:false,dice:'No he podido.',sale:true});
  assert.deepEqual(v.textos('ahora').slice(1),['✓abrirRevit1,2 s','✕mirar la pantallafalló']);
  assert.equal(v.ids.ahora.children[2].className,'sale','lo que sale del PC va marcado');
  assert.match(v.ids.ahora.children[2].title,/No he podido/);
  v.T.fin({segundos:4.31});
  assert.equal(v.ids.ahoraQue.textContent,'en 4,3 s');
  v.T.tiempos(['pensar 2,1 s','voz 1,0 s','total 4,3 s']);
  assert.equal(v.textos('ahora').at(-1),'pensar 2,1 s · voz 1,0 s · total 4,3 s');
  assert.equal(v.ids.ahora.children.at(-1).className,'cuenta');
  v.T.orden('otra cosa');
  assert.deepEqual(v.textos('ahora'),['«otra cosa»'],'la cuenta de la orden anterior no se arrastra');
  for(let i=0;i<12;i++)v.T.paso({ve:'paso '+i,ok:true});
  assert.equal(v.ids.ahora.children.length,8,'la orden y los siete últimos pasos');
  assert.match(v.textos('ahora').at(-1),/paso 11/);
});

test('Lo que espera tu clic y luego se hace es un solo paso',()=>{
  const v=abre();
  v.T.orden('cierra chrome');
  v.T.paso({ve:'cerrar Chrome',espera:true});
  v.T.fin({segundos:.4});
  assert.equal(v.ids.ahoraQue.textContent,'espera tu clic','no está hecha mientras algo espera');
  assert.deepEqual(v.textos('ahora').slice(1),['◌cerrar Chromeespera tu clic']);
  v.pasa(3000);v.T.paso({decide:true});
  v.pasa(500);v.T.paso({ve:'cerrar Chrome',ok:true});
  assert.deepEqual(v.textos('ahora').slice(1),['✓cerrar Chrome3,0 s']);
  // Aprobada, pero Windows no pudo: se ve el fallo, en el mismo paso.
  v.T.orden('borra temporales');
  v.T.paso({ve:'ejecutar una orden',espera:true});
  v.T.paso({decide:true});
  v.T.paso({ve:'ejecutar una orden',ok:false,dice:'Acceso denegado.'});
  assert.deepEqual(v.textos('ahora').slice(1),['✕ejecutar una ordenfalló']);
  // Y si la dejas, se dice que la dejaste tú: no que falló.
  v.T.orden('apaga el pc');
  v.T.paso({ve:'apagar',espera:true});
  v.T.paso({decide:false});
  v.T.paso({ve:'apagar',ok:false,dice:'No lo has aprobado.'});
  assert.deepEqual(v.textos('ahora').slice(1),['✕apagarlo dejaste']);
  v.T.paso({decide:true});                         // un clic sin nada esperando no rompe nada
  assert.equal(v.ids.ahora.children.length,2);
});

test('Los sentidos: el equipo va con el sistema, y el resto en su panel',()=>{
  const v=abre();
  v.T.sentidos([{t:'cerebro',v:'Haiku'},{t:'oído',v:'en línea'},{t:'equipo',v:'Intel Core i5 · 24 GB'}]);
  assert.deepEqual(v.textos('sentidos'),['cerebroHaiku','oídoen línea']);
  assert.equal(v.ids.equipo.textContent,'Intel Core i5 · 24 GB');
  assert.equal(v.ids.equipo.hidden,false);
  v.T.sentidos([{t:'cerebro',v:'Opus'}]);
  assert.equal(v.ids.equipo.hidden,true);
  v.T.sentidos(null);
  assert.deepEqual(v.textos('sentidos'),[]);
});

test('El mes: lo de Claude en dólares y lo de ElevenLabs con su barra',()=>{
  const v=abre();
  assert.equal(v.ids.mesVoz.hidden,true);
  v.T.mes({claude:1.514});
  assert.equal(v.ids.mesClaude.textContent,'1,51 $');
  assert.equal(v.ids.mesVoz.hidden,true,'sin clave de ElevenLabs no se enseña');
  v.T.mes({voz:{usados:17231,tope:100000}});
  assert.equal(v.ids.mesVoz.hidden,false);
  assert.equal(v.ids.mesVozDice.textContent,'17.231 de 100.000 créditos');
  assert.equal(v.ids.mesVozBarra.style.vars['--w'],'17.2%');
  assert.equal(v.ids.mesVoz.classList.contains('cae'),false);
  assert.equal(v.ids.mesClaude.textContent,'1,51 $','lo uno no borra lo otro');
  v.T.mes({voz:{usados:95000,tope:100000}});
  assert.equal(v.ids.mesVoz.classList.contains('cae'),true,'cerca del tope, avisa');
  v.T.mes({voz:{usados:500,tope:0}});
  assert.equal(v.ids.mesVozDice.textContent,'500 créditos');
  assert.equal(v.ids.mesVozBarra.style.vars['--w'],'0.0%');
  v.T.mes({voz:null});
  assert.equal(v.ids.mesVoz.hidden,true);
});

test('Las teclas de sonido y las frases a un clic piden lo que dicen',()=>{
  const v=abre();
  assert.equal(v.ids.sonido.children.length,6);
  for(const b of v.ids.sonido.children)b.onclick();
  assert.deepEqual(v.hecho.map(h=>h[1]),['anterior','pausar_o_reanudar','siguiente','bajar_volumen','silenciar','subir_volumen']);
  assert.equal(v.ids.rapidas.children.length,4);
  v.ids.rapidas.children[0].onclick();
  assert.deepEqual(v.hecho.at(-1),['di','¿Qué tengo hoy?']);
});

test('El saludo va con la hora, y la onda de su voz tiene sus barras',()=>{
  const v=abre(), {saludo}=v.T._;
  assert.deepEqual([0,5,6,12,13,20,21,23].map(saludo),
    ['Buenas noches.','Buenas noches.','Buenos días.','Buenos días.','Buenas tardes.','Buenas tardes.','Buenas noches.','Buenas noches.']);
  assert.equal(v.ids.hola.textContent,saludo(new Date().getHours()),'al abrir ya saluda según la hora');
  assert.equal(v.ids.onda.children.length,28);
});

test('El micrófono: se ve cuánto entra, y sin nivel dice que está cerrado',()=>{
  const v=abre();
  v.T.micro(.5);
  assert.equal(v.ids.micro.style.vars['--w'],'50%');
  assert.equal(v.ids.microDice.textContent,'te oigo');
  v.T.micro(.01);
  assert.equal(v.ids.microDice.textContent,'abierto');
  v.T.micro(7);v.T.micro('x');
  assert.equal(v.ids.micro.style.vars['--w'],'0%');
});

test('Si el panel de tu PC no está a la vista lo dice, para no medir en balde',()=>{
  const v=abre();
  assert.equal(v.T.visible(),true);
  v.ids.sistema.offsetParent=null;                 // se ve otra escena: sus medidas no están en pantalla
  assert.equal(v.T.visible(),false);
  v.ids.sistema.offsetParent={};v.caja.document.hidden=true;
  assert.equal(v.T.visible(),false);
});

test('Lo que llega sin medir el PC no borra lo que había medido',()=>{
  const v=abre();
  v.T.pinta(VIVO());
  const antes=v.ids.sistema.children.map(k=>k.hidden), ventanas=v.ids.pVentanas.hidden;
  // Con otra escena a la vista el servidor no mide: llega lo demás, marcado como «ligero».
  const {sistema,ventanas:_,...resto}=VIVO();
  v.T.pinta({...resto,ligero:true,pendientes:[]});
  assert.deepEqual(v.ids.sistema.children.map(k=>k.hidden),antes,'las medidas siguen como estaban');
  assert.equal(v.ids.pVentanas.hidden,ventanas);
  assert.equal(v.ids.pPendientes.hidden,true,'y lo que sí llega se pinta');
});

test('La ficha de lo que hace solo está mientras hay pasos que enseñar, y se recoge sola al acabar',()=>{
  const v=abre();
  let recoge=null;
  v.caja.setTimeout=fn=>{recoge=fn;return 1};
  assert.equal(v.ids.fichaAhora.hidden,true,'en reposo no hay ficha');
  v.T.orden('cuéntame un chiste');
  assert.equal(v.ids.fichaAhora.hidden,true,'una charla sin herramientas no la saca');
  v.T.paso({ve:'agenda · hoy',ok:true});
  assert.equal(v.ids.fichaAhora.hidden,false);
  v.T.fin({segundos:2});
  assert.equal(v.ids.fichaAhora.hidden,false,'acabada, se queda un rato');
  recoge();
  assert.equal(v.ids.fichaAhora.hidden,true);
  // Lo que espera tu clic no se recoge: sigue a la vista hasta que decidas.
  v.T.orden('cierra chrome');
  v.T.paso({ve:'cerrar Chrome',espera:true});
  v.T.fin({segundos:1});
  recoge();
  assert.equal(v.ids.fichaAhora.hidden,false);
  // Y una orden nueva con pasos la vuelve a sacar.
  v.T.paso({decide:true});v.T.paso({ve:'cerrar Chrome',ok:true});v.T.fin({});recoge();
  assert.equal(v.ids.fichaAhora.hidden,true);
  v.T.orden('abre excel');v.T.paso({ve:'abrir · excel',ok:true});
  assert.equal(v.ids.fichaAhora.hidden,false);
});

test('Datos rotos del servidor no tumban la ventana',()=>{
  const v=abre();
  for(const malo of [null,undefined,{},{sistema:null,pendientes:null,accesos:null,archivos:null}])
    assert.doesNotThrow(()=>v.T.pinta(malo));
});

// ---------- el tiempo ----------
const TIEMPO=()=>({lugar:'Madrid',grados:8,dice:'despejado',dibujo:'sol',siente:6,viento:4,cuando:AHORA()-120,
  dias:[{fecha:'2026-12-24',max:13,min:1,dice:'niebla',dibujo:'niebla',lluvia:0},
        {fecha:'2026-12-25',max:14,min:1,dice:'lluvia',dibujo:'lluvia',lluvia:80}]});
const tic=()=>new Promise(r=>setTimeout(r,5));
const casilla=v=>({form:v.ids.tiempo.children.find(k=>k.tag==='form'),
                   sitios:v.ids.tiempo.children.filter(k=>k.className==='sitio'),
                   dicho:v.ids.tiempo.children.filter(k=>k.tag==='p').map(k=>k.textContent)});
const pie=v=>v.ids.tiempo.children.at(-1).children;

test('Sin ciudad, el panel del tiempo solo ofrece escribirla, y dice adónde va',()=>{
  const v=abre();
  v.T.pinta(VIVO());
  assert.equal(v.ids.tiempoDonde.textContent,'sin ciudad');
  assert.equal(v.ids.clima.hidden,true,'arriba no sale nada');
  const c=casilla(v);
  assert.match(c.dicho[0],/viaja a Open-Meteo, un servicio de internet; a Claude, solo si me preguntas por el tiempo/);
  assert.equal(c.form.children[0].placeholder,'tu ciudad');
  assert.deepEqual(v.hecho,[],'no se pide nada hasta que escribes');
});

test('Escribes la ciudad, eliges entre las que se llaman así, y se guarda esa',async()=>{
  const v=abre();
  v.T.pinta(VIVO());
  v.caja.ciudades=[{nombre:'Santiago de Chile',zona:'Región Metropolitana · Chile',lat:-33.46,lon:-70.65},
                   {nombre:'Santiago',zona:'Filipinas',lat:16.69,lon:121.55}];
  let c=casilla(v);
  c.form.children[0].value='  santiago ';
  let parado=false;
  c.form.onsubmit({preventDefault(){parado=true}});
  assert.ok(parado,'el formulario no debe recargar la página');
  assert.equal(casilla(v).form.children[1].textContent,'buscando…');
  await tic();
  c=casilla(v);
  assert.equal(c.form.children[0].value,'santiago','lo escrito sigue en la casilla');
  assert.deepEqual(c.sitios.map(b=>b.textContent),['Santiago de ChileRegión Metropolitana · Chile','SantiagoFilipinas']);
  c.sitios[1].onclick();
  assert.deepEqual(v.hecho,[['busca','santiago'],['pon',{nombre:'Santiago',lat:16.69,lon:121.55}]]);
});

test('Una ciudad que no existe o una búsqueda que falla se dicen, y se puede probar otra',async()=>{
  const v=abre();
  v.T.pinta(VIVO());
  const busca=async texto=>{const c=casilla(v);c.form.children[0].value=texto;c.form.onsubmit({preventDefault(){}});await tic()};
  await busca('a');
  assert.deepEqual(v.hecho,[],'una letra no es una ciudad: no se manda');
  await busca('Xqzzy');
  assert.match(casilla(v).dicho.at(-1),/No encuentro ninguna ciudad/);
  v.caja.ciudades=new Error('No hay conexión con el servicio del tiempo. Comprueba internet.');
  await busca('Madrid');
  assert.match(casilla(v).dicho.at(-1),/No hay conexión/);
  v.caja.ciudades=[{nombre:'Madrid',zona:'España',lat:40.42,lon:-3.7}];
  await busca('Madrid');
  assert.equal(casilla(v).sitios.length,1);
  assert.equal(casilla(v).dicho.length,1,'el fallo de antes ya no se enseña');
});

test('Con ciudad: el tiempo de ahora, los días que vienen, y de quién son los datos',()=>{
  const v=abre();
  v.T.pinta({...VIVO(),tiempo:TIEMPO()});
  assert.equal(v.ids.tiempoDonde.textContent,'Madrid');
  const [hoy,dias]=v.ids.tiempo.children;
  assert.equal(hoy.textContent,'8°despejadosensación 6° · viento 4 km/h');
  assert.match(hoy.title,/^Leído a las \d\d:\d\d$/);
  assert.equal(dias.children.length,2);
  assert.match(dias.children[0].textContent,/^[a-záé]+13°1°$/);
  assert.equal(dias.children[1].title,'lluvia · máxima 14° · mínima 1° · lluvia 80 %');
  assert.deepEqual(dias.children.map(d=>d.className),['','llueve']);
  // Arriba, junto al reloj, lo mismo en corto.
  assert.equal(v.ids.clima.hidden,false);
  assert.equal(v.ids.clima.textContent,'8°despejado');
  // La licencia de los datos pide decir de quién son, con enlace, donde se enseñan.
  const fuente=pie(v).find(k=>k.tag==='a');
  assert.equal(fuente.href,'https://open-meteo.com/');
  assert.equal(fuente.textContent,'Open-Meteo.com');
  assert.equal(fuente.rel,'noopener noreferrer');
});

test('Mientras llega el primer pronóstico lo dice, y un fallo se lee',()=>{
  const v=abre();
  v.T.pinta({...VIVO(),tiempo:{lugar:'Madrid',espera:true}});
  assert.equal(v.ids.tiempo.children[0].textContent,'Preguntando qué tiempo hace en Madrid…');
  assert.equal(v.ids.clima.hidden,true);
  v.T.pinta({...VIVO(),tiempo:{lugar:'Madrid',fallo:'No hay conexión con el servicio del tiempo. Comprueba internet.'}});
  assert.match(v.ids.tiempo.children[0].textContent,/No hay conexión/);
  assert.equal(v.ids.tiempo.children[0].className,'callado cae');
  assert.deepEqual(pie(v).filter(k=>k.tag==='button').map(b=>b.textContent),['cambiar','quitar'],'aun fallando se puede cambiar o quitar');
});

test('La ciudad se puede cambiar, dejar como está, o quitar del todo',()=>{
  const v=abre();
  const datos={...VIVO(),tiempo:TIEMPO()};
  v.T.pinta(datos);
  pie(v)[0].onclick();                                   // cambiar
  assert.ok(casilla(v).form,'sale la casilla');
  const cancelar=v.ids.tiempo.children.at(-1);
  assert.equal(cancelar.textContent,'cancelar');
  cancelar.onclick();
  assert.equal(v.ids.tiempo.children[0].className,'hoy','vuelve el tiempo de la ciudad que había');
  pie(v)[1].onclick();                                   // quitar
  assert.deepEqual(v.hecho,[['quita']]);
  v.T.pinta({...datos,tiempo:null});
  assert.equal(v.ids.tiempoDonde.textContent,'sin ciudad');
  assert.equal(v.ids.clima.hidden,true);
});

test('El panel del tiempo no se repinta si nada cambia: lo que escribes no se pierde',()=>{
  const v=abre();
  v.T.pinta(VIVO());
  const campo=casilla(v).form.children[0];
  campo.value='Sant';
  for(let i=0;i<5;i++)v.T.pinta(VIVO());                 // la ventana refresca cada dos segundos
  assert.equal(casilla(v).form.children[0],campo);
  assert.equal(campo.value,'Sant');
  const datos={...VIVO(),tiempo:TIEMPO()};
  v.T.pinta(datos);
  const hoy=v.ids.tiempo.children[0];
  v.T.pinta(JSON.parse(JSON.stringify(datos)));
  assert.equal(v.ids.tiempo.children[0],hoy);
  v.T.pinta({...datos,tiempo:{...TIEMPO(),grados:9}});
  assert.notEqual(v.ids.tiempo.children[0],hoy);
  assert.equal(v.ids.clima.textContent,'9°despejado');
});

test('Cada día del pronóstico lleva su nombre, y el de hoy dice «hoy»',()=>{
  const {que_dia}=abre().T._;
  const d=new Date(), iso=x=>x.getFullYear()+'-'+String(x.getMonth()+1).padStart(2,'0')+'-'+String(x.getDate()).padStart(2,'0');
  assert.equal(que_dia(iso(d)),'hoy');
  // Otros días, contados desde hoy: con fechas fijas, la prueba fallaba el día en que una de ellas era hoy.
  for(const dentro of [1,2,3,6]){
    const otro=new Date(d.getFullYear(),d.getMonth(),d.getDate()+dentro);
    assert.equal(que_dia(iso(otro)),['dom','lun','mar','mié','jue','vie','sáb'][otro.getDay()]);
  }
});

// ---------- encargos aparte ----------
const ENCARGOS=()=>[
  {n:2,titulo:'Buscar normativa',como:'marcha',paso:'archivo enviado a Claude · RITE.pdf',pasos:4,usd:0.031,segundos:75,dice:''},
  {n:1,titulo:'Resumir informes',como:'hecho',paso:'',pasos:7,usd:0.12,segundos:190,dice:'El resumen está en Documentos, ALPHA.'}];

test('Sin encargos el panel no existe; con ellos enseña por dónde va cada uno',()=>{
  const v=abre();
  v.T.pinta(VIVO());
  assert.equal(v.ids.pEncargos.hidden,true);
  v.T.pinta({...VIVO(),encargos:ENCARGOS()});
  assert.equal(v.ids.pEncargos.hidden,false);
  assert.equal(v.ids.nEncargos.textContent,'1 en marcha');
  const [marcha,hecho]=v.ids.encargos.children;
  assert.equal(marcha.className,'encargo marcha');
  assert.equal(marcha.textContent,'●Buscar normativaen marcha · 75 s · 0,03 $archivo enviado a Claude · RITE.pdfparar');
  assert.equal(marcha.title,'Encargo 2 · 4 pasos');
  assert.equal(hecho.textContent,'✓Resumir informeshecho · 3 min · 0,12 $El resumen está en Documentos, ALPHA.ver');
});

test('Un encargo en marcha se para con su botón, y de uno terminado se ve lo que sacó',()=>{
  const v=abre();
  v.T.pinta({...VIVO(),encargos:ENCARGOS()});
  const boton=li=>li.children.at(-1).children.at(-1);
  boton(v.ids.encargos.children[0]).onclick();
  boton(v.ids.encargos.children[1]).onclick();
  assert.deepEqual(JSON.parse(JSON.stringify(v.hecho)),[['para',2],['ver',{n:1,titulo:'Resumir informes',dice:'El resumen está en Documentos, ALPHA.'}]]);
});

test('El panel de encargos no se repinta cada dos segundos: el botón de parar no baila',()=>{
  const v=abre();
  v.T.pinta({...VIVO(),encargos:ENCARGOS()});
  const antes=v.ids.encargos.children[0];
  const mas=ENCARGOS(); mas[0].segundos=79; mas[0].usd=0.033;
  v.T.pinta({...VIVO(),encargos:mas});
  assert.equal(v.ids.encargos.children[0],antes,'cuatro segundos después, el mismo');
  mas[0].paso='buscar archivos · norma';
  v.T.pinta({...VIVO(),encargos:mas});
  assert.notEqual(v.ids.encargos.children[0],antes,'un paso nuevo sí se enseña');
  const fallo=[{n:3,titulo:'Otro',como:'fallo',paso:'',pasos:0,usd:0,segundos:2,dice:'No hay conexión.'}];
  v.T.pinta({...VIVO(),encargos:fallo});
  assert.equal(v.ids.encargos.children[0].textContent,'✕Otrofalló · 2 sNo hay conexión.ver');
  assert.equal(v.ids.nEncargos.textContent,'terminados');
});

// ---------- lo que hace sola ----------
const RUTINAS=()=>[{n:1,tipo:'hora',titulo:'Parte de la mañana',cuando:'de lunes a viernes · 9:00'},
                   {n:2,tipo:'carpeta',titulo:'Descargas',cuando:'vigilo · *.pdf'}];

test('Sin rutinas el panel no existe; con ellas dice cuándo salta cada una y qué carpeta vigila',()=>{
  const v=abre();
  v.T.pinta(VIVO());
  assert.equal(v.ids.pRutinas.hidden,true);
  v.T.pinta({...VIVO(),rutinas:RUTINAS()});
  assert.equal(v.ids.pRutinas.hidden,false);
  assert.equal(v.ids.nRutinas.textContent,'1 rutina · 1 vigilancia');
  const [hora,carpeta]=v.ids.rutinas.children;
  assert.equal(hora.textContent,'↻Parte de la mañanade lunes a viernes · 9:00×');
  assert.equal(carpeta.textContent,'◉Descargasvigilo · *.pdf×');
  assert.equal(hora.title,'Rutina 1 · solo con ALPHA abierta');
  assert.equal(carpeta.title,'Vigilancia 2 · solo con ALPHA abierta');
});

test('Cada rutina se quita con su botón, y el panel no se repinta si nada cambia',()=>{
  const v=abre();
  v.T.pinta({...VIVO(),rutinas:RUTINAS()});
  const antes=v.ids.rutinas.children[1];
  v.T.pinta({...VIVO(),rutinas:RUTINAS()});
  assert.equal(v.ids.rutinas.children[1],antes);
  antes.children.at(-1).onclick();
  assert.deepEqual(JSON.parse(JSON.stringify(v.hecho)),[['quita-rutina',2]]);
  assert.equal(antes.children.at(-1).title,'Quitar «Descargas»');
  v.T.pinta({...VIVO(),rutinas:[RUTINAS()[0],RUTINAS()[0]].map((r,n)=>({...r,n:n+5}))});
  assert.equal(v.ids.nRutinas.textContent,'2 rutinas');
});

test('Los paneles de encargos y de rutinas no crecen sin fin',()=>{
  const v=abre();
  const muchos=[...Array(9)].map((_,n)=>({n:n+1,tipo:n%2?'carpeta':'hora',titulo:'Cosa '+(n+1),cuando:'cada día · 9:00'}));
  const hechos=[...Array(6)].map((_,n)=>({n:9-n,titulo:'Encargo '+(9-n),como:n===3?'marcha':'hecho',paso:'',pasos:1,usd:0,segundos:5,dice:'Hecho.'}));
  v.T.pinta({...VIVO(),rutinas:muchos,encargos:hechos});
  assert.equal(v.ids.rutinas.children.length,6);
  assert.equal(v.ids.rutinas.children.at(-1).textContent,'y 4 más · pregúntame «¿qué rutinas tengo?»');
  assert.equal(v.ids.nRutinas.textContent,'5 rutinas · 4 vigilancias','la cuenta sí es de todas');
  assert.deepEqual(v.ids.encargos.children.map(li=>li.title.split(' · ')[0]),['Encargo 6','Encargo 9','Encargo 8'],'el que está en marcha, y los dos últimos');
});

// ───── Las tareas ─────
const TAREA=(n,texto,mas={})=>({n,texto,para:'',dias:null,plazo:'',proyecto:'',hecha:false,dicho:'n.º '+n+': '+texto,...mas});
const TAREAS=(pendientes,mas={})=>({pendientes,hechas:[],total:pendientes.length,vencidas:pendientes.filter(t=>t.dias!==null&&t.dias<0).length,
                                    hoy:pendientes.filter(t=>t.dias===0).length,hechas_hoy:0,...mas});

test('Sin tareas la tarjeta dice cómo apuntar una; con ellas, cuántas quedan y cuántas han vencido',()=>{
  const v=abre();
  v.T.pinta(VIVO());
  assert.equal(v.ids.nTareas.textContent,'');
  assert.deepEqual(v.ids.tareas.children.map(k=>k.className),['vacio']);
  assert.match(v.ids.tareas.textContent,/Escríbela arriba, o dime «apúntame/);
  v.T.pinta({...VIVO(),tareas:TAREAS([TAREA(3,'Mandar el acta',{para:'2026-12-22',dias:-2,plazo:'hace 2 días',proyecto:'Nave Hidrotec'}),
                                      TAREA(1,'Revisar mediciones',{para:'2026-12-24',dias:0,plazo:'hoy'}),TAREA(2,'Ordenar catálogos')])});
  assert.equal(v.ids.nTareas.textContent,'3 pendientes · 1 vencida');
  const [acta,revisar,ordenar]=v.ids.tareas.children;
  assert.equal(acta.className,'tarea vencida');
  // La casilla, lo que dice, el botón de borrar y, debajo, el proyecto y el plazo.
  assert.deepEqual(acta.children.map(k=>[k.tag,k.className]),[['button','marca'],['span','que'],['button','quita'],['span','datos']]);
  assert.deepEqual(acta.children[3].children.map(k=>[k.tag,k.className,k.textContent]),[['i','proy','Nave Hidrotec'],['em','','hace 2 días']]);
  assert.equal(acta.title,'n.º 3: Mandar el acta');
  assert.equal(revisar.className,'tarea');
  assert.deepEqual(revisar.children[3].children.map(k=>k.textContent),['hoy']);
  assert.equal(ordenar.children.length,3,'sin proyecto ni fecha no hay segunda línea');
  v.T.pinta({...VIVO(),tareas:TAREAS([TAREA(1,'Una')])});
  assert.equal(v.ids.nTareas.textContent,'1 pendiente');
});

test('Una tarea se marca hecha con su casilla, se deshace con otro clic y se borra con su botón',()=>{
  const v=abre();
  v.T.pinta({...VIVO(),tareas:TAREAS([TAREA(4,'Pedir presupuesto',{para:'2026-12-25',dias:1,plazo:'mañana'})],
                                     {hechas:[TAREA(7,'Confirmar la sala',{hecha:true,para:'2026-12-24',dias:0,plazo:'hoy'})],hechas_hoy:1})});
  const [pendiente,hecha]=v.ids.tareas.children;
  assert.equal(pendiente.children[0].attrs['aria-pressed'],'false');
  assert.equal(pendiente.children[0].attrs['aria-label'],'Marcar como hecha «Pedir presupuesto»');
  pendiente.children[0].onclick();
  assert.deepEqual(v.hecho.at(-1),['tarea',{n:4,hecha:true}]);
  // La que se hizo hoy sigue a la vista, tachada y sin plazo: otro clic la devuelve.
  assert.equal(hecha.className,'tarea hecha');
  assert.equal(hecha.children[0].attrs['aria-pressed'],'true');
  assert.equal(hecha.children.length,3);
  hecha.children[0].onclick();
  assert.deepEqual(v.hecho.at(-1),['tarea',{n:7,hecha:false}]);
  pendiente.children[2].onclick();
  assert.deepEqual(v.hecho.at(-1),['tarea',{n:4,quita:true}]);
  assert.equal(pendiente.children[2].title,'Borrar «Pedir presupuesto»');
});

test('Si no caben todas se dice cuántas faltan; y con todo hecho, también se dice',()=>{
  const v=abre();
  v.T.pinta({...VIVO(),tareas:TAREAS([TAREA(1,'Una'),TAREA(2,'Dos')],{total:7})});
  assert.equal(v.ids.nTareas.textContent,'7 pendientes');
  assert.deepEqual(v.ids.tareas.children.map(k=>k.className),['tarea','tarea','vacio']);
  assert.match(v.ids.tareas.children[2].textContent,/^y 5 más · pregúntame/);
  v.T.pinta({...VIVO(),tareas:TAREAS([],{hechas:[TAREA(1,'Una',{hecha:true})],hechas_hoy:1})});
  assert.equal(v.ids.nTareas.textContent,'todo hecho');
  assert.deepEqual(v.ids.tareas.children.map(k=>k.className),['tarea hecha']);
});

test('Escribir una tarea y dar a Intro la añade, limpia el campo, y vacía no hace nada',()=>{
  const v=abre();
  let parado=0;
  const envia=()=>v.ids.tareaNueva.onsubmit({preventDefault(){parado++}});
  v.ids.tareaTexto.value='   ';
  envia();
  assert.deepEqual(v.hecho,[]);
  v.ids.tareaTexto.value='  Llamar al proveedor  ';
  envia();
  assert.deepEqual(v.hecho,[['tarea',{pon:'Llamar al proveedor'}]]);
  assert.equal(v.ids.tareaTexto.value,'');
  assert.equal(parado,2,'la página no se recarga');
});

test('La tarjeta de tareas no se repinta si nada cambia, y lo que dice una tarea entra como texto',()=>{
  const v=abre();
  const malo='<img src=x onerror=alert(1)>';
  const datos=()=>({...VIVO(),tareas:TAREAS([TAREA(1,malo,{proyecto:'<b>x</b>'})])});
  v.T.pinta(datos());
  const antes=v.ids.tareas.children[0];
  v.T.pinta(datos());
  assert.equal(v.ids.tareas.children[0],antes);
  assert.equal(antes.children[1].textContent,malo);
  assert.deepEqual(antes.children.map(k=>k.tag),['button','span','button','span'],'ninguna etiqueta de más');
  assert.deepEqual(antes.children[3].children.map(k=>k.tag),['i']);
  // Datos rotos no tumban la ventana.
  v.T.pinta({...VIVO(),tareas:null});
  assert.deepEqual(v.ids.tareas.children.map(k=>k.className),['vacio']);
});
