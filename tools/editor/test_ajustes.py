"""Ajustes: esquema, validación, valores por defecto, fichero corrupto, escritura atómica, token y MiKTeX."""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ajustes  # noqa: E402
import build  # noqa: E402
import diagnostico  # noqa: E402
import historial  # noqa: E402
import server  # noqa: E402
from proyectos import Fallo  # noqa: E402
from test_proyectos import DOC, ed  # noqa: E402,F401


# ------------------------------------------------------------ esquema y valores por defecto
def test_los_valores_por_defecto_son_los_de_antes(monkeypatch):
    monkeypatch.delenv("EDITOR_TIMEOUT", raising=False)
    d = ajustes.por_defecto()
    assert d["tema"] == "sistema" and d["letra"] == 14 and d["ancho"] == "90"
    assert d["ajuste_linea"] is True and d["tabulador"] == 4 and d["sangria"] == 2 and d["corrector"] is True
    assert d["eq_previa"] is True and d["diagnostico_refs"] is True
    assert d["autoguardado"] is True and d["autoguardado_espera"] == 2.5
    assert d["compilacion_max"] == build._tiempo_maximo() == 300 and d["sumatra"] == ""
    assert d["historial_cada"] == historial.CADA and d["historial_copias"] == historial.RECIENTES
    assert d["bib_cada"] == 10


def test_esquema_completo():
    for k, e in ajustes.ESQUEMA.items():
        assert e["tipo"] in ("opcion", "entero", "decimal", "si_no", "ruta") and e["etq"], k
        assert ajustes.normalizar(k, e["def"]) == e["def"], k   # el de por defecto siempre vale
        if e["tipo"] in ("entero", "decimal"):
            assert e["min"] <= e["def"] <= e["max"], k
        if e["tipo"] == "opcion":
            assert e["def"] in e["opciones"], k


def test_sin_ajustes_guardados_todo_por_defecto():
    assert ajustes.leer({}) == ajustes.por_defecto()
    assert ajustes.leer({"recientes": []}) == ajustes.por_defecto()


# ------------------------------------------------------------ validación
@pytest.mark.parametrize("clave,valor", [
    ("tema", "azul"), ("letra", 12), ("letra", 19), ("letra", 14.5), ("letra", True), ("letra", "catorce"),
    ("ancho", "70"), ("ajuste_linea", "sí"), ("diagnostico_refs", "sí"), ("diagnostico_refs", 1), ("tabulador", 0), ("autoguardado_espera", 0.5),
    ("compilacion_max", 59), ("compilacion_max", 3601), ("sumatra", "SumatraPDF.exe"), ("sumatra", 3), ("sumatra", "\\\\equipo\\c\\Sumatra.exe"),
    ("bib_cada", None), ("no_existe", 1)])
def test_valores_invalidos_se_rechazan_en_espanol(clave, valor):
    with pytest.raises(Fallo) as e:
        ajustes.validar({clave: valor})
    assert str(e.value).endswith(".") and str(e.value)[0].isupper()


def test_normaliza_numeros_y_rutas(tmp_path):
    exe = tmp_path / "Sumatra.exe"
    exe.write_bytes(b"MZ")
    assert ajustes.validar({"letra": "16", "ancho": 100, "autoguardado_espera": "4,5", "sumatra": f'"{exe}"'}) == \
        {"letra": 16, "ancho": "100", "autoguardado_espera": 4.5, "sumatra": str(exe)}
    assert ajustes.validar({"sumatra": "  "}) == {"sumatra": ""}
    with pytest.raises(Fallo, match="no existe"):
        ajustes.validar({"sumatra": str(tmp_path / "otro.exe")})
    no_exe = tmp_path / "a.txt"
    no_exe.write_text("x")
    with pytest.raises(Fallo, match=".exe"):
        ajustes.validar({"sumatra": str(no_exe)})


def test_uno_invalido_y_no_se_aplica_ninguno():
    cfg = {"ajustes": {"letra": 16}}
    with pytest.raises(Fallo):
        ajustes.aplicar(cfg, {"letra": 17, "tema": "azul"})
    assert cfg == {"ajustes": {"letra": 16}}


def test_solo_se_guarda_lo_que_difiere_del_valor_por_defecto():
    cfg = {"recientes": [1]}
    ajustes.aplicar(cfg, {"letra": 16, "tema": "sistema"})
    assert cfg == {"recientes": [1], "ajustes": {"letra": 16}}
    ajustes.aplicar(cfg, {"letra": 14})
    assert cfg == {"recientes": [1]}
    ajustes.aplicar(cfg, {"tema": "oscuro"})
    assert ajustes.restablecer(cfg) == ajustes.por_defecto() and cfg == {"recientes": [1]}


# ------------------------------------------------------------ fichero corrupto o editado a mano
@pytest.mark.parametrize("cfg", [{"ajustes": "basura"}, {"ajustes": None}, {"ajustes": []}, "no es un dict"])
def test_ajustes_ilegibles_dan_los_de_por_defecto(cfg):
    assert ajustes.leer(cfg) == ajustes.por_defecto()


def test_valores_guardados_invalidos_se_ignoran_uno_a_uno():
    v = ajustes.leer({"ajustes": {"letra": 99, "tema": "oscuro", "otra_cosa": 1, "sumatra": "relativa.exe"}})
    assert v == {**ajustes.por_defecto(), "tema": "oscuro"}
    # una ruta que no existe ahora (unidad desconectada) no se pierde al leer
    assert ajustes.leer({"ajustes": {"sumatra": "Z:\\no\\existe.exe"}})["sumatra"] == "Z:\\no\\existe.exe"


def test_config_json_corrupto(ed, monkeypatch):   # noqa: F811
    server.CONFIG.write_text("{esto no es json", encoding="utf-8")
    code, r = ed("GET", "/api/ajustes")
    assert code == 200 and r["valores"] == ajustes.por_defecto() and r["guardados"] == []
    assert server.ajuste("compilacion_max") == 300


# ------------------------------------------------------------ endpoints
def test_get_y_post(ed):   # noqa: F811
    code, r = ed("GET", "/api/ajustes")
    assert code == 200 and r["valores"] == ajustes.por_defecto() and r["proyecto"] is None
    assert set(r["esquema"]) == set(ajustes.ESQUEMA)
    assert not server.CONFIG.exists()   # leer no escribe nada
    code, r = ed("POST", "/api/ajustes", {"ajustes": {"letra": 16, "tema": "oscuro"}})
    assert code == 200 and r["valores"]["letra"] == 16 and r["guardados"] == ["letra", "tema"]
    guardado = json.loads(server.CONFIG.read_text(encoding="utf-8"))
    assert guardado["ajustes"] == {"letra": 16, "tema": "oscuro"}
    code, r = ed("GET", "/api/ajustes")   # persiste: se lee del fichero
    assert r["valores"]["tema"] == "oscuro"


def test_post_invalido_no_guarda_nada(ed):   # noqa: F811
    server.CONFIG.write_text(json.dumps({"recientes": [], "ajustes": {"letra": 15}}), encoding="utf-8")
    antes = server.CONFIG.read_bytes()
    code, r = ed("POST", "/api/ajustes", {"ajustes": {"letra": 16, "compilacion_max": 5}})
    assert code == 400 and "entre 60 y 3600" in r["error"]
    assert server.CONFIG.read_bytes() == antes
    code, r = ed("POST", "/api/ajustes", {"ajustes": ["letra"]})
    assert code == 400 and server.CONFIG.read_bytes() == antes


def test_restablecer_conserva_lo_demas(ed):   # noqa: F811
    server.CONFIG.write_text(json.dumps({"recientes": [], "python_figuras": "x", "ajustes": {"letra": 15}}),
                             encoding="utf-8")
    code, r = ed("POST", "/api/ajustes", {"restablecer": True, "ajustes": {"letra": 16}})
    assert code == 400
    code, r = ed("POST", "/api/ajustes", {"restablecer": True})
    assert code == 200 and r["valores"] == ajustes.por_defecto()
    assert json.loads(server.CONFIG.read_text(encoding="utf-8")) == {"recientes": [], "python_figuras": "x"}


def test_escritura_atomica(ed, monkeypatch):   # noqa: F811
    server.CONFIG.write_text(json.dumps({"ajustes": {"letra": 15}}), encoding="utf-8")
    antes = server.CONFIG.read_bytes()

    def falla(*a, **k):
        raise OSError("disco lleno")
    monkeypatch.setattr(server.os, "replace", falla)
    code, _ = ed("POST", "/api/ajustes", {"ajustes": {"letra": 17}})
    assert code == 500
    assert server.CONFIG.read_bytes() == antes   # el fichero de antes, entero
    assert [f.name for f in server.CONFIG.parent.iterdir() if f.name.startswith(".tmp_ed_")] == []   # sin restos


def _sin_token(metodo, ruta, cabeceras, cuerpo=None):
    r = urllib.request.Request(f"http://127.0.0.1:{server.PORT}{ruta}", method=metodo, headers=cabeceras,
                               data=None if cuerpo is None else json.dumps(cuerpo).encode())
    try:
        with urllib.request.urlopen(r, timeout=10) as x:
            return x.status
    except urllib.error.HTTPError as e:
        return e.code
    except ConnectionError:   # rechazada antes de leer el cuerpo: tampoco ha entrado
        return 403


def test_token_y_origen(ed):   # noqa: F811
    assert _sin_token("GET", "/api/ajustes", {}) == 403
    assert _sin_token("POST", "/api/ajustes", {"X-Token": "malo"}, {"ajustes": {"letra": 16}}) == 403
    assert _sin_token("POST", "/api/ajustes", {"X-Token": server.TOKEN, "Origin": "http://evil.example"},
                      {"ajustes": {"letra": 16}}) == 403
    assert _sin_token("POST", "/api/miktex_autoinstalar", {"X-Token": "malo"}, {"confirmado": True}) == 403
    assert not server.CONFIG.exists()


# ------------------------------------------------------------ documento principal del proyecto
def test_documento_principal(ed, tmp_path):   # noqa: F811
    proy = tmp_path / "p"
    proy.mkdir()
    (proy / "articulo.tex").write_text(DOC, encoding="utf-8")
    (proy / "otro.tex").write_text(DOC, encoding="utf-8")
    code, r = ed("POST", "/api/proyecto_abrir", {"ruta": str(proy), "principal": "articulo.tex"})
    assert code == 200
    pid = r["id"]
    code, r = ed("GET", "/api/ajustes", proyecto=pid)
    assert r["proyecto"]["principal"] == "articulo.tex" and set(r["proyecto"]["candidatos"]) == {"articulo.tex", "otro.tex"}
    code, r = ed("GET", "/api/ajustes", proyecto="otra_pestana")
    assert r["proyecto"] is None
    code, r = ed("POST", "/api/ajustes", {"principal": "nada.tex"}, proyecto=pid)
    assert code == 400 and server.PRINCIPAL == "articulo.tex"
    code, r = ed("POST", "/api/ajustes", {"principal": "otro.tex", "ajustes": {"letra": 99}}, proyecto=pid)
    assert code == 400 and server.PRINCIPAL == "articulo.tex"   # un ajuste inválido: tampoco cambia el principal
    code, r = ed("POST", "/api/ajustes", {"principal": "otro.tex"}, proyecto="otra_pestana")
    assert code == 412 and server.PRINCIPAL == "articulo.tex"
    code, r = ed("POST", "/api/ajustes", {"principal": "otro.tex"}, proyecto=pid)
    assert code == 200 and server.PRINCIPAL == "otro.tex" and r["proyecto"]["principal"] == "otro.tex"
    rec = json.loads(server.CONFIG.read_text(encoding="utf-8"))["recientes"][0]
    assert rec == {"ruta": str(proy.resolve()), "principal": "otro.tex"}


# ------------------------------------------------------------ los ajustes llegan a quien los usa
def test_tiempo_de_compilacion_y_copias_usan_los_ajustes(ed, monkeypatch):   # noqa: F811
    visto = {}
    monkeypatch.setattr(server, "run_proc", lambda cmd, timeout, env=None, **k: visto.update(t=timeout, env=env) or (0, "", ""))
    tope = lambda: 900 + 6 * max(0, server.ajuste("compilacion_max") - 300)   # noqa: E731
    server.py_tool("build.py", timeout=tope())
    assert visto["t"] == 900 and visto["env"]["EDITOR_TIMEOUT"] == "300"   # por defecto, igual que antes
    ed("POST", "/api/ajustes", {"ajustes": {"compilacion_max": 600, "historial_cada": 60, "historial_copias": 10}})
    server.py_tool("build.py", timeout=tope())
    assert visto["t"] == 2700 and visto["env"]["EDITOR_TIMEOUT"] == "600"
    llamado = {}
    monkeypatch.setattr(server.historial, "copiar", lambda *a, **k: llamado.update(k))
    server.copia_automatica("a.tex", b"x")
    assert llamado["cada"] == 60 and llamado["recientes"] == 10


@pytest.mark.parametrize("valor,esperado", [(None, 300), ("600", 600), ("5", 300), ("abc", 300)])
def test_build_lee_el_tiempo_maximo(monkeypatch, valor, esperado):
    if valor is None:
        monkeypatch.delenv("EDITOR_TIMEOUT", raising=False)
    else:
        monkeypatch.setenv("EDITOR_TIMEOUT", valor)
    assert build._tiempo_maximo() == esperado


def test_historial_respeta_cada_y_recientes(tmp_path):
    t0 = 1_700_000_000
    assert historial.copiar(tmp_path, "a.tex", b"1", ahora=t0, cada=60)
    assert not historial.copiar(tmp_path, "a.tex", b"2", ahora=t0 + 59, cada=60)
    assert historial.copiar(tmp_path, "a.tex", b"2", ahora=t0 + 61, cada=60)


def test_sumatra_usa_la_ruta_del_ajuste(ed, monkeypatch, tmp_path):   # noqa: F811
    exe = tmp_path / "Visor.exe"
    exe.write_bytes(b"MZ")
    ed("POST", "/api/ajustes", {"ajustes": {"sumatra": str(exe)}})
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / "main.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")
    monkeypatch.setattr(server, "ROOT", tmp_path)
    monkeypatch.setattr(server, "pdf_completo", lambda p: True)
    lanzado = []
    monkeypatch.setattr(server.subprocess, "Popen", lambda cmd, **k: lanzado.append(cmd))
    assert server.api_sumatra() == {"ok": True} and lanzado[0][0] == str(exe)


# ------------------------------------------------------------ MiKTeX AutoInstall
def test_miktex_exige_confirmacion(ed, monkeypatch):   # noqa: F811
    ejecutado = []
    monkeypatch.setattr(diagnostico, "_ejecutar", lambda cmd: ejecutado.append(cmd) or (0, ""))
    code, r = ed("POST", "/api/miktex_autoinstalar", {})
    assert code == 400 and "confirmar" in r["error"] and ejecutado == []
    code, r = ed("POST", "/api/miktex_autoinstalar", {"confirmado": "sí"})
    assert code == 400 and ejecutado == []


def test_miktex_arreglar(ed, monkeypatch):   # noqa: F811
    estado = {"valor": "2"}
    ordenes = []

    def ejecutar(cmd):
        ordenes.append(cmd[1:])
        if cmd[1] == "--set-config-value":
            estado["valor"] = cmd[2].split("=")[1]
            return 0, ""
        return 0, estado["valor"]
    monkeypatch.setattr(diagnostico, "_buscar", lambda exe, raiz=None: "C:\\MiKTeX\\initexmf.exe")
    monkeypatch.setattr(diagnostico, "_ejecutar", ejecutar)
    code, r = ed("POST", "/api/miktex_autoinstalar", {"confirmado": True})
    assert code == 200 and r["ok"] and r["fila"]["estado"] == "ok"
    assert ordenes == [["--set-config-value", "[MPM]AutoInstall=1"], ["--show-config-value", "[MPM]AutoInstall"]]


def test_miktex_sin_initexmf_o_rechazado(monkeypatch):
    monkeypatch.setattr(diagnostico, "_buscar", lambda exe, raiz=None: None)
    r = diagnostico.arreglar_autoinstalar()
    assert not r["ok"] and "initexmf" in r["mensaje"]
    monkeypatch.setattr(diagnostico, "_buscar", lambda exe, raiz=None: "initexmf")
    monkeypatch.setattr(diagnostico, "_ejecutar", lambda cmd: (1, "acceso denegado") if "--set-config-value" in cmd else (0, "2"))
    r = diagnostico.arreglar_autoinstalar()
    assert not r["ok"] and "acceso denegado" in r["mensaje"] and r["fila"]["estado"] == "aviso"


def test_cambiar_principal_no_pisa_otro_proyecto_abierto_entretanto(tmp_path, monkeypatch):
    a, b = tmp_path / "a", tmp_path / "b"
    for d in (a, b):
        d.mkdir()
    monkeypatch.setattr(server, "ROOT", b)
    monkeypatch.setattr(server, "PRINCIPAL", "main.tex")
    monkeypatch.setattr(server, "ABIERTO", True)
    with pytest.raises(server.ApiError) as e:
        server.abrir_proyecto(a, "otro.tex", solo_si=server.ident(a))   # la pestaña de A llega tarde
    assert e.value.code == 412 and server.ROOT == b


def test_si_no_se_puede_guardar_config_el_principal_vuelve(ed, tmp_path, monkeypatch):   # noqa: F811
    proy = tmp_path / "p"
    proy.mkdir()
    for n in ("articulo.tex", "otro.tex"):
        (proy / n).write_text(DOC, encoding="utf-8")
    code, r = ed("POST", "/api/proyecto_abrir", {"ruta": str(proy), "principal": "articulo.tex"})
    pid = r["id"]

    def falla(*a, **k):
        raise OSError("disco lleno")
    monkeypatch.setattr(server, "write_atomic", falla)
    code, _ = ed("POST", "/api/ajustes", {"principal": "otro.tex"}, proyecto=pid)
    assert code == 500 and server.PRINCIPAL == "articulo.tex"


def test_diagnostico_refs_es_un_si_no_con_etiqueta():
    e = ajustes.ESQUEMA["diagnostico_refs"]
    assert e["tipo"] == "si_no" and e["def"] is True and e["etq"] == "Diagnóstico de referencias mientras escribes"
    assert ajustes.normalizar("diagnostico_refs", False) is False
