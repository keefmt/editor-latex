"""Ajustes de la aplicación: un solo esquema con tipo, valor por defecto y límites.

Se guardan en config.json, bajo la clave "ajustes", y solo los que difieren del valor por defecto:
sin ajustes guardados la aplicación se comporta exactamente igual que antes de existir esta pantalla.
Este módulo no lee ni escribe ficheros: server.py le pasa el dict de config.json.
"""
import os
from pathlib import Path

from proyectos import Fallo

# tipo: "opcion" (valor de una lista), "entero", "decimal", "si_no" o "ruta" (un .exe; vacío = el de siempre)
ESQUEMA = {
    "tema": {"tipo": "opcion", "def": "sistema", "opciones": ["sistema", "claro", "oscuro"],
             "etq": "Tema"},
    "letra": {"tipo": "entero", "def": 14, "min": 13, "max": 18, "etq": "Tamaño de letra"},
    "ancho": {"tipo": "opcion", "def": "90", "opciones": ["80", "90", "100", "completo"],
              "etq": "Ancho del texto"},
    "ajuste_linea": {"tipo": "si_no", "def": True, "etq": "Ajuste de línea"},
    "tabulador": {"tipo": "entero", "def": 4, "min": 1, "max": 8, "etq": "Ancho del tabulador"},
    "sangria": {"tipo": "entero", "def": 2, "min": 1, "max": 8, "etq": "Sangría"},
    "corrector": {"tipo": "si_no", "def": True, "etq": "Corrector ortográfico"},
    "eq_previa": {"tipo": "si_no", "def": True, "etq": "Vista previa de ecuaciones"},
    "diagnostico_refs": {"tipo": "si_no", "def": True, "etq": "Diagnóstico de referencias mientras escribes"},
    "autoguardado": {"tipo": "si_no", "def": True, "etq": "Autoguardado"},
    "autoguardado_espera": {"tipo": "decimal", "def": 2.5, "min": 1, "max": 30,
                            "etq": "Espera del autoguardado (segundos)"},
    "compilacion_max": {"tipo": "entero", "def": 300, "min": 60, "max": 3600,
                        "etq": "Tiempo máximo de compilación (segundos)"},
    "sumatra": {"tipo": "ruta", "def": "", "etq": "Ruta de SumatraPDF"},
    "historial_cada": {"tipo": "entero", "def": 600, "min": 60, "max": 3600,
                       "etq": "Copia automática de cada fichero (segundos)"},
    "historial_copias": {"tipo": "entero", "def": 100, "min": 10, "max": 1000,
                         "etq": "Copias automáticas que se conservan siempre"},
    "bib_cada": {"tipo": "entero", "def": 10, "min": 3, "max": 120,
                 "etq": "Vigilar el .bib cada (segundos)"},
}


def por_defecto():
    return {k: e["def"] for k, e in ESQUEMA.items()}


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def normalizar(clave, valor, comprobar=True):
    """-> el valor limpio, o Fallo con un mensaje en español. comprobar=False no mira el disco (al leer lo guardado:
    una unidad desconectada no debe borrar el ajuste ni hacer esperar)."""
    e = ESQUEMA.get(clave)
    if e is None:
        raise Fallo(f"No existe el ajuste «{clave}».")
    etq, t = e["etq"], e["tipo"]
    if t == "opcion":
        if isinstance(valor, int) and not isinstance(valor, bool):
            valor = str(valor)
        if valor not in e["opciones"]:
            raise Fallo(f"{etq}: elige uno de estos valores: {', '.join(e['opciones'])}.")
        return valor
    if t == "si_no":
        if not isinstance(valor, bool):
            raise Fallo(f"{etq}: debe ser sí o no.")
        return valor
    if t in ("entero", "decimal"):
        if isinstance(valor, str):
            try:
                valor = float(valor.strip().replace(",", "."))
            except ValueError:
                raise Fallo(f"{etq}: escribe un número.") from None
        if not _num(valor) or valor != valor:
            raise Fallo(f"{etq}: escribe un número.")
        if t == "entero":
            if valor != int(valor):
                raise Fallo(f"{etq}: escribe un número entero.")
            valor = int(valor)
        else:
            valor = round(float(valor), 1)
        if not e["min"] <= valor <= e["max"]:
            raise Fallo(f"{etq}: debe estar entre {e['min']} y {e['max']}.")
        return valor
    # ruta
    if not isinstance(valor, str):
        raise Fallo(f"{etq}: escribe una ruta.")
    valor = valor.strip().strip('"')   # «Copiar como ruta de acceso» la pone entre comillas
    if not valor:
        return ""
    if valor.startswith(("\\\\", "//")):
        raise Fallo(f"{etq}: el programa debe estar en este equipo, no en una carpeta de red.")
    if not os.path.isabs(valor):
        raise Fallo(f"{etq}: la ruta debe ser completa, por ejemplo C:\\Programas\\SumatraPDF\\SumatraPDF.exe.")
    if not valor.lower().endswith(".exe"):
        raise Fallo(f"{etq}: debe ser un programa .exe.")
    if comprobar and not Path(valor).is_file():
        raise Fallo(f"{etq}: no existe {valor}.")
    return valor


def validar(cambios):
    """-> dict con los cambios limpios. Si uno es inválido, Fallo y no vale ninguno."""
    if not isinstance(cambios, dict):
        raise Fallo("Los ajustes deben enviarse como un objeto.")
    return {k: normalizar(k, v) for k, v in cambios.items()}


def guardados(cfg):
    """Los ajustes guardados que siguen siendo válidos. Un config.json estropeado o a mano no rompe nada:
    lo que no vale se ignora y queda el valor por defecto."""
    g = cfg.get("ajustes") if isinstance(cfg, dict) else None
    if not isinstance(g, dict):
        return {}
    res = {}
    for k, v in g.items():
        if k not in ESQUEMA:
            continue
        try:
            res[k] = normalizar(k, v, comprobar=False)
        except Fallo:
            pass
    return res


def leer(cfg):
    """Todos los ajustes: los guardados y, para el resto, el valor por defecto."""
    return {**por_defecto(), **guardados(cfg)}


def aplicar(cfg, cambios):
    """Valida cambios y los deja en cfg. Solo guarda lo que difiere del valor por defecto. -> todos los ajustes."""
    limpios = validar(cambios)
    nuevos = {**guardados(cfg), **limpios}
    nuevos = {k: v for k, v in nuevos.items() if v != ESQUEMA[k]["def"]}
    if nuevos:
        cfg["ajustes"] = nuevos
    else:
        cfg.pop("ajustes", None)
    return leer(cfg)


def restablecer(cfg):
    cfg.pop("ajustes", None)
    return leer(cfg)
