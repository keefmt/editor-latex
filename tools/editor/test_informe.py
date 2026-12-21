"""Informe de compilacion para Claude: localizacion de avisos por la pila de ficheros del log, agrupacion, limites y API."""
import json

import pytest

import arreglos
import informe
import server

AVISO_H = "LaTeX Warning: `!h' float specifier changed to `!ht'."


def escribir(raiz, rel, datos):
    p = raiz / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(datos if isinstance(datos, bytes) else datos.encode("utf-8"))
    return p


def fuente(n, flotantes):
    """Fichero de n lineas; flotantes = [(linea_fin, especificador)]: figura de 5 lineas que termina en linea_fin."""
    ls = [f"% línea {i}" for i in range(1, n + 1)]
    for fin, esp in flotantes:
        ls[fin - 5] = f"\\begin{{figure}}[{esp}]"
        ls[fin - 4] = "\\includegraphics[width=\\linewidth]{imagen}"
        ls[fin - 3] = "\\caption{Pie}"
        ls[fin - 2] = f"\\label{{fig:{fin}}}"
        ls[fin - 1] = "\\end{figure}"
    return "\n".join(ls) + "\n"


def envolver(log):
    """Parte las lineas a 79 caracteres, como hace TeX."""
    r = []
    for ln in log.split("\n"):
        r += [ln[i:i + 79] for i in range(0, len(ln), 79)] or [""]
    return "\n".join(r)


C2_FLOT = [(1151, "!h"), (1190, "!h"), (1230, "!h"), (100, "h"), (200, "h"), (300, "!h"), (400, "!h")]
MAIN_FLOT = [(484, "!h"), (555, "!h"), (625, "!h")]


@pytest.fixture
def proy(tmp_path):
    escribir(tmp_path, "main.tex", fuente(700, MAIN_FLOT).replace("% línea 1\n", "\\input{capitulos/c2}\n", 1))
    escribir(tmp_path, "capitulos/c2.tex", fuente(1300, C2_FLOT))
    return tmp_path


def log_usuario():
    ls = ["This is LuaTeX, Version 1.16.0", "(./main.tex", "LaTeX2e <2023-11-01> patch level 1",
          "(C:/Users/alguien/AppData/Local/Programs/MiKTeX/tex/latex/base/article.cls (C:/Users/alguien/x.clo))",
          "(./capitulos/c2.tex"]
    for n in (1151, 1190, 1230):
        ls += [AVISO_H, ""]
        ls += [f"LaTeX Warning: Float too large for page by {({1151: 14.75359, 1190: 8.2, 1230: 21.0})[n]}pt on input line {n}.", ""]
    ls += [AVISO_H] * 4          # los cuatro [h] / [!h] restantes de c2
    ls += ["Overfull \\hbox (12.5pt too wide) in paragraph at lines 640--641",
           "[]\\T1/cmr/m/n/10 Texto (con un parentesis sin cerrar y otro ) ) ) suelto", "",
           ")"]                  # cierra c2
    ls += [AVISO_H] * 3
    ls += ["LaTeX Warning: Float too large for page by 2.1pt on input line 484.", "",
           "LaTeX Warning: Float too large for page by 5.5pt on input line 555.", "",
           "LaTeX Warning: Text page 4 contains only floats.", "", ")"]
    return envolver("\n".join(ls))


def status_base(**kw):
    s = {"ok": True, "errores": [], "avisos": [], "citas_indefinidas": [], "refs_indefinidas": [], "overfull": 1, "paginas": 120}
    s.update(kw)
    return s


# ------------------------------------------------------------ analisis del log
def test_pila_atribuye_fichero_y_linea(proy):
    inst = informe.analizar_log(proy, log_usuario())
    grandes = [x for x in inst if x["clave"] == "float_grande"]
    assert len(grandes) == 5
    c2 = [x for x in grandes if x["fichero"] == "capitulos/c2.tex"]
    main = [x for x in grandes if x["fichero"] == "main.tex"]
    assert sorted(x["linea"] for x in c2) == [1151, 1190, 1230] and len(main) == 2
    assert all(x["seguro"] for x in grandes)
    assert abs(next(x for x in c2 if x["linea"] == 1151)["extra"] - 14.75359) < 1e-6
    # el volcado de la caja Overfull, con parentesis sueltos, no descuadra la pila
    assert {x["fichero"] for x in inst if x["clave"] == "especificador"} == {"capitulos/c2.tex", "main.tex"}
    assert sum(1 for x in inst if x["clave"] == "especificador") == 10


def test_informe_completo(proy):
    props = [{"descripcion": "Cambiar [!h] por [!htbp] en 10 figuras y tablas (main.tex).", "id": "a" * 12}]
    md = informe.generar(proy, "main.tex", status_base(citas_indefinidas=["perez2020"], refs_indefinidas=["fig:x"]),
                         log_usuario(), props)
    assert md.startswith("# Informe de compilación para Claude")
    assert "## Reglas para Claude" in md and "texto científico" in md and "`fichero:línea`" in md
    assert "5 × Flotante demasiado grande para la página" in md
    assert "10 × Especificador de flotante cambiado" in md
    assert "1 × Página de texto con solo flotantes" in md
    assert "- capitulos/c2.tex: 1151 (14.8 pt), 1190 (8.2 pt), 1230 (21.0 pt)" in md
    assert "- main.tex: 484 (2.1 pt), 555 (5.5 pt)" in md
    assert "excesos entre 2.1 pt y 21.0 pt" in md
    # orden por numero de avisos: 10 antes que 5
    assert md.index("10 × Especificador") < md.index("5 × Flotante")
    # ejemplos del fuente: el entorno figure entero
    assert "`capitulos/c2.tex:1151`" in md and "```latex\n\\begin{figure}[!h]" in md and "\\end{figure}\n```" in md
    assert "Pista: " in md and "\\resizebox" in md
    # flotantes con [h]/[!h] como posibles origenes del aviso sin linea
    assert "Posibles orígenes" in md and "main.tex:480" in md
    assert "## Ya tienen botón «Arreglar» en el editor" in md and "- Cambiar [!h] por [!htbp] en 10" in md
    assert "`perez2020`" in md and "`fig:x`" in md and "Líneas desbordadas (overfull): 1" in md
    assert "Proyecto:" in md and "Motor: lualatex" in md and "120 páginas" in md


def test_errores_con_contexto(proy):
    st = status_base(ok=False, errores=[{"fichero": "./capitulos/c2.tex", "linea": 1151, "mensaje": "Undefined control sequence."}], paginas=None)
    md = informe.generar(proy, "main.tex", st, "")
    assert "## Errores" in md and "`./capitulos/c2.tex:1151`: Undefined control sequence." in md
    assert "con errores" in md and "\\end{figure}" in md


def test_fichero_no_seguro(proy):
    # la cima de la pila es un paquete: la linea no es del proyecto
    log = "(./main.tex\n(C:/texlive/tex/latex/foo/foo.sty\nLaTeX Warning: Float too large for page by 3pt on input line 9.\n)\n)\n"
    [x] = informe.analizar_log(proy, log)
    assert not x["seguro"] and x["linea"] == 9
    assert "fichero no identificado: 9 (3.0 pt)" in informe.generar(proy, "main.tex", status_base(), log)
    # ningun fichero abierto
    [y] = informe.analizar_log(proy, "LaTeX Warning: Float too large for page by 3pt on input line 9.\n")
    assert not y["seguro"] and y["fichero"] is None
    # la linea no existe en ese fichero: la pila esta desajustada
    [z] = informe.analizar_log(proy, "(./main.tex\nLaTeX Warning: Float too large for page by 3pt on input line 99999.\n)")
    assert not z["seguro"]
    # cierre de mas: la pila ya no es fiable
    [w] = informe.analizar_log(proy, "(./main.tex)\n)\n(./main.tex\nLaTeX Warning: Float too large for page by 3pt on input line 9.\n")
    assert not w["seguro"]


def test_aviso_en_varias_lineas_de_continuacion(proy):
    log = ("(./main.tex\nPackage hyperref Warning: Token not allowed in a PDF string (Unicode):\n"
           "(hyperref)                removing `math shift' on input line 25.\n)\n")
    [x] = informe.analizar_log(proy, log)
    assert x["clave"] == "token_pdf" and x["linea"] == 25 and x["fichero"] == "main.tex" and x["seguro"]


def test_aviso_envuelto_a_79_caracteres(proy):
    clave = "fig:" + "x" * 90
    log = envolver(f"(./main.tex\nLaTeX Warning: Reference `{clave}' on page 3 undefined on input line 12.\n)")
    [x] = informe.analizar_log(proy, log)
    assert x["clave"] == "ref" and x["extra"] == clave and x["linea"] == 12 and x["seguro"]


def test_aviso_sin_linea_usa_el_fichero_del_log(proy):
    [x] = informe.analizar_log(proy, "(./main.tex\n(./capitulos/c2.tex\n" + AVISO_H + "\n)\n)")
    assert x["fichero"] == "capitulos/c2.tex" and x["linea"] is None and x["seguro"]


# ------------------------------------------------------------ limites y robustez
def test_tope_de_tamano(proy):
    def nombre(i):
        s = ""
        while True:
            s = chr(97 + i % 26) + s
            i //= 26
            if not i:
                return s
    log = "(./main.tex\n" + "\n".join(f"LaTeX Warning: aviso {nombre(i)}{nombre(i * 7)} cosa rara on input line {i % 600 + 1}." for i in range(2500)) + "\n)"
    md = informe.generar(proy, "main.tex", status_base(), log)
    assert len(md) <= informe.MAX_TOTAL
    assert md.startswith("# Informe de compilación para Claude") and "## Reglas para Claude" in md


@pytest.mark.parametrize("log", ["", None, 5, "))))((((\n(\n)", "\x00\x01 (\\x.tex\n" * 50, "LaTeX Warning: on input line abc\n" * 20,
                                 "(./main.tex" * 500, "Overfull \\hbox (", "ñ" * 1000],
                         ids=["vacio", "none", "entero", "parentesis", "control", "sin_numero", "aperturas", "overfull_cortado", "enes"])
def test_log_raro_no_rompe(proy, log):
    md = informe.generar(proy, "main.tex", status_base(), log)
    assert isinstance(md, str) and md.startswith("# Informe de compilación para Claude")


def test_status_raro_no_rompe(tmp_path):
    for st in (None, {}, {"avisos": "x", "errores": 3, "paginas": "?"}, {"avisos": [None, 4, {"mensaje": 1}], "errores": [None, "texto"]}):
        md = informe.generar(tmp_path / "no_existe", "main.tex", st, "")
        assert md.startswith("# Informe de compilación para Claude")


def test_avisos_de_status_sin_log(proy):
    md = informe.generar(proy, "main.tex", status_base(avisos=[AVISO_H, AVISO_H, "bibtex: Warning--empty journal in x"]), "")
    assert "2 × Especificador de flotante cambiado" in md and "bibtex: Warning--empty journal in x" in md


def test_motor_se_lee_del_fuente(proy):
    escribir(proy, "main.tex", "% !TEX program = pdflatex\n\\documentclass{book}\n")
    assert "Motor: pdflatex" in informe.generar(proy, "main.tex", status_base(), "")


# ------------------------------------------------------------ API del servidor
@pytest.fixture
def api(proy, monkeypatch):
    monkeypatch.setattr(server, "ROOT", proy.resolve())
    monkeypatch.setattr(server, "PRINCIPAL", "main.tex")
    monkeypatch.setattr(server, "ARREGLOS", {})
    return proy


def compilacion(raiz, avisos):
    escribir(raiz, "build/status.json", json.dumps(status_base(avisos=avisos)))
    escribir(raiz, "build/main.log", log_usuario())


def test_api_informe_sin_compilacion_es_404(api):
    with pytest.raises(server.ApiError) as e:
        server.api_informe({})
    assert e.value.code == 404 and "compila" in e.value.msg


def test_api_informe_con_compilando_es_409(api):
    compilacion(api, [AVISO_H])
    assert server.BUILD_LOCK.acquire(blocking=False)
    try:
        with pytest.raises(server.ApiError) as e:
            server.api_informe({})
        assert e.value.code == 409
    finally:
        server.BUILD_LOCK.release()


def test_api_informe_parametro_invalido(api):
    compilacion(api, [AVISO_H])
    with pytest.raises(server.ApiError) as e:
        server.api_informe({"guardar": "si"})
    assert e.value.code == 400


def test_api_informe_markdown_y_arreglos(api):
    compilacion(api, [AVISO_H] * 3)
    r = server.api_informe({})
    assert "ruta" not in r and "10 × Especificador" in r["markdown"]
    assert "[!h] y [h] por [!htbp] en 10 figuras y tablas (capitulos/c2.tex, main.tex)" in r["markdown"].split("## Ya tienen botón")[1]
    assert not (api / "build" / "informe_avisos.md").exists()


def test_api_informe_guarda_atomico_utf8_lf(api):
    compilacion(api, [AVISO_H])
    r = server.api_informe({"guardar": True})
    assert r["ruta"] == "build/informe_avisos.md"
    datos = (api / "build" / "informe_avisos.md").read_bytes()
    assert b"\r" not in datos and datos.decode("utf-8") == r["markdown"].replace("\r\n", "\n")
    assert "Informe de compilación" in datos.decode("utf-8")
    assert not list((api / "build").glob(".tmp_inf_*"))
    # y no toca los fuentes
    assert arreglos.proponer(api, "main.tex", json.loads((api / "build" / "status.json").read_text()))
