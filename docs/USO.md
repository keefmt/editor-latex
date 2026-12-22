# Uso

[Volver al README](../README.md)

## Proyectos y plantillas

Al arrancar aparece la pantalla de proyectos. Desde ella puedes:

- **Abrir** un proyecto reciente u otra carpeta que contenga un documento LaTeX.
- **Abrir ZIP…** crea un proyecto nuevo con el contenido de un ZIP. Ver [Abrir un ZIP](#abrir-un-zip).
- **Crear** un proyecto con una plantilla: «Documento básico» o cualquier carpeta tuya. La plantilla se copia y no se modifica. Puedes marcar una como predeterminada.

Para volver a esta pantalla, pulsa el nombre del proyecto, arriba a la izquierda.

Se compila `main.tex` o el documento principal que elijas. El motor es LuaLaTeX, salvo que el documento empiece por una línea como esta:

```latex
% !TEX program = pdflatex
```

También se admite `xelatex`. La bibliografía puede ser de biblatex o de BibTeX.

### Proyectos con capítulos

Si la carpeta contiene una subcarpeta `capitulos`, el proyecto se trata como una tesis y espera esta estructura:

```text
main.tex
capitulos\01_introduccion.tex
apendices\A_datos.tex
bib\tesis.bib
figuras\cap01\
tablas\cap01\
```

En los demás proyectos se listan todos los `.tex` y `.bib`, sin una estructura fija.

## Escribir

- El texto se guarda solo unos segundos después de dejar de escribir. La cabecera indica «guardado».
- Al teclear `\` aparecen comandos y entornos. Dentro de `\cite{` puedes buscar por clave, autor, año o título; dentro de `\ref{`, entre las etiquetas, y dentro de `\gls{`, entre las siglas.
- **Comandos** (o Mayús+F1) abre la lista de comandos de LaTeX, con para qué sirve cada uno y qué paquete necesita. Arriba están los recomendados. Se puede buscar por comando o por uso («negrita», «tabla»). Al pulsar uno se inserta en el cursor; si hay texto seleccionado, queda dentro.
- La columna izquierda tiene pestañas para los ficheros, el esquema, los `\todo` pendientes, la búsqueda en todo el proyecto y las figuras.
- **Esquema.** La pestaña muestra los títulos (`\part` a `\subsubsection`) y las figuras y tablas. Dos botones, «Este fichero» y «Todo el proyecto», eligen el alcance, y la aplicación recuerda tu elección. «Este fichero» es el esquema del fichero abierto y se actualiza mientras escribes. «Todo el proyecto» sigue el documento principal y pone cada `\input`, `\include` o `\subfile` justo donde aparece, así que ves el índice en el orden real del documento. El nombre del fichero encabeza cada tramo, también cuando se vuelve al principal tras un `\input`. Un clic o Enter en una fila abre ese fichero en esa línea, y la sección donde está el cursor queda marcada. Una fila con la etiqueta «falta» es un `\input` cuyo fichero no existe; «ciclo», uno que se incluye a sí mismo, y «límite», una cadena de más de 20 `\input` anidados: esos no se expanden. El esquema del proyecto se vuelve a pedir al guardar, al volver a la pestaña y al abrir otro proyecto, no a cada tecla. Si hay figuras o tablas, cuelgan del último título. La sangría es relativa al título más alto del proyecto: un artículo que empieza en `\section` no queda sangrado.
- **Pendientes.** La pestaña recoge los `\todo{…}`, los `% TODO` y los `% FIXME` de todo el proyecto, agrupados por fichero; un clic lleva a la línea. Para indicar de quién es cada uno, escribe `% TODO(Ana): texto`, `% FIXME(Ana) texto` o `\todo[author=Ana]{texto}` (con llaves si el nombre lleva espacios: `author={Ana López}`). Si hay autores, un selector encima de la lista filtra por uno de ellos o por «Sin autor», y el contador dice «N de M pendientes»; la insignia de la pestaña cuenta siempre todos. **Exportar**, en la cabecera de la pestaña (o «Exportar pendientes (TODOs)» en Ctrl+K), muestra la lista filtrada con fichero, línea, autor y texto, y permite **Copiar como texto** o **Imprimir o guardar PDF**; si el navegador bloquea la ventana de impresión, permite las ventanas emergentes para la aplicación.
- **Nuevo capítulo…** o **Nuevo fichero…**, al final de la lista, crea el fichero y lo añade al documento principal.
- F2 o el lápiz cambia el nombre de un fichero y actualiza los `\include` e `\input` que lo usan.
- Mayús+F2, con el cursor en una clave, la renombra en todo el proyecto: ver «Renombrar labels, citas y siglas».
- La aplicación no borra ficheros del documento.

Un fichero que no esté en UTF-8 se abre en solo lectura, con un botón para convertirlo.

### Diagnóstico de referencias mientras escribes

Medio segundo después de dejar de escribir en un `.tex`, el editor subraya con una línea ondulada lo que `Comprobar referencias` también daría por roto. Pasa el ratón por encima para leer el motivo (también queda un resumen en la barra de estado, que un lector de pantalla anuncia).

- **Rojo.** Una cita que no está en el `.bib` ni en ningún `\bibitem` del proyecto, un `\ref`, `\cref`, `\eqref`… (y `\crefrange`) a un label que no existe en ningún sitio, y una sigla de `\gls` o `\acr…` que no está definida con `\newacronym` o `\newglossaryentry`.
- **Ámbar.** Un `\label` repetido en este fichero o ya definido en otro fichero del proyecto. El mensaje dice dónde.
- Se marca solo la clave, y cada clave de una lista `\cite{a,b}` por separado. El texto comentado (`%`) y las claves con `#` no se miran.
- El texto del fichero abierto manda sobre lo guardado: un label recién escrito o recién borrado cuenta al momento. Lo que viene de otros ficheros y del `.bib` se actualiza al guardar y cuando la aplicación detecta un cambio en el `.bib`.
- **Desactivar.** [Ajustes](#ajustes) → Editor → «Diagnóstico de referencias mientras escribes». Se aplica al instante y está activado por defecto.

Límites conocidos:

- Si el proyecto no tiene ningún `.bib` cargado ni ningún `\bibitem`, no se marcan las citas, para no llenar el texto de avisos. Sin ninguna sigla definida, tampoco se marcan las siglas.
- Solo se reconocen los mismos comandos que `check_refs.py`. Un label usado a través de una macro propia (`\miref{…}`) ni se marca ni cuenta como uso.
- En la tesis, las siglas se leen de `glosario\siglas.tex`: una sigla definida en otro fichero se marcará como indefinida aunque compile bien.
- Un fichero de más de 20 000 líneas no se analiza; la barra de estado lo avisa («Diagnóstico de referencias desactivado: fichero muy largo»).
- No sustituye a compilar: LaTeX tiene la última palabra.

### Reemplazar en el proyecto

En la pestaña **Buscar**, el botón con dos flechas (junto a la lupa) abre el campo **Reemplazar por**. Vuelve a pulsarlo o pulsa Esc dentro del campo para ocultarlo.

1. Busca como siempre. Con el campo abierto, cada resultado muestra la vista previa: lo que hay, tachado, y lo que quedaría, resaltado. Se actualiza al escribir.
2. Cada resultado tiene una casilla, y cada fichero otra que marca o desmarca todos los suyos (queda a medias si eliges solo algunos). Empiezan todas marcadas.
3. **Reemplazar N en M ficheros** cambia solo lo marcado. Está desactivado mientras no haya texto de reemplazo ni nada marcado.

Sin **Regex**, el texto de reemplazo es literal. Con **Regex**, `$1` a `$9` son los grupos entre paréntesis, `$0` o `$&` es toda la coincidencia y `$$` es un `$`. Las barras invertidas no significan nada: para pasar `marea` a `\textbf{marea}` se busca `(marea)` y se escribe `\textbf{$1}`. Si pides un grupo que la expresión no tiene, se avisa y no se reemplaza.

Seguridad:

- Antes de empezar se guardan los documentos abiertos con cambios; si alguno no se puede guardar, no se hace nada.
- Solo se tocan los `.tex` del proyecto, los mismos que recorre la búsqueda. Los `.bib` no cambian.
- El servidor vuelve a comprobar cada coincidencia: si el fichero cambió desde la búsqueda y ya no hay lo mismo en ese sitio, la salta y lo cuenta («2 reemplazos en 1 fichero · 1 saltado»). Pasa el ratón por el resumen para ver cuáles. Los ficheros que no están en UTF-8 también se saltan: conviértelos antes abriéndolos.
- Antes de escribir un fichero se guarda una copia suya en **Historial**. Se conservan la codificación, la marca BOM y los finales de línea.
- Los documentos abiertos se recargan solos, sin el aviso de «cambió en disco». En el que tienes a la vista, Ctrl+Z vuelve al texto anterior.
- Con más de 500 coincidencias no se puede reemplazar: afina la búsqueda.
- Una expresión regular que tarda demasiado se corta, como en la búsqueda.

**Deshacer el reemplazo** aparece bajo el resumen y devuelve cada fichero a como estaba. Solo se deshace el último reemplazo, y un fichero que hayas modificado después se deja como está (se avisa). Si un fichero no se puede restaurar por un fallo pasajero (por ejemplo, otro programa lo tiene abierto), el botón sigue ahí para reintentarlo con ese fichero; los que hayas modificado después se descartan y no se vuelven a ofrecer. El botón se quita al hacer otro reemplazo, al deshacer o al cambiar de proyecto.

### Renombrar labels, citas y siglas

Pon el cursor sobre la clave de un `\label{…}`, de una referencia (`\ref`, `\cref`, `\eqref`, `\crefrange`, `\labelcref`, `\hyperref[…]`…), de una cita (`\cite`, `\textcite`, `\nocite`…) o de una sigla (`\gls`, `\acrshort`…, o la clave de `\newacronym` y `\newglossaryentry`) y pulsa **Mayús+F2** (o Ctrl+K, «Renombrar la clave bajo el cursor»). F2 sin Mayús sigue cambiando el nombre del fichero en la lista de ficheros. Si el cursor no está sobre una clave, sale un aviso.

El diálogo muestra el tipo (label, cita o sigla), el nombre actual, un campo para el nombre nuevo y la lista de apariciones agrupadas por fichero, con la línea y el cambio (lo viejo tachado, lo nuevo subrayado). El botón dice **Renombrar N apariciones en M ficheros**; se renombra todo, sin elegir una por una.

- **Labels.** Se cambian el `\label` y todas las referencias de los `.tex` del proyecto, cada clave de una lista por separado y los dos extremos de un rango. Se rechaza un nombre que ya sea un label del proyecto.
- **Citas.** Solo se cambian los `.tex`; el `.bib` no se toca. La clave nueva debería existir en el `.bib` (o en un `\bibitem`): si no, el diálogo lo avisa y pide marcar una casilla para continuar. `\nocite{*}` no se toca. También se cambian las citas múltiples (`\cites`, `\textcites`, `\parencites`…, en todos sus grupos) y los `\bibitem{…}` de los `.tex`. Si la clave nueva ya existe en la bibliografía, renombrar fundiría dos referencias distintas: el diálogo lo avisa y exige otra casilla de confirmación (distinta de la de «sin .bib»); el servidor también la exige.
- **Siglas.** Se cambia la clave de `\newacronym` o `\newglossaryentry` (en la tesis, `glosario/siglas.tex`) y todos los `\gls`, `\acrshort`… Se rechaza un nombre que ya sea una sigla.
- **Nombre nuevo.** No puede estar vacío, tener espacios ni ninguno de `, { } # % \ [ ] =`, ni ser igual al actual. Las claves con `#` (dentro de definiciones de macros) no se tocan.
- **Comentarios.** Las apariciones dentro de un comentario `%` también se cambian y se marcan «(comentario)», para que no quede el nombre viejo en ningún sitio.
- **Usos no reconocidos.** Si el nombre viejo aparece como argumento de una macro que el editor no conoce (`\figref{x}`, `\miMacro{a,x}`), el diálogo los lista como «Posibles usos no reconocidos (revísalos a mano)». No se cambian.
- **Ficheros que no son UTF-8.** Si alguno contiene la clave, no se empieza: ábrelo y conviértelo antes, para que no quede a medias.
- Antes de escribir se guardan los documentos abiertos con cambios (si alguno falla, no se hace nada) y el servidor vuelve a comprobar cada aparición, con las mismas garantías que el reemplazo: copia en **Historial** antes de escribir, se conservan BOM y finales de línea, los ficheros que no están en UTF-8 no se tocan. Si alguna aparición se salta porque el fichero cambió desde la vista previa, un aviso lo dice sin rodeos: un renombrado a medias deja referencias rotas.
- Después se recargan los documentos abiertos, las listas de labels y citas y el diagnóstico de referencias.

**Deshacer el renombrado** aparece en la pestaña **Buscar**, que se abre al terminar. Renombrar y reemplazar comparten un único «deshacer»: hacer uno nuevo quita la posibilidad de deshacer el anterior, y un fichero modificado después se deja como está.

Límite conocido: las referencias escritas con una macro propia (por ejemplo `\figref{x}`) no se reconocen y no se renombran; el diagnóstico de referencias las subrayará después.

### Vista previa de ecuaciones

Con el cursor dentro de una fórmula de un fichero `.tex`, un globo bajo la línea la dibuja al momento, sin compilar. Detecta `$…$`, `$$…$$`, `\(…\)`, `\[…\]` y los entornos `equation`, `align`, `gather` y `multline` (con o sin asterisco). Se actualiza una fracción de segundo después de teclear o mover el cursor, y desaparece al salir de la fórmula, con Esc, al cambiar de fichero o si la línea sale de la vista. No hace nada en los `.bib` ni en otros ficheros.

- Se ignoran `\$` y lo que esté en comentarios `%`. En `align`, `gather` y `multline` se quitan `\label`, `\nonumber` y `\notag`.
- Entiende las macros simples del proyecto que estén en los ficheros abiertos en el editor: `\newcommand`, `\renewcommand`, `\providecommand`, `\DeclareMathOperator` y `\def` sin parámetros (no las que llevan un argumento opcional por defecto). Si la macro está en un fichero que no tienes abierto, ábrelo una vez.
- siunitx, de forma aproximada: `\qty`, `\SI`, `\num`, `\unit`, `\si` y `\ang`, y unidades y prefijos habituales (`\meter`, `\gram`, `\second`, `\kilo`, `\milli`, `\per`, `\squared`…). Lo que no conoce lo deja tal cual.
- **Límites.** KaTeX no es LaTeX: no carga paquetes ni conoce todas las órdenes. Si no puede dibujar la fórmula, el globo lo dice con el mensaje de KaTeX; eso no significa que falle al compilar. La compilación y el PDF son la referencia.
- **Desactivar.** Ctrl+K, «Vista previa de ecuaciones: activar/desactivar». También en [Ajustes](#ajustes) → Editor. Se recuerda tras cerrar la aplicación y está activada por defecto. KaTeX (MIT) va incluido en `tools\editor\static\vendor\katex` y solo se carga la primera vez que se necesita.

## Aspecto

- El botón del sol o la luna cambia entre el modo claro y el oscuro.
- Desde Ctrl+K se cambian el tamaño de la letra del editor (de 13 a 18 px) y el ancho del renglón (80, 90 o 100 caracteres, o completo). Se recuerdan.
- Todo esto, y más, también está en [Ajustes](#ajustes).
- Los separadores entre paneles se arrastran para cambiar su ancho.
- Si no hay ningún fichero abierto, el centro muestra una lista de ficheros por los que empezar.

## Cambiar de motor

El botón con el nombre del motor (**LuaLaTeX** o **pdfLaTeX**), junto a «Compilar», cambia de uno a otro. Hace todo el trabajo:

1. Escribe el motor en la primera línea del documento principal.
2. Al pasar a pdfLaTeX, adapta las fuentes: `fontspec` solo se carga con LuaLaTeX o XeLaTeX, y pdfLaTeX usa `fontenc` y `lmodern`. Así el documento sirve para los dos.
3. Compila de cero.

Si el documento no compila con el otro motor, vuelve a como estaba y muestra el error. Si usa algo sin equivalente en pdfLaTeX, como `\setmainfont` o `unicode-math`, indica en qué línea y no cambia nada. Antes de modificar un fichero se guarda una copia en su Historial.

La plantilla «Documento básico» ya sirve para los dos. El tipo de letra y los saltos de línea pueden variar un poco entre motores.

## Compilar

- **Compilar** genera el documento completo. En los proyectos con capítulos, **Solo este capítulo** compila el que tienes abierto.
- Los errores y las citas o referencias sin resolver aparecen en la pestaña Compilación y en el margen del editor. Púlsalos para ir a su línea, o usa F8.
- Si una compilación falla, el visor conserva el último PDF completo e indica su hora.

El menú «Más acciones» (tres puntos) incluye:

| Acción | Qué hace |
|---|---|
| Sin imágenes | Pone un recuadro del mismo tamaño en lugar de cada imagen. Las páginas no cambian |
| Comprobar referencias | Busca citas y referencias que no existen |
| Antes de entregar | Revisa de una vez lo que conviene mirar antes de entregar. [Qué comprueba](#antes-de-entregar) |
| Limpiar y recompilar | Borra los ficheros auxiliares y compila de cero |
| Word | Compila y descarga el documento en `.docx` |
| SumatraPDF | Abre el PDF en ese programa |

### Antes de entregar

Está en «Más acciones» y en Ctrl+K («entregar»). Guarda el fichero abierto, no compila y enseña en la pestaña Compilación un informe con tres grupos. Cada elemento con fichero y línea se pulsa (o se activa con Intro) para ir a ese sitio.

| Grupo | Qué contiene |
|---|---|
| Bloqueantes | Errores de la última compilación; citas sin entrada en el `.bib`; referencias sin `\label`; `\label` duplicados; siglas sin definir; ficheros incluidos que no existen; problemas con el documento principal o el `.bib` |
| Para revisar | Pendientes (`\todo`, `% TODO`, `% FIXME`) de los ficheros del documento; líneas desbordadas (overfull) de la última compilación; caracteres invisibles o de control en el texto: espacio, separador y unidor de ancho cero, unidor de palabras, guion blando, `U+FEFF` fuera del inicio del fichero, el carácter de sustitución `U+FFFD` (suele indicar una codificación incorrecta), los controles de dirección del texto y los separadores de línea y de párrafo de Unicode, y otros de control. El espacio duro `U+00A0` no se señala: en LaTeX es legítimo |
| Información | `\label` definidos que nadie referencia (también cuentan `\labelcref`, `\namecref`, `\vpageref`, `\subref` y similares); páginas del PDF; aviso «compila antes de entregar» si no hay PDF o si algún `.tex` o `.bib` es más nuevo que él |

Los errores y las líneas desbordadas salen de `build/status.json`, que deja cada compilación: si no compilas, el informe lo dice. Si has editado algo después de compilar, los errores de esa compilación pasan a Información (pueden estar ya corregidos) y no se cuentan sus líneas desbordadas; lo mismo ocurre con las de una compilación de un solo capítulo. El informe lleva la hora y desaparece al guardar o compilar, porque ya no describiría el texto actual. Un `\label` que solo se usa desde una orden propia (por ejemplo `\figref{...}`) aparecerá como no referenciado. Desde la consola: `py tools\check_refs.py --entregar`.

## Llevar el proyecto a Overleaf u otro editor

**Descargar LaTeX**, en la cabecera, guarda los cambios y descarga el proyecto en un ZIP: textos, figuras y bibliografía, sin los ficheros de compilación, los ocultos ni el historial de git. El documento principal queda en la raíz del ZIP, como pide Overleaf. En ventanas estrechas el botón muestra solo el icono.

1. En Overleaf, crea un proyecto con **Upload Project** y elige el ZIP.
2. En los ajustes del proyecto, pon **Compiler** en el motor que indica la aplicación al descargar. Suele ser LuaLaTeX; Overleaf usa pdfLaTeX si no lo cambias.
3. Si el documento principal no es `main.tex`, elígelo en **Main document**.

La aplicación avisa si el proyecto supera un [límite de Overleaf](https://docs.overleaf.com/getting-started/free-and-premium-plans/plan-limits) e indica los ficheros más grandes: 2000 ficheros, 50 MB por fichero o por el ZIP, 2 MB por fichero de texto o 7 MB de texto en total. El ZIP se crea igualmente.

En otro editor, descomprime el ZIP y compila el documento principal con ese mismo motor. Es una copia: los cambios hechos fuera no vuelven a la aplicación.

## Abrir un ZIP

**Abrir ZIP…**, en la pantalla de proyectos o desde Ctrl+K, crea un proyecto con un ZIP de Overleaf, de esta aplicación o de otro editor LaTeX.

1. Elige el fichero. El ZIP no se modifica.
2. Cambia el nombre del proyecto si quieres. No puede coincidir con uno que ya exista.
3. Si hay varios documentos principales, elige el que se compila.

El proyecto se crea junto a los demás y se abre, pero no se compila. **Compilar un proyecto ejecuta el código que contiene:** hazlo solo si te fías de su autor.

Por seguridad se descartan los ficheros ocultos, incluido el historial de git, salvo `.latexmkrc` y `.gitignore`. La aplicación indica cuántos. Un ZIP con rutas peligrosas, enlaces, contraseña o nombres que Windows no admite se rechaza entero. El máximo es de 5000 ficheros y 500 MB.

## Historial y versiones

Hay dos formas de conservar versiones:

1. **Copias automáticas.** Al guardar, la aplicación copia la versión anterior del fichero, como mucho una vez cada 10 minutos. Conserva las 100 últimas y una por cada día anterior.
2. **Guardar versión.** Crea un commit local de git con los ficheros que marques. Necesita Git.

El botón **Historial** muestra las dos para el fichero abierto y marca los cambios palabra a palabra. **Restaurar esta versión** cambia solo ese fichero y guarda antes una copia del texto actual. Se puede deshacer con Ctrl+Z.

Las dos están en tu mismo disco. Para tener otra fuera de él, usa la copia de seguridad.

## Copia de seguridad

**Copia de seguridad**, en la cabecera o desde Ctrl+K, guarda los cambios y copia todo el proyecto en la carpeta que elijas. La primera vez pregunta cuál y después la recuerda para todos los proyectos. Elige otro disco: si la carpeta está en la misma unidad que el proyecto, la aplicación avisa de que no protege ante un fallo del disco.

Cada copia tiene la fecha y la hora en el nombre y consta de dos ficheros:

| Fichero | Contenido |
|---|---|
| `proyecto_AAAAMMDD-HHMMSS.zip` | El proyecto LaTeX. Es el que se sube a Overleaf |
| `proyecto_AAAAMMDD-HHMMSS_extra.zip` | Lo demás: el historial de git, los ficheros ocultos, los auxiliares y las carpetas vacías |

Si no hay nada más que copiar, el segundo no se crea. No se copian la carpeta `build`, que se genera al compilar, ni las cachés. Tampoco el contenido de los enlaces a otras carpetas; si los hay, la aplicación los enumera.

**Para restaurar el proyecto**, extrae los dos ZIP en la misma carpeta, vacía, y ábrela con **Abrir otra carpeta…**. Si solo necesitas el documento, usa **Abrir ZIP…** con el primero.

- Las copias anteriores no se borran ni se sobrescriben. Borra a mano las que no necesites.
- Si un fichero no se puede leer o falta espacio, no queda ninguna copia a medias y la aplicación explica la causa.
- Durante la copia no se puede escribir ni compilar.
- Si la carpeta no está disponible, por ejemplo porque has quitado la memoria USB, la aplicación lo dice y permite elegir otra.

## Actualizar la aplicación

El botón **Actualizar**, en la cabecera y en la pantalla de proyectos, busca en GitHub si hay una versión nueva de la aplicación (no de tu proyecto) y te enseña qué cambia. Si aceptas, la instala. Tus proyectos y tu configuración no se tocan.

Estados del botón:

- **Buscando…**: consulta GitHub; puede tardar unos segundos.
- **Al día**: no hay nada que instalar.
- **Hay versión nueva**: aparece la lista de novedades y el botón para instalarla.
- **Reinicia para usarla**: ya está instalada. Cierra la ventana de `abrir.cmd` con Ctrl+C, vuelve a abrirlo y recarga la página (Ctrl+F5). La aplicación no se reinicia sola.
- Un mensaje de error en castellano si algo falla: sin conexión, GitHub no acepta tus credenciales, Git no está instalado.

Reglas de seguridad:

- Solo funciona si instalaste con `git clone`. Si usaste el ZIP, el botón lo explica: el repositorio es privado y no se puede consultar sin iniciar sesión, así que hay que descargar el ZIP nuevo y copiarlo sobre la carpeta, o pasar a `git clone`.
- Solo avanza en línea recta (`--ff-only`). Si tienes ficheros de la aplicación modificados, o cambios guardados que no están en GitHub, no actualiza y te lo dice.
- Si la versión nueva cambia `instalar.ps1`, `instalar.cmd` o `abrir.cmd`, te avisa de que ejecutes `instalar.cmd` otra vez. Nunca lo ejecuta por su cuenta.
- Nunca hace `git push`.

## Ajustes

Reúne en un solo sitio lo que se puede cambiar sin tocar código. Se abre desde el botón de los deslizadores de la cabecera, desde Ctrl+K escribiendo «ajustes», desde el botón **Ajustes** de la ventana de atajos (F1) y desde el botón **Ajustes** de la pantalla de proyectos, también sin ningún proyecto abierto.

| Ajuste | Qué cambia | Por defecto |
|---|---|---|
| Tema | Claro, oscuro o como el sistema operativo | Como el sistema |
| Tamaño de letra | Letra del editor (de 13 a 18 px) | 14 px |
| Ancho del texto | Ancho máximo del renglón | 90 caracteres |
| Ajuste de línea | Partir las líneas largas en vez de desplazarse a la derecha | Activado |
| Ancho del tabulador y sangría | Cuántos espacios ocupa un tabulador y cuántos añade la sangría automática | 4 y 2 |
| Corrector ortográfico | El corrector del navegador dentro del editor | Activado |
| Vista previa de ecuaciones | El globo con la ecuación dibujada al poner el cursor dentro (KaTeX) | Activada |
| Diagnóstico de referencias mientras escribes | Subraya citas, referencias, labels duplicados y siglas que fallan | Activado |
| Autoguardado y su espera | Guardar solo tras dejar de escribir; si lo apagas, guarda con Ctrl+S (el texto sigue a salvo como borrador) | Activado, 2,5 s |
| Tiempo máximo de compilación | Cuánto puede durar cada paso (LuaLaTeX, Biber, glosarios) antes de detenerse | 300 s |
| Ruta de SumatraPDF | El visor externo del menú de compilación; vacío es el que trae la aplicación. Debe ser un `.exe` de este equipo, no de una carpeta de red | Vacío |
| Copia automática de cada fichero | Cada cuánto se guarda una copia de un fichero en el Historial | 600 s |
| Copias automáticas que se conservan siempre | Las más recientes; de las anteriores queda la última de cada día. Si bajas el número, las que sobren se borran en la próxima copia | 100 |
| Vigilar el .bib cada | Cada cuánto se miran los cambios de Zotero u otro programa | 10 s |

Con un proyecto abierto aparece también **Documento principal**: el `.tex` que se compila, si en la carpeta hay más de uno con `\documentclass` (si hay un `main.tex`, es siempre ese). Al cambiarlo se guarda lo pendiente y se recarga la página.

**Guardar** comprueba los valores en el servidor: si uno no vale, dice por qué en español y no se guarda ninguno. Los cambios se notan al momento, sin reiniciar, y se recuerdan tras cerrar la aplicación: se guardan en `tools/editor/config.json`, en la clave `ajustes`, y solo los que difieren del valor por defecto. Sin ningún ajuste guardado, el editor funciona exactamente como antes de existir esta pantalla. El tema, la letra y el ancho que hubieras elegido antes se conservan: la primera vez pasan solos a Ajustes.

**Restablecer valores por defecto** pide confirmación y deja todos los ajustes como vienen; no cambia el documento principal ni MiKTeX.

**MiKTeX → Arreglar…** hace que MiKTeX descargue solo, sin preguntar, los paquetes que falten al compilar (si pregunta, la compilación se queda parada). Antes de hacer nada enseña la orden exacta, `initexmf --set-config-value [MPM]AutoInstall=1`, y solo la ejecuta si pulsas **Sí, cambiar MiKTeX**. Se deshace en MiKTeX Console → Ajustes. El mismo botón aparece en el aviso correspondiente del Diagnóstico del entorno.

El puerto no está en Ajustes: se cambia al arrancar, con `abrir.cmd --port 8770`.

## Diagnóstico del entorno

Si no compila, el botón Actualizar falla o algo no funciona tras instalar, abre **Diagnóstico del entorno**: Ctrl+K y escribe «diagnóstico», el botón del mismo nombre en la pantalla de proyectos, o el botón de la ventana de atajos (F1). Funciona también sin ningún proyecto abierto.

Comprueba, sin instalar ni cambiar nada (salvo el botón **Arreglar…** del aviso de MiKTeX, que pide confirmación antes):

- **Python**: la versión (hace falta la 3.9 o posterior).
- **LuaLaTeX** y **Biber**: que están en el `PATH` y qué versión son. Sin ellos no se puede compilar ni generar la bibliografía.
- **makeglossaries-lite**: sin él, la lista de siglas y el glosario no se generan (aviso).
- **MiKTeX**: que está instalado y si descarga solo los paquetes que faltan. Si no lo hace, MiKTeX pregunta y la compilación se queda parada.
- **Git**: sin él no funcionan Actualizar ni Guardar versión (aviso).
- Con un proyecto abierto: si se puede escribir en su carpeta `build`, si la última compilación falló por no encontrar el formato de LuaLaTeX, y si el documento pide pdfLaTeX o XeLaTeX (línea `% !TEX program = …`), que ese motor está instalado.

Cada fila lleva un icono y la palabra Correcto, Aviso o Error, y, si algo falla, **Cómo arreglarlo** con el paso concreto o la orden exacta. **Copiar informe** deja en el portapapeles el resultado en texto, para enseñárselo a quien te ayude. El informe no incluye variables de entorno ni contraseñas, y en las rutas tu carpeta personal sale como `~`. Si un programa no responde en 6 segundos, se detiene y se marca como aviso. El resultado se recuerda 5 segundos.

Si una compilación falla porque no se encuentra un programa, el mensaje de error te remite a este diagnóstico.

## Zotero (Better BibTeX)

Si gestionas las referencias con Zotero, puedes dejar que escriba por sí solo el `.bib` del proyecto y que la aplicación lo note sin que guardes nada.

1. En Zotero, instala el complemento [Better BibTeX](https://retorque.re/zotero-better-bibtex/).
2. Haz clic derecho en tu colección y elige **Export Collection…**
3. En **Format** elige **Better BibLaTeX**, marca **Keep updated** (exportación automática; en los ajustes de Better BibTeX, **Automatic export**, ponla en **On Change**) y guarda el fichero como `bib/tesis.bib` dentro de la carpeta del proyecto. En un proyecto que no es la tesis, cualquier `.bib` del proyecto sirve.

La aplicación mira cada 10 segundos, y al volver a su ventana, si cambió algún `.bib` que usa para completar citas. Si cambió, recarga la lista de claves y avisa con un mensaje breve, por ejemplo «Bibliografía actualizada: 3 referencias nuevas». Solo mira mientras hay un proyecto abierto y la pestaña está a la vista.

Si tienes abierto ese mismo `.bib` en el editor, se aplican las reglas de siempre: la aplicación avisa de que cambió en disco y nunca pisa tu texto sin preguntar.

## Tablas y figuras

En el menú **Insertar**:

- **Tabla…** convierte un `.csv` o `.xlsx` en una tabla LaTeX. La primera fila es la cabecera. El documento debe cargar `booktabs`, y también `siunitx` si marcas esa opción.
- **Figura…** ejecuta un script de Python y guarda el PDF que genera. El script recibe la ruta de salida como primer argumento. La primera vez se pide el intérprete de Python que debe usar, por si es distinto del de la aplicación.
- **PNG…** copia una imagen al proyecto y propone el entorno `figure`.

Un script de figura mínimo:

```python
import sys
import matplotlib.pyplot as plt

plt.plot([1, 2, 3])
plt.savefig(sys.argv[1])
```

## Chat con Claude

Es opcional. Necesita [Claude Code](https://claude.com/claude-code) instalado y una suscripción de Claude (Pro, Max, Ultra, Team o Enterprise).

1. Abre la pestaña **Chat**, a la derecha.
2. La primera vez, copia la orden que aparece, pégala en una ventana nueva de PowerShell e inicia sesión en el navegador. Cierra después esa ventana.
3. Pulsa **Comprobar de nuevo** y acepta el aviso.
4. Di sobre qué tema quieres escribir y pregunta.

**Enviar también** decide qué acompaña a tu mensaje: el fichero abierto, el texto seleccionado o nada más. **Detener** corta la respuesta y **Nueva** empieza otra conversación. **Cuenta** muestra la orden para cerrar la sesión.

Qué debes saber:

- **Cuenta.** La sesión del chat es independiente de la de Claude Code y se guarda en `.editor-latex\claude`, en tu carpeta de usuario.
- **Coste.** Gasta el límite de tu plan, que se comparte con Claude y Claude Code. Para no tener cargos extra, desactiva «Usage credits» en [los ajustes de tu cuenta](https://claude.ai/settings/usage).
- **Privacidad.** Tu mensaje, la conversación y el texto adjunto se envían a Anthropic. Claude Code añade también el correo de tu cuenta, la fecha y la versión de Windows. La aplicación tapa tu correo si aparece en una respuesta.
- **Conversación.** No se guarda: se pierde al recargar la página.
- **Tesis.** En los proyectos con una carpeta `capitulos`, Claude no redacta texto, solo lo revisa y resuelve dudas. Sigue el protocolo de IA de la Universidad de Cantabria.
- **Instrucciones.** Puedes cambiar cómo responde en `tools\editor\asistente\CLAUDE.md`. No hace falta reiniciar.

## Exportar a Word

Pasan el texto, la numeración, las siglas, las citas, las referencias cruzadas, las ecuaciones, las tablas y las imágenes. No pasan la maquetación, la portada ni los dibujos TikZ. Los avisos aparecen en la pestaña Compilación.

Al abrir el documento, Word pregunta si quieres actualizar los campos. Responde que sí para que se rellenen los índices.

Es una copia para leer o comentar: los cambios hechos en Word no vuelven al LaTeX.

## Atajos

| Teclas | Acción |
|---|---|
| F1 | Todos los atajos |
| Mayús+F1 | Comandos de LaTeX |
| Ctrl+K | Todos los comandos y ficheros |
| Ctrl+S | Guardar |
| Ctrl+Enter | Compilar |
| Ctrl+Mayús+Enter | Compilar solo el capítulo |
| Ctrl+J | Ver en el PDF la línea del cursor |
| F8 / Mayús+F8 | Error siguiente / anterior |
| Ctrl+F / Ctrl+H | Buscar / reemplazar en el fichero |
| F3 / Mayús+F3 | Coincidencia siguiente / anterior, con la búsqueda abierta |
| Ctrl+F, con el foco en el PDF | Buscar en el PDF |
| Ctrl+Mayús+F | Buscar en el proyecto (el botón de las dos flechas añade el reemplazo) |
| Ctrl+B / Ctrl+I | Negrita / cursiva en la selección; al repetir se quita |
| F12 o Ctrl+clic | Abrir la tabla, la etiqueta, la cita o el fichero que hay bajo el cursor |
| Mayús+F2 | Renombrar la label, la cita o la sigla que hay bajo el cursor |
| Tab | Tras insertar una figura, pasar del pie a la etiqueta |
| Ctrl+/ | Comentar o descomentar |
| Ctrl+Q | Plegar o desplegar |
| F2 | Cambiar el nombre del fichero seleccionado en la lista |
| Alt+AvPág / Alt+RePág | Fichero abierto siguiente / anterior |
| Alt+W | Cerrar el fichero |
| Supr o clic central | Cerrar la pestaña de fichero con el foco / pulsada |
| Alt+1 / Alt+2 | Mostrar u ocultar el panel izquierdo / derecho |
| Alt+3 | Modo concentración |
| Esc | Cerrar un diálogo |

Doble clic en el PDF lleva a la línea correspondiente del código.
