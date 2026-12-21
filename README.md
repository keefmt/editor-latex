<img src="docs/img/logo.svg" alt="" width="72">

# Editor LaTeX local

Aplicación para escribir documentos LaTeX en tu propio equipo, con el estilo de Overleaf: los ficheros a la izquierda, el editor en el centro y el PDF a la derecha. Una vez instalada, funciona sin conexión y los documentos no salen del ordenador, salvo lo que envíes a Claude si usas el chat, que es opcional.

Nació para escribir una tesis doctoral, pero sirve para cualquier documento LaTeX: artículos, informes o libros.

![Ventana principal: ficheros, editor y PDF](docs/img/editor.png)

**Contenido:** [Instalación](#instalación) · [Primer documento](#primer-documento) · [Funciones](#funciones) · [Atajos](#atajos) · [Limitaciones](#limitaciones) · [Más documentación](#más-documentación)

## Instalación

Solo para Windows. Un instalador guiado revisa el equipo, explica para qué sirve cada programa que falta y pregunta antes de instalarlo.

**1. Descarga la aplicación.** Abre PowerShell en la carpeta donde quieras tenerla y ejecuta:

```powershell
git clone https://github.com/keefmt/editor-latex.git
```

Flujo completo con Git, en PowerShell (necesitas [Git](https://git-scm.com/download/win) y haber iniciado sesión en GitHub; Python lo instala el paso 2):

```powershell
git clone https://github.com/keefmt/editor-latex.git C:\LaTeX\editor-latex
```

```powershell
C:\LaTeX\editor-latex\instalar.cmd
```

```powershell
C:\LaTeX\editor-latex\abrir.cmd
```

Para actualizar más adelante, con la aplicación cerrada: `git -C C:\LaTeX\editor-latex pull`. Con `git clone` el fichero no lleva la marca de descarga de internet, así que Windows no muestra avisos de SmartScreen.

Si no tienes Git, pulsa **Code** y **Download ZIP** en esta página. Antes de extraerlo, haz clic derecho en el ZIP, **Propiedades**, marca **Desbloquear** (si aparece) y **Aceptar**; después, clic derecho y **Extraer todo**. No ejecutes nada desde dentro del ZIP. La carpeta resultante se llama `editor-latex-main`, no `editor-latex`. Mejor en una ruta corta, como `C:\LaTeX`. El repositorio es privado: necesitas una cuenta de GitHub con acceso.

**2. Ejecuta el instalador.** Haz doble clic en `instalar.cmd`, dentro de la carpeta descargada (`editor-latex` con Git, `editor-latex-main` con el ZIP), o escribe, según el caso:

```powershell
.\editor-latex\instalar.cmd
```

```powershell
.\editor-latex-main\instalar.cmd
```

El instalador deja un registro en `instalar.log`, dentro de esa carpeta. Si algo falla, envía ese fichero a quien te ayude.

**3. Abre la aplicación** con un doble clic en `abrir.cmd`. Deja abierta la ventana negra mientras trabajas; para cerrar la aplicación, pulsa Ctrl+C en ella.

### Qué hace el instalador

| Paso | Programa | ¿Hace falta? |
|---|---|---|
| 1 | Python | Sí. Ejecuta la aplicación |
| 2 | MiKTeX | Sí. Genera el PDF |
| 3 | Git | Opcional. Para «Guardar versión» y para actualizar la aplicación |
| 4 | pandoc | Opcional. Para exportar a Word |
| 5 | Ajustes de MiKTeX | Permite que descargue solo los paquetes LaTeX que falten |
| 6 | openpyxl | Opcional. Para crear tablas desde Excel |
| 7 | Nombre y correo para Git | Solo si no están configurados. Quedan en tu equipo |
| 8 | Prueba | Compila un documento de ejemplo en una carpeta temporal y la borra |

Los programas se instalan con `winget`, el gestor de paquetes de Windows. Puedes repetir el instalador cuando quieras: lo que ya está no se toca.

Para revisar el equipo sin instalar ni cambiar nada:

```powershell
.\editor-latex\instalar.cmd -Comprobar
```

(Con el ZIP, cambia `editor-latex` por `editor-latex-main`.)

Si prefieres instalarlo a mano o algo falla, consulta la [guía de instalación](docs/INSTALACION.md).

## Primer documento

1. En la pantalla de proyectos, escribe un nombre y deja la plantilla «Documento básico».
2. Pulsa **Crear proyecto**.
3. Pulsa **Compilar**. El PDF aparece a la derecha.

La primera compilación puede tardar, porque MiKTeX descarga los paquetes que necesita.

## Funciones

### Proyectos y plantillas

![Pantalla de proyectos](docs/img/proyectos.png)

- Abre un proyecto reciente o cualquier carpeta que contenga un documento LaTeX.
- Abre un proyecto completo desde un ZIP de Overleaf o de otro editor LaTeX.
- Crea proyectos desde «Documento básico» o desde una carpeta tuya, y elige la plantilla predeterminada. La plantilla se copia y no se modifica.
- Compila `main.tex` o el documento principal que indiques, con LuaLaTeX, XeLaTeX o pdfLaTeX. La bibliografía puede ser de biblatex o de BibTeX.
- Si hay una carpeta `capitulos`, organiza el proyecto por capítulos, con sus figuras, tablas y siglas.

### Escritura

![Autocompletado de citas con autor, año y título](docs/img/citas.png)

- **Vista previa de ecuaciones.** Con el cursor dentro de una fórmula, un globo la dibuja con KaTeX sin compilar (ver `docs\USO.md`; es aproximada, la compilación manda).
- **Autocompletado.** Al teclear `\` aparecen comandos y entornos. Dentro de `\cite{` se busca por clave, autor, año o título; dentro de `\ref{` o `\cref{`, por la etiqueta o por el pie de la figura o tabla, y dentro de `\gls{`, entre las siglas. En `\includegraphics{` e `\input{` propone las imágenes y los ficheros `.tex` del proyecto.
- **Ir a la definición.** F12 o Ctrl+clic sobre una etiqueta, una cita o un fichero abre el sitio donde está definido.
- **Formato rápido.** Ctrl+B pone la selección en negrita (`\textbf`) y Ctrl+I en cursiva (`\textit`); al repetir, se quita.
- **Pegar o arrastrar una imagen.** Pega una captura o arrastra un PNG al editor y se abre «Importar PNG» ya relleno. Al importar, se inserta la figura con el cursor en el pie; Tab pasa del pie a la etiqueta.
- **Pestañas.** Varios ficheros abiertos; cada uno conserva el cursor y lo que se puede deshacer. Al volver, se recupera la sesión.
- **Autoguardado** unos segundos después de dejar de escribir.
- **Edición.** Cierre automático de llaves, plegado de secciones y entornos, y comentar líneas con Ctrl+/.
- **Ficheros.** «Nuevo capítulo…» o «Nuevo fichero…» lo crea y lo añade al documento principal. F2 cambia el nombre y actualiza los `\include` e `\input` que lo usan.
- **Recuento.** Palabras y pendientes (`\todo`) de cada fichero, y una meta diaria de palabras en la barra inferior.

### Navegación y búsqueda

![Búsqueda en todo el proyecto](docs/img/buscar.png)

La columna izquierda tiene cinco pestañas:

| Pestaña | Contenido |
|---|---|
| Ficheros | Documentos del proyecto, con palabras y pendientes. `main.tex` y el preámbulo están en el grupo «estructura», plegado |
| Esquema | Secciones del fichero abierto o de todo el proyecto, con los `\input` expandidos en su sitio |
| Pendientes | Todos los `\todo` del proyecto, con autor opcional, filtro por autor y exportación a texto o PDF |
| Buscar | Búsqueda en todo el proyecto, con expresiones regulares, y reemplazo con vista previa y deshacer |
| Figuras | Figuras y tablas, con vista previa |

Con Ctrl+F y Ctrl+H se busca y se reemplaza en el fichero abierto. Ctrl+K abre una lista con todos los comandos y ficheros:

![Lista de comandos](docs/img/comandos.png)

### Compilación y errores

![Un error, señalado en la lista y en el margen](docs/img/errores.png)

- **Errores claros.** Cada error aparece en la lista y en el margen del editor, explicado en español: dice, por ejemplo, qué fichero falta o qué llave quedó abierta. Se muestran todos de una vez, sin repetidos y hasta 10. Púlsalo, o usa F8, para ir a su línea. Las citas y referencias sin resolver se marcan igual.
- **Solo lo necesario.** Biber, los glosarios y las pasadas de LaTeX se repiten solo si cambió algo que leen, así que recompilar tras un cambio pequeño es más rápido.
- **LuaLaTeX o pdfLaTeX con un botón.** El botón con el nombre del motor, junto a «Compilar», cambia de uno a otro, adapta el documento y lo compila. Si no compila con el otro motor, lo deja como estaba y explica por qué.
- **Solo este capítulo.** En proyectos con capítulos, compila únicamente el que tienes abierto. Usa su propia carpeta de compilación, así que la compilación completa siguiente no empieza de cero.
- **Compilar con el panel plegado.** Si ocultas el panel del PDF, el botón «Compilar» aparece en la cabecera.
- **El último PDF no se pierde.** Si la compilación falla, se sigue mostrando el último completo, con su hora.
- **Cancelar.** Detiene una compilación en marcha.
- **Ajustes.** Tema, letra, ajuste de línea, tabulador, autoguardado, tiempo máximo de compilación, ruta de SumatraPDF, copias automáticas y vigilancia del `.bib` en una sola pantalla (Ctrl+K y «ajustes»), con un botón para que MiKTeX instale solo los paquetes que falten. [Detalles](docs/USO.md#ajustes).
- **Diagnóstico del entorno.** Ctrl+K y «diagnóstico»: comprueba Python, LuaLaTeX, Biber, MiKTeX y Git, y explica cómo arreglar lo que falte. No instala nada; solo cambia MiKTeX si pulsas «Arreglar…» y lo confirmas. [Detalles](docs/USO.md#diagnóstico-del-entorno).

El menú «Más acciones» reúne el resto:

![Menú «Más acciones»](docs/img/acciones.png)

| Acción | Qué hace |
|---|---|
| Sin imágenes | Compila con un recuadro del mismo tamaño en el lugar de cada imagen. Las páginas no cambian |
| Comprobar referencias | Busca citas, etiquetas y siglas que no existen |
| Antes de entregar | Informe de bloqueantes, cosas por revisar e información: errores, citas rotas, pendientes, caracteres invisibles y si el PDF está al día. [Detalles](docs/USO.md#antes-de-entregar) |
| Limpiar y recompilar | Borra los ficheros auxiliares y compila de cero |
| Word | Descarga el documento en `.docx` |
| SumatraPDF | Abre el PDF en ese programa. Requiere [ajustar su ruta](docs/INSTALACION.md#sumatrapdf) |

### Llevar el proyecto a Overleaf

El botón **Descargar LaTeX**, en la cabecera, descarga el proyecto completo en un ZIP que se puede subir tal cual, sin los ficheros de compilación. Al terminar indica cómo subirlo a Overleaf y qué compilador elegir, y avisa si se supera algún límite de Overleaf. Detalles en la [guía de uso](docs/USO.md#llevar-el-proyecto-a-overleaf-u-otro-editor).

### PDF integrado

- Doble clic en el PDF lleva a esa línea del código. Ctrl+J hace lo contrario: señala en el PDF la línea del cursor.
- Conserva la página y el zoom al recompilar.
- Ctrl+F, con el foco en el PDF, busca en él.

### Historial y versiones

![Comparación con una versión anterior](docs/img/historial.png)

- **Copias automáticas** al guardar, como mucho una cada 10 minutos.
- **Guardar versión** crea un commit local de Git con los ficheros que marques. La aplicación nunca hace `git push`.
- **Historial** reúne las dos, marca los cambios palabra a palabra y permite restaurar un fichero. Restaurar se deshace con Ctrl+Z.
- **Copia de seguridad** guarda todo el proyecto, con fecha y hora, en la carpeta que elijas, mejor en otro disco. [Cómo se restaura](docs/USO.md#copia-de-seguridad).
- **Actualizar** busca en GitHub una versión nueva de la aplicación y, si aceptas, la instala. Solo funciona con `git clone`; no pisa cambios tuyos y no hace `git push`. [Cómo funciona](docs/USO.md#actualizar-la-aplicación).
- **Avisos.** Si el fichero cambia en el disco o no se puede guardar, la aplicación avisa y conserva tu texto.

### Tablas y figuras

![Explorador de figuras con vista previa](docs/img/figuras.png)

- **Tabla…** convierte un `.csv` o `.xlsx` en una tabla LaTeX.
- **Figura…** ejecuta un script de Python y guarda el PDF que genera.
- **PNG…** copia una imagen al proyecto y propone el entorno `figure`. También se puede pegar o arrastrar al editor.
- La pestaña Figuras inserta cualquiera de ellas en el cursor, indica dónde se usa y copia su etiqueta.

![Crear una tabla desde un CSV o un Excel](docs/img/tabla.png)

### Chat con Claude (opcional)

La pestaña **Chat** permite preguntar a Claude sobre tu texto o sobre LaTeX. Pregunta siempre sobre qué tema quieres escribir y responde como editor de LaTeX y especialista en ese tema.

- **Cada persona usa su cuenta.** Necesita [Claude Code](https://claude.com/claude-code) y una suscripción de Claude (Pro o superior). La primera vez se inicia sesión con una orden que muestra la pestaña. La aplicación no ve la contraseña.
- **Sin clave de API.** Gasta el límite de tu plan. Si la cuenta es de pago por API, el chat no la usa.
- **Solo lee lo que le envías.** Claude no puede abrir otros ficheros ni cambiar nada, y la conversación no se guarda.
- **A tu medida.** Sus instrucciones están en `tools\editor\asistente\CLAUDE.md`.

Lo que envías va a Anthropic. Detalles en la [guía de uso](docs/USO.md#chat-con-claude).

### Exportación a Word

Pasan el texto, la numeración, las siglas, las citas, las referencias cruzadas, las ecuaciones, las tablas y las imágenes. No pasan la maquetación, la portada ni los dibujos TikZ. Es una copia para leer o comentar: los cambios hechos en Word no vuelven al LaTeX.

### Aspecto

| Modo oscuro | Modo concentración (Alt+3) |
|---|---|
| ![Modo oscuro](docs/img/oscuro.png) | ![Modo concentración](docs/img/concentracion.png) |

Los paneles se redimensionan y se ocultan. Desde Ctrl+K se cambian el tamaño de la letra y el ancho del renglón.

## Atajos

F1 los muestra todos dentro de la aplicación.

| Teclas | Acción |
|---|---|
| Ctrl+Enter | Compilar |
| Ctrl+Mayús+Enter | Compilar solo el capítulo |
| Ctrl+S | Guardar |
| Ctrl+K | Comandos y ficheros |
| Ctrl+J | Ver en el PDF la línea del cursor |
| Ctrl+B / Ctrl+I | Negrita / cursiva |
| F12 o Ctrl+clic | Ir a la definición de la etiqueta, la cita o el fichero |
| Mayús+F2 | Renombrar la label, la cita o la sigla bajo el cursor |
| Ctrl+F / Ctrl+H | Buscar / reemplazar |
| Ctrl+Mayús+F | Buscar en el proyecto |
| F8 | Ir al error siguiente |
| Alt+1 / Alt+2 | Ocultar el panel izquierdo / derecho |
| Alt+3 | Modo concentración |

## Limitaciones

- Solo se ha probado en Windows 11 con Python 3.13 y MiKTeX 25.12.
- Es para una sola persona en un solo equipo. No hay edición compartida.
- Solo hay un proyecto abierto a la vez.
- Las copias automáticas están en el mismo disco, así que no sustituyen a una copia de seguridad. Esta se hace a mano, con su botón.
- Compilar un documento o ejecutar un script de figura es ejecutar código. Abre solo los que sean de confianza.

## Más documentación

| Documento | Contenido |
|---|---|
| [Instalación](docs/INSTALACION.md) | Instalación manual, actualización, problemas frecuentes y desinstalación |
| [Uso](docs/USO.md) | Detalles de cada función y todos los atajos |
| [Desarrollo](docs/DESARROLLO.md) | Estructura del código, herramientas de consola, seguridad y tests |

Las capturas muestran un documento de ejemplo con datos inventados.

## Licencia

Este repositorio no tiene todavía una licencia propia. Los componentes de terceros conservan la suya: CodeMirror 5.65.18 (MIT), KaTeX 0.19.1 (MIT) y PDF.js 6.5.438 (Apache 2.0), todos en `tools\editor\static\vendor\`.
