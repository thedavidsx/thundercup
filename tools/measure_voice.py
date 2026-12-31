"""Compara modelos y ajustes de voz sobre un audio con texto de referencia.

Entrega, por cada modelo y ajuste: errores por palabra, aciertos de comas, puntos y signos de
pregunta, cómo se sostiene la puntuación a lo largo del audio, tiempo por minuto de audio y memoria.
También prueba silencio y música (no debe salir texto) y que el ejemplo de estilo no aparezca.

    uv run python tools/measure_voice.py --voces
    uv run python tools/measure_voice.py --sintetizar CARPETA [--descargar] [--informe RUTA.md]
    uv run python tools/measure_voice.py AUDIO REFERENCIA.txt [--modelos precise,small]
    uv run python tools/measure_voice.py --comparar VIDEO_O_AUDIO --fragmento 60:180 \\
        --salida CARPETA [--modelo CARPETA_DEL_MODELO_PRECISO] [--palabras "Nombre Uno, Nombre Dos"]

El audio de las mediciones es sintético (voz de Windows leyendo `tools/medicion/referencia_es.txt`)
o de licencia libre: nunca un video de una persona. Con `--descargar` baja el modelo que falte con
el instalador del producto, con su origen fijo y sus huellas; sin ese permiso no usa la red.

`--modelo` usa el modelo preciso de una carpeta propia, al medir y al comparar.

La carpeta de datos de la persona solo se lee, para aprovechar los modelos ya instalados: nunca se
crea ni se cambia. Lo que se descarga queda en `--descargas` (por defecto, una carpeta temporal).

`--comparar` es para que cada persona mire sus propios resultados, sin referencia: transcribe un
tramo de hasta 3 minutos de su video con el modelo preciso y deja en `--salida` un
`comparacion.txt` legible con el texto de cada ajuste. El tramo se extrae a una carpeta temporal
que se borra al terminar; nada se imprime en pantalla ni sale del equipo.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import wave
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))

from measure_captures import peak_memory_mb

from videoscriptio.application.exports.ai_text import build_ai_text
from videoscriptio.application.synchronization.cancellation import CancellationSource
from videoscriptio.application.transcription.manage_model import ManageSpeechModel
from videoscriptio.bootstrap.settings import Settings, load_settings
from videoscriptio.domain.phrases import RawWord, group_phrases
from videoscriptio.domain.voice_prompt import echoes_example, example_for
from videoscriptio.infrastructure.filesystem.preferences import JsonPreferences
from videoscriptio.infrastructure.logging.events import LoggingJournal
from videoscriptio.infrastructure.media.binaries import locate_binaries
from videoscriptio.infrastructure.media.process import ProcessRunner, _environment
from videoscriptio.infrastructure.transcription.download import HttpsDownloader
from videoscriptio.infrastructure.transcription.models import MODELS, LocalSpeechModels, recognize

REFERENCE = Path(__file__).parent / "medicion" / "referencia_es.txt"
# Lo que se descargue para medir va aquí, nunca en la carpeta de datos de la persona.
DOWNLOADS = Path(tempfile.gettempdir()) / "videoscriptio-medicion"
RATE = 16_000
SETTINGS = {
    "actual": {"style": False, "continuity": False},
    "estilo": {"style": True, "continuity": False},
    "estilo+continuidad": {"style": True, "continuity": True},
    # El ejemplo va como `initial_prompt` al arrancar y al retomar sin contexto, no en hotwords.
    # Con vigilancia de la puntuación (T13). La continuidad sola ya no existe: el proceso de voz la
    # descarta cuando no hay ejemplo, así que sería otro nombre para «actual».
    "continuidad+arranque": {"style": False, "continuity": True, "opening": True},
}
COMPARE_SETTINGS = ("actual", "continuidad+arranque")
MAX_COMPARE_S = 180
MARKS = {",": "coma", ".": "punto", "?": "pregunta"}
_TOKEN = re.compile(r"[^\W_]+(?:['’][^\W_]+)*[^\w\s]*", re.UNICODE)
_SENTENCE_FINAL = re.compile(r"[.?!…]$")
_VOICE_SCRIPT = """
param([string]$Reference, [string]$Output, [string]$Culture = 'es', [switch]$List)
Add-Type -AssemblyName System.Speech
$speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voices = $speaker.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo }
if ($List) { $voices | ForEach-Object { "$($_.Name) [$($_.Culture.Name)]" }; exit 0 }
$voice = $voices | Where-Object { $_.Culture.Name -like "$Culture-*" } | Select-Object -First 1
if (-not $voice) { exit 3 }
$speaker.SelectVoice($voice.Name)
$speaker.SetOutputToWaveFile($Output)
$speaker.Speak([System.IO.File]::ReadAllText($Reference, [System.Text.Encoding]::UTF8))
$speaker.Dispose()
Write-Output $voice.Name
"""


# --- métricas (funciones puras, con pruebas)


@dataclass(frozen=True, slots=True)
class Token:
    word: str  # sin signos, en minúsculas y con tildes: una tilde mal puesta es un error
    marks: str  # los signos que lo siguen pegados


def tokenize(text: str) -> list[Token]:
    tokens = []
    for raw in _TOKEN.findall(unicodedata.normalize("NFC", text)):
        word = raw.rstrip(".,;:!?…)»\"'”’")
        marks = raw[len(word) :]
        if word:
            tokens.append(Token(word.casefold(), marks))
    return tokens


def align(reference: list[str], hypothesis: list[str]) -> list[tuple[int | None, int | None]]:
    """Alineación de edición mínima: pares (i, j); None donde falta o sobra una palabra."""
    rows, cols = len(reference) + 1, len(hypothesis) + 1
    cost = np.zeros((rows, cols), dtype=np.int32)
    cost[:, 0] = np.arange(rows)
    cost[0, :] = np.arange(cols)
    for i in range(1, rows):
        for j in range(1, cols):
            same = reference[i - 1] == hypothesis[j - 1]
            cost[i, j] = min(
                cost[i - 1, j - 1] + (0 if same else 1),
                cost[i - 1, j] + 1,
                cost[i, j - 1] + 1,
            )
    pairs: list[tuple[int | None, int | None]] = []
    i, j = rows - 1, cols - 1
    while i > 0 or j > 0:
        if i > 0 and j > 0:
            step = 0 if reference[i - 1] == hypothesis[j - 1] else 1
            if cost[i, j] == cost[i - 1, j - 1] + step:
                pairs.append((i - 1, j - 1))
                i, j = i - 1, j - 1
                continue
        if i > 0 and cost[i, j] == cost[i - 1, j] + 1:
            pairs.append((i - 1, None))
            i -= 1
        else:
            pairs.append((None, j - 1))
            j -= 1
    return pairs[::-1]


def word_error_rate(reference: list[Token], hypothesis: list[Token]) -> float:
    pairs = align([t.word for t in reference], [t.word for t in hypothesis])
    errors = sum(
        1 for i, j in pairs if i is None or j is None or reference[i].word != hypothesis[j].word
    )
    return errors / max(1, len(reference))


@dataclass(slots=True)
class MarkScore:
    expected: int = 0  # signos de la referencia
    produced: int = 0  # signos del resultado
    hits: int = 0  # signos en la misma palabra que la referencia

    @property
    def recall(self) -> float | None:
        return self.hits / self.expected if self.expected else None

    @property
    def precision(self) -> float | None:
        return self.hits / self.produced if self.produced else None


def _kind(marks: str) -> set[str]:
    found = set()
    if "," in marks:
        found.add(",")
    if any(c in marks for c in ".…!"):
        found.add(".")
    if "?" in marks:
        found.add("?")
    return found


def punctuation(
    reference: list[Token], hypothesis: list[Token], parts: int = 4
) -> tuple[dict[str, MarkScore], list[float | None]]:
    """Aciertos por signo y, aparte, los aciertos de comas y puntos en cada cuarto del audio.

    Un signo cuenta como acierto si cae en la misma palabra (alineada) que en la referencia.
    """
    scores = {mark: MarkScore() for mark in MARKS}
    pairs = align([t.word for t in reference], [t.word for t in hypothesis])
    matched_hyp = {j: i for i, j in pairs if i is not None and j is not None}
    for token in reference:
        for mark in _kind(token.marks):
            scores[mark].expected += 1
    for token in hypothesis:
        for mark in _kind(token.marks):
            scores[mark].produced += 1
    expected_by_part = [0] * parts
    hits_by_part = [0] * parts
    for j, i in matched_hyp.items():
        want, got = _kind(reference[i].marks), _kind(hypothesis[j].marks)
        for mark in want & got:
            scores[mark].hits += 1
        part = min(parts - 1, i * parts // max(1, len(reference)))
        hits_by_part[part] += len((want & got) - {"?"})
    for i, token in enumerate(reference):
        part = min(parts - 1, i * parts // max(1, len(reference)))
        expected_by_part[part] += len(_kind(token.marks) - {"?"})
    by_part = [h / e if e else None for h, e in zip(hits_by_part, expected_by_part, strict=True)]
    return scores, by_part


# --- audio


def prepare(
    source: Path,
    target: Path,
    settings: Settings,
    start_s: float | None = None,
    length_s: float | None = None,
) -> float:
    """WAV mono de 16 kHz, como el que recibe el motor en el producto. Devuelve los segundos.

    Con `start_s` y `length_s` extrae solo ese tramo.
    """
    binaries = locate_binaries(
        settings.configured_binaries, settings.bundled_binaries, settings.search_path
    )
    cut = [] if start_s is None else ["-ss", f"{start_s:g}", "-t", f"{length_s:g}"]
    ProcessRunner().run(
        [str(binaries.ffmpeg), "-v", "error", "-y", *cut, "-i", str(source), "-vn", "-ac", "1",
         "-ar", str(RATE), "-c:a", "pcm_s16le", str(target)],
        timeout_s=600, max_output=100_000,
    )  # fmt: skip
    with wave.open(str(target)) as wav:
        return wav.getnframes() / wav.getframerate()


def powershell(*arguments: str) -> subprocess.CompletedProcess[str]:
    script = Path(tempfile.mkdtemp()) / "voz.ps1"
    script.write_text(_VOICE_SCRIPT, "utf-8-sig")
    return subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",  # noqa: S607
         "-File", str(script), *arguments],
        capture_output=True, text=True, timeout=1800, check=False,
    )  # fmt: skip


def list_voices() -> None:
    result = powershell("-List")
    print(result.stdout.strip() or "No se encontraron voces de Windows.")


def synthesize(folder: Path, settings: Settings) -> tuple[Path, Path]:
    """Lee la referencia con una voz en español de Windows. Falla si no hay ninguna."""
    if sys.platform != "win32":
        raise SystemExit("La síntesis usa la voz de Windows: pasa un audio de licencia libre.")
    folder.mkdir(parents=True, exist_ok=True)
    reference = folder / "referencia_es.txt"
    reference.write_text(REFERENCE.read_text("utf-8"), "utf-8")
    raw = folder / "voz_original.wav"
    result = powershell("-Reference", str(reference), "-Output", str(raw))
    if result.returncode == 3:
        raise SystemExit("Windows no tiene una voz en español instalada (--voces las lista).")
    if result.returncode:
        raise SystemExit("No se pudo sintetizar el audio de prueba.")
    print(f"Voz usada: {result.stdout.strip()}")
    audio = folder / "voz.wav"
    prepare(raw, audio, settings)
    return audio, reference


def write_wav(path: Path, samples: np.ndarray) -> None:
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(RATE)
        wav.writeframes((np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes())


def add_noise(source: Path, target: Path, snr_db: float) -> None:
    """Mezcla ruido blanco con la voz a la relación señal-ruido pedida (habla menos limpia)."""
    with wave.open(str(source)) as wav:
        voice = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16) / 32768
    level = float(np.sqrt(np.mean(voice**2))) / 10 ** (snr_db / 20)
    noise = np.random.default_rng(11).normal(0, level, len(voice))
    write_wav(target, voice + noise)


def controls(folder: Path) -> dict[str, Path]:
    """Silencio y música sintética, de 40 s cada uno: no deben producir texto."""
    time_axis = np.arange(40 * RATE) / RATE
    generator = np.random.default_rng(3)
    chords = [
        (261.6, 329.6, 392.0),
        (220.0, 261.6, 329.6),
        (246.9, 293.7, 370.0),
        (196.0, 246.9, 293.7),
    ]
    music = np.zeros_like(time_axis)
    for index, notes in enumerate(chords * 4):
        start, end = index * 2.5, (index + 1) * 2.5
        window = (time_axis >= start) & (time_axis < end)
        moment = time_axis[window]
        envelope = np.exp(-(moment - start) * 0.8)
        for note in notes:
            tone = np.sin(2 * np.pi * note * moment) + 0.4 * np.sin(4 * np.pi * note * moment)
            music[window] += 0.12 * envelope * tone
    paths = {"silencio": folder / "silencio.wav", "música": folder / "musica.wav"}
    write_wav(paths["silencio"], generator.normal(0, 0.0005, len(time_axis)))
    write_wav(paths["música"], music + generator.normal(0, 0.002, len(time_axis)))
    return paths


# --- ejecución del proceso de voz (mismo contrato que usa el producto)


@dataclass(slots=True)
class Run:
    words: list[RawWord] = field(default_factory=list)
    seconds: float = 0.0
    memory_mb: int = 0
    language: str = ""
    error: str = ""

    @property
    def text(self) -> str:
        return "".join(word.text for word in self.words)


def _child_memory_mb(process: subprocess.Popen[bytes]) -> int:
    """Memoria máxima del proceso hijo. En Windows se lee con psapi mientras vive."""
    if sys.platform != "win32":
        import resource

        return resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024

    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
        ]  # fmt: skip

    class Entry(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260),
        ]  # fmt: skip

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel.OpenProcess.restype = wintypes.HANDLE
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    psapi.GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(Counters),
        wintypes.DWORD,
    ]
    # El python de un entorno virtual en Windows es un lanzador que crea el proceso real:
    # se mide todo el árbol y se toma el mayor.
    parents: dict[int, int] = {}
    snapshot = kernel.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    entry = Entry()
    entry.dwSize = ctypes.sizeof(entry)
    more = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
    while more:
        parents[entry.th32ProcessID] = entry.th32ParentProcessID
        more = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    kernel.CloseHandle(snapshot)
    tree, grew = {process.pid}, True
    while grew:
        found = {pid for pid, parent in parents.items() if parent in tree} - tree
        tree |= found
        grew = bool(found)
    peak = 0
    for pid in tree:
        handle = kernel.OpenProcess(0x1000 | 0x0010, False, pid)  # consulta + lectura
        if not handle:
            continue
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        if psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
            peak = max(peak, counters.PeakWorkingSetSize)
        kernel.CloseHandle(handle)
    return peak // (1024 * 1024)


def run_worker(
    settings: Settings, wav: Path, folder: str, options: dict[str, object], threads: int
) -> Run:
    """Lanza el proceso de voz como lo hace el producto y lee sus palabras."""
    config = wav.with_name("ajustes_medicion.json")
    config.write_text(json.dumps({"threads": threads, **options}), "utf-8")
    command = [*settings.voice_worker, str(wav), folder, str(config)]
    run, memory = Run(), [0]
    started = time.monotonic()
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL,
        env=_environment(),
    )
    stop = threading.Event()

    def watch() -> None:
        while not stop.wait(0.25):
            memory[0] = max(memory[0], _child_memory_mb(process))

    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    for line in process.stdout or ():
        message = json.loads(line)
        if message["kind"] == "word":
            run.words.append(RawWord(message["start"], message["end"], message["text"]))
            run.language = message["language"] or run.language
        elif message["kind"] == "error":
            run.error = message["code"]
    memory[0] = max(memory[0], _child_memory_mb(process))
    process.wait()
    stop.set()
    watcher.join()
    run.seconds, run.memory_mb = time.monotonic() - started, memory[0]
    if process.returncode:
        run.error = run.error or f"código {process.returncode}"
    config.unlink(missing_ok=True)
    return run


# --- modelos


def _speech_models(data_dir: Path) -> ManageSpeechModel:
    preferences = JsonPreferences(data_dir / "preferencias.json")
    return ManageSpeechModel(
        LocalSpeechModels(data_dir / "modelos", MODELS, preferences, HttpsDownloader()),
        LoggingJournal(),
    )


def available_models(
    settings: Settings, keys: list[str], download: bool, downloads: Path = DOWNLOADS
) -> dict[str, tuple[str, str]]:
    """key -> (nombre, carpeta). Descarga con el instalador del producto solo si se permitió.

    Los modelos de la persona solo se leen; lo que se baje queda en `downloads`.
    """
    person, own = _speech_models(settings.data_dir), _speech_models(downloads)
    found: dict[str, tuple[str, str]] = {}
    for key in keys:
        offers = [o for manage in (person, own) for o in manage.offers() if o.key == key]
        if not offers:
            print(f"No existe el modelo «{key}».")
            continue
        offer = next((o for o in offers if o.installed), offers[-1])
        if not offer.installed:
            if not download:
                megabytes = offer.size_bytes // 1_000_000
                print(f"{offer.name} no está instalado; --descargar lo baja ({megabytes} MB).")
                continue
            print(f"Descargando {offer.name} desde {offer.origin} ...", flush=True)
            last = [-1]

            def progress(fraction: float, last: list[int] = last) -> None:
                if int(fraction * 10) != last[0]:
                    last[0] = int(fraction * 10)
                    print(f"  {last[0] * 10} %", flush=True)

            try:
                own.install(
                    key, consented=True, on_progress=progress, cancellation=CancellationSource()
                )
            except Exception as error:
                reason = getattr(error, "code", type(error).__name__)
                print(f"  no se pudo instalar {offer.name}: {reason}")
                continue
        found[key] = (offer.name, offer.location)
    return found


# --- informe


def pct(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.0f} %"


def show_text(run: Run, start_s: float, length_s: float) -> str:
    chosen = [w for w in run.words if start_s * 1000 <= w.start_ms < (start_s + length_s) * 1000]
    return "".join(word.text for word in chosen).strip() or "(sin texto en ese tramo)"


def example_echoes(run: Run, example: str) -> bool:
    return bool(example) and any(echoes_example(p.text, example) for p in group_phrases(run.words))


def parse_fragment(text: str, limit_s: float | None = None) -> tuple[float, float]:
    """`inicio:largo` en segundos. Con `limit_s`, el largo no puede pasarlo."""
    try:
        start_s, length_s = (float(part) for part in text.split(":"))
    except ValueError:
        raise SystemExit("El tramo se escribe inicio:largo, en segundos. Ej.: 60:180") from None
    if start_s < 0 or length_s <= 0:
        raise SystemExit("El tramo necesita un inicio desde 0 y un largo mayor que 0.")
    if limit_s is not None and length_s > limit_s:
        raise SystemExit(f"El tramo para comparar dura como máximo {limit_s / 60:g} minutos.")
    return start_s, length_s


def _count(text: str, mark: str) -> int:
    return sum(mark in _kind(token.marks) for token in tokenize(text))


def render_comparison(
    title: str, start_s: float, length_s: float, model: str, results: list[tuple[str, Run]]
) -> str:
    """El texto de `comparacion.txt`: lo que dijo cada ajuste, en párrafos con su tiempo."""
    lines = [
        f"Comparación de ajustes de voz · {time.strftime('%Y-%m-%d')}",
        f"Archivo: {title}",
        f"Tramo: desde el segundo {start_s:g}, {length_s:g} segundos · Modelo: {model}",
        "",
        "Lee cada texto de corrido y fíjate en cuál tiene las comas y los puntos donde los",
        "pondrías tú. Las palabras casi no cambian entre ajustes; lo que cambia es la puntuación.",
        "El tiempo entre corchetes parte en 00:00 al comienzo del tramo.",
    ]
    for label, run in results:
        lines += ["", f"=== {label} ===", ""]
        if run.error:
            lines.append(f"No se pudo transcribir ({run.error}).")
            continue
        text = run.text.strip()
        minutes = length_s / 60
        lines.append(
            f"{len(tokenize(text))} palabras · {_count(text, ',')} comas · "
            f"{_count(text, '.')} puntos · {_count(text, '?')} preguntas · "
            f"{run.seconds / minutes:.0f} s por minuto de audio"
        )
        lines += [
            "",
            build_ai_text(group_phrases(run.words), int(length_s * 1000)) or "(sin texto)",
        ]
    return "\n".join(lines) + "\n"


def compare(
    settings: Settings,
    source: Path,
    folder: str,
    model: str,
    fragment: tuple[float, float],
    output: Path,
    *,
    language: str | None = "es",
    hotwords: str = "",
) -> Path:
    """Transcribe un tramo del video de la persona con los ajustes de `COMPARE_SETTINGS`.

    Deja el resultado en `comparacion.txt`.

    No necesita referencia. El tramo se extrae a una carpeta temporal que se borra al terminar y
    el texto solo se escribe en la carpeta que la persona indicó.
    """
    start_s, length_s = fragment
    work = Path(tempfile.mkdtemp(prefix="videoscriptio-comparar-"))
    try:
        wav = work / "tramo.wav"
        prepare(source, wav, settings, start_s, length_s)
        results = []
        for label in COMPARE_SETTINGS:
            print(f"· {label} ...", flush=True)
            given = {"language": language, "hotwords": hotwords, **SETTINGS[label]}
            results.append(
                (label, run_worker(settings, wav, folder, given, settings.voice_threads))
            )
    finally:
        shutil.rmtree(work, ignore_errors=True)
    output.mkdir(parents=True, exist_ok=True)
    target = output / "comparacion.txt"
    target.write_text(render_comparison(source.name, start_s, length_s, model, results), "utf-8")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("audio", nargs="?", type=Path)
    parser.add_argument("referencia", nargs="?", type=Path)
    parser.add_argument("--voces", action="store_true", help="lista las voces de Windows")
    parser.add_argument("--sintetizar", type=Path, metavar="CARPETA")
    parser.add_argument("--modelos", default="precise,small")
    parser.add_argument("--ajustes", default=",".join(SETTINGS))
    parser.add_argument("--idioma", default="es")
    parser.add_argument("--palabras", default="", help="nombres propios para probar hotwords")
    parser.add_argument(
        "--descargar", action="store_true", help="permite bajar el modelo que falte"
    )
    parser.add_argument("--fragmento", help="inicio:largo en segundos (por defecto 120:25)")
    parser.add_argument("--sin-controles", action="store_true")
    parser.add_argument("--ruido", type=float, metavar="DB", help="mezcla ruido a esta SNR")
    parser.add_argument("--informe", type=Path)
    parser.add_argument(
        "--comparar", type=Path, metavar="VIDEO_O_AUDIO", help="compara ajustes sobre tu video"
    )
    parser.add_argument(
        "--salida", type=Path, metavar="CARPETA", help="dónde dejar comparacion.txt"
    )
    parser.add_argument(
        "--modelo", type=Path, metavar="CARPETA", help="carpeta del modelo preciso, si es propia"
    )
    parser.add_argument(
        "--descargas",
        type=Path,
        default=DOWNLOADS,
        metavar="CARPETA",
        help="dónde dejar lo que --descargar baje (por defecto, una carpeta temporal)",
    )
    options = parser.parse_args()
    if options.voces:
        list_voices()
        return
    settings = load_settings()
    if options.comparar:
        compare_main(parser, settings, options)
        return
    keys = options.modelos.split(",")
    given_model: dict[str, tuple[str, str]] = {}
    if options.modelo:  # se comprueba antes de sintetizar: es lo que más tarda en fallar
        if "precise" not in keys:
            parser.error("--modelo es la carpeta del modelo preciso: --modelos debe traer precise")
        given_model["precise"] = precise_model(settings, options.modelo, False)
        keys.remove("precise")
    work = options.sintetizar or Path(tempfile.mkdtemp(prefix="videoscriptio-voz-"))
    if options.sintetizar:
        audio, reference = synthesize(work, settings)
    elif options.audio and options.referencia:
        audio = work / "voz.wav"
        reference = options.referencia
        work.mkdir(parents=True, exist_ok=True)
        prepare(options.audio, audio, settings)
    else:
        parser.error("indica AUDIO y REFERENCIA, o --sintetizar CARPETA")
    if options.ruido is not None:
        add_noise(audio, audio.with_name("voz_con_ruido.wav"), options.ruido)
        audio = audio.with_name("voz_con_ruido.wav")
    with wave.open(str(audio)) as wav:
        minutes = wav.getnframes() / wav.getframerate() / 60
    reference_text = reference.read_text("utf-8")
    expected = tokenize(reference_text)
    models = given_model | available_models(settings, keys, options.descargar, options.descargas)
    names = [name for name in options.ajustes.split(",") if name in SETTINGS]
    language = None if options.idioma == "auto" else options.idioma
    start_s, length_s = parse_fragment(options.fragmento or "120:25")
    lines = [
        f"# Medición de voz · {time.strftime('%Y-%m-%d')}",
        f"Audio de {minutes:.1f} minutos, {len(expected)} palabras de referencia, "
        f"{sum(len(t.marks) > 0 for t in expected)} signos. {settings.voice_threads} hilos.",
        "",
    ]
    table = [
        "| Modelo | Ajuste | Error por palabra | Comas | Puntos | Preguntas "
        "| Comas y puntos por cuarto | s por min | RAM |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    fragments: list[str] = []
    guards = [
        "| Modelo | Ajuste | Silencio: palabras | Música: palabras | Ejemplo en la salida |",
        "|---|---|---|---|---|",
    ]
    variants = [(n, SETTINGS[n] | {"hotwords": ""}) for n in names]
    if options.palabras:
        variants.append(("estilo+nombres", SETTINGS["estilo"] | {"hotwords": options.palabras}))
    sources = controls(work) if not options.sin_controles else {}
    example = example_for(language or "es")
    fragments.append(f"### Mismo fragmento (de {start_s:.0f} s a {start_s + length_s:.0f} s)")
    approximate = Run(words=_reference_words(reference_text, minutes))
    fragments.append(
        f"**Referencia (tramo aproximado)**: {show_text(approximate, start_s, length_s)}"
    )
    for name, folder in models.values():
        for label, extra in variants:
            print(f"· {name} · {label} ...", flush=True)
            given = {"language": language, **extra}
            result = run_worker(settings, audio, folder, given, settings.voice_threads)
            if result.error:
                table.append(f"| {name} | {label} | falló: {result.error} | | | | | | |")
                continue
            table.append(_row(name, label, expected, result, minutes))
            fragments.append(f"**{name} · {label}**: {show_text(result, start_s, length_s)}")
            runs = {
                kind: run_worker(settings, path, folder, given, settings.voice_threads)
                for kind, path in sources.items()
            }
            echoed = example_echoes(result, example) or any(
                example_echoes(run, example) for run in runs.values()
            )
            silence, music = runs.get("silencio"), runs.get("música")
            guards.append(
                f"| {name} | {label} | {len(silence.words) if silence else '—'} | "
                f"{len(music.words) if music else '—'} | {'SÍ' if echoed else 'no'} |"
            )
    lines += [
        "## Resultados",
        *table,
        "",
        "## Silencio, música y ejemplo de estilo",
        *guards,
        "",
        *fragments,
    ]
    report = "\n".join(lines)
    print("\n" + report)
    if options.informe:
        options.informe.write_text(report + "\n", "utf-8")
        print(f"\nInforme: {options.informe}")
    print(f"RAM de esta herramienta: {peak_memory_mb()} MB")


def precise_model(
    settings: Settings, folder: Path | None, download: bool, downloads: Path = DOWNLOADS
) -> tuple[str, str]:
    """(nombre, carpeta) del modelo preciso: la carpeta indicada, la elegida en la aplicación o la
    del catálogo. Una carpeta que no sea el modelo preciso se rechaza."""
    precise = next(spec for spec in MODELS if spec.key == "precise")
    if folder is not None:
        if recognize(folder, MODELS) is not precise:
            raise SystemExit("Esa carpeta no es el modelo preciso (large-v3 turbo).")
        return precise.name, str(folder)
    chosen = _speech_models(settings.data_dir).installed()  # solo se lee
    if chosen is not None and chosen.key == "precise":
        return chosen.name, chosen.folder
    found = available_models(settings, ["precise"], download, downloads)
    if "precise" not in found:
        raise SystemExit(
            "Hace falta el modelo preciso: instálalo desde la aplicación o usa --modelo."
        )
    return found["precise"]


def compare_main(
    parser: argparse.ArgumentParser, settings: Settings, options: argparse.Namespace
) -> None:
    if not options.salida or not options.fragmento:
        parser.error("--comparar necesita --fragmento inicio:largo y --salida CARPETA")
    if not options.comparar.is_file():
        parser.error("el archivo indicado no existe")
    fragment = parse_fragment(options.fragmento, MAX_COMPARE_S)
    language = None if options.idioma == "auto" else options.idioma
    name, folder = precise_model(settings, options.modelo, options.descargar, options.descargas)
    target = compare(
        settings,
        options.comparar,
        folder,
        name,
        fragment,
        options.salida,
        language=language,
        hotwords=options.palabras,
    )
    print(f"Listo: {target}")


def _reference_words(text: str, minutes: float) -> list[RawWord]:
    """La referencia repartida a ritmo parejo, solo para mostrar un tramo aproximado."""
    words = text.split()
    step = int(minutes * 60_000 / max(1, len(words)))
    return [RawWord(i * step, (i + 1) * step, f" {word}") for i, word in enumerate(words)]


def _row(name: str, label: str, expected: list[Token], result: Run, minutes: float) -> str:
    heard = tokenize(result.text)
    scores, quarters = punctuation(expected, heard)

    def mark(sign: str) -> str:
        score = scores[sign]
        return f"{pct(score.recall)} de {score.expected} (precisión {pct(score.precision)})"

    return (
        f"| {name} | {label} | {word_error_rate(expected, heard) * 100:.1f} % | "
        f"{mark(',')} | {mark('.')} | {mark('?')} | "
        f"{' · '.join(pct(q) for q in quarters)} | {result.seconds / minutes:.1f} | "
        f"{result.memory_mb} MB |"
    )


if __name__ == "__main__":
    main()
