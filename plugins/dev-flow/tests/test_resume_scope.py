"""The resume reduction reads each pair on its own: a `target:` line and the lines after it.

dev-cycle's references/resume.md § The reduction scopes LANDED, PHASE, FRESH's last
verdict, ROUNDS, RETRIES and VARIANT to the current pair: "the lines after the record's
last `target:` line, or the whole record when it has none". A record may hold several
pairs, and a fresh pair with nothing after it must read RIDERS (S1), never the verdict or
the landing of the pair before it; a record with one `target:` line, or none, reduces
exactly as it did before the scoping.

This test holds a small model of the reduction. Which facts are scoped is read from the
text, fact by fact, so a mutant of the text (one fact's scope clause removed) changes
what the model computes. The model is run over fixture records: two-pair records reduce
to S1 (and the retry, variant and round fixtures to their own states), and each scope
clause's mutant changes a state or the fact it scopes; one-pair records and records with
no `target:` line reduce the same with every clause and with none. Text checks pin the
paragraph that says why, the clause on exactly the six facts, SKILL.md's Step 0.3
reducing before it writes, `budget:` named in § The reduction only where the pair is
defined (an older record's line no fact reads), and CAP read from ROUNDS alone; each is
proved by a mutant.

Standard library only. Run from plugins/dev-flow:

    python3 -m unittest discover -s tests -q
"""
import re
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
DEV_CYCLE = PLUGIN / "skills" / "dev-cycle"
RESUME = DEV_CYCLE / "references" / "resume.md"
SKILL = DEV_CYCLE / "SKILL.md"

CLAUSE = ("the lines after the record's last `target:` line, or the whole record when "
          "it has none")

# The facts of § The reduction by number, and the ones the clause scopes.
FACTS = {0: "SINK", 1: "LANDED", 2: "PHASE", 3: "fresh", 4: "ROUNDS", 5: "RETRIES",
         6: "VARIANT", 7: "GATE", 8: "LIVE", 9: "REMNANT", 10: "MERGED"}
SCOPED = {1: "LANDED", 2: "PHASE", 3: "FRESH", 4: "ROUNDS", 5: "RETRIES",
          6: "VARIANT"}

WHY = [
    "**Each pair reduces on its own.** A *pair* is a `target:` line and the lines after "
    "it, up to the next `target:` line; an older record also wrote a `budget:` line beside "
    "each `target:` line, which no fact reads.",
    "A record may hold several pairs (a build on a planned item writes its own), and each "
    "resumes on its own: "
    "LANDED, PHASE, FRESH's last verdict, ROUNDS, RETRIES and VARIANT read only the "
    "current pair, as each fact below says, so a fresh pair with nothing after it reads "
    "`RIDERS`, never the verdict or the landing of the pair before it.",
    "This changes nothing for a record whose phase lines all follow its last `target:` "
    "line, which is any record with one `target:` line or none;",
    "and LANDED reads as before on every record Step 0.3 alone writes: Step 0.4 reduces "
    "before Step 0.3 writes, and a record holding a `landed:` line is S2, terminal, so "
    "Step 0.3 never writes a pair after one.",
]
MODE_LINE = ("The mode and the workspace are the record's last `target:` line's, never "
             "this invocation's words.")
STEP_03 = ("before anything below writes a line or adds a worktree, Step 0.4 reduces the "
           "record and the repository as they stand, so this run's own writes never read "
           "as an interrupted one")


def collapse(text):
    return " ".join(text.split())


def section(text, heading):
    start = text.index("\n" + heading + "\n")
    end = text.index("\n## ", start + 1)
    return text[start:end]


def fact_blocks(text):
    """§ The reduction's numbered facts: {number: block text}."""
    sec = section(text, "## The reduction")
    marks = list(re.finditer(r"(?m)^(\d+)\. \*\*", sec))
    blocks = {}
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(sec)
        blocks[int(m.group(1))] = sec[m.start():end]
    # the last block runs into CHANNEL's paragraph; cut it there
    last = max(blocks)
    blocks[last] = blocks[last].split("\n**CHANNEL**")[0]
    return blocks


def scoped_facts(text):
    """The names of the facts whose block carries the scope clause."""
    blocks = fact_blocks(text)
    return {SCOPED[n] for n in SCOPED if CLAUSE in collapse(blocks.get(n, ""))}


def remove_clause(text, number):
    """A mutant: fact `number`'s scope clause removed, the rest of the text as is."""
    blocks = fact_blocks(text)
    block = blocks[number]
    words = CLAUSE.split()
    pattern = r"\s+".join(re.escape(w) for w in words)
    mutated, n = re.subn(pattern, "", block)
    assert n >= 1, f"fact {number} carries no clause to remove"
    return text.replace(block, mutated, 1)


# ---- the model ------------------------------------------------------------------------

PHASE_KINDS = ("dispatch", "return", "verdict", "landed")
HELPER_ROLES = ("scribe", "scout", "research-lane", "research-verifier", "synthesis")


def kind(line):
    return line.split(":", 1)[0]


def is_phase(line):
    k = kind(line)
    if k not in PHASE_KINDS:
        return False
    if k == "dispatch" and line.split()[1] in HELPER_ROLES:
        return False
    return True


def verdict_of(line):
    return line.split()[1]


def scope(lines, scoped):
    if not scoped:
        return lines
    targets = [i for i, ln in enumerate(lines) if kind(ln) == "target"]
    return lines[targets[-1] + 1:] if targets else lines


def mode_of(lines):
    targets = [ln for ln in lines if kind(ln) == "target"]
    return targets[-1].split()[1] if targets else "full"


def reduce(record, scoped, fresh_ats=(), merged=False):
    """Reduce `record` (a list of lines) to (state, facts), scoping the facts named in
    `scoped`. A verdict is fresh when its `at` field is in `fresh_ats`."""
    mode = mode_of(record)

    def fresh(v):
        return v.split(" at ", 1)[1] in fresh_ats

    lines = scope(record, "LANDED" in scoped)
    landed = any(kind(ln) == "landed" for ln in lines)

    lines = scope(record, "PHASE" in scoped)
    phase_lines = [ln for ln in lines if is_phase(ln)]
    if not record:
        phase = "NONE"
    elif not phase_lines:
        phase = "RIDERS"
    else:
        phase = kind(phase_lines[-1]).upper()
    last_phase = phase_lines[-1] if phase_lines else None

    lines = scope(record, "FRESH" in scoped)
    verdicts = [ln for ln in lines if kind(ln) == "verdict"]
    fresh_subject = verdicts[-1] if verdicts else None
    fresh_value = None
    if phase == "VERDICT" and fresh_subject and verdict_of(fresh_subject) != "BLOCKED":
        fresh_value = "CURRENT" if fresh(fresh_subject) else "STALE"

    lines = scope(record, "ROUNDS" in scoped)
    counted = [ln for ln in lines
               if kind(ln) == "verdict" and verdict_of(ln) != "BLOCKED"]
    rounds = len(counted)
    clears = [ln for ln in counted if verdict_of(ln) == "CLEAR"]
    if clears and fresh(clears[-1]):
        rounds -= 1
    cap = "AT_CAP" if rounds >= 4 else "UNDER"

    retry_lines = scope(record, "RETRIES" in scoped)

    def retries(k):
        n = 0
        for ln in retry_lines:
            if kind(ln) != k:
                continue
            n = n + 1 if "BLOCKED" in ln.split() else 0
        return n

    lines = scope(record, "VARIANT" in scoped)
    last_v = None
    last_v_at = -1
    for i, ln in enumerate(lines):
        if kind(ln) == "verdict" and verdict_of(ln) != "BLOCKED":
            last_v, last_v_at = ln, i
    any_v = max((i for i, ln in enumerate(lines) if kind(ln) == "verdict"), default=-1)
    if any(kind(ln) == "conflict" for ln in lines[any_v + 1:]) and any_v >= 0:
        variant = "conflict"
    elif mode == "plan":
        variant = "plan"
    elif last_v is None:
        variant = "review-mode" if mode == "review" else "full"
    elif verdict_of(last_v) == "CLEAR":
        variant = "full"
    else:
        variant = "re-review"

    facts = {"LANDED": landed, "PHASE": phase, "FRESH": fresh_value,
             "fresh_subject": fresh_subject, "ROUNDS": rounds, "CAP": cap,
             "RETRIES_return": retries("return"), "RETRIES_verdict": retries("verdict"),
             "VARIANT": variant}

    # Group P, then groups A-D.
    if landed:
        state = "S2"
    elif merged:
        state = "S2b"
    elif phase == "NONE":
        state = "S0"
    elif phase == "RIDERS":
        state = "S1"
    elif phase == "DISPATCH":
        state = "S3a"
    elif phase == "RETURN":
        status = last_phase.split()[2]
        if status in ("DONE", "DONE_WITH_CONCERNS"):
            state = "S4"
        elif status == "NEEDS_CONTEXT":
            state = "S5"
        elif "setup" in last_phase.split():
            state = "S6a" if facts["RETRIES_return"] < 3 else "S6b"
        else:
            state = "S6c"
    elif phase == "VERDICT":
        v = verdict_of(last_phase)
        if v == "BLOCKED":
            state = "S12"
        elif v == "CLEAR":
            state = ("S7" if fresh_value == "CURRENT"
                     else "S8" if cap == "UNDER" else "S11")
        elif fresh_value == "CURRENT":
            state = ("S11" if v == "SHOW_STOPPER" or cap == "AT_CAP" else "S9")
        else:
            state = "S10" if cap == "UNDER" else "S11"
    else:
        # PHASE LANDED with LANDED no: a pair of the two facts no table row matches.
        state = "UNMATCHED"
    return state, facts


# ---- fixtures -------------------------------------------------------------------------

SERIES = "/repo/.claude-sandbox/investigations/x"
WT = "/repo/.claude/worktrees/x"

PLAN_PAIR = [
    f"target: plan x-1a2b {SERIES}",
    "budget: 2026-12-18T10:00Z plan $40",
    "dispatch: planner opus high round 1",
    "agent: a1",
    f"return: planner DONE {SERIES}",
    "baseline: 0f0f",
    "dispatch: reviewer opus high round 1",
    "agent: a2",
    f"verdict: CLEAR at {SERIES}",
]
BUILD_PAIR = [
    f"target: full x-1a2b {WT}",
    "budget: 2026-12-18T11:00Z build $22",
]
LANDED_BUILD = BUILD_PAIR + [
    "dispatch: implementer opus medium round 1",
    "agent: a3",
    "return: implementer DONE abc123",
    "dispatch: reviewer opus high round 1",
    "agent: a4",
    "verdict: CLEAR at abc123",
    "landed: 9f9f9f",
]
NEXT_PLAN_PAIR = [
    f"target: plan x-1a2b {SERIES}",
    "budget: 2026-12-18T12:00Z plan $80",
]
# a pair that stopped on blocked returns, then a fresh pair blocked once
BLOCKED_PAIR = BUILD_PAIR + [
    "dispatch: implementer opus medium round 1", "agent: b1",
    "return: implementer BLOCKED setup",
    "dispatch: implementer opus medium round 1", "agent: b2",
    "return: implementer BLOCKED setup",
]
FRESH_BLOCKED = BUILD_PAIR + [
    "dispatch: implementer opus medium round 1", "agent: b3",
    "return: implementer BLOCKED setup",
]
# a pair that stopped on NEEDS_CHANGES, then a fresh pair built and returned
CARRIED_PAIR = BUILD_PAIR + [
    "dispatch: implementer opus medium round 1", "agent: c1",
    "return: implementer DONE def456",
    "dispatch: reviewer opus high round 1", "agent: c2",
    "verdict: NEEDS_CHANGES at def456",
    "findings: carried",
]
FRESH_RETURN = BUILD_PAIR + [
    "dispatch: implementer opus medium round 1", "agent: c3",
    "return: implementer DONE fed654",
]
# a plan pair with three NEEDS_CHANGES rounds, then a build with one current round
PLAN_ROUNDS = [PLAN_PAIR[0], PLAN_PAIR[1]] + [
    f"verdict: NEEDS_CHANGES at {SERIES}" for _ in range(3)] + [
    f"verdict: CLEAR at {SERIES}"]
BUILD_ROUND = BUILD_PAIR + [
    "dispatch: implementer opus medium round 1", "agent: d1",
    "return: implementer DONE 777aaa",
    "dispatch: reviewer opus high round 1", "agent: d2",
    "verdict: NEEDS_CHANGES at 777aaa",
]

FIXTURES = {
    # (record, fresh_ats, the state with every clause)
    # under mode full a series path is never HEAD, so the plan's verdict is stale there
    "i_plan_then_build": (PLAN_PAIR + BUILD_PAIR, set(), "S1"),
    "ii_landed_then_plan": (LANDED_BUILD + NEXT_PLAN_PAIR, set(), "S1"),
    "iii_one_pair_landed": (LANDED_BUILD, {"abc123"}, "S2"),
    "iv_plan_then_landed": (PLAN_PAIR + LANDED_BUILD, {"abc123"}, "S2"),
    "v_blocked_then_blocked": (BLOCKED_PAIR + FRESH_BLOCKED, set(), "S6a"),
    "vi_carried_then_return": (CARRIED_PAIR + FRESH_RETURN, set(), "S4"),
    "vii_rounds_then_build": (PLAN_ROUNDS + BUILD_ROUND, {"777aaa"}, "S9"),
    # Step 0.3 died after writing the new `target:` line, before any dispatch
    "viii_plan_then_bare_target": (PLAN_PAIR + [BUILD_PAIR[0]], set(), "S1"),
}
ONE_PAIR = {
    "plan_clear": (PLAN_PAIR, {SERIES}),
    "plan_clear_stale": (PLAN_PAIR, set()),
    "landed": (LANDED_BUILD, {"abc123"}),
    "blocked_thrice": (BLOCKED_PAIR + FRESH_BLOCKED[2:], set()),
    "carried": (CARRIED_PAIR, {"def456"}),
    "build_round": (BUILD_ROUND, {"777aaa"}),
    "riders_only": (BUILD_PAIR, set()),
    "checks_before_target": (["checks: make test"] + PLAN_PAIR, {SERIES}),
    "no_target_older_record": (PLAN_PAIR[1:], {SERIES}),
    "empty": ([], set()),
    "lone_target": ([BUILD_PAIR[0]], set()),
    "decision_then_lone_target": (
        ["decision: 3 which base? — (a) main | (b) dev", BUILD_PAIR[0]], set()),
}
ALL = set(SCOPED.values())


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = RESUME.read_text(encoding="utf-8")
        cls.scoped = scoped_facts(cls.text)

    def run_fixture(self, name, scoped):
        record, fresh_ats, _ = FIXTURES[name]
        return reduce(record, scoped, fresh_ats)


class TestModelFromText(Base):
    def test_the_six_facts_carry_the_clause(self):
        self.assertEqual(self.scoped, ALL)

    def test_no_other_fact_carries_it(self):
        blocks = fact_blocks(self.text)
        self.assertEqual(set(blocks), set(FACTS))
        for n in set(FACTS) - set(SCOPED):
            self.assertNotIn(CLAUSE, collapse(blocks[n]), FACTS[n])

    def test_the_model_states_are_in_the_table(self):
        table = section(self.text, "## The state table")
        for state in {"S0", "S1", "S2", "S3a", "S4", "S6a", "S6b", "S7", "S8", "S9",
                      "S11", "S12"}:
            self.assertIn(f"**{state}**", table, state)


class TestTwoPairs(Base):
    def test_fixtures_reduce_as_stated(self):
        for name, (_, _, want) in FIXTURES.items():
            with self.subTest(name):
                self.assertEqual(self.run_fixture(name, self.scoped)[0], want)

    def test_plan_then_build_reads_riders(self):
        state, facts = self.run_fixture("i_plan_then_build", self.scoped)
        self.assertEqual((state, facts["PHASE"]), ("S1", "RIDERS"))
        self.assertIsNone(facts["fresh_subject"])

    def test_landed_then_plan_is_not_landed(self):
        state, facts = self.run_fixture("ii_landed_then_plan", self.scoped)
        self.assertEqual((state, facts["LANDED"]), ("S1", False))

    def test_the_text_unscoped_reads_the_old_pair(self):
        # with no clause at all, the two-pair records read the pair before
        self.assertEqual(self.run_fixture("i_plan_then_build", set())[0], "S8")
        self.assertEqual(self.run_fixture("ii_landed_then_plan", set())[0], "S2")


class TestMutants(Base):
    """Each scope clause removed from the text changes a state or the fact it scopes."""

    def mutant_scoped(self, number):
        mutated = remove_clause(self.text, number)
        got = scoped_facts(mutated)
        self.assertEqual(got, self.scoped - {SCOPED[number]})
        return got

    def test_landed_clause(self):
        scoped = self.mutant_scoped(1)
        self.assertEqual(self.run_fixture("ii_landed_then_plan", scoped)[0], "S2")

    def test_phase_clause(self):
        scoped = self.mutant_scoped(2)
        state, facts = self.run_fixture("i_plan_then_build", scoped)
        self.assertEqual(facts["PHASE"], "VERDICT")
        self.assertNotEqual(state, "S1")
        self.assertNotEqual(self.run_fixture("ii_landed_then_plan", scoped)[0], "S1")

    def test_fresh_clause(self):
        # Scoped PHASE already keeps FRESH from being read on the old pair's verdict, so
        # the mutant shows in the fact: the verdict FRESH judges is the plan's.
        scoped = self.mutant_scoped(3)
        _, facts = self.run_fixture("i_plan_then_build", scoped)
        self.assertEqual(facts["fresh_subject"], f"verdict: CLEAR at {SERIES}")

    def test_rounds_clause(self):
        scoped = self.mutant_scoped(4)
        state, facts = self.run_fixture("vii_rounds_then_build", scoped)
        self.assertEqual((facts["ROUNDS"], state), (5, "S11"))

    def test_retries_clause(self):
        scoped = self.mutant_scoped(5)
        state, facts = self.run_fixture("v_blocked_then_blocked", scoped)
        self.assertEqual((facts["RETRIES_return"], state), (3, "S6b"))

    def test_variant_clause(self):
        self.assertEqual(
            self.run_fixture("vi_carried_then_return", self.scoped)[1]["VARIANT"], "full")
        scoped = self.mutant_scoped(6)
        state, facts = self.run_fixture("vi_carried_then_return", scoped)
        self.assertEqual((state, facts["VARIANT"]), ("S4", "re-review"))


class TestOnePair(Base):
    """A record with one `target:` line, or none, reduces as it did before the scoping:
    the same state and facts with every clause, with none, and with each one removed."""

    def test_unchanged(self):
        for name, (record, fresh_ats) in ONE_PAIR.items():
            before = reduce(record, set(), fresh_ats)
            with self.subTest(name):
                self.assertEqual(reduce(record, self.scoped, fresh_ats), before)
                for number in SCOPED:
                    scoped = scoped_facts(remove_clause(self.text, number))
                    self.assertEqual(reduce(record, scoped, fresh_ats), before, number)

    def test_one_pair_states(self):
        want = {"plan_clear": "S7", "plan_clear_stale": "S8", "landed": "S2",
                "blocked_thrice": "S6b", "carried": "S9", "build_round": "S9",
                "riders_only": "S1", "checks_before_target": "S7",
                "no_target_older_record": "S7", "empty": "S0",
                "lone_target": "S1", "decision_then_lone_target": "S1"}
        for name, (record, fresh_ats) in ONE_PAIR.items():
            with self.subTest(name):
                self.assertEqual(reduce(record, self.scoped, fresh_ats)[0], want[name])


def why_missing(text):
    """The parts of the why paragraph § The reduction does not carry."""
    body = collapse(section(text, "## The reduction"))
    return [part for part in WHY if collapse(part) not in body]


def step_03_missing(skill_text):
    return STEP_03 not in collapse(skill_text)


def drop(text, phrase):
    """A mutant: `phrase` (whitespace-collapsed) taken out of `text`."""
    pattern = r"\s+".join(re.escape(w) for w in phrase.split())
    mutated, n = re.subn(pattern, "", text, count=1)
    assert n == 1, phrase[:40]
    return mutated


class TestText(Base):
    def test_why_paragraph(self):
        self.assertEqual(why_missing(self.text), [])

    def test_why_paragraph_mutants(self):
        for part in WHY:
            with self.subTest(part[:40]):
                self.assertEqual(why_missing(drop(self.text, part)), [part])

    def test_mode_from_the_last_target(self):
        self.assertIn(MODE_LINE, collapse(self.text))
        self.assertNotIn(MODE_LINE, collapse(drop(self.text, MODE_LINE)))
        self.assertNotIn(MODE_LINE, collapse(self.text.replace(
            "the record's last `target:` line's", "the recorded `target:` line's")))

    def test_none_means_no_lines(self):
        # PHASE NONE is the whole record empty, never an empty current pair
        none = "`NONE` (the record has no lines)"
        riders = "`RIDERS` (it has lines, but no phase line in the current pair)"
        body = collapse(fact_blocks(self.text)[2])
        self.assertIn(none, body)
        self.assertIn(riders, body)
        for part in (none, riders):
            self.assertNotIn(part, collapse(drop(fact_blocks(self.text)[2], part)))

    def test_step_03_reduces_before_it_writes(self):
        skill = SKILL.read_text(encoding="utf-8")
        self.assertFalse(step_03_missing(skill))
        self.assertTrue(step_03_missing(drop(skill, STEP_03)))


OLD_SPEND_CLAUSE = (", or when the phase's spend, read now as `bindings.md` § Spend budget's "
                    "check reads it (read-only: resume writes no `cost:` or `budget:` line), "
                    "is at or over the amount in force")


def budget_count(text):
    """How often `budget:` occurs in § The reduction."""
    return section(text, "## The reduction").count("`budget:`")


def cap_block(text):
    """Fact 4's CAP block: from `**CAP**` to fact 5."""
    block = fact_blocks(text)[4]
    return block[block.index("**CAP**"):]


def cap_problems(text):
    block = collapse(cap_block(text))
    out = [] if "ROUNDS ≥ 4" in block else ["no ROUNDS ≥ 4"]
    return out + [w for w in ("spend", "`cost:`", "`budget:`") if w in block]


class TestNoBudgetInTheReduction(Base):
    def test_budget_only_in_the_pair_definition(self):
        self.assertEqual(budget_count(self.text), 1)
        pair = collapse(WHY[0])
        self.assertIn("`budget:`", pair)
        self.assertIn(pair, collapse(section(self.text, "## The reduction")))

    def test_mutant_budget_in_a_scope_clause(self):
        block = fact_blocks(self.text)[4]
        end = block.index("when it has none") + len("when it has none")
        mutated_block = block[:end] + ", or its `budget:` line" + block[end:]
        mutated = self.text.replace(block, mutated_block, 1)
        self.assertEqual(budget_count(mutated), 2)
        self.assertEqual(scoped_facts(mutated), self.scoped)  # CLAUSE intact

    def test_cap_reads_rounds_only(self):
        self.assertEqual(cap_problems(self.text), [])

    def test_mutant_spend_clause_restored(self):
        old = "`AT_CAP` when ROUNDS ≥ 4"
        self.assertIn(old, self.text)
        mutated = self.text.replace(old, old + OLD_SPEND_CLAUSE, 1)
        self.assertNotEqual(cap_problems(mutated), [])


if __name__ == "__main__":
    unittest.main()
