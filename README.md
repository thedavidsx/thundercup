<p align="center"><img src="src/videoscriptio/presentation/resources/logo.svg" width="110" alt=""></p>

<h1 align="center">VideoScriptio</h1>

<p align="center">Convierte un video de tu computador en texto, imágenes y documentos.<br>
Todo se procesa en tu equipo: sin cuenta y sin subir nada.</p>

![Etapa Revisar: el video, su transcripción con tiempos y las capturas](docs/imagenes/revisar-claro.png)

## Para qué sirve

Tienes la grabación de una reunión, una clase o un tutorial y necesitas lo que se dijo y lo que se
mostró. VideoScriptio te entrega:

- **La transcripción**, en frases completas y con el minuto de cada una.
- **Capturas** de los momentos en que cambia la pantalla, cada cierto tiempo o donde tú elijas.
- **Documentos** con todo en orden: PDF, Markdown, TXT, subtítulos SRT, imágenes PNG o un ZIP.
- **Texto listo para una IA**, en párrafos con su tiempo, para pegarlo donde quieras.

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

## Instalar

Por ahora se ejecuta desde el código. Está hecho y probado en Windows 11 de 64 bits. En PowerShell:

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

La primera vez que transcribas, VideoScriptio te ofrece bajar un modelo de voz. Es lo único que usa
internet, y solo si aceptas:

| Modelo | Descarga | Memoria medida | Tiempo por minuto de audio |
|---|---|---|---|
| **Precisa** (recomendado) | 1,6 GB | 1,9 GB | 55 a 85 s |
| **Liviana** | 486 MB | 0,9 GB | unos 22 s |

Los tiempos son de un notebook, solo con el procesador y 4 hilos. Una hora de video con el modelo
preciso tarda entre una hora y una hora y media.

La [guía de uso](docs/guia_de_uso.md) explica cada opción y qué hacer si algo falla.

## Privacidad

- Tus videos, textos e imágenes no salen del equipo. No hay cuenta, estadísticas ni telemetría.
- Cada descarga de modelo pide permiso y se verifica antes de usarla.
- El registro guarda etapas, tiempos y códigos de error. Nunca el texto ni las rutas de tus archivos.
- Los videos se tratan como datos sin confianza. Los controles están en
  [seguridad](docs/seguridad.md).

## Qué no hace

- No graba, no resume, no traduce y no distingue quién habla.
- La transcripción se equivoca, sobre todo con ruido, voces superpuestas o nombres propios. Revísala
  antes de usarla.
- La mejora de puntuación del modelo preciso funciona en español, inglés y portugués.

## Desarrollo

```sh
uv run python tools/check.py            # todas las comprobaciones, igual que en CI
uv run python tools/check.py --rapido   # sin auditoría de dependencias; no usa red
uv run pre-commit install               # comprobaciones rápidas en cada commit
```

Revisa estilo, tipos, arquitectura, seguridad y pruebas. Las pruebas fabrican sus propios videos: no
hay material de personas en el repositorio.

VideoScriptio busca FFmpeg en `VIDEOSCRIPTIO_FFMPEG_DIR` (carpeta absoluta), en la carpeta `bin`
junto al ejecutable y en el `PATH`, en ese orden.

```
src/videoscriptio/
  domain/          reglas puras: tiempo, frases, puntuación, capturas
  application/     casos de uso y puertos
  infrastructure/  FFmpeg, voz, imágenes, exportadores, archivos y seguridad
  presentation/    ventanas, componentes y temas
  bootstrap/       configuración y conexión de las piezas
tests/             unit, integration, architecture, security y e2e
```

Para armar el ejecutable de Windows: `uv run python tools/build.py`.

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

Las bibliotecas y FFmpeg tienen sus propias licencias. El ejecutable que arma `tools/build.py`
incluye componentes GPL, así que revisa el [inventario](docs/inventario.md) antes de entregarlo a
otras personas.
