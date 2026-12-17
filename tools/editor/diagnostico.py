"""Diagnóstico del entorno: qué programas hay y cuáles faltan (solo stdlib, solo lectura).

Cada comprobación devuelve {id, nombre, estado: ok|aviso|error, detalle, arreglo}. Nunca lanza,
nunca usa un shell, tiene un tiempo máximo y no ejecuta instaladores ni cambia ajustes. No lee ni
informa de variables de entorno. La única escritura es un fichero vacío y temporal en la carpeta build/
del proyecto (si existe), que se borra al instante, para saber si se puede escribir en ella.
Las rutas que se muestran sustituyen la carpeta personal del usuario por ~.
"""
import locale
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
if str(TOOLS) not in sys.path:
    sys.path.append(str(TOOLS))
from trabajo_win import Trabajo  # noqa: E402

TIMEOUT = 6            # segundos por programa
PYTHON_MINIMO = (3, 9)
SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LEER_LOG = 200_000     # bytes del log o del estado de la última compilación que se miran
# Mismo criterio que motor() de tools/build.py
RE_MOTOR = re.compile(r"^%\s*!TEX\s+(?:TS-)?program\s*=\s*(pdflatex|xelatex|lualatex)\s*$", re.M | re.I)
RE_SIN_FORMATO = re.compile(r"can'?t find the format file|format file\W+[^\n]{0,200}not found|"
                            r"Sorry, I can'?t find the format", re.I)

MIKTEX_WEB = "https://miktex.org/download"


def _corto(t):
    """La carpeta personal del usuario, como ~ (también con / y sin distinguir mayúsculas)."""
    t = str(t)
    casa = str(Path.home())
    if len(casa) < 4:
        return t
    for forma in {casa, casa.replace("\\", "/")}:
        t = re.sub(re.escape(forma), lambda m: "~", t, flags=re.I)
    return t


def _res(id_, nombre, estado, detalle, arreglo=""):
    return {"id": id_, "nombre": _corto(nombre), "estado": estado, "detalle": _corto(detalle), "arreglo": _corto(arreglo)}


def _bajo(ruta, carpeta):
    try:
        Path(os.path.realpath(ruta)).relative_to(os.path.realpath(carpeta))
        return True
    except (ValueError, OSError):
        return False


def _buscar(exe, raiz=None):
    """shutil.which, ignorando lo que esté dentro del proyecto o en la carpeta actual: en Windows
    la carpeta actual se busca antes que el PATH y un proyecto ajeno podría traer su propio lualatex.exe."""
    ruta = shutil.which(exe)
    if ruta and any(c and _bajo(ruta, c) for c in (raiz, os.getcwd())):
        return None
    return ruta


def _entorno():
    return dict(os.environ, NoDefaultCurrentDirectoryInExePath="1")


def _matar_arbol(p, trabajo):
    trabajo.matar()
    if sys.platform == "win32":
        try:
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, timeout=5,
                           creationflags=SIN_VENTANA)
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        p.kill()
    except OSError:
        pass


def _ejecutar(cmd):
    """-> (rc, primera linea de la salida) o (None, motivo). Sin shell, sin ventana y con un tiempo máximo real:
    la salida va a un fichero (no a una tubería que un proceso nieto mantenga abierta) y al agotarse se mata
    todo el árbol."""
    with tempfile.TemporaryFile() as salida:
        try:
            p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=salida, stderr=subprocess.STDOUT,
                                 cwd=tempfile.gettempdir(), env=_entorno(), creationflags=SIN_VENTANA)
        except OSError as e:
            return None, str(e)
        trabajo = Trabajo(p)
        try:
            p.wait(timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            _matar_arbol(p, trabajo)
            p.wait()
            return None, f"no respondió en {TIMEOUT} s"
        finally:
            trabajo.cerrar()
        salida.seek(0)
        texto = salida.read(20000).decode(locale.getpreferredencoding(False), errors="replace").strip()
    return p.returncode, (texto.splitlines() or [""])[0].strip()


def _programa(id_, nombre, exe, estado_falta, falta, arreglo_falta, arg="--version", raiz=None):
    """Busca exe en el PATH y le pide su versión."""
    ruta = _buscar(exe, raiz)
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


def _lualatex(raiz=None):
    return _programa("lualatex", "LuaLaTeX", "lualatex", "error", "No se encuentra lualatex en el PATH: no se puede compilar.",
                     f"Ejecuta `instalar.cmd` otra vez, o instala MiKTeX desde {MIKTEX_WEB}. Después cierra y abre de nuevo "
                     "abrir.cmd para que vea el PATH nuevo.", raiz=raiz)


def _biber(raiz=None):
    return _programa("biber", "Biber (bibliografía)", "biber", "error",
                     "No se encuentra biber: las citas y la bibliografía no se generarán.",
                     "Ejecuta `miktex packages install biber-windows-x64`, o abre MiKTeX Console → Paquetes, busca "
                     "«biber-windows-x64» e instálalo.", raiz=raiz)


def _glosarios(raiz=None):
    return _programa("glosarios", "makeglossaries-lite (siglas)", "makeglossaries-lite", "aviso",
                     "No se encuentra makeglossaries-lite: la lista de siglas y el glosario no se generarán.",
                     "Ejecuta `miktex packages install glossaries`, o instala el paquete «glossaries» en MiKTeX Console → Paquetes.", raiz=raiz)


def _miktex(raiz=None):
    exe = _buscar("miktex", raiz) or _buscar("initexmf", raiz)
    if not exe:
        return _res("miktex", "MiKTeX", "aviso",
                    "No se encuentra MiKTeX. Si usas TeX Live, ignora este aviso.",
                    f"Si compilas con MiKTeX, instálalo desde {MIKTEX_WEB} o ejecuta `instalar.cmd` otra vez.")
    rc, linea = _ejecutar([exe, "--version"])
    if rc is None:
        return _res("miktex", "MiKTeX", "aviso", f"Está en {exe}, pero no se pudo ejecutar: {linea}",
                    "Abre MiKTeX Console y comprueba que arranca.")
    return _res("miktex", "MiKTeX", "ok", linea or f"Está en {exe}")


def _autoinstalar(raiz=None):
    """Solo si se puede leer barato: initexmf --show-config-value. Si no, no hay fila."""
    exe = _buscar("initexmf", raiz)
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


def _git(raiz=None):
    return _programa("git", "Git", "git", "aviso",
                     "No se encuentra git: el botón Actualizar y Guardar versión no funcionarán.",
                     "Instálalo desde https://git-scm.com/download/win, o ejecuta `instalar.cmd` otra vez, y abre de nuevo abrir.cmd.", raiz=raiz)


def _motor_pedido(raiz, principal):
    try:
        inicio = (Path(raiz) / principal).read_text(encoding="utf-8-sig", errors="replace")[:2000]
    except OSError:
        return "lualatex"
    m = RE_MOTOR.search(inicio)
    return m.group(1).lower() if m else "lualatex"


def _leer_inicio(ruta, n=LEER_LOG):
    """-> (texto, mtime) o None."""
    try:
        with open(ruta, "rb") as f:
            return f.read(n).decode("utf-8", errors="replace"), os.fstat(f.fileno()).st_mtime
    except OSError:
        return None


def _fecha(t):
    x = time.localtime(t)
    return f"{x.tm_mday:02d}/{x.tm_mon:02d}/{x.tm_year} {x.tm_hour:02d}\x3a{x.tm_min:02d}"


def _formato(raiz):
    """Busca en lo que dejó la última compilación el error de «no encuentro el formato». Sin log, no hay fila."""
    b = Path(raiz) / "build"
    datos = [d for d in (_leer_inicio(b / n) for n in ("main.log", "status.json", ".solo/main.log", ".solo/status.json"))
             if d is not None]
    if not datos:
        return None
    malos = [m for t, m in datos if RE_SIN_FORMATO.search(t)]
    if malos:
        return _res("formato", "Formato de LuaLaTeX", "error",
                    f"Según la última compilación ({_fecha(max(malos))}), no se encontró el formato de LuaLaTeX.",
                    "Ejecuta `miktex formats build lualatex` en PowerShell y vuelve a compilar.")
    return _res("formato", "Formato de LuaLaTeX", "ok",
                f"Según la última compilación ({_fecha(max(m for _, m in datos))}), sin problemas.")


def _escritura(raiz):
    """Un fichero temporal vacío en build/, borrado al momento. Si build/ no existe no se escribe nada."""
    nombre = "Escritura en la carpeta de compilación"
    carpeta = Path(raiz) / "build"
    if not carpeta.is_dir():
        return _res("escritura", nombre, "ok", "build/ no existe todavía (se crea al compilar).")
    try:
        fd, tmp = tempfile.mkstemp(prefix=".diagnostico_", dir=str(carpeta))
        try:
            os.close(fd)
        finally:
            for intento in (0, 1):
                try:
                    os.remove(tmp)
                    break
                except FileNotFoundError:
                    break
                except OSError:
                    if intento:
                        raise
                    time.sleep(0.2)
    except OSError as e:
        return _res("escritura", nombre, "error", f"No se puede escribir en {carpeta}: {e.strerror or e}",
                    "Comprueba que la carpeta no es de solo lectura, que ningún programa la tiene bloqueada y que tienes "
                    "permiso. Si está en una unidad de red o sincronizada, prueba con el proyecto en una carpeta local.")
    return _res("escritura", nombre, "ok", f"Se puede escribir en {carpeta}")


def _otro_motor(motor, raiz=None):
    return _programa(motor, {"pdflatex": "pdfLaTeX", "xelatex": "XeLaTeX"}[motor], motor, "error",
                     f"El documento pide {motor} (línea «% !TEX program = {motor}») y no se encuentra.",
                     "Es parte de MiKTeX: ejecuta `instalar.cmd` otra vez, o quita esa línea del documento principal para compilar con LuaLaTeX.", raiz=raiz)


def arreglar_autoinstalar(raiz=None):
    """Pone [MPM]AutoInstall=1 en la configuración de MiKTeX del usuario. Solo se llama tras confirmarlo en la
    interfaz. -> {ok, mensaje, fila}: fila es la comprobación repetida después del cambio."""
    exe = _buscar("initexmf", raiz)
    if not exe:
        return {"ok": False, "mensaje": "No se encuentra initexmf: MiKTeX no está instalado o no está en el PATH.",
                "fila": None}
    rc, linea = _ejecutar([exe, "--set-config-value", "[MPM]AutoInstall=1"])
    limpiar_cache()
    fila = _autoinstalar(raiz)
    if rc == 0 and fila and fila["estado"] == "ok":
        return {"ok": True, "mensaje": "Hecho: MiKTeX descargará solo los paquetes que falten al compilar.", "fila": fila}
    motivo = linea if rc is None or rc != 0 else "el valor no ha cambiado"
    return {"ok": False, "mensaje": _corto(f"MiKTeX no ha aceptado el cambio ({motivo or f'código {rc}'}). Ábrelo desde "
                                           "MiKTeX Console → Ajustes → «Instalar paquetes que falten al vuelo» → Siempre."),
            "fila": fila}


def _seguro(id_, nombre, f):
    try:
        return f()
    except Exception as e:   # un fallo de una comprobación no puede tumbar el diagnóstico
        return _res(id_, nombre, "error", f"No se pudo comprobar: {type(e).__name__}: {e}",
                    "Vuelve a intentarlo. Si sigue igual, copia el informe y enséñaselo a quien te ayuda.")


def diagnosticar(raiz=None, principal="main.tex"):
    """Lista de comprobaciones. raiz: carpeta del proyecto abierto, o None."""
    pruebas = [("python", "Python", _python), ("lualatex", "LuaLaTeX", lambda: _lualatex(raiz)),
               ("biber", "Biber", lambda: _biber(raiz)), ("glosarios", "makeglossaries-lite", lambda: _glosarios(raiz)),
               ("miktex", "MiKTeX", lambda: _miktex(raiz)), ("miktex_auto", "MiKTeX", lambda: _autoinstalar(raiz)),
               ("git", "Git", lambda: _git(raiz))]
    if raiz:
        pruebas.append(("formato", "Formato", lambda: _formato(raiz)))
        pruebas.append(("escritura", "Escritura", lambda: _escritura(raiz)))
        motor = _motor_pedido(raiz, principal)
        if motor in ("pdflatex", "xelatex"):
            pruebas.append((motor, motor, lambda: _otro_motor(motor, raiz)))
    with ThreadPoolExecutor(max_workers=len(pruebas)) as ex:
        futuros = [ex.submit(_seguro, i, n, f) for i, n, f in pruebas]
        res = [f.result() for f in futuros]
    return [r for r in res if r]


# Un solo diagnóstico a la vez, y el último vale 5 s: dos pestañas o un doble clic no lanzan los programas dos veces
VIGENCIA = 5
_candado = threading.Lock()
_ultimo = {"clave": None, "t": 0.0, "res": None}


def diagnosticar_en_cache(raiz=None, principal="main.tex"):
    clave = (str(raiz) if raiz else None, principal)
    with _candado:
        if _ultimo["clave"] == clave and time.monotonic() - _ultimo["t"] < VIGENCIA:
            return _ultimo["res"]
        res = diagnosticar(raiz, principal)
        _ultimo.update(clave=clave, t=time.monotonic(), res=res)
        return res


def limpiar_cache():
    with _candado:
        _ultimo.update(clave=None, t=0.0, res=None)
