"""Real processes and real time: racing acquirers, grant-or-timeout under a release,
signals inside a locked section, signal latency, a real reading command.

Each process runs the script through driver.py, which fixes the VRAM reading and can
lengthen every locked save so that, without the lock, critical sections would overlap.
Every wait is bounded in seconds; the whole file runs in about 20 s.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import Case, driver, gs, real_dir  # noqa: E402


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gs-proc-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def state(self, d):
        return json.loads(Path(d, "state.json").read_text())

    def run1(self, d, *args, **env):
        p = driver([args[0], "--dir", d, "--json"] + list(args[1:]), **env)
        out, err = p.communicate(timeout=30)
        return p.returncode, (json.loads(out) if out.strip() else {"stderr": err})

    def race(self, d, mode, vram, n=6, delay=0.15):
        barrier = self.tmp / f"go-{time.monotonic_ns()}"
        procs = [driver(["acquire", "--dir", d, "--holder", f"r{i}", "--purpose", "race",
                         "--mode", mode, "--vram", vram, "--est-min", 5, "--timeout", 0],
                        GS_SAVE_DELAY=delay, GS_BARRIER=barrier) for i in range(n)]
        time.sleep(0.4)  # every racer is loaded and spinning on the barrier
        barrier.write_text("go")
        codes = []
        for p in procs:
            p.communicate(timeout=60)
            codes.append(p.returncode)
        return codes


class Race(Tmp):
    def test_exclusive_race(self):
        for rnd in range(3):
            with self.subTest(round=rnd):
                d = real_dir(self.tmp / f"x{rnd}")
                codes = self.race(d, "exclusive", 1000)
                self.assertEqual(sorted(codes), [0, 3, 3, 3, 3, 3])
                st = self.state(d)
                self.assertEqual(len(st["holds"]), 1)
                self.assertEqual(st["tickets"], [])

    def test_shared_race_fits(self):
        d = real_dir(self.tmp / "s")
        codes = self.race(d, "shared", 8000)
        self.assertEqual(sorted(codes), [0, 0, 3, 3, 3, 3])
        st = self.state(d)
        self.assertLessEqual(sum(h["vram_mib"] for h in st["holds"]), 24000 - 1024)


class GrantOrTimeout(Tmp):
    def test_release_beside_timeouts(self):
        """A release lands while three acquirers' timeouts end: every hold left is claimed
        by an acquirer that exited 0, every acquirer that exited 3 left nothing behind."""
        for rnd in range(4):
            with self.subTest(round=rnd):
                d = real_dir(self.tmp / f"g{rnd}")
                self.assertEqual(self.run1(d, "acquire", "--holder", "owner", "--purpose", "p",
                                           "--mode", "exclusive", "--vram", 1000, "--est-min",
                                           5, "--timeout", 0)[0], 0)
                procs = [driver(["acquire", "--dir", d, "--json", "--holder", f"w{i}",
                                 "--purpose", "p", "--mode", "exclusive", "--vram", 1000,
                                 "--est-min", 5, "--timeout", 0.8, "--poll", 0.1])
                         for i in range(3)]
                time.sleep(0.5 + 0.1 * rnd)
                self.assertEqual(self.run1(d, "release", "--holder", "owner")[0], 0)
                result = {}
                for i, p in enumerate(procs):
                    out, _ = p.communicate(timeout=30)
                    result[f"w{i}"] = (p.returncode, json.loads(out))
                st = self.state(d)
                winners = [h for h, (c, _) in result.items() if c == 0]
                self.assertLessEqual(len(winners), 1)
                self.assertEqual(sorted(h["holder"] for h in st["holds"]), winners)
                for h in st["holds"]:
                    self.assertTrue(h["claimed"])
                self.assertEqual(st["tickets"], [])
                for h, (c, _) in result.items():
                    self.assertIn(c, (0, 3))


class Signals(Tmp):
    def setup_waiter(self):
        d = real_dir(self.tmp / f"s{time.monotonic_ns()}")
        self.run1(d, "request", "--holder", "a", "--purpose", "p", "--mode", "exclusive",
                  "--vram", 1000, "--est-min", 5)
        code, data = self.run1(d, "request", "--holder", "b", "--purpose", "p", "--mode",
                               "exclusive", "--vram", 1000, "--est-min", 5)
        self.assertEqual(code, 3)
        return d, data["ticket"]["id"]

    def test_signal_inside_locked_section(self):
        """The signal arrives while a save is under way: masked, then acted on; the ticket
        is cancelled and the process exits 128+n, never hanging on its own lock."""
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            with self.subTest(sig=sig.name):
                d, tid = self.setup_waiter()
                marker = self.tmp / f"in-{sig.name}"
                p = driver(["wait", "--dir", d, "--ticket", tid, "--timeout", 30, "--poll", 30],
                           GS_SAVE_DELAY=0.5, GS_SAVE_MARKER=marker)
                end = time.monotonic() + 60
                while not marker.exists() and time.monotonic() < end:
                    time.sleep(0.01)
                self.assertTrue(marker.exists())
                p.send_signal(sig)
                try:
                    p.communicate(timeout=30)
                except Exception:
                    p.kill()
                    p.communicate()
                    self.fail("the waiter did not exit within 30 s of the signal")
                self.assertEqual(p.returncode, 128 + sig)
                self.assertEqual(self.state(d)["tickets"], [])

    def signal_in_save(self, d, args, sig=signal.SIGTERM):
        """Run args through the driver, signal it inside its first locked save."""
        marker = self.tmp / f"in-{time.monotonic_ns()}"
        p = driver(args, GS_SAVE_DELAY=0.5, GS_SAVE_MARKER=marker)
        end = time.monotonic() + 60
        while not marker.exists() and time.monotonic() < end:
            time.sleep(0.01)
        self.assertTrue(marker.exists())
        p.send_signal(sig)
        out, err = p.communicate(timeout=30)
        return p.returncode, out + err

    def test_signal_on_a_claimed_hold_keeps_it(self):
        """A repeated wait on a hold already yours: a signal ends the wait, not the hold."""
        d = real_dir(self.tmp / "claimed")
        code, data = self.run1(d, "request", "--holder", "a", "--purpose", "p", "--mode",
                               "exclusive", "--vram", 1000, "--est-min", 5)
        self.assertEqual(code, 0)
        hid = data["hold"]["id"]
        code, out = self.signal_in_save(d, ["wait", "--dir", d, "--ticket", hid,
                                            "--timeout", 5])
        self.assertEqual(code, 143)
        self.assertIn("kept", out)
        self.assertEqual([h["id"] for h in self.state(d)["holds"]], [hid])

    def test_signal_during_the_granting_wait(self):
        """The wait's section grants (or claims) the hold, a signal lands inside it: the
        hold was never reported, so it is released."""
        d = real_dir(self.tmp / "granting")
        self.run1(d, "request", "--holder", "a", "--purpose", "p", "--mode", "exclusive",
                  "--vram", 1000, "--est-min", 5)
        tid = self.run1(d, "request", "--holder", "b", "--purpose", "p", "--mode",
                        "exclusive", "--vram", 1000, "--est-min", 5)[1]["ticket"]["id"]
        self.assertEqual(self.run1(d, "release", "--holder", "a")[0], 0)
        code, out = self.signal_in_save(d, ["wait", "--dir", d, "--ticket", tid,
                                            "--timeout", 5, "--poll", 0.1])
        self.assertEqual(code, 143)
        st = self.state(d)
        self.assertEqual((st["holds"], st["tickets"]), ([], []))

    def test_signal_during_an_immediate_grant(self):
        d = real_dir(self.tmp / "immediate")
        code, out = self.signal_in_save(d, ["acquire", "--dir", d, "--holder", "a",
                                            "--purpose", "p", "--mode", "exclusive",
                                            "--vram", 1000, "--est-min", 5, "--timeout", 5])
        self.assertEqual(code, 143)
        self.assertIn("released before it was used", out)
        self.assertEqual(self.state(d)["holds"], [])

    def test_signal_during_a_granting_request(self):
        d = real_dir(self.tmp / "request")
        code, out = self.signal_in_save(d, ["request", "--dir", d, "--holder", "a",
                                            "--purpose", "p", "--mode", "exclusive",
                                            "--vram", 1000, "--est-min", 5])
        self.assertEqual(code, 143)
        self.assertIn("released before it was used", out)
        self.assertEqual(self.state(d)["holds"], [])

    def test_signal_latency_while_sleeping(self):
        """Signalled in a 30 s nap between polls, the waiter acts within seconds. The signal
        goes once the ticket shows a poll after its request: the handlers were set before
        the request, and the waiter is in (or entering) its nap, never still starting."""
        d = real_dir(self.tmp / "lat")
        self.run1(d, "request", "--holder", "a", "--purpose", "p", "--mode", "exclusive",
                  "--vram", 1000, "--est-min", 5)
        p = driver(["acquire", "--dir", d, "--holder", "b", "--purpose", "p", "--mode",
                    "exclusive", "--vram", 1000, "--est-min", 5, "--timeout", 60, "--poll", 30])
        self.addCleanup(p.wait, 5)
        self.addCleanup(lambda: p.poll() is None and p.kill())

        def polled():
            try:
                tickets = self.state(d)["tickets"]
            except (OSError, ValueError):  # mid-replace: read again
                return False
            return any(t["holder"] == "b" and t["polled_bt"] != t["requested_bt"]
                       for t in tickets)
        end = time.monotonic() + 60
        while not polled() and time.monotonic() < end:
            time.sleep(0.01)
        self.assertTrue(polled(), "the waiter never polled after its request")
        t0 = time.monotonic()
        p.send_signal(signal.SIGTERM)
        try:
            p.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            self.fail("the waiter slept through the signal")
        # well under the 30 s nap, with room for a loaded host
        self.assertLess(time.monotonic() - t0, 10)
        self.assertEqual(p.returncode, 143)
        self.assertEqual(self.state(d)["tickets"], [])


class RealReading(Case):
    """The reading through a real subprocess (a stand-in for nvidia-smi), outside the lock."""

    def test_reading_command_runs_outside_the_lock(self):
        fake = self.tmp / "smi.py"
        fake.write_text("print('700, 24000')\n")
        self.write_config({"smi_cmd": [sys.executable, "-I", str(fake)],
                           "apps_cmd": [sys.executable, "-I", "-c", "raise SystemExit(1)"]})
        gs.HOST = gs.Host()
        gs.HOST.boot_id = lambda: self.host.boot
        seen = []
        real = gs.subprocess.Popen

        def spy(*a, **kw):
            seen.append(gs.LOCK_HELD)
            return real(*a, **kw)
        gs.subprocess.Popen = spy
        self.addCleanup(setattr, gs.subprocess, "Popen", real)
        code, data = self.j("status")
        self.assertEqual(code, 0)
        self.assertEqual(data["reading"]["used"], 700)
        self.assertFalse(data["reading"]["sighted"])
        self.assertEqual(self.req("a", "shared", 1000)[0], 0)
        self.assertTrue(seen)
        self.assertFalse(any(seen))


class WedgedReading(Case):
    """A reading command that hangs, with a grandchild holding its output open, ends
    within the read timeout plus the short kill wait: it never hangs the caller."""

    def test_wedged_reading_is_bounded(self):
        import threading
        wedge = self.tmp / "wedge.py"
        wedge.write_text("import subprocess, sys, time\n"
                         "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
                         "time.sleep(30)\n")
        cfg = dict(gs.DEFAULTS, smi_cmd=[sys.executable, "-I", str(wedge)])
        real_host, real_timeout = gs.HOST, gs.READ_TIMEOUT_S
        gs.HOST, gs.READ_TIMEOUT_S = gs.Host(), 1
        self.addCleanup(setattr, gs, "READ_TIMEOUT_S", real_timeout)
        self.addCleanup(setattr, gs, "HOST", real_host)
        out = {}
        t = threading.Thread(target=lambda: out.update(r=gs.take_reading(cfg)), daemon=True)
        t0 = time.monotonic()
        t.start()
        t.join(8)
        self.assertFalse(t.is_alive(), "the reading hung past its bound")
        self.assertLess(time.monotonic() - t0, 5)
        self.assertIn("VRAM reading failed", out["r"]["error"])


if __name__ == "__main__":
    unittest.main()
