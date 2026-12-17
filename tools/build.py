#!/usr/bin/env python3
"""Compila la tesis: lualatex -> biber -> makeglossaries-lite -> lualatex (xN).

Uso: py tools\\build.py [--quiet] [--json] [--clean] [--view] [--max-passes N]
                        [--fresh] [--only capitulos/NN_nombre] [--sin-imagenes]
Escribe build/status.json siempre. Exit 0 si ok, 1 si error, 2 si ya hay otra en curso.
build/ultimo_ok.pdf es siempre el ultimo PDF completo: un error no lo toca.
--sin-imagenes deja un recuadro del mismo tamanio en cada imagen de una figura.
--fresh borra antes los auxiliares (conserva ultimo_ok.*); --clean borra todo build/.
--only escribe sus auxiliares en build/.solo/ para no ensuciar los de la compilacion completa; el PDF
resultante se publica igualmente en build/main.pdf.
"""
import argparse
import hashlib
import os
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

from trabajo_win import Trabajo

# El editor indica el proyecto abierto; desde la consola es la tesis
ROOT = Path(os.environ.get("EDITOR_PROYECTO") or Path(__file__).resolve().parent.parent).resolve()
PRINCIPAL = os.environ.get("EDITOR_PRINCIPAL") or "main.tex"
BUILD = ROOT / "build"
SOLO = ".solo"   # oculta: ninguna carpeta del proyecto puede llamarse asi
JOB = "main"
_modo = {"solo": False}


def _tiempo_maximo():
    """Segundos por paso: el ajuste «Tiempo máximo de compilación» del editor, o 300."""
    try:
        t = int(os.environ.get("EDITOR_TIMEOUT") or 300)
    except ValueError:
        return 300
    return t if 60 <= t <= 3600 else 300


TIMEOUT = _tiempo_maximo()
# En TeX Live evita que TeX parta las lineas del log; MiKTeX lo ignora (ver unir_lineas)
ENV = dict(os.environ, max_print_line="10000", error_line="254", half_error_line="238")
SUMATRA = str(Path(__file__).resolve().parents[2] / "tools_ext" / "SumatraPDF" / "SumatraPDF-3.6.1-64.exe")


def carpeta_aux():
    """Donde escribe LaTeX: build/, o build/.solo/ al compilar solo un capitulo."""
    return BUILD / SOLO if _modo["solo"] else BUILD


def run(cmd, label, cwd=ROOT):
    """Ejecuta capturando salida (evita cuelgues por consola heredada). Si este proceso
    muere o se agota el tiempo, mueren tambien los hijos."""
    try:
        p = subprocess.Popen(
            cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            env=ENV, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return -1, (f"No se encuentra el ejecutable: {cmd[0]}. En el editor, abre «Diagnóstico del entorno» "
                    "(Ctrl+K y escribe «diagnóstico») para ver cómo arreglarlo.")
    t = Trabajo(p)
    try:
        out, _ = p.communicate(timeout=TIMEOUT)
        return p.returncode, out or ""
    except subprocess.TimeoutExpired:
        t.matar()
        p.kill()
        p.communicate()
        return -1, (f"{label} superó {TIMEOUT} s y se ha detenido. Puede haber un bucle infinito "
                    "en una macro.")
    finally:
        t.cerrar()


# Modo draft de graphicx solo dentro de las figuras: la portada y la ficha se ven igual
SIN_IMAGENES = "".join(f"\\AddToHook{{env/{e}/begin}}{{\\setkeys{{Gin}}{{draft}}}}" for e in (
    "figure", "figure*", "wrapfigure", "sidewaysfigure"))


def entrada_tex(only=None, sin_imagenes=False):
    """Argumento final de LaTeX. Con only, \\includeonly va en la linea de ordenes, y lo mismo
    las ordenes de sin_imagenes: main.tex no se modifica nunca."""
    antes = SIN_IMAGENES if sin_imagenes else ""
    if not only:
        return antes + f"\\input{{{PRINCIPAL}}}" if antes or PRINCIPAL != "main.tex" else PRINCIPAL
    if not re.fullmatch(r"[\w ./-]+", only) or ".." in only:
        raise ValueError(f"capitulo no valido: {only}")
    return f"{antes}\\includeonly{{{only}}}\\input{{{PRINCIPAL}}}"


def motor():
    """LuaLaTeX, salvo que el documento pida otro con '% !TEX program = pdflatex' al principio."""
    try:
        inicio = (ROOT / PRINCIPAL).read_text(encoding="utf-8-sig", errors="replace")[:2000]
    except OSError:
        inicio = ""
    m = re.search(r"^%\s*!TEX\s+(?:TS-)?program\s*=\s*(pdflatex|xelatex|lualatex)\s*$", inicio, re.M | re.I)
    return m.group(1).lower() if m else "lualatex"


def carpetas_include():
    """\\include{capitulos/x} escribe build/capitulos/x.aux: la carpeta tiene que existir."""
    for f in ROOT.rglob("*.tex"):
        rel = f.parent.relative_to(ROOT)
        if rel.parts and rel.parts[0] not in ("build", "tools") and not any(x.startswith(".") for x in rel.parts):
            (carpeta_aux() / rel).mkdir(parents=True, exist_ok=True)


def bibtex():
    """Documentos con \\bibliography{...} en vez de biblatex. -> avisos (sus fallos no impiden ver el PDF)."""
    rc, out = run(["bibtex", f"-include-directory={ROOT}", JOB], "bibtex", cwd=carpeta_aux())
    if rc == -1:
        return [out]
    return ["bibtex: " + ln.strip() for ln in out.splitlines()
            if ln.startswith(("Warning--", "I couldn't", "I found no")) or "---line" in ln]


def lualatex(only=None, sin_imagenes=False):
    """Sin -halt-on-error: sigue tras un error y los da todos de una vez. El PDF que deja entonces no vale."""
    m = motor()
    return run([
        m, f"-output-directory={carpeta_aux().relative_to(ROOT).as_posix()}", "-synctex=1", "-file-line-error",
        "-interaction=nonstopmode", f"-jobname={JOB}", entrada_tex(only, sin_imagenes),
    ], m)


def read_log():
    p = carpeta_aux() / f"{JOB}.log"
    return p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""


RE_ERROR = re.compile(r"^(?:\./)?((?:[A-Za-z]:)?[^\s:][^:]*\.[A-Za-z]\w*):(\d+): (.*)$")
RE_NO_UNIR = re.compile(r"^(?:\./)?(?:[A-Za-z]:)?[^\s:][^:]*\.[A-Za-z]\w*:\d+: |^! |^l\.\d+ |^Overfull|^Underfull")
MAX_LINEA_LOG = 79
MAX_ERRORES = 10   # los demas suelen ser consecuencia de los primeros


def unir_lineas(log):
    """Une las lineas que TeX parte a 79 caracteres (cuenta caracteres o bytes segun el motor)."""
    res, abierta = [], False
    for ln in log.splitlines():
        if abierta and ln and not RE_NO_UNIR.match(ln):
            res[-1] += ln
        else:
            res.append(ln)
        abierta = MAX_LINEA_LOG in (len(ln), len(ln.encode("utf-8")))
    return res


# Avisos que salen solo porque, con un error, no se llega a biber ni a la segunda pasada
RE_PENDIENTE = re.compile(r"Empty bibliography|There were undefined|[Rr]erun|\(re\)run|rerunfilecheck")


def es_generado(fichero):
    """Fichero que escribe la propia compilacion (no lo edita el autor)."""
    return re.search(r"(?:^|/)build/|\.(?:aux|toc|lof|lot|out|bbl|acr|gls|glo|acn)$", fichero) is not None


def abierto(lines, i, sep):
    """Texto que quedo sin cerrar (LaTeX lo escribe justo antes del error i), con sep delante; o ''."""
    return sep + lines[i - 1].strip()[:200] if i > 1 and lines[i - 2].startswith("Runaway ") else ""


def parse_log(log):
    res = {"errores": [], "avisos": [], "citas_indefinidas": [],
           "refs_indefinidas": [], "overfull": 0, "paginas": None}
    lines = unir_lineas(log)
    falta = ""   # fichero que LaTeX no encuentra: lo dice sin linea y luego se para con «Emergency stop»
    for i, ln in enumerate(lines):
        if ln.startswith("! LaTeX Error: File"):
            falta = ln[2:].strip()
        m = RE_ERROR.match(ln)
        if m:
            fich, msg = m.group(1), m.group(3).strip()
            if msg == "Emergency stop." and falta:
                msg, falta = falta, ""
            if msg.startswith("==> Fatal") or (msg == "Emergency stop." and res["errores"]):
                continue
            if fich.startswith("uild/"):   # MiKTeX pierde la primera letra de build/
                fich = "b" + fich
            if "I can't write on file" in msg and ".pdf" in msg:
                msg = ("No se puede escribir el PDF: otro programa lo tiene abierto (por ejemplo, "
                       "Adobe Reader). Ciérralo y vuelve a compilar.")
            else:
                ctx = next((x for x in lines[i + 1:i + 12] if re.match(r"l\.\d+ ", x) or RE_ERROR.match(x)), "")
                ctx = "" if RE_ERROR.match(ctx) else ctx   # ya es el error siguiente
                if ctx:
                    msg += " | " + ctx.strip()
                if ctx and msg.startswith("Undefined control sequence") and re.match(r"\\\S+ .*->", lines[i + 1]):
                    msg += "\n" + lines[i + 1].strip()   # la orden que falla esta dentro de otra
                msg += abierto(lines, i, "\n" if ctx else " | ")
            e = {"fichero": fich, "linea": int(m.group(2)), "mensaje": msg}
            if e not in res["errores"]:   # LaTeX repite el mismo, p. ej., en cada uso de un titulo
                res["errores"].append(e)
            continue
        if ln.startswith("Overfull \\hbox"):
            res["overfull"] += 1
            continue
        m = re.search(r"(Citation|Reference) [`']([^']+)'.*undefined", ln)
        if m:
            res["citas_indefinidas" if m.group(1) == "Citation" else "refs_indefinidas"].append(m.group(2))
        elif "Warning" in ln:
            res["avisos"].append(ln.strip())
        m = re.fullmatch(r"No file (.+\.tex)\.", ln.strip())   # LaTeX sigue sin dar error
        if m:
            res["avisos"].append(f"No se encuentra {m.group(1)}: el PDF sale sin ese texto.")
        m = re.search(r"Output written on .*\((\d+) pages?", ln)
        if m:
            res["paginas"] = int(m.group(1))
    # Errores sin formato file-line-error: LaTeX ya no tenia ningun fichero abierto
    for i, ln in enumerate(lines):
        msg = ln[2:].strip()
        if ln.startswith("! ") and not msg.startswith(("==> Fatal", "LaTeX Error: File")) and (
                msg != "Emergency stop." or not res["errores"]):
            res["errores"].append({"fichero": "", "linea": 0, "mensaje": msg + abierto(lines, i, " | ")})
    return res


def errores_biber(out):
    """Errores de biber con el .bib y la linea del original (biber cita una copia temporal)."""
    m = re.findall(r"Looking for bibtex file '([^']+)'", out)
    bib = m[-1].replace("\\", "/") if m else ""
    inicio = re.search(r"possible runaway string started at line (\d+)", out)
    res = []
    for ln in out.splitlines():
        m = re.search(r"ERROR - (.*)", ln)
        if not m:
            continue
        msg = m.group(1)
        d = re.search(r"BibTeX subsystem: .*?, line (\d+), (.*)", msg)
        if d and inicio:
            n = int(inicio.group(1))
            res.append({"fichero": bib, "linea": n, "mensaje":
                        f"biber: falta cerrar una llave o comillas abiertas en la línea {n}. {d.group(2)}"})
        elif d:
            res.append({"fichero": bib, "linea": int(d.group(1)), "mensaje": "biber: " + d.group(2)})
        else:
            res.append({"fichero": "", "linea": 0, "mensaje": "biber: " + msg})
    return res or [{"fichero": "", "linea": 0, "mensaje": "biber falló: " + out.strip()[-500:]}]


def linea_de(rel, patron):
    """Primera linea de un fichero de la tesis que cumple el patron, o 0."""
    try:
        for n, ln in enumerate((ROOT / rel).read_text(encoding="utf-8-sig", errors="replace").splitlines(), 1):
            if re.search(patron, ln):
                return n
    except OSError:
        pass
    return 0


def situar_en_origen(e):
    """Un error en un fichero generado se lleva, si se puede, a la fuente que lo produjo."""
    fich, ext = e["fichero"], Path(e["fichero"]).suffix
    if not es_generado(fich):
        return e
    if ext == ".bbl" and not (ROOT / "bib/tesis.bib").is_file():
        bibs = [f.relative_to(ROOT).as_posix() for f in ROOT.rglob("*.bib") if "build" not in f.parts]
    else:
        bibs = ["bib/tesis.bib"]
    try:
        previas = (ROOT / fich).read_text(encoding="utf-8", errors="replace").splitlines()[:e["linea"]]
    except OSError:
        previas = []
    for exts, marca, fuente, patron in (
            ((".acr", ".gls"), r"\\glossentry\{([^}]+)\}", "glosario/siglas.tex",
             r"\\new(?:acronym|glossaryentry)\b.*\{%s\}"),
            ((".bbl",), r"\\entry\{([^}]+)\}", "bib/tesis.bib", r"^\s*@\w+\s*[{(]\s*%s\s*,")):
        if ext not in exts:
            continue
        claves = [m.group(1) for ln in previas for m in re.finditer(marca, ln)]
        n = 0
        for fuente in (bibs if ext == ".bbl" else [fuente]) if claves else ():
            n = linea_de(fuente, patron % re.escape(claves[-1]))
            if n:
                break
        if n:
            return {"fichero": fuente, "linea": n,
                    "mensaje": f"Error en la entrada '{claves[-1]}': {e['mensaje']}"}
    pista = {".toc": "el título de una sección", ".lof": "el pie de una figura", ".lot": "el pie de una tabla",
             ".out": "el título de una sección"}.get(ext)
    msg, barra, codigo = e["mensaje"].partition(" | ")
    return {**e, "mensaje": msg + (f" (viene de {pista})" if pista else "")
            + " · Corrige el origen y vuelve a compilar." + barra + codigo}


def leer_aux():
    try:
        return (carpeta_aux() / f"{JOB}.aux").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def has_content(path):
    return path.exists() and path.stat().st_size > 0 and path.read_text(
        encoding="utf-8", errors="replace").strip() != ""


BUENO = "ultimo_ok"
MARCA = ".en_curso"


def pdf_completo(p):
    try:
        with open(p, "rb") as f:
            f.seek(max(0, p.stat().st_size - 1024))
            return b"%%EOF" in f.read()
    except OSError:
        return False


def copiar(origen, destino):
    """Copia atomica: el destino es siempre el anterior o el nuevo, nunca uno a medias."""
    fd, tmp = tempfile.mkstemp(dir=str(destino.parent), prefix=".tmp_")
    os.close(fd)
    try:
        shutil.copyfile(origen, tmp)
        for i in range(10):
            try:
                os.replace(tmp, destino)
                return
            except PermissionError:   # el servidor u otro programa lo esta leyendo
                if i == 9:
                    raise
                time.sleep(0.2)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def publicar_solo():
    """El PDF de un solo capitulo (y su synctex) se deja en build/, donde lo busca el editor."""
    if carpeta_aux() == BUILD:
        return
    for ext in (".pdf", ".synctex.gz"):
        try:
            copiar(carpeta_aux() / (JOB + ext), BUILD / (JOB + ext))
        except OSError:
            if ext == ".pdf":
                raise
            try:
                (BUILD / (JOB + ext)).unlink()   # sin synctex nuevo, el viejo no corresponde a este PDF
            except OSError:
                pass


def guardar_bueno(status, only, sin_imagenes=False):
    copiar(BUILD / f"{JOB}.pdf", BUILD / f"{BUENO}.pdf")
    sync = BUILD / f"{JOB}.synctex.gz"
    if sync.exists():
        copiar(sync, BUILD / f"{BUENO}.synctex.gz")
    (BUILD / f"{BUENO}.json").write_text(json.dumps(
        {"fecha": status["timestamp"], "paginas": status["paginas"], "solo": only,
         "sin_imagenes": sin_imagenes}), encoding="utf-8")


def recuperar_bueno():
    """Tras un fallo deja en main.pdf el ultimo PDF completo; si no lo hay, quita el que tiene errores."""
    for ext in (".pdf", ".synctex.gz"):
        try:
            if (BUILD / (BUENO + ext)).exists():
                copiar(BUILD / (BUENO + ext), BUILD / (JOB + ext))
            else:
                (BUILD / (JOB + ext)).unlink()
        except OSError:
            pass


def borrar_auxiliares():
    """Solo lo que genera LaTeX: un proyecto ajeno puede tener otras cosas en su build/."""
    base = carpeta_aux()
    for p in sorted(base.rglob("*"), key=lambda x: -len(x.parts)):
        if base == BUILD and p.relative_to(base).parts[0] == SOLO:
            continue   # la carpeta de solo tiene sus propios auxiliares
        if p.name == MARCA or p.name.startswith(BUENO + "."):
            continue
        if p.is_file() and p.suffix != ".aux" and not p.name.startswith((JOB + ".", "status.json")):
            continue
        try:
            p.rmdir() if p.is_dir() else p.unlink()
        except OSError:
            pass


# ------------------------------------------------------------ que pasos hacen falta
# Lo que LaTeX escribe pero no vuelve a leer. biber y makeglossaries llevan su propia cuenta en PASOS
NO_LEE = {".log", ".pdf", ".gz", ".blg", ".alg", ".glg", ".ilg", ".ist", ".bcf", ".acn", ".glo", ".json"}
PASOS = f"{JOB}.pasos.json"


def huella(p):
    """Los comentarios de un .ist no cuentan: llevan la fecha del dia. None si no se puede leer."""
    try:
        datos = p.read_bytes()
    except OSError:
        return None
    if p.suffix == ".ist":
        datos = b"\n".join(x for x in datos.splitlines() if not x.startswith(b"%"))
    return hashlib.sha256(datos).hexdigest()


def huellas_latex():
    """Si una pasada los deja como estaban, repetirla daria el mismo PDF."""
    base = carpeta_aux()
    return {str(p): huella(p) for p in base.rglob("*")
            if p.is_file() and p.suffix not in NO_LEE and p.name != MARCA
            and not (base == BUILD and p.relative_to(base).parts[0] == SOLO)}


def huellas_biber():
    """-> (entradas, salidas)."""
    try:
        bcf = (carpeta_aux() / f"{JOB}.bcf").read_text(encoding="utf-8", errors="replace")
    except OSError:
        bcf = ""
    bibs = [ROOT / b for b in re.findall(r"<bcf:datasource[^>]*>([^<]+)</bcf:datasource>", bcf)]
    return [huella(p) for p in (carpeta_aux() / f"{JOB}.bcf", *bibs)], [huella(carpeta_aux() / f"{JOB}.bbl")]


def huellas_glosarios():
    """-> (entradas, salidas). El .aux dice que ficheros usa cada glosario."""
    aux = leer_aux()
    tipos = re.findall(r"^\\@newglossary\{[^}]*\}\{[^}]*\}\{([^}]*)\}\{([^}]*)\}", aux, re.M)
    orden = re.findall(r"^\\@(?:istfilename|glsorder)\{.*", aux, re.M)
    base = carpeta_aux()
    return ([huella(base / f"{JOB}.ist"), *orden] + [huella(base / f"{JOB}.{e}") for _, e in tipos],
            [huella(base / f"{JOB}.{s}") for s, _ in tipos])


def leer_pasos():
    try:
        d = json.loads((carpeta_aux() / PASOS).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def ya_hecho(paso, huellas):
    """El paso acabo bien con estas mismas entradas y su resultado sigue intacto. Ante la duda, no."""
    previo = leer_pasos().get(paso)
    entradas, salidas = huellas
    return (isinstance(previo, dict) and None not in entradas and any(salidas)
            and [previo.get("entradas"), previo.get("salidas")] == [entradas, salidas])


def anotar_paso(paso, huellas, avisos=()):
    d = leer_pasos()
    d[paso] = {"entradas": huellas[0], "salidas": huellas[1], "avisos": list(avisos)}
    (carpeta_aux() / PASOS).write_text(json.dumps(d), encoding="utf-8")


class Turno:
    """Una sola compilacion a la vez, y memoria de si la anterior acabo bien.

    El fichero queda bloqueado mientras dura la compilacion (Windows lo libera si el proceso
    muere). Si al tomarlo tiene contenido, la anterior se interrumpio o dejo auxiliares daniados.
    Un solo capitulo comparte el bloqueo pero lleva su propia marca, en build/.solo/, y no toca la de la completa.
    completa_sucia: la marca de la completa, sea cual sea la compilacion que empieza."""
    def __init__(self, solo=False):
        self.solo = solo
        self.fd = os.open(BUILD / MARCA, os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0))
        try:
            if sys.platform == "win32":
                import msvcrt
                msvcrt.locking(self.fd, msvcrt.LK_NBLCK, 1)
        except OSError:
            os.close(self.fd)
            raise
        self.completa_sucia = bool(os.read(self.fd, 1))
        os.lseek(self.fd, 0, os.SEEK_SET)
        if solo:
            marca = carpeta_aux() / MARCA
            marca.parent.mkdir(parents=True, exist_ok=True)
            self.sucio = marca.exists()
            marca.write_bytes(b"1")
        else:
            self.sucio = self.completa_sucia
            os.write(self.fd, b"1")

    def soltar(self, limpio):
        if limpio:
            if self.solo:
                try:
                    (carpeta_aux() / MARCA).unlink()
                except OSError:
                    pass
            else:
                os.ftruncate(self.fd, 0)
        os.close(self.fd)


# Lo que un solo capitulo necesita de los demas: numeros, paginas, indices, bibliografia y siglas ya hechos
SEMILLA = {".aux", ".toc", ".lof", ".lot", ".out", ".bbl", ".acr", ".gls"}


def sembrar_solo(turno):
    """Un solo capitulo parte de lo que dejo la ultima compilacion completa (con \\includeonly, LaTeX lee
    de los demas capitulos su .aux), pero escribe en su carpeta: build/ no se toca. Solo se copia lo que la
    completa ha escrito despues de la ultima copia. Si la completa quedo interrumpida, sus auxiliares no valen."""
    if not turno.solo:
        return
    if turno.completa_sucia:   # no se parte de nada viejo ni de lo que quedo a medias
        borrar_auxiliares()
        return ["La compilación completa anterior quedó interrumpida: este capítulo se compila sin sus números y "
                "referencias a los demás. Compila todo para recuperarlos."]
    destino = carpeta_aux()
    for p in BUILD.rglob("*"):
        rel = p.relative_to(BUILD)
        if rel.parts[0] == SOLO or p.suffix not in SEMILLA or not p.is_file():
            continue
        try:
            d = destino / rel
            if d.exists() and d.stat().st_mtime_ns >= p.stat().st_mtime_ns:
                continue   # el de solo es mas reciente que el de la completa: ya parte de el, y no hay que repetir pasadas
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, d)
        except OSError:
            pass


def build(max_passes, only=None, fresh=False, sin_imagenes=False):
    """-> status, o None si ya hay otra compilacion en curso."""
    BUILD.mkdir(exist_ok=True)
    _modo["solo"] = bool(only)
    try:
        turno = Turno(solo=bool(only))
    except OSError:
        _modo["solo"] = False
        return None
    status = {"ok": False, "auxiliares_fiables": False}
    try:
        previo = BUILD / f"{JOB}.pdf"
        if not (BUILD / f"{BUENO}.pdf").exists() and pdf_completo(previo):
            # PDF anterior a la existencia de ultimo_ok.pdf: se conserva antes de que LaTeX lo toque
            fecha = datetime.fromtimestamp(previo.stat().st_mtime).isoformat(timespec="seconds")
            try:
                guardar_bueno({"timestamp": fecha, "paginas": None}, None)
            except OSError:
                pass
        if fresh or turno.sucio:
            borrar_auxiliares()
        viejos = leer_aux() != ""
        avisos = sembrar_solo(turno) or []
        status = compilar(max_passes, only, sin_imagenes, avisos)
        if status.pop("por_auxiliares", False) and viejos:   # restos de la version anterior: una vez mas, desde cero
            borrar_auxiliares()
            avisos = sembrar_solo(turno) or []
            status = compilar(max_passes, only, sin_imagenes, avisos)
            status.pop("por_auxiliares", None)
        return status
    finally:
        turno.soltar(status.pop("auxiliares_fiables"))
        _modo["solo"] = False


def compilar(max_passes, only, sin_imagenes=False, avisos_previos=()):
    t0 = time.time()
    status = {"ok": False, "timestamp": datetime.now().isoformat(timespec="seconds"),
              "segundos": 0, "paginas": None, "errores": [], "avisos": [],
              "citas_indefinidas": [], "refs_indefinidas": [], "overfull": 0}
    extra = list(avisos_previos)  # avisos de herramientas auxiliares

    def finish(fallos=None):
        """fallos: None si todo fue bien; si no, errores propios (lista vacia = buscarlos en el log)."""
        log = read_log()
        r = parse_log(log)
        ok = fallos is None and pdf_completo(carpeta_aux() / f"{JOB}.pdf")
        if ok:
            try:
                publicar_solo()
            except OSError as e:   # el PDF nuevo existe pero el editor seguiria mostrando el anterior
                ok, fallos = False, [{"fichero": "", "linea": 0, "mensaje":
                                      f"El capítulo se compiló, pero no se pudo publicar el PDF en build/{JOB}.pdf: {e}"}]
        del_log = [] if ok or fallos else r["errores"]
        errores = (fallos or []) + del_log
        if not ok and not errores:
            cola = "\n".join([x for x in unir_lineas(log) if x.strip()][-8:])
            errores = [{"fichero": "", "linea": 0,
                        "mensaje": "LaTeX falló sin un error reconocible. Final del log:\n" + cola}]
        # Un auxiliar con el error dentro haria fallar tambien la compilacion siguiente
        generado = any(es_generado(e["fichero"]) for e in del_log)
        status["auxiliares_fiables"] = ok or bool(del_log) and not generado
        status["por_auxiliares"] = generado
        status.update(
            ok=ok, errores=[situar_en_origen(e) for e in errores[:MAX_ERRORES]],
            errores_de_mas=max(0, len(errores) - MAX_ERRORES),
            avisos=[a for a in r["avisos"] if ok or not RE_PENDIENTE.search(a)] + extra,
            citas_indefinidas=sorted(set(r["citas_indefinidas"])),
            refs_indefinidas=sorted(set(r["refs_indefinidas"])),
            overfull=r["overfull"], paginas=r["paginas"] if ok else None)
        if ok:
            try:
                guardar_bueno(status, only, sin_imagenes)
            except OSError as e:
                status["avisos"].append(f"No se pudo actualizar {BUENO}.pdf: {e}")
        else:
            recuperar_bueno()
        status["segundos"] = round(time.time() - t0, 1)
        (BUILD / "status.json").write_text(json.dumps(
            {k: v for k, v in status.items() if k not in ("auxiliares_fiables", "por_auxiliares")},
            ensure_ascii=False, indent=2), encoding="utf-8")
        return status

    def propio(msg):
        return [{"fichero": "", "linea": 0, "mensaje": msg}]

    carpetas_include()
    # El log: si LaTeX no llega a arrancar, no se lee el anterior. Los otros los vuelve a escribir LaTeX si el
    # documento tiene bibliografia o siglas; si ya no las tiene, los viejos harian fallar a biber o a makeglossaries
    for ext in (".log", ".bcf", ".glo", ".acn"):
        try:
            (carpeta_aux() / (JOB + ext)).unlink()
        except OSError:
            pass
    antes = huellas_latex()
    rc, out = lualatex(only, sin_imagenes)
    if rc != 0:
        return finish(propio(out) if rc == -1 else [])

    passes = 1
    ran_biber = ran_gloss = False
    while True:
        need = False
        if not ran_biber and (carpeta_aux() / f"{JOB}.bcf").exists():
            ran_biber = need = True
            huellas = huellas_biber()   # antes de biber: si el .bib se guarda mientras corre, se repetira
            if ya_hecho("biber", huellas):
                extra += leer_pasos()["biber"]["avisos"]
            else:
                destino = carpeta_aux().relative_to(ROOT).as_posix()
                rc, out = run(["biber", "--input-directory", destino, "--output-directory", destino, JOB], "biber")
                if rc != 0:
                    return finish(propio(out) if rc == -1 else errores_biber(out))
                avisos = [l.strip() for l in out.splitlines() if "WARN" in l]
                anotar_paso("biber", (huellas[0], huellas_biber()[1]), avisos)
                extra += avisos
        elif not ran_biber and "\\bibdata" in leer_aux():
            ran_biber = need = True
            extra += bibtex()
        if not ran_gloss and any(has_content(carpeta_aux() / f"{JOB}{e}") for e in (".glo", ".acn")):
            ran_gloss = need = True
            if not ya_hecho("glosarios", huellas_glosarios()):
                rc, out = run(["makeglossaries-lite", JOB], "makeglossaries-lite", cwd=carpeta_aux())
                if rc != 0:
                    return finish(propio(out if rc == -1 else "makeglossaries-lite falló: " + out.strip()[-500:]))
                anotar_paso("glosarios", huellas_glosarios())
        log = read_log()
        rerun = bool(re.search(r"Rerun to get|Please rerun|rerun LaTeX", log)) \
            or "undefined" in log and re.search(r"(Citation|Reference) `", log) is not None
        ahora = huellas_latex()
        if passes >= max_passes or not (need or rerun) or ahora == antes:
            break
        antes = ahora
        rc, out = lualatex(only, sin_imagenes)
        passes += 1
        if rc != 0:
            return finish(propio(out) if rc == -1 else [])
    return finish()


def human(s, quiet):
    if quiet and s["ok"]:
        return
    if s["ok"]:
        print(f"OK  {s['paginas']} pag, {s['segundos']} s, overfull={s['overfull']}, "
              f"avisos={len(s['avisos'])}, citas indef={len(s['citas_indefinidas'])}, "
              f"refs indef={len(s['refs_indefinidas'])}")
    else:
        print(f"ERROR ({len(s['errores']) + s['errores_de_mas']})")
        for e in s["errores"]:
            print(f"  {e['fichero']}:{e['linea']}: {e['mensaje']}")


def main():
    ap = argparse.ArgumentParser(description="Compila la tesis")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--clean", action="store_true")
    ap.add_argument("--fresh", action="store_true", help="borra los auxiliares y compila de cero")
    ap.add_argument("--view", action="store_true")
    ap.add_argument("--max-passes", type=int, default=4)
    ap.add_argument("--only", help="compila solo este \\include (ruta sin .tex); no modifica main.tex")
    ap.add_argument("--sin-imagenes", action="store_true", help="recuadros en lugar de las imagenes de las figuras")
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if a.only:
        try:
            entrada_tex(a.only)
        except ValueError as e:
            ap.error(str(e))

    if a.clean:
        shutil.rmtree(BUILD, ignore_errors=True)
        if not a.quiet:
            print("build/ eliminado")
        return 0

    s = build(a.max_passes, a.only, a.fresh, a.sin_imagenes)
    if s is None:
        msg = "Ya hay una compilación en curso"
        print(json.dumps({"ok": False, "errores": [{"fichero": "", "linea": 0, "mensaje": msg}]},
                         ensure_ascii=False) if a.json else "ERROR: " + msg)
        return 2
    if a.json:
        print(json.dumps(s, ensure_ascii=False, indent=2))
    else:
        human(s, a.quiet)
    if a.view and (BUILD / f"{JOB}.pdf").exists():
        subprocess.Popen([SUMATRA, "-reuse-instance", str(BUILD / f"{JOB}.pdf")],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    return 0 if s["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
