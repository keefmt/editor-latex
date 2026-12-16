#!/usr/bin/env python3
"""Verifica citas, referencias cruzadas, labels y siglas de la tesis.

Uso: py tools\\check_refs.py [--json] [--bib RUTA] [--main RUTA]

Recorre main.tex y todos los .tex incluidos (\\input/\\include) e informa de:
  (i)   claves \\cite* inexistentes en bib\\tesis.bib
  (ii)  \\ref/\\cref/... sin \\label
  (iii) \\label duplicados
  (iv)  \\gls*/\\acr* sin \\newacronym/\\newglossaryentry
Ignora lineas comentadas (% no escapado). Salida: fichero:linea: problema.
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


def main():
    ap = argparse.ArgumentParser(description="Verifica citas, refs, labels y siglas")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--bib", help="por defecto, la del proyecto")
    ap.add_argument("--main", default=str(ROOT / PRINCIPAL))
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    principal = Path(a.main).resolve()
    problems = check(principal, [Path(a.bib)] if a.bib else bibliografias(principal))
    if a.json:
        print(json.dumps({"ok": not problems, "problemas": problems},
                         ensure_ascii=False, indent=2))
    else:
        for p in problems:
            print(f"{p['fichero']}:{p['linea']}: {p['mensaje']}")
        if not problems:
            print("OK: sin problemas")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
