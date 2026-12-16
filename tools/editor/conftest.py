"""Los tests nunca escriben en las copias automaticas de verdad."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import server  # noqa: E402


@pytest.fixture(autouse=True)
def copias_de_prueba(tmp_path_factory, monkeypatch):
    monkeypatch.setattr(server, "COPIAS", tmp_path_factory.mktemp("copias"))
