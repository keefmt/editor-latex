#!/usr/bin/env python3
"""Verifica citas, referencias cruzadas, labels y siglas de la tesis.

Uso: py tools\\check_refs.py [--json] [--entregar] [--bib RUTA] [--main RUTA]

Recorre main.tex y todos los .tex incluidos (\\input/\\include) e informa de:
  (i)   claves \\cite* inexistentes en bib\\tesis.bib
  (ii)  \\ref/\\cref/... sin \\label
  (iii) \\label duplicados
  (iv)  \\gls*/\\acr* sin \\newacronym/\\newglossaryentry
Ignora lineas comentadas (% no escapado). Salida: fichero:linea: problema.
Con --entregar suma dos listas informativas (no cuentan para el codigo de salida):
labels definidos y nunca referenciados, y caracteres invisibles o de control.
Exit 0 si no hay problemas, 1 si los hay. Solo libreria estandar.
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

# El editor indica el proyecto abierto; desde la consola es la tesis
ROOT = Path(os.environ.get("EDITOR_PROYECTO") or Path(__file__).resolve().parent.parent).resolve()
PRINCIPAL = os.environ.get("EDITOR_PRINCIPAL") or "main.tex"

RE_INCLUDE = re.compile(r"\\(?:input|include|subfile)\s*\{([^}]+)\}")
RE_CITE = re.compile(
    r"\\(?!setcite|citestyle|newcites|AtEvery|AtNext|Declare)[A-Za-z]*[cC]ite[A-Za-z]*\*?(?:\s*\[[^\]]*\]){0,2}\s*\{([^}]*)\}")
RE_REF = re.compile(
    r"\\(?:ref|eqref|cref|Cref|autoref|pageref|vref|Vref|nameref|cpageref|Cpageref)"
    r"\*?\s*\{([^}]*)\}")
RE_REFRANGE = re.compile(
    r"\\(?:crefrange|Crefrange|cpagerefrange|Cpagerefrange)\*?\s*\{([^}]*)\}\s*\{([^}]*)\}")
RE_LABEL = re.compile(r"\\label\s*\{([^}]*)\}")
RE_GLS = re.compile(
    r"\\(?:gls|Gls|GLS|glspl|Glspl|GLSpl|glsdisp|glslink|glstext|Glstext|glsfirst|"
    r"Glsfirst|glsplural|Glsplural|glsadd|glsentry[a-z]*|Glsentry[a-z]*|"
    r"(?:acr|Acr|ACR)(?:short|long|full)(?:pl)?)\*?(?:\[[^\]]*\])?\{([^}]*)\}")
RE_GLSDEF = re.compile(
    r"\\(?:newacronym|newglossaryentry|longnewglossaryentry|newabbreviation)\*?"
    r"(?:\s*\[[^\]]*\])?\s*\{([^}]*)\}")
RE_BIBKEY = re.compile(r"^\s*@(\w+)\s*[{(]\s*([^,\s]+)\s*,", re.M)


RE_DIRECCION = re.compile(r"\\(?:url|nolinkurl|path|href)\s*\{[^{}]*\}")


def strip_comment(line):
    """Quita el comentario (% no escapado) conservando el resto de la linea."""
    i = 0
    n = len(line)
    while i < n:
        c = line[i]
        if c == "\\":
            m = RE_DIRECCION.match(line, i)   # dentro de una direccion el % es un caracter mas
            i = m.end() if m else i + 2
            continue
        if c == "%":
            return line[:i]
        i += 1
    return line


def read_clean(path):
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    return "\n".join(strip_comment(l) for l in text.split("\n"))


def collect_files(main, problems):
    """main.tex + todos los .tex incluidos, en orden, sin repetir."""
    files, seen, stack = [], set(), [main]
    while stack:
        f = stack.pop(0)
        if f in seen:
            continue
        seen.add(f)
        files.append(f)
        text = read_clean(f)
        found = []
        for m in RE_INCLUDE.finditer(text):
            name = m.group(1).strip()
            if "#" in name:   # dentro de una macro: el nombre llega como argumento
                continue
            p = ROOT / (name + ".tex")   # como LaTeX: un punto en el nombre no es una extension
            if not p.is_file():
                p = ROOT / name
            line = text.count("\n", 0, m.start()) + 1
            if not p.is_file():
                problems.append(prob(f, line, "include", f"fichero incluido no existe: {name}"))
                continue
            found.append(p.resolve())
        stack = found + stack
    return files


def prob(path, line, kind, msg):
    try:
        rel = Path(path).resolve().relative_to(ROOT).as_posix()
    except ValueError:
        rel = str(path)
    return {"fichero": rel, "linea": line, "tipo": kind, "mensaje": msg}


def keys(s):
    return [k.strip() for k in s.split(",") if k.strip() and "#" not in k]


def bibliografias(main):
    """bib/tesis.bib o, en otros proyectos, las que declare el documento."""
    if (ROOT / "bib" / "tesis.bib").is_file():
        return [ROOT / "bib" / "tesis.bib"]
    res = []
    for f in collect_files(main, []) if main.is_file() else ():
        for m in re.finditer(r"\\(addbibresource|bibliography)\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}", read_clean(f)):
            for n in keys(m.group(2)):
                res.append(ROOT / (n if n.endswith(".bib") else n + ".bib"))
    return res


def check(main, bibs):
    if not main.is_file():
        return [prob(main, 0, "main", "no existe el documento principal")]
    problems = []
    files = collect_files(main, problems)

    bibkeys = set()
    for bib in bibs:
        if not bib.exists():
            problems.append(prob(bib, 0, "bib", "no existe el fichero .bib"))
            continue
        for m in RE_BIBKEY.finditer(bib.read_text(encoding="utf-8-sig", errors="replace")):
            if m.group(1).lower() not in ("comment", "string", "preamble"):
                bibkeys.add(m.group(2))
    for f in files:   # bibliografia escrita a mano
        bibkeys.update(m.group(1).strip() for m in re.finditer(r"\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}", read_clean(f)))

    labels = {}   # label -> (fichero, linea)
    glsdefs = set()
    uses = []     # (tipo, clave, fichero, linea)
    for f in files:
        text = read_clean(f)
        ln = lambda pos: text.count("\n", 0, pos) + 1
        for m in RE_LABEL.finditer(text):
            lab = m.group(1).strip()
            if "#" in lab:
                continue
            if lab in labels:
                o = labels[lab]
                problems.append(prob(f, ln(m.start()), "label_duplicado",
                                     f"label duplicado '{lab}' (ya en {prob(o[0], o[1], '', '')['fichero']}:{o[1]})"))
            else:
                labels[lab] = (f, ln(m.start()))
        for m in RE_GLSDEF.finditer(text):
            glsdefs.add(m.group(1).strip())
        for m in RE_CITE.finditer(text):
            for k in keys(m.group(1)):
                if k != "*":
                    uses.append(("cita", k, f, ln(m.start())))
        for m in RE_REF.finditer(text):
            for k in keys(m.group(1)):
                uses.append(("ref", k, f, ln(m.start())))
        for m in RE_REFRANGE.finditer(text):
            for g in (1, 2):
                for k in keys(m.group(g)):
                    uses.append(("ref", k, f, ln(m.start())))
        for m in RE_GLS.finditer(text):
            for k in keys(m.group(1)):
                uses.append(("sigla", k, f, ln(m.start())))

    for kind, k, f, line in uses:
        if kind == "cita" and k not in bibkeys:
            problems.append(prob(f, line, "cita_inexistente", f"cita '{k}' no esta en " + (", ".join(b.name for b in bibs) or "ningun .bib")))
        elif kind == "ref" and k not in labels:
            problems.append(prob(f, line, "ref_rota", f"referencia '{k}' sin \\label"))
        elif kind == "sigla" and k not in glsdefs:
            problems.append(prob(f, line, "sigla_indefinida",
                                 f"sigla '{k}' sin \\newacronym/\\newglossaryentry"))
    problems.sort(key=lambda p: (p["fichero"], p["linea"]))
    return problems


# ---- "Antes de entregar": comprobaciones extra, solo con --entregar (check() no cambia)
RE_HYPERREF = re.compile(r"\\hyperref\s*\[([^\]]*)\]")
# Otras formas de referenciar un label que check() no mira: solo cuentan como uso para labels_sin_usar
RE_REF_EXTRA = re.compile(
    r"\\(?:labelcref|namecref|nameCref|lcnamecref|autopageref|subref)\*?\s*\{([^}]*)\}"
    r"|\\vpageref\*?(?:\s*\[[^\]]*\]){0,2}\s*\{([^}]*)\}")
RE_REFRANGE_EXTRA = re.compile(r"\\vrefrange\*?(?:\s*\[[^\]]*\])?\s*\{([^}]*)\}\s*\{([^}]*)\}")

# Caracteres que no se ven y suelen colarse al copiar y pegar: nombre para el mensaje.
# U+00A0 (espacio duro) queda fuera a proposito: en LaTeX es legitimo y se usa a menudo.
INVISIBLES = {
    "\u200b": "espacio de ancho cero",
    "\u200c": "separador de ancho cero",
    "\u200d": "unidor de ancho cero",
    "\u2060": "unidor de palabras",
    "\u00ad": "guion blando",
    "\ufffd": "caracter de sustitucion, probable codificacion incorrecta",
    "\u200e": "marca de izquierda a derecha",
    "\u200f": "marca de derecha a izquierda",
    "\u202a": "incrustacion de izquierda a derecha",
    "\u202b": "incrustacion de derecha a izquierda",
    "\u202c": "fin de formato direccional",
    "\u202d": "forzado de izquierda a derecha",
    "\u202e": "forzado de derecha a izquierda",
    "\u2066": "aislamiento de izquierda a derecha",
    "\u2067": "aislamiento de derecha a izquierda",
    "\u2068": "aislamiento de primer fuerte",
    "\u2069": "fin de aislamiento direccional",
    "\u2028": "separador de linea",
    "\u2029": "separador de parrafo",
}
MAX_INVISIBLES = 200
# Los de INVISIBLES, el U+FEFF y los de control salvo tabulador, salto de linea y retorno
RE_RAROS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\u2028-\u202e\u2060\u2066-\u2069\u00ad\ufeff\ufffd]")


def labels_sin_usar(main):
    """\\label definidos en los .tex incluidos y que ningun \\ref/\\cref/... usa -> lista de problemas."""
    if not main.is_file():
        return []
    labels, usados = [], set()
    for f in collect_files(main, []):
        text = read_clean(f)
        for m in RE_LABEL.finditer(text):
            lab = m.group(1).strip()
            if lab and "#" not in lab:
                labels.append((lab, f, text.count("\n", 0, m.start()) + 1))
        for m in RE_REF.finditer(text):
            usados.update(keys(m.group(1)))
        for m in RE_REFRANGE.finditer(text):
            usados.update(keys(m.group(1)) + keys(m.group(2)))
        for m in RE_HYPERREF.finditer(text):
            usados.update(keys(m.group(1)))
        for m in RE_REF_EXTRA.finditer(text):
            usados.update(keys(m.group(1) or m.group(2) or ""))
        for m in RE_REFRANGE_EXTRA.finditer(text):
            usados.update(keys(m.group(1)) + keys(m.group(2)))
    vistos, res = set(), []
    for lab, f, line in labels:
        if lab in usados or lab in vistos:   # el duplicado ya lo avisa check()
            continue
        vistos.add(lab)
        res.append(prob(f, line, "label_sin_usar", f"label '{lab}' definido pero nunca referenciado"))
    res.sort(key=lambda p: (p["fichero"], p["linea"]))
    return res


def _nombre_caracter(c):
    if c in INVISIBLES:
        return f"{INVISIBLES[c]} (U+{ord(c):04X})"
    if c == "\ufeff":
        return "marca de orden de bytes fuera del inicio del fichero (U+FEFF)"
    return f"caracter de control (U+{ord(c):04X})"


def caracteres_invisibles(main, limite=MAX_INVISIBLES):
    """Caracteres invisibles o de control en los .tex incluidos (texto sin tratar, comentarios incluidos).
    Un problema por linea y tipo de caracter; el U+FEFF del inicio del fichero (BOM) no cuenta."""
    if not main.is_file():
        return []
    res = []
    for f in collect_files(main, []):
        try:
            text = f.read_bytes().decode("utf-8", errors="replace")
        except OSError:
            continue
        if text.startswith("\ufeff"):
            text = text[1:]
        for n, linea in enumerate(text.split("\n"), 1):
            cuantos = {}
            for c in RE_RAROS.findall(linea):
                cuantos[c] = cuantos.get(c, 0) + 1
            for c, k in cuantos.items():
                if len(res) >= limite:
                    return res
                res.append(prob(f, n, "caracter_invisible", _nombre_caracter(c) + (f", {k} veces" if k > 1 else "")))
    return res


def main():
    ap = argparse.ArgumentParser(description="Verifica citas, refs, labels y siglas")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--entregar", action="store_true",
                    help="suma labels sin usar y caracteres invisibles (informativo)")
    ap.add_argument("--bib", help="por defecto, la del proyecto")
    ap.add_argument("--main", default=str(ROOT / PRINCIPAL))
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    principal = Path(a.main).resolve()
    problems = check(principal, [Path(a.bib)] if a.bib else bibliografias(principal))   # no cambia con --entregar
    extra = {}
    if a.entregar:
        bibs = [Path(a.bib)] if a.bib else bibliografias(principal)
        extra = {"labels_sin_usar": labels_sin_usar(principal),
                 "caracteres_invisibles": caracteres_invisibles(principal),
                 # fuentes del documento, para que el editor vea los pendientes y si el PDF esta al dia
                 "ficheros": [prob(f, 0, "", "")["fichero"] for f in collect_files(principal, [])]
                 if principal.is_file() else [],
                 "bibs": [prob(b, 0, "", "")["fichero"] for b in bibs if b.is_file()]}
    if a.json:
        print(json.dumps({"ok": not problems, "problemas": problems, **extra},
                         ensure_ascii=False, indent=2))
    else:
        for p in problems:
            print(f"{p['fichero']}:{p['linea']}: {p['mensaje']}")
        if not problems:
            print("OK: sin problemas")
        for p in extra.get("labels_sin_usar", []) + extra.get("caracteres_invisibles", []):
            print(f"{p['fichero']}:{p['linea']}: (informativo) {p['mensaje']}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
