"""Diagnóstico del entorno: sin depender de lo que haya instalado en este equipo (which y subprocess simulados)."""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import diagnostico  # noqa: E402
import server  # noqa: E402
from test_proyectos import ed  # noqa: E402,F401


@pytest.fixture(autouse=True)
def sin_cache():
    diagnostico.limpiar_cache()
    yield
    diagnostico.limpiar_cache()


def falso_ejecutar(salidas):
    """_ejecutar simulado: salidas[nombre del programa] = (rc, texto); solo cuenta la primera línea."""
    def ejecutar(cmd):
        rc, txt = salidas[Path(cmd[0]).stem]
        return rc, (txt.splitlines() or [""])[0]
    return ejecutar


def instalar(monkeypatch, presentes, salidas=None):
    monkeypatch.setattr(diagnostico.shutil, "which", lambda n: f"C:\\bin\\{n}.exe" if n in presentes else None)
    base = {n: (0, f"{n} versión de prueba\nsegunda línea") for n in presentes}
    base.update(salidas or {})
    monkeypatch.setattr(diagnostico, "_ejecutar", falso_ejecutar(base))


def por_id(res):
    return {r["id"]: r for r in res}


def test_todo_instalado(monkeypatch):
    instalar(monkeypatch, {"lualatex", "biber", "makeglossaries-lite", "miktex", "initexmf", "git"},
             {"initexmf": (0, "1")})
    r = por_id(diagnostico.diagnosticar())
    assert {x["estado"] for x in r.values()} == {"ok"}
    assert r["lualatex"]["detalle"] == "lualatex versión de prueba"   # solo la primera línea
    assert r["miktex_auto"]["estado"] == "ok"
    assert "formato" not in r and "escritura" not in r                # sin proyecto no hay comprobaciones de proyecto


def test_todo_ausente_da_errores_y_no_lanza(monkeypatch):
    instalar(monkeypatch, set())
    r = por_id(diagnostico.diagnosticar())
    assert r["lualatex"]["estado"] == "error" and r["biber"]["estado"] == "error"
    assert r["glosarios"]["estado"] == "aviso" and r["git"]["estado"] == "aviso" and r["miktex"]["estado"] == "aviso"
    assert "miktex_auto" not in r                                      # no se puede leer: no hay fila
    for x in r.values():
        assert set(x) == {"id", "nombre", "estado", "detalle", "arreglo"}
        assert x["estado"] in ("ok", "aviso", "error")
        if x["estado"] != "ok":
            assert x["arreglo"], x["id"]


def test_una_comprobacion_que_revienta_no_tumba_las_demas(monkeypatch):
    instalar(monkeypatch, {"lualatex", "biber"})
    def malo(*a, **k):
        raise RuntimeError("fallo inventado")
    monkeypatch.setattr(diagnostico, "_git", malo)
    r = por_id(diagnostico.diagnosticar())
    assert r["git"]["estado"] == "error" and "fallo inventado" in r["git"]["detalle"]
    assert r["lualatex"]["estado"] == "ok"


def test_programa_que_no_responde_o_no_arranca(monkeypatch):
    monkeypatch.setattr(diagnostico.shutil, "which", lambda n: f"C:\\bin\\{n}.exe")
    monkeypatch.setattr(diagnostico, "_ejecutar",
                        lambda cmd: (None, "no respondió en 6 s") if "biber" in cmd[0] else (None, "acceso denegado"))
    r = por_id(diagnostico.diagnosticar())
    assert r["biber"]["estado"] == "aviso" and "no respondió" in r["biber"]["detalle"]
    assert r["lualatex"]["estado"] == "aviso" and "acceso denegado" in r["lualatex"]["detalle"]


def test_autoinstalacion_de_miktex(monkeypatch):
    instalar(monkeypatch, {"initexmf"}, {"initexmf": (0, "0")})
    r = por_id(diagnostico.diagnosticar())["miktex_auto"]
    assert r["estado"] == "aviso" and "AutoInstall=1" in r["arreglo"]
    instalar(monkeypatch, {"initexmf"}, {"initexmf": (1, "error raro")})
    assert "miktex_auto" not in por_id(diagnostico.diagnosticar())


def test_python_antiguo():
    assert diagnostico._python((3, 7, 9, "final", 0))["estado"] == "error"
    assert diagnostico._python()["estado"] == "ok"


def test_formato_ausente_en_el_log(monkeypatch, tmp_path):
    instalar(monkeypatch, set())
    (tmp_path / "build").mkdir()
    (tmp_path / "main.tex").write_text("\\documentclass{article}\n", encoding="utf-8")
    r = por_id(diagnostico.diagnosticar(tmp_path))
    assert "formato" not in r and r["escritura"]["estado"] == "ok"   # sin log no hay fila
    assert list((tmp_path / "build").iterdir()) == []                # la prueba de escritura no deja nada
    (tmp_path / "build" / "main.log").write_text("This is LuaTeX\n! I can't find the format file `lualatex.fmt'!\n", encoding="utf-8")
    r = por_id(diagnostico.diagnosticar(tmp_path))["formato"]
    assert r["estado"] == "error" and "miktex formats build lualatex" in r["arreglo"]
    (tmp_path / "build" / "main.log").write_text("Output written on main.pdf\n", encoding="utf-8")
    assert por_id(diagnostico.diagnosticar(tmp_path))["formato"]["estado"] == "ok"


def test_formato_ausente_en_el_estado_de_la_compilacion(monkeypatch, tmp_path):
    instalar(monkeypatch, set())
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / "status.json").write_text(
        '{"errores": [{"mensaje": "luatex: format file \\"lualatex.fmt\\" not found"}]}', encoding="utf-8")
    assert por_id(diagnostico.diagnosticar(tmp_path))["formato"]["estado"] == "error"


def test_sin_permiso_de_escritura(monkeypatch, tmp_path):
    instalar(monkeypatch, set())
    (tmp_path / "build").mkdir()
    def no(*a, **k):
        raise PermissionError(13, "Acceso denegado")
    monkeypatch.setattr(diagnostico.tempfile, "mkstemp", no)
    r = por_id(diagnostico.diagnosticar(tmp_path))["escritura"]
    assert r["estado"] == "error" and r["arreglo"]


@pytest.mark.parametrize("motor", ["pdflatex", "xelatex"])
def test_otro_motor_solo_si_el_documento_lo_pide(monkeypatch, tmp_path, motor):
    instalar(monkeypatch, {"lualatex"})
    (tmp_path / "main.tex").write_text("\\documentclass{article}\n", encoding="utf-8")
    assert motor not in por_id(diagnostico.diagnosticar(tmp_path))
    (tmp_path / "main.tex").write_text(f"% !TEX program = {motor}\n\\documentclass{{article}}\n", encoding="utf-8")
    r = por_id(diagnostico.diagnosticar(tmp_path))[motor]
    assert r["estado"] == "error" and motor in r["detalle"]


def test_endpoint_sin_proyecto(ed, monkeypatch):   # noqa: F811
    instalar(monkeypatch, set())
    code, r = ed("GET", "/api/diagnostico")
    assert code == 200
    ids = {c["id"] for c in r["comprobaciones"]}
    assert {"python", "lualatex", "biber", "git"} <= ids and "escritura" not in ids


def test_endpoint_con_proyecto(ed, monkeypatch, tmp_path):   # noqa: F811
    instalar(monkeypatch, set())
    (tmp_path / "main.tex").write_text("\\documentclass{article}\n", encoding="utf-8")
    monkeypatch.setattr(server, "ROOT", tmp_path)
    monkeypatch.setattr(server, "ABIERTO", True)
    code, r = ed("GET", "/api/diagnostico", proyecto=server.ident(tmp_path))
    assert code == 200 and "escritura" in {c["id"] for c in r["comprobaciones"]}
    code, r = ed("GET", "/api/diagnostico", proyecto="otro")   # una pestaña de otro proyecto: solo lo general
    assert code == 200 and "escritura" not in {c["id"] for c in r["comprobaciones"]}


def test_aviso_de_build_si_falta_un_programa(tmp_path, monkeypatch):
    import build
    rc, out = build.run(["programa_que_no_existe_xyz"], "x", cwd=tmp_path)
    assert rc == -1 and "Diagnóstico del entorno" in out


def test_sin_build_no_se_escribe_nada(monkeypatch, tmp_path):
    instalar(monkeypatch, set())
    r = por_id(diagnostico.diagnosticar(tmp_path))["escritura"]
    assert r["estado"] == "ok" and "no existe todavía" in r["detalle"]
    assert list(tmp_path.iterdir()) == []                              # ni build/ ni nada en la raíz


def test_la_prueba_de_escritura_reintenta_el_borrado(monkeypatch, tmp_path):
    (tmp_path / "build").mkdir()
    real, fallos = diagnostico.os.remove, []
    def remove(ruta):
        if not fallos:
            fallos.append(1)
            raise PermissionError(13, "bloqueado un momento")
        real(ruta)
    monkeypatch.setattr(diagnostico.os, "remove", remove)
    assert diagnostico._escritura(tmp_path)["estado"] == "ok" and fallos
    assert list((tmp_path / "build").iterdir()) == []


def test_el_formato_dice_de_cuando_es_la_compilacion(monkeypatch, tmp_path):
    instalar(monkeypatch, set())
    (tmp_path / "build").mkdir()
    log = tmp_path / "build" / "main.log"
    log.write_text("! I can't find the format file `lualatex.fmt'!\n", encoding="utf-8")
    diagnostico.os.utime(log, (1_700_000_000, 1_700_000_000))
    r = por_id(diagnostico.diagnosticar(tmp_path))["formato"]
    assert r["detalle"].startswith("Según la última compilación (") and "2023" in r["detalle"]


def test_ignora_un_programa_que_esta_dentro_del_proyecto(monkeypatch, tmp_path):
    proyecto = tmp_path / "proyecto"
    proyecto.mkdir()
    ajeno = proyecto / "lualatex.exe"
    ajeno.write_text("x", encoding="utf-8")
    bueno = tmp_path / "bin" / "biber.exe"
    bueno.parent.mkdir()
    bueno.write_text("x", encoding="utf-8")
    monkeypatch.setattr(diagnostico.shutil, "which", lambda n: str(ajeno if n == "lualatex" else bueno))
    assert diagnostico._buscar("lualatex", proyecto) is None
    assert diagnostico._buscar("biber", proyecto) == str(bueno)
    assert diagnostico._lualatex(proyecto)["estado"] == "error"


def test_el_subproceso_no_busca_en_la_carpeta_actual():
    assert diagnostico._entorno()["NoDefaultCurrentDirectoryInExePath"] == "1"


def test_la_carpeta_personal_sale_como_tilde(monkeypatch):
    monkeypatch.setattr(diagnostico.Path, "home", classmethod(lambda c: Path("C:/Users/alguien")))
    r = diagnostico._res("x", "n", "ok", r"En C:\Users\alguien\AppData\x y c:/users/alguien/y", "Mira C:\\Users\\Alguien\\z")
    assert r["detalle"].replace("\\", "/") == "En ~/AppData/x y ~/y"
    assert "alguien" not in (r["detalle"] + r["arreglo"]).lower()


def test_el_tiempo_maximo_es_real_aunque_un_nieto_siga_vivo(monkeypatch):
    """El hijo arranca un nieto que hereda la salida y duerme: con una tubería, esto colgaría hasta que el nieto muriera."""
    monkeypatch.setattr(diagnostico, "TIMEOUT", 1)
    codigo = ("import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)']); "
              "print('hola', flush=True); time.sleep(30)")
    t = diagnostico.time.monotonic()
    rc, txt = diagnostico._ejecutar([sys.executable, "-c", codigo])
    assert rc is None and "no respondió" in txt
    assert diagnostico.time.monotonic() - t < 8


def test_ejecutar_lee_la_primera_linea_y_el_codigo():
    rc, txt = diagnostico._ejecutar([sys.executable, "-c", "print('primera'); print('segunda')"])
    assert (rc, txt) == (0, "primera")
    assert diagnostico._ejecutar(["programa_que_no_existe_xyz"])[0] is None


def test_la_salida_se_decodifica_con_la_codificacion_local(monkeypatch):
    monkeypatch.setattr(diagnostico.locale, "getpreferredencoding", lambda do_setlocale=True: "cp1252")
    rc, txt = diagnostico._ejecutar([sys.executable, "-c", "import sys; sys.stdout.buffer.write('versión ñ'.encode('cp1252'))"])
    assert txt == "versión ñ"


def test_el_diagnostico_se_recuerda_5_segundos(monkeypatch, tmp_path):
    llamadas = []
    monkeypatch.setattr(diagnostico, "diagnosticar", lambda raiz, principal: llamadas.append(raiz) or [{"id": "x"}])
    diagnostico.diagnosticar_en_cache(tmp_path)
    diagnostico.diagnosticar_en_cache(tmp_path)
    assert len(llamadas) == 1
    diagnostico.diagnosticar_en_cache(None)                           # otro proyecto: otro diagnóstico
    assert len(llamadas) == 2
    monkeypatch.setattr(diagnostico, "VIGENCIA", 0)
    diagnostico.diagnosticar_en_cache(None)
    assert len(llamadas) == 3
