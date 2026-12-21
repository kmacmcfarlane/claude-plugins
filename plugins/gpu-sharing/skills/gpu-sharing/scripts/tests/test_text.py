"""The skill's text: its rules, the exit table against the script, how commands run the
script, process safety in commands, frontmatter, linked files, and the generic scan.

The forbidden words and patterns are built from parts, so this file and test_mutants.py can
be scanned with everything else. Each check has a mutant in test_mutants.py.
"""
import os
import re
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import PLUGIN, SCRIPTS, SKILL, gs  # noqa: E402

SKILL_MD = SKILL / "SKILL.md"
VAR = "${CLAUDE_PLUGIN_ROOT}"
ROOT_LINE = "**Plugin root:** `" + VAR + "`"
RUN = 'python3 "' + VAR + '/skills/gpu-sharing/scripts/gpu_share.py"'
GUARD = ('R="<plugin root>"; case $R in /*) python3 "$R/skills/gpu-sharing/scripts/'
         'gpu_share.py"')
# the background form: exec, so the shell's $! is the script itself
GUARD_EXEC = GUARD.replace("/*) python3", "/*) exec python3")

RULES = [
    "1. Start GPU work only under a grant you hold: exit 0 from `request`, `wait` or "
    "`acquire`, or inside `run`. Never on an ETA, a chat message, or a quiet `nvidia-smi`.",
    "2. Every wait is bounded: `--timeout` on each call, `--max-wait` overall; past it, ask "
    "the operator with the status lines. Never wait on a chat message.",
    "3. Never request while you hold, except one ticket that names every hold you have with "
    "`--after` or `--after-ok` (§ Dependencies); never wait on it while you hold. Otherwise one "
    "entry, a hold or a ticket, per `--holder`.",
    "4. Release on every way your work ends: use `run`, or release in the EXIT trap of the "
    "shell that runs the work. Attach your job's PID for any job longer than one lease: the "
    "job's own long-lived process (`$!` of the backgrounded job, a unit's MainPID), never a "
    "shell or launcher that exits before the job does (`run` does it for you); renew a hold "
    "with no PIDs within each lease.",
    "5. Kills and breaks of someone else's hold are the operator's decision; only by `kill` (a "
    "recorded PID, checked exactly) and `break`, each with `--operator-approved` after the "
    "operator's yes in this conversation; never `p" + "kill`, `p" + "grep -f` or `kill" + "all`; "
    "never edit a running script.",
]

# Process safety: words no command may hold (built from parts).
UNSAFE = re.compile(r"\b(?:" + "|".join(["p" + "kill", "kill" + "all", "p" + "grep"]) + r")\b"
                    r"|" + "utili" + "[sz]" + "ation", re.I)

FENCE = re.compile(r"^```[^\n]*\n(.*?)^```", re.M | re.S)


def text(p):
    return p.read_text(encoding="utf-8", errors="replace")


def fenced(t):
    return [m.group(1) for m in FENCE.finditer(t)]


def skill_files(suffix):
    return sorted(p for p in SKILL.rglob("*" + suffix) if "__pycache__" not in p.parts)


def process_safety_problems():
    """Commands only: every file under scripts/ and every fenced block in the skill's .md
    files. Prose may name the forbidden tools (rule 5 does)."""
    out = []
    for p in sorted(SCRIPTS.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            for n, line in enumerate(text(p).splitlines(), 1):
                if UNSAFE.search(line):
                    out.append(f"{p.relative_to(PLUGIN)}:{n}: {line.strip()[:80]}")
    for p in skill_files(".md"):
        for block in fenced(text(p)):
            for line in block.splitlines():
                if UNSAFE.search(line):
                    out.append(f"{p.relative_to(PLUGIN)} (fenced): {line.strip()[:80]}")
    return out


def run_problems():
    """SKILL.md runs the script only by the plugin root; references run it only in the
    guard, and never write the plugin-root variable in a fenced block."""
    out = []
    runs = re.compile(r"python3?(?: -I)?\s+\"?([^\"\s`]*gpu_share\.py)")
    t = text(SKILL_MD)
    for m in runs.finditer(t):
        if m.group(1) != VAR + "/skills/gpu-sharing/scripts/gpu_share.py":
            out.append(f"SKILL.md runs {m.group(1)!r}, not by the plugin root")
    for p in sorted((SKILL / "references").glob("*.md")):
        t = text(p)
        for block in fenced(t):
            if VAR in block:
                out.append(f"{p.name}: a fenced block names {VAR}")
        for line in t.splitlines():
            for m in runs.finditer(line):
                if (m.group(1) != "$R/skills/gpu-sharing/scripts/gpu_share.py"
                        or (GUARD not in line and GUARD_EXEC not in line)):
                    out.append(f"{p.name}: an unguarded run {line.strip()[:80]!r}")
    return out


def exit_rows():
    t = text(SKILL_MD)
    sec = t[t.index("## Exit codes"):]
    sec = sec[:sec.index("\n## ", 1)] if "\n## " in sec[1:] else sec
    rows = {}
    for m in re.finditer(r"^\| (\d+) \| (.+?) \| (.+?) \|$", sec, re.M):
        rows[int(m.group(1))] = (m.group(2), m.group(3))
    return rows


def frontmatter():
    t = text(SKILL_MD)
    m = re.match(r"^---\n(.*?)\n---\n", t, re.S)
    keys = {}
    for line in (m.group(1) if m else "").splitlines():
        k, _, v = line.partition(":")
        keys[k.strip()] = v.strip()
    return keys


# ------------------------------------------------------------------ the generic scan

DOC_NETS = [("192", "0", "2"), ("198", "51", "100"), ("203", "0", "113")]
IP = re.compile(r"(?<![\d.])(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?![\d.])")
HOME_PATHS = re.compile("/" + "(?:" + "|".join(["ho" + "me", "Us" + "ers", "ro" + "ot"]) + ")/")
USER_AT = re.compile(r"(?<![\w@])([A-Za-z0-9._%+-]+)" + "@" + r"[A-Za-z0-9][A-Za-z0-9.-]*")
LAN_HOST = re.compile(r"\b[A-Za-z0-9-]+\.(?:" + "lo" + "cal|" + "la" + r"n)\b")
BIG_UNIT = re.compile(r"\b(\d+(?:\.\d+)?)\s?(GiB|GB|MiB)\b")
BIG_KEY = re.compile(r"(?:_mib|vram)\W{0,4}(\d{5,})", re.I)
MAX_GIB, MAX_MIB = 48, 49152


def generic_problems(name, t):
    out = []
    for n, line in enumerate(t.splitlines(), 1):
        where = f"{name}:{n}"
        for m in IP.finditer(line):
            q = m.groups()
            if all(int(x) <= 255 for x in q) and m.group(0) not in ("127.0.0.1", "0.0.0.0") \
                    and q[:3] not in DOC_NETS:
                out.append(f"{where}: an IP address")
        if HOME_PATHS.search(line):
            out.append(f"{where}: a home or root path")
        for m in USER_AT.finditer(line):
            if m.group(1).lower() != "noreply":
                out.append(f"{where}: a user-at-host form")
        if LAN_HOST.search(line):
            out.append(f"{where}: a local network host name")
        for m in BIG_UNIT.finditer(line):
            v, unit = float(m.group(1)), m.group(2)
            if (unit == "MiB" and v > MAX_MIB) or (unit != "MiB" and v > MAX_GIB):
                out.append(f"{where}: a VRAM figure above 48 GiB")
        for m in BIG_KEY.finditer(line):
            if int(m.group(1)) > MAX_MIB:
                out.append(f"{where}: a VRAM figure above 48 GiB")
    return out


def plugin_files():
    for p in sorted(PLUGIN.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
            yield p


def denylist(where=PLUGIN):
    """(in a repo, the local private deny-list's entries or None). The list is never
    committed; a copy of the plugin outside any repo (kit-dev's standalone run) has none."""
    try:
        gd = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                            cwd=where, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False, None
    if gd.returncode != 0:
        return False, None
    path = os.path.join(gd.stdout.strip(), "info", "private-denylist")
    try:
        with open(path, encoding="utf-8") as f:
            entries = [ln.strip() for ln in f if ln.strip()]
    except OSError:
        return True, None
    return True, entries or None


class Text(unittest.TestCase):
    def test_rules_present(self):
        t = re.sub(r"[ \t]+", " ", text(SKILL_MD))
        for rule in RULES:
            self.assertIn(rule, t)

    def test_exit_table_parity(self):
        self.assertEqual(exit_rows(), gs.EXIT)

    def test_process_safety(self):
        self.assertEqual(process_safety_problems(), [])

    def test_prose_may_name_the_forbidden_tools(self):
        self.assertTrue(UNSAFE.search(text(SKILL_MD)), "rule 5 names them in prose")

    def test_plugin_root_line(self):
        self.assertEqual(text(SKILL_MD).count(ROOT_LINE), 1)

    def test_runs_by_plugin_root(self):
        self.assertEqual(run_problems(), [])
        self.assertGreaterEqual(text(SKILL_MD).count(RUN), 1)

    def test_signals_only_through_a_pidfd(self):
        """kill reaches a process only through a pidfd opened before its checks; the script
        never signals a bare PID (run forwards to its own job's process group only)."""
        t = text(SCRIPTS / "gpu_share.py")
        self.assertNotIn("os." + "kill(", t)
        self.assertEqual(t.count("signal.pidfd_send_signal(fd, sig)"), 1)
        self.assertLess(t.index("fd = os.pidfd_open(pid)"),
                        t.index("signal.pidfd_send_signal(fd, sig)"))

    def test_skill_names_the_co_running_rule(self):
        t = re.sub(r"\s+", " ", text(SKILL_MD))
        self.assertIn("a shared request beside a loaded holder works when that holder "
                      "attached its job's PID (or used `run`)", t)
        self.assertNotIn("until attaching lands", t)

    def test_inspect_is_never_a_grant(self):
        t = re.sub(r"\s+", " ", text(SKILL_MD))
        self.assertIn("`inspect` tells you what is on the card and whether it is idle; it is "
                      "information, never a grant — start GPU work only under a grant", t)

    def test_frontmatter(self):
        fm = frontmatter()
        self.assertEqual(set(fm), {"name", "description"})
        self.assertEqual(fm["name"], "gpu-sharing")
        self.assertNotRegex(fm["description"], r"[<>]")

    def test_every_file_linked(self):
        t = text(SKILL_MD)
        for sub in ("references", "assets"):
            for p in sorted((SKILL / sub).glob("*")):
                self.assertIn(f"`{sub}/{p.name}`", t)


class Rules(unittest.TestCase):
    def test_strict_priority_stated(self):
        """One priority rule, worded the same in SKILL.md and protocol.md."""
        skill = re.sub(r"\s+", " ", text(SKILL_MD))
        proto = re.sub(r"\s+", " ", text(SKILL / "references" / "protocol.md"))
        self.assertIn("Priority is strict: a lower-priority ticket never runs while a "
                      "higher-priority one waits, even when it would fit.", skill)
        self.assertIn("Across priorities, a wait is the operator's design, not a bound.", proto)
        self.assertIn("A lower-priority ticket never runs while a higher-priority one waits, "
                      "even when it would fit", proto)

    def test_gate_stated(self):
        """One co-running rule, worded the same in SKILL.md and protocol.md, with the gate's
        reason and the deadlock sentence as the script has them."""
        skill = re.sub(r"\s+", " ", text(SKILL_MD))
        proto = re.sub(r"\s+", " ", text(SKILL / "references" / "protocol.md"))
        rule = ("A job never starts beside a running job of higher priority; a higher-priority "
                "job may start beside lower-priority ones when memory fits.")
        self.assertIn(rule, skill)
        self.assertIn(rule, proto)
        self.assertIn("The gate keeps it acyclic: a gated ticket waits on a hold, and holders "
                      "never wait.", proto)
        self.assertIn("a higher-priority hold is running (<id>, <holder>): starts when it ends",
                      proto)
        self.assertIn("a higher-priority hold is running ({h['id']}, {h['holder']}): starts "
                      "when it ends", text(SCRIPTS / "gpu_share.py"))
        self.assertIn("and M higher-priority holds running", skill)
        self.assertIn("and M higher-priority holds running", proto)

    def test_backfill_stated(self):
        """One backfill rule (08ad D12), worded the same in SKILL.md and protocol.md: only at
        the head's priority, past a head waiting for memory; D1's strict-priority sentence
        kept, its "nothing passes the head" clause reworded, and the default listed."""
        skill = re.sub(r"\s+", " ", text(SKILL_MD))
        proto = re.sub(r"\s+", " ", text(SKILL / "references" / "protocol.md"))
        self.assertIn("A small job of the waiting head's priority may run ahead of it "
                      "(backfill) when the head waits for memory, the job fits now, and it is "
                      "`--preemptible` or its `--est-min` ends before the head is expected to "
                      "start; never once the head has waited `backfill_stop_min` (default 30)",
                      skill)
        self.assertIn("nothing of lower priority passes the head, and a ticket of its "
                      "priority passes it only by backfill (§ Backfill), so nothing starves "
                      "within a priority beyond backfill's limit", proto)
        self.assertIn("## Backfill", proto)
        self.assertIn("A later ticket of the head's priority may be granted past the head, "
                      "when the head waits **for memory**", proto)
        self.assertIn("| `backfill_stop_min` | 30 |", proto)
        for t in (skill, proto):
            self.assertNotIn("nothing passes the head, so", t)
        self.assertIn("A lower-priority ticket never runs while a higher-priority one waits, "
                      "even when it would fit", proto)

    def test_charge_stated(self):
        """One accounting rule: a hold counts at max(budget, measured use), in SKILL.md and
        protocol.md, with the narrowed soundness assumption and no trace of the old one."""
        skill = re.sub(r"\s+", " ", text(SKILL_MD))
        proto = re.sub(r"\s+", " ", text(SKILL / "references" / "protocol.md"))
        self.assertIn("A hold counts at the larger of its budget and the memory its processes "
                      "are seen using; lower your budget with `shrink` when you know you need "
                      "less.", skill)
        self.assertIn("`Σ(holds' charges) + U + vram_T ≤ total − reserve`, where a hold's "
                      "charge is `max(vram, its attributed use)` on a sighted reading", proto)
        self.assertIn("a hold's attributed memory above its budget is counted at each sighted "
                      "reading; memory a hold adds above its budget after the reading is "
                      "covered only by the next reading", proto)
        for t in (skill, proto):
            self.assertNotIn("stay within its declared", t)
            self.assertNotIn("Σ(holds' vram)", t)


class Generic(unittest.TestCase):
    def test_generic_scan(self):
        out = []
        for p in plugin_files():
            out += generic_problems(str(p.relative_to(PLUGIN)), text(p))
        self.assertEqual(out, [])

    def test_scan_allows_documentation_forms(self):
        ok = ["127.0.0.1", ".".join(["192", "0", "2", "7"]), "noreply" + "@example.org",
              "$HOME/.local/state", "24 GiB", "48 GiB", "49152 MiB", '"total_mib": 24000']
        for s in ok:
            self.assertEqual(generic_problems("x", s), [], s)

    def test_outside_a_repo_is_not_a_repo(self):
        """kit-dev's standalone run copies the plugin outside any repo: the strict scan
        skips there instead of failing."""
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(denylist(d), (False, None))

    def test_denylist(self):
        in_repo, entries = denylist()
        if entries is None:
            if in_repo and os.environ.get("GPU_SHARING_SCAN_STRICT") == "1":
                self.fail("no private-denylist in this checkout's git dir (strict scan)")
            sys.stderr.write("gpu-sharing: no private-denylist "
                             + ("in this checkout" if in_repo else "outside a git repo")
                             + "; the private scan was skipped\n")
            return
        hits = []
        for p in plugin_files():
            for n, line in enumerate(text(p).lower().splitlines(), 1):
                for i, e in enumerate(entries, 1):
                    if e.lower() in line:
                        hits.append(f"{p.relative_to(PLUGIN)}:{n}: deny-list entry {i}")
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
