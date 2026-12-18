"""Reemplazo con expresion regular en un proceso aparte: si tarda demasiado, server.py lo mata."""
import json
import re
import sys

import reemplazar

d = json.load(sys.stdin)
patron = re.compile(d["patron"], d["flags"])
print(json.dumps(reemplazar.resolver(patron, reemplazar.plantilla(d["por"], True, patron.groups), d["tareas"])))
