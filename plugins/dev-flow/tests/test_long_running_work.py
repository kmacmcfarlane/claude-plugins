"""The long-running-work rule: one home, pointers to it, no copy elsewhere.

dev-cycle's references/long-running-work.md is the one home of the rule for work an agent
starts itself and waits on: a watcher fires on every way the work ends (it waits on the
process by its PID and reads the exit code from the job's EXIT line, never only a success
marker, and a harness notice covers a job only when it runs in the command's foreground),
reports the exit status and the log's tail, a detached chain runs under
`set -euo pipefail` with an EXIT trap and signal traps, a generated script is checked with
`bash -n`, a running script is never edited in place, every wait is bounded with a
heartbeat (one concrete watcher given), and no `pgrep -f` or `pkill -f` matches its own
command line.

This test holds the home's block to those parts, holds the agent and review briefs to a
paste placeholder for the block, and the dev-cycle Land step, the librarian's
troubleshooting, the implement skill's Step 7 and its worktree orchestration's Dispatch
to a pointer at the home, each in its section. No other file carries the rule's text,
and no agent body names it. Each check is proved by a mutant.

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
SIGNAL_TRAPS = "trap 'exit 129' HUP; trap 'exit 130' INT; trap 'exit 143' TERM"
STALL_EXIT = "echo STALLED; exit 3; }; sleep 60; done'; rc=$?"
STILL_RUNNING = ('[ "$rc" -ne 3 ] && kill -0 "$PID" 2>/dev/null '
                 '&& echo "STILL RUNNING (bound reached)"')
TIME_LIMIT = (
    "Pass the Bash tool's `timeout` at least as long as the watcher's bound. In an "
    "unattended session (a `-p` run, an Agent SDK application, a CI job, a cloud session) "
    "the harness stops a background command at a time limit: 30 minutes by default, 10 in "
    "a `-p` run given a text prompt, and at most 2 hours whatever `timeout` you pass "
    "(https://code.claude.com/docs/en/tools-reference#time-limit-for-background-commands)"
)

RULE_PARTS = [
    # its scope, and where a harness notice stops covering the job
    "It does not replace the harness's own completion notices "
    "(https://code.claude.com/docs/en/tools-reference)",
    "such a notice covers a job only when the job runs in that command's foreground",
    "for a job detached inside the command (`nohup … &`, `setsid`) it fires when the "
    "launcher returns, so that job needs the PID-and-EXIT-line watcher below",
    # it fires on any exit, waiting on the process
    "A wait or watcher fires on every way the work can end",
    "Wait on the process itself, never only on a marker the job writes when it succeeds",
    "Record the PID with `$!` when you start the job",
    "A later tool call cannot `wait` on it",
    "poll it with `kill -0 \"$PID\"` or `[ -d /proc/$PID ]`",
    "take the exit code from the job's EXIT line",
    "A dead PID with no EXIT line means the job was killed, and is reported that way",
    "a STALLED line means act on the stall (rule 6), and a STILL RUNNING line, with no "
    "STALLED, means the bound was reached with the job alive and still writing: watch it "
    "again; it was not killed",
    # it reports either way
    "report the exit status and the tail of the log, whether the work succeeded or failed",
    # a detached chain, its traps
    "runs under `set -euo pipefail`, with LOG set before the traps",
    "an EXIT trap that writes a final line carrying the exit code",
    "trap 'rc=$?; echo \"EXIT $rc\" >> \"$LOG\"' EXIT",
    SIGNAL_TRAPS,
    "A SIGKILL or an OOM kill runs no trap, so it leaves no EXIT line",
    # bash -n, and not as the watcher
    "Syntax-check a generated script with `bash -n` before you detach it",
    "it is not a watcher",
    # never edit a running script
    "Never edit a script while it is running",
    "Write a new file instead, or have the running script exec a separate file per stage",
    # bounded, with a heartbeat, and one watcher that does it
    "Bound every wait, with a heartbeat",
    "treat the work as stalled and act",
    "Never wait indefinitely",
    "One watcher that fires on exit, kill, stall or timeout",
    "timeout 4h bash -c",
    "while kill -0 \"$PID\" 2>/dev/null",
    STALL_EXIT,
    STILL_RUNNING,
    TIME_LIMIT,
    "There, keep the bound and the stall window under that limit, and when the harness "
    "stops the watcher, run it again",
    "tail -n 50 \"$LOG\"; grep '^EXIT' \"$LOG\" || echo \"no EXIT line\"",
    # pgrep -f and pkill -f
    "Never match a process with `pgrep -f` or `pkill -f` on a pattern that appears in your "
    "own command line",
]

PLACEHOLDER = "<paste the block from long-running-work.md § The rule, verbatim>"

# Files that paste the block into a brief: the placeholder, inside a fenced template,
# under a `## Long-running work` heading.
PASTERS = [REFS / "agent-brief.md", REFS / "review-brief.md"]

# Files that point at the home: the section each pointer sits in, and the phrase it carries.
POINTERS = {
    SKILLS / "dev-cycle" / "SKILL.md": ("## Step 5: Land", "`references/long-running-work.md`"),
    SKILLS / "librarian-mode" / "references" / "troubleshooting.md":
        ("## The librarian's", "the `dev-cycle` skill's `references/long-running-work.md`"),
    SKILLS / "implement" / "SKILL.md":
        ("## Step 7 — Implement", "the `dev-cycle` skill's `references/long-running-work.md`"),
    SKILLS / "implement" / "references" / "worktree-orchestration.md":
        ("## Dispatch", "the `dev-cycle` skill's `references/long-running-work.md` § The rule"),
}

# Phrases only the home may carry: a file holding one is a copy of the rule.
SIGNATURES = [
    "never only on a marker the job writes when it succeeds",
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


def section(text, heading):
    """The text from the heading line to the next heading of its level or above."""
    level = len(heading) - len(heading.lstrip("#"))
    m = re.search(r"^" + re.escape(heading) + r"\n(.*?)(?=^#{1," + str(level) + r"} |\Z)",
                  text, re.M | re.S)
    return m.group(1) if m else ""


def pointer_problems(text, heading, phrase):
    body = section(text, heading)
    if not body:
        return [f"no section {heading}"]
    return [] if phrase in flat(body) else [f"no pointer in {heading}: {phrase}"]


def body_problems(texts):
    """Agent bodies that name the home: the rule reaches agents through their briefs."""
    return sorted(str(p) for p, t in texts.items() if HOME_NAME in t)


def agent_texts():
    return {p: p.read_text(encoding="utf-8") for p in sorted((PLUGIN / "agents").glob("*.md"))}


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
        # the signal traps dropped, or the TERM one alone
        self.assertTrue(rule_problems(text.replace(SIGNAL_TRAPS, "")))
        self.assertTrue(rule_problems(text.replace("; trap 'exit 143' TERM", "")))
        # the bound-reached check dropped from the watcher, or made blind to a stall
        self.assertTrue(rule_problems(text.replace(
            '[ "$rc" -ne 3 ] && kill -0 "$PID" 2>/dev/null && echo "STILL RUNNING (bound '
            'reached)"', "")))
        self.assertTrue(rule_problems(text.replace('[ "$rc" -ne 3 ] && ', "")))
        # the stall falls through to STILL RUNNING again (break, not its own exit code)
        self.assertTrue(rule_problems(text.replace("echo STALLED; exit 3;", "echo STALLED; break;")))
        self.assertTrue(rule_problems(text.replace("rc=$?", "")))
        # the time-limit sentence dropped, or its docs anchor cut
        cut = re.sub(r"\s+".join(re.escape(w) for w in TIME_LIMIT.split()), "", text)
        self.assertNotEqual(cut, text)
        self.assertTrue(rule_problems(cut))
        self.assertTrue(rule_problems(text.replace("#time-limit-for-background-commands", "")))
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
        for path, (heading, phrase) in POINTERS.items():
            with self.subTest(path=str(path.relative_to(PLUGIN))):
                text = path.read_text(encoding="utf-8")
                self.assertEqual(pointer_problems(text, heading, phrase), [])

    def test_pointer_mutants(self):
        for path, (heading, phrase) in POINTERS.items():
            text = path.read_text(encoding="utf-8")
            rel = str(path.relative_to(PLUGIN))
            with self.subTest(path=rel, mutant="pointer dropped"):
                cut = re.sub(r"\s+".join(re.escape(w) for w in phrase.split()), "elsewhere", text)
                self.assertNotEqual(cut, text)
                self.assertTrue(pointer_problems(cut, heading, phrase))
            with self.subTest(path=rel, mutant="section renamed"):
                self.assertTrue(pointer_problems(
                    text.replace(heading + "\n", heading + " (old)\n"), heading, phrase))
            with self.subTest(path=rel, mutant="pointer moved out of its section"):
                body = section(text, heading)
                moved = text.replace(heading + "\n" + body, heading + "\n\n") + body
                self.assertTrue(pointer_problems(moved, heading, phrase))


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
        self.assertEqual(body_problems(agent_texts()), [])

    def test_agent_body_mutant(self):
        texts = agent_texts()
        victim = PLUGIN / "agents" / "implementer.md"
        texts[victim] = texts[victim] + "\nWait as " + HOME_NAME + " says.\n"
        self.assertEqual(body_problems(texts), [str(victim)])


if __name__ == "__main__":
    unittest.main()
