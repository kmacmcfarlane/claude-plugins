"""The resume reduction reads each pair on its own: a `target:` line and the lines after it.

dev-cycle's references/resume.md § The reduction scopes LANDED, PHASE, FRESH's last
verdict, ROUNDS, RETRIES and VARIANT to the current pair: "the lines after the record's
last `target:` line, or the whole record when it has none". A record may hold several
pairs, and a fresh pair with nothing after it must read RIDERS (S1), never the verdict or
the landing of the pair before it; a record with one `target:` line, or none, reduces
exactly as it did before the scoping.

Item 2db6's F2 scopes three more readings to the current pair, each by its own clause:
GATE's state-scoped arm (with its rule for a pair that holds no phase line: after the last
`target:` line in a record with more than one, else the whole record), LIVE's generation
(from the pair's `target:` line when it holds no other phase line) and MERGED (computed only
when the last phase line in the current pair is a `CLEAR`). Fixtures ix-xii drive them: a
decision raised before a lone `target:` line still reads PENDING (ix); a fresh foundation
pair after an answered gate reads GATE NONE (x); a fresh `full` pair after a plan's `CLEAR`
computes no MERGED (xi); a fresh pair's generation holds only its own agent ids (xii). Each
clause's mutant changes its fixture's fact, and S1's parenthetical names the current pair.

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

Item a4ef adds the one state that writes before its action: S7 on a cleared `plan` pair,
when this run's own path is `full` and the plan's after-`CLEAR` tail has run, writes the
fresh `target: full` line and reduces again, to S1 (resume.md § The state table, A build on
a planned item). The model reads the arm from that paragraph: its clauses, the item status
and the handoff that mark the tail run, and the GATE values that stop it or let it go on.
Fixtures xiii-xx drive it: the build starts (item done, item handed off with its questions
answered, store-less), while a tail not run, a re-plan, a pending blocking question, one
never raised and a foundation record's phase pair stay S7 with nothing written. Each
clause's mutant, and each mutant of those words, changes a fixture's outcome; the sentences
the model does not act on, the intro's pointer, the S7 row's, SKILL.md's Step 0.3 and 0.4
and record-lines.md's are pinned, each proved by a mutant.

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
# F2's clauses, by fact number, and the model flag each sets.
F2_CLAUSES = {
    "GATE": (7, "recorded after the last phase line in the current pair"),
    "GATE_NOPHASE": (7, "in a record with more than one `target:` line, read after its last "
                        "`target:` line"),
    "GATE_WHOLE": (7, "otherwise, read the whole record"),
    "LIVE": (8, "recorded in the current pair since its last phase line that is not a "
                "`dispatch:`"),
    "LIVE_TARGET": (8, "with no such line there, the count starts from the pair's "
                       "`target:` line"),
    "MERGED": (10, "the last phase line in the current pair is a `verdict: CLEAR`"),
}
S1_CLAUSE = ("(the only live case: one raised in the current pair before its first "
             "dispatch, or, in a one-`target:` record, before it — the Frame decision under "
             "its `<U>:frame` pair included)")
S1_OLD = "(the only live case: one raised before the first dispatch)"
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


def f2_scoped(text):
    """The F2 flags whose clause its fact's block carries."""
    blocks = fact_blocks(text)
    return {name for name, (n, clause) in F2_CLAUSES.items()
            if collapse(clause) in collapse(blocks.get(n, ""))}


def remove_f2_clause(text, name):
    """A mutant: F2 clause `name` removed from its fact's block."""
    number, clause = F2_CLAUSES[name]
    block = fact_blocks(text)[number]
    pattern = r"\s+".join(re.escape(w) for w in clause.split())
    mutated, n = re.subn(pattern, "", block)
    assert n == 1, name
    return text.replace(block, mutated, 1)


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


def current_pair(lines):
    targets = [i for i, ln in enumerate(lines) if kind(ln) == "target"]
    return lines[targets[-1] + 1:] if targets else lines


def after_last(lines, pred):
    idx = [i for i, ln in enumerate(lines) if pred(ln)]
    return lines[idx[-1] + 1:] if idx else lines


def gate_of(record, scoped):
    """GATE's state-scoped arm: ANSWERED | PENDING | NONE."""
    region = after_last(record, is_phase)
    if "GATE" in scoped:
        cur = current_pair(record)
        n_targets = sum(1 for ln in record if kind(ln) == "target")
        if any(is_phase(ln) for ln in cur):
            region = after_last(cur, is_phase)
        elif "GATE_NOPHASE" in scoped and n_targets > 1:
            region = cur
        elif "GATE_WHOLE" not in scoped:
            region = cur
    last = None
    for ln in region:
        if kind(ln) in ("decision", "answer"):
            last = kind(ln)
    return {"answer": "ANSWERED", "decision": "PENDING", None: "NONE"}[last]


def is_live_mark(ln):
    return is_phase(ln) and kind(ln) != "dispatch"


def generation_of(record, scoped):
    """LIVE's generation: the cycle agent ids since the last phase line not a dispatch."""
    region = after_last(record, is_live_mark)
    if "LIVE" in scoped:
        cur = current_pair(record)
        if any(is_live_mark(ln) for ln in cur):
            region = after_last(cur, is_live_mark)
        elif "LIVE_TARGET" in scoped:
            region = cur
    ids, helper = set(), False
    for ln in region:
        if kind(ln) == "dispatch":
            helper = ln.split()[1] in HELPER_ROLES
        elif kind(ln) == "agent" and not helper:
            parts = ln.split()
            ids.add(parts[2] if len(parts) > 2 else parts[1])
    return ids


def merged_computed(record, scoped, mode, landed):
    """MERGED is computed (SINK reachable) when LANDED is no, the mode is full or review
    and the last phase line read is a `verdict: CLEAR`."""
    lines = current_pair(record) if "MERGED" in scoped else record
    phases = [ln for ln in lines if is_phase(ln)]
    return (not landed and mode in ("full", "review") and bool(phases)
            and kind(phases[-1]) == "verdict" and verdict_of(phases[-1]) == "CLEAR")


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
             "VARIANT": variant,
             "GATE": gate_of(record, scoped),
             "GENERATION": generation_of(record, scoped),
             "MERGED_COMPUTED": merged_computed(record, scoped, mode, landed)}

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

# (ix) a decision raised before the one `target:` line, nothing after it
DECISION_THEN_FRAME = ["decision: frame — size and spikes? — options: (a) full | (b) lite",
                       f"target: plan U:frame {SERIES}"]
# (x) an answered gate in one foundation pair, then a fresh pair with the same ref
ARCH_PAIR = [
    f"target: plan U:architecture {SERIES}",
    "dispatch: planner opus high — foundation architecture", "agent: planner p1 round 1",
    f"return: planner DONE {SERIES}",
    "baseline: 0f0f",
    "dispatch: reviewer opus high — review", "agent: reviewer r1 round 1",
    f"verdict: CLEAR round 1 at {SERIES}",
    "decision: gate G2 — approve the architecture? — options: (a) approve | (d) reopen",
    "answer: gate G2 — (d) reopen requirements",
]
FRESH_ARCH = [f"target: plan U:architecture {SERIES}"]
# (xi) a plan pair's CLEAR, then a fresh build pair with nothing after it
PLAN_CLEAR = [
    f"target: plan U:requirements {SERIES}",
    "dispatch: planner opus high — foundation requirements", "agent: planner p2 round 1",
    f"return: planner DONE {SERIES}",
    "baseline: 1a1a",
    "dispatch: reviewer opus high — review", "agent: reviewer r2 round 1",
    f"verdict: CLEAR round 1 at {SERIES}",
]
FRESH_FULL = [f"target: full U:charter {WT}"]
# (xii) a pair that died after a dispatch, then a fresh pair with its own dispatch
DIED_PAIR = [f"target: full x-1a2b {WT}",
             "dispatch: implementer opus medium — feature", "agent: implementer A round 1"]
NEXT_DISPATCH = [f"target: full x-1a2b {WT}",
                 "dispatch: implementer opus medium — feature", "agent: implementer B round 1"]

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
    # 2db6 F2: GATE, MERGED and LIVE read the current pair
    "ix_decision_then_lone_target": (DECISION_THEN_FRAME, set(), "S1"),
    "x_answered_gate_then_fresh_pair": (ARCH_PAIR + FRESH_ARCH, {SERIES}, "S1"),
    "xi_plan_clear_then_full": (PLAN_CLEAR + FRESH_FULL, set(), "S1"),
    "xii_died_then_dispatched": (DIED_PAIR + NEXT_DISPATCH, set(), "S3a"),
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
        cls.scoped = scoped_facts(cls.text) | f2_scoped(cls.text)

    def run_fixture(self, name, scoped):
        record, fresh_ats, _ = FIXTURES[name]
        return reduce(record, scoped, fresh_ats)


class TestModelFromText(Base):
    def test_the_six_facts_carry_the_clause(self):
        self.assertEqual(scoped_facts(self.text), ALL)

    def test_f2_clauses_carried(self):
        self.assertEqual(f2_scoped(self.text), set(F2_CLAUSES))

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
        got = scoped_facts(mutated) | f2_scoped(mutated)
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


class TestF2Fixtures(Base):
    """2db6 F2: GATE, LIVE and MERGED read the current pair; each clause's mutant bites."""

    def f2_mutant(self, name):
        mutated = remove_f2_clause(self.text, name)
        got = scoped_facts(mutated) | f2_scoped(mutated)
        self.assertEqual(got, self.scoped - {name})
        return got

    def test_ix_decision_before_lone_target_is_pending(self):
        state, facts = self.run_fixture("ix_decision_then_lone_target", self.scoped)
        self.assertEqual((state, facts["GATE"]), ("S1", "PENDING"))
        facts = self.run_fixture("ix_decision_then_lone_target", self.f2_mutant("GATE_WHOLE"))[1]
        self.assertEqual(facts["GATE"], "NONE")
        for name in set(F2_CLAUSES) - {"GATE_WHOLE"}:
            with self.subTest(name):
                facts = self.run_fixture("ix_decision_then_lone_target",
                                         self.f2_mutant(name))[1]
                self.assertEqual(facts["GATE"], "PENDING")

    def test_x_fresh_pair_reads_gate_none(self):
        state, facts = self.run_fixture("x_answered_gate_then_fresh_pair", self.scoped)
        self.assertEqual((state, facts["GATE"]), ("S1", "NONE"))
        for name in ("GATE", "GATE_NOPHASE"):
            with self.subTest(name):
                facts = self.run_fixture("x_answered_gate_then_fresh_pair",
                                         self.f2_mutant(name))[1]
                self.assertEqual(facts["GATE"], "ANSWERED")

    def test_xi_fresh_full_pair_computes_no_merged(self):
        state, facts = self.run_fixture("xi_plan_clear_then_full", self.scoped)
        self.assertEqual((state, facts["MERGED_COMPUTED"]), ("S1", False))
        facts = self.run_fixture("xi_plan_clear_then_full", self.f2_mutant("MERGED"))[1]
        self.assertTrue(facts["MERGED_COMPUTED"])

    def test_xii_generation_is_the_current_pair(self):
        state, facts = self.run_fixture("xii_died_then_dispatched", self.scoped)
        self.assertEqual((state, facts["GENERATION"]), ("S3a", {"B"}))
        for name in ("LIVE", "LIVE_TARGET"):
            with self.subTest(name):
                facts = self.run_fixture("xii_died_then_dispatched", self.f2_mutant(name))[1]
                self.assertEqual(facts["GENERATION"], {"A", "B"})

    def test_s1_names_the_current_pair(self):
        self.assertEqual(s1_problems(self.text), [])
        mutated = drop(self.text, S1_CLAUSE)
        mutated = mutated.replace("(GATE, the question being any decision the riders carry",
                                  "(GATE, the question being any decision the riders carry "
                                  + S1_OLD, 1)
        self.assertNotEqual(s1_problems(mutated), [])
        self.assertNotEqual(s1_problems(drop(self.text, S1_CLAUSE)), [])


def name_has_early_decision(record):
    """A decision recorded before the record's one `target:` line, no phase line after it."""
    targets = [i for i, ln in enumerate(record) if kind(ln) == "target"]
    return (len(targets) == 1 and any(kind(ln) == "decision" for ln in record[:targets[0]])
            and not any(is_phase(ln) for ln in record[targets[0]:]))


class TestOnePair(Base):
    """A record with one `target:` line, or none, reduces as it did before the scoping:
    the same state and facts with every clause, with none, and with each one removed."""

    def test_unchanged(self):
        for name, (record, fresh_ats) in ONE_PAIR.items():
            before = reduce(record, set(), fresh_ats)
            with self.subTest(name):
                self.assertEqual(reduce(record, self.scoped, fresh_ats), before)
                for number in SCOPED:
                    mutated = remove_clause(self.text, number)
                    scoped = scoped_facts(mutated) | f2_scoped(mutated)
                    self.assertEqual(reduce(record, scoped, fresh_ats), before, number)
                for name in F2_CLAUSES:
                    mutated = remove_f2_clause(self.text, name)
                    scoped = scoped_facts(mutated) | f2_scoped(mutated)
                    got = reduce(record, scoped, fresh_ats)
                    if name == "GATE_WHOLE" and name_has_early_decision(record):
                        # the clause is what keeps this case: without it, GATE reads NONE
                        self.assertEqual(got[1]["GATE"], "NONE", name)
                        continue
                    self.assertEqual(got, before, name)

    def test_one_pair_states(self):
        want = {"plan_clear": "S7", "plan_clear_stale": "S8", "landed": "S2",
                "blocked_thrice": "S6b", "carried": "S9", "build_round": "S9",
                "riders_only": "S1", "checks_before_target": "S7",
                "no_target_older_record": "S7", "empty": "S0",
                "lone_target": "S1", "decision_then_lone_target": "S1"}
        for name, (record, fresh_ats) in ONE_PAIR.items():
            with self.subTest(name):
                self.assertEqual(reduce(record, self.scoped, fresh_ats)[0], want[name])


def s1_problems(text):
    """S1's row names the current pair, and the old parenthetical is gone."""
    table = collapse(section(text, "## The state table"))
    out = [] if collapse(S1_CLAUSE) in table else ["S1 without the current pair"]
    return out + (["S1's old parenthetical"] if S1_OLD in table else [])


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
            # the part dropped from the whole text: fact 2's block, read again, lacks it
            mutated = drop(self.text, part)
            self.assertNotIn(part, collapse(fact_blocks(mutated)[2]))

    def test_step_03_reduces_before_it_writes(self):
        skill = SKILL.read_text(encoding="utf-8")
        self.assertFalse(step_03_missing(skill))
        self.assertTrue(step_03_missing(drop(skill, STEP_03)))


# ---- a4ef: a build on a planned item ------------------------------------------------

BUILD_HEAD = "**A build on a planned item.**"
# the arm's clauses, each a model flag
BUILD_CLAUSES = {
    "ARM": "S7 on a `plan` pair, when this run's own path is `full`",
    "TAIL": "and the plan run's after-`CLEAR` tail has run",
    "STORELESS": "store-less, the tail closes nothing, so its GATE below is all of it",
    "GATE": "→ § The GATE, and no `target:` line is written;",
    "WRITE": "→ Step 0.3 writes this run's `target: full <ref> <workspace>` line,",
    "AGAIN": "and Step 0.4 reduces again:",
    "REPLAN": "An explicit `plan` on a cleared plan (a re-plan) never takes it:",
    "FOUNDATION": ("A foundation record never takes it: Step 0.3 writes nothing there "
                   "(SKILL.md § Step 1, the foundation bullet, rule 1)."),
}
# the tail's two closes, read from the paragraph by the model
DONE_RE = r"shows the item `(\w+)`"
HANDOFF = ("or its handoff naming the series (the tail's `$WI handoff`, blocking questions "
           "open)")
# sentences the model does not act on, each pinned and proved by a mutant
PINNED = {
    "TAIL_OPEN": ("An item whose tail has not run is the plan run interrupted: S7 takes the "
                  "tail up as `plan` says, then Step 6, and the next invocation starts the "
                  "build."),
    "PATH_RULE": ("(SKILL.md § Step 0.3's mode rule: the invocation is neither `plan` nor "
                  "`review <branch>`, and the target already has its series, so Step 1 is "
                  "skipped)"),
}
INTRO_POINTER = ("One state writes and reduces again: § The state table, A build on a "
                 "planned item.")
S7_POINTER = ("then Step 6 — unless this run builds on the plan (below, A build on a "
              "planned item)")
SKILL_POINTERS = (
    "a build on a planned item writes its own `target:` line — after a cleared plan pair, "
    "once Step 0.4 has read S7 (`references/resume.md` § The state table, A build on a "
    "planned item)",
    "so does S7 on a cleared plan pair when this run builds on it, which writes and reduces "
    "again, to S1 (`references/resume.md` § The state table, A build on a planned item)",
)
RECORD_LINES = DEV_CYCLE / "references" / "record-lines.md"
RECORD_POINTER = ("A build on that plan is mode `full`: its line is written after Step 0.4 "
                  "reads the cleared plan pair as S7, and the record is reduced again "
                  "(`resume.md` § The state table, A build on a planned item).")
EVERY = ALL | set(F2_CLAUSES)


def build_paragraph(text):
    table = section(text, "## The state table")
    start = table.index(BUILD_HEAD)
    end = table.index("\n\n", start)
    return table[start:end]


def build_rule(text):
    """The arm as the paragraph states it: its clauses, the item status and handoff that
    mark the tail run, and the GATE values that stop or go on (empty when it is gone)."""
    rule = {"flags": set(), "done": None, "handoff": False, "stop": set(), "go": set()}
    try:
        para = collapse(build_paragraph(text))
    except ValueError:
        return rule
    rule["flags"] = {n for n, c in BUILD_CLAUSES.items() if collapse(c) in para}
    m = re.search(DONE_RE, para)
    rule["done"] = m.group(1) if m else None
    rule["handoff"] = collapse(HANDOFF) in para
    gate = para.find("GATE, the plan's blocking open questions —")
    stop_end = para.find("→ § The GATE", gate)
    go_end = para.find("→ Step 0.3 writes", stop_end)
    if gate >= 0 and stop_end >= 0:
        stop = para[gate:stop_end]
        rule["stop"] = ({"PENDING"} if "`PENDING`" in stop else set()) | (
            {"NONE_OPEN"} if "`NONE` with one open" in stop else set())
    if stop_end >= 0 and go_end >= 0:
        go = para[stop_end:go_end].split(";", 1)[-1]
        rule["go"] = ({"ANSWERED"} if "`ANSWERED`" in go else set()) | (
            {"NONE_OPEN"} if "none open" in go else set())
    return rule


def run(record, rule, fresh_ats, path, item, open_qs=False, foundation=False):
    """Step 0.4 then its action, for a run whose own path is `path`. `item` is the item as
    `$WI show` reads it, (status, its handoff names the series), or None store-less;
    `open_qs`: the plan holds a blocking open question; `foundation`: a foundation record.
    Returns (state, the record as the run leaves it)."""
    flags = rule["flags"]
    state, facts = reduce(record, EVERY, fresh_ats)
    if not (state == "S7" and mode_of(record) == "plan" and "ARM" in flags):
        return state, record
    if foundation and "FOUNDATION" in flags:
        return state, record
    if path != "full" and "REPLAN" in flags:
        return state, record
    if item is None:
        tail_run = "STORELESS" in flags
    else:
        status, handed_off = item
        tail_run = status == rule["done"] or (rule["handoff"] and handed_off)
    if "TAIL" in flags and not tail_run:
        return state, record
    gate = facts["GATE"]
    if "GATE" in flags and ((gate == "PENDING" and "PENDING" in rule["stop"]) or (
            gate == "NONE" and open_qs and "NONE_OPEN" in rule["stop"])):
        return state, record
    go = ((gate == "ANSWERED" and "ANSWERED" in rule["go"])
          or (not open_qs and "NONE_OPEN" in rule["go"]))
    if not go:
        # a GATE value neither arm names: the text leaves the case unsaid
        return "UNMATCHED", record
    if "WRITE" not in flags:
        return state, record
    written = record + [f"target: full x-1a2b {WT}"]
    if "AGAIN" in flags:
        state = reduce(written, EVERY, fresh_ats)[0]
    return state, written


def swap(text, old, new):
    """A mutant: `old` (any whitespace between its words) replaced by `new`, once."""
    pattern = r"\s+".join(re.escape(w) for w in old.split())
    mutated, n = re.subn(pattern, lambda _: new, text, count=1)
    assert n == 1, old[:40]
    return mutated


BLOCKING = "decision: blocking OQ2 — which base? — options: (a) main [recommended] | (b) dev"
DONE_ITEM, HANDED_OFF, OPEN_ITEM = ("done", False), ("doing", True), ("doing", False)
BUILD_FIXTURES = {
    # (record, this run's path, the item, a blocking question open, a foundation record,
    #  the state, whether the run wrote the line)
    "xiii_plan_done_then_build": (PLAN_PAIR, "full", DONE_ITEM, False, False, "S1", True),
    "xiv_handoff_answered_then_build": (
        PLAN_PAIR + [BLOCKING, "answer: blocking OQ2 — (a) main"], "full", HANDED_OFF,
        True, False, "S1", True),
    "xv_store_less_then_build": (PLAN_PAIR, "full", None, False, False, "S1", True),
    "xvi_tail_not_run": (PLAN_PAIR, "full", OPEN_ITEM, False, False, "S7", False),
    "xvii_replan": (PLAN_PAIR, "plan", DONE_ITEM, False, False, "S7", False),
    "xviii_blocking_pending": (PLAN_PAIR + [BLOCKING], "full", HANDED_OFF, True, False,
                               "S7", False),
    "xix_store_less_never_raised": (PLAN_PAIR, "full", None, True, False, "S7", False),
    # U handed off naming the series, its phase pair CLEAR at its gate
    "xx_foundation_phase_pair": (PLAN_CLEAR, "full", HANDED_OFF, False, True, "S7", False),
}
# each clause dropped from the text, and the fixture whose outcome that changes
BUILD_MUTANTS = {
    "ARM": "xiii_plan_done_then_build",
    "TAIL": "xvi_tail_not_run",
    "STORELESS": "xv_store_less_then_build",
    "GATE": "xviii_blocking_pending",
    "WRITE": "xiii_plan_done_then_build",
    "AGAIN": "xiii_plan_done_then_build",
    "REPLAN": "xvii_replan",
    "FOUNDATION": "xx_foundation_phase_pair",
}
# the reviewer's mutants of the paragraph's own words, and the fixture each changes
WORD_MUTANTS = {
    "M1 the handoff route dropped": (
        lambda t: drop(t, HANDOFF), "xiv_handoff_answered_then_build"),
    "M2 ANSWERED dropped from the go arm": (
        lambda t: swap(t, "`ANSWERED`, or none open →", "none open →"),
        "xiv_handoff_answered_then_build"),
    "M7 the done status changed": (
        lambda t: swap(t, "shows the item `done`", "shows the item `doing`"),
        "xiii_plan_done_then_build"),
    "the never-raised stop dropped": (
        lambda t: swap(t, "`PENDING`, or `NONE` with one open (never raised) →",
                       "`PENDING` →"),
        "xix_store_less_never_raised"),
}


class TestBuildOnAPlannedItem(Base):
    """a4ef: a build on a cleared plan pair writes its `full` line and reduces to S1."""

    def setUp(self):
        self.rule = build_rule(self.text)

    def outcome(self, name, rule):
        record, path, item, open_qs, foundation, _, _ = BUILD_FIXTURES[name]
        state, written = run(record, rule, {SERIES}, path, item, open_qs, foundation)
        return state, written != record

    def test_the_rule_as_the_text_states_it(self):
        self.assertEqual(self.rule, {"flags": set(BUILD_CLAUSES), "done": "done",
                                     "handoff": True, "stop": {"PENDING", "NONE_OPEN"},
                                     "go": {"ANSWERED", "NONE_OPEN"}})

    def test_fixtures(self):
        for name, fixture in BUILD_FIXTURES.items():
            with self.subTest(name):
                self.assertEqual(self.outcome(name, self.rule), fixture[-2:])

    def test_the_build_reads_the_fresh_pair(self):
        state, written = run(PLAN_PAIR, self.rule, {SERIES}, "full", DONE_ITEM)
        _, facts = reduce(written, EVERY, {SERIES})
        self.assertEqual((state, facts["PHASE"], facts["GATE"]), ("S1", "RIDERS", "NONE"))
        self.assertEqual(mode_of(written), "full")
        self.assertEqual(written[:-1], PLAN_PAIR)

    def test_clause_mutants(self):
        for name, fixture in BUILD_MUTANTS.items():
            with self.subTest(name):
                rule = build_rule(drop(self.text, BUILD_CLAUSES[name]))
                self.assertEqual(rule["flags"], self.rule["flags"] - {name})
                self.assertNotEqual(self.outcome(fixture, rule),
                                    self.outcome(fixture, self.rule))

    def test_word_mutants(self):
        for name, (mutate, fixture) in WORD_MUTANTS.items():
            with self.subTest(name):
                mutated = mutate(self.text)
                self.assertNotEqual(mutated, self.text)
                rule = build_rule(mutated)
                self.assertNotEqual(rule, self.rule)
                self.assertNotEqual(self.outcome(fixture, rule),
                                    self.outcome(fixture, self.rule))

    def test_paragraph_gone(self):
        rule = build_rule(drop(self.text, build_paragraph(self.text)))
        self.assertEqual(rule["flags"], set())
        self.assertEqual(self.outcome("xiii_plan_done_then_build", rule), ("S7", False))

    def test_other_cases_unchanged(self):
        # every other fixture, run through the arm, reduces and writes as before
        for name, (record, fresh_ats, want) in FIXTURES.items():
            with self.subTest(name):
                self.assertEqual(run(record, self.rule, fresh_ats, "full", DONE_ITEM),
                                 (want, record))
        for name, (record, fresh_ats) in ONE_PAIR.items():
            before = reduce(record, EVERY, fresh_ats)[0]
            if before == "S7" and mode_of(record) == "plan":
                continue  # the arm's own case, driven above
            with self.subTest(name):
                self.assertEqual(run(record, self.rule, fresh_ats, "full", DONE_ITEM),
                                 (before, record))

    def test_pinned_sentences(self):
        # M5: the intro's pointer; M6: the path-full parenthetical; the tail-not-run case
        for name, sentence in list(PINNED.items()) + [("INTRO", INTRO_POINTER)]:
            with self.subTest(name):
                where = (collapse(self.text) if name == "INTRO"
                         else collapse(build_paragraph(self.text)))
                self.assertIn(collapse(sentence), where)
                mutated = drop(self.text, sentence)
                where = (collapse(mutated) if name == "INTRO"
                         else collapse(build_paragraph(mutated)))
                self.assertNotIn(collapse(sentence), where)

    def test_s7_row_points_at_it(self):
        table = collapse(section(self.text, "## The state table"))
        self.assertIn(S7_POINTER, table)
        self.assertNotIn(S7_POINTER, collapse(section(drop(self.text, S7_POINTER),
                                                       "## The state table")))

    def test_skill_and_record_lines_point_at_it(self):
        skill = SKILL.read_text(encoding="utf-8")
        for pointer in SKILL_POINTERS:
            with self.subTest(pointer[:40]):
                self.assertIn(pointer, collapse(skill))
                self.assertNotIn(pointer, collapse(drop(skill, pointer)))
        lines = RECORD_LINES.read_text(encoding="utf-8")
        self.assertIn(RECORD_POINTER, collapse(lines))
        self.assertNotIn(RECORD_POINTER, collapse(drop(lines, RECORD_POINTER)))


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
        self.assertEqual(scoped_facts(mutated), ALL)  # CLAUSE intact

    def test_cap_reads_rounds_only(self):
        self.assertEqual(cap_problems(self.text), [])

    def test_mutant_spend_clause_restored(self):
        old = "`AT_CAP` when ROUNDS ≥ 4"
        self.assertIn(old, self.text)
        mutated = self.text.replace(old, old + OLD_SPEND_CLAUSE, 1)
        self.assertNotEqual(cap_problems(mutated), [])


if __name__ == "__main__":
    unittest.main()
