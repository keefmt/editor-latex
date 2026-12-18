"""Texto de reemplazo y comprobacion de cada coincidencia. Solo logica pura: reemplazar_re.py la ejecuta en un
proceso aparte cuando hay una expresion regular, para poder cortarla si tarda demasiado."""


def plantilla(por, es_re, ngrupos=0):
    """Texto de reemplazo -> lista de trozos: str literal o int (grupo; 0 es toda la coincidencia).
    Con expresion regular: $1..$9, $0 y $& son grupos y $$ es un $. Cualquier otro $ es literal.
    Las barras invertidas nunca significan nada: \\textbf sale tal cual. ValueError si el grupo no existe."""
    if not es_re:
        return [por]
    partes, lit, i = [], [], 0
    while i < len(por):
        c = por[i]
        sig = por[i + 1] if i + 1 < len(por) else ""
        if c == "$" and (sig in ("$", "&") or sig.isdigit() and sig.isascii()):
            if sig == "$":
                lit.append("$")
            else:
                n = 0 if sig == "&" else int(sig)
                if n > ngrupos:
                    raise ValueError(f"El grupo ${n} no existe en la expresión regular")
                if lit:
                    partes.append("".join(lit))
                    lit = []
                partes.append(n)
            i += 2
        else:
            lit.append(c)
            i += 1
    if lit:
        partes.append("".join(lit))
    return partes


def expandir(partes, m):
    return "".join(p if isinstance(p, str) else (m.group(p) or "") for p in partes)


def resolver(patron, partes, tareas):
    """tareas: [{k, linea (texto de la linea), col (1-based), len}] -> [[k, nuevo]], con nuevo None si ahi
    la expresion ya no encuentra una coincidencia exactamente de ese tamano (las vacias no cuentan, como al buscar)."""
    cache, res = {}, []
    for t in tareas:
        if t["linea"] not in cache:
            cache[t["linea"]] = {(m.start(), m.end()): expandir(partes, m)
                                 for m in patron.finditer(t["linea"]) if m.end() > m.start()}
        a = t["col"] - 1
        res.append([t["k"], cache[t["linea"]].get((a, a + t["len"]))])
    return res
