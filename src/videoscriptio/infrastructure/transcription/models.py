"""S08: los modelos de voz. Origen aprobado, revisión fija y contenido verificado."""

from __future__ import annotations

import contextlib
import hashlib
import json
import shutil
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from videoscriptio.application.ports.jobs import Cancellation
from videoscriptio.application.ports.transcription import InstalledModel, ModelOffer
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.infrastructure.filesystem.migration import is_link
from videoscriptio.infrastructure.filesystem.preferences import JsonPreferences
from videoscriptio.infrastructure.filesystem.workspace import FREE_MARGIN, storage_error

_CHOICE = "speech_model_choice"  # clave de un modelo propio de VideoScriptio, o FOLDER
_FOLDER = "speech_model_folder"  # carpeta que la persona eligió
_SPEED = "speech_speed_"
_CHUNK = 1024 * 1024
FOLDER = "folder"
# Desde Whisper large-v3 el modelo usa 128 bandas y 100 idiomas. Sin preprocessor_config.json el
# motor supone 80 y transcribe mal sin avisar.
_LANGUAGES_WITH_128_BANDS = 100


@dataclass(frozen=True, slots=True)
class ModelFile:
    """`sha256` para archivos LFS. Los pequeños se publican con su huella de objeto de Git."""

    name: str
    size: int
    sha256: str = ""
    git_blob: str = ""


@dataclass(frozen=True, slots=True)
class ModelSpec:
    name: str
    repository: str
    revision: str
    files: tuple[ModelFile, ...]
    key: str = "model"
    license: str = ""
    recommended: bool = False

    @property
    def size(self) -> int:
        return sum(file.size for file in self.files)

    def url(self, file: ModelFile) -> str:
        return f"https://huggingface.co/{self.repository}/resolve/{self.revision}/{file.name}"


# Datos publicados por la API de Hugging Face para esa revisión; ver D9 y D20 en
# docs/decisiones.md.
PRECISE = ModelSpec(
    name="Whisper large-v3 turbo",
    repository="mobiuslabsgmbh/faster-whisper-large-v3-turbo",
    revision="0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf",
    files=(
        ModelFile("config.json", 2263, git_blob="0351d1d6870005e865747b781b5d7c23ea0459cd"),
        ModelFile(
            "preprocessor_config.json", 340, git_blob="931c77a740890c46365c7ae0c9d350ba3cca908f"
        ),
        ModelFile("tokenizer.json", 2710337, git_blob="17456db595adc78a973f97d69d8cb50bc87c0b1c"),
        ModelFile("vocabulary.json", 1068114, git_blob="0adcd01e7c237205d593b707e66dd5d7bc785d2d"),
        ModelFile(
            "model.bin",
            1617884929,
            sha256="e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da",
        ),
    ),
    key="precise",
    license="MIT",
    recommended=True,
)
SMALL = ModelSpec(
    name="Whisper small",
    repository="Systran/faster-whisper-small",
    revision="536b0662742c02347bc0e980a01041f333bce120",
    files=(
        ModelFile("config.json", 2370, git_blob="e5047537059bd8f182d9ca64c470201585015187"),
        ModelFile("vocabulary.txt", 459861, git_blob="c9074644d9d1205686f16d411564729461324b75"),
        ModelFile("tokenizer.json", 2203239, git_blob="7818adb6de9fa3064d3ff81226fdd675be1f6344"),
        ModelFile(
            "model.bin",
            483546902,
            sha256="3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671",
        ),
    ),
    key="small",
    license="MIT",
)
MODELS = (PRECISE, SMALL)


class Downloader(Protocol):
    def fetch(
        self,
        url: str,
        consume: Callable[[bytes], None],
        offset: int = 0,
        restart: Callable[[], None] = lambda: None,
    ) -> None:
        """Entrega desde `offset`; si no puede, llama a `restart` y entrega todo."""
        ...


def _fingerprint(file: ModelFile) -> tuple[hashlib._Hash, str]:
    """La huella vacía que corresponde al archivo y el valor que debe dar."""
    if file.sha256:
        return hashlib.sha256(), file.sha256
    # Git usa SHA-1. Aquí confirma que es el objeto de la revisión fijada.
    digest = hashlib.sha1(b"blob %d\0" % file.size, usedforsecurity=False)
    return digest, file.git_blob


def _saved(path: Path, file: ModelFile) -> int:
    """Cuánto del archivo ya está en disco. Uno más largo de lo esperado no sirve."""
    size = path.stat().st_size if path.is_file() else 0
    return size if size <= file.size else 0


def _open_partial(folder: Path) -> None:
    """S05: la carpeta de un intento anterior se usa solo si es de verdad, y sin enlaces dentro."""
    folder.mkdir(parents=True, exist_ok=True)
    if is_link(folder):
        raise VideoScriptioError(ErrorCode.WORKSPACE_FAILED)
    for item in folder.iterdir():
        if is_link(item):
            item.unlink()


def missing_files(folder: Path) -> tuple[str, ...]:
    """Lo que le falta a la carpeta para servir de modelo, con los nombres que ve la persona.

    Exige tokenizer.json, porque sin él el motor lo pediría por red, y preprocessor_config.json
    cuando el modelo es de los de 128 bandas.
    """
    missing: list[str] = []
    config: object = None
    with contextlib.suppress(OSError, ValueError):
        config = json.loads((folder / "config.json").read_bytes()[: 1024 * 1024])
    if not isinstance(config, dict):
        missing.append("config.json")
    if not any((folder / f"vocabulary.{ext}").is_file() for ext in ("txt", "json")):
        missing.append("vocabulary.json (o vocabulary.txt)")
    if not (folder / "tokenizer.json").is_file():
        missing.append("tokenizer.json")
    model = folder / "model.bin"
    if not model.is_file() or model.stat().st_size <= 1024:
        missing.append("model.bin")
    needs = isinstance(config, dict) and _needs_preprocessor(config)
    if needs and not (folder / "preprocessor_config.json").is_file():
        missing.append("preprocessor_config.json")
    return tuple(missing)


def _needs_preprocessor(config: dict[object, object]) -> bool:
    languages = config.get("lang_ids")
    return isinstance(languages, list) and len(languages) >= _LANGUAGES_WITH_128_BANDS


def is_model_folder(folder: Path) -> bool:
    return not missing_files(folder)


def _matches(folder: Path, spec: ModelSpec) -> bool:
    """Tamaño y huella de los archivos pequeños; de `model.bin`, solo el tamaño.

    Leer 1,6 GB para confirmarlo tardaría y la carpeta es de la persona, no una descarga.
    """
    for file in spec.files:
        path = folder / file.name
        try:
            if not path.is_file() or path.stat().st_size != file.size:
                return False
            if file.git_blob:
                digest, expected = _fingerprint(file)
                digest.update(path.read_bytes())
                if digest.hexdigest() != expected:
                    return False
        except OSError:
            return False
    return True


def recognize(folder: Path, specs: Sequence[ModelSpec]) -> ModelSpec | None:
    """El modelo del catálogo al que corresponde una carpeta propia, o None."""
    return next((spec for spec in specs if _matches(folder, spec)), None)


class LocalSpeechModels:
    def __init__(
        self,
        root: Path,
        specs: Sequence[ModelSpec],
        preferences: JsonPreferences,
        downloader: Downloader,
    ) -> None:
        self._root = root
        self._specs = tuple(specs)
        self._preferences = preferences
        self._downloader = downloader

    def _own_folder(self, spec: ModelSpec) -> Path:
        short = spec.repository.rsplit("/", 1)[-1]
        return self._root / f"{short}-{spec.revision[:8]}"

    def _spec(self, key: str) -> ModelSpec:
        return next(spec for spec in self._specs if spec.key == key)

    def _own(self, spec: ModelSpec) -> InstalledModel | None:
        folder = self._own_folder(spec)
        return InstalledModel(spec.name, str(folder), spec.key) if is_model_folder(folder) else None

    def _custom(self) -> InstalledModel | None:
        chosen = self._preferences.get(_FOLDER)
        if chosen and is_model_folder(Path(chosen)):
            return self._described(chosen)
        return None

    def _described(self, folder: str) -> InstalledModel:
        """Una carpeta de la persona. Si es un modelo del catálogo, con su nombre y su clave."""
        spec = recognize(Path(folder), self._specs)
        if spec is None:
            return InstalledModel(Path(folder).name, folder)
        return InstalledModel(spec.name, folder, spec.key)

    def installed(self) -> InstalledModel | None:
        """El elegido si sirve. Si no, el propio de la persona y luego el más preciso."""
        choice = self._preferences.get(_CHOICE)
        known = choice != FOLDER and any(spec.key == choice for spec in self._specs)
        if known and (own := self._own(self._spec(choice))):
            return own
        if (custom := self._custom()) is not None:
            return custom
        return next((own for spec in self._specs if (own := self._own(spec))), None)

    def offers(self) -> tuple[ModelOffer, ...]:
        return tuple(
            ModelOffer(
                key=spec.key,
                name=spec.name,
                origin=f"huggingface.co/{spec.repository}",
                size_bytes=spec.size,
                location=str(self._own_folder(spec)),
                license=spec.license,
                installed=self._own(spec) is not None,
                recommended=spec.recommended,
            )
            for spec in self._specs
        )

    def choose(self, key: str) -> InstalledModel:
        own = self._own(self._spec(key)) if any(s.key == key for s in self._specs) else None
        if own is None:
            raise VideoScriptioError(ErrorCode.MODEL_MISSING)
        self._preferences.set(_CHOICE, key)
        return own

    def missing_files(self, folder: str) -> tuple[str, ...]:
        path = Path(folder)
        if not path.is_absolute() or folder.startswith(("\\\\", "//")):
            return ("una carpeta de este equipo",)
        return missing_files(path)

    def use_folder(self, folder: str) -> InstalledModel:
        if self.missing_files(folder):
            raise VideoScriptioError(ErrorCode.MODEL_INVALID)
        self._preferences.set(_FOLDER, folder)
        self._preferences.set(_CHOICE, FOLDER)
        return self._described(folder)

    def speed(self, key: str) -> float | None:
        try:
            value = float(self._preferences.get(_SPEED + key))
        except ValueError:
            return None
        return value if 0 < value < 100_000 else None

    def record_speed(self, key: str, seconds_per_minute: float) -> None:
        if any(spec.key == key for spec in self._specs) and seconds_per_minute > 0:
            self._preferences.set(_SPEED + key, f"{seconds_per_minute:.2f}")

    def install(
        self, key: str, on_progress: Callable[[float], None], cancellation: Cancellation
    ) -> None:
        """Descarga a una carpeta parcial y la publica solo si todo coincide.

        Si falla, la parcial se queda para retomarla; si la persona cancela, se borra.
        """
        spec = self._spec(key)
        target = self._own_folder(spec)
        partial = target.with_suffix(".parcial")
        cancelled = False
        try:
            _open_partial(partial)
            pending = spec.size - sum(_saved(partial / file.name, file) for file in spec.files)
            if shutil.disk_usage(partial).free < pending + FREE_MARGIN:
                raise VideoScriptioError(ErrorCode.NO_SPACE)
            received = 0

            def advance(size: int) -> None:
                nonlocal received
                cancellation.check()
                received += size
                on_progress(received / spec.size)

            for file in spec.files:
                cancellation.check()
                self._download(spec, file, partial / file.name, advance)
            shutil.rmtree(target, ignore_errors=True)
            partial.rename(target)
            self._preferences.set(_CHOICE, key)
        except VideoScriptioError as error:
            cancelled = error.code is ErrorCode.CANCELLED
            raise
        except OSError as error:
            raise storage_error(error) from error
        finally:
            if cancelled:
                shutil.rmtree(partial, ignore_errors=True)
            else:
                with contextlib.suppress(OSError):
                    partial.rmdir()  # solo si no quedó nada que retomar

    def _download(
        self, spec: ModelSpec, file: ModelFile, target: Path, advance: Callable[[int], None]
    ) -> None:
        """Completa un archivo, desde cero o desde donde quedó, y comprueba la huella del total."""
        digest, expected = _fingerprint(file)
        size = 0

        def start_over() -> None:
            nonlocal digest, size
            advance(-size)
            digest, size = _fingerprint(file)[0], 0

        if _saved(target, file):
            with target.open("rb") as saved:
                while chunk := saved.read(_CHUNK):
                    digest.update(chunk)
                    size += len(chunk)
                    advance(len(chunk))
            if size == file.size:
                if digest.hexdigest() == expected:
                    return
                start_over()  # alguien lo alteró: se descarta y se baja de nuevo
        try:
            with target.open("ab" if size else "wb") as output:

                def consume(chunk: bytes) -> None:
                    nonlocal size
                    size += len(chunk)
                    if size > file.size:
                        raise VideoScriptioError(ErrorCode.DOWNLOAD_CORRUPT)
                    digest.update(chunk)
                    output.write(chunk)
                    advance(len(chunk))

                def restart() -> None:
                    output.seek(0)
                    output.truncate()
                    start_over()

                self._downloader.fetch(spec.url(file), consume, size, restart)
            if size != file.size or digest.hexdigest() != expected:
                raise VideoScriptioError(ErrorCode.DOWNLOAD_CORRUPT)
        except VideoScriptioError as error:
            if error.code is ErrorCode.DOWNLOAD_CORRUPT:
                target.unlink()
            raise
