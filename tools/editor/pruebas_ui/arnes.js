/* Arnés de las pruebas de interfaz: Node y Edge sin ventana, sin dependencias.
   Cada entorno copia la app a una carpeta temporal y crea allí su propio proyecto inventado:
   nunca lee ni escribe en la tesis. */
'use strict';
const { spawn, spawnSync } = require('child_process');
const fs = require('fs'), net = require('net'), os = require('os'), path = require('path');

const TOOLS = path.resolve(__dirname, '..', '..');
const EDGE = [process.env['ProgramFiles(x86)'], process.env.ProgramFiles].filter(Boolean)
  .map((d) => path.join(d, 'Microsoft', 'Edge', 'Application', 'msedge.exe')).find((f) => fs.existsSync(f));
const dormir = (ms) => new Promise((r) => setTimeout(r, ms));

async function hasta(f, que, ms = 15000) {
  const fin = Date.now() + ms;
  for (;;) {
    const v = await f();
    if (v) return v;
    if (Date.now() > fin) throw new Error('No ha ocurrido a tiempo: ' + que);
    await dormir(60);
  }
}

const puertoLibre = () => new Promise((ok, mal) => {
  const s = net.createServer();
  s.on('error', mal);
  s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => ok(p)); });
});

const MINITESIS = {
  'main.tex': '\\documentclass{book}\n\\usepackage{graphicx}\n\\usepackage{booktabs}\n\\graphicspath{{figuras/}}\n\\begin{document}\n'
    + '\\include{capitulos/01_huerto}\n\\include{capitulos/02_riego}\n\\appendix\n\\include{apendices/A_datos}\n\\end{document}\n',
  'capitulos/01_huerto.tex': '\\chapter{El huerto}\\label{ch:huerto}\n\nLos tomates crecen al sol.\n\n\\section{Suelo}\nTierra suelta.\n',
  'capitulos/02_riego.tex': '\\chapter{El riego}\\label{ch:riego}\n\nEl agua llega por goteo.\n',
  'apendices/A_datos.tex': '\\chapter{Datos}\\label{app:datos}\n\nMedidas del huerto.\n',
  'bib/tesis.bib': '@book{garcia2020,\n  author = {García, Ana},\n  title = {El huerto en casa},\n  year = {2020},\n}\n',
  'glosario/siglas.tex': '\\newacronym{ph}{pH}{potencial de hidrógeno}\n',
};
const SIMPLE = { 'main.tex': '\\documentclass{article}\n\\begin{document}\nHola, huerto.\n\\input{partes/uno}\n\\end{document}\n', 'partes/uno.tex': 'Parte uno.\n' };

/* El chat nunca llama a Claude: en la copia de la app, un programa falso ocupa su lugar. «guion» es la lista de
   eventos que escribe; {espera: s} hace una pausa. */
const CUENTA_FALSA = { loggedIn: true, authMethod: 'claude.ai', apiProvider: 'firstParty', subscriptionType: 'pro', email: 'nadie@ejemplo.org', orgName: 'Organización de prueba', orgId: 'org-123456' };
const INIT = { type: 'system', subtype: 'init', apiKeySource: 'none', tools: [], mcp_servers: [] };
const trozo = (text) => ({ type: 'stream_event', event: { type: 'content_block_delta', delta: { type: 'text_delta', text } } });
const FIN = { type: 'result', is_error: false, result: 'ok' };
function ponerChatFalso(raiz, tools, guion) {
  const d = path.join(raiz, 'claude_falso');
  fs.mkdirSync(d);
  fs.writeFileSync(path.join(d, 'cuenta.json'), JSON.stringify(CUENTA_FALSA));
  fs.writeFileSync(path.join(d, 'guion.json'), JSON.stringify(guion));
  fs.writeFileSync(path.join(d, 'claude.py'), [
    'import json, sys, time', 'from pathlib import Path', 'd = Path(__file__).parent',
    'sys.stdin.reconfigure(encoding="utf-8"); sys.stdout.reconfigure(encoding="utf-8")',
    'if sys.argv[1:3] == ["auth", "status"]: print((d / "cuenta.json").read_text(encoding="utf-8")); sys.exit()',
    '(d / "visto.txt").write_text(sys.stdin.read(), encoding="utf-8")',
    'for e in json.loads((d / "guion.json").read_text(encoding="utf-8")):',
    '    if "espera" in e: time.sleep(e["espera"])',
    '    else: print(json.dumps(e), flush=True)', ''].join('\n'));
  fs.appendFileSync(path.join(tools, 'editor', 'chat.py'),
    `\n\nejecutable = lambda: [sys.executable, ${JSON.stringify(path.join(d, 'claude.py'))}]\nSESION = Path(${JSON.stringify(path.join(d, 'sesion'))})\n`);
}

/* opciones: {ficheros, env, otros: {nombre: ficheros}, chat: guion} */
async function entorno(opciones = {}) {
  const raiz = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), 'pruebas_ui_')));
  const app = path.join(raiz, 'app'), tools = path.join(app, 'tools');
  const fuera = /(^|[\\/])(__pycache__|\.copias|\.respaldos|config\.json|pruebas_ui)$/;
  fs.cpSync(TOOLS, tools, { recursive: true, filter: (f) => !fuera.test(f) });
  const crear = (nombre, ficheros) => {
    const d = path.join(raiz, nombre);
    for (const [f, t] of Object.entries(ficheros)) {
      fs.mkdirSync(path.dirname(path.join(d, f)), { recursive: true });
      fs.writeFileSync(path.join(d, f), t);
    }
    return d;
  };
  fs.writeFileSync(path.join(raiz, 'gitconfig'), '[user]\n\tname = Prueba\n\temail = prueba@ejemplo.org\n');
  const proyecto = crear('mini tesis ñ', opciones.ficheros || MINITESIS);
  const otros = Object.entries(opciones.otros || {}).map(([n, f]) => crear(n, f));
  fs.writeFileSync(path.join(tools, 'editor', 'config.json'),
    JSON.stringify({ recientes: [proyecto, ...otros].map((ruta) => ({ ruta, principal: 'main.tex' })) }));
  if (opciones.chat) ponerChatFalso(raiz, tools, opciones.chat);
  const e = { raiz, app, tools, proyecto, otros, navegadores: [], servidor: null };
  const puerto = await puertoLibre();
  e.arrancar = async () => {
    const p = spawn('py', [path.join(tools, 'editor.py'), '--port', String(puerto), '--no-browser'], {
      cwd: app, env: { ...process.env, PYTHONUNBUFFERED: '1', GIT_CONFIG_GLOBAL: path.join(raiz, 'gitconfig'), GIT_CONFIG_NOSYSTEM: '1', PYTHONIOENCODING: 'utf-8', ...opciones.env }, windowsHide: true });
    let sal = '';
    p.stdout.on('data', (d) => { sal += d; }); p.stderr.on('data', (d) => { sal += d; });
    e.servidor = p;
    e.url = await hasta(() => (/http:\S+/.exec(sal) || [])[0], 'arrancar el servidor: ' + sal);
    e.token = new URL(e.url).searchParams.get('t');
    return e.url;
  };
  const matar = (p) => p && p.exitCode === null && spawnSync('taskkill', ['/PID', String(p.pid), '/T', '/F']);
  e.parar = async () => { matar(e.servidor); await hasta(() => e.servidor.exitCode !== null || e.servidor.signalCode, 'parar el servidor'); };
  e.ruta = (f) => path.join(proyecto, f);
  e.leer = (f) => fs.readFileSync(e.ruta(f), 'utf8');
  e.escribir = (f, t) => { fs.mkdirSync(path.dirname(e.ruta(f)), { recursive: true }); fs.writeFileSync(e.ruta(f), t); };
  e.navegador = async (o) => { const n = await navegador(e, o); e.navegadores.push(n); return n; };
  e.cerrar = async () => {
    for (const n of e.navegadores) await n.cerrar();
    matar(e.servidor);
    await dormir(300);
    try { fs.rmSync(raiz, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 }); } catch (x) { /* lo retiene el antivirus */ }
  };
  await e.arrancar();
  return e;
}

const TECLAS = { Enter: [13, '\r'], Escape: [27], Tab: [9], Backspace: [8], Delete: [46], End: [35], Home: [36], ArrowLeft: [37],
  ArrowUp: [38], ArrowRight: [39], ArrowDown: [40], PageUp: [33], PageDown: [34], F1: [112], F2: [113], F3: [114], F8: [119], F12: [123] };

async function navegador(e, { ancho = 1366, alto = 768 } = {}) {
  const perfil = fs.mkdtempSync(path.join(e.raiz, 'edge_'));
  const p = spawn(EDGE, ['--headless=new', '--remote-debugging-port=0', '--user-data-dir=' + perfil, '--no-first-run', '--disable-extensions',
    '--disable-sync', '--lang=es', `--window-size=${ancho},${alto}`, 'about:blank'], { stdio: 'ignore' });
  const puerto = await hasta(() => { try { return fs.readFileSync(path.join(perfil, 'DevToolsActivePort'), 'utf8').split('\n')[0]; } catch (x) { return ''; } }, 'abrir Edge', 30000);
  const pestana = async (url) => {
    const t = await (await fetch(`http://127.0.0.1:${puerto}/json/new?${encodeURIComponent('about:blank')}`, { method: 'PUT' })).json();
    const ws = new WebSocket(t.webSocketDebuggerUrl);
    await new Promise((r) => { ws.onopen = r; });
    let id = 0; const pend = new Map(), dialogos = [], errores = [], retardos = [];
    const send = (method, params = {}) => new Promise((a, b) => { pend.set(++id, [a, b]); ws.send(JSON.stringify({ id, method, params })); });
    ws.onmessage = (m) => {
      const d = JSON.parse(m.data);
      if (d.id) { const q = pend.get(d.id); pend.delete(d.id); if (d.error) q[1](new Error(JSON.stringify(d.error))); else q[0](d.result); return; }
      if (d.method === 'Runtime.exceptionThrown') errores.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text);
      else if (d.method === 'Page.javascriptDialogOpening') {
        dialogos.push(d.params.type + ': ' + d.params.message);
        const r = b.responder(d.params);
        send('Page.handleJavaScriptDialog', typeof r === 'string' ? { accept: true, promptText: r } : { accept: r }).catch(() => {});
      } else if (d.method === 'Fetch.requestPaused') {
        const { requestId, request, responseStatusCode } = d.params, r = retardos.find((x) => x.re.test(request.method + ' ' + request.url) && !!x.respuesta === (responseStatusCode !== undefined));
        const sigue = () => send('Fetch.continueRequest', { requestId }).catch(() => {});
        if (!r) sigue();
        else if (r.fallar) send('Fetch.failRequest', { requestId, errorReason: 'ConnectionRefused' }).catch(() => {});
        else setTimeout(sigue, r.ms);
      }
    };
    for (const d of ['Page', 'Runtime']) await send(d + '.enable');
    await send('Emulation.setFocusEmulationEnabled', { enabled: true });
    const b = {
      send, dialogos, errores,
      responder: () => true,
      ev: async (x) => {
        const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true, userGesture: true });
        if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
        return r.result.value;
      },
      tamano: (w, h, escala = 1) => send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: escala, mobile: false }),
      ir: async (u) => { const c = new Promise((r) => { b.alCargar = r; }); await send('Page.navigate', { url: u }); await Promise.race([c, dormir(1500)]); },
      // mods: 1 Alt, 2 Ctrl, 8 Mayús (se suman). AltGr en Windows es Ctrl+Alt: 3
      tecla: async (k, mods = 0) => {
        const t = TECLAS[k], vk = t ? t[0] : k.toUpperCase().charCodeAt(0);
        const code = t ? k : /[0-9]/.test(k) ? 'Digit' + k : 'Key' + k.toUpperCase();
        const text = t ? t[1] : undefined, o = { key: k, code, windowsVirtualKeyCode: vk, modifiers: mods };
        await send('Input.dispatchKeyEvent', { type: text && !mods ? 'keyDown' : 'rawKeyDown', ...o, ...(text && !mods ? { text } : {}) });
        await send('Input.dispatchKeyEvent', { type: 'keyUp', ...o });
      },
      escribir: async (txt) => {
        for (const c of txt) {
          if (c === '\n') { await b.tecla('Enter'); continue; }
          await send('Input.dispatchKeyEvent', { type: 'keyDown', key: c, text: c });
          await send('Input.dispatchKeyEvent', { type: 'keyUp', key: c });
        }
      },
      clic: async (sel, n = 1) => {
        const r = await b.ev(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});if(!e)return null;e.scrollIntoView({block:'nearest'});const r=e.getBoundingClientRect();return r.width?[r.left+r.width/2,r.top+r.height/2]:null})()`);
        if (!r) throw new Error('No se ve: ' + sel);
        for (const type of ['mouseMoved', 'mousePressed', 'mouseReleased']) await send('Input.dispatchMouseEvent', { type, x: r[0], y: r[1], button: type === 'mouseMoved' ? 'none' : 'left', clickCount: n });
      },
      // Retrasa o corta las peticiones que cumplan el patrón «MÉTODO url»
      retrasar: async (re, ms) => { retardos.push({ re, ms }); await send('Fetch.enable', { patterns: [{ urlPattern: '*' }] }); },
      cortar: async (re) => { retardos.push({ re, fallar: true }); await send('Fetch.enable', { patterns: [{ urlPattern: '*' }] }); },
      normal: async () => { retardos.length = 0; await send('Fetch.disable'); },
      foto: async (f) => fs.writeFileSync(f, Buffer.from((await send('Page.captureScreenshot', { format: 'png' })).data, 'base64')),
      cerrarPestana: () => send('Page.close').catch(() => {}),
      descargas: async () => { const d = path.join(e.raiz, 'descargas'); fs.mkdirSync(d, { recursive: true });
        await send('Browser.setDownloadBehavior', { behavior: 'allow', downloadPath: d }); return d; },
      // --- atajos de esta app
      texto: () => b.ev('window.__editor.cm.getValue()'),
      txt: (idn) => b.ev(`document.getElementById('${idn}').textContent`),
      visible: (sel) => b.ev(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});return !!e&&!!e.getClientRects().length&&getComputedStyle(e).visibility==='visible'})()`),
      espera: (x, que, ms) => hasta(() => b.ev(x).catch(() => false), que || x, ms),
      abrir: async (u = e.url, indice = 0) => {
        await b.ir(u);
        await b.espera("document.querySelectorAll('.ini-proy').length||document.querySelectorAll('.item-fichero').length", 'la pantalla de inicio');
        if (await b.visible('#inicio')) await b.ev(`document.querySelectorAll('.ini-proy')[${indice}].click();1`);
        await b.espera("document.querySelectorAll('.item-fichero').length>0&&document.getElementById('inicio').hidden", 'abrir el proyecto');
        await dormir(300);
      },
      fichero: async (f) => {
        await b.clic(`.item-fichero[data-path="${f}"]`);
        await b.espera(`window.__editor.state.path===${JSON.stringify(f)}&&!window.__editor.state.abriendo`, 'abrir ' + f);
      },
      alFinal: () => b.ev('(()=>{const c=window.__editor.cm;c.focus();c.setCursor(c.lastLine(),1e6);return 1})()'),
      guardado: () => b.espera('!window.__editor.state.dirty', 'guardar', 10000),
      boton: async (t) => {
        const ok = await b.ev(`(()=>{const x=[...document.querySelectorAll('#modal-botones button')].find(n=>n.textContent===${JSON.stringify(t)});if(!x)return false;x.click();return true})()`);
        if (!ok) throw new Error('No hay botón «' + t + '»');
      },
      dialogo: () => b.ev("document.getElementById('modal-fondo').hidden?null:document.getElementById('modal-titulo').textContent"),
      compilar: async (solo) => {
        await b.clic(solo ? '#btn-compilar-solo' : '#btn-compilar');
        await b.espera("document.getElementById('btn-compilar').disabled", 'empezar a compilar');
        await b.espera("!document.getElementById('btn-compilar').disabled", 'terminar de compilar', 120000);
        return b.ev('JSON.parse(JSON.stringify(window.__editor.state.lastBuild))');
      },
    };
    await b.tamano(ancho, alto);
    if (url) await b.abrir(url);
    return b;
  };
  // El proceso que se lanza no es siempre el padre de los demás: se cierra el navegador entero por su puerto
  const cerrar = async () => {
    try {
      const v = await (await fetch(`http://127.0.0.1:${puerto}/json/version`)).json(), ws = new WebSocket(v.webSocketDebuggerUrl);
      await new Promise((r) => { ws.onopen = r; ws.onerror = r; });
      ws.send(JSON.stringify({ id: 1, method: 'Browser.close' }));
      await Promise.race([new Promise((r) => { ws.onclose = r; }), dormir(3000)]);
    } catch (x) { /* ya estaba cerrado */ }
    spawnSync('taskkill', ['/PID', String(p.pid), '/T', '/F']);
    await dormir(300);
  };
  return { pestana, cerrar };
}

module.exports = { entorno, dormir, hasta, MINITESIS, SIMPLE, INIT, FIN, trozo };
