# Editor LaTeX local

Aplicación local para escribir documentos LaTeX, al estilo de Overleaf pero sin conexión. Un servidor en Python (solo biblioteca estándar) atiende en `127.0.0.1` y la interfaz se abre en el navegador.

## Requisitos

- Windows y Python 3.13.
- Una distribución LaTeX con LuaLaTeX y biber (probado con MiKTeX).
- Opcionales: git (versiones), pandoc 3.11 (exportar a Word), openpyxl (tablas desde `.xlsx`) y SumatraPDF. La ruta de SumatraPDF está fijada en la variable `SUMATRA` de `tools\build.py` y `tools\editor\server.py`, y hay que adaptarla a cada equipo.

## Uso

```powershell
py tools\editor.py
```

Admite `--port 8765` y `--no-browser`. Al arrancar muestra los proyectos: abrir una carpeta con un documento LaTeX o crear uno con una plantilla. Los proyectos nuevos se guardan en la carpeta `proyectos`, junto a la de este repositorio.

La primera vez aparece esta misma carpeta en la lista de recientes. No es un documento y se puede quitar de la lista.

## Qué hace

- Editor con pestañas, autoguardado, autocompletado, búsqueda y plegado.
- Compilación con errores clicables y visor de PDF con salto entre el código y la página.
- Historial por fichero, con comparación y restauración, y commits locales. Nunca hace push.
- Crear y renombrar capítulos, tablas desde CSV o Excel, figuras desde un script e importación de PNG.
- Exportación a Word y a ZIP.

Un proyecto con carpeta `capitulos` se trata como una tesis, con numeración de capítulos y subcarpetas `figuras\capNN\`. En los demás se listan todos los `.tex` y `.bib`.

## Tests

```powershell
py -m pytest tools\editor -q
```

## Componentes de terceros

En `tools\editor\static\vendor\` se incluyen CodeMirror 5.65.18 (licencia MIT) y PDF.js 6.5.438 (licencia Apache 2.0, con sus fuentes). Las licencias de PDF.js están en su carpeta.
