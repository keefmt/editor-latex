"""Renombrar labels, citas y siglas en el proyecto: que claves hay y donde. Solo logica pura (sin leer ni escribir
ficheros): server.py recorre los .tex, comprueba cada aparicion y escribe con el mismo nucleo que el reemplazo.

Las expresiones son las de tools/check_refs.py, las mismas con las que el editor decide que una referencia existe:
lo que ellas no ven (p. ej. \\figref{x}, una macro propia) tampoco se renombra."""
import bisect
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
if str(TOOLS) not in sys.path:
    sys.path.append(str(TOOLS))
import check_refs as cr  # noqa: E402

TIPOS = ("etiqueta", "cita", "sigla")
NOMBRES = {"etiqueta": "label", "cita": "cita", "sigla": "sigla"}
PROHIBIDOS = ",{}#%\\[]="   # los de TeX más [ ] =, que romperían \hyperref[..] y las opciones de \gls

# Solo para el renombrado (check_refs.check() no cambia): lo que check_refs no mira pero es una referencia.
# \cites{a}{b}[pre][post]{c}: todos los grupos de claves seguidos
RE_MULTICITA = re.compile(
    r"\\(?!newcites)[A-Za-z]*[cC]ites\*?((?:(?:\s*\[[^\]]*\]){0,2}\s*\{[^}]*\})+)")
RE_GRUPO_LLAVES = re.compile(r"\{([^}]*)\}")
RE_BIBITEM = re.compile(r"\\bibitem\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")
RE_GLS_EXTRA = re.compile(
    r"\\(?:[Gg]lssymbol|[Gg]lsdesc|[Gg]lsname|[Gg]lsuser(?:i|ii|iii|iv|v|vi)|"
    r"[Gg]lsxtr(?:short|long|full)(?:pl)?)\*?(?:\[[^\]]*\])?\{([^}]*)\}")

# (expresion, grupos con claves). Un grupo puede ser una lista separada por comas.
PATRONES = {
    "etiqueta": [(cr.RE_LABEL, (1,)), (cr.RE_REF, (1,)), (cr.RE_REFRANGE, (1, 2)), (cr.RE_HYPERREF, (1,)),
                 (cr.RE_REF_EXTRA, (1, 2)), (cr.RE_REFRANGE_EXTRA, (1, 2))],
    "cita": [(cr.RE_CITE, (1,)), (RE_BIBITEM, (1,))],
    "sigla": [(cr.RE_GLS, (1,)), (RE_GLS_EXTRA, (1,)), (cr.RE_GLSDEF, (1,))],
}
# Donde se define una clave (lo que impide que un nombre nuevo ya exista)
DEFINICION = {"etiqueta": cr.RE_LABEL, "sigla": cr.RE_GLSDEF}


def validar(tipo, viejo, nuevo=None):
    """-> mensaje de lo que no vale, o None. Con nuevo=None solo se mira la clave que hay."""
    if tipo not in TIPOS:
        return "tipo no válido"
    if not isinstance(viejo, str) or not viejo.strip():
        return "falta el nombre actual"
    if "#" in viejo:
        return "Las claves con # son de una macro y no se renombran."
    if tipo == "cita" and viejo == "*":
        return "\\nocite{*} no se renombra."
    if nuevo is None:
        return None
    if not isinstance(nuevo, str) or not nuevo:
        return "El nombre nuevo no puede estar vacío."
    if re.search(r"\s", nuevo):
        return "El nombre nuevo no puede tener espacios."
    malos = [c for c in PROHIBIDOS if c in nuevo]
    if malos:
        return "El nombre nuevo no puede contener " + " ".join(malos)
    if nuevo == viejo:
        return "El nombre nuevo es igual al actual."
    if tipo == "cita" and nuevo == "*":
        return "El nombre nuevo no puede ser *."
    return None


def separar(texto):
    """-> (codigo, comentarios): dos textos del mismo largo que el original, uno con los comentarios (% no escapado,
    como check_refs.strip_comment) cambiados por espacios y otro con el codigo y el % cambiados por espacios.
    Los saltos de linea se conservan, y con ellos las posiciones."""
    cod, com = [], []
    for linea in texto.split("\n"):
        corte = len(cr.strip_comment(linea))
        cod.append(linea[:corte] + " " * (len(linea) - corte))
        com.append(" " * len(linea) if corte >= len(linea) else " " * (corte + 1) + linea[corte + 1:])
    return "\n".join(cod), "\n".join(com)


def _claves(t, tipo):
    """-> [(posicion de la clave en t, clave)] de todo lo que ve check_refs para ese tipo (y algo mas, ver arriba),
    sin repetir posiciones."""
    res, vistas = [], set()

    def lista(texto, pos):
        for parte in texto.split(","):
            clave = parte.strip()
            donde = pos + len(parte) - len(parte.lstrip())
            pos += len(parte) + 1
            if clave and "#" not in clave and donde not in vistas:
                vistas.add(donde)
                res.append((donde, clave))
    for rx, grupos in PATRONES[tipo]:
        for m in rx.finditer(t):
            for g in grupos:
                if m.group(g) is not None:
                    lista(m.group(g), m.start(g))
    if tipo == "cita":
        for m in RE_MULTICITA.finditer(t):
            for g in RE_GRUPO_LLAVES.finditer(m.group(1)):
                lista(g.group(1), m.start(1) + g.start(1))
    return res


def apariciones(texto, tipo, viejo):
    """Donde esta la clave `viejo` en el texto -> [{linea, col, len, comentario}], por orden. Col 1-based, en
    caracteres. Los comentarios cuentan: no debe quedar la clave vieja en ningun sitio que check_refs entienda."""
    cod, com = separar(texto)
    inicios = [0]
    for i, c in enumerate(texto):
        if c == "\n":
            inicios.append(i + 1)
    res = []
    for t, comentario in ((cod, False), (com, True)):
        for donde, clave in _claves(t, tipo):
            if clave == viejo:
                linea = bisect.bisect_right(inicios, donde)
                res.append({"linea": linea, "col": donde - inicios[linea - 1] + 1, "len": len(viejo),
                            "comentario": comentario})
    return sorted(res, key=lambda a: (a["linea"], a["col"]))


def residuales(texto, viejo, conocidas):
    """Sitios del codigo (no de los comentarios) donde `viejo` va como argumento entre llaves o en una lista
    ({viejo}, ,viejo}, {a,viejo}...) y no es una aparicion reconocida: probablemente una macro propia.
    conocidas: {(linea, col)} de apariciones() -> [{linea, col, len}]. Solo se avisa, nunca se cambia."""
    cod, _ = separar(texto)
    rx = re.compile(r"(?<=[{,\[])[ \t]*(" + re.escape(viejo) + r")[ \t]*(?=[,}\]])")
    inicios = [0]
    for i, c in enumerate(texto):
        if c == "\n":
            inicios.append(i + 1)
    res = []
    for m in rx.finditer(cod):
        linea = bisect.bisect_right(inicios, m.start(1))
        col = m.start(1) - inicios[linea - 1] + 1
        if (linea, col) not in conocidas:
            res.append({"linea": linea, "col": col, "len": len(viejo)})
    return res


def definidas(texto, tipo):
    """Claves de label o de sigla que define el texto (sin contar los comentarios)."""
    cod, _ = separar(texto)
    res = set()
    for m in DEFINICION[tipo].finditer(cod):
        clave = m.group(1).strip()
        if clave and "#" not in clave:
            res.add(clave)
    return res
