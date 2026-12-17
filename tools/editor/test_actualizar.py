"""Actualizar la aplicación: repositorios git reales en carpetas temporales, sin red."""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import actualizar  # noqa: E402
import server  # noqa: E402
from test_proyectos import ed  # noqa: E402,F401


def git(r, *a):
    return subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@x", "-c", "core.autocrlf=false", *a],
                          cwd=r, check=True, capture_output=True, encoding="utf-8").stdout.strip()


def commit(r, fichero, texto, msg):
    (r / fichero).write_text(texto, encoding="utf-8")
    git(r, "add", "-A")
    git(r, "commit", "-q", "-m", msg)


@pytest.fixture
def repos(tmp_path):
    """origen (bare), la app (clon) y un segundo clon desde el que se 'publica'."""
    origen = tmp_path / "origen.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origen)], check=True)
    dev = tmp_path / "dev"
    subprocess.run(["git", "clone", "-q", str(origen), str(dev)], check=True, capture_output=True)
    git(dev, "checkout", "-q", "-B", "main")
    commit(dev, "a.txt", "1", "inicio")
    git(dev, "push", "-q", "origin", "main")
    app = tmp_path / "app"
    subprocess.run(["git", "clone", "-q", str(origen), str(app)], check=True, capture_output=True)
    return app, dev


def test_al_dia(repos):
    app, _ = repos
    e = actualizar.estado(app)
    assert e["estado"] == "al_dia" and e["adelantados"] == 0


def test_version_nueva_lista_novedades_y_no_toca_nada_al_comprobar(repos):
    app, dev = repos
    commit(dev, "a.txt", "2", "arregla algo")
    git(dev, "push", "-q", "origin", "main")
    antes = git(app, "rev-parse", "HEAD")
    e = actualizar.estado(app)
    assert e["estado"] == "nueva" and e["commits"] == 1 and e["novedades"] == ["arregla algo"]
    assert e["requiere_instalar"] == [] and e["cambios_locales"] == []
    assert git(app, "rev-parse", "HEAD") == antes and (app / "a.txt").read_text() == "1"


def test_aplicar_avanza_y_pide_reiniciar(repos):
    app, dev = repos
    commit(dev, "a.txt", "2", "cambio")
    git(dev, "push", "-q", "origin", "main")
    r = actualizar.aplicar(app)
    assert r["ok"] and r["requiere_reinicio"] and r["novedades"] == ["cambio"]
    assert (app / "a.txt").read_text() == "2"
    assert actualizar.estado(app)["estado"] == "al_dia"


def test_avisa_si_cambia_el_instalador(repos):
    app, dev = repos
    commit(dev, "instalar.ps1", "x", "instalador nuevo")
    git(dev, "push", "-q", "origin", "main")
    e = actualizar.estado(app)
    assert e["requiere_instalar"] == ["instalar.ps1"]
    assert actualizar.aplicar(app)["requiere_instalar"] == ["instalar.ps1"]


def test_cambios_locales_no_se_pisan(repos):
    app, dev = repos
    commit(dev, "a.txt", "2", "cambio")
    git(dev, "push", "-q", "origin", "main")
    (app / "a.txt").write_text("mío", encoding="utf-8")
    assert actualizar.estado(app)["cambios_locales"] == ["a.txt"]
    with pytest.raises(actualizar.ErrorActualizar, match="modificados"):
        actualizar.aplicar(app)
    assert (app / "a.txt").read_text(encoding="utf-8") == "mío"


def test_ficheros_sin_seguimiento_no_estorban(repos):
    app, dev = repos
    commit(dev, "a.txt", "2", "cambio")
    git(dev, "push", "-q", "origin", "main")
    (app / "config.json").write_text("{}", encoding="utf-8")
    assert actualizar.aplicar(app)["ok"]
    assert (app / "config.json").exists()


def test_historia_divergida_no_se_toca(repos):
    app, dev = repos
    commit(app, "b.txt", "local", "mi cambio")
    commit(dev, "a.txt", "2", "cambio remoto")
    git(dev, "push", "-q", "origin", "main")
    antes = git(app, "rev-parse", "HEAD")
    assert actualizar.estado(app)["estado"] == "divergida"
    with pytest.raises(actualizar.ErrorActualizar):
        actualizar.aplicar(app)
    assert git(app, "rev-parse", "HEAD") == antes


def test_otra_rama_no_se_actualiza(repos):
    app, _ = repos
    git(app, "checkout", "-q", "-b", "prueba")
    assert actualizar.estado(app)["estado"] == "rama"


def test_sin_git_explica_el_zip(tmp_path):
    e = actualizar.estado(tmp_path)
    assert e["estado"] == "sin_git" and "ZIP" in e["mensaje"]


def test_sin_conexion_se_explica_en_castellano(repos):
    app, _ = repos
    git(app, "remote", "set-url", "origin", str(app.parent / "no_existe.git"))
    with pytest.raises(actualizar.ErrorActualizar) as x:
        actualizar.estado(app)
    assert "Git no ha podido consultar GitHub" in str(x.value) or "conexión" in str(x.value)


@pytest.mark.parametrize("err,esperado", [
    ("fatal: unable to access 'https://github.com/': Could not resolve host: github.com", "conexión"),
    ("fatal: could not read Username for 'https://github.com': terminal prompts disabled", "credenciales"),
    ("remote: Repository not found.", "credenciales"),
])
def test_traduccion_de_errores_de_git(err, esperado):
    assert esperado in actualizar.explicar_fallo_de_red(err)


def test_api_estado_y_aplicar(ed, repos, monkeypatch):
    app, dev = repos
    monkeypatch.setattr(server, "APP", app)
    assert ed("GET", "/api/actualizar_estado")[1]["estado"] == "al_dia"
    commit(dev, "a.txt", "2", "cambio")
    git(dev, "push", "-q", "origin", "main")
    code, e = ed("GET", "/api/actualizar_estado")
    assert code == 200 and e["estado"] == "nueva"
    code, r = ed("POST", "/api/actualizar_aplicar", {})
    assert code == 200 and r["requiere_reinicio"]
    code, r = ed("POST", "/api/actualizar_aplicar", {})
    assert code == 409 and "error" in r


def test_api_exige_token(ed):
    import urllib.error
    import urllib.request
    r = urllib.request.Request(f"http://127.0.0.1:{server.PORT}/api/actualizar_estado")
    with pytest.raises(urllib.error.HTTPError) as x:
        urllib.request.urlopen(r, timeout=10)
    assert x.value.code in (401, 403)
