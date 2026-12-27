"""The names this module takes from the SDK have to be ones the SDK promises.

The rest of the suite runs against a mock SDK that answers to any name, so it
stayed green while SDK 3.4 stopped re-exporting Qt classes from its components
module and the real panel could no longer be imported.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

SRC = Path(__file__).parents[2] / "src" / "karcytics_plugins" / "synthetic_biology"
SOURCES = sorted(SRC.rglob("*.py"))


@pytest.mark.unit
def test_qt_classes_come_from_pyside_not_the_sdk():
    offenders = [
        f"{path.relative_to(SRC)}:{node.lineno} {alias.name}"
        for path in SOURCES
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.ImportFrom)
        and node.module == "karcytics_sdk.plugin.components"
        for alias in node.names
        if re.fullmatch(r"Qt|Q[A-Z]\w+", alias.name)
    ]
    assert offenders == []


@pytest.mark.unit
def test_every_theme_colour_exists_in_the_sdk_palette():
    """An unknown colour raises from SDK 3.4 on, where it used to be ignored."""
    from tests.conftest import REAL_SDK_PLUGIN_DIR

    palette_file = next(
        (
            path
            for name in ("plugin_theme.py", "theme_fallback.py")
            if REAL_SDK_PLUGIN_DIR and (path := REAL_SDK_PLUGIN_DIR / name).is_file()
        ),
        None,
    )
    if palette_file is None:
        pytest.skip("the real SDK is not installed")
    known = set(re.findall(r'"([A-Z][A-Z_]+)":', palette_file.read_text(encoding="utf-8")))

    unknown = {
        f"{path.relative_to(SRC)}: {name}"
        for path in SOURCES
        for name in re.findall(r"\bColors\.([A-Z_]+)\b", path.read_text(encoding="utf-8"))
        if name not in known
    }
    assert unknown == set()
