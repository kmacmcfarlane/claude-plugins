"""Yield and preemption: renew's exits 10 and 11, the head's blockers and the what-if, the
unservable flag, the preemption-ignored flag, and the cost note.

renew asks a hold in the way of the head (the first ticket in queue order whose
dependencies are met) to yield, only when the head would then fit: 10, or 11 when the head
carries --preempt at a strictly higher priority and the hold is --preemptible. A hold of a
higher priority than the head is never asked. In-process on the fake host of helpers.py;
invented figures on a card of 24000 MiB with a reserve of 1000 (a cap of 23000). Each check
has a mutant in test_mutants.py.
"""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import Case, gs  # noqa: E402


class Setup(Case):
    config = {"reserve_mib": 1000}

    def renew(self, holder):
        return self.j("renew", "--holder", holder)[0]

    def attach_state(self, pids):
        """Record {holder: [(pid, start)]} on the holds straight in the state."""
        st = self.state()
        for x in st["holds"]:
            if x["holder"] in pids:
                x["pids"] = [{"pid": p, "start_ticks": s} for p, s in pids[x["holder"]]]
        Path(self.dir, "state.json").write_text(json.dumps(st))

    def blockers(self):
        """gpu_share.blockers on the state as it stands, with a fresh reading."""
        cfg = gs.load_config(self.dir)[0]
        st = gs.load_state(self.dir)
        head, B = gs.blockers(st, gs.take_reading(cfg), cfg)
        return head, sorted(h["holder"] for h in B)


class Yield(Setup):
    def test_holder_blocking_head_gets_10(self):
        self.assertEqual(self.req("a", "exclusive")[0], 0)
        self.assertEqual(self.req("b", "exclusive")[0], 3)
        code, data = self.j("renew", "--holder", "a")
        self.assertEqual(code, 10)
        self.assertEqual(data["yield"], 10)
        self.assertEqual(data["head"], self.tickets()["b"]["id"])
        code, out, _ = self.gs("renew", "--holder", "a")
        self.assertIn("could run if you released", out)
        self.assertIn("renewed", out)

    def test_two_coholders_exclusive_head_both_10(self):
        self.assertEqual(self.req("a", "shared", 1000)[0], 0)
        self.assertEqual(self.req("b", "shared", 1000)[0], 0)
        self.assertEqual(self.req("c", "exclusive", 1000)[0], 3)
        self.assertEqual(self.renew("a"), 10)
        self.assertEqual(self.renew("b"), 10)

    def test_shared_head_behind_exclusive_hold(self):
        self.assertEqual(self.req("a", "exclusive", 1000)[0], 0)
        self.assertEqual(self.req("b", "shared", 1000)[0], 3)
        self.assertEqual(self.renew("a"), 10)
        self.assertEqual(self.blockers()[1], ["a"])

    def test_measured_guard_failure_gives_0(self):
        """a (budget 4000) uses 16000, b holds 8000: a 8000 head passes the accounting the
        charges miss (hold_use sees nothing) and fails only the measured guard → nobody."""
        h = self.host
        h.add_proc(1, 0, 1)
        h.add_proc(100, 1, 50)
        h.add_proc(101, 100, 51)
        h.apps, h.used = [], 512
        self.assertEqual(self.req("a", "shared", 4000)[0], 0)
        self.assertEqual(self.req("b", "shared", 8000)[0], 0)
        self.attach_state({"a": [(100, 50)]})
        h.apps, h.used = [[101, 16000]], 16512
        with mock.patch.object(gs, "hold_use", lambda *a: {}):
            code, out, _ = self.gs("request", "--holder", "c", "--purpose", "test", "--mode",
                                   "shared", "--vram", 8000, "--est-min", 30)
            self.assertEqual(code, 3)
            self.assertIn("measured:", out)
            self.assertEqual(self.renew("a"), 0)
            self.assertEqual(self.renew("b"), 0)

    def unservable_setup(self):
        """An app no hold owns uses 16000 from before a's grant: a 8000 head cannot fit even
        with a (4000) gone, 16000 + 8000 > 23000."""
        h = self.host
        h.add_proc(1, 0, 1)
        h.add_proc(200, 1, 10)
        h.apps, h.used = [[200, 16000]], 16512
        self.assertEqual(self.req("a", "shared", 4000)[0], 0)
        self.assertEqual(self.holds()["a"]["u_at_grant"], 16000)
        return self.gs("request", "--holder", "c", "--purpose", "test", "--mode", "shared",
                       "--vram", 8000, "--est-min", 30)

    def test_no_yield_for_head_that_cannot_run(self):
        code, out, _ = self.unservable_setup()
        self.assertEqual(code, 3)
        self.assertEqual(self.renew("a"), 0)
        self.assertEqual(self.blockers()[1], [])
        self.assertIn("warning: unservable: ticket", out)
        code, out, _ = self.gs("status")
        self.assertIn("  unservable: ticket", out)
        self.assertTrue(self.j("status")[1]["unservable"])

    def test_app_server_memory_not_permanent(self):
        """Sighted: training (10000, its child using 10000) and the sampler (6000) were
        granted while the app server held 500; the server now renders for the sampler at
        6500 (U 6500). An exclusive 18000 head fits once both leave, by U at their grants
        (500 + 18000 ≤ 23000), though not by the live U: both get 10, no unservable flag."""
        h = self.host
        h.add_proc(1, 0, 1)
        h.add_proc(100, 1, 50)
        h.add_proc(101, 100, 51)
        h.add_proc(300, 1, 20)  # the app server, no hold's descendant
        h.apps, h.used = [[300, 500]], 1012
        self.assertEqual(self.req("training", "shared", 10000)[0], 0)
        self.attach_state({"training": [(100, 50)]})
        h.apps, h.used = [[101, 10000], [300, 500]], 11012
        self.assertEqual(self.req("sampler", "shared", 6000)[0], 0)
        self.assertEqual(self.holds()["sampler"]["u_at_grant"], 500)
        h.apps, h.used = [[101, 10000], [300, 6500]], 17012
        code, out, _ = self.gs("request", "--holder", "x", "--purpose", "test", "--mode",
                               "exclusive", "--vram", 18000, "--est-min", 30)
        self.assertEqual(code, 3)
        self.assertNotIn("unservable", out)
        self.assertEqual(self.renew("training"), 10)
        self.assertEqual(self.renew("sampler"), 10)
        self.assertNotIn("unservable", self.gs("status")[1])

    def test_dependency_blocked_ticket_raises_nothing(self):
        """The only ticket waits --after a's own hold: it holds no place, asks nothing."""
        self.assertEqual(self.req("a", "exclusive")[0], 0)
        a = self.holds()["a"]["id"]
        self.assertEqual(self.req("b", "exclusive", 1000, 30, "--after", a)[0], 3)
        self.assertEqual(self.renew("a"), 0)
        self.assertIsNone(self.blockers()[0])

    def test_higher_hold_not_asked_to_yield_for_lower_head(self):
        """A priority-5 hold of 15000 blocks a priority-0 10000 head (by memory and by the
        gate): 0, though it would fit once a leaves."""
        self.assertEqual(self.req("a", "shared", 15000, 30, "--priority", 5)[0], 0)
        self.assertEqual(self.req("b", "shared", 10000)[0], 3)
        self.assertEqual(self.blockers()[1], ["a"])
        self.assertEqual(self.renew("a"), 0)

    def test_gated_exclusive_head_asks_no_one(self):
        """An exclusive priority-5 head beside a priority-9 hold and a priority-5 hold: the
        priority-9 hold gates it, so the priority-5 hold yielding would leave the card idle
        while it runs: no codes."""
        self.assertEqual(self.req("p5", "shared", 1000, 30, "--priority", 5)[0], 0)
        self.assertEqual(self.req("p9", "shared", 1000, 30, "--priority", 9)[0], 0)
        self.assertEqual(self.req("x", "exclusive", 1000, 30, "--priority", 5)[0], 3)
        self.assertEqual(self.blockers()[1], [])
        self.assertEqual(self.renew("p5"), 0)
        self.assertEqual(self.renew("p9"), 0)
        self.assertEqual(self.j("status")[1]["yield"], {})

    def test_whatif_uses_charges(self):
        """A priority-0 8000 head gated by a priority-5 hold (4000), beside a priority-0
        hold a over its budget (4000, using 16000; not in B): with the priority-5 hold gone
        a still counts 16000, and 16000 + 8000 > 23000, though on budgets 4000 + 8000 would
        fit; so B is not blocking."""
        h = self.host
        h.add_proc(1, 0, 1)
        h.add_proc(100, 1, 50)
        h.add_proc(101, 100, 51)
        h.apps, h.used = [], 512
        self.assertEqual(self.req("a", "shared", 4000)[0], 0)
        self.assertEqual(self.req("p5", "shared", 4000, 30, "--priority", 5)[0], 0)
        self.attach_state({"a": [(100, 50)]})
        h.apps, h.used = [[101, 16000]], 16512
        code, out, _ = self.gs("request", "--holder", "c", "--purpose", "test", "--mode",
                               "shared", "--vram", 8000, "--est-min", 30)
        self.assertEqual(code, 3)
        self.assertIn("a higher-priority hold is running", out)
        head, B = self.blockers()
        self.assertEqual(head["holder"], "c")
        self.assertEqual(B, [])


class Preempt(Setup):
    def setup(self, head_prio=5, preemptible=True):
        """a (priority 0, 15000) holds; b (head_prio, 10000, --preempt) does not fit."""
        extra = ("--preemptible",) if preemptible else ()
        self.assertEqual(self.req("a", "shared", 15000, 30, "--lease", 3600, *extra)[0], 0)
        code, _ = self.req("b", "shared", 10000, 30, "--priority", head_prio, "--preempt",
                           "--ttl", 1800)
        self.assertEqual(code, 3)
        self.assertTrue(self.tickets()["b"]["preempt"])

    def test_preempt_higher_preemptible_gets_11(self):
        self.setup()
        code, data = self.j("renew", "--holder", "a")
        self.assertEqual(code, 11)
        self.assertIn("asks you to yield", self.gs("renew", "--holder", "a")[1])
        self.assertIn("preempt_since_bt", self.holds()["a"])

    def test_equal_priority_gets_10(self):
        self.setup(head_prio=0)
        self.assertEqual(self.renew("a"), 10)
        self.assertNotIn("preempt_since_bt", self.holds()["a"])

    def test_non_preemptible_gets_10(self):
        self.setup(preemptible=False)
        self.assertEqual(self.renew("a"), 10)

    def test_flag_clears_when_ticket_gone(self):
        self.setup()
        self.assertEqual(self.renew("a"), 11)
        self.assertIn("preempt_since_bt", self.holds()["a"])
        self.assertEqual(self.j("release", "--ticket", self.tickets()["b"]["id"])[0], 0)
        self.assertEqual(self.renew("a"), 0)  # its sweep finds the condition lapsed
        self.assertNotIn("preempt_since_bt", self.holds()["a"])

    def test_ignored_after_grace(self):
        self.write_config({"preempt_grace_min": 1})
        self.setup()
        self.assertEqual(self.renew("a"), 11)
        since = self.holds()["a"]["preempt_since_bt"]
        self.host.advance(30)
        self.assertNotIn("PREEMPTION IGNORED", self.gs("status")[1])
        self.host.advance(40)
        self.assertEqual(self.renew("a"), 11)
        self.assertEqual(self.holds()["a"]["preempt_since_bt"], since)  # kept, not restarted
        code, out, _ = self.gs("status")
        self.assertIn("PREEMPTION IGNORED: asked to yield 1 min ago", out)
        self.assertEqual(self.j("status")[1]["preemption_ignored"], [self.holds()["a"]["id"]])


class CostNote(Setup):
    def test_shared_grant_prints_cost_note(self):
        self.assertEqual(self.req("a", "shared", 1000, 30, "--cost-note",
                                  "co-running slows me 2x")[0], 0)
        code, out, _ = self.gs("request", "--holder", "b", "--purpose", "test", "--mode",
                               "shared", "--vram", 1000, "--est-min", 30)
        self.assertEqual(code, 0)
        self.assertIn("beside a: co-running slows me 2x", out)
        self.assertIn("cost note: co-running slows me 2x", self.gs("status")[1])
        self.assertEqual(self.holds()["a"]["cost_note"], "co-running slows me 2x")


class Options(Setup):
    def test_run_id_refuses_the_yield_options(self):
        self.assertEqual(self.req("a", "exclusive")[0], 0)
        a = self.holds()["a"]["id"]
        for opt in (("--preempt",), ("--preemptible",), ("--cost-note", "x")):
            self.assertEqual(self.j("run", "--id", a, *opt, "--", "true")[0], 2, opt)

    def test_bad_stored_field_refused(self):
        self.assertEqual(self.req("a", "exclusive", 1000, 30, "--preemptible")[0], 0)
        st = self.state()
        st["holds"][0]["preemptible"] = "yes"
        Path(self.dir, "state.json").write_text(json.dumps(st))
        self.assertEqual(self.renew("a"), 8)

    def test_grace_bounds(self):
        self.write_config({"preempt_grace_min": 0})
        self.assertEqual(self.j("status")[0], 8)


if __name__ == "__main__":
    unittest.main()
