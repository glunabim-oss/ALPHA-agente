// node foto.js <glb relativo al taller> <salida.png> [vistas] [json de formas] [json de huesos]
const { chromium } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const raiz = path.resolve(__dirname, '..');
const TIPOS = {'.html': 'text/html', '.js': 'text/javascript', '.glb': 'model/gltf-binary', '.gltf': 'model/gltf+json', '.bin': 'application/octet-stream',
               '.jpg': 'image/jpeg', '.png': 'image/png', '.json': 'application/json', '.css': 'text/css', '.webp': 'image/webp'};
const VISTAS = {
  entera: [0, 0.85, 7.2, 0, 0.83, 0], media: [0, 1.22, 4.3, 0, 1.2, 0], lado: [7.2, 0.85, 0, 0, 0.83, 0], espalda: [0, 0.85, -7.2, 0, 0.83, 0], medio: [0, 1.32, 3.1, 0, 1.25, 0],
  cara: [0, 1.535, 1.25, 0, 1.53, 0], cara34: [0.72, 1.56, 1.02, 0, 1.53, 0.04], perfil: [1.25, 1.535, 0.05, 0, 1.53, 0.05], busto: [0, 1.46, 1.9, 0, 1.44, 0],
  cara34i: [-0.72, 1.56, 1.02, 0, 1.53, 0.04], frente: [0, 1.545, 0.8, 0, 1.54, 0], oreja: [-0.75, 1.55, 0.2, 0, 1.53, 0.0], retrato: [0.02, 1.76, 1.42, 0, 1.535, -0.03], nuca: [0, 1.56, -1.25, 0, 1.53, 0], arriba: [0.3, 2.3, 0.9, 0, 1.55, 0.03],
};
// ademas de las de arriba: "g<grados>" es la cabeza vista a esos grados de la vertical (0 de frente, 90 por su izquierda,
// -90 por su derecha, 180 la nuca), "b<grados>" lo mismo del busto "c<grados>" de cuerpo entero, "h" los hombros, "m" las manos y "p" los pies
function vista(v) {
  const m = /^([gbchpm])(-?\d+)$/.exec(v);
  if (!m) return VISTAS[v];
  const a = +m[2] * Math.PI / 180, [d, y, ty] = {g: [1.25, 1.54, 1.53], b: [1.9, 1.46, 1.44], c: [7.2, 0.85, 0.83], h: [2.1, 1.52, 1.33], p: [1.7, 0.42, 0.16], m: [2.6, 1.0, 0.95]}[m[1]];
  return [d * Math.sin(a), y, d * Math.cos(a), 0, ty, 0];
}
(async () => {
  const [glb, salida, vistas = 'entera,cara', formas = '{}', huesos = '{}', extra = '', anima = ''] = process.argv.slice(2);
  const srv = http.createServer((req, res) => {
    const f = path.join(raiz, decodeURIComponent(req.url.split('?')[0]));
    fs.readFile(f, (e, d) => { if (e) { res.writeHead(404); res.end(); return; } res.writeHead(200, {'Content-Type': TIPOS[path.extname(f)] || 'application/octet-stream'}); res.end(d); });
  }).listen(0);
  const puerto = srv.address().port;
  const nav = await chromium.launch({args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']});
  const lista = vistas.split(',');
  const w = 640, h = 800;
  const pag = await nav.newPage({viewport: {width: w * lista.length, height: h}, deviceScaleFactor: 1});
  pag.on('console', m => { if (m.type() === 'error') console.log('consola:', m.text()); });
  pag.on('pageerror', e => console.log('error:', e.message));
  const partes = [];
  for (const v of lista) {
    await pag.goto(`http://127.0.0.1:${puerto}/visor/ver.html?glb=/${glb}&w=${w}&h=${h}${extra}`);
    await pag.waitForFunction(() => window.estado !== 'cargando', null, {timeout: 120000});
    const estado = await pag.evaluate(() => window.estado);
    if (estado !== 'listo') { console.log(estado); break; }
    if (v === lista[0] && !anima) console.log(JSON.stringify(await pag.evaluate(() => window.info())));
    if (anima) { const r = await pag.evaluate(a => window.anima(a), JSON.parse(anima)); if (v === lista[0]) console.log(JSON.stringify(r)); }
    await pag.evaluate(([f, hs, cam]) => {
      for (const [n, x] of Object.entries(f)) if (!window.forma(n, x)) console.error('no hay forma ' + n);
      for (const [n, r] of Object.entries(hs)) if (!window.hueso(n, ...r)) console.error('no hay hueso ' + n);
      window.mira(...cam); window.mira(...cam);
    }, [JSON.parse(formas), JSON.parse(huesos), vista(v)]);
    partes.push(await pag.locator('canvas').screenshot());
  }
  // se pegan una al lado de otra
  await pag.setContent(`<body style="margin:0;display:flex">${partes.map(p => `<img src="data:image/png;base64,${p.toString('base64')}">`).join('')}</body>`);
  await pag.screenshot({path: salida, clip: {x: 0, y: 0, width: w * partes.length, height: h}});
  await nav.close(); srv.close();
})();
