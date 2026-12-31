"""The entry point pyproject.toml declares must resolve to a callable.

The host loads the plugin by importing ``[tool.karcytics.plugin] entry_point``.
A rename or move that leaves that string behind ships a plugin that installs
and then fails to load, and nothing else in the unit suite would notice.
``scripts/packaging_smoke.py`` checks the same thing against the unpacked
release in CI; this check fails the ordinary suite first.

``initialize()`` is not called: it constructs a Qt plugin object.
"""

from __future__ import annotations

import importlib
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _manifest() -> dict:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def _resolve(spec: str):
    module_name, sep, attr_path = spec.partition(":")
    assert sep and module_name and attr_path, f"malformed entry point {spec!r}"
    target = importlib.import_module(module_name)
    for attr in attr_path.split("."):
        target = getattr(target, attr)
    return target


@pytest.mark.unit
def test_the_host_entry_point_resolves_to_a_callable():
    spec = _manifest()["tool"]["karcytics"]["plugin"]["entry_point"]
    assert callable(_resolve(spec)), f"{spec!r} does not name a callable"


@pytest.mark.unit
def test_the_entry_point_group_names_the_same_callable():
    manifest = _manifest()
    host_spec = manifest["tool"]["karcytics"]["plugin"]["entry_point"]
    group = manifest["project"]["entry-points"]["karcytics.plugins"]
    assert list(group.values()) == [host_spec], (
        "pyproject.toml declares two different entry points: "
        f"tool.karcytics.plugin has {host_spec!r}, project.entry-points has {group!r}"
    )
