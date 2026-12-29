"""The mock NGS aligner must never present as a measurement.

``NGSAlignmentService.align_ngs_reads`` fabricates three variant calls for any
file — one of them Critical, at a hardcoded position with a hardcoded
off-target score — and returns them with ``is_mock=True``. The empirical view
already refuses to tabulate them (audit finding C-3), but a flag a consumer has
to remember to read is one consumer away from the same defect: an exporter, a
report, or a Methods paragraph written later would each have to re-derive the
judgement.

These tests pin the stronger property: the demonstration data carries the
``DEMO`` integrity level from the point it is produced, and every gate that
``PRESENTABLE_LEVELS`` guards refuses it — the results table, the export rows,
and the Methods/citations generator, which fails loudly rather than omitting
the step in silence.

The last section is the counterweight: a real alignment still flows through
every one of those gates unchanged, so the gate is not simply blocking
everything.
"""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from karcytics_plugins.synthetic_biology.analysis import citations
from karcytics_plugins.synthetic_biology.analysis.empirical.ngs_alignment import (
    NGSAlignmentResult,
    NGSAlignmentService,
    VariantFlag,
    variant_export_rows,
)
from karcytics_plugins.synthetic_biology.analysis.models.domain import PlasmidVector
from karcytics_plugins.synthetic_biology.analysis.result_integrity import (
    DEMO,
    TRUSTWORTHY,
    UnpresentableResultError,
    assess,
    enforce_presentable,
)
from karcytics_plugins.synthetic_biology.analysis.state import SynBioState
from karcytics_plugins.synthetic_biology.ui.controllers.empirical_controller import (
    EmpiricalAnalyticsController,
)
from karcytics_plugins.synthetic_biology.ui.views.empirical_analytics_view import (
    EmpiricalAnalyticsView,
)


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def _plasmid() -> PlasmidVector:
    return PlasmidVector(id="p", name="pMine", sequence="ACGT" * 200, is_circular=True)


def _mock_result() -> NGSAlignmentResult:
    return NGSAlignmentService.align_ngs_reads("/tmp/my_real_reads.fastq", _plasmid())


def _real_result() -> NGSAlignmentResult:
    """What a real aligner would return: the same shape, honestly labelled."""
    return NGSAlignmentResult(
        sample_name="run_07.fastq",
        reference_plasmid_id="p",
        total_reads_aligned=120_000,
        mean_coverage=310.5,
        mapped_percentage=97.1,
        variants=[
            VariantFlag(
                id="VAR_REAL_1",
                position=812,
                ref_allele="T",
                alt_allele="C",
                variant_type="SNP",
                frequency=0.42,
                severity="Medium",
                affected_feature="CDS_gfp",
                description="Called from aligned reads",
            )
        ],
        status_message="Alignment complete",
        success=True,
        is_mock=False,
    )


def _view(destroy_after):
    state = SynBioState()
    return destroy_after(EmpiricalAnalyticsView(state, EmpiricalAnalyticsController(state)))


# ── The level is stamped where the mock data is made ───────────────────


@pytest.mark.unit
def test_the_mock_result_carries_the_demo_level_itself():
    """Not a flag a consumer must interpret: the level travels with the data."""
    result = _mock_result()

    assert result.integrity_level == DEMO
    assert result.is_mock, "the older flag is kept for backward compatibility"
    assert assess(result).level == DEMO
    assert not assess(result).presentable


@pytest.mark.unit
def test_every_fabricated_variant_carries_the_demo_level():
    """A variant that escapes its container is still marked.

    An exporter or a table that iterates ``result.variants`` holds the rows,
    not the result, so the rows have to be able to answer for themselves.
    """
    result = _mock_result()

    assert result.variants, "fixture guard: the service still fabricates calls"
    assert all(v.integrity_level == DEMO for v in result.variants)
    assert all(not assess(v).presentable for v in result.variants)


@pytest.mark.unit
def test_the_level_and_the_legacy_flag_cannot_disagree():
    """Either one may be set; the other follows, in both directions."""
    result = _mock_result()

    result.is_mock = False
    assert result.integrity_level == TRUSTWORTHY

    result.integrity_level = DEMO
    assert result.is_mock

    constructed = NGSAlignmentResult(sample_name="s", reference_plasmid_id="p", is_mock=False)
    assert constructed.integrity_level == TRUSTWORTHY


@pytest.mark.unit
def test_the_serialised_form_carries_the_level():
    """Anything that writes the result out writes its status with it."""
    data = _mock_result().to_dict()

    assert data["integrity_level"] == DEMO
    assert data["is_mock"] is True
    assert all(v["integrity_level"] == DEMO for v in data["variants"])


# ── The gates refuse it ────────────────────────────────────────────────


@pytest.mark.unit
def test_the_mock_result_does_not_pass_the_presentable_gate():
    with pytest.raises(UnpresentableResultError) as excinfo:
        enforce_presentable(_mock_result(), context="the NGS variant table")

    message = str(excinfo.value)
    assert "the NGS variant table" in message
    assert DEMO in message
    assert "MOCK DEMO DATA" in message, "the engine's own words are carried through"


@pytest.mark.unit
def test_the_mock_result_cannot_be_exported():
    with pytest.raises(UnpresentableResultError) as excinfo:
        variant_export_rows(_mock_result())

    assert "export" in str(excinfo.value).lower()


@pytest.mark.unit
def test_the_methods_generator_refuses_the_mock_result_loudly():
    """A silently omitted step reads as "no NGS was run", which is a lie too."""
    with pytest.raises(UnpresentableResultError) as excinfo:
        citations.ngs_alignment_step(_mock_result())

    message = str(excinfo.value)
    assert "Methods" in message
    assert "demonstration" in message.lower()


@pytest.mark.unit
def test_the_methods_log_refuses_an_entry_marked_as_demonstration_data():
    """The last gate: even a hand-built entry cannot enter the write-up."""
    state = SynBioState()

    with pytest.raises(UnpresentableResultError):
        state.record_method(
            {
                "kind": "ngs_alignment",
                "description": "Reads were aligned",
                "citations": [],
                "parameters": {},
                "integrity_level": DEMO,
            }
        )

    assert state.methods_log == []


@pytest.mark.unit
def test_the_mock_variants_are_not_tabulated(app, destroy_after):
    view = _view(destroy_after)
    result = _mock_result()

    view._on_ngs_aligned(result)

    assert view.ngs_table.rowCount() == 0


@pytest.mark.unit
def test_the_controller_does_not_write_a_mock_alignment_into_the_methods_log(app):
    """The consumer that records the write-up asks before it records."""
    state = SynBioState()
    controller = EmpiricalAnalyticsController(state)

    controller.record_ngs_alignment(_mock_result())

    assert state.methods_log == [], (
        "a fabricated alignment must not appear in the Methods paragraph"
    )


@pytest.mark.unit
def test_the_controller_writes_a_real_alignment_into_the_methods_log(app):
    state = SynBioState()
    controller = EmpiricalAnalyticsController(state)

    controller.record_ngs_alignment(_real_result())

    assert [e["kind"] for e in state.methods_log] == ["ngs_alignment"]


# ── Where it is shown, it is labelled ──────────────────────────────────


@pytest.mark.unit
def test_a_shown_demo_result_is_labelled_as_demonstration_data(app, destroy_after):
    view = _view(destroy_after)

    view._on_ngs_aligned(_mock_result())

    assert not view.ngs_banner.isHidden(), "the banner must be shown"
    headline = view.ngs_banner._headline.text()
    assert "Demonstration data" in headline
    assert "not computed from your file" in headline
    assert "MOCK DEMO DATA" in view.ngs_banner._detail.text()


# ── A real result still flows through, unchanged ───────────────────────


@pytest.mark.unit
def test_a_real_result_passes_every_gate():
    result = _real_result()

    verdict = enforce_presentable(result, context="the NGS variant table")
    assert verdict.level == TRUSTWORTHY
    assert verdict.presentable

    rows = variant_export_rows(result)
    assert len(rows) == len(result.variants)
    assert rows[0]["id"] == "VAR_REAL_1"

    entry = citations.ngs_alignment_step(result)
    assert entry["kind"] == "ngs_alignment"
    assert entry["parameters"]["reads aligned"] == "120,000"

    state = SynBioState()
    state.record_method(entry)
    assert len(state.methods_log) == 1
    paragraph = citations.methods_text(state.methods_log)
    assert "run_07.fastq" in paragraph
    assert "1 flagged variant" in paragraph


@pytest.mark.unit
def test_a_real_result_is_tabulated_and_unlabelled(app, destroy_after):
    view = _view(destroy_after)
    result = _real_result()

    view._on_ngs_aligned(result)

    assert view.ngs_table.rowCount() == len(result.variants)
    assert view.ngs_table.item(0, 0).text() == "VAR_REAL_1"
    assert view.ngs_banner.isHidden(), "a real result needs no banner"


@pytest.mark.unit
def test_a_real_variant_flag_is_trustworthy_by_default():
    """The honest default: a flag a real aligner builds is not demo data."""
    flag = VariantFlag(
        id="v",
        position=1,
        ref_allele="A",
        alt_allele="G",
        variant_type="SNP",
        frequency=0.5,
        severity="Low",
        affected_feature="f",
        description="d",
    )

    assert flag.integrity_level == TRUSTWORTHY
    assert assess(flag).presentable
