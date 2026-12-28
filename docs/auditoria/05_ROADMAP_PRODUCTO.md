# 05 · Hoja de ruta

Se conserva la dirección que propuso el auditor, con tres cambios: la pérdida de trabajo y la memoria del PDF se adelantan, la distribución se separa en su propia versión y varias funciones salen del plan.

| Versión | Meta | Contenido | Se da por lista cuando |
|---|---|---|---|
| **0.2.1** Estabilización | No perder trabajo ni cambiar lo dicho | TC-001 a TC-006 y TC-008 | CI obligatoria en verde, cuatro horas exportadas y ningún cierre sin preguntar |
| **0.3.0** Confiabilidad | Sobrevivir a un corte y saber qué revisar | TC-010 a TC-014, prueba con Narrador | Se mata el proceso y se recupera el trabajo; hay una medición con habla real |
| **0.4.0** Contexto y privacidad | Entregar material útil y cuidado a otra IA | `contexto.json`, ocultar zonas de una captura, sugerir RUT, correos y teléfonos, sensibilidad «Detalles» si se justifica | Dos asistentes responden bien usando solo la carpeta exportada |
| **0.5.0** Distribuible | Que otra persona lo instale sin ayuda | Paquete sin GPL, instalador, SBOM, avisos, FFmpeg fijado, equipo limpio | Un usuario no técnico instala, usa y desinstala |
| **1.0.0** Pública | Publicar con respaldo | Revisión jurídica, decisión sobre firma, usuarios externos, proceso de publicación | Los puntos anteriores tienen evidencia |

## Diferencias con la propuesta del auditor

| Propuesta | Decisión | Motivo |
|---|---|---|
| Problemas de adaptación visual en 0.2.1 | Se retira | No existían: era la CI sin tipografías |
| Persistencia en 0.3.0 | Se divide | Preguntar antes de borrar cuesta poco y evita la mayoría de las pérdidas |
| Identificar segmentos dudosos en 0.3.0 | Se mantiene | Además recupera habla que hoy se descarta |
| Anonimización en 0.4.0 | Se reduce a sugerir | Automática crearía una confianza injustificada |
| Optimización de rendimiento en 0.4.0 | La memoria pasa a 0.2.1 | Puede cerrar la aplicación |
| Perfiles de procesamiento en 0.5.0 | Se retira | Serían otros nombres para método e intervalo |
| Instalador y firma en 1.0.0 | El instalador pasa a 0.5.0 | Hace falta para las pruebas con usuarios |

## Lo que no se hará por ahora

- **Procesar por lotes:** con más de un minuto por minuto de audio, primero hay que poder retomar un trabajo.
- **GPU:** suma bibliotecas pesadas para algunos equipos. Se reconsidera con una medición que lo justifique.
- **OCR:** espera un caso de uso demostrado.
- **Identificar a quien habla:** útil en reuniones, pero agrega otro modelo y el riesgo de atribuir mal una frase. Se evalúa después de 0.4.0.
- **Conexión con proveedores de IA, nube, cuentas o telemetría.**
