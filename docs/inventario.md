# Inventario de componentes (S10)

Qué viaja en el paquete de Windows de VideoScriptio, con su versión y licencia, y qué dijo la
auditoría. Las versiones salen de `uv.lock` (versión fija y huellas); una prueba
(`tests/unit/test_inventory.py`) falla si cambia una y esta tabla no. Las licencias son las que
declara cada paquete en sus metadatos, leídas el 27-dic-2026. No es asesoría legal.

**Producto: VideoScriptio 0.2.4** (V1.1). Respecto de la 0.2.3, en `uv.lock` solo cambia la versión
del propio producto, y el paquete suma un instalador hecho con Inno Setup. Los dos modelos de voz no
viajan. Una prueba compara esta versión con `pyproject.toml`, `uv.lock` y
`videoscriptio.__version__`.

**El código fuente de este repositorio es MIT. Los paquetes de Windows no se publican:** incluyen
componentes con otras licencias. Entregarlo a terceros exige antes revisar la de FFmpeg (GPL, ver
más abajo) y adjuntar los avisos de cada componente.

## Paquetes de Python que se distribuyen

| Componente | Versión | Licencia | Para qué |
|---|---|---|---|
| PySide6-Essentials | 6.12.1 | LGPL-3.0 o GPL-2.0/3.0 | Interfaz (Qt) |
| PySide6-Addons | 6.12.1 | LGPL-3.0 o GPL-2.0/3.0 | Reproductor de video (Qt Multimedia) |
| shiboken6 | 6.12.1 | LGPL-3.0 o GPL-2.0/3.0 | Enlace de Qt con Python |
| faster-whisper | 1.2.1 | MIT | Transcripción |
| ctranslate2 | 4.9.5 | MIT | Motor de inferencia de faster-whisper |
| onnxruntime | 1.32.0 | MIT | Detección de voz (Silero) |
| av | 19.1.0 | BSD-3-Clause | Dependencia de faster-whisper; no se usa para leer archivos (D10) |
| tokenizers | 0.23.3 | Apache-2.0 | Texto del modelo |
| huggingface-hub | 2.8.0 | Apache-2.0 | Dependencia de faster-whisper; se fuerza modo sin conexión |
| hf-xet | 1.8.2 | Apache-2.0 | Dependencia de huggingface-hub |
| httpx2 | 2.18.2 | BSD-3-Clause | Dependencia de huggingface-hub |
| httpcore2 | 2.18.2 | BSD-3-Clause | Dependencia de huggingface-hub |
| h11 | 0.16.0 | MIT | Dependencia de httpx2 |
| anyio | 4.16.0 | MIT | Dependencia de httpx2 |
| idna | 3.22 | BSD-3-Clause | Dependencia de anyio |
| click | 8.5.1 | BSD-3-Clause | Dependencia de huggingface-hub |
| colorama | 0.4.6 | BSD | Dependencia de click y tqdm |
| tqdm | 4.70.2 | MPL-2.0 y MIT | Dependencia de huggingface-hub |
| truststore | 0.10.5 | MIT | Dependencia de huggingface-hub |
| filelock | 4.7.0 | MIT | Dependencia de huggingface-hub |
| fsspec | 2026.9.0 | BSD-3-Clause | Dependencia de huggingface-hub |
| packaging | 26.4 | Apache-2.0 o BSD-2-Clause | Dependencia de huggingface-hub |
| pyyaml | 6.0.5 | MIT | Dependencia de huggingface-hub |
| typing-extensions | 4.16.0 | PSF-2.0 | Dependencia de varios |
| charset-normalizer | 3.5.3 | MIT | Dependencia de reportlab |
| numpy | 2.5.5 | BSD-3-Clause, 0BSD, MIT, Zlib, CC0-1.0 | Imágenes y audio |
| opencv-python-headless | 5.1.0.95 | Apache-2.0 | Comparación de imágenes y JPEG |
| pillow | 13.0.0 | MIT-CMU | Lectura de imágenes para ReportLab |
| reportlab | 5.2.0 | BSD | PDF |
| flatbuffers | 26.12.11 | Apache-2.0 | Dependencia de onnxruntime |
| protobuf | 7.37.1 | BSD-3-Clause | Dependencia de onnxruntime |

## Binarios y datos que no son paquetes de Python

| Componente | Versión | Licencia | Cómo llega |
|---|---|---|---|
| FFmpeg y ffprobe | 9.0.1 (compilación `essentials_build` de gyan.dev, instalada con winget) | **GPL** (la compilación usa `--enable-gpl`, no `--enable-nonfree`) | Se copian a `bin/` desde los del equipo que arma el paquete, solo si su versión y su SHA-256 son los anotados en `tools/build.py`; no se versionan |
| Inno Setup (instalador y desinstalador) | 6.7.3 | Licencia de Inno Setup: gratis para uso no comercial | Su código viaja en `-instalador.exe` y en el desinstalador que deja; no va en el ZIP |
| Qt | 6.12.1 | LGPL-3.0 o GPL | Dentro de las ruedas de PySide6 (DLL junto al programa, enlace dinámico) |
| Copia de FFmpeg de Qt Multimedia | la de Qt 6.12.1 | LGPL-2.1 | Complemento `multimedia` de PySide6; solo reproduce archivos ya validados (D6) |
| Bibliotecas de FFmpeg de OpenCV | la de opencv-python-headless 5.1.0.95 | LGPL-2.1 | Dentro de la rueda de OpenCV; VideoScriptio no abre videos con OpenCV |
| Bibliotecas de FFmpeg de PyAV (`_internal/av.libs`) | la de av 19.1.0 (avcodec 63) | **GPL**: la carpeta incluye `libx264` y `libx265`, que son GPL | Dentro de la rueda de av; faster-whisper las importa pero VideoScriptio no las usa para leer archivos (D10). Hoy viajan: reemplazar PyAV no se ha probado con una transcripción completa |
| Python (intérprete) | 3.13 | PSF-2.0 | Lo incluye PyInstaller |
| PyInstaller (cargador) | 6.22.3 | GPL-2.0 con excepción que permite empaquetar programas con otra licencia | Solo el cargador de los `.exe`; PyInstaller no se distribuye |
| Modelo faster-whisper-small («Liviana») | revisión 536b0662… | MIT | **No viaja**: se descarga con consentimiento (D9), 486 MB |
| Modelo faster-whisper-large-v3-turbo («Precisa», recomendada) | revisión 0a363e91… | MIT | **No viaja**: se descarga con consentimiento y verificación de huellas (D20), 1,6 GB |
| Silero VAD (modelo de detección de voz) | el de faster-whisper 1.2.1 | MIT | Dentro de la rueda de faster-whisper |
| Bitstream Vera y Vera Bold | la de reportlab 5.2.0 | Licencia libre de Bitstream Vera (se puede incrustar y redistribuir; no se vende sola) | Dentro de reportlab; se incrusta en el PDF (D15) |
| Icono y logotipo de VideoScriptio | 1 | Propios del proyecto | `presentation/resources` |

Tipografía de la interfaz: Segoe UI, o la que haya en el equipo (`DM Sans`, `Noto Sans`, `DejaVu
Sans`). No se distribuye ninguna.

## Qué implica cada licencia

- **FFmpeg.** El que se copia a `bin/` fue compilado con `--enable-gpl` (la compilación de Gyan
  lo está), y las bibliotecas de PyAV traen `libx264` y `libx265`: el paquete lleva dos
  conjuntos de FFmpeg bajo GPL. VideoScriptio ejecuta `bin/` como programa aparte, sin enlazarlo, y
  no usa las de PyAV; aun así, entregar el paquete obliga a ofrecer el código fuente de esas
  compilaciones. Por eso es solo para uso propio. No se verificó el texto exacto de cada licencia
  dentro de las DLL: la clasificación sale de los metadatos de los paquetes y de lo que contiene
  la carpeta.
- **Qt.** LGPL-3.0: el enlace es dinámico (DLL), así que se puede reemplazar. Entregar el paquete
  exige adjuntar el texto de la licencia y los avisos.
- **tqdm.** MPL-2.0: archivo por archivo; no se modificó.
- **Inno Setup.** Su autor pide una licencia comercial para uso comercial; el uso no comercial es
  gratis. Antes de entregar el instalador en un contexto comercial hay que comprarla o dejar solo
  el ZIP.
- **Modelo.** MIT; el modelo no se redistribuye, lo baja cada persona.

## Auditoría de dependencias

Comando: `uv run python tools/audit.py` (`pip-audit` sobre `uv export --frozen --no-dev` con
`--require-hashes`; solo lo que se distribuye). Última corrida: 28-dic-2026, con red: sin
vulnerabilidades conocidas fuera de la aceptada. Corre con cada cambio y, desde que el flujo
semanal esté en la rama principal, una vez por semana.

| Hallazgo | Paquete | Estado | Vale hasta |
|---|---|---|---|
| CVE-2026-137940 | pillow 13.0.0 | **Aceptado** | 2027-01-15 |

CVE-2026-137940 no tenía versión corregida publicada al 27-dic-2026. Afecta a `ImageMath` y a
TIFF manipulados. VideoScriptio no usa `ImageMath`, no importa Pillow directamente y ReportLab solo
le entrega JPEG que genera el propio programa (`infrastructure/exporters/pdf.py`). La excepción
está en `tools/audit.py`, solo para ese identificador, con su motivo y su vencimiento: pasada esa
fecha la auditoría falla aunque no haya otro hallazgo. Cuando se publique Pillow 13.1.0 se actualiza
y se quita la excepción.

Fuera de la auditoría: las herramientas de desarrollo (pytest, ruff, mypy, PyInstaller…) no viajan.
`pip-audit` no revisa FFmpeg, Qt ni las bibliotecas nativas que traen las ruedas: **no hay
auditoría de vulnerabilidades para ellas**. FFmpeg decodifica archivos que no controlamos (D2);
conviene mantenerlo actualizado.
