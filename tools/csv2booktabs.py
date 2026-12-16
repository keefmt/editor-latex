#!/usr/bin/env python3
"""Convierte un CSV (o .xlsx con openpyxl) en una tabla LaTeX booktabs.

Uso: py tools\\csv2booktabs.py entrada.csv [-o salida.tex] [--label tab:x]
         [--decimales N] [--siunitx] [--delimitador ;] [--hoja NOMBRE]

La primera fila es la cabecera. Las columnas totalmente numericas se alinean a
la derecha (o con columnas S de siunitx con --siunitx). El caption es
\\caption{PLACEHOLDER}: lo escribe el autor. Sin -o imprime por stdout.
"""
import argparse
import csv
import io
import re
import sys
from pathlib import Path

SPECIAL = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$",
           "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}",
           "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
NUM = re.compile(r"^[+-]?(\d+([.,]\d*)?|[.,]\d+)([eE][+-]?\d+)?$")


def esc(s):
    return "".join(SPECIAL.get(c, c) for c in " ".join(s.split()))


def read_csv(path, delim):
    raw = Path(path).read_bytes()
    try:
        raw = raw.decode("utf-8-sig")
    except UnicodeDecodeError:   # Excel en espanol guarda los CSV en Windows-1252
        raw = raw.decode("cp1252", errors="replace")
    if delim is None:
        try:
            # sin lo entrecomillado: un salto de linea o una coma dentro de una celda despistan
            delim = csv.Sniffer().sniff(re.sub(r'"[^"]*"', "x", raw)[:4096], delimiters=",;\t|").delimiter
        except csv.Error:
            delim = ","
    return [r for r in csv.reader(io.StringIO(raw, newline=""), delimiter=delim)]


def read_xlsx(path, sheet):
    try:
        import openpyxl
    except ImportError:
        sys.exit("ERROR: leer .xlsx requiere openpyxl (no instalado). "
                 "Exporta la hoja a CSV o instala openpyxl.")
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ws = wb[sheet] if sheet else wb.worksheets[0]
    return [["" if v is None else str(v) for v in row] for row in ws.iter_rows(values_only=True)]


def to_float(s):
    s = s.strip()
    if s.count(",") == 1 and "." not in s:
        s = s.replace(",", ".")
    return float(s)


def main():
    ap = argparse.ArgumentParser(description="CSV/XLSX -> tabla booktabs")
    ap.add_argument("entrada")
    ap.add_argument("-o", "--salida")
    ap.add_argument("--label", help="label de la tabla (por defecto tab:<nombre>)")
    ap.add_argument("--decimales", type=int, help="decimales fijos en columnas numericas")
    ap.add_argument("--siunitx", action="store_true", help="columnas numericas con S de siunitx")
    ap.add_argument("--delimitador", help="delimitador CSV (por defecto autodetectado)")
    ap.add_argument("--hoja", help="hoja del .xlsx (por defecto la primera)")
    a = ap.parse_args()

    p = Path(a.entrada)
    if not p.exists():
        sys.exit(f"ERROR: no existe {p}")
    rows = read_xlsx(p, a.hoja) if p.suffix.lower() in (".xlsx", ".xlsm") else read_csv(p, a.delimitador)
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        sys.exit("ERROR: entrada vacia")
    ncol = max(len(r) for r in rows)
    rows = [r + [""] * (ncol - len(r)) for r in rows]
    head, body = rows[0], rows[1:]

    numeric = []
    for j in range(ncol):
        vals = [r[j].strip() for r in body if r[j].strip()]
        numeric.append(bool(vals) and all(NUM.match(v) for v in vals))

    def fmt_num(s, integer_col=False):
        if a.decimales is not None and not integer_col:
            return f"{to_float(s):.{a.decimales}f}"
        s = s.strip()
        return s.replace(",", ".") if s.count(",") == 1 and "." not in s else s

    spec, cells_body = [], [[] for _ in body]
    for j in range(ncol):
        if numeric[j]:
            int_col = all(re.match(r"^[+-]?\d+$", r[j].strip()) for r in body if r[j].strip())
            vals = [fmt_num(r[j], int_col) for r in body if r[j].strip()]
            for i, r in enumerate(body):
                cells_body[i].append(fmt_num(r[j], int_col) if r[j].strip() else ("{}" if a.siunitx else ""))
            if a.siunitx:
                mant = [re.split(r"[eE]", v.lstrip("+-"))[0] for v in vals]
                ints = max(len(m.split(".")[0]) for m in mant)
                decs = max(len(m.split(".")[1]) if "." in m else 0 for m in mant)
                tf = f"{ints}.{decs}" if decs else f"{ints}"
                if any(v.startswith("-") for v in vals):
                    tf = "-" + tf
                if any(re.search(r"[eE]", v) for v in vals):
                    tf += "e1"
                spec.append(f"S[table-format={tf}]")
            else:
                spec.append("r")
        else:
            for i, r in enumerate(body):
                cells_body[i].append(esc(r[j].strip()))
            spec.append("l")

    def head_cell(j):
        h = esc(head[j].strip())
        return "{" + h + "}" if a.siunitx and numeric[j] else h

    label = a.label or "tab:" + re.sub(r"[^a-z0-9]+", "_", p.stem.lower()).strip("_")
    out = [f"% Generado por tools\\csv2booktabs.py desde {p.name}. Caption pendiente del autor.",
           r"\begin{table}[htbp]", r"\centering",
           r"\caption{PLACEHOLDER}", rf"\label{{{label}}}",
           r"\begin{tabular}{" + " ".join(spec) + "}", r"\toprule",
           " & ".join(head_cell(j) for j in range(ncol)) + r" \\", r"\midrule"]
    out += [" & ".join(r) + r" \\" for r in cells_body]
    out += [r"\bottomrule", r"\end{tabular}", r"\end{table}", ""]
    text = "\n".join(out)

    if a.salida:
        Path(a.salida).parent.mkdir(parents=True, exist_ok=True)
        Path(a.salida).write_text(text, encoding="utf-8", newline="\n")
        print(f"Escrito {a.salida} ({len(body)} filas, {ncol} columnas)")
    else:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
