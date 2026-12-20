"""Accounting at max(budget, measured use), and `shrink`.

Each hold counts at its charge: the larger of its budget and the memory its processes are
seen using on a sighted reading, its budget alone on a blind one (whose U already counts
every hold's use). `shrink` lowers a hold's budget, never raises it, and runs the grant pass
in the same command. In-process on the fake host of helpers.py; invented figures on a card
of 24000 MiB with a reserve of 1000 (a cap of 23000). Each check has a mutant in
test_mutants.py.
"""
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from unittest import mock  # noqa: E402

from helpers import OTHER_NS, Case, gs  # noqa: E402


class Setup(Case):
    config = {"reserve_mib": 1000}

    def two_holds(self, a_use, a_budget=8000):
        """a (budget a_budget, its attached job's grandchild using a_use) and b (8000,
        using nothing), granted on a quiet card; then the reading shows a's use."""
        h = self.host
        h.add_proc(1, 0, 1)
        h.add_proc(100, 1, 50)   # a's attached process
        h.add_proc(101, 100, 51)  # its child, on the card
        h.apps, h.used = [], 512
        self.assertEqual(self.req("a", "shared", a_budget)[0], 0)
        self.assertEqual(self.req("b", "shared", 8000)[0], 0)
        st = self.state()
        for x in st["holds"]:
            if x["holder"] == "a":
                x["pids"] = [{"pid": 100, "start_ticks": 50}]
        Path(self.dir, "state.json").write_text(json.dumps(st))
        h.apps = [[101, a_use]]
        h.used = a_use + 512

    def charges(self):
        code, data = self.j("status")
        self.assertEqual(code, 0)
        return {x["holder"]: x["charge_mib"] for x in data["holds"]}, data


class Charge(Setup):
    def test_overrun_counted_against_everyone(self):
        """a uses 12000 of its 8000: 12000 + 8000 + 5000 > 23000 is refused, though budgets
        alone (21000) and the measured guard (12000 + 5000) would pass."""
        self.two_holds(12000)
        code, out, _ = self.gs("request", "--holder", "c", "--purpose", "test", "--mode",
                               "shared", "--vram", 5000, "--est-min", 30)
        self.assertEqual(code, 3)
        self.assertNotIn("c", self.holds())
        self.assertIn("does not fit: holds 20000 + unaccounted 0 + 5000 MiB > 23000 MiB", out)

    def test_under_budget_keeps_room(self):
        """a uses 2000 of 8000: it is charged 8000, so 8000 + 8000 + 8000 > 23000 waits."""
        self.two_holds(2000)
        self.assertEqual(self.charges()[0]["a"], 8000)
        self.assertEqual(self.req("c", "shared", 8000)[0], 3)
        self.assertNotIn("c", self.holds())

    def test_blind_counts_budget_only(self):
        """Blind, a's use is in U already: its charge is its budget."""
        self.two_holds(12000)
        self.host.set_ns(OTHER_NS)
        charges, data = self.charges()
        self.assertFalse(data["reading"]["sighted"])
        self.assertEqual(charges, {"a": 8000, "b": 8000})
        self.assertEqual(data["unaccounted_mib"], 12000)
        self.assertNotIn("measured above its", self.gs("status")[1])

    def test_status_shows_charge(self):
        self.two_holds(12000)
        charges, _ = self.charges()
        self.assertEqual(charges, {"a": 12000, "b": 8000})
        code, out, _ = self.gs("status")
        self.assertEqual(code, 0)
        self.assertIn("counts 12000 MiB, measured above its 8000 MiB budget", out)
        self.assertEqual(out.count("measured above its"), 1)

    def test_measured_guard_still_guards(self):
        """The measured guard is kept: charges cover attributed use, so on a consistent
        reading it never decides alone; it still refuses when the charges miss that use
        (here hold_use sees nothing): a (budget 4000) uses 16000, b holds 8000, and a 8000
        request passes 4000 + 8000 + 8000 but not 16000 + 8000 > 23000."""
        self.two_holds(16000, a_budget=4000)
        with mock.patch.object(gs, "hold_use", lambda *a: {}):
            code, out, _ = self.gs("request", "--holder", "c", "--purpose", "test", "--mode",
                                   "shared", "--vram", 8000, "--est-min", 30)
        self.assertEqual(code, 3)
        self.assertIn("measured: 16000 MiB in use above the idle floor + 8000 MiB > 23000 MiB",
                      out)


class Shrink(Setup):
    def test_shrink_lowers_and_grants(self):
        """a and b hold 8000 each on a quiet card; c (8000) waits; a shrinks to 6000 and
        c is granted in the same command."""
        self.two_holds(0)
        self.host.apps = []
        self.assertEqual(self.req("c", "shared", 8000)[0], 3)
        code, data = self.j("shrink", "--holder", "a", "--vram", 6000)
        self.assertEqual(code, 0)
        self.assertEqual(data["hold"]["vram_mib"], 6000)
        self.assertEqual(data["charge_mib"], 6000)
        self.assertEqual(self.holds()["a"]["vram_mib"], 6000)
        self.assertIn("c", self.holds())
        self.assertNotIn("c", self.tickets())

    def test_raise_refused_7(self):
        self.two_holds(0)
        code, data = self.j("shrink", "--holder", "a", "--vram", 9000)
        self.assertEqual(code, 7)
        self.assertEqual(self.holds()["a"]["vram_mib"], 8000)

    def test_same_value_unchanged(self):
        self.two_holds(0)
        code, out, _ = self.gs("shrink", "--holder", "a", "--vram", 8000)
        self.assertEqual(code, 0)
        self.assertIn("unchanged at 8000 MiB", out)
        self.assertEqual(self.holds()["a"]["vram_mib"], 8000)

    def test_negative_is_a_usage_error(self):
        self.two_holds(0)
        self.assertEqual(self.j("shrink", "--holder", "a", "--vram", -1)[0], 2)

    def test_no_hold_exits_5(self):
        self.assertEqual(self.j("shrink", "--holder", "nobody", "--vram", 0)[0], 5)

    def test_below_measured_still_counts_measured(self):
        """a shrinks to 4000 while its job uses 12000: it still counts 12000."""
        self.two_holds(12000)
        code, out, _ = self.gs("shrink", "--holder", "a", "--vram", 4000)
        self.assertEqual(code, 0)
        self.assertIn("to a budget of 4000 MiB; counts 12000 MiB, measured above its budget",
                      out)
        self.assertEqual(self.charges()[0]["a"], 12000)
        self.assertEqual(self.req("c", "shared", 4000)[0], 3)  # 12000 + 8000 + 4000 > 23000


if __name__ == "__main__":
    unittest.main()
