'use strict';
// node --test tests/cuerpo.test.js
// LIV de cuerpo entero, montada de verdad (ui/cuerpo.js con ui/three.js, ui/gestos.js y el modelo que hay en
// ui/), salvo la tarjeta gráfica: quien pinta es fingido, y apunta qué se le pide. Lo que se vigila es lo que
// no da ningún error y se ve mal: un material sin su imagen, el pelo con el dibujo que no toca, un modelo a
// medio cargar que tapa el retrato, o que al devolver la gráfica el contexto vuelva sin sus imágenes.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

const UI=path.join(__dirname,'../ui');
const lee=n=>fs.readFileSync(path.join(UI,n));
const GUIONES=['three.js','gestos.js','cuerpo.js'].map(n=>new vm.Script(lee(n).toString('utf8'),{filename:n}));
const ASPECTO=JSON.parse(lee('liv-aspecto.json').toString('utf8'));
const VISTAS=['/liv-pelo-frente.jpg','/liv-pelo-lado.jpg','/liv-pelo-espalda.jpg'];
const espera=ms=>new Promise(si=>setTimeout(si,ms));

// La ventana con ella dentro. `aspecto`: lo que dice liv-aspecto.json. `falta`: rutas que no llegan.
// `sin_webgl2`: el equipo no puede. `oculta`: la ventana está escondida mientras se monta. `toma`: el encuadre que dice la
// hoja de estilos. `sitio`: dónde cae el lienzo en una ventana de 1280 de ancho.
async function monta({aspecto=ASPECTO,falta=[],sin_webgl2=false,oculta=false,toma='rostro',sitio={left:0,top:0,width:400,height:500}}={}){
  const ve={pedidas:[],subidas:[],cerradas:0,abiertas:0,cuadros:[],cara:[],relojes:0,escena:null,camara:null};
  const oyentes={}, soltadas=new WeakSet();
  let contexto_perdido=false;
  // De la gráfica solo se le pregunta si ha acabado: la primera vez dice que no, como hace de verdad.
  const gl={SYNC_GPU_COMMANDS_COMPLETE:1,SYNC_STATUS:2,UNSIGNALED:3,flush(){},getExtension:()=>null,isContextLost:()=>contexto_perdido,
    fenceSync:()=>({veces:0}),getSyncParameter:s=>s.veces++?4:3,deleteSync(){}};
  const lienzo={clientWidth:400,clientHeight:500,style:{},closest:()=>({}),addEventListener(t,fn){oyentes[t]=fn},
    getContext:t=>t==='webgl2'&&!sin_webgl2?gl:null,getBoundingClientRect:()=>sitio};
  const dataset={};
  const caja={console,Math,TextDecoder,URL,AbortController,performance,clearTimeout,devicePixelRatio:1,innerWidth:1280,
    getComputedStyle:()=>({getPropertyValue:n=>n==='--toma'?toma:''}),
    setTimeout:(fn,ms)=>{ve.relojes++;const r=setTimeout(fn,ms);if(ms>1000)r.unref();return r},
    document:{hidden:oculta,body:{dataset},getElementById:id=>id==='figura'?lienzo:null},
    requestAnimationFrame:()=>1,cancelAnimationFrame(){},
    localStorage:{getItem:()=>null,setItem(){}},
    LivCara:{cuerpo(motor){ve.cara.push(motor?'ocupa':'deja');return true}},
    fetch:async ruta=>{
      ve.pedidas.push(ruta);
      if(falta.includes(ruta))return {ok:false,status:404};
      const d=ruta==='/liv-aspecto.json'?Buffer.from(JSON.stringify(aspecto)):lee(ruta.slice(1));
      return {ok:true,json:async()=>JSON.parse(d.toString('utf8')),blob:async()=>({ruta}),
              // nacido en la VM: three mira si es un ArrayBuffer, y uno de fuera no lo es del suyo
              arrayBuffer:async()=>{const b=vm.runInContext(`new ArrayBuffer(${d.length})`,caja);new Uint8Array(b).set(d);return b}};
    },
    createImageBitmap:async({ruta},como)=>{
      ve.abiertas++;
      return {ruta,como,width:8,height:8,close(){soltadas.add(this);ve.cerradas++}};
    }};
  caja.self=caja;
  vm.createContext(caja);
  GUIONES[0].runInContext(caja);
  const T=caja.LivTres.THREE;
  T.WebGLRenderer=class{
    constructor(){this.vivo=true}
    setClearColor(){} setSize(w,h){ve.medida=[w,h]} compile(){} dispose(){this.vivo=false} forceContextLoss(){}
    getContext(){return gl}
    initTexture(t){assert.ok(!soltadas.has(t.image),'se sube una imagen que ya se había soltado');ve.subidas.push(t.image.ruta);t.subida=t.image}
    render(escena,camara){                      // lo que hace three justo antes de pintar cada malla
      escena.updateMatrixWorld(true);camara.updateMatrixWorld(true);
      ve.escena=escena;ve.camara=camara;
      escena.traverse(o=>{if(o.isMesh&&o.visible&&o.onBeforeRender)o.onBeforeRender(this,escena,camara)});
      ve.cuadros.push({visible:lienzo.style.visibility!=='hidden',ocupada:!!dataset.encuadre});
    }
  };
  GUIONES[1].runInContext(caja);GUIONES[2].runInContext(caja);
  const cuerpo=vm.runInContext('LivCuerpo',caja);
  for(let i=0;i<400&&!cuerpo.lista()&&!falta.length&&!sin_webgl2;i++)await espera(5);
  if(falta.length||sin_webgl2)await espera(150);
  const mallas={};
  if(ve.escena)ve.escena.traverse(o=>{if(o.isMesh&&o.visible){const n=o.material.name;(mallas[n]=mallas[n]||[]).push(o)}});
  return {cuerpo,ve,mallas,T,caja,dataset,oyentes,gestos:vm.runInContext('LivGestos',caja),pierde(si){contexto_perdido=si}};
}
const rutas=o=>Object.fromEntries(Object.entries(o).map(([k,u])=>[k,u.value&&u.value.isTexture?u.value.subida&&u.value.subida.ruta:u.value]));

test('se monta entera: cada material con su imagen, y la ventana no se entera hasta el final',async()=>{
  const {cuerpo,ve,mallas,dataset}=await monta();
  assert.equal(cuerpo.lista(),true);
  assert.equal(dataset.encuadre,'rostro');
  assert.deepEqual(ve.cara,['ocupa']);
  assert.deepEqual(Object.keys(mallas).sort(),['botas','cara','chaqueta','cuello','dientes','lengua','ojos','pantalon','pelo','piel']);
  for(const [n,[malla]] of Object.entries(mallas))
    assert.equal(rutas(malla.material.uniforms).mapa,n==='pelo'?VISTAS[0]:`/liv-${n}.jpg`,n);
  // Cada imagen se sube una vez, y su copia suelta se tira: son muchas y grandes.
  assert.equal(new Set(ve.subidas).size,ve.subidas.length);
  assert.equal(ve.cerradas,ve.abiertas);
  // El primer cuadro, el que más cuesta, se pinta con el lienzo escondido y antes de quitar el retrato.
  assert.deepEqual(ve.cuadros[0],{visible:false,ocupada:false});
});

test('las imágenes llegan con sus colores tal cual',async()=>{
  const {mallas,T}=await monta();
  assert.equal(Object.keys(mallas).length,10);
  for(const [n,[malla]] of Object.entries(mallas))for(const [k,u] of Object.entries(malla.material.uniforms)){
    if(!u.value||!u.value.isTexture)continue;
    assert.equal(u.value.colorSpace,T.NoColorSpace,`${n}: ${k}`);
    assert.equal(u.value.flipY,false,`${n}: ${k}`);
    assert.deepEqual({...u.value.subida.como},{imageOrientation:'none',premultiplyAlpha:'none',colorSpaceConversion:'none'},`${n}: ${k}`);
  }
});

test('el cuello es tela, como la chaqueta: su color tal cual y por las dos caras',async()=>{
  const {mallas,T}=await monta();
  const [cuello]=mallas.cuello, [chaqueta]=mallas.chaqueta, sin_mapa=u=>{const {mapa,...o}=rutas(u);return JSON.parse(JSON.stringify(o))};
  assert.equal(cuello.material.side,T.DoubleSide);
  assert.deepEqual(sin_mapa(cuello.material.uniforms),sin_mapa(chaqueta.material.uniforms));
  assert.deepEqual([...cuello.material.uniforms.luz.value.toArray()],[1,1,1]);
  // Y la cara no: su luz sale de hacia dónde mira cada punto, así que necesita las normales del modelo.
  assert.notDeepEqual([...mallas.cara[0].material.uniforms.luz.value.toArray()],[1,1,1]);
  for(const n of ['cara','ojos'])assert.ok(mallas[n][0].geometry.attributes.normal,n);
});

test('el pelo va por vistas porque lo dice liv-aspecto.json, y si no lo dice, con una sola imagen',async()=>{
  const con=await monta(), pelo=con.mallas.pelo[0].material;
  assert.ok(pelo.defines.PELO);
  const u=rutas(pelo.uniforms);
  assert.deepEqual([u.mapa,u.mapa_lado,u.mapa_espalda],VISTAS);
  assert.equal(u.cortes,'/liv-pelo.png');

  for(const otro of [undefined,{vistas:['frente','lado']},{vistas:'frente'}]){
    const sin=await monta({aspecto:Object.assign({},ASPECTO,{pelo:otro})}), m=sin.mallas.pelo;
    assert.equal(sin.cuerpo.lista(),true);
    assert.equal(m.length,1,'sin vistas no hay segunda pasada');
    assert.ok(!(m[0].material.defines||{}).PELO);
    assert.equal(rutas(m[0].material.uniforms).mapa,'/liv-pelo.png');
    for(const v of VISTAS)assert.ok(!sin.ve.pedidas.includes(v),v+' no hace falta y no se pide');
  }
});

test('desde cada sitio manda el dibujo de ese sitio, y al girar la cabeza también',async()=>{
  const {cuerpo,mallas,ve,T}=await monta(), u=mallas.pelo[0].material.uniforms, _=cuerpo._;
  _.a_mano();
  let hueso=null;
  ve.escena.traverse(o=>{if(o.isBone&&/^(mixamorig:?)?Head$/.test(o.name))hueso=o});
  const cabeza=hueso.getWorldPosition(new T.Vector3());
  // `quieta`: no se mueve nada, solo la cámara. El ángulo, alrededor de ella: 0 de frente, 90 por su derecha.
  const desde=g=>{
    const a=g*Math.PI/180;
    _.camara([cabeza.x-3*Math.sin(a),cabeza.y,cabeza.z+3*Math.cos(a)],[cabeza.x,cabeza.y,cabeza.z]);
    _.cuadro(0,true);
    const p=[...u.pesos.value];
    assert.ok(Math.abs(p[0]+p[1]+p[2]+p[3]-1)<1e-9,`a ${g} grados los pesos no suman 1`);
    return p;
  };
  // La cabeza en espera no está justo de frente (se mueve): de ahí el margen.
  [0,90,180,270].forEach((g,i)=>assert.ok(desde(g)[i]>.95,`a ${g} grados manda otro dibujo: ${desde(g)}`));
  const medio=desde(45);
  assert.ok(medio[0]>.3&&medio[1]>.3&&medio[2]<.01&&medio[3]<.01,`a 45 grados van a medias: ${medio}`);
  // Y sin saltos: grado a grado no cambia de golpe.
  let antes=desde(0);
  for(let g=1;g<=360;g++){const p=desde(g);p.forEach((x,i)=>assert.ok(Math.abs(x-antes[i])<.06,`salto a ${g} grados`));antes=p}
  // Lo que cuenta es desde dónde se mira la cabeza: con la cámara quieta, si la gira ella, da lo mismo.
  desde(0);
  const q=hueso.quaternion.clone(), giro=new T.Quaternion(), padre=new T.Quaternion();
  hueso.parent.getWorldQuaternion(padre);
  giro.set(0,Math.sin(-Math.PI/8),0,Math.cos(-Math.PI/8));       // 45 grados hacia su derecha, en el mundo
  hueso.quaternion.copy(padre.clone().invert().multiply(giro).multiply(padre)).multiply(q);
  _.cuadro(0,true);
  const [f,d,e,i]=u.pesos.value;
  assert.ok(f>.3&&i>.3&&d<.01&&e<.01,`mira hacia su derecha y se le ve la izquierda: ${[f,d,e,i]}`);
});

test('las otras pasadas del pelo son el mismo pelo: la segunda solo lo deja opaco, y la tercera pone pelo en sombra donde se veía el fondo',async()=>{
  const {mallas,T}=await monta(), [uno,otro,fondo]=mallas.pelo;
  assert.equal(mallas.pelo.length,3);
  assert.ok(otro.renderOrder>uno.renderOrder&&fondo.renderOrder>otro.renderOrder);
  assert.equal(uno.material.uniforms.tapa.value,0);
  assert.equal(otro.material.uniforms.tapa.value,1);
  assert.equal(fondo.material.uniforms.tapa.value,2);
  for(const malla of [otro,fondo]){
    assert.equal(malla.geometry,uno.geometry);
    assert.equal(malla.skeleton,uno.skeleton);
    for(const [k,u] of Object.entries(uno.material.uniforms))if(k!=='tapa')assert.equal(malla.material.uniforms[k],u,`${k} es otro: no caería en el mismo sitio`);
    assert.equal(malla.material.fragmentShader,uno.material.fragmentShader);
    assert.equal(malla.material.vertexShader,uno.material.vertexShader);
    assert.equal(malla.material.depthWrite,false);
  }
  // La segunda no toca el color, y solo cae donde ya había pelo.
  assert.deepEqual([otro.material.blending,otro.material.blendSrc,otro.material.blendDst],[T.CustomBlending,T.ZeroFactor,T.OneFactor]);
  assert.equal(otro.material.depthFunc,T.EqualDepth);
  // La tercera, detrás de lo pintado: lo que ya tapa el fondo no lo toca, y cuanto más se ve el fondo, más pone.
  assert.deepEqual([fondo.material.blending,fondo.material.blendSrc,fondo.material.blendDst],[T.CustomBlending,T.OneMinusDstAlphaFactor,T.OneFactor]);
  assert.equal(fondo.material.alphaToCoverage,false);
});

test('las láminas sueltas del pelo no se pintan: al girar la cabeza se despegan de la melena',async()=>{
  const {mallas}=await monta(), fs_=mallas.pelo[0].material.fragmentShader;
  // La pieza va en la opacidad de la imagen de los cortes: las láminas, hasta .54; el mechón y la melena, de .78 en adelante.
  const corta=/if\(q\.a < (\.\d+)\) discard;/.exec(fs_);
  assert.ok(corta,'el sombreador las descarta');
  assert.ok(+corta[1]>.54&&+corta[1]<.78,corta[1]);
});

test('dentro de la boca hay sombra: los dientes de delante, a la luz, y cuanto más adentro, más oscuro',async()=>{
  const {mallas}=await monta(), [dientes]=mallas.dientes, [lengua]=mallas.lengua;
  for(const malla of [dientes,lengua]){
    assert.ok(malla.material.defines.BOCA,malla.material.name);
    assert.ok(/vHondo/.test(malla.material.fragmentShader));
  }
  for(const n of Object.keys(mallas))if(n!=='dientes'&&n!=='lengua')assert.ok(!(mallas[n][0].material.defines||{}).BOCA,`${n} no es de dentro de la boca`);
  const de=m=>[...m.geometry.attributes.hondo.array], media=l=>l.reduce((a,b)=>a+b,0)/l.length;
  for(const m of [dientes,lengua]){
    assert.equal(de(m).length,m.geometry.attributes.position.count);
    assert.ok(de(m).every(v=>v>=0&&v<=1));
  }
  assert.ok(Math.min(...de(dientes))<.02,'los dientes de delante, sin sombra');
  assert.ok(Math.max(...de(dientes))>.9,'las muelas, a oscuras');
  assert.ok(media(de(lengua))>.6,`la lengua, casi toda en sombra (${media(de(lengua)).toFixed(2)})`);
  assert.ok(Math.min(...de(lengua))>.1,'y ni la punta llega a la luz de los dientes');
});

test('de medio cuerpo se le ven las manos enteras cuando le cuelgan: el borde no las corta por la muñeca',async()=>{
  for(const sitio of [undefined,{left:60,top:0,width:440,height:552}]){
    const {ve,T,cuerpo}=await monta({toma:'medio',...(sitio?{sitio}:{})});
    cuerpo._.a_mano();cuerpo._.cuadro(0,true);
    assert.equal(cuerpo._.medidas().toma,'medio');
    const abajo=[], donde=new T.Vector3();
    let ojos=0;
    ve.escena.traverse(o=>{
      if(o.isBone&&/Hand(Thumb|Index|Middle|Ring|Pinky)\d$/.test(o.name))abajo.push(o.getWorldPosition(donde).project(ve.camara).y);
      if(o.isBone&&/LeftEye$/.test(o.name))ojos=o.getWorldPosition(donde).project(ve.camara).y;
    });
    // En la ventana, de -1 (el borde de abajo) a 1: la última falange, con sitio para la yema; y la cara, arriba.
    assert.ok(abajo.length>=20);
    assert.ok(Math.min(...abajo)>-.92&&Math.min(...abajo)<-.7,`la falange más baja, a ${Math.min(...abajo).toFixed(2)}`);
    assert.ok(ojos>.5&&ojos<.8,`los ojos, a ${ojos.toFixed(2)}`);
  }
});

test('cada color, cada mezcla y cada número que cuerpo.js le pide a three.js existe',async()=>{
  // Uno que no viaje en ui/three.js no da error: vale undefined, y el pelo saldría con otra mezcla.
  const {T}=await monta();
  const pide=new Set([...lee('cuerpo.js').toString('utf8').matchAll(/\bT\.([A-Z]\w+)/g)].map(m=>m[1]));
  assert.ok(pide.size>=15,[...pide].join());
  for(const n of pide)assert.notEqual(T[n],undefined,`three.js no trae ${n}`);
});

test('si algo del modelo no llega, o el equipo no puede, sigue el retrato',async()=>{
  for(const como of [{falta:['/liv-cuello.jpg']},{falta:['/liv-pelo-lado.jpg']},{falta:['/liv.glb']},{falta:['/liv-aspecto.json']},{sin_webgl2:true}]){
    const {cuerpo,ve,dataset}=await monta(como);
    assert.equal(cuerpo.lista(),false,JSON.stringify(como));
    assert.equal(dataset.encuadre,undefined);
    assert.ok(!ve.cara.includes('ocupa'),JSON.stringify(como));
  }
});

test('sin la postura de la hoja se monta igual: solo dice cómo descansan los dedos',async()=>{
  const {cuerpo,ve}=await monta({falta:['/liv-postura-hoja.json']});
  for(let i=0;i<200&&!cuerpo.lista();i++)await espera(5);
  assert.equal(cuerpo.lista(),true);
  assert.deepEqual(ve.cara,['ocupa']);
});

test('si la gráfica retira el contexto vuelve el retrato, y si lo devuelve vuelve ella con todas sus imágenes',async()=>{
  const {cuerpo,ve,oyentes,dataset,pierde}=await monta();
  const suyas=ve.subidas.slice().sort();
  let dicho=false;
  pierde(true);oyentes.webglcontextlost({preventDefault(){dicho=true}});
  assert.ok(dicho,'sin decirlo, la gráfica no lo devuelve nunca');
  assert.equal(cuerpo.lista(),false);
  assert.equal(dataset.encuadre,undefined);
  ve.subidas.length=0;
  pierde(false);oyentes.webglcontextrestored();
  for(let i=0;i<200&&!cuerpo.lista();i++)await espera(5);
  assert.equal(cuerpo.lista(),true);
  assert.deepEqual(ve.subidas.slice().sort(),suyas);
  assert.deepEqual(ve.cara,['ocupa','deja','ocupa']);
});

test('si la gráfica lo retira otra vez a medio volver, se queda el retrato; y cuando lo devuelve, vuelve ella entera',async()=>{
  // En qué momento de la vuelta lo retira: nada más empezar, con unas imágenes subidas, o con casi todas.
  for(const subidas of [0,3,9]){
    const {cuerpo,ve,oyentes,dataset,pierde}=await monta(), suyas=ve.subidas.slice().sort(), evento={preventDefault(){}};
    pierde(true);oyentes.webglcontextlost(evento);
    ve.subidas.length=0;ve.cara.length=0;
    pierde(false);oyentes.webglcontextrestored();
    for(let i=0;i<4000&&ve.subidas.length<subidas;i++)await new Promise(si=>setImmediate(si));
    assert.equal(cuerpo.lista(),false,'aún no ha vuelto');
    pierde(true);oyentes.webglcontextlost(evento);
    const van=ve.subidas.length;
    await espera(200);
    assert.equal(cuerpo.lista(),false,`retirado con ${subidas} imágenes subidas: sin contexto no se pinta`);
    assert.equal(dataset.encuadre,undefined,'y el retrato sigue a la vista');
    assert.deepEqual(ve.cara,[]);
    assert.ok(ve.subidas.length<=van+1,'a un contexto perdido no se le sube nada más');
    ve.subidas.length=0;
    pierde(false);oyentes.webglcontextrestored();
    for(let i=0;i<400&&!cuerpo.lista();i++)await espera(5);
    assert.equal(cuerpo.lista(),true,'no se ha rendido');
    assert.deepEqual(ve.subidas.slice().sort(),suyas,'se le suben otra vez todas, una vez cada una');
    assert.deepEqual(ve.cara,['ocupa']);
    assert.equal(ve.cerradas,ve.abiertas,'y ninguna copia se queda suelta');
  }
});

test('si va y viene deprisa, vale solo la última vuelta',async()=>{
  const {cuerpo,ve,oyentes,pierde}=await monta(), suyas=ve.subidas.slice().sort(), evento={preventDefault(){}};
  ve.cara.length=0;
  for(let i=0;i<3;i++){pierde(true);oyentes.webglcontextlost(evento);pierde(false);if(i===2)ve.subidas.length=0;oyentes.webglcontextrestored()}
  for(let i=0;i<400&&!cuerpo.lista();i++)await espera(5);
  await espera(100);
  assert.equal(cuerpo.lista(),true);
  assert.deepEqual(ve.subidas.slice().sort(),suyas);
  assert.deepEqual(ve.cara,['deja','ocupa']);
  assert.equal(ve.cerradas,ve.abiertas);
});

// Lo que hace mientras dice algo. `guion`: lo que le llega y cuándo, como lo da la ventana: [[segundo, 'fase', valor], ...].
async function dice(guion,{segundos=6,...como}={}){
  const {cuerpo}=await monta(como), _=cuerpo._, quedan=guion.slice(), hizo=[];
  _.a_mano();_.semilla(7);
  let antes='';
  for(let t=0;t<segundos;t+=1/30){
    while(quedan.length&&quedan[0][0]<=t+1e-9){const [,que,valor]=quedan.shift();_.motor[que==='fase'?'estado':'dice'](valor)}
    _.cuadro(1/30);
    const ahora=_.animador().haciendo();
    if(ahora&&ahora!==antes)hizo.push(ahora);
    antes=ahora;
  }
  return hizo;
}

test('el gesto de lo que contesta, por deprisa que conteste y llegue como llegue el texto',async()=>{
  const habla=(...trozos)=>[[0,'fase','espera'],[.1,'fase','habla'],...trozos];
  // Hablándole por voz: al dejar de oír asiente, y enseguida contesta.
  for(const piensa of [.2,.8,1.5,2.2,2.6])
    assert.deepEqual(await dice([[0,'fase','oye'],[3,'fase','piensa'],[3+piensa-.05,'texto',''],[3+piensa,'texto','¡Hola! Cuéntame.'],[3+piensa,'fase','habla']],{segundos:8}),['asiente','saluda'],`con ${piensa} s pensando`);
  // A trozos: no decide con el primero, ni hace dos.
  assert.deepEqual(await dice(habla([.2,'texto',''],[.25,'texto','Ho'],[.4,'texto','Hola'],[.5,'texto','Hola, Al'],[.6,'texto','Hola, Alberto. Hecho.'])),['saluda']);
  assert.deepEqual(await dice(habla([.2,'texto',''],[.25,'texto','No'],[.35,'texto','No lo he'],[.45,'texto','No lo he encontrado.'])),['encoge'],'ni "no" cuando va a decir otra cosa');
  assert.deepEqual(await dice(habla([.2,'texto',''],[.25,'texto','Ho'],[.35,'texto','Hola'])),['saluda'],'sin punto, cuando deja de crecer');
  // Enteras y seguidas, aunque digan lo mismo: cada una es otra frase.
  assert.deepEqual(await dice(habla([.2,'texto','Hecho.'],[4.2,'texto','Hecho.'],[8.2,'texto','Hecho.']),{segundos:12}),['pulgar','pulgar','pulgar']);
  // La que llega mientras acaba otro gesto espera un momento; la que ya no viene a cuento, no se hace.
  assert.deepEqual(await dice(habla([.2,'texto','Hola.'],[3.3,'texto','Hecho.']),{segundos:8}),['saluda','pulgar']);
  assert.deepEqual(await dice(habla([.2,'texto','Hola.'],[.6,'texto','Hecho.']),{segundos:8}),['saluda']);
  // Y las que no piden nada, nada.
  assert.deepEqual(await dice(habla([.2,'texto','Si quieres, te lo leo.'])),[]);
});

test('lo que enseña lo señala hacia donde cae en la ventana; con ella en medio, no señala a nada',async()=>{
  const guion=[[.1,'fase','habla'],[.2,'texto','Aquí tienes la foto.']], en=left=>({sitio:{left,top:0,width:440,height:552}});
  assert.deepEqual(await dice(guion,en(100)),['senala_izquierda'],'ella a la izquierda de la ventana: lo demás queda a su izquierda');
  assert.deepEqual(await dice(guion,en(760)),['senala_derecha']);
  assert.deepEqual(await dice(guion,en(420)),[]);
});

test('con la ventana oculta no se espera a la gráfica: allí los relojes van a uno por segundo',async()=>{
  const con=await monta({oculta:true}), sin=await monta();
  assert.equal(con.cuerpo.lista(),true);
  assert.ok(sin.ve.relojes>=sin.ve.subidas.length,'a la vista, sí: una espera por imagen al menos');
  assert.equal(con.ve.relojes,1,'oculta, solo el reloj de lo más que se espera al modelo');
});

test('los huesos que el taller exige al traer un modelo son los que hacen falta para moverla',async()=>{
  const {gestos}=await monta();
  const py=fs.readFileSync(path.join(__dirname,'../taller/trae_modelo.py'),'utf8');
  const suyos=[.../^HUESOS = \(([^)]*)\)/m.exec(py)[1].matchAll(/"(\w+)"/g)].map(m=>m[1]);
  assert.deepEqual(suyos.sort(),[...gestos.HACEN_FALTA].sort());
});
