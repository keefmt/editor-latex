"""Esquema de todo el proyecto (GET /api/esquema_proyecto): orden real del documento con los \\input expandidos en su
sitio, comentarios, ficheros que faltan, ciclos, profundidad, niveles, etiquetas, flotantes, caché y seguridad
(pytest, solo stdlib)."""
import http.client
import json
import os
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import esquema  # noqa: E402
import server  # noqa: E402


def esc(raiz, rel, texto, codificacion="utf-8"):
    p = raiz / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(texto.encode(codificacion))
    return p


def ver(raiz, principal="main.tex"):
    return esquema.proyecto(raiz, principal)


def resumen(r):
    return [(i["fichero"], i["linea"], i["tipo"], i["texto"]) for i in r["items"]]


def textos(r):
    return [i["texto"] for i in r["items"]]


def test_las_inclusiones_se_expanden_en_su_sitio(tmp_path):
    esc(tmp_path, "main.tex", "\\chapter{A}\n\\input{b}\n\\chapter{C}\n\\section{D}\n")
    esc(tmp_path, "b.tex", "\\section{B1}\n\\section{B2}\n")
    r = ver(tmp_path)
    assert r["existe"] and not r["truncado"] and r["principal"] == "main.tex"
    assert resumen(r) == [("main.tex", 1, "chapter", "A"), ("b.tex", 1, "section", "B1"), ("b.tex", 2, "section", "B2"),
                          ("main.tex", 3, "chapter", "C"), ("main.tex", 4, "section", "D")]


def test_include_y_subfile_como_input(tmp_path):
    esc(tmp_path, "main.tex", "\\include{capitulos/uno}\n\\subfile{capitulos/dos}\n\\input{tres.tex}\n")
    esc(tmp_path, "capitulos/uno.tex", "\\chapter{Uno}\n")
    esc(tmp_path, "capitulos/dos.tex", "\\chapter{Dos}\n")
    esc(tmp_path, "tres.tex", "\\chapter{Tres}\n")
    assert resumen(ver(tmp_path)) == [("capitulos/uno.tex", 1, "chapter", "Uno"), ("capitulos/dos.tex", 1, "chapter", "Dos"),
                                      ("tres.tex", 1, "chapter", "Tres")]


def test_inclusiones_anidadas_y_regreso_al_fichero_anterior(tmp_path):
    esc(tmp_path, "main.tex", "\\chapter{A}\n\\input{b}\n\\section{A2}\n")
    esc(tmp_path, "b.tex", "\\section{B1}\n\\input{c}\n\\section{B2}\n")
    esc(tmp_path, "c.tex", "\\subsection{C1}\n")
    r = ver(tmp_path)
    assert [(i["fichero"], i["texto"]) for i in r["items"]] == [
        ("main.tex", "A"), ("b.tex", "B1"), ("c.tex", "C1"), ("b.tex", "B2"), ("main.tex", "A2")]


def test_dos_inclusiones_en_la_misma_linea_y_titulo_antes_del_input(tmp_path):
    esc(tmp_path, "main.tex", "\\chapter{A}\\input{x}\\section{S}\\input{y}\n")
    esc(tmp_path, "x.tex", "\\section{X}\n")
    esc(tmp_path, "y.tex", "\\section{Y}\n")
    assert textos(ver(tmp_path)) == ["A", "X", "S", "Y"]


def test_el_mismo_fichero_incluido_dos_veces_se_expande_dos_veces(tmp_path):
    esc(tmp_path, "main.tex", "\\input{x}\n\\input{x}\n")
    esc(tmp_path, "x.tex", "\\section{X}\n")
    assert textos(ver(tmp_path)) == ["X", "X"]


def test_los_comentarios_no_cuentan(tmp_path):
    esc(tmp_path, "main.tex", "% \\input{b}\n\\chapter{A} % \\section{no}\n% \\chapter{Comentado}\n"
        "50\\% \\section{Con porcentaje}\n\\input{c} % \\input{b}\n")
    esc(tmp_path, "b.tex", "\\section{B}\n")
    esc(tmp_path, "c.tex", "\\section{C}\n")
    assert textos(ver(tmp_path)) == ["A", "Con porcentaje", "C"]


def test_fichero_incluido_que_no_existe(tmp_path):
    esc(tmp_path, "main.tex", "\\chapter{A}\n\\input{no_esta}\n\\chapter{B}\n")
    r = ver(tmp_path)
    assert resumen(r) == [("main.tex", 1, "chapter", "A"), ("main.tex", 2, "falta", "no_esta"), ("main.tex", 3, "chapter", "B")]
    assert r["existe"] and r["items"][1]["nivel"] == 2   # cuelga del último título, como una figura


def test_un_nombre_con_almohadilla_o_fuera_del_proyecto_no_se_lee(tmp_path):
    raiz = tmp_path / "proy"
    esc(tmp_path, "fuera.tex", "\\chapter{Fuera}\n")
    esc(raiz, "main.tex", "\\newcommand{\\cap}[1]{\\input{partes/#1}}\n\\input{../fuera}\n")
    r = ver(raiz)
    assert resumen(r) == [("main.tex", 2, "falta", "../fuera")]


def test_sin_extension_se_busca_el_nombre_tal_cual(tmp_path):
    esc(tmp_path, "main.tex", "\\input{datos.v2}\n")   # como LaTeX: primero datos.v2.tex y luego datos.v2
    esc(tmp_path, "datos.v2", "\\chapter{Crudo}\n")
    assert textos(ver(tmp_path)) == ["Crudo"]
    esc(tmp_path, "datos.v2.tex", "\\chapter{Con extension}\n")
    assert textos(ver(tmp_path)) == ["Con extension"]


def test_ciclo(tmp_path):
    esc(tmp_path, "main.tex", "\\chapter{A}\n\\input{b}\n\\chapter{Fin}\n")
    esc(tmp_path, "b.tex", "\\section{B}\n\\input{main}\n\\input{b}\n")
    r = ver(tmp_path)
    assert resumen(r) == [("main.tex", 1, "chapter", "A"), ("b.tex", 1, "section", "B"), ("b.tex", 2, "ciclo", "main"),
                          ("b.tex", 3, "ciclo", "b"), ("main.tex", 3, "chapter", "Fin")]


def test_un_fichero_se_incluye_a_si_mismo(tmp_path):
    esc(tmp_path, "main.tex", "\\chapter{A}\n\\input{main}\n")
    assert resumen(ver(tmp_path)) == [("main.tex", 1, "chapter", "A"), ("main.tex", 2, "ciclo", "main")]


def test_limite_de_profundidad(tmp_path):
    n = esquema.MAX_PROFUNDIDAD + 5
    for i in range(n):
        esc(tmp_path, f"f{i}.tex", f"\\section{{S{i}}}\n\\input{{f{i + 1}}}\n")
    esc(tmp_path, f"f{n}.tex", "\\section{Final}\n")
    esc(tmp_path, "main.tex", "\\input{f0}\n")
    r = ver(tmp_path)
    # f0 está a profundidad 1; el último que se expande es el de profundidad MAX_PROFUNDIDAD
    assert r["items"][-1]["tipo"] == "limite"
    assert [i["texto"] for i in r["items"] if i["tipo"] == "section"] == [f"S{i}" for i in range(esquema.MAX_PROFUNDIDAD)]
    assert "Final" not in textos(r)


def test_tope_de_elementos(tmp_path, monkeypatch):
    monkeypatch.setattr(esquema, "MAX_ELEMENTOS", 10)
    esc(tmp_path, "main.tex", "\\input{x}\n" * 8)
    esc(tmp_path, "x.tex", "\\section{X}\n\\section{Y}\n")
    r = ver(tmp_path)
    assert len(r["items"]) == 10 and r["truncado"]


def test_titulos_con_asterisco_argumento_corto_y_limpieza(tmp_path):
    esc(tmp_path, "main.tex", "\\part{Parte}\n\\chapter*{Sin numero}\n\\section[Corto]{Largo \\textbf{negrita} y $x$ {anidado}}\n"
        "\\subsection*[c]{Sub}\n\\subsubsection{Subsub}\n\\section {Con espacio}\n\\sectionmark{no}\n\\section{}\n"
        "\\section{Dos\nlineas}\n")
    r = ver(tmp_path)
    assert [(i["tipo"], i["nivel"], i["texto"]) for i in r["items"]] == [
        ("part", 0, "Parte"), ("chapter", 1, "Sin numero"), ("section", 2, "Largo negrita y $x$ anidado"),
        ("subsection", 3, "Sub"), ("subsubsection", 4, "Subsub"), ("section", 2, "Con espacio"),
        ("section", 2, "(sin título)"), ("section", 2, "Dos lineas")]
    assert r["items"][-1]["linea"] == 9


def test_un_titulo_dentro_de_una_macro_no_cuenta(tmp_path):
    esc(tmp_path, "main.tex", "\\newcommand{\\sec}[1]{\\section{#1}}\n\\section{Real}\n")
    assert textos(ver(tmp_path)) == ["Real"]


def test_etiquetas_de_titulos(tmp_path):
    esc(tmp_path, "main.tex",
        "\\chapter{A}\\label{ch:a}\n"                       # misma línea
        "\\section{B}\n\\label{sec:b}\n"                     # línea siguiente
        "\\section{C\\label{sec:c}}\n"                       # dentro del título
        "\\section{D}\n\n   \\label{sec:d}\n"                # tras líneas en blanco
        "\\section{E}\nTexto y luego \\label{eq:lejos}\n"    # lejos: no es de E
        "\\section{F}\n")
    r = ver(tmp_path)
    assert [(i["texto"], i["label"]) for i in r["items"]] == [
        ("A", "ch:a"), ("B", "sec:b"), ("C", "sec:c"), ("D", "sec:d"), ("E", ""), ("F", "")]


def test_flotantes_con_pie_etiqueta_y_nivel(tmp_path):
    esc(tmp_path, "main.tex",
        "\\begin{figure}\n  \\includegraphics{x}\n  \\caption{Un \\emph{pie} largo}\n  \\label{fig:uno}\n\\end{figure}\n"   # antes de todo título
        "\\chapter{A}\n\\section{B}\n"
        "\\begin{table}[h]\n\\caption[corto]{Tabla}\n\\label{tab:t}\n\\end{table}\n"
        "\\begin{figure*}\n\\label{fig:sinpie}\n\\end{figure*}\n"
        "\\begin{figure}\n\\end{figure}\n"
        "\\subsubsection{Z}\n\\begin{figure}\\caption{Abajo}\\end{figure}\n")
    r = ver(tmp_path)
    assert [(i["tipo"], i["nivel"], i["texto"], i["label"]) for i in r["items"]] == [
        ("figure", 0, "Un pie largo", "fig:uno"), ("chapter", 1, "A", ""), ("section", 2, "B", ""),
        ("table", 3, "Tabla", "tab:t"), ("figure", 3, "fig:sinpie", "fig:sinpie"), ("figure", 3, "(sin título)", ""),
        ("subsubsection", 4, "Z", ""), ("figure", 5, "Abajo", "")]


def test_un_flotante_cuelga_del_ultimo_titulo_aunque_este_en_otro_fichero(tmp_path):
    esc(tmp_path, "main.tex", "\\input{a}\n\\begin{figure}\\caption{F}\\end{figure}\n")
    esc(tmp_path, "a.tex", "\\chapter{A}\n\\section{S}\n")
    assert [(i["texto"], i["nivel"]) for i in ver(tmp_path)["items"]] == [("A", 1), ("S", 2), ("F", 3)]


def test_un_input_dentro_de_un_flotante(tmp_path):
    esc(tmp_path, "main.tex", "\\chapter{A}\n\\begin{table}\n\\caption{T}\n\\input{tablas/t}\n\\end{table}\n")
    esc(tmp_path, "tablas/t.tex", "\\begin{tabular}{c}x\\end{tabular}\n")
    r = ver(tmp_path)
    assert [(i["fichero"], i["tipo"]) for i in r["items"]] == [("main.tex", "chapter"), ("main.tex", "table")]


def test_principal_inexistente(tmp_path):
    r = ver(tmp_path, "main.tex")
    assert r["existe"] is False and r["items"] == [] and "main.tex" in r["error"]
    assert ver(tmp_path, "../fuera.tex")["existe"] is False


def test_principal_en_subcarpeta_y_nombres_relativos_a_la_raiz(tmp_path):
    esc(tmp_path, "src/doc.tex", "\\chapter{A}\n\\input{src/b}\n")   # como check_refs: relativo a la raíz
    esc(tmp_path, "src/b.tex", "\\section{B}\n")
    r = ver(tmp_path, "src/doc.tex")
    assert resumen(r) == [("src/doc.tex", 1, "chapter", "A"), ("src/b.tex", 1, "section", "B")]


def test_no_utf8_y_bom_y_crlf(tmp_path):
    esc(tmp_path, "main.tex", "\ufeff\\chapter{Ca\u00f1\u00f3n}\r\n\\input{b}\r\n\\section{Fin}\r\n")
    esc(tmp_path, "b.tex", "\\chapter{Cami\u00f3n}\n\\section{Mal \xe9}\n", "latin-1")   # no es UTF-8
    r = ver(tmp_path)
    assert textos(r) == ["Ca\u00f1\u00f3n", "Cami\ufffdn", "Mal \ufffd", "Fin"]
    assert [i["linea"] for i in r["items"]] == [1, 1, 2, 3]


def test_fichero_vacio_o_sin_titulos(tmp_path):
    esc(tmp_path, "main.tex", "\\input{vacio}\nSolo texto\n")
    esc(tmp_path, "vacio.tex", "")
    r = ver(tmp_path)
    assert r["existe"] and r["items"] == []


def test_cadena_de_inputs_repetidos_sin_titulos_se_corta_rapido(tmp_path):
    n = 12
    for i in range(n):
        esc(tmp_path, f"f{i}.tex", f"\\input{{f{i + 1}}}\n" * 3)
    esc(tmp_path, f"f{n}.tex", "Texto\n")
    esc(tmp_path, "main.tex", "\\input{f0}\n")
    import time
    t0 = time.time()
    r = ver(tmp_path)
    assert r["truncado"] and time.time() - t0 < 5


def test_un_r_suelto_cuenta_como_salto_de_linea(tmp_path):
    esc(tmp_path, "main.tex", "\\chapter{A}\r\\section{B}\r\n\\section{C}\n")
    assert [i["linea"] for i in ver(tmp_path)["items"]] == [1, 2, 3]


@pytest.mark.parametrize("nombre", ["C:/Windows/x", "C:x", "/etc/x", "\\\\servidor\\recurso\\x", "../fuera", "a/../../fuera", "a\\..\\..\\fuera"])
def test_nombres_que_salen_de_la_raiz_ni_se_comprueban(tmp_path, nombre):
    esc(tmp_path.parent, "fuera.tex", "\\chapter{Fuera}\n")
    esc(tmp_path, "main.tex", "\\input{" + nombre + "}\n")
    assert esquema.resolver(tmp_path.resolve(), nombre) is None
    assert [i["tipo"] for i in ver(tmp_path)["items"]] == ["falta"]


def test_un_enlace_simbolico_que_sale_de_la_raiz_no_se_sigue(tmp_path):
    fuera = tmp_path / "fuera"
    esc(fuera, "x.tex", "\\chapter{Fuera}\n")
    raiz = tmp_path / "proy"
    raiz.mkdir()
    try:
        os.symlink(fuera / "x.tex", raiz / "enlace.tex")
    except (OSError, NotImplementedError):
        pytest.skip("no se pueden crear enlaces simbólicos sin privilegios")
    esc(raiz, "main.tex", "\\input{enlace}\n")
    assert [i["tipo"] for i in ver(raiz)["items"]] == ["falta"]


def test_flotante_con_subfiguras_toma_su_propio_pie_y_etiqueta(tmp_path):
    esc(tmp_path, "main.tex",
        "\\begin{figure}\n\\begin{subfigure}{.5\\linewidth}\\caption{Sub A}\\label{fig:a}\\end{subfigure}\n"
        "\\begin{subfigure}{.5\\linewidth}\\caption{Sub B}\\end{subfigure}\n\\caption{General}\\label{fig:g}\n\\end{figure}\n"
        "\\begin{table}\\begin{subtable}{1cm}\\caption{Solo sub}\\end{subtable}\\end{table}\n"
        "\\begin{figure}\\begin{table}\\caption{Interna}\\end{table}\\caption{Externa}\\end{figure}\n")
    assert [(i["texto"], i["label"]) for i in ver(tmp_path)["items"]] == [
        ("General", "fig:g"), ("(sin título)", ""), ("Externa", ""), ("Interna", "")]


def test_el_flotante_termina_en_el_end_de_su_clase(tmp_path):
    esc(tmp_path, "main.tex", "\\begin{figure}\n\\caption{F}\n\\end{table}\n\\label{fig:tarde}\n\\end{figure}\n")
    r = ver(tmp_path)
    assert [(i["texto"], i["label"]) for i in r["items"]] == [("F", "fig:tarde")]


def test_la_cache_expulsa_el_mas_antiguo_y_no_se_vacia(tmp_path, monkeypatch):
    monkeypatch.setattr(esquema, "MAX_CACHE", 3)
    esquema._cache.clear()
    fs = [esc(tmp_path, f"f{i}.tex", f"\\chapter{{{i}}}\n") for i in range(4)]
    for f in fs[:3]:
        esquema.analizado(f)
    esquema.analizado(fs[0])   # f0 se usa de nuevo: el más antiguo pasa a ser f1
    esquema.analizado(fs[3])
    claves = [os.path.basename(k) for k in esquema._cache]
    assert len(claves) == 3 and "f1.tex" not in claves and "f0.tex" in claves


# ------------------------------------------------------------ caché
def test_la_cache_se_invalida_al_cambiar_el_fichero(tmp_path):
    esc(tmp_path, "main.tex", "\\input{b}\n")
    b = esc(tmp_path, "b.tex", "\\section{Antes}\n")
    assert textos(ver(tmp_path)) == ["Antes"]
    b.write_bytes(b"\\section{Despues}\n")
    os.utime(b, ns=(b.stat().st_atime_ns, b.stat().st_mtime_ns + 5_000_000_000))   # aunque el reloj no avance
    assert textos(ver(tmp_path)) == ["Despues"]
    # mismo tamaño pero otra fecha: también se relee
    b.write_bytes(b"\\section{Despuex}\n")
    os.utime(b, ns=(b.stat().st_atime_ns, b.stat().st_mtime_ns + 7_000_000_000))
    assert textos(ver(tmp_path)) == ["Despuex"]


def test_la_cache_no_relee_ni_reanaliza_lo_que_no_cambia(tmp_path, monkeypatch):
    esc(tmp_path, "main.tex", "\\input{b}\n\\section{M}\n")
    esc(tmp_path, "b.tex", "\\section{B}\n")
    ver(tmp_path)
    llamadas = []
    original = esquema.analizar
    monkeypatch.setattr(esquema, "analizar", lambda t: llamadas.append(1) or original(t))
    assert textos(ver(tmp_path)) == ["B", "M"]
    assert llamadas == []
    p = tmp_path / "b.tex"
    p.write_bytes(b"\\section{B2}\n")
    os.utime(p, ns=(p.stat().st_atime_ns, p.stat().st_mtime_ns + 9_000_000_000))
    assert textos(ver(tmp_path)) == ["B2", "M"]
    assert len(llamadas) == 1   # solo el que cambió


def test_la_expansion_se_recalcula_aunque_los_ficheros_no_cambien(tmp_path):
    # un fichero nuevo que antes faltaba aparece sin que cambie el principal
    esc(tmp_path, "main.tex", "\\input{b}\n")
    assert resumen(ver(tmp_path)) == [("main.tex", 1, "falta", "b")]
    esc(tmp_path, "b.tex", "\\section{B}\n")
    assert resumen(ver(tmp_path)) == [("b.tex", 1, "section", "B")]


def test_la_cache_es_segura_entre_hilos(tmp_path):
    esc(tmp_path, "main.tex", "\\input{b}\n\\input{c}\n")
    esc(tmp_path, "b.tex", "\\section{B}\n")
    esc(tmp_path, "c.tex", "\\section{C}\n")
    malos = []

    def trabaja():
        for _ in range(30):
            if textos(ver(tmp_path)) != ["B", "C"]:
                malos.append(1)
    hilos = [threading.Thread(target=trabaja) for _ in range(8)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert not malos


# ------------------------------------------------------------ HTTP
@pytest.fixture
def web(tmp_path, monkeypatch):
    srv = server.Servidor(("127.0.0.1", 0), server.Handler)
    puerto = srv.server_address[1]
    proy = tmp_path / "proyecto"
    esc(proy, "main.tex", "\\chapter{A}\n\\input{capitulos/b}\n")
    esc(proy, "capitulos/b.tex", "\\section{B}\\label{sec:b}\n")
    for k, v in {"PORT": puerto, "ROOT": proy, "PRINCIPAL": "main.tex", "ABIERTO": True}.items():
        monkeypatch.setattr(server, k, v)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    buenas = {"X-Token": server.TOKEN, "X-Proyecto": server.ident(proy)}

    def pedir(ruta="/api/esquema_proyecto", metodo="GET", **cab):
        c = http.client.HTTPConnection("127.0.0.1", puerto, timeout=30)
        cabs = {k: v for k, v in {**buenas, **cab}.items() if v is not None}
        c.request(metodo, ruta, None, cabs)
        r = c.getresponse()
        return r.status, r.read().decode("utf-8")
    pedir.proy = proy
    yield pedir
    srv.shutdown()
    srv.server_close()


def test_forma_de_la_respuesta(web):
    code, cuerpo = web()
    r = json.loads(cuerpo)
    assert code == 200
    assert r["principal"] == "main.tex" and r["existe"] is True and r["truncado"] is False
    assert r["items"] == [
        {"fichero": "main.tex", "linea": 1, "nivel": 1, "tipo": "chapter", "texto": "A", "label": ""},
        {"fichero": "capitulos/b.tex", "linea": 1, "nivel": 2, "tipo": "section", "texto": "B", "label": "sec:b"}]


def test_respeta_el_documento_principal(web, monkeypatch):
    esc(web.proy, "otro.tex", "\\chapter{Otro}\n")
    monkeypatch.setattr(server, "PRINCIPAL", "otro.tex")
    r = json.loads(web()[1])
    assert r["principal"] == "otro.tex" and textos(r) == ["Otro"]


def test_sin_principal_responde_200_con_el_aviso(web, monkeypatch):
    monkeypatch.setattr(server, "PRINCIPAL", "no_esta.tex")
    code, cuerpo = web()
    r = json.loads(cuerpo)
    assert code == 200 and r["existe"] is False and r["items"] == [] and "no_esta.tex" in r["error"]


@pytest.mark.parametrize("cab,code", [
    ({"X-Token": None}, 403), ({"X-Token": "malo"}, 403), ({"Origin": "https://malo.example"}, 403),
    ({"Host": "malo.example"}, 403), ({"X-Proyecto": "otro"}, 412), ({"X-Proyecto": None}, 412)])
def test_solo_la_propia_app_lo_consulta(web, cab, code):
    assert web(**cab)[0] == code


def test_es_solo_lectura_get(web):
    assert web(metodo="POST")[0] == 404
