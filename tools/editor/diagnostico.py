"""Diagnóstico del entorno: qué programas hay y cuáles faltan (solo stdlib, solo lectura).

Cada comprobación devuelve {id, nombre, estado: ok|aviso|error, detalle, arreglo}. Nunca lanza,
nunca usa un shell, tiene un tiempo máximo y no ejecuta instaladores ni cambia ajustes. No lee ni
informa de variables de entorno. La única escritura es un fichero vacío y temporal en la carpeta de
compilación del proyecto, que se borra al instante, para saber si se puede escribir en ella.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TIMEOUT = 6            # segundos por programa
PYTHON_MINIMO = (3, 9)
SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LEER_LOG = 200_000     # bytes del log o del estado de la última compilación que se miran
# Mismo criterio que motor() de tools/build.py
RE_MOTOR = re.compile(r"^%\s*!TEX\s+(?:TS-)?program\s*=\s*(pdflatex|xelatex|lualatex)\s*$", re.M | re.I)
RE_SIN_FORMATO = re.compile(r"can'?t find the format file|format file\W+[^\n]{0,200}not found|"
                            r"Sorry, I can'?t find the format", re.I)

MIKTEX_WEB = "https://miktex.org/download"


def _res(id_, nombre, estado, detalle, arreglo=""):
    return {"id": id_, "nombre": nombre, "estado": estado, "detalle": detalle, "arreglo": arreglo}


def _ejecutar(cmd):
    """-> (rc, primera linea de la salida) o (None, motivo). Sin shell, con tiempo máximo."""
    try:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
                           timeout=TIMEOUT, creationflags=SIN_VENTANA)
    except subprocess.TimeoutExpired:
        return None, f"no respondió en {TIMEOUT} s"
    except OSError as e:
        return None, str(e)
    salida = (p.stdout or p.stderr or "").strip()
    return p.returncode, (salida.splitlines() or [""])[0].strip()


def _programa(id_, nombre, exe, estado_falta, falta, arreglo_falta, arg="--version"):
    """Busca exe en el PATH y le pide su versión."""
    ruta = shutil.which(exe)
    if not ruta:
        return _res(id_, nombre, estado_falta, falta, arreglo_falta)
    rc, linea = _ejecutar([ruta, arg])
    if rc is None:
        return _res(id_, nombre, "aviso", f"Está en {ruta}, pero no se pudo ejecutar: {linea}",
                    f"Prueba `{exe} {arg}` en una ventana de PowerShell nueva.")
    return _res(id_, nombre, "ok", linea or f"Está en {ruta}")


def _python(v=None):
    v = v or sys.version_info
    texto = f"Python {v[0]}.{v[1]}.{v[2]} ({sys.executable})"
    if tuple(v[:2]) < PYTHON_MINIMO:
        return _res("python", "Python", "error", texto + f". Hace falta {PYTHON_MINIMO[0]}.{PYTHON_MINIMO[1]} o posterior.",
                    "Instala Python desde https://www.python.org/downloads/windows/ y ejecuta `instalar.cmd` otra vez.")
    return _res("python", "Python", "ok", texto)


def _lualatex():
    return _programa("lualatex", "LuaLaTeX", "lualatex", "error", "No se encuentra lualatex en el PATH: no se puede compilar.",
                     f"Ejecuta `instalar.cmd` otra vez, o instala MiKTeX desde {MIKTEX_WEB}. Después cierra y abre de nuevo "
                     "abrir.cmd para que vea el PATH nuevo.")


def _biber():
    return _programa("biber", "Biber (bibliografía)", "biber", "error",
                     "No se encuentra biber: las citas y la bibliografía no se generarán.",
                     "Ejecuta `miktex packages install biber-windows-x64`, o abre MiKTeX Console → Paquetes, busca "
                     "«biber-windows-x64» e instálalo.")


def _glosarios():
    return _programa("glosarios", "makeglossaries-lite (siglas)", "makeglossaries-lite", "aviso",
                     "No se encuentra makeglossaries-lite: la lista de siglas y el glosario no se generarán.",
                     "Ejecuta `miktex packages install glossaries`, o instala el paquete «glossaries» en MiKTeX Console → Paquetes.")


def _miktex():
    exe = shutil.which("miktex") or shutil.which("initexmf")
    if not exe:
        return _res("miktex", "MiKTeX", "aviso",
                    "No se encuentra MiKTeX. Si usas TeX Live, ignora este aviso.",
                    f"Si compilas con MiKTeX, instálalo desde {MIKTEX_WEB} o ejecuta `instalar.cmd` otra vez.")
    rc, linea = _ejecutar([exe, "--version"])
    if rc is None:
        return _res("miktex", "MiKTeX", "aviso", f"Está en {exe}, pero no se pudo ejecutar: {linea}",
                    "Abre MiKTeX Console y comprueba que arranca.")
    return _res("miktex", "MiKTeX", "ok", linea or f"Está en {exe}")


def _autoinstalar():
    """Solo si se puede leer barato: initexmf --show-config-value. Si no, no hay fila."""
    exe = shutil.which("initexmf")
    if not exe:
        return None
    rc, valor = _ejecutar([exe, "--show-config-value", "[MPM]AutoInstall"])
    if rc != 0 or valor not in ("0", "1", "2"):
        return None
    if valor == "1":
        return _res("miktex_auto", "MiKTeX instala paquetes que faltan", "ok", "Los descarga solos al compilar.")
    return _res("miktex_auto", "MiKTeX instala paquetes que faltan", "aviso",
                "MiKTeX pregunta antes de descargar un paquete que falta, y eso detiene la compilación.",
                "Ejecuta `initexmf --set-config-value [MPM]AutoInstall=1`, o abre MiKTeX Console → Ajustes → "
                "«Instalar paquetes que falten al vuelo» → Siempre.")


def _git():
    return _programa("git", "Git", "git", "aviso",
                     "No se encuentra git: el botón Actualizar y Guardar versión no funcionarán.",
                     "Instálalo desde https://git-scm.com/download/win, o ejecuta `instalar.cmd` otra vez, y abre de nuevo abrir.cmd.")


def _motor_pedido(raiz, principal):
    try:
        inicio = (Path(raiz) / principal).read_text(encoding="utf-8-sig", errors="replace")[:2000]
    except OSError:
        return "lualatex"
    m = RE_MOTOR.search(inicio)
    return m.group(1).lower() if m else "lualatex"


def _leer_inicio(ruta, n=LEER_LOG):
    try:
        with open(ruta, "rb") as f:
            return f.read(n).decode("utf-8", errors="replace")
    except OSError:
        return None


def _formato(raiz):
    """Busca en lo que dejó la última compilación el error de «no encuentro el formato». Sin log, no hay fila."""
    b = Path(raiz) / "build"
    textos = [t for t in (_leer_inicio(b / n) for n in ("main.log", "status.json", ".solo/main.log", ".solo/status.json"))
              if t is not None]
    if not textos:
        return None
    if any(RE_SIN_FORMATO.search(t) for t in textos):
        return _res("formato", "Formato de LuaLaTeX", "error",
                    "La última compilación no encontró el formato de LuaLaTeX.",
                    "Ejecuta `miktex formats build lualatex` en PowerShell y vuelve a compilar.")
    return _res("formato", "Formato de LuaLaTeX", "ok", "Sin problemas en la última compilación.")


def _escritura(raiz):
    """Un fichero temporal vacío en build/ (o en la carpeta del proyecto si build/ aún no existe), borrado al momento."""
    raiz = Path(raiz)
    carpeta = raiz / "build" if (raiz / "build").is_dir() else raiz
    try:
        fd, tmp = tempfile.mkstemp(prefix=".diagnostico_", dir=str(carpeta))
        os.close(fd)
        os.remove(tmp)
    except OSError as e:
        return _res("escritura", "Escritura en la carpeta de compilación", "error",
                    f"No se puede escribir en {carpeta}: {e.strerror or e}",
                    "Comprueba que la carpeta no es de solo lectura, que ningún programa la tiene bloqueada y que tienes "
                    "permiso. Si está en una unidad de red o sincronizada, prueba con el proyecto en una carpeta local.")
    return _res("escritura", "Escritura en la carpeta de compilación", "ok", f"Se puede escribir en {carpeta}")


def _otro_motor(motor):
    return _programa(motor, {"pdflatex": "pdfLaTeX", "xelatex": "XeLaTeX"}[motor], motor, "error",
                     f"El documento pide {motor} (línea «% !TEX program = {motor}») y no se encuentra.",
                     "Es parte de MiKTeX: ejecuta `instalar.cmd` otra vez, o quita esa línea del documento principal para compilar con LuaLaTeX.")


def _seguro(id_, nombre, f):
    try:
        return f()
    except Exception as e:   # un fallo de una comprobación no puede tumbar el diagnóstico
        return _res(id_, nombre, "error", f"No se pudo comprobar: {type(e).__name__}: {e}",
                    "Vuelve a intentarlo. Si sigue igual, copia el informe y enséñaselo a quien te ayuda.")


def diagnosticar(raiz=None, principal="main.tex"):
    """Lista de comprobaciones. raiz: carpeta del proyecto abierto, o None."""
    pruebas = [("python", "Python", _python), ("lualatex", "LuaLaTeX", _lualatex), ("biber", "Biber", _biber),
               ("glosarios", "makeglossaries-lite", _glosarios), ("miktex", "MiKTeX", _miktex),
               ("miktex_auto", "MiKTeX", _autoinstalar), ("git", "Git", _git)]
    if raiz:
        pruebas.append(("formato", "Formato", lambda: _formato(raiz)))
        pruebas.append(("escritura", "Escritura", lambda: _escritura(raiz)))
        motor = _motor_pedido(raiz, principal)
        if motor in ("pdflatex", "xelatex"):
            pruebas.append((motor, motor, lambda: _otro_motor(motor)))
    with ThreadPoolExecutor(max_workers=len(pruebas)) as ex:
        futuros = [ex.submit(_seguro, i, n, f) for i, n, f in pruebas]
        res = [f.result() for f in futuros]
    return [r for r in res if r]
