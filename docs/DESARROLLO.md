# Desarrollo

[Volver al README](../README.md)

## Cómo funciona

Un servidor en Python, hecho solo con la biblioteca estándar, atiende en `127.0.0.1`. La interfaz es HTML, CSS y JavaScript sin proceso de construcción: se edita y se recarga la página.

```text
Navegador  <- HTTP local ->  server.py  -> build.py          -> lualatex, biber…
(app.js)                                -> check_refs.py
                                        -> csv2booktabs.py
                                        -> exportar_word.py  -> pandoc
                                        -> git
                           chat.py    -> claude
```

Las herramientas se ejecutan como procesos aparte. Si se cierra el servidor durante una compilación, LaTeX también se detiene.

## Estructura

| Ruta | Función |
|---|---|
| `instalar.cmd`, `instalar.ps1` | Instalador guiado. `instalar.ps1` debe conservar la codificación UTF-8 con BOM |
| `abrir.cmd` | Arranque con doble clic |
| `docs\img\` | Capturas de la documentación y `logo.svg` |
| `tools\editor.py` | Arranque |
| `tools\build.py` | Compilación y lectura de errores |
| `tools\check_refs.py` | Citas, etiquetas y siglas inexistentes. Con `--entregar` suma etiquetas sin usar y caracteres invisibles («Antes de entregar») |
| `tools\csv2booktabs.py` | Tablas desde CSV o Excel |
| `tools\exportar_word.py` | Exportación a Word |
| `tools\trabajo_win.py` | Agrupa procesos en Windows para detenerlos juntos |
| `tools\editor\server.py` | Servidor y API |
| `tools\editor\proyectos.py` | Proyectos y plantillas |
| `tools\editor\copia_seguridad.py` | Copia de seguridad en dos ZIP |
| `tools\editor\importar_zip.py` | Proyecto nuevo desde un ZIP, con las comprobaciones de seguridad |
| `tools\editor\capitulos.py` | Crear y renombrar ficheros |
| `tools\editor\motor.py` | Cambio entre LuaLaTeX y pdfLaTeX |
| `tools\editor\historial.py` | Versiones y comparación |
| `tools\editor\synctex.py` | Correspondencia entre el PDF y el código |
| `tools\editor\buscar_re.py` | Búsqueda con expresiones regulares, con límite de tiempo |
| `tools\editor\reemplazar.py`, `reemplazar_re.py` | Reemplazo en el proyecto: texto de reemplazo y comprobación de cada coincidencia. Con expresiones regulares corre en un proceso aparte, con límite de tiempo |
| `tools\editor\renombrar.py` | Renombrar labels, citas y siglas: dónde está cada clave (con las expresiones de `check_refs.py`, comentarios incluidos) y qué nombres valen. La escritura la hace el mismo núcleo que el reemplazo (`_escribir_ediciones` en `server.py`) y comparten el deshacer |
| `tools\editor\esquema.py` | Esquema de todo el proyecto (`GET /api/esquema_proyecto`): títulos, figuras y tablas del principal con los `\input`, `\include` y `\subfile` expandidos en su sitio |
| `tools\editor\chat.py` | Chat: lanza el programa oficial `claude` con la sesión de cada usuario |
| `tools\editor\asistente\CLAUDE.md` | Instrucciones del chat, que `chat.py` envía en cada mensaje |
| `tools\editor\plantillas\basico\` | Plantilla «Documento básico» |
| `tools\editor\static\` | Interfaz: `index.html`, `app.css`, `app.js`, `autocomplete.js`, `guia_latex.js`, `ecuaciones.js`, `diagnostico_refs.js`, `visor.mjs` y `favicon.svg` |
| `tools\editor\static\vendor\` | CodeMirror, PDF.js y KaTeX (`vendor\katex\`, con su `LICENSE` y su `VERSION`) |

La aplicación crea estos ficheros, que git ignora:

| Ruta | Contenido |
|---|---|
| `tools\editor\config.json` | Proyectos recientes, plantillas propias, intérprete para las figuras y carpeta de las copias de seguridad |
| `tools\editor\.copias\` | Copias automáticas del historial |
| `tools\editor\.copias\<proyecto>\.reemplazo\` | Lo necesario para deshacer el último reemplazo o renombrado de una clave: `ultimo.json` y los bytes de antes de cada fichero |
| `tools\editor\.respaldos\` | Versiones descartadas en un conflicto o una conversión (200 últimas) |
| `build\`, en cada proyecto | Resultado de la compilación. `ultimo_ok.pdf` es el último PDF completo |

## Herramientas de consola

Todas funcionan sin la interfaz. El proyecto se indica con variables de entorno:

```powershell
$env:EDITOR_PROYECTO = "C:\LaTeX\proyectos\Informe"
```

```powershell
$env:EDITOR_PRINCIPAL = "main.tex"
```

```powershell
py tools\build.py
```

Opciones principales de `build.py`:

| Opción | Efecto |
|---|---|
| `--only capitulos/01_introduccion` | Compila solo ese `\include` |
| `--sin-imagenes` | Recuadros en lugar de imágenes |
| `--fresh` | Borra los auxiliares antes de compilar |
| `--clean` | Borra la carpeta `build\` entera |
| `--json` | Resultado en JSON |

El código de salida es 0 si compila, 1 si hay errores y 2 si ya hay otra compilación en marcha.

Una tabla desde la consola:

```powershell
py tools\csv2booktabs.py datos.csv -o tabla.tex --label tab:datos
```

## Esquema del proyecto

`GET /api/esquema_proyecto` (solo lectura, con token y proyecto como el resto) devuelve `{principal, existe, items, truncado[, error]}`. Cada elemento es `{fichero, linea, nivel, tipo, texto, label}`.

- **Orden.** Parte de `PRINCIPAL` y recorre los eventos de cada fichero por posición. Un `\input`, `\include` o `\subfile` se sustituye en ese punto por los elementos del fichero incluido: primero lo que el principal tiene antes, luego lo del incluido y después lo que sigue. Los nombres se resuelven como en `check_refs.py` (`raíz/nombre.tex` y, si no existe, `raíz/nombre`, siempre relativos a la raíz del proyecto), se salta el que lleva `#` y un nombre que cae fuera del proyecto cuenta como inexistente. Los comentarios se quitan con `strip_comment` de `check_refs.py`, así que un `\input` comentado no se expande.
- **Separadores.** El servidor no emite elementos de separación: el cliente pinta uno cada vez que cambia `fichero` respecto al elemento anterior, también al volver al principal.
- **Niveles.** El servidor da niveles absolutos; el cliente resta el del título más alto del proyecto (un artículo, que empieza en `\section`, no sale sangrado). Absolutos: `part` 0, `chapter` 1, `section` 2, `subsection` 3, `subsubsection` 4. Una figura o tabla (`figure`, `table`) va un nivel por debajo del último título visto en el orden del documento, con tope 5. Los avisos `falta`, `ciclo` y `limite` (en el fichero y la línea del `\input`) siguen la misma regla.
- **Figuras y tablas.** El entorno acaba en el `\end` de su misma clase (`figure` con `figure`, `table` con `table`, con o sin `*`), contando los anidados. El pie y la etiqueta son los del propio flotante: se descartan los entornos `sub…` (`subfigure`, `subtable`) de su interior. Limitación: el pie de cada subfigura no sale en el esquema, y un flotante que solo tiene pies de subfiguras aparece como «(sin título)» o con su `\label`.
- **Etiqueta de un título.** El primer `\label` dentro del título o el que va justo detrás, con solo espacios y saltos de línea de por medio. En una figura o tabla, el primer `\label` del entorno. Un título dentro de una macro (con `#`) no cuenta.
- **Límites.** Un fichero que ya está en la pila de inclusión no se vuelve a expandir (`ciclo`). Profundidad máxima `MAX_PROFUNDIDAD` (20, con el principal en 0) y `MAX_ELEMENTOS` (5000 elementos emitidos) y `MAX_PASOS` (5000 `\input` visitados, pues una cadena de `\input` repetidos sin títulos crece como b^profundidad sin emitir nada). Al pasarlos, `truncado` pasa a verdadero y se deja de expandir. Un nombre absoluto, con unidad, UNC o con `..` ni se comprueba en disco; el resto debe resolverse dentro de la raíz (así un enlace simbólico que sale no se sigue).
- **Caché.** Lo analizado de cada fichero se guarda por ruta y se da por bueno mientras coincidan `st_mtime_ns` y el tamaño, con un candado. Al pasar de `MAX_CACHE` (1000) se expulsa el menos usado. Las líneas se cuentan como CodeMirror: `\r\n` y `\r` suelto son un salto. La expansión se recalcula entera en cada petición a partir de esos análisis, de modo que un fichero que aparece o desaparece se ve sin invalidar nada. Si un fichero cambia sin variar ni su tamaño ni su fecha, no se nota hasta que cambie una de las dos. La lectura es `utf-8-sig` con `errors="replace"`.
- **Cliente.** `app.js` (sección «Esquema de todo el proyecto») lo pide al mostrar la pestaña en ese modo, tras guardar o cambiar ficheros por la propia aplicación y al cambiar de proyecto o de documento principal, nunca al teclear. El modo se guarda en `localStorage` (`editor_esquema_modo`). Pruebas: `test_esquema_proyecto.py` y los dos casos «Esquema de todo el proyecto» de `pruebas_ui\mejoras.js`.

## Seguridad

- El servidor solo escucha en `127.0.0.1` y genera un token nuevo en cada arranque.
- Se comprueban las cabeceras `Host` y `Origin`, para que otra página web no pueda usar la API.
- Las rutas se limitan al proyecto abierto, y `.git` no es accesible.
- Cada petición indica su proyecto. Una pestaña de un proyecto anterior se rechaza con un 412 y no escribe nada.
- El reemplazo, y con él el renombrado de claves (`/api/renombrar_clave_previa` y `/api/renombrar_clave`; `/api/renombrar` es el de ficheros), solo toca los `.tex` que recorre la búsqueda (`tex_proyecto()`, más `safe_rel()`), comprueba cada coincidencia en el servidor antes de escribirla, copia el fichero al historial antes de cambiarlo y guarda el contenido anterior para deshacer, que solo restaura si el fichero sigue con el hash que dejó el reemplazo.
- La aplicación no usa servicios externos, salvo el chat si el usuario inicia sesión en él.

### ZIP de proyectos

- Todo ZIP de proyecto sale de `para_overleaf()`, en `proyectos.py`: el documento principal en la raíz y ningún fichero oculto. Los límites de Overleaf son constantes del mismo fichero.
- `importar_zip.py` revisa todas las entradas antes de extraer nada y rechaza el ZIP entero si una es peligrosa. El tamaño se mide con los bytes extraídos, no con los que declara el ZIP.
- Se extrae en una carpeta temporal que se renombra al final. Importar no compila ni ejecuta nada.
- La copia de seguridad se escribe con nombres temporales, se relee con `testzip()` y solo entonces recibe su nombre. Si algo falla, borra lo suyo y nada más.
- La copia ocupa `COPIA_LOCK`, `BUILD_LOCK` y `FILE_LOCK`, en ese orden. Una función nueva que cambie ficheros del proyecto debe usar `FILE_LOCK`; `con_ficheros()` lo hace.

### Chat

- La aplicación no pide, lee ni guarda credenciales. Cada usuario inicia sesión en su terminal con el programa oficial, en una carpeta propia (`CLAUDE_CONFIG_DIR`).
- En cada mensaje se comprueba que la cuenta es de suscripción. Se quitan del entorno las claves y los destinos alternativos, y se corta la respuesta si el programa arranca con clave de API o con herramientas, o si empieza a gastar créditos de pago.
- Claude se ejecuta sin herramientas, memoria, complementos ni acceso a ficheros (`--tools ""`, `--safe-mode`). No uses `--bare`: exige una clave de API.
- El texto va por la entrada estándar, con etiquetas irrepetibles para que un documento no se haga pasar por el usuario. Las respuestas se pintan como texto, nunca como HTML.
- `claude auth status` devuelve el correo: no debe salir de `chat.py`.
- `test_chat.py` comprueba todo esto con un programa falso, sin llamar a Claude.

Compilar un documento o ejecutar un script de figura es ejecutar código. Abre solo proyectos y scripts de confianza.

## Tests

```powershell
py -m pip install pytest
```

```powershell
py -m pytest tools\editor -q
```

Los tests necesitan Git. Cubren el servidor y las herramientas, pero no la interfaz, que hay que probar en el navegador. Dos se omiten si la aplicación no está dentro de una tesis, es decir, junto a una carpeta `capitulos`.

## Al modificar el código

- Los cambios en ficheros `.py` exigen reiniciar la aplicación. Para los de `static\` basta con recargar la página.
- Prueba sobre una copia del documento: la aplicación guarda sola.
- La lista de palabras que no cuentan está en dos sitios, `contar()` en `server.py` y `contarPalabras()` en `app.js`, y deben coincidir.
- `build.py` nunca modifica el documento principal. Las opciones de compilación se pasan en la línea de órdenes.
