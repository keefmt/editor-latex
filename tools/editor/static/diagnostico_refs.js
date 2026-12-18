/* Diagnóstico de referencias mientras se escribe.
 *
 * Expone window.TesisDiagRefs = { analizar(texto, datos, rutaActual), MAX_LINEAS }.
 * Función pura: no toca CodeMirror ni la red. app.js la llama al dejar de escribir y pinta el resultado con markText.
 *
 *   datos      objeto de /api/completions: { bib_firma, cites, labels, labels_donde, siglas:[{clave}] }
 *   rutaActual ruta del fichero abierto, con «/» y relativa a la raíz del proyecto
 *   -> [{ desde, hasta, tipo, msg }]  con desde/hasta como índices en `texto`;
 *      tipo: 'cita' | 'ref' | 'sigla' (rojo) o 'duplicado' (ámbar)
 *
 * Las expresiones regulares y strip_comment() son un PORTE de tools/check_refs.py: si se cambian allí, hay que
 * cambiarlas aquí (así el aviso mientras se escribe y «Comprobar referencias» opinan lo mismo).
 */
(function () {
  'use strict';

  // ---- Porte de tools/check_refs.py (RE_CITE, RE_REF, RE_REFRANGE, RE_LABEL, RE_GLS, RE_GLSDEF, RE_DIRECCION).
  // La bandera d da los índices de cada grupo; la g, el recorrido con exec().
  const RE_CITE = /\\(?!setcite|citestyle|newcites|AtEvery|AtNext|Declare)[A-Za-z]*[cC]ite[A-Za-z]*\*?(?:\s*\[[^\]]*\]){0,2}\s*\{([^}]*)\}/dg;
  const RE_REF = /\\(?:ref|eqref|cref|Cref|autoref|pageref|vref|Vref|nameref|cpageref|Cpageref)\*?\s*\{([^}]*)\}/dg;
  const RE_REFRANGE = /\\(?:crefrange|Crefrange|cpagerefrange|Cpagerefrange)\*?\s*\{([^}]*)\}\s*\{([^}]*)\}/dg;
  const RE_LABEL = /\\label\s*\{([^}]*)\}/dg;
  const RE_GLS = /\\(?:gls|Gls|GLS|glspl|Glspl|GLSpl|glsdisp|glslink|glstext|Glstext|glsfirst|Glsfirst|glsplural|Glsplural|glsadd|glsentry[a-z]*|Glsentry[a-z]*|(?:acr|Acr|ACR)(?:short|long|full)(?:pl)?)\*?(?:\[[^\]]*\])?\{([^}]*)\}/dg;
  const RE_GLSDEF = /\\(?:newacronym|newglossaryentry|longnewglossaryentry|newabbreviation)\*?(?:\s*\[[^\]]*\])?\s*\{([^}]*)\}/dg;
  const RE_BIBITEM = /\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}/dg;
  const RE_DIRECCION = /\\(?:url|nolinkurl|path|href)\s*\{[^{}]*\}/y;

  const igual = (a, b) => a.replace(/\\/g, '/').toLowerCase() === b.replace(/\\/g, '/').toLowerCase();   // Windows no distingue mayúsculas
  const MAX_LINEAS = 20000;   // más allá no se analiza (un capítulo normal tiene unas miles); ver docs/USO.md

  // Como strip_comment() de check_refs.py, pero el comentario se tapa con espacios en vez de cortarse: así los índices
  // de lo que queda siguen siendo los del texto original.
  function sinComentario(linea) {
    if (linea.indexOf('%') < 0) return linea;
    let i = 0;
    const n = linea.length;
    while (i < n) {
      const c = linea[i];
      if (c === '\\') {
        RE_DIRECCION.lastIndex = i;   // dentro de una dirección el % es un carácter más
        const m = RE_DIRECCION.exec(linea);
        i = m ? i + m[0].length : i + 2;
        continue;
      }
      if (c === '%') return linea.slice(0, i) + ' '.repeat(n - i);
      i++;
    }
    return linea;
  }

  // Claves de una lista separada por comas: [{clave, desde, hasta}] (índices en el texto). Sin vacías ni con «#».
  function claves(texto, rango) {
    const res = [];
    const [ini, fin] = rango;
    let pos = ini;
    for (const trozo of texto.slice(ini, fin).split(',')) {
      const k = trozo.trim();
      if (k && !k.includes('#')) {
        const desde = pos + trozo.indexOf(k);
        res.push({ clave: k, desde, hasta: desde + k.length });
      }
      pos += trozo.length + 1;
    }
    return res;
  }

  function recorrer(re, texto, f) {
    re.lastIndex = 0;
    let m;
    while ((m = re.exec(texto))) f(m);
  }

  function linea(inicios, i) {   // número de línea (0-based) del índice i; inicios = comienzo de cada línea
    let a = 0, b = inicios.length - 1;
    while (a < b) {
      const mitad = (a + b + 1) >> 1;
      if (inicios[mitad] <= i) a = mitad; else b = mitad - 1;
    }
    return a;
  }

  function analizar(original, datos, rutaActual) {
    datos = datos || {};
    if (datos.bib_firma === undefined) return [];   // las listas del servidor aún no han llegado: no se acusa a nadie
    const lineas = original.split('\n');
    if (lineas.length > MAX_LINEAS) return [];
    const texto = lineas.map(sinComentario).join('\n');
    const inicios = [];
    for (let i = 0, p = 0; i < lineas.length; p += lineas[i].length + 1, i++) inicios.push(p);

    // Lo que define el propio documento (el texto aún sin guardar manda sobre lo que dice el servidor)
    const propias = new Map();   // etiqueta -> [{desde, hasta}]
    recorrer(RE_LABEL, texto, (m) => {
      for (const k of claves(texto, m.indices[1])) {
        if (!propias.has(k.clave)) propias.set(k.clave, []);
        propias.get(k.clave).push(k);
      }
    });
    const siglasPropias = new Set(), bibitems = new Set();
    recorrer(RE_GLSDEF, texto, (m) => { const k = m[1].trim(); if (k) siglasPropias.add(k); });
    recorrer(RE_BIBITEM, texto, (m) => bibitems.add(m[1].trim()));

    const donde = datos.labels_donde || null;
    const enOtros = (lab) => {   // ficheros, distintos del abierto, que definen la etiqueta
      if (donde) return (donde[lab] || []).filter((f) => !igual(f, rutaActual || ''));
      return (datos.labels || []).includes(lab) && !propias.has(lab) ? ['otro fichero'] : [];
    };
    const citas = new Set(datos.cites || []);
    const siglas = new Set((datos.siglas || []).map((s) => s.clave));
    const hayBib = citas.size > 0 || bibitems.size > 0 || (datos.bibitems || []).length > 0;
    const bibitemsProyecto = new Set(datos.bibitems || []);
    const hayGlosario = siglas.size > 0 || siglasPropias.size > 0;
    const labelsOtros = datos.labels && !donde ? new Set(datos.labels) : null;

    const res = [];
    const nota = (k, tipo, msg) => res.push({ desde: k.desde, hasta: k.hasta, tipo, msg });

    if (hayBib) {
      recorrer(RE_CITE, texto, (m) => {
        for (const k of claves(texto, m.indices[1])) {
          if (k.clave !== '*' && !citas.has(k.clave) && !bibitems.has(k.clave) && !bibitemsProyecto.has(k.clave)) {
            nota(k, 'cita', 'La cita «' + k.clave + '» no está en el .bib');
          }
        }
      });
    }

    const existe = (lab) => propias.has(lab) || enOtros(lab).length > 0 || (labelsOtros !== null && labelsOtros.has(lab));
    const revisarRef = (rango) => {
      for (const k of claves(texto, rango)) {
        if (!existe(k.clave)) nota(k, 'ref', 'No hay ningún \\label{' + k.clave + '} en el proyecto');
      }
    };
    recorrer(RE_REF, texto, (m) => revisarRef(m.indices[1]));
    recorrer(RE_REFRANGE, texto, (m) => { revisarRef(m.indices[1]); revisarRef(m.indices[2]); });

    for (const [lab, defs] of propias) {
      const otros = enOtros(lab);
      if (defs.length < 2 && !otros.length) continue;
      for (const k of defs) {
        const trozos = [];
        if (defs.length > 1) {
          const otra = defs.find((d) => d !== k);
          trozos.push('también en la línea ' + (linea(inicios, otra.desde) + 1) + ' de este fichero');
        }
        if (otros.length) trozos.push('también en ' + otros.join(', '));
        nota(k, 'duplicado', 'Label duplicado «' + lab + '»: ' + trozos.join('; '));
      }
    }

    if (hayGlosario) {
      recorrer(RE_GLS, texto, (m) => {
        for (const k of claves(texto, m.indices[1])) {
          if (!siglas.has(k.clave) && !siglasPropias.has(k.clave)) {
            nota(k, 'sigla', 'La sigla «' + k.clave + '» no está definida con \\newacronym ni \\newglossaryentry');
          }
        }
      });
    }
    return res;
  }

  window.TesisDiagRefs = { analizar, MAX_LINEAS };
})();
