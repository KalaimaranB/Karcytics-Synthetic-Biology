"""Whether a *set* of primer candidates actually solves the design problem.

:mod:`primer_screen` judges one candidate at a time: each gets a pass / fail /
incomplete verdict, and :func:`~primer_screen.score` returns a number whatever
that verdict is, because the score exists to rank candidates against each
other. Ranking is not an answer, though, and the two were being conflated: a
set in which *every* candidate failed still came back as an ordered list whose
top entry scored 0.93, which reads as "here is your primer pair" rather than
"there isn't one". A student would have ordered those oligos.

The missing judgement is at the level of the set, so it is made here rather
than by changing what a candidate scores:

``satisfied``
    At least one candidate passes every constraint as given.
``relaxed``
    None passes as given, but candidates pass once one named *soft* constraint
    is widened. The outcome names the constraint, the value it was widened to,
    the provenance of that threshold, and what to do about it.
``no_solution``
    None passes even with a soft constraint widened. The outcome names the
    checks that eliminated the candidates, with a count per check.

Soft versus hard
----------------
A constraint is **soft** when it is a conventional window applied to a number
the screen already measured, and widening it changes only how strictly a
convention is enforced — the reaction still works, the design is just outside
what the rubric was asked to accept. It is **hard** when failing it means the
experiment itself does not do what the student wants: a self-dimer consumes
primer and competes with the template, two binding sites give two products, a
cut site inside the insert destroys the thing being cloned. No amount of
widening makes a hard failure acceptable, so the ladder never touches one.

That classification lives in this module, in :data:`SOFT_CONSTRAINTS` and
:data:`HARD_CONSTRAINTS`, so a call site cannot quietly decide for itself that
a dimer is negotiable.

Relaxation re-judges rather than re-screens. Every soft constraint is an
interval test on a value the candidate's check already carries
(``observed_value``), and none of the ladder's steps touches a thermodynamic
parameter, so widening a window cannot change any other check's result. Asking
whether a candidate would pass a wider window is therefore arithmetic on data
already computed, not another pass over the thermodynamics.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from .primer_rubric import PrimerRubric
from .primer_screen import (
    GC_CONTENT,
    HAIRPIN,
    HETERO_DIMER,
    PAIR_TM_MATCH,
    POLY_RUN,
    PRODUCT_SIZE,
    SELF_DIMER,
    TEMPLATE_UNIQUENESS,
    THREE_PRIME_CLAMP,
    label_of,
    provenance_of,
    remediation_for,
)

#: The three states of a set-level outcome.
SATISFIED = "satisfied"
RELAXED = "relaxed"
NO_SOLUTION = "no_solution"

#: A constraint this module classifies but :mod:`primer_screen` does not check:
#: whether a tail's enzyme also cuts inside the region being amplified. It is
#: evaluated against the insert elsewhere (``InternalSiteWorker``), and it is
#: named here so the hard/soft classification is complete rather than only
#: covering what one screen happens to measure.
CUT_SITE_IN_INSERT = "cut_site_in_insert"


# ── Soft constraints and how far each may be widened ───────────────────


@dataclass(frozen=True)
class SoftConstraint:
    """A relaxable rubric window, and the ladder for widening it.

    Attributes:
        check: The :mod:`primer_screen` check name this constraint decides.
        label: How the constraint is named to a user, e.g. ``"GC window"``.
        fields: The :class:`~primer_rubric.PrimerRubric` fields it reads, which
            is also where its provenance comes from.
        widen: ``(rubric, step) -> rubric`` for ``step`` >= 1, each step wider
            than the last.
        describe: ``(rubric) -> str`` — the widened window, as a user reads it.
        satisfies: ``(observed_value, rubric) -> bool`` — would this candidate's
            measured value pass under that rubric.
        max_steps: How far the ladder goes. Bounded deliberately: a window
            widened without limit always "passes", which would turn a real
            no-solution into a meaningless ``relaxed``.
    """

    check: str
    label: str
    fields: tuple[str, ...]
    widen: Callable[[PrimerRubric, int], PrimerRubric]
    describe: Callable[[PrimerRubric], str]
    satisfies: Callable[[Any, PrimerRubric], bool]
    max_steps: int


def _numeric(observed: Any) -> float | None:
    """``observed_value`` as a number, or None when it is not one."""
    if isinstance(observed, bool) or observed is None:
        return None
    if isinstance(observed, int | float):
        return float(observed)
    return None


def _in_range(observed: Any, low: float, high: float) -> bool:
    value = _numeric(observed)
    return value is not None and low <= value <= high


#: Five percentage points a step, to 20-80% at the widest. Past that a "GC
#: window" is not a window.
def _widen_gc(rubric: PrimerRubric, step: int) -> PrimerRubric:
    return replace(
        rubric,
        gc_min_percent=max(0.0, rubric.gc_min_percent - 5.0 * step),
        gc_max_percent=min(100.0, rubric.gc_max_percent + 5.0 * step),
    )


def _widen_pair_tm(rubric: PrimerRubric, step: int) -> PrimerRubric:
    return replace(rubric, pair_tm_tolerance=rubric.pair_tm_tolerance + 2.0 * step)


def _widen_product(rubric: PrimerRubric, step: int) -> PrimerRubric:
    factor = 2**step
    return replace(
        rubric,
        product_min_bp=max(1, int(rubric.product_min_bp / factor)),
        product_max_bp=int(rubric.product_max_bp * factor),
    )


def _widen_clamp(rubric: PrimerRubric, step: int) -> PrimerRubric:
    return replace(
        rubric,
        clamp_min_gc=max(0, rubric.clamp_min_gc - step),
        clamp_max_gc=min(rubric.clamp_window, rubric.clamp_max_gc + step),
    )


#: Every constraint this module is willing to widen, in the order it tries
#: them: the most conventional and least consequential first.
SOFT_CONSTRAINTS: tuple[SoftConstraint, ...] = (
    SoftConstraint(
        check=GC_CONTENT,
        label="GC window",
        fields=("gc_min_percent", "gc_max_percent"),
        widen=_widen_gc,
        describe=lambda r: f"{r.gc_min_percent:g}-{r.gc_max_percent:g}%",
        satisfies=lambda observed, r: _in_range(observed, r.gc_min_percent, r.gc_max_percent),
        max_steps=4,
    ),
    SoftConstraint(
        check=PAIR_TM_MATCH,
        label="pair Tm tolerance",
        fields=("pair_tm_tolerance",),
        widen=_widen_pair_tm,
        describe=lambda r: f"{r.pair_tm_tolerance:g} °C apart",
        satisfies=lambda observed, r: _in_range(observed, 0.0, r.pair_tm_tolerance),
        max_steps=5,
    ),
    SoftConstraint(
        check=THREE_PRIME_CLAMP,
        label="3' clamp window",
        fields=("clamp_window", "clamp_min_gc", "clamp_max_gc"),
        widen=_widen_clamp,
        describe=lambda r: f"{r.clamp_min_gc}-{r.clamp_max_gc} G/C in last {r.clamp_window}",
        satisfies=lambda observed, r: _in_range(observed, r.clamp_min_gc, r.clamp_max_gc),
        max_steps=2,
    ),
    SoftConstraint(
        check=PRODUCT_SIZE,
        label="product-size window",
        fields=("product_min_bp", "product_max_bp"),
        widen=_widen_product,
        describe=lambda r: f"{r.product_min_bp}-{r.product_max_bp} bp",
        satisfies=lambda observed, r: _in_range(observed, r.product_min_bp, r.product_max_bp),
        max_steps=2,
    ),
)

#: Checks that are never widened, and why in one phrase each. Shown to a user
#: alongside a ``no_solution``, so the reason a set cannot be rescued is the
#: module's own words rather than a view's guess.
HARD_CONSTRAINTS: dict[str, str] = {
    SELF_DIMER: (
        "a self-dimer consumes primer and competes with the template, so a "
        "wider cutoff would not make the reaction work"
    ),
    HETERO_DIMER: (
        "a 3'-anchored heterodimer primes itself, so the two primers cannot be "
        "used together whatever the cutoff"
    ),
    HAIRPIN: (
        "a stem holding the 3' end shut blocks extension from it, which no threshold changes"
    ),
    POLY_RUN: (
        "a long single-base run slips during synthesis and extension, which is "
        "a property of the oligo, not of the rubric"
    ),
    TEMPLATE_UNIQUENESS: (
        "more than one binding site means more than one product, so this is not a matter of degree"
    ),
    CUT_SITE_IN_INSERT: (
        "digesting the product would cut the insert apart, which defeats the "
        "cloning the primers are for"
    ),
}

#: Soft, hard, or neither — one lookup, derived from the two tables above so
#: the classification cannot disagree with itself.
_SOFT_BY_CHECK: dict[str, SoftConstraint] = {c.check: c for c in SOFT_CONSTRAINTS}


def severity_of(check_name: str) -> str:
    """``"soft"``, ``"hard"``, or ``"unclassified"`` for a check name.

    ``unclassified`` is returned rather than guessed at: a check added to the
    screen without being classified here should read as unclassified in the
    outcome, not be assumed negotiable.
    """
    if check_name in _SOFT_BY_CHECK:
        return "soft"
    if check_name in HARD_CONSTRAINTS:
        return "hard"
    return "unclassified"


# ── The outcome ────────────────────────────────────────────────────────


@dataclass(frozen=True)
class CheckTally:
    """How many candidates in the set a single check accounted for.

    Attributes:
        name: The check name.
        severity: ``soft``, ``hard`` or ``unclassified``.
        failed: Candidates in which the check failed.
        skipped: Candidates in which it could not be evaluated. Counted
            separately because an unevaluated check is not a pass, and a set
            that is entirely ``incomplete`` has to name something too.
        eliminated_all: True when every candidate in the set failed it. This
            is the check that "eliminated the candidates", as opposed to one
            that merely cost some of them.
        reason: Why a hard constraint is not negotiable; empty for a soft one.
        remediation: What to do about it, from the screen's own advice.
    """

    name: str
    severity: str
    failed: int
    skipped: int
    eliminated_all: bool
    reason: str = ""
    remediation: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "severity": self.severity,
            "failed": self.failed,
            "skipped": self.skipped,
            "eliminated_all": self.eliminated_all,
            "reason": self.reason,
            "remediation": self.remediation,
        }


@dataclass(frozen=True)
class Relaxation:
    """The single soft constraint whose widening rescued the set.

    Attributes:
        check: The check name it decides.
        label: Its user-facing name, e.g. ``"GC window"``.
        fields: The rubric fields that were changed.
        changes: ``(field, from, to)`` per changed field, so a write-up can
            state the value and not just the direction.
        relaxed_to: The widened window as a user reads it, e.g. ``"30-70%"``.
        steps: How many rungs of the ladder it took.
        provenance: ``convention`` / ``sourced`` / ``mixed``, as the rubric
            records it.
        provenance_label: The badge phrase — "our convention", "our threshold,
            published mechanism", "published value" — so the relaxed value is
            labelled the same way every other threshold in the UI is.
        passing_candidates: How many candidates pass once it is widened.
        remediation: One sentence on what to do about it.
    """

    check: str
    label: str
    fields: tuple[str, ...]
    changes: tuple[tuple[str, float, float], ...]
    relaxed_to: str
    steps: int
    provenance: str
    provenance_label: str
    passing_candidates: int
    remediation: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "check": self.check,
            "label": self.label,
            "fields": list(self.fields),
            "changes": [{"field": f, "from": a, "to": b} for f, a, b in self.changes],
            "relaxed_to": self.relaxed_to,
            "steps": self.steps,
            "provenance": self.provenance,
            "provenance_label": self.provenance_label,
            "passing_candidates": self.passing_candidates,
            "remediation": self.remediation,
        }


@dataclass(frozen=True)
class DesignOutcome:
    """Whether the candidate set solves the design problem, and on what terms.

    Attributes:
        status: :data:`SATISFIED`, :data:`RELAXED` or :data:`NO_SOLUTION`.
        summary: One sentence, for a status line or a banner.
        candidates: How many candidates the outcome describes.
        passing_candidates: How many pass every constraint as given.
        relaxation: The constraint that was widened, when ``status`` is
            :data:`RELAXED`; None otherwise.
        tallies: Per-check counts, worst first.
        blocking_checks: Names of the checks every candidate failed. Empty
            when no single check accounts for the whole set.
        remediation: What to do next, in the second person.
    """

    status: str
    summary: str
    candidates: int
    passing_candidates: int
    relaxation: Relaxation | None = None
    tallies: tuple[CheckTally, ...] = ()
    blocking_checks: tuple[str, ...] = ()
    remediation: str = ""

    @property
    def is_satisfied(self) -> bool:
        return self.status == SATISFIED

    @property
    def needs_warning(self) -> bool:
        """True when a view must not present the set as a plain ranked list."""
        return self.status != SATISFIED

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "summary": self.summary,
            "candidates": self.candidates,
            "passing_candidates": self.passing_candidates,
            "relaxation": self.relaxation.to_dict() if self.relaxation else None,
            "tallies": [t.to_dict() for t in self.tallies],
            "blocking_checks": list(self.blocking_checks),
            "remediation": self.remediation,
        }


# ── Evaluation ─────────────────────────────────────────────────────────


@dataclass(frozen=True)
class _CandidateChecks:
    """One candidate reduced to what the set-level judgement needs."""

    failed: dict[str, Any] = field(default_factory=dict)
    skipped: frozenset[str] = frozenset()

    @property
    def passes_as_given(self) -> bool:
        return not self.failed and not self.skipped


def _reduce(candidate: dict[str, Any]) -> _CandidateChecks:
    """Collect a candidate's failing and unevaluated checks.

    A candidate carries one check per primer for the single-primer rules, so a
    name can appear twice; the worse observed value is kept, because a window
    wide enough for the worse one is wide enough for both.
    """
    failed: dict[str, Any] = {}
    skipped: set[str] = set()
    for check in candidate.get("checks", ()):
        name = str(check.get("name", ""))
        passed = check.get("passed")
        if passed is False:
            observed = check.get("observed_value")
            if name not in failed:
                failed[name] = observed
            else:
                failed[name] = _worse(failed[name], observed)
        elif passed is None:
            skipped.add(name)
    return _CandidateChecks(failed=failed, skipped=frozenset(skipped))


def _worse(left: Any, right: Any) -> Any:
    """Whichever of two observed values is further from any plausible window.

    Only used to pick between two readings of the same check on the two
    primers of a pair. Non-numeric readings are left alone.
    """
    a, b = _numeric(left), _numeric(right)
    if a is None:
        return right if b is not None else left
    if b is None:
        return left
    # Both are failures already; the one with the larger magnitude of departure
    # is the one a widened window has to reach.
    return left if abs(a) >= abs(b) else right


def _tally(reduced: list[_CandidateChecks]) -> tuple[CheckTally, ...]:
    """Per-check counts over the set, worst first."""
    names: dict[str, None] = {}
    for item in reduced:
        for name in item.failed:
            names.setdefault(name, None)
        for name in item.skipped:
            names.setdefault(name, None)

    total = len(reduced)
    tallies = []
    for name in names:
        failed = sum(1 for item in reduced if name in item.failed)
        skipped = sum(1 for item in reduced if name in item.skipped)
        severity = severity_of(name)
        tallies.append(
            CheckTally(
                name=name,
                severity=severity,
                failed=failed,
                skipped=skipped,
                eliminated_all=total > 0 and failed == total,
                reason=HARD_CONSTRAINTS.get(name, ""),
                remediation=remediation_for(name),
            )
        )
    # Hard before soft at equal counts: a hard failure is the one that decides
    # whether the set can be rescued at all.
    order = {"hard": 0, "unclassified": 1, "soft": 2}
    tallies.sort(key=lambda t: (-t.failed - t.skipped, order.get(t.severity, 1), t.name))
    return tuple(tallies)


def _relaxation_for(reduced: list[_CandidateChecks], rubric: PrimerRubric) -> Relaxation | None:
    """The first soft constraint whose widening makes some candidate pass.

    A candidate is only rescuable when the named soft check is the *only*
    thing wrong with it: widening a window cannot clear a hard failure or
    supply a check that could not be evaluated.
    """
    for soft in SOFT_CONSTRAINTS:
        rescuable = [
            item for item in reduced if set(item.failed) == {soft.check} and not item.skipped
        ]
        if not rescuable:
            continue
        for step in range(1, soft.max_steps + 1):
            widened = soft.widen(rubric, step)
            passing = [
                item for item in rescuable if soft.satisfies(item.failed[soft.check], widened)
            ]
            if not passing:
                continue
            changes = tuple(
                (name, float(getattr(rubric, name)), float(getattr(widened, name)))
                for name in soft.fields
                if getattr(rubric, name) != getattr(widened, name)
            )
            return Relaxation(
                check=soft.check,
                label=soft.label,
                fields=soft.fields,
                changes=changes,
                relaxed_to=soft.describe(widened),
                steps=step,
                provenance=provenance_of(*soft.fields),
                provenance_label=label_of(*soft.fields),
                passing_candidates=len(passing),
                remediation=(
                    f"Set the rubric's {soft.label} to {soft.describe(widened)} and re-run "
                    "if that is acceptable for this experiment, or keep the window as it "
                    f"is and treat these primers as a design that misses it — either "
                    "way, record which you chose."
                ),
            )
    return None


def _no_solution_summary(tallies: tuple[CheckTally, ...], total: int) -> tuple[str, str]:
    """The sentence and the advice for a set nothing rescues."""
    blocking = [t for t in tallies if t.eliminated_all]
    worst = blocking[0] if blocking else (tallies[0] if tallies else None)
    if worst is None:
        return (
            f"No usable primer pair: all {total} candidates were rejected.",
            "Choose a different region to amplify.",
        )
    if worst.eliminated_all:
        # Name every check that took out the whole set, not just the first:
        # fixing one of several and finding the set still empty is the kind of
        # surprise this outcome exists to prevent.
        blocking_names = tuple(t.name for t in blocking)
        names = _readable(blocking_names)
        scope = f"all {total}"
    else:
        blocking_names = (worst.name,)
        names = _readable(blocking_names)
        scope = f"{worst.failed} of {total}"
    # The reason belongs to one check, so it is only attached when one check
    # is named; with several, the per-check tallies carry their own.
    reason = f" — {worst.reason}" if worst.reason and len(blocking_names) == 1 else ""
    summary = f"No usable primer pair: {scope} candidates fail {names}{reason}."
    return summary, worst.remediation


def _readable(names: tuple[str, ...]) -> str:
    """Check names as prose: ``"self dimer, hairpin and hetero dimer"``."""
    words = [name.replace("_", " ") for name in names]
    if len(words) == 1:
        return words[0]
    return ", ".join(words[:-1]) + f" and {words[-1]}"


def evaluate_design_outcome(
    candidates: list[dict[str, Any]], rubric: PrimerRubric | None = None
) -> DesignOutcome:
    """Judge a ranked candidate set as a whole.

    Args:
        candidates: The candidate dicts a generator returned, each carrying
            ``checks`` as produced by :mod:`primer_screen`.
        rubric: The rubric the candidates were screened against; its defaults
            are used when None. The relaxation ladder is relative to it, so a
            course that already runs a wide GC window is reported as widening
            from *its* window, not from this module's.

    Returns:
        A :class:`DesignOutcome` describing the set. An empty set is reported
        as :data:`NO_SOLUTION` with no tallies — there is nothing to blame, but
        it is certainly not satisfied.
    """
    rub = rubric or PrimerRubric()
    reduced = [_reduce(c) for c in candidates]
    total = len(reduced)
    passing = sum(1 for item in reduced if item.passes_as_given)

    if passing:
        return DesignOutcome(
            status=SATISFIED,
            summary=(
                f"{passing} of {total} candidates pass every constraint as given."
                if total > 1
                else "The candidate passes every constraint as given."
            ),
            candidates=total,
            passing_candidates=passing,
            tallies=_tally(reduced),
        )

    if not total:
        return DesignOutcome(
            status=NO_SOLUTION,
            summary="No primer candidates could be generated for this target.",
            candidates=0,
            passing_candidates=0,
            remediation=(
                "Widen the length or offset window in the rubric, or choose a "
                "different region to amplify."
            ),
        )

    tallies = _tally(reduced)
    relaxation = _relaxation_for(reduced, rub)
    if relaxation is not None:
        return DesignOutcome(
            status=RELAXED,
            summary=(
                f"No candidate passes as given; {relaxation.passing_candidates} of "
                f"{total} pass with the {relaxation.label} widened to "
                f"{relaxation.relaxed_to} ({relaxation.provenance_label})."
            ),
            candidates=total,
            passing_candidates=0,
            relaxation=relaxation,
            tallies=tallies,
            blocking_checks=tuple(t.name for t in tallies if t.eliminated_all),
            remediation=relaxation.remediation,
        )

    summary, remediation = _no_solution_summary(tallies, total)
    return DesignOutcome(
        status=NO_SOLUTION,
        summary=summary,
        candidates=total,
        passing_candidates=0,
        tallies=tallies,
        blocking_checks=tuple(t.name for t in tallies if t.eliminated_all),
        remediation=remediation,
    )


class PrimerCandidateSet(list):  # type: ignore[type-arg]
    """The ranked candidates, plus the set-level verdict on them.

    A ``list`` subclass rather than a new container: every existing caller
    indexes, iterates and measures the return value of
    ``generate_primer_candidates``, and those all keep working untouched. The
    only addition is :attr:`design_outcome`.

    Note that ``list(candidate_set)`` drops the outcome, as a plain copy
    should. A caller that forwards the set onward — a Qt signal, say — has to
    forward the set itself.
    """

    __slots__ = ("design_outcome",)

    def __init__(self, candidates: Any = (), design_outcome: DesignOutcome | None = None) -> None:
        super().__init__(candidates)
        self.design_outcome: DesignOutcome = design_outcome or DesignOutcome(
            status=NO_SOLUTION,
            summary="No primer candidates could be generated for this target.",
            candidates=0,
            passing_candidates=0,
        )


__all__ = [
    "CUT_SITE_IN_INSERT",
    "HARD_CONSTRAINTS",
    "NO_SOLUTION",
    "RELAXED",
    "SATISFIED",
    "SOFT_CONSTRAINTS",
    "CheckTally",
    "DesignOutcome",
    "PrimerCandidateSet",
    "Relaxation",
    "SoftConstraint",
    "evaluate_design_outcome",
    "severity_of",
]
