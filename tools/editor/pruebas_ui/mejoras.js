/* Mejoras de diciembre de 2026: un caso por cada cosa que se ganó al escribir. */
'use strict';
const assert = require('assert'), fs = require('fs'), path = require('path');
const { spawnSync } = require('child_process');
const { dormir, MINITESIS, SIMPLE, hasta } = require('./arnes.js');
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

// Mensajes reales de LuaLaTeX, tal como los entrega build.py, y lo que debe leerse
const ERRORES = [
  ['Undefined control sequence. | l.170 The \\badcomand', 'La orden \\badcomand no existe', 'The \\badcomand'],
  ['Undefined control sequence. | l.5 Uso \\mia\n\\mia ->\\interna', 'La orden \\interna, que usa \\mia, no existe', 'Uso \\mia\n\\mia ->\\interna'],
  ['Undefined control sequence. | l.5 \\section{Soil \\mala}', 'Una orden de esta línea no existe', '\\section{Soil \\mala}'],
  ['Missing $ inserted. | l.5 Agua H_', 'El signo _ solo vale dentro de una fórmula', 'Agua H_'],
  ['Missing $ inserted. | l.6', 'Falta un $', ''],
  ["Too many }'s. | l.5 Texto}", 'Sobra una llave }', 'Texto}'],
  ['Extra }, or forgotten $. | l.5 {$x}', 'Falta cerrar $ antes de esta llave }, o la llave sobra', '{$x}'],
  ['Missing number, treated as zero. | l.5 \\\\ [a', 'LaTeX esperaba aquí un número o una medida', '\\\\ [a'],
  ['Paragraph ended before \\emph was complete. | l.6\n{tomates', 'Hay una línea en blanco dentro de \\emph, o falta cerrar su llave', '\n{tomates'],
  ['File ended while scanning use of \\emph . | l.3 \\include{cap/uno}\n{tomates \\par rojos', 'Falta cerrar una llave en \\emph', '\\include{cap/uno}\n{tomates \\par rojos'],
  ['File ended while scanning use of \\@footnotetext. | {Texto', 'Falta cerrar una llave.', '{Texto'],
  ['LaTeX Error: Environment figurra undefined. | l.5 \\begin{figurra}', 'El entorno figurra no existe', '\\begin{figurra}'],
  ['LaTeX Error: \\begin{itemize} on input line 5 ended by \\end{enumerate}. | l.7 \\end{enumerate}', 'El entorno itemize, abierto en la línea 5, se cierra con \\end{enumerate}', '\\end{enumerate}'],
  ['LaTeX Error: \\begin{itemize} on input line 5 ended by \\end{document}. | l.7 \\end{document}', 'Falta \\end{itemize}: el entorno se abre en la línea 5', '\\end{document}'],
  ['LaTeX Error: \\begin{document} ended by \\end{figurra}. | l.7 \\end{figurra}', 'Sobra \\end{figurra}', '\\end{figurra}'],
  ["LaTeX Error: File `no_existe' not found. | l.5 \\includegraphics{no_existe}", 'No se encuentra el fichero no_existe', '\\includegraphics{no_existe}'],
  ["LaTeX Error: File `noexiste.sty' not found. | l.3 \\begin", 'No se encuentra el paquete noexiste', '\\begin'],
  ['Misplaced alignment tab character &. | l.5 Salt &', 'Aquí no puede ir un &', 'Salt &'],
  ['Extra alignment tab has been changed to \\cr. | l.6 a & b &', 'Esta fila tiene más columnas que la tabla', 'a & b &'],
  ["You can't use `macro parameter character #' in horizontal mode. | l.5 Item #", 'Aquí no puede ir un #', 'Item #'],
  ['LaTeX Error: Lonely \\item--perhaps a missing list environment. | l.5 \\item s', 'Hay un \\item fuera de una lista', '\\item s'],
  ["LaTeX Error: Something's wrong--perhaps a missing \\item. | l.7 \\end{itemize}", 'Falta un \\item', '\\end{itemize}'],
  ['Double subscript. | l.5 $x_1_', 'Hay dos subíndices seguidos', '$x_1_'],
  ['Illegal unit of measure (pt inserted). | l.5 \\hspace{3}', 'Falta una medida o su unidad', '\\hspace{3}'],
  ['LaTeX Error: \\caption outside float. | l.5 \\caption', 'Hay un \\caption fuera de una figura o tabla', '\\caption'],
  ['LaTeX Error: Command \\mia already defined. | l.5 \\newcommand{\\mia}{x}', 'La orden \\mia ya existe', '\\newcommand{\\mia}{x}'],
];
const RARO = 'Package raro Error: algo | raro. | l.9 \\raro';

module.exports = [
  ['Reemplazar: la vista previa vieja no se puede aplicar y las líneas con emojis funcionan', async (b, e) => {
    await b.fichero(C1);
    await b.clic('.ltabs button[data-ltab="buscar"]');
    await b.clic('#buscar-q'); await b.escribir('marea'); await b.tecla('Enter');
    await b.espera("document.querySelectorAll('#lista-buscar .nav-item').length===2", 'dos resultados');
    await b.clic('#btn-reemplazo-abrir'); await b.clic('#buscar-por'); await b.escribir('ola');
    await b.espera("document.querySelectorAll('#lista-buscar ins').length===2&&!document.getElementById('btn-reemplazar').disabled", 'la vista previa');
    // con caracteres fuera del plano básico la coincidencia se recorta bien
    assert.deepEqual(await b.ev("[...document.querySelectorAll('#lista-buscar del')].map((x) => x.textContent)"), ['marea', 'marea']);
    assert.ok((await b.ev("document.querySelector('#lista-buscar .nav-item').textContent")).includes('\u{1F642} '));
    // sigue escribiendo mientras la respuesta tarda: el botón espera y no se aplica un texto viejo
    await b.retrasar(/GET .*api\/search/, 1200);
    await b.escribir('X');
    assert.equal(await b.ev("document.getElementById('btn-reemplazar').disabled"), true, 'sin vista previa vigente no se reemplaza');
    await dormir(600);
    assert.equal(await b.ev("document.getElementById('btn-reemplazar').disabled"), true, 'la respuesta vieja no lo reactiva');
    await b.espera("[...document.querySelectorAll('#lista-buscar ins')].every((x)=>x.textContent==='olaX')&&!document.getElementById('btn-reemplazar').disabled", 'la vista previa nueva', 8000);
    await b.normal();
    await b.clic('#btn-reemplazar');
    await b.espera("/^2 reemplazos/.test(document.getElementById('buscar-estado').textContent)", 'el resumen');
    assert.ok(e.leer(C1).includes('\u{1F642} olaX \u{1F642} olaX'), e.leer(C1));
    assert.ok(!e.leer(C1).includes('marea'));
  }, { ficheros: { ...MINITESIS, [C1]: MINITESIS[C1] + '\u{1F642} marea \u{1F642} marea\n' } }],
  ['Reemplazar en el proyecto: vista previa, selección, documentos abiertos al día y deshacer', async (b, e) => {
    const O1 = e.leer(C1), O2 = e.leer(C2);
    await b.fichero(C2); await b.fichero(C1);   // C1 a la vista, C2 abierto en segundo plano
    await b.clic('.ltabs button[data-ltab="buscar"]');
    const q = (c) => b.ev(c);
    const pestana = async (f) => { await b.clic(`#abiertos button[data-path="${f}"]`); await b.espera(`window.__editor.state.path===${JSON.stringify(f)}&&!window.__editor.state.abriendo`, 'abrir ' + f); };
    await b.clic('#buscar-q'); await b.escribir('marea'); await b.tecla('Enter');
    await b.espera("document.querySelectorAll('#lista-buscar .nav-item').length===3", 'tres resultados');
    assert.equal(await b.visible('#buscar-por'), false, 'el reemplazo empieza oculto');
    assert.equal(await q("document.querySelectorAll('#lista-buscar input').length"), 0, 'sin casillas hasta abrir el reemplazo');
    // abrir el reemplazo: accesible y con vista previa de lo que cambiaría
    await b.clic('#btn-reemplazo-abrir');
    assert.equal(await q("document.getElementById('btn-reemplazo-abrir').getAttribute('aria-expanded')"), 'true');
    assert.equal(await q("document.getElementById('btn-reemplazo-abrir').getAttribute('aria-controls')"), 'buscar-reemplazo');
    assert.equal(await b.visible('#buscar-por'), true);
    assert.equal(await q("document.getElementById('btn-reemplazar').disabled"), true, 'sin texto de reemplazo no se puede');
    await b.clic('#buscar-por'); await b.escribir('\\ola');
    await b.espera("document.querySelectorAll('#lista-buscar del').length===3&&document.querySelectorAll('#lista-buscar ins').length===3", 'la vista previa');
    assert.deepEqual(await q("[...document.querySelectorAll('#lista-buscar del')].map((x) => x.textContent)"), ['marea', 'marea', 'Marea']);
    assert.deepEqual(await q("[...new Set([...document.querySelectorAll('#lista-buscar ins')].map((x) => x.textContent))]"), ['\\ola'], 'la barra va literal');
    assert.equal(await q("document.querySelectorAll('#lista-buscar input[type=checkbox]:checked').length"), 5, '3 resultados y 2 ficheros, todo marcado');
    await b.espera("document.getElementById('btn-reemplazar').textContent==='Reemplazar 3 en 2 ficheros'&&!document.getElementById('btn-reemplazar').disabled", 'el botón');
    // quitar un resultado: su fichero queda a medias
    await b.clic('#lista-buscar input[aria-label="Reemplazar en ' + C1 + ':8"]');
    await b.espera("document.getElementById('btn-reemplazar').textContent==='Reemplazar 2 en 2 ficheros'", 'dos elegidos');
    assert.equal(await q("document.querySelector('#lista-buscar input[aria-label^=\"Reemplazar las coincidencias de " + C1 + "\"]').indeterminate"), true);
    // el aviso de «cambió en disco» no debe salir con el reemplazo
    await b.clic('#btn-reemplazar');
    await b.espera("/^2 reemplazos en 2 ficheros/.test(document.getElementById('buscar-estado').textContent)", 'el resumen');
    assert.equal(e.leer(C1), O1.replace('La marea sube.', 'La \\ola sube.'));
    assert.equal(e.leer(C2), O2.replace('Marea baja.', '\\ola baja.'));
    const t1 = await b.texto();
    assert.ok(t1.includes('La \\ola sube.') && t1.includes('Otra marea.'), 'el documento a la vista se ha recargado');
    assert.equal(await q('window.__editor.state.dirty'), false);
    assert.equal(await q("document.getElementById('btn-reemplazo-deshacer').offsetParent!==null"), true, 'se ofrece deshacer');
    // el de segundo plano también está al día y no avisa de nada
    await pestana(C2);
    assert.ok((await b.texto()).includes('\\ola baja.'));
    assert.ok(!/había cambiado/.test(await b.txt('mensaje')), 'sin aviso de cambio externo');
    assert.equal(await b.visible('#aviso-disco'), false);
    // Deshacer
    await b.clic('#btn-reemplazo-deshacer');
    await b.espera("/^Reemplazo deshecho: 2 ficheros restaurados/.test(document.getElementById('buscar-estado').textContent)", 'deshacer');
    assert.equal(e.leer(C1), O1); assert.equal(e.leer(C2), O2);
    assert.ok((await b.texto()).includes('Marea baja.'), 'el documento a la vista vuelve a como estaba');
    assert.equal(await q("document.getElementById('buscar-deshacer').hidden"), true);
    // con más de 500 coincidencias no se reemplaza
    e.escribir(C2, 'x '.repeat(600) + '\n');
    await b.clic('#buscar-q'); await b.ev("document.getElementById('buscar-q').select();1"); await b.escribir('x'); await b.tecla('Enter');
    await b.espera("/límite de 500/.test(document.getElementById('buscar-estado').textContent)", 'el límite');
    assert.equal(await q("document.getElementById('btn-reemplazar').disabled"), true);
    assert.match(await b.txt('buscar-estado'), /afina la búsqueda/);
  }, { ficheros: { ...MINITESIS, [C1]: MINITESIS[C1] + 'La marea sube.\nOtra marea.\n', [C2]: MINITESIS[C2] + 'Marea baja.\n' } }],
  ['los colores con poco contraste ya llegan a 4,5 (texto) y 3 (marcas) en los dos temas', async (b) => {
    await b.fichero(C1);
    await b.alFinal(); await b.escribir('\n% un comentario');
    const luz = (c) => { const [r, g, bl] = c.match(/[\d.]+/g).slice(0, 3).map((x) => { x /= 255; return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r + 0.7152 * g + 0.0722 * bl; };
    const ratio = (a, c) => { const [x, y] = [luz(a), luz(c)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
    const leer = () => b.ev(`(()=>{
      const cs=(e,p)=>getComputedStyle(e,p||null), v=(n)=>cs(document.documentElement).getPropertyValue(n).trim();
      const pinta=(c,n)=>{const d=document.createElement('div');d.style.cssText='position:fixed;left:-99px;color:'+v(n)+';background:'+v(n);document.body.append(d);const r=cs(d).backgroundColor;d.remove();return r};
      const cm=window.__editor.cm.getWrapperElement(), com=cm.querySelector('.cm-comment');
      const act=document.createElement('span');act.className='cm-busqueda-actual';cm.querySelector('.CodeMirror-lines').append(act);
      const e=document.getElementById('estado-build');e.classList.add('aviso');if(!e.textContent)e.textContent='x';
      const r={comentario:cs(com).color,texto:cs(cm.querySelector('.CodeMirror-lines')).color,actualFondo:cs(act).backgroundColor,actualTexto:cs(act).color,
        punto:cs(e,'::before').backgroundColor,sep:cs(document.getElementById('sep-1'),'::before').backgroundColor,
        seleccion:pinta(0,'--sel-editor'),resaltada:pinta(0,'--linea-resaltada'),fondo:pinta(0,'--cm-fondo'),superficie:pinta(0,'--superficie'),bg:pinta(0,'--bg')};
      act.remove();e.classList.remove('aviso');return r})()`);
    const t = {};
    for (const tema of ['claro', 'oscuro']) {
      await b.ev(`document.documentElement.setAttribute('data-tema','${tema}');1`);
      await dormir(150);
      const c = await leer();
      t[tema] = {
        'comentario sobre la selección': ratio(c.comentario, c.seleccion), 'comentario sobre la línea resaltada': ratio(c.comentario, c.resaltada), 'comentario sobre el fondo': ratio(c.comentario, c.fondo),
        'texto sobre el resultado actual de la búsqueda': ratio(c.actualTexto, c.actualFondo),
        'punto de aviso': ratio(c.punto, c.superficie), 'separadores': Math.min(ratio(c.sep, c.superficie), ratio(c.sep, c.bg)),
      };
    }
    const minimo = (k) => (/punto|separadores/.test(k) ? 3 : 4.5);
    const malos = [];
    for (const [tema, m] of Object.entries(t)) for (const [k, r] of Object.entries(m)) if (r < minimo(k)) malos.push(`${tema}: ${k} ${r.toFixed(2)}`);
    assert.deepEqual(malos, [], JSON.stringify(t));
  }],
  ['pegar o arrastrar un PNG abre la importación con el archivo ya elegido, y pegar texto sigue igual', async (b, e) => {
    const PNG = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==';
    // Pega o suelta un fichero sobre el editor, como lo haría el portapapeles o el Explorador
    const darFichero = (tipo, nombre, mime) => b.ev(`(()=>{const dt=new DataTransfer();dt.items.add(new File([Uint8Array.from(atob('${PNG}'),c=>c.charCodeAt(0))],${JSON.stringify(nombre)},{type:${JSON.stringify(mime)}}));
      const ed=window.__editor.cm;ed.focus();
      const ev=${JSON.stringify(tipo)}==='paste'?new ClipboardEvent('paste',{clipboardData:dt,bubbles:true,cancelable:true}):new DragEvent('drop',{dataTransfer:dt,bubbles:true,cancelable:true});
      (${JSON.stringify(tipo)}==='paste'?ed.getInputField():ed.getScrollerElement()).dispatchEvent(ev);return ev.defaultPrevented})()`);
    const dialogo = () => b.ev("document.getElementById('modal-fondo').hidden?null:document.getElementById('modal-titulo').textContent");
    const campos = () => b.ev("({n:document.getElementById('png-nombre').value,c:document.getElementById('png-carpeta').value,info:document.querySelector('#modal-cuerpo .ayuda').textContent,previa:!document.querySelector('.png-previa').hidden})");
    await b.fichero(C1);
    await b.alFinal();
    const original = await b.texto();
    // Pegar texto: no se mete nadie
    await b.ev("(()=>{const dt=new DataTransfer();dt.setData('text/plain','texto pegado');window.__editor.cm.getInputField().dispatchEvent(new ClipboardEvent('paste',{clipboardData:dt,bubbles:true,cancelable:true}));return 1})()");
    await b.espera("window.__editor.cm.getValue().endsWith('texto pegado')", 'pegar el texto');
    assert.equal(await dialogo(), null);
    await b.ev('window.__editor.cm.undo();1');
    assert.equal(await b.texto(), original);
    // Un JPEG no se admite, y se dice
    assert.equal(await darFichero('paste', 'foto.jpg', 'image/jpeg'), true);
    await b.espera("/PNG/.test(document.getElementById('mensaje').textContent)", 'el aviso del JPEG');
    assert.equal(await dialogo(), null);
    // Pegar un PNG: diálogo con el archivo, la carpeta del capítulo y un nombre; al aceptar se inserta la figura con el cursor en el pie
    assert.equal(await darFichero('paste', 'image.png', 'image/png'), true, 'el pegado no se ha frenado');
    await b.espera("!document.getElementById('modal-fondo').hidden", 'el diálogo de importar');
    assert.equal(await dialogo(), 'Importar PNG');
    let c = await campos();
    assert.ok(/^imagen_\d{8}_\d{6}$/.test(c.n) && c.c === 'cap01' && c.previa && /image\.png/.test(c.info), JSON.stringify(c));
    const nombre = c.n;
    await b.ev("(()=>{const i=document.getElementById('png-nombre');i.value='pegada';return 1})()");
    await b.boton('Importar');
    await b.espera("document.getElementById('modal-fondo').hidden", 'importar');
    await hasta(() => fs.existsSync(e.ruta('figuras/cap01/pegada.png')), 'guardar el PNG');
    await b.espera("window.__editor.cm.getValue().includes('cap01/pegada')", 'insertar la figura');
    assert.notEqual(nombre, 'pegada');
    const pos = await b.ev("(()=>{const c=window.__editor.cm,p=c.getCursor(),l=c.getLine(p.line);return {l,antes:l.slice(0,p.ch),despues:l.slice(p.ch)}})()");
    assert.ok(pos.antes.endsWith('\\caption{') && pos.despues.startsWith('}'), JSON.stringify(pos));   // el cursor queda dentro del pie
    assert.match(await b.texto(), /includegraphics\[width=\\linewidth\]\{figuras\/cap01\/pegada\}/);
    assert.equal(await dialogo(), null, 'no debe haber un segundo diálogo');
    await b.escribir('Mapa');
    assert.ok((await b.texto()).includes('\\caption{Mapa}'));
    // Soltar un PNG que ya existe: se pregunta antes de reemplazar y Cancelar no toca nada
    assert.equal(await darFichero('drop', 'Mapa.png', 'image/png'), true);
    await b.espera("!document.getElementById('modal-fondo').hidden", 'el diálogo al soltar');
    c = await campos();
    assert.equal(c.n, 'mapa');
    await b.boton('Importar');
    await b.espera("document.getElementById('modal-titulo').textContent==='El fichero ya existe'", 'preguntar antes de reemplazar');
    await b.boton('Cancelar');
    await b.espera("document.getElementById('modal-fondo').hidden", 'cancelar');
    assert.equal(fs.readFileSync(e.ruta('figuras/cap01/mapa.png'), 'utf8'), 'x');
    assert.equal((await b.texto()).split('includegraphics').length, 2, 'cancelar no inserta nada');
    // Sin fichero abierto o de solo lectura no se hace nada
    await b.ev("window.__editor.cm.setOption('readOnly',true);1");
    assert.equal(await darFichero('paste', 'image.png', 'image/png'), false);
    assert.equal(await dialogo(), null);
  }, { ficheros: { ...MINITESIS, 'figuras/cap01/mapa.png': 'x' } }],
  ['la meta diaria se cambia en un diálogo de la app, con el error bajo el campo y Esc', async (b) => {
    await b.fichero(C1);
    const hoy = () => b.txt('estado-meta-txt');
    const dlg = () => b.ev("document.getElementById('modal-fondo').hidden?null:{t:document.getElementById('modal-titulo').textContent,v:(document.getElementById('meta-valor')||{}).value,e:document.getElementById('modal-error').hidden?'':document.getElementById('modal-error').textContent,nativo:0}");
    await b.clic('#estado-meta');
    await b.espera("!document.getElementById('modal-fondo').hidden", 'el diálogo de la meta');
    let d = await dlg();
    assert.equal(d.t, 'Meta diaria de palabras');
    assert.equal(d.v, '500');
    assert.equal(await b.ev("document.activeElement.id"), 'meta-valor');
    await b.ev("(()=>{const i=document.getElementById('meta-valor');i.value='abc';return 1})()");
    await b.tecla('Enter');
    await b.espera("!document.getElementById('modal-error').hidden", 'el error bajo el campo');
    assert.equal((await dlg()).e, 'La meta debe ser un número mayor que 0.');
    await b.tecla('Escape');
    await b.espera("document.getElementById('modal-fondo').hidden", 'cerrar con Esc');
    assert.match(await hoy(), /meta 500$/);
    await b.clic('#estado-meta');
    await b.espera("!document.getElementById('modal-fondo').hidden", 'el diálogo otra vez');
    await b.ev("(()=>{const i=document.getElementById('meta-valor');i.value='800';return 1})()");
    await b.boton('Guardar');
    await b.espera("document.getElementById('modal-fondo').hidden", 'guardar la meta');
    assert.match(await hoy(), /meta 800$/);
    assert.equal(await b.ev("localStorage.getItem('editor_meta')"), '800');
    assert.deepEqual(b.dialogos, [], 'ha salido un diálogo del navegador');
  }],
  ['la ruta de Python y el aviso de reemplazar una figura usan diálogos de la app y dejan abierto el de la figura', async (b, e) => {
    const py = path.join(e.raiz, 'figura.py');
    fs.writeFileSync(py, ['import sys', 'ob = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>", b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 100 50]/Resources<<>>>>"]',
      'out, pos = b"%PDF-1.4\\n", []', 'for n, o in enumerate(ob, 1):', '    pos.append(len(out)); out += b"%d 0 obj%s endobj\\n" % (n, o)',
      'x = len(out); out += b"xref\\n0 4\\n0000000000 65535 f \\n" + b"".join(b"%010d 00000 n \\n" % p for p in pos)',
      'out += b"trailer<</Size 4/Root 1 0 R>>\\nstartxref\\n%d\\n%%%%EOF\\n" % x', 'open(sys.argv[1], "wb").write(out)', ''].join('\n'));
    const python = spawnSync('py', ['-c', 'import sys;print(sys.executable)'], { encoding: 'utf8' }).stdout.trim();
    const valor = (id, v) => b.ev(`(()=>{const e=document.getElementById('${id}');e.focus();e.value=${JSON.stringify(v)};return 1})()`);
    const titulo = () => b.ev("document.getElementById('modal-fondo').hidden?null:document.getElementById('modal-titulo').textContent");
    const error = () => b.ev("document.getElementById('modal-error').hidden?'':document.getElementById('modal-error').textContent");
    await b.fichero(C1);
    await b.alFinal();
    await b.clic('#btn-insertar'); await b.clic('#btn-figura');
    await b.espera("!document.getElementById('modal-fondo').hidden", 'el diálogo de la figura');
    await valor('f-script', py); await valor('f-cap', '01'); await valor('f-nombre', 'mapa');
    await b.boton('Generar e insertar');
    await b.espera("document.getElementById('modal-titulo').textContent.includes('Python')", 'el diálogo de la ruta de Python');
    assert.equal(await b.ev("document.activeElement.id"), 'py-ruta');
    // Una ruta que no existe: el error sale bajo el campo y el diálogo sigue
    await valor('py-ruta', path.join(e.raiz, 'no_existe', 'python.exe'));
    await b.tecla('Enter');
    await b.espera("!document.getElementById('modal-error').hidden", 'el error de la ruta');
    assert.match(await error(), /intérprete/);
    // Esc cierra solo este diálogo; el de la figura vuelve con lo escrito
    await b.tecla('Escape');
    await b.espera("document.getElementById('modal-titulo').textContent.includes('Figura desde script')", 'volver al diálogo de la figura');
    assert.equal(await b.ev("document.getElementById('f-script').value"), py);
    assert.equal(await b.ev("document.getElementById('f-nombre').value"), 'mapa');
    assert.match(await error(), /ruta del intérprete/i);
    await b.boton('Generar e insertar');
    await b.espera("document.getElementById('modal-titulo').textContent.includes('Python')", 'la ruta de Python otra vez');
    await valor('py-ruta', '"' + python + '"');
    await b.boton('Guardar');
    await b.espera("document.getElementById('modal-fondo').hidden", 'generar la figura', 60000);
    assert.ok(fs.existsSync(e.ruta('figuras/cap01/mapa.pdf')));
    assert.match(await b.texto(), /includegraphics\[width=\\linewidth\]\{cap01\/mapa\}/);
    // La misma figura otra vez: se pregunta, con Cancelar como salida y el diálogo de la figura debajo
    await b.clic('#btn-insertar'); await b.clic('#btn-figura');
    await b.espera("document.getElementById('modal-titulo').textContent.includes('Figura desde script')", 'el diálogo de la figura otra vez');
    await valor('f-script', py); await valor('f-cap', '01'); await valor('f-nombre', 'mapa');
    await b.boton('Generar e insertar');
    await b.espera("document.getElementById('modal-titulo').textContent.includes('ya existe')", 'el aviso de reemplazar');
    assert.match(await b.ev("document.getElementById('modal-cuerpo').textContent"), /figuras\/cap01\/mapa\.pdf/);
    assert.equal(await b.ev("document.activeElement.textContent"), 'Cancelar');
    await b.tecla('Escape');
    await b.espera("document.getElementById('modal-titulo').textContent.includes('Figura desde script')", 'volver a la figura tras cancelar');
    assert.equal(await b.ev("document.getElementById('f-nombre').value"), 'mapa');
    const antes = e.leer('capitulos/01_huerto.tex');
    await b.boton('Generar e insertar');
    await b.espera("document.getElementById('modal-titulo').textContent.includes('ya existe')", 'el aviso otra vez');
    await b.boton('Reemplazar');
    await b.espera("document.getElementById('modal-fondo').hidden", 'reemplazar la figura', 60000);
    assert.equal((await b.texto()).split('includegraphics[width=\\linewidth]{cap01/mapa}').length, 3, 'debe haberse insertado la segunda figura');
    assert.deepEqual(b.dialogos, [], 'ha salido un diálogo del navegador');
    assert.equal(await titulo(), null);
  }],
  ['con el panel derecho plegado hay un botón Compilar en la cabecera', async (b) => {
    const cab = () => b.ev(`(()=>{const x=document.getElementById('btn-compilar-cab');if(!x)return null;const r=x.getBoundingClientRect();return {vis:!!x.getClientRects().length,alto:Math.round(r.height),txt:x.textContent.trim(),dis:x.disabled,cls:x.className}})()`);
    await b.tamano(1024, 768); await b.abrir(); await b.fichero(C1); await dormir(300);
    let m = await cab();
    assert.ok(m && m.vis && m.alto === 30 && m.txt === 'Compilar' && /primario/.test(m.cls), JSON.stringify(m));
    assert.equal(await b.visible('#btn-compilar'), false);
    await b.clic('#btn-compilar-cab');
    await b.espera("document.getElementById('btn-compilar').disabled", 'empezar a compilar');
    assert.equal((await cab()).dis, true, 'durante la compilación el botón de la cabecera se desactiva');
    await b.espera("!document.getElementById('btn-compilar').disabled", 'terminar de compilar', 120000);
    assert.equal((await cab()).dis, false);
    assert.ok(await b.ev('window.__editor.state.lastBuild.ok'));
    // Con el panel desplegado el botón sobra: no se ve
    await b.tecla('2', 1);
    await b.espera("document.getElementById('vista-editor').className.indexOf('sin-panel')<0", 'desplegar el panel');
    assert.equal((await cab()).vis, false);
    await b.tecla('2', 1);
    await b.espera("document.getElementById('vista-editor').className.indexOf('sin-panel')>=0", 'plegar el panel');
    assert.equal((await cab()).vis, true);
    // A 1366 el panel empieza desplegado
    await b.tamano(1366, 768); await b.ev('localStorage.clear();1'); await b.abrir(); await b.fichero(C1); await dormir(300);
    assert.equal((await cab()).vis, false);
  }],
  ['la lista de Figuras tiene filas de 40 px y con la vista previa abierta se ven al menos 5', async (b) => {
    await b.fichero(C1);
    await b.ev("document.getElementById('ltab-recursos').click();1");
    await b.espera("document.querySelectorAll('#lista-recursos .rec-item').length===14", 'la lista de figuras');
    await b.clic('#lista-recursos .rec-item');
    await b.espera("!document.getElementById('recursos-previa').hidden", 'la vista previa');
    const m = await b.ev(`(()=>{const l=document.getElementById('lista-recursos').getBoundingClientRect(),f=[...document.querySelectorAll('#lista-recursos .rec-item')].map(x=>x.getBoundingClientRect());
      return {alturas:[...new Set(f.map(r=>Math.round(r.height)))],visibles:f.filter(r=>r.top>=l.top-1&&r.bottom<=l.bottom+1).length,
      mini:Math.round(document.querySelector('.rec-miniatura').getBoundingClientRect().width),lineas:[...document.querySelectorAll('.rec-nombre,.rec-meta')].every(x=>x.getClientRects().length===1&&x.getBoundingClientRect().height<=20)}})()`);
    assert.deepEqual(m.alturas, [40], JSON.stringify(m));
    assert.equal(m.mini, 32);
    assert.ok(m.lineas, 'el nombre y los datos deben ocupar una línea cada uno: ' + JSON.stringify(m));
    assert.ok(m.visibles >= 5, JSON.stringify(m));   // antes: 2 con estos nombres largos (filas de 78 px)
    assert.ok((await b.ev("document.querySelector('#lista-recursos .rec-item').title")).includes('figuras/cap01/'), 'el título completo se conserva');
  }, { ficheros: { ...MINITESIS, ...Object.fromEntries(Array.from({ length: 14 }, (_, i) => [`figuras/cap01/figura_con_un_nombre_bastante_largo_${String(i).padStart(2, '0')}.png`, 'x'])) } }],
  ['Ctrl+B y Ctrl+I ponen negrita y cursiva, y al repetir se quitan', async (b) => {
    await b.fichero(C1);
    const sel = (t) => b.ev(`(()=>{const c=window.__editor.cm,i=c.getValue().indexOf(${JSON.stringify(t)});c.focus();c.setSelection(c.posFromIndex(i),c.posFromIndex(i+${t.length}));return i})()`);
    const sel0 = () => b.ev('window.__editor.cm.getSelection()');
    const original = await b.texto();
    await sel('tomates');
    await b.tecla('b', 2);
    assert.ok((await b.texto()).includes('Los \\textbf{tomates} crecen'), await b.texto());
    assert.equal(await sel0(), 'tomates');                       // la selección queda dentro: repetir lo quita
    await b.tecla('b', 2);
    assert.equal(await b.texto(), original);
    await b.tecla('i', 2);
    assert.ok((await b.texto()).includes('Los \\textit{tomates} crecen'));
    await b.tecla('b', 2);                                       // negrita dentro de cursiva
    assert.ok((await b.texto()).includes('\\textit{\\textbf{tomates}}'));
    await b.tecla('b', 2); await b.tecla('i', 2);
    assert.equal(await b.texto(), original);
    // Con las órdenes también dentro de la selección
    await sel('tomates'); await b.tecla('b', 2);
    await b.ev("(()=>{const c=window.__editor.cm,i=c.getValue().indexOf('\\\\textbf{tomates}');c.setSelection(c.posFromIndex(i),c.posFromIndex(i+16));return 1})()");
    await b.tecla('b', 2);
    assert.equal(await b.texto(), original);
    // Una selección que ya es de la otra orden no se toca
    await sel('Tierra suelta'); await b.tecla('i', 2); await b.tecla('b', 2);
    assert.ok((await b.texto()).includes('\\textit{\\textbf{Tierra suelta}}'));
    await b.ev('window.__editor.cm.undo();window.__editor.cm.undo();1');
    // Sin selección: se abre la orden con el cursor dentro, y al repetir se quita si sigue vacía
    await b.ev("(()=>{const c=window.__editor.cm;c.focus();c.setCursor(2,4);return 1})()");
    await b.tecla('b', 2);
    assert.equal(await b.ev('window.__editor.cm.getLine(2)'), 'Los \\textbf{}tomates crecen al sol.');
    await b.tecla('b', 2);
    assert.equal(await b.texto(), original);
    assert.deepEqual(await b.ev('(()=>{const p=window.__editor.cm.getCursor();return [p.line,p.ch]})()'), [2, 4]);
    await b.tecla('i', 2);
    await b.escribir('x');
    assert.equal(await b.ev('window.__editor.cm.getLine(2)'), 'Los \\textit{x}tomates crecen al sol.');
    await b.ev('window.__editor.cm.undo();window.__editor.cm.undo();1');
    assert.equal(await b.texto(), original);
    // Varias selecciones a la vez
    await b.ev("(()=>{const c=window.__editor.cm,t=c.getValue(),a=t.indexOf('tomates'),d=t.indexOf('Tierra');c.setSelections([{anchor:c.posFromIndex(a),head:c.posFromIndex(a+7)},{anchor:c.posFromIndex(d),head:c.posFromIndex(d+6)}]);return 1})()");
    await b.tecla('b', 2);
    assert.ok((await b.texto()).includes('\\textbf{tomates}') && (await b.texto()).includes('\\textbf{Tierra}'));
    await b.tecla('b', 2);
    assert.ok(!(await b.texto()).includes('\\textbf'), await b.texto());
    assert.ok((await b.ev('window.__editor.cm.getSelections()')).join('|') === 'tomates|Tierra');
  }],
  ['los errores frecuentes se explican en español y los desconocidos salen como antes', async (b) => {
    await b.fichero(C1);
    const errores = [...ERRORES.map((x) => x[0]), RARO].map((mensaje, i) => ({ fichero: C1, linea: i + 1, mensaje }));
    await b.ev(`(()=>{const f=window.fetch;window.fetch=(u,o)=>String(u).startsWith('/api/build')?Promise.resolve(new Response(${JSON.stringify(JSON.stringify({ ok: false, segundos: 1, errores, avisos: [], pdf: null }))},{headers:{'Content-Type':'application/json'}})):f(u,o);return 1})()`);
    await b.compilar();
    const filas = await b.ev("[...document.querySelectorAll('#lista-build .entrada')].map(x=>({t:(x.querySelector('strong')||{}).textContent,c:(x.querySelector('code')||{}).textContent,d:x.querySelector('.donde').textContent,o:(x.querySelector('.orig')||{}).textContent,todo:x.textContent}))");
    assert.equal(filas.length, errores.length);
    ERRORES.forEach(([m, titulo, codigo], i) => {
      const f = filas[i];
      assert.ok(f.t && f.t.startsWith(titulo), `${m} -> ${f.t}`);
      assert.equal(f.c || '', codigo);
      assert.equal(f.d, `${C1}:${i + 1}`);
      assert.equal(f.o, 'LaTeX: ' + m.split(' | ')[0].replace('LaTeX Error: ', ''));   // el mensaje original no se pierde
    });
    const raro = filas[ERRORES.length];
    assert.ok(!raro.t && raro.todo === `${C1}:${errores.length}${RARO}`, raro.todo);
    await b.tecla('F8');
    await b.espera("document.getElementById('mensaje').textContent.includes('La orden \\\\badcomand no existe')", 'la explicación con F8');
  }],
  ['F12 y Ctrl+clic abren la tabla, la etiqueta o la cita que hay bajo el cursor', async (b, e) => {
    const en = (donde) => b.espera(`(()=>{const e=window.__editor,p=e.cm.getCursor();return e.state.path+':'+(p.line+1)===${JSON.stringify(donde)}})()`, 'llegar a ' + donde);
    // Pone el cursor en medio del texto dado y pulsa F12 (o hace Ctrl+clic encima)
    const poner = (t) => b.ev(`(()=>{const c=window.__editor.cm,i=c.getValue().indexOf(${JSON.stringify(t)});c.focus();c.setCursor(c.posFromIndex(i+${Math.floor(t.length / 2)}));return i})()`);
    const f12 = async (t) => { assert.ok(await poner(t) >= 0, t); await b.tecla('F12'); };
    const ctrlClic = async (t, dx = 0) => {
      await poner(t);
      const r = await b.ev("(()=>{const c=window.__editor.cm;c.scrollIntoView(null,80);const r=c.cursorCoords(true,'window');return [r.left,(r.top+r.bottom)/2]})()");
      for (const type of ['mousePressed', 'mouseReleased']) await b.send('Input.dispatchMouseEvent', { type, x: r[0] + dx, y: r[1], button: 'left', clickCount: 1, modifiers: 2 });
    };
    await b.fichero(C1);
    await f12('tablas/cap01/y'); await en('tablas/cap01/y.tex:1');
    await b.fichero(C1); await f12('ch:riego'); await en(C2 + ':1');
    await b.fichero(C1); await f12('garcia2020'); await en('bib/tesis.bib:1');
    await b.fichero(C1); await f12('lopez2021'); await en('bib/tesis.bib:7');      // la segunda de una lista partida en dos líneas
    await b.fichero(C1); await f12('tab:y'); await en('tablas/cap01/y.tex:3');
    await b.fichero(C1); await f12('cref{ch'); await en(C2 + ':1');                // con el cursor en la propia orden
    await b.fichero(C1); await ctrlClic('lopez2021'); await en('bib/tesis.bib:7');
    // Una etiqueta recién escrita, aún sin guardar, en el mismo fichero
    await b.fichero(C1); await b.alFinal(); await b.escribir('\n\\label{sec:nueva');
    await f12('sec:nueva}, '); await en(C1 + ':13');
    // Lo que no existe se dice; fuera de una orden también, y no se mueve nada
    await f12('fig:nada'); await b.espera("document.getElementById('mensaje').textContent.includes('fig:nada')", 'el aviso');
    assert.equal(await b.ev('window.__editor.state.path'), C1);
    await f12('ver el agua'); await b.espera("/Pon el cursor/.test(document.getElementById('mensaje').textContent)", 'no confundir el texto de \\hyperref con una etiqueta');
    await f12('fig:nada'); await b.espera("document.getElementById('mensaje').textContent.includes('fig:nada')", 'el aviso otra vez');
    await f12('tomates'); await b.espera("/Pon el cursor/.test(document.getElementById('mensaje').textContent)", 'la ayuda');
    assert.equal(await b.ev('window.__editor.cm.getCursor().line'), 2);
    // Ctrl+clic sobre texto normal, o a la derecha de la línea, sigue añadiendo un cursor
    await ctrlClic('tomates', 40);
    assert.equal(await b.ev('window.__editor.cm.listSelections().length'), 2);
    await b.ev("window.__editor.cm.setCursor(0,0);1");
    await ctrlClic('Fin \\cref{ch:riego}', 400);
    await dormir(300);
    assert.equal(await b.ev('window.__editor.state.path'), C1);
  }, { ficheros: { ...MINITESIS,
    [C1]: '\\chapter{El huerto}\\label{ch:huerto}\n\nLos tomates crecen al sol, \\cref{ch:riego, tab:y}.\n\\parencite[véase][p.~3]{garcia2020,\n  lopez2021}\n\\input{tablas/cap01/y}\n'
      + 'Texto \\cref{sec:nueva}, \\ref{fig:nada}.\n\nFin \\cref{ch:riego}\n\nMás \\hyperref[ch:riego]{ver el agua}.\n',
    'tablas/cap01/y.tex': '\\begin{table}\n  \\caption{PLACEHOLDER}\n  \\label{tab:y}\n\\end{table}\n',
    'bib/tesis.bib': MINITESIS['bib/tesis.bib'] + '\n@book{lopez2021,\n  title = {Riego},\n}\n' } }],
  ['con varios errores se ven todos en una compilación y el PDF bueno no cambia', async (b, e) => {
    const roto = (n) => MINITESIS[C2] + '\n' + Array.from({ length: n }, (_, i) => `Uno \\mal${'abcdefghijklm'[i]} aquí.\n`).join('\n');
    await b.fichero(C1);
    assert.ok((await b.compilar()).ok);
    const bueno = fs.readFileSync(e.ruta('build/ultimo_ok.pdf'));
    e.escribir(C1, MINITESIS[C1].replace('Suelo', 'Suelo \\malo'));
    e.escribir(C2, roto(1));
    await b.abrir(); await b.fichero(C1);
    let r = await b.compilar();
    assert.deepEqual(r.errores.map((x) => x.fichero), [C1, C2]);
    assert.equal(await b.txt('estado-build').then((t) => t.slice(0, 9)), '2 errores');
    assert.ok(bueno.equals(fs.readFileSync(e.ruta('build/ultimo_ok.pdf'))) && bueno.equals(fs.readFileSync(e.ruta('build/main.pdf'))), 'ha cambiado el PDF bueno');
    await b.tecla('F8'); await b.tecla('F8');
    await b.espera(`window.__editor.state.path==='${C2}'`, 'F8 hasta el segundo error');
    e.escribir(C1, MINITESIS[C1]);
    e.escribir(C2, roto(13));
    await b.abrir(); await b.fichero(C1);
    r = await b.compilar();
    assert.equal(r.errores.length, 10);
    assert.equal(await b.txt('estado-build').then((t) => t.slice(0, 10)), '13 errores');
    assert.ok((await b.txt('lista-build')).includes('Hay 3 errores más'));
    e.escribir(C2, MINITESIS[C2]);
    await b.abrir(); await b.fichero(C1);
    r = await b.compilar();
    assert.ok(r.ok, JSON.stringify(r.errores));
    assert.ok(!e.leer('build/main.toc').includes('malo'), 'el índice conserva el título roto');
  }, { ficheros: { ...MINITESIS, 'main.tex': MINITESIS['main.tex'].replace('\\begin{document}\n', '\\begin{document}\n\\tableofcontents\n') } }],
  ['un error de verdad se explica, y al pulsarlo se va a su línea', async (b, e) => {
    e.escribir(C2, MINITESIS[C2] + '\nAgua H_2O en el riego.\n');
    await b.fichero(C1);
    const r = await b.compilar();
    assert.equal(r.ok, false);
    assert.equal(await b.ev("document.querySelector('#lista-build .entrada strong').textContent.slice(0,44)"), 'El signo _ solo vale dentro de una fórmula. ');
    await b.clic('#lista-build .entrada');
    await b.espera(`window.__editor.state.path==='${C2}'&&window.__editor.cm.getCursor().line===4`, 'ir al error');
  }],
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
  ['n.º 13: \\includegraphics{ e \\input{ ofrecen los ficheros del proyecto y se completan con Tab', async (b) => {
    await b.fichero(C1);
    await b.alFinal();
    await b.escribir('\n\\includegraphics{ma');
    await b.espera("!!document.querySelector('.CodeMirror-hints')", 'la lista de imágenes');
    assert.deepEqual(await b.ev("[...document.querySelectorAll('.CodeMirror-hint .ac-cmd')].map(x=>x.textContent)"), ['figuras/cap01/mapa']);
    await dormir(100);
    await b.tecla('Tab');
    await b.espera("window.__editor.cm.getValue().includes('\\\\includegraphics{figuras/cap01/mapa}')", 'insertar la ruta');
    await b.tecla('End');
    await b.escribir('\n\\input{ta');
    await b.espera("!!document.querySelector('.CodeMirror-hints')", 'la lista de ficheros .tex');
    assert.deepEqual(await b.ev("[...document.querySelectorAll('.CodeMirror-hint .ac-cmd')].map(x=>x.textContent)"), ['tablas/datos']);
    await dormir(100);
    await b.tecla('Enter');
    await b.espera("window.__editor.cm.getValue().includes('\\\\input{tablas/datos}')", 'insertar el fichero');
  }, { ficheros: { ...MINITESIS, 'figuras/cap01/mapa.png': 'x', 'tablas/datos.tex': 'a\n' } }],
  ['n.º 14: main.tex y el preámbulo salen en «estructura», plegada, se abren, se guardan y no cuentan palabras', async (b, e) => {
    const grupos = () => b.ev("[...document.querySelectorAll('#arbol details')].map(d=>d.dataset.grupo+':'+(d.open?1:0))");
    assert.deepEqual(await grupos(), ['capitulos:1', 'apendices:1', 'bib:1', 'glosario:1', 'estructura:0']);
    assert.equal(await b.ev("document.querySelector('.item-fichero[data-path=\"main.tex\"]').closest('details').open"), false, 'plegada al empezar');
    await b.ev("document.querySelector('#arbol details[data-grupo=estructura] summary').click();1");
    await b.fichero('config/preambulo.tex');
    assert.equal(await b.ev("document.querySelector('.item-fichero[data-path=\"config/preambulo.tex\"] .cuentas').textContent"), '');
    assert.equal(await b.ev("document.querySelector('.item-fichero[data-path=\"config/preambulo.tex\"] .renombrar')"), null);
    await b.alFinal(); await b.escribir('\n\\usepackage{siunitx}');
    await b.guardado();
    assert.match(e.leer('config/preambulo.tex'), /\\usepackage\{siunitx\}/);
    // tras repintar el árbol sigue abierta y los capítulos siguen igual
    await b.fichero(C2);
    assert.deepEqual(await grupos(), ['capitulos:1', 'apendices:1', 'bib:1', 'glosario:1', 'estructura:1']);
    assert.match(await b.ev("document.querySelector('.item-fichero[data-path=\"capitulos/02_riego.tex\"] .cuentas').textContent"), /pal/);
  }, { ficheros: { ...MINITESIS, 'config/preambulo.tex': '\\usepackage{booktabs}\n' } }],
  ['importar PNG: no con un .bib abierto ni de más de 20 MB, y el nombre automático sigue siéndolo al cambiar de archivo', async (b) => {
    const PNG = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==';
    const pegar = (nombre, bytes) => b.ev(`(()=>{const dt=new DataTransfer();dt.items.add(new File([${bytes ? `new ArrayBuffer(${bytes})` : `Uint8Array.from(atob('${PNG}'),c=>c.charCodeAt(0))`}],${JSON.stringify(nombre)},{type:'image/png'}));
      const ed=window.__editor.cm;ed.focus();const ev=new ClipboardEvent('paste',{clipboardData:dt,bubbles:true,cancelable:true});ed.getInputField().dispatchEvent(ev);return 1})()`);
    const hayDialogo = () => b.ev("!document.getElementById('modal-fondo').hidden");
    await b.fichero('bib/tesis.bib');
    await pegar('image.png'); await dormir(400);
    assert.equal(await hayDialogo(), false, 'con un .bib abierto no se importa');
    assert.match(await b.txt('mensaje'), /\.tex/);
    await b.fichero(C1);
    await pegar('grande.png', 21 * 1024 * 1024); await dormir(400);
    assert.equal(await hayDialogo(), false, 'más de 20 MB no abre el diálogo');
    assert.match(await b.txt('mensaje'), /20 MB/);
    await pegar('image.png');
    await b.espera("!document.getElementById('modal-fondo').hidden", 'el diálogo');
    assert.match(await b.ev("document.getElementById('png-nombre').value"), /^imagen_\d{8}_\d{6}$/);
    await b.ev(`(()=>{const dt=new DataTransfer();dt.items.add(new File([Uint8Array.from(atob('${PNG}'),c=>c.charCodeAt(0))],'Mapa Costa.png',{type:'image/png'}));
      const i=document.getElementById('png-archivo');i.files=dt.files;i.dispatchEvent(new Event('change'));return 1})()`);
    assert.equal(await b.ev("document.getElementById('png-nombre').value"), 'mapa_costa', 'el nombre automático se cambia al elegir otro archivo');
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
  ['un .bib reescrito fuera de la app (Zotero) se nota al volver a la ventana y por sondeo, sin tocar lo que haya en el editor', async (b, e) => {
    const claves = () => b.ev('window.__editor.state.completions.cites.slice()');
    assert.deepEqual(await claves(), ['garcia2020']);
    // lo que guarda el propio editor en el .bib no se anuncia como cambio de otro programa
    await b.fichero('bib/tesis.bib'); await b.alFinal(); await b.escribir('\n@misc{propio2024,\n  title = {Mío},\n}\n');
    await b.guardado();
    await b.espera("window.__editor.state.completions.cites.includes('propio2024')", 'las citas tras guardar');
    await b.ev("window.dispatchEvent(new Event('focus'));1"); await dormir(2500);
    assert.ok(!/Bibliografía actualizada/.test(await b.txt('mensaje')), 'el propio guardado no avisa: ' + await b.txt('mensaje'));
    await b.fichero(C1); await b.alFinal(); await b.escribir(' texto sin guardar');
    const nuevo = (k) => `\n@book{${k},\n  author = {Pérez, Luis},\n  title = {Riego},\n  year = {2021},\n}\n`;
    e.escribir('bib/tesis.bib', e.leer('bib/tesis.bib') + nuevo('perez2021'));
    await b.ev("window.dispatchEvent(new Event('focus'));1");
    await b.espera("document.getElementById('mensaje').textContent==='Bibliografía actualizada: 1 referencia nueva'", 'el aviso tras volver a la ventana');
    assert.ok(await b.ev("window.__editor.state.completions.cites.includes('perez2021')"));
    assert.match(await b.texto(), /texto sin guardar/, 'el texto del editor no se toca');
    // sin ninguna acción del usuario: el sondeo de 10 s (antes se deja que el autoguardado termine: también relee las citas)
    await b.guardado();
    e.escribir('bib/tesis.bib', e.leer('bib/tesis.bib') + nuevo('ruiz2022') + nuevo('soto2023'));
    await b.espera("document.getElementById('mensaje').textContent==='Bibliografía actualizada: 2 referencias nuevas'", 'el aviso por sondeo', 20000);
    assert.ok(await b.ev("window.__editor.state.completions.cites.includes('soto2023')"));
    // un cambio sin claves nuevas
    e.escribir('bib/tesis.bib', e.leer('bib/tesis.bib').replace('Riego', 'Riego y goteo'));
    await b.ev("window.dispatchEvent(new Event('focus'));1");
    await b.espera("document.getElementById('mensaje').textContent==='Bibliografía actualizada'", 'el aviso sin referencias nuevas');
    // con el propio .bib abierto y con texto sin guardar, lo de Zotero queda como conflicto del autoguardado y no se pisa
    await b.fichero('bib/tesis.bib'); await b.alFinal(); await b.escribir('% mío');
    e.escribir('bib/tesis.bib', e.leer('bib/tesis.bib') + nuevo('vega2024'));
    await b.espera("window.__editor.state.fallo==='conflicto'", 'el autoguardado detecta el conflicto', 12000);   // no sobrescribe
    assert.ok(e.leer('bib/tesis.bib').includes('vega2024') && !e.leer('bib/tesis.bib').includes('% mío'), 'el disco conserva lo de Zotero');
    assert.match(await b.texto(), /% mío/);
    assert.ok(!(await b.texto()).includes('vega2024'), 'el texto del editor sigue siendo el suyo');
  }],
  ['Diagnóstico del entorno: se abre desde la paleta, la ayuda de atajos y la pantalla de proyectos; lista, copia el informe y se lee en los dos temas', async (b) => {
    await b.ev("Object.defineProperty(navigator,'clipboard',{value:{writeText:async(t)=>{window.__copiado=t}},configurable:true});1");
    await paleta(b, 'diagnostico');
    await titulo(b, 'Diagnóstico del entorno');
    await b.espera("document.querySelectorAll('.diag-fila').length>=5", 'las comprobaciones');
    const ids = await b.ev("[...document.querySelectorAll('.diag-nombre strong')].map(x=>x.textContent)");
    assert.ok(ids.includes('Python') && ids.includes('LuaLaTeX') && ids.includes('Git'), ids.join());
    assert.ok(await b.ev("[...document.querySelectorAll('.diag-estado')].every(x=>['Correcto','Aviso','Error'].includes(x.textContent))"), 'cada fila dice su estado con texto, no solo con color');
    assert.ok(await b.ev("!!document.querySelector('.diag-fila.ok, .diag-fila.aviso, .diag-fila.error')"));
    assert.ok(await b.ev("[...document.querySelectorAll('#modal-botones button')].some(x=>x.textContent==='Copiar informe')"));
    // con un proyecto abierto también se mira la carpeta de compilación
    assert.ok(ids.includes('Escritura en la carpeta de compilación'), ids.join());
    await b.boton('Copiar informe');
    await b.espera("window.__copiado&&window.__copiado.startsWith('Diagnóstico del entorno')", 'copiar el informe');
    assert.match(await b.ev('window.__copiado'), /\[(CORRECTO|AVISO|ERROR)\] Python: Python 3\./);
    assert.ok(!(await b.ev("document.getElementById('modal-fondo').hidden")), 'copiar no cierra el diálogo');
    // contraste en los dos temas, con una fila de cada estado
    const luz = (c) => { const [r, g, bl] = c.match(/[\d.]+/g).slice(0, 3).map((x) => { x /= 255; return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r + 0.7152 * g + 0.0722 * bl; };
    const ratio = (a, c) => { const [x, y] = [luz(a), luz(c)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
    await b.ev(`(()=>{const l=document.querySelector('.diag');for(const e of ['ok','aviso','error'])l.insertAdjacentHTML('beforeend','<div class="diag-fila '+e+' prueba"><span class="diag-ic"></span><div class="diag-txt"><div class="diag-nombre"><strong>x</strong><span class="diag-estado">E</span></div><div class="diag-detalle">d</div><div class="diag-arreglo">a <code>c</code></div></div></div>');return 1})()`);
    for (const tema of ['claro', 'oscuro']) {
      await b.ev(`document.documentElement.setAttribute('data-tema','${tema}');1`);
      const m = JSON.parse(await b.ev(`JSON.stringify([...document.querySelectorAll('.diag-fila.prueba')].flatMap(f=>{const fondo=getComputedStyle(f).backgroundColor;return ['.diag-detalle','.diag-estado','.diag-arreglo','.diag-arreglo code'].map(q=>{const n=f.querySelector(q),c=getComputedStyle(n);return [f.className+' '+q,c.color,q.includes('code')?c.backgroundColor:fondo]})}))`));
      for (const [que, fg, bg] of m) assert.ok(ratio(fg, bg) >= 4.5, `${tema}: ${que} ${fg} sobre ${bg} = ${ratio(fg, bg).toFixed(2)}`);
    }
    await b.boton('Cerrar');
    // desde la ayuda de atajos
    await b.tecla('F1'); await titulo(b, 'Atajos de teclado');
    await b.boton('Diagnóstico del entorno');
    await titulo(b, 'Diagnóstico del entorno');
    await b.boton('Cerrar');
    // y desde la pantalla de proyectos, que no necesita un proyecto abierto
    await b.ev("document.getElementById('btn-proyectos').click();1");
    await b.espera("!document.getElementById('inicio').hidden", 'la pantalla de proyectos');
    await b.clic('#btn-diagnostico-ini');
    await titulo(b, 'Diagnóstico del entorno');
    await b.espera("document.querySelectorAll('.diag-fila').length>=5", 'las comprobaciones');
  }],
  ['Ajustes: se abre desde la paleta, F1, la cabecera y la pantalla de proyectos; guarda, valida en el servidor, persiste tras reiniciar y se restablece', async (b, e) => {
    const cfg = () => JSON.parse(fs.readFileSync(path.join(e.tools, 'editor', 'config.json'), 'utf8'));
    const poner = (id, v) => b.ev(`(()=>{const c=document.getElementById(${JSON.stringify(id)});if(c.type==='checkbox')c.checked=${JSON.stringify(v)};else c.value=${JSON.stringify(v)};return 1})()`);
    await b.fichero(C1);
    await paleta(b, 'ajustes'); await titulo(b, 'Ajustes'); await b.boton('Cancelar');
    await b.tecla('F1'); await titulo(b, 'Atajos de teclado'); await b.boton('Ajustes'); await titulo(b, 'Ajustes');
    assert.equal(await b.ev("document.getElementById('aj-letra').value"), '14', 'sin ajustes guardados, los de siempre');
    await b.boton('Cancelar');
    await b.clic('#btn-ajustes'); await titulo(b, 'Ajustes');
    await poner('aj-tema', 'oscuro'); await poner('aj-letra', '16'); await poner('aj-ajuste_linea', false);
    await poner('aj-tabulador', '2'); await poner('aj-autoguardado', false);
    await b.boton('Guardar');
    await b.espera("document.getElementById('modal-fondo').hidden", 'cerrar al guardar');
    const vista = () => b.ev(`JSON.stringify({tema:document.documentElement.getAttribute('data-tema'),letra:document.documentElement.style.getPropertyValue('--letra-editor'),
      ajuste:window.__editor.cm.getOption('lineWrapping'),tab:window.__editor.cm.getOption('tabSize')})`).then(JSON.parse);
    assert.deepEqual(await vista(), { tema: 'oscuro', letra: '16px', ajuste: false, tab: 2 });
    assert.deepEqual(cfg().ajustes, { tema: 'oscuro', letra: 16, ajuste_linea: false, tabulador: 2, autoguardado: false });
    // sin autoguardado: lo escrito espera a Ctrl+S
    await b.alFinal(); await b.escribir(' sin autoguardar');
    await dormir(3500);
    assert.ok(!e.leer(C1).includes('sin autoguardar') && await b.ev('window.__editor.state.dirty'), 'con el autoguardado apagado no se guarda solo');
    await b.tecla('s', 2); await b.guardado();
    assert.ok(e.leer(C1).includes('sin autoguardar'));
    // un valor fuera de rango: el servidor lo rechaza en español y no se guarda nada
    const antes = JSON.stringify(cfg());
    await b.clic('#btn-ajustes'); await titulo(b, 'Ajustes');
    await poner('aj-compilacion_max', '5'); await poner('aj-letra', '18');
    await b.boton('Guardar');
    await b.espera("!document.getElementById('modal-error').hidden", 'el error');
    assert.match(await b.txt('modal-error'), /entre 60 y 3600/);
    assert.equal(JSON.stringify(cfg()), antes, 'un ajuste inválido no guarda ninguno');
    assert.equal(await b.dialogo(), 'Ajustes', 'el diálogo sigue abierto para corregir');
    await b.boton('Cancelar');
    // tras reiniciar el servidor y recargar, siguen
    await e.parar(); await e.arrancar(); await b.abrir(e.url); await b.fichero(C1);
    assert.deepEqual(await vista(), { tema: 'oscuro', letra: '16px', ajuste: false, tab: 2 });
    // desde la pantalla de proyectos
    await b.ev("document.getElementById('btn-proyectos').click();1");
    await b.espera("!document.getElementById('inicio').hidden", 'la pantalla de proyectos');
    await b.clic('#btn-ajustes-ini'); await titulo(b, 'Ajustes');
    // restablecer, con confirmación
    await b.boton('Restablecer valores por defecto'); await titulo(b, 'Restablecer los ajustes');
    await b.boton('Cancelar'); await titulo(b, 'Ajustes');
    assert.equal(cfg().ajustes.letra, 16, 'cancelar no restablece');
    await b.boton('Restablecer valores por defecto'); await titulo(b, 'Restablecer los ajustes');
    await b.boton('Restablecer'); await titulo(b, 'Ajustes');
    await b.espera("document.getElementById('aj-letra').value==='14'", 'el formulario con los valores por defecto');
    assert.equal(cfg().ajustes, undefined, 'config.json sin ajustes');
    assert.ok(cfg().recientes.length, 'lo demás de config.json sigue');
    assert.equal(await b.ev("localStorage.getItem('editor_tema')"), null, 'el tema vuelve a ser el del sistema');
    await b.boton('Cancelar');
  }],
  ['Ajustes: sin nada guardado el editor queda como antes, el tema de localStorage pasa al servidor y MiKTeX solo se cambia tras confirmarlo', async (b, e) => {
    const cfg = () => JSON.parse(fs.readFileSync(path.join(e.tools, 'editor', 'config.json'), 'utf8'));
    await b.fichero(C1);
    assert.deepEqual(JSON.parse(await b.ev("(()=>{const c=window.__editor.cm;return JSON.stringify([c.getOption('lineWrapping'),c.getOption('tabSize'),c.getOption('indentUnit'),c.getOption('spellcheck')])})()")),
      [true, 4, 2, true]);
    assert.equal(cfg().ajustes, undefined, 'abrir no guarda nada');
    // un tema elegido antes de existir Ajustes no se pierde
    await b.ev("localStorage.setItem('editor_tema','oscuro');1"); await b.abrir();
    await b.espera("document.documentElement.getAttribute('data-tema')==='oscuro'", 'el tema de antes');
    await hasta(() => (cfg().ajustes || {}).tema === 'oscuro', 'guardarlo en el servidor');
    await b.ev("localStorage.removeItem('editor_tema');1"); await b.abrir();
    await b.espera("document.documentElement.getAttribute('data-tema')==='oscuro'", 'el tema, ahora desde el servidor');
    assert.equal(await b.ev("localStorage.getItem('editor_tema')"), 'oscuro', 'vuelve la copia para el primer pintado');
    // MiKTeX: en la copia de la app el arreglo es simulado y deja constancia en un fichero
    const hecho = path.join(e.raiz, 'miktex.txt');
    fs.appendFileSync(path.join(e.tools, 'editor', 'diagnostico.py'),
      `\n\ndef arreglar_autoinstalar(raiz=None):\n    open(${JSON.stringify(hecho)}, "a").write("x")\n    return {"ok": True, "mensaje": "Hecho (simulado).", "fila": None}\n`);
    await e.parar(); await e.arrancar(); await b.abrir(e.url);
    await b.clic('#btn-ajustes'); await titulo(b, 'Ajustes');
    await b.clic('#aj-miktex'); await titulo(b, 'Cambiar la configuración de MiKTeX');
    assert.match(await b.txt('modal-cuerpo'), /initexmf --set-config-value \[MPM\]AutoInstall=1/);
    await b.boton('Cancelar'); await titulo(b, 'Ajustes');
    await dormir(300);
    assert.ok(!fs.existsSync(hecho), 'sin confirmar no se ejecuta nada');
    await b.clic('#aj-miktex'); await titulo(b, 'Cambiar la configuración de MiKTeX');
    await b.boton('Sí, cambiar MiKTeX'); await titulo(b, 'Ajustes');
    await b.espera("document.querySelector('.ajustes [role=status]').textContent==='Hecho (simulado).'", 'el resultado');
    assert.equal(fs.readFileSync(hecho, 'utf8'), 'x', 'una sola vez');
    await b.boton('Cancelar');
  }],
  ['Pendientes: autor en la fila, filtro «N de M» y diálogo Exportar con «Copiar como texto»', async (b, e) => {
    const f = path.join(e.proyecto, 'capitulos', 'zz_autores.tex');
    fs.writeFileSync(f, '% TODO(Ana): uno\n\\todo[author={Luis Pérez}]{dos}\n\\todo{tres}\n');
    try {
      await b.ev("Object.defineProperty(navigator,'clipboard',{value:{writeText:async(t)=>{window.__copiado=t}},configurable:true});1");
      await b.clic('#ltab-todos');
      await b.clic('#btn-todos-refrescar');
      await b.espera("document.getElementById('todos-contador').textContent==='3 pendientes'&&document.querySelectorAll('#lista-todos .nav-etq').length>=2", 'los pendientes con autor');
      const etqs = await b.ev("[...document.querySelectorAll('#lista-todos .nav-etq')].map(x=>x.textContent)");
      assert.ok(etqs.includes('Ana') && etqs.includes('Luis Pérez'), etqs.join());
      const ops = await b.ev("[...document.querySelectorAll('#todos-autor option')].map(x=>x.textContent)");
      assert.deepStrictEqual(ops, ['Todos los autores', 'Ana', 'Luis Pérez', 'Sin autor']);
      await b.ev("(()=>{const s=document.getElementById('todos-autor');s.value='Ana';s.dispatchEvent(new Event('change'));return 1})()");
      await b.espera("document.getElementById('todos-contador').textContent==='1 de 3 pendientes'", 'el filtro por autor');
      assert.strictEqual(await b.ev("document.getElementById('ltab-todos-n').textContent"), '3', 'la insignia cuenta todos');
      await b.clic('#btn-todos-exportar');
      await titulo(b, 'Exportar pendientes');
      assert.match(await b.ev("document.getElementById('modal-cuerpo').textContent"), /zz_autores\.tex[\s\S]*\[Ana\]: uno/);
      assert.ok(!(await b.ev("document.getElementById('modal-cuerpo').textContent")).includes('tres'), 'la vista previa respeta el filtro');
      await b.boton('Copiar como texto');
      await b.espera("window.__copiado&&window.__copiado.startsWith('Pendientes')", 'copiar la lista');
      assert.match(await b.ev('window.__copiado'), /l\.1 \[Ana\]: uno/);
      await b.boton('Cerrar');
      await b.ev("(()=>{const s=document.getElementById('todos-autor');s.value='';s.dispatchEvent(new Event('change'));return 1})()");
    } finally { fs.rmSync(f, { force: true }); }
    await b.clic('#btn-todos-refrescar');
  }],
  ['Ecuaciones: el globo con KaTeX sale con el cursor dentro de las matemáticas (fracción, align con \\qty), no cuesta nada antes y se oculta al salir y con Esc', async (b, e) => {
    await b.fichero(C1);
    const mover = (l, c) => b.ev(`(()=>{const x=window.__editor.cm;x.focus();x.setCursor(${l},${c});return 1})()`);
    const globo = "document.querySelector('.eq-globo')&&!document.querySelector('.eq-globo').hidden";
    await b.ev("(()=>{window.__editor.cm.setValue('Texto $\\\\frac{a}{b}$ fin.\\n\\n\\\\begin{align}\\n  x &= \\\\qty{3}{\\\\meter} \\\\label{e:x}\\n\\\\end{align}\\n\\nFuera de toda fórmula.\\n');return 1})()");
    await mover(6, 3);
    await dormir(400);
    assert.ok(await b.ev("typeof window.katex==='undefined'&&!document.querySelector('link[href*=katex]')&&!document.querySelector('.eq-globo')"), 'KaTeX no se carga mientras no haga falta');
    await mover(0, 10);
    await b.espera(globo + "&&!!document.querySelector('.eq-globo .katex .mfrac')", 'la fracción dibujada');
    assert.ok(await b.ev("!!document.querySelector('link[href*=\"vendor/katex/katex.min.css\"]')"), 'se cargó el CSS al hacer falta');
    await mover(3, 8);
    await b.espera(globo + "&&!document.querySelector('.eq-globo.error')&&document.querySelector('.eq-globo .katex-display')&&document.querySelector('.eq-globo').textContent.includes('3')", 'align con \\qty{3}{\\meter}');
    assert.ok(!(await b.ev("document.querySelector('.eq-globo').textContent")).includes('e:x'), 'el \\label no se dibuja');
    await mover(6, 3);
    await b.espera("document.querySelector('.eq-globo').hidden", 'ocultar al salir de las matemáticas');
    await mover(0, 10);
    await b.espera(globo, 'volver a mostrar');
    await b.tecla('Escape');
    await b.espera("document.querySelector('.eq-globo').hidden", 'ocultar con Esc');
    await mover(0, 11);
    await dormir(400);
    assert.ok(await b.ev("document.querySelector('.eq-globo').hidden"), 'tras Esc no vuelve dentro de las mismas matemáticas');
    // al cambiar de fichero se oculta
    await mover(3, 8);
    await mover(3, 9);
    await b.espera(globo, 'otra vez dentro de align');
    await b.fichero(C2);
    await b.espera("document.querySelector('.eq-globo').hidden", 'ocultar al cambiar de fichero');
  }],
  ['Ecuaciones: una orden que KaTeX no conoce avisa sin romper, las macros del proyecto valen y el interruptor de la paleta lo apaga', async (b, e) => {
    await b.fichero(C1);
    const mover = (l, c) => b.ev(`(()=>{const x=window.__editor.cm;x.focus();x.setCursor(${l},${c});return 1})()`);
    const globo = "document.querySelector('.eq-globo')&&!document.querySelector('.eq-globo').hidden";
    await b.ev("(()=>{window.__editor.cm.setValue('\\\\newcommand{\\\\mio}[1]{\\\\mathbf{#1}+1}\\n$\\\\comandoinexistente{x}$\\n$\\\\mio{z}$\\n');return 1})()");
    await mover(1, 5);
    await b.espera(globo + "&&!!document.querySelector('.eq-globo.error')", 'el aviso');
    const txt = await b.ev("document.querySelector('.eq-globo').textContent");
    assert.ok(txt.includes('KaTeX no puede dibujar esta ecuación:') && txt.includes('comandoinexistente') && txt.includes('compilación real'), txt);
    await mover(2, 3);
    await b.espera(globo + "&&!document.querySelector('.eq-globo.error')&&!!document.querySelector('.eq-globo .katex .mathbf')", 'la macro \\mio del proyecto');
    await b.ev("(()=>{window.__editor.cm.setValue('$'+'x+'.repeat(2500)+'y$\\n');return 1})()");
    await mover(0, 10);
    await b.espera(globo + "&&document.querySelector('.eq-globo').textContent.includes('Ecuación demasiado larga para la vista previa')", 'el límite de tamaño');
    await paleta(b, 'Vista previa de ecuaciones');
    await b.espera("document.querySelector('.eq-globo').hidden&&localStorage.getItem('editor_eq_previa')==='0'", 'apagada y guardada');
    const ajEq = () => (JSON.parse(fs.readFileSync(path.join(e.tools, 'editor', 'config.json'), 'utf8')).ajustes || {}).eq_previa;
    await hasta(() => ajEq() === false, 'apagada también en Ajustes (config.json)');
    await mover(2, 2);
    await dormir(500);
    assert.ok(await b.ev("document.querySelector('.eq-globo').hidden"), 'apagada: no aparece');
    await paleta(b, 'Vista previa de ecuaciones');
    await b.espera("localStorage.getItem('editor_eq_previa')==='1'", 'encendida otra vez');
    await hasta(() => ajEq() === undefined, 'encendida: vuelve al valor por defecto y no se guarda');
  }],
  ['Antes de entregar: se lanza desde la paleta, enseña bloqueantes, revisar e información y cada elemento abre su línea', async (b, e) => {
    await b.fichero(C2);
    const lista = "document.getElementById('lista-build')";
    await paleta(b, 'entregar');
    await b.espera(`${lista}.textContent.includes('Bloqueantes (')`, 'el informe');
    // con el texto limpio no hay bloqueantes, pero los tres grupos salen con su encabezado
    const hs = () => b.ev(`[...${lista}.querySelectorAll('h4')].map(x=>x.textContent)`);
    const base = await hs();
    assert.ok(base.some((t) => t.startsWith('Bloqueantes (')) && base.some((t) => t.startsWith('Para revisar (')) && base.some((t) => t.startsWith('Información (')), base.join());
    assert.ok(await b.ev(`/^Antes de entregar · informe de las \\d\\d:\\d\\d$/.test(${lista}.querySelector('h3').textContent)`), 'el título del informe lleva la hora');
    assert.match(await b.ev("document.getElementById('estado-build')?.textContent||document.body.textContent"), /Antes de entregar: sin bloqueantes/);
    // ahora con problemas de cada tipo
    e.escribir(C1, '\\chapter{El huerto}\\label{ch:huerto}\n\n\\todo{citar}\\cite{fantasma} cero\u200bancho \\ref{sec:nada}\n\\label{sin:uso}\n');
    await b.fichero(C1);
    await b.ev("(()=>{window.__editor.cm.setValue(window.__editor.cm.getValue());return 1})()");   // el editor ya lo tiene de disco
    await paleta(b, 'entregar');
    await b.espera(`${lista}.textContent.includes('Bloqueantes (2)')`, 'dos bloqueantes: la cita y la referencia');
    const txt = await b.ev(`${lista}.textContent`);
    assert.ok(txt.includes("cita 'fantasma'") && txt.includes("referencia 'sec:nada'"), txt);
    assert.ok(txt.includes('Para revisar (2)') && txt.includes('Pendiente: citar') && txt.includes('espacio de ancho cero (U+200B)'), txt);
    assert.ok(txt.includes("label 'sin:uso' definido pero nunca referenciado") && txt.includes('compila antes de entregar'), txt);
    // un elemento con fichero y línea es un botón y abre el sitio
    await b.ev(`(()=>{const x=[...${lista}.querySelectorAll('.entrada.clic')].find(n=>n.textContent.includes('sin:uso'));x.focus();x.click();return 1})()`);
    await b.espera(`window.__editor.state.path===${JSON.stringify(C1)}&&window.__editor.cm.getCursor().line===3`, 'abrir la línea del label sin usar');
    assert.ok(await b.ev(`[...${lista}.querySelectorAll('.entrada.clic')].every(n=>n.getAttribute('role')==='button'&&n.tabIndex===0)`), 'accesibles con teclado');
    // el informe caduca al guardar un cambio; «Comprobar referencias» no se ve afectado
    await paleta(b, 'Comprobar referencias');
    await b.espera(`${lista}.textContent.includes('Comprobar referencias:')`, 'las referencias');
    await b.ev("window.__editor.state.lastEntrega.marca=1;1");   // para distinguir el informe nuevo del anterior
    await paleta(b, 'entregar');
    await b.espera("window.__editor.state.lastEntrega&&!window.__editor.state.lastEntrega.marca", 'el informe otra vez');
    await b.alFinal(); await b.escribir(' más');
    await b.tecla('s', 2);
    await b.espera(`!${lista}.querySelector('h3')`, 'el informe caduca');
    assert.ok((await b.ev(`${lista}.textContent`)).includes('Comprobar referencias'), 'las referencias siguen');
    await paleta(b, 'entregar');
    await b.espera(`!!${lista}.querySelector('h3')`, 'el informe nuevo');
  }],
  ['Diagnóstico de referencias: subraya citas, \\ref, labels duplicados y siglas que fallan, se corrige al escribir y se apaga en Ajustes', async (b) => {
    const poner = (id, v) => b.ev(`(()=>{const c=document.getElementById(${JSON.stringify(id)});c.checked=${JSON.stringify(v)};return 1})()`);
    const marcas = (cls) => b.ev(`[...document.querySelectorAll('.CodeMirror .${cls}')].map(n=>n.textContent+'|'+n.title)`);
    const cambiar = (de, a) => b.ev(`(()=>{const c=window.__editor.cm,i=c.getValue().indexOf(${JSON.stringify(de)});c.replaceRange(${JSON.stringify(a)},c.posFromIndex(i),c.posFromIndex(i+${de.length}));return i})()`);
    await b.fichero(C1);
    await b.espera('!!window.__editor.state.completions.labels_donde', 'las listas del servidor');
    assert.equal((await marcas('diag-ref')).length, 0, 'un fichero correcto no lleva marcas');
    await b.alFinal();
    await b.ev(`(()=>{const c=window.__editor.cm;c.replaceRange(${JSON.stringify('\n\\cite{noexiste} \\cite{garcia2020} \\ref{nada} \\ref{ch:riego} \\label{ch:riego} \\label{dup:a} \\ref{dup:a}\n\\label{dup:a} \\gls{ph} \\gls{xx} % \\ref{comentada}\n')},{line:c.lastLine(),ch:1e6});return 1})()`);
    await b.espera("document.querySelectorAll('.CodeMirror .diag-ref-rojo').length===3&&document.querySelectorAll('.CodeMirror .diag-ref-ambar').length===3", 'marcar tras la espera');
    const rojo = (await marcas('diag-ref-rojo')).join('\n'), ambar = (await marcas('diag-ref-ambar')).join('\n');
    assert.ok(rojo.includes('noexiste|La cita «noexiste» no está en el .bib'), rojo);
    assert.ok(rojo.includes('nada|No hay ningún \\label{nada}') && rojo.includes('xx|La sigla «xx»'), rojo);
    assert.ok(!rojo.includes('garcia2020') && !rojo.includes('comentada') && !rojo.includes('dup:a') && !rojo.includes('|La sigla «ph»'), 'lo correcto y lo comentado no se marca: ' + rojo);
    assert.ok(ambar.includes('ch:riego|Label duplicado «ch:riego»: también en capitulos/02_riego.tex'), ambar);
    assert.ok(ambar.includes('dup:a|Label duplicado «dup:a»: también en la línea'), ambar);
    assert.equal(await b.txt('estado-refs'), '6 referencias con problemas');
    // otra edición: la marca desaparece
    await cambiar('\\ref{nada}', '\\ref{ch:huerto}');
    await b.espera("document.querySelectorAll('.CodeMirror .diag-ref-rojo').length===2", 'quitar la marca arreglada');
    assert.ok(!(await marcas('diag-ref-rojo')).join('\n').includes('nada'));
    // un label que se quita de este fichero deja de existir sin esperar a guardar
    await cambiar('\\label{dup:a} \\ref{dup:a}', '\\ref{dup:a}');
    await b.espera("document.querySelectorAll('.CodeMirror .diag-ref-ambar').length===1&&document.querySelectorAll('.CodeMirror .diag-ref-rojo').length===2", 'el duplicado interno se resuelve');
    // apagar el diagnóstico en Ajustes: sin marcas, y al encenderlo vuelven
    await b.clic('#btn-ajustes'); await titulo(b, 'Ajustes');
    await poner('aj-diagnostico_refs', false); await b.boton('Guardar');
    await b.espera("document.getElementById('modal-fondo').hidden&&!document.querySelector('.CodeMirror .diag-ref')&&document.getElementById('estado-refs').textContent===''", 'apagar el diagnóstico');
    await b.clic('#btn-ajustes'); await titulo(b, 'Ajustes');
    await poner('aj-diagnostico_refs', true); await b.boton('Guardar');
    await b.espera("document.querySelectorAll('.CodeMirror .diag-ref').length===3", 'encenderlo otra vez');
    // en un fichero que no es .tex no hay marcas
    await b.fichero('bib/tesis.bib');
    await b.espera("!document.querySelector('.CodeMirror .diag-ref')&&document.getElementById('estado-refs').textContent===''", 'sin marcas en el .bib');
  }],
  ['Diagnóstico de referencias: al renombrar un fichero con labels no aparecen duplicados falsos, y los .tex largos lo avisan', async (b) => {
    await b.fichero(C2);
    await b.espera('!!window.__editor.state.completions.labels_donde', 'las listas del servidor');
    await b.ev(`document.querySelector('.item-fichero[data-path="${C2}"]').focus();1`); await b.tecla('F2');
    await titulo(b, 'Cambiar el nombre de ' + C2);
    await b.ev("(()=>{const e=document.getElementById('r-nombre');e.value='02_regadio';e.dispatchEvent(new Event('input',{bubbles:true}));return 1})()");
    await b.boton('Cambiar nombre');
    await b.espera("window.__editor.state.path==='capitulos/02_regadio.tex'&&document.getElementById('modal-fondo').hidden", 'el nombre nuevo');
    await dormir(1500);   // pasa la espera del diagnóstico y llega la lista nueva del servidor
    assert.equal(await b.ev("document.querySelectorAll('.CodeMirror .diag-ref').length"), 0, 'sin ámbar falso tras renombrar');
    assert.deepEqual(await b.ev("window.__editor.state.completions.labels_donde['ch:riego']"), ['capitulos/02_regadio.tex']);
    // un fichero de más de 20000 líneas no se analiza, y la barra de estado lo dice
    await b.ev("(()=>{const c=window.__editor.cm;c.replaceRange('\\n'.repeat(20001)+'\\\\ref{nada}',{line:c.lastLine(),ch:1e6});return 1})()");
    await b.espera("document.getElementById('estado-refs').textContent==='Diagnóstico de referencias desactivado: fichero muy largo'&&!document.querySelector('.CodeMirror .diag-ref')", 'el aviso de fichero largo');
  }],
  ['Renombrar una clave con Mayús+F2: vista previa con el comentario, dos ficheros, documento al día, diagnóstico limpio y deshacer; F2 sigue cambiando el nombre del fichero', async (b, e) => {
    const O1 = e.leer(C1), O2 = e.leer(C2);
    await b.fichero(C1);
    await b.espera('!!window.__editor.state.completions.labels_donde', 'las listas del servidor');
    // sin una clave bajo el cursor solo hay un aviso
    await b.ev("(()=>{const c=window.__editor.cm;c.focus();c.setCursor({line:0,ch:0});return 1})()");
    await b.tecla('F2', 8);
    await b.espera("/Pon el cursor en una clave/.test(document.getElementById('mensaje').textContent)", 'el aviso');
    assert.equal(await b.dialogo(), null);
    // el cursor dentro de \ref{ch:riego}
    await b.ev("(()=>{const c=window.__editor.cm;let l=0;for(;l<c.lineCount();l++)if(c.getLine(l).startsWith('Ver \\\\ref{'))break;c.focus();c.setCursor({line:l,ch:c.getLine(l).indexOf('ch:riego')+3});return 1})()");
    await b.tecla('F2', 8);
    await titulo(b, 'Renombrar label «ch:riego»');
    await b.espera("document.querySelectorAll('#modal .rn-fila').length===4", 'las cuatro apariciones');
    assert.equal(await b.ev("document.querySelectorAll('#modal .rn-fila del').length"), 4);
    assert.equal(await b.ev("document.querySelectorAll('#modal .rn-com').length"), 1, 'solo el comentario va marcado');
    assert.match(await b.ev("document.querySelector('#modal .rn-com').parentNode.textContent"), /\(comentario\)/);
    assert.equal(await b.ev("document.getElementById('rn-nuevo').getAttribute('aria-describedby')"), 'rn-aviso');
    assert.equal(await b.ev("document.activeElement.id"), 'rn-nuevo', 'el foco está en el campo');
    assert.equal(await b.ev("document.querySelector('#modal-botones .primario').getAttribute('aria-disabled')"), 'true', 'sin nombre nuevo no se puede');
    // nombres no válidos y que ya existen
    await b.escribir('mal nombre');
    await b.espera("/espacios/.test(document.getElementById('rn-aviso').textContent)", 'el aviso de espacios');
    assert.equal(await b.ev("document.querySelector('#modal-botones .primario').getAttribute('aria-disabled')"), 'true');
    await b.ev("(()=>{const i=document.getElementById('rn-nuevo');i.select();return 1})()");
    await b.escribir('ch:huerto');
    await b.espera("/Ya existe un/.test(document.getElementById('rn-aviso').textContent)", 'el aviso de que ya existe');
    assert.equal(await b.ev("document.querySelector('#modal-botones .primario').getAttribute('aria-disabled')"), 'true');
    await b.ev("(()=>{const i=document.getElementById('rn-nuevo');i.select();return 1})()");
    await b.escribir('ch:agua');
    await b.espera("document.querySelectorAll('#modal .rn-fila ins').length===4&&document.querySelector('#modal-botones .primario').textContent==='Renombrar 4 apariciones en 2 ficheros'&&document.querySelector('#modal-botones .primario').getAttribute('aria-disabled')==='false'", 'la vista previa con el nombre nuevo');
    assert.deepEqual(await b.ev("[...new Set([...document.querySelectorAll('#modal .rn-fila ins')].map((x) => x.textContent))]"), ['ch:agua']);
    await b.tecla('Enter');
    await b.espera("document.getElementById('modal-fondo').hidden", 'cerrar el diálogo');
    const N1 = O1.replaceAll('ch:riego', 'ch:agua'), N2 = O2.replaceAll('ch:riego', 'ch:agua');
    await b.espera("/ahora es «ch:agua»/.test(document.getElementById('buscar-estado').textContent)", 'el resumen');
    assert.equal(e.leer(C1), N1); assert.equal(e.leer(C2), N2);
    assert.ok(!e.leer(C1).includes('ch:riego') && !e.leer(C2).includes('ch:riego'), 'no queda la clave vieja ni en el comentario');
    assert.ok((await b.texto()).includes('\\ref{ch:agua}'), 'el documento a la vista se ha recargado');
    assert.equal(await b.ev('window.__editor.state.dirty'), false);
    assert.equal(await b.visible('#aviso-disco'), false);
    await dormir(1500);   // pasa la espera del diagnóstico y llegan las listas nuevas
    assert.equal(await b.ev("document.querySelectorAll('.CodeMirror .diag-ref').length"), 0, 'sin referencias subrayadas');
    assert.ok((await b.ev("window.__editor.state.completions.labels")).includes('ch:agua'));
    assert.equal(await b.txt('btn-reemplazo-deshacer'), 'Deshacer el renombrado');
    assert.equal(await b.visible('#btn-reemplazo-deshacer'), true);
    // deshacer
    await b.clic('#btn-reemplazo-deshacer');
    await b.espera("/^Renombrado deshecho: 2 ficheros restaurados/.test(document.getElementById('buscar-estado').textContent)", 'deshacer');
    assert.equal(e.leer(C1), O1); assert.equal(e.leer(C2), O2);
    assert.ok((await b.texto()).includes('\\ref{ch:riego}'));
    // F2 con el foco en la lista de ficheros sigue abriendo el cambio de nombre del fichero
    await b.clic('.ltabs button[data-ltab="ficheros"]');
    await b.ev(`document.querySelector('.item-fichero[data-path="${C2}"]').focus();1`); await b.tecla('F2');
    await titulo(b, 'Cambiar el nombre de ' + C2);
    await b.tecla('Escape');
    await b.espera("document.getElementById('modal-fondo').hidden", 'cerrar');
  }, { ficheros: { ...MINITESIS, [C1]: MINITESIS[C1] + 'Ver \\ref{ch:riego} aquí.\n% nota \\ref{ch:riego}\n', [C2]: MINITESIS[C2] + 'Vuelve a \\cref{ch:riego,ch:huerto}.\n' } }],
  ['Renombrar claves: opciones con llaves, fusión de citas con su confirmación, usos no reconocidos y el botón de deshacer según la última operación', async (b, e) => {
    await b.fichero(C1);
    await b.espera('!!window.__editor.state.completions.labels_donde', 'las listas del servidor');
    const en = (txt, sub) => b.ev(`(()=>{const c=window.__editor.cm;let l=0;for(;l<c.lineCount();l++)if(c.getLine(l).includes(${JSON.stringify(txt)}))break;const p={line:l,ch:c.getLine(l).indexOf(${JSON.stringify(sub)})+1};c.focus();c.setCursor(p);return window.__editor.claveRenombrable(p)})()`);
    assert.deepEqual(await en('\\cite[{\\em ver}]', 'garcia2020'), { tipo: 'cita', clave: 'garcia2020' });
    assert.deepEqual(await en('\\newacronym[longplural={x}]', 'ph2'), { tipo: 'sigla', clave: 'ph2' });
    assert.deepEqual(await en('\\newacronym[longplural={x}]', 'longplural'), { tipo: 'sigla', clave: 'ph2' }, 'dentro de las opciones se toma la clave');
    // citar una clave que ya existe pide una confirmación propia, que se quita al cambiar el nombre
    await en('\\cite[{\\em ver}]', 'garcia2020');
    await b.tecla('F2', 8);
    await titulo(b, 'Renombrar cita «garcia2020»');
    await b.espera("document.querySelectorAll('#modal .rn-resid .rn-fila').length>=1", 'los usos no reconocidos');
    assert.match(await b.ev("document.querySelector('#modal .rn-resid').textContent"), /Posibles usos no reconocidos \(revísalos a mano\)[\s\S]*\\mifig/);
    await b.ev("(()=>{document.getElementById('rn-nuevo').select();return 1})()");
    await b.escribir('perez2021');
    await b.espera("document.getElementById('rn-fusion')&&!document.getElementById('rn-fusion').closest('label').hidden", 'la casilla de fusión');
    assert.equal(await b.ev("document.getElementById('rn-sinbib').closest('label').hidden"), true);
    assert.equal(await b.ev("document.querySelector('#modal-botones .primario').getAttribute('aria-disabled')"), 'true', 'sin confirmar no se puede');
    await b.clic('#rn-fusion');
    await b.espera("document.querySelector('#modal-botones .primario').getAttribute('aria-disabled')==='false'", 'confirmada');
    await b.clic('#rn-nuevo'); await b.escribir('x');
    await b.espera("/^Renombrar/.test(document.querySelector('#modal-botones .primario').textContent)&&document.getElementById('rn-fusion').closest('label').hidden", 'otro nombre');
    assert.equal(await b.ev("document.getElementById('rn-fusion').checked"), false, 'la confirmación no pasa al nombre nuevo');
    assert.equal(await b.ev("document.getElementById('rn-sinbib').checked"), false);
    await b.escribir('[');
    await b.espera("/contener \\[/.test(document.getElementById('rn-aviso').textContent)", '[ no vale');
    await b.tecla('Escape');
    await b.espera("document.getElementById('modal-fondo').hidden", 'cerrar');
    // renombrar una label y luego reemplazar: cada botón dice lo que deshace
    await en('\\label{ch:huerto}', 'ch:huerto');
    await b.tecla('F2', 8);
    await titulo(b, 'Renombrar label «ch:huerto»');
    await b.ev("(()=>{document.getElementById('rn-nuevo').select();return 1})()");
    await b.escribir('ch:campo');
    await b.espera("/^Renombrar \\d+ apari\\S+ en/.test(document.querySelector('#modal-botones .primario').textContent)&&document.querySelector('#modal-botones .primario').getAttribute('aria-disabled')==='false'", 'la vista previa');
    await b.tecla('Enter');
    await b.espera("document.getElementById('modal-fondo').hidden&&/ahora es/.test(document.getElementById('buscar-estado').textContent)", 'renombrado');
    assert.equal(await b.txt('btn-reemplazo-deshacer'), 'Deshacer el renombrado');
    await b.clic('#buscar-q'); await b.escribir('Tierra'); await b.tecla('Enter');
    await b.espera("document.querySelectorAll('#lista-buscar .nav-item').length>=1", 'un resultado');
    await b.clic('#btn-reemplazo-abrir'); await b.clic('#buscar-por'); await b.escribir('Suelo');
    await b.espera("!document.getElementById('btn-reemplazar').disabled", 'la vista previa del reemplazo');
    await b.clic('#btn-reemplazar');
    await b.espera("/^\\d+ reemplazos?/.test(document.getElementById('buscar-estado').textContent)", 'reemplazar');
    assert.equal(await b.txt('btn-reemplazo-deshacer'), 'Deshacer el reemplazo');
    await b.clic('#btn-reemplazo-deshacer');
    await b.espera("/^Reemplazo deshecho/.test(document.getElementById('buscar-estado').textContent)", 'deshacer el reemplazo');
  }, { ficheros: { ...MINITESIS, [C1]: MINITESIS[C1] + 'Ver \\cite[{\\em ver}]{garcia2020} y \\mifig{garcia2020}.\n\\newacronym[longplural={x}]{ph2}{pH}{p}\n',
    'bib/tesis.bib': MINITESIS['bib/tesis.bib'] + '\n@book{perez2021,\n  author = {Pérez, Luis},\n  title = {Otro},\n  year = {2021},\n}\n' } }],
  ['Esquema de todo el proyecto: los \\input en su sitio, un separador por fichero, avisos y abrir el fichero con clic o Enter', async (b, e) => {
    await b.fichero('main.tex');
    await b.clic('.ltabs button[data-ltab="esquema"]');
    const filas = () => b.ev("[...document.querySelectorAll('#lista-esquema > *')].map((n) => n.classList.contains('esq-fichero') ? '# ' + n.textContent : n.lastElementChild.textContent + (n.querySelector('.nav-etq') ? ' [' + n.querySelector('.nav-etq').textContent + ']' : ''))");
    // por defecto, el del fichero abierto, como siempre
    assert.equal(await b.ev("document.getElementById('esq-modo-fichero').getAttribute('aria-pressed')"), 'true');
    await b.espera("document.querySelectorAll('#lista-esquema .nav-item').length===2", 'el esquema del fichero');
    assert.deepEqual(await filas(), ['Inicio', 'Cierre']);
    await b.clic('#esq-modo-proyecto');
    await b.espera("document.querySelectorAll('#lista-esquema .esq-fichero').length===3", 'el esquema del proyecto');
    assert.equal(await b.ev("document.getElementById('esq-modo-proyecto').getAttribute('aria-pressed')"), 'true');
    assert.equal(await b.ev("document.getElementById('esq-modo-fichero').getAttribute('aria-pressed')"), 'false');
    assert.deepEqual(await filas(), ['# main.tex', 'Inicio', '# partes/uno.tex', 'Uno', 'Detalle', 'Una figura', '# main.tex', 'Cierre', 'no_existe [falta]']);
    // el nivel es el del título: el capítulo y la sección no llevan la misma sangría
    const sangria = (t) => b.ev(`parseFloat(getComputedStyle([...document.querySelectorAll('#lista-esquema .nav-item')].find((n) => n.lastElementChild.textContent === ${JSON.stringify(t)})).paddingLeft)`);
    assert.ok(await sangria('Detalle') > await sangria('Uno'));
    // clic en una fila de otro fichero: lo abre en esa línea y la sección queda marcada
    await b.clic('#lista-esquema .nav-item[data-fichero="partes/uno.tex"][data-linea="2"]');
    await b.espera("window.__editor.state.path==='partes/uno.tex'&&window.__editor.cm.getCursor().line===1", 'abrir partes/uno.tex en la línea 2');
    await b.espera("document.querySelector('#lista-esquema .nav-item.activa')&&document.querySelector('#lista-esquema .nav-item.activa').lastElementChild.textContent==='Detalle'", 'la sección del cursor');
    // Enter sobre una fila del principal: vuelve a main.tex, en su línea
    await b.ev("document.querySelector('#lista-esquema .nav-item[data-fichero=\"main.tex\"][data-linea=\"5\"]').focus();1");
    await b.tecla('Enter');
    await b.espera("window.__editor.state.path==='main.tex'&&window.__editor.cm.getCursor().line===4", 'abrir main.tex en la línea 5');
    // una fila de «falta» lleva a la línea del \\input
    await b.clic('#lista-esquema .nav-item.es-aviso');
    await b.espera("window.__editor.cm.getCursor().line===5", 'la línea del \\input que falta');
    // el modo se recuerda
    assert.equal(await b.ev("localStorage.getItem('editor_esquema_modo')"), 'proyecto');
    await b.abrir();
    await b.espera("document.getElementById('esq-modo-proyecto').getAttribute('aria-pressed')==='true'", 'el modo recordado');
    await b.clic('#esq-modo-fichero');
    assert.equal(await b.ev("localStorage.getItem('editor_esquema_modo')"), 'fichero');
  }, { ficheros: { 'main.tex': '\\documentclass{book}\n\\begin{document}\n\\chapter{Inicio}\n\\input{partes/uno}\n\\section{Cierre}\n\\input{no_existe}\n\\end{document}\n',
    'partes/uno.tex': '\\chapter{Uno}\n\\section{Detalle}\n\\begin{figure}\\caption{Una figura}\\end{figure}\n' } }],
  ['Esquema de todo el proyecto: se refresca al volver a la pestaña y al guardar, pero no al teclear', async (b, e) => {
    await b.fichero('main.tex');
    await b.clic('.ltabs button[data-ltab="esquema"]');
    await b.clic('#esq-modo-proyecto');
    const titulos = () => b.ev("[...document.querySelectorAll('#lista-esquema .nav-item')].map((n) => n.lastElementChild.textContent)");
    await b.espera("document.querySelectorAll('#lista-esquema .nav-item').length===2", 'el esquema');
    assert.deepEqual(await titulos(), ['Inicio', 'Uno']);
    // un cambio por fuera: se ve al volver a la pestaña
    e.escribir('partes/uno.tex', '\\chapter{Uno}\n\\section{Desde fuera}\n');
    await b.clic('.ltabs button[data-ltab="ficheros"]');
    await b.clic('.ltabs button[data-ltab="esquema"]');
    await b.espera("document.querySelectorAll('#lista-esquema .nav-item').length===3", 'el cambio hecho por fuera');
    assert.deepEqual(await titulos(), ['Inicio', 'Uno', 'Desde fuera']);
    // teclear no pide nada; guardar, sí
    await b.ev("window.__pedidos=0;const f=window.fetch;window.fetch=function(u){if(String(u).includes('esquema_proyecto'))window.__pedidos++;return f.apply(this,arguments)};1");
    await b.alFinal();
    await b.escribir('\n\\section{Tecleada}');
    assert.equal(await b.ev('window.__pedidos'), 0, 'no se pide mientras se teclea');
    await b.guardado();
    await b.espera("document.querySelectorAll('#lista-esquema .nav-item').length===4", 'el esquema tras guardar');
    assert.deepEqual(await titulos(), ['Inicio', 'Uno', 'Desde fuera', 'Tecleada']);
    // sin el documento principal, un aviso en lugar de la lista
    fs.unlinkSync(e.ruta('main.tex'));
    await b.clic('.ltabs button[data-ltab="ficheros"]');
    await b.clic('.ltabs button[data-ltab="esquema"]');
    await b.espera("document.querySelectorAll('#lista-esquema .nav-item').length===0&&/no existe/.test(document.getElementById('esquema-vacio').textContent)", 'el aviso de que falta el principal');
  }, { ficheros: { 'main.tex': '\\documentclass{book}\n\\begin{document}\n\\chapter{Inicio}\n\\input{partes/uno}\n\\end{document}\n', 'partes/uno.tex': '\\chapter{Uno}\n' } }],
  ['Comandos de LaTeX: recomendados arriba, búsqueda por uso e inserción en el cursor o alrededor de la selección', async (b, e) => {
    await b.fichero(C1);
    await b.clic('#btn-comandos');
    await titulo(b, 'Comandos de LaTeX');
    assert.equal(await b.ev("document.querySelector('.guia-lista h4').textContent"), 'Recomendados');
    // por uso y sin acentos; Enter inserta el primero, alrededor de lo seleccionado y en un solo paso de Deshacer
    await b.tecla('Escape');
    await b.ev("(()=>{const c=window.__editor.cm;c.setValue('uno marea|x dos');c.setSelection({line:0,ch:4},{line:0,ch:11});return 1})()");
    await b.clic('#btn-comandos'); await titulo(b, 'Comandos de LaTeX');
    await b.escribir('negrita');
    assert.ok(await b.ev("document.querySelector('.guia-fila code').textContent.startsWith('\\\\textbf{')"), 'negrita encuentra \\textbf');
    await b.tecla('Enter');
    await b.espera("window.__editor.cm.getValue()==='uno \\\\textbf{marea|x} dos'", 'la selección en negrita');
    await b.ev('window.__editor.cm.undo(),1');
    assert.equal(await b.ev('window.__editor.cm.getValue()'), 'uno marea|x dos', 'se deshace de una vez');
    // sin coincidencias, aviso; Esc sale sin insertar
    await b.clic('#btn-comandos'); await titulo(b, 'Comandos de LaTeX');
    await b.escribir('zzz');
    assert.ok(/Ningún comando/.test(await b.ev("document.querySelector('.guia-lista').textContent")));
    await b.tecla('Enter'); await b.tecla('Escape');
    assert.equal(await b.ev('window.__editor.cm.getValue()'), 'uno marea|x dos');
  }],
];
