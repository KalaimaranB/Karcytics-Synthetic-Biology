# ruff: noqa: T201
"""Rewrite the golden files for the regression corpus.

Run this only when a change to the engines is *intended* to change what they
produce, and read the diff before committing it: every value here is the
engine's own output, so re-blessing a regression is exactly as easy as
recording a fix. That is why --confirm is required.

    python scripts/regenerate_golden.py --confirm
    python scripts/regenerate_golden.py --confirm --only synthetic_gc_rich
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from tests.fixtures import corpus  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="required: confirms you mean to overwrite the recorded values",
    )
    parser.add_argument(
        "--only",
        metavar="NAME",
        help="regenerate one construct instead of all of them",
    )
    args = parser.parse_args(argv)

    if not args.confirm:
        print(
            "Refusing to run without --confirm. These files are the only record "
            "of what the engines used to produce; overwriting them silently "
            "turns a regression into the new expectation.",
            file=sys.stderr,
        )
        return 2

    specs = corpus.CONSTRUCTS
    if args.only:
        specs = tuple(s for s in specs if s.name == args.only)
        if not specs:
            known = ", ".join(s.name for s in corpus.CONSTRUCTS)
            print(f"No construct named {args.only!r}. Known: {known}", file=sys.stderr)
            return 2

    corpus.GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
    for spec in specs:
        measured = corpus.measure(spec)
        existing = corpus.read_golden(spec) if spec.golden_path.exists() else None
        spec.golden_path.write_text(
            json.dumps(measured, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        state = "unchanged" if existing == measured else "CHANGED"
        if existing is None:
            state = "new"
        print(f"{spec.name}: {state} -> {spec.golden_path.relative_to(REPO_ROOT)}")

    print("\nRead the diff before you commit it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
