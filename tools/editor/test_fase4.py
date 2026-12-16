"""Historial, capitulos, ZIP, citas y los fallos M4, M8, M9, M10, B1 y B6 de la auditoria."""
import io
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import historial  # noqa: E402
import proyectos  # noqa: E402
import server  # noqa: E402

CAP = "capitulos/01_uno.tex"
PRINCIPAL = ("\\documentclass{book}\r\n%\\includeonly{capitulos/01_uno,capitulos/02_dos}\r\n\\begin{document}\r\n"
             "\\include{capitulos/01_uno}\r\n\\include{capitulos/02_dos}\r\n\\printbibliography\r\n\\appendix\r\n\\end{document}\r\n")


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    r = (tmp_path / "t").resolve()
    (r / "capitulos").mkdir(parents=True)
    (r / CAP).write_bytes(b"\\chapter{Uno}\\label{ch:uno}\n")
    (r / "capitulos/02_dos.tex").write_bytes(b"\\input{capitulos/01_uno.tex}\n")
    (r / "main.tex").write_bytes(PRINCIPAL.encode())
    monkeypatch.setattr(server, "ROOT", r)
    monkeypatch.setattr(server, "RESPALDOS", tmp_path / "resp")
    return r


def guardar(texto, p=CAP):
    h = server.api_file_get({"path": [p]})["hash"]
    return server.api_file_post({"path": p, "text": texto, "base_hash": h})[0]


def git(r, *a):
    subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@x", *a], cwd=r, check=True, capture_output=True)


def entradas(p=CAP):
    return server.api_historial({"path": [p]})["entradas"]


def error(f, *a):
    with pytest.raises(server.ApiError) as e:
        f(*a)
    return e.value


# ------------------------------------------------------------ historial
def test_copias_automaticas_espaciadas(tmp_path):
    t0 = time.mktime((2026, 12, 1, 10, 0, 0, 0, 0, -1))
    assert historial.copiar(tmp_path, "a/b.tex", b"1", ahora=t0)
    assert not historial.copiar(tmp_path, "a/b.tex", b"2", ahora=t0 + 60)
    assert historial.copiar(tmp_path, "a/b.tex", b"2", ahora=t0 + 60, forzar=True)
    assert not historial.copiar(tmp_path, "a/b.tex", b"2", ahora=t0 + 9999)   # igual que la ultima
    assert [c.read_bytes() for c in historial.copias(tmp_path, "a/b.tex")] == [b"1", b"2"]


def test_poda_conserva_una_por_dia(tmp_path, monkeypatch):
    monkeypatch.setattr(historial, "RECIENTES", 2)
    t0 = time.mktime((2026, 12, 1, 10, 0, 0, 0, 0, -1))
    for n, t in enumerate((0, 3600, 7200, 86400, 90000, 93600)):
        historial.copiar(tmp_path, "x", b"%d" % n, ahora=t0 + t)
    assert [c.read_bytes() for c in historial.copias(tmp_path, "x")] == [b"2", b"3", b"4", b"5"]


def test_guardar_deja_version_anterior_y_se_compara(raiz):
    assert guardar("Hola mundo feliz\n") == 200
    e = entradas()
    assert [x["tipo"] for x in e] == ["copia"]
    v = server.api_historial_ver({"path": [CAP], "id": [e[0]["id"]]})
    assert v["texto"] == "\\chapter{Uno}\\label{ch:uno}\n"
    assert [f[0] for f in v["filas"]] == ["@", "-", "+", " "]


def test_diferencias_por_palabras():
    filas, _ = historial.comparar("el agua sube", "el agua baja")
    assert filas[1:] == [["-", [["el agua ", 0], ["sube", 1]]], ["+", [["el agua ", 0], ["baja", 1]]]]


def test_versiones_de_git_siguen_al_renombrado(raiz):
    git(raiz, "init", "-q")
    (raiz / CAP).write_bytes("uno\r\naño\r\n".encode())
    git(raiz, "add", "-A")
    git(raiz, "commit", "-qm", "Primera versión")
    r = server.api_renombrar({"path": CAP, "nuevo": "01_otro"})
    git(raiz, "add", "-A")
    git(raiz, "commit", "-qm", "Renombrado")
    e = [x for x in entradas(r["path"]) if x["tipo"] == "version"]
    assert [x["texto"] for x in e] == ["Renombrado", "Primera versión"]
    assert server.api_historial_ver({"path": [r["path"]], "id": [e[1]["id"]]})["texto"] == "uno\naño\n"


def test_version_inexistente(raiz):
    for i in ("", "../../x", "f" * 40, "--output=x"):
        assert error(server.api_historial_ver, {"path": [CAP], "id": [i]}).code == 404


# ------------------------------------------------------------ capitulos
def test_capitulo_nuevo(raiz):
    r = server.api_fichero_nuevo({"titulo": "Costes & daños en la ría"})
    assert r["path"] == "capitulos/03_costes_danos_en_la_ria.tex"
    assert (raiz / r["path"]).read_text(encoding="utf-8") == "\\chapter{Costes \\& daños en la ría}\\label{ch:costes_danos_en_la_ria}\n\n"
    assert (raiz / "main.tex").read_bytes().decode() == PRINCIPAL.replace(
        "\\include{capitulos/02_dos}\r\n", "\\include{capitulos/02_dos}\r\n\\include{capitulos/03_costes_danos_en_la_ria}\r\n")
    assert len(entradas("main.tex")) == 1   # copia previa del principal


def test_apendice_nuevo_y_etiqueta_repetida(raiz):
    assert server.api_fichero_nuevo({"titulo": "Uno", "apendice": True})["path"] == "apendices/A_uno.tex"
    assert b"\\appendix\r\n\\include{apendices/A_uno}\r\n" in (raiz / "main.tex").read_bytes()
    r = server.api_fichero_nuevo({"titulo": "Uno"})
    assert "\\label{ch:uno_2}" in (raiz / r["path"]).read_text(encoding="utf-8")


@pytest.mark.parametrize("t", ["", None, "a{b", "x" * 201])
def test_titulo_no_valido(raiz, t):
    assert error(server.api_fichero_nuevo, {"titulo": t}).code == 400
    assert (raiz / "main.tex").read_bytes() == PRINCIPAL.encode()


def test_si_falla_el_principal_no_queda_el_capitulo(raiz, monkeypatch):
    def falla(*a):
        raise PermissionError("bloqueado")
    monkeypatch.setattr(server, "write_atomic", falla)
    assert error(server.api_fichero_nuevo, {"titulo": "Tres"}).code == 500
    assert len(list((raiz / "capitulos").iterdir())) == 2


def test_renombrar_actualiza_las_inclusiones(raiz):
    guardar("cambio\n")
    r = server.api_renombrar({"path": CAP, "nuevo": "01_intro"})
    assert r["path"] == "capitulos/01_intro.tex" and not (raiz / CAP).exists()
    assert (raiz / "main.tex").read_bytes().decode() == PRINCIPAL.replace("01_uno", "01_intro")
    assert (raiz / "capitulos/02_dos.tex").read_bytes() == b"\\input{capitulos/01_intro.tex}\n"
    assert len(entradas(r["path"])) == 1   # las copias le siguen


def test_renombrar_no_pisa_ni_sale_de_la_carpeta(raiz):
    for n in ("02_dos", "../x", "a/b", "", "01_uno", None):
        assert error(server.api_renombrar, {"path": CAP, "nuevo": n}).code == 400
    assert error(server.api_renombrar, {"path": "main.tex", "nuevo": "x"}).code == 400
    assert (raiz / CAP).is_file() and (raiz / "main.tex").read_bytes() == PRINCIPAL.encode()


def test_renombrar_se_deshace_si_falla(raiz, monkeypatch):
    real, n = server.write_atomic, []

    def falla_la_segunda(f, data):
        n.append(f)
        if len(n) == 2:
            raise PermissionError("bloqueado")
        real(f, data)
    monkeypatch.setattr(server, "write_atomic", falla_la_segunda)
    assert error(server.api_renombrar, {"path": CAP, "nuevo": "01_intro"}).code == 500
    assert (raiz / CAP).is_file() and (raiz / "main.tex").read_bytes() == PRINCIPAL.encode()
    assert (raiz / "capitulos/02_dos.tex").read_bytes() == b"\\input{capitulos/01_uno.tex}\n"


def test_fichero_nuevo_en_otro_proyecto(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "ROOT", tmp_path.resolve())
    (tmp_path / "main.tex").write_bytes(b"\\begin{document}\n\\bibliography{r}\n\\end{document}\n")
    assert server.api_fichero_nuevo({"ruta": "secciones/metodo", "incluir": True})["path"] == "secciones/metodo.tex"
    assert (tmp_path / "main.tex").read_bytes() == b"\\begin{document}\n\\input{secciones/metodo}\n\\bibliography{r}\n\\end{document}\n"
    for r in ("../x", "build/x", ".git/x", "a//b", "main"):
        assert error(server.api_fichero_nuevo, {"ruta": r}).code == 400


# ------------------------------------------------------------ ZIP y citas
def test_zip(raiz):
    (raiz / "build").mkdir()
    (raiz / "build/main.pdf").write_bytes(b"x")
    (raiz / ".gitignore").write_bytes(b"build/\n")
    (raiz / "figuras").mkdir()
    (raiz / "figuras/año 1.png").write_bytes(b"x")
    datos, avisos = server.zip_proyecto()
    z = zipfile.ZipFile(io.BytesIO(datos))
    assert sorted(z.namelist()) == ["capitulos/01_uno.tex", "capitulos/02_dos.tex", "figuras/año 1.png", "main.tex"]
    assert z.read("main.tex") == PRINCIPAL.encode() and avisos == []


@pytest.mark.parametrize("limite, valor, texto, mayor", [
    ("OVERLEAF_FICHEROS", 2, "3 ficheros", "foto.png"), ("OVERLEAF_SUBIDA", 150, "El ZIP ocupa", "foto.png"),
    ("OVERLEAF_SUBIDA", 1500, "por fichero. Lo superan: 1", "foto.png"), ("OVERLEAF_TEXTO", 250, "texto editable. Lo superan: 1", "b.bib"),
    ("OVERLEAF_TEXTO_TOTAL", 350, "suman", "b.bib")])
def test_cada_limite_de_overleaf_se_avisa(monkeypatch, limite, valor, texto, mayor):
    tamanos = [("main.tex", 100), ("b.bib", 300), ("foto.png", 2000)]
    assert proyectos.avisos_overleaf(tamanos, 200) == []
    monkeypatch.setattr(proyectos, limite, valor)
    a = [x for x in proyectos.avisos_overleaf(tamanos, 200) if texto in x["texto"]]
    assert len(a) == 1 and a[0]["ficheros"][0]["ruta"] == mayor


def test_los_limites_de_overleaf_son_los_publicados():
    mb = 1024 * 1024
    assert (proyectos.OVERLEAF_FICHEROS, proyectos.OVERLEAF_SUBIDA, proyectos.OVERLEAF_TEXTO, proyectos.OVERLEAF_TEXTO_TOTAL) \
        == (2000, 50 * mb, 2 * mb, 7 * mb)


def test_describir_citas():
    t = ('@article{a1,\n author = {Garc{\\\'i}a, Ana and Luis P{\\\'e}rez}, title={{El} mar, hoy}, year=2020}\n'
         '@book{b2, title="Olas", author="Uno, A. and Dos, B. and Tres, C.", date={2021-03}}\n@misc{c3, note={x}}\n')
    d = server.describir_citas(t)
    assert d["a1"].endswith("(2020). El mar, hoy") and " y P" in d["a1"]
    assert d["b2"] == "Uno et al. (2021). Olas" and d["c3"] == ""


# ------------------------------------------------------------ fallos de la auditoria
def test_m4_figura_fallida_no_pisa_la_anterior(raiz, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "leer_config", lambda: {"python_figuras": sys.executable})
    s = tmp_path / "fig.py"
    b = {"script": str(s), "capitulo": "01", "nombre": "m"}
    s.write_text("import sys; open(sys.argv[1], 'w').write('buena')", encoding="utf-8")
    server.api_figure(b)
    f = raiz / "figuras/cap01/m.pdf"
    e = error(server.api_figure, b)
    assert e.code == 409 and e.extra["existe"]
    s.write_text("import sys; open(sys.argv[1], 'w').write('mala'); sys.exit(3)", encoding="utf-8")
    assert "código 3" in error(server.api_figure, {**b, "sobrescribir": True}).msg
    assert f.read_text(encoding="utf-8") == "buena"


def test_m8_regex_costosa_se_corta(raiz, monkeypatch):
    (raiz / CAP).write_text("a" * 60 + "!\nhola\n", encoding="utf-8")
    assert [r["linea"] for r in server.api_search({"q": ["^ho.a$"], "re": ["1"]})] == [2]
    t = time.time()
    assert "tarda demasiado" in error(server.api_search, {"q": ["(a+)+$"], "re": ["1"]}).msg
    assert time.time() - t < 8


def test_m9_csv_de_excel(raiz, tmp_path):
    c = tmp_path / "d.csv"
    c.write_bytes("Daño;Año\nAlto;2020\n".encode("cp1252"))
    r = server.api_table({"origen": str(c), "capitulo": "01", "nombre": "d"})
    assert "Daño & Año" in (raiz / r["fichero"]).read_text(encoding="utf-8")
    p = server.plantillas_recurso(r["fichero"])
    assert p["insertar"] and p["entorno"] is None   # M10: ya trae su propio table


def test_b1_git_protegido(raiz):
    (raiz / ".git").mkdir()
    (raiz / ".git/config").write_text("x", encoding="utf-8")
    for p in (".git/config", ".git./config", ".git /config", ".GIT/config", "GIT~1/config", "main.tex:x"):
        e = error(server.api_file_get, {"path": [p]})
        assert e.code == 400 or p == "GIT~1/config"   # 404 si el disco no crea nombres cortos


@pytest.mark.parametrize("antes, texto, despues", [
    (b"a\r\nb\nc\r\n", "a\nb\nX\nc\n", b"a\r\nb\nX\r\nc\r\n"),
    (b"a\r\nb\nc\n", "a\nb\n", b"a\r\nb\n"),
    (b"a\r\nb\nc", "a", b"a"),
    (b"\xef\xbb\xbfa\n", "b\n", b"\xef\xbb\xbfb\n"),
    (b"a\r\nb\r\n", "a\nc\n", b"a\r\nc\r\n"),
    (b"a\nb\n", "", b""),
])
def test_b6_finales_de_linea_y_bom(raiz, antes, texto, despues):
    (raiz / CAP).write_bytes(antes)
    assert guardar(texto) == 200
    assert (raiz / CAP).read_bytes() == despues
