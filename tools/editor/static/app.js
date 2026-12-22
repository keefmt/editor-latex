/* Editor de tesis: frontend (un solo fichero, sin dependencias salvo CodeMirror 5). */
(function () {
  'use strict';

  /* ===================== 1. Utilidades y token ===================== */
  const $ = (id) => document.getElementById(id);

  function el(tag, props, ...kids) {
    const n = document.createElement(tag);
    if (props) {
      for (const [k, v] of Object.entries(props)) {
        if (v == null || v === false) continue;
        if (k === 'class') n.className = v;
        else if (k === 'text') n.textContent = v;
        else if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
        else if (v === true) n.setAttribute(k, '');
        else n.setAttribute(k, v);
      }
    }
    for (const c of kids.flat()) if (c != null && c !== false) n.append(c);
    return n;
  }

  // Elemento que hace de botón: clic o Enter/Espacio
  function activable(nodo, alActivar) {
    nodo.addEventListener('click', alActivar);
    nodo.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); alActivar(); }
    });
    return nodo;
  }

  // Flechas, Inicio y Fin dentro de un role="tablist"; activar(pestaña) decide qué hacer al llegar
  function flechasTabs(cont, activar) {
    cont.addEventListener('keydown', (e) => {
      if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
      const tabs = [...cont.querySelectorAll('[role=tab]')], i = tabs.indexOf(document.activeElement), n = tabs.length;
      if (i < 0) return;
      const j = e.key === 'ArrowRight' ? (i + 1) % n : e.key === 'ArrowLeft' ? (i - 1 + n) % n
        : e.key === 'Home' ? 0 : e.key === 'End' ? n - 1 : -1;
      if (j < 0) return;
      e.preventDefault();
      activar(tabs[j]);
    });
  }

  // Token: de ?t= a sessionStorage y fuera de la URL
  let TOKEN = new URLSearchParams(location.search).get('t');
  if (TOKEN) {
    sessionStorage.setItem('editor_token', TOKEN);
    history.replaceState(null, '', location.pathname);
  } else {
    TOKEN = sessionStorage.getItem('editor_token') || '';
  }

  // Proyecto de esta pestaña: el servidor rechaza lo que sea para otro
  let PROYECTO = '';
  const cabeceras = () => ({ 'X-Token': TOKEN, 'X-Proyecto': PROYECTO });

  // Llamada a la API: nunca lanza; devuelve {ok, status, data}
  // ms (opcional): tiempo máximo de espera; externa (opcional): AbortSignal para cancelar desde fuera
  async function api(method, url, body, ms, externa) {
    const corte = ms || externa ? new AbortController() : null;
    const reloj = ms ? setTimeout(() => corte.abort(), ms) : null;
    if (externa) { if (externa.aborted) corte.abort(); else externa.addEventListener('abort', () => corte.abort(), { once: true }); }
    try {
      const r = await fetch(url, {
        method,
        headers: { ...cabeceras(), 'Content-Type': 'application/json' },
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: corte ? corte.signal : undefined,
      });
      let data = null;
      const txt = await r.text();
      try { data = txt ? JSON.parse(txt) : null; } catch (e) { data = { error: txt }; }
      return { ok: r.ok, status: r.status, data: data || {} };
    } catch (e) {
      return { ok: false, status: 0, data: { error: 'Sin conexión con el servidor: ' + e.message } };
    } finally { clearTimeout(reloj); }
  }

  let msgTimer = null;
  let bibPropio = 0;   // cuándo guardó el propio editor un .bib por última vez: ese cambio no es de otro programa
  function mensaje(txt, error) {
    const m = $('mensaje');
    m.textContent = txt || '';
    m.className = 'mensaje' + (error ? ' error' : '');
    m.title = txt || '';
    clearTimeout(msgTimer);
    if (txt) msgTimer = setTimeout(() => { m.textContent = ''; }, 8000);
  }
  const errTxt = (r) => (r.data && r.data.error) || ('Error HTTP ' + r.status);

  // Ajustes (pantalla Ajustes, guardados por el servidor en config.json). Sin nada guardado, estos: los de siempre
  const AJ = { tema: 'sistema', letra: 14, ancho: '90', ajuste_linea: true, tabulador: 4, sangria: 2, corrector: true, eq_previa: true, diagnostico_refs: true,
    autoguardado: true, autoguardado_espera: 2.5, compilacion_max: 300, sumatra: '', historial_cada: 600, historial_copias: 100, bib_cada: 10 };

  /* ===================== 2. Estado global ===================== */
  const state = {
    path: null,        // fichero abierto
    hash: null,        // hash en disco conocido
    dirty: false,
    loading: false,
    savingP: null,
    conflictOpen: false,
    abriendo: false,   // cargando un fichero: editor bloqueado
    noUtf8: false,     // el fichero abierto no es UTF-8: solo lectura
    fallo: null,       // 'error' | 'conflicto' mientras el texto no llega al disco
    raiz: '',          // identifica el proyecto en los borradores
    tesis: true,       // estructura de la tesis: capitulos/, figuras/capNN/...
    nombre: '', principal: '',
    completions: { cites: [], labels: [] },
    lastBuild: null,
    lastWord: null,    // avisos de la última exportación a Word
    lastRefs: null,
    lastEntrega: null, // informe de «Antes de entregar»
  };

  /* ===================== 3. Diálogo modal ===================== */
  // botones: [{texto, valor, cls, alPulsar: async () => (false = no cerrar)}]
  // Esc pulsa el botón que sale sin hacer nada. Si no lo hay (borrador sin guardar), hay que elegir.
  const SALIDAS = ['Cancelar', 'Cerrar', 'Ahora no'];
  let focoPrevio = null;
  document.addEventListener('keydown', (e) => {
    if ($('modal-fondo').hidden) return;
    if (e.key === 'Tab') {
      // el foco no sale del diálogo; la lista se recalcula en cada pulsación
      const modal = $('modal');
      const cands = [...modal.querySelectorAll('input,select,textarea,button,a[href],[tabindex]')]
        .filter((n) => !n.disabled && !(n.tabIndex < 0) && n.offsetParent !== null);
      if (!cands.length) { e.preventDefault(); return; }
      const ini = cands[0], fin = cands[cands.length - 1], act = document.activeElement;
      if (!modal.contains(act)) { e.preventDefault(); (e.shiftKey ? fin : ini).focus(); }
      else if (e.shiftKey && act === ini) { e.preventDefault(); fin.focus(); }
      else if (!e.shiftKey && act === fin) { e.preventDefault(); ini.focus(); }
      return;
    }
    if (e.key === 'Enter') {
      // Enter en un campo de texto pulsa el botón principal
      const t = e.target, ok = $('modal-botones').querySelector('.primario');
      if (e.isComposing || e.repeat || e.defaultPrevented || e.shiftKey || e.ctrlKey || e.altKey || e.metaKey) return;
      if (!(t.tagName === 'INPUT' && t.type === 'text' && $('modal-cuerpo').contains(t)) || !ok || ok.disabled) return;
      e.preventDefault();
      ok.click();
      return;
    }
    if (e.key !== 'Escape' || e.isComposing) return;
    e.preventDefault(); e.stopPropagation();
    const bs = [...$('modal-botones').children];
    if (e.repeat || bs.some((b) => b.disabled)) return;   // tecla mantenida, u operación en marcha
    const salida = bs.find((b) => SALIDAS.includes(b.textContent));
    if (!salida) return;
    salida.click();
  }, true);
  // Si ya hay uno abierto, el nuevo espera a que se cierre: no puede tapar un conflicto ni lo que se esté escribiendo
  const enEspera = [];
  function dialogo(titulo, cuerpo, botones, ancho) {
    if (!$('modal-fondo').hidden) return new Promise((ok) => { enEspera.push(() => ok(dialogo(titulo, cuerpo, botones, ancho))); });
    focoPrevio = document.activeElement;
    return new Promise((resolve) => {
      $('modal-titulo').textContent = titulo;
      const cb = $('modal-cuerpo'); cb.textContent = '';
      cb.append(cuerpo);
      const err = $('modal-error'); err.hidden = true; err.textContent = '';
      const bs = $('modal-botones'); bs.textContent = '';
      // el foco vuelve antes de resolver, para que mande lo que venga después (cm.focus(), otro diálogo)
      const cerrar = (v) => {
        $('modal-fondo').hidden = true;
        if (focoPrevio && focoPrevio.isConnected) focoPrevio.focus();
        resolve(v);
        // después de lo que haga quien abrió este, que puede abrir otro a continuación
        setTimeout(() => { if (enEspera.length && $('modal-fondo').hidden) enEspera.shift()(); }, 0);
      };
      $('modal').classList.toggle('ancho', !!ancho);
      for (const b of botones) {
        const btn = el('button', { class: b.cls || '', text: b.texto });
        btn.addEventListener('click', async () => {
          if (b.alPulsar) {
            btn.disabled = true;
            let r;
            try { r = await b.alPulsar(); } finally {
              btn.disabled = false;
              if (document.activeElement === document.body) btn.focus();   // el botón desactivado perdió el foco
            }
            if (r === false) return;
          }
          cerrar(b.valor);
        });
        bs.append(btn);
      }
      $('modal-fondo').hidden = false;
      const btns = [...bs.children];
      const primero = cb.querySelector('input,select')
        || btns.find((b) => SALIDAS.includes(b.textContent))
        || btns.find((b) => !b.classList.contains('peligro'))
        || btns[0];
      if (primero) primero.focus();
    });
  }
  // Un diálogo sobre el abierto, que queda debajo con todo lo que tenía (campos, error, botones en marcha) y vuelve al cerrarse este.
  // Sirve para preguntar algo en mitad de una operación del diálogo de abajo, que de otro modo esperaría para siempre
  async function dialogoEncima(titulo, cuerpo, botones) {
    const fondo = $('modal-fondo');
    if (fondo.hidden) return dialogo(titulo, cuerpo, botones);
    const m = $('modal'), cb = $('modal-cuerpo'), bs = $('modal-botones'), err = $('modal-error'), tit = $('modal-titulo');
    const g = { titulo: tit.textContent, cuerpo: [...cb.childNodes], botones: [...bs.childNodes], error: err.textContent, oculto: err.hidden,
      ancho: m.classList.contains('ancho'), foco: document.activeElement, previo: focoPrevio };
    fondo.hidden = true;   // dialogo() espera a que no haya otro abierto
    const v = await dialogo(titulo, cuerpo, botones);
    tit.textContent = g.titulo;
    cb.textContent = ''; cb.append(...g.cuerpo);
    bs.textContent = ''; bs.append(...g.botones);
    err.textContent = g.error; err.hidden = g.oculto;
    m.classList.toggle('ancho', g.ancho);
    focoPrevio = g.previo;
    fondo.hidden = false;
    const f = g.foco && g.foco.isConnected && !g.foco.disabled ? g.foco : cb.querySelector('input,select');
    if (f) f.focus();
    return v;
  }
  function errorDialogo(txt) {
    const e = $('modal-error');
    e.textContent = txt; e.hidden = !txt;
  }

  /* ===================== 4. CodeMirror ===================== */
  // Plegado: \section (y demás títulos) hasta el siguiente del mismo nivel o superior, y \begin{X}…\end{X}
  const NIVEL_SECCION = { part: 0, chapter: 1, section: 2, subsection: 3, subsubsection: 4 };   // también para el esquema
  const RE_PLEGADO = /^\s*\\(part|chapter|section|subsection|subsubsection)\*?\s*[[{]/;
  const sinComentario = (t) => t.replace(/(^|[^\\])%.*$/, '$1');
  function rangoPlegable(ed, ini) {
    const n = ini.line, crudo = ed.getLine(n), t = sinComentario(crudo), ult = ed.lastLine();
    const sec = RE_PLEGADO.exec(t);
    if (sec) {
      let fin = n;
      for (let l = n + 1; l <= ult; l++) {
        const x = sinComentario(ed.getLine(l)), m = RE_PLEGADO.exec(x);
        if ((m && NIVEL_SECCION[m[1]] <= NIVEL_SECCION[sec[1]]) || x.includes('\\end{document}')) break;
        if (ed.getLine(l).trim()) fin = l;
      }
      return fin > n ? { from: { line: n, ch: crudo.length }, to: { line: fin, ch: ed.getLine(fin).length } } : undefined;
    }
    const b = /\\begin\{([^}]+)\}/.exec(t);
    if (!b) return undefined;
    const abre = '\\begin{' + b[1] + '}', cierra = '\\end{' + b[1] + '}';
    let nivel = 0;
    for (let l = n; l <= ult; l++) {
      const x = sinComentario(ed.getLine(l));
      for (let i = l === n ? b.index : 0; i < x.length; i++) {
        if (x.startsWith(abre, i)) nivel++;
        else if (x.startsWith(cierra, i) && --nivel === 0) {
          return l > n ? { from: { line: n, ch: crudo.length }, to: { line: l, ch: i } } : undefined;
        }
      }
    }
    return undefined;
  }

  const cm = CodeMirror.fromTextArea($('editor'), {
    mode: 'stex',
    theme: 'tesis',
    lineNumbers: true,
    lineWrapping: AJ.ajuste_linea,
    tabSize: AJ.tabulador,
    indentUnit: AJ.sangria,
    inputStyle: 'contenteditable',
    spellcheck: AJ.corrector,
    matchBrackets: { maxScanLines: 3000 },
    autoCloseBrackets: { pairs: '{}[]()$$', closeBefore: ')]}$.,;:\\', triples: '', explode: '' },
    gutters: ['marcas-build', 'CodeMirror-linenumbers', 'CodeMirror-foldgutter'],
    foldOptions: { rangeFinder: rangoPlegable, widget: ' … ' },
    foldGutter: { rangeFinder: rangoPlegable },
    extraKeys: {
      'Ctrl-S': () => { guardar(); },
      'Cmd-S': () => { guardar(); },
      'Esc': () => (($('barra-buscar').hidden) ? CodeMirror.Pass : cerrarBusqueda()),
    },
  });
  // Tras una barra invertida (\{, \[, \$) no se añade el cierre: sobraría y no compilaría
  const trasBarra = {};
  for (const c of '{[($') {
    trasBarra["'" + c + "'"] = (ed) => {
      const p = ed.getCursor();
      const barras = /\\*$/.exec(ed.getLine(p.line).slice(0, p.ch))[0].length;
      if (ed.somethingSelected() || barras % 2 === 0) return CodeMirror.Pass;
      ed.replaceSelection(c, 'end', '+input');
      return undefined;
    };
  }
  cm.addKeyMap(trasBarra);

  // Ctrl+B / Ctrl+I: envuelve la selección en \textbf{…} o \textit{…}; si ya lo está, lo quita. Sin selección abre la orden
  // vacía con el cursor dentro, y repetirlo con el cursor en una orden vacía la quita
  const equilibrado = (t) => { let n = 0; for (let i = 0; i < t.length; i++) { if (t[i] === '\\') i++; else if (t[i] === '{') n++; else if (t[i] === '}' && --n < 0) return false; } return n === 0; };
  function alternarOrden(orden) {
    if (cm.getOption('readOnly')) return;
    const pre = '\\' + orden + '{', marcas = [];
    cm.operation(() => {
      const rangos = cm.listSelections().map((r) => ({ de: cm.getRange(r.from(), r.to()), desde: r.from(), hasta: r.to() }));
      for (let i = rangos.length - 1; i >= 0; i--) {   // de abajo arriba: lo editado no mueve lo que falta
        const { de, desde, hasta } = rangos[i];
        const antes = cm.getRange({ line: desde.line, ch: Math.max(0, desde.ch - pre.length) }, desde);
        const despues = cm.getRange(hasta, { line: hasta.line, ch: hasta.ch + 1 });
        let ini = desde, fin = hasta, texto = pre + de + '}', desfase = pre.length, largo = de.length;
        if (de.length > pre.length && de.startsWith(pre) && de.endsWith('}') && equilibrado(de.slice(pre.length, -1))) {
          texto = de.slice(pre.length, -1); desfase = 0; largo = texto.length;   // la selección incluye la orden
        } else if (antes === pre && despues === '}') {
          ini = { line: desde.line, ch: desde.ch - pre.length }; fin = { line: hasta.line, ch: hasta.ch + 1 };
          texto = de; desfase = 0;   // la orden rodea la selección
        }
        cm.replaceRange(texto, ini, fin);
        const a = cm.posFromIndex(cm.indexFromPos(ini) + desfase), z = cm.posFromIndex(cm.indexFromPos(ini) + desfase + largo);
        marcas.push(largo ? cm.markText(a, z, { clearWhenEmpty: false }) : cm.setBookmark(a));
      }
    });
    cm.setSelections(marcas.reverse().map((m) => { const p = m.find(); m.clear(); return p.from ? { anchor: p.from, head: p.to } : { anchor: p, head: p }; }));
  }
  cm.addKeyMap({ 'Ctrl-B': () => alternarOrden('textbf'), 'Cmd-B': () => alternarOrden('textbf'), 'Ctrl-I': () => alternarOrden('textit'), 'Cmd-I': () => alternarOrden('textit') });

  // Títulos de sección en negrita: \section{…} con * y [corto] opcionales, en una sola línea y fuera de comentarios
  const RE_TITULO = /\\(?:part|chapter|section|subsection|subsubsection)(?![A-Za-z@])\*?\s*(?:\[[^\]]*\])?\s*\{/g;
  let tituloLinea = null, tituloRangos = [];
  function rangosTitulo(s) {
    if (s === tituloLinea) return tituloRangos;
    let fin = s.length;
    for (let i = 0; i < s.length; i++) {
      if (s[i] === '\\') i++;
      else if (s[i] === '%') { fin = i; break; }
    }
    const t = s.slice(0, fin), rangos = [];
    RE_TITULO.lastIndex = 0;
    for (let m = RE_TITULO.exec(t); m; m = RE_TITULO.exec(t)) {
      if (/(?:^|[^\\])(?:\\\\)*$/.test(t.slice(0, m.index)) === false) continue;   // la barra era un salto \\
      let nivel = 1, i = m.index + m[0].length;
      for (; i < t.length && nivel; i++) {
        if (t[i] === '\\') i++;
        else if (t[i] === '{') nivel++;
        else if (t[i] === '}') nivel--;
      }
      const hasta = Math.min(i, t.length);
      rangos.push([m.index, hasta]);
      RE_TITULO.lastIndex = hasta;
    }
    tituloLinea = s; tituloRangos = rangos;
    return rangos;
  }
  cm.addOverlay({
    token(s) {
      for (const [a, b] of rangosTitulo(s.string)) {
        if (s.pos < a) { s.pos = a; return null; }
        if (s.pos < b) { s.pos = b; return 'titulo-sec'; }
      }
      s.skipToEnd();
      return null;
    },
  });

  // Línea activa: se marca a mano para no pintarla con una selección ni sin fichero
  let lineaActiva = null;
  function marcarLineaActiva() {
    const CLASE = 'CodeMirror-activeline-background', doc = cm.getDoc();
    const nueva = state.path && !cm.somethingSelected() ? doc.getLineHandle(cm.getCursor().line) : null;
    if (lineaActiva && lineaActiva.h === nueva && lineaActiva.doc === doc) return;
    if (lineaActiva) {
      try { lineaActiva.doc.removeLineClass(lineaActiva.h, 'background', CLASE); } catch (e) { /* otro documento o línea borrada */ }
      lineaActiva = null;
    }
    if (nueva) { doc.addLineClass(nueva, 'background', CLASE); lineaActiva = { doc, h: nueva }; }
  }
  cm.on('cursorActivity', marcarLineaActiva);
  cm.on('swapDoc', marcarLineaActiva);
  function comentar() {
    if (!cm.getOption('readOnly')) cm.toggleComment({ indent: true });
  }
  // Pliega el bloque más interno que contiene el cursor, o lo despliega si ya está plegado
  function plegarAqui() {
    const l0 = cm.getCursor().line;
    if (cm.isFolded({ line: l0, ch: cm.getLine(l0).length })) { cm.foldCode({ line: l0, ch: 0 }, null, 'unfold'); return; }
    for (let l = l0; l >= 0; l--) {
      const r = rangoPlegable(cm, { line: l, ch: 0 });
      if (r && r.to.line >= l0) {
        cm.setCursor({ line: l, ch: r.from.ch });
        cm.foldCode({ line: l, ch: 0 }, null, 'fold');
        return;
      }
    }
  }
  // Pliega todas las secciones; el capítulo no, porque ocultaría el fichero entero
  function plegarTodo() {
    cm.operation(() => {
      cm.setCursor({ line: 0, ch: 0 });
      for (let l = cm.firstLine(); l <= cm.lastLine(); l++) {
        const m = RE_PLEGADO.exec(sinComentario(cm.getLine(l)));
        if (m && NIVEL_SECCION[m[1]] >= 2) cm.foldCode({ line: l, ch: 0 }, null, 'fold');
      }
    });
  }
  cm.getInputField().setAttribute('spellcheck', 'true');
  document.addEventListener('keydown', (e) => {
    if (!(e.ctrlKey || e.metaKey) || e.key.toLowerCase() !== 's' || e.defaultPrevented) return;
    e.preventDefault();
    if ($('modal-fondo').hidden) guardar();
  });
  window.addEventListener('beforeunload', (e) => { if (state.dirty) { e.preventDefault(); e.returnValue = ''; } });

  cm.on('change', () => {
    if (state.loading) return;
    marcarSucio(true);
    if (!borradorTimer) borradorTimer = setTimeout(escribirBorrador, 1000);
    programarAutoguardado();
  });

  function marcarSucio(v) {
    state.dirty = v;
    const i = $('indicador');
    if (v) { i.textContent = '● sin guardar'; i.className = 'indicador'; }
    else { i.textContent = state.path ? 'guardado' : ''; i.className = 'indicador ok'; }
    const t = document.querySelector('#abiertos .activa');
    if (t) t.classList.toggle('sucio', v);
  }

  // El editor solo admite escritura con un fichero UTF-8 abierto y sin cargas en curso
  function actualizarBloqueo() {
    cm.setOption('readOnly', !state.path || state.abriendo || state.noUtf8);
    $('centro-vacio').hidden = !!state.path;
    mostrarEditor(!!state.path);
    $('aviso-codificacion').hidden = !state.noUtf8;
    $('btn-reemplazar').disabled = $('btn-reemplazar-todo').disabled = !!cm.getOption('readOnly');
  }

  // Sin fichero abierto el editor no se ve (así desaparece la línea «1»). Al mostrarlo se remide
  // antes de situar el cursor o el desplazamiento; con un fichero ya abierto no hace nada (sin parpadeo)
  function mostrarEditor(v) {
    const w = $('editor-wrap');
    if (w.hidden === !v) return;
    w.hidden = !v;
    if (v) cm.refresh();
  }

  // conservarUndo: sustituye el texto como una edición más, para poder volver con Ctrl+Z
  function cargarTexto(texto, hash, conservarUndo) {
    const cur = cm.getCursor(), top = cm.getScrollInfo().top;
    state.loading = true;
    cm.setValue(texto);
    if (!conservarUndo) cm.clearHistory();
    else { cm.setCursor(cur); cm.scrollTo(null, top); }
    state.loading = false;
    textoCargado(hash);
  }
  function textoCargado(hash) {
    state.hash = hash;
    $('aviso-disco').hidden = true;
    marcarSucio(false);
    programarPalabras(0);
    programarEsquema(0);
  }

  // extra (opcional): {col, len} (col 1-based) para colocar el cursor y resaltar el texto hallado
  function saltarALinea(linea, extra) {
    const l = Math.max(0, Math.min(cm.lineCount() - 1, linea - 1));
    const texto = cm.getLine(l);
    // extra.puntos: col y len cuentan caracteres Unicode (como el servidor); CodeMirror cuenta unidades UTF-16
    const aU16 = (n) => (extra && extra.puntos ? Array.from(texto).slice(0, n).join('').length : n);
    const ch = extra && extra.col ? Math.max(0, Math.min(texto.length, aU16(extra.col - 1))) : 0;
    cm.setCursor({ line: l, ch });
    cm.scrollIntoView({ line: l, ch }, 120);
    const doc = cm.getDoc(), h = doc.getLineHandle(l);   // en 2 s puede haber otro fichero a la vista
    doc.addLineClass(h, 'background', 'cm-linea-resaltada');
    setTimeout(() => doc.removeLineClass(h, 'background', 'cm-linea-resaltada'), 2000);
    if (extra && extra.len) {
      const marca = cm.markText({ line: l, ch }, { line: l, ch: Math.min(texto.length, extra.puntos ? aU16(extra.col - 1 + extra.len) : ch + extra.len) },
        { className: 'cm-busqueda-resaltado' });
      setTimeout(() => marca.clear(), 2500);
    }
    cm.focus();
  }

  // --- F12 y Ctrl+clic: abrir la tabla, la etiqueta o la cita que hay bajo el cursor
  const RE_ORDEN_ARGS = /\\([A-Za-z]+)\*?(?:\s*(?:\[[^\]]*\]|\{[^{}]*\}))+/g;
  const TIPOS_DESTINO = [[/^(?:input|include)$/, 'fichero'], [/^(?!href$|hyperref$)[A-Za-z]*ref(?:range)?$/, 'etiqueta'], [/cite/i, 'cita']];
  // Las mismas familias de órdenes que reconoce tools/check_refs.py. Tercer valor: dónde está la clave
  // ('corchetes': \hyperref[clave]{texto}; 'primera': solo el primer {..}, como \newacronym{clave}{corta}{larga})
  const TIPOS_RENOMBRAR = [
    [/^label$/, 'etiqueta'], [/^hyperref$/, 'etiqueta', 'corchetes'], [/^(?!href$|hyperref$)[A-Za-z]*ref(?:range)?$/, 'etiqueta'],
    [/^(?!setcite|citestyle|newcites|AtEvery|AtNext|Declare)[A-Za-z]*[cC]ite[A-Za-z]*$/, 'cita'],
    [/^(?:gls|Gls|GLS|glspl|Glspl|GLSpl|glsdisp|glslink|glstext|Glstext|glsfirst|Glsfirst|glsplural|Glsplural|glsadd|[Gg]lsentry[a-z]*|(?:acr|Acr|ACR)(?:short|long|full)(?:pl)?)$/, 'sigla'],
    [/^(?:newacronym|newglossaryentry|longnewglossaryentry|newabbreviation)$/, 'sigla', 'primera'],
  ];
  // -> {tipo, clave} o null. Mira unas líneas alrededor: una lista de citas puede ir partida
  const destinoEn = (pos) => claveEn(pos, TIPOS_DESTINO);
  function claveEn(pos, tipos) {
    const desde = { line: Math.max(0, pos.line - 5), ch: 0 };
    const t = cm.getRange(desde, { line: pos.line + 6, ch: 0 }), en = cm.getRange(desde, pos).length;
    for (const m of t.matchAll(RE_ORDEN_ARGS)) {
      if (en < m.index || en > m.index + m[0].length) continue;
      const [, tipo, donde] = tipos.find(([re]) => re.test(m[1])) || [];
      if (!tipo) continue;
      // las opciones [..] pueden llevar llaves ([longplural={x}], [{\em ver}]): no son argumentos
      const orden = donde === 'corchetes' ? m[0] : m[0].replace(/\[[^\]]*\]/g, (s) => ' '.repeat(s.length));
      const rx = donde === 'corchetes' ? /\[([^\]]*)\]/g : /\{([^{}]*)\}/g;
      let args = [...orden.matchAll(rx)].map((a) => ({ ini: m.index + a.index + 1, txt: a[1] }));
      if (donde === 'primera') args = args.slice(0, 1);
      const a = args.find((x) => en >= x.ini && en <= x.ini + x.txt.length) || args[0];
      if (!a) continue;
      const i = Math.max(0, en - a.ini), dentro = i <= a.txt.length && en >= a.ini;
      const clave = (dentro ? a.txt.slice(a.txt.lastIndexOf(',', i - 1) + 1) : a.txt).split(',')[0].trim();
      if (clave) return { tipo, clave };
    }
    return null;
  }
  async function irADestino(d) {
    if (!d) { mensaje('Pon el cursor en un \\input, una referencia o una cita.'); return; }
    if (!(await guardarSiSucio())) return;   // el servidor busca en el disco
    const r = await api('GET', '/api/definicion?tipo=' + d.tipo + '&clave=' + encodeURIComponent(d.clave), undefined, T_FICHERO);
    if (!r.ok) { mensaje(errTxt(r), true); return; }
    await openFile(r.data.fichero, r.data.linea, { col: r.data.col, puntos: true });
  }
  cm.on('mousedown', (ed, e) => {
    if (e.button !== 0 || !(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey) return;
    const pos = cm.coordsChar({ left: e.clientX, top: e.clientY }, 'window');
    const d = pos.outside || Math.abs(pos.xRel) > cm.defaultCharWidth() ? null : destinoEn(pos);   // ni a la derecha del texto
    if (d) { e.preventDefault(); irADestino(d); }   // si no hay nada que abrir, Ctrl+clic añade un cursor, como siempre
  });

  const normPath = (p) => {
    let s = String(p || '').replace(/\\/g, '/');
    while (s.startsWith('./')) s = s.slice(2);
    return s;
  };

  /* ===================== 5. Abrir / guardar / conflictos ===================== */
  const T_FICHERO = 15000;   // una petición de guardado o lectura nunca espera más que esto

  // Aviso fijo mientras haya texto que no llega al disco. tipo: 'error' | 'conflicto' | null
  function fallo(tipo, txt) {
    state.fallo = tipo;
    $('aviso-guardado').hidden = !tipo;
    if (!tipo) return;
    $('aviso-disco').hidden = true;   // un solo aviso a la vez
    $('aviso-guardado-texto').textContent = txt;
    $('btn-reintentar').textContent = tipo === 'conflicto' ? 'Resolver…' : 'Reintentar';
  }

  // --- Borradores: copia del texto sin guardar en este navegador, una por fichero
  const TAB_ID = Math.random().toString(36).slice(2);
  const claveBorrador = (path) => 'editor_borrador:' + (state.raiz || '') + ':' + path;
  let borradorTimer = null;
  function leerBorrador(path) {
    try {
      const d = JSON.parse(localStorage.getItem(claveBorrador(path)));
      return d && typeof d.texto === 'string' ? d : null;
    } catch (e) { return null; }
  }
  function escribirBorrador() {
    clearTimeout(borradorTimer); borradorTimer = null;
    if (!state.path || !state.dirty) return;
    try {
      localStorage.setItem(claveBorrador(state.path), JSON.stringify(
        { texto: cm.getValue(), hash: state.hash, fecha: Date.now(), tab: TAB_ID }));
      state.sinBorrador = false;
    } catch (e) { state.sinBorrador = true; }   // almacenamiento lleno o desactivado
  }
  function borrarBorrador(path, aunqueSeaDeOtraPestana) {
    clearTimeout(borradorTimer); borradorTimer = null;
    const d = leerBorrador(path);
    if (!d || (d.tab !== TAB_ID && !aunqueSeaDeOtraPestana)) return;
    try { localStorage.removeItem(claveBorrador(path)); } catch (e) { /* nada */ }
  }
  function ficherosConBorrador() {
    const pre = claveBorrador(''), res = [];
    try {
      for (let i = 0; i < localStorage.length; i++) {
        const k = localStorage.key(i);
        if (k.startsWith(pre)) res.push(k.slice(pre.length));
      }
    } catch (e) { /* sin almacenamiento */ }
    return res.sort();
  }
  // Copia en el servidor lo que se va a descartar. Devuelve false si no se pudo
  async function respaldar(path, text) {
    const r = await api('POST', '/api/respaldo', { path, text }, T_FICHERO);
    if (!r.ok) mensaje('No se pudo guardar una copia de tu texto, así que no se descarta: ' + errTxt(r), true);
    return r.ok;
  }
  // Tras abrir un fichero: ofrece el borrador si difiere del disco
  async function ofrecerBorrador() {
    const path = state.path, d = leerBorrador(path);
    if (!d) return;
    if (d.texto === cm.getValue()) { borrarBorrador(path, true); return; }
    const cambiado = d.hash !== state.hash;
    const elec = await dialogo('Hay texto sin guardar de este fichero',
      el('div', null,
        el('p', { text: path + ': borrador del ' + new Date(d.fecha).toLocaleString('es-ES') + ', que no llegó a guardarse.' }),
        cambiado ? el('p', { text: 'El fichero ha cambiado en disco desde entonces. Si lo recuperas, se te preguntará antes de sobrescribir.' }) : null,
        el('pre', { text: d.texto.slice(0, 20000) })),
      [
        { texto: 'Descartar borrador', valor: 'no', cls: 'peligro', alPulsar: () => respaldar(path, d.texto) },
        { texto: 'Recuperar', valor: 'si', cls: 'primario' },
      ]);
    if (elec === 'no') { borrarBorrador(path, true); return; }
    const hashDisco = state.hash;
    cargarTexto(d.texto, d.hash || hashDisco, true);
    marcarSucio(true);
    escribirBorrador();          // pasa a ser de esta pestaña
    programarAutoguardado();
  }

  // Guarda hasta que no quede nada pendiente
  async function guardarSiSucio() {
    while (state.path && state.dirty) if (!(await guardar())) return false;
    return true;
  }

  // --- Ficheros abiertos: path -> {doc, hash, noUtf8, pos}, en el orden de las pestañas.
  // Al cambiar de fichero siempre se guarda antes: los de segundo plano nunca tienen texto pendiente.
  // doc es null si la pestaña viene de la sesión anterior y aún no se ha visitado.
  const abiertos = new Map();
  const docNuevo = (texto) => new CodeMirror.Doc(texto, 'stex');
  function recordarActual() {
    const e = state.path && abiertos.get(state.path);
    if (!e) return;
    const c = cm.getCursor();
    e.hash = state.hash;
    e.noUtf8 = state.noUtf8;
    e.pos = { l: c.line, c: c.ch, top: Math.round(cm.getScrollInfo().top) };
  }
  function mostrarDoc(doc) {
    cm.closeHint();
    cm.swapDoc(doc);
    $('nombre-fichero').textContent = state.path || '';
    $('estado-fichero').textContent = state.path || 'Sin fichero';
    actualizarPos();
    actualizarArbolActivo();
    actualizarBotonSolo();
    pintarAbiertos();
  }
  function pintarAbiertos() {
    const cont = $('abiertos');
    cont.textContent = '';
    cont.hidden = !abiertos.size;
    for (const path of abiertos.keys()) {
      const act = path === state.path;
      // tabindex móvil: la pestaña activa (o la primera, si no hay ninguna) entra en el orden de tabulación
      const entra = act || (!abiertos.has(state.path) && path === abiertos.keys().next().value);
      const t = el('div', { class: 'ftab' + (act ? ' activa' : '') + (act && state.dirty ? ' sucio' : ''), title: path },
        el('button', { role: 'tab', 'aria-selected': act ? 'true' : 'false', tabindex: entra ? '0' : '-1', 'data-path': path, text: path.split('/').pop(), onclick: () => openFile(path) }),
        el('button', { class: 'ftab-x', tabindex: '-1', title: 'Cerrar (Alt+W)', 'aria-label': 'Cerrar ' + path, onclick: () => cerrarFichero(path) }, icono('i-cerrar')));
      t.addEventListener('mousedown', (e) => { if (e.button === 1) e.preventDefault(); });
      t.addEventListener('auxclick', (e) => { if (e.button === 1) cerrarFichero(path); });
      cont.append(t);
      if (act) t.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    }
  }
  // Pestañas de ficheros: las flechas solo mueven el foco; Enter/Espacio abren y Supr cierra
  function iniciarTabsFicheros() {
    const cont = $('abiertos');
    flechasTabs(cont, (b) => b.focus());
    // La barra de desplazamiento está oculta: la rueda vertical mueve las pestañas en horizontal si desbordan
    cont.addEventListener('wheel', (e) => {
      if (e.ctrlKey || e.deltaY === 0 || Math.abs(e.deltaX) > Math.abs(e.deltaY) || cont.scrollWidth <= cont.clientWidth) return;
      e.preventDefault();
      cont.scrollLeft += e.deltaMode === 1 ? e.deltaY * 16 : e.deltaMode === 2 ? e.deltaY * cont.clientWidth : e.deltaY;
    }, { passive: false });
    cont.addEventListener('keydown', async (e) => {
      const b = document.activeElement;
      if (e.key !== 'Delete' || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || !b || b.getAttribute('role') !== 'tab' || !cont.contains(b)) return;
      e.preventDefault();
      await cerrarFichero(b.dataset.path);
      const a = cont.querySelector('[role=tab][tabindex="0"]');
      if (a) a.focus();
    });
  }
  async function cerrarFichero(path) {
    if (state.abriendo || !abiertos.has(path)) return;
    if (path === state.path) {
      if (!(await guardarSiSucio())) return;
      const lista = [...abiertos.keys()], i = lista.indexOf(path), vecino = lista[i + 1] || lista[i - 1];
      if (vecino) await openFile(vecino);
      if (state.path === path) {
        if (state.dirty || state.abriendo) return;
        state.path = null; state.noUtf8 = false;
        fallo(null);
        mostrarDoc(docNuevo(''));
        textoCargado(null);
        actualizarBloqueo();
      }
    }
    abiertos.delete(path);
    pintarAbiertos();
    programarSesion();
    if (!state.path) {
      // al cerrar el último fichero el editor se oculta: el foco no se queda en el body, va a la primera fila
      pintarCentroVacio();
      const f = document.activeElement;
      if (!f || f === document.body || !f.isConnected || $('editor-wrap').contains(f)) enfocarCentroVacio();
    }
  }
  function ficheroVecino(paso) {
    const lista = [...abiertos.keys()];
    if (lista.length > 1) openFile(lista[(lista.indexOf(state.path) + paso + lista.length) % lista.length]);
  }

  // --- Sesión: pestañas, fichero activo y posición en cada uno. Nunca guarda texto.
  const claveSesion = () => 'editor_sesion:' + state.raiz;
  let sesionLista = false, sesTimer = null;
  function guardarSesion() {
    clearTimeout(sesTimer); sesTimer = null;
    if (!sesionLista || !state.raiz) return;
    recordarActual();
    lsSet(claveSesion(), JSON.stringify({
      activo: state.path, abiertos: [...abiertos].map(([path, e]) => ({ path, pos: e.pos || null })),
    }));
  }
  function programarSesion() { if (!sesTimer) sesTimer = setTimeout(guardarSesion, 1000); }
  async function restaurarSesion() {
    let s = null;
    try { s = JSON.parse(lsGet(claveSesion())); } catch (e) { /* sesión ilegible: se empieza de cero */ }
    const num = (x) => Number.isFinite(x) && x >= 0;
    for (const a of (s && Array.isArray(s.abiertos) ? s.abiertos : [])) {
      if (!a || typeof a.path !== 'string' || abiertos.has(a.path)) continue;
      const p = a.pos;
      abiertos.set(a.path, { doc: null, hash: null, noUtf8: false, pos: p && num(p.l) && num(p.c) && num(p.top) ? p : null });
    }
    pintarAbiertos();
    if (s && abiertos.has(s.activo) && !state.path) await openFile(s.activo);
    sesionLista = true;
    programarSesion();
  }

  async function openFile(path, linea, extra) {
    path = normPath(path);
    if (path === state.path) { if (linea) saltarALinea(linea, extra); return true; }
    if (state.abriendo) return false;
    state.abriendo = true; actualizarBloqueo();   // nada de lo tecleado puede perderse durante la carga
    try {
      if (!(await guardarSiSucio())) return false;   // cambio de fichero: guarda primero
      const r = await api('GET', '/api/file?path=' + encodeURIComponent(path), undefined, T_FICHERO);
      const previo = abiertos.get(path);
      const borrado = r.status === 404 && !!(previo && previo.doc);   // aún tenemos su texto: se muestra
      if (!r.ok && !borrado) {
        if (r.status === 404 && previo) { abiertos.delete(path); pintarAbiertos(); programarSesion(); }
        mensaje('No se pudo abrir ' + path + ': ' + errTxt(r), true);
        return false;
      }
      if (r.ok) path = r.data.path || path;
      if (path === state.path) { if (linea) saltarALinea(linea, extra); return true; }
      recordarActual();
      let e = abiertos.get(path);
      if (!e) { e = { doc: null, hash: null, noUtf8: false, pos: null }; abiertos.set(path, e); }
      const nuevo = !e.doc;
      if (nuevo) { e.doc = docNuevo(r.data.text); e.hash = r.data.hash; marcasDeDocNuevo(path, e.doc); }
      state.path = path;
      mostrarEditor(true);   // durante la carga actualizarBloqueo() aún vio el path anterior (null en la primera)
      state.noUtf8 = borrado ? e.noUtf8 : r.data.utf8 === false;
      fallo(null);
      mostrarDoc(e.doc);
      if (!borrado && r.data.hash !== e.hash) {
        cargarTexto(r.data.text, r.data.hash, true);
        mensaje(path + ' había cambiado en disco y se ha actualizado. Ctrl+Z vuelve al texto anterior.');
      } else textoCargado(e.hash);
      if (linea) saltarALinea(linea, extra);
      else if (nuevo && e.pos) { cm.setCursor({ line: e.pos.l, ch: e.pos.c }); cm.scrollTo(null, e.pos.top); }
      programarSesion();
    } finally { state.abriendo = false; actualizarBloqueo(); }
    cm.focus();
    if (!state.noUtf8) await ofrecerBorrador();
    return true;
  }

  // Devuelve true si no queda nada por guardar. auto: sin diálogos, solo el aviso fijo
  async function guardar(auto) {
    while (state.savingP) await state.savingP;
    if (!state.path || state.noUtf8) return true;
    if (!state.dirty && (auto || state.borrado !== state.path)) { if (!auto) mensaje('No hay cambios que guardar'); return true; }
    const p = guardarInterno({ auto: !!auto });
    state.savingP = p;
    try { return await p; } finally {
      state.savingP = null;
      if (state.dirty && !state.fallo) programarAutoguardado();   // lo escrito mientras se guardaba
    }
  }

  // Solo la llaman guardar() y resolverConflicto(): nunca debe esperar a state.savingP
  async function guardarInterno({ auto, force }) {
    clearTimeout(autoTimer);
    const path = state.path, gen = cm.changeGeneration();
    const r = await api('POST', '/api/file', { path, text: cm.getValue(), base_hash: state.hash, force: !!force }, T_FICHERO);
    if (r.status === 409 && r.data.conflict) {
      escribirBorrador();
      fallo('conflicto', (r.data.borrado ? 'El fichero ya no existe en disco.' : 'El fichero cambió en disco y tienes cambios propios.')
        + ' El autoguardado está en pausa.');
      return auto ? false : resolverConflicto(r.data);
    }
    if (!r.ok) {
      escribirBorrador();
      const causa = r.status === 403 ? 'el servidor se ha reiniciado. Abre la dirección nueva que muestra la consola'
        : r.status === 0 ? 'no hay conexión con el servidor' : errTxt(r);
      fallo('error', 'No se está guardando en disco: ' + causa + '. ' + (state.sinBorrador
        ? 'Tampoco se pudo crear un borrador: copia tu texto antes de cerrar.'
        : 'Tu texto está en un borrador de este navegador.'));
      return false;
    }
    state.hash = r.data.hash;
    state.borrado = null;
    invalidarEntrega();
    fallo(null);
    $('aviso-disco').hidden = true;
    if (cm.isClean(gen)) { marcarSucio(false); borrarBorrador(path); }
    if (!auto) mensaje('Guardado ' + path);
    if (/\.bib$/i.test(path)) bibPropio = Date.now();
    refrescarCompletions();
    cargarArbol();
    programarTodos();
    programarEsquemaProyecto();
    programarRecursos();
    refrescarMeta();
    return true;
  }

  async function resolverConflicto(d) {
    if (state.conflictOpen) return false;
    state.conflictOpen = true;
    try {
      const path = state.path;
      const cuerpo = el('div', null, el('p', { text: d.borrado
        ? path + ' se ha borrado o renombrado fuera del editor. Puedes volver a crearlo con tu texto.'
        : 'Otro programa u otra pestaña ha cambiado ' + path + '. Elijas lo que elijas, se guarda una copia de la versión descartada en tools\\editor\\.respaldos.' }));
      if (d.diff) cuerpo.append(el('p', { class: 'ayuda', text: '− en disco · + en el editor' }), el('pre', { text: d.diff }));
      const elec = await dialogo(d.borrado ? 'El fichero ya no existe' : 'El fichero cambió en disco', cuerpo, [
        { texto: 'Cancelar', valor: 'cancelar' },
        d.borrado ? null : { texto: 'Recargar del disco', valor: 'recargar' },
        { texto: d.borrado ? 'Volver a crearlo' : 'Sobrescribir', valor: 'sobrescribir', cls: 'peligro' },
      ].filter(Boolean));
      if (elec === 'recargar') return await recargarDelDisco();
      if (elec === 'sobrescribir') return await guardarInterno({ force: true });
      return false;
    } finally { state.conflictOpen = false; }
  }

  // Sustituye el texto por el del disco; antes deja copia del propio y permite Ctrl+Z
  async function recargarDelDisco() {
    const path = state.path, antes = state.abriendo;   // puede llamarse desde openFile()
    state.abriendo = true; actualizarBloqueo();
    try {
      if (state.dirty && !(await respaldar(path, cm.getValue()))) return false;
      const r = await api('GET', '/api/file?path=' + encodeURIComponent(path), undefined, T_FICHERO);
      if (!r.ok) { mensaje('No se pudo recargar: ' + errTxt(r), true); return false; }
      const habia = state.dirty;
      state.noUtf8 = r.data.utf8 === false;
      cargarTexto(r.data.text, r.data.hash, true);
      borrarBorrador(path);
      fallo(null);
      mensaje(habia ? 'Recargado del disco. Ctrl+Z recupera tu texto.' : 'Recargado del disco');
      return true;
    } finally { state.abriendo = antes; actualizarBloqueo(); }
  }

  // Autoguardado: 2,5 s (ajuste) después de dejar de escribir, con reintento cada 30 s. Se puede apagar en Ajustes.
  // Con un conflicto pendiente se pausa hasta que el usuario lo resuelva.
  let autoTimer = null;
  const autoguardar = () => { if (AJ.autoguardado && state.dirty && state.fallo !== 'conflicto' && !state.savingP) guardar(true); };
  function programarAutoguardado() {
    clearTimeout(autoTimer);
    if (AJ.autoguardado) autoTimer = setTimeout(autoguardar, AJ.autoguardado_espera * 1000);
  }
  setInterval(autoguardar, 30000);
  $('btn-reintentar').addEventListener('click', () => guardar());
  window.addEventListener('pagehide', () => { escribirBorrador(); guardarSesion(); });
  cm.on('cursorActivity', programarSesion);
  cm.on('scroll', programarSesion);

  // Sondeo de cambios en disco cada 5 s (nunca recarga en silencio)
  setInterval(async () => {
    const ocupado = () => state.savingP || state.conflictOpen || state.abriendo || state.fallo;
    if (!state.path || ocupado()) return;
    const path = state.path;
    const r = await api('GET', '/api/filestat?path=' + encodeURIComponent(path), undefined, T_FICHERO);
    if (path !== state.path || ocupado()) return;
    state.borrado = r.status === 404 ? path : null;   // así Ctrl+S ofrece volver a crearlo aunque no haya cambios
    if (r.status === 404) {
      $('aviso-disco-texto').textContent = 'El fichero ya no existe en disco: se ha borrado o renombrado fuera del editor. Ctrl+S lo vuelve a crear con este texto.';
      $('btn-recargar-disco').hidden = true;
      $('aviso-disco').hidden = false;
      return;
    }
    if (r.ok && r.data.hash === state.hash) { $('aviso-disco').hidden = true; return; }
    if (!r.ok || !r.data.hash) return;
    $('aviso-disco-texto').textContent = state.dirty
      ? 'El fichero cambió en disco y tienes cambios sin guardar; al guardar se te preguntará qué hacer.'
      : 'El fichero cambió en disco.';
    $('btn-recargar-disco').hidden = false;
    $('aviso-disco').hidden = false;
  }, 5000);

  $('btn-recargar-disco').addEventListener('click', async () => {
    const path = state.path;
    while (state.savingP) await state.savingP;
    if (!state.conflictOpen && !state.abriendo && path === state.path) recargarDelDisco();
  });

  $('btn-convertir').addEventListener('click', async () => {
    const path = state.path;
    const r = await api('POST', '/api/file', { path, text: cm.getValue(), base_hash: state.hash, convertir: true }, T_FICHERO);
    if (!r.ok) { mensaje(r.data.conflict ? 'El fichero cambió en disco; vuelve a abrirlo.' : 'No se pudo convertir: ' + errTxt(r), true); return; }
    if (path === state.path) { state.hash = r.data.hash; state.noUtf8 = false; actualizarBloqueo(); }
    else if (abiertos.has(path)) Object.assign(abiertos.get(path), { hash: r.data.hash, noUtf8: false });   // ya se está en otro
    mensaje('Convertido a UTF-8. El original está en tools\\editor\\.respaldos.');
  });

  /* ===================== 6. Árbol de ficheros ===================== */
  async function cargarArbol() {
    const r = await api('GET', '/api/tree');
    const cont = $('arbol');
    if (!r.ok) { cont.textContent = 'Error: ' + errTxt(r); return; }
    state.ficheros = r.data.files || [];
    if (state.raiz && state.raiz !== (r.data.raiz || '')) { state.todos = null; filtroAutor = ''; }   // otro proyecto: ni lista ni filtro del anterior
    if (state.raiz !== (r.data.raiz || '') || state.principal !== (r.data.principal || '')) {   // otro proyecto u otro documento principal
      esqProy.datos = null; esqProy.error = ''; programarEsquemaProyecto(0);
      if (state.esquema.modo === 'proyecto') pintarEsquema(true);
    }
    state.raiz = r.data.raiz || '';
    state.tesis = !!r.data.tesis; state.nombre = r.data.nombre || ''; state.principal = r.data.principal || '';
    $('nombre-proyecto').textContent = state.nombre;
    document.title = state.nombre + ' · Editor LaTeX';
    $('btn-compilar-solo').hidden = !state.tesis;
    pintarMotor();
    const abiertos = new Set([...cont.querySelectorAll('details[open]')].map((d) => d.dataset.grupo));
    const conocidos = new Set([...cont.querySelectorAll('details')].map((d) => d.dataset.grupo));
    const grupos = new Map();
    for (const f of r.data.files || []) {
      if (!grupos.has(f.grupo)) grupos.set(f.grupo, []);
      grupos.get(f.grupo).push(f);
    }
    // si el foco estaba en un fichero o en un grupo del árbol, vuelve al equivalente tras repintar
    const foco = document.activeElement;
    const dePath = foco && cont.contains(foco) ? foco.dataset.path : null;
    const deGrupo = foco && cont.contains(foco) && foco.tagName === 'SUMMARY' ? foco.parentElement.dataset.grupo : null;
    cont.textContent = '';
    for (const [g, files] of grupos) {
      const det = el('details', { 'data-grupo': g });
      // «estructura» (main.tex y el preámbulo) empieza plegada, salvo que el fichero abierto sea de ella
      if (g === 'estructura' ? abiertos.has(g) || (!conocidos.has(g) && files.some((f) => f.path === state.path)) : abiertos.has(g) || !conocidos.has(g)) det.open = true;
      det.append(el('summary', { text: g }));
      for (const f of files) {
        const cuentas = el('span', { class: 'cuentas' });
        if (f.words != null) {
          cuentas.append(el('span', { text: f.words + ' pal' }));
          if (f.todos) cuentas.append(insigniaPendientes(f.todos));
        }
        const fila = activable(el('div', {
          class: 'item-fichero' + (f.path === state.path ? ' activo' : ''),
          'data-path': f.path, title: f.path, role: 'button', tabindex: '0',
          'aria-current': f.path === state.path ? 'true' : null,
        }, el('span', { text: f.path.split('/').pop() }), cuentas), () => openFile(f.path));
        if (f.renombrable) {
          fila.addEventListener('keydown', (e) => { if (e.key === 'F2' && !e.shiftKey && !e.ctrlKey && !e.altKey) { e.preventDefault(); dialogoRenombrar(f.path); } });
          fila.append(el('button', {
            class: 'renombrar', title: 'Cambiar el nombre (F2)', 'aria-label': 'Cambiar el nombre de ' + f.path,
            onclick: (e) => { e.stopPropagation(); dialogoRenombrar(f.path); },
            onkeydown: (e) => { if (e.key === 'Enter' || e.key === ' ') e.stopPropagation(); },   // que no abra el fichero
          }, icono('i-lapiz')));
        }
        det.append(fila);
      }
      cont.append(det);
    }
    cont.append(el('button', { class: 'fichero-nuevo', onclick: () => dialogoNuevo() }, icono('i-mas'), state.tesis ? 'Nuevo capítulo…' : 'Nuevo fichero…'));
    cont.dataset.cargado = '1';
    const vuelta = dePath ? [...cont.querySelectorAll('.item-fichero')].find((n) => n.dataset.path === dePath)
      : deGrupo ? [...cont.querySelectorAll('details')].find((d) => d.dataset.grupo === deGrupo)?.querySelector('summary') : null;
    if (vuelta) vuelta.focus();
    pintarCentroVacio();
  }
  // Insignia de pendientes de un fichero (árbol y pantalla sin fichero)
  function insigniaPendientes(n) {
    return el('span', { class: 'con-todo', text: String(n), title: n === 1 ? '1 pendiente' : n + ' pendientes' });
  }
  // Pantalla sin fichero: los capítulos (o, si no hay, los primeros .tex) como puntos de partida.
  // Se repinta al acabar cargarArbol y al cerrar el último fichero; conserva el foco si estaba en una fila
  function pintarCentroVacio() {
    const lista = $('centro-lista'), ficheros = state.ficheros;
    const foco = document.activeElement, dePath = foco && lista.contains(foco) ? foco.dataset.path : null;
    lista.textContent = '';
    if (!ficheros) return;   // el árbol aún no ha llegado
    let filas = ficheros.filter((f) => f.grupo === 'capitulos');
    if (!filas.length) filas = ficheros.filter((f) => /\.tex$/i.test(f.path)).slice(0, 12);
    $('centro-frase').hidden = !filas.length;
    $('centro-sin').hidden = filas.length > 0;
    for (const f of filas) {
      const cuentas = el('span', { class: 'cuentas' });
      if (f.words != null) {
        cuentas.append(el('span', { text: f.words + ' pal' }));
        if (f.todos) cuentas.append(insigniaPendientes(f.todos));
      }
      lista.append(el('li', null, el('button', {
        type: 'button', class: 'centro-fila', 'data-path': f.path, title: f.path, onclick: () => { openFile(f.path); },
      }, el('span', { text: f.path.split('/').pop() }), cuentas)));
    }
    if (dePath) {
      const b = [...lista.querySelectorAll('button')].find((n) => n.dataset.path === dePath);
      if (b) b.focus();
    }
  }
  function enfocarCentroVacio() {
    const b = $('centro-lista').querySelector('button');
    if (b) b.focus();
  }
  function actualizarArbolActivo() {
    document.querySelectorAll('.item-fichero').forEach((n) => {
      const act = n.dataset.path === state.path;
      n.classList.toggle('activo', act);
      if (act) n.setAttribute('aria-current', 'true'); else n.removeAttribute('aria-current');
    });
  }

  /* ===================== 7. Autocompletado de comandos LaTeX ===================== */
  // La lógica vive en static/autocomplete.js (window.TesisAutocomplete)
  async function refrescarCompletions() {
    const proy = PROYECTO;
    const r = await api('GET', '/api/completions');
    if (r.ok && proy === PROYECTO) { state.completions = r.data || {}; programarDiag(0); }   // lo de otros ficheros pudo cambiar
  }
  // Diagnóstico de referencias mientras se escribe (citas, \ref, labels duplicados y siglas): la lógica, en
  // static/diagnostico_refs.js. Marca con subrayado ondulado (markText) y explica el motivo en el title.
  const DIAG = { timer: null, marcas: [], n: -1 };
  function limpiarDiag() {
    if (!DIAG.marcas.length) return;
    cm.operation(() => { for (const m of DIAG.marcas) m.clear(); });
    DIAG.marcas = [];
  }
  function ejecutarDiag() {
    const total = (n) => {   // texto de la barra de estado (aria-live): solo cambia si cambia la cuenta
      if (n === DIAG.n) return;
      DIAG.n = n;
      $('estado-refs').textContent = n > 0 ? n + (n === 1 ? ' referencia con problema' : ' referencias con problemas') : '';
    };
    if (AJ.diagnostico_refs && state.path && /\.tex$/i.test(state.path) && cm.lineCount() > window.TesisDiagRefs.MAX_LINEAS) {
      limpiarDiag(); DIAG.n = -1;
      $('estado-refs').textContent = 'Diagnóstico de referencias desactivado: fichero muy largo';
      return;
    }
    if (!AJ.diagnostico_refs || !state.path || !/\.tex$/i.test(state.path) || state.noUtf8 || !$('inicio').hidden) { limpiarDiag(); total(0); return; }
    const hallazgos = window.TesisDiagRefs.analizar(cm.getValue(), state.completions, state.path);
    cm.operation(() => {
      for (const m of DIAG.marcas) m.clear();
      DIAG.marcas = [];
      const doc = cm.getDoc();
      const ini = []; for (let i = 0, p = 0, n = doc.lineCount(); i < n; i++) { ini.push(p); p += doc.getLine(i).length + 1; }
      const pos = (idx) => {   // índice en el texto -> {line, ch}, por búsqueda binaria
        let a = 0, b = ini.length - 1;
        while (a < b) { const mid = (a + b + 1) >> 1; if (ini[mid] <= idx) a = mid; else b = mid - 1; }
        return { line: a, ch: idx - ini[a] };
      };
      for (const h of hallazgos) {
        DIAG.marcas.push(doc.markText(pos(h.desde), pos(h.hasta), {
          className: h.tipo === 'duplicado' ? 'diag-ref diag-ref-ambar' : 'diag-ref diag-ref-rojo', title: h.msg, inclusiveLeft: false, inclusiveRight: false }));
      }
    });
    total(hallazgos.length);
  }
  function programarDiag(ms) {
    clearTimeout(DIAG.timer);
    DIAG.timer = setTimeout(ejecutarDiag, ms == null ? 500 : ms);
  }
  cm.on('change', () => programarDiag());
  cm.on('swapDoc', () => { limpiarDiag(); programarDiag(0); });
  // Un .bib que cambia fuera de la app (Zotero con Better BibTeX): se vigila su huella cada 10 s y al volver a la ventana.
  // El .bib abierto en el editor ya lo cubre el sondeo de cambios en disco (aviso, nunca sobrescribe).
  let vigilandoBib = false;
  async function vigilarBib() {
    if (vigilandoBib || !PROYECTO || document.hidden || !$('inicio').hidden) return;
    vigilandoBib = true;
    const proy = PROYECTO;   // si mientras se espera se cambia de proyecto, lo que llegue ya no vale
    try {
      if (state.completions.bib_firma === undefined) { await refrescarCompletions(); return; }   // aún no hay huella con la que comparar
      const r = await api('GET', '/api/bib_firma', undefined, T_FICHERO);
      const antes = state.completions;
      if (proy !== PROYECTO || !r.ok || antes.bib_firma === undefined || r.data.firma === antes.bib_firma) return;
      const previas = new Set(antes.cites || []);
      const propio = Date.now() - bibPropio < 2000 || (!!state.savingP && /\.bib$/i.test(state.path || ''));   // lo guarda el propio editor ahora mismo: se recarga, pero sin avisar
      await refrescarCompletions();
      if (proy !== PROYECTO || state.completions === antes) return;   // otro proyecto, o no llegó: se reintenta en el próximo sondeo
      const nuevas = (state.completions.cites || []).filter((c) => !previas.has(c)).length;
      if (!propio) mensaje('Bibliografía actualizada' + (nuevas ? ': ' + nuevas + (nuevas === 1 ? ' referencia nueva' : ' referencias nuevas') : ''));
    } finally { vigilandoBib = false; }
  }
  let bibTimer = null;
  function programarBib() {   // cada AJ.bib_cada s (10 por defecto)
    clearInterval(bibTimer);
    bibTimer = setInterval(vigilarBib, AJ.bib_cada * 1000);
  }
  programarBib();
  document.addEventListener('visibilitychange', vigilarBib);
  window.addEventListener('focus', vigilarBib);
  window.TesisAutocomplete.instalar(cm, () => state.completions);

  /* ===================== 8. Compilación ===================== */
  function actualizarBotonSolo() {
    const p = state.path || '';
    $('btn-compilar-solo').disabled = !(/^(capitulos|apendices)\/.+\.tex$/.test(p));
  }
  function ocupadoBuild(v, cancelable) {
    ['btn-compilar', 'btn-compilar-cab', 'btn-motor', 'btn-refs', 'btn-entregar', 'btn-limpiar', 'btn-word', 'chk-sin-img'].forEach((id) => { $(id).disabled = v; });
    $('btn-cancelar').hidden = !(v && cancelable);
    $('btn-cancelar').disabled = false;
    if (v) $('btn-compilar-solo').disabled = true; else actualizarBotonSolo();
  }

  // --- Visor (static/visor.mjs). Cada PDF recuerda su posición: el completo y el de cada capítulo suelto
  const PDF = { v: null, listo: null, clave: '', pos: {}, timer: null };
  const clavePdf = () => 'editor_pdf:' + state.raiz;
  function iniciarVisor() {
    PDF.listo = import('./visor.mjs').then((m) => {
      PDF.v = m.crearVisor({
        contenedor: $('visor-cont'),
        alDobleClic: irAlCodigo,
        alCambiar: () => {
          const v = PDF.v;
          if (!v) return;
          if (document.activeElement !== $('pdf-pagina')) $('pdf-pagina').value = v.pagina;
          $('pdf-total').textContent = '/ ' + v.paginas;
          const op = $('pdf-zoom-otro');
          op.hidden = !Number.isFinite(+v.escala);
          op.textContent = v.porcentaje + ' %';
          $('pdf-zoom').value = op.hidden ? v.escala : 'otro';
          if (!PDF.timer) PDF.timer = setTimeout(guardarPosPdf, 1000);
        },
        alBuscar: ({ actual, total, sin }) => {
          $('pdf-hallado').textContent = !$('pdf-q').value ? '' : sin || !total ? 'Sin resultados' : actual + ' de ' + total;
        },
      });
    }).catch((e) => {
      // Navegador sin soporte: el visor propio del navegador, sin saltos ni posición
      mensaje('El visor no se pudo cargar (' + e.message + '). Se usa el del navegador.', true);
      $('pdf-controles').classList.add('sin-visor');   // los controles se van; #pdf-info se queda
      $('visor').replaceChildren(el('iframe', { id: 'pdf', title: 'PDF compilado' }));
    });
  }
  function guardarPosPdf() {
    clearTimeout(PDF.timer); PDF.timer = null;
    if (!PDF.v || !state.raiz || !PDF.v.paginas || PDF.v.ocupado()) return;
    PDF.pos[PDF.clave] = PDF.v.posicion();
    lsSet(clavePdf(), JSON.stringify({ escala: PDF.v.escala, pos: PDF.pos }));
  }
  async function recargarPdf(info) {
    await PDF.listo;
    if (!PDF.v) { $('pdf').src = '/pdf?t=' + encodeURIComponent(TOKEN) + '&p=' + PROYECTO + '&v=' + Date.now(); return; }
    guardarPosPdf();
    const clave = (info && info.solo) || '', p = PDF.pos[clave];
    try {
      const num = (x) => Number.isFinite(x);
      await PDF.v.abrir('/pdf?v=' + Date.now(), cabeceras(), p && num(p.pagina) && num(p.frac) ? p : null);
      const primera = PDF.clave !== clave && !p;
      PDF.clave = clave;
      if (primera && clave && state.path === clave + '.tex') irAlPdf(true);   // capítulo suelto: directo a él
    } catch (e) { mensaje('No se pudo mostrar el PDF: ' + e.message, true); }
  }
  // Código -> PDF (Ctrl+J)
  async function irAlPdf(callado) {
    if (!state.path || !PDF.v) return;
    const c = cm.getCursor();
    const r = await api('GET', '/api/synctex_ver?path=' + encodeURIComponent(state.path) + '&linea=' + (c.line + 1) + '&col=' + c.ch, undefined, T_FICHERO);
    if (!r.ok) { if (!callado) mensaje(errTxt(r), true); return; }
    if (!callado) { abrirPanel('panel'); mostrarPanel('pdf'); }
    for (let i = 0; i < 60 && PDF.v.ocupado(); i++) await new Promise((ok) => setTimeout(ok, 50));   // aún se está montando
    PDF.v.senalar(r.data);
  }
  // PDF -> código (doble clic). SyncTeX da la línea aproximada: se afina con la palabra pulsada
  async function irAlCodigo({ pagina, x, y, palabra }) {
    const r = await api('GET', '/api/synctex_editar?pagina=' + pagina + '&x=' + x.toFixed(2) + '&y=' + y.toFixed(2), undefined, T_FICHERO);
    if (!r.ok) { mensaje(errTxt(r), true); return; }
    if (!(await openFile(r.data.fichero))) return;
    let linea = r.data.linea, extra = null;
    if (/^[\p{L}\p{N}-]{3,}$/u.test(palabra)) {
      for (let d = 0; d <= 20 && !extra; d++) {
        const l = r.data.linea + (d % 2 ? (d + 1) / 2 : -d / 2);   // 0, +1, -1, +2, -2…
        const i = l >= 1 && l <= cm.lineCount() ? cm.getLine(l - 1).indexOf(palabra) : -1;
        if (i >= 0) { linea = l; extra = { col: i + 1, len: palabra.length }; }
      }
    }
    saltarALinea(linea, extra);
  }
  function abrirBusquedaPdf() {
    abrirPanel('panel');
    mostrarPanel('pdf');
    $('pdf-buscar').hidden = false;
    $('pdf-q').focus(); $('pdf-q').select();
  }
  function cerrarBusquedaPdf() {
    $('pdf-buscar').hidden = true; $('pdf-hallado').textContent = '';
    if (PDF.v) PDF.v.cerrarBusqueda();
    $('visor-cont').focus();
  }
  function iniciarControlesPdf() {
    const con = (f) => () => { if (PDF.v) f(PDF.v); };
    $('btn-pdf-ant').addEventListener('click', con((v) => { v.pagina--; }));
    $('btn-pdf-sig').addEventListener('click', con((v) => { v.pagina++; }));
    $('pdf-pagina').addEventListener('change', con((v) => { v.pagina = parseInt($('pdf-pagina').value, 10); $('pdf-pagina').value = v.pagina; }));
    const zoom = (f) => con((v) => v.ponerEscala(String(Math.max(0.25, Math.min(5, v.porcentaje / 100 * f)).toFixed(2))));
    $('btn-pdf-menos').addEventListener('click', zoom(1 / 1.15));
    $('btn-pdf-mas').addEventListener('click', zoom(1.15));
    $('pdf-zoom').addEventListener('change', con((v) => v.ponerEscala($('pdf-zoom').value)));
    $('btn-pdf-buscar').addEventListener('click', () => ($('pdf-buscar').hidden ? abrirBusquedaPdf() : cerrarBusquedaPdf()));
    $('btn-ir-pdf').addEventListener('click', () => irAlPdf());
    $('pdf-q').addEventListener('input', con((v) => v.buscar($('pdf-q').value)));
    $('pdf-q').addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && PDF.v) { e.preventDefault(); PDF.v.buscar($('pdf-q').value, e.shiftKey, true); }
      else if (e.key === 'Escape') { e.preventDefault(); cerrarBusquedaPdf(); }
    });
    window.addEventListener('pagehide', guardarPosPdf);
  }

  // Qué PDF se está viendo. anterior: la última compilación no llegó a producir otro
  function pintarInfoPdf(info, anterior) {
    const e = $('pdf-info');
    e.classList.toggle('anterior', !!(info && anterior));
    e.removeAttribute('title');
    if (!info) { e.textContent = 'Todavía no hay ningún PDF.'; e.classList.add('larga'); return; }
    const f = info.fecha ? new Date(info.fecha) : null;
    const hoy = f && f.toDateString() === new Date().toDateString();
    const cuando = f ? f.toLocaleString('es-ES', hoy ? { hour: '2-digit', minute: '2-digit' }
      : { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '';
    // caso normal (completo, con imágenes, al día y de hoy): solo la hora, al final de la fila
    const normal = !!hoy && !info.solo && !info.sin_imagenes && !anterior;
    e.classList.toggle('larga', !normal);
    if (normal) { e.textContent = cuando; e.title = 'PDF de las ' + cuando; return; }
    e.textContent = 'PDF' + (cuando ? ' de las ' + cuando : '').replace('de las', hoy ? 'de las' : 'del')
      + (info.solo ? ' · solo ' + info.solo.split('/').pop() : '')
      + (info.sin_imagenes ? ' · sin imágenes' : '')
      + (anterior ? ' · anterior a la última compilación' : '');
  }

  // Normaliza un elemento de la lista (cadena u objeto) a {fichero, linea, mensaje}
  function normItem(it) {
    if (typeof it === 'string') return { fichero: '', linea: 0, mensaje: it };
    return {
      fichero: normPath(it.fichero || it.file || ''),
      linea: Number(it.linea || it.line || 0),
      mensaje: it.mensaje || it.message || it.texto || it.clave || it.key || JSON.stringify(it),
    };
  }
  const contar = (x) => (Array.isArray(x) ? x.length : (x == null ? 0 : x));

  // --- Errores frecuentes de LaTeX en español: patrón del mensaje y explicación (texto o función del patrón y del
  // código). El servidor los da como «mensaje | l.N código»; los que no están aquí se enseñan tal cual.
  const EXPLICA = [
    [/^Undefined control sequence/, (m, cod) => {
      const ultima = (s) => (/\\(?:[A-Za-z@]+|[^A-Za-z@\s])$/.exec(s.trim()) || [])[0];
      const [fuera, dentro] = cod.split('\n'), o = ultima(dentro || fuera);
      return !o ? 'Una orden de esta línea no existe. Revisa si está bien escrita.'
        : dentro ? 'La orden ' + o + ', que usa ' + dentro.split(' ')[0] + ', no existe.'
          : 'La orden ' + o + ' no existe. Revisa si está bien escrita o si falta su paquete.';
    }],
    [/^Missing \$ inserted/, (m, cod) => {
      const s = /[_^]$/.exec(cod);
      return s ? 'El signo ' + s[0] + ' solo vale dentro de una fórmula. Pon la fórmula entre $' + (s[0] === '_' ? ' o escribe \\_ si es texto.' : '.')
        : 'Falta un $: hay una fórmula sin abrir o sin cerrar en esta línea o en el párrafo anterior.';
    }],
    [/^Too many \}'s/, 'Sobra una llave } o falta la que la abre.'],
    [/^Extra \}, or forgotten (\S+?)\.?$/, (m) => 'Falta cerrar ' + m[1] + ' antes de esta llave }, o la llave sobra.'],
    [/^Paragraph ended before (\\\S+)/, (m) =>
      'Hay una línea en blanco dentro de ' + (m[1].includes('@') ? 'una orden' : m[1]) + ', o falta cerrar su llave. Abajo se ve el texto que queda abierto.'],
    [/^File ended while scanning use of (\\\S+)/, (m) =>
      'Falta cerrar una llave' + (m[1].includes('@') ? '.' : ' en ' + m[1] + '.') + ' Abajo se ve el texto que queda abierto.'],
    [/^LaTeX Error: Environment (\S+) undefined/, (m) => 'El entorno ' + m[1] + ' no existe. Revisa si está bien escrito o si falta su paquete.'],
    [/^LaTeX Error: \\begin\{document\} ended by (\\end\{[^}]*\})/, (m) => 'Sobra ' + m[1] + ' o falta su \\begin.'],
    [/^LaTeX Error: \\begin\{([^}]*)\} on input line (\d+) ended by (\\end\{([^}]*)\})/, (m) => (m[4] === 'document'
      ? 'Falta \\end{' + m[1] + '}: el entorno se abre en la línea ' + m[2] + ' y no se cierra.'
      : 'El entorno ' + m[1] + ', abierto en la línea ' + m[2] + ', se cierra con ' + m[3] + '.')],
    [/^LaTeX Error: File `([^']+)\.sty' not found/, (m) => 'No se encuentra el paquete ' + m[1] + '. Revisa el nombre o instálalo.'],
    [/^LaTeX Error: File `([^']+)' not found/, (m) => 'No se encuentra el fichero ' + m[1] + '. Revisa el nombre y la carpeta.'],
    [/^Misplaced alignment tab character &/, 'Aquí no puede ir un &. Si es texto, escribe \\&.'],
    [/^Extra alignment tab/, 'Esta fila tiene más columnas que la tabla. Quita un & o añade una columna.'],
    [/^You can't use `macro parameter character #'/, 'Aquí no puede ir un #. Si es texto, escribe \\#.'],
    [/^LaTeX Error: Lonely \\item/, 'Hay un \\item fuera de una lista. Falta \\begin{itemize} o \\begin{enumerate}.'],
    [/^LaTeX Error: Something's wrong--perhaps a missing \\item/, 'Falta un \\item: la lista está vacía o tiene texto antes del primero.'],
    [/^Double (sub|super)script/, (m) => 'Hay dos ' + (m[1] === 'sub' ? 'subíndices' : 'superíndices') + ' seguidos. Agrúpalos con llaves.'],
    [/^Missing number/, 'LaTeX esperaba aquí un número o una medida, por ejemplo 3cm.'],
    [/^Illegal unit of measure/, 'Falta una medida o su unidad. Escribe, por ejemplo, 3cm.'],
    [/^LaTeX Error: \\caption outside float/, 'Hay un \\caption fuera de una figura o tabla.'],
    [/^LaTeX Error: Command (\\\S+) already defined/, (m) => 'La orden ' + m[1] + ' ya existe. Usa otro nombre, o \\renewcommand para cambiarla.'],
  ];
  function explicar(mensaje) {
    const i = mensaje.indexOf(' | '), original = i < 0 ? mensaje : mensaje.slice(0, i);
    const codigo = i < 0 ? '' : mensaje.slice(i + 3).replace(/^l\.\d+ ?/, '');
    for (const [re, dice] of EXPLICA) {
      const m = re.exec(original);
      if (m) return { titulo: typeof dice === 'string' ? dice : dice(m, codigo), codigo, original };
    }
    return null;
  }

  // --- Problemas de la última compilación: marcas en el margen (punto rojo para errores, ámbar para
  // citas y referencias sin resolver) y salto con F8. El servidor da los tres como {fichero, linea, mensaje}.
  // Cada uno lleva el LineHandle de su línea (h), que se mueve con las ediciones.
  const PROB = { lista: [], i: -1 };
  const GUTTER_BUILD = 'marcas-build';
  const docAbierto = (doc) => { for (const e of abiertos.values()) if (e.doc === doc) return true; return false; };
  // Línea de ahora: la del LineHandle si el documento sigue abierto y la línea existe; si no, la original
  function lineaDe(p) {
    const n = p.doc && p.h && docAbierto(p.doc) ? p.doc.getLineNumber(p.h) : null;
    return n == null ? p.linea : n + 1;
  }
  function enlazar(p, doc) {
    p.doc = null; p.h = null;
    if (doc && p.linea >= 1 && p.linea <= doc.lineCount()) { p.doc = doc; p.h = doc.getLineHandle(p.linea - 1); }
  }
  // Un solo punto por línea: el peor color y los mensajes unidos
  function pintarMarcas(doc) {
    doc.clearGutter(GUTTER_BUILD);
    const grupos = new Map();
    for (const p of PROB.lista) {
      if (p.doc !== doc || !p.h) continue;
      const g = grupos.get(p.h) || { error: false, msgs: [] };
      if (p.error) g.error = true;
      if (!g.msgs.includes(p.mensaje)) g.msgs.push(p.mensaje);
      grupos.set(p.h, g);
    }
    for (const [h, g] of grupos) {
      if (doc.getLineNumber(h) == null) continue;   // la línea ya no existe
      doc.setGutterMarker(h, GUTTER_BUILD, el('span', { class: 'marca-build ' + (g.error ? 'error' : 'aviso'), title: g.msgs.join('\n') }));
    }
  }
  // Tras una compilación terminada: todo de nuevo, en todos los documentos abiertos.
  // Lista única: errores, luego citas y luego referencias sin resolver (solo los que tienen fichero y línea)
  function marcarBuild() {
    const b = state.lastBuild;
    PROB.lista = [];
    for (const e of abiertos.values()) if (e.doc) e.doc.clearGutter(GUTTER_BUILD);
    if (b) {
      // Con b.ok falso LaTeX se detuvo a medias y da por inexistentes etiquetas que sí existen: solo los errores
      const grupos = b.ok ? [[b.errores, true], [b.citas_indefinidas, false], [b.refs_indefinidas, false]] : [[b.errores, true]];
      for (const [items, error] of grupos) {
        for (const it of items || []) {
          const n = normItem(it);
          if (!n.fichero || !(n.linea > 0)) continue;
          const p = { fichero: n.fichero, linea: n.linea, mensaje: (explicar(n.mensaje) || { titulo: n.mensaje }).titulo, doc: null, h: null, error, item: it };
          const e = abiertos.get(n.fichero);
          enlazar(p, e && e.doc);
          PROB.lista.push(p);
        }
      }
    }
    PROB.i = -1;
    for (const e of abiertos.values()) if (e.doc) pintarMarcas(e.doc);
  }
  // Al crearse el documento de un fichero que se abre: enlaza solo los de ese fichero (PROB.i no cambia)
  function marcasDeDocNuevo(path, doc) {
    if (!state.lastBuild) return;
    for (const p of PROB.lista) if (p.fichero === path) enlazar(p, doc);
    pintarMarcas(doc);
  }
  // F8 / Mayús+F8: al problema siguiente o anterior, con vuelta
  async function irAProblema(paso) {
    if (!state.lastBuild) { mensaje('Aún no se ha compilado.'); return; }
    const n = PROB.lista.length;
    if (!n) { mensaje('Sin errores en la última compilación.'); return; }
    PROB.i = PROB.i < 0 ? (paso > 0 ? 0 : n - 1) : (PROB.i + paso + n) % n;
    const p = PROB.lista[PROB.i], pos = PROB.i + 1;
    if (await openFile(p.fichero, lineaDe(p))) mensaje(pos + ' de ' + n + ' · ' + p.mensaje, true);
  }

  async function compilar(solo, limpiar) {
    if ($('btn-compilar').disabled) return false;   // Ctrl+Enter con una compilación ya en marcha
    ocupadoBuild(true);
    if (!(await guardarSiSucio())) { ocupadoBuild(false); mensaje('No se compila: el fichero no está guardado.', true); return false; }
    invalidarEntrega();
    ocupadoBuild(true, true);
    estadoBuild(limpiar ? 'Compilando de cero…' : 'Compilando…', 'activo');
    const only = solo ? state.path.replace(/\.tex$/, '') : null;
    const r = await api('POST', '/api/build', { only, limpiar: !!limpiar, sin_imagenes: $('chk-sin-img').checked });
    ocupadoBuild(false);
    if (!r.ok) { estadoBuild(errTxt(r), 'error'); abrirPanel('panel', true); mostrarPanel('build'); return false; }
    const d = r.data;
    pintarInfoPdf(d.pdf, !d.ok);
    if (d.cancelado) { estadoBuild('Compilación cancelada'); return false; }
    state.lastBuild = d;
    INF.texto = '';   // el informe guardado es de la compilación anterior
    marcarBuild();
    const sueltas = contar(d.citas_indefinidas) + contar(d.refs_indefinidas);
    const faltan = (d.avisos || []).filter((a) => /: el PDF sale sin ese texto\.$/.test(a)).length;   // \\include de un fichero que no está
    const seg = (d.segundos || 0).toFixed(1) + ' s';
    if (d.ok) {
      const desb = contar(d.overfull);   // «overfull» de LaTeX: líneas que se salen del margen
      estadoBuild(d.paginas + ' pág · ' + seg + ' · ' + desb + (desb === 1 ? ' línea desbordada' : ' líneas desbordadas')
        + (sueltas ? ' · ' + sueltas + (sueltas === 1 ? ' cita o referencia sin resolver' : ' citas o referencias sin resolver') : '')
        + (faltan ? ' · ' + faltan + (faltan === 1 ? ' fichero que falta' : ' ficheros que faltan') : '')
        + (d.solo ? ' (solo capítulo)' : '') + (d.pdf && d.pdf.sin_imagenes ? ' (sin imágenes)' : ''), sueltas || faltan ? 'aviso' : 'ok', true);
      recargarPdf(d.pdf);   // si falla no se recarga: se sigue viendo el anterior, en la misma página
    } else {
      const n = contar(d.errores) + (d.errores_de_mas || 0);
      estadoBuild(n + (n === 1 ? ' error' : ' errores') + ' · ' + seg, 'error', true);
    }
    pintarLista();
    cargarArreglos();   // sin esperar: los botones «Arreglar» aparecen cuando el servidor responde
    if (d.ok && !sueltas && !faltan) mostrarPanel('pdf');
    else { abrirPanel('panel', true); mostrarPanel('build'); }   // con errores no se sale de la concentración
    return !!d.ok;
  }

  // Word: primero se compila, porque los números de figuras, tablas y secciones salen del PDF
  async function exportarWord() {
    if (!(await compilar(false))) { mensaje('No se ha exportado a Word: antes tiene que compilar.', true); return; }
    ocupadoBuild(true, true);
    estadoBuild('Exportando a Word…', 'activo');
    const r = await api('POST', '/api/word');
    ocupadoBuild(false);
    const d = r.data;
    if (d.cancelado) { estadoBuild('Exportación cancelada'); return; }
    if (!r.ok || !d.ok) { estadoBuild('Word: ' + (r.ok ? d.error : errTxt(r)), 'error', true); abrirPanel('panel', true); mostrarPanel('build'); return; }
    const f = await fetch('/api/word', { headers: cabeceras() }).catch(() => null);
    if (!f || !f.ok) { estadoBuild('Word: no se pudo descargar build/tesis.docx', 'error', true); abrirPanel('panel', true); mostrarPanel('build'); return; }
    const url = URL.createObjectURL(await f.blob());
    el('a', { href: url, download: (state.tesis ? 'tesis' : state.nombre) + '.docx' }).click();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
    const n = contar(d.avisos);
    state.lastWord = d.avisos;
    pintarLista();
    estadoBuild('Word descargado' + (n ? ' · ' + n + (n === 1 ? ' aviso' : ' avisos') : ''), 'ok', true);
    if (n) { abrirPanel('panel', true); mostrarPanel('build'); }
  }

  async function comprobarRefs() {
    if (!(await guardarSiSucio())) return;
    ocupadoBuild(true);
    estadoBuild('Comprobando referencias…', 'activo');
    const r = await api('POST', '/api/check_refs');
    ocupadoBuild(false);
    if (!r.ok) { estadoBuild('Referencias: ' + errTxt(r)); abrirPanel('panel'); mostrarPanel('build'); return; }
    state.lastRefs = r.data;
    const n = contar(r.data.problemas);
    estadoBuild('Referencias: ' + (n ? n + (n === 1 ? ' problema' : ' problemas') : 'sin problemas'));
    pintarLista();
    abrirPanel('panel');
    mostrarPanel('build');
  }

  // «Antes de entregar»: guarda, pide el informe al servidor y lo enseña agrupado por gravedad
  async function antesDeEntregar() {
    if (!(await guardarSiSucio())) return;
    ocupadoBuild(true);
    estadoBuild('Revisando antes de entregar…', 'activo');
    const r = await api('POST', '/api/antes_entregar');
    ocupadoBuild(false);
    if (!r.ok) { estadoBuild('Antes de entregar: ' + errTxt(r), 'error'); abrirPanel('panel'); mostrarPanel('build'); return; }
    state.lastEntrega = { ...r.data, hora: hhmm() };
    const { bloqueantes: b, revisar: v } = r.data.resumen;
    estadoBuild('Antes de entregar: ' + (b ? b + (b === 1 ? ' bloqueante' : ' bloqueantes') : 'sin bloqueantes')
      + ' · ' + v + ' para revisar', b ? 'error' : (v ? 'aviso' : 'ok'));
    pintarLista();
    abrirPanel('panel');
    mostrarPanel('build');
  }
  // El informe describe el texto de cuando se pidió: al guardar o compilar deja de valer
  function invalidarEntrega() {
    if (!state.lastEntrega) return;
    state.lastEntrega = null;
    pintarLista();
  }
  // Un grupo del informe: el encabezado sale siempre, aunque esté vacío
  function grupoEntrega(titulo, vacio, items, clase) {
    if (!items.length) return el('div', null, el('h4', { text: titulo + ' (0)' }), el('p', { class: 'ayuda', text: vacio }));
    return seccion(titulo, items, clase, true);
  }

  // --- Arreglos sugeridos: el servidor propone cambios exactos de líneas; solo se aplican si se confirma aquí
  const ARR = { lista: [], historial: [], ocupado: false };
  const arregloDe = (mensaje, sec) => ARR.lista.find((p) => p.objetivo.seccion === sec && p.objetivo.mensaje.trim() === String(mensaje).trim());
  async function cargarArreglos() {
    const r = await api('POST', '/api/arreglos/proponer', {});
    if (!r.ok) return;   // sin propuestas: la lista de errores sigue como siempre
    ARR.lista = r.data.arreglos || []; ARR.historial = r.data.historial || [];
    pintarLista();
  }
  function botonArreglo(p) {
    const b = el('button', { type: 'button', class: 'arreglo-btn', text: 'Arreglar', title: p.descripcion });
    b.addEventListener('click', (e) => { e.stopPropagation(); abrirArreglo(p); });
    b.addEventListener('keydown', (e) => e.stopPropagation());   // Enter no debe saltar al fichero
    return b;
  }
  function diffArreglo(c) {
    const filas = [];
    if (c.antes !== null) filas.push(el('div', { class: 'arreglo-menos', text: '- ' + c.antes }));
    filas.push(el('div', { class: 'arreglo-mas', text: '+ ' + c.despues }));
    return el('div', { class: 'arreglo-cambio' }, el('div', { class: 'arreglo-donde', text: c.fichero + ':' + (c.antes === null ? 'antes de la línea ' : 'línea ') + c.linea }),
      el('pre', { class: 'arreglo-diff' }, filas));
  }
  async function abrirArreglo(p) {
    if (ARR.ocupado) return;
    const ok = await dialogo('Aplicar arreglo', el('div', { class: 'arreglo-dialogo' },
      el('p', { text: p.descripcion }), p.cambios.map(diffArreglo)),
    [{ texto: 'Cancelar', valor: false }, { texto: 'Aplicar y recompilar', valor: true, cls: 'primario' }], true);
    if (!ok) return;
    await operarArreglo('/api/arreglos/aplicar', { id: p.id, confirmado: true }, 'Arreglo aplicado: ' + p.descripcion);
  }
  async function deshacerArreglo() {
    const u = ARR.historial[0];
    if (u) await operarArreglo('/api/arreglos/deshacer', { id: u.id }, 'Arreglo deshecho: ' + u.descripcion);
  }
  // Guarda lo abierto, llama al servidor, recarga lo tocado que esté abierto y recompila
  async function operarArreglo(url, cuerpo, okTxt) {
    ARR.ocupado = true;
    let r;
    try {
      r = await operarEnProyecto(() => api('POST', url, cuerpo, 60000), (d) => d.ficheros || [], (txt) => mensaje(txt, true));
    } finally { ARR.ocupado = false; }
    if (!r) { await cargarArreglos(); return; }   // el error ya se ha mostrado; las propuestas se recalculan
    ARR.historial = r.data.historial || [];
    mensaje(okTxt);
    await compilar(false);
  }
  // --- Informe para Claude: avisos agrupados y localizados en el fuente, para pegarlos al chat
  const INF = { texto: '', ocupado: false };
  async function generarInforme(guardar) {
    const r = await api('POST', '/api/informe', { guardar: !!guardar }, 60000);
    if (!r.ok) { mensaje('Informe: ' + errTxt(r), true); return null; }
    INF.texto = r.data.markdown || '';
    return r.data;
  }
  async function copiarInforme(txt) {
    try { await navigator.clipboard.writeText(txt); return true; } catch (e) { /* sin permiso del portapapeles: se prueba con la selección */ }
    const ta = el('textarea', { readonly: '', 'aria-hidden': 'true' });
    ta.style.cssText = 'position:fixed;left:-9999px;top:0';
    ta.value = txt; document.body.append(ta); ta.select();
    let ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
    ta.remove();
    return ok;
  }
  function informeAlChat() {
    abrirPanel('panel', true);
    mostrarPanel('chat');
    $('chat-adjunto').value = 'informe';
    $('chat-texto').value = '¿Cómo arreglo estos avisos de compilación?';
    $('chat-texto').focus();
  }
  async function abrirInforme() {
    if (INF.ocupado) return;
    INF.ocupado = true;
    let d;
    try { d = await generarInforme(false); } finally { INF.ocupado = false; }
    if (!d) return;
    const pre = el('pre', { class: 'informe-texto', tabindex: '0' });
    pre.textContent = d.markdown;
    const cuerpo = el('div', { class: 'informe-dialogo' },
      el('p', { class: 'ayuda', text: 'Resumen de la última compilación con los avisos agrupados y su sitio en el código. Cópialo o envíalo al chat.' }), pre);
    const v = await dialogo('Informe para Claude', cuerpo, [
      { texto: 'Copiar', alPulsar: async () => { const ok = await copiarInforme(INF.texto); mensaje(ok ? 'Informe copiado.' : 'No se pudo copiar el informe.', !ok); return false; } },
      { texto: 'Guardar en build/', alPulsar: async () => {
        const g = await generarInforme(true);
        if (g) { pre.textContent = g.markdown; mensaje('Informe guardado en ' + g.ruta); }
        return false;
      } },
      { texto: 'Enviar al chat', valor: 'chat', cls: 'primario' },
      { texto: 'Cerrar', valor: false },
    ], true);
    if (v === 'chat') informeAlChat();
  }
  function entrada(it, clase, sec) {
    const n = normItem(it);
    const arr = sec ? arregloDe(n.mensaje, sec) : null;
    const clic = !!(n.fichero && n.linea > 0);
    const donde = n.fichero ? n.fichero + (n.linea ? ':' + n.linea : '') : '';
    const x = clase === 'error' ? explicar(n.mensaje) : null, sitio = donde ? el('span', { class: 'donde', text: donde }) : null;
    const fila = el('div', {
      class: 'entrada ' + clase + (clic ? ' clic' : '') + (x ? ' explicada' : ''),
      role: clic ? 'button' : null, tabindex: clic ? '0' : null,
    }, ...(x ? [el('strong', { text: x.titulo }), sitio, x.codigo ? el('code', { text: x.codigo }) : null,
      el('span', { class: 'orig', lang: 'en', text: 'LaTeX: ' + x.original.replace(/^LaTeX Error: /, '') })] : [sitio, el('span', { text: n.mensaje })]),
    arr ? botonArreglo(arr) : null);
    // si el problema está en PROB.lista, la línea es la de ahora (las ediciones la mueven)
    return clic ? activable(fila, () => {
      const p = PROB.lista.find((x) => x.item === it);
      openFile(n.fichero, p ? lineaDe(p) : n.linea);
    }) : fila;
  }
  function seccion(titulo, items, clase, plegar, sec) {
    if (!items || !items.length) return null;
    const cuerpo = items.map((it) => entrada(it, clase, sec));
    if (plegar && items.length > 20) {
      return el('details', null, el('summary', { text: titulo + ' (' + items.length + ')' }), cuerpo);
    }
    return el('div', null, el('h4', { text: titulo + ' (' + items.length + ')' }), cuerpo);
  }
  function pintarLista() {
    const c = $('lista-build'); c.textContent = '';
    const b = state.lastBuild;
    if (b && (contar(b.avisos) || contar(b.errores))) {
      c.append(el('div', { class: 'informe-barra' },
        el('button', { type: 'button', class: 'informe-btn', text: 'Informe para Claude', title: 'Avisos agrupados y localizados en el código, para pegar al chat', onclick: abrirInforme })));
    }
    if (b) {
      // Con b.ok falso LaTeX se detuvo a medias: citas y referencias indefinidas no son fiables (como en marcarBuild)
      c.append(...[
        seccion('Errores', b.errores, 'error', false, 'errores'),
        b.errores_de_mas ? el('p', { class: 'ayuda', text: (b.errores_de_mas === 1 ? 'Hay 1 error más.' : 'Hay ' + b.errores_de_mas + ' errores más.')
          + ' Corrige primero estos: los demás suelen ser consecuencia.' }) : null,
        b.ok ? seccion('Citas indefinidas', b.citas_indefinidas, 'error', false) : null,
        b.ok ? seccion('Referencias indefinidas', b.refs_indefinidas, 'error', false) : null,
        !b.ok && (contar(b.citas_indefinidas) || contar(b.refs_indefinidas))
          ? el('p', { class: 'ayuda', text: 'Las citas y referencias se comprueban cuando la compilación termina sin errores.' }) : null,
        seccion('Avisos', b.avisos, 'aviso', true, 'avisos'),
      ].filter(Boolean));
    }
    const sug = ARR.lista.filter((p) => p.objetivo.seccion === 'preambulo');
    if (b && (sug.length || ARR.historial.length)) {
      c.append(el('div', { class: 'arreglo-seccion' }, el('h4', { text: 'Arreglos sugeridos' + (sug.length ? ' (' + sug.length + ')' : '') }),
        sug.map((p) => el('div', { class: 'entrada aviso' }, el('span', { text: p.objetivo.mensaje + ' Arreglo: ' + p.descripcion.charAt(0).toLowerCase() + p.descripcion.slice(1) }), botonArreglo(p))),
        ARR.historial.length ? el('button', { type: 'button', class: 'arreglo-btn', text: 'Deshacer último arreglo', title: ARR.historial[0].descripcion, onclick: deshacerArreglo }) : null));
    }
    const w = seccion('Exportación a Word: revisa esto', state.lastWord, 'aviso', true);
    if (w) c.append(w);
    const rf = state.lastRefs;
    actualizarInsignia();
    if (rf) {
      if (rf.ok && !(rf.problemas || []).length) c.append(el('h4', null, icono('i-check'), ' Comprobar referencias: sin problemas'));
      else { const s = seccion('Comprobar referencias: problemas', rf.problemas || [], 'error', false); if (s) c.append(s); }
    }
    const en = state.lastEntrega;
    if (en) {
      c.append(el('h3', { text: 'Antes de entregar · informe de las ' + en.hora }),
        grupoEntrega('Bloqueantes', 'Nada impide entregar.', en.bloqueantes, 'error'),
        grupoEntrega('Para revisar', 'Nada que revisar.', en.revisar, 'aviso'),
        grupoEntrega('Información', 'Sin información.', en.informacion, 'aviso'));
    }
  }

  $('btn-compilar').addEventListener('click', () => compilar(false));
  $('btn-compilar-cab').addEventListener('click', () => compilar(false));
  $('btn-compilar-solo').addEventListener('click', () => compilar(true));
  $('btn-limpiar').addEventListener('click', () => compilar(false, true));
  $('btn-cancelar').addEventListener('click', async () => {
    $('btn-cancelar').disabled = true;
    estadoBuild('Cancelando…', 'activo');
    const r = await api('POST', '/api/build_cancel');
    if (!r.ok) { $('btn-cancelar').disabled = false; mensaje('No se pudo cancelar: ' + errTxt(r), true); }
  });
  $('btn-refs').addEventListener('click', comprobarRefs);
  $('btn-entregar').addEventListener('click', antesDeEntregar);
  $('btn-word').addEventListener('click', exportarWord);
  $('btn-comandos').addEventListener('click', abrirGuia);
  $('btn-sumatra').addEventListener('click', async () => {
    const r = await api('POST', '/api/sumatra');
    if (!r.ok) mensaje('SumatraPDF: ' + errTxt(r), true);
  });

  /* ===================== 10. Herramientas: tabla y figura ===================== */
  function campo(id, etiqueta, ph) {
    return el('label', { class: 'campo' }, etiqueta, el('input', { type: 'text', id, placeholder: ph || '' }));
  }
  function insertarEnCursor(snippet) {
    if (cm.getOption('readOnly')) {
      mensaje('No se ha insertado: abre un fichero editable. Lo tienes en «Figuras y tablas».', true);
      return;
    }
    const desde = cm.getCursor('from');
    cm.replaceSelection(snippet);
    const alPie = window.TesisAutocomplete.paradas(cm, desde, cm.getCursor(), true);
    cm.focus();
    mensaje(alPie ? 'Insertado. Escribe el pie; con Tab pasas a la etiqueta.' : 'Insertado.');
  }

  // En la tesis, el capítulo abierto viene ya escrito
  function campoCap(id, ej) {
    const c = campo(id, state.tesis ? 'Capítulo (NN)' : 'Subcarpeta capNN: dos dígitos (opcional)', state.tesis ? ej : '');
    if (state.tesis) c.querySelector('input').value = capDeFichero(state.path).replace(/^cap/, '');
    return c;
  }
  async function dialogoTabla() {
    const cuerpo = el('div', null,
      campo('t-origen', 'Ruta absoluta del .csv / .xlsx', 'C:\\datos\\resultados.csv'),
      campoCap('t-cap', '04'),
      campo('t-nombre', 'Nombre', 'resultados'),
      campo('t-label', 'Etiqueta (opcional)', 'tab:resultados'),
      campo('t-dec', 'Decimales (opcional)', ''),
      el('label', { class: 'campo fila' }, el('input', { type: 'checkbox', id: 't-si' }), 'Usar siunitx'));
    let resultado = null;
    await dialogo('Tabla desde CSV/Excel', cuerpo, [
      { texto: 'Cancelar', valor: 'no' },
      {
        texto: 'Generar e insertar', valor: 'ok', cls: 'primario',
        alPulsar: async () => {
          const dec = $('t-dec').value.trim();
          const body = {
            origen: $('t-origen').value.trim(), capitulo: $('t-cap').value.trim(), nombre: $('t-nombre').value.trim(),
            decimales: dec === '' ? null : parseInt(dec, 10), siunitx: $('t-si').checked,
          };
          const lab = $('t-label').value.trim();
          if (lab) body.label = lab;
          const r = await api('POST', '/api/table', body);
          if (!r.ok) { errorDialogo(errTxt(r)); return false; }
          resultado = r.data;
          return true;
        },
      },
    ]);
    if (resultado) { insertarEnCursor(resultado.insertar); cargarRecursos(); }
  }

  // Pide y guarda la ruta del intérprete de Python de las figuras; true si ya queda guardada
  async function pedirPython() {
    const inp = el('input', { type: 'text', id: 'py-ruta', placeholder: 'C:\\Python312\\python.exe', autocomplete: 'off', spellcheck: 'false' });
    return !!(await dialogoEncima('Intérprete de Python para las figuras', el('div', null,
      el('p', { class: 'ayuda', text: 'Hace falta una vez: es el python.exe con el que se ejecutan los scripts de las figuras.' }),
      el('label', { class: 'campo' }, 'Ruta de python.exe', inp)), [
      { texto: 'Cancelar', valor: false },
      {
        texto: 'Guardar', valor: true, cls: 'primario',
        alPulsar: async () => {
          if (!inp.value.trim()) { errorDialogo('Escribe la ruta de python.exe.'); return false; }
          const c = await api('POST', '/api/config', { python_figuras: inp.value.trim() });
          if (c.ok) return true;
          errorDialogo(errTxt(c));
          return false;
        },
      },
    ]));
  }

  async function dialogoFigura() {
    const cuerpo = el('div', null,
      el('p', { class: 'ayuda', text: 'El script recibe la ruta de salida del PDF como primer argumento (y en FIGURA_SALIDA).' }),
      campo('f-script', 'Ruta absoluta del script .py', 'C:\\scripts\\mapa.py'),
      campoCap('f-cap', '03'),
      campo('f-nombre', 'Nombre', 'mapa'));
    let resultado = null;
    await dialogo('Figura desde script', cuerpo, [
      { texto: 'Cancelar', valor: 'no' },
      {
        texto: 'Generar e insertar', valor: 'ok', cls: 'primario',
        alPulsar: async () => {
          const body = { script: $('f-script').value.trim(), capitulo: $('f-cap').value.trim(), nombre: $('f-nombre').value.trim() };
          errorDialogo('');
          let r = await api('POST', '/api/figure', body);
          if (r.status === 428) {   // falta el intérprete de Python para figuras
            if (!(await pedirPython())) { errorDialogo('Hace falta la ruta del intérprete de Python.'); return false; }
            r = await api('POST', '/api/figure', body);
          }
          if (r.status === 409 && r.data.existe) {
            const si = await dialogoEncima('La figura ya existe', el('p', { text: r.data.error + '. ¿Quieres reemplazarla?' }),
              [{ texto: 'Cancelar', valor: false }, { texto: 'Reemplazar', valor: true, cls: 'peligro' }]);
            if (!si) return false;
            r = await api('POST', '/api/figure', { ...body, sobrescribir: true });
          }
          if (!r.ok) {
            const extra = r.data.salida || r.data.stderr || r.data.stdout || '';
            errorDialogo(errTxt(r) + (extra ? '\n' + extra : ''));
            return false;
          }
          resultado = r.data;
          return true;
        },
      },
    ]);
    if (resultado) { insertarEnCursor(resultado.insertar); cargarRecursos(); }
  }
  $('btn-tabla').addEventListener('click', dialogoTabla);
  $('btn-figura').addEventListener('click', dialogoFigura);

  /* ===================== 12. Guardar versión (git commit de los ficheros elegidos) ===================== */
  async function dialogoVersion() {
    if (!(await guardarSiSucio())) return;
    const r = await api('GET', '/api/git_cambios');
    if (!r.ok) { mensaje('No se pudieron leer los cambios: ' + errTxt(r), true); return; }
    if (r.data.sin_git) {
      const si = await dialogo('Este proyecto no guarda versiones todavía',
        el('p', { text: 'Puedes crear su historial con git, en la propia carpeta del proyecto. No se sube nada a internet.' }),
        [{ texto: 'Cancelar', valor: false }, { texto: 'Crear historial', valor: true, cls: 'primario' }]);
      if (!si) return;
      const g = await api('POST', '/api/git_iniciar');
      if (!g.ok) { mensaje(errTxt(g), true); return; }
      return dialogoVersion();
    }
    const cambios = r.data.cambios || [];
    if (!cambios.length) { mensaje('No hay cambios desde la última versión.'); return; }
    const msg = el('input', { type: 'text', id: 'v-mensaje', placeholder: 'Qué has cambiado', autocomplete: 'off' });
    const casillas = [];
    const grupo = (titulo, items) => {
      if (!items.length) return null;
      const propias = items.map((c) => {
        const caja = el('input', { type: 'checkbox' });
        caja.checked = c.tesis;
        casillas.push({ caja, ruta: c.ruta });
        return { caja, fila: el('label', { class: 'campo fila' }, caja,
          el('span', { class: 'v-ruta', text: c.ruta }),
          el('span', { class: 'ayuda', text: c.estado + (c.bytes == null ? '' : ' · ' + tamanoLegible(c.bytes)) })) };
      });
      const todas = el('input', { type: 'checkbox' });
      todas.checked = items[0].tesis;
      todas.addEventListener('change', () => propias.forEach((p) => { p.caja.checked = todas.checked; }));
      return el('fieldset', { class: 'v-grupo' },
        el('legend', null, el('label', null, todas, ' ' + titulo + ' (' + items.length + ')')), propias.map((p) => p.fila));
    };
    let hecha = false;
    await dialogo('Guardar versión', el('div', null,
      el('label', { class: 'campo' }, 'Mensaje de la versión', msg),
      grupo(state.tesis ? 'Tesis' : 'Proyecto', cambios.filter((c) => c.tesis)),
      grupo('Otros ficheros', cambios.filter((c) => !c.tesis)),
      el('p', { class: 'ayuda', text: 'Solo se guardan los ficheros marcados. Es una versión local: no se sube nada a internet.' })), [
      { texto: 'Cancelar', valor: 'no' },
      {
        texto: 'Guardar versión', valor: 'ok', cls: 'primario',
        alPulsar: async () => {
          const rutas = casillas.filter((c) => c.caja.checked).map((c) => c.ruta);
          if (!msg.value.trim()) { errorDialogo('Escribe un mensaje.'); return false; }
          if (!rutas.length) { errorDialogo('Marca al menos un fichero.'); return false; }
          const c = await api('POST', '/api/git_commit', { mensaje: msg.value.trim(), rutas });
          if (!c.ok || !c.data.ok) { errorDialogo(c.ok ? (c.data.salida || 'git no pudo crear la versión') : errTxt(c)); return false; }
          hecha = true;
          return true;
        },
      },
    ]);
    if (hecha) mensaje('Versión guardada: ' + msg.value.trim());
  }
  $('btn-version').addEventListener('click', dialogoVersion);

  /* ===================== 12a. Historial, ficheros nuevos, renombrar y ZIP ===================== */
  const cuando = (s) => new Date(s * 1000).toLocaleString('es-ES', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
  function pintarDiferencias(cont, d) {
    cont.textContent = '';
    if (!d.filas) { cont.append(el('p', { text: 'El fichero es demasiado grande para mostrar las diferencias, pero se puede restaurar.' })); return; }
    if (!d.filas.length) { cont.append(el('p', { text: 'Igual que el texto actual.' })); return; }
    const clase = { '+': ' mas', '-': ' menos', '@': ' zona', ' ': '' };
    for (const [signo, trozos] of d.filas) {
      cont.append(el('div', { class: 'dif' + clase[signo] }, signo === '@' ? '' : (signo === '-' ? '−' : signo) + ' ',
        trozos.map(([t, cambia]) => (cambia ? el('b', { text: t }) : t))));
    }
    if (d.recortado) cont.append(el('p', { text: 'Hay más diferencias que no se muestran.' }));
    cont.scrollTop = 0;
  }
  async function dialogoHistorial() {
    if (!state.path) { mensaje('Abre un fichero para ver su historial.', true); return; }
    if (!(await guardarSiSucio())) return;
    const path = state.path, ruta = '?path=' + encodeURIComponent(path);
    const r = await api('GET', '/api/historial' + ruta);
    if (!r.ok) { mensaje(errTxt(r), true); return; }
    if (!r.data.entradas.length) { mensaje('Este fichero no tiene versiones anteriores todavía.'); return; }
    let elegida = null, pedido = 0;
    const dif = el('div', { class: 'hist-dif', tabindex: '0', 'aria-label': 'Diferencias' });
    const lista = el('div', { class: 'hist-lista' });
    const ver = async (e, boton) => {
      const n = ++pedido;
      elegida = null;
      lista.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', b === boton ? 'true' : 'false'));
      const v = await api('GET', '/api/historial_ver' + ruta + '&id=' + encodeURIComponent(e.id));
      if (n !== pedido) return;   // ya se ha elegido otra
      errorDialogo(v.ok ? '' : errTxt(v));
      if (!v.ok) { dif.textContent = ''; return; }
      elegida = { ...e, texto: v.data.texto };
      pintarDiferencias(dif, v.data);
    };
    for (const e of r.data.entradas) {
      const b = el('button', { type: 'button', 'aria-pressed': 'false', title: e.texto }, el('span', { class: 'ini-txt' },
        el('b', { text: e.texto }), el('small', { text: cuando(e.fecha) })));
      b.addEventListener('click', () => ver(e, b));
      lista.append(b);
    }
    const p = dialogo('Historial de ' + path, el('div', null,
      el('p', { class: 'ayuda', text: '− estaba en la versión elegida · + está ahora. Restaurar cambia solo este fichero, guarda antes una copia del actual y se puede deshacer con Ctrl+Z.' }),
      el('div', { class: 'hist' }, lista, dif)), [
      { texto: 'Cerrar', valor: 'no' },
      { texto: 'Restaurar esta versión', valor: 'si', cls: 'primario', alPulsar: async () => {
        if (!elegida) { errorDialogo('Elige una versión.'); return false; }
        const c = await api('POST', '/api/copia', { path });
        if (!c.ok) { errorDialogo('No se restaura, porque no se pudo copiar el texto actual: ' + errTxt(c)); return false; }
        return true;
      } }], true);
    ver(r.data.entradas[0], lista.firstChild);
    if ((await p) !== 'si' || state.path !== path) return;
    if (cm.getOption('readOnly')) { mensaje('Este fichero es de solo lectura: conviértelo antes a UTF-8.', true); return; }
    const pos = cm.getCursor();
    cm.replaceRange(elegida.texto, { line: 0, ch: 0 }, { line: cm.lastLine(), ch: cm.getLine(cm.lastLine()).length });
    cm.setCursor(pos);
    if (!state.dirty || await guardar()) mensaje('Restaurada la versión del ' + cuando(elegida.fecha) + '. Ctrl+Z la deshace.');
  }
  $('btn-historial').addEventListener('click', dialogoHistorial);

  // Tras un cambio en disco hecho por la propia app: el fichero abierto se relee sin avisos
  async function trasEstructura(cambiados) {
    if (state.path && cambiados.includes(state.path)) await recargarDelDisco();
    await cargarArbol();
    refrescarCompletions(); programarTodos(); programarEsquemaProyecto(); refrescarMeta();
  }
  async function dialogoNuevo() {
    if (!(await guardarSiSucio())) return;
    const ap = el('input', { type: 'checkbox' }), inc = el('input', { type: 'checkbox' });
    inc.checked = true;
    const cuerpo = state.tesis
      ? el('div', null, campo('n-titulo', 'Título', 'Título del capítulo'), el('label', { class: 'campo fila' }, ap, 'Es un apéndice'),
        el('p', { class: 'ayuda', text: 'Se crea al final, con el número o la letra siguiente, y se añade a ' + state.principal + '.' }))
      : el('div', null, campo('n-ruta', 'Nombre (con / para ponerlo en una carpeta)', 'secciones/metodo'),
        el('label', { class: 'campo fila' }, inc, 'Incluirlo al final de ' + state.principal));
    let creado = null;
    await dialogo(state.tesis ? 'Nuevo capítulo' : 'Nuevo fichero', cuerpo, [{ texto: 'Cancelar', valor: 'no' },
      { texto: 'Crear', valor: 'si', cls: 'primario', alPulsar: async () => {
        const r = await api('POST', '/api/fichero_nuevo', state.tesis
          ? { titulo: $('n-titulo').value, apendice: ap.checked } : { ruta: $('n-ruta').value, incluir: inc.checked });
        if (!r.ok) { errorDialogo(errTxt(r)); return false; }
        creado = r.data.path;
        return true;
      } }]);
    if (!creado) return;
    await trasEstructura([state.principal]);
    await openFile(creado);
    cm.setCursor({ line: cm.lastLine(), ch: 0 });
  }
  async function dialogoRenombrar(path) {
    if (!path || !(await guardarSiSucio())) return;
    const inp = campo('r-nombre', 'Nombre nuevo', '');
    inp.querySelector('input').value = path.split('/').pop().replace(/\.tex$/i, '');
    let hecho = null;
    await dialogo('Cambiar el nombre de ' + path, el('div', null, inp,
      el('p', { class: 'ayuda', text: 'Cambia el fichero y las órdenes \\include e \\input que lo usan. El título del capítulo no cambia.' })), [
      { texto: 'Cancelar', valor: 'no' },
      { texto: 'Cambiar nombre', valor: 'si', cls: 'primario', alPulsar: async () => {
        const r = await api('POST', '/api/renombrar', { path, nuevo: $('r-nombre').value });
        if (!r.ok) { errorDialogo(errTxt(r)); return false; }
        hecho = r.data;
        return true;
      } }]);
    if (!hecho) return;
    const pestanas = [...abiertos];
    abiertos.clear();
    for (const [k, v] of pestanas) abiertos.set(k === path ? hecho.path : k, v);
    if (state.path === path) {
      state.path = hecho.path;
      $('nombre-fichero').textContent = $('estado-fichero').textContent = hecho.path;
      actualizarBotonSolo();
    }
    // El diagnóstico de referencias ya no debe ver el fichero viejo como «otro fichero» con los mismos labels
    const ld = state.completions.labels_donde;
    if (ld) for (const k of Object.keys(ld)) ld[k] = ld[k].map((f) => (normPath(f) === normPath(path) ? hecho.path : f));
    programarDiag(0);
    // Los problemas ya calculados pasan a apuntar al nombre nuevo (PROB.i no cambia)
    let cambio = false;
    const apuntar = (o) => {
      if (!o || typeof o !== 'object') return;
      const f = o.fichero !== undefined ? o.fichero : o.file;
      if (f && normPath(f) === normPath(path)) { o.fichero = hecho.path; cambio = true; }
    };
    for (const p of PROB.lista) apuntar(p);
    const lb = state.lastBuild;
    if (lb) for (const k of ['errores', 'citas_indefinidas', 'refs_indefinidas']) if (Array.isArray(lb[k])) lb[k].forEach(apuntar);
    if (state.lastRefs && Array.isArray(state.lastRefs.problemas)) state.lastRefs.problemas.forEach(apuntar);
    if (state.lastEntrega) for (const k of ['bloqueantes', 'revisar', 'informacion']) state.lastEntrega[k].forEach(apuntar);
    if (cambio) pintarLista();
    pintarAbiertos(); programarSesion();
    await trasEstructura(hecho.cambiados.map((c) => (c === path ? hecho.path : c)));
    mensaje('Ahora se llama ' + hecho.path + (hecho.cambiados.length ? '. Actualizado: ' + hecho.cambiados.join(', ') : ''));
  }
  // --- Renombrar una label, una cita o una sigla en todo el proyecto (Mayús+F2)
  const NOMBRE_CLAVE = { etiqueta: 'label', cita: 'cita', sigla: 'sigla' };
  function nombreClaveInvalido(nuevo, viejo, tipo) {
    if (!nuevo) return '';
    if (/\s/.test(nuevo)) return 'El nombre nuevo no puede tener espacios.';
    const malos = [...',{}#%\\[]='].filter((c) => nuevo.includes(c));
    if (malos.length) return 'El nombre nuevo no puede contener ' + malos.join(' ');
    if (nuevo === viejo) return 'El nombre nuevo es igual al actual.';
    if (tipo === 'cita' && nuevo === '*') return 'El nombre nuevo no puede ser *.';
    return '';
  }
  // Una línea de la vista previa: el trozo de texto con la clave tachada y, si hay nombre nuevo, la clave nueva
  function filaRenombrado(it, nuevo) {
    const pts = Array.from(it.texto), a = it.col - 1 - it.desde, b = a + it.len;
    const dentro = a >= 0 && b <= pts.length;
    const cuerpo = dentro
      ? [(it.desde ? '…' : '') + pts.slice(0, a).join('').replace(/^\s+/, ''), el('del', { text: pts.slice(a, b).join('') }),
        nuevo ? el('ins', { text: nuevo }) : null, pts.slice(b).join('') + (it.recortado ? '…' : '')]
      : [it.texto];
    return el('div', { class: 'rn-fila' }, el('span', { class: 'nav-n', text: String(it.linea) }),
      el('span', null, ...cuerpo, it.comentario ? el('span', { class: 'rn-com', text: ' (comentario)' }) : null));
  }
  async function dialogoRenombrarClave() {
    if (!$('modal-fondo').hidden) return;
    const d = state.path && /\.tex$/i.test(state.path) ? claveEn(cm.getCursor(), TIPOS_RENOMBRAR) : null;
    if (!d) { mensaje('Pon el cursor en una clave: un \\label, una referencia, una cita o una sigla.', true); return; }
    if (!(await guardarSiSucio())) { mensaje('No se ha hecho nada: no se pudo guardar el documento abierto.', true); return; }
    const { tipo, clave: viejo } = d;
    const V = { puede: false, seq: 0, datos: null, usado: null, timer: null, hecho: null };   // usado: el nombre con que se calculó la vista previa
    const inp = el('input', { type: 'text', id: 'rn-nuevo', autocomplete: 'off', spellcheck: 'false', 'aria-describedby': 'rn-aviso', value: viejo });
    const aviso = el('div', { id: 'rn-aviso', class: 'rn-aviso', role: 'status', 'aria-live': 'polite' });
    const sinBib = el('input', { type: 'checkbox', id: 'rn-sinbib' });
    const filaBib = el('label', { class: 'rn-sinbib', hidden: true }, sinBib, ' La clave nueva no está en ningún .bib: renombrar igualmente');
    const sinFusion = el('input', { type: 'checkbox', id: 'rn-fusion' });
    const filaFusion = el('label', { class: 'rn-sinbib', hidden: true }, sinFusion,
      ' La clave nueva ya existe en la bibliografía: se fundirían dos referencias distintas. Renombrar igualmente');
    const resid = el('div', { class: 'rn-resid', hidden: true });
    const lista = el('div', { class: 'rn-lista', role: 'region', 'aria-label': 'Apariciones', tabindex: '0' });
    const cuerpo = el('div', null,
      el('p', null, 'Tipo: ', el('strong', { text: NOMBRE_CLAVE[tipo] }), ' · Nombre actual: ', el('code', { text: viejo })),
      el('label', { class: 'campo', for: 'rn-nuevo' }, 'Nombre nuevo', inp), aviso, filaBib, filaFusion, lista, resid,
      el('p', { class: 'ayuda', text: 'Solo se cambian las referencias que el editor reconoce (\\ref, \\cref, \\cite, \\gls…); las que usan una macro propia, como \\figref{x}, no, y el diagnóstico las subrayará después. '
        + 'Renombrar y reemplazar comparten un solo «Deshacer»: una operación nueva quita la posibilidad de deshacer la anterior.' }));
    const ok = () => $('modal-botones').querySelector('.primario');
    const nuevoValido = () => inp.value && !nombreClaveInvalido(inp.value, viejo, tipo);
    function pintar() {
      const D = V.datos, nuevo = V.usado !== null && V.usado === inp.value ? V.usado : '';
      const aps = D ? D.apariciones : [], fich = D ? D.ficheros : 0, msgs = [];
      const invalido = nombreClaveInvalido(inp.value, viejo, tipo);
      if (invalido) msgs.push(invalido);
      if (D && D.conflicto && nuevo) msgs.push(D.conflicto);
      if (D && D.no_utf8 && D.no_utf8.length) msgs.push('No se puede renombrar en ' + D.no_utf8.join(', ') + ': no está en UTF-8. Ábrelo en el editor y conviértelo antes.');
      if (D && !aps.length) msgs.push('No hay apariciones de «' + viejo + '» que renombrar.');
      aviso.textContent = msgs.join(' ');
      filaBib.hidden = !(D && D.aviso_bib && nuevo);
      filaFusion.hidden = !(D && D.aviso_fusion && nuevo);
      resid.textContent = ''; resid.hidden = !(D && D.residuales && D.residuales.length);
      if (!resid.hidden) {
        resid.append(el('p', { class: 'rn-resid-t', text: 'Posibles usos no reconocidos (revísalos a mano):' }),
          ...D.residuales.map((it) => el('div', { class: 'rn-fila' }, el('span', { class: 'nav-n', text: String(it.linea) }),
            el('span', { text: it.fichero + ': ' + it.texto.trim() }))));
      }
      lista.textContent = '';
      const grupos = grupoPorFichero(aps);
      for (const [f, its] of grupos) {
        lista.append(el('details', { class: 'nav-grupo', open: true }, el('summary', { text: f + ' (' + its.length + ')' }), its.map((it) => filaRenombrado(it, nuevo))));
      }
      const b = ok();
      if (!b) return;
      b.textContent = aps.length ? 'Renombrar ' + plural(aps.length, 'aparición', 'apariciones') + ' en ' + plural(fich, 'fichero', 'ficheros') : 'Renombrar';
      // aria-disabled y no disabled: con un botón desactivado, Esc no cerraría el diálogo
      V.puede = !!(D && aps.length && nuevo && !D.conflicto && !(D.no_utf8 || []).length && (!D.aviso_bib || sinBib.checked) && (!D.aviso_fusion || sinFusion.checked) && !REEM.ocupado);
      b.setAttribute('aria-disabled', V.puede ? 'false' : 'true'); b.classList.toggle('inactivo', !V.puede);
    }
    async function cargar() {
      const mia = ++V.seq, nuevo = nuevoValido() ? inp.value : null;
      const r = await api('POST', '/api/renombrar_clave_previa', { tipo, viejo, ...(nuevo === null ? {} : { nuevo }) }, T_FICHERO);
      if (mia !== V.seq) return;
      if (!r.ok) { V.datos = null; V.usado = null; pintar(); aviso.textContent = errTxt(r); return; }
      V.datos = r.data; V.usado = nuevo; pintar();
    }
    inp.addEventListener('input', () => {
      V.seq++; V.usado = null; sinBib.checked = false; sinFusion.checked = false; pintar();   // las confirmaciones eran de otro nombre; el botón espera a la vista previa del nombre actual
      clearTimeout(V.timer);
      V.timer = setTimeout(cargar, 250);
    });
    sinBib.addEventListener('change', pintar); sinFusion.addEventListener('change', pintar);
    const p = dialogo('Renombrar ' + NOMBRE_CLAVE[tipo] + ' «' + viejo + '»', cuerpo, [
      { texto: 'Cancelar', valor: 'no' },
      { texto: 'Renombrar', valor: 'si', cls: 'primario', alPulsar: async () => {
        const D = V.datos;
        if (!V.puede || !D || !nuevoValido() || V.usado !== inp.value) return false;
        const pedido = { tipo, viejo, nuevo: inp.value, confirmar_sin_bib: sinBib.checked, confirmar_fusion: sinFusion.checked,
          esperado: D.apariciones.map((a) => ({ fichero: a.fichero, linea: a.linea, col: a.col, len: a.len, comentario: a.comentario })) };
        const r = await operarEnProyecto(() => api('POST', '/api/renombrar_clave', pedido, 60000), (x) => x.cambiados.map((c) => c.fichero), errorDialogo);
        if (!r) { setTimeout(pintar, 0); return false; }
        V.hecho = { ...r.data, nuevo: pedido.nuevo };
        return true;
      } }], true);
    inp.select();
    pintar();
    cargar();
    await p;
    clearTimeout(V.timer); V.seq++;
    const h = V.hecho;
    if (!h) return;
    const total = h.cambiados.reduce((s, x) => s + x.n, 0);
    if (h.deshacer_id) { REEM.ultimo = h.deshacer_id; REEM.ultimoTipo = h.tipo || 'renombrar'; }
    const nota = (total ? '«' + viejo + '» ahora es «' + h.nuevo + '»: ' + plural(total, 'aparición', 'apariciones') + ' en ' + plural(h.cambiados.length, 'fichero', 'ficheros')
      : 'No se ha renombrado nada') + resumenSaltados(h.saltados);
    mensaje(nota, !total || h.saltados.length > 0);
    abrirPanel('arbol'); mostrarLTab('buscar', true);   // el botón «Deshacer el renombrado» está en este panel
    actualizarSeleccion();
    if ($('buscar-q').value) await buscarTesis(false, nota); else $('buscar-estado').textContent = nota;
    $('buscar-estado').title = h.saltados.map((s) => s.fichero + ':' + s.linea + ' ' + s.motivo).join('\n');
    if (h.saltados.length) {   // renombrar a medias deja referencias rotas: no puede pasar desapercibido
      await dialogo('Renombrado incompleto', el('div', null,
        el('p', { text: 'No se han cambiado ' + plural(h.saltados.length, 'aparición', 'apariciones') + ' de «' + viejo + '». Las referencias que quedan con el nombre viejo darán error al compilar. '
          + 'Puedes deshacer el renombrado desde el panel Buscar, o repetirlo.' }),
        el('ul', null, h.saltados.map((s) => el('li', { text: s.fichero + ':' + s.linea + ' — ' + s.motivo })))), [{ texto: 'Entendido', valor: true, cls: 'primario' }]);
    }
  }
  // Motor del documento principal: misma regla que motor() de tools/build.py (LuaLaTeX por defecto)
  async function motorDelProyecto() {
    try {
      const r = await api('GET', '/api/file?path=' + encodeURIComponent(state.principal), undefined, T_FICHERO);
      if (r.ok) {
        const m = /^%\s*!TEX\s+(?:TS-)?program\s*=\s*(pdflatex|xelatex|lualatex)\s*$/im.exec(String(r.data.text || '').slice(0, 2000));
        if (m) return { lualatex: 'LuaLaTeX', xelatex: 'XeLaTeX', pdflatex: 'pdfLaTeX' }[m[1].toLowerCase()];
      }
    } catch { /* sin lectura: LuaLaTeX */ }
    return 'LuaLaTeX';
  }
  const otroMotor = (m) => (m === 'pdfLaTeX' ? 'LuaLaTeX' : 'pdfLaTeX');
  async function pintarMotor() {
    const m = await motorDelProyecto(), t = 'Se compila con ' + m + '. Pulsa para cambiar a ' + otroMotor(m);
    $('motor-txt').textContent = m;
    $('btn-motor').title = t; $('btn-motor').setAttribute('aria-label', t);
  }
  // Cambia de motor, adapta el preámbulo y compila de cero. Si no compila, todo vuelve a como estaba
  // El editor se bloquea mientras el servidor reescribe el preámbulo: lo tecleado entonces se perdería al recargarlo
  async function pedirMotor(cuerpo) {
    if (state.abriendo || !(await guardarSiSucio())) return null;
    state.abriendo = true; actualizarBloqueo(); ocupadoBuild(true);
    try {
      const r = await api('POST', '/api/motor', cuerpo);
      if (r.ok) await trasEstructura(r.data.cambiados);
      return r;
    } finally { state.abriendo = false; actualizarBloqueo(); ocupadoBuild(false); }
  }
  async function cambiarMotor() {
    const antes = await motorDelProyecto(), nuevo = otroMotor(antes);
    const r = await pedirMotor({ motor: nuevo.toLowerCase() });
    if (!r) return;
    if (!r.ok) { await dialogo('Sigue en ' + antes, el('p', { text: errTxt(r) }), [{ texto: 'Cerrar', valor: 'si', cls: 'primario' }]); return; }
    await pintarMotor();
    const previo = state.lastBuild;
    if (await compilar(false, true)) { mensaje('Ahora se compila con ' + nuevo); return; }
    const fallo = state.lastBuild;
    if (fallo === previo || fallo.ok) return;   // cancelada o sin resultado: el motor elegido se queda
    const d = await pedirMotor({ deshacer: true });
    if (!d || !d.ok || !d.data.cambiados.length) { mensaje('No compila con ' + nuevo + '. Pulsa el botón para volver a ' + antes, true); return; }
    await pintarMotor();
    const bien = await compilar(false, true);
    const e = (fallo.errores || [])[0];
    await dialogo('Sigue en ' + antes, el('div', null,
      el('p', { text: bien ? 'El documento no compila con ' + nuevo + ', así que se ha dejado como estaba.'
        : 'El documento tiene errores con los dos motores. Corrígelos antes de cambiar.' }),
      e && el('p', { class: 'ayuda', text: 'Con ' + nuevo + ': ' + (e.fichero ? e.fichero + (e.linea ? ':' + e.linea : '') + ' ' : '') + e.mensaje })),
    [{ texto: 'Cerrar', valor: 'si', cls: 'primario' }]);
  }
  $('btn-motor').addEventListener('click', cambiarMotor);
  // Para los dos ZIP que se suben a Overleaf: «Descargar LaTeX» y la copia de seguridad
  function pasosOverleaf(motor) {
    return el('ol', null, [
      'En Overleaf, crea un proyecto con «Upload Project» y elige el ZIP.',
      'En los ajustes del proyecto, pon «Compiler» en ' + motor + '.' + (motor !== 'pdfLaTeX' ? ' Overleaf usa pdfLaTeX si no lo cambias.' : ''),
      state.principal !== 'main.tex' && 'Elige ' + state.principal + ' como «Main document».',
    ].filter(Boolean).map((t) => el('li', { text: t })));
  }
  function avisosOverleaf(avisos) {
    return avisos.length ? el('div', { class: 'caja-aviso' }, el('b', { text: 'Puede que Overleaf no acepte este ZIP' }),
      avisos.map((a) => el('div', null, el('p', { text: a.texto + ' Los más grandes:' }),
        el('ul', null, a.ficheros.map((f) => el('li', { text: f.ruta + ' (' + tamanoLegible(f.bytes) + ')' })))))) : null;
  }
  $('btn-zip').addEventListener('click', async () => {
    const btn = $('btn-zip');
    let cuerpo;
    btn.disabled = true;   // mientras se genera el ZIP
    try {
      if (!(await guardarSiSucio())) return;
      const f = await fetch('/api/zip', { headers: cabeceras() }).catch(() => null);
      if (!f || !f.ok) { mensaje('No se pudo crear el ZIP: ' + (f ? (await f.json().catch(() => ({}))).error || f.status : 'sin conexión'), true); return; }
      const url = URL.createObjectURL(await f.blob());
      el('a', { href: url, download: state.nombre + '.zip' }).click();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
      mensaje('ZIP descargado');
      const motor = await motorDelProyecto();
      cuerpo = el('div', null,
        el('p', { text: state.nombre + '.zip contiene los textos, las figuras y la bibliografía del proyecto.' }),
        avisosOverleaf(JSON.parse(f.headers.get('X-Avisos') || '[]')),
        pasosOverleaf(motor),
        el('p', { class: 'ayuda', text: 'En otro editor LaTeX, descomprime el ZIP y compila ' + state.principal + ' con ' + motor + '. Es una copia: lo que cambies fuera no vuelve a esta app.' }));
    } finally {
      btn.disabled = false;
      if (document.activeElement === document.body) btn.focus();   // al desactivarlo perdió el foco: así vuelve a él al cerrar el diálogo
    }
    // 'Cerrar' está en SALIDAS: así Esc cierra el diálogo
    await dialogo('Proyecto descargado', cuerpo, [{ texto: 'Cerrar', valor: 'si', cls: 'primario' }]);
  });

  // --- Copia de seguridad: dos ZIP en la carpeta que elige el usuario
  // -> true si hay carpeta nueva
  async function elegirCarpetaCopias(titulo, texto) {
    let elegida = false;
    await dialogo(titulo, el('p', { text: texto }), [{ texto: 'Cancelar', valor: 'no' },
      { texto: 'Elegir carpeta…', valor: 'si', cls: 'primario', alPulsar: async () => {
        errorDialogo('');
        let r = await api('POST', '/api/elegir_carpeta');
        if (r.ok && !r.data.ruta) return true;   // ha cerrado la ventana sin elegir: no se hace nada
        if (r.ok) r = await api('POST', '/api/copia_carpeta', { ruta: r.data.ruta });
        if (!r.ok) { errorDialogo(errTxt(r)); return false; }
        elegida = true;
        return true;
      } }]);
    return elegida;
  }
  // El editor se bloquea durante la copia: un guardado esperaría a que terminase
  async function pedirCopia() {
    const btn = $('btn-copia'), txt = btn.querySelector('span');
    if (state.abriendo || !(await guardarSiSucio())) return null;
    if (state.abriendo) return null;
    state.abriendo = true; actualizarBloqueo(); ocupadoBuild(true);
    btn.disabled = true; txt.textContent = 'Copiando…';
    mensaje('Haciendo la copia de seguridad…');
    try {
      return await api('POST', '/api/copia_seguridad', {});
    } finally {
      state.abriendo = false; actualizarBloqueo(); ocupadoBuild(false);
      btn.disabled = false; txt.textContent = 'Copia de seguridad';
      mensaje('');
      if (document.activeElement === document.body) btn.focus();
    }
  }
  async function copiaSeguridad() {
    let r = await pedirCopia();
    while (r && !r.ok && r.data.elegir_carpeta) {
      if (!(await elegirCarpetaCopias('Carpeta de las copias de seguridad', errTxt(r)
        + ' Lo mejor es otro disco: una memoria USB, un disco externo o una unidad de red.'))) return;
      r = await pedirCopia();
    }
    if (!r) return;
    if (!r.ok) { await dialogo('No hay copia de seguridad', el('p', { text: errTxt(r) }), [{ texto: 'Cerrar', valor: 'si', cls: 'primario' }]); return; }
    const d = r.data, motor = await motorDelProyecto();
    const fich = (titulo, f) => el('div', { class: 'copia-fich' }, el('b', { text: titulo }), el('code', { text: f.ruta }),
      el('span', { class: 'ayuda', text: tamanoLegible(f.bytes) + ' · ' + f.ficheros + (f.ficheros === 1 ? ' fichero' : ' ficheros') }));
    const que = await dialogo('Copia de seguridad hecha', el('div', null,
      d.misma_unidad && el('div', { class: 'caja-aviso', text: 'La copia está en la misma unidad que el proyecto: no te protege si falla el disco. Cambia la carpeta a otro disco.' }),
      d.enlaces.length > 0 && el('div', { class: 'caja-aviso', text: 'No se ha copiado el contenido de estos enlaces a otras carpetas o ficheros: ' + d.enlaces.join(', ') }),
      fich('Proyecto LaTeX: es el que se sube a Overleaf', d.principal),
      d.extra && fich('Lo demás: historial de versiones, ficheros ocultos y auxiliares', d.extra),
      avisosOverleaf(d.avisos),
      el('b', { text: 'Para llevarlo a Overleaf' }), pasosOverleaf(motor),
      el('b', { text: 'Para restaurar el proyecto' }),
      el('p', { text: d.extra ? 'Extrae los dos ZIP en la misma carpeta, vacía, y ábrela desde la pantalla de proyectos.'
        : 'Extrae el ZIP en una carpeta vacía y ábrela desde la pantalla de proyectos.' }),
      el('p', { class: 'ayuda', text: 'No se copian la carpeta build, que se genera al compilar, ni las cachés.' })),
    [{ texto: 'Cambiar carpeta', valor: 'cambiar' }, { texto: 'Cerrar', valor: 'si', cls: 'primario' }]);
    if (que !== 'cambiar' || !(await elegirCarpetaCopias('Cambiar la carpeta de las copias', 'Las copias ya hechas se quedan donde están.'))) return;
    const otra = await dialogo('Carpeta cambiada', el('p', { text: 'Las próximas copias se guardarán en la carpeta nueva.' }),
      [{ texto: 'Cerrar', valor: false }, { texto: 'Hacer una copia ahora', valor: true, cls: 'primario' }]);
    if (otra) copiaSeguridad();
  }
  $('btn-copia').addEventListener('click', copiaSeguridad);

  /* Actualizar la aplicación desde GitHub: comprueba, enseña las novedades y pide permiso. No reinicia nada */
  let actualizando = false;
  async function actualizarApp() {
    if (actualizando) return;
    const btns = [$('btn-actualizar'), $('btn-actualizar-ini')];   // cabecera y pantalla de proyectos
    const poner = (t, nueva) => btns.forEach((b) => { b.querySelector('span').textContent = t; b.classList.toggle('primario', !!nueva); });
    const bloquear = (x) => btns.forEach((b) => { b.disabled = x; });
    const cerrar = [{ texto: 'Cerrar', valor: false, cls: 'primario' }];
    actualizando = true; bloquear(true); poner('Buscando…');
    let r;
    try { r = await api('GET', '/api/actualizar_estado', undefined, 120000); }
    finally { bloquear(false); }
    try {
      if (!r.ok) { poner('Actualizar'); await dialogo('No se pudo comprobar', el('p', { text: errTxt(r) }), cerrar); return; }
      const e = r.data;
      if (e.estado === 'al_dia') { poner('Al día'); await dialogo('La aplicación está al día', el('p', { text: 'Versión ' + e.version_local + '. No hay nada que instalar.' }), cerrar); poner('Actualizar'); return; }
      if (e.estado !== 'nueva') { poner('Actualizar'); await dialogo('No se puede actualizar desde aquí', el('p', { text: e.mensaje || errTxt(r) }), cerrar); return; }
      poner('Hay versión nueva', true);
      const lista = el('ul', null, ...e.novedades.map((n) => el('li', { text: n })));
      const bloqueado = e.cambios_locales.length > 0;
      const ok = await dialogo('Hay una versión nueva', el('div', null,
        el('p', { text: e.commits + (e.commits === 1 ? ' cambio' : ' cambios') + ' en GitHub (' + e.version_local + ' → ' + e.version_remota + ').' }),
        lista,
        e.requiere_instalar.length > 0 && el('div', { class: 'caja-aviso', text: 'Esta versión cambia ' + e.requiere_instalar.join(', ') + ': después de actualizar, ejecuta instalar.cmd otra vez.' }),
        bloqueado && el('div', { class: 'caja-aviso', text: 'No se puede actualizar: hay ficheros de la aplicación modificados (' + e.cambios_locales.slice(0, 6).join(', ') + '). Guárdalos con git o descártalos.' }),
        el('p', { class: 'ayuda', text: 'Tus proyectos y tu configuración no cambian. Al terminar tendrás que cerrar abrir.cmd y volver a abrirlo.' })),
      bloqueado ? cerrar : [{ texto: 'Ahora no', valor: false }, { texto: 'Actualizar', valor: true, cls: 'primario' }]);
      if (!ok || bloqueado) return;
      bloquear(true); poner('Instalando…');
      const a = await api('POST', '/api/actualizar_aplicar', {}, 120000);
      bloquear(false);
      if (!a.ok) { poner('Actualizar'); await dialogo('No se ha actualizado', el('p', { text: errTxt(a) }), cerrar); return; }
      poner('Reinicia para usarla', true);
      await dialogo('Actualización instalada', el('div', null,
        el('p', { text: 'Ya tienes la versión ' + a.data.version_local + '. Para usarla: cierra la ventana negra de abrir.cmd (Ctrl+C), vuelve a abrir abrir.cmd y recarga esta página.' }),
        a.data.requiere_instalar.length > 0 && el('div', { class: 'caja-aviso', text: 'Cambió ' + a.data.requiere_instalar.join(', ') + ': ejecuta también instalar.cmd antes de abrir la aplicación.' })), cerrar);
    } finally { actualizando = false; bloquear(false); }
  }
  $('btn-actualizar').addEventListener('click', actualizarApp);
  $('btn-actualizar-ini').addEventListener('click', actualizarApp);

  /* Diagnóstico del entorno: qué programas hay y cuáles faltan, con el arreglo de cada uno. Solo lee; no instala nada */
  const DIAG_ETQ = { ok: 'Correcto', aviso: 'Aviso', error: 'Error' };
  const DIAG_ICONO = { ok: 'i-check', aviso: 'i-alerta', error: 'i-cerrar' };
  // «`orden`» en el texto del arreglo se pinta como código
  const conCodigo = (t) => String(t).split('`').map((x, i) => (i % 2 ? el('code', { text: x }) : x));
  function informeDiagnostico(cs) {
    const lineas = ['Diagnóstico del entorno · Editor LaTeX', new Date().toLocaleString('es-ES') + (PROYECTO ? ' · con proyecto abierto' : ' · sin proyecto abierto'), ''];
    for (const c of cs) {
      lineas.push('[' + DIAG_ETQ[c.estado].toUpperCase() + '] ' + c.nombre + ': ' + c.detalle);
      if (c.arreglo) lineas.push('    Cómo arreglarlo: ' + c.arreglo);
    }
    return lineas.join('\n');
  }
  async function diagnosticoEntorno() {
    const lista = el('div', { class: 'diag', role: 'list', 'aria-label': 'Comprobaciones del entorno' }, el('p', { class: 'ayuda', text: 'Comprobando…' }));
    const nota = el('p', { class: 'ayuda', role: 'status' });
    let informe = '';
    const cancelar = new AbortController();   // al cerrar el diálogo no se sigue esperando
    const p = dialogo('Diagnóstico del entorno', el('div', null, lista, nota), [
      {
        texto: 'Copiar informe', valor: 'copiar',
        alPulsar: async () => {
          if (!informe) nota.textContent = 'Todavía se está comprobando.';
          else nota.textContent = (await copiarTexto(informe)) ? 'Informe copiado al portapapeles.' : 'No se pudo copiar al portapapeles.';
          return false;
        },
      },
      { texto: 'Cerrar', valor: null, cls: 'primario' },
    ]).then((v) => { cancelar.abort(); return v; });
    const r = await api('GET', '/api/diagnostico', undefined, 60000, cancelar.signal);
    if (cancelar.signal.aborted) return;
    lista.textContent = '';
    if (!r.ok) lista.append(el('div', { class: 'caja-aviso', text: 'No se pudo hacer el diagnóstico: ' + errTxt(r) }));
    else {
      const cs = r.data.comprobaciones || [];
      informe = informeDiagnostico(cs);
      const malos = cs.filter((c) => c.estado === 'error').length, avisos = cs.filter((c) => c.estado === 'aviso').length;
      lista.append(el('p', { class: 'diag-resumen', text: malos || avisos
        ? (malos ? malos + (malos === 1 ? ' error' : ' errores') : '') + (malos && avisos ? ' y ' : '') + (avisos ? avisos + (avisos === 1 ? ' aviso' : ' avisos') : '') + '.'
        : 'Todo en orden.' }));
      for (const c of cs) {
        lista.append(el('div', { class: 'diag-fila ' + c.estado, role: 'listitem' },
          el('span', { class: 'diag-ic', title: DIAG_ETQ[c.estado] }, icono(DIAG_ICONO[c.estado])),
          el('div', { class: 'diag-txt' },
            el('div', { class: 'diag-nombre' }, el('strong', { text: c.nombre }), el('span', { class: 'diag-estado', text: DIAG_ETQ[c.estado] })),
            el('div', { class: 'diag-detalle', text: c.detalle }),
            c.arreglo && el('div', { class: 'diag-arreglo' }, el('b', { text: 'Cómo arreglarlo: ' }), conCodigo(c.arreglo)),
            c.id === 'miktex_auto' && c.estado === 'aviso' && el('button', { type: 'button', onclick: async (ev) => {
              const b = ev.currentTarget, fila = b.closest('.diag-fila');
              b.disabled = true;
              const res = await arreglarMiktex();
              b.disabled = false;
              if (!res) return;
              nota.textContent = res.mensaje;
              if (res.ok && res.fila) {
                fila.className = 'diag-fila ok';
                fila.querySelector('.diag-estado').textContent = DIAG_ETQ.ok;
                fila.querySelector('.diag-ic').replaceChildren(icono(DIAG_ICONO.ok));
                fila.querySelector('.diag-detalle').textContent = res.fila.detalle;
                fila.querySelector('.diag-arreglo').remove();
                b.remove();
              }
            } }, 'Arreglar…'))));
      }
    }
    await p;
  }
  $('btn-diagnostico-ini').addEventListener('click', diagnosticoEntorno);

  /* ===================== 12b. Interfaz: tema, paneles, separadores, barra de estado ===================== */
  // Tema claro/oscuro: el atributo ya lo puso el script inline de <head>
  // El icono muestra el tema al que se cambiará
  function pintarIconoTema() {
    $('icono-tema').setAttribute('href', document.documentElement.getAttribute('data-tema') === 'oscuro' ? '#i-sol' : '#i-luna');
  }
  // t: 'sistema' (el del sistema operativo), 'claro' u 'oscuro'. localStorage es solo la copia que lee <head> antes de pintar
  function aplicarTema(t) {
    const real = t === 'claro' || t === 'oscuro' ? t
      : (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'oscuro' : 'claro');
    const antes = document.documentElement.getAttribute('data-tema');
    document.documentElement.setAttribute('data-tema', real);
    try {
      if (t === 'claro' || t === 'oscuro') localStorage.setItem('editor_tema', t); else localStorage.removeItem('editor_tema');
    } catch (e) { /* sin almacenamiento */ }
    pintarIconoTema();
    if (antes !== real) cm.refresh();
  }
  function iniciarTema() {
    pintarIconoTema();
    $('btn-tema').addEventListener('click', () => {
      AJ.tema = document.documentElement.getAttribute('data-tema') === 'oscuro' ? 'claro' : 'oscuro';
      aplicarTema(AJ.tema);
      guardarAjustes({ tema: AJ.tema });
    });
  }

  // Panel derecho con pestañas PDF / Compilación
  function mostrarPanel(nombre) {
    document.querySelectorAll('.ptabs button').forEach((b) => {
      const act = b.dataset.panel === nombre;
      b.classList.toggle('activa', act);
      b.setAttribute('aria-selected', act ? 'true' : 'false');
      b.tabIndex = act ? 0 : -1;
    });
    for (const n of ['pdf', 'build', 'chat']) $('panel-' + n).hidden = n !== nombre;
    if (nombre === 'chat' && PROYECTO && !CHAT.pedido) cargarChat();
  }
  function iniciarPestanasPanel() {
    document.querySelectorAll('.ptabs button').forEach((b) =>
      b.addEventListener('click', () => mostrarPanel(b.dataset.panel)));
    flechasTabs(document.querySelector('.ptabs'), (b) => { mostrarPanel(b.dataset.panel); b.focus(); });
    mostrarPanel('pdf');   // fija el tabindex móvil
  }
  // Insignia con el número de problemas de la última compilación
  function actualizarInsignia() {
    const b = state.lastBuild, i = $('ptab-build-n');
    // Con b.ok falso las citas y referencias indefinidas no son fiables: solo cuentan los errores
    const n = b ? contar(b.errores) + (b.errores_de_mas || 0) + (b.ok ? contar(b.citas_indefinidas) + contar(b.refs_indefinidas) : 0) : 0;
    i.hidden = !b;
    i.textContent = n ? String(n) : '';
    if (n) { i.removeAttribute('role'); i.removeAttribute('aria-label'); }
    else { i.append(icono('i-check')); i.setAttribute('role', 'img'); i.setAttribute('aria-label', 'sin problemas'); }
    i.className = 'insignia' + (n ? '' : ' ok');
  }

  // --- Menús desplegables (Insertar, Más acciones)
  const CERRAR_MENUS = [];
  const cerrarMenus = () => CERRAR_MENUS.forEach((f) => f(false));
  function iniciarMenu(boton, menu) {
    const opciones = () => [...menu.querySelectorAll('[role=menuitem],[role=menuitemcheckbox]')].filter((n) => !n.disabled);
    const abierto = () => !menu.hidden;
    function colocar() {
      const r = boton.getBoundingClientRect(), w = menu.offsetWidth, h = menu.offsetHeight;
      menu.style.left = Math.max(8, Math.min(window.innerWidth - w - 8, r.right - w)) + 'px';
      menu.style.top = Math.max(8, Math.min(window.innerHeight - h - 8, r.bottom + 4)) + 'px';
    }
    // devolverFoco: al botón; si el foco estaba dentro del menú, vuelve siempre
    function cerrar(devolverFoco) {
      if (!abierto()) return;
      const dentro = menu.contains(document.activeElement);
      menu.hidden = true;
      boton.setAttribute('aria-expanded', 'false');
      if (devolverFoco || dentro) boton.focus();
    }
    function abrir() {
      if (boton.disabled) return;
      menu.hidden = false;
      boton.setAttribute('aria-expanded', 'true');
      colocar();
      const ops = opciones();
      if (ops.length) ops[0].focus();
    }
    CERRAR_MENUS.push(cerrar);
    boton.addEventListener('click', () => (abierto() ? cerrar(true) : abrir()));
    boton.addEventListener('keydown', (e) => {
      if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
      if (e.key === 'ArrowDown') { e.preventDefault(); if (!abierto()) abrir(); }
      else if (e.key === 'Escape' && abierto()) { e.preventDefault(); e.stopPropagation(); cerrar(true); }
    });
    menu.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); cerrar(true); return; }
      if (e.key === 'Tab') { cerrar(true); return; }   // el Tab sigue desde el botón
      if (e.altKey || e.ctrlKey || e.metaKey) return;
      const ops = opciones(), i = ops.indexOf(document.activeElement), n = ops.length;
      if (!n) return;
      const j = e.key === 'ArrowDown' ? (i + 1) % n : e.key === 'ArrowUp' ? (i - 1 + n) % n
        : e.key === 'Home' ? 0 : e.key === 'End' ? n - 1 : -1;
      if (j >= 0) { e.preventDefault(); ops[j].focus(); }
      else if (e.key === 'Enter' && e.target.type === 'checkbox') { e.preventDefault(); e.target.click(); }   // no cierra el menú
    });
    // La opción pulsada cierra el menú y el foco vuelve al botón antes de que corra su manejador:
    // un diálogo posterior devuelve el foco al botón. Con el menú cerrado (paleta) no hace nada.
    menu.addEventListener('click', (e) => {
      if (!abierto()) return;
      const b = e.target.closest('button');
      if (b && menu.contains(b)) cerrar(true);
    }, true);
    document.addEventListener('mousedown', (e) => { if (abierto() && !menu.contains(e.target) && !boton.contains(e.target)) cerrar(false); });
    window.addEventListener('blur', () => cerrar(false));
    window.addEventListener('resize', () => cerrar(false));
  }
  // Punto de acento en «Más acciones» mientras «Sin imágenes» está activado
  function pintarMas() {
    const on = $('chk-sin-img').checked, t = 'Más acciones' + (on ? ' (sin imágenes activado)' : '');
    $('btn-mas').classList.toggle('con-aviso', on);
    $('btn-mas').title = t;
    $('btn-mas').setAttribute('aria-label', t);
  }
  function iniciarMenus() {
    iniciarMenu($('btn-insertar'), $('menu-insertar'));
    iniciarMenu($('btn-mas'), $('menu-mas'));
    $('chk-sin-img').addEventListener('change', pintarMas);
    pintarMas();
  }

  // --- Plegar paneles (Alt+1 y Alt+2) y modo concentración (Alt+3)
  // Estado en localStorage: {ancho:{arbol,panel}, estrecho:{arbol,panel}}; «estrecho» es una ventana de menos de 1100 px
  const CLAVE_PLEGADO = 'editor_plegado';
  const LADOS = {
    arbol: { clase: 'sin-arbol', aside: 'columna-izq', sep: 'sep-1', boton: 'btn-plegar-izq', icono: 'icono-plegar-izq', nombre: 'izquierdo', atajo: 'Alt+1', cierra: 'i-izq', abre: 'i-der' },
    panel: { clase: 'sin-panel', aside: 'panel-derecho', sep: 'sep-2', boton: 'btn-plegar-der', icono: 'icono-plegar-der', nombre: 'derecho', atajo: 'Alt+2', cierra: 'i-der', abre: 'i-izq' },
  };
  // plegado: lo que se ve ahora (puede llevar despliegues pasajeros, que no se guardan); guardado: lo de localStorage
  const PLEG = { modo: 'ancho', guardado: null, plegado: { arbol: false, panel: false }, aplicar: () => {} };
  const modoAncho = () => (window.innerWidth < 1100 ? 'estrecho' : 'ancho');
  const enConcentracion = () => document.body.classList.contains('concentrado');
  const ocultoLado = (cual) => PLEG.plegado[cual] || enConcentracion();
  function leerPlegado() {
    let g = null;
    try { g = JSON.parse(lsGet(CLAVE_PLEGADO)); } catch (e) { g = null; }
    const v = (m, k, def) => (g && g[m] && typeof g[m][k] === 'boolean' ? g[m][k] : def);
    return {
      ancho: { arbol: v('ancho', 'arbol', false), panel: v('ancho', 'panel', false) },
      estrecho: { arbol: v('estrecho', 'arbol', false), panel: v('estrecho', 'panel', true) },
    };
  }
  function aplicarPlegado() {
    for (const [cual, L] of Object.entries(LADOS)) {
      const plegado = PLEG.plegado[cual], oculto = ocultoLado(cual), sep = $(L.sep), b = $(L.boton);
      $('vista-editor').classList.toggle(L.clase, oculto);
      sep.tabIndex = oculto ? -1 : 0;
      if (oculto) sep.setAttribute('aria-hidden', 'true'); else sep.removeAttribute('aria-hidden');
      const txt = (plegado ? 'Mostrar' : 'Ocultar') + ' panel ' + L.nombre + ' (' + L.atajo + ')';
      b.title = txt;
      b.setAttribute('aria-label', txt);
      b.setAttribute('aria-expanded', plegado ? 'false' : 'true');
      $(L.icono).setAttribute('href', '#' + (plegado ? L.abre : L.cierra));
    }
    $('btn-compilar-cab').hidden = !ocultoLado('panel');   // sin el panel derecho no se ve el botón Compilar de la barra de compilación
    PLEG.aplicar();   // recalcula los anchos y refresca el editor
  }
  function alternarPlegado(cual) {
    const L = LADOS[cual], act = document.activeElement;
    const dentro = !!act && ($(L.aside).contains(act) || act === $(L.sep));
    const nuevo = !PLEG.plegado[cual];
    PLEG.plegado[cual] = nuevo;
    PLEG.guardado[PLEG.modo][cual] = nuevo;
    lsSet(CLAVE_PLEGADO, JSON.stringify(PLEG.guardado));
    aplicarPlegado();
    if (nuevo && dentro) cm.focus();
  }
  // Alt+1 / Alt+2. En concentración, sale de ella y deja visible ese panel
  function alternarPanel(cual) {
    if (enConcentracion()) {
      concentrar(false);
      if (PLEG.plegado[cual]) alternarPlegado(cual);
      return;
    }
    alternarPlegado(cual);
  }
  // Despliega un panel plegado sin guardarlo. auto: lo pide el editor (compilación), no el usuario:
  // una acción del usuario también saca de la concentración
  function abrirPanel(cual, auto) {
    if (!auto && enConcentracion()) concentrar(false);
    if (!PLEG.plegado[cual]) return;
    PLEG.plegado[cual] = false;
    aplicarPlegado();
  }
  // Sin cabecera ni paneles; no se guarda entre recargas
  function concentrar(v) {
    const on = v === undefined ? !enConcentracion() : !!v;
    if (on === enConcentracion()) return;
    cerrarMenus();
    document.body.classList.toggle('concentrado', on);
    $('btn-salir-concentracion').hidden = !on;
    aplicarPlegado();
    cm.refresh();
    cm.focus();
  }
  function iniciarPlegado() {
    PLEG.modo = modoAncho();
    PLEG.guardado = leerPlegado();
    PLEG.plegado = { ...PLEG.guardado[PLEG.modo] };
    for (const cual of Object.keys(LADOS)) $(LADOS[cual].boton).addEventListener('click', () => alternarPanel(cual));
    $('btn-concentrar').addEventListener('click', () => concentrar());
    $('btn-salir-concentracion').addEventListener('click', () => concentrar(false));
    window.addEventListener('resize', () => {
      const m = modoAncho();
      if (m === PLEG.modo) return;
      PLEG.modo = m;
      PLEG.plegado = { ...PLEG.guardado[m] };
      aplicarPlegado();
    });
    aplicarPlegado();
  }

  // Separadores arrastrables (pointer events); anchos en localStorage
  function iniciarSeparadores() {
    const vista = $('vista-editor');
    const MIN = { arbol: 160, panel: 280 }, MIN_CENTRO = 300;
    const clave = { arbol: 'editor_w_arbol', panel: 'editor_w_panel' };
    const lee = (k, def) => { try { const v = parseInt(localStorage.getItem(clave[k]), 10); return v > 0 ? v : def; } catch (e) { return def; } };
    // ancho: lo que quiere el usuario (se guarda); real: lo aplicado, recortado a la ventana
    // panel 0: sin elegir. Se queda con lo que no usa el renglón, entre PANEL_DEF y PANEL_MAX
    const PANEL_DEF = 480, PANEL_MAX = 900, MARGENES = 100;   // números de línea, barra de desplazamiento y aire
    const ancho = { arbol: lee('arbol', 260), panel: lee('panel', 0) };
    if (ancho.panel === PANEL_DEF) ancho.panel = 0;   // antes se guardaba también sin haberlo movido
    const real = { arbol: ancho.arbol, panel: ancho.panel || PANEL_DEF };
    const panelLibre = (sitio) => {
      const renglon = parseFloat(getComputedStyle(cm.getWrapperElement().querySelector('.CodeMirror-sizer')).maxWidth);
      return EDI.ancho === 'completo' ? PANEL_DEF : Math.max(PANEL_DEF, Math.min(PANEL_MAX, Math.floor(sitio - renglon - MARGENES)));
    };
    const aplicar = () => {
      const total = vista.clientWidth || window.innerWidth;
      const oculA = ocultoLado('arbol'), oculP = ocultoLado('panel');   // un panel plegado cuenta 0; `ancho` no cambia
      // el centro nunca baja de MIN_CENTRO
      real.arbol = oculA ? 0 : Math.max(MIN.arbol, Math.min(ancho.arbol, total - MIN_CENTRO - (oculP ? 0 : MIN.panel) - 10));
      real.panel = oculP ? 0 : Math.max(MIN.panel, Math.min(ancho.panel || panelLibre(total - real.arbol - 40), total - MIN_CENTRO - real.arbol - 10));
      vista.style.setProperty('--w-arbol', real.arbol + 'px');
      vista.style.setProperty('--w-panel', real.panel + 'px');
      cm.refresh();
    };
    const guarda = () => { try { localStorage.setItem(clave.arbol, ancho.arbol); if (ancho.panel) localStorage.setItem(clave.panel, ancho.panel); } catch (e) { /* nada */ } };
    aplicar();
    PLEG.aplicar = aplicar;
    window.addEventListener('resize', aplicar);

    function enganchar(sep, cual, signo) {
      let x0 = 0, w0 = 0;
      sep.addEventListener('pointerdown', (e) => {
        x0 = e.clientX; w0 = real[cual];
        sep.setPointerCapture(e.pointerId);
        sep.classList.add('arrastrando'); document.body.classList.add('arrastrando');
        e.preventDefault();
      });
      sep.addEventListener('pointermove', (e) => {
        if (!sep.hasPointerCapture(e.pointerId)) return;
        ancho[cual] = w0 + signo * (e.clientX - x0);
        aplicar();
        ancho[cual] = real[cual];   // sin acumular recorrido fuera de los límites
      });
      const fin = (e) => {
        if (!sep.classList.contains('arrastrando')) return;
        sep.classList.remove('arrastrando'); document.body.classList.remove('arrastrando');
        try { sep.releasePointerCapture(e.pointerId); } catch (err) { /* ya liberado */ }
        guarda(); cm.refresh();
      };
      sep.addEventListener('pointerup', fin);
      sep.addEventListener('pointercancel', fin);
      // teclado: flechas ±16 px
      sep.addEventListener('keydown', (e) => {
        if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
        ancho[cual] = real[cual] + signo * (e.key === 'ArrowRight' ? 16 : -16);
        aplicar(); ancho[cual] = real[cual];
        guarda(); e.preventDefault();
      });
    }
    enganchar($('sep-1'), 'arbol', 1);
    enganchar($('sep-2'), 'panel', -1);
  }

  // Barra de estado: posición, palabras, compilación
  function actualizarPos() {
    const c = cm.getCursor();
    $('estado-pos').textContent = 'Ln ' + (c.line + 1) + ', Col ' + (c.ch + 1);
  }
  // Palabras del documento. Mismas reglas que contar() en server.py: el árbol y la barra deben coincidir
  let palTimer = null;
  const NO_CUENTA = [
    /\\(?:todo|TODO)\b(?:\[[^\]]*\])?(?:\{(?:[^{}]|\{[^{}]*\})*\})?/g,
    /\\label\{[^}]*\}/g,
    /\\(?:ref|cref|Cref|eqref)\*?\{[^}]*\}/g,
    /\\[A-Za-z]*cite[A-Za-z]*\*?(?:\[[^\]]*\]){0,2}\{[^}]*\}/g,
    /\\(?:input|include)\{[^}]*\}/g,
    /\\includegraphics\*?(?:\[[^\]]*\])?\{[^}]*\}/g,
    /\\(?:begin|end)\{[^}]*\}/g,
    /\\[A-Za-z@]+\*?/g,
    /[{}\[\]$&~^_]/g,
  ];
  function contarPalabras(txt) {
    let t = txt.replace(/(?<!\\)%.*$/gm, '');
    for (const r of NO_CUENTA) t = t.replace(r, ' ');
    const m = t.match(/(?<![\p{L}\p{N}_])\p{L}[\p{L}\p{N}_'’-]*|(?<=[\p{N}_])\p{L}[\p{L}\p{N}_'’-]*/gu);
    return m ? m.length : 0;
  }
  function programarPalabras(ms) {
    clearTimeout(palTimer);
    palTimer = setTimeout(() => {
      const n = contarPalabras(cm.getValue());
      $('estado-palabras').textContent = n + (n === 1 ? ' palabra' : ' palabras');
    }, ms == null ? 400 : ms);
  }
  const hhmm = () => new Date().toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' });
  // clase: 'ok' | 'aviso' | 'error' | 'activo' | ''; final: resultado de una compilación terminada
  // Con 'activo' se añaden los segundos transcurridos; la cuenta sigue mientras no llegue otra clase
  const RELOJ = { desde: 0, timer: null, estado: null };
  function estadoBuild(txt, clase, final) {
    clase = clase || '';
    if (clase !== 'activo') { clearInterval(RELOJ.timer); RELOJ.timer = null; }
    else if (!RELOJ.timer) { RELOJ.desde = Date.now(); RELOJ.timer = setInterval(pintarEstadoBuild, 1000); }
    RELOJ.estado = { txt, clase, final };
    pintarEstadoBuild();
  }
  function pintarEstadoBuild() {
    const { txt, clase, final } = RELOJ.estado;
    const seg = clase === 'activo' ? Math.floor((Date.now() - RELOJ.desde) / 1000) : 0;
    const largo = txt + (seg > 0 ? ' ' + seg + ' s' : '');
    $('build-resumen').textContent = largo;
    $('build-resumen').className = 'estado-build ' + clase;
    $('build-marcha').textContent = clase === 'activo' ? largo : '';   // en la fila de acciones, solo mientras corre
    $('build-marcha').className = 'estado-build ' + clase;
    const f = $('estado-build');
    if (final) {
      const h = hhmm();
      f.textContent = clase === 'error' || /^Word/.test(txt) ? txt.split(' · ')[0] + ' · ' + h
        : clase === 'aviso' ? 'Con avisos · ' + h : 'Compilado ' + h;
      f.title = largo + ' · ' + h;
    } else {
      f.textContent = f.title = largo;
    }
    f.className = 'est-item ' + clase;
  }
  function iniciarBarraEstado() {
    cm.on('cursorActivity', actualizarPos);
    cm.on('change', () => { if (!state.loading) programarPalabras(); });
    actualizarPos();
    activable($('estado-build'), () => { abrirPanel('panel'); mostrarPanel('build'); });
  }

  /* ===================== 12c. Columna izquierda, esquema, TODOs, búsqueda, paleta, meta ===================== */
  const lsGet = (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } };
  const lsSet = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* sin almacenamiento */ } };
  const SVGNS = 'http://www.w3.org/2000/svg';
  function icono(id) {
    const s = document.createElementNS(SVGNS, 'svg');
    s.setAttribute('class', 'icono');
    const u = document.createElementNS(SVGNS, 'use');
    u.setAttribute('href', '#' + id);
    s.append(u);
    return s;
  }

  // --- Pestañas de la columna izquierda: Ficheros / Esquema / TODOs / Buscar / Figuras y tablas
  const LTABS = { ficheros: 'arbol', esquema: 'panel-esquema', todos: 'panel-todos', buscar: 'panel-buscar', recursos: 'panel-recursos' };
  function mostrarLTab(nombre, noGuardar) {
    if (!LTABS[nombre]) nombre = 'ficheros';
    for (const [n, idPanel] of Object.entries(LTABS)) {
      const b = $('ltab-' + n), act = n === nombre;
      b.classList.toggle('activa', act);
      b.setAttribute('aria-selected', act ? 'true' : 'false');
      b.tabIndex = act ? 0 : -1;
      $(idPanel).hidden = !act;
    }
    if (!noGuardar) lsSet('editor_ltab', nombre);
    if (nombre === 'esquema') { esquemaProyectoAlMostrar(); pintarEsquema(); resaltarEsquemaActivo(true); }
    if (nombre === 'todos' && state.todos === null) cargarTodos();
    if (nombre === 'recursos' && state.recursos === null) cargarRecursos();
  }
  function iniciarLTabs() {
    document.querySelectorAll('.ltabs button').forEach((b) =>
      b.addEventListener('click', () => mostrarLTab(b.dataset.ltab)));
    flechasTabs(document.querySelector('.ltabs'), (b) => { mostrarLTab(b.dataset.ltab); b.focus(); });
    mostrarLTab(lsGet('editor_ltab') || 'ficheros', true);
  }
  // Fila navegable (esquema, TODOs, búsqueda): clic o Enter/Espacio
  function filaNav(clase, alActivar, ...hijos) {
    return activable(el('div', { class: 'nav-item ' + clase, role: 'button', tabindex: '0' }, ...hijos), alActivar);
  }
  function grupoPorFichero(items) {
    const m = new Map();
    for (const it of items) { if (!m.has(it.fichero)) m.set(it.fichero, []); m.get(it.fichero).push(it); }
    return m;
  }

  // --- Esquema del capítulo (se calcula en el cliente)
  const RE_SEC = /\\(part|chapter|section|subsection|subsubsection)\*?\s*(?:\[[^\]]*\])?\s*\{/;
  const RE_FLOT_INI = /\\begin\{(figure|table)\*?\}/;
  const RE_FLOT_FIN = /\\end\{(figure|table)\*?\}/;
  const RE_CAPTION = /\\caption\*?\s*(?:\[[^\]]*\])?\s*\{/;
  const RE_LABEL = /\\label\{([^}]*)\}/;
  // modo: 'fichero' (el abierto, se calcula aquí) o 'proyecto' (GET /api/esquema_proyecto, con los \input expandidos)
  const CLAVE_ESQ_MODO = 'editor_esquema_modo';
  state.esquema = { items: [], nodos: [], activo: -1, modo: lsGet(CLAVE_ESQ_MODO) === 'proyecto' ? 'proyecto' : 'fichero' };
  // El del proyecto: se pide al mostrar la pestaña, al guardar y al cambiar de proyecto, no al teclear
  const esqProy = { datos: null, error: '', obsoleto: true, cargando: false, timer: null };

  // Contenido de la llave abierta justo antes de `desde` (equilibrado; si no cierra, hasta fin de línea)
  function hastaCierre(t, desde) {
    let nivel = 1;
    for (let i = desde; i < t.length; i++) {
      const c = t[i];
      if (c === '\\') { i++; continue; }
      if (c === '{') nivel++;
      else if (c === '}' && --nivel === 0) return t.slice(desde, i);
    }
    return t.slice(desde);
  }
  function limpiarTitulo(t) {
    return t.replace(/\\label\{[^}]*\}/g, '').replace(/\\[A-Za-z@]+\*?/g, '').replace(/[{}]/g, '')
      .replace(/\s+/g, ' ').trim();
  }
  function extraerEsquema(texto) {
    const items = [];
    let flot = null;
    texto.split('\n').forEach((crudo, k) => {
      const linea = crudo.replace(/(^|[^\\])%.*$/, '$1');
      const n = k + 1;
      const ms = RE_SEC.exec(linea);
      if (ms) {
        const tit = limpiarTitulo(hastaCierre(linea, ms.index + ms[0].length));
        items.push({ linea: n, nivel: NIVEL_SECCION[ms[1]], tipo: ms[1], texto: tit || '(sin título)' });
      }
      const mi = RE_FLOT_INI.exec(linea);
      if (mi) {
        flot = { linea: n, nivel: -1, tipo: mi[1] === 'figure' ? 'figura' : 'tabla', texto: '', label: '' };
        items.push(flot);
      }
      if (flot) {
        const mc = RE_CAPTION.exec(linea);
        if (mc && !flot.texto) flot.texto = limpiarTitulo(hastaCierre(linea, mc.index + mc[0].length));
        const ml = RE_LABEL.exec(linea);
        if (ml && !flot.label) flot.label = ml[1];
        if (RE_FLOT_FIN.test(linea)) flot = null;
      }
    });
    // Nivel relativo: el título más alto del fichero queda sin sangría; los flotantes cuelgan del último título
    const niveles = items.filter((x) => x.nivel >= 0).map((x) => x.nivel);
    const min = niveles.length ? Math.min(...niveles) : 0;
    let ultimo = min - 1;
    for (const it of items) {
      if (it.nivel >= 0) { ultimo = it.nivel; it.nivel -= min; }
      else { it.nivel = Math.min(5, ultimo - min + 1); it.texto = it.texto || it.label || '(sin título)'; }
    }
    return items;
  }
  let esqTimer = null;
  function programarEsquema(ms) {
    clearTimeout(esqTimer);
    esqTimer = setTimeout(() => {
      if (state.esquema.modo === 'proyecto') { resaltarEsquemaActivo(true); return; }   // solo cambia el fichero bajo el cursor
      state.esquema.items = state.path ? extraerEsquema(cm.getValue()) : [];
      pintarEsquema(true);
      resaltarEsquemaActivo(true);
    }, ms == null ? 500 : ms);
  }
  function pintarEsquema(nuevo) {
    const cont = $('lista-esquema');
    if (state.esquema.modo === 'proyecto') return pintarEsquemaProyecto(cont, nuevo);
    // texto del estado vacío: sin fichero abierto no hay esquema; con fichero y sin títulos, otro mensaje
    $('esquema-vacio').textContent = state.path ? 'Sin secciones en este fichero.' : 'Abre un fichero para ver su esquema.';
    if (nuevo) cont.dataset.pintado = '';
    if ($('panel-esquema').hidden && nuevo) return;   // se pintará al mostrar la pestaña
    if (cont.dataset.pintado === '1') return;
    cont.textContent = '';
    state.esquema.nodos = state.esquema.items.map((it) => {
      const etq = it.tipo === 'figura' ? 'Fig.' : it.tipo === 'tabla' ? 'Tab.' : null;
      const fila = filaNav(
        etq ? 'es-flotante' : 'es-' + it.tipo,
        () => saltarALinea(it.linea),
        el('span', { class: 'nav-n', text: String(it.linea) }),
        etq ? el('span', { class: 'nav-tipo', text: etq }) : null,
        el('span', { text: it.texto }));
      fila.style.paddingLeft = 'calc(var(--s2) + ' + it.nivel + ' * var(--s3))';
      fila.title = 'Línea ' + it.linea + ': ' + it.texto;
      cont.append(fila);
      return fila;
    });
    cont.dataset.pintado = '1';
  }
  function resaltarEsquemaActivo(forzar) {
    const E = state.esquema;
    if (!E.nodos.length && !E.items.length) return;
    const linea = cm.getCursor().line + 1;
    let idx = -1;
    if (E.modo === 'proyecto') idx = tituloDelCursorEnProyecto(linea);
    else E.items.forEach((it, i) => { if (it.tipo !== 'figura' && it.tipo !== 'tabla' && it.linea <= linea) idx = i; });
    if (!forzar && idx === E.activo) return;
    E.activo = idx;
    E.nodos.forEach((n, i) => n.classList.toggle('activa', i === idx));
    if (idx >= 0 && !$('panel-esquema').hidden && E.nodos[idx]) E.nodos[idx].scrollIntoView({ block: 'nearest' });
  }

  // --- Esquema de todo el proyecto: lo calcula el servidor (esquema.py), en orden de documento
  const TEXTO_AVISO_ESQ = { falta: 'falta', ciclo: 'ciclo', limite: 'límite' };
  const AYUDA_AVISO_ESQ = {
    falta: 'El fichero incluido no existe: ', ciclo: 'Inclusión circular, no se vuelve a expandir: ',
    limite: 'Demasiados \\input anidados, no se expande: ',
  };
  const esAvisoEsq = (it) => !!TEXTO_AVISO_ESQ[it.tipo];
  function pintarEsquemaProyecto(cont, nuevo) {
    const E = state.esquema, vacio = $('esquema-vacio'), d = esqProy.datos;
    const items = d && d.existe ? d.items : [];
    vacio.textContent = esqProy.error ? 'No se pudo cargar el esquema del proyecto: ' + esqProy.error
      : !d ? 'Cargando el esquema del proyecto…'
        : !d.existe ? (d.error || 'No se encuentra el documento principal.')
          : 'Sin secciones en el proyecto.';
    if (nuevo) cont.dataset.pintado = '';
    if ($('panel-esquema').hidden && nuevo) return;   // se pintará al mostrar la pestaña
    if (cont.dataset.pintado === '1') return;
    cont.textContent = '';
    E.items = items;
    // El título más alto del proyecto queda sin sangría (un artículo empieza en \section, un libro en \chapter)
    const min = Math.min(5, ...items.filter((x) => !esAvisoEsq(x) && x.tipo !== 'figure' && x.tipo !== 'table').map((x) => x.nivel));
    const base = Number.isFinite(min) ? min : 0;
    let anterior = null;
    E.nodos = items.map((it) => {
      if (it.fichero !== anterior) {
        anterior = it.fichero;
        cont.append(el('div', { class: 'esq-fichero', title: it.fichero, text: it.fichero }));
      }
      const flot = it.tipo === 'figure' ? 'Fig.' : it.tipo === 'table' ? 'Tab.' : null;
      const aviso = esAvisoEsq(it);
      const fila = filaNav(
        aviso ? 'es-aviso' : flot ? 'es-flotante' : 'es-' + it.tipo,
        () => { openFile(it.fichero, it.linea); },
        el('span', { class: 'nav-n', text: String(it.linea) }),
        flot ? el('span', { class: 'nav-tipo', text: flot }) : null,
        aviso ? el('span', { class: 'nav-etq', text: TEXTO_AVISO_ESQ[it.tipo] }) : null,
        el('span', { text: it.texto }));
      fila.dataset.fichero = it.fichero; fila.dataset.linea = String(it.linea);
      fila.style.paddingLeft = 'calc(var(--s2) + ' + Math.max(0, it.nivel - base) + ' * var(--s3))';
      fila.title = (aviso ? AYUDA_AVISO_ESQ[it.tipo] : '') + it.fichero + ', línea ' + it.linea + (aviso ? '' : ': ' + it.texto);
      cont.append(fila);
      return fila;
    });
    if (d && d.truncado) cont.append(el('p', { class: 'esq-nota', text: 'El esquema es demasiado largo y se ha cortado.' }));
    cont.dataset.pintado = '1';
  }
  // Índice del último título del fichero abierto que empieza en o antes de la línea del cursor (-1 si el fichero no sale).
  // Si el fichero se incluye varias veces, solo vale la primera: la segunda empieza cuando las líneas vuelven a bajar.
  function tituloDelCursorEnProyecto(linea) {
    let idx = -1, ultima = 0;
    const items = state.esquema.items;
    for (let i = 0; i < items.length; i++) {
      const it = items[i];
      if (it.fichero !== state.path || esAvisoEsq(it) || it.tipo === 'figure' || it.tipo === 'table') continue;
      if (it.linea < ultima) break;   // otra aparición del mismo fichero
      ultima = it.linea;
      if (it.linea <= linea) idx = i;
    }
    return idx;
  }
  async function cargarEsquemaProyecto() {
    if (esqProy.cargando) { esqProy.obsoleto = true; return; }   // al terminar se vuelve a pedir
    esqProy.cargando = true; esqProy.obsoleto = false;
    const raiz = state.raiz, principal = state.principal;
    try {
      const r = await api('GET', '/api/esquema_proyecto');
      if (raiz !== state.raiz || principal !== state.principal) return;   // otro proyecto u otro principal entretanto
      if (r.ok) { esqProy.datos = r.data; esqProy.error = ''; } else { esqProy.error = errTxt(r); esqProy.datos = null; }
      if (state.esquema.modo === 'proyecto') { pintarEsquema(true); resaltarEsquemaActivo(true); }
    } finally {
      esqProy.cargando = false;
      if (esqProy.obsoleto && state.esquema.modo === 'proyecto' && !$('panel-esquema').hidden) programarEsquemaProyecto(0);
    }
  }
  // Algo pudo cambiar el proyecto: se marca y, si se está viendo, se vuelve a pedir
  function programarEsquemaProyecto(ms) {
    esqProy.obsoleto = true;
    clearTimeout(esqProy.timer);
    if (state.esquema.modo !== 'proyecto' || $('panel-esquema').hidden) return;
    esqProy.timer = setTimeout(() => { if (state.esquema.modo === 'proyecto') cargarEsquemaProyecto(); }, ms == null ? 400 : ms);
  }
  function esquemaProyectoAlMostrar() {
    if (state.esquema.modo === 'proyecto') cargarEsquemaProyecto();   // siempre: el disco pudo cambiar por fuera
  }
  function ponerModoEsquema(modo, guardar) {
    state.esquema.modo = modo;
    if (guardar) lsSet(CLAVE_ESQ_MODO, modo);
    for (const [m, id] of [['fichero', 'esq-modo-fichero'], ['proyecto', 'esq-modo-proyecto']]) $(id).setAttribute('aria-pressed', m === modo ? 'true' : 'false');
    state.esquema.items = []; state.esquema.nodos = []; state.esquema.activo = -1;
    if (modo === 'proyecto') {
      esquemaProyectoAlMostrar();
      pintarEsquema(true);
    } else {
      state.esquema.items = state.path ? extraerEsquema(cm.getValue()) : [];
      pintarEsquema(true);
    }
    resaltarEsquemaActivo(true);
  }
  $('esq-modo-fichero').addEventListener('click', () => ponerModoEsquema('fichero', true));
  $('esq-modo-proyecto').addEventListener('click', () => ponerModoEsquema('proyecto', true));
  ponerModoEsquema(state.esquema.modo, false);

  // --- TODOs de toda la tesis
  state.todos = null;
  let todosTimer = null;
  function programarTodos() {
    clearTimeout(todosTimer);
    todosTimer = setTimeout(cargarTodos, 400);
  }
  async function cargarTodos() {
    const r = await api('GET', '/api/todos');
    if (!r.ok) { $('todos-contador').textContent = 'Error: ' + errTxt(r); return; }
    state.todos = Array.isArray(r.data) ? r.data : [];
    pintarTodos();
  }
  const SIN_AUTOR = '\u0000sin';   // valor del filtro «Sin autor» (no puede ser un nombre real)
  let filtroAutor = '';              // '' = todos
  const todosFiltrados = () => (state.todos || []).filter((t) =>
    !filtroAutor || (filtroAutor === SIN_AUTOR ? !t.autor : t.autor === filtroAutor));
  function pintarFiltroAutores() {
    const lista = state.todos || [], sel = $('todos-autor');
    const autores = [...new Set(lista.map((t) => t.autor).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'es'));
    const haySin = lista.some((t) => !t.autor);
    if (filtroAutor && filtroAutor !== SIN_AUTOR && !autores.includes(filtroAutor)) filtroAutor = '';
    if (filtroAutor === SIN_AUTOR && !haySin) filtroAutor = '';
    if (!autores.length) filtroAutor = '';   // sin autores no hay filtro que valga
    sel.textContent = '';
    sel.append(el('option', { value: '', text: 'Todos los autores' }));
    for (const a of autores) sel.append(el('option', { value: a, text: a }));
    if (autores.length && haySin) sel.append(el('option', { value: SIN_AUTOR, text: 'Sin autor' }));
    sel.value = filtroAutor;
    $('todos-filtro-barra').hidden = !autores.length;   // sin ningún autor en el proyecto no hay nada que filtrar
  }
  function pintarTodos() {
    const todos = state.todos || [], cont = $('lista-todos');
    pintarFiltroAutores();
    const lista = todosFiltrados();
    const plegados = new Set([...cont.querySelectorAll('details:not([open])')].map((d) => d.dataset.fichero));
    cont.textContent = '';
    $('todos-contador').textContent = !todos.length ? 'Sin pendientes'
      : filtroAutor ? lista.length + ' de ' + todos.length + ' pendientes'
        : todos.length + (todos.length === 1 ? ' pendiente' : ' pendientes');
    const ins = $('ltab-todos-n');
    ins.hidden = !todos.length;
    ins.textContent = todos.length > 99 ? '99+' : String(todos.length);
    for (const [fichero, items] of grupoPorFichero(lista)) {
      const det = el('details', { class: 'nav-grupo', open: !plegados.has(fichero), 'data-fichero': fichero },
        el('summary', { text: fichero + ' (' + items.length + ')' }));
      for (const it of items) {
        det.append(filaNav('', () => { openFile(it.fichero, it.linea); },
          el('span', { class: 'nav-n', text: String(it.linea) }),
          el('span', { text: it.texto || '(vacío)' }),
          it.autor ? el('span', { class: 'nav-etq', text: it.autor }) : null,
          it.inline ? el('span', { class: 'nav-etq', text: 'inline' }) : null,
          it.tipo === 'comentario' ? el('span', { class: 'nav-etq', text: '%' }) : null));
      }
      cont.append(det);
    }
  }
  $('btn-todos-refrescar').addEventListener('click', cargarTodos);
  $('todos-autor').addEventListener('change', () => { filtroAutor = $('todos-autor').value; pintarTodos(); });

  // Exportar los pendientes (los del filtro actual) como texto o PDF
  function informePendientes(lista) {
    const lineas = ['Pendientes · ' + state.nombre, new Date().toLocaleString('es-ES')
      + (filtroAutor ? ' · ' + (filtroAutor === SIN_AUTOR ? 'sin autor' : 'autor: ' + filtroAutor) : ''), ''];
    if (!lista.length) lineas.push('Sin pendientes.');
    for (const [fichero, items] of grupoPorFichero(lista)) {
      lineas.push(fichero + ' (' + items.length + ')');
      for (const it of items) lineas.push('  l.' + it.linea + (it.autor ? ' [' + it.autor + ']' : '') + ': ' + (it.texto || '(vacío)'));
      lineas.push('');
    }
    return lineas.join('\n').replace(/\n+$/, '');
  }
  function imprimirPendientes(lista) {
    const w = window.open('', '_blank');
    if (w) w.opener = null;
    if (!w) { mensaje('El navegador ha bloqueado la ventana de impresión. Permite las ventanas emergentes para esta página.', true); return; }
    const d = w.document, h = (t, txt, a) => { const n = d.createElement(t); if (txt != null) n.textContent = txt; if (a) for (const k in a) n.setAttribute(k, a[k]); return n; };
    d.title = 'Pendientes · ' + state.nombre;
    d.head.append(h('meta', null, { charset: 'utf-8' }), h('style', 'body{font:12pt/1.4 sans-serif;margin:2cm}h1{font-size:16pt;margin:0}p.f{color:#555;margin:.2em 0 1em}'
      + 'h2{font-size:12pt;margin:1em 0 .3em;border-bottom:1px solid #999}table{border-collapse:collapse;width:100%}td{padding:2px 6px;vertical-align:top}'
      + 'td.l{width:3em;text-align:right;color:#555}td.a{width:9em;font-weight:bold}'));
    d.body.append(h('h1', 'Pendientes · ' + state.nombre),
      h('p', new Date().toLocaleString('es-ES') + (filtroAutor ? ' · ' + (filtroAutor === SIN_AUTOR ? 'sin autor' : 'autor: ' + filtroAutor) : ''), { class: 'f' }));
    if (!lista.length) d.body.append(h('p', 'Sin pendientes.'));
    for (const [fichero, items] of grupoPorFichero(lista)) {
      d.body.append(h('h2', fichero + ' (' + items.length + ')'));
      const tb = h('table');
      for (const it of items) {
        const tr = h('tr');
        tr.append(h('td', String(it.linea), { class: 'l' }), h('td', it.autor || '', { class: 'a' }), h('td', it.texto || '(vacío)'));
        tb.append(tr);
      }
      d.body.append(tb);
    }
    w.focus();
    setTimeout(() => { try { w.print(); } catch (x) { /* ventana cerrada */ } }, 200);   // tras pintar
  }
  async function exportarPendientes() {
    await cargarTodos();   // siempre al día: el texto puede haber cambiado desde la última vez
    const lista = todosFiltrados();
    const nota = el('p', { class: 'ayuda', role: 'status' });
    const previa = el('div', { class: 'previa-todos', style: 'max-height:50vh;overflow:auto' });
    previa.append(el('p', { class: 'ayuda', text: state.nombre + ' · ' + new Date().toLocaleString('es-ES')
      + (filtroAutor ? ' · ' + (filtroAutor === SIN_AUTOR ? 'sin autor' : 'autor: ' + filtroAutor) : '') + ' · '
      + lista.length + (lista.length === 1 ? ' pendiente' : ' pendientes') }));
    for (const [fichero, items] of grupoPorFichero(lista)) {
      previa.append(el('strong', { text: fichero + ' (' + items.length + ')' }));
      const ul = el('ul');
      for (const it of items) ul.append(el('li', { text: 'l.' + it.linea + (it.autor ? ' [' + it.autor + ']' : '') + ': ' + (it.texto || '(vacío)') }));
      previa.append(ul);
    }
    if (!lista.length) previa.append(el('p', { text: 'Sin pendientes.' }));
    await dialogo('Exportar pendientes', el('div', null, previa, nota), [
      {
        texto: 'Copiar como texto', valor: 'copiar',
        alPulsar: async () => {
          nota.textContent = (await copiarTexto(informePendientes(lista))) ? 'Lista copiada al portapapeles.' : 'No se pudo copiar al portapapeles.';
          return false;
        },
      },
      { texto: 'Imprimir o guardar PDF', valor: 'imprimir', alPulsar: async () => { imprimirPendientes(lista); return false; } },
      { texto: 'Cerrar', valor: null, cls: 'primario' },
    ], true);
  }
  $('btn-todos-exportar').addEventListener('click', exportarPendientes);

  // --- Buscar y reemplazar en el fichero abierto (Ctrl+F / Ctrl+H)
  const BUS = { re: null, halladas: [], i: -1, capa: null, marca: null, timer: null };
  const busAbierta = () => !$('barra-buscar').hidden;
  const cmpPos = (a, b) => a.line - b.line || a.ch - b.ch;
  function limpiarBusqueda() {
    if (BUS.capa) cm.removeOverlay(BUS.capa);
    if (BUS.marca) BUS.marca.clear();
    BUS.capa = BUS.marca = BUS.re = null; BUS.halladas = []; BUS.i = -1;
  }
  // Recalcula las coincidencias. ir: salta a la primera a partir del cursor
  function buscarAqui(ir) {
    clearTimeout(BUS.timer);
    limpiarBusqueda();
    const q = $('aqui-q').value, est = $('aqui-estado');
    est.className = 'bb-estado';
    if (!q || !state.path) { est.textContent = ''; return; }
    const fuente = $('aqui-re').checked ? q : q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    try { BUS.re = new RegExp(fuente, 'gm' + ($('aqui-mayus').checked ? '' : 'i')); } catch (e) {
      est.textContent = 'Expresión no válida'; est.className = 'bb-estado error'; return;
    }
    const c = cm.getSearchCursor(BUS.re, { line: 0, ch: 0 });
    for (let m = c.findNext(); m; m = c.findNext()) {
      if (cmpPos(c.from(), c.to()) !== 0) BUS.halladas.push({ from: c.from(), to: c.to(), m });
    }
    const re = new RegExp(BUS.re.source, BUS.re.flags);
    BUS.capa = {
      token(s) {
        re.lastIndex = s.pos;
        const m = re.exec(s.string);
        if (!m) { s.skipToEnd(); return null; }
        if (m.index > s.pos) { s.pos = m.index; return null; }
        s.pos += m[0].length || 1;
        return m[0].length ? 'searching' : null;
      },
    };
    cm.addOverlay(BUS.capa);
    const ini = cm.getCursor('from');
    const k = BUS.halladas.findIndex((h) => cmpPos(h.from, ini) >= 0);
    if (ir) irAHallada(k < 0 ? 0 : k);
    else { BUS.i = BUS.halladas.findIndex((h) => cmpPos(h.from, ini) === 0 && cmpPos(h.to, cm.getCursor('to')) === 0); pintarHallada(); }
  }
  function pintarHallada() {
    const n = BUS.halladas.length, est = $('aqui-estado');
    est.textContent = !n ? 'Sin resultados' : BUS.i < 0 ? n + (n === 1 ? ' resultado' : ' resultados') : (BUS.i + 1) + ' de ' + n;
    est.className = 'bb-estado' + (n ? '' : ' error');
    if (BUS.marca) BUS.marca.clear();
    const h = BUS.halladas[BUS.i];
    BUS.marca = h ? cm.markText(h.from, h.to, { className: 'cm-busqueda-actual' }) : null;
  }
  function irAHallada(i) {
    const n = BUS.halladas.length;
    if (n) {
      BUS.i = (i + n) % n;
      const h = BUS.halladas[BUS.i];
      cm.setSelection(h.from, h.to);
      cm.scrollIntoView({ from: h.from, to: h.to }, 100);
    }
    pintarHallada();
  }
  function buscarPaso(paso) {
    if (!BUS.re) { buscarAqui(true); return; }
    if (BUS.timer) { clearTimeout(BUS.timer); BUS.timer = null; buscarAqui(false); }
    if (BUS.i >= 0) { irAHallada(BUS.i + paso); return; }
    const c = cm.getCursor('from'), H = BUS.halladas;
    const sig = H.findIndex((h) => cmpPos(h.from, c) >= 0);
    irAHallada(paso > 0 ? (sig < 0 ? 0 : sig) : (sig < 0 ? H.length : sig) - 1);
  }
  // Con «Regex», $1…$9 y $& se sustituyen por lo hallado; sin él, el texto se inserta tal cual
  function textoNuevo(m) {
    const t = $('aqui-nuevo').value;
    if (!$('aqui-re').checked) return t;
    return t.replace(/\$(\d|&)/g, (x, g) => (g === '&' ? m[0] : g !== '0' && +g < m.length ? (m[g] || '') : x));
  }
  function reemplazarUna() {
    if (cm.getOption('readOnly')) return;
    if (BUS.timer || !BUS.re) buscarAqui(false);
    const h = BUS.halladas[BUS.i];
    if (!h) { buscarPaso(1); return; }
    const t = textoNuevo(h.m);
    cm.replaceRange(t, h.from, h.to);
    cm.setCursor(cm.posFromIndex(cm.indexFromPos(h.from) + t.length));
    buscarAqui(true);
  }
  function reemplazarTodas() {
    if (cm.getOption('readOnly')) return;
    buscarAqui(false);
    const H = BUS.halladas, n = H.length;
    if (!n) return;
    // De abajo arriba y en una sola operación: un único Ctrl+Z lo deshace todo
    cm.operation(() => { for (let i = n - 1; i >= 0; i--) cm.replaceRange(textoNuevo(H[i].m), H[i].from, H[i].to); });
    buscarAqui(false);
    $('aqui-estado').textContent = n + (n === 1 ? ' reemplazo' : ' reemplazos') + ' · Ctrl+Z deshace';
    $('aqui-estado').className = 'bb-estado';
  }
  function abrirBusqueda(reemplazar) {
    if (!state.path) { mensaje('Abre un fichero para buscar en él, o usa Ctrl+Mayús+F para buscar en todo el proyecto.'); return; }
    const sel = cm.getSelection(), q = $('aqui-q');
    $('barra-buscar').hidden = false;
    if (reemplazar !== undefined) $('fila-reemplazar').hidden = !reemplazar;
    if (sel && !sel.includes('\n')) { q.value = $('aqui-re').checked ? sel.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') : sel; }
    buscarAqui(!!q.value);
    q.focus(); q.select();
  }
  function cerrarBusqueda() {
    clearTimeout(BUS.timer); BUS.timer = null;
    $('barra-buscar').hidden = true;
    limpiarBusqueda();
    cm.focus();
  }
  function iniciarBusqueda() {
    // el estado se recorta con puntos suspensivos si no cabe: el texto completo queda en el title
    new MutationObserver(() => { $('aqui-estado').title = $('aqui-estado').textContent; }).observe($('aqui-estado'), { childList: true });
    $('aqui-q').addEventListener('input', () => buscarAqui(true));
    ['aqui-re', 'aqui-mayus'].forEach((id) => $(id).addEventListener('change', () => buscarAqui(true)));
    $('btn-aqui-ant').addEventListener('click', () => buscarPaso(-1));
    $('btn-aqui-sig').addEventListener('click', () => buscarPaso(1));
    $('btn-aqui-cerrar').addEventListener('click', cerrarBusqueda);
    $('btn-reemplazar').addEventListener('click', reemplazarUna);
    $('btn-reemplazar-todo').addEventListener('click', reemplazarTodas);
    $('barra-buscar').addEventListener('keydown', (e) => {
      if (e.key === 'Escape') { e.preventDefault(); cerrarBusqueda(); }
      else if (e.key === 'Enter' && !e.ctrlKey && e.target.id === 'aqui-q') { e.preventDefault(); buscarPaso(e.shiftKey ? -1 : 1); }
      else if (e.key === 'Enter' && !e.ctrlKey && e.target.id === 'aqui-nuevo') { e.preventDefault(); reemplazarUna(); }
    });
    const recalcular = () => {
      if (!busAbierta() || !BUS.re) return;
      clearTimeout(BUS.timer);
      BUS.timer = setTimeout(() => { BUS.timer = null; buscarAqui(false); }, 250);
    };
    cm.on('change', recalcular);
    cm.on('swapDoc', () => { if (busAbierta()) buscarAqui(false); });
  }

  // --- Buscar en toda la tesis, y reemplazar
  // Las coincidencias elegidas se envían con el texto que se vio al buscar: el servidor comprueba que sigue ahí.
  const REEM = {
    res: [], consulta: null, desmarcadas: new Set(), limite: false, nota: '',
    porUsado: null,      // el «por» con que se calculó la vista previa que se ve (null: sin él)
    ultimo: null,        // id de la última operación (reemplazo o renombrado de una clave) que se puede deshacer
    ultimoTipo: 'reemplazo',   // 'reemplazo' | 'renombrar'
    ocupado: false, pendiente: false, seq: 0, timer: null,
    filas: [], ficheros: new Map(),
  };
  const claveRes = (it) => it.fichero + ':' + it.linea + ':' + it.col;
  // col, desde y len son posiciones en caracteres Unicode (Python); las cadenas de JS cuentan unidades UTF-16
  const coincidenciaDe = (it) => Array.from(it.texto).slice(it.col - 1 - it.desde, it.col - 1 - it.desde + it.len).join('');
  const completa = (it) => Array.from(coincidenciaDe(it)).length === it.len;
  const porActual = () => (hayPor() ? $('buscar-por').value : null);
  const reemplazoAbierto = () => !$('buscar-reemplazo').hidden;
  const hayPor = () => reemplazoAbierto() && $('buscar-por').value !== '';
  const elegida = (it) => !REEM.desmarcadas.has(claveRes(it)) && completa(it);
  const plural = (n, uno, varios) => n + ' ' + (n === 1 ? uno : varios);

  async function buscarTesis(conservar, nota) {
    const q = $('buscar-q').value;
    const est = $('buscar-estado'), cont = $('lista-buscar');
    const mia = ++REEM.seq;
    est.title = '';
    if (!conservar) REEM.desmarcadas.clear();
    REEM.nota = nota || '';
    if (!q) {
      est.textContent = 'Escribe algo que buscar.'; cont.textContent = ''; REEM.res = []; REEM.pendiente = false;
      actualizarSeleccion();
      return;
    }
    await guardarSiSucio();   // la búsqueda lee del disco
    est.textContent = 'Buscando…';
    const consulta = { q, re: $('buscar-re').checked, mayus: $('buscar-mayus').checked };
    const por = porActual();
    const url = '/api/search?q=' + encodeURIComponent(q) + '&re=' + (consulta.re ? 1 : 0) + '&mayus=' + (consulta.mayus ? 1 : 0)
      + (por === null ? '' : '&por=' + encodeURIComponent(por));
    const r = await api('GET', url);
    if (mia !== REEM.seq) return;   // ya hay otra búsqueda más reciente
    REEM.porUsado = por;
    REEM.pendiente = por !== porActual();   // si se ha seguido escribiendo, la vista previa ya no es la de ahora
    if (!r.ok) {
      cont.textContent = ''; REEM.res = []; est.textContent = errTxt(r);
      actualizarSeleccion();
      return;
    }
    REEM.res = Array.isArray(r.data) ? r.data : [];
    REEM.consulta = consulta;
    REEM.limite = REEM.res.length >= 500;
    pintarBusqueda();
  }

  function pintarBusqueda() {
    const est = $('buscar-estado'), cont = $('lista-buscar');
    const res = REEM.res, grupos = grupoPorFichero(res), reemplazando = reemplazoAbierto();
    const vista = hayPor();
    cont.textContent = '';
    REEM.filas = []; REEM.ficheros = new Map();
    const conteo = res.length
      ? res.length + (res.length === 1 ? ' resultado' : ' resultados') + ' en ' + grupos.size
        + (grupos.size === 1 ? ' fichero' : ' ficheros') + (REEM.limite ? ' (límite de 500)' : '')
      : 'Sin resultados.';
    est.textContent = REEM.nota || conteo + (reemplazando && REEM.limite ? '. Para reemplazar, afina la búsqueda: hay demasiadas coincidencias.' : '');
    for (const [fichero, items] of grupos) {
      const chkF = el('input', { type: 'checkbox', 'aria-label': 'Reemplazar las coincidencias de ' + fichero });
      chkF.addEventListener('click', (e) => e.stopPropagation());
      chkF.addEventListener('keydown', (e) => e.stopPropagation());
      chkF.addEventListener('change', () => {
        for (const f of REEM.filas) if (f.it.fichero === fichero && !f.chk.disabled) {
          if (chkF.checked) REEM.desmarcadas.delete(claveRes(f.it)); else REEM.desmarcadas.add(claveRes(f.it));
        }
        actualizarSeleccion();
      });
      REEM.ficheros.set(fichero, chkF);
      const det = el('details', { class: 'nav-grupo', open: true },
        el('summary', null, reemplazando ? chkF : null, el('span', { text: fichero + ' (' + items.length + ')' })));
      for (const it of items) {
        const lead = it.texto.length - it.texto.replace(/^\s+/, '').length;
        const txt = it.texto.slice(lead), pts = Array.from(txt);
        const a = it.col - 1 - it.desde - lead, b = a + it.len;   // en caracteres Unicode, no en unidades UTF-16
        const dentro = a >= 0 && a < pts.length;
        const medio = dentro ? pts.slice(a, b).join('') : '';
        const marca = dentro && vista && typeof it.nuevo === 'string'
          ? [el('del', { text: medio }), el('ins', { text: it.nuevo })]
          : dentro ? [el('mark', { text: medio })] : [];
        const cuerpo = dentro ? [(it.desde ? '…' : '') + pts.slice(0, a).join(''), ...marca, pts.slice(b).join('') + (it.recortado ? '…' : '')] : [txt];
        const fila = filaNav('', () => { openFile(it.fichero, it.linea, { col: it.col, len: it.len, puntos: true }); },
          el('span', { class: 'nav-n', text: String(it.linea) }), el('span', null, ...cuerpo));
        if (!reemplazando) { det.append(fila); continue; }
        const posible = completa(it);
        const chk = el('input', {
          type: 'checkbox', 'aria-label': 'Reemplazar en ' + it.fichero + ':' + it.linea, disabled: !posible,
          title: posible ? null : 'La coincidencia es demasiado larga para reemplazarla desde aquí',
        });
        chk.addEventListener('change', () => {
          if (chk.checked) REEM.desmarcadas.delete(claveRes(it)); else REEM.desmarcadas.add(claveRes(it));
          actualizarSeleccion();
        });
        REEM.filas.push({ it, chk });
        det.append(el('div', { class: 'bus-fila' }, chk, fila));
      }
      cont.append(det);
    }
    actualizarSeleccion();
  }

  // Casillas, estado de las de cada fichero y texto del botón «Reemplazar N en M ficheros»
  function actualizarSeleccion() {
    const boton = $('btn-reemplazar');
    const porFichero = new Map();
    let n = 0;
    for (const { it, chk } of REEM.filas) {
      const e = elegida(it);
      chk.checked = e;
      const c = porFichero.get(it.fichero) || { si: 0, total: 0 };
      c.total++; if (e) c.si++;
      porFichero.set(it.fichero, c);
      if (e) n++;
    }
    for (const [f, c] of porFichero) {
      const chk = REEM.ficheros.get(f);
      chk.checked = c.si === c.total;
      chk.indeterminate = c.si > 0 && c.si < c.total;
    }
    const m = [...porFichero.values()].filter((c) => c.si).length;
    boton.textContent = n ? 'Reemplazar ' + n + ' en ' + plural(m, 'fichero', 'ficheros') : 'Reemplazar';
    const vigente = REEM.porUsado !== null && REEM.porUsado === porActual();   // la vista previa es la del texto actual
    boton.disabled = !(n && hayPor() && vigente && !REEM.limite && !REEM.pendiente && !REEM.ocupado);
    $('btn-reemplazo-deshacer').disabled = REEM.ocupado;
    $('buscar-deshacer').hidden = !REEM.ultimo;
    $('btn-reemplazo-deshacer').textContent = REEM.ultimoTipo === 'renombrar' ? 'Deshacer el renombrado' : 'Deshacer el reemplazo';
  }

  function mostrarReemplazo(abrir) {
    $('buscar-reemplazo').hidden = !abrir;
    const b = $('btn-reemplazo-abrir');
    b.setAttribute('aria-expanded', abrir ? 'true' : 'false');
    b.setAttribute('aria-label', abrir ? 'Ocultar reemplazar' : 'Mostrar reemplazar');
    b.title = abrir ? 'Ocultar reemplazar' : 'Reemplazar en el proyecto';
    if (REEM.res.length || $('buscar-q').value) {
      if (abrir && hayPor()) { REEM.pendiente = true; buscarTesis(true, REEM.nota); } else pintarBusqueda();
    }
    if (abrir) $('buscar-por').focus(); else $('buscar-q').focus();
  }
  $('btn-reemplazo-abrir').addEventListener('click', () => mostrarReemplazo($('buscar-reemplazo').hidden));
  $('buscar-por').addEventListener('input', () => {
    if (!$('buscar-q').value || !REEM.consulta) { actualizarSeleccion(); return; }
    REEM.seq++;   // una búsqueda en curso con el texto anterior ya no vale
    REEM.pendiente = true; actualizarSeleccion();   // el botón espera a que la vista previa sea la del texto actual
    clearTimeout(REEM.timer);
    REEM.timer = setTimeout(() => buscarTesis(true), 300);
  });
  $('buscar-por').addEventListener('keydown', (e) => { if (e.key === 'Escape') { e.preventDefault(); mostrarReemplazo(false); } });

  // Recarga lo que se ha cambiado en disco sin pasar por el aviso de «cambió en disco»
  async function recargarCambiados(ficheros) {
    for (const path of ficheros) {
      const e = abiertos.get(path);
      if (!e) continue;
      if (path !== state.path) { e.doc = null; e.hash = null; continue; }   // se lee del disco al volver a ella
      const r = await api('GET', '/api/file?path=' + encodeURIComponent(path), undefined, T_FICHERO);
      if (!r.ok) continue;
      state.noUtf8 = r.data.utf8 === false;
      cargarTexto(r.data.text, r.data.hash, true);   // Ctrl+Z vuelve al texto de antes
      borrarBorrador(path);
      fallo(null);
    }
    invalidarEntrega();
    refrescarCompletions(); cargarArbol(); programarTodos(); programarEsquemaProyecto(); programarRecursos(); refrescarMeta();
  }

  // Guarda lo abierto, hace la operación (que devuelve {ok, status, data}) y deja todo al día. -> la respuesta o null
  async function operarEnProyecto(operacion, ficheros, errorEn) {
    if (REEM.ocupado || state.abriendo || state.conflictOpen) {
      (errorEn || ((txt) => { $('buscar-estado').textContent = txt; }))('Espera a que termine la operación en curso.');
      return null;
    }
    REEM.ocupado = true; actualizarSeleccion();
    state.abriendo = true; actualizarBloqueo();   // nada se teclea mientras tanto, y el sondeo de disco espera
    try {
      const fallo = errorEn || ((txt) => { $('buscar-estado').textContent = txt; });
      if (!(await guardarSiSucio())) { fallo('No se ha hecho nada: no se pudo guardar el documento abierto.'); return null; }
      const r = await operacion();
      if (!r.ok) { fallo(errTxt(r)); if (r.status === 404) { REEM.ultimo = null; REEM.ultimoTipo = 'reemplazo'; } return null; }
      await recargarCambiados(ficheros(r.data));
      return r;
    } finally { REEM.ocupado = false; state.abriendo = false; actualizarBloqueo(); actualizarSeleccion(); }
  }

  function resumenSaltados(saltados) {
    if (!saltados.length) return '';
    const motivos = [...new Set(saltados.map((s) => s.motivo))];
    return ' · ' + plural(saltados.length, 'saltado', 'saltados') + (motivos.length === 1 ? ' (' + motivos[0] + ')' : '');
  }

  async function reemplazarSeleccion() {
    const sel = REEM.res.filter(elegida);
    if (!sel.length || REEM.limite || !hayPor() || REEM.pendiente || !REEM.consulta || REEM.porUsado === null) return;
    if (REEM.porUsado !== porActual()) {   // la vista previa es de otro texto: se repite la búsqueda y se vuelve a pulsar
      REEM.pendiente = true; actualizarSeleccion(); buscarTesis(true);
      return;
    }
    const c = REEM.consulta;
    const cuerpo = {
      q: c.q, re: c.re, mayus: c.mayus, por: REEM.porUsado,
      items: sel.map((it) => ({ fichero: it.fichero, linea: it.linea, col: it.col, len: it.len, texto_coincidencia: coincidenciaDe(it) })),
    };
    const r = await operarEnProyecto(() => api('POST', '/api/reemplazar', cuerpo, 60000), (d) => d.cambiados.map((x) => x.fichero));
    if (!r) return;
    const d = r.data, total = d.cambiados.reduce((s, x) => s + x.n, 0);
    if (d.deshacer_id) { REEM.ultimo = d.deshacer_id; REEM.ultimoTipo = d.tipo || 'reemplazo'; }
    const nota = (total ? plural(total, 'reemplazo', 'reemplazos') + ' en ' + plural(d.cambiados.length, 'fichero', 'ficheros') : 'No se ha reemplazado nada')
      + resumenSaltados(d.saltados);
    mensaje(nota, !total);
    await buscarTesis(false, nota);
    $('buscar-estado').title = d.saltados.map((s) => s.fichero + ':' + s.linea + ' ' + s.motivo).join('\n');
  }

  async function deshacerReemplazo() {
    const id = REEM.ultimo;
    if (!id) return;
    const r = await operarEnProyecto(() => api('POST', '/api/reemplazar_deshacer', { deshacer_id: id }, 60000), (d) => d.restaurados.map((x) => x.fichero));
    if (!r) { actualizarSeleccion(); return; }
    const d = r.data, ren = d.tipo === 'renombrar', que = ren ? 'Renombrado' : 'Reemplazo';
    if (!d.pendientes) { REEM.ultimo = null; REEM.ultimoTipo = 'reemplazo'; }   // si queda algo por un fallo pasajero, se puede reintentar
    const nota = (d.pendientes ? que + ' deshecho solo en parte (puedes reintentar): ' : que + ' deshecho: ') + plural(d.restaurados.length, 'fichero restaurado', 'ficheros restaurados') + resumenSaltados(d.saltados);
    mensaje(nota, !d.restaurados.length);
    await buscarTesis(false, nota);
    if (ren && !$('buscar-q').value) $('buscar-estado').textContent = nota;
    $('buscar-estado').title = d.saltados.map((s) => s.fichero + ' ' + s.motivo).join('\n');
  }
  $('btn-reemplazar').addEventListener('click', reemplazarSeleccion);
  $('btn-reemplazo-deshacer').addEventListener('click', deshacerReemplazo);
  $('form-buscar').addEventListener('submit', (e) => { e.preventDefault(); REEM.pendiente = false; buscarTesis(); });
  function abrirBuscar() {
    let sel = cm.somethingSelected() ? cm.getSelection() : '';
    if (sel.includes('\n')) sel = '';
    abrirPanel('arbol');
    mostrarLTab('buscar');
    const inp = $('buscar-q');
    if (sel) { inp.value = sel; buscarTesis(); }
    inp.focus(); inp.select();
  }

  // --- Tamaño de letra y ancho del renglón: solo del editor (variables --letra-editor y --ancho-texto)
  const LETRA = { min: 13, max: 18, def: 14 };
  const ANCHOS = [{ v: 80, txt: '80 caracteres' }, { v: 90, txt: '90 caracteres' }, { v: 100, txt: '100 caracteres' }, { v: 'completo', txt: 'completo' }];
  const ANCHO_DEF = 90;
  const EDI = { letra: LETRA.def, ancho: ANCHO_DEF };
  // Valores ausentes o inválidos dan el de por defecto
  function leerEditorVista() {
    const l = lsGet('editor_letra'), a = lsGet('editor_ancho');
    EDI.letra = /^\d{2}$/.test(l) && +l >= LETRA.min && +l <= LETRA.max ? +l : LETRA.def;
    EDI.ancho = a === 'completo' ? 'completo' : /^\d+$/.test(a) && ANCHOS.some((x) => x.v === +a) ? +a : ANCHO_DEF;
  }
  // Hace f() (que cambia el tamaño del texto) y deja la línea del cursor a la misma altura relativa de la vista
  function conservandoCursor(f) {
    const c = cm.getCursor(), i0 = cm.getScrollInfo(), t0 = cm.cursorCoords(c, 'local').top;
    const frac = i0.clientHeight && t0 >= i0.top && t0 <= i0.top + i0.clientHeight ? (t0 - i0.top) / i0.clientHeight : null;
    f();
    if (frac !== null) cm.scrollTo(null, cm.cursorCoords(c, 'local').top - frac * cm.getScrollInfo().clientHeight);
  }
  function aplicarEditorVista(conservar) {
    const st = document.documentElement.style;
    st.setProperty('--letra-editor', EDI.letra + 'px');
    st.setProperty('--ancho-texto', EDI.ancho === 'completo' ? '100%' : EDI.ancho + 'ch');
    if (conservar) conservandoCursor(() => PLEG.aplicar()); else PLEG.aplicar();   // el panel depende del ancho del renglón
  }
  function ponerLetra(n) {
    if (n < LETRA.min) { mensaje('Letra al mínimo (' + LETRA.min + ' px)'); return; }
    if (n > LETRA.max) { mensaje('Letra al máximo (' + LETRA.max + ' px)'); return; }
    EDI.letra = n;
    lsSet('editor_letra', String(n));
    AJ.letra = n;
    guardarAjustes({ letra: n });
    aplicarEditorVista(true);
    mensaje('Letra a ' + n + ' px');
  }
  const cambiarLetra = (paso) => ponerLetra(EDI.letra + paso);
  function ponerAncho(v) {
    EDI.ancho = v;
    lsSet('editor_ancho', String(v));
    AJ.ancho = String(v);
    guardarAjustes({ ancho: String(v) });
    aplicarEditorVista(true);
    mensaje(v === 'completo' ? 'Renglón a todo el ancho' : 'Renglón de ' + v + ' caracteres');
  }
  function iniciarEditorVista() {
    leerEditorVista();
    aplicarEditorVista(false);
  }

  // --- Ajustes: el servidor los guarda (config.json, clave «ajustes») y los valida; aquí se aplican
  // Guarda unos pocos sin diálogo (botón de tema, letra y ancho de la paleta). Un fallo solo se avisa
  // En fila: con Ctrl+K repetido rápido, el último cambio es el que queda guardado
  let colaAjustes = Promise.resolve();
  function guardarAjustes(cambios) {
    colaAjustes = colaAjustes.then(async () => {
      const r = await api('POST', '/api/ajustes', { ajustes: cambios });
      if (!r.ok) mensaje('No se pudo guardar el ajuste: ' + errTxt(r), true);
    });
    return colaAjustes;
  }
  function aplicarAjustes(v) {
    Object.assign(AJ, v);
    aplicarTema(AJ.tema);
    const letra = AJ.letra, ancho = AJ.ancho === 'completo' ? 'completo' : +AJ.ancho;
    lsSet('editor_letra', String(letra)); lsSet('editor_ancho', String(ancho));   // copia para el arranque, antes de que responda el servidor
    if (EDI.letra !== letra || EDI.ancho !== ancho) { EDI.letra = letra; EDI.ancho = ancho; aplicarEditorVista(true); }
    cm.setOption('lineWrapping', AJ.ajuste_linea);
    cm.setOption('tabSize', AJ.tabulador);
    cm.setOption('indentUnit', AJ.sangria);
    cm.setOption('spellcheck', AJ.corrector);
    lsSet('editor_eq_previa', AJ.eq_previa ? '1' : '0');   // copia para el arranque
    if (EQ.activa !== AJ.eq_previa) { EQ.activa = AJ.eq_previa; if (EQ.activa) { olvidarFalloEq(); programarEq(); } else ocultarEq(); }
    if (!AJ.autoguardado) clearTimeout(autoTimer);
    programarDiag(0);
    programarBib();
  }
  // Al arrancar. La primera vez pasa al servidor lo que se eligió antes de existir Ajustes (tema, letra y ancho en localStorage)
  async function cargarAjustes() {
    const r = await api('GET', '/api/ajustes');
    if (!r.ok) return;   // sin servidor se queda lo de localStorage
    let d = r.data;
    const g = new Set(d.guardados || []), migrar = {};
    const t = lsGet('editor_tema'), l = lsGet('editor_letra'), a = lsGet('editor_ancho');
    if (!g.has('tema') && (t === 'claro' || t === 'oscuro')) migrar.tema = t;
    if (!g.has('letra') && /^\d{2}$/.test(l) && +l >= LETRA.min && +l <= LETRA.max && +l !== d.valores.letra) migrar.letra = +l;
    if (!g.has('ancho') && ['80', '100', 'completo'].includes(a)) migrar.ancho = a;
    if (!g.has('eq_previa') && lsGet('editor_eq_previa') === '0') migrar.eq_previa = false;
    if (Object.keys(migrar).length) {
      const m = await api('POST', '/api/ajustes', { ajustes: migrar });
      if (m.ok) d = m.data;
    }
    aplicarAjustes(d.valores);
  }

  const SECCIONES_AJ = [
    ['Apariencia', ['tema', 'letra', 'ancho']],
    ['Editor', ['ajuste_linea', 'tabulador', 'sangria', 'corrector', 'eq_previa', 'diagnostico_refs']],
    ['Guardado', ['autoguardado', 'autoguardado_espera']],
    ['Compilación', ['compilacion_max', 'sumatra']],
    ['Copias automáticas de cada fichero (Historial)', ['historial_cada', 'historial_copias']],
    ['Bibliografía', ['bib_cada']],
  ];
  const ETQ_OPC = { sistema: 'Como el sistema', claro: 'Claro', oscuro: 'Oscuro', 80: '80 caracteres', 90: '90 caracteres', 100: '100 caracteres', completo: 'Todo el ancho' };
  const AYUDA_AJ = {
    autoguardado: 'Si lo apagas, guarda con Ctrl+S. Lo escrito se conserva igualmente como borrador en el navegador.',
    compilacion_max: 'Para cada paso (LuaLaTeX, Biber, glosarios). Si se supera, la compilación se detiene.',
    sumatra: 'Vacío: el que trae la aplicación. Pega la ruta completa del programa SumatraPDF.exe.',
    historial_copias: 'De las anteriores se guarda la última de cada día. Si bajas el número, las que sobren se borran en la próxima copia.',
    bib_cada: 'Para ver las referencias que añadas desde Zotero u otro programa.',
  };
  const textoDef = (e) => (e.tipo === 'si_no' ? (e.def ? 'activado' : 'desactivado') : e.tipo === 'opcion' ? ETQ_OPC[e.def] || e.def : e.tipo === 'ruta' ? 'vacío' : String(e.def).replace('.', ','));

  // MiKTeX: cambia su configuración solo tras confirmarlo aquí. -> respuesta del servidor, o null si no se confirma
  async function arreglarMiktex() {
    const ok = await dialogoEncima('Cambiar la configuración de MiKTeX', el('div', null,
      el('p', { text: 'Se ejecutará en este equipo la orden:' }),
      el('p', null, el('code', { text: 'initexmf --set-config-value [MPM]AutoInstall=1' })),
      el('p', { text: 'MiKTeX descargará sin preguntar los paquetes que falten al compilar. Se puede deshacer en MiKTeX Console → Ajustes.' })),
    [{ texto: 'Cancelar', valor: false }, { texto: 'Sí, cambiar MiKTeX', valor: true, cls: 'primario' }]);
    if (!ok) return null;
    const r = await api('POST', '/api/miktex_autoinstalar', { confirmado: true }, 30000);
    return r.ok ? r.data : { ok: false, mensaje: errTxt(r) };
  }

  async function abrirAjustes() {
    const r = await api('GET', '/api/ajustes');
    if (!r.ok) { mensaje('No se pudieron leer los ajustes: ' + errTxt(r), true); return; }
    let d = r.data;
    const campos = {};
    const control = (k, e) => {
      const id = 'aj-' + k;
      if (e.tipo === 'opcion') return el('select', { id }, e.opciones.map((o) => el('option', { value: o, text: ETQ_OPC[o] || o })));
      if (e.tipo === 'si_no') return el('input', { id, type: 'checkbox' });
      if (e.tipo === 'ruta') return el('input', { id, type: 'text', spellcheck: 'false', autocomplete: 'off', placeholder: 'C:\\…\\SumatraPDF.exe' });
      return el('input', { id, type: 'number', min: e.min, max: e.max, step: e.tipo === 'decimal' ? '0.5' : '1' });
    };
    const rellenar = (v) => {
      for (const [k, c] of Object.entries(campos)) {
        if (c.type === 'checkbox') c.checked = !!v[k]; else c.value = String(v[k]);
      }
    };
    const cuerpo = el('div', { class: 'ajustes' });
    for (const [titulo, claves] of SECCIONES_AJ) {
      cuerpo.append(el('section', null, el('h4', { text: titulo }), claves.filter((k) => d.esquema[k]).map((k) => {
        const e = d.esquema[k], c = control(k, e);
        campos[k] = c;
        const rango = e.min !== undefined ? ' (entre ' + e.min + ' y ' + e.max + ')' : '';
        const ayuda = (AYUDA_AJ[k] ? AYUDA_AJ[k] + ' ' : '') + 'Por defecto: ' + textoDef(e) + rango + '.';
        return el('div', { class: 'aj-fila' }, el('label', { for: c.id, text: e.etq }), c, el('p', { class: 'ayuda', text: ayuda }));
      })));
    }
    let selPrincipal = null;
    if (d.proyecto) {
      const p = d.proyecto;
      selPrincipal = el('select', { id: 'aj-principal', disabled: p.candidatos.length < 2 }, p.candidatos.map((c) => el('option', { value: c, text: c })));
      selPrincipal.value = p.principal;
      cuerpo.append(el('section', null, el('h4', { text: 'Proyecto «' + p.nombre + '»' }),
        el('div', { class: 'aj-fila' }, el('label', { for: 'aj-principal', text: 'Documento principal' }), selPrincipal,
          el('p', { class: 'ayuda', text: p.candidatos.length < 2
            ? 'Es el único .tex con \\documentclass que puede serlo (main.tex tiene preferencia).'
            : 'El .tex que se compila. Al cambiarlo se recarga la página.' }))));
    }
    const notaMiktex = el('p', { class: 'ayuda', role: 'status' });
    cuerpo.append(el('section', null, el('h4', { text: 'MiKTeX' }),
      el('div', { class: 'aj-miktex' },
        el('p', { class: 'ayuda', text: 'Que MiKTeX descargue solo, sin preguntar, los paquetes que falten al compilar.' }),
        el('button', { id: 'aj-miktex', type: 'button', onclick: async (ev) => {
          const b = ev.currentTarget;
          b.disabled = true;
          try {
            const res = await arreglarMiktex();
            if (res) notaMiktex.textContent = res.mensaje;
          } finally { b.disabled = false; }
        } }, 'Arreglar…')), notaMiktex));
    rellenar(d.valores);
    const leidos = () => {
      const out = {};
      for (const [k, c] of Object.entries(campos)) {
        const v = c.type === 'checkbox' ? c.checked : c.value;
        if (String(v) !== String(d.valores[k])) out[k] = v;
      }
      return out;
    };
    const v = await dialogo('Ajustes', cuerpo, [
      {
        texto: 'Restablecer valores por defecto', valor: null, cls: 'peligro',
        alPulsar: async () => {
          const si = await dialogoEncima('Restablecer los ajustes', el('p', { text: 'Todos los ajustes vuelven a su valor por defecto. El documento principal del proyecto y MiKTeX no cambian.' }),
            [{ texto: 'Cancelar', valor: false }, { texto: 'Restablecer', valor: true, cls: 'peligro' }]);
          if (!si) return false;
          const x = await api('POST', '/api/ajustes', { restablecer: true });
          if (!x.ok) { errorDialogo(errTxt(x)); return false; }
          d = x.data;
          errorDialogo('');
          rellenar(d.valores);
          aplicarAjustes(d.valores);
          mensaje('Ajustes restablecidos');
          return false;
        },
      },
      { texto: 'Cancelar', valor: null },
      {
        texto: 'Guardar', valor: 'guardado', cls: 'primario',
        alPulsar: async () => {
          const cambios = leidos(), cuerpoPost = { ajustes: cambios };
          const nuevoPrincipal = selPrincipal && selPrincipal.value !== d.proyecto.principal ? selPrincipal.value : null;
          if (nuevoPrincipal) cuerpoPost.principal = nuevoPrincipal;
          if (!Object.keys(cambios).length && !nuevoPrincipal) return true;
          if (nuevoPrincipal && state.dirty) await guardar();
          const x = await api('POST', '/api/ajustes', cuerpoPost);
          if (!x.ok) { errorDialogo(errTxt(x)); return false; }
          aplicarAjustes(x.data.valores);
          if (nuevoPrincipal) { location.reload(); return false; }
          mensaje('Ajustes guardados');
          return true;
        },
      },
    ], true);
    if (v !== 'guardado') cm.refresh();
  }
  $('btn-ajustes').addEventListener('click', abrirAjustes);
  $('btn-ajustes-ini').addEventListener('click', abrirAjustes);

  // --- Ayuda de atajos (F1): sale de la misma lista que la paleta, más lo que solo existe en los manejadores de teclado
  const GRUPOS_ATAJOS = ['Escribir', 'Buscar', 'Ficheros', 'Compilar y PDF', 'Ventana', 'Otros'];
  const TIPOS_SIN_ATAJO = ['Acción', 'Navegar', 'Letra', 'Ancho'];
  const esAtajo = (a) => !TIPOS_SIN_ATAJO.includes(a.tipo.replace(/ ✓$/, ''));
  // Atajos que no son una acción de la paleta (cada uno verificado en su manejador)
  const ATAJOS_EXTRA = [
    { tipo: 'Ctrl+K', etq: 'Paleta de comandos y ficheros', grupo: 'Ventana' },
    { tipo: 'F3', etq: 'Coincidencia siguiente (con la búsqueda del fichero abierta)', grupo: 'Buscar' },
    { tipo: 'Mayús+F3', etq: 'Coincidencia anterior (con la búsqueda del fichero abierta)', grupo: 'Buscar' },
    { tipo: 'Enter / Mayús+Enter', etq: 'Siguiente o anterior coincidencia, en el campo de buscar', grupo: 'Buscar' },
    { tipo: 'Enter', etq: 'Reemplazar, en el campo «Reemplazar por»', grupo: 'Buscar' },
    { tipo: 'Esc', etq: 'Cerrar la búsqueda del fichero', grupo: 'Buscar' },
    { tipo: 'Ctrl+F', etq: 'Buscar en el PDF (con el foco en el PDF)', grupo: 'Buscar' },
    { tipo: 'Ctrl+clic', etq: 'Abrir la tabla, la etiqueta o la cita pulsada', grupo: 'Escribir' },
    { tipo: 'Ctrl+B / Ctrl+I', etq: 'Negrita o cursiva en la selección; al repetir se quita', grupo: 'Escribir' },
    { tipo: 'Mayús+F8', etq: 'Ir al error anterior', grupo: 'Compilar y PDF' },
    { tipo: 'Doble clic', etq: 'En el PDF: ir al código de esa palabra', grupo: 'Compilar y PDF' },
    { tipo: 'Supr', etq: 'Cerrar la pestaña de fichero con el foco', grupo: 'Ficheros' },
    { tipo: 'Clic central', etq: 'Cerrar una pestaña de fichero', grupo: 'Ficheros' },
    { tipo: 'F2', etq: 'Cambiar el nombre del fichero (con el foco en la lista de ficheros)', grupo: 'Ficheros' },
    { tipo: '← / → / Inicio / Fin', etq: 'Moverse entre las pestañas (con el foco en una)', grupo: 'Ventana' },
    { tipo: '← / →', etq: 'Cambiar el ancho de un panel (con el foco en su separador)', grupo: 'Ventana' },
  ];
  // «Ctrl+Mayús+F» -> <kbd>Ctrl</kbd>+<kbd>Mayús</kbd>+<kbd>F</kbd>; « / » separa alternativas
  function teclasKbd(tipo) {
    const out = [];
    tipo.split(' / ').forEach((alt, i) => {
      if (i) out.push(' o ');
      alt.split('+').forEach((t, j) => {
        if (j) out.push(el('span', { class: 'atajo-mas', text: '+' }));
        out.push(el('kbd', { text: t }));
      });
    });
    return out;
  }
  async function abrirAtajos() {
    const grupos = new Map(GRUPOS_ATAJOS.map((g) => [g, []]));
    for (const a of accionesTodas().filter(esAtajo).concat(ATAJOS_EXTRA)) grupos.get(grupos.has(a.grupo) ? a.grupo : 'Otros').push(a);
    // contenedor exterior: desplaza en vertical; interior: columnas CSS sin altura limitada
    const cuerpo = el('div', { class: 'atajos' }, el('div', { class: 'atajos-cols' },
      [...grupos].filter(([, l]) => l.length).map(([g, l]) => el('section', { class: 'atajos-grupo' },
        el('h4', { text: g }),
        el('dl', null, l.flatMap((a) => [el('dt', null, teclasKbd(a.tipo)), el('dd', { text: a.etq })]))))));
    const p = dialogo('Atajos de teclado', cuerpo, [{ texto: 'Ajustes', valor: 'ajustes' }, { texto: 'Diagnóstico del entorno', valor: 'diagnostico' }, { texto: 'Cerrar', valor: null }]);
    // si la lista no cabe se desplaza, y entonces el teclado debe poder llegar a ella
    const ajustar = () => {
      const desborda = cuerpo.scrollHeight > cuerpo.clientHeight + 1;
      if (desborda) { cuerpo.tabIndex = 0; cuerpo.setAttribute('role', 'region'); cuerpo.setAttribute('aria-label', 'Lista de atajos'); }
      else { cuerpo.removeAttribute('tabindex'); cuerpo.removeAttribute('role'); cuerpo.removeAttribute('aria-label'); }
    };
    ajustar();
    window.addEventListener('resize', ajustar);
    const v = await p;
    window.removeEventListener('resize', ajustar);
    if (v === 'diagnostico') diagnosticoEntorno();
    else if (v === 'ajustes') abrirAjustes();
  }

  // --- Guía de comandos LaTeX (Mayús+F1). El catálogo vive en static/guia_latex.js (window.GuiaLatex)
  async function abrirGuia() {
    let elegido = null;
    const q = el('input', { type: 'text', id: 'guia-q', placeholder: 'Buscar por comando o por uso: negrita, tabla, cita…', 'aria-label': 'Buscar un comando', autocomplete: 'off', spellcheck: 'false' });
    const lista = el('div', { class: 'guia-lista' });
    const elegir = (x) => {
      elegido = x;
      [...$('modal-botones').children].find((b) => b.textContent === 'Cerrar').click();
    };
    const pintar = () => {
      const grupos = window.GuiaLatex.buscar(q.value);
      lista.textContent = '';
      lista.scrollTop = 0;
      if (!grupos.length) lista.append(el('p', { class: 'vacio-nav', role: 'status', text: 'Ningún comando coincide.' }));
      for (const [g, l] of grupos) {
        lista.append(el('section', { class: l === window.GuiaLatex.RECOMENDADOS ? 'recomendados' : '' }, el('h4', { text: g }),
          ...l.map((x) => el('button', { type: 'button', class: 'guia-fila', onclick: () => elegir(x) },
            el('code', { text: window.GuiaLatex.muestra(x.tpl) }),
            el('span', { class: 'guia-uso' }, x.para, x.paq ? el('span', { class: 'guia-paq', text: ' Paquete: ' + x.paq + '.' }) : '')))));
      }
    };
    q.addEventListener('input', pintar);
    q.addEventListener('keydown', (e) => {
      if (e.key !== 'Enter' || e.isComposing || e.repeat || !q.value.trim()) return;
      const b = lista.querySelector('.guia-fila');
      if (b) { e.preventDefault(); b.click(); }
    });
    pintar();
    await dialogo('Comandos de LaTeX', el('div', { class: 'guia' }, q,
      el('p', { class: 'guia-pista', text: 'Pulsa un comando para insertarlo en el cursor. Si hay texto seleccionado, queda dentro.' }), lista), [{ texto: 'Cerrar', valor: null }]);
    if (elegido) insertarComando(elegido.tpl);
  }
  function insertarComando(tpl) {
    if (cm.getOption('readOnly')) { mensaje('No se ha insertado: abre antes un fichero editable.', true); return; }
    cm.operation(() => {   // un solo paso de Deshacer
      const sel = cm.getSelection();
      window.TesisAutocomplete.insertar(cm, tpl, cm.getCursor('from'), cm.getCursor('to'));
      if (sel && tpl.includes('|')) cm.replaceSelection(sel);
    });
    cm.focus();
  }

  // --- Paleta de comandos (Ctrl/Cmd+K)
  const normTxt = (s) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
  const clic = (id) => () => $(id).click();
  const verPanel = (n) => () => { abrirPanel('panel'); mostrarPanel(n); };
  const verLTab = (n) => () => { abrirPanel('arbol'); mostrarLTab(n); };
  // Todas las acciones, sin filtrar por `ok` (la ayuda de atajos las necesita todas).
  // tipo: el atajo de teclado, o 'Acción' / 'Navegar' / 'Letra' / 'Ancho' si no lo tiene.
  // grupo: sección de la ayuda de atajos (si falta, «Otros»). alias: términos antiguos que también encuentran la acción.
  function accionesTodas() {
    return [
      { etq: 'Compilar', tipo: 'Ctrl+Enter', grupo: 'Compilar y PDF', ic: 'i-play', run: clic('btn-compilar'), ok: () => !$('btn-compilar').disabled },
      { etq: 'Cambiar de motor: LuaLaTeX o pdfLaTeX', tipo: 'Acción', ic: 'i-cambio', run: clic('btn-motor'), ok: () => !$('btn-motor').disabled },
      { etq: 'Compilar sin imágenes de figuras (activar o desactivar)', tipo: 'Acción', ic: 'i-play', run: clic('chk-sin-img'), ok: () => !$('chk-sin-img').disabled },
      { etq: 'Exportar a Word', tipo: 'Acción', ic: 'i-fichero', run: clic('btn-word'), ok: () => !$('btn-word').disabled },
      { etq: 'Compilar solo este capítulo', tipo: 'Ctrl+Mayús+Enter', grupo: 'Compilar y PDF', ic: 'i-play', run: clic('btn-compilar-solo'), ok: () => state.tesis && !$('btn-compilar-solo').disabled },
      { etq: 'Limpiar y recompilar', tipo: 'Acción', ic: 'i-refrescar', run: clic('btn-limpiar'), ok: () => !$('btn-limpiar').disabled },
      { etq: 'Cancelar compilación', tipo: 'Acción', ic: 'i-alerta', run: clic('btn-cancelar'), ok: () => !$('btn-cancelar').hidden },
      { etq: 'Comprobar referencias', tipo: 'Acción', alias: 'refs', ic: 'i-check', run: clic('btn-refs'), ok: () => !$('btn-refs').disabled },
      { etq: 'Antes de entregar', tipo: 'Acción', alias: 'entregar revisar', ic: 'i-check', run: clic('btn-entregar'), ok: () => !$('btn-entregar').disabled },
      { etq: 'Guardar', tipo: 'Ctrl+S', grupo: 'Ficheros', ic: 'i-guardar', run: () => { guardar(); } },
      { etq: 'Buscar en este fichero', tipo: 'Ctrl+F', grupo: 'Buscar', ic: 'i-buscar', run: () => abrirBusqueda(false), ok: () => !!state.path },
      { etq: 'Reemplazar en este fichero', tipo: 'Ctrl+H', grupo: 'Buscar', ic: 'i-buscar', run: () => abrirBusqueda(true), ok: () => !!state.path },
      { etq: 'Ver esta línea en el PDF', tipo: 'Ctrl+J', grupo: 'Compilar y PDF', ic: 'i-fichero', run: () => irAlPdf(), ok: () => !!state.path && !!PDF.v },
      { etq: 'Buscar en el PDF', tipo: 'Acción', ic: 'i-buscar', run: abrirBusquedaPdf, ok: () => !!PDF.v },
      { etq: 'Comentar o descomentar líneas', tipo: 'Ctrl+/', grupo: 'Escribir', ic: 'i-lista', run: comentar, ok: () => !!state.path },
      { etq: 'Plegar o desplegar el bloque actual', tipo: 'Ctrl+Q', grupo: 'Escribir', ic: 'i-esquema', run: plegarAqui, ok: () => !!state.path },
      { etq: 'Plegar todas las secciones', tipo: 'Acción', ic: 'i-esquema', run: plegarTodo, ok: () => !!state.path },
      { etq: 'Desplegar todo', tipo: 'Acción', ic: 'i-esquema', run: () => cm.execCommand('unfoldAll'), ok: () => !!state.path },
      { etq: 'Cerrar este fichero', tipo: 'Alt+W', grupo: 'Ficheros', ic: 'i-fichero', run: () => cerrarFichero(state.path), ok: () => !!state.path },
      { etq: 'Fichero abierto siguiente', tipo: 'Alt+AvPág', grupo: 'Ficheros', ic: 'i-fichero', run: () => ficheroVecino(1), ok: () => abiertos.size > 1 },
      { etq: 'Fichero abierto anterior', tipo: 'Alt+RePág', grupo: 'Ficheros', ic: 'i-fichero', run: () => ficheroVecino(-1), ok: () => abiertos.size > 1 },
      { etq: 'Guardar versión (git)', tipo: 'Acción', alias: 'commit', ic: 'i-git', run: clic('btn-version') },
      { etq: 'Copia de seguridad del proyecto', tipo: 'Acción', alias: 'backup', ic: 'i-copia', run: clic('btn-copia'), ok: () => !$('btn-copia').disabled },
      { etq: 'Tabla desde CSV/Excel…', tipo: 'Acción', ic: 'i-tabla', run: clic('btn-tabla') },
      { etq: 'Figura desde script…', tipo: 'Acción', ic: 'i-grafica', run: clic('btn-figura') },
      { etq: 'Importar PNG…', tipo: 'Acción', ic: 'i-imagen', run: clic('btn-png') },
      { etq: 'Conmutar tema claro/oscuro', tipo: 'Acción', ic: 'i-luna', run: clic('btn-tema') },
      { etq: 'Vista previa de ecuaciones: activar/desactivar', tipo: 'Acción', alias: 'katex formulas matematicas', ic: 'i-lista', run: alternarEq },
      { etq: 'Letra más grande', tipo: 'Letra', ic: 'i-mas', run: () => cambiarLetra(1) },
      { etq: 'Letra más pequeña', tipo: 'Letra', ic: 'i-menos', run: () => cambiarLetra(-1) },
      { etq: 'Letra normal (' + LETRA.def + ' px)', tipo: 'Letra', ic: 'i-refrescar', run: () => ponerLetra(LETRA.def) },
      ...ANCHOS.map((a) => ({
        etq: 'Ancho del renglón: ' + a.txt, tipo: 'Ancho' + (EDI.ancho === a.v ? ' ✓' : ''), ic: 'i-lista', run: () => ponerAncho(a.v),
      })),
      { etq: 'Buscar en el proyecto', tipo: 'Ctrl+Mayús+F', grupo: 'Buscar', ic: 'i-buscar', run: abrirBuscar },
      { etq: 'Historial del fichero: comparar y restaurar', tipo: 'Acción', ic: 'i-reloj', run: clic('btn-historial'), ok: () => !!state.path },
      { etq: state.tesis ? 'Nuevo capítulo o apéndice' : 'Nuevo fichero', tipo: 'Acción', ic: 'i-mas', run: () => dialogoNuevo() },
      { etq: 'Cambiar el nombre del fichero abierto', tipo: 'Acción', ic: 'i-lapiz', run: () => dialogoRenombrar(state.path), ok: () => (state.ficheros || []).some((f) => f.path === state.path && f.renombrable) },
      { etq: 'Descargar el proyecto LaTeX (ZIP, Overleaf)', tipo: 'Acción', ic: 'i-descargar', run: clic('btn-zip') },
      { etq: 'Mostrar u ocultar el panel izquierdo', tipo: 'Alt+1', grupo: 'Ventana', ic: 'i-izq', run: () => alternarPanel('arbol') },
      { etq: 'Mostrar u ocultar el panel derecho', tipo: 'Alt+2', grupo: 'Ventana', ic: 'i-der', run: () => alternarPanel('panel') },
      { etq: 'Modo concentración', tipo: 'Alt+3', grupo: 'Ventana', ic: 'i-concentrar', run: () => concentrar() },
      { etq: 'Ir al error siguiente', tipo: 'F8', grupo: 'Compilar y PDF', ic: 'i-alerta', run: () => irAProblema(1) },
      { etq: 'Abrir la tabla, la etiqueta o la cita bajo el cursor', tipo: 'F12', grupo: 'Escribir', ic: 'i-fichero', run: () => irADestino(destinoEn(cm.getCursor())), ok: () => !!state.path },
      { etq: 'Renombrar la clave bajo el cursor (label, cita o sigla)…', tipo: 'Mayús+F2', grupo: 'Escribir', alias: 'renombrar label etiqueta cita sigla clave referencia', ic: 'i-lapiz', run: dialogoRenombrarClave, ok: () => !!state.path && /\.tex$/i.test(state.path) },
      { etq: 'Comandos de LaTeX: para qué sirve cada uno', tipo: 'Mayús+F1', grupo: 'Escribir', alias: 'guia ayuda latex chuleta lista ordenes', ic: 'i-comandos', run: abrirGuia },
      { etq: 'Atajos de teclado', tipo: 'F1', grupo: 'Ventana', ic: 'i-lista', run: abrirAtajos },
      { etq: 'Ajustes', tipo: 'Acción', alias: 'preferencias configuracion opciones tema letra autoguardado tabulador sumatra copias miktex', ic: 'i-ajustes', run: abrirAjustes },
      { etq: 'Exportar pendientes (TODOs)', tipo: 'Acción', alias: 'todo todos pendientes exportar imprimir autor', ic: 'i-lista', run: exportarPendientes, ok: () => !!PROYECTO },
      { etq: 'Diagnóstico del entorno', tipo: 'Acción', alias: 'diagnostico entorno programas instalacion miktex', ic: 'i-check', run: diagnosticoEntorno },
      { etq: 'Cambiar de proyecto o crear uno nuevo', tipo: 'Acción', ic: 'i-carpeta', run: clic('btn-proyectos') },
      { etq: 'Abrir un proyecto desde un ZIP…', tipo: 'Acción', alias: 'importar overleaf', ic: 'i-zip', run: abrirZip },
      { etq: 'Esquema del documento', tipo: 'Navegar', ic: 'i-esquema', run: verLTab('esquema') },
      { etq: 'Pendientes del proyecto', tipo: 'Navegar', alias: 'todo todos', ic: 'i-todo', run: verLTab('todos') },
      { etq: 'Ficheros', tipo: 'Navegar', ic: 'i-carpeta', run: verLTab('ficheros') },
      { etq: 'Ir a PDF', tipo: 'Navegar', ic: 'i-fichero', run: verPanel('pdf') },
      { etq: 'Ir a Compilación', tipo: 'Navegar', ic: 'i-lista', run: verPanel('build') },
      { etq: 'Ir al chat con Claude', tipo: 'Navegar', ic: 'i-chat', run: verPanel('chat') },
      { etq: 'Ir a Figuras y tablas', tipo: 'Navegar', ic: 'i-imagen', run: verLTab('recursos') },
    ];
  }
  function accionesPaleta() {
    return accionesTodas().filter((a) => !a.ok || a.ok());
  }
  function entradasPaleta() {
    const ficheros = (state.ficheros || []).map((f) => ({
      etq: f.path, tipo: 'Abrir fichero', ic: 'i-fichero', base: f.path.split('/').pop(),
      run: () => { openFile(f.path); },
    }));
    return accionesPaleta().concat(ficheros).map((e) => {
      e.n = normTxt(e.etq); e.nb = e.base ? normTxt(e.base) : ''; e.al = e.alias ? normTxt(e.alias) : ''; return e;
    });
  }
  // Puntuación (menor = mejor): prefijo, subcadena, alias (subcadena, peor que la de la etiqueta), subsecuencia; -1 = no coincide
  function puntuar(q, e) {
    if (!q) return 0;
    if (e.n.startsWith(q)) return 0;
    if (e.nb && e.nb.startsWith(q)) return 1;
    const i = e.n.indexOf(q);
    if (i >= 0) return 10 + i;
    const k0 = e.al ? e.al.indexOf(q) : -1;   // términos antiguos: «todo», «commit», «refs»
    if (k0 >= 0) return 500 + k0;
    let j = 0, ini = -1, fin = -1;
    for (let k = 0; k < e.n.length && j < q.length; k++) {
      if (e.n[k] === q[j]) { if (ini < 0) ini = k; fin = k; j++; }
    }
    return j < q.length ? -1 : 1000 + (fin - ini);
  }
  const PAL = { todas: [], vista: [], sel: 0, prev: null };
  function paletaAbierta() { return !$('paleta-fondo').hidden; }
  function abrirPaleta() {
    if (!$('modal-fondo').hidden || !$('inicio').hidden) return;   // hay un diálogo abierto
    PAL.prev = document.activeElement;
    PAL.todas = entradasPaleta();
    $('paleta-input').value = '';
    $('paleta-fondo').hidden = false;
    filtrarPaleta();
    $('paleta-input').focus();
  }
  function cerrarPaleta(devolverFoco) {
    $('paleta-fondo').hidden = true;
    if (devolverFoco !== false && PAL.prev && PAL.prev.focus) PAL.prev.focus();
  }
  function filtrarPaleta() {
    const q = normTxt($('paleta-input').value.trim());
    PAL.vista = PAL.todas.map((e, i) => ({ e, i, pt: puntuar(q, e) }))
      .filter((x) => x.pt >= 0).sort((a, b) => a.pt - b.pt || a.i - b.i).slice(0, 60).map((x) => x.e);
    PAL.sel = 0;
    pintarPaleta();
  }
  function pintarPaleta() {
    const ul = $('paleta-lista'); ul.textContent = '';
    if (!PAL.vista.length) { ul.append(el('li', { class: 'paleta-vacia', text: 'Sin coincidencias.' })); return; }
    PAL.vista.forEach((e, i) => {
      const li = el('li', { class: 'paleta-item', role: 'option', id: 'paleta-op-' + i, 'aria-selected': i === PAL.sel ? 'true' : 'false' },
        icono(e.ic), el('span', { class: 'p-etq', text: e.etq }), el('span', { class: 'p-tipo', text: e.tipo }));
      li.addEventListener('mousemove', () => { if (PAL.sel !== i) { PAL.sel = i; marcarPaleta(false); } });
      li.addEventListener('click', () => ejecutarPaleta(i));
      ul.append(li);
    });
    $('paleta-input').setAttribute('aria-activedescendant', 'paleta-op-' + PAL.sel);
  }
  function marcarPaleta(scroll) {
    [...$('paleta-lista').children].forEach((li, i) => li.setAttribute('aria-selected', i === PAL.sel ? 'true' : 'false'));
    $('paleta-input').setAttribute('aria-activedescendant', 'paleta-op-' + PAL.sel);
    const li = $('paleta-lista').children[PAL.sel];
    if (scroll && li) li.scrollIntoView({ block: 'nearest' });
  }
  function ejecutarPaleta(i) {
    const e = PAL.vista[i];
    if (!e) return;
    cerrarPaleta(true);
    e.run();
  }
  function iniciarPaleta() {
    const inp = $('paleta-input');
    inp.addEventListener('input', filtrarPaleta);
    inp.addEventListener('keydown', (e) => {
      const n = PAL.vista.length;
      if (e.key === 'ArrowDown') { e.preventDefault(); if (n) { PAL.sel = (PAL.sel + 1) % n; marcarPaleta(true); } }
      else if (e.key === 'ArrowUp') { e.preventDefault(); if (n) { PAL.sel = (PAL.sel - 1 + n) % n; marcarPaleta(true); } }
      else if (e.key === 'Enter') { e.preventDefault(); ejecutarPaleta(PAL.sel); }
      else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); cerrarPaleta(true); }
      else if (e.key === 'Tab') e.preventDefault();
    });
    $('paleta-fondo').addEventListener('mousedown', (e) => { if (e.target === $('paleta-fondo')) cerrarPaleta(true); });
    // Atajos globales en fase de captura: también con el foco dentro de CodeMirror
    document.addEventListener('keydown', (e) => {
      const k = (e.key || '').toLowerCase(), ctrl = e.ctrlKey || e.metaKey;
      const libre = $('modal-fondo').hidden && $('inicio').hidden && !paletaAbierta();
      const atajo = (f) => { e.preventDefault(); e.stopPropagation(); if (libre && !e.repeat) f(); };
      if (k === 'f1' && !ctrl && !e.altKey) { atajo(e.shiftKey ? abrirGuia : abrirAtajos); return; }
      if (e.altKey && !ctrl) {
        if (k === 'w') atajo(() => cerrarFichero(state.path));
        else if (k === 'pagedown') atajo(() => ficheroVecino(1));
        else if (k === 'pageup') atajo(() => ficheroVecino(-1));
        else if (!e.shiftKey && e.code === 'Digit1') atajo(() => alternarPanel('arbol'));
        else if (!e.shiftKey && e.code === 'Digit2') atajo(() => alternarPanel('panel'));
        else if (!e.shiftKey && e.code === 'Digit3') atajo(() => concentrar());
        return;
      }
      if (k === 'f2' && e.shiftKey && !ctrl && cm.hasFocus()) { atajo(dialogoRenombrarClave); return; }
      if (k === 'f12' && !ctrl && !e.shiftKey && cm.hasFocus()) { atajo(() => irADestino(destinoEn(cm.getCursor()))); return; }
      if (k === 'f8' && !ctrl) { atajo(() => irAProblema(e.shiftKey ? -1 : 1)); return; }
      if (k === 'f3' && !ctrl && busAbierta() && libre) { e.preventDefault(); e.stopPropagation(); buscarPaso(e.shiftKey ? -1 : 1); return; }
      if (!ctrl || e.altKey) return;
      // Por carácter y no por tecla: en el teclado español «/» es Mayús+7
      if (cm.hasFocus() && k === '/') { atajo(comentar); return; }
      if (cm.hasFocus() && k === 'q' && !e.shiftKey) { atajo(plegarAqui); return; }
      if (k === 'enter') { atajo(() => $(e.shiftKey ? 'btn-compilar-solo' : 'btn-compilar').click()); return; }
      if (k === 'f' && !e.shiftKey) {
        atajo(() => ($('panel-pdf').contains(document.activeElement) && PDF.v ? abrirBusquedaPdf() : abrirBusqueda()));
        return;
      }
      if (k === 'j' && !e.shiftKey) { atajo(() => irAlPdf()); return; }
      if (k === 'h' && !e.shiftKey) { atajo(() => abrirBusqueda(true)); return; }
      if (k === 'k' && !e.shiftKey) {
        e.preventDefault(); e.stopPropagation();
        if (paletaAbierta()) cerrarPaleta(true); else abrirPaleta();
      } else if (k === 'f' && e.shiftKey) {
        e.preventDefault(); e.stopPropagation();
        if (paletaAbierta()) cerrarPaleta(false);
        abrirBuscar();
      }
    }, true);
  }

  /* ===================== 12d. Vista previa de ecuaciones (KaTeX local, sin compilar) ===================== */
  // La lógica de detección vive en static/ecuaciones.js (window.TesisEcuaciones); KaTeX se carga la primera vez que hace falta
  const EQ = { activa: lsGet('editor_eq_previa') !== '0', globo: null, timer: null, carga: null, fallo: null, nodos: [], n: 0, vis: false, esc: null, macros: new WeakMap() };
  const EQ_MAX_LINEAS = 200, EQ_MAX_CARACTERES = 4000;
  // Carga el CSS y el script una sola vez. Si falla, el fallo se guarda y no se reintenta hasta reactivar la vista previa
  function cargarKatex() {
    if (EQ.fallo) return Promise.reject(EQ.fallo);
    if (EQ.carga) return EQ.carga;
    EQ.carga = new Promise((ok, mal) => {
      let faltan = 2;
      const fallar = (m) => { if (!EQ.fallo) { EQ.fallo = new Error(m); mal(EQ.fallo); } };
      const listo = () => { if (--faltan === 0) { if (window.katex) ok(window.katex); else fallar('KaTeX no se inicializó'); } };
      const css = el('link', { rel: 'stylesheet', href: 'static/vendor/katex/katex.min.css' });
      const js = el('script', { src: 'static/vendor/katex/katex.min.js' });
      css.onload = listo; js.onload = listo;
      css.onerror = () => fallar('no se pudo cargar static/vendor/katex/katex.min.css');
      js.onerror = () => fallar('no se pudo cargar static/vendor/katex/katex.min.js');
      EQ.nodos = [css, js];
      document.head.append(css, js);
    });
    EQ.carga.catch(() => { /* ya se avisa en el globo */ });
    return EQ.carga;
  }
  function olvidarFalloEq() {
    if (!EQ.fallo) return;
    EQ.nodos.forEach((n) => n.remove());
    EQ.nodos = []; EQ.carga = null; EQ.fallo = null;
  }
  function globoEq() {
    if (!EQ.globo) { EQ.globo = el('div', { class: 'eq-globo', role: 'status', 'aria-live': 'polite', hidden: true }); document.body.append(EQ.globo); }
    return EQ.globo;
  }
  function ocultarEq() {
    EQ.n++; EQ.vis = false; clearTimeout(EQ.timer);
    if (EQ.globo) EQ.globo.hidden = true;
  }
  function soltarEsc() { if (EQ.esc) { EQ.esc.clear(); EQ.esc = null; } }
  // Macros de cada documento abierto, guardadas hasta que ese documento cambie (changeGeneration); el actual gana
  function macrosDe(doc) {
    const g = doc.changeGeneration();
    let c = EQ.macros.get(doc);
    if (!c || c.g !== g) { c = { g, m: window.TesisEcuaciones.parsearMacros(doc.getValue()) }; EQ.macros.set(doc, c); }
    return c.m;
  }
  function macrosEq() {
    const doc = cm.getDoc();
    const todas = [window.TesisEcuaciones.BASE];
    for (const [p, e] of abiertos) if (e.doc && e.doc !== doc && /\.(tex|sty|cls)$/i.test(p)) todas.push(macrosDe(e.doc));
    todas.push(macrosDe(doc));
    return Object.assign({}, ...todas);
  }
  // Solo se mira el párrafo del cursor (una línea en blanco corta cualquier fórmula), con un tope de líneas a cada lado
  function ventanaEq() {
    const cur = cm.getCursor('head'), blanca = (l) => !cm.getLine(l).trim();
    let l0 = cur.line, l1 = cur.line;
    while (l0 > 0 && cur.line - l0 < EQ_MAX_LINEAS && !blanca(l0 - 1)) l0--;
    while (l1 < cm.lastLine() && l1 - cur.line < EQ_MAX_LINEAS && !blanca(l1 + 1)) l1++;
    const ini = { line: l0, ch: 0 };
    return { l0, texto: cm.getRange(ini, { line: l1, ch: cm.getLine(l1).length }), pos: cm.getRange(ini, cur).length };
  }
  const posEnVentana = (texto, i, l0) => { const ls = texto.slice(0, i).split('\n'); return { line: l0 + ls.length - 1, ch: ls[ls.length - 1].length }; };
  // Bajo la línea del cursor; arriba si no cabe o si el autocompletado ocupa el sitio de abajo; fuera de vista se oculta
  function colocarEq(g) {
    const c = cm.cursorCoords(cm.getCursor('head'), 'window');
    const r = cm.getScrollerElement().getBoundingClientRect();
    if (c.bottom < r.top || c.top > r.bottom) { g.hidden = true; return; }
    g.hidden = false;
    const w = g.offsetWidth, h = g.offsetHeight;
    const arriba = !!cm.state.completionActive || (c.bottom + 6 + h > window.innerHeight - 8 && c.top - 6 - h > 8);
    g.style.top = Math.max(8, arriba ? c.top - 6 - h : c.bottom + 6) + 'px';
    g.style.left = Math.max(8, Math.min(c.left, window.innerWidth - w - 8)) + 'px';
  }
  async function actualizarEq() {
    const n = ++EQ.n;
    const E = window.TesisEcuaciones;
    if (!EQ.activa || !E || !state.path || !/\.tex$/i.test(state.path) || !cm.hasFocus()) { ocultarEq(); return; }
    const v = ventanaEq();
    const r = E.buscarMatematicas(v.texto, v.pos);
    if (!r) { soltarEsc(); ocultarEq(); return; }
    if (EQ.esc) {   // se cerró con Esc: no vuelve hasta salir de estas matemáticas
      const ini = posEnVentana(v.texto, r.ini, v.l0), q = EQ.esc.find();
      if (q && q.line === ini.line && q.ch === ini.ch) { ocultarEq(); return; }
      soltarEsc();
    }
    const p = E.preparar(v.texto, r);
    if (!p.tex) { ocultarEq(); return; }
    let ka = null, fallo = null;
    if (p.tex.length <= EQ_MAX_CARACTERES) {
      try { ka = await cargarKatex(); } catch (x) { fallo = 'no se pudo cargar KaTeX (' + (x.message || x) + ')'; }
      if (n !== EQ.n) return;   // el cursor se movió mientras cargaba
    }
    const g = globoEq();
    g.textContent = '';
    let aviso = null;
    if (p.tex.length > EQ_MAX_CARACTERES) aviso = 'Ecuación demasiado larga para la vista previa';
    else if (!fallo) {
      const cuerpo = el('div', { class: 'eq-cuerpo' });
      try {
        ka.render(p.tex, cuerpo, { displayMode: p.display, throwOnError: true, trust: false, strict: 'ignore', maxSize: 1000, maxExpand: 1000, macros: macrosEq() });
        g.className = 'eq-globo';
        g.append(cuerpo);
      } catch (x) { fallo = String((x && x.message) || x); }
    }
    if (aviso || fallo) {
      g.className = 'eq-globo error';
      g.append(el('div', { class: 'eq-msg', text: aviso || ('KaTeX no puede dibujar esta ecuación: ' + fallo) }),
        el('div', { class: 'eq-nota', text: 'La compilación real con LaTeX puede ir bien: KaTeX no conoce todos los paquetes ni todas las órdenes.' }));
    }
    EQ.vis = true; EQ.ini = posEnVentana(v.texto, r.ini, v.l0);
    colocarEq(g);
    // las fuentes de KaTeX llegan después de dibujar: al cambiar el tamaño, se recoloca
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => { if (n === EQ.n && EQ.vis) colocarEq(g); });
  }
  function programarEq() { clearTimeout(EQ.timer); EQ.timer = setTimeout(actualizarEq, 150); }
  function alternarEq() {
    EQ.activa = !EQ.activa;
    AJ.eq_previa = EQ.activa;
    lsSet('editor_eq_previa', EQ.activa ? '1' : '0');
    guardarAjustes({ eq_previa: EQ.activa });
    if (EQ.activa) { olvidarFalloEq(); programarEq(); } else ocultarEq();
    mensaje('Vista previa de ecuaciones ' + (EQ.activa ? 'activada' : 'desactivada'));
  }
  function iniciarEcuaciones() {
    cm.on('cursorActivity', programarEq);
    cm.on('change', programarEq);
    cm.on('focus', programarEq);
    cm.on('blur', ocultarEq);
    cm.on('swapDoc', () => { soltarEsc(); ocultarEq(); });
    cm.on('scroll', () => { if (EQ.vis && EQ.globo) colocarEq(EQ.globo); });
    cm.on('keydown', (c, e) => {
      if (e.key === 'Escape' && EQ.vis) { soltarEsc(); EQ.esc = cm.setBookmark(EQ.ini, { insertLeft: true }); ocultarEq(); }
    });
  }

  // --- Palabras de sesión y meta diaria (diferencias respecto a líneas base; sin IA)
  const WC = { total: null, sesion: null, base: null };
  const p2 = (n) => String(n).padStart(2, '0');
  function hoyISO() { const d = new Date(); return d.getFullYear() + '-' + p2(d.getMonth() + 1) + '-' + p2(d.getDate()); }
  const signado = (n) => (n >= 0 ? '+' : '') + n;
  const claveDia = () => 'editor_wc_dia:' + state.raiz;
  function leerMeta() { const v = parseInt(lsGet('editor_meta'), 10); return v > 0 ? v : 500; }
  async function refrescarMeta() {
    const r = await api('GET', '/api/wordcount');
    if (!r.ok || typeof r.data.palabras !== 'number') return;
    const total = r.data.palabras;
    if (WC.sesion === null) WC.sesion = total;
    let dia = null;
    try { dia = JSON.parse(lsGet(claveDia())); } catch (e) { dia = null; }
    const hoy = hoyISO();
    if (!dia || dia.fecha !== hoy || typeof dia.base !== 'number') {
      dia = { fecha: hoy, base: total };
      lsSet(claveDia(), JSON.stringify(dia));
    }
    WC.total = total; WC.base = dia.base;
    pintarMeta();
  }
  function pintarMeta() {
    if (WC.total === null) return;
    const meta = leerMeta(), hoy = WC.total - WC.base, ses = WC.total - WC.sesion;
    const pct = Math.max(0, Math.min(100, Math.round(hoy / meta * 100)));
    $('estado-meta-txt').textContent = signado(hoy) + ' hoy / meta ' + meta;
    $('meta-relleno').style.width = pct + '%';
    $('meta-barra').setAttribute('aria-valuenow', String(pct));
    const m = $('estado-meta');
    m.classList.toggle('cumplida', hoy >= meta);
    m.classList.toggle('neg', hoy < 0);
    m.title = signado(ses) + ' sesión · ' + WC.total + ' palabras en total (capítulos, apéndices y preliminares) · clic para cambiar la meta diaria';
  }
  async function cambiarMeta() {
    const inp = el('input', { type: 'text', id: 'meta-valor', value: String(leerMeta()), inputmode: 'numeric', autocomplete: 'off' });
    let n = 0;
    await dialogo('Meta diaria de palabras', el('label', { class: 'campo' }, 'Palabras que quieres escribir cada día', inp), [
      { texto: 'Cancelar', valor: 'no' },
      {
        texto: 'Guardar', valor: 'ok', cls: 'primario',
        alPulsar: () => {
          n = /^\s*\d+\s*$/.test(inp.value) ? parseInt(inp.value, 10) : 0;
          if (n > 0) return true;
          errorDialogo('La meta debe ser un número mayor que 0.');
          return false;
        },
      },
    ]).then((v) => { if (v !== 'ok') n = 0; });
    if (!n) return;
    lsSet('editor_meta', String(n));
    pintarMeta();
  }
  function iniciarMeta() {
    const m = $('estado-meta');
    m.addEventListener('click', cambiarMeta);
    m.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); cambiarMeta(); } });
    $('estado-meta-txt').textContent = '+0 hoy / meta ' + leerMeta();
    setInterval(refrescarMeta, 60000);
  }

  /* ===================== 12d. Figuras y tablas, importar PNG ===================== */
  state.recursos = null;
  state.recSel = null;
  let recTimer = null;
  const urlRecurso = (it) => '/api/recurso?path=' + encodeURIComponent(it.ruta)
    + '&t=' + encodeURIComponent(TOKEN) + '&p=' + PROYECTO + '&v=' + Math.floor(it.mtime || 0);
  const EXT_MINIATURA = ['png', 'jpg', 'jpeg'];
  const EXT_TEXTO = ['tex', 'csv', 'svg'];
  function tamanoLegible(b) {
    if (b < 1024) return b + ' B';
    if (b < 1024 * 1024) return (b / 1024).toFixed(1) + ' KB';
    return (b / 1024 / 1024).toFixed(1) + ' MB';
  }
  function programarRecursos() {
    if (state.recursos === null) return;   // aún no se ha abierto la pestaña
    clearTimeout(recTimer);
    recTimer = setTimeout(cargarRecursos, 600);
  }
  async function cargarRecursos() {
    const r = await api('GET', '/api/recursos');
    if (!r.ok) { $('recursos-contador').textContent = 'Error: ' + errTxt(r); return; }
    state.recursos = Array.isArray(r.data) ? r.data : [];
    if (state.recSel && !state.recursos.some((x) => x.ruta === state.recSel)) state.recSel = null;
    pintarRecursos();
  }
  // Los recursos que pasan el filtro del campo
  function recursosVisibles() {
    const todos = state.recursos || [], q = normTxt($('recursos-filtro').value.trim());
    return q ? todos.filter((x) => normTxt([x.ruta, ...(x.etiquetas || [])].join(' ')).includes(q)) : todos;
  }
  function pintarRecursos() {
    const todos = state.recursos || [], cont = $('lista-recursos');
    const q = normTxt($('recursos-filtro').value.trim());
    const lista = recursosVisibles();
    cont.textContent = '';
    // estado vacío: con filtro sin resultados, el texto tecleado (textContent: nada se interpreta como HTML)
    $('recursos-vacio').textContent = todos.length && !lista.length
      ? 'Ningún resultado para “' + $('recursos-filtro').value.trim() + '”.' : 'Sin figuras ni tablas.';
    $('recursos-contador').textContent = todos.length
      ? (q ? lista.length + ' de ' + todos.length : todos.length) + (todos.length === 1 ? ' fichero' : ' ficheros')
      : 'Figuras y tablas';
    const grupos = new Map();
    for (const it of lista) { if (!grupos.has(it.carpeta)) grupos.set(it.carpeta, []); grupos.get(it.carpeta).push(it); }
    for (const [carpeta, items] of grupos) {
      const det = el('details', { class: 'nav-grupo rec-grupo', open: true },
        el('summary', { text: carpeta + ' (' + items.length + ')' }));
      for (const it of items) det.append(filaRecurso(it));
      cont.append(det);
    }
    pintarPrevia();
  }
  function filaRecurso(it) {
    const mini = el('span', { class: 'rec-miniatura' });
    if (EXT_MINIATURA.includes(it.ext)) mini.append(el('img', { src: urlRecurso(it), alt: '', loading: 'lazy' }));
    else mini.append(icono(it.ext === 'tex' || it.ext === 'csv' ? 'i-tabla' : 'i-fichero'));
    const etq = (it.etiquetas || []).length ? it.etiquetas.join(', ') : 'sin etiqueta';
    const uso = it.usados ? 'usado en ' + it.usados + (it.usados === 1 ? ' fichero' : ' ficheros') : 'sin referencias';
    const f = filaNav('rec-item' + (it.ruta === state.recSel ? ' activa' : ''),
      () => seleccionarRecurso(it.ruta),
      mini,
      el('span', { class: 'rec-info' },
        el('span', { class: 'rec-nombre', text: it.nombre + '.' + it.ext }),
        el('span', { class: 'rec-meta', text: tamanoLegible(it.bytes) + ' · ' + uso + ' · ' + etq })));
    f.dataset.ruta = it.ruta;
    f.title = it.ruta + '\n' + tamanoLegible(it.bytes) + ' · ' + uso + ' · ' + etq;   // la fila recorta lo que no cabe
    f.addEventListener('dblclick', () => insertarRecurso(it, false));
    return f;
  }
  function seleccionarRecurso(ruta) {
    state.recSel = ruta;
    document.querySelectorAll('#lista-recursos .rec-item').forEach((n) => n.classList.toggle('activa', n.dataset.ruta === ruta));
    pintarPrevia();
  }
  async function textoRecurso(it) {
    try {
      const r = await fetch(urlRecurso(it), { headers: cabeceras() });
      if (!r.ok) return 'Error HTTP ' + r.status;
      const t = await r.text();
      return t.length > 4000 ? t.slice(0, 4000) + '\n… (recortado a 4000 caracteres)' : t;
    } catch (e) { return 'Sin conexión con el servidor: ' + e.message; }
  }
  function pintarPrevia() {
    const cont = $('recursos-previa');
    // la vista previa solo se ve si el recurso elegido está en la lista filtrada; state.recSel no se pierde
    const it = recursosVisibles().find((x) => x.ruta === state.recSel);
    cont.textContent = '';
    cont.hidden = !it;
    if (!it) return;
    cont.append(
      el('div', { class: 'rec-ruta', text: it.ruta }),
      el('div', { class: 'rec-acciones' },
        el('button', { text: 'Insertar', title: 'Inserta la referencia en el cursor del editor', disabled: !it.insertar, onclick: () => insertarRecurso(it, false) }),
        el('button', { text: 'Insertar entorno', title: 'Inserta el entorno completo (\\caption vacío para que lo escribas tú)', disabled: !it.entorno, onclick: () => insertarRecurso(it, true) }),
        el('button', { text: 'Copiar etiqueta', title: 'Copia la etiqueta existente o la sugerida', onclick: () => copiarEtiqueta(it) })));
    if (EXT_MINIATURA.includes(it.ext)) {
      cont.append(el('img', { src: urlRecurso(it), alt: 'Vista previa de ' + it.ruta }));
    } else if (it.ext === 'pdf') {
      cont.append(el('iframe', { src: urlRecurso(it), title: 'Vista previa de ' + it.ruta }));
    } else if (EXT_TEXTO.includes(it.ext)) {
      const pre = el('pre', { text: 'Cargando…' });
      cont.append(pre);
      textoRecurso(it).then((t) => { if (state.recSel === it.ruta) pre.textContent = t; });
    } else {
      cont.append(el('p', { class: 'ayuda', text: 'Sin vista previa para este tipo de fichero.' }));
    }
  }
  function insertarRecurso(it, entorno) {
    const txt = entorno ? it.entorno : it.insertar;
    if (!txt) { mensaje('Este tipo de fichero no se puede insertar.', true); return; }
    if (!state.path) { mensaje('Abre un fichero primero.', true); return; }
    insertarEnCursor(txt);
  }
  async function copiarTexto(t) {
    try { await navigator.clipboard.writeText(t); return true; } catch (e) { /* sin permiso: alternativa */ }
    const ta = el('textarea', { style: 'position:fixed;left:-9999px;top:0', 'aria-hidden': 'true' });
    ta.value = t;
    document.body.append(ta);
    ta.select();
    let ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
    ta.remove();
    return ok;
  }
  async function copiarEtiqueta(it) {
    const existente = (it.etiquetas || [])[0];
    const etq = existente || it.etiqueta_sugerida;
    if (await copiarTexto(etq)) mensaje('Etiqueta copiada: ' + etq + (existente ? '' : ' (sugerida, aún no existe en el proyecto)'));
    else mensaje('No se pudo copiar al portapapeles. Etiqueta: ' + etq, true);
  }
  function iniciarRecursos() {
    $('btn-recursos-tabla').addEventListener('click', () => $('btn-tabla').click());
    $('btn-recursos-figura').addEventListener('click', () => $('btn-figura').click());
    $('btn-recursos-png').addEventListener('click', () => $('btn-png').click());
    $('btn-recursos-refrescar').addEventListener('click', cargarRecursos);
    $('recursos-filtro').addEventListener('input', pintarRecursos);
    $('btn-png').addEventListener('click', dialogoPNG);
  }

  // --- Importar PNG: carpeta capNN, nombre saneado, confirmación explícita antes de sobrescribir
  const capDeFichero = (p) => { const m = /^capitulos\/(\d{2})_/.exec(p || ''); return m ? 'cap' + m[1] : ''; };
  function capsConocidos() {
    const s = new Set();
    for (const f of state.ficheros || []) { const m = /^capitulos\/(\d{2})_/.exec(f.path); if (m) s.add('cap' + m[1]); }
    for (const r of state.recursos || []) { const m = /^figuras\/(cap\d{2})(?:\/|$)/.exec(r.carpeta); if (m) s.add(m[1]); }
    return [...s].sort();
  }
  const sanearNombrePng = (n) => normTxt(String(n || '').replace(/\.png$/i, ''))
    .replace(/[^a-z0-9_-]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 100) || 'figura';
  const MAX_PNG = 20 * 1024 * 1024;
  function leerBase64(file) {
    return new Promise((ok, mal) => {
      const fr = new FileReader();
      fr.onload = () => ok(String(fr.result).split(',')[1] || '');
      fr.onerror = () => mal(fr.error);
      fr.readAsDataURL(file);
    });
  }

  // inicial: un archivo ya elegido (pegado o soltado en el editor). Entonces la figura se inserta sola al importar
  async function dialogoPNG(inicial) {
    const prev = { carpeta: capDeFichero(state.path), nombre: '', file: null, url: null, b64: null };
    if (inicial) {
      const t = new Date(), n2 = (x) => String(x).padStart(2, '0');
      prev.file = inicial; prev.url = URL.createObjectURL(inicial);
      // las capturas del portapapeles se llaman todas «image.png»: se les da un nombre que no choque
      prev.nombre = prev.auto = /^image\.png$/i.test(inicial.name) ? 'imagen_' + t.getFullYear() + n2(t.getMonth() + 1) + n2(t.getDate()) + '_' + n2(t.getHours()) + n2(t.getMinutes()) + n2(t.getSeconds())
        : sanearNombrePng(inicial.name);
    }
    let error = '';
    let resultado = null;
    try {
      for (;;) {
        const info = el('p', { class: 'ayuda', text: prev.file ? 'Archivo: ' + prev.file.name + ' (' + tamanoLegible(prev.file.size) + ')' : 'Ningún archivo elegido.' });
        const vista = el('img', { class: 'png-previa', alt: 'Vista previa del PNG', src: prev.url || null, hidden: !prev.url });
        const inpFile = el('input', { type: 'file', id: 'png-archivo', accept: 'image/png' });
        const campoNombre = el('input', { type: 'text', id: 'png-nombre', placeholder: 'mapa_costa', value: prev.nombre, autocomplete: 'off' });
        inpFile.addEventListener('change', () => {
          const f = inpFile.files && inpFile.files[0];
          if (!f) return;
          if (!/\.png$/i.test(f.name) && f.type !== 'image/png') { errorDialogo('El archivo debe ser un PNG.'); return; }
          if (f.size > MAX_PNG) { errorDialogo('El PNG supera 20 MB (' + tamanoLegible(f.size) + ').'); return; }
          errorDialogo('');
          if (prev.url) URL.revokeObjectURL(prev.url);
          const autoAnt = prev.auto ?? (prev.file ? sanearNombrePng(prev.file.name) : '');   // el que se puso solo, no el que se haya escrito
          prev.file = f; prev.b64 = null; prev.auto = sanearNombrePng(f.name);
          prev.url = URL.createObjectURL(f);
          vista.src = prev.url; vista.hidden = false;
          info.textContent = 'Archivo: ' + f.name + ' (' + tamanoLegible(f.size) + ')';
          if (!campoNombre.value.trim() || campoNombre.value === autoAnt) campoNombre.value = prev.auto;
        });
        const cuerpo = el('div', null,
          el('datalist', { id: 'png-caps' }, ...capsConocidos().map((c) => el('option', { value: c }))),
          el('label', { class: 'campo' }, 'Archivo PNG (máx. 20 MB)', inpFile),
          info,
          el('label', { class: 'campo' }, state.tesis ? 'Carpeta destino (figuras/capNN)' : 'Subcarpeta de figuras/, con la forma capNN (opcional)',
            el('input', { type: 'text', id: 'png-carpeta', placeholder: 'cap03', value: prev.carpeta, list: 'png-caps', autocomplete: 'off' })),
          el('label', { class: 'campo' }, 'Nombre del fichero (sin .png; letras minúsculas, números, _ y -)', campoNombre),
          vista);
        const p = dialogo('Importar PNG', cuerpo, [
          { texto: 'Cancelar', valor: 'no' },
          {
            texto: 'Importar', valor: 'ok', cls: 'primario',
            alPulsar: async () => {
              const carpeta = $('png-carpeta').value.trim(), nombre = $('png-nombre').value.trim();
              if (!prev.file) { errorDialogo('Elige un archivo PNG.'); return false; }
              if (!/^cap\d{2}$/.test(carpeta) && (carpeta || state.tesis)) { errorDialogo('La carpeta debe ser capNN, con dos dígitos (p. ej. cap03).'); return false; }
              if (!/^[a-z0-9_-]+$/.test(nombre)) { errorDialogo('El nombre solo admite minúsculas, números, _ y -.'); return false; }
              prev.carpeta = carpeta; prev.nombre = nombre;
              return true;
            },
          },
        ]);
        errorDialogo(error);   // dialogo() ya montó la ventana: muestra el error del intento anterior
        error = '';
        if ((await p) !== 'ok') return;
        if (prev.b64 === null) {
          try { prev.b64 = await leerBase64(prev.file); } catch (e) { error = 'No se pudo leer el archivo.'; continue; }
        }
        const cuerpoReq = { carpeta: prev.carpeta, nombre: prev.nombre, datos_b64: prev.b64, sobrescribir: false };
        let r = await api('POST', '/api/import_png', cuerpoReq);
        if (r.status === 409 && r.data.existe) {
          const dec = await dialogo('El fichero ya existe',
            el('p', { text: 'Ya existe ' + (r.data.fichero || ('figuras/' + (prev.carpeta ? prev.carpeta + '/' : '') + prev.nombre + '.png')) + '. ¿Sobrescribir?' }),
            [
              { texto: 'Sobrescribir', valor: 'sobrescribir', cls: 'peligro' },
              { texto: 'Cambiar nombre', valor: 'renombrar' },
              { texto: 'Cancelar', valor: 'cancelar' },
            ]);
          if (dec === 'renombrar') continue;
          if (dec !== 'sobrescribir') return;
          r = await api('POST', '/api/import_png', { ...cuerpoReq, sobrescribir: true });
        }
        if (!r.ok) { error = errTxt(r); continue; }
        resultado = r.data;
        break;
      }
    } finally {
      if (prev.url) URL.revokeObjectURL(prev.url);
    }
    cargarRecursos();
    const d = resultado;
    if (inicial) {
      if (!state.path) mensaje('Abre un fichero primero para insertar el entorno.', true);
      else insertarEnCursor(d.entorno);
      return;
    }
    const nota = el('p', { class: 'ayuda', text: 'Entorno propuesto. El \\caption{} queda vacío: lo escribes tú.' });
    const acc = await dialogo(d.sobrescrito ? 'PNG sobrescrito' : 'PNG importado',
      el('div', null, el('p', { text: d.fichero + ' (' + tamanoLegible(d.bytes) + ')' }), el('pre', { text: d.entorno }), nota),
      [
        { texto: 'Cerrar', valor: 'cerrar' },
        {
          texto: 'Copiar', valor: 'copiar',
          alPulsar: async () => {
            nota.textContent = (await copiarTexto(d.entorno)) ? 'Copiado al portapapeles.' : 'No se pudo copiar al portapapeles.';
            return false;
          },
        },
        { texto: 'Insertar en el cursor', valor: 'insertar', cls: 'primario' },
      ]);
    if (acc === 'insertar') {
      if (!state.path) mensaje('Abre un fichero primero para insertar el entorno.', true);
      else insertarEnCursor(d.entorno);
    }
  }

  // Pegar o soltar una imagen en el editor abre «Importar PNG» con ella ya elegida. Pegar texto, aunque lleve también una imagen
  // (una celda de Excel), sigue siendo pegar texto
  function alLlegarImagen(ed, e) {
    const dt = e.clipboardData || e.dataTransfer;
    if (!dt || cm.getOption('readOnly') || (e.clipboardData && dt.getData('text/plain'))) return;
    const f = [...(dt.files || [])].find((x) => /^image\//.test(x.type) || /\.(png|jpe?g|gif|bmp|webp|svg)$/i.test(x.name));
    if (!f) return;
    e.preventDefault();
    if (f.type !== 'image/png' && !/\.png$/i.test(f.name)) { mensaje('Solo se pueden importar imágenes PNG.', true); return; }
    if (f.size > MAX_PNG) { mensaje('El PNG supera 20 MB (' + tamanoLegible(f.size) + ').', true); return; }
    if (!/\.tex$/i.test(state.path || '')) { mensaje('Abre un fichero .tex para insertar la imagen.', true); return; }
    dialogoPNG(f);
  }
  cm.on('paste', alLlegarImagen);
  cm.on('drop', alLlegarImagen);

  function iniciarNavegacion() {
    iniciarLTabs();
    iniciarRecursos();
    iniciarPaleta();
    iniciarMeta();
    iniciarBusqueda();
    iniciarControlesPdf();
    cm.on('change', () => programarEsquema());
    cm.on('cursorActivity', () => resaltarEsquemaActivo(false));
  }

  /* ===================== 12c. Inicio: proyectos y plantillas ===================== */
  const INI = { datos: null, elegida: null, ocupado: false };
  function iniError(txt) { $('ini-error').textContent = txt || ''; $('ini-error').hidden = !txt; }
  async function mostrarInicio(datos) {
    if (!datos) {
      const r = await api('GET', '/api/inicio');
      if (!r.ok) { mensaje(errTxt(r), true); return; }
      datos = r.data;
    }
    iniError('');
    INI.elegida = null;
    pintarInicio(datos);
    $('btn-ini-volver').hidden = !PROYECTO;
    $('inicio').hidden = false;
    const primero = $('ini-recientes').querySelector('button:not(:disabled)');
    (primero || $('ini-nombre')).focus();
  }
  function cerrarInicio() { if (PROYECTO && !INI.ocupado) { $('inicio').hidden = true; cm.focus(); } }

  function pintarInicio(d) {
    INI.datos = d;
    const rec = $('ini-recientes'); rec.textContent = '';
    for (const p of d.recientes) {
      const actual = d.actual && d.actual.ruta.toLowerCase() === p.ruta.toLowerCase();
      rec.append(el('div', { class: 'ini-fila' },
        el('button', { class: 'ini-proy', type: 'button', disabled: !p.existe, title: p.ruta, onclick: () => (actual && PROYECTO ? cerrarInicio() : abrirProyecto(p.ruta)) },
          el('span', { class: 'ini-txt' }, el('b', { text: p.nombre }),
            el('small', { text: !p.existe ? 'No se encuentra: ' + p.ruta : (actual ? 'Abierto · ' : '') + p.ruta }))),
        el('button', { class: 'solo-icono', type: 'button', title: 'Quitar de la lista (no borra nada)', 'aria-label': 'Quitar ' + p.nombre + ' de la lista',
          onclick: () => iniPedir('/api/proyecto_olvidar', { ruta: p.ruta }) }, icono('i-cerrar'))));
    }
    if (!d.recientes.length) rec.append(el('p', { class: 'ayuda', text: 'Aún no hay proyectos en la lista.' }));

    const sirve = (id) => d.plantillas.some((p) => p.id === id && p.existe);
    if (!sirve(INI.elegida)) INI.elegida = (d.plantillas.find((p) => p.predeterminada && p.existe) || d.plantillas.find((p) => p.existe) || {}).id;
    const cont = $('ini-plantillas'); cont.textContent = '';
    for (const p of d.plantillas) {
      const radio = el('input', { type: 'radio', name: 'ini-plantilla', disabled: !p.existe, onchange: () => { INI.elegida = p.id; } });
      radio.checked = p.id === INI.elegida;
      cont.append(el('div', { class: 'ini-plant' },
        el('label', { title: p.incluida ? null : p.ruta }, radio, el('span', { class: 'ini-txt' }, el('b', { text: p.nombre }),
          el('small', { text: p.incluida ? 'Secciones, tabla, ecuación y bibliografía' : (p.existe ? '' : 'No se encuentra: ') + p.ruta }))),
        p.predeterminada ? el('span', { class: 'ini-pred', text: 'Predeterminada' })
          : p.existe && el('button', { type: 'button', text: 'Predeterminar', title: 'Dejarla marcada cada vez que crees un proyecto',
            onclick: () => { INI.elegida = p.id; iniPedir('/api/plantilla', { accion: 'predeterminada', id: p.id }); } }),
        !p.incluida && el('button', { class: 'solo-icono', type: 'button', title: 'Quitar de las plantillas (no borra la carpeta)',
          'aria-label': 'Quitar la plantilla ' + p.nombre, onclick: () => iniPedir('/api/plantilla', { accion: 'quitar', id: p.id }) }, icono('i-cerrar'))));
    }
    $('ini-destino').textContent = 'Se creará una copia en ' + d.destino + '\\';
  }
  async function iniPedir(url, cuerpo) {
    const r = await api('POST', url, cuerpo);
    if (!r.ok) { iniError(errTxt(r)); return; }
    iniError(''); pintarInicio(r.data);
  }

  // Al cambiar de proyecto se recarga la página: nada del anterior queda en memoria
  // alAbrir(datos): qué dejar anotado antes de recargar
  async function irAProyecto(url, cuerpo, alAbrir) {
    if (INI.ocupado) return { ok: false, data: { error: 'Espera un momento.' } };
    if (PROYECTO && !(await guardarSiSucio())) return { ok: false, data: { error: 'Hay cambios sin guardar en el proyecto abierto. Resuélvelos antes de cambiar.' } };
    if (PROYECTO) { guardarPosPdf(); guardarSesion(); }
    INI.ocupado = true; $('btn-ini-crear').disabled = true;
    dejarChat();   // antes de cambiar: después el servidor ya no atiende a este proyecto
    const r = await api('POST', url, cuerpo);
    if (r.ok) { if (alAbrir) alAbrir(r.data); location.reload(); return r; }
    INI.ocupado = false; $('btn-ini-crear').disabled = false;
    return r;
  }
  // Si la carpeta tiene varios documentos principales, se pregunta cuál
  async function elegirPrincipal(lista) {
    return dialogo('¿Cuál es el documento principal?', el('p', { text: 'Es el que se compila.' }),
      [{ texto: 'Cancelar', valor: null }, ...lista.slice(0, 8).map((n) => ({ texto: n, valor: n }))]);
  }
  async function abrirProyecto(ruta) {
    let r = await irAProyecto('/api/proyecto_abrir', { ruta });
    if (!r.ok && r.data.elegir_principal) {
      const principal = await elegirPrincipal(r.data.elegir_principal);
      if (!principal) return;
      r = await irAProyecto('/api/proyecto_abrir', { ruta, principal });
    }
    if (!r.ok) iniError(errTxt(r));
  }
  async function pedirCarpeta(titulo, ayuda, boton) {
    const inp = el('input', { type: 'text', id: 'ini-ruta', placeholder: 'C:\\documentos\\articulo', autocomplete: 'off', spellcheck: 'false' });
    const ex = el('button', { type: 'button', text: 'Examinar…' });
    ex.addEventListener('click', async () => {
      ex.disabled = true; errorDialogo('');
      const r = await api('POST', '/api/elegir_carpeta');
      ex.disabled = false;
      if (!r.ok) errorDialogo(errTxt(r)); else if (r.data.ruta) inp.value = r.data.ruta;
    });
    const v = await dialogo(titulo, el('div', null, el('p', { class: 'ayuda', text: ayuda }),
      el('label', { class: 'campo' }, 'Carpeta', el('span', { class: 'con-boton' }, inp, ex))),
    [{ texto: 'Cancelar', valor: false }, { texto: boton, valor: true, cls: 'primario',
      alPulsar: () => { if (inp.value.trim()) return true; errorDialogo('Indica la carpeta.'); return false; } }]);
    return v ? inp.value.trim() : null;
  }
  // --- Abrir ZIP: el servidor lo lee del disco y crea un proyecto nuevo. El aviso final se muestra tras recargar la página
  const CLAVE_ZIP = 'editor_zip_abierto';
  const noSeAbre = (txt) => dialogo('No se puede abrir el ZIP', el('p', { text: txt }), [{ texto: 'Cerrar', valor: 'si', cls: 'primario' }]);
  async function abrirZip() {
    if (INI.ocupado || (PROYECTO && !(await guardarSiSucio()))) return;
    const btn = $('btn-ini-zip');
    btn.disabled = true;
    const z = await api('POST', '/api/elegir_zip');
    btn.disabled = false;
    if (!z.ok) { await noSeAbre(errTxt(z)); return; }
    if (!z.data.ruta) return;   // ha cerrado la ventana sin elegir
    const cuerpo = { ruta: z.data.ruta };
    const abrir = () => irAProyecto('/api/zip_abrir', cuerpo, (d) => sessionStorage.setItem(CLAVE_ZIP, JSON.stringify(d)));
    const inp = el('input', { type: 'text', id: 'zip-nombre', autocomplete: 'off', spellcheck: 'false', maxlength: 60 });
    inp.value = z.data.nombre;
    let varios = null;
    await dialogo('Abrir ZIP', el('div', null,
      el('p', { class: 'zip-ruta', text: z.data.ruta }),
      el('label', { class: 'campo' }, 'Nombre del proyecto', inp),
      el('p', { class: 'ayuda zip-ruta', text: 'Se creará un proyecto nuevo en ' + z.data.destino + '\\. El ZIP no se modifica.' }),
      el('div', { class: 'caja-aviso', text: 'Compilar un proyecto ejecuta el código que contiene. Al abrirlo no se compila. Compílalo solo si te fías de quien lo ha creado.' })),
    [{ texto: 'Cancelar', valor: 'no' }, { texto: 'Abrir', valor: 'si', cls: 'primario', alPulsar: async () => {
      cuerpo.nombre = inp.value.trim();
      if (!cuerpo.nombre) { errorDialogo('Escribe el nombre del proyecto.'); return false; }
      errorDialogo('');
      const r = await abrir();
      if (r.ok) return true;
      if (r.data.elegir_principal) { varios = r.data.elegir_principal; return true; }
      errorDialogo(errTxt(r));
      return false;
    } }]);
    if (!varios) return;
    cuerpo.principal = await elegirPrincipal(varios);
    if (!cuerpo.principal) return;
    const r = await abrir();
    if (!r.ok) await noSeAbre(errTxt(r));
  }
  async function avisarZipAbierto() {
    let d = null;
    try { d = JSON.parse(sessionStorage.getItem(CLAVE_ZIP)); } catch (e) { /* ilegible: no hay nada que contar */ }
    sessionStorage.removeItem(CLAVE_ZIP);
    if (!d || d.id !== PROYECTO) return;
    if (!d.descartados) { mensaje('Proyecto creado en ' + d.ruta); return; }
    await dialogo('Proyecto creado', el('div', null, el('p', { class: 'zip-ruta', text: 'Está en ' + d.ruta }),
      el('p', { text: (d.descartados === 1 ? 'Se ha descartado 1 fichero oculto o de sistema.' : 'Se han descartado ' + d.descartados + ' ficheros ocultos o de sistema.')
        + ' Por seguridad, de un ZIP no se abren, y tampoco su historial de git.' })),
    [{ texto: 'Cerrar', valor: 'si', cls: 'primario' }]);
  }
  async function anadirPlantilla() {
    const ruta = await pedirCarpeta('Usar una carpeta como plantilla',
      'Debe tener un documento LaTeX. Quedará como plantilla predeterminada. La carpeta no se modifica: cada proyecto nuevo empieza con una copia de todo su contenido.', 'Añadir plantilla');
    if (!ruta) return;
    const cuerpo = { accion: 'anadir', ruta };
    let r = await api('POST', '/api/plantilla', cuerpo);
    if (!r.ok && r.data.elegir_principal) {
      cuerpo.principal = await elegirPrincipal(r.data.elegir_principal);
      if (!cuerpo.principal) return;
      r = await api('POST', '/api/plantilla', cuerpo);
    }
    if (!r.ok) { iniError(errTxt(r)); return; }
    INI.elegida = null; iniError(''); pintarInicio(r.data);
  }
  function iniciarInicio() {
    $('btn-proyectos').addEventListener('click', () => mostrarInicio());
    $('btn-ini-volver').addEventListener('click', cerrarInicio);
    $('btn-ini-abrir').addEventListener('click', async () => {
      const ruta = await pedirCarpeta('Abrir un proyecto', 'La carpeta que contiene el documento LaTeX. Los ficheros de la compilación se guardan en su subcarpeta build.', 'Abrir');
      if (ruta) abrirProyecto(ruta);
    });
    $('btn-ini-zip').addEventListener('click', abrirZip);
    $('btn-ini-plantilla').addEventListener('click', anadirPlantilla);
    $('ini-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const nombre = $('ini-nombre').value.trim();
      if (!nombre) { iniError('Escribe el nombre del proyecto.'); $('ini-nombre').focus(); return; }
      const r = await irAProyecto('/api/proyecto_nuevo', { nombre, plantilla: INI.elegida });
      if (!r.ok) iniError(errTxt(r));
    });
    $('inicio').addEventListener('keydown', (e) => { if (e.key === 'Escape') { e.preventDefault(); cerrarInicio(); } });
  }

  /* ===================== 12 bis. Chat con Claude ===================== */
  // La conversación solo está en esta página: no se guarda en el disco ni en el navegador.
  // Todo lo que llega de Claude se pinta como texto, nunca como HTML.
  const CHAT = { turnos: [], corte: null, pedido: false };
  const CHAT_OK = 'editor_chat_aceptado';
  const chatSaludo = () => [{ de: 'claude', texto: '¿Sobre qué tema quieres escribir?' }];   // abre cada conversación, sin gastar el límite

  function chatCopiar(texto) {
    return el('button', { type: 'button', text: 'Copiar', onclick: async (e) => {
      const b = e.currentTarget;
      b.textContent = (await copiarTexto(texto)) ? 'Copiado' : 'No se pudo copiar';
      setTimeout(() => { b.textContent = 'Copiar'; }, 2000);
    } });
  }
  function chatAcceso(titulo, ...hijos) {
    const a = $('chat-acceso'); a.textContent = ''; a.hidden = false; $('chat-zona').hidden = true;
    a.append(el('h3', { text: titulo }), ...hijos.filter(Boolean));
  }
  const chatOrden = (orden) => el('div', { class: 'chat-orden' }, el('code', { text: orden }), chatCopiar(orden));
  const chatReintentar = () => el('button', { type: 'button', class: 'primario', text: 'Comprobar de nuevo', onclick: cargarChat });

  async function cargarChat() {
    CHAT.pedido = true;
    chatAcceso('Comprobando la sesión…');
    const r = await api('GET', '/api/chat_estado', undefined, 40000);
    if (!r.ok) { chatAcceso('No se pudo comprobar la sesión', el('p', { text: errTxt(r) }), chatReintentar()); return; }
    CHAT.estado = r.data;
    if (!r.data.instalado) {
      chatAcceso('Falta Claude Code', el('p', { text: 'El chat usa el programa Claude Code con tu suscripción. Instálalo desde claude.com/claude-code y vuelve aquí.' }), chatReintentar());
    } else if (!r.data.sesion) {
      chatAcceso('Inicia sesión con tu cuenta de Claude',
        r.data.otra_cuenta ? el('p', { class: 'caja-bloqueo', text: 'La sesión actual no es de una suscripción de Claude (puede ser de pago por API), así que el chat no la usa. Entra con tu cuenta de claude.ai.' }) : null,
        el('p', { text: 'Cada persona usa la suya. Pega esta orden en una ventana nueva de PowerShell, entra en el navegador y cierra después esa ventana:' }),
        chatOrden(r.data.entrar),
        el('p', { class: 'ayuda', text: 'Esta app no ve tu contraseña ni tus credenciales. La sesión es solo para el chat: no usa la que tengas en Claude Code.' }),
        chatReintentar());
    } else if (lsGet(CHAT_OK) !== '1') {
      chatAcceso('Antes de empezar',
        el('p', { text: 'Tus mensajes, la conversación y el texto que adjuntes se envían a Anthropic con tu cuenta, y gastan el límite de tu plan ' + r.data.plan + '.' }),
        el('p', { text: 'Claude no puede leer otros ficheros ni cambiar nada. La conversación no se guarda: se pierde al recargar la página.' }),
        el('button', { type: 'button', class: 'primario', text: 'Aceptar y usar el chat', onclick: () => { lsSet(CHAT_OK, '1'); abrirChat(); } }));
    } else abrirChat();
  }
  function abrirChat() {
    $('chat-acceso').hidden = true; $('chat-zona').hidden = false;
    $('chat-plan').textContent = 'Claude · plan ' + CHAT.estado.plan;
    pintarChat(); $('chat-texto').focus();
  }
  function pintarTurno(nodo, texto) {
    nodo.textContent = '';
    texto.split(/^```/m).forEach((parte, i) => {
      if (i % 2) {
        const cod = parte.replace(/^[^\n]*\n?/, '').replace(/\n$/, '');
        nodo.append(el('div', { class: 'chat-codigo' }, el('pre', { text: cod }), chatCopiar(cod)));
      } else if (parte.trim()) nodo.append(el('p', null, parte.trim().split(/(`[^`\n]+`|\*\*[^*\n]+\*\*)/).map((x, j) => (j % 2 ? (x[0] === '`' ? el('code', { text: x.slice(1, -1) }) : el('b', { text: x.slice(2, -2) })) : x))));
    });
  }
  function nodoTurno(t) {
    const cuerpo = el('div', { class: 'chat-cuerpo' });
    pintarTurno(cuerpo, t.texto);
    $('chat-lista').append(el('div', { class: 'chat-turno ' + t.de }, el('strong', { text: t.de === 'usuario' ? 'Tú' : 'Claude' }), cuerpo));
    return cuerpo;
  }
  function pintarChat() {
    $('chat-lista').textContent = '';
    if (!CHAT.turnos.length) CHAT.turnos = chatSaludo();
    if (CHAT.turnos.length === 1) {
      $('chat-lista').append(el('p', { class: 'ayuda', text: state.tesis
        ? 'Pregunta por tu texto, pide que revise la gramática o resuelve dudas de LaTeX. Por el protocolo de IA de la UC, Claude no redacta texto de la tesis. Si usas sus respuestas en la tesis, anótalo en tu registro de IA.'
        : 'Pregunta por tu texto o resuelve dudas de LaTeX.' }));
    }
    CHAT.turnos.forEach(nodoTurno);
  }
  function chatOcupado(si) {
    $('btn-chat-enviar').hidden = si; $('btn-chat-parar').hidden = !si; $('btn-chat-nuevo').disabled = si; $('btn-chat-cuenta').disabled = si;
  }
  function chatAviso(txt) { $('chat-lista').append(el('div', { class: 'caja-bloqueo', role: 'alert', text: txt })); chatAbajo(true); }
  function chatAbajo(forzar) {
    const l = $('chat-lista');
    if (forzar || l.scrollHeight - l.scrollTop - l.clientHeight < 80) l.scrollTop = l.scrollHeight;
  }
  async function enviarChat() {
    const mensaje = $('chat-texto').value.trim();
    if (!mensaje || CHAT.corte) return;
    const que = $('chat-adjunto').value;
    let adjunto, fichero;
    if (que === 'informe') {   // no depende del fichero abierto
      if (!INF.texto) await generarInforme(false);
      if (!INF.texto) { chatAviso('No se pudo generar el informe: compila antes.'); return; }
      adjunto = INF.texto; fichero = 'informe_avisos.md';
    } else {
      adjunto = !state.path || que === 'nada' ? '' : que === 'seleccion' ? cm.getSelection() : cm.getValue();
      fichero = adjunto ? state.path : '';
    }
    if (que === 'seleccion' && !adjunto) { chatAviso('No hay texto seleccionado en el editor.'); return; }
    const historial = CHAT.turnos.slice();
    nodoTurno({ de: 'usuario', texto: mensaje });
    const nodo = nodoTurno({ de: 'claude', texto: '' });
    nodo.append(el('p', { class: 'ayuda', text: 'Pensando…' }));
    chatAbajo(true);
    $('chat-texto').value = '';
    chatOcupado(true);
    CHAT.corte = new AbortController();
    let texto = '', error = '', fin = false, sinSesion = false;
    try {
      const r = await fetch('/api/chat', {
        method: 'POST', headers: { ...cabeceras(), 'Content-Type': 'application/json' }, signal: CHAT.corte.signal,
        body: JSON.stringify({ mensaje, historial, adjunto, fichero }),
      });
      if (!r.ok) error = ((await r.json().catch(() => null)) || {}).error || 'Error HTTP ' + r.status;
      else {
        const lector = r.body.pipeThrough(new TextDecoderStream()).getReader();
        for (let resto = ''; ;) {
          const { done, value } = await lector.read();
          if (done) break;
          const lineas = (resto + value).split('\n'); resto = lineas.pop();
          for (const l of lineas) {
            const e = JSON.parse(l);
            if (e.t === 'texto') { texto += e.v; pintarTurno(nodo, texto); chatAbajo(); }
            else if (e.t === 'error') { error = e.v; sinSesion = e.sesion === false; }
            else if (e.t === 'fin') fin = true;
          }
        }
        if (!fin && !error) error = 'La respuesta se ha cortado.';
      }
    } catch (e) { error = 'Sin conexión con el servidor.'; dejarChat(); }   // al recargar, el corte llega antes que pagehide
    CHAT.corte = null;
    chatOcupado(false);
    if (texto) CHAT.turnos.push({ de: 'usuario', texto: mensaje }, { de: 'claude', texto });
    else { nodo.parentNode.remove(); if (!$('chat-texto').value) $('chat-texto').value = mensaje; }   // sin respuesta: no se pierde la pregunta
    if (sinSesion) { cargarChat(); return; }
    if (error) chatAviso(error);
  }
  // Al recargar o cambiar de proyecto a media respuesta, Claude no sigue ocupado en algo que nadie va a leer
  function dejarChat() {
    if (CHAT.corte) fetch('/api/chat_cancelar', { method: 'POST', keepalive: true, headers: { ...cabeceras(), 'Content-Type': 'application/json' }, body: '{}' }).catch(() => {});
  }
  function iniciarChat() {
    $('chat-form').addEventListener('submit', (e) => { e.preventDefault(); enviarChat(); });
    $('chat-texto').addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey && !e.ctrlKey && !e.isComposing) { e.preventDefault(); enviarChat(); }
    });
    $('btn-chat-parar').addEventListener('click', () => api('POST', '/api/chat_cancelar', {}));
    $('btn-chat-nuevo').addEventListener('click', () => { CHAT.turnos = []; pintarChat(); $('chat-texto').focus(); });
    $('btn-chat-cuenta').addEventListener('click', async () => {
      await dialogo('Cuenta de Claude', el('div', null,
        el('p', { text: 'Para cerrar la sesión del chat, o entrar después con otra cuenta, pega esta orden en una ventana nueva de PowerShell y ciérrala al terminar:' }),
        chatOrden(CHAT.estado.salir)), [{ texto: 'Cerrar', valor: null }]);
      cargarChat();
    });
  }

  /* ===================== 13. Arranque ===================== */
  window.__editor = { cm, openFile, state, contarPalabras, claveRenombrable: (pos) => claveEn(pos, TIPOS_RENOMBRAR) };

  actualizarBloqueo();
  iniciarTema();
  iniciarEditorVista();   // antes de abrir ningún fichero
  iniciarSeparadores();
  iniciarPlegado();
  iniciarMenus();
  iniciarPestanasPanel();
  iniciarChat();
  iniciarTabsFicheros();
  iniciarBarraEstado();
  iniciarEcuaciones();
  iniciarNavegacion();
  iniciarInicio();

  (async function init() {
    if (!TOKEN) { mensaje('Falta el token: abre la URL impresa por el servidor.', true); return; }
    await cargarAjustes();
    const ini = await api('GET', '/api/inicio');
    if (!ini.ok) {
      await dialogo('No se puede abrir el editor', el('p', { text: ini.status === 403
        ? 'El servidor se ha reiniciado y esta dirección ya no sirve. Abre la dirección nueva que muestra la consola.' : errTxt(ini) }),
      [{ texto: 'Volver a intentarlo', valor: true, cls: 'primario' }]);
      location.reload();
      return;
    }
    if (!ini.data.actual) { mostrarInicio(ini.data); return; }
    PROYECTO = ini.data.actual.id;
    iniciarVisor();
    const [rp] = await Promise.all([api('GET', '/api/pdf_info'), cargarArbol(), refrescarCompletions()]);
    if (rp.ok) {
      let g = null;
      try { g = JSON.parse(lsGet(clavePdf())); } catch (e) { /* ilegible: se empieza por la página 1 */ }
      pintarInfoPdf(rp.data.pdf);
      PDF.listo.then(() => {
        if (g && PDF.v) {
          if (g.pos && typeof g.pos === 'object') PDF.pos = g.pos;
          if (/^(page-width|page-fit|[\d.]+)$/.test(g.escala)) PDF.v.ponerEscala(g.escala);
        }
        PDF.clave = (rp.data.pdf && rp.data.pdf.solo) || '';
        if (rp.data.pdf) recargarPdf(rp.data.pdf);
      });
    }
    cargarTodos();
    refrescarMeta();
    await restaurarSesion();
    if (!state.path && !state.tesis && state.principal) await openFile(state.principal);
    await avisarZipAbierto();
    const pend = ficherosConBorrador().filter((p) => p !== state.path);
    if (pend.length && $('modal-fondo').hidden) {
      const elec = await dialogo('Hay texto que no llegó a guardarse',
        el('p', { text: 'Elige un fichero para revisarlo. Los demás se ofrecerán al abrirlos.' }),
        [{ texto: 'Ahora no', valor: null }, ...pend.slice(0, 5).map((p) => ({ texto: p, valor: p }))]);
      if (elec) openFile(elec);
    }
  })();
})();
