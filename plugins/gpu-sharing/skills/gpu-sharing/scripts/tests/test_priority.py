"""Priority: strict order across priorities, the priority gate on co-running, and the
"behind N higher-priority tickets" line.

Priority is strict: a lower-priority ticket never runs while a higher-priority one waits,
even when it would fit, and never starts beside a running hold of higher priority (the
gate). The line counts only the tickets ahead with a strictly higher priority, and gains
"and M higher-priority holds running", in `status` and in a timed-out wait. In-process on the fake host of helpers.py;
invented figures on a card of 24000 MiB. Each check has a mutant in test_mutants.py.
"""
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import Case  # noqa: E402
from helpers import gs as GS  # noqa: E402


class Strict(Case):
    def test_later_higher_granted_first(self):
        """A higher-priority ticket filed later is granted before an earlier lower one."""
        self.req("a", "exclusive")
        self.assertEqual(self.req("b", "exclusive")[0], 3)
        self.assertEqual(self.req("c", "exclusive", 1000, 30, "--priority", 5)[0], 3)
        self.j("release", "--holder", "a")
        self.assertEqual(set(self.holds()), {"c"})
        self.assertIn("b", self.tickets())

    def test_lower_fit_waits_behind_higher_head(self):
        """A priority-5 shared head waits for memory; a later priority-0 ticket that would
        fit stays queued, on its own request and on every later grant pass."""
        self.assertEqual(self.req("a", "shared", 18000)[0], 0)
        self.assertEqual(self.req("b", "shared", 6000, 30, "--priority", 5)[0], 3)
        self.assertEqual(self.req("c", "shared", 1000)[0], 3)
        self.assertEqual(self.j("renew", "--holder", "a")[0], 10)  # b, at the head, waits on a (protocol.md § Yield)
        self.assertEqual(set(self.holds()), {"a"})
        self.assertEqual(set(self.tickets()), {"b", "c"})


class Status(Case):
    def queue(self):
        """a holds the card; b (5), c (3), d (1) and e (1) wait, filed in that order."""
        self.req("a", "exclusive")
        ids = {}
        for holder, prio in (("b", 5), ("c", 3), ("d", 1), ("e", 1)):
            code, data = self.req(holder, "exclusive", 1000, 30, "--priority", prio)
            self.assertEqual(code, 3)
            ids[holder] = data["ticket"]["id"]
        return ids

    def test_behind_count_counts_only_higher(self):
        """Two higher and one equal ahead: behind 2, in the lines and in --json."""
        ids = self.queue()
        code, out, _ = self.gs("status", "--id", ids["e"])
        self.assertEqual(code, 0)
        self.assertIn("behind 2 higher-priority tickets", out)
        self.assertNotIn("behind 3", out)
        code, data = self.j("status")
        self.assertEqual(code, 0)
        self.assertEqual(data["behind"], {ids["b"]: 0, ids["c"]: 1, ids["d"]: 2, ids["e"]: 2})

    def test_no_line_at_the_top_priority(self):
        ids = self.queue()
        code, out, _ = self.gs("status", "--id", ids["b"])
        self.assertEqual(code, 0)
        self.assertNotIn("higher-priority", out)

    def test_timed_out_wait_says_behind(self):
        ids = self.queue()
        code, out, _ = self.gs("wait", "--ticket", ids["e"], "--timeout", 1, "--poll", 0.2)
        self.assertEqual(code, 3)
        self.assertIn("behind 2 higher-priority tickets", out)
        code, data = self.j("wait", "--ticket", ids["c"], "--timeout", 1, "--poll", 0.2)
        self.assertEqual(code, 3)
        self.assertEqual(data["behind"], 1)


GATE = "a higher-priority hold is running ({}, {}): starts when it ends"


class Gate(Case):
    """The priority gate: no ticket is granted beside a hold of higher priority, server
    holds included; equal priority shares, and a higher priority starts beside lower holds,
    when memory fits."""

    def hold_id(self, holder):
        return self.holds()[holder]["id"]

    def test_lower_not_started_beside_higher_hold(self):
        """A priority-5 shared hold; a priority-0 ticket that fits stays queued with the
        gate's reason."""
        self.assertEqual(self.req("a", "shared", 1000, 30, "--priority", 5)[0], 0)
        code, out, _ = self.gs("request", "--holder", "b", "--purpose", "test", "--mode",
                               "shared", "--vram", 1000, "--est-min", 30)
        self.assertEqual(code, 3)
        self.assertEqual(set(self.holds()), {"a"})
        self.assertIn("head of the queue waits: " + GATE.format(self.hold_id("a"), "a"), out)

    def test_higher_starts_beside_lower_when_fits(self):
        self.assertEqual(self.req("a", "shared", 1000)[0], 0)
        self.assertEqual(self.req("b", "shared", 1000, 30, "--priority", 5)[0], 0)
        self.assertEqual(set(self.holds()), {"a", "b"})

    def test_same_priority_shares(self):
        self.assertEqual(self.req("a", "shared", 1000, 30, "--priority", 3)[0], 0)
        self.assertEqual(self.req("b", "shared", 1000, 30, "--priority", 3)[0], 0)
        self.assertEqual(set(self.holds()), {"a", "b"})

    def test_gate_lifts_when_higher_releases(self):
        self.assertEqual(self.req("a", "shared", 1000, 30, "--priority", 5)[0], 0)
        code, data = self.req("b", "shared", 1000)
        self.assertEqual(code, 3)
        self.assertEqual(self.j("release", "--holder", "a", "--verify-timeout", 0)[0], 0)
        code, data = self.j("wait", "--ticket", data["ticket"]["id"], "--timeout", 1,
                            "--poll", 0.2)
        self.assertEqual(code, 0)
        self.assertEqual(set(self.holds()), {"b"})

    def test_gated_head_stops_the_walk(self):
        """A gated priority-1 head: a later priority-1 ticket that fits is gated by the same
        hold and stays queued; the walk's stop itself is the shared break that Strict pins."""
        self.assertEqual(self.req("a", "shared", 1000, 30, "--priority", 5)[0], 0)
        self.assertEqual(self.req("b", "shared", 1000, 30, "--priority", 1)[0], 3)
        self.assertEqual(self.req("c", "shared", 1000, 30, "--priority", 1)[0], 3)
        self.assertEqual(self.j("renew", "--holder", "a")[0], 0)
        self.assertEqual(set(self.holds()), {"a"})
        self.assertEqual(set(self.tickets()), {"b", "c"})

    def test_status_names_the_gating_hold(self):
        """status names the hold that gates a ticket, its behind line counts it, and the
        --json behind_holds field and a timed-out wait carry the same count."""
        self.assertEqual(self.req("a", "shared", 1000, 30, "--priority", 5)[0], 0)
        self.assertEqual(self.req("x", "shared", 1000, 30, "--priority", 7)[0], 0)
        code, data = self.req("b", "shared", 1000)
        self.assertEqual(code, 3)
        tid = data["ticket"]["id"]
        code, out, _ = self.gs("status")
        self.assertEqual(code, 0)
        self.assertIn("gated: " + GATE.format(self.hold_id("x"), "x"), out)
        self.assertIn("behind 2 higher-priority holds running", out)
        self.assertEqual(self.j("status")[1]["behind_holds"], {tid: 2})
        code, out, _ = self.gs("wait", "--ticket", tid, "--timeout", 1, "--poll", 0.2)
        self.assertEqual(code, 3)
        self.assertIn("behind 2 higher-priority holds running", out)

    def test_behind_line_counts_tickets_and_holds(self):
        """Behind a higher-priority ticket and a higher-priority hold: both counts."""
        self.assertEqual(self.req("a", "exclusive", 1000, 30, "--priority", 5)[0], 0)
        self.assertEqual(self.req("b", "exclusive", 1000, 30, "--priority", 3)[0], 3)
        code, data = self.req("c", "exclusive", 1000, 30, "--priority", 1)
        self.assertEqual(code, 3)
        code, out, _ = self.gs("status", "--id", data["ticket"]["id"])
        self.assertIn("behind 1 higher-priority ticket and 1 higher-priority hold running", out)

    def test_server_hold_gates(self):
        """A priority-5 hold with a server field and an idle probe_result keeps a
        priority-0 ticket that fits queued."""
        self.assertEqual(self.req("llm", "shared", 1000, 30, "--priority", 5)[0], 0)
        st = self.state()
        st["holds"][0].update(server="llm", probe_result="idle")
        Path(self.dir, "state.json").write_text(json.dumps(st))
        self.assertEqual(self.req("b", "shared", 1000)[0], 3)
        self.assertEqual(set(self.holds()), {"llm"})

    def test_hold_without_priority_counts_as_zero(self):
        """A hold with no stored priority gates nothing at 0 and gates a lower ticket."""
        reading = {"measured": False, "ok": True, "sighted": False, "used": 0,
                   "total": 24000, "error": None, "apps": []}
        cfg = {"reserve_mib": 0, "idle_floor_mib": 0}
        h = {"id": "g-1", "holder": "a", "mode": "shared", "vram_mib": 1000}
        t = {"mode": "shared", "vram_mib": 1000, "priority": 0}
        self.assertIsNone(GS.why_not(t, [h], 0, 0, reading, cfg, {}))
        t["priority"] = -1
        self.assertEqual(GS.why_not(t, [h], 0, 0, reading, cfg, {}),
                         GATE.format("g-1", "a"))


if __name__ == "__main__":
    unittest.main()
