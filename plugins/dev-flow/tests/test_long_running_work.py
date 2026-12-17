"""The long-running-work rule: one home, pointers to it, no copy elsewhere.

dev-cycle's references/long-running-work.md is the one home of the rule for work an agent
starts itself and waits on: a watcher fires on every way the work ends (it waits on the
process, never only on a success marker), reports the exit status and the log's tail, a
detached chain runs under `set -euo pipefail` with an EXIT trap, a generated script is
checked with `bash -n`, a running script is never edited in place, every wait is bounded
with a heartbeat, and no `pgrep -f` or `pkill -f` matches its own command line.

This test holds the home's block to those parts, holds the agent and review briefs to a
paste placeholder for the block, and the dev-cycle Land step, the librarian's
troubleshooting and the implement skill to a pointer at the home. No other file carries
the rule's text: test_no_copy fails on one. Each check is proved by a mutant.

Standard library only. Run from plugins/dev-flow:

    python3 -m unittest discover -s tests -q
"""
import re
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
SKILLS = PLUGIN / "skills"
REFS = SKILLS / "dev-cycle" / "references"
HOME = REFS / "long-running-work.md"
HOME_NAME = "long-running-work.md"

# Each part of the rule, as the block words it (whitespace collapsed).
RULE_PARTS = [
    # it fires on any exit, waiting on the process
    "A wait or watcher fires on every way the work can end",
    "Wait on the process itself",
    "the PID you recorded with `$!` and its exit code",
    "the harness's completion notice for a `run_in_background` command",
    "Never wait only on a marker the job writes when it succeeds",
    # it reports either way
    "report the exit status and the tail of the log, whether the work succeeded or failed",
    # a detached chain
    "runs under `set -euo pipefail`, with an EXIT trap that writes a final line carrying "
    "the exit code",
    "trap 'rc=$?; echo \"EXIT $rc\" >> \"$LOG\"' EXIT",
    # bash -n, and not as the watcher
    "Syntax-check a generated script with `bash -n` before you detach it",
    "it is not a watcher",
    # never edit a running script
    "Never edit a script while it is running",
    "Write a new file instead, or have the running script exec a separate file per stage",
    # bounded, with a heartbeat
    "Bound every wait, with a heartbeat",
    "treat the work as stalled and act",
    "Never wait indefinitely",
    # pgrep -f and pkill -f
    "Never match a process with `pgrep -f` or `pkill -f` on a pattern that appears in your "
    "own command line",
    # its scope
    "It does not replace the harness's own completion notices",
]

PLACEHOLDER = "<paste the block from long-running-work.md § The rule, verbatim>"

# Files that paste the block into a brief: the placeholder, inside a fenced template,
# under a `## Long-running work` heading.
PASTERS = [REFS / "agent-brief.md", REFS / "review-brief.md"]

# Files that point at the home, and a phrase each pointer must carry beside the file name.
POINTERS = {
    SKILLS / "dev-cycle" / "SKILL.md": "`references/long-running-work.md`",
    SKILLS / "librarian-mode" / "references" / "troubleshooting.md":
        "the `dev-cycle` skill's `references/long-running-work.md`",
    SKILLS / "implement" / "SKILL.md":
        "the `dev-cycle` skill's `references/long-running-work.md`",
}

# Phrases only the home may carry: a file holding one is a copy of the rule.
SIGNATURES = [
    "Never wait only on a marker the job writes when it succeeds",
    "Never edit a script while it is running",
    "Bound every wait, with a heartbeat",
]


def flat(text):
    return " ".join(text.split())


def rule_block(text):
    """The fenced block under `## The rule`; '' when there is none."""
    m = re.search(r"^## The rule\n+```\n(.*?)\n```", text, re.M | re.S)
    return m.group(1) if m else ""


def rule_problems(text):
    block = flat(rule_block(text))
    if not block:
        return ["no fenced block under ## The rule"]
    return [part for part in RULE_PARTS if flat(part) not in block]


def fenced(text):
    """The text inside every ``` fence, joined."""
    return "\n".join(re.findall(r"^```[^\n]*\n(.*?)^```", text, re.M | re.S))


def paster_problems(text):
    inside = fenced(text)
    problems = []
    if not re.search(r"^## Long-running work\n\n" + re.escape(PLACEHOLDER) + "$", inside, re.M):
        problems.append("no `## Long-running work` section with the paste placeholder "
                        "inside the template")
    if HOME_NAME not in flat(text.split("```", 1)[0]):
        problems.append("the preamble does not name the home")
    return problems


def pointer_problems(text, phrase):
    return [] if phrase in flat(text) else [f"no pointer: {phrase}"]


def copies(texts):
    """Paths (other than the home) whose text holds a signature phrase."""
    return sorted(str(p) for p, t in texts.items()
                  if p != HOME and any(s in flat(t) for s in SIGNATURES))


def plugin_texts():
    return {p: p.read_text(encoding="utf-8") for p in PLUGIN.rglob("*.md")}


class Home(unittest.TestCase):
    def test_home_holds_every_part(self):
        self.assertEqual(rule_problems(HOME.read_text(encoding="utf-8")), [])

    def test_home_mutants(self):
        text = HOME.read_text(encoding="utf-8")
        block = rule_block(text)
        for part in RULE_PARTS:
            # cut the part wherever its words fall across the block's lines
            words = part.split()
            pattern = r"\s+".join(re.escape(w) for w in words)
            cut_block, n = re.subn(pattern, "gone", block)
            with self.subTest(part=part):
                self.assertEqual(n, 1, "the part is not in the block once")
                self.assertTrue(rule_problems(text.replace(block, cut_block)))
        # the rule moved out of its fence
        self.assertTrue(rule_problems(text.replace("## The rule\n\n```", "## The rule\n\n")))


class Pasters(unittest.TestCase):
    def test_briefs_paste_the_block(self):
        for path in PASTERS:
            with self.subTest(path=path.name):
                self.assertEqual(paster_problems(path.read_text(encoding="utf-8")), [])

    def test_paster_mutants(self):
        for path in PASTERS:
            text = path.read_text(encoding="utf-8")
            with self.subTest(path=path.name, mutant="placeholder dropped"):
                self.assertTrue(paster_problems(text.replace(PLACEHOLDER, "")))
            with self.subTest(path=path.name, mutant="section renamed"):
                self.assertTrue(paster_problems(
                    text.replace("## Long-running work\n\n<paste", "## Waiting\n\n<paste")))
            with self.subTest(path=path.name, mutant="home unnamed in the preamble"):
                pre, sep, rest = text.partition("```")
                self.assertTrue(paster_problems(pre.replace(HOME_NAME, "x.md") + sep + rest))


class Pointers(unittest.TestCase):
    def test_pointers_name_the_home(self):
        for path, phrase in POINTERS.items():
            with self.subTest(path=str(path.relative_to(PLUGIN))):
                self.assertEqual(pointer_problems(path.read_text(encoding="utf-8"), phrase), [])

    def test_pointer_mutants(self):
        for path, phrase in POINTERS.items():
            text = flat(path.read_text(encoding="utf-8"))
            with self.subTest(path=str(path.relative_to(PLUGIN))):
                self.assertTrue(pointer_problems(text.replace(phrase, "elsewhere"), phrase))


class NoCopy(unittest.TestCase):
    def test_no_copy(self):
        self.assertEqual(copies(plugin_texts()), [])

    def test_copy_mutant(self):
        texts = plugin_texts()
        victim = REFS / "agent-brief.md"
        texts[victim] = texts[victim] + "\n" + SIGNATURES[0] + "\n"
        self.assertEqual(copies(texts), [str(victim)])

    def test_agent_bodies_stay_minimal(self):
        # the rule reaches agents through their briefs, never their bodies
        for path in sorted((PLUGIN / "agents").glob("*.md")):
            with self.subTest(path=path.name):
                self.assertNotIn(HOME_NAME, path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
