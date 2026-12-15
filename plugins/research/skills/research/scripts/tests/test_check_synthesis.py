"""Tests for check-synthesis.py, the Key learnings check the orchestrator runs after Step 9.

The acceptance is work item 7d02: a synthesis has one `## Key learnings` section right
after its answer, holding 3 to 7 items, each graded in the run's confidence vocabulary
(optionally single-source) and saying what it changes. Every run also asserts that stdout
and stderr carry positions, rule names and counts only, never the file's text. The rules
are each proved by a mutant of the script that lets the defect through.
"""
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "check-synthesis.py"
MARK = "zqx-synth-text"  # in every line, so a leak of the file's text shows on stdout


def item(grade="(well-supported)", change=True, extra=""):
    tail = f" — changes: which cache to pick {MARK}" if change else ""
    return f"- A learning about the subject {MARK} {grade}{tail}{extra}"


def synthesis(items=None, before="Answer", heading="Key learnings", after=True, more=""):
    if items is None:
        items = [item(), item("(established)"), item("(uncertain, single-source)")]
    out = ["---", "run: demo", "---", "# 01 — Synthesis: demo", ""]
    if before == "Supersedes":  # a refine run: its block, then the answer
        out += ["## Supersedes", f"prior wording {MARK}", ""]
        before = "Answer"
    if before:
        out += [f"## {before}", f"The answer {MARK} (well-supported).", ""]
    out += [f"## {heading}"] + items + [""]
    out += more.splitlines()
    if after:
        out += ["## Verification", f"| table {MARK} |", "", "## Open questions", f"- q {MARK}"]
    return "\n".join(out) + "\n"


def run(script, path):
    p = subprocess.run([sys.executable, str(script), str(path)], capture_output=True,
                       text=True, timeout=30)
    return p.returncode, p.stdout, p.stderr


class CheckSynthesis(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="7d02-")
        self.dir = Path(self.tmp.name)
        self.script = SCRIPT

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, body, script=None):
        f = self.dir / "01-synthesis.md"
        f.write_text(body, encoding="utf-8")
        rc, out, err = run(script or self.script, f)
        self.assertNotIn(MARK, out + err, "the check printed the file's text")
        return rc, out

    def mutant(self, old, new):
        src = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(old, src)
        m = self.dir / "mutant.py"
        m.write_text(src.replace(old, new), encoding="utf-8")
        return m

    def rules(self, out):
        return [l.split(": ", 1)[1] for l in out.splitlines() if l.startswith(str(self.dir))]

    def test_clean(self):
        rc, out = self.check(synthesis())
        self.assertEqual(rc, 0, out)
        self.assertIn("KEY LEARNINGS: 3 items, 3 graded, 3 with a change", out)
        self.assertIn("CHECK: 0 defects", out)

    def test_refine_and_report_forms_are_clean(self):
        self.assertEqual(self.check(synthesis(before="Supersedes"))[0], 0)
        self.assertEqual(self.check(synthesis(before="Answer with confidence"))[0], 0)
        self.assertEqual(self.check(synthesis(before="The answer"))[0], 0)
        m = self.mutant('(?:the\\s+)?answer', 'answer')
        self.assertIn("misplaced", self.rules(self.check(synthesis(before="The answer"), m)[1]))
        seven = [item() for _ in range(7)]
        self.assertEqual(self.check(synthesis(items=seven))[0], 0)
        # a wrapped item's continuation line carries its grade and change
        wrapped = [f"- A learning {MARK} that wraps", f"  onto a second line (contested)"
                   f" — changes: x {MARK}", item(), item()]
        self.assertEqual(self.check(synthesis(items=wrapped))[0], 0)

    def test_an_unindented_wrapped_line_continues_its_item(self):
        wrapped = [f"- A learning {MARK} that wraps", f"onto an unindented line (contested)",
                   f"and a third — changes: x {MARK}", item(), item()]
        rc, out = self.check(synthesis(items=wrapped))
        self.assertEqual(rc, 0, out)
        # mutant: only an indented line continues
        m = self.mutant("(open_item or line[:1] in", "(False or line[:1] in")
        self.assertNotEqual(self.check(synthesis(items=wrapped), m)[0], 0)
        # after a blank line, an unindented line is not the item's
        apart = [f"- A learning {MARK} (contested)", "", f"changes: x {MARK}", item(), item()]
        self.assertIn("no-change", self.rules(self.check(synthesis(items=apart))[1]))

    def test_a_thematic_break_ends_an_item_and_is_no_item(self):
        for brk in ("---", "* * *", "___", "- - -"):
            items = [item(), item(change=False), brk, f"changes: x {MARK}", item()]
            rc, out = self.check(synthesis(items=items))
            self.assertIn("no-change", self.rules(out), brk)
            self.assertIn("KEY LEARNINGS: 3 items", out, brk)
        # mutant: no break rule, so "- - -" counts as an item and the next line joins it
        m = self.mutant("if not line.strip() or BREAK.match(line):", "if not line.strip():")
        out = self.check(synthesis(items=[item(), item(), "- - -", item()]), m)[1]
        self.assertIn("KEY LEARNINGS: 4 items", out)

    def test_missing_section(self):
        rc, out = self.check(synthesis(heading="Key findings"))
        self.assertEqual(rc, 1)
        self.assertIn("missing-section Key learnings", self.rules(out))
        # a heading inside a code fence is not the section
        fenced = synthesis(heading="Notes", more="```\n## Key learnings\n```")
        self.assertIn("missing-section Key learnings", self.rules(self.check(fenced)[1]))
        m = self.mutant('FENCE = re.compile(r"^\\s{0,3}(`{3,}|~{3,})")',
                        'FENCE = re.compile(r"^NEVER")')
        self.assertNotIn("missing-section Key learnings", self.rules(self.check(fenced, m)[1]))

    def test_a_longer_fence_holds_a_shorter_one(self):
        # a 4-backtick fence around a 3-backtick block holding the heading: still no section
        inner = "````\n```\n## Key learnings\n```\n````"
        self.assertIn("missing-section Key learnings",
                      self.rules(self.check(synthesis(heading="Notes", more=inner))[1]))
        # mutant: any fence line closes, so the inner ``` closes the outer ````
        m = self.mutant("len(m.group(1)) >= len(opener)", "True")
        self.assertNotIn("missing-section Key learnings",
                         self.rules(self.check(synthesis(heading="Notes", more=inner), m)[1]))
        # a closing line with text after it does not close the fence
        trailing = "```\n```python\n## Key learnings\n```"
        self.assertIn("missing-section Key learnings",
                      self.rules(self.check(synthesis(heading="Notes", more=trailing))[1]))

    def test_a_fence_inside_the_section_is_skipped(self):
        items = [item(), "```", "- a", "- b", "- c", "```", item(), item()]
        rc, out = self.check(synthesis(items=items))
        self.assertEqual(rc, 0, out)
        self.assertIn("KEY LEARNINGS: 3 items", out)
        # mutant: the fenced-line skip without its continue counts the fenced lines
        m = self.mutant("            open_item = False\n            continue\n        if not line",
                        "            open_item = False\n        if not line")
        self.assertNotEqual(self.check(synthesis(items=items), m)[0], 0)

    def test_duplicate_section(self):
        body = synthesis(after=False, more="## Key learnings\n" + item())
        self.assertIn("duplicate-section Key learnings", self.rules(self.check(body)[1]))
        m = self.mutant("for k in hits[1:]:", "for k in hits[99:]:")
        self.assertNotIn("duplicate-section Key learnings", self.rules(self.check(body, m)[1]))

    def test_misplaced(self):
        for before in (None, "Verification"):
            body = synthesis(before=before)
            self.assertIn("misplaced", self.rules(self.check(body)[1]), before)
        m = self.mutant("not ANSWER.match(prev[-1].strip())", "False")
        self.assertNotIn("misplaced", self.rules(self.check(synthesis(before="Verification"),
                                                            m)[1]))

    def test_count(self):
        for n in (0, 2, 8):
            rc, out = self.check(synthesis(items=[item() for _ in range(n)]))
            self.assertEqual(rc, 1)
            self.assertIn(f"count {n}", self.rules(out))
        m = self.mutant("MIN_ITEMS, MAX_ITEMS = 3, 7", "MIN_ITEMS, MAX_ITEMS = 0, 99")
        self.assertEqual(self.check(synthesis(items=[item() for _ in range(8)]), m)[0], 0)

    def test_ungraded(self):
        for grade in ("", "(likely)", "(single-source)", "well-supported",
                      "(well-supported, two sources)"):
            items = [item(grade), item(), item()]
            rc, out = self.check(synthesis(items=items))
            self.assertEqual(rc, 1, grade)
            self.assertEqual(self.rules(out).count("ungraded"), 1, grade)
            self.assertIn("KEY LEARNINGS: 3 items, 2 graded", out)
        for grade in ("(established)", "(contested; single-source)", "(uncertain)"):
            self.assertEqual(self.check(synthesis(items=[item(grade)] * 3))[0], 0, grade)
        m = self.mutant("if GRADE.search(body):", "if True:")
        self.assertEqual(self.check(synthesis(items=[item("(likely)"), item(), item()]),
                                    m)[0], 0)

    def test_no_change(self):
        rc, out = self.check(synthesis(items=[item(change=False), item(), item()]))
        self.assertEqual(rc, 1)
        self.assertEqual(self.rules(out), ["no-change"])
        m = self.mutant("if CHANGE.search(body):", "if True:")
        self.assertEqual(self.check(synthesis(items=[item(change=False), item(), item()]),
                                    m)[0], 0)

    def test_unreadable(self):
        rc, out, err = run(SCRIPT, self.dir / "absent.md")
        self.assertEqual(rc, 2)
        self.assertNotIn("CHECK:", out)
        rc, _, _ = run(SCRIPT, "")
        self.assertEqual(rc, 2)

    def test_imports_without_running(self):
        spec = importlib.util.spec_from_file_location("check_synthesis", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(mod.GRADES, ("established", "well-supported", "contested",
                                      "uncertain"))


if __name__ == "__main__":
    unittest.main()
