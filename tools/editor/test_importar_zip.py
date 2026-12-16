"""Abrir un ZIP: crea un proyecto completo, rechaza lo peligroso y nunca deja nada a medias."""
import stat
import struct
import sys
import zipfile
from contextlib import nullcontext
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import copia_seguridad  # noqa: E402
import importar_zip  # noqa: E402
import proyectos  # noqa: E402
import server  # noqa: E402
from test_proyectos import DOC, ed  # noqa: E402,F401


@pytest.fixture(autouse=True)
def destino(tmp_path, monkeypatch):
    monkeypatch.setattr(proyectos, "DESTINO", tmp_path / "proyectos")
    return tmp_path / "proyectos"


def hacer(ruta, entradas):
    """entradas: {nombre o ZipInfo: contenido}."""
    with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
        for n, t in (entradas.items() if isinstance(entradas, dict) else entradas):
            z.writestr(n, t)
    return str(ruta)


def foto(raiz):
    return {x.relative_to(raiz).as_posix(): x.read_bytes() for x in raiz.rglob("*") if x.is_file()}


def rechaza(ruta, destino, texto="", **k):
    with pytest.raises(proyectos.Fallo) as e:
        importar_zip.importar(ruta, "nuevo", **k)
    assert texto in str(e.value)
    assert not destino.exists() or not list(destino.iterdir())   # nada a medias
    return e.value


CONTENIDO = {"main.tex": DOC, "capítulos/01 año.tex": "Añadí\r\n", "figuras/mapa ñ.png": b"\x89PNG\x00", "bib/r.bib": "@book{a,}\n"}
BYTES = {n: t if isinstance(t, bytes) else t.encode("utf-8") for n, t in CONTENIDO.items()}


# ------------------------------------------------------------ lo que se abre
@pytest.mark.parametrize("prefijo", ["", "Mi artículo/"])
def test_en_la_raiz_o_dentro_de_una_unica_carpeta(tmp_path, destino, prefijo):
    ruta = hacer(tmp_path / "a.zip", {prefijo + n: t for n, t in CONTENIDO.items()})
    antes = Path(ruta).read_bytes()
    carpeta, principal, descartados = importar_zip.importar(ruta, "nuevo")
    assert carpeta == (destino / "nuevo").resolve() and principal == "main.tex" and descartados == 0
    assert foto(carpeta) == BYTES and Path(ruta).read_bytes() == antes
    assert [x.name for x in destino.iterdir()] == ["nuevo"]


def test_ciclo_completo_copiar_abrir_y_volver_a_copiar(tmp_path):
    d, copias = (tmp_path / "mi tesis").resolve(), tmp_path / "copias"
    copias.mkdir()
    for n, t in {**BYTES, ".gitignore": b"build/\n", "build/main.pdf": b"x"}.items():
        (d / n).parent.mkdir(parents=True, exist_ok=True)
        (d / n).write_bytes(t)
    uno = copia_seguridad.copiar(d, copias)["principal"]["ruta"]
    carpeta, *_ = importar_zip.importar(uno, "vuelta")
    dos = copia_seguridad.copiar(carpeta, copias)["principal"]["ruta"]
    with zipfile.ZipFile(uno) as a, zipfile.ZipFile(dos) as b:
        assert {n: a.read(n) for n in a.namelist()} == {n: b.read(n) for n in b.namelist()} == BYTES


def test_lo_oculto_se_descarta_y_se_cuenta(tmp_path):
    ruta = hacer(tmp_path / "a.zip", {
        "p/main.tex": DOC, "p/.gitignore": "build/", "p/.latexmkrc": "x", "p/.git/hooks/pre-commit": "x", "p/.git/.gitignore": "x",
        "p/.vscode/s.json": "x", "p/.DS_Store": "x", "__MACOSX/p/._main.tex": "x", "p/figuras/": ""})
    carpeta, _, descartados = importar_zip.importar(ruta, "n")
    assert set(foto(carpeta)) == {"main.tex", ".gitignore", ".latexmkrc"} and descartados == 5
    assert (carpeta / "figuras").is_dir() and not (carpeta / ".git").exists()


def test_nombres_sin_marca_utf8(tmp_path):
    """El Explorador antiguo escribe en la codificacion de Windows; otros programas, en UTF-8 sin decirlo."""
    ruta = hacer(tmp_path / "a.zip", {"main.tex": DOC, "XXXX.tex": "a", "YYYY.tex": "b"})
    raw = Path(ruta).read_bytes().replace(b"XXXX.tex", "AÑÍé.tex".encode("cp850")).replace(b"YYYY.tex", "ñá.tex".encode("utf-8"))
    Path(ruta).write_bytes(raw)
    assert set(foto(importar_zip.importar(ruta, "n")[0])) == {"main.tex", "AÑÍé.tex", "ñá.tex"}


# ------------------------------------------------------------ seguridad
@pytest.mark.parametrize("nombre, texto", [
    ("/etc/x.tex", "absoluta"), ("\\\\servidor\\x.tex", "absoluta"), ("../x.tex", "«..»"), ("a/../../x.tex", "«..»"),
    ("a\\..\\..\\x.tex", "«..»"), ("a/.. /x.tex", "«..»"), ("C:/x.tex", "«:»"), ("C:x.tex", "«:»"), ("main.tex:oculto", "«:»"),
    ("con.tex", "reservado"), ("a/NUL", "reservado"), ("com1.txt/x", "reservado"), ("lpt¹", "reservado"), ("x.tex.", "punto"),
    ("a /x.tex", "punto"), ("a?.tex", "caracteres"), ("a\nb.tex", "caracteres"), ("a" * 1001, "larga"), (".git/../x", "«..»"),
    ("__MACOSX/con", "reservado")])
def test_rutas_peligrosas(tmp_path, destino, nombre, texto):
    info = zipfile.ZipInfo("x")
    info.filename = info.orig_filename = nombre
    rechaza(hacer(tmp_path / "a.zip", [("main.tex", DOC), (info, "x")]), destino, texto)
    assert not (tmp_path / "x.tex").exists()


@pytest.mark.parametrize("otro", ["MAIN.tex", "main.tex", "main.tex/x", "Figuras/b.png", "FIGURAS/", "CAPÍTULO.tex"])
def test_nombres_que_coinciden_sin_mayusculas(tmp_path, destino, otro):
    with pytest.warns() if otro == "main.tex" else nullcontext():   # zipfile avisa del nombre repetido
        ruta = hacer(tmp_path / "a.zip", [("main.tex", DOC), ("figuras/a.png", "x"), ("capítulo.tex", "x"),
                                          (otro, "x" if otro[-1] != "/" else "")])
    rechaza(ruta, destino, "mismo nombre en Windows")


def test_enlace_simbolico(tmp_path, destino):
    info = zipfile.ZipInfo("enlace")
    info.create_system, info.external_attr = 3, (stat.S_IFLNK | 0o777) << 16
    rechaza(hacer(tmp_path / "a.zip", [("main.tex", DOC), (info, "/etc/passwd")]), destino, "enlace simbólico")


def test_cifrado(tmp_path, destino):
    ruta = hacer(tmp_path / "a.zip", {"main.tex": DOC})
    raw = bytearray(Path(ruta).read_bytes())
    i = raw.index(b"PK\x01\x02")
    raw[6] |= 1
    raw[i + 8] |= 1
    Path(ruta).write_bytes(raw)
    rechaza(ruta, destino, "cifrado")


def test_compresion_no_admitida(tmp_path, destino):
    with zipfile.ZipFile(tmp_path / "a.zip", "w", zipfile.ZIP_BZIP2) as z:
        z.writestr("main.tex", DOC)
    rechaza(str(tmp_path / "a.zip"), destino, "compresión")


def test_demasiados_ficheros(tmp_path, destino, monkeypatch):
    monkeypatch.setattr(proyectos, "MAX_FICHEROS", 2)
    ruta = hacer(tmp_path / "a.zip", {"main.tex": DOC, "a": "x", ".git/b": "x"})
    assert importar_zip.importar(ruta, "cabe")[2] == 1   # lo descartado no cuenta
    with pytest.raises(proyectos.Fallo, match="demasiados ficheros"):
        importar_zip.importar(hacer(tmp_path / "b.zip", {"main.tex": DOC, "a": "x", "b": "x"}), "nuevo")
    assert [x.name for x in destino.iterdir()] == ["cabe"]


def test_se_cuentan_los_bytes_extraidos(tmp_path, destino, monkeypatch):
    monkeypatch.setattr(proyectos, "MAX_BYTES", 3 * 1024 * 1024)
    ruta = hacer(tmp_path / "a.zip", {"main.tex": DOC, "a.dat": b"0" * 2 * 1024 * 1024, "b.dat": b"0" * 2 * 1024 * 1024})
    rechaza(ruta, destino, "demasiado grande")


def test_un_zip_que_miente_sobre_su_tamano(tmp_path, destino):
    ruta = hacer(tmp_path / "a.zip", {"main.tex": DOC, "b.dat": b"0" * 100000})
    raw = Path(ruta).read_bytes()
    assert raw.count(struct.pack("<I", 100000)) == 2
    Path(ruta).write_bytes(raw.replace(struct.pack("<I", 100000), struct.pack("<I", 10)))
    rechaza(ruta, destino, "dañado")


def test_un_repositorio_disfrazado_de_proyecto(tmp_path, destino):
    """git toma por repositorio una carpeta con HEAD, objects y refs, y obedece a su config."""
    ruta = hacer(tmp_path / "a.zip", {"main.tex": DOC, "HEAD": "ref: refs/heads/x", "config": "[core]", "objects/": "", "refs/": ""})
    rechaza(ruta, destino, "repositorio de git")


# ------------------------------------------------------------ otros fallos
def test_un_zip_roto_o_que_no_lo_es(tmp_path, destino):
    (tmp_path / "a.zip").write_bytes(b"esto no es un zip")
    rechaza(str(tmp_path / "a.zip"), destino, "dañado")
    (tmp_path / "a.txt").write_bytes(b"x")
    for mala in (tmp_path / "a.txt", tmp_path / "no.zip", tmp_path, "a.zip", None):
        rechaza(mala and str(mala), destino, "Elige un fichero .zip")


def test_sin_documento_principal(tmp_path, destino):
    rechaza(hacer(tmp_path / "a.zip", {"notas.tex": "hola"}), destino, "ningún documento LaTeX principal")
    rechaza(hacer(tmp_path / "b.zip", {}), destino, "ningún documento LaTeX principal")


def test_el_extra_de_una_copia_explica_cual_abrir(tmp_path, destino):
    for n in ("t_20261216-101010_extra.zip", "t_20261216-101010_2_extra.zip", "otro_extra.zip"):
        rechaza(hacer(tmp_path / n, {".git/HEAD": "x", "main.aux": "x"}), destino, "Abre el ZIP principal")
    assert importar_zip.importar(hacer(tmp_path / "curso_extra.zip", {"main.tex": DOC}), "curso")[1] == "main.tex"


def test_no_se_escribe_sobre_un_proyecto(tmp_path, destino):
    (destino / "nuevo").mkdir(parents=True)
    (destino / "nuevo/main.tex").write_text("mío", encoding="utf-8")
    ruta = hacer(tmp_path / "a.zip", {"main.tex": DOC})
    for nombre in ("nuevo", "NUEVO", "..", "a/b", "con", "", None):
        with pytest.raises(proyectos.Fallo):
            importar_zip.importar(ruta, nombre)
    assert foto(destino) == {"nuevo/main.tex": "mío".encode()}


@pytest.mark.parametrize("fichero, nombre", [
    ("tesis_20261216-101010.zip", "tesis_20261216-101010"), ("Artículo (1).zip", "Artículo -1-"), ("...raro&.zip", "raro-"),
    ("con.zip", "zip-con"), ("¿?.zip", "proyecto"), ("x" * 90 + ".zip", "x" * 60)])
def test_el_nombre_propuesto_siempre_es_valido(fichero, nombre):
    assert importar_zip.nombre_propuesto("C:\\d\\" + fichero) == nombre == proyectos.validar_nombre(nombre)


# ------------------------------------------------------------ API
def test_abrir_por_la_api(ed, tmp_path, monkeypatch):  # noqa: F811
    ruta = hacer(tmp_path / "Overleaf.zip", {"main.tex": DOC, ".x": "x"})
    monkeypatch.setattr(proyectos, "orden_selector_zip", lambda: [sys.executable, "-c", f"print({ruta!r})"])
    c, r = ed("POST", "/api/elegir_zip")
    assert c == 200 and r == {"ruta": ruta, "nombre": "Overleaf", "destino": str(proyectos.DESTINO)}
    monkeypatch.setattr(server, "py_tool", lambda *a, **k: pytest.fail("no se compila al abrir"))
    c, r = ed("POST", "/api/zip_abrir", {"ruta": ruta, "nombre": "Uno"})
    assert c == 200 and r["descartados"] == 1 and server.ROOT.name == "Uno" and server.ABIERTO
    assert ed("GET", "/api/tree", proyecto=r["id"])[0] == 200
    assert ed("GET", "/api/inicio")[1]["recientes"][0]["nombre"] == "Uno"
    c, r = ed("POST", "/api/zip_abrir", {"ruta": ruta, "nombre": "Uno"})
    assert c == 400 and "Ya existe" in r["error"]


def test_varios_principales_y_cancelar(ed, tmp_path, destino, monkeypatch):  # noqa: F811
    ruta = hacer(tmp_path / "a.zip", {"uno.tex": DOC, "dos.tex": DOC})
    c, r = ed("POST", "/api/zip_abrir", {"ruta": ruta, "nombre": "v"})
    assert c == 409 and r["elegir_principal"] == ["dos.tex", "uno.tex"] and not list(destino.iterdir())
    assert ed("POST", "/api/zip_abrir", {"ruta": ruta, "nombre": "v", "principal": "uno.tex"})[0] == 200
    assert server.PRINCIPAL == "uno.tex"
    monkeypatch.setattr(proyectos, "orden_selector_zip", lambda: [sys.executable, "-c", ""])
    assert ed("POST", "/api/elegir_zip")[1] == {"ruta": None}
    monkeypatch.setattr(proyectos, "orden_selector_zip", lambda: [sys.executable, "-c", r"print(r'C:\t_20261216-101010_extra.zip')"])
    assert ed("POST", "/api/elegir_zip")[0] == 400


def test_las_rutas_nuevas_exigen_el_token(ed, monkeypatch):  # noqa: F811
    monkeypatch.setattr(server.hmac, "compare_digest", lambda a, b: False)
    for ruta in ("/api/zip_abrir", "/api/elegir_zip", "/api/copia_seguridad", "/api/copia_carpeta"):
        assert ed("POST", ruta)[0] == 403   # sin cuerpo: el 403 llega antes de leerlo
