"""Clean-measurement slots and report-only release verification.

In-process on the injected clock and fake /proc and reading (helpers.FakeHost), except the
last class, which runs real processes in real time. Each check has a mutant in
test_mutants.py. Invented figures, card of 24000 MiB, idle floor 512 MiB.
"""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import Case, driver, gs, real_dir  # noqa: E402

STATE_KEYS = {"format", "boot_id", "instance", "seq", "holds", "tickets", "freed_bt",
              "ended", "outcomes", "written_ino", "written_mtime_ns", "gen", "foreign_bt"}


class Clean(Case):
    def resident(self, mib=3000):
        """An app no hold accounts for, sighted: the card is not idle."""
        self.host.add_proc(1, 0, 1)
        self.host.add_proc(500, 1, 80)
        self.host.apps, self.host.used = [[500, mib]], 512 + mib

    def test_clean_granted_on_a_card_inspect_calls_idle(self):
        self.host.apps, self.host.used = [], 612  # within the slack, as inspect judges
        self.assertEqual(self.j("inspect")[1]["verdict"], "idle")
        self.assertEqual(self.req("m", "exclusive", 1000, 30, "--clean")[0], 0)
        self.assertTrue(self.holds()["m"]["clean"])

    def test_clean_waits_behind_a_hold_then_is_granted(self):
        self.req("a", "exclusive", 8000)
        code, data = self.req("m", "exclusive", 1000, 30, "--clean")
        self.assertEqual(code, 3)
        self.host.advance(1)
        self.j("release", "--holder", "a", "--verify-timeout", 0)
        self.host.advance(1)
        self.assertEqual(self.gs("wait", "--ticket", data["ticket"]["id"], "--timeout", 0)[0], 0)

    def test_clean_waits_while_a_released_holds_memory_settles(self):
        """Just after a release the memory may still be leaving: the clean head waits (for
        at most CLEAN_SETTLE_S), not ended."""
        self.req("a", "exclusive", 8000)
        tid = self.req("m", "exclusive", 1000, 30, "--clean")[1]["ticket"]["id"]
        self.host.used = 8512
        self.j("release", "--holder", "a", "--verify-timeout", 0)
        self.host.advance(5)
        code, out, _ = self.gs("wait", "--ticket", tid, "--timeout", 0)
        self.assertEqual(code, 3)
        self.assertIn("clean: waits until the card is idle", out)

    def test_clean_head_that_cannot_clear_ends_and_frees_the_queue(self):
        self.req("a", "exclusive", 8000)
        tid = self.req("m", "exclusive", 1000, 30, "--clean")[1]["ticket"]["id"]
        sid = self.req("s", "shared", 2000)[1]["ticket"]["id"]
        self.resident()  # a's job is gone, but an app no hold owns stays resident
        self.j("release", "--holder", "a", "--verify-timeout", 0)
        self.host.advance(gs.CLEAN_SETTLE_S + 1)
        self.assertEqual(self.gs("wait", "--ticket", sid, "--timeout", 0)[0], 0)
        code, out, err = self.gs("wait", "--ticket", tid, "--timeout", 0)
        self.assertEqual(code, 7)
        self.assertIn("the card is not idle with no holds: free the resident app (see inspect)",
                      out + err)

    def test_clean_request_on_a_non_idle_card_ends_at_once(self):
        self.resident()
        code, data = self.req("m", "exclusive", 1000, 30, "--clean")
        self.assertEqual(code, 7)
        self.assertIn("free the resident app", data["ended"])
        self.assertEqual(self.state()["tickets"], [])

    def test_plain_exclusive_is_granted_on_a_non_idle_card(self):
        self.resident()
        self.assertEqual(self.req("m", "exclusive", 1000)[0], 0)
        self.assertFalse(self.holds()["m"]["clean"])

    def test_clean_needs_exclusive(self):
        self.assertEqual(self.req("m", "shared", 1000, 30, "--clean")[0], 2)
        self.assertEqual(self.state()["tickets"], [])

    def test_clean_refused_without_a_reading(self):
        self.write_config({"measure": False, "total_mib": 24000})
        self.assertEqual(self.req("m", "exclusive", 1000, 30, "--clean")[0], 7)

    def test_clean_shown_in_status(self):
        self.req("m", "exclusive", 1000, 30, "--clean")
        self.assertIn("exclusive clean", self.gs("status")[1])

    def test_run_id_takes_no_clean(self):
        self.req("m", "exclusive")
        hid = self.holds()["m"]["id"]
        self.assertEqual(self.j("run", "--id", hid, "--clean", "--", "true")[0], 2)

    def test_bad_clean_value_in_state_refused(self):
        self.req("m", "exclusive")
        st = self.state()
        st["holds"][0]["clean"] = "yes"
        Path(self.dir, "state.json").write_text(json.dumps(st))
        self.assertEqual(self.gs("status")[0], 8)


class StateDir(Case):
    def test_planted_tmp_symlink_never_followed(self):
        victim = self.tmp / "victim"
        victim.write_text("untouched\n")
        os.symlink(victim, Path(self.dir, "state.json.tmp"))
        self.assertEqual(self.req("a", "exclusive")[0], 0)
        self.assertEqual(victim.read_text(), "untouched\n")
        self.assertFalse(Path(self.dir, "state.json").is_symlink())
        self.assertIn("a", self.holds())

    def test_state_dir_below_a_writable_folder_refused(self):
        os.chmod(self.tmp, 0o777)
        self.addCleanup(os.chmod, self.tmp, 0o700)
        code, out, err = self.gs("status")
        self.assertEqual(code, 8)
        self.assertIn("group- or world-writable", out + err)
        self.assertEqual(self.j("inspect")[1]["verdict"], "unknown")

    def test_init_below_a_writable_folder_refused(self):
        open_dir = self.tmp / "open"
        open_dir.mkdir()
        os.chmod(open_dir, 0o777)
        self.addCleanup(os.chmod, open_dir, 0o700)
        d = open_dir / "state"
        code = gs.main(["init", "--dir", str(d)])
        self.assertEqual(code, 8)
        self.assertFalse(d.exists())


class Format(Case):
    def test_state_is_written_as_this_format(self):
        """An older script refuses a state holding clean tickets rather than granting them
        as plain ones: any command rewrites the state at format 2 at least (3 while a
        ticket waits on a dependency; test_deps.Format)."""
        st = self.state()
        st["format"] = 1
        Path(self.dir, "state.json").write_text(json.dumps(st))
        self.req("m", "exclusive", 1000, 30, "--clean")
        self.assertEqual(self.state()["format"], 2)
        self.assertGreaterEqual(gs.FORMAT, 2)


class Measured(Case):
    def test_unaccounted_memory_makes_an_exclusive_request_wait(self):
        h = self.host
        h.add_proc(1, 0, 1)
        h.add_proc(300, 1, 60)  # an app no hold accounts for
        h.apps, h.used = [[300, 21500]], 22012
        self.assertEqual(self.req("x", "exclusive", 2000)[0], 3)
        code, out, _ = self.gs("status")
        self.assertIn("unaccounted 21500 MiB", out)


class Verify(Case):
    """The pilot's shapes on a 24000 MiB card: a trainer whose grandchild lists 17000, and a
    sampler that renders through an app server it did not start (300 MiB resident)."""

    def pilot(self):
        h = self.host
        h.add_proc(1, 0, 1)
        h.add_proc(100, 1, 50)    # the trainer's attached wrapper
        h.add_proc(101, 100, 51)
        h.add_proc(102, 101, 52)  # its grandchild uses the card
        h.add_proc(300, 1, 60)    # the app server, below no hold
        h.add_proc(400, 1, 70)    # the sampler's client, which lists no memory
        h.apps, h.used = [], 512
        self.assertEqual(self.req("trainer", "shared", 18000)[0], 0)
        self.assertEqual(self.j("attach", "--holder", "trainer", "--pid", 100)[0], 0)
        h.apps, h.used = [[102, 17000], [300, 300]], 17812
        self.assertEqual(self.req("sampler", "shared", 2000)[0], 0)
        self.assertEqual(self.holds()["sampler"]["u_at_grant"], 300)
        self.assertEqual(self.j("attach", "--holder", "sampler", "--pid", 400)[0], 0)
        h.apps, h.used = [[102, 17000], [300, 2300]], 19812  # rendering

    def frees_after(self, polls, **change):
        n = {"left": polls}

        def hook(host):
            n["left"] -= 1
            if n["left"] == 0:
                for k, v in change.items():
                    setattr(host, k, v)
        self.host.on_sleep = hook

    def test_app_server_freed_exits_0(self):
        self.pilot()
        self.frees_after(2, apps=[[102, 17000], [300, 300]], used=17812)
        code, data = self.j("release", "--holder", "sampler")
        self.assertEqual(code, 0)
        self.assertEqual(data["verify"], {"result": "freed", "branch": "unaccounted"})

    def test_app_server_not_freed_exits_6_and_records_nothing(self):
        self.pilot()
        code, out, err = self.gs("release", "--holder", "sampler", "--verify-timeout", 20)
        self.assertEqual(code, 6)
        self.assertIn("NOT FREED after 20 s (unaccounted)", out + err)
        self.assertIn("pid 300", out + err)
        self.assertIn("free it at the app level", out + err)
        self.assertNotIn("sampler", self.holds())  # the release stands
        self.assertLessEqual(set(self.state()), STATE_KEYS)  # no leak state
        self.assertEqual(set(self.holds()), {"trainer"})
        self.assertEqual(self.j("status")[1]["unaccounted_mib"], 2300)  # up by 2000

    def test_per_pid_release_by_ancestry(self):
        """A hold whose attached PID's grandchild held 8000: freed when that grandchild
        exits, by the per-PID test."""
        h = self.host
        h.add_proc(1, 0, 1)
        h.add_proc(100, 1, 50)
        h.add_proc(101, 100, 51)
        h.add_proc(102, 101, 52)
        h.apps, h.used = [], 512
        self.req("job", "exclusive", 9000)
        self.j("attach", "--holder", "job", "--pid", 100)
        h.apps, h.used = [[102, 8000]], 8512

        def hook(host):
            host.apps, host.used = [], 512
            host.rm_proc(102)
        h.on_sleep = hook
        code, data = self.j("release", "--holder", "job")
        self.assertEqual(code, 0)
        self.assertEqual(data["verify"]["branch"], "per-pid")

    def test_per_pid_still_listed_exits_6(self):
        h = self.host
        h.add_proc(1, 0, 1)
        h.add_proc(100, 1, 50)
        h.add_proc(102, 100, 52)
        h.apps, h.used = [], 512
        self.req("job", "exclusive", 9000)
        self.j("attach", "--holder", "job", "--pid", 100)
        h.apps, h.used = [[102, 8000]], 8512
        code, out, err = self.gs("release", "--holder", "job", "--verify-timeout", 6)
        self.assertEqual(code, 6)
        self.assertIn("pid 102 job still lists 8000 MiB", out + err)

    def test_blind_never_drops_exits_6_at_its_timeout(self):
        self.req("job", "exclusive", 8000)
        self.host.used = 8512
        start = self.host.bt
        code, data = self.j("release", "--holder", "job", "--verify-timeout", 10)
        self.assertEqual(code, 6)
        self.assertEqual(data["verify"]["branch"], "blind")
        self.assertAlmostEqual(self.host.bt - start, 10, delta=0.01)
        self.assertEqual(self.holds(), {})

    def test_blind_drop_exits_0(self):
        self.req("job", "exclusive", 8000)
        self.host.used = 8512
        self.frees_after(1, used=600)
        self.assertEqual(self.j("release", "--holder", "job")[0], 0)

    def test_unaccounted_test_allows_for_grants_since(self):
        """The server freed its render, but a hold granted during the poll loaded before
        attaching its PID: its budget is allowed for, as in the blind test."""
        self.pilot()
        h = self.host
        h.add_proc(600, 1, 90)
        seen = {}

        def hook(host):
            if seen:
                return
            host.apps, host.used = [[102, 17000], [300, 300]], 17812
            seen["c"] = self.req("c", "shared", 2000)[0]
            host.apps, host.used = [[102, 17000], [300, 300], [600, 1900]], 19712
        h.on_sleep = hook
        code, data = self.j("release", "--holder", "sampler")
        self.assertEqual(seen, {"c": 0})
        self.assertEqual(code, 0, data)

    def test_grant_during_verification_is_allowed_for(self):
        """A hold granted and loaded while the poll runs does not turn a real drop into exit
        6; the nested commands also prove the lock is closed during the poll."""
        self.req("a", "exclusive", 8000)
        self.host.used = 8512
        seen = {}

        def hook(host):
            if seen:
                return
            host.used = 512  # a freed its memory
            seen["status"] = self.gs("status")[0]
            seen["b"] = self.req("b", "exclusive", 6000)[0]
            host.used = 6512  # b loaded
        self.host.on_sleep = hook
        code, data = self.j("release", "--holder", "a")
        self.assertEqual(seen, {"status": 0, "b": 0})
        self.assertEqual(code, 0, data)

    def test_measure_false_is_not_verified(self):
        self.write_config({"measure": False, "total_mib": 24000})
        self.req("a", "exclusive")
        code, data = self.j("release", "--holder", "a")
        self.assertEqual(code, 0)
        self.assertEqual(data["verify"]["result"], "unverified")

    def test_ticket_cancel_is_not_verified(self):
        self.req("a", "exclusive")
        tid = self.req("b", "exclusive")[1]["ticket"]["id"]
        before = self.host.readings
        code, data = self.j("release", "--ticket", tid)
        self.assertEqual(code, 0)
        self.assertNotIn("verify", data)
        self.assertEqual(self.host.readings, before + 1)

    def test_verify_timeout_bounded_before_anything_ends(self):
        self.req("a", "exclusive")
        for v in ("nan", "inf", -1, 3601):
            with self.subTest(v=v):
                self.assertEqual(self.j("release", "--holder", "a", "--verify-timeout", v)[0], 2)
        self.assertIn("a", self.holds())
        self.write_config({"verify_timeout_s": 3601})
        self.assertEqual(self.gs("status")[0], 8)
        self.write_config({"verify_timeout_s": float("nan")})
        self.assertEqual(self.gs("status")[0], 8)


class VerifyRealTime(unittest.TestCase):
    """Real processes: while one release polls, another process's status and acquire run
    at once (the lock is not held), and the grant is allowed for."""

    def test_others_run_during_verification(self):
        tmp = Path(tempfile.mkdtemp(prefix="gs-verify-")).resolve()
        self.addCleanup(shutil.rmtree, tmp, True)
        d = real_dir(tmp)

        def run1(*args, used=512):
            p = driver([args[0], "--dir", d, "--json"] + list(args[1:]), GS_USED=used)
            out, err = p.communicate(timeout=30)
            return p.returncode, (json.loads(out) if out.strip() else {"stderr": err})

        self.assertEqual(run1("acquire", "--holder", "a", "--purpose", "p", "--mode",
                              "exclusive", "--vram", 8000, "--est-min", 5, "--timeout", 0)[0], 0)
        rel = driver(["release", "--dir", d, "--json", "--holder", "a", "--verify-timeout", 6],
                     GS_USED=8512)  # blind, and it never drops
        time.sleep(1.0)
        for args in (("status",), ("acquire", "--holder", "b", "--purpose", "p", "--mode",
                                   "shared", "--vram", 1000, "--est-min", 5, "--timeout", 0)):
            with self.subTest(cmd=args[0]):
                t0 = time.monotonic()
                code, _ = run1(*args, used=8512)
                self.assertEqual(code, 0)
                self.assertLess(time.monotonic() - t0, 2.0)
        self.assertIsNone(rel.poll(), "the release should still be verifying")
        out, _ = rel.communicate(timeout=30)
        self.assertEqual(rel.returncode, 6)
        self.assertEqual(json.loads(out)["verify"]["result"], "not-freed")


if __name__ == "__main__":
    unittest.main()
