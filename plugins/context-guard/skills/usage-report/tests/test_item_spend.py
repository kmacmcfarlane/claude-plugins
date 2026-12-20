"""Tests for item_spend, one item's share of the weekly quota (`usage_report.py item`).

Synthetic fixtures are written under a temp projects dir. The reproduction
fixtures under fixtures/f65b/ are four items of the claude-plugins store
(09f1, 6394, 0426, caef) with their agents' transcripts cut down to
timestamps, message ids and usage blocks (one line per API response, user-text
turns kept as bare markers, no content). Their expected figures are the plan
series f65b's evidence table (evidence/item-costs.md, regenerated for serial
05 by evidence/item_cost.py), priced at the shipped prices.json, which carries
the same rates as the series' prices_cited.json except one: Sonnet 5.5's cache
read, corrected to the pricing page's $0.10 per 1M tokens (fetched 2026-12-20),
which moves caef's figures (its Sonnet 5.5 segments) by 0.02-0.03.
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "scripts"
FIXTURES = HERE / "fixtures" / "f65b"
sys.path.insert(0, str(SCRIPTS))

spec = importlib.util.spec_from_file_location("item_spend", SCRIPTS / "item_spend.py")
item_spend = importlib.util.module_from_spec(spec)
spec.loader.exec_module(item_spend)
ur = item_spend.ur

TEST_PRICES = {
    "version": "test", "retrieved": "2026-10-05",
    "normalization_base": "claude-opus-5", "default_model": "claude-sonnet-5",
    "aliases": {},
    "models": {
        # $1 per 1,000 output tokens keeps the arithmetic readable.
        "claude-opus-5": {"input": 5.0, "output": 1000.0, "cache_write_5m": 6.25,
                          "cache_write_1h": 10.0, "cache_read": 0.5},
        "claude-sonnet-5": {"input": 2.0, "output": 500.0, "cache_write_5m": 2.5,
                            "cache_write_1h": 4.0, "cache_read": 0.2},
    },
}

ID_A = "a" + "1" * 16
ID_B = "a" + "2" * 16
ID_C = "a" + "3" * 16
ID_CHILD = "a" + "4" * 16
ID_NAMED = "afix-the-thing-" + "5" * 16
ID_GONE = "a" + "6" * 16


def turn(ts):
    return json.dumps({"type": "user", "timestamp": ts,
                       "message": {"role": "user", "content": "brief"}})


def tool_result(ts):
    return json.dumps({"type": "user", "timestamp": ts,
                       "message": {"role": "user",
                                   "content": [{"type": "tool_result", "content": "ok"}]}})


_counter = [0]


def usage(ts, output, model="claude-opus-5", message_id=None, **extra):
    """An assistant line whose spend is `output` / 1000 dollars at opus test rates."""
    if message_id is None:
        _counter[0] += 1
        message_id = "msg_%d" % _counter[0]
    tokens = {"input_tokens": 0, "output_tokens": output,
              "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
    tokens.update(extra)
    return json.dumps({"type": "assistant", "timestamp": ts, "requestId": "req_" + message_id,
                       "message": {"id": message_id, "model": model, "usage": tokens}})


class World:
    def __init__(self, tmp):
        self.root = Path(tmp) / "projects"
        self.sub = self.root / "-proj" / "sess" / "subagents"
        self.sub.mkdir(parents=True)
        self.tmp = Path(tmp)

    def agent(self, aid, lines, meta=None):
        (self.sub / ("agent-%s.jsonl" % aid)).write_text("\n".join(lines) + "\n")
        (self.sub / ("agent-%s.meta.json" % aid)).write_text(json.dumps(meta or {}))

    def item(self, body, item_type="feature"):
        path = self.tmp / "item.md"
        path.write_text("---\nid: x\ntype: %s\n---\n\n%s\n" % (item_type, body))
        return path

    def read(self, body, item_type="feature", table=None):
        item = item_spend.ItemRecord.load(self.item(body, item_type))
        return item_spend.read_item(item, item_spend.TranscriptIndex(self.root),
                                    table or ur.PriceTable(TEST_PRICES))


class ReproductionTests(unittest.TestCase):
    """The prototype's per-item results, through the shipped reader."""

    EXPECTED = {
        # tag: (phase, total, cumulative after each review, unrecorded rounds, nested segs)
        "09f1": ("build", 4.19, [2.55, 3.78, 4.19], 0, 0),
        "6394": ("build", 6.37, [2.63, 4.52, 5.52, 6.37], 3, 0),
        "0426": ("build", 13.47, [5.58, 10.44, 13.47], 4, 1),
        # the evidence table's 29.93 [6.82, 12.39, 13.68, 15.71, 22.10], at
        # Sonnet 5.5's corrected cache read
        "caef": ("plan", 29.90, [6.80, 12.37, 13.66, 15.69, 22.07], 1, 2),
    }

    def test_evidence_items_reproduce(self):
        table = ur.PriceTable.load()
        index = item_spend.TranscriptIndex(FIXTURES / "projects")
        for tag, (phase, total, series, unrecorded, nested) in self.EXPECTED.items():
            with self.subTest(item=tag):
                item = item_spend.ItemRecord.load(FIXTURES / "items" / ("%s.md" % tag))
                data = item_spend.read_item(item, index, table)
                self.assertEqual(data["reading"], "read")
                self.assertEqual(data["usd"], total)
                self.assertEqual(list(data["phases"]), [phase])
                self.assertEqual(data["phases"][phase]["cumulative_after_review"], series)
                self.assertEqual(sum(f.get("count", 0) for f in data["flags"]
                                     if f["flag"] == "unrecorded"), unrecorded)
                self.assertEqual(sum(1 for s in data["segments"] if s["role"] == "nested"),
                                 nested)
                self.assertEqual(data["ids"], data["ids_joined"])


class IdShapeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.world = World(self.tmp.name)

    def test_every_agent_line_shape_counts(self):
        w = self.world
        w.agent(ID_A, [turn("2026-10-01T10:00:00Z"), usage("2026-10-01T10:01:00Z", 1000)])
        w.agent(ID_B, [turn("2026-10-01T11:00:00Z"), usage("2026-10-01T11:01:00Z", 2000)])
        w.agent(ID_C, [turn("2026-10-01T12:00:00Z"), usage("2026-10-01T12:01:00Z", 3000)],
                meta={"description": "plan reviewer for x"})
        w.agent(ID_NAMED, [turn("2026-10-01T13:00:00Z"),
                           usage("2026-10-01T13:01:00Z", 4000)])
        data = w.read("\n".join([
            "agent: implementer %s round 1" % ID_A,       # role first
            "agent: %s (plan reviewer r2)" % ID_B,        # id first, role after
            "agent: %s round 5 (resumed)" % ID_C,         # no role: meta description
            "agent: research-lane w1 %s, w2 %s round 1" % (ID_NAMED, ID_A),  # several ids
        ]))
        self.assertEqual(data["ids"], 4)
        self.assertEqual(data["usd"], 10.0)
        roles = {s["id"]: s["role"] for s in data["segments"]}
        self.assertEqual(roles[ID_A], "implementer")
        self.assertEqual(roles[ID_B], "reviewer")
        self.assertEqual(roles[ID_C], "reviewer")
        self.assertEqual(roles[ID_NAMED], "research")

    def test_record_lines_count_only_at_column_zero(self):
        w = self.world
        w.agent(ID_A, [turn("2026-10-01T10:00:00Z"), usage("2026-10-01T10:01:00Z", 1000)])
        w.agent(ID_B, [turn("2026-10-01T11:00:00Z"), usage("2026-10-01T11:01:00Z", 2000)])
        data = w.read("agent: implementer %s round 1\n  agent: reviewer %s round 1\n"
                      "  budget: 2026-10-01T09:00Z build $1 — quoted" % (ID_A, ID_B))
        self.assertEqual((data["ids"], data["usd"], data["phase_source"]), (1, 1.0, "inferred"))

    def test_role_comes_from_an_earlier_line_for_the_same_id(self):
        w = self.world
        w.agent(ID_A, [turn("2026-10-01T10:00:00Z"), usage("2026-10-01T10:01:00Z", 1000),
                       turn("2026-10-01T11:00:00Z"), usage("2026-10-01T11:01:00Z", 1000)])
        data = w.read("agent: reviewer %s round 1\nagent: %s round 2 (resumed)" % (ID_A, ID_A))
        self.assertEqual({s["role"] for s in data["segments"]}, {"reviewer"})

    def test_leading_role_word_wins_over_a_fable_note(self):
        self.assertEqual(item_spend.role_of("reviewer %s round 1 (fable)" % ID_A), "reviewer")
        self.assertEqual(item_spend.role_of("%s (fable second opinion)" % ID_A), "cross-check")


class SegmentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.world = World(self.tmp.name)

    def test_resumed_agent_splits_at_text_turns_and_surplus_is_counted(self):
        w = self.world
        w.agent(ID_A, [turn("2026-10-01T10:00:00Z"), usage("2026-10-01T10:01:00Z", 1000),
                       tool_result("2026-10-01T10:02:00Z"),
                       usage("2026-10-01T10:03:00Z", 1000),
                       turn("2026-10-01T11:00:00Z"), usage("2026-10-01T11:01:00Z", 2000),
                       turn("2026-10-01T12:00:00Z"), usage("2026-10-01T12:01:00Z", 4000)])
        data = w.read("agent: implementer %s round 1\nagent: implementer %s round 2"
                      % (ID_A, ID_A))
        self.assertEqual([s["usd"] for s in data["segments"]], [2.0, 2.0, 4.0])
        self.assertEqual(data["usd"], 8.0)
        flags = [f for f in data["flags"] if f["flag"] == "unrecorded"]
        self.assertEqual((flags[0]["id"], flags[0]["count"]), (ID_A, 1))

    def test_fewer_segments_than_lines_is_flagged_lost(self):
        w = self.world
        w.agent(ID_A, [turn("2026-10-01T10:00:00Z"), usage("2026-10-01T10:01:00Z", 1000)])
        data = w.read("\n".join("agent: implementer %s round %d" % (ID_A, n)
                                for n in (1, 2, 3)))
        flags = [f for f in data["flags"] if f["flag"] == "lost"]
        self.assertEqual(flags[0]["count"], 2)
        self.assertEqual(data["reading"], "read")

    def test_streamed_response_counts_once_at_its_largest_output(self):
        w = self.world
        w.agent(ID_A, [turn("2026-10-01T10:00:00Z"),
                       usage("2026-10-01T10:01:00Z", 10, message_id="m1"),
                       usage("2026-10-01T10:01:01Z", 3000, message_id="m1"),
                       usage("2026-10-01T10:01:02Z", 20, message_id="m1")])
        self.assertEqual(w.read("agent: implementer %s round 1" % ID_A)["usd"], 3.0)

    def test_zero_usage_synthetic_records_are_skipped(self):
        w = self.world
        w.agent(ID_A, [turn("2026-10-01T10:00:00Z"), usage("2026-10-01T10:01:00Z", 1000),
                       usage("2026-10-01T10:02:00Z", 0, model="<synthetic>")])
        data = w.read("agent: implementer %s round 1" % ID_A)
        self.assertEqual((data["reading"], data["usd"], data["synthetic_skipped"]),
                         ("read", 1.0, 1))

    def test_unknown_claude_model_with_tokens_is_no_reading(self):
        w = self.world
        w.agent(ID_A, [turn("2026-10-01T10:00:00Z"), usage("2026-10-01T10:01:00Z", 1000),
                       usage("2026-10-01T10:02:00Z", 1000, model="claude-opus-9")])
        data = w.read("agent: implementer %s round 1" % ID_A)
        self.assertEqual(data["reading"], "unread")
        self.assertIsNone(data["usd"])
        self.assertIn("claude-opus-9", data["phases"]["build"]["unread"][0])

    def test_non_claude_model_is_left_out_and_flagged(self):
        w = self.world
        w.agent(ID_A, [turn("2026-10-01T10:00:00Z"), usage("2026-10-01T10:01:00Z", 1000),
                       usage("2026-10-01T10:02:00Z", 5000, model="qwen3.8-27b")])
        data = w.read("agent: implementer %s round 1" % ID_A)
        self.assertEqual((data["reading"], data["usd"]), ("read", 1.0))
        flag = [f for f in data["flags"] if f["flag"] == "non-Claude"][0]
        self.assertEqual(flag["models"], {"qwen3.8-27b": 5000})

    def test_dated_model_id_prices_at_its_family(self):
        w = self.world
        w.agent(ID_A, [turn("2026-10-01T10:00:00Z"),
                       usage("2026-10-01T10:01:00Z", 1000, model="claude-sonnet-5-20260901")])
        self.assertEqual(w.read("agent: implementer %s round 1" % ID_A)["usd"], 0.5)


class SplitTranscriptTests(unittest.TestCase):
    """One id with transcripts in two session directories (a resume from a
    later session), as agent a363290b7595fc80f has."""

    def test_both_files_are_read_and_deduped(self):
        root = Path(self.tmp.name) / "projects"
        for session, lines in (
                ("s1", [turn("2026-10-01T10:00:00Z"),
                        usage("2026-10-01T10:01:00Z", 1000, message_id="m1"),
                        usage("2026-10-01T10:02:00Z", 2000, message_id="m2")]),
                ("s2", [turn("2026-10-01T10:00:00Z"),        # the copied brief
                        usage("2026-10-01T10:01:00Z", 1000, message_id="m1"),  # shared
                        turn("2026-10-01T12:00:00Z"),
                        usage("2026-10-01T12:01:00Z", 4000, message_id="m3")])):
            sub = root / "-proj" / session / "subagents"
            sub.mkdir(parents=True)
            (sub / ("agent-%s.jsonl" % ID_A)).write_text("\n".join(lines) + "\n")
        item = Path(self.tmp.name) / "item.md"
        item.write_text("---\ntype: bug\n---\nagent: implementer %s round 1\n"
                        "agent: implementer %s round 2\n" % (ID_A, ID_A))
        data = item_spend.read_item(item_spend.ItemRecord.load(item),
                                    item_spend.TranscriptIndex(root),
                                    ur.PriceTable(TEST_PRICES))
        self.assertEqual(data["usd"], 7.0)
        self.assertEqual([s["usd"] for s in data["segments"]], [3.0, 4.0])
        self.assertFalse([f for f in data["flags"] if f["flag"] in ("lost", "unrecorded")])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)


class PhaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.world = World(self.tmp.name)
        w = self.world
        # planner (plan), reviewer resumed across both phases, implementer (build)
        w.agent(ID_A, [turn("2026-10-01T10:00:00Z"), usage("2026-10-01T10:05:00Z", 4000)],
                meta={"description": "planner"})
        w.agent(ID_B, [turn("2026-10-01T10:30:00Z"), usage("2026-10-01T10:31:00Z", 1000),
                       turn("2026-10-01T13:00:00Z"), usage("2026-10-01T13:01:00Z", 500)])
        w.agent(ID_C, [turn("2026-10-01T12:00:00Z"), usage("2026-10-01T12:30:00Z", 2000)])
        # a child the planner spawned, which started after the build opened
        w.agent(ID_CHILD, [turn("2026-10-01T12:10:00Z"), usage("2026-10-01T12:11:00Z", 300)],
                meta={"parentAgentId": ID_A})
        self.lines = ["agent: planner %s round 1" % ID_A,
                      "agent: reviewer %s round 1" % ID_B,
                      "agent: implementer %s round 1" % ID_C,
                      "agent: reviewer %s round 1" % ID_B]

    def test_phases_split_by_time_against_budget_lines(self):
        body = "\n".join([
            "budget: 2026-10-01T09:59Z plan $28 — default plan",
            self.lines[0], self.lines[1],
            "cost: 2026-10-01T10:40Z plan $5.00 of $28 after review 1 — must-fix 0 — prices v2",
            "budget: 2026-10-01T11:59Z build $22 — default feature",
            "budget: 2026-10-01T12:40Z build $30 — answer 9 (was $22)",
            self.lines[2], self.lines[3]])
        data = self.world.read(body)
        self.assertEqual(data["phase_source"], "budget")
        plan, build = data["phases"]["plan"], data["phases"]["build"]
        self.assertEqual(plan["usd"], 5.0)
        # the reviewer's second segment and the nested child land in the build
        self.assertEqual(build["usd"], 2.8)
        self.assertEqual(data["usd"], 7.8)               # phases sum to the item
        # a budget: line is never read as an amount
        for phase in (plan, build):
            self.assertFalse({"budget", "budget_source", "opened"} & set(phase))
        self.assertEqual(build["cumulative_after_review"], [2.8])

    def test_segments_before_every_budget_line_are_unbudgeted(self):
        body = "\n".join(self.lines[:2] + [
            "budget: 2026-10-01T11:59Z build $22 — default feature"] + self.lines[2:])
        data = self.world.read(body)
        self.assertEqual(data["phases"]["unbudgeted"]["usd"], 5.0)
        self.assertEqual(data["phases"]["build"]["usd"], 2.8)
        self.assertTrue(any(f["flag"] == "unbudgeted" for f in data["flags"]))

    def test_no_budget_line_infers_phases_at_the_first_implementer(self):
        data = self.world.read("\n".join(self.lines))
        self.assertEqual(data["phase_source"], "inferred")
        self.assertEqual(data["phases"]["plan"]["usd"], 5.0)
        self.assertEqual(data["phases"]["build"]["usd"], 2.8)

    def test_budget_line_without_a_time_is_ignored_and_flagged(self):
        data = self.world.read("budget: build $22 — default feature\n" + "\n".join(self.lines))
        self.assertEqual(data["phase_source"], "inferred")
        self.assertTrue(any(f["flag"] == "ignored line" for f in data["flags"]))


class CleanupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.world = World(self.tmp.name)
        self.world.agent(ID_A, [turn("2026-10-01T10:00:00Z"),
                                usage("2026-10-01T10:01:00Z", 1000),
                                turn("2026-10-01T12:00:00Z"),
                                usage("2026-10-01T12:01:00Z", 2000)])

    def test_lost_transcript_reads_through_the_last_cost_line(self):
        body = "\n".join([
            "budget: 2026-10-01T09:00Z build $22 — default feature",
            "agent: reviewer %s round 1" % ID_GONE,
            "agent: implementer %s round 1" % ID_A,
            "cost: 2026-10-01T11:00Z build $9.50 of $22 after review 1 — must-fix 1 — prices v2",
            "agent: implementer %s round 2" % ID_A])
        data = self.world.read(body)
        build = data["phases"]["build"]
        self.assertEqual(build["reading"], "read")
        self.assertEqual(build["usd"], 11.5)            # $9.50 + the $2 round after it
        self.assertEqual(build["lost_transcripts"], [ID_GONE])
        self.assertTrue(any(f["flag"] == "lost transcript" for f in data["flags"]))

    def test_a_covered_phase_shows_no_review_series(self):
        body = "\n".join([
            "budget: 2026-10-01T09:00Z build $22 — default feature",
            "agent: reviewer %s round 1" % ID_GONE,
            "agent: implementer %s round 1" % ID_A,
            "cost: 2026-10-01T11:00Z build $9.50 of $22 after review 1 — must-fix 1 — prices v2",
            "agent: reviewer %s round 2" % ID_A])
        build = self.world.read(body)["phases"]["build"]
        self.assertEqual(build["cumulative_after_review"], [])
        self.assertIn("cost: line", build["series_note"])

    def test_lost_transcript_above_every_budget_line_is_unbudgeted(self):
        body = "\n".join([
            "agent: reviewer %s round 1" % ID_GONE,
            "budget: 2026-10-01T09:00Z build $22 — default feature",
            "agent: implementer %s round 1" % ID_A])
        data = self.world.read(body)
        self.assertEqual(data["phases"]["unbudgeted"]["reading"], "unread")
        self.assertEqual(data["phases"]["build"]["reading"], "read")

    def test_lost_transcript_after_the_last_cost_line_is_no_reading(self):
        body = "\n".join([
            "budget: 2026-10-01T09:00Z build $22 — default feature",
            "agent: implementer %s round 1" % ID_A,
            "cost: 2026-10-01T11:00Z build $9.50 of $22 after review 1 — must-fix 1 — prices v2",
            "agent: reviewer %s round 2" % ID_GONE])
        data = self.world.read(body)
        self.assertEqual(data["phases"]["build"]["reading"], "unread")
        self.assertIsNone(data["usd"])

    def test_lost_transcript_on_an_old_record_is_no_reading(self):
        data = self.world.read("agent: implementer %s round 1\nagent: reviewer %s round 1"
                               % (ID_A, ID_GONE))
        self.assertEqual(data["reading"], "unread")
        self.assertEqual(data["missing"], [ID_GONE])


class WeekTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.world = World(self.tmp.name)
        self.table = ur.PriceTable(TEST_PRICES)

    def args(self, **kw):
        base = dict(per_percent=None, no_week=False, week_used=None, week_resets_at=None)
        base.update(kw)
        return SimpleNamespace(**base)

    NOW = ur.parse_timestamp("2026-10-03T00:00:00Z")
    RESETS = "2026-10-05T00:00Z"

    def rate(self, **kw):
        return item_spend.week_rate(self.args(**kw), self.table, self.world.root, now=self.NOW)

    def test_rate_is_local_spend_since_the_window_opened_over_used_percent(self):
        w = self.world
        (w.root / "-proj" / "sess.jsonl").write_text("\n".join([
            usage("2026-09-20T10:00:00Z", 50000),            # before the window: ignored
            usage("2026-10-01T10:00:00Z", 30000),
            usage("2026-10-01T10:00:00Z", 30000, model="qwen3.8-27b"),  # not Claude
            usage("2026-10-04T10:00:00Z", 70000)]) + "\n")  # after the reading: ignored
        w.agent(ID_A, [turn("2026-10-02T10:00:00Z"), usage("2026-10-02T10:01:00Z", 10000)])
        week = self.rate(week_used=20, week_resets_at=self.RESETS)
        self.assertAlmostEqual(week["per_percent"], 2.0)   # $40 over 20%

    def test_no_local_spend_gives_no_rate(self):
        week = self.rate(week_used=20, week_resets_at=self.RESETS)
        self.assertIsNone(week["per_percent"])
        self.assertIn("no local Claude spend", week["why"])

    def test_a_stale_reading_gives_no_rate(self):
        week = self.rate(week_used=50, week_resets_at="2026-10-02T00:00Z")
        self.assertIsNone(week["per_percent"])
        self.assertIn("stale", week["why"])

    def test_unknown_claude_model_is_skipped_and_flagged_not_fatal(self):
        check_unpriced(item_spend)

    def test_only_unknown_models_in_the_window_gives_no_rate_and_names_them(self):
        (self.world.root / "-proj" / "sess.jsonl").write_text(
            usage("2026-10-01T11:00:00Z", 30000, model="claude-opus-9") + "\n")
        week = self.rate(week_used=20, week_resets_at=self.RESETS)
        self.assertIsNone(week["per_percent"])
        self.assertIn("no local Claude spend", week["why"])
        self.assertIn("unpriced: claude-opus-9 (30.0k tok)", week["why"])
        self.assertEqual(week["unpriced"], {"claude-opus-9": 30000})

    def test_every_known_model_leaves_no_flag(self):
        (self.world.root / "-proj" / "sess.jsonl").write_text(
            usage("2026-10-01T10:00:00Z", 30000) + "\n")
        week = self.rate(week_used=20, week_resets_at=self.RESETS)
        self.assertAlmostEqual(week["per_percent"], 1.5)
        self.assertEqual(week["unpriced"], {})
        self.assertNotIn("unpriced", week["basis"])

    def test_week_used_needs_resets_at(self):
        week = self.rate(week_used=20)
        self.assertIsNone(week["per_percent"])
        self.assertIn("give both", week["why"])

    def test_a_coarse_reading_gives_no_rate(self):
        week = self.rate(week_used=1, week_resets_at=self.RESETS)
        self.assertIsNone(week["per_percent"])
        self.assertIn("too coarse", week["why"])

    def test_given_rate_and_no_week(self):
        self.assertEqual(self.rate(per_percent=22)["per_percent"], 22.0)
        self.assertIsNone(self.rate(no_week=True)["per_percent"])


def check_unpriced(module):
    """A window with a Claude model the table does not know: the rate measures
    the known models, and the week line names the skipped one."""
    with tempfile.TemporaryDirectory() as tmp:
        world = World(tmp)
        (world.root / "-proj" / "sess.jsonl").write_text("\n".join([
            usage("2026-10-01T10:00:00Z", 30000),
            usage("2026-10-01T11:00:00Z", 30000, model="claude-opus-9")]) + "\n")
        args = SimpleNamespace(per_percent=None, no_week=False, week_used=20,
                               week_resets_at=WeekTests.RESETS)
        week = module.week_rate(args, ur.PriceTable(TEST_PRICES), world.root,
                                now=WeekTests.NOW)
        assert week["per_percent"] is not None, "unknown model failed the rate: %r" % week
        assert abs(week["per_percent"] - 1.5) < 1e-9, week   # 30 known weight over 20%
        assert week.get("unpriced") == {"claude-opus-9": 30000}, week
        data = {"item": "x", "type": "feature", "ids": 0, "ids_joined": 0,
                "phase_source": "target", "phases": {}, "pairs": [], "flags": [],
                "reading": "read", "usd": 0.0, "opus_equivalent_tokens": 0.0,
                "prices": {"version": "test", "retrieved": "2026-10-05"}}
        text = module.render(data, week)
        line = [x for x in text.splitlines() if x.startswith("week:")]
        assert line and "unpriced: claude-opus-9 (30.0k tok)" in line[0], text


# Each is a literal substitution in a copy of item_spend.py; check_unpriced
# must fail on every one.
def check_unpriced_dedupe(module):
    """One unknown-model response written on three lines (as transcripts write
    a response's content blocks) counts once, the line with the most output
    kept, as a priced response does."""
    with tempfile.TemporaryDirectory() as tmp:
        world = World(tmp)
        (world.root / "-proj" / "sess.jsonl").write_text("\n".join([
            usage("2026-10-01T10:00:00Z", 30000),
            usage("2026-10-01T11:00:00Z", 10, model="claude-opus-9", message_id="m9",
                  input_tokens=30000),
            usage("2026-10-01T11:00:01Z", 20, model="claude-opus-9", message_id="m9",
                  input_tokens=30000),
            usage("2026-10-01T11:00:02Z", 30, model="claude-opus-9", message_id="m9",
                  input_tokens=30000)]) + "\n")
        args = SimpleNamespace(per_percent=None, no_week=False, week_used=20,
                               week_resets_at=WeekTests.RESETS)
        week = module.week_rate(args, ur.PriceTable(TEST_PRICES), world.root,
                                now=WeekTests.NOW)
        assert week.get("unpriced") == {"claude-opus-9": 30030}, week
        assert "unpriced: claude-opus-9 (30.0k tok)" in week["basis"], week


UNPRICED_MUTANTS = {
    "an unknown model fails the rate": [
        ("    spend, unknown = week_spend(root, start, end, table)\n",
         "    spend, unknown = week_spend(root, start, end, table)\n"
         "    if unknown:\n"
         "        return dict(per_percent=None, why=\"unknown model\")\n")],
    "the unpriced flag dropped": [
        ('    if not unknown:\n        return ""\n', '    return ""\n')],
}

# The un-deduplicated sum: every line of an unknown model's response counted.
UNDEDUPED_MUTANT = [
    ("                    if ident is None:\n"
     "                        unknown[model] = unknown.get(model, 0) + total\n",
     "                    if True:\n"
     "                        unknown[model] = unknown.get(model, 0) + total\n")]


class UnpricedMutantTests(unittest.TestCase):
    """The skip-and-flag check fails on each mutant of it."""

    def test_each_mutant_fails_the_check(self):
        for name, substitutions in UNPRICED_MUTANTS.items():
            mutant = load_mutant(name, substitutions)
            with self.subTest(mutant=name):
                with self.assertRaises(AssertionError):
                    check_unpriced(mutant)

    def test_unknown_tokens_are_deduped_per_response(self):
        check_unpriced_dedupe(item_spend)

    def test_the_undeduped_sum_fails_the_dedupe_check(self):
        mutant = load_mutant("unknown tokens not deduped", UNDEDUPED_MUTANT)
        with self.assertRaises(AssertionError):
            check_unpriced_dedupe(mutant)


SHIPPED_PRICES = SCRIPTS / "prices.json"


class FixtureModelPriceTests(unittest.TestCase):
    """Every Claude model id in a fixture window has a price in the shipped table."""

    def test_every_fixture_model_has_a_price(self):
        table = ur.PriceTable.load(SHIPPED_PRICES, warn=lambda m: None)
        seen = set()
        for path in sorted(FIXTURES.rglob("*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                message = obj.get("message") if isinstance(obj, dict) else None
                model = message.get("model") if isinstance(message, dict) else None
                if model and item_spend.is_claude(model):
                    seen.add(model)
        self.assertTrue(seen)
        for model in sorted(seen):
            with self.subTest(model=model):
                self.assertIsNotNone(table.canonical(model), model)

    def test_a_window_of_this_weeks_models_measures_with_no_flag(self):
        # the models the 3afc F4 build found unpriced in its week's window, and
        # the others seen beside them
        table = ur.PriceTable.load(SHIPPED_PRICES, warn=lambda m: None)
        models = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-1",
                  "claude-fable-5-2", "claude-haiku-5-5", "claude-haiku-4-5-20251001")
        with tempfile.TemporaryDirectory() as tmp:
            world = World(tmp)
            (world.root / "-proj" / "sess.jsonl").write_text("\n".join(
                usage("2026-10-01T10:%02d:00Z" % i, 30000, model=m)
                for i, m in enumerate(models)) + "\n")
            args = SimpleNamespace(per_percent=None, no_week=False, week_used=20,
                                   week_resets_at=WeekTests.RESETS)
            week = item_spend.week_rate(args, table, world.root, now=WeekTests.NOW)
        self.assertEqual(week["unpriced"], {})
        self.assertIsNotNone(week["per_percent"])

    def test_haiku_5_5_is_weighed_at_its_prompt_length_tier(self):
        table = ur.PriceTable.load(SHIPPED_PRICES, warn=lambda m: None)
        prices = table.models["claude-haiku-5-5"]
        short = {"input": 100000, "output": 0, "cache_creation": 0, "cache_read": 0}
        long_ = {"input": 100001, "output": 0, "cache_creation": 0, "cache_read": 0}
        self.assertAlmostEqual(item_spend.price_tokens(prices, short, 0, 0), 0.01)
        self.assertAlmostEqual(item_spend.price_tokens(prices, long_, 0, 0),
                               100001 * 0.5 / 1e6)
        # cache reads and writes count toward the prompt's length
        mixed = {"input": 1, "output": 1000000, "cache_creation": 0, "cache_read": 100000}
        self.assertAlmostEqual(item_spend.price_tokens(prices, mixed, 0, 0),
                               (1 * 0.5 + 1000000 * 2.5 + 100000 * 0.05) / 1e6)
        self.assertAlmostEqual(item_spend.opus_tokens(table, prices, long_, 0, 0),
                               100001 * 0.5 / 5.0)


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.world = World(self.tmp.name)
        self.world.agent(ID_A, [turn("2026-10-01T10:00:00Z"),
                                usage("2026-10-01T10:01:00Z", 11000)])
        self.item = self.world.item("budget: 2026-10-01T09:00Z build $22 — default feature\n"
                                    "agent: implementer %s round 1" % ID_A)
        self.prices = Path(self.tmp.name) / "prices.json"
        self.prices.write_text(json.dumps(TEST_PRICES))

    def run_cli(self, *extra):
        return subprocess.run(
            [sys.executable, str(SCRIPTS / "usage_report.py"), "item", str(self.item),
             "--projects-dir", str(self.world.root), "--prices", str(self.prices)]
            + list(extra), capture_output=True, text=True, timeout=60)

    def test_item_json(self):
        out = self.run_cli("--json", "--per-percent", "22")
        self.assertEqual(out.returncode, 0, out.stderr)
        data = json.loads(out.stdout)
        self.assertEqual(data["usd"], 11.0)
        self.assertNotIn("budget", data["phases"]["build"])
        self.assertEqual(data["phases"]["build"]["share_of_week_percent"], 0.5)
        self.assertEqual(data["share_of_week_percent"], 0.5)
        self.assertEqual(data["pairs"], [])

    def test_item_text(self):
        out = self.run_cli("--per-percent", "22")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("build      0.50 weekly pts; 0 review(s)\n", out.stdout)
        self.assertIn("total      0.50 weekly pts\n", out.stdout)
        self.assertIn("week: weekly pts at the measured rate — given (--per-percent)",
                      out.stdout)
        self.assertNotIn("$", out.stdout)

    def test_item_without_week_reading_shows_opus_equivalent_tokens(self):
        out = self.run_cli("--no-week")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("total      11.0k opus-eq tokens\n", out.stdout)
        self.assertIn("week: no weekly points, figures in Opus-equivalent tokens", out.stdout)
        self.assertNotIn("$", out.stdout)

    def test_week_reading_with_no_local_spend_does_not_crash(self):
        # finding: per_percent 0.0 used to reach render() without a `why`
        out = subprocess.run(
            [sys.executable, str(SCRIPTS / "usage_report.py"), "item",
             str(FIXTURES / "items" / "09f1.md"), "--projects-dir",
             str(FIXTURES / "projects"), "--week-used", "20",
             "--week-resets-at", "2999-01-01T00:00Z"],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("figures in Opus-equivalent tokens — no local Claude spend", out.stdout)
        self.assertIn("total      3.1M opus-eq tokens\n", out.stdout)
        self.assertNotIn("$", out.stdout)

    def test_unknown_model_in_the_week_is_flagged_on_the_week_line(self):
        # the CLI reads the week against the real clock: a window open now
        now = ur.datetime.now(ur.timezone.utc).replace(microsecond=0)
        stamp = lambda d: (now + d).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
        (self.world.root / "-proj" / "sess.jsonl").write_text("\n".join([
            usage(stamp(-item_spend.timedelta(hours=2)), 30000),
            usage(stamp(-item_spend.timedelta(hours=1)), 30000, model="claude-opus-9")])
            + "\n")
        out = self.run_cli("--week-used", "20", "--week-resets-at",
                           stamp(item_spend.timedelta(days=3)))
        self.assertEqual(out.returncode, 0, out.stderr)
        week = [x for x in out.stdout.splitlines() if x.startswith("week:")]
        self.assertTrue(week[0].startswith("week: weekly pts at the measured rate"), week)
        self.assertIn("unpriced: claude-opus-9 (30.0k tok), skipped from the rate", week[0])
        self.assertNotIn("$", out.stdout)

    def test_missing_item_file(self):
        self.item = Path(self.tmp.name) / "nope.md"
        out = self.run_cli()
        self.assertEqual(out.returncode, 1)


# --------------------------------------------------------------------------
# Phases by mode target: lines, placed by agent id (3afc F4). Each fixture is a
# check that takes a module (the shipped item_spend, or a mutant of it) and
# raises AssertionError when its expectation fails. Every mutant below is a
# literal substitution in a copy of item_spend.py and must fail its fixtures.

ID_P = "a" + "7" * 16          # planner
ID_P2 = "a" + "8" * 16         # a re-plan's planner
ID_R1 = "a" + "9" * 16         # plan reviewer
ID_I = "a" + "b" * 16          # implementer
ID_R2 = "a" + "c" * 16         # build reviewer
ID_KID = "a" + "d" * 16        # the implementer's nested child
ID_LOST = "a" + "e" * 16       # a planner with no transcript

PLAN_LINE = "target: plan x-1234 /wt/.claude-sandbox/investigations/x-1234"
FULL_LINE = "target: full x-1234 /wt/.claude/worktrees/x-1234"
BRANCH_LINE = "target: branch worktree-x-1234 at .claude/worktrees/x-1234, base main (abc1234)"
AGENT_WT_LINE = "target: an agent worktree off main (abc1234); the usage-report files"


def expect(cond, message):
    if not cond:
        raise AssertionError(message)


def _seg(start, output):
    """One segment: a user-text turn, then one response of `output` tokens
    ($1 per 1000 at the opus test rate, and `output` Opus-equivalent tokens)."""
    return [turn("2026-10-01T%s:00Z" % start),
            usage("2026-10-01T%s:30Z" % start, output)]


def _agent(world, aid, starts, meta=None):
    lines = []
    for start, output in starts:
        lines += _seg(start, output)
    world.agent(aid, lines, meta)


def _read(mod, world, body):
    item = mod.ItemRecord.load(world.item(body))
    return mod.read_item(item, mod.TranscriptIndex(world.root), ur.PriceTable(TEST_PRICES))


def _standard(world):
    """P 10:00 $4, R1 10:30 $1 (plan); I 12:00 $2, R2 13:00 $0.50 (build)."""
    _agent(world, ID_P, [("10:00", 4000)])
    _agent(world, ID_R1, [("10:30", 1000)])
    _agent(world, ID_I, [("12:00", 2000)])
    _agent(world, ID_R2, [("13:00", 500)])


def _phase_usd(data):
    return {name: phase["usd"] for name, phase in data["phases"].items()}


def _where(data, aid):
    return {(s["phase"], s["pair"]) for s in data["segments"] if s["id"] == aid}


def check_1a(mod):
    """Legacy pairs where record order and time agree: the record-order split,
    equal to the budget: time split on the same segments."""
    with tempfile.TemporaryDirectory() as tmp:
        w = World(tmp)
        _standard(w)
        body = [PLAN_LINE, "budget: 2026-10-01T09:59Z plan $28 — default plan",
                "agent: planner %s round 1" % ID_P, "agent: reviewer %s round 1" % ID_R1,
                FULL_LINE, "budget: 2026-10-01T11:59Z build $22 — default feature",
                "agent: implementer %s round 1" % ID_I, "agent: reviewer %s round 1" % ID_R2]
        data = _read(mod, w, "\n".join(body))
        expect(data["phase_source"] == "target", "1a: phase source %r" % data["phase_source"])
        expect(_phase_usd(data) == {"plan": 5.0, "build": 2.5}, "1a: %r" % _phase_usd(data))
        expect([p["usd"] for p in data["pairs"]] == [5.0, 2.5], "1a: pairs %r" % data["pairs"])
        timed = _read(mod, w, "\n".join(line for line in body if not line.startswith("target:")))
        expect(timed["phase_source"] == "budget", "1a: timed source %r" % timed["phase_source"])
        expect(_phase_usd(timed) == _phase_usd(data),
               "1a: record order %r != time split %r" % (_phase_usd(data), _phase_usd(timed)))


def check_1b(mod):
    """As 1a, but the build's budget: time falls after the implementer's first
    segment: the record-order split still puts the implementer wholly in build."""
    with tempfile.TemporaryDirectory() as tmp:
        w = World(tmp)
        _standard(w)
        data = _read(mod, w, "\n".join([
            PLAN_LINE, "budget: 2026-10-01T09:59Z plan $28 — default plan",
            "agent: planner %s round 1" % ID_P, "agent: reviewer %s round 1" % ID_R1,
            FULL_LINE, "budget: 2026-10-01T12:15Z build $22 — default feature",
            "agent: implementer %s round 1" % ID_I, "agent: reviewer %s round 1" % ID_R2]))
        expect(_phase_usd(data) == {"plan": 5.0, "build": 2.5}, "1b: %r" % _phase_usd(data))
        expect(_where(data, ID_I) == {("build", 1)}, "1b: implementer %r" % _where(data, ID_I))


def check_2(mod):
    """Free-form target: lines only, with timestamped budget: lines: the time split."""
    with tempfile.TemporaryDirectory() as tmp:
        w = World(tmp)
        _standard(w)
        data = _read(mod, w, "\n".join([
            BRANCH_LINE, "budget: 2026-10-01T09:59Z plan $28 — default plan",
            "agent: planner %s round 1" % ID_P, "agent: reviewer %s round 1" % ID_R1,
            AGENT_WT_LINE, "budget: 2026-10-01T11:59Z build $22 — default feature",
            "agent: implementer %s round 1" % ID_I, "agent: reviewer %s round 1" % ID_R2]))
        expect(data["phase_source"] == "budget", "2: phase source %r" % data["phase_source"])
        expect(_phase_usd(data) == {"plan": 5.0, "build": 2.5}, "2: %r" % _phase_usd(data))
        expect(data["pairs"] == [], "2: pairs %r" % data["pairs"])


def check_3(mod):
    """A free-form target: line between two mode lines neither opens nor ends a
    phase: the agent lines after it stay in the first mode line's phase and pair."""
    with tempfile.TemporaryDirectory() as tmp:
        w = World(tmp)
        _standard(w)
        data = _read(mod, w, "\n".join([
            PLAN_LINE, "agent: planner %s round 1" % ID_P,
            BRANCH_LINE, "agent: reviewer %s round 1" % ID_R1,
            FULL_LINE, "agent: implementer %s round 1" % ID_I,
            "agent: reviewer %s round 1" % ID_R2]))
        expect(len(data["pairs"]) == 2, "3: pairs %r" % data["pairs"])
        expect(_where(data, ID_R1) == {("plan", 0)}, "3: reviewer %r" % _where(data, ID_R1))
        expect(_phase_usd(data) == {"plan": 5.0, "build": 2.5}, "3: %r" % _phase_usd(data))


def check_4(mod):
    """Free-form target: lines and no budget: line: the phases are inferred, flagged."""
    with tempfile.TemporaryDirectory() as tmp:
        w = World(tmp)
        _standard(w)
        data = _read(mod, w, "\n".join([
            AGENT_WT_LINE, "agent: planner %s round 1" % ID_P,
            "agent: reviewer %s round 1" % ID_R1, BRANCH_LINE,
            "agent: implementer %s round 1" % ID_I, "agent: reviewer %s round 1" % ID_R2]))
        expect(data["phase_source"] == "inferred", "4: phase source %r" % data["phase_source"])
        expect(any(f["flag"] == "phases inferred" for f in data["flags"]), "4: no flag")
        expect(_phase_usd(data) == {"plan": 5.0, "build": 2.5}, "4: %r" % _phase_usd(data))


def check_5(mod):
    """The implementer has more segments than agent: lines and a nested child
    that starts inside the plan window: every one of them goes to build, pair 2."""
    with tempfile.TemporaryDirectory() as tmp:
        w = World(tmp)
        _standard(w)
        _agent(w, ID_I, [("12:00", 2000), ("12:30", 1000), ("13:30", 1000)])
        _agent(w, ID_KID, [("10:40", 300)], meta={"parentAgentId": ID_I})
        data = _read(mod, w, "\n".join([
            PLAN_LINE, "agent: planner %s round 1" % ID_P, "agent: reviewer %s round 1" % ID_R1,
            FULL_LINE, "agent: implementer %s round 1" % ID_I,
            "agent: reviewer %s round 1" % ID_R2]))
        expect(_where(data, ID_I) == {("build", 1)}, "5: implementer %r" % _where(data, ID_I))
        expect(_where(data, ID_KID) == {("build", 1)}, "5: child %r" % _where(data, ID_KID))
        expect(_phase_usd(data) == {"plan": 5.0, "build": 4.8}, "5: %r" % _phase_usd(data))
        expect([p["usd"] for p in data["pairs"]] == [5.0, 4.8], "5: pairs %r" % data["pairs"])
        flags = [f for f in data["flags"] if f["flag"] == "unrecorded"]
        expect([(f["id"], f["count"]) for f in flags] == [(ID_I, 2)], "5: flags %r" % flags)


def _replan(w, planner_lines):
    return "\n".join([PLAN_LINE, "agent: planner %s round 1" % ID_P,
                      "agent: reviewer %s round 1" % ID_R1,
                      FULL_LINE, "agent: implementer %s round 1" % ID_I,
                      "agent: reviewer %s round 1" % ID_R2,
                      PLAN_LINE] + planner_lines)


def check_6(mod):
    """A re-plan's planner P2, with surplus segments all after the implementer's
    first: every P2 segment in plan and in pair 3."""
    with tempfile.TemporaryDirectory() as tmp:
        w = World(tmp)
        _standard(w)
        _agent(w, ID_P2, [("14:00", 3000), ("14:30", 1000)])
        data = _read(mod, w, _replan(w, ["agent: planner %s round 1" % ID_P2]))
        expect(_where(data, ID_P2) == {("plan", 2)}, "6: re-plan %r" % _where(data, ID_P2))
        expect(_phase_usd(data) == {"plan": 9.0, "build": 2.5}, "6: %r" % _phase_usd(data))
        expect([p["usd"] for p in data["pairs"]] == [5.0, 2.5, 4.0],
               "6: pairs %r" % data["pairs"])


def check_6b(mod):
    """As 6, but the re-plan resumes P1: its agent: lines sit under pair 1 and
    pair 3, and every P1 segment goes to pair 1, by its first agent: line."""
    with tempfile.TemporaryDirectory() as tmp:
        w = World(tmp)
        _standard(w)
        _agent(w, ID_P, [("10:00", 4000), ("14:00", 3000)])
        data = _read(mod, w, _replan(w, ["agent: planner %s round 2 (resumed)" % ID_P]))
        expect(_where(data, ID_P) == {("plan", 0)}, "6b: planner %r" % _where(data, ID_P))
        expect([p["usd"] for p in data["pairs"]] == [8.0, 2.5, 0.0],
               "6b: pairs %r" % data["pairs"])


def check_7(mod):
    """A lost planner on a mode-line record with no budget: line: plan is unread,
    naming it; build reads."""
    with tempfile.TemporaryDirectory() as tmp:
        w = World(tmp)
        _standard(w)
        data = _read(mod, w, "\n".join([
            PLAN_LINE, "agent: planner %s round 1" % ID_LOST,
            FULL_LINE, "agent: implementer %s round 1" % ID_I,
            "agent: reviewer %s round 1" % ID_R2]))
        plan, build = data["phases"].get("plan"), data["phases"]["build"]
        expect(plan is not None and plan["reading"] == "unread", "7: plan %r" % plan)
        expect(any(ID_LOST in why for why in plan["unread"]), "7: reason %r" % plan["unread"])
        expect(build["reading"] == "read" and build["unread"] == [], "7: build %r" % build)
        expect(build["usd"] == 2.5, "7: build %r" % build["usd"])
        expect(data["pairs"][0]["reading"] == "unread", "7: pair %r" % data["pairs"][0])


PAIR_KEYS = {"line", "mode", "ref", "phase", "usd", "share_of_week_percent", "reading"}


def check_8(mod):
    """With readings: each phase keeps usd and reading (U1's contract), the text
    is in weekly points with no $; with no reading, Opus-equivalent tokens."""
    with tempfile.TemporaryDirectory() as tmp:
        w = World(tmp)
        _standard(w)
        body = "\n".join([PLAN_LINE, "agent: planner %s round 1" % ID_P,
                          "agent: reviewer %s round 1" % ID_R1, FULL_LINE,
                          "agent: implementer %s round 1" % ID_I,
                          "agent: reviewer %s round 1" % ID_R2])
        data = _read(mod, w, body)
        for name in ("plan", "build"):
            phase = data["phases"][name]
            expect("usd" in phase and "reading" in phase, "8: %s keys %r" % (name, list(phase)))
            expect(not {"budget", "budget_source", "opened"} & set(phase),
                   "8: %s keeps a budget key" % name)
        week = {"per_percent": 2.0, "basis": "given (--per-percent)"}
        mod.add_week(data, week)
        expect([p["ref"] for p in data["pairs"]] == ["x-1234", "x-1234"], "8: refs")
        for pair in data["pairs"]:
            expect(PAIR_KEYS <= set(pair), "8: pair keys %r" % sorted(pair))
        expect(data["phases"]["plan"]["share_of_week_percent"] == 2.5, "8: plan share")
        text = mod.render(data, week)
        expect("$" not in text, "8: a $ in the item text:\n%s" % text)
        expect("plan       2.50 weekly pts; 1 review(s), cumulative after each: 2.50" in text,
               "8: plan line:\n%s" % text)
        expect("  pair 2 (line 9: full x-1234) 1.25 weekly pts" in text, "8: pair:\n%s" % text)
        expect("total      3.75 weekly pts" in text, "8: total:\n%s" % text)
        data = _read(mod, w, body)
        week = {"per_percent": None, "why": "not asked (--no-week)"}
        mod.add_week(data, week)
        text = mod.render(data, week)
        expect("$" not in text, "8: a $ in the no-reading text:\n%s" % text)
        expect("plan       5.0k opus-eq tokens; 1 review(s), cumulative after each: 5.0k"
               in text, "8: opus-eq plan line:\n%s" % text)
        expect("total      7.5k opus-eq tokens" in text, "8: opus-eq total:\n%s" % text)


def check_9(mod):
    """An older record with a plan line, an implementer under it and no full or
    review line: its build work counts in plan, flagged in the JSON and the text."""
    with tempfile.TemporaryDirectory() as tmp:
        w = World(tmp)
        _standard(w)
        data = _read(mod, w, "\n".join([
            PLAN_LINE, "agent: planner %s round 1" % ID_P, "agent: reviewer %s round 1" % ID_R1,
            "agent: implementer %s round 1" % ID_I, "agent: reviewer %s round 2" % ID_R2]))
        expect(_where(data, ID_I) == {("plan", 0)}, "9: implementer %r" % _where(data, ID_I))
        flags = [f for f in data["flags"] if f["flag"] == "implementer in a plan pair"]
        expect([(f["pair_line"], f["ids"]) for f in flags] == [(6, [ID_I])],
               "9: flags %r" % data["flags"])
        week = {"per_percent": None, "why": "x"}
        text = mod.render(mod.add_week(data, week), week)
        expect("flag: implementer in a plan pair (line 6) %s — " % ID_I in text,
               "9: text:\n%s" % text)


FIXTURES_F4 = {"1a": check_1a, "1b": check_1b, "2": check_2, "3": check_3, "4": check_4,
               "5": check_5, "6": check_6, "6b": check_6b, "7": check_7, "8": check_8,
               "9": check_9}

_TIME_PLACED = '''        if owner[s.id] is None:
            firsts = [(y.start, y.id) for y in segments if owner[y.id] == y.id
                      and y.start is not None and y.start <= s.start]
            lines = item.lines_of(max(firsts)[1])
        else:
            lines = item.lines_of(owner[s.id])
'''

_SURPLUS = '''        mode_placement(segments, item, owner)
        surplus = []
        for aid in order:
            surplus.extend([s for s in segments if s.id == aid][line_count[aid]:])
        probe = []
        for s in segments:
            p = Segment(s.start)
            p.role = s.role
            probe.append(p)
        infer_phases(probe, item.type)
        for p, s in zip(probe, segments):
            if any(s is x for x in surplus):
                s.phase, s.pair = %s, None
'''

# name: (substitutions, the fixtures it must fail)
MUTANTS = {
    "any target: line opens a phase": (
        [('r"^target: (plan|full|review) +(\\S*)"', 'r"^target: (\\S+) +(\\S*)"')],
        ["2", "3", "4"]),
    "prefer the budget: time split": (
        [("    if item.modes:\n        mode_placement(",
          "    if item.modes and not item.budgets:\n        mode_placement(")],
        ["1b"]),
    "A: nested children placed by their own start time": (
        [("            owner[child] = aid\n", "            owner[child] = None\n"),
         ("        lines = item.lines_of(owner[s.id])\n", _TIME_PLACED)],
        ["5"]),
    "B: surplus segments placed by inference": (
        [("        mode_placement(segments, item, owner)\n", _SURPLUS % "p.phase")],
        ["6"]),
    "B': surplus segments left unplaced": (
        [("        mode_placement(segments, item, owner)\n", _SURPLUS % "None")],
        ["5"]),
    "C: phase_at_line keyed on budget: lines only": (
        [("marks = self.modes if self.modes else self.budgets", "marks = self.budgets")],
        ["7"]),
    "D: an id placed by its last agent: line": (
        [("        mode = item.mode_above(lines[0])\n        if mode is None:",
          "        mode = item.mode_above(lines[-1])\n        if mode is None:")],
        ["6b"]),
    "reading dropped from a phase": (
        [("phases=phases, pairs=pairs,",
          "phases={k: {f: v for f, v in p.items() if f != 'reading'}\n"
          "                for k, p in phases.items()}, pairs=pairs,")],
        ["8"]),
    "a $ amount restored in the item text": (
        [('return "%.2f weekly pts" % (usd / rate)',
          'return "$%.2f, %.2f weekly pts" % (usd, usd / rate)')],
        ["8"]),
    "the implementer-in-a-plan-pair flag removed": (
        [('        if mode["phase"] == "plan" and ids:\n',
          '        if False:\n')],
        ["9"]),
}


def load_mutant(name, substitutions):
    source = (SCRIPTS / "item_spend.py").read_text()
    for old, new in substitutions:
        if source.count(old) != 1:
            raise AssertionError("mutant %r: %r occurs %d times"
                                 % (name, old, source.count(old)))
        source = source.replace(old, new)
    module = type(sys)("item_spend_mutant")
    module.__file__ = str(SCRIPTS / "item_spend.py")
    exec(compile(source, module.__file__, "exec"), module.__dict__)
    return module


class ModeLineTests(unittest.TestCase):
    """The fixtures, on the shipped reader."""

    def test_each_fixture_holds(self):
        for name, check in FIXTURES_F4.items():
            with self.subTest(fixture=name):
                check(item_spend)

    def test_unopened_id_above_every_mode_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            w = World(tmp)
            _standard(w)
            data = _read(item_spend, w, "\n".join([
                "agent: planner %s round 1" % ID_P, PLAN_LINE,
                "agent: reviewer %s round 1" % ID_R1, FULL_LINE,
                "agent: implementer %s round 1" % ID_I]))
            self.assertEqual(_where(data, ID_P), {("unbudgeted", None)})
            self.assertEqual(data["phases"]["unbudgeted"]["usd"], 4.0)
            self.assertTrue(any(f["flag"] == "unbudgeted" for f in data["flags"]))
            week = {"per_percent": None, "why": "x"}
            text = item_spend.render(item_spend.add_week(data, week), week)
            self.assertIn("unopened   4.0k opus-eq tokens", text)
            self.assertIn("flag: unopened — agent ids whose first agent: line", text)

    def test_review_mode_is_build_and_a_budget_line_is_never_an_amount(self):
        record = item_spend.ItemRecord(
            "target: review main /wt\nbudget: 2026-10-01T09:00Z build $22 — default\n")
        self.assertEqual(record.modes[0]["phase"], "build")
        self.assertEqual(record.modes[0]["ref"], "main")
        self.assertEqual(set(record.budgets[0]), {"line", "at", "phase"})


class ModeLineMutantTests(unittest.TestCase):
    """Each mutant fails every fixture named for it."""

    def test_each_mutant_fails_its_fixtures(self):
        for name, (substitutions, fixtures) in MUTANTS.items():
            mutant = load_mutant(name, substitutions)
            for fixture in fixtures:
                with self.subTest(mutant=name, fixture=fixture):
                    with self.assertRaises(AssertionError):
                        FIXTURES_F4[fixture](mutant)


if __name__ == "__main__":
    unittest.main()
