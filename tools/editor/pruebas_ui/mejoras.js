/* Mejoras de diciembre de 2026: un caso por cada cosa que se ganó al escribir. */
'use strict';
const assert = require('assert'), fs = require('fs'), path = require('path');
const { spawnSync } = require('child_process');
const { dormir, MINITESIS, SIMPLE } = require('./arnes.js');
const C1 = 'capitulos/01_huerto.tex', C2 = 'capitulos/02_riego.tex';

const CON_FIGURA = { ...MINITESIS,
  [C2]: MINITESIS[C2] + '\n\\begin{figure}[htbp]\n  \\caption{Producción de tomates por parcela}\n  \\label{fig:art10}\n\\end{figure}\n' };

// Las ventanas de Windows no se pueden manejar desde aquí: en la copia de la app, «elegir» responde con lo que diga un fichero
async function ventanaFalsa(b, e) {
  const f = path.join(e.raiz, 'elegido.txt');
  fs.appendFileSync(path.join(e.tools, 'editor', 'proyectos.py'),
    `\n\ndef orden_selector():\n    return [sys.executable, "-c", "import sys;sys.stdout.reconfigure(encoding='utf-8');print(open(sys.argv[1],encoding='utf-8').read())", ${JSON.stringify(f)}]\n\n\norden_selector_zip = orden_selector\n`);
  await e.parar(); await e.arrancar(); await b.abrir(e.url);
  return (ruta) => fs.writeFileSync(f, ruta);
}
const titulo = (b, t, ms) => b.espera(`!document.getElementById('modal-fondo').hidden&&document.getElementById('modal-titulo').textContent===${JSON.stringify(t)}`, 'el diálogo ' + t, ms);
const enZip = (z) => JSON.parse(spawnSync('py', ['-I', '-c', 'import zipfile,sys,json;print(json.dumps(sorted(zipfile.ZipFile(sys.argv[1]).namelist())))', z], { encoding: 'utf8' }).stdout);
const paleta = async (b, t) => { await b.tecla('k', 2); await b.escribir(t); await dormir(150); await b.tecla('Enter'); };

module.exports = [
  ['copia de seguridad: pide la carpeta, guarda antes lo escrito y la recuerda', async (b, e) => {
    const elegir = await ventanaFalsa(b, e), destino = path.join(e.raiz, 'copias ñ');
    fs.mkdirSync(destino);
    await b.fichero(C1); await b.alFinal(); await b.escribir('Recién escrito.');
    elegir('');
    await b.clic('#btn-copia'); await titulo(b, 'Carpeta de las copias de seguridad'); await b.boton('Elegir carpeta…');
    await b.espera("document.getElementById('modal-fondo').hidden", 'cancelar');
    assert.deepEqual(fs.readdirSync(destino), []);
    elegir(e.proyecto);   // dentro del proyecto no vale, y se puede elegir otra sin salir
    await b.clic('#btn-copia'); await titulo(b, 'Carpeta de las copias de seguridad'); await b.boton('Elegir carpeta…');
    await b.espera("document.getElementById('modal-error').textContent.includes('dentro del propio proyecto')", 'el aviso');
    elegir(destino);
    await b.boton('Elegir carpeta…'); await titulo(b, 'Copia de seguridad hecha', 30000);
    assert.match(await b.txt('modal-cuerpo'), /misma unidad[\s\S]*_extra\.zip[\s\S]*Upload Project[\s\S]*LuaLaTeX/);
    const zips = fs.readdirSync(destino).sort();
    assert.equal(zips.length, 2);
    const principal = path.join(destino, zips.find((x) => !x.endsWith('_extra.zip')));
    assert.deepEqual(enZip(principal), Object.keys(MINITESIS).sort());
    assert.ok(e.leer(C1).endsWith('Recién escrito.'));
    await b.tecla('Escape');
    await dormir(1100);
    await paleta(b, 'copia de seg'); await titulo(b, 'Copia de seguridad hecha', 30000);   // ya no pregunta
    assert.equal(fs.readdirSync(destino).length, 4);
    await b.boton('Cambiar carpeta'); await titulo(b, 'Cambiar la carpeta de las copias'); await b.boton('Cancelar');
    fs.rmSync(destino, { recursive: true });
    await b.clic('#btn-copia'); await titulo(b, 'Carpeta de las copias de seguridad');
    assert.match(await b.txt('modal-cuerpo'), /no está disponible/);
    assert.ok(!fs.existsSync(destino));
    await b.tecla('Escape');
    await b.alFinal(); await b.escribir(' Sigo.'); await b.guardado();   // el editor queda libre
    assert.ok(e.leer(C1).endsWith(' Sigo.'));
  }, { ficheros: { ...MINITESIS, '.claude/nota.md': 'x' } }],
  ['abrir un ZIP: crea el proyecto, pregunta el principal y no pisa nada', async (b, e) => {
    const elegir = await ventanaFalsa(b, e), zip = path.join(e.raiz, 'De Overleaf ñ.zip');
    const hecho = spawnSync('py', ['-I', '-c', 'import zipfile,sys,json\nwith zipfile.ZipFile(sys.argv[1],"w") as z:\n for n,t in json.load(sys.stdin).items(): z.writestr(n,t)', zip],
      { input: JSON.stringify({ 'doc/uno.tex': SIMPLE['main.tex'], 'doc/dos.tex': SIMPLE['main.tex'], 'doc/partes/uno.tex': 'Parte.\n', 'doc/.git/config': 'x' }), encoding: 'utf8' });
    assert.equal(hecho.status, 0, hecho.stderr);
    elegir(zip);
    await b.clic('#btn-proyectos'); await b.espera("!document.getElementById('inicio').hidden", 'el inicio');
    await b.clic('#btn-ini-zip'); await titulo(b, 'Abrir ZIP');
    assert.equal(await b.ev("document.getElementById('zip-nombre').value"), 'De Overleaf ñ');
    assert.match(await b.txt('modal-cuerpo'), /ejecuta el código/);
    await b.ev("document.getElementById('zip-nombre').value='con';1"); await b.boton('Abrir');
    await b.espera("document.getElementById('modal-error').textContent.includes('nombre')", 'el nombre no válido');
    await b.ev("document.getElementById('zip-nombre').value='Importado';1"); await b.boton('Abrir');
    await titulo(b, '¿Cuál es el documento principal?'); await b.boton('uno.tex');
    await b.espera("document.getElementById('nombre-proyecto').textContent.includes('Importado')", 'abrir el proyecto', 20000);
    await titulo(b, 'Proyecto creado', 20000);
    assert.match(await b.txt('modal-cuerpo'), /descartado 1 fichero/); await b.boton('Cerrar');
    const d = path.join(e.raiz, 'proyectos', 'Importado');
    assert.deepEqual(fs.readdirSync(d).sort(), ['dos.tex', 'partes', 'uno.tex']);   // sin .git y sin build: no se ha compilado
    await b.espera("window.__editor.state.path==='uno.tex'&&!window.__editor.state.abriendo", 'abrir el principal');
    await paleta(b, 'desde un zip'); await titulo(b, 'Abrir ZIP');
    await b.ev("document.getElementById('zip-nombre').value='Importado';1"); await b.boton('Abrir');
    await b.espera("document.getElementById('modal-error').textContent.includes('Ya existe')", 'el nombre repetido');
    await b.tecla('Escape');
    elegir(path.join(e.raiz, 'x_20261216-101010_extra.zip')); fs.copyFileSync(zip, path.join(e.raiz, 'x_20261216-101010_extra.zip'));
    await paleta(b, 'desde un zip'); await titulo(b, 'No se puede abrir el ZIP');
    assert.match(await b.txt('modal-cuerpo'), /ZIP principal/);
    assert.deepEqual(fs.readdirSync(path.dirname(d)), ['Importado']);
  }],
  ['una figura se cita por una palabra de su pie', async (b) => {
    await b.fichero(C1);
    await b.alFinal();
    await b.escribir('\\cref{');
    await b.espera("document.querySelectorAll('.CodeMirror-hint').length>=4", 'la lista de etiquetas');
    assert.equal(await b.ev("[...document.querySelectorAll('.CodeMirror-hint')].find(x=>x.textContent.startsWith('fig:art10')).querySelector('.ac-desc').textContent"),
      'Producción de tomates por parcela');
    await b.escribir('produccion');
    await b.espera("document.querySelectorAll('.CodeMirror-hint').length===1", 'quedarse solo con la figura');
    await b.tecla('Enter');
    await b.espera("window.__editor.cm.getValue().endsWith('\\\\cref{fig:art10}')", 'insertar la etiqueta');
  }, { ficheros: CON_FIGURA }],
  ['al insertar una figura se escribe el pie y Tab pasa a la etiqueta', async (b) => {
    await b.fichero(C1);
    await b.alFinal();
    await b.ev("document.getElementById('ltab-recursos').click();1");
    await b.espera("!!document.querySelector('#lista-recursos .rec-item')", 'la lista de figuras');
    await b.clic('#lista-recursos .rec-item');
    await b.ev("[...document.querySelectorAll('#recursos-previa button')].find(x=>x.textContent==='Insertar entorno').click();1");
    await b.escribir('Mapa');
    await b.espera("window.__editor.cm.getValue().includes('\\\\caption{Mapa}')", 'escribir dentro del pie');
    await b.tecla('Tab');
    await b.escribir('norte');
    await b.espera("window.__editor.cm.getValue().includes('\\\\label{fig:norte}')", 'cambiar la etiqueta sin perder fig:');
    await b.tecla('End');
    await b.tecla('Tab');   // ya no quedan paradas: Tab vuelve a ser Tab
    await dormir(200);
    assert.ok(/\\label\{fig:norte\}\s+\n/.test(await b.texto()), 'Tab no ha vuelto a sangrar');
  }, { ficheros: { ...MINITESIS, 'figuras/cap01/mapa.png': 'x' } }],
  ['en una plantilla, Tab recorre el pie y la etiqueta; al salir de ella vuelve a ser Tab', async (b) => {
    await b.fichero(C1);
    await b.alFinal();
    await b.escribir('\\begin{figure');
    await b.espera("!!document.querySelector('.CodeMirror-hint')", 'las plantillas');
    await b.tecla('Enter');
    await b.espera("window.__editor.cm.getValue().includes('\\\\end{figure}')", 'la plantilla');
    await b.escribir('mapa'); await b.tecla('Tab');
    await b.escribir('Pie'); await b.tecla('Tab');
    await b.escribir('uno');
    await b.espera("/includegraphics\\[width=\\\\linewidth\\]\\{mapa\\}\\s+\\\\caption\\{Pie\\}\\s+\\\\label\\{fig:uno\\}/.test(window.__editor.cm.getValue())", 'los tres huecos');
    // Con el cursor ya en la etiqueta, Tab no vuelve al pie: la tecla siguiente lo borraría
    await b.alFinal();
    await b.escribir('\n\\begin{figure');
    await b.espera("!!document.querySelector('.CodeMirror-hint')", 'las plantillas de nuevo');
    await b.tecla('Enter');
    await b.espera("window.__editor.cm.getValue().split('\\\\end{figure}').length===3", 'la otra figura');
    await b.ev("(()=>{const c=window.__editor.cm,l=c.getCursor().line+2;c.setCursor(l,c.getLine(l).length-1);return 1})()");
    await b.tecla('Tab');
    await b.escribir('Z');
    await dormir(200);
    assert.ok(!(await b.texto()).includes('\\caption{Z'), 'Tab ha vuelto al pie');
    await b.alFinal();
    await b.escribir('\n\\begin{table');
    await b.espera("!!document.querySelector('.CodeMirror-hint')", 'las plantillas otra vez');
    await b.tecla('Enter');
    await b.espera("window.__editor.cm.getValue().includes('\\\\end{table}')", 'la segunda plantilla');
    await b.ev('(()=>{const c=window.__editor.cm;c.setCursor(2,0);return 1})()');
    await b.tecla('Tab');
    await dormir(200);
    assert.equal(await b.ev('window.__editor.cm.getCursor().line'), 2, 'Tab ha saltado desde fuera de la plantilla');
  }],
  ['el PDF aprovecha el ancho que sobra sin estrechar el renglón', async (b, e) => {
    const medir = () => b.ev(`(()=>{const a=(s)=>document.querySelector(s).getBoundingClientRect(),z=document.querySelector('#editor-wrap .CodeMirror-sizer');
      return {panel:Math.round(document.getElementById('panel-derecho').getBoundingClientRect().width),sobra:Math.round(a('#centro').right-z.getBoundingClientRect().right+parseFloat(getComputedStyle(z).borderRightWidth)),
      entero:z.clientWidth>=parseFloat(getComputedStyle(z).maxWidth)-1}})()`);
    const a = async (w) => { await b.tamano(w, 900); await dormir(300); return medir(); };
    await b.fichero(C1);
    let m = await a(1920);
    assert.ok(m.entero && m.panel > 600 && m.panel <= 900 && m.sobra < 60, 'a 1920: ' + JSON.stringify(m));
    assert.ok((await a(2560)).panel <= 900, 'el panel no tiene tope');
    assert.equal((await a(1366)).panel, 480);
    m = await a(1920);
    await b.ev("localStorage.setItem('editor_ancho','100');1"); await b.abrir(); await b.fichero(C1); await dormir(300);
    const cien = await medir();
    assert.ok(cien.entero && cien.panel < m.panel, 'con 100 caracteres: ' + JSON.stringify(cien));
    await b.ev("localStorage.removeItem('editor_ancho');1"); await b.abrir();
    // Mover solo el separador de la izquierda no fija el de la derecha; mover el de la derecha sí
    await b.ev("document.getElementById('sep-1').focus();1"); await b.tecla('ArrowRight');
    assert.equal(await b.ev("localStorage.getItem('editor_w_panel')"), null);
    await b.ev("document.getElementById('sep-2').focus();1"); await b.tecla('ArrowRight');
    const mio = (await medir()).panel;
    await b.abrir();
    assert.equal((await medir()).panel, mio, 'no respeta el ancho elegido');
  }],
  ['Buscar enseña la palabra aunque esté al final de un párrafo largo', async (b) => {
    for (const [q, re] of [['calabaza', false], ['calaba.a', true]]) {
      await b.ev(`document.getElementById('ltab-buscar').click();document.getElementById('buscar-q').value='${q}';document.getElementById('buscar-re').checked=${re};document.getElementById('form-buscar').requestSubmit();1`);
      await b.espera("document.getElementById('buscar-estado').textContent.startsWith('3 resultados')", 'los resultados');
      assert.deepEqual(await b.ev("[...document.querySelectorAll('#lista-buscar mark')].map(x=>x.textContent)"), ['calabaza', 'calabaza', 'calabaza']);
      const filas = await b.ev("[...document.querySelectorAll('#lista-buscar mark')].map(x=>x.parentNode.textContent)");
      assert.ok(filas[0].startsWith('…') && filas[0].endsWith('…') && filas[0].length <= 122, filas[0]);
      assert.equal(filas[2], 'Una calabaza corta.');   // una línea corta se ve entera y sin puntos
    }
    await b.ev("document.querySelector('#lista-buscar mark').closest('button,[role=button],.nav-item').click();1");
    await b.espera("(()=>{const c=window.__editor.cm,p=c.getCursor();return c.getRange(p,{line:p.line,ch:p.ch+8})==='calabaza'})()", 'ir a la palabra');
  }, { ficheros: { ...MINITESIS, [C2]: '\\chapter{El riego}\n' + 'agua y sol '.repeat(60) + 'con calabaza ' + 'y tierra '.repeat(40) + '\n' + 'sol '.repeat(80) + 'calabaza\n  Una calabaza corta.\n' } }],
];
