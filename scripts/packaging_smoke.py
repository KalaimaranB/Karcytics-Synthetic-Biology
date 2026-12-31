# ruff: noqa: T201
# A standalone CI script that reports one line per step on stdout. It is never
# imported by the plugin, so it is outside the msgpack IPC channel that makes
# stray prints dangerous elsewhere (see ui_daemon.py).
"""Build the release archive, install it fresh, and run one workflow through it.

The module ships as a zip of the checkout (the Build Release ZIP step of
``.github/workflows/release.yml``); the host unpacks it and builds a venv from
``requirements.txt``. This script does the same thing end to end:

1. Archive every ``git ls-files`` path that release.yml's ``EXCLUDE_PATTERNS``
   does not exclude. The patterns are read out of release.yml, parsed exactly
   as ``tests/unit/test_release_manifest.py`` parses them, so there is no second
   list to drift. Nothing is taken from walking the disk: that would pick up
   ``./Karcytics-SDK`` in CI and untracked scratch folders locally.
2. Unpack it into a temporary directory outside the repository, create
   ``.venv`` there, install the SDK non-editable and then ``requirements.txt``.
3. Re-run this script from inside the unpacked copy, with that venv's Python
   in isolated mode (``-I``) and only the copy's ``src/`` added to
   ``sys.path``, and check: the module was imported from the copy, its data
   files arrived, the declared entry point resolves to a callable, and a
   GenBank-to-primer-pair design is satisfied.

Standard library only, so it runs on a Windows runner with no ``zip`` binary.
Exits non-zero, naming the step that failed, on any failure.

Usage::

    python scripts/packaging_smoke.py [--sdk PATH] [--keep]
"""

from __future__ import annotations

import argparse
import fnmatch
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from collections.abc import Callable, Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

THIS_FILE = Path(__file__).resolve()
ROOT = THIS_FILE.parents[1]
SCRIPT_REL = "scripts/packaging_smoke.py"
RELEASE_WORKFLOW_REL = ".github/workflows/release.yml"
PACKAGE_REL = "src/karcytics_plugins/synthetic_biology"
PACKAGE_NAME = "karcytics_plugins.synthetic_biology"
INNER_FLAG = "--inner"

#: Build output and caches that must not be copied out of the SDK checkout.
SDK_COPY_IGNORE = shutil.ignore_patterns(
    ".git",
    ".venv",
    "build",
    "dist",
    "htmlcov",
    "*.egg-info",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
)

#: Files relative to the imported package directory that the host needs at
#: runtime and that are not Python source.
PACKAGE_DATA = ("catalogue.json", "icon.png", "icon-light.png")

#: A small plasmid: a 117 bp GFP fragment CDS between short cloning arms.
GENBANK_RECORD = """\
LOCUS       pSMOKE                   147 bp    DNA     circular SYN 30-DEC-2026
DEFINITION  Packaging smoke-test construct.
ACCESSION   pSMOKE
VERSION     pSMOKE
KEYWORDS    .
SOURCE      synthetic construct
  ORGANISM  synthetic construct
FEATURES             Location/Qualifiers
     CDS             16..132
                     /label="gfp_fragment"
ORIGIN
        1 gactctagag gatccatgag taaaggagaa gaacttttca ctggagttgt cccaattctt
       61 gttgaattag atggtgatgt taatgggcac aaattttctg tcagtggaga gggtgaaggt
      121 gatgcaacat actaagaatt cctgcag
//
"""
CDS_LENGTH = 117


class SmokeError(Exception):
    """A check inside a step did not hold."""


class StepFailedError(Exception):
    """A named step failed; carries the step name and the reason."""

    def __init__(self, step_name: str, reason: str) -> None:
        super().__init__(f"{step_name}: {reason}")
        self.step_name = step_name
        self.reason = reason


@contextmanager
def step(name: str) -> Generator[None]:
    """Announce a step, and turn any failure inside it into a named one.

    Args:
        name: What the step does, as printed and as reported on failure.

    Yields:
        Nothing; the body of the ``with`` block is the step.

    Raises:
        StepFailedError: Anything inside the step raised.
    """
    print(f"-- {name}", flush=True)
    try:
        yield
    except StepFailedError:
        raise
    except Exception as exc:
        raise StepFailedError(name, f"{type(exc).__name__}: {exc}") from exc
    print(f"   ok: {name}", flush=True)


def require(condition: bool, message: str) -> None:
    """Raise :class:`SmokeError` with ``message`` unless ``condition`` holds.

    Args:
        condition: The check.
        message: What is wrong if it does not hold.

    Raises:
        SmokeError: ``condition`` is false.
    """
    if not condition:
        raise SmokeError(message)


# ── Outer phase: build, unpack, install ────────────────────────────────


def exclude_patterns(workflow_text: str) -> list[str]:
    """The EXCLUDE_PATTERNS array as release.yml declares it.

    Same regular expressions as ``_exclude_patterns`` in
    ``tests/unit/test_release_manifest.py``.

    Args:
        workflow_text: The contents of release.yml.

    Returns:
        The patterns, in declaration order.

    Raises:
        SmokeError: The workflow no longer declares the array.
    """
    block = re.search(r"EXCLUDE_PATTERNS=\((.*?)\n\s*\)\n", workflow_text, re.DOTALL)
    require(block is not None, "release.yml no longer declares an EXCLUDE_PATTERNS array")
    assert block is not None  # narrowed for type checkers; require() raised otherwise
    patterns = re.findall(r'^\s*"([^"]+)"\s*$', block.group(1), re.MULTILINE)
    require(bool(patterns), "EXCLUDE_PATTERNS parsed to an empty list")
    return patterns


def tracked_files(repo: Path) -> list[str]:
    """Every path git tracks in ``repo``, staged additions included.

    Args:
        repo: The repository root.

    Returns:
        Repository-relative paths with forward slashes.
    """
    out = subprocess.run(  # noqa: S603
        ["git", "-C", str(repo), "ls-files", "-z"],  # noqa: S607
        capture_output=True,
        check=True,
    )
    return [p for p in out.stdout.decode("utf-8").split("\0") if p]


def is_excluded(rel_path: str, patterns: list[str]) -> bool:
    """Apply a ``zip --exclude`` pattern set the way zip does.

    zip matches each pattern against the whole archive-relative name and lets
    ``*`` cross directory separators, which is fnmatch's behaviour.

    Args:
        rel_path: Archive-relative path.
        patterns: The exclude patterns.

    Returns:
        Whether any pattern excludes the path.
    """
    return any(fnmatch.fnmatch(rel_path, pattern) for pattern in patterns)


def build_archive(repo: Path, archive: Path) -> int:
    """Zip the tracked, non-excluded files of ``repo`` into ``archive``.

    Args:
        repo: The repository root.
        archive: Where to write the zip.

    Returns:
        How many files were archived.

    Raises:
        SmokeError: A tracked file is missing from the working tree, or this
            script itself would not be in the archive.
    """
    workflow = (repo / RELEASE_WORKFLOW_REL).read_text(encoding="utf-8")
    patterns = exclude_patterns(workflow)
    shipped = [p for p in tracked_files(repo) if not is_excluded(p, patterns)]
    missing = [p for p in shipped if not (repo / p).is_file()]
    require(not missing, f"tracked but absent from the working tree: {missing}")
    require(SCRIPT_REL in shipped, f"{SCRIPT_REL} would not ship (untracked or excluded)")
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel_path in shipped:
            zf.write(repo / rel_path, arcname=rel_path)
    return len(shipped)


def find_sdk(explicit: str | None) -> Path:
    """Locate the Karcytics-SDK checkout to install from.

    Args:
        explicit: A path given on the command line, if any.

    Returns:
        The SDK checkout root.

    Raises:
        SmokeError: No candidate holds a pyproject.toml.
    """
    if explicit:
        candidates = [Path(explicit)]
    else:
        # ./Karcytics-SDK is where CI checks it out; ../Karcytics-SDK is the
        # sibling checkout that pyproject.toml's [tool.uv.sources] points at.
        candidates = [ROOT / "Karcytics-SDK", ROOT.parent / "Karcytics-SDK"]
    for candidate in candidates:
        if (candidate / "pyproject.toml").is_file():
            return candidate.resolve()
    raise SmokeError(f"no Karcytics-SDK checkout at any of {[str(c) for c in candidates]}")


def venv_python(venv: Path) -> Path:
    """The interpreter inside ``venv``, on this OS.

    Args:
        venv: The virtual environment root.

    Returns:
        Path to its python executable.
    """
    if os.name == "nt":
        return venv / "Scripts" / "python.exe"
    return venv / "bin" / "python"


def run(cmd: list[str], cwd: Path, env: dict[str, str] | None = None) -> None:
    """Run ``cmd``, streaming its output, and raise if it fails.

    Args:
        cmd: The command and its arguments.
        cwd: Working directory.
        env: Environment, or None to inherit.
    """
    print(f"   $ {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, cwd=cwd, env=env, check=True)  # noqa: S603


def install(unpacked: Path, sdk: Path, work: Path) -> Path:
    """Create ``unpacked/.venv`` and install the SDK, then requirements.txt.

    The SDK is copied into ``work`` and installed from the copy: setuptools
    writes ``*.egg-info`` into the tree it builds from, even for a
    non-editable install, and the sibling checkout must stay untouched.

    Args:
        unpacked: The unpacked release.
        sdk: The SDK checkout.
        work: Scratch directory for the SDK copy.

    Returns:
        The venv's python executable.
    """
    venv = unpacked / ".venv"
    run([sys.executable, "-m", "venv", str(venv)], cwd=unpacked)
    python = venv_python(venv)
    sdk_copy = work / "Karcytics-SDK"
    shutil.copytree(sdk, sdk_copy, ignore=SDK_COPY_IGNORE)
    pip = [str(python), "-m", "pip", "install", "--disable-pip-version-check", "--no-input"]
    run([*pip, str(sdk_copy)], cwd=work)
    run([*pip, "-r", "requirements.txt"], cwd=unpacked)
    return python


def outer(sdk_arg: str | None, keep: bool) -> None:
    """Build the archive, install it fresh, and run the inner checks in it.

    Args:
        sdk_arg: ``--sdk`` from the command line, if given.
        keep: Leave the temporary directory in place afterwards.
    """
    work = Path(tempfile.mkdtemp(prefix="synbio-packaging-smoke-")).resolve()
    print(f"   work directory: {work}", flush=True)
    try:
        _outer_steps(work, sdk_arg)
    finally:
        if keep:
            print(f"   kept: {work}", flush=True)
        else:
            shutil.rmtree(work, ignore_errors=True)


def _outer_steps(work: Path, sdk_arg: str | None) -> None:
    """The outer phase's steps, inside an already-created work directory.

    Args:
        work: Temporary directory outside the repository.
        sdk_arg: ``--sdk`` from the command line, if given.
    """
    archive = work / "release.zip"
    unpacked = work / "synthetic_biology"
    with step("locate the Karcytics-SDK checkout"):
        sdk = find_sdk(sdk_arg)
        print(f"   sdk: {sdk}", flush=True)
    with step("build the release archive from git ls-files minus EXCLUDE_PATTERNS"):
        count = build_archive(ROOT, archive)
        print(f"   {count} files, {archive.stat().st_size // 1024} KiB", flush=True)
    with step("unpack the archive outside the repository"):
        require(not work.is_relative_to(ROOT), f"work directory {work} is inside the repo")
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(unpacked)
        require((unpacked / "requirements.txt").is_file(), "requirements.txt did not ship")
    with step("create .venv and install the SDK and requirements.txt"):
        python = install(unpacked, sdk, work)
    with step("run the smoke checks inside the unpacked copy"):
        env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
        run([str(python), "-I", str(unpacked / SCRIPT_REL), INNER_FLAG], cwd=unpacked, env=env)


# ── Inner phase: runs from the unpacked copy, in its venv ──────────────


def resolve_entry_point(spec: str) -> Callable[..., Any]:
    """Import ``module:attr.path`` and return the attribute.

    Args:
        spec: An entry-point string such as ``pkg.mod:func``.

    Returns:
        The resolved object, checked to be callable.

    Raises:
        SmokeError: The spec is malformed or does not name a callable.
    """
    module_name, sep, attr_path = spec.partition(":")
    require(bool(sep and module_name and attr_path), f"malformed entry point {spec!r}")
    target: Any = importlib.import_module(module_name)
    for attr in attr_path.split("."):
        target = getattr(target, attr)
    require(callable(target), f"entry point {spec!r} resolved to non-callable {target!r}")
    return target  # type: ignore[no-any-return]


def check_origin(copy_root: Path) -> Any:
    """Import the plugin and prove it came from the unpacked copy.

    Args:
        copy_root: Root of the unpacked release.

    Returns:
        The imported plugin package.
    """
    package = importlib.import_module(PACKAGE_NAME)
    origin = Path(package.__file__ or "").resolve()
    require(
        origin.is_relative_to(copy_root),
        f"{PACKAGE_NAME} was imported from {origin}, not from the unpacked copy {copy_root}",
    )
    sdk = importlib.import_module("karcytics_sdk")
    sdk_origin = Path(sdk.__file__ or "").resolve()
    require(
        sdk_origin.is_relative_to(Path(sys.prefix).resolve()),
        f"karcytics_sdk was imported from {sdk_origin}, not from the fresh venv {sys.prefix}",
    )
    print(f"   {PACKAGE_NAME}: {origin}", flush=True)
    print(f"   karcytics_sdk: {sdk_origin}", flush=True)
    return package


def check_data_files(package_dir: Path) -> None:
    """Require the package's non-Python files, and parse the JSON ones.

    Args:
        package_dir: Directory of the imported plugin package.
    """
    for rel in PACKAGE_DATA:
        require((package_dir / rel).is_file(), f"{rel} did not arrive in {package_dir}")
    api_json = sorted((package_dir / "analysis" / "api").glob("*.json"))
    require(bool(api_json), "no analysis/api/*.json arrived")
    for path in [package_dir / "catalogue.json", *api_json]:
        json.loads(path.read_text(encoding="utf-8"))
    print(f"   {len(PACKAGE_DATA)} package files, {len(api_json)} analysis/api JSON", flush=True)


def check_entry_point(copy_root: Path) -> None:
    """Resolve the entry points the shipped pyproject.toml declares.

    Both the host's ``[tool.karcytics.plugin] entry_point`` and the
    ``karcytics.plugins`` entry-point group are resolved, and must agree.
    ``initialize()`` is not called: it builds a Qt plugin object.

    Args:
        copy_root: Root of the unpacked release.
    """
    manifest = tomllib.loads((copy_root / "pyproject.toml").read_text(encoding="utf-8"))
    host_spec = manifest["tool"]["karcytics"]["plugin"]["entry_point"]
    group = manifest["project"]["entry-points"]["karcytics.plugins"]
    require(
        list(group.values()) == [host_spec],
        f"entry points disagree: tool.karcytics.plugin has {host_spec!r}, "
        f"project.entry-points has {group!r}",
    )
    resolve_entry_point(host_spec)
    print(f"   {host_spec}: callable", flush=True)


def run_workflow() -> None:
    """Parse a GenBank record, design primers on its CDS, re-screen the top pair."""
    from karcytics_plugins.synthetic_biology.analysis.assembly import VectorAssemblyEngine
    from karcytics_plugins.synthetic_biology.analysis.assembly.primer_screen import screen_pair

    vector = VectorAssemblyEngine.parse_sequence_file(GENBANK_RECORD, "genbank")
    cds = [f for f in vector.features if f.feature_type == "cds"]
    require(len(cds) == 1, f"expected one CDS, parsed {len(cds)}")
    target = cds[0].sequence
    require(len(target) == CDS_LENGTH, f"CDS is {len(target)} bp, expected {CDS_LENGTH}")
    require(target.startswith("ATG"), f"CDS does not start with ATG: {target[:12]}...")

    candidates = VectorAssemblyEngine.generate_primer_candidates(target, limit=5)
    outcome = candidates.design_outcome
    require(bool(candidates), "no primer candidates were returned")
    require(outcome.is_satisfied, f"design outcome is {outcome.status!r}: {outcome.summary}")

    top = candidates[0]
    fwd, rev = top["forward"], top["reverse"]
    checks = screen_pair(
        fwd.sequence,
        rev.sequence,
        fwd.calculated_tm,
        rev.calculated_tm,
        fwd_overhang=fwd.overhang,
        rev_overhang=rev.overhang,
        product_bp=top["product_bp"],
        template=target,
    )
    failed = [c.to_dict() for c in checks if c.passed is not True]
    require(not failed, f"re-screening the top pair did not pass: {failed}")
    print(f"   fwd {fwd.sequence} ({fwd.calculated_tm:.1f} C)", flush=True)
    print(f"   rev {rev.sequence} ({rev.calculated_tm:.1f} C)", flush=True)
    print(f"   {top['product_bp']} bp product, {len(checks)} pair checks passed", flush=True)


def inner() -> None:
    """The checks that run from inside the unpacked copy."""
    copy_root = ROOT
    sys.path.insert(0, str(copy_root / "src"))
    with step("import the plugin from the unpacked copy"):
        package = check_origin(copy_root)
    with step("check the data files arrived"):
        check_data_files(Path(package.__file__).resolve().parent)
        require((copy_root / "catalogue.json").is_file(), "root catalogue.json did not arrive")
    with step("resolve the entry point declared in pyproject.toml"):
        check_entry_point(copy_root)
    with step("design primers on a GenBank CDS and re-screen the top pair"):
        run_workflow()


def main(argv: list[str] | None = None) -> int:
    """Run the smoke test.

    Args:
        argv: Command-line arguments, or None for ``sys.argv[1:]``.

    Returns:
        Process exit status: 0 on success, 1 if a step failed.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sdk", help="Karcytics-SDK checkout (default: ./ then ../)")
    parser.add_argument("--keep", action="store_true", help="keep the temporary directory")
    parser.add_argument(INNER_FLAG, action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    phase = "inner" if args.inner else "outer"
    try:
        if args.inner:
            inner()
        else:
            outer(args.sdk, args.keep)
    except StepFailedError as exc:
        print(f"packaging smoke FAILED ({phase}) at step '{exc.step_name}': {exc.reason}")
        return 1
    print(f"packaging smoke passed ({phase})", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
