"""Backfill at the head's priority (08ad D12): a later ticket of the waiting head's priority
may be granted past a head that waits for memory, when it can run now and is --preemptible or
ends, by its --est-min, before the head's expected start; never once the head has waited
backfill_stop_min; never past a head blocked by an exclusive hold, the gate, a failed reading
or the clean-card test. A preemptible backfilled hold is asked to yield (11) only when the
head would then fit; one that overruns its promise is flagged once, and nothing is stopped.
Also the hold cap's reason (08ad D4's low 12), which changes no yield.

In-process on the fake host of helpers.py, on its injected boot-time clock; invented figures
on a card of 24000 MiB with a reserve of 1000 (a cap of 23000). Each check has a mutant in
test_mutants.py.
"""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import Case, gs  # noqa: E402

LONG = ("--lease", 3600, "--ttl", 1800)  # holds and tickets that outlive the test's minutes


class Setup(Case):
    config = {"reserve_mib": 1000}

    def renew(self, holder):
        return self.j("renew", "--holder", holder)[0]

    def end_of(self, holder):
        h = self.holds()[holder]
        return h["granted_bt"] + h["est_min"] * 60

    def big_hold_and_head(self, a_vram=15000, a_est=30, head_vram=10000):
        """a holds a_vram; b, the head, needs head_vram and does not fit beside it."""
        self.assertEqual(self.req("a", "shared", a_vram, a_est, *LONG)[0], 0)
        self.assertEqual(self.req("b", "shared", head_vram, 30, *LONG)[0], 3)
        return self.tickets()["b"]["id"]

    def unservable_head(self):
        """An app no hold owns uses 16000: an 8000 head c cannot fit even with a (4000) gone,
        so it has no expected start."""
        h = self.host
        h.add_proc(1, 0, 1)
        h.add_proc(200, 1, 10)
        h.apps, h.used = [[200, 16000]], 16512
        self.assertEqual(self.req("a", "shared", 4000, 30, *LONG)[0], 0)
        self.assertEqual(self.req("c", "shared", 8000, 30, *LONG)[0], 3)

    def poll(self, holder):
        """A wait --timeout 0 on holder's ticket: it polls the ticket and runs a grant pass."""
        return self.j("wait", "--ticket", self.tickets()[holder]["id"], "--timeout", 0)[0]


class Grant(Setup):
    def test_small_same_priority_ending_before_eta_granted(self):
        b = self.big_hold_and_head()
        self.host.advance(60)
        self.assertEqual(self.req("c", "shared", 1000, 10, *LONG)[0], 0)
        c = self.holds()["c"]
        self.assertEqual(c["backfill_for"], b)
        self.assertEqual(c["backfill_by_bt"], self.end_of("a"))
        self.assertIn("b", self.tickets())
        self.assertNotIn("head_since_bt", c)

    def test_lower_priority_never_backfills(self):
        """The head runs at priority 5 beside a priority-0 hold, so the gate lets a
        priority-0 ticket start; it fits and is preemptible, yet it never passes the
        higher-priority head."""
        self.assertEqual(self.req("a", "shared", 15000, 30, *LONG)[0], 0)
        self.assertEqual(self.req("b", "shared", 10000, 30, "--priority", 5, *LONG)[0], 3)
        self.assertEqual(self.req("c", "shared", 1000, 10, "--preemptible", *LONG)[0], 3)
        self.assertIn("c", self.tickets())

    def test_too_long_not_preemptible_waits(self):
        self.big_hold_and_head()
        self.assertEqual(self.req("c", "shared", 1000, 60, *LONG)[0], 3)
        self.assertIn("c", self.tickets())

    def test_preemptible_backfills_without_eta(self):
        self.unservable_head()
        self.assertEqual(self.req("d", "shared", 1000, 600, "--preemptible", *LONG)[0], 0)
        d = self.holds()["d"]
        self.assertEqual(d["backfill_for"], self.tickets()["c"]["id"])
        self.assertIsNone(d["backfill_by_bt"])
        out = self.gs("status")[1]
        self.assertEqual(out.count("preemptible"), 1, out)  # the flag once, not twice

    def test_does_not_fit_not_granted_scan_goes_on(self):
        self.big_hold_and_head()
        self.assertEqual(self.req("c", "shared", 9000, 10, *LONG)[0], 3)
        self.assertEqual(self.req("d", "shared", 1000, 10, *LONG)[0], 0)
        self.assertIn("c", self.tickets())
        self.assertIn("d", self.holds())


class Stop(Setup):
    def test_no_backfill_after_stop_min(self):
        self.big_hold_and_head(a_est=120)
        self.host.advance(20 * 60)
        self.assertEqual(self.poll("b"), 3)
        self.host.advance(10 * 60)  # the head has waited 30 min, backfill_stop_min
        self.assertEqual(self.req("c", "shared", 1000, 10, *LONG)[0], 3)
        self.assertIn("c", self.tickets())

    def test_zero_turns_backfill_off(self):
        self.write_config({"backfill_stop_min": 0})
        self.big_hold_and_head()
        self.assertEqual(self.req("c", "shared", 1000, 10, *LONG)[0], 3)
        self.assertEqual(self.req("d", "shared", 1000, 10, "--preemptible", *LONG)[0], 3)

    def test_head_since_kept_when_bumped(self):
        """A higher arrival takes the head and leaves; the head's clock is unchanged."""
        self.big_hold_and_head(a_est=120)
        since = self.tickets()["b"]["head_since_bt"]
        self.host.advance(300)
        self.assertEqual(self.req("h", "shared", 10000, 30, "--priority", 5, *LONG)[0], 3)
        self.assertEqual(self.tickets()["b"]["head_since_bt"], since)
        self.host.advance(300)
        self.assertEqual(self.j("release", "--ticket", self.tickets()["h"]["id"])[0], 0)
        self.assertEqual(self.poll("b"), 3)
        self.assertEqual(self.tickets()["b"]["head_since_bt"], since)

    def test_bounds(self):
        self.write_config({"backfill_stop_min": -1})
        self.assertEqual(self.j("status")[0], 8)
        self.write_config({"backfill_stop_min": 1441})
        self.assertEqual(self.j("status")[0], 8)


class Eta(Setup):
    def test_eta_is_earliest_sufficient_end(self):
        """a (8000, 20 min) and b (8000, 60 min): either leaving lets the 10000 head fit, so
        it is expected at a's end."""
        self.assertEqual(self.req("a", "shared", 8000, 20, *LONG)[0], 0)
        self.assertEqual(self.req("b", "shared", 8000, 60, *LONG)[0], 0)
        self.assertEqual(self.req("c", "shared", 10000, 30, *LONG)[0], 3)
        self.assertEqual(self.req("d", "shared", 1000, 10, *LONG)[0], 0)
        self.assertEqual(self.holds()["d"]["backfill_by_bt"], self.end_of("a"))

    def test_exclusive_head_eta_is_last_end(self):
        self.assertEqual(self.req("a", "shared", 1000, 20, *LONG)[0], 0)
        self.assertEqual(self.req("b", "shared", 1000, 60, *LONG)[0], 0)
        self.assertEqual(self.req("x", "exclusive", 1000, 30, *LONG)[0], 3)
        self.assertEqual(self.req("d", "shared", 1000, 40, *LONG)[0], 0)
        self.assertEqual(self.holds()["d"]["backfill_by_bt"], self.end_of("b"))

    def test_overrun_hold_blocks_time_backfill(self):
        self.big_hold_and_head(a_est=10)
        self.host.advance(15 * 60)  # a is past its end: the head's expected start is past
        self.assertEqual(self.req("c", "shared", 1000, 1, *LONG)[0], 3)
        self.assertIn("c", self.tickets())

    def test_unservable_head_only_preemptible(self):
        self.unservable_head()
        self.assertEqual(self.req("d", "shared", 1000, 1, *LONG)[0], 3)
        self.assertEqual(self.req("e", "shared", 1000, 1, "--preemptible", *LONG)[0], 0)
        self.assertIn("d", self.tickets())

    def test_preemptible_backfill_counts_as_leaving_now_exclusive(self):
        """a (20 min) holds; exclusive x waits; preemptible d (600 min) is backfilled. d
        counts as leaving now, so x is expected at a's end, and e (500 min, not
        preemptible) is not backfilled. When a leaves, d is asked (11), and once it yields x
        starts."""
        self.assertEqual(self.req("a", "shared", 1000, 20, *LONG)[0], 0)
        self.assertEqual(self.req("x", "exclusive", 1000, 30, *LONG)[0], 3)
        self.assertEqual(self.req("d", "shared", 1000, 600, "--preemptible", *LONG)[0], 0)
        self.assertEqual(self.req("e", "shared", 1000, 500, *LONG)[0], 3)
        self.assertIn("e", self.tickets())
        self.host.advance(21 * 60)
        self.assertEqual(self.j("release", "--holder", "a", "--verify-timeout", 0)[0], 0)
        self.assertEqual(self.renew("d"), 11)
        self.assertEqual(self.j("release", "--holder", "d", "--verify-timeout", 0)[0], 0)
        self.assertIn("x", self.holds())  # granted at d's release

    def test_preemptible_backfill_counts_as_leaving_now_shared(self):
        """a (4000, 20 min) holds; b (20000) waits for a; preemptible d (4000, 600 min) is
        backfilled, so b now needs a and d gone. d counts as leaving now, so b is expected
        at a's end, and e (5000, 500 min) is not backfilled. When a leaves, d is asked (11),
        and once it yields b starts."""
        self.assertEqual(self.req("a", "shared", 4000, 20, *LONG)[0], 0)
        self.assertEqual(self.req("b", "shared", 20000, 30, *LONG)[0], 3)
        self.assertEqual(self.req("d", "shared", 4000, 600, "--preemptible", *LONG)[0], 0)
        self.assertEqual(self.req("e", "shared", 5000, 500, *LONG)[0], 3)
        self.assertIn("e", self.tickets())
        self.host.advance(21 * 60)
        self.assertEqual(self.j("release", "--holder", "a", "--verify-timeout", 0)[0], 0)
        self.assertEqual(self.renew("d"), 11)
        self.assertEqual(self.j("release", "--holder", "d", "--verify-timeout", 0)[0], 0)
        self.assertIn("b", self.holds())  # granted at d's release

    def unaccounted_case(self, sighted):
        """a (4000, ends at 10 min) and b (4000, ends at 60 min) hold, their 8000 unaccounted
        (blind, or sighted with their jobs not attached). H (12000) fits once a leaves, since
        a's memory leaves U with it: its expected start is a's end, so c (2000, 40 min) would
        delay it and is not backfilled."""
        h = self.host
        if sighted:
            h.add_proc(1, 0, 1)
            h.add_proc(300, 1, 10)
            h.add_proc(301, 1, 11)
            h.apps = []
        self.assertEqual(self.req("a", "shared", 4000, 10, *LONG)[0], 0)
        self.assertEqual(self.req("b", "shared", 4000, 60, *LONG)[0], 0)
        h.used = 8512
        if sighted:
            h.apps = [[300, 4000], [301, 4000]]
        self.assertEqual(self.req("H", "shared", 12000, 30, *LONG)[0], 3)
        self.assertEqual(self.req("c", "shared", 2000, 40, *LONG)[0], 3)
        self.assertIn("c", self.tickets())
        self.assertEqual(self.req("d", "shared", 2000, 5, *LONG)[0], 0)  # ends before a does
        self.assertEqual(self.holds()["d"]["backfill_by_bt"], self.end_of("a"))

    def test_eta_counts_unaccounted_memory_leaving_blind(self):
        self.unaccounted_case(sighted=False)

    def test_eta_counts_unaccounted_memory_leaving_sighted(self):
        self.unaccounted_case(sighted=True)

    def test_measured_only_head_has_no_eta(self):
        """a (budget 4000) uses 16000, which the charges miss (hold_use sees nothing): the
        8000 head c passes the accounting and fails only the measured guard, so its start
        waits on memory no estimate covers, and a short non-preemptible d is not granted."""
        h = self.host
        h.add_proc(1, 0, 1)
        h.add_proc(100, 1, 50)
        h.add_proc(101, 100, 51)
        h.apps, h.used = [], 512
        self.assertEqual(self.req("a", "shared", 4000, 30, *LONG)[0], 0)
        self.assertEqual(self.req("b", "shared", 8000, 30, *LONG)[0], 0)
        st = self.state()
        st["holds"][0]["pids"] = [{"pid": 100, "start_ticks": 50}]
        Path(self.dir, "state.json").write_text(json.dumps(st))
        h.apps, h.used = [[101, 16000]], 16512
        with mock.patch.object(gs, "hold_use", lambda *a: {}):
            code, out, _ = self.gs("request", "--holder", "c", "--purpose", "test", "--mode",
                                   "shared", "--vram", 8000, "--est-min", 30, *LONG)
            self.assertEqual(code, 3)
            self.assertIn("measured:", out)
            self.assertEqual(self.req("d", "shared", 1000, 1, *LONG)[0], 3)
        self.assertIn("d", self.tickets())


class Head(Setup):
    def test_clean_head_no_backfill(self):
        self.assertEqual(self.req("a", "shared", 1000, 30, *LONG)[0], 0)
        self.assertEqual(self.req("x", "exclusive", 1000, 30, "--clean", *LONG)[0], 3)
        self.assertEqual(self.req("d", "shared", 1000, 10, "--preemptible", *LONG)[0], 3)

    def test_gated_exclusive_head_reason_is_the_gate(self):
        """An exclusive head beside a higher-priority hold waits on the gate (kind "gate"), not
        for the holds to end, so it is never backfilled past."""
        self.assertEqual(self.req("p5", "shared", 1000, 30, "--priority", 5, *LONG)[0], 0)
        code, out, _ = self.gs("request", "--holder", "x", "--purpose", "test", "--mode",
                               "exclusive", "--vram", 1000, "--est-min", 30, *LONG)
        self.assertEqual(code, 3)
        self.assertIn("head of the queue waits: a higher-priority hold is running", out)
        cfg = gs.load_config(self.dir)[0]
        st, reading = gs.load_state(self.dir), gs.take_reading(cfg)
        x = self.tickets()["x"]
        self.assertEqual(gs.why_not_kind(x, st["holds"], 0, 0, reading, cfg, {})[0], "gate")

    def test_exclusive_hold_no_backfill(self):
        self.assertEqual(self.req("a", "exclusive", 1000, 30, *LONG)[0], 0)
        self.assertEqual(self.req("b", "shared", 1000, 30, *LONG)[0], 3)
        self.assertEqual(self.req("c", "shared", 1000, 1, "--preemptible", *LONG)[0], 3)

    def test_gated_head_no_backfill(self):
        self.assertEqual(self.req("p5", "shared", 1000, 30, "--priority", 5, *LONG)[0], 0)
        self.assertEqual(self.req("x", "exclusive", 1000, 30, *LONG)[0], 3)
        self.assertEqual(self.req("c", "shared", 1000, 1, "--preemptible", *LONG)[0], 3)
        code, out, _ = self.gs("status")
        self.assertIn("gated: a higher-priority hold is running", out)


class Yield(Setup):
    def backfilled(self):
        """a (15000) holds; b (17000) waits; c (7000, preemptible) is backfilled beside a."""
        b = self.big_hold_and_head(head_vram=17000)
        self.assertEqual(self.req("c", "shared", 7000, 600, "--preemptible", *LONG)[0], 0)
        self.assertEqual(self.holds()["c"]["backfill_for"], b)
        return b

    def test_backfilled_preemptible_gets_11_from_equal_head(self):
        """With a gone, b fits once c leaves (17000 ≤ 23000), not beside it (24000)."""
        b = self.backfilled()
        self.assertEqual(self.j("release", "--holder", "a", "--verify-timeout", 0)[0], 0)
        self.assertIn("b", self.tickets())
        code, data = self.j("renew", "--holder", "c")
        self.assertEqual(code, 11)
        self.assertEqual(data["head"], b)
        self.assertIn("which your hold was backfilled ahead of",
                      self.gs("renew", "--holder", "c")[1])

    def test_fresh_backfill_not_asked_while_blockers_remain(self):
        """a still blocks b: without c b would still not fit, so c gets no 11 (it gets 10,
        as every hold in the way of a head that does not fit)."""
        self.backfilled()
        self.assertEqual(self.renew("c"), 10)
        self.assertEqual(self.renew("a"), 10)

    def test_exclusive_head_backfill_not_asked_while_others_hold(self):
        """a (shared, long) holds; the exclusive x waits; preemptible d is backfilled past it.
        While a holds, d leaving would not start x: d gets 0, a 10. Once a is gone, d gets
        11."""
        self.assertEqual(self.req("a", "shared", 1000, 120, *LONG)[0], 0)
        self.assertEqual(self.req("x", "exclusive", 1000, 30, *LONG)[0], 3)
        self.assertEqual(self.req("d", "shared", 1000, 600, "--preemptible", *LONG)[0], 0)
        self.assertEqual(self.holds()["d"]["backfill_for"], self.tickets()["x"]["id"])
        self.assertEqual(self.renew("d"), 0)
        self.assertEqual(self.renew("a"), 10)
        self.assertEqual(self.j("release", "--holder", "a", "--verify-timeout", 0)[0], 0)
        self.assertEqual(self.renew("d"), 11)

    def test_higher_arrival_starts_beside_backfilled_when_fits(self):
        self.big_hold_and_head()
        self.assertEqual(self.req("c", "shared", 1000, 10, *LONG)[0], 0)
        self.assertEqual(self.req("h", "shared", 2000, 30, "--priority", 5, *LONG)[0], 0)

    def test_higher_arrival_preempts_backfilled(self):
        self.backfilled()
        self.assertEqual(self.req("h", "shared", 8000, 30, "--priority", 5, "--preempt",
                                  *LONG)[0], 3)
        self.assertEqual(self.renew("c"), 11)
        self.assertEqual(self.renew("a"), 10)


class Overrun(Setup):
    def test_overran_flagged_once(self):
        b = self.big_hold_and_head()
        self.assertEqual(self.req("c", "shared", 1000, 10, *LONG)[0], 0)
        by = self.holds()["c"]["backfill_by_bt"]
        self.host.advance(1000)
        self.assertEqual(self.poll("b"), 3)
        self.assertNotIn("backfill overran", self.gs("status")[1])
        self.host.advance(by - self.host.bt + 60)  # past the promised start; b still waits
        cfg = gs.load_config(self.dir)[0]
        counts = []
        for _ in range(2):
            _, ev = gs.transact(self.dir, cfg, gs.take_reading(cfg), lambda ctx: None)
            counts.append([e for e in ev if e[0] == "backfill-overran"])
        self.assertEqual([len(c) for c in counts], [1, 0])
        self.assertEqual(counts[0][0][3], f"delays {b}")
        self.assertTrue(self.holds()["c"]["overran_notified"])
        code, out, _ = self.gs("status")
        self.assertIn(f"backfill overran: delays {b}", out)
        self.assertIn(f"backfilled ahead of {b} to end by ", out)
        self.assertEqual(self.j("status")[1]["backfill_overran"],
                         {self.holds()["c"]["id"]: b})
        code, out, _ = self.gs("renew", "--holder", "c")
        self.assertIn("warning: backfill overran", out)
        self.assertIn("c", self.holds())  # nothing is stopped


class HoldsCap(Setup):
    """08ad D4's low 12: at HOLDS_MAX the head's reason is the cap, and which holds renew
    asks to yield is what it would be without the cap."""

    def fill(self, first_vram):
        self.assertEqual(self.req("a", "shared", 0, 30, *LONG)[0], 0)
        tmpl = self.holds()["a"]
        st = self.state()
        st["holds"] = [dict(tmpl, id=f"g-{i:016x}", holder=f"h{i}", seq=st["seq"] + i + 1,
                            vram_mib=first_vram if i == 0 else 0)
                       for i in range(gs.HOLDS_MAX)]
        st["seq"] += gs.HOLDS_MAX
        Path(self.dir, "state.json").write_text(json.dumps(st))

    def codes(self):
        cfg = gs.load_config(self.dir)[0]
        return gs.asked_to_yield(gs.load_state(self.dir), gs.take_reading(cfg), cfg)[1]

    def check(self, first_vram, vram, want):
        self.fill(first_vram)
        code, out, _ = self.gs("request", "--holder", "z", "--purpose", "test", "--mode",
                               "shared", "--vram", vram, "--est-min", 30, *LONG)
        self.assertEqual(code, 3)
        self.assertIn(f"head of the queue waits: the hold cap is reached ({gs.HOLDS_MAX} "
                      "holds): nothing more is granted until one ends", out)
        capped = self.codes()
        with mock.patch.object(gs, "HOLDS_MAX", gs.HOLDS_MAX + 1):
            uncapped = self.codes()
        self.assertEqual(capped, uncapped)
        self.assertEqual(sorted(set(capped.values())), want)

    def test_cap_reason_for_a_head_that_fits_asks_no_one(self):
        self.check(0, 1000, [])

    def test_cap_reason_for_a_head_that_does_not_fit_asks_the_same(self):
        self.check(22000, 5000, [10])


if __name__ == "__main__":
    unittest.main()
