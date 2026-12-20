"""The foundation's landings (work item 2db6, part F3).

Each approved phase lands its docs in the repo as a reviewed dev-cycle build, a landing step
of the foundation loop in U's record: the charter and `CLAIM.md` after gate G1, the
architecture docs and ADRs after gate G2, a lite run's docs after its one gate, a reopen's
touched docs through its own record (§ Reopens, R2). A landing pair is a build pair
(`target: full <U>:<step> <worktree>`, the `must-fix:` phase `build`, the build cap), its
worktree `<U>-<step>`, its close rule 5's (the Landed line right after `landed:`, then the
phase item done after the base checks and cleanup, in place of Step 5.5; nothing closed in
lite or a reopen). This test holds the text that says so: dev-cycle's landing step, rules
4, 5 and 7, the hand-off clause and Steps 3 and 5; resume's REMNANT, S7 and landing tail;
record-lines' landing pair; the landing brief and the review brief's landing checks; the
foundation skill's Landed list, § Finding the place rows 4, 10, 12 and 13 and what resolves
them, § Landing (scope, `CLAIM.md`, deferral), R2, the closes and the `Driver: session`
hand-over, the carried lines of an older series, gates, artifacts' Landing map, moves, and
the retirement of feature `F0` everywhere but § Older series.

Most checks are a phrase that must stand in a file (or one section of it); a few hold an
order or a phrase that must stay out. Every check is proved by a mutant applied to an
in-memory copy of the text. Standard library only. Run from plugins/dev-flow:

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
REVIEW = "dev-cycle/references/review-brief.md"
BIND = "dev-cycle/references/bindings.md"
F_SKILL = "foundation/SKILL.md"
STATE = "foundation/references/state.md"
GATES = "foundation/references/gates.md"
MOVES = "foundation/references/moves.md"
ARTS = "foundation/references/artifacts.md"
INV = "investigate/references/investigation-format.md"
FILES = [DC, RESUME, RECORD, BRIEF, REVIEW, BIND, F_SKILL, STATE, GATES, MOVES, ARTS, INV]
# Where `F0` may still be named: § Older series of state.md, and nowhere else.
F0_FILES = [DC, RESUME, RECORD, BRIEF, REVIEW, BIND, F_SKILL, STATE, GATES, MOVES, ARTS,
            "foundation/references/prompt-list.md", "foundation/references/retrofit.md"]


def load():
    names = set(FILES) | set(F0_FILES)
    return {f: (SKILLS / f).read_text(encoding="utf-8") for f in names}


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
    "rule2": ("2. **The loop.**", "3. **The Frame** (row 0)"),
    "rule4": ("4. **The cap, per pair.**", "5. **The foundation close.**"),
    "rule5": ("5. **The foundation close.**", "6. **Gate decisions on phase items.**"),
    "rule7": ("7. **The second `target:` writer**", "**At a `CLEAR`"),
    "clear": ("**At a `CLEAR`, or after a carry", "- **A feature in full mode:**"),
    "step3": ("## Step 3: Delegate", "## Step 4: Review"),
    "step5": ("## Step 5: Land", "## Step 6: Report"),
    "remnant": ("9. **REMNANT**", "10. **MERGED**"),
    "s7": ("| **S7** |", "| `CLEAR` | `STALE` | `UNDER` |"),
    "tail2": ("2. **Anything left?**", "3. **Checks on the base"),
    "tail5": ("5. **Clean up and close**", "## The GATE"),
    "what": ("## What to do", "## Verification"),
    "fpv": ("## Foundation plan variant", "## Foundation landing variant"),
    "flv": ("## Foundation landing variant", "## Review-mode fix variant"),
    "item9": ("<conditional — a build under a foundation", "## Checks — run all"),
    "planrev": ("**A foundation series** (its", "A `NEEDS_CHANGES` goes back to the plan"),
    "layers": ("# State across sessions", "## The series"),
    "series": ("## The series", "## The Foundation block"),
    "block": ("## The Foundation block", "## Finding the place"),
    "place": ("## Finding the place", "## Reopens"),
    "adopt": ("**The adopt path**", "**Only at a phase boundary.**"),
    "reopens": ("## Reopens", "## The work item"),
    "work_item": ("## The work item", "## Landing\n"),
    "landing": ("## Landing\n", "## Older series"),
    "older": ("## Older series", "\n## ZZZ"),
    "g1": ("**Gate G1 — requirements**", "**Gate G2 — architecture**"),
    "g2": ("**Gate G2 — architecture**", "**Gate G3 — the phased plan**"),
    "g3": ("**Gate G3 — the phased plan**", "**The lite size**"),
    "sec3": ("## 3. The operator's approval", "**Unattended runs.**"),
    "folded": ("**Folded or skipped:**", "## Templates"),
    "features": ("Phase 3, in the plan serial", "Each serial still follows"),
    "map": ("## Landing map", "\n## ZZZ"),
    "fstep2": ("## Step 2 — Requirements", "## Step 3 — Architecture"),
    "fstep3": ("## Step 3 — Architecture", "## Step 4 — Phased plan"),
    "fstep4": ("## Step 4 — Phased plan", "## Step 5 — File the work"),
    "fstep5": ("## Step 5 — File the work", "## Step 6 — Report"),
    "report": ("## Step 6 — Report", "## The gates"),
    "orch": ("## Running under an orchestrator", "## Composition"),
    "procedure": ("## The reopen procedure", "Under the claim convention"),
    "fseries": ("## Foundation series", "## Verification tiers"),
}


def scoped(texts, f, scope):
    s = texts[f]
    return between(s, *SCOPES[scope]) if scope else s


# The one sentence outside § Older series allowed to name `F0` (review 1, M1).
F0_RESOLVED = ("A series whose plan holds an `F0` (land the view) feature reads every landing "
               "resolved (§ Older series, Landings).")
CARRY = ("A carried finding is not acceptance a landing must meet: a landing renders the "
         "approved serials as they stand, and the next phase's plan pass fixes the finding")

# (key, file, scope, phrase, mutant (old, new) or None for the phrase dropped)
PRESENT = [
    # fix round 1 (review 1)
    ("M2: the plan's Acceptance only", DC, "clear",
     "(a) approve, the findings carried into the plan's Acceptance", None),
    ("M2: a landing copies no carried finding (SKILL)", DC, "clear",
     "a landing excepted, `references/agent-brief.md` § Foundation landing variant", None),
    ("M2: carried findings (brief)", BRIEF, "flv", CARRY, None),
    ("M2: no carried line in its Acceptance", BRIEF, "flv",
     "so its Acceptance copies no `findings: carried` line", None),
    ("M2: carried findings (review)", REVIEW, "item9", CARRY, None),
    ("M3: the item closed first", STATE, "landing",
     "the close comes first, so a line in the list always has its item closed", None),
    ("M4: leave the branch ends the run", DC, "rule5",
     "A standalone landing whose Land is `Leave the branch` ends the run there", None),
    ("M4: handoff naming the branch", DC, "rule5",
     "`$WI handoff <the step's item> --next` naming the branch (no item: none), then Step 6",
     None),
    ("M4: merged later resolves it", DC, "rule5",
     "once someone merges the branch, the merged-branch rule", None),
    ("L1: row 13 on the next run", STATE, "landing",
     "row 13 lands them on the loop's next run after the series has moved to the owning repo",
     None),
    ("M3: lite deferred docs land by row 4", STATE, "landing",
     "a lite run's deferred docs land by row 4 the same way", None),
    ("M3: row 4's deferred arm", STATE, "place",
     "or a `docs landing deferred` line with no `landed` line after it while the series lives "
     "in its owning repo", None),
    ("L2: not a reopen's (state)", STATE, "landing",
     "its own docs plus, except a reopen's, every doc set", None),
    ("L2: not a reopen's (brief)", BRIEF, "flv",
     "its own docs plus, except a reopen's, every deferred or carried doc set", None),
    ("L3: deferred docs, no item (tail 2)", RESUME, "tail2",
     "in lite, a reopen's record or the deferred docs landing, nothing", None),
    ("L3: deferred docs, no item (tail 5)", RESUME, "tail5",
     "in lite, a reopen's record or the deferred docs landing, nothing", None),
    ("L4: an old ADR's Status line", ARTS, "map",
     "A landed ADR file is never edited but for one line: its Status line, marked "
     "`superseded by ADR-<nnnn>`.", None),
    ("L5: a run begun under F2", STATE, "older",
     "A requirements item an earlier run closed at G1, with no Landed line for the charter, "
     "reads row 10 as due", None),
    ("L5: never a pair over it", STATE, "older",
     "a revise answer pending included, acts on that pair first and lands the charter only "
     "after its gate is answered and acted on, never writing a pair over it", None),
    ("rule 5: a done item not closed again", DC, "rule5", "unless it is already done", None),
    ("Report: reopen lines", F_SKILL, "report",
     "charter, architecture, docs or reopen <what>, with its merge sha", None),
    # fix round 2 (review 2)
    ("F-A: a moved series first", STATE, "place",
     "**A moved series.** Before any landing or filing row runs on a series moved here", None),
    ("F-A: past G3, the add", STATE, "place",
     "Past G3, that bullet's add. Before G3, U is added the same way, tag and ref, its first "
     "note `carried from <old-repo>:<id>`", None),
    ("M1: the U add before G3", STATE, "place",
     "$WI note <U> -- \"carried from <old-repo>:<id>\"", None),
    ("M1: phase items left to row 0", STATE, "place",
     "its phase items are left to row 0: U has no foundation line and the block no `G3 "
     "passed` line, so row 0's adopt path files them idempotently", None),
    ("M1: the re-file retired", STATE, "work_item",
     "the old repo's open items are dropped there with a note naming the move", None),
    ("M1: carried lines only where none", STATE, "adopt",
     "each passed gate G1 or G2 whose doc set has no line in the Landed list", None),
    ("M2: a fresh pair with no dispatch is mid-phase", STATE, "place",
     "a pair written for a revise or a closed reopen, with no dispatch in it yet.", None),
    ("L1: handoff naming the slug dispatch", STATE, "work_item",
     "while the Landed list still holds a `landing deferred` line, `$WI handoff <id> --next "
     "\"land the deferred docs: dispatch <slug> to dev-cycle in <future repo> once the series "
     "has moved\"`", None),
    ("L1: the format's dispatch line", INV, None,
     "after the move, dispatch the series slug to the `dev-cycle` skill in the new repo to "
     "land them", None),
    ("L2: S7 scoped to a phase pair", RESUME, "s7",
     "On a foundation record's phase pair (mode `plan`; that bullet's rule 1) S7 is the "
     "current pair's gate step", ("On a foundation record's phase pair (mode `plan`; that "
                                  "bullet's rule 1)", "On a foundation record (that bullet's rule 1)")),
    ("F-A: Item regenerated", STATE, "place",
     "`INDEX.md` is regenerated with the new `Item:`, and the run's record is that item's",
     None),
    ("F-A: store-less re-points", STATE, "place",
     "Store-less there is no item: the step only re-points the record", None),
    ("F-A: row 13 names it", STATE, "place",
     "land the deferred docs: the landing step `deferred-docs` (§ Landing), on a moved series "
     "after its item is resolved here (A moved series, below)", None),
    ("F-A: row 15 names it", STATE, "place",
     "full, `G3 passed`, the foundation item not done | the filing, at its first step not done "
     "(§ The work item, A filing cut short), on a moved series after its item is resolved here "
     "(A moved series, below)", None),
    ("F-A: the add is tagged", STATE, "work_item",
     "`$WI add` a new foundation item with `--tag foundation-phase --ref <series path>`", None),
    ("F-A: S7 pointer", RESUME, "s7",
     "a moved series with no item here takes that file's § Finding the place, A moved series",
     None),
    ("F-A: Step 0.2 pointer", DC, None,
     "a moved series whose `Item:` names no item here: the item the `foundation` skill's "
     "`references/state.md` § Finding the place, A moved series, resolves first", None),
    ("F-B: owning repo defined", STATE, "landing",
     "The series lives in its owning repo when its Confirmed Assumptions name no future repo",
     None),
    ("F-B: adopt path writes deferred", STATE, "adopt",
     "while the series does not live in its owning repo (§ Landing, A repo not yet created), "
     "`<charter | architecture> landing deferred (<future repo> not created)` instead", None),
    ("F-B: deferred docs step closes none", STATE, "landing",
     "(lite, store-less and the deferred docs step: nothing to close, rule 5)", None),
    ("F-C: artifacts' ADR row", ARTS, None,
     "a landed file's one edit is its Status line, marked superseded", None),
    ("F-D: mid-phase defined once", STATE, "place",
     "this list is its one definition (the `dev-cycle` skill's foundation bullet, rule 2, keeps "
     "any pair it holds for)", None),
    ("F-D: a pair mid-phase is kept", DC, "rule2",
     "**A pair mid-phase** (the `foundation` skill's `references/state.md` § Finding the place, "
     "Only at a phase boundary, its one list: a gate answer not yet acted on included) is kept "
     "as the current step's pair, whatever its ref",
     ("is kept as the current step's pair, whatever its ref", "is kept when its ref is "
      "`<U>:<step>`")),
    ("F-D: acted on first", DC, "rule2",
     "a revise or reopen answer in it is acted on first", None),
    # finish round (review 4)
    ("finish: CLEAR only at an owed gate", STATE, "place",
     "a phase pair's `CLEAR` at a gate the operator owes (its Operator cell `needed`, or after "
     "a carry) whose gate decision is not yet raised;",
     ("a phase pair's `CLEAR` at a gate the operator owes (its Operator cell `needed`, or after "
      "a carry) whose", "a `CLEAR` whose")),
    ("finish: a landing pair never mid-phase", STATE, "place",
     "A landing pair is never mid-phase: it is resolved once its close has run or its Landed "
     "line is written", None),
    # dev-cycle rule 2: the landing step
    ("landing step", DC, "rule2", "**A landing step** (rows 4, 10, 12 and 13; a reopen's R2)",
     None),
    ("landing: Step 3 with the variant", DC, "rule2",
     "Step 3 with `references/agent-brief.md` § Foundation landing variant", None),
    ("landing worktree <U>-<step>", DC, "rule2",
     "in the worktree `<U>-<step>` on branch `worktree-<U>-<step>` (a reopen's `<R>-<step>`)",
     ("`<U>-<step>` on branch `worktree-<U>-<step>`", "`<U>` on branch `worktree-<U>`")),
    ("landing: the full brief's checks", DC, "rule2",
     "Step 4 with the full review brief, its foundation landing checks included", None),
    ("landing: rule 5 in place of step 5", DC, "rule2",
     "Step 5 with rule 5's close in place of its step 5", None),
    ("landing pair is a build pair", DC, "rule2",
     "Its pair is `target: full <U>:<step> <worktree>`, a build pair (rule 4)",
     ("`target: full <U>:<step> <worktree>`, a build pair",
      "`target: plan <U>:<step> <series path>`, a plan pair")),
    ("the one build before G3", DC, "rule2",
     "**The landing is the one build allowed on a foundation series before gate G3**", None),
    ("never /implement", DC, "rule2",
     "its brief carries its own approach, the `foundation` skill's "
     "`references/artifacts.md` § Landing map, never /implement", None),
    ("deferral opens no pair", DC, "rule2",
     "While the series does not live in its owning repo, the step opens no pair and defers "
     "the landing instead", None),
    ("session: the loop ends after a landing", DC, "rule2",
     "Under `Driver: session` the loop ends after a landing's close: the session takes the "
     "next step.", None),
    ("claim: the landing's phase item", DC, "rule2",
     "the phase item for a phase step and for its landing (the charter's: requirements; the "
     "architecture docs': architecture)", None),
    ("claim: U for the deferred docs", DC, "rule2", "U for the Frame, in lite and for the "
     "deferred docs", None),
    # rule 4: the landing pair under the build cap
    ("landing pair as a build", DC, "rule4",
     "a landing pair (`target: full <U>:<step> <worktree>`) as a build",
     ("<U>:<step> <worktree>`) as a build", "<U>:<step> <worktree>`) as a plan")),
    ("landing: the build cap's end", DC, "rule4",
     "so its exact-fix leftovers take one finish round, past the fourth review only through "
     "its guard, and anything else is raised", None),
    ("must-fix: build in a landing pair", DC, "rule4", "`build` in a landing pair",
     ("`build` in a landing pair", "`plan` in a landing pair")),
    # rule 5: the foundation close
    ("discovery closes at G0", DC, "rule5",
     "The discovery item closes when gate G0 passes, right after its line", None),
    ("replaces Step 5.5", DC, "rule5", "A landing's close **replaces Step 5.5**",
     ("A landing's close **replaces Step 5.5**, in this order", "A landing's close, in this order")),
    ("Landed line right after landed:", DC, "rule5",
     "right after Step 5.3's `landed:` line, the series' Landed line, one per doc set it "
     "landed", ("one per doc set it landed", "one for the landing")),
    ("done after the checks and cleanup", DC, "rule5",
     "after the checks on the base and the cleanup (Step 5.3's checks, Step 5.4), `$WI done "
     "<phase item> --note <merge sha>`", None),
    ("the close mapping", DC, "rule5",
     "The charter landing closes the requirements item, and the architecture landing the "
     "architecture item",
     ("The charter landing closes the requirements item, and the architecture landing the "
      "architecture item",
      "The charter landing closes the architecture item, and the architecture landing the "
      "requirements item")),
    ("deferred docs close none", DC, "rule5", "the deferred docs landing closes none", None),
    ("lite and reopen: Landed line only", DC, "rule5",
     "In lite and in a reopen's record a landing's close writes its Landed line and nothing "
     "else: no `$WI done` (the step claimed its item when it opened its pair, rule 2).",
     ("writes its Landed line and nothing else: no `$WI done`",
      "writes its Landed line, then `$WI done <phase item>`")),
    ("lite and reopen clause stands", DC, "rule5",
     "In lite and in a reopen's record a landing's close writes its Landed line and nothing "
     "else",
     None),
    ("the tail closes this way (SKILL)", DC, "rule5",
     "On a foundation record the landing tail closes this way and continues the loop", None),
    # rule 7 and the hand-off clause
    ("rule 7: the landing pair", DC, "rule7",
     "a landing step's as `target: full <U>:<step> <worktree>`, the worktree absolute", None),
    ("hand-off: discovery closes at G0 only", DC, "clear",
     "close the discovery item at G0 (rule 5: requirements and architecture close at their "
     "landing)", None),
    ("hand-off: the landing next", DC, "clear",
     "the next step of the same run, after G1 and G2 their landing, not Step 6", None),
    ("Step 3.1: the landing's worktree", DC, "step3",
     "a foundation landing's is `<U>-<step>`, Step 1's foundation bullet, rule 2", None),
    ("Step 5.5: the landing closes by rule 5", DC, "step5",
     "a foundation landing closes by Step 1's foundation bullet, rule 5, instead", None),
    # resume.md
    ("REMNANT: U's landing branch", RESUME, "remnant", "`worktree-<U>-<step>`",
     ("`worktree-<U>-<step>`", "`worktree-<U>`")),
    ("REMNANT: store-less landing branch", RESUME, "remnant", "`worktree-<slug>-<step>`",
     ("`worktree-<slug>-<step>`", "`worktree-<slug>`")),
    ("REMNANT: a reopen's landing branch", RESUME, "remnant", "`worktree-<R>-<step>`",
     ("`worktree-<R>-<step>`", "`worktree-<R>`")),
    ("S7: a landing pair lands", RESUME, "s7",
     "on a foundation record a landing pair lands so, and closes by SKILL.md § Step 1, the "
     "foundation bullet, rule 5", None),
    ("S7: G3 read from the place", RESUME, "s7",
     "That table alone says whether gate G3 has passed", None),
    ("tail: the Landed line repaired", RESUME, "tail2",
     "first write the series' Landed line for this landing when it is missing, with the "
     "`landed:` line's sha", None),
    ("tail: the current pair's phase item", RESUME, "tail2",
     "the current pair's phase item done unless it already is",
     ("the current pair's phase item done", "U done")),
    ("tail: then continue the loop", RESUME, "tail2",
     "then continue the loop where the `foundation` skill's `references/state.md` § Finding "
     "the place puts it", None),
    ("F-E: the worktree and branch mark the tail", RESUME, "tail2",
     "Its mark of a finished tail is the landing's worktree and branch", None),
    ("F-E: never an item's status", RESUME, "tail2",
     "never an item's status: both gone → the cleanup ran",
     ("never an item's status: both gone → the cleanup ran",
      "or the item is `done` → the tail already ran")),
    ("tail: rule 5, never Step 5.5", RESUME, "tail5",
     "On a foundation record the close is the foundation bullet's rule 5, never Step 5.5",
     None),
    # record-lines.md
    ("record-lines: the landing pair", RECORD, None,
     "a landing step's `target: full <U>:<step> <worktree>`", None),
    # agent-brief.md
    ("brief: the landing variant", BRIEF, "flv",
     "For a foundation run's landing step (SKILL.md § Step 1, its foundation bullet, rule 2)",
     None),
    ("brief: no /implement", BRIEF, "flv", "never runs /investigate or /implement", None),
    ("brief: the landing's worktree", BRIEF, "flv",
     "Its `$WORKTREE` is `<U>-<step>` (a reopen's `<R>-<step>`)", None),
    ("brief: Files in scope from § Landing", BRIEF, "flv",
     "Files in scope are the landing's, as the `foundation` skill's `references/state.md` "
     "§ Landing lists them", None),
    ("brief: every Supersedes applied", BRIEF, "flv",
     "read in serial order with every Supersedes applied", None),
    ("brief: CLAIM.md by § Landing", BRIEF, "flv",
     "CLAIM.md: as <absolute path of the foundation skill's references/state.md> § Landing "
     "says", None),
    ("brief: ADR files new", BRIEF, "flv",
     "ADR files: one new file per ADR; an existing one is edited only in its Status line, "
     "marked superseded.", None),
    ("brief: no estate detail", BRIEF, "flv", "In a public repo, no estate detail", None),
    ("brief: no other file", BRIEF, "flv", "No other file, and never the series itself.",
     None),
    ("brief: only writes name the Landed lines", BRIEF, "fpv",
     "These lines, G3's, the Landed lines (rule 5 of SKILL.md § Step 1's foundation bullet) "
     "and a carried gate's Gate cell",
     ("G3's, the Landed lines (rule 5 of SKILL.md § Step 1's foundation bullet) and",
      "G3's, and")),
    ("brief: only writes name the carried Gate cell", BRIEF, "fpv",
     "and a carried gate's Gate cell (`carried at review <n>`",
     ("and a carried gate's Gate cell (`carried at review <n>`, written when the orchestrator "
      "raises that gate's decision after a carry) are", "are")),
    ("brief: REOPEN narrowed", BRIEF, "what",
     "it never raises `REOPEN:` for its own rendering, only for a serial it finds wrong",
     None),
    # review-brief.md: the landing checks in the full brief's foundation conditional
    ("review: the landing case", REVIEW, "item9",
     "<when this build is a foundation landing (`agent-brief.md` § Foundation landing "
     "variant):>", None),
    ("review: docs match the serials", REVIEW, "item9",
     "the docs match the approved serials, every `Supersedes` applied;", None),
    ("review: nothing more", REVIEW, "item9", "nothing the serials do not hold;", None),
    ("review: no architecture in the charter", REVIEW, "item9",
     "no architecture in the charter (no stack, storage, protocol, component or mechanism "
     "choice);", None),
    ("review: ADR files new", REVIEW, "item9",
     "ADR files new; an existing one edited only in its Status line, marked superseded;",
     None),
    ("review: CLAIM.md approved", REVIEW, "item9", "`CLAIM.md` is the approved draft", None),
    ("review: no estate detail", REVIEW, "item9", "no estate detail in a public repo.", None),
    ("review: a differing doc is a finding", REVIEW, "item9",
     "A doc that differs from the approved serials is a FINDING at medium.", None),
    ("review: REOPEN narrowed", REVIEW, "item9",
     "`REOPEN:` applies only when the serials themselves are wrong.", None),
    # bindings.md
    ("bindings: the reopen's landing", BIND, None,
     "Once the reopen closes (its gates passed and the docs it touched landed", None),
    # state.md: the layers and the guard
    ("layers: the landed docs", STATE, "layers",
     "landed from the approved serials after gates G1 and G2", None),
    ("the guard's one exception", STATE, "series",
     "Its landings are the one exception, each with its own brief (§ Landing).", None),
    # state.md: the Landed list
    ("block: ### Landed example", STATE, "block",
     "### Landed\n- charter landed 2026-10-10", None),
    ("Landed: the landed line", STATE, "block",
     "`<charter | architecture | docs | reopen <what>> landed <YYYY-MM-DD> (<merge sha>)`",
     None),
    ("Landed: one line per doc set", STATE, "block",
     "a landing that carried other doc sets writes one line for each set it landed", None),
    ("Landed: the deferred line", STATE, "block",
     "`<charter | architecture | docs> landing deferred (<future repo> not created)`", None),
    ("Landed: the carried line", STATE, "block",
     "`<charter | architecture> landing carried (older series)`", None),
    ("Landed: carried forward whole", STATE, "block",
     "appended and never removed, carried forward whole on every regeneration", None),
    ("Landed: who writes each", STATE, "block",
     "Each line is written by the `dev-cycle` skill's foundation loop", None),
    ("state: only writes name the Landed lines", STATE, "block",
     "its only writes in the series, with the Landed lines and a carried gate's Gate cell",
     ("with the Landed lines and a carried", "with a carried")),
    ("state: the planner leaves the Landed lines", STATE, "block",
     "the block but the Gates passed and Landed lines", None),
    # state.md: § Finding the place, what resolves a landing
    ("place: a landing step's pair is a build pair", STATE, "place",
     "a phase step's pair is a plan pair, a landing step's a build pair", None),
    ("resolved: the three lines", STATE, "place",
     "**Resolved** (rows 4, 10 and 12) means the doc set has a line in the block's Landed "
     "list: `landed`, `landing deferred` or `landing carried (older series)`.",
     ("`landed`, `landing deferred` or `landing carried (older series)`.", "`landed`.")),
    ("resolved: a merged branch", STATE, "place",
     "the tip of its branch, `worktree-<U>-<step>` (store-less `worktree-<slug>-<step>`), is "
     "the merged parent of a merge on the base", None),
    ("resolved: the tail writes the line", STATE, "place",
     "which writes the missing Landed line and closes", None),
    ("resolved: S2 on the pair", STATE, "place",
     "A `landed:` line in the record's current pair with no Landed line yet is that skill's "
     "S2 on the pair", None),
    ("resolved: an F0 series only", STATE, "place",
     F0_RESOLVED,
     ("A series whose plan holds an `F0` (land the view) feature reads",
      "A series that began before landings reads")),
    ("row 13: both arms", STATE, "place",
     "full, a `landing deferred` or `landing carried (older series)` line with no `landed` "
     "line after it for its doc set", ("`landing deferred` or `landing carried (older "
                                       "series)` line", "`landing deferred` line")),
    ("row 13: in its owning repo", STATE, "place",
     "and the series lives in its owning repo (§ Landing, A repo not yet created)", None),
    # state.md: the adopt path's carried lines
    ("adopt path: the carried lines", STATE, "adopt", "3. **Write the carried lines**", None),
    # state.md: § Reopens, R2 and the reopen's names
    ("R2: touched landed docs", STATE, "reopens", "| R2 | it touched landed docs", None),
    ("R2: its pair and worktree", STATE, "reopens",
     "land them: the landing step `docs`, pair `<R>:docs`, worktree `<R>-docs`", None),
    ("R2: Landed line only", STATE, "reopens",
     "its close writes the `reopen <what> landed <YYYY-MM-DD> (<merge sha>)` line and nothing "
     "else",
     ("line and nothing else", "line, then `$WI done <R>`")),
    ("R2: once, after every re-run gate", STATE, "reopens",
     "R2 runs once, after every re-run gate: R1 matches first while any is left.", None),
    ("reopen: its landing pair", STATE, "reopens",
     "`target: full <R>:docs <worktree>` for its landing", None),
    ("reopen names: refs and worktrees", STATE, "work_item",
     "pair refs `<R>:<step>`, worktrees and branches `<R>-<step>`",
     ("worktrees and branches `<R>-<step>`", "worktrees and branches `<U>-<step>`")),
    ("reopen names: store-less", STATE, "work_item",
     "Store-less, R is `<slug>-reopen-<what>`", None),
    ("reopen: rows R1–R4", STATE, "work_item", "runs by § Reopens, rows R1–R4", None),
    ("loop: rows R1–R4 (SKILL)", DC, "rule2", "§ Reopens instead, rows R1–R4", None),
    # W5, the held gate and the fresh pass on return
    ("W5: never names the held gate", GATES, "sec3",
     "the reopen's impact list never names it or any later gate", None),
    ("W5: a fresh pass on return", STATE, "reopens",
     "a planner revision against the reopen serial (a new serial with its `Supersedes`), its "
     "gate review, and a new gate decision on its phase item", None),
    # state.md: § The work item, the closes and the Driver: session hand-over
    ("work item: the closes are rule 5's", STATE, "work_item",
     "the requirements item at the charter landing's close and the architecture item at the "
     "architecture landing's close",
     ("the requirements item at the charter landing's close and the architecture item at the "
      "architecture landing's close",
      "the requirements item at G1's line and the architecture item at G2's line")),
    ("session: hands the landing over", STATE, "work_item",
     "at gate G1's or G2's pass the session hands the landing over", None),
    ("session: release", STATE, "work_item", "$WI release <phase item>", None),
    ("session: handoff to the landing", STATE, "work_item",
     "$WI handoff <phase item> --next \"landing: dev-cycle on <U>\"", None),
    ("session: the landing step claims it", STATE, "work_item",
     "the landing step claims it (rule 2's claim)", None),
    ("lite: the landing before the filing", STATE, "work_item",
     "In lite, the docs landing (§ Finding the place, row 4) runs between step 1 and step 2",
     None),
    ("after a later reopen: its own landing", STATE, "work_item",
     "its own record lands the docs it touched (§ Reopens, R2)", None),
    # state.md: § Landing
    ("§ Landing: gate G1", STATE, "landing", "After gate G1 the charter landing", None),
    ("§ Landing: gate G2", STATE, "landing", "after gate G2 the architecture landing", None),
    ("§ Landing: through dev-cycle", STATE, "landing",
     "as a reviewed `dev-cycle` build: a landing step of that skill's foundation loop", None),
    ("scope: own docs", STATE, "landing", "**Files in scope** of a landing are its own docs",
     None),
    ("scope: the deferred clause", STATE, "landing", "`landing deferred` or", None),
    ("scope: the carried clause", STATE, "landing",
     "`landing carried (older series)` when it is dispatched", None),
    ("scope: charter", STATE, "landing",
     "- charter: `docs/charter.md` (or the repo's recorded name) and `CLAIM.md`;", None),
    ("scope: architecture", STATE, "landing",
     "- architecture: `docs/architecture.md`, new files under `docs/adr/`, the Status line of "
     "each ADR file it supersedes, and `CLAIM.md`'s interface terms;",
     (" the Status line of each ADR file it supersedes,", "")),
    ("scope: lite", STATE, "landing", "- lite (`docs`): all of these;", None),
    ("scope: deferred docs", STATE, "landing",
     "- deferred docs (row 13): the deferred and carried sets alone;", None),
    ("scope: a reopen", STATE, "landing", "- a reopen: the doc sets R2 names.", None),
    ("one Landed line per doc set (§ Landing)", STATE, "landing",
     "A landing writes one Landed line for each doc set it landed", None),
    ("CLAIM.md: no further decision", STATE, "landing", "and with no further decision", None),
    ("CLAIM.md: Status", STATE, "landing",
     "Its Status line names the later of those approvals", None),
    ("CLAIM.md: Amendments and the ref", STATE, "landing",
     "an Amendments line names each, by its date and its decision ref `<repo>#<N>` on its "
     "phase item (with no store, the date alone)",
     ("its decision ref `<repo>#<N>` on its phase item", "its decision")),
    ("CLAIM.md: upkeep", STATE, "landing",
     "An upkeep change lands with its `(upkeep, reported)` Amendments line.", None),
    ("deferral: the line", STATE, "landing",
     "`$WI done <phase item> --note \"<charter | architecture> landing deferred (<future "
     "repo> not created)\"`", None),
    ("deferral: the item closes", STATE, "landing",
     "It first closes its phase item with the deferral as the note", None),
    ("deferral: carried by the first landing there", STATE, "landing",
     "The first landing in the owning repo carries every deferred set", None),
    ("deferral: never the interim repo", STATE, "landing",
     "No landing ever writes into the series' interim repo.", None),
    ("docs home: the charter", STATE, "landing", "the charter at `docs/charter.md`", None),
    ("docs home: an older name kept", STATE, "landing",
     "A repo whose earlier run landed `docs/requirements.md` keeps that name.", None),
    # state.md: § Older series
    ("older: the carried line", STATE, "older",
     "row 0's adopt path writes `<charter | architecture> landing carried (older series)` "
     "for each", None),
    ("older: carried by the next landing", STATE, "older",
     "the next landing step carries it (rows 10 and 12)", None),
    ("older: or row 13", STATE, "older", "or row 13 when none is due", None),
    ("older: store-less lands directly", STATE, "older",
     "store-less, rows 10 and 12 land them directly", None),
    ("older: F0 named here", STATE, "older",
     "A series whose plan holds an `F0` (land the view) feature finished its plan before "
     "landings", None),
    # gates.md
    ("G1: G0 passed first", GATES, "g1",
     "The block holds the `G0 passed` line, or its discovery row reads `skipped (<why>)`",
     None),
    ("G1: no architecture", GATES, "g1",
     "The charter holds no architecture: no stack, storage, protocol, component or mechanism "
     "choice; one the operator stated is a constraint with its source, its design left to "
     "phase 2.", None),
    ("G2: ADR file names", GATES, "g2",
     "Every ADR has its file name (`docs/adr/NNNN-<title>.md`, the next free number) and its "
     "Status ready for the landing.", None),
    ("G3: a walking skeleton first", GATES, "g3",
     "Features are independently landable, a walking skeleton first.", None),
    ("§ 3: lands before the item closes", GATES, "sec3",
     "the phase lands before its item closes (`references/state.md` § Landing)", None),
    ("gates: only writes name the Landed lines", GATES, "sec3",
     "its only writes in the series, with the Landed lines and a carried gate's Gate cell",
     None),
    # artifacts.md
    ("the charter PRD", ARTS, None, "**The charter PRD.**", None),
    ("map: charter row", ARTS, "map", "| charter | after gate G1 | `docs/charter.md`", None),
    ("map: CLAIM.md with the charter", ARTS, "map", "And `CLAIM.md`", None),
    ("map: architecture row", ARTS, "map",
     "| architecture | after gate G2 | `docs/architecture.md`", None),
    ("map: ADR files", ARTS, "map", "one `docs/adr/NNNN-<title>.md` per ADR", None),
    ("map: lite row", ARTS, "map", "| lite (`docs`) | after its one gate | both rows above",
     None),
    ("map: a reopen's row", ARTS, "map", "| a reopen's | after its re-run gates", None),
    ("map: every Supersedes applied", ARTS, "map",
     "Each landing renders its docs from the approved serials, every `Supersedes` applied",
     None),
    ("features: walking skeleton first", ARTS, None,
     "The walking skeleton is always the first feature.", None),
    # foundation SKILL.md
    ("Step 2 ends in the landing", F_SKILL, "fstep2",
     "then **land** the charter and `CLAIM.md`", None),
    ("Step 2: the charter landing writes CLAIM.md", F_SKILL, "fstep2",
     "The charter landing writes the file through the write mode, with no second decision",
     None),
    ("Step 3 ends in the landing", F_SKILL, "fstep3",
     "then **land** the architecture docs and ADRs", None),
    ("Step 4: walking skeleton first", F_SKILL, "fstep4", "a walking skeleton first", None),
    ("Step 5: lite lands first", F_SKILL, "fstep5", "a lite run then lands its docs", None),
    ("Report: Landed line", F_SKILL, "report", "**Landed:**", None),
    ("Report: Next the walking skeleton", F_SKILL, "report",
     "- /dev-flow:dev-cycle <the walking skeleton's item>", None),
    ("orch: only writes name the Landed lines", F_SKILL, "orch",
     "the Landed lines and a carried gate's Gate cell — its only writes in the series", None),
    # moves.md
    ("moves: re-land through its own record", MOVES, "procedure",
     "8. **Re-land the docs it touched** through its own record", None),
    ("moves: a reopen re-lands, never a feature", MOVES, "procedure",
     "a reopen re-lands, never a feature", None),
    # investigation-format.md
    ("format: a landing needs no approach", INV, "fseries",
     "A landing (the docs landed after gates G1 and G2) is a `dev-cycle` build with its own "
     "brief, not an `implement` build, and needs no Implementation Approach.", None),
]

# (key, file, scope, phrase that must stay out; the mutant appends it to the scope)
ABSENT = [
    ("U7: no close at G1's pass (SKILL)", DC, "bullet_all",
     "A phase item closes when its gate passes"),
    ("U7: no close at G1's pass (state)", STATE, None,
     "A phase item closes when its gate passes"),
    ("U1: no claim in the close", DC, "rule5", "$WI claim"),
    ("no budget beside a landing pair (rule 2)", DC, "rule2", "`budget:"),
    ("no budget beside a landing pair (rule 7)", DC, "rule7", "`budget:"),
    ("landing checks not in the plan review", REVIEW, "planrev",
     "no architecture in the charter"),
    ("S7: the old G3 clause gone", RESUME, "s7",
     "The block's `G3 passed` line, or, when visible, a done foundation item"),
    ("R4: closed line always", STATE, "reopens", "when it landed nothing"),
    ("artifacts: no PRD folded", ARTS, "folded", "a PRD (its areas are"),
    ("artifacts: no F0 row", ARTS, "features", "| F0 |"),
    ("no carried by F0", STATE, None, "carried by F0"),
    ("no living docs feature", STATE, None, "## Living docs"),
    ("M1: not every pre-landing series", STATE, "place",
     "A series that began before landings reads every landing resolved"),
    ("M2: no next landing's Acceptance", DC, "clear", "next landing's and the plan's"),
    ("one deferred placeholder", STATE, None, "landing deferred (<repo> not created)"),
    ("M1: no separate re-file", STATE, None, "re-files its open phase items"),
    ("finish: no unscoped CLEAR bullet", STATE, "place", "- a `CLEAR` whose gate decision"),
    ("M3: no follow-up wording", STATE, None, "a follow-up item"),
    ("nit: no claim in rule 5's lite clause", DC, "rule5", "no claim, no `$WI done`"),
]
SCOPES["bullet_all"] = ("- **A foundation run**", "- **A feature in full mode:**")


def present_problems(texts):
    out = []
    for key, f, scope, phrase, _ in PRESENT:
        if flat(phrase) not in flat(scoped(texts, f, scope)):
            out.append(key)
    for key, f, scope, phrase in ABSENT:
        if flat(phrase) in flat(scoped(texts, f, scope)):
            out.append(key)
    return out


# ---- orders -------------------------------------------------------------------------------

def first(s, phrase):
    m = re.search(pattern(phrase), s)
    return m.start() if m else -1


def in_order(s, phrases):
    idx = [first(s, p) for p in phrases]
    return all(i >= 0 for i in idx) and idx == sorted(idx)


DEFER_ORDER = ["`$WI done <phase item> --note \"<charter | architecture> landing deferred",
               "then writes that line in the Landed list"]
CLOSE_ORDER = ["right after Step 5.3's `landed:` line", "the series' Landed line",
               "after the checks on the base and the cleanup",
               "`$WI done <phase item> --note <merge sha>`"]
REOPEN_ORDER = ["| R1 |", "| R2 |", "| R3 |", "| R4 |"]
ADOPT_ORDER = ["**Adopt or file the phase items**", "**Write the carried lines**",
               "**Set U's deps**", "**Write U's line last**"]
SESSION_ORDER = ["$WI release <phase item>", "$WI handoff <phase item> --next"]

ROW = re.compile(r"^\| (\d+) \| (.*?) \| (.*?) \|$")
# Each landing row: its Found key, its Place's start, and the gate row it sits right after.
LANDING_ROWS = {
    4: ("lite, `G3 passed`, the docs not resolved", "land all docs: the landing step `docs`",
        3),
    10: ("full, `G1 passed`, the charter not resolved",
         "land the charter: the landing step `charter`", 9),
    12: ("full, `G2 passed`, the architecture docs not resolved",
         "land the architecture docs: the landing step `architecture-docs`", 11),
    13: ("full, a `landing deferred` or `landing carried", "land the deferred docs: the landing step "
         "`deferred-docs`", 12),
}


def place_rows(texts):
    return [(int(m.group(1)), m.group(2), m.group(3))
            for m in (ROW.match(x) for x in scoped(texts, STATE, "place").splitlines()) if m]


def order_problems(texts):
    out = []
    if not in_order(scoped(texts, STATE, "landing"), DEFER_ORDER):
        out.append("the deferral's order")
    if not in_order(scoped(texts, DC, "rule5"), CLOSE_ORDER):
        out.append("rule 5's order")
    if not in_order(scoped(texts, STATE, "reopens"), REOPEN_ORDER):
        out.append("the reopen rows' order")
    if not in_order(scoped(texts, STATE, "adopt"), ADOPT_ORDER):
        out.append("the adopt path's order")
    if not in_order(scoped(texts, STATE, "work_item"), SESSION_ORDER):
        out.append("the session hand-over's order")
    rows = place_rows(texts)
    nums = [r[0] for r in rows]
    by = {n: (found, place) for n, found, place in rows}
    for n, (found, place, after) in LANDING_ROWS.items():
        if n not in by:
            out.append(f"row {n} missing")
            continue
        if found not in by[n][0]:
            out.append(f"row {n}'s Found without: {found}")
        if not by[n][1].startswith(place):
            out.append(f"row {n}'s Place is not: {place}")
        i = nums.index(n)
        if i == 0 or nums[i - 1] != after:
            out.append(f"row {n} not right after row {after}")
    return out


# ---- F0, retired but in § Older series ---------------------------------------------------

def f0_problems(texts):
    out = []
    for f in F0_FILES:
        s = texts[f]
        if f == STATE:
            s = s.replace(scoped(texts, STATE, "older"), "")
            s = re.sub(pattern(F0_RESOLVED), "", s)
        for word in ("F0", "land the view"):
            if word in s:
                out.append(f"{f}: {word}")
    return out


def all_problems(texts):
    return present_problems(texts) + order_problems(texts) + f0_problems(texts)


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

    def test_orders_and_rows(self):
        self.assertEqual(order_problems(self.texts), [])

    def test_f0_only_in_older_series(self):
        self.assertEqual(f0_problems(self.texts), [])

    def test_scopes_found(self):
        for name, (start, end) in SCOPES.items():
            if name in ("older", "map"):
                continue
            with self.subTest(name):
                hits = [f for f in FILES if start in self.texts[f] and end in self.texts[f]]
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
                texts = with_file(self.texts, f, self.texts[f].replace(
                    region, mutate(region, old, new), 1))
                self.assertIn(key, present_problems(texts))

    def test_each_absent_phrase_restored(self):
        for key, f, scope, phrase in ABSENT:
            with self.subTest(key):
                region = scoped(self.texts, f, scope)
                texts = with_file(self.texts, f, self.texts[f].replace(
                    region, region + "\n" + phrase + "\n", 1))
                self.assertIn(key, present_problems(texts))

    def test_close_order_swapped(self):
        s = mutate(self.texts[DC], "right after Step 5.3's `landed:` line, the series' Landed "
                   "line", "after the cleanup, the series' Landed line")
        s = mutate(s, "then, after the checks on the base and the cleanup (Step 5.3's checks, "
                   "Step 5.4), `$WI done <phase item> --note <merge sha>`",
                   "first, right after Step 5.3's `landed:` line, `$WI done <phase item> "
                   "--note <merge sha>`; then after the checks on the base and the cleanup")
        self.assertIn("rule 5's order", order_problems(with_file(self.texts, DC, s)))

    def test_deferral_line_before_close(self):
        s = mutate(self.texts[STATE], "nothing. It first closes its phase item",
                   "nothing. It writes that line in the Landed list, then writes that line in "
                   "the Landed list; then closes its phase item")
        self.assertIn("the deferral's order", order_problems(with_file(self.texts, STATE, s)))

    def test_claim_restored_before_done(self):
        s = mutate(self.texts[DC], "`$WI done <phase item> --note <merge sha>`, unless it is "
                   "already done.", "`$WI claim <next phase item>`, then `$WI done <phase "
                   "item> --note <merge sha>`.")
        self.assertIn("U1: no claim in the close", present_problems(with_file(self.texts, DC, s)))

    def test_reopen_rows_r1_r2_swapped(self):
        s = mutate(self.texts[STATE], "| R1 |", "| RX |")
        s = mutate(s, "| R2 |", "| R1 |").replace("| RX |", "| R2 |")
        self.assertIn("the reopen rows' order", order_problems(with_file(self.texts, STATE, s)))

    def test_carried_lines_after_deps(self):
        s = mutate(self.texts[STATE], "3. **Write the carried lines**", "3. **Lines**")
        s = mutate(s, "4. **Set U's deps**", "4. **Set U's deps** **Write the carried lines**")
        self.assertIn("the adopt path's order", order_problems(with_file(self.texts, STATE, s)))

    def test_session_handoff_before_release(self):
        s = self.texts[STATE]
        rel = "  $WI release <phase item>\n"
        hand = '  $WI handoff <phase item> --next "landing: dev-cycle on <U>"\n'
        self.assertIn(rel + hand, s)
        texts = with_file(self.texts, STATE, s.replace(rel + hand, hand + rel, 1))
        self.assertIn("the session hand-over's order", order_problems(texts))

    def test_landing_rows(self):
        s = self.texts[STATE]

        def line(n):
            return next(x for x in s.splitlines() if x.startswith(f"| {n} |"))

        def swap(a, b):
            la, lb = line(a), line(b)
            return s.replace(la, "\0").replace(lb, la).replace("\0", lb)

        for name, (mutant, problem) in {
            "row 4 dropped": (s.replace(line(4) + "\n", ""), "row 4 missing"),
            "row 10 dropped": (s.replace(line(10) + "\n", ""), "row 10 missing"),
            "row 12 dropped": (s.replace(line(12) + "\n", ""), "row 12 missing"),
            "row 13 dropped": (s.replace(line(13) + "\n", ""), "row 13 missing"),
            "rows 4 and 5 swapped": (swap(4, 5), "row 4 not right after row 3"),
            "rows 10 and 11 swapped": (swap(10, 11), "row 10 not right after row 9"),
            "rows 12 and 13 swapped": (swap(12, 13), "row 12 not right after row 11"),
            "row 13 after row 14": (swap(13, 14), "row 13 not right after row 12"),
            "row 10's place changed": (
                mutate(s, "land the charter: the landing step `charter`", "requirements"),
                "row 10's Place is not: land the charter: the landing step `charter`"),
        }.items():
            with self.subTest(name):
                self.assertIn(problem, order_problems(with_file(self.texts, STATE, mutant)))

    def test_f0_injected(self):
        for f, old, new in (
            (F_SKILL, "- /dev-flow:dev-cycle <the walking skeleton's item>",
             "- /dev-flow:dev-cycle <F0 item> — then the walking skeleton"),
            (STATE, "## Landing\n", "## Landing\n\nFeature `F0` lands the view.\n"),
            (GATES, "a walking skeleton first.", "`F0` (land the view) first."),
            (DC, "§ Landing map, never /implement", "§ Landing map, never /implement or F0"),
        ):
            with self.subTest(f):
                texts = with_file(self.texts, f, mutate(self.texts[f], old, new))
                self.assertNotEqual(f0_problems(texts), [])


if __name__ == "__main__":
    unittest.main()
