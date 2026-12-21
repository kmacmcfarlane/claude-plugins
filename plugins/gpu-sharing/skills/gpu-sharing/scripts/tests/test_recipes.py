"""integration.md's recipes, extracted by their markers, filled and run end to end on real
processes: the wrapper, the one-job unit (start, stop, a refused start and its stop line),
the one-run-of-a-series unit, the series driver (one hold, the driver attached, released in
its EXIT trap, the yield at a break), the unattended watcher (backs off from an exclusive
hold and from an exclusive ticket, runs its job attached once both are gone), and the server
launcher (holds while up, TERM stops the server and releases; a refused start starts
nothing). Every wait is bounded.
"""
import os
import shlex
import signal
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import PLUGIN, TESTS  # noqa: E402
from hosttools import HostCase, alive, fill, recipe, write_exec  # noqa: E402

ROOT = {"<plugin root>": str(PLUGIN)}


def unit_lines(text):
    """(key, argv) per Exec line, as systemd splits it: the '-' prefix dropped."""
    out = []
    for line in text.strip().splitlines():
        key, _, cmd = line.partition("=")
        out.append((key, cmd[1:] if cmd.startswith("-") else cmd))
    return out


class Wrapper(HostCase):
    def test_wrapper_runs_and_releases(self):
        job = write_exec(self.tmp / "job", "#!/bin/sh\nexit \"$1\"\n")
        text = fill(recipe("integration.md", "wrapper"),
                    dict(ROOT, **{"<you>": "w", "<what for>": "a test", "<MiB>": 1000,
                                  "<minutes>": 5, "<command>": job, "<args>": 3}))
        p = self.bash(text)
        self.assertEqual(p.returncode, 3, p.stdout + p.stderr)  # the job's own code
        self.assertEqual(self.holds(), {})

    def test_wrapper_refused_runs_nothing(self):
        self.take("trainer")
        mark = self.tmp / "ran"
        job = write_exec(self.tmp / "job", f"#!/bin/sh\ntouch {mark}\n")
        text = fill(recipe("integration.md", "wrapper"),
                    dict(ROOT, **{"<you>": "w", "<what for>": "a test", "<MiB>": 1000,
                                  "<minutes>": 5, "<command>": job, "<args>": ""}))
        text = text.replace("--timeout 300", "--timeout 0")
        p = self.bash(text)
        self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
        self.assertFalse(mark.exists())


class OneJobUnit(HostCase):
    def lines(self, name="job.service"):
        copy = self.tmp / "host-copy" / "gpu_share.py"
        copy.parent.mkdir(mode=0o700)
        copy.write_bytes(Path(self.script).read_bytes())
        os.chmod(copy, 0o700)
        text = fill(recipe("integration.md", "unit-one-job"),
                    {"<host copy path>": copy, "<purpose>": "training", "<mode>": "shared",
                     "<MiB>": 1000, "<minutes>": 30})
        return unit_lines(text.replace("%n", name))

    def run_line(self, cmd, mainpid=None):
        if mainpid is not None:
            cmd = cmd.replace("$MAINPID", str(mainpid))
        return subprocess.run(shlex.split(cmd), env=self.env, capture_output=True, text=True,
                              timeout=90)

    def test_start_attach_stop(self):
        (k1, pre), (k2, post), (k3, stop) = self.lines()
        self.assertEqual((k1, k2, k3), ("ExecStartPre", "ExecStartPost", "ExecStopPost"))
        p = self.run_line(pre)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        main = subprocess.Popen(["sleep", "30"])
        self.procs.append(main)
        p = self.run_line(post, main.pid)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        h = self.holds()["unit:job.service"]
        self.assertEqual([r["pid"] for r in h["pids"]], [main.pid])
        main.terminate()
        main.wait(timeout=5)
        p = self.run_line(stop)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.holds(), {})

    def test_refused_start_then_stop_line(self):
        self.take("trainer")
        (_, pre), _, (_, stop) = self.lines()
        p = self.run_line(pre)
        self.assertEqual(p.returncode, 3, p.stdout + p.stderr)  # the unit does not start
        self.assertNotIn("unit:job.service", self.tickets())
        p = self.run_line(stop)  # systemd runs ExecStopPost after a failed ExecStartPre
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(set(self.holds()), {"trainer"})


class SeriesUnit(HostCase):
    def test_run_of_a_series_never_releases(self):
        text = Path(PLUGIN / "skills/gpu-sharing/references/integration.md").read_text()
        line = [ln for ln in text.splitlines()
                if ln.startswith("ExecStart=<host copy path> run --id")][0]
        self.take("driver")
        hid = self.holds()["driver"]["id"]
        job = write_exec(self.tmp / "job", "#!/bin/sh\nexit 0\n")
        copy = write_exec(self.tmp / "gpu_share.py", Path(self.script).read_text())
        cmd = (line.partition("=")[2].replace("<host copy path>", copy)
               .replace("${GPU_SHARING_HOLD}", hid).replace("<job>", job)
               .replace("<args>", ""))
        p = subprocess.run(shlex.split(cmd), env=self.env, capture_output=True,
                           text=True, timeout=60)  # the host copy, run directly
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.holds()["driver"]["id"], hid)  # the driver's hold stays


class SeriesDriver(HostCase):
    def driver(self, root=None, slow=False, extra=""):
        # each run waits (bounded) until its wrapper has attached it, then keeps the state;
        # a slow one then runs until signalled, and records whether the hold was still
        # there when it ended. Its marks: up.<n> once its TERM trap is set, term.<n> when
        # the trap starts (so the driver's EXIT trap is waiting for the run)
        tail = f"""trap ': > {self.tmp}/term.$1; sleep 0.5; if python3 {self.script} status --json | grep -q series; then echo held; else echo free; fi > {self.tmp}/end.$1; exit 143' TERM
echo up > {self.tmp}/up.$1
for i in $(seq 600); do sleep 0.1; done
""" if slow else ""
        job = write_exec(self.tmp / "run-job", f"""#!/bin/sh
for i in $(seq 50); do
  python3 {self.script} status --json > {self.tmp}/status.$1.json
  grep -q '"role": "job"' {self.tmp}/status.$1.json && break
  sleep 0.1
done
{extra}
{tail}""")
        return fill(recipe("integration.md", "series-driver"),
                    {"<plugin root>": root or str(PLUGIN), "<series name>": "series",
                     "<series>": "a series", "<MiB>": 1000, "<minutes left in the series>": 30,
                     "<seconds>": 5, "<runs>": "1 2", "<run command>": job})

    def test_one_hold_across_runs_released_at_exit(self):
        import json
        p = self.bash(self.driver())
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        seen = []
        for n in (1, 2):
            st = json.loads((self.tmp / f"status.{n}.json").read_text())
            h = [h for h in st["holds"] if h["holder"] == "series"][0]
            seen.append(h["id"])
            roles = sorted(r.get("role") or "" for r in h["pids"])
            # the driver itself (no role), and the run's wrapper and job
            self.assertEqual(roles, ["", "job", "wrapper"], h["pids"])
        self.assertEqual(seen[0], seen[1], "one hold across the runs")
        self.assertEqual(self.holds(), {}, "released in the EXIT trap")

    def test_yields_at_break_on_10(self):
        """The real renew: run 1 files another holder's exclusive ticket, so renew exits 10
        after it; the driver releases, the other holder gets the card first, and once it has
        released, the driver's new hold runs run 2."""
        import json
        cfg = Path(self.dir, "config.json")
        cfg.write_text(json.dumps(dict(json.loads(cfg.read_text()), poll_s=0.2)))
        other = (f'[ "$1" = 1 ] && python3 {self.script} request --holder other --purpose x '
                 "--mode exclusive --vram 1000 --est-min 1 --ttl 1800 >/dev/null")
        p = self.start_bash(self.driver(extra=other).replace("--timeout 5", "--timeout 60"))
        got = self.until(lambda: self.holds().get("other"), what="the other holder granted")
        self.assertNotIn("series", self.holds(), "the series kept the card past exit 10")
        self.assertEqual(self.gs("release", "--holder", "other", "--verify-timeout", 0)
                         .returncode, 0)
        self.assertEqual(p.wait(timeout=60), 0)
        ids = []
        for n in (1, 2):
            st = json.loads((self.tmp / f"status.{n}.json").read_text())
            ids.append([h for h in st["holds"] if h["holder"] == "series"][0]["id"])
        self.assertNotEqual(ids[0], ids[1], "a new hold after the yield")
        outcomes = self.state()["outcomes"]
        self.assertEqual(outcomes[ids[0]]["end"], "released")  # the yield: a plain release
        self.assertEqual(outcomes[got["id"]]["end"], "released")
        self.assertEqual(self.holds(), {})

    def test_yields_at_break_on_11(self):
        """The 11 branch: a shim plugin root answers the first renew with 11; the driver
        releases and takes a new hold for the next run."""
        shim = self.tmp / "shim" / "skills/gpu-sharing/scripts/gpu_share.py"
        shim.parent.mkdir(parents=True)
        flag = self.tmp / "yielded"
        shim.write_text(f"""import os, sys
if sys.argv[1:2] == ["renew"] and not os.path.exists({str(flag)!r}):
    open({str(flag)!r}, "w").close()
    sys.exit(11)
os.execv(sys.executable, [sys.executable, {self.script!r}] + sys.argv[1:])
""")
        import json
        p = self.bash(self.driver(str(self.tmp / "shim")))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(flag.exists())
        ids = []
        for n in (1, 2):
            st = json.loads((self.tmp / f"status.{n}.json").read_text())
            ids.append([h for h in st["holds"] if h["holder"] == "series"][0]["id"])
        self.assertNotEqual(ids[0], ids[1], "a new hold after the yield")
        self.assertEqual(self.holds(), {})

    def test_signal_to_the_driver_alone_ends_the_job_before_the_release(self):
        p = self.start_bash(self.driver(slow=True))
        self.until(lambda: (self.tmp / "up.1").exists(), what="the first run up")
        p.send_signal(signal.SIGTERM)  # the driver's PID only, not its group
        self.assertEqual(p.wait(timeout=60), 143)
        self.until(lambda: (self.tmp / "end.1").exists(), within=10, what="the job ended")
        self.assertEqual((self.tmp / "end.1").read_text().strip(), "held",
                         "the hold went while the job still ran")
        self.assertEqual(self.holds(), {})

    def test_term_during_a_blocked_acquire_leaves_nothing(self):
        self.take("trainer")
        p = self.start_bash(self.driver().replace("--timeout 5", "--timeout 60"))
        self.until(lambda: "series" in self.tickets(), what="the driver queued")
        p.send_signal(signal.SIGTERM)  # the driver's PID only
        self.assertEqual(p.wait(timeout=15), 143)
        self.assertFalse(self.entry("series"), "a hold or ticket left behind")
        self.gs("release", "--holder", "trainer")
        self.assertFalse(self.entry("series"), "the orphaned acquire was granted later")

    def test_a_grant_printed_before_the_signal_is_released_from_the_id_file(self):
        """The signal comes after acquire printed its grant to the id file but before the
        driver set H: the EXIT trap reads the id from the file and releases. A shim root's
        acquire lingers after printing its answer, and the driver is signalled then."""
        shim = self.tmp / "shim" / "skills/gpu-sharing/scripts/gpu_share.py"
        shim.parent.mkdir(parents=True)
        paused = self.tmp / "paused"
        shim.write_text(f"""import os, subprocess, sys, time
argv = [sys.executable, {self.script!r}] + sys.argv[1:]
if sys.argv[1:2] != ["acquire"]:
    os.execv(sys.executable, argv)
p = subprocess.run(argv, capture_output=True, text=True, timeout=60)
sys.stdout.write(p.stdout)
sys.stdout.flush()
open({str(paused)!r}, "w").close()
time.sleep(30)  # still running when the driver is signalled: H is not set yet
""")
        p = self.start_bash(self.driver(str(self.tmp / "shim")))
        self.until(paused.exists, what="the grant printed")
        self.assertIn("series", self.holds())
        p.send_signal(signal.SIGTERM)  # the driver's PID only
        self.assertEqual(p.wait(timeout=30), 143)
        self.assertEqual(self.holds(), {}, "the printed grant was left behind")

    def test_a_second_signal_does_not_cut_the_exit_trap_short(self):
        p = self.start_bash(self.driver(slow=True))
        self.until(lambda: (self.tmp / "up.1").exists(), what="the first run up")
        p.send_signal(signal.SIGTERM)
        # the job's trap has started: the EXIT trap has signalled the run and waits for it,
        # and the job's trap takes 0.5 s more
        self.until(lambda: (self.tmp / "term.1").exists(), what="the job signalled")
        p.send_signal(signal.SIGTERM)  # a second signal while the EXIT trap waits for the run
        self.assertEqual(p.wait(timeout=60), 143)
        self.until(lambda: (self.tmp / "end.1").exists(), within=10, what="the job ended")
        self.assertEqual((self.tmp / "end.1").read_text().strip(), "held")
        self.assertEqual(self.holds(), {}, "the second signal cut the release short")

    def test_an_untrapped_fatal_signal_ends_the_job_before_the_release(self):
        p = self.start_bash(self.driver(slow=True))
        self.until(lambda: (self.tmp / "up.1").exists(), what="the first run up")
        p.send_signal(signal.SIGUSR1)  # no trap names it: bash dies, its EXIT trap runs
        self.assertEqual(p.wait(timeout=60), -signal.SIGUSR1)
        self.until(lambda: (self.tmp / "end.1").exists(), within=10, what="the job ended")
        self.assertEqual((self.tmp / "end.1").read_text().strip(), "held",
                         "the hold went while the job still ran")
        self.assertEqual(self.holds(), {})

    def test_a_second_driver_of_the_same_name_releases_nothing(self):
        self.take("series", "exclusive", 1000)
        hid = self.holds()["series"]["id"]
        p = self.bash(self.driver().replace("--timeout 5", "--timeout 0"))
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(self.holds()["series"]["id"], hid, "another's hold released")


class Watcher(HostCase):
    def prepare(self, jobs, passes, **env):
        wd = self.tmp / "watch"
        wd.mkdir(exist_ok=True)
        (wd / "pending").write_text("".join(f"{j}\n" for j in jobs))
        text = fill(recipe("integration.md", "watcher"),
                    dict(ROOT, **{"<watcher name>": "watcher", "<seconds>": 0.1,
                                  "<most passes>": passes, "<next job>": "next_job",
                                  "<job kind>": "render", "<MiB>": 1000, "<minutes>": 5,
                                  "<run job>": f"bash {TESTS / 'watcher.sh'} job"}))
        path = self.tmp / "watcher-recipe.sh"
        path.write_text(text)
        env = dict(self.env, WATCH_DIR=str(wd), WATCH_SCRIPT=self.script, **env)
        return wd, ["bash", str(TESTS / "watcher.sh"), str(path)], env

    def watcher(self, jobs, passes=3):
        wd, argv, env = self.prepare(jobs, passes)
        p = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=60)
        return p, wd

    def test_a_live_hold_of_the_same_name_is_left_alone(self):
        self.take("watcher", "shared", 1000)
        hid = self.holds()["watcher"]["id"]
        p, wd = self.watcher(["a"])
        self.assertEqual(p.returncode, 7, p.stdout + p.stderr)  # one entry per holder
        self.assertFalse((wd / "ran.a").exists())
        self.assertEqual(self.holds()["watcher"]["id"], hid, "another watcher's slot released")

    def test_signal_to_the_watcher_alone_ends_the_job_before_the_release(self):
        wd, argv, env = self.prepare(["a"], 3, WATCH_SLOW="1")
        with open(self.tmp / "watcher.out", "wb") as out:
            p = subprocess.Popen(argv, env=env, stdout=out, stderr=subprocess.STDOUT)
        self.procs.append(p)
        self.until(lambda: (wd / "ran.a").exists(), what="the job up")
        p.send_signal(signal.SIGTERM)  # the watcher's PID only, not its group
        self.assertEqual(p.wait(timeout=60), 143)
        self.until(lambda: (wd / "end.a").exists(), within=10, what="the job ended")
        self.assertEqual((wd / "end.a").read_text().strip(), "held",
                         "the slot went while the job still ran")
        self.assertEqual(self.holds(), {})

    def test_backs_off_from_an_exclusive_hold(self):
        self.take("trainer")
        p, wd = self.watcher(["a"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertFalse((wd / "ran.a").exists(), "a job started without a grant")
        self.assertNotIn("watcher", self.holds())
        self.assertNotIn("watcher", self.tickets())

    def test_backs_off_from_an_exclusive_ticket(self):
        # 08ad D12: small ends in 1 min, before the watcher's 5 min job would, so the job is
        # not backfilled past the exclusive ticket
        self.take("small", "shared", 1000, "--est-min", 1)
        p = self.gs("request", "--holder", "llm", "--purpose", "x", "--mode", "exclusive",
                    "--vram", 1000, "--est-min", 10, "--ttl", 1800)
        self.assertEqual(p.returncode, 3, p.stdout + p.stderr)  # queued behind "small"
        p, wd = self.watcher(["a"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertFalse((wd / "ran.a").exists(), "a shared job passed an exclusive ticket")
        self.assertNotIn("watcher", self.holds())

    def test_runs_each_job_once_attached_when_free(self):
        p, wd = self.watcher(["a", "b"], passes=5)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        for j in ("a", "b"):
            self.assertTrue((wd / f"ran.{j}").read_text().startswith("attached=yes"), j)
        self.assertEqual((wd / "pending").read_text(), "")
        self.assertEqual(self.holds(), {})


class Launcher(HostCase):
    def launcher(self, server):
        return fill(recipe("integration.md", "launcher"),
                    dict(ROOT, **{"<server name>": "server", "<server>": "a server",
                                  "<MiB of its whole reservation>": 20000, "<minutes up>": 60,
                                  "<seconds>": 0, "<server command>": server}))

    def test_holds_while_up_and_term_releases(self):
        p = self.start_bash(self.launcher("sleep 30"))
        h = self.until(lambda: (self.holds().get("server") or {}).get("pids"),
                       what="the server attached")
        server = h[0]["pid"]
        self.assertTrue(alive(server))
        p.send_signal(signal.SIGTERM)
        self.assertEqual(p.wait(timeout=60), 143)
        self.assertFalse(alive(server), "the server outlived its launcher")
        self.assertEqual(self.swept(), {})

    def test_hup_exits_129(self):
        p = self.start_bash(self.launcher("sleep 30"))
        self.until(lambda: (self.holds().get("server") or {}).get("pids"),
                   what="the server attached")
        p.send_signal(signal.SIGHUP)
        self.assertEqual(p.wait(timeout=60), 129)
        self.assertEqual(self.swept(), {})

    def test_term_during_a_blocked_acquire_leaves_nothing(self):
        self.take("trainer")
        mark = self.tmp / "started"
        p = self.start_bash(self.launcher(f"touch {mark}").replace("--timeout 0", "--timeout 60"))
        self.until(lambda: "server" in self.tickets(), what="the launcher queued")
        p.send_signal(signal.SIGTERM)  # the launcher's PID only
        self.assertEqual(p.wait(timeout=15), 143)
        self.assertFalse(self.entry("server"), "a hold or ticket left behind")
        self.assertFalse(mark.exists())
        self.gs("release", "--holder", "trainer")
        self.assertFalse(self.entry("server"), "the orphaned acquire was granted later")

    def test_refused_starts_nothing(self):
        self.take("trainer")
        mark = self.tmp / "started"
        p = self.bash(self.launcher(f"touch {mark}"))
        self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
        self.assertFalse(mark.exists())
        self.assertEqual(set(self.holds()), {"trainer"})


if __name__ == "__main__":
    unittest.main()
