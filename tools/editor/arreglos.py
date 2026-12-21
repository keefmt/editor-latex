"""Arreglos automaticos de errores y avisos frecuentes de LaTeX/BibTeX.

Cada regla mira lo que dejo la ultima compilacion (build/status.json) y propone cambios
EXACTOS de una o varias lineas. Nada se escribe hasta que el usuario lo confirma (aplicar);
cada arreglo aplicado se puede deshacer (deshacer) mientras el fichero siga como lo dejo.

Se trabaja sobre bytes: se conservan el BOM y el final de cada linea (CRLF, LF o mezclados);
solo cambia el contenido de las lineas tocadas. Aqui solo hay marcas LaTeX/BibTeX: nunca texto.
"""
import base64
import binascii
import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path

BOM = b"\xef\xbb\xbf"
ID_RE = re.compile(r"[0-9a-f]{12}")
MAX_PROFUNDIDAD = 12   # \input anidados


class ErrorArreglo(Exception):
    """codigo: 400 peticion no valida, 404 no existe, 409 el fichero ya no esta como se esperaba."""

    def __init__(self, codigo, mensaje):
        super().__init__(mensaje)
        self.codigo, self.mensaje = codigo, mensaje


# ------------------------------------------------------------ ficheros
def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _ruta(raiz, rel):
    """Ruta relativa -> Path absoluta DENTRO de raiz; si no, ErrorArreglo."""
    if not isinstance(rel, str) or not rel.strip():
        raise ErrorArreglo(400, "Ruta vacía.")
    s = rel.strip().replace("\\", "/")
    if s.startswith("/") or re.match(r"^[A-Za-z]:", s):
        raise ErrorArreglo(400, f"Ruta absoluta no permitida: {rel}")
    partes = [x for x in s.split("/") if x not in ("", ".")]
    if not partes or any(c == ".." or ":" in c or c.rstrip(" .").lower() == ".git" for c in partes):
        raise ErrorArreglo(400, f"Ruta no permitida: {rel}")
    base = Path(raiz).resolve()
    full = (base / Path(*partes)).resolve()
    try:
        full.relative_to(base)
    except ValueError:
        raise ErrorArreglo(400, f"Ruta fuera del proyecto: {rel}")
    return full


def _escribir(path, datos):
    """Escritura atomica: temporal en la misma carpeta + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp_arr_")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(datos)
        for i in range(5):
            try:
                os.replace(tmp, path)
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


_RE_LINEA = re.compile(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+")


class _Doc:
    """Fichero de texto UTF-8 partido en lineas (contenido, final) sin perder ni un byte."""

    def __init__(self, raw):
        self.raw = raw
        self.bom = raw.startswith(BOM)
        texto = (raw[3:] if self.bom else raw).decode("utf-8")   # UnicodeDecodeError: no es UTF-8
        self.lineas = []
        for tr in _RE_LINEA.findall(texto):
            m = re.search(r"(\r\n|\r|\n)$", tr)
            fin = m.group(1) if m else ""
            self.lineas.append([tr[:len(tr) - len(fin)], fin])
        crlf = sum(1 for _, f in self.lineas if f == "\r\n")
        lf = sum(1 for _, f in self.lineas if f == "\n")
        self.fin = "\r\n" if crlf and crlf >= lf else "\n"

    @property
    def contenidos(self):
        return [c for c, _ in self.lineas]

    def bytes(self):
        t = "".join(c + f for c, f in self.lineas).encode("utf-8")
        return (BOM if self.bom else b"") + t


def _cargar(raiz, rel):
    """-> (Doc, sha) o None si no existe, no se puede leer o no es UTF-8."""
    try:
        raw = _ruta(raiz, rel).read_bytes()
        return _Doc(raw), _sha(raw)
    except (OSError, UnicodeDecodeError, ErrorArreglo):
        return None


def _rel(raiz, full):
    return full.resolve().relative_to(Path(raiz).resolve()).as_posix()


# ------------------------------------------------------------ analisis de LaTeX
def _sin_comentario(ln):
    """La linea sin el texto tras un % sin escapar."""
    i = 0
    while i < len(ln):
        c = ln[i]
        if c == "\\":
            i += 2
            continue
        if c == "%":
            return ln[:i]
        i += 1
    return ln


_RE_PAQ = re.compile(r"\\(?:usepackage|RequirePackage)\s*(?:\[([^\]]*)\])?\s*\{([^}]*)\}")
_RE_PAQ_SOLO = re.compile(r"\s*\\(?:usepackage|RequirePackage)\s*(?:\[([^\]]*)\])?\s*\{([^},]*)\}\s*")


def _preambulo(doc):
    """Indices (0-based) de las lineas antes de \\begin{document}."""
    for i, ln in enumerate(doc.contenidos):
        if "\\begin{document}" in _sin_comentario(ln):
            return list(range(i))
    return list(range(len(doc.lineas)))


def _cargas(doc, idx):
    """Cargas de paquetes en el preambulo -> [(paquete, opciones|None, indice_linea, linea_con_un_solo_paquete)]."""
    r = []
    for i in idx:
        ln = _sin_comentario(doc.lineas[i][0])
        solo = _RE_PAQ_SOLO.fullmatch(ln)
        for m in _RE_PAQ.finditer(ln):
            nombres = [n.strip() for n in m.group(2).split(",") if n.strip()]
            op = re.sub(r"\s+", "", m.group(1)) if m.group(1) is not None else None
            for n in nombres:
                r.append((n, op or None, i, bool(solo) and len(nombres) == 1))
    return r


def _texto_status(x):
    if isinstance(x, str):
        return x
    if isinstance(x, dict):
        v = x.get("mensaje")
        return v if isinstance(v, str) else None
    return None


# ------------------------------------------------------------ propuestas
def _canon(cambios):
    return [{"fichero": c["fichero"], "linea": c["linea"], "antes": c["antes"], "despues": c["despues"]}
            for c in cambios]


def _prop(regla, seccion, mensaje, descripcion, cambios, shas):
    cambios = _canon(cambios)
    ident = hashlib.sha1(json.dumps([regla, cambios], sort_keys=True, ensure_ascii=False,
                                    separators=(",", ":")).encode("utf-8")).hexdigest()[:12]
    ficheros = sorted({c["fichero"] for c in cambios})
    return {"id": ident, "regla": regla, "objetivo": {"seccion": seccion, "mensaje": mensaje},
            "descripcion": descripcion, "cambios": cambios, "sha": {f: shas[f] for f in ficheros}}


def _comentar(doc, i):
    return "% " + doc.lineas[i][0]


# 1 y 2: paquetes
def _regla_option_clash(raiz, principal, status):
    cargado = _cargar(raiz, principal)
    if not cargado:
        return []
    doc, sha = cargado
    cargas = _cargas(doc, _preambulo(doc))
    res = []
    for e in status.get("errores") or []:
        msg = _texto_status(e)
        m = msg and re.search(r"Option clash for package (\S+?)\.?(?=\s|$)", msg)
        if not m:
            continue
        pq = m.group(1)
        mias = [c for c in cargas if c[0] == pq]
        if len(mias) < 2 or not mias[1][3]:
            continue
        i = mias[1][2]
        res.append(_prop(
            "option_clash", "errores", msg,
            f"Comentar la segunda carga de «{pq}» (línea {i + 1}), que choca con la primera.",
            [{"fichero": principal, "linea": i + 1, "antes": doc.lineas[i][0], "despues": _comentar(doc, i)}],
            {principal: sha}))
    return res


def _paquetes_con_clash(status):
    r = set()
    for e in status.get("errores") or []:
        msg = _texto_status(e)
        m = msg and re.search(r"Option clash for package (\S+?)\.?(?=\s|$)", msg)
        if m:
            r.add(m.group(1))
    return r


def _regla_paquete_repetido(raiz, principal, status):
    cargado = _cargar(raiz, principal)
    if not cargado:
        return []
    doc, sha = cargado
    cargas = _cargas(doc, _preambulo(doc))
    clash = _paquetes_con_clash(status)
    res = []
    for pq in dict.fromkeys(c[0] for c in cargas):
        if pq in clash:
            continue
        mias = [c for c in cargas if c[0] == pq]
        for c in mias[1:]:
            if c[1] != mias[0][1] or not c[3]:
                continue
            i, i0 = c[2], mias[0][2]
            desc = f"Paquete {pq} cargado dos veces (líneas {i0 + 1} y {i + 1})."
            res.append(_prop("paquete_repetido", "preambulo", desc,
                             f"Comentar la segunda carga de «{pq}» (línea {i + 1}), idéntica a la de la línea {i0 + 1}.",
                             [{"fichero": principal, "linea": i + 1, "antes": doc.lineas[i][0],
                               "despues": _comentar(doc, i)}], {principal: sha}))
    return res


# 3: caracteres Unicode
_UNICODE = {
    "≥": r"\ensuremath{\geq}", "≤": r"\ensuremath{\leq}", "±": r"\ensuremath{\pm}",
    "×": r"\ensuremath{\times}", "≠": r"\ensuremath{\neq}", "≈": r"\ensuremath{\approx}",
    "µ": r"\ensuremath{\mu}", "μ": r"\ensuremath{\mu}", "°": r"\ensuremath{^\circ}",
    "–": "--", "—": "---", "…": r"\ldots{}",
}


def _regla_unicode(raiz, principal, status):
    res = []
    for e in status.get("errores") or []:
        if not isinstance(e, dict):
            continue
        msg, fichero, linea = e.get("mensaje"), e.get("fichero"), e.get("linea")
        if not (isinstance(msg, str) and isinstance(fichero, str) and fichero and isinstance(linea, int) and linea >= 1):
            continue
        m = re.search(r"Unicode character (.) \(U\+([0-9A-Fa-f]+)\)", msg, re.S)
        if not m or m.group(1) not in _UNICODE:
            continue
        ch = m.group(1)
        rel = fichero.replace("\\", "/")
        rel = rel[2:] if rel.startswith("./") else rel
        cargado = _cargar(raiz, rel)
        if not cargado:
            continue
        doc, sha = cargado
        if linea > len(doc.lineas) or ch not in doc.lineas[linea - 1][0]:
            continue
        antes = doc.lineas[linea - 1][0]
        res.append(_prop(
            "unicode", "errores", msg,
            f"Sustituir «{ch}» por {_UNICODE[ch]} en la línea {linea} de {rel}.",
            [{"fichero": rel, "linea": linea, "antes": antes, "despues": antes.replace(ch, _UNICODE[ch])}],
            {rel: sha}))
    return res


# 4: etiquetas duplicadas
_RE_TOK = re.compile(r"\\(input|include|label)\s*\{([^}]*)\}")
_RE_REF = re.compile(r"\\(?:[cC]ref|[vV]ref|labelcref|eqref|autoref|pageref|nameref|ref)\*?\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")
_RE_HYPERREF = re.compile(r"\\hyperref\s*\[([^\]]*)\]")


def _recorrer(raiz, principal):
    """Ficheros .tex desde principal siguiendo \\input/\\include, en orden. -> [(rel, Doc, sha)]"""
    vistos, orden = set(), []

    def visita(rel, prof):
        if rel in vistos or prof > MAX_PROFUNDIDAD:
            return
        vistos.add(rel)
        c = _cargar(raiz, rel)
        if not c:
            return
        orden.append((rel, c[0], c[1]))
        for ln in c[0].contenidos:
            for m in _RE_TOK.finditer(_sin_comentario(ln)):
                if m.group(1) == "label":
                    continue
                for nombre in m.group(2).split(","):
                    nombre = nombre.strip()
                    if not nombre:
                        continue
                    hijo = nombre if nombre.lower().endswith(".tex") else nombre + ".tex"
                    try:
                        visita(_rel(raiz, _ruta(raiz, hijo)), prof + 1)
                    except ErrorArreglo:
                        pass

    try:
        visita(_rel(raiz, _ruta(raiz, principal)), 0)
    except ErrorArreglo:
        pass
    return orden


def _regla_etiqueta_duplicada(raiz, principal, status):
    claves = []
    for a in status.get("avisos") or []:
        msg = _texto_status(a)
        m = msg and re.search(r"Label [`'](.+?)' multiply defined", msg)
        if m:
            claves.append((m.group(1), msg))
    if not claves:
        return []
    ficheros = _recorrer(raiz, principal)
    etiquetas, refs = [], set()   # etiquetas: (clave, fichero, indice, inicio, fin)
    for rel, doc, _ in ficheros:
        for i, ln in enumerate(doc.contenidos):
            s = _sin_comentario(ln)
            for m in _RE_TOK.finditer(s):
                if m.group(1) == "label":
                    etiquetas.append((m.group(2).strip(), rel, i, m.start(2), m.end(2)))
            for m in _RE_REF.finditer(s):
                refs.update(k.strip() for k in m.group(1).split(","))
            for m in _RE_HYPERREF.finditer(s):
                refs.add(m.group(1).strip())
    existentes = {e[0] for e in etiquetas}
    shas = {rel: sha for rel, _, sha in ficheros}
    docs = {rel: doc for rel, doc, _ in ficheros}
    res = []
    for clave, msg in claves:
        if clave in refs:
            continue
        mias = [e for e in etiquetas if e[0] == clave]
        if len(mias) < 2:
            continue
        nuevo = None
        for suf in [chr(c) for c in range(ord("b"), ord("z") + 1)] + [str(n) for n in range(2, 100)]:
            cand = f"{clave}_{suf}"
            if cand not in existentes and cand not in refs:
                nuevo = cand
                break
        if not nuevo:
            continue
        _, rel, i, ini, fin = mias[1]
        antes = docs[rel].lineas[i][0]
        res.append(_prop(
            "etiqueta_duplicada", "avisos", msg,
            f"Renombrar la segunda etiqueta «{clave}» ({rel}:{i + 1}) a «{nuevo}», que ninguna referencia usa.",
            [{"fichero": rel, "linea": i + 1, "antes": antes, "despues": antes[:ini] + nuevo + antes[fin:]}],
            {rel: shas[rel]}))
    return res


# 5: tipos de entrada BibTeX que el estilo no conoce
_RE_CAMPO_INI = re.compile(r"^(\s*)([A-Za-z_][\w-]*)(\s*=)")
_RE_CAMPO_COMA = re.compile(r",(\s*)([A-Za-z_][\w-]*)(\s*=)")
_RE_ENTRADA = re.compile(r"^\s*@(\w+)\s*[{(]")
_RE_CONGRESO = re.compile(r"proceedings|conference|congress|symposium|workshop", re.I)
_RENOMBRAR_CAMPOS = {"city": "address", "issue": "number"}


def _bib_de(raiz, principal):
    """Ficheros .bib: los de \\bibliography{...} del principal o, si no hay, todos los del proyecto salvo build/."""
    c = _cargar(raiz, principal)
    lista = []
    if c:
        for ln in c[0].contenidos:
            for m in re.finditer(r"\\bibliography\s*\{([^}]*)\}", _sin_comentario(ln)):
                for n in m.group(1).split(","):
                    n = n.strip()
                    if n:
                        lista.append(n if n.lower().endswith(".bib") else n + ".bib")
    r = []
    for n in lista:
        try:
            full = _ruta(raiz, n)
        except ErrorArreglo:
            continue
        if full.is_file():
            r.append(_rel(raiz, full))
    if r:
        return list(dict.fromkeys(r))
    base = Path(raiz).resolve()
    for p in sorted(base.rglob("*.bib")):
        rel = p.relative_to(base)
        if rel.parts and rel.parts[0] == "build":
            continue
        r.append(rel.as_posix())
    return r


def _campos(ln, cabecera):
    """[(nombre_en_minusculas, inicio, fin)] de los campos que empiezan en esta linea."""
    m = _RE_CAMPO_INI.match(ln)
    r = [(m.group(2).lower(), m.start(2), m.end(2))] if m else []
    if cabecera:
        r += [(g.group(2).lower(), g.start(2), g.end(2)) for g in _RE_CAMPO_COMA.finditer(ln)]
    return r


def _regla_bibtex_tipo(raiz, principal, status):
    res = []
    for a in status.get("avisos") or []:
        msg = _texto_status(a)
        m = msg and re.search(r'entry type for "(.+?)" isn.t style-file defined', msg)
        if not m:
            continue
        clave = m.group(1)
        pat = re.compile(r"^\s*@(\w+)\s*[{(]\s*" + re.escape(clave) + r"\s*,", re.I)
        for rel in _bib_de(raiz, principal):
            c = _cargar(raiz, rel)
            if not c:
                continue
            doc, sha = c
            ls = doc.contenidos
            ini = next((i for i, ln in enumerate(ls) if pat.match(ln)), None)
            if ini is None:
                continue
            fin = next((j for j in range(ini + 1, len(ls)) if _RE_ENTRADA.match(ls[j])), len(ls))
            tipo = pat.match(ls[ini]).group(1).lower()
            campos = []   # (nombre, indice_linea, inicio, fin)
            for j in range(ini, fin):
                campos += [(n, j, a0, a1) for n, a0, a1 in _campos(ls[j], j == ini)]
            nombres = {n for n, *_ in campos}

            def valor(nombre):
                for k, (n, j, _, a1) in enumerate(campos):
                    if n == nombre:
                        hasta = campos[k + 1][1] if k + 1 < len(campos) else fin
                        return ls[j][a1:] + " ".join(ls[j + 1:hasta])
                return ""

            nuevo_tipo, renombres = None, dict(_RENOMBRAR_CAMPOS)
            if tipo == "report":
                if "journal" in nombres and _RE_CONGRESO.search(valor("journal")):
                    nuevo_tipo = "inproceedings"
                    renombres["journal"] = "booktitle"
                else:
                    nuevo_tipo = "techreport"
            elif tipo not in ("techreport", "inproceedings", "article") and "journal" in nombres:
                nuevo_tipo = "article"
            if not nuevo_tipo:
                break
            if any(o in nombres and d in nombres for o, d in renombres.items()):
                break   # el campo de destino ya existe: no se pisa nada
            ediciones = {}   # linea -> [(inicio, fin, nuevo)]
            mt = _RE_ENTRADA.match(ls[ini])
            ediciones.setdefault(ini, []).append((mt.start(1), mt.end(1), nuevo_tipo))
            for n, j, a0, a1 in campos:
                if n in renombres:
                    ediciones.setdefault(j, []).append((a0, a1, renombres[n]))
            cambios = []
            for j in sorted(ediciones):
                nuevo = ls[j]
                for a0, a1, t in sorted(ediciones[j], reverse=True):
                    nuevo = nuevo[:a0] + t + nuevo[a1:]
                cambios.append({"fichero": rel, "linea": j + 1, "antes": ls[j], "despues": nuevo})
            extra = ", ".join(f"{o}→{d}" for o, d in renombres.items() if o in nombres)
            res.append(_prop(
                "bibtex_tipo", "avisos", msg,
                f"Cambiar el tipo de la entrada «{clave}» de {tipo} a {nuevo_tipo}" + (f" y renombrar campos ({extra})." if extra else "."),
                cambios, {rel: sha}))
            break
    return res


# 6: LuaLaTeX con babel
_PAQ_LUA = {"fontspec", "unicode-math", "luacode", "luatexja", "polyglossia"}


def _regla_pdflatex(raiz, principal, status):
    if not any((m := _texto_status(e)) and ("luababel.def" in m or "locale_props" in m)
               for e in status.get("errores") or []):
        return []
    try:
        raw = _ruta(raiz, principal).read_bytes()
        inicio = raw.decode("utf-8-sig", errors="replace")[:2000]
    except (OSError, ErrorArreglo):
        return []
    if re.search(r"^%\s*!TEX\s+(?:TS-)?program\s*=\s*(pdflatex|xelatex|lualatex)\s*$", inicio, re.M | re.I):
        return []   # ya elige motor (o es el de por defecto de forma explicita): no se toca
    c = _cargar(raiz, principal)
    if not c:
        return []
    doc, sha = c
    idx = _preambulo(doc)
    if any(p in _PAQ_LUA for pq in _cargas(doc, idx) for p in [pq[0]]):
        return []
    if any(re.search(r"\\(?:directlua|luaexec)\b", _sin_comentario(doc.lineas[i][0])) for i in idx):
        return []
    msg = next(m for e in status.get("errores") or [] if (m := _texto_status(e)) and ("luababel.def" in m or "locale_props" in m))
    return [_prop("pdflatex", "errores", msg,
                  f"Añadir «% !TEX program = pdflatex» al principio de {principal} para compilar con pdfLaTeX.",
                  [{"fichero": principal, "linea": 1, "antes": None, "despues": "% !TEX program = pdflatex"}],
                  {principal: sha})]


# 7: flotantes con [h] o [!h], que LaTeX cambia por su cuenta a [ht] / [!ht]
_RE_AVISO_H = re.compile(r"`!?h' float specifier changed to `!?ht'")
_RE_FLOTANTE_H = re.compile(r"(\\begin\s*\{(?:figure|table)\*?\}[ \t]*\[)(!?h)(\])")


def _regla_especificador_h(raiz, principal, status):
    msg = next((m for a in status.get("avisos") or [] if (m := _texto_status(a)) and _RE_AVISO_H.search(m)), None)
    if not msg:
        return []
    cambios, shas, vistos, tipos = [], {}, set(), set()
    for rel, doc, sha in _recorrer(raiz, principal):
        for i, ln in enumerate(doc.contenidos):
            s = _sin_comentario(ln)
            if not _RE_FLOTANTE_H.search(s):
                continue
            nuevo = _RE_FLOTANTE_H.sub(lambda m: m.group(1) + "!htbp" + m.group(3), s) + ln[len(s):]
            tipos.update(m.group(2) for m in _RE_FLOTANTE_H.finditer(s))
            cambios.append({"fichero": rel, "linea": i + 1, "antes": ln, "despues": nuevo})
            shas[rel] = sha
            vistos.add(rel)
    if not cambios:
        return []
    n = len(cambios)
    que = " y ".join(f"[{t}]" for t in sorted(tipos))   # «[!h]» antes que «[h]»
    desc = (f"Cambiar {que} por [!htbp] en {n} " + ("figura o tabla" if n == 1 else "figuras y tablas")
            + f" ({', '.join(sorted(vistos))}): LaTeX ya lo hace por su cuenta; puede desplazar alguna figura.")
    return [_prop("especificador_h", "avisos", msg, desc, cambios, shas)]


REGLAS = (_regla_option_clash, _regla_paquete_repetido, _regla_unicode, _regla_etiqueta_duplicada,
          _regla_bibtex_tipo, _regla_pdflatex, _regla_especificador_h)   # refs_indefinidas: sin regla, nunca hay propuesta


def proponer(raiz, principal, status):
    """Propuestas para el estado de la ultima compilacion. Nunca lanza: una regla que falla se salta."""
    if not isinstance(status, dict) or not isinstance(principal, str):
        return []
    r, vistos = [], set()
    for regla in REGLAS:
        try:
            for p in regla(raiz, principal, status):
                if p["id"] not in vistos:
                    vistos.add(p["id"])
                    r.append(p)
        except Exception:
            continue
    return r


# ------------------------------------------------------------ aplicar / deshacer
def _carpeta_registros(raiz):
    return Path(raiz).resolve() / "build" / "arreglos"


def _registro(raiz, ident):
    if not isinstance(ident, str) or not ID_RE.fullmatch(ident):
        raise ErrorArreglo(400, "Identificador de arreglo no válido.")
    return _carpeta_registros(raiz) / (ident + ".json")


def _validar_propuesta(p):
    if not isinstance(p, dict) or not isinstance(p.get("id"), str) or not ID_RE.fullmatch(p["id"]):
        raise ErrorArreglo(400, "Este arreglo no se puede aplicar: vuelve a compilar.")
    cs = p.get("cambios")
    if not isinstance(cs, list) or not cs:
        raise ErrorArreglo(400, "La propuesta no tiene cambios.")
    for c in cs:
        if not (isinstance(c, dict) and isinstance(c.get("fichero"), str) and isinstance(c.get("linea"), int)
                and not isinstance(c.get("linea"), bool) and c["linea"] >= 1
                and (c.get("antes") is None or isinstance(c["antes"], str))
                and isinstance(c.get("despues"), str)):
            raise ErrorArreglo(400, "Este arreglo no se puede aplicar (cambio mal formado): vuelve a compilar.")
        if re.search(r"[\r\n]", c["despues"]) or (c["antes"] and re.search(r"[\r\n]", c["antes"])):
            raise ErrorArreglo(400, "Este arreglo no se puede aplicar (un cambio abarca varias líneas): vuelve a compilar.")


def aplicar(raiz, propuesta):
    """Escribe los cambios si TODOS siguen siendo aplicables; si no, no toca nada (ErrorArreglo 409)."""
    _validar_propuesta(propuesta)
    por_fichero = {}
    for c in propuesta["cambios"]:
        por_fichero.setdefault(c["fichero"], []).append(c)
    shas = propuesta.get("sha") if isinstance(propuesta.get("sha"), dict) else {}
    nuevos, originales = {}, {}
    for rel, cs in por_fichero.items():
        full = _ruta(raiz, rel)
        try:
            raw = full.read_bytes()
        except OSError:
            raise ErrorArreglo(409, f"No se puede leer {rel}: no se ha cambiado nada.")
        try:
            doc = _Doc(raw)
        except UnicodeDecodeError:
            raise ErrorArreglo(409, f"{rel} no está en UTF-8: no se ha cambiado nada.")
        for c in cs:
            n = len(doc.lineas)
            if c["antes"] is None:
                if c["linea"] > n + 1 or shas.get(rel) != _sha(raw):
                    raise ErrorArreglo(409, f"{rel} ha cambiado desde que se propuso el arreglo (línea {c['linea']}): "
                                            "no se ha cambiado nada. Vuelve a compilar.")
            elif c["linea"] > n or doc.lineas[c["linea"] - 1][0] != c["antes"]:
                raise ErrorArreglo(409, f"La línea {c['linea']} de {rel} ya no es la esperada: no se ha cambiado nada. "
                                        "Vuelve a compilar.")
        for c in sorted(cs, key=lambda x: -x["linea"]):   # de abajo arriba: los números de línea siguen valiendo
            i = c["linea"] - 1
            if c["antes"] is None:
                if i == len(doc.lineas) and doc.lineas and not doc.lineas[-1][1]:
                    doc.lineas[-1][1] = doc.fin
                doc.lineas.insert(i, [c["despues"], doc.fin])
            else:
                doc.lineas[i][0] = c["despues"]
        originales[rel] = raw
        nuevos[rel] = doc.bytes()
    reg = {"id": propuesta["id"], "descripcion": str(propuesta.get("descripcion") or ""), "orden": time.time_ns(),
           "deshecho": False,
           "ficheros": [{"fichero": rel, "original": base64.b64encode(originales[rel]).decode("ascii"),
                         "sha_despues": _sha(nuevos[rel])} for rel in nuevos]}
    # el registro de deshacer va primero: si falla, no se ha tocado ningun fichero
    _escribir(_registro(raiz, propuesta["id"]), json.dumps(reg, ensure_ascii=False).encode("utf-8"))
    hechos = []
    try:
        for rel, datos in nuevos.items():
            _escribir(_ruta(raiz, rel), datos)
            hechos.append(rel)
    except OSError as e:
        for rel in hechos:   # a medias: se devuelve lo ya escrito
            try:
                _escribir(_ruta(raiz, rel), originales[rel])
            except OSError:
                pass
        raise ErrorArreglo(409, f"No se pudo escribir {rel} (¿lo tiene abierto otro programa?). No se ha cambiado nada.")
    return {"ok": True, "mensaje": propuesta.get("descripcion") or "Arreglo aplicado.", "ficheros": list(nuevos)}


def _leer_registro(raiz, ident):
    f = _registro(raiz, ident)
    try:
        reg = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ErrorArreglo(404, "No hay nada que deshacer para ese arreglo.")
    if not isinstance(reg, dict) or not isinstance(reg.get("ficheros"), list):
        raise ErrorArreglo(404, "El registro de ese arreglo está estropeado.")
    return f, reg


def deshacer(raiz, ident):
    """Devuelve los ficheros a como estaban, solo si siguen exactamente como los dejo el arreglo."""
    f, reg = _leer_registro(raiz, ident)
    if reg.get("deshecho"):
        raise ErrorArreglo(409, "Ese arreglo ya está deshecho.")
    pendientes = []
    for it in reg["ficheros"]:
        try:
            rel, original, sha_d = it["fichero"], base64.b64decode(it["original"], validate=True), it["sha_despues"]
            full = _ruta(raiz, rel)
        except (KeyError, TypeError, binascii.Error):
            raise ErrorArreglo(404, "El registro de ese arreglo está estropeado.")
        try:
            actual = full.read_bytes()
        except OSError:
            raise ErrorArreglo(409, f"No se puede leer {rel}: no se ha deshecho nada.")
        if _sha(actual) != sha_d:
            raise ErrorArreglo(409, f"{rel} se ha modificado después de aplicar el arreglo: no se deshace para no perder tus cambios.")
        pendientes.append((rel, full, original))
    for rel, full, original in pendientes:
        _escribir(full, original)
    reg["deshecho"] = True
    _escribir(f, json.dumps(reg, ensure_ascii=False).encode("utf-8"))
    return {"ok": True, "mensaje": f"Arreglo deshecho: {reg.get('descripcion') or ident}",
            "ficheros": [r for r, _, _ in pendientes]}


def historial(raiz):
    """Arreglos aplicados y no deshechos, el mas reciente primero. -> [{id, descripcion}]"""
    r = []
    try:
        archivos = list(_carpeta_registros(raiz).glob("*.json"))
    except OSError:
        return []
    for f in archivos:
        try:
            reg = json.loads(f.read_text(encoding="utf-8"))
            if isinstance(reg, dict) and not reg.get("deshecho") and ID_RE.fullmatch(str(reg.get("id"))):
                r.append((int(reg.get("orden") or 0), {"id": reg["id"], "descripcion": str(reg.get("descripcion") or "")}))
        except (OSError, ValueError, TypeError):
            continue
    return [x for _, x in sorted(r, key=lambda t: -t[0])]
