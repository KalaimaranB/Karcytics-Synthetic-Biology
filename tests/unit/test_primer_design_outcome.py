"""The set-level verdict on a ranked primer candidate list.

The defect these pin: ``summarise`` gives each candidate a pass / fail /
incomplete verdict and ``score`` returns a number whatever that verdict is, so
``generate_primer_candidates`` handed back an ordered list whose top entry
scored 0.93 even when every candidate in it had failed. A ranked list reads as
a recommendation, and these are oligos somebody orders.

The first test is the reproduction: a pET-style construct, an ORF clone with
full coverage required, and a target whose ends cannot yield a primer that is
not a self-dimer. Nothing in that set is usable, and the set has to say so.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from karcytics_plugins.synthetic_biology.analysis.assembly import primer_export
from karcytics_plugins.synthetic_biology.analysis.assembly import primer_screen as ps
from karcytics_plugins.synthetic_biology.analysis.assembly.design_outcome import (
    CUT_SITE_IN_INSERT,
    HARD_CONSTRAINTS,
    NO_SOLUTION,
    RELAXED,
    SATISFIED,
    SOFT_CONSTRAINTS,
    DesignOutcome,
    PrimerCandidateSet,
    evaluate_design_outcome,
    severity_of,
)
from karcytics_plugins.synthetic_biology.analysis.assembly.primer_rubric import PrimerRubric
from karcytics_plugins.synthetic_biology.analysis.assembly.vector_builder import (
    VectorAssemblyEngine as V,
)
from karcytics_plugins.synthetic_biology.analysis.citations import primer_screen_step

from .sequence_fixtures import (
    DIMER_PRONE_ORF,
    SYNTHETIC_ORF,
    insert_region,
    pet_style_vector,
)


@pytest.fixture
def app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _orf_from_pet_vector(insert: str) -> str:
    """Parse a pET-style FASTA and cut the insert back out of it.

    Deliberately the long way round: this is the path a student takes — import
    the vector, select the ORF, design primers to clone it — and the outcome
    has to be right at the end of that path, not only for a bare string.
    """
    vector = V.parse_sequence_file(pet_style_vector(insert), "fasta")
    start, end = insert_region(insert)
    orf = vector.sequence[start:end]
    assert orf == insert, "the fixture's own coordinates are wrong"
    return orf


# ── The reproduction ───────────────────────────────────────────────────


@pytest.mark.unit
def test_a_set_in_which_every_candidate_fails_is_not_a_ranked_answer():
    """Audit: 20 candidates, all failing self_dimer, top score 0.93.

    Before the set-level outcome this returned exactly that list with nothing
    to distinguish it from a set of usable primers.
    """
    orf = _orf_from_pet_vector(DIMER_PRONE_ORF)

    candidates = V.generate_primer_candidates(orf, limit=20, require_full_target=True)

    assert len(candidates) == 20
    assert all(c["summary"]["verdict"] == "fail" for c in candidates)
    assert all(ps.SELF_DIMER in c["summary"]["failed_names"] for c in candidates)
    # The score is untouched: it ranks candidates against each other and is not
    # being made to carry a judgement it never made.
    assert candidates[0]["score"] > 0.5

    outcome = candidates.design_outcome
    assert outcome.status == NO_SOLUTION
    assert outcome.passing_candidates == 0
    assert ps.SELF_DIMER in outcome.blocking_checks
    assert outcome.needs_warning


@pytest.mark.unit
def test_no_solution_names_the_checks_with_a_count_each():
    orf = _orf_from_pet_vector(DIMER_PRONE_ORF)
    outcome = V.generate_primer_candidates(orf, limit=20, require_full_target=True).design_outcome

    by_name = {t.name: t for t in outcome.tallies}
    assert by_name[ps.SELF_DIMER].failed == 20
    assert by_name[ps.SELF_DIMER].eliminated_all
    assert by_name[ps.SELF_DIMER].severity == "hard"
    # The reason it cannot be widened away is the module's own words, not a
    # view's guess.
    assert by_name[ps.SELF_DIMER].reason
    assert "self dimer" in outcome.summary
    assert outcome.remediation


# ── Relaxed ────────────────────────────────────────────────────────────


@pytest.mark.unit
def test_a_set_rescued_by_widening_a_soft_constraint_reports_relaxed():
    """The AT-rich start codon case: nothing passes a 40-60% GC window.

    This is the honest middle state. The primers are fine; the convention they
    are judged against is what does not fit, and saying so is different both
    from "here you go" and from "there is no answer".
    """
    orf = _orf_from_pet_vector(SYNTHETIC_ORF)

    candidates = V.generate_primer_candidates(orf, limit=20, require_full_target=True)

    assert all(c["summary"]["verdict"] == "fail" for c in candidates)
    outcome = candidates.design_outcome
    assert outcome.status == RELAXED
    assert outcome.passing_candidates == 0, "nothing passes as given"
    assert outcome.needs_warning

    relaxation = outcome.relaxation
    assert relaxation is not None
    assert relaxation.check == ps.GC_CONTENT
    assert relaxation.passing_candidates > 0
    # Which constraint, and to what value.
    changed = {name: (was, now) for name, was, now in relaxation.changes}
    assert changed["gc_min_percent"][0] == 40.0
    assert changed["gc_min_percent"][1] < 40.0
    assert relaxation.relaxed_to
    # In the provenance style the rubric already uses.
    assert relaxation.provenance_label in {
        "our convention",
        "our threshold, published mechanism",
        "published value",
    }
    assert relaxation.remediation.endswith(".")


@pytest.mark.unit
def test_relaxation_is_measured_from_the_rubric_in_force_not_the_default():
    """A course that already runs a wide window relaxes from *its* window."""
    wide = PrimerRubric(gc_min_percent=30.0, gc_max_percent=70.0, name="BIOL341 wide")
    orf = _orf_from_pet_vector(SYNTHETIC_ORF)

    candidates = V.generate_primer_candidates(orf, rubric=wide, limit=20, require_full_target=True)

    outcome = candidates.design_outcome
    if outcome.status == RELAXED:
        changed = {name: (was, now) for name, was, now in outcome.relaxation.changes}
        assert changed["gc_min_percent"][0] == 30.0
    else:
        # A wider window may already be satisfied, which is also correct — but
        # it must not be reported as a relaxation of a window nobody set.
        assert outcome.status == SATISFIED


@pytest.mark.unit
def test_a_hard_failure_is_never_relaxed_away():
    """No ladder step touches a dimer, a hairpin or a second binding site."""
    rubric = PrimerRubric()
    for soft in SOFT_CONSTRAINTS:
        for step in range(1, soft.max_steps + 1):
            widened = soft.widen(rubric, step)
            for hard_field in (
                "self_dimer_min_dg",
                "hetero_dimer_min_dg",
                "hairpin_min_dg",
                "three_prime_dimer_min_dg",
                "three_prime_window",
                "max_poly_run",
            ):
                assert getattr(widened, hard_field) == getattr(rubric, hard_field), (
                    f"{soft.check} step {step} moved {hard_field}"
                )


@pytest.mark.unit
def test_a_candidate_with_a_hard_failure_is_not_counted_as_rescuable():
    """Widening a window cannot clear what is wrong with this candidate."""
    candidates = [
        {
            "checks": [
                {"name": ps.GC_CONTENT, "passed": False, "observed_value": 34.0},
                {"name": ps.SELF_DIMER, "passed": False, "observed_value": -9.0},
            ],
            "summary": {"verdict": "fail"},
        }
    ]

    outcome = evaluate_design_outcome(candidates, PrimerRubric())

    assert outcome.status == NO_SOLUTION
    assert outcome.relaxation is None


# ── Satisfied ──────────────────────────────────────────────────────────


@pytest.mark.unit
def test_a_set_with_a_fully_passing_candidate_reports_satisfied():
    orf = _orf_from_pet_vector(SYNTHETIC_ORF)

    candidates = V.generate_primer_candidates(orf, limit=20)

    outcome = candidates.design_outcome
    assert outcome.status == SATISFIED
    assert outcome.passing_candidates >= 1
    assert outcome.relaxation is None
    assert not outcome.needs_warning
    assert candidates[0]["summary"]["verdict"] == "pass"


@pytest.mark.unit
def test_an_incomplete_candidate_does_not_count_as_passing():
    """A skipped check is not a pass, at the set level either."""
    candidates = [
        {
            "checks": [
                {"name": ps.GC_CONTENT, "passed": True, "observed_value": 50.0},
                {"name": ps.TEMPLATE_UNIQUENESS, "passed": None, "observed_value": None},
            ],
            "summary": {"verdict": "incomplete"},
        }
    ]

    outcome = evaluate_design_outcome(candidates, PrimerRubric())

    assert outcome.status == NO_SOLUTION
    assert outcome.passing_candidates == 0
    by_name = {t.name: t for t in outcome.tallies}
    assert by_name[ps.TEMPLATE_UNIQUENESS].skipped == 1


@pytest.mark.unit
def test_an_empty_set_is_not_satisfied():
    outcome = evaluate_design_outcome([], PrimerRubric())
    assert outcome.status == NO_SOLUTION
    assert outcome.candidates == 0
    assert outcome.remediation


# ── The classification, written down once ──────────────────────────────


@pytest.mark.unit
def test_every_screen_check_is_classified_soft_or_hard():
    """A check added to the screen has to be classified here, not at a call site."""
    for name in (*ps.SINGLE_CHECKS, *ps.PAIR_CHECKS):
        assert severity_of(name) in {"soft", "hard"}, f"{name} is unclassified"


@pytest.mark.unit
def test_the_classification_matches_what_the_task_requires():
    assert severity_of(ps.GC_CONTENT) == "soft"
    assert severity_of(ps.PAIR_TM_MATCH) == "soft"
    assert severity_of(ps.SELF_DIMER) == "hard"
    assert severity_of(CUT_SITE_IN_INSERT) == "hard"
    # Every hard constraint says why it is not negotiable.
    assert all(reason for reason in HARD_CONSTRAINTS.values())


@pytest.mark.unit
def test_soft_constraints_only_name_fields_the_rubric_has():
    fields = set(PrimerRubric.__dataclass_fields__)
    for soft in SOFT_CONSTRAINTS:
        assert set(soft.fields) <= fields
        assert soft.max_steps >= 1


@pytest.mark.unit
def test_each_soft_ladder_step_is_wider_than_the_last():
    rubric = PrimerRubric()
    for soft in SOFT_CONSTRAINTS:
        previous = rubric
        for step in range(1, soft.max_steps + 1):
            widened = soft.widen(rubric, step)
            assert soft.describe(widened) != soft.describe(previous) or step == 1
            previous = widened


# ── Backward compatibility ─────────────────────────────────────────────


@pytest.mark.unit
def test_the_return_value_is_still_a_list_of_the_same_dicts():
    orf = _orf_from_pet_vector(SYNTHETIC_ORF)

    candidates = V.generate_primer_candidates(orf, limit=5)

    assert isinstance(candidates, list)
    assert isinstance(candidates, PrimerCandidateSet)
    assert len(candidates) == 5
    assert candidates[0] is list(candidates)[0]
    for key in (
        "forward",
        "reverse",
        "checks",
        "summary",
        "score",
        "product_bp",
        "tm_delta",
        "covers_full_target",
        "coverage_note",
    ):
        assert key in candidates[0]


@pytest.mark.unit
def test_scores_are_unchanged_by_the_set_level_verdict():
    """The fix is at the set level; per-candidate scoring is untouched."""
    orf = _orf_from_pet_vector(DIMER_PRONE_ORF)
    candidates = V.generate_primer_candidates(orf, limit=20, require_full_target=True)
    for candidate in candidates:
        checks = [ps.RubricCheck.from_dict(c) for c in candidate["checks"]]
        assert candidate["score"] == pytest.approx(round(ps.score(checks), 4))


@pytest.mark.unit
def test_design_primers_still_returns_one_pair():
    fwd, rev = V.design_primers(SYNTHETIC_ORF)
    assert fwd.direction == "FWD" and rev.direction == "REV"


# ── Surfacing it ───────────────────────────────────────────────────────


@pytest.mark.unit
def test_the_methods_write_up_records_the_outcome_not_just_the_best_verdict():
    rubric = PrimerRubric()
    outcome = DesignOutcome(
        status=NO_SOLUTION,
        summary="No usable primer pair: all 20 candidates fail self dimer.",
        candidates=20,
        passing_candidates=0,
        blocking_checks=(ps.SELF_DIMER,),
    )

    entry = primer_screen_step(
        rubric=rubric, n_candidates=20, verdict="fail", design_outcome=outcome
    )

    parameters = entry["parameters"]
    assert parameters["design outcome"] == NO_SOLUTION
    assert parameters["outcome summary"] == outcome.summary
    assert parameters["checks eliminating every candidate"] == ps.SELF_DIMER


@pytest.mark.unit
def test_the_methods_write_up_names_the_relaxed_constraint_and_its_value():
    orf = _orf_from_pet_vector(SYNTHETIC_ORF)
    outcome = V.generate_primer_candidates(orf, limit=20, require_full_target=True).design_outcome
    assert outcome.status == RELAXED

    entry = primer_screen_step(
        rubric=PrimerRubric(), n_candidates=20, verdict="fail", design_outcome=outcome
    )

    relaxed = entry["parameters"]["constraint relaxed"]
    assert "GC window" in relaxed
    assert outcome.relaxation.relaxed_to in relaxed
    assert outcome.relaxation.provenance_label in relaxed


@pytest.mark.unit
def test_the_methods_write_up_is_unchanged_without_an_outcome():
    """The citation step's older callers keep their parameters exactly."""
    entry = primer_screen_step(rubric=PrimerRubric(), n_candidates=3, verdict="pass")
    assert "design outcome" not in entry["parameters"]
    assert entry["parameters"]["best verdict"] == "pass"


@pytest.mark.unit
def test_the_export_header_states_the_outcome():
    orf = _orf_from_pet_vector(DIMER_PRONE_ORF)
    candidates = V.generate_primer_candidates(orf, limit=20, require_full_target=True)

    csv_text = primer_export.to_csv(
        candidates[0], rubric_name="test", design_outcome=candidates.design_outcome
    )

    assert f"# Design outcome: {NO_SOLUTION}" in csv_text
    # And the stable columns are still the stable columns.
    assert ",".join(primer_export.CSV_COLUMNS) in csv_text


@pytest.mark.unit
def test_the_worker_forwards_the_set_rather_than_a_plain_list(app):
    """A ``Signal(list)`` would copy the set and drop the verdict en route."""
    from karcytics_plugins.synthetic_biology.ui.workers import PrimerCandidateWorker

    worker = PrimerCandidateWorker(
        target_sequence=DIMER_PRONE_ORF, limit=20, require_full_target=True
    )
    received = []
    worker.candidates_ready.connect(received.append)

    worker._execute()

    assert len(received) == 1
    assert received[0].design_outcome.status == NO_SOLUTION


@pytest.mark.unit
def test_the_dialog_warns_rather_than_showing_a_bare_ranked_list(app, destroy_after, monkeypatch):
    from karcytics_plugins.synthetic_biology.analysis.state import SynBioState
    from karcytics_plugins.synthetic_biology.ui.views import plasmid_assembly_view as view_module

    warnings: list[str] = []
    monkeypatch.setattr(
        view_module,
        "show_warning",
        lambda *args, **kwargs: warnings.append(kwargs.get("message", "")),
    )

    class _Controller:
        state = SynBioState()

    dialog = destroy_after(view_module.PrimerDesignDialog(DIMER_PRONE_ORF, _Controller()))
    candidates = V.generate_primer_candidates(DIMER_PRONE_ORF, limit=20, require_full_target=True)

    dialog._on_candidates(candidates)

    assert dialog.candidate_table.rowCount() == 20, "the ranking is still shown"
    assert dialog.outcome_banner.isVisible() or dialog.outcome_banner.text()
    assert NO_SOLUTION.replace("_", " ") in dialog.outcome_banner.text().lower() or (
        "no usable primer pair" in dialog.outcome_banner.text().lower()
    )
    assert warnings, "a set nothing in it solves was presented with no warning"


@pytest.mark.unit
def test_the_dialog_says_nothing_extra_when_the_set_is_satisfied(app, destroy_after, monkeypatch):
    from karcytics_plugins.synthetic_biology.analysis.state import SynBioState
    from karcytics_plugins.synthetic_biology.ui.views import plasmid_assembly_view as view_module

    warnings: list[str] = []
    monkeypatch.setattr(
        view_module, "show_warning", lambda *a, **k: warnings.append(k.get("message", ""))
    )

    class _Controller:
        state = SynBioState()

    dialog = destroy_after(view_module.PrimerDesignDialog(SYNTHETIC_ORF, _Controller()))
    candidates = V.generate_primer_candidates(SYNTHETIC_ORF, limit=5)

    dialog._on_candidates(candidates)

    assert candidates.design_outcome.status == SATISFIED
    assert not dialog.outcome_banner.text()
    assert not warnings


@pytest.mark.unit
def test_the_dialog_still_accepts_a_plain_list(app, destroy_after):
    """An older caller that hands over a list must not break the panel."""
    from karcytics_plugins.synthetic_biology.analysis.state import SynBioState
    from karcytics_plugins.synthetic_biology.ui.views import plasmid_assembly_view as view_module

    class _Controller:
        state = SynBioState()

    dialog = destroy_after(view_module.PrimerDesignDialog(SYNTHETIC_ORF, _Controller()))
    candidates = V.generate_primer_candidates(SYNTHETIC_ORF, limit=3)

    dialog._on_candidates(list(candidates))

    assert dialog.candidate_table.rowCount() == 3
    assert not dialog.outcome_banner.text()


@pytest.mark.unit
def test_an_unknown_rubric_field_is_not_invented_by_a_ladder():
    """``replace`` on a frozen dataclass would raise; this pins the fields exist."""
    rubric = replace(PrimerRubric(), name="pinned")
    for soft in SOFT_CONSTRAINTS:
        assert soft.widen(rubric, 1).name == "pinned"
