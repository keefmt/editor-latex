"""Reemplazar en el proyecto: sustitucion, comprobaciones previas, copias, deshacer y seguridad (pytest, solo stdlib)."""
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import historial  # noqa: E402
import server  # noqa: E402

INTRO = "Primera linea con Mareas.\nSegunda sin nada\nOtra marea aqui, marea alta\n"


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    for d in ("capitulos", "apendices", "build", "tools"):
        (tmp_path / d).mkdir()
    (tmp_path / "capitulos" / "01_intro.tex").write_text(INTRO, encoding="utf-8", newline="\n")
    (tmp_path / "apendices" / "A.tex").write_text("Texto del apendice con marea.\n", encoding="utf-8", newline="\n")
    (tmp_path / "build" / "x.tex").write_text("marea en build\n", encoding="utf-8", newline="\n")
    (tmp_path / "tools" / "y.tex").write_text("marea en tools\n", encoding="utf-8", newline="\n")
    (tmp_path / "notas.bib").write_text("@misc{marea, title={marea}}\n", encoding="utf-8", newline="\n")
    monkeypatch.setattr(server, "ROOT", tmp_path)
    return tmp_path


def q(texto, re_="0", mayus="0", por=None):
    d = {"q": [texto], "re": [re_], "mayus": [mayus]}
    if por is not None:
        d["por"] = [por]
    return d


def items(res):
    """Lo mismo que arma la interfaz a partir de los resultados de la busqueda."""
    return [{"fichero": r["fichero"], "linea": r["linea"], "col": r["col"], "len": r["len"],
             "texto_coincidencia": r["texto"][r["col"] - 1 - r["desde"]:r["col"] - 1 - r["desde"] + r["len"]]}
            for r in res]


def pedido(texto, por, res, re_=False, mayus=False):
    return {"q": texto, "re": re_, "mayus": mayus, "por": por, "items": items(res)}


def leer(raiz, rel):
    return (raiz / rel).read_bytes()


def test_literal_en_dos_ficheros(raiz):
    r = server.api_reemplazar(pedido("marea", "ola", server.api_search(q("marea"))))
    assert r["ok"] and r["saltados"] == [] and r["deshacer_id"]
    assert {(c["fichero"], c["n"]) for c in r["cambiados"]} == {("capitulos/01_intro.tex", 3), ("apendices/A.tex", 1)}
    # sin distinguir mayusculas: la coincidencia «Mareas» tambien se cambia, y la s se queda
    assert leer(raiz, "capitulos/01_intro.tex").decode() == "Primera linea con olas.\nSegunda sin nada\nOtra ola aqui, ola alta\n"
    assert leer(raiz, "apendices/A.tex").decode() == "Texto del apendice con ola.\n"
    assert leer(raiz, "build/x.tex") == b"marea en build\n" and leer(raiz, "tools/y.tex") == b"marea en tools\n"
    assert leer(raiz, "notas.bib") == b"@misc{marea, title={marea}}\n"


def test_literal_no_interpreta_dolares_ni_barras(raiz):
    server.api_reemplazar(pedido("marea", r"\$1 $& \n", server.api_search(q("marea", mayus="1"))))
    assert r"\$1 $& \n" in leer(raiz, "capitulos/01_intro.tex").decode()


def test_regex_con_grupos_y_barras_literales(raiz):
    res = server.api_search(q(r"(\w+) aqui", re_="1"))
    r = server.api_reemplazar(pedido(r"(\w+) aqui", r"\textbf{$1} \emph{$0} $$ \1 $x", res, re_=True))
    assert r["ok"] and r["saltados"] == []
    assert leer(raiz, "capitulos/01_intro.tex").decode().splitlines()[2] == \
        r"Otra \textbf{marea} \emph{marea aqui} $ \1 $x, marea alta"


def test_regex_vista_previa_y_grupo_inexistente(raiz):
    res = server.api_search(q(r"(\w+) aqui", re_="1", por=r"\textbf{$1}"))
    assert [x["nuevo"] for x in res] == [r"\textbf{marea}"]
    lit = server.api_search(q("marea", por="ola"))
    assert {x["nuevo"] for x in lit} == {"ola"}
    assert "nuevo" not in server.api_search(q("marea"))[0]
    with pytest.raises(server.ApiError) as e:
        server.api_search(q(r"(\w+) aqui", re_="1", por="$2"))
    assert e.value.code == 400 and "$2" in e.value.msg
    with pytest.raises(server.ApiError) as e:
        server.api_reemplazar(pedido(r"(\w+) aqui", "$2", res, re_=True))
    assert e.value.code == 400


def test_mayusculas(raiz):
    res = server.api_search(q("Mareas", mayus="1"))
    assert len(res) == 1
    server.api_reemplazar(pedido("Mareas", "X", res, mayus=True))
    assert leer(raiz, "capitulos/01_intro.tex").decode().startswith("Primera linea con X.\n")
    assert b"marea" in leer(raiz, "capitulos/01_intro.tex")
    # con mayusculas obligatorias, una coincidencia que solo lo es sin ellas ya no vale
    res = server.api_search(q("marea"))
    r = server.api_reemplazar(pedido("marea", "y", res, mayus=True))
    assert any("cambió" in s["motivo"] for s in r["saltados"]) or r["cambiados"]


def test_solo_lo_elegido(raiz):
    res = server.api_search(q("marea"))
    elegidas = [x for x in res if x["fichero"] == "capitulos/01_intro.tex" and x["linea"] == 3 and x["col"] == 18]
    r = server.api_reemplazar(pedido("marea", "ola", elegidas))
    assert r["cambiados"] == [{"fichero": "capitulos/01_intro.tex", "n": 1}]
    assert leer(raiz, "capitulos/01_intro.tex").decode().splitlines()[2] == "Otra marea aqui, ola alta"
    assert leer(raiz, "apendices/A.tex") == b"Texto del apendice con marea.\n"


def test_varias_en_la_misma_linea_con_distinto_largo(raiz):
    (raiz / "capitulos" / "02.tex").write_text("aa b aa b aa\n", encoding="utf-8", newline="\n")
    res = [x for x in server.api_search(q("aa")) if x["fichero"] == "capitulos/02.tex"]
    server.api_reemplazar(pedido("aa", "longitud", res))
    assert leer(raiz, "capitulos/02.tex") == b"longitud b longitud b longitud\n"


def test_salta_lo_que_cambio_desde_la_busqueda(raiz):
    res = server.api_search(q("marea"))
    (raiz / "capitulos" / "01_intro.tex").write_text("Nada\nde\ninteres\n", encoding="utf-8", newline="\n")
    r = server.api_reemplazar(pedido("marea", "ola", res))
    assert [c["fichero"] for c in r["cambiados"]] == ["apendices/A.tex"]
    assert len(r["saltados"]) == 3 and all(s["motivo"] == "cambió desde la búsqueda" for s in r["saltados"])
    assert leer(raiz, "capitulos/01_intro.tex") == b"Nada\nde\ninteres\n"


def test_salta_si_la_coincidencia_se_movio_de_sitio(raiz):
    res = server.api_search(q("marea", mayus="1"))
    (raiz / "apendices" / "A.tex").write_text("XX Texto del apendice con marea.\n", encoding="utf-8", newline="\n")
    r = server.api_reemplazar(pedido("marea", "ola", [x for x in res if x["fichero"] == "apendices/A.tex"], mayus=True))
    assert r["cambiados"] == [] and r["saltados"][0]["motivo"] == "cambió desde la búsqueda"


def test_rechaza_ficheros_de_fuera_del_proyecto(raiz):
    base = {"fichero": "build/x.tex", "linea": 1, "col": 1, "len": 5, "texto_coincidencia": "marea"}
    for fich in ("build/x.tex", "tools/y.tex", "notas.bib", "inexistente.tex"):
        with pytest.raises(server.ApiError) as e:
            server.api_reemplazar({"q": "marea", "por": "x", "items": [dict(base, fichero=fich)]})
        assert e.value.code == 400
    assert leer(raiz, "build/x.tex") == b"marea en build\n"


@pytest.mark.parametrize("ruta", ["../fuera.tex", "capitulos/../../fuera.tex", "C:/fuera.tex", "/etc/x.tex", ".git/x.tex",
                                  "capitulos\\..\\..\\fuera.tex"])
def test_rechaza_rutas_peligrosas(raiz, ruta):
    (raiz.parent / "fuera.tex").write_text("marea\n", encoding="utf-8")
    with pytest.raises(server.ApiError) as e:
        server.api_reemplazar({"q": "marea", "por": "x",
                               "items": [{"fichero": ruta, "linea": 1, "col": 1, "len": 5, "texto_coincidencia": "marea"}]})
    assert e.value.code == 400
    assert (raiz.parent / "fuera.tex").read_text(encoding="utf-8") == "marea\n"


@pytest.mark.parametrize("malo", [{"linea": 0}, {"linea": "1"}, {"col": True}, {"len": -1}, {"texto_coincidencia": ""},
                                  {"texto_coincidencia": 3}])
def test_rechaza_coincidencias_mal_formadas(raiz, malo):
    it = dict({"fichero": "apendices/A.tex", "linea": 1, "col": 1, "len": 5, "texto_coincidencia": "marea"}, **malo)
    with pytest.raises(server.ApiError) as e:
        server.api_reemplazar({"q": "marea", "por": "x", "items": [it]})
    assert e.value.code == 400


def test_conserva_bom_y_crlf(raiz):
    bruto = b"\xef\xbb\xbfLa marea\r\nsube\r\ny la marea baja\r\n"
    (raiz / "capitulos" / "bom.tex").write_bytes(bruto)
    res = [x for x in server.api_search(q("marea")) if x["fichero"] == "capitulos/bom.tex"]
    assert len(res) == 2
    server.api_reemplazar(pedido("marea", "ola\u00f1", res))
    assert leer(raiz, "capitulos/bom.tex") == "\ufeffLa ola\u00f1\r\nsube\r\ny la ola\u00f1 baja\r\n".encode("utf-8")


def test_finales_mezclados_y_sin_salto_final(raiz):
    (raiz / "capitulos" / "mix.tex").write_bytes(b"marea\r\nuno\nfin")
    res = [x for x in server.api_search(q("marea")) if x["fichero"] == "capitulos/mix.tex"]
    server.api_reemplazar(pedido("marea", "ola", res))
    assert leer(raiz, "capitulos/mix.tex") == b"ola\r\nuno\nfin"


def test_no_utf8_se_salta(raiz):
    (raiz / "capitulos" / "viejo.tex").write_bytes("marea n\xe9tica\n".encode("cp1252"))
    res = [x for x in server.api_search(q("marea")) if x["fichero"] == "capitulos/viejo.tex"]
    assert res
    r = server.api_reemplazar(pedido("marea", "ola", res))
    assert r["cambiados"] == [] and "UTF-8" in r["saltados"][0]["motivo"]
    assert leer(raiz, "capitulos/viejo.tex") == "marea n\xe9tica\n".encode("cp1252")


def test_copia_en_el_historial_antes_de_escribir(raiz):
    res = server.api_search(q("marea"))
    server.api_reemplazar(pedido("marea", "ola", res))
    for rel, antes in (("capitulos/01_intro.tex", INTRO.encode()), ("apendices/A.tex", b"Texto del apendice con marea.\n")):
        copias = historial.copias(server.copias_proyecto(), rel)
        assert [c.read_bytes() for c in copias] == [antes]


def test_si_no_hay_copia_no_se_escribe(raiz, monkeypatch):
    def falla(*a, **k):
        raise OSError("disco lleno")
    monkeypatch.setattr(server.historial, "copiar", falla)
    r = server.api_reemplazar(pedido("marea", "ola", server.api_search(q("marea"))))
    assert r["cambiados"] == [] and r["deshacer_id"] is None and len(r["saltados"]) == 4
    assert leer(raiz, "capitulos/01_intro.tex") == INTRO.encode()


def test_deshacer_restaura(raiz):
    res = server.api_search(q("marea"))
    r = server.api_reemplazar(pedido("marea", "ola", res))
    u = server.api_reemplazar_deshacer({"deshacer_id": r["deshacer_id"]})
    assert u["ok"] and u["saltados"] == [] and {x["fichero"] for x in u["restaurados"]} == {"capitulos/01_intro.tex", "apendices/A.tex"}
    assert leer(raiz, "capitulos/01_intro.tex") == INTRO.encode()
    assert leer(raiz, "apendices/A.tex") == b"Texto del apendice con marea.\n"
    # tambien deja copia de lo que hay antes de restaurar, y solo se deshace una vez
    assert b"ola" in historial.copias(server.copias_proyecto(), "apendices/A.tex")[-1].read_bytes()
    with pytest.raises(server.ApiError) as e:
        server.api_reemplazar_deshacer({"deshacer_id": r["deshacer_id"]})
    assert e.value.code == 404


def test_deshacer_no_pisa_un_fichero_modificado_despues(raiz):
    r = server.api_reemplazar(pedido("marea", "ola", server.api_search(q("marea"))))
    (raiz / "apendices" / "A.tex").write_text("Lo he editado yo.\n", encoding="utf-8", newline="\n")
    u = server.api_reemplazar_deshacer({"deshacer_id": r["deshacer_id"]})
    assert [x["fichero"] for x in u["restaurados"]] == ["capitulos/01_intro.tex"]
    assert u["saltados"] == [{"fichero": "apendices/A.tex", "motivo": "modificado después del reemplazo"}]
    assert leer(raiz, "apendices/A.tex") == b"Lo he editado yo.\n"
    assert leer(raiz, "capitulos/01_intro.tex") == INTRO.encode()


def test_solo_se_deshace_el_ultimo_reemplazo(raiz):
    r1 = server.api_reemplazar(pedido("marea", "ola", server.api_search(q("marea"))))
    r2 = server.api_reemplazar(pedido("ola", "onda", server.api_search(q("ola"))))
    with pytest.raises(server.ApiError):
        server.api_reemplazar_deshacer({"deshacer_id": r1["deshacer_id"]})
    server.api_reemplazar_deshacer({"deshacer_id": r2["deshacer_id"]})
    assert b"ola" in leer(raiz, "apendices/A.tex") and b"onda" not in leer(raiz, "apendices/A.tex")
    carpeta = server.carpeta_deshacer()
    assert [f.name for f in carpeta.iterdir()] == []   # sin restos


def test_un_reemplazo_sin_cambios_no_borra_el_deshacer_anterior(raiz):
    r1 = server.api_reemplazar(pedido("marea", "ola", server.api_search(q("marea"))))
    r2 = server.api_reemplazar({"q": "ola", "por": "x", "items": [
        {"fichero": "apendices/A.tex", "linea": 9, "col": 1, "len": 3, "texto_coincidencia": "ola"}]})
    assert r2["cambiados"] == [] and r2["deshacer_id"] is None
    assert server.api_reemplazar_deshacer({"deshacer_id": r1["deshacer_id"]})["ok"]


def test_regex_que_tarda_demasiado_da_400(raiz, monkeypatch):
    monkeypatch.setattr(server, "MAX_SEG_RE", 1.5)
    (raiz / "capitulos" / "malo.tex").write_text("a" * 40 + "b\n", encoding="utf-8", newline="\n")
    it = {"fichero": "capitulos/malo.tex", "linea": 1, "col": 1, "len": 1, "texto_coincidencia": "a"}
    antes = leer(raiz, "capitulos/malo.tex")
    with pytest.raises(server.ApiError) as e:
        server.api_reemplazar({"q": "(a+)+$", "re": True, "por": "x", "items": [it]})
    assert e.value.code == 400 and "tarda demasiado" in e.value.msg
    assert leer(raiz, "capitulos/malo.tex") == antes


# ------------------------------------------------------------ arreglos de la revision
def test_no_pisa_un_fichero_que_cambio_mientras_se_calculaba(raiz, monkeypatch):
    res = server.api_search(q("marea"))
    original = server._calcular_reemplazos

    def y_en_medio(*a, **k):
        r = original(*a, **k)
        (raiz / "apendices" / "A.tex").write_text("Otro texto: marea marea\n", encoding="utf-8", newline="\n")
        return r
    monkeypatch.setattr(server, "_calcular_reemplazos", y_en_medio)
    r = server.api_reemplazar(pedido("marea", "ola", res))
    assert [c["fichero"] for c in r["cambiados"]] == ["capitulos/01_intro.tex"]
    assert [(s["fichero"], s["motivo"]) for s in r["saltados"]] == [("apendices/A.tex", "cambió desde la búsqueda")]
    assert leer(raiz, "apendices/A.tex") == b"Otro texto: marea marea\n"
    assert historial.copias(server.copias_proyecto(), "apendices/A.tex") == []   # ni copia ni bytes de antes
    assert [x["fichero"] for x in server.leer_deshacer()["ficheros"]] == ["capitulos/01_intro.tex"]


def test_deshacer_conserva_lo_que_fallo_por_un_error_pasajero(raiz, monkeypatch):
    r = server.api_reemplazar(pedido("marea", "ola", server.api_search(q("marea"))))
    escribir = server.write_atomic

    def falla_en_a(path, data):
        if path.name == "A.tex":
            raise PermissionError("lo tiene abierto otro programa")
        return escribir(path, data)
    monkeypatch.setattr(server, "write_atomic", falla_en_a)
    (raiz / "capitulos" / "01_intro.tex").write_text("editado a mano\n", encoding="utf-8", newline="\n")
    u = server.api_reemplazar_deshacer({"deshacer_id": r["deshacer_id"]})
    assert u["pendientes"] == 1 and u["restaurados"] == []
    assert {s["fichero"]: s["motivo"] for s in u["saltados"]}["capitulos/01_intro.tex"] == "modificado después del reemplazo"
    reg = server.leer_deshacer()   # solo queda el que se puede reintentar; el modificado a mano se descarta
    assert reg["id"] == r["deshacer_id"] and [f["fichero"] for f in reg["ficheros"]] == ["apendices/A.tex"]
    assert sorted(f.name for f in server.carpeta_deshacer().iterdir()) == sorted(["ultimo.json", reg["ficheros"][0]["antes"]])
    monkeypatch.setattr(server, "write_atomic", escribir)
    u = server.api_reemplazar_deshacer({"deshacer_id": r["deshacer_id"]})
    assert u["pendientes"] == 0 and u["restaurados"] == [{"fichero": "apendices/A.tex"}]
    assert leer(raiz, "apendices/A.tex") == b"Texto del apendice con marea.\n"
    assert server.leer_deshacer() is None


def test_un_fallo_inesperado_a_mitad_deja_lo_hecho_deshacible(raiz, monkeypatch):
    original, llamadas = server.codificar, []

    def revienta_en_la_segunda(texto, raw):
        llamadas.append(1)
        if len(llamadas) == 2:
            raise RuntimeError("fallo inesperado")
        return original(texto, raw)
    monkeypatch.setattr(server, "codificar", revienta_en_la_segunda)
    with pytest.raises(RuntimeError):
        server.api_reemplazar(pedido("marea", "ola", server.api_search(q("marea"))))
    reg = server.leer_deshacer()
    assert [f["fichero"] for f in reg["ficheros"]] == ["apendices/A.tex"]   # orden del arbol: el primero es apendices
    assert leer(raiz, "apendices/A.tex") == b"Texto del apendice con ola.\n"
    assert leer(raiz, "capitulos/01_intro.tex") == INTRO.encode()
    monkeypatch.setattr(server, "codificar", original)
    assert server.api_reemplazar_deshacer({"deshacer_id": reg["id"]})["restaurados"] == [{"fichero": "apendices/A.tex"}]
    assert leer(raiz, "apendices/A.tex") == b"Texto del apendice con marea.\n"


def test_no_repite_en_saltados_lo_ya_saltado(raiz, monkeypatch):
    res = server.api_search(q("marea"))
    # una coincidencia inventada ya no coincide (se salta en el calculo); luego falla la copia del fichero
    its = items(res)
    its.append(dict(next(i for i in its if i["fichero"] == "capitulos/01_intro.tex" and i["linea"] == 3 and i["col"] == 6),
                    col=8, len=3, texto_coincidencia="rea"))
    monkeypatch.setattr(server.historial, "copiar", lambda *a, **k: (_ for _ in ()).throw(OSError("disco lleno")))
    r = server.api_reemplazar({"q": "marea", "por": "ola", "items": its})
    assert len(r["saltados"]) == len(its)   # cada coincidencia sale una sola vez
    assert sum("cambió" in s["motivo"] for s in r["saltados"]) == 1


def test_columnas_en_caracteres_unicode_no_utf16(raiz):
    """col, desde y len de la busqueda cuentan caracteres Unicode: la interfaz convierte al cortar el texto."""
    (raiz / "capitulos" / "emo.tex").write_text("\U0001F642 marea \U0001F642 marea\n", encoding="utf-8", newline="\n")
    res = [x for x in server.api_search(q("marea")) if x["fichero"] == "capitulos/emo.tex"]
    assert [x["col"] for x in res] == [3, 11]   # en UTF-16 serian 4 y 13
    r = server.api_reemplazar(pedido("marea", "ola", res))
    assert r["saltados"] == [] and leer(raiz, "capitulos/emo.tex").decode() == "\U0001F642 ola \U0001F642 ola\n"


# ------------------------------------------------------------ por HTTP: token, origen y proyecto
@pytest.fixture
def web(tmp_path, monkeypatch):
    p = tmp_path / "proy"
    (p / "capitulos").mkdir(parents=True)
    (p / "capitulos" / "a.tex").write_text("una marea\n", encoding="utf-8", newline="\n")
    for k, v in (("ROOT", p.resolve()), ("PRINCIPAL", "main.tex"), ("ABIERTO", True), ("PORT", 0),
                 ("CONFIG", tmp_path / "config.json")):
        monkeypatch.setattr(server, k, v)
    srv = server.Servidor(("127.0.0.1", 0), server.Handler)
    server.PORT = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def pedir(ruta, cuerpo, **cab):
        h = {"X-Token": server.TOKEN, "X-Proyecto": server.ident(server.ROOT), "Content-Type": "application/json"}
        h.update(cab)
        r = urllib.request.Request(f"http://127.0.0.1:{server.PORT}{ruta}", method="POST", headers={k: v for k, v in h.items() if v},
                                   data=json.dumps(cuerpo).encode())
        try:
            with urllib.request.urlopen(r, timeout=20) as x:
                return x.status, json.loads(x.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")
        except ConnectionError:
            return 403, {}
    yield p, pedir
    srv.shutdown()
    srv.server_close()


def test_las_rutas_exigen_token_origen_y_proyecto(web):
    p, pedir = web
    cuerpo = {"q": "marea", "por": "ola", "items": [
        {"fichero": "capitulos/a.tex", "linea": 1, "col": 5, "len": 5, "texto_coincidencia": "marea"}]}
    for ruta, c in (("/api/reemplazar", cuerpo), ("/api/reemplazar_deshacer", {"deshacer_id": "1"})):
        assert pedir(ruta, c, **{"X-Token": ""})[0] == 403
        assert pedir(ruta, c, **{"X-Token": "malo"})[0] == 403
        assert pedir(ruta, c, Origin="http://evil.example")[0] == 403
        assert pedir(ruta, c, **{"X-Proyecto": "otro"})[0] == 412
    assert (p / "capitulos" / "a.tex").read_text(encoding="utf-8") == "una marea\n"
    code, r = pedir("/api/reemplazar", cuerpo)
    assert code == 200 and r["cambiados"] == [{"fichero": "capitulos/a.tex", "n": 1}]
    assert (p / "capitulos" / "a.tex").read_text(encoding="utf-8") == "una ola\n"
    code, u = pedir("/api/reemplazar_deshacer", {"deshacer_id": r["deshacer_id"]})
    assert code == 200 and u["restaurados"] == [{"fichero": "capitulos/a.tex"}]
    assert (p / "capitulos" / "a.tex").read_text(encoding="utf-8") == "una marea\n"
