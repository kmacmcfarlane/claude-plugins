"""The full review of the work items before filing (work item 2db6, part F4).

The plan serial's Features table carries filing columns (Action, Title, Name, Type,
Priority) beside Serves, Acceptance, Test plan, Deps and Horizon, so the table is the item
set: gate G3's checklist reviews it as a set (its filing columns within their limits, deps
acyclic and pointing earlier, no row duplicating an open item in the store, checked against
the store listing the review brief pastes at gate G3), the G3 decision shows it to the
operator, the filing files exactly its rows from their columns, and a filing check after
the filing compares the store with the table. An older plan not past G3 gains the columns
in its next revision. The operator's workflow of 2026-12-17 asked for the review of the
whole set before anything is filed.

This test holds the text that says so: artifacts' Features template and its filing
columns, gates' G3 lines and § 3, state's one rule for how a row's item is found (by its
suffix, else a pre-suffix item's title, else reading) and every reader pointing at it,
state's filing list (step 2's command, step 5's check, the close renumbered to step 6), a
filing cut short, a moved series past G3 and § Older series (rows filed late by step 2's
command with stated defaults), a reopen's G3 re-run filing (R3, R4 and After a later
reopen: new rows of the approved table by step 2 and groomed; revised rows never re-filed
but named for a reshape, and removed rows named for a drop, at the close; their own items
no duplicates) and moves' matching sentences, the review brief's G3 listing of every open
status, the Report's pending line, and the foundation and dev-cycle SKILL.md pointers.
Every check is proved by a mutant applied to an in-memory copy of the text. Standard
library only. Run from plugins/dev-flow:

    python3 -m unittest discover -s tests -q
"""
import re
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
SKILLS = PLUGIN / "skills"

DC = "dev-cycle/SKILL.md"
REVIEW = "dev-cycle/references/review-brief.md"
F_SKILL = "foundation/SKILL.md"
STATE = "foundation/references/state.md"
GATES = "foundation/references/gates.md"
ARTS = "foundation/references/artifacts.md"
MOVES = "foundation/references/moves.md"
FILES = [DC, REVIEW, F_SKILL, STATE, GATES, ARTS, MOVES]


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


SCOPES = {
    "features": ("Phase 3, in the plan serial", "## Landing map"),
    "g3": ("**Gate G3 — the phased plan**", "**The lite size**"),
    "sec3": ("## 3. The operator's approval", "**Unattended runs.**"),
    "filing": ("- **After gate G3 is approved**", "- **After an adopt**"),
    "cutshort": ("- **A filing cut short.**", "- **A moved series past G3.**"),
    "moved": ("- **A moved series past G3.**", "- **Factored-out aspects**"),
    "nostore": ("record, and the Report lists the features", "## Landing\n"),
    "approved": ("- **The approved table**", "- **How a row's item is found**"),
    "found": ("- **How a row's item is found**", "- **After gate G3 is approved**"),
    "freport": ("## Step 6 — Report", "## The gates"),
    "later": ("- **After a later reopen**", "With no store, the Foundation block"),
    "reopens": ("## Reopens", "## The work item"),
    "moves_step2": ("2. **Read the impact off the traceability table.**", "3. **File the reopen**"),
    "moves_after": ("A reopen after gate G3, once features are filed", "A reopen found inside"),
    "older": ("## Older series", "**Adoption.**"),
    "planrev": ("**A foundation series** (its", "A `NEEDS_CHANGES` goes back to the plan"),
    "fstep4": ("## Step 4 — Phased plan", "## Step 5 — File the work"),
    "fstep5": ("## Step 5 — File the work", "## Step 6 — Report"),
    "fgates": ("## The gates", "## Running unattended"),
    "dcg3": ("**At gate G3**", "- **A feature in full mode:**"),
}


def scoped(texts, f, scope):
    s = texts[f]
    return between(s, *SCOPES[scope]) if scope else s


POINTER = "test plan: <series path> § Features, F<n>"
COLUMNS = ["Id", "Feature", "Serves", "Acceptance", "Test plan", "Deps", "Horizon",
           "Action", "Title", "Name", "Type", "Priority"]

# (key, file, scope, phrase, mutant (old, new) or None for the phrase dropped)
PRESENT = [
    # artifacts: the filing columns
    ("artifacts: the set row names the filing columns", ARTS, None,
     "and the filing columns (action, title, name, type, priority)", None),
    ("artifacts: the table is the item set", ARTS, "features",
     "**The filing columns** make the Features table the item set gate G3 reviews and "
     "approves", None),
    ("artifacts: filed exactly as written", ARTS, "features",
     "each row is one item, filed exactly as written", None),
    ("artifacts: nothing filed outside it", ARTS, "features",
     "no item is filed outside it", None),
    ("artifacts: Action add", ARTS, "features", "**Action** is `add`", None),
    ("artifacts: Title limit", ARTS, "features", "**Title** is the item's title, 1–120 "
     "characters", ("1–120", "1–200")),
    ("artifacts: Name limit", ARTS, "features", "**Name** its short display name, at most "
     "40", ("at most 40", "at most 80")),
    ("artifacts: Type", ARTS, "features", "**Type** one of the store's item types", None),
    ("artifacts: Priority", ARTS, "features", "**Priority** 0 (highest) to 4", None),
    ("artifacts: Deps by ref or id", ARTS, "features",
     "**Deps** names each dependency as an earlier row's `F<n>` or an existing item's id",
     None),
    ("artifacts: the description from the row", ARTS, "features",
     "The item's description is built from the row at filing: its Acceptance with its ids, "
     "then `" + POINTER + "`", None),
    # gates: G3's set checks and § 3
    ("G3: filing columns within limits", GATES, "g3",
     "Every Features row has its filing columns, each within what "
     "`references/artifacts.md` § Templates, The filing columns, allows", None),
    ("G3: deps acyclic and earlier", GATES, "g3",
     "Deps are acyclic, each naming an earlier row's `F<n>` or an existing item.", None),
    ("G3: no duplicate of an open item", GATES, "g3",
     "No row duplicates an open item in the store, checked against the store's open items "
     "the review brief pastes at this gate", None),
    ("G3: no store skips the duplicate check", GATES, "g3",
     "with no store, the check is skipped and says so", None),
    ("§ 3: the G3 decision shows the item set", GATES, "sec3",
     "**The G3 decision shows the item set**, always: one line per Features row, its "
     "`F<n>`, Title, Name, Type, Priority and Deps", None),
    ("§ 3: the exact items", GATES, "sec3",
     "so the operator approves the exact items the filing files", None),
    # state: the approved table, the one definition
    ("approved: the one definition", STATE, "approved",
     "- **The approved table** — the one definition every filing reads", None),
    ("approved: composed through the latest approved serial", STATE, "approved",
     "the Features table as the series' `Supersedes` blocks compose it, through the latest "
     "serial that the G3 decision, or its re-run after a reopen, approved",
     (", through the latest serial that the G3 decision, or its re-run after a reopen, "
      "approved", "")),
    ("approved: a fix round supersedes the plan serial", STATE, "approved",
     "a serial a G3 fix round wrote supersedes rows of the plan serial", None),
    ("cut short: the approved table", STATE, "cutshort",
     "filing only the approved table's rows with no item", None),
    ("foundation Step 5: the approved table", F_SKILL, "fstep5",
     "file exactly the approved table's rows (`references/state.md` § The work item, The "
     "approved table)", None),
    # state: how a row's item is found, the one rule
    ("found: the one rule", STATE, "found",
     "- **How a row's item is found** — the one rule for every reader that looks up the item "
     "of a Features row", None),
    ("found: its readers named", STATE, "found",
     "step 5's check, a filing cut short, a reopen's R3 and R4, gate G3's duplicate "
     "exemption, and each Deps entry step 2 resolves", None),
    ("found: by suffix first", STATE, "found",
     "the row's item is the one whose `summary` ends with `§ Features, F<n>`", None),
    ("found: a pre-suffix item by title", STATE, "found",
     "else, for an item filed before that suffix existed, the one titled with the row's "
     "Title (an older table's Feature cell)", None),
    ("found: else by reading", STATE, "found",
     "else the one that reading those items (`$WI show <id>`) shows was filed for it", None),
    ("found: the store listing", STATE, "found",
     "Among the items whose `parent` is the foundation item (`$WI ls --status all --json`)",
     None),
    ("found: none means no item", STATE, "found", "None found: the row has no item.", None),
    ("found: unsettled reported, not filed", STATE, "found",
     "Two found, or a reading that cannot settle it: the row is named in the Report and not "
     "filed.", None),
    # state: the filing
    ("step 2: exactly the rows", STATE, "filing",
     "2. File exactly the rows of the approved table (§ The work item, The approved table), "
     "in the table's order, each from its filing columns", None),
    ("step 2: title and name single-quoted", STATE, "filing",
     "$WI add '<Title>' -t <Type> -p <Priority> --parent <id> --short-display-name "
     "'<Name>'", ("'<Title>'", "\"<Title>\"")),
    ("step 2: deps by the row's item", STATE, "filing",
     "--dep <each entry in Deps: the item of the row it names, or the existing id>", None),
    ("step 2: deps found by the rule", STATE, "filing",
     "One `--dep` per entry, a row's item found as § The work item, How a row's item is "
     "found, says.", None),
    ("step 2: the description on stdin", STATE, "filing",
     "--desc - --json <<'DESC'", ("<<'DESC'", "<<DESC")),
    ("step 2: the description line", STATE, "filing",
     "<Acceptance, with its ids>. " + POINTER + "\n     DESC", None),
    ("step 2: nothing in a cell is run", STATE, "filing",
     "so a backtick or `$` in a cell is never run", None),
    ("step 2: nothing outside the table", STATE, "filing",
     "Nothing is filed that the table does not hold", None),
    ("step 2: a change is a new serial and a G3 re-run", STATE, "filing",
     "a change to the set after the approval is a new serial and a G3 re-run on its delta",
     None),
    ("step 5: one item per row, by the rule", STATE, "filing",
     "5. **The filing check**: each row of the approved table has exactly one item (§ The "
     "work item, How a row's item is found)",
     None),
    ("step 5: its deps", STATE, "filing",
     "depending on the item each entry in its Deps names", None),
    ("step 5: a gap filed", STATE, "filing",
     "A row with none is filed now, by step 2's command", None),
    ("step 5: a late row groomed", STATE, "filing",
     "and groomed by step 3 when a hold blocks it", None),
    ("step 5: a missing dep added", STATE, "filing",
     "a missing dep is added with `$WI set <item> deps <its deps>,<dep>`", None),
    ("step 5: unsettled reported", STATE, "filing",
     "a row that rule cannot settle is named in the Report, no item dropped unasked", None),
    ("step 5: never re-filed", STATE, "filing", "Nothing is filed twice.", None),
    ("step 6: the close", STATE, "filing",
     "6. `$WI done <plan item> --note <series path>`", None),
    ("cut short: by row, by the rule", STATE, "cutshort",
     "table's rows with no item (§ The work item, How a row's item is found)", None),
    ("cut short: groom, check and close", STATE, "cutshort", "then steps 3–6.", None),
    ("moved: steps 2–6", STATE, "moved", "run steps 2–6 above under the new item", None),
    ("no store: the rows' filing columns", STATE, "nostore",
     "the Report lists the features to file by hand, each with its row's filing columns",
     None),
    ("older: a plan without filing columns", STATE, "older",
     "**Filing columns.** A plan serial whose Features table has no filing columns", None),
    ("older: gains them before G3", STATE, "older",
     "not yet past G3, gains them in its next revision: gate G3's checklist asks for them",
     None),
    ("older: past G3 left as it is", STATE, "older", "One past G3 is left as it is", None),
    ("older: its items found by the rule", STATE, "older",
     "its items are found as § The work item, How a row's item is found, says", None),
    ("older: a late row after a cut short or a reopen", STATE, "older",
     "A row it files late, after a cut short filing or a reopen, goes through step 2's "
     "command", (", after a cut short filing or a reopen", "")),
    ("older: a long Feature cell gets a short title", STATE, "older",
     "a short title of at most 120 characters when the cell is longer", None),
    ("older: filing columns first", STATE, "older",
     "goes through step 2's command: from its filing columns when it has them",
     (": from its filing columns when it has them", ":")),
    ("older: the defaults otherwise", STATE, "older",
     "else with Title its Feature cell", None),
    ("older: the defaults", STATE, "older",
     "Name that title's first 40 characters, Type `feature` and Priority 2. Either way its "
     "summary carries the `§ Features, F<n>` suffix", None),
    # a reopen after G3: filed from the approved table, found by the rule
    ("R3: the approved table and the rule", STATE, "reopens",
     "the approved table (§ The work item, The approved table) holds a row with a new "
     "`F<n>` and no item (§ The work item, How a row's item is found)", None),
    ("R3: until its new rows are groomed", STATE, "reopens",
     "or a row's item it filed or reshaped that a hold blocks and whose grooming text does "
     "not yet hold the hold",
     None),
    ("later reopen: points at the approved table", STATE, "later",
     "from the approved table its G3 re-run gives (§ The work item, The approved table)",
     None),
    ("later reopen: its items by the rule", STATE, "later",
     "Each row's item is found as § The work item, How a row's item is found, says.", None),
    ("later reopen: a new row by step 2, groomed", STATE, "later",
     "A row with a new `F<n>` and no item is filed by step 2's command and groomed by step 3 "
     "when a hold blocks it", None),
    ("later reopen: a revised row never re-filed", STATE, "later",
     "A revised row, one the reopen's serials changed whose `F<n>` already has an item, is "
     "never filed again", None),
    ("later reopen: reshape pending at the close, filed or not", STATE, "later",
     "At the reopen's close (R4), whether or not R3 filed a row, the Report names every "
     "revised row R3 did not reshape whose item is open\n  `revised, reshape pending`",
     (", whether or not R3 filed a row", "")),
    ("later reopen: removed rows, drop pending", STATE, "later",
     "every row of the table before the reopen whose item is open and that the approved "
     "table no longer holds `removed, drop pending (item <id>)`, never dropped unasked",
     (", never dropped unasked", "")),
    ("R4: names revised and removed rows first", STATE, "reopens",
     "with a store and an impact list naming G3, the Report first "
     "names each revised row R3 did not reshape whose item is open `revised, reshape "
     "pending`", None),
    ("store-less: the approved table's new rows", STATE, "reopens",
     "Store-less, R3 never matches: the Report lists the approved table's new rows to file, "
     "names its revised rows `revised, reshape pending`", None),
    ("G3 re-run: a revised row's own item by the rule", GATES, "g3",
     "at a G3 re-run, a revised row's own item (found as `references/state.md` § The work "
     "item, How a row's item is found, says) is not a duplicate", None),
    ("moves: the approved item set's new rows", MOVES, "moves_after",
     "its own record files the new rows of the item set its G3 re-run approved, and names "
     "the revised and removed ones in its Report", None),
    ("Report: the pending line", F_SKILL, "freport",
     "**Pending:** <each `revised, reshape pending` and `removed, drop pending (item <id>)` "
     "row a reopen left, store-less `removed, drop pending` | none>", None),
    ("store-less: removed rows without an id", STATE, "reopens",
     "each row of the table before the reopen that the approved table no longer holds "
     "`removed, drop pending`, with no item id", None),
    # the review brief's G3 listing
    ("review brief: the G3 listing", REVIEW, "planrev",
     "<at gate G3:> The store's open items, for the duplicate check (`$WI ls --status "
     "todo,doing,blocked,grooming,parked --json`: each item's id, title, status, parent and "
     "summary, so a G3 re-run finds a revised row's own item as the `foundation` skill's "
     "`references/state.md` § The work item, How a row's item is found, says):", None),
    ("review brief: the no-store line", REVIEW, "planrev",
     "<the listing | no store: the duplicate check is skipped>", None),
    ("review brief: G3 alone", REVIEW, "planrev",
     "The `<at gate G3:>` lines go in at gate G3 alone", None),
    # the SKILL.md pointers
    ("foundation Step 4: the item set", F_SKILL, "fstep4",
     "its filing columns make it the item set gate G3 reviews and the filing files", None),
    ("foundation Step 5: the filing check", F_SKILL, "fstep5", "run the filing check", None),
    ("foundation gates: G3 shows the item set", F_SKILL, "fgates",
     "gate G3 always, showing the item set it files", None),
    ("dev-cycle G3: shows the item set", DC, "dcg3",
     "showing the item set it files", None),
    ("dev-cycle G3: points at § 3", DC, "dcg3",
     "(the `foundation` skill's `references/gates.md` § 3)", None),
]

# (key, file, scope, phrase that must stay out; the mutant appends it to the scope)
ABSENT = [
    ("the old step 2 gone", STATE, "filing",
     "File each feature of the plan serial's Features table as an item"),
    ("the old cut-short close gone", STATE, "cutshort", "then step 5. That"),
    ("the old moved steps gone", STATE, "moved", "steps 2–5 above"),
    ("no separate manifest", ARTS, None, "## Filing manifest"),
    ("no separate manifest (state)", STATE, None, "manifest"),
    ("no separate manifest (gates)", GATES, None, "manifest"),
    ("the old R3 found", STATE, "reopens", "the revised features are not all filed"),
    ("the old store-less list", STATE, "reopens", "the Report lists the revised features to file"),
    ("no reshape pending only at a filing", STATE, "later",
     "never filed again: the Report names it"),
    ("the old later-reopen filing", STATE, "later",
     "files the revised features the impact list names"),
    ("no double-quoted title", STATE, "filing", "$WI add \"<Title>\""),
    ("no description in an argument", STATE, "filing", "--desc \"<Acceptance"),
    ("the old cut-short steps", STATE, "cutshort", "then steps 5 and 6"),
    ("no second match in step 5", STATE, "filing", "stands in for this check's match"),
    ("no second match in § Older series", STATE, "older", "in place of step 5's match"),
    ("no impact-list filing", STATE, "later", "that the impact list names. Step 5's check"),
    ("moves: no new rows on the impact list", MOVES, "moves_step2",
     "one added only at the G3 re-run included"),
    ("no suffix-only lookup outside the rule", STATE, "filing",
     "whose `summary` ends with `§ Features, F<n>`"),
    ("no filed-id dep outside the rule", STATE, "filing", "an earlier row's filed id"),
    ("no plan-serial-only filing", STATE, "filing", "the plan serial's Features table"),
    ("no second definition in a later reopen", STATE, "later",
     "the Features table of the latest serial"),
    ("no plain Features-table filing in Step 5", F_SKILL, "fstep5",
     "exactly the Features table's rows"),
    ("no defaults over filing columns", STATE, "older",
     "goes through step 2's command with Title its Feature cell"),
]

# The open statuses of a work-item store: every status but done and dropped (parked is open).
OPEN = {"todo", "doing", "blocked", "grooming", "parked"}


def listed_statuses(texts):
    m = re.search(r"`\$WI ls --status\s+([a-z,]+) --json`", scoped(texts, REVIEW, "planrev"))
    return set(m.group(1).split(",")) if m else set()


FILING_ORDER = ["2. File exactly the rows", "4. File each factored-out aspect",
                "5. **The filing check**", "6. `$WI done <plan item>"]


def header(texts):
    """The Features template's header cells."""
    for line in scoped(texts, ARTS, "features").splitlines():
        if line.startswith("| Id | Feature |"):
            return [c.strip() for c in line.strip().strip("|").split("|")]
    return []


def first(s, phrase):
    m = re.search(pattern(phrase), s)
    return m.start() if m else -1


def problems(texts):
    out = []
    for key, f, scope, phrase, _ in PRESENT:
        if flat(phrase) not in flat(scoped(texts, f, scope)):
            out.append(key)
    for key, f, scope, phrase in ABSENT:
        if flat(phrase) in flat(scoped(texts, f, scope)):
            out.append(key)
    if listed_statuses(texts) != OPEN:
        out.append("the open statuses")
    if header(texts) != COLUMNS:
        out.append("the Features header")
    idx = [first(scoped(texts, STATE, "filing"), p) for p in FILING_ORDER]
    if not (all(i >= 0 for i in idx) and idx == sorted(idx)):
        out.append("the filing order")
    # The pointer the filing writes is the one the check reads, and the one artifacts names.
    cmd = re.search(r"<<'DESC'\n\s*<Acceptance, with its ids>\. (test plan: [^\n]*)\n\s*DESC",
                    scoped(texts, STATE, "filing"))
    if not cmd or cmd.group(1) != POINTER or "`" + POINTER + "`" not in scoped(
            texts, ARTS, "features"):
        out.append("one pointer")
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
                self.assertIn(key, problems(texts))

    def test_each_absent_phrase_restored(self):
        for key, f, scope, phrase in ABSENT:
            with self.subTest(key):
                region = scoped(self.texts, f, scope)
                texts = with_file(self.texts, f, self.texts[f].replace(
                    region, region + "\n" + phrase + "\n", 1))
                self.assertIn(key, problems(texts))

    def test_each_column_dropped(self):
        line = "| Id | Feature | " + " | ".join(COLUMNS[2:]) + " |"
        self.assertIn(line, self.texts[ARTS])
        for col in COLUMNS[2:]:
            with self.subTest(col):
                texts = with_file(self.texts, ARTS, self.texts[ARTS].replace(
                    line, line.replace(f" {col} |", "", 1), 1))
                self.assertIn("the Features header", problems(texts))

    def test_each_status_dropped(self):
        line = "--status\ntodo,doing,blocked,grooming,parked --json"
        self.assertIn(line, self.texts[REVIEW])
        for st in sorted(OPEN):
            with self.subTest(st):
                kept = ",".join(x for x in "todo,doing,blocked,grooming,parked".split(",")
                                if x != st)
                texts = with_file(self.texts, REVIEW, self.texts[REVIEW].replace(
                    line, "--status\n" + kept + " --json", 1))
                self.assertIn("the open statuses", problems(texts))
        texts = with_file(self.texts, REVIEW, self.texts[REVIEW].replace(
            line, "--status\ntodo,doing,blocked,grooming,parked,done --json", 1))
        self.assertIn("the open statuses", problems(texts))

    def test_check_before_filing(self):
        s = mutate(self.texts[STATE], "5. **The filing check**", "5. **The check**")
        s = mutate(s, "2. File exactly the rows", "2. **The filing check** File exactly the "
                   "rows")
        self.assertIn("the filing order", problems(with_file(self.texts, STATE, s)))

    def test_close_before_check(self):
        s = mutate(self.texts[STATE], "6. `$WI done <plan item>", "6. `$WI done <the plan>")
        s = mutate(s, "5. **The filing check**", "6. `$WI done <plan item> then 5. **The "
                   "filing check**")
        self.assertIn("the filing order", problems(with_file(self.texts, STATE, s)))

    def test_pointer_differs(self):
        for f, old, new in (
            (STATE, "--json <<'DESC'\n<Acceptance, with its ids>. " + POINTER,
             "--json <<'DESC'\n<Acceptance, with its ids>. test plan: <series path> F<n>"),
            (ARTS, "then `" + POINTER + "`", "then `test plan: F<n>`"),
        ):
            with self.subTest(f):
                texts = with_file(self.texts, f, mutate(self.texts[f], old, new))
                self.assertIn("one pointer", problems(texts))


if __name__ == "__main__":
    unittest.main()
