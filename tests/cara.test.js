'use strict';
// node --test tests/cara.test.js
// La cara de verdad (ui/cara.js) con un lienzo fingido y un reloj que la prueba mueve.
// Lo que se vigila es la boca: que se abre del todo con una voz floja, que cierra en
// las pausas, que articula varias veces por segundo, que no depende de los hercios
// de la pantalla, y que no se mueve cuando la que suena no es ella. Y se prueba con la
// voz de LIV medida de verdad (tests/datos/voz-medidas.json), no solo con ondas de libro.
// Hubo una versión en que una voz normal no pasaba de la boca entreabierta, que apenas
// se distingue de la cerrada: «ya no mueve los labios». Ninguna prueba miraba la cara.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

const codigo=fs.readFileSync(path.join(__dirname,'../ui/cara.js'),'utf8');

function abre({tonos,atuendo,punto,puntos,faltan,conLista,gl}={}){
  const dibujos=[], pintados=[], deQue=[], rellenos=[], lista={hijos:[],replaceChildren(...k){this.hijos=k}};                               // cada trozo de imagen que se pinta, con su transparencia
  const todo=()=>new Proxy(function(){},{get:(_,k)=>k===Symbol.toPrimitive?()=>0:todo(),apply:()=>todo(),set:()=>true});
  const lienzoDe=()=>{
    const c={width:720,height:880,addEventListener(){},getBoundingClientRect:()=>({left:100,top:50,width:400,height:400})};
    const g={globalAlpha:1,lienzo:c,
      // Cada lienzo recuerda la última imagen que se le dibujó: así la prueba da a cada foto sus puntos.
      drawImage(...a){reloj.trazos++;if(a[0]&&a[0].de)c.ultima=a[0].de;if(a.length===9)dibujos.push({de:a[0],y:a[2],alfa:g.globalAlpha})},
      getImageData:(x,y,w,h)=>({data:new Uint8ClampedArray((puntos&&puntos[c.ultima])||punto||4),width:w,height:h}),
      putImageData(px){pintados.push([...px.data]);deQue.push(c.ultima)},
      fillRect(...a){rellenos.push(a)},
      createLinearGradient:()=>todo(),createRadialGradient:()=>todo()};
    const pincel=new Proxy(g,{get:(o,k)=>k in o?o[k]:()=>{},set:(o,k,v)=>{o[k]=v;return true}});
    c.getContext=tipo=>tipo==='2d'?pincel:tipo==='webgl'&&gl?gl:null;   // sin WebGL (lo normal aquí): la cara de frente
    return c;
  };
  const reloj={t:1000,cuadro:null,azar:7,trazos:0}, oyentes={};
  const caja={
    document:{getElementById:id=>id==='nucleo'?lienzoDe():id==='lecturas'&&conLista?lista:null,createElement:()=>lienzoDe(),documentElement:{}},
    Image:class{set src(v){this.de=v;queueMicrotask(()=>(faltan||[]).includes(v)?this.onerror&&this.onerror():this.onload&&this.onload())}},
    requestAnimationFrame:fn=>{reloj.cuadro=fn},
    performance:{now:()=>reloj.t},
    addEventListener(tipo,fn){oyentes[tipo]=fn},queueMicrotask,innerWidth:1000,innerHeight:800,
  };
  // Los tonos del retrato los pone la hoja de estilos: aquí, lo que la prueba diga.
  if(tonos!==undefined||atuendo!==undefined)
    caja.getComputedStyle=()=>({getPropertyValue:nombre=>(nombre==='--retrato'?tonos:nombre==='--atuendo'?atuendo:'')||''});
  vm.createContext(caja);
  // Un azar que se repite: la prueba mide lo mismo cada vez.
  caja.azar=()=>{reloj.azar=(reloj.azar*1103515245+12345)%2147483648;return reloj.azar/2147483648};
  vm.runInContext('Math.random=azar;'+codigo+';this.LivCara=LivCara;',caja);
  const cara=caja.LivCara;
  // Pasa `ms` de tiempo a tantos cuadros por segundo; `nivel(t)` es lo que suena en cada cuadro.
  const corre=(ms,hz,nivel)=>{
    const serie=[], paso=1000/hz;
    for(let pasado=0;pasado<ms;pasado+=paso){
      reloj.t+=paso;
      if(nivel)cara.voz(nivel(pasado/1000));
      dibujos.length=0;
      const trazos=reloj.trazos;
      reloj.cuadro();
      serie.push({t:pasado/1000,boca:cara.boca(),capas:dibujos.filter(d=>Math.abs(d.y-.63*880)<1).map(d=>d.alfa),
                  trazos:reloj.trazos-trazos});       // cuántas imágenes se han dibujado en este cuadro: si el retrato se pinta o no
    }
    return serie;
  };
  // Cómo quedó pintada una foto, por su nombre: el orden en que cargan no es cosa de la prueba.
  const pintado=de=>pintados[deQue.indexOf(de)];
  // El ratón, movido a un punto de la ventana.
  const raton=(clientX,clientY)=>oyentes.mousemove({clientX,clientY});
  return {cara,corre,pintados,pintado,rellenos,lista,raton};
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

// La voz de muestra de LIV, tal como la mide la ventana al sonar un archivo: una lectura cada 33 ms.
const MEDIDAS=JSON.parse(fs.readFileSync(path.join(__dirname,'datos/voz-medidas.json'),'utf8'));
const leida=MEDIDAS.archivo.serie, cada=MEDIDAS.archivo.cada;
const nivelReal=(gana=1)=>t=>Math.min(1,(leida[Math.floor(t/cada)]||0)*gana);
const suena=t=>{const i=Math.floor(t/cada);return Math.max(leida[i-1]||0,leida[i]||0,leida[i+1]||0)>.06};

test('Con la voz de LIV de verdad, la boca articula mientras suena y está cerrada en cada silencio, suene fuerte o floja',async()=>{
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

test('Sin hoja de estilos, el retrato toma los tonos de serie: lo más oscuro se queda en un azul medio y lo claro, en la luz',async()=>{
  // Va clara, sin sombras duras: ni la sombra más honda de la foto baja de un azul medio.
  const negro=abre();await espera();
  assert.equal(negro.pintados.length,7,'las cinco fotos, el velo de la silueta y el recorte del traje');
  for(const foto of ['/rostro.jpg','/busto.jpg','/cerrados.jpg','/boca1.jpg','/boca2.jpg'])
    assert.deepEqual(negro.pintado(foto),[0x2b,0x5a,0x9f,0],foto+': las cinco fotos pasan por la misma tabla');
  // El velo: fuera de la silueta (negro) tapa del todo con el tono más oscuro; dentro (blanco), nada.
  assert.deepEqual(negro.pintado('/silueta.png'),[0x2b,0x5a,0x9f,255]);
  const blanco=abre({punto:[255,255,255,255]});await espera();
  assert.deepEqual(blanco.pintado('/rostro.jpg'),[0xff,0xff,0xff,255]);
  assert.equal(blanco.pintado('/silueta.png')[3],0);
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
    assert.deepEqual(v.pintados[0],[0xff,0xff,0xff,255],JSON.stringify(malo));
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

// ───── Lo que lleva puesto ─────
// El traje tiene sus propios tonos, los de la tela. Con los de la piel, un hombro bien iluminado
// se veía como un hombro desnudo: eso fue lo que se quiso quitar.
const CLARO=[255,255,255,255], OSCURO=[0,0,0,255];

test('Donde hay traje el busto toma los tonos de la tela, y donde no, los de la piel',async()=>{
  const con=abre({punto:CLARO,puntos:{'/atuendo.png':CLARO}});await espera();
  assert.deepEqual(con.pintado('/busto.jpg'),[0xe3,0xf0,0xfb,255],'tela clara, no piel clara');
  const sin=abre({punto:CLARO,puntos:{'/atuendo.png':OSCURO}});await espera();
  assert.deepEqual(sin.pintado('/busto.jpg'),[0xff,0xff,0xff,255]);
  // En el borde (gris en la máscara), a medias entre los dos: no hay un corte.
  const borde=abre({punto:CLARO,puntos:{'/atuendo.png':[128,128,128,255]}});await espera();
  const [r,g,b]=borde.pintado('/busto.jpg');
  const entre=(v,x,y)=>v>Math.min(x,y)&&v<Math.max(x,y);
  assert.ok(entre(r,0xe3,0xff)&&entre(g,0xf0,0xff)&&entre(b,0xfb,0xff),'a medias: '+[r,g,b]);
});

test('El traje solo está en el busto: la cara, con sus ojos y su boca, sigue con los tonos de la piel',async()=>{
  const v=abre({punto:CLARO,puntos:{'/atuendo.png':CLARO}});await espera();
  for(const foto of ['/rostro.jpg','/cerrados.jpg','/boca1.jpg','/boca2.jpg'])
    assert.deepEqual(v.pintado(foto),[0xff,0xff,0xff,255],foto);
});

test('Los tonos del traje los pone la hoja de estilos, aparte de los de la piel',async()=>{
  const v=abre({atuendo:'#000000 0, #00ff00 1',punto:CLARO,puntos:{'/atuendo.png':CLARO}});await espera();
  assert.deepEqual(v.pintado('/busto.jpg'),[0,255,0,255]);
  assert.deepEqual(v.pintado('/rostro.jpg'),[0xff,0xff,0xff,255],'la piel no cambia');
});

test('Si la imagen del traje no llega, el busto se pinta igual, entero con los tonos de la piel',async()=>{
  const v=abre({punto:CLARO,faltan:['/atuendo.png']});await espera();
  assert.deepEqual(v.pintado('/busto.jpg'),[0xff,0xff,0xff,255]);
  assert.equal(v.pintados.length,6);
});

test('La cara no pisa el traje: de la boca se toma lo justo, y por debajo de la barbilla manda el busto',async()=>{
  // Hubo una mancha clara junto al cuello: el parche de la boca era tan ancho que traía un trozo del
  // fondo del retrato y lo ponía encima del cuello del traje.
  const v=abre();await espera();
  const W=461, H=563;                                   // lo que mide el retrato dentro del busto
  const [ojos,boca]=v.rellenos.filter(r=>r[2]<W&&r[3]<H).map(([x,y,w,h])=>({x0:x/W,x1:(x+w)/W,y0:y/H,y1:(y+h)/H}));
  // Al abrir la boca, el retrato cambia de .441 a .639 a lo ancho y de .713 a .830 a lo alto (medido en las fotos).
  assert.ok(boca.x0<.43&&boca.x1>.65&&boca.y0<.70&&boca.y1>.84,'cubre lo que cambia al hablar: '+JSON.stringify(boca));
  assert.ok(boca.x0>.36&&boca.x1<.72,'y no llega a los lados del cuello: '+JSON.stringify(boca));
  // Al parpadear cambia de .326 a .776 y de .442 a .527.
  assert.ok(ojos.x0<.31&&ojos.x1>.79&&ojos.y0<.43&&ojos.y1>.54,'cubre lo que cambia al parpadear: '+JSON.stringify(ojos));
  // Y el recorte del traje se saca de su imagen: lo blanco, opaco; lo negro, nada.
  const con=abre({puntos:{'/atuendo.png':[255,255,255,255]}});await espera();
  assert.deepEqual(con.pintado('/atuendo.png'),[0,0,0,255]);
  const sin=abre({puntos:{'/atuendo.png':[0,0,0,255]}});await espera();
  assert.deepEqual(sin.pintado('/atuendo.png'),[0,0,0,0]);
});

// ───── La cabeza gira con WebGL ─────
// Una gráfica fingida que sabe qué constantes existen (tests/datos/webgl-constantes.json) y apunta cada
// orden con los nombres de lo que se le pasa. Pedirle una que no existe da undefined, como en la de verdad.
function graficaFingida(){
  const nombres=JSON.parse(fs.readFileSync(path.join(__dirname,'datos/webgl-constantes.json'),'utf8')).webgl.join(' ').split(' ');
  const valor=new Map(nombres.map((n,i)=>[n,i+1])), nombre=new Map(nombres.map((n,i)=>[i+1,n]));
  const llamadas={}, desconocidas=[];
  const da={getProgramParameter:()=>true,getAttribLocation:()=>0};
  const contexto=new Proxy({},{get(_,k){
    if(typeof k!=='string')return undefined;
    if(/^[A-Z][A-Z0-9_]*$/.test(k)){if(!valor.has(k))desconocidas.push(k);return valor.get(k)}
    return (...a)=>{(llamadas[k]=llamadas[k]||[]).push(a.map(x=>typeof x==='number'&&nombre.has(x)&&Number.isInteger(x)?nombre.get(x):x));return k in da?da[k]():{}};
  }});
  return {contexto,llamadas,desconocidas};
}

test('La cabeza gira con WebGL pidiendo solo constantes que existen, y sus capas se pintan una sobre otra y sobre la ventana',async()=>{
  // Al cambiar el nombre de ALPHA por LIV se cambiaron de paso dos constantes (UNPACK_PREMULTIPLY_ALPHA_WEBGL y
  // ONE_MINUS_SRC_ALPHA): valían undefined, las dos órdenes se quedaban sin hacer y nada daba error.
  const g=graficaFingida(), v=abre({gl:g.contexto});await espera();
  v.cara.estado('habla');
  v.corre(300,60,()=>.4);
  assert.ok(v.cara.gira(),'con la gráfica a mano, la cabeza gira');
  assert.deepEqual(g.desconocidas,[],'constantes que no existen');
  assert.deepEqual(g.llamadas.pixelStorei,[['UNPACK_PREMULTIPLY_ALPHA_WEBGL',true]]);
  assert.deepEqual(g.llamadas.blendFunc,[['ONE','ONE_MINUS_SRC_ALPHA']]);
  assert.deepEqual(g.llamadas.enable,[['DEPTH_TEST'],['BLEND']]);
  // Cada cuadro, dos capas: el traje, quieto, y encima la cabeza.
  assert.ok(g.llamadas.drawElements.length>=20&&g.llamadas.drawElements.length%2===0,'pinta las dos capas: '+g.llamadas.drawElements.length);
  assert.ok(g.llamadas.drawElements.every(a=>a[0]==='TRIANGLES'&&a[2]==='UNSIGNED_SHORT'));
});

// ----- su figura de cuerpo entero (ui/cuerpo.js) ocupa el sitio del retrato -----
// Una figura fingida: apunta lo que la cara le pasa y contesta lo que se le pregunta.
function figuraFingida(){
  const visto=[];
  const motor={estado:f=>visto.push(['estado',f]),voz:v=>visto.push(['voz',v]),mira:(x,y)=>visto.push(['mira',x,y]),
    atiende:(...a)=>visto.push(['atiende',...a]),clava:p=>visto.push(['clava',p]),dice:t=>visto.push(['dice',t]),
    cabeza:()=>({giro:.25,cabeceo:0,ladeo:0,ojos:0,grados:9}),boca:()=>.42,rostro:()=>({x:300,y:200})};
  return {motor,visto,de:cual=>visto.filter(v=>v[0]===cual).map(v=>v.slice(1))};
}
const pinta=serie=>serie.some(s=>s.trazos>0);

test('Con su figura delante, el retrato deja de pintarse, lo de fuera pasa por ella y ella contesta por la boca y la cabeza',async()=>{
  const {cara,corre}=await lista();
  const {motor,visto,de}=figuraFingida();
  cara.dice('Hola.');                                   // sin figura, lo que dice no va a ningún sitio (y no rompe nada)
  cara.estado('oye');cara.voz(.3);
  assert.ok(pinta(corre(200,60)),'antes, el retrato se pinta');
  assert.equal(cara.cuerpo(motor),true);
  // Al llegar, se le pone al día: en qué está, con qué voz, a dónde mira.
  assert.deepEqual(visto.slice(0,2),[['estado','oye'],['voz',.3]]);
  assert.equal(de('mira').length,1);assert.deepEqual(de('clava'),[[null]]);
  visto.length=0;
  const serie=corre(500,60);
  assert.ok(!pinta(serie),'con ella delante, del retrato no se pinta nada');
  assert.ok(de('mira').length>=25,'y cada cuadro se le dice a dónde mira');
  // Lo de fuera, a ella; y la voz, acotada como siempre.
  visto.length=0;
  cara.estado('habla');cara.voz(2);cara.atiende(.2,.1,3);cara.clava({giro:.1});cara.clava();cara.dice('Hola.');
  assert.deepEqual(visto,[['estado','habla'],['voz',1],['atiende',.2,.1,3],['clava',{giro:.1}],['clava',null],['dice','Hola.']]);
  // Lo que se pregunta lo contesta ella.
  assert.equal(cara.boca(),.42);
  assert.equal(cara.cabeza().grados,9);
  assert.equal(cara.gira(),true);
  // Y el nivel de la voz se sigue llevando aquí, que el tablero lo pinta.
  corre(1000,60,()=>.8);
  assert.ok(cara.nivel()>.7,`el nivel sigue a la voz: ${cara.nivel().toFixed(2)}`);
});

test('Con su figura delante, el ratón se mide desde donde ella tiene la cara, no desde el retrato',async()=>{
  const {cara,corre,raton}=await lista();
  const {motor,de}=figuraFingida();
  cara.cuerpo(motor);
  raton(300,200);                                      // justo en su cara: mira de frente
  corre(3000,60);
  const [x0,y0]=de('mira').at(-1);
  assert.ok(Math.abs(x0)<.01&&Math.abs(y0)<.01,`de frente: ${x0}, ${y0}`);
  raton(300+500,200);                                  // a su derecha en la ventana, a la misma altura
  corre(3000,60);
  const [x1,y1]=de('mira').at(-1);
  assert.ok(x1>.5&&Math.abs(y1)<.01,`hacia el ratón: ${x1}, ${y1}`);
  // Sin ella se mide desde el retrato, como siempre (y ya no se le pregunta nada a la figura).
  cara.cuerpo(null);
  motor.rostro=()=>{throw new Error('a la figura que se fue no se le pregunta')};
  raton(300,210);
});

test('Una figura a medias no se acepta, y si la figura se va vuelve el retrato sin haber perdido el hilo',async()=>{
  const {cara,corre}=await lista();
  assert.equal(cara.cuerpo({estado(){},voz(){}}),false,'le faltan cosas: no se acepta');
  assert.ok(pinta(corre(200,60)),'y el retrato sigue');
  const {motor,visto}=figuraFingida();
  assert.equal(cara.cuerpo(motor),true);
  cara.estado('habla');
  assert.ok(!pinta(corre(300,60,()=>.6)));
  assert.equal(cara.cuerpo(null),true);
  visto.length=0;
  const serie=corre(2000,60,()=>.6);
  assert.ok(pinta(serie),'el retrato vuelve a pintarse');
  assert.ok(maximo(serie)>.85,'y hablando, que es en lo que estaba');
  assert.deepEqual(visto,[],'a la figura que se fue ya no se le pasa nada');
  assert.notEqual(cara.boca(),.42);
});
