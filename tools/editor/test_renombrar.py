"""Renombrar labels, citas y siglas en el proyecto: alcance, reglas, comprobaciones, copias, deshacer y seguridad
(pytest, solo stdlib)."""
import http.client
import json
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import historial  # noqa: E402
import renombrar  # noqa: E402
import server  # noqa: E402

CAP1 = ("\\chapter{Uno}\\label{a}\n"
        "Ver \\ref{a} y \\ref*{a}, \\eqref{ab}, \\cref{a,b}, \\Cref*{b, a}.\n"
        "Rango \\crefrange{a}{b} y \\Crefrange*{b}{a}; \\labelcref{a,b} \\vpageref[antes]{a}.\n"
        "Ver \\hyperref[a]{el capitulo}, \\hyperref[b,a]{x} y \\vrefrange{a}{b}.\n"
        "% antes estaba en \\ref{a} (comentario)\n"
        "Con 50\\% se ve \\autoref{a}. Otra: \\ref{a:x} y \\ref{xa}.\n"
        "\\newcommand{\\fig}[1]{\\ref{fig:#1}\\label{a#1}}\n")
CAP2 = ("\\chapter{Dos}\\label{b}\n"
        "Vuelve a \\nameref{a}\n"
        "y \\subref{a} \\namecref{a} \\autopageref{a}.\n")
SIGLAS = ("\\newacronym{ph}{pH}{potencial de hidrogeno}\n"
          "\\newglossaryentry{suelo}{name={suelo}, description={la tierra}}\n")
CAP3 = ("\\chapter{Tres}\n"
        "El \\gls{ph} y el \\glspl{ph}, \\Gls*{ph}; \\acrshort{ph} \\glsentryfull{suelo} \\gls[format=x]{ph}.\n"
        "% \\gls{ph} comentado\n"
        "Cita \\cite{k1} y \\cite[p.~3]{k2, k1}, \\textcite{k1}, \\nocite{*}, \\nocite{k1,k3}.\n"
        "Macro \\newcommand{\\c}[1]{\\cite{k1#1}} y \\cite{k10}.\n")
BIB = ("@book{k1,\n  title = {Uno},\n}\n\n@article{k2,\n  title = {Dos},\n}\n\n@book{k3,\n  title = {Tres},\n}\n"
       "@book{k9,\n  title = {Nueve},\n}\n")


def esc(rel, texto, raiz):
    p = raiz / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(texto.encode("utf-8"))


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    for d in ("build", "tools"):
        (tmp_path / d).mkdir()
    esc("capitulos/01_uno.tex", CAP1, tmp_path)
    esc("capitulos/02_dos.tex", CAP2, tmp_path)
    esc("capitulos/03_tres.tex", CAP3, tmp_path)
    esc("glosario/siglas.tex", SIGLAS, tmp_path)
    esc("bib/tesis.bib", BIB, tmp_path)
    esc("build/x.tex", "\\ref{a} \\cite{k1}\n", tmp_path)
    esc("tools/y.tex", "\\ref{a} \\cite{k1}\n", tmp_path)
    monkeypatch.setattr(server, "ROOT", tmp_path)
    return tmp_path


def leer(raiz, rel):
    return (raiz / rel).read_bytes()


def previa(tipo, viejo, nuevo=None):
    b = {"tipo": tipo, "viejo": viejo}
    if nuevo is not None:
        b["nuevo"] = nuevo
    return server.api_renombrar_clave_previa(b)


def renombrar_todo(tipo, viejo, nuevo, **extra):
    """Lo mismo que hace la interfaz: vista previa y luego aplicar lo que se vio."""
    p = previa(tipo, viejo, nuevo)
    esperado = [{k: a[k] for k in ("fichero", "linea", "col", "len", "comentario")} for a in p["apariciones"]]
    return server.api_renombrar_clave({"tipo": tipo, "viejo": viejo, "nuevo": nuevo, "esperado": esperado, **extra})


# ------------------------------------------------------------ labels
def test_etiqueta_en_dos_ficheros(raiz):
    p = previa("etiqueta", "a", "z")
    assert "conflicto" not in p and "aviso_bib" not in p
    marcas = {(x["fichero"], x["linea"]): x["comentario"] for x in p["apariciones"]}
    assert marcas[("capitulos/01_uno.tex", 5)] is True and marcas[("capitulos/01_uno.tex", 2)] is False
    assert p["ficheros"] == 2
    assert not any(x["fichero"] in ("build/x.tex", "tools/y.tex") for x in p["apariciones"])
    r = renombrar_todo("etiqueta", "a", "z")
    assert r["ok"] and r["saltados"] == [] and r["deshacer_id"]
    assert {c["fichero"] for c in r["cambiados"]} == {"capitulos/01_uno.tex", "capitulos/02_dos.tex"}
    assert leer(raiz, "capitulos/01_uno.tex").decode() == (
        "\\chapter{Uno}\\label{z}\n"
        "Ver \\ref{z} y \\ref*{z}, \\eqref{ab}, \\cref{z,b}, \\Cref*{b, z}.\n"
        "Rango \\crefrange{z}{b} y \\Crefrange*{b}{z}; \\labelcref{z,b} \\vpageref[antes]{z}.\n"
        "Ver \\hyperref[z]{el capitulo}, \\hyperref[b,z]{x} y \\vrefrange{z}{b}.\n"
        "% antes estaba en \\ref{z} (comentario)\n"
        "Con 50\\% se ve \\autoref{z}. Otra: \\ref{a:x} y \\ref{xa}.\n"
        "\\newcommand{\\fig}[1]{\\ref{fig:#1}\\label{a#1}}\n")
    assert leer(raiz, "capitulos/02_dos.tex").decode() == (
        "\\chapter{Dos}\\label{b}\nVuelve a \\nameref{z}\ny \\subref{z} \\namecref{z} \\autopageref{z}.\n")
    assert leer(raiz, "build/x.tex") == b"\\ref{a} \\cite{k1}\n" and leer(raiz, "tools/y.tex") == b"\\ref{a} \\cite{k1}\n"
    assert leer(raiz, "bib/tesis.bib").decode() == BIB
    # no queda la clave vieja en ninguna macro que entienda check_refs
    assert previa("etiqueta", "a")["apariciones"] == []


def test_etiqueta_viva_con_la_misma_clave_en_dos_labels(raiz):
    esc("capitulos/04.tex", "\\label{a}\n", raiz)   # duplicado: se cambian los dos
    r = renombrar_todo("etiqueta", "a", "z")
    assert "capitulos/04.tex" in {c["fichero"] for c in r["cambiados"]}
    assert leer(raiz, "capitulos/04.tex") == b"\\label{z}\n"


def test_etiqueta_rechaza_una_que_ya_existe(raiz):
    p = previa("etiqueta", "a", "b")
    assert "label{b}" in p["conflicto"]
    antes = {r: leer(raiz, r) for r in ("capitulos/01_uno.tex", "capitulos/02_dos.tex")}
    with pytest.raises(server.ApiError) as e:
        renombrar_todo("etiqueta", "a", "b")
    assert e.value.code == 409
    assert {r: leer(raiz, r) for r in antes} == antes
    assert server.leer_deshacer() is None


def test_un_label_solo_en_un_comentario_no_cuenta_como_existente(raiz):
    esc("capitulos/04.tex", "% \\label{libre}\n", raiz)
    assert "conflicto" not in previa("etiqueta", "a", "libre")


def test_las_claves_con_almohadilla_no_se_tocan(raiz):
    esc("capitulos/04.tex", "\\newcommand{\\f}[1]{\\label{a#1} \\ref{#1} \\ref{a} \\cite{#1}}\n", raiz)
    renombrar_todo("etiqueta", "a", "z")
    assert leer(raiz, "capitulos/04.tex") == b"\\newcommand{\\f}[1]{\\label{a#1} \\ref{#1} \\ref{z} \\cite{#1}}\n"
    for tipo in ("etiqueta", "cita", "sigla"):
        with pytest.raises(server.ApiError) as e:
            previa(tipo, "a#1", "z")
        assert e.value.code == 400


# ------------------------------------------------------------ citas
def test_cita_solo_en_tex_y_nunca_en_el_bib(raiz):
    bib = leer(raiz, "bib/tesis.bib")
    p = previa("cita", "k1", "k9")
    assert "aviso_bib" not in p and "conflicto" not in p and p["aviso_fusion"] is True   # k9 ya existe: fusión
    assert [x["linea"] for x in p["apariciones"] if x["fichero"] == "capitulos/03_tres.tex"] == [4, 4, 4, 4]
    r = renombrar_todo("cita", "k1", "k9", confirmar_fusion=True)
    assert r["saltados"] == []
    assert leer(raiz, "capitulos/03_tres.tex").decode() == (
        "\\chapter{Tres}\n"
        "El \\gls{ph} y el \\glspl{ph}, \\Gls*{ph}; \\acrshort{ph} \\glsentryfull{suelo} \\gls[format=x]{ph}.\n"
        "% \\gls{ph} comentado\n"
        "Cita \\cite{k9} y \\cite[p.~3]{k2, k9}, \\textcite{k9}, \\nocite{*}, \\nocite{k9,k3}.\n"
        "Macro \\newcommand{\\c}[1]{\\cite{k1#1}} y \\cite{k10}.\n")
    assert leer(raiz, "bib/tesis.bib") == bib
    assert leer(raiz, "build/x.tex") == b"\\ref{a} \\cite{k1}\n"


def test_cita_nocite_estrella_no_se_toca(raiz):
    with pytest.raises(server.ApiError) as e:
        previa("cita", "*", "k9")
    assert e.value.code == 400
    with pytest.raises(server.ApiError) as e:
        previa("cita", "k1", "*")
    assert e.value.code == 400


def test_cita_a_una_clave_que_no_esta_en_el_bib_pide_confirmacion(raiz):
    p = previa("cita", "k1", "nueva")
    assert p["aviso_bib"] is True
    antes = leer(raiz, "capitulos/03_tres.tex")
    with pytest.raises(server.ApiError) as e:
        renombrar_todo("cita", "k1", "nueva")
    assert e.value.code == 409 and "bib" in e.value.msg
    with pytest.raises(server.ApiError):
        renombrar_todo("cita", "k1", "nueva", confirmar_sin_bib=False)
    assert leer(raiz, "capitulos/03_tres.tex") == antes
    r = renombrar_todo("cita", "k1", "nueva", confirmar_sin_bib=True)
    assert r["ok"] and b"\\cite{nueva}" in leer(raiz, "capitulos/03_tres.tex")


def test_cita_a_un_bibitem_de_un_tex_no_avisa(raiz):
    esc("capitulos/04.tex", "\\begin{thebibliography}{9}\n\\bibitem{manual} Un libro.\n\\end{thebibliography}\n", raiz)
    p = previa("cita", "k1", "manual")
    assert "aviso_bib" not in p and p["aviso_fusion"] is True   # ya es la clave de otra referencia


def test_cita_a_una_clave_que_ya_existe_pide_confirmar_la_fusion(raiz):
    antes = leer(raiz, "capitulos/03_tres.tex")
    for extra in ({}, {"confirmar_fusion": False}, {"confirmar_sin_bib": True}):
        with pytest.raises(server.ApiError) as e:
            renombrar_todo("cita", "k1", "k2", **extra)
        assert e.value.code == 409 and "fund" in e.value.msg
    assert leer(raiz, "capitulos/03_tres.tex") == antes
    assert renombrar_todo("cita", "k1", "k2", confirmar_fusion=True)["ok"]
    # una clave que no existe pide la otra confirmación, no esta
    assert "aviso_fusion" not in previa("cita", "k1", "libre") and previa("cita", "k1", "libre")["aviso_bib"]
    with pytest.raises(server.ApiError) as e:
        renombrar_todo("cita", "k2", "libre", confirmar_fusion=True)
    assert "bib" in e.value.msg


def test_multicitas_en_todos_los_grupos(raiz):
    esc("capitulos/04.tex", "\\cites[a]{k1}[b]{k2,k1}\\Textcites{k1}{k3}\\parencites(x)(y)[p]{k1}\\autocites{k2}[ver]{k1}"
        "\\footcites{k1}\\smartcites{k1}\\supercites{k1}\\Cites{k1}\\newcites{k1}{Titulo}\n", raiz)
    r = renombrar_todo("cita", "k1", "k9", confirmar_fusion=True)
    t = leer(raiz, "capitulos/04.tex").decode()
    assert "k1" in t.split("\\newcites")[1] and t.count("k9") == 8   # \newcites no es una cita
    assert "{k1}[b]" not in t and "[ver]{k9}" in t and "\\Textcites{k9}{k3}" in t
    assert r["saltados"] == []


def test_bibitem_en_los_tex(raiz):
    esc("capitulos/04.tex", "\\begin{thebibliography}{9}\n\\bibitem[Uno(2020)]{k1} Un libro.\n\\bibitem{k5} Otro.\n\\end{thebibliography}\n", raiz)
    renombrar_todo("cita", "k1", "nueva", confirmar_sin_bib=True)
    assert leer(raiz, "capitulos/04.tex").decode().count("\\bibitem[Uno(2020)]{nueva}") == 1
    assert leer(raiz, "bib/tesis.bib").decode() == BIB


@pytest.mark.parametrize("macro", ["glssymbol", "Glssymbol", "glsdesc", "Glsdesc", "glsname", "Glsname", "glsuseri", "glsuserii",
                                   "glsuseriii", "glsuseriv", "glsuserv", "glsuservi", "Glsuseri", "glsxtrshort", "glsxtrlong",
                                   "glsxtrfull", "Glsxtrshort", "Glsxtrfull", "glsxtrshortpl", "glsxtrlongpl", "Glsxtrlongpl"])
def test_siglas_en_mas_macros(raiz, macro):
    esc("capitulos/04.tex", f"\\{macro}{{ph}} \\{macro}*[x]{{ph}} \\{macro}{{suelo}}\n", raiz)
    renombrar_todo("sigla", "ph", "pHs")
    assert leer(raiz, "capitulos/04.tex").decode() == f"\\{macro}{{pHs}} \\{macro}*[x]{{pHs}} \\{macro}{{suelo}}\n"


def test_usos_no_reconocidos_se_avisan_sin_tocarlos(raiz):
    esc("capitulos/04.tex", "\\figref{a} \\mias{x,a} \\ref{a} \\begin{a} % \\figref{a}\n\\foo[a]{b}\n", raiz)
    p = previa("etiqueta", "a", "z")
    assert [(x["fichero"], x["linea"]) for x in p["residuales"] if x["fichero"] == "capitulos/04.tex"] == [("capitulos/04.tex", 1)] * 3 \
        + [("capitulos/04.tex", 2)]
    assert all(x["texto"] for x in p["residuales"])
    assert not any(x["fichero"] == "capitulos/01_uno.tex" and x["linea"] in (1, 2) for x in p["residuales"])   # lo reconocido no
    antes = leer(raiz, "capitulos/04.tex")
    renombrar_todo("etiqueta", "a", "z")
    assert leer(raiz, "capitulos/04.tex").decode() == antes.decode().replace("\\ref{a}", "\\ref{z}")   # solo se avisa
    assert previa("etiqueta", "a")["residuales"]   # sin nombre nuevo también


def test_la_vista_previa_sin_nada_no_avisa_de_usos(raiz):
    assert previa("etiqueta", "ab", "z")["residuales"] == []


# ------------------------------------------------------------ siglas
def test_sigla_con_su_definicion_en_el_glosario(raiz):
    p = previa("sigla", "ph", "pHs")
    assert {x["fichero"] for x in p["apariciones"]} == {"glosario/siglas.tex", "capitulos/03_tres.tex"}
    assert [x["comentario"] for x in p["apariciones"] if x["fichero"] == "capitulos/03_tres.tex"].count(True) == 1
    r = renombrar_todo("sigla", "ph", "pHs")
    assert r["saltados"] == []
    assert leer(raiz, "glosario/siglas.tex").decode() == SIGLAS.replace("{ph}", "{pHs}", 1)
    assert leer(raiz, "capitulos/03_tres.tex").decode() == CAP3.replace("{ph}", "{pHs}")
    assert previa("sigla", "ph")["apariciones"] == []


def test_sigla_rechaza_una_que_ya_existe(raiz):
    assert "suelo" in previa("sigla", "ph", "suelo")["conflicto"]
    with pytest.raises(server.ApiError) as e:
        renombrar_todo("sigla", "ph", "suelo")
    assert e.value.code == 409
    assert leer(raiz, "glosario/siglas.tex").decode() == SIGLAS


# ------------------------------------------------------------ nombres no validos
@pytest.mark.parametrize("nuevo", ["a b", "a\tb", "a\u00a0b", "a,b", "a{b", "a}b", "a#b", "a%b", "a\\b", "a[b", "a]b", "a=b", "x ", " x", "a"])
def test_nombres_no_validos(raiz, nuevo):
    antes = leer(raiz, "capitulos/01_uno.tex")
    with pytest.raises(server.ApiError) as e:
        previa("etiqueta", "a", nuevo)
    assert e.value.code == 400
    with pytest.raises(server.ApiError) as e:
        server.api_renombrar_clave({"tipo": "etiqueta", "viejo": "a", "nuevo": nuevo,
                                    "esperado": [{"fichero": "capitulos/01_uno.tex", "linea": 1, "col": 21, "len": 1}]})
    assert e.value.code == 400
    assert leer(raiz, "capitulos/01_uno.tex") == antes


def test_nombre_vacio_en_la_aplicacion_y_tipo_malo(raiz):
    for b in ({"tipo": "etiqueta", "viejo": "a", "nuevo": "", "esperado": [{"fichero": "capitulos/01_uno.tex", "linea": 1, "col": 21, "len": 1}]},
              {"tipo": "etiqueta", "viejo": "a", "esperado": [{"fichero": "capitulos/01_uno.tex", "linea": 1, "col": 21, "len": 1}]},
              {"tipo": "otra", "viejo": "a", "nuevo": "z", "esperado": []},
              {"tipo": "etiqueta", "viejo": "", "nuevo": "z", "esperado": []}):
        with pytest.raises(server.ApiError) as e:
            server.api_renombrar_clave(b)
        assert e.value.code == 400
    assert previa("etiqueta", "a")["apariciones"]   # sin nombre nuevo solo lista


@pytest.mark.parametrize("malo", [{"linea": 0}, {"linea": "1"}, {"col": True}, {"len": 2}, {"fichero": "../fuera.tex"},
                                  {"fichero": "bib/tesis.bib"}, {"fichero": "build/x.tex"}])
def test_rechaza_apariciones_mal_formadas(raiz, malo):
    it = dict({"fichero": "capitulos/01_uno.tex", "linea": 1, "col": 21, "len": 1}, **malo)
    with pytest.raises(server.ApiError) as e:
        server.api_renombrar_clave({"tipo": "etiqueta", "viejo": "a", "nuevo": "z", "esperado": [it]})
    assert e.value.code == 400


# ------------------------------------------------------------ comprobaciones antes de escribir
def test_salta_lo_que_cambio_despues_de_la_vista_previa(raiz):
    p = previa("etiqueta", "a", "z")
    esperado = [{k: a[k] for k in ("fichero", "linea", "col", "len")} for a in p["apariciones"]]
    esc("capitulos/02_dos.tex", "Una linea nueva delante\n" + CAP2, raiz)   # todo se desplaza una linea
    esc("capitulos/01_uno.tex", CAP1 + "Otra \\ref{a} nueva.\n", raiz)       # y aparece una que no se vio
    r = server.api_renombrar_clave({"tipo": "etiqueta", "viejo": "a", "nuevo": "z", "esperado": esperado})
    motivos = {(s["fichero"], s["motivo"]) for s in r["saltados"]}
    assert ("capitulos/02_dos.tex", "cambió desde la vista previa") in motivos
    assert ("capitulos/01_uno.tex", "apareció después de la vista previa") in motivos
    assert leer(raiz, "capitulos/02_dos.tex").decode() == "Una linea nueva delante\n" + CAP2   # no se pisa
    assert [c["fichero"] for c in r["cambiados"]] == ["capitulos/01_uno.tex"]
    assert leer(raiz, "capitulos/01_uno.tex").decode().endswith("Otra \\ref{a} nueva.\n")
    assert leer(raiz, "capitulos/01_uno.tex").decode().startswith("\\chapter{Uno}\\label{z}\n")


def test_salta_lo_que_se_movio_entre_el_escaneo_y_la_escritura(raiz, monkeypatch):
    p = previa("etiqueta", "a", "z")
    esperado = [{k: a[k] for k in ("fichero", "linea", "col", "len")} for a in p["apariciones"]]
    original = server._escanear_clave

    def y_despues_del_escaneo(*a, **k):
        r = original(*a, **k)
        esc("capitulos/02_dos.tex", "Una linea nueva delante\n" + CAP2, raiz)   # el escaneo ya no vale para este fichero
        return r
    monkeypatch.setattr(server, "_escanear_clave", y_despues_del_escaneo)
    r = server.api_renombrar_clave({"tipo": "etiqueta", "viejo": "a", "nuevo": "z", "esperado": esperado})
    assert ("capitulos/02_dos.tex", "cambió desde la vista previa") in {(s["fichero"], s["motivo"]) for s in r["saltados"]}
    assert leer(raiz, "capitulos/02_dos.tex").decode() == "Una linea nueva delante\n" + CAP2   # nunca se cambia lo que no es la clave
    assert [c["fichero"] for c in r["cambiados"]] == ["capitulos/01_uno.tex"]


def test_una_aparicion_inventada_se_salta(raiz):
    r = server.api_renombrar_clave({"tipo": "etiqueta", "viejo": "a", "nuevo": "z",
                                    "esperado": [{"fichero": "capitulos/02_dos.tex", "linea": 1, "col": 1, "len": 1}]})
    assert r["cambiados"] == [] and r["deshacer_id"] is None
    assert {s["motivo"] for s in r["saltados"]} >= {"cambió desde la vista previa"}
    assert leer(raiz, "capitulos/02_dos.tex").decode() == CAP2


def test_no_pisa_un_fichero_que_cambio_mientras_se_calculaba(raiz, monkeypatch):
    escribir = server._escribir_ediciones

    def y_en_medio(leidos, *a, **k):
        esc("capitulos/02_dos.tex", CAP2 + "tocado\n", raiz)
        return escribir(leidos, *a, **k)
    monkeypatch.setattr(server, "_escribir_ediciones", y_en_medio)
    r = renombrar_todo("etiqueta", "a", "z")
    assert [c["fichero"] for c in r["cambiados"]] == ["capitulos/01_uno.tex"]
    assert leer(raiz, "capitulos/02_dos.tex").decode() == CAP2 + "tocado\n"
    assert r["saltados"]


def test_no_utf8_con_apariciones_no_deja_empezar(raiz):
    (raiz / "capitulos" / "04.tex").write_bytes("a\xf1o \\ref{a}\n".encode("cp1252"))
    p = previa("etiqueta", "a", "z")
    assert p["no_utf8"] == ["capitulos/04.tex"]
    antes = {r: leer(raiz, r) for r in ("capitulos/01_uno.tex", "capitulos/02_dos.tex", "capitulos/04.tex")}
    with pytest.raises(server.ApiError) as e:
        renombrar_todo("etiqueta", "a", "z")
    assert e.value.code == 409 and "UTF-8" in e.value.msg and "04.tex" in e.value.msg
    assert {r: leer(raiz, r) for r in antes} == antes   # ni siquiera los que sí se podían cambiar
    assert server.leer_deshacer() is None


def test_un_no_utf8_sin_la_clave_no_estorba(raiz):
    (raiz / "capitulos" / "04.tex").write_bytes("a\xf1o sin claves\n".encode("cp1252"))
    assert renombrar_todo("etiqueta", "a", "z")["ok"]


# ------------------------------------------------------------ bytes, historial y deshacer
def test_conserva_bom_y_crlf(raiz):
    bruto = "\ufeff\\chapter{Ñ}\\label{a}\r\nVer \\ref{a} y \\cite{k1}\r\n".encode("utf-8")
    (raiz / "capitulos" / "bom.tex").write_bytes(bruto)
    renombrar_todo("etiqueta", "a", "z")
    assert leer(raiz, "capitulos/bom.tex") == "\ufeff\\chapter{Ñ}\\label{z}\r\nVer \\ref{z} y \\cite{k1}\r\n".encode("utf-8")


def test_columnas_con_caracteres_fuera_del_plano_basico(raiz):
    esc("capitulos/04.tex", "\U0001F642\U0001F642 \\ref{a} \u00e1\u00e9 \\ref{a}\n", raiz)
    renombrar_todo("etiqueta", "a", "zeta")
    assert leer(raiz, "capitulos/04.tex").decode() == "\U0001F642\U0001F642 \\ref{zeta} \u00e1\u00e9 \\ref{zeta}\n"


def test_copia_en_el_historial_y_deshacer(raiz):
    antes = {r: leer(raiz, r) for r in ("capitulos/01_uno.tex", "capitulos/02_dos.tex")}
    r = renombrar_todo("etiqueta", "a", "z")
    for rel, raw in antes.items():
        assert any(c for c in historial.copias(server.copias_proyecto(), rel))
        assert leer(raiz, rel) != raw
    assert server.leer_deshacer()["tipo"] == "renombrar" and r["tipo"] == "renombrar"
    u = server.api_reemplazar_deshacer({"deshacer_id": r["deshacer_id"]})
    assert u["tipo"] == "renombrar" and u["pendientes"] == 0 and u["saltados"] == []
    assert {x["fichero"] for x in u["restaurados"]} == set(antes)
    assert {rel: leer(raiz, rel) for rel in antes} == antes
    assert server.leer_deshacer() is None


def test_deshacer_no_pisa_un_fichero_modificado_despues(raiz):
    r = renombrar_todo("etiqueta", "a", "z")
    esc("capitulos/02_dos.tex", "editado a mano\n", raiz)
    u = server.api_reemplazar_deshacer({"deshacer_id": r["deshacer_id"]})
    assert u["saltados"] == [{"fichero": "capitulos/02_dos.tex", "motivo": "modificado después del renombrado"}]
    assert leer(raiz, "capitulos/02_dos.tex") == b"editado a mano\n"
    assert leer(raiz, "capitulos/01_uno.tex").decode() == CAP1   # el otro sí vuelve


def test_renombrar_y_reemplazar_comparten_el_deshacer(raiz):
    r1 = renombrar_todo("etiqueta", "a", "z")
    q = {"q": "Uno", "re": True, "mayus": True, "por": "Primero",
         "items": [{"fichero": "capitulos/01_uno.tex", "linea": 1, "col": 10, "len": 3, "texto_coincidencia": "Uno"}]}
    r2 = server.api_reemplazar(q)
    assert r2["deshacer_id"] and server.leer_deshacer()["tipo"] == "reemplazo" and r2["tipo"] == "reemplazo"
    with pytest.raises(server.ApiError) as e:   # el del renombrado ya no vale
        server.api_reemplazar_deshacer({"deshacer_id": r1["deshacer_id"]})
    assert e.value.code == 404
    r3 = renombrar_todo("etiqueta", "z", "w")
    with pytest.raises(server.ApiError):
        server.api_reemplazar_deshacer({"deshacer_id": r2["deshacer_id"]})
    assert server.api_reemplazar_deshacer({"deshacer_id": r3["deshacer_id"]})["tipo"] == "renombrar"


def test_un_renombrado_sin_cambios_no_borra_el_deshacer_anterior(raiz):
    r1 = renombrar_todo("etiqueta", "a", "z")
    r2 = server.api_renombrar_clave({"tipo": "etiqueta", "viejo": "nada", "nuevo": "y",
                                     "esperado": [{"fichero": "capitulos/01_uno.tex", "linea": 1, "col": 1, "len": 4}]})
    assert r2["deshacer_id"] is None
    assert server.leer_deshacer()["id"] == r1["deshacer_id"]


def test_si_no_hay_copia_no_se_escribe(raiz, monkeypatch):
    monkeypatch.setattr(server.historial, "copiar", lambda *a, **k: (_ for _ in ()).throw(OSError("disco lleno")))
    r = renombrar_todo("etiqueta", "a", "z")
    assert r["cambiados"] == [] and r["saltados"]
    assert leer(raiz, "capitulos/01_uno.tex").decode() == CAP1


def test_demasiadas_apariciones(raiz, monkeypatch):
    monkeypatch.setattr(server, "MAX_RENOMBRAR", 3)
    with pytest.raises(server.ApiError) as e:
        previa("etiqueta", "a", "z")
    assert e.value.code == 400


# ------------------------------------------------------------ logica pura
def test_apariciones_en_lineas_partidas_y_comentarios():
    t = "\\cite{x,\n  y}\n% \\cite{p,\n% y}\ncodigo % \\ref{y}\n\\label{y} \\label{ y }\n"
    cita = renombrar.apariciones(t, "cita", "y")
    assert [(a["linea"], a["col"], a["comentario"]) for a in cita] == [(2, 3, False), (4, 3, True)]
    et = renombrar.apariciones(t, "etiqueta", "y")
    assert [(a["linea"], a["col"], a["comentario"]) for a in et] == [(5, 15, True), (6, 8, False), (6, 19, False)]
    assert all(a["len"] == 1 for a in et + cita)


def test_porcentaje_escapado_y_direcciones_no_son_comentarios():
    t = "50\\% \\ref{a} \\url{http://x/%20y} \\ref{a} % \\ref{a}\n"
    assert [a["comentario"] for a in renombrar.apariciones(t, "etiqueta", "a")] == [False, False, True]


# ------------------------------------------------------------ HTTP: token, host, origen y proyecto
@pytest.fixture
def web(tmp_path, monkeypatch):
    srv = server.Servidor(("127.0.0.1", 0), server.Handler)
    puerto = srv.server_address[1]
    proy = tmp_path / "proyecto"
    esc("capitulos/01.tex", "\\label{a} \\ref{a}\n", proy)
    for k, v in {"PORT": puerto, "ROOT": proy, "ABIERTO": True}.items():
        monkeypatch.setattr(server, k, v)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    buenas = {"X-Token": server.TOKEN, "X-Proyecto": server.ident(proy), "Content-Type": "application/json"}

    def pedir(ruta, cuerpo=None, **cab):
        c = http.client.HTTPConnection("127.0.0.1", puerto, timeout=30)
        cabs = {k: v for k, v in {**buenas, **cab}.items() if v is not None}
        c.request("POST", ruta, json.dumps(cuerpo) if cuerpo is not None else None, cabs)
        r = c.getresponse()
        return r.status, r.read().decode("utf-8")
    pedir.proy = proy
    yield pedir
    srv.shutdown()
    srv.server_close()


@pytest.mark.parametrize("cab,code", [
    ({"X-Token": None}, 403), ({"X-Token": "malo"}, 403), ({"Origin": "https://malo.example"}, 403),
    ({"Host": "malo.example"}, 403), ({"X-Proyecto": "otro"}, 412), ({"X-Proyecto": None}, 412)])
@pytest.mark.parametrize("ruta", ["/api/renombrar_clave_previa", "/api/renombrar_clave"])
def test_solo_la_propia_app_renombra(web, ruta, cab, code):
    # Sin cuerpo: el 403 se envía sin leerlo y, con él, Windows cortaría la conexión antes de ver el código
    assert web(ruta, **cab)[0] == code
    assert (web.proy / "capitulos" / "01.tex").read_bytes() == b"\\label{a} \\ref{a}\n"


def test_renombrar_por_http(web):
    code, cuerpo = web("/api/renombrar_clave_previa", {"tipo": "etiqueta", "viejo": "a", "nuevo": "z"})
    p = json.loads(cuerpo)
    assert code == 200 and len(p["apariciones"]) == 2
    esperado = [{k: a[k] for k in ("fichero", "linea", "col", "len")} for a in p["apariciones"]]
    code, cuerpo = web("/api/renombrar_clave", {"tipo": "etiqueta", "viejo": "a", "nuevo": "z", "esperado": esperado})
    r = json.loads(cuerpo)
    assert code == 200 and r["ok"] and r["saltados"] == []
    assert (web.proy / "capitulos" / "01.tex").read_bytes() == b"\\label{z} \\ref{z}\n"
    code, cuerpo = web("/api/reemplazar_deshacer", {"deshacer_id": r["deshacer_id"]})
    assert code == 200 and json.loads(cuerpo)["tipo"] == "renombrar"
    assert (web.proy / "capitulos" / "01.tex").read_bytes() == b"\\label{a} \\ref{a}\n"
    assert web("/api/renombrar_clave", {"tipo": "etiqueta", "viejo": "a", "nuevo": "a b", "esperado": esperado})[0] == 400
