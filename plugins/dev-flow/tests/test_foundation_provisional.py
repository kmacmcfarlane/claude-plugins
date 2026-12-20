"""Pre-filed features reconciled through the plan (work item 2db6, part F5).

Items filed before a foundation run starts that fall in the project's scope are parked as
provisional at the Frame (unasked only in a new repo or when the item names the project,
otherwise asked; a `doing` item only on a yes; never re-parked, the key noted instead), read
as sources in phase 1, and given exactly one outcome at gate G3 (reshape, replace or drop)
in the plan's Provisional reconciliation table. A reshape is a Features row whose Action is
`reshape <id>`: its item is named by its id in the one rule for how a row's item is found,
and is changed in place with `$WI set` (the description first, from a quoted heredoc, so
its summary ends with the `§ Features, F<n>` suffix; an exit 3 is named for a hand edit),
never filed twice; it unparks only an item parked with the key, keeps a grooming item's
questions, never runs on a done item or an id not in this store, and an exit 3 waits for a
hand edit with nothing closed. A replace or a drop is one `done --drop --note` write. A
reshaped item a hold blocks is groomed. Only a reopen's own `reshape <its item>` rows are
reshaped by R3 at a G3 re-run; a removed row stays the operator's call. dev-cycle's phase
brief names the provisional features in its `Provisional features:` line.

This test holds the text that says so, in the foundation skill's state, gates and artifacts
references, its SKILL.md, dev-cycle's Frame step and the README's catalog note, and checks
every field the reshape sets against the fields `wi set` accepts in the work-items plugin's
wi.py. Every check is proved by a mutant applied to an in-memory copy of the text. Standard
library only. Run from plugins/dev-flow:

    python3 -m unittest discover -s tests -q
"""
import re
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
SKILLS = PLUGIN / "skills"
REPO = PLUGIN.parent.parent
WI_PY = REPO / "plugins/work-items/skills/work-items/scripts/wi.py"

DC = "dev-cycle/SKILL.md"
BRIEF = "dev-cycle/references/agent-brief.md"
F_SKILL = "foundation/SKILL.md"
STATE = "foundation/references/state.md"
GATES = "foundation/references/gates.md"
ARTS = "foundation/references/artifacts.md"
README = "../../../README.md"
FILES = [DC, BRIEF, F_SKILL, STATE, GATES, ARTS, README]


# The README and wi.py sit outside this plugin: a copy of the plugin alone (kit-dev's
# standalone test) has neither, and their checks are skipped there.
HAS_README = (SKILLS / README).is_file()
HAS_WI = WI_PY.is_file()


def load():
    return {f: (SKILLS / f).read_text(encoding="utf-8") if (SKILLS / f).is_file() else ""
            for f in FILES}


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


SCOPES = {
    "prov": ("## Provisional features", "## Landing\n"),
    "reshape": ("- **Reshape.** A row whose Action", "- **Awaiting a hand edit** —"),
    "replace": ("- **Replace and drop**", "**At a G3 re-run**"),
    "handedit": ("- **Awaiting a hand edit** —", "- **Replace and drop**"),
    "rows": ("## Finding the place", "## Reopens"),
    "dcloop": ("2. **The loop.**", "3. **The Frame** (row 0)"),
    "dcclose": ("5. **The foundation close", "6. **"),
    "fplan": ("## Foundation plan variant", "## Foundation landing variant"),
    "phasestep": ("- **A phase step**", "- **A landing step**"),
    "block": ("## The Foundation block", "## Finding the place"),
    "found": ("- **How a row's item is found**", "- **After gate G3 is approved**"),
    "filing": ("- **After gate G3 is approved**", "- **After an adopt**"),
    "afteradopt": ("- **After an adopt**", "- **A filing cut short.**"),
    "cutshort": ("- **A filing cut short.**", "- **A moved series past G3.**"),
    "later": ("- **After a later reopen**", "With no store, the Foundation block"),
    "reopens": ("## Reopens", "## The work item"),
    "adopt": ("**The adopt path**", "**Only at a phase boundary.**"),
    "older": ("## Older series", "**Adoption.**"),
    "adoption": ("**Adoption.**", "\x00"),
    "g1": ("**Gate G1 — requirements**", "**Gate G2 — architecture**"),
    "g3": ("**Gate G3 — the phased plan**", "**The lite size**"),
    "set": ("## The set", "## Templates"),
    "features": ("Phase 3, in the plan serial", "## Landing map"),
    "fstep0": ("## Step 0 — Frame", "## Step 1 — Discovery"),
    "fstep2": ("## Step 2 — Requirements", "## Step 3 — Architecture"),
    "fstep4": ("## Step 4 — Phased plan", "## Step 5 — File the work"),
    "fstep5": ("## Step 5 — File the work", "## Step 6 — Report"),
    "freport": ("## Step 6 — Report", "## The gates"),
    "forch": ("## Running under an orchestrator", "## Composition"),
    "rule3": ("3. **The Frame** (row 0)", "4. **The cap, per pair.**"),
    "readme": ("| `dev-flow` |", "\n"),
}


def scoped(texts, f, scope):
    s = texts[f]
    return between(s, *SCOPES[scope]) if scope else s


KEY = "provisional: filed before foundation <slug>; reconciled at gate G3 (<plan item>)"

# (key, file, scope, phrase, mutant (old, new) or None for the phrase dropped)
PRESENT = [
    # state: what a provisional feature is, its key and the block's list
    ("prov: defined", STATE, "prov",
     "A **provisional feature** is an item filed before the run that the run reconciles at "
     "gate G3", None),
    ("prov: not the run's own", STATE, "prov",
     "not one of this run's own (U, its phase items, a reopen)", None),
    ("prov: the key", STATE, "prov", "```text\n" + KEY + "\n```", None),
    ("prov: the key is a reason or a note", STATE, "prov",
     "is its `parked:` reason or a Notes line", None),
    ("prov: the key a second source", STATE, "prov",
     "the key is the second source, so a run that dies between a park and the first serial "
     "finds them again", None),
    ("block: the Provisional list", STATE, "block", "### Provisional\n- 5e6f parked", None),
    ("block: its line form", STATE, "block", "one line each, `<id> parked <YYYY-MM-DD>`",
     None),
    ("block: carried forward", STATE, "block",
     "carried forward whole on every regeneration (§ Provisional features)", None),
    ("block: the planner writes it", STATE, "block",
     "Under an orchestrator the planner writes it from the ids its brief names.", None),
    # state: at the Frame
    ("Frame: unasked only in a new repo or named", STATE, "prov",
     "**Parked unasked** only in a new repo (no commit before the run's first serial, or "
     "created by the create-repo skill for this thread), or when the item itself names the "
     "project", (", or when the item itself names the project", "")),
    ("Frame: the unasked list shown", STATE, "prov",
     "The parked-unasked list is shown for correction: under an orchestrator in the Frame "
     "decision; standalone in the run's first gate decision (gate G0's, or with discovery "
     "waived or in a lite run, the first gate the run has)",
     (" (gate G0's, or with discovery waived or in a lite run, the first gate the run has)",
      " (gate G0's)")),
    ("Frame: asked otherwise", STATE, "prov",
     "**Asked** otherwise, in the Frame question (standalone) or the Frame decision (under "
     "an orchestrator), and parked only on a yes", None),
    ("Frame: doing only on a yes", STATE, "prov",
     "**An item someone holds** (`doing`) is parked only on the operator's yes", None),
    ("Frame: never re-parked", STATE, "prov",
     "**Never re-parked.** `wi park` on a parked item overwrites its reason, so an item "
     "already parked keeps it and gains the key as a Notes line instead", None),
    ("Frame: the park", STATE, "prov", "$WI park <id> '" + KEY + "'", None),
    ("Frame: the note", STATE, "prov", "$WI note <id> -- '" + KEY + "'", None),
    ("Frame: the dep, deps kept", STATE, "prov", "$WI set <id> deps <its deps>,<plan item>",
     ("<its deps>,<plan item>", "<plan item>")),
    ("Frame: idempotent", STATE, "prov",
     "so a Frame that re-runs after a death repeats nothing", None),
    ("sources: read in phase 1", STATE, "prov",
     "**Read as sources.** Phase 1 reads each provisional item's body: operator words in it "
     "are quoted with the source `item <id>`, or held", None),
    # state: the three outcomes and the note
    ("G3: one outcome each", STATE, "prov",
     "gives each provisional item exactly one outcome, approved with G3", None),
    ("outcome: reshape", STATE, "prov",
     "**reshape** — the item is kept as one Features row, whose Action is `reshape <id>`",
     None),
    ("outcome: replace", STATE, "prov",
     "**replace** — the item is dropped for one or more `add` rows", None),
    ("outcome: drop", STATE, "prov", "**drop** — the item is dropped, Why saying why", None),
    ("the reconciliation note", STATE, "prov",
     "**reconciliation note**, `foundation <slug> gate G3: <reshape F<n> | replace by <ids> | "
     "drop — <why>>`", None),
    ("a noted item is reconciled", STATE, "prov",
     "An item carrying its note is reconciled, and a resume never carries its outcome out "
     "again.", None),
    # state: the reshape
    ("reshape: in place, never twice", STATE, "reshape",
     "changes its item in place, never filed twice, from the row's filing columns", None),
    ("reshape: the description on stdin", STATE, "reshape", "$WI set <id> desc - <<'DESC'",
     ("<<'DESC'", "<<DESC")),
    ("reshape: the suffix written", STATE, "reshape",
     "<Acceptance, with its ids>. test plan: <series path> § Features, F<n>\n  DESC", None),
    ("reshape: unpark", STATE, "reshape", "$WI unpark <id>\n", None),
    ("reshape: title", STATE, "reshape", "$WI set <id> title '<Title>'", None),
    ("reshape: name", STATE, "reshape", "$WI set <id> short_display_name '<Name>'", None),
    ("reshape: type", STATE, "reshape", "$WI set <id> type <Type>", None),
    ("reshape: priority", STATE, "reshape", "$WI set <id> priority <Priority>", None),
    ("reshape: parent", STATE, "reshape", "$WI set <id> parent <U>", None),
    ("reshape: deps", STATE, "reshape", "$WI set <id> deps <each entry in Deps", None),
    ("reshape: the note", STATE, "reshape",
     "$WI note <id> -- \"foundation <slug> gate G3: reshape F<n>\"", None),
    ("reshape: unpark only while parked", STATE, "reshape",
     "`$WI unpark` only while the item is parked", None),
    ("reshape: no deps cleared", STATE, "reshape",
     "a row with no Deps clears them with `$WI set <id> deps ''`", None),
    ("reshape: found by its suffix too", STATE, "reshape",
     "Afterwards its summary ends with `§ Features, F<n>`, so § The work item, How a row's "
     "item is found, finds it by its suffix too", None),
    ("reshape: description first", STATE, "reshape",
     "The description goes first, so a refusal leaves the item as it was", None),
    ("reshape: exit 3 a hand edit", STATE, "reshape",
     "when `set desc` exits 3", None),
    ("reshape: the Report names it", STATE, "reshape",
     "the Report names `reshape needs a hand edit (item <id>)`, the rest of its reshape is "
     "not run, and nothing works around it", (", and nothing works around it", "")),
    ("reshape: the format pointer", STATE, "reshape",
     "the work-items plugin's `work-items` skill's `references/format.md` § Replacing the "
     "description", None),
    # state: replace and drop
    ("replace: after the last row", STATE, "replace",
     "after the last row is filed (a replace names the new ids)", None),
    ("replace: one write", STATE, "replace", "so the close and its note never part", None),
    ("replace: its command", STATE, "replace",
     "$WI done <id> --drop --note \"foundation <slug> gate G3: replace by <ids>\"", None),
    ("drop: its command", STATE, "replace",
     "$WI done <id> --drop --note \"foundation <slug> gate G3: drop — <why>\"", None),
    # state: a reopen's revised row reshaped at a G3 re-run
    ("re-run: Action reshape on a revised row", STATE, "prov",
     "a revised row whose item is still open may be written in the reopen's own serial with "
     "Action `reshape <its item>`", None),
    ("re-run: only the reopen's own rows", STATE, "prov",
     "Only those rows are reshaped there: a `reshape <id>` row of an earlier serial was "
     "carried out at its own filing and is never run again", None),
    ("re-run: R3 reshapes it", STATE, "prov",
     "R3 reshapes the item by the commands above, its note `foundation <slug> gate G3: "
     "reshape F<n> after <reopen serial>`", None),
    ("re-run: never a done item", STATE, "prov",
     "An item done by then is never reshaped: the Report names it", None),
    ("not here: named, nothing runs", STATE, "prov",
     "an id that names no item in this store (`$WI show <id>` exits 2; in a moved series, an "
     "old repo's item, named `<old-repo>:<id>`", None),
    ("not here: the Report line", STATE, "prov",
     "`reshape | replace | drop not run: <id> is not in this store`, and nothing runs on it",
     None),
    ("not open: never reshaped", STATE, "prov",
     "an item done or dropped is named the same way, `… not run: item <id> is <status>`, and "
     "is never reshaped", None),
    ("grooming: asked, noted, never parked", STATE, "prov",
     "**An item in grooming** is asked about the same way, and on a yes gains the key as a "
     "Notes line and is never parked", None),
    ("unpark: only with the key as reason", STATE, "reshape",
     "`$WI unpark` only while the item is parked with the key as its reason", None),
    ("unpark: another reason stays parked", STATE, "reshape",
     "an item parked for another reason stays parked, its other writes run, and the Report "
     "names it `reshaped, left parked: item <id> (<its parked: reason>)`", None),
    ("unpark: grooming kept", STATE, "reshape",
     "an item in grooming keeps its status and its questions", None),
    ("hand edit: the marker", STATE, "handedit",
     "$WI note <id> -- \"awaiting a hand edit: <slug> F<n> reshape[ after <reopen serial>] "
     "(set desc exit 3)\"", None),
    ("hand edit: the handoff names every waiting item", STATE, "handedit",
     "$WI handoff <U | R> --next \"awaiting a hand edit: <for each item still awaiting: <id> "
     "(F<n>), first paragraph", None),
    ("hand edit: the exact first paragraph", STATE, "handedit",
     "first paragraph '<Acceptance, with its ids>. test plan: <series path> § Features, "
     "F<n>'", None),
    ("hand edit: the record kept below", STATE, "handedit",
     "write that first paragraph, the record kept below it", None),
    ("hand edit: the handoff written from the test", STATE, "handedit",
     "**The handoff.** `wi handoff --next` replaces the line, so it is written in one place, "
     "from the test, by whichever reader meets an item awaiting: rows 4a and 14a under the "
     "`dev-cycle` skill's loop and step 6 on a standalone run write it on U, and R4 on R",
     None),
    ("hand edit: each entry's done line", STATE, "handedit",
     "§ Features, F<n>', then note 'hand edit done: <slug> F<n> reshape[ after <reopen "
     "serial>]'; joined by ' | '>", None),
    ("step 6: writes U's handoff, points to it", STATE, "filing",
     "instead this step writes U's handoff (§ Provisional features, Awaiting a hand edit, The "
     "handoff), the Report takes its waiting form", None),
    ("Report: the waiting heading", F_SKILL, "freport",
     "reports the same shape under the heading `## foundation awaiting a hand edit`", None),
    ("Report: Next names the hand edit", F_SKILL, "freport",
     "- hand-edit <each item awaiting>, as U's handoff says, then /dev-flow:foundation <slug>",
     None),
    ("hand edit: an exit 3 writes only the marker", STATE, "handedit",
     "An exit 3 writes the first on the item, and nothing else", None),
    ("hand edit: the one test, its readers", STATE, "handedit",
     "the one test every reader applies: step 2 on a resume, step 5, a filing cut short and "
     "step 6", None),
    ("hand edit: the test", STATE, "handedit",
     "An item is **awaiting a hand edit** while it carries an `awaiting a hand edit: <key>` "
     "Notes line with no later `hand edit done: <key>` line for the same key", None),
    ("hand edit: skipped while awaiting", STATE, "handedit",
     "While an item is awaiting, its reshape is skipped: no `set desc`, no second marker, "
     "and nothing closes", None),
    ("hand edit: from unpark on", STATE, "handedit",
     "Once the done line is there, its reshape runs from `$WI unpark` on, and `set desc` "
     "never runs again for that key", None),
    ("hand edit: no lead text", STATE, "handedit",
     "Neither line begins with the reconciliation note's text.", None),
    ("step 6: waits for a hand edit", STATE, "filing",
     "None of this runs while an item is awaiting a hand edit", None),
    ("step 5: an awaiting item skipped", STATE, "filing",
     "unless it is awaiting a hand edit (§ Provisional features, Awaiting a hand edit), "
     "which is skipped", None),
    ("cut short: an awaiting item skipped", STATE, "cutshort",
     "skipping an item awaiting a hand edit", None),
    ("reshape: the test first", STATE, "reshape",
     "which every resume applies first", None),
    ("row 4a: lite waits", STATE, "rows",
     "| 4a | lite, `G3 passed`, the foundation item not done, and an item awaiting a hand "
     "edit", None),
    ("row 14a: full waits", STATE, "rows",
     "| 14a | full, `G3 passed`, the foundation item not done, and an item awaiting a hand "
     "edit", None),
    ("rows: the run ends on U's handoff", STATE, "rows",
     "awaiting a hand edit: nothing runs but U's handoff, rewritten from the test to name "
     "every item still awaiting (§ Provisional features, Awaiting a hand edit); the run ends "
     "there |\n| 15 |", None),
    ("row 4a: the handoff rewritten", STATE, "rows",
     "the run ends there |\n| 5 |", None),
    ("R4: R's handoff rewritten", STATE, "reopens",
     "R's handoff is rewritten from the test to name every item still awaiting", None),
    ("dev-cycle loop: every waiting item", DC, "dcloop",
     "runs but U's handoff, rewritten to name every item still awaiting", None),
    ("dev-cycle loop: ends while awaiting", DC, "dcloop",
     "that table says finished, or awaiting a hand edit (its rows 4a and 14a", None),
    ("dev-cycle close: none while awaiting", DC, "dcclose",
     "neither closes while an item is awaiting a hand edit", None),
    ("step 3: grooming questions kept", STATE, "filing",
     "an item already in grooming keeps its questions, `$WI groom <feature-id> \"<its "
     "grooming text>; <the hold>\"`", None),
    ("step 3: a parked item named with its hold", STATE, "filing",
     "An item § Provisional features left parked stays parked, and the Report names it with "
     "its hold.", None),
    ("R3: a parked item exempt", STATE, "reopens",
     "(an item left parked is exempt, as in step 3: R4's Report names it with its hold)",
     None),
    ("R4: no close while awaiting", STATE, "reopens",
     "close (none while an item R3 reshaped is awaiting a hand edit", None),
    ("R4: removed rows still named", STATE, "reopens",
     "and each removed row `removed, drop pending (item <id>)`", None),
    ("R4: a done item named", STATE, "reopens",
     "each whose item is closed (done or dropped) `reshape not run: item <id> is <status>`",
     None),
    ("later: a done item named", STATE, "later",
     "one whose item is closed (done or dropped) `reshape not run: item <id> is <status>`",
     None),
    ("step 3: a hold appended once", STATE, "filing",
     "An item whose grooming text already holds the hold is left as it is, so a resume "
     "never appends it twice.", None),
    ("step 3: filed or reshaped, groomed", STATE, "filing",
     "3. Put each row's item that a hold blocks, filed or reshaped, to `$WI groom", None),
    ("R3: groomed, filed or reshaped", STATE, "reopens",
     "or a row's item it filed or reshaped that a hold blocks and whose grooming text does "
     "not yet hold the hold",
     None),
    ("later: a reshaped row groomed", STATE, "later",
     "and groomed by step 3 when a hold blocks it. At", None),
    ("found: an unknown id never filed", STATE, "found",
     "an id that names no item in this store gives it none, and the row is named in the "
     "Report, never filed", None),
    ("step 5: never a reshape row filed", STATE, "filing",
     "(never a `reshape <id>` row, named in the Report instead)", None),
    ("brief: the provisional line", BRIEF, "fplan",
     "Provisional features: <each `<id> parked <YYYY-MM-DD>` | none>. Write them as the "
     "block's Provisional list", None),
    ("dispatch: the brief names them", DC, "phasestep",
     "in its `Provisional features:` line, every provisional feature the Frame parked or "
     "noted, or `none`", None),
    ("re-run: no longer pending", STATE, "prov", "the row is reshaped, no longer pending",
     None),
    ("re-run: drop pending stays the operator's", STATE, "prov",
     "a `removed, drop pending` row stays the operator's call", None),
    ("R3: only the reopen's own reshape rows", STATE, "reopens",
     "or a row the reopen's own serial writes as `reshape <its item>` whose open item holds "
     "no reshape note for this re-run and is not awaiting a hand edit", None),
    ("R4: only the rows R3 did not reshape", STATE, "reopens",
     "names each revised row R3 did not reshape whose item is open `revised, reshape "
     "pending`", None),
    ("later: a reshape row reshaped by R3", STATE, "later",
     "one the reopen's serial writes with Action `reshape <its item>` is reshaped by R3",
     None),
    ("later: pending only the rest", STATE, "later",
     "the Report names every revised row R3 did not reshape whose item is open `revised, "
     "reshape pending`", None),
    # state: the one rule and the filing
    ("found: a reshape row named by id", STATE, "found",
     "A row whose Action is `reshape <id>` has that item, `<id>`, named by its id, whatever "
     "its state", None),
    ("step 2: a reshape row never added", STATE, "filing",
     "A row whose Action is `reshape <id>` is never added: its item is changed in place, in "
     "the table's order", None),
    ("step 2: replace and drop after the last row", STATE, "filing",
     "After the last row, each provisional item the reconciliation replaces or drops is "
     "closed", None),
    ("step 5: an unreconciled item carried out", STATE, "filing",
     "A provisional item with no reconciliation note is carried out now", None),
    ("cut short: unreconciled items carried out", STATE, "cutshort",
     "carrying out each provisional item's outcome that has no reconciliation note yet",
     None),
    ("after an adopt: left parked", STATE, "afteradopt",
     "Each provisional feature stays parked, gaining `$WI note <id> -- \"foundation <slug> "
     "gate G0: adopted <what>; left parked\"`", None),
    ("after an adopt: the Report lists them", STATE, "afteradopt",
     "the Report names the adopted tool and the provisional features left parked", None),
    ("adopt path: parks them", STATE, "adopt",
     "Then the provisional features are parked or recorded (§ Provisional features, At the "
     "Frame).", None),
    ("older: an upgraded run parks them", STATE, "older",
     "**Provisional features.** A run not past G3 that upgrades parks or records its "
     "provisional features on the adopt path", None),
    ("older: past G3 left alone", STATE, "older", "one past G3 is left as it is.", None),
    ("adoption: never re-parked, pointed", STATE, "adoption",
     "are recorded as provisional, never re-parked (§ Provisional features, At the Frame)",
     None),
    # gates
    ("G1: provisional words quoted or held", GATES, "g1",
     "Every provisional item's operator words are quoted with their source (`item <id>`), or "
     "held", None),
    ("G3: a reshape row's own item exempt", GATES, "g3",
     "A `reshape <id>` row's own item, `<id>`, is never its duplicate", None),
    ("G3: a replaced item exempt", GATES, "g3",
     "nor is a provisional item the reconciliation replaces with that row", None),
    ("G3: one outcome each", GATES, "g3",
     "Every provisional item in the block's Provisional list has exactly one outcome in the "
     "plan's Provisional reconciliation table", None),
    ("G3: a reshape names its row", GATES, "g3",
     "a reshape names the one row whose Action is `reshape <its id>`", None),
    ("G3: a replace names its rows", GATES, "g3", "a replace the `add` rows it becomes",
     None),
    ("G3: a reshape row names an open provisional item", GATES, "g3",
     "Every `reshape <id>` row names an open item that is provisional, or at a G3 re-run a "
     "revised row's own item.", None),
    # artifacts
    ("artifacts: the set row", ARTS, "set",
     "| Provisional reconciliation | core when the block lists provisional features | 3 |",
     None),
    ("artifacts: Action reshape", ARTS, "features",
     "**Action** is `add`, or `reshape <id>` for a provisional item the row keeps, or at a G3 "
     "re-run for a revised row's own item, written in the reopen's serial, changed in place "
     "and never filed twice", None),
    ("artifacts: the table", ARTS, "features",
     "## Provisional reconciliation   (or one line: no provisional features)\n"
     "| Item | Outcome | Into | Why |", None),
    ("artifacts: its columns", ARTS, "features",
     "**Outcome**, `reshape`, `replace` or `drop`; **Into** names the `F<n>` row a reshape "
     "keeps it as, or the rows a replace becomes", None),
    # foundation SKILL.md
    ("Step 0: pre-filed features", F_SKILL, "fstep0",
     "9. **Pre-filed features.** With a store, find the open items filed before the run "
     "that fall in the project's scope", None),
    ("Step 0: the pointer", F_SKILL, "fstep0",
     "to be reconciled at gate G3 (`references/state.md` § Provisional features)", None),
    ("Step 2: read as a source", F_SKILL, "fstep2",
     "Read each provisional feature as a source: operator words in it are quoted with the "
     "source `item <id>`", None),
    ("Step 4: the reconciliation table", F_SKILL, "fstep4",
     "the Provisional reconciliation table, one outcome per provisional feature (reshape, "
     "replace or drop)", None),
    ("Step 5: reshaped in place", F_SKILL, "fstep5",
     "each `reshape <id>` row changing its item in place and each replaced or dropped "
     "provisional feature closed", None),
    ("Report: the Provisional line", F_SKILL, "freport",
     "**Provisional:** <n reshaped, n replaced, n dropped; each `reshape needs a hand edit "
     "(item <id>)`, `reshaped, left parked` and `not run` line | left parked (adopted) | "
     "none>", None),
    ("orchestrated: the orchestrator parks", F_SKILL, "forch",
     "parks the provisional features", None),
    ("orchestrated: the Provisional list from the brief", F_SKILL, "forch",
     "fill each phase row's Item cell and the block's Provisional list from it", None),
    # dev-cycle's Frame
    ("rule 3: the unasked list for correction", DC, "rule3",
     "the pre-filed candidates to ask about, and the ones it parks unasked, for correction",
     None),
    ("rule 3: the pointer", DC, "rule3",
     "park the provisional features (the `foundation` skill's `references/state.md` "
     "§ Provisional features)", None),
    ("rule 3: the parking re-runs", DC, "rule3",
     "the parking re-runs with the filing, idempotent by its key", None),
    # README
    ("README: the catalog note", README, "readme",
     "parks features filed before it as provisional and reconciles them at the plan gate",
     None),
]

# (key, file, scope, phrase that must stay out; the mutant appends it to the scope)
ABSENT = [
    ("the reshape never adds", STATE, "reshape", "$WI add"),
    ("the reshape never re-parks", STATE, "reshape", "$WI park"),
    ("the reshape's description never an argument", STATE, "reshape", "desc \"<Acceptance"),
    ("replace and drop never two writes", STATE, "replace", "$WI note <id>"),
    ("the marker never a reconciliation note", STATE, "handedit",
     "$WI note <id> -- \"foundation <slug> gate G3: awaiting"),
    ("no second waiting definition", STATE, "handedit",
     "The reshape awaits a hand edit while"),
    ("no set desc re-run after the edit", STATE, "handedit", "set desc` runs again"),
    ("no grooming text lost", STATE, "filing",
     "an item already in grooming is groomed again with the hold alone"),
    ("no hold appended on every resume", STATE, "filing",
     "each resume appends the hold again"),
    ("no handoff entry without its done line", STATE, "handedit",
     "then note 'hand edit done: <its key>' on it"),
    ("no second handoff template in step 6", STATE, "filing", "$WI handoff <U> --next \"awaiting"),
    ("no handoff at the exit 3", STATE, "handedit",
     "An exit 3 writes the first on the item, and a handoff"),
    ("no done-only closed rows", STATE, "reopens", "each whose item is done `reshape not run"),
    ("no unpark of any parked item", STATE, "reshape",
     "`$WI unpark` only while the item is parked;"),
    ("no R3 on every reshape row", STATE, "reopens",
     "or a row whose Action is `reshape <id>` whose item lacks"),
    ("no drop of a removed row unasked", STATE, "prov", "removed, drop pending` row is dropped"),
    ("no re-park of a parked item", STATE, "prov", "re-park it"),
    ("no every-revised-row pending in R4", STATE, "reopens",
     "names each revised row `revised, reshape pending`"),
]


def wi_fields():
    """The fields `wi set` accepts: wi.py's FIELD_ORDER, plus `desc`, which it handles
    before the front-matter check."""
    src = WI_PY.read_text(encoding="utf-8")
    m = re.search(r"^FIELD_ORDER = \[(.*?)\]", src, re.S | re.M)
    fields = set(re.findall(r'"(\w+)"', m.group(1))) if m else set()
    if re.search(r'field == "desc"', src):
        fields.add("desc")
    return fields - {"id", "created"}


NEEDED = {"desc", "title", "short_display_name", "type", "priority", "parent", "deps"}


def reshape_fields(texts):
    m = re.search(r"```bash\n(.*?)```", scoped(texts, STATE, "reshape"), re.S)
    return re.findall(r"\$WI set <id> (\w+) ", m.group(1)) if m else []


def first(s, phrase):
    m = re.search(pattern(phrase), s)
    return m.start() if m else -1


def problems(texts, fields=None):
    out = []
    for key, f, scope, phrase, _ in PRESENT:
        if f == README and not HAS_README:
            continue
        if flat(phrase) not in flat(scoped(texts, f, scope)):
            out.append(key)
    for key, f, scope, phrase in ABSENT:
        if flat(phrase) in flat(scoped(texts, f, scope)):
            out.append(key)
    got = reshape_fields(texts)
    if set(got) != NEEDED or len(got) != len(set(got)):
        out.append("the reshape's fields")
    if (HAS_WI or fields is not None) and not set(got) <= (
            wi_fields() if fields is None else fields):
        out.append("a field wi set refuses")
    block = scoped(texts, STATE, "reshape")
    d, n = first(block, "$WI set <id> desc -"), first(block, "$WI note <id> --")
    others = [first(block, "$WI set <id> " + x) for x in NEEDED - {"desc"}]
    others.append(first(block, "$WI unpark <id>"))
    if not (d >= 0 and n >= 0 and all(d < o < n for o in others)):
        out.append("the reshape's order")
    return out


def with_file(texts, f, s):
    out = dict(texts)
    out[f] = s
    return out


class TestClean(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.texts = load()

    def test_no_problems(self):
        self.assertEqual(problems(self.texts), [])

    def test_scopes_found(self):
        for name, (start, end) in SCOPES.items():
            if name == "readme" and not HAS_README:
                continue
            with self.subTest(name):
                hits = [f for f in FILES if start in self.texts[f]
                        and (end == "\x00" or end in self.texts[f])]
                self.assertTrue(hits, f"scope {name} not found")

    @unittest.skipUnless(HAS_WI, "wi.py is not beside this plugin")
    def test_wi_accepts_every_needed_field(self):
        self.assertTrue(NEEDED <= wi_fields(), NEEDED - wi_fields())


class TestMutants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.texts = load()

    def edit(self, f, scope, old, new):
        region = scoped(self.texts, f, scope)
        return with_file(self.texts, f, self.texts[f].replace(
            region, mutate(region, old, new), 1))

    def test_each_phrase(self):
        for key, f, scope, phrase, mut in PRESENT:
            if f == README and not HAS_README:
                continue
            old, new = mut if mut else (phrase, "")
            with self.subTest(key):
                self.assertIn(key, problems(self.edit(f, scope, old, new)))

    def test_each_absent_phrase_restored(self):
        for key, f, scope, phrase in ABSENT:
            with self.subTest(key):
                region = scoped(self.texts, f, scope)
                texts = with_file(self.texts, f, self.texts[f].replace(
                    region, region + "\n" + phrase + "\n", 1))
                self.assertIn(key, problems(texts))

    @unittest.skipUnless(HAS_WI, "wi.py is not beside this plugin")
    def test_a_field_wi_refuses(self):
        texts = self.edit(STATE, "reshape", "$WI set <id> type <Type>",
                          "$WI set <id> kind <Type>")
        self.assertIn("a field wi set refuses", problems(texts))

    @unittest.skipUnless(HAS_WI, "wi.py is not beside this plugin")
    def test_wi_without_desc(self):
        self.assertIn("a field wi set refuses",
                      problems(self.texts, wi_fields() - {"desc"}))

    def test_a_field_left_out(self):
        texts = self.edit(STATE, "reshape", "$WI set <id> priority <Priority>\n", "")
        self.assertIn("the reshape's fields", problems(texts))

    def test_description_not_first(self):
        texts = self.edit(STATE, "reshape", "$WI unpark <id>\n", "")
        texts = with_file(texts, STATE, mutate(
            texts[STATE], "$WI set <id> desc - <<'DESC'",
            "$WI unpark <id>\n  $WI set <id> desc - <<'DESC'"))
        self.assertIn("the reshape's order", problems(texts))

    def test_note_not_last(self):
        texts = self.edit(STATE, "reshape",
                          "$WI note <id> -- \"foundation <slug> gate G3: reshape F<n>\"", "")
        texts = with_file(texts, STATE, mutate(
            texts[STATE], "$WI unpark <id>\n",
            "$WI unpark <id>\n  $WI note <id> -- \"foundation <slug> gate G3: reshape "
            "F<n>\"\n"))
        self.assertIn("the reshape's order", problems(texts))


if __name__ == "__main__":
    unittest.main()
