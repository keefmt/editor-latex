/* Visor del PDF compilado: PDF.js en local. Conserva página y zoom al recargar y da
   las coordenadas que usa SyncTeX (puntos desde la esquina superior izquierda). */
import * as pdfjs from './vendor/pdfjs/pdf.min.mjs';

globalThis.pdfjsLib = pdfjs;   // pdf_viewer.mjs lo toma de aquí
const { EventBus, PDFFindController, PDFLinkService, PDFViewer, LinkTarget } = await import('./vendor/pdfjs/pdf_viewer.mjs');
const BASE = new URL('./vendor/pdfjs/', import.meta.url).href;
pdfjs.GlobalWorkerOptions.workerSrc = BASE + 'pdf.worker.min.mjs';

const limitar = (x, a, b) => Math.max(a, Math.min(b, x));

/* alDobleClic({pagina, x, y, palabra}); alCambiar(): página, zoom o posición;
   alBuscar({actual, total, estado}) */
export function crearVisor({ contenedor, alDobleClic, alCambiar, alBuscar }) {
  const bus = new EventBus();
  const enlaces = new PDFLinkService({ eventBus: bus, externalLinkTarget: LinkTarget.BLANK });
  const busqueda = new PDFFindController({ eventBus: bus, linkService: enlaces });
  const v = new PDFViewer({
    container: contenedor, viewer: contenedor.firstElementChild, eventBus: bus,
    linkService: enlaces, findController: busqueda, annotationEditorMode: pdfjs.AnnotationEditorType.DISABLE,
  });
  enlaces.setViewer(v);

  let doc = null;
  let escala = 'page-width';
  let pos = null;          // {pagina, frac}: última posición vista
  let cargando = false;    // mientras se monta un PDF, el scroll no es del usuario
  let turno = 0;
  let pendiente = null;    // PDF pedido con el panel oculto: se monta al mostrarlo
  const visible = () => contenedor.clientWidth > 0;

  const arriba = (div) => div.getBoundingClientRect().top - contenedor.getBoundingClientRect().top + contenedor.scrollTop;
  function leerPos() {
    if (!doc || !visible()) return pos;
    const y = contenedor.scrollTop;
    for (let i = 0; i < v.pagesCount; i++) {
      const d = v.getPageView(i).div, a = arriba(d);
      if (a + d.offsetHeight > y) return { pagina: i + 1, frac: (y - a) / d.offsetHeight };
    }
    return pos;
  }
  function irAPos(p) {
    if (!p || !v.pagesCount) return;
    const d = v.getPageView(limitar(p.pagina, 1, v.pagesCount) - 1).div;
    contenedor.scrollTop = arriba(d) + p.frac * d.offsetHeight;
  }
  contenedor.addEventListener('scroll', () => {
    if (cargando || !visible()) return;
    pos = leerPos();
    alCambiar();
  });
  bus.on('pagechanging', () => alCambiar());
  bus.on('scalechanging', () => alCambiar());

  async function montar(nuevo, destino) {
    const viejo = doc;
    cargando = true;
    try {
      const listo = new Promise((ok) => bus.on('pagesinit', ok, { once: true }));
      doc = nuevo;
      v.setDocument(nuevo);
      enlaces.setDocument(nuevo);
      await listo;
      v.currentScaleValue = escala;
      irAPos(destino);
      pos = destino;
    } finally {
      if (doc === nuevo) cargando = false;
      if (viejo && viejo !== nuevo) viejo.loadingTask.destroy();
    }
    alCambiar();
    // Si hay páginas de otro tamaño, se recoloca; salvo que el usuario ya se haya movido
    const y = contenedor.scrollTop;
    v.pagesPromise.then(() => {
      if (doc === nuevo && Math.abs(contenedor.scrollTop - y) < 2) irAPos(destino);
    }, () => {});
  }

  // Descarga antes de sustituir: hasta entonces se sigue viendo el PDF anterior
  async function abrir(url, cabeceras, destino) {
    const n = ++turno;
    const nuevo = await pdfjs.getDocument({
      url, httpHeaders: cabeceras, standardFontDataUrl: BASE + 'standard_fonts/', isEvalSupported: false,
    }).promise;
    if (n !== turno) { nuevo.loadingTask.destroy(); return; }
    const fin = destino || leerPos() || { pagina: 1, frac: 0 };
    if (pendiente) pendiente.nuevo.loadingTask.destroy();
    pendiente = null;
    if (visible()) await montar(nuevo, fin);
    else { pendiente = { nuevo, fin }; pos = fin; }
  }

  let ancho = contenedor.clientWidth;
  new ResizeObserver(() => {
    const w = contenedor.clientWidth;
    if (!w) return;
    if (pendiente) {
      const p = pendiente; pendiente = null; ancho = w;
      montar(p.nuevo, p.fin);
    } else if (doc && !cargando && w !== ancho) {
      ancho = w;
      if (!Number.isFinite(+escala)) {
        const p = pos;
        cargando = true;
        v.currentScaleValue = escala;
        irAPos(p);
        cargando = false;
      }
    }
  }).observe(contenedor);

  contenedor.addEventListener('dblclick', (e) => {
    const div = e.target.closest && e.target.closest('.page');
    if (!div || !doc) return;
    const pag = v.getPageView(+div.dataset.pageNumber - 1), r = div.getBoundingClientRect();
    const [X, Y] = pag.viewport.convertToPdfPoint(e.clientX - r.left - div.clientLeft, e.clientY - r.top - div.clientTop);
    const caja = pag.pdfPage ? pag.pdfPage.view : pag.viewport.viewBox;
    alDobleClic({ pagina: pag.id, x: X - caja[0], y: caja[3] - Y, palabra: String(getSelection()).trim() });
  });

  // Muestra un rectángulo de SyncTeX: h izquierda, v base, W ancho, H alto, en puntos
  function senalar({ pagina, h, v: base, W, H }) {
    if (!doc || pagina < 1 || pagina > v.pagesCount) return false;
    const pag = v.getPageView(pagina - 1), s = pag.viewport.scale;
    const top = (base - H) * s;
    contenedor.scrollTop = arriba(pag.div) + pag.div.clientTop + top - contenedor.clientHeight / 3;
    const m = document.createElement('div');
    m.className = 'marca-synctex';
    m.style.cssText = `left:${h * s - 3}px;top:${top - 2}px;width:${W * s + 6}px;height:${Math.max(H * s, 10) + 4}px`;
    pag.div.append(m);
    setTimeout(() => m.remove(), 2500);
    return true;
  }

  bus.on('updatefindmatchescount', ({ matchesCount: c }) => alBuscar({ actual: c.current, total: c.total }));
  bus.on('updatefindcontrolstate', ({ state, matchesCount: c }) =>
    alBuscar({ actual: c.current, total: c.total, sin: state === 1 }));

  return {
    abrir,
    senalar,
    ocupado: () => cargando || !!pendiente,
    get pagina() { return v.currentPageNumber; },
    set pagina(n) { if (doc) v.currentPageNumber = limitar(Math.round(n) || 1, 1, v.pagesCount); },
    get paginas() { return doc ? v.pagesCount : 0; },
    get escala() { return escala; },
    get porcentaje() { return Math.round(v.currentScale * 100); },
    ponerEscala(e) {
      escala = e;
      if (!doc || !visible()) return;
      const p = leerPos();
      cargando = true;
      v.currentScaleValue = e;
      irAPos(p);
      cargando = false;
      pos = p;
      alCambiar();
    },
    posicion: () => leerPos(),
    buscar(texto, atras, otra) {
      bus.dispatch('find', { source: null, type: otra ? 'again' : '', query: texto, caseSensitive: false, entireWord: false,
        highlightAll: true, findPrevious: !!atras, matchDiacritics: false });
    },
    cerrarBusqueda() { bus.dispatch('findbarclose', { source: null }); },
  };
}
