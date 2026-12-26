'use strict';
// node --test tests/puente.test.js
// La ventana entera contra un servidor fingido. Lo que se vigila: que lo que
// pasa en un turno se ve, que un fallo se dice y no deja a LIV «pensando»
// para siempre, que lo que no se deshace espera un clic con la orden a la
// vista, que callarla no cuelga el turno, y que muda no se queda nunca.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

const ui=name=>fs.readFileSync(path.join(__dirname,'../ui',name),'utf8');
const html=ui('index.html');

class El{
  constructor(tag='div'){
    this.tag=tag;this.children=[];this._texto='';this.value='';this.hidden=false;
    this.disabled=false;this.className='';this.parent=null;this.scrollTop=0;this.scrollHeight=0;
    this.medidas={};this.style={setProperty:(cual,valor)=>{this.medidas[cual]=valor}};
    const names=new Set();
    this.nombres=names;
    this.classList={
      add:n=>names.add(n),remove:n=>names.delete(n),contains:n=>names.has(n),
      toggle:(n,on)=>{(on===undefined?!names.has(n):on)?names.add(n):names.delete(n)}};
  }
  get textContent(){return this._texto+this.children.map(k=>typeof k==='string'?k:k.textContent).join('')}
  set textContent(v){this._texto=String(v);this.children=[]}
  append(...kids){for(const k of kids){if(typeof k!=='string')k.parent=this;this.children.push(k)}}
  remove(){if(this.parent)this.parent.children=this.parent.children.filter(k=>k!==this)}
  replaceChildren(...kids){this._texto='';this.children=[];this.append(...kids)}
  setAttribute(){}
  focus(){}
  click(){this.clics=(this.clics||0)+1}
  get childElementCount(){return this.children.length}
  get firstElementChild(){return this.children[0]}
}

const CONSUMO={usados:17231,tope:100000,vuelve:1798761600,plan:'creator',de_mas:0,moneda:'usd'};
const ESTADO={clave:true,paquete:true,modo:'local',modelo:'claude-opus-5-6',esfuerzo:'low',internet:true,ocupada:false,
  modelos:[{id:'claude-opus-5-6',nombre:'Opus'},{id:'claude-sonnet-5-6',nombre:'Sonnet'}],
  gasto:{usd:1.5,mes:'2026-12'},tecla:{puesta:true,dicha:'Ctrl + Alt + Espacio',porque:''},
  voz:{instalada:true,viva:true,donde:'cuda',porque:''},oido:{listo:true,porque:'',cual:'medium',donde:'cuda'},
  equipo:{texto:'Intel Core i5-12400F · 6 núcleos · 24 GB · NVIDIA GeForce RTX 3060 (12 GB)',falta:[],
    plan:{oido:'medium',donde:'cuda',voz_natural:true,frase:'oído mediano y voz natural, los dos en la gráfica',porque:''}}};
const SIN_TARJETA={texto:'Intel Core i3-10100 · 4 núcleos · 8 GB · Intel UHD Graphics 630',falta:[],
  plan:{oido:'small',donde:'cpu',voz_natural:false,frase:'oído pequeño con el procesador y la voz de Windows',porque:'no tiene tarjeta NVIDIA'}};

// Un cuerpo que se lee a trozos, como el de verdad: aquí, partido a mitad de línea.
function flujo(eventos){
  const todo=Buffer.from(eventos.map(e=>JSON.stringify(e)+'\n').join(''),'utf8');
  const corte=Math.max(1,Math.floor(todo.length/2)-3);
  const trozos=[todo.subarray(0,corte),todo.subarray(corte)];
  return {getReader:()=>({read:async()=>trozos.length?{done:false,value:new Uint8Array(trozos.shift())}:{done:true}})};
}

// rutas: {ruta: cuerpo => objeto | lista de eventos | Blob | Error}
async function abre(rutas={},{llave='#llave',estado={},prepara=()=>{}}={}){
  const ids=Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,new El()]));
  // Lo que la página trae oculto, oculto; y lo que el guion crea con id, encontrable.
  for(const [,id] of html.matchAll(/<[^>]*\bid="([^"]+)"[^>]*\bhidden\b[^>]*>/g))ids[id].hidden=true;
  const busca=(en,id)=>{for(const k of en.children){if(typeof k==='string')continue;if(k.id===id)return k;const d=busca(k,id);if(d)return d}return null};
  const llamadas=[], cara=[], relojes=[], dichoSistema=[], teclas=[], tablero=[], escenas=[], acompanado=[], cabeceras=[], pedidas=[], reuniones=[];
  let manos=null;
  const todas={estado:()=>({...ESTADO,...estado}),pulso:()=>({llamada:false,avisos:[]}),calla:()=>({}),
    voz_consumo:()=>CONSUMO,fluida_apunta:()=>({apuntado:true}),fluida_dicho:()=>({apuntado:true}),tablero:()=>PANELES,
    correo_bandeja:()=>LLEVA(),...rutas};
  const caja={
    document:{getElementById:id=>ids[id]||busca(ids.hablado,id),createElement:tag=>new El(tag),body:new El('body'),
      addEventListener:(tipo,fn)=>{teclas.push([tipo,fn])}},
    location:{hash:llave},sessionStorage:{getItem:()=>'',setItem(){}},history:{replaceState(){}},
    navigator:{},performance,console,Blob,TextDecoder,window:{},
    URL:{createObjectURL:()=>'blob:x',revokeObjectURL(){}},
    setTimeout,clearTimeout,
    setInterval:(fn,ms)=>{relojes.push([fn,ms]);return relojes.length},clearInterval(){},
    // La cara, fingida. Lo que LIV va diciendo se apunta aparte (`acompanado`): es para su figura de cuerpo entero.
    LivCara:{estado:f=>cara.push(['estado',f]),voz:v=>cara.push(['voz',v]),lecturas:f=>cara.push(['lecturas',f]),
             dice:t=>acompanado.push(t)},
    // Los paneles, fingidos: se apunta todo lo que el puente les manda, y se guardan las manos que les presta.
    LivTablero:new Proxy({},{get:(_,cual)=>cual==='visible'?()=>caja.panelesVistos!==false
      :cual==='arranca'?m=>{manos=m}:(...datos)=>{tablero.push([cual,...datos])}}),
    // Las escenas, fingidas igual: qué panel se pide enseñar y con qué. `caja.escena` dice cuál se está viendo.
    LivEscenas:new Proxy({},{get:(_,cual)=>cual==='cual'?()=>caja.escena||'ella'
      :cual==='vuelve'?()=>{escenas.push(['vuelve']);const habia=(caja.escena||'ella')!=='ella';caja.escena='ella';return habia}
      :cual==='pon'?n=>{escenas.push(['pon',n]);caja.escena=n;return true}:(...datos)=>{escenas.push([cual,...datos])}}),
    // La grabación, fingida: `caja.graba` dice si se está grabando; `caja.grabacion` guarda lo que el puente le presta.
    LivGraba:{conecta:m=>{caja.grabacion=m},activa:()=>!!caja.graba,estado:()=>caja.graba||null,
      empieza:async o=>{pedidas.push(['empieza',JSON.parse(JSON.stringify(o))]);if(caja.sinMicro)throw Error('Permite el micrófono.');
        caja.graba={id:1,titulo:o.titulo||'Reunión',segundos:0};caja.grabacion.cambia(caja.graba);return {id:1}},
      termina:async p=>{pedidas.push(['termina',p]);caja.graba=null;caja.grabacion.cambia(null);caja.grabacion.fin({id:1,guardada:true,porque:'',faltan:0})},
      descarta:async()=>{pedidas.push(['descarta'])},trae:async(a,p)=>{pedidas.push(['trae',a.name,p])}},
    LivReuniones:new Proxy({},{get:(_,cual)=>(...datos)=>{reuniones.push([cual,...datos])}}),
    LivOido:{abre:async()=>{},suelta(){},escucha:async()=>null,dicta:async()=>'',suelta_dictado(){},dictable:false},
    speechSynthesis:{getVoices:()=>[{lang:'es-ES'}],cancel(){},
      speak:u=>{dichoSistema.push(u.text);setTimeout(()=>u.onend(),1)}},
    SpeechSynthesisUtterance:class{constructor(t){this.text=t}},
    fetch:async(url,opciones)=>{
      const ruta=url.replace('/api/','');
      assert.equal(opciones.headers['X-Liv'],llave.slice(1),'sin la llave de la ventana');
      const cuerpo=typeof opciones.body==='string'?JSON.parse(opciones.body):opciones.body;
      llamadas.push([ruta,cuerpo]);
      cabeceras.push([ruta,{...opciones.headers}]);
      assert.ok(ruta in todas,'la ventana llamó a '+ruta+', que esta prueba no esperaba');
      let sale;
      try{sale=await todas[ruta](cuerpo)}
      catch(e){return {ok:false,json:async()=>({error:e.message,codigo:e.codigo||''})}}
      if(sale instanceof Blob)return {ok:true,blob:async()=>sale};
      if(Array.isArray(sale))return {ok:true,body:flujo(sale)};
      return {ok:true,json:async()=>sale};
    },
  };
  caja.Audio=class{
    constructor(){caja.sonidos=(caja.sonidos||[]);caja.sonidos.push(this)}
    play(){if(caja.autoFin)setTimeout(()=>this.onended(),2);return Promise.resolve()}
    pause(){if(this.onpause)this.onpause()}
  };
  caja.autoFin=true;
  caja.globalThis=caja;caja.window=caja;               // como en un navegador
  prepara(caja);
  vm.createContext(caja);
  vm.runInContext(ui('puente.js')+'\n;globalThis.__=({ver:()=>({etapa,ocupada,viva,cerrada})})',caja);
  await new Promise(r=>setTimeout(r,20));
  const lineas=()=>ids.hablado.children.map(k=>[[k.className,...k.nombres].join(' ').trim(),k.textContent]);
  const escribe=async t=>{ids.dicho.value=t;await ids.barra.onsubmit({preventDefault(){}})};
  const tecla=key=>{for(const [tipo,fn] of teclas)if(tipo==='keydown')fn({key})};
  // Lo que se suelta sobre la ventana, y lo demás que la página oye en el documento.
  const pasa=(tipo,ev)=>{for(const [t,fn] of teclas)if(t===tipo)fn(ev)};
  return {ids,llamadas,cara,relojes,lineas,escribe,caja,dichoSistema,tecla,tablero,escenas,acompanado,manos:()=>manos,cabeceras,pasa,pedidas,reuniones,
          escena:cual=>escenas.filter(c=>c[0]===cual).map(c=>c[1]===undefined?undefined:JSON.parse(JSON.stringify(c[1]))),
          // Lo que el puente manda a un panel. Pasado por JSON: nace en otro mundo (el de la VM) y no se compararia bien.
          panel:cual=>tablero.filter(c=>c[0]===cual).map(c=>c[1]===undefined?undefined:JSON.parse(JSON.stringify(c[1]))),
          ver:()=>({...caja.__.ver()}),llamo:r=>llamadas.filter(c=>c[0]===r)};
}
const wav=()=>new Blob(['RIFF'],{type:'audio/wav'});
// Lo que hay puesto para adjuntar, como lo cuenta el servidor.
const LLEVA=(archivos=[],mas={})=>({archivos,pesan:archivos.length?'3 KB':'',caben:'20,0 MB',usado:archivos.length*1500,tope:20*1024*1024,cuantos:10,
  sello:'s'+archivos.length,nota:archivos.length?'[La persona ha puesto en la ventana archivos para adjuntar al próximo correo: '+archivos.map(a=>a.nombre).join(', ')+'.]':'',...mas});
const PANELES={sistema:{cpu:23},pendientes:[],accesos:[{nombre:'Descargas',clase:'carpeta'}],ventanas:null,archivos:[],encargos:[],rutinas:[]};
const FIN={t:'fin',usd:0.01,mes:1.51,segundos:1.2};

test('Al abrir enseña el modelo, el gasto y la tecla, y no pide la clave si ya está',async()=>{
  const v=await abre();
  assert.equal(v.ids.modelo.value,'claude-opus-5-6');
  assert.equal(v.ids.modelo.children.length,2);
  assert.equal(v.ids.gasto.textContent,'1,50');
  assert.equal(v.ids.estado.textContent,'en espera · Ctrl + Alt + Espacio');
  assert.equal(v.ids.aviso.hidden,true);
  assert.equal(v.ids.hablado.children.length,0);
});

test('Sin clave pide pegarla, la manda una vez y no la deja escrita',async()=>{
  let guardada='';
  const v=await abre({clave:c=>{guardada=c.clave;return {...ESTADO,clave:true}}},{estado:{clave:false}});
  const caja=v.ids.hablado.children[0];
  assert.equal(caja.className,'llave');
  const campo=caja.children.find(k=>k.tag==='input');
  campo.value='sk-ant-una-clave';
  await caja.onsubmit({preventDefault(){}});
  assert.equal(guardada,'sk-ant-una-clave');
  assert.equal(campo.value,'','la clave se quedó escrita en la pantalla');
  assert.ok(!v.ids.hablado.children.includes(caja),'la caja de la clave sigue ahí');
});

test('El botón «clave» deja cambiarla aunque ya haya una, y se puede cancelar',async()=>{
  let guardada='';
  const v=await abre({clave:c=>{guardada=c.clave;return {...ESTADO,clave_comprobada:true}}});
  assert.equal(v.ids.hablado.children.length,0,'con clave puesta no la pide sola');
  v.ids.clave.onclick();
  let caja=v.ids.hablado.children[0];
  assert.equal(caja.className,'llave');
  assert.match(caja.textContent,/Cambiar la clave de Claude\./);
  const botones=()=>caja.children.filter(k=>k.tag==='button').map(b=>b.textContent);
  assert.deepEqual(botones(),['guardar','cancelar']);
  caja.children.find(k=>k.textContent==='cancelar').onclick();
  assert.equal(v.ids.hablado.children.length,0,'cancelar no quita la caja');
  assert.equal(v.llamo('clave').length,0);
  v.ids.clave.onclick();
  caja=v.ids.hablado.children[0];
  caja.children.find(k=>k.tag==='input').value='sk-ant-la-nueva';
  await caja.onsubmit({preventDefault(){}});
  assert.equal(guardada,'sk-ant-la-nueva');
  assert.deepEqual(v.lineas().at(-1),['hace','Clave guardada: Claude la acepta. Ya puedes hablarme.']);
});

test('Una clave mal copiada no se da por guardada: dice que Claude no la acepta y deja pegar otra',async()=>{
  const mal=Object.assign(Error('Claude no acepta esa clave. Copiala entera desde platform.claude.com (API keys) y pegala otra vez.'),{codigo:'CLAVE_MALA'});
  let veces=0;
  const v=await abre({clave:()=>{if(!veces++)throw mal;return {...ESTADO,clave_comprobada:true}}},{estado:{clave:false}});
  const caja=v.ids.hablado.children[0];
  const campo=caja.children.find(k=>k.tag==='input');
  campo.value='sk-ant-mal';
  await caja.onsubmit({preventDefault(){}});
  assert.match(v.ids.aviso.textContent,/Claude no acepta esa clave.*\[CLAVE_MALA\]/);
  assert.ok(v.ids.hablado.children.includes(caja),'la caja desapareció y no se puede pegar otra');
  assert.ok(!v.lineas().some(l=>/Clave guardada/.test(l[1])),'dijo «guardada» a una clave rechazada');
  campo.value='sk-ant-bien';
  await caja.onsubmit({preventDefault(){}});
  assert.ok(!v.ids.hablado.children.includes(caja));
});

test('Si Claude rechaza la clave guardada al hablarle, pide otra ahí mismo',async()=>{
  const v=await abre({turno:()=>[{t:'fallo',d:'La clave de Claude no vale. Pega otra en la pantalla de LIV.',codigo:'CLAVE_MALA'},FIN]});
  await v.escribe('hola');
  const caja=v.ids.hablado.children.find(k=>k.className==='llave');
  assert.ok(caja,'no hay dónde pegar otra clave');
  assert.match(caja.textContent,/Claude no acepta la clave guardada\./);
});

test('Sin conexión guarda la clave pero dice que no la ha podido comprobar',async()=>{
  const v=await abre({clave:()=>({...ESTADO,clave_comprobada:false})},{estado:{clave:false}});
  const caja=v.ids.hablado.children[0];
  caja.children.find(k=>k.tag==='input').value='sk-ant-x';
  await caja.onsubmit({preventDefault(){}});
  assert.match(v.lineas().at(-1)[1],/no he podido comprobarla/);
});

test('Una clave que el servidor rechaza se dice y la caja sigue',async()=>{
  const mal=Object.assign(Error('Eso no parece una clave de Claude.'),{codigo:'CLAVE_RARA'});
  const v=await abre({clave:()=>{throw mal}},{estado:{clave:false}});
  const caja=v.ids.hablado.children[0];
  await caja.onsubmit({preventDefault(){}});
  assert.equal(v.ids.aviso.textContent,'Eso no parece una clave de Claude. [CLAVE_RARA]');
  assert.ok(v.ids.hablado.children.includes(caja));
});

test('Un turno escrito: se ve lo pedido, lo hecho y lo dicho, y suena cada frase en orden',async()=>{
  const pedidas=[];
  const v=await abre({
    turno:()=>[{t:'accion',ve:'recordar · Se llama Alberto.',ok:true,sale:false},
               {t:'texto',d:'Encantada, '},{t:'texto',d:'Alberto.'},{t:'voz',n:1},
               {t:'texto',d:' Dime.'},{t:'voz',n:2},FIN],
    voz:c=>{pedidas.push(c.n);return wav()}});
  await v.escribe('me llamo Alberto');
  assert.deepEqual(v.llamo('turno')[0][1],{texto:'me llamo Alberto'});
  assert.deepEqual(v.lineas(),[['pides','me llamo Alberto'],['hace','recordar · Se llama Alberto.'],
                               ['dice','Encantada, Alberto. Dime.']]);
  assert.deepEqual(pedidas,[1,2]);
  assert.equal(v.caja.sonidos.length,2);
  assert.equal(v.ids.gasto.textContent,'1,51');
  assert.deepEqual(v.ver(),{etapa:'reposo',ocupada:false,viva:false,cerrada:false});
  assert.equal(v.ids.dicho.value,'');
});

test('Lo que LIV va diciendo se le cuenta a la cara según llega, y solo lo que dice ella',async()=>{
  const turno=()=>[{t:'accion',ve:'recordar · Se llama Alberto.',ok:true,sale:false},
                   {t:'texto',d:'Encantada, '},{t:'texto',d:'Alberto.'},{t:'voz',n:1},{t:'texto',d:' Dime.'},{t:'voz',n:2},FIN];
  const v=await abre({turno,voz:()=>wav()});
  await v.escribe('me llamo Alberto');
  // Cada párrafo empieza de cero y crece: quien lo acompañe con un gesto sabe así que es la misma frase.
  assert.deepEqual(v.acompanado,['','Encantada, ','Encantada, Alberto.','Encantada, Alberto. Dime.']);
  assert.ok(!v.acompanado.includes('me llamo Alberto'),'lo que pides tú no es cosa suya');
  // Una cara que no sepa de esto (la de antes) no estorba: el turno sale igual.
  const w=await abre({turno,voz:()=>wav()},{prepara:c=>{delete c.LivCara.dice}});
  await w.escribe('me llamo Alberto');
  assert.deepEqual(w.lineas().at(-1),['dice','Encantada, Alberto. Dime.']);
  assert.deepEqual(w.ver(),{etapa:'reposo',ocupada:false,viva:false,cerrada:false});
});

test('Lo que LIV va diciendo se le cuenta a la cara recortado: con el principio basta',async()=>{
  const largo='Hola. '+'Esto es muy largo. '.repeat(40);
  const v=await abre({turno:()=>[{t:'texto',d:largo},FIN]});
  await v.escribe('cuéntame');
  assert.equal(v.acompanado.at(-1),largo.slice(0,120));
});

// Su figura, fingida: apunta en orden lo que se le pide que haga y lo que va diciendo. `puede`, lo que contesta.
const conFigura=(v,puede=()=>true)=>{
  const pedido=[];
  Object.assign(v.caja.LivCara,{gesto:n=>{pedido.push('gesto '+n);return puede('gesto',n)},
    encuadre:n=>{pedido.push('encuadre '+n);return puede('encuadre',n)&&n},
    dice:t=>{if(t)pedido.push('dice '+t)}});
  return pedido;
};
const MUEVE={t:'accion',ve:'moverse · de cuerpo entero, dar una vuelta',ok:true,sale:false,gesto:'gira',encuadre:'entero'};

test('Lo que le pides a su cuerpo se lo hace su figura: primero cuánto se ve, luego el gesto, y después lo que dice',async()=>{
  const v=await abre({turno:()=>[MUEVE,{t:'sigue'},{t:'texto',d:'Hola.'},FIN]});
  const pedido=conFigura(v);
  await v.escribe('enséñame el traje');
  assert.deepEqual(pedido,['encuadre entero','gesto gira','dice Hola.']);
  // El paso queda escrito como los demás, y en la ficha de lo que hace.
  assert.deepEqual(v.lineas(),[['pides','enséñame el traje'],['hace',MUEVE.ve],['dice','Hola.']]);
  assert.equal(v.panel('paso')[0].ok,true);
  assert.deepEqual(v.ver(),{etapa:'reposo',ocupada:false,viva:false,cerrada:false});
});

test('Solo se le pide a su figura lo que viene dicho, y nada de un paso que ha fallado o que no es suyo',async()=>{
  const v=await abre({turno:()=>[{...MUEVE,encuadre:undefined,gesto:'saluda'},{...MUEVE,gesto:undefined,encuadre:'rostro'},
    {...MUEVE,ok:false,dice:'Ese movimiento no lo sé hacer.'},{t:'accion',ve:'abrir · Revit',ok:true,sale:false},FIN]});
  const pedido=conFigura(v);
  await v.escribe('salúdame de cerca');
  assert.deepEqual(pedido,['gesto saluda','encuadre rostro']);
  assert.deepEqual(v.lineas()[3],['hace falla',MUEVE.ve+' · Ese movimiento no lo sé hacer.']);
});

test('Si su figura no está, lo que le pides no se da por hecho: se lee que el retrato no lo hace',async()=>{
  // Con el retrato puesto dice que no; y una cara de antes, que no sabe de esto, tampoco estorba.
  for(const pon of [v=>conFigura(v,()=>false),()=>[]]){
    const v=await abre({turno:()=>[MUEVE,{...MUEVE,ve:'moverse · saludar',gesto:'saluda',encuadre:undefined},{t:'texto',d:'Hola.'},FIN]});
    pon(v);
    v.caja.escena='agenda';
    await v.escribe('date la vuelta');
    assert.deepEqual(v.lineas().slice(1,3).map(([c,t])=>[c,/ · ahora mismo solo se ve mi retrato/.test(t)]),[['hace falla',true],['hace falla',true]]);
    assert.deepEqual(v.panel('paso').map(p=>p.ok),[false,false]);
    assert.deepEqual(v.escena('pon'),[],'cerró el panel para nada');
    assert.equal(v.ver().ocupada,false);
  }
});

test('Un gesto junto a un panel no lo cierra; verla de medio cuerpo o entera, sí: a su lado solo cabe el rostro',async()=>{
  const con=async paso=>{
    const v=await abre({turno:()=>[{...MUEVE,gesto:undefined,encuadre:undefined,...paso},FIN]});
    conFigura(v);
    v.caja.escena='agenda';
    await v.escribe('muévete');
    return v.escena('pon');
  };
  assert.deepEqual(await con({gesto:'saluda'}),[]);
  assert.deepEqual(await con({encuadre:'rostro'}),[]);
  assert.deepEqual(await con({encuadre:'entero'}),['ella']);
  assert.deepEqual(await con({encuadre:'medio',gesto:'saluda'}),['ella']);
});

test('Si su figura está y no lo hace, se dice por qué: sin efectos de animación, o porque aún está con lo de antes',async()=>{
  for(const [calma,motivo] of [[true,/con los efectos de animación de Windows quitados, eso no lo hago$/],[false,/aún estoy con lo que me has pedido antes$/]]){
    const v=await abre({turno:()=>[{...MUEVE,encuadre:undefined},FIN]});
    conFigura(v,()=>false);
    v.caja.document.body.dataset={encuadre:'rostro'};
    v.caja.matchMedia=()=>({matches:calma});
    await v.escribe('date la vuelta');
    assert.match(v.lineas()[1][1],motivo);
    assert.equal(v.lineas()[1][0],'hace falla');
  }
});

test('En una ventana donde solo cabe su rostro no se dice que se la ve entera',async()=>{
  const v=await abre({turno:()=>[MUEVE,{...MUEVE,encuadre:'rostro'},FIN]});
  conFigura(v);
  v.ids.encuadres.offsetHeight=0;               // sin sitio, la hoja de estilos esconde el selector
  await v.escribe('ponte de cuerpo entero');
  assert.match(v.lineas()[1][1],/ventana tan pequeña solo se me ve el rostro/);
  assert.equal(v.lineas()[2][0],'hace');
});

test('Una acción que falla se ve como fallo, con su motivo',async()=>{
  const v=await abre({turno:()=>[{t:'accion',ve:'abrir · revit',ok:false,dice:'No encuentro eso.',sale:false},FIN]});
  await v.escribe('abre revit');
  assert.deepEqual(v.lineas()[1],['hace falla','abrir · revit · No encuentro eso.']);
});

test('Lo que sale del PC queda marcado',async()=>{
  const v=await abre({turno:()=>[{t:'accion',ve:'mirar la pantalla',ok:true,sale:true},FIN]});
  await v.escribe('qué ves');
  assert.deepEqual(v.lineas()[1],['hace sale','mirar la pantalla']);
});

test('El texto de después de una acción va en párrafo aparte',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Voy.'},{t:'sigue'},
    {t:'accion',ve:'abrir · excel',ok:true,sale:false},{t:'texto',d:'Hecho.'},FIN]});
  await v.escribe('abre excel');
  assert.deepEqual(v.lineas().map(l=>l[1]),['abre excel','Voy.','abrir · excel','Hecho.']);
});

test('Un fallo del servidor se dice con su código y LIV no se queda pensando',async()=>{
  const v=await abre({turno:()=>[{t:'fallo',d:'La clave de Claude no vale.',codigo:'CLAVE_MALA'},FIN]});
  await v.escribe('hola');
  assert.equal(v.ids.aviso.textContent,'La clave de Claude no vale. [CLAVE_MALA]');
  assert.equal(v.ids.aviso.hidden,false);
  assert.equal(v.ver().etapa,'reposo');
  assert.equal(v.ver().ocupada,false);
});

test('Si el servidor no contesta, se dice cómo volver a abrirlo',async()=>{
  const v=await abre();
  v.caja.fetch=async()=>{throw TypeError('Failed to fetch')};
  await v.escribe('hola');
  assert.match(v.ids.aviso.textContent,/INICIAR_LIV\.cmd/);
  assert.equal(v.ver().ocupada,false);
});

test('Lo que no se deshace enseña la orden entera y espera el clic',async()=>{
  const decididos=[];
  const v=await abre({
    turno:()=>[{t:'permiso',n:7,ve:'cerrar Chrome',detalle:'Stop-Process -Name chrome -Force'},
               {t:'texto',d:'Apruébalo en la pantalla.'},FIN],
    permiso:c=>{decididos.push(c);return [{t:'accion',ve:'cerrar Chrome',ok:true},FIN]}});
  await v.escribe('cierra chrome');
  const caja=v.ids.hablado.children.find(k=>k.className==='permiso');
  assert.ok(caja,'no hay caja de permiso');
  assert.equal(caja.children.find(k=>k.tag==='pre').textContent,'Stop-Process -Name chrome -Force');
  assert.deepEqual(decididos,[],'se decidió sin que nadie pulsara');
  const [si,no]=caja.children.filter(k=>k.tag==='button');
  assert.deepEqual([si.textContent,no.textContent],['hazlo','déjalo']);
  await si.onclick();
  assert.deepEqual(decididos,[{n:7,si:true}]);
  assert.ok(!v.ids.hablado.children.includes(caja),'la caja sigue ahí: se podría pulsar dos veces');
  assert.deepEqual(v.lineas().at(-1),['hace','cerrar Chrome']);
});

test('«Déjalo» manda que no',async()=>{
  const decididos=[];
  const v=await abre({turno:()=>[{t:'permiso',n:3,ve:'borrar',detalle:'del x'},FIN],
                      permiso:c=>{decididos.push(c);return [FIN]}});
  await v.escribe('borra eso');
  const caja=v.ids.hablado.children.find(k=>k.className==='permiso');
  await caja.children.filter(k=>k.tag==='button')[1].onclick();
  assert.deepEqual(decididos,[{n:3,si:false}]);
});

test('Callarla mientras habla no cuelga el turno',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Una frase muy larga.'},{t:'voz',n:1},{t:'voz',n:2},FIN],
                      voz:()=>wav()});
  v.caja.autoFin=false;                       // el audio no acaba solo
  const turno=v.escribe('cuéntame');
  await new Promise(r=>setTimeout(r,30));
  assert.equal(v.ver().etapa,'respondiendo');
  assert.equal(v.ids.estado.textContent,'respondiendo · Esc la calla');
  v.ids.nucleo.onclick();                     // tocar la cara
  await Promise.race([turno,new Promise((_,no)=>setTimeout(()=>no(Error('el turno se quedó colgado')),500))]);
  assert.equal(v.llamo('calla').length,1);
  assert.equal(v.caja.sonidos.length,1,'siguió con la frase siguiente después de callarla');
  assert.equal(v.ver().etapa,'reposo');
});

test('Esc la calla igual que tocar la cara; y si no está hablando, no hace nada',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Una frase muy larga.'},{t:'voz',n:1},FIN],voz:()=>wav()});
  v.tecla('Escape');
  assert.equal(v.llamo('calla').length,0,'en reposo no hay nada que callar');
  v.caja.autoFin=false;
  const turno=v.escribe('cuéntame');
  await new Promise(r=>setTimeout(r,30));
  v.tecla('Enter');
  assert.equal(v.llamo('calla').length,0,'solo Esc');
  v.tecla('Escape');
  await Promise.race([turno,new Promise((_,no)=>setTimeout(()=>no(Error('el turno se quedó colgado')),500))]);
  assert.equal(v.llamo('calla').length,1);
  assert.equal(v.ver().etapa,'reposo');
});

test('Ninguna función de la ventana está declarada dos veces: la segunda taparía a la primera sin avisar',()=>{
  const veces={};
  for(const [,nombre] of ui('puente.js').matchAll(/^(?:async )?function (\w+)\(/gm))veces[nombre]=(veces[nombre]||0)+1;
  assert.deepEqual(Object.entries(veces).filter(([,n])=>n>1),[]);
});

test('Sin voz natural dice cada frase con la voz de Windows según llega: muda nunca',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Son las cinco. '},{t:'muda',d:'Son las cinco.'},
                                 {t:'texto',d:'¿Algo más?'},{t:'muda',d:'¿Algo más?'},FIN]});
  await v.escribe('qué hora es');
  assert.deepEqual(v.dichoSistema,['Son las cinco.','¿Algo más?']);
  assert.equal(v.llamo('voz').length,0);
});

test('Si la voz natural falla a mitad, la de Windows dice solo lo que faltaba',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Primera frase. Segunda frase.'},{t:'voz',n:1},
                                 {t:'muda',d:'Segunda frase.'},FIN],voz:()=>wav()});
  await v.escribe('cuéntame');
  assert.equal(v.caja.sonidos.length,1);
  assert.deepEqual(v.dichoSistema,['Segunda frase.'],'repitió en otra voz lo que ya había sonado');
});

test('Mientras hace una cosa no acepta otra, y lo dice',async()=>{
  let suelta;
  const v=await abre({turno:()=>new Promise(r=>{suelta=()=>r([FIN])})});
  const primero=v.escribe('uno');
  await new Promise(r=>setTimeout(r,5));
  await v.escribe('dos');
  assert.equal(v.llamo('turno').length,1);
  assert.match(v.ids.aviso.textContent,/Espera/);
  assert.equal(v.ids.dicho.value,'dos','se perdió lo que estaba escribiendo');
  suelta();await primero;
});

test('La ventana cuenta con el pulso qué permiso de micrófono ve, y si cambia, el nuevo',async()=>{
  const permiso={state:'granted'};
  const v=await abre({},{prepara:c=>{c.navigator.permissions={query:async q=>{assert.equal(q.name,'microphone');return permiso}}}});
  const [late]=v.relojes.find(([,ms])=>ms===1500);
  await late();
  assert.deepEqual(v.llamo('pulso').map(c=>c[1]),[{mic:'granted'}]);
  permiso.state='denied';
  permiso.onchange();                                    // la persona lo bloquea en el candado
  await late();
  assert.deepEqual(v.llamo('pulso').map(c=>c[1]).at(-1),{mic:'denied'});
});

test('Un navegador que no cuenta sus permisos no rompe el pulso',async()=>{
  const v=await abre();
  const [late]=v.relojes.find(([,ms])=>ms===1500);
  await late();
  assert.deepEqual(v.llamo('pulso').map(c=>c[1]),[{}]);
  const rara=await abre({},{prepara:c=>{c.navigator.permissions={query:()=>{throw Error('no')}}}});
  await rara.relojes.find(([,ms])=>ms===1500)[0]();
  assert.deepEqual(rara.llamo('pulso').map(c=>c[1]),[{}]);
});

test('Un aviso que salta se ve y se dice en voz alta',async()=>{
  const dichos=[];
  const v=await abre({pulso:()=>({llamada:false,avisos:[{texto:'Llamar a Hidrotec',tarde:''}]}),
                      di:c=>{dichos.push(c.texto);return wav()}});
  const [late,cada]=v.relojes.find(([,ms])=>ms===1500);
  assert.equal(cada,1500);
  await late();
  await new Promise(r=>setTimeout(r,20));
  assert.deepEqual(v.lineas(),[['hace','aviso'],['dice','Llamar a Hidrotec']]);
  assert.deepEqual(dichos,['Aviso. Llamar a Hidrotec']);
});

test('Una cita de la agenda que está al caer se ve y se dice, sin el «Aviso» delante',async()=>{
  const dichos=[];
  const v=await abre({pulso:()=>({llamada:false,avisos:[{texto:'En 10 minutos: Reunión de obra, en Sala 2.',tarde:'',cita:true}]}),
                      di:c=>{dichos.push(c.texto);return wav()}});
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  await new Promise(r=>setTimeout(r,20));
  assert.deepEqual(v.lineas(),[['hace','agenda'],['dice','En 10 minutos: Reunión de obra, en Sala 2.']]);
  assert.deepEqual(dichos,['En 10 minutos: Reunión de obra, en Sala 2.']);
});

test('En plena conversación fluida, la cita la dice quien está hablando',async()=>{
  const tocan=[{texto:'En 10 minutos: Reunión de obra.',tarde:'',cita:true}];
  const {v,a}=await hablando({pulso:()=>({llamada:false,avisos:tocan.splice(0)})});
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  await new Promise(r=>setTimeout(r,20));
  assert.equal(a.sesion.dichos.length,1);
  assert.match(a.sesion.dichos[0],/^\[Nota de LIV, no de la persona: tiene una cita de su agenda\. En 10 minutos: Reunión de obra\. Díselo en una frase\.\]$/);
  assert.equal(v.llamo('di').length,0,'no habla encima con otra voz');
});

test('Un clic en una cita del panel la abre en el calendario del PC, y si no puede lo dice',async()=>{
  const pedidos=[];
  const v=await abre({agenda_abre:c=>{pedidos.push(c);if(c.n===9)throw Object.assign(new Error('No hay ninguna cita con el número 9.'),{codigo:'AGENDA_NADA'});
                                      return {dice:'Abierta.'}}});
  await v.manos().cita(3);
  assert.deepEqual(pedidos,[{n:3}]);
  assert.deepEqual(v.lineas().at(-1),['hace','cita n.º 3 · abierta en tu calendario']);
  await v.manos().cita(9);
  assert.match(v.ids.aviso.textContent,/No hay ninguna cita con el número 9/);
});

test('El panel dice desde cuándo recuerda lo hablado, y nada si aún no hay diario',async()=>{
  const fila=v=>(v.panel('sentidos').at(-1).find(f=>f.t==='recuerda')||{}).v;
  assert.equal(fila(await abre()),undefined);
  assert.equal(fila(await abre({},{estado:{diario:{turnos:0,desde:''}}})),undefined);
  assert.equal(fila(await abre({},{estado:{diario:{turnos:212,desde:'3 de diciembre'}}})),'lo hablado desde el 3 de diciembre');
});

test('En «Auto» el panel dice con qué dos modelos piensa',async()=>{
  const MODELOS=[{id:'auto',nombre:'Auto'},...ESTADO.modelos];
  const v=await abre({modelo:c=>({...ESTADO,modelos:MODELOS,modelo:c.modelo,cerebros:{charla:'Haiku',fondo:'Opus'}})},
                     {estado:{modelos:MODELOS,cerebros:{charla:'Opus',fondo:'Opus'}}});
  assert.equal(v.ids.modelo.children.length,3);
  assert.equal(v.ids.modelo.children[0].textContent,'Auto');
  const cerebro=()=>v.panel('sentidos').at(-1).find(f=>f.t==='cerebro').v;
  assert.equal(cerebro(),'Opus');
  v.ids.modelo.value='auto';
  await v.ids.modelo.onchange();
  assert.deepEqual(v.llamo('modelo').at(-1)[1],{modelo:'auto'});
  assert.equal(cerebro(),'Auto · Haiku y Opus');
});

test('Un encargo que acaba se ve y se dice en voz alta, y si falló lo dice',async()=>{
  const dichos=[];
  const acabados=[{n:1,titulo:'Resumir informes',como:'hecho',dice:'El resumen está en Documentos, LIV.'},
                  {n:2,titulo:'Buscar normativa',como:'fallo',dice:'No hay conexión con Claude.'}];
  const v=await abre({pulso:()=>({llamada:false,avisos:[],encargos:acabados.splice(0)}),
                      di:c=>{dichos.push(c.texto);return wav()}});
  const pintadas=v.llamo('tablero').length;
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  await new Promise(r=>setTimeout(r,30));
  assert.deepEqual(v.lineas(),[['hace','encargo · Resumir informes'],['dice','El resumen está en Documentos, LIV.'],
                               ['hace','encargo · Buscar normativa · falló'],['dice','No hay conexión con Claude.']]);
  assert.deepEqual(dichos,['He terminado un encargo: Resumir informes. El resumen está en Documentos, LIV.',
                           'No he podido terminar un encargo: Buscar normativa. No hay conexión con Claude.']);
  assert.ok(v.llamo('tablero').length>pintadas,'el panel de encargos se refresca al momento');
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  await new Promise(r=>setTimeout(r,10));
  assert.equal(dichos.length,2,'no lo repite');
});

test('En plena conversación fluida, el encargo que acaba lo cuenta quien está hablando',async()=>{
  const acabados=[{n:1,titulo:'Resumir informes',como:'hecho',dice:'El resumen está en Documentos, LIV.'}];
  const {v,a}=await hablando({pulso:()=>({llamada:false,avisos:[],encargos:acabados.splice(0)})});
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  await new Promise(r=>setTimeout(r,20));
  assert.equal(a.sesion.dichos.length,1);
  assert.match(a.sesion.dichos[0],/^\[Nota de LIV, no de la persona: He terminado un encargo: Resumir informes\. El resumen está en Documentos, LIV\. Cuéntaselo/);
  assert.equal(v.llamo('di').length,0,'no habla encima con otra voz');
  assert.deepEqual(v.lineas().slice(-2),[['hace','encargo · Resumir informes'],['dice','El resumen está en Documentos, LIV.']]);
});

test('Un archivo que llega a una carpeta vigilada se ve y se dice en voz alta',async()=>{
  const dichos=[];
  const llega=[{clase:'vigila',titulo:'Descargas',texto:'Ha llegado un archivo a Descargas: oferta.pdf.'},
               {clase:'rutina',titulo:'Parte',texto:'Hoy no hago más rutinas: han llegado al tope de 2.00 dólares del día.'}];
  const v=await abre({pulso:()=>({llamada:false,avisos:[],encargos:[],novedades:llega.splice(0)}),
                      di:c=>{dichos.push(c.texto);return wav()}});
  const pintadas=v.llamo('tablero').length;
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  await new Promise(r=>setTimeout(r,30));
  assert.deepEqual(v.lineas(),[['hace','vigilancia · Descargas'],['dice','Ha llegado un archivo a Descargas: oferta.pdf.'],
                               ['hace','rutina · Parte'],['dice','Hoy no hago más rutinas: han llegado al tope de 2.00 dólares del día.']]);
  assert.deepEqual(dichos,['Ha llegado un archivo a Descargas: oferta.pdf.',
                           'Hoy no hago más rutinas: han llegado al tope de 2.00 dólares del día.']);
  assert.ok(v.llamo('tablero').length>pintadas);
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  await new Promise(r=>setTimeout(r,10));
  assert.equal(dichos.length,2,'no lo repite');
});

test('Una rutina que salta dice lo que tenía que decir, sin anunciarse; si falla, lo dice',async()=>{
  const dichos=[];
  const acaban=[{n:4,titulo:'Parte de la mañana',como:'hecho',dice:'Hoy hay 8 grados y tienes un aviso a las 12.',origen:'rutina'},
                {n:5,titulo:'Resumen de prensa',como:'fallo',dice:'No hay conexión con Claude.',origen:'rutina'}];
  const v=await abre({pulso:()=>({llamada:false,avisos:[],encargos:acaban.splice(0),novedades:[]}),
                      di:c=>{dichos.push(c.texto);return wav()}});
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  await new Promise(r=>setTimeout(r,30));
  assert.deepEqual(v.lineas(),[['hace','rutina · Parte de la mañana'],['dice','Hoy hay 8 grados y tienes un aviso a las 12.'],
                               ['hace','rutina · Resumen de prensa · falló'],['dice','No hay conexión con Claude.']]);
  assert.deepEqual(dichos,['Hoy hay 8 grados y tienes un aviso a las 12.',
                           'No he podido terminar la rutina Resumen de prensa. No hay conexión con Claude.']);
});

test('Desde el panel se quita una rutina',async()=>{
  const pedidos=[];
  const v=await abre({rutina_quita:c=>{pedidos.push(c);if(c.n===9)throw Object.assign(new Error('No hay ninguna rutina ni vigilancia con ese número.'),{codigo:'RUTINA_NADA'});
                                       return {...PANELES,rutinas:[]}}});
  await v.manos().rutinaQuita(1);
  assert.deepEqual(pedidos,[{n:1}]);
  assert.deepEqual(v.panel('pinta').at(-1).rutinas,[]);
  await v.manos().rutinaQuita(9);
  assert.match(v.ids.aviso.textContent,/No hay ninguna rutina/);
});

test('Desde la tarjeta se añade, se marca y se borra una tarea, y se enteran los paneles y la ficha de tu día',async()=>{
  const pedidos=[];
  const queda={pendientes:[],hechas:[],total:0,vencidas:0,hoy:0,hechas_hoy:1};
  const v=await abre({tarea:c=>{pedidos.push(c);if(c.n===9)throw Object.assign(new Error('No hay ninguna tarea con el número 9.'),{codigo:'TAREA_NADA'});
                                return {...PANELES,ligero:true,tareas:queda}}});
  await v.manos().tarea({n:1,hecha:true});
  await v.manos().tarea({pon:'Llamar al proveedor'});
  await v.manos().tarea({n:1,quita:true});
  assert.deepEqual(pedidos,[{n:1,hecha:true},{pon:'Llamar al proveedor'},{n:1,quita:true}]);
  assert.deepEqual(v.panel('pinta').at(-1).tareas,queda);
  assert.deepEqual(v.escena('pinta').at(-1).tareas,queda);
  await v.manos().tarea({n:9,hecha:true});
  assert.match(v.ids.aviso.textContent,/No hay ninguna tarea/);
});

test('La mano de los contactos llama a su ruta y devuelve lo que diga: el panel, o el fallo para decirlo en la ficha',async()=>{
  const pedidos=[];
  const queda={contactos:[{n:1,nombre:'Luis Ortega',correo:'luis@hidrotec.test',empresa:'',telefono:'',nota:''}],total:1,sugeridos:[],ultimo:1};
  const v=await abre({contacto:c=>{pedidos.push(c);if(c.pon&&c.pon.correo==='no es')throw Object.assign(new Error('«no es» no es una dirección de correo.'),{codigo:'CONTACTO_CORREO'});
                                   return queda}});
  assert.deepEqual(await v.manos().contacto({pon:{nombre:'Luis Ortega',correo:'luis@hidrotec.test'}}),queda);
  await assert.rejects(v.manos().contacto({pon:{nombre:'Ana',correo:'no es'}}),/no es una dirección de correo/);
  assert.deepEqual(pedidos,[{pon:{nombre:'Luis Ortega',correo:'luis@hidrotec.test'}},{pon:{nombre:'Ana',correo:'no es'}}]);
  // No va al aviso general: quien lo pide (la ficha del contacto) lo dice junto al dato que no vale.
  assert.doesNotMatch(v.ids.aviso.textContent||'',/dirección de correo/);
});

test('Las manos de los proyectos llaman a sus rutas: guardar devuelve el panel o el fallo, y lo que se abre queda dicho',async()=>{
  const pedidos=[];
  const queda={proyectos:[],total:0,vez:1,ficha:null,contactos:[]};
  const v=await abre({proyecto:c=>{pedidos.push(['proyecto',c]);if(c.pon&&!c.pon.nombre)throw Object.assign(new Error('Hace falta el nombre del proyecto.'),{codigo:'PROYECTO_VACIO'});
                                   return queda},
                      proyecto_carpetas:c=>{pedidos.push(['carpetas',c]);return {ruta:'C:\\Users\\ana',carpetas:[]}},
                      proyecto_abre:c=>{pedidos.push(['abre',c]);if(c.n===9)throw Object.assign(new Error('Ese proyecto ya no está.'),{codigo:'PROYECTO_NADA'});
                                        return {dice:c.rel?'Abierto Memoria.docx.':'Abierta la carpeta de «Hospital de Talca».'}}});
  assert.deepEqual(await v.manos().proyecto({pon:{nombre:'Hospital de Talca'}}),queda);
  await assert.rejects(v.manos().proyecto({pon:{nombre:''}}),/Hace falta el nombre/);
  assert.deepEqual(JSON.parse(JSON.stringify(await v.manos().carpetas('C:\\Users\\ana'))),{ruta:'C:\\Users\\ana',carpetas:[]});
  await v.manos().carpetas('');
  await v.manos().proyectoAbre(1,'Memoria.docx');
  assert.deepEqual(v.lineas().at(-1),['hace','proyecto · Abierto Memoria.docx.']);
  await v.manos().proyectoAbre(1);
  assert.deepEqual(v.lineas().at(-1),['hace','proyecto · Abierta la carpeta de «Hospital de Talca».']);
  const antes=v.lineas().length;
  await assert.rejects(v.manos().proyectoAbre(9),/ya no está/);
  assert.equal(v.lineas().length,antes,'lo que no se abre no se da por abierto');
  assert.deepEqual(pedidos,[['proyecto',{pon:{nombre:'Hospital de Talca'}}],['proyecto',{pon:{nombre:''}}],['carpetas',{ruta:'C:\\Users\\ana'}],['carpetas',{ruta:''}],
                            ['abre',{n:1,rel:'Memoria.docx'}],['abre',{n:1}],['abre',{n:9}]]);
  // No van al aviso general: el panel lo dice junto a lo que no vale.
  assert.doesNotMatch(v.ids.aviso.textContent||'',/nombre del proyecto|ya no está/);
});

test('Desde el panel se para un encargo en marcha y se lee lo que sacó uno terminado',async()=>{
  const pedidos=[];
  const v=await abre({encargo_para:c=>{pedidos.push(c);if(c.n===9)throw Object.assign(new Error('No hay ningún encargo con ese número.'),{codigo:'ENCARGO_NADA'});
                                       return {...PANELES,encargos:[{n:1,titulo:'Resumir',como:'parado',paso:'',pasos:2,usd:0.01,segundos:40,dice:'Lo has parado.'}]}}});
  await v.manos().encargoPara(1);
  assert.deepEqual(pedidos,[{n:1}]);
  assert.equal(v.panel('pinta').at(-1).encargos[0].como,'parado');
  v.manos().encargoVer({n:1,titulo:'Resumir informes',dice:'El resumen está en Documentos, LIV.'});
  assert.deepEqual(v.lineas().slice(-2),[['hace','encargo · Resumir informes'],['dice','El resumen está en Documentos, LIV.']]);
  await v.manos().encargoPara(9);
  assert.match(v.ids.aviso.textContent,/No hay ningún encargo/);
});

test('Un aviso sin voz natural, o con la voz rota, se dice con la de Windows',async()=>{
  const sin=await abre({pulso:()=>({llamada:false,avisos:[{texto:'Sacar la pizza',tarde:''}]})},
                       {estado:{voz:{instalada:false,viva:false,donde:'',porque:''}}});
  await sin.relojes.find(([,ms])=>ms===1500)[0]();
  await new Promise(r=>setTimeout(r,20));
  assert.deepEqual(sin.dichoSistema,['Aviso. Sacar la pizza']);
  assert.equal(sin.llamo('di').length,0,'pidió una voz que sabe que no hay');

  const rota=await abre({pulso:()=>({llamada:false,avisos:[{texto:'Sacar la pizza',tarde:''}]}),
                         di:()=>{throw Error('La voz no ha arrancado.')}});
  await rota.relojes.find(([,ms])=>ms===1500)[0]();
  await new Promise(r=>setTimeout(r,20));
  assert.deepEqual(rota.dichoSistema,['Aviso. Sacar la pizza']);
  assert.equal(rota.ver().etapa,'reposo');
});

test('La tecla de llamada abre la conversación',async()=>{
  let abierto=0;
  const v=await abre({pulso:()=>({llamada:true,avisos:[]})});
  v.caja.LivOido.abre=async()=>{abierto++};
  v.caja.LivOido.escucha=()=>new Promise(()=>{});       // se queda escuchando
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  await new Promise(r=>setTimeout(r,10));
  assert.equal(abierto,1);
  assert.equal(v.ver().viva,true);
  assert.equal(v.ids.estado.textContent,'escuchando');
});

test('Si el micrófono no abre, dice por qué y no se queda escuchando',async()=>{
  const v=await abre();
  v.caja.LivOido.abre=async()=>{throw Error('No encuentro ningún micrófono conectado.')};
  await v.ids.mic.onclick();
  await new Promise(r=>setTimeout(r,5));
  assert.equal(v.ids.aviso.textContent,'No encuentro ningún micrófono conectado.');
  assert.equal(v.ver().viva,false);
});

test('Lo que oye se manda como audio y lo entendido se enseña',async()=>{
  const clip=new Blob(['RIFFvoz'],{type:'audio/wav'});
  let veces=0;
  const v=await abre({turno:c=>{assert.ok(c instanceof Blob);
    return [{t:'oido',d:'¿Qué hora es?'},{t:'texto',d:'Las cinco.'},FIN]}});
  v.caja.LivOido.escucha=async()=>{veces++;if(veces===1)return clip;return new Promise(()=>{})};
  v.ids.mic.onclick();
  await new Promise(r=>setTimeout(r,40));
  assert.deepEqual(v.lineas(),[['pides','¿Qué hora es?'],['dice','Las cinco.']]);
  assert.equal(veces,2,'no volvió a escuchar después de contestar');
});

test('Cerrar lo pide al servidor y deja la pantalla diciéndolo',async()=>{
  const v=await abre({salir:()=>({})});
  await v.ids.salir.onclick();
  assert.equal(v.llamo('salir').length,1);
  assert.match(v.lineas().at(-1)[1],/se ha cerrado/);
  assert.equal(v.ids.estado.textContent,'cerrada');
  await v.escribe('hola');
  assert.equal(v.llamo('turno').length,0);
});

test('Cada turno enseña cuánto tardó cada parte',async()=>{
  const v=await abre({turno:()=>[{t:'oido',d:'hola',s:0.8},{t:'texto',d:'Hola.'},
    {t:'fin',usd:0.012,mes:1.6,segundos:5,tiempos:{audio:3.5,oido:0.8,piensa:2.1,escribe:1.2,voz:3,muda:false,total:6.4}}]});
  v.caja.LivOido.escucha=(()=>{let n=0;return async()=>n++?new Promise(()=>{}):new Blob(['x'])})();
  v.ids.mic.onclick();
  await new Promise(r=>setTimeout(r,40));
  assert.deepEqual(v.lineas().at(-1),['hace tiempos','te escuché 3,5 s · entenderte 0,8 s · pensar 2,1 s · escribir 1,2 s · voz 3,0 s · total 6,4 s · 0,012 $']);
});

test('Un turno escrito no inventa un tiempo de oído',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Hola.'},
    {t:'fin',usd:0,mes:1.5,segundos:2,tiempos:{oido:0,piensa:1.5,voz:null,total:2}}]});
  await v.escribe('hola');
  assert.deepEqual(v.lineas().at(-1),['hace tiempos','pensar 1,5 s · total 2,0 s']);
});

test('Enseña con qué oído y dónde corre cada cosa, y avisa si algo la hace lenta',async()=>{
  const lenta={...ESTADO,voz:{instalada:true,viva:true,donde:'cpu',porque:''}};
  let veces=0;
  const v=await abre({estado:()=>veces++?lenta:ESTADO,turno:()=>[FIN]});
  const filas=v.cara.filter(c=>c[0]==='lecturas').at(-1)[1];
  assert.deepEqual([...filas].map(f=>f.t+': '+f.v),
    ['cerebro: Opus','oído: mediano · gráfica','voz: natural · gráfica','internet: sí',
     'equipo: Intel Core i5-12400F · 6 núcleos · 24 GB · NVIDIA GeForce RTX 3060 (12 GB)']);
  assert.equal(v.ids.aviso.hidden,true);
  await v.escribe('hola');
  await new Promise(r=>setTimeout(r,10));
  assert.match(v.ids.aviso.textContent,/voz natural está funcionando con el procesador/);
  assert.match(v.ids.aviso.textContent,/ACTIVAR_VOZ_NATURAL\.cmd/);
});

test('Si el PC puede con más de lo instalado, dice qué falta y con qué archivo se pone',async()=>{
  // Una tarjeta de 12 GB con solo el oído pequeño y sin la voz natural.
  const corta={...ESTADO,oido:{listo:true,porque:'',cual:'small',donde:'cuda'},voz:{instalada:false,viva:false,donde:'',porque:''},
    equipo:{...ESTADO.equipo,falta:['el oído mediano','la voz natural']}};
  const v=await abre({estado:()=>corta,turno:()=>[FIN]});       // al abrir, sin esperar a que le hables
  await new Promise(r=>setTimeout(r,10));
  assert.match(v.ids.aviso.textContent,/Este PC puede con más: oído mediano y voz natural/);
  assert.match(v.ids.aviso.textContent,/Falta instalar el oído mediano y la voz natural\. Cierra LIV y ejecuta PREPARAR_VOZ\.cmd/);
});

test('En un PC nuevo enseña que está instalando el oído, por dónde va, y avisa al acabar',async()=>{
  const sin={...ESTADO,oido:{listo:false,porque:'',cual:'',donde:''},voz:{instalada:false,viva:false,donde:'',porque:''},
    equipo:{...SIN_TARJETA,falta:['el oído']}};
  const pasos=[
    {...sin,instalando:{activa:true,que:'el oído',linea:'Collecting faster-whisper==1.2.1',minutos:0.1,error:'',acabo:''}},
    {...sin,instalando:{activa:true,que:'el oído',linea:'bajando el modelo',minutos:2.2,error:'',acabo:''}},
    {...sin,oido:{listo:true,porque:'',cual:'small',donde:'cpu'},equipo:SIN_TARJETA,
      instalando:{activa:false,que:'el oído',linea:'',minutos:0,error:'',acabo:'el oído'}}];
  const vistos=[];
  const v=await abre({estado:()=>pasos.length>1?pasos.shift():pasos[0]});
  // No manda a abrir ningún archivo: lo está haciendo ella.
  assert.match(v.ids.aviso.textContent,/Estoy instalando el oído para este PC.*no hay que hacer nada.*Collecting faster-whisper/);
  assert.doesNotMatch(v.ids.aviso.textContent,/PREPARAR_VOZ/);
  for(let n=0;n<60&&v.ids.aviso.hidden===false;n++){vistos.push(v.ids.aviso.textContent);await new Promise(r=>setTimeout(r,100))}
  assert.ok(vistos.some(t=>/van 2 min · bajando el modelo/.test(t)),vistos.join('|'));
  assert.equal(v.ids.aviso.hidden,true);
  assert.deepEqual(v.lineas().at(-1),['hace','He instalado el oído. Ya puedes hablarme.']);
});

test('Si la instalación falla dice por qué y cómo reintentarla',async()=>{
  const rota={...ESTADO,oido:{listo:false,porque:'',cual:'',donde:''},equipo:{...SIN_TARJETA,falta:['el oído']},
    instalando:{activa:false,que:'el oído',linea:'',minutos:0,acabo:'',
      error:'No se ha podido instalar el oído: Could not find a version that satisfies faster-whisper'}};
  const v=await abre({estado:()=>rota});
  assert.match(v.ids.aviso.textContent,/No se ha podido instalar el oído: Could not find.*cierra LIV y vuelve a abrirla/);
});

test('La voz natural se ofrece con un botón, y un clic la instala',async()=>{
  const capaz={...ESTADO,voz:{instalada:false,viva:false,donde:'',porque:''},equipo:{...ESTADO.equipo,falta:['la voz natural']}};
  let pedido=null;
  const v=await abre({estado:()=>capaz,
    instala:c=>{pedido=c;return {...capaz,instalando:{activa:false,que:'',linea:'',minutos:0,error:'',acabo:''}}}});
  await new Promise(r=>setTimeout(r,10));
  assert.match(v.ids.aviso.textContent,/puede con la voz natural.*9 GB/);
  const botones=v.ids.aviso.children.filter(k=>typeof k!=='string');
  assert.deepEqual(botones.map(b=>b.textContent),['instalarla','ahora no']);
  assert.equal(v.llamo('instala').length,0,'la bajó sin preguntar');
  await botones[0].onclick();
  assert.deepEqual(pedido,{voz:true});
});

test('«Ahora no» quita la oferta de la voz natural',async()=>{
  const capaz={...ESTADO,voz:{instalada:false,viva:false,donde:'',porque:''},equipo:{...ESTADO.equipo,falta:['la voz natural']}};
  const v=await abre({estado:()=>capaz});
  await new Promise(r=>setTimeout(r,10));
  v.ids.aviso.children.filter(k=>typeof k!=='string')[1].onclick();
  assert.equal(v.ids.aviso.hidden,true);
  assert.equal(v.llamo('instala').length,0);
});

test('En un PC sin tarjeta NVIDIA, ir con el procesador no es un aviso',async()=>{
  const modesto={...ESTADO,oido:{listo:true,porque:'',cual:'small',donde:'cpu'},voz:{instalada:false,viva:false,donde:'',porque:''},
    equipo:SIN_TARJETA};
  const v=await abre({estado:()=>modesto,turno:()=>[FIN]});
  await v.escribe('hola');
  await new Promise(r=>setTimeout(r,10));
  assert.equal(v.ids.aviso.hidden,true,v.ids.aviso.textContent);
  const filas=JSON.stringify(v.cara.filter(c=>c[0]==='lecturas').at(-1)[1]);
  assert.match(filas,/"equipo","v":"Intel Core i3-10100 · 4 núcleos · 8 GB · Intel UHD Graphics 630"/);
});

test('Con tarjeta NVIDIA y el oído en el procesador, lo dice',async()=>{
  const lento={...ESTADO,oido:{listo:true,porque:'',cual:'medium',donde:'cpu'}};
  const v=await abre({estado:()=>lento,turno:()=>[FIN]});
  await new Promise(r=>setTimeout(r,10));
  assert.match(v.ids.aviso.textContent,/El oído no está usando la gráfica de este PC/);
});

test('Sin el oído instalado manda a un solo archivo, que reconoce el PC',async()=>{
  const muda={...ESTADO,oido:{listo:false,porque:'',cual:'',donde:''},equipo:{...SIN_TARJETA,falta:['el oído']}};
  const v=await abre({estado:()=>muda});
  assert.match(v.ids.aviso.textContent,/falta instalar el oído.*PREPARAR_VOZ\.cmd/);
});

test('Las voces de Windows llegan tarde: las espera en vez de quedarse callada',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Hola, Alberto.'},{t:'muda',d:'Hola, Alberto.'},FIN]});
  // Como en Edge: la primera vez la lista viene vacía, y llega después.
  let lista=[];
  v.caja.speechSynthesis.getVoices=()=>lista;
  vm.runInContext('vocesWin=[]',v.caja);
  setTimeout(()=>{lista=[{lang:'es-ES'}]},250);
  await v.escribe('hola');
  assert.deepEqual(v.dichoSistema,['Hola, Alberto.']);
});

test('Sin voz en español usa la que haya, y sin ninguna lo dice',async()=>{
  const otra=await abre({turno:()=>[{t:'muda',d:'Hola.'},FIN]});
  otra.caja.speechSynthesis.getVoices=()=>[{lang:'en-US'}];
  vm.runInContext('vocesWin=[]',otra.caja);
  await otra.escribe('hola');
  assert.deepEqual(otra.dichoSistema,['Hola.']);

  const ninguna=await abre({turno:()=>[{t:'muda',d:'Hola.'},FIN]});
  ninguna.caja.speechSynthesis.getVoices=()=>[];
  vm.runInContext('vocesWin=[]',ninguna.caja);
  await ninguna.escribe('hola');
  assert.deepEqual(ninguna.dichoSistema,[]);
  assert.match(ninguna.ids.aviso.textContent,/no tiene ninguna voz instalada/);
  assert.equal(ninguna.ver().etapa,'reposo','se quedó colgada esperando una voz');
});

test('Si la voz natural falla, dice el motivo con sus palabras',async()=>{
  const rota={...ESTADO,voz:{instalada:true,viva:true,donde:'cuda',porque:'Esa frase no ha salido (RuntimeError: CUDA out of memory).'}};
  let veces=0;
  const v=await abre({estado:()=>veces++?rota:ESTADO,
    turno:()=>[{t:'texto',d:'Hola.'},{t:'muda',d:'Hola.'},
               {t:'fin',usd:0,mes:1.5,segundos:1,tiempos:{audio:null,oido:0,piensa:0.6,escribe:0.4,voz:0.1,muda:true,total:1.1}}]});
  await v.escribe('hola');
  await new Promise(r=>setTimeout(r,10));
  assert.match(v.ids.aviso.textContent,/voz natural ha fallado.*CUDA out of memory/);
  // Y si vuelve a fallar, vuelve a decirlo: no vale con haberlo dicho una vez.
  await v.escribe('otra vez');
  await new Promise(r=>setTimeout(r,10));
  assert.match(v.ids.aviso.textContent,/voz natural ha fallado.*CUDA out of memory/);
  assert.deepEqual(v.lineas().at(-1),['hace tiempos','pensar 0,6 s · escribir 0,4 s · voz natural: falló · total 1,1 s']);
});

test('Mientras la voz carga al abrir lo dice, y lo quita cuando está lista',async()=>{
  const cargando={...ESTADO,voz:{instalada:true,viva:false,donde:'',porque:''}};
  let veces=0;
  const v=await abre({estado:()=>veces++<1?cargando:ESTADO});
  assert.match(v.ids.aviso.textContent,/Cargando la voz y el oído/);
  await vm.runInContext('esperaVoz(5,20)',v.caja);
  assert.equal(v.ids.aviso.hidden,true,'el aviso de carga se quedó puesto');
});

test('Un conector que no arranca se dice, con su motivo, y el resto se cuenta',async()=>{
  const con={...ESTADO,habilidades:['buenos-dias','crear-habilidad'],conectores:[
    {nombre:'archivos',estado:'listo',herramientas:14,porque:''},
    {nombre:'correo',estado:'fallo',herramientas:0,porque:'MCPError: Connection closed'}]};
  const v=await abre({estado:()=>con});
  await new Promise(r=>setTimeout(r,10));
  assert.match(v.ids.aviso.textContent,/conector «correo» no ha arrancado \(MCPError: Connection closed\)/);
  const leido=JSON.stringify(v.cara.filter(c=>c[0]==='lecturas').at(-1)[1]);
  assert.match(leido,/"conectores","v":"1 de 2 · 14 herramientas"/);
  assert.match(leido,/"habilidades","v":"2"/);
});

test('Sin la llave de la ventana no llama a nada y dice cómo abrirla',async()=>{
  const v=await abre({},{llave:''});
  assert.equal(v.llamadas.length,0);
  assert.match(v.ids.aviso.textContent,/INICIAR_LIV\.cmd/);
});

// ───── En línea o en este PC ─────────────────────
const LINEA={modo:'linea',voz:{instalada:false,viva:false,donde:'',porque:''},oido:{listo:false,porque:'',cual:'',donde:''}};
const dictable=dicta=>caja=>{Object.assign(caja.LivOido,{dictable:true,dicta})};

test('La primera vez pregunta cómo oír y hablar, y lo elegido se guarda',async()=>{
  const pedidos=[];
  const v=await abre({modo:c=>{pedidos.push(c.modo);return {...ESTADO,...LINEA}}},{estado:{modo:''}});
  const caja=v.ids.hablado.children[0];
  assert.match(caja.textContent,/¿Cómo quieres que te escuche y te hable\?/);
  // Dice lo que cuesta cada una: en línea la voz sale del PC; en el PC pesa.
  assert.match(caja.textContent,/pasa por el servicio de voz del navegador/);
  assert.match(caja.textContent,/instala de 1 a 9 GB/);
  const botones=caja.children.filter(k=>k.tag==='button');
  assert.deepEqual(botones.map(b=>b.textContent),['rápida · en línea','privada · en este PC']);
  await botones[0].onclick();
  assert.deepEqual(pedidos,['linea']);
  assert.ok(!v.ids.hablado.children.includes(caja));
  assert.match(v.lineas().at(-1)[1],/en línea\. Ya puedes hablarme/);
});

test('Sin haber elegido, el micrófono pregunta en vez de escuchar',async()=>{
  let abierto=0;
  const v=await abre({},{estado:{modo:''},prepara:c=>{c.LivOido.abre=async()=>{abierto++}}});
  v.ids.hablado.replaceChildren();
  v.ids.mic.onclick();
  await new Promise(r=>setTimeout(r,10));
  assert.equal(abierto,0);
  assert.equal(v.ids.hablado.children[0].id,'modos');
});

test('El botón «voz» deja cambiar de modo, y marca el que está puesto',async()=>{
  const v=await abre({modo:()=>({...ESTADO,...LINEA})});
  v.ids.voz.onclick();
  const botones=v.ids.hablado.children[0].children.filter(k=>k.tag==='button');
  assert.deepEqual(botones.slice(0,2).map(b=>b.textContent),['rápida · en línea','privada · en este PC ✓']);
  assert.equal(botones.at(-1).textContent,'cerrar');
  botones.at(-1).onclick();
  assert.equal(v.ids.hablado.children.length,0,'«cerrar» no quita la caja');
});

test('En línea lo que dices llega ya en texto: no se manda audio ni se usa el oído del PC',async()=>{
  let veces=0, micro=0;
  const v=await abre({turno:c=>{assert.deepEqual(c,{texto:'¿Qué hora es?'});return [{t:'texto',d:'Las cinco.'},{t:'muda',d:'Las cinco.'},FIN]}},
    {estado:LINEA,prepara:c=>{
      c.LivOido.abre=async()=>{micro++};
      dictable(async(sigue,nivel,medias)=>{veces++;if(veces===1){medias('¿Qué hora');return '¿Qué hora es?'}return new Promise(()=>{})})(c);
    }});
  v.ids.mic.onclick();
  await new Promise(r=>setTimeout(r,60));
  assert.equal(micro,0,'abrió el micrófono para el oído del PC');
  assert.deepEqual(v.lineas().slice(0,2),[['pides','¿Qué hora es?'],['dice','Las cinco.']]);
  assert.deepEqual(v.dichoSistema,['Las cinco.']);
  assert.ok(!v.lineas().some(l=>/voz natural: falló/.test(l[1])),'llamó fallo a hablar en línea');
  assert.equal(veces,2,'no volvió a escuchar después de contestar');
  assert.equal(v.ids.aviso.hidden,true);
});

test('En línea no avisa de que falta instalar nada',async()=>{
  const v=await abre({},{estado:{...LINEA,equipo:{...SIN_TARJETA,falta:['el oído']}},prepara:dictable(async()=>'')});
  assert.equal(v.ids.aviso.hidden,true);
  assert.equal(v.ids.hablado.children.length,0);
  assert.match(v.ids.pie.textContent,/servicio de voz del navegador/);
  const filas=v.cara.filter(c=>c[0]==='lecturas').at(-1)[1];
  assert.equal(filas.filter(f=>f.t==='oído'||f.t==='voz').map(f=>f.v).join(' | '),'en línea | en línea');
});

test('Si el servicio en línea no responde y este PC tiene oído, sigue con él y lo dice',async()=>{
  let locales=0;
  const mal=Object.assign(Error('El reconocimiento de voz en línea no responde: no hay conexión con el servicio.'),{codigo:'DICTADO'});
  const v=await abre({},{estado:{modo:'linea'},prepara:c=>{
    dictable(async()=>{throw mal})(c);
    c.LivOido.escucha=()=>{locales++;return new Promise(()=>{})};
  }});
  v.ids.mic.onclick();
  await new Promise(r=>setTimeout(r,40));
  assert.equal(locales,1,'no pasó al oído de este PC');
  assert.match(v.ids.aviso.textContent,/no responde.*Te escucho con el oído de este PC/);
  assert.equal(v.ver().viva,true);
});

test('Si el servicio en línea no responde y no hay oído en el PC, lo dice y no se queda escuchando',async()=>{
  const mal=Object.assign(Error('Este navegador no deja usar su reconocimiento de voz.'),{codigo:'DICTADO'});
  const v=await abre({},{estado:LINEA,prepara:dictable(async()=>{throw mal})});
  v.ids.mic.onclick();
  await new Promise(r=>setTimeout(r,40));
  assert.match(v.ids.aviso.textContent,/no deja usar.*escribirme.*«voz»/);
  assert.deepEqual(v.ver(),{etapa:'reposo',ocupada:false,viva:false,cerrada:false});
});

test('En línea no dice que está cargando nada, aunque este PC tenga la voz natural instalada',async()=>{
  // Lo que salía: «Cargando la voz y el oído en la gráfica…», recién elegido «en línea».
  const parada={instalada:true,viva:false,donde:'',porque:''};
  const v=await abre({modo:()=>({...ESTADO,modo:'linea',voz:parada})},
    {estado:{modo:'',voz:parada},prepara:dictable(async()=>'')});
  assert.equal(v.ids.aviso.hidden,true,'sin haber elegido ya decía que cargaba: '+v.ids.aviso.textContent);
  await v.ids.hablado.children[0].children.find(k=>k.textContent==='rápida · en línea').onclick();
  await new Promise(r=>setTimeout(r,20));
  assert.equal(v.ids.aviso.hidden,true,'en línea dice: '+v.ids.aviso.textContent);
  assert.equal(v.llamo('estado').length,1,'se quedó preguntando si la voz había cargado');
});

test('Al elegir «en este PC» sí dice que está cargando, y lo quita cuando acaba',async()=>{
  const parada={instalada:true,viva:false,donde:'',porque:''};
  let veces=0;
  const v=await abre({modo:()=>({...ESTADO,voz:parada}),estado:()=>veces++<1?{...ESTADO,modo:'',voz:parada}:ESTADO},
    {prepara:c=>{const real=c.setTimeout;c.setTimeout=(f,ms)=>real(f,Math.min(ms,5))}});
  await v.ids.hablado.children[0].children.find(k=>k.textContent==='privada · en este PC').onclick();
  assert.match(v.ids.aviso.textContent,/Cargando la voz y el oído/);
  await new Promise(r=>setTimeout(r,60));
  assert.equal(v.ids.aviso.hidden,true,'el aviso de carga se quedó puesto');
});

test('En línea sin reconocimiento de voz en la ventana, lo dice al abrir',async()=>{
  const v=await abre({},{estado:LINEA});
  assert.match(v.ids.aviso.textContent,/no trae reconocimiento de voz en línea/);
  v.ids.mic.onclick();
  await new Promise(r=>setTimeout(r,10));
  assert.equal(v.ver().viva,false);
});

const VOCES=[
  {name:'Microsoft Helena - Spanish (Spain)',lang:'es-ES',localService:true},
  {name:'Microsoft David - English (United States)',lang:'en-US',localService:true},
  {name:'Microsoft Alvaro Online (Natural) - Spanish (Spain)',lang:'es-ES',localService:false},
  {name:'Microsoft Dalia Online (Natural) - Spanish (Mexico)',lang:'es-MX',localService:false}];
const conVoces=(usadas,habla)=>c=>{
  c.speechSynthesis={getVoices:()=>VOCES,cancel(){},resume(){},speak:u=>{usadas.push(u.voice.name);habla(u)}};
};

test('Habla con la voz natural en línea del navegador antes que con la robótica de Windows',async()=>{
  const usadas=[];
  const v=await abre({turno:()=>[{t:'texto',d:'Hola.'},{t:'muda',d:'Hola.'},FIN]},
    {estado:LINEA,prepara:conVoces(usadas,u=>setTimeout(()=>{u.onstart();u.onend()},1))});
  await v.escribe('hola');
  assert.deepEqual(usadas,['Microsoft Dalia Online (Natural) - Spanish (Mexico)']);
});

test('Junto a la cara pone con qué voz habla: cuál, en qué idioma y de qué clase',async()=>{
  const fila=v=>v.cara.filter(c=>c[0]==='lecturas').at(-1)[1].find(f=>f.t==='voz').v;
  const natural=await abre({},{estado:LINEA,prepara:c=>{conVoces([],()=>{})(c);dictable(async()=>'')(c)}});
  assert.equal(fila(natural),'Dalia (Natural) · es-MX · natural, en línea');
  // Un PC sin las naturales: se ve que es la de Windows, la que suena a robot.
  const robot=await abre({},{estado:LINEA,prepara:c=>{
    dictable(async()=>'')(c);
    c.speechSynthesis={getVoices:()=>VOCES.slice(0,2),cancel(){},speak(){}};
  }});
  assert.equal(fila(robot),'Helena · es-ES · de Windows');
});

test('Si las voces llegan después de abrir, la fila se pone al día',async()=>{
  let hay=[];
  const v=await abre({},{estado:LINEA,prepara:c=>{
    dictable(async()=>'')(c);
    c.speechSynthesis={getVoices:()=>hay,cancel(){},speak(){}};
  }});
  const fila=()=>v.cara.filter(c=>c[0]==='lecturas').at(-1)[1].find(f=>f.t==='voz').v;
  assert.equal(fila(),'en línea');
  hay=VOCES;
  v.caja.speechSynthesis.onvoiceschanged();
  assert.equal(fila(),'Dalia (Natural) · es-MX · natural, en línea');
});

test('Una voz que no arranca no cuelga el turno: se aparta y habla la siguiente',async()=>{
  const usadas=[];
  const v=await abre({turno:()=>[{t:'texto',d:'Hola.'},{t:'muda',d:'Hola.'},FIN]},
    {estado:LINEA,prepara:c=>{
      c.LIV_ARRANCA=30;
      // Las «Online» no suenan (sin conexión con su servicio): nunca dan señal.
      conVoces(usadas,u=>{if(!/Online/.test(u.voice.name))setTimeout(()=>{u.onstart();u.onend()},1)})(c);
    }});
  const empieza=Date.now();
  await v.escribe('hola');
  assert.deepEqual(usadas,['Microsoft Dalia Online (Natural) - Spanish (Mexico)',
    'Microsoft Alvaro Online (Natural) - Spanish (Spain)','Microsoft Helena - Spanish (Spain)']);
  assert.ok(Date.now()-empieza<1500,'esperó demasiado a una voz que no arranca');
  assert.deepEqual(v.ver(),{etapa:'reposo',ocupada:false,viva:false,cerrada:false});
  // Y la siguiente frase ya no vuelve a probar las que no suenan.
  usadas.length=0;
  await v.escribe('otra');
  assert.deepEqual(usadas,['Microsoft Helena - Spanish (Spain)']);
});

// ───── La voz profesional (ElevenLabs) ─────────────────────
const SIN_PRO={clave:false,activa:false,voz:'',nombre:'',modelo:'',porque:''};
const CON_PRO={clave:true,activa:true,voz:'v-valeria',nombre:'Valeria',modelo:'eleven_v4_turbo',porque:''};
const VOCES_PRO=[{id:'v-valeria',nombre:'Valeria',detalle:'mujer · en español'},{id:'v-mateo',nombre:'Mateo',detalle:'hombre · en español'}];
const dentro=(caja,tag)=>caja.children.filter(k=>k.tag===tag);
const boton=(caja,texto)=>caja.children.find(k=>k.tag==='button'&&k.textContent===texto);
// Los campos de clave: en la caja hay además la barra del ritmo, que también es un «input».
const claves=caja=>dentro(caja,'input').filter(k=>k.type==='password');

test('La primera pregunta va sola: la voz profesional se ofrece después, con el botón «voz»',async()=>{
  const v=await abre({},{estado:{modo:'',voz_pro:SIN_PRO}});
  const primera=v.ids.hablado.children[0];
  assert.doesNotMatch(primera.textContent,/ElevenLabs/);
  assert.equal(claves(primera).length,0);
});

test('Sin clave de voz profesional explica qué es, qué cuesta y qué sale del PC, y deja pegarla',async()=>{
  let llegada='';
  const v=await abre({voz_clave:c=>{llegada=c.clave;return {...ESTADO,voz_pro:CON_PRO,voces:VOCES_PRO}}},{estado:{voz_pro:SIN_PRO}});
  v.ids.voz.onclick();
  let caja=v.ids.hablado.children[0];
  assert.match(caja.textContent,/Voz profesional \(de pago, opcional\)/);
  assert.match(caja.textContent,/Lo que yo digo viaja a ElevenLabs; lo que dices tú, no/);
  assert.match(caja.textContent,/4 céntimos de dólar por cada mil letras/);
  const campo=claves(caja)[0];
  assert.equal(campo.type,'password');
  await boton(caja,'poner voz profesional').onclick();
  assert.equal(v.llamo('voz_clave').length,0,'mandó una clave vacía');
  campo.value='sk_la_clave_de_eleven_0123456789';
  await boton(caja,'poner voz profesional').onclick();
  assert.equal(llegada,'sk_la_clave_de_eleven_0123456789');
  assert.equal(campo.value,'','la clave se quedó escrita en la pantalla');
  // La caja se vuelve a pintar, ya con las voces: sin volver a pedirlas.
  caja=v.ids.hablado.children.find(k=>k.id==='modos');
  assert.equal(claves(caja).length,0);
  const lista=dentro(caja,'select').at(-1);
  assert.equal(lista.children.map(o=>o.textContent).join(' | '),'Valeria — mujer · en español | Mateo — hombre · en español');
  assert.equal(lista.value,'v-valeria');
  assert.equal(v.llamo('voz_voces').length,0);
  assert.match(v.lineas().at(-1)[1],/Voz profesional puesta: Valeria/);
  assert.ok(!JSON.stringify(v.lineas()).includes('sk_la_clave'),'la clave salió en la conversación');
  // Y se ve fuera de la caja: junto a la cara y en el pie.
  assert.equal(v.cara.filter(c=>c[0]==='lecturas').at(-1)[1].find(f=>f.t==='voz').v,'Valeria · ElevenLabs');
  assert.match(v.ids.pie.textContent,/lo que digo pasa por ElevenLabs/);
});

test('Una clave de voz que el servicio rechaza se dice y deja pegar otra',async()=>{
  const mal=Object.assign(Error('ElevenLabs no acepta esa clave.'),{codigo:'CLAVE_VOZ_MALA'});
  const v=await abre({voz_clave:()=>{throw mal}},{estado:{voz_pro:SIN_PRO}});
  v.ids.voz.onclick();
  const caja=v.ids.hablado.children[0];
  claves(caja)[0].value='sk_mala_mala_mala_mala_mala';
  await boton(caja,'poner voz profesional').onclick();
  assert.match(v.ids.aviso.textContent,/ElevenLabs no acepta esa clave.*\[CLAVE_VOZ_MALA\]/);
  assert.ok(v.ids.hablado.children.includes(caja));
  assert.equal(boton(caja,'poner voz profesional').disabled,false);
});

test('Una voz recién diseñada en ElevenLabs aparece sin cerrar LIV: se vuelve a pedir la lista',async()=>{
  const SUYA={id:'v-suya',nombre:'Liv',detalle:'diseñada por ti · mujer'};
  let hay=VOCES_PRO;
  const v=await abre({voz_voces:()=>({voces:hay})},{estado:{voz_pro:CON_PRO}});
  v.ids.voz.onclick();
  await new Promise(r=>setTimeout(r,10));
  const caja=v.ids.hablado.children[0], lista=dentro(caja,'select').at(-1);
  assert.equal(lista.children.length,VOCES_PRO.length);
  hay=[SUYA,...VOCES_PRO];                               // la diseña en la web de ElevenLabs
  await boton(caja,'buscar voces nuevas').onclick();
  assert.equal(v.llamo('voz_voces').length,2);
  assert.equal(lista.children[0].textContent,'Liv — diseñada por ti · mujer');
  assert.equal(lista.value,'v-valeria','buscar voces no cambia la que está puesta');
  assert.equal(boton(caja,'buscar voces nuevas').disabled,false);
});

test('Cómo habla la voz profesional: natural, tal cual, tranquila o suave, y se ve cuál está puesta',async()=>{
  const pedidos=[];
  const con=tono=>({...CON_PRO,tono,indica:true,tono_fuera:''});
  const v=await abre({
    voz_voces:()=>({voces:VOCES_PRO}),
    voz_tono:c=>{pedidos.push(c.tono);return {...ESTADO,voz_pro:con(c.tono)}},
  },{estado:{voz_pro:con(''),velocidad:1.15}});
  v.ids.voz.onclick();
  await new Promise(r=>setTimeout(r,10));
  const caja=v.ids.hablado.children[0];
  const grupo=caja.children.find(k=>k.className==='tonos'), nota=caja.children[caja.children.indexOf(grupo)+1];
  assert.deepEqual(grupo.children.map(b=>b.textContent),['natural','tal cual','tranquila','suave']);
  assert.match(boton(grupo,'natural').title,/Como una persona/);
  assert.deepEqual(grupo.children.map(b=>b.className),['','tonoactivo','','']);
  assert.equal(nota.hidden,true,'tal cual no hay nada que avisar');
  await boton(grupo,'tranquila').onclick();
  assert.deepEqual(pedidos,['tranquila']);
  assert.deepEqual(grupo.children.map(b=>b.className),['','','tonoactivo','']);
  // Con el ritmo algo deprisa no suena calmada: hay que bajarlo, y lo dice.
  assert.equal(nota.hidden,false);
  assert.match(nota.textContent,/baja también el ritmo a 1 o menos/);
  await boton(grupo,'suave').onclick();
  await boton(grupo,'natural').onclick();
  assert.deepEqual(grupo.children.map(b=>b.className),['tonoactivo','','','']);
  assert.match(nota.textContent,/^Para que suene como una persona, pon el ritmo en 1\.$/);
  await boton(grupo,'tal cual').onclick();
  assert.deepEqual(pedidos,['tranquila','suave','natural','']);
  assert.deepEqual(grupo.children.map(b=>b.className),['','tonoactivo','','']);
  assert.equal(nota.hidden,true);
});

test('Sin haber elegido cómo habla, está puesto «natural»; a su ritmo no hay nada que avisar',async()=>{
  const v=await abre({voz_voces:()=>({voces:VOCES_PRO})},{estado:{voz_pro:{...CON_PRO},velocidad:1}});
  v.ids.voz.onclick();
  await new Promise(r=>setTimeout(r,10));
  const caja=v.ids.hablado.children[0];
  const grupo=caja.children.find(k=>k.className==='tonos'), nota=caja.children[caja.children.indexOf(grupo)+1];
  assert.deepEqual(grupo.children.map(b=>b.className),['tonoactivo','','','']);
  assert.equal(nota.hidden,true);
});

test('Con «natural» y una voz que no interpreta las indicaciones, se dice lo que se pierde',async()=>{
  const dado={...CON_PRO,tono:'natural',indica:false,tono_fuera:''};
  const v=await abre({voz_voces:()=>({voces:VOCES_PRO})},{estado:{voz_pro:dado,velocidad:1}});
  v.ids.voz.onclick();
  await new Promise(r=>setTimeout(r,10));
  const caja=v.ids.hablado.children[0];
  const nota=caja.children[caja.children.indexOf(caja.children.find(k=>k.className==='tonos'))+1];
  assert.match(nota.textContent,/no interpreta las dudas ni las risas/);
  assert.doesNotMatch(nota.textContent,/ritmo/);
});

test('El tono de la voz dice cuándo no llega entero: el modelo no lo entiende o ElevenLabs lo rechaza',async()=>{
  let dado={...CON_PRO,tono:'tranquila',indica:false,tono_fuera:''};
  const v=await abre({voz_voces:()=>({voces:VOCES_PRO}),voz_tono:()=>({...ESTADO,voz_pro:dado})},{estado:{voz_pro:dado}});
  v.ids.voz.onclick();
  await new Promise(r=>setTimeout(r,10));
  const caja=v.ids.hablado.children[0];
  const grupo=caja.children.find(k=>k.className==='tonos'), nota=caja.children[caja.children.indexOf(grupo)+1];
  assert.match(nota.textContent,/no entiende la indicación de calma/);
  dado={...dado,indica:true,tono_fuera:'ElevenLabs ha rechazado la peticion (422).'};
  await boton(grupo,'tranquila').onclick();
  assert.match(nota.textContent,/no ha admitido ese ajuste/);
});

test('Si cambiar el tono falla, se dice y la marca no se mueve',async()=>{
  const mal=Object.assign(new Error('No conozco ese tono de voz.'),{codigo:'VOZ_TONO'});
  const v=await abre({voz_voces:()=>({voces:VOCES_PRO}),voz_tono:()=>{throw mal}},
    {estado:{voz_pro:{...CON_PRO,tono:'',indica:true,tono_fuera:''}}});
  v.ids.voz.onclick();
  await new Promise(r=>setTimeout(r,10));
  const grupo=v.ids.hablado.children[0].children.find(k=>k.className==='tonos');
  await boton(grupo,'suave').onclick();
  assert.deepEqual(grupo.children.map(b=>b.className),['','tonoactivo','','']);
  assert.match(v.ids.aviso.textContent,/No conozco ese tono/);
});

test('Con la voz puesta: se elige otra, se prueba y se quita',async()=>{
  const elegidas=[], probadas=[];
  const v=await abre({
    voz_voces:()=>({voces:VOCES_PRO}),
    voz_elige:c=>{elegidas.push(c.voz);return {...ESTADO,voz_pro:{...CON_PRO,voz:c.voz,nombre:'Mateo'}}},
    voz_prueba:c=>{probadas.push(c.voz);return new Blob(['ID3'],{type:'audio/mpeg'})},
    voz_quita:()=>({...ESTADO,voz_pro:SIN_PRO}),
  },{estado:{voz_pro:CON_PRO}});
  assert.equal(v.cara.filter(c=>c[0]==='lecturas').at(-1)[1].find(f=>f.t==='voz').v,'Valeria · ElevenLabs');
  v.ids.voz.onclick();
  await new Promise(r=>setTimeout(r,10));                 // las voces se piden al abrir la caja
  let caja=v.ids.hablado.children[0];
  const lista=dentro(caja,'select').at(-1);
  assert.equal(lista.children.length,2);
  lista.value='v-mateo';
  await lista.onchange();
  assert.deepEqual(elegidas,['v-mateo']);
  assert.equal(v.cara.filter(c=>c[0]==='lecturas').at(-1)[1].find(f=>f.t==='voz').v,'Mateo · ElevenLabs');
  await boton(caja,'probar').onclick();
  assert.deepEqual(probadas,['v-mateo']);
  assert.equal(v.caja.sonidos.length,1,'la muestra no sonó');
  assert.equal(v.ver().etapa,'reposo');
  await boton(caja,'quitar voz profesional').onclick();
  caja=v.ids.hablado.children.find(k=>k.id==='modos');
  assert.equal(dentro(caja,'select').length,1,'tras quitarla sigue la lista de voces profesionales');
  assert.equal(claves(caja).length,1,'tras quitarla no deja poner otra');
  assert.doesNotMatch(v.ids.pie.textContent,/ElevenLabs/);
});

test('Si la voz elegida no se puede cambiar, lo dice y deja la que estaba',async()=>{
  const mal=Object.assign(Error('Tu plan de ElevenLabs no permite esto.'),{codigo:'VOZ_PLAN'});
  const v=await abre({voz_voces:()=>({voces:VOCES_PRO}),voz_elige:()=>{throw mal}},{estado:{voz_pro:CON_PRO}});
  v.ids.voz.onclick();
  await new Promise(r=>setTimeout(r,10));
  const lista=dentro(v.ids.hablado.children[0],'select').at(-1);
  lista.value='v-mateo';
  await lista.onchange();
  assert.equal(lista.value,'v-valeria');
  assert.match(v.ids.aviso.textContent,/no permite esto/);
});

test('Con voz profesional cada frase suena con su audio, también en línea',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Son las cinco.'},{t:'voz',n:1},FIN],voz:()=>new Blob(['ID3'],{type:'audio/mpeg'})},
    {estado:{...LINEA,voz_pro:CON_PRO},prepara:dictable(async()=>'')});
  await v.escribe('qué hora es');
  assert.equal(v.caja.sonidos.length,1);
  assert.deepEqual(v.dichoSistema,[],'habló también con la voz del navegador');
});

test('Si la voz profesional falla lo dice con el motivo, una vez, y habla la otra',async()=>{
  const rota={...CON_PRO,porque:'Se han acabado los caracteres de tu plan de ElevenLabs. You have 0 credits remaining.'};
  const fin={...FIN,tiempos:{piensa:0.5,escribe:0.2,muda:true,total:0.9}};
  // Al abrir iba bien; falla al decir la primera frase, y el estado de después lo cuenta.
  let veces=0;
  const v=await abre({turno:()=>[{t:'texto',d:'Hola.'},{t:'muda',d:'Hola.'},fin],
    estado:()=>({...ESTADO,...LINEA,voz_pro:veces++<1?CON_PRO:rota})},{prepara:dictable(async()=>'')});
  assert.equal(v.ids.aviso.hidden,true);
  await v.escribe('hola');
  await new Promise(r=>setTimeout(r,10));
  assert.deepEqual(v.dichoSistema,['Hola.']);
  assert.match(v.ids.aviso.textContent,/La voz profesional ha fallado.*0 credits remaining/);
  assert.match(v.lineas().at(-1)[1],/voz profesional: falló/);
  v.ids.aviso.hidden=true;v.ids.aviso.textContent='';
  await v.escribe('otra');
  await new Promise(r=>setTimeout(r,10));
  assert.equal(v.ids.aviso.hidden,true,'repitió el mismo aviso en cada turno');
});

// ───── La voz gratis del navegador, a elegir ─────────────────────
const conLista=(usadas,voces=VOCES)=>c=>{
  c.speechSynthesis={getVoices:()=>voces,cancel(){},resume(){},
    speak:u=>{usadas.push([u.voice.name,u.text]);setTimeout(()=>{u.onstart();u.onend()},1)}};
};

test('El botón «voz» enseña las voces gratis del navegador, deja oírlas y guarda la elegida',async()=>{
  const usadas=[], guardadas=[];
  const v=await abre({voz_navegador:c=>{guardadas.push(c.nombre);return {...ESTADO,...LINEA,voz_navegador:c.nombre}},
                      turno:()=>[{t:'texto',d:'Hola.'},{t:'muda',d:'Hola.'},FIN]},
    {estado:LINEA,prepara:c=>{conLista(usadas)(c);dictable(async()=>'')(c)}});
  v.ids.voz.onclick();
  const caja=v.ids.hablado.children[0];
  assert.match(caja.textContent,/Voz del navegador \(gratis\)\. Edge trae 2 voces naturales en español: en línea, gratis y sin límite/);
  const lista=dentro(caja,'select')[0];
  // Solo las que hablan español, y las naturales primero.
  assert.equal(lista.children.map(o=>o.textContent).join(' | '),
    'Dalia (Natural) · es-MX · natural, en línea | Alvaro (Natural) · es-ES · natural, en línea | Helena · es-ES · de Windows');
  assert.equal(lista.value,'Microsoft Dalia Online (Natural) - Spanish (Mexico)');
  lista.value='Microsoft Alvaro Online (Natural) - Spanish (Spain)';
  await boton(caja,'oír').onclick();
  assert.equal(usadas.length,1);
  assert.equal(usadas[0][0],'Microsoft Alvaro Online (Natural) - Spanish (Spain)');
  assert.match(usadas[0][1],/Así sueno con esta voz/);
  assert.equal(v.ver().etapa,'reposo');
  assert.equal(guardadas.length,0,'oírla no es elegirla');
  await lista.onchange();
  assert.equal(guardadas.join(),'Microsoft Alvaro Online (Natural) - Spanish (Spain)');
  assert.equal(v.cara.filter(c=>c[0]==='lecturas').at(-1)[1].find(f=>f.t==='voz').v,'Alvaro (Natural) · es-ES · natural, en línea');
  // Y desde ahí habla con ella.
  boton(caja,'cerrar').onclick();
  usadas.length=0;
  await v.escribe('hola');
  assert.equal(usadas.map(u=>u[0]).join(),'Microsoft Alvaro Online (Natural) - Spanish (Spain)');
});

test('La voz elegida se recuerda al abrir; si este PC no la tiene, habla la que mejor encaja',async()=>{
  const fila=v=>v.cara.filter(c=>c[0]==='lecturas').at(-1)[1].find(f=>f.t==='voz').v;
  const suya=await abre({},{estado:{...LINEA,voz_navegador:'Microsoft Helena - Spanish (Spain)'},prepara:c=>{conLista([])(c);dictable(async()=>'')(c)}});
  assert.equal(fila(suya),'Helena · es-ES · de Windows');
  const otra=await abre({},{estado:{...LINEA,voz_navegador:'Microsoft Catalina Online (Natural) - Spanish (Chile)'},prepara:c=>{conLista([])(c);dictable(async()=>'')(c)}});
  assert.equal(fila(otra),'Dalia (Natural) · es-MX · natural, en línea');
});

test('Sin voces naturales en el navegador lo dice, y dónde están las gratis',async()=>{
  const v=await abre({},{estado:LINEA,prepara:c=>{conLista([],VOCES.slice(0,2))(c);dictable(async()=>'')(c)}});
  v.ids.voz.onclick();
  const caja=v.ids.hablado.children[0];
  assert.match(caja.textContent,/solo está la voz de Windows, la que suena a robot\. Las naturales gratis vienen con Microsoft Edge/);
  assert.equal(dentro(caja,'select')[0].children.length,1);
});

test('Una voz que no suena al oírla se dice, sin dejar la pantalla colgada',async()=>{
  const v=await abre({},{estado:LINEA,prepara:c=>{
    c.LIV_ARRANCA=20;dictable(async()=>'')(c);
    c.speechSynthesis={getVoices:()=>VOCES,cancel(){},resume(){},speak(){}};      // nunca da señal
  }});
  v.ids.voz.onclick();
  const caja=v.ids.hablado.children[0];
  await boton(caja,'oír').onclick();
  assert.match(v.ids.aviso.textContent,/Esa voz no ha sonado en este PC/);
  assert.equal(boton(caja,'oír').disabled,false);
  assert.equal(v.ver().etapa,'reposo');
});

test('Si el navegador rechaza la voz al ir a hablar, se dice en vez de quedarse colgada',async()=>{
  const v=await abre({},{estado:LINEA,prepara:c=>{
    dictable(async()=>'')(c);
    c.speechSynthesis={getVoices:()=>VOCES,cancel(){},resume(){},speak(){throw new TypeError('no es una voz')}};
  }});
  v.ids.voz.onclick();
  const caja=v.ids.hablado.children[0];
  await boton(caja,'oír').onclick();
  assert.match(v.ids.aviso.textContent,/Esa voz no ha sonado en este PC/);
  assert.equal(boton(caja,'oír').disabled,false,'el botón se quedó apagado');
});

// ───── Mi voz de este PC, escuchando en línea ─────────────────────
const PLAN_SI={plan:{voz_natural:true,donde:'cuda',frase:'',porque:'la NVIDIA GeForce RTX 3060 tiene 12 GB'},falta:[],texto:'RTX 3060'};
const PLAN_NO={plan:{voz_natural:false,donde:'cpu',frase:'',porque:'no tiene tarjeta NVIDIA'},falta:[],texto:'sin tarjeta'};
const VOZ_NO={instalada:false,viva:false,donde:'',porque:''};
const VOZ_VIVA={instalada:true,viva:true,donde:'cuda',porque:''};
const VOZ_CARGA={instalada:true,viva:false,donde:'',porque:''};
const filaVoz=v=>v.cara.filter(c=>c[0]==='lecturas').at(-1)[1].find(f=>f.t==='voz').v;
const seccionMia=caja=>caja.children.find(k=>k.tag==='p'&&/Mi voz, generada en este PC/.test(k.textContent));

test('En línea, la voz de este PC se ofrece si está instalada, y se pone con un botón',async()=>{
  const pedidos=[];
  let puesta=false;
  const estadoDe=()=>({...ESTADO,...LINEA,equipo:PLAN_SI,voz:VOZ_VIVA,voz_pc:puesta});
  const v=await abre({estado:estadoDe,voz_pc:c=>{pedidos.push(c.usar);puesta=c.usar;return estadoDe()}},
    {prepara:c=>{conLista([])(c);dictable(async()=>'')(c)}});
  assert.equal(filaVoz(v),'Dalia (Natural) · es-MX · natural, en línea');
  v.ids.voz.onclick();
  let caja=v.ids.hablado.children[0];
  assert.match(seccionMia(caja).textContent,/La voz con carácter que elegiste.*no cuesta nada y lo que digo no sale de aquí.*te sigo escuchando en línea/);
  await boton(caja,'usar mi voz del PC').onclick();
  assert.deepEqual(pedidos,[true]);
  assert.equal(filaVoz(v),'natural, la mía · gráfica');
  assert.match(v.ids.pie.textContent,/tu voz pasa por el servicio de voz del navegador · lo que digo se genera en este PC/);
  assert.match(v.lineas().at(-1)[1],/Voy a hablar con mi voz de este PC/);
  // La caja se repinta con el botón de quitarla.
  caja=v.ids.hablado.children.find(k=>k.id==='modos');
  await boton(caja,'dejar de usar mi voz del PC ✓').onclick();
  assert.deepEqual(pedidos,[true,false]);
  assert.equal(filaVoz(v),'Dalia (Natural) · es-MX · natural, en línea');
  assert.doesNotMatch(v.ids.pie.textContent,/se genera en este PC/);
});

test('Con mi voz del PC puesta, cada frase suena con su audio y no con la del navegador',async()=>{
  const usadas=[];
  const v=await abre({turno:()=>[{t:'texto',d:'Son las cinco.'},{t:'voz',n:1},FIN],voz:()=>new Blob(['RIFF'],{type:'audio/wav'})},
    {estado:{...LINEA,equipo:PLAN_SI,voz:VOZ_VIVA,voz_pc:true},prepara:c=>{conLista(usadas)(c);dictable(async()=>'')(c)}});
  await v.escribe('qué hora es');
  assert.equal(v.caja.sonidos.length,1);
  assert.deepEqual(usadas,[]);
});

test('Mientras mi voz del PC carga lo dice, habla la del navegador, y no lo llama fallo',async()=>{
  const usadas=[];
  const fin={...FIN,tiempos:{piensa:0.5,escribe:0.2,muda:true,total:0.9}};
  const cargando={...ESTADO,...LINEA,equipo:PLAN_SI,voz:VOZ_CARGA,voz_pc:true};
  let lista=false;
  const v=await abre({estado:()=>lista?{...cargando,voz:VOZ_VIVA}:cargando,turno:()=>[{t:'texto',d:'Hola.'},{t:'muda',d:'Hola.'},fin]},
    {prepara:c=>{conLista(usadas)(c);dictable(async()=>'')(c)}});
  assert.equal(v.ids.aviso.textContent,'Cargando mi voz en la gráfica… Mientras tanto hablo con la del navegador.');
  assert.equal(filaVoz(v),'natural, la mía · cargando');
  await v.escribe('hola');
  await new Promise(r=>setTimeout(r,10));
  assert.equal(usadas.map(u=>u[1]).join(),'Hola.');
  assert.match(v.lineas().at(-1)[1],/mi voz del PC: aún cargando/);
  assert.doesNotMatch(v.lineas().at(-1)[1],/falló/);
  // Cuando acaba de cargar, el aviso se quita y la fila lo dice.
  lista=true;
  await vm.runInContext('esperaVoz(5,20)',v.caja);
  assert.equal(v.ids.aviso.hidden,true);
  assert.equal(filaVoz(v),'natural, la mía · gráfica');
});

test('Tras un rato callada mi voz descansa: se dice, y no se anuncia como si cargara',async()=>{
  const reposo={...VOZ_CARGA,reposo:true};
  const v=await abre({},{estado:{...LINEA,equipo:PLAN_SI,voz:reposo,voz_pc:true},prepara:c=>{conLista([])(c);dictable(async()=>'')(c)}});
  assert.equal(filaVoz(v),'natural, la mía · en reposo');
  assert.equal(v.ids.aviso.hidden,true,'anunció una carga que no hay');
});

test('Si mi voz del PC falla, se dice con su motivo y habla la del navegador',async()=>{
  const rota={...VOZ_CARGA,porque:'La grafica solo tiene 812 MB libres de 8192 y la voz necesita unos 3700.'};
  const fin={...FIN,tiempos:{piensa:0.5,escribe:0.2,muda:true,total:0.9}};
  const usadas=[];
  const v=await abre({turno:()=>[{t:'texto',d:'Hola.'},{t:'muda',d:'Hola.'},fin]},
    {estado:{...LINEA,equipo:PLAN_SI,voz:rota,voz_pc:true},prepara:c=>{conLista(usadas)(c);dictable(async()=>'')(c)}});
  assert.match(v.ids.aviso.textContent,/Mi voz de este PC ha fallado y he hablado con la del navegador\. Motivo: La grafica solo tiene 812 MB libres/);
  assert.equal(filaVoz(v),'Dalia (Natural) · es-MX · natural, en línea');
  await v.escribe('hola');
  await new Promise(r=>setTimeout(r,10));
  assert.equal(usadas.length,1);
  assert.match(v.lineas().at(-1)[1],/voz natural: falló/);
});

test('Una gráfica casi llena con mi voz dentro se avisa, con los números',async()=>{
  const justa={...VOZ_VIVA,justa:true,sitio:[120,8192]};
  const v=await abre({},{estado:{...LINEA,equipo:PLAN_SI,voz:justa,voz_pc:true},prepara:c=>{conLista([])(c);dictable(async()=>'')(c)}});
  assert.match(v.ids.aviso.textContent,/La gráfica se ha quedado casi llena con mi voz cargada \(120 MB libres de 8192\): irá a tirones/);
});

test('Sin instalar, mi voz del PC se ofrece con su tamaño, y el botón la pide y la instala',async()=>{
  const pedidos=[], instaladas=[];
  const base={...ESTADO,...LINEA,equipo:PLAN_SI,voz:VOZ_NO,voz_pc:false};
  const v=await abre({estado:()=>base,voz_pc:c=>{pedidos.push(c.usar);return {...base,voz_pc:true}},
    instala:c=>{instaladas.push(c.voz);return {...base,voz_pc:true}}},
    {prepara:c=>{conLista([])(c);dictable(async()=>'')(c)}});
  v.ids.voz.onclick();
  const caja=v.ids.hablado.children[0];
  assert.match(seccionMia(caja).textContent,/Hay que instalarla: son unos 9 GB/);
  await boton(caja,'instalar mi voz del PC').onclick();
  await new Promise(r=>setTimeout(r,10));
  assert.deepEqual(pedidos,[true]);
  assert.deepEqual(instaladas,[true]);
  assert.ok(!v.ids.hablado.children.includes(caja),'la caja se quedó tapando la instalación');
});

test('En un PC que no puede con mi voz se dice por qué, sin botón que no va a funcionar',async()=>{
  const v=await abre({},{estado:{...LINEA,equipo:PLAN_NO,voz:VOZ_NO,voz_pc:false},prepara:c=>{conLista([])(c);dictable(async()=>'')(c)}});
  v.ids.voz.onclick();
  const caja=v.ids.hablado.children[0];
  assert.match(seccionMia(caja).textContent,/Este PC no puede con ella: no tiene tarjeta NVIDIA\. Pide una tarjeta NVIDIA con 8 GB o más/);
  assert.equal(boton(caja,'usar mi voz del PC'),undefined);
  assert.equal(boton(caja,'instalar mi voz del PC'),undefined);
});

test('En el modo «en este PC» no se ofrece aparte: ya habla con ella',async()=>{
  const v=await abre({},{estado:{equipo:PLAN_SI,voz:VOZ_VIVA}});
  v.ids.voz.onclick();
  assert.equal(seccionMia(v.ids.hablado.children[0]),undefined);
});

// ───── El ritmo al hablar ─────────────────────
// Las voces sintéticas, tal cual salen, hablan despacio: suena a lectura, no a conversación.
const conRitmo=dichas=>c=>{
  c.speechSynthesis={getVoices:()=>VOCES,cancel(){},resume(){},
    speak:u=>{dichas.push([u.text,u.rate]);setTimeout(()=>{u.onstart();u.onend()},1)}};
};
const barraDe=caja=>caja.children.find(k=>k.tag==='input'&&k.type==='range');
const seccionRitmo=caja=>caja.children.find(k=>k.tag==='p'&&/Ritmo al hablar/.test(k.textContent));

test('La voz del navegador habla de partida algo más deprisa que tal cual, y al ritmo guardado si lo hay',async()=>{
  const dichas=[];
  const turno=()=>[{t:'texto',d:'Hola.'},{t:'muda',d:'Hola.'},FIN];
  const v=await abre({turno},{estado:LINEA,prepara:c=>{conRitmo(dichas)(c);dictable(async()=>'')(c)}});
  await v.escribe('hola');
  assert.deepEqual(dichas,[['Hola.',1.15]]);
  const dichas2=[];
  const w=await abre({turno},{estado:{...LINEA,velocidad:1.4},prepara:c=>{conRitmo(dichas2)(c);dictable(async()=>'')(c)}});
  await w.escribe('hola');
  assert.deepEqual(dichas2,[['Hola.',1.4]]);
});

test('La voz del navegador dice «Liv»: en mayúsculas lo deletrearía o lo leería como el número romano',async()=>{
  const dichas=[];
  const turno=()=>[{t:'texto',d:'Soy LIV, a tu lado.'},{t:'muda',d:'Soy LIV, a tu lado.'},FIN];
  const v=await abre({turno},{estado:LINEA,prepara:c=>{conRitmo(dichas)(c);dictable(async()=>'')(c)}});
  await v.escribe('quién eres');
  assert.deepEqual(dichas.map(d=>d[0]),['Soy Liv, a tu lado.']);
});

test('El audio de la voz del PC y de la profesional suena al mismo ritmo, sin subir el tono',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Son las cinco.'},{t:'voz',n:1},FIN],voz:()=>new Blob(['ID3'],{type:'audio/mpeg'})},
    {estado:{...LINEA,voz_pro:CON_PRO,velocidad:1.3},prepara:dictable(async()=>'')});
  await v.escribe('qué hora es');
  const sonido=v.caja.sonidos[0];
  assert.equal(sonido.playbackRate,1.3);
  assert.equal(sonido.defaultPlaybackRate,1.3,'el navegador vuelve al ritmo por defecto al cargar el audio');
  assert.equal(sonido.preservesPitch,true);
});

test('Un ritmo guardado que no tiene sentido no rompe la voz: se usa el de partida',async()=>{
  const dichas=[];
  const v=await abre({turno:()=>[{t:'texto',d:'Hola.'},{t:'muda',d:'Hola.'},FIN]},
    {estado:{...LINEA,velocidad:'mucho'},prepara:c=>{conRitmo(dichas)(c);dictable(async()=>'')(c)}});
  await v.escribe('hola');
  assert.deepEqual(dichas,[['Hola.',1.15]]);
});

test('El botón «voz» deja regular el ritmo con una barra, lo guarda y se nota en la frase siguiente',async()=>{
  const dichas=[], pedidas=[];
  let puesta=1.15;
  const estadoDe=()=>({...ESTADO,...LINEA,velocidad:puesta});
  const v=await abre({estado:estadoDe,velocidad:c=>{pedidas.push(c.valor);puesta=c.valor;return estadoDe()},
      turno:()=>[{t:'texto',d:'Hola.'},{t:'muda',d:'Hola.'},FIN]},
    {prepara:c=>{conRitmo(dichas)(c);dictable(async()=>'')(c)}});
  v.ids.voz.onclick();
  const caja=v.ids.hablado.children[0];
  assert.match(seccionRitmo(caja).textContent,/Ritmo al hablar\. Mueve la barra a la derecha para que hable más deprisa\. Vale para cualquier voz\. Ahora: ×1,15 · de conversación/);
  const barra=barraDe(caja);
  assert.deepEqual([barra.min,barra.max,barra.step,barra.value],['0.8','1.6','0.05','1.15']);
  // Mientras se mueve dice cuánto, sin guardar todavía.
  barra.value='1.35';
  barra.oninput();
  assert.match(seccionRitmo(caja).textContent,/Ahora: ×1,35 · rápida/);
  assert.deepEqual(pedidas,[]);
  await barra.onchange();
  assert.deepEqual(pedidas,[1.35]);
  boton(caja,'cerrar').onclick();
  await v.escribe('hola');
  assert.deepEqual(dichas,[['Hola.',1.35]]);
});

test('«Oír a este ritmo» dice una muestra con la voz puesta, a ese ritmo',async()=>{
  const dichas=[];
  const v=await abre({},{estado:{...LINEA,velocidad:1.25},prepara:c=>{conRitmo(dichas)(c);dictable(async()=>'')(c)}});
  v.ids.voz.onclick();
  const caja=v.ids.hablado.children[0];
  await boton(caja,'oír a este ritmo').onclick();
  assert.equal(dichas.length,1);
  assert.match(dichas[0][0],/Así hablo a este ritmo/);
  assert.equal(dichas[0][1],1.25);
  assert.equal(boton(caja,'oír a este ritmo').disabled,false);
  assert.equal(v.ver().etapa,'reposo');
  // Con la voz profesional, la muestra la dice ella.
  const pedidos=[];
  const w=await abre({di:c=>{pedidos.push(c.texto);return new Blob(['ID3'],{type:'audio/mpeg'})}},
    {estado:{...LINEA,voz_pro:CON_PRO,velocidad:1.25},prepara:c=>{conRitmo(dichas)(c);dictable(async()=>'')(c)}});
  w.ids.voz.onclick();
  await boton(w.ids.hablado.children[0],'oír a este ritmo').onclick();
  assert.equal(pedidos.length,1);
  assert.equal(w.caja.sonidos.length,1);
  assert.equal(w.caja.sonidos[0].playbackRate,1.25);
  assert.equal(dichas.length,1,'habló también la del navegador');
});

test('Si el ritmo no se puede guardar, se dice y la barra vuelve a donde estaba',async()=>{
  const mal=Object.assign(Error('Esa velocidad no es un número.'),{codigo:'VELOCIDAD_RARA'});
  const v=await abre({velocidad:()=>{throw mal}},{estado:{...LINEA,velocidad:1.15},prepara:c=>{conRitmo([])(c);dictable(async()=>'')(c)}});
  v.ids.voz.onclick();
  const caja=v.ids.hablado.children[0];
  const barra=barraDe(caja);
  barra.value='1.5';
  await barra.onchange();
  assert.equal(barra.value,'1.15');
  assert.match(v.ids.aviso.textContent,/no es un número/);
  assert.match(seccionRitmo(caja).textContent,/×1,15/);
});

// ───── La conversación fluida (ElevenLabs Agents) ─────────────────────
// La librería de ElevenLabs, de mentira: guarda con qué se abrió la conversación
// y deja a la prueba hacer de agente (hablar, pedir una herramienta, colgar).
const FLUIDA={modo:'fluida',fluida:{clave:true,lista:true,cerebro:'claude-haiku-5-5',claude:true,
    cerebros:[{id:'claude-haiku-5-5',nombre:'rápida · Haiku'},{id:'claude-sonnet-5-5',nombre:'equilibrada · Sonnet'}]},
  voz_pro:{clave:true,activa:true,voz:'v1',nombre:'Valeria',modelo:'eleven_v4_turbo',porque:''}};
const PASE={pase:'pase-de-un-uso',manos:['abrir','ejecutar'],fuera:[],nota:'[martes 24 de diciembre de 2026, 09:00] Empieza la conversación.'};
function agentes(falla=null){
  const a={abiertas:[],opciones:null,sesion:null,sale:0,entra:.1};
  a.lib={Conversation:{startSession:async o=>{
    if(falla)throw falla;
    a.opciones=o;
    a.sesion={notas:[],dichos:[],cerrada:0,volumenes:[],setVolume:({volume})=>a.sesion.volumenes.push(volume),
      sendContextualUpdate:t=>a.sesion.notas.push(t),sendUserMessage:t=>a.sesion.dichos.push(t),
      endSession:async()=>{a.sesion.cerrada++},getOutputVolume:()=>a.sale,getInputVolume:()=>a.entra};
    a.abiertas.push(a.sesion);
    return a.sesion;
  }}};
  return a;
}
const fluida=async(rutas={},a=agentes(),estado={})=>{
  const v=await abre({fluida_pase:()=>PASE,...rutas},{estado:{...FLUIDA,...estado},prepara:c=>{c.ElevenLabsAgents=a.lib}});
  return {v,a};
};
const espera=(ms=15)=>new Promise(r=>setTimeout(r,ms));

test('Fluida: el micrófono pide un pase y abre la conversación con la librería oficial, sin clave y sin código de fuera',async()=>{
  const {v,a}=await fluida();
  v.ids.mic.onclick();
  await espera();
  assert.equal(v.llamo('fluida_pase').length,1);
  assert.equal(a.opciones.conversationToken,'pase-de-un-uso');
  assert.equal(a.opciones.connectionType,'webrtc');
  assert.equal(a.opciones.agentId,undefined,'un agente privado se abre con pase, no con su identificador');
  // El audio de la librería se sirve desde LIV: la ventana no ejecuta código traído de fuera.
  assert.deepEqual({...a.opciones.workletPaths},{rawAudioProcessor:'/elevenlabs-entra.js',audioConcatProcessor:'/elevenlabs-sale.js'});
  assert.deepEqual(Object.keys(a.opciones.clientTools),['abrir','ejecutar']);
  assert.ok(!JSON.stringify(Object.keys(a.opciones)).includes('apiKey'));
  assert.deepEqual(a.sesion.notas,[PASE.nota],'no le llegó la fecha y la hora');
  assert.equal(v.ver().viva,true);
  assert.equal(v.ids.estado.textContent,'escuchando');
  assert.equal(v.llamo('turno').length,0,'la conversación fluida no pasa por el turno de siempre');
});

test('Fluida: la cara sigue a la conversación y lo que se dice queda escrito',async()=>{
  const {v,a}=await fluida();
  v.ids.mic.onclick();
  await espera();
  a.opciones.onMessage({message:'¿Qué hora es?',role:'user',source:'user'});
  a.opciones.onModeChange({mode:'speaking'});
  assert.equal(v.ids.estado.textContent,'respondiendo · Esc la calla');
  a.opciones.onMessage({message:'Son las nueve y cuarto de la mañana.',role:'agent',source:'ai'});
  a.opciones.onModeChange({mode:'listening'});
  assert.equal(v.ids.estado.textContent,'escuchando');
  assert.deepEqual(v.lineas(),[['pides','¿Qué hora es?'],['dice','Son las nueve y cuarto de la mañana.']]);
  // Y queda en el diario de lo hablado, cada respuesta con lo que se le preguntó.
  a.opciones.onMessage({message:'¿Algo más?',role:'agent',source:'ai'});
  assert.deepEqual(v.llamo('fluida_dicho').map(c=>c[1]),
    [{pides:'¿Qué hora es?',dice:'Son las nueve y cuarto de la mañana.'},{pides:'',dice:'¿Algo más?'}]);
  // La boca se mueve con el sonido de verdad de la conversación: el tuyo cuando ella calla, el suyo cuando suena.
  const [late]=v.relojes.find(([,ms])=>ms===50);
  v.cara.length=0;
  late();
  assert.deepEqual(v.cara,[['voz',.1*2.6]]);
  // Si suena, es que habla, diga lo que diga la librería: la cara pasa a hablar, que es cuando mueve la boca.
  a.sale=.3;
  v.cara.length=0;
  late();
  assert.deepEqual(v.cara.filter(c=>c[0]!=='lecturas'),[['estado','habla'],['voz',.3*2.6]]);
  assert.equal(v.ids.estado.textContent,'respondiendo · Esc la calla');
});

test('Fluida: con su sonido medido, la cara habla mientras suena y te atiende cuando calla, sin parpadear en las pausas',async()=>{
  const {v,a,pasa}=await hablando();
  const fases=()=>v.cara.filter(c=>c[0]==='estado').map(c=>c[1]);
  a.sale=.3;pasa(2);
  assert.equal(fases().at(-1),'habla','suena antes de que la librería diga nada');
  v.cara.length=0;
  a.opciones.onModeChange({mode:'speaking'});
  a.opciones.onModeChange({mode:'listening'});          // la librería cambia de idea en cada pausa…
  a.sale=0;pasa(6);                                     // …y una pausa de 300 ms entre frases
  a.sale=.25;pasa(4);
  assert.deepEqual(fases(),[],'ni la librería ni una pausa corta la sacan de hablar');
  assert.deepEqual(v.cara.filter(c=>c[0]==='voz').at(-1),['voz',.25*2.6],'la boca, con su sonido');
  a.sale=0;a.entra=.2;pasa(9);                          // calla 450 ms: puede ser una pausa entre frases
  assert.deepEqual(fases(),[]);
  pasa(6);                                              // 750 ms: ha callado de verdad
  assert.equal(fases().at(-1),'oye');
  assert.equal(v.ids.estado.textContent,'escuchando');
  assert.deepEqual(v.cara.at(-1),['voz',.2*2.6],'y lo que se ve ya es tu voz');
});

test('Fluida: a la boca le llega su voz mientras suena, y nada mientras la medida solo se apaga',async()=>{
  // La voz de muestra de LIV tal como la da la librería de ElevenLabs, leída cada 50 ms y cada 100 ms
  // (un equipo que va justo), y la misma voz medida sin suavizar, que dice cuándo suena de verdad.
  const medidas=JSON.parse(fs.readFileSync(path.join(__dirname,'datos/voz-medidas.json'),'utf8'));
  const fina=medidas.archivo.serie;
  const suena=t=>{const i=Math.floor(t/.033);return Math.max(fina[i-2]||0,fina[i-1]||0,fina[i]||0,fina[i+1]||0)>.06};
  const final=Math.max(...fina.map((x,i)=>x>.06?(i+1)*.033:0));          // cuándo acaba de hablar
  const abre=x=>x.nivel>.14;                            // lo que le hace falta a la cara para abrir la boca
  const parte=(l,cumple)=>l.filter(cumple).length/l.length;
  const enSilencio=l=>l.filter(x=>!suena(x.t)&&!suena(x.t-.1)&&!suena(x.t-.2));
  for(const cual of ['fluida','fluida_lenta']){
    const {serie,cada}=medidas[cual], caso=`leída cada ${cada*1000} ms`;
    const {v,a,reloj,pasa}=await hablando();
    a.entra=0;
    const llega=[], fases=[];
    for(const [i,sale] of serie.entries()){
      a.sale=sale;
      v.cara.length=0;
      reloj.t+=cada*1000-50;
      pasa(1);
      const t=+((i+1)*cada).toFixed(2);
      llega.push({t,nivel:v.cara.filter(c=>c[0]==='voz').at(-1)[1]});
      for(const c of v.cara)if(c[0]==='estado')fases.push([t,c[1]]);
    }
    // La medida de la librería, sola, no sirve para esto: tras acabar la voz sigue un buen rato por encima de cero.
    const cruda=serie.map((x,i)=>({t:(i+1)*cada,nivel:x*2.6}));
    assert.ok(parte(enSilencio(cruda),abre)>.3,`${caso}: tal cual, la boca seguiría moviéndose en los silencios`);
    assert.ok(cruda.filter(x=>x.t>final+.2&&abre(x)).length*cada>=.35,`${caso}: y casi medio segundo tras acabar`);
    assert.ok(parte(enSilencio(llega),abre)<.04,`${caso}: en los silencios no le llega nada: `+parte(enSilencio(llega),abre).toFixed(2));
    const sonando=llega.filter(x=>suena(x.t));
    assert.ok(parte(sonando,abre)>.6,`${caso}: mientras suena, le llega casi siempre: `+parte(sonando,abre).toFixed(2));
    let larga=0, racha=0;
    for(const x of sonando){racha=abre(x)?0:racha+1;larga=Math.max(larga,racha)}
    assert.ok(larga*cada<.31,`${caso}: y nunca más de 300 ms seguidos sin nada mientras suena: `+Math.round(larga*cada*1000)+' ms');
    assert.ok(llega.filter(x=>x.t>final+.2).every(x=>!abre(x)),`${caso}: acaba de hablar y cierra la boca`);
    // La cara habla de principio a fin, sin dejarlo en las pausas entre frases, y lo deja antes de un
    // segundo tras la última sílaba (con la medida sola seguiría «hablando» casi segundo y medio).
    assert.deepEqual(fases.map(f=>f[1]),['habla','oye'],`${caso}: empieza a hablar una vez y lo deja una vez: `+JSON.stringify(fases));
    assert.ok(fases[0][0]<.35,`${caso}: habla en cuanto suena`);
    assert.ok(fases[1][0]>final+.4&&fases[1][0]<final+1,`${caso}: y lo deja al poco de callar: `+(fases[1][0]-final).toFixed(2)+' s después');
  }
});

test('Fluida: queda apuntado a cuánto baja la medida de su sonido cuando calla',async()=>{
  // La boca y lo de cortarla cuentan con que en silencio esa medida sea cero. Si en algún equipo no lo es, que se vea.
  const {a,pasa,apuntado}=await hablando();
  pasa(4);                                   // antes de que suene nada no cuenta: aún no se sabe si se puede medir
  a.sale=.4;pasa(4);
  a.sale=.21;pasa(20);                       // calla, pero la medida no baja de ahí
  const dicho=await apuntado();
  assert.deepEqual({mide:dicho.mide,suelo:dicho.suelo},{mide:true,suelo:.21});
});

test('Fluida: si su sonido no se deja medir, la boca va a compás con lo que dice la librería',async()=>{
  const {v,a,pasa,apuntado}=await hablando();
  const fases=()=>v.cara.filter(c=>c[0]==='estado').map(c=>c[1]);
  a.sale=0;a.entra=0;                                   // la librería da siempre cero, y con cascos el micrófono no la oye
  a.opciones.onModeChange({mode:'speaking'});
  assert.equal(v.ids.estado.textContent,'respondiendo · Esc la calla');
  v.cara.length=0;
  pasa(20);
  const niveles=v.cara.filter(c=>c[0]==='voz').map(c=>c[1]);
  assert.equal(niveles.length,20);
  assert.ok(niveles.every(n=>n>=.2&&n<=1),'un nivel que abre la boca, no el cero del micrófono: '+niveles.slice(0,4));
  assert.ok(new Set(niveles).size>10,'y que cambia');
  assert.deepEqual(fases(),[],'sigue hablando todo el rato');
  // La librería dice que calla: la cara lo deja en el acto y no vuelve a «hablar» por su cuenta.
  a.opciones.onModeChange({mode:'listening'});
  pasa(6);
  assert.deepEqual(fases(),['oye']);
  assert.equal(v.ids.estado.textContent,'escuchando');
  a.opciones.onModeChange({mode:'speaking'});
  pasa(2);
  assert.equal(fases().at(-1),'habla');
  // Bajarle la voz al oírte encima sigue funcionando sin esa medida.
  a.entra=.4;pasa(3);
  assert.deepEqual(a.sesion.volumenes,[.15]);
  a.opciones.onInterruption({event_id:3});
  a.entra=.1;
  v.cara.length=0;
  a.opciones.onModeChange({mode:'listening'});
  assert.equal(v.ids.estado.textContent,'escuchando','sin medida, manda la librería y al momento');
  pasa(9);
  assert.deepEqual(fases(),['oye'],'y no vuelve a «hablar» por su cuenta');
  assert.equal(v.ids.estado.textContent,'escuchando');
  assert.deepEqual(v.cara.at(-1),['voz',.1*2.6]);
  const dicho=await apuntado();
  assert.deepEqual({mide:dicho.mide,suelo:dicho.suelo},{mide:false,suelo:0},'y queda apuntado que no se pudo medir');
});

test('Fluida: lo que escribe para su voz (una risa, un tono) se oye y no se lee ni se apunta',async()=>{
  const {v,a}=await fluida();
  v.ids.mic.onclick();
  await espera();
  a.opciones.onMessage({message:'¿llego a las dos cosas?',role:'user',source:'user'});
  a.opciones.onMessage({message:'Mm… a ver. [chuckles] Da tiempo de sobra, [warmly] de verdad.',role:'agent',source:'ai'});
  a.opciones.onMessage({message:'[chuckles]',role:'agent',source:'ai'});               // solo una risa: nada que escribir
  a.opciones.onMessage({message:'Mira la nota [1] o pulsa [aquí](https://ejemplo.es).',role:'agent',source:'ai'});
  a.opciones.onMessage({message:'apunta [esto] tal cual',role:'user',source:'user'});   // lo tuyo no se toca
  assert.deepEqual(v.lineas(),[['pides','¿llego a las dos cosas?'],['dice','Mm… a ver. Da tiempo de sobra, de verdad.'],
    ['dice','Mira la nota [1] o pulsa [aquí](https://ejemplo.es).'],['pides','apunta [esto] tal cual']]);
  assert.deepEqual(v.llamo('fluida_dicho').map(c=>c[1]),
    [{pides:'¿llego a las dos cosas?',dice:'Mm… a ver. Da tiempo de sobra, de verdad.'},
     {pides:'',dice:'Mira la nota [1] o pulsa [aquí](https://ejemplo.es).'}]);
  // Y si la cortas, lo que queda escrito tampoco las lleva.
  a.opciones.onMessage({message:'[thoughtful] Pues depende de cuánto tardes en la obra.',role:'agent',source:'ai'});
  a.opciones.onAgentResponseCorrection({corrected_agent_response:'[thoughtful] Pues depende de...'});
  assert.deepEqual(v.lineas().at(-1),['dice','Pues depende de…']);
});

test('Fluida: si la cortas a media frase, queda escrito solo lo que llegó a decir',async()=>{
  const {v,a}=await fluida();
  v.ids.mic.onclick();
  await espera();
  a.opciones.onMessage({message:'Te cuento: primero abro el programa y luego busco el archivo.',role:'agent'});
  a.opciones.onAgentResponseCorrection({original_agent_response:'Te cuento: primero abro el programa y luego busco el archivo.',
    corrected_agent_response:'Te cuento: primero abro...'});     // ElevenLabs ya lo manda con sus puntos
  a.opciones.onMessage({message:'para, mejor otra cosa',role:'user'});
  assert.deepEqual(v.lineas(),[['dice','Te cuento: primero abro…'],['pides','para, mejor otra cosa']]);
});

test('Fluida: lo que el agente pide hacer se hace en el PC y se le cuenta el resultado',async()=>{
  const pedidas=[];
  const {v,a}=await fluida({fluida_mano:c=>{pedidas.push(c);
    return c.args.que==='Revit'?{ok:true,ve:'abrir · Revit',dice:'Abierto.',sale:false}:{ok:false,ve:'abrir · Nada',dice:'No lo encuentro.'}}});
  v.ids.mic.onclick();
  await espera();
  assert.equal(await a.opciones.clientTools.abrir({que:'Revit'}),'Abierto.');
  assert.equal(await a.opciones.clientTools.abrir({que:'Nada'}),'Ha fallado: No lo encuentro.');
  assert.deepEqual(pedidas,[{nombre:'abrir',args:{que:'Revit'}},{nombre:'abrir',args:{que:'Nada'}}]);
  assert.deepEqual(v.lineas(),[['hace','abrir · Revit'],['hace falla','abrir · Nada · No lo encuentro.']]);
});

test('Fluida: lo que le pides a su cuerpo lo hace su figura, y si no está, quien habla se entera de que no se ha visto',async()=>{
  const hecho={ok:true,ve:MUEVE.ve,dice:'Tu figura lo está haciendo.',sale:false,gesto:'gira',encuadre:'entero'};
  const {v,a}=await fluida({fluida_pase:()=>({...PASE,manos:['moverse']}),fluida_mano:()=>({...hecho})});
  let hay=true;
  const pedido=conFigura(v,()=>hay);
  v.ids.mic.onclick();
  await espera();
  assert.equal(await a.opciones.clientTools.moverse({gesto:'gira',encuadre:'entero'}),'Tu figura lo está haciendo.');
  a.opciones.onMessage({message:'Mira.',role:'agent'});
  assert.deepEqual(pedido,['encuadre entero','gesto gira','dice Mira.']);
  assert.deepEqual(v.lineas()[0],['hace',MUEVE.ve]);
  hay=false;
  assert.match(await a.opciones.clientTools.moverse({gesto:'gira',encuadre:'entero'}),/^Ha fallado: ahora mismo solo se ve mi retrato/);
  assert.equal(v.lineas().at(-1)[0],'hace falla');
});

test('Fluida: si la puerta falla, el agente se entera en vez de quedarse esperando',async()=>{
  const {v,a}=await fluida({fluida_mano:()=>{throw Object.assign(Error('LIV ha fallado por dentro.'),{codigo:'INTERNO'})}});
  v.ids.mic.onclick();
  await espera();
  assert.match(await a.opciones.clientTools.abrir({que:'x'}),/^Ha fallado: LIV ha fallado por dentro/);
});

test('Fluida: lo que no se deshace espera tu clic con la orden a la vista, y al decidir se le cuenta al agente',async()=>{
  const decididas=[];
  const {v,a}=await fluida({
    fluida_mano:()=>({ok:true,ve:'ejecutar · borrar temporales',dice:'NO ESTÁ HECHO. Espera a que la apruebe.',permiso:7,detalle:'Remove-Item $env:TEMP\\* -Recurse'}),
    fluida_decide:c=>{decididas.push(c);return {ok:true,ve:'ejecutar · borrar temporales',dice:'Borrados 12 archivos.',hecho:true,
      nota:'[Nota de LIV: la persona ha aprobado: ejecutar · borrar temporales. Resultado: Borrados 12 archivos.]'}}});
  v.ids.mic.onclick();
  await espera();
  assert.match(await a.opciones.clientTools.ejecutar({orden:'Remove-Item $env:TEMP\\* -Recurse'}),/NO ESTÁ HECHO/);
  assert.equal(decididas.length,0,'se decidió sin clic');
  const caja=v.ids.hablado.children.find(k=>k.className==='permiso');
  assert.match(caja.textContent,/LIV pide permiso · ejecutar · borrar temporales/);
  assert.equal(caja.children.find(k=>k.tag==='pre').textContent,'Remove-Item $env:TEMP\\* -Recurse');
  await caja.children.find(k=>k.textContent==='hazlo').onclick();
  assert.deepEqual(decididas,[{n:7,si:true}]);
  assert.equal(a.sesion.dichos.length,1);
  assert.match(a.sesion.dichos[0],/^\[Nota de LIV: la persona ha aprobado/);
  assert.deepEqual(v.lineas().at(-1),['hace','ejecutar · borrar temporales']);
  // La nota es para el agente: si la conversación la devuelve como mensaje, no se enseña.
  a.opciones.onMessage({message:a.sesion.dichos[0],role:'user'});
  assert.ok(!v.lineas().some(([,t])=>t.startsWith('[Nota de LIV')));
});

test('Fluida: el micrófono otra vez cuelga, y deja de contar minutos',async()=>{
  const {v,a}=await fluida();
  v.ids.mic.onclick();
  await espera();
  v.ids.mic.onclick();
  await espera();
  assert.equal(a.sesion.cerrada,1);
  assert.equal(v.ver().viva,false);
  assert.equal(v.ids.estado.textContent,'en espera · Ctrl + Alt + Espacio');
  // Y se puede volver a abrir: pide otro pase.
  v.ids.mic.onclick();
  await espera();
  assert.equal(v.llamo('fluida_pase').length,2);
  assert.equal(a.abiertas.length,2);
});

test('Fluida: lo que escribes con la conversación abierta entra en ella, no en un turno aparte',async()=>{
  const {v,a}=await fluida();
  v.ids.mic.onclick();
  await espera();
  await v.escribe('abre la carpeta del proyecto');
  assert.deepEqual(a.sesion.dichos,['abre la carpeta del proyecto']);
  assert.equal(v.llamo('turno').length,0);
  assert.deepEqual(v.lineas(),[['pides','abre la carpeta del proyecto']]);
});

test('Fluida: si ElevenLabs corta, se dice y no se queda «escuchando»; si cuelga por silencio, también',async()=>{
  const {v,a}=await fluida();
  v.ids.mic.onclick();
  await espera();
  a.opciones.onDisconnect({reason:'error',message:'WebSocket closed'});
  assert.equal(v.ver().viva,false);
  assert.equal(v.ids.estado.textContent,'en espera · Ctrl + Alt + Espacio');
  assert.match(v.ids.aviso.textContent,/La conversación se ha cortado: WebSocket closed/);
  v.ids.mic.onclick();
  await espera();
  a.opciones.onDisconnect({reason:'agent'});
  assert.equal(v.ver().viva,false);
  assert.match(v.lineas().at(-1)[1],/conversación cerrada/);
});

test('Fluida: a la clave le falta permiso para Agents: se explica y se enseña dónde cambiarla',async()=>{
  const mal=Object.assign(Error('A tu clave de ElevenLabs le falta un permiso para esto.'),{codigo:'CLAVE_VOZ_PERMISO'});
  const {v,a}=await fluida({fluida_pase:()=>{throw mal},voz_voces:()=>({voces:[]})});
  v.ids.mic.onclick();
  await espera();
  assert.equal(a.opciones,null,'intentó abrir la conversación sin pase');
  assert.match(v.ids.aviso.textContent,/le falta un permiso/);
  assert.equal(v.ver().viva,false);
  assert.equal(v.ids.estado.textContent,'en espera · Ctrl + Alt + Espacio');
  assert.ok(v.ids.hablado.children.some(k=>k.id==='modos'),'no enseñó dónde poner la clave');
});

test('Fluida: sin permiso de micrófono se dice eso, no un error en inglés',async()=>{
  const {v}=await fluida({},agentes(Object.assign(Error('Permission denied'),{name:'NotAllowedError'})));
  v.ids.mic.onclick();
  await espera();
  assert.match(v.ids.aviso.textContent,/No tengo permiso para usar el micrófono/);
  assert.equal(v.ver().viva,false);
  v.ids.mic.onclick();                      // no se queda atascada: se puede volver a intentar
  await espera();
  assert.equal(v.llamo('fluida_pase').length,2);
});

test('Fluida: sin clave de ElevenLabs no se intenta: se pide',async()=>{
  const {v,a}=await fluida({},agentes(),{fluida:{...FLUIDA.fluida,clave:false},voz_pro:{clave:false,activa:false}});
  assert.match(v.ids.aviso.textContent,/falta tu clave de ElevenLabs/);
  v.ids.mic.onclick();
  await espera();
  assert.equal(v.llamo('fluida_pase').length,0);
  assert.equal(a.opciones,null);
  assert.ok(v.ids.hablado.children.some(k=>k.id==='modos'));
});

test('Fluida: se ofrece con el botón «voz», no en la primera pregunta, y deja elegir quién piensa',async()=>{
  let elegido='';
  const v=await abre({modo:c=>({...ESTADO,...FLUIDA,modo:c.modo}),voz_voces:()=>({voces:[]}),
    fluida_cerebro:c=>{elegido=c.cerebro;return {...ESTADO,...FLUIDA,fluida:{...FLUIDA.fluida,cerebro:c.cerebro}}}},
    {estado:{...FLUIDA,modo:'linea'}});
  v.ids.voz.onclick();
  let caja=v.ids.hablado.children.find(k=>k.id==='modos');
  const botones=()=>caja.children.filter(k=>k.tag==='button').map(b=>b.textContent);
  assert.ok(botones().includes('fluida · se puede interrumpir'));
  assert.match(caja.textContent,/cobra por minuto/);
  await caja.children.find(k=>k.textContent==='fluida · se puede interrumpir').onclick();
  assert.deepEqual(v.llamo('modo').at(-1)[1],{modo:'fluida'});
  assert.match(v.lineas().at(-1)[1],/puedes interrumpirme/);
  assert.match(v.ids.pie.textContent,/pasan por ElevenLabs, que cobra por minuto/);
  // Con el modo puesto, el botón «voz» deja elegir el modelo de la conversación.
  v.ids.voz.onclick();
  caja=v.ids.hablado.children.find(k=>k.id==='modos');
  assert.ok(botones().includes('rápida · Haiku ✓'));
  await caja.children.find(k=>k.textContent==='equilibrada · Sonnet').onclick();
  assert.equal(elegido,'claude-sonnet-5-5');
});

test('Fluida: si la conexión directa no pasa por la red, sigue por la otra vía y ya no insiste en la directa',async()=>{
  const a=agentes(), real=a.lib.Conversation.startSession, vias=[];
  a.lib.Conversation.startSession=async o=>{
    vias.push(o.connectionType);
    if(o.connectionType==='webrtc')throw Error('could not establish pc connection');
    return real(o);
  };
  const pedidos=[];
  const {v}=await fluida({fluida_pase:c=>{pedidos.push(c);
    return c.via==='websocket'?{...PASE,pase:undefined,firmada:'wss://api.elevenlabs.io/v1/convai/conversation?agent_id=a&conversation_signature=s'}:PASE}},a);
  v.ids.mic.onclick();
  await espera(25);
  assert.deepEqual(vias,['webrtc','websocket']);
  assert.deepEqual(pedidos,[{},{via:'websocket'}]);
  assert.match(a.opciones.signedUrl,/^wss:\/\/api\.elevenlabs\.io\//);
  assert.equal(a.opciones.conversationToken,undefined);
  assert.equal(v.ver().viva,true);
  assert.equal(v.ids.estado.textContent,'escuchando');
  assert.match(v.lineas().at(-1)[1],/sigo por la otra vía/);
  // La siguiente vez va directa a la vía que funcionó: no hace esperar otra vez.
  v.ids.mic.onclick();
  await espera();
  v.ids.mic.onclick();
  await espera(25);
  assert.deepEqual(vias,['webrtc','websocket','websocket']);
  assert.deepEqual(pedidos.at(-1),{via:'websocket'});
  assert.equal(v.llamo('fluida_apunta')[0][1].via,'otra','en la caja negra queda por dónde fue');
});

test('Fluida: si tampoco pasa por la otra vía, se dice y no se queda conectando',async()=>{
  const a=agentes(Error('could not establish pc connection'));
  const {v}=await fluida({fluida_pase:c=>c.via?{...PASE,pase:undefined,firmada:'wss://api.elevenlabs.io/x'}:PASE},a);
  v.ids.mic.onclick();
  await espera(25);
  assert.equal(v.llamo('fluida_pase').length,2);
  assert.match(v.ids.aviso.textContent,/No he podido abrir la conversación con ElevenLabs: could not establish pc connection/);
  assert.equal(v.ver().viva,false);
  assert.equal(v.ids.estado.textContent,'en espera · Ctrl + Alt + Espacio');
});

// ───── Lo gastado en ElevenLabs ─────────────────────
const consumoDe=caja=>caja.children.find(k=>k.className==='consumo');

// La lectura de ElevenLabs, abajo y a un lado: [lo usado, de cuánto, lo que queda, cuándo se renuevan].
const lecturaVoz=v=>['vozCreditos','vozTope','vozResto','vozVuelve'].map(id=>v.ids[id].textContent);

test('Abajo, a un lado, se ve lo gastado en Claude y en ElevenLabs; sin clave de ElevenLabs ni se pregunta',async()=>{
  const v=await abre({},{estado:{voz_pro:CON_PRO}});
  assert.equal(v.ids.gasto.textContent,'1,50','la cifra sola: el rótulo y «este mes» ya están en la página');
  assert.equal(v.ids.indVoz.hidden,false);
  assert.deepEqual(lecturaVoz(v).slice(0,3),['17.231','de 100.000','quedan 82.769 créditos']);
  assert.match(lecturaVoz(v)[3],/^se renuevan el \d+ [a-zñ]+\.?$/,'el día y el mes en corto: cabe en una línea');
  assert.equal(v.ids.vozBarra.hidden,false);
  assert.equal(v.ids.vozBarra.medidas['--w'],'17.2%','la barra, por donde va lo gastado');
  assert.match(v.ids.indVoz.title,/17\.231 de 100\.000 créditos en este periodo \(17 %\) · se renuevan el \d+ de [a-z]+ · plan creator\./);
  assert.equal(v.ids.indVoz.classList.contains('cae'),false);
  assert.deepEqual(v.llamo('voz_consumo')[0][1],{},'al abrir vale la cuenta guardada: no se fuerza otra petición a ElevenLabs');
  const sin=await abre({},{estado:{voz_pro:SIN_PRO}});
  assert.equal(sin.ids.indVoz.hidden,true);
  assert.equal(sin.llamo('voz_consumo').length,0);
});

test('Cuando quedan pocos créditos de ElevenLabs se nota, y lo que pasa del plan se dice',async()=>{
  const justo=await abre({voz_consumo:()=>({...CONSUMO,usados:93000})},{estado:{voz_pro:CON_PRO}});
  assert.deepEqual([lecturaVoz(justo)[2],justo.ids.vozBarra.medidas['--w'],justo.ids.indVoz.classList.contains('cae')],
                   ['quedan 7.000 créditos','93.0%',true]);
  const v=await abre({voz_consumo:()=>({...CONSUMO,usados:104000,de_mas:1.2})},{estado:{voz_pro:CON_PRO}});
  assert.deepEqual(lecturaVoz(v).slice(0,3),['104.000','de 100.000','créditos agotados · 1,20 USD de más']);
  assert.equal(v.ids.vozBarra.medidas['--w'],'100.0%','la barra no pasa del final');
  assert.equal(v.ids.indVoz.classList.contains('cae'),true);
  assert.match(v.ids.indVoz.title,/y 1,20 USD por encima del plan/);
  // Un plan gratis sin fecha de renovación ni tope conocido no rompe la cuenta: sin tope no hay barra.
  const raro=await abre({voz_consumo:()=>({usados:812,tope:0,vuelve:0,plan:'',de_mas:0,moneda:'usd'})},{estado:{voz_pro:CON_PRO}});
  assert.deepEqual(lecturaVoz(raro),['812','','créditos en este periodo','']);
  assert.equal(raro.ids.vozBarra.hidden,true);
  assert.equal(raro.ids.indVoz.classList.contains('cae'),false);
});

test('Si la clave no deja ver el consumo, se dice por qué en vez de enseñar un cero, y no molesta con un aviso',async()=>{
  const mal=Object.assign(Error('Tu clave de ElevenLabs no tiene permiso para ver el consumo (user_read).'),{codigo:'CLAVE_VOZ_PERMISO'});
  const v=await abre({voz_consumo:()=>{throw mal},voz_voces:()=>({voces:VOCES_PRO})},{estado:{voz_pro:CON_PRO}});
  assert.equal(v.ids.indVoz.hidden,false);
  assert.deepEqual(lecturaVoz(v),['—','','sin dato',''],'una raya, no un cero');
  assert.equal(v.ids.vozBarra.hidden,true);
  assert.match(v.ids.indVoz.title,/user_read/);
  assert.equal(v.ids.aviso.hidden,true,'no ver el consumo no impide nada: no es para un aviso');
  v.ids.voz.onclick();
  await espera();
  assert.match(consumoDe(v.ids.hablado.children[0]).textContent,/^No puedo ver lo que llevas gastado: .*user_read/);
});

test('En la caja de la voz se lee la cuenta entera de ElevenLabs',async()=>{
  const v=await abre({voz_voces:()=>({voces:VOCES_PRO})},{estado:{voz_pro:CON_PRO}});
  v.ids.voz.onclick();
  await espera();
  assert.match(consumoDe(v.ids.hablado.children[0]).textContent,
    /^Llevas gastados 17\.231 de 100\.000 créditos en este periodo \(17 %\) · se renuevan el \d+ de [a-z]+ · plan creator\.$/);
});

test('Después de hablar con la voz profesional, la cuenta de ElevenLabs se pone al día',async()=>{
  let usados=17231;
  const v=await abre({voz_consumo:()=>({...CONSUMO,usados}),
    turno:()=>[{t:'texto',d:'Hecho.'},{t:'voz',n:1},FIN],voz:()=>wav()},{estado:{voz_pro:CON_PRO}});
  assert.equal(v.ids.vozCreditos.textContent,'17.231');
  usados=17237;
  await v.escribe('hazlo');
  await espera();
  assert.deepEqual(lecturaVoz(v).slice(0,3),['17.237','de 100.000','quedan 82.763 créditos']);
  // Sin voz profesional en uso, un turno no gasta en ElevenLabs: no se pregunta.
  const otra=await abre({turno:()=>[{t:'texto',d:'Hecho.'},FIN]},{estado:{voz_pro:{...CON_PRO,activa:false,voz:''}}});
  const antes=otra.llamo('voz_consumo').length;
  await otra.escribe('hazlo');
  await espera();
  assert.equal(otra.llamo('voz_consumo').length,antes);
});

// Los segundos de espera, en un momento; y un reloj que la prueba mueve.
const deprisa=(a,reloj)=>c=>{
  c.ElevenLabsAgents=a.lib;
  const real=c.setTimeout;
  c.setTimeout=(fn,ms)=>real(fn,ms>=1000?1:ms);
  c.performance={now:()=>reloj.t};
};
const conId=(a,id)=>{
  const real=a.lib.Conversation.startSession;
  a.lib.Conversation.startSession=async o=>{const s=await real(o);s.getId=()=>id;return s};
  return a;
};

test('Fluida: al colgar dice lo que duró y lo que costó, tal como lo cuenta ElevenLabs, y pone la cuenta al día',async()=>{
  const reloj={t:1000}, a=conId(agentes(),'conv_0701makew42ce1aadrb68dd8968j'), pedidas=[];
  let veces=0;
  const v=await abre({fluida_pase:()=>PASE,
    // Recién colgada aún no está apuntada: se vuelve a preguntar.
    fluida_cuenta:c=>{pedidas.push(c.conversacion);return ++veces<3?{lista:false,segundos:0,creditos:null,usd:null}
      :{lista:true,segundos:66,creditos:1412,usd:0.0931}},
    voz_consumo:c=>({...CONSUMO,usados:c.fresco?18643:17231})},{estado:FLUIDA,prepara:deprisa(a,reloj)});
  v.ids.mic.onclick();
  await espera();
  reloj.t+=64000;                                      // lo que mide la ventana; manda lo que diga ElevenLabs
  v.ids.mic.onclick();
  await espera(60);
  assert.deepEqual(pedidas,Array(3).fill('conv_0701makew42ce1aadrb68dd8968j'));
  assert.deepEqual(v.lineas().at(-1),['hace','conversación de 1 min 06 s · 1.412 créditos de ElevenLabs (0,09 $)']);
  assert.deepEqual(v.llamo('voz_consumo').at(-1)[1],{fresco:true},'al colgar se pide la cuenta de verdad, no la guardada');
  // Con el desglose: de qué es el gasto, y si habló sin que le dijeran nada.
  const b=conId(agentes(),'conv_0701makew42ce1aadrb68dd8968k'), otro={t:1000};
  const w=await abre({fluida_pase:()=>PASE,
    fluida_cuenta:()=>({lista:true,segundos:200,creditos:2150,usd:0.27,linea:1900,modelo:250,sola:2}),
    voz_consumo:()=>CONSUMO},{estado:FLUIDA,prepara:deprisa(b,otro)});
  w.ids.mic.onclick();
  await espera();
  otro.t+=200000;
  w.ids.mic.onclick();
  await espera(60);
  assert.deepEqual(w.lineas().at(-1),['hace','conversación de 3 min 20 s · 2.150 créditos de ElevenLabs (0,27 $)'
    +' · 1.900 la línea y 250 el modelo · habló 2 veces sin que le dijeras nada']);
  assert.equal(v.ids.vozCreditos.textContent,'18.643');
  assert.equal(v.ver().viva,false);
});

test('Fluida: si ElevenLabs no llega a decir lo que costó, se dice lo que duró y que falta el coste',async()=>{
  const reloj={t:0}, a=conId(agentes(),'conv_abc12345');
  const v=await abre({fluida_pase:()=>PASE,fluida_cuenta:()=>({lista:false,segundos:0,creditos:null,usd:null})},
    {estado:FLUIDA,prepara:deprisa(a,reloj)});
  v.ids.mic.onclick();
  await espera();
  reloj.t+=42000;
  v.ids.mic.onclick();
  await espera(60);
  assert.equal(v.llamo('fluida_cuenta').length,4,'no se pregunta para siempre');
  assert.deepEqual(v.lineas().at(-1),['hace','conversación de 42 s · ElevenLabs aún no ha dicho lo que costó']);
});

test('Fluida: si la cuenta falla o no hay identificador que preguntar, queda la duración y nada se cuelga',async()=>{
  const reloj={t:0}, a=conId(agentes(),'conv_abc12345');
  const mal=Object.assign(Error('A tu clave de ElevenLabs le falta un permiso para esto.'),{codigo:'CLAVE_VOZ_PERMISO'});
  const v=await abre({fluida_pase:()=>PASE,fluida_cuenta:()=>{throw mal}},{estado:FLUIDA,prepara:deprisa(a,reloj)});
  v.ids.mic.onclick();
  await espera();
  reloj.t+=125000;
  v.ids.mic.onclick();
  await espera(60);
  assert.equal(v.llamo('fluida_cuenta').length,1,'un fallo no se reintenta cuatro veces');
  assert.deepEqual(v.lineas().at(-1),['hace','conversación de 2 min 05 s · ElevenLabs aún no ha dicho lo que costó']);
  assert.equal(v.ids.aviso.hidden,true);
  // Con un identificador que no es de conversación (la sala, antes de conectar del todo) no se pregunta.
  const b=conId(agentes(),'room_1798000000000');
  const w=await abre({fluida_pase:()=>PASE},{estado:FLUIDA,prepara:deprisa(b,reloj)});
  w.ids.mic.onclick();
  await espera();
  reloj.t+=120000;
  w.ids.mic.onclick();
  await espera(60);
  assert.equal(w.llamo('fluida_cuenta').length,0);
  assert.deepEqual(w.lineas().at(-1),['hace','conversación de 2 min · ElevenLabs aún no ha dicho lo que costó']);
  // Y se puede volver a abrir.
  w.ids.mic.onclick();
  await espera();
  assert.equal(w.ver().viva,true);
});

// ───── Cortarla a media frase ─────────────────────
// Una conversación fluida abierta, con un reloj que la prueba mueve: `pasa(n)` son n latidos de 50 ms.
const hablando=async(rutas={})=>{
  const reloj={t:1000}, a=conId(agentes(),'conv_abc12345');
  const v=await abre({fluida_pase:()=>PASE,...rutas},{estado:FLUIDA,prepara:deprisa(a,reloj)});
  v.ids.mic.onclick();
  await espera();
  const [late]=v.relojes.find(([,ms])=>ms===50);
  const pasa=(veces=1)=>{for(let i=0;i<veces;i++){reloj.t+=50;late()}};
  const empieza=()=>{a.opciones.onModeChange({mode:'speaking'});a.sale=.3;a.entra=.05;pasa(8)};   // ella habla; en el micro, solo su eco
  const apuntado=async()=>{v.ids.mic.onclick();await espera();return v.llamo('fluida_apunta')[0][1]};
  return {v,a,reloj,pasa,empieza,apuntado};
};

test('Fluida: si se te oye encima de su voz se le baja para que ElevenLabs te oiga, y al cortarla vuelve a su sitio',async()=>{
  const {v,a,pasa,empieza,apuntado}=await hablando();
  empieza();
  assert.deepEqual(a.sesion.volumenes,[],'con solo su eco en el micrófono no se toca nada');
  a.entra=.3;                                  // empiezas a hablar encima
  pasa(2);
  assert.deepEqual(a.sesion.volumenes,[],'un golpe o una tos no bastan');
  pasa(1);
  assert.deepEqual(a.sesion.volumenes,[.15]);
  assert.equal(v.ids.estado.textContent,'te escucho');
  assert.equal(a.sesion.cerrada,0,'bajarle la voz no cuelga');
  a.opciones.onInterruption({event_id:7});     // ElevenLabs te oyó y la cortó
  assert.deepEqual(a.sesion.volumenes,[.15,1]);
  assert.equal(v.ids.estado.textContent,'escuchando','cortada, te atiende al momento');
  // Tú sigues hablando y la medida de su sonido tarda en caer: eso no le vuelve a bajar una voz que ya calló.
  pasa(6);
  a.sale=0;
  a.opciones.onModeChange({mode:'listening'});
  pasa(12);
  assert.deepEqual(a.sesion.volumenes,[.15,1]);
  assert.equal(v.ids.estado.textContent,'escuchando');
  const dicho=await apuntado();
  assert.deepEqual({via:dicho.via,cortes:dicho.cortes,manos:dicho.manos,bajadas:dicho.bajadas,falsas:dicho.falsas,
                    fondo:dicho.fondo,pico:dicho.pico,conversacion:dicho.conversacion,mide:dicho.mide,suelo:dicho.suelo},
    {via:'directa',cortes:1,manos:0,bajadas:1,falsas:0,fondo:.05,pico:.3,conversacion:'conv_abc12345',mide:true,suelo:0});
});

test('Fluida: si le baja la voz y nadie la corta era ruido: vuelve, pide más la próxima vez y a la tercera en falso lo deja',async()=>{
  const {v,a,reloj,pasa,empieza,apuntado}=await hablando();
  empieza();
  const enFalso=()=>{
    a.entra=.3;pasa(3);                        // algo suena fuerte en el micrófono…
    reloj.t+=1500;pasa(1);                     // …pero ElevenLabs no la corta
    a.entra=.05;pasa(32);                      // vuelve la calma
  };
  enFalso();
  assert.deepEqual(a.sesion.volumenes,[.15,1],'no se queda con la voz baja');
  a.entra=.2;pasa(6);
  assert.deepEqual(a.sesion.volumenes,[.15,1],'lo que antes bastaba ya no basta: hace falta más');
  a.entra=.05;pasa(4);
  enFalso();
  enFalso();
  assert.deepEqual(a.sesion.volumenes,[.15,1,.15,1,.15,1]);
  a.entra=.9;pasa(10);
  a.opciones.onVadScore({vadScore:.99});
  assert.equal(a.sesion.volumenes.length,6,'tres veces en falso seguidas: deja de bajarle la voz sola');
  // A mano se la sigue pudiendo callar.
  v.tecla('Escape');
  assert.deepEqual(a.sesion.volumenes.slice(6),[0]);
  const dicho=await apuntado();
  assert.deepEqual({cortes:dicho.cortes,manos:dicho.manos,bajadas:dicho.bajadas,falsas:dicho.falsas},{cortes:0,manos:1,bajadas:3,falsas:3});
});

test('Fluida: un clic en la cara, Esc o la tecla de llamada la callan sin colgar; su voz vuelve con lo siguiente',async()=>{
  let llama=false;
  const {v,a,pasa,empieza,apuntado}=await hablando({pulso:()=>({llamada:llama,avisos:[]})});
  v.ids.nucleo.onclick();
  assert.deepEqual(a.sesion.volumenes,[],'si no está hablando no hay nada que callar');
  empieza();
  v.ids.nucleo.onclick();
  assert.deepEqual(a.sesion.volumenes,[0]);
  assert.equal(v.ids.estado.textContent,'callada · te escucho');
  assert.equal(v.ver().viva,true);
  assert.equal(a.sesion.cerrada,0,'callarla no cuelga la conversación');
  assert.equal(v.llamo('calla').length,0);
  // Sigue callada el tiempo que haga falta, aunque la librería diga que deja de hablar y vuelve en cada pausa.
  pasa(60);
  a.opciones.onModeChange({mode:'listening'});
  a.opciones.onModeChange({mode:'speaking'});
  assert.deepEqual(a.sesion.volumenes,[0]);
  assert.equal(v.ids.estado.textContent,'callada · te escucho');
  // Dices algo: te entiende, y lo que conteste ya se oye.
  a.opciones.onMessage({message:'espera, otra cosa',role:'user',source:'user'});
  assert.deepEqual(a.sesion.volumenes,[0,1]);
  a.opciones.onMessage({message:'Dime.',role:'agent',source:'ai'});
  pasa(2);
  v.tecla('Escape');
  assert.deepEqual(a.sesion.volumenes,[0,1,0]);
  a.opciones.onInterruption({event_id:9});
  assert.deepEqual(a.sesion.volumenes,[0,1,0,1]);
  // La tecla de llamada, con la conversación abierta, la calla en vez de abrir otra.
  a.opciones.onModeChange({mode:'speaking'});
  pasa(2);
  llama=true;
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  await espera();
  assert.deepEqual(a.sesion.volumenes,[0,1,0,1,0]);
  assert.equal(v.llamo('fluida_pase').length,1,'no abre otra conversación');
  llama=false;
  const dicho=await apuntado();
  assert.deepEqual({cortes:dicho.cortes,manos:dicho.manos,bajadas:dicho.bajadas},{cortes:2,manos:3,bajadas:0});
});

test('Fluida: si ElevenLabs dice que oye una voz mientras ella suena, también se le baja; en tu turno, no',async()=>{
  const {v,a,pasa,empieza,apuntado}=await hablando();
  a.opciones.onVadScore({vadScore:.99});       // hablas tú, en tu turno
  assert.deepEqual(a.sesion.volumenes,[]);
  empieza();
  a.opciones.onVadScore({vadScore:.4});
  assert.deepEqual(a.sesion.volumenes,[]);
  a.opciones.onVadScore({vadScore:.9});
  assert.deepEqual(a.sesion.volumenes,[.15]);
  assert.equal(v.ids.estado.textContent,'te escucho');
  a.opciones.onMessage({message:'para',role:'user',source:'user'});
  assert.deepEqual(a.sesion.volumenes,[.15,1]);
  const dicho=await apuntado();
  assert.deepEqual({cortes:dicho.cortes,bajadas:dicho.bajadas,vad:dicho.vad},{cortes:1,bajadas:1,vad:.9},'la nota de tu turno no cuenta: solo lo oído encima de ella');
});

test('Fluida: la boca sigue a su voz mientras suena de verdad, aunque la librería diga que escucha',async()=>{
  const {v,a,pasa}=await hablando();
  a.opciones.onModeChange({mode:'speaking'});
  a.sale=.3;a.entra=.05;
  pasa(2);
  a.opciones.onModeChange({mode:'listening'});     // en la vía directa pasa en cada pausa y cuando hablas más alto
  v.cara.length=0;
  pasa(1);
  assert.deepEqual(v.cara,[['voz',.3*2.6]]);
  a.sale=0;
  pasa(15);                                         // 750 ms sin sonido suyo: ya es tu turno
  v.cara.length=0;
  pasa(1);
  assert.deepEqual(v.cara,[['voz',.05*2.6]]);
});

// ---------- los paneles ----------
// El puente es el unico que habla con el servidor: a los paneles les trae los datos y les presta las manos.

test('Al abrir, los paneles reciben con qué funciona, el gasto y lo que mide el servidor',async()=>{
  const v=await abre();
  assert.equal(typeof v.manos().abre,'function');
  assert.deepEqual(v.panel('sentidos').at(-1),JSON.parse(JSON.stringify(v.cara.filter(c=>c[0]==='lecturas').at(-1)[1])),
    'el panel y la cara tienen que decir lo mismo');
  assert.deepEqual(v.panel('mes')[0],{claude:1.5});
  assert.deepEqual(v.panel('pinta'),[PANELES]);
  assert.deepEqual(v.llamo('tablero')[0][1],{});
});

test('Con el panel de tu PC a la vista se mide cada dos segundos; sin él, el PC no se mide y lo demás se mira de tarde en tarde',async()=>{
  const v=await abre({},{prepara:c=>{c.LIV_CALMA=60}});
  const [ronda]=v.relojes.find(([,ms])=>ms===2000);
  await ronda();
  assert.equal(v.llamo('tablero').length,2);
  assert.deepEqual(v.llamo('tablero').at(-1)[1],{},'con el panel a la vista se pide todo');
  v.caja.panelesVistos=false;                       // se ve otra escena: las medidas del PC no están en pantalla
  await ronda();await ronda();
  assert.equal(v.llamo('tablero').length,2,'recién mirado, no se vuelve a pedir');
  await new Promise(r=>setTimeout(r,80));
  await ronda();
  assert.equal(v.llamo('tablero').length,3);
  assert.deepEqual(v.llamo('tablero').at(-1)[1],{ligero:true},'y entonces, sin medir el PC');
  // Lo que llega va a los paneles y a las escenas (la ficha de tu día, las cuentas de las pestañas).
  assert.equal(v.panel('pinta').length,3);
  assert.equal(v.escena('pinta').length,3);
  v.caja.panelesVistos=true;
  await ronda();
  assert.deepEqual(v.llamo('tablero').at(-1)[1],{});
});

test('Con la ventana minimizada no se pide nada',async()=>{
  const v=await abre();
  const [ronda]=v.relojes.find(([,ms])=>ms===2000);
  v.caja.document.hidden=true;
  await ronda();await v.manos().refresca();
  assert.equal(v.llamo('tablero').length,1,'solo la de al abrir');
});

// ───── Las escenas: el panel del tema en el que LIV trabaja ─────
test('Un paso con tema se manda a las escenas, para que enseñen su panel; uno sin tema también, y ellas lo ignoran',async()=>{
  const v=await abre({turno:()=>[{t:'accion',ve:'agenda · hoy',ok:true,sale:false,tema:'agenda'},
                                 {t:'accion',ve:'recordar · Le gusta el café.',ok:true,sale:false},
                                 {t:'texto',d:'Hoy no tienes nada.'},FIN]});
  await v.escribe('qué tengo hoy');
  assert.deepEqual(v.escena('paso').map(p=>p.tema),['agenda',undefined]);
  assert.deepEqual(v.panel('paso').map(p=>p.ve),['agenda · hoy','recordar · Le gusta el café.']);
});

test('Lo que espera tu permiso también enseña el panel de su tema',async()=>{
  const v=await abre({turno:()=>[{t:'permiso',n:4,ve:'enviar correo · a Ana',detalle:'Para: ana@prueba.test',tema:'correo'},FIN]});
  await v.escribe('mándale un correo a Ana');
  assert.deepEqual(v.escena('paso').map(p=>p.tema),['correo']);
  assert.equal(v.ids.hablado.children.at(-1).className,'permiso');
});

test('En la conversación fluida, lo que hace el agente enseña su panel igual',async()=>{
  const v=await abre({fluida_mano:c=>c.nombre==='agenda'?{ok:true,ve:'agenda · hoy',dice:'Nada.',sale:false,tema:'agenda'}
    :{ok:true,ve:'enviar correo',dice:'Espera su clic.',permiso:9,detalle:'Para: ana@prueba.test',tema:'correo'}});
  // Las manos de la conversación fluida son las mismas que se le dan a ElevenLabs: aquí se llaman a mano.
  const mano=v.caja.manoFluida;
  await mano('agenda')({});
  await mano('enviar_correo')({});
  assert.deepEqual(v.escena('paso').map(p=>p.tema),['agenda','correo']);
});

test('Esc vuelve con ella desde un panel, pero solo si no había nada que callar',async()=>{
  const v=await abre();
  v.caja.escena='agenda';
  v.tecla('Escape');
  assert.deepEqual(v.escenas.filter(c=>c[0]==='vuelve').length,1);
  assert.equal(v.caja.escena,'ella');
  v.tecla('a');
  assert.deepEqual(v.escenas.filter(c=>c[0]==='vuelve').length,1,'otra tecla no hace nada');
});

test('Las escenas piden sus datos por el puente: el mes de la agenda y el buzón',async()=>{
  const MES={mes:{mes:'2026-12',hoy:'2026-12-24',dias:{}}};
  const v=await abre({escena:c=>c.cual==='agenda'?MES:{cuenta:{puesta:false},lista:null,abierto:null}});
  assert.deepEqual(JSON.parse(JSON.stringify(await v.manos().escena({cual:'agenda',anio:2026,mes:12}))),MES);
  assert.deepEqual(v.llamo('escena').at(-1)[1],{cual:'agenda',anio:2026,mes:12});
  await v.manos().escena({cual:'correo',abre:3,carpeta:'Bandeja de entrada'});
  assert.deepEqual(v.llamo('escena').at(-1)[1],{cual:'correo',abre:3,carpeta:'Bandeja de entrada'});
});

test('Desde un panel se deja una frase empezada en la barra, se la calla y se pide poner el correo',async()=>{
  const v=await abre();
  v.manos().escribe('Responde al correo n.º 3 diciendo que ');
  assert.equal(v.ids.dicho.value,'Responde al correo n.º 3 diciendo que ');
  assert.deepEqual(v.escena('escribir'),[true],'y la barra se abre para que la acabes');
  assert.equal(v.llamo('turno').length,0,'no se manda sola');
  v.caja.escena='correo';
  v.manos().ponCorreo();
  assert.equal(v.caja.escena,'ella','el formulario se abre con ella, que es donde cabe');
  assert.ok(v.ids.hablado.children.some(k=>k.id==='buzon'));
  assert.equal(v.manos().calla(),false,'callarla cuando no habla no hace nada');
});

test('Los ajustes que abren un formulario, y la conversación nueva, vuelven con ella',async()=>{
  const v=await abre({nueva:()=>({})});
  for(const boton of ['clave','correo','voz']){
    v.caja.escena='pc';
    v.ids[boton].onclick();
    assert.equal(v.caja.escena,'ella',boton);
  }
  v.caja.escena='agenda';
  await v.ids.nueva.onclick();
  assert.equal(v.caja.escena,'ella');
});

test('Si los paneles fallan, la ventana sigue: ni aviso ni turno roto',async()=>{
  const v=await abre({tablero:()=>{throw Object.assign(new Error('sin permiso'),{codigo:'X'})},
                      turno:()=>[{t:'texto',d:'Aquí estoy.'},FIN]});
  assert.deepEqual(v.panel('pinta'),[]);
  assert.equal(v.ids.aviso.hidden,true);
  await v.escribe('hola');
  assert.deepEqual(v.lineas().at(-1),['dice','Aquí estoy.']);
});

test('Una orden se cuenta paso a paso en el panel «Ahora»',async()=>{
  const v=await abre({turno:()=>[{t:'accion',ve:'abrir · Revit',ok:true,sale:false},
                                 {t:'accion',ve:'mirar la pantalla',ok:false,dice:'No he podido.',sale:true},
                                 {t:'texto',d:'Listo.'},
                                 {t:'fin',usd:0,mes:1.51,segundos:2,tiempos:{piensa:1.5,voz:null,total:2}}]});
  await v.escribe('abre revit y mira');
  assert.deepEqual(v.panel('orden'),['abre revit y mira']);
  assert.deepEqual(v.panel('paso').map(p=>[p.ve,p.ok,p.sale]),[['abrir · Revit',true,false],['mirar la pantalla',false,true]]);
  assert.equal(v.panel('fin').length,1);
  assert.equal(v.panel('fin')[0].t,'fin');
  assert.deepEqual(v.lineas().at(-1),['hace tiempos','pensar 1,5 s · total 2,0 s']);
  assert.deepEqual(v.panel('tiempos'),[['pensar 1,5 s','total 2,0 s']],'la cuenta del tiempo, la misma en los dos sitios');
  assert.equal(v.panel('mes').at(-1).claude,1.51);
});

test('Lo que espera tu clic se ve esperando, y se apunta lo que decides',async()=>{
  const v=await abre({turno:()=>[{t:'permiso',n:7,ve:'cerrar Chrome',detalle:'Stop-Process -Name chrome'},FIN],
                      permiso:()=>[{t:'accion',ve:'cerrar Chrome',ok:true},FIN]});
  await v.escribe('cierra chrome');
  assert.deepEqual(v.panel('paso'),[{ve:'cerrar Chrome',espera:true}]);
  const caja=v.ids.hablado.children.find(k=>k.className==='permiso');
  await caja.children.find(k=>k.textContent==='hazlo').onclick();
  assert.deepEqual(v.panel('paso').slice(1),[{decide:true},{t:'accion',ve:'cerrar Chrome',ok:true}]);
});

test('Un clic en un acceso, en un archivo o en una tecla lo hace este PC, y un fallo se dice',async()=>{
  const pedidos=[];
  const v=await abre({tablero_abre:c=>{pedidos.push(c);if(c.nombre==='roto')throw Object.assign(new Error('Eso ya no está en la lista.'),{codigo:'TABLERO_NADA'});return {dice:'Abierto.'}},
                      sonido:c=>{pedidos.push(c);return {dice:'Hecho.'}},
                      tablero_ventanas:c=>{pedidos.push(c);return {...PANELES,ventanas:{ver:false}}}});
  await v.manos().abre('acceso',0,'Descargas');
  await v.manos().abre('archivo',2,'notas.txt');
  await v.manos().tecla('silenciar');
  await v.manos().ventanas(false);
  assert.deepEqual(pedidos,[{que:'acceso',n:0,nombre:'Descargas'},{que:'archivo',n:2,nombre:'notas.txt'},
                            {accion:'silenciar'},{ver:false}]);
  assert.deepEqual(v.panel('pinta').at(-1).ventanas,{ver:false});
  assert.equal(v.llamo('tablero').length,3,'tras abrir algo se vuelve a mirar: la lista cambia de orden');
  assert.equal(v.ids.aviso.hidden,true);
  await v.manos().abre('acceso',9,'roto');
  assert.equal(v.ids.aviso.hidden,false);
  assert.match(v.ids.aviso.textContent,/ya no está en la lista/);
});

test('El tiempo: buscar la ciudad, guardarla y quitarla pasan por el servidor, y un fallo se dice',async()=>{
  const pedidos=[];
  const con={...PANELES,tiempo:{lugar:'Madrid',espera:true}};
  const v=await abre({tiempo_busca:c=>{pedidos.push(['busca',c]);if(c.ciudad==='sin red')throw Object.assign(new Error('No hay conexión con el servicio del tiempo.'),{codigo:'TIEMPO_SIN_RED'});
                                       return {lugares:[{nombre:'Madrid',zona:'España',lat:40.42,lon:-3.7}]}},
                      tiempo_pon:c=>{pedidos.push(['pon',c]);if(c.nombre==='roto')throw Object.assign(new Error('Ese sitio no vale.'),{codigo:'TIEMPO_SITIO'});return con},
                      tiempo_quita:c=>{pedidos.push(['quita',c]);return PANELES}});
  const hallado=await v.manos().tiempoBusca('madrid');
  assert.deepEqual(JSON.parse(JSON.stringify(hallado)),{lugares:[{nombre:'Madrid',zona:'España',lat:40.42,lon:-3.7}]});
  // Si la búsqueda falla, el fallo llega al panel, que es quien lo enseña junto a la casilla.
  await assert.rejects(v.manos().tiempoBusca('sin red'),/No hay conexión/);
  assert.equal(v.ids.aviso.hidden,true);
  await v.manos().tiempoPon({nombre:'Madrid',lat:40.42,lon:-3.7});
  assert.deepEqual(v.panel('pinta').at(-1).tiempo,{lugar:'Madrid',espera:true});
  await v.manos().tiempoQuita();
  assert.equal(v.panel('pinta').at(-1).tiempo,undefined);
  assert.deepEqual(pedidos,[['busca',{ciudad:'madrid'}],['busca',{ciudad:'sin red'}],['pon',{nombre:'Madrid',lat:40.42,lon:-3.7}],['quita',{}]]);
  await v.manos().tiempoPon({nombre:'roto',lat:1,lon:1});
  assert.equal(v.ids.aviso.hidden,false);
  assert.match(v.ids.aviso.textContent,/Ese sitio no vale/);
});

test('Una frase a un clic entra como si la hubieras escrito',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Las diez.'},FIN]});
  v.manos().di('¿Qué hora es?');
  await new Promise(r=>setTimeout(r,30));
  assert.deepEqual(v.llamo('turno')[0][1],{texto:'¿Qué hora es?'});
  assert.deepEqual(v.lineas().map(l=>l[1]),['¿Qué hora es?','Las diez.']);
});

test('Una respuesta larga le hace sitio al texto, y la siguiente orden la devuelve a su tamaño',async()=>{
  let n=0;
  const v=await abre({turno:()=>++n===1?[{t:'texto',d:'Para dimensionar un conducto. '.repeat(14)},FIN]:[{t:'texto',d:'Vale.'},FIN]});
  const cuerpo=v.caja.document.body;
  await v.escribe('explícame los conductos');
  assert.ok(cuerpo.classList.contains('lee'));
  assert.ok(!cuerpo.classList.contains('mucha'),'420 letras caben con la letra grande');
  await v.escribe('gracias');
  assert.ok(!cuerpo.classList.contains('lee'));
  n=0;
  await v.escribe('explícamelo otra vez');
  assert.ok(cuerpo.classList.contains('lee'));
});

test('Lo que entra por el micrófono llega a la cara y al panel de sonido',async()=>{
  const v=await abre({oye:()=>[FIN]},{estado:{modo:'local'},prepara:caja=>{
    caja.LivOido.escucha=async(sigue,nivel)=>{nivel(.4);return null};
  }});
  await v.ids.mic.onclick();
  await new Promise(r=>setTimeout(r,30));
  v.ids.mic.onclick();
  assert.ok(v.cara.some(c=>c[0]==='voz'&&c[1]===.4));
  assert.deepEqual(v.panel('micro')[0],.4);
});

// ───── El correo ───────────────────────────────────────────────────
const campos=caja=>caja.children.filter(k=>k.tag==='input');
test('El botón «correo» pide la cuenta: la manda una vez, no deja la contraseña escrita y dice que ha entrado',async()=>{
  let llego=null;
  const v=await abre({correo_pon:c=>{llego=c;return {...ESTADO,correo:{puesta:true,direccion:c.direccion,proveedor:'Gmail'}}}},
    {estado:{correo:{puesta:false,direccion:'',proveedor:''}}});
  assert.equal(v.ids.hablado.children.length,0,'el correo es opcional: no se pide solo');
  v.ids.correo.onclick();
  const caja=v.ids.hablado.children[0];
  assert.equal(caja.className,'llave');
  assert.match(caja.textContent,/contraseña de aplicación/);
  assert.match(caja.textContent,/myaccount\.google\.com\/apppasswords/);
  assert.match(caja.textContent,/ningún correo sale sin tu clic/);
  assert.match(caja.textContent,/Las cuentas @outlook y @hotmail todavía no/);
  assert.match(caja.textContent,/Da igual con qué programa lo leas \(Outlook/);
  assert.match(caja.textContent,/vale la contraseña de ese buzón/);
  const [direccion,clave,nombre,entra,sale]=campos(caja);
  assert.deepEqual([direccion.type,clave.type,nombre.type],['email','password','text']);
  assert.equal(clave.autocomplete,'off');
  assert.deepEqual([entra.hidden,sale.hidden],[true,true],'sin dirección escrita no se piden servidores');
  direccion.value='ana@gmail.com';direccion.oninput();
  assert.deepEqual([entra.hidden,sale.hidden],[true,true],'con Gmail los servidores ya se saben');
  entra.value='servidor.que.no.va';
  clave.value='abcd efgh ijkl mnop';nombre.value='Ana Ruiz';
  await caja.onsubmit({preventDefault(){}});
  assert.deepEqual(JSON.parse(JSON.stringify(llego)),
    {direccion:'ana@gmail.com',clave:'abcd efgh ijkl mnop',nombre:'Ana Ruiz',imap:'',smtp:''});
  assert.equal(v.llamo('correo_pon').length,1);
  assert.equal(clave.value,'','la contraseña se quedó escrita en la pantalla');
  assert.ok(!v.ids.hablado.children.includes(caja),'la caja del correo sigue ahí');
  assert.match(v.lineas().at(-1)[1],/Correo puesto: he entrado a leer y a enviar/);
  assert.ok(!JSON.stringify(v.lineas()).includes('abcd efgh'),'la contraseña no sale en lo hablado');
});

test('Para un correo que LIV no conoce pide los dos servidores, y si no entra lo dice y no cierra la caja',async()=>{
  let llego=null, falla=true;
  const v=await abre({correo_pon:c=>{
    llego=c;
    if(falla)throw Object.assign(new Error('El servidor de correo no acepta ese usuario y esa contraseña.'),{codigo:'CORREO_CLAVE'});
    return {...ESTADO,correo:{puesta:true,direccion:c.direccion,proveedor:'empresa.test'}};
  }},{estado:{correo:{puesta:false}}});
  v.ids.correo.onclick();
  const caja=v.ids.hablado.children[0];
  const [direccion,clave,,entra,sale]=campos(caja);
  for(const conocida of ['a@gmail.com','a@GoogleMail.com','a@yahoo.es','a@yahoo.com.mx','a@ymail.com','a@icloud.com','a@me.com','a@mac.com']){
    direccion.value=conocida;direccion.oninput();
    assert.equal(entra.hidden,true,conocida);
  }
  const hostinger=caja.children.find(k=>k.tag==='button'&&k.textContent==='mi correo es de Hostinger');
  assert.equal(hostinger.hidden,true,'con un correo conocido no se ofrece Hostinger');
  direccion.value=' ana@empresa.test ';direccion.oninput();
  assert.deepEqual([entra.hidden,sale.hidden,hostinger.hidden],[false,false,false]);
  // Quien tiene su dominio en Hostinger no escribe servidores: un clic los pone, y no envía nada.
  hostinger.onclick();
  assert.deepEqual([entra.value,sale.value],['imap.hostinger.com','smtp.hostinger.com']);
  assert.equal(v.llamo('correo_pon').length,0);
  clave.value='mala';entra.value='imap.empresa.test';sale.value='smtp.empresa.test:587';
  const boton=caja.children.find(k=>k.tag==='button'&&k.textContent==='entrar y guardar');
  await caja.onsubmit({preventDefault(){}});
  assert.deepEqual([llego.imap,llego.smtp],['imap.empresa.test','smtp.empresa.test:587']);
  assert.equal(v.ids.aviso.textContent,'El servidor de correo no acepta ese usuario y esa contraseña. [CORREO_CLAVE]');
  assert.equal(v.ids.aviso.hidden,false);
  assert.ok(v.ids.hablado.children.includes(caja),'con la cuenta sin poner, la caja se queda para corregirla');
  assert.deepEqual([boton.disabled,boton.textContent],[false,'entrar y guardar']);
  falla=false;clave.value='buena';
  await caja.onsubmit({preventDefault(){}});
  assert.ok(!v.ids.hablado.children.includes(caja));
});

test('Con la cuenta puesta enseña cuál es y deja quitarla de este PC',async()=>{
  const v=await abre({correo_quita:()=>({...ESTADO,correo:{puesta:false,direccion:'',proveedor:''}})},
    {estado:{correo:{puesta:true,direccion:'ana@gmail.com',proveedor:'Gmail'}}});
  v.ids.correo.onclick();
  let caja=v.ids.hablado.children[0];
  assert.match(caja.textContent,/Correo puesto: ana@gmail\.com\./);
  assert.match(caja.textContent,/Enviar un correo espera siempre tu clic/);
  assert.match(caja.textContent,/Leer un correo es mandárselo a Claude/);
  assert.equal(campos(caja).length,0,'con cuenta puesta no se pide nada');
  assert.deepEqual(caja.children.filter(k=>k.tag==='button').map(b=>b.textContent),['quitar la cuenta','cerrar']);
  caja.children.find(k=>k.textContent==='cerrar').onclick();
  assert.equal(v.ids.hablado.children.length,0);
  assert.equal(v.llamo('correo_quita').length,0);
  v.ids.correo.onclick();v.ids.correo.onclick();
  assert.equal(v.ids.hablado.children.length,1,'pulsar dos veces no abre dos cajas');
  caja=v.ids.hablado.children[0];
  await caja.children.find(k=>k.textContent==='quitar la cuenta').onclick();
  assert.equal(v.llamo('correo_quita').length,1);
  assert.match(v.lineas().at(-1)[1],/Cuenta de correo quitada de este PC/);
  v.ids.correo.onclick();
  assert.equal(campos(v.ids.hablado.children.at(-1)).length,5,'quitada la cuenta, vuelve a pedirla');
});

// ───── Adjuntar archivos a un correo ────────────────────────────────
const CON_CORREO={correo:{puesta:true,direccion:'ana@prueba.test',proveedor:'Hostinger',firma:null}};
const PLANO={name:'plano planta 2 — climatización.pdf',size:1200,type:'application/pdf'};
const NOTAS={name:'notas.txt',size:300,type:'text/plain'};
// Un buzón de mentira que guarda lo que se le sube, como el de verdad.
function bandejaViva(){
  const puestos=[];let n=0;
  const cuenta=()=>LLEVA(puestos.map(p=>({n:p.n,nombre:p.nombre,peso:'1 KB'})));
  return {puestos,ruta:(cuerpo)=>{
    if(cuerpo&&cuerpo.name)puestos.push({n:++n,nombre:cuerpo.name});
    else if(cuerpo&&cuerpo.todos)puestos.length=0;
    else if(cuerpo&&cuerpo.quita!==undefined)puestos.splice(puestos.findIndex(p=>p.n===cuerpo.quita),1);
    return cuenta();
  }};
}
const tira=caja=>({
  nombres:caja.children.filter(k=>k.className==='lleva-uno').map(k=>k.children[0].textContent),
  quita:i=>caja.children.filter(k=>k.className==='lleva-uno')[i].children[1],
  pon:caja.children.find(k=>k.className==='lleva-pon'),
  elige:caja.children.find(k=>k.tag==='input'),
  nota:(caja.children.find(k=>k.className==='lleva-nota')||{}).textContent,
  sube:(caja.children.find(k=>k.className==='lleva-sube')||{}).textContent,
  rotulo:(caja.children.find(k=>k.tag==='b')||{}).textContent});
const elige=async(caja,...archivos)=>{const campo=tira(caja).elige;campo.files=archivos;campo.onchange();await espera()};

test('Sin correo puesto el panel no ofrece adjuntar; con él, sí, y pregunta al abrir qué había puesto',async()=>{
  let v=await abre();
  assert.equal(v.ids.correoLleva.hidden,true);
  assert.equal(v.llamo('correo_bandeja').length,0);
  v=await abre({correo_bandeja:()=>LLEVA([{n:1,nombre:'de antes.pdf',peso:'2 KB'}])},{estado:CON_CORREO});
  assert.deepEqual(v.llamo('correo_bandeja'),[['correo_bandeja',{}]]);
  const t=tira(v.ids.correoLleva);
  assert.equal(v.ids.correoLleva.hidden,false);
  assert.deepEqual([t.rotulo,t.nombres,t.pon.textContent],['Para el próximo correo',['de antes.pdf · 2 KB'],'Añadir otro']);
  assert.match(t.nota,/^1 archivo · 3 KB de 20,0 MB\. Dime a quién se lo mando/);
});

test('Un archivo elegido sube tal cual, con su nombre en una cabecera, y se ve en la tira; el aspa lo quita',async()=>{
  const b=bandejaViva();
  const v=await abre({correo_bandeja:b.ruta},{estado:CON_CORREO});
  let t=tira(v.ids.correoLleva);
  assert.deepEqual([t.rotulo,t.nombres,t.pon.textContent,t.nota],[undefined,[],'Adjuntar archivos','O suéltalos aquí. Irán en el próximo correo que me pidas enviar.']);
  assert.deepEqual([t.elige.type,t.elige.multiple,t.elige.hidden],['file',true,true]);
  // El botón abre el selector de archivos del sistema.
  t.pon.onclick();
  assert.equal(t.elige.clics,1);
  await elige(v.ids.correoLleva,PLANO,NOTAS);
  const subidas=v.llamo('correo_bandeja').filter(c=>c[1]&&c[1].name);
  assert.deepEqual(subidas.map(c=>c[1]),[PLANO,NOTAS],'el archivo va entero, sin pasar por texto');
  const cab=v.cabeceras.filter(c=>c[0]==='correo_bandeja').slice(-2).map(c=>c[1]);
  assert.deepEqual(cab.map(c=>[c['Content-Type'],decodeURIComponent(c['X-Nombre'])]),
    [['application/octet-stream',PLANO.name],['application/octet-stream','notas.txt']]);
  assert.match(cab[0]['X-Nombre'],/^[\x21-\x7e]+$/,'una cabecera no lleva tildes ni rayas: va codificado');
  t=tira(v.ids.correoLleva);
  assert.deepEqual(t.nombres,[PLANO.name+' · 1 KB','notas.txt · 1 KB']);
  assert.deepEqual([t.rotulo,t.pon.textContent,t.sube],['Para el próximo correo','Añadir otro',undefined]);
  assert.equal(t.elige.value,'','el mismo archivo se puede volver a elegir');
  await t.quita(0).onclick();
  assert.deepEqual(v.llamo('correo_bandeja').at(-1)[1],{quita:1});
  assert.deepEqual(tira(v.ids.correoLleva).nombres,['notas.txt · 1 KB']);
  // Con más de uno se pueden quitar todos de una vez.
  await elige(v.ids.correoLleva,PLANO);
  const todos=v.ids.correoLleva.children.find(k=>k.textContent==='Quitar todos');
  await todos.onclick();
  assert.deepEqual(v.llamo('correo_bandeja').at(-1)[1],{todos:true});
  assert.deepEqual(tira(v.ids.correoLleva).nombres,[]);
});

test('Lo que no cabe se dice sin mandarlo, y lo que el buzón rechaza se dice con su motivo',async()=>{
  const b=bandejaViva();
  const v=await abre({correo_bandeja:c=>{
    if(c&&c.name==='vacio.pdf')throw Object.assign(Error('«vacio.pdf» está vacío: no hay nada que adjuntar.'),{codigo:'ADJUNTO_VACIO'});
    return b.ruta(c);
  }},{estado:CON_CORREO});
  const antes=v.llamo('correo_bandeja').length;
  await elige(v.ids.correoLleva,{name:'obra entera.zip',size:31*1024*1024,type:'application/zip'});
  assert.equal(v.llamo('correo_bandeja').length,antes,'se mandaron 31 MB para que el buzón dijera que no');
  assert.equal(v.ids.aviso.textContent,'No se ha adjuntado: «obra entera.zip» pesa 31,0 MB, y por correo caben 20,0 MB entre todos los adjuntos.');
  await elige(v.ids.correoLleva,{name:'vacio.pdf',size:0,type:'application/pdf'},PLANO);
  assert.equal(v.ids.aviso.textContent,'No se ha adjuntado: «vacio.pdf» está vacío: no hay nada que adjuntar.');
  assert.deepEqual(tira(v.ids.correoLleva).nombres,[PLANO.name+' · 1 KB'],'el que sí vale se adjunta igual');
  assert.equal(tira(v.ids.correoLleva).sube,undefined,'no se queda «subiendo»');
});

const PIDE_CORREO={t:'permiso',n:4,ve:'enviar correo · luis@prueba.test',tema:'correo',bandeja:true,
  detalle:'De: Ana Ruiz <ana@prueba.test>\nPara: luis@prueba.test\nAsunto: Planos\n\nAhí van.'};
test('El correo que espera tu clic enseña lo que adjuntas, deja poner y quitar, y no se aprueba a medio subir',async()=>{
  const b=bandejaViva();
  let sube=null;
  const v=await abre({correo_bandeja:c=>c&&c.name==='lento.pdf'?new Promise(r=>{sube=()=>r(b.ruta(c))}):b.ruta(c),
    turno:()=>[{t:'pides',d:'mándale los planos a Luis'},PIDE_CORREO,FIN],
    permiso:()=>[{t:'accion',ve:'enviar correo · luis@prueba.test',ok:true,tema:'correo',bandeja:true},FIN]},{estado:CON_CORREO});
  await elige(v.ids.correoLleva,PLANO);
  await v.escribe('mándale los planos a Luis');
  const caja=v.ids.hablado.children.find(k=>k.className==='permiso');
  assert.deepEqual(caja.children.map(k=>k.tag+(k.className?'.'+k.className:'')),['p','pre','div.lleva','button','button']);
  const suya=caja.children[2], si=boton(caja,'hazlo');
  assert.deepEqual([tira(suya).rotulo,tira(suya).nombres,tira(suya).nota],['Tus adjuntos',[PLANO.name+' · 1 KB'],'Salen con este correo.']);
  assert.equal(si.disabled,false);
  // Lo que se pone o se quita aquí se ve también en el panel de correo: es la misma bandeja.
  await elige(suya,NOTAS);
  assert.deepEqual(tira(caja.children[2]).nombres,[PLANO.name+' · 1 KB','notas.txt · 1 KB']);
  assert.deepEqual(tira(v.ids.correoLleva).nombres,[PLANO.name+' · 1 KB','notas.txt · 1 KB']);
  await tira(caja.children[2]).quita(0).onclick();
  assert.deepEqual(tira(caja.children[2]).nombres,['notas.txt · 1 KB']);
  // Mientras sube un archivo, aprobar espera: lo que apruebas es lo que sale.
  const campo=tira(caja.children[2]).elige;
  campo.files=[{name:'lento.pdf',size:900,type:'application/pdf'}];campo.onchange();
  await espera();
  assert.equal(tira(caja.children[2]).sube,'subiendo un archivo…');
  assert.equal(si.disabled,true);
  await si.onclick();
  assert.equal(v.llamo('permiso').length,0,'se aprobó con un adjunto a medio subir');
  assert.match(v.ids.aviso.textContent,/Espera a que termine de subir/);
  sube();await espera();
  assert.equal(si.disabled,false);
  assert.deepEqual(tira(caja.children[2]).nombres,['notas.txt · 1 KB','lento.pdf · 1 KB']);
  // Aprobado: el correo se los lleva, y la ventana vuelve a mirar qué queda puesto.
  b.puestos.length=0;
  const miradas=v.llamo('correo_bandeja').length;
  await si.onclick();
  await espera();
  assert.deepEqual(v.llamo('permiso').at(-1)[1],{n:4,si:true});
  assert.deepEqual(v.llamo('correo_bandeja').slice(miradas).map(c=>c[1]),[{}]);
  assert.deepEqual(tira(v.ids.correoLleva).nombres,[]);
  assert.ok(!v.ids.hablado.children.includes(caja));
});

test('Un permiso que no es de un correo no lleva adjuntos, y sin adjuntos el correo lo dice',async()=>{
  const v=await abre({turno:()=>[{t:'permiso',n:1,ve:'ejecutar · dir',detalle:'dir'},PIDE_CORREO,FIN]},{estado:CON_CORREO});
  await v.escribe('haz dos cosas');
  const [orden,correo]=v.ids.hablado.children.filter(k=>k.className==='permiso');
  assert.ok(!orden.children.some(k=>k.className==='lleva'));
  const suya=correo.children.find(k=>k.className==='lleva');
  assert.deepEqual([tira(suya).nombres,tira(suya).pon.textContent,tira(suya).nota],[[],'Adjuntar archivos','Ninguno. Puedes adjuntar archivos antes de aprobar.']);
});

const suelto=(archivos,mas={})=>{
  const ev={prevenido:0,preventDefault(){ev.prevenido++},
    dataTransfer:{types:['Files'],dropEffect:'',files:archivos,
      items:archivos.map(a=>({kind:'file',getAsFile:()=>a.carpeta?null:a,webkitGetAsEntry:()=>({isDirectory:!!a.carpeta,name:a.name})}))},...mas};
  return ev;
};
test('Soltar archivos en el panel de correo los adjunta; en otro sitio no hacen nada, y nunca sacan a LIV de su ventana',async()=>{
  const b=bandejaViva();
  const v=await abre({correo_bandeja:b.ruta},{estado:CON_CORREO});
  // En el panel principal: no se adjunta, pero el navegador tampoco abre el archivo en lugar de LIV.
  let ev=suelto([PLANO]);
  v.pasa('dragover',ev);
  assert.deepEqual([ev.prevenido,ev.dataTransfer.dropEffect,v.caja.document.body.nombres.has('soltar')],[1,'none',false]);
  ev=suelto([PLANO]);
  v.pasa('drop',ev);await espera();
  assert.equal(ev.prevenido,1);
  assert.deepEqual(b.puestos,[]);
  assert.equal(v.ids.aviso.textContent,'Para adjuntar un archivo a un correo, suéltalo en el panel de Correo.');
  // En el panel de correo: se marca dónde caen, y al soltar, suben.
  v.caja.escena='correo';
  ev=suelto([PLANO]);
  v.pasa('dragover',ev);
  assert.deepEqual([ev.dataTransfer.dropEffect,v.caja.document.body.nombres.has('soltar')],['copy',true]);
  v.pasa('dragleave',{relatedTarget:null});
  assert.equal(v.caja.document.body.nombres.has('soltar'),false);
  ev=suelto([PLANO,{name:'Proyecto',carpeta:true},NOTAS]);
  v.pasa('drop',ev);await espera();
  assert.deepEqual(b.puestos.map(p=>p.nombre),[PLANO.name,'notas.txt']);
  assert.equal(v.ids.aviso.textContent,'Una carpeta no se puede adjuntar: comprímela en un ZIP y suelta el ZIP.');
  // Lo que se arrastra y no son archivos (un texto seleccionado) no es cosa de LIV.
  ev=suelto([],{});ev.dataTransfer.types=['text/plain'];
  v.pasa('dragover',ev);v.pasa('drop',ev);
  assert.equal(ev.prevenido,0);
});

test('Con un correo esperando tu clic, soltar archivos en cualquier parte los adjunta a ese correo',async()=>{
  const b=bandejaViva();
  const v=await abre({correo_bandeja:b.ruta,turno:()=>[PIDE_CORREO,FIN]},{estado:CON_CORREO});
  await v.escribe('escribe a Luis');
  v.pasa('drop',suelto([NOTAS]));await espera();
  assert.deepEqual(b.puestos.map(p=>p.nombre),['notas.txt']);
  const caja=v.ids.hablado.children.find(k=>k.className==='permiso');
  assert.deepEqual(tira(caja.children.find(k=>k.className==='lleva')).nombres,['notas.txt · 1 KB']);
});

test('Sin correo puesto, soltar un archivo dice qué falta y no sube nada',async()=>{
  const v=await abre();
  v.caja.escena='correo';
  const ev=suelto([PLANO]);
  v.pasa('drop',ev);await espera();
  assert.equal(ev.prevenido,1);
  assert.equal(v.llamo('correo_bandeja').length,0);
  assert.equal(v.ids.aviso.textContent,'Para adjuntar archivos, pon antes tu correo: botón «correo».');
});

test('Fluida: al agente de voz se le dice cómo se llama lo que adjuntas, al cambiar y al empezar; el correo aprobado vuelve a mirar',async()=>{
  const b=bandejaViva();
  const {v,a}=await fluida({correo_bandeja:b.ruta,
    fluida_mano:()=>({ok:true,ve:'enviar correo · luis@prueba.test',dice:'NO ESTÁ HECHO.',permiso:9,detalle:'Para: luis@prueba.test',tema:'correo',bandeja:true}),
    fluida_decide:()=>{b.puestos.length=0;return {ok:true,ve:'enviar correo · luis@prueba.test',dice:'Enviado.',hecho:true,tema:'correo',bandeja:true,nota:'[Nota de LIV: aprobado.]'}}},
    agentes(),CON_CORREO);
  // Puesto antes de hablar: se le cuenta al abrir la conversación, después de la nota de la hora.
  await elige(v.ids.correoLleva,PLANO);
  v.ids.mic.onclick();
  await espera();
  assert.equal(a.sesion.notas.length,2);
  assert.match(a.sesion.notas[1],/archivos para adjuntar al próximo correo: plano planta 2 — climatización\.pdf/);
  // Con la conversación abierta: cada cambio, una vez, y sin lo que el archivo dice.
  await elige(v.ids.correoLleva,NOTAS);
  assert.equal(a.sesion.notas.length,3);
  assert.match(a.sesion.notas[2],/climatización\.pdf, notas\.txt/);
  await tira(v.ids.correoLleva).quita(0).onclick();
  await tira(v.ids.correoLleva).quita(0).onclick();
  assert.equal(a.sesion.notas.at(-1),'[La persona ya no tiene archivos puestos para adjuntar.]');
  // El correo que el agente pide enviar enseña la bandeja y, aprobado, la ventana mira qué queda.
  await elige(v.ids.correoLleva,PLANO);
  await a.opciones.clientTools.abrir({para:'luis@prueba.test'});
  const caja=v.ids.hablado.children.find(k=>k.className==='permiso');
  assert.deepEqual(tira(caja.children.find(k=>k.className==='lleva')).nombres,[PLANO.name+' · 1 KB']);
  await boton(caja,'hazlo').onclick();
  await espera();
  assert.deepEqual(tira(v.ids.correoLleva).nombres,[]);
});

// ───── La imagen de la firma ────────────────────────────────────────
const FIRMA={ancho:640,alto:200,muestra:320,peso:'18 KB'};
const conFirma=firma=>({...ESTADO,correo:{...CON_CORREO.correo,firma}});
// Un navegador de mentira para rehacer la imagen: `mide` es lo que mide la que se elige; `pesa`, lo que
// pesaría cada intento (PNG y JPG) según el ancho al que se pinte; `hueca`, si tiene partes transparentes.
function lienzos(c,{mide=[1920,600],pesa=()=>({png:40000,jpg:30000}),hueca=false,rota=false}={}){
  const hechos=[];
  c.createImageBitmap=async archivo=>{if(rota)throw Error('no es una imagen');return {width:mide[0],height:mide[1],de:archivo}};
  const crea=c.document.createElement;
  c.document.createElement=tag=>{
    const e=crea(tag);
    if(tag!=='canvas')return e;
    e.getContext=()=>({drawImage:(...a)=>hechos.push(['pinta',a[3],a[4]]),
      getImageData:()=>({data:hueca?[0,0,0,0,9,9,9,255]:[9,9,9,255,9,9,9,255]})});
    e.toBlob=(listo,tipo,calidad)=>{
      const cual=tipo==='image/png'?'png':'jpg', cuanto=pesa(e.width)[cual];
      hechos.push([cual,e.width,e.height,calidad]);
      listo(cuanto?new Blob([new Uint8Array(cuanto)],{type:tipo}):null);
    };
    return e;
  };
  return hechos;
}
const cajaFirma=v=>{v.ids.correo.onclick();return v.ids.hablado.children.at(-1).children.find(k=>k.className==='firma')};
const eligeFirma=async(firma,archivo)=>{const campo=firma.children.find(k=>k.tag==='input');campo.files=[archivo];await campo.onchange();await espera()};

test('La caja del correo ofrece poner una imagen de firma: se rehace más pequeña, sube, y se ve con sus tallas',async()=>{
  let hechos, subida=null;
  const v=await abre({correo_firma:c=>{
      if(c instanceof Blob){subida=c;return conFirma(FIRMA)}
      if(c.ancho)return conFirma({...FIRMA,muestra:c.ancho});
      return conFirma(null);
    },correo_firma_ve:()=>new Blob(['PNG'],{type:'image/png'})},
    {estado:CON_CORREO,prepara:c=>{hechos=lienzos(c);c.URL={createObjectURL:b=>'blob:firma-'+b.size,revokeObjectURL:u=>hechos.push(['suelta',u])}}});
  let firma=cajaFirma(v);
  assert.match(firma.children[0].textContent,/^Firma: sin imagen\. Puedes poner una/);
  assert.deepEqual(firma.children.filter(k=>k.tag==='button').map(b=>b.textContent),['poner imagen de firma']);
  const campo=firma.children.find(k=>k.tag==='input');
  assert.deepEqual([campo.type,campo.hidden,campo.multiple],['file',true,undefined]);
  firma.children.find(k=>k.tag==='button').onclick();
  assert.equal(campo.clics,1);
  const foto={name:'logo.png',size:5*1024*1024,type:'image/png'};
  await eligeFirma(firma,foto);
  // Una imagen de 1920 de ancho se pinta a 960: viaja en cada correo. Sin transparencias, lo que menos pese.
  assert.deepEqual(hechos.filter(h=>h[0]!=='suelta'),[['pinta',960,300],['png',960,300,undefined],['jpg',960,300,.9]]);
  assert.deepEqual([subida.type,subida.size],['image/jpeg',30000]);
  assert.equal(v.cabeceras.filter(c=>c[0]==='correo_firma')[0][1]['Content-Type'],'application/octet-stream');
  // Ya puesta: se ve, dice a qué ancho va y ofrece las tallas que la imagen da de sí.
  assert.match(firma.children[0].textContent,/^Firma: esta imagen va al pie de cada correo que envío por ti, a 320 píxeles de ancho \(18 KB\)/);
  const [,img,tallas]=firma.children;
  assert.deepEqual([img.tag,img.alt,img.width,img.src],['img','Tu imagen de firma',320,'blob:firma-3']);
  assert.deepEqual(tallas.children.map(b=>[b.textContent,b.className,b.title]),
    [['pequeña','','160 píxeles de ancho'],['mediana','anchoactivo','320 píxeles de ancho'],['grande','','480 píxeles de ancho']]);
  assert.deepEqual(firma.children.filter(k=>k.tag==='button').map(b=>b.textContent),['cambiar la imagen','quitar la imagen']);
  await tallas.children[2].onclick();await espera();
  assert.deepEqual(v.llamo('correo_firma').at(-1)[1],{ancho:480});
  assert.equal(firma.children[1].width,480);
  assert.equal(firma.children[2].children[2].className,'anchoactivo');
  await boton(firma,'quitar la imagen').onclick();await espera();
  assert.deepEqual(v.llamo('correo_firma').at(-1)[1],{quita:true});
  assert.match(firma.children[0].textContent,/^Firma: sin imagen/);
  assert.ok(hechos.some(h=>h[0]==='suelta'),'la imagen que se enseñaba se suelta');
});

test('Una firma con transparencias va en PNG; si pesa demasiado se achica hasta que quepa, y si no hay manera se dice',async()=>{
  let hechos, subida=null;
  const rutas={correo_firma:c=>{subida=c;return conFirma(FIRMA)},correo_firma_ve:()=>new Blob(['x'])};
  let v=await abre(rutas,{estado:CON_CORREO,prepara:c=>{hechos=lienzos(c,{hueca:true,mide:[800,400],pesa:ancho=>({png:ancho>500?2*1024*1024:90000,jpg:1000})})}});
  let firma=cajaFirma(v);
  await eligeFirma(firma,{name:'firma.png',size:300000,type:'image/png'});
  // A 800 y a 600 el PNG pasa de 1 MB; a 450 cabe. Con transparencias no se prueba el JPG, que las pintaría de negro.
  assert.deepEqual(hechos.filter(h=>h[0]!=='pinta').map(h=>[h[0],h[1]]),[['png',800],['png',600],['png',450]]);
  assert.deepEqual([subida.type,subida.size],['image/png',90000]);
  subida=null;
  v=await abre(rutas,{estado:CON_CORREO,prepara:c=>{hechos=lienzos(c,{pesa:()=>({png:3*1024*1024,jpg:2*1024*1024})})}});
  firma=cajaFirma(v);
  await eligeFirma(firma,{name:'cartel.png',size:9000000,type:'image/png'});
  assert.equal(subida,null);
  assert.equal(firma.children[0].textContent,'No se ha puesto: No he podido dejar esa imagen en menos de 1 MB. Prueba con una más pequeña.');
  assert.equal(hechos.filter(h=>h[0]==='png').length,6,'lo intenta unas cuantas veces, no para siempre');
});

test('Un GIF pequeño pasa tal cual; lo que no es una imagen se dice, y lo que el PC rechaza también',async()=>{
  let hechos, subidas=[];
  const rutas={correo_firma:c=>{
    subidas.push(c);
    if(c.name==='rara.gif')throw Object.assign(Error('Esa imagen no vale de firma.'),{codigo:'FIRMA_TIPO'});
    return conFirma(FIRMA);
  },correo_firma_ve:()=>new Blob(['x'])};
  let v=await abre(rutas,{estado:CON_CORREO,prepara:c=>{hechos=lienzos(c)}});
  let firma=cajaFirma(v);
  const gif={name:'firma.gif',size:20000,type:'image/gif'};
  await eligeFirma(firma,gif);
  assert.deepEqual([subidas[0],hechos.length],[gif,0],'un GIF que se mueve no se repinta');
  await eligeFirma(firma,{name:'rara.gif',size:100,type:'image/gif'});
  assert.equal(firma.children[0].textContent,'No se ha puesto: Esa imagen no vale de firma.');
  assert.equal(firma.children[1].tag,'img','la que había sigue puesta');
  v=await abre(rutas,{estado:CON_CORREO,prepara:c=>{hechos=lienzos(c,{rota:true})}});
  firma=cajaFirma(v);
  subidas=[];
  await eligeFirma(firma,{name:'contrato.pdf',size:5000,type:'application/pdf'});
  assert.deepEqual(subidas,[]);
  assert.equal(firma.children[0].textContent,'No se ha puesto: Eso no es una imagen que pueda usar de firma. Vale un PNG o un JPG.');
});

test('Con una firma ya puesta, la caja la enseña al abrirse; una imagen pequeña no ofrece tallas que la estiren',async()=>{
  const v=await abre({correo_firma_ve:()=>new Blob(['12345'])},{estado:{correo:{...CON_CORREO.correo,firma:{ancho:200,alto:80,muestra:200,peso:'4 KB'}}},
    prepara:c=>{c.URL={createObjectURL:b=>'blob:firma-'+b.size,revokeObjectURL(){}}}});
  const firma=cajaFirma(v);
  await espera();
  assert.equal(v.llamo('correo_firma_ve').length,1);
  assert.deepEqual([firma.children[1].src,firma.children[1].width],['blob:firma-5',200]);
  assert.deepEqual(firma.children[2].children.map(b=>[b.textContent,b.title]),[['pequeña','160 píxeles de ancho']]);
});

// ───── La voz de LIV, puesta de fábrica ─────────────────────────────
const KATE={voz:'kate',nombre:'Kate',puesta:true,fuera:'',recargo:1};
const CON_KATE={...CON_PRO,voz:'kate',nombre:'Kate',casa:KATE};
const VOCES_KATE=[{id:'kate',nombre:'Kate',detalle:'la voz de LIV · mujer · en español'},...VOCES_PRO];
const notaCasa=caja=>caja.children.find(k=>k.className==='casanota');
const cajaDeVoz=async(pro,rutas={})=>{
  const v=await abre({voz_voces:()=>({voces:VOCES_KATE}),...rutas},{estado:{voz_pro:pro,velocidad:1}});
  v.ids.voz.onclick();
  await new Promise(r=>setTimeout(r,10));
  return {v,caja:v.ids.hablado.children[0]};
};
// Lo dicho en la conversación sobre la voz de LIV (la caja de la voz, que también está ahí, no cuenta).
const deLaCasa=v=>v.lineas().filter(l=>l[0]==='hace'&&/voz de LIV/.test(l[1]));

test('La voz de LIV viene puesta y sale la primera de la lista; sin nada que avisar, no avisa de nada',async()=>{
  const {v,caja}=await cajaDeVoz(CON_KATE);
  const lista=dentro(caja,'select').at(-1);
  assert.equal(lista.children[0].textContent,'Kate — la voz de LIV · mujer · en español');
  assert.equal(lista.value,'kate');
  assert.equal(notaCasa(caja).hidden,true);
  assert.equal(notaCasa(caja).textContent,'');
  // La nota de cómo habla sigue justo debajo de sus botones.
  const grupo=caja.children.find(k=>k.className==='tonos');
  assert.equal(caja.children[caja.children.indexOf(grupo)+1].className,'tononota');
  assert.equal(deLaCasa(v).length,0);
});

test('Un estado sin datos de la voz de LIV (un servidor de antes) no rompe la caja de la voz',async()=>{
  const {caja}=await cajaDeVoz({...CON_PRO});
  assert.equal(notaCasa(caja).hidden,true);
});

test('Si la voz de LIV gasta más créditos de lo normal, se dice en su caja',async()=>{
  const {caja}=await cajaDeVoz({...CON_KATE,casa:{...KATE,recargo:2.5}});
  assert.equal(notaCasa(caja).hidden,false);
  assert.match(notaCasa(caja).textContent,/^Esta voz gasta 2,5 veces los créditos normales/);
});

test('Con otra voz elegida, el recargo de la voz de LIV no se menciona',async()=>{
  const {caja}=await cajaDeVoz({...CON_PRO,casa:{...KATE,puesta:false,recargo:2.5}});
  assert.equal(notaCasa(caja).hidden,true);
});

test('Si la cuenta no puede usar la voz de LIV, su caja dice con cuál habla y por qué, sin repetirlo al abrir',async()=>{
  const fuera='Tu plan de ElevenLabs no permite esto.';
  const {v,caja}=await cajaDeVoz({...CON_PRO,casa:{...KATE,puesta:false,fuera}});
  assert.equal(notaCasa(caja).hidden,false);
  assert.equal(notaCasa(caja).textContent,'La voz de LIV (Kate) no se ha podido usar con tu cuenta de ElevenLabs y hablo con Valeria. '
    +'Motivo: Tu plan de ElevenLabs no permite esto. Si la eliges en la lista, la vuelvo a probar.');
  // Ya estaba así al abrir LIV: en la conversación no se dice cada vez.
  assert.equal(deLaCasa(v).length,0);
});

test('La voz de LIV deja de servir durante un turno: se dice una vez, con qué voz sigue y por qué',async()=>{
  let pro=CON_KATE;
  const v=await abre({estado:()=>({...ESTADO,voz_pro:pro}),turno:()=>[{t:'texto',d:'Hola.'},FIN]});
  assert.equal(deLaCasa(v).length,0);
  // Durante el turno, el servidor ha tenido que pasar a la voz de reserva.
  pro={...CON_PRO,casa:{...KATE,puesta:false,fuera:'Esa voz ya no está.'}};
  await v.escribe('hola');
  await espera();
  assert.deepEqual(deLaCasa(v),[['hace','No he podido usar la voz de LIV (Kate) con tu cuenta de ElevenLabs, y hablo con Valeria. '
    +'Motivo: Esa voz ya no está. La puedes volver a elegir en «Voz y oído».']]);
  await v.escribe('otra vez');
  await espera();
  assert.equal(deLaCasa(v).length,1,'lo repitió');
});

test('Mientras la voz de LIV funciona, tras un turno no se dice nada de ella',async()=>{
  const v=await abre({estado:()=>({...ESTADO,voz_pro:CON_KATE}),turno:()=>[{t:'texto',d:'Hola.'},FIN]});
  await v.escribe('hola');
  await espera();
  assert.equal(deLaCasa(v).length,0);
});

test('Fluida: si el agente no puede hablar con la voz de LIV, sigue con la de reserva y se dice',async()=>{
  let pro=CON_KATE;
  const a=agentes();
  const v=await abre({estado:()=>({...ESTADO,...FLUIDA,voz_pro:pro}),
    fluida_pase:()=>{
      pro={...CON_PRO,casa:{...KATE,puesta:false,fuera:'tts.voice_id: Voice is not available.'}};
      return {...PASE,voz_cambio:true};
    }},{prepara:c=>{c.ElevenLabsAgents=a.lib}});
  const antes=v.llamo('estado').length;
  v.ids.mic.onclick();
  await espera();
  assert.equal(a.abiertas.length,1,'no abrió la conversación');
  assert.equal(v.llamo('estado').length,antes+1,'no volvió a mirar con qué voz habla');
  assert.deepEqual(deLaCasa(v).map(l=>l[1]),['No he podido usar la voz de LIV (Kate) con tu cuenta de ElevenLabs, y hablo con Valeria. '
    +'Motivo: tts.voice_id: Voice is not available. La puedes volver a elegir en «Voz y oído».']);
});

test('Fluida: con la voz de LIV funcionando, abrir la conversación no vuelve a pedir el estado',async()=>{
  const a=agentes();
  const v=await abre({estado:()=>({...ESTADO,...FLUIDA,voz_pro:CON_KATE}),fluida_pase:()=>PASE},{prepara:c=>{c.ElevenLabsAgents=a.lib}});
  const antes=v.llamo('estado').length;
  v.ids.mic.onclick();
  await espera();
  assert.equal(a.abiertas.length,1);
  assert.equal(v.llamo('estado').length,antes);
  assert.equal(deLaCasa(v).length,0);
});

// ───── Grabar una reunión ─────
const late=async v=>{const r=v.relojes.find(([fn])=>/late/.test(fn.name||String(fn)));await r[0]();await new Promise(s=>setTimeout(s,10))};
test('Mientras graba una reunión no abre conversación, ni con la tecla, y lo dice',async()=>{
  const v=await abre();
  await v.manos().graba({titulo:'Obra',proyecto:0,pc:false});
  assert.deepEqual(v.pedidas,[['empieza',{titulo:'Obra',proyecto:0,pc:false}]]);
  assert.equal(v.ids.grabando.hidden,false);
  assert.match(v.ids.estado.textContent,/grabando la reunión/);
  await v.ids.mic.onclick();
  assert.equal(v.ver().viva,false);
  assert.match(v.ids.aviso.textContent,/hasta que la termines no escucho/);
});

test('Mientras graba se le puede escribir, y contesta por escrito: su voz no sale en la grabación',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Mañana a las diez.'},{t:'voz',n:1},FIN]});
  await v.manos().graba({});
  await v.escribe('¿A qué hora es la visita?');
  await new Promise(r=>setTimeout(r,30));
  assert.ok(v.lineas().some(([,t])=>/Mañana a las diez/.test(t)));
  assert.deepEqual([v.llamo('di').length,v.llamo('voz_linea').length,v.dichoSistema],[0,0,[]]);
});

test('«Terminar» desde cualquier panel cierra la grabación, y vuelve a estar en espera',async()=>{
  const v=await abre();
  await v.manos().graba({});
  v.caja.grabacion.cambia({id:1,titulo:'x',segundos:3725});
  assert.equal(v.ids.grabandoReloj.textContent,'1:02:05');
  v.ids.grabandoVer.onclick();
  assert.deepEqual(v.escena('pon').at(-1),'reuniones');
  await v.ids.grabandoFin.onclick();
  assert.equal(v.ids.grabando.hidden,true);
  assert.match(v.ids.estado.textContent,/en espera/);
});

test('Lo que se corta al grabar se avisa, sin códigos',async()=>{
  const v=await abre();
  v.caja.grabacion.fin({id:1,guardada:true,porque:'Se ha desconectado el micrófono. He guardado lo grabado. [X_Y]',faltan:0});
  assert.equal(v.ids.aviso.textContent,'Se ha desconectado el micrófono. He guardado lo grabado.');
  v.caja.grabacion.fin({id:1,guardada:true,porque:'',faltan:2});
  assert.match(v.ids.aviso.textContent,/faltan los últimos segundos/);
});

test('Cada trozo grabado va como sonido, con su reunión y su número',async()=>{
  const v=await abre({reunion_audio:()=>({partes:3,bytes:9})});
  await v.caja.grabacion.trozo(7,2,new Blob(['xx']));
  const [,cabeza]=v.cabeceras.find(c=>c[0]==='reunion_audio');
  assert.deepEqual([cabeza['X-Reunion'],cabeza['X-Parte'],cabeza['Content-Type']],['7','2','application/octet-stream']);
});

test('Pedida por voz, empieza cuando LIV acaba de decirlo; y pedida para cerrar, cierra',async()=>{
  let graba={empieza:true,titulo:'Obra',proyecto:4};
  const v=await abre({pulso:()=>{const g=graba;graba=null;return {llamada:false,avisos:[],graba:g}}});
  await late(v);
  assert.deepEqual(v.pedidas,[],'aún puede estar hablando');
  await new Promise(r=>setTimeout(r,1700));
  assert.deepEqual(v.pedidas,[['empieza',{titulo:'Obra',proyecto:4}]]);
  assert.equal(v.escena('pon').at(-1),'reuniones');
  graba={termina:1};
  await late(v);
  assert.equal(v.pedidas.at(-1)[0],'termina');
});

test('Cuando un acta está lista, se dice y se vuelve a mirar el gasto; grabando otra, se queda en la pantalla',async()=>{
  const nueva=()=>({llamada:false,avisos:[],novedades:[{clase:'reunion',titulo:'Obra',texto:'Ya está el acta de «Obra».'}]});
  const v=await abre({pulso:nueva});
  const antes=v.llamo('estado').length;
  await late(v);
  assert.ok(v.lineas().some(([,t])=>/reunión · Obra/.test(t)));
  assert.ok(v.lineas().some(([,t])=>/Ya está el acta/.test(t)));
  assert.equal(v.llamo('estado').length,antes+1);
  const w=await abre({pulso:nueva});
  await w.manos().graba({});
  await late(w);
  await new Promise(r=>setTimeout(r,20));
  assert.ok(w.lineas().some(([,t])=>/Ya está el acta/.test(t)));
  assert.deepEqual([w.llamo('di').length,w.llamo('voz_linea').length,w.dichoSistema],[0,0,[]]);
});

test('«Preparar correo» deja el Word puesto y el correo empezado: a quién va lo dice la persona',async()=>{
  const puesto=LLEVA([{k:1,nombre:'Acta Obra.docx',pesa:'20 KB'}]);
  const v=await abre({reunion:()=>({bandeja:puesto}),correo_bandeja:()=>puesto});
  await v.manos().actaCorreo(3,'Obra');
  assert.deepEqual(v.llamo('reunion').map(c=>c[1]),[{correo:3}]);
  assert.equal(v.escena('pon').at(-1),'correo');
  assert.equal(v.ids.dicho.value,'Mándale el acta de «Obra» a ');
  assert.equal(v.llamo('turno').length,0,'no se manda nada solo');
});
