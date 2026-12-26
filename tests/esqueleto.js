'use strict';
// El esqueleto del modelo de LIV (ui/liv.glb), leído sin three.js, y las cuentas para saber dónde queda
// cada hueso con una postura de las que da ui/gestos.js. No es una prueba: lo usan gestos.test.js y
// cuerpo.test.js. Nada de aquí va de memoria: todo sale del archivo, que puede cambiar.
const fs=require('node:fs');

// Los giros, como cuaterniones [x, y, z, w].
const q_por=(a,b)=>[a[3]*b[0]+a[0]*b[3]+a[1]*b[2]-a[2]*b[1],a[3]*b[1]-a[0]*b[2]+a[1]*b[3]+a[2]*b[0],
                    a[3]*b[2]+a[0]*b[1]-a[1]*b[0]+a[2]*b[3],a[3]*b[3]-a[0]*b[0]-a[1]*b[1]-a[2]*b[2]];
const q_inv=q=>[-q[0],-q[1],-q[2],q[3]];
const q_gira=(q,v)=>{
  const [x,y,z,w]=q, tx=2*(y*v[2]-z*v[1]), ty=2*(z*v[0]-x*v[2]), tz=2*(x*v[1]-y*v[0]);
  return [v[0]+w*tx+y*tz-z*ty,v[1]+w*ty+z*tx-x*tz,v[2]+w*tz+x*ty-y*tx];
};
const q_eje=(eje,ang)=>{const s=Math.sin(ang/2);return [eje[0]*s,eje[1]*s,eje[2]*s,Math.cos(ang/2)]};
// Lo que gira un giro, en grados. Con el arco tangente y no con el arco coseno: cerca de cero el coseno casi no cambia, y
// el redondeo de su último decimal ya son dos millonésimas de grado. Dos giros iguales saldrían distintos.
const grados=q=>2*Math.atan2(Math.hypot(q[0],q[1],q[2]),Math.abs(q[3]))*180/Math.PI;
const entre=(a,b)=>grados(q_por(q_inv(a),b));                              // lo que hay de un giro a otro
const resta=(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]];
const largo=a=>Math.hypot(a[0],a[1],a[2]);
const uno=a=>{const l=largo(a)||1;return [a[0]/l,a[1]/l,a[2]/l]};
const punto=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const angulo=(a,b)=>Math.acos(Math.max(-1,Math.min(1,punto(uno(a),uno(b)))))*180/Math.PI;
const sin_prefijo=n=>String(n||'').replace(/^mixamorig:?/,'');

// El .glb por dentro: su descripción (JSON) y, de cada hueso, lo que ui/cuerpo.js le da a LivGestos.crea:
// {nombre, local, mundo, sitio, pos}; y además quién es su padre.
function lee(ruta){
  const d=fs.readFileSync(ruta);
  if(d.toString('latin1',0,4)!=='glTF')throw new Error('no es un .glb');
  const l=d.readUInt32LE(12), json=JSON.parse(d.subarray(20,20+l).toString('utf8'));
  const N=json.nodes, padre={};
  N.forEach((n,i)=>(n.children||[]).forEach(h=>{padre[h]=i}));
  const mundo={};
  const de=i=>{
    if(mundo[i])return mundo[i];
    const n=N[i], t=n.translation||[0,0,0], r=n.rotation||[0,0,0,1], s=(n.scale||[1,1,1])[0];
    if(padre[i]===undefined)return mundo[i]={q:r,p:t,s};
    const P=de(padre[i]);
    return mundo[i]={q:q_por(P.q,r),p:q_gira(P.q,t.map(x=>x*P.s)).map((x,k)=>x+P.p[k]),s:P.s*s};
  };
  const huesos=new Set(json.skins[0].joints);
  const reposo=[...huesos].map(i=>({nombre:sin_prefijo(N[i].name),local:N[i].rotation||[0,0,0,1],mundo:de(i).q,sitio:de(i).p,
    pos:N[i].translation||[0,0,0],padre:padre[i]!==undefined&&huesos.has(padre[i])?sin_prefijo(N[padre[i]].name):''}));
  return {json,reposo};
}

// El mismo esqueleto en otra medida: el mundo por `k` (en centímetros, por 100) y los huesos por `k_huesos`
// (con el armazón a escala no coinciden: los huesos en centímetros y la figura en metros).
const a_escala=(reposo,k,k_huesos=k)=>reposo.map(h=>Object.assign({},h,{sitio:h.sitio.map(x=>x*k),pos:h.pos.map(x=>x*k_huesos)}));

// Una postura (lo que devuelve paso(): {giros, cadera}) puesta en el esqueleto: dónde queda cada hueso (`sitio`)
// y cómo queda girado (`mundo`). `suyas`: unidades de los huesos por unidad del mundo (animador.medidas().suyas).
function coloca(reposo,salida,suyas=1){
  const H=Object.fromEntries(reposo.map(h=>[h.nombre,h])), orden=[], sitio={}, mundo={};
  const mete=h=>{if(orden.includes(h))return;if(h.padre&&H[h.padre])mete(H[h.padre]);orden.push(h)};
  reposo.forEach(mete);
  for(const h of orden){
    const g=salida.giros[h.nombre]||h.local, encima=q_por(h.mundo,q_inv(h.local));     // el giro de quien lo lleva, en reposo
    if(!h.padre||!H[h.padre]){mundo[h.nombre]=q_por(encima,g);sitio[h.nombre]=h.sitio.slice();continue}
    const p=H[h.padre];
    let rel=q_gira(q_inv(encima),resta(h.sitio,p.sitio));
    if(h.nombre==='Hips'&&salida.cadera)rel=rel.map((x,i)=>x+salida.cadera[i]/suyas);
    mundo[h.nombre]=q_por(mundo[p.nombre],g);
    const d=q_gira(mundo[p.nombre],rel);
    sitio[h.nombre]=[sitio[p.nombre][0]+d[0],sitio[p.nombre][1]+d[1],sitio[p.nombre][2]+d[2]];
  }
  return {sitio,mundo};
}

// De un brazo ('Left' o 'Right') en una postura: cuánto dobla el codo y la muñeca (en grados), y dónde anda la mano.
function brazo(P,L){
  const S=P.sitio[L+'Arm'], E=P.sitio[L+'ForeArm'], W=P.sitio[L+'Hand'], M=P.sitio[L+'HandMiddle1'];
  return {codo:angulo(resta(E,S),resta(W,E)),muneca:angulo(resta(W,E),resta(M,W)),mano:W,nudillos:M,hombro:S,codo_en:E};
}

// Hacia dónde mira un hueso que ha girado de `reposo` a `mundo`, en grados y visto desde arriba: 0 de frente, 90 a su izquierda.
const rumbo=(reposo,mundo)=>{const f=q_gira(q_por(mundo,q_inv(reposo)),[0,0,1]);return Math.atan2(f[0],f[2])*180/Math.PI};
// Lo que se aparta de la vertical, en grados.
const vence=(reposo,mundo)=>angulo(q_gira(q_por(mundo,q_inv(reposo)),[0,1,0]),[0,1,0]);
// Una ventana en arco, de `w` por `h` puntos y con las esquinas de arriba de radio `r`: lo que se ve a cada lado de su centro a
// `y` puntos del borde de arriba. Con r = w/2, medio círculo arriba.
const arco=(w,h,r)=>{
  r=Math.min(r,w/2,h);
  return y=>y<0||y>h?0:y>=r?w/2:w/2-r+Math.sqrt(Math.max(0,r*r-(r-y)*(r-y)));
};

module.exports={rumbo,vence,arco,lee,a_escala,coloca,brazo,q_por,q_inv,q_gira,q_eje,grados,entre,resta,largo,uno,punto,angulo};
