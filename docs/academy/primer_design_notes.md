# Primer Design course — source notes

Companion to the Cyto Academy course `synbio_primer_design_v1`
(`src/karcytics_plugins/synthetic_biology/tutorials/primer_design.py`).

It exists so a reviewer can check the course against the code rather than
against their own recollection of primer design. Every explanation in the
course was written from the functions named below; where the course makes a
claim about this module's behaviour, the file and function it came from is
here. The last two sections are the ones to read first: the accuracy questions
I would like a second opinion on, and the gaps the course names as outside the
tool.

## Where each lesson came from

| Lesson (step ids) | Taught from |
|---|---|
| What a primer is; 3′-OH; PCR cycle (`pd_what_is_a_primer` … `pd_q_three_prime_mismatch`) | General molecular biology, not module code. The 3′-mismatch result is the claim `primer_rubric.THRESHOLD_PROVENANCE["three_prime_window"].mechanism_claim` attributes to Newton et al. (1989). |
| Coordinates are 0-based, half-open (`pd_coordinates_convention`) | `primer_screen.product_length`, including the comment about the two disagreeing implementations it replaced. |
| Length window, 18–30 (`pd_length_window`) | `PrimerRubric.min_length` / `max_length`, and their `CONVENTION` entries in `THRESHOLD_PROVENANCE`. |
| The candidate grid, 169 per end (`pd_search_space`) | `VectorAssemblyEngine._build_primer_grid`; `PrimerRubric.max_offset` (12). 13 lengths × 13 offsets. |
| The `max_pool` heuristic and the seven seconds (`pd_pairing_cost`) | `generate_primer_candidates`'s `max_pool` docstring, which states both the timing and that a complementary-but-mediocre pair can be missed. |
| Tm: model, table, conditions (`pd_tm_in_the_code`) | `VectorAssemblyEngine.calculate_tm`: `MeltingTemp.Tm_NN`, `nn_table=DNA_NN3` (Allawi & SantaLucia 1997), `Na=50`, `Mg=1.5`, `dnac1=dnac2=250`, `saltcorr=7` (Owczarzy et al. 2008). |
| ΔG = ΔH − TΔS (`pd_tm_math`, `pd_q_tm_math`) | `thermodynamics.delta_g_37`, `duplex_enthalpy_entropy`, `R_KCAL`, `T37_K`. |
| Target Tm ranks but never fails (`pd_target_tm`, `pd_reset_target_tm`, `pd_q_tm_match`) | `generate_primer_candidates`'s sort key and its comment on why target proximity outranks pair balance. No check in `primer_screen` reads absolute Tm. |
| Coverage (`pd_coverage_toggle`, `pd_q_ex3_fix`) | `require_full_target` in `generate_primer_candidates`, and `covers_full_target` / `trimmed_5p` / `trimmed_3p` in each candidate. |
| The fourteen checks (`pd_rubric_panel_tour`) | `primer_screen.SINGLE_CHECKS` (5, applied to each primer) + `PAIR_CHECKS` (4). 5 + 5 + 4 = 14. |
| GC measured on the annealing region (`pd_gc_annealing_region`) | `primer_screen.annealing_region`, `screen_primer`, and the "Two defects in the original implementation" comment above the primer-design section of `vector_builder.py`. |
| GC remediation (`pd_q_gc`) | `primer_screen.REMEDIATION[GC_CONTENT]`, nearly verbatim. |
| 3′ clamp, both bounds (`pd_clamp`) | `check_three_prime_clamp`; `clamp_window=5`, `clamp_min_gc=1`, `clamp_max_gc=3`, and the comment on why the upper bound matters. |
| Provenance labels (`pd_q_clamp`, `pd_methods_read`) | `primer_screen._label_of` and the three phrases it returns; `THRESHOLD_PROVENANCE` for which fields carry a mechanism. |
| Poly-base runs (`pd_poly_run`) | `longest_homopolymer`, `max_poly_run=4`. |
| Tm matching (`pd_tm_match`) | `check_pair_tm`, `pair_tm_tolerance=5.0`, and `REMEDIATION[PAIR_TM_MATCH]`. |
| Structure cutoffs and the 3′ rule (`pd_structure_dg`) | `_structure_check`; `hairpin_min_dg=-3.0`, `self_dimer_min_dg=-6.0`, `hetero_dimer_min_dg=-6.0`, `three_prime_dimer_min_dg=-4.0`, `three_prime_window=5`. |
| How a hairpin is found, and `stem-only` (`pd_hairpin_detail`) | `thermodynamics.hairpin` (`min_stem=3`, `min_loop=3`) and the module docstring's statement that the omitted loop term makes the figure conservative. |
| How dimers are found (`pd_dimer_detail`) | `thermodynamics._scan_duplex` and `duplex_enthalpy_entropy` (stacking + `init` + per-end `init_A/T` penalty). |
| Tails, and the two different rules (`pd_tails_lesson`, `pd_tail_tm_trap`) | `screen_primer` (composition on the annealing region, structures on the full oligo) and the caption in `_build_candidates_tab`. |
| The internal-site warning (`pd_capstone_internal_sites`) | `plasmid_assembly_view._on_internal_sites`; `restriction.sites_in_region`, whose docstring states the insert-destroying case. |
| Score and `incomplete` (`pd_score_lesson`, `pd_q_score`) | `primer_screen.score` and `summarise`. |
| Uniqueness, exact matches, both strands (`pd_uniqueness_behind`, `pd_q_ex4`) | `count_binding_sites` and `check_template_uniqueness`. The "loaded sequences only" limitation is the one `pyproject.toml`'s release notes already list. |
| Methods and citations (`pd_methods_read`, `pd_q_methods`) | `plasmid_controller.record_primer_design`; `analysis/citations.py`. |
| Cheat sheet | `PrimerRubric` defaults and `THRESHOLD_PROVENANCE`, field by field. |

## The teaching sequences

`tutorials/example_sequences.py`. Four are synthetic and were generated under a
constraint, then kept only once this module's own screening produced the
intended verdict; one is real.

| Example | Property | What the module returns |
|---|---|---|
| `cyto_ex1_balanced` (200 bp, 51.5% GC) | Nothing wrong with it | `pass`, score 1.00, both with and without Coverage |
| `cyto_ex2_gc_rich` (200 bp, 71.5% GC) | Every reachable window is ≥60% GC | `fail` on `gc_content`, both primers, every candidate |
| `cyto_ex3_hairpin` (200 bp, 49% GC) | 8 bp stem + 4 nt loop planted at base 1 | Coverage off: `pass`. Coverage on: `fail` on `hairpin` (−9.60 kcal/mol) and `self_dimer` |
| `cyto_ex4_at_repeats` (200 bp, 31% GC) | First 24 bases repeated at position 111 | `fail` on `gc_content` and `template_uniqueness` (forward binds 2×) |
| `cyto_capstone_lacz_alpha` (324 bp, 55.2% GC) | Real: GenBank L09137.2, bases 146..469, complementary strand | With EcoRI/HindIII tails and Coverage on: `pass`, 336 bp — and the internal-site warning fires, because both enzymes cut the polylinker inside it |

The capstone sequence was fetched from GenBank, not typed from memory.
`test_primer_design_course.py` pins its length (324), its reading frame (starts
`M`, ends on a stop, no internal stop) and its restriction map (exactly one
site each for EcoRI, HindIII, BamHI, SalI, PstI, SphI, XbaI, KpnI and SacI), so
a wrong base could not survive all three.

`ANSWER_KEYS` in the same module holds what the engine returns for each
template. They are recomputed by the test suite, and the tests also check that
every primer sequence and every Tm written into a lesson's prose appears in
those keys — so a stale figure in a bubble fails a test rather than misleading
a student.

## Accuracy questions I would like reviewed

1. **Tm tables differ between the two code paths.** `calculate_tm` uses
   Biopython's `DNA_NN3` (Allawi & SantaLucia 1997), while
   `thermodynamics.NN_PARAMS` reads `DNA_NN4` (SantaLucia & Hicks 2004) for the
   structure free energies. Both are defensible, and `citations.py` already
   records the `DNA_NN3` choice, but the course now states each one explicitly
   and a student comparing the two lessons may reasonably ask why they differ.
   Worth either a sentence in the code or a deliberate alignment.
2. **"Anneal a few degrees below Tm"** is in the Target Tm lesson as a rule of
   thumb, attributed to nobody. It is standard practice; it is also exactly the
   kind of convention this course trains students to be suspicious of. I would
   rather it stay flagged as a rule of thumb than acquire a citation it does
   not deserve, but say if you want it cut.
3. **The 5-base clamp window on short primers.** `check_three_prime_clamp`
   skips rather than fails when the annealing region is shorter than the
   window. No course step hits that path, because the rubric's minimum length
   is 18, but a department rubric with a short minimum would produce skipped
   clamp checks and an `incomplete` verdict that the course does not prepare
   students for.
4. **Hairpin loop term.** The course repeats the module's own claim that a
   stem-only figure can only overstate stability. That holds for a given stem,
   which is what the code computes. Worth a second pair of eyes on the wording.
5. **Capstone framing.** The capstone deliberately has students build a design
   that passes every check and is still wrong, because the tail enzymes cut
   inside the insert. It is the strongest lesson in the course, and it is also
   the one place where a student following instructions produces something they
   must then be told not to order. If that is too sharp for a first-year
   audience, the alternative is to design it correctly first and break it
   afterwards — say which you prefer.

## What the course says is outside the tool

Named in the lessons as "in the lab you'd also…", so a student does not mistake
the module's silence for the absence of a problem:

- **GC-rich protocols** — DMSO, betaine, longer or hotter denaturation,
  GC-specific buffers. The module has no notion of cycling conditions,
  additives or polymerase choice (`pd_ex2_lab_reality`).
- **Genome-wide specificity** — `count_binding_sites` matches exactly, within
  the loaded sequence only. Real mispriming is partial matching anywhere in the
  genome, which is a BLAST or a dedicated tool (`pd_q_ex4`). This is the
  known limitation already listed in the release notes.
- **Reaction conditions behind the Tm** — the 50 mM Na⁺ / 1.5 mM Mg²⁺ / 250 nM
  assumptions are not editable in the UI (`pd_tm_in_the_code`).
- **The full hairpin energy** — loop terms are absent, by the decision recorded
  in `thermodynamics`'s docstring (`pd_hairpin_detail`).
- **Degenerate bases, RNA, and modified oligos** — `sequence_input` rejects
  anything that is not DNA; the course mentions the `U`→`T` case only.

If any of those becomes implemented, the matching lesson should change from
"the app does not do this" to teaching it, and the step ids above say where.
