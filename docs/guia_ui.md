# VideoScriptio · Guía de interfaz de escritorio

Qué debe mostrar cada etapa y con qué medidas. Los valores de color de abajo son los del tema Claro; los demás temas están en `src/videoscriptio/presentation/themes/catalog.py`.

## Composición y comportamiento

| Etapa | Objetivo | Implementación esperada |
|---|---|---|
| 01 Importar | Elegir archivo sin configuración previa | Arrastre, selector, validación, mensaje de formato ilegible y acción para reemplazar. |
| 02 Configurar | Tomar decisiones antes del trabajo | Vista previa a la izquierda. A la derecha activar texto e imágenes por separado. Mostrar intervalo solo cuando corresponda. Añadir selector de destino, modelo local y estado de disponibilidad. Si el destino está dentro de OneDrive, avisar bajo la carpeta, sin impedirlo; el mismo aviso va en Exportar. |
| 03 Procesando | Comunicar avance sin bloquear | Es un estado de Configurar. Mantener nombre, etapa real y cancelación. Si no se conoce la duración, usar indicador indeterminado. Al fallar, conservar lo útil y ofrecer reintento. |
| 04 Revisión | Comparar lo que se dijo con lo que se vio | Reproductor y texto en proporción 56/44, galería inferior. Divisor ajustable. El panel de texto tiene desplazamiento independiente. Al ocultar un panel, aprovechar el espacio disponible. |
| 05 Exportar | Confirmar exactamente qué se guarda | Recuento de segmentos e imágenes incluidas, formatos compatibles, tiempos, ZIP y destino editable. Al terminar, ofrecer Abrir carpeta y Nuevo video. |

En producción impedir saltos a etapas sin datos. Volver a configuración conserva el trabajo hasta confirmar reprocesamiento. Antes de descartar correcciones avisar al usuario. Evitar que los avisos de larga duración desaparezcan antes de poder leerlos.

Al transcribir de nuevo, las correcciones cuya frase cambió se muestran al terminar en un cuadro que espera a que la persona lo cierre: cuántas son, cada una con su minuto y su texto, desplazamiento si son muchas, **Copiar** como acción principal y **Cerrar**. Debe caber en 911 × 512.

## Revisión sincronizada

- Pulsar el tiempo o una miniatura mueve el reproductor. El borde indica posición. La casilla controla inclusión en la salida sin mover el reproductor. No confundir ambos estados.
- Al reproducir, resaltar el segmento vigente y seguirlo. Suspender el seguimiento al editar o desplazarse manualmente. Permitir volver al instante actual. En una pausa no resaltar una frase incorrecta.
- Mostrar mm:ss y pasar a hh:mm:ss al superar una hora. La forma de onda debe corresponder al audio real. Si no está disponible, usar una barra de tiempo accesible. No deformar el video. Conservar relación de aspecto y usar bandas oscuras si hace falta.
- Espacio alterna reproducción. Flechas izquierda/derecha saltan cinco segundos. Ctrl+F busca. Ctrl+E abre exportación. Mientras se escribe, respetar atajos del editor. Los botones de icono requieren nombre accesible y descripción.
- La galería presenta seis columnas a 1440 px. Para videos largos usar un modelo de miniaturas con carga diferida, desplazamiento y tamaño acotado. Mantener contadores y selección. En pantallas estrechas apilar paneles y conservar los controles accesibles.

## Referencias visuales para Qt

| Elemento | Valor de referencia |
|---|---|
| Fondo y superficie | #F4F6F7 y #FFFFFF |
| Texto principal y secundario | #172B37 y #596B76 |
| Acción principal y selección | #1D4ED8 y #E6F0FF |
| Reproductor y progreso | #0F172A y #93C5FD |
| Bordes | #DBE2E5, 1 px |
| Tipografía | Segoe UI en Windows, alternativa del sistema. Monoespaciada para tiempos. |
| Tamaños lógicos | Título 26 px, sección 19 px, cuerpo 15 px, metadatos 13 px |
| Espaciado | Separación 20 px, paneles 20–24 px interiores, botones 40–44 px de alto, radios 9 y 16 px |

Usar layouts adaptables, QStackedWidget para las etapas, QSplitter y vistas de modelo para listas grandes. Evitar coordenadas absolutas. Diferenciar error, selección y foco mediante texto, forma e icono además del color. Verificar contraste, navegación por teclado y escalado de Windows.

## Identidad

Usar logo.svg sin redibujar. Mantener sus proporciones y dejar espacio para la sombra. Azul #1D4ED8 para acciones, amarillo #FDE047 para reproducción y azul oscuro #0F172A para el reproductor.
