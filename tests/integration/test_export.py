"""Exportación con los adaptadores reales sobre una carpeta de prueba."""

import errno
import hashlib
import os
import re
import shutil
from pathlib import Path

import pytest

from videoscriptio.application.exports.document import ExportFormat, ExportOptions
from videoscriptio.application.exports.export_document import (
    ExportDocumentUseCase,
    ExportFailedError,
)
from videoscriptio.application.synchronization.cancellation import CancellationSource
from videoscriptio.domain.captures import Capture, CaptureOrigin
from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.domain.segments import Segment
from videoscriptio.infrastructure.exporters.images import PngExporter
from videoscriptio.infrastructure.exporters.markdown import MarkdownExporter, escape
from videoscriptio.infrastructure.exporters.text import SrtExporter, TxtExporter, parse_srt
from videoscriptio.infrastructure.filesystem.output_folder import DestinationFolder
from videoscriptio.infrastructure.filesystem.workspace import WorkspaceRoot

PNG = b"\x89PNG\r\n\x1a\n" + b"datos"
ALL = frozenset({ExportFormat.TXT, ExportFormat.SRT, ExportFormat.MARKDOWN, ExportFormat.PNG})
HOSTILE = "<script>alert(1)</script> ![x](http://malo/p.png) a --> b [l](javascript:x) 1. **no**"


def make_case(tmp_path: Path, texts=("Hola mundo", HOSTILE)):
    workspace = WorkspaceRoot(tmp_path / "trabajos").create()
    segments = (Segment("s1", 1_000, 5_000, texts[0]), Segment("s2", 8_000, 12_000, texts[1]))
    captures = []
    for instant in (2_000, 6_000, 9_500):
        name = f"c{instant:09d}.png"
        workspace.write(name, PNG + str(instant).encode())
        captures.append(Capture(name[:-4], instant, name, CaptureOrigin.MANUAL))
    destination = tmp_path / "salida"
    destination.mkdir()
    return workspace, segments, captures, destination


def make_use_case(journal=None, **replacements):
    exporters = {
        ExportFormat.TXT: TxtExporter(),
        ExportFormat.SRT: SrtExporter(),
        ExportFormat.MARKDOWN: MarkdownExporter(),
        ExportFormat.PNG: PngExporter(),
    } | replacements
    return ExportDocumentUseCase(exporters, DestinationFolder(), journal)


def run(use_case, case, title="Clase", options=None, show_times=True):
    workspace, segments, captures, destination = case
    options = options or ExportOptions(ALL, show_times)
    return use_case.execute(title, segments, captures, options, str(destination), workspace)


def test_moving_the_folder_keeps_the_markdown_images(tmp_path):
    case = make_case(tmp_path)
    result = run(make_use_case(), case)
    exported = case[3] / result.folder_name
    moved = tmp_path / "otro sitio" / "copia"
    moved.parent.mkdir()
    shutil.move(exported, moved)
    markdown = (moved / "Clase.md").read_text("utf-8")
    links = [part.split(")")[0] for part in markdown.split("](")[1:]]
    images = [link for link in links if link.startswith("imagenes/")]
    assert len(images) == 3
    assert all(not Path(link).is_absolute() and ".." not in link for link in images)
    assert all((moved / link).read_bytes().startswith(PNG) for link in images)


def test_the_manifest_has_relative_paths_size_and_hash_and_no_private_paths(tmp_path):
    case = make_case(tmp_path)
    result = run(make_use_case(), case)
    exported = case[3] / result.folder_name
    assert [entry.path for entry in result.manifest] == sorted(
        ["Clase.txt", "Clase.srt", "Clase.md"]
        + [f"imagenes/{name}" for name in ("001_00-02.png", "002_00-06.png", "003_00-09.png")]
    )
    for entry in result.manifest:
        data = (exported / entry.path).read_bytes()
        assert (entry.size, entry.sha256) == (len(data), hashlib.sha256(data).hexdigest())
    private = (str(tmp_path), str(tmp_path).replace("\\", "/"), "trabajos")
    assert not [p for p in private if p in repr(result.manifest) or p in repr(result)]
    assert not [f for f in case[3].iterdir() if f.name.startswith(".videoscriptio-")]


def test_srt_is_read_back_and_always_has_times_even_with_times_off(tmp_path):
    case = make_case(tmp_path)
    result = run(make_use_case(), case, show_times=False)
    srt = (case[3] / result.folder_name / "Clase.srt").read_bytes()
    cues = parse_srt(srt)
    assert [(start, end) for start, end, _ in cues] == [(1_000, 5_000), (8_000, 12_000)]
    assert b"00:00:01,000 --> 00:00:05,000" in srt
    assert "-->" not in cues[1][2] and "<" not in cues[1][2]


def test_times_off_leaves_txt_and_markdown_without_marks(tmp_path):
    case = make_case(tmp_path)
    result = run(make_use_case(), case, show_times=False)
    folder = case[3] / result.folder_name
    assert (folder / "Clase.txt").read_text(
        "utf-8"
    ) == f"Clase\n\nHola mundo\n{' '.join(HOSTILE.split())}\n"
    markdown = (folder / "Clase.md").read_text("utf-8")
    assert "**[" not in markdown and "00:0" not in markdown.replace("00-0", "")
    assert "· 0" not in markdown


def test_times_on_marks_txt_and_markdown(tmp_path):
    case = make_case(tmp_path)
    folder = case[3] / run(make_use_case(), case).folder_name
    lines = (folder / "Clase.txt").read_text("utf-8").splitlines()
    assert "00:01  Hola mundo" in lines
    # Lo que pasa de línea queda bajo el texto, no bajo el tiempo.
    start = next(i for i, line in enumerate(lines) if line.startswith("00:08  "))
    assert all(line.startswith(" " * 7) for line in lines[start + 1 :])
    assert len(lines[start + 1 :]) >= 1
    blocks = (folder / "Clase.md").read_text("utf-8").split("\n\n")
    assert blocks[1:3] == ["**00:01**", "Hola mundo"]  # el tiempo, solo y en negrita
    assert blocks[3].startswith("![Captura 1")  # las imágenes siguen con su ruta relativa
    assert "**00:08**" in blocks


def test_a_long_txt_segment_keeps_its_time_column_and_the_whole_text(tmp_path):
    words = " ".join(f"palabra{n}" for n in range(60))
    case = make_case(tmp_path, texts=(words, "corto"))
    folder = case[3] / run(make_use_case(), case).folder_name
    lines = (folder / "Clase.txt").read_text("utf-8").splitlines()[2:]
    first = next(i for i, line in enumerate(lines) if line.startswith("00:08"))
    block = lines[:first]
    assert block[0].startswith("00:01  ") and len(block) > 2
    assert all(line.startswith(" " * 7) and not line.startswith(" " * 8) for line in block[1:])
    assert all(len(line) <= 88 for line in lines)
    assert " ".join(line.strip() for line in block).replace("00:01", "", 1).split() == words.split()


def test_an_hour_long_video_uses_hours_everywhere_even_if_the_text_is_short(tmp_path):
    case = make_case(tmp_path)
    options = ExportOptions(ALL, True)
    workspace, segments, captures, destination = case
    result = make_use_case().execute(
        "Clase", segments, captures, options, str(destination), workspace, duration_ms=3_723_000
    )
    folder = destination / result.folder_name
    assert "00:00:01  Hola mundo" in (folder / "Clase.txt").read_text("utf-8")
    assert "**00:00:01**" in (folder / "Clase.md").read_text("utf-8")
    assert "001_00-00-02.png" in {entry.path.split("/")[-1] for entry in result.manifest}


@pytest.mark.parametrize("empty", [(), (Segment("s1", 0, 1_000, "x", edited_text=""),)])
def test_srt_is_never_generated_without_segments(tmp_path, empty):
    case = make_case(tmp_path)
    options = ExportOptions(frozenset({ExportFormat.SRT}))
    with pytest.raises(ExportFailedError) as error:
        use_case = make_use_case()
        use_case.execute("Clase", empty, case[2], options, str(case[3]), case[0])
    assert error.value.failures[0].code is ErrorCode.EXPORT_EMPTY
    assert list(case[3].iterdir()) == []


def test_hostile_text_is_escaped_in_markdown(tmp_path):
    case = make_case(tmp_path)
    folder = case[3] / run(make_use_case(), case).folder_name
    markdown = (folder / "Clase.md").read_text("utf-8")
    line = next(line for line in markdown.splitlines() if "script" in line)
    assert not re.search(r"(?<!\\)[<!\[\]()]", line)
    assert "--\\>" in line and "\\*\\*no\\*\\*" in line and "http\\://" in line
    assert "\\<script\\>" in line


def test_markdown_renders_hostile_text_as_text(tmp_path):
    """Con el procesador Markdown de Qt: ni imágenes de más ni etiquetas."""
    qtgui = pytest.importorskip("PySide6.QtGui")
    case = make_case(tmp_path)
    folder = case[3] / run(make_use_case(), case).folder_name
    document = qtgui.QTextDocument()
    document.setMarkdown((folder / "Clase.md").read_text("utf-8"))
    html = document.toHtml()
    assert html.count("<img") == 3  # solo las tres capturas
    assert "malo" not in html.split("<img")[-1] or "http://malo" not in html.replace("&#58;", ":")
    assert "javascript" not in "".join(part for part in html.split("href=")[1:])
    assert "<script" not in html
    assert "<script>alert(1)</script>" in document.toPlainText()


@pytest.mark.parametrize(
    "text", [HOSTILE, "1. uno", "- guion", "# titulo", "a_b*c", "x\\y", "https://x.cl", "~~t~~"]
)
def test_escape_leaves_only_literal_text(text):
    import re

    escaped = escape(text)
    restored = re.sub(r"\\([!-/:-@\[-`{-~])", r"\1", escaped)
    assert restored == text
    assert not re.search(r"(?<!\\)[<>\[\]()!`*_#|~&]", re.sub(r"\\.", "", escaped))


def test_two_exports_with_the_same_name_coexist_and_the_video_is_untouched(tmp_path):
    video = tmp_path / "video.mp4"
    video.write_bytes(os.urandom(4096))
    before = hashlib.sha256(video.read_bytes()).hexdigest()
    case = make_case(tmp_path)
    use_case = make_use_case()
    names = [run(use_case, case).folder_name for _ in range(3)]
    assert names == ["Clase", "Clase (2)", "Clase (3)"]
    assert {path.name for path in case[3].iterdir()} == set(names)
    assert hashlib.sha256(video.read_bytes()).hexdigest() == before
    assert (case[3] / "Clase" / "Clase.txt").exists() and (
        case[3] / "Clase (2)" / "Clase.txt"
    ).exists()


def test_an_existing_user_file_with_the_name_is_not_overwritten(tmp_path):
    case = make_case(tmp_path)
    (case[3] / "Clase").write_text("mío")
    result = run(make_use_case(), case)
    assert result.folder_name == "Clase (2)"
    assert (case[3] / "Clase").read_text() == "mío"


class Failing:
    def __init__(self, format, error):
        self.format, self._error = format, error

    def export(self, document, images, staged):
        staged.write(f"{document.name}.x", b"a medias")
        raise self._error


def test_a_failing_format_leaves_the_others_and_the_result_says_so(tmp_path):
    case = make_case(tmp_path)
    broken = Failing(ExportFormat.TXT, VideoScriptioError(ErrorCode.EXPORT_INVALID))
    result = run(make_use_case(**{ExportFormat.TXT: broken}), case)
    assert result.partial
    assert [(f.format, f.code) for f in result.failed] == [
        (ExportFormat.TXT, ErrorCode.EXPORT_INVALID)
    ]
    assert ExportFormat.TXT not in result.published
    folder = case[3] / result.folder_name
    assert sorted(path.name for path in folder.iterdir()) == ["Clase.md", "Clase.srt", "imagenes"]


def test_if_images_fail_markdown_does_not_link_missing_images(tmp_path):
    case = make_case(tmp_path)
    broken = Failing(ExportFormat.PNG, OSError(errno.EACCES, "sin permiso"))
    result = run(make_use_case(**{ExportFormat.PNG: broken}), case)
    folder = case[3] / result.folder_name
    assert [f.code for f in result.failed] == [ErrorCode.DESTINATION_NOT_WRITABLE]
    assert "imagenes" not in (folder / "Clase.md").read_text("utf-8")
    assert not (folder / "imagenes").exists()


def test_if_every_format_fails_nothing_is_left(tmp_path):
    case = make_case(tmp_path)
    error = VideoScriptioError(ErrorCode.EXPORT_INVALID)
    use_case = make_use_case(**{f: Failing(f, error) for f in ExportFormat})
    with pytest.raises(ExportFailedError) as raised:
        run(use_case, case)
    assert len(raised.value.failures) == 4
    assert list(case[3].iterdir()) == []


def test_missing_permission_to_write_is_reported_and_leaves_nothing(tmp_path, monkeypatch):
    case = make_case(tmp_path)

    def denied(*args, **kwargs):
        raise PermissionError(errno.EACCES, "denegado")

    monkeypatch.setattr("tempfile.mkdtemp", denied)
    with pytest.raises(VideoScriptioError) as error:
        run(make_use_case(), case)
    assert error.value.code is ErrorCode.DESTINATION_NOT_WRITABLE
    assert list(case[3].iterdir()) == []


def test_a_missing_destination_is_created_so_the_first_export_works(tmp_path):
    """T08: `Documentos\\VideoScriptio` no existe en un equipo nuevo."""
    case = make_case(tmp_path)
    shutil.rmtree(case[3])
    nested = tmp_path / "Documentos" / "VideoScriptio"  # tampoco existe «Documentos»
    workspace, segments, captures, _ = case
    options = ExportOptions(ALL, True)
    result = make_use_case().execute("Clase", segments, captures, options, str(nested), workspace)
    assert (nested / result.folder_name / "Clase.md").is_file()
    assert sorted(path.name for path in nested.iterdir()) == ["Clase"]  # sin restos temporales


def test_a_destination_created_for_a_failed_export_is_removed_again(tmp_path):
    case = make_case(tmp_path)
    nested = tmp_path / "nuevo" / "VideoScriptio"
    error = VideoScriptioError(ErrorCode.EXPORT_INVALID)
    use_case = make_use_case(**{f: Failing(f, error) for f in ExportFormat})
    workspace, segments, captures, _ = case
    with pytest.raises(ExportFailedError):
        use_case.execute("Clase", segments, captures, ExportOptions(ALL), str(nested), workspace)
    assert not (tmp_path / "nuevo").exists()  # no deja carpetas vacías por el camino


def test_a_destination_that_already_existed_is_never_removed(tmp_path):
    case = make_case(tmp_path)
    error = VideoScriptioError(ErrorCode.EXPORT_INVALID)
    with pytest.raises(ExportFailedError):
        run(make_use_case(**{f: Failing(f, error) for f in ExportFormat}), case)
    assert case[3].is_dir()


def test_a_destination_that_is_a_file_or_not_absolute_is_not_writable(tmp_path):
    case = make_case(tmp_path)
    workspace, segments, captures, _ = case
    taken = tmp_path / "archivo"
    taken.write_text("mío")
    for destination in (taken, taken / "dentro", Path("relativa")):
        with pytest.raises(VideoScriptioError) as error:
            make_use_case().execute(
                "Clase", segments, captures, ExportOptions(ALL), str(destination), workspace
            )
        assert error.value.code is ErrorCode.DESTINATION_NOT_WRITABLE
    assert taken.read_text() == "mío"
    assert not Path("relativa").exists()


def test_the_plan_names_the_final_folder_without_writing_anything(tmp_path):
    case = make_case(tmp_path)
    use_case = make_use_case()
    fresh = use_case.locate("Clase", str(case[3]))
    assert (fresh.folder_name, fresh.renamed, fresh.creates_destination) == ("Clase", False, False)
    run(use_case, case)
    taken = use_case.locate("Clase", str(case[3]))
    assert (taken.folder_name, taken.renamed) == ("Clase (2)", True)
    assert taken.folder == str(case[3] / "Clase (2)")
    missing = use_case.locate("Clase", str(tmp_path / "no existe"))
    assert (missing.folder_name, missing.creates_destination) == ("Clase", True)
    assert not (tmp_path / "no existe").exists()
    assert sorted(path.name for path in case[3].iterdir()) == ["Clase"]


def test_the_plan_uses_the_same_safe_name_as_the_export(tmp_path):
    case = make_case(tmp_path)
    plan = make_use_case().locate("  Clase: 1/2?  ", str(case[3]))
    assert plan.folder_name == "Clase_ 1_2_"


def test_a_failing_first_image_leaves_no_empty_images_folder(tmp_path, monkeypatch):
    """T08: `imagenes/` se crea antes de escribir la primera imagen; si falla no debe quedar."""
    case = make_case(tmp_path)
    original = Path.open

    def full_disk(self, mode="r", *args, **kwargs):
        if mode == "xb" and self.suffix == ".png":
            raise OSError(errno.ENOSPC, "sin espacio")
        return original(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", full_disk)
    result = run(make_use_case(), case)
    folder = case[3] / result.folder_name
    assert [f.format for f in result.failed] == [ExportFormat.PNG]
    assert not (folder / "imagenes").exists()
    assert sorted(path.name for path in folder.iterdir()) == ["Clase.md", "Clase.srt", "Clase.txt"]
    assert "imagenes" not in (folder / "Clase.md").read_text("utf-8")


def test_a_failing_later_image_also_leaves_no_images_folder(tmp_path, monkeypatch):
    case = make_case(tmp_path)
    original = Path.open

    def second_fails(self, mode="r", *args, **kwargs):
        if mode == "xb" and self.name.startswith("002_"):
            raise OSError(errno.ENOSPC, "sin espacio")
        return original(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", second_fails)
    result = run(make_use_case(), case)
    assert not (case[3] / result.folder_name / "imagenes").exists()


class CancelsOnFirstImage:
    """Imágenes de un área de trabajo que pide cancelar justo al leer la primera."""

    def __init__(self, workspace, cancellation):
        self._workspace, self._cancellation = workspace, cancellation

    def read(self, name):
        self._cancellation.request()
        return self._workspace.read(name)


def test_cancelling_between_images_publishes_nothing_and_leaves_no_temporary(tmp_path):
    case = make_case(tmp_path)
    workspace, segments, captures, destination = case
    cancellation = CancellationSource()
    with pytest.raises(VideoScriptioError) as error:
        make_use_case().execute(
            "Clase", segments, captures, ExportOptions(ALL), str(destination),
            CancelsOnFirstImage(workspace, cancellation), cancellation,
        )  # fmt: skip
    assert error.value.code is ErrorCode.CANCELLED
    assert list(destination.iterdir()) == []


def test_cancelling_before_starting_publishes_nothing(tmp_path):
    case = make_case(tmp_path)
    workspace, segments, captures, destination = case
    cancellation = CancellationSource()
    cancellation.request()
    options = ExportOptions(ALL)
    with pytest.raises(VideoScriptioError) as error:
        make_use_case().execute(
            "Clase", segments, captures, options, str(destination), workspace, cancellation
        )
    assert error.value.code is ErrorCode.CANCELLED
    assert list(destination.iterdir()) == []


class Journal(list):
    def record(self, event, *, job="", code="", elapsed_ms=None):
        self.append((event, job, str(code), elapsed_ms))


def test_the_journal_has_only_opaque_events_codes_and_times(tmp_path):
    case = make_case(tmp_path, texts=("DIALOGO-SECRETO", HOSTILE))
    journal = Journal()
    broken = Failing(ExportFormat.TXT, OSError(errno.EACCES, "x"))
    use_case = make_use_case(journal, **{ExportFormat.TXT: broken})
    workspace, segments, captures, destination = case
    use_case.execute(
        "Título-secreto", segments, captures, ExportOptions(ALL), str(destination), workspace,
        job=workspace.id,
    )  # fmt: skip
    events = [(event, code) for event, _job, code, _ms in journal]
    assert events == [
        ("export_started", ""),
        ("export_format_failed", "destination_not_writable"),
        ("export_ended", "partial"),
    ]
    assert {job for _e, job, _c, _m in journal} == {workspace.id}
    assert all(isinstance(ms, int) for _e, _j, _c, ms in journal)
    text = repr(journal)
    assert "SECRETO" not in text.upper() and str(tmp_path) not in text


def test_the_journal_records_why_nothing_was_saved(tmp_path):
    case = make_case(tmp_path)
    journal = Journal()
    error = VideoScriptioError(ErrorCode.EXPORT_INVALID)
    use_case = make_use_case(journal, **{f: Failing(f, error) for f in ExportFormat})
    with pytest.raises(ExportFailedError):
        run(use_case, case)
    assert journal[-1][:3] == ("export_ended", "", "export_invalid")


def test_a_full_disk_while_writing_is_reported_and_leaves_nothing(tmp_path, monkeypatch):
    case = make_case(tmp_path)
    original = Path.open

    def full_disk(self, mode="r", *args, **kwargs):
        if mode == "xb" and self.suffix in (".txt", ".srt", ".md", ".png"):
            raise OSError(errno.ENOSPC, "sin espacio")
        return original(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", full_disk)
    with pytest.raises(ExportFailedError) as error:
        run(make_use_case(), case)
    assert {f.code for f in error.value.failures} == {ErrorCode.NO_SPACE}
    assert list(case[3].iterdir()) == []


@pytest.mark.parametrize(
    "title", ["Reunión de diseño — ñandú ÁÉÍ", "CON", "informe.", "aux.final", "a:b*c?"]
)
def test_names_with_accents_and_windows_reserved_names_export_fine(tmp_path, title):
    case = make_case(tmp_path)
    result = run(make_use_case(), case, title=title)
    folder = case[3] / result.folder_name
    assert folder.is_dir()
    names = {path.name for path in folder.iterdir()}
    assert len(names) == 4
    for name in names:
        assert name == name.rstrip(" .")
        assert name.split(".")[0].upper() not in {"CON", "AUX", "NUL", "PRN"}
    assert result.folder_name == result.folder_name.rstrip(" .")
    assert {entry.path.split("/")[0] for entry in result.manifest} >= {"imagenes"}


def test_staging_rejects_paths_that_leave_the_folder(tmp_path):
    staged = DestinationFolder().stage(str(tmp_path), "x")
    for bad in ("../x.txt", "/abs.txt", "a\\b.txt", "C:/x.txt", "imagenes//x.png", "nul.txt", ".."):
        with pytest.raises(ValueError, match="inválida"):
            staged.write(bad, b"x")
    staged.discard()
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "bad",
    [
        b"",
        b"2\n00:00:01,000 --> 00:00:02,000\nx\n",
        b"1\n00:00:02,000 --> 00:00:01,000\nx\n",
        b"1\n00:00:01,000 --> 00:00:02,000\n\n",
        b"1\n00:00:01,000 --> 00:00:02,000\na --> b\n",
        b"1\n00:00:01.000 --> 00:00:02.000\nx\n",
    ],
)
def test_the_srt_reader_rejects_malformed_files(bad):
    with pytest.raises(ValueError, match="inválido"):
        parse_srt(bad)


def test_png_rejects_a_file_that_is_not_a_png_and_leaves_no_images(tmp_path):
    case = make_case(tmp_path)
    case[0].write("c000002000.png", b"no soy un png")
    result = run(make_use_case(), case)
    assert [(f.format, f.code) for f in result.failed] == [
        (ExportFormat.PNG, ErrorCode.EXPORT_INVALID)
    ]
    assert not (case[3] / result.folder_name / "imagenes").exists()


def test_png_alone_without_captures_is_an_error(tmp_path):
    case = make_case(tmp_path)
    options = ExportOptions(frozenset({ExportFormat.PNG}))
    with pytest.raises(ExportFailedError):
        make_use_case().execute("Clase", case[1], [], options, str(case[3]), case[0])
    assert list(case[3].iterdir()) == []
