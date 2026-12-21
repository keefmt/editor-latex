"""Arreglos automaticos: una prueba por regla, conservacion de bytes, deshacer y la API del servidor."""
import json

import pytest

import arreglos
import server


def escribir(raiz, rel, datos):
    p = raiz / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(datos if isinstance(datos, bytes) else datos.encode("utf-8"))
    return p


def ciclo(raiz, status, regla, esperados=1, principal="main.tex"):
    """proponer -> aplicar -> (el llamador comprueba) y devuelve la propuesta."""
    props = [p for p in arreglos.proponer(raiz, principal, status) if p["regla"] == regla]
    assert len(props) == esperados, props
    return props[0] if props else None


def con_deshacer(raiz, p, ficheros):
    """Aplica y comprueba que deshacer devuelve los bytes originales."""
    antes = {f: (raiz / f).read_bytes() for f in ficheros}
    r = arreglos.aplicar(raiz, p)
    assert r["ok"] and sorted(r["ficheros"]) == sorted(ficheros)
    assert any((raiz / f).read_bytes() != antes[f] for f in ficheros)
    despues = {f: (raiz / f).read_bytes() for f in ficheros}
    assert arreglos.historial(raiz)[0]["id"] == p["id"]
    arreglos.deshacer(raiz, p["id"])
    for f in ficheros:
        assert (raiz / f).read_bytes() == antes[f]
    assert arreglos.historial(raiz) == []
    return despues


# ------------------------------------------------------------ regla 1
def test_option_clash(tmp_path):
    escribir(tmp_path, "main.tex", "\\documentclass{book}\n\\usepackage[a4paper]{geometry}\n\\usepackage{x}\n"
                                   "\\usepackage[margin=2cm]{geometry}\n\\begin{document}\n\\end{document}\n")
    st = {"errores": [{"fichero": "main.tex", "linea": 4,
                       "mensaje": "LaTeX Error: Option clash for package geometry. | l.4 \\usepackage[margin=2cm]{geometry}"}]}
    p = ciclo(tmp_path, st, "option_clash")
    assert p["objetivo"] == {"seccion": "errores", "mensaje": st["errores"][0]["mensaje"]}
    assert p["cambios"][0]["linea"] == 4
    d = con_deshacer(tmp_path, p, ["main.tex"])
    assert b"\n% \\usepackage[margin=2cm]{geometry}\n" in d["main.tex"]
    # sin la regla 2 por duplicado: el mismo paquete no sale dos veces
    assert not [q for q in arreglos.proponer(tmp_path, "main.tex", st) if q["regla"] == "paquete_repetido"]


def test_option_clash_sin_dos_cargas_no_propone(tmp_path):
    escribir(tmp_path, "main.tex", "\\documentclass{book}\n\\usepackage[margin=2cm]{geometry}\n\\begin{document}\n")
    st = {"errores": [{"fichero": "main.tex", "linea": 2, "mensaje": "LaTeX Error: Option clash for package geometry."}]}
    assert arreglos.proponer(tmp_path, "main.tex", st) == []


# ------------------------------------------------------------ regla 2
def test_paquete_repetido(tmp_path):
    escribir(tmp_path, "main.tex", "\\documentclass{book}\n\\usepackage{graphicx}\n\\usepackage{x}\n"
                                   "\\usepackage{graphicx} % otra vez\n\\usepackage[a]{y}\n\\usepackage[b]{y}\n\\begin{document}\n")
    p = ciclo(tmp_path, {}, "paquete_repetido")
    assert p["objetivo"]["seccion"] == "preambulo"
    assert p["objetivo"]["mensaje"] == "Paquete graphicx cargado dos veces (líneas 2 y 4)."
    d = con_deshacer(tmp_path, p, ["main.tex"])
    assert b"% \\usepackage{graphicx} % otra vez" in d["main.tex"]


# ------------------------------------------------------------ regla 3
def test_unicode(tmp_path):
    escribir(tmp_path, "capitulos/a.tex", "uno\nvalor ≥ 3 y ≥ 4\ntres\n")
    msg = "Unicode character ≥ (U+2265)\n(inputenc) not set up for use with LaTeX. | l.2 valor ≥"
    st = {"errores": [{"fichero": "capitulos/a.tex", "linea": 2, "mensaje": msg}]}
    p = ciclo(tmp_path, st, "unicode")
    d = con_deshacer(tmp_path, p, ["capitulos/a.tex"])
    assert d["capitulos/a.tex"] == "uno\nvalor \\ensuremath{\\geq} 3 y \\ensuremath{\\geq} 4\ntres\n".encode()


def test_unicode_desconocido_o_fuera_no_propone(tmp_path):
    escribir(tmp_path, "main.tex", "α\n")
    st = {"errores": [{"fichero": "main.tex", "linea": 1, "mensaje": "Unicode character α (U+03B1)"}]}
    assert arreglos.proponer(tmp_path, "main.tex", st) == []
    st = {"errores": [{"fichero": "../x.tex", "linea": 1, "mensaje": "Unicode character ≥ (U+2265)"},
                      {"fichero": "C:/x.tex", "linea": 1, "mensaje": "Unicode character ≥ (U+2265)"}]}
    assert arreglos.proponer(tmp_path, "main.tex", st) == []


# ------------------------------------------------------------ regla 4
def test_etiqueta_duplicada(tmp_path):
    escribir(tmp_path, "main.tex", "\\begin{document}\n\\label{fig:a}\n\\input{cap}\n\\include{cap2}\n% \\label{fig:a}\n")
    escribir(tmp_path, "cap.tex", "x \\label{fig:a} y\n")
    escribir(tmp_path, "cap2.tex", "\\label{fig:a_b}\n")
    st = {"avisos": ["LaTeX Warning: Label `fig:a' multiply defined."]}
    p = ciclo(tmp_path, st, "etiqueta_duplicada")
    assert p["cambios"][0]["fichero"] == "cap.tex"
    d = con_deshacer(tmp_path, p, ["cap.tex"])
    assert d["cap.tex"] == b"x \\label{fig:a_c} y\n"   # a_b ya existe


def test_etiqueta_duplicada_referenciada_no_propone(tmp_path):
    escribir(tmp_path, "main.tex", "\\label{fig:a}\n\\input{cap}\n")
    escribir(tmp_path, "cap.tex", "\\label{fig:a} \\cref{fig:b,fig:a}\n")
    st = {"avisos": ["LaTeX Warning: Label `fig:a' multiply defined."]}
    assert arreglos.proponer(tmp_path, "main.tex", st) == []


# ------------------------------------------------------------ regla 5
AV = 'bibtex: Warning--entry type for "Smith2020" isn\'t style-file defined'


def bib(tmp_path, entrada, principal="\\bibliography{refs}\n"):
    escribir(tmp_path, "main.tex", principal)
    escribir(tmp_path, "refs.bib", entrada)


def test_bibtex_report_techreport_y_campos(tmp_path):
    original = "@article{Otra, title={x}}\n\n@Report{Smith2020,\n  title = {T},\n  city  = {Madrid},\n  issue = {3}\n}\n"
    bib(tmp_path, original)
    p = ciclo(tmp_path, {"avisos": [AV]}, "bibtex_tipo")
    assert [c["linea"] for c in p["cambios"]] == [3, 5, 6]
    d = con_deshacer(tmp_path, p, ["refs.bib"])
    assert d["refs.bib"] == original.replace("@Report", "@techreport").replace("city", "address").replace("issue", "number").encode()


def test_bibtex_report_congreso(tmp_path):
    bib(tmp_path, "@report{Smith2020,\n  journal = {Proceedings of X},\n  title = {T}}\n")
    p = ciclo(tmp_path, {"avisos": [AV]}, "bibtex_tipo")
    d = con_deshacer(tmp_path, p, ["refs.bib"])
    assert d["refs.bib"] == b"@inproceedings{Smith2020,\n  booktitle = {Proceedings of X},\n  title = {T}}\n"


def test_bibtex_generico_con_journal(tmp_path):
    bib(tmp_path, "@paper{Smith2020,\n  journal = {Revista},\n}\n")
    p = ciclo(tmp_path, {"avisos": [AV]}, "bibtex_tipo")
    d = con_deshacer(tmp_path, p, ["refs.bib"])
    assert d["refs.bib"].startswith(b"@article{Smith2020,")


def test_bibtex_sin_propuesta(tmp_path):
    bib(tmp_path, "@report{Smith2020,\n  city = {A},\n  address = {B}\n}\n")   # destino ya existe
    assert arreglos.proponer(tmp_path, "main.tex", {"avisos": [AV]}) == []
    bib(tmp_path, "@paper{Smith2020,\n  title = {A}\n}\n")   # tipo sin correspondencia
    assert arreglos.proponer(tmp_path, "main.tex", {"avisos": [AV]}) == []


# ------------------------------------------------------------ regla 6
LUA = {"errores": [{"fichero": "", "linea": 0, "mensaje": "Package babel Error: luababel.def not found. | l.3 x"}]}


def test_pdflatex_inserta_comentario(tmp_path):
    escribir(tmp_path, "main.tex", "\\documentclass{book}\n\\usepackage[spanish]{babel}\n\\begin{document}\n")
    p = ciclo(tmp_path, LUA, "pdflatex")
    assert p["cambios"][0]["antes"] is None and p["cambios"][0]["linea"] == 1
    d = con_deshacer(tmp_path, p, ["main.tex"])
    assert d["main.tex"].startswith(b"% !TEX program = pdflatex\n\\documentclass")


def test_pdflatex_variantes_sin_propuesta(tmp_path):
    escribir(tmp_path, "main.tex", "\\documentclass{book}\n\\usepackage{fontspec}\n\\begin{document}\n")
    assert arreglos.proponer(tmp_path, "main.tex", LUA) == []
    escribir(tmp_path, "main.tex", "% !TEX program = pdflatex\n\\documentclass{book}\n\\begin{document}\n")
    assert arreglos.proponer(tmp_path, "main.tex", LUA) == []


# ------------------------------------------------------------ regla 7
def test_refs_indefinidas_nunca_propone(tmp_path):
    escribir(tmp_path, "main.tex", "\\documentclass{book}\n\\begin{document}\\ref{x}\n")
    assert arreglos.proponer(tmp_path, "main.tex", {"refs_indefinidas": ["x"], "ok": True}) == []


# ------------------------------------------------------------ conservacion de bytes
def test_crlf_y_bom_se_conservan(tmp_path):
    original = b"\xef\xbb\xbf\\documentclass{book}\r\n\\usepackage{graphicx}\r\n\\usepackage{graphicx}\r\n\\begin{document}\r\n"
    escribir(tmp_path, "main.tex", original)
    p = ciclo(tmp_path, {}, "paquete_repetido")
    arreglos.aplicar(tmp_path, p)
    assert (tmp_path / "main.tex").read_bytes() == original.replace(b"\r\n\\usepackage{graphicx}\r\n\\begin{document}",
                                                                    b"\r\n% \\usepackage{graphicx}\r\n\\begin{document}")


def test_finales_mezclados_se_conservan(tmp_path):
    original = b"\\documentclass{book}\n\\usepackage{a}\r\n\\usepackage{a}\n\\begin{document}\r\nfin"
    escribir(tmp_path, "main.tex", original)
    p = ciclo(tmp_path, {}, "paquete_repetido")
    arreglos.aplicar(tmp_path, p)
    assert (tmp_path / "main.tex").read_bytes() == b"\\documentclass{book}\n\\usepackage{a}\r\n% \\usepackage{a}\n\\begin{document}\r\nfin"


def test_insercion_usa_final_dominante_y_bom(tmp_path):
    escribir(tmp_path, "main.tex", b"\xef\xbb\xbf\\documentclass{book}\r\n\\usepackage{babel}\r\n\\begin{document}\r\n")
    p = ciclo(tmp_path, LUA, "pdflatex")
    arreglos.aplicar(tmp_path, p)
    assert (tmp_path / "main.tex").read_bytes().startswith(b"\xef\xbb\xbf% !TEX program = pdflatex\r\n\\documentclass")


def test_no_utf8_no_propone(tmp_path):
    escribir(tmp_path, "main.tex", b"\\usepackage{a}\n\\usepackage{a}\n\xff\n")
    assert arreglos.proponer(tmp_path, "main.tex", {}) == []


# ------------------------------------------------------------ seguridad
def test_aplicar_aborta_si_antes_no_coincide(tmp_path):
    escribir(tmp_path, "main.tex", "\\documentclass{book}\n\\usepackage{a}\n\\usepackage{a}\n\\begin{document}\n")
    p = ciclo(tmp_path, {}, "paquete_repetido")
    cambiado = b"\\documentclass{book}\n\\usepackage{a}\n\\usepackage{a,b}\n\\begin{document}\n"
    escribir(tmp_path, "main.tex", cambiado)
    with pytest.raises(arreglos.ErrorArreglo) as e:
        arreglos.aplicar(tmp_path, p)
    assert e.value.codigo == 409 and "main.tex" in e.value.mensaje and "3" in e.value.mensaje
    assert (tmp_path / "main.tex").read_bytes() == cambiado
    assert arreglos.historial(tmp_path) == []


def test_insercion_aborta_si_el_fichero_cambio(tmp_path):
    escribir(tmp_path, "main.tex", "\\documentclass{book}\n\\usepackage{babel}\n")
    p = ciclo(tmp_path, LUA, "pdflatex")
    escribir(tmp_path, "main.tex", "\\documentclass{article}\n\\usepackage{babel}\n")
    with pytest.raises(arreglos.ErrorArreglo):
        arreglos.aplicar(tmp_path, p)
    assert (tmp_path / "main.tex").read_bytes().startswith(b"\\documentclass{article}")


def test_deshacer_conflicto_tras_edicion_manual(tmp_path):
    escribir(tmp_path, "main.tex", "\\documentclass{book}\n\\usepackage{a}\n\\usepackage{a}\n\\begin{document}\n")
    p = ciclo(tmp_path, {}, "paquete_repetido")
    arreglos.aplicar(tmp_path, p)
    editado = (tmp_path / "main.tex").read_bytes() + b"mi texto\n"
    escribir(tmp_path, "main.tex", editado)
    with pytest.raises(arreglos.ErrorArreglo) as e:
        arreglos.deshacer(tmp_path, p["id"])
    assert e.value.codigo == 409 and "main.tex" in e.value.mensaje
    assert (tmp_path / "main.tex").read_bytes() == editado
    assert arreglos.historial(tmp_path)[0]["id"] == p["id"]   # sigue pendiente


def test_deshecho_queda_marcado_y_no_se_repite(tmp_path):
    escribir(tmp_path, "main.tex", "\\documentclass{book}\n\\usepackage{a}\n\\usepackage{a}\n\\begin{document}\n")
    p = ciclo(tmp_path, {}, "paquete_repetido")
    arreglos.aplicar(tmp_path, p)
    arreglos.deshacer(tmp_path, p["id"])
    reg = json.loads((tmp_path / "build" / "arreglos" / (p["id"] + ".json")).read_text(encoding="utf-8"))
    assert reg["deshecho"] is True
    with pytest.raises(arreglos.ErrorArreglo):
        arreglos.deshacer(tmp_path, p["id"])


def test_historial_mas_reciente_primero(tmp_path):
    escribir(tmp_path, "main.tex", "\\documentclass{book}\n\\usepackage{a}\n\\usepackage{a}\n\\usepackage{b}\n\\usepackage{b}\n\\begin{document}\n")
    ps = arreglos.proponer(tmp_path, "main.tex", {})
    assert len(ps) == 2
    for p in ps:
        arreglos.aplicar(tmp_path, p)
    assert [h["id"] for h in arreglos.historial(tmp_path)] == [ps[1]["id"], ps[0]["id"]]


def test_ruta_fuera_de_la_raiz_se_rechaza(tmp_path):
    raiz = tmp_path / "proy"
    raiz.mkdir()
    fuera = escribir(tmp_path, "fuera.tex", "a\n")
    for rel in ("../fuera.tex", "..\\fuera.tex", str(fuera), "C:/x.tex", "/x.tex", "a/../../fuera.tex"):
        p = {"id": "0" * 12, "descripcion": "x", "sha": {},
             "cambios": [{"fichero": rel, "linea": 1, "antes": "a", "despues": "b"}]}
        with pytest.raises(arreglos.ErrorArreglo) as e:
            arreglos.aplicar(raiz, p)
        assert e.value.codigo == 400
    assert fuera.read_bytes() == b"a\n"


# ------------------------------------------------------------ regla 7: especificador_h
AV_H = "LaTeX Warning: `!h' float specifier changed to `!ht'."
MAIN_H = ("\\begin{document}\n\\input{cap}\n\\begin{figure}[!h]\n\\end{figure}\n"
          "\\begin{table}[htbp]\n\\end{table}\n% \\begin{figure}[h]\n\\begin{figure}[t]\n\\begin{figure*}[!h] % [h]\n")
CAP_H = "\\begin{table}[h]\n\\begin{table*} [!h]\n\\end{table*}\n\\begin{figure}[!h]\\begin{figure}[h]\n"


def proyecto_h(tmp_path):
    escribir(tmp_path, "main.tex", MAIN_H.replace("\n", "\r\n"))   # CRLF: se conserva
    escribir(tmp_path, "cap.tex", CAP_H)


def test_especificador_h_varios_ficheros(tmp_path):
    proyecto_h(tmp_path)
    p = ciclo(tmp_path, {"avisos": [AV_H, AV_H]}, "especificador_h")
    assert [(c["fichero"], c["linea"]) for c in p["cambios"]] == [("main.tex", 3), ("main.tex", 9), ("cap.tex", 1), ("cap.tex", 2), ("cap.tex", 4)]
    assert p["objetivo"] == {"seccion": "avisos", "mensaje": AV_H}
    assert "[!h] y [h] por [!htbp] en 5 figuras y tablas (cap.tex, main.tex)" in p["descripcion"]
    assert set(p["sha"]) == {"main.tex", "cap.tex"}
    assert p["id"] == ciclo(tmp_path, {"avisos": [AV_H]}, "especificador_h")["id"]   # determinista
    d = con_deshacer(tmp_path, p, ["main.tex", "cap.tex"])
    assert d["main.tex"] == MAIN_H.replace("[!h]\n", "[!htbp]\n").replace("[!h] % [h]", "[!htbp] % [h]").replace("\n", "\r\n").encode()
    assert d["cap.tex"] == b"\\begin{table}[!htbp]\n\\begin{table*} [!htbp]\n\\end{table*}\n\\begin{figure}[!htbp]\\begin{figure}[!htbp]\n"


def test_especificador_h_sin_aviso_no_propone(tmp_path):
    proyecto_h(tmp_path)
    assert arreglos.proponer(tmp_path, "main.tex", {"avisos": ["LaTeX Warning: Float too large for page by 3pt on input line 4."]}) == []
    assert arreglos.proponer(tmp_path, "main.tex", {"avisos": []}) == []


def test_especificador_h_sin_flotantes_h_no_propone(tmp_path):
    escribir(tmp_path, "main.tex", "\\begin{figure}[htbp]\n\\begin{figure}[t]\n% \\begin{table}[h]\n\\begin{figure}\n")
    assert arreglos.proponer(tmp_path, "main.tex", {"avisos": [AV_H]}) == []


def test_especificador_h_acepta_aviso_con_h_sola(tmp_path):
    escribir(tmp_path, "main.tex", "\\begin{table}[h]\n")
    p = ciclo(tmp_path, {"avisos": ["LaTeX Warning: `h' float specifier changed to `ht'."]}, "especificador_h")
    assert "Cambiar [h] por [!htbp] en 1 figura o tabla (main.tex)" in p["descripcion"]
    assert con_deshacer(tmp_path, p, ["main.tex"])["main.tex"] == b"\\begin{table}[!htbp]\n"


def test_especificador_h_no_toca_ficheros_no_alcanzables(tmp_path):
    escribir(tmp_path, "main.tex", "\\begin{document}\n")
    escribir(tmp_path, "suelto.tex", "\\begin{figure}[!h]\n")
    assert arreglos.proponer(tmp_path, "main.tex", {"avisos": [AV_H]}) == []


# ------------------------------------------------------------ API del servidor
@pytest.fixture
def proyecto(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "ROOT", tmp_path.resolve())
    monkeypatch.setattr(server, "PRINCIPAL", "main.tex")
    monkeypatch.setattr(server, "ARREGLOS", {})
    escribir(tmp_path, "main.tex", "\\documentclass{book}\n\\usepackage{a}\n\\usepackage{a}\n\\begin{document}\n")
    escribir(tmp_path, "build/status.json", json.dumps({"ok": False, "errores": [], "avisos": []}))
    return tmp_path


def test_api_flujo_y_errores(proyecto):
    r = server.api_arreglos_proponer({})
    assert len(r["arreglos"]) == 1 and "sha" not in r["arreglos"][0] and r["historial"] == []
    ident = r["arreglos"][0]["id"]
    with pytest.raises(server.ApiError) as e:
        server.api_arreglos_aplicar({"id": ident})
    assert e.value.code == 400
    with pytest.raises(server.ApiError) as e:
        server.api_arreglos_aplicar({"id": ident, "confirmado": "true"})
    assert e.value.code == 400
    with pytest.raises(server.ApiError) as e:
        server.api_arreglos_aplicar({"id": "desconocido", "confirmado": True})
    assert e.value.code == 404
    a = server.api_arreglos_aplicar({"id": ident, "confirmado": True})
    assert a["ok"] and a["ficheros"] == ["main.tex"] and a["historial"][0]["id"] == ident
    assert b"% \\usepackage{a}" in (proyecto / "main.tex").read_bytes()
    d = server.api_arreglos_deshacer({"id": ident})
    assert d["ok"] and d["historial"] == []


def test_api_deshacer_conflicto_es_409(proyecto):
    ident = server.api_arreglos_proponer({})["arreglos"][0]["id"]
    server.api_arreglos_aplicar({"id": ident, "confirmado": True})
    (proyecto / "main.tex").write_bytes(b"otra cosa\n")
    with pytest.raises(server.ApiError) as e:
        server.api_arreglos_deshacer({"id": ident})
    assert e.value.code == 409
