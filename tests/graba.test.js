'use strict';
// node --test tests/graba.test.js
// La grabación de verdad (ui/graba.js) con un micrófono, un grabador y un servidor fingidos. Lo que se
// vigila: que ningún trozo se pierde ni llega desordenado, que un permiso negado no deja una reunión
// vacía, que si algo se corta se guarda lo que hay, y que al acabar el micrófono queda cerrado.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

const guion=fs.readFileSync(path.join(__dirname,'../ui/graba.js'),'utf8');
const plano=x=>JSON.parse(JSON.stringify(x));
const error=(codigo,texto='No.')=>Object.assign(Error(texto),{codigo});

class Pista{constructor(){this.parada=false}stop(){this.parada=true}}
class Flujo{constructor(audio=1){this.pistas=Array.from({length:audio},()=>new Pista())}getTracks(){return this.pistas}getAudioTracks(){return this.pistas}}

function abre({trozo=async()=>({}),reunion,micro,pantalla,clases=['audio/webm;codecs=opus'],sinWake=false}={}){
  const pedido=[], trozos=[], cambios=[], fines=[], relojes=[], oye={}, vistos={}, espera=[];
  let ahora=0;
  const caja={
    performance:{now:()=>ahora},Float32Array,Math,Object,Array,String,Number,Promise,Error,JSON,console,
    // Las esperas entre intentos se cumplen enseguida, pero se apuntan: así la prueba no tarda.
    setTimeout:(fn,ms)=>{espera.push(ms);return setTimeout(fn,ms>=20000?40:0)},clearTimeout,
    setInterval:(fn,ms)=>{relojes.push(fn);return relojes.length},clearInterval:n=>{relojes[n-1]=()=>{}},
    navigator:{mediaDevices:{
      getUserMedia:async o=>{vistos.pide=plano(o);if(micro instanceof Error)throw micro;return vistos.mic=micro||new Flujo()},
      getDisplayMedia:async o=>{vistos.pantalla=plano(o);if(pantalla instanceof Error)throw pantalla;return vistos.pc=pantalla||new Flujo()}},
      ...(sinWake?{}:{wakeLock:{request:async()=>vistos.despierta={release:async()=>{vistos.suelta=true}}}})},
  };
  caja.AudioContext=class{
    constructor(){vistos.fuentes=[];vistos.contexto=this}
    createAnalyser(){return {fftSize:0,getFloatTimeDomainData:d=>d.fill(.1)}}
    createMediaStreamDestination(){return {stream:'mezcla'}}
    createMediaStreamSource(f){vistos.fuentes.push(f);return {connect(){}}}
    async close(){this.cerrado=true}
  };
  caja.MediaRecorder=class{
    static isTypeSupported(c){return clases.includes(c)}
    constructor(flujo,o){vistos.graba=this;this.flujo=flujo;this.mimeType=(o&&o.mimeType)||'';this.opciones=plano(o);this.state='inactive'}
    start(ms){this.cada=ms;this.state='recording'}
    da(texto){this.ondataavailable&&this.ondataavailable({data:{size:texto.length,texto}})}
    stop(){this.state='inactive';this.da('último');this.onstop()}      // el de verdad da su último trozo y luego avisa
  };
  caja.addEventListener=(que,fn)=>{oye[que]=fn};
  caja.window=caja;
  vm.createContext(caja);
  vm.runInContext(guion+'\n;this.G=LivGraba;',caja);
  const G=caja.G;
  G.conecta({
    reunion:async c=>{pedido.push(plano(c));if(reunion)return reunion(c);return {id:7,ficha:{titulo:'Obra'}}},
    trozo:async(n,parte,datos)=>{await trozo(n,parte,datos);trozos.push([n,parte,datos.texto||datos])},
    cambia:e=>cambios.push(e&&plano(e)),fin:f=>fines.push(plano(f)),
  });
  const quieto=async()=>{for(let i=0;i<12;i++)await new Promise(r=>setTimeout(r,2))};
  return {G,pedido,trozos,cambios,fines,vistos,oye,quieto,espera,pasa:s=>{ahora+=s*1000},late:()=>relojes.forEach(f=>f())};
}

test('Graba el micrófono sin recortar lo que se oye lejos, y manda cada trozo en su orden',async()=>{
  const v=abre();
  const d=await v.G.empieza({titulo:'Obra',proyecto:3});
  assert.equal(d.id,7);
  assert.deepEqual(v.pedido,[{empieza:{titulo:'Obra',proyecto:3,tipo:'audio/webm;codecs=opus'}}]);
  assert.deepEqual(v.vistos.pide.audio,{channelCount:1,echoCancellation:false,noiseSuppression:false,autoGainControl:true});
  assert.equal(v.vistos.graba.cada,5000,'lo grabado sale del aire cada pocos segundos');
  for(const t of ['a','b','c'])v.vistos.graba.da(t);
  await v.quieto();
  assert.deepEqual(v.trozos,[[7,0,'a'],[7,1,'b'],[7,2,'c']]);
  v.pasa(95);
  const e=v.G.estado();
  assert.deepEqual([e.id,e.titulo,e.segundos,e.pc,e.espera],[7,'Obra',95,false,0]);
  assert.ok(e.nivel>.6&&e.nivel<=1);
});

test('Al terminar llega también lo último, se suelta el micrófono y se dice cuánto ha durado',async()=>{
  const v=abre();
  await v.G.empieza({});
  v.vistos.graba.da('a');
  v.pasa(61.2);
  await v.G.termina();
  assert.deepEqual(v.trozos.map(t=>t[2]),['a','último']);
  assert.deepEqual(v.pedido.at(-1),{termina:7,dura:61});
  assert.ok(v.vistos.mic.pistas[0].parada&&v.vistos.contexto.cerrado&&v.vistos.suelta);
  assert.equal(v.G.estado(),null);
  assert.equal(v.cambios.at(-1),null);
  assert.deepEqual(v.fines,[{id:7,guardada:true,porque:'',faltan:0}]);
  assert.equal(await v.G.termina(),null,'terminar dos veces no hace nada');
});

test('Dos clics en «Terminar» cierran una vez',async()=>{
  const v=abre();
  await v.G.empieza({});
  await Promise.all([v.G.termina(),v.G.termina()]);
  assert.equal(v.pedido.filter(p=>p.termina).length,1);
  assert.equal(v.fines.length,1);
});

test('Si LIV no contesta, el trozo se vuelve a mandar: ni se pierde ni se salta',async()=>{
  let cae=3;
  const v=abre({trozo:async()=>{if(cae-->0)throw Error('Failed to fetch')}});
  await v.G.empieza({});
  v.vistos.graba.da('a');v.vistos.graba.da('b');
  await v.quieto();
  assert.deepEqual(v.trozos,[[7,0,'a'],[7,1,'b']]);
  assert.deepEqual(v.espera.filter(ms=>ms>=400),[400,1500,4000]);
});

test('Si LIV no vuelve, al terminar se avisa de lo que falta y el micrófono no se queda abierto',async()=>{
  const v=abre({trozo:async()=>{throw Error('Failed to fetch')},reunion:async c=>{if(c.termina)throw Error('No contesta.');return {id:7,ficha:{titulo:'x'}}}});
  await v.G.empieza({});
  v.vistos.graba.da('a');
  await v.G.termina();
  assert.deepEqual(v.fines,[{id:7,guardada:false,porque:'No contesta.',faltan:2}]);
  assert.ok(v.vistos.mic.pistas[0].parada);
});

test('Si LIV ya cerró esa grabación, se deja de grabar y se dice',async()=>{
  const v=abre({trozo:async()=>{throw error('REUNION_CERRADA')}});
  await v.G.empieza({});
  v.vistos.graba.da('a');
  await v.quieto();
  v.late();
  await v.quieto();
  assert.equal(v.G.activa(),false);
  assert.match(v.fines[0].porque,/había cerrado ya/);
});

test('Al llegar al tope termina sola y guarda',async()=>{
  const v=abre();
  await v.G.empieza({});
  v.pasa(6*3600+1);
  v.late();
  await v.quieto();
  assert.deepEqual(v.pedido.at(-1),{termina:7,dura:21601});
  assert.match(v.fines[0].porque,/seis horas/);
});

test('Si se desconecta el micrófono, se guarda lo grabado hasta ahí',async()=>{
  const v=abre();
  await v.G.empieza({});
  v.vistos.graba.da('a');
  v.vistos.mic.pistas[0].onended();
  await v.quieto();
  assert.equal(v.pedido.filter(p=>p.termina===7).length,1);
  assert.match(v.fines[0].porque,/desconectado el micrófono/);
});

test('Sin permiso para el micrófono se dice qué hacer, y no queda ninguna reunión vacía',async()=>{
  const v=abre({micro:Object.assign(Error('denied'),{name:'NotAllowedError'})});
  await assert.rejects(v.G.empieza({}),/Permite el micrófono en Windows/);
  assert.deepEqual(v.pedido,[]);
  assert.equal(v.G.activa(),false,'se puede volver a intentar');
});

test('Si LIV no deja empezar, el micrófono se suelta',async()=>{
  const v=abre({reunion:async()=>{throw error('REUNION_GRABANDO','Ya se está grabando otra.')}});
  await assert.rejects(v.G.empieza({}),/otra/);
  assert.ok(v.vistos.mic.pistas[0].parada&&v.vistos.contexto.cerrado);
  assert.equal(v.G.activa(),false);
});

test('Una videollamada graba también el sonido del PC, y entonces sí quita el eco',async()=>{
  const v=abre();
  await v.G.empieza({pc:true});
  assert.equal(v.vistos.pantalla.systemAudio,'include');
  assert.equal(v.vistos.pide.audio.echoCancellation,true);
  assert.deepEqual([v.vistos.fuentes.length,v.G.estado().pc],[2,true]);
  await v.G.termina();
  assert.ok(v.vistos.pc.pistas[0].parada,'deja de compartirse la pantalla');
});

test('Si no se comparte el sonido del PC no se graba media reunión: se dice qué marcar',async()=>{
  const mudo=new Flujo(0), v=abre({pantalla:mudo});
  mudo.pistas=[new Pista()];mudo.getAudioTracks=()=>[];
  await assert.rejects(v.G.empieza({pc:true}),/audio del sistema/);
  assert.ok(mudo.pistas[0].parada);
  assert.deepEqual([v.pedido,v.vistos.pide],[[],undefined],'ni reunión ni micrófono');
  const w=abre({pantalla:Error('cancelado')});
  await assert.rejects(w.G.empieza({pc:true}),/Sin permiso para el sonido/);
});

test('Descartar no guarda nada: ni lo que estaba en camino',async()=>{
  const v=abre();
  await v.G.empieza({});
  await v.G.descarta();
  assert.deepEqual(v.pedido.at(-1),{quita:7});
  assert.deepEqual([v.trozos,v.fines,v.G.estado()],[[],[],null]);
  assert.ok(v.vistos.mic.pistas[0].parada);
});

test('No se graban dos a la vez, y cerrar la ventana a medias pregunta',async()=>{
  const v=abre({sinWake:true});
  let parado=0;
  v.oye.beforeunload({preventDefault:()=>parado++});
  assert.equal(parado,0,'sin grabar, se cierra sin preguntar');
  await v.G.empieza({});
  await assert.rejects(v.G.empieza({}),/Ya se está grabando/);
  v.oye.beforeunload({preventDefault:()=>parado++});
  assert.equal(parado,1);
});

test('Un navegador que solo sabe grabar en mp4 graba en mp4',async()=>{
  const v=abre({clases:['audio/mp4']});
  await v.G.empieza({});
  assert.equal(v.pedido[0].empieza.tipo,'audio/mp4');
});

// ───── Traer un audio ─────
const archivo=(nombre,pesa)=>({name:nombre,size:pesa,slice:(a,b)=>({size:Math.min(b,pesa)-a,texto:a+'-'+Math.min(b,pesa)})});
const MB=1024*1024;
test('Un audio del móvil sube a trozos, en orden, contando por dónde va',async()=>{
  const v=abre(), va=[];
  await v.G.trae(archivo('Obra.m4a',9*MB),4,x=>va.push(Math.round(100*x)));
  assert.deepEqual(v.pedido,[{sube:{nombre:'Obra.m4a',pesa:9*MB,proyecto:4}},{termina:7}]);
  assert.deepEqual(v.trozos,[[7,0,'0-'+4*MB],[7,1,4*MB+'-'+8*MB],[7,2,8*MB+'-'+9*MB]]);
  assert.deepEqual(va,[44,89,100]);
});

test('Si el audio no entra entero, no queda a medias',async()=>{
  const v=abre({trozo:async(n,parte)=>{if(parte===1)throw error('REUNION_DISCO','No cabe.')}});
  await assert.rejects(v.G.trae(archivo('x.mp3',9*MB)),/No cabe/);
  assert.deepEqual(v.pedido.at(-1),{quita:7});
  const w=abre({reunion:async()=>{throw error('REUNION_FORMATO','Ese archivo no es un audio.')}});
  await assert.rejects(w.G.trae(archivo('x.zip',10)),/no es un audio/);
  assert.deepEqual(w.trozos,[]);
});
