"""Copia de seguridad: completa, en otra carpeta, sin tocar el proyecto y nunca a medias."""
import errno
import json
import msvcrt
import os
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import copia_seguridad  # noqa: E402
import proyectos  # noqa: E402
import server  # noqa: E402
from test_proyectos import DOC, ed  # noqa: E402,F401

CACHES = {"__pycache__", "node_modules", ".pytest_cache"}


def git(r, *a):
    return subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@x", "-c", "core.autocrlf=false", *a], cwd=r,
                          check=True, capture_output=True, encoding="utf-8").stdout


def foto(raiz):
    """{ruta: contenido}; None en las carpetas. Sin build en la raiz ni caches."""
    res = {}
    for x in raiz.rglob("*"):
        p = x.relative_to(raiz)
        if p.parts[0] == "build" or (".git" not in p.parts and CACHES & set(p.parts)):
            continue
        res[p.as_posix()] = x.read_bytes() if x.is_file() else None
    return res


@pytest.fixture
def tesis(tmp_path):
    d = (tmp_path / "mi tesis ñ").resolve()
    for rel, t in {
        "main.tex": DOC, "capítulos/01 introducción.tex": "Añadí\r\n", "figuras/año 1/mapa.png": "\x00\x01",
        "bib/tesis.bib": "@book{a,}\n", ".gitignore": "build/\n__pycache__/\nnode_modules/\n.pytest_cache/\n", ".latexmkrc": "x", ".claude/skills/s.md": "s",
        "main.aux": "aux", "capítulos/build/nota.txt": "n", "build/main.pdf": "pdf", "__pycache__/a.pyc": "c",
        "figuras/node_modules/x.js": "c", ".pytest_cache/v": "c",
    }.items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_bytes(t.encode("utf-8"))
    (d / "tablas/cap01").mkdir(parents=True)
    git(d, "init", "-q")
    git(d, "add", "-A")
    git(d, "commit", "-qm", "Primera versión")
    (d / ".git/__pycache__").mkdir()   # dentro de .git no se quita nada
    (d / ".git/__pycache__/x").write_bytes(b"x")
    return d


@pytest.fixture
def copias(tmp_path):
    d = (tmp_path / "copias").resolve()
    d.mkdir()
    return d


def nombres(ruta):
    with zipfile.ZipFile(ruta) as z:
        return set(z.namelist())


def extraer(r, destino):
    for x in (r["principal"], r["extra"]):
        with zipfile.ZipFile(x["ruta"]) as z:
            z.extractall(destino)
    return destino


def union(origen, enlace):
    subprocess.run(["cmd", "/c", "mklink", "/J", str(enlace), str(origen)], check=True, capture_output=True)


def abrir(pedir, d, copias):
    ident = pedir("POST", "/api/proyecto_abrir", {"ruta": str(d)})[1]["id"]
    assert pedir("POST", "/api/copia_carpeta", {"ruta": str(copias)}, ident)[0] == 200
    return ident


def a_hora_fija(monkeypatch):
    monkeypatch.setattr(copia_seguridad.time, "strftime", lambda formato: "20261216-101010")


# ------------------------------------------------------------ contenido
def test_los_dos_zip_reconstruyen_el_proyecto(tesis, copias, tmp_path):
    antes, estado = foto(tesis), git(tesis, "status", "--porcelain")
    r = copia_seguridad.copiar(tesis, copias)
    assert foto(tesis) == antes
    assert nombres(r["principal"]["ruta"]) == {"main.tex", "capítulos/01 introducción.tex", "figuras/año 1/mapa.png",
                                               "bib/tesis.bib"}
    assert {".gitignore", ".latexmkrc", ".claude/skills/s.md", "main.aux", "capítulos/build/nota.txt", "tablas/cap01/",
            ".git/__pycache__/x"} <= nombres(r["extra"]["ruta"])
    otra = extraer(r, tmp_path / "otra")
    assert foto(otra) == antes and not (otra / "build").exists() and not (otra / "__pycache__").exists()
    assert git(otra, "status", "--porcelain") == estado and "Primera versión" in git(otra, "log", "--format=%s")
    assert r["principal"]["ficheros"] == 4 and r["principal"]["bytes"] == Path(r["principal"]["ruta"]).stat().st_size
    assert r["misma_unidad"] and r["avisos"] == [] and r["enlaces"] == []


def test_nombres_con_fecha_y_hora(tesis, copias):
    r = copia_seguridad.copiar(tesis, copias)
    base = Path(r["principal"]["ruta"]).name.removesuffix(".zip")
    time.strptime(base, "mi tesis ñ_%Y%m%d-%H%M%S")
    assert sorted(x.name for x in copias.iterdir()) == [base + ".zip", base + "_extra.zip"]
    assert Path(r["extra"]["ruta"]).name == base + "_extra.zip"


def test_sin_nada_mas_no_hay_extra(tmp_path, copias):
    d = (tmp_path / "p").resolve()
    (d / "build").mkdir(parents=True)
    (d / "main.tex").write_text(DOC, encoding="utf-8")
    assert copia_seguridad.copiar(d, copias)["extra"] is None
    assert len(list(copias.iterdir())) == 1


def test_registro_ia_y_tools_van_al_extra(tesis, copias, monkeypatch):
    for rel in ("tools/build.py", "registro_ia/nota.md"):
        (tesis / rel).parent.mkdir()
        (tesis / rel).write_text("x", encoding="utf-8")
    monkeypatch.setattr(proyectos, "APP", tesis)
    r = copia_seguridad.copiar(tesis, copias)
    assert {"tools/build.py", "registro_ia/nota.md"} <= nombres(r["extra"]["ruta"]) - nombres(r["principal"]["ruta"])


def test_la_copia_no_tiene_el_limite_de_las_plantillas(tesis, copias, monkeypatch):
    monkeypatch.setattr(proyectos, "MAX_FICHEROS", 2)
    assert copia_seguridad.copiar(tesis, copias)["principal"]["ficheros"] == 4
    with pytest.raises(proyectos.Fallo):
        proyectos.a_copiar(tesis)


def test_no_se_siguen_enlaces(tesis, copias, tmp_path):
    fuera = tmp_path / "fuera"
    fuera.mkdir()
    (fuera / "ajeno.txt").write_text("x", encoding="utf-8")
    union(fuera, tesis / "enlace")
    r = copia_seguridad.copiar(tesis, copias)
    assert r["enlaces"] == ["enlace"]
    assert not any("ajeno" in n for n in nombres(r["principal"]["ruta"]) | nombres(r["extra"]["ruta"]))


# ------------------------------------------------------------ nunca a medias, nunca encima
def test_un_nombre_repetido_lleva_el_mismo_numero_en_los_dos(tesis, copias, monkeypatch):
    a_hora_fija(monkeypatch)
    ajeno = copias / "mi tesis ñ_20261216-101010_extra.zip"   # basta con que exista uno de los dos
    ajeno.write_bytes(b"mia")
    for n in ("_2", "_3"):
        r = copia_seguridad.copiar(tesis, copias)
        base = "mi tesis ñ_20261216-101010" + n
        assert [Path(r[k]["ruta"]).name for k in ("principal", "extra")] == [base + ".zip", base + "_extra.zip"]
    assert ajeno.read_bytes() == b"mia" and len(list(copias.iterdir())) == 5


def test_si_otro_programa_crea_el_nombre_a_la_vez_no_se_pisa(tesis, copias, monkeypatch):
    a_hora_fija(monkeypatch)
    real, ajeno = os.rename, copias / "mi tesis ñ_20261216-101010_extra.zip"

    def rename(a, b):
        if Path(b) == ajeno and not ajeno.exists():
            ajeno.write_bytes(b"mia")
        real(a, b)
    monkeypatch.setattr(copia_seguridad.os, "rename", rename)
    r = copia_seguridad.copiar(tesis, copias)
    assert r["extra"]["ruta"].endswith("_2_extra.zip") and ajeno.read_bytes() == b"mia"
    assert len(list(copias.iterdir())) == 3


def test_un_fichero_ilegible_anula_la_copia(tesis, copias):
    (copias / "anterior.zip").write_bytes(b"x")
    with open(tesis / "main.aux", "r+b") as s:   # va en el segundo ZIP: el primero ya estaba hecho
        msvcrt.locking(s.fileno(), msvcrt.LK_NBLCK, 3)
        try:
            with pytest.raises(proyectos.Fallo, match="No se ha hecho la copia"):
                copia_seguridad.copiar(tesis, copias)
        finally:
            s.seek(0)
            msvcrt.locking(s.fileno(), msvcrt.LK_UNLCK, 3)
    assert [x.name for x in copias.iterdir()] == ["anterior.zip"]


def test_una_carpeta_ilegible_anula_la_copia(tesis, copias, monkeypatch):
    real = os.scandir

    def scandir(p):
        if str(p).endswith("bib"):
            raise PermissionError(13, "Acceso denegado", str(p))
        return real(p)
    monkeypatch.setattr(os, "scandir", scandir)
    with pytest.raises(proyectos.Fallo, match="bib"):
        copia_seguridad.copiar(tesis, copias)
    monkeypatch.undo()
    assert not list(copias.iterdir())


def test_sin_espacio_se_dice_y_no_queda_nada(tesis, copias, monkeypatch):
    def write(self, *a, **k):
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(zipfile.ZipFile, "write", write)
    with pytest.raises(proyectos.Fallo, match="No queda espacio"):
        copia_seguridad.copiar(tesis, copias)
    assert not list(copias.iterdir())


@pytest.mark.parametrize("roto", ["crc", "falta"])
def test_un_zip_mal_escrito_no_se_da_por_bueno(tesis, copias, monkeypatch, roto):
    if roto == "crc":
        monkeypatch.setattr(zipfile.ZipFile, "testzip", lambda self: "main.tex")
    else:
        real = zipfile.ZipFile.write
        monkeypatch.setattr(zipfile.ZipFile, "write", lambda self, ruta, n: None if n == "main.tex" else real(self, ruta, n))
    with pytest.raises(proyectos.Fallo, match="no se ha escrito bien"):
        copia_seguridad.copiar(tesis, copias)
    assert not list(copias.iterdir())


def test_un_fichero_que_cambia_durante_la_copia_la_anula(tesis, copias, monkeypatch):
    real = zipfile.ZipFile.write

    def write(self, ruta, n):
        real(self, ruta, n)
        if n == "main.tex":
            Path(ruta).write_text("otro texto", encoding="utf-8")
    monkeypatch.setattr(zipfile.ZipFile, "write", write)
    with pytest.raises(proyectos.Fallo, match="main.tex ha cambiado"):
        copia_seguridad.copiar(tesis, copias)
    assert not list(copias.iterdir())


def test_un_destino_sin_permiso_de_escritura(tesis, copias):
    quien = os.environ["USERNAME"]
    subprocess.run(["icacls", str(copias), "/deny", f"{quien}:(WD)"], check=True, capture_output=True)
    try:
        with pytest.raises(proyectos.Fallo, match="no tienes permiso"):
            copia_seguridad.copiar(tesis, copias)
    finally:
        subprocess.run(["icacls", str(copias), "/remove:d", quien], check=True, capture_output=True)
    assert not list(copias.iterdir())


# ------------------------------------------------------------ API: destino y bloqueos
def test_destino_por_la_api(ed, tesis, copias, tmp_path):  # noqa: F811
    assert ed("POST", "/api/copia_seguridad", {})[0] == 412   # sin proyecto abierto
    ident = ed("POST", "/api/proyecto_abrir", {"ruta": str(tesis)})[1]["id"]
    c, r = ed("POST", "/api/copia_seguridad", {}, ident)
    assert c == 409 and r["elegir_carpeta"]
    union(tesis / "bib", tmp_path / "alias")
    for mala in (tesis, tesis / "bib", str(tesis).upper(), tmp_path / "alias", tmp_path / "no existe", tesis / "main.tex",
                 "relativa", None):
        c, r = ed("POST", "/api/copia_carpeta", {"ruta": mala and str(mala)}, ident)
        assert c == 409 and r["elegir_carpeta"], mala
    assert not (tmp_path / "no existe").exists() and "carpeta_copias" not in server.leer_config()
    assert ed("POST", "/api/copia_carpeta", {"ruta": str(copias)}, ident)[0] == 200
    c, r = ed("POST", "/api/copia_seguridad", {}, ident)
    assert c == 200 and Path(r["principal"]["ruta"]).parent == copias
    assert json.loads(server.CONFIG.read_text(encoding="utf-8"))["carpeta_copias"] == str(copias)


def test_si_la_carpeta_desaparece_no_se_crea_ni_se_usa_otra(ed, tesis, copias):  # noqa: F811
    ident = abrir(ed, tesis, copias)
    copias.rmdir()
    c, r = ed("POST", "/api/copia_seguridad", {}, ident)
    assert c == 409 and r["elegir_carpeta"] and str(copias) in r["error"] and not copias.exists()


def test_durante_la_copia_no_se_guarda_ni_compila_ni_se_hace_otra(ed, tesis, copias, monkeypatch):  # noqa: F811
    ident = abrir(ed, tesis, copias)
    h = ed("GET", "/api/file?path=main.tex", proyecto=ident)[1]["hash"]
    dentro, seguir, real = threading.Event(), threading.Event(), copia_seguridad.copiar

    def lenta(*a):
        dentro.set()
        assert seguir.wait(15)
        return real(*a)
    monkeypatch.setattr(copia_seguridad, "copiar", lenta)
    res = {}

    def lanzar(n, *a):
        t = threading.Thread(target=lambda: res.__setitem__(n, ed(*a)))
        t.start()
        return t
    hilos = [lanzar("copia", "POST", "/api/copia_seguridad", {}, ident)]
    assert dentro.wait(10)
    try:
        for ruta in ("/api/copia_seguridad", "/api/build"):
            c, r = ed("POST", ruta, {}, ident)
            assert c == 409 and "copia de seguridad" in r["error"]
        hilos.append(lanzar("guardar", "POST", "/api/file", {"path": "main.tex", "text": DOC + "x\n", "base_hash": h}, ident))
        hilos.append(lanzar("commit", "POST", "/api/git_commit", {"mensaje": "m", "rutas": ["no.tex"]}, ident))
        time.sleep(0.5)
        assert not {"guardar", "commit"} & set(res) and (tesis / "main.tex").read_text(encoding="utf-8") == DOC
    finally:
        seguir.set()
        for t in hilos:
            t.join(20)
    assert res["copia"][0] == 200 and res["guardar"][0] == 200 and res["commit"][0] == 409
    with zipfile.ZipFile(res["copia"][1]["principal"]["ruta"]) as z:
        assert z.read("main.tex") == DOC.encode()
    assert ed("POST", "/api/copia_seguridad", {}, ident)[0] == 200   # los bloqueos quedan libres


def test_no_se_copia_durante_una_compilacion(ed, tesis, copias):  # noqa: F811
    ident = abrir(ed, tesis, copias)
    with server.BUILD_LOCK:
        c, r = ed("POST", "/api/copia_seguridad", {}, ident)
    assert c == 409 and "compilación" in r["error"] and not list(copias.iterdir())


def test_un_fallo_libera_los_bloqueos(ed, tesis, copias, monkeypatch):  # noqa: F811
    ident = abrir(ed, tesis, copias)
    with monkeypatch.context() as m:
        m.setattr(zipfile.ZipFile, "testzip", lambda self: "x")
        assert ed("POST", "/api/copia_seguridad", {}, ident)[0] == 500
    assert ed("POST", "/api/copia_seguridad", {}, ident)[0] == 200
