#!/usr/bin/env python3
"""Exporta la tesis a Word: prepara una copia del LaTeX y la convierte con pandoc.

Uso: py tools\\exportar_word.py [--json]
Escribe build/tesis.docx. No modifica ningun fichero de la tesis. Exit 0 si ok, 1 si error.

pandoc no conoce la numeracion de LaTeX, las siglas ni cleveref: aqui se sustituyen antes,
con los numeros de la ultima compilacion (build/*.aux). Lo que no se puede pasar sale en "avisos".
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

from trabajo_win import Trabajo

# El editor indica el proyecto abierto; desde la consola es la tesis
ROOT = Path(os.environ.get("EDITOR_PROYECTO") or Path(__file__).resolve().parent.parent).resolve()
PRINCIPAL = os.environ.get("EDITOR_PRINCIPAL") or "main.tex"
DPI = 200
TIMEOUT = 300
EXT_IMG = (".pdf", ".png", ".jpg", ".jpeg", ".eps")
MATE = {"equation", "align", "gather", "multline", "eqnarray", "alignat", "flalign"}
NIVELES = ("chapter", "section", "subsection")      # scrbook no numera por debajo
# cleveref en ingles con la opcion capitalise: (\cref uno, \cref varios, \Cref uno, \Cref varios)
NOMBRES = {
    "figure": ("Fig.", "Figs.", "Figure", "Figures"), "table": ("Table", "Tables") * 2,
    "equation": ("Eq.", "Eqs.", "Equation", "Equations"), "chapter": ("Chapter", "Chapters") * 2,
    "section": ("Section", "Sections") * 2, "appendix": ("Appendix", "Appendices") * 2,
    "enumi": ("Item", "Items") * 2, "footnote": ("Footnote", "Footnotes") * 2}
NOMBRES.update(subsection=NOMBRES["section"], subsubsection=NOMBRES["section"], subfigure=NOMBRES["figure"],
               subtable=NOMBRES["table"], subappendix=NOMBRES["appendix"])
AUTOREF = {"figure": "Figure", "table": "Table", "equation": "Equation", "chapter": "chapter",
           "section": "section", "subsection": "subsection", "appendix": "Appendix"}

# Indices de Word, bibliografia en su sitio y cada capitulo en pagina nueva
FILTRO = r'''
local function campo(instr)
  return pandoc.RawBlock('openxml', '<w:p><w:r><w:fldChar w:fldCharType="begin" w:dirty="true"/></w:r>'
    .. '<w:r><w:instrText xml:space="preserve"> ' .. instr .. ' </w:instrText></w:r>'
    .. '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>(F9)</w:t></w:r>'
    .. '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>')
end
local marcas = {
  XXINDICETOCXX = function() return campo('TOC \\o "1-3" \\h \\z \\u') end,
  XXINDICELOFXX = function() return campo('TOC \\h \\z \\c "Figure"') end,
  XXINDICELOTXX = function() return campo('TOC \\h \\z \\c "Table"') end,
  XXBIBLIOXX = function() return pandoc.Div({}, pandoc.Attr('refs')) end,
}
function Para(p)
  local f = marcas[pandoc.utils.stringify(p)]
  if f then return f() end
end
-- El numero de cada pie es un campo SEQ (Word no cuenta los ocultos): con el hace las listas
local function marcar(x, tipo)
  local b = x.caption.long[1]
  local c = b and b.content
  if c and #c >= 3 and c[1].text == tipo and c[3].t == 'Str' then
    local cap, n, resto = c[3].text:match('^(.*%.)(%d+)(:.*)$')
    if n then
      c[3] = pandoc.Str(cap)
      c:insert(4, pandoc.RawInline('openxml', '<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
        .. '<w:r><w:instrText xml:space="preserve"> SEQ ' .. tipo .. ' \\* ARABIC \\r ' .. n .. ' </w:instrText></w:r>'
        .. '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>' .. n .. '</w:t></w:r>'
        .. '<w:r><w:fldChar w:fldCharType="end"/></w:r>'))
      c:insert(5, pandoc.Str(resto))
      b.content = c
      x.caption.long[1] = b
    end
  end
  return x
end
function Figure(f) return marcar(f, 'Figure') end
function Table(t) return marcar(t, 'Table') end
function Header(h)
  if h.level == 1 then
    return { pandoc.RawBlock('openxml', '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'), h }
  end
end
'''


class Fallo(Exception):
    pass


def cerrar(t, i, a="{", b="}"):
    """Posicion siguiente al cierre del grupo que se abre en t[i]."""
    n, j = 0, i
    while j < len(t):
        c = t[j]
        if c == "\\":
            j += 2
            continue
        if c == a:
            n += 1
        elif c == b:
            n -= 1
            if n == 0:
                return j + 1
        elif a == "[" and c == "{":      # un ] dentro de llaves no cierra la opcion
            j = cerrar(t, j)
            continue
        j += 1
    raise Fallo("hay una llave o un corchete sin cerrar cerca de: " + " ".join(t[i:i + 80].split()))


def grupo(t, i):
    """Argumento {…} a partir de i -> (contenido, fin), o (None, i) si no hay."""
    j = i
    while j < len(t) and t[j].isspace():
        j += 1
    if t[j:j + 1] != "{":
        return None, i
    k = cerrar(t, j)
    return t[j + 1:k - 1], k


def opcion(t, i):
    if t[i:i + 1] != "[":
        return None, i
    k = cerrar(t, i, "[", "]")
    return t[i + 1:k - 1], k


def sin_comentarios(t):
    """Quita los comentarios como TeX: se llevan el salto de linea, salvo ante una linea en blanco."""
    # Dentro de una direccion el % es un caracter mas: \url{https://a.com/x%20y}
    return re.sub(r"(\\(?:url|nolinkurl|path|href)\s*\{[^{}\n]*\})|(?<!\\)((?:\\\\)*)%[^\n]*(?:\n[ \t]*(?=\S))?",
                  lambda m: m.group(1) or m.group(2), t)


def leer(rel):
    p = (ROOT / rel.strip()).resolve()
    if not p.suffix or not p.is_file():
        p = p.with_name(p.name + ".tex")
    if ROOT not in p.parents or not p.is_file():
        return None
    return sin_comentarios(p.read_text(encoding="utf-8-sig", errors="replace").replace("\r\n", "\n"))


def aplanar(t, nivel=0):
    """Sustituye \\input e \\include por el contenido de cada fichero."""
    def uno(m):
        sub = leer(m.group(2)) if nivel < 10 else None
        if sub is None:
            return ""
        sub = aplanar(sub, nivel + 1)
        return f"\n\n{sub}\n\n" if m.group(1) == "include" else sub
    return re.sub(r"\\(input|include)\s*\{([^}]+)\}", uno, t)


def leer_etiquetas():
    """{etiqueta: {n, pag, titulo, tipo}} de los .aux de la ultima compilacion."""
    b, et = ROOT / "build", {}
    vistos, cola = set(), ["main.aux"]
    while cola:
        rel = cola.pop()
        if rel in vistos or not (b / rel).is_file():
            continue
        vistos.add(rel)
        t = (b / rel).read_text(encoding="utf-8", errors="replace")
        cola += re.findall(r"\\@input\{([^}]+)\}", t)
        for m in re.finditer(r"^\\newlabel\{(.+?)(@cref)?\}(?=\{)", t, re.M):
            try:
                dentro, _ = grupo(t, m.end())
                n, k = grupo(dentro, 0)
                pag, k = grupo(dentro, k)
                tit, _ = grupo(dentro, k)
            except Fallo:
                continue
            e = et.setdefault(m.group(1), {})
            if m.group(2):
                e["tipo"] = n[1:].split("]")[0]
            else:
                e.update(n=n, pag=pag, titulo=tit)
    return et


def leer_siglas(t):
    res = {}
    for m in re.finditer(r"\\newacronym\b", t):
        ops, i = opcion(t, m.end())
        clave, i = grupo(t, i)
        corta, i = grupo(t, i)
        larga, i = grupo(t, i)
        if larga is None:
            continue
        s = {"corta": corta, "larga": larga, "cortas": corta + "s", "largas": larga + "s", "sigla": True}
        for nombre, donde in (("shortplural", "cortas"), ("longplural", "largas")):
            x = re.search(nombre + r"\s*=\s*(?:\{([^}]*)\}|([^,]*))", ops or "")
            if x:
                s[donde] = x.group(1) or x.group(2)
        res[clave] = s
    for m in re.finditer(r"\\newglossaryentry\b", t):
        clave, i = grupo(t, m.end())
        datos, _ = grupo(t, i)
        x = re.search(r"\bname\s*=\s*(?:\{([^}]*)\}|([^,]*))", datos or "")
        if x:
            n = (x.group(1) or x.group(2)).strip()
            res[clave] = {"corta": n, "larga": n, "cortas": n + "s", "largas": n + "s", "sigla": False}
    return res


def columnas(spec):
    """Las columnas S de siunitx, que pandoc no conoce, pasan a centradas."""
    res, i = "", 0
    while i < len(spec):
        if spec[i] == "{":
            j = cerrar(spec, i)
            res += spec[i:j]
            i = j
        elif spec[i] in "Ss":
            _, i = opcion(spec, i + 1)
            res += "c"
        else:
            res += spec[i]
            i += 1
    return res


RE_GLS = re.compile(r"(?:([Gg])ls(pl)?|GLS(?:pl)?|([Aa])cr(short|long|full)(pl)?|([Aa])c([slf])?(p)?)")
RE_CMD = re.compile(r"\\(?:([A-Za-z@]+)(\*)?|.)", re.S)


class Preparador:
    def __init__(self, cuerpo, siglas, etiquetas, carpeta, rutas):
        self.t, self.siglas, self.et = cuerpo, siglas, etiquetas
        self.carpeta, self.rutas = Path(carpeta), rutas
        self.num = [0, 0, 0]
        self.parte, self.apendice = "main", False
        self.cuenta = Counter()
        self.usadas, self.pila = set(), []
        self.avisos, self.n_img = Counter(), 0
        self.imagenes = {}

    def procesar(self):
        res, i = [], 0
        while True:
            m = RE_CMD.search(self.t, i)
            if not m:
                return "".join(res) + self.t[i:]
            res.append(self.t[i:m.start()])
            f = getattr(self, "c_" + (m.group(1) or ""), None) if m.group(1) else None
            if f:
                r = f(m.end(), bool(m.group(2)))
            elif m.group(1) and not m.group(2):
                r = self.gls(m.group(1), m.end()) if RE_GLS.fullmatch(m.group(1)) else None
            elif m.group(0) == "\\\\":
                r = self.numero_ecuacion() + m.group(0), m.end()
            else:
                r = None
            txt, i = r if r else (m.group(0), m.end())
            res.append(txt)

    def titulo_de(self, clave):
        e = self.et.get(clave)
        if not e or not e.get("n"):
            self.avisos[f"La referencia '{clave}' no tiene número: compila la tesis y vuelve a exportar."] += 1
        return e or {}

    # --- estructura
    def c_frontmatter(self, i, _):
        self.parte = "front"
        return "", i

    def c_mainmatter(self, i, _):
        self.parte = "main"
        return "", i

    def c_backmatter(self, i, _):
        self.parte = "back"
        return "", i

    def c_appendix(self, i, _):
        self.apendice, self.num = True, [0, 0, 0]
        return "", i

    def numero(self, hasta):
        cap = chr(64 + self.num[0]) if self.apendice and self.num[0] else str(self.num[0])
        return ".".join([cap] + [str(x) for x in self.num[1:hasta + 1]])

    def seccion(self, nivel, i, estrella):
        if estrella:
            return None
        _, j = opcion(self.t, i)
        if grupo(self.t, j)[0] is None:
            return None
        n = ""
        if self.parte == "main":
            self.num[nivel] += 1
            self.num[nivel + 1:] = [0] * (2 - nivel)
            if nivel == 0:
                self.cuenta.clear()
            n = self.numero(nivel) + " "
        return f"\\{NIVELES[nivel]}{{{n}", self.t.index("{", j) + 1

    def c_chapter(self, i, e):
        return self.seccion(0, i, e)

    def c_section(self, i, e):
        return self.seccion(1, i, e)

    def c_subsection(self, i, e):
        return self.seccion(2, i, e)

    def indice(self, titulo, marca, i):
        return f"\n\n\\chapter*{{{titulo}}}\n\nXX{marca}XX\n\n", i

    def c_tableofcontents(self, i, _):
        return self.indice("Contents", "INDICETOC", i)

    def c_listoffigures(self, i, _):
        return self.indice("List of Figures", "INDICELOF", i)

    def c_listoftables(self, i, _):
        return self.indice("List of Tables", "INDICELOT", i)

    def c_printbibliography(self, i, _):
        ops, i = opcion(self.t, i)
        m = re.search(r"title\s*=\s*\{?([^,}\]]+)", ops or "")
        return self.indice(m.group(1) if m else "Bibliography", "BIBLIO", i)

    def c_printglossary(self, i, _):
        ops, i = opcion(self.t, i)
        m = re.search(r"title\s*=\s*\{?([^,}\]]+)", ops or "")
        todas = "\\glsaddall" in self.t
        usadas = set(re.findall(r"\\(?:[Gg]ls|GLS|[Aa]c)\w*\*?(?:\[[^\]]*\])?\{([^}]+)\}", self.t))
        filas = sorted((s["corta"], s["larga"]) for k, s in self.siglas.items() if s["sigla"] and (todas or k in usadas))
        if not filas:
            return "", i
        items = "\n".join(f"\\item[{c}] {l}" for c, l in filas)
        return (f"\n\n\\chapter*{{{m.group(1) if m else 'Acronyms'}}}\n\n\\begin{{description}}\n{items}\n"
                "\\end{description}\n\n"), i

    c_printacronyms = c_printglossary

    def c_glsaddall(self, i, _):
        return "", i

    def c_includepdf(self, i, _):
        _, i = opcion(self.t, i)
        f, i = grupo(self.t, i)
        self.avisos[f"No se incluye la página PDF '{f}' (portada o ficha)."] += 1
        return "", i

    def c_IfFileExists(self, i, _):
        f, j = grupo(self.t, i)
        si, j = grupo(self.t, j)
        no, j = grupo(self.t, j)
        if no is None:
            return None
        self.t = self.t[:j] + (si if (ROOT / f).is_file() else no) + self.t[j:]
        return "", j

    # --- entornos
    def c_begin(self, i, _):
        ent, j = grupo(self.t, i)
        if ent is None:
            return None
        base = ent.rstrip("*")
        if base == "tikzpicture":
            k = self.t.find("\\end{tikzpicture}", j)
            if k < 0:
                return None
            self.avisos["Las figuras dibujadas con TikZ no se pueden pasar a Word."] += 1
            return "\\textbf{[Figura TikZ]}", k + len("\\end{tikzpicture}")
        n = None
        if base in MATE:
            self.pila.append({"e": base, "n": None, "sub": 0, "eq": ""})
            return f"\\begin{{{ent}}}", j
        if base in ("figure", "table", "wrapfigure", "sidewaysfigure", "sidewaystable", "longtable"):
            fin = self.t.find("\\end{%s}" % ent, j)
            dentro = re.sub(r"\\begin\{sub(figure|table)\}.*?\\end\{sub\1\}", "", self.t[j:fin], flags=re.S)
            m = re.search(r"\\label\{([^}]+)\}", dentro)
            n = (self.et.get(m.group(1)) or {}).get("n") if m else None
        self.pila.append({"e": base, "n": n, "sub": 0})
        if base in ("tabular", "tabularx", "tabulary", "longtable", "array"):
            k = j
            ancho = ""
            if base in ("tabularx", "tabulary") or ent == "tabular*":
                a, k = grupo(self.t, k)
                ancho = "{%s}" % a
            pos, k = opcion(self.t, k)
            spec, k = grupo(self.t, k)
            if spec is not None:
                return f"\\begin{{{ent}}}{ancho}" + (f"[{pos}]" if pos else "") + "{%s}" % columnas(spec), k
        return f"\\begin{{{ent}}}", j

    def c_end(self, i, _):
        ent, j = grupo(self.t, i)
        eq = self.numero_ecuacion()
        if self.pila and ent and self.pila[-1]["e"] == ent.rstrip("*"):
            self.pila.pop()
        return f"{eq}\\end{{{ent}}}", j

    def numero_ecuacion(self):
        """El numero pendiente de la ecuacion o de la fila: va al final, aunque \\label vaya antes."""
        if not (self.pila and self.pila[-1].get("eq")):
            return ""
        eq, self.pila[-1]["eq"] = self.pila[-1]["eq"], ""
        return eq

    def c_caption(self, i, estrella):
        if estrella:
            return None
        _, j = opcion(self.t, i)
        if grupo(self.t, j)[0] is None:
            return None
        ini = self.t.index("{", j) + 1
        if self.pila and self.pila[-1]["e"] in ("subfigure", "subtable"):
            padre = next((p for p in reversed(self.pila) if not p["e"].startswith("sub")), self.pila[-1])
            padre["sub"] += 1
            return "\\caption{(%s) " % chr(96 + padre["sub"]), ini
        ent = next((p for p in reversed(self.pila) if re.search("figure|table", p["e"])), None)
        if not ent:
            return None
        tipo = "table" if "table" in ent["e"] else "figure"
        self.cuenta[tipo] += 1
        n = ent["n"]
        if n and re.search(r"\d+$", n):
            self.cuenta[tipo] = int(re.search(r"\d+$", n).group())
        else:
            n = f"{self.numero(0)}.{self.cuenta[tipo]}"
        return "\\caption{%s %s: " % (tipo.capitalize(), n), ini

    def c_label(self, i, _):
        if not (self.pila and self.pila[-1]["e"] in MATE):
            return None
        clave, j = grupo(self.t, i)
        n = self.titulo_de(clave).get("n")
        self.pila[-1]["eq"] = f"\\qquad\\text{{({n})}}" if n else ""
        return "", j

    def c_includegraphics(self, i, _):
        ops, j = opcion(self.t, i)
        ruta, j = grupo(self.t, j)
        if ruta is None:
            return None
        ops = ops or ""
        if re.search(r"\b(trim|viewport|angle)\b", ops):
            self.avisos[f"La imagen '{ruta}' sale entera y sin girar: Word no aplica trim, viewport ni angle."] += 1
        pag = re.search(r"\bpage\s*=\s*(\d+)", ops)
        img = self.imagen(ruta.strip(), int(pag.group(1)) if pag else 1)
        if not img:
            return "\\textbf{[Imagen: \\texttt{%s}]}" % ruta.replace("_", "\\_"), j
        medidas = ",".join(x.strip() for x in ops.split(",") if re.match(r"\s*(width|height|scale)\s*=", x))
        return f"\\includegraphics[{medidas}]{{{img}}}", j

    def imagen(self, ruta, pag):
        """Copia la imagen a la carpeta de trabajo (los PDF, como PNG) y devuelve su nombre."""
        if (ruta, pag) in self.imagenes:
            return self.imagenes[ruta, pag]
        cand = [ROOT / c / (ruta + e) for c in ("", *self.rutas) for e in ("", *EXT_IMG)]
        f = next((p for p in cand if p.is_file()), None)
        nombre = None
        if not f:
            self.avisos[f"No se encuentra la imagen '{ruta}'."] += 1
        elif f.suffix.lower() == ".pdf":
            self.n_img += 1
            base = f"img{self.n_img}"
            rc, _, err = ejecutar(["pdftocairo", "-png", "-r", str(DPI), "-f", str(pag), "-l", str(pag),
                                   "-singlefile", str(f), str(self.carpeta / base)], self.carpeta)
            if (self.carpeta / (base + ".png")).is_file():
                nombre = base + ".png"
            else:
                self.avisos[f"No se pudo convertir la imagen '{ruta}': {err.strip()[-200:]}"] += 1
        elif f.suffix.lower() == ".eps":
            self.avisos[f"La imagen '{ruta}' es EPS y Word no la admite: pásala a PDF o PNG."] += 1
        else:
            self.n_img += 1
            nombre = f"img{self.n_img}{f.suffix.lower()}"
            shutil.copyfile(f, self.carpeta / nombre)
        self.imagenes[ruta, pag] = nombre
        return nombre

    # --- referencias
    def enlace(self, clave, txt):
        e = self.et.get(clave) or {}
        return txt if e.get("tipo", "equation") == "equation" else f"\\hyperref[{clave}]{{{txt}}}"

    def ref(self, i, f):
        clave, j = grupo(self.t, i)
        return None if clave is None else (self.enlace(clave, f(self.titulo_de(clave))), j)

    def c_ref(self, i, _):
        return self.ref(i, lambda e: e.get("n") or "??")

    def c_eqref(self, i, _):
        return self.ref(i, lambda e: "(%s)" % (e.get("n") or "??"))

    def c_pageref(self, i, _):
        self.avisos["Los números de página de \\pageref son los del PDF, no los de Word."] += 1
        return self.ref(i, lambda e: e.get("pag") or "??")

    def c_nameref(self, i, _):
        return self.ref(i, lambda e: e.get("titulo") or "??")

    def c_autoref(self, i, _):
        return self.ref(i, lambda e: (AUTOREF.get(e.get("tipo"), "") + "~" + (e.get("n") or "??")).lstrip("~"))

    def cref(self, i, mayus):
        claves, j = grupo(self.t, i)
        if claves is None:
            return None
        grupos = []
        for c in (x.strip() for x in claves.split(",")):
            e = self.titulo_de(c)
            n, nom = e.get("n") or "??", NOMBRES.get(e.get("tipo"), ("", "", "", ""))
            txt = self.enlace(c, f"({n})" if e.get("tipo") == "equation" else n)
            if grupos and grupos[-1][0] == nom:
                grupos[-1][1].append(txt)
            else:
                grupos.append((nom, [txt]))

        def unir(x):
            return x[0] if len(x) == 1 else ", ".join(x[:-1]) + " and " + x[-1]
        return unir([(nom[2 * mayus + (len(x) > 1)] + "~" + unir(x)).lstrip("~") for nom, x in grupos]), j

    def c_cref(self, i, _):
        return self.cref(i, False)

    def c_Cref(self, i, _):
        return self.cref(i, True)

    # --- siglas: la primera vez, "forma larga (SIGLA)"
    def gls(self, cmd, i):
        if self.t[i:i + 1] == "*":
            i += 1
        _, j = opcion(self.t, i)
        clave, j = grupo(self.t, j)
        if clave is None:
            return None
        s = self.siglas.get(clave)
        if not s:
            self.avisos[f"La sigla '{clave}' no está definida."] += 1
            return clave, j
        pl = cmd.endswith(("pl", "p"))
        corta, larga = s["cortas" if pl else "corta"], s["largas" if pl else "larga"]
        m = re.match(r"[Aa]cr(short|long|full)|[Aa]c([slf])", cmd)
        forma = (m.group(1) or m.group(2))[0] if m else None
        if forma:
            txt = {"s": corta, "l": larga, "f": f"{larga} ({corta})"}[forma]
        elif clave in self.usadas or not s["sigla"]:
            txt = corta
        else:
            txt = f"{larga} ({corta})"
            self.usadas.add(clave)
        return (txt[:1].upper() + txt[1:] if cmd[0] in "GA" else txt), j


def ejecutar(cmd, cwd):
    try:
        p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                             text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return -1, "", f"No se encuentra el ejecutable: {cmd[0]}"
    t = Trabajo(p)
    try:
        out, err = p.communicate(timeout=TIMEOUT)
        return p.returncode, out, err
    except subprocess.TimeoutExpired:
        t.matar()
        p.kill()
        p.communicate()
        return -1, "", f"{cmd[0]} superó {TIMEOUT} s y se ha detenido."
    finally:
        t.cerrar()


def exportar():
    """-> (ruta del .docx, avisos)"""
    principal = leer(PRINCIPAL)
    if principal is None:
        raise Fallo(f"No se encuentra {PRINCIPAL}")
    t = aplanar(principal)
    pre, sep, cuerpo = t.partition("\\begin{document}")
    if not sep:
        raise Fallo(PRINCIPAL + " no tiene \\begin{document}")
    etiquetas = leer_etiquetas()
    rutas = re.findall(r"\{([^{}]+)\}", "".join(re.findall(r"\\graphicspath\{((?:\{[^{}]*\})+)\}", pre)))
    bibs = [ROOT / b for b in re.findall(r"\\addbibresource(?:\[[^\]]*\])?\{([^}]+)\}", pre) if (ROOT / b).is_file()]
    for b in ",".join(re.findall(r"\\bibliography\{([^}]+)\}", cuerpo)).split(","):
        if b.strip() and (ROOT / (b.strip() + ".bib")).is_file():
            bibs.append(ROOT / (b.strip() + ".bib"))
    (ROOT / "build").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="tesis_word_") as tmp:
        tmp = Path(tmp)
        p = Preparador(cuerpo, leer_siglas(pre), etiquetas, tmp, rutas)
        cuerpo = p.procesar()
        # Las notas \todo se ven en el PDF: aqui tambien
        todo = "\\newcommand{\\todo}[2][]{\\textbf{[TODO: #2]}}\n"
        (tmp / "tesis.tex").write_text(pre + todo + sep + cuerpo, encoding="utf-8")
        (tmp / "filtro.lua").write_text(FILTRO, encoding="utf-8")
        cmd = ["pandoc", "tesis.tex", "-f", "latex", "-t", "docx", "-o", "tesis.docx", "--lua-filter=filtro.lua", "--citeproc"]
        cmd += [f"--bibliography={b}" for b in bibs]
        for clave, macro in (("title", "thesistitle"), ("author", "thesisauthor")):
            m = re.search(r"\\newcommand\{\\%s\}" % macro, pre)
            valor = grupo(pre, m.end())[0] if m else None
            if valor:
                cmd.append(f"--metadata={clave}:{valor}")
        rc, _, err = ejecutar(cmd, tmp)
        if rc != 0 or not (tmp / "tesis.docx").is_file():
            raise Fallo("pandoc no pudo convertir la tesis: " + (err.strip()[-1500:] or "sin detalles"))
        destino = ROOT / "build" / "tesis.docx"
        try:
            # copia en la misma carpeta y cambio de nombre: nunca queda un .docx a medias
            medio = destino.with_name(".tesis.docx.tmp")
            shutil.copyfile(tmp / "tesis.docx", medio)
            os.replace(medio, destino)
        except PermissionError:
            raise Fallo("build\\tesis.docx está abierto en Word. Ciérralo y vuelve a exportar.") from None
    avisos = [k + (f" ({n} veces)" if n > 1 else "") for k, n in p.avisos.items()]
    avisos += [ln.replace("[WARNING]", "pandoc:").strip() for ln in err.splitlines() if ln.startswith("[WARNING]")]
    return destino, avisos


def main():
    ap = argparse.ArgumentParser(description="Exporta la tesis a Word")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        f, avisos = exportar()
        res = {"ok": True, "fichero": f.relative_to(ROOT).as_posix(), "avisos": avisos}
    except (Fallo, OSError) as e:
        res = {"ok": False, "error": str(e), "avisos": []}
    if a.json:
        print(json.dumps(res, ensure_ascii=False))
    else:
        print(("OK  " + res["fichero"]) if res["ok"] else "ERROR: " + res["error"])
        for x in res["avisos"]:
            print("  aviso:", x)
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
