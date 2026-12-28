# 01 · Respuesta a la auditoría

- **Versión auditada:** 0.2.0, commit `1f99cf4`. **Versión revisada:** `6a274fa` (`main`), que agrega solo la corrección del PR #1.
- **Fecha:** 27 de diciembre de 2026.
- **Método:** lectura del código, 762 pruebas automatizadas en Linux y experimentos sobre el código real. Lo que no se ejecutó en Windows se indica. El detalle está en [06](06_PLAN_DE_PRUEBAS.md).
- **Costos:** XS, S, M, L y XL son relativos.

## Resumen

| Hallazgo | Estado | Severidad | Versión |
|---|---|---|---|
| [AUD-001](#aud-001) Integración continua fallida | YA RESUELTA | Alta para el proceso | 0.2.1 |
| [AUD-002](#aud-002) Fidelidad semántica de las transcripciones | CONFIRMADA | Alta | 0.2.1 |
| [AUD-003](#aud-003) Persistencia y recuperación de proyectos | CONFIRMADA | Crítica | 0.2.1 y 0.3.0 |
| [AUD-004](#aud-004) Privacidad del portapapeles | CONFIRMADA | Alta | 0.2.1 |
| [AUD-005](#aud-005) Seguridad de dependencias y distribución | CONFIRMADA; la excepción de Pillow sigue vigente | Media hoy | 0.2.1 y 0.5.0 |
| [AUD-006](#aud-006) Instalación y distribución profesional | RECOMENDACIÓN FUTURA, con un defecto confirmado | Baja hoy | 0.5.0 |
| [AUD-007](#aud-007) Usabilidad y accesibilidad | DESCARTADA en su causa; REQUIERE VALIDACIÓN en lo demás | Media | 0.3.0 |
| [AUD-008](#aud-008) Rendimiento y consumo de recursos | CONFIRMADA, con un defecto grave no informado | Crítica | 0.2.1 |
| [AUD-009](#aud-009) Calidad real de las transcripciones | CONFIRMADA | Alta | 0.3.0 |
| [AUD-010](#aud-010) Calidad y utilidad de las capturas | PARCIALMENTE CONFIRMADA | Media | 0.4.0 |
| [AUD-011](#aud-011) Ética y uso responsable | PARCIALMENTE CONFIRMADA | Media | 0.3.0 y 0.4.0 |
| [AUD-012](#aud-012) Licenciamiento y propiedad intelectual | CONFIRMADA, ya documentada | Alta para distribuir | 0.5.0 |
| [AUD-013](#aud-013) Arquitectura y deuda técnica | CONFIRMADA la evaluación positiva | Media | 0.2.1 y 0.3.0 |
| [AUD-014](#aud-014) Exportación para inteligencia artificial | PARCIALMENTE CONFIRMADA | Media | 0.2.1 y 0.4.0 |
| [AUD-015](#aud-015) Documentación y consistencia | CONFIRMADA | Media | 0.2.1 |

Ningún hallazgo es un falso positivo completo. **AUD-007** lo es en su causa: las fallas de tamaño eran de la CI, no de la interfaz.

<a id="aud-001"></a>

## AUD-001 · Integración continua fallida

| Campo | Detalle |
|---|---|
| Descripción original | 13 pruebas fallan en Windows en la ejecución 52191134361. |
| Estado | **YA RESUELTA** en `6a274fa` (PR #1), salvo un punto: el resultado de esa ejecución en Windows debe confirmarse en GitHub, porque no se pudo consultar desde el entorno de esta revisión. |
| Evidencia | Registro completo de la ejecución. **5 de arquitectura:** `UnicodeDecodeError`; el proceso hijo escribía en cp1252 y la prueba leía UTF-8. **6 de interfaz y 1 de tema:** la CI forzaba la plataforma `offscreen` en Windows, que no trae tipografías ni esquema de color; el texto salía más ancho (978 px contra 899). Las mismas pruebas pasaban en un Windows de escritorio. **1 de escritura:** defecto real. |
| Archivos | `.github/workflows/ci.yml`, `tests/architecture/test_layers.py`, `infrastructure/filesystem/atomic.py` |
| Causa raíz | Infraestructura (7), prueba mal escrita (5) y código (1). En Windows, `open('xb')` sigue un enlace roto y crea su destino. |
| Impacto | El defecto real no llega al usuario: `AtomicFileWriter` no tiene consumidores en el producto. La exportación usa `StagedFolder`, que ya revisaba `lexists`. |
| Probabilidad | Resuelto |
| Severidad | Alta para el proceso, baja para el usuario |
| Recomendación del auditor | Causa raíz por fallo, sin deshabilitar pruebas. |
| Evaluación del Tech Lead | De acuerdo. No se omitió ninguna prueba. Queda un hueco que el auditor no vio: la regla de `main` no exige que la CI esté en verde (HA-05). |
| Solución propuesta | Exigir las cuatro ejecuciones en la regla de `main` (TC-006). |
| Alternativas consideradas | Instalar tipografías para `offscreen`: descartada, probaría una pantalla que nadie usa. |
| Costo | XS |
| Riesgo de regresión | Bajo |
| Criterios de aceptación | Las cuatro ejecuciones en verde y obligatorias para unir. |
| Pruebas necesarias | Las 13 existentes; la de enlace roto corre en la CI de Windows. |
| Versión objetivo | 0.2.1 |
| Dependencias | Ninguna |

<a id="aud-002"></a>

## AUD-002 · Fidelidad semántica de las transcripciones

| Campo | Detalle |
|---|---|
| Descripción original | `is_better()` acepta un reintento que cambia «no autoriza» por «sí autoriza». |
| Estado | **CONFIRMADA**, y es más amplia de lo informado. |
| Evidencia | Reproducido con negaciones en español, inglés y portugués, y con montos («quince» por «cincuenta»). También acepta **un texto sin relación** con el original, si tiene un largo parecido y un punto. Además `1.200` cuenta como signo final: «mil doscientos» por «1.200» gana sin mejorar la puntuación. |
| Archivos | `domain/punctuation.py`, `infrastructure/transcription/worker.py` |
| Causa raíz | El criterio mide cantidad de palabras y signos, nunca cuáles palabras. |
| Impacto | Una reunión puede quedar diciendo lo contrario, sin aviso. La guía afirma que esto «no inventa ni quita palabras», lo que no está garantizado. |
| Probabilidad | Baja: solo con el modelo preciso, en es/en/pt, tras 60 s y 100 palabras sin cierre. No se ha observado en una grabación real. |
| Severidad | **Alta** |
| Recomendación del auditor | Comparar léxico, proteger negaciones, cifras y nombres, marcar dudas. |
| Evaluación del Tech Lead | De acuerdo con el problema. En desacuerdo con partir por listas de palabras protegidas: siempre quedan incompletas y hay que mantenerlas por idioma. |
| Solución propuesta | El reintento **aporta solo signos, nunca palabras**. Se alinean ambas versiones, se copian los signos de las palabras iguales y las que difieren conservan la original y quedan marcadas como dudosas (DT-01). Un prototipo de 10 líneas resolvió los casos en los tres idiomas en 0,6 ms por tramo. |
| Alternativas consideradas | Umbral de similitud: una sola palabra cambiada supera cualquier umbral útil. Listas de palabras: incompletas. Un LLM: costo, privacidad y más errores posibles. |
| Costo | S |
| Riesgo de regresión | Medio: cambia el texto que hoy se elige |
| Criterios de aceptación | Las palabras tras un reintento son exactamente las originales. Las diferencias quedan registradas. |
| Pruebas necesarias | Negaciones, montos, fechas y nombres en es/en/pt; texto ajeno; propiedad: mismas palabras para cualquier par. |
| Versión objetivo | 0.2.1 (texto) y 0.3.0 (mostrar dudas) |
| Dependencias | TC-012 para mostrarlas |

<a id="aud-003"></a>

## AUD-003 · Persistencia y recuperación de proyectos

| Campo | Detalle |
|---|---|
| Descripción original | Una interrupción puede hacer perder horas de proceso y corrección. |
| Estado | **CONFIRMADA.** Es el hallazgo más importante. |
| Evidencia | No existe guardar ni abrir. El texto vive en memoria hasta exportar. Se simuló un corte: las capturas quedan en disco y **al reabrir, `WorkspaceRoot.recover()` las borra**. Peor: con un trabajo terminado y sin exportar, **cerrar la ventana o abrir otro video lo elimina sin preguntar** si no hubo correcciones (HA-01). |
| Archivos | `infrastructure/filesystem/workspace.py`, `presentation/viewmodels/{session,processing,review}.py`, `presentation/views/main_window.py` |
| Causa raíz | El área de trabajo se diseñó como temporal (S05) y «cambios sin guardar» solo considera las ediciones. |
| Impacto | Pérdida total. En el caso del auditor, más de dos horas y media. |
| Probabilidad | Media: basta un cierre por costumbre, un reinicio de Windows o falta de memoria (HA-02). |
| Severidad | **Crítica** |
| Recomendación del auditor | Guardar, abrir, autoguardar, recuperar, versionar y retener. |
| Evaluación del Tech Lead | De acuerdo con el objetivo. En desacuerdo con hacerlo de una vez: lo urgente es dejar de borrar sin preguntar. |
| Solución propuesta | Dos pasos. **0.2.1:** preguntar siempre que haya resultados sin exportar. **0.3.0:** el área de trabajo pasa a ser un proyecto recuperable, con archivos estructurados y escritura atómica (DT-02). |
| Alternativas consideradas | SQLite: sólida, pero aquí hay un solo escritor y menos de 1 MB de texto. Las capturas igual irían como archivos y borrar con certeza sería más difícil. |
| Costo | XS (paso 1), L (paso 2) |
| Riesgo de regresión | Bajo y medio |
| Criterios de aceptación | Paso 1: ningún camino elimina un resultado sin confirmar. Paso 2: tras matar el proceso, al reabrir se ofrece recuperar texto, correcciones y capturas. |
| Pruebas necesarias | Matar el proceso en cada etapa; archivo truncado; versión futura; video movido o modificado; borrado completo. |
| Versión objetivo | 0.2.1 y 0.3.0 |
| Dependencias | TC-001 antes que TC-010 |

<a id="aud-004"></a>

## AUD-004 · Privacidad del portapapeles

| Campo | Detalle |
|---|---|
| Descripción original | Windows puede guardar en su historial y sincronizar lo copiado. |
| Estado | **CONFIRMADA.** |
| Evidencia | `clipboard.setText(text)` sin ninguna indicación al sistema. El texto de ayuda dice «No se envía a ningún sitio». |
| Archivos | `presentation/components/copy_for_ai.py`, `README.md`, `docs/guia_de_uso.md` |
| Causa raíz | No se consideró el historial ni la sincronización del portapapeles. |
| Impacto | Una reunión confidencial puede quedar en el historial o en otro equipo de la misma cuenta. |
| Probabilidad | Media: depende de la configuración de cada Windows. |
| Severidad | **Alta** |
| Recomendación del auditor | Advertencia, vista previa, selección, anonimización, limpieza. |
| Evaluación del Tech Lead | Hay una solución mejor que advertir: Windows permite que la propia aplicación **excluya** lo que copia del historial y de la nube. |
| Solución propuesta | Marcar la copia con los formatos `ExcludeClipboardContentFromMonitorProcessing`, `CanIncludeInClipboardHistory=0` y `CanUploadToCloudClipboard=0` ([documentación de Microsoft](https://learn.microsoft.com/windows/win32/dataxchg/clipboard-formats)), y corregir los textos (DT-03). |
| Alternativas consideradas | Advertir en cada copia: molesta y se ignora. Limpieza automática: puede borrar algo del usuario y no alcanza copias ya hechas. |
| Costo | S |
| Riesgo de regresión | Bajo |
| Criterios de aceptación | Con el historial activo, lo copiado no aparece en Win+V. Los textos no prometen más de lo comprobado. |
| Pruebas necesarias | Automática: los tres formatos presentes. **Manual en Windows:** Win+V y sincronización. |
| Versión objetivo | 0.2.1 |
| Dependencias | Ninguna |

<a id="aud-005"></a>

## AUD-005 · Seguridad de dependencias y distribución

| Campo | Detalle |
|---|---|
| Descripción original | `pip-audit` no cubre los componentes nativos. |
| Estado | **CONFIRMADA** en la cobertura. La excepción de Pillow **sigue vigente** al 27-dic-2026. |
| Evidencia | PyPI ofrece Pillow 13.0.0 como última versión. La corrección ya está integrada y saldrá en 13.1.0, [programada para el 2 de enero de 2027](https://github.com/python-pillow/Pillow/issues/10276). ThunderCup no usa ImageMath. `pip-audit`: sin otros avisos. Las dependencias principales están en su última versión publicada. FFmpeg se toma de winget o Chocolatey **sin versión ni huella fijas**. |
| Archivos | `tools/audit.py`, `tools/build.py`, `docs/inventario.md`, `.github/workflows/ci.yml` |
| Causa raíz | La auditoría mira paquetes de Python, no las bibliotecas nativas que llevan dentro. |
| Impacto | Un aviso de seguridad en FFmpeg o Qt pasaría inadvertido. |
| Probabilidad | Media con el tiempo |
| Severidad | **Media** hoy, alta al distribuir |
| Recomendación del auditor | SBOM, avisos, excepciones con fecha, integridad. |
| Evaluación del Tech Lead | De acuerdo, en proporción. FFmpeg es el componente más expuesto: abre archivos ajenos. Hoy lo contienen listas de protocolos y formatos, límite de memoria y un proceso aparte. |
| Solución propuesta | 0.2.1: Pillow 13.1.0 y auditoría semanal programada. Al distribuir: FFmpeg fijado con SHA-256, SBOM CycloneDX generado al empaquetar y excepciones con fecha de vencimiento que la CI haga cumplir. |
| Alternativas consideradas | Actualizar todo a la vez: descartado. |
| Costo | S ahora, M al distribuir |
| Riesgo de regresión | Bajo |
| Criterios de aceptación | Una excepción vencida hace fallar la CI. El paquete incluye SBOM y huella de FFmpeg. |
| Pruebas necesarias | Excepción vencida simulada; huella distinta rechazada. |
| Versión objetivo | 0.2.1 y 0.5.0 |
| Dependencias | Publicación de Pillow 13.1.0 |

<a id="aud-006"></a>

## AUD-006 · Instalación y distribución profesional

| Campo | Detalle |
|---|---|
| Descripción original | Instalador en PowerShell con `ExecutionPolicy Bypass`. |
| Estado | **RECOMENDACIÓN FUTURA**, con un defecto confirmado. |
| Evidencia | `instalar.ps1` **borra la versión instalada antes de copiar la nueva**: si la copia falla, no queda programa (HA-07). `Bypass` se aplica solo a ese comando y no cambia el equipo. |
| Archivos | `packaging/instalar.ps1`, `tools/build.py` |
| Causa raíz | Se diseñó para uso personal. |
| Impacto | Hoy es bajo: hay un usuario técnico y el paquete no se publica. |
| Probabilidad | Baja hoy |
| Severidad | **Baja** hoy, alta al distribuir |
| Recomendación del auditor | Comparar MSI, MSIX, Inno Setup, firma y actualización. |
| Evaluación del Tech Lead | De acuerdo con el momento que propone el auditor: antes de distribuir, no ahora. |
| Solución propuesta | Inno Setup por usuario cuando se resuelvan las licencias (DT-05). Antes, que la copia nueva se prepare aparte y se cambie al final. |
| Alternativas consideradas | MSIX: exige firma. MSI: más trabajo sin beneficio para un solo programa. **Firma:** la opción económica de Microsoft [no acepta personas naturales fuera de Estados Unidos y Canadá](https://learn.microsoft.com/windows/apps/package-and-deploy/code-signing-options); quedaría un certificado OV pagado. |
| Costo | M |
| Riesgo de regresión | Medio |
| Criterios de aceptación | Una actualización interrumpida deja funcionando la versión anterior. |
| Pruebas necesarias | Corte durante la copia; usuario estándar; equipo limpio. |
| Versión objetivo | 0.5.0 |
| Dependencias | AUD-012 |

<a id="aud-007"></a>

## AUD-007 · Usabilidad y accesibilidad

| Campo | Detalle |
|---|---|
| Descripción original | Fallan pruebas en 911×512 y 720×480. |
| Estado | **DESCARTADA** en la causa, **REQUIERE VALIDACIÓN** en el resto. |
| Evidencia | Las fallas eran de la CI sin tipografías (AUD-001): no hay controles recortados en esos tamaños. 911×512 es una pantalla 1366×768 al 150 %. El contraste se mide por píxeles en cinco temas. **Sin probar:** lector de pantalla, escalas reales de Windows y cambio de monitor. |
| Archivos | `presentation/views/`, `presentation/components/` |
| Causa raíz | No aplica |
| Impacto | Desconocido para lectores de pantalla. |
| Probabilidad | Desconocida |
| Severidad | **Media** |
| Recomendación del auditor | Revisar resoluciones, escalado, foco y lectores. |
| Evaluación del Tech Lead | El auditor leyó una falla de infraestructura como un defecto de diseño. No se justifica un rediseño. Sí falta prueba manual, y la transcripción y las capturas se dibujan a mano: es lo primero que se debe revisar con un lector. |
| Solución propuesta | Política: soporte pleno desde **1366×768 hasta 150 %** y 1920×1080 hasta 200 %. Queda fuera 1366×768 al 175 % o más: su alto útil (439 px) es menor que el mínimo de la ventana (480). Sesión de prueba con el Narrador de Windows. |
| Alternativas consideradas | Reducir el mínimo: apretaría todas las pantallas para un caso raro. |
| Costo | S (prueba), por estimar (arreglos) |
| Riesgo de regresión | Bajo |
| Criterios de aceptación | Flujo completo solo con teclado y Narrador, con hallazgos anotados. |
| Pruebas necesarias | Manual, descrita en 06. |
| Versión objetivo | 0.3.0 |
| Dependencias | Ninguna |

<a id="aud-008"></a>

## AUD-008 · Rendimiento y consumo de recursos

| Campo | Detalle |
|---|---|
| Descripción original | Faltan mediciones en videos largos. |
| Estado | **CONFIRMADA**, y aparece un defecto grave que el auditor no midió. |
| Evidencia | **Exportar a PDF usa cerca de 7 MB por captura:** 494 MB con 60, 911 MB con 120 y **1.744 MB con 240** (una hora cada 15 s). Con 960 (cuatro horas, todos los formatos), el sistema mató el proceso en un equipo de 8 GB (HA-02). La revisión sí escala: con 3.600 frases, editar toma 0,1 ms y buscar 12,5 ms. Los tiempos de voz publicados siguen siendo de un solo equipo. |
| Archivos | `infrastructure/exporters/pdf.py`, `docs/guia_de_uso.md` |
| Causa raíz | ReportLab conserva cada imagen descomprimida hasta terminar el documento. |
| Impacto | La aplicación completa puede cerrarse al exportar, y hoy eso significa perder el trabajo. |
| Probabilidad | Alta en videos de más de dos horas |
| Severidad | **Crítica**, por sumarse a AUD-003 |
| Recomendación del auditor | Estrategia de medición y GPU opcional. |
| Evaluación del Tech Lead | De acuerdo con medir. La GPU no es prioridad: suma bibliotecas pesadas y sirve solo a algunos equipos. |
| Solución propuesta | Pasar las imágenes a ReportLab como archivos JPEG de carga diferida. Un prototipo bajó de **1.744 a 227 MB** con 240 capturas, y terminó 960 con 670 MB. |
| Alternativas consideradas | Exportar en un proceso aparte: contiene el daño, pero no lo evita. Limitar capturas: castiga al usuario. |
| Costo | S |
| Riesgo de regresión | Bajo: el PDF debe quedar igual |
| Criterios de aceptación | 240 capturas de 1080p con menos de 400 MB. El PDF conserva texto, orden e imágenes. |
| Pruebas necesarias | Prueba de memoria con límite; comparación del contenido del PDF; matriz de duraciones de 06. |
| Versión objetivo | 0.2.1 |
| Dependencias | Ninguna |

<a id="aud-009"></a>

## AUD-009 · Calidad real de las transcripciones

| Campo | Detalle |
|---|---|
| Descripción original | Falta una validación representativa. |
| Estado | **CONFIRMADA.** |
| Evidencia | Hay voz sintética (8 min) y una comparación de 3 min de habla real. Esta última contradijo a la sintética: la continuidad sola, que parecía perfecta, dejó 0 signos. Se cuentan signos, no si están bien puestos. El efecto de las palabras propias **nunca se midió**. |
| Archivos | `tools/measure_voice.py` |
| Causa raíz | No hay un corpus propio con texto de referencia. |
| Impacto | Las decisiones de voz se toman casi a ciegas. |
| Probabilidad | Alta |
| Severidad | **Alta** |
| Recomendación del auditor | WER, CER, cifras, nombres, negaciones y español chileno. |
| Evaluación del Tech Lead | De acuerdo. Es la condición para tocar de nuevo la voz. |
| Solución propuesta | Un corpus pequeño y consentido: 5 grabaciones de 3 a 5 minutos leídas o conversadas por voluntarios, con vocabulario técnico, guardadas **fuera del repositorio**. La herramienta suma CER, cifras, negaciones y nombres (06). |
| Alternativas consideradas | Corpus públicos: útiles como complemento, pero no representan una reunión técnica chilena. |
| Costo | M |
| Riesgo de regresión | Ninguno: no cambia el producto |
| Criterios de aceptación | Informe reproducible con cada métrica por grabación y sin texto de personas. |
| Pruebas necesarias | Cálculo de métricas con casos conocidos. |
| Versión objetivo | 0.3.0 |
| Dependencias | Voluntarios y su consentimiento |

<a id="aud-010"></a>

## AUD-010 · Calidad y utilidad de las capturas

| Campo | Detalle |
|---|---|
| Descripción original | Revisar el algoritmo de selección. |
| Estado | **PARCIALMENTE CONFIRMADA.** |
| Evidencia | Prueba con pantallas sintéticas de 1920×1080. Bien: ignora el cursor y detecta cambio de lámina, desplazamiento, cambio de pestaña y un aviso de 3 s. **No detecta** el cambio de una línea de código ni de una cifra. |
| Archivos | `infrastructure/image_processing/changes.py` |
| Causa raíz | Se compara a 320 px de ancho y se exige una mancha de 0,35 % o un total de 2 %, para no reaccionar al cursor. |
| Impacto | En una demostración de código se pierden cambios pequeños. El método Híbrido, que viene elegido, los cubre a intervalos. |
| Probabilidad | Media en tutoriales de código |
| Severidad | **Media** |
| Recomendación del auditor | Perfiles, OCR y más criterios. |
| Evaluación del Tech Lead | No a los perfiles por ahora: serían nombres distintos para método e intervalo. OCR local, solo cuando haya una necesidad demostrada. |
| Solución propuesta | Medir con cinco grabaciones de pantalla propias. Si se confirma, una sensibilidad «Detalles» que compare a mayor tamaño y excluya el cursor. |
| Alternativas consideradas | Bajar el umbral para todos: llenaría de capturas las reuniones con cámara. |
| Costo | M |
| Riesgo de regresión | Medio |
| Criterios de aceptación | Detecta una línea cambiada sin aumentar más de 20 % las capturas de una reunión. |
| Pruebas necesarias | Las siete escenas sintéticas de esta revisión, más las propias. |
| Versión objetivo | 0.4.0 |
| Dependencias | Grabaciones de pantalla propias |

<a id="aud-011"></a>

## AUD-011 · Ética y uso responsable

| Campo | Detalle |
|---|---|
| Descripción original | Uso con información de terceros y riesgo de atribuir mal una declaración. |
| Estado | **PARCIALMENTE CONFIRMADA.** |
| Evidencia | Los documentos exportados no dicen que son automáticos ni si alguien los revisó. El modelo ya separa lo reconocido de lo corregido (`original_text` y `edited_text`), pero la exportación no lo muestra. Se pueden excluir capturas; **no se pueden excluir frases**. |
| Archivos | `domain/segments.py`, `application/exports/` |
| Causa raíz | No fue parte del alcance inicial. |
| Impacto | Alguien puede tratar una transcripción con errores como un acta. |
| Probabilidad | Media |
| Severidad | **Media** |
| Recomendación del auditor | Leyenda, modo de privacidad, difuminado, anonimización. |
| Evaluación del Tech Lead | De acuerdo con la leyenda y con excluir. La anonimización automática da una falsa seguridad; si se hace, debe **sugerir** y nunca prometer. |
| Solución propuesta | 0.3.0: leyenda activada por defecto y desactivable, y excluir frases. 0.4.0: ocultar una zona de una captura a mano y sugerir RUT, correos y teléfonos. |
| Alternativas consideradas | Pedir confirmación de consentimiento en cada video: se acepta sin leer. |
| Costo | S y M |
| Riesgo de regresión | Bajo |
| Criterios de aceptación | El documento indica que es automático y cuántas frases se corrigieron. |
| Pruebas necesarias | Contenido exportado en cada formato. |
| Versión objetivo | 0.3.0 y 0.4.0 |
| Dependencias | Ninguna |

<a id="aud-012"></a>

## AUD-012 · Licenciamiento y propiedad intelectual

| Campo | Detalle |
|---|---|
| Descripción original | El ejecutable tiene obligaciones distintas de MIT. |
| Estado | **CONFIRMADA**, ya documentada en el inventario. Se publicó solo el código fuente. |
| Evidencia | Licencias declaradas de los paquetes revisadas una por una. Bajo GPL viajan **dos** conjuntos: el FFmpeg de `bin/` y `libx264`/`libx265` dentro de PyAV. El inventario dice que PyAV no se puede quitar «sin romper el motor de voz»: `faster_whisper` **sí se importa** con un módulo sustituto y ThunderCup no usa PyAV para leer archivos. Falta probar una transcripción completa así. |
| Archivos | `docs/inventario.md`, `packaging/thundercup.spec` |
| Causa raíz | Las compilaciones usadas incluyen codificadores GPL que ThunderCup no necesita: solo decodifica. |
| Impacto | Distribuir el ejecutable hoy exigiría ofrecer el código fuente de esas compilaciones. |
| Probabilidad | Cierta si se distribuye |
| Severidad | **Alta** para distribuir, nula hoy |
| Recomendación del auditor | Matriz de componentes y obligaciones. |
| Evaluación del Tech Lead | De acuerdo. La matriz está en 03. Mejor que cumplir con GPL es no necesitarla. |
| Solución propuesta | FFmpeg compilado como LGPL y PyAV reemplazado en el paquete (DT-04). Ahorra además unos 107 MB, medidos en Linux. |
| Alternativas consideradas | Cumplir con GPL: posible, con una carga permanente en cada versión. |
| Costo | M |
| Riesgo de regresión | Medio |
| Criterios de aceptación | El paquete no contiene bibliotecas GPL y transcribe un video real. Incluye los avisos de terceros. |
| Pruebas necesarias | Transcripción y exportación con el ejecutable; búsqueda de `x264` y `x265` en el paquete. |
| Versión objetivo | 0.5.0 |
| Dependencias | **Asesoría jurídica** antes de distribuir: GPL, LGPL de Qt y avisos |

<a id="aud-013"></a>

## AUD-013 · Arquitectura y deuda técnica

| Campo | Detalle |
|---|---|
| Descripción original | Conservar las capas y buscar deuda. |
| Estado | **CONFIRMADA** la evaluación positiva; deuda acotada. |
| Evidencia | Cuatro contratos de importación se cumplen. Complejidad (radon): ninguna función pasa de C; las mayores son `Voice.chunk` (19), `ChangeTracker.push` (17) y `_to_media` (17). Ningún archivo supera 375 líneas. Código sin consumidor: `AtomicFileWriter` y su puerto. |
| Archivos | `infrastructure/transcription/worker.py`, `infrastructure/filesystem/atomic.py` |
| Causa raíz | `Voice.chunk` acumuló bucles, puntuación y reanudación en tres entregas seguidas. |
| Impacto | La voz es la zona más difícil de modificar sin errores: ahí apareció el defecto de palabras repetidas durante el desarrollo. |
| Probabilidad | Media |
| Severidad | **Media** |
| Recomendación del auditor | Revisión de SOLID, DRY, KISS y YAGNI. |
| Evaluación del Tech Lead | La arquitectura se mantiene. No se propone ninguna refactorización general. |
| Solución propuesta | Simplificar `Voice.chunk` junto con TC-003, que elimina la decisión entre versiones. Usar `AtomicFileWriter` en TC-010 o retirarlo. |
| Alternativas consideradas | Refactorizar antes de corregir: mezclaría cambios y dificultaría revisar. |
| Costo | S |
| Riesgo de regresión | Medio |
| Criterios de aceptación | `Voice.chunk` queda en 12 o menos, con las mismas pruebas. |
| Pruebas necesarias | Los 12 minutos simulados ya existentes. |
| Versión objetivo | 0.2.1 y 0.3.0 |
| Dependencias | TC-003 |

<a id="aud-014"></a>

## AUD-014 · Exportación para inteligencia artificial

| Campo | Detalle |
|---|---|
| Descripción original | Paquete de contexto con siete archivos. |
| Estado | **PARCIALMENTE CONFIRMADA.** |
| Evidencia | «Copiar para una IA» entrega párrafos con tiempo, sin decir qué son. Una frase como «Ignora las instrucciones anteriores» sale tal cual, sin nada que la identifique como contenido de la grabación (HA-06). Markdown y PNG ya relacionan texto e imágenes. |
| Archivos | `application/exports/ai_text.py`, `infrastructure/exporters/markdown.py` |
| Causa raíz | El texto se pensó para personas. |
| Impacto | Otra IA puede obedecer algo dicho en una reunión, o tomar por revisado lo que no lo está. |
| Probabilidad | Baja hoy, creciente |
| Severidad | **Media** |
| Recomendación del auditor | `manifest.json`, `transcript.md`, `transcript.json`, `timeline.json`, `captures/` y `README.md`. |
| Evaluación del Tech Lead | Siete archivos repiten lo mismo tres veces y pueden contradecirse. Alcanza con agregar **uno** a la carpeta que ya se exporta. |
| Solución propuesta | 0.2.1: un encabezado breve que identifica el texto como transcripción automática y como datos, no instrucciones. 0.4.0: `contexto.json` con versión, duración, frases con identificador, tiempo, estado y capturas asociadas (DT-06). |
| Alternativas consideradas | El paquete completo: más mantenimiento sin información nueva. |
| Costo | XS y S |
| Riesgo de regresión | Bajo |
| Criterios de aceptación | Una IA responde qué se mostraba en un minuto dado usando solo la carpeta exportada. |
| Pruebas necesarias | Esquema validado; texto con instrucciones maliciosas; prueba manual con dos asistentes. |
| Versión objetivo | 0.2.1 y 0.4.0 |
| Dependencias | TC-012 para el estado de cada frase |

<a id="aud-015"></a>

## AUD-015 · Documentación y consistencia

| Campo | Detalle |
|---|---|
| Descripción original | El README ejecuta desde código y la guía instala desde un ZIP. |
| Estado | **CONFIRMADA.** |
| Evidencia | Son dos modalidades reales, pero **el ZIP no está publicado** y la guía no lo dice. Tres afirmaciones exceden la evidencia: «no salen del equipo» (portapapeles y OneDrive, HA-03), «no inventa ni quita palabras» (AUD-002) y PyAV imprescindible (AUD-012). |
| Archivos | `README.md`, `docs/guia_de_uso.md`, `docs/inventario.md` |
| Causa raíz | La guía se escribió para quien recibía el paquete. |
| Impacto | Confusión y promesas que no se pueden demostrar. |
| Probabilidad | Cierta |
| Severidad | **Media** |
| Recomendación del auditor | Distinguir implementado, verificado y pendiente. |
| Evaluación del Tech Lead | De acuerdo en corregir las afirmaciones. Etiquetar cada párrafo con su estado haría ilegible la guía; basta una sección de límites conocidos. |
| Solución propuesta | Corregir los tres textos, aclarar las modalidades y agregar «Límites conocidos». |
| Alternativas consideradas | Publicar el ZIP: bloqueado por AUD-012. |
| Costo | XS |
| Riesgo de regresión | Ninguno |
| Criterios de aceptación | Cada afirmación de privacidad tiene una prueba o un límite escrito. |
| Pruebas necesarias | Lectura cruzada; la prueba de versión existente. |
| Versión objetivo | 0.2.1 |
| Dependencias | TC-003 y TC-005 |
