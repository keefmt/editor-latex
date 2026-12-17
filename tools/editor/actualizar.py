"""Actualizar la propia aplicación desde GitHub (solo stdlib, solo git).

Solo funciona si la carpeta de la aplicación es un clon de git. Con el ZIP de GitHub
no hay .git y, como el repositorio es privado, no se puede consultar sin credenciales:
en ese caso solo se explica qué hacer. Nunca ejecuta el instalador ni reinicia nada.
"""
import os
import subprocess
from pathlib import Path

RAMA = "main"
REMOTA = "origin/main"
# Si cambia alguno, hay que volver a ejecutar instalar.cmd
INSTALADOR = ("instalar.ps1", "instalar.cmd", "abrir.cmd")
# Sin esto git se queda esperando una contraseña en una ventana que nadie ve
ENTORNO = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never", LC_ALL="C",
               PYTHONIOENCODING="utf-8")
MAX_COMMITS = 15


class ErrorActualizar(Exception):
    """Mensaje ya redactado para MR. GOAT, en castellano."""


def _git(app, *args, timeout=60):
    try:
        p = subprocess.run(["git", *args], cwd=str(app), env=ENTORNO, capture_output=True,
                           encoding="utf-8", errors="replace", timeout=timeout,
                           stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        raise ErrorActualizar("No se encuentra Git. Instálalo desde https://git-scm.com/download/win "
                              "y abre la aplicación de nuevo.")
    except subprocess.TimeoutExpired:
        raise ErrorActualizar("GitHub no ha respondido a tiempo. Comprueba la conexión y vuelve a intentarlo.")
    return p.returncode, p.stdout.rstrip(), p.stderr.strip()   # sin strip a la izquierda: status empieza por espacio


def explicar_fallo_de_red(err):
    """Traduce el error de `git fetch` a algo que se pueda entender."""
    e = err.lower()
    if any(x in e for x in ("could not resolve host", "unable to access", "timed out", "connection",
                            "network is unreachable", "ssl")):
        return "No hay conexión con GitHub. Comprueba internet o la VPN y vuelve a intentarlo."
    if any(x in e for x in ("authentication", "could not read username", "terminal prompts disabled",
                            "403", "401", "permission denied", "repository not found", "invalid credentials")):
        return ("GitHub no ha aceptado tus credenciales. El repositorio es privado: ejecuta una vez "
                "`git fetch` en la carpeta editor-latex, inicia sesión cuando Git lo pida y vuelve a intentarlo.")
    return "Git no ha podido consultar GitHub: " + (err or "sin detalles")[-400:]


def estado(app, buscar=True):
    """Compara la aplicación con GitHub. Devuelve un dict con `estado`:
    sin_git | al_dia | nueva | divergida | rama (y `cambios_locales` si estorban)."""
    app = Path(app)
    if not (app / ".git").exists():
        return {"estado": "sin_git", "mensaje": (
            "Esta copia de la aplicación se instaló desde el ZIP, así que no puede actualizarse sola: "
            "el repositorio es privado y GitHub no deja consultarlo sin iniciar sesión. "
            "Descarga el ZIP nuevo (Code → Download ZIP) y copia su contenido sobre esta carpeta, "
            "o pasa a git clone, que permite actualizar desde aquí (guía: docs/INSTALACION.md).")}
    rc, rama, _ = _git(app, "rev-parse", "--abbrev-ref", "HEAD")
    if rc != 0:
        raise ErrorActualizar("La carpeta de la aplicación tiene un repositorio git dañado.")
    if rama != RAMA:
        return {"estado": "rama", "rama": rama, "mensaje": (
            f"La aplicación está en la rama «{rama}», no en «{RAMA}». "
            "Actualízala a mano para no perder trabajo.")}
    if buscar:
        rc, _, err = _git(app, "fetch", "--quiet", "origin", RAMA, timeout=90)
        if rc != 0:
            raise ErrorActualizar(explicar_fallo_de_red(err))
    rc, out, err = _git(app, "rev-list", "--left-right", "--count", f"HEAD...{REMOTA}")
    if rc != 0:
        raise ErrorActualizar("No se pudo comparar con GitHub. Ejecuta `git fetch` en la carpeta editor-latex.")
    locales, remotos = (int(x) for x in out.split())
    _, local, _ = _git(app, "rev-parse", "--short", "HEAD")
    r = {"version_local": local, "adelantados": locales}
    if remotos == 0:
        return {**r, "estado": "al_dia"}
    _, remota, _ = _git(app, "rev-parse", "--short", REMOTA)
    _, log, _ = _git(app, "log", "--format=%s", f"-{MAX_COMMITS}", f"HEAD..{REMOTA}")
    _, ficheros, _ = _git(app, "diff", "--name-only", f"HEAD...{REMOTA}")
    nombres = [f for f in ficheros.splitlines() if f]
    _, sucio, _ = _git(app, "status", "--porcelain", "--untracked-files=no")
    r.update(version_remota=remota, novedades=log.splitlines(), commits=remotos,
             ficheros=len(nombres),
             requiere_instalar=[f for f in nombres if f in INSTALADOR],
             cambios_locales=[x[3:] for x in sucio.splitlines()])
    if locales:
        return {**r, "estado": "divergida", "mensaje": (
            f"Tu copia tiene {locales} cambio(s) guardado(s) que no están en GitHub, así que no puede "
            "avanzar sola. Actualízala a mano con git en la carpeta editor-latex.")}
    return {**r, "estado": "nueva"}


def aplicar(app):
    """Vuelve a comparar y, solo si es un avance limpio, lo aplica con fast-forward."""
    app = Path(app)
    e = estado(app)
    if e["estado"] != "nueva":
        raise ErrorActualizar(e.get("mensaje") or "No hay ninguna versión nueva que instalar.")
    if e["cambios_locales"]:
        raise ErrorActualizar(
            "Hay ficheros de la aplicación modificados en esta carpeta: "
            + ", ".join(e["cambios_locales"][:8])
            + ". No se actualiza para no pisarlos. Guárdalos con git o descártalos y vuelve a intentarlo.")
    rc, out, err = _git(app, "merge", "--ff-only", "--quiet", REMOTA)
    if rc != 0:
        raise ErrorActualizar("Git no ha podido aplicar la actualización: " + (err or out)[-400:])
    _, local, _ = _git(app, "rev-parse", "--short", "HEAD")
    return {"ok": True, "version_local": local, "novedades": e["novedades"],
            "requiere_instalar": e["requiere_instalar"], "requiere_reinicio": True}
