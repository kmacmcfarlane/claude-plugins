"""Tests for the usage_report transcript parser.

Every fixture is synthetic and written under a temp projects dir: the real
transcripts under ~/.claude/projects are never read, written or depended on.
Arithmetic is asserted against a small test-owned price table so the numbers
stay deterministic when the shipped table is repriced; a separate test checks
the shipped table's shape.
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "scripts" / "usage_report.py"
SHIPPED_PRICES = HERE.parent / "scripts" / "prices.json"

spec = importlib.util.spec_from_file_location("usage_report", SCRIPT)
usage_report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(usage_report)

TEST_PRICES = {
    "version": "test",
    "retrieved": "2026-09-16",
    "normalization_base": "claude-opus-5",
    "default_model": "claude-sonnet-5",
    "aliases": {"opus": "claude-opus-5", "sonnet": "claude-sonnet-5"},
    "models": {
        "claude-opus-5": {"input": 5.0, "output": 25.0, "cache_write_5m": 6.25,
                          "cache_write_1h": 10.0, "cache_read": 0.5},
        "claude-sonnet-5": {"input": 2.0, "output": 10.0, "cache_write_5m": 2.5,
                            "cache_write_1h": 4.0, "cache_read": 0.2},
    },
}


DERIVED = object()


def assistant_line(message_id, model, timestamp, block=1, agent_id=None,
                   session_id="sess", input_tokens=0, output_tokens=0,
                   cache_read=0, cache_5m=0, cache_1h=0, request_id=DERIVED):
    """One assistant line. requestId defaults to one derived from the message
    id (one request per response); pass None to omit it."""
    usage = {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cache_read_input_tokens": cache_read,
        "cache_creation_input_tokens": cache_5m + cache_1h,
        "cache_creation": {"ephemeral_5m_input_tokens": cache_5m,
                           "ephemeral_1h_input_tokens": cache_1h},
    }
    line = {"type": "assistant", "timestamp": timestamp, "sessionId": session_id,
            "apiBlockIndex": block,
            "message": {"id": message_id, "model": model, "role": "assistant",
                        "type": "message", "usage": usage}}
    if request_id is DERIVED:
        request_id = "req_" + message_id
    if request_id is not None:
        line["requestId"] = request_id
    if agent_id:
        line["agentId"] = agent_id
        line["isSidechain"] = True
    return json.dumps(line)


def user_line(timestamp="2026-09-10T00:00:00.000Z"):
    return json.dumps({"type": "user", "timestamp": timestamp,
                       "message": {"role": "user", "content": "hi"}})


def boundary_line(timestamp="2026-09-10T00:00:00.000Z"):
    return json.dumps({"type": "system", "subtype": "compact_boundary",
                       "timestamp": timestamp, "content": "Conversation compacted",
                       "compactMetadata": {"trigger": "manual", "preTokens": 623531,
                                           "postTokens": 21124}})


class Fixture:
    """A temp projects dir with one project slug, built line by line."""

    def __init__(self, tmp, slug="-proj"):
        self.root = Path(tmp) / "projects"
        self.project = self.root / slug
        self.project.mkdir(parents=True)

    def session(self, session_id, lines):
        path = self.project / (session_id + ".jsonl")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def dispatch(self, session_id, agent_id, meta, lines):
        directory = self.project / session_id / "subagents"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / ("agent-%s.jsonl" % agent_id)).write_text(
            "\n".join(lines) + "\n", encoding="utf-8")
        if meta is not None:
            (directory / ("agent-%s.meta.json" % agent_id)).write_text(
                json.dumps(meta), encoding="utf-8")

    def prices(self, data=None):
        path = self.root.parent / "prices.json"
        path.write_text(json.dumps(data or TEST_PRICES), encoding="utf-8")
        return path


class ParserTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fixture = Fixture(self.tmp.name)
        self.warnings = []
        self.table = usage_report.PriceTable(TEST_PRICES,
                                             warn=self.warnings.append)

    def test_split_response_counts_once(self):
        """Three lines with one message.id and repeated usage are one record."""
        lines = [assistant_line("msg_1", "claude-opus-5",
                                "2026-09-10T00:00:0%d.000Z" % i, block=i,
                                output_tokens=1000, input_tokens=10)
                 for i in (1, 2, 3)]
        path = self.fixture.session("sess", lines)
        scan = usage_report.read_transcript(path, table=self.table)
        self.assertEqual(len(scan.records), 1)
        self.assertEqual(scan.duplicates, 2)
        self.assertEqual(usage_report.totals_for(scan.records)["output"], 1000)

    def test_lines_without_usage_and_boundaries(self):
        path = self.fixture.session("sess", [
            user_line(),
            assistant_line("msg_1", "claude-opus-5", "2026-09-10T00:00:01.000Z",
                           output_tokens=5),
            boundary_line(),
            json.dumps({"type": "user", "isCompactSummary": True,
                        "message": {"role": "user", "usage": None}}),
            "not json at all",
            assistant_line("msg_2", "claude-opus-5", "2026-09-10T00:00:02.000Z",
                           output_tokens=7),
        ])
        scan = usage_report.read_transcript(path, table=self.table)
        self.assertEqual(len(scan.records), 2)
        self.assertEqual(scan.boundaries, 1)
        self.assertEqual(scan.malformed, 1)
        self.assertEqual(usage_report.totals_for(scan.records)["output"], 12)

    def test_cache_split_and_totals(self):
        path = self.fixture.session("sess", [
            assistant_line("msg_1", "claude-opus-5", "2026-09-10T00:00:01.000Z",
                           input_tokens=2, output_tokens=3, cache_read=100,
                           cache_5m=40, cache_1h=60)])
        record = usage_report.read_transcript(path, table=self.table).records[0]
        self.assertEqual(record.tokens["cache_creation"], 100)
        self.assertEqual((record.cache_write_5m, record.cache_write_1h), (40, 60))
        # 2*5 + 3*25 + 100*0.5 + 40*6.25 + 60*10 per 1M
        expected = (2 * 5 + 3 * 25 + 100 * 0.5 + 40 * 6.25 + 60 * 10) / 1e6
        self.assertAlmostEqual(record.cost_usd, expected)
        # Opus is the normalization base, so an Opus record is 1:1.
        self.assertAlmostEqual(record.opus_equivalent_tokens, 205.0)

    def test_opus_equivalent_weights_a_cheaper_model_down(self):
        path = self.fixture.session("sess", [
            assistant_line("msg_1", "claude-sonnet-5", "2026-09-10T00:00:01.000Z",
                           input_tokens=1000, output_tokens=1000)])
        record = usage_report.read_transcript(path, table=self.table).records[0]
        # input 2/5, output 10/25
        self.assertAlmostEqual(record.opus_equivalent_tokens, 1000 * 0.4 + 1000 * 0.4)
        self.assertAlmostEqual(record.cost_usd, (1000 * 2 + 1000 * 10) / 1e6)

    def test_unknown_model_warns_once_and_falls_back(self):
        path = self.fixture.session("sess", [
            assistant_line("msg_1", "claude-arcticfox-9", "2026-09-10T00:00:01.000Z",
                           input_tokens=1000),
            assistant_line("msg_2", "claude-arcticfox-9", "2026-09-10T00:00:02.000Z",
                           input_tokens=1000)])
        scan = usage_report.read_transcript(path, table=self.table)
        self.assertEqual(len(self.warnings), 1)
        self.assertIn("claude-arcticfox-9", self.warnings[0])
        self.assertEqual(self.table.unknown_models, ["claude-arcticfox-9"])
        for record in scan.records:
            self.assertFalse(record.model_known)
            self.assertEqual(record.price_key, "claude-sonnet-5")
            self.assertAlmostEqual(record.cost_usd, 1000 * 2 / 1e6)

    def test_missing_model_is_unknown_not_silently_the_default(self):
        """A usage line with no model must warn and get its own bucket."""
        path = self.fixture.session("sess", [
            json.dumps({"type": "assistant", "timestamp": "2026-09-10T00:00:01.000Z",
                        "sessionId": "sess",
                        "message": {"id": "msg_1", "role": "assistant",
                                    "usage": {"input_tokens": 1000,
                                              "output_tokens": 0}}}),
            json.dumps({"type": "assistant", "timestamp": "2026-09-10T00:00:02.000Z",
                        "sessionId": "sess",
                        "message": {"id": "msg_2", "role": "assistant",
                                    "model": None,
                                    "usage": {"input_tokens": 1000,
                                              "output_tokens": 0}}}),
            assistant_line("msg_3", "claude-opus-5", "2026-09-10T00:00:03.000Z",
                           input_tokens=1000)])
        session = usage_report.read_session(path, table=self.table)
        self.assertEqual(len(self.warnings), 1)
        self.assertIn(usage_report.NO_MODEL, self.warnings[0])
        self.assertEqual(self.table.unknown_models, [usage_report.NO_MODEL])
        data = usage_report.summarize([session], self.table)
        bucket = usage_report.UNKNOWN_PREFIX + usage_report.NO_MODEL
        self.assertEqual(sorted(data["by_model"]), ["claude-opus-5", bucket])
        self.assertEqual(data["by_model"][bucket]["input"], 2000)
        self.assertEqual(data["by_model"]["claude-opus-5"]["input"], 1000)
        self.assertTrue(any(usage_report.NO_MODEL in w for w in data["warnings"]))
        # still priced, at the default, so the dollar total is not silently zero
        self.assertGreater(data["by_model"][bucket]["cost_usd"], 0)

    def test_unknown_model_gets_its_own_bucket(self):
        path = self.fixture.session("sess", [
            assistant_line("msg_1", "claude-arcticfox-9", "2026-09-10T00:00:01.000Z",
                           input_tokens=1000)])
        session = usage_report.read_session(path, table=self.table)
        data = usage_report.summarize([session], self.table)
        self.assertEqual(sorted(data["by_model"]),
                         [usage_report.UNKNOWN_PREFIX + "claude-arcticfox-9"])

    def test_dated_model_id_resolves_to_its_family(self):
        self.table.models["claude-haiku-4-5"] = {
            "input": 1.0, "output": 5.0, "cache_write_5m": 1.25,
            "cache_write_1h": 2.0, "cache_read": 0.1}
        key, _, known = self.table.prices_for("claude-haiku-4-5-20251001")
        self.assertTrue(known)
        self.assertEqual(key, "claude-haiku-4-5")
        self.assertEqual(self.warnings, [])

    def test_default_model_is_configurable(self):
        table = usage_report.PriceTable(TEST_PRICES, default_model="claude-opus-5",
                                        warn=self.warnings.append)
        key, _, known = table.prices_for("claude-nope-1")
        self.assertFalse(known)
        self.assertEqual(key, "claude-opus-5")


class DedupeTests(unittest.TestCase):
    """Dedupe key (message.id, requestId), across files, max output_tokens wins.

    Unlike the older fixtures, usage differs line to line here: a streamed
    response grows output_tokens as it goes, and only its last line is final.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fixture = Fixture(self.tmp.name)
        self.table = usage_report.PriceTable(TEST_PRICES, warn=lambda m: None)

    def streamed(self, message_id, outputs, session_id="sess", request_id=DERIVED,
                 minute=0):
        return [assistant_line(message_id, "claude-opus-5",
                               "2026-09-10T00:%02d:%02d.000Z" % (minute, i),
                               block=i + 1, session_id=session_id,
                               input_tokens=10, cache_read=1000,
                               output_tokens=out, request_id=request_id)
                for i, out in enumerate(outputs)]

    def test_streamed_response_counts_its_final_output(self):
        """(a) output_tokens grows line by line; the last, largest line is the one kept."""
        path = self.fixture.session("sess", self.streamed("msg_1", [1, 1, 480]))
        scan = usage_report.read_transcript(path, table=self.table)
        self.assertEqual(len(scan.records), 1)
        self.assertEqual(scan.duplicates, 2)
        totals = usage_report.totals_for(scan.records)
        self.assertEqual(totals["output"], 480)
        # the other classes repeat on every line and are still counted once
        self.assertEqual(totals["input"], 10)
        self.assertEqual(totals["cache_read"], 1000)
        self.assertAlmostEqual(scan.records[0].cost_usd,
                               (10 * 5 + 480 * 25 + 1000 * 0.5) / 1e6)

    def test_max_output_wins_even_when_not_last(self):
        path = self.fixture.session("sess", self.streamed("msg_1", [3, 900, 2]))
        scan = usage_report.read_transcript(path, table=self.table)
        self.assertEqual(usage_report.totals_for(scan.records)["output"], 900)

    def test_resumed_copy_in_another_file_counts_once(self):
        """(b) A resumed session copies the response, same message.id and requestId."""
        self.fixture.session("sess_a", self.streamed("msg_1", [1, 480],
                                                      session_id="sess_a"))
        # the resumed file carries the copied history, then its own new turn
        self.fixture.session("sess_b", self.streamed("msg_1", [1, 480],
                                                      session_id="sess_b")
                             + self.streamed("msg_2", [1, 70], session_id="sess_b",
                                             minute=5))
        sessions = usage_report.read_project(self.fixture.project, table=self.table)
        data = usage_report.summarize(sessions, self.table)
        self.assertEqual(data["totals"]["output"], 550)
        self.assertEqual(data["totals"]["cache_read"], 2000)
        self.assertEqual(data["totals"]["records"], 2)
        # one in-file duplicate per streamed pair, plus the cross-file copy
        self.assertEqual(data["duplicate_lines_dropped"], 4)
        by_session = {row["session_id"]: row for row in data["sessions"]}
        # a tie keeps the first file read; the copy is dropped from the second
        self.assertEqual(by_session["sess_a"]["totals"]["output"], 480)
        self.assertEqual(by_session["sess_b"]["totals"]["output"], 70)

    def test_cross_file_copy_with_more_output_wins(self):
        """A truncated first copy loses to the file holding the final count."""
        self.fixture.session("sess_a", self.streamed("msg_1", [1], session_id="sess_a"))
        self.fixture.session("sess_b", self.streamed("msg_1", [1, 480],
                                                      session_id="sess_b"))
        sessions = usage_report.read_project(self.fixture.project, table=self.table)
        data = usage_report.summarize(sessions, self.table)
        self.assertEqual(data["totals"]["output"], 480)
        by_session = {row["session_id"]: row for row in data["sessions"]}
        self.assertEqual(by_session["sess_a"]["totals"]["records"], 0)
        self.assertEqual(by_session["sess_b"]["totals"]["output"], 480)
        # a second pass is a no-op
        self.assertEqual(usage_report.dedupe_scans(usage_report.session_scans(sessions)), 0)

    def test_copy_in_a_dispatch_file_counts_once(self):
        """Dedupe spans a session's main file and its sub-agent files."""
        self.fixture.session("sess", self.streamed("msg_1", [1, 40]))
        self.fixture.dispatch("sess", "aaa", {"spawnDepth": 1},
                              self.streamed("msg_1", [1, 40]))
        session = usage_report.read_session(self.fixture.project / "sess.jsonl",
                                            table=self.table)
        self.assertEqual(usage_report.totals_for(session.all_records())["output"], 40)

    def test_same_message_id_different_request_is_counted_separately(self):
        """(c) Only the pair is an identity; a new requestId is a new response."""
        self.fixture.session("sess_a", self.streamed("msg_1", [1, 100],
                                                      session_id="sess_a",
                                                      request_id="req_A"))
        self.fixture.session("sess_b", self.streamed("msg_1", [1, 30],
                                                      session_id="sess_b",
                                                      request_id="req_B"))
        path = self.fixture.session("sess_c",
                                    self.streamed("msg_9", [5], request_id="req_X")
                                    + self.streamed("msg_9", [6], request_id="req_Y"))
        scan = usage_report.read_transcript(path, table=self.table)
        self.assertEqual(len(scan.records), 2)
        self.assertEqual(scan.duplicates, 0)
        sessions = usage_report.read_project(self.fixture.project, table=self.table)
        data = usage_report.summarize(sessions, self.table)
        self.assertEqual(data["totals"]["output"], 141)
        self.assertEqual(data["totals"]["records"], 4)

    def test_line_missing_request_id_is_keyed_on_message_id_alone(self):
        """(d) No requestId: its own streamed lines still collapse to the max, and
        it never merges with a line of the same id that has a requestId."""
        self.fixture.session("sess_a", self.streamed("msg_1", [1, 1, 60],
                                                      session_id="sess_a",
                                                      request_id=None))
        # a resumed copy that also lacks requestId is the same response
        self.fixture.session("sess_b", self.streamed("msg_1", [1, 60],
                                                      session_id="sess_b",
                                                      request_id=None)
                             # same id, but with a requestId: kept apart
                             + self.streamed("msg_1", [9], session_id="sess_b",
                                             request_id="req_Z", minute=5))
        sessions = usage_report.read_project(self.fixture.project, table=self.table)
        data = usage_report.summarize(sessions, self.table)
        self.assertEqual(data["totals"]["output"], 69)
        self.assertEqual(data["totals"]["records"], 2)

    def test_line_missing_message_id_is_never_deduped(self):
        lines = [json.dumps({"type": "assistant", "requestId": "req_1",
                             "timestamp": "2026-09-10T00:00:0%d.000Z" % i,
                             "message": {"model": "claude-opus-5",
                                         "usage": {"output_tokens": 5}}})
                 for i in (1, 2)]
        self.fixture.session("sess_a", lines)
        self.fixture.session("sess_b", lines)
        sessions = usage_report.read_project(self.fixture.project, table=self.table)
        data = usage_report.summarize(sessions, self.table)
        self.assertEqual(data["totals"]["output"], 20)
        self.assertEqual(data["duplicate_lines_dropped"], 0)

    def test_since_applies_to_the_kept_line(self):
        """The streamed lines straddle --since; the final line decides."""
        path = self.fixture.session("sess", [
            assistant_line("msg_1", "claude-opus-5", "2026-09-09T23:59:59.000Z",
                           output_tokens=1),
            assistant_line("msg_1", "claude-opus-5", "2026-09-10T00:00:01.000Z",
                           block=2, output_tokens=300)])
        since = usage_report.parse_since("2026-09-10")
        scan = usage_report.read_transcript(path, table=self.table, since=since)
        self.assertEqual(usage_report.totals_for(scan.records)["output"], 300)

    def test_dedupe_spans_projects_in_one_run(self):
        """`--all` reads several project dirs; a copy across them counts once."""
        self.fixture.session("sess_a", self.streamed("msg_1", [1, 480],
                                                      session_id="sess_a"))
        other = self.fixture.root / "-other"
        other.mkdir()
        (other / "sess_b.jsonl").write_text(
            "\n".join(self.streamed("msg_1", [1, 480], session_id="sess_b")) + "\n",
            encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--projects-dir", str(self.fixture.root),
             "--prices", str(self.fixture.prices()), "--all", "summary", "--json"],
            capture_output=True, text=True, env={"PYTHONDONTWRITEBYTECODE": "1",
                                                 "PATH": "/usr/bin:/bin"})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["totals"]["output"], 480)
        self.assertEqual(data["duplicate_lines_dropped"], 3)


class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fixture = Fixture(self.tmp.name)
        self.table = usage_report.PriceTable(TEST_PRICES, warn=lambda m: None)
        self.fixture.session("sess", [
            assistant_line("main_1", "claude-opus-5", "2026-09-10T00:00:01.000Z",
                           output_tokens=100)])
        # depth 1, tier requested explicitly
        self.fixture.dispatch("sess", "aaa", {
            "agentType": "fullstack-developer", "description": "Do the thing",
            "spawnDepth": 1, "model": "sonnet"}, [
            assistant_line("a_1", "claude-sonnet-5", "2026-09-10T00:01:00.000Z",
                           agent_id="aaa", output_tokens=200),
            assistant_line("a_1", "claude-sonnet-5", "2026-09-10T00:01:01.000Z",
                           agent_id="aaa", block=2, output_tokens=200)])
        # depth 2, spawned by aaa, tier inherited (no model key)
        self.fixture.dispatch("sess", "bbb", {
            "agentType": "claude-code-guide", "description": "Nested",
            "spawnDepth": 2, "parentAgentId": "aaa"}, [
            assistant_line("b_1", "claude-opus-5", "2026-09-10T00:02:00.000Z",
                           agent_id="bbb", output_tokens=50)])
        self.session = usage_report.read_session(
            self.fixture.project / "sess.jsonl", table=self.table)

    def test_subagent_join_and_attribution(self):
        self.assertEqual(len(self.session.dispatches), 2)
        by_id = {d.agent_id: d for d in self.session.dispatches}
        self.assertEqual(by_id["aaa"].agent_type, "fullstack-developer")
        self.assertEqual(by_id["aaa"].requested_tier, "sonnet")
        self.assertEqual(by_id["aaa"].tier_source, "meta")
        self.assertEqual(by_id["aaa"].models_used(), ["claude-sonnet-5"])
        self.assertIsNone(by_id["bbb"].requested_tier)
        self.assertEqual(by_id["bbb"].tier_source, "inherited")
        self.assertEqual(by_id["bbb"].models_used(), ["claude-opus-5"])
        self.assertEqual(by_id["bbb"].parent_agent_id, "aaa")
        self.assertEqual(by_id["bbb"].spawn_depth, 2)
        # every record carries the parent session
        for record in self.session.all_records():
            self.assertEqual(record.session_id, "sess")
        # the dispatch dedupe is per file too
        self.assertEqual(len(by_id["aaa"].records), 1)

    def test_rollup_is_the_default(self):
        data = usage_report.summarize([self.session], self.table)
        self.assertEqual(len(data["dispatches"]), 1)
        row = data["dispatches"][0]
        self.assertEqual(row["agent_id"], "aaa")
        self.assertEqual(row["rolled_up_dispatches"], 1)
        self.assertEqual(row["totals"]["output"], 250)
        self.assertEqual(row["models"], ["claude-opus-5", "claude-sonnet-5"])
        self.assertEqual(sorted(data["by_requested_tier"]), ["main", "sonnet"])
        # the session total still counts main + both dispatches once
        self.assertEqual(data["totals"]["output"], 350)

    def test_flat_keeps_nested_dispatches_separate(self):
        data = usage_report.summarize([self.session], self.table, flat=True)
        rows = {r["agent_id"]: r for r in data["dispatches"]}
        self.assertEqual(sorted(rows), ["aaa", "bbb"])
        self.assertEqual(rows["aaa"]["totals"]["output"], 200)
        self.assertEqual(rows["aaa"]["rolled_up_dispatches"], 0)
        self.assertEqual(rows["bbb"]["totals"]["output"], 50)
        self.assertEqual(sorted(data["by_requested_tier"]), ["inherit", "main", "sonnet"])
        self.assertEqual(data["totals"]["output"], 350)

    def test_dispatch_without_a_meta_file(self):
        """A transcript with no .meta.json is still a dispatch, attributes empty."""
        self.fixture.dispatch("sess", "ddd", None, [
            assistant_line("d_1", "claude-opus-5", "2026-09-10T00:04:00.000Z",
                           agent_id="ddd", output_tokens=11)])
        session = usage_report.read_session(self.fixture.project / "sess.jsonl",
                                            table=self.table)
        dispatch = {d.agent_id: d for d in session.dispatches}["ddd"]
        self.assertEqual(dispatch.meta, {})
        self.assertIsNone(dispatch.agent_type)
        self.assertIsNone(dispatch.requested_tier)
        self.assertEqual(dispatch.tier_source, "inherited")
        self.assertEqual(dispatch.spawn_depth, 1)
        self.assertIsNone(dispatch.parent_agent_id)
        data = usage_report.summarize([session], self.table)
        row = {r["agent_id"]: r for r in data["dispatches"]}["ddd"]
        self.assertEqual(row["totals"]["output"], 11)
        self.assertIn("inherit", data["by_requested_tier"])

    def test_orphan_parent_is_promoted_to_a_row(self):
        self.fixture.dispatch("sess", "ccc", {"spawnDepth": 2,
                                              "parentAgentId": "gone"}, [
            assistant_line("c_1", "claude-opus-5", "2026-09-10T00:03:00.000Z",
                           agent_id="ccc", output_tokens=9)])
        session = usage_report.read_session(self.fixture.project / "sess.jsonl",
                                            table=self.table)
        data = usage_report.summarize([session], self.table)
        self.assertEqual(sorted(r["agent_id"] for r in data["dispatches"]),
                         ["aaa", "ccc"])


class SinceAndScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fixture = Fixture(self.tmp.name)
        self.table = usage_report.PriceTable(TEST_PRICES, warn=lambda m: None)

    def test_since_filters_records(self):
        path = self.fixture.session("sess", [
            assistant_line("old", "claude-opus-5", "2026-09-01T00:00:00.000Z",
                           output_tokens=1000),
            assistant_line("new", "claude-opus-5", "2026-09-15T00:00:00.000Z",
                           output_tokens=7)])
        since = usage_report.parse_since("2026-09-10")
        scan = usage_report.read_transcript(path, table=self.table, since=since)
        self.assertEqual([r.message_id for r in scan.records], ["new"])
        self.assertEqual(usage_report.totals_for(scan.records)["output"], 7)

    def test_parse_since_relative_and_iso(self):
        now = datetime(2026, 9, 16, tzinfo=timezone.utc)
        self.assertEqual(usage_report.parse_since("7d", now=now),
                         now - timedelta(days=7))
        self.assertEqual(usage_report.parse_since("2026-09-01T00:00:00Z"),
                         datetime(2026, 9, 1, tzinfo=timezone.utc))
        self.assertIsNone(usage_report.parse_since(None))
        with self.assertRaises(ValueError):
            usage_report.parse_since("last tuesday")

    def test_scope_defaults_to_the_cwd_slug_and_falls_back_to_a_prefix(self):
        root = self.fixture.root
        cwd = Path(self.tmp.name) / "repo"
        slug = usage_report.slug_for_path(cwd)
        (root / slug).mkdir()
        self.assertEqual([p.name for p in usage_report.resolve_scope(root, cwd=cwd)],
                         [slug])
        nested = cwd / ".claude" / "worktrees" / "wt"
        self.assertEqual([p.name for p in usage_report.resolve_scope(root, cwd=nested)],
                         [slug])
        other = Path(self.tmp.name) / "elsewhere"
        self.assertEqual(usage_report.resolve_scope(root, cwd=other), [])
        self.assertEqual(len(usage_report.resolve_scope(root, cwd=other,
                                                        all_projects=True)), 2)

    def test_scope_prefix_match_respects_component_boundaries(self):
        """/foo/barbaz must not resolve to the project at /foo/bar."""
        root = self.fixture.root
        project = Path(self.tmp.name) / "foo" / "bar"
        (root / usage_report.slug_for_path(project)).mkdir()
        sibling = Path(self.tmp.name) / "foo" / "barbaz"
        self.assertEqual(usage_report.resolve_scope(root, cwd=sibling), [])
        inside = project / "sub"
        self.assertEqual([p.name for p in usage_report.resolve_scope(root, cwd=inside)],
                         [usage_report.slug_for_path(project)])

    def test_empty_and_absent_scope(self):
        """No matching project, and no projects root at all, both report nothing."""
        root = self.fixture.root
        table = self.table
        self.assertEqual(usage_report.resolve_scope(root, cwd=Path(self.tmp.name)), [])
        missing = Path(self.tmp.name) / "no-such-projects-dir"
        self.assertEqual(usage_report.resolve_scope(missing, cwd=Path(self.tmp.name)), [])
        data = usage_report.summarize([], table, scope=[])
        self.assertEqual(data["scope"], [])
        self.assertEqual(data["totals"]["total_tokens"], 0)
        self.assertEqual(data["dispatches"], [])
        self.assertEqual(data["sessions"], [])
        # an empty project directory reads as zero sessions, not an error
        self.assertEqual(usage_report.read_project(self.fixture.project,
                                                   table=table), [])


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fixture = Fixture(self.tmp.name)
        self.prices = self.fixture.prices()
        self.fixture.session("sess", [
            assistant_line("main_1", "claude-opus-5", "2026-09-10T00:00:01.000Z",
                           output_tokens=100),
            assistant_line("main_1", "claude-opus-5", "2026-09-10T00:00:02.000Z",
                           block=2, output_tokens=100),
            boundary_line()])
        self.fixture.dispatch("sess", "aaa", {"agentType": "researcher",
                                              "spawnDepth": 1, "model": "sonnet"}, [
            assistant_line("a_1", "claude-sonnet-5", "2026-09-10T00:01:00.000Z",
                           agent_id="aaa", output_tokens=200)])

    def run_cli(self, *args):
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--projects-dir", str(self.fixture.root),
             "--prices", str(self.prices), "--all"] + list(args),
            capture_output=True, text=True, env={"PYTHONDONTWRITEBYTECODE": "1",
                                                 "PATH": "/usr/bin:/bin"})
        return proc

    def test_summary_json(self):
        proc = self.run_cli("summary", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["totals"]["output"], 300)
        self.assertEqual(data["compact_boundaries"], 1)
        self.assertEqual(data["duplicate_lines_dropped"], 1)
        self.assertEqual(len(data["dispatches"]), 1)
        self.assertEqual(data["dispatches"][0]["requested_tier"], "sonnet")
        self.assertEqual(sorted(data["by_model"]),
                         ["claude-opus-5", "claude-sonnet-5"])
        self.assertFalse(data["flat"])

    def test_scan_and_plain_summary(self):
        scan = self.run_cli("scan", "--json")
        self.assertEqual(scan.returncode, 0, scan.stderr)
        data = json.loads(scan.stdout)
        self.assertEqual(data["sessions"][0]["dispatch_files"], 1)
        self.assertEqual(data["sessions"][0]["main_records"], 1)
        plain = self.run_cli("summary")
        self.assertEqual(plain.returncode, 0, plain.stderr)
        self.assertIn("opus-equivalent tokens", plain.stdout)

    def test_default_scope_with_no_matching_project_is_not_an_error(self):
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--projects-dir", str(self.fixture.root),
             "--prices", str(self.prices), "scan"],
            capture_output=True, text=True, cwd=self.tmp.name,
            env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("no project directory in scope", proc.stdout)
        summary = subprocess.run(
            [sys.executable, str(SCRIPT), "--projects-dir", str(self.fixture.root),
             "--prices", str(self.prices), "summary", "--json"],
            capture_output=True, text=True, cwd=self.tmp.name,
            env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"})
        self.assertEqual(summary.returncode, 0, summary.stderr)
        data = json.loads(summary.stdout)
        self.assertEqual(data["scope"], [])
        self.assertEqual(data["totals"]["total_tokens"], 0)

    def test_no_subcommand_prints_help(self):
        proc = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("usage", proc.stdout.lower())


class ReportTests(unittest.TestCase):
    """The report's tables: tiers that reconcile, aliases shown, days, the CLI."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fixture = Fixture(self.tmp.name)
        prices = json.loads(json.dumps(TEST_PRICES))
        prices["aliases"]["claude-opus-4-8"] = "claude-opus-5"
        self.prices = self.fixture.prices(prices)
        self.warnings = []
        self.table = usage_report.PriceTable(prices, warn=self.warnings.append)
        self.fixture.session("sess", [
            assistant_line("m_1", "claude-opus-5", "2026-09-10T23:59:00.000Z",
                           input_tokens=3, output_tokens=7, cache_read=11),
            assistant_line("m_2", "claude-opus-4-8", "2026-09-11T00:01:00.000Z",
                           output_tokens=5),
            assistant_line("m_3", "claude-opus-5-20260101", "2026-09-11T00:02:00.000Z",
                           output_tokens=2)])
        self.fixture.dispatch("sess", "aaa", {"agentType": "implementer",
                                              "spawnDepth": 1, "model": "sonnet"}, [
            assistant_line("a_1", "claude-sonnet-5", "2026-09-11T00:03:00.000Z",
                           agent_id="aaa", input_tokens=1, output_tokens=3)])
        self.fixture.dispatch("sess", "bbb", {"agentType": "scout",
                                              "spawnDepth": 2, "parentAgentId": "aaa"}, [
            assistant_line("b_1", "claude-sonnet-5", "2026-09-11T00:04:00.000Z",
                           agent_id="bbb", cache_5m=13)])
        self.session = usage_report.read_session(self.fixture.project / "sess.jsonl",
                                                 table=self.table)

    def assert_reconciles(self, data):
        for field in ("input", "output", "cache_creation", "cache_read",
                      "total_tokens", "records"):
            self.assertEqual(sum(b[field] for b in data["by_requested_tier"].values()),
                             data["totals"][field], field)
            self.assertEqual(sum(b[field] for b in data["by_day"].values()),
                             data["totals"][field], field)
        self.assertAlmostEqual(
            sum(b["cost_usd"] for b in data["by_requested_tier"].values()),
            data["totals"]["cost_usd"], places=5)

    def test_tiers_carry_main_and_reconcile_with_totals(self):
        for flat in (False, True):
            data = usage_report.summarize([self.session], self.table, flat=flat)
            self.assertEqual(data["by_requested_tier"]["main"]["output"], 14)
            self.assert_reconciles(data)
        rolled = usage_report.summarize([self.session], self.table)
        self.assertEqual(sorted(rolled["by_requested_tier"]), ["main", "sonnet"])
        self.assertEqual(rolled["by_requested_tier"]["sonnet"]["cache_creation"], 13)

    def test_tier_opus_equivalent_is_summed_unrounded(self):
        """Fractional rows round once, at the bucket, never once per row."""
        for agent in ("ccc", "ddd", "eee"):
            self.fixture.dispatch("sess", agent, {"spawnDepth": 1, "model": "opus"}, [
                assistant_line("%s_1" % agent, "claude-sonnet-5",
                               "2026-09-11T01:00:00.000Z", agent_id=agent,
                               input_tokens=1)])
        session = usage_report.read_session(self.fixture.project / "sess.jsonl",
                                            table=self.table)
        data = usage_report.summarize([session], self.table)
        # each row is 1 sonnet input token at weight 0.4: round(0.4) per row
        # would sum to 0; summed unrounded it is round(1.2) = 1
        for row in data["dispatches"]:
            if row["agent_id"] in ("ccc", "ddd", "eee"):
                self.assertEqual(row["totals"]["opus_equivalent_tokens"], 0)
        self.assertEqual(data["by_requested_tier"]["opus"]["opus_equivalent_tokens"], 1)

    def test_alias_priced_ids_are_shown_not_merged_silently(self):
        data = usage_report.summarize([self.session], self.table)
        row = data["by_model"]["claude-opus-5"]
        self.assertEqual(row["output"], 14)
        # the legacy alias is named; a dated id of the same entry is not
        self.assertEqual(sorted(row["aliased_from"]), ["claude-opus-4-8"])
        self.assertEqual(row["aliased_from"]["claude-opus-4-8"]["output"], 5)
        self.assertNotIn("aliased_from", data["by_model"]["claude-sonnet-5"])
        text = "\n".join(usage_report.render_report(data))
        self.assertIn("claude-opus-5 *", text)
        self.assertIn("priced through an alias: claude-opus-4-8", text)

    def test_by_day_is_the_utc_day(self):
        data = usage_report.summarize([self.session], self.table)
        self.assertEqual(sorted(data["by_day"]), ["2026-09-10", "2026-09-11"])
        self.assertEqual(data["by_day"]["2026-09-10"]["output"], 7)

    def test_session_rows_split_by_model_for_reconciliation(self):
        data = usage_report.summarize([self.session], self.table)
        row = data["sessions"][0]
        self.assertEqual(sorted(row["by_model"]), ["claude-opus-5", "claude-sonnet-5"])
        self.assertEqual(row["by_model"]["claude-opus-5"]["output"], 14)
        self.assertEqual(row["by_model"]["claude-sonnet-5"]["cache_creation"], 13)
        self.assertTrue(row["started"].startswith("2026-09-10T23:59"))

    def test_zero_token_records_are_skipped_without_a_warning(self):
        path = self.fixture.session("syn", [
            assistant_line("s_1", "<synthetic>", "2026-09-11T02:00:00.000Z"),
            assistant_line("s_2", "claude-opus-5", "2026-09-11T02:01:00.000Z",
                           output_tokens=1)])
        session = usage_report.read_session(path, table=self.table)
        self.assertEqual(len(session.main_records), 1)
        self.assertEqual(self.warnings, [])
        self.assertEqual(self.table.unknown_models, [])

    def test_a_parent_cycle_still_lands_every_dispatch_in_a_tier(self):
        self.fixture.dispatch("sess", "x1", {"spawnDepth": 2, "parentAgentId": "x2",
                                             "model": "opus"}, [
            assistant_line("x_1", "claude-opus-5", "2026-09-11T03:00:00.000Z",
                           agent_id="x1", output_tokens=4)])
        self.fixture.dispatch("sess", "x2", {"spawnDepth": 2, "parentAgentId": "x1",
                                             "model": "opus"}, [
            assistant_line("x_2", "claude-opus-5", "2026-09-11T03:01:00.000Z",
                           agent_id="x2", output_tokens=6)])
        session = usage_report.read_session(self.fixture.project / "sess.jsonl",
                                            table=self.table)
        data = usage_report.summarize([session], self.table)
        self.assertEqual(data["by_requested_tier"]["opus"]["output"], 10)
        self.assert_reconciles(data)

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "--projects-dir", str(self.fixture.root),
             "--prices", str(self.prices), "--all"] + list(args),
            capture_output=True, text=True, env={"PYTHONDONTWRITEBYTECODE": "1",
                                                 "PATH": "/usr/bin:/bin"})

    def test_report_prints_every_table(self):
        proc = self.run_cli("report")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for title in ("By model (served)", "By requested tier", "By day (UTC)",
                      "Sessions (by $ est)", "Dispatches (by $ est"):
            self.assertIn(title, proc.stdout)
        self.assertIn("list-price estimate: $", proc.stdout)
        self.assertIn("(not a bill)", proc.stdout)
        self.assertIn("implementer +1", proc.stdout)
        flat = self.run_cli("report", "--flat")
        self.assertIn("scout", flat.stdout)
        self.assertNotIn("implementer +1", flat.stdout)

    def test_report_json_is_the_summary_data(self):
        report = self.run_cli("report", "--json")
        summary = self.run_cli("summary", "--json")
        self.assertEqual(report.returncode, 0, report.stderr)
        self.assertEqual(json.loads(report.stdout), json.loads(summary.stdout))
        self.assertIn("by_day", json.loads(report.stdout))

    def test_report_top_and_since(self):
        self.fixture.session("other", [
            assistant_line("o_1", "claude-opus-5", "2026-09-12T00:00:00.000Z",
                           output_tokens=1)])
        top = self.run_cli("report", "--top", "1")
        self.assertIn("1 more not shown", top.stdout)
        every = self.run_cli("report", "--top", "0")
        self.assertNotIn("more not shown", every.stdout)
        since = self.run_cli("report", "--since", "2026-09-12")
        self.assertIn("sessions: 1 ", since.stdout)
        by_day = since.stdout.split("By day (UTC)")[1].split("Sessions")[0]
        self.assertNotIn("2026-09-11", by_day)

    def test_report_refuses_a_negative_top(self):
        proc = self.run_cli("report", "--top", "-1")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("--top wants 0 or more", proc.stderr)
        self.assertEqual(proc.stdout, "")


class ShippedPriceTableTests(unittest.TestCase):
    def test_table_is_versioned_and_covers_the_observed_models(self):
        table = usage_report.PriceTable.load(SHIPPED_PRICES, warn=lambda m: None)
        self.assertTrue(table.version)
        self.assertTrue(table.retrieved)
        self.assertEqual(table.base, "claude-opus-5")
        self.assertTrue(table.canonical(table.default_model))
        # every model id observed in the local transcripts, plus the tier
        # aliases the meta files use
        for model in ("claude-opus-5-5", "claude-sonnet-5-5",
                      "claude-opus-5", "claude-sonnet-5", "claude-fable-5-1",
                      "claude-fable-5-2", "claude-haiku-5-5",
                      "claude-fable-5", "claude-opus-4-7", "claude-opus-4-8",
                      "claude-haiku-4-5-20251001", "opus", "sonnet", "fable",
                      "haiku"):
            key, prices, known = table.prices_for(model)
            self.assertTrue(known, model)
            for price_class in usage_report.PRICE_CLASSES:
                self.assertGreater(prices[price_class], 0, (model, price_class))


# The pricing page's own figures, per 1M tokens, as fetched 2026-10-02 from
# https://platform.claude.com/docs/en/about-claude/pricing:
# (input, output, cache_write_5m, cache_write_1h, cache_read).
CITED_PRICES = {
    "claude-opus-5-5": (4.0, 20.0, 5.0, 8.0, 0.2),
    "claude-sonnet-5-5": (2.0, 10.0, 2.5, 4.0, 0.2),
    "claude-fable-5-1": (10.0, 50.0, 12.5, 20.0, 0.25),
    "claude-fable-5": (10.0, 50.0, 12.5, 20.0, 1.0),
    # added from the same page, fetched 2026-12-20; Haiku 5.5 at its tier for
    # prompts up to 100,000 tokens (the test records' prompts are 13,000)
    "claude-fable-5-2": (8.0, 40.0, 10.0, 16.0, 0.2),
    "claude-haiku-5-5": (0.1, 0.5, 0.125, 0.2, 0.01),
}
# Haiku 5.5's prices for a prompt over 100,000 tokens, from the same page.
HAIKU_5_5_LONG = (0.5, 2.5, 0.625, 1.0, 0.05)


class ShippedPriceRatesTests(unittest.TestCase):
    """The shipped table prices the cited models at the page's rates."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fixture = Fixture(self.tmp.name)
        self.warnings = []
        self.table = usage_report.PriceTable.load(SHIPPED_PRICES,
                                                  warn=self.warnings.append)

    def test_table_records_its_source(self):
        self.assertEqual(self.table.data["source"],
                         "https://platform.claude.com/docs/en/about-claude/pricing")
        self.assertEqual(self.table.retrieved, "2026-10-02")

    def test_cited_models_price_at_the_page_rates(self):
        lines = [assistant_line("msg_%d" % i, model, "2026-10-01T00:00:%02d.000Z" % i,
                                input_tokens=1000, output_tokens=2000,
                                cache_5m=3000, cache_1h=4000, cache_read=5000)
                 for i, model in enumerate(sorted(CITED_PRICES))]
        session = usage_report.read_session(self.fixture.session("sess", lines),
                                            table=self.table)
        self.assertEqual(self.warnings, [])
        by_model = {r.model: r for r in session.all_records()}
        self.assertEqual(sorted(by_model), sorted(CITED_PRICES))
        for model, (inp, out, w5m, w1h, read) in CITED_PRICES.items():
            record = by_model[model]
            self.assertTrue(record.model_known, model)
            self.assertEqual(record.price_key, model)
            expected = (1000 * inp + 2000 * out + 3000 * w5m + 4000 * w1h
                        + 5000 * read) / 1e6
            self.assertAlmostEqual(record.cost_usd, expected, msg=model)
        data = usage_report.summarize([session], self.table)
        self.assertEqual(sorted(data["by_model"]), sorted(CITED_PRICES))
        self.assertEqual(data["warnings"], [])

    def test_haiku_5_5_over_100k_prompt_tokens_pays_the_long_context_prices(self):
        # prompt = input + cache reads + cache writes = 100,001: over the line
        lines = [assistant_line("msg_long", "claude-haiku-5-5", "2026-10-01T00:00:01.000Z",
                                input_tokens=1, output_tokens=2000, cache_5m=30000,
                                cache_1h=20000, cache_read=50000),
                 assistant_line("msg_short", "claude-haiku-5-5", "2026-10-01T00:00:02.000Z",
                                input_tokens=0, output_tokens=2000, cache_5m=30000,
                                cache_1h=20000, cache_read=50000)]
        session = usage_report.read_session(self.fixture.session("sess", lines),
                                            table=self.table)
        by_id = {r.message_id: r for r in session.all_records()}
        inp, out, w5m, w1h, read = HAIKU_5_5_LONG
        self.assertAlmostEqual(by_id["msg_long"].cost_usd,
                               (1 * inp + 2000 * out + 30000 * w5m + 20000 * w1h
                                + 50000 * read) / 1e6)
        inp, out, w5m, w1h, read = CITED_PRICES["claude-haiku-5-5"]
        self.assertAlmostEqual(by_id["msg_short"].cost_usd,
                               (2000 * out + 30000 * w5m + 20000 * w1h + 50000 * read) / 1e6)
        # Opus-equivalent tokens follow the same tier
        self.assertAlmostEqual(by_id["msg_long"].opus_equivalent_tokens,
                               1 * 0.5 / 5.0 + 2000 * 2.5 / 25.0 + 30000 * 0.625 / 6.25
                               + 20000 * 1.0 / 10.0 + 50000 * 0.05 / 0.5)
        self.assertEqual(self.warnings, [])

    def test_unknown_model_is_flagged_not_priced_as_a_known_one(self):
        path = self.fixture.session("sess", [
            assistant_line("msg_1", "claude-opus-9-9", "2026-10-01T00:00:01.000Z",
                           input_tokens=1000),
            assistant_line("msg_2", "claude-opus-5-5", "2026-10-01T00:00:02.000Z",
                           input_tokens=1000)])
        session = usage_report.read_session(path, table=self.table)
        self.assertEqual(self.table.unknown_models, ["claude-opus-9-9"])
        self.assertEqual(len(self.warnings), 1)
        self.assertIn("claude-opus-9-9", self.warnings[0])
        data = usage_report.summarize([session], self.table)
        bucket = usage_report.UNKNOWN_PREFIX + "claude-opus-9-9"
        self.assertEqual(sorted(data["by_model"]), ["claude-opus-5-5", bucket])
        self.assertEqual(data["by_model"]["claude-opus-5-5"]["input"], 1000)
        self.assertTrue(any("claude-opus-9-9" in w for w in data["warnings"]))
        # the total still counts it, at the default model's price
        self.assertGreater(data["by_model"][bucket]["cost_usd"], 0)


if __name__ == "__main__":
    unittest.main()
