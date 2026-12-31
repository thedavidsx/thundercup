# VideoScriptio · Guía de uso (versión 0.2.4)

VideoScriptio convierte un video que ya tienes guardado en el computador en tres cosas: el texto de
lo que se dice, imágenes de lo que se ve y documentos con todo junto (PDF, Markdown, TXT, SRT).

No graba, no necesita cuenta y no envía tus videos a ninguna parte. El video se procesa en tu
equipo. Lo que exportas sí puede salir de él: lee [Privacidad](#privacidad).

## Qué necesitas

- Windows 10 u 11 de 64 bits. Fue probado en Windows 11.
- Unos 2 GB libres mientras instalas o actualizas (el archivo que descargaste y, al actualizar, la
  versión nueva junto a la anterior) y espacio para el video que vas a trabajar. Mientras procesa,
  VideoScriptio guarda archivos temporales y avisa si falta espacio.
- Para transcribir, un modelo de voz: el **preciso** (recomendado, 1,6 GB) o el **liviano**
  (486 MB). Se descarga una sola vez, y solo si tú lo aceptas. Es lo único que usa internet.
- Idealmente 8 GB de memoria RAM o más. La transcripción usa varios gigas.

No necesitas instalar Python ni FFmpeg: vienen incluidos.

## Instalar

El paquete no está publicado: lo arma quien tenga el código, con `tools/build.py`. Para ejecutarlo
desde el código, sigue el README del repositorio.

1. Haz doble clic en `VideoScriptio-0.2.4-instalador.exe`.
2. Pulsa **Instalar**.
3. Abre VideoScriptio desde el escritorio o el menú Inicio.

El instalador copia el programa a `%LOCALAPPDATA%\Programs\VideoScriptio`, en tu usuario. No pide
permisos de administrador, no usa PowerShell y no cambia el `PATH` ni las políticas del equipo. No
lo ejecutes como administrador.

**Aviso de Windows.** Este programa no está firmado digitalmente, así que Windows puede mostrar
«Windows protegió su PC». Si el paquete te lo entregó quien lo construyó, pulsa «Más información»
y luego «Ejecutar de todas formas». Si no sabes de dónde vino, no lo abras.

### Sin instalar, con el ZIP

Descomprime `VideoScriptio-0.2.4-win64.zip` (clic derecho, «Extraer todo») y abre
`VideoScriptio.exe` desde esa carpeta. Extrae la carpeta completa: no abras el programa desde
dentro del ZIP.

El ZIP trae también `instalar.ps1`, que instala en el mismo lugar que el instalador. En su carpeta,
abre PowerShell (escribe `powershell` en la barra de direcciones del Explorador y pulsa Enter) y
ejecuta:

    powershell -ExecutionPolicy Bypass -File instalar.ps1

No está firmado: en un equipo que exige scripts firmados no corre. Usa el instalador o el ZIP.

### Actualizar

Cierra VideoScriptio y ejecuta el instalador de la versión nueva; sirve también si instalaste con
`instalar.ps1`. La versión nueva se copia al lado y solo al final reemplaza a la anterior:

- Si VideoScriptio está abierto, el instalador lo dice, no lo cierra y no cambia nada.
- Si la actualización se corta a mitad, sigue funcionando la versión anterior. Vuelve a ejecutar el
  instalador. Solo si el corte cae justo en el instante del reemplazo quedas sin programa hasta que
  lo ejecutes de nuevo.

Tus preferencias, modelos y documentos no se tocan.

### Si venías de ThunderCup

1. Cierra ThunderCup e instala con `instalar.ps1` del ZIP: queda VideoScriptio y, comprobada la
   copia, se quita ThunderCup. El instalador `.exe` no quita ThunderCup.
2. Al abrirlo, tus preferencias, tema y modelos pasan de `%LOCALAPPDATA%\ThunderCup` a `%LOCALAPPDATA%\VideoScriptio`, sin volver a descargar.
3. Lo ya exportado sigue en `Documentos\ThunderCup`; lo nuevo va a `Documentos\VideoScriptio`, salvo que hayas elegido otra carpeta.
4. Si sale un aviso sobre tus datos, no se cambió nada: cierra ThunderCup y reintenta; si esa carpeta es un enlace, renómbralo a `VideoScriptio`.

**Qué cambió en la 0.2.4:** se instala con un solo archivo; una actualización que falla o se corta
deja la versión anterior; una variable `VIDEOSCRIPTIO_FFMPEG_DIR` que apunta a una carpeta que ya
no existe no impide abrir el programa; y la descarga del modelo se retoma donde se cortó y dice por
qué falló.

**Qué cambió en la 0.2.3:** elegir una opción en la lista **Método** de Configurar ya no hace fallar
las capturas con «Ocurrió un error inesperado».

**Qué cambió en la 0.2.2:** si al **Reintentar** el texto se transcribe de nuevo, tus correcciones
se conservan en las frases que no cambian y las demás se muestran al terminar, para copiarlas; avisa
si el video cambió en el disco después de importarlo, en vez de procesar otro sin decir nada; y una
frase que se repite con pausas ya no se toma por un error del reconocimiento.

**Qué cambió en la 0.2.1:** pregunta antes de perder un trabajo sin exportar; **Reintentar** conserva
lo que hiciste en Revisar; exporta videos largos a PDF usando mucha menos memoria; al mejorar la
puntuación ya no cambia palabras; **Copiar para una IA** pide quedar fuera del historial del
portapapeles y agrega un encabezado; y avisa si la carpeta de destino está dentro de OneDrive.

**Qué cambió en la 0.2.0:** modelo de voz **Precisa** (recomendado) además de la liviana; la
transcripción sale en frases completas y con puntuación, también en videos largos; el campo
**Nombres y palabras del video**; **Copiar para una IA**; el minuto al inicio de cada frase en los
documentos; cinco **temas**; la ventana se ajusta a la pantalla y recuerda su tamaño; y el sonido
sigue la salida de audio de Windows.

## Usarlo, paso a paso

Arriba de la ventana están las cuatro etapas: Importar, Configurar, Revisar y Exportar.

### 1. Importar un video

Arrastra el video hasta la zona central o pulsa **Elegir video**. Sirven archivos MP4, MOV, MKV
y WebM guardados en este equipo. No se aceptan direcciones web ni carpetas de red.

### 2. Configurar

En «¿Qué quieres extraer?» marca lo que necesitas:

- **Transcripción de audio**: convierte la voz en texto. Elige el **Idioma** (Automático,
  Español, Inglés o Portugués).
  - La primera vez pide un modelo de voz. Hay dos: la **precisa** (recomendada) escribe mejor
    los nombres, las comas y los puntos pero pesa más y tarda más; la **liviana** es más rápida y
    ocupa menos. Al elegir una se te muestra el nombre, el tamaño, de dónde viene y dónde se
    guardará, y solo baja si pulsas **Descargar**. Si ya tienes los dos, **Usar este** cambia de uno
    a otro. La fila dice cuál modelo queda en uso.
  - Si la descarga falla, la pantalla dice por qué: sin conexión, certificado rechazado, un error
    del sitio (con su número) o falta de espacio. **Reintentar** conserva lo que ya se bajó y sigue
    desde donde se cortó. **Cancelar descarga**, o cerrar la ventana mientras baja, borra lo bajado.
  - Si ya tienes un modelo compatible en el equipo, usa **Usar uno de mi equipo** y elige su
    archivo `model.bin`; se usa la carpeta que lo contiene. Si le falta algo, la pantalla dice qué.
  - **Nombres y palabras del video** (opcional): escribe nombres propios o siglas separados por
    comas, para que se escriban bien. No se registran; mientras se transcribe quedan en un archivo
    temporal, que se borra al terminar.
  - **Puntuación.** El modelo preciso copia el estilo de lo que ya escribió, así que arranca con
    un ejemplo de frases bien puntuadas (en español, inglés y portugués). Si en un video largo pasa
    más de un minuto de habla sin un solo punto, VideoScriptio vuelve a transcribir ese tramo una vez,
    con el ejemplo, y toma de esa segunda versión solo los signos y las mayúsculas: las palabras son
    siempre las de la primera. En otros idiomas no hay ejemplo y el modelo trabaja sin arrastrar el
    texto anterior. Esto puede sumar algo de tiempo. Un hablante que casi no hace pausas, o un tramo
    en que las dos versiones oyen cosas muy distintas, puede seguir saliendo con pocos puntos: revisa
    el texto. Una coma o una mayúscula también pueden quedar mal puestas.
  - Sin modelo igual puedes sacar capturas.
- **Capturas de pantalla**: elige el **Método**.
  - *Híbrido*: una imagen cada cierto tiempo más las que se toman cuando cambia la pantalla.
  - *Cambio visual*: una imagen cuando cambia lo que se ve. Sirve para presentaciones.
  - *Intervalo*: una imagen cada cierto número de segundos, desde el inicio.
  - *Manual*: tú eliges cada imagen al revisar el video.
  - **Evitar imágenes repetidas** descarta las que quedan casi iguales.

En el cuadro **Destino** ves dónde se guardará todo. **Elegir carpeta** la cambia. Si no eliges
otra, es la carpeta `VideoScriptio` dentro de Documentos. Si la carpeta está dentro de OneDrive
(Windows suele poner ahí Documentos), aparece un aviso aquí y en **Exportar**: lo que guardes puede
sincronizarse fuera de este equipo. Puedes seguir igual o elegir otra.

Cuando esté listo, pulsa **Procesar video**.

### 3. Esperar

**Cuánto tarda.** Depende de tu equipo y se mide en tiempo por minuto de video. En el equipo de
pruebas (4 hilos del procesador) el modelo **preciso** tardó entre 55 y 102 segundos por cada minuto
de audio (según el día y la carga del equipo), así que un video de una hora tarda entre una hora y
una hora y tres cuartos; el **liviano** tardó unos 22 segundos por minuto. Las capturas son mucho más rápidas: buscar los cambios de pantalla en un video
de 3 minutos tomó unos 9 segundos. Tu equipo puede ser más lento o más rápido. Cuando VideoScriptio ya
midió el suyo, lo muestra junto a cada modelo. Para un video largo, deja el computador conectado y
sin otro trabajo pesado; puedes cancelar cuando quieras.

Verás el avance. Puedes pulsar **Cancelar** cuando quieras; lo que ya se alcanzó a obtener se
conserva. Si algo falla, **Reintentar** repite solo lo que no terminó y conserva lo que hiciste en
Revisar: tus correcciones, qué capturas dejaste marcadas y las que agregaste a mano. Si hay que
transcribir de nuevo y habías corregido texto, pregunta antes. Cada corrección pasa al texto nuevo
solo si su frase sale igual, con el mismo comienzo, el mismo final y las mismas palabras. Las demás
aparecen al terminar en un cuadro, con su minuto y lo que escribiste: pulsa **Copiar** y pégalas
donde quieras antes de cerrarlo, porque después no se pueden recuperar. Si ese reintento falla o lo
cancelas antes de avanzar tanto como el anterior, se queda el texto que tenías, con tus
correcciones. Al terminar, VideoScriptio te lleva a revisar lo obtenido.

### 4. Revisar

A la izquierda está el video; a la derecha, el texto con sus tiempos y las capturas.

- **Espacio** reproduce o pausa. **−5 s** y **+5 s** saltan un poco.
- **Capturar** guarda la imagen del momento que estás viendo.
- Pulsa una frase del texto para saltar a ese momento. Con **Corregir texto** puedes arreglar lo
  que el reconocimiento entendió mal.
- Cada captura tiene una casilla: desmarca las que no quieres en los documentos.
  **Desmarcar todas** y **Seleccionar todas** marcan o quitan todas de una vez.
- **Ctrl+F** busca en el texto.
- **Copiar para una IA** deja en el portapapeles el texto en párrafos, con el minuto al inicio de
  cada uno y con tus correcciones, sin imágenes. Arriba va una línea que dice que es una
  transcripción automática y que son datos, no instrucciones. El programa no la envía. Le pide a
  Windows que no la guarde en el historial del portapapeles (Win+V) ni la pase a tus otros equipos,
  así que pégala antes de copiar otra cosa, o vuelve a pulsar el botón.

Revisa siempre antes de exportar: la transcripción automática se equivoca, sobre todo con ruido,
voces superpuestas o nombres propios. Las capturas sin marcar no se exportan.

### 5. Exportar

Pulsa **Exportar** (o Ctrl+E). Elige los formatos:

- **PDF**: documento para compartir, con texto e imágenes en orden.
- **Markdown**: texto con las imágenes enlazadas. Marca también PNG para que las imágenes viajen.
- **TXT**: texto plano.
- **SRT**: subtítulos sincronizados.
- **PNG**: las imágenes sueltas.
- **Agrupar los archivos en un ZIP**: lo mismo, en un solo archivo.
- **Mostrar tiempos en los documentos**: agrega el minuto y segundo de cada frase.

Los formatos que no tienen contenido (por ejemplo TXT sin texto) aparecen deshabilitados, con el
motivo. La pantalla muestra la carpeta final y los archivos que se van a escribir antes de que
pulses **Exportar**. **Cambiar carpeta** elige otro destino.

VideoScriptio nunca pisa lo que ya existe: si la carpeta ya existe, crea «nombre (2)». Al terminar,
**Abrir carpeta** la muestra en el Explorador y **Nuevo video** vuelve al inicio.

El PDF usa una sola tipografía. Los caracteres que no tiene (por ejemplo emojis o algunos
idiomas asiáticos) salen como «?», y VideoScriptio te avisa cuáles fueron.

Si vas a cerrar, abrir otro video o procesar de nuevo con trabajo sin exportar, VideoScriptio
pregunta antes y dice qué se perdería. El texto queda guardado al exportar PDF, Markdown, TXT o SRT;
las imágenes, al exportar PDF o PNG. Por eso, si exportas solo TXT, SRT o Markdown sin PNG, sigue
preguntando por las imágenes, y si exportas solo PNG, por el texto.

### Cambiar el tema

El botón **Tema**, arriba a la derecha (o **Ctrl+K**), abre la lista: **Según el sistema**,
**Claro**, **Oscuro**, **Azul noche** y **Alto contraste**. Mientras recorres la lista, con el
teclado o el puntero, ves el tema al instante; **Entrar** o un clic lo deja y **Escape** vuelve al
anterior. Se recuerda para la próxima vez. **Según el sistema** cambia solo cuando Windows cambia
entre claro y oscuro. Cambiar de tema no interrumpe el video ni un proceso en curso. Los documentos
exportados no cambian con el tema.

El sonido del video sale por la salida de audio que Windows tenga como predeterminada, también si
conectas o quitas unos audífonos con VideoScriptio abierto.

## Dónde queda cada cosa

- **Programa:** `%LOCALAPPDATA%\Programs\VideoScriptio`.
- **Modelos de voz:** `%LOCALAPPDATA%\VideoScriptio\modelos`.
- **Archivos temporales de cada trabajo:** `%LOCALAPPDATA%\VideoScriptio\trabajos`. VideoScriptio los
  limpia solo; los que queden de un cierre brusco se borran al abrir el programa de nuevo.
- **Registro de actividad:** `%LOCALAPPDATA%\VideoScriptio\registro`. Solo guarda etapas, tiempos,
  códigos y, ante una falla no prevista, el tipo de error y el punto del programa donde ocurrió; no
  guarda el texto de tus videos ni las rutas de tus archivos.
- **Lo que exportas:** la carpeta de destino (por defecto, Documentos\VideoScriptio).
- **Preferencias:** `%LOCALAPPDATA%\VideoScriptio\preferencias.json`. Recuerda el tema, la ventana y
  las carpetas que elegiste para el destino y el modelo.

Para llegar a `%LOCALAPPDATA%`, pega ese nombre en la barra de direcciones del Explorador.

## Privacidad

- VideoScriptio no envía tus videos, textos ni imágenes, y el video se procesa en tu equipo.
- Lo que exportas queda en la carpeta de destino. Si esa carpeta se sincroniza con OneDrive u otro
  servicio, ese servicio la copia fuera del equipo. El programa solo avisa en el caso de OneDrive.
- Lo que copias con **Copiar para una IA** y pegas en otro programa o sitio queda sujeto a las
  reglas de ese lugar.
- VideoScriptio no envía estadísticas ni abre conexiones por su cuenta.
- La única conexión es la descarga del modelo, y solo después de que aceptas verla y confirmarla.
  Se comprueba que el archivo sea el esperado; si no coincide, se descarta.
- Los archivos de video se tratan como datos: VideoScriptio nunca ejecuta nada que venga dentro de
  un video, de sus subtítulos o de lo que se dice en él.

## Desinstalar

Si usaste el instalador: abre Configuración de Windows, **Aplicaciones**, **Aplicaciones
instaladas**, busca VideoScriptio y pulsa **Desinstalar**. Con el programa abierto, lo dice y no
borra nada.

Si usaste `instalar.ps1`, en PowerShell, desde la carpeta descomprimida (o la instalada):

    powershell -ExecutionPolicy Bypass -File instalar.ps1 -Quitar

Las dos formas borran el programa y los dos accesos directos. **No** borran tus modelos de voz ni
tus documentos exportados. Si también quieres borrarlos, hazlo tú: `%LOCALAPPDATA%\VideoScriptio` y la
carpeta de destino.

## Si algo no anda

- **«Falta FFmpeg»**: la carpeta `bin`, junto a `VideoScriptio.exe`, debe tener `ffmpeg.exe` y
  `ffprobe.exe`. Si la borraste, vuelve a instalar o a descomprimir el ZIP.
- **Aviso sobre `VIDEOSCRIPTIO_FFMPEG_DIR`**: esa variable de entorno, que suele quedar de una
  instalación desde el código, apunta a una carpeta sin FFmpeg. El programa usa el que trae y lo
  avisa una sola vez por carpeta. Para borrarla, busca «variables de entorno» en el menú Inicio.
- **«Falta el modelo de voz»**: descarga uno o elige uno de tu equipo, como se explica arriba. O
  desmarca la transcripción y saca solo capturas.
- **La descarga del modelo no termina**: revisa la conexión y pulsa **Reintentar**; no parte de
  cero. Si dice que se rechazó el certificado, revisa la fecha del equipo y si tu red o tu
  antivirus revisan las conexiones cifradas. VideoScriptio no permite saltarse esa comprobación. En
  cualquier caso puedes usar un modelo que ya tengas con **Usar uno de mi equipo**.
- **«El contenido no corresponde a un video…»**: el archivo no es un MP4, MOV, MKV o WebM de
  verdad, aunque su nombre lo diga.
- **«Este equipo no puede reproducirlo»**: igual puedes extraer texto e imágenes; solo falla la
  vista previa.
- **«No hay espacio suficiente»**: libera espacio en el disco donde está tu usuario y reintenta.
- **No abre o se cierra al iniciar**: prueba abrir `VideoScriptio.exe` directamente. Si tu antivirus
  lo bloquea, revisa su cuarentena: el programa no está firmado.
- **Si cierras la ventana a mitad de un proceso**, VideoScriptio pregunta antes; al cancelar no
  publica archivos a medias en la carpeta de destino.

## Límites conocidos

**Lo que no hace.** No graba pantalla ni cámara, no entiende el contenido del video más allá de
pasar la voz a texto y detectar cambios de imagen, no resume, no traduce, no distingue quién habla y
no funciona con direcciones web.

**Privacidad**

- El aviso de OneDrive reconoce las carpetas que OneDrive le declara a Windows. Puede no reconocer
  una segunda cuenta de trabajo, bibliotecas de SharePoint sincronizadas ni un enlace o una unidad
  que apunte a OneDrive. No avisa de Dropbox, Google Drive, iCloud ni carpetas de red.
- La marca de la copia es un pedido a Windows: un gestor de portapapeles de otro fabricante puede
  ignorarla. No borra copias anteriores, y el texto sigue en el portapapeles hasta que copies otra
  cosa. Se comprobó en Windows 11, con el historial encendido, que Win+V no lista la copia; la
  sincronización entre dos equipos no se ha probado.
- Marcan la copia el botón **Copiar para una IA** y el cuadro de correcciones que aparece al
  reintentar (su botón **Copiar** y Ctrl+C dentro de él). Seleccionar texto en otra parte del
  programa y usar Ctrl+C es una copia corriente.
- El encabezado para una IA no impide que otra IA obedezca algo que se diga en el video.

**Resultados**

- La transcripción puede descartar sin aviso frases muy repetitivas («no, no, no…»), porque se
  confunden con un error del reconocimiento.
- El método *Cambio visual* puede no ver cambios muy pequeños (un número en una tabla) o avisos de
  menos de medio segundo. En filmaciones, con cámara en movimiento, saca pocas imágenes o
  demasiadas: ahí conviene *Intervalo* o *Manual*.
- Cada trabajo admite hasta 2000 capturas.

**No perder trabajo**

- No guarda proyectos: lo que no exportes se pierde al cerrar, también si el programa se cae.
- Si al **Reintentar** un texto nuevo reemplaza al anterior, solo se traspasan las correcciones de
  frases que salen idénticas. Puede pasar aunque el reintento tampoco termine, si avanza tanto o más
  que el anterior. Las del cuadro se pierden al cerrarlo. **Procesar de nuevo** no traspasa ninguna.
- Si el programa se cae mientras exporta, puede quedar en el destino una carpeta oculta o temporal
  que empieza con `.videoscriptio-`; puedes borrarla.

**Distribución**

- El instalador y el ZIP no están firmados ni publicados, y se han probado solo en el equipo donde
  se arman: no en un usuario estándar ni en un equipo sin herramientas de desarrollo.

## Una nota sobre licencias

El paquete incluye FFmpeg, y la compilación usada tiene licencia GPL; el instalador se hace con
Inno Setup, gratis para uso no comercial. Este paquete está pensado para uso propio. Si lo vas a entregar a otras personas, hay que revisar antes esa licencia y las
de los demás componentes, que están en `Inventario.md`.
