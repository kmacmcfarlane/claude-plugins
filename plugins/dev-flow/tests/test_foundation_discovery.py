"""The foundation skill's discovery phase (gate G0) and its § Finding the place table.

The operator's foundation workflow (2026-12-17, work item 2db6, part F1) puts a discovery
phase of spikes, prior art first, before requirements: build, extend or adopt. Its gate G0
has all three gate parts and is always the operator's (answered (a) on 2026-12-18); its
`G0 passed` line carries the answer, and an adopt ends the run. Discovery is on by default
in a full run, waivable only on the operator's word, and offered in lite. The spikes run
through the research plugin's `research` skill (quick under an orchestrator unless the brief
cites the operator's answer, the intensity recorded), and without that plugin the run looks
them up in-session, discloses it and hints once. The requirements serial becomes
`NN_charter.md`. The state reference gains § Finding the place (row 0 for the Frame, the
re-run row, the adopt row, lite rows before full rows, an older series reading discovery as
skipped before the discovery row) and § Older series' discovery clause; dev-cycle's briefs
name discovery and G0, and G0 joins its hand-off clause.

A section-anchor check holds every "`references/<file>` § <heading>" inside the foundation
skill, and every "the `foundation` skill's `references/<file>` § <heading>" in dev-flow, to
a heading that exists, so a renumbering or a renamed section cannot leave a dead pointer.

Each check is proved by a mutant that fails it. Standard library only. Run from
plugins/dev-flow:

    python3 -m unittest discover -s tests -q
"""
import re
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
SKILLS = PLUGIN / "skills"
FOUND = SKILLS / "foundation"
REFS = FOUND / "references"
SKILL = FOUND / "SKILL.md"
STATE = REFS / "state.md"
GATES = REFS / "gates.md"
MOVES = REFS / "moves.md"
ARTIFACTS = REFS / "artifacts.md"
PROMPTS = REFS / "prompt-list.md"
RETROFIT = REFS / "retrofit.md"
FORMAT = SKILLS / "investigate" / "references" / "investigation-format.md"
DC = SKILLS / "dev-cycle"
DC_SKILL = DC / "SKILL.md"
AGENT_BRIEF = DC / "references" / "agent-brief.md"
REVIEW_BRIEF = DC / "references" / "review-brief.md"


def text(path):
    return path.read_text(encoding="utf-8")


def flat(s):
    return " ".join(s.split())


def mutate(s, old, new):
    """`s` with `old` replaced by `new`, matching across line breaks; `old` must occur
    exactly once, so a mutant that misses its target fails rather than passing vacuously."""
    pat = r"\s+".join(re.escape(w) for w in old.split())
    found = re.findall(pat, s)
    assert len(found) == 1, (old, len(found))
    return re.sub(pat, lambda m: new, s)


def section(s, heading):
    """The body of the `## <heading>` section, up to the next `## ` heading."""
    m = re.search(r"^## " + re.escape(heading) + r"\n(.*?)(?=^## |\Z)", s, re.M | re.S)
    return m.group(1) if m else ""


def line_of(s, start):
    """The one line of `s` that starts with `start`."""
    found = [x for x in s.splitlines() if x.startswith(start)]
    assert len(found) == 1, (start, len(found))
    return found[0]


def swap_lines(s, a, b):
    """`s` with the lines starting `a` and `b` swapped."""
    la, lb = line_of(s, a), line_of(s, b)
    lines = s.splitlines()
    i, j = lines.index(la), lines.index(lb)
    lines[i], lines[j] = lines[j], lines[i]
    return "\n".join(lines) + "\n"


def move_after(s, a, b):
    """`s` with the line starting `a` moved to just after the line starting `b`."""
    la, lb = line_of(s, a), line_of(s, b)
    lines = s.splitlines()
    lines.remove(la)
    lines.insert(lines.index(lb) + 1, la)
    return "\n".join(lines) + "\n"


# ---- foundation SKILL.md -------------------------------------------------------------

STEPS = ["Step 0 — Frame", "Step 1 — Discovery", "Step 2 — Requirements",
         "Step 3 — Architecture", "Step 4 — Phased plan", "Step 5 — File the work",
         "Step 6 — Report"]
HINT = re.compile(r"^dev-flow: discovery and phase facts were looked up in-session, "
                  r"unverified\. research adds [^\n]+: /plugin install "
                  r"research@kmacmcfarlane \(one-time tip; KMACMCFARLANE_NO_PEER_HINTS=1 "
                  r"hides these\)$")
ECHO = 'echo "${KMACMCFARLANE_NO_PEER_HINTS-}"'


def without_research(s):
    m = re.search(r"^\*\*Without research\.\*\*(.*?)^No marker is kept\.", s, re.M | re.S)
    return m.group(1) if m else ""


def skill_problems(s):
    out = []
    heads = re.findall(r"^## (Step \d+ — .+)$", s, re.M)
    if heads != STEPS:
        out.append(f"steps not 0-6 in order: {heads}")
    head = s.split("\n---\n", 1)[0]
    hint = re.search(r"^argument-hint: (.*)$", head, re.M)
    if not hint or "discovery" not in hint.group(1):
        out.append("argument-hint without discovery")
    disc = flat(section(s, "Step 1 — Discovery"))
    for phrase in ("build, extend or adopt", "`--item <the foundation item>`",
                   "Requirements does not start before gate G0 passes",
                   "§ Which item rule 1 applies",
                   "quick unless the brief cites a recorded operator answer",
                   "**gate G0** (§ The gates), which is always the operator's",
                   "**Adopt** ends the run"):
        if phrase not in disc:
            out.append(f"Step 1 without: {phrase}")
    req = flat(section(s, "Step 2 — Requirements"))
    if "a constraint `C<n>` with source `gate G0`" not in req:
        out.append("Step 2 does not read the G0 answer as a constraint")
    if "`NN_charter.md`" not in req:
        out.append("Step 2 does not write NN_charter.md")
    frame = flat(section(s, "Step 0 — Frame"))
    if '$WI note <id> -- "foundation' in frame:
        out.append("the foundation line written in the Frame, before 00_initial.md")
    if "written down with the first serial, `00_initial.md`, never before it" not in frame:
        out.append("the Frame does not say its answers wait for 00_initial.md")
    m = re.search(r"[Ww]rite `00_initial\.md`.*?regenerate `INDEX\.md`.*?With it, standalone "
                  r"with a store, write the foundation line: `\$WI note <id> -- \"foundation",
                  disc, re.S)
    if not m:
        out.append("the foundation line not written with 00_initial.md in Step 1")
    for phrase in ("**In a full run with discovery not waived**, then **gate G0**",
                   "**With discovery waived**", "requirements follows with no gate G0",
                   "**In a lite run**, discovery, when the Frame took it, runs inside the "
                   "`all` phase", "G0's lines join the one gate's checklist at gate G3"):
        if phrase not in disc:
            out.append(f"Step 1 without the scope: {phrase[:40]}")
    for phrase in ("**A discovery run after the first serial**",
                   "never writes a second `00_initial.md`: it writes `NN_discovery.md` at the "
                   "next free number, and the phase table's Serial cell names it",
                   "**In a full run**, write `00_initial.md`",
                   "A lite run writes `00_initial.md`, its Foundation block and the foundation "
                   "line once, at the end of the `all` phase, with or without discovery"):
        if phrase not in disc:
            out.append(f"Step 1 without: {phrase[:40]}")
    if "**In a lite run**, Steps 2–4 draft into the `all` phase: no serial, block or gate " \
            "until its end, when `00_initial.md` is written once and the one gate runs." \
            not in req:
        out.append("Step 2 without the lite sentence for Steps 2-4")
    if "lite: `00_initial.md`" in req:
        out.append("a per-step lite parenthetical in Step 2")
    orch = flat(section(s, "Running under an orchestrator"))
    if "and at discovery the spike reports under `<series>/research/`" not in orch:
        out.append("the orchestrated write list without the spike reports")
    if "a Probe-ahead spike is an Open Question, never a filed item" not in orch:
        out.append("the orchestrated Probe-ahead rule")
    if "skipped only on the operator's word" not in frame or "A lite run offers discovery" \
            not in frame:
        out.append("Frame without the spike list's default and waiver")
    unattended = flat(section(s, "Running unattended"))
    if "stops at gate G0" not in unattended or "gate G1" in unattended:
        out.append("an unattended run does not stop at gate G0")
    if "A lite run stops after the `all` phase's checklist and review, at its one gate" \
            not in unattended:
        out.append("an unattended lite run has no stop point")
    gates = flat(section(s, "The gates"))
    if "gates G0 and G1 always" not in gates:
        out.append("the gates section without G0 always the operator's")
    wr = without_research(s)
    if not wr:
        out.append("no Without research paragraph")
    else:
        body = flat(wr)
        fences = re.findall(r"^```text\n(.*?)^```$", wr, re.M | re.S)
        if len(fences) != 1 or len(fences[0].splitlines()) != 1 \
                or not HINT.match(fences[0].strip()):
            out.append("the hint is not one fenced line in the house form")
        if ECHO not in body or "naming `research`" not in body:
            out.append("the hint does not check the switch with the echo")
        if '"research not run: no research plugin"' not in body:
            out.append("no disclosure clause")
        if "never in a sub-agent or under an orchestrator's brief" not in body:
            out.append("the hint is not top-level only")
    return out


# ---- gates.md --------------------------------------------------------------------------

G0_LINES = [
    "Every spike the Frame named has a result, or the operator's recorded waiver, or for a "
    "spike only building can answer the line below.",
    "A spike only building can answer has, in place of a result, its filed Probe-ahead item "
    "(standalone) or the Open Question naming it (under an orchestrator), recorded as a hold "
    "at gate G0",
    "The prior-art spike names where it searched, and each candidate's fit against the "
    "stated wants, its licence and its maintenance, with sources.",
    "Every finding is sourced: a research report, or marked `unverified (research not "
    "run)` when research did not run.",
    "Each spike records the intensity it ran at, and whether that was the operator's answer "
    "or the default.",
    "A build, extend or adopt recommendation with its reason, naming the candidate for "
    "extend or adopt.",
    "Every question a spike raised is triaged: verified, asked, or held for requirements.",
    "Nothing here decides a requirement or a mechanism.",
]
G0_ROW = "| G0 discovery | always: build, extend or adopt | — |"


def gates_problems(s):
    out = []
    m = re.search(r"^\*\*Gate G0 — discovery\*\*\n(.*?)^\*\*Gate G1", s, re.M | re.S)
    if not m:
        return ["no Gate G0 checklist before G1's"]
    body = flat(m.group(1))
    for line in G0_LINES:
        if line not in body:
            out.append(f"G0 checklist without: {line[:50]}")
    if G0_ROW not in s.splitlines():
        out.append("§ 3 has no G0 row read always")
    if "at gate G0, approve: build | extend <what> | adopt <what>" not in flat(s):
        out.append("the decision's option (a) without G0's answers")
    if "G0's lines when discovery ran" not in flat(s):
        out.append("the lite line without G0's lines")
    return out


# ---- state.md --------------------------------------------------------------------------

G0_GRAMMAR = ("`G0 passed <YYYY-MM-DD> (<repo>#<N> | in session) — <build | extend <what> "
              "| adopt <what>>`")
G0_EXAMPLE = re.compile(r"^- G0 passed \d{4}-\d\d-\d\d \([^)]+\) — "
                        r"(build|extend \S.*|adopt \S.*)$", re.M)
ROW = re.compile(r"^\| (\d+) \| (.*?) \| (.*?) \|$")
F1_ROWS = [0, 1, 2, 3, 5, 6, 7, 8, 9, 11, 14, 15, 16]
# Each row's keys: every one but the last is held to the Found cell; the last is the start
# of the Place cell, so a row whose place changes fails even when its found text names it.
# Row 0's Place also holds its adopt arm (F2): a series with a block and no line, or a store
# already holding the run's items, takes the Frame's adopt path, never a second Frame.
ROW0_ADOPT = ("takes its **adopt path** when the series already has a Foundation block")
ROW_KEYS = {
    0: ("the Frame not done",
        "with a store, the foundation item carries no `foundation <slug>:` line",
        "store-less, the series has no Foundation block", "the Frame"),
    1: ("`re-run after <reopen serial>`", "that re-run"),
    2: ("ending `— adopt <what>`", "finished (adopted)"),
    3: ("lite, no `G3 passed` line", "the `all` phase"),
    5: ("lite, `G3 passed`", "the filing"),
    6: ("lite, the foundation item done", "finished"),
    7: ("full, an older series", "read discovery as `skipped (run began before discovery)`"),
    8: ("full, no `G0 passed` line, discovery not skipped", "discovery"),
    9: ("full, no `G1 passed` line", "requirements"),
    11: ("full, no `G2 passed` line", "architecture"),
    14: ("full, no `G3 passed` line", "plan"),
    15: ("full, `G3 passed`", "the filing"),
    16: ("full, the foundation item done", "finished"),
}


def place_rows(s):
    """[(number, found, place)] of § Finding the place's table, in order."""
    rows = []
    for line in section(s, "Finding the place").splitlines():
        m = ROW.match(line)
        if m:
            rows.append((int(m.group(1)), m.group(2), m.group(3)))
    return rows


def place_problems(s):
    rows = place_rows(s)
    if not rows:
        return ["no § Finding the place table"]
    out = []
    nums = [r[0] for r in rows]
    if nums != sorted(nums) or len(set(nums)) != len(nums):
        out.append(f"rows out of order: {nums}")
    if nums[0] != 0:
        out.append("row 0 is not first")
    missing = [n for n in F1_ROWS if n not in nums]
    if missing:
        out.append(f"rows missing: {missing}")
    by = {n: (found, place) for n, found, place in rows}
    for n, keys in ROW_KEYS.items():
        if n not in by:
            continue
        found_cell, place_cell = by[n]
        for k in keys[:-1]:
            if k not in found_cell:
                out.append(f"row {n}'s Found without: {k}")
        if not place_cell.startswith(keys[-1]):
            out.append(f"row {n}'s Place is not: {keys[-1]}")
    if 0 in by and ROW0_ADOPT not in by[0][1]:
        out.append("row 0's Place without its adopt arm")
    found = [r[1] for r in rows]
    lite = [i for i, f in enumerate(found) if f.startswith("lite")]
    full = [i for i, f in enumerate(found) if f.startswith("full")]
    if lite and full and max(lite) > min(full):
        out.append("a lite row after a full row")
    adopt = [i for i, f in enumerate(found) if "— adopt <what>" in f]
    rerun = [i for i, f in enumerate(found) if "re-run after" in f]
    if len(adopt) != 1 or len(rerun) != 1:
        out.append("not one adopt row and one re-run row")
    elif not (rerun[0] < adopt[0] < min(lite + full)):
        out.append("the adopt row is not after the re-run row and before every lite and "
                   "full row")
    older = [i for i, f in enumerate(found) if f.startswith("full, an older series")]
    disc = [i for i, f in enumerate(found) if f.startswith("full, no `G0 passed`")]
    if older and disc and older[0] > disc[0]:
        out.append("the older-series row after the discovery row")
    return out


def state_problems(s):
    out = []
    series = section(s, "The series")
    if not re.search(r"^\| `00_initial\.md` \| frame and discovery", series, re.M):
        out.append("the series table's 00_initial.md row does not name discovery")
    if not re.search(r"^\| `NN_charter\.md` \| requirements", series, re.M):
        out.append("no NN_charter.md row")
    if not re.search(r"^\| `NN_discovery\.md` \| discovery run after the first serial .*"
                     r"never a second `00_initial\.md` \|$", series, re.M):
        out.append("no NN_discovery.md row")
    m = re.search(r"^## The Foundation block\n(.*?)^## Finding the place", s, re.M | re.S)
    block = m.group(1) if m else ""  # its fenced example holds a `## Foundation` line
    first = re.search(r"^\| (\w+) \| \d\d_\w+\.md \|", block, re.M)
    if not first or first.group(1) != "discovery":
        out.append("the block example's first phase row is not discovery")
    if G0_GRAMMAR not in flat(block):
        out.append("the G0 line's grammar without the answer suffix")
    if not G0_EXAMPLE.search(block):
        out.append("the example's G0 line without the answer suffix")
    if "`skipped (<why>)`" not in flat(block):
        out.append("the Gate cell without skipped")
    older = flat(section(s, "Older series"))
    if "a yes runs the discovery phase, writing `NN_discovery.md` at the next free number " \
            "(never a second `00_initial.md`" not in older:
        out.append("§ Older series: a late discovery without NN_discovery.md")
    if "in its next gate decision, default skip" not in older:
        out.append("§ Older series without the default skip")
    if "`skipped (run began before discovery)`" not in older:
        out.append("§ Older series without the skipped value")
    if "Row 0 sends it to the Frame's adopt path at its next phase boundary" not in older:
        out.append("§ Older series without the line-less block case")
    item = flat(section(s, "The work item"))
    if "written with the first serial (`00_initial.md`), never before it" not in item:
        out.append("the foundation line not written with the first serial")
    if "**After an adopt** at gate G0" not in item or "`$WI done <id> --drop" not in item:
        out.append("§ The work item without the adopt close")
    return out + place_problems(s)


# ---- the other files -------------------------------------------------------------------

MOVES_SENTENCE = ("The G0 answer (build, extend <what> or adopt <what>) enters phase 1 as a "
                  "constraint `C<n>` with source `gate G0`, so an answer that changes it "
                  "reopens requirements")


def moves_problems(s):
    return [] if MOVES_SENTENCE in flat(s) else ["moves.md without the G0 constraint rule"]


def format_problems(s):
    body = flat(section(s, "Foundation series"))
    out = []
    if "`NN_charter.md`" not in body:
        out.append("§ Foundation series does not name NN_charter.md")
    if "the frame and the discovery" not in body:
        out.append("§ Foundation series: 00_initial.md without discovery")
    if "`NN_discovery.md` for a discovery run after the first serial" not in body:
        out.append("§ Foundation series without NN_discovery.md")
    return out


def artifacts_problems(s):
    out = []
    for row in ("| Prior art |", "| Spike result |"):
        if not re.search(r"^" + re.escape(row) + r" [^|]+ \| 0 \|", s, re.M):
            out.append(f"no phase-0 {row} row")
    if "Phase 0, in the first serial (`00_initial.md`)" not in s:
        out.append("no phase-0 template")
    if "after the frame; a late discovery in `NN_discovery.md`:" not in flat(s):
        out.append("the phase-0 template without a late discovery's serial")
    if "Phase 1, in the charter serial (`NN_charter.md`" not in s:
        out.append("phase 1 not in the charter serial")
    return out


def prompts_problems(s):
    body = flat(section(s, "Prior-art round"))
    return [] if "Has anyone built this" in body else ["no prior-art round"]


def retrofit_problems(s):
    out = [] if "`skipped (retrofit)`" in s else ["retrofit without discovery skipped"]
    if "then discovery writes `NN_discovery.md` at the next free number" not in flat(s):
        out.append("retrofit's discovery without NN_discovery.md")
    return out


RESUME = DC / "references" / "resume.md"
S7_CLAUSE = ("at gate G0, G1 or G2 it never reaches Step 6 or `$WI done` (a G0 adopt answer "
             "ends as that bullet says)")
ADOPT_CLAUSE = ("An adopt answer at gate G0 ends the run as the `foundation` skill's "
                "`references/state.md` § The work item, After an adopt, says, then Step 6.")


def resume_problems(s):
    return [] if S7_CLAUSE in flat(s) else ["S7 without G0 and its adopt clause"]


def dc_skill_problems(s):
    body = flat(s)
    out = []
    if ADOPT_CLAUSE not in body:
        out.append("the foundation bullet without the adopt clause")
    if "Foundation plan variant: discovery, then requirements, then architecture" not in body:
        out.append("the foundation bullet's phase list without discovery")
    if "**At a `CLEAR`, or after a carry (rule 4), on gate G0, G1 or G2**" not in body:
        out.append("G0 not in the hand-off clause")
    if "(gates G0 and G1 always)" not in body:
        out.append("G0 not always the operator's")
    return out


def agent_brief_problems(s):
    body = flat(section(s, "Foundation plan variant"))
    out = []
    if "<phase> is discovery, requirements, architecture, plan" not in body:
        out.append("the brief's phase list without discovery")
    if "The previous gate, <G0|G1|G2>" not in body or "`<G0|G1|G2> passed" not in body:
        out.append("the brief's gates without G0")
    if "<G1|G2>" in body:
        out.append("the old gate list")
    if "The spikes run quick, unless this line cites" not in body:
        out.append("the brief without the spikes' intensity line")
    return out


def review_brief_problems(s):
    body = flat(s)
    out = []
    if "this is gate <G0 | G1 | G2 | G3> of a foundation series" not in body:
        out.append("the review brief's gate list without G0")
    if "<G1 | G2 | G3>" in body:
        out.append("the old gate list")
    return out


# ---- the section-anchor check ----------------------------------------------------------

ANCHOR = re.compile(r"(the (?!dev-flow )[\w-]+ plugin's `[\w-]+` skill's |the `([\w-]+)` skill's )?"
                    r"`references/([\w.-]+\.md)` § ")


def headings(s):
    """Every anchor a '§' can name in a text, fenced blocks left out: a markdown heading's
    text (and a numbered heading's number alone), or a paragraph's bold lead."""
    out, fenced = [], False
    for line in s.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced:
            m = re.match(r"#{1,6} (.+?)\s*$", line) or re.match(r"\*\*([^*]+?)\.?\*\*", line)
            if m:
                out.append(m.group(1))
                n = re.match(r"(\d+)\. ", m.group(1))
                if n:
                    out.append(n.group(1))
    return out


def resolves(ref, heads):
    return any(ref.startswith(h) and not re.match(r"\w", ref[len(h):]) for h in heads)


def anchor_files():
    """{path: text} for every dev-flow *.md."""
    return {p: text(p) for p in sorted(PLUGIN.rglob("*.md"))}


def anchor_problems(files):
    """Each foundation-skill anchor in `files` that names no file or heading. Inside the
    foundation skill, a bare `references/<file>` § is its own; anywhere, one led by "the
    `foundation` skill's" is the foundation skill's, and inside the foundation skill one led
    by another dev-flow skill's name is that skill's. Returns (problems, anchors checked)."""
    out, checked = [], 0
    for path, body in files.items():
        inside = FOUND in path.parents
        f = flat(body)
        for m in ANCHOR.finditer(f):
            other_plugin, skill, ref = m.group(1), m.group(2), m.group(3)
            if other_plugin and not skill:
                continue
            if skill is None:
                if not inside:
                    continue
                skill = "foundation"
            elif skill != "foundation" and not inside:
                continue
            target = SKILLS / skill / "references" / ref
            heading = f[m.end():m.end() + 80]
            where = f"{path.relative_to(PLUGIN)}: {skill} {ref} § {heading[:40]}"
            if target not in files and not target.is_file():
                out.append(f"{where}: no such file")
                continue
            checked += 1
            if not resolves(heading, headings(files.get(target) or text(target))):
                out.append(f"{where}: no such heading")
    return out, checked


# ---- tests -----------------------------------------------------------------------------

class TestFoundationSkill(unittest.TestCase):
    def setUp(self):
        self.s = text(SKILL)

    def test_clean(self):
        self.assertEqual(skill_problems(self.s), [])

    def test_mutants(self):
        s = self.s
        mutants = {
            "discovery heading deleted": mutate(s, "## Step 1 — Discovery", ""),
            "two steps swapped": s.replace("## Step 3 — Architecture", "## Step X")
                                  .replace("## Step 4 — Phased plan", "## Step 3 — Architecture")
                                  .replace("## Step X", "## Step 4 — Phased plan"),
            "argument-hint without discovery": mutate(
                s, "[discovery | requirements", "[requirements"),
            "no adopt": mutate(s, "**Adopt** ends the run", "It ends"),
            "no --item": mutate(s, "and standalone `--item <the foundation item>`", ""),
            "no G0 order": mutate(s, "Requirements does not start before gate G0 passes",
                                  "Requirements may start"),
            "no rule-1 sentence": mutate(s, "§ Which item rule 1 applies", "applies"),
            "no cited-answer sentence": mutate(
                s, "quick unless the brief cites a recorded operator answer",
                "quick or deeper as it chooses"),
            "G0 not the operator's": mutate(s, "which is always the operator's", ""),
            "no G0 constraint": mutate(
                s, "phase 1 as a constraint `C<n>` with source `gate G0`", "phase 1"),
            "unattended at G1": mutate(s, "and stops at gate G0 with", "and stops at gate G1 with"),
            "the switch clause dropped": s.replace(
                "research@kmacmcfarlane (one-time tip; KMACMCFARLANE_NO_PEER_HINTS=1 hides "
                "these)", "research@kmacmcfarlane"),
            "the echo dropped": s.replace(
                f"`{ECHO}` prints `1` or a\ncomma list naming `research`",
                "the switch is set"),
            "the hint about prior art only": mutate(
                s, "dev-flow: discovery and phase facts were", "dev-flow: prior art was"),
            "the hint on two lines": s.replace(
                "unverified. research adds", "unverified.\nresearch adds"),
            "no disclosure": mutate(s, '"research not run: no research plugin"', "so"),
            "the frame's waiver dropped": mutate(
                s, "skipped only on the operator's word,", ""),
            "step 9 back in the Frame": mutate(
                s, "   a yes.\n", '   a yes.\n9. **The foundation line**: `$WI note <id> -- '
                   '"foundation <slug>: umbrella"`.\n'),
            "the line moved out of Step 1": mutate(
                s, "With it, standalone with a store, write the foundation line:",
                "Later, write the foundation line:"),
            "the Frame's wait sentence dropped": mutate(
                s, "written down with the first serial, `00_initial.md`, never before it,",
                "written down"),
            "G0 unscoped": mutate(s, "**In a full run with discovery not waived**, then",
                                  "Then"),
            "no waived arm": mutate(s, "**With discovery waived**", "Otherwise"),
            "no lite line": mutate(s, "**In a lite run**, discovery,", "Discovery,"),
            "late discovery writes 00_initial": mutate(
                s, "it writes `NN_discovery.md` at the next free number, and the phase table's "
                   "Serial cell names it", "it writes `00_initial.md`"),
            "the 00_initial paragraph unscoped": mutate(
                s, "**In a full run**, write `00_initial.md`", "Write `00_initial.md`"),
            "no lite write-once": mutate(
                s, "A lite run writes `00_initial.md`, its Foundation block and the foundation "
                   "line once, at the end of the `all` phase, with or without discovery.", ""),
            "no lite sentence": mutate(
                s, "**In a lite run**, Steps 2–4 draft into the `all` phase", "Steps 2–4 draft"),
            "the lite parenthetical back": mutate(
                s, "(`NN_charter.md`, the charter draft;",
                "(`NN_charter.md`, the charter draft; lite: `00_initial.md`;"),
            "no unattended lite stop": mutate(
                s, "A lite run stops after the `all` phase's checklist and review, at its one "
                   "gate, with the approval asked the same way.", ""),
            "no spike reports": mutate(
                s, ", and at discovery the spike reports under `<series>/research/`", ""),
            "probe filed": mutate(s, "a Probe-ahead spike is an Open Question, never a filed item",
                                  "a Probe-ahead spike is filed"),
        }
        for name, m in mutants.items():
            with self.subTest(name):
                self.assertNotEqual(m, s, "the mutant changed nothing")
                self.assertNotEqual(skill_problems(m), [])


class TestGates(unittest.TestCase):
    def setUp(self):
        self.s = text(GATES)

    def test_clean(self):
        self.assertEqual(gates_problems(self.s), [])

    def test_each_checklist_line_has_a_mutant(self):
        for line in G0_LINES:
            with self.subTest(line[:40]):
                self.assertNotEqual(gates_problems(mutate(self.s, line, "")), [])

    def test_mutants(self):
        s = self.s
        for name, m in {
            "G0 reported": mutate(s, G0_ROW, "| G0 discovery | reported | — |"),
            "no G0 answers in (a)": mutate(
                s, "; at gate G0, approve: build | extend <what> | adopt <what>", ""),
            "no lite G0 lines": mutate(s, ", and G0's lines when discovery ran", ""),
        }.items():
            with self.subTest(name):
                self.assertNotEqual(gates_problems(m), [])


class TestState(unittest.TestCase):
    def setUp(self):
        self.s = text(STATE)

    def test_clean(self):
        self.assertEqual(state_problems(self.s), [])

    def test_mutants(self):
        s = self.s
        for name, m in {
            "00_initial without discovery": mutate(
                s, "| `00_initial.md` | frame and discovery", "| `00_initial.md` | frame and requirements"),
            "no charter row": mutate(s, "| `NN_charter.md` | requirements", "| `NN_other.md` | x"),
            "discovery row not first": swap_lines(s, "| discovery | 00_initial.md",
                                                  "| requirements | 01_charter.md"),
            "the suffix dropped": mutate(
                s, "(<repo>#<N> | in session) — <build | extend <what> | adopt <what>>`",
                "(<repo>#<N> | in session)`"),
            "the example's suffix dropped": mutate(
                s, "(claude-plugins#194) — build", "(claude-plugins#194)"),
            "no NN_discovery row": mutate(s, "| `NN_discovery.md` |", "| `NN_x.md` |"),
            "older series writes 00_initial": mutate(
                s, "writing `NN_discovery.md` at the next free number",
                "writing `00_initial.md`"),
            "no default skip": mutate(s, "in its next gate decision, default skip",
                                      "in its next gate decision"),
            "no adopt close": mutate(s, "`$WI done <id> --drop", "`$WI handoff <id>"),
            "no line-less block case": mutate(
                s, "Row 0 sends it to the Frame's adopt path at its next phase boundary, and",
                ""),
            "the line before the serial": mutate(
                s, "written with the first serial (`00_initial.md`), never before it,",
                "the Frame's last write,"),
        }.items():
            with self.subTest(name):
                self.assertNotEqual(state_problems(m), [])

    def test_place_mutants(self):
        s = self.s
        for name, m in {
            "row 0 below row 1": swap_lines(s, "| 0 |", "| 1 |"),
            "row 0's store arm dropped": mutate(
                s, "with a store, the foundation item carries no `foundation <slug>:` line", ""),
            "row 0's block condition dropped": mutate(
                s, "takes its **adopt path** when the series already has a Foundation block "
                   "(an older series) or", "takes its **adopt path** when"),
            "row 0's store-less arm dropped": mutate(
                s, "; store-less, the series has no Foundation block and the run holds no "
                   "Frame answer", ""),
            "adopt row below the lite rows": move_after(s, "| 2 |", "| 6 |"),
            "adopt row below full no G1": move_after(s, "| 2 |", "| 9 |"),
            "rows 3 and 8 swapped": swap_lines(s, "| 3 |", "| 8 |"),
            "rows 7 and 8 swapped": swap_lines(s, "| 7 |", "| 8 |"),
            "row 3's content in row 8's place": mutate(
                s, "| 3 | lite, no `G3 passed` line |", "| 3 | full, no `G0 passed` line |"),
            "a row dropped": mutate(s, line_of(s, "| 11 |"), ""),
            "row 0's place changed to discovery": mutate(
                s, "Frame answer | the Frame;", "Frame answer | discovery;"),
            "row 8's place changed to requirements": mutate(
                s, "discovery not skipped | discovery |",
                "discovery not skipped | requirements |"),
        }.items():
            with self.subTest(name):
                self.assertNotEqual(place_problems(m), [])


class TestOtherFiles(unittest.TestCase):
    CASES = [
        (MOVES, moves_problems, [(MOVES_SENTENCE.split(", so")[0], "The G0 answer is evidence")]),
        (FORMAT, format_problems, [("Then `NN_charter.md` (the requirements, as the charter "
                                    "draft), ", "Then "),
                                   ("the frame and the discovery", "the frame and the requirements"),
                                   ("`NN_discovery.md` for a discovery run", "`NN_x.md` for a run")]),
        (ARTIFACTS, artifacts_problems, [("unless the operator waived it | 0 |",
                                          "unless the operator waived it | 1 |"),
                                         ("Phase 0, in the first serial", "Phase 0, elsewhere"),
                                         ("; a late discovery in `NN_discovery.md`", ""),
                                         ("Phase 1, in the charter serial", "Phase 1, in the first serial")]),
        (PROMPTS, prompts_problems, [("## Prior-art round", "## Prior art")]),
        (RETROFIT, retrofit_problems, [("`skipped (retrofit)`", "`retrofit`"),
                                       ("then discovery writes `NN_discovery.md`",
                                        "then discovery writes `00_initial.md`")]),
        (DC_SKILL, dc_skill_problems, [
            ("**At a `CLEAR`, or after a carry (rule 4), on gate G0, G1 or G2**",
             "**At a `CLEAR`, or after a carry (rule 4), on gate G1 or G2**"),
            ("Foundation plan variant: discovery, then requirements",
             "Foundation plan variant: requirements"),
            ("(gates G0 and G1 always)", "(gate G1 always)"),
            ("An adopt answer at gate G0 ends the run", "An adopt answer at gate G0 goes on")]),
        (AGENT_BRIEF, agent_brief_problems, [
            ("<phase> is discovery, requirements,", "<phase> is requirements,"),
            ("The previous gate, <G0|G1|G2>", "The previous gate, <G1|G2>"),
            ("`<G0|G1|G2> passed", "`<G1|G2> passed"),
            ("The spikes run quick, unless this line cites", "The spikes run")]),
        (REVIEW_BRIEF, review_brief_problems, [("<G0 | G1 | G2 | G3>", "<G1 | G2 | G3>")]),
        (RESUME, resume_problems, [
            ("at gate G0, G1 or G2 it never", "at gate G1 or G2 it never"),
            (" (a G0 adopt answer ends as that bullet says)", "")]),
    ]

    def test_clean(self):
        for path, check, _ in self.CASES:
            with self.subTest(path.name):
                self.assertEqual(check(text(path)), [])

    def test_mutants(self):
        for path, check, muts in self.CASES:
            for old, new in muts:
                with self.subTest(f"{path.name}: {old[:40]}"):
                    self.assertNotEqual(check(mutate(text(path), old, new)), [])


class TestAnchors(unittest.TestCase):
    def test_every_anchor_resolves(self):
        bad, checked = anchor_problems(anchor_files())
        self.assertEqual(bad, [], "\n" + "\n".join(bad))
        self.assertGreater(checked, 20, "the reader matched too few anchors")

    def test_reader_sees_known_anchors(self):
        files = {SKILL: "the `foundation` skill's `references/state.md` § Finding the place, "
                        "and `references/gates.md` § 3, and the `dev-cycle` skill's "
                        "`references/bindings.md` § Store snippet, and the research plugin's "
                        "`research` skill's `references/x.md` § Nothing here."}
        bad, checked = anchor_problems(files)
        self.assertEqual((bad, checked), ([], 3))

    def test_renamed_heading_fails(self):
        files = anchor_files()
        files[STATE] = mutate(files[STATE], "## Finding the place", "## Where to resume")
        bad, _ = anchor_problems(files)
        self.assertTrue(any("Finding the place" in b for b in bad), bad)

    def test_missing_file_fails(self):
        files = {SKILL: "see `references/nowhere.md` § Anything."}
        bad, _ = anchor_problems(files)
        self.assertEqual(len(bad), 1)
        self.assertIn("no such file", bad[0])


if __name__ == "__main__":
    unittest.main()
