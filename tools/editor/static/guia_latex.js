/* Guía de comandos LaTeX (botón «Comandos», Mayús+F1): qué hace cada uno y cuándo se usa.
 *
 * Expone window.GuiaLatex = { RECOMENDADOS, GRUPOS, muestra(tpl), buscar(q) }.
 * Cada comando es { tpl, para, paq }: la plantilla ('|' es donde queda el cursor), para qué sirve
 * y el paquete que necesita ('' si ninguno). Se carga después de autocomplete.js, que da los entornos.
 */
(function () {
  'use strict';
  const bloque = window.TesisAutocomplete.bloqueEntorno;
  const c = (tpl, para, paq) => ({ tpl, para, paq: paq || '' });

  const GRUPOS = [
    ['Estructura del documento', [
      c('\\chapter{|}', 'Abre un capítulo. Solo en tesis, libros e informes; los artículos empiezan en \\section.'),
      c('\\section{|}', 'Título de sección. Se numera solo y sale en el índice.'),
      c('\\subsection{|}', 'Título de segundo nivel, dentro de una sección.'),
      c('\\subsubsection{|}', 'Título de tercer nivel. Según la plantilla puede salir sin número.'),
      c('\\section*{|}', 'Sección sin número y fuera del índice, por ejemplo para los agradecimientos.'),
      c('\\paragraph{|}', 'Título corto en negrita al principio de un párrafo.'),
      c('\\input{|}', 'Inserta aquí otro fichero .tex, sin saltar de página.'),
      c('\\include{|}', 'Inserta otro fichero .tex en página nueva. Es lo habitual para los capítulos.'),
      c('\\tableofcontents', 'Escribe el índice general. Suele necesitar dos compilaciones.'),
      c('\\appendix', 'A partir de aquí, los capítulos o secciones son apéndices (A, B…).'),
    ]],
    ['Formato del texto', [
      c('\\textbf{|}', 'Negrita. También con Ctrl+B.'),
      c('\\textit{|}', 'Cursiva. También con Ctrl+I.'),
      c('\\emph{|}', 'Énfasis: cursiva en texto normal y letra recta si ya estaba en cursiva.'),
      c('\\texttt{|}', 'Letra de máquina de escribir, para nombres de ficheros, variables o código.'),
      c('\\underline{|}', 'Subrayado. En textos científicos se prefiere \\emph.'),
      c('\\textsuperscript{|}', 'Superíndice en el texto, fuera de una fórmula.'),
      c('\\textsubscript{|}', 'Subíndice en el texto, fuera de una fórmula.'),
      c('\\footnote{|}', 'Nota al pie, numerada sola.'),
      c('\\enquote{|}', 'Comillas correctas según el idioma del documento.', 'csquotes'),
    ]],
    ['Citas y bibliografía', [
      c('\\textcite{|}', 'Cita dentro de la frase: Autor (año).', 'biblatex'),
      c('\\parencite{|}', 'Cita entre paréntesis: (Autor, año).', 'biblatex'),
      c('\\citet{|}', 'Cita dentro de la frase: Autor (año).', 'natbib'),
      c('\\citep{|}', 'Cita entre paréntesis: (Autor, año).', 'natbib'),
      c('\\cite{|}', 'Cita básica. Funciona siempre; el aspecto depende del estilo.'),
      c('\\citeauthor{|}', 'Solo el autor de la referencia.', 'biblatex o natbib'),
      c('\\citeyear{|}', 'Solo el año de la referencia.', 'biblatex o natbib'),
      c('\\printbibliography', 'Escribe la lista de referencias.', 'biblatex'),
      c('\\bibliography{|}', 'Escribe la lista de referencias a partir del .bib, sin la extensión.'),
    ]],
    ['Referencias cruzadas', [
      c('\\label{|}', 'Pone un nombre a una sección, figura, tabla o ecuación. En figuras y tablas va después de \\caption.'),
      c('\\cref{|}', 'Escribe el tipo y el número: «figura 3». Admite varias etiquetas separadas por comas.', 'cleveref'),
      c('\\Cref{|}', 'Como \\cref, con mayúscula, para empezar una frase.', 'cleveref'),
      c('\\ref{|}', 'Escribe solo el número. Conviene poner ~ delante: figura~\\ref{…}.'),
      c('\\eqref{|}', 'Número de una ecuación entre paréntesis: (4).', 'amsmath'),
      c('\\pageref{|}', 'Página donde está la etiqueta.'),
      c('\\url{|}', 'Dirección web, tal cual.', 'hyperref o url'),
      c('\\href{|}{}', 'Enlace con texto: primero la dirección y después lo que se lee.', 'hyperref'),
    ]],
    ['Figuras y tablas', [
      c(bloque('figure'), 'Figura completa: imagen, pie y etiqueta. LaTeX la coloca donde cabe.', 'graphicx'),
      c('\\includegraphics[width=0.8\\linewidth]{|}', 'Imagen o PDF. El ancho se da como parte del renglón.', 'graphicx'),
      c('\\caption{|}', 'Pie de la figura o título de la tabla. Solo dentro de figure o table.'),
      c('\\centering', 'Centra lo que sigue, dentro de una figura o tabla.'),
      c('\\begin{table}[htbp]\n  \\centering\n  \\caption{|}\n  \\label{tab:}\n  \\begin{tabular}{lcc}\n    \\toprule\n    Columna & A & B \\\\\n    \\midrule\n    Fila & 1 & 2 \\\\\n    \\bottomrule\n  \\end{tabular}\n\\end{table}',
        'Tabla completa. lcc son tres columnas: una a la izquierda y dos centradas; & separa celdas y \\\\ acaba la fila.', 'booktabs'),
      c('\\toprule', 'Línea superior de la tabla. Después vienen \\midrule y \\bottomrule.', 'booktabs'),
      c('\\cmidrule(lr){|}', 'Línea solo bajo algunas columnas, por ejemplo 2-3.', 'booktabs'),
      c('\\multicolumn{2}{c}{|}', 'Celda que ocupa varias columnas: cuántas, alineación y texto.'),
    ]],
    ['Listas', [
      c(bloque('itemize'), 'Lista con viñetas.'),
      c(bloque('enumerate'), 'Lista numerada.'),
      c('\\begin{description}\n  \\item[|] \n\\end{description}', 'Lista de términos con su explicación. El término va entre corchetes.'),
      c('\\item |', 'Elemento nuevo, dentro de una lista.'),
    ]],
    ['Fórmulas', [
      c('$|$', 'Fórmula dentro del renglón.'),
      c(bloque('equation'), 'Ecuación en su propio renglón, con número y etiqueta.'),
      c('\\[\n  |\n\\]', 'Ecuación en su propio renglón, sin número.'),
      c('\\begin{align}\n  | &= \\\\\n   &= \n\\end{align}', 'Varias ecuaciones alineadas en el signo que sigue a &. Cada una lleva su número.', 'amsmath'),
    ]],
    ['Dentro de una fórmula', [
      c('\\frac{|}{}', 'Fracción: numerador y denominador.'),
      c('\\sqrt{|}', 'Raíz cuadrada. \\sqrt[3]{x} es la cúbica.'),
      c('_{|}', 'Subíndice. Con un solo carácter no hacen falta llaves: x_1.'),
      c('^{|}', 'Superíndice o exponente.'),
      c('\\sum_{|}^{}', 'Sumatorio, con límite inferior y superior.'),
      c('\\int_{|}^{}', 'Integral, con límite inferior y superior.'),
      c('\\left( | \\right)', 'Paréntesis que crecen con lo que llevan dentro.'),
      c('\\text{|}', 'Texto normal dentro de una fórmula, por ejemplo en un subíndice.', 'amsmath'),
      c('\\mathbf{|}', 'Letra en negrita, para vectores y matrices.'),
      c('\\bar{|}', 'Barra encima, para medias. \\hat{x} pone un acento circunflejo.'),
      c('\\alpha', 'Letra griega. Las demás son iguales: \\beta, \\sigma; con mayúscula, \\Delta.'),
      c('\\leq', 'Menor o igual (≤). \\geq es mayor o igual, \\neq distinto y \\approx aproximado.'),
      c('\\times', 'Signo de multiplicar (×). \\cdot es el punto y \\pm, más menos.'),
    ]],
    ['Números, unidades y siglas', [
      c('\\qty{|}{}', 'Número con unidad y espacio correcto: \\qty{2.5}{\\metre}.', 'siunitx'),
      c('\\num{|}', 'Número con el formato del documento, incluido 1e-3.', 'siunitx'),
      c('\\unit{|}', 'Unidad sin número: \\unit{\\metre\\per\\second}.', 'siunitx'),
      c('\\gls{|}', 'Sigla: la primera vez sale desarrollada y luego solo la forma corta.', 'glossaries'),
      c('\\acrfull{|}', 'Sigla siempre desarrollada, con la forma corta entre paréntesis.', 'glossaries'),
    ]],
    ['Espacios, páginas y notas de trabajo', [
      c('~', 'Espacio que no se parte al final del renglón: tabla~3.'),
      c('\\%', 'Signo de porcentaje. Un % sin barra empieza un comentario. Igual con \\&, \\_ y \\#.'),
      c('\\clearpage', 'Coloca las figuras pendientes y empieza página nueva.'),
      c('\\noindent', 'Empieza el párrafo sin sangría.'),
      c('\\vspace{|}', 'Espacio vertical con su unidad, por ejemplo 1em. Mejor usarlo poco.'),
      c('\\todo{|}', 'Nota pendiente al margen. Sale también en la pestaña Pendientes.', 'todonotes'),
      c('% |', 'Comentario: LaTeX no lo imprime.'),
    ]],
  ];

  // Lo que más se usa al escribir un texto científico; sale arriba del todo, y también en su grupo
  const PRIMEROS = ['\\section{|}', '\\textcite{|}', '\\parencite{|}', '\\cref{|}', '\\label{|}', '\\emph{|}',
    bloque('figure'), '\\begin{table}', '$|$', bloque('equation'), bloque('itemize'), '\\qty{|}{}'];
  const todos = GRUPOS.flatMap(([, l]) => l);
  const RECOMENDADOS = PRIMEROS.map((t) => todos.find((x) => x.tpl === t || (t === '\\begin{table}' && x.tpl.startsWith(t))));

  // Cómo se enseña una plantilla: en un renglón y con «…» donde se escribe
  function muestra(tpl) {
    const m = tpl.match(/^\\begin\{([^}]*)\}/);
    if (m) return m[0] + ' … \\end{' + m[1] + '}';
    return tpl.replace('|', '…').replace(/\s*\n\s*/g, ' ').replace(/\{\}/g, '{…}');
  }

  // Sin q, todos los grupos con los recomendados arriba. Con q, una sola lista con lo que contiene todas sus palabras
  // (comando, uso, paquete o nombre del grupo): primero lo que empieza por q, luego lo que la lleva en el uso o el comando
  const llano = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  function buscar(q) {
    q = llano(q).trim();
    const ps = q.split(/\s+/).filter(Boolean);
    if (!ps.length) return [['Recomendados', RECOMENDADOS], ...GRUPOS];
    const hallados = [];
    for (const [g, l] of GRUPOS) {
      for (const x of l) {
        const tpl = llano(x.tpl), para = llano(x.para), propio = [tpl, para, llano(x.paq)].join(' ');
        if (!ps.every((p) => (propio + ' ' + llano(g)).includes(p))) continue;
        const nombre = tpl.replace(/^\\(begin\{)?/, '');
        hallados.push({ x, pt: tpl.startsWith(q) || nombre.startsWith(q) || para.startsWith(q) ? 0 : ps.every((p) => propio.includes(p)) ? 1 : 2 });
      }
    }
    hallados.sort((a, b) => a.pt - b.pt);   // el orden del catálogo decide los empates
    return hallados.length ? [['Resultados', hallados.map((h) => h.x)]] : [];
  }

  window.GuiaLatex = { RECOMENDADOS, GRUPOS, muestra, buscar };
})();
