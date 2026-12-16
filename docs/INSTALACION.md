# Instalación

[Volver al README](../README.md)

## Requisitos

### Imprescindibles

| Programa | Para qué | Versión probada |
|---|---|---|
| Windows | Sistema operativo | Windows 11 |
| [Python](https://www.python.org/downloads/windows/) | Ejecutar la aplicación | 3.13.5 |
| [MiKTeX](https://miktex.org/download) | Compilar los documentos | 25.12 |
| Un navegador actual | Mostrar la interfaz | Basado en Chromium |

La aplicación no necesita ningún paquete de Python adicional. CodeMirror y PDF.js están incluidos en el repositorio.

No se ha probado con versiones anteriores de Python, con TeX Live, ni en Linux o macOS.

### Opcionales

Sin ellos la aplicación funciona, salvo la función indicada.

| Programa | Función que lo necesita | Versión probada |
|---|---|---|
| [Git](https://git-scm.com/download/win) | «Guardar versión» y los commits del historial | 2.54 |
| [pandoc](https://pandoc.org/installing.html) | Exportar a Word | 3.11 |
| openpyxl (paquete de Python) | Crear tablas desde `.xlsx`. Con `.csv` no hace falta | 3.1.5 |
| [SumatraPDF](https://www.sumatrapdfreader.org/download-free-pdf-viewer) | Abrir el PDF en una ventana aparte | 3.6.1 |
| [Claude Code](https://claude.com/claude-code), con una suscripción de Claude | Chat | 2.1.322 |
| pytest (paquete de Python) | Ejecutar los tests | 8.4.2 |

## Instalación guiada

Descarga la aplicación (paso 3) y ejecuta en su carpeta:

```powershell
.\instalar.cmd
```

Revisa el equipo y pregunta antes de instalar cada programa. Con `-Comprobar` solo revisa. `instalar.cmd` permite ejecutar `instalar.ps1` únicamente en esa ventana; no cambia la configuración de PowerShell.

Si Windows muestra un aviso de seguridad al abrirlo, es porque el fichero se ha descargado de internet. Comprueba que procede de este repositorio antes de continuar.

## Instalación manual

### 1. Python

Instálalo desde python.org con el lanzador `py`, que es la opción habitual del instalador. Compruébalo en PowerShell:

```powershell
py --version
```

### 2. MiKTeX

Instálalo y, en su configuración, permite que instale los paquetes que falten **sin preguntar**. La aplicación compila en segundo plano, y una pregunta de MiKTeX dejaría la compilación esperando.

Comprueba que los programas se encuentran:

```powershell
lualatex --version
```

```powershell
biber --version
```

MiKTeX incluye también `bibtex`, `makeglossaries-lite`, `synctex` y `pdftocairo`, que la aplicación usa cuando hacen falta.

### 3. La aplicación

```powershell
git clone https://github.com/keefmt/editor-latex.git
```

Sin Git, descarga el ZIP desde GitHub (botón **Code**, opción **Download ZIP**) y descomprímelo.

Elige bien la carpeta: los proyectos nuevos se crean en una carpeta `proyectos` situada **junto a** `editor-latex`, no dentro. Si clonas en `C:\LaTeX\editor-latex`, los proyectos irán a `C:\LaTeX\proyectos`.

### 4. Programas opcionales

Para crear tablas desde Excel:

```powershell
py -m pip install openpyxl
```

Para «Guardar versión», Git necesita saber quién eres. Solo hay que hacerlo una vez por equipo:

```powershell
git config --global user.name "Tu nombre"
```

```powershell
git config --global user.email "tu@correo.com"
```

#### SumatraPDF

El instalador no lo incluye, porque la aplicación ya muestra el PDF. La aplicación lo busca en `tools_ext\SumatraPDF\SumatraPDF-3.6.1-64.exe`, junto a la carpeta `editor-latex`. Si lo tienes en otro sitio, cambia la línea `SUMATRA = …` en estos dos ficheros:

- `tools\build.py`
- `tools\editor\server.py`

### 5. Arranque

Haz doble clic en `abrir.cmd` o, desde la carpeta `editor-latex`, ejecuta:

```powershell
py tools\editor.py
```

Se abre el navegador. Deja la ventana de la consola abierta mientras trabajas; para cerrar la aplicación, pulsa Ctrl+C en ella.

| Opción | Efecto |
|---|---|
| `--port 8770` | Usa otro puerto. El habitual es el 8765 |
| `--no-browser` | No abre el navegador. La dirección aparece en PowerShell |

### 6. Comprobación

1. Crea un proyecto con la plantilla «Documento básico».
2. Pulsa **Compilar**. La primera vez puede tardar, porque MiKTeX descarga paquetes.
3. Debe aparecer un PDF de una página. Si la ventana es estrecha, el panel del PDF empieza oculto: ábrelo con Alt+2.

## Actualización

Cierra la aplicación y ejecuta, en la carpeta `editor-latex`:

```powershell
git pull
```

Si la descargaste en ZIP, no sirve `git pull`: descarga el ZIP nuevo y copia su contenido sobre la carpeta.

Después vuelve a arrancarla. Si ya tenías la página abierta, recárgala con Ctrl+F5. Tus proyectos y tu configuración no cambian.

## Problemas frecuentes

| Síntoma | Causa y solución |
|---|---|
| El instalador no encuentra un programa recién instalado | Cierra la ventana y repite el instalador |
| El instalador dice que no hay `winget` | Instala los programas a mano con los enlaces de [Requisitos](#requisitos) |
| «No se encuentra el ejecutable: lualatex» | MiKTeX no está instalado o no está en el `PATH`. Cierra PowerShell, ábrelo de nuevo y prueba `lualatex --version` |
| «No se pudo abrir el puerto 8765» | La aplicación ya está abierta en otra ventana, o el puerto está ocupado. Usa `--port 8770` |
| «token no válido» | La página es de un arranque anterior. Usa la dirección que aparece en PowerShell, que cambia cada vez |
| La primera compilación no termina | MiKTeX está descargando paquetes o esperando una respuesta. Revisa el paso 2 |
| Un error sigue saliendo después de corregirlo | Menú «Más acciones», **Limpiar y recompilar** |
| Word: «build\tesis.docx está abierto en Word» | Cierra el documento y vuelve a exportar |
| SumatraPDF no se abre | La ruta no es la de tu equipo. Revisa el paso 4 |
| `editor-latex` aparece entre los proyectos recientes | Es normal la primera vez. No es un documento: quítalo de la lista con la ✕ |
| Aparecen avisos de MiKTeX sobre actualizaciones | No afectan al resultado. Desaparecen al buscar actualizaciones en MiKTeX Console |

## Desinstalación

Si has usado el chat, cierra antes su sesión con el botón **Cuenta** y borra la carpeta `.editor-latex` de tu carpeta de usuario.

Borra la carpeta `editor-latex`. Dentro están también tu configuración y las copias automáticas (`tools\editor\.copias\` y `tools\editor\.respaldos\`), así que comprueba antes que no las necesitas. La carpeta `proyectos` es independiente y contiene tus documentos.
