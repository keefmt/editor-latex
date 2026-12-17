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

Con el ZIP de GitHub, la carpeta se llama `editor-latex-main`; sustituye `editor-latex` por ese nombre en las órdenes de esta guía.

Si Windows muestra un aviso de seguridad al abrirlo, es porque el fichero se ha descargado de internet. Comprueba que procede de este repositorio antes de continuar.

No hace falta ser administrador. El instalador deja un registro en `instalar.log`, junto a él. Si algo falla, ese fichero explica en qué paso.

Códigos de salida de `instalar.cmd`, por si lo lanzas desde otro programa:

| Código | Significado |
|---|---|
| 0 | Todo bien |
| 10 | Falta Python o MiKTeX |
| 11 | El documento de prueba no compila |
| 12 | El equipo o la carpeta no sirven (carpeta incompleta, PowerShell restringido por la organización) |

## Instalación manual

### 1. Python

Instálalo desde python.org (versión 3.9 o posterior; la probada es la 3.13) y marca «Add python.exe to PATH». Compruébalo en PowerShell, en una ventana nueva:

```powershell
py --version
```

Si `py` no existe pero `python --version` da una versión, también vale: `abrir.cmd` prueba `py`, `python` y las carpetas habituales de Python. El «python» que solo abre la tienda de Microsoft no cuenta.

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

Si quieres una ruta fija, indícala al final: `git clone https://github.com/keefmt/editor-latex.git C:\LaTeX\editor-latex`. El repositorio es privado: Git pedirá iniciar sesión en GitHub la primera vez. Después, `instalar.cmd` y `abrir.cmd` funcionan igual que con el ZIP, y `git pull` actualiza.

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

También puedes usar el botón **Actualizar** de la cabecera de la aplicación: hace lo mismo (`git fetch` y avance sin conflictos) y te dice qué cambia. Detalles en [USO.md](USO.md#actualizar-la-aplicación). Si la versión nueva modifica `instalar.ps1` o `instalar.cmd`, vuelve a ejecutar `instalar.cmd`.

Si la descargaste en ZIP, no sirve `git pull`: descarga el ZIP nuevo y copia su contenido sobre la carpeta.

Después vuelve a arrancarla. Si ya tenías la página abierta, recárgala con Ctrl+F5. Tus proyectos y tu configuración no cambian.

## Problemas frecuentes

Antes de nada, abre `instalar.log` (junto a `instalar.cmd`): dice en qué paso falló. Si pides ayuda, envíalo.

Si algo falla tras instalar, abre **Diagnóstico del entorno** en la aplicación (Ctrl+K y escribe «diagnóstico»): dice qué programa falta y cómo arreglarlo. Con **Copiar informe** puedes enviarlo a quien te ayude.

### Al descargar y arrancar el instalador

| Síntoma | Causa y solución |
|---|---|
| GitHub dice «404» o no deja clonar | El repositorio es privado: hace falta una cuenta de GitHub con acceso concedido por el propietario |
| «No se reconoce `.\editor-latex\instalar.cmd`» | Con el ZIP la carpeta se llama `editor-latex-main`. Entra en ella y haz doble clic en `instalar.cmd` |
| «Falta tools\build.py» o el instalador se cierra enseguida | Has ejecutado el ZIP sin extraerlo. Clic derecho en el ZIP, **Extraer todo**, y repite desde la carpeta extraída |
| Windows avisa «protegió su PC» (SmartScreen) o «no se puede verificar el editor» | Es normal en ficheros bajados de internet. Pulsa **Más información** y **Ejecutar de todas formas** si confías en el origen. Para evitarlo: Propiedades del ZIP, **Desbloquear**, antes de extraer |
| «La ejecución de scripts está deshabilitada» o «no está firmado digitalmente» | Una directiva de tu organización restringe PowerShell. El instalador no la cambia: instala a mano con esta guía, o pide ayuda a quien administra el equipo. Si es un ZIP, prueba antes a **Desbloquear** el ZIP y volver a extraerlo |
| PowerShell en «modo restringido» | Igual que el anterior: instalación manual |
| La ventana se cierra sola | Abre `instalar.cmd` con doble clic desde la carpeta extraída, o ejecútalo desde PowerShell para ver el mensaje |
| Salen símbolos raros en lugar de acentos | Solo afecta a la pantalla. El registro `instalar.log` está en UTF-8 |

### Carpeta y equipo

| Síntoma | Causa y solución |
|---|---|
| Aviso por ruta larga, con acentos, ñ o espacios | Funciona, pero si algo falla usa una ruta corta y sencilla, como `C:\LaTeX\editor-latex` |
| Aviso de OneDrive | La sincronización puede bloquear ficheros mientras compilas. Mueve la carpeta fuera de OneDrive |
| Aviso de unidad de red | Funciona mal (lenta, Git protesta por el propietario). Copia la carpeta a `C:\` |
| Equipo con Windows ARM64 | Python y MiKTeX funcionan por emulación x64. Sin verificar |
| Cuenta sin administrador | No hace falta: Python y MiKTeX se instalan para tu usuario. Solo Git puede pedir permiso de administrador; es opcional |

### Instalación de programas

| Síntoma | Causa y solución |
|---|---|
| El instalador dice que no hay `winget` | Windows 10 antiguo o «Instalador de aplicación» sin actualizar. Actualízalo en Microsoft Store (o https://aka.ms/getwinget), o instala los programas a mano: el instalador muestra los pasos exactos |
| `winget` se queda esperando | Ya se le pasan los acuerdos de origen y de paquete. Si aun así no avanza, ciérralo, ejecuta `winget source update` y repite |
| `winget` falla con un código de error | Sin conexión o detrás de un proxy, o sin permiso. Instala a mano con los enlaces de [Requisitos](#requisitos) |
| El instalador no encuentra un programa recién instalado | Cierra la ventana y repite el instalador. Lo normal es que ya lo encuentre: relee el `PATH` |
| «Python no encontrado», pero está instalado | Puede ser el Python de la Microsoft Store o Anaconda sin `py`. Con `python --version` en una ventana nueva debe dar 3.9 o más. Si dice que abre la tienda, es el atajo falso de Windows: instala desde python.org |
| `openpyxl` no se instala | Es opcional. Sin conexión o proxy no se puede descargar. Los `.csv` funcionan sin él |
| MiKTeX: «major issue: So far, you have not checked for MiKTeX updates» | Es un aviso, no un error. Desaparece al buscar actualizaciones en MiKTeX Console |
| MiKTeX se queda pidiendo confirmación | Activa la instalación de paquetes «sin preguntar» (el instalador lo ofrece) |
| La primera compilación parece colgada (varios minutos) | MiKTeX genera el formato de LuaLaTeX y descarga paquetes. Espera. Para hacerlo antes, en PowerShell: `miktex formats build lualatex` |
| MiKTeX no descarga paquetes | Proxy o cortafuegos de la red. Configura el proxy en MiKTeX Console, **Settings** |
| `latexmk` no está disponible | No importa: la aplicación no lo usa |
| Git: «Guardar versión» falla | Falta el nombre y el correo (el instalador los pide). Si Git no está instalado, esa función no está disponible |

### Al abrir la aplicación

| Síntoma | Causa y solución |
|---|---|
| «No se encuentra Python» al abrir | Ejecuta `instalar.cmd`. `abrir.cmd` prueba `py`, `python` y las carpetas habituales de Python |
| El navegador no se abre | Copia en él la dirección `http://127.0.0.1:…` que aparece en la ventana negra |
| El antivirus bloquea Python o la aplicación | Permite `python.exe` y la carpeta de la aplicación. La aplicación solo escucha en tu propio equipo (127.0.0.1), así que el cortafuegos de Windows no debería preguntar |

### Al usar la aplicación

| Síntoma | Causa y solución |
|---|---|
| «No se encuentra el ejecutable: lualatex» | MiKTeX no está instalado o no está en el `PATH`. Cierra PowerShell, ábrelo de nuevo y prueba `lualatex --version`. El **Diagnóstico del entorno** lo confirma |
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
