# 04 · Plan de remediación

Primero, no perder trabajo; después, no cambiar lo dicho; luego, privacidad. Ninguna función nueva entra antes de cerrar la 0.2.1.

## Orden

| Ticket | Título | Versión | Costo | Origen |
|---|---|---|---|---|
| [TC-001](#tc-001) | No perder un trabajo sin preguntar | 0.2.1 | XS | AUD-003, HA-01 |
| [TC-002](#tc-002) | Exportar videos largos sin agotar la memoria | 0.2.1 | S | AUD-008, HA-02 |
| [TC-003](#tc-003) | Un reintento aporta signos, nunca palabras | 0.2.1 | S | AUD-002, AUD-013 |
| [TC-004](#tc-004) | Reconocer el fin real de una frase | 0.2.1 | XS | HA-08 |
| [TC-005](#tc-005) | Decir la verdad sobre lo que sale del equipo | 0.2.1 | S | AUD-004, AUD-014, AUD-015, HA-03, HA-06 |
| [TC-006](#tc-006) | Cerrar los huecos del proceso | 0.2.1 | XS | AUD-001, AUD-005, HA-05, HA-11 |
| [TC-008](#tc-008) | Resistir y poder diagnosticar una falla no prevista | 0.2.1 | S | HA-09, HA-10 |
| [TC-010](#tc-010) | Guardar el trabajo mientras ocurre | 0.3.0 | M | AUD-003 |
| [TC-011](#tc-011) | Recuperar, retomar y eliminar proyectos | 0.3.0 | M | AUD-003 |
| [TC-012](#tc-012) | Mostrar lo dudoso en vez de ocultarlo | 0.3.0 | M | AUD-002, AUD-009, HA-04 |
| [TC-013](#tc-013) | Documentos que digan qué son | 0.3.0 | S | AUD-011 |
| [TC-014](#tc-014) | Medir la voz con personas reales | 0.3.0 | M | AUD-009 |

**Entrega sugerida de la 0.2.1**, en cuatro cambios que se revisan por separado:

1. TC-001 y TC-008: conservar el trabajo.
2. TC-002: memoria del PDF.
3. TC-003 y TC-004: fidelidad.
4. TC-005 y TC-006: privacidad, documentación y proceso.

El número TC-007 no se usa: Pillow quedó dentro de TC-006. TC-009 queda libre para lo que aparezca al estabilizar.

Cada ticket entra por pull request. No hay uniones ni publicaciones automáticas.

<a id="tc-001"></a>

## TC-001 · No perder un trabajo sin preguntar

| Campo | Detalle |
|---|---|
| Objetivo | Que ningún resultado se elimine sin que la persona lo confirme. |
| Problema | Cerrar o abrir otro video borra un trabajo sin exportar si no hubo correcciones. |
| Alcance | Considerar pendiente todo resultado con texto o capturas que no se haya exportado. Un documento con texto (PDF, Markdown, TXT o SRT) cuenta como guardado del texto; exportar solo PNG, no. Un solo mensaje, que diga qué se perdería. |
| Fuera de alcance | Guardar proyectos. |
| Archivos posibles | `viewmodels/{session,processing,review,export}.py`, `views/main_window.py` |
| Dependencias | Ninguna |
| Criterios de aceptación | Con un trabajo terminado y sin exportar, cerrar, abrir otro video y procesar de nuevo piden confirmación. Tras exportar el texto, no preguntan. |
| Pruebas funcionales | Las tres salidas, con y sin edición, con exportación completa, parcial y solo PNG. |
| Pruebas de regresión | Cierre durante un proceso y durante una exportación. |
| Privacidad | El mensaje no muestra texto de la grabación. |
| Seguridad | Sin cambios. |
| Riesgos | Preguntar de más; se evita con un único criterio. |
| Reversión | Revertir el commit. |

<a id="tc-002"></a>

## TC-002 · Exportar videos largos sin agotar la memoria

| Campo | Detalle |
|---|---|
| Objetivo | Exportar cuatro horas a PDF en un equipo de 8 GB. |
| Problema | El PDF usa unos 7 MB por captura y puede cerrar la aplicación. |
| Alcance | Entregar las imágenes a ReportLab como archivos JPEG diferidos, dentro de la carpeta privada del trabajo y borrados al terminar. Contar solo JPEG propios. |
| Fuera de alcance | Cambiar el diseño del PDF o su resolución. |
| Archivos posibles | `infrastructure/exporters/pdf.py` |
| Dependencias | Ninguna |
| Criterios de aceptación | 240 capturas de 1920×1080 con menos de 400 MB. 960 terminan. El PDF tiene el mismo texto, orden, tiempos y cantidad de imágenes. |
| Pruebas funcionales | Generar 240 capturas y medir el máximo de memoria en Windows y Linux. |
| Pruebas de regresión | Todas las pruebas de PDF; dos exportaciones iguales siguen siendo idénticas. |
| Privacidad | Los JPEG temporales se borran al terminar, fallar o cancelar. |
| Seguridad | Sin rutas externas: solo archivos creados por el exportador. |
| Riesgos | Dejar temporales tras un corte; los limpia la carpeta del trabajo. |
| Reversión | Revertir el commit. |

<a id="tc-003"></a>

## TC-003 · Un reintento aporta signos, nunca palabras

| Campo | Detalle |
|---|---|
| Objetivo | Garantizar que recuperar la puntuación no cambie lo dicho. |
| Problema | `is_better()` acepta otra negación, otro monto u otro texto. |
| Alcance | Reemplazar la elección entre versiones por una fusión: alinear, copiar signos y mayúsculas de las palabras iguales y conservar las originales donde difieren. Devolver las diferencias para TC-012. Simplificar `Voice.chunk`. |
| Fuera de alcance | Mostrar las diferencias. Decidir cuál versión es la correcta. |
| Archivos posibles | `domain/punctuation.py`, `infrastructure/transcription/worker.py` |
| Dependencias | Ninguna |
| Criterios de aceptación | Para cualquier par de textos, las palabras resultantes son las originales, en orden. La puntuación mejora en los casos ya cubiertos. Un texto ajeno no aporta nada. |
| Pruebas funcionales | Negaciones, montos, fechas, porcentajes, nombres y siglas en español, inglés y portugués; prueba con pares aleatorios. |
| Pruebas de regresión | 12 minutos simulados; tiempos de cada palabra sin cambios; `medir-voz` con error no mayor. |
| Privacidad | Las diferencias no se registran en el archivo de actividad. |
| Seguridad | Sin cambios. |
| Riesgos | Recuperar menos signos si las versiones difieren mucho: se mide antes de aceptar. |
| Reversión | Revertir; `is_better()` queda en el historial. |

<a id="tc-004"></a>

## TC-004 · Reconocer el fin real de una frase

| Campo | Detalle |
|---|---|
| Objetivo | Que «3.11», «1.200» y «main.py» no cuenten como fin de frase. |
| Problema | Un punto interno anula la vigilancia de la puntuación. |
| Alcance | Usar un solo criterio, `phrases.ends_sentence`, palabra por palabra. |
| Fuera de alcance | Nuevas abreviaturas. |
| Archivos posibles | `domain/punctuation.py`, `domain/phrases.py` |
| Dependencias | Junto con TC-003 |
| Criterios de aceptación | Un tramo de 150 s sin frases cerradas y con esos términos activa la vigilancia. |
| Pruebas funcionales | Versiones, montos, decimales, archivos, dominios y siglas. |
| Pruebas de regresión | Agrupación de frases sin cambios. |
| Privacidad | No aplica. |
| Seguridad | No aplica. |
| Riesgos | Más reintentos y más tiempo; medir con `medir-voz`. |
| Reversión | Revertir el commit. |

<a id="tc-005"></a>

## TC-005 · Decir la verdad sobre lo que sale del equipo

| Campo | Detalle |
|---|---|
| Objetivo | Reducir la exposición y que cada promesa sea cierta. |
| Problema | El portapapeles puede sincronizarse, el destino puede estar en la nube y el texto para una IA no dice qué es. |
| Alcance | (1) Excluir la copia del historial y de la nube. (2) Avisar en **Destino** si la carpeta está dentro de OneDrive, sin impedirlo. (3) Encabezado breve en el texto para una IA. (4) Corregir README, guía e inventario, y agregar «Límites conocidos». |
| Fuera de alcance | Anonimizar, limpiar el portapapeles o detectar otros servicios de nube. |
| Archivos posibles | `components/copy_for_ai.py`, `application/exports/ai_text.py`, `views/configure_page.py`, `README.md`, `docs/` |
| Dependencias | TC-003, para el texto de la guía |
| Criterios de aceptación | Con el historial activo, lo copiado no aparece en Win+V. El aviso sale solo si corresponde. Ningún documento afirma más de lo comprobado. |
| Pruebas funcionales | Los tres formatos en el portapapeles; carpeta dentro y fuera de OneDrive. |
| Pruebas de regresión | Pegar en editores y navegadores sigue funcionando. |
| Privacidad | Es el objetivo del ticket. |
| Seguridad | El encabezado indica que el contenido son datos, no instrucciones. |
| Riesgos | Un gestor de portapapeles de terceros puede ignorar la marca: se documenta. |
| Reversión | Revertir el commit. |

<a id="tc-006"></a>

## TC-006 · Cerrar los huecos del proceso

| Campo | Detalle |
|---|---|
| Objetivo | Que nada entre a `main` sin pruebas y que las vulnerabilidades se conozcan a tiempo. |
| Problema | La regla no exige la CI, la auditoría corre solo al subir cambios y no hay canal de reporte. |
| Alcance | Exigir las cuatro ejecuciones. Auditoría semanal programada. Excepciones con fecha de vencimiento. Pillow 13.1.0 cuando se publique. `SECURITY.md`. |
| Fuera de alcance | SBOM y FFmpeg fijado: van con la distribución. |
| Archivos posibles | `.github/`, `tools/audit.py`, `uv.lock`, `SECURITY.md` |
| Dependencias | CI en verde; publicación de Pillow 13.1.0 |
| Criterios de aceptación | Un pull request con una prueba fallida no se puede unir. Una excepción vencida hace fallar la auditoría. |
| Pruebas funcionales | Pull request de prueba con una falla; excepción con fecha pasada. |
| Pruebas de regresión | PDF e imágenes con la nueva versión de Pillow. |
| Privacidad | No aplica. |
| Seguridad | Permisos mínimos en los flujos. |
| Riesgos | Bloquear una corrección urgente si GitHub falla: el propietario puede desactivar la regla. |
| Reversión | Desactivar el requisito; volver a la versión anterior en `uv.lock`. |

<a id="tc-008"></a>

## TC-008 · Resistir y poder diagnosticar una falla no prevista

| Campo | Detalle |
|---|---|
| Objetivo | Conservar lo logrado y saber qué falló. |
| Problema | Una excepción ajena elimina el trabajo y no deja rastro. |
| Alcance | Tratar como incidente la falla no prevista de una tarea y seguir con la otra. Registrar tipo de excepción, módulo y línea. Agregar `sys.excepthook`. |
| Fuera de alcance | Enviar informes. Guardar mensajes de error. |
| Archivos posibles | `application/synchronization/process_video.py`, `viewmodels/background.py`, `infrastructure/logging/events.py`, `bootstrap/main.py` |
| Dependencias | Ninguna |
| Criterios de aceptación | Si fallan las capturas, la transcripción se ejecuta y lo obtenido se conserva. El registro identifica el lugar de la falla. |
| Pruebas funcionales | Excepción en cada tarea y en la interfaz. |
| Pruebas de regresión | Cancelación e incidentes conocidos. |
| Privacidad | El registro nunca incluye el mensaje, que puede traer rutas o texto. |
| Seguridad | El registro sigue siendo de campos cerrados. |
| Riesgos | Ocultar un defecto: por eso se registra siempre. |
| Reversión | Revertir el commit. |

<a id="tc-010"></a>

## TC-010 · Guardar el trabajo mientras ocurre

| Campo | Detalle |
|---|---|
| Objetivo | Que un corte no cueste más que unos minutos. |
| Problema | El texto y las correcciones viven solo en memoria. |
| Alcance | Convertir la carpeta del trabajo en un proyecto con `proyecto.json` versionado. Guardar palabras a medida que llegan, capturas al extraerlas y correcciones al hacerlas. Escritura atómica, con la copia anterior como respaldo. |
| Fuera de alcance | Pantalla de proyectos, sincronización y SQLite. |
| Archivos posibles | `domain/`, `application/ports/workspace.py`, `infrastructure/filesystem/` |
| Dependencias | TC-001 |
| Criterios de aceptación | Tras matar el proceso en cualquier etapa se recupera todo lo confirmado, salvo los últimos segundos. Un archivo dañado usa el respaldo. |
| Pruebas funcionales | Matar el proceso en cada etapa; disco lleno; archivo truncado; versión futura. |
| Pruebas de regresión | Tiempo total de proceso no sube más de 3 %. |
| Privacidad | El contenido queda en la carpeta del usuario, igual que hoy durante el trabajo, pero por más tiempo: por eso TC-011 es parte de la misma entrega. |
| Seguridad | Validar todo lo leído como dato sin confianza; rutas internas fijas. |
| Riesgos | Formato difícil de cambiar: se versiona desde el primer día. |
| Reversión | La versión anterior ignora los proyectos; no los borra. |

<a id="tc-011"></a>

## TC-011 · Recuperar, retomar y eliminar proyectos

| Campo | Detalle |
|---|---|
| Objetivo | Dar control sobre lo que se guarda. |
| Problema | Al reabrir, los restos se eliminan sin preguntar. |
| Alcance | Al abrir, ofrecer **Continuar** o **Eliminar**. Lista simple de proyectos con tamaño y fecha. Retención: eliminar al exportar, tras 7 días (por defecto) o nunca. Avisar si el video cambió o no está. |
| Fuera de alcance | Etiquetas, búsqueda global y carpetas. |
| Archivos posibles | `presentation/`, `application/`, `bootstrap/main.py` |
| Dependencias | TC-010, en la misma entrega |
| Criterios de aceptación | La persona recupera texto, correcciones, capturas y selección. Eliminar borra todo el contenido del proyecto. Sin el video se puede revisar y exportar, pero no reproducir. |
| Pruebas funcionales | Continuar, eliminar, vencer, video movido y video modificado. |
| Pruebas de regresión | Limpieza de carpetas ajenas y enlaces. |
| Privacidad | La pantalla explica qué se guarda, dónde y hasta cuándo. |
| Seguridad | El borrado no sigue enlaces. |
| Riesgos | Acumular disco: se muestra el tamaño y se aplica la retención. |
| Reversión | Desactivar la recuperación y volver a limpiar al abrir. |

<a id="tc-012"></a>

## TC-012 · Mostrar lo dudoso en vez de ocultarlo

| Campo | Detalle |
|---|---|
| Objetivo | Dirigir la revisión humana a donde hace falta. |
| Problema | Se descarta habla sin aviso y las diferencias entre versiones se pierden. |
| Alcance | Marcar en Revisar los tramos con baja confianza del motor, con diferencias entre versiones o descartados por repetición. Botón «Siguiente dudoso». Solo silencio y ecos del ejemplo se siguen eliminando. |
| Fuera de alcance | Corregir automáticamente. |
| Archivos posibles | `domain/{segments,hallucination}.py`, `worker.py`, `components/transcript.py` |
| Dependencias | TC-003 y TC-010 |
| Criterios de aceptación | «No, no, no… eso no» aparece, marcado. En la medición, los tramos marcados concentran más errores que el resto. |
| Pruebas funcionales | Repetición real, bucle del motor, silencio y música. |
| Pruebas de regresión | Silencio y música siguen sin inventar texto. |
| Privacidad | Sin cambios. |
| Seguridad | Sin cambios. |
| Riesgos | Marcar demasiado y que se ignore: el umbral se fija con TC-014. |
| Reversión | Ocultar las marcas; los datos quedan. |

<a id="tc-013"></a>

## TC-013 · Documentos que digan qué son

| Campo | Detalle |
|---|---|
| Objetivo | Evitar que una transcripción automática pase por acta. |
| Problema | Los documentos no indican su origen ni si se revisaron. |
| Alcance | Leyenda desactivable con la cantidad de frases corregidas. Permitir excluir frases, como ya se hace con las capturas. |
| Fuera de alcance | Firmas, certificación o anonimización. |
| Archivos posibles | `domain/segments.py`, `application/exports/document.py`, exportadores, `views/` |
| Dependencias | Ninguna |
| Criterios de aceptación | PDF, Markdown y TXT llevan la leyenda. Una frase excluida no aparece en ningún formato, incluido el texto para una IA. |
| Pruebas funcionales | Leyenda activada y desactivada; frase excluida en todos los formatos y dentro del ZIP. |
| Pruebas de regresión | SRT sigue siendo válido. |
| Privacidad | Permite quitar lo que no se debe compartir. |
| Seguridad | Sin cambios. |
| Riesgos | Confundir excluir con borrar: el texto se conserva en Revisar. |
| Reversión | Revertir el commit. |

<a id="tc-014"></a>

## TC-014 · Medir la voz con personas reales

| Campo | Detalle |
|---|---|
| Objetivo | Decidir con evidencia. |
| Problema | Solo hay voz sintética y una comparación de 3 minutos. |
| Alcance | Corpus consentido, fuera del repositorio. Agregar a `medir-voz` CER, cifras, negaciones, nombres, omisiones y repeticiones. Medir las palabras propias con y sin lista técnica. |
| Fuera de alcance | Entrenar o ajustar modelos. |
| Archivos posibles | `tools/measure_voice.py` |
| Dependencias | Voluntarios |
| Criterios de aceptación | Informe con cada métrica, sin texto ni nombres de los participantes. |
| Pruebas funcionales | Métricas con textos de resultado conocido. |
| Pruebas de regresión | La medición sintética sigue funcionando. |
| Privacidad | Consentimiento escrito, uso declarado y borrado a pedido. |
| Seguridad | El corpus no entra al repositorio ni a la CI. |
| Riesgos | Muestra pequeña: se informa el tamaño y no se generaliza. |
| Reversión | No cambia el producto. |
