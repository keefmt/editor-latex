"""Pruebas de las rutas SyncTeX sin ejecutar synctex, y del tipo con que se sirve el visor."""
import gzip
import mimetypes
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import server  # noqa: E402
import synctex as lector  # noqa: E402


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    (tmp_path / "build").mkdir()
    (tmp_path / "capitulos").mkdir()
    (tmp_path / "build" / "main.pdf").write_bytes(b"%PDF-1.5\n%%EOF\n")
    (tmp_path / "build" / "main.bbl").write_text("x")
    (tmp_path / "capitulos" / "01.tex").write_text("uno\n")
    monkeypatch.setattr(server, "ROOT", tmp_path.resolve())
    return tmp_path.resolve()


def synctex(monkeypatch, salida, rc=0):
    visto = []

    def falso(cmd, timeout, **_):
        visto.append(cmd)
        return rc, salida, ""
    monkeypatch.setattr(server, "run_proc", falso)
    return visto


def test_del_codigo_al_pdf(raiz, monkeypatch):
    visto = synctex(monkeypatch, "SyncTeX result begin\nOutput:C:\\x.pdf\nPage:19\nx:1\ny:2\nh:88.5\nv:344.9\nW:431.2\nH:9.8\n"
                                 "Output:C:\\x.pdf\nPage:20\nh:1\nv:1\nW:1\nH:1\nSyncTeX result end\n")
    q = {"path": ["capitulos/01.tex"], "linea": ["7"], "col": ["3"]}
    assert server.api_synctex_ver(q) == {"pagina": 19, "h": 88.5, "v": 344.9, "W": 431.2, "H": 9.8}
    assert visto[0][3] == f"7:3:{(raiz / 'capitulos/01.tex').as_posix()}"


def test_linea_que_no_esta_en_el_pdf(raiz, monkeypatch):
    synctex(monkeypatch, "SyncTeX result begin\nSyncTeX result end\n")
    with pytest.raises(server.ApiError) as e:
        server.api_synctex_ver({"path": ["capitulos/01.tex"], "linea": ["7"], "col": ["0"]})
    assert e.value.code == 404


def test_del_pdf_al_codigo(raiz, monkeypatch):
    synctex(monkeypatch, f"Output:x\nInput:{raiz}\\./capitulos/01.tex\nLine:1\nColumn:-1\n")
    assert server.api_synctex_editar({"pagina": ["2"], "x": ["10.5"], "y": ["20"]}) == {"fichero": "capitulos/01.tex", "linea": 1}


@pytest.mark.parametrize("entrada,texto", [("{}/build/main.bbl", "genera LaTeX"), ("C:/miktex/tex/x.sty", "No se encuentra")])
def test_zonas_sin_codigo_propio(raiz, monkeypatch, entrada, texto):
    synctex(monkeypatch, f"Output:x\nInput:{entrada.format(raiz)}\nLine:1\n")
    with pytest.raises(server.ApiError) as e:
        server.api_synctex_editar({"pagina": ["2"], "x": ["1"], "y": ["2"]})
    assert e.value.code == 404 and texto in e.value.msg


@pytest.mark.parametrize("malo", ["", "nan", "inf", "-1", "1;2", "--help"])
def test_parametros_no_validos(raiz, monkeypatch, malo):
    visto = synctex(monkeypatch, "")
    with pytest.raises(server.ApiError) as e:
        server.api_synctex_editar({"pagina": ["1"], "x": [malo], "y": ["2"]})
    assert e.value.code == 400 and not visto


def test_los_modulos_se_sirven_como_javascript():
    assert mimetypes.guess_type("visor.mjs")[0] == mimetypes.guess_type("app.js")[0] == "text/javascript"


# ------------------------------------------------------------ lectura directa
PT = 65536 * 72.27 / 72


def fichero(raiz):
    """Página 2: dos renglones de la línea 5 y uno de la 7, dentro de una página con línea 9.
    Los ajustes entre letras (k y la x siguiente) llevan también la 9, como hace LuaLaTeX.
    En la página 1, el resto que deja un salto de página: la línea 5 en y = 0."""
    s = lambda *v: ",".join(str(round(x * PT)) for x in v)
    cuerpo = [f"[1,9:{s(70, 800)}:{s(400, 800, 0)}", f"g1,9:{s(70, 108)}"]
    for y, n in ((100, 5), (115, 5), (130, 7)):
        cuerpo += [f"(1,{n}:{s(70, y)}:{s(400, 8, 2)}", f"g1,{n}:{s(100, y)}", f"k1,9:{s(118)},=:5", f"x1,9:{s(120)},=", f"g1,{n}:{s(200)},=", ")"]
    return (f"SyncTeX Version:1\nInput:1:{raiz}\\./capitulos/01.tex\nInput:2:C:/otra/01.tex\nOutput:pdf\n"
            "Magnification:1000\nUnit:1\nX Offset:0\nY Offset:0\nContent:\n"
            "!10\n{1\n[1,9:0,0:0,0,0\n(1,5:0,0:" + s(400, 8, 2) + "\ng1,5:0,0\n)\n]\n!9\n}1\n!10\n{2\n" + "\n".join(cuerpo) + "\n]\n!9\n}2\n")


def test_entre_renglones_gana_el_parrafo_y_no_la_pagina(raiz):
    d = lector.Synctex(fichero(raiz))
    for y in (93, 97, 104, 112, 118):
        assert d.editar(2, 120, y)[1] == 5
    assert d.editar(2, 190, 127)[1] == 7
    assert d.editar(2, 120, 400) is None and d.editar(1, 1, 300) is None and d.editar(99, 1, 1) is None


def test_posicion_dentro_de_una_linea_larga(raiz):
    d, f = lector.Synctex(fichero(raiz)), raiz / "capitulos" / "01.tex"
    assert (d.ver(f, 5, 0)["pagina"], round(d.ver(f, 5, 0)["v"])) == (2, 100)
    assert round(d.ver(f, 5, 1)["v"]) == 115
    assert round(d.ver(f, 7)["H"]) == 10 and d.ver(f, 6) is None


def test_rutas_con_lectura_directa(raiz, monkeypatch):
    visto = synctex(monkeypatch, "")
    (raiz / "capitulos" / "01.tex").write_text("\n" * 4 + "x" * 100 + "\n\nfin\n")
    with gzip.open(raiz / "build" / "main.synctex.gz", "wt", encoding="utf-8") as g:
        g.write(fichero(raiz))
    assert server.api_synctex_editar({"pagina": ["2"], "x": ["110"], "y": ["110"]}) == {"fichero": "capitulos/01.tex", "linea": 5}
    r = server.api_synctex_ver({"path": ["capitulos/01.tex"], "linea": ["5"], "col": ["90"]})
    assert r["pagina"] == 2 and round(r["v"]) == 115 and not visto


def test_synctex_ilegible_no_rompe(raiz):
    (raiz / "build" / "main.synctex.gz").write_bytes(b"no es gzip")
    assert lector.abrir(raiz / "build" / "main.pdf") is None
