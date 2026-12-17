/* Vista previa de ecuaciones: detecta las matemáticas bajo el cursor y prepara el texto para KaTeX.
   Solo funciones puras (sin DOM); el globo y la carga de KaTeX viven en app.js. Se usa también desde Node. */
(function (g) {
  'use strict';

  const ENTORNOS = ['equation', 'equation*', 'align', 'align*', 'gather', 'gather*', 'multline', 'multline*'];
  const LITERALES = ['verbatim', 'verbatim*', 'lstlisting', 'minted', 'comment'];
  // KaTeX no tiene align/gather/multline: se dibujan dentro de aligned/gathered en modo display
  const CAJA = { align: 'aligned', gather: 'gathered', multline: 'gathered' };

  const finLinea = (t, i) => { const k = t.indexOf('\n', i); return k < 0 ? t.length : k; };

  // Primer cierre de una región de matemáticas desde `desde`; -1 si no lo hay o si una línea en blanco corta el párrafo
  function buscarCierre(t, desde, tipo, env) {
    const fin = '\\end{' + env + '}';
    for (let j = desde; j < t.length; j++) {
      const c = t[j];
      if (c === '%') { j = finLinea(t, j) - 1; continue; }
      if (c === '\\') {
        const s = t[j + 1];
        if (tipo === 'paren' && s === ')') return j;
        if (tipo === 'bracket' && s === ']') return j;
        if (tipo === 'env' && t.startsWith(fin, j)) return j;
        j++;
        continue;
      }
      if (c === '$') {
        if (tipo === 'dollar') return j;
        if (tipo === 'dd' && t[j + 1] === '$') return j;
      } else if (c === '\n') {
        let k = j + 1;
        while (k < t.length && (t[k] === ' ' || t[k] === '\t' || t[k] === '\r')) k++;
        if (t[k] === '\n') return -1;
      }
    }
    return -1;
  }

  // Región de matemáticas que contiene la posición `pos` (índice en el texto), o null.
  // {tipo, env, ini, ci, cf, fin}: ini..fin es todo lo escrito; ci..cf, el contenido. `\$` y los comentarios % no cuentan.
  function buscarMatematicas(t, pos) {
    const n = t.length;
    let i = 0;
    while (i < n) {
      const c = t[i];
      if (c === '%') { i = finLinea(t, i); continue; }
      let r = null, salto = 1;
      if (c === '\\') {
        const s = t[i + 1];
        salto = 2;
        if (s === '(') r = { tipo: 'paren', ci: i + 2, cierre: 2 };
        else if (s === '[') r = { tipo: 'bracket', ci: i + 2, cierre: 2 };
        else if (s === 'b' && t.startsWith('\\begin{', i)) {
          const k = t.indexOf('}', i + 7);
          const env = k < 0 ? '' : t.slice(i + 7, k);
          if (ENTORNOS.includes(env)) r = { tipo: 'env', env, ci: k + 1, cierre: ('\\end{' + env + '}').length };
          else if (LITERALES.includes(env)) {
            const f = t.indexOf('\\end{' + env + '}', k);
            if (f < 0) return null;
            i = f + 1;
            continue;
          }
        } else if (s === 'v' && t.startsWith('\\verb', i)) {
          const m = /\\verb\*?([^A-Za-z\s])/y;
          m.lastIndex = i;
          const x = m.exec(t);
          if (x) {
            const f = t.indexOf(x[1], m.lastIndex);
            if (f >= 0 && !t.slice(m.lastIndex, f).includes('\n')) { i = f + 1; continue; }
          }
        }
      } else if (c === '$') {
        r = t[i + 1] === '$' ? { tipo: 'dd', ci: i + 2, cierre: 2 } : { tipo: 'dollar', ci: i + 1, cierre: 1 };
        salto = r.ci - i;
      }
      if (!r) { i += salto; continue; }
      if (i >= pos) return null;   // ya pasamos el cursor: no puede estar dentro de lo que sigue
      const cf = buscarCierre(t, r.ci, r.tipo, r.env);
      if (cf < 0) { i += salto; continue; }
      r.ini = i; r.cf = cf; r.fin = cf + r.cierre;
      if (pos >= r.ci && pos < r.fin) return r;   // el cursor, después de todo el delimitador de apertura
      i = r.fin;
    }
    return null;
  }

  // Quita los comentarios % (no los \%) y deja los saltos de línea
  function quitarComentarios(s) {
    let o = '';
    for (let i = 0; i < s.length; i++) {
      const c = s[i];
      if (c === '\\') { o += c + (s[i + 1] || ''); i++; continue; }
      if (c === '%') { i = finLinea(s, i) - 1; continue; }
      o += c;
    }
    return o;
  }

  // Grupo {…} equilibrado que empieza en s[i]; devuelve {txt, fin} o null
  function leerGrupo(s, i) {
    if (s[i] !== '{') return null;
    let d = 0;
    for (let j = i; j < s.length; j++) {
      const c = s[j];
      if (c === '\\') { j++; continue; }
      if (c === '{') d++;
      else if (c === '}') { d--; if (!d) return { txt: s.slice(i + 1, j), fin: j + 1 }; }
    }
    return null;
  }

  // --- siunitx básico: lista corta y aproximada; lo que no está aquí se deja tal cual
  const PREFIJOS = { kilo: 'k', milli: 'm', micro: '\\mu{}', nano: 'n', centi: 'c', deci: 'd', mega: 'M', giga: 'G', hecto: 'h', pico: 'p' };
  const UNIDADES = {
    meter: 'm', metre: 'm', gram: 'g', second: 's', ampere: 'A', kelvin: 'K', mole: 'mol', candela: 'cd',
    newton: 'N', pascal: 'Pa', joule: 'J', watt: 'W', hertz: 'Hz', volt: 'V', ohm: '\\Omega{}',
    liter: 'L', litre: 'L', hour: 'h', minute: 'min', day: 'd', degreeCelsius: '^\\circ\\mathrm{C}', celsius: '^\\circ\\mathrm{C}',
    degree: '^\\circ', percent: '\\%', tonne: 't', bar: 'bar', hectare: 'ha',
  };
  const MODIFICADORES = { per: '/', squared: '^2', cubed: '^3' };

  function unidad(b) {
    b = b.replace(/\\tothe\s*\{([^{}]*)\}/g, '^{$1}');
    let o = '', pos = 0, previaUnidad = false;
    const re = /\\([A-Za-z]+)/g;
    let m;
    while ((m = re.exec(b))) {
      const hueco = b.slice(pos, m.index);
      const nombre = m[1];
      const esU = Object.prototype.hasOwnProperty.call(UNIDADES, nombre);
      const esP = Object.prototype.hasOwnProperty.call(PREFIJOS, nombre);
      const esM = Object.prototype.hasOwnProperty.call(MODIFICADORES, nombre);
      if (hueco.trim()) previaUnidad = false;
      if (!esU && !esP && !esM) { o += hueco + m[0]; pos = re.lastIndex; previaUnidad = false; continue; }
      o += hueco;
      if (esU) { o += (previaUnidad ? '\\,' : '') + UNIDADES[nombre]; previaUnidad = true; }
      else if (esP) { o += PREFIJOS[nombre]; previaUnidad = false; }
      else { o += MODIFICADORES[nombre]; if (nombre === 'per') previaUnidad = false; }
      pos = re.lastIndex;
    }
    return o + b.slice(pos);
  }

  function numero(a) {
    a = a.trim().replace(/\+-/g, '\\pm ');
    const m = /^([+-]?[\d.,]*)\s*[eE]\s*([+-]?\d+)$/.exec(a);
    if (!m) return a;
    return (m[1] && m[1] !== '1' ? m[1] + '\\times ' : '') + '10^{' + m[2].replace(/^\+/, '') + '}';
  }

  function siunitx(s) {
    if (!/\\(qty|SI|num|unit|si|ang)(?![A-Za-z])/.test(s)) return s;
    const re = /\\(qty|SI|num|unit|si|ang)(?![A-Za-z])\s*(?:\[[^\]]*\])?\s*(?=\{)/g;
    let o = '', pos = 0, m;
    while ((m = re.exec(s))) {
      const a = leerGrupo(s, re.lastIndex);
      if (!a) continue;
      const cmd = m[1];
      let rep, fin = a.fin;
      if (cmd === 'num') rep = numero(a.txt);
      else if (cmd === 'ang') rep = a.txt.trim() + '^\\circ';
      else if (cmd === 'unit' || cmd === 'si') rep = '\\mathrm{' + unidad(a.txt) + '}';
      else {
        const j = s[fin] === '{' ? fin : fin + (/^\s*/.exec(s.slice(fin))[0].length);
        const b = leerGrupo(s, j);
        if (!b) continue;
        rep = numero(a.txt) + '\\,\\mathrm{' + unidad(b.txt) + '}';
        fin = b.fin;
      }
      o += s.slice(pos, m.index) + rep;
      pos = fin;
      re.lastIndex = fin;
    }
    return o + s.slice(pos);
  }

  // Definiciones simples de macros: \newcommand, \renewcommand, \providecommand, \DeclareMathOperator y \def sin parámetros.
  // Se ignoran las que llevan argumento opcional por defecto (KaTeX no lo soporta). Vale el valor de la última definición.
  function parsearMacros(texto) {
    const t = quitarComentarios(texto);
    const out = {};
    const re = /\\(newcommand|renewcommand|providecommand|DeclareMathOperator|def)(\*?)\s*/g;
    let m;
    while ((m = re.exec(t))) {
      let i = re.lastIndex, nombre;
      if (t[i] === '{') {
        const g = leerGrupo(t, i);
        if (!g) continue;
        nombre = g.txt.trim(); i = g.fin;
      } else {
        const x = /\\(?:[A-Za-z]+|[^A-Za-z])/y;
        x.lastIndex = i;
        const r = x.exec(t);
        if (!r) continue;
        nombre = r[0]; i = x.lastIndex;
      }
      if (!/^\\[A-Za-z]+$/.test(nombre)) continue;
      while (/\s/.test(t[i] || '')) i++;
      if (m[1] !== 'def') {
        if (t[i] === '[') { const k = t.indexOf(']', i); if (k < 0) continue; i = k + 1; while (/\s/.test(t[i] || '')) i++; }
        if (t[i] === '[') continue;   // argumento opcional por defecto
      } else if (t[i] === '#') continue;
      const cuerpo = leerGrupo(t, i);
      if (!cuerpo) continue;
      if (new RegExp(nombre.replace('\\', '\\\\') + '(?![A-Za-z])').test(cuerpo.txt)) continue;   // se llama a sí misma
      out[nombre] = m[1] === 'DeclareMathOperator'
        ? '\\operatorname' + m[2] + '{' + cuerpo.txt + '}'
        : siunitx(cuerpo.txt);
    }
    return out;
  }

  // Lo que KaTeX no trae y es inofensivo
  const BASE = { '\\xspace': '' };

  // Texto listo para KaTeX: {tex, display}
  function preparar(t, r) {
    let s = quitarComentarios(t.slice(r.ci, r.cf));
    s = s.replace(/\\label\s*\{[^{}]*\}/g, '').replace(/\\(?:nonumber|notag)(?![A-Za-z])/g, '');
    s = siunitx(s).trim();
    if (r.tipo === 'env') {
      const base = r.env.replace('*', '');
      s = s.replace(/(?:\\\\\s*)+$/, '');
      if (CAJA[base]) s = '\\begin{' + CAJA[base] + '}' + s + '\\end{' + CAJA[base] + '}';
    }
    return { tex: s, display: r.tipo !== 'dollar' && r.tipo !== 'paren' };
  }

  g.TesisEcuaciones = { buscarMatematicas, preparar, parsearMacros, quitarComentarios, siunitx, BASE };
  if (typeof module !== 'undefined' && module.exports) module.exports = g.TesisEcuaciones;
})(typeof window !== 'undefined' ? window : globalThis);
