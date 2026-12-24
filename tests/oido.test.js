'use strict';
// node --test tests/oido.test.js
// Cuándo acaba una frase. Si esto falla, ALPHA te corta a media palabra o no contesta nunca.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

const caja={navigator:{},window:{},performance,console};
vm.createContext(caja);
const AlphaOido=vm.runInContext(fs.readFileSync(path.join(__dirname,'../ui/oido.js'),'utf8')+'\nAlphaOido',caja);
const corre=(mide,pasos)=>pasos.map(([fuerza,cuando])=>mide(fuerza,cuando));

test('Callarse un segundo largo después de hablar cierra la frase',()=>{
  const mide=AlphaOido.frase();
  assert.deepEqual(corre(mide,[[0,0],[.2,500],[.2,900],[0,1000],[0,1900],[0,2101]]),
                   ['esperando','oyendo','oyendo','oyendo','oyendo','frase']);
});

test('Una pausa corta entre palabras no la cierra',()=>{
  const mide=AlphaOido.frase();
  assert.deepEqual(corre(mide,[[.2,0],[0,100],[0,900],[.2,1000],[0,1100],[0,2000]]),
                   ['oyendo','oyendo','oyendo','oyendo','oyendo','oyendo']);
});

test('El ruido de fondo no cuenta como voz',()=>{
  const mide=AlphaOido.frase();
  assert.deepEqual(corre(mide,[[.01,0],[.015,5000],[.01,19999]]),['esperando','esperando','esperando']);
  assert.equal(mide(.01,20000),'nada');
});

test('Quien habla sin parar se manda a los treinta segundos',()=>{
  const mide=AlphaOido.frase();
  assert.equal(mide(.3,0),'oyendo');
  assert.equal(mide(.3,29999),'oyendo');
  assert.equal(mide(.3,30000),'frase');
});

test('Los tiempos se pueden ajustar',()=>{
  const mide=AlphaOido.frase({calla:300});
  assert.deepEqual(corre(mide,[[.2,0],[0,100],[0,400]]),['oyendo','oyendo','frase']);
});
