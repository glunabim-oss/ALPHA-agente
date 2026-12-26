// node hoja.js <carpeta del modelo, relativa al taller> <prefijo de salida> [extra de la direccion] [postura.json | reposo] [registro.json | registro-cabeza.json]
// Pone a LIV como en la hoja de diseno y la retrata desde donde la mira la hoja (de frente, de lado y de espaldas),
// sin perspectiva y a su misma escala: cada imagen cae punto por punto sobre el recorte de la hoja.
const { chromium } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const raiz = path.resolve(__dirname, '..');
const TIPOS = {'.html': 'text/html', '.js': 'text/javascript', '.glb': 'model/gltf-binary', '.jpg': 'image/jpeg', '.png': 'image/png', '.json': 'application/json'};
(async () => {
  const [carpeta, prefijo, extra = '', postura = 'liv-postura-hoja.json', registro = 'registro.json'] = process.argv.slice(2);
  const reg = JSON.parse(fs.readFileSync(path.join(raiz, 'salida', registro), 'utf8'));
  const giros = postura === 'reposo' ? null : JSON.parse(fs.readFileSync(path.join(raiz, carpeta, postura), 'utf8'));
  const srv = http.createServer((req, res) => {
    const f = path.join(raiz, decodeURIComponent(req.url.split('?')[0]));
    fs.readFile(f, (e, d) => { if (e) { res.writeHead(404); res.end(); return; } res.writeHead(200, {'Content-Type': TIPOS[path.extname(f)] || 'application/octet-stream'}); res.end(d); });
  }).listen(0);
  const nav = await chromium.launch({args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']});
  for (const [vista, v] of Object.entries(reg.vistas)) {
    const pag = await nav.newPage({viewport: {width: v.ancho, height: v.alto}, deviceScaleFactor: 1});
    pag.on('console', m => { if (m.type() === 'error') console.log('consola:', m.text()); });
    pag.on('pageerror', e => console.log('error:', e.message));
    await pag.goto(`http://127.0.0.1:${srv.address().port}/visor/ver.html?glb=/${carpeta}/liv.glb&w=${v.ancho}&h=${v.alto}&aspecto=color&fondo=${encodeURIComponent('rgb(180,187,195)')}${extra}`);
    await pag.waitForFunction(() => window.estado !== 'cargando', null, {timeout: 180000});
    const estado = await pag.evaluate(() => window.estado);
    if (estado !== 'listo') { console.log(estado); break; }
    await pag.evaluate(([giros, vista, lim]) => { if (giros) window.postura(giros); window.mira_orto(vista, ...lim); window.mira_orto(vista, ...lim); },
      [giros, vista, [-v.cx/v.ppm, (v.ancho - v.cx)/v.ppm, v.arriba ?? (reg.z_suelo + v.suelo/v.ppm), v.abajo ?? (reg.z_suelo + (v.suelo - v.alto)/v.ppm)]]);
    await pag.locator('canvas').screenshot({path: `${prefijo}-${vista}.png`});
    await pag.close();
  }
  await nav.close(); srv.close();
})();
