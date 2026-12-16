"""Proyectos y plantillas: abrir, crear, y que nada se escriba ni se borre donde no toca."""
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build  # noqa: E402
import check_refs  # noqa: E402
import proyectos  # noqa: E402
import server  # noqa: E402

DOC = "\\documentclass{article}\n\\begin{document}\nHola\n\\end{document}\n"


@pytest.fixture
def ed(tmp_path, monkeypatch):
    for k, v in (("ROOT", server.APP), ("PRINCIPAL", "main.tex"), ("ABIERTO", False), ("PORT", 0),
                 ("CONFIG", tmp_path / "config.json"), ("RESPALDOS", tmp_path / "respaldos")):
        monkeypatch.setattr(server, k, v)
    monkeypatch.setattr(proyectos, "DESTINO", tmp_path / "proyectos")
    srv = server.Servidor(("127.0.0.1", 0), server.Handler)
    server.PORT = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def pedir(metodo, ruta, cuerpo=None, proyecto=""):
        r = urllib.request.Request(f"http://127.0.0.1:{server.PORT}{ruta}", method=metodo,
                                   data=None if cuerpo is None else json.dumps(cuerpo).encode(),
                                   headers={"X-Token": server.TOKEN, "X-Proyecto": proyecto})
        try:
            with urllib.request.urlopen(r, timeout=20) as x:
                return x.status, json.loads(x.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())
    yield pedir
    srv.shutdown()
    srv.server_close()


def carpeta(base, nombre, **ficheros):
    d = base / nombre
    d.mkdir()
    for n, t in (ficheros or {"main": DOC}).items():
        (d / (n + ".tex")).write_text(t, encoding="utf-8")
    return d.resolve()


def test_sin_proyecto_no_se_puede_leer_ni_escribir(ed):
    assert ed("GET", "/api/inicio")[1]["actual"] is None
    assert ed("GET", "/api/tree")[0] == 412
    assert ed("POST", "/api/file", {"path": "main.tex", "text": "x", "force": True})[0] == 412


def test_una_pestana_antigua_no_escribe_en_el_proyecto_nuevo(ed, tmp_path):
    a, b = carpeta(tmp_path, "a"), carpeta(tmp_path, "b")
    ida = ed("POST", "/api/proyecto_abrir", {"ruta": str(a)})[1]["id"]
    idb = ed("POST", "/api/proyecto_abrir", {"ruta": str(b)})[1]["id"]
    cod, r = ed("POST", "/api/file", {"path": "main.tex", "text": "de A", "force": True}, ida)
    assert cod == 412 and r["otro_proyecto"]
    assert (b / "main.tex").read_text(encoding="utf-8") == DOC
    assert ed("POST", "/api/file", {"path": "main.tex", "text": "de B", "force": True}, idb)[0] == 200
    assert (b / "main.tex").read_text(encoding="utf-8") == "de B"
    assert [r["nombre"] for r in ed("GET", "/api/inicio")[1]["recientes"]][:2] == ["b", "a"]


def test_no_se_cambia_de_proyecto_durante_una_compilacion(ed, tmp_path):
    a, b = carpeta(tmp_path, "a"), carpeta(tmp_path, "b")
    ed("POST", "/api/proyecto_abrir", {"ruta": str(a)})
    with server.BUILD_LOCK:
        assert ed("POST", "/api/proyecto_abrir", {"ruta": str(b)})[0] == 409
    assert server.ROOT == a


def test_documento_principal(ed, tmp_path):
    assert ed("POST", "/api/proyecto_abrir", {"ruta": str(carpeta(tmp_path, "nada", notas="hola"))})[0] == 400
    assert ed("POST", "/api/proyecto_abrir", {"ruta": "relativa"})[0] == 400
    d = carpeta(tmp_path, "varios", uno=DOC, dos=DOC, tres="% \\documentclass{article}")
    cod, r = ed("POST", "/api/proyecto_abrir", {"ruta": str(d)})
    assert cod == 409 and r["elegir_principal"] == ["dos.tex", "uno.tex"]
    assert ed("POST", "/api/proyecto_abrir", {"ruta": str(d), "principal": "uno.tex"})[0] == 200
    assert server.PRINCIPAL == "uno.tex"
    assert ed("POST", "/api/proyecto_abrir", {"ruta": str(d)})[0] == 200   # lo recuerda
    assert server.PRINCIPAL == "uno.tex"


def test_crear_con_la_plantilla_basica(ed, tmp_path):
    cod, r = ed("POST", "/api/proyecto_nuevo", {"nombre": "Artículo 1", "plantilla": "basico"})
    d = tmp_path / "proyectos" / "Artículo 1"
    assert cod == 200 and (d / "main.tex").is_file() and (d / "bib/referencias.bib").is_file()
    arbol = ed("GET", "/api/tree", proyecto=r["id"])[1]
    assert [f["path"] for f in arbol["files"]] == ["main.tex", "bib/referencias.bib"] and not arbol["tesis"]
    assert ed("GET", "/api/completions", proyecto=r["id"])[1]["cites"] == ["ejemplo2024"]
    assert ed("GET", "/api/git_cambios", proyecto=r["id"])[1]["sin_git"]
    (d / "main.tex").write_text("mío", encoding="utf-8")
    assert ed("POST", "/api/proyecto_nuevo", {"nombre": "Artículo 1", "plantilla": "basico"})[0] == 400
    assert (d / "main.tex").read_text(encoding="utf-8") == "mío"
    assert [x.name for x in (tmp_path / "proyectos").iterdir()] == ["Artículo 1"]


@pytest.mark.parametrize("nombre", ["", "..", "a/b", "a\\b", "C:x", "con", "nul.txt", "fin.", " ", "x" * 61, None])
def test_nombres_no_validos(ed, tmp_path, nombre):
    assert ed("POST", "/api/proyecto_nuevo", {"nombre": nombre, "plantilla": "basico"})[0] == 400
    assert not (tmp_path / "proyectos").exists()


def test_plantilla_propia(ed, tmp_path):
    d = carpeta(tmp_path, "revista", main=DOC)
    for rel in ("build/main.pdf", ".git/config", "main.aux", "estilo/revista.cls", "logo.png"):
        (d / rel).parent.mkdir(exist_ok=True)
        (d / rel).write_text("x", encoding="utf-8")
    antes = sorted(p.relative_to(d).as_posix() for p in d.rglob("*"))
    r = ed("POST", "/api/plantilla", {"accion": "anadir", "ruta": str(d)})[1]
    assert [(p["nombre"], p["predeterminada"]) for p in r["plantillas"]] == [("Documento básico", False), ("revista", True)]
    assert ed("POST", "/api/proyecto_nuevo", {"nombre": "n", "plantilla": str(d)})[0] == 200
    n = tmp_path / "proyectos" / "n"
    assert sorted(p.relative_to(n).as_posix() for p in n.rglob("*") if p.is_file()) == [
        ".gitignore", "estilo/revista.cls", "logo.png", "main.tex"]
    assert sorted(p.relative_to(d).as_posix() for p in d.rglob("*")) == antes
    r = ed("POST", "/api/plantilla", {"accion": "quitar", "id": str(d)})[1]
    assert [p["predeterminada"] for p in r["plantillas"]] == [True] and (d / "main.tex").is_file()


@pytest.mark.skipif(not (proyectos.APP / "capitulos").is_dir(), reason="solo con la app dentro de la tesis")
def test_la_tesis_como_plantilla_no_arrastra_la_app():
    rel = {p.parts[0] for p in proyectos.a_copiar(proyectos.APP)}
    assert "main.tex" in rel and not rel & {"tools", "registro_ia", "build", ".git", ".claude"}


def test_limpiar_respeta_lo_ajeno(tmp_path, monkeypatch):
    b = tmp_path / "build"
    (b / "cap").mkdir(parents=True)
    for n in ("main.aux", "main.bbl", "cap/x.aux", "datos.csv", "cap/informe.pdf"):
        (b / n).write_text("x", encoding="utf-8")
    monkeypatch.setattr(build, "BUILD", b)
    build.borrar_auxiliares()
    assert sorted(p.relative_to(b).as_posix() for p in b.rglob("*") if p.is_file()) == ["cap/informe.pdf", "datos.csv"]


def test_motor_y_documento_principal(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "ROOT", tmp_path)
    monkeypatch.setattr(build, "PRINCIPAL", "mi articulo.tex")
    (tmp_path / "mi articulo.tex").write_text("% !TEX program = pdflatex\n" + DOC, encoding="utf-8")
    assert build.motor() == "pdflatex" and build.entrada_tex() == "\\input{mi articulo.tex}"
    (tmp_path / "mi articulo.tex").write_text(DOC, encoding="utf-8")
    assert build.motor() == "lualatex"


def test_referencias_de_otro_proyecto(tmp_path, monkeypatch):
    monkeypatch.setattr(check_refs, "ROOT", tmp_path.resolve())
    (tmp_path / "refs.bib").write_text("@book{a,\n}\n", encoding="utf-8")
    m = tmp_path.resolve() / "main.tex"
    m.write_text("\\bibliography{refs}\\cite{a}\\cite{b}", encoding="utf-8")
    assert [p["mensaje"] for p in check_refs.check(m, check_refs.bibliografias(m))] == ["cita 'b' no esta en refs.bib"]
