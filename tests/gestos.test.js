'use strict';
// node --test tests/gestos.test.js
// Cómo se mueve LIV de cuerpo entero (ui/gestos.js), con el esqueleto del modelo de verdad (ui/liv.glb)
// y un reloj que la prueba mueve. Aquí no se pinta nada: se mira lo que sale de cada cuadro —el giro de
// cada hueso y el peso de cada forma de la cara— y, puesto en el esqueleto, dónde queda cada mano.
// Lo que se vigila es lo que se ve mal en una figura: que dé saltos, que doble un codo o una muñeca más
// de lo que doblan, que gire la cabeza de más, que se le quede la boca abierta al callar, que un gesto no
// acabe donde empezó o se salga de lo que se ve; y que nada de ello dependa de la medida del modelo.
// El modelo cambia (lo rehacen en taller/modelo): aquí no hay ni un número suyo, todo se mide de él.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const E=require('./esqueleto.js');

const UI=path.join(__dirname,'../ui');
const codigo=fs.readFileSync(path.join(UI,'gestos.js'),'utf8');
const carga=(mundo={Math,console})=>vm.runInNewContext(codigo+';LivGestos',mundo);
const G=carga();
const {json,reposo}=E.lee(path.join(UI,'liv.glb'));
const H=Object.fromEntries(reposo.map(h=>[h.nombre,h]));
// Un azar que se repite: la prueba mide lo mismo cada vez.
const azar=semilla=>{let s=semilla>>>0||1;return()=>{s=(s*1103515245+12345)%2147483648;return s/2147483648}};
// La voz, como la da la ventana cuando no puede medirla (ui/puente.js): un nivel al azar cada 90 ms.
const charla=semilla=>{const r=azar(semilla);let v=0, hasta=-1;return t=>{if(t>=hasta){v=.2+r()*.42;hasta=t+.09}return v}};
// La voz de LIV medida de verdad, como llega al sonar un archivo: una lectura cada 33 ms.
const MEDIDAS=JSON.parse(fs.readFileSync(path.join(__dirname,'datos/voz-medidas.json'),'utf8'));
const leida=MEDIDAS.archivo.serie, cada=MEDIDAS.archivo.cada, dura_leida=leida.length*cada;
const nivelReal=(gana=1)=>t=>Math.min(1,(leida[Math.floor(t/cada)]||0)*gana);
const suena=t=>{const i=Math.floor(t/cada);return Math.max(leida[i-1]||0,leida[i]||0,leida[i+1]||0)>.06};

const copia=x=>JSON.parse(JSON.stringify(x));             // lo que sale de la VM nace en otro mundo: así se compara bien
const TALLA=G.crea(reposo,{azar:azar(1)}).medidas().talla; // cuánto mide ella frente a la figura de las posturas
const CENTRO=(H.LeftArm.sitio[0]+H.RightArm.sitio[0])/2;
const LABIOS=G.FORMAS.filter(n=>n==='jawOpen'||n.startsWith('viseme_'));
const MANOS=L=>reposo.filter(h=>h.nombre.startsWith(L+'Hand')).map(h=>h.nombre);

// Pasa `segundos` a `hz` cuadros por segundo. `entrada(t, i)` dice en qué está y cuánto suena; `mira(salida, t, i)`
// ve cada cuadro. `actos` son cosas que hacer en su momento: [[t, a=>...]].
function corre(a,segundos,entrada,mira,{hz=60,actos=[]}={}){
  const dt=1/hz, quedan=actos.slice();
  let salida=null;
  for(let i=0,t=0;t<segundos-1e-9;i++,t+=dt){
    while(quedan.length&&quedan[0][0]<=t+1e-9)quedan.shift()[1](a);
    salida=a.paso(dt,entrada(t,i));
    if(mira)mira(salida,t+dt,i);
  }
  return salida;
}
const pose=(salida,suyas=1)=>E.coloca(reposo,salida,suyas);
// Lo que más gira un hueso de un cuadro al siguiente, en grados.
function saltos(){
  let antes=null;
  const peor={grados:0,hueso:'',t:0};
  return {peor,mira(s,t){
    if(antes)for(const n in s.giros){const d=E.entre(antes[n],s.giros[n]);if(d>peor.grados)Object.assign(peor,{grados:d,hueso:n,t})}
    antes={};for(const n in s.giros)antes[n]=s.giros[n].slice();
  }};
}
// Lo más forzado de una postura: codos, muñecas, dedos, hombros, el torso y la cabeza sobre el pecho.
function forzado(){
  const mas={codo:0,muneca:0,dedo:0,hombro:0,torso:0,talle:0,cabeza:0,cadera:0,vence:0};
  const cabeza0=E.q_por(E.q_inv(H.Spine2.mundo),H.Head.mundo), talle0=E.q_por(E.q_inv(H.Hips.mundo),H.Spine2.mundo);
  return {mas,mira(s){
    const P=pose(s);
    for(const L of ['Left','Right']){
      const b=E.brazo(P,L);
      mas.codo=Math.max(mas.codo,b.codo);mas.muneca=Math.max(mas.muneca,b.muneca);
      mas.hombro=Math.max(mas.hombro,E.entre(H[L+'Shoulder'].local,s.giros[L+'Shoulder']));
      for(const n of MANOS(L))if(n!==L+'Hand'&&s.giros[n])mas.dedo=Math.max(mas.dedo,E.entre(H[n].local,s.giros[n]));
    }
    mas.torso=Math.max(mas.torso,E.entre(H.Spine2.mundo,P.mundo.Spine2));
    mas.cabeza=Math.max(mas.cabeza,E.entre(cabeza0,E.q_por(E.q_inv(P.mundo.Spine2),P.mundo.Head)));
    mas.cadera=Math.max(mas.cadera,E.entre(H.Hips.mundo,P.mundo.Hips));
    mas.vence=Math.max(mas.vence,E.vence(H.Hips.mundo,P.mundo.Hips));                                   // la cadera, fuera de su vertical
    mas.talle=Math.max(mas.talle,E.entre(talle0,E.q_por(E.q_inv(P.mundo.Hips),P.mundo.Spine2)));        // el pecho sobre la cadera
  }};
}
// Lo que hace en cada fase, para las pruebas que las recorren todas.
const FASES={
  espera:()=>()=>({fase:'espera',encuadre:1}),
  oye:()=>t=>({fase:t<1?'espera':'oye',voz:.3,encuadre:1}),
  piensa:()=>t=>({fase:t<1?'espera':t<9?'piensa':'espera',encuadre:1}),
  habla:()=>{const voz=charla(99);return t=>({fase:t<1?'espera':t<26?'habla':'espera',voz:t<1||t>=26?0:voz(t),encuadre:1})},
};

test('El mismo azar da la misma animación; con otro azar, otra; y con el suyo no toca el de nadie',()=>{
  const graba=semilla=>{
    const a=G.crea(reposo,{azar:azar(semilla)}), voz=charla(5), cuadros=[];
    corre(a,24,t=>({fase:t<4?'espera':t<8?'oye':t<12?'piensa':t<20?'habla':'espera',voz:t>=12&&t<20?voz(t):0,mira:{x:Math.sin(t),y:.2}}),
      (s,t,i)=>{if(i%7===0)cuadros.push(JSON.stringify([s.giros,s.cadera,s.formas,s.boca]))},{actos:[[2,a=>a.gesto('saluda')],[14,a=>a.dice('No lo sé.')]]});
    return cuadros;
  };
  const una=graba(11);
  assert.deepEqual(graba(11),una,'el mismo azar, cuadro a cuadro lo mismo');
  assert.notDeepEqual(graba(12),una,'otro azar, otra animación');
  // Dándole su azar, no pide otro: quien la retrata cuadro a cuadro (y estas pruebas) ve siempre lo mismo.
  const sin=carga({Math:Object.assign(Object.create(Math),{random(){throw new Error('ha pedido azar por su cuenta')}}),console});
  const a=sin.crea(reposo,{azar:azar(3)}), voz=charla(5);
  corre(a,20,t=>({fase:t<3?'espera':t<6?'oye':t<10?'piensa':'habla',voz:voz(t)}));
});

test('No depende de la medida del modelo: en metros, en centímetros o con el armazón a escala, hace lo mismo',()=>{
  // El suelo y lo que se ve a cada lado van en las medidas del mundo: se le dan a escala, como haría ui/cuerpo.js.
  const suelo=Math.min(...reposo.map(h=>h.sitio[1])), ancho=.37*TALLA;
  const graba=(esqueleto,k)=>{
    const a=G.crea(esqueleto,{azar:azar(21),suelo:suelo*k}), voz=charla(8), cuadros=[];
    corre(a,22,t=>({fase:t<3?'espera':t<6?'oye':t<11?'piensa':t<19?'habla':'espera',voz:t>=11&&t<19?voz(t):0,mira:{x:.4,y:-.3},encuadre:.5,ancho:ancho*k}),
      (s,t,i)=>{if(i%5===0)cuadros.push(copia({giros:s.giros,cadera:s.cadera,formas:s.formas}))},
      {actos:[[1,a=>a.gesto('saluda')],[12,a=>a.gesto('encoge')],[15.5,a=>a.gesto('senala_izquierda')]]});
    return {cuadros,medidas:copia(a.medidas())};
  };
  const base=graba(reposo,1);
  assert.ok(Math.abs(base.medidas.suyas-1)<1e-6,'en el modelo, huesos y mundo van en la misma medida');
  for(const [caso,k,k_huesos] of [['todo en centímetros',100,100],['la figura en metros y los huesos en centímetros (el armazón a escala)',1,100],
                                  ['la figura en milímetros y los huesos en metros',1000,1]]){
    const otra=graba(E.a_escala(reposo,k,k_huesos),k);
    assert.ok(Math.abs(otra.medidas.talla/base.medidas.talla-k)<1e-6*k,`${caso}: la talla, a escala`);
    assert.ok(Math.abs(otra.medidas.suyas-k_huesos/k)<1e-6*k_huesos/k,`${caso}: cuánto miden sus huesos en el mundo`);
    assert.equal(otra.cuadros.length,base.cuadros.length);
    let giro=0, cadera=0, forma=0;
    otra.cuadros.forEach((c,i)=>{
      const b=base.cuadros[i];
      for(const n in b.giros)giro=Math.max(giro,E.entre(b.giros[n],c.giros[n]));
      // la cadera se desplaza en las unidades de sus huesos: lo mismo, a escala
      for(let j=0;j<3;j++)cadera=Math.max(cadera,Math.abs(c.cadera[j]/k_huesos-b.cadera[j]));
      for(const n in b.formas)forma=Math.max(forma,Math.abs(c.formas[n]-b.formas[n]));
    });
    assert.ok(giro<1e-3,`${caso}: los mismos giros (difieren ${giro} grados)`);
    assert.ok(cadera<1e-7*TALLA,`${caso}: la cadera se mece lo mismo (difiere ${cadera})`);
    assert.ok(forma<1e-9,`${caso}: la misma cara`);
  }
});

test('Los ángulos, dentro de lo humano y de lo sobrio, haga lo que haga',()=>{
  const mide=(entrada,segundos,opciones)=>{const f=forzado(), a=G.crea(reposo,{azar:azar(7)});corre(a,segundos,entrada,f.mira,opciones);return f.mas};
  const dentro=(caso,mas,tope)=>{for(const n in tope)assert.ok(mas[n]<=tope[n],`${caso}: ${n} ${mas[n].toFixed(1)} grados (lo más, ${tope[n]})`)};
  // Lo que da de sí un cuerpo: el codo no cierra del todo, la muñeca dobla unos 60 grados, un dedo no pasa del puño.
  const HUMANO={codo:145,muneca:62,dedo:105,hombro:16,torso:14,talle:14,cadera:1.5,vence:1.5};
  // Al dar la vuelta y al bailar es la cadera la que gira, y el pecho con ella: ahí se mira lo que se tuerce el uno sobre la otra.
  const DEL_CUERPO={gira:{torso:180,talle:28,cadera:180,vence:3},baila:{torso:18,cadera:9,vence:5}};
  // En espera, escuchando, pensando y hablando, sin que nadie mueva el ratón: la cabeza, contenida.
  for(const [fase,entrada] of Object.entries(FASES))dentro(fase,mide(entrada(),30),{...HUMANO,cabeza:20});
  // Hablando no gesticula a lo grande: los codos no pasan del ángulo recto, ni se encoge de hombros.
  dentro('hablando',mide(FASES.habla(),30),{codo:95,muneca:40,hombro:4,torso:6});
  // Con el ratón en una esquina de la ventana se vuelve hacia él, sin torcer el cuello.
  for(const [x,y] of [[1,1],[-1,-1],[1,-1]]){
    dentro(`en espera, con el ratón en (${x}, ${y})`,mide(()=>({fase:'espera',mira:{x,y}}),30),{...HUMANO,cabeza:32});
    const voz=charla(4);
    dentro(`hablando, con el ratón en (${x}, ${y})`,mide(t=>({fase:'habla',voz:voz(t),mira:{x,y}}),30),{...HUMANO,cabeza:32});
  }
  // Cada gesto, en cada cosa que esté haciendo y se la vea de cerca o entera, con el ratón donde peor viene.
  for(const g of G.GESTOS)for(const fase of ['espera','piensa','habla'])for(const encuadre of [0,.5,1]){
    const voz=charla(4), signo=g==='senala_derecha'?-1:1;
    const mas=mide(t=>({fase,voz:fase==='habla'?voz(t):0,encuadre,mira:{x:signo,y:1}}),9,{actos:[[4,a=>assert.ok(a.gesto(g))]]});
    dentro(`${g}, en ${fase}, encuadre ${encuadre}`,mas,{...HUMANO,cabeza:50,...DEL_CUERPO[g]});
  }
});

test('Nada da saltos: de un cuadro al siguiente ningún hueso gira de golpe, tampoco al marcar un acento o al empezar un gesto',()=>{
  const TOPE=7;       // grados por cuadro a 60 por segundo: un brazo que sube deprisa anda por los 5
  for(const [fase,entrada] of Object.entries(FASES)){
    const s=saltos(), a=G.crea(reposo,{azar:azar(7)});
    corre(a,fase==='habla'?40:14,entrada(),s.mira);
    assert.ok(s.peor.grados<TOPE,`${fase}: ${s.peor.hueso} gira ${s.peor.grados.toFixed(1)} grados en un cuadro (a los ${s.peor.t.toFixed(2)} s)`);
  }
  // Hablando marca los acentos con las manos: se tiene que notar, pero un golpe de mano no es un salto.
  for(const semilla of [3,7,19]){
    const s=saltos(), a=G.crea(reposo,{azar:azar(semilla)}), voz=charla(semilla+1);
    corre(a,40,t=>({fase:'habla',voz:voz(t)}),s.mira);
    assert.ok(s.peor.grados<TOPE,`hablando (azar ${semilla}): ${s.peor.hueso} gira ${s.peor.grados.toFixed(1)} grados en un cuadro`);
  }
  for(const g of G.GESTOS)for(const fase of ['espera','piensa','habla'])for(const ancho of [undefined,.37*TALLA,.2*TALLA]){
    const s=saltos(), a=G.crea(reposo,{azar:azar(7)}), voz=charla(4);
    corre(a,9,t=>({fase,voz:fase==='habla'?voz(t):0,encuadre:.5,ancho}),s.mira,{actos:[[4,a=>a.gesto(g)]]});
    assert.ok(s.peor.grados<TOPE,`${g}, en ${fase}: ${s.peor.hueso} gira ${s.peor.grados.toFixed(1)} grados en un cuadro (a los ${s.peor.t.toFixed(2)} s)`);
  }
  // Y las formas de la cara tampoco: ninguna cambia de golpe (un parpadeo cierra en una décima de segundo).
  const a=G.crea(reposo,{azar:azar(7)}), voz=nivelReal();
  let antes=null, peor={cambio:0,forma:''};
  corre(a,dura_leida+2,t=>({fase:t<dura_leida?'habla':'espera',voz:t<dura_leida?voz(t):0}),s=>{
    if(antes)for(const n in s.formas){const d=Math.abs(s.formas[n]-(antes[n]||0));if(d>peor.cambio)peor={cambio:d,forma:n}}
    antes=Object.assign({},s.formas);
  });
  assert.ok(peor.cambio<.36,`${peor.forma} cambia ${peor.cambio.toFixed(2)} en un cuadro`);
});

test('Al cambiar de fase tampoco: ni la cabeza ni los hombros se van de sitio en un cuadro, aunque a cada hueso le toque poco',()=>{
  // Hueso a hueso no se nota: lo que gira el torso se reparte entre tres. Se mira dónde acaba la cabeza y lo que gira el
  // pecho en el mundo. Yendo de una postura a otra la cabeza avanza un par de milímetros por cuadro, y coge y pierde esa
  // velocidad poco a poco: en un salto avanza de golpe, y al cuadro siguiente se para.
  const FASE=['espera','oye','piensa','habla'];
  for(const calma of [false,true])for(const de of FASE)for(const a_ of FASE){
    if(de===a_)continue;
    const voz=charla(6), a=G.crea(reposo,{azar:azar(9),calma}), peor={cabeza:0,golpe:0,pecho:0};
    let antes=null, iba=null;
    corre(a,8,t=>{const fase=t<4?de:a_;return {fase,voz:fase==='habla'?voz(t):0,encuadre:0,ancho:.2*TALLA}},(s,t)=>{
      if(t<3.5)return;
      const P=pose(s);
      if(antes){
        const va=E.resta(P.sitio.Head,antes.sitio.Head);
        peor.cabeza=Math.max(peor.cabeza,E.largo(va)/TALLA);
        if(iba)peor.golpe=Math.max(peor.golpe,E.largo(E.resta(va,iba))/TALLA);
        iba=va;
        peor.pecho=Math.max(peor.pecho,E.entre(antes.mundo.Spine2,P.mundo.Spine2));
      }
      antes=P;
    });
    const caso=`de ${de} a ${a_}${calma?', con menos movimiento':''}`;
    assert.ok(peor.cabeza<.003,`${caso}: la cabeza se va ${(peor.cabeza*1000).toFixed(1)} mm en un cuadro`);
    assert.ok(peor.golpe<.0006,`${caso}: la cabeza arranca o para de golpe (${(peor.golpe*1000).toFixed(2)} mm de un cuadro a otro)`);
    assert.ok(peor.pecho<.25,`${caso}: el torso gira ${peor.pecho.toFixed(2)} grados en un cuadro`);
  }
});

test('Todo gesto vuelve al reposo: acabado, queda como si no lo hubiera hecho; y mientras, se ve',()=>{
  assert.deepEqual([...G.GESTOS].sort(),Object.keys(G._.GESTOS).sort());
  for(const g of G.GESTOS)for(const fase of ['espera','habla','piensa']){
    const dura=G._.GESTOS[g].dura, cuando=3;
    const graba=con=>{
      const a=G.crea(reposo,{azar:azar(31)}), voz=charla(6), vistos={mientras:[]};
      corre(a,cuando+dura+1.2,t=>({fase,voz:fase==='habla'?voz(t):0,encuadre:1}),(s,t,i)=>{
        const visto=()=>copia({giros:s.giros,cadera:s.cadera,formas:s.formas,haciendo:a.haciendo()});
        if(i%4===0&&t>cuando+dura*.1&&t<cuando+dura*.9)vistos.mientras.push(visto());
        for(const [nombre,cuanto] of [['fin',cuando+dura+.05],['luego',cuando+dura+1.1]])
          if(!vistos[nombre]&&t>=cuanto)vistos[nombre]=visto();
      },{actos:con?[[cuando,a=>assert.equal(a.gesto(g),true)]]:[]});
      return vistos;
    };
    const con=graba(true), sin=graba(false);
    const difiere=(a,b)=>Math.max(...Object.keys(a.giros).map(n=>E.entre(a.giros[n],b.giros[n])),
                                  ...Object.keys(a.formas).map(n=>Math.abs(a.formas[n]-(b.formas[n]||0))*50));
    // Se mira todo lo que dura, y no un instante: al asentir o al negar, la cabeza pasa por su sitio a medio gesto.
    assert.ok(con.mientras.length>8&&con.mientras.every(s=>s.haciendo===g));
    const nota=Math.max(...con.mientras.map((s,i)=>difiere(s,sin.mientras[i])));
    assert.ok(nota>3,`${g}, en ${fase}: mientras lo hace, se nota (${nota.toFixed(1)})`);
    for(const momento of ['fin','luego']){
      assert.equal(con[momento].haciendo,'');
      assert.ok(difiere(con[momento],sin[momento])<1e-6,`${g}, en ${fase}: acabado, como si nada (${momento}: ${difiere(con[momento],sin[momento])})`);
      assert.deepEqual(con[momento].cadera,sin[momento].cadera);
    }
  }
  // Mientras hace uno no empieza otro, y uno que no existe no es nada.
  const a=G.crea(reposo,{azar:azar(1)});
  a.paso(1/60,{});
  assert.equal(a.gesto('saluda'),true);
  assert.equal(a.gesto('niega'),false);
  assert.equal(a.haciendo(),'saluda');
  for(const no of ['vuela','',undefined,null,7,'constructor','toString'])assert.equal(G.crea(reposo,{azar:azar(1)}).gesto(no),false,String(no));
});

test('Los gestos se hacen donde se vean: la mano no se sale de lo que se ve, y de cerca no asoma a medias',()=>{
  const DE_BRAZOS=['saluda','encoge','pulgar','senala_izquierda','senala_derecha'];
  // Lo que más se aparta del centro una mano (hasta la última falange, y un par de centímetros de yema) durante un gesto,
  // tal y como lo ve la cámara: está a `camara` de ella, y lo que se adelanta hacia allí se ve más grande y más afuera.
  const ojos_z=(H.LeftEye.sitio[2]+H.RightEye.sitio[2])/2;
  const aparta=(g,ancho,{fase='espera',camara=Infinity}={})=>{
    const a=G.crea(reposo,{azar:azar(7)});
    let lejos=0, sube=0, colgaba=null;
    corre(a,3+G._.GESTOS[g].dura,()=>({fase,voz:fase==='habla'?.4:0,encuadre:.5,ancho}),(s,t)=>{
      if(t<2.5)return;
      const P=pose(s);
      if(!colgaba)colgaba=P.sitio;
      for(const L of ['Left','Right']){
        // (y el codo, con lo que abulta la manga: al saludar es él quien más se aparta)
        for(const [n,bulto] of [...MANOS(L).map(n=>[n,.022]),[L+'ForeArm',.045]]){
          const [x,,z]=P.sitio[n];lejos=Math.max(lejos,(Math.abs(x-CENTRO)+bulto*TALLA)/(1-(z-ojos_z)/camara));
        }
        sube=Math.max(sube,E.largo(E.resta(P.sitio[L+'Hand'],colgaba[L+'Hand'])));
      }
    },{actos:[[2.5,a=>a.gesto(g)]]});
    return {lejos,sube};
  };
  // De medio cuerpo y entera (lo que deja ver a cada lado cada encuadre de ui/cuerpo.js, más o menos, con su cámara: abarca
  // 22 grados de arriba abajo, y el ancho es el alto por el talle de la lente): la mano, dentro, esté en lo que esté.
  for(const g of DE_BRAZOS)for(const [ancho,talle] of [[.37,.8],[.52,.56],[.8,.56]].map(([a,t])=>[a*TALLA,t]))for(const fase of ['espera','habla','piensa']){
    const {lejos,sube}=aparta(g,ancho,{fase,camara:ancho/talle/Math.tan(11*Math.PI/180)}), caso=`${g}, en ${fase}, con ${(ancho/TALLA).toFixed(2)} a cada lado`;
    if(fase==='espera')assert.ok(sube>.15*TALLA,`${caso}: el gesto se hace (la mano se mueve ${(sube/TALLA).toFixed(2)})`);
    assert.ok(lejos<=ancho,`${caso}: la mano no sale de lo que se ve (llega a ${(lejos/TALLA).toFixed(3)})`);
  }
  // Sin decirle cuánto se ve, lo hace a sus anchas; con sitio de sobra, igual.
  for(const g of DE_BRAZOS)assert.ok(Math.abs(aparta(g,undefined).lejos-aparta(g,2*TALLA).lejos)<1e-9);
  assert.ok(aparta('saluda',undefined).lejos>aparta('saluda',.37*TALLA).lejos+.03*TALLA,'con poco sitio, la mano que saluda va más cerca de la cara');
  // Tan de cerca que la mano no cabría (el rostro): los brazos se quedan donde estaban, y el gesto, en la cara y la cabeza.
  for(const g of DE_BRAZOS){
    const graba=con=>{
      const a=G.crea(reposo,{azar:azar(7)});
      let visto=null;
      corre(a,.5+G._.GESTOS[g].dura*.5,()=>({fase:'espera',encuadre:0,ancho:.2*TALLA}),s=>{visto=copia({giros:s.giros,formas:s.formas})},{actos:con?[[.5,a=>a.gesto(g)]]:[]});
      return visto;
    };
    const con=graba(true), sin=graba(false);
    for(const L of ['Left','Right'])for(const n of [L+'Shoulder',L+'Arm',L+'ForeArm',...MANOS(L)])
      assert.ok(E.entre(con.giros[n],sin.giros[n])<1e-6,`${g}, de cerca: ${n} no se mueve`);
    const cabeza=E.entre(con.giros.Head,sin.giros.Head), cara=Math.max(...Object.keys(con.formas).map(n=>Math.abs(con.formas[n]-(sin.formas[n]||0))));
    assert.ok(cabeza>.5||cara>.1,`${g}, de cerca: se nota en la cabeza o en la cara`);
  }
});

test('Al señalar se le ve el antebrazo: ni apunta a la cámara ni parece que la mano le salga del codo',()=>{
  for(const [g,L,signo] of [['senala_izquierda','Left',1],['senala_derecha','Right',-1]])for(const ancho of [.37,.41,.52,.8]){
    const a=G.crea(reposo,{azar:azar(7)});
    corre(a,1+G._.GESTOS[g].dura*.5,()=>({fase:'espera',encuadre:.6,ancho:ancho*TALLA}),null,{actos:[[1,a=>a.gesto(g)]]});
    const P=pose(a.paso(0,{fase:'espera',encuadre:.6,ancho:ancho*TALLA})), caso=`${g}, con ${ancho} a cada lado`;
    const codo=P.sitio[L+'ForeArm'], muneca=P.sitio[L+'Hand'], yema=P.sitio[L+'HandIndex3'], ante=E.resta(muneca,codo);
    assert.ok(Math.hypot(ante[0],ante[1])/E.largo(ante)>.5,`${caso}: de frente se ve ${(Math.hypot(ante[0],ante[1])/E.largo(ante)).toFixed(2)} del antebrazo`);
    assert.ok((muneca[0]-codo[0])*signo>.02*TALLA,`${caso}: la mano, más afuera que el codo (${((muneca[0]-codo[0])*signo/TALLA).toFixed(3)})`);
    const dedo=E.uno(E.resta(yema,P.sitio[L+'HandIndex1']));
    assert.ok(dedo[0]*signo>.5,`${caso}: el dedo apunta a su lado (${(dedo[0]*signo).toFixed(2)})`);
  }
});

// Cuántas veces abre y cierra: sube de .45 y vuelve a bajar de .2.
function aperturas(serie){
  let n=0, arriba=false;
  for(const {boca} of serie){if(!arriba&&boca>.45){arriba=true;n++}else if(arriba&&boca<.2)arriba=false}
  return n;
}
const parte=(serie,cumple)=>serie.filter(cumple).length/serie.length;
// Una tanda hablando: de cada cuadro, cuánto abre la boca y lo que pesan las formas de los labios.
function habla(nivel,segundos,{hz=60,semilla=7,fase='habla',calla=Infinity,opciones={}}={}){
  const a=G.crea(reposo,{azar:azar(semilla),...opciones}), serie=[];
  corre(a,segundos,t=>({fase:t<calla?fase:'espera',voz:nivel(t)}),(s,t)=>{
    const labios={};for(const n of LABIOS)labios[n]=s.formas[n]||0;
    serie.push({t,boca:a.boca(),sale:s.boca,labios,abre:Math.max(...Object.values(labios))});
  },{hz});
  return serie;
}

test('La boca abre con la voz y cierra del todo al callar, suene fuerte o floja y a 30 o a 60 cuadros',()=>{
  for(const [gana,hz] of [[1,60],[1,30],[.12,60]]){
    const serie=habla(nivelReal(gana),dura_leida,{hz}), caso=`a ${hz} Hz con la voz por ${gana}`;
    const hablando=serie.filter(s=>suena(s.t)), callada=serie.filter(s=>!suena(s.t)&&!suena(s.t-.2)&&!suena(s.t-.1));
    assert.ok(hablando.length>hz*5&&callada.length>hz,`${caso}: la muestra tiene de las dos cosas`);
    const por_segundo=aperturas(hablando)/(hablando.length/hz);
    assert.ok(por_segundo>=2.5&&por_segundo<=6.5,`${caso}: abre y cierra a ritmo de habla: ${por_segundo.toFixed(1)}/s`);
    assert.ok(Math.max(...hablando.map(s=>s.boca))>.85,`${caso}: llega a abrirse del todo`);
    assert.ok(parte(hablando,s=>s.boca>.5)>.2,`${caso}: pasa un buen rato abierta: ${parte(hablando,s=>s.boca>.5).toFixed(2)}`);
    // Lo que se ve: la mandíbula baja y los labios toman su forma; y lo que devuelve cada cuadro es lo que dice boca().
    assert.ok(Math.max(...hablando.map(s=>s.labios.jawOpen))>.2,`${caso}: la mandíbula baja`);
    assert.ok(Math.max(...hablando.map(s=>s.abre))>.6,`${caso}: los labios toman la forma de lo que dice`);
    assert.ok(serie.every(s=>s.sale===s.boca));
    // En los silencios, cerrada: ni la boca ni ninguna forma de los labios.
    assert.ok(parte(callada,s=>s.boca>.05)<.02,`${caso}: en los silencios, cerrada: ${parte(callada,s=>s.boca>.05).toFixed(3)}`);
    assert.ok(parte(callada,s=>s.abre>.05)<.02,`${caso}: y los labios, juntos: ${parte(callada,s=>s.abre>.05).toFixed(3)}`);
  }
  // Al acabar de hablar no queda nada: en menos de medio segundo, cero de verdad, y así sigue.
  for(const hz of [60,30,20]){
    const voz=charla(9), serie=habla(t=>t<5?voz(t):0,8,{hz,calla:5.2});
    const antes=serie.filter(s=>s.t>4&&s.t<5), luego=serie.filter(s=>s.t>5.5);
    assert.ok(Math.max(...antes.map(s=>s.boca))>.5,'estaba hablando');
    assert.ok(luego.every(s=>s.boca===0&&s.abre===0),`a ${hz} Hz: al callar cierra del todo (queda ${Math.max(...luego.map(s=>Math.max(s.boca,s.abre)))})`);
  }
  // Cortada a media sílaba (la persona la calla): también cierra, sin quedarse a medias.
  const voz=charla(9), cortada=habla(voz,6,{calla:3.03});
  assert.ok(cortada.filter(s=>s.t>3.5).every(s=>s.boca===0&&s.abre===0));
});

test('Los labios no tiemblan: llegue la voz a 10 o a 30 veces por segundo, a saltos o con ruido, se mueven a ritmo de sílabas',()=>{
  const ruido=azar(77);
  const voces={
    'un nivel cada 100 ms (10 por segundo)':(()=>{const r=azar(5);let v=0, hasta=-1;return t=>{if(t>=hasta){v=.15+r()*.6;hasta=t+.1}return v}})(),
    'un nivel cada 33 ms (30 por segundo)':(()=>{const r=azar(5);let v=0, hasta=-1;return t=>{if(t>=hasta){v=.15+r()*.6;hasta=t+.033}return v}})(),
    'ruido en cada cuadro':()=>.2+ruido()*.6,
    'la voz medida de verdad':t=>nivelReal()(t%dura_leida),
    'un nivel fijo':()=>.4,
  };
  for(const [caso,nivel] of Object.entries(voces)){
    const serie=habla(nivel,12).filter(s=>s.t>1);
    // Cuántas veces cambia de sentido la mandíbula (de abrir a cerrar o al revés) con algún recorrido: con temblor serían decenas.
    let vueltas=0, sentido=0, extremo=serie[0].labios.jawOpen;
    for(const s of serie){
      const v=s.labios.jawOpen;
      if(sentido>=0&&v<extremo-.02){if(sentido>0)vueltas++;sentido=-1;extremo=v}
      else if(sentido<=0&&v>extremo+.02){if(sentido<0)vueltas++;sentido=1;extremo=v}
      else if((sentido>0&&v>extremo)||(sentido<0&&v<extremo))extremo=v;
    }
    const por_segundo=vueltas/11;
    assert.ok(por_segundo<=14,`${caso}: la mandíbula cambia de sentido ${por_segundo.toFixed(1)} veces por segundo`);
    assert.ok(aperturas(serie)/11>=2&&aperturas(serie)/11<=7,`${caso}: ${(aperturas(serie)/11).toFixed(1)} sílabas por segundo`);
  }
});

test('La boca es de su voz: oyendo, pensando o en espera no se mueve, suene lo que suene',()=>{
  for(const fase of ['oye','piensa','espera']){
    const serie=habla(charla(3),6,{fase});
    assert.ok(serie.every(s=>s.boca===0&&s.abre===0),`${fase}: la boca, cerrada`);
  }
});

test('Pensando se lleva la mano a la barbilla, sin prisa, con el otro brazo cruzado debajo; y al acabar vuelve',()=>{
  const a=G.crea(reposo,{azar:azar(7)});
  // Dónde tiene la barbilla: por debajo de los ojos, llevada por la cabeza.
  const ojos=[0,1,2].map(i=>(H.LeftEye.sitio[i]+H.RightEye.sitio[i])/2), barbilla0=[ojos[0],ojos[1]-.105*TALLA,ojos[2]+.016*TALLA];
  const barbilla=P=>{const D=E.q_por(P.mundo.Head,E.q_inv(H.Head.mundo)), r=E.q_gira(D,E.resta(barbilla0,H.Head.sitio));return P.sitio.Head.map((x,i)=>x+r[i])};
  const momentos={}, reposo_brazos=copia(a.paso(1/60,{fase:'espera'}).giros);
  corre(a,16,t=>({fase:t<1?'espera':t<9?'piensa':'espera'}),(s,t)=>{
    for(const m of [2.4,3.2,6,8.9,13])if(!momentos[m]&&t>=m)momentos[m]={P:pose(s),giros:copia(s.giros),peso:a.brazos().piensa};
  });
  const lejos=m=>E.largo(E.resta(momentos[m].P.sitio.RightHandMiddle1,barbilla(momentos[m].P)))/TALLA;
  // Un pensamiento corto no la mueve: tarda en llevarse la mano a la cara, y cuando va, va sin prisa.
  assert.equal(momentos[2.4].peso,0,'al segundo y medio de pensar, los brazos siguen donde estaban');
  assert.ok(momentos[3.2].peso>.2&&momentos[3.2].peso<.85,`al poco, va de camino (${momentos[3.2].peso.toFixed(2)})`);
  assert.ok(lejos(6)<.07,`pensando, los nudillos junto a la barbilla: a ${lejos(6).toFixed(3)}`);
  assert.ok(lejos(8.9)<.07,'y ahí sigue, con la cabeza donde la lleve');
  const P=momentos[6].P;
  assert.ok(P.sitio.RightHand[1]>H.RightArm.sitio[1]-.02*TALLA,'la mano derecha, a la altura de la cara');
  assert.ok(E.largo(E.resta(P.sitio.LeftHand,P.sitio.RightForeArm))<.16*TALLA,'la izquierda, bajo el codo derecho');
  assert.ok(P.sitio.LeftHand[0]<CENTRO,'cruzada por delante');
  assert.ok(P.sitio.LeftHand[2]>H.Spine2.sitio[2]+.08*TALLA&&P.sitio.RightHand[2]>H.Spine2.sitio[2]+.08*TALLA,'las dos por delante del cuerpo, no dentro');
  // Al acabar de pensar, los brazos vuelven a su sitio.
  assert.ok(lejos(13)>.3,'la mano se ha ido de la cara');
  for(const L of ['Left','Right'])for(const n of ['Arm','ForeArm','Hand'])
    assert.ok(E.entre(momentos[13].giros[L+n],reposo_brazos[L+n])<3,`${L+n} ha vuelto (${E.entre(momentos[13].giros[L+n],reposo_brazos[L+n]).toFixed(1)} grados)`);
});

test('Pensando de cerca, la mano no se lleva a la barbilla: asomaría cortada por el borde',()=>{
  const giros=ancho=>{const a=G.crea(reposo,{azar:azar(7)});const s=corre(a,8,t=>({fase:t<1?'espera':'piensa',encuadre:0,ancho}));return {giros:copia(s.giros),peso:a.brazos().piensa}};
  const cerca=giros(.18*TALLA), medio=giros(.4*TALLA);
  assert.equal(cerca.peso,0,'con solo el rostro a la vista, los brazos no se mueven');
  assert.ok(medio.peso>.95,'de medio cuerpo, sí');
  assert.ok(E.entre(cerca.giros.RightForeArm,medio.giros.RightForeArm)>30);
  // Y si la cámara se acerca mientras piensa, la baja.
  const a=G.crea(reposo,{azar:azar(7)});
  corre(a,14,t=>({fase:'piensa',encuadre:t<6?.5:0,ancho:(t<6?.4:.18)*TALLA}));
  assert.ok(a.brazos().piensa<.01);
});

test('Al hablar acompaña con las manos sin subirlas del pecho, sin cruzarlas ni juntarlas, y al callar las baja',()=>{
  for(const semilla of [3,7,19,40]){
    const a=G.crea(reposo,{azar:azar(semilla)}), voz=charla(semilla+2);
    let alta=-Infinity, cerca=Infinity, cruza=Infinity, movidas=0, atras=Infinity, n=0;
    corre(a,40,t=>({fase:'habla',voz:voz(t)}),s=>{
      const P=pose(s), I=P.sitio.LeftHand, D=P.sitio.RightHand;
      for(const L of ['Left','Right']){
        alta=Math.max(alta,(P.sitio[L+'Hand'][1]-H[L+'Arm'].sitio[1])/TALLA);
        // la mano levantada va por delante del cuerpo (colgando en reposo, va a su lado)
        if(P.sitio[L+'Hand'][1]>H[L+'Hand'].sitio[1]+.08*TALLA)atras=Math.min(atras,(P.sitio[L+'Hand'][2]-H.Spine2.sitio[2])/TALLA);
      }
      cerca=Math.min(cerca,E.largo(E.resta(I,D))/TALLA);
      cruza=Math.min(cruza,(I[0]-CENTRO)/TALLA,(CENTRO-D[0])/TALLA);
      if(a.brazos().bajoI>.5||a.brazos().altoD>.5||a.brazos().bajoD>.5||a.brazos().altoI>.5)movidas++;
      n++;
    });
    assert.ok(alta<-.12,`azar ${semilla}: las manos no suben del pecho (la más alta, a ${alta.toFixed(2)} del hombro)`);
    assert.ok(cruza>.02,`azar ${semilla}: cada mano en su lado (${cruza.toFixed(3)})`);
    assert.ok(cerca>.12,`azar ${semilla}: sin juntarlas (${cerca.toFixed(2)})`);
    assert.ok(atras>.1,`azar ${semilla}: las manos levantadas, por delante del cuerpo (${atras.toFixed(2)})`);
    assert.ok(movidas/n>.2&&movidas/n<.9,`azar ${semilla}: gesticula parte del tiempo, no todo (${(movidas/n).toFixed(2)})`);
  }
  // Al callar (o al dejar de hablar) las manos vuelven abajo: a donde le cuelgan en reposo. (No a donde las trae el modelo,
  // que viene con los brazos abiertos en A: ese no es un sitio en el que ella las tenga nunca.)
  const cuelgan=pose(G.crea(reposo,{azar:azar(7),calma:true}).paso(1/60,{fase:'espera'})).sitio;
  for(const L of ['Left','Right'])assert.ok(cuelgan[L+'Hand'][1]<H[L+'Arm'].sitio[1]-.4*TALLA,'en reposo, los brazos le cuelgan');
  const a=G.crea(reposo,{azar:azar(7)}), voz=charla(9);
  const lejos=s=>{const P=pose(s);return Math.max(...['Left','Right'].map(L=>E.largo(E.resta(P.sitio[L+'Hand'],cuelgan[L+'Hand']))))/TALLA};
  let hablando=0;
  const fin=corre(a,34,t=>({fase:t<30?'habla':'espera',voz:t<30?voz(t):0}),(s,t)=>{if(t<30)hablando=Math.max(hablando,lejos(s))});
  assert.ok(hablando>.15,`hablando las sube (${hablando.toFixed(3)})`);
  assert.ok(lejos(fin)<.04,`acabado de hablar, las manos abajo (a ${lejos(fin).toFixed(3)} de donde cuelgan)`);
  assert.deepEqual(copia(a.brazos()),{bajoD:0,bajoI:0,altoD:0,altoI:0,piensa:0},'y ni rastro de las posturas de hablar');
});

test('Al hablar, los dedos de una mano no se meten en los de la otra',()=>{
  // La distancia entre dos falanges, como los tramos que son (de un hueso al siguiente, y la última, otro tanto).
  const entre_tramos=(a,b,c,d)=>{
    const u=E.resta(b,a), v=E.resta(d,c), w=E.resta(a,c), A=E.punto(u,u), B=E.punto(u,v), C=E.punto(v,v), D=E.punto(u,w), F=E.punto(v,w), n=A*C-B*B;
    const k=x=>Math.max(0,Math.min(1,x));
    let s=n>1e-12?k((B*F-C*D)/n):0, t=k((B*s+F)/C);
    s=k((B*t-D)/A);
    return E.largo(w.map((x,i)=>x+u[i]*s-v[i]*t));
  };
  const falanges=(P,L)=>['Thumb','Index','Middle','Ring','Pinky'].flatMap(d=>[1,2,3].map(j=>{
    const a=P.sitio[`${L}Hand${d}${j}`], b=P.sitio[`${L}Hand${d}${j+1}`], c=P.sitio[`${L}Hand${d}${j-1}`];
    return [a,b||a.map((x,i)=>2*x-c[i])];
  }));
  for(const semilla of [3,19,40,130]){
    const a=G.crea(reposo,{azar:azar(semilla)}), voz=charla(semilla+2);
    let cerca=Infinity, juntas=0;
    corre(a,60,t=>({fase:'habla',voz:voz(t)}),(s,t,i)=>{
      const {bajoD,bajoI}=a.brazos();
      if(i%6||Math.min(bajoD,bajoI)<.3)return;
      juntas++;
      const P=pose(s), I=falanges(P,'Left'), D=falanges(P,'Right');
      for(const [p,q] of I)for(const [r,u] of D)cerca=Math.min(cerca,entre_tramos(p,q,r,u)/TALLA);
    });
    assert.ok(juntas>40,'la muestra tiene ratos con las dos manos abajo');
    assert.ok(cerca>.025,`azar ${semilla}: los dedos de una y otra, a ${(cerca*1000).toFixed(0)} mm`);      // un dedo abulta unos 15
  }
});

test('Una pausa entre frases no le baja las manos; un silencio largo, sí, y no las vuelve a subir en cuanto suena algo',()=>{
  const alto=a=>{const p=a.brazos();return Math.max(p.bajoD,p.bajoI,p.altoD,p.altoI)};
  // `calla`: segundos de silencio; `fluida`: a los .7 s la ventana la da por callada, y te atiende.
  const prueba=(semilla,calla,fluida)=>{
    const a=G.crea(reposo,{azar:azar(semilla)}), voz=charla(semilla);
    let t=0, sube=0;
    const anda=(segundos,entrada)=>corre(a,segundos,()=>entrada,()=>{t+=1/60});
    while(t<30&&!(alto(a)>.9)){anda(1/60,{fase:'habla',voz:.2+voz(t)})}
    if(alto(a)<=.9)return null;
    const antes=alto(a);
    let abajo=1;
    for(let c=0;c<calla;c+=1/60){anda(1/60,fluida&&c>.7?{fase:'oye',voz:0}:{fase:'habla',voz:0});abajo=Math.min(abajo,alto(a))}
    for(let c=0;c<1;c+=1/60){anda(1/60,{fase:'habla',voz:.4});sube=Math.max(sube,alto(a)-abajo)}
    return {antes,abajo,sube};
  };
  let vistas=0;
  for(const semilla of [3,7,19,23,31]){
    for(const [calla,fluida] of [[.3,false],[.45,false],[.8,false],[1,true]]){
      const r=prueba(semilla,calla,fluida);
      if(!r)continue;
      vistas++;
      assert.ok(r.abajo>.85,`azar ${semilla}: en una pausa de ${calla} s${fluida?' de la conversación fluida':''} las baja (a ${r.abajo.toFixed(2)})`);
    }
    const largo=prueba(semilla,2.6,false);
    if(!largo)continue;
    assert.ok(largo.abajo<.1,`azar ${semilla}: con ${2.6} s callada, abajo (${largo.abajo.toFixed(2)})`);
  }
  assert.ok(vistas>=12,`${vistas} pausas miradas`);
  // Con su voz de verdad, que tiene silencios de un cuarto de segundo a medio: ninguna mano sube recién bajada.
  for(const semilla of [3,7,19,23,31]){
    const a=G.crea(reposo,{azar:azar(semilla)}), voz=nivelReal(), hitos={Left:[],Right:[]}, estado={Left:false,Right:false};
    corre(a,60,t=>({fase:'habla',voz:voz(t%dura_leida)}),(s,t)=>{
      const p=a.brazos();
      for(const [L,peso] of [['Left',Math.max(p.bajoI,p.altoI)],['Right',Math.max(p.bajoD,p.altoD)]]){
        if(!estado[L]&&peso>.35){estado[L]=true;hitos[L].push(['sube',t])}
        else if(estado[L]&&peso<.15){estado[L]=false;hitos[L].push(['baja',t])}
      }
    });
    for(const L of ['Left','Right'])hitos[L].forEach(([que,t],i)=>{
      if(que==='sube'&&i)assert.ok(t-hitos[L][i-1][1]>.5,`azar ${semilla}: ${L} vuelve a subir ${(t-hitos[L][i-1][1]).toFixed(2)} s después de bajar (a los ${t.toFixed(1)} s)`);
    });
  }
});

test('Los pies no resbalan: plantados y planos en el suelo mientras el peso va de uno a otro',()=>{
  const estatura=H.Head.sitio[1]-Math.min(...reposo.map(h=>h.sitio[1]));
  for(const [fase,entrada] of Object.entries(FASES)){
    const a=G.crea(reposo,{azar:azar(7)});
    let pie=0, gira=0, cadera=0, quieta=true;
    corre(a,30,entrada(),s=>{
      const P=pose(s);
      for(const L of ['Left','Right']){
        pie=Math.max(pie,E.largo(E.resta(P.sitio[L+'Foot'],H[L+'Foot'].sitio)));
        gira=Math.max(gira,E.entre(H[L+'Foot'].mundo,P.mundo[L+'Foot']));
      }
      const va=E.largo(E.resta(P.sitio.Hips,H.Hips.sitio));
      cadera=Math.max(cadera,va);if(va>1e-5*estatura)quieta=false;
    });
    assert.ok(pie<.004*estatura,`${fase}: los tobillos se mueven ${(pie/estatura*100).toFixed(2)} % de su estatura`);
    assert.ok(gira<.05,`${fase}: los pies, planos (giran ${gira.toFixed(3)} grados)`);
    assert.ok(cadera<.02*estatura,`${fase}: la cadera se mece ${(cadera/estatura*100).toFixed(2)} % de su estatura`);
    assert.ok(!quieta,`${fase}: pero no está clavada: el peso va de un pie a otro`);
  }
  // Diciéndole a qué altura pisa (la suela, no el hueso más bajo), gira sobre ese punto: los tobillos se mueven aún menos.
  const mide=suelo=>{
    const a=G.crea(reposo,{azar:azar(7),suelo});
    let pie=0;
    corre(a,30,()=>({fase:'espera'}),s=>{const P=pose(s);pie=Math.max(pie,Math.abs(P.sitio.LeftFoot[0]-H.LeftFoot.sitio[0]))});
    return pie;
  };
  const bajo=Math.min(...reposo.map(h=>h.sitio[1]));
  assert.ok(mide(H.LeftFoot.sitio[1])<mide(bajo-.3*estatura)*.5,'cuanto más cerca del tobillo está el suelo que se le dice, menos se desliza de lado');
});

test('Parpadea como quien no piensa en ello: cada pocos segundos, deprisa, los dos ojos a la vez y cerrando del todo',()=>{
  const a=G.crea(reposo,{azar:azar(7)}), serie=[];
  corre(a,120,()=>({fase:'espera'}),(s,t)=>{serie.push({t,i:s.formas.eyeBlinkLeft,d:s.formas.eyeBlinkRight})});
  assert.ok(serie.every(s=>s.i===s.d),'los dos párpados a una');
  const cierres=[];
  let dentro=null;
  for(const s of serie){
    if(!dentro&&s.i>.6)dentro={desde:s.t,maximo:s.i};
    else if(dentro){dentro.maximo=Math.max(dentro.maximo,s.i);if(s.i<.6){dentro.dura=s.t-dentro.desde;cierres.push(dentro);dentro=null}}
  }
  const por_minuto=cierres.length/2;
  assert.ok(por_minuto>=6&&por_minuto<=30,`${por_minuto} parpadeos por minuto`);
  assert.ok(cierres.every(c=>c.maximo>.97),'cada parpadeo cierra del todo');
  assert.ok(cierres.every(c=>c.dura>.05&&c.dura<.3),`ninguno se queda con los ojos cerrados: el más largo, ${Math.max(...cierres.map(c=>c.dura)).toFixed(2)} s`);
  const abiertos=serie.filter(s=>!cierres.some(c=>s.t>=c.desde-.15&&s.t<=c.desde+c.dura+.25));
  assert.ok(abiertos.length>serie.length*.8&&abiertos.every(s=>s.i<.35),'y entre parpadeos, los ojos abiertos');
});

test('La cabeza: sigue al ratón, se la puede llevar a un sitio o dejarla clavada, y escuchando asiente',()=>{
  const a=G.crea(reposo,{azar:azar(7)});
  corre(a,6,()=>({fase:'espera',mira:{x:1,y:0}}));
  const a_la_izquierda=a.cabeza();
  assert.ok(a_la_izquierda.giro>.25,`con el ratón a su izquierda, se vuelve hacia él (${a_la_izquierda.giro.toFixed(2)})`);
  assert.ok(Math.abs(a_la_izquierda.grados-a_la_izquierda.giro*.5*180/Math.PI)<.5,'y dice cuántos grados son');
  corre(a,6,()=>({fase:'espera',mira:{x:-1,y:0}}));
  assert.ok(a.cabeza().giro<-.25,'y al otro lado, igual');
  // Llevarla a un sitio un rato (lo usa quien quiere que mire algo), y luego vuelve por su cuenta.
  const b=G.crea(reposo,{azar:azar(7),calma:true});
  b.paso(1/60,{});
  b.atiende(.8,.2,3);
  corre(b,2.5,()=>({fase:'espera'}));
  assert.ok(b.cabeza().giro>.6,`atiende a donde se le dice (${b.cabeza().giro.toFixed(2)})`);
  corre(b,5,()=>({fase:'espera'}));
  assert.ok(Math.abs(b.cabeza().giro)<.05,'y pasado el rato vuelve al frente');
  // Clavada: exactamente donde se le diga, hasta que se suelte.
  b.clava({giro:.3,cabeceo:-.1,ladeo:0,ojos:0,ojos_y:0});
  corre(b,1,()=>({fase:'habla',voz:.5,mira:{x:-1,y:1}}));
  assert.equal(b.cabeza().giro,.3);assert.equal(b.cabeza().cabeceo,-.1);
  b.clava(null);
  corre(b,3,()=>({fase:'espera'}));
  assert.ok(Math.abs(b.cabeza().giro)<.05);
  // Escuchando da alguna cabezada; y al pasar de escuchar a otra cosa, asiente: te ha entendido.
  const c=G.crea(reposo,{azar:azar(7)});
  let cabezadas=0, antes=0, sube=false;
  corre(c,20,()=>({fase:'oye',voz:.3}),()=>{const v=c.cabeza().cabeceo;if(v>antes+.002&&!sube&&v>.3){cabezadas++;sube=true}else if(v<antes)sube=false;antes=v});
  assert.ok(cabezadas>=2&&cabezadas<=12,`escuchando 20 segundos da ${cabezadas} cabezadas`);
  c.paso(1/60,{fase:'piensa'});
  assert.equal(c.haciendo(),'asiente');
});

test('Los dedos en reposo: los de la hoja de diseño si los trae; si no, la mano suelta, con una curva suave',()=>{
  const dedos=reposo.filter(h=>/Hand(Thumb|Index|Middle|Ring|Pinky)\d/.test(h.nombre));
  assert.ok(dedos.length>=20,'el modelo trae los dedos');
  const en_reposo=postura=>{
    const a=G.crea(reposo,{azar:azar(7),calma:true,postura});
    return {s:copia(corre(a,1,()=>({fase:'espera'}))),de_la_hoja:a.medidas().dedos_de_la_hoja};
  };
  // Lo que cada dedo gira en el mundo respecto de su mano, en una postura.
  const respecto_de_la_mano=(P,n)=>{const mano=n.replace(/Hand.*/,'Hand');return E.q_por(E.q_inv(E.q_por(P.mundo[mano],E.q_inv(H[mano].mundo))),E.q_por(P.mundo[n],E.q_inv(H[n].mundo)))};
  // Sin hoja, o con una que no dice nada de los dedos (van con la mano): la curva por defecto.
  const sin=en_reposo(null), muda={};
  for(const h of reposo)muda[h.nombre]=/Left/.test(h.nombre)?E.q_eje([0,0,1],.3):[0,0,0,1];
  assert.equal(sin.de_la_hoja,false);
  assert.equal(en_reposo(muda).de_la_hoja,false,'unos dedos que solo van con la mano no son una postura de dedos');
  for(const d of dedos){
    const gira=E.entre(d.local,sin.s.giros[d.nombre]);
    assert.ok(gira>1&&gira<40,`${d.nombre}: algo cerrado, sin llegar a puño (${gira.toFixed(1)} grados)`);
  }
  for(const L of ['Left','Right']){
    const cierra=d=>E.entre(H[L+'Hand'+d+'1'].local,sin.s.giros[L+'Hand'+d+'1']);
    assert.ok(cierra('Pinky')>cierra('Index'),`${L}: hacia el meñique, algo más cerrada`);
  }
  // Con una hoja que trae los dedos (cada falange gira lo suyo en el mundo), en reposo van como en la hoja.
  const hoja={}, eje=E.uno([.3,.1,1]);
  for(const h of reposo){
    const m=/Hand(Thumb|Index|Middle|Ring|Pinky)(\d)/.exec(h.nombre);
    hoja[h.nombre]=m?E.q_eje(eje,(/Left/.test(h.nombre)?1:-1)*.22*m[2]):[0,0,0,1];
  }
  const con=en_reposo(hoja);
  assert.equal(con.de_la_hoja,true);
  const P=pose(con.s);
  for(const d of dedos){
    const difiere=E.entre(respecto_de_la_mano(P,d.nombre),hoja[d.nombre]);
    assert.ok(difiere<.5,`${d.nombre}: como en la hoja (difiere ${difiere.toFixed(2)} grados)`);
  }
  // Y de ahí sigue pudiendo cerrar el puño (el pulgar hacia arriba) y volver.
  const a=G.crea(reposo,{azar:azar(7),calma:true,postura:hoja});
  let puno=0;
  corre(a,4,()=>({fase:'espera',encuadre:1}),s=>{puno=Math.max(puno,E.entre(H.RightHandMiddle2.local,s.giros.RightHandMiddle2))},{actos:[[.5,a=>a.gesto('pulgar')]]});
  assert.ok(puno>70,`con la hoja, el puño cierra (${puno.toFixed(0)} grados)`);
  const fin=pose(copia(corre(a,1,()=>({fase:'espera'}))));
  for(const d of dedos)assert.ok(E.entre(respecto_de_la_mano(fin,d.nombre),hoja[d.nombre])<.5,`${d.nombre}: vuelve a la hoja`);
  // La hoja que viaja con el modelo vale para lo uno o para lo otro, traiga o no los dedos.
  const real=JSON.parse(fs.readFileSync(path.join(UI,'liv-postura-hoja.json'),'utf8'));
  const trae=dedos.some(d=>real[d.nombre]&&real[d.padre]&&E.entre(real[d.padre],real[d.nombre])>2);
  assert.equal(en_reposo(real).de_la_hoja,trae);
});

test('Qué gesto pide una frase: por cómo empieza, con tildes o sin ellas, y una sola vez',()=>{
  const pide={'Hola, Alberto.':'saluda','¡Buenos días!':'saluda','Adiós, hasta luego.':'saluda','Gracias a ti.':'reverencia','De nada.':'reverencia',
    'No lo sé.':'encoge','Lo siento, no he podido.':'encoge','Hecho.':'pulgar','¡Listo! Ya está guardado.':'pulgar','Sí, claro.':'asiente','Claro que sí.':'asiente',
    'No, todavía no.':'niega','Todavía no.':'niega','Son las nueve y cuarto.':'','Nota guardada.':'','':'','Te lo digo, no lo sé.':''};
  for(const [frase,gesto] of Object.entries(pide))assert.equal(G.pista(frase),gesto,frase);
  // Las tildes cuentan donde cambian lo que se dice: "si" no es "sí", ni "no se" es "no sé". Sin tilde vale si ahí se acaba.
  Object.assign(pide,{'Si quieres, te lo leo.':'','Si no, lo dejo.':'','Sí quiero.':'asiente','Si, claro.':'asiente','SÍ':'asiente','No sé qué decirte.':'encoge',
    'No se.':'encoge','No se lo he dicho.':'niega','No lo se.':'encoge','Ya está hecho.':'pulgar','Ya esta tarde lo miro.':'','Buenas.':'saluda','Buenas ideas.':'',
    'Adios.':'saluda','Todavia no.':'niega','Vale.':'asiente','Valencia está a dos horas.':'','Nos vemos mañana.':'saluda','Noche despejada.':''});
  for(const [frase,gesto] of Object.entries(pide))assert.equal(G.pista(frase),gesto,frase);
  // Una tilde escrita aparte (la letra y luego su acento) es la misma tilde.
  assert.equal(G.pista('Si\u0301, claro.'),'asiente');
  // Lo que enseña, lo señala: hacia donde cae. Si no cae a ningún lado, no señala a nada.
  for(const frase of ['Mira.','Aquí tienes la foto.','Aquí lo tienes.','Ahí está.','Te lo enseño.','Te las dejo en pantalla.']){
    assert.equal(G.pista(frase),'',frase);assert.equal(G.pista(frase,0),'',frase);
    assert.equal(G.pista(frase,1),'senala_izquierda',frase);assert.equal(G.pista(frase,-1),'senala_derecha',frase);
  }
  assert.equal(G.pista('Hola.',1),'saluda');assert.equal(G.pista('Aquí hace frío.',1),'');
  assert.equal(G.pista(null),'');assert.equal(G.pista(undefined),'');
  for(const g of Object.values(pide))if(g)assert.ok(G.GESTOS.includes(g));
  // Lo que va a decir: si pide un gesto lo hace; si acaba de hacer otro, no encadena.
  const a=G.crea(reposo,{azar:azar(7)});
  corre(a,3,()=>({fase:'habla',voz:.4}));
  assert.equal(a.dice('Hola, Alberto.'),'saluda');
  assert.equal(a.haciendo(),'saluda');
  assert.equal(a.dice('Gracias.'),'','mientras saluda no hace otro');
  corre(a,3,()=>({fase:'habla',voz:.4}));
  assert.equal(a.haciendo(),'');
  assert.equal(a.dice('Gracias.'),'','recién acabado uno, no encadena otro');
  corre(a,2.6,()=>({fase:'habla',voz:.4}));
  assert.equal(a.dice('Son las nueve.'),'');
  assert.equal(a.dice('Gracias.'),'reverencia');
  corre(a,5,()=>({fase:'habla',voz:.4}));
  assert.equal(a.dice('Aquí tienes.',-1),'senala_derecha');
});

test('Al acabar de oírte asiente, y eso no le quita el gesto a lo que conteste, por deprisa que conteste',()=>{
  for(const piensa of [0,.1,.5,.9,1.5,2.4]){
    const a=G.crea(reposo,{azar:azar(7)});
    corre(a,3,()=>({fase:'oye',voz:.3}));
    a.paso(1/60,{fase:piensa?'piensa':'habla'});
    assert.equal(a.haciendo(),'asiente');
    if(piensa)corre(a,piensa,()=>({fase:'piensa'}));
    assert.equal(a.dice('¡Hola! Cuéntame.'),'saluda',`con ${piensa} s pensando`);
    corre(a,.1,()=>({fase:'habla',voz:.4}));
    assert.equal(a.haciendo(),'saluda');
  }
  // Si lo que contesta también es que sí, no asiente dos veces: ya lo está haciendo.
  const b=G.crea(reposo,{azar:azar(7)});
  corre(b,3,()=>({fase:'oye',voz:.3}));
  b.paso(1/60,{fase:'habla'});
  assert.equal(b.dice('Sí, claro.'),'asiente');
  corre(b,1,()=>({fase:'habla',voz:.4}));
  assert.equal(b.haciendo(),'');
  // En la conversación fluida, una pausa suya pasa un momento por oír: no le has dicho nada, y no asiente.
  const c=G.crea(reposo,{azar:azar(7)});
  corre(c,3,()=>({fase:'habla',voz:.4}));
  corre(c,.6,()=>({fase:'oye'}));
  c.paso(1/60,{fase:'habla',voz:.4});
  assert.equal(c.haciendo(),'');
});

test('A quien pide menos movimiento: ni vaivenes ni gestos por su cuenta; la boca y los párpados, sí',()=>{
  const a=G.crea(reposo,{azar:azar(7),calma:true}), voz=charla(5);
  let cadera=0, cabeza=0, brazos=0, boca=0, parpado=0;
  corre(a,40,t=>({fase:t<15?'espera':t<19?'piensa':'habla',voz:t<19?0:voz(t)}),(s,t)=>{
    cadera=Math.max(cadera,E.largo(s.cadera));
    if(t<15)cabeza=Math.max(cabeza,Math.abs(a.cabeza().giro));
    brazos=Math.max(brazos,...Object.values(a.brazos()));
    boca=Math.max(boca,s.boca);parpado=Math.max(parpado,s.formas.eyeBlinkLeft);
  });
  assert.equal(cadera,0,'la cadera, quieta');
  assert.ok(cabeza<.02,`en espera no mira a los lados (${cabeza})`);
  assert.equal(brazos,0,'ni gesticula al hablar ni se lleva la mano a la barbilla');
  assert.equal(a.dice('Hola.'),'','ni hace gestos por lo que dice');
  assert.ok(boca>.8,'la boca sí se mueve: habla');
  assert.ok(parpado>.97,'y parpadea');
  // En todo lo que hace, la cabeza va a su sitio y ahí se queda: ni asiente al dejar de oírte, ni da cabezadas mientras, ni
  // se mece al hablar.
  const b=G.crea(reposo,{azar:azar(7),calma:true}), otra=charla(8), FASE=['oye','piensa','oye','habla','oye','habla'];
  const cabezas=[];
  let hizo='';
  corre(b,48,t=>{const fase=FASE[Math.floor(t/8)%6];return {fase,voz:fase==='habla'?otra(t):.2}},(s,t)=>{
    hizo=hizo||b.haciendo();
    if(t%8>4)(cabezas[Math.floor(t/8)]=cabezas[Math.floor(t/8)]||[]).push(b.cabeza());
  });
  assert.equal(hizo,'','ni un gesto por su cuenta');
  FASE.forEach((fase,i)=>{for(const k of ['giro','cabeceo','ladeo']){
    const v=cabezas[i].map(c=>c[k]);
    assert.ok(Math.max(...v)-Math.min(...v)<.02,`${fase}: la cabeza, quieta (${k} va de ${Math.min(...v).toFixed(3)} a ${Math.max(...v).toFixed(3)})`);
  }});
});

test('Un esqueleto que no es de los suyos no lo mueve; y lo que mueve y las formas que usa, el modelo las trae',()=>{
  assert.equal(G.crea([],{}),null);
  assert.equal(G.crea(undefined),null);
  assert.equal(G.crea(reposo.filter(h=>h.nombre!=='LeftForeArm'),{}),null);
  for(const n of G.HACEN_FALTA)assert.ok(H[n],`el modelo trae el hueso ${n}`);
  // Sin los huesos que no hacen falta (los ojos, los pies, las falanges) sigue pudiendo.
  const justo=G.crea(reposo.filter(h=>G.HACEN_FALTA.includes(h.nombre)),{azar:azar(1)});
  assert.ok(justo&&justo.paso(1/60,{fase:'piensa'}).giros.Head);
  // Las formas de la cara: solo salen las que dice FORMAS, siempre entre 0 y 1, y el modelo las tiene todas.
  const del_modelo=new Set(json.meshes.flatMap(m=>(m.extras&&m.extras.targetNames)||[]));
  for(const n of G.FORMAS)assert.ok(del_modelo.has(n),`el modelo trae la forma ${n}`);
  const a=G.crea(reposo,{azar:azar(7)}), voz=charla(2), vistas=new Set();
  corre(a,60,t=>({fase:['espera','oye','piensa','habla'][Math.floor(t/5)%4],voz:voz(t),mira:{x:Math.sin(t*.7),y:Math.cos(t*.5)}}),s=>{
    for(const n in s.formas){vistas.add(n);assert.ok(s.formas[n]>=0&&s.formas[n]<=1,`${n}: ${s.formas[n]}`)}
    for(const n in s.giros){const q=s.giros[n];assert.ok(q.every(Number.isFinite)&&Math.abs(Math.hypot(...q)-1)<1e-6,`${n}: un giro de verdad`)}
  },{actos:G.GESTOS.map((g,i)=>[3+i*6.5,a=>a.gesto(g)])});
  for(const n of vistas)assert.ok(G.FORMAS.includes(n),`${n} no está entre las formas que dice usar`);
  assert.ok(vistas.size>20,'y usa unas cuantas');
});

// ----- lo que se le pide -----
// La cámara de ui/cuerpo.js, a ojo: 22 grados de arriba abajo, y lo que se ve de ella en cada encuadre (en metros de los suyos).
// Con la ventana en arco de `w` por `h` puntos, da lo que se ve a cada lado a esa altura y a esa distancia, como se lo da cuerpo.js.
const OJOS=[0,1,2].map(i=>(H.LeftEye.sitio[i]+H.RightEye.sitio[i])/2);
const VE={medio:{sobre:.17,alto:1.0,encuadre:.65},entero:{sobre:.17,alto:1.78,encuadre:1}};
function ventana(toma,w,h,r=w/2){
  const alto=VE[toma].alto*TALLA, arriba=OJOS[1]+VE[toma].sobre*TALLA, lejos=alto/2/Math.tan(11*Math.PI/180), media=E.arco(w,h,r);
  // un punto del mundo, en la ventana: [a cada lado del centro, desde el borde de arriba], en puntos
  const punto=([x,y,z])=>{const k=lejos/(lejos-(z-OJOS[2]));return [(x-CENTRO)*k*h/alto,h/2-(y-(arriba-alto/2))*k*h/alto]};
  const ancho=(y,z)=>{const [,abajo]=punto([0,y,z]);return media(abajo)*alto/h/(lejos/(lejos-(z-OJOS[2])))};
  return {punto,media,ancho,entrada:{fase:'espera',encuadre:VE[toma].encuadre,ancho}};
}
// Las yemas de una mano: no tienen hueso, y siguen a la última falange lo que mide ella.
const yemas=(P,L)=>['Thumb','Index','Middle','Ring','Pinky'].map(d=>{
  const a=P.sitio[L+'Hand'+d+'2'],b=P.sitio[L+'Hand'+d+'3'];return b.map((x,i)=>x+(x-a[i]))});
const pedido=nombre=>a=>assert.equal(a.pide(nombre),true,nombre);

test('La mano que saluda cabe entera en la ventana, que es un arco: con las yemas y un margen, también si es estrecha o baja',()=>{
  // [encuadre, ancho, alto, radio de las esquinas de arriba]: las dos de siempre, y otras más estrechas, más bajas y menos redondas.
  for(const [toma,w,h,r] of [['medio',400,500],['entero',280,500],['medio',224,280],['medio',250,400],['medio',224,400],['medio',400,320],['medio',400,500,60],
                             ['entero',200,400],['entero',160,400],['entero',300,300]])for(const como of ['dicho','pedido']){
    const v=ventana(toma,w,h,r), a=G.crea(reposo,{azar:azar(7)}), caso=`${toma}, ${w}x${h}, ${como}`;
    let sale=Infinity, sube=-Infinity, lados=[];
    corre(a,4,()=>v.entrada,(s,t)=>{
      if(t<.5)return;
      const P=pose(s);
      for(const y of [...yemas(P,'Right'),P.sitio.RightHand]){const [x,abajo]=v.punto(y);sale=Math.min(sale,v.media(abajo)-Math.abs(x),abajo)}
      sube=Math.max(sube,(P.sitio.RightHandMiddle3[1]-P.sitio.RightArm[1])/TALLA);
      if(t>1.2&&t<2.4)lados.push(P.sitio.RightHandMiddle3[0]-P.sitio.RightHand[0]);
    },{actos:[[.5,a=>como==='pedido'?a.pide('saluda'):a.gesto('saluda')]]});
    assert.ok(sale>.01*h,`${caso}: entre la yema y el borde quedan ${(sale/h*100).toFixed(1)} centésimas del alto`);
    assert.ok(sube>.04,`${caso}: y la mano está arriba, por encima del hombro (${sube.toFixed(2)})`);
    assert.ok(Math.max(...lados)-Math.min(...lados)>.08*TALLA,`${caso}: y la mueve de lado a lado`);
  }
  // Con sitio, la mano va junto a la cara; el arco solo la baja lo que haga falta.
  const alta=(v,g='saluda')=>{const a=G.crea(reposo,{azar:azar(7)});corre(a,1.4,()=>v.entrada,null,{actos:[[.1,a=>a.gesto(g)]]});return pose(a.paso(0,v.entrada)).sitio.RightHand[1]};
  assert.ok(alta(ventana('medio',900,500,0))>alta(ventana('medio',400,500))+.02*TALLA,'sin arco, más alta');
  // Si la ventana cambia de forma mientras saluda (o la cámara se acerca), la mano va a su nuevo sitio sin saltar.
  const ancha=ventana('medio',900,500,0), estrecha=ventana('medio',250,400), s=saltos(), a=G.crea(reposo,{azar:azar(7)});
  corre(a,4,t=>(t<1.5?ancha:estrecha).entrada,s.mira,{actos:[[.5,pedido('saluda')]]});
  assert.ok(s.peor.grados<7,`${s.peor.hueso} gira ${s.peor.grados.toFixed(1)} grados en un cuadro, a los ${s.peor.t.toFixed(2)} s`);
});

test('Lo que se le pide manda sobre lo que hacía por lo que decía, y lo que sigue diciendo ni lo corta ni encadena otro',()=>{
  for(const [antes,luego] of [['saluda','gira'],['encoge','reverencia'],['pulgar','saluda'],['senala_izquierda','aplaude'],['reverencia','baila'],['saluda','saluda']])for(const cuando of [.35,.9,1.5]){
    const a=G.crea(reposo,{azar:azar(7)}), voz=charla(4), s=saltos(), caso=`${antes} y, a los ${cuando} s, ${luego}`, dura=3+(antes===luego&&cuando<.8?0:cuando)+G._.GESTOS[luego].dura;     // (el mismo, recién empezado, es el que ya hacía)
    let acabo=0, otra='';
    corre(a,24,t=>({fase:'habla',voz:voz(t),encuadre:1}),(salida,t)=>{
      s.mira(salida,t);
      if(t>3+cuando+.05&&t<dura-.1)assert.equal(a.haciendo(),luego,`${caso}: a los ${t.toFixed(2)} s`);
      if(t>3+cuando+.05&&!acabo&&!a.haciendo())acabo=t;
      // va diciendo cosas que, de no haberle pedido nada, llevarían su gesto
      if(t>3+cuando+.05&&!otra&&a.dice(Math.floor(t*10)%2?'Hecho.':'Hola.'))otra=t;
    },{actos:[[3,a=>assert.equal(a.gesto(antes),true)],[3+cuando,pedido(luego)]]});
    assert.ok(s.peor.grados<7,`${caso}: ${s.peor.hueso} gira ${s.peor.grados.toFixed(1)} grados en un cuadro (a los ${s.peor.t.toFixed(2)} s)`);
    assert.ok(acabo&&otra-acabo>4,`${caso}: acaba, y descansa ${(otra-acabo).toFixed(1)} s antes de que una frase le pida otro`);
    assert.ok(otra-acabo<8,`${caso}: pero no se queda sin gestos`);
  }
  // Uno pedido no le quita el sitio a otro pedido, ni uno que no existe a nadie.
  const a=G.crea(reposo,{azar:azar(1)});
  a.paso(1/60,{});
  assert.equal(a.pedido(),false);
  for(const no of ['vuela','',undefined,null,7,'constructor','toString']){assert.equal(a.pide(no),false,String(no));assert.equal(a.puede(no),false,String(no))}
  assert.equal(a.haciendo(),'');
  assert.equal(a.pide('niega'),true);
  assert.equal(a.pedido(),true);
  assert.equal(a.pide('saluda'),false);
  assert.equal(a.gesto('saluda'),false);
  assert.equal(a.haciendo(),'niega');
  // Si le piden el que estaba empezando a hacer, sigue con él: ni para ni vuelve a empezar.
  const b=G.crea(reposo,{azar:azar(1)});
  corre(b,.4,()=>({fase:'habla',voz:.3}),null,{actos:[[.1,b=>b.gesto('saluda')],[.35,pedido('saluda')]]});
  corre(b,G._.GESTOS.saluda.dura-.4,()=>({fase:'habla',voz:.3}));
  assert.equal(b.haciendo(),'saluda');
  corre(b,.2,()=>({fase:'habla',voz:.3}));
  assert.equal(b.haciendo(),'','y lo hace una vez');
});

test('Los gestos que se le pueden pedir son los que son, y de cada uno se sabe desde dónde se ve',()=>{
  assert.deepEqual([...G.GESTOS].sort(),['aplaude','asiente','baila','encoge','gira','niega','pulgar','reverencia','saluda','senala_derecha','senala_izquierda']);
  assert.deepEqual(Object.fromEntries(G.GESTOS.map(g=>[g,G.se_ve(g)])),{saluda:'medio',asiente:'rostro',niega:'rostro',encoge:'medio',pulgar:'medio',senala_izquierda:'medio',
    senala_derecha:'medio',reverencia:'medio',gira:'entero',aplaude:'medio',baila:'entero'});
  // Pedidos, todos se ven y todos la dejan como estaba.
  for(const g of G.GESTOS)for(const fase of ['espera','habla']){
    const graba=con=>{
      const a=G.crea(reposo,{azar:azar(31)}), voz=charla(6);
      let nota=[];
      const s=corre(a,10,t=>({fase,voz:fase==='habla'?voz(t):0,encuadre:1}),s=>nota.push(copia(s.giros)),{actos:con?[[3,pedido(g)]]:[]});
      return {fin:copia(s),nota,haciendo:a.haciendo()};
    };
    const con=graba(true), sin=graba(false), difiere=(a,b)=>Math.max(...Object.keys(a).map(n=>E.entre(a[n],b[n])));
    assert.equal(con.haciendo,'');
    assert.ok(Math.max(...con.nota.map((c,i)=>i%6?0:difiere(c,sin.nota[i])))>(G._.GESTOS[g].dura_pedida?14:5),`${g}, en ${fase}: se nota`);
    assert.ok(difiere(con.fin.giros,sin.fin.giros)<1e-6,`${g}, en ${fase}: acaba como si nada`);
    assert.deepEqual(con.fin.cadera,sin.fin.cadera);
  }
});

// De un gesto de cuerpo entero, cuadro a cuadro: hacia dónde miran la cadera, el pecho y la cabeza (sin perder la cuenta al dar la vuelta),
// y dónde andan los pies.
function recorre(g,{fase='espera',mira={x:0,y:0},hz=60,dura=G._.GESTOS[g].dura}={}){
  const a=G.crea(reposo,{azar:azar(7)}), voz=charla(4), serie=[], cuenta={};
  const sigue=(n,v)=>{if(cuenta[n]!==undefined)v+=360*Math.round((cuenta[n]-v)/360);return cuenta[n]=v};
  corre(a,2+dura+1,t=>({fase,voz:fase==='habla'?voz(t):0,encuadre:1,mira}),(s,t)=>{
    if(t<2-1/hz)return;
    const P=pose(s);
    serie.push({t:t-2,P,formas:Object.assign({},s.formas),cadera:sigue('Hips',E.rumbo(H.Hips.mundo,P.mundo.Hips)),pecho:sigue('Spine2',E.rumbo(H.Spine2.mundo,P.mundo.Spine2)),
      cabeza:sigue('Head',E.rumbo(H.Head.mundo,P.mundo.Head)),pies:{I:sigue('LeftFoot',E.rumbo(H.LeftFoot.mundo,P.mundo.LeftFoot)),D:sigue('RightFoot',E.rumbo(H.RightFoot.mundo,P.mundo.RightFoot))}});
  },{actos:g?[[2,pedido(g)]]:[],hz});
  return serie;
}
// Los pies: lo que resbalan pegados al suelo, lo que se hunden, lo que andan por el aire y los pasos que dan.
function pisadas(serie){
  const alto0=Math.min(H.LeftToeBase.sitio[1],H.RightToeBase.sitio[1]), dice={resbala:0,anda:0,hunde:0,talon:0,sin_apoyo:0,juntos:Infinity,pasos:{I:0,D:0}};
  serie.forEach(({P},i)=>{
    let quietos=0;
    for(const [k,L] of [['I','Left'],['D','Right']]){
      const p=P.sitio[L+'ToeBase'], alza=(p[1]-H[L+'ToeBase'].sitio[1])/TALLA;
      dice.hunde=Math.max(dice.hunde,-alza,(H[L+'Foot'].sitio[1]-P.sitio[L+'Foot'][1])/TALLA);
      dice.talon=Math.max(dice.talon,(P.sitio[L+'Foot'][1]-H[L+'Foot'].sitio[1])/TALLA);
      if(!i){quietos++;continue}
      const q=serie[i-1].P.sitio[L+'ToeBase'], va=Math.hypot(p[0]-q[0],p[2]-q[2])/TALLA, antes=(q[1]-H[L+'ToeBase'].sitio[1])/TALLA;
      dice.anda+=va;if(alza<.002)dice.resbala+=va;
      if(va<3e-4&&Math.abs(alza)<3e-3)quietos++;                  // tres décimas de milímetro por cuadro: no se ve
      if(antes<.012&&alza>=.012)dice.pasos[k]++;
    }
    if(!quietos)dice.sin_apoyo++;
    const pies=['Left','Right'].map(L=>[P.sitio[L+'Foot'],P.sitio[L+'ToeBase']]);
    for(const x of pies[0])for(const y of pies[1])dice.juntos=Math.min(dice.juntos,Math.hypot(x[0]-y[0],x[2]-y[2])/TALLA);
  });
  return dice;
}

test('Da una vuelta entera sobre sí misma y queda de frente: la cabeza sale la última y llega la primera',()=>{
  for(const fase of ['espera','piensa','habla']){
    const v=recorre('gira',{fase}), de=(que,grados)=>v.find(s=>s[que]>=grados).t, fin=v.at(-1), sin=recorre('',{fase,dura:G._.GESTOS.gira.dura}).at(-1);
    for(const que of ['cadera','pecho','cabeza'])assert.ok(Math.abs(fin[que]-360-sin[que])<.01,`${fase}: ${que}, una vuelta entera (${fin[que].toFixed(1)} grados)`);
    assert.ok(Math.abs(fin.cadera-360)<.5&&Math.abs(fin.pies.I-360)<.5&&Math.abs(fin.pies.D-360)<.5,`${fase}: y queda de frente`);
    // la cadera va siempre hacia el mismo lado, y no se para a medias
    let atras=0, parada=0;
    v.forEach((s,i)=>{if(!i)return;const va=s.cadera-v[i-1].cadera;atras=Math.max(atras,-va);if(s.cadera>30&&s.cadera<330&&va<.8)parada++});
    assert.ok(atras<.05,`${fase}: no recula (${atras.toFixed(2)} grados)`);
    assert.equal(parada,0,`${fase}: ni se para a medias`);
    // con su peso: arranca y frena poco a poco, y no va a la misma velocidad todo el rato, como en un plato
    const deprisa=Math.max(...v.map((s,i)=>i?s.cadera-v[i-1].cadera:0)), a_un_cuarto=de('cadera',5)>0?v[Math.round(60*(de('cadera',5)))]:null;
    assert.ok(a_un_cuarto.cadera-v[v.indexOf(a_un_cuarto)-1].cadera<deprisa*.5,`${fase}: arranca despacio`);
    // la cabeza se queda mirándote, y es la que primero vuelve a encontrarte
    assert.ok(de('cabeza',25)>de('cadera',25)+.12,`${fase}: la cadera sale a los ${de('cadera',25).toFixed(2)} s, y la cabeza a los ${de('cabeza',25).toFixed(2)}`);
    assert.ok(de('cabeza',335)<de('cadera',335)-.2,`${fase}: la cabeza llega a los ${de('cabeza',335).toFixed(2)} s, y la cadera a los ${de('cadera',335).toFixed(2)}`);
    assert.ok(de('pecho',335)<de('cadera',335)&&de('pecho',335)>de('cabeza',335),`${fase}: y el pecho, entre las dos`);
    // se la ve por la espalda y por los dos perfiles: algo más que un instante
    const rato=(a,b)=>v.filter(s=>s.cadera>=a&&s.cadera<=b).length/60;
    for(const [que,a,b] of [['su izquierda',50,130],['la espalda',130,230],['su derecha',230,310]])assert.ok(rato(a,b)>.35,`${fase}: ${que} se ve ${rato(a,b).toFixed(2)} s`);
  }
});

test('Al dar la vuelta da pasos: el pie que apoya no resbala, el otro va por el aire, y ninguno se hunde ni pisa al otro',()=>{
  const p=pisadas(recorre('gira'));
  assert.deepEqual(p.pasos,{I:4,D:4});
  assert.equal(p.sin_apoyo,0,'siempre hay un pie quieto en el suelo');
  assert.ok(p.anda>1,'y los pies se mueven de verdad');
  assert.ok(p.resbala<p.anda*.05,`pegados al suelo resbalan ${(p.resbala*100).toFixed(1)} cm, de los ${(p.anda*100).toFixed(0)} que andan`);
  assert.ok(p.hunde<.004,`no se hunden en el suelo (${(p.hunde*1000).toFixed(1)} mm)`);
  assert.ok(p.juntos>.09,`ni se pisa (${(p.juntos*100).toFixed(1)} cm entre un pie y otro)`);
  assert.ok(p.talon>.02,'levanta el talón al despegar');
});

test('De espaldas no se tuerce hacia quien la mira: ni la cabeza ni los ojos',()=>{
  for(const mira of [{x:1,y:1},{x:-1,y:-1}]){
    const con=recorre('gira',{mira}), sin=recorre('gira');
    let cabeza=0, de_frente=0, ojos=0;
    con.forEach((s,i)=>{
      const dif=Math.abs(s.cabeza-sin[i].cabeza), a=((s.cabeza%360)+360)%360;
      if(a>85&&a<275){cabeza=Math.max(cabeza,dif);for(const n in s.formas)if(/^eyeLook/.test(n))ojos=Math.max(ojos,s.formas[n])}
      if(i<6)de_frente=Math.max(de_frente,dif);
    });
    assert.ok(de_frente>6,'de frente sí sigue al ratón');
    assert.ok(cabeza<1.5,`de espaldas la cabeza no va tras el ratón (${cabeza.toFixed(1)} grados)`);
    assert.ok(ojos<.45,`ni los ojos se van a la esquina (${ojos.toFixed(2)})`);
  }
});

test('Aplaude con las dos manos delante del pecho: se juntan varias veces, sin cruzarse',()=>{
  const v=recorre('aplaude'), junta=[];
  let palmadas=0, abiertas=false, cruza=0, alto=[];
  for(const {P} of v){
    // de palma a palma: los nudillos del corazón de cada mano
    const d=E.largo(E.resta(P.sitio.LeftHandMiddle1,P.sitio.RightHandMiddle1))/TALLA;
    junta.push(d);
    if(d>.17)abiertas=true;else if(d<.115&&abiertas){abiertas=false;palmadas++}
    cruza=Math.max(cruza,...['Hand','HandMiddle1','HandMiddle3','HandPinky1','HandIndex1'].map(n=>(P.sitio['Right'+n][0]-CENTRO)/TALLA),...['Hand','HandMiddle1','HandMiddle3','HandPinky1','HandIndex1'].map(n=>(CENTRO-P.sitio['Left'+n][0])/TALLA));
    if(d<.115)alto.push((P.sitio.LeftHand[1]+P.sitio.RightHand[1])/2);
  }
  assert.ok(palmadas>=5&&palmadas<=9,`da ${palmadas} palmadas`);
  assert.ok(Math.min(...junta)<.105,`las manos llegan a juntarse (${Math.min(...junta).toFixed(3)})`);
  assert.ok(cruza<.008,`y ninguna pasa al lado de la otra (${(cruza*1000).toFixed(1)} mm)`);      // que no se metan una en otra se mira en cuerpo.test.js, con su piel
  assert.ok(Math.max(...alto)<H.LeftArm.sitio[1]&&Math.min(...alto)>H.Hips.sitio[1],'a la altura del pecho');
});

test('Baila corto y contenido: de un pie a otro, con las rodillas y a compás, sin irse de su sitio',()=>{
  const dura=G._.GESTOS.baila.dura, v=recorre('baila'), p=pisadas(v), x=v.map(s=>(s.P.sitio.Hips[0]-H.Hips.sitio[0])/TALLA);
  assert.ok(dura>=4&&dura<=6,`dura ${dura} s`);
  let vaivenes=0, lado=0;
  for(const d of x)if(Math.abs(d)>.03&&Math.sign(d)!==lado){lado=Math.sign(d);vaivenes++}
  assert.ok(vaivenes>=7,`la cadera va de un pie al otro ${vaivenes} veces`);
  assert.ok(Math.max(...x.map(Math.abs))<.08,'sin pasarse');
  const baja=Math.max(...v.map(s=>(H.Hips.sitio[1]-s.P.sitio.Hips[1])/TALLA));
  assert.ok(baja>.02&&baja<.06,`las rodillas ceden (${(baja*100).toFixed(1)} cm)`);
  assert.ok(p.pasos.I>=3&&p.pasos.D>=3,`da pasos con los dos pies (${p.pasos.I} y ${p.pasos.D})`);
  assert.ok(p.resbala<p.anda*.12,`resbalan ${(p.resbala*100).toFixed(1)} cm de ${(p.anda*100).toFixed(0)}`);
  assert.ok(p.hunde<.004&&p.juntos>.09,`ni se hunden (${(p.hunde*1000).toFixed(1)} mm) ni se pisan (${(p.juntos*100).toFixed(1)} cm)`);
  assert.ok(Math.max(...v.map(s=>Math.abs(s.cadera)))<12,'siempre de cara');
  // los brazos, sueltos y cada uno a lo suyo: nunca por encima de los hombros ni las manos juntas
  for(const {P} of v){
    for(const L of ['Left','Right'])assert.ok(P.sitio[L+'Hand'][1]<P.sitio[L+'Arm'][1]-.03*TALLA,'las manos, por debajo de los hombros');
    assert.ok(E.largo(E.resta(P.sitio.LeftHandMiddle1,P.sitio.RightHandMiddle1))>.15*TALLA,'y separadas');
  }
});

test('A 30 cuadros por segundo y con el modelo en otras medidas, los gestos de cuerpo entero son los mismos',()=>{
  for(const g of ['gira','baila','reverencia','aplaude']){
    const graba=(esqueleto,k,k_huesos,hz)=>{
      const a=G.crea(esqueleto,{azar:azar(21)});
      const s=corre(a,1+G._.GESTOS[g].dura*.55,()=>({fase:'espera',encuadre:1}),null,{hz,actos:[[1,pedido(g)]]});
      return {giros:copia(s.giros),cadera:s.cadera.map(x=>x/k_huesos)};
    };
    const base=graba(reposo,1,1,60);
    for(const [k,k_huesos] of [[100,100],[1,100],[1000,1]]){
      const otra=graba(E.a_escala(reposo,k,k_huesos),k,k_huesos,60);
      for(const n in base.giros)assert.ok(E.entre(base.giros[n],otra.giros[n])<1e-3,`${g}, a escala ${k}/${k_huesos}: ${n}`);
      assert.ok(E.largo(E.resta(base.cadera,otra.cadera))<1e-6*TALLA,`${g}, a escala ${k}/${k_huesos}: la cadera`);
    }
    const lenta=graba(reposo,1,1,30);
    for(const n in base.giros)assert.ok(E.entre(base.giros[n],lenta.giros[n])<4,`${g}, a 30 cuadros: ${n} (${E.entre(base.giros[n],lenta.giros[n]).toFixed(1)} grados)`);
  }
});

test('Con menos movimiento lo que se le pide lo hace corto y suave; la vuelta y el baile, no',()=>{
  const a=G.crea(reposo,{azar:azar(7),calma:true});
  for(const no of ['gira','baila']){assert.equal(a.puede(no),false,no);assert.equal(a.pide(no),false,no)}
  assert.equal(a.haciendo(),'');
  for(const g of G.GESTOS.filter(g=>g!=='gira'&&g!=='baila')){
    const mide=calma=>{
      const a=G.crea(reposo,{azar:azar(7),calma}), s=saltos();
      let antes=null, corre_mano=0, dura=0, nota=0;
      corre(a,7,()=>({fase:'espera',encuadre:1}),(salida,t)=>{
        if(t<1)return;
        s.mira(salida,t);
        const P=pose(salida);
        if(antes)for(const n of ['LeftHand','RightHand','Head'])corre_mano=Math.max(corre_mano,E.largo(E.resta(P.sitio[n],antes.sitio[n]))*60/TALLA);
        antes=P;if(a.haciendo())dura+=1/60;
        for(const n in salida.giros)nota=Math.max(nota,E.entre(H[n].local,salida.giros[n]));
      },{actos:[[1,pedido(g)]]});
      return {golpe:s.peor.grados,mano:corre_mano,dura,fin:a.haciendo(),nota};
    };
    const suave=mide(true), normal=mide(false);
    assert.equal(suave.fin,'');
    assert.ok(suave.dura>.8&&suave.dura<2.5,`${g}: corto (${suave.dura.toFixed(1)} s)`);
    assert.ok(suave.nota>3,`${g}: y se hace`);
    assert.ok(suave.golpe<normal.golpe*.85&&suave.golpe<4,`${g}: más suave (${suave.golpe.toFixed(1)} grados por cuadro, y no ${normal.golpe.toFixed(1)})`);
    assert.ok(suave.mano<1.7,`${g}: sin aspavientos (${suave.mano.toFixed(2)} m por segundo)`);
  }
});
