# Clean Architecture modular · Decisión técnica

Un único producto instalable, organizado por casos de uso. El núcleo debe poder probarse sin abrir Qt, leer archivos reales, cargar un modelo ni arrancar FFmpeg. Los procesos auxiliares locales pertenecen al mismo producto.

## Dirección de las dependencias

Cada flecha indica que el origen puede importar el destino. La delegación en tiempo de ejecución pasa por puertos.

```mermaid
flowchart TD
    B["Bootstrap"] --> P["Presentación MVVM"]
    B --> I["Infraestructura"]
    B --> A["Aplicación y puertos"]
    P --> A
    I --> A
    A --> D["Dominio"]
```

| Ruta relativa a src/videoscriptio/ | Responsabilidad | Límite |
|---|---|---|
| domain/ | Entidades, objetos de valor, políticas y errores. Instante, intervalo, segmento, captura, asociación y selección. | Python puro. Sin UI, E/S, herramientas ni referencias a capas exteriores. |
| application/ | video/, transcription/, captures/, synchronization/, exports/, ports/ y dto/. Casos de uso y orquestación. | Solo dominio y biblioteca estándar. No importar motores ni ejecutar procesos. |
| infrastructure/ | media/, transcription/, image_processing/, exporters/, filesystem/, security/ y logging/. | Implementa puertos. Nada de ventanas o ViewModels. |
| presentation/ | views/, viewmodels/, components/, resources/ y themes/. | Usar casos de uso y DTO. Qt en vistas y enlace de señales. Sin motores, escrituras de archivos ni acceso al contenedor. |
| bootstrap/ | main.py, settings.py y composición de dependencias. | Único punto que conoce implementaciones concretas y las inyecta por constructor. Sin reglas de producto. |

Crear módulos conforme tengan uso. Mantener tests/unit, tests/integration, tests/architecture, tests/security y tests/e2e fuera del paquete. Usar pyproject.toml y dependencias bloqueadas. No añadir servidor, ORM, base de datos, bus distribuido ni contenedor externo por defecto.

## Contratos iniciales

Definir puertos pequeños con typing.Protocol y DTO tipados. Las firmas siguientes expresan responsabilidades. Ajustarlas al primer consumidor real, manteniendo independientes los contratos de bibliotecas concretas.

| Puerto | Resultado o responsabilidad | Adaptador previsto |
|---|---|---|
| MediaProbe | Analizar la fuente validada y devolver duración, pistas, orientación y referencia temporal | ffprobe |
| FrameReader | Extraer un cuadro y devolver su tiempo real, con tolerancia documentada | FFmpeg |
| Transcriber | Producir segmentos temporales de forma incremental | faster-whisper |
| CaptureStrategy | Proponer instantes por cadencia, cambio visual, híbrido o selección manual | Reglas puras de tiempo y adaptador OpenCV para imágenes |
| Workspace | Reservar, escribir y limpiar únicamente archivos propios | Directorio privado por trabajo |
| Exporter | Materializar una selección inmutable, devolver manifiesto y advertencias | PDF, Markdown, TXT, SRT, PNG, ZIP |
| ProgressSink y Cancellation | Emitir progreso por etapa y solicitar cancelación | Señales Qt y ejecutor local |

Las rutas privadas y los objetos de motor no deben aparecer en los documentos exportados. Los adaptadores traducen errores a categorías tratables por la aplicación. La vista decide cómo presentarlos en español.

## Flujo y patrones

1. El ViewModel solicita importar. El caso de uso valida opciones y pide al adaptador de almacenamiento validar el origen. El sondeo ocurre fuera del hilo de UI.
2. El usuario elige las tareas. El coordinador construye una secuencia con las etapas necesarias. Usa Strategy para la selección de capturas y Adapter para motores. Una fábrica simple de exportadores solo si elimina duplicaciones.
3. El dominio asocia por tiempo real. Los resultados llegan a la vista mediante eventos de progreso. Usar identificador de trabajo para ignorar eventos atrasados tras cambiar el video.
4. Al exportar, congelar una copia de selección y correcciones. Escribir en ubicación temporal y publicar solo archivos completos. Informar fallos parciales y permitir reintento.
5. Distinguir estados listo, procesando, cancelando, parcial, revisión, exportando, completado y error. Al cancelar, liberar recursos antes de anunciar finalización. Preservar resultados válidos hasta que el usuario los descarte.

## Prueba decisiva

Inyectar un lector simulado y ejecutar el caso de uso sin Qt. Repetir con un archivo sintético y el adaptador real. Ambos deben devolver la misma forma de resultado. Demostrar que una dependencia prohibida rompe la comprobación de arquitectura usando una copia temporal de prueba.
