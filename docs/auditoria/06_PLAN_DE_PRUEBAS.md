# 06 · Plan de pruebas

## Qué se ejecutó en esta revisión

| Tipo | Qué | Resultado |
|---|---|---|
| Automatizada, Linux, Python 3.13 | `tools/check.py` completo sobre el contenido de `6a274fa` | **762 pasan, 0 fallan, 14 se omiten**, 92 % de cobertura; estilo, tipos, arquitectura, bandit y `pip-audit` correctos |
| Automatizada, Windows | Ejecución 52191134361 sobre `1f99cf4`, leída de su registro | 760 pasan, 13 fallan, 3 se omiten |
| Automatizada, Windows | Ejecución posterior a la corrección | **No consultada**: GitHub no estuvo accesible desde este entorno |
| Integración, Linux | Ventana real: cerrar y abrir otro video sin exportar | Se pierde todo sin preguntar |
| Integración, Linux | Corte del proceso y reapertura | La limpieza borra los restos |
| Integración, Linux | PDF con 8, 60, 120, 240 y 960 capturas | Ver [02](02_HALLAZGOS_ADICIONALES.md) |
| Unitaria, Linux | `is_better`, fin de frase, descarte y detector de cambios | Ver [01](01_RESPUESTA_AUDITORIA.md) y [02](02_HALLAZGOS_ADICIONALES.md) |
| Manual | PDF dibujado y mirado, 3 páginas | Correcto |
| Estática | Resto del código y documentación | – |

**No se probó:** ejecutable, usuario estándar, equipo limpio, lector de pantalla, escalas reales de Windows, varios monitores, portapapeles real de Windows ni habla real nueva.

## Rendimiento

Un archivo de resultados por equipo, con procesador, hilos, memoria, versión y modelo. Tres corridas por caso; se informa la mediana.

| Caso | Duración | Material | Qué se mide |
|---|---|---|---|
| Corto | 15 min | Sintético | Tiempo por etapa, memoria máxima de cada proceso |
| Normal | 1 h | Sintético, 1080p | Lo anterior, disco temporal y exportación |
| Largo | 2 h y 4 h | Sintético, 1080p | Lo anterior y tiempo de cancelación |
| Ruido y silencio | 15 min | Sintético | Error por palabra, texto inventado |
| Pantalla fija y mucho movimiento | 15 min | Sintético | Cantidad de capturas |

Límites propuestos: memoria de la ventana bajo 500 MB al exportar, cancelación en menos de 5 s y ningún bloqueo de la interfaz mayor de 200 ms. La CI corre solo una prueba corta de memoria del PDF; el resto se ejecuta a pedido.

## Calidad de voz

**Corpus:** cinco grabaciones de 3 a 5 minutos con personas que den su consentimiento. Dos conversaciones técnicas, una reunión con voces superpuestas, una con mal audio y una lectura. Español de Chile en al menos cuatro. Se guarda fuera del repositorio y se borra si alguien lo pide.

| Métrica | Cómo se calcula |
|---|---|
| WER y CER | Distancia de edición sobre texto normalizado |
| Puntuación | Precisión y cobertura por signo, comparadas por posición |
| Cifras, negaciones, nombres y siglas | Porcentaje conservado de una lista marcada en la referencia |
| Omisiones, repeticiones e inventos | Palabras de más o de menos en la alineación |
| Tiempo | Desvío entre el inicio real y el informado |
| Frases | Coincidencia de los cortes con la referencia |

**Palabras propias:** la misma grabación técnica sin lista y con `Kubernetes, PostgreSQL, TypeScript, API Management, middleware, backend, frontend`. Si no mejora los términos o empeora el error general, se documenta y se deja de recomendar.

## Accesibilidad y tamaños

| Pantalla | Escalas con soporte | Prueba |
|---|---|---|
| 1366×768 | 100, 125 y 150 % | Automática por tamaño y manual en Windows |
| 1920×1080 | 100 a 200 % | Ídem |
| 2560×1440 | 100 a 200 % | Ídem |

Manual, una vez por versión: flujo completo solo con teclado; flujo completo con Narrador; mover la ventana entre dos monitores con escalas distintas; Alto contraste.

## Capturas

Las siete escenas sintéticas usadas aquí pasan a ser pruebas: cursor, una línea de código, una cifra, desplazamiento, cambio de lámina, aviso de 3 s y cambio de pestaña. Las que hoy no se detectan se documentan como límite conocido, sin esconderlas.

## Antes de publicar un ejecutable

Equipo limpio con Windows 10 y 11, usuario estándar, instalación, video real de una hora, exportación, actualización interrumpida, desinstalación y revisión de que no queden bibliotecas GPL.
