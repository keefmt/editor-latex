"""Cambio de motor: LuaLaTeX o pdfLaTeX."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import motor
import server

BASICO = Path(__file__).resolve().parent / "plantillas" / "basico" / "main.tex"
DOC = "\\documentclass{article}\n\\usepackage{fontspec} % fuentes\n\\begin{document}\nHola\n\\end{document}\n"


@pytest.fixture
def proyecto(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "ROOT", tmp_path)
    monkeypatch.setattr(server, "PRINCIPAL", "main.tex")
    monkeypatch.setattr(server, "ULTIMO_MOTOR", None)
    (tmp_path / "config").mkdir()
    return tmp_path


def test_ida_y_vuelta(proyecto):
    main = proyecto / "main.tex"
    main.write_bytes(DOC.replace("\n", "\r\n").encode())
    r = server.api_motor({"motor": "pdflatex"})
    t = main.read_bytes().decode()
    assert r == {"motor": "pdflatex", "cambiados": ["main.tex"]}
    assert t.startswith("% !TEX program = pdflatex\r\n") and "\n" not in t.replace("\r\n", "")
    assert "\\ifPDFTeX\r\n  \\usepackage[T1]{fontenc}\r\n  \\usepackage{lmodern}\r\n\\else\r\n  \\usepackage{fontspec}\r\n\\fi" in t
    server.api_motor({"motor": "lualatex"})
    server.api_motor({"motor": "pdflatex"})
    assert main.read_bytes().decode() == t   # no acumula bloques ni lineas


def test_fuentes_en_otro_fichero_y_deshacer(proyecto):
    main, pre = proyecto / "main.tex", proyecto / "config" / "preambulo.tex"
    main.write_text("\\documentclass{book}\n\\input{config/preambulo}\n", encoding="utf-8")
    pre.write_text("\\usepackage[no-math]{fontspec}\n\\usepackage{xcolor}\n", encoding="utf-8")
    antes = main.read_bytes(), pre.read_bytes()
    r = server.api_motor({"motor": "pdflatex"})
    assert sorted(r["cambiados"]) == ["config/preambulo.tex", "main.tex"]
    assert "  \\usepackage[no-math]{fontspec}" in pre.read_text(encoding="utf-8")
    assert sorted(server.api_motor({"deshacer": True})["cambiados"]) == ["config/preambulo.tex", "main.tex"]
    assert (main.read_bytes(), pre.read_bytes()) == antes
    assert server.api_motor({"deshacer": True})["cambiados"] == []


def test_deshacer_no_pisa_lo_editado(proyecto):
    main = proyecto / "main.tex"
    main.write_text(DOC, encoding="utf-8")
    server.api_motor({"motor": "pdflatex"})
    editado = main.read_text(encoding="utf-8") + "% mas\n"
    main.write_text(editado, encoding="utf-8")
    assert server.api_motor({"deshacer": True})["cambiados"] == []
    assert main.read_text(encoding="utf-8") == editado


@pytest.mark.parametrize("linea", ["\\setmainfont{Arial}", "\\usepackage{amsmath,unicode-math}", "\\directlua{x=1}"])
def test_sin_equivalente_no_cambia_nada(proyecto, linea):
    main = proyecto / "main.tex"
    main.write_text(DOC.replace("\\begin{document}", linea + "\n\\begin{document}"), encoding="utf-8")
    antes = main.read_bytes()
    with pytest.raises(server.ApiError) as e:
        server.api_motor({"motor": "pdflatex"})
    assert "línea 3" in e.value.msg and main.read_bytes() == antes


def test_lo_comentado_y_lo_condicional_no_cuentan():
    t = "% \\setmainfont{Arial}\n\\ifPDFTeX\\else\n\\setmainfont{Arial}\n\\fi\n"
    assert all(motor.en_condicional(t, m.start(1)) for m in motor.RE_SOLO_UNICODE.finditer(t))
    assert motor.con_fuentes("% \\usepackage{fontspec}\n") == "% \\usepackage{fontspec}\n"


def test_respeta_fontenc_y_quita_xelatex():
    assert "fontenc" not in motor.con_fuentes("\\usepackage{fontspec}\n", con_fontenc=True)
    assert motor.con_motor("% !TEX program = xelatex\nx", "lualatex") == "% !TEX program = lualatex\nx"
    assert motor.con_motor("x", "lualatex") == "x"


def test_la_plantilla_vale_para_los_dos():
    t = BASICO.read_text(encoding="utf-8")
    assert motor.con_fuentes(t) == t and "\\ifPDFTeX" in t
