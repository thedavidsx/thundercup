"""El proceso: comprobaciones de cada cambio, auditoría semanal y canal de vulnerabilidades."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"


def workflow(name: str) -> dict:
    loaded = yaml.safe_load((WORKFLOWS / name).read_text("utf-8"))
    loaded["on"] = loaded.pop(True, loaded.get("on"))  # YAML 1.1 lee `on` como verdadero
    return loaded


@pytest.mark.parametrize("path", sorted(WORKFLOWS.glob("*.yml")), ids=lambda path: path.name)
def test_every_workflow_only_reads_and_pins_its_actions(path):
    loaded = workflow(path.name)
    assert loaded["permissions"] == {"contents": "read"}
    assert not any("permissions" in job for job in loaded["jobs"].values())
    used = [step["uses"] for job in loaded["jobs"].values() for step in job["steps"]
            if "uses" in step]  # fmt: skip
    assert used and all(re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", action) for action in used)


def test_the_four_runs_that_main_can_require_are_still_there():
    job = workflow("ci.yml")["jobs"]["verificar"]
    matrix = job["strategy"]["matrix"]
    assert matrix == {"os": ["windows-latest", "ubuntu-latest"], "python": ["3.11", "3.13"]}
    assert "name" not in job  # con nombre propio cambiarían los que exige la regla


def test_the_audit_runs_every_week_on_the_system_that_is_distributed():
    loaded = workflow("auditoria.yml")
    (schedule,) = loaded["on"]["schedule"]
    minute, hour, day, month, weekday = schedule["cron"].split()
    assert minute.isdigit() and hour.isdigit() and weekday.isdigit()
    assert (day, month) == ("*", "*")  # una vez por semana
    assert "workflow_dispatch" in loaded["on"]
    (job,) = loaded["jobs"].values()
    assert job["runs-on"] == "windows-latest"
    assert "uv run python tools/audit.py" in [step.get("run") for step in job["steps"]]


def test_security_reports_go_through_github_and_publish_no_address():
    text = (ROOT / "SECURITY.md").read_text("utf-8")
    assert "Report a vulnerability" in text
    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text)
    assert "SECURITY.md" in (ROOT / "README.md").read_text("utf-8")
