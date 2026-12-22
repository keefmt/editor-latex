/* Autocompletado de comandos LaTeX para el editor de la tesis.
 *
 * Expone window.TesisAutocomplete = { instalar(cm, getDatos), paradas(cm, desde, hasta, saltarYa),
 *   insertar(cm, plantilla, desde, hasta), bloqueEntorno(nombre) }; los dos últimos los usa la guía de comandos.
 * getDatos() devuelve el objeto de /api/completions:
 *   { cites:[str], citas_info:{clave: 'Autor (año). Título'}, labels:[str],
 *     labels_info:{etiqueta: 'pie o título'}, macros:[{nombre,nargs}], siglas:[{clave,corta,larga}],
 *     ficheros:{graficos:[ruta sin extensión], tex:[ruta sin extensión]} }
 *
 * Clases CSS del popup (además de las de show-hint: .CodeMirror-hints, .CodeMirror-hint,
 * .CodeMirror-hint-active):
 *   li.ac-item            fila (se añade además del className de show-hint)
 *   li.ac-item.ac-cmd-fila  fila de comando / entorno / macro
 *   li.ac-item.ac-arg-fila  fila de argumento (cite, label, sigla)
 *   .ac-cmd               texto del comando o clave
 *   .ac-cursor            marcador ▮ (dónde quedará el cursor)
 *   .ac-desc              descripción corta
 */
(function () {
  'use strict';

  const MARCA = '|';            // marcador de cursor en las plantillas
  const BLOQUE = '\u25AE';      // ▮ mostrado en la lista
  const MAX_ARG = 200;

  /* ---------- catálogo de comandos estándar: [plantilla, descripción] ---------- */
  const SECCIONES = [
    ['part', 'parte'], ['chapter', 'capítulo'], ['section', 'sección'],
    ['subsection', 'subsección'], ['subsubsection', 'subsubsección'], ['paragraph', 'párrafo con título'],
  ];
  const CMDS = [];
  SECCIONES.forEach(([n, d]) => {
    CMDS.push(['\\' + n + '{' + MARCA + '}', d]);
    CMDS.push(['\\' + n + '*{' + MARCA + '}', d + ' sin numerar']);
  });
  CMDS.push(
    ['\\todo{' + MARCA + '}', 'nota pendiente (todonotes)'],
    ['\\todo[inline]{' + MARCA + '}', 'nota pendiente en línea'],
    ['\\cite{' + MARCA + '}', 'citar referencia'],
    ['\\textcite{' + MARCA + '}', 'cita en el texto: Autor (año)'],
    ['\\parencite{' + MARCA + '}', 'cita entre paréntesis'],
    ['\\autocite{' + MARCA + '}', 'cita automática'],
    ['\\citeauthor{' + MARCA + '}', 'solo el autor de la cita'],
    ['\\citeyear{' + MARCA + '}', 'solo el año de la cita'],
    ['\\ref{' + MARCA + '}', 'referencia cruzada (número)'],
    ['\\cref{' + MARCA + '}', 'referencia cruzada con nombre'],
    ['\\Cref{' + MARCA + '}', 'referencia cruzada con nombre (mayúscula)'],
    ['\\eqref{' + MARCA + '}', 'referencia a ecuación (n)'],
    ['\\pageref{' + MARCA + '}', 'número de página de una etiqueta'],
    ['\\label{' + MARCA + '}', 'etiqueta para referencias'],
    ['\\qty{' + MARCA + '}{}', 'cantidad con unidad (siunitx)'],
    ['\\unit{' + MARCA + '}', 'unidad (siunitx)'],
    ['\\num{' + MARCA + '}', 'número formateado (siunitx)'],
    ['\\gls{' + MARCA + '}', 'sigla / término del glosario'],
    ['\\Gls{' + MARCA + '}', 'glosario con mayúscula inicial'],
    ['\\glspl{' + MARCA + '}', 'glosario en plural'],
    ['\\acrshort{' + MARCA + '}', 'sigla corta'],
    ['\\acrlong{' + MARCA + '}', 'sigla en forma larga'],
    ['\\acrfull{' + MARCA + '}', 'sigla con forma larga y corta'],
    ['\\emph{' + MARCA + '}', 'énfasis'],
    ['\\textbf{' + MARCA + '}', 'negrita'],
    ['\\textit{' + MARCA + '}', 'cursiva'],
    ['\\texttt{' + MARCA + '}', 'monoespaciado'],
    ['\\footnote{' + MARCA + '}', 'nota al pie'],
    ['\\includegraphics[width=\\linewidth]{' + MARCA + '}', 'insertar imagen o PDF'],
    ['\\caption{' + MARCA + '}', 'pie de figura o tabla'],
    ['\\centering', 'centrar contenido'],
    ['\\item ' + MARCA, 'elemento de lista'],
    ['\\toprule', 'regla superior de tabla (booktabs)'],
    ['\\midrule', 'regla intermedia de tabla'],
    ['\\bottomrule', 'regla inferior de tabla'],
    ['\\cmidrule{' + MARCA + '}', 'regla parcial entre columnas'],
    ['\\addlinespace', 'espacio extra entre filas'],
    ['\\input{' + MARCA + '}', 'incluir fichero sin salto de página'],
    ['\\include{' + MARCA + '}', 'incluir fichero con salto de página'],
    ['\\url{' + MARCA + '}', 'dirección web'],
    ['\\href{' + MARCA + '}{}', 'enlace con texto'],
  );

  /* ---------- entornos: 'mid' va entre \begin{n} y \end{n} ---------- */
  const ENTORNOS = {
    figure: ['figura flotante', '[htbp]\n  \\centering\n  \\includegraphics[width=\\linewidth]{' + MARCA + '}\n  \\caption{}\n  \\label{fig:}\n'],
    table: ['tabla flotante', '[htbp]\n  \\centering\n  \\caption{' + MARCA + '}\n  \\label{tab:}\n  \n'],
    equation: ['ecuación numerada', '\n  ' + MARCA + '\n  \\label{eq:}\n'],
    itemize: ['lista con viñetas', '\n  \\item ' + MARCA + '\n'],
    enumerate: ['lista numerada', '\n  \\item ' + MARCA + '\n'],
    align: ['ecuaciones alineadas', '\n  ' + MARCA + '\n'],
  };
  const ENTORNOS_EXTRA = [
    ['equation*', 'ecuación sin numerar'], ['align*', 'alineadas sin numerar'],
    ['description', 'lista de descripciones'], ['tabular', 'tabla (contenido)'],
    ['center', 'bloque centrado'], ['minipage', 'minipágina'], ['abstract', 'resumen'],
    ['quote', 'cita en bloque'], ['verbatim', 'texto literal'],
  ];
  const mid = (n) => (ENTORNOS[n] ? ENTORNOS[n][1] : '\n  ' + MARCA + '\n');
  const bloqueEntorno = (n) => '\\begin{' + n + '}' + mid(n) + '\\end{' + n + '}';

  Object.keys(ENTORNOS).forEach((n) => CMDS.push([bloqueEntorno(n), 'entorno ' + n + ': ' + ENTORNOS[n][0]]));

  /* ---------- contextos de argumento ---------- */
  const OPC = '(?:\\[[^\\]]*\\]){0,2}';
  const CONTEXTOS = [
    { tipo: 'cite', re: new RegExp('\\\\[A-Za-z]*cite[A-Za-z]*\\*?' + OPC + '\\{([^}]*)$'), coma: true },
    { tipo: 'ref', re: new RegExp('\\\\(?:[cC]ref|ref|eqref|pageref|autoref|vref|nameref)\\*?' + OPC + '\\{([^}]*)$'), coma: true },
    { tipo: 'sigla', re: new RegExp('\\\\(?:[Gg][Ll][Ss][A-Za-z]*|[Aa][Cc][Rr][A-Za-z]*|ACR[A-Za-z]*)\\*?' + OPC + '\\{([^}]*)$'), coma: false },
    { tipo: 'entorno', re: /\\begin\{([^}]*)$/, coma: false },
    { tipo: 'grafico', re: new RegExp('\\\\includegraphics\\*?' + OPC + '\\{([^}]*)$'), coma: false },
    { tipo: 'fichero', re: /\\input\{([^}]*)$/, coma: false },
  ];
  const RE_CMD = /\\([A-Za-z@]*\*?)$/;

  const sinBarra = (tpl) => {
    const m = tpl.match(/^\\([A-Za-z]+\*?(?:\{[A-Za-z*]+\})?)/);
    return m ? m[1] : tpl.slice(1);
  };

  /* ---------- utilidades ---------- */
  function filtrar(items, p, claveDe, pajaDe) {
    // prefijo primero, luego "contiene"; sin duplicar
    const llano = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    p = llano(p);
    if (!p) return items.slice();
    const a = [];
    const b = [];
    items.forEach((it) => {
      const k = llano(claveDe(it));
      if (k.startsWith(p)) a.push(it);
      else if ((pajaDe ? llano(pajaDe(it)) : k).includes(p)) b.push(it);
    });
    return a.concat(b);
  }

  function ctxArg(cm) {
    const cur = cm.getCursor();
    const antes = cm.getLine(cur.line).slice(0, cur.ch);
    for (const c of CONTEXTOS) {
      const m = c.re.exec(antes);
      if (!m) continue;
      let dentro = m[1];
      if (c.coma) dentro = dentro.slice(dentro.lastIndexOf(',') + 1);
      const prefijo = dentro.replace(/^\s+/, '');
      return { tipo: c.tipo, prefijo, cur, from: { line: cur.line, ch: cur.ch - prefijo.length } };
    }
    return null;
  }

  function ctxCmd(cm) {
    const cur = cm.getCursor();
    const antes = cm.getLine(cur.line).slice(0, cur.ch);
    const m = RE_CMD.exec(antes);
    if (!m) return null;
    const ini = cur.ch - m[0].length;
    // un "\\" (salto de línea) no es un comando
    if (ini > 0 && antes[ini - 1] === '\\') return null;
    return { prefijo: m[1], from: { line: cur.line, ch: ini }, cur };
  }

  // Inserta la plantilla (con marcador) respetando la sangría de la línea actual
  function insertar(cm, tpl, from, to) {
    const sangria = (cm.getLine(from.line).match(/^\s*/) || [''])[0];
    const idx = tpl.indexOf(MARCA);
    const con = (s) => s.replace(/\n/g, '\n' + sangria);
    const texto = con(idx < 0 ? tpl : tpl.replace(MARCA, ''));
    cm.replaceRange(texto, from, to, 'complete');
    const antes = con(idx < 0 ? tpl : tpl.slice(0, idx));
    const ls = antes.split('\n');
    cm.setCursor({
      line: from.line + ls.length - 1,
      ch: ls.length === 1 ? from.ch + antes.length : ls[ls.length - 1].length,
    });
    if (tpl.startsWith('\\begin{') || tpl.includes('\\end{')) paradas(cm, from, cm.posFromIndex(cm.indexFromPos(from) + texto.length));
  }

  // Tras insertar un entorno, Tab pasa por su pie y su etiqueta (solo lo que va después de «fig:»).
  // Vuelve a ser el Tab de siempre al acabar, al salir de lo insertado o al cambiar de fichero.
  function paradas(cm, desde, hasta, saltarYa) {
    const base = cm.indexFromPos(desde), cur = cm.indexFromPos(cm.getCursor());
    const marcar = (a, b) => cm.markText(cm.posFromIndex(a), cm.posFromIndex(b), { inclusiveLeft: true, inclusiveRight: true, clearWhenEmpty: false });
    const huecos = [];
    for (const m of cm.getRange(desde, hasta).matchAll(/(\\caption\{|\\label\{(?:[^{}:]*:)?)([^{}]*)\}/g)) {
      const a = base + m.index + m[1].length;
      if (saltarYa || a > cur) huecos.push(marcar(a, a + m[2].length));
    }
    if (!huecos.length) return false;
    const zona = marcar(base, cm.indexFromPos(hasta));
    const fin = () => {
      [zona, ...huecos].forEach((x) => x.clear());
      cm.removeKeyMap(teclas); cm.off('cursorActivity', mirar); cm.off('swapDoc', fin);
    };
    const saltar = () => {
      // los huecos que quedan por encima del cursor ya no se visitan
      const atras = (h) => { const r = h.find(); return !saltarYa && r && CodeMirror.cmpPos(r.to, cm.getCursor()) < 0; };
      while (huecos.length && atras(huecos[0])) huecos.shift().clear();
      const r = huecos.length && huecos[0].find();
      if (!r) { fin(); return CodeMirror.Pass; }
      huecos.shift().clear();
      cm.setSelection(r.from, r.to);
      if (!huecos.length) fin();
      return undefined;
    };
    const teclas = { Tab: () => (cm.state.completionActive ? CodeMirror.Pass : saltar()) };
    const mirar = () => {
      const z = zona.find(), c = cm.getCursor();
      if (!z || CodeMirror.cmpPos(c, z.from) < 0 || CodeMirror.cmpPos(c, z.to) > 0) fin();
    };
    cm.addKeyMap(teclas); cm.on('cursorActivity', mirar); cm.on('swapDoc', fin);
    if (saltarYa) saltar();
    return true;
  }

  function renderPlantilla(el, tpl, desc, clase) {
    const primera = tpl.split('\n')[0];
    const multi = tpl.indexOf('\n') >= 0;
    const i = primera.indexOf(MARCA);
    const cmd = document.createElement('span');
    cmd.className = 'ac-cmd';
    if (i < 0) cmd.textContent = primera + (multi ? ' …' : '');
    else {
      cmd.appendChild(document.createTextNode(primera.slice(0, i)));
      const c = document.createElement('span');
      c.className = 'ac-cursor';
      c.textContent = BLOQUE;
      cmd.appendChild(c);
      cmd.appendChild(document.createTextNode(primera.slice(i + 1) + (multi ? ' …' : '')));
    }
    const d = document.createElement('span');
    d.className = 'ac-desc';
    d.textContent = desc || '';
    el.className += ' ac-item ' + clase;
    el.appendChild(cmd);
    el.appendChild(d);
  }

  function renderArg(el, clave, desc) {
    const cmd = document.createElement('span');
    cmd.className = 'ac-cmd';
    cmd.textContent = clave;
    const d = document.createElement('span');
    d.className = 'ac-desc';
    d.textContent = desc || '';
    el.className += ' ac-item ac-arg-fila';
    el.appendChild(cmd);
    el.appendChild(d);
  }

  /* ---------- construcción de listas ---------- */
  function itemsComandos(datos) {
    const base = CMDS.map(([tpl, desc]) => ({ tpl, desc, clase: 'ac-cmd-fila' }));
    const nombres = new Set(base.map((x) => sinBarra(x.tpl)));
    (datos.macros || []).forEach((m) => {
      const n = m.nombre.replace(/^\\/, '');
      if (nombres.has(n)) return;
      const k = m.nargs || 0;
      const tpl = m.nombre + (k > 0 ? '{' + MARCA + '}' + '{}'.repeat(k - 1) : '');
      base.push({ tpl, desc: 'macro propia (' + k + (k === 1 ? ' arg)' : ' args)'), clase: 'ac-cmd-fila' });
    });
    return base;
  }

  function hintComando(cm, datos) {
    const c = ctxCmd(cm);
    if (!c) return null;
    const p = c.prefijo;
    const lista = filtrar(itemsComandos(datos), p, (x) => sinBarra(x.tpl));
    if (!lista.length) return null;
    return {
      from: c.from, to: c.cur,
      list: lista.map((x) => ({
        text: x.tpl,
        render: (el) => renderPlantilla(el, x.tpl, x.desc, x.clase),
        hint: (ed, data) => { insertar(ed, x.tpl, data.from, data.to); reabrirEnArgumento(ed); },
      })),
    };
  }

  function hintArg(cm, datos, c) {
    let filas;
    if (c.tipo === 'entorno') {
      const todos = Object.keys(ENTORNOS).map((n) => [n, ENTORNOS[n][0]]).concat(ENTORNOS_EXTRA);
      filas = filtrar(todos, c.prefijo, (x) => x[0]).map(([n, d]) => ({
        clave: n, desc: d, tpl: n + '}' + mid(n) + '\\end{' + n + '}', entorno: true,
      }));
    } else if (c.tipo === 'grafico' || c.tipo === 'fichero') {   // rutas desde la raíz, sin extensión
      const f = datos.ficheros || {};
      filas = filtrar(c.tipo === 'grafico' ? f.graficos || [] : f.tex || [], c.prefijo, (k) => k)
        .map((k) => ({ clave: k, desc: c.tipo === 'grafico' ? 'imagen o PDF' : 'fichero .tex' }));
    } else if (c.tipo === 'sigla') {
      filas = filtrar(datos.siglas || [], c.prefijo, (s) => s.clave,
        (s) => s.clave + ' ' + s.corta + ' ' + s.larga)
        .map((s) => ({ clave: s.clave, desc: s.corta + (s.larga ? ' — ' + s.larga : '') }));
    } else if (c.tipo === 'cite') {   // se puede buscar por clave, autor, año o título
      const info = datos.citas_info || {};
      filas = filtrar(datos.cites || [], c.prefijo, (k) => k, (k) => k + ' ' + (info[k] || ''))
        .map((k) => ({ clave: k, desc: info[k] || '' }));
    } else {
      const info = datos.labels_info || {};   // se puede buscar por la etiqueta o por su pie o título
      filas = filtrar(datos.labels || [], c.prefijo, (k) => k, (k) => k + ' ' + (info[k] || ''))
        .map((k) => ({ clave: k, desc: info[k] || '' }));
    }
    if (!filas.length) return null;
    return {
      from: c.from, to: c.cur,
      list: filas.slice(0, MAX_ARG).map((f) => ({
        text: f.clave,
        render: (el) => renderArg(el, f.clave, f.desc),
        hint: (ed, data) => {
          if (f.entorno) {
            // si ya hay un '}' justo después del cursor, se consume (la plantilla lo trae)
            const lin = ed.getLine(data.to.line);
            const fin = lin.charAt(data.to.ch) === '}' ? { line: data.to.line, ch: data.to.ch + 1 } : data.to;
            insertar(ed, f.tpl, data.from, fin);
          } else {
            ed.replaceRange(f.clave, data.from, data.to, 'complete');
          }
        },
      })),
    };
  }

  /* ---------- instalación ---------- */
  const CERRAR = /[\s(){}\[\];>,]/;   // ':' y '-' NO cierran (etiquetas fig:xxx)

  function instalar(cm, getDatos) {
    const datos = () => getDatos() || {};

    function hint(ed) {
      const d = datos();
      const a = ctxArg(ed);
      if (a) return hintArg(ed, d, a);
      return hintComando(ed, d);
    }
    // show-hint refiltra de forma diferida (rAF): antes de elegir se fuerza una
    // actualización síncrona para no insertar la entrada de la lista vieja.
    // Si tras recalcular no quedan resultados, se cierra y se ejecuta el comportamiento normal.
    function pickActual(cm, handle, sinResultados, bajar) {
      const c = cm.state.completionActive;
      if (c) {
        if (c.debounce) { (window.cancelAnimationFrame || clearTimeout)(c.debounce); c.debounce = 0; }
        c.update();
        const w = cm.state.completionActive && cm.state.completionActive.widget;
        // \\midrule ya escrita del todo: Enter no tiene nada que completar y baja de línea
        const ya = w && w.data.from && cm.getRange(w.data.from, w.data.to || cm.getCursor());
        if (w && bajar && ya[0] === '\\' && w.data.list[w.selectedHint].text === ya) { cm.closeHint(); return sinResultados(cm); }
        if (w) { w.pick(); return undefined; }
        cm.closeHint();
        return sinResultados(cm);
      }
      handle.pick();
      return undefined;
    }
    const opciones = {
      hint,
      completeSingle: false,
      closeCharacters: CERRAR,
      extraKeys: {
        Tab: (ed, handle) => pickActual(ed, handle, () => CodeMirror.Pass),
        Enter: (ed, handle) => pickActual(ed, handle, (e) => { e.execCommand('newlineAndIndent'); }, true),
      },
    };
    const abrir = () => cm.showHint(opciones);

    // 'change' y no 'inputRead': con inputStyle contenteditable inputRead no siempre salta
    cm.on('change', (ed, change) => {
      if (change.origin !== '+input' && change.origin !== 'paste') return;
      const t = change.text && change.text[change.text.length - 1];
      if (!t) return;
      const ultimo = t.slice(-1);
      if (ultimo === '\\') {
        setTimeout(() => { if (ctxCmd(ed)) abrir(); }, 0);
      } else if (ultimo === '{' || ultimo === ',' || t === '{}') {   // '{}': cierre automático
        setTimeout(() => { if (ctxArg(ed)) abrir(); }, 0);
      }
    });

    // Tras insertar una plantilla cuyo cursor queda dentro de \cite{|}, \ref{|}... abre la lista
    reabrirEnArgumento = (ed) => {
      setTimeout(() => { if (ctxArg(ed)) ed.showHint(opciones); }, 0);
    };
  }

  let reabrirEnArgumento = () => {};

  // Expuesto para pruebas
  (typeof window !== 'undefined' ? window : globalThis).TesisAutocomplete = { instalar, paradas, insertar, bloqueEntorno, _interno: { filtrar, sinBarra, CMDS, ENTORNOS, CONTEXTOS } };
})();
