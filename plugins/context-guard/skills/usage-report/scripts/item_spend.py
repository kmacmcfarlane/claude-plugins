#!/usr/bin/env python3
"""item_spend — one work item's share of the weekly quota, per phase, by agent id.

It takes a work-item file, joins every agent id on its `agent:` lines to the
agents' local transcripts, and weighs their tokens per phase. Run it as
`usage_report.py item <item file>` (or `item_spend.py <item file>`); it reads,
never writes.

The unit is weekly quota points: a phase's share of the weekly window, in
percent of the week, at this window's measured local rate. With no usable
rate, the text shows Opus-equivalent tokens instead. The prices in
prices.json weigh token classes and models against each other; `usd` in the
JSON is that relative weight, never a bill, and the item text shows no dollar
figure.

The rules:

- **Ids.** Every agent id on any `agent:` line counts, whatever the line's
  shape: role first (`agent: reviewer <id> round 2`), id first
  (`agent: <id> (plan reviewer r2)`), no role (`agent: <id> round 5
  (resumed)`), or several ids on one line. An id is `a` + 16 hex, or a named
  agent's `a<words>-<16 hex>`. The role is read from the line's text (its first
  word when that is a role); a line with none takes an earlier line's role for
  the same id, else the agent meta's `description`, else `unknown`.
- **Segments.** Each id's transcript is split at its user-text turns (the
  brief, then each coordinator message). Every segment counts: an id with more
  segments than `agent:` lines is flagged `unrecorded` and still counted; one
  with fewer is flagged `lost`. An id with transcripts in several session
  directories (resumed from a later session) has every file read, deduped
  together.
- **Nested agents** are an agent's own sub-agents, by `parentAgentId` in their
  meta, recursively. They count, and are never review boundaries.
- **Phases, first by mode `target:` lines.** A mode line is a line matching
  `^target: (plan|full|review) `. It opens a pair: phase `plan` for `plan`,
  `build` for `full` or `review`; its ref is the line's second word. Any other
  `target:` line is ignored: it neither opens nor ends a phase. On a record
  with a mode line, each recorded agent id takes the phase and the pair of the
  last mode line above its **first** `agent:` line. All of its segments go
  there, surplus ones included; so do its nested descendants (a child already
  placed under an earlier ancestor keeps that place), never by their own start
  times; and so does a lost id (one with no transcript). An id whose first
  `agent:` line is above every mode line goes to its own phase, `unopened`
  (JSON key `unbudgeted`), flagged, never dropped.
- **Older records.** With no mode line, a record with timestamped
  `budget: <UTC> <plan|build> …` lines splits by time: a segment belongs to the
  phase whose first `budget:` time is the latest at or before the segment's
  start, and a segment before every such line is `unopened`. A `budget:` line
  is never read as an amount. With neither, the phases are inferred: with a
  planner and an implementer, segments before the first implementer segment
  are `plan` and the rest `build`; otherwise one phase, `plan` when a planner
  ran or the type is `spike`, else `build`. That is flagged.
- **Records.** Deduped per API response by (`message.id`, `requestId`), the
  line with the most output tokens kept. Zero-token records (`<synthetic>`)
  are skipped. Claude models only: a record whose model has no `claude` in it
  is left out and reported. A Claude model with tokens that the price table
  does not know makes its phase **unread** — it is never weighed as another
  model.
- **Lost transcripts.** An id with no transcript makes its pair unread, always,
  and its phase unread, unless the record is an older one with a
  `cost: <UTC> <phase> $<spent> of $<budget> …` line of that phase after the
  id's last `agent:` line: then the phase reads as that `cost:` line's spent
  weight plus every segment that starts after its time, flagged
  `lost transcript`.
- **An implementer in a plan pair.** An older record may hold a `target: plan`
  line with an implementer recorded under it and no `full` or `review` line,
  so its build work counts in plan. Each such pair is flagged
  `implementer in a plan pair (line N)`, N the mode line's number.
- **Reviews.** A review round is a reviewer segment that follows producer work
  (an implementer or planner segment), or the first review; reviewer segments
  with no producer work between them are one round. `review_series` orders a
  phase's own segments by time: the cumulative figure after each review is
  every segment of the phase that started at or before that review ended.
- **The week.** The rate is this window's local weight per 1% of the week:
  every Claude record under the projects root since the window opened (its
  `resets_at` less seven days), weighed and deduped the same way, divided by
  the weekly `used_percentage`. The reading comes from
  `--week-used`/`--week-resets-at`, else the newest status-line sensor record
  (`<config>/statusline/sensor/*.json`, written by statusline-hub; soft — with
  none, Opus-equivalent tokens are shown). Spend counts up to the reading's
  time. No rate is read below 10% used (too coarse), from a stale reading (its
  window already reset), or with no local spend. A Claude model the price
  table does not know is skipped from the rate, never fatal: the rate measures
  the known models, and the week line names each skipped one with its tokens,
  deduped per response like the priced records (`unpriced: <model> (<N> tok)`;
  JSON `week.unpriced`). `--per-percent` gives
  the rate outright.

The JSON keeps `phases.plan` and `phases.build` as sums, each with `usd` (the
relative weight) and `reading`, plus `share_of_week_percent`, `segments`,
`cumulative_after_review`, `models`, `unread`, `lost_transcripts` and
`opus_equivalent_tokens`; `pairs` lists one entry per mode line, in record
order, with `line`, `mode`, `ref`, `phase`, `usd`, `share_of_week_percent` and
`reading`.

Known limits: a coordinator message sent mid-round splits that round (an extra
segment; totals unaffected); the orchestrator's own turns and sessions an agent
starts itself are not seen.
"""
import glob
import json
import os
import re
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import usage_report as ur  # noqa: E402

ID_RE = re.compile(r"(?<![\w-])a(?:[a-z0-9]+(?:-[a-z0-9]+)*-)?[0-9a-f]{16}(?![\w-])")
AGENT_RE = re.compile(r"^agent:\s*(.*)$")
# A mode line opens a pair; any other target: line is ignored.
MODE_RE = re.compile(r"^target: (plan|full|review) +(\S*)")
# An older record's budget: line: only its time and phase are read, never an amount.
BUDGET_RE = re.compile(r"^budget:\s*(\S+)\s+(plan|build)(?:\s|$)")
COST_RE = re.compile(r"^cost:\s*(\S+)\s+(plan|build)\s+"
                     r"(?:\$([0-9][0-9,]*(?:\.[0-9]+)?)\s+of\s+\$([0-9][0-9,]*(?:\.[0-9]+)?)|(unread))(.*)$")
RIDER_RE = re.compile(r"^(budget|cost):")
TYPE_RE = re.compile(r"^type:\s*(.*)$", re.M)
# Substring -> role, first match wins (the evidence script's order).
ROLES = (("fable second opinion", "cross-check"), ("cross-check", "cross-check"),
         ("(fable)", "cross-check"), ("plan reviewer", "reviewer"),
         ("reviewer", "reviewer"), ("planner", "planner"),
         ("implementer", "implementer"), ("research-lane", "research"),
         ("research-verifier", "research"), ("render", "helper"),
         ("brief writer", "helper"), ("scribe", "helper"), ("scout", "helper"))
LEADING_ROLES = {"reviewer": "reviewer", "reviewer-light": "reviewer",
                 "planner": "planner", "planner-deep": "planner",
                 "implementer": "implementer", "implementer-critical": "implementer",
                 "implementer-deep": "implementer", "cross-checker": "cross-check",
                 "cross-checker-deep": "cross-check", "scout": "helper",
                 "scribe": "helper", "research-lane": "research",
                 "research-verifier": "research"}
PRODUCERS = ("implementer", "planner")
PHASES = ("plan", "build")
UNBUDGETED = "unbudgeted"     # the JSON key; the text says `unopened`
SHOWN = {UNBUDGETED: "unopened"}
MIN_WEEK_PERCENT = 10
WEEK = timedelta(days=7)


def _money(text):
    return float(text.replace(",", ""))


def role_of(text):
    """The role a line's text names, or None."""
    words = text.strip().lower().split()
    if words and words[0] in LEADING_ROLES:
        return LEADING_ROLES[words[0]]
    lowered = text.lower()
    for needle, role in ROLES:
        if needle in lowered:
            return role
    return None


# --------------------------------------------------------------------------
# the item record


class ItemRecord:
    """The lines of one item file the reader uses, in file order."""

    def __init__(self, text, name=None):
        self.name = name
        head = text.split("---", 2)[1] if text.startswith("---") else ""
        match = TYPE_RE.search(head)
        self.type = match.group(1).strip().strip('"') if match else ""
        self.agent_lines = []   # (line number, ids, role or None)
        self.modes = []         # dict(index, line, mode, ref, phase)
        self.budgets = []       # dict(line, at, phase)
        self.costs = []         # dict(line, at, phase, spent or None, budget)
        self.ignored = []       # (line number, why)
        for number, line in enumerate(text.splitlines(), 1):
            agent = AGENT_RE.match(line)
            if agent:
                ids = ID_RE.findall(agent.group(1))
                if ids:
                    self.agent_lines.append((number, ids, role_of(agent.group(1))))
                continue
            mode = MODE_RE.match(line)
            if mode:
                self.modes.append(dict(index=len(self.modes), line=number,
                                       mode=mode.group(1), ref=mode.group(2),
                                       phase="plan" if mode.group(1) == "plan" else "build"))
                continue
            budget = BUDGET_RE.match(line)
            if budget:
                at = ur.parse_timestamp(budget.group(1))
                if at is None:
                    self.ignored.append((number, "budget: line without a UTC time"))
                    continue
                self.budgets.append(dict(line=number, at=at, phase=budget.group(2)))
                continue
            cost = COST_RE.match(line)
            if cost:
                at = ur.parse_timestamp(cost.group(1))
                if at is None:
                    self.ignored.append((number, "cost: line without a UTC time"))
                    continue
                self.costs.append(dict(
                    line=number, at=at, phase=cost.group(2),
                    spent=None if cost.group(5) else _money(cost.group(3)),
                    budget=None if cost.group(5) else _money(cost.group(4))))
                continue
            rider = RIDER_RE.match(line)
            if rider:
                self.ignored.append((number, "%s: line not in the timestamped shape "
                                     "(%s: <UTC> <plan|build> ...)" % (rider.group(1),
                                                                       rider.group(1))))

    @classmethod
    def load(cls, path):
        path = Path(path)
        return cls(path.read_text(encoding="utf-8", errors="replace"), name=path.stem)

    def ids_in_order(self):
        """(order of first appearance, line count per id, role per id)."""
        order, count, role = [], {}, {}
        for _, ids, line_role in self.agent_lines:
            for aid in ids:
                if aid not in count:
                    order.append(aid)
                    count[aid] = 0
                    role[aid] = line_role
                elif line_role and not role[aid]:
                    role[aid] = line_role
                count[aid] += 1
        return order, count, role

    def lines_of(self, aid):
        return [n for n, ids, _ in self.agent_lines if aid in ids]

    def mode_above(self, number):
        """The last mode line above line `number`, or None."""
        found = None
        for mode in self.modes:
            if mode["line"] < number:
                found = mode
        return found

    def phase_at_line(self, number):
        """The phase of the last mode line above `number` when the record has
        any, else of the last budget: line above it; None above every one."""
        marks = self.modes if self.modes else self.budgets
        phase = None
        for mark in marks:
            if mark["line"] < number:
                phase = mark["phase"]
        return phase


# --------------------------------------------------------------------------
# transcripts


class TranscriptIndex:
    """Every sub-agent transcript under a projects root, with its meta."""

    def __init__(self, root):
        self.root = Path(root)
        self.files, self.meta, self.children = {}, {}, {}
        pattern = str(self.root / "*" / "*" / "subagents" / "agent-*.jsonl")
        for path in sorted(glob.glob(pattern)):
            aid = os.path.basename(path)[len("agent-"):-len(".jsonl")]
            # One id can have a transcript in several session directories (an
            # agent resumed from a later session): every file is read.
            self.files.setdefault(aid, []).append(Path(path))
            meta = {}
            try:
                with open(path[:-len(".jsonl")] + ".meta.json", encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if isinstance(loaded, dict):
                    meta = loaded
            except (OSError, ValueError):
                pass
            self.meta.setdefault(aid, meta)
        for aid, meta in self.meta.items():
            parent = meta.get("parentAgentId") or meta.get("parent_agent_id")
            if parent and parent != aid:
                self.children.setdefault(parent, []).append(aid)
        self._reads = {}

    def read(self, aid, table):
        """The AgentRead for an id, or None when it has no transcript."""
        if aid not in self._reads:
            paths = self.files.get(aid)
            self._reads[aid] = read_agent(paths, table) if paths else None
        return self._reads[aid]

    def descendants(self, aid):
        # The walk passes through recorded ids by design (06 § F4).
        out, seen, stack = [], {aid}, list(self.children.get(aid, []))
        while stack:
            child = stack.pop(0)
            if child in seen:
                continue
            seen.add(child)
            out.append(child)
            stack.extend(self.children.get(child, []))
        return out


class Segment:
    __slots__ = ("id", "role", "start", "end", "usd", "tokens", "opus_eq", "models",
                 "unknown", "phase", "pair")

    def __init__(self, start):
        self.id = None
        self.role = None
        self.start = start
        self.end = start
        self.usd = 0.0
        self.tokens = 0
        self.opus_eq = 0.0
        self.models = {}
        self.unknown = {}
        self.phase = None
        self.pair = None


class AgentRead:
    def __init__(self, segments, non_claude, synthetic):
        self.segments = segments
        self.non_claude = non_claude
        self.synthetic = synthetic


def is_claude(model):
    return bool(model) and "claude" in model.lower()


def price_tokens(prices, tokens, write_5m, write_1h):
    prices = ur.PriceTable.tier(prices, ur.prompt_tokens(tokens, write_5m, write_1h))
    return (tokens["input"] * prices["input"] + tokens["output"] * prices["output"]
            + write_5m * prices["cache_write_5m"] + write_1h * prices["cache_write_1h"]
            + tokens["cache_read"] * prices["cache_read"]) / 1_000_000.0


def opus_tokens(table, prices, tokens, write_5m, write_1h):
    """Opus-equivalent tokens, weighed as usage_report.Record.price weighs them."""
    prices = ur.PriceTable.tier(prices, ur.prompt_tokens(tokens, write_5m, write_1h))
    return (tokens["input"] * table.weight("input", prices)
            + tokens["output"] * table.weight("output", prices)
            + write_5m * table.weight("cache_write_5m", prices)
            + write_1h * table.weight("cache_write_1h", prices)
            + tokens["cache_read"] * table.weight("cache_read", prices))


def _is_text_turn(obj):
    content = (obj.get("message") or {}).get("content")
    if isinstance(content, str):
        return True
    return (isinstance(content, list) and bool(content) and isinstance(content[0], dict)
            and content[0].get("type") == "text")


def iter_records(path):
    """Stream one transcript: ('turn', timestamp) for each user-text turn and
    ('usage', timestamp, model, key, tokens, write_5m, write_1h) per usage line."""
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if not isinstance(obj, dict):
                continue
            kind = obj.get("type")
            if kind == "user":
                if _is_text_turn(obj):
                    yield ("turn", ur.parse_timestamp(obj.get("timestamp")))
                continue
            if kind != "assistant":
                continue
            message = obj.get("message")
            usage = message.get("usage") if isinstance(message, dict) else None
            if not isinstance(usage, dict):
                continue
            tokens, write_5m, write_1h = ur.usage_tokens(usage)
            yield ("usage", ur.parse_timestamp(obj.get("timestamp")), message.get("model"),
                   ur.dedupe_key(message, obj), tokens, write_5m, write_1h)


def read_agent(paths, table):
    """Split one agent's transcript files into priced segments.

    `paths` is one file or several (the same agent id in several session
    directories). Records are deduped across all of them by (message.id,
    requestId), the most output kept; text-turn boundaries are merged in time
    order, a boundary repeated in two files counted once."""
    if isinstance(paths, (str, Path)):
        paths = [paths]
    stamps, kept, keyless = set(), {}, []
    for path in paths:
        for event in iter_records(path):
            if event[0] == "turn":
                if event[1] is not None:
                    stamps.add(event[1])
                continue
            _, at, model, key, tokens, write_5m, write_1h = event
            record = (at, model, tokens, write_5m, write_1h)
            if key is None:
                keyless.append(record)
            elif key not in kept or tokens["output"] > kept[key][2]["output"]:
                kept[key] = record
    bounds = sorted(stamps)
    records = list(kept.values()) + keyless
    segments = [Segment(b) for b in bounds] or [Segment(None)]
    non_claude, synthetic = {}, 0
    for at, model, tokens, write_5m, write_1h in records:
        total = sum(tokens.values())
        if not total:
            synthetic += 1
            continue
        index = 0
        for j, bound in enumerate(bounds):
            if bound is not None and at is not None and at >= bound:
                index = j
        segment = segments[index]
        key = table.canonical(model)
        if key is None and not is_claude(model) and model not in (None, "<synthetic>"):
            non_claude[model] = non_claude.get(model, 0) + total
            continue
        if key is None:
            name = model or ur.NO_MODEL
            segment.unknown[name] = segment.unknown.get(name, 0) + total
        else:
            usd = price_tokens(table.models[key], tokens, write_5m, write_1h)
            segment.usd += usd
            segment.opus_eq += opus_tokens(table, table.models[key], tokens, write_5m, write_1h)
            segment.models[key] = segment.models.get(key, 0.0) + usd
        segment.tokens += total
        if at is not None and (segment.end is None or at > segment.end):
            segment.end = at
    if segments[0].start is None:
        stamps = [r[0] for r in records if r[0] is not None]
        segments[0].start = min(stamps) if stamps else None
        if segments[0].end is None:
            segments[0].end = segments[0].start
    return AgentRead(segments, non_claude, synthetic)


# --------------------------------------------------------------------------
# the reading


def _key(at):
    return (at is None, at)


def infer_phases(segments, item_type):
    has_plan = any(s.role == "planner" for s in segments)
    impl = [s.start for s in segments if s.role == "implementer" and s.start is not None]
    impl_start = min(impl) if impl else None
    for s in segments:
        if has_plan and impl_start is not None:
            s.phase = "plan" if (s.start is not None and s.start < impl_start) else "build"
        else:
            s.phase = "plan" if (has_plan or item_type == "spike") else "build"


def timed_phases(segments, budgets):
    starts = {}
    for budget in budgets:
        if budget["phase"] not in starts or budget["at"] < starts[budget["phase"]]:
            starts[budget["phase"]] = budget["at"]
    opened = sorted(starts.items(), key=lambda kv: kv[1])
    for s in segments:
        s.phase = UNBUDGETED
        for phase, at in opened:
            if s.start is not None and s.start >= at:
                s.phase = phase


def review_series(segments, attr="usd", digits=2):
    """The cumulative figure (`usd` weight, or `opus_eq` tokens) after each
    review round, the phase's own segments in time order."""
    reviews, fresh = [], True
    for s in segments:
        if s.role in PRODUCERS:
            fresh = True
        elif s.role == "reviewer":
            if fresh or not reviews:
                reviews.append([s.start, s.end])
                fresh = False
            elif s.end is not None and (reviews[-1][1] is None or s.end > reviews[-1][1]):
                reviews[-1][1] = s.end
    out = []
    for _, end in reviews:
        out.append(round(sum(getattr(y, attr) for y in segments
                             if y.start is not None and end is not None and y.start <= end),
                         digits))
    return [int(v) for v in out] if digits == 0 else out


def mode_placement(segments, item, owner):
    """Phases by mode target: lines, placed by agent id. Each segment goes where
    its owner (the recorded id itself, or the recorded ancestor a nested agent
    was placed under) has its first agent: line: the last mode line above it."""
    for s in segments:
        lines = item.lines_of(owner[s.id])
        mode = item.mode_above(lines[0])
        if mode is None:
            s.phase, s.pair = UNBUDGETED, None
        else:
            s.phase, s.pair = mode["phase"], mode["index"]


def _unknown_note(segments):
    unknown = {}
    for s in segments:
        for model, count in s.unknown.items():
            unknown[model] = unknown.get(model, 0) + count
    if not unknown:
        return None
    return ("unknown model with tokens: %s (never weighed as another model)"
            % ", ".join("%s %d" % kv for kv in sorted(unknown.items())))


def _empty_phase():
    return dict(usd=0.0, opus_equivalent_tokens=0, segments=0, cumulative_after_review=[],
                cumulative_opus_equivalent_after_review=[], models={}, reading="read",
                unread=[], lost_transcripts=[])


def read_item(item, index, table):
    """The whole reading of one item as plain data (the `--json` shape)."""
    order, line_count, line_role = item.ids_in_order()
    flags = []
    segments, missing, non_claude, synthetic = [], [], {}, 0
    placed = set(order)
    owner = {}
    for aid in order:
        role = line_role[aid] or role_of(index.meta.get(aid, {}).get("description") or "") \
            or "unknown"
        read = index.read(aid, table)
        if read is None:
            missing.append(aid)
            continue
        if len(read.segments) > line_count[aid]:
            flags.append(dict(flag="unrecorded", id=aid,
                              count=len(read.segments) - line_count[aid],
                              note="rounds with no agent: line of their own (counted)"))
        elif len(read.segments) < line_count[aid]:
            flags.append(dict(flag="lost", id=aid,
                              count=line_count[aid] - len(read.segments),
                              note="agent: lines with no transcript segment of their own"))
        owner[aid] = aid
        members = [(aid, role, read)]
        for child in index.descendants(aid):
            if child in placed:
                continue
            placed.add(child)
            owner[child] = aid
            child_read = index.read(child, table)
            if child_read is not None:
                members.append((child, "nested", child_read))
        for member, member_role, member_read in members:
            for model, count in member_read.non_claude.items():
                non_claude[model] = non_claude.get(model, 0) + count
            synthetic += member_read.synthetic
            for segment in member_read.segments:
                segment.id, segment.role = member, member_role
                segments.append(segment)
    segments.sort(key=lambda s: _key(s.start))

    if item.modes:
        mode_placement(segments, item, owner)
        phase_source = "target"
        unopened_note = ("agent ids whose first agent: line is above every mode target: "
                         "line (counted in their own phase)")
    elif item.budgets:
        timed_phases(segments, item.budgets)
        phase_source = "budget"
        unopened_note = ("segments that started before the first budget: line "
                         "(counted in their own phase)")
    else:
        infer_phases(segments, item.type)
        phase_source = "inferred"
        unopened_note = None
        flags.append(dict(flag="phases inferred",
                          note="no mode target: line and no timestamped budget: line; "
                               "phases split at the first implementer segment"))
    for number, why in item.ignored:
        flags.append(dict(flag="ignored line", line=number, note=why))
    if non_claude:
        flags.append(dict(flag="non-Claude", models=non_claude,
                          note="tokens left out of the figures"))

    names = [p for p in (UNBUDGETED,) + PHASES if any(s.phase == p for s in segments)]
    for mark in (item.modes or item.budgets):
        if mark["phase"] not in names:
            names.append(mark["phase"])
    phases, raw = {}, {}
    for name in names:
        mine = [s for s in segments if s.phase == name]
        models = {}
        for s in mine:
            for model, usd in s.models.items():
                models[model] = models.get(model, 0.0) + usd
        phase = _empty_phase()
        phase.update(usd=round(sum(s.usd for s in mine), 2),
                     opus_equivalent_tokens=round(sum(s.opus_eq for s in mine)),
                     segments=len(mine),
                     cumulative_after_review=review_series(mine),
                     cumulative_opus_equivalent_after_review=review_series(mine, "opus_eq", 0),
                     models={k: round(v, 4) for k, v in sorted(models.items())})
        note = _unknown_note(mine)
        if note:
            phase["reading"] = "unread"
            phase["unread"].append(note)
        phases[name] = phase
        raw[name] = sum(s.usd for s in mine)

    pairs = []
    for mode in item.modes:
        mine = [s for s in segments if s.pair == mode["index"]]
        pair = dict(line=mode["line"], mode=mode["mode"], ref=mode["ref"],
                    phase=mode["phase"], usd=round(sum(s.usd for s in mine), 2),
                    opus_equivalent_tokens=round(sum(s.opus_eq for s in mine)),
                    segments=len(mine), reading="read", unread=[])
        note = _unknown_note(mine)
        if note:
            pair["reading"] = "unread"
            pair["unread"].append(note)
        pairs.append(pair)
        # An older record may hold a plan line with an implementer under it and
        # no full or review line: its build work counts in plan, so say so.
        ids = sorted({s.id for s in mine if s.role == "implementer"})
        if mode["phase"] == "plan" and ids:
            flags.append(dict(flag="implementer in a plan pair", pair_line=mode["line"],
                              ids=ids, note="an implementer placed under a plan target: line "
                                            "(no full or review line above it); its spend "
                                            "counts in plan"))

    # Lost transcripts: the id's phase and pair by the same rule; read through a
    # later cost: line of the same phase on an older record, or unread.
    for aid in missing:
        lines = item.lines_of(aid)
        phase_name = item.phase_at_line(lines[0])
        mode = item.mode_above(lines[0]) if item.modes else None
        if phase_name is None:
            # Above every mode line (or every budget: line) it is unopened, as a
            # segment is placed; on an old record with neither, the inferred build.
            phase_name = UNBUDGETED if (item.modes or item.budgets) else (
                "build" if "build" in phases else (names[0] if names else "build"))
        costs = [c for c in item.costs if c["phase"] == phase_name]
        last = costs[-1] if costs else None
        phase = phases.setdefault(phase_name, _empty_phase())
        pair = pairs[mode["index"]] if mode is not None else None
        if last is not None and last["spent"] is not None and last["line"] > lines[-1]:
            phase["lost_transcripts"].append(aid)
            phase["covered_by_cost"] = dict(at=last["at"].isoformat(), spent=last["spent"])
            why = ("no transcript for %s; its share is known only through the phase's "
                   "cost: line at %s" % (aid, last["at"].isoformat()))
        else:
            why = "no transcript for %s%s" % (
                aid, ", and no cost: line of this phase after its agent: line"
                if item.costs else "")
            phase["reading"] = "unread"
            phase["unread"].append(why)
        if pair is not None:
            pair["reading"] = "unread"
            pair["unread"].append(why)
    for name, phase in phases.items():
        cover = phase.get("covered_by_cost")
        if cover and phase["reading"] == "read":
            at = ur.parse_timestamp(cover["at"])
            after = sum(s.usd for s in segments
                        if s.phase == name and s.start is not None and s.start > at)
            raw[name] = cover["spent"] + after
            phase["usd"] = round(raw[name], 2)
            # The cost: line holds a weight only, so this phase has no token
            # figure, and its per-review series would leave out the lost agent.
            phase["opus_equivalent_tokens"] = None
            phase["cumulative_after_review"] = []
            phase["cumulative_opus_equivalent_after_review"] = []
            phase["series_note"] = ("no per-review series: part of this phase is known only "
                                    "from the cost: line at %s" % cover["at"])
            flags.append(dict(flag="lost transcript", ids=phase["lost_transcripts"],
                              phase=name, note="read through the cost: line at %s"
                              % cover["at"]))
    for pair in pairs:
        if pair["reading"] == "unread":
            pair["usd"] = pair["opus_equivalent_tokens"] = None
    if unopened_note and UNBUDGETED in phases:
        flags.append(dict(flag="unbudgeted", note=unopened_note))

    unread = any(p["reading"] == "unread" for p in phases.values())
    tokens = [p["opus_equivalent_tokens"] for p in phases.values()]
    return dict(
        item=item.name, type=item.type or None,
        prices=dict(version=table.version, retrieved=table.retrieved),
        phase_source=phase_source,
        ids=len(order), ids_joined=len(order) - len(missing), missing=missing,
        reading="unread" if unread else "read",
        usd=None if unread else round(sum(raw.get(n, 0.0) for n in phases), 2),
        opus_equivalent_tokens=None if unread or None in tokens else sum(tokens),
        phases=phases, pairs=pairs, flags=flags, synthetic_skipped=synthetic,
        segments=[dict(id=s.id, role=s.role, phase=s.phase, pair=s.pair,
                       start=s.start.isoformat() if s.start else None,
                       usd=round(s.usd, 4)) for s in segments])


# --------------------------------------------------------------------------
# the week


def sensor_week(config):
    """(used %, resets_at, reading time) from the newest status-line sensor
    record, or None."""
    best = None
    for path in glob.glob(str(Path(config) / "statusline" / "sensor" / "*.json")):
        try:
            with open(path, encoding="utf-8") as handle:
                record = json.load(handle)
            limits = record.get("rate_limits") or {}
            week = limits.get("seven_day") or {}
            used, resets = float(week["used_percentage"]), float(week["resets_at"])
            at = float(limits.get("at") or os.path.getmtime(path))
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            continue
        if best is None or at > best[0]:
            best = (at, used, resets)
    if best is None:
        return None
    utc = ur.timezone.utc
    return (best[1], ur.datetime.fromtimestamp(best[2], utc),
            ur.datetime.fromtimestamp(best[0], utc))


def week_spend(root, start, end, table):
    """(Claude list-price spend of every record under `root` with start <= time
    < end, {unknown Claude model: tokens}). Non-Claude models are left out; a
    Claude model the table does not know is counted in the second value,
    deduped per response the same way as the priced records."""
    best = {}
    keyless = 0.0
    unknown = {}
    unknown_best = {}
    floor = start.timestamp()
    for path in glob.glob(str(Path(root) / "**" / "*.jsonl"), recursive=True):
        try:
            if os.path.getmtime(path) < floor:
                continue
        except OSError:
            continue
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if '"usage"' not in line:
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                message = obj.get("message") if isinstance(obj, dict) else None
                usage = message.get("usage") if isinstance(message, dict) else None
                if not isinstance(usage, dict):
                    continue
                at = ur.parse_timestamp(obj.get("timestamp"))
                if at is None or at < start or at >= end:
                    continue
                tokens, write_5m, write_1h = ur.usage_tokens(usage)
                model = message.get("model")
                key = table.canonical(model)
                if key is None:
                    total = sum(tokens.values())
                    if not (total and is_claude(model)):
                        continue
                    ident = ur.dedupe_key(message, obj)
                    if ident is None:
                        unknown[model] = unknown.get(model, 0) + total
                    elif (ident not in unknown_best
                          or tokens["output"] > unknown_best[ident][0]):
                        unknown_best[ident] = (tokens["output"], model, total)
                    continue
                usd = price_tokens(table.models[key], tokens, write_5m, write_1h)
                ident = ur.dedupe_key(message, obj)
                if ident is None:
                    keyless += usd
                elif ident not in best or tokens["output"] > best[ident][0]:
                    best[ident] = (tokens["output"], usd)
    for _, model, total in unknown_best.values():
        unknown[model] = unknown.get(model, 0) + total
    return keyless + sum(v[1] for v in best.values()), unknown


def week_rate(args, table, root, now=None):
    """dict(per_percent, basis) or dict(per_percent=None, why)."""
    now = now or ur.datetime.now(ur.timezone.utc)
    if args.per_percent:
        return dict(per_percent=float(args.per_percent), basis="given (--per-percent)")
    if args.no_week:
        return dict(per_percent=None, why="not asked (--no-week)")
    if (args.week_used is None) != (not args.week_resets_at):
        return dict(per_percent=None, why="--week-used and --week-resets-at go together; "
                                          "give both")
    if args.week_used is not None:
        used = float(args.week_used)
        resets = ur.parse_timestamp(args.week_resets_at)
        if resets is None:
            try:
                resets = ur.datetime.fromtimestamp(float(args.week_resets_at), ur.timezone.utc)
            except ValueError:
                return dict(per_percent=None, why="--week-resets-at not understood")
        read_at, source = now, "given"
    else:
        reading = sensor_week(ur.config_dir())
        if reading is None:
            return dict(per_percent=None, why="no weekly reading (no status-line sensor "
                                              "record; pass --week-used and --week-resets-at)")
        used, resets, read_at = reading
        source = "sensor record"
    if resets <= now:
        return dict(per_percent=None, why="the weekly reading is stale: its window reset at "
                                          "%s" % resets.isoformat())
    if used < MIN_WEEK_PERCENT:
        return dict(per_percent=None, why="only %g%% of the week used; under %d%% the rate "
                                          "is too coarse to read" % (used, MIN_WEEK_PERCENT))
    start = resets - WEEK
    end = min(resets, read_at)
    spend, unknown = week_spend(root, start, end, table)
    # A Claude model the price table does not know is skipped from the rate,
    # never fatal: the rate measures the known models, and the skipped ones
    # are named on the week line (`unpriced:`).
    if spend <= 0:
        return dict(per_percent=None, unpriced=unknown,
                    why="no local Claude spend since %s%s"
                    % (start.isoformat(), unpriced_note(unknown)))
    return dict(per_percent=spend / used, week_usd=round(spend, 2), unpriced=unknown,
                basis="local Claude spend from %s to %s over %g%% used (%s)%s"
                % (start.isoformat(), end.isoformat(), used, source,
                   unpriced_note(unknown)))


def unpriced_note(unknown):
    """The week line's flag for Claude models skipped from the rate, or ''."""
    if not unknown:
        return ""
    return ("; unpriced: %s, skipped from the rate, which reads low by their share "
            "(add them to prices.json)"
            % ", ".join("%s (%s tok)" % (model, ur._fmt_tokens(count))
                        for model, count in sorted(unknown.items())))


# --------------------------------------------------------------------------
# CLI


def _amount(usd, opus, rate):
    """A figure in weekly quota points, or in Opus-equivalent tokens with no rate."""
    if rate:
        return "%.2f weekly pts" % (usd / rate)
    if opus is None:
        return "no opus-eq figure"
    return "%s opus-eq tokens" % ur._fmt_tokens(opus)


def _series(phase, rate):
    if rate:
        return ", ".join("%.2f" % (v / rate) for v in phase["cumulative_after_review"])
    return ", ".join(ur._fmt_tokens(v)
                     for v in phase["cumulative_opus_equivalent_after_review"])


def add_week(data, week):
    """Each phase's, pair's and the item's share of the week, from the rate."""
    rate = week.get("per_percent")
    data["week"] = week
    for part in list(data["phases"].values()) + data["pairs"]:
        part["share_of_week_percent"] = (round(part["usd"] / rate, 3)
                                         if rate and part["reading"] == "read" and
                                         part["usd"] is not None else None)
    data["share_of_week_percent"] = (round(data["usd"] / rate, 3)
                                     if rate and data["usd"] is not None else None)
    return data


SOURCES = {"target": "by mode target: lines, placed by agent id",
           "budget": "by budget: line times (an older record)",
           "inferred": "inferred (flagged)"}


def render(data, week):
    rate = week.get("per_percent")
    lines = ["item: %s (type %s)" % (data["item"], data["type"] or "none"),
             "weights: prices.json v%s, retrieved %s (relative weights, not a bill)"
             % (data["prices"]["version"], data["prices"]["retrieved"]),
             "ids: %d on agent: lines, %d with a transcript" % (data["ids"], data["ids_joined"]),
             "phases: %s" % SOURCES.get(data["phase_source"], data["phase_source"])]
    for name, phase in data["phases"].items():
        shown = SHOWN.get(name, name)
        if phase["reading"] == "unread":
            lines.append("%-10s unread — %s" % (shown, "; ".join(phase["unread"])))
        elif phase.get("series_note"):
            lines.append("%-10s %s; %s" % (shown, _amount(phase["usd"],
                                                          phase["opus_equivalent_tokens"],
                                                          rate), phase["series_note"]))
        else:
            series = _series(phase, rate)
            lines.append("%-10s %s; %d review(s)%s" % (
                shown, _amount(phase["usd"], phase["opus_equivalent_tokens"], rate),
                len(phase["cumulative_after_review"]),
                (", cumulative after each: " + series) if series else ""))
        for number, pair in enumerate(data["pairs"], 1):
            if pair["phase"] != name:
                continue
            head = "  pair %d (line %d: %s %s)" % (number, pair["line"], pair["mode"],
                                                  pair["ref"])
            if pair["reading"] == "unread":
                lines.append("%s unread — %s" % (head, "; ".join(pair["unread"])))
            else:
                lines.append("%s %s" % (head, _amount(pair["usd"],
                                                      pair["opus_equivalent_tokens"], rate)))
    if data["reading"] == "unread":
        lines.append("%-10s unread (a phase has no reading)" % "total")
    else:
        lines.append("%-10s %s" % ("total", _amount(data["usd"],
                                                    data["opus_equivalent_tokens"], rate)))
    if rate:
        lines.append("week: weekly pts at the measured rate — %s" % week["basis"])
    else:
        lines.append("week: no weekly points, figures in Opus-equivalent tokens — %s"
                     % week.get("why", "no rate"))
    for flag in data["flags"]:
        detail = flag.get("id") or ", ".join(flag.get("ids") or []) or ""
        if flag.get("count"):
            detail += " %d" % flag["count"]
        if flag.get("models"):
            detail += " " + ", ".join("%s %d tokens" % kv for kv in flag["models"].items())
        if flag.get("line"):
            detail += " line %d" % flag["line"]
        name = SHOWN.get(flag["flag"], flag["flag"])
        if flag.get("pair_line"):
            name += " (line %d)" % flag["pair_line"]
        lines.append("flag: %s%s — %s" % (name,
                                          (" " + detail.strip()) if detail.strip() else "",
                                          flag["note"]))
    return "\n".join(lines)


def add_arguments(parser):
    parser.add_argument("item_file", help="the work-item file whose agent: lines to read")
    parser.add_argument("--per-percent", type=float, default=None, metavar="WEIGHT",
                        help="the prices.json weight per 1%% of the week (skips the "
                             "measurement)")
    parser.add_argument("--week-used", type=float, default=None, metavar="PERCENT",
                        help="the weekly window's used_percentage")
    parser.add_argument("--week-resets-at", default=None, metavar="WHEN",
                        help="the weekly window's resets_at (ISO time or epoch seconds)")
    parser.add_argument("--no-week", action="store_true",
                        help="show Opus-equivalent tokens; do not measure the week's rate")


def run(args, table):
    path = Path(args.item_file)
    if not path.is_file():
        print("usage_report: no item file %s" % path, file=sys.stderr)
        return 1
    root = ur.projects_dir(getattr(args, "projects_dir", None))
    item = ItemRecord.load(path)
    data = read_item(item, TranscriptIndex(root), table)
    week = week_rate(args, table, root)
    add_week(data, week)
    if getattr(args, "json", False):
        json.dump(data, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        print(render(data, week))
    return 0


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(
        prog="item_spend.py", description="One work item's share of the weekly quota per "
                                          "phase, by the agent ids on its agent: lines.")
    add_arguments(parser)
    parser.add_argument("--projects-dir", default=None)
    parser.add_argument("--prices", default=None)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        table = ur.PriceTable.load(args.prices)
    except (OSError, ValueError) as exc:
        print("usage_report: cannot read price table: %s" % exc, file=sys.stderr)
        return 3
    return run(args, table)


if __name__ == "__main__":
    sys.exit(main())
