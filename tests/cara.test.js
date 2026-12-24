'use strict';
// node --test tests/cara.test.js
// La cara de verdad (ui/cara.js) con un lienzo fingido y un reloj que la prueba mueve.
// Lo que se vigila es la boca: que se abre del todo con una voz floja, que cierra en
// las pausas, que articula varias veces por segundo, que no depende de los hercios
// de la pantalla, y que no se mueve cuando la que suena no es ella. Y se prueba con la
// voz de ALPHA medida de verdad (tests/datos/voz-medidas.json), no solo con ondas de libro.
// Hubo una versión en que una voz normal no pasaba de la boca entreabierta, que apenas
// se distingue de la cerrada: «ya no mueve los labios». Ninguna prueba miraba la cara.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

const codigo=fs.readFileSync(path.join(__dirname,'../ui/cara.js'),'utf8');

function abre({tonos,punto,conLista}={}){
  const dibujos=[], pintados=[], lista={hijos:[],replaceChildren(...k){this.hijos=k}};                               // cada trozo de imagen que se pinta, con su transparencia
  const todo=()=>new Proxy(function(){},{get:(_,k)=>k===Symbol.toPrimitive?()=>0:todo(),apply:()=>todo(),set:()=>true});
  const lienzoDe=()=>{
    const c={width:720,height:880,addEventListener(){}};
    const g={globalAlpha:1,lienzo:c,
      drawImage(...a){if(a.length===9)dibujos.push({de:a[0],y:a[2],alfa:g.globalAlpha})},
      getImageData:(x,y,w,h)=>({data:new Uint8ClampedArray(punto||4),width:w,height:h}),
      putImageData(px){pintados.push([...px.data])},
      createLinearGradient:()=>todo(),createRadialGradient:()=>todo()};
    const pincel=new Proxy(g,{get:(o,k)=>k in o?o[k]:()=>{},set:(o,k,v)=>{o[k]=v;return true}});
    c.getContext=tipo=>tipo==='2d'?pincel:null;   // sin WebGL: la cara de frente
    return c;
  };
  const reloj={t:1000,cuadro:null,azar:7};
  const caja={
    document:{getElementById:id=>id==='nucleo'?lienzoDe():id==='lecturas'&&conLista?lista:null,createElement:()=>lienzoDe(),documentElement:{}},
    Image:class{set src(v){queueMicrotask(()=>this.onload&&this.onload())}},
    requestAnimationFrame:fn=>{reloj.cuadro=fn},
    performance:{now:()=>reloj.t},
    addEventListener(){},queueMicrotask,
  };
  // Los tonos del retrato los pone la hoja de estilos: aquí, lo que la prueba diga.
  if(tonos!==undefined)caja.getComputedStyle=()=>({getPropertyValue:nombre=>nombre==='--retrato'?tonos:''});
  vm.createContext(caja);
  // Un azar que se repite: la prueba mide lo mismo cada vez.
  caja.azar=()=>{reloj.azar=(reloj.azar*1103515245+12345)%2147483648;return reloj.azar/2147483648};
  vm.runInContext('Math.random=azar;'+codigo+';this.AlphaCara=AlphaCara;',caja);
  const cara=caja.AlphaCara;
  // Pasa `ms` de tiempo a tantos cuadros por segundo; `nivel(t)` es lo que suena en cada cuadro.
  const corre=(ms,hz,nivel)=>{
    const serie=[], paso=1000/hz;
    for(let pasado=0;pasado<ms;pasado+=paso){
      reloj.t+=paso;
      if(nivel)cara.voz(nivel(pasado/1000));
      dibujos.length=0;
      reloj.cuadro();
      serie.push({t:pasado/1000,boca:cara.boca(),capas:dibujos.filter(d=>Math.abs(d.y-.63*880)<1).map(d=>d.alfa)});
    }
    return serie;
  };
  return {cara,corre,pintados,lista};
}
const lista=async()=>{const c=abre();await new Promise(r=>setTimeout(r,5));return c};
// Cuántas veces abre y cierra: sube de .45 y vuelve a bajar de .2.
function aperturas(serie){
  let n=0, arriba=false;
  for(const {boca} of serie){if(!arriba&&boca>.45){arriba=true;n++}else if(arriba&&boca<.2)arriba=false}
  return n;
}
const parte=(serie,cumple)=>serie.filter(s=>cumple(s.boca)).length/serie.length;
const maximo=serie=>Math.max(...serie.map(s=>s.boca));

test('Con una voz floja y sin sílabas (la voz del navegador, o el nivel suavizado de ElevenLabs), la boca articula y llega a abrirse del todo',async()=>{
  for(const nivel of [.12,.3,.7]){
    const {cara,corre}=await lista();
    cara.estado('habla');
    const serie=corre(4000,60,()=>nivel);
    assert.ok(maximo(serie)>.85,`con ${nivel} llega a abrirse: ${maximo(serie).toFixed(2)}`);
    const porSegundo=aperturas(serie)/4;
    assert.ok(porSegundo>=2.5&&porSegundo<=7,`abre y cierra a ritmo de sílabas: ${porSegundo}/s`);
    assert.ok(parte(serie,b=>b<.15)>.15,'cierra entre sílabas');
    assert.ok(parte(serie,b=>b>.5)>.15,'y pasa un buen rato abierta');
    // Lo que se pinta: la boca abierta (la segunda capa) llega a verse entera, no solo la entreabierta.
    assert.ok(Math.max(...serie.map(s=>s.capas[1]||0))>=1,'la imagen de la boca abierta llega a pintarse del todo');
  }
});

// La voz de muestra de ALPHA, tal como la mide la ventana al sonar un archivo: una lectura cada 33 ms.
const MEDIDAS=JSON.parse(fs.readFileSync(path.join(__dirname,'datos/voz-medidas.json'),'utf8'));
const leida=MEDIDAS.archivo.serie, cada=MEDIDAS.archivo.cada;
const nivelReal=(gana=1)=>t=>Math.min(1,(leida[Math.floor(t/cada)]||0)*gana);
const suena=t=>{const i=Math.floor(t/cada);return Math.max(leida[i-1]||0,leida[i]||0,leida[i+1]||0)>.06};

test('Con la voz de ALPHA de verdad, la boca articula mientras suena y está cerrada en cada silencio, suene fuerte o floja',async()=>{
  for(const [gana,hz] of [[1,60],[1,30],[.12,60]]){
    const {cara,corre}=await lista();
    cara.estado('habla');
    const serie=corre(10400,hz,nivelReal(gana));
    const hablando=serie.filter(s=>suena(s.t)), callada=serie.filter(s=>!suena(s.t)&&!suena(s.t-.15));
    assert.ok(hablando.length>hz*5&&callada.length>hz*1.5,'la muestra tiene de las dos cosas');
    const porSegundo=aperturas(hablando)/(hablando.length/hz);
    const caso=`a ${hz} Hz con la voz por ${gana}`;
    assert.ok(porSegundo>=2.5&&porSegundo<=6,`${caso}: abre y cierra a ritmo de habla: ${porSegundo.toFixed(1)}/s`);
    assert.ok(maximo(hablando)>.85,`${caso}: llega a abrirse del todo`);
    assert.ok(parte(hablando,b=>b>.5)>.2,`${caso}: pasa un buen rato abierta: ${parte(hablando,b=>b>.5).toFixed(2)}`);
    assert.ok(parte(callada,b=>b>.3)<.03,`${caso}: en los silencios, cerrada: ${parte(callada,b=>b>.3).toFixed(2)}`);
    // Y no se queda cerrada mientras suena: lo más largo, menos de medio segundo.
    let larga=0, racha=0;
    for(const s of hablando){racha=s.boca<.15?racha+1:0;larga=Math.max(larga,racha)}
    assert.ok(larga/hz<.5,`${caso}: el rato más largo cerrada mientras suena: ${(larga/hz*1000).toFixed(0)} ms`);
  }
});

test('La boca abre cuando vuelve el sonido: tras una pausa no espera a que le toque',async()=>{
  const {cara,corre}=await lista();
  cara.estado('habla');
  const voz=t=>t%1<.6?.5:0;                             // 600 ms de voz, 400 ms de silencio
  const serie=corre(8000,60,voz).filter(s=>s.t>1);
  for(let vuelta=1;vuelta<7;vuelta++){
    const pausa=serie.filter(s=>s.t>vuelta+.75&&s.t<vuelta+.98);
    const arranque=serie.filter(s=>s.t>vuelta+1&&s.t<vuelta+1.13);
    assert.ok(Math.max(...pausa.map(s=>s.boca))<.05,`vuelta ${vuelta}: al final de la pausa, cerrada`);
    assert.ok(Math.max(...arranque.map(s=>s.boca))>.4,`vuelta ${vuelta}: a los 130 ms de volver la voz ya abre: ${Math.max(...arranque.map(s=>s.boca)).toFixed(2)}`);
  }
});

test('La boca va con el tiempo y no con los hercios: a 30, 60 y 144 cuadros por segundo articula igual',async()=>{
  const ritmos=[];
  for(const hz of [30,60,144]){
    const {cara,corre}=await lista();
    cara.estado('habla');
    const serie=corre(6000,hz,()=>.4);
    ritmos.push(aperturas(serie)/6);
    assert.ok(maximo(serie)>.85,`a ${hz} Hz llega a abrirse`);
  }
  assert.ok(Math.max(...ritmos)-Math.min(...ritmos)<1.6,'el mismo ritmo en cualquier pantalla: '+ritmos.map(r=>r.toFixed(1)));
});

test('Si no es ella la que habla, la boca no se mueve; y al callar se cierra enseguida',async()=>{
  const {cara,corre}=await lista();
  for(const fase of ['oye','piensa','espera']){
    cara.estado(fase);
    const serie=corre(1500,60,t=>.3+.6*Math.abs(Math.sin(9*t)));
    assert.ok(maximo(serie.slice(20))<.02,`${fase}: con ruido fuerte la boca sigue cerrada`);
  }
  cara.estado('habla');
  corre(1500,60,()=>.5);
  const calla=corre(400,60,()=>0);
  assert.ok(calla.at(-1).boca<.03,'calla y cierra: '+calla.at(-1).boca.toFixed(3));
  assert.ok(calla[15].boca<.2,'en un cuarto de segundo ya está casi cerrada');
  cara.estado('habla');
  const otra=corre(1500,60,()=>.5);
  cara.estado('oye');                                   // le cortan la palabra con la boca abierta
  const cortada=corre(300,60,()=>.5);
  assert.ok(maximo(otra)>.85&&cortada.at(-1).boca<.05,'deja de hablar y cierra aunque siga sonando algo');
});

test('Un susurro tras una voz fuerte también abre la boca, y un silencio con algo de ruido de fondo no',async()=>{
  const {cara,corre}=await lista();
  cara.estado('habla');
  corre(2000,60,()=>.9);
  // Lo más alto reciente baja despacio: el susurro tarda unos segundos en abrirla del todo, pero la abre.
  const susurro=corre(9000,60,()=>.14).filter(s=>s.t>6);
  assert.ok(maximo(susurro)>.7,'el susurro acaba abriéndola: '+maximo(susurro).toFixed(2));
  const {cara:otra,corre:corre2}=await lista();
  otra.estado('habla');
  const fondo=corre2(3000,60,()=>.006);
  assert.ok(maximo(fondo)<.05,'un fondo muy bajo no es voz: '+maximo(fondo).toFixed(2));
});

// ───── Los tonos del retrato y lo que se lee junto a ella ─────
// El retrato ya no es un holograma azul: cada punto conserva su claridad y toma el color
// que le toca entre la sombra y la luz, y esos colores los pone la hoja de estilos.
const espera=()=>new Promise(r=>setTimeout(r,5));

test('Sin hoja de estilos, el retrato toma los tonos de serie: lo oscuro es el fondo de la ventana y lo claro, la luz',async()=>{
  const negro=abre();await espera();
  assert.equal(negro.pintados.length,6,'las cinco fotos y el velo de la silueta');
  for(const p of negro.pintados.slice(0,5))assert.deepEqual(p,[0x15,0x11,0x0e,0],'las cinco fotos pasan por la misma tabla');
  // El velo: fuera de la silueta (negro) tapa del todo con el color del fondo; dentro (blanco), nada.
  assert.deepEqual(negro.pintados[5],[0x15,0x11,0x0e,255]);
  const blanco=abre({punto:[255,255,255,255]});await espera();
  assert.deepEqual(blanco.pintados[0],[0xfc,0xee,0xde,255]);
  assert.equal(blanco.pintados[5][3],0);
});

test('Los tonos los pone la hoja de estilos: con otros colores, el retrato cambia con la ventana',async()=>{
  const TONOS='#001020 0, #808080 .5, #ffffff 1';
  const sombra=abre({tonos:TONOS,punto:[0,0,0,255]});await espera();
  assert.deepEqual(sombra.pintados[0],[0x00,0x10,0x20,255]);
  const luz=abre({tonos:TONOS,punto:[255,255,255,255]});await espera();
  assert.deepEqual(luz.pintados[0],[255,255,255,255]);
  // A media claridad, el color de en medio: gris, sea cual sea el color que traía la foto.
  const medio=abre({tonos:TONOS,punto:[20,150,255,255]});await espera();
  const [r,g,b]=medio.pintados[0];
  assert.ok(r===g&&g===b&&r>110&&r<150,'un azul de claridad media queda gris medio: '+[r,g,b]);
});

test('Si la hoja de estilos no da tonos que valgan, se quedan los de serie',async()=>{
  for(const malo of ['','none','#ff0000 1','rojo 0, azul 1']){
    const v=abre({tonos:malo,punto:[255,255,255,255]});await espera();
    assert.deepEqual(v.pintados[0],[0xfc,0xee,0xde,255],JSON.stringify(malo));
  }
});

test('Con qué piensa, oye y habla se escribe junto a ella; el equipo no, y sin sitio donde escribirlo no rompe',async()=>{
  const v=abre({conLista:true});await espera();
  v.cara.lecturas([{t:'cerebro',v:'Haiku'},{t:'oído',v:'en línea'},{t:'equipo',v:'un PC cualquiera'}]);
  assert.deepEqual(v.lista.hijos.map(h=>h.textContent),['cerebro · Haiku','oído · en línea']);
  v.cara.lecturas(null);
  assert.deepEqual(v.lista.hijos,[]);
  const sin=abre();await espera();
  sin.cara.lecturas([{t:'cerebro',v:'Haiku'}]);            // la página no tiene la lista: no pasa nada
});
