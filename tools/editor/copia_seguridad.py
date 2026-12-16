"""Copia de seguridad del proyecto en dos ZIP: el principal, en formato Overleaf, y el _extra con todo lo demas.

Nunca cambia el proyecto, ni sobrescribe o borra nada que no haya creado esa misma copia.
"""
import errno
import os
import secrets
import time
import zipfile
from itertools import count
from pathlib import Path

import proyectos
from proyectos import Fallo

FUERA = {"__pycache__", "node_modules", ".pytest_cache"}   # carpetas; dentro de .git no se quita nada
SIN_ESPACIO = {errno.ENOSPC, errno.EDQUOT}


def comprobar_destino(ruta, proyecto):
    """-> carpeta resuelta, o Fallo. Nunca la crea."""
    if not isinstance(ruta, str) or not os.path.isabs(ruta):
        raise Fallo("Elige la carpeta donde guardar las copias de seguridad.")
    try:
        destino, proyecto = Path(ruta).resolve(), Path(proyecto).resolve()
        existe = destino.is_dir()
    except OSError:
        existe = False
    if not existe:
        raise Fallo(f"La carpeta de las copias no está disponible: {ruta}")
    if any(proyectos.misma(p, proyecto) for p in (destino, *destino.parents)):
        raise Fallo("Las copias no pueden guardarse dentro del propio proyecto. Elige otra carpeta.")
    return destino


def _enlace(f):
    return os.path.islink(f) or os.path.isjunction(f)


def _no_se_lee(e):
    raise e


def repartir(proyecto):
    """-> (ficheros del ZIP principal, ficheros del extra, carpetas vacias, enlaces omitidos), en rutas relativas."""
    principal = proyectos.para_overleaf(proyecto, limite=False)
    en_principal = set(principal)
    extra, vacias, enlaces = [], [], []
    for base, dirs, ficheros in os.walk(proyecto, onerror=_no_se_lee):
        rel = Path(base).relative_to(proyecto)
        en_git = ".git" in (p.lower() for p in rel.parts)
        entran = []
        for d in dirs:
            if not en_git and (d.lower() in FUERA or (not rel.parts and d.lower() == "build")):
                continue
            if _enlace(os.path.join(base, d)):
                enlaces.append(rel / d)
            else:
                entran.append(d)
        dirs[:] = entran
        dentro = 0
        for n in ficheros:
            if _enlace(os.path.join(base, n)):
                enlaces.append(rel / n)
                continue
            dentro += 1
            if rel / n not in en_principal:
                extra.append(rel / n)
        if rel.parts and not entran and not dentro:
            vacias.append(rel)
    return principal, extra, vacias, enlaces


def _escribir(tmp, proyecto, ficheros, carpetas):
    """Escribe el ZIP y lo relee entero: si algo no cuadra, Fallo."""
    with open(tmp, "wb") as s:
        with zipfile.ZipFile(s, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
            for rel in carpetas:
                z.mkdir(rel.as_posix())
            for rel in ficheros:
                f = proyecto / rel
                antes = f.stat()
                z.write(f, rel.as_posix())
                ahora = f.stat()
                if (antes.st_size, antes.st_mtime_ns) != (ahora.st_size, ahora.st_mtime_ns):
                    raise Fallo(f"{rel.as_posix()} ha cambiado durante la copia. Repítela.")
        s.flush()
        os.fsync(s.fileno())
    with zipfile.ZipFile(tmp) as z:
        malo = z.testzip()
        if malo or len(z.infolist()) != len(ficheros) + len(carpetas):
            raise Fallo("El ZIP no se ha escrito bien" + (f": {malo} está dañado." if malo else ": faltan ficheros."))
        return [(i.filename, i.file_size) for i in z.infolist() if not i.is_dir()]


def _nombrar(propios, destino, base, sufijos):
    """Da a los temporales su nombre definitivo, con el mismo numero para los dos. Nunca pisa uno que exista."""
    temporales = list(propios)
    for n in count(1):
        numero = f"_{n}" if n > 1 else ""
        finales = [destino / f"{base}{numero}{s}.zip" for s in ("", "_extra")]
        if any(os.path.lexists(f) for f in finales):
            continue
        try:
            for i, _ in enumerate(sufijos):
                proyectos.insistir(lambda: os.rename(propios[i], finales[i]))
                propios[i] = finales[i]
            return
        except FileExistsError:   # otro programa lo ha creado entretanto
            for i, t in enumerate(temporales):
                if propios[i] != t:
                    os.rename(propios[i], t)
                    propios[i] = t


def _causa(e):
    if isinstance(e, Fallo):
        return str(e)
    if isinstance(e, OSError) and (e.errno in SIN_ESPACIO or getattr(e, "winerror", None) in (39, 112)):
        return "No queda espacio en la carpeta de destino."
    if isinstance(e, PermissionError) and e.filename:
        return f"Windows no deja usar {e.filename}: lo tiene abierto otro programa o no tienes permiso."
    return f"{type(e).__name__}: {e}"


def copiar(proyecto, destino):
    """-> {principal, extra, enlaces, avisos, misma_unidad}. Si algo falla no queda ningun fichero de esta copia."""
    propios = []   # rutas actuales de lo creado por esta copia
    try:
        principal, extra, vacias, enlaces = repartir(proyecto)
        partes = [("", principal, [])]
        if extra or vacias:
            partes.append(("_extra", extra, vacias))
        contenido = []
        for _, ficheros, carpetas in partes:
            tmp = destino / f".copia_{secrets.token_hex(8)}.tmp"
            open(tmp, "xb").close()   # no mkstemp: en Windows puede no acabar nunca si la carpeta no admite escritura
            propios.append(tmp)
            contenido.append(_escribir(tmp, proyecto, ficheros, carpetas))
        base = f"{proyecto.name or 'proyecto'}_{time.strftime('%Y%m%d-%H%M%S')}"
        _nombrar(propios, destino, base, [s for s, *_ in partes])
        info = [{"ruta": str(f), "bytes": f.stat().st_size, "ficheros": len(c)} for f, c in zip(propios, contenido)]
        return {"principal": info[0], "extra": info[1] if len(info) > 1 else None,
                "enlaces": [e.as_posix() for e in enlaces],
                "avisos": proyectos.avisos_overleaf(contenido[0], info[0]["bytes"]),
                "misma_unidad": proyecto.stat().st_dev == destino.stat().st_dev}
    except BaseException as e:
        quedan = []
        for f in propios:
            try:
                proyectos.insistir(f.unlink)
            except OSError:
                quedan.append(str(f))
        if not isinstance(e, Exception):
            raise
        raise Fallo("No se ha hecho la copia. " + _causa(e)
                    + (f" Borra a mano estos restos, que no son una copia válida: {', '.join(quedan)}" if quedan else "")) from e
