"""Autor de los pendientes: % TODO(Ana), % FIXME(Ana) y \\todo[author=Ana]."""
import server


def autores(t):
    return [(x["linea"], x["autor"], x["texto"]) for x in server.extraer_todos(t, "c.tex")]


def test_cuatro_formatos():
    t = ("% TODO(Ana): revisar\n"
         "% FIXME(Luis) arreglar\n"
         r"\todo[author=Marta]{uno}" "\n"
         r"\todo[inline, author={Ana López}]{dos}" "\n")
    assert autores(t) == [
        (1, "Ana", "revisar"),
        (2, "Luis", "FIXME: arreglar"),
        (3, "Marta", "uno"),
        (4, "Ana López", "dos"),
    ]


def test_sin_autor_y_parentesis_vacio():
    t = ("% TODO sin autor\n"
         "% TODO(): vacio\n"
         r"\todo{plano}" "\n"
         r"\todo[inline]{otro}" "\n")
    assert [x[1] for x in autores(t)] == ["", "", "", ""]
    assert autores(t)[1][2] == "vacio"


def test_autor_con_acentos_y_otras_opciones():
    t = (r"\todo[color=red, author=José Ángel, inline]{x}" "\n"
         r"\todo[author={Mª  del Mar}, color=blue]{y}" "\n"
         "% TODO(Íñigo Peña): z\n")
    assert [x[1] for x in autores(t)] == ["José Ángel", "Mª del Mar", "Íñigo Peña"]


def test_todo_en_comentario_no_cuenta():
    t = r"% \todo[author=Ana]{comentado}" "\n" r"texto \todo[author=Eva]{real}" "\n"
    assert autores(t) == [(2, "Eva", "real")]


def test_otros_campos_intactos():
    r = server.extraer_todos(r"\todo[inline, author=Ana]{x}" "\n", "c.tex")[0]
    assert r == {"fichero": "c.tex", "linea": 1, "texto": "x", "inline": True, "tipo": "todo", "autor": "Ana"}
