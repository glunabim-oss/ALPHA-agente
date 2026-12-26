// De donde sale ui/three.js: three.js (licencia MIT, ui/three.LICENCIA.txt) empaquetado en un solo archivo
// clasico, sin modulos, que deja un global: LivTres = {THREE, GLTFLoader}. La pagina no puede traer nada de
// fuera ni llevar guiones escritos dentro (nucleo/servidor.py, NORMA), asi que three.js viaja con LIV.
//
// Solo entra lo que usa ui/cuerpo.js: del nucleo, lo de esta lista, y el cargador de modelos glTF. Sin Draco
// ni meshopt (son wasm, y la ventana no lo admite): el modelo va sin comprimir.
//
// Para rehacerlo (hace falta Node; nada de esto viaja con LIV), desde la carpeta del programa:
//
//   npm install --no-save --prefix taller three@0.188.0 esbuild@0.25.0
//   taller/node_modules/.bin/esbuild taller/three-entrada.js --bundle --format=iife --global-name=LivTres \
//     --minify --target=es2020 --legal-comments=none --outfile=ui/three.js \
//     --banner:js="/* three.js r188 (MIT): el nucleo y el cargador de glTF, en un solo archivo. Licencia: ui/three.LICENCIA.txt. No se edita a mano: sale de taller/three-entrada.js. */"
//
// Al cambiar de version de three.js, el numero va en tres sitios: aqui, en la cabecera de ui/three.js y en
// ui/three.LICENCIA.txt (tests/test_estatico.py mira que digan lo mismo que el archivo empaquetado).
import {
  WebGLRenderer, Scene, PerspectiveCamera, ShaderMaterial, Texture, Vector3, Quaternion, Box3, BufferAttribute,
  FrontSide, DoubleSide, NoColorSpace, REVISION,
  CustomBlending, AddEquation, MaxEquation, OneFactor, ZeroFactor, OneMinusDstAlphaFactor, EqualDepth,
} from 'three';

export const THREE = {
  WebGLRenderer, Scene, PerspectiveCamera, ShaderMaterial, Texture, Vector3, Quaternion, Box3, BufferAttribute,
  FrontSide, DoubleSide, NoColorSpace, REVISION,
  CustomBlending, AddEquation, MaxEquation, OneFactor, ZeroFactor, OneMinusDstAlphaFactor, EqualDepth,
};
export { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
