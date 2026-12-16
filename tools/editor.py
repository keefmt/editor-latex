#!/usr/bin/env python3
"""Lanzador del editor de la tesis.

Uso: py tools\\editor.py [--port 8765] [--no-browser]
No hay tools/editor/__init__.py: el nombre `editor` chocaria con este fichero,
asi que se inserta tools/editor en sys.path y se importa `server` directamente.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "editor"))

import server  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="Editor local de la tesis")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true", help="no abrir el navegador")
    a = ap.parse_args()
    if sys.platform == "win32":
        # Si el proceso padre ignoraba Ctrl+C, ese estado se hereda: reactivarlo
        import ctypes
        ctypes.windll.kernel32.SetConsoleCtrlHandler(None, False)
    return server.main(a.port, not a.no_browser)


if __name__ == "__main__":
    sys.exit(main())
