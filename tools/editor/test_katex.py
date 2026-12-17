"""KaTeX (vista previa de ecuaciones): el servidor sirve los ficheros con el tipo correcto y el vendor está completo."""
import sys
import threading
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import server  # noqa: E402

KATEX = Path(server.STATIC) / "vendor" / "katex"


@pytest.fixture
def url(monkeypatch):
    srv = server.Servidor(("127.0.0.1", 0), server.Handler)
    monkeypatch.setattr(server, "PORT", srv.server_address[1])
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def pedir(url, ruta):
    with urllib.request.urlopen(url + ruta, timeout=10) as x:
        return x.status, x.headers.get("Content-Type"), x.read()


def test_sirve_katex_js_css_y_fuente(url):
    st, ct, cuerpo = pedir(url, "/static/vendor/katex/katex.min.js")
    assert st == 200 and ct.startswith("text/javascript") and b"katex" in cuerpo[:200000]
    st, ct, _ = pedir(url, "/static/vendor/katex/katex.min.css")
    assert st == 200 and ct.startswith("text/css")
    st, ct, fuente = pedir(url, "/static/vendor/katex/fonts/KaTeX_Main-Regular.woff2")
    assert st == 200 and ct == "font/woff2" and fuente[:4] == b"wOF2"


def test_vendor_completo():
    assert (KATEX / "VERSION").read_text(encoding="utf-8").split()[0] == "0.19.1"
    assert "MIT" in (KATEX / "LICENSE").read_text(encoding="utf-8")
    fuentes = {m for m in (KATEX / "katex.min.css").read_text(encoding="utf-8").split("fonts/")[1:]}
    nombres = {f.split(")")[0] for f in fuentes if f.split(")")[0].endswith(".woff2")}
    assert len(nombres) == 20
    assert all((KATEX / "fonts" / n).is_file() for n in nombres)
