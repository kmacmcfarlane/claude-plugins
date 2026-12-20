"""Real processes: run and run --detach (release on any exit, the EXIT line, crash
reclaim, run --id never releasing), no fork under the lock while a detached job runs, and
kill's signal paths through a pidfd.

run goes through driver.py in a subprocess (real /proc, real time, a fixed reading). kill
runs in-process against real processes, on the real /proc or a fake one that maps a
container's PIDs onto a real host process. Every wait is bounded in seconds.
"""
import hashlib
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
from helpers import Case, INIT, driver, gs, real_dir  # noqa: E402

REQ = ["--purpose", "p", "--mode", "exclusive", "--vram", 1000, "--est-min", 5]


def gone(pid, within=5.0):
    """True once pid has exited (or is a zombie) within the bound."""
    end = time.monotonic() + within
    while time.monotonic() < end:
        try:
            with open(f"/proc/{pid}/stat") as f:
                state = f.read().rsplit(")", 1)[1].split()[0]
        except (OSError, IndexError):
            return True
        if state in ("Z", "X"):
            return True
        time.sleep(0.05)
    return False


class Real(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gs-run-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.d = real_dir(self.tmp)
        self.procs = []

    def tearDown(self):
        for p in self.procs:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)

    def state(self):
        return json.loads(Path(self.d, "state.json").read_text())

    def gs(self, *args, timeout=30):
        p = driver([args[0], "--dir", self.d, "--json"] + list(args[1:]))
        out, err = p.communicate(timeout=timeout)
        return p.returncode, (json.loads(out) if out.strip() else {"stderr": err})

    def start(self, *args):
        p = driver([args[0], "--dir", self.d] + list(args[1:]))
        self.procs.append(p)
        return p

    def sleeper(self, secs=30):
        p = subprocess.Popen(["sleep", str(secs)])
        self.procs.append(p)
        return p

    def wait_attached(self, n, within=60):
        """The hold once n PIDs are attached: the readiness mark of a run, whose handlers
        are set before its acquire. The bound is spent only on a failure."""
        end = time.monotonic() + within
        while time.monotonic() < end:
            holds = self.state()["holds"]
            if holds and len(holds[0]["pids"]) >= n:
                return holds[0]
            time.sleep(0.05)
        self.fail(f"{n} PIDs were never attached")


class Run(Real):
    def test_child_exit_code_and_release(self):
        code, data = self.gs("run", "--holder", "a", *REQ, "--timeout", 5, "--",
                             "sh", "-c", "echo out; exit 3")
        self.assertEqual(code, 3)
        self.assertTrue(data["ran"])
        self.assertEqual(data["meaning"], "the command's own exit code")
        self.assertEqual(self.state()["holds"], [])
        log = Path(data["log"]).read_text()
        self.assertIn("out\n", log)
        self.assertTrue(log.endswith("EXIT 3\n"))

    def test_term_to_the_wrapper_releases_and_writes_exit_143(self):
        p = self.start("run", "--holder", "a", *REQ, "--timeout", 5, "--", "sleep", "30")
        h = self.wait_attached(2)
        roles = {r["role"]: r["pid"] for r in h["pids"]}
        self.assertEqual(roles["wrapper"], p.pid)
        p.send_signal(signal.SIGTERM)
        p.communicate(timeout=60)
        self.assertEqual(p.returncode, 143)
        self.assertTrue(gone(roles["job"]))
        self.assertEqual(self.state()["holds"], [])
        logs = list(Path(self.d, "runs").glob("*.log"))
        self.assertEqual(len(logs), 1)
        self.assertTrue(logs[0].read_text().endswith("EXIT 143\n"))

    def test_not_granted_starts_nothing(self):
        self.assertEqual(self.gs("request", "--holder", "x", *REQ)[0], 0)
        code, data = self.gs("run", "--holder", "a", *REQ, "--timeout", 0, "--", "true")
        self.assertEqual(code, 3)
        self.assertNotIn("ran", data)
        self.assertFalse(Path(self.d, "runs").exists())

    def test_a_command_that_cannot_start_releases(self):
        code, data = self.gs("run", "--holder", "a", *REQ, "--timeout", 5, "--",
                             str(self.tmp / "no-such-command"))
        self.assertEqual(code, 127)
        self.assertEqual(self.state()["holds"], [])

    def test_no_run_log_starts_nothing_and_releases(self):
        Path(self.d, "runs").write_text("not a dir")
        code, data = self.gs("run", "--holder", "a", *REQ, "--timeout", 5, "--", "true")
        self.assertEqual(code, 70)
        self.assertFalse(data["ran"])
        self.assertIn("nothing started", " ".join(data["notes"]))
        self.assertEqual(self.state()["holds"], [])

    def test_usage(self):
        hid = self.gs("request", "--holder", "a", *REQ)[1]["hold"]["id"]
        for args in (["--holder", "b", *REQ, "--timeout", 1, "--"],
                     ["--holder", "b", "--timeout", 1, "--", "true"],
                     ["--id", hid, "--vram", 5, "--", "true"],
                     ["--holder", "b", *REQ, "--timeout", "inf", "--", "true"]):
            with self.subTest(args=args):
                self.assertEqual(self.gs("run", *args)[0], 2)
        self.assertEqual(self.gs("run", "--id", "g-none", "--", "true")[0], 5)


class RunId(Real):
    """A series driver owns one hold across its runs: run --id attaches, runs, detaches,
    and never releases a hold it did not acquire."""

    def test_two_runs_under_the_drivers_hold(self):
        hid = self.gs("request", "--holder", "series", *REQ)[1]["hold"]["id"]
        me = os.getpid()
        self.assertEqual(self.gs("attach", "--id", hid, "--pid", me)[0], 0)
        for i in range(2):
            with self.subTest(run=i):
                code, data = self.gs("run", "--id", hid, "--", "sh", "-c", f"exit {i}")
                self.assertEqual(code, i)
                holds = self.state()["holds"]
                self.assertEqual([h["id"] for h in holds], [hid])
                self.assertEqual([r["pid"] for r in holds[0]["pids"]], [me])

    def test_detached_run_under_the_drivers_hold(self):
        hid = self.gs("request", "--holder", "series", *REQ)[1]["hold"]["id"]
        self.assertEqual(self.gs("attach", "--id", hid, "--pid", os.getpid())[0], 0)
        code, data = self.gs("run", "--id", hid, "--detach", "--", "sleep", "0.5")
        self.assertEqual(code, 0)
        self.assertTrue(gone(data["wrapper"], 10))
        holds = self.state()["holds"]
        self.assertEqual([r["pid"] for r in holds[0]["pids"]], [os.getpid()])

    def test_a_killed_driver_frees_the_hold(self):
        stand_in = self.sleeper()
        hid = self.gs("request", "--holder", "series", *REQ)[1]["hold"]["id"]
        self.assertEqual(self.gs("attach", "--id", hid, "--pid", stand_in.pid)[0], 0)
        self.assertEqual(self.gs("acquire", "--holder", "b", *REQ, "--timeout", 0)[0], 3)
        stand_in.kill()
        stand_in.wait(timeout=5)
        pending = self.gs("status")[1]["pending"]
        self.assertIn({"kind": "reclaimed", "id": hid, "holder": "series", "why": "pids-dead"},
                      pending)
        self.assertEqual(self.gs("acquire", "--holder", "b", *REQ, "--timeout", 0)[0], 0)


class Detach(Real):
    def test_crash_reclaim(self):
        """SIGKILL the detached wrapper and its job by their recorded PIDs: nothing runs a
        finally, yet the next command reclaims the hold on proof of death."""
        code, data = self.gs("run", "--holder", "a", *REQ, "--timeout", 5, "--detach", "--",
                             "sleep", "30")
        self.assertEqual(code, 0)
        pids = {r["role"]: r["pid"] for r in self.state()["holds"][0]["pids"]}
        self.assertEqual(pids, {"wrapper": data["wrapper"], "job": data["job"]})
        self.assertEqual(self.gs("acquire", "--holder", "b", *REQ, "--timeout", 0)[0], 3)
        os.kill(pids["wrapper"], signal.SIGKILL)
        self.assertTrue(gone(pids["wrapper"]))
        self.assertEqual(self.gs("acquire", "--holder", "b", *REQ, "--timeout", 0)[0], 3)
        os.kill(pids["job"], signal.SIGKILL)
        self.assertTrue(gone(pids["job"]))
        status = self.gs("status")[1]
        self.assertIn("pids-dead", [p["why"] for p in status["pending"]])
        self.assertEqual(self.gs("acquire", "--holder", "b", *REQ, "--timeout", 0)[0], 0)

    def test_detached_job_releases_at_its_end(self):
        code, data = self.gs("run", "--holder", "a", *REQ, "--timeout", 5, "--detach", "--",
                             "sh", "-c", "exit 4")
        self.assertEqual(code, 0)
        self.assertTrue(gone(data["wrapper"], 10))
        self.assertEqual(self.state()["holds"], [])
        self.assertTrue(Path(data["log"]).read_text().endswith("EXIT 4\n"))

    def test_others_never_wait_on_a_detached_job(self):
        """While a detached job runs, other callers take the lock at once: the wrapper never
        forked with a locked section open, so it holds no lock."""
        code, data = self.gs("run", "--holder", "a", *REQ, "--timeout", 5, "--detach", "--",
                             "sleep", "5")
        self.assertEqual(code, 0)
        for i in range(3):
            with self.subTest(round=i):
                for args in (["acquire", "--holder", "b", *REQ, "--timeout", 0], ["status"]):
                    t0 = time.monotonic()
                    c, _ = self.gs(*args)
                    self.assertLess(time.monotonic() - t0, 2.0)
                    self.assertIn(c, (0, 3))
        os.kill(data["job"], signal.SIGTERM)
        self.assertTrue(gone(data["wrapper"], 10))
        self.assertEqual(self.state()["holds"], [])


class RunLog(Case):
    """The wrapper opens its own log without blocking, never through a symlink, and only
    as a regular file: a FIFO or link planted at that path refuses the run at once."""

    def setUp(self):
        super().setUp()
        self.host.proc = "/proc"
        self.assertEqual(self.req("a", "exclusive")[0], 0)
        self.hid = self.holds()["a"]["id"]
        self.runs = Path(self.dir, "runs")
        self.runs.mkdir(mode=0o700)
        os.chmod(self.runs, 0o700)  # whatever the umask: a runs/ others can write is refused
        self.path = self.runs / f"{self.hid}.{os.getpid()}.log"

    def supervise(self, d=None, before=None):
        import threading
        d = d or self.dir
        cfg, out = gs.load_config(d)[0], {}
        if before:
            before()
        t = threading.Thread(target=lambda: out.update(
            r=gs.supervise(d, cfg, self.hid, True, ["true"])), daemon=True)
        t.start()
        t.join(10)
        self.assertFalse(t.is_alive(), "the wrapper blocked on its own log path")
        return out["r"]

    def test_fifo_at_the_log_path(self):
        os.mkfifo(self.path)
        rc, lines, data = self.supervise()
        self.assertEqual(rc, 70)
        self.assertFalse(data["ran"])
        self.assertEqual(self.holds(), {})

    def test_fifo_with_a_reader_at_the_log_path(self):
        """A FIFO someone holds open for reading opens without blocking; it is still not a
        regular file, so the run is refused (70), cleanly, and releases."""
        os.mkfifo(self.path)
        reader = os.open(self.path, os.O_RDONLY | os.O_NONBLOCK)
        self.addCleanup(os.close, reader)
        rc, lines, data = self.supervise()
        self.assertEqual(rc, 70)
        self.assertFalse(data["ran"])
        self.assertIn("not a regular file", " ".join(data["notes"]))
        self.assertEqual(self.holds(), {})

    def test_symlink_at_the_log_path(self):
        target = self.tmp / "elsewhere"
        os.symlink(target, self.path)
        rc, _, data = self.supervise()
        self.assertEqual(rc, 70)
        self.assertFalse(target.exists())
        self.assertEqual(self.holds(), {})

    def test_log_lands_in_the_state_dir_opened(self):
        """The state dir is named by a link that is swapped after the command opened it:
        the log goes to runs/ in the folder the command holds, never the one the link now
        names."""
        link, other = self.tmp / "via", self.tmp / "other"
        (other / "runs").mkdir(parents=True)
        os.chmod(other, 0o700)
        os.chmod(other / "runs", 0o700)
        os.symlink(self.dir, link)

        def swap():
            os.unlink(link)
            os.symlink(other, link)
        rc, _, data = self.supervise(str(link), swap)
        self.assertEqual(rc, 0, data)
        self.assertEqual(list((other / "runs").iterdir()), [])
        logs = list(self.runs.glob("*.log"))
        self.assertEqual(len(logs), 1)
        self.assertTrue(logs[0].read_text().endswith("EXIT 0\n"))
        self.assertEqual(self.holds(), {})

    def test_runs_others_can_write_refused(self):
        os.chmod(self.runs, 0o777)
        self.addCleanup(os.chmod, self.runs, 0o700)
        rc, lines, data = self.supervise()
        self.assertEqual(rc, 70)
        self.assertFalse(data["ran"])
        self.assertIn("group- or world-writable", " ".join(data["notes"]))
        self.assertEqual(list(self.runs.iterdir()), [])
        self.assertEqual(self.holds(), {})

    def test_runs_symlink_refused(self):
        target = self.tmp / "elsewhere"
        target.mkdir(mode=0o700)
        self.runs.rmdir()
        os.symlink(target, self.runs)
        rc, _, data = self.supervise()
        self.assertEqual(rc, 70)
        self.assertEqual(list(target.iterdir()), [])
        self.assertEqual(self.holds(), {})


class Kill(Case):
    """kill on the real /proc: the clock and reading are fake, the processes real."""

    def setUp(self):
        super().setUp()
        self.host.proc = "/proc"
        self.victim = subprocess.Popen(["sleep", "30"])
        self.addCleanup(self.reap)
        self.assertEqual(self.req("a", "exclusive")[0], 0)
        self.assertEqual(self.j("attach", "--holder", "a", "--pid", self.victim.pid)[0], 0)

    def reap(self):
        if self.victim.poll() is None:
            self.victim.kill()
        self.victim.wait(timeout=5)

    def kill(self, *extra):
        return self.j("kill", "--holder", "a", "--pid", self.victim.pid, *extra)

    def tamper(self, **kw):
        st = self.state()
        st["holds"][0]["pids"][0].update(kw)
        Path(self.dir, "state.json").write_text(json.dumps(st))

    def alive(self):
        time.sleep(0.2)
        return self.victim.poll() is None

    def test_needs_the_operators_word(self):
        self.assertEqual(self.kill("--wait", 1)[0], 7)
        self.assertTrue(self.alive())

    def test_state_from_an_earlier_boot_refused(self):
        self.host.boot = "boot-b"
        code, data = self.kill("--operator-approved", "--wait", 1)
        self.assertEqual(code, 7)
        self.assertIn("last boot", data["error"])
        self.assertTrue(self.alive())

    def test_signals_the_recorded_process(self):
        code, data = self.kill("--operator-approved", "--wait", 5)
        self.assertEqual((code, data["gone"]), (0, True))
        self.assertEqual(self.victim.wait(timeout=5), -signal.SIGTERM)

    def test_command_line_mismatch_refused(self):
        self.tamper(argv_sha256=hashlib.sha256(b"other\0").hexdigest())
        code, data = self.kill("--operator-approved", "--wait", 1)
        self.assertEqual(code, 7)
        self.assertIn("command line differs", data["error"])
        self.assertTrue(self.alive())

    def test_namespace_mismatch_refused(self):
        self.tamper(target_ns="pid:[4026530001]")
        code, data = self.kill("--operator-approved", "--wait", 1)
        self.assertEqual(code, 7)
        self.assertIn("namespace differs", data["error"])
        self.assertTrue(self.alive())

    def test_start_time_checked_after_the_pidfd_opens(self):
        """The record names this PID, but the process found there started at another time:
        the check made after opening the pidfd refuses."""
        rec = dict(self.holds()["a"]["pids"][0], start_ticks=1)
        with self.assertRaises(gs.Fail) as e:
            gs.signal_checked(rec, self.victim.pid, signal.SIGTERM, 1)
        self.assertEqual(e.exception.code, 7)
        self.assertTrue(self.alive())

    def test_unrecorded_pid_refused(self):
        other = subprocess.Popen(["sleep", "30"])
        self.addCleanup(other.wait, 5)
        self.addCleanup(other.kill)
        code, _ = self.j("kill", "--holder", "a", "--pid", other.pid, "--operator-approved",
                         "--wait", 1)
        self.assertEqual(code, 7)
        time.sleep(0.2)
        self.assertIsNone(other.poll())

    def test_never_escalates(self):
        stubborn = subprocess.Popen(
            [sys.executable, "-c", "import signal, sys, time\n"
             "signal.signal(signal.SIGTERM, signal.SIG_IGN)\nprint('ready', flush=True)\n"
             "time.sleep(30)\n"], stdout=subprocess.PIPE, text=True)
        self.addCleanup(stubborn.stdout.close)
        self.addCleanup(stubborn.wait, 5)
        self.addCleanup(stubborn.kill)
        self.assertEqual(stubborn.stdout.readline().strip(), "ready")
        self.j("release", "--holder", "a")
        self.req("s", "exclusive")
        self.assertEqual(self.j("attach", "--holder", "s", "--pid", stubborn.pid)[0], 0)
        code, data = self.j("kill", "--holder", "s", "--pid", stubborn.pid,
                            "--operator-approved", "--wait", 0.5)
        self.assertEqual((code, data["gone"]), (0, False))
        self.assertIn("STILL RUNNING", self.gs("kill", "--holder", "s", "--pid", stubborn.pid,
                                                "--operator-approved", "--wait", 0.2)[1])
        self.assertIsNone(stubborn.poll())

    def test_bounds(self):
        for extra in (("--wait", 31), ("--wait", "nan"), ("--wait", -1)):
            with self.subTest(extra=extra):
                self.assertEqual(self.kill("--operator-approved", *extra)[0], 2)
        self.assertEqual(self.j("kill", "--holder", "a", "--pid", 0, "--operator-approved")[0],
                         2)
        self.assertTrue(self.alive())


class KillResolved(Case):
    """A job recorded inside a container, killed from the host: the fake /proc maps the
    recorded NSpid tail onto a real process, which the pidfd then signals."""

    LINE = b"job\0--x\0"

    def setUp(self):
        super().setUp()
        self.victim = subprocess.Popen(["sleep", "30"])
        self.addCleanup(self.victim.wait, 5)
        self.addCleanup(self.victim.kill)
        self.host.add_proc(self.victim.pid, 1, 77, nspid=[self.victim.pid, 7, 1],
                           cmdline=self.LINE, ns="pid:[4026538002]")
        self.req("a", "exclusive")
        st = self.state()
        st["holds"][0]["pids"] = [{
            "pid": 7, "start_ticks": 77, "pidns": "pid:[4026538001]", "nspid": [7, 1],
            "target_ns": "pid:[4026538002]",
            "argv_sha256": hashlib.sha256(self.LINE).hexdigest(), "argv0": "job"}]
        Path(self.dir, "state.json").write_text(json.dumps(st))
        self.assertEqual(gs.own_pidns(), INIT)

    def test_signals_the_resolved_host_process(self):
        code, data = self.j("kill", "--holder", "a", "--pid", 7, "--operator-approved",
                            "--wait", 5)
        self.assertEqual((code, data["gone"]), (0, True))
        self.assertEqual(self.victim.wait(timeout=5), -signal.SIGTERM)

    def test_unreadable_namespace_refused(self):
        os.unlink(Path(self.host.proc, str(self.victim.pid), "ns", "pid"))
        code, data = self.j("kill", "--holder", "a", "--pid", 7, "--operator-approved",
                            "--wait", 1)
        self.assertEqual(code, 7)
        self.assertIn("cannot be read", data["error"])
        time.sleep(0.2)
        self.assertIsNone(self.victim.poll())

    def test_refused_outside_the_host_namespace(self):
        self.host.set_ns("pid:[4026539999]")
        code, data = self.j("kill", "--holder", "a", "--pid", 7, "--operator-approved",
                            "--wait", 1)
        self.assertEqual(code, 7)
        time.sleep(0.2)
        self.assertIsNone(self.victim.poll())


if __name__ == "__main__":
    unittest.main()
