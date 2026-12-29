"""S03 y S05: aislamiento, limpieza y recuperación."""

import errno
import os
import subprocess
import sys
from pathlib import Path

import pytest

from videoscriptio.domain.errors import ErrorCode, VideoScriptioError
from videoscriptio.infrastructure.filesystem import workspace as module
from videoscriptio.infrastructure.filesystem.workspace import WorkspaceRoot


def test_two_jobs_are_isolated(tmp_path):
    root = WorkspaceRoot(tmp_path)
    first, second = root.create(), root.create()
    first.write("a.png", b"1")
    second.write("a.png", b"2")
    first.discard()
    assert Path(second.path("a.png")).read_bytes() == b"2"
    assert len(list(tmp_path.iterdir())) == 1


@pytest.mark.parametrize("name", ["../x.png", "/etc/x.png", "a/b.png", "C:\\x.png", "", ".."])
def test_names_cannot_leave_the_folder(tmp_path, name):
    with pytest.raises(ValueError, match="inválido"):
        WorkspaceRoot(tmp_path).create().path(name)


def test_recovery_only_removes_abandoned_own_folders(tmp_path):
    witness = tmp_path / "testigo.txt"
    witness.write_text("ajeno")
    data = tmp_path / "trabajos"
    code = (
        "import sys, os; from pathlib import Path\n"
        "from videoscriptio.infrastructure.filesystem.workspace import WorkspaceRoot\n"
        "w = WorkspaceRoot(Path(sys.argv[1])).create(); w.write('a.png', b'x'); os._exit(1)\n"
    )
    subprocess.run([sys.executable, "-c", code, str(data)], check=False, timeout=60)
    abandoned = next(data.iterdir())
    if os.name != "nt":
        (abandoned / "enlace").symlink_to(tmp_path)
    alive = WorkspaceRoot(data).create()
    foreign = data / "fotos"
    foreign.mkdir()
    unmarked = data / f"job-{'0' * 32}"
    unmarked.mkdir()
    assert WorkspaceRoot(data).recover() == 1
    assert not abandoned.exists()
    assert Path(alive.path("x.png")).parent.exists()
    assert foreign.exists()
    assert unmarked.exists()
    assert witness.read_text() == "ajeno"


def test_a_full_disk_is_reported_and_leaves_no_partial_file(tmp_path, monkeypatch):
    space = WorkspaceRoot(tmp_path).create()

    def full(self, content):
        raise OSError(errno.ENOSPC, "lleno")

    monkeypatch.setattr(Path, "write_bytes", full)
    with pytest.raises(VideoScriptioError) as caught:
        space.write("a.png", b"x")
    assert caught.value.code is ErrorCode.NO_SPACE
    monkeypatch.setattr(module, "FREE_MARGIN", 10**18)
    with pytest.raises(VideoScriptioError) as caught:
        space.ensure_space(1)
    assert caught.value.code is ErrorCode.NO_SPACE
