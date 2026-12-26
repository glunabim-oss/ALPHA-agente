/* El aspecto de LIV en tres dimensiones: cada punto conserva su claridad y toma el color
   que le toca entre la sombra y la luz, igual que hace el retrato. La luz no esta en la
   escena: la lleva cada material, y es la del retrato (claro lo que mira a quien la ve,
   mas oscuro lo que se vuelve o mira al suelo). */
import * as THREE from 'three';

export const TONOS_DE_SERIE = '#2b5a9f 0, #5282c2 .11, #8fb6e3 .35, #cfe2f6 .67, #ffffff 1';
export const ATUENDO_DE_SERIE = '#0d3f80 0, #1757ac .12, #3f83d6 .36, #93bfec .68, #e3f0fb 1';
const NEGRO = 5, BLANCO = 222;         // la claridad que se toma por sombra y por luz

export function lee_tonos(texto){
  const paradas = [];
  for(const trozo of String(texto || '').split(',')){
    const m = /#([0-9a-f]{6})\s+([\d.]+)/i.exec(trozo);
    if(m) paradas.push([+m[2], [0, 2, 4].map(i => parseInt(m[1].slice(i, i + 2), 16))]);
  }
  return paradas.length >= 2 ? paradas.sort((a, b) => a[0] - b[0]) : null;
}

export function tabla(tonos){                        // de cada claridad, su color
  const t = new Uint8Array(256*4);
  for(let v = 0; v < 256; v++){
    const k = Math.min(1, Math.max(0, (v - NEGRO)/(BLANCO - NEGRO)));
    let i = 1;
    while(i < tonos.length - 1 && k > tonos[i][0]) i++;
    const [a, ca] = tonos[i - 1], [b, cb] = tonos[i], f = b > a ? Math.min(1, Math.max(0, (k - a)/(b - a))) : 0;
    for(let c = 0; c < 3; c++) t[v*4 + c] = Math.round(ca[c] + (cb[c] - ca[c])*f);
    t[v*4 + 3] = 255;
  }
  const tex = new THREE.DataTexture(t, 256, 1, THREE.RGBAFormat);
  tex.minFilter = tex.magFilter = THREE.LinearFilter;
  tex.wrapS = tex.wrapT = THREE.ClampToEdgeWrapping;
  tex.needsUpdate = true;
  return tex;
}

const VERTICES = `
#include <common>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
varying vec2 vUv;
varying vec3 vNormal;
varying vec3 vPos;
varying vec3 vArriba;
void main(){
  vUv = uv;
  #include <beginnormal_vertex>
  #include <morphinstance_vertex>
  #include <morphnormal_vertex>
  #include <skinbase_vertex>
  #include <skinnormal_vertex>
  #include <defaultnormal_vertex>
  #include <begin_vertex>
  #include <morphtarget_vertex>
  #include <skinning_vertex>
  #include <project_vertex>
  vNormal = normalize(transformedNormal);
  vPos = mvPosition.xyz;
  vArriba = normalize((viewMatrix*vec4(0., 1., 0., 0.)).xyz);
}`;

const PUNTOS = `
uniform sampler2D mapa;
uniform sampler2D tonos;
uniform vec3 luz;          // s0, k, y cuanto cuenta mirar al suelo
uniform float corte;       // por debajo de esta opacidad, no se pinta
uniform float brillo;      // el destello del ojo
uniform float parpado;     // la sombra del parpado sobre el ojo
uniform float claridad;
uniform float reves;       // cuanto se oscurece la cara de dentro
uniform float en_color;    // 1: los colores de la textura; 0: los tonos de la ventana
uniform float plano;       // para medir: 1, todo blanco; -1, todo negro; 0, lo normal
#ifdef PELO
// El pelo lleva un color por cada vista de la hoja (mapa: de frente; mapa_lado; mapa_espalda) y, en cortes, lo que es
// pelo visto de frente (rojo), por su derecha (verde) y de espaldas (azul); por su izquierda lo es todo. pesos dice desde
// donde se esta mirando la cabeza: frente, su derecha, espalda, su izquierda (suman 1).
uniform sampler2D mapa_lado;
uniform sampler2D mapa_espalda;
uniform sampler2D cortes;
uniform vec4 pesos;
uniform float suelto;      // las laminas sueltas (cuarto canal de cortes a medias) no se pintan del reves ni mas de canto que esto
#endif
varying vec2 vUv;
varying vec3 vNormal;
varying vec3 vPos;
varying vec3 vArriba;
void main(){
#ifdef PELO
  vec4 q = texture2D(cortes, vUv);
  if(dot(pesos.xyz, q.rgb) + pesos.w < corte) discard;
  vec4 t = vec4(pesos.x*texture2D(mapa, vUv).rgb + (pesos.y + pesos.w)*texture2D(mapa_lado, vUv).rgb + pesos.z*texture2D(mapa_espalda, vUv).rgb, 1.);
#else
  vec4 t = texture2D(mapa, vUv);
  if(t.a < corte) discard;
#endif
  vec3 n = normalize(vNormal);
  float cara = gl_FrontFacing ? 1. : reves;
  if(!gl_FrontFacing) n = -n;
  vec3 v = isOrthographic ? vec3(0., 0., 1.) : normalize(-vPos);
#ifdef PELO
  if(q.a < .75 && (!gl_FrontFacing || dot(n, v) < suelto)) discard;
#endif
  if(plano != 0.){ gl_FragColor = vec4(vec3(plano > 0. ? 1. : 0.), 1.); return; }
  float frente = clamp(dot(n, v), 0., 1.);
  float l = (luz.x + (1. - luz.x)*pow(frente, luz.y))*(luz.z + (1. - luz.z)*smoothstep(-.6, .4, dot(n, vArriba)));
  l *= claridad*cara*(1. - parpado*smoothstep(.02, .42, dot(n, vArriba)));
  float destello = brillo*pow(max(dot(n, normalize(v + normalize(vec3(.32, .5, 1.)))), 0.), 220.);
  vec3 c = t.rgb*l + destello;
  float k = clamp((dot(c, vec3(.299, .587, .114))*255. - ${NEGRO}.)/${BLANCO - NEGRO}., 0., 1.);
  gl_FragColor = vec4(mix(texture2D(tonos, vec2(k, .5)).rgb, c, en_color), 1.);
}`;

export function material({mapa, tonos, luz = [.3, 1, .8], corte = 0, brillo = 0, parpado = 0, claridad = 1, doble = false, reves = .62, en_color = false, pelo = null, nombre = ''}){
  const m = new THREE.ShaderMaterial({
    name: nombre, vertexShader: VERTICES, fragmentShader: PUNTOS, side: doble ? THREE.DoubleSide : THREE.FrontSide,
    uniforms: {mapa: {value: mapa}, tonos: {value: tonos}, luz: {value: new THREE.Vector3(...luz)}, corte: {value: corte},
               brillo: {value: brillo}, parpado: {value: parpado}, claridad: {value: claridad}, reves: {value: reves}, en_color: {value: en_color ? 1 : 0}, plano: {value: 0}},
  });
  if(pelo){                                          // {lado, espalda, cortes, suelto}: el pelo, con un color por vista
    m.defines = {PELO: 1};
    Object.assign(m.uniforms, {mapa_lado: {value: pelo.lado}, mapa_espalda: {value: pelo.espalda}, cortes: {value: pelo.cortes},
                               pesos: {value: new THREE.Vector4(1, 0, 0, 0)}, suelto: {value: pelo.suelto ?? .6}});
  }
  return m;
}

export function textura(ruta, al_cargar){
  const t = new THREE.TextureLoader().load(ruta, al_cargar);
  t.flipY = false; t.colorSpace = THREE.NoColorSpace; t.anisotropy = 4;
  return t;
}

/* Desde donde se mira la cabeza: cuanto pesa cada dibujo del pelo (de frente, por su derecha, de espaldas, por su
   izquierda; suman 1). `reposo` es el inverso del giro de la cabeza en reposo, en el mundo: ella, en reposo, mira a +z
   y su derecha cae en -x. `afila`: lo deprisa que manda la vista desde la que se mira. */
const _q = new THREE.Quaternion(), _d = new THREE.Vector3(), _p = new THREE.Vector3(), _f = new THREE.Vector3(), _r = new THREE.Vector3();
export function pesos_del_pelo(camara, cabeza, reposo, afila, sale){
  cabeza.getWorldQuaternion(_q).multiply(reposo);
  _f.set(0, 0, 1).applyQuaternion(_q); _r.set(-1, 0, 0).applyQuaternion(_q);
  if(camara.isOrthographicCamera) camara.getWorldDirection(_d).negate();
  else _d.setFromMatrixPosition(camara.matrixWorld).sub(cabeza.getWorldPosition(_p)).normalize();
  let cf = _d.dot(_f), cr = _d.dot(_r); const h = Math.hypot(cf, cr);
  if(h < 1e-4){ cf = 1; cr = 0; } else { cf /= h; cr /= h; }
  const w = [Math.max(cf, 0)**afila, Math.max(cr, 0)**afila, Math.max(-cf, 0)**afila, Math.max(-cr, 0)**afila], suma = w[0] + w[1] + w[2] + w[3];
  return sale.set(w[0]/suma, w[1]/suma, w[2]/suma, w[3]/suma);
}
