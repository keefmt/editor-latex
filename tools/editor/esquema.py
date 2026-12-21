"""Esquema de todo el proyecto: los títulos (\\part ... \\subsubsection) y las figuras y tablas de cada .tex, en el
orden real del documento. Parte del documento principal y expande \\input, \\include y \\subfile en el punto exacto
donde aparecen: primero lo que hay en el principal antes del \\input, luego lo del fichero incluido y después lo que
el principal tiene tras él. No escribe nada y solo usa la biblioteca estándar.

Las reglas de lectura son las de tools/check_refs.py: los comentarios (% no escapado) no cuentan, los nombres se
resuelven como LaTeX (ROOT/nombre.tex y, si no existe, ROOT/nombre) y los que llevan # (argumentos de una macro) se
saltan. Se admite lo mismo que el esquema del fichero abierto que calcula app.js (títulos con * y [corto]).

Cada elemento es {fichero, linea, nivel, tipo, texto, label}:
  - fichero: ruta con / relativa a la raíz; linea: desde 1.
  - nivel absoluto: part 0, chapter 1, section 2, subsection 3, subsubsection 4. Una figura o tabla (tipo «figure»
    o «table») cuelga del último título visto, un nivel más abajo (máximo 5); es el último en el orden del
    documento, aunque ese título esté en otro fichero.
  - tipo «falta» (el fichero incluido no existe), «ciclo» (ya se está expandiendo: no se vuelve a entrar) o «limite»
    (se pasó de MAX_PROFUNDIDAD): están en el fichero y la línea del \\input; texto es el nombre tal como se escribió.
Cambio de fichero: no hay elementos de separación; quien pinta compara el campo «fichero» de cada elemento con el
anterior (también al volver al principal tras un \\input).

Etiqueta de un título: el primer \\label dentro del propio título o el que va justo detrás (solo espacios y saltos
de línea de por medio). Un \\label más lejos no se le atribuye. En una figura o tabla, el primer \\label de su entorno.
"""
import bisect
import os
from collections import OrderedDict
import re
import sys
import threading
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
if str(TOOLS) not in sys.path:
    sys.path.append(str(TOOLS))
import check_refs as cr  # noqa: E402

MAX_PROFUNDIDAD = 20   # \input anidados (el principal es el 0)
MAX_ELEMENTOS = 5000   # elementos emitidos
MAX_PASOS = 5000       # \input visitados: sin títulos de por medio, una cadena de \input repetidos crece como b^profundidad
MAX_CACHE = 1000

NIVEL = {"part": 0, "chapter": 1, "section": 2, "subsection": 3, "subsubsection": 4}
RE_SEC = re.compile(r"\\(part|chapter|section|subsection|subsubsection)\*?\s*(?:\[[^\]]*\])?\s*\{")
RE_FLOT_INI = re.compile(r"\\begin\{(figure|table)\*?\}")
RE_SUBENTORNO = re.compile(r"\\begin\{(sub[A-Za-z]*|figure|table)\*?\}.*?\\end\{\1\*?\}", re.S)   # subfigure, subtable y flotantes anidados
RE_CAPTION = re.compile(r"\\caption\*?\s*(?:\[[^\]]*\])?\s*\{")
RE_LABEL = cr.RE_LABEL
RE_LABEL_SEGUIDO = re.compile(r"\s*\\label\s*\{([^}]*)\}")
SIN_TITULO = "(sin título)"


def _hasta_cierre(t, desde):
    """Contenido de la llave abierta justo antes de `desde` (equilibrado). Si no cierra, hasta el fin de la línea."""
    nivel = 1
    i, n = desde, len(t)
    while i < n:
        c = t[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            nivel += 1
        elif c == "}":
            nivel -= 1
            if nivel == 0:
                return t[desde:i], True
        i += 1
    fin = t.find("\n", desde)
    return t[desde:(n if fin < 0 else fin)], False


def _limpiar(s):
    """Como limpiarTitulo de app.js: sin \\label, sin órdenes ni llaves y con los espacios normalizados."""
    s = re.sub(r"\\label\s*\{[^}]*\}", "", s)
    s = re.sub(r"\\[A-Za-z@]+\*?", "", s)
    return re.sub(r"\s+", " ", s.replace("{", "").replace("}", "")).strip()


def leer(path):
    """Texto sin comentarios y con el mismo número de líneas que el original (como check_refs.read_clean)."""
    # \r suelto también es salto de línea para CodeMirror: así las líneas coinciden con las del editor
    texto = path.read_text(encoding="utf-8-sig", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(cr.strip_comment(l) for l in texto.split("\n"))


def _fin_flotante(t, ini):
    """Posición del \\end del mismo entorno (figure con figure, table con table, con o sin *), contando los anidados."""
    rx = re.compile(r"\\(begin|end)\{" + ini.group(1) + r"\*?\}")
    prof = 1
    for m in rx.finditer(t, ini.end()):
        prof += 1 if m.group(1) == "begin" else -1
        if prof == 0:
            return m.start()
    return None


def analizar(t):
    """Texto ya sin comentarios -> lista, en orden, de {tipo, linea, texto, label, nivel} y
    {tipo: "incluye", linea, texto: nombre}. El nivel de las figuras y tablas queda en None: depende de lo anterior."""
    inicios = [0] + [m.end() for m in re.finditer("\n", t)]
    linea = lambda pos: bisect.bisect_right(inicios, pos)  # noqa: E731
    eventos = []   # (posicion, elemento)
    for m in RE_SEC.finditer(t):
        crudo, cerrado = _hasta_cierre(t, m.end())
        if "#" in crudo:   # \section{#1} dentro de una macro: no es un título real
            continue
        lab = RE_LABEL.search(crudo)
        if not lab and cerrado:
            lab = RE_LABEL_SEGUIDO.match(t, m.end() + len(crudo) + 1)
        eventos.append((m.start(), {"tipo": m.group(1), "linea": linea(m.start()), "nivel": NIVEL[m.group(1)],
                                    "texto": _limpiar(crudo) or SIN_TITULO, "label": lab.group(1).strip() if lab else ""}))
    for m in RE_FLOT_INI.finditer(t):
        fin = _fin_flotante(t, m)
        if fin is not None:
            cuerpo = t[m.end():fin]
        else:   # sin \end: solo lo que quede de su línea
            salto = t.find("\n", m.end())
            cuerpo = t[m.end():len(t) if salto < 0 else salto]
        cuerpo = RE_SUBENTORNO.sub(" ", cuerpo)   # el pie y la etiqueta son los del flotante, no los de sus subfiguras
        cap = RE_CAPTION.search(cuerpo)
        texto = _limpiar(_hasta_cierre(cuerpo, cap.end())[0]) if cap else ""
        lab = RE_LABEL.search(cuerpo)
        label = lab.group(1).strip() if lab else ""
        eventos.append((m.start(), {"tipo": m.group(1), "linea": linea(m.start()), "nivel": None,
                                    "texto": texto or label or SIN_TITULO, "label": label}))
    for m in cr.RE_INCLUDE.finditer(t):
        nombre = m.group(1).strip()
        if "#" in nombre:   # dentro de una macro: el nombre llega como argumento
            continue
        eventos.append((m.start(), {"tipo": "incluye", "linea": linea(m.start()), "texto": nombre}))
    eventos.sort(key=lambda e: e[0])
    return [e for _, e in eventos]


# Lo analizado de cada fichero, mientras no cambie. Se recalcula la expansión entera en cada petición, pero no
# se vuelve a leer ni a analizar nada que siga igual. Clave: ruta; validez: (mtime_ns, tamaño).
_cache = OrderedDict()   # el más antiguo (el menos usado) primero
_cache_lock = threading.Lock()


def analizado(path):
    st = path.stat()
    sello = (st.st_mtime_ns, st.st_size)
    clave = os.path.normcase(str(path))
    with _cache_lock:
        c = _cache.get(clave)
        if c and c[0] == sello:
            _cache.move_to_end(clave)
            return c[1]
    datos = analizar(leer(path))
    with _cache_lock:
        _cache[clave] = (sello, datos)
        _cache.move_to_end(clave)
        while len(_cache) > MAX_CACHE:
            _cache.popitem(last=False)
    return datos


def resolver(raiz, nombre):
    """Como check_refs.collect_files: raiz/nombre.tex y, si no existe, raiz/nombre. None si no existe o cae fuera."""
    n = nombre.replace("\\", "/")
    # nada que salga de la raíz se comprueba siquiera: ni rutas absolutas, ni unidades, ni UNC, ni ..
    if (not n or n.startswith("/") or re.match(r"^[A-Za-z]:", n) or ":" in n
            or any(c == ".." for c in n.split("/"))):
        return None
    p = raiz / (nombre + ".tex")
    if not p.is_file():
        p = raiz / nombre
    try:
        p = p.resolve()
        p.relative_to(raiz)
    except (OSError, ValueError):
        return None
    return p if p.is_file() else None


class _Estado:
    def __init__(self, raiz):
        self.raiz = raiz
        self.items = []
        self.ultimo = -1   # nivel del último título visto
        self.truncado = False
        self.pasos = 0
        self.pila = set()   # rutas (normcase) que se están expandiendo ahora

    def rel(self, path):
        try:
            return path.relative_to(self.raiz).as_posix()
        except ValueError:
            return path.name

    def anadir(self, item):
        if len(self.items) >= MAX_ELEMENTOS:
            self.truncado = True
            return False
        self.items.append(item)
        return True


def _expandir(est, path, profundidad):
    rel = est.rel(path)
    clave = os.path.normcase(str(path))
    est.pila.add(clave)
    try:
        _recorrer(est, path, rel, profundidad)
    finally:
        est.pila.discard(clave)


def _recorrer(est, path, rel, profundidad):
    for e in analizado(path):
        if est.truncado:
            return
        if e["tipo"] != "incluye":
            nivel = e["nivel"]
            if nivel is None:
                nivel = min(5, est.ultimo + 1)
            else:
                est.ultimo = nivel
            est.anadir({"fichero": rel, "linea": e["linea"], "nivel": nivel, "tipo": e["tipo"],
                        "texto": e["texto"], "label": e["label"]})
            continue
        est.pasos += 1
        if est.pasos > MAX_PASOS:
            est.truncado = True
            return
        destino = resolver(est.raiz, e["texto"])
        marca = None
        if destino is None:
            marca = "falta"
        elif os.path.normcase(str(destino)) in est.pila:
            marca = "ciclo"
        elif profundidad + 1 > MAX_PROFUNDIDAD:
            marca = "limite"
        if marca:
            est.anadir({"fichero": rel, "linea": e["linea"], "nivel": min(5, est.ultimo + 1), "tipo": marca,
                        "texto": e["texto"], "label": ""})
            continue
        try:
            _expandir(est, destino, profundidad + 1)
        except OSError:   # desapareció o no se pudo leer entre la comprobación y la lectura
            est.anadir({"fichero": rel, "linea": e["linea"], "nivel": min(5, est.ultimo + 1), "tipo": "falta",
                        "texto": e["texto"], "label": ""})


def proyecto(raiz, principal):
    """-> {principal, existe, items, truncado[, error]} del proyecto en `raiz`."""
    raiz = Path(raiz).resolve()
    res = {"principal": principal, "existe": False, "items": [], "truncado": False}
    try:
        main = (raiz / principal).resolve()
        main.relative_to(raiz)
        analizado(main)
    except (OSError, ValueError):
        res["error"] = f"El documento principal {principal} no existe."
        return res
    est = _Estado(raiz)
    try:
        _expandir(est, main, 0)
    except OSError as e:
        res["error"] = f"No se pudo leer {principal}: {e}"
        return res
    res.update(existe=True, items=est.items, truncado=est.truncado)
    return res
