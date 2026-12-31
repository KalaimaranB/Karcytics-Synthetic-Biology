"""Every number stated in ``docs/validation.md`` is asserted here.

A validation report that can drift away from the code is worse than none: it
reads as authoritative and ages silently. Each test below is named for the
claim it backs, so a failure says which sentence of the document is now wrong.

What none of this proves is that a prediction matches an experiment. These
tests check the implementation against published values and against
independent re-derivations.
"""

from __future__ import annotations

import math
import random
import re

import pytest
from Bio.SeqUtils import MeltingTemp

from karcytics_plugins.synthetic_biology.analysis.assembly import gel, restriction
from karcytics_plugins.synthetic_biology.analysis.assembly.vector_builder import (
    VectorAssemblyEngine,
)
from karcytics_plugins.synthetic_biology.analysis.crispr.grna_designer import (
    CRISPRDesignEngine,
)

# ── Section 1: melting temperature ─────────────────────────────────────

#: Allawi & SantaLucia (1997), as published: {stack: (ΔH kcal/mol, ΔS cal/mol·K)}.
#: This is the table `calculate_tm` actually uses, via Biopython's DNA_NN3.
#: `test_thermodynamics` pins the 2004 set used by the ΔG engine; this pins the
#: 1997 set used by every Tm the user is shown.
PUBLISHED_NN_1997: dict[str, tuple[float, float]] = {
    "AA/TT": (-7.9, -22.2),
    "AT/TA": (-7.2, -20.4),
    "TA/AT": (-7.2, -21.3),
    "CA/GT": (-8.5, -22.7),
    "GT/CA": (-8.4, -22.4),
    "CT/GA": (-7.8, -21.0),
    "GA/CT": (-8.2, -22.2),
    "CG/GC": (-10.6, -27.2),
    "GC/CG": (-9.8, -24.4),
    "GG/CC": (-8.0, -19.9),
}
PUBLISHED_INIT_GC_1997 = (0.1, -2.8)
PUBLISHED_INIT_AT_1997 = (2.3, 4.1)

#: Gas constant in kcal/(mol·K), as the two-state equation uses it.
R_KCAL = 1.987

#: The panel the document tabulates: (primer, Tm at 1 M Na+, engine default Tm).
TM_PANEL: tuple[tuple[str, float, float], ...] = (
    ("ATGAGTAAAGGAGAAGAACT", 63.57, 54.21),
    ("GGAGAAGAACTTTTCACTGGAG", 69.03, 59.96),
    ("GCGCGCGCGCGCGCGC", 87.32, 80.61),
    ("ATATATATATATATAT", 34.88, 25.44),
    ("AACGCGGGAAAAAGTGGAAG", 71.89, 62.92),
)

_COMPLEMENT = {"A": "T", "T": "A", "G": "C", "C": "G"}


def _hand_derived_tm(seq: str, primer_nm: float = 250.0) -> float:
    """Tm from the published table and the two-state equation, written here.

    Deliberately not importing the module's own decomposition: the point is to
    arrive at the same number by a separate route.
    """
    delta_h = delta_s = 0.0
    for index in range(len(seq) - 1):
        top = seq[index : index + 2]
        bottom = "".join(_COMPLEMENT[base] for base in top)
        key = f"{top}/{bottom}"
        if key not in PUBLISHED_NN_1997:
            key = f"{bottom[::-1]}/{top[::-1]}"
        stack_h, stack_s = PUBLISHED_NN_1997[key]
        delta_h += stack_h
        delta_s += stack_s
    for terminal in (seq[0], seq[-1]):
        init_h, init_s = PUBLISHED_INIT_AT_1997 if terminal in "AT" else PUBLISHED_INIT_GC_1997
        delta_h += init_h
        delta_s += init_s
    # Non-self-complementary duplex, equal strand concentrations: CT/4.
    ct_over_four = (primer_nm - primer_nm / 2.0) * 1e-9
    return (1000 * delta_h) / (delta_s + R_KCAL * math.log(ct_over_four)) - 273.15


@pytest.mark.unit
def test_nn_table_matches_allawi_santalucia_1997() -> None:
    """Section 1: the parameter table equals the publication."""
    table = MeltingTemp.DNA_NN3
    for stack, (delta_h, delta_s) in PUBLISHED_NN_1997.items():
        assert stack in table, f"{stack} missing from DNA_NN3"
        assert table[stack] == pytest.approx((delta_h, delta_s), abs=1e-9), stack
    assert table["init_G/C"] == pytest.approx(PUBLISHED_INIT_GC_1997, abs=1e-9)
    assert table["init_A/T"] == pytest.approx(PUBLISHED_INIT_AT_1997, abs=1e-9)


@pytest.mark.unit
@pytest.mark.parametrize(("seq", "tm_1m", "tm_default"), TM_PANEL)
def test_tm_is_reproducible_from_the_published_values(
    seq: str, tm_1m: float, tm_default: float
) -> None:
    """Section 1: the algebra, re-derived independently, lands on the same Tm."""
    reference = MeltingTemp.Tm_NN(
        seq, nn_table=MeltingTemp.DNA_NN3, Na=1000, Mg=0, dnac1=250, dnac2=250, saltcorr=0
    )
    # The document's claim: float noise, not a tolerance.
    assert _hand_derived_tm(seq) == pytest.approx(reference, abs=1e-9), seq
    # And the two figures the document tabulates.
    assert reference == pytest.approx(tm_1m, abs=0.005), seq
    assert VectorAssemblyEngine.calculate_tm(seq) == pytest.approx(tm_default, abs=0.005)


@pytest.mark.unit
def test_the_salt_shift_is_the_size_the_document_states() -> None:
    """Section 1: between 6.7 and 9.4 degrees, GC-rich least affected."""
    shifts = {}
    for seq, tm_1m, tm_default in TM_PANEL:
        shifts[seq] = tm_default - tm_1m
    assert all(-9.45 < shift < -6.7 for shift in shifts.values()), shifts
    gc_rich = shifts["GCGCGCGCGCGCGCGC"]
    assert gc_rich == max(shifts.values()), "the GC-rich primer should shift least"


# ── Section 2: restriction digests ─────────────────────────────────────

#: Published recognition sequence and 0-based top-strand cut offset within it.
PUBLISHED_SITES: dict[str, tuple[str, int]] = {
    "EcoRI": ("GAATTC", 1),
    "BamHI": ("GGATCC", 1),
    "HindIII": ("AAGCTT", 1),
    "PstI": ("CTGCAG", 5),
    "SalI": ("GTCGAC", 1),
    "XhoI": ("CTCGAG", 1),
    "NdeI": ("CATATG", 2),
    "XbaI": ("TCTAGA", 1),
}

#: Carries every site in PUBLISHED_SITES exactly twice.
DIGEST_TEMPLATE = "TTGAATTCAAGGATCCTTAAGCTTGGCTGCAGTTGTCGACAACTCGAGTTCATATGAATCTAGATT" * 2

EXPECTED_SITE_COUNT = 16


@pytest.mark.unit
def test_cut_coordinates_match_the_published_offsets() -> None:
    """Section 2: 16 of 16 cut positions agree with an independent scan."""
    result = restriction.digest(DIGEST_TEMPLATE, tuple(PUBLISHED_SITES))
    from_engine = sorted((site.enzyme, site.site_start, site.top_cut) for site in result.sites)
    by_hand = sorted(
        (name, match.start(), match.start() + offset)
        for name, (motif, offset) in PUBLISHED_SITES.items()
        for match in re.finditer(f"(?={motif})", DIGEST_TEMPLATE)
    )
    assert len(by_hand) == EXPECTED_SITE_COUNT
    assert from_engine == by_hand


@pytest.mark.unit
def test_fragments_account_for_the_whole_template() -> None:
    """Section 2: the fragment lengths sum to the template length."""
    result = restriction.digest(DIGEST_TEMPLATE, tuple(PUBLISHED_SITES))
    assert sum(result.fragment_lengths) == len(DIGEST_TEMPLATE)


# ── Section 3: gel and ladders ─────────────────────────────────────────

#: The phage lambda genome, in bp. A HindIII digest of it must account for all
#: of it, which is what makes the band list checkable rather than merely quoted.
LAMBDA_GENOME_BP = 48502

LADDER_REFERENCE_BOOST = 2.5
DOUBLET_SEPARATION_MM = 3.3


@pytest.mark.unit
def test_lambda_hindiii_sums_to_the_genome() -> None:
    """Section 3: the eight fragments account for all 48,502 bp."""
    ladder = gel.LADDERS["lambda_hindiii"]
    assert sum(ladder.sizes) == LAMBDA_GENOME_BP


@pytest.mark.unit
def test_the_1kb_plus_ladder_still_declares_itself_unverified() -> None:
    """Section 3: the document's caveat is the module's own.

    If someone confirms the band list against a catalogue number, this test
    fails — correctly, because the document then needs rewriting.
    """
    provenance = gel.LADDERS["1kb_plus"].provenance
    assert "NOT verified against a" in provenance
    assert "1,650" in provenance


@pytest.mark.unit
def test_only_the_orientation_band_departs_from_mass() -> None:
    """Section 3: every band is proportional to size except 1,650 bp, at 2.5x."""
    lane = gel.ladder_lane("1kb_plus")
    bands = {band.size_bp: band for band in lane.bands}
    brightest = max(bands)
    for size, band in bands.items():
        ratio = band.intensity / (size / brightest)
        expected = LADDER_REFERENCE_BOOST if band.is_reference else 1.0
        assert ratio == pytest.approx(expected, abs=0.01), size
    assert [b.size_bp for b in lane.bands if b.is_reference] == [1650]


@pytest.mark.unit
def test_the_doublet_separation_and_the_window_edges() -> None:
    """Section 3: 3.3 mm apart on an 80 mm lane; the extremes are at_edge."""
    lane = gel.ladder_lane("1kb_plus")
    bands = {band.size_bp: band for band in lane.bands}
    separation = abs(bands[1650].distance_mm - bands[2000].distance_mm)
    assert separation == pytest.approx(DOUBLET_SEPARATION_MM, abs=0.05)
    assert lane.lane_length_mm == pytest.approx(80.0)
    at_edge = sorted(band.size_bp for band in lane.bands if band.at_edge)
    assert at_edge == [100, 10000]
    assert not any(band.out_of_range for band in lane.bands)


# ── Section 4: CRISPR guides ───────────────────────────────────────────

GUIDE_SEQUENCE_SEED = 7
GUIDE_SEQUENCE_BP = 1200
EXPECTED_GUIDE_COUNT = 138


def _reverse_complement(seq: str) -> str:
    return seq[::-1].translate(str.maketrans("ATGC", "TACG"))


@pytest.mark.unit
def test_pam_detection_equals_an_independent_enumeration() -> None:
    """Section 4: 138 guides, exactly the hand-enumerated set, both strands."""
    rng = random.Random(GUIDE_SEQUENCE_SEED)
    target = "".join(rng.choices("ATGC", k=GUIDE_SEQUENCE_BP))

    candidates = CRISPRDesignEngine.find_grna_candidates(target, "SpCas9 (NGG)")
    from_engine = {candidate.protospacer for candidate in candidates}

    reverse = _reverse_complement(target)
    by_hand = {
        strand[index : index + 20]
        for strand in (target, reverse)
        for index in range(len(strand) - 22)
        if strand[index + 21 : index + 23] == "GG"
    }

    assert len(candidates) == EXPECTED_GUIDE_COUNT
    assert from_engine == by_hand


@pytest.mark.unit
def test_the_off_target_score_is_declared_a_heuristic() -> None:
    """Section 4: the document's claim that no published score is implemented."""
    import inspect

    from karcytics_plugins.synthetic_biology.analysis.crispr import grna_designer

    source = inspect.getdoc(grna_designer) or ""
    assert "not the published Doench" in source
    assert "submitted sequence only" in source
