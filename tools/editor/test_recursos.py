"""Pruebas del explorador de figuras/tablas y de la importacion de PNG (pytest, solo stdlib)."""
import base64
import struct
import sys
import zlib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import server  # noqa: E402


def png_minimo():
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"\x00\xff\x00\x00"
    return (server.PNG_FIRMA + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def b64(b):
    return base64.b64encode(b).decode("ascii")


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    for d in ("capitulos", "figuras/cap01", "figuras/cap02", "tablas/cap01", "build", "tools"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "figuras" / ".gitkeep").write_bytes(b"")
    (tmp_path / "figuras" / "cap01" / "mapa.png").write_bytes(png_minimo())
    (tmp_path / "figuras" / "cap01" / "huerfana.pdf").write_bytes(b"%PDF-1.4\n")
    (tmp_path / "figuras" / "cap02" / "otra.png").write_bytes(png_minimo())
    (tmp_path / "tablas" / "cap01" / "res.tex").write_text("\\begin{tabular}{c}a\\end{tabular}\n", encoding="utf-8")
    (tmp_path / "capitulos" / "01_intro.tex").write_text(
        "\\begin{figure}[htbp]\n\\centering\n\\includegraphics[width=\\linewidth]{figuras/cap01/mapa}\n"
        "\\caption{Mapa}\\label{fig:mapa}\n\\end{figure}\n"
        "% \\includegraphics{figuras/cap02/otra}  comentado\n"
        "\\begin{table}\n\\caption{R}\\label{tab:res}\n\\input{tablas/cap01/res}\n\\end{table}\n"
        "\\includegraphics{cap01/mapa.png}\n",
        encoding="utf-8")
    (tmp_path / "capitulos" / "02_otro.tex").write_text(
        "\\begin{figure}\\includegraphics{figuras/cap01/mapa}\\label{fig:mapa2}\\end{figure}\n",
        encoding="utf-8")
    monkeypatch.setattr(server, "ROOT", tmp_path)
    return tmp_path


def por_ruta(lista):
    return {x["ruta"]: x for x in lista}


def test_recursos_lista_con_etiquetas_y_usos(raiz):
    r = por_ruta(server.api_recursos())
    assert set(r) == {"figuras/cap01/mapa.png", "figuras/cap01/huerfana.pdf",
                      "figuras/cap02/otra.png", "tablas/cap01/res.tex"}   # sin .gitkeep
    mapa = r["figuras/cap01/mapa.png"]
    assert mapa["carpeta"] == "figuras/cap01" and mapa["nombre"] == "mapa" and mapa["ext"] == "png"
    assert mapa["etiquetas"] == ["fig:mapa", "fig:mapa2"] and mapa["usados"] == 2
    assert mapa["bytes"] > 0 and mapa["mtime"] > 0
    assert mapa["insertar"] == "\\includegraphics[width=\\linewidth]{figuras/cap01/mapa}"
    assert "\\caption{}" in mapa["entorno"] and "\\label{fig:mapa}" in mapa["entorno"]
    assert r["tablas/cap01/res.tex"]["etiquetas"] == ["tab:res"]
    assert r["tablas/cap01/res.tex"]["insertar"] == "\\input{tablas/cap01/res}"
    assert "\\begin{table}" in r["tablas/cap01/res.tex"]["entorno"]
    assert r["figuras/cap01/huerfana.pdf"]["usados"] == 0 and r["figuras/cap01/huerfana.pdf"]["etiquetas"] == []
    assert r["figuras/cap01/huerfana.pdf"]["etiqueta_sugerida"] == "fig:huerfana"
    # el \includegraphics comentado no cuenta
    assert r["figuras/cap02/otra.png"]["usados"] == 0


def test_recurso_bytes_solo_figuras_y_tablas(raiz):
    datos, ctype = server.recurso_bytes({"path": ["figuras/cap01/mapa.png"]})
    assert ctype == "image/png" and datos.startswith(server.PNG_FIRMA)
    assert server.recurso_bytes({"path": ["tablas/cap01/res.tex"]})[1].startswith("text/plain")
    for malo, codigo in (("capitulos/01_intro.tex", 403), ("../fuera.png", 400),
                         ("figuras/../capitulos/01_intro.tex", 400), ("C:/Windows/x.png", 400),
                         ("figuras/cap01/no_existe.png", 404)):
        with pytest.raises(server.ApiError) as e:
            server.recurso_bytes({"path": [malo]})
        assert e.value.code == codigo, malo


def test_recurso_tipo_no_servido(raiz):
    (raiz / "figuras" / "cap01" / "x.exe").write_bytes(b"MZ")
    with pytest.raises(server.ApiError) as e:
        server.recurso_bytes({"path": ["figuras/cap01/x.exe"]})
    assert e.value.code == 415


def test_import_png_nuevo_409_y_sobrescribir(raiz):
    cuerpo = {"carpeta": "cap03", "nombre": "nuevo", "datos_b64": b64(png_minimo()), "sobrescribir": False}
    code, r = server.api_import_png(cuerpo)
    assert code == 201 and r["fichero"] == "figuras/cap03/nuevo.png" and not r["sobrescrito"]
    assert (raiz / "figuras" / "cap03" / "nuevo.png").read_bytes() == png_minimo()
    assert "\\caption{}" in r["entorno"] and "\\label{fig:nuevo}" in r["entorno"]
    with pytest.raises(server.ApiError) as e:
        server.api_import_png(cuerpo)
    assert e.value.code == 409 and e.value.extra["existe"] is True
    otro = png_minimo() + b"\x00"
    code, r = server.api_import_png(dict(cuerpo, datos_b64=b64(otro), sobrescribir=True))
    assert code == 200 and r["sobrescrito"]
    assert (raiz / "figuras" / "cap03" / "nuevo.png").read_bytes() == otro
    assert not [p for p in (raiz / "figuras" / "cap03").iterdir() if p.name.startswith(".tmp")]


def test_import_png_sobrescribir_solo_si_true(raiz):
    c = {"carpeta": "cap01", "nombre": "mapa", "datos_b64": b64(png_minimo()), "sobrescribir": "true"}
    with pytest.raises(server.ApiError) as e:
        server.api_import_png(c)
    assert e.value.code == 409


@pytest.mark.parametrize("cambio,codigo", [
    ({"datos_b64": b64(b"GIF89a-no-es-png")}, 400),
    ({"datos_b64": "###no-base64###"}, 400),
    ({"datos_b64": ""}, 400),
    ({"carpeta": "cap1"}, 400),
    ({"carpeta": "../cap01"}, 400),
    ({"carpeta": "cap01/../.."}, 400),
    ({"nombre": "../x"}, 400),
    ({"nombre": "con espacio"}, 400),
    ({"nombre": ""}, 400),
])
def test_import_png_rechaza_entradas_malas(raiz, cambio, codigo):
    c = {"carpeta": "cap03", "nombre": "n", "datos_b64": b64(png_minimo())}
    c.update(cambio)
    with pytest.raises(server.ApiError) as e:
        server.api_import_png(c)
    assert e.value.code == codigo
    assert not (raiz / "figuras" / "cap03").exists()


def test_import_png_limite_20mb(raiz, monkeypatch):
    monkeypatch.setattr(server, "MAX_PNG", 100)
    grande = server.PNG_FIRMA + b"\x00" * 200
    with pytest.raises(server.ApiError) as e:
        server.api_import_png({"carpeta": "cap03", "nombre": "g", "datos_b64": b64(grande)})
    assert e.value.code == 413


def test_import_png_quita_extension_del_nombre(raiz):
    code, r = server.api_import_png({"carpeta": "cap03", "nombre": "foto.png", "datos_b64": b64(png_minimo())})
    assert code == 201 and r["fichero"] == "figuras/cap03/foto.png"
