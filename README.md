# Editor LaTeX local

Aplicación para escribir documentos LaTeX en tu propio equipo, con el estilo de Overleaf: los ficheros a la izquierda, el editor en el centro y el PDF a la derecha. Funciona sin conexión y los documentos no salen del ordenador.

Nació para escribir una tesis doctoral, pero sirve para cualquier documento LaTeX: artículos, informes o libros.

## Qué ofrece

- **Escritura:** varios ficheros en pestañas, autoguardado, búsqueda y reemplazo, plegado, y autocompletado de comandos, citas, etiquetas y siglas.
- **Compilación:** errores que llevan a su línea, compilación de un solo capítulo y compilación rápida sin imágenes.
- **PDF integrado:** doble clic en el PDF para ir al código, y Ctrl+J para el camino contrario.
- **Protección del texto:** historial por fichero con comparación y restauración, copias automáticas y commits locales de git. La aplicación nunca hace `git push`.
- **Tablas y figuras:** tablas desde CSV o Excel, figuras desde un script de Python e importación de PNG.
- **Exportación:** a Word y a ZIP.

## Inicio rápido

Necesitas Windows, Python 3 y MiKTeX. La lista completa está en la [guía de instalación](docs/INSTALACION.md).

```powershell
git clone https://github.com/keefmt/editor-latex.git
cd editor-latex
py tools\editor.py
```

Se abrirá el navegador con la pantalla de proyectos. Escribe un nombre, deja la plantilla «Documento básico» y pulsa **Crear proyecto**. Dentro, pulsa **Compilar** para ver el PDF.

El repositorio es privado: para clonarlo hace falta una cuenta de GitHub con acceso.

## Documentación

| Documento | Contenido |
|---|---|
| [Instalación](docs/INSTALACION.md) | Requisitos, pasos, programas opcionales y problemas frecuentes |
| [Uso](docs/USO.md) | Proyectos, escritura, compilación, historial, exportación y atajos |
| [Desarrollo](docs/DESARROLLO.md) | Estructura del código, herramientas de consola, seguridad y tests |

## Limitaciones

- Solo se ha probado en Windows 11 con Python 3.13 y MiKTeX 25.12.
- Es para una sola persona en un solo equipo. No hay edición compartida.
- Solo hay un proyecto abierto a la vez.
- Las copias automáticas están en el mismo disco, así que no sustituyen a una copia de seguridad.

## Licencia

Este repositorio no tiene todavía una licencia propia. Los componentes de terceros conservan la suya: CodeMirror 5.65.18 (MIT) y PDF.js 6.5.438 (Apache 2.0), ambos en `tools\editor\static\vendor\`.
