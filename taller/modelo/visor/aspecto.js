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
// pelo visto de frente (rojo), por su derecha (verde) y de espaldas (azul); por su izquierda lo es todo.
// De cada punto manda el dibujo que mejor lo cuenta: pesos dice desde donde se esta mirando la cabeza (frente, su
// derecha, espalda, su izquierda; suman 1), y lo que cada punto mira hacia cada dibujo lo afina: mirada justo de
// frente, toda ella es el dibujo de frente; en cuanto gira, los costados pasan a ser el dibujo de lado.
uniform sampler2D mapa_lado;
uniform sampler2D mapa_espalda;
uniform sampler2D cortes;
uniform vec4 pesos;
uniform vec3 hacia_frente;    // hacia donde mira la cabeza y hacia donde cae su derecha, vistos desde la camara
uniform vec3 hacia_derecha;
uniform float encara;      // cuanto manda, en cada punto, el dibujo al que ese punto mira
uniform float union_;      // las laminas sueltas de un dibujo se ven mientras le quede, al menos, esta parte de la mirada
#endif
varying vec2 vUv;
varying vec3 vNormal;
varying vec3 vPos;
varying vec3 vArriba;
vec3 q_barro(float b){ return gl_FrontFacing ? vec3(b) : vec3(b*.9, b*.35, b*.3); }      // de barro, para ver la forma: el reves, en rojo
void main(){
  float cubre = 1.;                               // cuanto del pixel es pelo
  vec3 n = normalize(vNormal);
  float cara = gl_FrontFacing ? 1. : reves;
  if(!gl_FrontFacing) n = -n;
  vec3 v = isOrthographic ? vec3(0., 0., 1.) : normalize(-vPos);
#ifdef PELO
  vec4 q = texture2D(cortes, vUv);
  q.a = textureLod(cortes, vUv, 0.).a;           // la marca de cada pieza, sin mezclarla con la de al lado al verse de lejos
  if(plano > 2.5){ gl_FragColor = vec4(q.a > .9 ? vec3(.7) : q.a > .64 ? vec3(.9, .8, .1) : vec3(.9, .1, .1), 1.); gl_FragColor.rgb *= .4 + .6*max(dot(n, v), 0.); return; }       // para ver las piezas: casco, mechon y tarjetas
  vec4 es = step(.5, q.rgbg);                    // de este punto, si es pelo para cada dibujo (por su izquierda vale el de su derecha)
  // De cada punto manda el dibujo al que ese punto mira, afinado por desde donde se mira: justo de frente, todo es el
  // dibujo de frente. Eso dice que se ve (lo que para el que manda es pelo) y de que color. Las laminas sueltas solo
  // estan para clavar el contorno desde el sitio de su dibujo: en cuanto se gira, se van (se deshacen con un grano fijo
  // en la pantalla, sin saltar).
  float nf = dot(n, hacia_frente), nr = dot(n, hacia_derecha);
  vec4 w = pesos*(pow(max(vec4(nf, nr, -nf, -nr), 0.), vec4(encara)) + .003);
  w /= w.x + w.y + w.z + w.w;
  float grano = fract(52.9829189*fract(dot(gl_FragCoord.xy, vec2(.06711056, .00583715)))) - .5;
  // Por su derecha, entre el dibujo de frente y el de lado, junto a la cara es pelo lo que lo es para cualquiera de los
  // dos (en el mechon de la mejilla, mire hacia donde mire). El cuarto canal dice que es cada cosa: .5, una lamina
  // suelta; .78, el mechon; 1, la melena.
  bool lamina = q.a < .64;
  float de_mechon = lamina ? 0. : 1. - smoothstep(.84, .95, q.a);
  float lado = mix(max(q.g, q.r*max(smoothstep(.15, .45, nf), de_mechon)), q.g, smoothstep(.8, .97, pesos.y));
  // Lo que se sale del contorno de un dibujo por arriba solo se corta desde el sitio justo de ese dibujo
  float manda = max(max(pesos.x, pesos.y), max(pesos.z, pesos.w));
  if(!gl_FrontFacing) cara *= mix(.42, 1., smoothstep(.88, .985, manda));       // por dentro, en sombra (salvo justo desde el sitio de un dibujo, que ya la trae)
  // el borde, suave: cuanto del pixel es pelo (lo reparte el suavizado de bordes del lienzo)
  float hay = w.x*q.r + w.y*lado + w.z*q.b + w.w*q.g;
  cubre = plano > 1.5 ? 1. : clamp((hay - mix(.3, corte, smoothstep(.9, .985, manda)))/max(fwidth(hay), .03) + .5, 0., 1.);
  if(cubre < .12) discard;
  if(lamina && (plano > 1.5 || !gl_FrontFacing || (q.a < .36 ? pesos.x : q.a < .48 ? max(pesos.y, pesos.w) : pesos.z) < union_ + .05*grano)) discard;
  vec4 wc = w*(es + .0001);
  wc /= wc.x + wc.y + wc.z + wc.w;
  vec4 t = vec4(wc.x*texture2D(mapa, vUv).rgb + (wc.y + wc.w)*texture2D(mapa_lado, vUv).rgb + wc.z*texture2D(mapa_espalda, vUv).rgb, 1.);
#else
  vec4 t = texture2D(mapa, vUv);
  if(t.a < corte) discard;
#endif
  if(plano > 1.5){ float b = .15 + .8*pow(clamp(dot(n, normalize(v + vec3(-.5, .6, 0.))), 0., 1.), 1.2); gl_FragColor = vec4(q_barro(b), 1.); return; }
  if(plano != 0.){ gl_FragColor = vec4(vec3(plano > 0. ? 1. : 0.), 1.); return; }
  float frente = clamp(dot(n, v), 0., 1.);
  float l = (luz.x + (1. - luz.x)*pow(frente, luz.y))*(luz.z + (1. - luz.z)*smoothstep(-.6, .4, dot(n, vArriba)));
  l *= claridad*cara*(1. - parpado*smoothstep(.02, .42, dot(n, vArriba)));
  float destello = brillo*pow(max(dot(n, normalize(v + normalize(vec3(.32, .5, 1.)))), 0.), 220.);
  vec3 c = t.rgb*l + destello;
  float k = clamp((dot(c, vec3(.299, .587, .114))*255. - ${NEGRO}.)/${BLANCO - NEGRO}., 0., 1.);
  gl_FragColor = vec4(mix(texture2D(tonos, vec2(k, .5)).rgb, c, en_color), cubre);
}`;

export function material({mapa, tonos, luz = [.3, 1, .8], corte = 0, brillo = 0, parpado = 0, claridad = 1, doble = false, reves = .62, en_color = false, pelo = null, nombre = ''}){
  const m = new THREE.ShaderMaterial({
    name: nombre, vertexShader: VERTICES, fragmentShader: PUNTOS, side: doble ? THREE.DoubleSide : THREE.FrontSide,
    uniforms: {mapa: {value: mapa}, tonos: {value: tonos}, luz: {value: new THREE.Vector3(...luz)}, corte: {value: corte},
               brillo: {value: brillo}, parpado: {value: parpado}, claridad: {value: claridad}, reves: {value: reves}, en_color: {value: en_color ? 1 : 0}, plano: {value: 0}},
  });
  if(pelo){
    // el borde del pelo va a medias, y el suavizado del lienzo reparte ese a medias entre sus muestras; la opacidad que
    // queda es la mayor de las dos (la del pelo o la de lo que ya hubiera), para no abrir un hueco en la cara de detras
    m.alphaToCoverage = true; m.blending = THREE.CustomBlending; m.blendEquation = THREE.AddEquation; m.blendSrc = THREE.OneFactor; m.blendDst = THREE.ZeroFactor;
    m.blendEquationAlpha = THREE.MaxEquation; m.blendSrcAlpha = THREE.OneFactor; m.blendDstAlpha = THREE.OneFactor;
                                                     // {lado, espalda, cortes, suelto}: el pelo, con un color por vista
    m.defines = {PELO: 1};
    Object.assign(m.uniforms, {mapa_lado: {value: pelo.lado}, mapa_espalda: {value: pelo.espalda}, cortes: {value: pelo.cortes},
                               pesos: {value: new THREE.Vector4(1, 0, 0, 0)}, encara: {value: pelo.encara ?? 4}, union_: {value: pelo.union ?? .93},
                               hacia_frente: {value: new THREE.Vector3(0, 0, 1)}, hacia_derecha: {value: new THREE.Vector3(-1, 0, 0)}});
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
   y su derecha cae en -x. `afila`: lo deprisa que manda la vista desde la que se mira. En `frente` y `derecha` (si se
   dan) deja hacia donde mira la cabeza y hacia donde cae su derecha, vistos desde la camara: lo que pide el material. */
const _q = new THREE.Quaternion(), _d = new THREE.Vector3(), _p = new THREE.Vector3(), _f = new THREE.Vector3(), _r = new THREE.Vector3();
export function pesos_del_pelo(camara, cabeza, reposo, afila, sale, frente, derecha){
  cabeza.getWorldQuaternion(_q).multiply(reposo);
  _f.set(0, 0, 1).applyQuaternion(_q); _r.set(-1, 0, 0).applyQuaternion(_q);
  if(camara.isOrthographicCamera) camara.getWorldDirection(_d).negate();
  else _d.setFromMatrixPosition(camara.matrixWorld).sub(cabeza.getWorldPosition(_p)).normalize();
  let cf = _d.dot(_f), cr = _d.dot(_r); const h = Math.hypot(cf, cr);
  if(h < 1e-4){ cf = 1; cr = 0; } else { cf /= h; cr /= h; }
  const w = [Math.max(cf, 0)**afila, Math.max(cr, 0)**afila, Math.max(-cf, 0)**afila, Math.max(-cr, 0)**afila], suma = w[0] + w[1] + w[2] + w[3];
  if(frente) frente.copy(_f).transformDirection(camara.matrixWorldInverse);
  if(derecha) derecha.copy(_r).transformDirection(camara.matrixWorldInverse);
  return sale.set(w[0]/suma, w[1]/suma, w[2]/suma, w[3]/suma);
}
