"""Priority: strict order across priorities, and the "behind N higher-priority tickets" line.

Priority is strict: a lower-priority ticket never runs while a higher-priority one waits,
even when it would fit. The line counts only the tickets ahead with a strictly higher
priority, in `status` and in a timed-out wait. In-process on the fake host of helpers.py;
invented figures on a card of 24000 MiB. Each check has a mutant in test_mutants.py.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import Case  # noqa: E402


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
        self.assertEqual(self.j("renew", "--holder", "a")[0], 0)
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


if __name__ == "__main__":
    unittest.main()
