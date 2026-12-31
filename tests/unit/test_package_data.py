"""Every non-Python file the package ships must be declared as package data.

`setuptools` puts no non-Python file in a wheel unless a pattern names it, and
nothing fails loudly when one is missing: `analysis/api/kinetics.py` reads
`cello_ucf.json` relative to `__file__`, and the catalogue repository reads
`catalogue.json` the same way, so an absent file surfaces much later as an
empty catalogue or a failed parameter load.
"""

from __future__ import annotations

import tomllib
from fnmatch import fnmatch
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_ROOT = REPO_ROOT / "src"
PACKAGE_ROOT = SRC_ROOT / "karcytics_plugins" / "synthetic_biology"

# Not shipped, and not the packaging configuration's business.
IGNORED_NAMES = {".DS_Store", "Thumbs.db"}
IGNORED_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}


def _declared_patterns() -> dict[str, list[str]]:
    with (REPO_ROOT / "pyproject.toml").open("rb") as handle:
        config = tomllib.load(handle)
    package_data = config["tool"]["setuptools"].get("package-data", {})
    assert package_data, (
        "pyproject.toml declares no [tool.setuptools.package-data]; a wheel built "
        "from this project would carry no data files at all"
    )
    return package_data


def _shipped_data_files() -> list[Path]:
    found: list[Path] = []
    for path in sorted(PACKAGE_ROOT.rglob("*")):
        if not path.is_file() or path.suffix == ".py":
            continue
        if path.name in IGNORED_NAMES:
            continue
        if IGNORED_DIRS.intersection(part for part in path.parts):
            continue
        found.append(path)
    return found


def _is_declared(path: Path, package_data: dict[str, list[str]]) -> bool:
    """True when some declared pattern would put ``path`` in the wheel."""
    relative = path.relative_to(SRC_ROOT)
    for package, patterns in package_data.items():
        if package == "*":
            package_dir = SRC_ROOT
        else:
            package_dir = SRC_ROOT.joinpath(*package.split("."))
        if not path.is_relative_to(package_dir):
            continue
        within_package = path.relative_to(package_dir).as_posix()
        if any(fnmatch(within_package, pattern) for pattern in patterns):
            return True
    assert relative  # keep the path in the failure message's scope
    return False


def test_every_shipped_data_file_is_declared() -> None:
    package_data = _declared_patterns()
    undeclared = [
        path.relative_to(SRC_ROOT).as_posix()
        for path in _shipped_data_files()
        if not _is_declared(path, package_data)
    ]
    assert not undeclared, (
        "these files live in the package but no [tool.setuptools.package-data] "
        f"pattern would put them in a wheel: {undeclared}"
    )


def test_the_files_the_code_reads_are_present() -> None:
    """The specific files whose absence the test above exists to prevent."""
    required = [
        PACKAGE_ROOT / "catalogue.json",
        PACKAGE_ROOT / "icon.png",
        PACKAGE_ROOT / "icon-light.png",
        PACKAGE_ROOT / "analysis" / "api" / "cello_ucf.json",
        PACKAGE_ROOT / "analysis" / "api" / "repressilator_parameters.json",
    ]
    missing = [path.name for path in required if not path.is_file()]
    assert not missing, f"missing from the source tree: {missing}"
