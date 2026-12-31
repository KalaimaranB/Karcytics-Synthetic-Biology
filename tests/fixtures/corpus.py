"""The golden-file regression corpus: its constructs, and how each is measured.

One module, imported by both sides, so the recorded values and the checked
values can never be computed two different ways:

* ``scripts/regenerate_golden.py`` calls :func:`measure` and writes the result
  to ``tests/fixtures/golden/<name>.json``.
* ``tests/unit/test_golden_constructs.py`` calls :func:`measure` and compares.

What this corpus can and cannot catch
-------------------------------------
The golden values are whatever the engines produce today, so a value that is
already wrong is recorded as "correct" and this corpus will defend it. It
catches *change*, not error. Anything checked against an outside authority
belongs in ``docs/validation.md`` instead.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from karcytics_plugins.synthetic_biology.analysis.assembly import gel, restriction
from karcytics_plugins.synthetic_biology.analysis.assembly.amplification import amplify
from karcytics_plugins.synthetic_biology.analysis.assembly.vector_builder import (
    VectorAssemblyEngine,
)
from karcytics_plugins.synthetic_biology.analysis.models.domain import PlasmidVector

FIXTURE_DIR = Path(__file__).resolve().parent
CONSTRUCT_DIR = FIXTURE_DIR / "constructs"
GOLDEN_DIR = FIXTURE_DIR / "golden"

#: One panel for every construct, so a fragment-count change is comparable
#: across them. Six blunt-to-sticky six-cutters plus NdeI, which many
#: expression vectors carry at the start codon.
ENZYME_PANEL = ("EcoRI", "BamHI", "HindIII", "PstI", "SalI", "XhoI", "NdeI", "XbaI")

#: How many bases of the chosen target region are handed to the designer. A
#: whole CDS can be several kilobases; the designer only ever looks at the
#: ends, and a fixed window keeps the recorded run quick.
TARGET_WINDOW_BP = 900


@dataclass(frozen=True)
class ConstructSpec:
    """One corpus entry: a file, and the one region primers are designed for."""

    name: str
    filename: str
    #: What the sequence is and where it came from. Printed in failures so a
    #: regression names a construct a reader recognises.
    provenance: str
    #: Feature type whose first occurrence is the primer target. When the
    #: construct has no such feature, ``target_span`` is used instead.
    target_feature: str | None = "cds"
    target_span: tuple[int, int] | None = None

    @property
    def path(self) -> Path:
        return CONSTRUCT_DIR / self.filename

    @property
    def golden_path(self) -> Path:
        return GOLDEN_DIR / f"{self.name}.json"


#: Every construct in the corpus. Synthetic entries say so in ``provenance``
#: and in the GenBank COMMENT of the file itself.
CONSTRUCTS: tuple[ConstructSpec, ...] = (
    ConstructSpec(
        name="synthetic_gc_rich",
        filename="synthetic_gc_rich.gb",
        provenance=(
            "Synthetic. 843 bp at about 76% GC, built for this corpus so that the "
            "primer designer meets a composition it cannot satisfy at the default "
            "40-60% GC window."
        ),
    ),
    ConstructSpec(
        name="synthetic_at_rich",
        filename="synthetic_at_rich.gb",
        provenance=(
            "Synthetic. 843 bp at about 25% GC, the mirror of the GC-rich case: "
            "low-GC primers reach the target Tm only by growing long."
        ),
    ),
)


def load(spec: ConstructSpec) -> PlasmidVector:
    """Parse one construct through the same engine the application uses."""
    return VectorAssemblyEngine.parse_sequence_file(
        spec.path.read_text(encoding="utf-8"), "genbank"
    )


def target_region(spec: ConstructSpec, vector: PlasmidVector) -> tuple[int, int]:
    """The span primers are designed against, as a half-open interval."""
    if spec.target_span is not None:
        start, end = spec.target_span
    else:
        wanted = (spec.target_feature or "").lower()
        matches = [f for f in vector.features if f.feature_type.lower() == wanted]
        if not matches:
            raise LookupError(
                f"{spec.name}: no {wanted!r} feature to design against, and no target_span given"
            )
        feature = min(matches, key=lambda f: f.start)
        start, end = feature.start, feature.end
    return start, min(end, start + TARGET_WINDOW_BP)


def _gc_percent(sequence: str) -> float:
    if not sequence:
        return 0.0
    return 100.0 * sum(sequence.upper().count(b) for b in "GC") / len(sequence)


def _features(vector: PlasmidVector) -> list[dict[str, Any]]:
    return [
        {
            "type": f.feature_type,
            "name": f.name,
            "start": f.start,
            "end": f.end,
            "strand": f.strand,
            "length": f.length,
            "segments": [list(seg) for seg in f.parts],
            "wraps_origin": f.wraps_origin,
        }
        for f in vector.features
    ]


def _digest(vector: PlasmidVector) -> dict[str, Any]:
    result = restriction.digest(vector.sequence, ENZYME_PANEL, circular=vector.is_circular)
    return {
        "enzymes": list(result.enzymes),
        "cut": result.cut,
        "sites": [
            {"enzyme": s.enzyme, "site_start": s.site_start, "top_cut": s.top_cut}
            for s in result.sites
        ],
        "fragment_lengths": list(result.fragment_lengths),
    }


def _primers(vector: PlasmidVector, start: int, end: int) -> dict[str, Any]:
    target = vector.sequence[start:end]
    candidates = VectorAssemblyEngine.generate_primer_candidates(target)
    outcome = candidates.design_outcome
    record: dict[str, Any] = {
        "target_start": start,
        "target_end": end,
        "target_bp": len(target),
        "candidate_count": len(candidates),
        "outcome_status": outcome.status,
        "outcome_relaxed": getattr(outcome, "relaxed_constraint", None),
    }
    if candidates:
        top = candidates[0]
        fwd, rev = top["forward"], top["reverse"]
        record["top"] = {
            "forward": fwd.sequence,
            "reverse": rev.sequence,
            "forward_tm": fwd.calculated_tm,
            "reverse_tm": rev.calculated_tm,
            "forward_gc": fwd.gc_content,
            "reverse_gc": rev.gc_content,
            "forward_annealing_length": fwd.annealing_length,
            "reverse_annealing_length": rev.annealing_length,
            "product_bp": top["product_bp"],
            "score": top["score"],
            "verdict": top["summary"]["verdict"],
        }
    return record


def _amplicon(vector: PlasmidVector, primers: dict[str, Any]) -> dict[str, Any]:
    top = primers.get("top")
    if not top:
        return {"amplicon_count": 0, "lengths": []}
    result = amplify(
        vector.sequence,
        top["forward"],
        top["reverse"],
        circular=vector.is_circular,
    )
    return {
        "amplicon_count": len(result.amplicons),
        "lengths": [a.length for a in result.amplicons],
    }


def _gel(digest: dict[str, Any]) -> dict[str, Any]:
    lane = gel.digest_lane(digest["fragment_lengths"], name="digest")
    return {
        "bands": [
            {
                "size_bp": b.size_bp,
                "relative_mobility": b.relative_mobility,
                "out_of_range": b.out_of_range,
                "at_edge": b.at_edge,
            }
            for b in lane.bands
        ]
    }


def measure(spec: ConstructSpec) -> dict[str, Any]:
    """Everything the corpus records for one construct."""
    vector = load(spec)
    start, end = target_region(spec, vector)
    digest = _digest(vector)
    primers = _primers(vector, start, end)
    return {
        "name": spec.name,
        "provenance": spec.provenance,
        "construct": {
            "length": vector.length,
            "is_circular": vector.is_circular,
            "gc_percent": _gc_percent(vector.sequence),
            "feature_count": len(vector.features),
        },
        "features": _features(vector),
        "digest": digest,
        "primers": primers,
        "amplicon": _amplicon(vector, primers),
        "gel": _gel(digest),
    }


def read_golden(spec: ConstructSpec) -> dict[str, Any]:
    return json.loads(spec.golden_path.read_text(encoding="utf-8"))
