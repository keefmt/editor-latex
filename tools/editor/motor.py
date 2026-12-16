"""Cambiar el motor del documento (LuaLaTeX o pdfLaTeX) y adaptar su preambulo."""
import re

from capitulos import Fallo, leer_si_importa

NOMBRES = {"lualatex": "LuaLaTeX", "pdflatex": "pdfLaTeX"}
# Misma regla que motor() de tools/build.py
RE_MOTOR = re.compile(r"^%[ \t]*!TEX[ \t]+(?:TS-)?program[ \t]*=[ \t]*(?:pdflatex|xelatex|lualatex)[ \t]*(?=\r?$)", re.M | re.I)
RE_FONTSPEC = re.compile(r"^[ \t]*(\\usepackage[ \t]*(?:\[[^\]]*\])?[ \t]*\{[ \t]*fontspec[ \t]*\})[ \t]*(?:%[^\r\n]*)?(?=\r?$)", re.M)
RE_FONTENC = re.compile(r"^[ \t]*\\usepackage[ \t]*\[[^\]]*\][ \t]*\{[ \t]*fontenc[ \t]*\}", re.M)
# Lo que no tiene equivalente automatico en pdfLaTeX
RE_SOLO_UNICODE = re.compile(
    r"^[^%\r\n]*?(\\(?:setmainfont|setsansfont|setmonofont|setmathfont|newfontfamily|newfontface|fontspec|"
    r"babelfont|directlua|setdefaultlanguage|setmainlanguage)\b"
    r"|\\usepackage[ \t]*(?:\[[^\]]*\])?[ \t]*\{[^}\r\n]*\b(?:unicode-math|polyglossia|luacode|luatexja)\b[^}\r\n]*\})", re.M)
RE_SI_MOTOR = re.compile(r"\\if(?:pdf|lua|xe|tu)tex\b", re.I)


def en_condicional(texto, pos):
    """-> si pos esta dentro de un \\ifPDFTeX ... \\fi (u otro por motor): ya elige segun el motor."""
    abiertos = [m.start() for m in RE_SI_MOTOR.finditer(texto, 0, pos)]
    return bool(abiertos) and not re.search(r"\\fi\b", texto[abiertos[-1]:pos])


def con_motor(texto, motor):
    """El texto con '% !TEX program = motor' al principio. LuaLaTeX es el motor sin esa linea."""
    if texto.startswith("\ufeff"):   # el BOM va siempre lo primero
        return "\ufeff" + con_motor(texto[1:], motor)
    linea = f"% !TEX program = {motor}"
    m = RE_MOTOR.search(texto[:2000])
    if m:
        return texto[:m.start()] + linea + texto[m.end():]
    if motor == "lualatex":
        return texto
    return linea + ("\r\n" if "\r\n" in texto else "\n") + texto


def con_fuentes(texto, con_fontenc=False):
    """fontspec solo con LuaLaTeX o XeLaTeX; con pdfLaTeX, fontenc y lmodern."""
    nl = "\r\n" if "\r\n" in texto else "\n"

    def bloque(m):
        if en_condicional(texto, m.start()):
            return m.group(0)
        return nl.join(["\\usepackage{iftex}", "\\ifPDFTeX"]
                       + ([] if con_fontenc else ["  \\usepackage[T1]{fontenc}"])
                       + ["  \\usepackage{lmodern}", "\\else", "  " + m.group(1), "\\fi"])

    return RE_FONTSPEC.sub(bloque, texto)


def cambiar(raiz, principal, motor, ficheros, escribir):
    """Elige el motor y, para pdfLaTeX, adapta las fuentes. -> [(ruta, bytes antes, bytes despues)]."""
    if motor not in NOMBRES:
        raise Fallo("El motor tiene que ser lualatex o pdflatex.")
    leidos = [(r, f, f.read_bytes(), *leido) for r, f in ficheros
              if (leido := leer_si_importa(f, "fontspec" if r != principal else ""))]
    if motor == "pdflatex":
        for r, _, _, texto, _ in leidos:
            for m in RE_SOLO_UNICODE.finditer(texto):
                if not en_condicional(texto, m.start(1)):
                    n = texto.count("\n", 0, m.start(1)) + 1
                    raise Fallo(f"No se puede pasar a pdfLaTeX: {r}, línea {n}, usa «{m.group(1)}», que solo "
                                "funciona con LuaLaTeX o XeLaTeX. No se ha cambiado nada.")
    fontenc = any(RE_FONTENC.search(t) and not en_condicional(t, RE_FONTENC.search(t).start()) for _, _, _, t, _ in leidos)
    cambios = []
    for r, f, antes, texto, cod in leidos:
        nuevo = con_fuentes(texto, fontenc) if motor == "pdflatex" else texto
        if r == principal:
            nuevo = con_motor(nuevo, motor)
        if nuevo != texto:
            cambios.append((r, f, antes, nuevo.encode(cod)))
    hechos = []
    try:
        for r, f, antes, despues in cambios:
            escribir(f, despues)
            hechos.append((f, antes))
    except BaseException:
        for f, antes in hechos:
            escribir(f, antes)
        raise
    return [(r, antes, despues) for r, _, antes, despues in cambios]


def deshacer(raiz, cambios, escribir):
    """Devuelve cada fichero a como estaba, salvo que se haya editado despues. -> rutas devueltas."""
    hechos = []
    for r, antes, despues in cambios:
        if (raiz / r).is_file() and (raiz / r).read_bytes() == despues:
            escribir(raiz / r, antes)
            hechos.append(r)
    return hechos
