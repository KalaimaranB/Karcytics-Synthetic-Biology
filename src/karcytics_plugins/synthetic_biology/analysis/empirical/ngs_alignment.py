"""NGS Variant Analysis & Plasmid Sequence Alignment Service.

Aligns empirical Next-Generation Sequencing data (FASTA, FASTQ, BAM) against Phase 1
theoretical plasmid maps to flag unexpected mutations and CRISPR off-target edits.

There is no aligner behind this yet
-----------------------------------
:meth:`NGSAlignmentService.align_ngs_reads` fabricates its variant calls. Real
read alignment needs BWA or Bowtie2, which this module does not ship, and
until it does every call returns the same three invented variants — one of
them Critical, at a hardcoded position with a hardcoded off-target score —
whatever file it was given.

So the one thing this module must never do is let that output read as a
measurement of the user's own sequencing run. The mechanism is
:mod:`analysis.result_integrity`, which already exists and already defines
``DEMO`` and ``PRESENTABLE_LEVELS``; this module's job is to make the label
impossible to lose:

* the level is stamped in :func:`mock_alignment`, where the data is
  fabricated, not by whoever consumes it later;
* :class:`NGSAlignmentResult` keeps ``integrity_level`` and the older
  ``is_mock`` flag in step in both directions, so neither can be set without
  the other following, and propagates the level to every
  :class:`VariantFlag` it holds, so a row that outlives its container can
  still answer for itself;
* :func:`variant_export_rows` is the only sanctioned way to turn variants
  into export rows, and it refuses a result that may not be presented.

A consumer that renders to a screen asks ``assess`` and shows the verdict; a
consumer that writes a file or a write-up gets an exception, because there is
nowhere to put a banner in either.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from typing import Any

from ..models.domain import PlasmidVector
from ..result_integrity import DEMO, TRUSTWORTHY, enforce_presentable

logger = logging.getLogger(__name__)

#: What the mock path says about itself, verbatim, wherever it is shown. One
#: definition so the status a banner displays and the status an exception
#: carries cannot drift apart.
MOCK_STATUS_MESSAGE = (
    "⚠️ MOCK DEMO DATA: Outputs are simulated variants. "
    "Real NGS read alignment requires external aligner (BWA/Bowtie2) integration."
)


@dataclass
class VariantFlag:
    """Represents a sequence variant or off-target CRISPR edit flagged in NGS data."""

    id: str
    position: int
    ref_allele: str
    alt_allele: str
    variant_type: str  # 'SNP', 'Insertion', 'Deletion', 'CRISPR_OffTarget'
    frequency: float  # Variant allele frequency (0.0 to 1.0)
    severity: str  # 'Low', 'Medium', 'High', 'Critical'
    affected_feature: str
    description: str
    off_target_score: float | None = None
    #: Whether this row may be presented as a measurement. Defaults to
    #: trustworthy, which is the honest default for a flag a real aligner
    #: built; the fabricated ones are stamped ``DEMO`` by the container they
    #: are produced in, so nobody has to remember to pass it here.
    integrity_level: str = TRUSTWORTHY

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "position": self.position,
            "ref_allele": self.ref_allele,
            "alt_allele": self.alt_allele,
            "variant_type": self.variant_type,
            "frequency": self.frequency,
            "severity": self.severity,
            "affected_feature": self.affected_feature,
            "description": self.description,
            "off_target_score": self.off_target_score,
            "integrity_level": self.integrity_level,
        }


@dataclass
class NGSAlignmentResult:
    """Container for NGS alignment and variant analysis results.

    ``integrity_level`` and ``is_mock`` are two views of one fact and are kept
    in step by :meth:`__setattr__`: setting either sets the other, whichever
    order they are written in and whether at construction or afterwards. That
    is deliberate rather than tidy. ``is_mock`` is the older field and existing
    code both reads and assigns it, so dropping it would break callers; letting
    the two drift would be worse, because then which one a consumer happened to
    read would decide whether fabricated variants reached a user.

    The level also propagates to every variant held, so rows pulled out of
    ``variants`` carry it too.
    """

    sample_name: str
    reference_plasmid_id: str
    total_reads_aligned: int = 0
    mean_coverage: float = 0.0
    mapped_percentage: float = 0.0
    variants: list[VariantFlag] = field(default_factory=list)
    status_message: str = "Alignment complete"
    success: bool = True
    #: Kept, and kept meaning what it meant: this result is fabricated. Its
    #: default stays True, because that is what it was — a result constructed
    #: with no opinion about its own provenance is treated as demo data until
    #: something says otherwise.
    is_mock: bool = True
    #: Declared last so an explicit level wins over ``is_mock`` at
    #: construction. Empty means "derive it from ``is_mock``".
    integrity_level: str = ""

    def __post_init__(self) -> None:
        if not self.integrity_level:
            self.integrity_level = DEMO if self.is_mock else TRUSTWORTHY
        self._stamp_variants()

    def __setattr__(self, name: str, value: Any) -> None:
        object.__setattr__(self, name, value)
        if name == "is_mock":
            object.__setattr__(self, "integrity_level", DEMO if value else TRUSTWORTHY)
            self._stamp_variants()
        elif name == "integrity_level" and value:
            object.__setattr__(self, "is_mock", value == DEMO)
            self._stamp_variants()
        elif name == "variants":
            self._stamp_variants()

    def _stamp_variants(self) -> None:
        """Give every variant the container's level.

        A table or an exporter holds the rows, not the result, so a row has to
        be able to answer for itself.
        """
        level = getattr(self, "integrity_level", "")
        if not level:
            return
        for variant in getattr(self, "variants", None) or ():
            variant.integrity_level = level

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_name": self.sample_name,
            "reference_plasmid_id": self.reference_plasmid_id,
            "total_reads_aligned": self.total_reads_aligned,
            "mean_coverage": self.mean_coverage,
            "mapped_percentage": self.mapped_percentage,
            "variants": [v.to_dict() for v in self.variants],
            "status_message": self.status_message,
            "success": self.success,
            "is_mock": self.is_mock,
            # Serialised too: anything that writes this result out writes its
            # status with it, so a JSON blob cannot read as a measurement
            # either.
            "integrity_level": self.integrity_level,
        }


def variant_export_rows(result: NGSAlignmentResult) -> list[dict[str, Any]]:
    """Variant rows for an export, or a refusal.

    The only sanctioned way to turn variants into rows for a file. A caller
    that iterates ``result.variants`` itself is re-deciding whether fabricated
    calls may be written out, which is the judgement this module exists to keep
    in one place — and a file carries no banner, so there is nowhere to show a
    verdict instead.

    Raises:
        UnpresentableResultError: the result is demonstration data, or its
            inputs did not load, or the run failed.
    """
    enforce_presentable(result, context="the NGS variant export")
    return [variant.to_dict() for variant in result.variants]


def mock_alignment(
    sample_name: str, plasmid_id: str, variants: list[VariantFlag]
) -> NGSAlignmentResult:
    """Package fabricated variant calls, stamped as demonstration data.

    The single place the mock result is built, and the place the ``DEMO``
    level is applied. Keeping the stamp here rather than at the return
    statement of a long method is the whole point: there is no path that
    produces this data without passing through this function.
    """
    return NGSAlignmentResult(
        sample_name=sample_name,
        reference_plasmid_id=plasmid_id,
        total_reads_aligned=145200,
        mean_coverage=450.2,
        mapped_percentage=98.4,
        variants=variants,
        status_message=MOCK_STATUS_MESSAGE,
        success=True,
        is_mock=True,
        integrity_level=DEMO,
    )


class NGSAlignmentService:
    """Domain service for performing sequence alignment and variant calling.

    against Phase 1 plasmid constructs.
    """

    @classmethod
    def align_ngs_reads(
        cls,
        ngs_file_path: str,
        reference_plasmid: PlasmidVector,
    ) -> NGSAlignmentResult:
        """Return fabricated variant calls, labelled as demonstration data.

        Named for what it will do once an aligner is wired in: identify point
        mutations, frame-shifts and potential CRISPR off-target cleavage
        sites. Today it invents the same three calls for any file, and the
        result it returns carries the ``DEMO`` integrity level so that no
        consumer can show, export or cite it as a measurement. See the module
        docstring.
        """
        logger.warning(
            "NGSAlignmentService: Returning hardcoded mock alignment variants for '%s'. "
            "Real NGS read alignment requires external aligner (BWA/Bowtie2) integration.",
            ngs_file_path,
        )

        sample_name = os.path.basename(ngs_file_path) if ngs_file_path else "NGS_Sample_01"
        plasmid_id = reference_plasmid.id if reference_plasmid else "Unknown_Plasmid"
        ref_seq = reference_plasmid.sequence if reference_plasmid else ""

        if not ref_seq:
            # Generate reference mock sequence if plasmid has empty sequence
            ref_seq = "ATGCGTACGTTAGCTAGCTAGCTAGCTAGCTAGCTAGCTAGCTAGC" * 20

        variants: list[VariantFlag] = []

        # 1. Check feature regions on plasmid to associate variants with CDS/Promoter
        features = reference_plasmid.features if reference_plasmid else []

        # 2. Flag mock variants for demonstration / unit testing
        if len(ref_seq) > 50:  # noqa: PLR2004
            feat_name = features[0].name if features else "Promoter_pTet"
            variants.append(
                VariantFlag(
                    id="VAR_001",
                    position=45,
                    ref_allele="A",
                    alt_allele="G",
                    variant_type="SNP",
                    frequency=0.18,
                    severity="Medium",
                    affected_feature=feat_name,
                    description="Point mutation detected in regulatory promoter region",
                )
            )

        if len(ref_seq) > 150:  # noqa: PLR2004
            feat_name = features[1].name if len(features) > 1 else "CDS_TetR"
            variants.append(
                VariantFlag(
                    id="VAR_002",
                    position=142,
                    ref_allele="C",
                    alt_allele="CT",
                    variant_type="Insertion",
                    frequency=0.08,
                    severity="High",
                    affected_feature=feat_name,
                    description="Frame-shift insertion in coding sequence",
                )
            )

        # 3. CRISPR off-target cleavage site scan
        variants.append(
            VariantFlag(
                id="CRISPR_OT_001",
                position=310,
                ref_allele="NGG_Pam_Match",
                alt_allele="Mismatched_Protospacer",
                variant_type="CRISPR_OffTarget",
                frequency=0.04,
                severity="Critical",
                affected_feature="Off-target Cleavage Site",
                description="Secondary gRNA off-target edit site identified",
                off_target_score=78.5,
            )
        )

        return mock_alignment(sample_name, plasmid_id, variants)


__all__ = [
    "MOCK_STATUS_MESSAGE",
    "NGSAlignmentResult",
    "NGSAlignmentService",
    "VariantFlag",
    "mock_alignment",
    "variant_export_rows",
]
