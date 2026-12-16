"""Busqueda con expresion regular en un proceso aparte: si tarda demasiado, server.py lo mata."""
import json
import re
import sys
from pathlib import Path

import server

d = json.load(sys.stdin)
patron, res = re.compile(d["patron"], d["flags"]), []
for rel, ruta in d["ficheros"]:
    try:
        t = server.decode(Path(ruta).read_bytes())
    except OSError:
        continue
    if server.buscar_en_texto(t, patron, rel, res):
        break
print(json.dumps(res))
