"""Fallos encontrados usando la app como una persona que escribe. Cada prueba repite el caso original."""
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build  # noqa: E402
import capitulos  # noqa: E402
import chat  # noqa: E402
import check_refs  # noqa: E402
import exportar_word  # noqa: E402
import motor  # noqa: E402
import server  # noqa: E402
from test_chat import INIT, claude, hablar, texto  # noqa: E402,F401
from test_proyectos import ed  # noqa: E402,F401

TOOLS = Path(__file__).resolve().parents[1]


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    d = (tmp_path / "proyecto").resolve()
    (d / "build").mkdir(parents=True)
    for m in (build, check_refs, exportar_word, server):
        monkeypatch.setattr(m, "ROOT", d)
    monkeypatch.setattr(build, "BUILD", d / "build")
    return d


def poner(raiz, **ficheros):
    for n, t in ficheros.items():
        f = raiz / n.replace("__", "/").replace("_tex", ".tex").replace("_bib", ".bib")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(t if isinstance(t, bytes) else t.encode("utf-8"))


def refs(raiz):
    return [p["mensaje"] for p in check_refs.check(raiz / "main.tex", check_refs.bibliografias(raiz / "main.tex"))]


# ------------------------------------------------------------ comprobar referencias
def test_un_capitulo_con_punto_en_el_nombre_existe(raiz):
    poner(raiz, main_tex="\\include{capitulos/03_metodo_v1.2}\n\\ref{sec:a}\n")
    (raiz / "capitulos").mkdir()
    (raiz / "capitulos" / "03_metodo_v1.2.tex").write_text("\\label{sec:a}\n", encoding="utf-8")
    assert refs(raiz) == []


def test_un_fichero_incluido_que_no_es_tex_se_respeta(raiz):
    poner(raiz, main_tex="\\input{datos.out}\n\\input{nada}\n")
    (raiz / "datos.out").write_text("1\n", encoding="utf-8")
    assert refs(raiz) == ["fichero incluido no existe: nada"]


def test_la_primera_entrada_de_un_bib_con_bom_cuenta(raiz):
    poner(raiz, main_tex="\\addbibresource{r.bib}\\cite{uno}\n", r_bib=b"\xef\xbb\xbf@book{uno,\n title={T}}\n")
    assert refs(raiz) == []


def test_las_ordenes_de_configuracion_no_son_citas(raiz):
    poner(raiz, main_tex="\\setcitestyle{numbers,square}\\AtEveryCitekey{\\clearfield{url}}\\AtEveryCite{\\x}\n"
                         "\\citestyle{authoryear}\\DeclareCiteCommand{\\micita}{}{}{}{}\n")
    assert refs(raiz) == []


def test_las_macros_con_parametros_no_son_referencias(raiz):
    poner(raiz, main_tex="\\newcommand{\\a}[1]{\\ref{fig:#1}\\label{#1}\\parencite{#1}\\gls{#1}\\input{#1}}\n"
                         "\\newcommand{\\b}[1]{\\label{#1}}\n\\ref{no:existe}\n")
    assert refs(raiz) == ["referencia 'no:existe' sin \\label"]


def test_una_direccion_con_porcentaje_no_oculta_el_resto_de_la_linea(raiz):
    linea = r"\url{https://a.com/x%20y} tres palabras más \ref{fig:nada} % \ref{fig:otra}"
    (raiz / "main.tex").write_text("\\documentclass{book}\\begin{document}\n" + linea + "\n\\end{document}\n", encoding="utf-8")
    r = refs(raiz)
    assert len(r) == 1 and "fig:nada" in r[0]
    assert "tres palabras más" in server.strip_comments(linea) and "fig:otra" not in server.strip_comments(linea)


def test_un_permiso_denegado_sin_fichero_conserva_su_causa():
    class Falso(server.Handler):
        def __init__(self): self.visto = None
        def _json(self, c, d): self.visto = (c, d["error"])
    h = Falso()
    h._error_permiso(PermissionError(13, "Acceso denegado"))
    assert h.visto[0] == 500 and "Acceso denegado" in h.visto[1]
    h._error_permiso(PermissionError(13, "Acceso denegado", "C:/x/a.tex"))
    assert h.visto[0] == 423 and "a.tex" in h.visto[1]


def test_sin_documento_principal_se_dice(raiz):
    assert refs(raiz) == ["no existe el documento principal"]


# ------------------------------------------------------------ tablas desde CSV
def test_una_celda_con_salto_de_linea_no_pega_las_palabras(tmp_path):
    f = tmp_path / "t.csv"
    f.write_bytes('"Nivel\r\ndel mar";"N"\r\n"dos\nlíneas";"1"\r\n'.encode("utf-8"))
    r = subprocess.run([sys.executable, str(TOOLS / "csv2booktabs.py"), str(f)], capture_output=True, encoding="utf-8",
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    assert r.returncode == 0, r.stderr
    assert "Nivel del mar & N" in r.stdout and "dos líneas & 1" in r.stdout


def test_el_csv_de_excel_en_espanol_con_un_titulo_de_dos_lineas(tmp_path):
    f = tmp_path / "t.csv"
    f.write_bytes('Año;"Kilos\nrecogidos"\r\nJunio;1,5\r\nJulio;12,25\r\n'.encode("cp1252"))
    r = subprocess.run([sys.executable, str(TOOLS / "csv2booktabs.py"), str(f)], capture_output=True, encoding="utf-8",
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    assert "Año & Kilos recogidos" in r.stdout and "Julio & 12.25" in r.stdout


# ------------------------------------------------------------ compilar
@pytest.mark.parametrize("nombre", ["capitulos/01 método año", "capitulos/v1.2", "capitulos/a-b_c"])
def test_solo_este_capitulo_admite_los_nombres_que_la_app_permite(nombre):
    assert build.entrada_tex(nombre) == f"\\includeonly{{{nombre}}}\\input{{main.tex}}"


@pytest.mark.parametrize("nombre", ["../x", "a}b", "a\\b", "a,b", "a%b", "a\nb"])
def test_solo_este_capitulo_sigue_rechazando_lo_peligroso(nombre):
    with pytest.raises(ValueError):
        build.entrada_tex(nombre)


def test_un_capitulo_que_falta_se_avisa():
    r = build.parse_log("No file capitulos/02_b.tex.\nNo file main.toc.\nNo file main.aux.\n"
                        "Output written on main.pdf (3 pages, 1 bytes).\n")
    assert r["avisos"] == ["No se encuentra capitulos/02_b.tex: el PDF sale sin ese texto."]


def test_quitar_la_bibliografia_o_las_siglas_no_da_un_error_falso(raiz, monkeypatch):
    """Un auxiliar de la version anterior del documento hace fallar a LaTeX: se repite desde cero una vez."""
    poner(raiz, main_tex="Hola\n")
    (raiz / "build" / "main.aux").write_text("\\abx@aux@refcontext{x}\n", encoding="utf-8")
    veces = []

    def falso(only=None, sin_imagenes=False):
        veces.append(1)
        if (raiz / "build" / "main.aux").exists():
            (raiz / "build" / "main.log").write_text("build/main.aux:1: Undefined control sequence.\n", encoding="utf-8")
            return 1, ""
        (raiz / "build" / "main.log").write_text("Output written on main.pdf (1 page, 1 bytes).\n", encoding="utf-8")
        (raiz / "build" / "main.pdf").write_bytes(b"%PDF-1.5\n%%EOF\n")
        return 0, ""
    monkeypatch.setattr(build, "lualatex", falso)
    s = build.build(4)
    assert s["ok"] and s["errores"] == [] and len(veces) == 2


def test_un_error_de_verdad_no_se_repite(raiz, monkeypatch):
    veces = []

    def falso(only=None, sin_imagenes=False):
        veces.append(1)
        (raiz / "build" / "main.log").write_text("./main.tex:3: Undefined control sequence.\n", encoding="utf-8")
        return 1, ""
    monkeypatch.setattr(build, "lualatex", falso)
    (raiz / "build" / "main.aux").write_text("\\relax\n", encoding="utf-8")
    s = build.build(4)
    assert not s["ok"] and len(veces) == 1 and s["errores"][0]["fichero"] == "main.tex"


def test_sin_siglas_no_se_ejecuta_makeglossaries(raiz, monkeypatch):
    """main.acn de cuando habia siglas: LaTeX ya no lo escribe."""
    (raiz / "build" / "main.acn").write_text("\\glossaryentry{x}{1}\n", encoding="utf-8")
    (raiz / "build" / "main.bcf").write_text("<bcf/>", encoding="utf-8")
    ordenes = []
    monkeypatch.setattr(build, "run", lambda cmd, *a, **k: ordenes.append(cmd[0]) or (0, ""))

    def falso(only=None, sin_imagenes=False):
        (raiz / "build" / "main.log").write_text("Output written on main.pdf (1 page, 1 bytes).\n", encoding="utf-8")
        (raiz / "build" / "main.pdf").write_bytes(b"%PDF-1.5\n%%EOF\n")
        return 0, ""
    monkeypatch.setattr(build, "lualatex", falso)
    assert build.build(4)["ok"] and ordenes == []


def test_el_motor_se_lee_aunque_el_fichero_empiece_con_bom(raiz):
    poner(raiz, main_tex=b"\xef\xbb\xbf% !TEX program = pdflatex\n\\documentclass{article}\n")
    assert build.motor() == "pdflatex"


def test_cambiar_de_motor_con_bom_no_lo_deja_en_medio(raiz):
    poner(raiz, main_tex=b"\xef\xbb\xbf\\documentclass{article}\n")
    motor.cambiar(raiz, "main.tex", "pdflatex", [("main.tex", raiz / "main.tex")], server.write_atomic)
    raw = (raiz / "main.tex").read_bytes()
    assert raw == b"\xef\xbb\xbf% !TEX program = pdflatex\n\\documentclass{article}\n"


# ------------------------------------------------------------ Word
@pytest.mark.parametrize("t", [r"Veo \url{https://a.com/x%20y} aquí.", r"Un \href{https://a.com/x%20y}{enlace} más.",
                               r"\nolinkurl{a%b} fin"])
def test_el_porcentaje_de_una_direccion_no_es_un_comentario(t):
    assert exportar_word.sin_comentarios(t + " % nota\nsigue") == t + " sigue"


def test_los_comentarios_de_verdad_se_siguen_quitando():
    assert exportar_word.sin_comentarios("a % \\url{x%20y}\nb 5\\% c") == "a b 5\\% c"


# ------------------------------------------------------------ renombrar y buscar
def test_un_fichero_ilegible_que_no_cambia_no_impide_renombrar(raiz):
    poner(raiz, main_tex="\\include{capitulos/01_a}\n", capitulos__01_a_tex="Hola\n", notas_tex=b"nota \x81 \x8d\n")
    fs = [(n, raiz / n) for n in ("main.tex", "capitulos/01_a.tex", "notas.tex")]
    nuevo, cambiados = capitulos.renombrar(raiz, "capitulos/01_a.tex", "01_z", fs, server.write_atomic)
    assert nuevo == "capitulos/01_z.tex" and cambiados == ["main.tex"]
    assert (raiz / "notas.tex").read_bytes() == b"nota \x81 \x8d\n"


def test_un_fichero_ilegible_que_incluye_al_renombrado_si_lo_impide(raiz):
    poner(raiz, main_tex="\\include{capitulos/01_a}\n", capitulos__01_a_tex="Hola\n", notas_tex=b"\x81 \\input{capitulos/01_a}\n")
    fs = [(n, raiz / n) for n in ("main.tex", "capitulos/01_a.tex", "notas.tex")]
    with pytest.raises(capitulos.Fallo):
        capitulos.renombrar(raiz, "capitulos/01_a.tex", "01_z", fs, server.write_atomic)
    assert (raiz / "capitulos/01_a.tex").exists()


def test_se_busca_y_se_cuenta_en_ficheros_windows_1252(raiz):
    poner(raiz, main_tex="% TODO: acción\nLa acción del año\n".encode("cp1252"))
    assert [(x["linea"]) for x in server.api_search({"q": ["acción"]})] == [1, 2]
    assert server.api_todos()[0]["texto"] == "acción"
    assert [(x["linea"]) for x in server.api_search({"q": ["acci.n del"], "re": ["1"]})] == [2]


# ------------------------------------------------------------ mensajes que se entienden
def test_un_fichero_de_solo_lectura_se_explica(ed, tmp_path):
    d = tmp_path / "a"
    d.mkdir()
    (d / "main.tex").write_text("\\documentclass{article}\\begin{document}x\\end{document}", encoding="utf-8")
    ident = ed("POST", "/api/proyecto_abrir", {"ruta": str(d)})[1]["id"]
    h = ed("GET", "/api/file?path=main.tex", proyecto=ident)[1]["hash"]
    os.chmod(d / "main.tex", stat.S_IREAD)
    try:
        c, r = ed("POST", "/api/file", {"path": "main.tex", "text": "y", "base_hash": h}, ident)
    finally:
        os.chmod(d / "main.tex", stat.S_IWRITE)
    assert c == 423 and "solo lectura" in r["error"] and "WinError" not in r["error"]


def test_sin_sumatra_se_dice_que_falta(raiz, monkeypatch):
    (raiz / "build" / "main.pdf").write_bytes(b"%PDF-1.5\n%%EOF\n")

    def no(*a, **k):
        raise FileNotFoundError(2, "no")
    monkeypatch.setattr(server.subprocess, "Popen", no)
    with pytest.raises(server.ApiError) as e:
        server.api_sumatra()
    assert e.value.code == 404 and "no está instalado" in e.value.msg


def test_rutas_copiadas_del_explorador_con_comillas(raiz):
    (raiz / "datos.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    r = server.api_table({"origen": f'"{raiz / "datos.csv"}"', "capitulo": "", "nombre": "t"})
    assert (raiz / r["fichero"]).is_file()


# ------------------------------------------------------------ chat
def test_una_respuesta_que_llega_entera_al_final_no_se_pierde(claude):
    claude.guion(INIT, {"type": "result", "is_error": False, "result": "La respuesta entera"})
    ev = hablar()
    assert texto(ev) == "La respuesta entera" and ev[-1]["t"] == "fin"


def test_la_respuesta_no_se_repite_si_ya_ha_llegado_a_trozos(claude):
    assert texto(hablar()) == "Hola"


def test_un_error_antes_de_empezar_dice_la_causa(claude):
    claude.guion({"type": "result", "is_error": True, "result": "Claude usage limit reached"})
    v = hablar()[0]["v"]
    assert v and v != "Claude se ha cerrado sin responder." and ("límite" in v or "limit" in v)
