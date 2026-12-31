# Validation

What the module's numbers were checked against, what agreed, and what has not
been checked at all. Every figure on this page is asserted by a test in
`tests/unit/test_validation_report.py`, so the page cannot drift away from the
code without CI failing.

Read the last section first if you are deciding whether to trust a result.

## 1. Melting temperature

`VectorAssemblyEngine.calculate_tm` is a two-state nearest-neighbour
calculation: Biopython's `Tm_NN` with the `DNA_NN3` table (Allawi & SantaLucia
1997) and `saltcorr=7` (Owczarzy *et al.* 2008). Three things were checked.

**The parameter table matches the publication.** All ten stacking terms and
both initiation terms in `DNA_NN3` equal Allawi & SantaLucia (1997) as printed:

| Stack | ΔH° (kcal/mol) | ΔS° (cal/mol·K) | | Stack | ΔH° | ΔS° |
|---|---|---|---|---|---|---|
| AA/TT | −7.9 | −22.2 | | GA/CT | −8.2 | −22.2 |
| AT/TA | −7.2 | −20.4 | | CG/GC | −10.6 | −27.2 |
| TA/AT | −7.2 | −21.3 | | GC/CG | −9.8 | −24.4 |
| CA/GT | −8.5 | −22.7 | | GG/CC | −8.0 | −19.9 |
| GT/CA | −8.4 | −22.4 | | init w/ terminal G·C | 0.1 | −2.8 |
| CT/GA | −7.8 | −21.0 | | init w/ terminal A·T | 2.3 | 4.1 |

This check was missing before. `test_primer_candidates.test_calculate_tm_is_unchanged`
compares the engine against Biopython *using the same table the engine uses*,
so a change in Biopython's `DNA_NN3` would move both sides together and pass.
The table is now pinned against the paper instead.

**The algebra is independently reproducible.** Re-deriving Tm from those
published values and the two-state equation,
Tm = ΔH° / (ΔS° + R·ln(C_T/4)) − 273.15, reproduces Biopython's answer for
every primer in the panel to within 1.1 × 10⁻¹³ °C — that is float noise, not
agreement to a tolerance.

| Primer | Tm at 1 M Na⁺ | Engine default | Salt shift |
|---|---|---|---|
| `ATGAGTAAAGGAGAAGAACT` | 63.57 °C | 54.21 °C | −9.36 |
| `GGAGAAGAACTTTTCACTGGAG` | 69.03 °C | 59.96 °C | −9.07 |
| `GCGCGCGCGCGCGCGC` | 87.32 °C | 80.61 °C | −6.71 |
| `ATATATATATATATAT` | 34.88 °C | 25.44 °C | −9.44 |
| `AACGCGGGAAAAAGTGGAAG` | 71.89 °C | 62.92 °C | −8.97 |

Engine defaults are 50 mM Na⁺, 1.5 mM Mg²⁺, 250 nM primer. The salt shift is
the correction's whole contribution, and it is large: between 6.7 and 9.4 °C
on these sequences, GC-rich primers least affected.

**Not checked: the salt correction itself.** That 6.7–9.4 °C comes from
Owczarzy *et al.* (2008) as implemented by Biopython, and it has not been
compared against the worked examples in that paper. It is the largest
unvalidated term in any Tm this module reports.

## 2. Restriction digests

Cut coordinates were checked against the published recognition sequences and
cut offsets, scanned by an independent regular expression rather than by the
engine's own machinery:

| Enzyme | Site | Top-strand cut | Enzyme | Site | Top-strand cut |
|---|---|---|---|---|---|
| EcoRI | G^AATTC | after 1 | SalI | G^TCGAC | after 1 |
| BamHI | G^GATCC | after 1 | XhoI | C^TCGAG | after 1 |
| HindIII | A^AGCTT | after 1 | NdeI | CA^TATG | after 2 |
| PstI | CTGCA^G | after 5 | XbaI | T^CTAGA | after 1 |

On a 132 bp template carrying every site twice, all **16 of 16** cut positions
agree, and the resulting fragment lengths sum exactly to the template length.

**Not checked: NEBcutter.** The build environment cannot reach it, so no
independent tool has confirmed these maps. The recognition sequences
themselves come from REBASE through Biopython, which is also what the engine
uses — the published cut offsets in the test are the part that is independent.
A NEBcutter cross-check on three real constructs remains outstanding.

## 3. Gel and ladders

**Lambda/HindIII agrees with the genome.** The eight fragment sizes
(23130, 9416, 6557, 4361, 2322, 2027, 564, 125 bp) sum to **48,502 bp**, the
length of the phage λ genome. A digest's fragments must account for the whole
molecule, so this is a real arithmetic check on the band list.

**The 1 kb Plus ladder is not verified, and the module says so.** Its
`provenance` field records that supplier listings under this trade name
disagree — on the number of bands, on the upper range, and on whether the
orientation band is 1,500 or 1,650 bp. The band list here is representative,
not a specific catalogue number. Confirm against the datasheet for the ladder
you actually run before reading a size off a simulated gel.

What is checked about it is the model's behaviour:

* Band intensity is exactly proportional to fragment size for every band
  except the 1,650 bp orientation marker, which carries **2.5×** the intensity
  its mass alone would give.
* 1,650 and 2,000 bp sit **3.3 mm** apart on an 80 mm lane: the doublet.
* The 10,000 and 100 bp bands sit exactly on the resolving window's bounds and
  are flagged `at_edge`, not thrown off scale — the size is known, only the
  position is at the limit.

## 4. CRISPR guide scores

**There is no published score to compare against, because the module does not
implement one.** `grna_designer` says so in its own docstring: the off-target
score is a position-weighted mismatch heuristic *in the style of* CFD, with
illustrative weights, and explicitly not the Doench *et al.* (2016) CFD matrix,
which is indexed by mismatch type × position and also penalises non-canonical
PAMs. The on-target efficiency score is a rule of thumb — a base of 70 adjusted
by fixed increments for GC content and poly-T motifs. Both are conventions.
Neither agrees or disagrees with a paper; there is nothing to agree with.

What is validated is the part that has a right answer. On a 1,200 bp
pseudo-random sequence, the engine finds **138** SpCas9 (NGG) protospacers, and
that set is exactly equal — in both directions, no extras and no omissions — to
an independent enumeration of 20-mers followed by NGG on either strand.

**The off-target search covers the submitted sequence only.** No genome is
loaded. A high score means "few near-matches in the sequence you pasted", never
"specific in your strain". `off_target_scope` owns that wording and every
surface uses it. Screen candidates against the real reference genome before
ordering.

## What is not validated

| Claim | Status |
|---|---|
| Nearest-neighbour parameters | Checked against Allawi & SantaLucia (1997) |
| Two-state Tm algebra | Independently re-derived, agrees to float noise |
| Magnesium salt correction | **Not checked against Owczarzy (2008)** |
| Cut coordinates | Checked against published sites and offsets |
| Digest maps vs NEBcutter | **Not checked — tool unreachable from CI** |
| Lambda/HindIII band list | Sums to the λ genome length |
| 1 kb Plus band list | **Not verified against any catalogue number** |
| Gel intensity and spacing model | Checked for internal consistency only |
| Guide off-target score | **Not a published score; heuristic by design** |
| Genome-wide off-target search | **Not implemented** |
| Hairpin ΔG | Stem only; loop entropies omitted, so values are conservative |

Nothing on this page was measured in a laboratory. Every "checked" row means
the implementation agrees with a published number or with an independent
re-derivation — not that the prediction matches an experiment.
