"""«Antes de entregar»: labels sin usar, caracteres invisibles, la opción --entregar y el informe del servidor."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build  # noqa: E402
import check_refs  # noqa: E402
import server  # noqa: E402

TOOLS = Path(__file__).resolve().parents[1]
MAIN = ("\\documentclass{book}\n\\addbibresource{refs.bib}\n\\begin{document}\n"
        "\\include{cap1}\n\\end{document}\n")


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    d = tmp_path.resolve() / "proyecto"
    (d / "build").mkdir(parents=True)
    for m in (build, check_refs, server):
        monkeypatch.setattr(m, "ROOT", d)
    monkeypatch.setattr(build, "BUILD", d / "build")
    monkeypatch.setattr(server, "PRINCIPAL", "main.tex")
    return d


def poner(d, nombre, texto):
    f = d / nombre
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(texto if isinstance(texto, bytes) else texto.encode("utf-8"))
    return f


def proyecto(d, cap="Texto \\ref{sec:uno} y \\cite{a}.\n\\section{Uno}\\label{sec:uno}\n"):
    poner(d, "main.tex", MAIN)
    poner(d, "refs.bib", "@book{a,\n title={T}}\n")
    poner(d, "cap1.tex", cap)


# ------------------------------------------------------------ labels sin usar
def test_label_sin_usar_se_detecta_y_el_usado_no(raiz):
    proyecto(raiz, "\\label{fig:a}\\label{fig:b}\n\\ref{fig:b}\n")
    r = check_refs.labels_sin_usar(raiz / "main.tex")
    assert [(p["fichero"], p["linea"], p["tipo"]) for p in r] == [("cap1.tex", 1, "label_sin_usar")]
    assert "fig:a" in r[0]["mensaje"]


def test_cualquier_familia_de_referencia_usa_el_label(raiz):
    proyecto(raiz, "\\label{a}\\label{b}\\label{c}\\label{d}\\label{e}\\label{f}\\label{g}\n"
                   "\\ref{a}\\eqref{b}\\cref{c,d}\\autoref{e}\\crefrange{f}{g}\n")
    assert check_refs.labels_sin_usar(raiz / "main.tex") == []
    proyecto(raiz, "\\label{h}\\hyperref[h]{ver}\n")
    assert check_refs.labels_sin_usar(raiz / "main.tex") == []


def test_labels_de_macros_comentarios_y_duplicados(raiz):
    proyecto(raiz, "\\newcommand{\\x}[1]{\\label{fig:#1}}\n% \\label{comentado}\n\\label{dup}\n\\label{dup}\n")
    r = check_refs.labels_sin_usar(raiz / "main.tex")
    assert [p["mensaje"] for p in r] == ["label 'dup' definido pero nunca referenciado"]   # una sola vez


def test_labels_sin_usar_sin_documento_principal(raiz):
    assert check_refs.labels_sin_usar(raiz / "main.tex") == []
    assert check_refs.caracteres_invisibles(raiz / "main.tex") == []


# ------------------------------------------------------------ caracteres invisibles
@pytest.mark.parametrize("c,nombre", [
    ("\u200b", "espacio de ancho cero (U+200B)"),
    ("\u200c", "separador de ancho cero (U+200C)"),
    ("\u200d", "unidor de ancho cero (U+200D)"),
    ("\u2060", "unidor de palabras (U+2060)"),
    ("\u00ad", "guion blando (U+00AD)"),
    ("\ufeff", "marca de orden de bytes fuera del inicio del fichero (U+FEFF)"),
    ("\x01", "caracter de control (U+0001)"),
    ("\x7f", "caracter de control (U+007F)"),
])
def test_caracter_invisible_con_su_nombre_y_linea(raiz, c, nombre):
    proyecto(raiz, f"linea uno\nse{c}paro\n")
    r = check_refs.caracteres_invisibles(raiz / "main.tex")
    assert [(p["fichero"], p["linea"], p["tipo"], p["mensaje"]) for p in r] == [("cap1.tex", 2, "caracter_invisible", nombre)]


def test_bom_al_inicio_y_espacios_normales_no_cuentan(raiz):
    proyecto(raiz, b"\xef\xbb\xbfAcci\xc3\xb3n\ttabulada\r\n\xc2\xa0con nbsp y ~\r\nfin\n")
    assert check_refs.caracteres_invisibles(raiz / "main.tex") == []


def test_un_bom_en_medio_si_cuenta_y_se_agrupa_por_linea(raiz):
    proyecto(raiz, "a\u200bb\u200bc\nsin nada\n% en un \u200b comentario\n")
    r = check_refs.caracteres_invisibles(raiz / "main.tex")
    assert [(p["linea"], p["mensaje"]) for p in r] == [
        (1, "espacio de ancho cero (U+200B), 2 veces"), (3, "espacio de ancho cero (U+200B)")]


def test_caracteres_invisibles_respeta_el_limite(raiz):
    proyecto(raiz, "\u200b\n" * 50)
    assert len(check_refs.caracteres_invisibles(raiz / "main.tex", limite=10)) == 10


def test_solo_se_miran_los_ficheros_incluidos(raiz):
    proyecto(raiz)
    poner(raiz, "otro.tex", "a\u200bb\n")
    assert check_refs.caracteres_invisibles(raiz / "main.tex") == []


# ------------------------------------------------------------ línea de órdenes
def cli(d, *args):
    env = dict(os.environ, EDITOR_PROYECTO=str(d), EDITOR_PRINCIPAL="main.tex", PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, str(TOOLS / "check_refs.py"), *args], capture_output=True,
                          text=True, encoding="utf-8", env=env, timeout=60)


def test_cli_entregar_json_tiene_las_claves_nuevas(raiz):
    proyecto(raiz, "\\label{x}\ncon\u200bcero\n\\cite{a}\n")
    r = cli(raiz, "--json", "--entregar")
    d = json.loads(r.stdout)
    assert set(d) == {"ok", "problemas", "labels_sin_usar", "caracteres_invisibles", "ficheros", "bibs"}
    assert d["ok"] is True and r.returncode == 0   # lo informativo no cambia el código de salida
    assert [p["tipo"] for p in d["labels_sin_usar"]] == ["label_sin_usar"]
    assert [p["linea"] for p in d["caracteres_invisibles"]] == [2]
    assert d["ficheros"] == ["main.tex", "cap1.tex"] and d["bibs"] == ["refs.bib"]


def test_cli_sin_entregar_no_cambia(raiz):
    proyecto(raiz, "\\label{x}\ncon\u200bcero\n")
    d = json.loads(cli(raiz, "--json").stdout)
    assert set(d) == {"ok", "problemas"}
    t = cli(raiz).stdout
    assert "(informativo)" not in t and "OK: sin problemas" in t
    assert "(informativo)" in cli(raiz, "--entregar").stdout


def test_check_no_cambia_con_los_extras(raiz):
    proyecto(raiz, "\\label{x}\\ref{no}\ncon\u200bcero\n")
    antes = check_refs.check(raiz / "main.tex", check_refs.bibliografias(raiz / "main.tex"))
    check_refs.labels_sin_usar(raiz / "main.tex")
    check_refs.caracteres_invisibles(raiz / "main.tex")
    assert check_refs.check(raiz / "main.tex", check_refs.bibliografias(raiz / "main.tex")) == antes
    assert [p["tipo"] for p in antes] == ["ref_rota"]


# ------------------------------------------------------------ informe del servidor
def estado(d, **kw):
    s = {"ok": True, "errores": [], "avisos": [], "overfull": 0, "paginas": 12, **kw}
    poner(d, "build/status.json", json.dumps(s))


def con_pdf(d, paginas=12):
    pdf = poner(d, "build/ultimo_ok.pdf", b"%PDF-1.5\n")
    poner(d, "build/ultimo_ok.json", json.dumps({"fecha": "2026-12-18T10:00:00", "paginas": paginas, "solo": None}))
    t = time.time() + 100   # el PDF es más nuevo que las fuentes recién escritas
    os.utime(pdf, (t, t))
    return pdf


def tipos(r, grupo):
    return [x["tipo"] for x in r[grupo]]


def test_informe_completo_con_los_tres_grupos(raiz):
    proyecto(raiz, "\\label{sobra}\n\\todo{revisar}\n% FIXME arreglar\nraro\u200bx\n\\ref{no_existe}\n\\cite{a}\n")
    estado(raiz, ok=True, overfull=3)
    con_pdf(raiz)
    r = server.api_antes_entregar()
    assert r["ok"] is False
    assert tipos(r, "bloqueantes") == ["ref_rota"]
    assert (r["bloqueantes"][0]["fichero"], r["bloqueantes"][0]["linea"]) == ("cap1.tex", 5)
    rev = tipos(r, "revisar")
    assert rev.count("pendiente") == 2 and "overfull" in rev and "caracter_invisible" in rev
    assert any(x["mensaje"].startswith("3 líneas desbordadas") for x in r["revisar"])
    assert tipos(r, "informacion") == ["label_sin_usar", "paginas"]
    assert r["resumen"] == {"bloqueantes": 1, "revisar": 4, "informacion": 2, "compilado": True,
                            "pdf_desactualizado": False, "paginas": 12}


def test_informe_limpio_es_ok(raiz):
    proyecto(raiz)
    estado(raiz)
    con_pdf(raiz)
    r = server.api_antes_entregar()
    assert r["ok"] is True and r["bloqueantes"] == [] and r["revisar"] == []
    assert tipos(r, "informacion") == ["paginas"]


def test_errores_de_la_ultima_compilacion_son_bloqueantes(raiz):
    proyecto(raiz)
    estado(raiz, ok=False, paginas=None, overfull=9,
           errores=[{"fichero": "cap1.tex", "linea": 7, "mensaje": "Undefined control sequence."}])
    r = server.api_antes_entregar()
    assert r["ok"] is False
    assert [(x["tipo"], x["fichero"], x["linea"]) for x in r["bloqueantes"]] == [("error_compilacion", "cap1.tex", 7)]
    assert "overfull" not in tipos(r, "revisar")   # tras un fallo el recuento no es fiable


def test_compilacion_fallida_sin_detalle_sigue_bloqueando(raiz):
    proyecto(raiz)
    estado(raiz, ok=False, errores=[])
    assert tipos(server.api_antes_entregar(), "bloqueantes") == ["error_compilacion"]


def test_sin_compilacion_ni_pdf(raiz):
    proyecto(raiz)
    r = server.api_antes_entregar()
    assert r["ok"] is True and r["resumen"]["compilado"] is False
    assert tipos(r, "informacion") == ["sin_compilar", "pdf_inexistente"]
    assert r["resumen"]["pdf_desactualizado"] is True


def test_pdf_desactualizado_si_un_tex_o_el_bib_es_mas_nuevo(raiz):
    proyecto(raiz)
    estado(raiz)
    pdf = con_pdf(raiz)
    t = pdf.stat().st_mtime
    assert "pdf_desactualizado" not in tipos(server.api_antes_entregar(), "informacion")
    for f in ("cap1.tex", "refs.bib"):
        os.utime(raiz / f, (t + 50, t + 50))   # ahora más nuevo que el PDF
        r = server.api_antes_entregar()
        assert "pdf_desactualizado" in tipos(r, "informacion") and r["resumen"]["pdf_desactualizado"] is True
        assert "compila antes de entregar" in [x for x in r["informacion"] if x["tipo"] == "pdf_desactualizado"][0]["mensaje"]
        os.utime(raiz / f, (t - 50, t - 50))


def test_pdf_de_un_solo_capitulo_se_avisa(raiz):
    proyecto(raiz)
    estado(raiz)
    con_pdf(raiz)
    poner(raiz, "build/ultimo_ok.json", json.dumps({"fecha": "2026-12-18T10:00:00", "paginas": 3, "solo": "capitulos/01_a"}))
    assert "pdf_parcial" in tipos(server.api_antes_entregar(), "informacion")


def test_documento_principal_inexistente_bloquea(raiz):
    r = server.api_antes_entregar()
    assert tipos(r, "bloqueantes") == ["main"] and r["ok"] is False


def test_la_ruta_esta_registrada_como_post_y_protegida():
    fuente = (Path(__file__).resolve().parent / "server.py").read_text(encoding="utf-8")
    ruta = fuente.index('"/api/antes_entregar": api_antes_entregar')
    assert fuente.rindex('if m == "POST":', 0, ruta) > fuente.rindex('if m == "GET":', 0, ruta)
    assert fuente.index("self._con_proyecto(", 0) < ruta   # solo se llega a _ruta tras las comprobaciones


# ------------------------------------------------------------ arreglos de la revisión
@pytest.mark.parametrize("c,nombre", [
    ("\ufffd", "caracter de sustitucion, probable codificacion incorrecta (U+FFFD)"),
    ("\u200e", "marca de izquierda a derecha (U+200E)"),
    ("\u200f", "marca de derecha a izquierda (U+200F)"),
    ("\u202a", "incrustacion de izquierda a derecha (U+202A)"),
    ("\u202b", "incrustacion de derecha a izquierda (U+202B)"),
    ("\u202c", "fin de formato direccional (U+202C)"),
    ("\u202d", "forzado de izquierda a derecha (U+202D)"),
    ("\u202e", "forzado de derecha a izquierda (U+202E)"),
    ("\u2066", "aislamiento de izquierda a derecha (U+2066)"),
    ("\u2067", "aislamiento de derecha a izquierda (U+2067)"),
    ("\u2068", "aislamiento de primer fuerte (U+2068)"),
    ("\u2069", "fin de aislamiento direccional (U+2069)"),
    ("\u2028", "separador de linea (U+2028)"),
    ("\u2029", "separador de parrafo (U+2029)"),
])
def test_mas_caracteres_problematicos(raiz, c, nombre):
    proyecto(raiz, f"uno\nse{c}paro\n")
    r = check_refs.caracteres_invisibles(raiz / "main.tex")
    assert [(p["linea"], p["mensaje"]) for p in r] == [(2, nombre)]


def test_espacio_duro_no_cuenta_y_un_byte_invalido_si(raiz):
    proyecto(raiz, "a\u00a0b ~c\n")
    assert check_refs.caracteres_invisibles(raiz / "main.tex") == []
    proyecto(raiz, b"caf\xe9 mal codificado\n")   # Windows-1252: no es UTF-8
    r = check_refs.caracteres_invisibles(raiz / "main.tex")
    assert [p["mensaje"] for p in r] == ["caracter de sustitucion, probable codificacion incorrecta (U+FFFD)"]


def test_mas_formas_de_referenciar_cuentan_como_uso(raiz):
    labs = ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j"]
    proyecto(raiz, "".join(f"\\label{{{x}}}" for x in labs) + "\n"
             "\\labelcref{a}\\namecref{b}\\nameCref{c}\\lcnamecref{d}\\vpageref{e}\\vpageref[arriba][abajo]{f}"
             "\\autopageref{g}\\subref{h}\\vrefrange{i}{j}\n")
    assert check_refs.labels_sin_usar(raiz / "main.tex") == []


def test_check_no_cuenta_las_formas_extra_como_uso_de_citas(raiz):
    # check() no cambia: \labelcref{x} sigue sin comprobarse como referencia
    proyecto(raiz, "\\labelcref{no_existe}\n")
    assert check_refs.check(raiz / "main.tex", check_refs.bibliografias(raiz / "main.tex")) == []


def test_datos_de_build_mal_formados_no_dan_error(raiz):
    proyecto(raiz)
    poner(raiz, "build/status.json", json.dumps({"ok": False, "errores": ["texto", 3, None,
          {"fichero": "cap1.tex", "linea": "7", "mensaje": ["raro"]}], "overfull": "muchos", "paginas": "x"}))
    poner(raiz, "build/ultimo_ok.pdf", b"%PDF-1.5\n")
    poner(raiz, "build/ultimo_ok.json", json.dumps(["no", "es", "dict"]))
    r = server.api_antes_entregar()
    assert [x["tipo"] for x in r["bloqueantes"]] == ["error_compilacion"]
    assert r["bloqueantes"][0]["linea"] == 0 and isinstance(r["bloqueantes"][0]["mensaje"], str)
    poner(raiz, "build/ultimo_ok.json", json.dumps({"solo": 5, "paginas": "doce", "fecha": None}))
    poner(raiz, "build/status.json", json.dumps({"ok": True, "overfull": [1], "paginas": 4.5, "errores": "no"}))
    r = server.api_antes_entregar()
    assert r["ok"] is True and "overfull" not in tipos(r, "revisar") and "paginas" not in tipos(r, "informacion")
    for contenido in ("[]", "42", "null", "{no es json"):
        poner(raiz, "build/status.json", contenido)
        assert server.api_antes_entregar()["resumen"]["compilado"] is False


def test_compilacion_anterior_a_los_cambios_no_bloquea(raiz):
    proyecto(raiz)
    estado(raiz, ok=False, errores=[{"fichero": "cap1.tex", "linea": 3, "mensaje": "Missing $ inserted."}])
    t = (raiz / "build" / "status.json").stat().st_mtime
    os.utime(raiz / "cap1.tex", (t + 60, t + 60))   # se editó después de compilar
    r = server.api_antes_entregar()
    assert r["ok"] is True and r["bloqueantes"] == []
    info = [(x["tipo"], x["mensaje"]) for x in r["informacion"]]
    assert info[0][0] == "compilacion_obsoleta" and "compila de nuevo" in info[0][1]
    assert ("error_compilacion_antiguo", "Missing $ inserted.") in info
    os.utime(raiz / "cap1.tex", (t - 60, t - 60))   # y si no se tocó, sí bloquea
    assert tipos(server.api_antes_entregar(), "bloqueantes") == ["error_compilacion"]


def test_overfull_de_una_compilacion_obsoleta_o_parcial_no_se_cuenta(raiz):
    proyecto(raiz)
    estado(raiz, overfull=5)
    pdf = con_pdf(raiz)
    assert "overfull" in tipos(server.api_antes_entregar(), "revisar")
    t = (raiz / "build" / "status.json").stat().st_mtime
    os.utime(raiz / "cap1.tex", (t + 60, t + 60))
    assert "overfull" not in tipos(server.api_antes_entregar(), "revisar")
    os.utime(raiz / "cap1.tex", (t - 60, t - 60))
    poner(raiz, "build/ultimo_ok.json", json.dumps({"fecha": "x", "paginas": 3, "solo": "capitulos/01_a"}))
    r = server.api_antes_entregar()
    assert "overfull" not in tipos(r, "revisar") and "pdf_parcial" in tipos(r, "informacion")
    assert any("No se cuentan" in x["mensaje"] for x in r["informacion"])
