"""Every construct in the corpus must still measure the way it was recorded.

A failure here means some engine's output moved. That is not automatically a
bug — it is a change that nobody has looked at yet. Read the named field,
decide whether the new value is right, and only then run
``python scripts/regenerate_golden.py --confirm``.

What this cannot tell you is whether a value is *correct*: the golden files
were written from these same engines. Correctness against an outside
authority lives in ``docs/validation.md``.
"""

from __future__ import annotations

import math
from typing import Any

import pytest

from tests.fixtures import corpus

#: Floats are compared to this absolute tolerance, in whatever unit the field
#: carries: degrees Celsius for a Tm, percent for a GC content, a fraction of
#: the lane for a mobility. It is far below anything a person would act on and
#: far above the last-bit disagreement between platforms, which is what it
#: exists to absorb. Any change a reviewer would care about is thousands of
#: times larger.
FLOAT_TOLERANCE = 1e-6


def _float_difference(expected: Any, actual: Any, where: str) -> list[str]:
    if not (isinstance(expected, int | float) and isinstance(actual, int | float)):
        return [f"{where}: expected {expected!r}, got {actual!r}"]
    if math.isclose(expected, actual, abs_tol=FLOAT_TOLERANCE):
        return []
    delta = abs(float(expected) - float(actual))
    return [
        f"{where}: expected {expected!r}, got {actual!r} "
        f"(off by {delta:.3g}, tolerance {FLOAT_TOLERANCE:g})"
    ]


def _mapping_differences(expected: dict[str, Any], actual: dict[str, Any], path: str) -> list[str]:
    out: list[str] = []
    for key in sorted(set(expected) | set(actual)):
        child = f"{path}.{key}" if path else key
        if key not in expected:
            out.append(f"{child}: not recorded, but now present as {actual[key]!r}")
        elif key not in actual:
            out.append(f"{child}: recorded as {expected[key]!r}, now absent")
        else:
            out.extend(_differences(expected[key], actual[key], child))
    return out


def _sequence_differences(expected: list[Any], actual: list[Any], where: str) -> list[str]:
    if len(expected) != len(actual):
        return [
            f"{where}: recorded {len(expected)} entries, got {len(actual)} "
            f"(recorded {expected!r}, got {actual!r})"
        ]
    out: list[str] = []
    for index, (want, got) in enumerate(zip(expected, actual, strict=True)):
        out.extend(_differences(want, got, f"{where}[{index}]"))
    return out


def _differences(expected: Any, actual: Any, path: str = "") -> list[str]:
    """Every place the two disagree, as readable `field: expected vs actual`."""
    where = path or "<root>"

    # bool before int: True == 1 in Python, and a flag flipping matters.
    if isinstance(expected, bool) or isinstance(actual, bool):
        return [] if expected is actual else [f"{where}: expected {expected!r}, got {actual!r}"]

    if isinstance(expected, float) or isinstance(actual, float):
        return _float_difference(expected, actual, where)

    if isinstance(expected, dict) and isinstance(actual, dict):
        return _mapping_differences(expected, actual, path)

    if isinstance(expected, list) and isinstance(actual, list):
        return _sequence_differences(expected, actual, where)

    if expected != actual:
        return [f"{where}: expected {expected!r}, got {actual!r}"]
    return []


@pytest.mark.parametrize("spec", corpus.CONSTRUCTS, ids=lambda s: s.name)
def test_construct_matches_its_golden_file(spec: corpus.ConstructSpec) -> None:
    assert spec.path.is_file(), f"{spec.name}: missing construct file {spec.path}"
    assert spec.golden_path.is_file(), (
        f"{spec.name}: no golden file. Record one with "
        f"`python scripts/regenerate_golden.py --confirm --only {spec.name}`"
    )

    expected = corpus.read_golden(spec)
    actual = corpus.measure(spec)
    differences = _differences(expected, actual)

    assert not differences, (
        f"{spec.name} no longer measures the way it was recorded.\n"
        f"  {spec.provenance}\n\n" + "\n".join(f"  {line}" for line in differences)
    )


@pytest.mark.parametrize("spec", corpus.CONSTRUCTS, ids=lambda s: s.name)
def test_measuring_twice_gives_the_same_answer(spec: corpus.ConstructSpec) -> None:
    """A corpus that is not deterministic cannot detect anything."""
    assert not _differences(corpus.measure(spec), corpus.measure(spec))


def test_the_corpus_is_not_empty() -> None:
    assert corpus.CONSTRUCTS, "the regression corpus has no constructs"


def test_every_golden_file_belongs_to_a_construct() -> None:
    """A renamed construct must not leave its old expectations behind."""
    known = {spec.golden_path.name for spec in corpus.CONSTRUCTS}
    orphans = sorted(
        path.name for path in corpus.GOLDEN_DIR.glob("*.json") if path.name not in known
    )
    assert not orphans, f"golden files with no construct: {orphans}"
