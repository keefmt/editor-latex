/* Un caso por fallo corregido: repite lo que hacía la persona cuando ocurrió. */
'use strict';
const assert = require('assert'), fs = require('fs');
const { dormir, hasta, MINITESIS, INIT, FIN, trozo } = require('./arnes.js');
const C1 = 'capitulos/01_huerto.tex', C2 = 'capitulos/02_riego.tex';
const pulsar = (b, id) => b.ev(`document.getElementById('${id}').click();1`);
const LARGO = 'Empiezo a responder con una frase bastante larga para que se vea desde el principio. ';
const abrirChat = async (b) => {
  await pulsar(b, 'ptab-chat');
  await b.espera("!document.getElementById('chat-zona').hidden||[...document.querySelectorAll('button')].some(x=>x.textContent==='Aceptar y usar el chat')", 'el chat', 30000);
  await b.ev("[...document.querySelectorAll('button')].find(x=>x.textContent==='Aceptar y usar el chat')?.click();1");
  await b.espera("!document.getElementById('chat-zona').hidden", 'la conversación');
};
const preguntar = async (b, t) => { await b.ev("document.getElementById('chat-texto').focus();1"); await b.escribir(t); await b.tecla('Enter'); };

module.exports = [
  ['un aviso que llega tarde no tapa el diálogo de conflicto', async (b, e) => {
    await b.fichero(C1);
    await b.retrasar(/GET .*\/api\/zip/, 2500);
    await b.clic('#btn-zip');
    await dormir(300);
    await b.alFinal(); await b.escribir('mío');
    e.escribir(C1, 'fuera\n');
    await b.tecla('s', 2);
    await b.espera("!document.getElementById('modal-fondo').hidden", 'el conflicto');
    await dormir(3000);
    assert.equal(await b.dialogo(), 'El fichero cambió en disco');
    await b.boton('Sobrescribir');
    await hasta(() => e.leer(C1).includes('mío'), 'guardar el texto propio');
    await b.espera("document.getElementById('modal-titulo').textContent==='Proyecto descargado'", 'el aviso que esperaba');
    await b.boton('Cerrar');
    await b.alFinal(); await b.escribir(' más');
    await b.tecla('s', 2);
    await hasta(() => e.leer(C1).includes('mío más'), 'seguir guardando');
  }],
  ['un aviso que llega tarde no borra lo escrito en otro diálogo', async (b) => {
    await b.fichero(C1);
    await b.retrasar(/GET .*\/api\/zip/, 1500);
    await b.clic('#btn-zip');
    await dormir(300);
    await b.ev("document.querySelector('.fichero-nuevo').click();1");
    await b.espera("!!document.getElementById('n-titulo')", 'Nuevo capítulo');
    await b.ev("document.getElementById('n-titulo').value='Mi título';1");
    await dormir(2200);
    assert.equal(await b.ev("document.getElementById('n-titulo')?.value"), 'Mi título');
  }],
  ['recargar del disco no mezcla dos ficheros', async (b, e) => {
    await b.fichero(C1);
    e.escribir(C1, 'CAMBIADO FUERA\n');
    await b.espera("!document.getElementById('aviso-disco').hidden", 'el aviso de cambio en disco');
    await b.retrasar(/GET .*\/api\/file\?path=/, 900);
    await b.ev(`window.__editor.openFile('${C2}');1`);
    await dormir(100);
    await pulsar(b, 'btn-recargar-disco');
    await dormir(3000);
    await b.normal();
    assert.equal(await b.ev('window.__editor.state.path'), C2);
    assert.ok((await b.texto()).startsWith('\\chapter{El riego}'), 'el 02 muestra el texto del 01');
  }],
  ['convertir a UTF-8 no mezcla dos ficheros', async (b, e) => {
    fs.writeFileSync(e.ruta(C1), Buffer.from('\\chapter{Año}\n', 'latin1'));
    await b.fichero(C1);
    await b.retrasar(/POST .*\/api\/file/, 1200);
    await pulsar(b, 'btn-convertir');
    await dormir(100);
    await b.ev(`window.__editor.openFile('${C2}')`);
    await dormir(1600);
    await b.normal();
    await b.alFinal(); await b.escribir('sigo'); await b.tecla('s', 2);
    await hasta(() => e.leer(C2).includes('sigo'), 'guardar el 02 sin un conflicto falso', 4000);
  }],
  ['un fichero borrado fuera se puede volver a crear con Ctrl+S', async (b, e) => {
    await b.fichero(C1);
    const antes = await b.texto();
    fs.unlinkSync(e.ruta(C1));
    await b.espera("!document.getElementById('aviso-disco').hidden", 'el aviso de borrado');
    await b.ev('window.__editor.cm.focus()');
    await b.tecla('s', 2);
    await b.espera("document.getElementById('modal-titulo').textContent==='El fichero ya no existe'", 'la pregunta', 4000);
    await b.boton('Volver a crearlo');
    await hasta(() => fs.existsSync(e.ruta(C1)), 'volver a crearlo');
    assert.equal(e.leer(C1), antes);
  }],
  ['pulsar compilar dos veces no pierde el botón Cancelar', async (b) => {
    await b.fichero(C1);
    await b.alFinal(); await b.escribir('x');
    b.tecla('Enter', 2); await b.tecla('Enter', 2);
    for (let i = 0; i < 6; i++) { await dormir(100); assert.notEqual(await b.txt('build-resumen'), 'Ya hay una compilación en curso'); }
    await b.espera('!!window.__editor.state.lastBuild', 'compilar', 60000);
    assert.equal(await b.ev('window.__editor.state.lastBuild.ok'), true);
  }],
  ['tras reiniciar el servidor, recargar explica qué hacer', async (b, e) => {
    await b.fichero(C1);
    await e.parar(); await e.arrancar();
    await b.send('Page.reload');
    await dormir(9500);   // los mensajes normales se borran a los 8 s
    const t = await b.ev('document.body.innerText');
    assert.match(t, /dirección nueva/);
  }],
  ['el resaltado de una línea se quita aunque se cambie de fichero', async (b) => {
    await b.fichero(C2);
    await b.ev(`window.__editor.openFile('${C1}',3)`);
    await dormir(150);
    await b.ev(`window.__editor.openFile('${C2}',3)`);
    await dormir(2500);
    await b.ev(`window.__editor.openFile('${C1}')`);
    await dormir(200);
    assert.equal(await b.ev("document.querySelectorAll('.cm-linea-resaltada').length"), 0);
  }],
  ['las palabras de hoy no se mezclan entre dos tesis', async (b) => {
    await b.fichero(C1);
    await b.espera("/hoy/.test(document.getElementById('estado-meta-txt').textContent)", 'el recuento');
    await dormir(500);
    await pulsar(b, 'btn-proyectos');
    await b.espera("document.querySelectorAll('.ini-proy').length===2&&!document.getElementById('inicio').hidden", 'la lista');
    await b.ev("[...document.querySelectorAll('.ini-proy')].find(x=>x.textContent.includes('otra')).click();1");
    await b.espera("document.getElementById('nombre-proyecto').textContent==='otra'", 'abrir la otra');
    await dormir(1500);
    assert.match(await b.txt('estado-meta-txt'), /^\+0 hoy/);
  }, { otros: { otra: { ...MINITESIS, 'capitulos/01_huerto.tex': '\\chapter{A}\n' + 'palabra '.repeat(900) } } }],
  ['lo escrito durante un guardado lento se guarda enseguida', async (b, e) => {
    await b.fichero(C1);
    await b.retrasar(/POST .*\/api\/file/, 3500);
    await b.alFinal(); await b.escribir('uno');
    await dormir(2900);
    await b.escribir(' dos');
    await hasta(() => e.leer(C1).includes('uno dos'), 'guardar la segunda parte', 12000);
  }],
  ['un grupo de pendientes plegado sigue plegado al guardar', async (b, e) => {
    e.escribir(C2, '\\chapter{B}\n% TODO: regar\n');
    await b.fichero(C1);
    await pulsar(b, 'ltab-todos');
    const q = "[...document.querySelectorAll('#lista-todos details')].map(d=>d.open).join()";
    await pulsar(b, 'btn-todos-refrescar');
    await b.espera(q + "==='true'", 'el pendiente');
    await b.ev("document.querySelector('#lista-todos summary').click();1");
    await pulsar(b, 'btn-todos-refrescar');
    await dormir(800);
    assert.equal(await b.ev(q), 'false');
  }],
  ['Enter tras una orden completa baja de línea', async (b) => {
    await b.fichero(C1);
    await b.alFinal(); await b.escribir('\\midrule');
    await dormir(400);
    await b.tecla('Enter'); await b.escribir('X');
    assert.ok((await b.texto()).endsWith('\\midrule\nX'), JSON.stringify((await b.texto()).slice(-20)));
  }],
  ['Enter sigue completando una orden a medias', async (b) => {
    await b.fichero(C1);
    await b.alFinal(); await b.escribir('\\midru');
    await b.espera("!!document.querySelector('.CodeMirror-hints')", 'las sugerencias');
    await dormir(100);   // nadie pulsa Enter en el mismo milisegundo que la última letra
    await b.tecla('Enter');
    await dormir(200);
    assert.ok((await b.texto()).endsWith('\\midrule'), JSON.stringify((await b.texto()).slice(-20)));
  }],
  ['al actualizarse un fichero cambiado fuera se avisa de qué hace Ctrl+Z', async (b, e) => {
    await b.fichero(C1); await b.fichero(C2);
    e.escribir(C1, 'VERSIÓN DE FUERA\n');
    await b.fichero(C1);
    assert.match(await b.txt('mensaje'), /Ctrl\+Z/);
  }],
  ['lo escrito mientras se cambia de motor no desaparece', async (b, e) => {
    await b.ev("window.__editor.openFile('main.tex')");
    await b.espera("window.__editor.state.path==='main.tex'&&!window.__editor.state.abriendo", 'abrir main.tex');
    await b.retrasar(/POST .*\/api\/motor/, 1200);
    await pulsar(b, 'btn-motor');
    await dormir(300);
    const antes = await b.texto();
    await b.ev('window.__editor.cm.focus()'); await b.escribir('% frase');
    const admitido = (await b.texto()) !== antes;
    await b.espera("document.getElementById('motor-txt').textContent==='pdfLaTeX'", 'cambiar el motor', 30000);
    await b.espera("!document.getElementById('btn-compilar').disabled", 'compilar', 60000);
    await dormir(500);
    if (admitido) assert.ok((await b.texto()).includes('% frase'), 'se ha perdido lo escrito');
    assert.match(e.leer('main.tex'), /TEX program = pdflatex/);
  }],
  ['un capítulo que falta se ve al compilar', async (b, e) => {
    await b.fichero(C1);
    fs.unlinkSync(e.ruta(C2));
    const r = await b.compilar();
    assert.equal(r.ok, true);
    assert.match(await b.txt('build-resumen'), /1 fichero que falta/);
    assert.match(await b.txt('panel-build'), /No se encuentra capitulos\/02_riego\.tex/);
    assert.ok(await b.visible('#panel-build'));
  }],
  ['que falte bibtex no se cuenta como un fichero que falta', async (b) => {
    await b.fichero(C1);
    await b.ev(`(() => { const f = window.fetch; window.fetch = async (u, o) => {
      const r = await f(u, o); if (!String(u).includes('/api/build')) return r;
      const d = await r.json(); d.avisos = ['No se encuentra el ejecutable: bibtex'];
      return new Response(JSON.stringify(d), { status: 200, headers: { 'Content-Type': 'application/json' } }); }; return 1; })()`);
    await b.compilar();
    assert.match(await b.txt('panel-build'), /ejecutable: bibtex/);
    assert.doesNotMatch(await b.txt('build-resumen'), /que falta/);
  }],
  ['recargar la página a media respuesta del chat no lo deja bloqueado', async (b, e) => {
    await b.fichero(C1);
    await abrirChat(b);
    await preguntar(b, 'hola');
    await b.espera("document.getElementById('chat-lista').innerText.includes('Empiezo')", 'la respuesta');
    await b.abrir(e.url);
    await abrirChat(b);
    await preguntar(b, 'otra');
    await b.espera("(document.getElementById('chat-lista').innerText.match(/Empiezo/g)||[]).length===1", 'la respuesta nueva', 6000);
  }, { chat: [INIT, trozo(LARGO), { espera: 25 }, trozo('fin'), FIN] }],
];
