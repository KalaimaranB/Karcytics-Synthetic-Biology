"""The long primer-design course must be runnable, and its numbers must be true.

``test_plasmid_assembly_course`` establishes why a course needs tests at all: a
course is data, so a broken route, an unexplained wrong answer or a spotlight
naming a widget nobody set raises nothing on import and is invisible until a
student is sitting in front of it. The first two sections here are that same
contract applied to this course, with the walk mirroring the driver.

The third section is new, and is the reason this course can be trusted. Its
lessons quote specific primer sequences, melting temperatures and verdicts for
five named templates, and a student is told to compare them with their own
screen. So the templates and the quoted figures are checked against the engine:

* each teaching template still has the property its lesson is about — the
  GC-rich one is still GC-rich, the hairpin trap still fails on a hairpin, the
  repeat still gives a forward primer two binding sites;
* every entry in ``ANSWER_KEYS`` is what the engine returns right now;
* every primer sequence and Tm written into a lesson's text appears in
  ``ANSWER_KEYS``, so a figure cannot be edited into prose on its own;
* the one real sequence in the set is the fragment it claims to be: length,
  reading frame and restriction map all checked.

If the Tm model, the rubric or the candidate search changes, these fail and
name what to rewrite, rather than leaving a lesson quoting a number the app no
longer shows.
"""

from __future__ import annotations

import re

import pytest
from Bio.Seq import Seq
from karcytics_sdk.plugin.tutorial_models import (
    QUESTION_CHECK,
    QUESTION_PREDICT,
    ActionStep,
    BaseStep,
    BranchingStep,
    InteractionStep,
    QuestionStep,
    VerificationStep,
)
from PySide6.QtWidgets import QApplication, QWidget

from karcytics_plugins.synthetic_biology.analysis.assembly import restriction
from karcytics_plugins.synthetic_biology.analysis.assembly.primer_rubric import PrimerRubric
from karcytics_plugins.synthetic_biology.analysis.assembly.primer_screen import (
    count_binding_sites,
    gc_percent,
    longest_homopolymer,
)
from karcytics_plugins.synthetic_biology.analysis.assembly.thermodynamics import hairpin
from karcytics_plugins.synthetic_biology.analysis.assembly.vector_builder import (
    VectorAssemblyEngine,
)
from karcytics_plugins.synthetic_biology.analysis.state import SynBioState
from karcytics_plugins.synthetic_biology.tutorials import ALL_COURSES
from karcytics_plugins.synthetic_biology.tutorials.context import (
    PrimerDialogSnapshot,
    SynBioAcademyContext,
)
from karcytics_plugins.synthetic_biology.tutorials.example_sequences import (
    ALL_EXAMPLES,
    ANSWER_KEYS,
    AT_REPEAT_TEMPLATE,
    CAPSTONE_FWD_TAIL,
    CAPSTONE_REV_TAIL,
    GC_RICH_TEMPLATE,
    HAIRPIN_TEMPLATE,
    LACZ_ALPHA,
)
from karcytics_plugins.synthetic_biology.tutorials.primer_design import (
    TARGETED_WIDGETS,
    primer_design_course,
)
from karcytics_plugins.synthetic_biology.tutorials.validators import (
    BothTailsAdded,
    TargetTmMovedOff,
)
from karcytics_plugins.synthetic_biology.ui.controllers.plasmid_controller import (
    PlasmidAssemblyController,
)
from karcytics_plugins.synthetic_biology.ui.main_panel import SynBioPanel
from karcytics_plugins.synthetic_biology.ui.views.plasmid_assembly_view import (
    PrimerDesignDialog,
)

COURSE = primer_design_course

#: The steps whose job is to (re)open the primer dialog. The walk below opens a
#: real dialog at the first of them, which is what makes the dialog's own
#: widgets visible for every later step that points at one.
_DIALOG_OPENERS = (
    "pd_open_dialog",
    "pd_ex3_open_dialog",
    "pd_ex2_open_dialog",
    "pd_ex4_open_dialog",
    "pd_capstone_open_dialog",
)


def _ids() -> set[str]:
    return {step.id for step in COURSE.steps}


def _routes(step: BaseStep) -> list[str]:
    """Every step id this step can hand control to."""
    targets = [step.next_step_id]
    targets.extend(getattr(step, "options", {}).values())
    for attr in ("on_success_step_id", "on_fail_step_id", "resume_step_id"):
        targets.append(getattr(step, attr, None))
    return [t for t in targets if t]


# ── The course is registered and the graph closes ──────────────────────


@pytest.mark.unit
def test_the_course_is_exported_for_registration():
    assert COURSE in ALL_COURSES, "a course the panel never registers cannot be taken"


@pytest.mark.unit
def test_the_course_identifies_itself_for_the_catalogue():
    assert COURSE.id == "synbio_primer_design_v1"
    assert COURSE.title and COURSE.description
    assert COURSE.estimated_minutes > 0, "the catalogue card shows this"
    assert COURSE.badge_reward and COURSE.badge_icon


@pytest.mark.unit
def test_it_is_the_long_course_it_claims_to_be():
    """The whole point of this course is the depth the 25-minute tour lacks.

    Pinned loosely: the claim in the title and the catalogue is that this one
    goes further, and a course that shrank back to tour length would be
    advertising something it no longer does.
    """
    short = next(c for c in ALL_COURSES if c.id == "synbio_plasmid_assembly_v1")
    assert COURSE.estimated_minutes >= 2 * short.estimated_minutes
    assert len(COURSE.steps) >= 2 * len(short.steps)


@pytest.mark.unit
def test_step_ids_are_unique():
    ids = [step.id for step in COURSE.steps]
    assert len(ids) == len(set(ids)), "duplicate step ids make routing ambiguous"


@pytest.mark.unit
def test_every_route_points_at_a_real_step():
    known = _ids() | {"__complete__"}
    dangling = {
        step.id: [t for t in _routes(step) if t not in known]
        for step in COURSE.steps
        if any(t not in known for t in _routes(step))
    }
    assert not dangling, f"routes to nowhere: {dangling}"


@pytest.mark.unit
def test_every_step_is_reachable_from_the_first():
    by_id = {step.id: step for step in COURSE.steps}
    seen: set[str] = set()
    stack = [COURSE.steps[0].id]
    while stack:
        current = stack.pop()
        if current in seen or current not in by_id:
            continue
        seen.add(current)
        stack.extend(_routes(by_id[current]))
    assert seen == _ids(), f"unreachable steps: {_ids() - seen}"


@pytest.mark.unit
def test_no_step_is_a_dead_end():
    stranded = [
        step.id
        for step in COURSE.steps
        if not _routes(step) and not isinstance(step, BranchingStep)
    ]
    assert not stranded, f"steps with no way out: {stranded}"


@pytest.mark.unit
def test_the_course_ends_on_a_completion_branch():
    final = COURSE.steps[-1]
    assert isinstance(final, BranchingStep)
    assert "__complete__" in final.options.values(), "the badge is never awarded"


# ── Questions teach, and predictions are paid off ──────────────────────


@pytest.mark.unit
def test_the_course_asks_a_lot_of_questions():
    """A 70-minute course that stops asking is a slideshow with extra steps."""
    questions = [s for s in COURSE.steps if isinstance(s, QuestionStep)]
    assert len(questions) >= 12


@pytest.mark.unit
def test_every_wrong_answer_explains_itself():
    for step in COURSE.steps:
        if not isinstance(step, QuestionStep):
            continue
        for choice in step.choices:
            if step.kind == QUESTION_CHECK and not choice.correct:
                assert choice.feedback, f"{step.id}: wrong answer with no explanation"


@pytest.mark.unit
def test_check_questions_explain_the_answer():
    for step in COURSE.steps:
        if isinstance(step, QuestionStep) and step.kind == QUESTION_CHECK:
            assert step.explanation, f"{step.id} is a check question with no explanation"
            assert any(c.correct for c in step.choices), f"{step.id} has no correct answer"


@pytest.mark.unit
def test_every_prediction_is_revealed_later():
    """A prediction nobody is shown back is a question that wasted their time."""
    predictions = {
        step.question_id
        for step in COURSE.steps
        if isinstance(step, QuestionStep) and step.kind == QUESTION_PREDICT and step.question_id
    }
    revealed = {
        qid for qid in predictions for step in COURSE.steps if f"{{answer:{qid}}}" in step.text
    }
    assert predictions == revealed, f"predictions never shown back: {predictions - revealed}"


# ── Verification steps are answerable ──────────────────────────────────


@pytest.mark.unit
def test_every_verification_step_has_a_validator():
    naked = [s.id for s in COURSE.steps if isinstance(s, VerificationStep) and s.validator is None]
    assert not naked, f"verification steps that check nothing: {naked}"


@pytest.mark.unit
def test_blocking_steps_let_the_learner_act():
    for step in COURSE.steps:
        if isinstance(step, VerificationStep) and step.hide_next_button:
            assert step.allow_interaction, (
                f"{step.id} hides Next and blocks interaction, so it cannot be satisfied"
            )


@pytest.mark.unit
def test_every_step_inside_the_dialog_can_recover_if_it_closes():
    """The course closes and reopens the dialog four times, by design.

    Each block of in-dialog steps therefore needs its own way back, or a
    learner whose dialog went away mid-block is stuck with a hidden Next.
    """
    for opener in _DIALOG_OPENERS:
        assert opener in _ids(), f"{opener} is not a step of this course"
        assert any(getattr(s, "resume_step_id", None) == opener for s in COURSE.steps), (
            f"nothing resumes at {opener}, so a closed dialog is unrecoverable there"
        )


# ── The spotlights resolve ─────────────────────────────────────────────


@pytest.mark.unit
def test_the_course_actually_spotlights_something():
    assert len(TARGETED_WIDGETS) > 10, "a course that highlights nothing is a slideshow"


def _resolves(panel, name: str) -> bool:
    """`_update_targets` + `_find_in_other_windows`, as the driver has them."""
    if any(w.isVisible() for w in panel.findChildren(QWidget, name)):
        return True
    own_window = panel.window()
    for top in QApplication.topLevelWidgets():
        if top is own_window or not top.isVisible():
            continue
        if top.objectName() == name:
            return True
        if any(w.isVisible() for w in top.findChildren(QWidget, name)):
            return True
    return False


#: Inner tab each step asks the learner to open, applied once that step has run.
#: The walk has to follow these, not just the openings: once the course has sent
#: the learner to Amplification, the candidate table is no longer visible, so a
#: later step pointing at it is only resolvable because the course sends them
#: back.
_INNER_TABS = {"pd_capstone_amplification": 1, "pd_back_to_candidates": 0}


@pytest.fixture(scope="module")
def walked_course(request) -> dict[str, list[str]]:
    """Walk the whole course against a real panel; report what each step resolves.

    Mirrors ``test_plasmid_assembly_course``'s fixture, and for the same
    reason: standing alone every widget in a view is visible, but inside the
    panel the view sits in a tab stack that opens on another tab, and
    ``AcademyStepDriver`` discards any target whose ``isVisible()`` is False.
    Approximating the driver here would pass while the course pointed at
    nothing.

    The dialog is opened at the first step that opens one and left open, since
    the lessons that follow each reopening point at the same dialog widgets.
    """
    QApplication.instance() or QApplication([])
    panel = SynBioPanel()
    panel.resize(1700, 1050)
    panel.show()
    request.addfinalizer(panel.deleteLater)

    holder: dict[str, object] = {}
    unresolved: dict[str, list[str]] = {}

    for step in COURSE.steps:
        action = getattr(step, "action", None)
        if callable(action):
            action(panel)
        if step.id in _DIALOG_OPENERS and "dialog" not in holder:
            dialog = PrimerDesignDialog(
                LACZ_ALPHA.sequence, PlasmidAssemblyController(SynBioState()), parent=panel
            )
            dialog.setModal(False)
            dialog.show()
            holder["dialog"] = dialog
            request.addfinalizer(dialog.deleteLater)
        QApplication.processEvents()

        names = step.target_widget_names or []
        if names:
            unresolved[step.id] = [n for n in names if not _resolves(panel, n)]

        dialog = holder.get("dialog")
        if step.id in _INNER_TABS and dialog is not None:
            dialog.tabs.setCurrentIndex(_INNER_TABS[step.id])
            QApplication.processEvents()

    return unresolved


@pytest.mark.unit
def test_every_step_with_targets_highlights_something(walked_course):
    blind = {
        sid: names
        for sid, names in walked_course.items()
        if names
        and len(names) == len(next(s for s in COURSE.steps if s.id == sid).target_widget_names)
    }
    assert not blind, f"steps that would highlight nothing: {blind}"


@pytest.mark.unit
def test_the_course_switches_to_the_plasmid_tab_before_pointing_at_it():
    action_steps = [s for s in COURSE.steps if isinstance(s, ActionStep)]
    assert action_steps, "no step navigates; the course assumes the learner is already there"

    first_targeting = next(s for s in COURSE.steps if s.target_widget_names)
    order = [s.id for s in COURSE.steps]
    assert order.index(action_steps[0].id) < order.index(first_targeting.id)


@pytest.mark.unit
def test_the_navigation_step_survives_a_panel_that_cannot_navigate():
    action = next(s for s in COURSE.steps if isinstance(s, ActionStep)).action
    assert action is not None
    action(object())  # no show_plasmid_tab: must be a no-op, not a crash


@pytest.mark.unit
def test_actionable_steps_point_at_the_control_to_use(walked_course):
    for step in COURSE.steps:
        if not isinstance(step, InteractionStep | VerificationStep):
            continue
        assert step.target_widget_names, f"{step.id} asks for an action but points at nothing"
        assert walked_course.get(step.id) != step.target_widget_names, (
            f"{step.id} points only at widgets that are not visible when it runs"
        )


@pytest.mark.unit
def test_a_tab_switch_points_at_the_tabs_not_the_page(walked_course):
    """Spotlighting the QTabWidget lights the content and leaves the tabs dim."""
    for step_id in _INNER_TABS:
        step = next(s for s in COURSE.steps if s.id == step_id)
        assert step.target_widget_names == ["primer_result_tabbar"], (
            f"{step_id} must point at the tab bar, not the tab widget"
        )
        assert not walked_course[step_id]


@pytest.mark.unit
def test_targets_are_derived_from_the_steps_not_duplicated():
    used = {name for step in COURSE.steps for name in (step.target_widget_names or [])}
    assert set(TARGETED_WIDGETS) == used


# ── The new validators ─────────────────────────────────────────────────


@pytest.mark.unit
def test_context_validators_fail_closed_without_a_context():
    for validator in (BothTailsAdded(), TargetTmMovedOff()):
        assert validator.check(None, None) is False
        assert validator.check(None, "not a context") is False


@pytest.mark.unit
def test_both_tails_needs_both():
    def ctx(fwd: bool, rev: bool) -> SynBioAcademyContext:
        return SynBioAcademyContext(
            primer_dialog=PrimerDialogSnapshot(
                is_open=True, has_forward_tail=fwd, has_reverse_tail=rev
            )
        )

    validator = BothTailsAdded()
    assert validator.check(None, ctx(True, True))
    assert not validator.check(None, ctx(True, False))
    assert not validator.check(None, ctx(False, True))


@pytest.mark.unit
def test_both_tails_says_which_box_is_still_empty():
    """Three different situations need three different sentences."""
    reasons = set()
    for fwd, rev in ((False, False), (True, False), (False, True)):
        failure = BothTailsAdded().describe(
            None,
            SynBioAcademyContext(
                primer_dialog=PrimerDialogSnapshot(
                    is_open=True, has_forward_tail=fwd, has_reverse_tail=rev
                )
            ),
        )
        assert failure is not None
        reasons.add(failure.reason)
    assert len(reasons) == 3


@pytest.mark.unit
def test_target_tm_moved_off_accepts_any_deliberate_change():
    def ctx(tm: float) -> SynBioAcademyContext:
        return SynBioAcademyContext(primer_dialog=PrimerDialogSnapshot(is_open=True, target_tm=tm))

    validator = TargetTmMovedOff()
    assert not validator.check(None, ctx(60.0))
    assert not validator.check(None, ctx(0.0)), "an unread spin box is not a change"
    assert validator.check(None, ctx(58.0))
    assert validator.check(None, ctx(65.0))


@pytest.mark.unit
def test_target_tm_tells_a_closed_dialog_apart_from_an_unmoved_box():
    closed = TargetTmMovedOff().describe(None, SynBioAcademyContext())
    unmoved = TargetTmMovedOff().describe(
        None, SynBioAcademyContext(primer_dialog=PrimerDialogSnapshot(is_open=True, target_tm=60.0))
    )
    assert closed is not None and unmoved is not None
    assert closed.reason != unmoved.reason


# ── The teaching sequences are what the lessons say they are ───────────


@pytest.mark.unit
def test_every_example_is_long_enough_to_design_against():
    for example in ALL_EXAMPLES:
        assert example.length >= 100, f"{example.id} is too short for the course to load"
        assert set(example.sequence) <= set("ACGT"), f"{example.id} carries a non-DNA character"


@pytest.mark.unit
def test_the_balanced_template_is_balanced():
    balanced = ALL_EXAMPLES[0]
    assert 45.0 <= balanced.gc_percent <= 55.0
    assert longest_homopolymer(balanced.sequence)[0] <= 4


@pytest.mark.unit
def test_the_gc_rich_template_is_gc_rich_enough_to_be_unsatisfiable():
    """Its lesson is that no window in it can meet a 40-60% rubric."""
    assert GC_RICH_TEMPLATE.gc_percent >= 65.0
    # The windows the search may actually use: every length in the rubric's
    # range, at every offset in its range, from each end. A GC-poor stretch in
    # the middle of the template is irrelevant, because no candidate can be
    # drawn from there -- which is what the lesson now says.
    sequence = GC_RICH_TEMPLATE.sequence
    rubric = PrimerRubric()
    reachable = [
        gc_percent(window)
        for offset in range(rubric.max_offset + 1)
        for length in range(rubric.min_length, rubric.max_length + 1)
        for window in (
            sequence[offset : offset + length],
            sequence[len(sequence) - offset - length : len(sequence) - offset],
        )
    ]
    assert min(reachable) >= rubric.gc_max_percent, (
        "a window the search can reach now fits the GC rubric; the lesson is wrong"
    )


@pytest.mark.unit
def test_the_hairpin_template_still_hides_a_hairpin_at_its_start():
    """The planted stem, and the figure the lesson quotes for it."""
    structure = hairpin(HAIRPIN_TEMPLATE.sequence[:25])
    assert structure.base_pairs >= 8
    assert structure.delta_g == pytest.approx(-9.60, abs=0.05)
    # The stem sits at the 5' end, so the ordinary cutoff applies rather than
    # the stricter 3' one. The lesson says so explicitly, and would be wrong if
    # this changed.
    assert not structure.involves_three_prime


@pytest.mark.unit
def test_the_repeat_template_gives_a_forward_primer_two_binding_sites():
    sequence = AT_REPEAT_TEMPLATE.sequence
    assert AT_REPEAT_TEMPLATE.gc_percent <= 35.0
    assert count_binding_sites(sequence, sequence[:24]) == 2


@pytest.mark.unit
def test_the_capstone_fragment_is_the_puc19_lacz_alpha_it_claims_to_be():
    """The one real sequence in the set, checked three independent ways.

    Length, reading frame and restriction map would all have to coincide for a
    mistyped base to slip through.
    """
    assert not LACZ_ALPHA.synthetic and "L09137" in LACZ_ALPHA.source
    assert LACZ_ALPHA.length == 324

    protein = str(Seq(LACZ_ALPHA.sequence).translate())
    assert protein.startswith("M") and protein.endswith("*")
    assert "*" not in protein[:-1], "an internal stop means this is not the fragment's frame"

    sites = restriction.enzymes_cutting(LACZ_ALPHA.sequence)
    for enzyme in ("EcoRI", "HindIII", "BamHI", "SalI", "PstI", "SphI", "XbaI", "KpnI", "SacI"):
        assert sites.get(enzyme) == 1, f"{enzyme} should cut the pUC19 polylinker exactly once"


@pytest.mark.unit
def test_the_capstone_tails_are_cut_by_the_enzymes_the_lesson_names():
    assert restriction.enzymes_for_tail(CAPSTONE_FWD_TAIL)[:1] == ("EcoRI",)
    assert restriction.enzymes_for_tail(CAPSTONE_REV_TAIL)[:1] == ("HindIII",)


# ── The answer keys are what the engine returns ────────────────────────


def _design(example, *, full_coverage: bool) -> dict:
    """Re-run the design a lesson quotes, exactly as the course sets it up."""
    tails = (
        {"fwd_overhang": CAPSTONE_FWD_TAIL, "rev_overhang": CAPSTONE_REV_TAIL}
        if example is LACZ_ALPHA and full_coverage
        else {}
    )
    ranked = VectorAssemblyEngine.generate_primer_candidates(
        example.sequence, limit=25, require_full_target=full_coverage, **tails
    )
    return ranked[0]


@pytest.mark.slow
@pytest.mark.unit
@pytest.mark.parametrize("example", ALL_EXAMPLES, ids=lambda e: e.id)
@pytest.mark.parametrize("mode", ["free", "full_coverage"])
def test_the_answer_keys_still_match_the_engine(example, mode):
    """The lessons quote these numbers and tell students to compare screens.

    So they are not target values to aim at — they are a record of what the
    module does, and this test is what makes a drift in the Tm model, the
    rubric or the ranking show up as a failing test naming the lesson to
    rewrite.
    """
    expected = ANSWER_KEYS[f"{example.id}:{mode}"]
    top = _design(example, full_coverage=(mode == "full_coverage"))
    forward, reverse = top["forward"], top["reverse"]

    assert forward.sequence == expected["forward"]
    assert reverse.sequence == expected["reverse"]
    assert forward.calculated_tm == pytest.approx(expected["forward_tm"], abs=0.05)
    assert reverse.calculated_tm == pytest.approx(expected["reverse_tm"], abs=0.05)
    assert forward.gc_content == pytest.approx(expected["forward_gc"], abs=0.05)
    assert reverse.gc_content == pytest.approx(expected["reverse_gc"], abs=0.05)
    assert top["product_bp"] == expected["product_bp"]
    assert top["summary"]["verdict"] == expected["verdict"]
    assert tuple(dict.fromkeys(top["summary"]["failed_names"])) == tuple(expected["failed"])
    assert tuple(top["amplicon_region"]) == tuple(expected["amplicon_region"])


@pytest.mark.slow
@pytest.mark.unit
@pytest.mark.parametrize(
    ("example", "mode"),
    [
        (GC_RICH_TEMPLATE, "free"),
        (HAIRPIN_TEMPLATE, "full_coverage"),
        (AT_REPEAT_TEMPLATE, "full_coverage"),
    ],
    ids=["gc_rich_fails_on_gc", "hairpin_trap_fails_on_hairpin", "repeat_fails_on_uniqueness"],
)
def test_each_broken_template_still_breaks_the_way_its_lesson_says(example, mode):
    """A template that quietly started passing would make its lesson a lie."""
    expected = ANSWER_KEYS[f"{example.id}:{mode}"]
    assert expected["verdict"] == "fail"
    for name in example.expected_failures:
        assert name in expected["failed"], (
            f"{example.id} no longer fails {name}, which is what its lesson is about"
        )


@pytest.mark.unit
def test_the_clean_template_still_passes_both_ways():
    """The control. If this one fails, the course opens on a broken example."""
    for mode in ("free", "full_coverage"):
        assert ANSWER_KEYS[f"cyto_ex1_balanced:{mode}"]["verdict"] == "pass"


# ── The lessons' prose agrees with the answer keys ─────────────────────


def _lesson_text() -> str:
    return "\n".join(step.text for step in COURSE.steps)


#: A run of 15 or more bases in backticks, which is how a lesson writes a
#: primer. Shorter spans are restriction sites, codons and tails, which are not
#: engine output and are checked by the restriction-map test instead.
_QUOTED_SEQUENCE = re.compile(r"`([ACGT]{15,})`")
#: "Tm **63.50 °C**" and "— Tm **60.01 °C**" alike.
_QUOTED_TM = re.compile(r"Tm \*\*([0-9]+\.[0-9]+) °C\*\*")


@pytest.mark.unit
def test_every_primer_quoted_in_a_lesson_comes_from_an_answer_key():
    """Prose is the easiest place for a stale number to survive a refactor."""
    known = {str(key[field]) for key in ANSWER_KEYS.values() for field in ("forward", "reverse")}
    quoted = set(_QUOTED_SEQUENCE.findall(_lesson_text()))
    assert quoted, "the lessons quote no primer sequences; this test has stopped testing"
    # A substring counts: the capstone lesson reads its forward primer apart
    # into tail, start codon and annealing region, and quotes the annealing
    # region on its own.
    orphans = {q for q in quoted if not any(q in primer for primer in known)}
    assert not orphans, f"sequences in the text that no answer key contains: {orphans}"


@pytest.mark.unit
def test_every_melting_temperature_quoted_in_a_lesson_comes_from_an_answer_key():
    known = {
        f"{key[field]:.2f}"
        for key in ANSWER_KEYS.values()
        for field in ("forward_tm", "reverse_tm")
    }
    quoted = set(_QUOTED_TM.findall(_lesson_text()))
    assert quoted, "the lessons quote no Tm values; this test has stopped testing"
    assert quoted <= known, f"Tm values in the text the engine does not produce: {quoted - known}"


@pytest.mark.unit
def test_the_lessons_paste_the_sequences_the_tests_screen():
    """A student pastes what is in the bubble; the tests screen the constant.

    They are the same string only because the lesson builds its FASTA block
    from the module, so this asserts that it still does.
    """
    text = _lesson_text()
    for example in ALL_EXAMPLES:
        assert example.fasta() in text, f"{example.id} is not offered anywhere in the course"
