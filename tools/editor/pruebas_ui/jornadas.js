/* Ocho jornadas completas de escritura, con teclado y ratón, de principio a fin. */
'use strict';
const assert = require('assert'), fs = require('fs'), path = require('path');
const { spawnSync } = require('child_process');
const { dormir, hasta, MINITESIS, SIMPLE, INIT, FIN, trozo } = require('./arnes.js');
const C1 = 'capitulos/01_huerto.tex', C2 = 'capitulos/02_riego.tex';
const TESIS = { ...MINITESIS, 'main.tex': '\\documentclass{book}\n\\usepackage{graphicx,booktabs}\n\\usepackage[backend=biber]{biblatex}\n'
  + '\\addbibresource{bib/tesis.bib}\n\\usepackage[acronym]{glossaries}\n\\makeglossaries\n\\input{glosario/siglas}\n\\graphicspath{{figuras/}}\n\\begin{document}\n'
  + '\\include{capitulos/01_huerto}\n\\include{capitulos/02_riego}\n\\printglossaries\n\\printbibliography\n\\end{document}\n' };
const pulsar = (b, id) => b.ev(`document.getElementById('${id}').click();1`);
const menu = async (b, abre, id) => { await b.clic('#' + abre); await b.clic('#' + id); };
const valor = (b, id, v) => b.ev(`(()=>{const e=document.getElementById('${id}');e.focus();e.value=${JSON.stringify(v)};e.dispatchEvent(new Event('input',{bubbles:true}));return 1})()`);
const modal = (b, t) => b.espera(`!document.getElementById('modal-fondo').hidden&&document.getElementById('modal-titulo').textContent.includes(${JSON.stringify(t)})`, 'el diálogo ' + t);
const sinModal = (b, ms) => b.espera("document.getElementById('modal-fondo').hidden", 'cerrar el diálogo: ', ms);
const abrirFich = (b, f) => b.ev(`window.__editor.openFile('${f}')`);

module.exports = [
  ['jornada 1: seguir, escribir, citar, sigla, compilar, saltar del PDF y guardar versión', async (b, e) => {
    await b.fichero(C1);
    await b.alFinal();
    await b.escribir('\nRegamos según \\cite{garc');
    await b.espera("!!document.querySelector('.CodeMirror-hints')", 'las citas');
    await dormir(100);   // nadie pulsa Enter en el mismo milisegundo que la última letra
    await b.tecla('Enter');
    await b.tecla('End');
    await b.escribir(' con buen \\gls{ph');
    await dormir(400);
    await b.tecla('Enter');
    await b.tecla('End');
    await b.escribir('. Añadí abono: ¿cuánto?');
    await b.guardado();
    const t = e.leer(C1);
    assert.match(t, /\\cite\{garcia2020\} con buen \\gls\{ph\}\. Añadí abono: ¿cuánto\?/);
    const r = await b.compilar();
    assert.ok(r.ok, JSON.stringify(r.errores));
    assert.deepEqual([r.citas_indefinidas, r.refs_indefinidas], [[], []]);
    await b.espera("document.querySelectorAll('#visor-cont .textLayer span').length>0", 'el PDF', 30000);
    await b.fichero(C2);
    const pos = await hasta(() => b.ev("(()=>{const s=[...document.querySelectorAll('#visor-cont .textLayer span')].find(x=>/tomates/.test(x.textContent));if(!s)return null;s.scrollIntoView({block:'center'});const r=s.getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]})()"), 'ver la página del capítulo 1', 10000)
      .catch(() => null);
    if (!pos) { await b.fichero(C1); await b.tecla('j', 2); await dormir(1500); await b.fichero(C2); }
    const p = pos || await b.ev("(()=>{const s=[...document.querySelectorAll('#visor-cont .textLayer span')].find(x=>/tomates/.test(x.textContent));s.scrollIntoView({block:'center'});const r=s.getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]})()");
    for (const n of [1, 2]) for (const type of ['mousePressed', 'mouseReleased']) await b.send('Input.dispatchMouseEvent', { type, x: p[0], y: p[1], button: 'left', clickCount: n });
    await b.espera(`window.__editor.state.path==='${C1}'`, 'saltar del PDF al texto');
    assert.equal(await b.ev('window.__editor.cm.getCursor().line'), 2);
    await b.clic('#btn-version');
    await modal(b, 'no guarda versiones'); await b.boton('Crear historial');
    await modal(b, 'Guardar versión');
    await b.ev("document.getElementById('v-mensaje').focus();1"); await b.escribir('Primer día');
    await b.tecla('Enter'); await sinModal(b);
    const g = spawnSync('git', ['log', '--oneline', '--name-only'], { cwd: e.proyecto, encoding: 'utf8' }).stdout;
    assert.match(g, /Primer día/); assert.match(g, /01_huerto\.tex/); assert.doesNotMatch(g, /main\.aux/);
  }, { ficheros: TESIS }],

  ['jornada 2: capítulo nuevo, renombrar, figura y tabla, compilar solo y todo', async (b, e) => {
    await b.fichero(C1);
    await b.ev("document.querySelector('.fichero-nuevo').click();1");
    await modal(b, 'Nuevo capítulo');
    await b.ev("document.getElementById('n-titulo').focus();1"); await b.escribir('Cosecha y año');
    await b.tecla('Enter'); await sinModal(b);
    await b.espera("/^capitulos\\/03_/.test(window.__editor.state.path)", 'abrir el capítulo nuevo');
    await b.alFinal(); await b.escribir('Recogemos en otoño.\n');
    await b.guardado();
    await b.tecla('F2');
    await modal(b, 'Cambiar el nombre').catch(async () => { await b.ev("document.querySelector('.item-fichero[data-path^=\"capitulos/03\"]').focus();1"); await b.tecla('F2'); await modal(b, 'Cambiar el nombre'); });
    await valor(b, 'r-nombre', '03_cosecha del año'); await b.boton('Cambiar nombre'); await sinModal(b);
    await b.espera("window.__editor.state.path==='capitulos/03_cosecha del año.tex'", 'el nombre nuevo');
    assert.match(e.leer('main.tex'), /\\include\{capitulos\/03_cosecha del año\}/);
    const csv = path.join(e.raiz, 'datos año.csv');
    fs.writeFileSync(csv, Buffer.from('Mes;"Kilos\r\nrecogidos"\r\nJunio;1,5\r\nJulio;12,25\r\n', 'latin1'));
    await b.alFinal(); await menu(b, 'btn-insertar', 'btn-tabla'); await modal(b, 'Tabla');
    await valor(b, 't-origen', '"' + csv + '"'); await valor(b, 't-nombre', 'kilos'); await b.boton('Generar e insertar'); await sinModal(b);
    assert.match(await b.texto(), /\\input\{tablas\/cap03\/kilos\}/);
    assert.match(e.leer('tablas/cap03/kilos.tex'), /Mes & Kilos recogidos[\s\S]*1\.5[\s\S]*12\.25/);
    const py = path.join(e.raiz, 'figura.py');
    fs.writeFileSync(py, ['import sys', 'ob = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>", b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 100 50]/Resources<<>>>>"]',
      'out, pos = b"%PDF-1.4\\n", []', 'for n, o in enumerate(ob, 1):', '    pos.append(len(out)); out += b"%d 0 obj%s endobj\\n" % (n, o)',
      'x = len(out); out += b"xref\\n0 4\\n0000000000 65535 f \\n" + b"".join(b"%010d 00000 n \\n" % p for p in pos)',
      'out += b"trailer<</Size 4/Root 1 0 R>>\\nstartxref\\n%d\\n%%%%EOF\\n" % x', 'open(sys.argv[1], "wb").write(out)', ''].join('\n'));
    const python = spawnSync('py', ['-c', 'import sys;print(sys.executable)'], { encoding: 'utf8' }).stdout.trim();
    await b.alFinal(); await b.tecla('Enter'); await menu(b, 'btn-insertar', 'btn-figura'); await modal(b, 'Figura');
    await valor(b, 'f-script', py); await valor(b, 'f-nombre', 'mapa'); await b.boton('Generar e insertar');
    await modal(b, 'Intérprete de Python');   // diálogo de la app (ya no el prompt del navegador)
    await valor(b, 'py-ruta', python); await b.boton('Guardar'); await sinModal(b, 30000);
    assert.ok(fs.existsSync(e.ruta('figuras/cap03/mapa.pdf')));
    await b.guardado();
    const solo = await b.compilar(true);
    assert.ok(solo.ok, JSON.stringify(solo.errores)); assert.equal(solo.solo, 'capitulos/03_cosecha del año');
    const todo = await b.compilar();
    assert.ok(todo.ok, JSON.stringify(todo.errores)); assert.ok(todo.paginas > solo.paginas);
  }, { ficheros: TESIS }],

  ['jornada 3: romper el LaTeX, encontrar el error, arreglarlo y recuperar el PDF', async (b) => {
    await b.fichero(C1);
    assert.ok((await b.compilar()).ok);
    await b.fichero(C2); await b.alFinal(); await b.escribir('\nAquí \\malísima y sigo');
    const mal = await b.compilar();
    assert.equal(mal.ok, false); assert.equal(mal.errores[0].fichero, C2); assert.equal(mal.errores[0].linea, 5);
    assert.match(await b.txt('pdf-info'), /anterior a la última compilación/);
    await b.fichero(C1);
    await b.tecla('F8');
    await b.espera(`window.__editor.state.path==='${C2}'&&window.__editor.cm.getCursor().line===4`, 'ir al error con F8');
    await b.ev("(()=>{const c=window.__editor.cm,l=c.getLine(4),i=l.indexOf('\\\\mal');c.setSelection({line:4,ch:i},{line:4,ch:i+9});return 1})()");
    await b.tecla('Delete');
    const bien = await b.compilar();
    assert.ok(bien.ok, JSON.stringify(bien.errores));
    assert.equal(await b.ev("document.querySelectorAll('.marca-build').length"), 0);
    assert.doesNotMatch(await b.txt('pdf-info'), /anterior/);
  }],

  ['jornada 4: recuperar una versión del historial y deshacerlo', async (b, e) => {
    await b.fichero(C1);
    const original = await b.texto();
    await b.alFinal(); await b.escribir(' Frase nueva.'); await b.guardado();
    await b.ev("(()=>{const c=window.__editor.cm;c.focus();c.execCommand('selectAll');return 1})()"); await b.tecla('Delete'); await b.guardado();
    assert.equal(e.leer(C1), '');
    await b.clic('#btn-historial'); await modal(b, 'Historial');
    await dormir(500);
    const n = await b.ev("document.querySelectorAll('.hist-lista button').length"); assert.ok(n >= 1);
    await b.ev("[...document.querySelectorAll('.hist-lista button')].pop().click();1"); await dormir(500);
    await b.boton('Restaurar esta versión'); await sinModal(b); await b.guardado();
    await hasta(() => e.leer(C1) === original, 'restaurar el original');
    await b.ev('window.__editor.cm.focus()'); await b.tecla('z', 2); await dormir(300);
    assert.equal(await b.texto(), '');
    await b.tecla('y', 2); await b.guardado();
    assert.equal(e.leer(C1), original);
  }],

  ['jornada 5: exportar a Word y a ZIP, y compilar el ZIP en otra carpeta', async (b, e) => {
    const d = await b.descargas();
    await b.fichero(C1); await b.alFinal(); await b.escribir('\nVer \\url{https://ejemplo.org/a%20b} y \\cref{ch:riego}. % nota\n'); await b.guardado();
    await menu(b, 'btn-mas', 'btn-word');
    await b.espera("/^Word/.test(document.getElementById('build-resumen').textContent)", 'exportar', 120000);
    assert.match(await b.txt('build-resumen'), /Word descargado/);
    await hasta(() => fs.existsSync(path.join(d, 'tesis.docx')), 'descargar el Word');
    const x = spawnSync('py', ['-I', '-c', 'import zipfile,sys,re;sys.stdout.reconfigure(encoding="utf-8");print(re.sub("<[^>]+>","",zipfile.ZipFile(sys.argv[1]).read("word/document.xml").decode()))', path.join(d, 'tesis.docx')], { encoding: 'utf8' }).stdout;
    assert.match(x, /Los tomates crecen al sol/); assert.match(x, /a%20b/); assert.doesNotMatch(x, /nota/);
    await b.clic('#btn-zip'); await modal(b, 'Proyecto descargado'); await b.boton('Cerrar');
    const zip = await hasta(() => fs.readdirSync(d).find((f) => f.endsWith('.zip')), 'descargar el ZIP');
    const otra = path.join(e.raiz, 'otra carpeta'); fs.mkdirSync(otra);
    spawnSync('py', ['-I', '-c', 'import zipfile,sys;zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])', path.join(d, zip), otra]);
    const c = fs.existsSync(path.join(otra, 'main.tex')) ? otra : path.join(otra, fs.readdirSync(otra)[0]);
    assert.ok(!fs.existsSync(path.join(c, 'build')) || !fs.readdirSync(path.join(c, 'build')).some((f) => f.endsWith('.aux')));
    for (const sub of ['capitulos', 'apendices']) fs.mkdirSync(path.join(c, 'sal', sub), { recursive: true });
    const r = spawnSync('lualatex', ['-interaction=nonstopmode', '-halt-on-error', '-output-directory=sal', 'main.tex'], { cwd: c, encoding: 'utf8' });
    assert.equal(r.status, 0, (r.stdout || '').slice(-400));
  }, { ficheros: { ...MINITESIS, 'main.tex': MINITESIS['main.tex'].replace('\\begin{document}', '\\usepackage{hyperref,cleveref}\n\\begin{document}') } }],

  ['jornada 6: proyecto nuevo con la plantilla básica, cambiar el motor y volver', async (b, e) => {
    await pulsar(b, 'btn-proyectos');
    await b.espera("!document.getElementById('inicio').hidden", 'el inicio');
    await b.ev("document.getElementById('ini-nombre').focus();1"); await b.escribir('Artículo del año');
    await b.clic('#btn-ini-crear');
    await b.espera("document.getElementById('nombre-proyecto').textContent.includes('Artículo')", 'abrir el proyecto nuevo', 20000);
    await b.espera("!!window.__editor.state.path&&!window.__editor.state.abriendo", 'abrir el principal');
    assert.ok((await b.compilar()).ok, JSON.stringify(await b.ev('window.__editor.state.lastBuild')));
    for (const m of ['pdfLaTeX', 'LuaLaTeX']) {
      await b.clic('#btn-motor');
      await b.espera(`document.getElementById('motor-txt').textContent==='${m}'`, 'pasar a ' + m, 60000);
      await b.espera("!document.getElementById('btn-compilar').disabled", 'compilar', 120000);
      await dormir(300);
      assert.equal(await b.dialogo(), null);
      assert.ok(await b.ev('window.__editor.state.lastBuild.ok'));
    }
    await b.alFinal(); await b.escribir('% fin'); await b.guardado();
    assert.equal(e.leer(C1), MINITESIS[C1]);   // el otro proyecto sigue igual
  }],

  ['jornada 7: chat con un fragmento, parar y empezar otra conversación', async (b, e) => {
    await b.fichero(C1);
    await b.ev("window.__editor.cm.setSelection({line:2,ch:0},{line:2,ch:11});1");
    await b.clic('#ptab-chat');
    await b.espera("[...document.querySelectorAll('button')].some(x=>x.textContent==='Aceptar y usar el chat')", 'el aviso del chat', 30000);
    await b.ev("[...document.querySelectorAll('button')].find(x=>x.textContent==='Aceptar y usar el chat').click();1");
    await valor(b, 'chat-adjunto', 'seleccion');
    await b.ev("document.getElementById('chat-texto').focus();1"); await b.escribir('¿Está bien?'); await b.tecla('Enter');
    await b.espera("document.getElementById('chat-lista').innerText.includes('Empiezo')", 'la respuesta');
    assert.match(fs.readFileSync(path.join(e.raiz, 'claude_falso', 'visto.txt'), 'utf8'), /Los tomates/);
    await b.clic('#btn-chat-parar');
    await b.espera("!document.getElementById('btn-chat-enviar').hidden", 'parar', 5000);
    assert.match(await b.txt('chat-lista'), /Respuesta detenida/);
    await b.clic('#btn-chat-nuevo');
    assert.doesNotMatch(await b.txt('chat-lista'), /Empiezo/);
    assert.equal(await b.ev('document.querySelectorAll("#chat-lista script,#chat-lista img").length'), 0);
    assert.equal(e.leer(C1), MINITESIS[C1]);
  }, { chat: [INIT, trozo('Empiezo con una frase larga <img src=x onerror=alert(1)> para que se vea. '), { espera: 25 }, trozo('fin'), FIN] }],

  ['jornada 8: sesión larga', async (b, e) => {
    const memoria = async () => { await b.send('HeapProfiler.collectGarbage'); return (await b.send('Runtime.getHeapUsage')).usedSize / 1e6; };
    const ms = [];
    await b.fichero(C1); await dormir(1500);
    const antes = await memoria();
    const esperado = { [C1]: await b.texto(), [C2]: e.leer(C2) };
    let f = C1;
    for (let i = 0; i < 210; i++) {
      if (i % 7 === 6) { f = f === C1 ? C2 : C1; const t = Date.now(); await abrirFich(b, f); ms.push(Date.now() - t); }
      await b.alFinal();
      const x = i % 10 ? ` v${i}` : `\nLínea ${i} con ñ.`;
      await b.escribir(x); esperado[f] += x;
      if (i % 21 === 20) { const r = await b.compilar(); assert.ok(r.ok, JSON.stringify(r.errores)); }
    }
    await b.guardado();
    for (const c of [C1, C2]) assert.equal(e.leer(c).replace(/\n +/g, '\n'), esperado[c].replace(/\n +/g, '\n'));   // el editor sangra las líneas
    const despues = await memoria(), lento = Math.max(...ms);
    console.log(`       memoria ${antes.toFixed(1)} -> ${despues.toFixed(1)} MB; cambio de fichero, máximo ${lento} ms (${ms.length} cambios)`);
    assert.ok(despues - antes < 60, 'la memoria crece demasiado');
    const hijos = spawnSync('powershell', ['-NoProfile', '-Command', `(Get-CimInstance Win32_Process | ? { $_.Name -match 'latex|biber|makegloss' -and $_.CommandLine -match [regex]::Escape('${path.basename(e.raiz)}') } | measure).Count`], { encoding: 'utf8' }).stdout.trim();
    assert.equal(hijos, '0');
  }],
];
