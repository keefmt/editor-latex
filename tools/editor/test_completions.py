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


def test_cada_etiqueta_lleva_su_pie_o_su_titulo():
    t = (r"\chapter[Corto]{El \emph{huerto} en \gls{ph}}\label{ch:huerto}" "\n"
         r"\section{Suelo}" "\n" r"\label{sec:suelo}" "\n"
         r"\begin{figure}[htbp]" "\n" r"\includegraphics{a}" "\n"
         r"\caption[Corta]{Rendimiento \textbf{medio} en 5\,\% \parencite{garcia2020}}\label{fig:a}" "\n" r"\end{figure}" "\n"
         r"\begin{table}" "\n" r"\label{tab:antes}\caption{Riego por" "\n" r"parcela}" "\n" r"\end{table}" "\n"
         r"\begin{equation}" "\n" r"x=1\label{eq:x}" "\n" r"\end{equation}" "\n"
         r"\begin{figure}\begin{subfigure}{3cm}\caption{Norte}\label{fig:n}\end{subfigure}" "\n"
         r"\begin{subfigure}{3cm}\caption{Sur}\label{fig:s}\end{subfigure}" "\n" r"\caption{Parcelas}\label{fig:todas}\end{figure}" "\n"
         r"\begin{figure}\caption{}\label{fig:vacia}\end{figure}" "\n"
         r"% \section{Falsa}\label{sec:falsa}" "\n" r"\paragraph{Nota} Texto.\label{par:nota}")
    r = server.describir_etiquetas(t)
    assert r == {"ch:huerto": "El huerto en ph", "sec:suelo": "Suelo", "fig:a": "Rendimiento medio en 5 %",
                 "tab:antes": "Riego por parcela", "eq:x": "", "fig:n": "Norte", "fig:s": "Sur",
                 "fig:todas": "Parcelas", "fig:vacia": "", "par:nota": "Nota"}


def test_etiquetas_con_latex_a_medias_no_fallan():
    for t in (r"\section{Sin cerrar \label{a}", r"\end{figure}\label{a}", r"\begin{figure}\caption{x\label{a}", r"\label{a}"):
        assert list(server.describir_etiquetas(t)) == ["a"]


def test_titulo_dentro_de_un_entorno_envolvente():
    t = (r"\begin{appendices}\section{Datos}\label{sec:d}\begin{figure}\caption{}\label{fig:v}\end{figure}"
         r"\section{Otros}\label{sec:o}\end{appendices}")
    assert server.describir_etiquetas(t) == {"sec:d": "Datos", "fig:v": "", "sec:o": "Otros"}


def test_las_citas_se_leen_igual_para_completar_y_para_ir_a_la_definicion(tmp_path, monkeypatch):
    (tmp_path / "bib").mkdir()
    (tmp_path / "capitulos").mkdir()
    bib = "@comment{no, x}\n@string{s = {x}}\n@article{uno2020,\n title={x}}\n  @book( dos2021 ,\n title={y}}\n"
    (tmp_path / "bib" / "tesis.bib").write_text(bib, encoding="utf-8")
    monkeypatch.setattr(server, "ROOT", tmp_path)
    assert server.api_completions()["cites"] == ["dos2021", "uno2020"]
    assert [server.api_definicion({"tipo": ["cita"], "clave": [c]})["linea"] for c in ("uno2020", "dos2021")] == [3, 5]


def test_api_completions_lista_graficos_y_ficheros_tex_sin_salir_del_proyecto(tmp_path, monkeypatch):
    (tmp_path / "capitulos").mkdir()
    (tmp_path / "figuras" / "cap01").mkdir(parents=True)
    (tmp_path / "tablas").mkdir()
    (tmp_path / "build").mkdir()
    (tmp_path / ".oculta").mkdir()
    for f in ("figuras/cap01/mapa.pdf", "figuras/foto.PNG", "figuras/nota.txt", "build/x.pdf", ".oculta/y.png"):
        (tmp_path / f).write_bytes(b"x")
    (tmp_path / "tablas" / "datos.tex").write_text("a", encoding="utf-8")
    (tmp_path / "capitulos" / "uno.tex").write_text("b", encoding="utf-8")
    monkeypatch.setattr(server, "ROOT", tmp_path)
    r = server.api_completions()["ficheros"]
    assert r["graficos"] == ["figuras/cap01/mapa", "figuras/foto"]
    assert r["tex"] == ["capitulos/uno", "tablas/datos"]
    assert not any(x.startswith(("..", "/")) or ":" in x for x in r["graficos"] + r["tex"])


def test_api_completions_ficheros_en_proyecto_vacio(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "ROOT", tmp_path)
    assert server.api_completions()["ficheros"] == {"graficos": [], "tex": []}


def test_ficheros_referenciables_ignora_build_en_cualquier_caja_y_los_enlaces(tmp_path, monkeypatch):
    import subprocess
    (tmp_path / "Build").mkdir()
    (tmp_path / "Tools").mkdir()
    (tmp_path / "figuras" / "cap01").mkdir(parents=True)
    for f in ("Build/x.pdf", "Tools/y.pdf", "figuras/cap01/mapa.pdf"):
        (tmp_path / f).write_bytes(b"x")
    r = subprocess.run(["cmd", "/c", "mklink", "/J", str(tmp_path / "figuras" / "enlace"), str(tmp_path / "figuras" / "cap01")],
                       capture_output=True)
    monkeypatch.setattr(server, "ROOT", tmp_path)
    assert server.ficheros_referenciables()["graficos"] == ["figuras/cap01/mapa"], r.returncode


def test_ficheros_referenciables_tiene_un_limite(tmp_path, monkeypatch):
    for i in range(30):
        (tmp_path / f"f{i}.tex").write_text("a", encoding="utf-8")
    monkeypatch.setattr(server, "ROOT", tmp_path)
    monkeypatch.setattr(server, "MAX_FICHEROS_REF", 10)
    assert len(server.ficheros_referenciables()["tex"]) == 10


def test_bib_firma_cambia_si_el_bib_cambia_fuera(tmp_path, monkeypatch):
    (tmp_path / "bib").mkdir()
    (tmp_path / "capitulos").mkdir()
    bib = tmp_path / "bib" / "tesis.bib"
    bib.write_text("@article{uno2020,\n title={x}}\n", encoding="utf-8")
    monkeypatch.setattr(server, "ROOT", tmp_path)
    a = server.api_bib_firma()["firma"]
    assert a and server.api_bib_firma()["firma"] == a            # estable si nada cambia
    assert server.api_completions()["bib_firma"] == a             # la misma que se guarda con las citas
    bib.write_text("@article{uno2020,\n title={x}}\n@book{dos2021,\n title={y}}\n", encoding="utf-8")
    assert server.api_bib_firma()["firma"] != a
    assert "dos2021" in server.api_completions()["cites"]


def test_bib_firma_cambia_con_un_bib_nuevo_o_borrado(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "ROOT", tmp_path)               # proyecto simple: todos los .bib
    (tmp_path / "a.bib").write_text("@misc{a,}\n", encoding="utf-8")
    uno = server.bib_firma(fresco=True)
    (tmp_path / "otro.bib").write_text("@misc{b,}\n", encoding="utf-8")
    assert server.bib_firma() == uno                             # la lista de .bib se recuerda 30 s: aún no lo ve
    assert server.bib_firma(fresco=True) != uno                  # un .bib nuevo, con un recorrido completo
    (tmp_path / "otro.bib").unlink()
    assert server.bib_firma(fresco=True) == uno


def test_bib_firma_no_recorre_el_proyecto_cada_vez_y_olvida_al_cambiar_de_proyecto(tmp_path, monkeypatch):
    a, b = tmp_path / "a", tmp_path / "b"
    for d in (a, b):
        d.mkdir()
        (d / "x.bib").write_text("@misc{k,}\n", encoding="utf-8")
    monkeypatch.setattr(server, "ROOT", a)
    recorridos = []
    real = server.fuentes
    monkeypatch.setattr(server, "fuentes", lambda *e: recorridos.append(1) or real(*e))
    for _ in range(3):
        server.bib_firma()
    assert len(recorridos) == 1
    monkeypatch.setattr(server, "ROOT", b)                       # otro proyecto: lista nueva
    server.bib_firma()
    assert len(recorridos) == 2
    (b / "x.bib").unlink()                                       # un .bib borrado se nota sin recorrer
    assert server.bib_firma() == "" and len(recorridos) == 2


def test_bib_firma_sin_bib(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "ROOT", tmp_path)
    assert server.api_bib_firma() == {"firma": ""}
    (tmp_path / "capitulos").mkdir()                            # tesis sin bib/tesis.bib
    assert server.api_bib_firma() == {"firma": ""}


def test_api_completions_dice_en_que_ficheros_se_define_cada_etiqueta(tmp_path, monkeypatch):
    (tmp_path / "capitulos").mkdir()
    (tmp_path / "build").mkdir()
    (tmp_path / "capitulos" / "a.tex").write_text(r"\label{sec:dos}" "\n" r"\label{sec:solo_a}", encoding="utf-8")
    (tmp_path / "capitulos" / "b.tex").write_text(r"\label{sec:dos}" "\n" r"% \label{sec:comentada}", encoding="utf-8")
    (tmp_path / "build" / "x.tex").write_text(r"\label{sec:ignorada}", encoding="utf-8")
    monkeypatch.setattr(server, "ROOT", tmp_path)
    d = server.api_completions()["labels_donde"]
    assert d == {"sec:dos": ["capitulos/a.tex", "capitulos/b.tex"], "sec:solo_a": ["capitulos/a.tex"]}


def test_las_claves_de_label_se_normalizan_como_en_check_refs():
    t = "\\label {x} \\label{ y } \\label{#1} \\label{ } % \\label{comentada}"
    assert sorted(server.describir_etiquetas(t)) == ["x", "y"]


def test_api_completions_devuelve_los_bibitem_del_proyecto(tmp_path, monkeypatch):
    (tmp_path / "bib.tex").write_text("\\begin{thebibliography}{9}\n\\bibitem{kn} A.\n\\bibitem [Ab]{ab} B.\n"
                                    "% \\bibitem{comentado}\n\\bibitem{#1} C.\n\\end{thebibliography}", encoding="utf-8")
    monkeypatch.setattr(server, "ROOT", tmp_path)
    assert server.api_completions()["bibitems"] == ["ab", "kn"]
