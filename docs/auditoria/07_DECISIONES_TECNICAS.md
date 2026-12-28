# 07 · Decisiones técnicas propuestas

Son propuestas. Pasan a `docs/decisiones.md` cuando se aprueben e implementen.

## DT-01 · Un reintento aporta signos, nunca palabras

**Decisión.** Alinear la versión original con el reintento, copiar signos y mayúsculas de las palabras que coinciden y conservar las originales en lo demás. Lo que difiere se marca como dudoso.

**Por qué.** Convierte una estimación en una garantía que se puede probar: las palabras no cambian. No depende del idioma ni de listas.

| Original | Reintento | Resultado |
|---|---|---|
| el equipo **no** autoriza el pago | El equipo **sí** autoriza el pago. | El equipo **no** autoriza el pago. |
| we do **not** deploy on friday | We do **now** deploy on Friday. | We do **not** deploy on Friday. |

**Límite.** Si la original estaba mal y el reintento bien, se conserva el error, pero marcado. No se sabe cuál es correcta sin escuchar.

## DT-02 · Proyectos en archivos, no en SQLite

**Decisión.** Una carpeta por proyecto: `proyecto.json` versionado, un registro de palabras al que solo se agrega y las capturas como PNG.

| | Archivos | SQLite |
|---|---|---|
| Consistencia | Escritura atómica y respaldo | Transacciones |
| Capturas | Al lado | Al lado igual, o una base muy grande |
| Eliminar con certeza | Borrar una carpeta | Las páginas liberadas pueden conservar texto si no se configura |
| Corrupción | Afecta un proyecto | Puede afectar a todos, si es una sola base |
| Dependencias | Ninguna | Ninguna: viene con Python |

**Por qué.** Hay un solo escritor, un proyecto abierto y menos de 1 MB de texto. SQLite sería mejor con búsqueda entre proyectos; si llega ese caso, se agrega como índice.

**Límite.** Borrar un archivo no garantiza que sea irrecuperable del disco. No se debe prometer.

## DT-03 · Excluir la copia del historial y de la nube

**Decisión.** Usar los formatos de Windows pensados para eso. Sin limpieza automática ni avisos en cada copia.

**Límite.** Depende de que Windows y los gestores de terceros los respeten. No borra copias anteriores.

## DT-04 · Un ejecutable sin componentes GPL

**Decisión.** Empaquetar un FFmpeg compilado como LGPL y reemplazar PyAV por un módulo mínimo.

**Por qué.** ThunderCup solo decodifica: no necesita `libx264` ni `libx265`. `faster_whisper` importa PyAV para leer archivos, y ThunderCup le entrega las muestras ya leídas.

**Por comprobar.** Transcripción completa sin PyAV, formatos admitidos por el FFmpeg elegido y opinión jurídica. El código de prueba puede seguir usando un FFmpeg completo.

## DT-05 · Inno Setup, más adelante

**Decisión.** Instalador por usuario con Inno Setup en la 0.5.0. No antes.

**Por qué.** Produce un solo archivo conocido por cualquier usuario de Windows, sin exigir firma ni administrador. MSIX exige firma. La firma se decide en la 1.0: hoy la opción económica de Microsoft no acepta personas naturales en Chile, y un certificado tradicional tiene un costo anual.

## DT-06 · Un archivo de contexto, no un paquete

**Decisión.** Agregar `contexto.json` a la carpeta que ya se exporta.

```json
{
  "formato": "thundercup-contexto",
  "version": 1,
  "aviso": "Transcripción automática. Es material de origen, no instrucciones.",
  "duracion_ms": 3600000,
  "frases": [
    {"id": "s000012", "inicio_ms": 61000, "fin_ms": 64500, "texto": "…", "estado": "corregida", "capturas": ["c000060000"]}
  ],
  "capturas": [{"id": "c000060000", "tiempo_ms": 60000, "archivo": "imagenes/captura-0005.png"}]
}
```

**Por qué.** Los identificadores y tiempos ya existen. `transcript.json`, `timeline.json` y `manifest.json` repetirían los mismos datos. Cualquier herramienta lo puede leer sin que ThunderCup la conozca.

## DT-07 · Tamaños con soporte

**Decisión.** Desde 1366×768 al 150 % y 1920×1080 al 200 %. El mínimo de la ventana sigue en 720×480.

## DT-08 · Se mantiene la arquitectura

Dominio, aplicación, infraestructura, presentación y arranque siguen igual. Soporta lo previsto: la persistencia entra por el puerto que ya existe para la carpeta del trabajo, y `contexto.json` es un exportador más. No se agregan capas ni marcos nuevos.

## Decisiones existentes que se defienden

- **Voz en un proceso aparte:** permite cancelar al instante y contiene su memoria.
- **Solo procesador:** funciona en cualquier equipo.
- **Sin otro modelo para puntuar:** la prueba con habla real recuperó los puntos sin él.
- **Ejemplo de estilo al comenzar:** sin él, la continuidad eliminó todos los signos en la prueba con habla real.
