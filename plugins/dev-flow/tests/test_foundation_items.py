"""The foundation run on an umbrella item with visible phase items (work item 2db6, part F2).

One dev-cycle run on the umbrella's record (U) drives the whole foundation: the Frame is its
first step, each phase opens its own `target:` pair under its own cap (no dollar budget,
answer 416), and the foundation skill's § Finding the place, read from the series, picks the
next step. Phase items are filed at the Frame's answer, tagged and chained by deps, each
holding its gate's decision; any of them dispatched redirects to U's record. This test
holds the text that says so, in dev-cycle (Step 0.2's redirect, Step 0.3's silence on a
foundation record, the foundation bullet's seven rules, the carry route), its references
(resume's gate-scoped GATE arm, S7's and Group D's foundation clauses, record-lines' second
`target:` writer and `gate:` rider, the brief's phase item and pair cap, the reopen filing),
the foundation skill (U and the phase items, the Item column and Driver field, row 0's adopt
path and its wait, adoption, the carried gate, moves) and librarian-mode (the U add, the
not-factored rule, the redirect and not-twice line, the idle turn's waiting umbrella).

Most checks are a phrase that must stand in a file (or one section of it); a few hold an
order, a fenced block's shape or a phrase that must stay out. Every check is proved by a
mutant applied to an in-memory copy of the text: the phrase dropped or rewritten, the old
text restored, or an order swapped. Standard library only. Run from plugins/dev-flow:

    python3 -m unittest discover -s tests -q
"""
import re
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
SKILLS = PLUGIN / "skills"

DC = "dev-cycle/SKILL.md"
RESUME = "dev-cycle/references/resume.md"
RECORD = "dev-cycle/references/record-lines.md"
BRIEF = "dev-cycle/references/agent-brief.md"
BIND = "dev-cycle/references/bindings.md"
F_SKILL = "foundation/SKILL.md"
STATE = "foundation/references/state.md"
GATES = "foundation/references/gates.md"
MOVES = "foundation/references/moves.md"
L_SKILL = "librarian-mode/SKILL.md"
IDLE = "librarian-mode/references/idle-turn.md"
FILES = [DC, RESUME, RECORD, BRIEF, BIND, F_SKILL, STATE, GATES, MOVES, L_SKILL, IDLE]


def load():
    return {f: (SKILLS / f).read_text(encoding="utf-8") for f in FILES}


def flat(s):
    return " ".join(s.split())


def pattern(phrase):
    return r"\s+".join(re.escape(w) for w in phrase.split())


def mutate(s, old, new):
    """`s` with `old` (matched across whitespace) replaced by `new`; `old` must occur once,
    so a mutant that misses its target fails rather than passing vacuously."""
    found = re.findall(pattern(old), s)
    assert len(found) == 1, (old[:60], len(found))
    return re.sub(pattern(old), lambda m: new, s)


def between(s, start, end):
    """The text from the first `start` to the next `end` after it ('' when absent)."""
    i = s.find(start)
    if i < 0:
        return ""
    j = s.find(end, i + len(start))
    return s[i:] if j < 0 else s[i:j]


# Scopes: a phrase is held to the part of its file a scope names.
SCOPES = {
    "step0": ("2. **Resolve the target.**", "4. **Resume.**"),
    "bullet": ("- **A foundation run**", "- **A feature in full mode:**"),
    "rule3": ("3. **The Frame** (row 0)", "4. **The cap, per pair.**"),
    "fact7": ("7. **GATE(q)**", "8. **LIVE**"),
    "the_gate": ("## The GATE", "## Salvage"),
    "group_d": ("**Group D — PHASE `VERDICT`**", "| verdict | FRESH | CAP |"),
    "s7": ("| **S7** |", "| `CLEAR` | `STALE` | `UNDER` |"),
    "fpv": ("## Foundation plan variant", "## Review-mode fix variant"),
    "work_item": ("## The work item", "## Living docs"),
    "block": ("## The Foundation block", "## Finding the place"),
    "place": ("## Finding the place", "## The work item"),
    "older": ("## Older series", "\n## ZZZ"),
    "reopens": ("## Reopens", "## The work item"),
    "row0": ("| 0 | the Frame not done", "\n"),
    "row1": ("| 1 | an open reopen", "\n"),
    "step5": ("- **After gate G3 is approved**", "- **After an adopt**"),
    "the_frame_text": ("## Step 0 — Frame", "## Step 1 — Discovery"),
    "intake": ("## Intake", "## Factor"),
    "factor": ("## Factor", "## The cycle"),
    "cycle": ("## The cycle", "## Idle turn"),
    "work_rows": ("- **Work** — what can move", "Nothing in either table"),
    "frame_step": ("## Step 0 — Frame", "## Step 1 — Discovery"),
    "orch": ("## Running under an orchestrator", "## Composition"),
    "report": ("## Step 6 — Report", "## The gates"),
    "g3_note": ("**Gate G3 — the phased plan**", "## 2."),
    "sec3": ("## 3. The operator's approval", "**Unattended runs.**"),
}


def scoped(texts, f, scope):
    s = texts[f]
    return between(s, *SCOPES[scope]) if scope else s


# (key, file, scope, phrase, mutant (old, new) or None for the phrase dropped)
PRESENT = [
    # rule 1, the redirect (Step 0.2), its arms, and Step 0.3 on a foundation record
    ("redirect own-record arm", DC, "step0",
     "runs its own record when its foundation line — the latest `foundation <slug>: <kind>` "
     "Notes line, else its description's first line — is absent, `umbrella`, `lite` or "
     "`reopen <what>`", None),
    ("redirect phase-kind only", DC, "step0",
     "only a phase-kind line (`discovery`, `requirements`, `architecture`, `plan`) redirects "
     "to its `parent`",
     ("only a phase-kind line (`discovery`, `requirements`, `architecture`, `plan`) "
      "redirects to its `parent`", "any other line redirects, else its `parent`")),
    ("redirect untagged arm", DC, "step0",
     "An untagged item whose words ask for the `foundation` skill is converted first, tag "
     "and ref only, and runs itself", None),
    ("redirect slug arm", DC, "step0",
     "A series slug whose `INDEX.md` carries a `## Foundation` block runs that series' "
     "record", None),
    ("Step 0.3 writes nothing", DC, None,
     "When the target resolves to a foundation record (rule 1), Step 0.3 writes no "
     "`target:` line: the foundation loop writes each step's `target:` line, and that pair "
     "is the run's pair.", None),
    # rule 2, the loop
    ("loop starts at the place", DC, "bullet",
     "The loop starts wherever the `foundation` skill's `references/state.md` § Finding the "
     "place puts it, never at the Frame unconditionally",
     ("The loop starts wherever the `foundation` skill's `references/state.md` § Finding the "
      "place puts it, never at the Frame unconditionally", "Steps in order: the Frame")),
    ("same-step keep", DC, "bullet",
     "Keep the record's last pair when its ref is `<U>:<the step § Finding the place names "
     "now>`",
     ("when its ref is `<U>:<the step § Finding the place names now>`",
      "when its ref is the target as given")),
    ("fresh pair: revise arm", DC, "bullet",
     "never kept when its gate decision was answered (c) revise,",
     ("answered (c) revise, or (d) reopen", "answered (d) reopen")),
    ("fresh pair: closed-reopen arm", DC, "bullet",
     "(d) reopen and the reopen that answer keys is done", None),
    ("fresh pass reads the revise words", DC, "bullet",
     "its planner dispatch reads the operator's revise words from the pair before", None),
    ("fresh pair kept on resume", DC, "bullet",
     "On resume, a fresh pair with nothing after it is kept, so the answer is acted on once.",
     None),
    ("wait keeps the older pair (dev-cycle)", DC, "bullet",
     "the loop keeps the older pair as the current step's pair, whatever its ref, and writes "
     "no `<U>:<step>` pair", None),
    ("claim: unless yours", DC, "bullet",
     "Claim the step's item, `$WI claim <item>`, unless it is already yours,",
     ("`$WI claim <item>`, unless it is already yours,", "`$WI claim <item>`,")),
    ("claim: never a done item", DC, "bullet", "and never a done item", None),
    ("claim when the pair opens", DC, "bullet",
     "Each step claims its item when it opens its pair.", None),
    ("each phase in its own pair", DC, "bullet",
     "each phase in its own pair, under that pair's cap (rule 4)",
     ("each phase in its own pair, under that pair's cap (rule 4)",
      "all inside the run's one cap")),
    ("Driver: session opens no pair", DC, "bullet",
     "the loop opens no pair, writes nothing, and reports \"the session drives <phase>\"",
     ("the loop opens no pair, writes nothing,", "the loop opens its pair,")),
    ("row 1 ends U's loop", DC, "bullet", "**Row 1, an open reopen**, ends U's loop",
     ("ends U's loop", "is run in U's loop")),
    ("row 1's handoff", DC, "bullet",
     "`$WI handoff U --next \"reopen <what> (<reopen id>)\"`", None),
    ("store-less names", DC, "bullet", "`<slug>:<step>`, `<slug>-<step>`", None),
    # rule 3, the Frame
    ("Frame decision under its pair", DC, "rule3",
     "raises one decision, recorded as a `decision:` under the `target: plan <U>:frame "
     "<series path>` pair", None),
    ("Frame part: size", DC, "rule3", "the size;", None),
    ("Frame part: spikes and waiver", DC, "rule3", "the spike list and any waiver;", None),
    ("Frame part: intensity", DC, "rule3", "the prior-art spike's research intensity;", None),
    ("Frame part: docs home", DC, "rule3", "where the docs live (first run only);", None),
    ("Frame part: pre-filed candidates", DC, "rule3",
     "the pre-filed candidates to ask about", None),
    ("never asking again", DC, "rule3",
     "the Frame finds its answer already recorded, re-runs the filing (idempotent by "
     "foundation line) and writes the line, never asking again", None),
    # rule 4, the cap per pair
    ("no budget line", DC, "bullet",
     "A foundation record holds no `budget:` line and runs no spend check (answer 416).",
     None),
    ("the cap per pair, unchanged", DC, "bullet",
     "§ Decisions, What a cap ends in (§ Step 4.3) applies unchanged to each pair", None),
    ("must-fix phase word", DC, "bullet",
     "**The `must-fix:` phase word** is `plan` in a phase pair and `build` in a landing pair",
     ("is `plan` in a phase pair and `build` in a landing pair", "is `plan` in every pair")),
    ("Frame counts no review", DC, "bullet",
     "The Frame pair (`target: plan <U>:frame`) dispatches nothing and counts no review",
     None),
    ("carry's home", DC, "bullet",
     "The `findings: carried` block goes into the record: U's, a reopen's own, or "
     "store-less, the scratchpad record.", None),
    ("standalone carries only at a granted end", DC, "bullet",
     "Standalone, every plan cap is raised instead of stopped, so a standalone phase pair "
     "carries only at a granted round's end.", None),
    ("count starts at zero", DC, "bullet", "and its count starts at zero (rule 2)",
     ("its count starts at zero", "its count counts on")),
    ("reopen records count the same", DC, "bullet",
     "A reopen's record counts the same way, in its own `<R>:<step>` pairs.", None),
    # rule 5, the close (each phase item at its gate's pass, until landings)
    ("close at the gate's pass", DC, "bullet",
     "A phase item closes when its gate passes, right after the gate's line",
     ("A phase item closes when its gate passes", "A phase item is handed off at its gate")),
    ("close: G1 and G2", DC, "bullet", "requirements at G1's, architecture at G2's", None),
    ("close: session handoff", DC, "bullet",
     "`$WI handoff <next phase item> --next \"phase <kind>: the session drives it\"`", None),
    ("close: the reopen item", DC, "bullet",
     "In a reopen's record every step claims, raises on and closes the reopen item, never "
     "the original phase item", None),
    # rule 6, gate decisions on phase items
    ("raise on the phase item", DC, "bullet", "Otherwise `$WI raise <phase item>`",
     ("Otherwise `$WI raise <phase item>`", "Otherwise `$WI raise U`")),
    ("no re-raise", DC, "bullet", "one found is reused, and only the rider is written",
     None),
    ("the gate: rider", DC, "bullet", "`gate: G<n> decision N on <phase item>`", None),
    ("store-less GATE", DC, "bullet",
     "Store-less there are no phase items and no `gate:` riders: every decision is in the "
     "record and read by the state-scoped arm.", None),
    # rule 7
    ("second target: writer (rule 7)", DC, "bullet",
     "**The second `target:` writer** is the loop", None),
    # the carry route
    ("or after a carry", DC, "bullet",
     "**At a `CLEAR`, or after a carry (rule 4), on gate G0, G1 or G2**",
     (", or after a carry (rule 4), on gate G0", " on gate G0")),
    ("always raised, reported G2 included", DC, "bullet",
     "After a carry the gate decision is always raised, a `reported` G2 included, with the "
     "carried findings verbatim.",
     (", a `reported` G2 included,", ",")),
    ("never reported after a carry", DC, "bullet",
     "A gate passed this way gets a `G<n> passed <date> (<repo>#<N>)` line, never "
     "`reported`.", (", never `reported`.", ".")),
    # resume.md
    ("Group D's foundation clause", RESUME, "group_d",
     "On a foundation record, a carried block's action is the foundation bullet's gate "
     "decision after a carry", None),
    ("Group D reuses", RESUME, "group_d",
     "rule 6 reuses an unanswered decision of that gate",
     ("rule 6 reuses an unanswered decision", "rule 6 raises an unanswered decision")),
    ("S7's foundation clause", RESUME, "s7",
     "On a foundation record (that bullet's rule 1) S7 is the current pair's gate step",
     None),
    ("gate-scoped arm in fact 7", RESUME, "fact7",
     "| **gate-scoped** — `q` is a gate decision a `gate:` rider in the current pair names",
     None),
    ("gate-scoped: read on the item", RESUME, "fact7",
     "read on the item the rider names, never on this record", None),
    ("gate-scoped: never raised again", RESUME, "fact7",
     "Never raised again on this record", None),
    ("gate: among the riders", RESUME, None, "`REOPEN:`, `gate:` — is a", None),
    # record-lines.md
    ("gate: rider shape", RECORD, None,
     "- `gate: G<n> decision N on <phase item>` — SKILL.md § Step 1, the foundation bullet, "
     "rule 6", None),
    ("gate: a rider, never a headline", RECORD, None, "A rider, never a headline", None),
    ("second target: writer (record-lines)", RECORD, None,
     "**The second `target:` writer** is the foundation loop", None),
    # agent-brief.md
    ("brief: its own pair's cap", BRIEF, "fpv",
     "count toward its own pair's cap (`resume.md` § The reduction, ROUNDS)",
     ("count toward its own pair's cap", "count toward the run's one cap")),
    ("brief names the phase item", BRIEF, "fpv",
     "This phase's item: <the phase item's id | U, in lite | none (no store)>", None),
    ("brief's only writes name a carried Gate cell", BRIEF, "fpv",
     "These lines, G3's, and a carried gate's Gate cell",
     ("These lines, G3's, and a carried gate's Gate cell (`carried at review <n>`, written "
      "when the orchestrator raises that gate's decision after a carry) are",
      "These lines, and G3's, are")),
    # bindings.md
    ("reopen claimed at filing (bindings)", BIND, None,
     "and claimed at once by its filer", None),
    ("reopen is its own target", BIND, None,
     "dispatched as its own target with its own record", None),
    # foundation SKILL.md
    ("Usage: one record", F_SKILL, None,
     "Dispatching U, any of its phase items or the slug to the `dev-cycle` skill runs one "
     "record, U's", None),
    ("orchestrated: U's record", F_SKILL, "orch",
     "The run's record is the umbrella's, U's item body", None),
    ("orchestrated: carried Gate cell", F_SKILL, "orch",
     "and a carried gate's Gate cell — its only writes in the series", None),
    ("Report's Items line", F_SKILL, "report", "**Items:** <U> (umbrella)", None),
    ("the line last, standalone", F_SKILL, None,
     "last, after filing the phase items and setting U's deps", None),
    # state.md: the block
    ("Item column", STATE, "block",
     "| Phase | Serial | Gate | Operator | Approved | Item | |---|---|---|---|---|---| "
     "| discovery |", None),
    ("Driver field", STATE, "block", "· Driver: dev-cycle | session", None),
    ("carried Gate cell", STATE, "block", "`carried at review <n>`", None),
    ("carried passes only by an approval", STATE, "block",
     "**A carried gate** passes only by an approval, (a) or (b), never `reported`", None),
    ("state's only writes name a carried Gate cell", STATE, "block",
     "its only writes in the series, with a carried gate's Gate cell", None),
    # state.md: row 0, the adopt path and its wait
    ("row 0: block trigger", STATE, "place",
     "when the series already has a Foundation block (an older series)", None),
    ("row 0: store-items trigger", STATE, "place",
     "or the store already holds this run's phase-shaped items", None),
    ("no Frame decision for what the block records", STATE, "place",
     "With a Foundation block, no Frame decision is raised for what the block already "
     "records", None),
    ("the wait: mid-phase", STATE, "place", "and that pair is **mid-phase**",
     (" and that pair is **mid-phase**", "")),
    ("the wait: CLEAR without decision", STATE, "place",
     "a `CLEAR` whose gate decision is not yet raised;", None),
    ("the wait: answer not acted on", STATE, "place",
     "an answer not yet acted on: a revise or reopen answer whose dispatch or filing has not "
     "happened, or an approval whose `G<n> passed` line is not yet written", None),
    ("the wait: keeps the older pair (state)", STATE, "place",
     "the loop keeps the older pair as the current step's pair, whatever its ref", None),
    ("the wait: raise on U", STATE, "place",
     "its gate decision is raised on U (`$WI raise U`), with no `gate:` rider",
     ("its gate decision is raised on U (`$WI raise U`)",
      "its gate decision is raised on the phase item")),
    # state.md: the work items
    ("orchestrated line timing", STATE, "work_item",
     "Under `dev-cycle`'s foundation loop, U's line is the Frame's last write, before any "
     "serial.", None),
    ("gate decisions on the phase item", STATE, "work_item",
     "`<id>` is the gate's phase item for a gate decision (lite: U), and U for a hold",
     None),
    ("state: claim unless yours, never done", STATE, "work_item",
     "Each step claims its item when it opens its pair, unless it is already yours, and "
     "never a done item", None),
    ("state: close at the gate's pass", STATE, "work_item",
     "A phase item closes when its gate passes, right after the gate's line", None),
    ("state: session handoff", STATE, "work_item",
     "`$WI handoff <next phase item> --next \"phase <kind>: the session drives it\"`", None),
    ("reopen claimed at filing (state)", STATE, "work_item",
     "**A reopen** is its own item, claimed at once by whoever files it", None),
    ("reopen claim command", STATE, "work_item", "$WI claim <reopen id>", None),
    ("another owner's claim", STATE, "work_item",
     "A claim another session holds is never taken", None),
    # state.md: older series and adoption
    ("older series: adopt path", STATE, "older",
     "Row 0 sends it to the Frame's adopt path at its next phase boundary, and that path "
     "writes the line last.", None),
    ("adoption: edges kept", STATE, "older",
     "**Edges, statuses and claims are kept.**", None),
    ("adoption: line before tag", STATE, "older",
     "the line before the tag, so a tagged item never lacks its line", None),
    ("adoption: tags appended", STATE, "older",
     "`$WI set <id> tags <its tags>,foundation-phase`",
     ("`$WI set <id> tags <its tags>,foundation-phase`",
      "`$WI set <id> tags foundation-phase`")),
    ("adoption: done-spike arm", STATE, "older",
     "**One already done** is evidence for a new discovery item filed with a dep on it",
     None),
    ("adoption: conditional re-chain", STATE, "older",
     "the requirements item, when still `todo`, gains that dep", None),
    ("adoption: in-progress claim kept", STATE, "older",
     "A requirements item already in progress under another session keeps its claim and "
     "its deps", None),
    ("G0 from the record, with a ref", STATE, "older",
     "When the store records the operator's build answer on an item there with a ref",
     (" there with a ref", " there")),
    ("G0 raised once", STATE, "older", "raises G0 once", ("raises G0 once", "raises G0")),
    # gates.md
    ("carried G2 asked", GATES, "sec3",
     "A G2 whose review carried instead (the `dev-cycle` skill's foundation bullet) is "
     "asked, with the carried findings.", None),
    ("decide later on the phase item", GATES, "sec3",
     "`decision N:` line on the gate's phase item", None),
    # moves.md
    ("hold on U", MOVES, None, "on the foundation item, the umbrella U", None),
    ("re-size files phase items", MOVES, None, "files the remaining phase items", None),
    ("re-size to lite", MOVES, None,
     "full → lite drops each phase item not started, after a note naming the re-size, and "
     "writes U's line `lite`", None),
    ("reopen filed and claimed (moves)", MOVES, None,
     "**File the reopen** with a store, as its own item claimed at once by its filer",
     None),
    # librarian-mode
    ("librarian: redirect", L_SKILL, "cycle",
     "only a phase-kind line redirects to its `parent`",
     ("only a phase-kind line redirects to its `parent`", "else its `parent`")),
    ("librarian: not twice", L_SKILL, "cycle",
     "An item whose umbrella's record, or a reopen whose record, this session's cycle "
     "already holds is not dispatched a second time.", None),
    ("librarian: not twice names reopens", L_SKILL, "cycle",
     ", or a reopen whose record,", (", or a reopen whose record,", "")),
    ("librarian: not factored", L_SKILL, "factor",
     "A foundation umbrella (tagged `foundation-phase`) is not factored", None),
    ("idle: waiting (a)", IDLE, "work_rows",
     "(a) any of its phase items holds an unanswered decision", None),
    ("idle: waiting (b)", IDLE, "work_rows",
     "(b) an open reopen of its series exists", None),
    ("idle: waiting (c)", IDLE, "work_rows",
     "(c) its place is a phase step and its block reads `Driver: session`", None),
    ("idle: never dispatched", IDLE, "work_rows",
     "is **waiting**, never dispatched and never a resume row", None),
    ("idle: the fold", IDLE, "work_rows",
     "Every open phase item of an umbrella is folded into the umbrella's row", None),
]

# Fix round 1 (review 1): the reopen path inside F2 (M1), a finished older series kept
# out of row 0 (M2), the adopt path's recorded Frame answer (L4), the carried findings'
# route (L5), and a standalone run's filing at the Frame's answer (L6).
PRESENT += [
    # M1: row 1's open-reopen arms
    ("row 1: item arm", STATE, "row1",
     "with a store, an item tagged `foundation-phase` whose foundation line is `reopen "
     "<what>`, not done", None),
    ("row 1: the reopen's own record", STATE, "row1",
     "that re-run, in the reopen's own record (§ Reopens)", None),
    # M1: § Reopens and its rows
    ("reopens: its own record", STATE, "reopens",
     "A reopen (`references/moves.md`) runs in its own record, never in U's", None),
    ("reopens: rows 0-16 never read", STATE, "reopens",
     "Inside it these rows are read in order, first match wins, and rows 0–16 never are",
     None),
    ("reopens: R closes, never the phase item", STATE, "reopens",
     "every step in it claims, raises its gate decision on and closes R, never the original "
     "phase item", None),
    ("R1: the gate's re-run", STATE, "reopens",
     "| R1 | the reopened phase's gate (G1 for Reopen requirements, G2 for Reopen "
     "architecture), or a later gate its impact list names", None),
    ("R1: writes the reopen serial", STATE, "reopens",
     "with no `NN_reopen-<what>.md` yet, its first dispatch writes it, with the operator's "
     "reopen words (the `answer N:` on the item U's `gate:` rider names;", None),
    ("R1: the after line", STATE, "reopens",
     "`G<n> passed <date> (<ref>) after <its serial>`", None),
    ("R4: closed line then done", STATE, "reopens",
     "| R4 | otherwise | close: a `reopen <what> closed <YYYY-MM-DD>` line under Gates "
     "passed, then, with a store, `$WI done <R>`", None),
    ("R4: hands U back", STATE, "reopens",
     "`$WI handoff <U> --next \"<the step it held>: back from reopen <what>\"`; the reopen's "
     "record ends there", None),
    ("back in U: a fresh pair", STATE, "reopens",
     "a planner revision against the reopen serial (a new serial with its `Supersedes`), its "
     "gate review, and a new gate decision on its phase item", None),
    ("slug runs the open reopen", DC, "step0",
     "or while a reopen of the series is open, its record, "
     "`<scratchpad>/dev-cycle/<slug>-reopen-<what>/record.md`", None),
    ("(d) files and claims the reopen", DC, "bullet",
     "files the reopen and claims it", None),
    ("(d) makes the phase item wait", DC, "bullet",
     "makes the phase item depend on it, and the loop meets row 1", None),
    ("loop reads § Reopens in a reopen", DC, "bullet",
     "a reopen's record reads that file's § Reopens instead, rows R1, R3 and R4, and ends at "
     "R4", None),
    ("R closed only at R4", DC, "bullet", "and only its R4 closes it", None),
    ("fresh pass reads the reopen serial", DC, "bullet",
     "or after a closed reopen the reopen serial, which it revises against", None),
    ("brief: back from a reopen", BRIEF, "fpv",
     "<back from a reopen:> Reopen <what> re-ran <its gates> (<its serial>, absolute); revise "
     "this phase against it", None),
    # M2
    ("row 0 keeps finished series out", STATE, "row0",
     "and the series' block holds no `G3 passed` line and no G0 line ending `— adopt`",
     (" and no G0 line ending `— adopt`", "")),
    ("row 0 keeps G3-passed series out", STATE, "row0",
     "and the series' block holds no `G3 passed` line",
     ("holds no `G3 passed` line and no", "holds no")),
    ("step 5: the plan item when one exists", STATE, "step5",
     "the plan item, when one exists, then", None),
    # L4
    ("adopt path: a recorded Frame answer", STATE, "place",
     "the Frame decision is raised as usual, unless the record already holds the Frame's "
     "answer", None),
    # L5
    ("carry: next landing's and the plan's", DC, "bullet",
     "the findings carried into the next landing's and the plan's Acceptance", None),
    ("carry: the next phase's brief", DC, "bullet",
     "the next phase's brief carries the `findings: carried` block", None),
    ("brief: the carried block", BRIEF, "fpv",
     "<after a carried gate:> The previous gate carried these open findings into this phase",
     None),
    # L6
    ("standalone files at the Frame's answer (SKILL)", F_SKILL, "the_frame_text",
     "With a store, a full run files its phase items at the Frame's answer", None),
    ("standalone files at the Frame's answer (state)", STATE, "work_item",
     "filed at the Frame's answer, standalone too", None),
]

# Fix round 2 (review 2): a reopen re-runs only gates before the one U holds open, (d) is
# offered at G2 and G3 only (M1); a store-less reopen is open from its record (M2); a (d)
# answer is filed once (L3); the rider goes on the run's own record (L4).
PRESENT += [
    ("(d) at G1 is a revise", GATES, "sec3",
     "a change to the G0 answer there is (c) revise", None),
    ("G2 architecture-only is a revise", GATES, "sec3",
     "At G2 a change that touches only architecture is (c) revise, never a reopen", None),
    ("moves: no later gate", MOVES, None, "or any later gate: those stay U's", None),
    ("R1: store-less words", STATE, "reopens",
     "store-less, the `answer:` line in U's scratchpad record", None),
]

# (key, file, scope, phrase that must stay out, the mutant that restores it)
ABSENT = [
    ("retired: the run's one cap (SKILL)", DC, None, "all inside the run's one cap"),
    ("retired: the run's one cap (brief)", BRIEF, None,
     "The reviews of every phase count toward the run's one cap"),
    ("retired: Steps 0–5", F_SKILL, None, "Steps 0–5"),
    ("retired: never sent back to the Frame", STATE, None, "never sent back to the Frame"),
    ("retired: else its parent (dev-cycle)", DC, "step0", "else its `parent`"),
    ("retired: else its parent (librarian)", L_SKILL, "cycle", "else its `parent`"),
]


# Fix round 3 (review 3): one rule everywhere for the held gate, the open test and the
# rider's home; the brief names the held gate; the not-filed-again key is the answer; lite
# has no (d); an adopted in-flight reopen gets its R.
OPEN = ("its record `<scratchpad>/dev-cycle/<slug>-reopen-<what>/record.md` exists, or an "
        "`NN_reopen-<what>.md` serial exists, and the series holds no `reopen <what> closed` "
        "line")
RIDER_HOME = "the run's own record (a reopen's: R's)"
PRESENT += [
    # the held gate, defined once in gates.md and named the same everywhere
    ("(d) only at a full run's G2 and G3 (gates)", GATES, "sec3",
     "**offered at a full run's gates G2 and G3 only**",
     ("**offered at a full run's gates G2 and G3 only**", "**offered at every gate**")),
    ("(d) at G1 is a revise", GATES, "sec3",
     "so a change to the G0 answer there is (c) revise", None),
    ("lite has no (d)", GATES, "sec3",
     "a lite run has one gate, so a change there is (c) revise", None),
    ("G2 architecture-only is a revise", GATES, "sec3",
     "At G2 a change that touches only architecture is (c) revise, never a reopen", None),
    ("the held gate defined", GATES, "sec3",
     "**The held gate** is the gate a (d) answer was given at: it stays U's", None),
    ("held gate: never named or marked", GATES, "sec3",
     "the reopen's impact list never names it or any later gate, nor marks them "
     "`re-run after`", (", nor marks them `re-run after`", "")),
    ("held gate: none after G3", GATES, "sec3",
     "a reopen raised after G3 (from a build) holds none", None),
    ("moves step 2: only gates before the held gate", MOVES, None,
     "A reopen with a held gate (`references/gates.md` § 3, (d)) names only gates before it",
     None),
    ("moves step 3: never the held gate or later", MOVES, None,
     "impact list never names the held gate or any later gate", None),
    ("moves step 4: never marks the held gate", MOVES, None,
     "`re-run after <this serial>` in that gate's row — never the held gate or a later one",
     (" — never the held gate or a later one", "")),
    ("brief names the held gate", BRIEF, "fpv",
     "<a reopen with a held gate:> U holds gate <G2|G3> open: name and mark only gates "
     "before it", None),
    ("R1: only gates before the held gate", STATE, "reopens",
     "and only gates before the held gate (`references/gates.md` § 3, (d))", None),
    ("R1: never names the held gate or later", STATE, "reopens",
     "which never names the held gate or any later gate", (" or any later gate", "")),
    ("R3: no held gate", STATE, "reopens",
     "the reopen has no held gate (raised after G3), its impact list names G3",
     ("the reopen has no held gate (raised after G3), ", "")),
    ("row 1: third arm ignores the held gate", STATE, "row1",
     "the held gate's row and later ones ignored", None),
    ("(d) at a full run's G2 and G3 (dev-cycle)", DC, "bullet",
     "A reopen answer (d), offered at a full run's gates G2 and G3 only", None),
    ("(d): architecture alone, or lite, is a revise", DC, "bullet",
     "at G2 a change to architecture alone, and in lite any change, is (c) revise", None),
    ("(d) re-runs only gates before the held gate", DC, "bullet",
     "The reopen re-runs only gates before the held gate", None),
    ("after-carry (d) at a full run's G2 and G3", DC, "bullet",
     "(d) reopen an earlier phase, at a full run's G2 and G3 only", None),
    # the open test, the same in row 1, § Reopens and Step 0.2
    ("open test: row 1", STATE, "row1", "store-less, a reopen is open while " + OPEN,
     ("or an `NN_reopen-<what>.md` serial exists,", "")),
    ("open test: § Reopens", STATE, "reopens", "reopen is open: " + OPEN, None),
    ("open test: Step 0.2", DC, "step0", "open while " + OPEN,
     ("open while its record", "open while only its record")),
    ("record re-opened from the serial (state)", STATE, "reopens",
     "When the serial is open and the record is missing (another session's), the record is "
     "re-opened from the serial.", None),
    ("record re-opened from the serial (Step 0.2)", DC, "step0",
     "a missing record with an open serial is re-opened from the serial", None),
    ("row 1: no closed line", STATE, "row1",
     "the series holds no `reopen <what> closed` line",
     ("no `reopen <what> closed` line", "no `reopen <what> landed` line")),
    # the rider's home, the same in SKILL.md, record-lines.md and state.md
    ("rider home (SKILL)", DC, "bullet", RIDER_HOME + " gets the rider",
     ("the run's own record (a reopen's: R's) gets", "U's record gets")),
    ("rider home (record-lines)", RECORD, None,
     "written onto " + RIDER_HOME + " when a gate decision is raised", None),
    ("rider home (state)", STATE, "work_item", RIDER_HOME + " gets the rider", None),
    ("rider: phase item is R in a reopen (state)", STATE, "work_item",
     "the phase item being R in a reopen's record", None),
    ("rider: phase item is R in a reopen (record-lines)", RECORD, None,
     "which in a reopen's record is R", None),
    # not filed again, keyed on this answer
    ("R records its answer", STATE, "work_item",
     "$WI note <reopen id> -- \"reopened by decision N on <phase item>\"", None),
    ("not filed again: keyed on the answer (state)", STATE, "work_item",
     "a reopen this answer keys already exists, open or done: it is not filed again", None),
    ("a second reopen of the same phase is filed", STATE, "work_item",
     "A second reopen of the same phase, from another answer, is filed", None),
    ("not filed again: keyed on the answer (SKILL)", DC, "bullet",
     "keyed on this answer (an item recording `reopened by decision N` for this N", None),
    ("store-less record opens with the answer", STATE, "reopens",
     "its first line a copy of U's (d) `answer:` line", None),
    # adoption of an in-flight reopen
    ("adoption: a reopen in flight gets its R", STATE, "older",
     "adoption files R for that serial (§ The work item, A reopen, its key line `reopened by "
     "<reopen serial> (adopted)`, since no answer filed it; store-less, it opens R's record "
     "from the serial)", None),
]
# Finish round (review 4): one key for "that reopen", written before the claim; store-less
# R3; a reopen item is its own idle-turn row.
PRESENT += [
    ("the key defined", STATE, "work_item",
     "**Its key** is the answer that filed it, written right after the add and before the "
     "claim", None),
    ("the key, store-less", STATE, "work_item",
     "store-less, the reopen record whose first line is that pair's (d) `answer:` line",
     None),
    ("every reader uses the key", STATE, "work_item",
     "Every reader of \"that reopen\" finds it by this key: the not-filed-again check here, "
     "and the `dev-cycle` skill's foundation bullet, rules 2 and 4.", None),
    ("an existing reopen is only claimed", STATE, "work_item",
     "only claimed when it is open and not yet yours", None),
    ("an unkeyed reopen is adopted and keyed", STATE, "work_item",
     "otherwise an open `reopen <what>` item under U with no `reopened by` line (a filing cut "
     "short between its add and its note) is adopted: the note is added to it, then the "
     "claim", None),
    ("rule 2 reads the key", DC, "bullet",
     "§ The work item, A reopen, its key; store-less: the keyed record's `reopen <what> "
     "closed` line exists", None),
    ("rule 4 reads the key", DC, "bullet",
     "whose reopen, found by that answer's key (rule 2), is now closed", None),
    ("(d): unkeyed item adopted first (SKILL)", DC, "bullet",
     "an open unkeyed `reopen <what>` item under U is adopted and keyed first", None),
    ("(d): existing reopen only claimed (SKILL)", DC, "bullet",
     "not filed again, only claimed when open and not yet yours", None),
    ("bindings: the key before the claim", BIND, None,
     "then its key, `$WI note <reopen id> -- \"reopened by decision N on <this item>\"`, then "
     "`$WI claim <reopen id>`", None),
    ("R3 is a store's", STATE, "reopens", "| R3 | with a store,", ("| R3 | with a store,", "| R3 |")),
    ("store-less R3 never matches", STATE, "reopens",
     "Store-less, R3 never matches: the Report lists the revised features to file, and R4 "
     "closes.", None),
    ("idle: a reopen item is its own row", IDLE, "work_rows",
     "A reopen item (`reopen <what>`) is not a phase item: it is its own row and runs its "
     "own record.", None),
]

ABSENT += [
    ("one held-gate wording: no 'U holds open'", STATE, None, "the one U holds open"),
    ("one rider home: not the umbrella's record", RECORD, None,
     "written onto the umbrella's record"),
    ("one rider home: not U's record (state)", STATE, None, "U's record gets the rider"),
    ("one (d) wording: not 'gates G2 and G3 only' without a full run (SKILL)", DC, None,
     "offered at gates G2 and G3 only"),
]


def present_problems(texts):
    out = []
    for key, f, scope, phrase, _ in PRESENT:
        if flat(phrase) not in flat(scoped(texts, f, scope)):
            out.append(key)
    for key, f, scope, phrase in ABSENT:
        if flat(phrase) in flat(scoped(texts, f, scope)):
            out.append(key)
    return out


# ---- order checks -----------------------------------------------------------------------

def first(s, phrase):
    m = re.search(pattern(phrase), s)
    return m.start() if m else -1


def in_order(s, phrases):
    idx = [first(s, p) for p in phrases]
    return all(i >= 0 for i in idx) and idx == sorted(idx)


FRAME_ORDER = ["file the phase items", "park the provisional features", "set U's deps",
               "last write U's line"]
ADOPT_ORDER = ["**Raise only what is unrecorded.**", "**Adopt or file the phase items**",
               "**Set U's deps**", "**Write U's line last**"]
REOPEN_ORDER = ["| R1 |", "| R3 |", "| R4 |"]


def order_problems(texts):
    out = []
    rule3 = scoped(texts, DC, "rule3")
    if not in_order(rule3, FRAME_ORDER):
        out.append("the Frame's order")
    if first(rule3, "`$WI note U") < first(rule3, "file the phase items"):
        out.append("the Frame's note before the filing")
    adopt = between(texts[STATE], "**The adopt path**", "**Only at a phase boundary.**")
    if not in_order(adopt, ADOPT_ORDER):
        out.append("the adopt path's order")
    if not in_order(scoped(texts, STATE, "reopens"), REOPEN_ORDER):
        out.append("the reopen rows' order")
    if not in_order(reopen_block(texts), KEY_ORDER):
        out.append("the reopen filing's order")
    return out


KEY_ORDER = ["$WI add \"Reopen <what>", "$WI note <reopen id>", "$WI claim <reopen id>"]


def reopen_block(texts):
    sec = between(texts[STATE], "- **A reopen** is its own item", "**Its key**")
    m = re.search(r"```bash\n(.*?)```", sec, re.S)
    return m.group(1) if m else ""


# ---- the filing block -------------------------------------------------------------------

KINDS = ["discovery", "requirements", "architecture", "plan"]
DEPS = {"requirements": "<discovery item>", "architecture": "<requirements item>",
        "plan": "<architecture item>"}


def filing_block(texts):
    sec = between(texts[STATE], "- **The phase items**", "- **Claims and closes.**")
    m = re.search(r"```bash\n(.*?)```", sec, re.S)
    return m.group(1).replace("\\\n", " ") if m else ""


def filing_problems(texts):
    block = filing_block(texts)
    if not block:
        return ["no filing block"]
    out = []
    adds = [flat(x) for x in block.splitlines() if x.strip().startswith("$WI add")]
    if len(adds) != 4:
        return [f"{len(adds)} adds, not four"]
    for kind, add in zip(KINDS, adds):
        for part in ("--parent <U>", "--tag foundation-phase", "--ref <series path>",
                     f'--desc "foundation <slug>: {kind}"'):
            if part not in add:
                out.append(f"{kind}: no {part}")
        if kind in DEPS and f"--dep {DEPS[kind]}" not in add:
            out.append(f"{kind}: no --dep {DEPS[kind]}")
        if kind == "discovery" and "--dep" in add:
            out.append("discovery with a dep")
    if "$WI set <U> deps <its deps>,<plan item>" not in block:
        out.append("no U deps line")
    if "$WI note" in block:
        out.append("a note in the filing block")
    return out


# ---- the U sites: tag and ref only ------------------------------------------------------

U_SITES = {
    # site: (file, start, end)
    "dev-cycle redirect": (DC, "**The redirect**", "3. **Resolve the ten bindings**"),
    "librarian Intake": (L_SKILL, "A request for a foundation", "2. **Peer requests.**"),
    "foundation Step 0": (F_SKILL, "2. **The item.**", "3. **The series.**"),
    "state.md U": (STATE, "- **The umbrella U**", "- **Claim** U"),
}


def site_problems(texts):
    out = []
    for site, (f, start, end) in U_SITES.items():
        body = flat(between(texts[f], start, end))
        if "--tag foundation-phase" not in body and \
                "tags <its tags>,foundation-phase" not in body:
            out.append(f"{site}: no tag")
        if "$WI note" in body or '--desc "foundation' in body:
            out.append(f"{site}: writes a foundation line")
    return out


def all_problems(texts):
    return (present_problems(texts) + order_problems(texts) + filing_problems(texts)
            + site_problems(texts))


def with_file(texts, f, s):
    out = dict(texts)
    out[f] = s
    return out


class TestClean(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.texts = load()

    def test_every_phrase_stands(self):
        self.assertEqual(present_problems(self.texts), [])

    def test_orders(self):
        self.assertEqual(order_problems(self.texts), [])

    def test_filing_block(self):
        self.assertEqual(filing_problems(self.texts), [])

    def test_u_sites(self):
        self.assertEqual(site_problems(self.texts), [])

    def test_scopes_found(self):
        for name, (start, end) in SCOPES.items():
            if name == "older":
                continue
            with self.subTest(name):
                hits = [f for f in FILES if start in self.texts[f]]
                self.assertTrue(hits, f"scope {name} not found")


class TestMutants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.texts = load()

    def test_each_phrase(self):
        for key, f, scope, phrase, mut in PRESENT:
            old, new = mut if mut else (phrase, "")
            with self.subTest(key):
                region = scoped(self.texts, f, scope)
                mutated_region = mutate(region, old, new)
                texts = with_file(self.texts, f, self.texts[f].replace(
                    region, mutated_region, 1))
                self.assertIn(key, present_problems(texts))

    def test_each_retired_phrase_restored(self):
        for key, f, scope, phrase in ABSENT:
            with self.subTest(key):
                region = scoped(self.texts, f, scope)
                texts = with_file(self.texts, f, self.texts[f].replace(
                    region, region + "\n" + phrase + "\n", 1))
                self.assertIn(key, present_problems(texts))

    def test_frame_note_moved_first(self):
        s = mutate(self.texts[DC], "On its answer, in order: file the phase",
                   "On its answer, in order: `$WI note U` first, then file the phase")
        self.assertIn("the Frame's note before the filing",
                      order_problems(with_file(self.texts, DC, s)))

    def test_frame_order_swapped(self):
        s = mutate(self.texts[DC], "park the provisional features", "PARK")
        s = mutate(s, "set U's deps", "park the provisional features")
        s = s.replace("PARK", "set U's deps")
        self.assertIn("the Frame's order", order_problems(with_file(self.texts, DC, s)))

    def test_adopt_line_moved_first(self):
        s = mutate(self.texts[STATE], "4. **Write U's line last**", "4. **Then**")
        s = mutate(s, "1. **Raise only what is unrecorded.**",
                   "1. **Write U's line last**. **Raise only what is unrecorded.**")
        self.assertIn("the adopt path's order", order_problems(with_file(self.texts, STATE, s)))

    def test_reopen_claim_before_key(self):
        s = self.texts[STATE]
        note = '  $WI note <reopen id> -- "reopened by decision N on <phase item>"\n'
        claim = "  $WI claim <reopen id>\n"
        self.assertIn(note + claim, s)
        texts = with_file(self.texts, STATE, s.replace(note + claim, claim + note, 1))
        self.assertIn("the reopen filing's order", order_problems(texts))

    def test_reopen_rows_swapped(self):
        s = mutate(self.texts[STATE], "| R3 |", "| RX |")
        s = mutate(s, "| R4 |", "| R3 |").replace("| RX |", "| R4 |")
        self.assertIn("the reopen rows' order", order_problems(with_file(self.texts, STATE, s)))

    def test_filing_mutants(self):
        s = self.texts[STATE]
        for name, (old, new) in {
            "a dep dropped": ("--dep <requirements item>", ""),
            "a kind changed": ('--desc "foundation <slug>: architecture"',
                               '--desc "foundation <slug>: arch"'),
            "the tag dropped": ('--parent <U> --tag foundation-phase \\\n'
                                '      --desc "foundation <slug>: plan"',
                                '--parent <U> \\\n      --desc "foundation <slug>: plan"'),
            "U's deps dropped": ("$WI set <U> deps <its deps>,<plan item>", ""),
            "a note added": ("$WI set <U> deps <its deps>,<plan item>",
                             "$WI set <U> deps <its deps>,<plan item>\n  $WI note <U> -- x"),
        }.items():
            with self.subTest(name):
                self.assertIn(old, s)
                texts = with_file(self.texts, STATE, s.replace(old, new, 1))
                self.assertNotEqual(filing_problems(texts), [])

    def test_site_mutants(self):
        for site, (f, start, end) in U_SITES.items():
            with self.subTest(site):
                region = between(self.texts[f], start, end)
                m = re.search(pattern("--tag foundation-phase --ref <series path>"), region)
                self.assertIsNotNone(m, site)
                bad = region[:m.start()] + ('--tag foundation-phase --desc "foundation '
                                            '<slug>: umbrella" --ref <series path>') + \
                    region[m.end():]
                texts = with_file(self.texts, f, self.texts[f].replace(region, bad, 1))
                self.assertIn(f"{site}: writes a foundation line", site_problems(texts))


if __name__ == "__main__":
    unittest.main()
