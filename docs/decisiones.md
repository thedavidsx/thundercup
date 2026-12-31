# Decisiones técnicas

Cada una dice qué se decidió, por qué y qué límite tiene. La más nueva va al final.

## D1 · Fotograma visible y tiempo real

Una captura en el instante *t* es el último cuadro cuya marca es ≤ *t*, que es lo que se ve al
pausar ahí. Las marcas se leen de los paquetes con ffprobe, sin decodificar, y se restan al inicio
del contenedor. No se supone una frecuencia constante. FFmpeg informa la marca del cuadro que
entregó y se guarda esa. Tolerancia: ninguna respecto del cuadro elegido; la marca se trunca al
milisegundo.

Límite: el índice cuesta una lectura completa del archivo la primera vez.

## D2 · Qué puede abrir FFmpeg

Tres barreras independientes: el validador rechaza direcciones, rutas de red, dispositivos y
firmas desconocidas; `-protocol_whitelist file` impide otros protocolos; `-format_whitelist
mov,matroska,webm` impide listas HLS, DASH o concat. Una prueba levanta un servidor local y
comprueba que no recibe pedidos.

Límite: FFmpeg sigue decodificando formatos complejos con los permisos del usuario. No es un
sandbox. Conviene mantenerlo actualizado.

## D3 · Un solo módulo lanza procesos

`infrastructure/media/process.py`, sin shell, con tiempo máximo, salida acotada y entorno mínimo.
`tests/architecture` falla si otro módulo importa `subprocess`.

## D4 · Límites iniciales

| Límite | Valor | Motivo |
|---|---|---|
| Tamaño de imagen | 8192 × 4320 | Cubre 8K; más grande arriesga la memoria |
| Duración | 12 h | Muy sobre el caso probado de más de una hora |
| Sondeo | 30 s | Lee solo cabeceras |
| Índice de marcas | 300 s | Recorre el archivo completo |
| Un fotograma | 60 s | Un salto lento en 4K sigue bajo ese tiempo |

Están en `infrastructure/media/limits.py`. Falta medirlos en un equipo Windows.

## D5 · Dependencias

`PySide6-Essentials` y `PySide6-Addons` en vez de `PySide6`, que agrega WebEngine y PDF sin uso.
Versiones fijas y huellas en `uv.lock`.

## D6 · Reproducción

Qt Multimedia recibe solo archivos ya validados y siempre como archivo local. Su salida de
diagnóstico se apaga porque escribe la ruta del video. Si el reproductor falla, la extracción
sigue disponible: usa FFmpeg y no depende de él.

Límite: el cuadro se dibuja en el hilo de la interfaz. Hay que medirlo con video 4K en Windows.
Las opciones de protocolo de D2 no alcanzan a la copia de FFmpeg que trae Qt; ahí protegen la
validación previa y que solo se aceptan contenedores MP4, MOV, MKV y WebM.

## D7 · Cancelación y procesos

Cada proceso tiene un vigilante que lo mata al vencer el plazo o al pedir cancelar, aunque nadie lea
su salida. «Cancelado» se anuncia recién cuando el proceso ya no existe. En Windows además entra en
un Job Object con tope de 4 GB: si ThunderCup cae, el sistema cierra lo que quede dentro, incluidos
los hijos de lanzadores como los de Chocolatey.

Límites: el Job Object se probó en Windows 11 en T06R (ver D13). No es un sandbox: el proceso
conserva los permisos de lectura del usuario. En Linux, que es solo de desarrollo, una caída del
programa puede dejar un FFmpeg terminando su tarea.

## D8 · Carpeta de trabajo

`%LOCALAPPDATA%\ThunderCup\trabajos\job-<id>`, con un candado que el sistema suelta si el
programa muere. Al arrancar se borran solo las carpetas con ese nombre, con su marca y sin candado
vivo. No se siguen enlaces. Se exige siempre un margen libre de 200 MB.

| Límite | Valor | Motivo |
|---|---|---|
| Capturas por trabajo | 2000 | Una cada 5 s en casi 3 h; más no se revisa a mano |
| Espacio estimado | 2 bytes por píxel y captura | Cota alta para PNG de cámara |

Un trabajo cancelado o fallido conserva lo que alcanzó a obtener. «Reintentar» repite solo la tarea
que no terminó.

## D9 · Modelo de voz

Se propone uno: `Systran/faster-whisper-small`, revisión `536b0662742c02347bc0e980a01041f333bce120`,
486 MB, licencia MIT. El código guarda el tamaño y la huella de cada archivo, tomados de la API de
Hugging Face el 26-dic-2026: SHA-256 para `model.bin` y huella de objeto de Git para los tres
pequeños, que es lo que publica el sitio. Si algo no calza se descarta todo.

La red se usa en un solo módulo (`infrastructure/transcription/download.py`), solo por HTTPS y solo
después de que la persona acepta viendo modelo, tamaño, origen y carpeta. También puede elegir un
modelo que ya tenga. Se le exige `tokenizer.json`, porque sin él el motor lo pediría por red.

Límite: la descarga real **no se probó**, porque el entorno de desarrollo no llega a Hugging Face.
Se probaron la verificación, la interrupción y la cancelación con un servidor simulado.

## D10 · Transcripción

faster-whisper en CPU int8, en un proceso aparte que se puede matar en cualquier momento, con tope
de 6 GB y la mitad de los núcleos. FFmpeg prepara un WAV mono de 16 kHz alineado al inicio de
reproducción, aunque el audio parta después que la imagen. El proceso de voz recibe muestras y no
abre archivos multimedia, así que no usa la copia de FFmpeg de PyAV (con PyAV 19, además,
faster-whisper 1.2.1 no puede leer archivos).

El audio se lee en tramos de hasta 20 minutos cortados en un silencio, para no cargar un video largo
en memoria. El idioma detectado en el primer tramo con voz se usa en el resto. No se arrastra el
texto anterior como contexto: baja un poco la coherencia y evita repeticiones inventadas.

Las pruebas usan el motor real con un modelo en miniatura que siempre dice la misma frase. Prueban
la integración, **no la calidad del reconocimiento**.

## D11 · Cambio visual

FFmpeg entrega 4 muestras por segundo en gris, con 320 px en el lado mayor. Se comparan contra la
última imagen tomada y se espera a que lo nuevo quede quieto dos muestras.

| Umbral | Valor | Para qué |
|---|---|---|
| Diferencia de gris | 20 de 255 | Ignorar ruido de compresión |
| Mancha continua | 0,35 % de la imagen | Un aviso de 300 × 70 en 720p pasa; un puntero no |
| Suma de cambios | 2 % | Texto que cambia en varios sitios |
| Zona casi siempre en movimiento | se ignora | Una cámara en la esquina no genera imágenes |
| Filmación (10 % o más en movimiento) | una toma cada 10 s como mucho | Acotar video de cámara |
| Volver a lo visto hace menos de 10 s | no cuenta | Al irse un aviso no se repite la pantalla |

Medido el 26-dic-2026 en Linux, 2 núcleos, con videos sintéticos (`tools/measure_captures.py`):

| Video | Esperadas | Encontradas | De más | Búsqueda | RAM |
|---|---|---|---|---|---|
| 9 láminas con cámara y puntero, 1080p, 180 s | 9 | 9 | 0 | 8,5 s | 115 MB |
| 3 escenas con marcador que avanza, 720p, 30 s | 3 | 3 | 0 | — | — |
| Puntero y aviso de 2 s, 720p, 24 s | 2 | 2 | 0 | — | — |
| Paisaje filmado con paneo y un corte, 60 s | 2 | 2 | 11 | 3,0 s | 110 MB |

Omisiones conocidas: cambios menores al 0,35 % (un número en una tabla), avisos de menos de medio
segundo y lo que cambia dentro de una zona que ya venía moviéndose. Para filmaciones conviene
Intervalo o Manual. En Híbrido se omite la cadencia que cae a 1,5 s o menos de un cambio. El filtro
de repetidas compara solo con la imagen anterior, para no botar algo que vuelve más tarde. Falta
calibrar con grabaciones reales.

## D12 · Revisión

Una captura se asocia al segmento que contiene su instante, con intervalos [inicio, fin). Si hay
solapamiento manda el que comenzó más tarde. En una pausa queda sin voz. El borde azul marca la
posición del video y la casilla marca inclusión: son estados separados.

Una captura manual del mismo fotograma recupera la existente en vez de repetirla. La lista sigue al
video hasta que la persona se desplaza, busca o corrige; «Volver al instante actual» lo retoma.

La onda es el nivel real del audio en 134 tramos. Sin audio queda una barra de tiempo. Las
miniaturas se cargan al dibujarse, con caché de 64 MB.

Diferencias con la referencia 04: el video conserva 16:9 dentro del panel, así que ocupa algo más de
alto que en el prototipo, que recortaba la imagen.

## D13 · Revisión en Windows (T06R)

**Job Object.** Probado en Windows 11: cancelar, vencer el plazo y cerrar la ventana no dejan
FFmpeg ni el proceso de voz; si el programa cae de golpe, el sistema cierra al auxiliar y a su hijo.
Se corrigió un fallo real: el vigilante mataba solo al proceso, no a su árbol. Un hijo que comparte
la tubería de salida la mantenía abierta y cancelar quedaba esperando hasta que él terminara (131 s
en la prueba). Ahora el vigilante suelta el Job, que mata todo el árbol, antes de matar al proceso.

Límite: el proceso entra al Job después de crearse. Un lanzador nativo que cree a su hijo antes de
eso lo deja fuera. `cmd /c ping` lo intenta en milisegundos y quedó contenido en 8 de 8 intentos,
pero no es una garantía. Cerrarla exige crear el proceso suspendido, y no se hizo.

**Registro (S09).** `ProcessVideo` registra `job_started`, `task_failed` y `job_ended` con el id
del trabajo, el código (`ok`, `cancelled` o el código del error) y los milisegundos. Va por el
puerto `JobJournal` y se escribe en `registro/thundercup.log` de la carpeta de datos: tres archivos
de 256 KB como máximo, solo lo que emite «thundercup». Si la carpeta no se puede escribir se sigue
sin registro. Si el trabajo falla con algo imprevisto queda `unexpected` y el error sigue su curso.

**Carpeta de destino.** Se recuerda en `preferencias.json` por el puerto `FolderMemory`. Se acepta
solo si es absoluta, local y existe; si no, se usa la de Documentos. El archivo es un dato sin
confianza.

**SaveFrame.** Sin consumidor desde T02: se retiró con su prueba, y sus casos de tiempo real, VFR
y rotación pasaron a `AddCapture`. `AtomicFileWriter` y el puerto `FileWriter` se mantienen: los
usará la exportación (S06, T07 y T08) y tienen sus propias pruebas.

**Otros.** `measure_captures.py` mide la memoria en Windows con `psapi`. `screenshots.py` tiene
`--demo`, que genera un video y un guion sintéticos y usa un destino neutro para no mostrar la
carpeta real de la persona.

## D14 · Exportación de documento (T07a)

**Qué se exporta.** `build_document` congela la selección: segmentos con su texto corregido (los
corregidos a vacío se omiten) y solo capturas incluidas. Cada captura va bajo el segmento que la
contiene (D12); las que caen en una pausa van solas, en orden cronológico. TXT, SRT y Markdown
salen del mismo documento; las imágenes se copian tal cual a `imagenes/NNN_mm-ss.png`.

**Publicación (S06).** Se escribe en `.thundercup-*` dentro del destino y se publica con un solo
`rename` de la carpeta. Si el nombre existe (carpeta, archivo o enlace) usa «nombre (2)»; nunca
pisa. El nombre sale de `safe_name`: conserva tildes y ñ, cambia `<>:"/\|?*` y controles, quita
puntos y espacios finales y marca los reservados de Windows (`CON`, `aux.final`, `COM1`…).

**Fallos parciales.** Cada formato tiene su punto de retorno: si falla, se deshace solo él y se
publican los demás; el resultado lista qué falló y con qué código. Si fallan todos, se descarta la
carpeta temporal y no queda nada. Las imágenes se escriben primero: si no se publican, o no se
pidió PNG, el Markdown no las enlaza (no deja enlaces rotos).

**Escapes.** Markdown antepone «\» a todo carácter con significado y rompe `://`, así que
`<script>`, `![x](y)` y `-->` salen como texto. El SRT no tiene escape: cambia `-->` por «→» y
`<`/`>` por «‹»/«›», y se lee de vuelta antes de publicarse; nunca sale vacío.

**Manifiesto.** Ruta relativa, tamaño y SHA-256 de cada archivo, calculados sobre lo ya escrito.
No se escribe un archivo de manifiesto en la carpeta.

Límites: el texto del SRT cambia visualmente en esos tres signos. Los nombres de imagen llevan el
tiempo aunque «Mostrar tiempos» esté apagado (es parte del nombre pedido; el texto del Markdown no).
Si el programa cae a mitad, puede quedar una `.thundercup-*` en el destino: no hay recuperación
todavía. La carpeta publicada conserva el permiso privado de `mkdtemp` en Linux. Sin pantalla
(T08) ni PDF y ZIP (T07b): el caso de uso está conectado en `bootstrap` pero sin consumidor.

## D15 · PDF y ZIP (T07b)

**PDF.** ReportLab 5.2.0 con Vera y Vera Bold incrustadas (subconjunto). Título, cada segmento
(con su tiempo si «Mostrar tiempos» está activo) y sus capturas debajo, en orden, y «Página N» al
pie. Las imágenes se reducen a 1280 px de ancho como máximo y se guardan como JPEG calidad 82; no
llevan pie de foto salvo el tiempo: con «Mostrar tiempos» activo, cada imagen lleva debajo su
tiempo `[mm:ss]` en tamaño chico, pegado a ella al cambiar de página (`KeepTogether`); apagado no
lleva nada. Una galería sin texto trae el título y, con tiempos, solo esos tiempos. El texto del video se
escapa antes de entrar a un párrafo (`<`, `>`, `&` salen como texto). Los caracteres sin glifo en
Vera (CJK, emojis, controles) se cambian por «?» y el resultado trae un `ExportWarning` con
ellos (hasta 20). El PDF lleva sus imágenes dentro: no depende de que se pidan los PNG. Se
genera con `invariant`: sin fecha ni identificador al azar.

**ZIP.** Se arma al final, con la lista explícita de lo que los otros formatos dejaron escrito en
la carpeta temporal (`StagedExport.written()`), en orden alfabético, rutas relativas validadas con
`is_safe_part`, fecha 1980-01-01, sistema de origen y permisos fijos y deflate nivel 6. Por
construcción no puede traer el video, imágenes descartadas ni registros: nunca pasan por esa
lista. Un formato que falló y se deshizo tampoco entra. El ZIP solo, sin otro formato, falla con
`EXPORT_EMPTY`. Dos ZIP de la misma selección son idénticos byte a byte (con el mismo zlib).

Límites: el contenido del ZIP y de cada imagen pasa por memoria (el puerto trabaja con `bytes`);
con 2000 capturas grandes puede ser mucho. Los avisos de glifos no tienen pantalla aún (T08).
La identidad byte a byte se probó en la misma máquina y versión de zlib. **No hay lector de PDF
en el entorno** (`PySide6.QtPdf` no viene): las pruebas leen el texto con un extractor mínimo en
`tests/support/pdf_text.py` que solo entiende lo que escribe ReportLab; no se pudo renderizar una
página como imagen (ver informe).

## D16 · Pantalla Exportar y flujo completo (T08)

**Qué se ofrece.** Los formatos salen de lo que hay hoy, ya congelado (`summarize`): TXT, SRT y
Markdown piden texto no vacío; PNG pide capturas incluidas; PDF siempre; el ZIP solo si hay otro
formato elegido. Lo que no sirve queda desmarcado y deshabilitado con su motivo, no se ofrece. Un
Markdown de pura galería quedaría con solo el título, así que también pide texto. Sin texto ni
capturas incluidas no se puede entrar a elegir: la pantalla lo explica.

**Antes de escribir.** La pantalla muestra la carpeta final, los archivos que quedarían y los avisos:
Markdown sin PNG (sale sin imágenes), nombre ya existente («nombre (2)») y destino que se creará. Los
nombres de archivo salen de `ExportDocument.file_name`, el mismo que usan los exportadores; una
prueba compara la vista previa con el manifiesto real. El nombre final se consulta fuera del hilo
gráfico (`OutputFolder.plan`). Puede cambiar entre la vista previa y la exportación si otro programa
crea una carpeta en ese lapso: manda el resultado, que dice el nombre real.

**Destino.** `DestinationFolder.stage` crea la carpeta elegida y las que le falten. Si la
exportación no publica nada, deshace solo lo que creó y solo si quedó vacío. Un archivo o una ruta
relativa en su lugar siguen siendo `DESTINATION_NOT_WRITABLE`. «Editable» es el botón *Cambiar
carpeta* con el selector del sistema; no se escribe la ruta a mano (menos superficie de validación).
Cambiarla sirve también para Configurar: es la misma carpeta recordada.

**Imágenes.** Si la primera imagen falla, ya no queda `imagenes/` vacía: `write` quita la carpeta que
alcanzó a crear.

**Segundo plano y cancelación.** `BackgroundTasks`. Se puede cancelar entre formatos y antes de leer
cada imagen (PNG y PDF las leen una a una); no dentro de un formato monolítico, como armar el PDF o
el ZIP. Cancelado, no se publica nada. Mientras corre solo se puede estar en Exportar y al cerrar
la ventana se pregunta: lo exportado es una copia congelada y nada cambia a mitad.

**Resultado.** Exportar bien marca los cambios como guardados; si salió solo una parte, no. El
reintento repite toda la selección en una carpeta nueva y la ya guardada no se toca: el ZIP de un
reintento parcial no podría empaquetar lo que otro intento publicó. Los avisos de caracteres sin
glifo del PDF se muestran tal cual (texto sin confianza, como texto plano).

**Registro (S09).** `export_started`, `export_format_failed` y `export_ended` con el id del trabajo,
el código (`ok`, `partial`, `cancelled` o el del error) y los milisegundos. Ni texto, ni título, ni
rutas: pasa por el mismo `JobJournal`.

Límites: no se midió en un equipo con OneDrive redirigiendo Documentos ni con un destino de red. Las
capturas de pantalla las genera `tools/screenshots.py` con un destino neutro que no se escribe; la
exportación real de esas capturas va a una carpeta temporal. «Abrir carpeta» usa `QDesktopServices`
y no se probó que Explorer se abra (la prueba comprueba la dirección que se le entrega).

## D17 · Tema claro fijo e icono (T08R)

**Tema.** La aplicación usa siempre su tema claro. `apply_light_theme` (en `themes/palette.py`) fija
el esquema de color de Qt en claro y una paleta construida con los tokens de `docs/guia_ui.md`, para que
lo que el stylesheet no pinta (diálogos, menús, menú contextual, desplegables) no tome los colores
del sistema. El stylesheet agrega reglas explícitas para `QMenu` y los diálogos. La paleta se aplica
en `configure_application`, antes del stylesheet.

**Prueba.** `tests/unit/test_theme.py` simula Windows en modo oscuro, configura la aplicación,
dibuja el diálogo, los menús y el desplegable, y mide el contraste real de los píxeles (mínimo 4,5:1;
3:1 para ítems deshabilitados, que la norma no exige). Otra prueba reproduce la falla original y
comprueba que la medición la detecta.

**Icono.** `ThunderCup.ico` vive en `presentation/resources` y se asigna a la aplicación. El
identificador de Windows es `ThunderCup.ThunderCup.1` y se define antes de crear la ventana.

Límites: la ayuda emergente real no se muestra en pruebas sin puntero; se mide su paleta. El icono
en la barra de tareas y el modo oscuro real de Windows no se vieron en el escritorio: se comprobó el
identificador por API y el modo oscuro simulado. Los diálogos que dibuja Windows (selector de
carpeta) siguen su propio tema.

## D18 · Paquete de Windows, inventario y guía (T09a)

**Receta.** PyInstaller 6.22.3 en modo carpeta (`packaging/thundercup.spec`), sin UPX: dos análisis y
un solo `COLLECT`, así que `ThunderCup.exe` (sin consola) y `thundercup-voz.exe` (con consola, porque
escribe sus líneas por la salida estándar) comparten `_internal/`. La interfaz y el proceso de voz
se excluyen mutuamente del análisis de cada uno; la carpeta final trae lo de ambos. FFmpeg y ffprobe
no están en la receta: `tools/build.py` los copia a `bin/` desde los que `locate_binaries` ya
encuentra (resuelve un lanzador de Chocolatey si hace falta) y no se versionan. La prueba de humo
descubrió dos archivos que PyInstaller no copiaba y que la receta ahora agrega: las fuentes Vera del
PDF y el modelo de detección de voz (Silero). Sin ellos fallaban la exportación a PDF y la
transcripción dentro del ejecutable.

**Instalación por usuario.** `instalar.ps1` copia a `%LOCALAPPDATA%\Programs\ThunderCup` y crea
`ThunderCup.lnk` en el escritorio y el menú Inicio del usuario; no escribe fuera de su perfil y
`ThunderCup.exe` declara `asInvoker`. `-Quitar` borra solo esa carpeta y los accesos; se niega a
borrar o a pisar una carpeta que no tenga `ThunderCup.exe`, `thundercup-voz.exe` y `_internal`.
No toca `%LOCALAPPDATA%\ThunderCup` (modelos) ni Documentos. Avisa si se ejecuta como administrador.

**Prueba de humo** (`tools/build.py --probar`). Entorno sin Python, uv ni FFmpeg en el `PATH` y
datos de usuario en una carpeta temporal: comprueba el contenido del paquete, que `bin/` corre,
que `thundercup-voz.exe` transcribe con el modelo sintético, que el instalador instala, que la
ventana de `ThunderCup.exe` instalado abre (título y tamaño de la principal, no un aviso), que
`-Quitar` deja intactos los modelos, y que el ZIP no está dañado.

**Auditoría.** `tools/audit.py` reemplaza el paso que tenía `check.py`; ambos lo comparten. Acepta
solo CVE-2026-137940 (pillow 13.0.0, sin corrección publicada al 27-dic-2026) con su motivo escrito
en el propio archivo y en `docs/inventario.md`; una prueba exige que toda excepción tenga motivo y
aparezca en el inventario.

**Inventario.** `docs/inventario.md`; una prueba lo compara con `uv.lock` (paquetes que cuelgan del
producto en Windows, con versión). Queda registrado que FFmpeg de `bin/` es GPL y que las
bibliotecas de PyAV traen `libx264` y `libx265` (GPL): el paquete es para uso propio.

Límites: **no se probó en un usuario estándar real ni en un equipo sin Python y sin las
herramientas de desarrollo**; la prueba se hizo en el equipo de desarrollo con un entorno limpio
de `PATH`. No se probó procesar ni exportar un video con el ejecutable (la prueba de humo no maneja
la interfaz); la exportación a PDF solo se comprobó indirectamente: viaja Vera, y la prueba de
exportación del código corre fuera del ejecutable. El ejecutable no está firmado: Windows
SmartScreen o un antivirus pueden advertir. La captura de la ventana usa `PrintWindow`: salen
márgenes sin dibujar a la derecha y abajo que no son de la aplicación. El ZIP pesa unos 279 MB;
la voz arrastra módulos que no usa (pytest, setuptools, rich) porque el análisis los encuentra:
no se excluyeron para no arriesgar la carga del motor. PyInstaller queda como `>=6.22.3`
(lo escribió `uv add`); la versión exacta y las huellas las fija `uv.lock`.

## D19 · Línea de tiempo en los documentos y ventana ajustada (T10)

**PDF.** Con «Mostrar tiempos» el tiempo es la viñeta del párrafo (azul de la acción, Vera de cifras
iguales) y la sangría de la columna del texto la fija el ancho de `00:00` o `00:00:00` más 10 pt.
ReportLab dibuja la viñeta en la primera línea y parte el párrafo entre páginas conservando la
sangría, así que un segmento largo no pierde su columna ni se repite el tiempo. Las imágenes van en
la columna del texto (tabla de una celda con relleno izquierdo) y su tiempo debajo, juntos entre
páginas. Apagado no hay columna: texto e imágenes usan todo el ancho. Se quitaron los corchetes.

**TXT** `tiempo␣␣texto`, con ajuste a 88 columnas y las líneas siguientes sangradas bajo el texto.
Apagado, el texto va sin ajuste. **Markdown**: el tiempo en su propio párrafo, `**00:01**`, y el
texto en el siguiente; un salto simple se junta en una línea en varios visores, por eso no se usa.

**Hora.** `build_document` recibe la duración del video (`duration_ms`) y usa hora si es de una hora
o más, igual que Revisar. Antes dependía de lo último exportado. El SRT no cambia.

**Ventana.** `place()` (en `presentation/views/window_placement.py`) abre en 1440 × 960; si no cabe en
el área útil de la pantalla (menos 48 px de marco) se ajusta, se centra y se maximiza. Tamaño,
posición y maximizado se guardan al cerrar en `preferencias.json` (clave `window`, puerto
`WindowMemory`) y se leen como dato sin confianza: lo mal formado o fuera de rango se descarta, y una
posición sin la barra de título a la vista (monitor que ya no está) vuelve al centro de la principal.
`MainWindow.show_placed()` lo aplica; `show()` y las capturas siguen en 1440 × 960 fijo.

Límites: el PDF no se vio dibujado (no hay lector); la columna se comprobó leyendo las posiciones del
PDF. 48 px de marco es una estimación para Windows 11; no se midió en un 1366 × 768 real ni con
varios monitores. El tiempo de TXT ajustado a 88 columnas no mide ancho de caracteres anchos (CJK).

## D20 · Modelo preciso, frases completas y palabras propias (T11)

**Modelos.** Dos, ambos MIT y con revisión fija: *Precisa* (recomendada), `faster-whisper-large-v3-turbo`
rev `0a363e91…`, 1,6 GB; y *Liviana*, `faster-whisper-small`, 486 MB. Cada archivo se verifica con su
huella (sha256 el grande; huella de objeto de Git los pequeños) y solo se publica si todo coincide; una
descarga alterada se descarta. Los modelos de 128 bandas (large-v3 en adelante) necesitan
`preprocessor_config.json`: sin él el motor supone 80 y transcribe mal sin avisar, así que
`is_model_folder` lo exige cuando `config.json` trae 100 idiomas o más. Elegir un modelo propio se hace
con su `model.bin` (el selector de carpetas no muestra archivos); se usa la carpeta que lo contiene y,
si no sirve, la fila dice qué le falta. La velocidad por minuto de audio solo se muestra si este equipo
la midió en una transcripción real (≥ 60 s), por modelo.

**Frases completas.** El motor entrega palabras con tiempos (`word_timestamps`) y `group_phrases`
(dominio, pura) las junta: corta en punto, pregunta o exclamación (no en «Sr.», «Dra.»…), en pausas de
1,2 s o más y, si no hay otra, en una coma o pausa menor antes de 220 caracteres o 18 s. Unidas con
`"".join` dan exactamente el texto del motor: no cambia, agrega ni quita palabras. Si las palabras de un
segmento no suman su texto, el segmento pasa entero.

**Palabras propias.** «Nombres y palabras del video» (opcional, vacío por defecto, 200 caracteres) viaja
a `hotwords`, que en faster-whisper 1.2.1 llega al prompt de **todas** las ventanas (`initial_prompt` solo a
la primera si no hay continuidad). No se registra y viaja en un archivo `voz.json` junto al audio, que se
borra al terminar, no por la línea de comandos. El presupuesto del motor (223 fichas) se respeta con
`fit_prompt`: se recortan los nombres, nunca un ejemplo de estilo.

**Idioma.** Si la persona lo eligió, se usa. En Automático se detecta con hasta 4 tramos de voz, no con
los primeros 30 s: una reunión puede empezar con silencio o música.

**Ejemplo de estilo y continuidad: qué se midió y qué se decidió.** `tools/measure_voice.py` (`medir-voz`)
lee con la voz de Windows un texto propio de ~8 min (1215 palabras, 107 comas, 73 puntos, 4 preguntas) y
compara modelos y ajustes: *actual* (sin nada), *estilo* (ejemplo bien puntuado en `hotwords`), *continuidad*
(`condition_on_previous_text` con guardia contra bucles y texto sobre silencio, que re-transcribe el tramo
sin contexto) y combinaciones.
Con la voz limpia todo puntúa casi perfecto (la prueba no distingue); con ruido blanco a 10 dB la precisa
*actual* pierde puntos (79 %) y la *continuidad* los recupera (100 % comas y puntos, error por palabra
2,3 % → 0,7 %, +24 % de tiempo). El *estilo* mejora la puntuación pero subió el error por palabra en las dos
corridas (+0,8 y +0,9 puntos) y, junto con la continuidad, dio un 5,3 % en la corrida limpia; con la
liviana empeoró. **Por eso: continuidad solo con la precisa; ejemplo de estilo apagado** (el código sigue
disponible: `WhisperTranscriber(style=True)`). El ejemplo nunca apareció en la salida, ni con silencio
ni con música (`example_echoes` y filtro de eco de 6 palabras seguidas).
Memoria medida (proceso completo): precisa ~1,9 GB, liviana ~0,9 GB, bajo el límite de 6 GB.
Tiempo en este equipo (4 hilos): precisa ~54 s y con continuidad ~68 s por minuto de audio; liviana
~22 s.

**Copiar para una IA.** `build_ai_text`: párrafos de frases completas, `[mm:ss]` al inicio de cada uno,
sin imágenes, con las correcciones de Revisar, solo al portapapeles.

**Segunda vuelta, tras la revisión.**
1. *Palabras al volver a transcribir un tramo.* `_redo` abre 0,5 s antes y cierra 0,5 s después del tramo
   dudoso, pero ese margen es solo contexto para el motor. Ahora entrega cada palabra una vez: se quedan las
   cuyo centro cae desde el inicio del tramo y las que empiezan antes de su fin; la que queda partida en
   el fin entra entera y se retoma donde ella termina. Antes salían `p9 p9` y `p16 p16`. Se prueba con un motor
   simulado que oye también las palabras cortadas en los bordes, con el bucle al inicio, al medio y al final,
   y con el fin del bucle en medio de una palabra (con el filtro antiguo esas pruebas fallan).
2. *Carpeta propia que es un modelo del catálogo.* `recognize()` compara tamaño y huella (SHA-1 de objeto
   de Git) de los archivos pequeños y el tamaño de `model.bin`; no lee 1,6 GB. Si coincide, la carpeta recibe
   el nombre, la clave (`precise`/`small`), la velocidad y los ajustes del modelo del catálogo. Límite: un
   `model.bin` distinto del mismo tamaño pasaría por bueno; la carpeta es de la persona, no una descarga. Las
   demás carpetas siguen igual.
3. *Arranque con puntuación.* La continuidad copia el estilo de lo anterior: si el primer tramo sale sin
   comas, podría arrastrarlo. Ajuste *continuidad+arranque*: el ejemplo va como `initial_prompt` solo en la
   primera ventana y cada vez que se retoma sin contexto, **nunca en `hotwords`** (las palabras propias siguen
   en `hotwords`, sin ejemplo). Medido solo con la precisa y el audio con ruido: error 0,6 % frente a 0,7 % de
   la continuidad sola (sube 0 puntos, límite 0,5), 100 % de comas y puntos en ambos, y el ejemplo no aparece
   en la salida ni en silencio ni en música. **Queda activo para la precisa.** Límite: este audio ya puntúa
   bien desde el principio, así que no muestra el beneficio; solo muestra que no estorba.
4. *Comparar con un video propio.* `medir-voz --comparar VIDEO_O_AUDIO --fragmento inicio:largo --salida
   CARPETA` (máximo 3 min): sin referencia, transcribe el tramo con la precisa en *actual*, *continuidad* y
   *continuidad+arranque* y deja `comparacion.txt`. Extrae el tramo a una carpeta temporal que borra; no imprime
   el texto; `--modelo CARPETA` acepta una carpeta propia solo si `recognize()` la reconoce como la precisa.
   Lo corre cada persona con su propio material; se probó con el audio de prueba del repositorio y el modelo en miniatura.
5. *Campo de nombres:* a todo el ancho, debajo de su etiqueta.

**Estado del criterio de puntuación:** cumple en audio sintético; la prueba con habla real está en D22.

**Límites.** (1) La voz es sintética y limpia: no hay habla humana real, y no se usó ningún video de
una persona. Las diferencias de ≤ 1 punto de error por palabra, con una sola corrida por celda y solo 4
preguntas, no son concluyentes. (2) La comparación con ruido no corrió con *estilo+continuidad* ni
con silencio y música (esos controles solo corrieron en la limpia, y dieron 0 palabras en todos los ajustes).
(3) El modelo sintético de las pruebas está en miniatura (solo inglés) y no valida tiempos ni calidad:
la parte por palabras se prueba con un motor simulado. (4) Solo se midió en un equipo (4 hilos); el
modelo preciso no se probó con menos RAM, y el audio medido dura 8 minutos, no horas.
(5) Si con habla real la puntuación sigue floja, el siguiente paso sería un restaurador de puntuación
local aparte: no se agregó ninguna dependencia ni se inventan comas con reglas.

## D21 · Temas y salida de audio (T12) — reemplaza el tema claro fijo de D17

**Un tema es un conjunto de valores.** `Theme` agrupa todos los colores y `themes/catalog.py` define
los cinco casos: Según el sistema (Claro u Oscuro según Windows), Claro, Oscuro, Azul noche y Alto
contraste. Es el único archivo de `presentation` con colores: `tests/architecture/test_theme_colors.py`
falla ante un `#hex`, `rgb()`, nombre de color, `QColor` con números o `Qt.GlobalColor` que no sea
`transparent`. `tokens.py` quedó con medidas y tipografías. Agregar un tema es agregar un `Theme`.

**Cómo lo toman las vistas.** Stylesheet y paleta salen del tema (`stylesheet(theme)`,
`build_palette(theme)`); lo dibujado a mano consulta `active.current()` al pintar y los iconos se rehacen
con `follow_theme`. Cambiar de tema reemplaza paleta y stylesheet y repinta: no crea ni destruye
ventanas, así que video, revisión y procesos siguen (hay pruebas con el video reproduciéndose, con un
proceso en curso y en Exportar). La flecha del desplegable ahora se dibuja en `ComboBox` (`arrow.svg` tenía
un color fijo y se quitó). `logo.svg` es la marca y conserva sus colores; se lee sobre los cuatro fondos.

**Elegir y recordar.** `ThemeViewModel` separa lo *elegido* de lo *que se ve*: `preview` muestra sin
guardar, `commit` deja y guarda, `cancel` vuelve. La lista de la cabecera (`ThemePicker`, un `QMenu`)
llama `preview` con cada ítem resaltado (teclado o puntero), `commit` con Entrar o clic y `cancel` al
cerrar sin elegir. `Ctrl+K` la abre. Se guarda como clave `theme` en `preferencias.json` (puerto
`ThemeMemory`), dato sin confianza: lo desconocido, dañado o de más de 32 caracteres cae a Claro. «Según el
sistema» suelta el esquema de color que la aplicación fija con los demás temas (para que diálogos y barra
de título de Qt coincidan) y escucha `colorSchemeChanged`; se suelta aunque los colores coincidan, porque
fijado Qt no avisaría cuando Windows cambie.

**Contraste.** Texto 4,5:1; 7:1 en Alto contraste; deshabilitado 3:1; foco, selección, borde de casilla y
onda 3:1. `test_themes.py` (unit) comprueba cada par de valores. `tests/e2e/test_themes.py` dibuja la
ventana real en los seis casos (Según el sistema con Windows oscuro y claro, más los cuatro temas) y mide
los píxeles de cada texto visible de las cuatro etapas, de la pantalla de procesamiento, de un catálogo de
estados que las etapas esconden (avisos, errores, deshabilitados), del diálogo, los menús y el
desplegable. Contraste de un texto: el color más frecuente de su rectángulo (fondo) contra el más lejano
a él. Encontró un fallo: el texto de ayuda de los campos salía a 4,38:1 en oscuro; se fijó
`placeholder-text-color`. Otra prueba exige que foco, etapa actual, casilla marcada, segmento activo,
captura actual y captura excluida cambien la **luminancia** (≥ 3:1 en al menos 15 píxeles), no solo el tono.

**Cambios en Claro** (necesarios para cumplir): foco `#F59E0B` (2,1:1 sobre blanco) → `#B45309`; texto
deshabilitado de botones `#8A979F` (2,8:1) → `#6B7C86`; botón principal deshabilitado ya no es blanco sobre
celeste (2:1); la hora sobre las capturas es opaca (antes 79 %), para no depender de la imagen. Fuera de
la medición: el borde punteado de la zona de arrastre (decorativo; se reconoce por su texto y su botón).

**Salida de audio.** *Causa:* `QAudioOutput(self)` toma la salida predeterminada al crearse y no la sigue;
`setDevice` con un dispositivo nulo la resuelve en ese instante. Se comprobó con las dos salidas reales
de este equipo, **no** cambiando la predeterminada de Windows con la aplicación abierta (no se automatiza).
*Corrección:* `AudioRoute` (`components/audio_route.py`) compara la salida con la predeterminada al abrir un
video, cuando `QMediaDevices.audioOutputsChanged` avisa y cada vez que se va a reproducir; si difieren,
`setDevice`. No toca volumen ni posición (probado con el reproductor real). Sin salidas no hace nada: el
video sigue sin sonido ni error. Pruebas con dispositivos simulados (conectar, quitar, cambiar sin aviso,
ninguno, volver).

**Límites.** La escucha real se prueba a mano; si Windows cambia la predeterminada sin que Qt avise, se
corrige recién al reproducir (no se pudo comprobar si la lista de salidas de Qt puede quedar
desactualizada). Los diálogos que dibuja Windows (selector de carpetas) siguen su tema; el cambio real de
Windows a oscuro se simuló, no se vio en el escritorio. Cambiar de tema tarda unos 260 ms con todas las
etapas cargadas (unos 4 ítems por segundo al recorrer la lista). Los documentos exportados no cambian.

## D22 · Puntuación sostenida e instalador 0.2.0 (T13)

**Qué pasaba.** Con habla real de 3 min y el modelo preciso, la *continuidad* sola dejó 0 comas y 0
puntos (la *actual*, 23 y 5): copia el estilo de lo anterior y, sin ejemplo, deja todo sin signos. Con
el ejemplo al arrancar y al retomar dio 20 comas y 44 puntos. Quedaban dos huecos: faster-whisper 1.2.1
descarta el contexto por dentro cuando una ventana sale con temperatura mayor que
`prompt_reset_on_temperature` (`prompt_reset_since = len(all_tokens)`), y desde ahí el texto puede seguir
sin signos hasta el próximo corte de 20 min; y un idioma sin ejemplo quedaba con la continuidad sola.

**Se eligió vigilar y reintentar, no repetir el ejemplo cada N minutos.** Dar el ejemplo cada pocos
minutos deja hasta N minutos secos y corta la continuidad aunque todo vaya bien; vigilar no cuesta nada
mientras el texto puntúa. `domain/punctuation.py` (puro) retiene lo dicho desde la última frase cerrada
(`.`, `?`, `!` o `…` en el texto de un segmento) y avisa cuando ya son ≥ 60 s de habla con ≥ 100
palabras sin un solo signo final. Con habla bien puntuada nunca retiene más de un segmento.

**El reintento** (`Voice._retry`) vuelve a transcribir ese tramo una sola vez, con contexto y con el
ejemplo como `initial_prompt` (igual que al arrancar), y conserva la versión con más signos finales
(luego, más comas y similares) siempre que tenga entre el 80 % y el 125 % de las palabras de la
original: una segunda versión que pierde o inventa palabras no gana por puntuar más. Después
la transcripción sigue desde el final del tramo con una llamada nueva, que también arranca con el
ejemplo. Un tramo se reintenta una vez; el reintento no se vigila a sí mismo.

**Sin palabras repetidas ni perdidas.** El reintento usa las mismas reglas que el reproceso de un bucle
(D20, segunda vuelta): `_listen` abre 0,5 s antes y cierra 0,5 s después solo como contexto, se quedan las
palabras cuyo centro cae desde el inicio del tramo y las que empiezan antes de su fin, la que queda
partida en el fin entra entera y se retoma donde ella termina (si gana la versión original, se
retoma en su último fin). Se probó con 12 min de habla simulada: salen exactamente las 1440 palabras.

**Un hablante sin pausas no provoca reintentos sin fin.** Si el reintento no mejora nada, el próximo
tramo que se mira exige el doble (60, 120, 240… s); una frase cerrada o un reintento que mejora
vuelven a 60 s. Con un motor que nunca puntúa, 12 min dan 7 llamadas (3 reintentos, de 72, 133 y 253 s) y
el motor lee 1,6 veces el audio. Peor caso del diseño: cada tramo de al menos 60 s se lee dos veces. Cancelar sigue siendo matar el proceso de voz (D7, D10): los reintentos viven dentro de
él, y una prueba con el proceso real y un motor lento lo cancela en menos de 5 s aunque esté
reintentando.

**Nunca continuidad sin ejemplo.** `Voice` solo usa continuidad si el idioma tiene ejemplo
(`example_for`: es, en, pt) y el ejemplo va en alguna parte (al arrancar o en las palabras propias).
Sin ejemplo se transcribe como *actual*: ventana a ventana, sin contexto, con las palabras propias en
`hotwords`. El idioma se decide en el proceso de voz, porque en Automático solo se conoce al detectarlo.
`medir-voz` ya no tiene el ajuste *continuidad* (sería otro nombre para *actual*).

**Instalador 0.2.0.** `pyproject.toml`, `uv.lock` y `thundercup.__version__` dicen 0.2.0 (una prueba
exige que coincidan con el inventario y la guía). `tools/build.py --probar` ahora también instala la
versión anterior que haya en `dist/` (o `--desde ZIP`), deja preferencias y un modelo de esa versión,
instala la nueva encima y exige que lo instalado sea idéntico, archivo por archivo, al paquete nuevo
y que preferencias y modelos queden idénticos. Además la prueba de humo del proceso de voz hablaba
el protocolo de antes de T11 (`"auto" "2"`, líneas `segment`) y ya no funcionaba: se corrigió y ahora
usa los ajustes del producto (continuidad y ejemplo de arranque). Una prueba lee lo que escribió la 0.1.0
(`output_dir`, `speech_model_folder`, la carpeta propia del modelo liviano) con el código nuevo.

**Medición** (`medir-voz`, precisa, voz de Windows con ruido a 10 dB, 8 min, mismo audio antes y
después): error por palabra 0,6 % en las dos; comas, puntos y preguntas iguales (100 %, 100 %, 75 %);
85,7 s por minuto de audio antes y 82,0 después. El vigilante no actúa con un audio que puntúa bien
(73 puntos en 8 min), así que el trabajo del motor es el mismo y la diferencia de tiempo es ruido (la
corrida «antes» coincidió con pruebas cortas).

**Límites.** (1) El motor que pierde el contexto es simulado: no se reprodujo la pérdida real de
faster-whisper ni hay habla humana; si el reintento mejora o no con habla real, solo
lo dirá una prueba con un video largo. El reintento usa el mismo ejemplo y contexto del arranque, y el motor real podría
volver a descartar el contexto en el mismo punto: entonces se conserva la versión original y se sigue
(lo cubre una prueba, con un motor que lo pierde siempre). (2) Los umbrales (60 s, 100 palabras, 80–125 %
de palabras, el doble tras un reintento inútil) salen de razonar sobre las cifras de la prueba con habla real (en *actual*
hubo 5 puntos en 3 min, uno cada 36 s de media), no de medirlos con habla real: un hablante que de
verdad habla más de un minuto sin cerrar una frase provocaría un reintento por nada. (3) Un reintento
cuesta, como máximo, volver a leer el tramo; con un motor que nunca puntúa, el audio se lee 1,6 veces.
(4) No se midió el costo en tiempo de un reintento con el motor real. (5) La actualización se probó
con el ZIP de la 0.1.0 construido en T09a, con datos de la persona sintéticos (modelo de 4 KB con el
nombre de carpeta real); no se bajó el modelo liviano de verdad, no se probó con el programa abierto
(Windows no deja reemplazar un `.exe` en uso: la guía pide cerrarlo) ni con un usuario estándar. (6)
El paquete sigue sin firmar y es solo para uso propio (D18).

## D23 · El producto pasa a llamarse VideoScriptio

**Qué cambia.** Producto, paquete, comando, ejecutables, variable de FFmpeg, identificador de Windows,
icono, receta y ZIP usan el nombre nuevo. El dibujo del logotipo y la versión no cambian. Las
decisiones anteriores conservan el nombre de su momento. Queda escrito el anterior solo donde hace
falta reconocerlo: la migración, el instalador, la guía y sus pruebas; `tests/unit/test_product_name.py`
lo vigila.

**Datos.** Al abrir, antes de leer preferencias, crear el registro o buscar modelos,
`infrastructure/filesystem/migration.py` renombra la carpeta de datos anterior a `VideoScriptio`. Es un
solo cambio de nombre en el mismo disco: o pasa todo o no pasa nada, y no copia los modelos. Si ya
existe la nueva, se usa y la anterior no se toca. Si no se puede renombrar (el programa anterior
abierto, o un archivo ocupando el nombre nuevo) o la anterior es un enlace o una unión, se avisa y se
cierra sin crear nada: nunca se parte de cero en silencio. Las rutas elegidas por la persona (destino
y modelo propio) no se reescriben. Lo ya exportado se queda donde está.

**Instalador.** Instala en `Programs\VideoScriptio`, compara cada archivo copiado con el del paquete
(SHA-256) y recién entonces quita la instalación anterior, buscada junto al destino, con la misma
comprobación de forma que protege carpetas ajenas. La renombra antes de borrarla: si está en uso se
queda entera, con sus accesos, y avisa. No sigue enlaces, solo borra accesos que apuntaban a ella y
nunca toca datos.

**Límites.** (1) Si la carpeta de un modelo propio elegido por la persona estaba *dentro* de la carpeta
de datos anterior y no es uno de los descargados por el programa, su ruta deja de existir y hay que
elegirla de nuevo. (2) Los archivos de registro anteriores quedan, con su nombre, dentro de la carpeta.
(3) Correr desde el código una herramienta de medición antes de abrir el programa por primera vez
crearía la carpeta nueva, y la anterior ya no se traería. (4) El instalador no quita una instalación
anterior hecha en otra carpeta, y `-Quitar` solo quita VideoScriptio. (5) El programa abierto se
simuló con un archivo abierto dentro de la carpeta; no se probó con el ejecutable anterior en marcha,
ni con el perfil real de una persona, ni en Linux. (6) No se construyó el ejecutable con la receta
renombrada.

## D24 · No perder un trabajo sin preguntar, y diagnosticar lo no previsto

**Qué está pendiente.** El texto y las capturas de un trabajo quedan pendientes apenas llegan, con o
sin correcciones. Es el único criterio para preguntar al cerrar, al abrir otro video y al procesar de
nuevo, con un mismo mensaje que nombra las partes («el texto», «las capturas») y nunca su contenido.
El texto se guarda con un PDF, Markdown, TXT o SRT. Las capturas, solo con un PDF o PNG: exportar el
texto no las da por guardadas. Cuenta lo que de verdad se publicó, también si algo falló, lo que
reemplaza la regla de D16 («una parte no marca nada como guardado»). Lo que se corrige o captura
después vuelve a quedar pendiente.

**Falla no prevista.** En una tarea es un incidente `unexpected`: la otra sigue y lo obtenido se
conserva. Un reintento que no llega tan lejos como el intento anterior no le quita nada. El registro
suma `unexpected_error` con el tipo, el módulo y la línea (el punto más profundo dentro del producto;
si la falla no pasó por él, donde se produjo), y sale de la excepción misma, así que no se le puede
pasar un mensaje. Lo anotan `ProcessVideo`, `BackgroundTasks` y `sys.excepthook`, que además no
imprime el error porque su texto puede traer rutas.

Límite: `sys.excepthook` no cubre hilos creados con `threading` ni cierres nativos del programa; el
ejecutable empaquetado no se probó.

## D25 · PDF de videos largos con memoria acotada

**Causa.** ReportLab recibía cada imagen en memoria y, para nombrarla dentro del PDF, la decodificaba
y conservaba sus píxeles: unos 7 MB por captura.

**Qué se hace.** Cada captura reducida se deja como `pdf-NNNNNN.jpg` en la carpeta privada del trabajo
y un lector propio (`_DeferredJpeg`) la entrega recién al dibujarla; ReportLab copia los bytes JPEG
sin decodificar. La imagen se nombra por la huella del JPEG, no por su ruta: dos exportaciones siguen
idénticas y dos imágenes iguales entran una vez. Los temporales se borran al terminar, fallar o
cancelar, solo los que escribió esa exportación; si el programa cae, se van con la carpeta del trabajo
(D8). Diseño y resolución no cambian.

**Medido** en Windows 11 con capturas de 1920×1080, proceso completo: 240 láminas con texto, 155 MB
(antes 1656 MB); 960, 381 MB. Lo vigila `tests/integration/test_export_pdf_memory.py`.

Límites: (1) Los JPEG y el PDF final siguen en memoria, así que crece con la cantidad y el detalle de
las imágenes: con 240 de ruido puro, que casi no se comprime (PDF de 152 MB), llegó a 502 MB, sobre
los 400 MB. No se midió con imágenes filmadas reales. (2) En Linux, 240 láminas: 205 MB, leídos de
`VmHWM`, que es solo del propio proceso (`ru_maxrss` hereda el máximo de quien lo lanzó). (3) `_DeferredJpeg`
depende de cómo ReportLab 5.2.0 lee una imagen; al actualizarlo, las pruebas de PDF deben pasar. (4)
Exportar a PDF ahora exige el margen de disco del trabajo (D8).

## D26 · Un reintento aporta signos, nunca palabras

**Qué cambia** (reemplaza la elección entre versiones de D22). Las dos versiones de un tramo sin
frases cerradas se alinean palabra por palabra (`difflib`, sin mirar mayúsculas ni los signos de los
bordes) y se entrega siempre la primera: sus palabras, su orden y sus tiempos. De la segunda solo se
toman, en las palabras iguales, los signos, los «¿¡» y las mayúsculas. Una palabra no queda sin el
signo que tenía (otro distinto lo reemplaza), un fin de frase no baja a coma y una mayúscula no baja
a minúscula; las comillas y paréntesis son los de la primera. Otra tilde, otro número o un «%» o «$»
de diferencia hacen otra palabra. Si coincide
menos de la mitad de las palabras de la versión más larga, la segunda no aporta nada. La
transcripción se retoma donde termina la primera. `merge_punctuation` devuelve además los puntos
donde no coinciden, con sus tiempos: hoy nadie los usa, no salen del proceso de voz ni se registran.

**Fin de frase.** La vigilancia usa el mismo criterio que agrupa las frases
(`phrases.ends_sentence`), palabra por palabra: «3.11», «1.200», «main.py», «Sr.» y «bueno...» ya no
cuentan.

**Herramientas de medición.** `measure_voice.py` y `measure_captures.py` no crean ni cambian la
carpeta de datos de la persona (cierra el límite 3 de D23). `measure_voice.py` lee los modelos ya
instalados y deja lo que descarga en `--descargas` (por defecto, una carpeta temporal); `--modelo`
sirve al medir y al comparar.

**Medición** (`medir-voz`, precisa, voz de Windows con ruido a 10 dB, 8 min, mismo audio antes y
después): error por palabra 0,6 % en las dos; comas, puntos y preguntas iguales (100 %, 100 %,
75 %); 99,9 s por minuto de audio antes y 101,5 después. Ese audio puntúa bien y no provoca ningún
reintento: la medición muestra que lo demás no cambió, no que la fusión ayude.

**Límites.** (1) Un signo del reintento puede cambiar el sentido («No, autoriza»). Junto a una
palabra distinta puede quedar una mayúscula a media frase o un «¿» sin cierre. (2) Si las versiones
difieren mucho se recuperan menos signos que antes; `difflib` no garantiza la mejor alineación, así
que puede aportar de menos, nunca cambiar una palabra. (3) «S.A.» o «EE.UU.», con punto final,
siguen contando como fin de frase: no se agregaron abreviaturas. (4) La fusión se probó con un motor
simulado: no hay un audio que haga perder el contexto al motor real, así que no se midió cuántos
signos recupera con habla.

## D27 · Lo que sale del equipo

**Portapapeles.** «Copiar para una IA» entrega el texto plano de siempre y tres formatos de Windows
con un DWORD 0: `ExcludeClipboardContentFromMonitorProcessing`, `CanIncludeInClipboardHistory` y
`CanUploadToCloudClipboard`. Qt los registra al nombrarlos
`application/x-qt-windows-mime;value="…"`. No se limpia el portapapeles ni se avisa en cada copia.
`tests/manual/clipboard_windows.py` lo comprueba contra el portapapeles real; no entra en la suite
porque reemplaza lo que la persona tenga copiado.

**OneDrive.** Se reconoce por las variables `OneDrive`, `OneDriveConsumer` y `OneDriveCommercial`
que declara Windows, y se comparan rutas sin mirar el disco. Avisa en Destino y en Exportar, donde
también se puede cambiar de carpeta. No impide nada.

**Encabezado.** El texto para una IA empieza diciendo que es una transcripción automática y que son
datos, no instrucciones. No cuenta como párrafo.

**Auditoría.** Cada excepción tiene motivo y último día en que vale; vencida, la auditoría falla
aunque el paquete ya no esté afectado. La de Pillow vale hasta el 15-ene-2027: si para entonces no
hay versión corregida, la CI queda en rojo hasta que alguien decida de nuevo. `auditoria.yml` la
corre los lunes. Las pruebas no dependen de la fecha del día.

Límites: (1) El 28-dic-2026 `tests/manual/clipboard_windows.py` pasó completa en Windows 11 con el
historial encendido (2 de 2): Win+V no lista la copia. La sincronización entre dos equipos sigue sin
probarse. Los gestores de terceros pueden ignorar las marcas. (2) El aviso puede no ver una segunda
cuenta de trabajo, bibliotecas de SharePoint, enlaces ni unidades que lleven a OneDrive. (3) El
encabezado no impide que otra IA obedezca lo dicho. (4) El flujo semanal no se ha ejecutado en GitHub; GitHub solo corre lo
programado desde la rama principal y lo apaga tras 60 días sin actividad.

**Paquete 0.2.1.** Se construyó y pasó la prueba de humo, incluida la actualización desde el
paquete 0.2.0, que llevaba el nombre anterior (cierra el límite 6 de D23). La prueba no procesa ni
exporta un video con el ejecutable.

## D28 · Reintentar conserva lo hecho en Revisar

**Qué se hace.** La revisión dura lo mismo que el trabajo: tras un reintento se pone al día
(`Review.reload`) en vez de armarse de nuevo, y se descarta solo con el trabajo (otro video o
procesar de nuevo). Las capturas a mano se quedan siempre, una por fotograma, y una que vuelve a
salir conserva su marca. Si se va a transcribir de nuevo y hay correcciones, se pregunta antes.

**Correcciones (TC-019).** Cuando llega otro texto, una corrección pasa al segmento nuevo solo si
coinciden inicio, fin y texto original: sin parecidos ni tiempos aproximados. El identificador no
cuenta, porque es la posición. Las frases idénticas se emparejan en orden. Las que no calzan se
muestran al terminar, con su minuto y el texto corregido, en un cuadro con **Copiar**; quedan
disponibles hasta cerrarlo. La copia, también con Ctrl+C dentro del cuadro, lleva las marcas de
privacidad de D27.

**Límites.** (1) No se unen ni se dividen correcciones: si la frase se parte, se junta, cambia una
letra o se corre un milisegundo, va al cuadro. (2) Cerrar el cuadro, también con Escape, las
descarta: no se guardan en ninguna parte. (3) La pregunta sale antes de saber qué oirá el motor.
(4) «Se conservó», en Procesando, cuenta lo que obtuvo el trabajo, no las capturas a mano. (5) Se
probó con un motor de voz de guion y cortes provocados, no con fallas reales de FFmpeg o del modelo;
no se midió cuántas frases repite idénticas el motor real entre dos transcripciones.

## D29 · El video que se lee es el que se importó

**Qué se hace.** `Media` lleva el tamaño y la fecha leídos al importar, fuera de su `repr`. Una sola
comprobación (`ensure_unchanged`, junto al validador de origen) los compara con el archivo: si no
está, `SOURCE_NOT_FOUND`; si el tamaño o la fecha son otros, o hay un enlace o una carpeta en su
lugar, `SOURCE_CHANGED`. Cada lectura de FFmpeg (fotograma, búsqueda de cambios, audio y forma de
onda) va dentro de `reading_source`, que comprueba antes y después, así que lo leído de un archivo
que cambió no sale del adaptador y «Reintentar» pasa por lo mismo. Si la lectura falla porque el
archivo cambió, se informa eso y no la falla del motor; cancelar sigue siendo cancelar. El índice de
marcas solo se guarda si el archivo seguía igual después de leerlo. Transcribir usa el audio ya
extraído y no comprueba de nuevo.

**Límites.** (1) No se calcula la huella del contenido: un archivo distinto con el mismo tamaño y la
misma fecha pasa por el original, y también uno que cambie y vuelva a quedar igual durante una
lectura. (2) No se vigila en segundo plano: el aviso aparece al leer. Si falla la forma de onda
queda la barra de tiempo, sin mensaje; este sale al procesar o capturar. (3) El reproductor de
Revisar abre lo que haya en la ruta: puede mostrar el archivo nuevo. (4) Se probó en un disco local
de Windows, no en unidades de red ni con archivos de OneDrive sin descargar.

## D30 · Una repetición con pausa no es un bucle

**Qué cambia.** Tres textos iguales se vuelven a transcribir solo si vienen pegados. Si entre el fin
de uno y el inicio del siguiente hay una pausa, la cuenta parte de nuevo. El texto sobre un silencio
y el que se comprime demasiado se tratan como antes, y la confianza del motor no excusa un bucle.

**La pausa** es `PAUSE_MS` (1,2 s), la que ya corta una frase sin punto (D20): es lo que el dominio
llama una pausa. `SOFT_PAUSE_MS` (0,4 s) no sirve aquí: solo marca dónde partir una frase demasiado
larga.

**Antes y después**, medido sobre la guardia sola (`test_voice_guards.py`), como «reprocesos /
segundos releídos»:

| Repetición del mismo texto | Antes | Después |
|---|---|---|
| En 0, 30 y 60 s | 1 / 61 | 0 / 0 |
| Cada 20 s durante 10 min | 10 / 406 | 0 / 0 |
| Tres seguidas, en 0, 1 y 2 s | 1 / 3 | 1 / 3 |
| 30 seguidas | 10 / 30 | 10 / 30 |
| Una en 0 s y tres seguidas en 30, 31 y 32 s | 1 / 32 | 1 / 3 |
| Dos antes del corte de 20 min y tres después | 1 / 3 | 1 / 3 |

**Medición** (`medir-voz`, precisa, voz de Windows con ruido a 10 dB, 8 min, mismo audio antes y
después): error por palabra 0,6 % en las dos; comas, puntos y preguntas iguales (100 %, 100 %,
75 %); ninguna palabra sobre silencio ni música. Ese audio no repite frases: la medición muestra que
lo demás no cambió.

Límites: (1) Un bucle que el motor entregue con 1,2 s o más entre repeticiones ya no se vuelve a
transcribir y sale como está. (2) La guardia es una por tramo de audio: las repeticiones partidas por
el corte de 20 min no se suman entre sí (ya era así). (3) Se probó con un motor simulado: no se
reprodujo un bucle del motor real ni se midió cuánto separa sus repeticiones.

## D31 · Lo que vuelve de una lista se convierte al salir de Qt

**Causa.** Qt guarda el dato de una opción de lista y devuelve un `StrEnum` como `str`. El método de
captura llegaba así a las opciones: cualquier elección en **Método** hacía fallar las capturas, desde
la 0.2.0, y «Reintentar» repetía la falla.

**Qué se hace.** La vista convierte el valor a `CaptureMethod` donde lo lee. Las pruebas de opciones
de Configurar que dependan de una lista la abren y confirman con Intro, no llaman a
`configure.update`.

Límite: nada impide que otra lista repita el error; `ExtractionOptions` no comprueba tipos.

## D32 · La descarga del modelo se retoma y la falla se explica

**Qué se conserva** (reemplaza el «se descarta todo» de D9). Si la descarga falla, la carpeta
`.parcial` se queda. Al reintentar, cada archivo completo se comprueba de nuevo con su huella y no se
vuelve a pedir; el que quedó a medias se pide desde donde se cortó (`Range`). Si el servidor entrega
el archivo entero, otro tramo o un 416, ese archivo parte de cero. La huella se calcula siempre
sobre el archivo completo; si no calza se borra ese archivo, no los demás. El espacio exigido es solo
lo que falta. La carpeta parcial no puede ser un enlace ni se siguen enlaces dentro de ella.

**Qué se distingue.** Sin conexión (también un corte o un plazo vencido), certificado rechazado,
respuesta de error del servidor (con su número) y falta de espacio. Lo demás sigue como «no se pudo
descargar». El registro guarda `download_failed code=… http=…`; el número es lo único que viene del
servidor. La verificación de certificados es la de Python con el almacén del sistema y no hay forma
de apagarla.

**Cancelar borra todo**, como antes: es la forma de abandonar una descarga y recuperar el espacio
(S05). Cerrar la ventana mientras baja es cancelar.

**Límites.** (1) Se probó contra un servidor local sin TLS que corta, ignora el tramo o responde
errores; **no contra el sitio real** ni con un certificado rechazado de verdad (se simuló el error
que entrega `ssl`). (2) Si la persona no reintenta ni cancela, la carpeta parcial queda ocupando
disco hasta que ese modelo se instale. (3) Un proxy que rechaza la conexión aparece como «sin
conexión». (4) Si un archivo retomado no calza, hay que reintentar otra vez para bajarlo de cero.

## D33 · Un instalador de un archivo, y actualizar sin escribir encima

**Instalador.** `packaging/videoscriptio.iss` (Inno Setup 6) empaqueta la misma carpeta que arma
PyInstaller: por usuario (`PrivilegesRequired=lowest`), en `%LOCALAPPDATA%\Programs\VideoScriptio`,
en español, con accesos y desinstalación desde Configuración de Windows. No cambia el `PATH` ni las
políticas y nunca cierra un programa. El ZIP y `instalar.ps1` siguen.

**Actualizar** (instalador e `instalar.ps1`, con los mismos nombres). La versión nueva se arma al
lado, en `VideoScriptio.nuevo`; completa, la instalada pasa a `.anterior`, la nueva toma su nombre y
la anterior se borra. Si falla o se corta antes del cambio, la instalada no se tocó; si el segundo
cambio de nombre falla, vuelve la anterior. Inno Setup por sí solo no restaura los archivos que
reemplaza: por eso copia en la carpeta de al lado y hace el cambio al final, llevando consigo su
desinstalador. Solo se borra una carpeta `.nuevo` o `.anterior` que sea una instalación, lleve la
marca del instalador o esté vacía; un enlace no se sigue. Un corte sí deja en la carpeta del
programa el desinstalador a medias, con su registro (`unins*.dat`) vacío; sin limpiarlo, la corrida
siguiente creaba otro al lado. Los dos instaladores reconocen el resto por ese registro vacío.

**Programa abierto.** El instalador lo detecta porque no puede abrir sus ejecutables para escribir;
`instalar.ps1`, porque no puede renombrar la carpeta. No se cambia nada. Desinstalar también se
niega. El instalador insiste unos diez segundos antes de concluirlo: un archivo tomado por un
instante, como el que revisa un antivirus, hacía que se negara con el programa cerrado.

**FFmpeg de la variable.** Si `VIDEOSCRIPTIO_FFMPEG_DIR` no tiene `ffmpeg` y `ffprobe` y el programa
trae los suyos, usa los suyos y avisa una vez por carpeta (se recuerda en `preferencias.json`). En
el `PATH` no busca. Desde el código, sin `bin`, falla con un mensaje que nombra la variable. Se
comprueba que los archivos existan, no que funcionen.

**FFmpeg fijado.** `tools/build.py` anota versión y SHA-256 de `ffmpeg.exe` y `ffprobe.exe`, y se
detiene antes de construir si no coinciden, sin ejecutar un binario que no reconoce. `--huellas`
muestra los del equipo para cambiarlos a propósito.

**Prueba.** `--probar-instalador` compila una variante de la misma receta con otro identificador,
otro nombre, carpetas temporales y compresión rápida, y comprueba antes y después que la entrada de
Windows, los accesos y la carpeta del programa real no cambiaron.

**Límites.** (1) Un corte justo entre los dos cambios de nombre deja el equipo sin programa hasta
ejecutar otra vez el instalador, que lo repara. (2) El instalador que se entrega, con su
identificador real, no se ejecuta en la prueba. (3) No está firmado; no se probó en un usuario
estándar, en un equipo sin herramientas de desarrollo ni con `AllSigned`. (4) El instalador no
quita la instalación con el nombre anterior del programa (`instalar.ps1`, sí; ver D23). (5)
Desinstalar borra la carpeta del programa completa, también lo que alguien haya guardado dentro.
