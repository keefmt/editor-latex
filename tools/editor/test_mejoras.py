"""Pruebas de busqueda, TODOs y recuento de palabras del editor (pytest, solo stdlib)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import server  # noqa: E402


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    (tmp_path / "capitulos").mkdir()
    (tmp_path / "apendices").mkdir()
    (tmp_path / "frontmatter").mkdir()
    (tmp_path / "build").mkdir()
    (tmp_path / "tools").mkdir()
    (tmp_path / "capitulos" / "01_intro.tex").write_text(
        "Primera linea con Mareas.\nSegunda sin nada\nOtra marea aqui, marea alta\n",
        encoding="utf-8")
    (tmp_path / "apendices" / "A.tex").write_text(
        "Texto del apendice con marea.\n", encoding="utf-8")
    (tmp_path / "build" / "x.tex").write_text("marea en build\n", encoding="utf-8")
    (tmp_path / "tools" / "y.tex").write_text("marea en tools\n", encoding="utf-8")
    monkeypatch.setattr(server, "ROOT", tmp_path)
    return tmp_path


def q(texto, re_="0", mayus="0"):
    return {"q": [texto], "re": [re_], "mayus": [mayus]}


def test_busqueda_literal_ignora_mayusculas_y_excluidos(raiz):
    r = server.api_search(q("marea"))
    assert {x["fichero"] for x in r} == {"capitulos/01_intro.tex", "apendices/A.tex"}
    cap = [x for x in r if x["fichero"] == "capitulos/01_intro.tex"]
    assert [(x["linea"], x["col"]) for x in cap] == [(1, 19), (3, 6), (3, 18)]
    assert all(x["len"] == 5 for x in r)


def test_busqueda_literal_distingue_mayusculas(raiz):
    r = server.api_search(q("Mareas", mayus="1"))
    assert len(r) == 1 and r[0]["linea"] == 1
    assert server.api_search(q("MAREAS", mayus="1")) == []


def test_busqueda_literal_escapa_regex(raiz):
    (raiz / "capitulos" / "02.tex").write_text("a.b y a+b\n", encoding="utf-8")
    assert len(server.api_search(q("a.b"))) == 1


def test_busqueda_regex(raiz):
    r = server.api_search(q(r"mar\w+ (alta|aqui)", re_="1"))
    assert [x["linea"] for x in r] == [3, 3]


def test_busqueda_regex_invalida_da_400(raiz):
    with pytest.raises(server.ApiError) as e:
        server.api_search(q("(sin cerrar", re_="1"))
    assert e.value.code == 400 and "no valida" in e.value.msg


def test_busqueda_vacia_da_400(raiz):
    with pytest.raises(server.ApiError) as e:
        server.api_search(q(""))
    assert e.value.code == 400


def test_busqueda_limite_y_recorte(raiz):
    (raiz / "capitulos" / "03.tex").write_text(("x" * 300 + "\n") * 600, encoding="utf-8")
    r = server.api_search(q("x"))
    assert len(r) == 500
    assert all(len(x["texto"]) <= 200 for x in r)


def test_todos_con_opciones_y_llaves_anidadas():
    t = (r"Texto \todo{simple}" "\n"
         r"\todo[inline]{con {llaves \textbf{anidadas}} dentro}" "\n"
         r"\todo[color=red, caption={a]b}]{opciones raras}" "\n"
         r"\TODO{en mayusculas}" "\n"
         "\\todo{varias\nlineas}\n")
    r = server.extraer_todos(t, "c.tex")
    assert [x["linea"] for x in r] == [1, 2, 3, 4, 5]
    assert r[0]["texto"] == "simple" and r[0]["inline"] is False
    assert r[1]["inline"] is True and "{llaves \\textbf{anidadas}}" in r[1]["texto"]
    assert r[2]["texto"] == "opciones raras"
    assert r[4]["texto"] == "varias lineas"
    assert all(x["fichero"] == "c.tex" for x in r)


def test_todos_comentarios_y_comentado():
    t = ("% TODO revisar esto\n"
         "texto % FIXME: arreglar\n"
         "% \\todo{comentado, no cuenta}\n"
         "% TODOS no es marca\n"
         "100\\% TODO no es comentario\n"
         r"\newcommand{\TODO}[1]{\todo[inline]{#1}}" "\n")
    r = server.extraer_todos(t, "c.tex")
    assert [(x["linea"], x["texto"], x["inline"]) for x in r] == [
        (1, "revisar esto", False), (2, "FIXME: arreglar", False)]


def test_api_todos_recorre_y_excluye(raiz):
    (raiz / "capitulos" / "01_intro.tex").write_text("\\todo{x}\n% TODO y\n", encoding="utf-8")
    (raiz / "build" / "z.tex").write_text("\\todo{no}\n", encoding="utf-8")
    r = server.api_todos()
    assert [(x["fichero"], x["linea"], x["texto"]) for x in r] == [
        ("capitulos/01_intro.tex", 1, "x"), ("capitulos/01_intro.tex", 2, "y")]


def test_wordcount_solo_capitulos_apendices_frontmatter(raiz):
    (raiz / "frontmatter" / "f.tex").write_text("uno dos \\todo{no cuenta}\n", encoding="utf-8")
    (raiz / "capitulos" / "01_intro.tex").write_text(
        "\\section{Hola} tres cuatro % comentario ignorado\n", encoding="utf-8")
    (raiz / "apendices" / "A.tex").write_text("cinco\n", encoding="utf-8")
    (raiz / "otro.tex").write_text("no cuenta mas palabras\n", encoding="utf-8")
    r = server.api_wordcount()
    assert r == {"palabras": 6, "ficheros": 3}


def test_buscar_envia_el_trozo_donde_esta_la_palabra():
    import re
    res = []
    larga = "a" * 600 + "PALABRA" + "b" * 300
    server.buscar_en_texto(larga + "\n" + "x PALABRA\n" + "c" * 10 + "PALABRA" + "d" * 200, re.compile("PALABRA"), "a.tex", res)
    for r, linea in zip(res, (larga, "x PALABRA", "c" * 10 + "PALABRA" + "d" * 200)):
        i = r["col"] - 1 - r["desde"]
        assert r["texto"][i:i + r["len"]] == "PALABRA" and len(r["texto"]) <= 120
        assert linea[r["desde"]:].startswith(r["texto"]) and r["recortado"] == (r["desde"] + len(r["texto"]) < len(linea))
    assert [r["desde"] for r in res] == [560, 0, 0]


def test_los_pendientes_siguen_llegando_a_200_caracteres(raiz):
    (raiz / "capitulos" / "01_intro.tex").write_text("\\todo{" + "a" * 300 + "}\n", encoding="utf-8")
    assert "a" * 190 in str(server.api_todos())


def ir(tipo, clave):
    r = server.api_definicion({"tipo": [tipo], "clave": [clave]})
    return r["fichero"], r["linea"], r["col"]


def test_definicion_de_etiqueta_cita_y_fichero(raiz):
    (raiz / "tablas" / "cap01").mkdir(parents=True)
    (raiz / "tablas" / "cap01" / "y.tex").write_text("% \\label{tab:y}\n\n  \\label{tab:y}\n", encoding="utf-8")
    (raiz / "bib").mkdir()
    (raiz / "bib" / "a.bib").write_text("@book{uno,}\n", encoding="utf-8")
    (raiz / "bib" / "tesis.bib").write_text("@comment{x}\n@book{otro,\n}\n\n@article{uno,\n}\n", encoding="utf-8")
    assert ir("etiqueta", "tab:y") == ("tablas/cap01/y.tex", 3, 3)      # la del comentario no cuenta
    assert ir("cita", "uno") == ("bib/tesis.bib", 5, 1)                 # la bibliografia de la tesis va primero
    assert ir("fichero", "tablas/cap01/y") == ("tablas/cap01/y.tex", 0, 0)
    assert ir("fichero", "./tablas/cap01/y.tex") == ("tablas/cap01/y.tex", 0, 0)


@pytest.mark.parametrize("tipo,clave,codigo", [
    ("etiqueta", "fig:nada", 404), ("cita", "nadie", 404), ("fichero", "tablas/nada", 404), ("fichero", "../fuera", 400),
    ("fichero", "dibujo.pgf", 400), ("otra", "x", 400), ("etiqueta", "", 400)])
def test_definicion_que_no_existe(raiz, tipo, clave, codigo):
    (raiz / "dibujo.pgf").write_text("x", encoding="utf-8")
    with pytest.raises(server.ApiError) as e:
        ir(tipo, clave)
    assert e.value.code == codigo


def test_arbol_muestra_main_y_preambulo_en_estructura_sin_contar_palabras(raiz):
    (raiz / "config").mkdir()
    (raiz / "main.tex").write_text("\\documentclass{book}\n\\usepackage{graphicx}\n", encoding="utf-8")
    (raiz / "config" / "preambulo.tex").write_text("\\usepackage{booktabs} \\todo{x}\n", encoding="utf-8")
    (raiz / "config" / "macros.tex").write_text("\\newcommand{\\a}{b}\n", encoding="utf-8")
    (raiz / "config" / "metadata.tex").write_text("\\title{T}\n", encoding="utf-8")
    por = {f["path"]: f for f in server.api_tree()["files"]}
    est = ["main.tex", "config/preambulo.tex", "config/macros.tex"]
    assert [p for p, f in por.items() if f["grupo"] == "estructura"] == est
    assert all(por[p]["words"] is None and por[p]["todos"] is None and not por[p]["renombrable"] for p in est)
    assert por["config/metadata.tex"]["grupo"] == "config" and por["capitulos/01_intro.tex"]["words"] > 0
    assert len(por) == len(server.api_tree()["files"])   # ninguno repetido
    assert server.api_wordcount()["ficheros"] == 2   # main, preambulo y macros no suman palabras


def test_se_puede_guardar_el_preambulo_desde_el_arbol(raiz):
    (raiz / "config").mkdir()
    f = raiz / "config" / "preambulo.tex"
    f.write_text("\\usepackage{a}\n", encoding="utf-8")
    h = server.api_file_get({"path": ["config/preambulo.tex"]})["hash"]
    server.api_file_post({"path": "config/preambulo.tex", "text": "\\usepackage{a}\n\\usepackage{b}\n", "base_hash": h})
    assert "usepackage{b}" in f.read_text(encoding="utf-8")
