"""Pruebas contra la perdida de datos: guardado, codificacion, capitulo suelto y versiones."""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build  # noqa: E402
import server  # noqa: E402

CAP = "capitulos/01.tex"


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    (tmp_path / "capitulos").mkdir()
    (tmp_path / CAP).write_bytes(b"uno\n")
    monkeypatch.setattr(server, "ROOT", tmp_path)
    monkeypatch.setattr(server, "RESPALDOS", tmp_path / "resp")
    return tmp_path


def abrir(p=CAP):
    return server.api_file_get({"path": [p]})


def copias(raiz):
    d = raiz / "resp"
    return [f.read_bytes() for f in sorted(d.iterdir()) if f.name != ".gitignore"] if d.is_dir() else []


# ------------------------------------------------------------ guardado y conflictos
def test_guardado_normal(raiz):
    code, r = server.api_file_post({"path": CAP, "text": "dos\n", "base_hash": abrir()["hash"]})
    assert code == 200 and (raiz / CAP).read_bytes() == b"dos\n"
    assert r["hash"] == abrir()["hash"] and copias(raiz) == []


def test_conflicto_no_escribe_y_muestra_diferencias(raiz):
    h = abrir()["hash"]
    (raiz / CAP).write_bytes(b"externo\n")
    code, r = server.api_file_post({"path": CAP, "text": "mio\n", "base_hash": h})
    assert code == 409 and r["conflict"] and "-externo" in r["diff"] and "+mio" in r["diff"]
    assert (raiz / CAP).read_bytes() == b"externo\n"


def test_sobrescribir_deja_copia_de_lo_que_habia(raiz):
    h = abrir()["hash"]
    (raiz / CAP).write_bytes(b"externo\n")
    code, _ = server.api_file_post({"path": CAP, "text": "mio\n", "base_hash": h, "force": True})
    assert code == 200 and (raiz / CAP).read_bytes() == b"mio\n"
    assert copias(raiz) == [b"externo\n"]


def test_mismo_contenido_no_es_conflicto(raiz):
    code, _ = server.api_file_post({"path": CAP, "text": "uno\n", "base_hash": "otro"})
    assert code == 200


def test_fichero_borrado_fuera_no_resucita_solo(raiz):
    h = abrir()["hash"]
    (raiz / CAP).unlink()
    code, r = server.api_file_post({"path": CAP, "text": "mio\n", "base_hash": h})
    assert code == 409 and r["borrado"] and not (raiz / CAP).exists()
    code, _ = server.api_file_post({"path": CAP, "text": "mio\n", "base_hash": h, "force": True})
    assert code == 200 and (raiz / CAP).read_bytes() == b"mio\n"


def test_respaldo_del_texto_descartado(raiz):
    server.api_respaldo({"path": CAP, "text": "año\n"})
    assert copias(raiz) == ["año\n".encode("utf-8")]
    assert (raiz / "resp" / ".gitignore").read_text() == "*\n"


def test_respaldos_se_podan(raiz, monkeypatch):
    monkeypatch.setattr(server, "MAX_RESPALDOS", 3)
    for i in range(6):
        server.respaldar(CAP, b"%d" % i)
    assert copias(raiz) == [b"3", b"4", b"5"]


# ------------------------------------------------------------ codificacion
def test_no_utf8_solo_lectura_hasta_convertir(raiz):
    orig = "año\r\n".encode("cp1252")
    (raiz / CAP).write_bytes(orig)
    f = abrir()
    assert f["utf8"] is False and f["text"] == "año\n"
    cuerpo = {"path": CAP, "text": f["text"], "base_hash": f["hash"]}
    with pytest.raises(server.ApiError) as e:
        server.api_file_post(cuerpo)
    assert e.value.code == 415 and (raiz / CAP).read_bytes() == orig
    code, _ = server.api_file_post({**cuerpo, "convertir": True})
    assert code == 200 and (raiz / CAP).read_bytes() == "año\r\n".encode("utf-8")
    assert copias(raiz) == [orig]


def test_conserva_crlf(raiz):
    (raiz / CAP).write_bytes(b"a\r\nb\r\n")
    f = abrir()
    server.api_file_post({"path": CAP, "text": f["text"] + "c\n", "base_hash": f["hash"]})
    assert (raiz / CAP).read_bytes() == b"a\r\nb\r\nc\r\n"


# ------------------------------------------------------------ capitulo suelto
def test_compilar_capitulo_no_toca_main(raiz, monkeypatch):
    main = raiz / "main.tex"
    main.write_bytes(b"\\begin{document}\r\n\\end{document}\r\n")
    visto = {}

    def falso(script, *args, **_):
        visto.update(args=args, main=main.read_bytes())
        (raiz / "build").mkdir(exist_ok=True)
        (raiz / "build" / "status.json").write_text('{"ok": true}', encoding="utf-8")
        return 0, "", ""
    monkeypatch.setattr(server, "py_tool", falso)
    antes = main.read_bytes()
    r = server.api_build({"only": "capitulos/01"})
    assert r["ok"] and r["solo"] == "capitulos/01"
    assert visto["args"] == ("--json", "--only", "capitulos/01")
    assert visto["main"] == antes == main.read_bytes()


def test_entrada_tex():
    assert build.entrada_tex() == "main.tex"
    assert build.entrada_tex("capitulos/02_x") == "\\includeonly{capitulos/02_x}\\input{main.tex}"
    for malo in ("a}b", "../x", "a b", "a\\b"):
        with pytest.raises(ValueError):
            build.entrada_tex(malo)


# ------------------------------------------------------------ versiones
def git(raiz, *a):
    r = subprocess.run(["git", *a], cwd=raiz, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return r.stdout


@pytest.fixture
def repo(raiz):
    git(raiz, "init", "-q")
    for k, v in (("user.name", "Prueba"), ("user.email", "prueba@example.invalid"),
                 ("core.autocrlf", "false"), ("commit.gpgsign", "false")):
        git(raiz, "config", k, v)
    (raiz / "tools").mkdir()
    (raiz / "tools" / "viejo.py").write_text("x\n")
    (raiz / "tools" / "app.py").write_text("x\n")
    git(raiz, "add", "-A")
    git(raiz, "commit", "-qm", "base")
    return raiz


def test_version_solo_incluye_lo_elegido(repo):
    (repo / CAP).write_bytes(b"cambio\n")
    (repo / "capitulos" / "02 año [x].tex").write_bytes(b"nuevo\n")
    (repo / "tools" / "app.py").write_text("y\n")
    git(repo, "rm", "-q", "tools/viejo.py")          # borrado ya preparado por otra via
    c = {x["ruta"]: x for x in server.api_git_cambios()["cambios"]}
    assert c[CAP]["tesis"] and not c["tools/app.py"]["tesis"]
    assert c["tools/viejo.py"]["estado"] == "borrado"
    r = server.api_git_commit({"mensaje": "v1", "rutas": [CAP, "capitulos/02 año [x].tex"]})
    assert r["ok"], r["salida"]
    dentro = git(repo, "show", "--name-only", "--format=", "-z", "HEAD").strip("\0\n").split("\0")
    assert sorted(dentro) == [CAP, "capitulos/02 año [x].tex"]
    assert git(repo, "status", "--porcelain").splitlines() == ["D  tools/viejo.py", " M tools/app.py"] \
        or sorted(git(repo, "status", "--porcelain").splitlines()) == [" M tools/app.py", "D  tools/viejo.py"]


def test_version_de_un_borrado_preparado(repo):
    git(repo, "rm", "-q", "tools/viejo.py")
    assert server.api_git_commit({"mensaje": "quitar", "rutas": ["tools/viejo.py"]})["ok"]
    assert git(repo, "status", "--porcelain") == ""


def test_version_fallida_no_deja_rastro(repo):
    (repo / "nuevo.tex").write_bytes(b"x\n")
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_bytes(b"#!/bin/sh\nexit 1\n")
    assert not server.api_git_commit({"mensaje": "v", "rutas": ["nuevo.tex"]})["ok"]
    assert git(repo, "status", "--porcelain") == "?? nuevo.tex\n"


def test_version_rechaza_rutas_vacias_o_ajenas(repo):
    for rutas, code in ((None, 400), ([], 400), (["no_cambiado.tex"], 409)):
        with pytest.raises(server.ApiError) as e:
            server.api_git_commit({"mensaje": "v", "rutas": rutas})
        assert e.value.code == code


@pytest.mark.skipif(not (server.APP / "capitulos").is_dir(), reason="solo con la app dentro de la tesis")
def test_leer_estado_git_renombrado():
    r = server.leer_estado_git("R  bib/b.bib\0bib/a.bib\0?? x.txt\0")
    assert r[0] == {"ruta": "bib/b.bib", "tesis": True, "origen": "bib/a.bib",
                    "estado": "renombrado", "sin_seguimiento": False}
    assert r[1]["estado"] == "nuevo" and not r[1]["tesis"]
