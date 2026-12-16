"""Crea un proyecto nuevo con el contenido de un ZIP: de Overleaf, de esta app o de otro editor LaTeX.

El ZIP puede venir de terceros: se revisa entero antes de extraer nada, y lo dudoso se rechaza.
"""
import os
import re
import secrets
import shutil
import stat
import zipfile
import zlib
from pathlib import Path

import proyectos
from proyectos import Fallo

OCULTOS_UTILES = {".latexmkrc", ".gitignore"}
RESERVADOS = proyectos.RESERVADOS | {"conin$", "conout$", *(x + n for x in ("com", "lpt") for n in "¹²³")}
RE_PROHIBIDO = re.compile(r'[<>"|?*\x00-\x1f]')
RE_EXTRA = re.compile(r"_\d{8}-\d{6}(_\d+)?_extra$", re.I)
MAX_RUTA = 1000
TROZO = 1024 * 1024
ES_EXTRA = ("Este ZIP es la segunda parte de una copia de seguridad: contiene el historial y los ficheros ocultos, no el documento. "
            "Abre el ZIP principal, que se llama igual pero sin «_extra». Para restaurarlo todo, extrae los dos en la misma carpeta.")


def nombre_propuesto(ruta):
    """Nombre del ZIP, adaptado a las reglas de los proyectos."""
    s = re.sub(r"[^\w .-]", "-", Path(ruta).stem)
    s = re.sub(r"^[^\w]+", "", s)[:60].rstrip(" .") or "proyecto"
    return "zip-" + s[:56].rstrip(" .") if s.split(".")[0].strip().lower() in proyectos.RESERVADOS else s


def _nombre(info):
    """Ruta de la entrada con «/». Sin la marca de UTF-8, zipfile lee cp437: se prueba UTF-8 y despues la de Windows."""
    n = info.orig_filename
    if not info.flag_bits & 0x800 and not n.isascii():
        crudo = n.encode("cp437")
        try:
            n = crudo.decode("utf-8")
        except UnicodeDecodeError:
            n = crudo.decode("cp850")
    return n.replace("\\", "/")


def _partes(info, nombre):
    """Comprueba una entrada. -> partes de su ruta, o Fallo."""
    def mal(causa):
        raise Fallo(f"El ZIP no se puede abrir con seguridad: «{nombre[:120]}» {causa}.")
    if info.flag_bits & 0x2041:
        mal("está cifrado")
    if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        mal("usa una compresión que no se admite")
    if stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG, stat.S_IFDIR):
        mal("es un enlace simbólico o un fichero especial")
    if len(nombre) > MAX_RUTA:
        mal("tiene una ruta demasiado larga")
    if nombre.startswith("/"):
        mal("tiene una ruta absoluta")
    if ":" in nombre:
        mal("contiene «:», que indica una unidad o un flujo oculto")
    if RE_PROHIBIDO.search(nombre):
        mal("tiene caracteres que Windows no admite")
    partes = [p for p in nombre.split("/") if p not in ("", ".")]
    for p in partes:
        if p.startswith("..") and not p.rstrip(" ."):
            mal("sale de su carpeta con «..»")
        if p != p.rstrip(" ."):
            mal("tiene un nombre que acaba en punto o en espacio")
        if p.split(".")[0].strip().lower() in RESERVADOS:
            mal("usa un nombre reservado de Windows")
    return partes


def _sobra(partes, carpeta):
    """Ficheros de sistema de macOS y todo lo oculto: .git puede traer hooks."""
    if not carpeta and partes[-1].lower() in OCULTOS_UTILES:
        partes = partes[:-1]
    return any(p.startswith(".") or p.lower() == "__macosx" for p in partes)


def revisar(z):
    """-> ([(entrada, partes)], [partes de las carpetas], numero de ficheros descartados). No extrae nada."""
    ficheros, carpetas, descartados, vistos = [], [], 0, {}
    for info in z.infolist():
        nombre = _nombre(info)
        partes, carpeta = _partes(info, nombre), nombre.endswith("/")
        if not partes:
            continue
        for n in range(1, len(partes) + 1):
            ruta, es_fichero = "/".join(partes[:n]), n == len(partes) and not carpeta
            previa = vistos.setdefault(os.path.normcase(ruta), None)
            if previa is None:
                vistos[os.path.normcase(ruta)] = (ruta, es_fichero)
            elif es_fichero or previa != (ruta, False):   # solo se repiten las carpetas, y escritas igual
                raise Fallo(f"El ZIP no se puede abrir: «{previa[0][:120]}» y «{ruta[:120]}» son el mismo nombre en Windows.")
        if _sobra(partes, carpeta):
            descartados += not carpeta
        elif carpeta:
            carpetas.append(partes)
        else:
            ficheros.append((info, partes))
    # Todo dentro de una unica carpeta: su contenido es la raiz
    cimas = {p[0] for p in carpetas} | {p[0] for _, p in ficheros}
    if len(cimas) == 1 and ficheros and all(len(p) > 1 for _, p in ficheros):
        ficheros = [(i, p[1:]) for i, p in ficheros]
        carpetas = [p[1:] for p in carpetas if len(p) > 1]
    if max(len(ficheros), len(carpetas)) > proyectos.MAX_FICHEROS:
        raise Fallo(f"El ZIP tiene demasiados ficheros (máximo: {proyectos.MAX_FICHEROS}).")
    return ficheros, carpetas, descartados


def _extraer(z, ficheros, carpetas, destino):
    """Cuenta los bytes que salen de verdad, no los que dice el ZIP."""
    total = 0
    for partes in carpetas:
        destino.joinpath(*partes).mkdir(parents=True, exist_ok=True)
    for info, partes in ficheros:
        ruta = destino.joinpath(*partes)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with z.open(info) as e, open(ruta, "xb") as s:
            while trozo := e.read(TROZO):
                total += len(trozo)
                if total > proyectos.MAX_BYTES:
                    raise Fallo(f"El contenido del ZIP es demasiado grande (máximo: {proyectos.MAX_BYTES // 1024 ** 2} MB).")
                s.write(trozo)


def comprobar_zip(ruta):
    """-> Path del ZIP, o Fallo si no existe o no lo es."""
    if not isinstance(ruta, str) or not os.path.isabs(ruta) or not ruta.lower().endswith(".zip") or not os.path.isfile(ruta):
        raise Fallo("Elige un fichero .zip que exista.")
    if RE_EXTRA.search(Path(ruta).stem):
        raise Fallo(ES_EXTRA)
    return Path(ruta)


def importar(ruta, nombre, principal=None):
    """Extrae el ZIP en DESTINO/nombre -> (carpeta, documento principal, ficheros descartados).
    Nunca escribe sobre algo que exista y, si falla, no deja nada a medias."""
    ruta, nombre = comprobar_zip(ruta), proyectos.validar_nombre(nombre)
    final, tmp = proyectos.DESTINO / nombre, None
    repetido = f"Ya existe un proyecto llamado «{nombre}». Elige otro nombre."
    if os.path.lexists(final):
        raise Fallo(repetido)
    try:
        with zipfile.ZipFile(ruta) as z:
            ficheros, carpetas, descartados = revisar(z)
            proyectos.DESTINO.mkdir(parents=True, exist_ok=True)
            tmp = proyectos.DESTINO / f".nuevo_{secrets.token_hex(8)}"
            tmp.mkdir()
            _extraer(z, ficheros, carpetas, tmp)
        if (tmp / "HEAD").is_file() and (tmp / "objects").is_dir() and (tmp / "refs").is_dir():
            raise Fallo("El ZIP contiene un repositorio de git en lugar de un proyecto LaTeX. Por seguridad, no se abre.")
        if not proyectos.candidatos(tmp):
            raise Fallo(ES_EXTRA if ruta.stem.lower().endswith("_extra") else
                        "En el ZIP no hay ningún documento LaTeX principal (un .tex con \\documentclass en su carpeta principal).")
        principal = proyectos.validar(str(tmp), principal)[1]
        try:
            proyectos.insistir(lambda: os.rename(tmp, final))
        except FileExistsError:
            raise Fallo(repetido) from None
        tmp = None
    except (zipfile.BadZipFile, zlib.error, EOFError):
        raise Fallo("El ZIP está dañado o no es un ZIP válido.") from None
    except (OSError, ValueError, NotImplementedError, RuntimeError) as e:
        raise Fallo(f"No se pudo abrir el ZIP: {e}") from None
    finally:
        if tmp and tmp.exists():
            try:
                proyectos.insistir(lambda: shutil.rmtree(tmp))
            except OSError:
                pass
    return final.resolve(), principal, descartados
