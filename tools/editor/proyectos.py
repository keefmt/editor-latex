"""Proyectos y plantillas del editor. Lo recordado (recientes, plantillas propias) va en config.json."""
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parents[1]                       # carpeta que contiene tools/: la tesis
DESTINO = APP.parent / "proyectos"          # donde se crean los proyectos nuevos
INCLUIDAS = {"basico": ("Documento básico", HERE / "plantillas" / "basico")}
MAX_RECIENTES = 12
MAX_FICHEROS, MAX_BYTES = 5000, 500 * 1024 * 1024
NO_COPIAR = {"build", "__pycache__", "node_modules"}
AUXILIARES = (".aux", ".log", ".bcf", ".blg", ".run.xml", ".synctex.gz", ".out", ".toc", ".lof", ".lot", ".glo",
              ".gls", ".acn", ".acr", ".alg", ".glg", ".fls", ".fdb_latexmk")
RESERVADOS = {"con", "prn", "aux", "nul", *(f"{x}{n}" for x in ("com", "lpt") for n in range(1, 10))}
RE_CLASE = re.compile(r"^[^%\n]*\\documentclass\b", re.M)
RE_PRINCIPAL = re.compile(r"[\w][\w .()-]*\.tex")

SELECTOR = r"""
import sys, tkinter
from tkinter import filedialog
sys.stdout.reconfigure(encoding="utf-8")
r = tkinter.Tk(); r.withdraw(); r.attributes("-topmost", True)
print(filedialog.askdirectory(parent=r, title="Elige la carpeta", initialdir=sys.argv[1], mustexist=True) or "")
"""


class Fallo(Exception):
    """extra se envia al navegador junto al mensaje."""
    def __init__(self, msg, **extra):
        super().__init__(msg)
        self.extra = extra


def misma(a, b):
    return os.path.normcase(str(a)) == os.path.normcase(str(b))


def candidatos(carpeta):
    """Documentos principales posibles: main.tex si sirve; si no, los .tex de la raiz con \\documentclass."""
    res = []
    for f in sorted(carpeta.glob("*.tex"), key=lambda x: x.name.lower()):
        try:
            if RE_CLASE.search(f.read_text(encoding="utf-8", errors="replace")) and RE_PRINCIPAL.fullmatch(f.name):
                res.append(f.name)
        except OSError:
            pass
    return ["main.tex"] if "main.tex" in res else res


def validar(ruta, principal=None):
    """-> (carpeta, documento principal) o Fallo."""
    if not isinstance(ruta, str) or not ruta.strip():
        raise Fallo("Indica la carpeta.")
    ruta = ruta.strip().strip('"')
    if not os.path.isabs(ruta):
        raise Fallo("La ruta debe ser completa, por ejemplo C:\\documentos\\articulo.")
    try:
        carpeta = Path(ruta).resolve()
        if not carpeta.is_dir():
            raise Fallo("La carpeta no existe.")
        cand = candidatos(carpeta)
    except OSError as e:
        raise Fallo(f"No se puede leer la carpeta: {e}") from None
    if not cand:
        raise Fallo("En esa carpeta no hay ningún documento LaTeX principal (un .tex con \\documentclass).")
    if principal in cand:
        return carpeta, principal
    if len(cand) > 1:
        raise Fallo("Hay varios documentos principales. Elige uno.", elegir_principal=cand)
    return carpeta, cand[0]


# ------------------------------------------------------------ recientes
def recientes(cfg):
    """La primera vez solo esta la tesis."""
    lista = cfg.get("recientes")
    if not isinstance(lista, list):
        lista = [{"ruta": str(APP), "principal": "main.tex"}]
    return [r for r in lista if isinstance(r, dict) and isinstance(r.get("ruta"), str)]


def apuntar(cfg, carpeta, principal):
    otros = [r for r in recientes(cfg) if not misma(r["ruta"], carpeta)]
    cfg["recientes"] = ([{"ruta": str(carpeta), "principal": principal}] + otros)[:MAX_RECIENTES]


def olvidar(cfg, ruta):
    cfg["recientes"] = [r for r in recientes(cfg) if not misma(r["ruta"], ruta)]


# ------------------------------------------------------------ plantillas
def plantillas(cfg):
    """Las incluidas y las del usuario -> [{id, nombre, ruta, principal, incluida, existe, predeterminada}]."""
    res = [{"id": k, "nombre": n, "ruta": str(r), "principal": "main.tex", "incluida": True}
           for k, (n, r) in INCLUIDAS.items()]
    for p in cfg.get("plantillas") or []:
        if isinstance(p, dict) and isinstance(p.get("ruta"), str):
            res.append({"id": p["ruta"], "nombre": Path(p["ruta"]).name, "ruta": p["ruta"],
                        "principal": p.get("principal") or "main.tex", "incluida": False})
    pre = cfg.get("plantilla_predeterminada")
    if pre not in {p["id"] for p in res}:
        pre = "basico"
    for p in res:
        p["existe"] = Path(p["ruta"]).is_dir()
        p["predeterminada"] = p["id"] == pre
    return res


def anadir_plantilla(cfg, ruta, principal=None):
    carpeta, principal = validar(ruta, principal)
    a_copiar(carpeta)   # avisa ya si es demasiado grande
    otras = [p for p in cfg.get("plantillas") or [] if not misma(p.get("ruta", ""), carpeta)]
    cfg["plantillas"] = otras + [{"ruta": str(carpeta), "principal": principal}]
    cfg["plantilla_predeterminada"] = str(carpeta)


def quitar_plantilla(cfg, ident):
    cfg["plantillas"] = [p for p in cfg.get("plantillas") or [] if p.get("ruta") != ident]


def a_copiar(origen):
    """Ficheros de la plantilla, sin historial, compilaciones ni, si es la tesis, la propia app."""
    res, total = [], 0
    fuera = {"tools", "registro_ia"} if misma(origen, APP) else set()
    for base, dirs, ficheros in os.walk(origen):
        raiz = misma(base, origen)
        dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in NO_COPIAR
                   and not (raiz and d.lower() in fuera)
                   and not os.path.islink(os.path.join(base, d)) and not os.path.isjunction(os.path.join(base, d))]
        for n in ficheros:
            f = Path(base, n)
            if n.lower().endswith(AUXILIARES) or f.is_symlink():
                continue
            total += f.stat().st_size
            res.append(f.relative_to(origen))
            if len(res) > MAX_FICHEROS or total > MAX_BYTES:
                raise Fallo("La plantilla es demasiado grande (máximo: 5000 ficheros y 500 MB).")
    return res


def crear(cfg, nombre, ident):
    """Copia la plantilla en DESTINO/nombre -> (carpeta, principal). Nunca escribe sobre algo que exista."""
    nombre = nombre.strip() if isinstance(nombre, str) else ""
    if not re.fullmatch(r"\w(?:[\w .-]{0,58}[\w-])?", nombre) or nombre.split(".")[0].strip().lower() in RESERVADOS:
        raise Fallo("El nombre solo admite letras, números, espacios, puntos, guiones y _ (máximo 60 caracteres).")
    p = next((x for x in plantillas(cfg) if x["id"] == ident), None)
    if p is None:
        raise Fallo("Elige una plantilla.")
    origen, principal = validar(p["ruta"], p["principal"])
    final = DESTINO / nombre
    if final.exists():
        raise Fallo(f"Ya existe un proyecto llamado «{nombre}».")
    lista = a_copiar(origen)
    DESTINO.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".nuevo_", dir=DESTINO))
    try:
        for rel in lista:
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(origen / rel, tmp / rel)
        if not (tmp / ".gitignore").exists():
            (tmp / ".gitignore").write_text("build/\n", encoding="utf-8")
        for i in range(5):   # el antivirus puede retener un momento los ficheros recien copiados
            try:
                os.rename(tmp, final)
                break
            except PermissionError:
                if i == 4:
                    raise
                time.sleep(0.2)
    except OSError as e:
        shutil.rmtree(tmp, ignore_errors=True)
        raise Fallo(f"No se pudo crear el proyecto: {e}") from None
    return final.resolve(), principal


def orden_selector():
    ini = DESTINO if DESTINO.is_dir() else APP.parent
    return [sys.executable, "-c", SELECTOR, str(ini)]
