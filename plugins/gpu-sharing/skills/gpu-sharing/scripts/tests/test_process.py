"""Recorded processes, in-process on a fake /proc and an injected clock: what attach
records, sweep 2 (reclaim on proof of death, through the NSpid tail from the host's
namespace), attribution through resolved records, overtime, extend and break.

Real processes (run, kill's signal paths, crash release) are in test_run.py. Each check has
a mutant in test_mutants.py. Invented figures, card of 24000 MiB.
"""
import hashlib
import json
import os
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import Case, INIT, OTHER_NS, gs  # noqa: E402

CONTAINER_NS = "pid:[4026538001]"  # a container's PID namespace, as the recorder saw it
NESTED_NS = "pid:[4026538002]"  # a namespace nested below it


class Proc(Case):
    def hold(self, holder="a", mode="shared", vram=2000):
        code, data = self.req(holder, mode, vram)
        self.assertEqual(code, 0)
        return data["hold"]["id"]

    def plant(self, holder, rec):
        """Put a PID record on a hold as a recorder elsewhere (another namespace) made it."""
        st = self.state()
        for h in st["holds"]:
            if h["holder"] == holder:
                h["pids"].append(rec)
        Path(self.dir, "state.json").write_text(json.dumps(st))

    def pending(self):
        return {(p["holder"], p["kind"], p["why"]) for p in self.j("status")[1]["pending"]}


class Attach(Proc):
    def test_attach_records_the_process(self):
        line = b"python3\0train.py\0--token=abc123\0"
        self.host.add_proc(700, 1, 77, cmdline=line, ns=NESTED_NS)
        self.hold()
        code, data = self.j("attach", "--holder", "a", "--pid", 700)
        self.assertEqual(code, 0)
        rec = self.holds()["a"]["pids"][0]
        self.assertEqual(rec["pid"], 700)
        self.assertEqual(rec["start_ticks"], 77)
        self.assertEqual(rec["argv_sha256"], hashlib.sha256(line).hexdigest())
        self.assertEqual(rec["argv0"], "python3")
        self.assertEqual(rec["pidns"], INIT)
        self.assertEqual(rec["nspid"], [700])
        self.assertEqual(rec["target_ns"], NESTED_NS)
        self.assertEqual(rec["host_pid"], 700)

    def test_full_command_line_never_stored(self):
        self.host.add_proc(700, 1, 77, cmdline=b"/usr/bin/python3\0train.py\0--token=abc123\0")
        self.hold()
        self.j("attach", "--holder", "a", "--pid", 700)
        raw = Path(self.dir, "state.json").read_text()
        self.assertEqual(self.holds()["a"]["pids"][0]["argv0"], "python3")
        for secret in ("train.py", "token", "abc123", "/usr/bin"):
            self.assertNotIn(secret, raw)

    def test_missing_pid_refused(self):
        self.hold()
        self.assertEqual(self.j("attach", "--holder", "a", "--pid", 701)[0], 7)
        self.host.add_proc(702, 1, 5, state="Z")
        self.assertEqual(self.j("attach", "--holder", "a", "--pid", 702)[0], 7)
        self.assertEqual(self.holds()["a"]["pids"], [])

    @unittest.skipIf(os.geteuid() == 0, "root reads a file whatever its mode")
    def test_unreadable_command_line_refused_as_such(self):
        self.host.add_proc(700, 1, 77)
        cmdline = Path(self.host.proc, "700", "cmdline")
        cmdline.chmod(0)
        self.addCleanup(cmdline.chmod, 0o644)
        self.hold()
        code, data = self.j("attach", "--holder", "a", "--pid", 700)
        self.assertEqual(code, 7)
        self.assertIn("cannot be read", data["error"])

    def test_pid_bounds(self):
        self.hold()
        for bad in (0, -3, gs.PID_MAX + 1):
            with self.subTest(pid=bad):
                self.assertEqual(self.j("attach", "--holder", "a", "--pid", bad)[0], 2)
        many = [str(1000 + i) for i in range(gs.MAX_PIDS + 1)]
        self.assertEqual(self.j("attach", "--holder", "a", "--pid", *many)[0], 2)
        self.assertEqual(self.j("attach", "--holder", "a", "--pid", 1)[0], 7)

    def test_pids_per_hold_capped(self):
        self.host.add_proc(700, 1, 77)
        self.hold()
        st = self.state()
        st["holds"][0]["pids"] = [{"pid": 2000 + i, "start_ticks": 5, "pidns": INIT}
                                  for i in range(gs.MAX_PIDS)]
        Path(self.dir, "state.json").write_text(json.dumps(st))
        for i in range(gs.MAX_PIDS):
            self.host.add_proc(2000 + i, 1, 5)
        self.assertEqual(self.j("attach", "--holder", "a", "--pid", 700)[0], 7)
        self.assertEqual(len(self.holds()["a"]["pids"]), gs.MAX_PIDS)

    def test_one_hold_per_process(self):
        self.host.add_proc(700, 1, 77)
        self.hold("a")
        self.hold("b")
        self.assertEqual(self.j("attach", "--holder", "a", "--pid", 700)[0], 0)
        self.assertEqual(self.j("attach", "--holder", "b", "--pid", 700)[0], 7)
        self.assertEqual(self.holds()["b"]["pids"], [])

    def test_attach_and_detach_by_id_and_holder(self):
        self.host.add_proc(700, 1, 77)
        self.host.add_proc(701, 1, 78)
        hid = self.hold()
        self.assertEqual(self.j("attach", "--id", hid, "--pid", 700, 701)[0], 0)
        self.assertEqual(self.j("attach", "--id", hid, "--pid", 700)[0], 0)  # idempotent
        self.assertEqual(len(self.holds()["a"]["pids"]), 2)
        code, data = self.j("detach", "--holder", "a", "--pid", 700, 999)
        self.assertEqual((code, data["detached"], data["not_attached"]), (0, [700], [999]))
        self.assertEqual([r["pid"] for r in self.holds()["a"]["pids"]], [701])
        self.assertEqual(self.j("attach", "--id", "g-none", "--pid", 700)[0], 5)
        self.assertEqual(self.j("detach", "--holder", "nobody", "--pid", 700)[0], 0)

    def test_detach_renews_the_lease(self):
        """A hold that lived on its PIDs for hours is not expired the moment they go."""
        self.write_config({"grace_s": 1})
        self.host.add_proc(700, 1, 77)
        self.req("a", "shared", 2000, 30, "--lease", 60)
        self.j("attach", "--holder", "a", "--pid", 700)
        self.host.advance(3600)
        self.assertEqual(self.j("detach", "--holder", "a", "--pid", 700)[0], 0)
        self.host.advance(30)
        self.assertEqual(self.pending(), set())


class Sweep2(Proc):
    def attached(self, *procs):
        self.hold("a", "exclusive")
        for pid, start in procs:
            self.host.add_proc(pid, 1, start)
        self.assertEqual(self.j("attach", "--holder", "a", "--pid", *[p for p, _ in procs])[0], 0)

    def test_dead_pids_reclaimed(self):
        self.attached((700, 77), (701, 78))
        self.host.rm_proc(700)
        self.assertEqual(self.acq("b", "exclusive")[0], 3)  # one PID still alive
        self.host.rm_proc(701)
        self.assertIn(("a", "reclaimed", "pids-dead"), self.pending())
        self.assertEqual(self.acq("b", "exclusive")[0], 0)
        self.assertEqual(set(self.holds()), {"b"})

    def test_reused_pid_is_dead(self):
        self.attached((700, 77))
        self.host.add_proc(700, 1, 999)  # the PID now names another process
        self.assertEqual(self.acq("b", "exclusive")[0], 0)

    def test_zombie_with_running_threads_is_alive(self):
        """Its main thread exited, other threads still run: the state reads Z, yet the job
        lives and may hold the card."""
        self.attached((700, 77))
        self.host.add_proc(700, 1, 77, state="Z", threads=4)
        self.assertEqual(self.acq("b", "exclusive")[0], 3)
        self.assertIn("pid 700 job: alive", self.gs("status")[1])

    @unittest.skipIf(os.geteuid() == 0, "root reads a file whatever its mode")
    def test_unreadable_entry_is_unknown(self):
        """Only a missing entry proves a process gone; one that cannot be read keeps it."""
        self.attached((700, 77))
        stat = Path(self.host.proc, "700", "stat")
        stat.chmod(0)
        self.addCleanup(stat.chmod, 0o644)
        self.assertEqual(self.acq("b", "exclusive")[0], 3)
        self.assertIn("cannot be read", self.gs("status")[1])

    def test_dead_records_dropped_beside_a_live_one(self):
        """Crashed `run --id` wrappers do not pile up toward the cap."""
        self.attached((700, 77), (701, 78), (702, 79))
        self.host.rm_proc(700)
        self.host.add_proc(702, 1, 999)
        self.assertEqual(self.acq("b", "exclusive")[0], 3)
        self.assertEqual([r["pid"] for r in self.holds()["a"]["pids"]], [701])

    def test_zombie_is_dead(self):
        self.attached((700, 77))
        self.host.add_proc(700, 1, 77, state="Z")
        self.assertEqual(self.acq("b", "exclusive")[0], 0)

    def test_live_pid_outlives_its_lease(self):
        self.write_config({"grace_s": 1})
        self.attached((700, 77))
        self.host.advance(86400)
        self.assertEqual(self.acq("b", "exclusive")[0], 3)
        self.assertFalse(self.holds()["a"]["stale"])

    def test_dead_pid_hidden_by_hidepid_is_unknown(self):
        self.attached((700, 77))
        self.host.proc_mount("rw,hidepid=2")
        self.host.rm_proc(700)
        self.assertEqual(self.acq("b", "exclusive")[0], 3)
        self.assertIn("unknown", self.gs("status")[1])


class Namespaces(Proc):
    """Records made inside a container, judged from the host's initial namespace."""

    def nested(self, nspid=(7, 1), start=77):
        self.hold("a", "exclusive")
        self.plant("a", {"pid": nspid[0], "start_ticks": start, "pidns": CONTAINER_NS,
                         "nspid": list(nspid), "target_ns": NESTED_NS, "argv_sha256": "x",
                         "argv0": "job"})

    def test_nested_target_alive_by_its_tail(self):
        """The recorder sat in a container; the job one namespace further down. The host sees
        [5000, 7, 1]: the last two entries match the recorded tail."""
        self.nested()
        self.host.add_proc(5000, 1, 77, nspid=[5000, 7, 1])
        self.host.add_proc(5001, 1, 77, nspid=[5001, 9, 1])  # same innermost PID, other tail
        self.assertEqual(self.acq("b", "exclusive")[0], 3)
        self.assertEqual(self.pending(), set())
        self.assertIn("alive at PID 5000 here", self.gs("status")[1])

    def test_deeper_recorder_tail(self):
        self.nested()
        self.host.add_proc(6000, 1, 77, nspid=[6000, 400, 7, 1])
        self.assertEqual(self.acq("b", "exclusive")[0], 3)

    def test_tail_with_other_start_is_dead(self):
        self.nested()
        self.host.add_proc(5000, 1, 78, nspid=[5000, 7, 1])
        self.assertIn(("a", "reclaimed", "pids-dead"), self.pending())
        self.assertEqual(self.acq("b", "exclusive")[0], 0)

    def test_no_candidate_is_dead(self):
        """The container is gone: nothing on the host carries the tail."""
        self.nested()
        self.host.add_proc(5001, 1, 77, nspid=[5001, 9, 1])
        self.assertEqual(self.acq("b", "exclusive")[0], 0)

    def test_checker_outside_the_initial_namespace_is_unknown(self):
        self.host.set_ns(OTHER_NS)
        self.nested()
        self.assertEqual(self.acq("b", "exclusive")[0], 3)
        out = self.gs("status")[1]
        self.assertIn("unknown, recorded in another PID namespace", out)
        self.assertIn("the operator decides", out)

    def test_hidepid_is_unknown(self):
        self.nested()
        self.host.proc_mount("rw,hidepid=invisible")
        self.assertEqual(self.acq("b", "exclusive")[0], 3)

    def test_hidepid_off_is_seen(self):
        self.nested()
        self.host.proc_mount("rw,hidepid=0")
        self.assertEqual(self.acq("b", "exclusive")[0], 0)

    def test_resolved_record_attributes(self):
        """Sighted, from the host: an app below the resolved host PID is the hold's."""
        self.host.add_proc(1, 0, 1)
        self.host.add_proc(5000, 1, 77, nspid=[5000, 7, 1])
        self.host.add_proc(5002, 5000, 80, nspid=[5002, 9, 3])
        self.host.apps, self.host.used = [], 512
        self.hold("a", "shared", 12000)
        self.plant("a", {"pid": 7, "start_ticks": 77, "pidns": CONTAINER_NS, "nspid": [7, 1],
                         "target_ns": NESTED_NS})
        self.host.apps, self.host.used = [[5002, 11000]], 11512
        data = self.j("status")[1]
        self.assertTrue(data["reading"]["sighted"])
        self.assertEqual(data["unaccounted_mib"], 0)
        self.assertEqual(self.req("b", "shared", 6000)[0], 0)

    @unittest.skipIf(os.geteuid() == 0, "root reads a file whatever its mode")
    def test_unreadable_host_process_makes_no_match_unknown(self):
        """No match proves death only when every host process could be read."""
        self.nested()
        self.host.add_proc(5000, 1, 77, nspid=[5000, 7, 1])
        status = Path(self.host.proc, "5000", "status")
        status.chmod(0)
        self.addCleanup(status.chmod, 0o644)
        self.assertEqual(self.acq("b", "exclusive")[0], 3)

    @unittest.skipIf(os.geteuid() == 0, "root lists a dir whatever its mode")
    def test_unlistable_proc_makes_no_match_unknown(self):
        """/proc cannot be listed: no process was seen, so no match proves nothing."""
        self.nested()
        proc = Path(self.host.proc)
        proc.chmod(0o300)  # entries still reachable by path, the dir not listable
        self.addCleanup(proc.chmod, 0o755)
        self.assertEqual(self.acq("b", "exclusive")[0], 3)
        self.assertIn("cannot be listed", self.gs("status")[1])

    def test_corrupt_record_is_refused_not_crashed(self):
        self.nested()
        st = self.state()
        st["holds"][0]["pids"][0]["nspid"] = "7 1"
        Path(self.dir, "state.json").write_text(json.dumps(st))
        code, _, err = self.gs("status")
        self.assertEqual(code, 8)
        self.assertIn("nspid", err)


class Overtime(Proc):
    def req(self, holder, mode="shared", vram=1000, est=30, *extra):
        return super().req(holder, mode, vram, est, "--lease", 86400, *extra)
    def test_flag_and_threshold(self):
        self.req("a", "shared", 1000, 30)
        self.host.advance(29 * 60)
        self.assertNotIn("OVERTIME", self.gs("status")[1])
        self.host.advance(10 * 60)  # 9 min over: below max(10 min, 25 % of 30 min)
        out = self.gs("status")[1]
        self.assertIn("OVERTIME 9 min", out)
        self.assertIn("breakable by the operator after 10 min over", out)
        self.host.advance(2 * 60)
        self.assertIn("OVERTIME 11 min past its expected end: breakable", self.gs("status")[1])

    def test_threshold_is_a_quarter_of_a_long_estimate(self):
        self.req("a", "shared", 1000, 120)
        self.host.advance((120 + 20) * 60)
        self.assertIn("after 30 min over", self.gs("status")[1])

    def test_renew_warns_and_still_renews(self):
        self.req("a", "shared", 1000, 30)
        self.host.advance(35 * 60)
        code, data = self.j("renew", "--holder", "a")
        self.assertEqual(code, 0)
        self.assertEqual((data["overtime_min"], data["break_threshold_min"]), (5, 10))
        self.assertIn("warning: hold", self.gs("renew", "--holder", "a")[1])

    def test_wait_output_shows_overtime(self):
        self.req("a", "exclusive", 1000, 30)
        self.host.advance(45 * 60)
        tid = self.req("b", "exclusive")[1]["ticket"]["id"]
        self.assertIn("OVERTIME", self.gs("wait", "--ticket", tid, "--timeout", 0)[1])

    def test_extend_moves_the_end(self):
        self.req("a", "shared", 1000, 30)
        self.host.advance(40 * 60)
        self.assertEqual(self.j("extend", "--holder", "a", "--est-min", 20)[0], 0)
        self.assertNotIn("OVERTIME", self.gs("status")[1])
        self.host.advance(21 * 60)
        self.assertIn("OVERTIME 1 min", self.gs("status")[1])
        for bad in (0, "nan", "inf", gs.WEEK_MIN + 1):
            with self.subTest(est=bad):
                self.assertEqual(self.j("extend", "--holder", "a", "--est-min", bad)[0], 2)
        self.assertEqual(self.j("extend", "--id", "g-none", "--est-min", 5)[0], 5)

    def test_bad_stored_estimate_is_not_overtime(self):
        self.req("a", "shared", 1000, 30)
        st = self.state()
        st["holds"][0]["est_min"] = float("nan")
        Path(self.dir, "state.json").write_text(json.dumps(st))
        self.host.advance(3600)
        self.assertEqual(self.gs("status")[0], 0)
        self.assertEqual(self.gs("renew", "--holder", "a")[0], 0)


class Break(Proc):
    def stale(self):
        self.write_config({"grace_s": 1})
        self.host.add_proc(400, 1, 70)
        self.host.apps, self.host.used = [[400, 1500]], 2012
        self.req("a", "shared", 2000, 30, "--lease", 1)
        self.host.advance(3)
        self.req("x", "exclusive")
        self.assertTrue(self.holds()["a"]["stale"])

    def test_needs_the_operators_word(self):
        self.stale()
        code, data = self.j("break", "--holder", "a", "--reason", "stuck")
        self.assertEqual(code, 7)
        self.assertIn("operator", data["error"])
        self.assertIn("a", self.holds())

    def test_breaks_a_stale_hold_and_grants_the_head(self):
        self.stale()
        code, data = self.j("break", "--holder", "a", "--operator-approved",
                            "--reason", "stuck after a crash")
        self.assertEqual(code, 0)
        self.assertEqual(data["reason"], "stuck after a crash")
        self.assertEqual(set(self.holds()), {"x"})
        self.assertEqual(self.j("renew", "--holder", "a")[0], 12)

    def test_refused_while_a_pid_lives(self):
        self.host.add_proc(700, 1, 77, cmdline=b"trainer\0")
        self.hold("a")
        self.j("attach", "--holder", "a", "--pid", 700)
        code, _, err = self.gs("break", "--holder", "a", "--operator-approved", "--reason", "r")
        self.assertEqual(code, 7)
        self.assertIn("pid 700 trainer: alive", err)
        self.assertIn("ask a's session", err)
        self.assertIn("a", self.holds())

    def test_refused_while_a_pid_is_unknown(self):
        self.host.set_ns(OTHER_NS)
        self.hold("a")
        self.plant("a", {"pid": 7, "start_ticks": 77, "pidns": CONTAINER_NS, "nspid": [7]})
        self.assertEqual(self.j("break", "--holder", "a", "--operator-approved",
                                "--reason", "r")[0], 7)

    def test_reason_required(self):
        self.hold("a")
        self.assertEqual(self.j("break", "--holder", "a", "--operator-approved",
                                "--reason", "\x07")[0], 2)
        self.assertEqual(self.j("break", "--id", "g-none", "--operator-approved",
                                "--reason", "r")[0], 5)


class RunLogs(Proc):
    """A run log is read only as a regular file, without blocking, and never under the
    lock: a FIFO planted at its path stalls nobody."""

    def setUp(self):
        super().setUp()
        self.host.add_proc(700, 1, 77)
        self.hold("a")
        self.plant("a", {"pid": 700, "start_ticks": 77, "pidns": INIT, "role": "wrapper",
                         "log": "g-x.700.log"})
        os.makedirs(Path(self.dir, "runs"), mode=0o700)
        os.chmod(Path(self.dir, "runs"), 0o700)  # whatever the umask
        os.mkfifo(Path(self.dir, "runs", "g-x.700.log"))

    def bounded(self, *args):
        out = {}
        t = threading.Thread(target=lambda: out.update(r=self.gs(*args)), daemon=True)
        t.start()
        t.join(5)
        self.assertFalse(t.is_alive(), f"{args[0]} blocked on a FIFO at a run log's path")
        return out["r"]

    def test_status_skips_a_fifo(self):
        code, out, _ = self.bounded("status")
        self.assertEqual(code, 0)
        self.assertIn("pid 700 ? (wrapper): alive; log ", out)
        self.assertNotIn("EXIT", out)

    def test_break_reads_no_log_under_the_lock(self):
        seen, real = [], gs.exit_line

        def spy(*a):
            seen.append(gs.LOCK_HELD)
            return real(*a)
        gs.exit_line = spy
        self.addCleanup(setattr, gs, "exit_line", real)
        code, _, err = self.bounded("break", "--holder", "a", "--operator-approved",
                                    "--reason", "r")
        self.assertEqual(code, 7)
        self.assertIn("pid 700", err)
        self.assertNotIn(True, seen)


class RunLogsFolderLink(Proc):
    """status reads a run log only under a private runs/ opened by descriptor: a runs/ that
    is a symlink to a folder holding a log with an EXIT line shows no EXIT line."""

    def test_symlinked_runs_is_never_read(self):
        self.host.add_proc(700, 1, 77)
        self.hold("a")
        self.plant("a", {"pid": 700, "start_ticks": 77, "pidns": INIT, "role": "wrapper",
                         "log": "g-x.700.log"})
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir(mode=0o700)
        os.chmod(elsewhere, 0o700)
        (elsewhere / "g-x.700.log").write_text("START g-x\nEXIT 0\n")
        os.symlink(elsewhere, Path(self.dir, "runs"))
        code, out, _ = self.gs("status")
        self.assertEqual(code, 0)
        self.assertIn("pid 700 ? (wrapper): alive; log ", out)
        self.assertNotIn("EXIT", out)


class ForkGuard(Case):
    def test_no_fork_under_the_lock(self):
        with gs.locked(self.dir):
            with self.assertRaises(RuntimeError):
                gs.fork_guard()
        gs.fork_guard()


if __name__ == "__main__":
    unittest.main()
