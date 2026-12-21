"""Informe de compilacion para Claude: avisos y errores del log agrupados por tipo y localizados en el fuente.

Lee build/status.json y el log de LaTeX, sigue la pila de ficheros abiertos del log (los parentesis) para saber
en que fichero salio cada aviso y construye un Markdown con ejemplos del codigo. Todo es marcado LaTeX/BibTeX:
nada aqui escribe ni reformula texto cientifico, y el propio informe se lo recuerda a quien lo lea.
Nunca lanza: un log raro solo da menos localizaciones.
"""
import json
import os
import re
import tempfile
import time
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

MAX_TOTAL = 60_000        # tamano maximo del informe
NO_SEGURO = "fichero no identificado"
MAX_LINEA_LOG = 79        # TeX parte las lineas del log a 79 caracteres
EXT_FICHERO = ("tex", "sty", "cls", "cfg", "def", "clo", "fd", "bbl", "aux", "toc", "lof", "lot", "out", "ltx")
FLOTANTES = ("figure", "figure*", "table", "table*", "wrapfigure", "sidewaysfigure", "sidewaystable",
             "longtable", "algorithm", "listing")
RUTA_INFORME = "build/informe_avisos.md"

# ------------------------------------------------------------ lectura del log
_RE_NO_UNIR = re.compile(r"^(?:\./)?(?:[A-Za-z]:)?[^\s:][^:]*\.[A-Za-z]\w*:\d+: |^! |^l\.\d+ |^Overfull|^Underfull")


def _unir_lineas(log):
    """Une las lineas que TeX parte a 79 caracteres (misma logica que build.unir_lineas)."""
    res, abierta = [], False
    for ln in log.splitlines():
        if abierta and ln and not _RE_NO_UNIR.match(ln):
            res[-1] += ln
        else:
            res.append(ln)
        abierta = MAX_LINEA_LOG in (len(ln), len(ln.encode("utf-8", errors="replace")))
    return res


_RE_ABRE = re.compile(r'\(("?)((?:[A-Za-z]:)?[^\s()"]+?\.(?:' + "|".join(EXT_FICHERO) + r'))\1(?=[\s)(]|$)', re.I)
_RE_AVISO_INI = re.compile(
    r"^(?:(?:LaTeX|Package|Class)\b[^:\n]{0,80}?Warning:|LaTeX Font Warning:|pdfTeX warning|Overfull \\[hv]box|"
    r"Underfull \\[hv]box|Missing character:|Text page \d+ contains only floats|Marginpar on page)")
_RE_CONTINUA = re.compile(r"^\([\w.-]+\)\s+")
_RE_DESCARTE = re.compile(r"^(?:(?:\./)?(?:[A-Za-z]:)?[^\s:][^:]*\.[A-Za-z]\w*:\d+: |! )")   # error de LaTeX: su contexto no cuenta
_RE_LINEA_N = re.compile(r"\bon input line (\d+)")
_RE_LINEAS_N = re.compile(r"\b(?:at|detected at) lines? (\d+)(?:--(\d+))?")


def _ruta_proyecto(raiz, ruta_log):
    """Ruta del log -> ruta relativa (posix) de un fichero .tex/.bib del proyecto, o None."""
    try:
        s = ruta_log.strip().strip('"').replace("\\", "/")
        base = Path(raiz).resolve()
        p = Path(s)
        full = (p if p.is_absolute() else base / p).resolve()
        rel = full.relative_to(base)
    except (OSError, ValueError):
        return None
    if not rel.parts or rel.parts[0] in ("build", "tools") or full.suffix.lower() not in (".tex", ".bib"):
        return None
    return rel.as_posix() if full.is_file() else None


class _Proyecto:
    """Cache de lectura de los fuentes del proyecto."""

    def __init__(self, raiz):
        self.raiz, self._c = Path(raiz), {}

    def lineas(self, rel):
        if rel not in self._c:
            try:
                txt = (self.raiz / rel).read_text(encoding="utf-8-sig", errors="replace")
                self._c[rel] = txt.splitlines()
            except OSError:
                self._c[rel] = None
        return self._c[rel]


# ------------------------------------------------------------ tipos de aviso conocidos
def _n(x):
    return re.sub(r"\s+", " ", x).strip()


# (regex sobre el mensaje, clave, titulo, extra, pista)
_TIPOS = [
    (r"`!?h' float specifier changed to", "especificador", "Especificador de flotante cambiado (`[h]`/`[!h]` → `[!ht]`)", None,
     "LaTeX casi nunca respeta `[h]` ni `[!h]` y lo cambia por su cuenta. Usa `[!htbp]` o `[tbp]`; "
     "si la figura debe quedarse justo ahí, con `\\usepackage{float}` se puede usar `[H]`."),
    (r"Float too large for page", "float_grande", "Flotante demasiado grande para la página", "pt",
     "Sobra altura: limita la de la figura (p. ej. `height=0.9\\textheight,keepaspectratio` en `\\includegraphics`, "
     "o `\\resizebox` en tablas), "
     "o permite que ocupe una página propia con `[p]`."),
    (r"Text page \d+ contains only floats", "solo_flotantes", "Página de texto con solo flotantes", "pag",
     "Hay demasiados flotantes seguidos: relaja los especificadores (`[!htbp]`), añade `\\FloatBarrier` "
     "(paquete `placeins`) o reordena con `\\clearpage` en puntos concretos."),
    (r"^Overfull \\hbox", "overfull_h", "Overfull \\hbox (línea que se sale del margen)", "pt",
     "Líneas más anchas que el margen: revisa tablas anchas (`\\resizebox`, `tabularx`, `\\small`), "
     "URLs largas (`\\url`) y palabras largas sin sitio para cortarse: añade guiones (`\\-`), `\\hyphenation{...}`, o `\\sloppy` solo en ese párrafo."),
    (r"^Underfull \\hbox", "underfull_h", "Underfull \\hbox (línea demasiado holgada)", None,
     "Línea con espacios muy estirados, normalmente por un `\\\\` o `\\newline` forzado o columnas estrechas."),
    (r"^Overfull \\vbox", "overfull_v", "Overfull \\vbox (página demasiado llena)", "pt",
     "Un bloque no cabe en la página: revisa flotantes grandes y `\\vspace` fijos."),
    (r"^Underfull \\vbox", "underfull_v", "Underfull \\vbox (página con huecos)", None,
     "Página con espacio vertical sin rellenar, típico antes de un flotante grande o un salto de página."),
    (r"Font shape .* (?:undefined|not available)|Some font shapes were not available|Font shape `[^']*' in size", "fuente",
     "Forma de fuente no disponible o sustituida", "id",
     "La fuente no tiene esa variante y LaTeX usa otra: carga una familia que la tenga, o acepta la sustitución."),
    (r"Token not allowed in a PDF string", "token_pdf", "Token no permitido en una cadena PDF (hyperref)", None,
     "Un comando de formato dentro de un título o marcador: usa `\\texorpdfstring{versión TeX}{versión texto plano}`."),
    (r"Citation [`'].*undefined", "cita", "Cita sin definir", "id",
     "La clave no existe en el `.bib` o falta ejecutar bibtex/biber: comprueba la clave y vuelve a compilar."),
    (r"Reference [`'].*undefined", "ref", "Referencia sin definir", "id",
     "El `\\label` no existe o aún no se ha procesado (compila dos veces): comprueba el nombre."),
    (r"Label [`'].*multiply defined", "etiqueta_duplicada", "Etiqueta definida más de una vez", "id",
     "Dos `\\label` con el mismo nombre: renombra una y sus `\\ref`, si los tiene."),
    (r"There were undefined references", "refs_resumen", "Hay referencias sin definir (resumen)", None,
     "Resumen de los avisos de referencias o citas; se resuelve al corregirlos y recompilar."),
    (r"Empty `?thebibliography|Empty bibliography", "bib_vacia", "Bibliografía vacía", None,
     "No hay citas en el documento o aún no se ha ejecutado bibtex/biber."),
    (r"Package (?:natbib|biblatex) Warning|Package (?:natbib|biblatex)\b.*Warning", "bib_paquete", "Avisos de natbib/biblatex", None,
     "Suelen indicar citas o claves sin resolver o formatos incompatibles: lee el texto del aviso."),
    (r"Marginpar on page \d+ moved|Marginpar", "marginpar", "Nota al margen movida", "pag",
     "Hay demasiadas notas al margen cerca: separa las notas o acorta la más larga."),
]
_TIPOS = [(re.compile(r, re.I | re.S), k, t, e, h) for r, k, t, e, h in _TIPOS]


def _normalizar(msg):
    s = _RE_LINEA_N.sub("", msg)
    s = _RE_LINEAS_N.sub("", s)
    s = re.sub(r"\d+(?:\.\d+)?\s*pt", "Xpt", s)
    s = re.sub(r"\d+", "N", s)
    return _n(s).rstrip(".")


def _clasificar(msg):
    """-> (clave, titulo, extra, pista). Un tipo desconocido se agrupa por su texto normalizado."""
    for rx, clave, titulo, extra, pista in _TIPOS:
        if rx.search(msg):
            return clave, titulo, extra, pista
    n = _normalizar(msg)
    return "otro:" + n, n[:140] or "Aviso", None, None


def _extra_de(msg, tipo):
    if tipo == "pt":
        m = re.search(r"by ([\d.]+)\s*pt", msg) or re.search(r"\(([\d.]+)\s*pt too", msg)
        if m:
            try:
                return float(m.group(1))
            except ValueError:
                return None
    elif tipo == "pag":
        m = re.search(r"page (\d+)", msg)
        return int(m.group(1)) if m else None
    elif tipo == "id":
        m = re.search(r"[`']([^']*)'", msg)
        return m.group(1) if m else None
    return None


def _fmt_pt(x):
    return f"{x:.1f} pt"


# ------------------------------------------------------------ analisis del log
def analizar_log(raiz, log_texto):
    """Avisos del log con su posicion. -> [{texto, clave, titulo, pista, extra_tipo, extra, fichero, linea, seguro}]
    fichero es la ruta relativa del proyecto o None; seguro es False si la pila de ficheros no es de fiar."""
    res = []
    try:
        proy = _Proyecto(raiz)
        lineas = _unir_lineas(log_texto if isinstance(log_texto, str) else "")
        pila, desbordada, saltar = [], False, False   # pila: ruta del log, o None para un parentesis que no abre fichero
        i = 0
        while i < len(lineas):
            ln = lineas[i]
            i += 1
            if saltar:
                if not ln.strip():
                    saltar = False
                continue
            if _RE_AVISO_INI.match(ln):
                msg = ln
                while i < len(lineas) and _RE_CONTINUA.match(lineas[i]):
                    msg += " " + _RE_CONTINUA.sub("", lineas[i])
                    i += 1
                if re.match(r"^(?:Overfull|Underfull)", ln):
                    saltar = True   # le sigue el volcado de la caja, con texto del documento y parentesis sueltos
                _anotar(res, proy, raiz, msg, pila, desbordada)
                continue
            if _RE_DESCARTE.match(ln):
                saltar = True
                continue
            if _RE_CONTINUA.match(ln):
                continue
            j = 0
            while j < len(ln):
                c = ln[j]
                if c == "(":
                    m = _RE_ABRE.match(ln, j)
                    if m:
                        pila.append(m.group(2))
                        j = m.end()
                        continue
                    pila.append(None)
                elif c == ")":
                    if pila:
                        pila.pop()
                    else:
                        desbordada = True
                j += 1
    except Exception:
        pass
    return res


def _anotar(res, proy, raiz, msg, pila, desbordada):
    clave, titulo, tipo_extra, pista = _clasificar(msg)
    m = _RE_LINEA_N.search(msg)
    linea = int(m.group(1)) if m else None
    if linea is None:
        m = _RE_LINEAS_N.search(msg)
        linea = int(m.group(1)) if m else None
    cima = next((p for p in reversed(pila) if p), None)
    rel = _ruta_proyecto(raiz, cima) if cima else None
    seguro = rel is not None and not desbordada
    if seguro and linea is not None:
        fuente = proy.lineas(rel)
        if fuente is None or linea > len(fuente):
            seguro = False   # esa linea no existe en ese fichero: la pila se ha desajustado
    res.append({"texto": _n(msg), "clave": clave, "titulo": titulo, "pista": pista, "extra_tipo": tipo_extra,
                "extra": _extra_de(msg, tipo_extra), "fichero": rel, "linea": linea, "seguro": seguro})


def _avisos_de_status(avisos):
    """Avisos de status.json (cadenas sin fichero) como instancias sin posicion."""
    res = []
    for a in avisos if isinstance(avisos, list) else []:
        t = a if isinstance(a, str) else (a.get("mensaje") if isinstance(a, dict) else None)
        if not isinstance(t, str) or not t.strip():
            continue
        clave, titulo, tipo_extra, pista = _clasificar(t)
        res.append({"texto": _n(t), "clave": clave, "titulo": titulo, "pista": pista, "extra_tipo": tipo_extra,
                    "extra": _extra_de(t, tipo_extra), "fichero": None, "linea": None, "seguro": False})
    return res


def _grupos(instancias):
    g = OrderedDict()
    for x in instancias:
        d = g.setdefault(x["clave"], {"clave": x["clave"], "titulo": x["titulo"], "pista": x["pista"],
                                      "extra_tipo": x["extra_tipo"], "instancias": []})
        d["instancias"].append(x)
    return sorted(g.values(), key=lambda d: -len(d["instancias"]))


# ------------------------------------------------------------ fuente: entornos y contexto
_RE_ENTORNO = re.compile(r"\\(begin|end)\s*\{([^}]*)\}")


def _sin_comentario(ln):
    i = 0
    while i < len(ln):
        if ln[i] == "\\":
            i += 2
            continue
        if ln[i] == "%":
            return ln[:i]
        i += 1
    return ln


def _bloque(proy, rel, linea):
    """Texto del flotante que contiene la linea (si cabe en ~15 lineas) o +-3 lineas alrededor. -> (ini, fin, [lineas])"""
    fuente = proy.lineas(rel)
    if not fuente or not (1 <= linea <= len(fuente)):
        return None
    ini = fin = None
    prof = {}
    cierre_propio_ignorado = False
    for j in range(linea, max(0, linea - 40), -1):
        toks = list(_RE_ENTORNO.finditer(_sin_comentario(fuente[j - 1])))
        for m in reversed(toks):
            env = m.group(2)
            if env not in FLOTANTES:
                continue
            if m.group(1) == "end":
                if j == linea and not cierre_propio_ignorado:
                    cierre_propio_ignorado = True
                else:
                    prof[env] = prof.get(env, 0) + 1
            elif prof.get(env, 0) > 0:
                prof[env] -= 1
            else:
                ini, entorno = j, env
                break
        if ini:
            break
    if ini:
        for k in range(linea, min(len(fuente), ini + 60) + 1):
            if any(m.group(1) == "end" and m.group(2) == entorno for m in _RE_ENTORNO.finditer(_sin_comentario(fuente[k - 1]))):
                fin = k
                break
        if fin and fin - ini + 1 <= 15:
            return ini, fin, fuente[ini - 1:fin]
    a, b = max(1, linea - 3), min(len(fuente), linea + 3)
    return a, b, fuente[a - 1:b]


def _ejemplo(proy, rel, linea):
    b = _bloque(proy, rel, linea)
    if not b:
        return None
    ini, fin, ls = b
    cuerpo = "\n".join(l.replace("```", "'''") for l in ls)
    return f"`{rel}:{linea}` (líneas {ini}–{fin})\n\n```latex\n{cuerpo}\n```"


_RE_FLOTANTE_H = re.compile(r"\\begin\s*\{(?:figure|table)\*?\}[ \t]*\[(!?h)\]")


def _flotantes_h(raiz, principal):
    """Flotantes con [h] o [!h] en los .tex alcanzables desde principal. -> [(rel, linea)]"""
    res = []
    try:
        import arreglos
        for rel, doc, _ in arreglos._recorrer(raiz, principal):
            for i, ln in enumerate(doc.contenidos):
                if _RE_FLOTANTE_H.search(_sin_comentario(ln)):
                    res.append((rel, i + 1))
    except Exception:
        pass
    return res


# ------------------------------------------------------------ Markdown
def _lista_cortada(items, tope):
    if len(items) <= tope:
        return ", ".join(items)
    return ", ".join(items[:tope]) + f" … (y {len(items) - tope} más)"


def _ubicaciones(grupo, tope, origen=None):
    """Lineas «fichero: n, n, n» agrupadas por fichero, con el exceso en pt cuando el tipo lo tiene."""
    por = OrderedDict()
    for x in grupo["instancias"]:
        k = x["fichero"] if x["seguro"] else NO_SEGURO
        por.setdefault(k, []).append(x)
    filas = []
    for k, xs in por.items():
        datos = []
        sin_linea = 0
        for x in sorted(xs, key=lambda x: (x["linea"] is None, x["linea"] or 0)):
            if x["linea"] is None:
                sin_linea += 1
                continue
            e = x["extra"]
            datos.append(str(x["linea"]) + (f" ({_fmt_pt(e)})" if grupo["extra_tipo"] == "pt" and e is not None else ""))
        if sin_linea:
            datos.append(f"{sin_linea} sin línea" if datos else f"{sin_linea} aviso{'s' if sin_linea > 1 else ''} sin línea (LaTeX no dice dónde)")
        filas.append(f"- {k}: " + _lista_cortada(datos, tope))
    if origen:
        filas.append("- Posibles orígenes (flotantes con `[h]`/`[!h]`): "
                     + _lista_cortada([f"{r}:{n}" for r, n in origen], tope))
    return filas


def _resumen_extra(grupo):
    xs = [x["extra"] for x in grupo["instancias"] if x["extra"] is not None]
    if grupo["extra_tipo"] == "pt" and xs:
        if min(xs) == max(xs):
            return f"exceso de {_fmt_pt(xs[0])}"
        return f"excesos entre {_fmt_pt(min(xs))} y {_fmt_pt(max(xs))}"
    if grupo["extra_tipo"] == "pag" and xs:
        return "páginas " + _lista_cortada([str(p) for p in sorted(set(xs))], 12)
    if grupo["extra_tipo"] == "id" and xs:
        return _lista_cortada(["`" + str(p) + "`" for p in dict.fromkeys(xs)], 12)
    return ""


def _seccion_grupo(proy, raiz, principal, grupo, n_ej, tope, cache_h):
    n = len(grupo["instancias"])
    t = [f"### {n} × {grupo['titulo']}"]
    res = _resumen_extra(grupo)
    if res:
        t.append(f"({res})")
    if grupo["clave"] == "especificador":
        if cache_h[0] is None:
            cache_h[0] = _flotantes_h(raiz, principal)
        origen = cache_h[0]
    else:
        origen = None
    t.append("")
    t += _ubicaciones(grupo, tope, origen)
    if grupo["pista"]:
        t += ["", "Pista: " + grupo["pista"]]
    ejemplos = []
    if n_ej:
        vistos = set()
        candidatos = [(x["fichero"], x["linea"]) for x in grupo["instancias"] if x["seguro"] and x["linea"]]
        if origen and not candidatos:
            candidatos = list(origen)
        for rel, ln in candidatos:
            if (rel, ln) in vistos:
                continue
            vistos.add((rel, ln))
            e = _ejemplo(proy, rel, ln)
            if e:
                ejemplos.append(e)
            if len(ejemplos) >= n_ej:
                break
    for e in ejemplos:
        t += ["", e]
    return "\n".join(t)


def _errores_md(proy, errores, n_ej):
    if not errores:
        return ""
    t = ["## Errores", ""]
    for e in errores[:10]:
        if isinstance(e, dict):
            f, ln, m = e.get("fichero"), e.get("linea"), e.get("mensaje")
        else:
            f, ln, m = "", 0, e
        m = m if isinstance(m, str) else str(m)
        donde = (f + (f":{ln}" if isinstance(ln, int) and ln else "")) if isinstance(f, str) and f else "sin posición"
        t.append(f"- `{donde}`: {_n(m)[:500]}")
        rel = f.replace("\\", "/")[2:] if isinstance(f, str) and f.startswith(("./", ".\\")) else f
        if n_ej and isinstance(rel, str) and rel and isinstance(ln, int) and ln > 0 and _ruta_proyecto(proy.raiz, rel):
            ej = _ejemplo(proy, rel, ln)
            if ej:
                t += ["", ej, ""]
    return "\n".join(t)


def _contexto(raiz, principal, status):
    motor = "lualatex"
    try:
        ini = (Path(raiz) / principal).read_text(encoding="utf-8-sig", errors="replace")[:2000]
        m = re.search(r"^%\s*!TEX\s+(?:TS-)?program\s*=\s*(pdflatex|xelatex|lualatex)\s*$", ini, re.M | re.I)
        if m:
            motor = m.group(1).lower()
    except OSError:
        pass
    ok = status.get("ok")
    pag = status.get("paginas")
    filas = [f"- Proyecto: {Path(raiz).resolve().name}", f"- Fichero principal: {principal}", f"- Motor: {motor}",
             "- Resultado: " + ("compilación correcta" if ok else "con errores")
             + (f", {pag} páginas" if isinstance(pag, int) and not isinstance(pag, bool) else ""),
             f"- Fecha: {datetime.now().strftime('%Y-%m-%d %H:%M')}"]
    return "\n".join(filas)


REGLAS = (
    "## Reglas para Claude\n\n"
    "- Corrige solo marcado LaTeX/BibTeX o configuración (paquetes, opciones, entornos, rutas, claves).\n"
    "- No reescribas, no reformules y no añadas texto científico: ni frases, ni títulos, ni pies de figura.\n"
    "- Responde con cambios concretos por `fichero:línea` en la forma «antes → después».\n"
    "- Si un arreglo necesita una decisión de contenido, dilo y no te la inventes."
)


def _lista_md(titulo, items, tope=30):
    items = [str(x) for x in items if isinstance(x, (str, int))]
    if not items:
        return ""
    return f"- {titulo} ({len(items)}): " + _lista_cortada(["`" + x + "`" for x in items], tope)


def _construir(raiz, principal, status, grupos, errores, propuestas, n_ej, tope, proy):
    partes = ["# Informe de compilación para Claude", "", _contexto(raiz, principal, status), "", REGLAS, ""]
    e = _errores_md(proy, errores, n_ej)
    if e:
        partes += [e, ""]
    partes.append("## Avisos")
    partes.append("")
    if not grupos:
        partes += ["Sin avisos de LaTeX en el log.", ""]
    cache_h = [None]
    for g in grupos:
        partes += [_seccion_grupo(proy, raiz, principal, g, n_ej, tope, cache_h), ""]
    partes += ["## Ya tienen botón «Arreglar» en el editor", ""]
    props = [p for p in (propuestas or []) if isinstance(p, dict) and isinstance(p.get("descripcion"), str)]
    if props:
        partes.append("No los repitas: el usuario los aplica con un clic (y se pueden deshacer).")
        partes.append("")
        partes += [f"- {p['descripcion']}" for p in props]
    else:
        partes.append("Ninguno por ahora.")
    partes += ["", "## Citas, referencias y desbordes", ""]
    filas = [_lista_md("Citas indefinidas", status.get("citas_indefinidas") or []),
             _lista_md("Referencias indefinidas", status.get("refs_indefinidas") or [])]
    ov = status.get("overfull")
    if isinstance(ov, int) and not isinstance(ov, bool):
        filas.append(f"- Líneas desbordadas (overfull): {ov}")
    filas = [f for f in filas if f]
    partes += filas or ["Sin citas ni referencias indefinidas."]
    return "\n".join(partes).rstrip() + "\n"


def generar(raiz, principal, status, log_texto, propuestas=None):
    """Informe en Markdown. Reduce ejemplos y listas de posiciones hasta caber en MAX_TOTAL. Nunca lanza."""
    try:
        status = status if isinstance(status, dict) else {}
        proy = _Proyecto(raiz)
        inst = analizar_log(raiz, log_texto)
        unido = log_texto if isinstance(log_texto, str) else ""
        # avisos de status que el log no recoge (p. ej. los de bibtex): sin posicion
        textos, log_n = {x["texto"] for x in inst}, _n(unido)
        resto = [a for a in (status.get("avisos") or []) if isinstance(a, str) and a.strip()
                 and _n(a) not in textos and _n(a)[:60] not in log_n]
        inst += _avisos_de_status(resto if inst else status.get("avisos"))
        grupos = _grupos(inst)
        errores = status.get("errores") if isinstance(status.get("errores"), list) else []
        for n_ej, tope in ((3, 40), (2, 40), (1, 25), (0, 25), (0, 10), (0, 3)):
            md = _construir(raiz, principal, status, grupos, errores, propuestas, n_ej, tope, proy)
            if len(md) <= MAX_TOTAL:
                return md
        nota = "\n\n[Informe truncado: demasiado largo.]\n"
        return md[:MAX_TOTAL - len(nota)] + nota
    except Exception as e:   # un fallo inesperado no debe tumbar el servidor
        return f"# Informe de compilación para Claude\n\nNo se pudo generar el informe completo ({type(e).__name__}).\n"


def leer_build(raiz):
    """-> (status, log_texto) de la ultima compilacion; status None si no hay build/status.json."""
    base = Path(raiz) / "build"
    try:
        status = json.loads((base / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, ""
    if not isinstance(status, dict):
        return None, ""
    carpeta = base / ".solo" if status.get("solo") else base
    try:
        log = (carpeta / "main.log").read_text(encoding="utf-8", errors="replace")
    except OSError:
        log = ""
    return status, log


def generar_desde_build(raiz, principal, propuestas=None):
    """Lee build/ y genera el informe; None si todavia no hay compilacion."""
    status, log = leer_build(raiz)
    if status is None:
        return None
    return generar(raiz, principal, status, log, propuestas)


def guardar(raiz, markdown):
    """Escribe build/informe_avisos.md (atomico, UTF-8, finales LF). -> ruta relativa."""
    destino = Path(raiz) / "build" / "informe_avisos.md"
    destino.parent.mkdir(parents=True, exist_ok=True)
    datos = markdown.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
    fd, tmp = tempfile.mkstemp(dir=str(destino.parent), prefix=".tmp_inf_")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(datos)
        for i in range(5):
            try:
                os.replace(tmp, destino)
                break
            except PermissionError:
                if i == 4:
                    raise
                time.sleep(0.2)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return RUTA_INFORME
