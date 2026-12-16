"""Crear y renombrar capitulos (o ficheros .tex), manteniendo al dia quien los incluye."""
import os
import re
import unicodedata

RE_INCLUYE = re.compile(r"(\\(?:include|input|includeonly|subfile)\s*\{)([^}]*)(\})")
ANTES_DE = r"^[ \t]*\\(?:printbibliography|bibliographystyle|bibliography|appendix|backmatter|end\{document\})"


class Fallo(Exception):
    pass


def leer(fich):
    """-> (texto con sus finales de linea, codificacion). Se vuelve a escribir igual."""
    raw = fich.read_bytes()
    for cod in ("utf-8", "cp1252"):
        try:
            return raw.decode(cod), cod
        except UnicodeDecodeError:
            pass
    raise Fallo(f"No se puede leer {fich.name}: codificación desconocida.")


def leer_si_importa(fich, marca):
    """leer(), o None si no se puede leer pero tampoco contiene la marca: ese fichero no iba a cambiar."""
    try:
        return leer(fich)
    except Fallo:
        if marca.lower().encode("utf-8") in fich.read_bytes().replace(b"\0", b"").lower():
            raise
        return None


def nombre_de(titulo):
    t = re.sub(r"\\[A-Za-z]+\*?", " ", titulo)
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", t).strip("_")[:40].strip("_")


def insertar_tras(texto, linea, patron):
    """Anade la linea despues de la ultima que cumple el patron, o None."""
    ms = list(re.finditer(patron, texto, re.M))
    if not ms:
        return None
    nl = "\r\n" if "\r\n" in texto else "\n"
    fin = texto.find("\n", ms[-1].end())
    return texto + nl + linea + nl if fin < 0 else texto[:fin + 1] + linea + nl + texto[fin + 1:]


def insertar_antes(texto, linea, patron):
    """Anade la linea antes de la primera que cumple el patron, o None."""
    m = re.search(patron, texto, re.M)
    if not m:
        return None
    nl = "\r\n" if "\r\n" in texto else "\n"
    return texto[:m.start()] + linea + nl + texto[m.start():]


def _crear(raiz, principal, rel, contenido, nuevo_principal, escribir):
    """Crea rel y despues actualiza el principal. Si lo segundo falla, no queda nada a medias."""
    fich = raiz / rel
    if fich.exists():
        raise Fallo(f"Ya existe {rel}.")
    fich.parent.mkdir(parents=True, exist_ok=True)
    with open(fich, "xb") as s:
        s.write(contenido.encode("utf-8"))
    if nuevo_principal is not None:
        try:
            escribir(raiz / principal, nuevo_principal)
        except BaseException:
            fich.unlink(missing_ok=True)
            raise
    return rel


def crear_capitulo(raiz, principal, titulo, apendice, etiquetas, escribir):
    """capitulos/NN_titulo.tex o apendices/X_titulo.tex, con su \\include en el documento principal."""
    titulo = " ".join(titulo.split()) if isinstance(titulo, str) else ""
    if not titulo or len(titulo) > 200 or titulo.count("{") != titulo.count("}"):
        raise Fallo("Escribe el título (una línea, con las llaves cerradas).")
    titulo = re.sub(r"(?<!\\)([&%#_])", r"\\\1", titulo)
    base = nombre_de(titulo) or ("apendice" if apendice else "capitulo")
    dirn = "apendices" if apendice else "capitulos"
    usados = [x.name for x in (raiz / dirn).glob("*.tex")]
    if apendice:
        letras = [n[0] for n in usados if re.match(r"[A-Z]_", n)]
        if letras and max(letras) == "Z":
            raise Fallo("No quedan letras para otro apéndice.")
        num = chr(ord(max(letras)) + 1) if letras else "A"
    else:
        num = f"{max([int(n[:2]) for n in usados if re.match(r'[0-9]{2}_', n)] or [0]) + 1:02d}"
    rel = f"{dirn}/{num}_{base}"
    pre, n = "app:" if apendice else "ch:", 1
    etq = pre + base
    while etq in etiquetas:
        n += 1
        etq = f"{pre}{base}_{n}"
    texto, cod = leer(raiz / principal)
    orden = f"\\include{{{rel}}}"
    nuevo = insertar_tras(texto, orden, r"^[ \t]*\\include\s*\{" + dirn + r"/[^}]*\}")
    if nuevo is None:
        nuevo = insertar_tras(texto, orden, r"^[ \t]*\\appendix\b") if apendice else insertar_antes(texto, orden, ANTES_DE)
    if nuevo is None:
        raise Fallo(f"No encuentro en {principal} dónde incluirlo.")
    return _crear(raiz, principal, rel + ".tex", f"\\chapter{{{titulo}}}\\label{{{etq}}}\n\n", nuevo.encode(cod), escribir)


def crear_fichero(raiz, principal, rel, incluir, escribir):
    rel = rel.strip().replace("\\", "/") if isinstance(rel, str) else ""
    rel = rel if rel.lower().endswith(".tex") else rel + ".tex"
    partes = rel[:-4].split("/")
    if not all(re.fullmatch(r"\w(?:[\w .-]*[\w-])?", x) for x in partes) or partes[0].lower() in ("build", "tools"):
        raise Fallo("El nombre solo admite letras, números, espacios, puntos, guiones y _, y / para las carpetas.")
    nuevo = None
    if incluir:
        texto, cod = leer(raiz / principal)
        nuevo = insertar_antes(texto, f"\\input{{{rel[:-4]}}}", ANTES_DE)
        if nuevo is None:
            raise Fallo(f"No encuentro en {principal} dónde incluirlo.")
        nuevo = nuevo.encode(cod)
    return _crear(raiz, principal, rel, "", nuevo, escribir)


def renombrar(raiz, rel, nuevo, ficheros, escribir):
    """Cambia el nombre (no la carpeta) y las ordenes que lo incluyen. -> (ruta nueva, ficheros cambiados)."""
    nuevo = nuevo.strip() if isinstance(nuevo, str) else ""
    nuevo = nuevo[:-4] if nuevo.lower().endswith(".tex") else nuevo
    if not re.fullmatch(r"\w(?:[\w .-]{0,78}[\w-])?", nuevo):
        raise Fallo("El nombre solo admite letras, números, espacios, puntos, guiones y _.")
    viejo = rel[:-4]
    destino = (viejo.rpartition("/")[0] + "/" + nuevo).lstrip("/")
    if destino == viejo:
        raise Fallo("Es el mismo nombre.")
    if (raiz / (destino + ".tex")).exists() and destino.lower() != viejo.lower():
        raise Fallo(f"Ya existe {destino}.tex.")

    def item(x):
        n = x.strip()
        norm = n.replace("\\", "/").removeprefix("./")
        ext = ".tex" if norm.lower().endswith(".tex") else ""
        mismo = n and norm[:len(norm) - len(ext)].lower() == viejo.lower()
        return x.replace(n, destino + ext) if mismo else x

    def orden(m):
        return m.group(1) + ",".join(item(x) for x in m.group(2).split(",")) + m.group(3)

    cambios = []
    for r, fich in ficheros:
        leido = leer_si_importa(fich, viejo.rpartition("/")[2])
        if not leido:
            continue
        texto, cod = leido
        t = RE_INCLUYE.sub(orden, texto)
        if t != texto:
            cambios.append((r, fich, fich.read_bytes(), t.encode(cod)))
    final = raiz / (destino + ".tex")
    hechos = []
    os.rename(raiz / rel, final)
    try:
        for r, fich, antes, despues in cambios:
            fich = final if r == rel else fich
            escribir(fich, despues)
            hechos.append((fich, antes))
    except BaseException:
        for fich, antes in hechos:
            escribir(fich, antes)
        os.rename(final, raiz / rel)
        raise
    return destino + ".tex", [r for r, *_ in cambios]
