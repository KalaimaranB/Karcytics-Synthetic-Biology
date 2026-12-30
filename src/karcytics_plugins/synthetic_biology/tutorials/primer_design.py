"""Primer Design, End to End — the module's long-form Academy course.

Written for a strong Grade 12 student: someone who has met DNA, base pairing
and enzymes in school biology and seen bond energies in chemistry, and who has
had no university molecular biology and no thermodynamics. Every term is
defined where it first appears, and nothing assumes calculus.

How this differs from ``plasmid_assembly``
------------------------------------------
:mod:`.plasmid_assembly` is the 25-minute tour: it walks the whole workflow
once, from a loaded sequence to a predicted gel, and its primer steps say what
each control does. This course does one part of that workflow slowly. It takes
roughly 70 minutes, and the difference is spent on two things the tour has no
room for:

1. **The biology under each rubric check.** Why a polymerase needs a 3' end at
   all, what a melting temperature *is* in terms of hydrogen bonds and base
   stacking, why a mismatch at the 3' end is fatal while one in the middle
   often is not, why a hairpin competes with the template.
2. **What this module's own code actually does with that biology.** Which
   published parameter set computes the Tm and at what salt and primer
   concentration, what the search space of candidates is, how the free
   energies are summed, which thresholds are published and which are this
   module's convention, and where the implementation is deliberately simpler
   than the real chemistry.

The second point is the reason the course is worth having rather than a
textbook chapter. A student using a design tool has to know which numbers on
screen are computations, which are conventions, and which are predictions —
and the only honest way to teach that is against the code that produces them.
``docs/academy/primer_design_notes.md`` records, lesson by lesson, which
function each explanation was written from.

Teaching templates
------------------
The course designs against the five sequences in :mod:`.example_sequences`,
each chosen so that one rubric check behaves one way: a clean template, a
GC-rich one, one with a hairpin planted at the 5' end, one that is AT-rich and
carries a repeat, and the real lacZ-alpha fragment of pUC19 for the capstone.
The numbers quoted in the lessons below are what this module returns for those
templates, and ``tests/unit/test_primer_design_course.py`` recomputes them, so
a lesson cannot go on quoting a figure the app has stopped showing.

Scope, and what is deliberately absent
--------------------------------------
Nothing here teaches a feature that does not exist. Where real lab practice
needs something this module does not model — a genome-wide specificity search,
additives for a GC-rich template, a hairpin loop term — the lesson says so in
as many words and labels it as outside the tool. Those gaps are listed at the
end of the notes document so they are a to-do list rather than a rumour.

See ``context.py`` for what the validators may inspect and ``validators.py``
for the checks. No Qt imports: a course is declarative data.
"""

from __future__ import annotations

from karcytics_sdk.plugin.tutorial_models import QUESTION_PREDICT as _PREDICT
from karcytics_sdk.plugin.tutorial_models import (
    ActionStep,
    AnswerChoice,
    BranchingStep,
    Course,
    InfoStep,
    InteractionStep,
    QuestionStep,
    VerificationStep,
)

from .example_sequences import (
    AT_REPEAT_TEMPLATE,
    BALANCED_TEMPLATE,
    CAPSTONE_FWD_TAIL,
    CAPSTONE_REV_TAIL,
    GC_RICH_TEMPLATE,
    HAIRPIN_TEMPLATE,
    LACZ_ALPHA,
)
from .plasmid_assembly import (
    AMPLIFICATION_TRACK,
    BTN_IMPORT,
    BTN_METHODS,
    BTN_PASTE,
    BTN_PRIMER,
    BTN_RUN_DESIGN,
    CANDIDATE_TABLE,
    COORDS_ROW,
    COVERAGE_TOGGLE,
    FEATURE_COMBO,
    FWD_TAIL,
    IMPORT_NOTICE,
    PRIMER_TABBAR,
    RUBRIC_PANEL,
    SEQUENCE_VIEWER,
    TM_SPIN,
)
from .validators import (
    BothTailsAdded,
    CandidateSelected,
    CandidatesRanked,
    MethodRecorded,
    PlasmidLoaded,
    PrimerDialogOpen,
    TargetTmMovedOff,
    ViewingDialogTab,
)

#: The reverse 5' tail box. ``plasmid_assembly`` only ever spotlights the
#: forward one; the capstone here needs both, because cloning a fragment into
#: a vector needs a site at each end.
REV_TAIL = "primer_rev_tail_edit"


def _fasta_block(example: object) -> str:
    """One teaching record as a fenced FASTA block for a lesson's text.

    The FASTA text is generated from :mod:`.example_sequences` rather than
    written into the lesson, so the bases a student pastes and the bases the
    tests screen are the same string by construction.
    """
    fasta = example.fasta()  # type: ignore[attr-defined]
    return f"```\n{fasta}```"


def _show_plasmid_tab(panel: object) -> None:
    """Put the workspace on Plasmid Assembly before the course points at it.

    Duck-typed and silent on failure: the Academy can be opened from any tab,
    the workspace starts on Design, and a step whose only job is navigation
    must never be the thing that ends a lesson. See the equivalent in
    ``plasmid_assembly`` for the bug that made this a step rather than an
    assumption.
    """
    opener = getattr(panel, "show_plasmid_tab", None)
    if callable(opener):
        opener()


# The step list is assembled in phases rather than written as one literal.
# It is ninety-odd steps long, and a single list that size is unreadable and
# unreviewable; each block below is one teaching phase, in course order.
_steps = [
    # ══ PHASE 0: What a primer is for ════════════════════════════════════════
    InfoStep(
        id="pd_welcome",
        text=(
            "Hey, I'm **Cyto** 👋. This one is long — about **70 minutes** — and it is all "
            "about one object: the **primer**.\n\n"
            "By the end you'll be able to look at any primer pair and say what every number "
            "beside it means, which of them came out of published physics, which are "
            "house rules, and what is still your decision. We'll design five pairs along the "
            "way, and the last one is a real plasmid fragment."
        ),
        cyto_emotion="cheering",
        cyto_animation="cheering",
        next_step_id="pd_goto_plasmid_tab",
    ),
    ActionStep(
        id="pd_goto_plasmid_tab",
        text="Taking you to the Plasmid Assembly tab…",
        cyto_emotion="talking",
        action=_show_plasmid_tab,
        next_step_id="pd_what_is_a_primer",
    ),
    InfoStep(
        id="pd_what_is_a_primer",
        text=(
            "**A primer is a short piece of single-stranded DNA — usually 18 to 25 bases — "
            "that you design to stick to one exact spot on a longer piece of DNA.**\n\n"
            "Stick how? By base pairing: A opposite T, G opposite C. If your primer's bases "
            "are the complement of the template's bases at that spot, the two zip together. "
            "Everywhere else on the template, they don't.\n\n"
            "That is the whole trick. A primer is a way of **pointing at a position** in a "
            "molecule far too small to point at."
        ),
        cyto_emotion="talking",
        target_widget_names=[SEQUENCE_VIEWER],
        next_step_id="pd_why_needed",
    ),
    InfoStep(
        id="pd_why_needed",
        text=(
            "Why you cannot do without one.\n\n"
            "**DNA polymerase**, the enzyme that copies DNA, cannot start a new strand from "
            "nothing. It can only **add bases to an end that already exists** — specifically "
            "to a free **3′ hydroxyl** group (3′-OH), the chemical 'handle' at one end of a "
            "DNA strand.\n\n"
            "So before anything can be copied, something has to supply that handle, already "
            "paired to the template. That something is the primer. Everything else in this "
            "course is about putting it in the right place and making sure it stays stuck."
        ),
        cyto_emotion="talking",
        next_step_id="pd_five_prime_three_prime",
    ),
    InfoStep(
        id="pd_five_prime_three_prime",
        text=(
            "Two labels you'll see constantly: **5′** (five-prime) and **3′** (three-prime). "
            "They're just the two ends of a DNA strand, named after which carbon of the sugar "
            "sticks out.\n\n"
            "What matters is the asymmetry: polymerase **only** extends the 3′ end, so it "
            "always reads the template in one direction and writes in one direction.\n\n"
            "Everything in this app writes sequences 5′→3′, left to right. When you order a "
            "primer, the first base you type is its 5′ end and the last is its 3′ end — the "
            "business end."
        ),
        cyto_emotion="idle",
        next_step_id="pd_predict_hard_part",
    ),
    QuestionStep(
        id="pd_predict_hard_part",
        text=(
            "Before we go on — a guess, not a test. If a primer is just 20 bases that match "
            "the template, what do you think makes designing one *hard*?\n\n"
            "I'll come back to your answer later."
        ),
        cyto_emotion="idle",
        kind=_PREDICT,
        question_id="hard_part_guess",
        choices=[
            AnswerChoice(text="Finding a stretch that matches at all"),
            AnswerChoice(text="Making both primers stick at the same temperature"),
            AnswerChoice(text="Stopping the primer sticking to the wrong things"),
            AnswerChoice(text="No idea yet"),
        ],
        next_step_id="pd_pcr_cycle",
    ),
    InfoStep(
        id="pd_pcr_cycle",
        text=(
            "The reaction primers were invented for is **PCR** — the polymerase chain "
            "reaction, which makes billions of copies of one chosen stretch of DNA. It is "
            "three temperatures, repeated about 30 times:\n\n"
            "1. **Denature, ~95 °C.** Heat pulls the double helix apart into single strands. "
            "No chemistry breaks — only the hydrogen bonds between the strands.\n"
            "2. **Anneal, ~50–65 °C.** Cool it, and short things find their partners fastest. "
            "Your primers bind their matching spots before the long strands can re-pair.\n"
            "3. **Extend, ~72 °C.** Polymerase grabs each primer's 3′ end and copies along the "
            "template.\n\n"
            "Every cycle doubles what is between the two primers. **That annealing temperature "
            "in step 2 is the number your whole design has to agree with.**"
        ),
        cyto_emotion="talking",
        next_step_id="pd_q_two_primers",
    ),
    QuestionStep(
        id="pd_q_two_primers",
        text="Why does PCR need **two** primers rather than one?",
        cyto_emotion="talking",
        choices=[
            AnswerChoice(
                text="For speed — two is twice as fast",
                feedback=(
                    "Not speed. With one primer you would copy one strand, once per cycle: "
                    "the amount of DNA would grow by addition, not by doubling."
                ),
            ),
            AnswerChoice(
                text="One for each strand, pointing at each other, so each new copy is a "
                "template for the other primer",
                correct=True,
            ),
            AnswerChoice(
                text="In case one of them fails",
                feedback=(
                    "They aren't spares. Each primer can only start copying on one of the two "
                    "strands, because polymerase only works in one direction."
                ),
            ),
        ],
        explanation=(
            "The **forward** primer matches the bottom strand and is copied rightwards; the "
            "**reverse** primer matches the top strand and is copied leftwards. They face each "
            "other across the region you want. That is what makes the amount double every "
            "cycle, and it is why everything in the app comes in pairs: two sequences, two Tm "
            "values, and a product length measured between them."
        ),
        next_step_id="pd_other_uses",
    ),
    InfoStep(
        id="pd_other_uses",
        text=(
            "PCR is where primers started, but in synthetic biology you'll use them for more:\n\n"
            "• **Cloning** — amplify a gene, then paste it into a plasmid.\n"
            "• **Adding sequence you want** — bolt extra bases onto a primer's 5′ end and they "
            "end up in every copy. That's how restriction sites and assembly overlaps get "
            "added, and it's how **Gibson assembly** and **Golden Gate** work: primers put "
            "matching ends on the pieces so they join in one chosen order.\n"
            "• **Sequencing** — a sequencing reaction needs a primer to say where to start "
            "reading.\n"
            "• **Checking** — a colony PCR that gives a band of the right size says your "
            "construct is probably right.\n\n"
            "Same object every time, judged by the same rules."
        ),
        cyto_emotion="pointing",
        next_step_id="pd_q_three_prime_mismatch",
    ),
    QuestionStep(
        id="pd_q_three_prime_mismatch",
        text=(
            "A 20-base primer matches its target perfectly except for **the very last base at "
            "its 3′ end**, which is wrong. What happens?"
        ),
        cyto_emotion="talking",
        choices=[
            AnswerChoice(
                text="It works fine — 19 out of 20 is plenty of grip",
                feedback=(
                    "It has plenty of grip; that isn't the problem. The problem is where the "
                    "mismatch sits, not how much of the primer is bound."
                ),
            ),
            AnswerChoice(text="It essentially fails to prime", correct=True),
            AnswerChoice(
                text="The polymerase chews the wrong base off and carries on",
                feedback=(
                    "Taq polymerase, the standard PCR enzyme, has no detectable 3′→5′ "
                    "proofreading activity, so there is nothing to remove the bad base."
                ),
            ),
        ],
        explanation=(
            "The 3′ end is the end the enzyme extends, and the enzyme's active site needs a "
            "properly paired 3′ base to work with. A mismatch *in the middle* of a primer is "
            "often tolerated; a mismatch at the 3′ base stops priming almost completely. "
            "Newton et al. (1989) showed exactly this, and it is an **experimental result**, "
            "not a rule of thumb.\n\n"
            "Remember it: this module judges anything that happens near a 3′ end much more "
            "harshly than the same thing in the middle, and that asymmetry is the reason."
        ),
        next_step_id="pd_example1_intro",
    ),
    # ══ PHASE 1: A template to work on ═══════════════════════════════════════
    InfoStep(
        id="pd_example1_intro",
        text=(
            "Time to get a sequence in. Here is the course's first template: 200 bases, "
            "balanced composition, nothing nasty hidden in it.\n\n"
            + _fasta_block(BALANCED_TEMPLATE)
            + "\n\nThat format is **FASTA**: one header line starting with `>`, then the "
            "bases. Copy the whole thing, including the header — the header is what names the "
            "sequence in the workspace.\n\n"
            "It's synthetic, by the way. It is not a real gene, so there is nothing to look up "
            "and no answer to copy."
        ),
        cyto_emotion="pointing",
        target_widget_names=[BTN_PASTE, BTN_IMPORT],
        allow_interaction=True,
        allow_scroll=True,
        next_step_id="pd_load_example1",
    ),
    VerificationStep(
        id="pd_load_example1",
        text=(
            "👉 Press **📋 Paste Sequence**, paste the block above, and accept it. (Your own "
            "sequence works too if you'd rather — anything over 100 bases.)"
        ),
        cyto_emotion="pointing",
        target_widget_names=[BTN_PASTE, BTN_IMPORT],
        validator=PlasmidLoaded(),
        allow_interaction=True,
        hide_next_button=True,
        stuck_hint_text="Both buttons are in the toolbar, just above the construct area.",
        stuck_hint_after_ms=30000,
        next_step_id="pd_import_notice",
    ),
    InfoStep(
        id="pd_import_notice",
        text=(
            "Loaded. Before anything else, read the line under the toolbar.\n\n"
            "It lists **every change the app made to your text**: letters uppercased, spaces "
            "and line numbers stripped, `U` swapped for `T`. If the notice is hidden, nothing "
            "needed changing.\n\n"
            "Why make a fuss? Because `U` means you pasted **RNA**. The app can convert it, "
            "but the thermodynamic parameters it is about to use are for DNA pairing, and RNA "
            "behaves differently. A silent conversion there would be a wrong number with no "
            "warning attached."
        ),
        cyto_emotion="talking",
        target_widget_names=[IMPORT_NOTICE, SEQUENCE_VIEWER],
        next_step_id="pd_open_dialog",
    ),
    InteractionStep(
        id="pd_open_dialog",
        text="👉 Open **🧬 Design Primers** in the toolbar.",
        cyto_emotion="pointing",
        target_widget_names=[BTN_PRIMER],
        target_widget_name=BTN_PRIMER,
        event_trigger="clicked",
        allow_interaction=True,
        next_step_id="pd_dialog_is_open",
    ),
    VerificationStep(
        id="pd_dialog_is_open",
        text="Give it a moment to come up.",
        cyto_emotion="idle",
        validator=PrimerDialogOpen(),
        hide_next_button=True,
        allow_interaction=True,
        target_widget_names=[BTN_PRIMER],
        resume_step_id="pd_open_dialog",
        next_step_id="pd_region_choice",
    ),
    InfoStep(
        id="pd_region_choice",
        text=(
            "**Amplify** is the first decision, and it is entirely yours.\n\n"
            "A GenBank record brings named features with it, and they appear here by name. A "
            "FASTA record carries no annotations, so you get *Whole target sequence* plus the "
            "coordinate boxes.\n\n"
            "The app will design primers for whatever region you name. It has no way of "
            "knowing which region you *meant*, and it will not tell you that you picked the "
            "wrong gene."
        ),
        cyto_emotion="talking",
        target_widget_names=[FEATURE_COMBO, COORDS_ROW],
        allow_interaction=True,
        next_step_id="pd_coordinates_convention",
    ),
    InfoStep(
        id="pd_coordinates_convention",
        text=(
            "One convention worth knowing before you type numbers in: coordinates in this "
            "module are **0-based and half-open**. A region written `0–984` means "
            "`sequence[0:984]` — it starts at the first base and is 984 bases long.\n\n"
            "Every surface uses that same definition, deliberately: product length used to be "
            "computed in two places that disagreed, so a tailed design showed 984 bp on one "
            "tab and 996 bp on the next for the same pair. There is now one function, and an "
            "inverted or empty range is refused rather than quietly treated as 'the whole "
            "thing'."
        ),
        cyto_emotion="idle",
        target_widget_names=[COORDS_ROW],
        allow_interaction=True,
        next_step_id="pd_length_window",
    ),
    # ══ PHASE 2: Length ══════════════════════════════════════════════════════
    InfoStep(
        id="pd_length_window",
        text=(
            "**Lesson 1: how long should a primer be?**\n\n"
            "Short primers bind weakly and in too many places. Long ones bind strongly but "
            "cost more, take longer to synthesise, and are likelier to fold up on themselves.\n\n"
            "The standard answer is **18 to 30 bases**, and that is what this module searches "
            "(`min_length` and `max_length` in the rubric). Here is the honest status of that "
            "range: it is **convention** — long-standing community practice, not a measured "
            "result. The app labels it that way wherever it shows it, and no citation is "
            "offered for it, because none would be truthful."
        ),
        cyto_emotion="talking",
        next_step_id="pd_search_space",
    ),
    InfoStep(
        id="pd_search_space",
        text=(
            "**Behind the scenes.** The app doesn't pick one length — it builds *every* "
            "candidate and ranks them.\n\n"
            "For each end of your region it tries every length from 18 to 30, **and** slides "
            "the start position inward by up to 12 bases (`max_offset`). That's 13 lengths × 13 "
            "offsets = 169 possible forward primers, and the same for reverse.\n\n"
            "Sliding matters: if the exact end of your region has a terrible base composition, "
            "a fixed-end design has no way out. The earlier version of this code pinned the "
            "primers to the ends, and a bad start codon was simply unfixable."
        ),
        cyto_emotion="talking",
        next_step_id="pd_pairing_cost",
    ),
    InfoStep(
        id="pd_pairing_cost",
        text=(
            "There is a catch, and the code says so in a comment rather than hiding it.\n\n"
            "Checking 169 forwards against 169 reverses is 28,561 pairs, each needing its own "
            "structure calculations: about **seven seconds**. So the app screens each primer "
            "alone first (fast), keeps the best 24 of each end, and only then pairs them.\n\n"
            "That is a **heuristic** — a shortcut that is usually right. A pair whose members "
            "are each mediocre but happen to work beautifully together can be missed. Knowing "
            "that is the difference between using a tool and trusting it."
        ),
        cyto_emotion="surprised",
        next_step_id="pd_q_length",
    ),
    QuestionStep(
        id="pd_q_length",
        text=(
            "You have a 24-base primer that binds well. Why not use a 40-base one and be "
            "really sure?"
        ),
        cyto_emotion="talking",
        choices=[
            AnswerChoice(
                text="Polymerase cannot extend a primer that long",
                feedback=(
                    "It can — length is no obstacle to the enzyme. The problems are elsewhere."
                ),
            ),
            AnswerChoice(
                text="It binds so strongly that it also tolerates mismatched sites, it is "
                "likelier to fold on itself, and it costs more to make",
                correct=True,
            ),
            AnswerChoice(
                text="Longer primers always have the wrong GC content",
                feedback=(
                    "GC content is independent of length — a 40-base primer can sit anywhere "
                    "in the window. Length causes different problems."
                ),
            ),
        ],
        explanation=(
            "Specificity is the interesting one. Binding is a competition, and a primer with "
            "huge binding energy can out-compete the mismatches that should have stopped it "
            "from sticking somewhere wrong. More grip is not more precision.\n\n"
            "You will see the same shape of argument again with GC content, where the cap at "
            "the top of the window exists for exactly this reason."
        ),
        next_step_id="pd_tm_intro",
    ),
    # ══ PHASE 3: Melting temperature, properly ═══════════════════════════════
    InfoStep(
        id="pd_tm_intro",
        text=(
            "**Lesson 2: melting temperature.** This is the number everything else in primer "
            "design orbits, and it is worth getting exactly right.\n\n"
            "**Tm is the temperature at which half of your primer molecules are stuck to the "
            "template and half are floating free.** Not the temperature where it 'melts' like "
            "ice — a 50/50 split, in a tube full of billions of molecules."
        ),
        cyto_emotion="talking",
        next_step_id="pd_tm_tug_of_war",
    ),
    InfoStep(
        id="pd_tm_tug_of_war",
        text=(
            "Why is there a split at all? A tug of war.\n\n"
            "**Pulling together:** hydrogen bonds between paired bases (two between A and T, "
            "three between G and C) and **base stacking** — the flat rings of neighbouring "
            "bases lying against each other inside the helix, held by weak attractions. "
            "Together these release energy when the duplex forms.\n\n"
            "**Pulling apart:** heat, and freedom. Two loose strands can wander in far more "
            "arrangements than one tidy helix can, and nature is biased towards more "
            "arrangements. Raise the temperature and that bias wins.\n\n"
            "Tm is where the two sides are level."
        ),
        cyto_emotion="talking",
        next_step_id="pd_q_tm_drivers",
    ),
    QuestionStep(
        id="pd_q_tm_drivers",
        text="Which of these actually set a primer's Tm?\n\nSelect all that apply.",
        cyto_emotion="talking",
        multi_select=True,
        choices=[
            AnswerChoice(text="How many G·C pairs it has", correct=True),
            AnswerChoice(text="Which bases sit next to which, along the sequence", correct=True),
            AnswerChoice(text="How long it is", correct=True),
            AnswerChoice(text="How much salt is in the tube", correct=True),
            AnswerChoice(
                text="How fast the thermal cycler heats up",
                feedback=(
                    "Ramp rate changes how quickly the reaction reaches a temperature, not "
                    "where the 50/50 point sits. Tm is a property of the molecules and the "
                    "solution."
                ),
            ),
        ],
        explanation=(
            "All four of the first ones, and the second is the one people miss. Counting G·C "
            "pairs gets you close, but the same bases in a different order give a different "
            "Tm, because stacking energy depends on **which pair sits next to which**.\n\n"
            "Salt belongs on the list too: DNA's backbone is negatively charged, so the two "
            "strands repel each other. Positive ions in the solution screen that repulsion and "
            "raise the Tm. Which is why a Tm is meaningless without stating the conditions — "
            "and why this app states them."
        ),
        reveal_after_attempts=2,
        next_step_id="pd_tm_in_the_code",
    ),
    InfoStep(
        id="pd_tm_in_the_code",
        text=(
            "**Behind the scenes — exactly what this module computes.**\n\n"
            "It is a **nearest-neighbour** calculation: walk the primer base pair by base pair, "
            "look up the energy of each neighbouring pair of pairs in a published table, and "
            "add them up. The table is **Allawi & SantaLucia (1997)**, used through Biopython's "
            "`Tm_NN` with the `DNA_NN3` parameter set.\n\n"
            "The assumed conditions, which you can read in `calculate_tm`:\n"
            "• 50 mM sodium • 1.5 mM magnesium • 250 nM of each primer\n"
            "• salt correction of Owczarzy et al. (2008)\n\n"
            "Change any of those in your real reaction and the true Tm moves. The app does not "
            "ask you for them — a limitation, stated here rather than discovered later."
        ),
        cyto_emotion="talking",
        next_step_id="pd_tm_prediction_payoff",
    ),
    InfoStep(
        id="pd_tm_prediction_payoff",
        text=(
            "Back to that guess of yours, by the way. You said: **{answer:hard_part_guess}**.\n\n"
            "Finding a matching stretch is the easy part — the app found 169 of them at each "
            "end before you pressed anything. The hard parts are the other two you were "
            "offered: getting both primers to work at **one** temperature, and stopping them "
            "sticking to things they shouldn't, including each other. Those are the next "
            "several lessons."
        ),
        cyto_emotion="happy",
        next_step_id="pd_tm_math",
    ),
    InfoStep(
        id="pd_tm_math",
        text=(
            "**The maths, without calculus.** Two quantities per neighbouring pair, from that "
            "published table:\n\n"
            "• **ΔH** (enthalpy) — energy released as the bonds and stacking form. Negative.\n"
            "• **ΔS** (entropy) — the freedom lost by tidying two strands into one helix. "
            "Also negative.\n\n"
            "Combine them at a temperature *T* in kelvin:\n\n"
            "**ΔG = ΔH − T × ΔS**\n\n"
            "ΔG is the net 'is this worth it' number. Negative means the duplex forms. Because "
            "ΔS is negative, the −T × ΔS term is positive and grows with temperature: heat it "
            "enough and ΔG turns positive, and the strands come apart. **Tm is the temperature "
            "where ΔG crosses zero** (adjusted for how concentrated the primer is, since two "
            "molecules have to find each other first)."
        ),
        cyto_emotion="talking",
        next_step_id="pd_q_tm_math",
    ),
    QuestionStep(
        id="pd_q_tm_math",
        text=(
            "In `ΔG = ΔH − T × ΔS`, with both ΔH and ΔS negative — what does raising the "
            "temperature do to ΔG?"
        ),
        cyto_emotion="talking",
        choices=[
            AnswerChoice(
                text="Makes it more negative, so binding gets stronger",
                feedback=(
                    "Check the signs: ΔS is negative, so −T × ΔS is *positive*, and multiplying "
                    "it by a bigger T pushes ΔG upward, not downward."
                ),
            ),
            AnswerChoice(
                text="Makes it less negative, and past some temperature it turns positive — "
                "which is where the duplex falls apart",
                correct=True,
            ),
            AnswerChoice(
                text="Nothing — ΔG is a constant of the sequence",
                feedback=(
                    "ΔH and ΔS are roughly constants of the sequence. ΔG is not: T appears in "
                    "it explicitly, which is the entire reason a melting temperature exists."
                ),
            ),
        ],
        explanation=(
            "That sign argument is the whole of DNA melting in one line, and it is why the "
            "app reports structure energies as **ΔG at 37 °C** (written ΔG°37): a free energy "
            "without a temperature attached does not mean anything."
        ),
        next_step_id="pd_target_tm",
    ),
    InfoStep(
        id="pd_target_tm",
        text=(
            "**Target Tm** is the one Tm-related number you actually type in. It defaults to "
            "**60 °C**, and the app ranks candidates partly by how close their Tm lands to it.\n\n"
            "60 is a convention, not a law. The number you should put here comes from the "
            "annealing temperature your polymerase and protocol use — a common rule of thumb is "
            "to anneal a few degrees below the primers' Tm.\n\n"
            "Note the division of labour, because it repeats all course: **the app computes "
            "each candidate's Tm; you decide which Tm you want.**"
        ),
        cyto_emotion="talking",
        target_widget_names=[TM_SPIN],
        allow_interaction=True,
        next_step_id="pd_move_target_tm",
    ),
    VerificationStep(
        id="pd_move_target_tm",
        text=(
            "👉 Nudge **Target Tm** off 60 — any value. I want you to feel that it's an input "
            "you own, not a constant."
        ),
        cyto_emotion="pointing",
        target_widget_names=[TM_SPIN],
        validator=TargetTmMovedOff(),
        allow_interaction=True,
        hide_next_button=True,
        stuck_hint_text="The arrows at the right of the Target Tm box, or type over the number.",
        stuck_hint_after_ms=25000,
        resume_step_id="pd_open_dialog",
        next_step_id="pd_reset_target_tm",
    ),
    InfoStep(
        id="pd_reset_target_tm",
        text=(
            "Good. 👉 Now put it **back to 60**, so the numbers you see from here match the "
            "ones I'll quote.\n\n"
            "One thing to notice while you're there: the rubric has **no check on absolute "
            "Tm**. Nothing fails a primer for being at 71 °C. Target Tm only *ranks*. You'll "
            "see a pair pass every check at 71 °C in a few minutes, and it will be correct "
            "about that — passing the rubric is not the same as suiting your protocol."
        ),
        cyto_emotion="talking",
        target_widget_names=[TM_SPIN],
        allow_interaction=True,
        next_step_id="pd_coverage_toggle",
    ),
    InfoStep(
        id="pd_coverage_toggle",
        text=(
            "One more control before we run anything: **Coverage**, off by default.\n\n"
            "Left off, the app may slide the primers inward — remember the offset window — and "
            "the product then misses a few bases at each end of the region you asked for. For "
            "amplifying 'somewhere around here', that's free improvement.\n\n"
            "Switch it on and the search keeps only pairs that span the **whole** region. "
            "Do that when the ends matter: a start codon, the edges of a coding sequence, an "
            "assembly overlap. Trimming three bases off an ORF is the kind of thing you find "
            "out about at the sequencing stage."
        ),
        cyto_emotion="idle",
        target_widget_names=[COVERAGE_TOGGLE],
        allow_interaction=True,
        next_step_id="pd_run_design_ex1",
    ),
    VerificationStep(
        id="pd_run_design_ex1",
        text="👉 Leave Coverage off for now and press **Design Primers**.",
        cyto_emotion="pointing",
        target_widget_names=[BTN_RUN_DESIGN],
        validator=CandidatesRanked(),
        allow_interaction=True,
        hide_next_button=True,
        stuck_hint_text="If it refuses, the red caption under the form says why.",
        stuck_hint_after_ms=20000,
        resume_step_id="pd_open_dialog",
        next_step_id="pd_read_the_table",
    ),
    InfoStep(
        id="pd_read_the_table",
        text=(
            "Ranked candidates, best first. Each **row is a pair**, and the columns are:\n\n"
            "• **Forward / Reverse** — the two sequences you would order.\n"
            "• **Fwd Tm / Rev Tm** — each primer's melting temperature, in °C.\n"
            "• **Fwd GC% / Rev GC%** — how much of each primer is G or C.\n"
            "• **Product** — how many base pairs lie between the two primers, tails included.\n"
            "• **Score** and **Verdict** — the app's summary of the rubric. We'll take those "
            "apart properly later, because they are the easiest thing here to misread."
        ),
        cyto_emotion="talking",
        target_widget_names=[CANDIDATE_TABLE],
        allow_interaction=True,
        next_step_id="pd_answer_key_ex1",
    ),
    InfoStep(
        id="pd_answer_key_ex1",
        text=(
            "Here's what the top row should be, so you can check your own screen against mine:\n\n"
            "• Forward `TACGGACGGCACTTGCTT` — Tm **63.50 °C**, GC **55.6%**\n"
            "• Reverse `ATTCAAGCACACGGCTCA` — Tm **61.24 °C**, GC **50.0%**\n"
            "• Product **182 bp**, from base 11 to base 193 of the 200 — so it trimmed 11 off "
            "the front and 7 off the back, exactly as Coverage-off allows\n"
            "• Score **1.00**, verdict **pass**: all fourteen checks passed.\n\n"
            "If yours differs, you either pasted something else or changed Target Tm. Both are "
            "fine — the lessons still work, the numbers just won't match mine."
        ),
        cyto_emotion="happy",
        target_widget_names=[CANDIDATE_TABLE],
        allow_interaction=True,
        next_step_id="pd_select_row_ex1",
    ),
    VerificationStep(
        id="pd_select_row_ex1",
        text=(
            "👉 Click the **top row** to select that pair. Selecting is what fills in the panel "
            "below and the other two tabs."
        ),
        cyto_emotion="pointing",
        target_widget_names=[CANDIDATE_TABLE],
        validator=CandidateSelected(),
        allow_interaction=True,
        hide_next_button=True,
        next_step_id="pd_rubric_panel_tour",
    ),
    InfoStep(
        id="pd_rubric_panel_tour",
        text=(
            "This panel is the heart of the app, and the rest of the course is a walk down it.\n\n"
            "**Fourteen checks** for a pair: five on each primer alone (GC content, 3′ clamp, "
            "base runs, hairpin, self-dimer) and four on the two together (Tm match, "
            "cross-dimer, product size, uniqueness on the template).\n\n"
            "Each row carries its measured value, the threshold applied, a plain-language "
            "sentence, **and a provenance label** saying whether that threshold is a published "
            "value or this module's convention. Three states, not two: pass, fail, or "
            "**skipped** — a check that could not be run says so instead of quietly passing."
        ),
        cyto_emotion="talking",
        target_widget_names=[RUBRIC_PANEL],
        allow_interaction=True,
        allow_scroll=True,
        next_step_id="pd_gc_content",
    ),
]

# ══ PHASE 4: The composition checks, one at a time ═══════════════════════════
_steps += [
    InfoStep(
        id="pd_gc_content",
        text=(
            "**Lesson 3: GC content.** The fraction of a primer's bases that are G or C, as a "
            "percentage. The rubric wants **40–60%**.\n\n"
            "Why a floor: G·C pairs have three hydrogen bonds to A·T's two, and GC-rich "
            "stacking is stronger, so a primer with too few of them binds weakly and has a low "
            "Tm. Why a ceiling: a GC-rich primer binds *too* enthusiastically, including at "
            "sites it only partly matches, and GC-rich sequences fold on themselves more "
            "readily.\n\n"
            "Status of the 40–60 window: **convention.** Widely taught, widely used, and not "
            "an empirical finding. The app cites nothing for it and labels it as ours."
        ),
        cyto_emotion="talking",
        target_widget_names=[RUBRIC_PANEL],
        allow_interaction=True,
        allow_scroll=True,
        next_step_id="pd_gc_annealing_region",
    ),
    InfoStep(
        id="pd_gc_annealing_region",
        text=(
            "**Behind the scenes, and this one is a real bug that was fixed.**\n\n"
            "GC content is measured on the **annealing region** — the part of the oligo that "
            "actually pairs with the template — and *not* on the 5′ tail you may have added.\n\n"
            "The old code measured the whole oligo. A `GAATTC` tail is 50% GC, so it dragged "
            "every figure toward 50 and a primer could pass the 40–60% window **on the strength "
            "of its tail**, with an annealing region nowhere near the window. Tail composition "
            "is now reported as its own separate number.\n\n"
            "Same rule for Tm and the 3′ clamp: computed on what anneals."
        ),
        cyto_emotion="surprised",
        target_widget_names=[RUBRIC_PANEL],
        allow_interaction=True,
        next_step_id="pd_q_gc",
    ),
    QuestionStep(
        id="pd_q_gc",
        text=(
            "Your region is a start codon area and is genuinely AT-rich. Every candidate fails "
            "the 40% GC floor. What's the sensible move?"
        ),
        cyto_emotion="talking",
        choices=[
            AnswerChoice(
                text="Keep re-running until one passes",
                feedback=(
                    "The search is deterministic — same inputs, same 169 candidates, same "
                    "ranking. Re-running changes nothing at all."
                ),
            ),
            AnswerChoice(
                text="Slide or lengthen the window; if the whole region is AT-rich, accept a "
                "longer primer to get the Tm up, or a trimmed product, and write down why",
                correct=True,
            ),
            AnswerChoice(
                text="Add Gs and Cs to the primer so it meets the window",
                feedback=(
                    "Then it no longer matches the template, which is worse than a failed "
                    "check. Bases you invent in the annealing region are mismatches."
                ),
            ),
        ],
        explanation=(
            "That advice isn't mine — it is the app's. Every failing check carries a "
            "**remediation** sentence written next to the rule it is advice about, and this is "
            "the GC one almost word for word. A bare FAIL teaches nobody anything.\n\n"
            "Note the last clause: *write down why*. A design that breaks a convention on "
            "purpose is fine. One that breaks it unnoticed is not."
        ),
        next_step_id="pd_clamp",
    ),
    InfoStep(
        id="pd_clamp",
        text=(
            "**Lesson 4: the 3′ clamp.** Look at the last five bases of a primer. The rubric "
            "wants **one to three** of them to be G or C.\n\n"
            "The floor exists because the 3′ end is the end that gets extended, and you want "
            "it held firmly against the template while the enzyme works — G·C pairs do that "
            "better.\n\n"
            "The ceiling, which most tutorials skip, exists because a 3′ end that is all G and "
            "C is a sticky generic ending. Lots of places in a genome will accept it well "
            "enough to start a product you didn't want. **Grip at the 3′ end is good; "
            "indiscriminate grip is not.**"
        ),
        cyto_emotion="talking",
        target_widget_names=[RUBRIC_PANEL],
        allow_interaction=True,
        next_step_id="pd_q_clamp",
    ),
    QuestionStep(
        id="pd_q_clamp",
        text=(
            "The clamp check and the earlier result about 3′ mismatches both concern the 3′ "
            "end. Which of them is a **published experimental finding**?"
        ),
        cyto_emotion="talking",
        choices=[
            AnswerChoice(
                text="That a mismatch at the 3′ base stops a primer priming", correct=True
            ),
            AnswerChoice(
                text="That 1–3 of the last 5 bases should be G or C",
                feedback=(
                    "That is this module's convention: the window of 5, and the counts 1 and 3, "
                    "are choices. The app labels the check as ours for exactly that reason."
                ),
            ),
            AnswerChoice(
                text="Both, equally",
                feedback=(
                    "Not equally, and the difference is the point of this course. One is a "
                    "measured result about how polymerase behaves; the other is a threshold "
                    "somebody picked."
                ),
            ),
        ],
        explanation=(
            "Hold on to the distinction, because the app does. The clamp row is labelled **our "
            "convention**. The 3′ *window* rows are labelled **our threshold, published "
            "mechanism** — that a 3′-anchored duplex behaves differently is Newton et al. "
            "(1989); that the window is five bases wide is ours.\n\n"
            "When you write a methods section, that is the line between a sentence you may put "
            "a citation on and one you may not."
        ),
        next_step_id="pd_poly_run",
    ),
    InfoStep(
        id="pd_poly_run",
        text=(
            "**Lesson 5: runs of the same base.** The rubric allows at most **four** identical "
            "bases in a row — `AAAA` is tolerated, `AAAAA` is not.\n\n"
            "Two separate reasons:\n"
            "• **Synthesis.** Primers are built base by base in a machine; a long run makes "
            "slipping by one more likely, so some of what you receive is the wrong length.\n"
            "• **Copying.** On a repetitive stretch, a half-made strand can re-pair out of "
            "register, which is one route to insertions and deletions.\n\n"
            "Status: **convention**. A sensible one, with mechanisms behind it, but the number "
            "four is a choice."
        ),
        cyto_emotion="talking",
        target_widget_names=[RUBRIC_PANEL],
        allow_interaction=True,
        next_step_id="pd_tm_match",
    ),
    InfoStep(
        id="pd_tm_match",
        text=(
            "**Lesson 6: matching the pair.** The two primers must have Tm values within "
            "**5 °C** of each other.\n\n"
            "This is the one check that is about the reaction rather than a molecule. There is "
            "one annealing temperature in the tube, and both primers have to work at it. If "
            "one is at 68 °C and the other at 55 °C, then at any temperature you pick either "
            "the cool primer is barely binding — so you get almost no product — or you run "
            "cool enough for it and the hot primer now binds in the wrong places too.\n\n"
            "The fix is length, not composition: lengthen the cooler primer, or shorten the "
            "warmer one, until they meet."
        ),
        cyto_emotion="talking",
        target_widget_names=[RUBRIC_PANEL],
        allow_interaction=True,
        next_step_id="pd_q_tm_match",
    ),
    QuestionStep(
        id="pd_q_tm_match",
        text=(
            "Pair A: both primers 71 °C, 0.2 °C apart. Pair B: 60 °C and 60.5 °C. Your "
            "protocol anneals at 58 °C. Which pair passes the rubric, and which should you "
            "order?"
        ),
        cyto_emotion="talking",
        choices=[
            AnswerChoice(
                text="Both pass the rubric; order B, because its Tm suits the protocol you are "
                "actually running",
                correct=True,
            ),
            AnswerChoice(
                text="Only B passes — A is far too hot",
                feedback=(
                    "Nothing in the rubric caps absolute Tm. A is well matched, so it passes "
                    "the Tm-match check and can pass every other check too."
                ),
            ),
            AnswerChoice(
                text="Both pass; order A, because it is the better-matched pair",
                feedback=(
                    "A is better matched by 0.3 °C, which is noise. It is also 13 °C above "
                    "your annealing temperature, which is not."
                ),
            ),
        ],
        explanation=(
            "This is the rubric's blind spot, and now you can see it coming. Matching is "
            "checked; **suitability is not**. Target Tm is what encodes your protocol, and it "
            "only influences the ranking.\n\n"
            "The ranking does take it seriously, mind: candidates are sorted by rubric score "
            "first, then by how close the pair sits to your target Tm, then by coverage, then "
            "by how well matched they are. That order is deliberate — the annealing temperature "
            "of the reaction is set from the target, so proximity to it matters more than the "
            "last fraction of a degree of matching."
        ),
        next_step_id="pd_structure_intro",
    ),
]

# ══ PHASE 5: Secondary structure ═════════════════════════════════════════════
_steps += [
    InfoStep(
        id="pd_structure_intro",
        text=(
            "**Lesson 7: the things a primer can stick to that aren't the template.**\n\n"
            "Base pairing doesn't know what you intended. A primer can pair with:\n\n"
            "• **itself**, folding into a loop — a **hairpin**;\n"
            "• **another copy of itself** — a **self-dimer**;\n"
            "• **the other primer** — a **cross-dimer** (also called a heterodimer).\n\n"
            "All three compete with the reaction you want. A folded primer isn't available to "
            "bind the template, and a dimer whose 3′ end is paired gets *extended* — the "
            "polymerase copies primer instead of your gene, which is where those "
            "annoying little bands at the bottom of a gel come from."
        ),
        cyto_emotion="talking",
        next_step_id="pd_structure_dg",
    ),
    InfoStep(
        id="pd_structure_dg",
        text=(
            "These are scored in **ΔG°37, in kcal/mol** — the free energy of the most stable "
            "structure the app can find, at 37 °C.\n\n"
            "**More negative means more stable means more trouble.** 0.0 means nothing was "
            "found at all. So the thresholds are floors, and a value *below* the floor fails:\n\n"
            "• hairpin: must be above **−3.0**\n"
            "• self-dimer and cross-dimer: above **−6.0**\n"
            "• **anything reaching within 5 bases of a 3′ end: above −4.0** — stricter, "
            "because that is the end that primes.\n\n"
            "The ΔG comes from a published model. **Where the line is drawn on that scale is "
            "our convention**, and the app says so on each row."
        ),
        cyto_emotion="talking",
        target_widget_names=[RUBRIC_PANEL],
        allow_interaction=True,
        next_step_id="pd_q_dg_sign",
    ),
    QuestionStep(
        id="pd_q_dg_sign",
        text="Two primers. One reports a hairpin at −1.2 kcal/mol, the other at −8.4. Which is the problem?",
        cyto_emotion="talking",
        choices=[
            AnswerChoice(
                text="−1.2, because it is closer to zero",
                feedback=(
                    "Closer to zero means *less* stable. A structure at −1.2 kcal/mol barely "
                    "holds together at 37 °C, let alone at an annealing temperature."
                ),
            ),
            AnswerChoice(
                text="−8.4, because a more negative ΔG is a more stable structure", correct=True
            ),
            AnswerChoice(
                text="Neither — hairpins only matter above zero",
                feedback=(
                    "A positive ΔG would mean the structure does not form, which is why the app "
                    "reports 0.0 when it finds nothing. Negative values are the ones to read."
                ),
            ),
        ],
        explanation=(
            "−8.4 also fails the rubric (floor −3.0) while −1.2 passes comfortably. You will "
            "meet a real −9.6 in about ten minutes, on purpose."
        ),
        next_step_id="pd_hairpin_detail",
    ),
    InfoStep(
        id="pd_hairpin_detail",
        text=(
            "**How a hairpin is found.** The app tries every way the primer could fold: for "
            "each possible loop it grows a **stem** outward, base pair by base pair, as long as "
            "the bases keep pairing. It needs a stem of at least 3 pairs and a loop of at least "
            "3 unpaired bases, because a tighter loop cannot physically bend. The most stable "
            "fold it finds is the one reported.\n\n"
            "**An honesty note the app puts on screen.** Only the **stem** is costed — the "
            "label beside the value says `stem-only`. A complete hairpin energy needs loop "
            "terms this module does not have, and the loop always makes a structure *less* "
            "stable. So the reported figure can overstate a hairpin, never understate it. The "
            "error is on the cautious side, and it is declared rather than hidden."
        ),
        cyto_emotion="talking",
        target_widget_names=[RUBRIC_PANEL],
        allow_interaction=True,
        next_step_id="pd_q_hairpin",
    ),
    QuestionStep(
        id="pd_q_hairpin",
        text=(
            "Why does the app treat a hairpin that involves the primer's 3′ end more harshly "
            "than one in the middle?"
        ),
        cyto_emotion="talking",
        choices=[
            AnswerChoice(
                text="3′ hairpins are more stable than internal ones",
                feedback=(
                    "Stability depends on the stem's bases, not on where along the primer it "
                    "sits. The reason is about function, not energy."
                ),
            ),
            AnswerChoice(
                text="The 3′ end has to be free and correctly paired to the template for "
                "polymerase to extend it; if it is folded into a stem, it cannot be",
                correct=True,
            ),
            AnswerChoice(
                text="It isn't really harsher — the app just rounds differently",
                feedback=(
                    "It genuinely applies a different number: −4.0 instead of −3.0 or −6.0, "
                    "whenever the structure reaches within five bases of a 3′ end."
                ),
            ),
        ],
        explanation=(
            "Same reason as the 3′ mismatch question right at the start, and the same citation "
            "behind it. One published finding — the 3′ end is special — shows up in three "
            "separate places in this rubric."
        ),
        next_step_id="pd_dimer_detail",
    ),
    InfoStep(
        id="pd_dimer_detail",
        text=(
            "**How dimers are found.** The app slides one primer past the other — past a copy "
            "of itself, for a self-dimer — in every possible register, and at each offset it "
            "scores every run of consecutive matching bases. Most negative wins.\n\n"
            "The second strand is walked backwards, because that is how two strands actually "
            "lie: **antiparallel**, one 5′→3′ against the other 3′→5′.\n\n"
            "Dimers are costed completely, unlike hairpins: stacking along the paired run, the "
            "energy of starting a helix at all, and a small penalty at each end that happens to "
            "be an A·T pair, which is what the published model specifies."
        ),
        cyto_emotion="talking",
        target_widget_names=[RUBRIC_PANEL],
        allow_interaction=True,
        next_step_id="pd_q_dimer",
    ),
    QuestionStep(
        id="pd_q_dimer",
        text=(
            "Your forward and reverse primers' **3′ ends** are complementary to each other over "
            "6 bases. What goes wrong in the tube?"
        ),
        cyto_emotion="talking",
        choices=[
            AnswerChoice(
                text="Nothing much — 6 bases is too short to matter",
                feedback=(
                    "Length is not the issue; position is. Six paired bases at the two 3′ ends "
                    "is exactly the arrangement polymerase can work on."
                ),
            ),
            AnswerChoice(
                text="The two primers pair up and polymerase extends them into a short "
                "double-stranded product, consuming primer and giving a spurious band",
                correct=True,
            ),
            AnswerChoice(
                text="The primers neutralise each other and the reaction simply fails to start",
                feedback=(
                    "Worse than that: it does not sit there inert. Extended primer-dimer is a "
                    "product, and it competes for enzyme and nucleotides every cycle."
                ),
            ),
        ],
        explanation=(
            "A primer-dimer is a self-sustaining side reaction: once made, it's a perfect "
            "template for more of itself, and it's short, so it copies fast. The remediation "
            "the app gives is the right one — **re-pick one of the primers so their 3′ ends are "
            "not complementary.** Changing the annealing temperature will not save you."
        ),
        next_step_id="pd_ex3_intro",
    ),
]

# ══ PHASE 6: The hairpin trap (Example 3) ════════════════════════════════════
_steps += [
    InfoStep(
        id="pd_ex3_intro",
        text=(
            "Enough theory — let's break something on purpose.\n\n"
            "This template has a **hairpin planted at its very start**: bases 1–8 are "
            "`CTGCCGAG` and bases 13–20 are their exact reverse complement, with a 4-base loop "
            "between. The first 20 bases of this sequence can fold into a stem of 8 pairs.\n\n"
            + _fasta_block(HAIRPIN_TEMPLATE)
            + "\n\nSo: a primer that is allowed to start a few bases in will be fine. A primer "
            "**forced** to start at base 1 will carry the whole stem."
        ),
        cyto_emotion="pointing",
        target_widget_names=[BTN_PASTE],
        allow_interaction=True,
        allow_scroll=True,
        next_step_id="pd_ex3_close_dialog",
    ),
    InfoStep(
        id="pd_ex3_close_dialog",
        text=(
            "👉 **Close the primer dialog** (Esc, or the window's close button), then paste the "
            "template above the way you did the first one.\n\n"
            "Why close it: the dialog takes its copy of the sequence when it opens. Loading a "
            "new sequence underneath it would leave you designing against the old one — a "
            "mistake with no visible symptom, which is the worst kind."
        ),
        cyto_emotion="talking",
        target_widget_names=[BTN_PASTE, BTN_IMPORT],
        allow_interaction=True,
        next_step_id="pd_ex3_open_dialog",
    ),
    InteractionStep(
        id="pd_ex3_open_dialog",
        text="👉 Now reopen **🧬 Design Primers**.",
        cyto_emotion="pointing",
        target_widget_names=[BTN_PRIMER],
        target_widget_name=BTN_PRIMER,
        event_trigger="clicked",
        allow_interaction=True,
        next_step_id="pd_ex3_dialog_open",
    ),
    VerificationStep(
        id="pd_ex3_dialog_open",
        text="Waiting for the dialog.",
        cyto_emotion="idle",
        validator=PrimerDialogOpen(),
        target_widget_names=[BTN_PRIMER],
        allow_interaction=True,
        hide_next_button=True,
        resume_step_id="pd_ex3_open_dialog",
        next_step_id="pd_ex3_coverage_on",
    ),
    InfoStep(
        id="pd_ex3_coverage_on",
        text=(
            "👉 This time **switch Coverage on**. That forces the forward primer to start at "
            "base 1 — straight into the stem — which is exactly the situation a student cloning "
            "a whole ORF is in.\n\n"
            "Then press **Design Primers**."
        ),
        cyto_emotion="pointing",
        target_widget_names=[COVERAGE_TOGGLE, BTN_RUN_DESIGN],
        allow_interaction=True,
        next_step_id="pd_ex3_run",
    ),
    VerificationStep(
        id="pd_ex3_run",
        text="👉 Press **Design Primers** with Coverage on.",
        cyto_emotion="pointing",
        target_widget_names=[BTN_RUN_DESIGN],
        validator=CandidatesRanked(),
        allow_interaction=True,
        hide_next_button=True,
        stuck_hint_text=(
            "If it refuses outright, Coverage may be impossible for the length window — read "
            "the red caption."
        ),
        stuck_hint_after_ms=25000,
        resume_step_id="pd_ex3_open_dialog",
        next_step_id="pd_ex3_read_failure",
    ),
    InfoStep(
        id="pd_ex3_read_failure",
        text=(
            "Look at the top row and then at the panel. On my screen the best full-coverage "
            "pair is:\n\n"
            "• Forward `CTGCCGAGTTATCTCGGCAGT` — Tm **66.06 °C**, GC **57.1%**\n"
            "• Reverse `GATCACACTTGGCTCGAAGA` — Tm **61.31 °C**, GC **50.0%**\n"
            "• Score **0.86**, verdict **fail** — hairpin **and** self-dimer\n\n"
            "The forward primer's hairpin is **−9.60 kcal/mol** against a floor of −3.0: it "
            "fails by more than six. Note that the stem sits at this primer's **5′** end, so "
            "the ordinary cutoff applies rather than the stricter 3′ one — it is already so "
            "stable that the distinction does not save it. Its self-dimer is the same −9.60, "
            "which makes sense: a sequence that pairs with itself internally also pairs with a "
            "second copy of itself."
        ),
        cyto_emotion="surprised",
        target_widget_names=[CANDIDATE_TABLE, RUBRIC_PANEL],
        allow_interaction=True,
        allow_scroll=True,
        next_step_id="pd_q_ex3_fix",
    ),
    QuestionStep(
        id="pd_q_ex3_fix",
        text="Given that, what do you do?",
        cyto_emotion="talking",
        choices=[
            AnswerChoice(
                text="Order it anyway — a score of 0.86 is still high",
                feedback=(
                    "0.86 is twelve of fourteen checks. The two that failed are the two that "
                    "stop the primer being available to prime at all. A score is not a grade."
                ),
            ),
            AnswerChoice(
                text="Turn Coverage off, let the search slide past the stem, and accept that "
                "the product loses a few bases at the ends — or keep coverage and redesign the "
                "region's boundary",
                correct=True,
            ),
            AnswerChoice(
                text="Raise Target Tm so the hairpin melts",
                feedback=(
                    "Target Tm changes nothing about the hairpin: it only re-ranks candidates. "
                    "And in the reaction, the temperature that melts an 8-pair stem would also "
                    "stop your primer binding the template."
                ),
            ),
        ],
        explanation=(
            "👉 Try it: turn Coverage **off** and design again. The same template now gives "
            "`AGTTATCTCGGCAGTTCTCAT` / `TCACACTTGGCTCGAAGA`, at 60.01 °C and 59.88 °C, hairpin "
            "0.0, **score 1.00, pass** — because starting six bases in leaves half the stem "
            "behind.\n\n"
            "That contrast is the whole lesson of the Coverage toggle. It is not a quality "
            "setting; it is you telling the app that the ends of the region are not negotiable, "
            "and sometimes that costs you the clean design."
        ),
        next_step_id="pd_ex2_intro",
    ),
]

# ══ PHASE 7: The GC-rich template (Example 2) ════════════════════════════════
_steps += [
    InfoStep(
        id="pd_ex2_intro",
        text=(
            "Next failure mode, and this one you cannot design your way out of.\n\n"
            + _fasta_block(GC_RICH_TEMPLATE)
            + "\n\nThis template is **71.5% GC**. Not unusual — plenty of real promoters, "
            "first exons and *Streptomyces* genes look like this.\n\n"
            "👉 Close the dialog, paste it, reopen the dialog, Coverage **off**, and design."
        ),
        cyto_emotion="pointing",
        target_widget_names=[BTN_PASTE],
        allow_interaction=True,
        allow_scroll=True,
        next_step_id="pd_ex2_open_dialog",
    ),
    InteractionStep(
        id="pd_ex2_open_dialog",
        text="👉 Reopen **🧬 Design Primers** once the GC-rich template is loaded.",
        cyto_emotion="pointing",
        target_widget_names=[BTN_PRIMER],
        target_widget_name=BTN_PRIMER,
        event_trigger="clicked",
        allow_interaction=True,
        next_step_id="pd_ex2_run",
    ),
    VerificationStep(
        id="pd_ex2_run",
        text="👉 Press **Design Primers**.",
        cyto_emotion="pointing",
        target_widget_names=[BTN_RUN_DESIGN],
        validator=CandidatesRanked(),
        allow_interaction=True,
        hide_next_button=True,
        resume_step_id="pd_ex2_open_dialog",
        next_step_id="pd_ex2_read",
    ),
    InfoStep(
        id="pd_ex2_read",
        text=(
            "Best pair on my screen:\n\n"
            "• Forward `CGTTCGGTCGCTCTGTGG` — Tm **65.15 °C**, GC **66.7%**\n"
            "• Reverse `CTTCCGAGCGGCGTCCAT` — Tm **67.12 °C**, GC **66.7%**\n"
            "• Score **0.86**, verdict **fail**, and the failures are `gc_content` on *both* "
            "primers\n\n"
            "Every single candidate fails the same way. Scroll the table — there is no row "
            "that passes. **The template is the problem, not your design.** Of the 169 windows "
            "the search may use at each end, every one is at least 60% GC, so the best any "
            "candidate can do is sit on the rubric's ceiling. The app searched them all and "
            "reported honestly; it did not quietly relax the threshold to find you a winner."
        ),
        cyto_emotion="talking",
        target_widget_names=[CANDIDATE_TABLE, RUBRIC_PANEL],
        allow_interaction=True,
        allow_scroll=True,
        next_step_id="pd_q_ex2",
    ),
    QuestionStep(
        id="pd_q_ex2",
        text=(
            "Both primers are ~67% GC and ~66 °C, and the rubric fails them. Are these primers "
            "unusable?"
        ),
        cyto_emotion="talking",
        choices=[
            AnswerChoice(
                text="Yes — a failed check means a primer that will not work",
                feedback=(
                    "A rubric is a set of thresholds someone chose. These two are well matched "
                    "to each other, have sensible clamps and no dimers; what they fail is a "
                    "convention about composition."
                ),
            ),
            AnswerChoice(
                text="No — they break a convention that this template cannot satisfy, so you "
                "run them with a protocol suited to GC-rich DNA and record the deviation",
                correct=True,
            ),
            AnswerChoice(
                text="No — the GC check is wrong and should be ignored",
                feedback=(
                    "It isn't wrong, and ignoring a check wholesale is how the useful ones get "
                    "ignored too. It is reporting something true: these primers are GC-rich, "
                    "with the risks that carries."
                ),
            ),
        ],
        explanation=(
            "This is why the rubric is a **file you can replace**, not code. A department "
            "working on GC-rich organisms can ship thresholds that suit them, and every Score "
            "in the table changes with no new biology involved.\n\n"
            "What you must not do is let a convention you cannot meet stop you thinking. You "
            "note it, you adjust the protocol, and you say so in the write-up."
        ),
        next_step_id="pd_ex2_lab_reality",
    ),
    InfoStep(
        id="pd_ex2_lab_reality",
        text=(
            "**In the lab you'd also…** — and none of this is in the app, so treat it as "
            "reading, not as something to click.\n\n"
            "For a GC-rich template people typically: raise the denaturation temperature or "
            "lengthen that step; add **DMSO** (~3–5%) or **betaine**, which make the duplex "
            "easier to open; use a polymerase and buffer sold for GC-rich work; and raise the "
            "annealing temperature to match the hot primers rather than fighting them.\n\n"
            "This module models none of those. It has no additive, no cycling programme, no "
            "polymerase choice. **A tool that cannot see a variable cannot warn you about it** — "
            "which is a fair description of most of what this course is teaching you to notice."
        ),
        cyto_emotion="idle",
        next_step_id="pd_ex4_intro",
    ),
]

# ══ PHASE 8: Specificity (Example 4) ═════════════════════════════════════════
_steps += [
    InfoStep(
        id="pd_ex4_intro",
        text=(
            "Last of the broken templates, and this one fails for a reason that has nothing to "
            "do with energy.\n\n"
            + _fasta_block(AT_REPEAT_TEMPLATE)
            + "\n\nIt is **31% GC**, it is full of `TATATA`-style repeats, and — the important "
            "part — **its first 24 bases appear a second time**, at position 111.\n\n"
            "👉 Close the dialog, paste it, reopen, switch Coverage **on**, and design."
        ),
        cyto_emotion="pointing",
        target_widget_names=[BTN_PASTE],
        allow_interaction=True,
        allow_scroll=True,
        next_step_id="pd_ex4_open_dialog",
    ),
    InteractionStep(
        id="pd_ex4_open_dialog",
        text="👉 Reopen **🧬 Design Primers** once the AT-rich template is loaded.",
        cyto_emotion="pointing",
        target_widget_names=[BTN_PRIMER],
        target_widget_name=BTN_PRIMER,
        event_trigger="clicked",
        allow_interaction=True,
        next_step_id="pd_ex4_run",
    ),
    VerificationStep(
        id="pd_ex4_run",
        text="👉 Coverage on, then **Design Primers**.",
        cyto_emotion="pointing",
        target_widget_names=[COVERAGE_TOGGLE, BTN_RUN_DESIGN],
        validator=CandidatesRanked(),
        allow_interaction=True,
        hide_next_button=True,
        resume_step_id="pd_ex4_open_dialog",
        next_step_id="pd_ex4_read",
    ),
    InfoStep(
        id="pd_ex4_read",
        text=(
            "Top row, on my screen:\n\n"
            "• Forward `AGACCGACTTCTCTCACAC` — Tm **60.14 °C**\n"
            "• Reverse `ACTTTCACAATAAATCGATCAAAACTTC` — Tm **59.77 °C**\n"
            "• Score **0.86**, verdict **fail**: `gc_content` and — the new one — "
            "**`template_uniqueness`**\n\n"
            "That row reads *Forward binds 2× and reverse binds 1× on the template (exactly 1 "
            "site per primer)*. The forward primer sits inside the duplicated stretch, so it "
            "has two places to start. In a real reaction that means **two products**, one of "
            "them unwanted, and a gel with a band you cannot explain."
        ),
        cyto_emotion="surprised",
        target_widget_names=[CANDIDATE_TABLE, RUBRIC_PANEL],
        allow_interaction=True,
        allow_scroll=True,
        next_step_id="pd_uniqueness_behind",
    ),
    InfoStep(
        id="pd_uniqueness_behind",
        text=(
            "**Behind the scenes, and the limits are important here.**\n\n"
            "The check counts occurrences of the annealing sequence on **both strands** of the "
            "template — it builds the reverse complement and searches for that too, which is "
            "why a reverse primer is handled correctly. Overlapping matches count separately, "
            "and a palindromic primer is counted once rather than twice.\n\n"
            "But: it counts **exact matches only**, and only within **the sequence you loaded**. "
            "Real mispriming happens at sites that match *partly*, anywhere in the genome. So "
            "this check catches an obvious repeat inside your own construct and nothing else. "
            "It is a sanity check, not a specificity search."
        ),
        cyto_emotion="talking",
        target_widget_names=[RUBRIC_PANEL],
        allow_interaction=True,
        next_step_id="pd_q_ex4",
    ),
    QuestionStep(
        id="pd_q_ex4",
        text=(
            "Your primers pass `template_uniqueness` against your 3 kb plasmid. Does that mean "
            "they are specific?"
        ),
        cyto_emotion="talking",
        choices=[
            AnswerChoice(
                text="Yes — one site per primer is the definition of specific",
                feedback=(
                    "One site in *the sequence you loaded*. If your reaction contains genomic "
                    "DNA, the check never looked at it."
                ),
            ),
            AnswerChoice(
                text="No — it means they are unique within that plasmid; specificity against "
                "whatever else is in the tube has not been tested here",
                correct=True,
            ),
            AnswerChoice(
                text="No, and the check is therefore useless",
                feedback=(
                    "Too far. It catches the repeat you just saw, which is a real and common "
                    "error — especially in constructs built from repeated parts."
                ),
            ),
        ],
        explanation=(
            "For a genomic template this is the step you do elsewhere: a BLAST of each primer "
            "against the organism, or a dedicated specificity tool. This module's off-target "
            "search covers loaded sequences only; there is no genome FASTA loading, and the "
            "module's own release notes list that as a known limitation rather than implying "
            "otherwise.\n\n"
            "In the methods section, that distinction is the difference between *primers were "
            "unique within the construct* and *primers were checked for specificity*."
        ),
        next_step_id="pd_tails_lesson",
    ),
]

# ══ PHASE 9: Tails, and what the rubric cannot see ═══════════════════════════
_steps += [
    InfoStep(
        id="pd_tails_lesson",
        text=(
            "**Lesson 8: 5′ tails — how a primer adds sequence that was never there.**\n\n"
            "A **tail** is extra bases on a primer's 5′ end that deliberately do **not** match "
            "the template. In the first cycle they just dangle. But the primer gets copied, so "
            "from the second cycle on every molecule carries them.\n\n"
            "Add `GAATTC` and your product now has an **EcoRI** site it never had. Cut it with "
            "EcoRI and you have a sticky end that drops into an EcoRI-cut vector. That is "
            "cloning by PCR, and it is the single most useful trick on this screen."
        ),
        cyto_emotion="talking",
        target_widget_names=[FWD_TAIL, REV_TAIL],
        allow_interaction=True,
        next_step_id="pd_tail_tm_trap",
    ),
    InfoStep(
        id="pd_tail_tm_trap",
        text=(
            "⚠️ **The trap that catches people every term.**\n\n"
            "**Tm and GC% in that table are for the annealing region only.** The tail is "
            "excluded, because it does not anneal in the first cycle. So the oligo you order "
            "is longer than the thermodynamics shown, and the caption under the table says "
            "exactly that.\n\n"
            "But structures are judged on the **whole oligo**, tail included — because a tail "
            "folds and dimerises perfectly well even though it isn't annealing. Two different "
            "rules for two different questions, each one right for its question."
        ),
        cyto_emotion="surprised",
        target_widget_names=[CANDIDATE_TABLE],
        allow_interaction=True,
        next_step_id="pd_q_tail",
    ),
    QuestionStep(
        id="pd_q_tail",
        text=(
            "You add a 6-base EcoRI tail to a 20-base primer whose table Tm is 60 °C. What is "
            "the Tm of the 26-base oligo that arrives in the post?"
        ),
        cyto_emotion="talking",
        choices=[
            AnswerChoice(
                text="60 °C — that's what the app said",
                feedback=(
                    "The app said 60 °C for the 20 bases that anneal. It never claimed a figure "
                    "for the full oligo, and the caption under the table says so."
                ),
            ),
            AnswerChoice(
                text="Higher than 60 °C once the tail is also paired, which happens from the "
                "second cycle onward — and the app does not report that number",
                correct=True,
            ),
            AnswerChoice(
                text="Lower, because the tail is mismatched and destabilises it",
                feedback=(
                    "In cycle one the tail is unpaired, which is not the same as mismatched: it "
                    "hangs free and costs little. After cycle one it is matched to the copies "
                    "made from it."
                ),
            ),
        ],
        explanation=(
            "In practice people set the annealing temperature from the first-cycle Tm — the "
            "number the app gives — because cycle one is the one that has to work against the "
            "original template. It's the right number to show. Just don't read it as the Tm of "
            "the molecule in the tube."
        ),
        next_step_id="pd_score_lesson",
    ),
    InfoStep(
        id="pd_score_lesson",
        text=(
            "**Lesson 9: what Score actually is.** Now that you have seen fourteen checks, the "
            "definition will mean something.\n\n"
            "**Score = the fraction of *evaluated* checks that passed.** Nothing more. 12 of 14 "
            "is 0.86 — which is the number you saw on three failing designs today, one of which "
            "had a −9.6 kcal/mol hairpin on its 3′ end.\n\n"
            "Checks that could not be evaluated are **left out of the bottom of the fraction** "
            "rather than counted as failures, so a design is not punished for inputs you didn't "
            "supply. But the verdict then reads **incomplete**, never *pass* — a partial screen "
            "must not look like a clean one."
        ),
        cyto_emotion="talking",
        target_widget_names=[CANDIDATE_TABLE],
        allow_interaction=True,
        next_step_id="pd_q_score",
    ),
    QuestionStep(
        id="pd_q_score",
        text="Two pairs both score 0.93 — thirteen of fourteen. Are they equally good?",
        cyto_emotion="talking",
        choices=[
            AnswerChoice(
                text="Yes, by definition — the score is the measure",
                feedback=(
                    "The score weighs every check the same. A product-size miss and a "
                    "3′ cross-dimer are not the same kind of problem, and the score cannot "
                    "tell you which you have."
                ),
            ),
            AnswerChoice(
                text="No — you have to read *which* check failed, because the checks are not "
                "equally serious",
                correct=True,
            ),
            AnswerChoice(
                text="No — the one with the higher Tm is better",
                feedback=(
                    "Nothing in the question says which Tm suits your protocol, and 'higher' "
                    "is not a quality on its own."
                ),
            ),
        ],
        explanation=(
            "A pair failing `product_size` because your product is 90 bp and the rubric wants "
            "100 is a paperwork problem — change the rubric, or move the primers. A pair failing "
            "`hetero_dimer` at a 3′ end will waste your afternoon.\n\n"
            "**Score ranks; the panel explains.** Use the score to sort the table, then read "
            "the panel for the row you're about to order."
        ),
        next_step_id="pd_capstone_intro",
    ),
]

# ══ PHASE 10: Capstone — a real fragment, a real trap ════════════════════════
_steps += [
    InfoStep(
        id="pd_capstone_intro",
        text=(
            "**Capstone.** Everything so far has been synthetic. This is real:\n\n"
            + _fasta_block(LACZ_ALPHA)
            + "\n\nIt is the **lacZ-α fragment of pUC19** — bases 146 to 469 of GenBank "
            "`L09137.2`, read on the complementary strand. pUC19 is the plasmid behind blue/"
            "white colony screening, and this fragment is the bit that gets disrupted when your "
            "insert goes in. The **multiple cloning site** sits inside it.\n\n"
            "324 bases, 55.2% GC, and a clean reading frame: `ATG` at the start, a stop at the "
            "end, 107 codons between."
        ),
        cyto_emotion="talking",
        target_widget_names=[BTN_PASTE],
        allow_interaction=True,
        allow_scroll=True,
        next_step_id="pd_capstone_brief",
    ),
    InfoStep(
        id="pd_capstone_brief",
        text=(
            "**Your brief:** amplify this whole fragment so that it can be cloned into a vector "
            "cut with **EcoRI and HindIII**. So you need:\n\n"
            "• the **whole** fragment, start codon included → Coverage **on**\n"
            f"• `{CAPSTONE_FWD_TAIL}` (EcoRI) as the **forward** 5′ tail\n"
            f"• `{CAPSTONE_REV_TAIL}` (HindIII) as the **reverse** 5′ tail\n"
            "• Target Tm 60 °C\n\n"
            "👉 Close the dialog, paste the fragment, and reopen the dialog."
        ),
        cyto_emotion="pointing",
        target_widget_names=[BTN_PASTE, BTN_IMPORT],
        allow_interaction=True,
        next_step_id="pd_capstone_open_dialog",
    ),
    InteractionStep(
        id="pd_capstone_open_dialog",
        text="👉 Reopen **🧬 Design Primers** with the lacZ-α fragment loaded.",
        cyto_emotion="pointing",
        target_widget_names=[BTN_PRIMER],
        target_widget_name=BTN_PRIMER,
        event_trigger="clicked",
        allow_interaction=True,
        next_step_id="pd_capstone_dialog_open",
    ),
    VerificationStep(
        id="pd_capstone_dialog_open",
        text="Waiting for the dialog.",
        cyto_emotion="idle",
        validator=PrimerDialogOpen(),
        target_widget_names=[BTN_PRIMER],
        allow_interaction=True,
        hide_next_button=True,
        resume_step_id="pd_capstone_open_dialog",
        next_step_id="pd_capstone_tails",
    ),
    VerificationStep(
        id="pd_capstone_tails",
        text=(
            f"👉 Type `{CAPSTONE_FWD_TAIL}` into **Forward 5′ tail** and `{CAPSTONE_REV_TAIL}` "
            "into **Reverse 5′ tail**. Watch the captions beside the boxes name each enzyme."
        ),
        cyto_emotion="pointing",
        target_widget_names=[FWD_TAIL, REV_TAIL],
        validator=BothTailsAdded(),
        allow_interaction=True,
        hide_next_button=True,
        stuck_hint_text="Both boxes, one site each — EcoRI forward, HindIII reverse.",
        stuck_hint_after_ms=25000,
        resume_step_id="pd_capstone_open_dialog",
        next_step_id="pd_capstone_internal_sites",
    ),
    InfoStep(
        id="pd_capstone_internal_sites",
        text=(
            "🛑 **Stop and read the warning under the tail boxes.** It says, in effect, that "
            "EcoRI and HindIII **also cut inside the region you are amplifying**.\n\n"
            "They do. The multiple cloning site of pUC19 is inside this fragment, and it "
            "contains one site each for EcoRI, HindIII, BamHI, SalI, PstI, SphI, XbaI, KpnI, "
            "SacI and SmaI. That is what a cloning site is *for*.\n\n"
            "**So this design is wrong, and no rubric check will say so.** Cut the product with "
            "EcoRI and HindIII and you will cut your insert in the middle as well as at its "
            "ends — you would ligate fragments of lacZ-α into the vector, not lacZ-α."
        ),
        cyto_emotion="surprised",
        target_widget_names=[FWD_TAIL, REV_TAIL],
        allow_interaction=True,
        allow_scroll=True,
        next_step_id="pd_q_capstone_enzyme",
    ),
    QuestionStep(
        id="pd_q_capstone_enzyme",
        text=(
            "The warning has told you the tails' enzymes cut inside the insert. Which response "
            "is right?"
        ),
        cyto_emotion="talking",
        choices=[
            AnswerChoice(
                text="Ignore it — the score is a pass, so the design is fine",
                feedback=(
                    "The rubric checks the primers, not your cloning plan. This is precisely "
                    "the case where a passing score and a doomed experiment coexist."
                ),
            ),
            AnswerChoice(
                text="Pick tail enzymes whose sites are absent from the insert, or use a method "
                "that needs no restriction sites at all",
                correct=True,
            ),
            AnswerChoice(
                text="Cut for a shorter time so the internal sites survive",
                feedback=(
                    "Partial digestion is a gamble, not a design. The same enzyme cuts the same "
                    "sequence wherever it finds it, and you would be selecting from a mixture "
                    "of wrong products."
                ),
            ),
        ],
        explanation=(
            "In practice: check the insert's restriction map **before** choosing tails — the "
            "app will tell you, as it just did — and pick enzymes that cut your vector but not "
            "your insert. Or sidestep the problem: **Gibson** and **Golden Gate** assembly use "
            "primer tails as overlaps rather than as restriction sites, so an internal site "
            "doesn't matter.\n\n"
            "This is the most important habit in the course. **The app checked the primers and "
            "warned about the sites. Nobody checked the plan but you.**"
        ),
        next_step_id="pd_capstone_run",
    ),
    VerificationStep(
        id="pd_capstone_run",
        text=(
            "👉 Keep the tails on anyway — we want to see the numbers — Coverage **on**, and "
            "press **Design Primers**."
        ),
        cyto_emotion="pointing",
        target_widget_names=[COVERAGE_TOGGLE, BTN_RUN_DESIGN],
        validator=CandidatesRanked(),
        allow_interaction=True,
        hide_next_button=True,
        resume_step_id="pd_capstone_open_dialog",
        next_step_id="pd_capstone_answer_key",
    ),
    InfoStep(
        id="pd_capstone_answer_key",
        text=(
            "**Answer key.** With Coverage on, both tails in place and Target Tm at 60, the top "
            "row should be:\n\n"
            "• Forward `GAATTCATGACCATGATTACGCCAAG` — Tm **59.42 °C**, GC **45.0%**\n"
            "• Reverse `AAGCTTCTATGCGGCATCAGAGCA` — Tm **61.44 °C**, GC **55.6%**\n"
            "• Product **336 bp** — the 324-base fragment plus 6 + 6 bases of tail\n"
            "• Score **1.00**, verdict **pass**\n\n"
            "Read the forward primer: `GAATTC` then `ATGACCATGATTACGCCAAG`. The tail, then the "
            "start codon, then the template. The Tm and GC shown are for the 20 annealing bases "
            "only — and the product length counts all 336, tails included. Both conventions, "
            "visible in one row."
        ),
        cyto_emotion="happy",
        target_widget_names=[CANDIDATE_TABLE],
        allow_interaction=True,
        allow_scroll=True,
        next_step_id="pd_capstone_select",
    ),
    VerificationStep(
        id="pd_capstone_select",
        text="👉 Select that row.",
        cyto_emotion="pointing",
        target_widget_names=[CANDIDATE_TABLE],
        validator=CandidateSelected(),
        allow_interaction=True,
        hide_next_button=True,
        next_step_id="pd_capstone_amplification",
    ),
    VerificationStep(
        id="pd_capstone_amplification",
        text="👉 Open the **Amplification** tab.",
        cyto_emotion="pointing",
        target_widget_names=[PRIMER_TABBAR],
        validator=ViewingDialogTab("amplification"),
        allow_interaction=True,
        hide_next_button=True,
        next_step_id="pd_capstone_product",
    ),
    InfoStep(
        id="pd_capstone_product",
        text=(
            "Your predicted product, drawn on the template.\n\n"
            "The two ends are the **primer footprints** — where each primer anneals. Between "
            "them is the interior, which neither primer covers and the polymerase copies. "
            "Product length is footprint to footprint, with the tails added on.\n\n"
            "If a template is **circular**, position 0 is a bookkeeping choice rather than a "
            "real end of the molecule, and a product can run straight through it — the track "
            "says *spans the origin* when it does. A plasmid has no beginning; your coordinate "
            "system does."
        ),
        cyto_emotion="talking",
        target_widget_names=[AMPLIFICATION_TRACK],
        allow_interaction=True,
        next_step_id="pd_capstone_methods",
    ),
    VerificationStep(
        id="pd_capstone_methods",
        text=(
            "👉 Open **Methods & References**. Everything you did was logged, and the app will "
            "write it up in the past tense with citations attached."
        ),
        cyto_emotion="pointing",
        target_widget_names=[BTN_METHODS],
        validator=MethodRecorded(
            "primer_design",
            action=(
                "I can't find a recorded primer design. Go back to **Candidates** and press "
                "**Design Primers** once more."
            ),
        ),
        allow_interaction=True,
        next_step_id="pd_methods_read",
    ),
    InfoStep(
        id="pd_methods_read",
        text=(
            "Read it, then look at which sentences carry a citation and which do not.\n\n"
            "The nearest-neighbour Tm calculation cites Allawi & SantaLucia (1997); the salt "
            "correction cites Owczarzy et al. (2008); the 3′ asymmetry cites Newton et al. "
            "(1989). The GC window, the clamp counts and the ΔG cutoffs cite **nothing**, on "
            "purpose.\n\n"
            "A missing citation there is not an oversight. It is the app declining to dress a "
            "convention up as a finding — which is a standard you can hold your own writing to."
        ),
        cyto_emotion="talking",
        allow_interaction=True,
        next_step_id="pd_q_methods",
    ),
    QuestionStep(
        id="pd_q_methods",
        text="You're writing this up. Which sentence is honest about where the numbers came from?",
        cyto_emotion="talking",
        choices=[
            AnswerChoice(
                text="Primers were validated against established design criteria (Allawi & "
                "SantaLucia, 1997).",
                feedback=(
                    "This hangs the GC and clamp *criteria* on a paper about nearest-neighbour "
                    "thermodynamics. That paper supports the Tm calculation and nothing else "
                    "here."
                ),
            ),
            AnswerChoice(
                text="Melting temperatures were computed with a nearest-neighbour model (Allawi "
                "& SantaLucia, 1997) at 50 mM Na⁺ and 1.5 mM Mg²⁺, and candidates were screened "
                "against conventional GC, 3′-clamp and secondary-structure criteria.",
                correct=True,
            ),
            AnswerChoice(
                text="Primer specificity was confirmed in silico.",
                feedback=(
                    "'Confirmed' overclaims badly. What happened was a count of exact matches "
                    "within one 324-base fragment — not a specificity analysis."
                ),
            ),
        ],
        explanation=(
            "The pattern to carry out of here: **cite the model, name the conditions, label the "
            "convention, and never call a prediction a measurement.**\n\n"
            "The app has been doing all four on screen the entire time. Now you know what it "
            "was telling you."
        ),
        next_step_id="pd_back_to_candidates",
    ),
]

# ══ PHASE 11: Independent exercise, reference material, graduation ═══════════
_steps += [
    VerificationStep(
        id="pd_back_to_candidates",
        text=(
            "👉 Back to the **Candidates** tab — there is one exercise left, and it needs the "
            "table."
        ),
        cyto_emotion="pointing",
        target_widget_names=[PRIMER_TABBAR],
        validator=ViewingDialogTab("candidates"),
        allow_interaction=True,
        hide_next_button=True,
        resume_step_id="pd_capstone_open_dialog",
        next_step_id="pd_exercise",
    ),
    InfoStep(
        id="pd_exercise",
        text=(
            "**On your own now.** No validator on this one — I'll give you the answer when "
            "you're ready.\n\n"
            "Using the **lacZ-α fragment still loaded**, design a pair with:\n\n"
            "• **no tails**\n"
            "• Coverage **off**\n"
            "• Target Tm **60 °C**\n\n"
            "Then, before you look: write down what you expect the product length to be "
            "relative to 324 bp, and whether you expect a pass. Take a minute."
        ),
        cyto_emotion="pointing",
        target_widget_names=[BTN_RUN_DESIGN, COVERAGE_TOGGLE],
        allow_interaction=True,
        next_step_id="pd_exercise_answer",
    ),
    InfoStep(
        id="pd_exercise_answer",
        text=(
            "**Answer key.** Tails cleared, Coverage off, Target Tm 60:\n\n"
            "• Forward `GACCATGATTACGCCAAGC` — Tm **60.56 °C**, GC **52.6%**\n"
            "• Reverse `CGGCATCAGAGCAGATTG` — Tm **60.02 °C**, GC **55.6%**\n"
            "• Product **317 bp** of template — shorter than 324, because with Coverage off the "
            "search slid inward: the product runs from base 2 to base 319\n"
            "• Score **1.00**, verdict **pass**, and the pair is 0.54 °C apart\n\n"
            "Did you predict a shorter product? That is the Coverage lesson, learned rather "
            "than told. And notice that it passes *more* comfortably than the full-coverage "
            "design did — freedom to slide is what buys a clean pair."
        ),
        cyto_emotion="happy",
        target_widget_names=[CANDIDATE_TABLE],
        allow_interaction=True,
        next_step_id="pd_glossary_a",
    ),
    InfoStep(
        id="pd_glossary_a",
        text=(
            "**Glossary, part 1 — the molecules.**\n\n"
            "• **Primer** — short single strand, ~18–30 bases, designed to pair at one spot.\n"
            "• **Template** — the DNA being copied.\n"
            "• **3′ end / 5′ end** — the two ends of a strand. Polymerase extends 3′ only.\n"
            "• **Annealing region** — the part of a primer that pairs with the template.\n"
            "• **Tail (overhang)** — 5′ bases that don't match the template and are added to "
            "the product.\n"
            "• **Amplicon / product** — what PCR makes, measured footprint to footprint.\n"
            "• **Hairpin** — a primer folded back on itself.\n"
            "• **Self-dimer / cross-dimer** — a primer paired with a copy of itself, or with "
            "the other primer."
        ),
        cyto_emotion="talking",
        next_step_id="pd_glossary_b",
    ),
    InfoStep(
        id="pd_glossary_b",
        text=(
            "**Glossary, part 2 — the numbers.**\n\n"
            "• **Tm** — temperature at which half the primer is bound. From a "
            "nearest-neighbour model, at stated salt and primer concentrations.\n"
            "• **Nearest-neighbour model** — energies summed over neighbouring base-pair "
            "steps, not over bases.\n"
            "• **ΔH, ΔS, ΔG** — energy released, freedom lost, and the net of the two at a "
            "given temperature. `ΔG = ΔH − TΔS`.\n"
            "• **ΔG°37** — free energy at 37 °C; more negative = more stable.\n"
            "• **GC%** — fraction of G or C, measured on the annealing region.\n"
            "• **3′ clamp** — G/C count in the last 5 bases, 1–3 wanted.\n"
            "• **Score** — passed ÷ evaluated checks. **Verdict** — pass, fail, or incomplete."
        ),
        cyto_emotion="talking",
        next_step_id="pd_cheat_sheet",
    ),
    InfoStep(
        id="pd_cheat_sheet",
        text=(
            "**One-page cheat sheet — the default rubric.**\n\n"
            "| Check | Default | Provenance |\n"
            "|---|---|---|\n"
            "| Length | 18–30 nt | convention |\n"
            "| GC content | 40–60% | convention |\n"
            "| 3′ clamp | 1–3 G/C in last 5 | convention |\n"
            "| Base runs | ≤ 4 identical | convention |\n"
            "| Pair Tm match | ≤ 5 °C apart | convention |\n"
            "| Product size | 100–3000 bp | convention |\n"
            "| Hairpin ΔG°37 | ≥ −3.0 kcal/mol | our cutoff, published model |\n"
            "| Self-dimer ΔG°37 | ≥ −6.0 kcal/mol | our cutoff, published model |\n"
            "| Cross-dimer ΔG°37 | ≥ −6.0 kcal/mol | our cutoff, published model |\n"
            "| Anything within 5 nt of a 3′ end | ≥ −4.0 kcal/mol | our threshold, published "
            "mechanism |\n"
            "| Binding sites on template | exactly 1 per primer | — |\n"
            "| Target Tm | 60 °C, ranking only | convention |\n\n"
            "Every one of those lives in a file you can replace."
        ),
        cyto_emotion="idle",
        allow_scroll=True,
        next_step_id="pd_workflow_card",
    ),
    InfoStep(
        id="pd_workflow_card",
        text=(
            "**And the workflow, in the order you'll actually do it.**\n\n"
            "1. Decide the region, and whether its **ends** are negotiable → Coverage.\n"
            "2. Set **Target Tm** from your protocol, not from habit.\n"
            "3. Choose tails only after checking the insert's **restriction map**.\n"
            "4. Design, then read the **panel** for the row you mean to order — not just the "
            "score.\n"
            "5. Check specificity **somewhere else** if the real template is a genome.\n"
            "6. Write it up: cite the model, name the conditions, label the conventions."
        ),
        cyto_emotion="pointing",
        next_step_id="pd_graduation",
    ),
    InfoStep(
        id="pd_graduation",
        text=(
            "🏆 **Done — and that was a long one.**\n\n"
            "You designed five primer pairs: one clean, one defeated by a hairpin, one by its "
            "template's GC content, one by a repeat, and one across a real plasmid fragment "
            "with cloning tails on both ends. You can now say what each of the fourteen checks "
            "measures, what the biology under it is, and whether it rests on a paper or on a "
            "convention.\n\n"
            "The sentence to leave with is the same one the short course ends on, and you have "
            "now earned it properly: **the app computes, you decide.**"
        ),
        cyto_emotion="cheering",
        cyto_animation="cheering",
        next_step_id="pd_finish",
    ),
    BranchingStep(
        id="pd_finish",
        text=(
            "You've earned the **🧪 Primer Architect** badge.\n\nNow go design a pair for "
            "something you actually want to clone — and check its restriction map first."
        ),
        cyto_emotion="happy",
        options={
            "Let's design something 🔬": "__complete__",
        },
    ),
]


# ── Course object ─────────────────────────────────────────────────────────────

primer_design_course = Course(
    id="synbio_primer_design_v1",
    title="Primer Design, End to End: the Biology and the Engine",
    description=(
        "The long version. Why polymerase needs a primer at all, what a melting temperature "
        "is in terms of bonds and stacking, and what every one of this module's fourteen "
        "rubric checks measures — each taught against the code that computes it, on five "
        "worked templates ending with the lacZ-α fragment of pUC19."
    ),
    estimated_minutes=70,
    badge_reward="Primer Architect",
    badge_icon="🧪",
    prerequisite_course_ids=[],
    steps=_steps,
)


#: Every ``objectName`` the steps above spotlight, derived from them rather than
#: listed by hand — see ``plasmid_assembly`` for why a hand-kept copy is not an
#: option. ``test_primer_design_course.py`` asserts the views actually define
#: each one, so a renamed widget fails a test instead of quietly producing a
#: lesson that highlights nothing.
TARGETED_WIDGETS: tuple[str, ...] = tuple(
    dict.fromkeys(name for step in _steps for name in (step.target_widget_names or []))
)
