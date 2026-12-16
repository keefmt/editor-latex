"""Pruebas de la preparacion del LaTeX para Word y de la compilacion sin imagenes (sin pandoc ni LaTeX)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build  # noqa: E402
import exportar_word as w  # noqa: E402

SIGLAS = w.leer_siglas(r"\newacronym{flu}{FLU}{Frentes Litorales} \newacronym[longplural={Vidas}]{v}{V}{Vida}")
ET = {"fig:a": {"n": "2.3", "pag": "9", "titulo": "T", "tipo": "figure"}, "fig:b": {"n": "2.4", "tipo": "figure"},
      "eq:a": {"n": "2.1", "tipo": "equation"}, "sec:a": {"n": "2.1", "tipo": "section"}}


@pytest.fixture
def prep(tmp_path, monkeypatch):
    monkeypatch.setattr(w, "ROOT", tmp_path.resolve())

    def hacer(t):
        p = w.Preparador(t, SIGLAS, ET, tmp_path, ["figuras/"])
        return p.procesar(), list(p.avisos)
    return hacer


def test_siglas(prep):
    assert prep(r"\gls{flu}, \gls{flu}, \glspl{v}, \acrshort{v}, \acrlong{flu}, \acrfull{flu}")[0] == \
        "Frentes Litorales (FLU), FLU, Vidas (Vs), V, Frentes Litorales, Frentes Litorales (FLU)"
    assert prep(r"\gls{nada}")[1] == ["La sigla 'nada' no está definida."]


def test_referencias(prep):
    assert prep(r"\cref{fig:a,fig:b} y \Cref{fig:a}")[0] == \
        r"Figs.~\hyperref[fig:a]{2.3} and \hyperref[fig:b]{2.4} y Figure~\hyperref[fig:a]{2.3}"
    assert prep(r"\cref{eq:a}, \eqref{eq:a}")[0] == "Eq.~(2.1), (2.1)"
    t, avisos = prep(r"\ref{no:existe}")
    assert "??" in t and len(avisos) == 1


def test_numeracion(prep):
    t, _ = prep(r"\frontmatter\chapter{P}\mainmatter\chapter{A}\section[c]{B}\section*{S}\subsection{C}"
                r"\chapter{D}\section{E}\appendix\chapter{F}\section{G}")
    assert t == (r"\chapter{P}\chapter{1 A}\section{1.1 B}\section*{S}\subsection{1.1.1 C}"
                 r"\chapter{2 D}\section{2.1 E}\chapter{A F}\section{A.1 G}")


def test_pies(prep):
    t, _ = prep(r"\mainmatter\chapter{A}\begin{figure}\caption[c]{Uno}\end{figure}\begin{figure}\caption{Dos}\label{fig:a}\end{figure}"
                r"\begin{figure}\begin{subfigure}{1cm}\caption{x}\end{subfigure}\caption{Tres}\end{figure}\begin{table}\caption{T}\end{table}")
    for x in ("Figure 1.1: Uno", "Figure 2.3: Dos", "(a) x", "Figure 1.4: Tres", "Table 1.1: T"):
        assert x in t


def test_numero_de_ecuacion_al_final(prep):
    assert prep(r"\begin{equation}\label{eq:a} a=b\end{equation}")[0] == r"\begin{equation} a=b\qquad\text{(2.1)}\end{equation}"
    assert prep(r"\begin{align}\label{eq:a} a\\ b\end{align}")[0] == r"\begin{align} a\qquad\text{(2.1)}\\ b\end{align}"


def test_columnas_y_comentarios():
    assert w.columnas(r"lS[table-format=2.1]>{\Small}p{3cm}") == r"lc>{\Small}p{3cm}"
    assert w.sin_comentarios("a %x\n\nb 5\\% c%y\n  d") == "a \n\nb 5\\% cd"


def test_imagenes(prep, tmp_path):
    (tmp_path / "figuras").mkdir()
    (tmp_path / "figuras" / "a_b.png").write_bytes(b"x")
    t, avisos = prep(r"\includegraphics[width=3cm,trim=1 1 1 1]{a_b}\includegraphics{falta}")
    assert r"\includegraphics[width=3cm]{img1.png}" in t and "[Imagen:" in t
    assert len(avisos) == 2


def test_llave_sin_cerrar_se_explica(prep):
    with pytest.raises(w.Fallo, match="sin cerrar"):
        prep(r"\cref{fig:a")


def test_solo_lee_dentro_de_la_tesis(prep, tmp_path):
    assert w.leer("../../fuera.tex") is None


def test_compilar_sin_imagenes():
    assert build.entrada_tex() == "main.tex"
    t = build.entrada_tex("capitulos/01", True)
    assert r"\AddToHook{env/figure/begin}{\setkeys{Gin}{draft}}" in t and t.endswith(r"\includeonly{capitulos/01}\input{main.tex}")
    assert build.entrada_tex(None, True).endswith(r"\input{main.tex}")
