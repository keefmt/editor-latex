/* Mejoras de diciembre de 2026: un caso por cada cosa que se ganó al escribir. */
'use strict';
const assert = require('assert');
const { dormir, MINITESIS } = require('./arnes.js');
const C1 = 'capitulos/01_huerto.tex', C2 = 'capitulos/02_riego.tex';

const CON_FIGURA = { ...MINITESIS,
  [C2]: MINITESIS[C2] + '\n\\begin{figure}[htbp]\n  \\caption{Producción de tomates por parcela}\n  \\label{fig:art10}\n\\end{figure}\n' };

module.exports = [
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
