# Seguridad y privacidad por diseño

La aplicación procesa archivos potencialmente sensibles y decodifica formatos complejos. La separación de capas ayuda a revisar los controles. La protección efectiva depende de implementarlos y probarlos en cada punto de entrada.

| ID | Control obligatorio | Evidencia de aceptación |
|---|---|---|
| S01 | Validar origen local, archivo regular, permisos, tipo real y metadatos coherentes. Rechazar entradas remotas, dispositivos, rutas de red y listas externas no soportadas antes de previsualizar. | Video válido, archivo vacío, extensión engañosa y ruta remota rechazada sin consulta de red. |
| S02 | Usar ejecutables de confianza por ruta absoluta y argumentos separados sin shell. Opciones internas validadas. Restringir protocolos en ffprobe y FFmpeg al mínimo por operación. Aplicar política equivalente al reproductor y demás lectores. | Nombres con espacios, tildes y caracteres especiales funcionan. Verificar argumentos y ausencia de accesos remotos. |
| S03 | Acotar tiempo de sondeo y ejecución, memoria, concurrencia, tamaño de fotogramas, espacio temporal y cantidad de capturas. Calcular estimaciones antes de iniciar. Definir valores configurables tras medir y documentar los límites. | Probar límite, exceso, falta de espacio, cancelación y proceso que no responde. Sin bloqueo de UI ni procesos huérfanos. |
| S04 | Ejecutar sin elevación. Separar tareas pesadas en trabajadores cancelables. Limitar permisos y recursos con mecanismos disponibles en Windows. Documentar alcance y riesgo residual. | Prueba como usuario estándar. No describir un proceso hijo como sandbox sin demostrar restricciones reales. |
| S05 | Crear temporales privados por trabajo. Limpiar en éxito, error y cancelación una vez que los archivos ya no se necesiten. Recuperar restos propios tras caída sin seguir enlaces ni borrar contenido ajeno. | Dos trabajos aislados. Un archivo testigo externo permanece intacto tras cancelación y recuperación. |
| S06 | Resolver destinos, evitar escapes de carpeta y enlaces inesperados. Proteger el original y archivos existentes. Escribir con nombres seguros y publicación atómica donde corresponda. | Dos exportaciones homónimas sin pérdida. Origen idéntico antes y después. |
| S07 | Crear ZIP por lista explícita. Rutas internas relativas sin ascensos. Excluir fuente, imágenes descartadas, registros y datos temporales. Escapar texto externo en Markdown y PDF. | Inspeccionar manifiesto, extraer y abrir sin conexión. Probar texto con marcado y rutas sensibles ficticias. |
| S08 | Sin telemetría ni descarga silenciosa. Modelo local o instalación consentida desde origen aprobado, versión fijada e integridad contrastada con referencia confiable. No ejecutar código provisto por un modelo. | Descarga rechazada, interrumpida o inválida mantiene habilitadas capturas. Flujo completo sin red con modelo instalado. |
| S09 | Registrar identificadores opacos, etapas, tiempos y códigos de error. Omitir texto, rutas personales, fotogramas, audio y salida cruda de procesos. | Buscar marcadores sintéticos sensibles en logs, errores y archivos de diagnóstico. |
| S10 | Bloquear versiones y revisar procedencia, licencias y avisos de paquetes, binarios multimedia y motores nativos. Separar las auditorías de desarrollo del funcionamiento del producto. | Inventario de componentes por versión, informe de auditoría y tratamiento de hallazgos antes de distribuir. |

## Referencias técnicas

- [Python · ejecución de procesos](https://docs.python.org/3/library/subprocess.html#security-considerations)
- [FFmpeg · protocolos y restricciones por entrada](https://ffmpeg.org/ffmpeg-protocols.html)

Revisar también las rutas de carga indirectas de Qt, OpenCV y el transcriptor. Una opción aplicada a una invocación de FFmpeg no cubre por sí sola otras bibliotecas. Usar material de prueba sintético y recursos locales controlados.
