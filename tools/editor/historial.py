"""Versiones anteriores de un fichero: commits de git y copias automaticas."""
import difflib
import re
import subprocess
import time

CADA = 600            # segundos entre copias automaticas de un fichero
RECIENTES = 100       # copias que se conservan siempre; de las anteriores, la ultima de cada dia
MAX_FILAS = 1500
RE_COPIA = re.compile(r"\d{8}-\d{6}-\d{3}")
RE_COMMIT = re.compile(r"[0-9a-f]{40}")


def carpeta(base, rel):
    return base / rel.replace("/", "__")


def copias(base, rel):
    d = carpeta(base, rel)
    return sorted(x for x in d.iterdir() if RE_COPIA.fullmatch(x.name)) if d.is_dir() else []


def segundos(copia):
    return time.mktime(time.strptime(copia.name[:15], "%Y%m%d-%H%M%S"))


def copiar(base, rel, data, forzar=False, ahora=None, cada=None, recientes=None):
    """Guarda data si han pasado cada s desde la ultima copia (o forzar) y no es igual. -> si copio.
    Conserva siempre las ultimas recientes copias; de las anteriores, la ultima de cada dia."""
    ahora = time.time() if ahora is None else ahora
    cada = CADA if cada is None else cada
    recientes = RECIENTES if recientes is None else recientes
    prev = copias(base, rel)
    if prev and (prev[-1].read_bytes() == data or not forzar and 0 <= ahora - segundos(prev[-1]) < cada):
        return False
    d = carpeta(base, rel)
    d.mkdir(parents=True, exist_ok=True)
    nueva = d / (time.strftime("%Y%m%d-%H%M%S", time.localtime(ahora)) + f"-{int(ahora * 1000) % 1000:03d}")
    tmp = d / (nueva.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(nueva)
    viejas = [*prev, nueva][:-recientes]
    for a, b in zip(viejas, viejas[1:]):
        if a.name[:8] == b.name[:8]:
            a.unlink(missing_ok=True)
    return True


def git(raiz, *args):
    try:
        r = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=raiz, capture_output=True,
                           stdin=subprocess.DEVNULL, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def commits(raiz, rel):
    """Versiones guardadas del fichero, tambien con su nombre anterior -> [{id, fecha, texto, ruta}]."""
    prefijo = git(raiz, "rev-parse", "--show-prefix")
    if prefijo is None or prefijo.strip():
        return []   # sin historial, o dentro de otro repositorio
    out = git(raiz, "log", "--follow", "-n", "200", "--name-only", "--diff-filter=AMR",
              "--format=%x01%H%x02%ct%x02%s", "--", rel)
    res = []
    for bloque in (out or b"").decode("utf-8", "replace").split("\x01")[1:]:
        cab, *rutas = [x for x in bloque.split("\n") if x]
        h, fecha, texto = cab.split("\x02", 2)
        if rutas:
            res.append({"id": h, "tipo": "version", "fecha": int(fecha), "texto": texto, "ruta": rutas[-1]})
    return res


def listar(raiz, base, rel):
    res = commits(raiz, rel) + [{"id": c.name, "tipo": "copia", "fecha": int(segundos(c)), "texto": "Copia automática"}
                                for c in copias(base, rel)]
    return sorted(res, key=lambda x: -x["fecha"])


def contenido(raiz, base, rel, ident):
    """bytes de esa version, o None."""
    if RE_COPIA.fullmatch(ident or ""):
        c = carpeta(base, rel) / ident
        return c.read_bytes() if c.is_file() else None
    if RE_COMMIT.fullmatch(ident or ""):
        c = next((x for x in commits(raiz, rel) if x["id"] == ident), None)
        return git(raiz, "show", f"{ident}:{c['ruta']}") if c else None
    return None


def _trozos(a, b):
    """Diferencias por palabras entre dos lineas -> (trozos de a, trozos de b); trozo = [texto, cambiado]."""
    x, y = (re.findall(r"\s+|\w+|[^\w\s]", s) for s in (a, b))
    if len(x) + len(y) > 4000:
        return [[a, 1]], [[b, 1]]
    ra, rb = [], []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
        for r, t in ((ra, "".join(x[i1:i2])), (rb, "".join(y[j1:j2]))):
            if t:
                r.append([t, int(op != "equal")])
    return ra, rb


def comparar(antes, ahora):
    """-> (filas, recortado). Fila = [signo, trozos], con signo '-', '+', ' ' o '@'.
    filas es None si los textos son demasiado grandes."""
    a, b = antes.split("\n"), ahora.split("\n")
    if len(a) + len(b) > 40000:
        return None, False
    filas = []
    for grupo in difflib.SequenceMatcher(None, a, b).get_grouped_opcodes(2):
        filas.append(["@", [[f"Línea {grupo[0][3] + 1}", 0]]])
        for op, i1, i2, j1, j2 in grupo:
            if op == "equal":
                filas += [[" ", [[s, 0]]] for s in a[i1:i2]]
                continue
            viejas, nuevas = [[[s, 0]] for s in a[i1:i2]], [[[s, 0]] for s in b[j1:j2]]
            if len(viejas) == len(nuevas):
                for n, (s, t) in enumerate(zip(a[i1:i2], b[j1:j2])):
                    viejas[n], nuevas[n] = _trozos(s, t)
            filas += [["-", x] for x in viejas] + [["+", x] for x in nuevas]
        if len(filas) > MAX_FILAS:
            return filas[:MAX_FILAS], True
    return filas, False
