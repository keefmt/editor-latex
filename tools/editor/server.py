"""Servidor local del editor de la tesis (solo stdlib).

Escucha solo en 127.0.0.1, exige token y valida Host/Origin. Toda la
compilacion pasa por tools/build.py.
"""
import base64
import binascii
import difflib
import hashlib
import hmac
import io
import json
import mimetypes
import os
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
import zipfile
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
APP = Path(__file__).resolve().parents[2]
TOOLS = APP / "tools"
# Proyecto abierto. Solo los cambia abrir_proyecto(); hasta entonces ABIERTO es False
ROOT, PRINCIPAL, ABIERTO = APP, "main.tex", False
STATIC = HERE / "static"
# Sin depender del registro de Windows: un módulo con otro tipo no se ejecuta
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("font/woff2", ".woff2")   # las fuentes de KaTeX
if str(TOOLS) not in sys.path:
    sys.path.append(str(TOOLS))
from build import copiar, pdf_completo  # noqa: E402
from trabajo_win import Trabajo  # noqa: E402
import actualizar  # noqa: E402
import arreglos  # noqa: E402
import ajustes  # noqa: E402
import capitulos  # noqa: E402
import chat  # noqa: E402
import copia_seguridad  # noqa: E402
import diagnostico  # noqa: E402
import esquema  # noqa: E402
import historial  # noqa: E402
import informe  # noqa: E402
import importar_zip  # noqa: E402
import motor  # noqa: E402
import proyectos  # noqa: E402
import reemplazar  # noqa: E402
import renombrar  # noqa: E402
import synctex  # noqa: E402

CONFIG = HERE / "config.json"
SUMATRA = str(APP.parent / "tools_ext" / "SumatraPDF" / "SumatraPDF-3.6.1-64.exe")

TOKEN = secrets.token_urlsafe(24)
PORT = 8765
MAX_BODY = 8 * 1024 * 1024
MAX_PNG = 20 * 1024 * 1024               # tamaño máximo de un PNG importado
MAX_BODY_PNG = 28 * 1024 * 1024          # 20 MB en base64 + sobrecoste JSON
NEW_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
DETACHED = getattr(subprocess, "DETACHED_PROCESS", 0)
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")


class ApiError(Exception):
    def __init__(self, code, msg, **extra):
        super().__init__(msg)
        self.code, self.msg, self.extra = code, msg, extra


# ------------------------------------------------------------ procesos
_procs = set()
_procs_lock = threading.Lock()


def register_proc(p):
    with _procs_lock:
        _procs.add(p)


def unregister_proc(p):
    with _procs_lock:
        _procs.discard(p)


def kill_tree(p):
    """Mata el proceso y todos sus descendientes."""
    try:
        if p.poll() is None:
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"],
                           capture_output=True, stdin=subprocess.DEVNULL, timeout=15)
    except Exception:
        pass
    try:
        p.kill()
    except Exception:
        pass


def kill_all():
    with _procs_lock:
        vivos = list(_procs)
    for p in vivos:
        kill_tree(p)


def run_proc(cmd, timeout, cwd=None, env=None, input=None, vincular=False, al_arrancar=None):
    """Ejecuta capturando salida; en timeout mata el arbol. -> (rc, out, err).
    vincular: el proceso y sus hijos mueren si muere el servidor."""
    try:
        p = subprocess.Popen(
            cmd, cwd=str(cwd or ROOT), env=env or ENV, creationflags=NEW_GROUP,
            stdin=subprocess.PIPE if input is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            encoding="utf-8", errors="replace")
    except FileNotFoundError as e:
        return -1, "", f"No se encuentra el ejecutable: {e}"
    trabajo = Trabajo(p) if vincular else None
    register_proc(p)
    try:
        if al_arrancar:
            al_arrancar(p)
        out, err = p.communicate(input=input, timeout=timeout)
        return p.returncode, out or "", err or ""
    except subprocess.TimeoutExpired:
        kill_tree(p)
        try:
            out, err = p.communicate(timeout=10)
        except Exception:
            out = err = ""
        return -1, out or "", (err or "") + f"\nTIMEOUT: supero {timeout} s"
    finally:
        unregister_proc(p)
        if trabajo:
            trabajo.cerrar()


def py_tool(script, *args, timeout=60, al_arrancar=None):
    return run_proc([sys.executable, str(TOOLS / script), *map(str, args)], timeout,
                    env=dict(ENV, EDITOR_PROYECTO=str(ROOT), EDITOR_PRINCIPAL=PRINCIPAL,
                             EDITOR_TIMEOUT=str(ajuste("compilacion_max"))),
                    vincular=True, al_arrancar=al_arrancar)


# ------------------------------------------------------------ ficheros
def _es_git(parte):
    return parte.rstrip(" .").lower() == ".git"   # Windows ignora los puntos y espacios finales


def safe_rel(p):
    """Valida una ruta relativa de la API y devuelve la Path absoluta bajo ROOT."""
    if not isinstance(p, str) or not p.strip():
        raise ApiError(400, "ruta vacia")
    s = p.strip().replace("\\", "/")
    if s.startswith("/") or re.match(r"^[A-Za-z]:", s):
        raise ApiError(400, "ruta absoluta no permitida")
    partes = [x for x in s.split("/") if x not in ("", ".")]
    if not partes:
        raise ApiError(400, "ruta vacia")
    for c in partes:
        if c == ".." or ":" in c or _es_git(c):
            raise ApiError(400, "ruta no permitida")
    full = (ROOT / PurePosixPath(*partes)).resolve()
    try:
        reales = full.relative_to(ROOT).parts
    except ValueError:
        raise ApiError(400, "ruta fuera de la tesis")
    if any(_es_git(c) for c in reales):   # p. ej. GIT~1, el nombre corto de .git
        raise ApiError(400, "ruta no permitida")
    return full


def rel_of(full):
    return full.relative_to(ROOT).as_posix()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def write_atomic(path, data):
    """Escritura atomica en el mismo directorio (+ os.replace)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp_ed_")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        for i in range(5):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if i == 4:
                    raise
                threading.Event().wait(0.2)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def detect_eol(raw):
    return "\r\n" if b"\r\n" in raw else "\n"


def codificar(texto, raw):
    """Texto del editor -> bytes con el BOM y los finales de linea que tenia el fichero (raw).
    Si estaban mezclados, las lineas que no cambian conservan el suyo."""
    bom = b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
    crlf, total = raw.count(b"\r\n"), raw.count(b"\n")
    if crlf in (0, total):
        return bom + (texto.replace("\n", "\r\n") if crlf else texto).encode("utf-8")
    try:
        viejas = raw.decode("utf-8-sig").split("\n")
    except UnicodeDecodeError:
        viejas = raw.decode("cp1252", errors="replace").split("\n")
    nuevas, limpias = texto.split("\n"), [x.removesuffix("\r") for x in viejas]
    n, m = len(nuevas), len(viejas)
    i = k = 0
    while i < min(n, m) and nuevas[i] == limpias[i]:
        i += 1
    while k < min(n, m) - i and nuevas[n - 1 - k] == limpias[m - 1 - k]:
        k += 1
    fin = "\r" if crlf * 2 >= total else ""
    res = viejas[:i] + [x + fin for x in nuevas[i:n - k]] + viejas[m - k:]
    res[-1] = res[-1].removesuffix("\r")   # tras la ultima linea no hay salto
    return bom + "\n".join(res).encode("utf-8")


def decode(raw):
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    try:
        return raw.decode("utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError:   # se busca y se cuenta en el mismo texto que muestra el editor
        return raw.decode("cp1252", errors="replace").replace("\r\n", "\n")


def decode_editable(raw):
    """-> (texto, es_utf8). Si no es UTF-8 se interpreta como Windows-1252, sin tocar el disco."""
    try:
        raw.decode("utf-8")
        return decode(raw), True
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace").replace("\r\n", "\n"), False


# Versiones anteriores de cada fichero, por proyecto. Se ven en «Historial». Git las ignora.
COPIAS = HERE / ".copias"


def copias_proyecto():
    COPIAS.mkdir(exist_ok=True)
    if not (COPIAS / ".gitignore").exists():
        (COPIAS / ".gitignore").write_text("*\n", encoding="utf-8")
    return COPIAS / ident(ROOT)


def copia_automatica(rel, raw, forzar=False):
    """-> si hay copia. Un fallo aqui nunca debe impedir guardar."""
    try:
        historial.copiar(copias_proyecto(), rel, raw, forzar,
                         cada=ajuste("historial_cada"), recientes=ajuste("historial_copias"))
        return True
    except (OSError, ValueError):
        return False


# Copias de lo que se va a descartar (conflictos, recargas, conversiones). Git las ignora.
RESPALDOS = HERE / ".respaldos"
MAX_RESPALDOS = 200


def respaldar(rel, data):
    """Guarda una copia de data y poda las mas antiguas. -> nombre del fichero."""
    RESPALDOS.mkdir(exist_ok=True)
    ign = RESPALDOS / ".gitignore"
    if not ign.exists():
        ign.write_text("*\n", encoding="utf-8")
    base = time.strftime("%Y%m%d-%H%M%S") + f"-{time.time_ns() % 10**9:09d}"
    otro = ROOT.name + "__" if ABIERTO and ROOT != APP else ""
    nombre = base + "_" + otro + rel.replace("/", "__")
    write_atomic(RESPALDOS / nombre, data)
    copias = sorted(f for f in RESPALDOS.iterdir() if f.is_file() and not f.name.startswith("."))
    for f in copias[:-MAX_RESPALDOS]:
        try:
            f.unlink()
        except OSError:
            pass
    return nombre


def diferencias(disco, editor, limite=400):
    """Diff unificado disco -> editor, recortado; None si es demasiado grande para calcularlo."""
    a, b = disco.split("\n"), editor.split("\n")
    if len(a) + len(b) > 20000:
        return None
    d = list(difflib.unified_diff(a, b, "en disco", "en el editor", lineterm="", n=1))
    return "\n".join(d[:limite]) + ("\n… (recortado)" if len(d) > limite else "")


def mtime_of(path):
    return path.stat().st_mtime


# ------------------------------------------------------------ recuentos
# el grupo 1 son las direcciones: dentro de \\url{...%20...} el % no es un comentario
RE_COMENT = re.compile(r"(\\(?:url|nolinkurl|path|href)\s*\{[^{}\n]*\})|(?<!\\)%.*$", re.M)
RE_TODO = re.compile(r"\\(?:todo|TODO)\b")
RE_QUITAR = [
    re.compile(r"\\(?:todo|TODO)\b(?:\[[^\]]*\])?(?:\{(?:[^{}]|\{[^{}]*\})*\})?"),
    re.compile(r"\\label\{[^}]*\}"),
    re.compile(r"\\(?:ref|cref|Cref|eqref)\*?\{[^}]*\}"),
    re.compile(r"\\[A-Za-z]*cite[A-Za-z]*\*?(?:\[[^\]]*\]){0,2}\{[^}]*\}"),
    re.compile(r"\\(?:input|include)\{[^}]*\}"),
    re.compile(r"\\includegraphics\*?(?:\[[^\]]*\])?\{[^}]*\}"),
    re.compile(r"\\(?:begin|end)\{[^}]*\}"),
]
RE_CMD = re.compile(r"\\[A-Za-z@]+\*?")
RE_SIMB = re.compile(r"[{}\[\]$&~^_]")
RE_PAL = re.compile(r"[^\W\d_][\w'’-]*")


def strip_comments(t):
    return RE_COMENT.sub(lambda m: m.group(1) or "", t)


def contar(texto):
    """-> (palabras, todos) de un texto LaTeX."""
    t = strip_comments(texto)
    todos = len(RE_TODO.findall(t))
    for r in RE_QUITAR:
        t = r.sub(" ", t)
    t = RE_CMD.sub(" ", t)
    t = RE_SIMB.sub(" ", t)
    return len(RE_PAL.findall(t)), todos


def es_tesis():
    """Proyecto con la estructura de la tesis: capitulos/, frontmatter/, figuras/capNN/..."""
    return (ROOT / "capitulos").is_dir()


def ident(ruta):
    return sha(str(ruta).lower().encode("utf-8"))[:12]


def fuentes(*exts):
    """Ficheros del proyecto con esas extensiones, sin build/ ni carpetas ocultas -> [(rel, Path)]."""
    res = []
    for ext in exts:
        for f in ROOT.rglob("*" + ext):
            partes = f.relative_to(ROOT).parts
            if partes[0] not in EXCL_TEX and not any(x.startswith(".") for x in partes):
                res.append(("/".join(partes), f))
    return sorted(res, key=lambda x: (x[0].count("/") > 0, x[0].lower()))


# main.tex y el preambulo: se pueden editar pero no cuentan palabras ni se renombran
GRUPO_ESTRUCTURA = "estructura"
ESTRUCTURA = tuple((GRUPO_ESTRUCTURA, rel) for rel in ("main.tex", "config/preambulo.tex", "config/macros.tex"))


def lista_ficheros():
    if not es_tesis():
        return [(rel.rpartition("/")[0] or "documento", f) for rel, f in fuentes(".tex", ".bib")]
    res = []
    for grupo in ("capitulos", "frontmatter", "apendices"):
        d = ROOT / grupo
        if d.is_dir():
            res += [(grupo, f) for f in sorted(d.glob("*.tex"))]
    for grupo, rel in (("config", "config/metadata.tex"), ("bib", "bib/tesis.bib"),
                       ("glosario", "glosario/siglas.tex")) + ESTRUCTURA:
        f = ROOT / rel
        if f.is_file():
            res.append((grupo, f))
    return res


def api_tree():
    files = []
    for grupo, f in lista_ficheros():
        words = todos = None
        if f.suffix == ".tex" and grupo != GRUPO_ESTRUCTURA:
            try:
                words, todos = contar(decode(f.read_bytes()))
            except OSError:
                pass
        files.append({"path": rel_of(f), "grupo": grupo, "words": words, "todos": todos,
                      "renombrable": renombrable(rel_of(f))})
    return {"files": files, "raiz": ident(ROOT), "nombre": ROOT.name, "tesis": es_tesis(), "principal": PRINCIPAL}


RE_LABEL = re.compile(r"\\label\s*\{([^}]+)\}")


def _grupo(t, i):
    """Lee un grupo {..} balanceado desde t[i] (tras espacios). -> (contenido, siguiente) o (None, i)."""
    n = len(t)
    while i < n and t[i] in " \t\n":
        i += 1
    if i >= n or t[i] != "{":
        return None, i
    nivel, j = 0, i
    while j < n:
        c = t[j]
        if c == "\\":
            j += 2
            continue
        if c == "{":
            nivel += 1
        elif c == "}":
            nivel -= 1
            if nivel == 0:
                return t[i + 1:j], j + 1
        j += 1
    return None, i


def _opcional(t, i):
    """Salta espacios y un [..] opcional. -> (contenido o None, siguiente)."""
    n = len(t)
    while i < n and t[i] in " \t\n":
        i += 1
    if i < n and t[i] == "[":
        j = t.find("]", i)
        if j != -1:
            return t[i + 1:j], j + 1
    return None, i


RE_NEWCMD = re.compile(
    r"\\(?:re)?newcommand\*?\s*(?:\{\s*(\\[A-Za-z@]+)\s*\}|(\\[A-Za-z@]+))")
RE_NEWDOC = re.compile(
    r"\\(?:New|Renew|Provide|Declare)DocumentCommand\s*(?:\{\s*(\\[A-Za-z@]+)\s*\}|(\\[A-Za-z@]+))")
RE_NEWACR = re.compile(r"\\newacronym\b")
RE_NEWGLS = re.compile(r"\\newglossaryentry\b")


def extraer_macros(texto):
    """Macros definidas en un .tex -> [{"nombre": "\\foo", "nargs": n}] ordenadas, sin duplicados."""
    t = strip_comments(texto)
    res = {}
    for m in RE_NEWCMD.finditer(t):
        nombre = m.group(1) or m.group(2)
        arg, _ = _opcional(t, m.end())
        res[nombre] = int(arg) if arg and arg.strip().isdigit() else 0
    for m in RE_NEWDOC.finditer(t):
        nombre = m.group(1) or m.group(2)
        spec, _ = _grupo(t, m.end())
        # Aproximacion: cada 'm' (fuera de llaves de valores por defecto) es obligatorio
        sin_llaves = re.sub(r"\{[^{}]*\}", "", spec or "")
        res[nombre] = sin_llaves.count("m")
    return [{"nombre": k, "nargs": v} for k, v in sorted(res.items(), key=lambda kv: kv[0].lower())]


def extraer_siglas(texto):
    """Siglas/entradas de glosario -> [{"clave","corta","larga"}]."""
    t = strip_comments(texto)
    res = []
    for m in RE_NEWACR.finditer(t):
        _, i = _opcional(t, m.end())
        clave, i = _grupo(t, i)
        corta, i = _grupo(t, i)
        larga, i = _grupo(t, i)
        if clave is not None and corta is not None:
            res.append({"clave": clave.strip(), "corta": corta.strip(),
                        "larga": (larga or "").strip()})
    for m in RE_NEWGLS.finditer(t):
        clave, i = _grupo(t, m.end())
        cuerpo, i = _grupo(t, i)
        if clave is None:
            continue
        nm = re.search(r"\bname\s*=\s*(?:\{((?:[^{}]|\{[^{}]*\})*)\}|([^,}]+))", cuerpo or "")
        ds = re.search(r"\bdescription\s*=\s*(?:\{((?:[^{}]|\{[^{}]*\})*)\}|([^,}]+))", cuerpo or "")
        corta = ((nm.group(1) or nm.group(2)) if nm else clave).strip()
        larga = ((ds.group(1) or ds.group(2)) if ds else "").strip()
        res.append({"clave": clave.strip(), "corta": corta, "larga": larga})
    vistos, out = set(), []
    for r in res:
        if r["clave"] not in vistos:
            vistos.add(r["clave"])
            out.append(r)
    return sorted(out, key=lambda r: r["clave"].lower())


def _leer(rel):
    f = ROOT / rel
    try:
        return decode(f.read_bytes()) if f.is_file() else ""
    except OSError:
        return ""


RE_BIBITEM = re.compile(r"\\bibitem(?:\s*\[[^\]]*\])?\s*\{([^}]*)\}")
RE_ENTRADA = re.compile(r"^\s*@(\w+)\s*[{(]\s*([^,\s]+)\s*,", re.M)
RE_CAMPO = re.compile(r",\s*(author|editor|title|year|date)\s*=\s*", re.I)
RE_VALOR = re.compile(r'"((?:[^"{}]|\{[^{}]*\})*)"|([^,\s}]*)')


def _apellido(autor):
    return autor.split(",")[0].strip() if "," in autor else autor.split(" ")[-1]


def describir_citas(texto):
    """{clave: 'Autor et al. (2024). Título'}, para elegir una cita sin recordar la clave."""
    res, ms = {}, list(RE_ENTRADA.finditer(texto))
    for m, sig in zip(ms, [*ms[1:], None]):
        cuerpo = texto[m.end() - 1:sig.start() if sig else len(texto)]
        campos = {}
        for c in RE_CAMPO.finditer(cuerpo):
            if cuerpo[c.end():c.end() + 1] == "{":
                v = _grupo(cuerpo, c.end())[0] or ""
            else:
                x = RE_VALOR.match(cuerpo, c.end())
                v = x.group(1) or x.group(2) or ""
            campos.setdefault(c.group(1).lower(), " ".join(re.sub(r"\\[A-Za-z]+\s*|\\.|[{}]", "", v).split()))
        autores = re.split(r"\s+and\s+", campos.get("author") or campos.get("editor") or "")
        quien = _apellido(autores[0])
        if len(autores) == 2:
            quien += " y " + _apellido(autores[1])
        elif len(autores) > 2:
            quien += " et al."
        anio = re.search(r"\d{4}", campos.get("year") or campos.get("date") or "")
        quien = (quien + (f" ({anio.group()})" if anio else "")).strip()
        res[m.group(2)] = ". ".join(x for x in (quien, campos.get("title", "")) if x)[:160]
    return res


RE_ETIQUETA = re.compile(
    r"\\(?:begin\{(?P<abre>[^}]+)\}|(?P<cierra>end)\{[^}]+\}|label\s*\{(?P<clave>[^}]*)\}|(?P<pie>caption)\*?(?![A-Za-z])"
    r"|(?:part|chapter|(?:sub){0,2}section|(?:sub)?paragraph)\*?(?![A-Za-z]))")


def _llano(v):
    """Texto de un pie o de un titulo, sin ordenes de LaTeX."""
    for r in RE_QUITAR:
        v = r.sub(" ", v)
    v = re.sub(r"\\[A-Za-z]+\s*|\\['`^\"]|[{}]", "", v)
    return " ".join(re.sub(r"\\[^%&#_$]|~|\\", " ", re.sub(r"\\([%&#_$])", r"\1", v)).split())[:160]


def describir_etiquetas(texto):
    """{etiqueta: pie de su figura o tabla, o titulo de su seccion}; vacio en ecuaciones, listas, etc."""
    t, res, titulo, pila = strip_comments(texto), {}, "", []   # pila: [pie o titulo, etiquetas que lo esperan] de cada entorno
    for m in RE_ETIQUETA.finditer(t):
        if m["abre"]:
            if m["abre"] != "document":
                pila.append(["", []])
        elif m["cierra"]:
            if pila:
                pila.pop()
        elif m["clave"] is not None:
            clave = m["clave"].strip()   # como check_refs.py: sin espacios y sin las claves de macros (#)
            if not clave or "#" in clave:
                continue
            res[clave] = pila[-1][0] if pila else titulo
            if pila and not pila[-1][0]:
                pila[-1][1].append(clave)
        else:
            v = _llano(_grupo(t, _opcional(t, m.end())[1])[0] or "")
            if not pila:
                titulo = titulo if m["pie"] else v
            else:
                pila[-1][0] = v
                res.update(dict.fromkeys(pila[-1][1], v))
                pila[-1][1].clear()
    return res


MAX_FICHEROS_REF = 5000   # tope de ficheros que se ofrecen al completar rutas
EXT_GRAFICO = {".pdf", ".png", ".jpg", ".jpeg"}


def ficheros_referenciables():
    """Rutas (desde la raiz, sin extension) para completar \\includegraphics{ y \\input{.
    Solo salen ficheros reales dentro del proyecto: sin build/, tools/, carpetas ocultas ni enlaces que salgan."""
    excl = {x.lower() for x in EXCL_TEX}
    graficos, tex, n = set(), set(), 0
    for base, dirs, nombres in os.walk(ROOT):
        enlace = lambda d: os.path.islink(os.path.join(base, d)) or os.path.isjunction(os.path.join(base, d))
        # se poda antes de entrar: ni build/ ni tools/ (da igual la caja), ni carpetas ocultas, ni enlaces
        dirs[:] = [d for d in dirs if not d.startswith(".") and not (base == str(ROOT) and d.lower() in excl) and not enlace(d)]
        for nombre in nombres:
            ext = os.path.splitext(nombre)[1].lower()
            if nombre.startswith(".") or ext not in EXT_GRAFICO | {".tex"} or os.path.islink(os.path.join(base, nombre)):
                continue
            n += 1
            if n > MAX_FICHEROS_REF:
                break
            rel = Path(base, nombre).relative_to(ROOT).as_posix()[:-len(ext)]
            if ext == ".tex":
                if rel != PRINCIPAL[:-4]:
                    tex.add(rel)
            else:
                graficos.add(rel)
        if n > MAX_FICHEROS_REF:
            break
    return {"graficos": sorted(graficos, key=str.lower), "tex": sorted(tex, key=str.lower)}


_bibs_cache = {"raiz": None, "t": 0.0, "lista": []}
VIGENCIA_LISTA_BIB = 30   # s que se recuerda la lista de .bib de un proyecto que no es la tesis


def bibs_proyecto(fresco=True):
    """Los .bib que se ofrecen al citar: bib/tesis.bib en la tesis, todos los del proyecto en los demas.
    fresco=False reutiliza hasta 30 s la lista del recorrido anterior (un recorrido de todo el proyecto cada 10 s
    es mucho); un recorrido fresco actualiza esa lista. Se descarta al cambiar de proyecto."""
    if es_tesis():
        return [ROOT / "bib" / "tesis.bib"]
    c = _bibs_cache
    if not fresco and c["raiz"] == ROOT and time.monotonic() - c["t"] < VIGENCIA_LISTA_BIB:
        return c["lista"]
    lista = [f for _, f in fuentes(".bib")]
    c.update(raiz=ROOT, t=time.monotonic(), lista=lista)
    return lista


def bib_firma(fresco=False):
    """Huella barata de los .bib de api_completions (ruta, mtime_ns, tamano): cambia si otro programa (Zotero)
    los reescribe. -> cadena; vacia si no hay ninguno."""
    datos = []
    for bib in bibs_proyecto(fresco):
        try:
            st = bib.stat()
        except OSError:
            continue
        if bib.is_file():
            datos.append([bib.relative_to(ROOT).as_posix(), st.st_mtime_ns, st.st_size])
    return sha(json.dumps(datos).encode("utf-8"))[:16] if datos else ""


def api_bib_firma():
    return {"firma": bib_firma()}


def api_completions():
    cites, info = [], {}
    tesis = es_tesis()
    firma = bib_firma(fresco=True)   # antes de leer: si el .bib cambia mientras se lee, la siguiente consulta lo vera
    for bib in (b for b in bibs_proyecto(fresco=False) if b.is_file()):
        texto = decode(bib.read_bytes())
        info.update(describir_citas(texto))
        for tipo, clave in RE_ENTRADA.findall(texto):
            if tipo.lower() not in ("comment", "string", "preamble"):
                cites.append(clave)
    bibitems = set()   # \\bibitem de cualquier .tex: bibliografia escrita a mano
    labels, donde = {}, {}   # donde: etiqueta -> ficheros (ruta relativa, con /) que la definen
    excl = {"build", "tools", ".git"}
    for f in ROOT.rglob("*.tex"):
        rel = f.relative_to(ROOT).parts
        if rel[0] in excl:
            continue
        try:
            texto = decode(f.read_bytes())
            for k, v in describir_etiquetas(texto).items():
                labels[k] = v or labels.get(k, "")
                donde.setdefault(k, []).append("/".join(rel))
            bibitems.update(k for k in (m.strip() for m in RE_BIBITEM.findall(strip_comments(texto))) if k and "#" not in k)
        except OSError:
            pass
    todo = "" if tesis else "\n".join(_leer(rel) for rel, _ in fuentes(".tex"))
    return {"bib_firma": firma, "cites": sorted(set(cites)), "citas_info": {c: info.get(c, "") for c in cites}, "labels": sorted(labels),
            "labels_info": labels, "labels_donde": {k: sorted(v) for k, v in donde.items()}, "bibitems": sorted(bibitems), "ficheros": ficheros_referenciables(),
            "macros": extraer_macros(_leer("config/macros.tex") if tesis else todo),
            "siglas": extraer_siglas(_leer("glosario/siglas.tex") if tesis else todo)}


# ------------------------------------------------------------ busqueda, todos, palabras
MAX_BUSQUEDA = 500
MAX_SEG_RE = 3            # incluye arrancar el proceso
MAX_LINEA = 200
MAX_TROZO, ANTES_TROZO = 120, 40   # trozo de linea que se envia de cada resultado de la busqueda
EXCL_TEX = {"build", "tools", ".git"}


def tex_proyecto():
    """Todos los .tex del proyecto (mismos excluidos que api_completions) -> [(rel, Path)] ordenado."""
    res = []
    for f in ROOT.rglob("*.tex"):
        rel = f.relative_to(ROOT).parts
        if rel[0] in EXCL_TEX:
            continue
        res.append((f.relative_to(ROOT).as_posix(), f))
    return sorted(res, key=lambda x: x[0].lower())


def api_definicion(q):
    """Donde se define una etiqueta o una cita, o que fichero es el de un \\input. -> {fichero, linea, col}."""
    tipo, clave = (q.get(k, [""])[0].strip() for k in ("tipo", "clave"))
    if not clave or tipo not in ("etiqueta", "cita", "fichero"):
        raise ApiError(400, "falta el tipo o la clave")
    if tipo == "fichero":
        full = next((f for f in (safe_rel(clave + ".tex"), safe_rel(clave)) if f.is_file()), None)
        if not full:
            raise ApiError(404, f"No se encuentra el fichero {clave}")
        if full.suffix.lower() != ".tex":
            raise ApiError(400, f"{clave} no es un fichero .tex: no se puede abrir aquí")
        return {"fichero": rel_of(full), "linea": 0, "col": 0}
    if tipo == "cita":
        rx, ficheros = RE_ENTRADA, sorted(fuentes(".bib"), key=lambda x: x[0] != "bib/tesis.bib")
    else:
        rx, ficheros = RE_LABEL, tex_proyecto()
    for rel, f in ficheros:
        try:
            t = decode(f.read_bytes())
        except OSError:
            continue
        t = t if tipo == "cita" else _enmascarar_comentarios(t)
        for m in rx.finditer(t):
            if m.group(m.lastindex).strip() == clave:
                i = m.start() + len(m.group()) - len(m.group().lstrip())   # RE_ENTRADA empieza en las lineas vacias
                return {"fichero": rel, "linea": t.count("\n", 0, i) + 1, "col": i - t.rfind("\n", 0, i)}
    raise ApiError(404, f"La cita '{clave}' no está en el .bib" if tipo == "cita" else f"No hay ningún \\label{{{clave}}}")


def buscar_en_texto(texto, patron, rel, res, limite=MAX_BUSQUEDA, partes=None):
    """Anade a res los resultados {fichero, linea, col, len, texto, desde, recortado} de un texto. Col 1-based;
    texto es el trozo de la linea que empieza en «desde» (0-based).
    partes (de reemplazar.plantilla): cada resultado lleva ademas «nuevo», lo que quedaria tras reemplazarlo."""
    for n, linea in enumerate(texto.split("\n"), 1):
        for m in patron.finditer(linea):
            if m.end() == m.start():
                continue
            desde = max(0, m.start() - ANTES_TROZO) if len(linea) > MAX_TROZO else 0
            res.append({"fichero": rel, "linea": n, "col": m.start() + 1, "len": m.end() - m.start(),
                        "texto": linea[desde:desde + MAX_TROZO], "desde": desde,
                        "recortado": desde + MAX_TROZO < len(linea)})
            if partes is not None:
                res[-1]["nuevo"] = reemplazar.expandir(partes, m)[:MAX_NUEVO]
            if len(res) >= limite:
                return True
    return False


def api_search(q):
    texto = q.get("q", [""])[0]
    if not texto:
        raise ApiError(400, "consulta vacia")
    es_re = q.get("re", ["0"])[0] == "1"
    mayus = q.get("mayus", ["0"])[0] == "1"
    try:
        patron = re.compile(texto if es_re else re.escape(texto), 0 if mayus else re.I)
    except re.error as e:
        raise ApiError(400, f"expresion regular no valida: {e}")
    por = q.get("por", [None])[0]   # con «por», cada resultado incluye «nuevo» para la vista previa del reemplazo
    try:
        partes = None if por is None else reemplazar.plantilla(por, es_re, patron.groups)
    except ValueError as e:
        raise ApiError(400, str(e))
    if es_re:   # una expresion costosa no se puede interrumpir dentro de este proceso
        datos = {"patron": texto, "flags": int(patron.flags), "por": por,
                 "ficheros": [[r, str(x)] for r, x in tex_proyecto()]}
        rc, out, err = run_proc([sys.executable, str(HERE / "buscar_re.py")], MAX_SEG_RE, input=json.dumps(datos),
                                vincular=True)
        if rc != 0:
            raise ApiError(400, "La expresión regular tarda demasiado. Prueba con una más sencilla." if "TIMEOUT" in err
                           else "La búsqueda falló: " + err.strip()[-300:])
        return json.loads(out)
    res = []
    for rel, f in tex_proyecto():
        try:
            t = decode(f.read_bytes())
        except OSError:
            continue
        if buscar_en_texto(t, patron, rel, res, partes=None if por is None else [por]):
            break
    return res


# ------------------------------------------------------------ reemplazar en el proyecto
MAX_NUEVO = 200   # largo del texto nuevo que se muestra en la vista previa
DESHACER_BIN = re.compile(r"[0-9a-f]{1,32}_\d{1,4}\.bin")


def carpeta_deshacer():
    """Del ultimo reemplazo de este proyecto: ultimo.json y los bytes de antes. Junto a las copias automaticas."""
    return copias_proyecto() / ".reemplazo"


def leer_deshacer():
    try:
        r = json.loads((carpeta_deshacer() / "ultimo.json").read_text(encoding="utf-8"))
        return r if isinstance(r, dict) and isinstance(r.get("id"), str) and isinstance(r.get("ficheros"), list) else None
    except (OSError, ValueError):
        return None


def limpiar_deshacer(conservar=()):
    """Borra de la carpeta de deshacer lo que no se conserva: solo ultimo.json y los .bin que crea este codigo."""
    d = carpeta_deshacer()
    if not d.is_dir():
        return
    for f in d.iterdir():
        if f.is_file() and f.name not in conservar and (f.name == "ultimo.json" or DESHACER_BIN.fullmatch(f.name)):
            try:
                f.unlink()
            except OSError:
                pass


def guardar_deshacer(ident, ficheros, tipo="reemplazo"):
    """El registro sustituye al de la operacion anterior, cuyos .bin se borran: reemplazar y renombrar claves
    comparten un unico deshacer. tipo: 'reemplazo' o 'renombrar'. Los .bin ya estan escritos."""
    write_atomic(carpeta_deshacer() / "ultimo.json",
                 json.dumps({"id": ident, "tipo": tipo, "ficheros": ficheros}).encode("utf-8"))
    limpiar_deshacer({"ultimo.json", *(f["antes"] for f in ficheros)})


def _calcular_reemplazos(patron, es_re, por, tareas):
    """-> {k: texto nuevo o None}. Con regex, en un proceso con limite de tiempo."""
    if not es_re:
        return dict(reemplazar.resolver(patron, [por], tareas))
    datos = {"patron": patron.pattern, "flags": int(patron.flags), "por": por, "tareas": tareas}
    rc, out, err = run_proc([sys.executable, str(HERE / "reemplazar_re.py")], MAX_SEG_RE, input=json.dumps(datos),
                            vincular=True)
    if rc != 0:
        raise ApiError(400, "La expresión regular tarda demasiado. Prueba con una más sencilla." if "TIMEOUT" in err
                       else "El reemplazo falló: " + err.strip()[-300:])
    return dict(json.loads(out))


def _entero(x):
    return isinstance(x, int) and not isinstance(x, bool) and x >= 1


def api_reemplazar(b):
    """Cambia las coincidencias elegidas, tras comprobar que siguen donde las vio la busqueda."""
    texto, por, items = b.get("q"), b.get("por"), b.get("items")
    if not isinstance(texto, str) or not texto:
        raise ApiError(400, "consulta vacia")
    if not isinstance(por, str):
        raise ApiError(400, "falta el texto de reemplazo")
    if not isinstance(items, list) or not items:
        raise ApiError(400, "no hay nada que reemplazar")
    if len(items) > MAX_BUSQUEDA:
        raise ApiError(400, f"Demasiadas coincidencias (máximo {MAX_BUSQUEDA}). Afina la búsqueda.")
    es_re = b.get("re") is True
    por = por.replace("\r\n", "\n")
    try:
        patron = re.compile(texto if es_re else re.escape(texto), 0 if b.get("mayus") is True else re.I)
        reemplazar.plantilla(por, es_re, patron.groups)
    except re.error as e:
        raise ApiError(400, f"expresion regular no valida: {e}")
    except ValueError as e:
        raise ApiError(400, str(e))
    permitidos = {r.lower(): r for r, _ in tex_proyecto()}
    por_fichero = {}
    for it in items:
        if not (isinstance(it, dict) and isinstance(it.get("fichero"), str) and isinstance(it.get("texto_coincidencia"), str)
                and it["texto_coincidencia"] and all(_entero(it.get(k)) for k in ("linea", "col", "len"))):
            raise ApiError(400, "coincidencia no válida")
        rel = rel_of(safe_rel(it["fichero"]))
        if rel.lower() not in permitidos:
            raise ApiError(400, f"{it['fichero']} no es un fichero .tex del proyecto")
        por_fichero.setdefault(permitidos[rel.lower()], []).append(dict(it, fichero=permitidos[rel.lower()]))
    return con_ficheros(_reemplazar, patron, es_re, por, por_fichero)


def _saltar(saltados, it, motivo):
    saltados.append({"fichero": it["fichero"], "linea": it["linea"], "motivo": motivo})


def _reemplazar(patron, es_re, por, por_fichero):
    saltados, tareas, leidos, k = [], [], {}, 0
    saltar = lambda it, motivo: _saltar(saltados, it, motivo)   # noqa: E731
    for rel, its in por_fichero.items():
        try:
            raw = safe_rel(rel).read_bytes()
            raw.decode("utf-8")
        except OSError:
            for it in its:
                saltar(it, "no se pudo leer el fichero")
            continue
        except UnicodeDecodeError:
            for it in its:
                saltar(it, "no está en UTF-8: ábrelo en el editor y conviértelo antes")
            continue
        lineas, vistos, validos = decode(raw).split("\n"), set(), []
        for it in sorted(its, key=lambda x: (x["linea"], x["col"])):
            if (it["linea"], it["col"]) in vistos:
                continue   # repetida
            vistos.add((it["linea"], it["col"]))
            a = it["col"] - 1
            if it["linea"] > len(lineas) or len(it["texto_coincidencia"]) != it["len"] \
                    or lineas[it["linea"] - 1][a:a + it["len"]] != it["texto_coincidencia"]:
                saltar(it, "cambió desde la búsqueda")
                continue
            validos.append((k, it))
            tareas.append({"k": k, "linea": lineas[it["linea"] - 1], "col": it["col"], "len": it["len"]})
            k += 1
        leidos[rel] = (raw, lineas, validos)
    nuevos = _calcular_reemplazos(patron, es_re, por, tareas) if tareas else {}
    return _escribir_ediciones({rel: (raw, lineas, [(it, nuevos.get(kk)) for kk, it in validos])
                                for rel, (raw, lineas, validos) in leidos.items()}, saltados, "reemplazo")


def _escribir_ediciones(leidos, saltados, tipo, motivo_cambio="cambió desde la búsqueda"):
    """Nucleo de escritura de reemplazar y renombrar claves. Hay que tener FILE_LOCK.
    leidos: {rel: (bytes leidos, lineas del texto decodificado, [(ed, nuevo)])}; cada ed tiene fichero, linea, col
    (1-based) y len, y nuevo es el texto que ocupa su lugar (None: ya no vale). Todo lo que se ha comprobado antes
    de llamar. Aqui se vuelve a leer el disco justo antes de escribir, se copia el fichero al historial, se guardan
    los bytes de antes para deshacer y se escribe con el BOM y los finales de linea que tenia. Si algo falla a mitad,
    lo ya escrito queda registrado para deshacer. -> {ok, cambiados, saltados, deshacer_id}"""
    saltar = lambda it, motivo: _saltar(saltados, it, motivo)   # noqa: E731
    ident = format(time.time_ns(), "x")
    cambiados, registro = [], []
    try:
        for rel, (raw, lineas, validos) in leidos.items():
            n, izq, aplicados = 0, {}, []   # izq: linea -> donde empieza lo ya cambiado; se va de derecha a izquierda
            for it, nuevo in sorted(validos, key=lambda x: (x[0]["linea"], -x[0]["col"])):
                a = it["col"] - 1
                if nuevo is None:
                    saltar(it, motivo_cambio)
                elif a + it["len"] > izq.get(it["linea"], 1 << 60):
                    saltar(it, "se solapa con otra coincidencia")
                else:
                    i = it["linea"] - 1
                    lineas[i] = lineas[i][:a] + nuevo + lineas[i][a + it["len"]:]
                    izq[it["linea"]] = a
                    aplicados.append(it)
                    n += 1
            if not n:
                continue
            data = codificar("\n".join(lineas), raw)
            if data == raw:   # p. ej. reemplazar algo por lo mismo
                cambiados.append({"fichero": rel, "n": n})
                continue
            try:
                actual = safe_rel(rel).read_bytes()
            except OSError:
                actual = None
            if actual != raw:   # alguien lo ha tocado mientras se calculaba: no se pisa
                for it in aplicados:
                    saltar(it, motivo_cambio)
                continue
            nombre = f"{ident}_{len(registro)}.bin"
            try:
                # antes de tocar el fichero: copia en el historial y los bytes de antes para deshacer
                historial.copiar(copias_proyecto(), rel, raw, True,
                                 cada=ajuste("historial_cada"), recientes=ajuste("historial_copias"))
                carpeta_deshacer().mkdir(parents=True, exist_ok=True)
                write_atomic(carpeta_deshacer() / nombre, raw)
                write_atomic(safe_rel(rel), data)
            except (OSError, ValueError) as e:
                for it in aplicados:
                    saltar(it, f"no se pudo guardar: {e}")
                continue
            registro.append({"fichero": rel, "antes": nombre, "despues": sha(data)})
            cambiados.append({"fichero": rel, "n": n})
    finally:   # aunque algo falle a mitad, lo ya reemplazado se puede deshacer
        try:
            if registro:
                guardar_deshacer(ident, registro, tipo)
            else:
                ident = None
                previo = leer_deshacer()
                limpiar_deshacer({"ultimo.json", *(f.get("antes") for f in (previo or {}).get("ficheros", []))})
        except OSError:
            ident = None   # reemplazado, pero sin poder deshacerlo desde aqui: quedan las copias del historial
    return {"ok": True, "cambiados": cambiados, "saltados": saltados, "deshacer_id": ident, "tipo": tipo}


def api_reemplazar_deshacer(b):
    ident = b.get("deshacer_id")
    if not isinstance(ident, str) or not ident:
        raise ApiError(400, "falta deshacer_id")
    return con_ficheros(_deshacer, ident)


def _deshacer(ident):
    """Devuelve cada fichero a como estaba, solo si sigue como lo dejo el reemplazo o el renombrado."""
    reg = leer_deshacer()
    if not reg or reg["id"] != ident:
        raise ApiError(404, "Ya no se puede deshacer esa operación.")
    tipo = reg.get("tipo") if reg.get("tipo") in ("reemplazo", "renombrar") else "reemplazo"
    despues = "renombrado" if tipo == "renombrar" else "reemplazo"
    restaurados, saltados, pendientes = [], [], []
    for f in reg["ficheros"]:
        try:
            rel, antes = f["fichero"], f["antes"]
            if not DESHACER_BIN.fullmatch(antes):
                raise ValueError
            full = safe_rel(rel)
            if full.suffix.lower() != ".tex":
                raise ValueError
        except (KeyError, TypeError, ValueError, ApiError):
            continue   # registro estropeado: no se toca nada fuera de lo previsto
        try:
            actual = full.read_bytes()
        except FileNotFoundError:
            saltados.append({"fichero": rel, "motivo": "ya no existe"})
            continue
        except OSError as e:   # puede ser pasajero (otro programa lo tiene abierto): se podra reintentar
            saltados.append({"fichero": rel, "motivo": f"no se pudo restaurar: {e}"})
            pendientes.append(f)
            continue
        if sha(actual) != f.get("despues"):
            saltados.append({"fichero": rel, "motivo": f"modificado después del {despues}"})
            continue
        try:
            previo = (carpeta_deshacer() / antes).read_bytes()
            historial.copiar(copias_proyecto(), rel, actual, True,
                             cada=ajuste("historial_cada"), recientes=ajuste("historial_copias"))
            write_atomic(full, previo)
        except (OSError, ValueError) as e:
            saltados.append({"fichero": rel, "motivo": f"no se pudo restaurar: {e}"})
            pendientes.append(f)
            continue
        restaurados.append({"fichero": rel})
    if pendientes:   # solo se conserva lo que no se pudo restaurar por un fallo de lectura o escritura
        guardar_deshacer(reg["id"], pendientes, tipo)
    else:
        limpiar_deshacer()
    return {"ok": True, "restaurados": restaurados, "saltados": saltados, "pendientes": len(pendientes), "tipo": tipo}


# ------------------------------------------------------------ renombrar labels, citas y siglas
MAX_RENOMBRAR = 2000   # apariciones de una clave que se renombran de una vez
MSG_BIB = "La clave nueva no está en ningún .bib del proyecto: las citas quedarían sin entrada."
MSG_FUSION = ("La clave nueva ya existe en la bibliografía: renombrar fundiría dos referencias distintas "
              "en una (las citas de la clave actual pasarían a citar la otra).")
MAX_RESIDUALES = 50


def _datos_renombrar(b, con_nuevo):
    tipo, viejo, nuevo = b.get("tipo"), b.get("viejo"), b.get("nuevo")
    if con_nuevo is None:   # vista previa: sin nombre nuevo solo se listan las apariciones
        con_nuevo = isinstance(nuevo, str) and nuevo != ""
    msg = renombrar.validar(tipo, viejo, nuevo if con_nuevo else None)
    if not msg and con_nuevo and not isinstance(nuevo, str):
        msg = "falta el nombre nuevo"
    if msg:
        raise ApiError(400, msg)
    return tipo, viejo, nuevo if con_nuevo else None


def _claves_bib():
    """Claves que ve el proyecto para citar: las de sus .bib y los \\bibitem de los .tex (como check_refs)."""
    claves = set()
    for bib in (b for b in bibs_proyecto() if b.is_file()):
        try:
            texto = decode(bib.read_bytes())
        except OSError:
            continue
        claves.update(c for t, c in RE_ENTRADA.findall(texto) if t.lower() not in ("comment", "string", "preamble"))
    return claves


def _escanear_clave(tipo, viejo, nuevo, residuales=False):
    """Recorre los .tex del proyecto. -> (apariciones por fichero {rel: [..]}, ficheros que no son UTF-8,
    conflicto o None, avisos {aviso_bib, aviso_fusion}, usos no reconocidos). Una sola lectura de cada fichero,
    sin escribir nada. Con una cita nueva: aviso_bib si no esta en ningun .bib ni \\bibitem, y aviso_fusion si ya esta."""
    por_fichero, no_utf8, existe, bibitems, resid = {}, [], False, set(), []
    for rel, f in tex_proyecto():
        try:
            raw = f.read_bytes()
        except OSError:
            continue
        texto, utf8 = decode_editable(raw)
        aps = renombrar.apariciones(texto, tipo, viejo)
        if aps:
            lineas = texto.split("\n")
            for a in aps:   # el trozo de linea que se ve en la vista previa
                linea = lineas[a["linea"] - 1]
                desde = max(0, a["col"] - 1 - ANTES_TROZO) if len(linea) > MAX_TROZO else 0
                a.update(fichero=rel, texto=linea[desde:desde + MAX_TROZO], desde=desde, recortado=desde + MAX_TROZO < len(linea))
            por_fichero[rel] = aps
            if not utf8:
                no_utf8.append(rel)
        if residuales and len(resid) < MAX_RESIDUALES:
            lineas = texto.split("\n")
            for a in renombrar.residuales(texto, viejo, {(x["linea"], x["col"]) for x in aps}):
                linea = lineas[a["linea"] - 1]
                desde = max(0, a["col"] - 1 - ANTES_TROZO) if len(linea) > MAX_TROZO else 0
                resid.append({**a, "fichero": rel, "texto": linea[desde:desde + MAX_TROZO], "desde": desde,
                              "recortado": desde + MAX_TROZO < len(linea), "comentario": False})
        if nuevo is None:
            continue
        if tipo == "cita":
            bibitems.update(k for k in (m.strip() for m in RE_BIBITEM.findall(renombrar.separar(texto)[0])) if k and "#" not in k)
        else:
            existe = existe or nuevo in renombrar.definidas(texto, tipo)
    conflicto, avisos = None, {"aviso_bib": False, "aviso_fusion": False}
    if nuevo is not None and tipo == "cita":
        ya = nuevo in _claves_bib() | bibitems
        avisos = {"aviso_bib": not ya, "aviso_fusion": ya}
    elif nuevo is not None and existe:
        conflicto = (f"Ya existe un \\label{{{nuevo}}} en el proyecto." if tipo == "etiqueta"
                     else f"Ya existe una sigla llamada «{nuevo}».")
    return por_fichero, no_utf8, conflicto, avisos, resid[:MAX_RESIDUALES]


def api_renombrar_clave_previa(b):
    """Que cambiaria al renombrar una clave: cada aparicion con un trozo de su linea. No escribe nada."""
    tipo, viejo, nuevo = _datos_renombrar(b, None)
    por_fichero, no_utf8, conflicto, avisos, resid = _escanear_clave(tipo, viejo, nuevo, residuales=True)
    total = sum(len(v) for v in por_fichero.values())
    if total > MAX_RENOMBRAR:
        raise ApiError(400, f"Demasiadas apariciones ({total}; máximo {MAX_RENOMBRAR}).")
    aps = [a for lista in por_fichero.values() for a in lista]
    r = {"apariciones": aps, "ficheros": len(por_fichero), "no_utf8": no_utf8, "residuales": resid}
    if conflicto:
        r["conflicto"] = conflicto
    for k, v in avisos.items():
        if v:
            r[k] = True
    return r


def api_renombrar_clave(b):
    """Renombra la clave en todo el proyecto, tras comprobar cada aparicion contra lo que vio la vista previa."""
    tipo, viejo, nuevo = _datos_renombrar(b, True)
    esperado = b.get("esperado")
    if not isinstance(esperado, list) or not esperado:
        raise ApiError(400, "no hay nada que renombrar")
    if len(esperado) > MAX_RENOMBRAR:
        raise ApiError(400, f"Demasiadas apariciones (máximo {MAX_RENOMBRAR}).")
    permitidos = {r.lower(): r for r, _ in tex_proyecto()}
    por_fichero = {}
    for it in esperado:
        if not (isinstance(it, dict) and isinstance(it.get("fichero"), str) and all(_entero(it.get(k)) for k in ("linea", "col", "len"))
                and it["len"] == len(viejo)):
            raise ApiError(400, "aparición no válida")
        rel = rel_of(safe_rel(it["fichero"]))
        if rel.lower() not in permitidos:
            raise ApiError(400, f"{it['fichero']} no es un fichero .tex del proyecto")
        por_fichero.setdefault(permitidos[rel.lower()], []).append(
            {"fichero": permitidos[rel.lower()], "linea": it["linea"], "col": it["col"], "len": it["len"]})
    return con_ficheros(_renombrar_clave, tipo, viejo, nuevo, b.get("confirmar_sin_bib") is True,
                        b.get("confirmar_fusion") is True, por_fichero)


def _renombrar_clave(tipo, viejo, nuevo, sin_bib, fusion, esperado):
    por_fichero, no_utf8, conflicto, avisos, _ = _escanear_clave(tipo, viejo, nuevo)   # lo de ahora, no lo de la vista previa
    if conflicto:
        raise ApiError(409, conflicto)
    if no_utf8:   # un renombrado a medias deja referencias rotas: no se empieza
        raise ApiError(409, "No se ha cambiado nada: " + ", ".join(no_utf8) + " no está en UTF-8. "
                       "Ábrelo en el editor y conviértelo antes.")
    if avisos["aviso_bib"] and not sin_bib:
        raise ApiError(409, MSG_BIB + " Confirma que quieres renombrarla igualmente.")
    if avisos["aviso_fusion"] and not fusion:
        raise ApiError(409, MSG_FUSION + " Confirma que quieres fundirlas.")
    saltados, leidos = [], {}
    for rel in sorted(set(esperado) | set(por_fichero)):
        its, actuales = esperado.get(rel, []), {(a["linea"], a["col"]): a for a in por_fichero.get(rel, [])}
        try:
            raw = safe_rel(rel).read_bytes()
            raw.decode("utf-8")
        except (OSError, UnicodeDecodeError) as e:
            motivo = "no se pudo leer el fichero" if isinstance(e, OSError) else "no está en UTF-8: ábrelo en el editor y conviértelo antes"
            for it in its or [{"fichero": rel, "linea": a["linea"]} for a in actuales.values()]:
                _saltar(saltados, it, motivo)
            continue
        lineas, vistos, validos = decode(raw).split("\n"), set(), []
        for it in sorted(its, key=lambda x: (x["linea"], x["col"])):
            if (it["linea"], it["col"]) in vistos:
                continue   # repetida
            vistos.add((it["linea"], it["col"]))
            a = it["col"] - 1   # sobre las lineas que se van a escribir, no solo sobre lo que vio el escaneo
            if (it["linea"], it["col"]) in actuales and it["linea"] <= len(lineas) \
                    and lineas[it["linea"] - 1][a:a + len(viejo)] == viejo:
                validos.append((it, nuevo))
            else:
                _saltar(saltados, it, "cambió desde la vista previa")
        for (linea, col) in sorted(set(actuales) - vistos):
            _saltar(saltados, {"fichero": rel, "linea": linea}, "apareció después de la vista previa")
        if validos:
            leidos[rel] = (raw, lineas, validos)
    r = _escribir_ediciones(leidos, saltados, "renombrar", "cambió desde la vista previa")
    r["saltados"].sort(key=lambda s: (s["fichero"].lower(), s["linea"]))
    return r


RE_TODO_CMD = re.compile(r"\\(?:todo|TODO)\b")
RE_TODO_COM = re.compile(r"(?<!\\)%\s*(TODO|FIXME)\b(?:\(([^()\n]{0,40})\))?[:\s-]*(.*)$", re.I)
RE_TODO_AUTOR = re.compile(r"\s*author\s*=\s*(.*)$", re.I | re.S)


def _autor_de_opciones(opc):
    """Valor de author=.. entre las opciones de \\todo, solo en el nivel 0 de llaves (con o sin llaves). '' si no hay o esta vacio."""
    if not opc:
        return ""
    piezas, nivel, ini = [], 0, 0
    for k, c in enumerate(opc):
        if c == "{":
            nivel += 1
        elif c == "}":
            nivel -= 1
        elif c == "," and nivel <= 0:
            piezas.append(opc[ini:k])
            ini = k + 1
    piezas.append(opc[ini:])
    for p in piezas:
        m = RE_TODO_AUTOR.match(p)
        if m:
            valor = m.group(1).strip()
            cuerpo, _ = _grupo(valor, 0) if valor.startswith("{") else (None, 0)
            return " ".join((valor if cuerpo is None else cuerpo).split())
    return ""


def _enmascarar_comentarios(t):
    """Sustituye los comentarios por espacios (mismo largo): conserva lineas y posiciones."""
    return RE_COMENT.sub(lambda m: m.group(1) or " " * len(m.group(0)), t)


def _opcional_balanceado(t, i):
    """Salta espacios y un [..] opcional (admite llaves dentro). -> (contenido o None, siguiente)."""
    n = len(t)
    while i < n and t[i] in " \t\n":
        i += 1
    if i >= n or t[i] != "[":
        return None, i
    nivel, j = 0, i + 1
    while j < n:
        c = t[j]
        if c == "\\":
            j += 2
            continue
        if c == "{":
            nivel += 1
        elif c == "}":
            nivel -= 1
        elif c == "]" and nivel <= 0:
            return t[i + 1:j], j + 1
        j += 1
    return None, i


def extraer_todos(texto, rel=""):
    """\\todo[..]{..} (opciones y llaves anidadas) y % TODO / % FIXME -> [{fichero, linea, texto, inline, tipo, autor}]."""
    res = []
    limpio = _enmascarar_comentarios(texto)
    for m in RE_TODO_CMD.finditer(limpio):
        opc, i = _opcional_balanceado(limpio, m.end())
        cuerpo, _ = _grupo(limpio, i)
        if cuerpo is None:
            continue
        cuerpo = " ".join(cuerpo.split())
        if re.fullmatch(r"#\d", cuerpo):   # definicion de la macro, no un pendiente
            continue
        res.append({"fichero": rel, "linea": limpio.count("\n", 0, m.start()) + 1,
                    "texto": cuerpo[:MAX_LINEA], "inline": bool(opc and "inline" in opc),
                    "tipo": "todo", "autor": _autor_de_opciones(opc)[:MAX_LINEA]})
    for n, linea in enumerate(texto.split("\n"), 1):
        m = RE_TODO_COM.search(linea)
        if m:
            marca = m.group(1).upper()
            autor = " ".join((m.group(2) or "").split())
            resto = m.group(3).strip()
            res.append({"fichero": rel, "linea": n,
                        "texto": (resto if marca == "TODO" else f"FIXME: {resto}")[:MAX_LINEA],
                        "inline": False, "tipo": "comentario", "autor": autor[:MAX_LINEA]})
    return sorted(res, key=lambda r: r["linea"])


def api_todos():
    res = []
    for rel, f in tex_proyecto():
        try:
            res += extraer_todos(decode(f.read_bytes()), rel)
        except OSError:
            pass
    return res


def api_wordcount():
    total, n = 0, 0
    if es_tesis():
        grupos = [sorted((ROOT / g).glob("*.tex")) for g in ("capitulos", "apendices", "frontmatter")]
    else:
        grupos = [[f for _, f in fuentes(".tex")]]
    for grupo in grupos:
        for f in grupo:
            try:
                total += contar(decode(f.read_bytes()))[0]
                n += 1
            except OSError:
                pass
    return {"palabras": total, "ficheros": n}


def api_esquema_proyecto():
    """Esquema de todo el proyecto en orden de documento, con los \\input expandidos en su sitio (ver esquema.py)."""
    return esquema.proyecto(ROOT, PRINCIPAL)


# ------------------------------------------------------------ compilacion
BUILD_LOCK = threading.Lock()


class Compilacion:
    """Proceso de la compilacion en curso, para poder cancelarla."""
    proc = None
    cancelada = False
    lock = threading.Lock()

    @classmethod
    def empezar(cls):
        with cls.lock:
            cls.proc, cls.cancelada = None, False

    @classmethod
    def arrancada(cls, p):
        with cls.lock:
            cls.proc = p
            ya = cls.cancelada
        if ya:
            kill_tree(p)

    @classmethod
    def cancelar(cls):
        with cls.lock:
            cls.cancelada = True
            p = cls.proc
        if p:
            kill_tree(p)


def api_build_cancel():
    if not BUILD_LOCK.locked():
        return {"ok": False}
    Compilacion.cancelar()
    return {"ok": True}


def info_pdf():
    """Datos del PDF que muestra el visor: {fecha, paginas, solo} o None si no hay ninguno."""
    b = ROOT / "build"
    if (b / "ultimo_ok.pdf").is_file():
        try:
            return json.loads((b / "ultimo_ok.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"fecha": None, "paginas": None, "solo": None}
    if pdf_completo(b / "main.pdf"):
        return {"fecha": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(mtime_of(b / "main.pdf"))),
                "paginas": None, "solo": None}
    return None


def pdf_visible():
    """Ultimo PDF completo: nunca el que deja a medias una compilacion fallida."""
    b = ROOT / "build"
    if (b / "ultimo_ok.pdf").is_file():
        return b / "ultimo_ok.pdf"
    if pdf_completo(b / "main.pdf"):
        return b / "main.pdf"
    raise ApiError(404, "no hay PDF compilado")


def _synctex(*args):
    """Bloques de resultados de la utilidad synctex -> [{campo: valor}]."""
    rc, out, err = run_proc(["synctex", *args], 15)
    if rc == -1:
        raise ApiError(500, "No se pudo ejecutar synctex: " + (err.strip() or "sin detalles"))
    res = []
    for ln in out.splitlines():
        k, sep, v = ln.partition(":")
        if not sep:
            continue
        if k == "Output":
            res.append({})
        elif res:
            res[-1].setdefault(k, v.strip())
    return res


def _param_num(q, nombre):
    try:
        n = float(q.get(nombre, [""])[0])
    except ValueError:
        n = -1.0
    if not 0 <= n < 1e6:    # tambien descarta nan e inf
        raise ApiError(400, f"parametro no valido: {nombre}")
    return n


def api_synctex_ver(q):
    """Linea del codigo -> lugar del PDF: {pagina, h, v, W, H} en puntos desde arriba a la izquierda."""
    full = safe_rel(q.get("path", [""])[0])
    linea, col = int(_param_num(q, "linea")), int(_param_num(q, "col"))
    pdf = pdf_visible()
    datos = synctex.abrir(pdf)
    if datos:
        try:
            largo = len(decode(full.read_bytes()).splitlines()[linea - 1])
        except (OSError, IndexError):
            largo = 0
        r = datos.ver(full.resolve(), linea, min(1.0, col / largo) if largo else 0.0)
        if r:
            return r
    for r in _synctex("view", "-i", f"{linea}:{col}:{full.as_posix()}", "-o", str(pdf)):
        try:
            return {"pagina": int(r["Page"]), **{k: float(r[k]) for k in ("h", "v", "W", "H")}}
        except (KeyError, ValueError):
            continue
    solo = (info_pdf() or {}).get("solo")
    raise ApiError(404, "Esta línea no aparece en el PDF que se muestra"
                   + (f", que solo contiene {solo}." if solo else ". Puede que falte compilar."))


def api_synctex_editar(q):
    """Punto del PDF -> {fichero, linea} del codigo."""
    pag, x, y = int(_param_num(q, "pagina")), _param_num(q, "x"), _param_num(q, "y")
    generado = False
    pdf = pdf_visible()
    datos = synctex.abrir(pdf)
    directo = datos.editar(pag, x, y) if datos else None
    for r in [{"Input": directo[0], "Line": directo[1]}] if directo else \
            _synctex("edit", "-o", f"{pag}:{x:.2f}:{y:.2f}:{pdf}"):
        try:
            rel = rel_of(Path(r["Input"]).resolve())
            linea = int(r["Line"])
        except (KeyError, ValueError, OSError):   # ValueError: fuera de la tesis (un paquete)
            continue
        if rel.startswith("build/"):
            generado = True
        elif (ROOT / rel).is_file():
            return {"fichero": rel, "linea": max(1, linea)}
    raise ApiError(404, "Esa zona la genera LaTeX (índice, bibliografía o siglas): no tiene una línea propia."
                   if generado else "No se encuentra el código de ese punto del PDF.")


COPIA_LOCK = threading.Lock()   # una copia de seguridad cada vez; ocupa tambien BUILD_LOCK y FILE_LOCK


def ocupado(texto):
    """Motivo por el que BUILD_LOCK no esta libre."""
    return "Hay una copia de seguridad en curso. Espera a que termine." if COPIA_LOCK.locked() else texto


def ubicar(claves, comandos, mensaje):
    """Claves indefinidas -> [{fichero, linea, mensaje}], una por cada uso en los .tex."""
    res = []
    for clave in claves:
        rx = re.compile(r"\\(?:" + comandos + r")\*?(?:\s*\[[^\]]*\]){0,2}\s*\{[^}]*(?<![^{,\s])"
                        + re.escape(clave) + r"(?![^},\s])")
        usos = []
        for rel, f in tex_proyecto():
            try:
                t = _enmascarar_comentarios(decode(f.read_bytes()))
            except OSError:
                continue
            usos += [{"fichero": rel, "linea": t.count("\n", 0, m.end()) + 1,
                      "mensaje": mensaje.format(clave)} for m in rx.finditer(t)]
        res += usos or [{"fichero": "", "linea": 0, "mensaje": mensaje.format(clave)}]
    return res


def api_build(body):
    only = body.get("only")
    if only:
        full = safe_rel(str(only) + ".tex")
        r = rel_of(full)
        if not (r.startswith("capitulos/") or r.startswith("apendices/")) or not full.is_file():
            raise ApiError(400, "solo se puede compilar un capitulo o apendice existente")
        only = r[:-4]
    if not BUILD_LOCK.acquire(blocking=False):
        raise ApiError(409, ocupado("Ya hay una compilación en curso"))
    try:
        Compilacion.empezar()
        status_f = ROOT / "build" / "status.json"
        try:
            status_f.unlink()
        except OSError:
            pass
        args = ["--json"] + (["--only", only] if only else []) + (["--fresh"] if body.get("limpiar") is True else [])
        args += ["--sin-imagenes"] if body.get("sin_imagenes") is True else []
        # build.py corta cada paso a los compilacion_max s; el conjunto, a 900 s, o más si cada paso puede durar más
        # de 300 s (hasta 4 pasadas de LaTeX, Biber y glosarios)
        rc, out, err = py_tool("build.py", *args, timeout=900 + 6 * max(0, ajuste("compilacion_max") - 300),
                               al_arrancar=Compilacion.arrancada)
        if Compilacion.cancelada:
            return {"ok": False, "cancelado": True, "errores": [], "solo": only, "pdf": info_pdf()}
        try:
            res = json.loads(status_f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            try:
                res = json.loads(out)   # p. ej. otra compilacion lanzada desde la consola
            except ValueError:
                res = {"ok": False, "errores": [{"fichero": "", "linea": 0,
                                                "mensaje": (err or out)[-1500:] or "build.py no dio resultado"}]}
        res["citas_indefinidas"] = ubicar(res.get("citas_indefinidas") or [], r"[A-Za-z]*[cC]ite[A-Za-z]*",
                                          "La cita '{}' no está en el .bib")
        res["refs_indefinidas"] = ubicar(res.get("refs_indefinidas") or [], r"[A-Za-z]*ref(?:range)?",
                                         "La referencia '{}' no tiene \\label")
        res["solo"] = only
        res["pdf"] = info_pdf()
        return res
    finally:
        BUILD_LOCK.release()


def api_word():
    """Exporta a build/tesis.docx con los numeros de la ultima compilacion. -> {ok, avisos, fichero}"""
    if not BUILD_LOCK.acquire(blocking=False):
        raise ApiError(409, ocupado("Hay una compilación en curso"))
    try:
        Compilacion.empezar()
        rc, out, err = py_tool("exportar_word.py", "--json", timeout=600, al_arrancar=Compilacion.arrancada)
        if Compilacion.cancelada:
            return {"ok": False, "cancelado": True, "avisos": []}
        try:
            return json.loads(out)
        except ValueError:
            return {"ok": False, "avisos": [], "error": (err or out).strip()[-1000:] or "exportar_word.py no dio resultado"}
    finally:
        BUILD_LOCK.release()


def word_exportado():
    f = ROOT / "build" / "tesis.docx"
    if not f.is_file():
        raise ApiError(404, "todavía no se ha exportado a Word")
    return f.read_bytes()


# ------------------------------------------------------------ configuracion
def leer_config():
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


CONFIG_LOCK = threading.Lock()


def ajuste(clave):
    """Valor actual de un ajuste (el de por defecto si no hay ninguno guardado o el guardado no vale)."""
    return ajustes.leer(leer_config())[clave]


@contextmanager
def editar_config():
    """Lee config.json, deja cambiarlo y lo guarda. Si algo falla dentro, no se guarda nada."""
    with CONFIG_LOCK:
        cfg = leer_config()
        try:
            yield cfg
        except proyectos.Fallo as e:
            raise ApiError(409 if e.extra else 400, str(e), **e.extra)
        write_atomic(CONFIG, json.dumps(cfg, ensure_ascii=False, indent=2).encode("utf-8"))


# ------------------------------------------------------------ proyectos
_uso = threading.Condition()
_en_uso = 0


@contextmanager
def usar_proyecto(cliente):
    """Cada peticion dice para que proyecto es: una pestana antigua no puede escribir en otro.
    Mientras dura, el proyecto no cambia."""
    global _en_uso
    with _uso:
        if not ABIERTO:
            raise ApiError(412, "No hay ningún proyecto abierto. Recarga la página", sin_proyecto=True)
        if cliente != ident(ROOT):
            raise ApiError(412, "Se ha abierto otro proyecto en otra pestaña. Aquí ya no se puede guardar ni compilar: "
                           "recarga la página", otro_proyecto=True)
        _en_uso += 1
    try:
        yield
    finally:
        with _uso:
            _en_uso -= 1
            _uso.notify_all()


def api_inicio():
    cfg = leer_config()
    rec = [{"ruta": r["ruta"], "nombre": Path(r["ruta"]).name, "existe": Path(r["ruta"]).is_dir()}
           for r in proyectos.recientes(cfg)]
    return {"actual": {"id": ident(ROOT), "nombre": ROOT.name, "ruta": str(ROOT)} if ABIERTO else None,
            "recientes": rec, "plantillas": proyectos.plantillas(cfg), "destino": str(proyectos.DESTINO)}


def abrir_proyecto(carpeta, principal, solo_si=None):
    """solo_si: id del proyecto que debe seguir abierto (si otra pestaña ha abierto otro entretanto, 412)."""
    global ROOT, PRINCIPAL, ABIERTO
    with _uso:
        if solo_si is not None and not (ABIERTO and ident(ROOT) == solo_si):
            raise ApiError(412, "Se ha abierto otro proyecto en otra pestaña. Recarga la página", otro_proyecto=True)
        if not (ABIERTO and ROOT == carpeta and PRINCIPAL == principal):
            if BUILD_LOCK.locked():
                raise ApiError(409, ocupado("Hay una compilación en curso. Espera a que termine o cancélala."))
            if not _uso.wait_for(lambda: _en_uso == 0, 5):
                raise ApiError(409, "Hay una operación en marcha en el proyecto abierto. Espera a que termine.")
            ROOT, PRINCIPAL, ABIERTO = carpeta, principal, True
            _bibs_cache["raiz"] = None
    return {"ok": True, "id": ident(carpeta)}


def api_proyecto_abrir(b):
    cfg = leer_config()
    previo = next((r.get("principal") for r in proyectos.recientes(cfg)
                   if proyectos.misma(r["ruta"], str(b.get("ruta")))), None)
    try:
        carpeta, principal = proyectos.validar(b.get("ruta"), b.get("principal") or previo)
    except proyectos.Fallo as e:
        raise ApiError(409 if e.extra else 400, str(e), **e.extra)
    res = abrir_proyecto(carpeta, principal)
    with editar_config() as cfg:
        proyectos.apuntar(cfg, carpeta, principal)
    return res


def api_proyecto_nuevo(b):
    if BUILD_LOCK.locked():
        raise ApiError(409, ocupado("Hay una compilación en curso. Espera a que termine o cancélala."))
    with editar_config() as cfg:
        carpeta, principal = proyectos.crear(cfg, b.get("nombre"), b.get("plantilla"))
        proyectos.apuntar(cfg, carpeta, principal)
    return abrir_proyecto(carpeta, principal)


def api_proyecto_olvidar(b):
    with editar_config() as cfg:
        proyectos.olvidar(cfg, str(b.get("ruta")))
    return api_inicio()


def api_plantilla(b):
    """accion: anadir (ruta, principal) | quitar (id) | predeterminada (id). Nunca toca la carpeta."""
    with editar_config() as cfg:
        if b.get("accion") == "anadir":
            proyectos.anadir_plantilla(cfg, b.get("ruta"), b.get("principal"))
        elif b.get("accion") == "quitar":
            proyectos.quitar_plantilla(cfg, b.get("id"))
        elif b.get("accion") == "predeterminada":
            cfg["plantilla_predeterminada"] = b.get("id")
        else:
            raise ApiError(400, "acción no válida")
    return api_inicio()


_selector = threading.Lock()


def _ventana(orden, aviso):
    """Ventana de Windows para elegir carpeta o fichero: el navegador no puede dar rutas completas."""
    if not _selector.acquire(blocking=False):
        raise ApiError(409, "Ya hay una ventana abierta para elegir carpeta o fichero.")
    try:
        rc, out, err = run_proc(orden, 600, cwd=APP, vincular=True)
        if rc != 0:
            raise ApiError(500, aviso)
        return {"ruta": os.path.normpath(out.strip()) if out.strip() else None}
    finally:
        _selector.release()


def api_elegir_carpeta():
    return _ventana(proyectos.orden_selector(), "No se pudo abrir la ventana. Escribe la ruta a mano.")


def api_elegir_zip():
    """-> {ruta, nombre propuesto, destino}; ruta es None si se cancela."""
    r = _ventana(proyectos.orden_selector_zip(), "No se pudo abrir la ventana para elegir el ZIP.")
    if r["ruta"]:
        try:
            importar_zip.comprobar_zip(r["ruta"])
        except proyectos.Fallo as e:
            raise ApiError(400, str(e))
        r.update(nombre=importar_zip.nombre_propuesto(r["ruta"]), destino=str(proyectos.DESTINO))
    return r


def api_zip_abrir(b):
    """Crea un proyecto con el contenido de un ZIP y lo abre. No lo compila."""
    if BUILD_LOCK.locked():
        raise ApiError(409, ocupado("Hay una compilación en curso. Espera a que termine o cancélala."))
    try:
        carpeta, principal, descartados = importar_zip.importar(b.get("ruta"), b.get("nombre"), b.get("principal"))
    except proyectos.Fallo as e:
        raise ApiError(409 if e.extra else 400, str(e), **e.extra)
    with editar_config() as cfg:
        proyectos.apuntar(cfg, carpeta, principal)
    try:
        res = abrir_proyecto(carpeta, principal)
    except ApiError as e:
        raise ApiError(e.code, f"El proyecto «{carpeta.name}» ya está creado y aparece en la lista, pero no se ha abierto. {e.msg}")
    return {**res, "nombre": carpeta.name, "ruta": str(carpeta), "descartados": descartados}


# ------------------------------------------------------------ endpoints
def api_file_get(q):
    full = safe_rel(q.get("path", [""])[0])
    if not full.is_file():
        raise ApiError(404, "no existe")
    raw = full.read_bytes()
    texto, utf8 = decode_editable(raw)
    return {"path": rel_of(full), "text": texto, "hash": sha(raw), "utf8": utf8,
            "mtime": mtime_of(full), "eol": "crlf" if detect_eol(raw) == "\r\n" else "lf"}


def api_filestat(q):
    full = safe_rel(q.get("path", [""])[0])
    if not full.is_file():
        raise ApiError(404, "no existe")
    return {"hash": sha(full.read_bytes()), "mtime": mtime_of(full)}


FILE_LOCK = threading.Lock()   # comprobar el hash y escribir debe ser una sola operacion


def con_ficheros(f, *args):
    """Ejecuta algo que cambia ficheros del proyecto sin guardados ni copias de seguridad a la vez."""
    with FILE_LOCK:
        return f(*args)


def _ruta_editable(b):
    full = safe_rel(b.get("path"))
    if full.suffix.lower() not in (".tex", ".bib"):
        raise ApiError(400, "solo se pueden guardar ficheros .tex y .bib")
    text = b.get("text")
    if not isinstance(text, str):
        raise ApiError(400, "falta text")
    return full, text.replace("\r\n", "\n")


def api_file_post(b):
    """Guarda. 409 si el disco cambio o el fichero desaparecio; 415 si no es UTF-8.
    force: sobrescribe (antes copia lo que hay en disco). convertir: acepta pasar a UTF-8."""
    full, text = _ruta_editable(b)
    force = b.get("force") is True
    with FILE_LOCK:
        if not full.is_file():
            if b.get("base_hash") and not force:
                return 409, {"conflict": True, "borrado": True}
            data = text.encode("utf-8")
        else:
            raw = full.read_bytes()
            data = codificar(text, raw)
            if raw == data:   # p. ej. un guardado anterior cuya respuesta se perdio
                return 200, {"hash": sha(data), "mtime": mtime_of(full)}
            disco, utf8 = decode_editable(raw)
            h = sha(raw)
            cambiado = h != b.get("base_hash")
            if cambiado and not force:
                return 409, {"conflict": True, "hash": h, "diff": diferencias(disco, text)}
            if not utf8 and not force and b.get("convertir") is not True:
                raise ApiError(415, "el fichero no está en UTF-8", no_utf8=True)
            if cambiado or not utf8:
                respaldar(rel_of(full), raw)
            copia_automatica(rel_of(full), raw)
        write_atomic(full, data)
        return 200, {"hash": sha(data), "mtime": mtime_of(full)}


def api_historial(q):
    full = safe_rel(q.get("path", [""])[0])
    return {"entradas": historial.listar(ROOT, copias_proyecto(), rel_of(full))}


def api_historial_ver(q):
    """Texto de una version y sus diferencias con lo que hay en disco."""
    full = safe_rel(q.get("path", [""])[0])
    raw = historial.contenido(ROOT, copias_proyecto(), rel_of(full), q.get("id", [""])[0])
    if raw is None:
        raise ApiError(404, "esa versión ya no está")
    texto = decode_editable(raw)[0]
    filas, recortado = historial.comparar(texto, decode_editable(full.read_bytes())[0] if full.is_file() else "")
    return {"texto": texto, "filas": filas, "recortado": recortado}


def api_copia(b):
    """Copia de lo que hay en disco, antes de restaurar otra version."""
    full = safe_rel(b.get("path"))
    if not full.is_file():
        raise ApiError(404, "no existe")
    if not copia_automatica(rel_of(full), full.read_bytes(), forzar=True):
        raise ApiError(500, "no se pudo guardar una copia")
    return {"ok": True}


def _estructura(cambio):
    """Ejecuta un cambio de capitulos.py sin guardados ni compilaciones a la vez."""
    if not BUILD_LOCK.acquire(blocking=False):
        raise ApiError(409, ocupado("Hay una compilación en curso. Espera a que termine."))
    try:
        with FILE_LOCK:
            return cambio()
    except capitulos.Fallo as e:
        raise ApiError(400, str(e))
    except OSError as e:
        raise ApiError(500, f"No se pudo hacer el cambio: {e}")
    finally:
        BUILD_LOCK.release()


def _escribir_con_copia(fich, data):
    copia_automatica(rel_of(fich), fich.read_bytes(), forzar=True)
    write_atomic(fich, data)


def api_fichero_nuevo(b):
    if not es_tesis():
        return {"path": _estructura(lambda: capitulos.crear_fichero(
            ROOT, PRINCIPAL, b.get("ruta"), b.get("incluir") is True, _escribir_con_copia))}
    etiquetas = {e for _, x in tex_proyecto() for e in RE_LABEL.findall(strip_comments(decode(x.read_bytes())))}
    return {"path": _estructura(lambda: capitulos.crear_capitulo(
        ROOT, PRINCIPAL, b.get("titulo"), b.get("apendice") is True, etiquetas, _escribir_con_copia))}


def renombrable(rel):
    """En la tesis, capitulos y apendices: el resto tiene nombres que usan las herramientas."""
    if es_tesis():
        return rel.startswith(("capitulos/", "apendices/")) and rel.endswith(".tex")
    return rel.endswith(".tex") and rel != PRINCIPAL


def api_renombrar(b):
    full = safe_rel(b.get("path"))
    rel = rel_of(full)
    if not full.is_file() or not renombrable(rel):
        raise ApiError(400, "ese fichero no se puede renombrar desde aquí")
    nuevo, cambiados = _estructura(lambda: capitulos.renombrar(
        ROOT, rel, b.get("nuevo"), tex_proyecto(), _escribir_con_copia))
    antes, ahora = (historial.carpeta(copias_proyecto(), x) for x in (rel, nuevo))
    try:   # sus copias le siguen
        if antes.is_dir() and not ahora.exists():
            antes.rename(ahora)
    except OSError:
        pass
    return {"path": nuevo, "cambiados": cambiados}


ULTIMO_MOTOR = None   # (proyecto, cambios) del ultimo cambio de motor, para deshacerlo si no compila


def api_motor(b):
    """{motor} cambia el motor del documento; {deshacer: true} devuelve los ficheros a como estaban."""
    global ULTIMO_MOTOR
    if b.get("deshacer") is True:
        raiz, cambios = ULTIMO_MOTOR or (None, [])
        ULTIMO_MOTOR = None
        hechos = _estructura(lambda: motor.deshacer(ROOT, cambios, _escribir_con_copia)) if raiz == ROOT else []
        return {"cambiados": hechos}
    cambios = _estructura(lambda: motor.cambiar(ROOT, PRINCIPAL, b.get("motor"), tex_proyecto(), _escribir_con_copia))
    ULTIMO_MOTOR = (ROOT, cambios)
    return {"motor": b["motor"], "cambiados": [r for r, *_ in cambios]}


def zip_proyecto():
    """Fuentes del proyecto en formato Overleaf, sin build/, historial ni la app. -> (ZIP, avisos)"""
    try:
        lista = proyectos.para_overleaf(ROOT)
    except proyectos.Fallo:
        raise ApiError(413, "El proyecto es demasiado grande para un ZIP (máximo: 5000 ficheros y 500 MB).")
    s = io.BytesIO()
    with zipfile.ZipFile(s, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
        for rel in lista:
            z.write(ROOT / rel, rel.as_posix())
        tamanos = [(i.filename, i.file_size) for i in z.infolist()]
    return s.getvalue(), proyectos.avisos_overleaf(tamanos, s.tell())


def _destino_copias(ruta):
    try:
        return copia_seguridad.comprobar_destino(ruta, ROOT)
    except proyectos.Fallo as e:
        raise ApiError(409, str(e), elegir_carpeta=True)


def api_copia_carpeta(b):
    """Recuerda la carpeta de las copias de seguridad. No hace ninguna copia."""
    destino = _destino_copias(b.get("ruta"))
    with editar_config() as cfg:
        cfg["carpeta_copias"] = str(destino)
    return {"carpeta": str(destino)}


def api_copia_seguridad():
    """Copia en la carpeta recordada. 409 con elegir_carpeta si no hay o no sirve: nunca usa otra."""
    if not COPIA_LOCK.acquire(blocking=False):
        raise ApiError(409, "Ya hay una copia de seguridad en curso")
    try:
        destino = _destino_copias(leer_config().get("carpeta_copias"))
        if not BUILD_LOCK.acquire(blocking=False):   # una compilacion puede crear ficheros fuera de build/
            raise ApiError(409, "Hay una compilación en curso. Haz la copia cuando termine.")
        try:
            with FILE_LOCK:
                return copia_seguridad.copiar(ROOT, destino)
        except proyectos.Fallo as e:
            raise ApiError(500, str(e))
        finally:
            BUILD_LOCK.release()
    finally:
        COPIA_LOCK.release()


def api_respaldo(b):
    """Copia del texto del editor antes de descartarlo."""
    full, text = _ruta_editable(b)
    return {"ok": True, "fichero": respaldar(rel_of(full), text.encode("utf-8"))}


def api_check_refs():
    rc, out, err = py_tool("check_refs.py", "--json", timeout=120)
    try:
        return json.loads(out)
    except ValueError:
        return {"ok": False, "problemas": [{"fichero": "", "linea": 0,
                                           "mensaje": (err or out)[-1000:]}]}


def _mtime_fuentes(fuentes_rel):
    """El mtime mas reciente de las fuentes (.tex y .bib) que existen; 0 si ninguna."""
    t = 0
    for rel in fuentes_rel:
        try:
            t = max(t, mtime_of(safe_rel(rel)))
        except (ApiError, OSError):
            pass
    return t


def _estado_ultima_build():
    """build/status.json: lo que dejo la ultima compilacion (build.py lo escribe siempre).
    -> (datos, mtime) o (None, 0) si no existe o no es un objeto JSON."""
    f = ROOT / "build" / "status.json"
    try:
        r = json.loads(f.read_text(encoding="utf-8"))
        return (r, mtime_of(f)) if isinstance(r, dict) else (None, 0)
    except (OSError, ValueError):
        return None, 0


def _lista_de_dicts(x):
    return [d for d in x if isinstance(d, dict)] if isinstance(x, list) else []


def _cadenas(x):
    return [c for c in x if isinstance(c, str)] if isinstance(x, list) else []


def _texto(x):
    return x if isinstance(x, str) else ("" if x is None else str(x))


def _entero(x, minimo=0):
    return x if isinstance(x, int) and not isinstance(x, bool) and x >= minimo else minimo


def api_antes_entregar():
    """Revision antes de entregar: bloqueantes, cosas que revisar e informacion.
    -> {ok, bloqueantes, revisar, informacion, resumen}; cada elemento es {fichero, linea, mensaje, tipo}.
    Los datos de build/ y de check_refs pueden venir mal formados: nunca debe dar un 500 por eso."""
    def item(tipo, mensaje, fichero="", linea=0):
        return {"fichero": _texto(fichero), "linea": _entero(linea), "mensaje": _texto(mensaje), "tipo": tipo}

    rc, out, err = py_tool("check_refs.py", "--json", "--entregar", timeout=120)
    try:
        refs = json.loads(out)
    except ValueError:
        refs = None
    bloqueantes, revisar, informacion = [], [], []
    if not isinstance(refs, dict):
        if refs is None:
            bloqueantes.append(item("herramienta", "No se pudieron comprobar las referencias: " + ((err or out)[-500:] or "sin detalles")))
        refs = {}
    for p in _lista_de_dicts(refs.get("problemas")):   # include, bib, main, cita_inexistente, ref_rota, label_duplicado, sigla_indefinida
        bloqueantes.append(item(_texto(p.get("tipo")), p.get("mensaje"), p.get("fichero"), p.get("linea")))
    tex = _cadenas(refs.get("ficheros"))
    fuentes = tex + _cadenas(refs.get("bibs"))

    pdf = info_pdf()
    pdf = pdf if isinstance(pdf, dict) else {}
    solo = pdf.get("solo") if isinstance(pdf.get("solo"), str) and pdf.get("solo") else None
    st, t_st = _estado_ultima_build()
    t_fuentes = _mtime_fuentes(fuentes)
    obsoleta = st is not None and t_st < t_fuentes   # se ha editado algo despues de compilar
    if st is None:
        informacion.append(item("sin_compilar", "Todavía no hay una compilación reciente: compila antes de entregar."))
    else:
        errores = _lista_de_dicts(st.get("errores"))
        if not st.get("ok"):
            if obsoleta:   # los errores pueden estar ya corregidos: no bloquean, hay que compilar de nuevo
                informacion.append(item("compilacion_obsoleta", "La última compilación (anterior a tus cambios) falló: "
                                        "compila de nuevo para comprobar si sigue habiendo errores."))
                for e in errores:
                    informacion.append(item("error_compilacion_antiguo", e.get("mensaje"), e.get("fichero"), e.get("linea")))
            else:
                for e in errores:
                    bloqueantes.append(item("error_compilacion", e.get("mensaje"), e.get("fichero"), e.get("linea")))
                if not errores:
                    bloqueantes.append(item("error_compilacion", "La última compilación falló."))
        elif solo:
            informacion.append(item("pdf_parcial", f"La última compilación es solo de {solo.split('/')[-1]}: compila el documento "
                                    "completo antes de entregar. No se cuentan sus líneas desbordadas."))
        elif _entero(st.get("overfull")) and not obsoleta:
            n = st["overfull"]
            revisar.append(item("overfull", f"{n} {'línea desbordada' if n == 1 else 'líneas desbordadas'} (overfull) en la última compilación."))

    for rel in tex:   # pendientes: solo en los ficheros del documento
        try:
            texto = decode(safe_rel(rel).read_bytes())
        except (ApiError, OSError):
            continue
        for t in extraer_todos(texto, rel):
            revisar.append(item("pendiente", ("Pendiente: " if t["tipo"] == "todo" else "") + t["texto"], rel, t["linea"]))
    for p in _lista_de_dicts(refs.get("caracteres_invisibles")):
        revisar.append(item("caracter_invisible", p.get("mensaje"), p.get("fichero"), p.get("linea")))

    for p in _lista_de_dicts(refs.get("labels_sin_usar")):
        informacion.append(item("label_sin_usar", p.get("mensaje"), p.get("fichero"), p.get("linea")))
    paginas = _entero(pdf.get("paginas"), 0) or _entero((st or {}).get("paginas"), 0)
    if paginas:
        informacion.append(item("paginas", f"El PDF tiene {paginas} {'página' if paginas == 1 else 'páginas'}."))
    hay_pdf = False
    viejo = False
    try:
        t_pdf = mtime_of(pdf_visible())
        hay_pdf, viejo = True, t_fuentes > t_pdf
    except (ApiError, OSError):
        pass
    if not hay_pdf:
        informacion.append(item("pdf_inexistente", "No hay PDF: compila antes de entregar."))
    elif viejo:
        informacion.append(item("pdf_desactualizado", "El PDF es anterior a los últimos cambios en el texto o la bibliografía: compila antes de entregar."))
    if solo and hay_pdf and not (st is not None and st.get("ok")):
        informacion.append(item("pdf_parcial", f"El PDF es solo de {solo.split('/')[-1]}: compila el documento completo antes de entregar."))
    return {"ok": not bloqueantes, "bloqueantes": bloqueantes, "revisar": revisar, "informacion": informacion,
            "resumen": {"bloqueantes": len(bloqueantes), "revisar": len(revisar), "informacion": len(informacion),
                        "compilado": st is not None, "pdf_desactualizado": viejo or not hay_pdf, "paginas": paginas}}


def api_sumatra():
    pdf = ROOT / "build" / "main.pdf"
    if not pdf_completo(pdf) and not BUILD_LOCK.locked():
        copiar(pdf_visible(), pdf)   # compilacion interrumpida: recupera el ultimo completo
    if not pdf.is_file():
        raise ApiError(404, "no hay PDF compilado")
    try:
        subprocess.Popen([ajuste("sumatra") or SUMATRA, "-reuse-instance", str(pdf)], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=DETACHED | NEW_GROUP, close_fds=True)
    except (FileNotFoundError, OSError):
        raise ApiError(404, "no está instalado (revisa su ruta en Ajustes). El PDF se ve igual en el panel de la derecha")
    return {"ok": True}


def sin_comillas(ruta):
    """«Copiar como ruta de acceso» del Explorador pone la ruta entre comillas."""
    return ruta.strip().strip('"') if isinstance(ruta, str) else ruta


def api_config_post(b):
    p = sin_comillas(b.get("python_figuras"))
    if not isinstance(p, str) or not Path(p).is_file():
        raise ApiError(400, "el fichero del intérprete no existe")
    with editar_config() as cfg:
        cfg["python_figuras"] = p
    return {"python_figuras": p}


def subcarpeta(cap):
    """'03' -> 'cap03/'. Fuera de la tesis el capitulo es opcional."""
    if cap == "" and not es_tesis():
        return ""
    if not re.fullmatch(r"\d{2}", cap):
        raise ApiError(400, "capítulo debe ser NN (dos dígitos)")
    return f"cap{cap}/"


def api_table(b):
    origen = sin_comillas(b.get("origen"))
    sub, nombre = subcarpeta(str(b.get("capitulo", ""))), str(b.get("nombre", ""))
    if not re.fullmatch(r"[A-Za-z0-9_-]+", nombre):
        raise ApiError(400, "nombre solo admite letras, números, _ y -")
    if not isinstance(origen, str) or not os.path.isabs(origen) or not Path(origen).is_file() \
            or Path(origen).suffix.lower() not in (".csv", ".xlsx"):
        raise ApiError(400, "origen debe ser la ruta absoluta de un .csv o .xlsx existente")
    rel = f"tablas/{sub}{nombre}.tex"
    out = ROOT / rel
    if out.exists():
        raise ApiError(409, f"ya existe {rel}")
    out.parent.mkdir(parents=True, exist_ok=True)
    args = [origen, "-o", out]
    if b.get("label"):
        args += ["--label", b["label"]]
    if b.get("decimales") is not None:
        try:
            args += ["--decimales", int(b["decimales"])]
        except (TypeError, ValueError):
            raise ApiError(400, "decimales no válido")
    if b.get("siunitx"):
        args.append("--siunitx")
    rc, so, se = py_tool("csv2booktabs.py", *args, timeout=120)
    if rc != 0 or not out.is_file():
        raise ApiError(500, (se or so)[-1000:] or "csv2booktabs falló")
    return {"insertar": f"\\input{{tablas/{sub}{nombre}}}", "fichero": rel}


def api_figure(b):
    sub, nombre = subcarpeta(str(b.get("capitulo", ""))), str(b.get("nombre", ""))
    script = sin_comillas(b.get("script"))
    if not re.fullmatch(r"[A-Za-z0-9_-]+", nombre):
        raise ApiError(400, "nombre solo admite letras, números, _ y -")
    if not isinstance(script, str) or not os.path.isabs(script) or not Path(script).is_file() \
            or Path(script).suffix.lower() != ".py":
        raise ApiError(400, "script debe ser la ruta absoluta de un .py existente")
    py = leer_config().get("python_figuras")
    if not py or not Path(py).is_file():
        raise ApiError(428, "falta python_figuras", necesita_config=True)
    rel = f"figuras/{sub}{nombre}.pdf"
    out = ROOT / rel
    if out.exists() and b.get("sobrescribir") is not True:
        raise ApiError(409, f"Ya existe {rel}", existe=True, fichero=rel)
    # En una carpeta temporal: si el script falla, la figura anterior sigue intacta
    with tempfile.TemporaryDirectory(prefix="figura_", ignore_cleanup_errors=True) as tmp:
        pdf = Path(tmp) / f"{nombre}.pdf"
        env = dict(ENV, FIGURA_SALIDA=str(pdf))
        rc, so, se = run_proc([py, script, str(pdf)], 300, cwd=Path(script).parent, env=env, vincular=True)
        salida = (so + se)[-2000:]
        if rc != 0 or not pdf.is_file():
            raise ApiError(500, f"el script falló (código {rc})" if rc else "el script no generó el PDF",
                           salida=salida, stdout=so[-2000:], stderr=se[-2000:])
        con_ficheros(write_atomic, out, pdf.read_bytes())
    ref = f"{sub}{nombre}" if es_tesis() else rel[:-4]   # la tesis tiene \\graphicspath{{figuras/}}
    ins = (f"\\begin{{figure}}[htbp]\n  \\centering\n"
           f"  \\includegraphics[width=\\linewidth]{{{ref}}}\n"
           f"  \\caption{{PLACEHOLDER}}\\label{{fig:{nombre}}}\n\\end{{figure}}\n")
    return {"insertar": ins, "fichero": rel, "salida": salida}


# ------------------------------------------------------------ figuras y tablas (explorador)
RECURSO_DIRS = ("figuras", "tablas")
EXT_IMG = {".png", ".jpg", ".jpeg"}
EXT_REF = EXT_IMG | {".pdf", ".tex", ".svg", ".csv"}
MIME_RECURSO = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".pdf": "application/pdf",
    ".tex": "text/plain; charset=utf-8", ".csv": "text/plain; charset=utf-8",
    ".svg": "text/plain; charset=utf-8",   # nunca image/svg+xml: no se ejecuta como documento
}
PNG_FIRMA = b"\x89PNG\r\n\x1a\n"
RE_ENTORNO = re.compile(r"\\begin\{(figure|table)(\*?)\}(.*?)\\end\{\1\2\}", re.S)
RE_FLOTANTE = re.compile(r"\\begin\{(?:table|figure|longtable|sidewaystable|sidewaysfigure)\*?\}")
RE_INCLUDEG = re.compile(r"\\includegraphics\*?\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}")
RE_INPUT = re.compile(r"\\input\s*\{([^}]+)\}")


def _clave_ref(ref, defecto):
    """Referencia de un .tex -> (carpeta base, ruta sin extension en minusculas) o None."""
    s = ref.strip().replace("\\", "/")
    while s.startswith("./"):
        s = s[2:]
    partes = [x for x in s.split("/") if x]
    if partes and partes[0].lower() in RECURSO_DIRS:
        base, partes = partes[0].lower(), partes[1:]
    else:
        base = defecto
    if not partes:
        return None
    nombre = "/".join(partes)
    ext = PurePosixPath(nombre).suffix.lower()
    if ext in EXT_REF:
        nombre = nombre[:-len(ext)]
    return base, nombre.lower()


def indice_referencias():
    """(base, clave) -> {"etiquetas": [...], "usados": n}: labels del mismo entorno
    figure/table que un \\includegraphics / \\input, y n.o de .tex que lo referencian."""
    idx = {}
    for _rel, f in tex_proyecto():
        try:
            t = strip_comments(decode(f.read_bytes()))
        except OSError:
            continue
        spans = [(m.start(), m.end(), m.group(0)) for m in RE_ENTORNO.finditer(t)]
        vistos = set()
        for rx, defecto in ((RE_INCLUDEG, "figuras"), (RE_INPUT, "tablas")):
            for m in rx.finditer(t):
                k = _clave_ref(m.group(1), defecto)
                if not k:
                    continue
                e = idx.setdefault(k, {"etiquetas": [], "usados": 0})
                if k not in vistos:
                    vistos.add(k)
                    e["usados"] += 1
                for a, b, txt in spans:
                    if a <= m.start() < b:
                        for lab in RE_LABEL.findall(txt):
                            if lab not in e["etiquetas"]:
                                e["etiquetas"].append(lab)
                        break
    return idx


def plantillas_recurso(rel):
    """Fragmentos LaTeX para un recurso: insertar, entorno (caption vacio) y etiqueta sugerida."""
    p = PurePosixPath(rel)
    ext = p.suffix.lower()
    tabla = p.parts[0] == "tablas"
    completo = ext == ".tex" and RE_FLOTANTE.search(strip_comments(_leer(rel)))   # ya trae su table: no se anida
    sug = ("tab:" if tabla else "fig:") + (re.sub(r"[^A-Za-z0-9]+", "_", p.stem).strip("_") or "recurso")
    ref = rel[:-len(ext)] if ext else rel
    if ext in EXT_IMG or ext == ".pdf":
        linea = f"\\includegraphics[width=\\linewidth]{{{ref}}}"
    elif ext == ".tex":
        linea = f"\\input{{{ref}}}"
    else:
        return {"insertar": None, "entorno": None, "etiqueta_sugerida": sug}
    if completo:
        entorno = None
    elif tabla:
        entorno = (f"\\begin{{table}}[htbp]\n  \\centering\n  \\caption{{}}\n"
                   f"  \\label{{{sug}}}\n  {linea}\n\\end{{table}}\n")
    else:
        entorno = (f"\\begin{{figure}}[htbp]\n  \\centering\n  {linea}\n"
                   f"  \\caption{{}}\n  \\label{{{sug}}}\n\\end{{figure}}\n")
    return {"insertar": linea, "entorno": entorno, "etiqueta_sugerida": sug}


def api_recursos():
    idx = indice_referencias()
    res = []
    for d in RECURSO_DIRS:
        base = ROOT / d
        if not base.is_dir():
            continue
        for f in base.rglob("*"):
            try:
                partes = f.relative_to(ROOT).parts
                if not f.is_file() or any(x.startswith(".") for x in partes):
                    continue
                st = f.stat()
            except OSError:
                continue
            rel = "/".join(partes)
            ext = f.suffix.lower()
            clave = "/".join(partes[1:])
            if ext in EXT_REF:
                clave = clave[:-len(ext)]
            info = idx.get((partes[0], clave.lower()), {"etiquetas": [], "usados": 0})
            res.append({"ruta": rel, "carpeta": "/".join(partes[:-1]), "nombre": f.stem,
                        "ext": ext.lstrip("."), "bytes": st.st_size, "mtime": st.st_mtime,
                        "etiquetas": list(info["etiquetas"]), "usados": info["usados"],
                        **plantillas_recurso(rel)})
    return sorted(res, key=lambda r: (r["carpeta"].lower(), r["nombre"].lower(), r["ext"]))


def recurso_bytes(q):
    """GET /api/recurso?path=: solo bajo figuras/ o tablas/. -> (bytes, content-type)."""
    full = safe_rel(q.get("path", [""])[0])
    try:
        partes = full.relative_to(ROOT).parts
    except ValueError:
        raise ApiError(400, "ruta fuera de la tesis")
    if not partes or partes[0] not in RECURSO_DIRS:
        raise ApiError(403, "solo se sirven ficheros de figuras/ y tablas/")
    try:
        full.relative_to((ROOT / partes[0]).resolve())
    except ValueError:
        raise ApiError(403, "ruta fuera de figuras/ y tablas/")
    ctype = MIME_RECURSO.get(full.suffix.lower())
    if ctype is None:
        raise ApiError(415, "tipo de fichero no servido")
    if not full.is_file():
        raise ApiError(404, "no existe")
    return full.read_bytes(), ctype


def api_import_png(b):
    carpeta, nombre, datos = b.get("carpeta"), b.get("nombre"), b.get("datos_b64")
    if not isinstance(carpeta, str) or not (re.fullmatch(r"cap\d{2}", carpeta) or carpeta == "" and not es_tesis()):
        raise ApiError(400, "carpeta debe ser capNN (dos dígitos)")
    if isinstance(nombre, str) and nombre.lower().endswith(".png"):
        nombre = nombre[:-4]
    if not isinstance(nombre, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", nombre):
        raise ApiError(400, "nombre solo admite letras, números, _ y -")
    if not isinstance(datos, str) or not datos:
        raise ApiError(400, "faltan datos_b64")
    if len(datos) > MAX_PNG * 4 // 3 + 16:
        raise ApiError(413, "el PNG supera 20 MB")
    try:
        raw = base64.b64decode(datos, validate=True)
    except (ValueError, binascii.Error):
        raise ApiError(400, "datos_b64 no es base64 válido")
    if len(raw) > MAX_PNG:
        raise ApiError(413, "el PNG supera 20 MB")
    if not raw.startswith(PNG_FIRMA):
        raise ApiError(400, "el fichero no es un PNG válido (firma incorrecta)")
    rel = f"figuras/{carpeta}/{nombre}.png" if carpeta else f"figuras/{nombre}.png"
    dest = ROOT / rel
    if dest.is_dir():
        raise ApiError(400, "el destino es una carpeta")
    existe = dest.exists()
    if existe and b.get("sobrescribir") is not True:
        raise ApiError(409, f"Ya existe {rel}", existe=True, fichero=rel)
    write_atomic(dest, raw)
    return (200 if existe else 201), {"ok": True, "fichero": rel, "bytes": len(raw),
                                      "sobrescrito": existe, **plantillas_recurso(rel)}


GIT_TESIS = ("capitulos/", "apendices/", "frontmatter/", "bib/", "glosario/", "figuras/",
             "tablas/", "config/")
GIT_ENV = dict(ENV, GIT_LITERAL_PATHSPECS="1")   # un nombre con * o [ no es un patron


def git_tesis(*args, rutas=None):
    """git en la tesis (ROOT se lee en cada llamada). rutas: se pasan por stdin, separadas por NUL."""
    if rutas is None:
        return run_proc(["git", *args], 60, cwd=ROOT)
    return run_proc(["git", *args, "--pathspec-from-file=-", "--pathspec-file-nul"], 60,
                    cwd=ROOT, env=GIT_ENV, input="\0".join(rutas))


def leer_estado_git(salida):
    """`git status --porcelain=v1 -z` -> [{ruta, estado, tesis, origen?}]."""
    res, partes, i = [], salida.split("\0"), 0
    propia = es_tesis()
    while i < len(partes):
        e = partes[i]
        i += 1
        if len(e) < 4:
            continue
        xy, ruta = e[:2], e[3:]
        it = {"ruta": ruta, "tesis": not propia or ruta == "main.tex" or ruta.startswith(GIT_TESIS)}
        if "R" in xy or "C" in xy:
            it["origen"] = partes[i]
            i += 1
        it["estado"] = ("nuevo" if xy == "??" else "renombrado" if "R" in xy else
                        "borrado" if "D" in xy else "nuevo" if "A" in xy else "modificado")
        it["sin_seguimiento"] = xy == "??"
        res.append(it)
    return sorted(res, key=lambda x: (not x["tesis"], x["ruta"].lower()))


def api_actualizar_estado():
    """Compara la aplicación (no el proyecto abierto) con GitHub."""
    try:
        return actualizar.estado(APP)
    except actualizar.ErrorActualizar as e:
        raise ApiError(502, str(e))


def api_diagnostico(cliente=""):
    """Diagnóstico del entorno. Funciona sin proyecto; si el que dice el navegador es el abierto, mira también el."""
    with _uso:   # el mismo candado con el que abrir_proyecto cambia de proyecto
        raiz, principal, abierto = ROOT, PRINCIPAL, ABIERTO
    abierto = abierto and cliente == ident(raiz)
    return {"comprobaciones": diagnostico.diagnosticar_en_cache(raiz if abierto else None, principal)}


def _proyecto_de(cliente):
    """-> (raiz, principal) del proyecto abierto si es el de esta pestaña, o None."""
    with _uso:
        raiz, principal, abierto = ROOT, PRINCIPAL, ABIERTO
    return (raiz, principal) if abierto and cliente == ident(raiz) else None


def _respuesta_ajustes(cfg, cliente):
    pr = _proyecto_de(cliente)
    proyecto = None
    if pr:
        try:
            cand = proyectos.candidatos(pr[0])
        except OSError:
            cand = []
        proyecto = {"nombre": pr[0].name, "principal": pr[1], "candidatos": cand or [pr[1]]}
    return {"valores": ajustes.leer(cfg), "guardados": sorted(ajustes.guardados(cfg)),
            "esquema": ajustes.ESQUEMA, "proyecto": proyecto}


def api_ajustes_get(cliente=""):
    return _respuesta_ajustes(leer_config(), cliente)


def api_ajustes_post(b, cliente=""):
    """{"ajustes": {...}} cambia esos; {"restablecer": true} vuelve a los de por defecto;
    {"principal": "x.tex"} cambia el documento principal del proyecto abierto. Si algo no vale, no se guarda nada."""
    cambios, principal = b.get("ajustes", {}), b.get("principal")
    if b.get("restablecer") is True and cambios:
        raise ApiError(400, "No se puede restablecer y cambiar ajustes a la vez.")
    pr = None
    if principal is not None:
        pr = _proyecto_de(cliente)
        if not pr:
            raise ApiError(412, "El documento principal solo se puede cambiar con el proyecto abierto en esta pestaña. "
                           "Recarga la página", otro_proyecto=True)
        try:
            cand = proyectos.candidatos(pr[0])
        except OSError as e:
            raise ApiError(400, f"No se puede leer la carpeta del proyecto: {e}")
        if principal not in cand:
            raise ApiError(400, "Documento principal: elige uno de estos: " + ", ".join(cand) + "."
                           if cand else "Documento principal: en la carpeta no hay ningún .tex con \\documentclass.")
        if principal == pr[1]:
            pr = None
    cambiado = False
    try:
        with editar_config() as cfg:
            if b.get("restablecer") is True:
                ajustes.restablecer(cfg)
            elif cambios or not pr:
                ajustes.aplicar(cfg, cambios)   # Fallo -> 400 y no se escribe nada
            if pr:
                # ApiError (compilando, u otro proyecto abierto entretanto) -> tampoco se escribe nada
                abrir_proyecto(pr[0], principal, solo_si=cliente)
                cambiado = True
                proyectos.apuntar(cfg, pr[0], principal)
    except BaseException:
        if cambiado:   # no se pudo guardar config.json: el proyecto vuelve al documento de antes
            try:
                abrir_proyecto(pr[0], pr[1], solo_si=cliente)
            except ApiError:
                pass
        raise
    return _respuesta_ajustes(leer_config(), cliente)


def api_miktex_autoinstalar(b):
    """Cambia la configuración de MiKTeX: solo si la interfaz confirma que el usuario lo ha pedido."""
    if b.get("confirmado") is not True:
        raise ApiError(400, "Hay que confirmar el cambio en la configuración de MiKTeX.")
    return diagnostico.arreglar_autoinstalar()


# ------------------------------------------------------------ arreglos automaticos
ARREGLOS = {}   # id -> propuesta completa (con los sha internos); el cliente solo manda el id


def _publica(p):
    return {k: v for k, v in p.items() if k != "sha"}


def _sin_compilar():
    if BUILD_LOCK.locked():
        raise ApiError(409, "Hay una compilación en curso: espera a que termine.")


def api_arreglos_proponer(b):
    """Propuestas para lo que dejo la ultima compilacion (build/status.json) + arreglos que se pueden deshacer."""
    st, _ = _estado_ultima_build()
    props = arreglos.proponer(ROOT, PRINCIPAL, st) if st else []
    ARREGLOS.clear()
    ARREGLOS.update({p["id"]: p for p in props})
    return {"arreglos": [_publica(p) for p in props], "historial": arreglos.historial(ROOT)}


def api_arreglos_aplicar(b):
    if b.get("confirmado") is not True:
        raise ApiError(400, "Hay que confirmar el arreglo antes de aplicarlo.")
    p = ARREGLOS.get(b.get("id"))
    if not p:
        raise ApiError(404, "Ese arreglo ya no está disponible: vuelve a compilar para recalcularlo.")
    _sin_compilar()
    for c in p["cambios"]:
        safe_rel(c["fichero"])
    try:
        r = arreglos.aplicar(ROOT, p)
    except arreglos.ErrorArreglo as e:
        raise ApiError(e.codigo, e.mensaje)
    ARREGLOS.pop(p["id"], None)
    return dict(r, historial=arreglos.historial(ROOT))


def api_arreglos_deshacer(b):
    _sin_compilar()
    try:
        r = arreglos.deshacer(ROOT, b.get("id"))
    except arreglos.ErrorArreglo as e:
        raise ApiError(e.codigo, e.mensaje)
    return dict(r, historial=arreglos.historial(ROOT))


def api_informe(b):
    """Informe de la ultima compilacion para pegarlo a Claude. {guardar?: bool} -> {markdown, ruta?}"""
    guardar = b.get("guardar")
    if guardar is not None and not isinstance(guardar, bool):
        raise ApiError(400, "«guardar» debe ser verdadero o falso.")
    _sin_compilar()
    st, _ = _estado_ultima_build()
    if st is None:
        raise ApiError(404, "Todavía no hay una compilación: compila antes de generar el informe.")
    props = arreglos.proponer(ROOT, PRINCIPAL, st)
    md = informe.generar_desde_build(ROOT, PRINCIPAL, props)
    if md is None:
        raise ApiError(404, "Todavía no hay una compilación: compila antes de generar el informe.")
    r = {"markdown": md}
    if guardar:
        try:
            r["ruta"] = informe.guardar(ROOT, md)
        except OSError as e:
            raise ApiError(500, f"No se pudo guardar el informe: {e}")
    return r


def api_actualizar_aplicar():
    try:
        return actualizar.aplicar(APP)
    except actualizar.ErrorActualizar as e:
        raise ApiError(409, str(e))


def api_git_iniciar():
    """Historial de versiones para un proyecto que no lo tiene."""
    if git_tesis("rev-parse", "--show-prefix")[0] == 0:
        raise ApiError(409, "Este proyecto ya tiene historial.")
    rc, out, err = git_tesis("init", "-q")
    if rc != 0:
        raise ApiError(500, "git: " + (err or out).strip()[-1000:])
    return {"ok": True}


def api_git_cambios():
    rc, out, err = run_proc(["git", "rev-parse", "--show-prefix"], 60, env=dict(ENV, LC_ALL="C"))
    if rc != 0 and "not a git repository" in err:
        return {"sin_git": True, "cambios": []}
    if rc == 0 and out.strip():
        raise ApiError(409, "La carpeta del proyecto está dentro de otro repositorio de git. Guarda las versiones desde allí.")
    rc, out, err = git_tesis("status", "--porcelain=v1", "-z", "-uall")
    if rc != 0:
        raise ApiError(500, "git: " + (err or out).strip()[-1000:])
    cambios = leer_estado_git(out)
    for c in cambios:
        try:
            c["bytes"] = (ROOT / c["ruta"]).stat().st_size
        except OSError:
            c["bytes"] = None
    return {"cambios": cambios}


def api_git_commit(b):
    """Commit solo de las rutas elegidas; lo demas (incluido lo ya preparado) queda como estaba."""
    msg = (b.get("mensaje") or "").strip()
    if not msg:
        raise ApiError(400, "mensaje vacío")
    rutas = b.get("rutas")
    if not isinstance(rutas, list) or not rutas or not all(isinstance(r, str) for r in rutas):
        raise ApiError(400, "elige al menos un fichero")
    actuales = {c["ruta"]: c for c in api_git_cambios()["cambios"]}
    ajenas = [r for r in rutas if r not in actuales]
    if ajenas:
        raise ApiError(409, "la lista de cambios ya no es la misma; vuelve a abrir el diálogo: "
                       + ", ".join(ajenas[:5]))
    todas = list(rutas) + [actuales[r]["origen"] for r in rutas
                           if actuales[r]["estado"] == "renombrado" and actuales[r].get("origen")]
    nuevas = [r for r in rutas if actuales[r]["sin_seguimiento"]]
    if nuevas:
        rc, o, e = git_tesis("add", "-N", rutas=nuevas)
        if rc != 0:
            return {"ok": False, "salida": (o + e)[-2000:]}
    rc, o, e = git_tesis("commit", "--only", "-m", msg, rutas=todas)
    if rc != 0 and nuevas:   # deja los ficheros nuevos como estaban: sin seguimiento
        git_tesis("reset", "-q", rutas=nuevas)
    return {"ok": rc == 0, "salida": (o + e)[-2000:]}


# ------------------------------------------------------------ HTTP
SIN_PROYECTO = {"/api/inicio", "/api/config", "/api/proyecto_abrir", "/api/proyecto_nuevo", "/api/proyecto_olvidar",
                "/api/plantilla", "/api/elegir_carpeta", "/api/elegir_zip", "/api/zip_abrir",
                "/api/actualizar_estado", "/api/actualizar_aplicar", "/api/diagnostico",
                "/api/ajustes", "/api/miktex_autoinstalar"}   # funcionan sin proyecto abierto


class Handler(BaseHTTPRequestHandler):
    server_version = "EditorTesis"

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, data, ctype, extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _seguridad(self, url, q):
        """Host, Origin y token. Devuelve True si pasa; si no, ya respondio 403."""
        ok_hosts = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
        if self.headers.get("Host", "") not in ok_hosts:
            self._json(403, {"error": "Host no permitido"})
            return False
        origin = self.headers.get("Origin")
        if origin is not None and origin not in {f"http://{h}" for h in ok_hosts}:
            self._json(403, {"error": "Origin no permitido"})
            return False
        tok = None
        if url.path == "/api/recurso":   # <img>/<iframe> no envian cabeceras: token por ?t= como /pdf
            tok = self.headers.get("X-Token") or q.get("t", [""])[0]
        elif url.path.startswith("/api/"):
            tok = self.headers.get("X-Token", "")
        elif url.path == "/pdf":
            tok = self.headers.get("X-Token") or q.get("t", [""])[0]
        if tok is not None and not hmac.compare_digest(tok.encode(), TOKEN.encode()):
            self._json(403, {"error": "token no válido"})
            return False
        return True

    def _estatico(self, path):
        rel = "index.html" if path == "/" else path[len("/static/"):] \
            if path.startswith("/static/") else None
        if rel is None:
            return self._json(404, {"error": "no existe"})
        partes = [x for x in rel.replace("\\", "/").split("/") if x not in ("", ".")]
        if not partes or any(c == ".." or re.match(r"^[A-Za-z]:", c) for c in partes):
            return self._json(400, {"error": "ruta no permitida"})
        full = (STATIC / Path(*partes)).resolve()
        try:
            full.relative_to(STATIC.resolve())
        except ValueError:
            return self._json(400, {"error": "ruta no permitida"})
        if not full.is_file():
            return self._json(404, {"error": "no existe"})
        ctype = mimetypes.guess_type(full.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        self._send(200, full.read_bytes(), ctype)

    def _body(self, limite=MAX_BODY):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ApiError(400, "Content-Length no válido")
        if n > limite:
            raise ApiError(413, "cuerpo demasiado grande")
        if n == 0:
            return {}
        try:
            b = json.loads(self.rfile.read(n).decode("utf-8"))
        except ValueError:
            raise ApiError(400, "JSON no válido")
        if not isinstance(b, dict):
            raise ApiError(400, "se esperaba un objeto JSON")
        return b

    def _dispatch(self, metodo):
        url = urlparse(self.path)
        q = parse_qs(url.query)
        if not self._seguridad(url, q):
            return
        p = url.path
        try:
            if metodo == "GET" and (p == "/" or p.startswith("/static/")):
                return self._estatico(p)
            # El cuerpo se lee siempre: rechazar sin leerlo corta la conexion y el aviso no llega
            self.cuerpo = self._body(MAX_BODY_PNG if p == "/api/import_png" else MAX_BODY) if metodo == "POST" else {}
            if p in SIN_PROYECTO:
                return self._responder(self._ruta_inicio(metodo, p))
            if p != "/pdf" and not p.startswith("/api/"):
                raise ApiError(404, "ruta no encontrada")
            if metodo == "POST" and p == "/api/chat":
                return self._chat()
            with usar_proyecto(self.headers.get("X-Proyecto") or q.get("p", [""])[0]):
                self._con_proyecto(metodo, p, q)
        except ApiError as e:
            self._json(e.code, {"error": e.msg, **e.extra})
        except (BrokenPipeError, ConnectionError):
            pass
        except PermissionError as e:
            self._error_permiso(e)
        except Exception as e:  # no tumbar el servidor por un fallo de un endpoint
            try:
                self._json(500, {"error": f"{type(e).__name__}: {e}"})
            except Exception:
                pass

    def _chat(self):
        """Respuesta en directo, una línea JSON por evento. El proyecto solo se ocupa al preparar la pregunta."""
        with usar_proyecto(self.headers.get("X-Proyecto", "")):
            tesis = es_tesis()
        try:
            eventos = chat.conversar(*chat.preparar(self.cuerpo, tesis))
            primero = next(eventos)
        except chat.Fallo as e:
            raise ApiError(e.code, e.msg)
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            while primero:
                self.wfile.write(json.dumps(primero, ensure_ascii=False).encode("utf-8") + b"\n")
                self.wfile.flush()
                primero = next(eventos, None)
        except OSError:
            pass            # el navegador ha cortado
        finally:
            eventos.close()

    def _responder(self, r):
        if r is None:
            raise ApiError(404, "ruta no encontrada")
        code, obj = r if isinstance(r, tuple) else (200, r)
        self._json(code, obj)

    def _ruta_inicio(self, m, p):
        if m == "GET":
            return {"/api/inicio": api_inicio,
                    "/api/actualizar_estado": api_actualizar_estado,
                    "/api/diagnostico": lambda: api_diagnostico(self.headers.get("X-Proyecto", "")),
                    "/api/ajustes": lambda: api_ajustes_get(self.headers.get("X-Proyecto", "")),
                    "/api/config": lambda: {"python_figuras": leer_config().get("python_figuras")}}.get(p, lambda: None)()
        b = self.cuerpo
        return {
            "/api/config": lambda: api_config_post(b),
            "/api/ajustes": lambda: api_ajustes_post(b, self.headers.get("X-Proyecto", "")),
            "/api/miktex_autoinstalar": lambda: api_miktex_autoinstalar(b),
            "/api/proyecto_abrir": lambda: api_proyecto_abrir(b),
            "/api/proyecto_nuevo": lambda: api_proyecto_nuevo(b),
            "/api/proyecto_olvidar": lambda: api_proyecto_olvidar(b),
            "/api/plantilla": lambda: api_plantilla(b),
            "/api/elegir_carpeta": api_elegir_carpeta,
            "/api/elegir_zip": api_elegir_zip,
            "/api/zip_abrir": lambda: api_zip_abrir(b),
            "/api/actualizar_aplicar": api_actualizar_aplicar,
        }.get(p, lambda: None)()

    def _error_permiso(self, e):
        if not e.filename:
            return self._json(500, {"error": f"{type(e).__name__}: {e}"})
        self._json(423, {"error": f"Windows no deja usar {Path(e.filename2 or e.filename).name}: "
                                  "es de solo lectura o lo tiene abierto otro programa"})

    def _con_proyecto(self, metodo, p, q):
        if metodo == "GET" and p == "/pdf":
            return self._send(200, pdf_visible().read_bytes(), "application/pdf")
        if metodo == "GET" and p == "/api/word":
            return self._send(200, word_exportado(),
                              "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        if metodo == "GET" and p == "/api/zip":
            datos, avisos = zip_proyecto()
            return self._send(200, datos, "application/zip", {"X-Avisos": json.dumps(avisos)})   # solo ASCII
        if metodo == "GET" and p == "/api/recurso":
            datos, ctype = recurso_bytes(q)
            return self._send(200, datos, ctype, {"X-Content-Type-Options": "nosniff"})
        self._responder(self._ruta(metodo, p, q))

    def _ruta(self, m, p, q):
        if m == "GET":
            return {
                "/api/tree": api_tree,
                "/api/completions": api_completions,
                "/api/bib_firma": api_bib_firma,
                "/api/search": lambda: api_search(q),
                "/api/definicion": lambda: api_definicion(q),
                "/api/todos": api_todos,
                "/api/recursos": api_recursos,
                "/api/wordcount": api_wordcount,
                "/api/esquema_proyecto": api_esquema_proyecto,
                "/api/file": lambda: api_file_get(q),
                "/api/filestat": lambda: api_filestat(q),
                "/api/historial": lambda: api_historial(q),
                "/api/historial_ver": lambda: api_historial_ver(q),
                "/api/git_cambios": lambda: con_ficheros(api_git_cambios),   # git status reescribe el indice
                "/api/pdf_info": lambda: {"pdf": info_pdf()},
                "/api/synctex_ver": lambda: api_synctex_ver(q),
                "/api/synctex_editar": lambda: api_synctex_editar(q),
                "/api/chat_estado": chat.estado,
            }.get(p, lambda: None)()
        if m == "POST":
            b = self.cuerpo
            return {
                "/api/file": lambda: api_file_post(b),
                "/api/respaldo": lambda: api_respaldo(b),
                "/api/copia": lambda: api_copia(b),
                "/api/reemplazar": lambda: api_reemplazar(b),
                "/api/reemplazar_deshacer": lambda: api_reemplazar_deshacer(b),
                "/api/renombrar_clave_previa": lambda: api_renombrar_clave_previa(b),
                "/api/renombrar_clave": lambda: api_renombrar_clave(b),
                "/api/fichero_nuevo": lambda: api_fichero_nuevo(b),
                "/api/renombrar": lambda: api_renombrar(b),
                "/api/motor": lambda: api_motor(b),
                "/api/build": lambda: api_build(b),
                "/api/arreglos/proponer": lambda: api_arreglos_proponer(b),
                "/api/arreglos/aplicar": lambda: api_arreglos_aplicar(b),
                "/api/arreglos/deshacer": lambda: api_arreglos_deshacer(b),
                "/api/informe": lambda: api_informe(b),
                "/api/build_cancel": api_build_cancel,
                "/api/word": api_word,
                "/api/check_refs": api_check_refs,
                "/api/antes_entregar": api_antes_entregar,
                "/api/sumatra": api_sumatra,
                "/api/table": lambda: con_ficheros(api_table, b),
                "/api/figure": lambda: api_figure(b),
                "/api/import_png": lambda: con_ficheros(api_import_png, b),
                "/api/git_commit": lambda: con_ficheros(api_git_commit, b),
                "/api/git_iniciar": lambda: con_ficheros(api_git_iniciar),
                "/api/copia_carpeta": lambda: api_copia_carpeta(b),
                "/api/copia_seguridad": api_copia_seguridad,
                "/api/chat_cancelar": chat.Charla.cancelar,
            }.get(p, lambda: None)()
        return None

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_HEAD(self):
        self._dispatch("GET")


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False


def cerrar(srv):
    """Limpieza al salir: matar los procesos en marcha."""
    kill_all()
    try:
        srv.server_close()
    except Exception:
        pass


def main(port=8765, open_browser=True):
    global PORT
    PORT = port
    try:
        srv = Servidor(("127.0.0.1", port), Handler)
    except OSError as e:
        print(f"No se pudo abrir el puerto {port}: {e}", file=sys.stderr)
        return 1
    url = f"http://127.0.0.1:{port}/?t={TOKEN}"
    print(f"Editor de la tesis en {url}\nCtrl+C para cerrar.", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        print("\nCerrando...", flush=True)
    finally:
        cerrar(srv)
    return 0
