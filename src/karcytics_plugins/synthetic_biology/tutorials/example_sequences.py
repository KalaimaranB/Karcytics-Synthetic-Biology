"""Teaching sequences the primer-design course designs against.

Why these live here and not in the course module
------------------------------------------------
Each sequence exists to make exactly one rubric check behave in exactly one
way, and that claim is testable: ``tests/unit/test_primer_design_course.py``
runs every template through
:meth:`~analysis.assembly.vector_builder.VectorAssemblyEngine.generate_primer_candidates`
and asserts the lesson still lands. A sequence pasted into a lesson's text
could not be checked that way, and a template that quietly stopped failing the
check its lesson is about would turn that lesson into a lie with nothing
noticing.

Provenance
----------
Four of the five are **synthetic**, written for this course: they carry no
gene, match nothing in any database, and a student cannot look up the answer.
Each was generated under a constraint (a GC fraction, a planted stem, a
repeated stretch) and then kept only once the module's own screening confirmed
the intended verdict.

:data:`LACZ_ALPHA` is **real and exact**: bases 146..469 of GenBank
``L09137.2`` (pUC19c, Yanisch-Perron et al. 1985) read on the complementary
strand, which is the lacZ-alpha fragment with the M13mp19 polylinker inside it.
It was fetched from GenBank rather than typed from memory, and
``test_primer_design_course`` pins its length, its reading frame and its
restriction map so a transcription error cannot survive.

The answer keys
---------------
:data:`ANSWER_KEYS` holds what the module actually returns for each template —
primer sequences, Tm, GC and verdict. They are **not** hand-written target
values: the test recomputes them and fails if the engine and this file
disagree, so a change to the Tm model, the rubric or the search is reported as
a stale answer key rather than silently handing students wrong numbers.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ExampleSequence:
    """One teaching template, with the lesson it exists for.

    Attributes:
        id: Stable id, used by the course and the tests.
        name: FASTA header, and what the student sees in the workspace.
        lesson: The one thing this template is for, in a sentence.
        sequence: Bases, 5' to 3', uppercase.
        teaching_note: What the module will say about it, and why.
        synthetic: False only for a sequence taken from a database record.
        source: The record it came from, when it is not synthetic.
    """

    id: str
    name: str
    lesson: str
    sequence: str
    teaching_note: str
    synthetic: bool = True
    source: str = ""
    expected_failures: tuple[str, ...] = field(default_factory=tuple)

    @property
    def length(self) -> int:
        return len(self.sequence)

    @property
    def gc_percent(self) -> float:
        s = self.sequence.upper()
        return 100.0 * (s.count("G") + s.count("C")) / len(s) if s else 0.0

    def fasta(self, line_length: int = 60) -> str:
        """The record as FASTA text, ready to paste into the workspace.

        The paste route accepts FASTA, raw bases and GenBank alike, so this is
        what a lesson shows: a header carries the name into the workspace,
        which bare bases cannot do.
        """
        body = "\n".join(
            self.sequence[i : i + line_length] for i in range(0, len(self.sequence), line_length)
        )
        return f">{self.name}\n{body}\n"


# ── The sequences, one per lesson ─────────────────────────────────

_EX1 = (
    "ATGTCAGGTCGTACGGACGGCACTTGCTTCGCCAGATCGCATAGACGAGGCTCCGCGCGG"
    "ATAAGGTACGGGTCAACCCTGTGATCGTAACTGGTTGCTAATTTCCGTTGCATTTAACTC"
    "ACATAAGGACGAGCCCTCCCACTTGAATGGATAAACAGGATAAATGTGTCGCGGCTGAGC"
    "CGTGTGCTTGAATGAGTATC"
)

_EX2 = (
    "ATGGCGTTCGGTCGCTCTGTGGGAGGGCGGCCAGCCGGACACACGTGGGAGTGTTCTTGT"
    "AGCTTTCCACGAGGTCCCATGGACCTGCCACCGCGGCGCTCCGGAACCGGGCGTGCCGCT"
    "CGACTGCCGCCCGGCCAGGCCACCCTCTTGGTACGAGCAGTCCCGGCCACCGGCCCGCCA"
    "TGGACGCCGCTCGGAAGCCC"
)

_EX3 = (
    "CTGCCGAGTTATCTCGGCAGTTCTCATAGACCCTGGAAGCTCCCAATTAACATCGTCTGA"
    "GATAAGGGCTTTGCTACGACTAAAGTAATAAGTGAACGGTGATCGTTTACGCATTCCGAG"
    "ATGGGCGAATGTGGCCCGTGCGACATGTATATAGATTCGGGCTAGTGATAGGGTGTCTCG"
    "TCTTCGAGCCAAGTGTGATC"
)

_EX4 = (
    "AGACCGACTTCTCTCACACTATGGGTTCTGGGTATTTTCTAGCTTATCGATATATATATA"
    "TAACAATTTAATTTGTATTTTCACTACATCGTAATTATTCTTTTAGAAACAGACCGACTT"
    "CTCTCACACTATGGTTTAATGCTAGTATGTAATAAGATAACATACCCCTATTGAAGTTTT"
    "GATCGATTTATTGTGAAAGT"
)

_LACZ_ALPHA = (
    "ATGACCATGATTACGCCAAGCTTGCATGCCTGCAGGTCGACTCTAGAGGATCCCCGGGTA"
    "CCGAGCTCGAATTCACTGGCCGTCGTTTTACAACGTCGTGACTGGGAAAACCCTGGCGTT"
    "ACCCAACTTAATCGCCTTGCAGCACATCCCCCTTTCGCCAGCTGGCGTAATAGCGAAGAG"
    "GCCCGCACCGATCGCCCTTCCCAACAGTTGCGCAGCCTGAATGGCGAATGGCGCCTGATG"
    "CGGTATTTTCTCCTTACGCATCTGTGCGGTATTTCACACCGCATATGGTGCACTCTCAGT"
    "ACAATCTGCTCTGATGCCGCATAG"
)

#: The well-behaved template: every rubric check can pass, so the lesson is what a clean design looks like.
BALANCED_TEMPLATE = ExampleSequence(
    id="cyto_ex1_balanced",
    name="CytoAcademy_Ex1_balanced_200bp",
    lesson=(
        "The well-behaved template: every rubric check can pass, so the lesson is what a "
        "clean design looks like."
    ),
    sequence=_EX1,
    teaching_note=(
        "51.5% GC, no run longer than three bases, no planted structure. Both the free search "
        "and the full-coverage search return a pair the rubric passes outright, which is what "
        "makes it usable as the first guided design and as the control the other three are "
        "read against."
    ),
)

#: The GC-rich template: Tm runs hot and the 40-60% GC window cannot be met at either end.
GC_RICH_TEMPLATE = ExampleSequence(
    id="cyto_ex2_gc_rich",
    name="CytoAcademy_Ex2_GC_rich_200bp",
    lesson=(
        "The GC-rich template: Tm runs hot and the 40-60% GC window cannot be met at either end."
    ),
    sequence=_EX2,
    teaching_note=(
        "71.5% GC. Every candidate the search can build fails gc_content on both primers, and "
        "the best Tm values land in the mid-60s to mid-70s against a 60 C target. The lesson "
        "is that a rubric failure can be a property of the template rather than a mistake in "
        "the design, and what a student is expected to do about it."
    ),
    expected_failures=("gc_content",),
)

#: The hairpin trap: the first 20 bases fold back on themselves, so a primer pinned to the 5' end fails.
HAIRPIN_TEMPLATE = ExampleSequence(
    id="cyto_ex3_hairpin",
    name="CytoAcademy_Ex3_hairpin_trap_200bp",
    lesson=(
        "The hairpin trap: the first 20 bases fold back on themselves, so a primer pinned to "
        "the 5' end fails."
    ),
    sequence=_EX3,
    teaching_note=(
        "An eight-base stem (CTGCCGAG, paired by its reverse complement CTCGGCAG) closed by a "
        "four-base loop sits at position 1. A forward primer that must start at base 1 "
        "carries the whole stem and fails the hairpin check; let the search slide a few bases "
        "inward and the same template designs cleanly. It is the clearest demonstration in "
        "the set of what the Coverage toggle costs."
    ),
    expected_failures=("hairpin",),
)

#: The AT-rich, repeated template: low GC plus a duplicated stretch, so a primer can bind in two places.
AT_REPEAT_TEMPLATE = ExampleSequence(
    id="cyto_ex4_at_repeats",
    name="CytoAcademy_Ex4_AT_repeats_200bp",
    lesson=(
        "The AT-rich, repeated template: low GC plus a duplicated stretch, so a primer can "
        "bind in two places."
    ),
    sequence=_EX4,
    teaching_note=(
        "31% GC, several dinucleotide repeats, and the first 24 bases appear a second time at "
        "position 111. A full-coverage forward primer therefore has two binding sites on the "
        "template and fails template_uniqueness as well as gc_content. This is the only "
        "template in the set where the problem is specificity rather than thermodynamics."
    ),
    expected_failures=("gc_content", "template_uniqueness"),
)

#: The capstone: a real fragment of a plasmid students have handled, cloned with real tails.
LACZ_ALPHA = ExampleSequence(
    id="cyto_capstone_lacz_alpha",
    name="pUC19_lacZalpha_L09137_146_469_complement",
    lesson=(
        "The capstone: a real fragment of a plasmid students have handled, cloned with real tails."
    ),
    sequence=_LACZ_ALPHA,
    teaching_note=(
        "The lacZ-alpha fragment of pUC19, with the M13mp19 polylinker inside it. Designing "
        "EcoRI/HindIII-tailed primers across it succeeds on the rubric and then runs straight "
        "into the failure the rubric cannot see: both of those enzymes cut inside the "
        "fragment, so digesting the product destroys the insert. The module says so in the "
        "internal-site caption beside the tail boxes."
    ),
    synthetic=False,
    source=(
        "GenBank L09137.2, bases 146..469, complementary strand (Yanisch-Perron et al., Gene "
        "33:103-119, 1985)"
    ),
)

#: Every teaching sequence, in the order the course uses them.
ALL_EXAMPLES: tuple[ExampleSequence, ...] = (
    BALANCED_TEMPLATE,
    GC_RICH_TEMPLATE,
    HAIRPIN_TEMPLATE,
    AT_REPEAT_TEMPLATE,
    LACZ_ALPHA,
)

#: The pair of tails the capstone uses: EcoRI forward, HindIII reverse.
CAPSTONE_FWD_TAIL = "GAATTC"
CAPSTONE_REV_TAIL = "AAGCTT"

#: What the module returns for each template, as of the rubric in
#: ``primer_rubric.PrimerRubric``. Two entries per template: ``free`` is the
#: default search, ``full_coverage`` is the same search with the Coverage
#: toggle on (``require_full_target=True``), which is where three of the four
#: synthetic templates fail.
#:
#: Recomputed and compared in ``test_primer_design_course.py``: if the Tm
#: model, the thresholds or the candidate search change, that test fails here
#: rather than letting a lesson quote a number the app no longer shows.
ANSWER_KEYS: dict[str, dict[str, object]] = {
    "cyto_ex1_balanced:free": {
        "forward": "TACGGACGGCACTTGCTT",
        "forward_tm": 63.5,
        "forward_gc": 55.6,
        "reverse": "ATTCAAGCACACGGCTCA",
        "reverse_tm": 61.24,
        "reverse_gc": 50.0,
        "product_bp": 182,
        "score": 1.0,
        "verdict": "pass",
        "failed": (),
        "amplicon_region": (11, 193),
    },
    "cyto_ex1_balanced:full_coverage": {
        "forward": "ATGTCAGGTCGTACGGACGGCACTT",
        "forward_tm": 71.31,
        "forward_gc": 56.0,
        "reverse": "GATACTCATTCAAGCACACGGCTCA",
        "reverse_tm": 66.33,
        "reverse_gc": 48.0,
        "product_bp": 200,
        "score": 1.0,
        "verdict": "pass",
        "failed": (),
        "amplicon_region": (0, 200),
    },
    "cyto_ex2_gc_rich:free": {
        "forward": "CGTTCGGTCGCTCTGTGG",
        "forward_tm": 65.15,
        "forward_gc": 66.7,
        "reverse": "CTTCCGAGCGGCGTCCAT",
        "reverse_tm": 67.12,
        "reverse_gc": 66.7,
        "product_bp": 193,
        "score": 0.8571,
        "verdict": "fail",
        "failed": ("gc_content",),
        "amplicon_region": (4, 197),
    },
    "cyto_ex2_gc_rich:full_coverage": {
        "forward": "ATGGCGTTCGGTCGCTCTGTGG",
        "forward_tm": 71.41,
        "forward_gc": 63.6,
        "reverse": "GGGCTTCCGAGCGGCGTCCAT",
        "reverse_tm": 74.22,
        "reverse_gc": 71.4,
        "product_bp": 200,
        "score": 0.8571,
        "verdict": "fail",
        "failed": ("gc_content",),
        "amplicon_region": (0, 200),
    },
    "cyto_ex3_hairpin:free": {
        "forward": "AGTTATCTCGGCAGTTCTCAT",
        "forward_tm": 60.01,
        "forward_gc": 42.9,
        "reverse": "TCACACTTGGCTCGAAGA",
        "reverse_tm": 59.88,
        "reverse_gc": 50.0,
        "product_bp": 192,
        "score": 1.0,
        "verdict": "pass",
        "failed": (),
        "amplicon_region": (6, 198),
    },
    "cyto_ex3_hairpin:full_coverage": {
        "forward": "CTGCCGAGTTATCTCGGCAGT",
        "forward_tm": 66.06,
        "forward_gc": 57.1,
        "reverse": "GATCACACTTGGCTCGAAGA",
        "reverse_tm": 61.31,
        "reverse_gc": 50.0,
        "product_bp": 200,
        "score": 0.8571,
        "verdict": "fail",
        "failed": ("hairpin", "self_dimer"),
        "amplicon_region": (0, 200),
    },
    "cyto_ex4_at_repeats:free": {
        "forward": "TCTCTCACACTATGGGTTCTG",
        "forward_tm": 60.2,
        "forward_gc": 47.6,
        "reverse": "CAATAAATCGATCAAAACTTCAATAGGG",
        "reverse_tm": 59.93,
        "reverse_gc": 32.1,
        "product_bp": 184,
        "score": 0.9286,
        "verdict": "fail",
        "failed": ("gc_content",),
        "amplicon_region": (9, 193),
    },
    "cyto_ex4_at_repeats:full_coverage": {
        "forward": "AGACCGACTTCTCTCACAC",
        "forward_tm": 60.14,
        "forward_gc": 52.6,
        "reverse": "ACTTTCACAATAAATCGATCAAAACTTC",
        "reverse_tm": 59.77,
        "reverse_gc": 28.6,
        "product_bp": 200,
        "score": 0.8571,
        "verdict": "fail",
        "failed": ("gc_content", "template_uniqueness"),
        "amplicon_region": (0, 200),
    },
    "cyto_capstone_lacz_alpha:free": {
        "forward": "GACCATGATTACGCCAAGC",
        "forward_tm": 60.56,
        "forward_gc": 52.6,
        "reverse": "CGGCATCAGAGCAGATTG",
        "reverse_tm": 60.02,
        "reverse_gc": 55.6,
        "product_bp": 317,
        "score": 1.0,
        "verdict": "pass",
        "failed": (),
        "amplicon_region": (2, 319),
    },
    "cyto_capstone_lacz_alpha:full_coverage": {
        "forward": "GAATTCATGACCATGATTACGCCAAG",
        "forward_tm": 59.42,
        "forward_gc": 45.0,
        "reverse": "AAGCTTCTATGCGGCATCAGAGCA",
        "reverse_tm": 61.44,
        "reverse_gc": 55.6,
        "product_bp": 336,
        "score": 1.0,
        "verdict": "pass",
        "failed": (),
        "amplicon_region": (0, 324),
    },
}


__all__ = [
    "ALL_EXAMPLES",
    "ANSWER_KEYS",
    "CAPSTONE_FWD_TAIL",
    "CAPSTONE_REV_TAIL",
    "ExampleSequence",
    "AT_REPEAT_TEMPLATE",
    "BALANCED_TEMPLATE",
    "GC_RICH_TEMPLATE",
    "HAIRPIN_TEMPLATE",
    "LACZ_ALPHA",
]
