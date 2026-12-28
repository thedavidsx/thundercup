"""Ningún color queda escrito fuera de `presentation/themes/catalog.py` (T12)."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

PACKAGE = Path(__file__).parents[2] / "src" / "videoscriptio"
PRESENTATION = PACKAGE / "presentation"
CATALOG = PRESENTATION / "themes" / "catalog.py"
HEX = re.compile(r"#[0-9A-Fa-f]{3,8}\b")
FUNCTIONAL = re.compile(r"\b(?:rgba?|hsla?)\s*\(", re.IGNORECASE)
NAMES = {
    "white", "black", "red", "green", "blue", "yellow", "orange", "gray", "grey", "magenta",
    "cyan", "purple", "pink", "brown", "navy", "teal", "silver", "gold",
}  # fmt: skip
ALLOWED_GLOBAL_COLORS = {"transparent"}


def violations(source: str) -> list[str]:
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            text = node.value
            if HEX.search(text) or FUNCTIONAL.search(text) or text.strip().lower() in NAMES:
                found.append(f"línea {node.lineno}: color en un texto ({text[:30]!r})")
        elif isinstance(node, ast.Call):
            function = getattr(node.func, "id", getattr(node.func, "attr", ""))
            if function == "QColor" and any(isinstance(arg, ast.Constant) for arg in node.args):
                found.append(f"línea {node.lineno}: QColor con valores escritos")
        elif (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Attribute)
            and node.value.attr == "GlobalColor"
            and node.attr not in ALLOWED_GLOBAL_COLORS
        ):
            found.append(f"línea {node.lineno}: Qt.GlobalColor.{node.attr}")
    return found


FILES = [path for path in sorted(PRESENTATION.rglob("*.py")) if path != CATALOG]


@pytest.mark.parametrize("path", FILES, ids=lambda path: path.relative_to(PACKAGE).as_posix())
def test_no_color_is_written_outside_the_theme_catalog(path):
    assert violations(path.read_text("utf8")) == []


def test_the_catalog_is_where_the_colors_are():
    assert HEX.search(CATALOG.read_text("utf8"))


@pytest.mark.parametrize(
    "source",
    [
        'x = "#1D4ED8"',
        'x = "color: #fff;"',
        'painter.setPen(QColor("white"))',
        "painter.setBrush(QColor(7, 27, 40, 201))",
        'icon("edit", "white")',
        'sheet = "background: rgba(0, 0, 0, 0.5)"',
        "color = Qt.GlobalColor.magenta",
    ],
)
def test_the_scan_detects_a_written_color(source):
    assert violations(source)


@pytest.mark.parametrize(
    "source",
    [
        "painter.setPen(QColor(theme.focus))",
        "image.fill(Qt.GlobalColor.transparent)",
        'label = "Procesamiento local"',
        'name = "Según el sistema"',
    ],
)
def test_the_scan_lets_the_theme_values_through(source):
    assert violations(source) == []


def test_the_only_resource_with_its_own_colors_is_the_logo():
    colored = [
        path.name
        for path in (PRESENTATION / "resources").glob("*.svg")
        if HEX.search(path.read_text("utf8"))
    ]
    assert colored == ["logo.svg"]
