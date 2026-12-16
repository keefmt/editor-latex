"""Pruebas de la extraccion de macros y siglas del editor (pytest, solo stdlib)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import server  # noqa: E402


def test_macros_newcommand_variantes():
    t = (r"\newcommand{\TODO}[1]{\todo[inline]{#1}}" "\n"
         r"\newcommand\foo{x}" "\n"
         r"\renewcommand{\bar}[2]{#1#2}" "\n"
         r"% \newcommand{\comentada}{no}" "\n")
    r = {m["nombre"]: m["nargs"] for m in server.extraer_macros(t)}
    assert r == {"\\TODO": 1, "\\foo": 0, "\\bar": 2}


def test_macros_newdocumentcommand_cuenta_obligatorios():
    t = r"\NewDocumentCommand{\qq}{m O{x} m}{#1#3}" "\n" r"\NewDocumentCommand\sin{}{}"
    r = {m["nombre"]: m["nargs"] for m in server.extraer_macros(t)}
    assert r["\\qq"] == 2 and r["\\sin"] == 0


def test_siglas_newacronym_con_opciones_y_llaves_anidadas():
    t = (r"\newacronym{flu}{FLU}{Frentes Litorales Urbanos}" "\n"
         r"\newacronym[plural=GCMs]{gcm}{GCM}{Modelo de {Circulaci\'on} Global}" "\n"
         r"% \newacronym{x}{X}{comentada}")
    r = server.extraer_siglas(t)
    assert [s["clave"] for s in r] == ["flu", "gcm"]
    assert r[1]["corta"] == "GCM" and "Global" in r[1]["larga"]


def test_siglas_newglossaryentry():
    t = r"\newglossaryentry{pleamar}{name={pleamar}, description={Nivel maximo de marea}}"
    r = server.extraer_siglas(t)
    assert r == [{"clave": "pleamar", "corta": "pleamar", "larga": "Nivel maximo de marea"}]


def test_api_completions_usa_ficheros_temporales(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir()
    (tmp_path / "glosario").mkdir()
    (tmp_path / "bib").mkdir()
    (tmp_path / "config" / "macros.tex").write_text(r"\newcommand{\a}[1]{#1}", encoding="utf-8")
    (tmp_path / "glosario" / "siglas.tex").write_text(r"\newacronym{k}{K}{Larga}", encoding="utf-8")
    (tmp_path / "bib" / "tesis.bib").write_text("@article{uno2020,\n title={x}}\n", encoding="utf-8")
    (tmp_path / "cap.tex").write_text(r"\label{sec:uno}", encoding="utf-8")
    monkeypatch.setattr(server, "ROOT", tmp_path)
    r = server.api_completions()
    assert r["cites"] == ["uno2020"] and r["labels"] == ["sec:uno"]
    assert r["macros"] == [{"nombre": "\\a", "nargs": 1}]
    assert r["siglas"][0]["clave"] == "k"
