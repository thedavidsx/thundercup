<p align="center"><img src="src/videoscriptio/presentation/resources/logo.svg" width="110" alt=""></p>

<h1 align="center">VideoScriptio</h1>

<p align="center">Convierte un video de tu computador en texto, imágenes y documentos.<br>
El video se procesa en tu equipo: sin cuenta, y el programa no sube nada.</p>

![Etapa Revisar: el video, su transcripción con tiempos y las capturas](docs/imagenes/revisar-claro.png)

## Para qué sirve

Tienes la grabación de una reunión, una clase o un tutorial y necesitas lo que se dijo y lo que se
mostró. VideoScriptio te entrega:

- **La transcripción**, en frases completas y con el minuto de cada una.
- **Capturas** de los momentos en que cambia la pantalla, cada cierto tiempo o donde tú elijas.
- **Documentos** con todo en orden: PDF, Markdown, TXT, subtítulos SRT, imágenes PNG o un ZIP.
- **Texto listo para una IA**, en párrafos con su tiempo y un encabezado que dice qué es.

## Cómo funciona

1. **Importar.** Arrastra un video MP4, MOV, MKV o WebM.
2. **Configurar.** Elige qué extraer, el idioma, el modelo de voz y cada cuánto capturar.
3. **Revisar.** Pulsa una frase o una imagen para saltar a ese momento. Corrige el texto y descarta
   las capturas que no sirvan.
4. **Exportar.** Marca los formatos y la carpeta.

| Configurar | Exportar |
|---|---|
| ![Etapa Configurar](docs/imagenes/configurar.png) | ![Etapa Exportar](docs/imagenes/exportar.png) |

Por dentro, FFmpeg lee el video, [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
transcribe la voz, OpenCV detecta los cambios de imagen y ReportLab arma el PDF. Cada texto y cada
captura guardan su tiempo real, y así se relacionan entre sí.

Trae cinco opciones de tema: según el sistema, claro, oscuro, azul noche y alto contraste.

![Etapa Revisar con el tema oscuro](docs/imagenes/revisar-oscuro.png)

## Usar en Windows

Un solo archivo y tres pasos, sin Python, Git, FFmpeg, PowerShell ni permisos de administrador.
Hecho y probado en Windows 11 de 64 bits. Todavía no hay una descarga publicada: el archivo lo
entrega quien tenga el código (ver [Armar los paquetes](#armar-los-paquetes)).

1. Haz doble clic en `VideoScriptio-<versión>-instalador.exe`. No está firmado: si Windows muestra
   «Windows protegió su PC», pulsa **Más información** y **Ejecutar de todas formas**, solo si
   sabes de dónde vino.
2. Pulsa **Instalar**.
3. Abre VideoScriptio desde el escritorio o el menú Inicio.

Para actualizar, ejecuta el instalador nuevo con el programa cerrado. Para quitarlo, usa
Configuración de Windows, en Aplicaciones. Si prefieres no instalar, descomprime
`VideoScriptio-<versión>-win64.zip` y abre `VideoScriptio.exe`.

La primera vez que transcribas, VideoScriptio te ofrece bajar un modelo de voz. Es lo único que usa
internet, y solo si aceptas:

| Modelo | Descarga | Memoria medida | Tiempo por minuto de audio |
|---|---|---|---|
| **Precisa** (recomendado) | 1,6 GB | 1,9 GB | 55 a 102 s |
| **Liviana** | 486 MB | 0,9 GB | unos 22 s |

Los tiempos son de un notebook, solo con el procesador y 4 hilos, medidos en distintos días. Una
hora de video con el modelo preciso tarda entre una hora y una hora y tres cuartos.

La [guía de uso](docs/guia_de_uso.md) explica cada opción y qué hacer si algo falla.

## Privacidad

- El programa no envía tus videos, textos ni imágenes. No hay cuenta, estadísticas ni telemetría.
- **Lo que exportas puede salir del equipo** si la carpeta de destino se sincroniza; Documentos
  puede estar dentro de OneDrive. VideoScriptio avisa cuando reconoce que la carpeta está en
  OneDrive, sin impedirlo. No reconoce otros servicios.
- **Copiar para una IA** le pide a Windows que no guarde la copia en el historial del portapapeles
  ni la sincronice. Lo que pegues en otro programa o sitio queda sujeto a las reglas de ese lugar.
- Cada descarga de modelo pide permiso y se verifica antes de usarla.
- El registro guarda etapas, tiempos y códigos de error. Nunca el texto ni las rutas de tus archivos.
- Los videos se tratan como datos sin confianza. Los controles están en
  [seguridad](docs/seguridad.md). Para informar una vulnerabilidad, lee [SECURITY.md](SECURITY.md).

## Límites conocidos

- No graba, no resume, no traduce y no distingue quién habla.
- La transcripción se equivoca, sobre todo con ruido, voces superpuestas o nombres propios, y puede
  descartar sin aviso frases muy repetitivas. Revísala antes de usarla.
- La mejora de puntuación del modelo preciso solo se aplica en español, inglés y portugués.
- No guarda proyectos: lo que no exportes se pierde al cerrar.

La lista completa está en la [guía de uso](docs/guia_de_uso.md#límites-conocidos).

## Desarrollar desde el código

En PowerShell:

```powershell
winget install Git.Git
winget install astral-sh.uv
winget install Gyan.FFmpeg
```

Cierra y vuelve a abrir PowerShell. Luego, en la carpeta donde quieras guardarlo:

```powershell
git clone https://github.com/thedavidsx/videoscriptio.git
cd videoscriptio
uv sync
uv run videoscriptio
```

Comprobaciones:

```sh
uv run python tools/check.py            # todas las comprobaciones, igual que en CI
uv run python tools/check.py --rapido   # sin auditoría de dependencias; no usa red
uv run pre-commit install               # comprobaciones rápidas en cada commit
```

Revisa estilo, tipos, arquitectura, seguridad y pruebas. Las pruebas fabrican sus propios videos: no
hay material de personas en el repositorio.

VideoScriptio busca FFmpeg en `VIDEOSCRIPTIO_FFMPEG_DIR` (carpeta absoluta), en la carpeta `bin`
junto al ejecutable y en el `PATH`, en ese orden. Si la carpeta de la variable no sirve, el
ejecutable usa la suya y avisa; desde el código, donde no hay `bin`, no abre y nombra la variable.

```
src/videoscriptio/
  domain/          reglas puras: tiempo, frases, puntuación, capturas
  application/     casos de uso y puertos
  infrastructure/  FFmpeg, voz, imágenes, exportadores, archivos y seguridad
  presentation/    ventanas, componentes y temas
  bootstrap/       configuración y conexión de las piezas
tests/             unit, integration, architecture, security y e2e
```

### Armar los paquetes

`uv run python tools/build.py` deja en `dist/` el instalador y el ZIP, con su tamaño y SHA-256.
Necesita [Inno Setup 6](https://jrsoftware.org/isinfo.php) (gratis para uso no comercial) y
exactamente el FFmpeg anotado en `tools/build.py` (versión y SHA-256); con otro se detiene.
`--probar` prueba el ZIP y `--probar-instalador` el instalador, sin tocar la instalación del equipo.

| Documento | Contenido |
|---|---|
| [Arquitectura](docs/arquitectura.md) | Capas y dirección de las dependencias |
| [Decisiones](docs/decisiones.md) | Qué se decidió, por qué y con qué límites |
| [Seguridad](docs/seguridad.md) | Controles y su evidencia |
| [Calidad](docs/calidad.md) | Comprobaciones y criterio de cierre |
| [Guía de interfaz](docs/guia_ui.md) | Medidas, colores y comportamiento |
| [Inventario](docs/inventario.md) | Componentes, versiones y licencias |

## Contribuir

Abre un issue para contar un problema o una idea. Para proponer un cambio, haz un fork, crea una
rama, corre `tools/check.py` y abre un pull request. `main` está protegida: todo entra por pull
request. No subas videos ni textos de personas reales.

## Licencia

El código es [MIT](LICENSE): puedes usarlo, modificarlo y distribuirlo si conservas el aviso.

Las bibliotecas, FFmpeg e Inno Setup tienen sus propias licencias. Los paquetes que arma
`tools/build.py` incluyen componentes GPL, así que revisa el [inventario](docs/inventario.md) antes
de entregarlos a otras personas.
