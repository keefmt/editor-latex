# Uso

[Volver al README](../README.md)

## Proyectos y plantillas

Al arrancar aparece la pantalla de proyectos. Desde ella puedes:

- **Abrir** un proyecto reciente u otra carpeta que contenga un documento LaTeX.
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
- La columna izquierda tiene pestañas para los ficheros, el esquema, los `\todo` pendientes, la búsqueda en todo el proyecto y las figuras.
- **Nuevo capítulo…** o **Nuevo fichero…**, al final de la lista, crea el fichero y lo añade al documento principal.
- F2 o el lápiz cambia el nombre de un fichero y actualiza los `\include` e `\input` que lo usan.
- La aplicación no borra ficheros del documento.

Un fichero que no esté en UTF-8 se abre en solo lectura, con un botón para convertirlo.

## Aspecto

- El botón del sol o la luna cambia entre el modo claro y el oscuro.
- Desde Ctrl+K se cambian el tamaño de la letra del editor (de 13 a 18 px) y el ancho del renglón (80, 90 o 100 caracteres, o completo). Se recuerdan.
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
| Limpiar y recompilar | Borra los ficheros auxiliares y compila de cero |
| Word | Compila y descarga el documento en `.docx` |
| SumatraPDF | Abre el PDF en ese programa |

## Llevar el proyecto a Overleaf u otro editor

**Descargar LaTeX**, en la cabecera, guarda los cambios y descarga el proyecto en un ZIP: textos, figuras y bibliografía, sin los ficheros de compilación ni el historial de git. En ventanas estrechas el botón muestra solo el icono.

1. En Overleaf, crea un proyecto con **Upload Project** y elige el ZIP.
2. En los ajustes del proyecto, pon **Compiler** en el motor que indica la aplicación al descargar. Suele ser LuaLaTeX; Overleaf usa pdfLaTeX si no lo cambias.
3. Si el documento principal no es `main.tex`, elígelo en **Main document**.

En otro editor, descomprime el ZIP y compila el documento principal con ese mismo motor. Es una copia: los cambios hechos fuera no vuelven a la aplicación.

## Historial y versiones

Hay dos formas de conservar versiones:

1. **Copias automáticas.** Al guardar, la aplicación copia la versión anterior del fichero, como mucho una vez cada 10 minutos. Conserva las 100 últimas y una por cada día anterior.
2. **Guardar versión.** Crea un commit local de git con los ficheros que marques. Necesita Git.

El botón **Historial** muestra las dos para el fichero abierto y marca los cambios palabra a palabra. **Restaurar esta versión** cambia solo ese fichero y guarda antes una copia del texto actual. Se puede deshacer con Ctrl+Z.

Las copias están en tu mismo disco. Guarda además una copia de seguridad en otro sitio.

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
| Ctrl+K | Todos los comandos y ficheros |
| Ctrl+S | Guardar |
| Ctrl+Enter | Compilar |
| Ctrl+Mayús+Enter | Compilar solo el capítulo |
| Ctrl+J | Ver en el PDF la línea del cursor |
| F8 / Mayús+F8 | Error siguiente / anterior |
| Ctrl+F / Ctrl+H | Buscar / reemplazar en el fichero |
| F3 | Coincidencia siguiente, con la búsqueda abierta |
| Ctrl+Mayús+F | Buscar en el proyecto |
| Ctrl+/ | Comentar o descomentar |
| Ctrl+Q | Plegar o desplegar |
| F2 | Cambiar el nombre del fichero seleccionado en la lista |
| Alt+AvPág / Alt+RePág | Fichero abierto siguiente / anterior |
| Alt+W | Cerrar el fichero |
| Alt+1 / Alt+2 | Mostrar u ocultar el panel izquierdo / derecho |
| Alt+3 | Modo concentración |
| Esc | Cerrar un diálogo |

Doble clic en el PDF lleva a la línea correspondiente del código.
