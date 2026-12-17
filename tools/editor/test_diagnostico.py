"""Diagnóstico del entorno: sin depender de lo que haya instalado en este equipo (which y subprocess simulados)."""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import diagnostico  # noqa: E402
import server  # noqa: E402
from test_proyectos import ed  # noqa: E402,F401


def falso_run(salidas):
    """subprocess.run simulado: salidas[nombre del programa] = (rc, texto)."""
    def run(cmd, **kw):
        nombre = Path(cmd[0]).stem
        rc, txt = salidas[nombre]
        return subprocess.CompletedProcess(cmd, rc, stdout=txt, stderr="")
    return run


def instalar(monkeypatch, presentes, salidas=None):
    monkeypatch.setattr(diagnostico.shutil, "which", lambda n: f"C:\\bin\\{n}.exe" if n in presentes else None)
    base = {n: (0, f"{n} versión de prueba\nsegunda línea") for n in presentes}
    base.update(salidas or {})
    monkeypatch.setattr(diagnostico.subprocess, "run", falso_run(base))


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
    def run(cmd, **kw):
        if "biber" in cmd[0]:
            raise subprocess.TimeoutExpired(cmd, 6)
        raise PermissionError("acceso denegado")
    monkeypatch.setattr(diagnostico.subprocess, "run", run)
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
