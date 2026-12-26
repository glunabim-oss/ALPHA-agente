'use strict';
// Un GELA de mentira para las pruebas: contesta con la forma del puente de verdad, con números inventados.
const fs = require('node:fs');
const p = JSON.parse(fs.readFileSync(0, 'utf8'));
const elementos = Array.from({length: 60}, (_, i) => ({id: 'e' + i, tipo: 'DUCT', nombre: null, caudal_m3h: 90, perdida_pa: i}));
const OPS = {
  version: () => ({motor: '9.9-prueba', version_aplicacion: 'x', huella_nucleo: 'abc', series: ['A', 'B'], no_calcula: ['cargas térmicas']}),
  tramo: () => ({valido: true, velocidad_m_s: 2.630660216394964, perdida_pa: 3.157574187, recibido: p}),
  codo: () => ({K: 0.19, perdida_pa: 0.79, estimaciones: [{variable: 'angleDeg', value: 170, used: 90}]}),
  tee: () => ({estado: 'CONVERGED', perdida_paso_pa: 2.9, perdida_ramal_pa: 0.5, avisos: [{message: 'un aviso'}]}),
  dimensionar: () => ({seccion: null, estado: 'SIN_SECCION_EN_LA_SERIE'}),
  calcular: () => fs.readFileSync(p.archivo, 'utf8').includes('roto')
    ? {clase: 'proyecto', proyecto: 'Roto', estado: 'FAILED', motor: '9.9-prueba', errores: [{codigo: 'END', mensaje: 'un extremo sin unir'}], elementos: []}
    : {clase: 'proyecto', proyecto: 'Baño', estado: 'CURRENT', motor: '9.9-prueba', sha256_archivo: 's', calificacion: 'Preliminar · datos de prueba',
      condiciones: [{nombre: 'Toma', tipo: 'PRESSURE', presion_pa: 0, origen: 'hipótesis de ensayo'}], ventiladores: [{nombre: 'X', caudal_m3h: 124.03958922437693}],
      errores: [], avisos: [], elementos, chimenea: p.chimenea},
  informe: () => { if (p.salida) fs.writeFileSync(p.salida, 'informe', {flag: 'wx'}); return {estado: 'OK', tipo: p.tipo}; }
};
if (p.op === 'version' || OPS[p.op]) {
  if (p.caudal_m3h === 666) { process.stdout.write('esto no es json'); process.exit(1); }
  if (p.caudal_m3h === 667) { process.stdout.write(JSON.stringify({ok: false, error: {codigo: 'RED', mensaje: 'no converge'}})); process.exit(2); }
  process.stdout.write(JSON.stringify({ok: true, resultado: OPS[p.op]()}));
}
