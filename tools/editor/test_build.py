"""Pruebas de la compilacion sin LaTeX: lectura de errores, PDF bueno, auxiliares y cancelacion."""
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build  # noqa: E402
import server  # noqa: E402
from trabajo_win import Trabajo  # noqa: E402

PDF = b"%PDF-1.5\n"
FIN = b"\nstartxref\n1\n%%EOF\n"


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    for d in ("build", "capitulos", "glosario", "bib"):
        (tmp_path / d).mkdir()
    monkeypatch.setattr(build, "ROOT", tmp_path)
    monkeypatch.setattr(build, "BUILD", tmp_path / "build")
    monkeypatch.setattr(server, "ROOT", tmp_path)
    return tmp_path


def latex(raiz, monkeypatch, rc=0, log="Output written on main.pdf (5 pages, 1 bytes).\n", pdf=PDF + b"n" + FIN, antes=None):
    def falso(only=None, sin_imagenes=False):
        if antes:
            antes()
        (raiz / "build" / "main.log").write_text(log, encoding="utf-8")
        (raiz / "build" / "main.pdf").write_bytes(pdf)
        return rc, "fuera de tiempo" if rc == -1 else ""
    monkeypatch.setattr(build, "lualatex", falso)


# ------------------------------------------------------------ lectura del log
def test_error_con_contexto_y_sin_linea_fatal_duplicada():
    r = build.parse_log("./capitulos/02.tex:7: Undefined control sequence.\n<argument> Titulo \\malo \n"
                        "                 \nl.7 \\section{Titulo \\malo}\n"
                        "./capitulos/02.tex:7:  ==> Fatal error occurred, no output PDF file produced!\n")
    assert r["errores"] == [{"fichero": "capitulos/02.tex", "linea": 7,
                             "mensaje": "Undefined control sequence. | l.7 \\section{Titulo \\malo}"}]


def test_error_en_fichero_generado_o_ruta_absoluta():
    r = build.parse_log("uild/main.acr:20: Misplaced alignment tab character &.\n"
                        "C:/miktex/tex/x.def:3: Otro\n")
    assert [(e["fichero"], e["linea"]) for e in r["errores"]] == [("build/main.acr", 20), ("C:/miktex/tex/x.def", 3)]


def test_citas_y_referencias_con_ambas_comillas():
    r = build.parse_log("LaTeX Warning: Citation 'uno' on page 3 undefined on input line 7.\n"
                        "LaTeX Warning: Citation `dos' on page 3 undefined on input line 7.\n"
                        "LaTeX Warning: Reference `fig:x' on page 3 undefined on input line 8.\n"
                        "LaTeX Warning: Otra cosa.\n")
    assert r["citas_indefinidas"] == ["uno", "dos"] and r["refs_indefinidas"] == ["fig:x"]
    assert r["avisos"] == ["LaTeX Warning: Otra cosa."]


def test_une_lineas_partidas_sin_tragarse_un_error():
    larga = "LaTeX Warning: Citation 'una_clave_larga' on page 3 undefined on input line 7."
    relleno = "x" * (79 - 40)
    partida = (relleno + " " + larga)[:79] + "\n" + (relleno + " " + larga)[79:]
    assert build.parse_log(partida)["citas_indefinidas"] == ["una_clave_larga"]
    r = build.parse_log("y" * 79 + "\n./a.tex:1: Error\n")
    assert r["errores"][0]["fichero"] == "a.tex"


def test_pdf_bloqueado_se_explica():
    r = build.parse_log("main.tex:11: I can't write on file `main.pdf'.\nmain.tex:11: Emergency stop.\n")
    assert len(r["errores"]) == 1 and "otro programa" in r["errores"][0]["mensaje"]


def test_fichero_que_falta_se_nombra_aunque_haya_otros_errores():
    r = build.parse_log("./a.tex:2: Undefined control sequence.\nl.2 \\malo\n           \n"
                        "! LaTeX Error: File `partes/uno.tex' not found.\n\nEnter file name: \n./main.tex:5: Emergency stop.\n"
                        "<read *> \n         \nl.5 \\input{partes/uno}\n")
    assert [e["mensaje"] for e in r["errores"]] == [
        "Undefined control sequence. | l.2 \\malo", "LaTeX Error: File `partes/uno.tex' not found. | l.5 \\input{partes/uno}"]
    assert r["errores"][1]["linea"] == 5


def test_llave_sin_cerrar_ensena_el_texto_que_quedo_abierto():
    log = ("Runaway argument?\n{tomates \\par rojos y verdes. \n%s File ended while scanning use of \\emph .\n"
           "<inserted text> \n                \\par \n%s")
    r = build.parse_log(log % ("./main.tex:3:", "l.3 \\include{cap/uno}\n"))
    assert r["errores"] == [{"fichero": "main.tex", "linea": 3, "mensaje":
                             "File ended while scanning use of \\emph . | l.3 \\include{cap/uno}\n{tomates \\par rojos y verdes."}]
    r = build.parse_log(log % ("!", "<*> main.tex\n"))
    assert r["errores"][0]["mensaje"] == "File ended while scanning use of \\emph . | {tomates \\par rojos y verdes."


def test_orden_que_falla_dentro_de_otra():
    r = build.parse_log("./a.tex:5: Undefined control sequence.\n\\mia ->\\interna \n                \nl.5 Uso \\mia\n")
    assert r["errores"][0]["mensaje"] == "Undefined control sequence. | l.5 Uso \\mia\n\\mia ->\\interna"


def test_errores_biber():
    base = "INFO - Looking for bibtex file 'bib/tesis.bib' for section 0\n"
    r = build.errores_biber(base + "ERROR - BibTeX subsystem: C:\\T\\a_1.utf8, line 11, syntax error: found \"author\"\n")
    assert r == [{"fichero": "bib/tesis.bib", "linea": 11, "mensaje": "biber: syntax error: found \"author\""}]
    r = build.errores_biber(base + "ERROR - BibTeX subsystem: C:\\T\\a_1.utf8, line 12, syntax error: at end of input\n"
                            "WARN - BibTeX subsystem: C:\\T\\a_1.utf8, line 11, warning: possible runaway string started at line 10\n")
    assert r[0]["linea"] == 10 and "llave" in r[0]["mensaje"]
    assert "raro" in build.errores_biber("algo raro")[0]["mensaje"]


def test_error_en_siglas_lleva_a_la_fuente(raiz):
    (raiz / "build" / "main.acr").write_text("\\glossentry{aa}{x}\n\\glossentry{zz}{x}\n", encoding="utf-8")
    (raiz / "glosario" / "siglas.tex").write_text("\\newacronym{aa}{A}{a}\n%\n\\newacronym{zz}{ZZ}{A & B}\n", encoding="utf-8")
    e = build.situar_en_origen({"fichero": "build/main.acr", "linea": 2, "mensaje": "Misplaced &"})
    assert (e["fichero"], e["linea"]) == ("glosario/siglas.tex", 3) and "'zz'" in e["mensaje"]


# ------------------------------------------------------------ resultado y PDF
def test_codigo_de_error_nunca_es_exito(raiz, monkeypatch):
    latex(raiz, monkeypatch, rc=1, log="nada reconocible\n")
    s = build.build(4)
    assert s["ok"] is False and "nada reconocible" in s["errores"][0]["mensaje"]


def test_un_error_conserva_el_ultimo_pdf(raiz, monkeypatch):
    latex(raiz, monkeypatch)
    assert build.build(4)["ok"]
    bueno = server.pdf_visible().read_bytes()
    latex(raiz, monkeypatch, rc=1, log="./a.tex:1: Error\n", pdf=PDF + b"a medias")
    assert not build.build(4)["ok"]
    assert server.pdf_visible().read_bytes() == bueno == (raiz / "build" / "main.pdf").read_bytes()
    assert server.info_pdf()["paginas"] == 5


@pytest.mark.parametrize("fresh", [False, True])
def test_primer_error_conserva_un_pdf_sin_ultimo_ok(raiz, monkeypatch, fresh):
    viejo = PDF + b"viejo" + FIN
    (raiz / "build" / "main.pdf").write_bytes(viejo)
    latex(raiz, monkeypatch, rc=1, log="./a.tex:1: Error\n", pdf=PDF + b"a medias")
    assert not build.build(4, fresh=fresh)["ok"]
    assert server.pdf_visible().read_bytes() == viejo


def test_un_pdf_con_errores_no_pasa_por_bueno(raiz, monkeypatch):
    """Sin -halt-on-error LaTeX acaba el PDF aunque haya errores: entero, pero mal."""
    latex(raiz, monkeypatch, rc=1, log="./a.tex:1: Error\n", pdf=PDF + b"con errores" + FIN)
    for _ in range(2):                         # la segunda vez tampoco se guarda como bueno
        assert not build.build(4)["ok"]
        assert server.info_pdf() is None
        with pytest.raises(server.ApiError):
            server.pdf_visible()
    latex(raiz, monkeypatch)
    assert build.build(4)["ok"]
    bueno = server.pdf_visible().read_bytes()
    latex(raiz, monkeypatch, rc=1, log="./a.tex:1: Error\n", pdf=PDF + b"con errores" + FIN)
    assert not build.build(4)["ok"]
    assert server.pdf_visible().read_bytes() == bueno == (raiz / "build" / "main.pdf").read_bytes()


def test_se_ven_todos_los_errores_sin_repetir_y_diez_como_mucho(raiz, monkeypatch):
    latex(raiz, monkeypatch, rc=1, log="./a.tex:1: Uno\n./a.tex:1: Uno\n./b.tex:2: Dos\n")
    s = build.build(4)
    assert [(e["fichero"], e["mensaje"]) for e in s["errores"]] == [("a.tex", "Uno"), ("b.tex", "Dos")]
    assert s["errores_de_mas"] == 0
    latex(raiz, monkeypatch, rc=1, log="".join(f"./a.tex:{n}: Error\n" for n in range(1, 14)))
    s = build.build(4)
    assert [e["linea"] for e in s["errores"]] == list(range(1, 11)) and s["errores_de_mas"] == 3


def test_si_falla_no_avisa_de_los_pasos_que_no_se_han_hecho(raiz, monkeypatch):
    avisos = ["LaTeX Warning: Empty bibliography on input line 24.", "LaTeX Warning: There were undefined references.",
              "LaTeX Warning: Label(s) may have changed. Rerun to get cross-references right.",
              "Package rerunfilecheck Warning: File `main.out' has changed.", "Package biblatex Warning: Please (re)run Biber on the file:"]
    log = "\n".join(avisos + ["LaTeX Warning: Otra cosa."]) + "\n"
    latex(raiz, monkeypatch, rc=1, log=log + "./a.tex:1: Error\n")
    assert build.build(4)["avisos"] == ["LaTeX Warning: Otra cosa."]
    latex(raiz, monkeypatch, log=log)
    assert build.build(4)["avisos"] == avisos + ["LaTeX Warning: Otra cosa."]


def test_un_error_sin_linea_no_se_pierde_entre_los_demas():
    r = build.parse_log("./a.tex:1: Uno\nl.1 x\nRunaway argument?\n{abierto \n! File ended while scanning use of \\textbf .\n"
                        "! Emergency stop.\n!  ==> Fatal error occurred, no output PDF file produced!\n")
    assert [e["mensaje"] for e in r["errores"]] == ["Uno | l.1 x", "File ended while scanning use of \\textbf . | {abierto"]
    assert [e["mensaje"] for e in build.parse_log("! Emergency stop.\n")["errores"]] == ["Emergency stop."]


def test_tras_un_fallo_no_queda_el_synctex_del_pdf_con_errores(raiz, monkeypatch):
    latex(raiz, monkeypatch)
    assert build.build(4)["ok"]
    sync = raiz / "build" / "main.synctex.gz"
    latex(raiz, monkeypatch, rc=1, log="./a.tex:1: Error\n", antes=lambda: sync.write_bytes(b"con errores"))
    build.build(4)
    assert not sync.exists()


def test_la_pista_de_un_fichero_generado_va_antes_del_codigo(raiz):
    e = build.situar_en_origen({"fichero": "build/main.toc", "linea": 1, "mensaje": "Undefined control sequence. | l.1 \\malo"})
    assert e["mensaje"] == ("Undefined control sequence. (viene de el título de una sección) · Corrige el origen y vuelve a compilar."
                            " | l.1 \\malo")


def test_el_contexto_de_un_error_no_es_el_del_siguiente():
    r = build.parse_log("./a.tex:1: Sin contexto\n./a.tex:9: Otro\nl.9 aqui\n")
    assert [e["mensaje"] for e in r["errores"]] == ["Sin contexto", "Otro | l.9 aqui"]


def test_latex_no_se_para_en_el_primer_error(raiz, monkeypatch):
    visto = []
    monkeypatch.setattr(build, "run", lambda cmd, label, cwd=None: (visto.extend(cmd), (0, ""))[1])
    build.lualatex()
    assert "-halt-on-error" not in visto and "-interaction=nonstopmode" in visto


def test_pdf_a_medias_no_se_muestra(raiz):
    (raiz / "build" / "main.pdf").write_bytes(PDF + b"a medias")
    with pytest.raises(server.ApiError):
        server.pdf_visible()
    assert server.info_pdf() is None


def test_mensaje_de_tiempo_limite_no_se_pierde(raiz, monkeypatch):
    latex(raiz, monkeypatch, rc=-1, log="./a.tex:1: Error viejo\n")
    assert [e["mensaje"] for e in build.build(4)["errores"]] == ["fuera de tiempo"]


# ------------------------------------------------------------ auxiliares y turno
@pytest.mark.parametrize("rc,log,limpia", [
    (1, "./capitulos/a.tex:1: Error\n", False),     # error normal: se aprovechan
    (1, "uild/main.toc:1: Error\n", True),          # el error esta dentro de un auxiliar
    (1, "nada\n", True), (-1, "", True)])           # desconocido o detenido
def test_auxiliares_se_borran_solo_si_hace_falta(raiz, monkeypatch, rc, log, limpia):
    latex(raiz, monkeypatch, rc=rc, log=log)
    build.build(4)
    aux = raiz / "build" / "main.aux"
    aux.write_text("x")
    visto = []
    latex(raiz, monkeypatch, antes=lambda: visto.append(aux.exists()))
    assert build.build(4)["ok"] and visto == [not limpia]


def test_fresh_conserva_el_ultimo_pdf(raiz, monkeypatch):
    latex(raiz, monkeypatch)
    build.build(4)
    (raiz / "build" / "main.aux").write_text("x")
    visto = []
    latex(raiz, monkeypatch, antes=lambda: visto.append(
        ((raiz / "build" / "main.aux").exists(), (raiz / "build" / "ultimo_ok.pdf").exists())))
    build.build(4, fresh=True)
    assert visto == [(False, True)]


@pytest.mark.skipif(sys.platform != "win32", reason="bloqueo de Windows")
def test_dos_compilaciones_a_la_vez_no(raiz):
    t = build.Turno()
    assert build.build(4) is None
    t.soltar(True)


# ------------------------------------------------------------ solo los pasos necesarios
class Documento:
    """LaTeX, biber y makeglossaries de mentira: escriben los mismos auxiliares que los de verdad."""
    def __init__(self, raiz, monkeypatch):
        self.raiz, self.b = raiz, raiz / "build"
        self.citas, self.siglas, self.titulos, self.dia = ["uno"], ["ph:3"], ["Intro"], "2026-12-16"
        self.avisos_biber, self.pasos, self.leido = "WARN - falta el año de uno\n", [], None
        (raiz / "bib" / "tesis.bib").write_text("@book{uno}", encoding="utf-8")
        monkeypatch.setattr(build, "lualatex", self.lualatex)
        monkeypatch.setattr(build, "run", self.run)

    def leer(self, nombre):
        p = self.b / nombre
        return p.read_text(encoding="utf-8") if p.exists() else ""

    def poner(self, ext, texto):
        (self.b / f"main.{ext}").write_text(texto, encoding="utf-8")

    def lualatex(self, only=None, sin_imagenes=False):
        self.pasos.append("latex")
        self.leido = [self.leer(f"main.{e}") for e in ("toc", "bbl", "acr")]
        bbl = self.leer("main.bbl")
        self.poner("log", "".join(f"LaTeX Warning: Citation '{c}' on page 1 undefined on input line 1.\n"
                                  for c in self.citas if f"[{c}]" not in bbl)
                   + "Output written on main.pdf (5 pages, 1 bytes).\n")
        self.poner("aux", "\\@newglossary{acronym}{alg}{acr}{acn}\n\\@istfilename{main.ist}\n" + "\n".join(self.titulos))
        self.poner("toc", "\n".join(self.titulos))
        self.poner("bcf", '<bcf:datasource type="file" datatype="bibtex" glob="false">bib/tesis.bib</bcf:datasource>\n'
                   + "\n".join(self.citas))
        self.poner("ist", f"% for document 'main' on {self.dia}\nactual '?'\n")
        self.poner("acn", "\n".join(self.siglas))
        (self.b / "main.pdf").write_bytes(PDF + FIN)
        return 0, ""

    def run(self, cmd, label, cwd=None):
        self.pasos.append(label)
        if label == "biber":
            bib = (self.raiz / "bib" / "tesis.bib").read_text(encoding="utf-8")
            self.poner("bbl", bib + "".join(f"[{c}]" for c in self.citas if c in bib))
            return 0, self.avisos_biber
        self.poner("acr", "ordenado " + self.leer("main.acn"))
        return 0, ""

    def compilar(self, **k):
        self.pasos.clear()
        s = build.build(4, **k)
        assert s["ok"]
        assert self.leido == [self.leer(f"main.{e}") for e in ("toc", "bbl", "acr")]   # el PDF no sale atrasado
        return s


TODO = ["latex", "biber", "makeglossaries-lite", "latex"]


@pytest.fixture
def doc(raiz, monkeypatch):
    d = Documento(raiz, monkeypatch)
    assert d.compilar()["avisos"] == ["WARN - falta el año de uno"] and d.pasos == TODO
    return d


def test_si_solo_cambia_el_texto_basta_una_pasada(doc):
    s = doc.compilar()
    assert doc.pasos == ["latex"]
    assert s["avisos"] == ["WARN - falta el año de uno"]   # biber no se repite, su aviso sigue
    doc.dia = "2026-12-17"                                  # la fecha del .ist no es un cambio
    doc.compilar()
    assert doc.pasos == ["latex"]


@pytest.mark.parametrize("cambio,pasos", [
    (lambda d: (d.raiz / "bib" / "tesis.bib").write_text("@book{uno, title={Otro}}"), ["latex", "biber", "latex"]),
    (lambda d: d.siglas.append("npk:4"), ["latex", "makeglossaries-lite", "latex"]),
    (lambda d: d.titulos.append("Nueva"), ["latex", "latex"]),
    (lambda d: (d.b / "main.bbl").unlink(), ["latex", "biber", "latex"]),
    (lambda d: (d.b / "main.acr").write_text("roto"), ["latex", "makeglossaries-lite", "latex"]),
    (lambda d: (d.b / "main.pasos.json").write_text("{roto"), ["latex", "biber", "makeglossaries-lite"])])
def test_cada_cambio_repite_solo_lo_suyo(doc, cambio, pasos):
    cambio(doc)
    doc.compilar()
    assert doc.pasos == pasos
    doc.compilar()
    assert doc.pasos == ["latex"]


def test_cita_nueva_repite_biber(doc):
    (doc.raiz / "bib" / "tesis.bib").write_text("@book{uno}@book{dos}", encoding="utf-8")
    doc.citas.append("dos")
    assert doc.compilar()["citas_indefinidas"] == [] and doc.pasos == ["latex", "biber", "latex"]


def test_una_cita_que_no_existe_no_repite_hasta_el_limite(doc):
    doc.citas.append("falta")
    assert doc.compilar()["citas_indefinidas"] == ["falta"]
    assert doc.pasos == ["latex", "biber"]
    assert doc.compilar()["citas_indefinidas"] == ["falta"] and doc.pasos == ["latex"]


def test_bib_que_no_se_encuentra_repite_biber(doc):
    (doc.raiz / "bib" / "tesis.bib").rename(doc.raiz / "bib" / "otra.bib")
    original = doc.run
    build.run = lambda cmd, label, cwd=None: (doc.pasos.append(label), (0, ""))[1] if label == "biber" else original(cmd, label)
    doc.compilar()
    doc.compilar()
    assert doc.pasos == ["latex", "biber"]


def test_bib_guardado_mientras_corre_biber_se_vuelve_a_leer(doc):
    bib, original = doc.raiz / "bib" / "tesis.bib", doc.run
    doc.citas.append("dos")

    def biber_lento(cmd, label, cwd=None):
        r = original(cmd, label)
        if label == "biber":
            bib.write_text("@book{uno}@book{dos}", encoding="utf-8")   # se guarda cuando biber ya lo habia leido
        return r
    build.run = biber_lento
    assert doc.compilar()["citas_indefinidas"] == ["dos"]
    assert doc.compilar()["citas_indefinidas"] == [] and "biber" in doc.pasos


def test_de_cero_lo_hace_todo(doc):
    doc.compilar(fresh=True)
    assert doc.pasos == TODO


# ------------------------------------------------------------ servidor
def test_ubicar_citas(raiz):
    (raiz / "capitulos" / "01.tex").write_text(
        "a\n\\parencite[p. 3]{otra2020, falta2020}\n% \\cite{falta2020}\n\\cite{falta2020b}\n", encoding="utf-8")
    r = server.ubicar(["falta2020"], r"[A-Za-z]*[cC]ite[A-Za-z]*", "falta {}")
    assert r == [{"fichero": "capitulos/01.tex", "linea": 2, "mensaje": "falta falta2020"}]
    assert server.ubicar(["nada"], "cite", "falta {}") == [{"fichero": "", "linea": 0, "mensaje": "falta nada"}]


def test_cancelar(raiz, monkeypatch):
    monkeypatch.setattr(server, "TOOLS", raiz)
    (raiz / "build.py").write_text("import time; time.sleep(60)\n")
    res = {}
    h = threading.Thread(target=lambda: res.update(server.api_build({})))
    h.start()
    while not server.BUILD_LOCK.locked():
        time.sleep(0.01)
    t = time.time()
    assert server.api_build_cancel() == {"ok": True}
    h.join(10)
    assert res["cancelado"] and not res["ok"] and time.time() - t < 5
    assert server.api_build_cancel() == {"ok": False}


@pytest.mark.skipif(sys.platform != "win32", reason="Job Object de Windows")
def test_trabajo_mata_a_los_descendientes():
    nieto = "import subprocess,sys,time; p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); print(p.pid, flush=True); time.sleep(60)"
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.5)\n" + nieto], stdout=subprocess.PIPE, text=True)
    t = Trabajo(p)
    pid = p.stdout.readline().strip()
    t.cerrar()
    p.wait(5)
    time.sleep(0.3)
    assert pid not in subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, encoding="oem").stdout
    p.stdout.close()
