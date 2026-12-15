"""Key learnings in every research run's output (item 7d02), held by what the files say.

- the synthesis's order in `run-record.md` § The synthesis puts `## Key learnings` right
  after `## Answer`, and § Key learnings defines 3–7 items, the item form with its grade
  and `— changes:` clause, and the grade vocabulary check-synthesis.py accepts;
- the report block carries `KEY LEARNINGS`, and no `KEY FINDINGS` field is left anywhere in
  the plugin;
- the quick run's `answer` form (storage § Shapes) and Step 4 carry Key learnings;
- the KB promote step (storage § Promotion) considers each key learning for a note edit;
- the synthesis check: § The synthesis check runs check-synthesis.py, names the rules the
  script prints, and the research skill runs it in Steps 4 and 9.

Each check is a function returning its problems, proved by a mutant of the real text.

Standard library only. Run from the plugin dir:

    python3 -m unittest discover -s tests -q
"""
import importlib.util
import re
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
RESEARCH = PLUGIN / "skills" / "research"
RUN_RECORD = RESEARCH / "references" / "run-record.md"
STORAGE = RESEARCH / "references" / "storage-and-knowledge-base.md"
SKILL = RESEARCH / "SKILL.md"
SCRIPT = RESEARCH / "scripts" / "check-synthesis.py"
ITEM_FORM = ("- <the learning, one or two sentences> (<grade>) — changes: <the practice or "
             "default it changes, beyond this question>")
GOOD = "- a learning (established) — changes: x"
# one fixture per rule the reference names, each a synthesis that should emit that rule
FIXTURES = {
    "missing-section": "## Answer\nx\n",
    "duplicate-section": "## Answer\nx\n## Key learnings\n" + (GOOD + "\n") * 3
                         + "## Key learnings\n" + GOOD + "\n",
    "misplaced": "## Verification\nx\n## Key learnings\n" + (GOOD + "\n") * 3,
    "count <n>": "## Answer\nx\n## Key learnings\n" + GOOD + "\n",
    "ungraded": "## Answer\nx\n## Key learnings\n- a (likely) — changes: x\n"
                + (GOOD + "\n") * 2,
    "no-change": "## Answer\nx\n## Key learnings\n- a (contested)\n" + (GOOD + "\n") * 2,
}


def text(path):
    return path.read_text(encoding="utf-8")


def flat(s):
    return re.sub(r"\s+", " ", s)


def section(body, heading, level=2):
    """The text under a heading of the given level, up to the next heading at that level or
    above; headings inside fenced blocks are not headings."""
    lines, out, inside, fence = body.splitlines(keepends=True), None, False, False
    for line in lines:
        if line.startswith("```"):
            fence = not fence
        h = None if fence or line.startswith("```") else re.match(r"^(#{1,6}) (.*)$", line)
        if inside:
            if h and len(h.group(1)) <= level:
                break
            out.append(line)
        elif h and len(h.group(1)) == level and h.group(2).strip() == heading:
            inside, out = True, []
    return "".join(out) if out is not None else None


def load_script(path=SCRIPT):
    spec = importlib.util.spec_from_file_location("check_synthesis", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def template_problems(rr):
    """The synthesis order: Answer, then Key learnings, in § The synthesis's fenced block."""
    sec = section(rr, "The synthesis")
    if sec is None:
        return ["no § The synthesis"]
    block = re.search(r"```markdown\n(.*?)```", sec, re.S)
    if not block:
        return ["no synthesis skeleton"]
    heads = [re.match(r"## (\S+(?: \S+)?)", l).group(1)
             for l in block.group(1).splitlines() if l.startswith("## ")]
    heads = [h.split("  ")[0] for h in heads]
    out = []
    if "Answer" not in heads or "Key learnings" not in heads:
        return ["skeleton lacks Answer or Key learnings"]
    if heads.index("Key learnings") != heads.index("Answer") + 1:
        out.append("Key learnings is not right after Answer")
    return out


def definition_problems(rr, script):
    """§ Key learnings: 3 to 7, the item form, the grade vocabulary the script accepts."""
    sec = section(rr, "Key learnings", 3)
    if sec is None:
        return ["no § Key learnings"]
    f = flat(sec)
    out = []
    if f"**{script.MIN_ITEMS} to {script.MAX_ITEMS} things" not in f:
        out.append("count not stated as the script's")
    if ITEM_FORM not in sec:
        out.append("item form missing")
    for g in script.GRADES:
        if f"`{g}`" not in f:
            out.append(f"grade {g} not named")
    if "`, single-source`" not in f:
        out.append("single-source qualifier not named")
    for needle in ("**Not the answer**", "**not the implications**", "negative result"):
        if needle not in f:
            out.append(f"missing: {needle}")
    return out


def report_problems(rr, skill):
    block = section(rr, "The report the run ends with")
    out = []
    if block is None or not re.search(r"(?m)^KEY LEARNINGS: <the synthesis's § Key learnings, "
                                      r"3–7 items", block):
        out.append("report block has no KEY LEARNINGS field")
    if block is not None and "KEY FINDINGS" in block:
        out.append("KEY FINDINGS still in the report block")
    step11 = section(skill, "Step 11 — Report")
    if step11 is None or "`KEY LEARNINGS`" not in flat(step11):
        out.append("Step 11 does not list KEY LEARNINGS")
    return out


def quick_problems(storage, skill):
    out = []
    row = next((l for l in storage.splitlines() if l.startswith("| `answer` |")), "")
    m = re.search(r"Answer with confidence · Key learnings, 3–7 graded items per "
                  r"`run-record.md` § Key learnings · Question recap", row)
    if not m:
        out.append("answer form lacks Key learnings after the answer")
    step4 = section(skill, "Step 4 — Resolve the destination and shape")
    if step4 is None or "its Key learnings right after the answer" not in flat(step4) or \
            "§ Key learnings" not in flat(step4):
        out.append("Step 4's quick path lacks Key learnings")
    return out


def promote_problems(storage, skill):
    out = []
    sec = section(storage, "Promotion", 3)
    if sec is None or "**each key learning is considered for a note edit**" not in flat(sec):
        out.append("§ Promotion does not consider each key learning")
    step10 = section(skill, "Step 10 — Land")
    if step10 is None or "each key learning considered for a note edit" not in flat(step10):
        out.append("Step 10's kb landing does not consider each key learning")
    return out


def emitted(script, body):
    """The rule names check() emits on a fixture body (the part before any `<n>`)."""
    with tempfile.TemporaryDirectory(prefix="7d02-") as d:
        f = Path(d) / "01-synthesis.md"
        f.write_text(body, encoding="utf-8")
        defects, _ = script.check(str(f))
    return {rule.split(" ")[0] for _, rule in defects}


def check_problems(rr, skill, script):
    out = []
    sec = section(rr, "The synthesis check", 3)
    if sec is None:
        return ["no § The synthesis check"]
    f = flat(sec)
    if '"$R/scripts/check-synthesis.py"' not in sec:
        out.append("§ The synthesis check does not run the script")
    for rule in ("missing-section", "duplicate-section", "misplaced", "count <n>",
                 "ungraded", "no-change"):
        if f"`{rule}" not in f:
            out.append(f"rule {rule} not named in the reference")
        if rule.split(" ")[0] not in emitted(script, FIXTURES[rule]):
            out.append(f"rule {rule} not emitted by the script")
    if "`CONCERNS`" not in f:
        out.append("a defect left is not routed to CONCERNS")
    fs = flat(skill)
    for step in ("Step 4 — Resolve the destination and shape", "Step 9 — Synthesize, once"):
        s = section(skill, step)
        if s is None or "§ The synthesis check" not in flat(s):
            out.append(f"{step} does not run the synthesis check")
    if "Ledger `SYNTHESIS DONE` with its `KEY LEARNINGS` counts" not in fs:
        out.append("SYNTHESIS DONE does not carry the check's counts")
    return out


class KeyLearnings(unittest.TestCase):
    def setUp(self):
        self.rr, self.skill, self.storage = text(RUN_RECORD), text(SKILL), text(STORAGE)
        self.script = load_script()

    def test_synthesis_template(self):
        self.assertEqual(template_problems(self.rr), [])
        # mutants: Key learnings moved after Verification; the section dropped
        swapped = self.rr.replace(
            "## Key learnings       3–7 items, § Key learnings\n## Verification",
            "## Verification       x\n## Key learnings")
        self.assertNotEqual(swapped, self.rr)
        self.assertTrue(template_problems(swapped))
        self.assertTrue(template_problems(
            self.rr.replace("## Key learnings       3–7 items, § Key learnings\n", "")))

    def test_definition_matches_the_script(self):
        self.assertEqual(definition_problems(self.rr, self.script), [])
        # mutants: another count; a grade the script does not accept; the change clause gone
        for old, new in (("**3 to 7 things", "**3 to 8 things"),
                         ("`contested`", "`disputed`"),
                         ("— changes: <the practice", "— <the practice")):
            m = self.rr.replace(old, new)
            self.assertNotEqual(m, self.rr, old)
            self.assertTrue(definition_problems(m, self.script), old)

    def test_report_field(self):
        self.assertEqual(report_problems(self.rr, self.skill), [])
        # mutants: the old field back; the new field gone
        self.assertTrue(report_problems(
            self.rr.replace("KEY LEARNINGS: <the synthesis's",
                            "KEY FINDINGS: <= 5 bullets\nKEY LEARNINGS: <the synthesis's"),
            self.skill))
        self.assertTrue(report_problems(
            self.rr.replace("KEY LEARNINGS: <the synthesis's", "KEY POINTS: <the synthesis's"),
            self.skill))
        self.assertTrue(report_problems(self.rr, self.skill.replace("`KEY\nLEARNINGS`",
                                                                    "`KEY\nFINDINGS`")))

    def test_no_key_findings_left_in_the_plugin(self):
        hits = [str(p.relative_to(PLUGIN)) for p in PLUGIN.rglob("*")
                if p.is_file() and p.suffix in (".md", ".py") and p != Path(__file__).resolve()
                and "KEY FINDINGS" in p.read_text(encoding="utf-8", errors="replace")]
        self.assertEqual(hits, [])

    def test_quick_form(self):
        self.assertEqual(quick_problems(self.storage, self.skill), [])
        # mutants: the answer form without it; Step 4 without it
        self.assertTrue(quick_problems(self.storage.replace(
            " · Key learnings, 3–7 graded items per `run-record.md` § Key learnings", ""),
            self.skill))
        self.assertTrue(quick_problems(self.storage, self.skill.replace(
            "its Key learnings right after the answer", "and nothing else")))

    def test_kb_promote_line(self):
        self.assertEqual(promote_problems(self.storage, self.skill), [])
        # mutants: the promote line gone from the reference; from Step 10
        self.assertTrue(promote_problems(self.storage.replace(
            "**each key learning is considered for a note\nedit**", "the findings"),
            self.skill))
        self.assertTrue(promote_problems(self.storage, self.skill.replace(
            "each key learning considered for a note edit", "and so on")))

    def test_the_check_is_run_and_documented(self):
        self.assertEqual(check_problems(self.rr, self.skill, self.script), [])
        # mutants: Step 9 no longer runs it; a rule the script emits left out of the
        # reference; a script that names a rule in its text but never emits it
        self.assertTrue(check_problems(self.rr, self.skill.replace(
            "Run the synthesis check (`run-record.md` § The synthesis\ncheck)", "Then"),
            self.script))
        self.assertTrue(check_problems(self.rr.replace("`no-change` (an item", "(an item"),
                                       self.skill, self.script))
        src = text(SCRIPT)
        old = 'defects.append((start + 1, "misplaced"))'
        self.assertIn(old, src)
        with tempfile.TemporaryDirectory(prefix="7d02-") as d:
            m = Path(d) / "mutant.py"
            m.write_text(src.replace(old, "pass"), encoding="utf-8")
            mutant = load_script(m)
            self.assertIn("misplaced", text(m))  # the word is still in its text
            self.assertTrue(check_problems(self.rr, self.skill, mutant))

if __name__ == "__main__":
    unittest.main()
