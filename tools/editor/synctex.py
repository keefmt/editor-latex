"""Lectura directa de main.synctex.gz, más precisa con LuaLaTeX que la utilidad synctex.

La utilidad devuelve, entre renglones, la línea de la caja de la página y no la del párrafo.
Aquí solo se miran los registros que están dentro de un renglón de texto, y de ellos los
espacios entre palabras: los ajustes entre letras (k, y la x que les sigue) también llevan
la línea en que se cerró la página. Las coordenadas
son puntos (1/72 de pulgada) desde la esquina superior izquierda. Las funciones devuelven
None si no encuentran nada fiable: entonces conviene preguntar a la utilidad.
"""
import gzip
import re
from pathlib import Path

RE_REG = re.compile(r"^([\[(hvxkg$])(\d+),(\d+)(?:,-?\d+)?:(-?\d+),(-?\d+|=)(?::(-?\d+),(-?\d+),(-?\d+))?")
RENGLON = 9.0     # media altura de renglón: más lejos ya es otra línea
CENTRO = 3.5      # la mitad de una letra queda por encima de la línea base
LEJOS = 120.0     # distancia horizontal máxima a un registro del mismo renglón


class Synctex:
    def __init__(self, texto):
        self.texto = texto

        def cab(clave, defecto):
            m = re.search(rf"^{clave}:(-?\d+)", texto, re.M)
            return int(m.group(1)) if m else defecto
        self.esc = cab("Unit", 1) * cab("Magnification", 1000) / 1000 / 65536 * 72 / 72.27
        self.dx, self.dy = cab("X Offset", 0) * self.esc, cab("Y Offset", 0) * self.esc
        self.entradas = {int(n): p for n, p in re.findall(r"^Input:(\d+):(.+)$", texto, re.M)}
        self.paginas = {}
        for m in re.finditer(r"^\{(\d+)\n(.*?)^\}\1$", texto, re.M | re.S):
            self.paginas.setdefault(int(m.group(1)), m.span(2))

    def renglones(self, pagina):
        """Registros situados dentro de una caja horizontal -> [(tag, linea, x, y, caja)]."""
        ini, fin = self.paginas.get(pagina, (0, 0))
        pila, res, y = [], [], 0
        fiables = set()   # cajas con algún registro fiable
        for ln in self.texto[ini:fin].splitlines():
            if ln[:1] in ")]":
                if pila:
                    pila.pop()
                continue
            m = RE_REG.match(ln)
            if not m:
                continue
            y = y if m.group(5) == "=" else int(m.group(5))
            x = int(m.group(4))
            px, py = x * self.esc + self.dx, y * self.esc + self.dy
            if m.group(1) in "[(":
                w, h, d = (int(m.group(i) or 0) * self.esc for i in (6, 7, 8))
                pila.append((m.group(1), px, py, w, h + d, len(res)))
            elif pila and pila[-1][0] == "(" and pila[-1][3] > 1:
                ok = m.group(1) in "gh$"
                if ok:
                    fiables.add(pila[-1])
                res.append((int(m.group(2)), int(m.group(3)), px, py, pila[-1], ok))
        return [r[:5] for r in res if r[5] or r[4] not in fiables]

    def editar(self, pagina, x, y):
        """Punto del PDF -> (fichero, línea)."""
        mejor = None
        for tag, linea, px, py, _ in self.renglones(pagina):
            dy, dx = abs(py - CENTRO - y), abs(px - x)
            if dy <= RENGLON and dx <= LEJOS and (mejor is None or (dx + 4 * dy) < mejor[0]):
                mejor = (dx + 4 * dy, tag, linea)
        return (self.entradas.get(mejor[1], ""), mejor[2]) if mejor else None

    def ver(self, fichero, linea, frac=0.0):
        """Línea del código -> {pagina, h, v, W, H}. frac: posición dentro de la línea, de 0 a 1."""
        def es(p):
            try:
                return Path(p).resolve() == fichero
            except OSError:
                return False
        tags = {n for n, p in self.entradas.items() if Path(p).name == fichero.name and es(p)}
        hallados = []
        for pag, (ini, fin) in self.paginas.items():
            if not any(f"{t},{linea}" in self.texto[ini:fin] for t in tags):
                continue
            regs = self.renglones(pag)
            # y = 0: restos del salto de página de \chapter, en la hoja anterior
            hallados += [(pag, r) for r in regs if r[0] in tags and r[1] == linea and r[3] > 1]
        if not hallados:
            return None
        pag, (_, _, _, _, (_, h, v, w, alto, _)) = hallados[min(len(hallados) - 1, int(frac * len(hallados)))]
        return {"pagina": pag, "h": h, "v": v, "W": w, "H": alto}


_cache = {"clave": None, "datos": None}


def abrir(pdf):
    """Synctex que acompaña a un PDF, o None si no hay o no se puede leer."""
    f = Path(pdf).with_suffix(".synctex.gz")
    try:
        st = f.stat()
        clave = (str(f), st.st_mtime_ns, st.st_size)
        if _cache["clave"] != clave:
            with gzip.open(f, "rt", encoding="utf-8", errors="replace") as g:
                _cache.update(datos=Synctex(g.read()), clave=clave)
        return _cache["datos"]
    except (OSError, EOFError, ValueError):
        return None
