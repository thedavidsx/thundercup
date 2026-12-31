"""Texto en español de cada error. La lógica solo conoce códigos."""

from __future__ import annotations

from videoscriptio.domain.errors import ErrorCode as E

MESSAGES: dict[E, str] = {
    E.SOURCE_REMOTE: "Elige un archivo guardado en este equipo. "
    "No se admiten direcciones web ni carpetas de red.",
    E.SOURCE_NOT_FOUND: "No se encontró el archivo. Revisa que siga en su carpeta.",
    E.SOURCE_NOT_REGULAR: "Eso no es un archivo de video. Elige un archivo, no una carpeta.",
    E.SOURCE_EMPTY: "El archivo está vacío.",
    E.SOURCE_NOT_READABLE: "No hay permiso para leer el archivo.",
    E.SOURCE_UNSUPPORTED: "El contenido no corresponde a un video MP4, MOV, MKV o WebM, "
    "aunque su extensión lo indique.",
    E.SOURCE_CHANGED: "El video cambió mientras se usaba. Vuelve a importarlo.",
    E.MEDIA_UNREADABLE: "El video está dañado o incompleto y no se pudo leer.",
    E.MEDIA_WITHOUT_VIDEO: "El archivo no tiene imagen de video.",
    E.MEDIA_LIMIT_EXCEEDED: "El video supera el tamaño o la duración que se puede procesar.",
    E.FRAME_UNAVAILABLE: "No se pudo obtener la imagen de ese instante.",
    E.ENGINE_MISSING: "Falta FFmpeg. Instálalo como indica la guía y vuelve a abrir VideoScriptio.",
    E.ENGINE_FOLDER_INVALID: "La carpeta indicada en la variable VIDEOSCRIPTIO_FFMPEG_DIR no "
    "tiene ffmpeg y ffprobe. Corrígela o borra la variable y vuelve a abrir VideoScriptio.",
    E.ENGINE_FAILED: "FFmpeg no pudo completar la operación.",
    E.ENGINE_TIMEOUT: "La operación tardó demasiado y se detuvo.",
    E.DESTINATION_EXISTS: "Ya hay demasiados archivos con ese nombre. Elige otro.",
    E.DESTINATION_NOT_WRITABLE: "No se pudo guardar ahí. "
    "Revisa los permisos y el espacio, o elige otra carpeta.",
    E.WORKSPACE_FAILED: "No se pudo usar la carpeta temporal de VideoScriptio.",
    E.NO_SPACE: "No hay espacio suficiente en el disco. Libera espacio y reintenta.",
    E.TOO_MANY_CAPTURES: "Con ese intervalo saldrían demasiadas imágenes. Elige uno más largo.",
    E.MODEL_MISSING: "Falta el modelo de voz. Instálalo o elige uno de tu equipo.",
    E.MODEL_INVALID: "Esa carpeta no contiene un modelo de faster-whisper completo. Debe tener "
    "model.bin, config.json, tokenizer.json, el vocabulario y, en los modelos grandes, "
    "preprocessor_config.json.",
    E.DOWNLOAD_FAILED: "No se pudo descargar el modelo. Puedes reintentar o usar uno de tu "
    "equipo. Mientras tanto puedes extraer capturas.",
    E.DOWNLOAD_OFFLINE: "No hay conexión con el sitio del modelo, o se cortó. Revisa la red y "
    "reintenta: lo que alcanzó a bajar se conserva.",
    E.DOWNLOAD_CERTIFICATE: "Se rechazó el certificado de seguridad del sitio y la descarga se "
    "detuvo. Revisa la fecha del equipo, o si tu red o tu antivirus revisan las conexiones "
    "cifradas.",
    E.DOWNLOAD_HTTP: "El sitio del modelo respondió con un error {status}. Reintenta más tarde "
    "o usa un modelo de tu equipo.",
    E.DOWNLOAD_CORRUPT: "Un archivo descargado no coincide con el modelo esperado y se descartó. "
    "Puedes reintentar o seguir con capturas.",
    E.AUDIO_UNREADABLE: "No se pudo leer el audio del video.",
    E.TRANSCRIPTION_FAILED: "El motor de voz se detuvo antes de terminar.",
    E.EXPORT_EMPTY: "No hay texto ni imágenes incluidas para exportar.",
    E.EXPORT_INVALID: "El archivo generado no pasó la comprobación y se descartó.",
    E.CANCELLED: "Proceso cancelado.",
    E.DATA_FOLDER_BLOCKED: "No se pudieron traer tus datos de la versión anterior. "
    "Cierra el programa anterior y cualquier ventana que use su carpeta de datos, y vuelve a "
    "abrir VideoScriptio. No se cambió ni se borró nada.",
    E.DATA_FOLDER_LINKED: "Tu carpeta de datos anterior es un enlace a otro lugar y "
    "VideoScriptio no lo sigue. No se cambió ni se borró nada. La guía de uso explica cómo "
    "traer tus datos.",
    E.UNEXPECTED: "Ocurrió un error inesperado. Puedes intentarlo de nuevo.",
}


def ignored_binaries(folder: str) -> str:
    """Aviso de arranque: la carpeta de FFmpeg indicada no sirvió y se usa la del programa."""
    return (
        "La carpeta de FFmpeg indicada en la variable VIDEOSCRIPTIO_FFMPEG_DIR no sirve:\n\n"
        f"{folder}\n\n"
        "VideoScriptio usará el FFmpeg que trae incluido. Puedes borrar la variable o corregirla. "
        "Este aviso no se repetirá para esa carpeta."
    )


def message(code: E, http_status: int | None = None) -> str:
    """`http_status` completa el único mensaje que lo nombra."""
    return MESSAGES[code].replace("{status}", str(http_status))
