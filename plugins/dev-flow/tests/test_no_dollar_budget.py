"""No dollar budget in dev-cycle, investigate, librarian-mode and foundation (item 3afc, F1
and F3; answer 416; foundation's files added by item 2db6, F2).

The operator ruled (answer 416) that the dev cycle keeps no dollar budget: agent work on a
subscription is weighed in time and weekly quota. This test holds the text to that:

- PATTERNS P1-P8 are scanned over the whole text of every file in FILES, fenced code
  included, with any whitespace between the words of P4-P7, so a phrase wrapped across a
  line break is found; a hit's line is its match's first. A few exact
  substrings may still name an older record's lines; ALLOW lists each, and each must occur
  exactly once in its file. It is cut out (its newlines kept, so line numbers hold) before
  the scan. Any other hit fails, reported as (file, pattern id, line).
- The cap is pinned from the fourth counted review on, in bindings.md, SKILL.md and
  decide-alone.md; bindings.md's finish round past the fourth review carries the
  `decided:` line under a caller and its `dispatch:` signal standalone, its must-fix
  trend counts each review once, resume.md honours an older spend waiver only while CAP
  is `UNDER`, and the reverted "ordinary round" and unscoped finish-round sentences stay
  out.
- bindings.md has § Never in a brief and § The round tally; the three briefs and SKILL.md's
  Red flags point at § Never in a brief; record-lines.md carries the `must-fix:` shape and
  the continue-the-plan-phase rule.

Every check is proved by a mutant, applied to an in-memory copy of the text: a literal
splice per pattern (each asserting its own id on its own file), P4-P7 wrapped across a
line break, the old "ordinary round" and unscoped finish-round sentences restored, the
waiver's `UNDER` scope removed, ` $7` spliced into each
file, an ALLOW substring duplicated, a file emptied, and each pinned or structural part
deleted.

Standard library only. Run from plugins/dev-flow:

    python3 -m unittest discover -s tests -q
"""
import re
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
SKILLS = PLUGIN / "skills"

SKILL = "dev-cycle/SKILL.md"
BINDINGS = "dev-cycle/references/bindings.md"
RECORD = "dev-cycle/references/record-lines.md"
RESUME = "dev-cycle/references/resume.md"
ROUTING = "dev-cycle/references/model-routing.md"
AGENT_BRIEF = "dev-cycle/references/agent-brief.md"
REVIEW_BRIEF = "dev-cycle/references/review-brief.md"
FIX_LOOP = "dev-cycle/references/fix-loop.md"
TROUBLE = "dev-cycle/references/troubleshooting.md"
INV_FORMAT = "investigate/references/investigation-format.md"
LIB_SKILL = "librarian-mode/SKILL.md"
CYCLE_BINDINGS = "librarian-mode/references/cycle-bindings.md"
DECIDE_ALONE = "librarian-mode/references/decide-alone.md"
BUDGET = "librarian-mode/references/budget.md"
FOUND_SKILL = "foundation/SKILL.md"
FOUND_STATE = "foundation/references/state.md"
FOUND_GATES = "foundation/references/gates.md"
FOUND_MOVES = "foundation/references/moves.md"
FOUND_ARTIFACTS = "foundation/references/artifacts.md"

FILES = [SKILL, BINDINGS, RECORD, RESUME, ROUTING, AGENT_BRIEF, REVIEW_BRIEF, FIX_LOOP,
         TROUBLE, INV_FORMAT, LIB_SKILL, CYCLE_BINDINGS, DECIDE_ALONE, BUDGET,
         FOUND_SKILL, FOUND_STATE, FOUND_GATES, FOUND_MOVES, FOUND_ARTIFACTS]

PATTERNS = {
    "P1": r"\$[0-9]",
    "P2": r"\$<[a-z]+>",
    "P3": r"`(budget|cost):",
    "P4": r"(?i)spend\s+budget",
    "P5": r"Estimated\s+cost:",
    "P6": r"(?i)convergence\s+stop",
    "P7": r"answer\s+176",
    # F3: the quota sense's dropped dollar and ask-only keys
    "P8": r"room_usd|usd_per_point|ask_above_usd|ask_above_points|before_reset_share",
}

ALLOW = [
    (RESUME, "$3 == s {print $1}"),
    (RESUME, "A *pair* is a `target:` line and the lines after it, up to\n"
             "the next `target:` line; an older record also wrote a `budget:` line beside "
             "each `target:`\nline, which no fact reads."),
    (RESUME, "`budget:`, `cost:`"),
    (RESUME, "an older record's\n`decided:` line of class `spend` (authority `answer 176`)"),
    (RECORD, "- Older records carry `budget:` and `cost:` lines (a phase's dollar budget and "
             "spend\n  checks, retired by answer 416). They are riders read by nothing in "
             "the cycle, except\n  `bindings.md` § Decisions' two legacy clauses and § The "
             "round tally; usage-report reads\n  them on older records."),
    (BINDINGS, "(an older record's `budget:` line whose source names an answer counts the "
               "same)"),
    (BINDINGS, "(and an older phase's `cost:` must-fix count)"),
    (BINDINGS, "the older record's `cost:` line recorded"),
    # the foundation loop's rule 4 says its record carries none
    (SKILL, "A foundation record holds no `budget:` line"),
]

PINNED = [
    (BINDINGS, "**The cap is reached** at the phase's fourth counted review and at every "
               "counted review after it"),
    (SKILL, "**The cap.** Rounds 1-3 open unasked; from the fourth counted review on, the "
            "cap holds."),
    (DECIDE_ALONE, "the cap, reached from the fourth counted review on"),
    (BINDINGS, "Under a caller, a finish round the guard lets open carries the `decided:` "
               "line above; standalone, its `dispatch:` signal."),
    # the trend counts each review once, an older phase's two lines for one review included
    (BINDINGS, "one entry per review `<n>` — an older spend-check line counts for the "
               "counted verdict before it, its last one per verdict — the `must-fix:` line "
               "preferred where both name a review, so a resumed older phase is never counted "
               "twice"),
    # an older spend waiver is honoured only under the cap
    (RESUME, "or, while CAP is `UNDER`, an older record's"),
    (RESUME, "At `AT_CAP` an older waiver is not honoured: apply SKILL.md § Step 4.3: a "
             "stop and carry, a finish round under its guard, or a raise."),
]
# The loosening answer 416 reverted: no round but the finish round opens unasked past the
# fourth review, so none is "an ordinary round" there.
FORBIDDEN = [
    (BINDINGS, "lets open is an ordinary round"),
    # unscoped: a standalone run writes no `decided:` line
    (BINDINGS, "A finish round the guard lets open carries the `decided:` line above."),
]
UNSCOPED = "A finish round the guard lets open carries the `decided:` line above."
OLD_ORDINARY = ("A round past the fourth review that the guard lets open is an ordinary "
                "round: no `decided:` line.")

HEADINGS = [(BINDINGS, "## Never in a brief"), (BINDINGS, "## The round tally")]
POINTER = "§ Never in a brief"
POINTER_FILES = [AGENT_BRIEF, REVIEW_BRIEF, FIX_LOOP]
MUST_FIX_SHAPE = "`must-fix: <UTC> <phase> after review <n> — <m>`"
REPLAN = ("A new plan run on a plan that already cleared, with no build since, is the same "
          "mode and ref")

MUTANTS = [
    # (number, file, splice, the pattern id it must be reported under)
    (1, ROUTING, "review opus; $6.10 of $22)", "P1"),
    (2, BINDINGS, "- **the budget**: the phase's last `cost:` line shows spent at or over "
                  "the amount in force", "P3"),
    (3, BINDINGS, "- **the convergence stop**: from the fourth counted review on", "P6"),
    (4, RECORD, "- `budget: <UTC> <phase> $<total> — <source>`", "P2"),
    (5, BINDINGS, "(`$<spent> of $<budget> after review <n>, weekly <u>% used`)", "P2"),
    (6, AGENT_BRIEF, "(`bindings.md` § Spend budget)", "P4"),
    (7, CYCLE_BINDINGS, "**Spend budget** (the `dev-cycle` skill's `references/bindings.md`",
     "P4"),
    (8, SKILL, "an `Estimated cost:` over its build's default", "P5"),
    (9, CYCLE_BINDINGS, "(authority `answer 176`)", "P7"),
    (10, BUDGET, "`room_usd`", "P8"),
]
# The same phrases wrapped across a line break: the scan reads the whole text.
WRAPPED = [
    (AGENT_BRIEF, "(`bindings.md` § Spend\nbudget)", "P4"),
    (SKILL, "an Estimated\n   cost: over its build's default", "P5"),
    (BINDINGS, "- **the convergence\n  stop**: from the fourth counted review on", "P6"),
    (CYCLE_BINDINGS, "(authority `answer\n176`)", "P7"),
]


PINNED_FINISH = PINNED[3][1]


def load():
    return {f: (SKILLS / f).read_text(encoding="utf-8") for f in FILES}


def collapse(text):
    return " ".join(text.split())


def section(text, heading):
    start = text.index("\n" + heading + "\n")
    nxt = text.find("\n## ", start + 1)
    return text[start:] if nxt < 0 else text[start:nxt]


def allow_problems(texts):
    out = []
    for f in FILES:
        if not texts.get(f, "").strip():
            out.append(f"{f}: missing or empty")
    for f, sub in ALLOW:
        n = texts.get(f, "").count(sub)
        if n != 1:
            out.append(f"{f}: allowed text occurs {n} times, not once: {sub[:50]!r}")
    return out


def scan(texts):
    """Every (file, pattern id, line) hit outside the allowed substrings, over the whole
    text, so a phrase wrapped across lines is found; the line is the match's first."""
    hits = []
    for f in FILES:
        text = texts.get(f, "")
        for af, sub in ALLOW:
            if af == f:
                # a NUL that no pattern matches, and the newlines, so lines hold
                text = text.replace(sub, "\0" + "\n" * sub.count("\n"))
        for pid, pat in PATTERNS.items():
            for m in re.finditer(pat, text):
                hits.append((f, pid, text.count("\n", 0, m.start()) + 1))
    return sorted(hits)


def pin_problems(texts):
    out = [f"{f}: pinned sentence missing: {s[:50]!r}" for f, s in PINNED
           if collapse(s) not in collapse(texts[f])]
    out += [f"{f}: reverted text back: {s!r}" for f, s in FORBIDDEN
            if collapse(s) in collapse(texts[f])]
    lines = {f: texts[f].splitlines() for f in texts}
    out += [f"{f}: no {h!r}" for f, h in HEADINGS if h not in lines[f]]
    out += [f"{f}: no pointer to {POINTER}" for f in POINTER_FILES
            if POINTER not in collapse(texts[f])]
    try:
        red = section(texts[SKILL], "## Red flags")
    except ValueError:
        red = ""
    if POINTER not in collapse(red):
        out.append(f"{SKILL}: Red flags carry no pointer to {POINTER}")
    if MUST_FIX_SHAPE not in texts[RECORD]:
        out.append(f"{RECORD}: no must-fix: shape")
    if collapse(REPLAN) not in collapse(texts[RECORD]):
        out.append(f"{RECORD}: no continue-the-plan-phase rule")
    return out


def splice(texts, f, extra):
    out = dict(texts)
    out[f] = out[f].rstrip("\n") + "\n" + extra + "\n"
    return out


def drop(texts, f, phrase):
    """`phrase` (matched across any whitespace) taken out of file `f`."""
    pattern = r"\s+".join(re.escape(w) for w in phrase.split())
    mutated, n = re.subn(pattern, "", texts[f], count=1)
    assert n == 1, (f, phrase[:40])
    out = dict(texts)
    out[f] = mutated
    return out


class TestNoDollarBudget(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.texts = load()

    def test_files_exist_and_allow_list_holds(self):
        self.assertEqual(allow_problems(self.texts), [])

    def test_no_banned_text(self):
        self.assertEqual(scan(self.texts), [])

    def test_pins_and_structure(self):
        self.assertEqual(pin_problems(self.texts), [])


class TestMutants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.texts = load()

    def test_literal_mutants(self):
        for number, f, extra, pid in MUTANTS:
            with self.subTest(number):
                hits = scan(splice(self.texts, f, extra))
                self.assertIn(pid, {p for hf, p, _ in hits if hf == f})
                if number == 4:
                    self.assertIn("P3", {p for hf, p, _ in hits if hf == f})

    def test_wrapped_mutants(self):
        for f, extra, pid in WRAPPED:
            with self.subTest(extra):
                hits = scan(splice(self.texts, f, extra))
                self.assertIn(pid, {p for hf, p, _ in hits if hf == f})

    def test_hit_line_from_offset(self):
        texts = splice(self.texts, AGENT_BRIEF, "x\n(`bindings.md` § Spend\nbudget)")
        want = texts[AGENT_BRIEF].rstrip("\n").count("\n")  # the line holding "§ Spend"
        self.assertIn((AGENT_BRIEF, "P4", want), scan(texts))

    def test_ordinary_round_restored(self):
        new = PINNED_FINISH
        texts = drop(self.texts, BINDINGS, new)
        texts[BINDINGS] += "\n" + OLD_ORDINARY + "\n"
        problems = pin_problems(texts)
        self.assertTrue(any("reverted text back" in x for x in problems), problems)
        self.assertTrue(any("pinned sentence missing" in x for x in problems), problems)

    def test_unscoped_finish_round_restored(self):
        texts = drop(self.texts, BINDINGS, PINNED_FINISH)
        texts[BINDINGS] += "\n" + UNSCOPED + "\n"
        problems = pin_problems(texts)
        self.assertTrue(any("reverted text back" in x for x in problems), problems)
        self.assertTrue(any("pinned sentence missing" in x for x in problems), problems)

    def test_waiver_honoured_at_cap(self):
        # the pre-fix Group D text: the waiver taken whatever CAP reads
        texts = drop(self.texts, RESUME, "or, while CAP is `UNDER`,")
        texts = drop(texts, RESUME, PINNED[-1][1])
        problems = pin_problems(texts)
        self.assertEqual(len([x for x in problems if "pinned sentence missing" in x]), 2,
                         problems)

    def test_every_pattern_has_a_literal_mutant(self):
        self.assertEqual({m[3] for m in MUTANTS}, set(PATTERNS))

    def test_generic_dollar_in_each_file(self):
        for f in FILES:
            with self.subTest(f):
                hits = scan(splice(self.texts, f, " $7"))
                self.assertIn((f, "P1"), {(hf, p) for hf, p, _ in hits})

    def test_duplicated_allowed_text(self):
        for f, sub in ALLOW:
            with self.subTest(sub[:40]):
                self.assertNotEqual(allow_problems(splice(self.texts, f, sub)), [])

    def test_emptied_file(self):
        for f in FILES:
            with self.subTest(f):
                texts = dict(self.texts)
                texts[f] = ""
                self.assertIn(f"{f}: missing or empty", allow_problems(texts))

    def test_pinned_sentences_deleted(self):
        for f, s in PINNED:
            with self.subTest(s[:40]):
                self.assertNotEqual(pin_problems(drop(self.texts, f, s)), [])

    def test_headings_deleted(self):
        for f, h in HEADINGS:
            with self.subTest(h):
                texts = dict(self.texts)
                texts[f] = texts[f].replace("\n" + h + "\n", "\n", 1)
                self.assertNotEqual(pin_problems(texts), [])

    def test_pointers_deleted(self):
        for f in POINTER_FILES:
            with self.subTest(f):
                texts = dict(self.texts)
                texts[f] = texts[f].replace(POINTER, "§ Elsewhere")
                self.assertNotEqual(pin_problems(texts), [])
        texts = dict(self.texts)
        red = section(texts[SKILL], "## Red flags")
        texts[SKILL] = texts[SKILL].replace(red, red.replace(POINTER, "§ Elsewhere"))
        self.assertNotEqual(pin_problems(texts), [])

    def test_must_fix_shape_and_replan_deleted(self):
        for phrase in (MUST_FIX_SHAPE, REPLAN):
            with self.subTest(phrase[:40]):
                self.assertNotEqual(pin_problems(drop(self.texts, RECORD, phrase)), [])


if __name__ == "__main__":
    unittest.main()
