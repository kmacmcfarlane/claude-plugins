"""The state engine: init, the lock and atomic writes, leases and clocks, the queue, one
entry per holder, readings and the memory no hold accounts for, sweep 3, bounded waits.

In-process, on an injected clock and a fake /proc and reading (helpers.FakeHost): no real
sleeps. Each check has a mutant in test_mutants.py. Invented figures, card of 24000 MiB.
"""
import contextlib
import io
import json
import os
import signal
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import Case, FakeHost, OTHER_NS, gs  # noqa: E402


class Init(Case):
    def test_missing_dir_refused_creates_nothing(self):
        """GPU_SHARING_DIR relative: resolved and printed absolute; nothing is created."""
        old = os.getcwd()
        os.chdir(self.tmp)
        self.addCleanup(os.chdir, old)
        os.environ["GPU_SHARING_DIR"] = "nowhere/gs"
        self.addCleanup(os.environ.pop, "GPU_SHARING_DIR", None)
        for args in (["status"], ["request", "--holder", "a", "--purpose", "p", "--mode",
                                  "shared", "--vram", "1", "--est-min", "1"]):
            with self.subTest(cmd=args[0]):
                err = io.StringIO()
                with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                    code = gs.main(args)
                self.assertEqual(code, 8)
                self.assertIn(str(self.tmp / "nowhere" / "gs"), err.getvalue())
                self.assertIn("run `init`", err.getvalue())
                self.assertFalse((self.tmp / "nowhere").exists())

    def test_init_twice_refused(self):
        self.assertEqual(self.gs("init")[0], 7)

    def test_dir_private_and_lock_made(self):
        self.assertEqual(os.stat(self.dir).st_mode & 0o777, 0o700)
        self.assertTrue(Path(self.dir, "lock").is_file())

    def test_existing_empty_dir_made_private(self):
        """init on an empty dir others can read or write makes it 0700 (on the folder it
        opened), then judges it."""
        for mode in (0o755, 0o775):
            with self.subTest(mode=oct(mode)):
                d = self.tmp / f"pre-{mode:o}"
                d.mkdir()
                os.chmod(d, mode)
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(gs.main(["init", "--dir", str(d)]), 0)
                self.assertEqual(os.stat(d).st_mode & 0o777, 0o700)

    def test_init_judges_the_dir_it_opened(self):
        """init sets the mode on the folder it opened and judges and keeps that same
        descriptor: a path swapped to another folder after the open changes nothing."""
        d, other = self.tmp / "via", self.tmp / "other"
        (self.tmp / "real").mkdir(mode=0o700)
        other.mkdir(mode=0o700)
        os.symlink(self.tmp / "real", d)
        real_open = gs.open_state_dir

        def open_then_swap(path):
            fd = real_open(path)
            os.unlink(d)
            os.symlink(other, d)
            return fd
        gs.open_state_dir = open_then_swap
        self.addCleanup(setattr, gs, "open_state_dir", real_open)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(gs.main(["init", "--dir", str(d)]), 0)
        self.assertEqual(sorted(os.listdir(self.tmp / "real")), ["lock", "state.json"])
        self.assertEqual(os.listdir(other), [])

    def test_status_names_dir_and_instance(self):
        code, data = self.j("status")
        self.assertEqual(code, 0)
        self.assertEqual(data["dir"], self.dir)
        self.assertEqual(data["instance"], self.state()["instance"])
        self.assertIn(self.state()["instance"], self.gs("status")[1].splitlines()[0])

    def test_network_fs_refused(self):
        self.host.mounts("nfs4")
        code, _, err = self.gs("status")
        self.assertEqual(code, 8)
        self.assertIn("nfs4", err)


class Atomic(Case):
    def test_failed_save_leaves_state(self):
        self.req("a")
        before = Path(self.dir, "state.json").read_bytes()
        real = gs.serialize

        def boom(st):
            raise OSError("disk full, injected")
        gs.serialize = boom
        try:
            self.assertEqual(self.req("b")[0], 8)
        finally:
            gs.serialize = real
        after = Path(self.dir, "state.json").read_bytes()
        self.assertEqual(after, before)
        json.loads(after)

    def test_init_failure_is_8(self):
        parent = self.tmp / "ro"
        parent.mkdir(mode=0o500)
        self.addCleanup(os.chmod, parent, 0o700)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = gs.main(["init", "--dir", str(parent / "gs"), "--json"])
        self.assertEqual(code, 8)
        self.assertIn("init failed", out.getvalue())

    def test_failed_init_can_be_redone(self):
        d = str(self.tmp / "fresh")

        def broken():
            raise OSError("no boot id, injected")
        real_boot = self.host.boot_id
        self.host.boot_id = broken
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(gs.main(["init", "--dir", d]), 8)
        self.host.boot_id = real_boot
        self.assertFalse(os.path.exists(d))
        real = gs.serialize

        def boom(st):
            raise OSError("disk full, injected")
        gs.serialize = boom
        try:
            with contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(gs.main(["init", "--dir", d]), 8)
        finally:
            gs.serialize = real
        self.assertFalse(os.path.exists(d))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(gs.main(["init", "--dir", d]), 0)

    def test_state_shape_checked(self):
        self.req("a")
        good = self.state()
        for path, change in (("holds[0].vram_mib", lambda s: s["holds"][0].update(vram_mib="x")),
                             ("boot_id", lambda s: s.update(boot_id=5)),
                             ("holds[0].mode", lambda s: s["holds"][0].update(mode="both")),
                             ("tickets", lambda s: s.update(tickets={}))):
            with self.subTest(path=path):
                st = json.loads(json.dumps(good))
                change(st)
                Path(self.dir, "state.json").write_text(json.dumps(st))
                code, _, err = self.gs("status")
                self.assertEqual(code, 8)
                self.assertIn(path, err)
                self.assertEqual(self.req("b")[0], 8)

    def test_deep_json_is_8(self):
        Path(self.dir, "config.json").write_text("[" * 100000)
        self.assertEqual(self.gs("status")[0], 8)
        self.write_config({})
        Path(self.dir, "state.json").write_text("[" * 100000)
        self.assertEqual(self.gs("status")[0], 8)

    def test_lock_file_kept(self):
        ino = os.stat(Path(self.dir, "lock")).st_ino
        for i in range(25):
            self.req(f"h{i}")
            self.j("release", "--holder", f"h{i}")
        self.assertEqual(os.stat(Path(self.dir, "lock")).st_ino, ino)

    def test_signals_masked_in_locked_section(self):
        with gs.locked(self.dir):
            mask = signal.pthread_sigmask(signal.SIG_BLOCK, [])
        for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            self.assertIn(s, mask)
        self.assertNotIn(signal.SIGTERM, signal.pthread_sigmask(signal.SIG_BLOCK, []))

    def test_no_subprocess_under_lock(self):
        with gs.locked(self.dir):
            with self.assertRaises(RuntimeError):
                gs.Host().run(["true"], 1)

    def test_format_guard(self):
        st = self.state()
        st["format"] = gs.FORMAT + 1
        Path(self.dir, "state.json").write_text(json.dumps(st))
        self.assertEqual(self.gs("status")[0], 9)
        self.assertEqual(self.req("a")[0], 9)

    def test_unparsable_state_left_untouched(self):
        Path(self.dir, "state.json").write_text("{not json")
        self.assertEqual(self.req("a")[0], 8)
        self.assertEqual(Path(self.dir, "state.json").read_text(), "{not json")


class Lease(Case):
    config = {"grace_s": 1}

    def test_stale_lease_reclaimed_after_lease_plus_grace(self):
        self.assertEqual(self.req("a", "shared", 1000, 30, "--lease", 1)[0], 0)
        self.host.advance(1.5)
        self.assertEqual(self.acq("b", "exclusive")[0], 3)
        self.assertIn("a", self.holds())
        self.host.advance(1.0)
        code, data = self.j("status")
        self.assertIn({"kind": "reclaimed", "id": self.holds()["a"]["id"], "holder": "a",
                       "why": "lease-expired"}, data["pending"])
        self.assertEqual(self.acq("b", "exclusive")[0], 0)
        self.assertEqual(set(self.holds()), {"b"})

    def test_wall_clock_step_does_not_expire(self):
        self.req("a", "shared", 1000, 30, "--lease", 1)
        self.host.wall += 86400
        self.assertEqual(self.j("status")[1]["pending"], [])
        self.assertEqual(self.acq("b", "exclusive")[0], 3)
        self.assertIn("a", self.holds())

    def test_boot_change_drops_all(self):
        self.req("a", "exclusive")
        self.req("b", "exclusive")
        self.host.boot = "boot-b"
        self.assertEqual(self.req("c", "exclusive")[0], 0)
        self.assertEqual(set(self.holds()), {"c"})
        self.assertEqual(self.tickets(), {})

    def test_boot_change_forgets_the_last_release(self):
        """freed_bt is a boot-time value: after a reboot it must not hold grants back."""
        self.req("a", "exclusive")
        self.host.bt = 900000.0
        self.j("release", "--holder", "a")
        self.assertEqual(self.state()["freed_bt"], 900000.0)
        self.host.boot, self.host.bt = "boot-b", 10.0
        self.assertEqual(self.req("b", "exclusive")[0], 0)
        self.assertNotIn("freed_bt", self.state())

    def test_unreadable_boot_id_is_8(self):
        def broken():
            raise OSError("no boot id, injected")
        self.host.boot_id = broken
        self.assertEqual(self.gs("status")[0], 8)
        self.assertEqual(self.req("a")[0], 8)

    def test_renew_keeps_and_clears_stale(self):
        self.req("a", "shared", 1000, 30, "--lease", 1)
        self.host.used = 4000  # blind: memory above the floor, so not provably gone
        self.host.advance(3)
        self.req("x")  # sweeps: a is stale
        self.assertTrue(self.holds()["a"]["stale"])
        self.assertIn("STALE", self.gs("status")[1])
        self.assertEqual(self.j("renew", "--holder", "a")[0], 0)
        self.assertFalse(self.holds()["a"]["stale"])


class Refused(Case):
    """A refused command still saves what its own sweep did, and nothing of its body."""
    config = {"grace_s": 1}

    def stale_a(self):
        """Hold a, its lease past lease + grace on a quiet card: the next sweep reclaims it."""
        hid = self.req("a", "shared", 1000, 30, "--lease", 1)[1]["hold"]["id"]
        self.host.advance(2.5)
        return hid

    def section(self, body):
        d = gs.resolve_dir(self.dir)
        gs.open_dir(d)
        cfg = gs.load_config(d)[0]
        return gs.transact(d, cfg, gs.take_reading(cfg), body)

    # an id never filed is refused (5); the reclaimed hold's own id now answers 0 with its
    # outcome (08ad D4: a release of an ended id), so it no longer makes a refusal
    UNKNOWN = "g-0123456789abcdef"

    def test_refusal_saves_the_sweep(self):
        self.stale_a()
        code, data = self.j("release", "--id", self.UNKNOWN)
        self.assertEqual(code, 5)
        self.assertIn(f"no hold {self.UNKNOWN}", data["error"])
        self.assertEqual(self.holds(), {})
        self.assertIn("freed_bt", self.state())

    def test_refusal_saves_no_partial_body_change(self):
        self.stale_a()

        def body(ctx):
            ctx.st["seq"] += 100
            ctx.st["tickets"].append({"id": "t-partial"})
            raise gs.Fail(7, "refused after a partial change, injected")
        seq = self.state()["seq"]
        with self.assertRaises(gs.Fail) as e:
            self.section(body)
        self.assertEqual((e.exception.code, e.exception.msg),
                         (7, "refused after a partial change, injected"))
        st = self.state()
        self.assertEqual((st["holds"], st["tickets"], st["seq"]), ([], [], seq))

    def test_no_op_refusal_writes_nothing(self):
        self.req("a", "shared")
        path = Path(self.dir, "state.json")
        before = (os.stat(path).st_ino, path.read_bytes())
        self.assertEqual(self.gs("release", "--id", "g-unknown")[0], 5)
        self.assertEqual((os.stat(path).st_ino, path.read_bytes()), before)

    def test_failed_swept_save_keeps_the_refusal(self):
        """A full disk while saving the swept state: the refusal still goes out as itself,
        the old state stands and no temp file is left behind."""
        self.stale_a()
        hid = self.UNKNOWN
        path = Path(self.dir, "state.json")
        before = path.read_bytes()
        real = gs.serialize

        def boom(st):
            raise OSError("disk full, injected")
        gs.serialize = boom
        try:
            code, out, err = self.gs("release", "--id", hid)
        finally:
            gs.serialize = real
        self.assertEqual(code, 5)
        self.assertIn(f"no hold {hid}: it expired, was reclaimed, released or cancelled", err)
        self.assertNotIn("could not be written", out + err)
        self.assertEqual(path.read_bytes(), before)
        self.assertNotIn(gs.TMP, os.listdir(self.dir))


class Timeouts(Case):
    def test_wait_timeout_exits_3_naming_holder(self):
        self.req("a", "exclusive")
        code, data = self.req("b", "exclusive", 1000, 30, "--max-wait", 2)
        self.assertEqual(code, 3)
        tid = data["ticket"]["id"]
        t0 = self.host.slept
        code, out, err = self.gs("wait", "--ticket", tid, "--timeout", 1, "--poll", 0.2)
        self.assertEqual(code, 3)
        self.assertLessEqual(self.host.slept - t0, 3)
        self.assertIn("hold ", out)
        self.assertIn(" a exclusive", out)
        self.assertIn("expected end", out)
        self.assertIn("(yours)", out)
        self.assertIn("b", self.tickets())

    def test_max_wait_exits_4_ticket_gone(self):
        self.req("a", "exclusive")
        tid = self.req("b", "exclusive", 1000, 30, "--max-wait", 1)[1]["ticket"]["id"]
        code, out, _ = self.gs("wait", "--ticket", tid, "--timeout", 600, "--poll", 5)
        self.assertEqual(code, 4)
        self.assertIn("ask the operator", out)
        self.assertEqual(self.tickets(), {})

    def test_acquire_timeout_cancels_its_ticket(self):
        self.req("a", "exclusive")
        self.assertEqual(self.acq("b", "exclusive", 1000, 2)[0], 3)
        self.assertEqual(self.tickets(), {})
        code, _ = self.acq("c", "exclusive", 1000, 2, "--keep-ticket")
        self.assertEqual(code, 3)
        self.assertIn("c", self.tickets())

    def test_unpolled_ticket_dropped(self):
        self.req("a", "exclusive")
        self.req("b", "exclusive")
        self.host.advance(121)
        pending = self.j("status")[1]["pending"]
        self.assertEqual([p["why"] for p in pending], ["ticket-expired"])
        self.req("c", "shared")
        self.assertNotIn("b", self.tickets())

    def test_ticket_ttl_is_per_ticket(self):
        self.req("a", "exclusive")
        tid = self.req("b", "exclusive", 1000, 30, "--ttl", 100)[1]["ticket"]["id"]
        self.host.advance(60)
        self.assertEqual(self.gs("wait", "--ticket", tid, "--timeout", 0)[0], 3)
        self.host.advance(120)
        self.assertEqual(self.gs("wait", "--ticket", tid, "--timeout", 0)[0], 5)

    def test_unclaimed_grant_dropped(self):
        self.req("a", "exclusive")
        self.req("b", "exclusive")
        self.j("release", "--holder", "a")
        self.assertFalse(self.holds()["b"]["claimed"])
        self.host.advance(121)
        self.req("c", "shared")
        self.assertNotIn("b", self.holds())

    def test_immediate_grant_is_claimed(self):
        self.req("a", "exclusive")
        self.assertTrue(self.holds()["a"]["claimed"])
        self.host.advance(600)
        self.j("renew", "--holder", "a")
        self.req("c", "shared")
        self.assertIn("a", self.holds())

    def test_wait_claims_grant_and_is_idempotent(self):
        self.req("a", "exclusive")
        tid = self.req("b", "exclusive")[1]["ticket"]["id"]
        self.j("release", "--holder", "a")
        self.assertEqual(self.gs("wait", "--ticket", tid, "--timeout", 0)[0], 0)
        self.assertTrue(self.holds()["b"]["claimed"])
        self.assertEqual(self.gs("wait", "--ticket", tid, "--timeout", 0)[0], 0)

    def test_poll_longer_than_ttl_keeps_the_ticket(self):
        self.req("a", "exclusive")
        tid = self.req("b", "exclusive")[1]["ticket"]["id"]
        code = self.gs("wait", "--ticket", tid, "--timeout", 300, "--poll", 200)[0]
        self.assertEqual(code, 3)
        self.assertIn("b", self.tickets())

    def test_non_finite_and_huge_values_refused(self):
        bad = [("--est-min", "nan"), ("--est-min", "inf"), ("--est-min", 20000),
               ("--max-wait", "nan"), ("--max-wait", "inf"), ("--ttl", 10)]
        for flag, v in bad:
            with self.subTest(flag=flag, v=v):
                code, _ = self.j("request", "--holder", "a", "--purpose", "p", "--mode",
                                 "shared", "--vram", 1000, "--est-min", 30, flag, v)
                self.assertEqual(code, 2)
        self.assertEqual(self.holds(), {})
        self.req("x", "exclusive")
        tid = self.req("b", "exclusive")[1]["ticket"]["id"]
        for flag, v in (("--timeout", "nan"), ("--timeout", "inf"), ("--poll", "nan")):
            with self.subTest(cmd="wait", flag=flag):
                args = {"--timeout": 1, "--poll": 1}
                args[flag] = v
                self.assertEqual(self.gs("wait", "--ticket", tid, *sum(args.items(), ()))[0], 2)
        code, _ = self.acq("c", "exclusive", 1000, "inf")
        self.assertEqual(code, 2)
        self.assertNotIn("c", self.tickets())

    def test_every_cli_number_bounded(self):
        base = ["--holder", "a", "--purpose", "p", "--mode", "shared", "--vram", 1000,
                "--est-min", 30]
        bad = [("--lease", "1" + "0" * 400), ("--lease", 86401), ("--lease", 0),
               ("--priority", 101), ("--priority", -101), ("--vram", 1 << 30),
               ("--ttl", 89), ("--ttl", 1801)]
        for flag, v in bad:
            with self.subTest(flag=flag, v=v):
                self.assertEqual(self.j("request", *base, flag, v)[0], 2)
        self.assertEqual(self.holds(), {})
        self.assertEqual(self.j("request", *base, "--lease", 86400)[0], 0)
        self.assertEqual(self.j("status")[0], 0)
        tid = self.req("b", "exclusive")[1]["ticket"]["id"]
        for poll in (0, 3601):
            with self.subTest(poll=poll):
                self.assertEqual(self.gs("wait", "--ticket", tid, "--timeout", 1,
                                         "--poll", poll)[0], 2)

    def test_every_config_key_bounded(self):
        bad = {"lease_s": 86401, "grace_s": 86401, "poll_s": float("inf"),
               "poll_s ": 0, "ticket_ttl_s": 60, "max_wait_min": 10081, "reserve_mib": -1,
               "idle_floor_mib": 1 << 25, "device": 1024, "total_mib": 0}
        for k, v in bad.items():
            with self.subTest(key=k):
                self.write_config({k.strip(): v})
                self.assertEqual(self.gs("status")[0], 8)
        self.write_config({"poll_s": float("nan")})
        self.assertEqual(self.gs("status")[0], 8)
        self.write_config({"grace_s": True})
        self.assertEqual(self.gs("status")[0], 8)

    def test_corrupt_stored_value_blocks_no_one(self):
        self.req("a", "exclusive")
        st = self.state()
        st["holds"][0]["est_min"] = float("inf")
        Path(self.dir, "state.json").write_text(json.dumps(st))
        self.assertEqual(self.gs("status")[0], 0)
        self.assertIn("unknown host time", self.gs("status")[1])
        tid = self.req("b", "exclusive")[1]["ticket"]["id"]
        self.assertEqual(self.gs("wait", "--ticket", tid, "--timeout", 1)[0], 3)

    def test_lease_and_max_wait_validated(self):
        self.assertEqual(self.req("a", "shared", 1000, 30, "--lease", 0)[0], 2)
        self.assertEqual(self.req("a", "shared", 1000, 30, "--max-wait", 0)[0], 2)
        self.assertEqual(self.holds(), {})

    def test_acquire_json_carries_the_warning(self):
        self.req("a", "exclusive", 1000, 120)
        code, data = self.acq("b", "exclusive", 1000, 1, "--max-wait", 10)
        self.assertEqual(code, 3)
        self.assertIn("--max-wait ends before", data["warning"])

    def test_short_max_wait_warns(self):
        self.req("a", "exclusive", 1000, 120)
        code, data = self.req("b", "exclusive", 1000, 30, "--max-wait", 10)
        self.assertIn("--max-wait ends before", data["warning"])
        self.j("release", "--holder", "b")
        code, data = self.req("b", "exclusive", 1000, 30, "--max-wait", 180)
        self.assertIsNone(data["warning"])


class Order(Case):
    def test_exclusive_blocks_later_shared(self):
        self.req("a", "shared", 1000)
        self.assertEqual(self.req("b", "exclusive", 1000)[0], 3)
        # 08ad D12: c's 60 min end after b's expected start (a's 30 min end), so it is not
        # backfilled past b
        self.assertEqual(self.req("c", "shared", 1000, 60)[0], 3)
        self.j("release", "--holder", "a")
        self.assertEqual(set(self.holds()), {"b"})
        self.assertIn("c", self.tickets())

    def test_higher_priority_first(self):
        self.req("a", "exclusive")
        self.req("b", "exclusive")
        self.req("c", "exclusive", 1000, 30, "--priority", 5)
        self.j("release", "--holder", "a")
        self.assertEqual(set(self.holds()), {"c"})

    def test_no_passing(self):
        self.req("a", "shared", 18000)
        self.assertEqual(self.req("b", "shared", 6000)[0], 3)
        # 08ad D12: c's 60 min end after b's expected start (a's 30 min end): no backfill
        self.assertEqual(self.req("c", "shared", 1000, 60)[0], 3)


class FitsBeside(Case):
    config = {"reserve_mib": 1000}

    def test_fits_beside(self):
        self.assertEqual(self.req("a", "shared", 18000)[0], 0)
        self.assertEqual(self.req("b", "shared", 6000)[0], 3)
        self.j("release", "--holder", "b")
        self.assertEqual(self.req("c", "shared", 4000)[0], 0)

    def test_vram_above_cap_refused(self):
        self.assertEqual(self.req("a", "shared", 23500)[0], 7)


class OneEntry(Case):
    def test_holder_with_hold_refused(self):
        self.req("a", "shared")
        code, data = self.req("a", "shared")
        self.assertEqual(code, 7)
        self.assertIn("release first", data["error"])

    def test_holder_with_ticket_refused(self):
        self.req("x", "exclusive")
        self.assertEqual(self.req("b", "exclusive")[0], 3)
        code, data = self.req("b", "shared")
        self.assertEqual(code, 7)
        self.assertIn("one entry per holder", data["error"])

    def test_grant_pass_skips_holder_with_hold(self):
        self.req("b", "shared")
        st = self.state()
        st["seq"] += 1
        t = dict(st["holds"][0], id="g-dup", seq=st["seq"], polled_bt=self.host.bt,
                 max_wait_s=3600)
        st["tickets"].append(t)
        cfg = gs.load_config(self.dir)[0]
        reading = gs.take_reading(cfg)
        ev = gs.grant_pass(st, reading, cfg, gs.clock())
        self.assertEqual([e[0] for e in ev], ["skipped"])
        self.assertEqual(len(st["holds"]), 1)


class Holder(Case):
    def test_release_and_renew_by_holder(self):
        self.req("a", "shared")
        self.assertEqual(self.j("renew", "--holder", "a")[0], 0)
        self.assertEqual(self.j("release", "--holder", "a")[0], 0)
        self.assertEqual(self.holds(), {})

    def test_release_by_holder_cancels_ticket(self):
        self.req("x", "exclusive")
        self.req("b", "exclusive")
        self.assertEqual(self.j("release", "--holder", "b")[0], 0)
        self.assertEqual(self.tickets(), {})

    def test_release_with_no_entry_is_0(self):
        code, out, _ = self.gs("release", "--holder", "nobody")
        self.assertEqual(code, 0)
        self.assertIn("no entry", out)
        self.assertEqual(self.gs("release", "--id", "g-unknown")[0], 5)

    def test_renew_gone_is_12(self):
        self.assertEqual(self.j("renew", "--id", "g-unknown")[0], 12)
        self.req("x", "exclusive")
        self.req("b", "exclusive")
        self.assertEqual(self.j("renew", "--holder", "b")[0], 12)

    def test_release_ticket_that_was_granted(self):
        self.req("a", "exclusive")
        tid = self.req("b", "exclusive")[1]["ticket"]["id"]
        self.req("c", "exclusive")
        self.j("release", "--holder", "a")
        self.assertEqual(self.j("release", "--ticket", tid)[0], 0)
        self.assertEqual(set(self.holds()), {"c"})


class Readings(Case):
    def test_failed_reading_grants_nothing(self):
        self.host.smi_rc = 1
        code, out, _ = self.gs("request", "--holder", "a", "--purpose", "p", "--mode", "shared",
                               "--vram", 1000, "--est-min", 5)
        self.assertEqual(code, 3)
        self.assertIn("VRAM reading failed", out)
        self.assertEqual(self.holds(), {})

    def test_over_cap_ticket_dropped_not_blocking(self):
        """Filed while the reading failed, an over-cap ticket must not hold the queue."""
        self.host.smi_rc = 1
        big = self.req("big", "shared", 23500, 30, "--priority", 5)[1]["ticket"]["id"]
        small = self.req("small", "shared", 1000)[1]["ticket"]["id"]
        self.host.smi_rc = 0
        self.assertEqual(self.gs("wait", "--ticket", small, "--timeout", 0)[0], 0)
        self.assertEqual(self.gs("wait", "--ticket", big, "--timeout", 0)[0], 5)

    def test_implausible_reading_refused(self):
        self.host.used = -5
        self.assertIn("implausible", self.gs("status")[1])

    def test_total_not_above_reserve(self):
        self.write_config({"total_mib": 1000})
        self.assertEqual(self.gs("status")[0], 8)
        self.write_config({})
        self.host.total = 1000
        self.assertIn("nothing above the reserve", self.gs("status")[1])

    def test_measure_false_grants_unmeasured(self):
        self.write_config({"measure": False, "total_mib": 24000})
        self.host.smi_rc = 1
        code, out, _ = self.gs("request", "--holder", "a", "--purpose", "p", "--mode", "shared",
                               "--vram", 1000, "--est-min", 5)
        self.assertEqual(code, 0)
        self.assertIn("unmeasured", out)

    def test_measure_false_needs_total(self):
        self.write_config({"measure": False})
        self.assertEqual(self.gs("status")[0], 8)

    def test_reserve_below_floor_refused(self):
        self.write_config({"reserve_mib": 256, "idle_floor_mib": 512})
        code, _, err = self.gs("status")
        self.assertEqual(code, 8)
        self.assertIn("reserve_mib", err)

    def test_config_show(self):
        self.write_config({"lease_s": 99, "future_key": 1})
        code, out, _ = self.gs("config", "show")
        self.assertEqual(code, 0)
        self.assertIn("lease_s = 99 (config.json)", out)
        self.assertIn("future_key", out)

    def test_default_reading_commands(self):
        self.assertEqual(gs._argv(gs.DEFAULTS["smi_cmd"], {"device": 1})[-1], "1")
        self.assertIn("--query-gpu=memory.used,memory.total", gs.DEFAULTS["smi_cmd"])


class Accounting(Case):
    """The pilot's shapes, scaled to a 24000 MiB card: a trainer holds 18000 and its
    grandchild lists 17000; a sampler renders through an app server it did not start."""

    def setup_trainer(self, listed=17000, server=300):
        h = self.host
        h.add_proc(1, 0, 1)
        h.add_proc(100, 1, 50)   # the trainer's attached wrapper
        h.add_proc(101, 100, 51)
        h.add_proc(102, 101, 52)  # its grandchild uses the card
        h.add_proc(300, 1, 60)   # an app server, not below any hold
        h.apps, h.used = [], 512  # granted on a quiet card, then attached and loaded
        self.assertEqual(self.req("trainer", "shared", 18000)[0], 0)
        st = self.state()
        st["holds"][0]["pids"] = [{"pid": 100, "start_ticks": 50}]
        Path(self.dir, "state.json").write_text(json.dumps(st))
        h.apps = [[102, listed], [300, server]]
        h.used = listed + server + 512

    def test_pilot_sighted_by_ancestry(self):
        self.setup_trainer()
        code, data = self.j("status")
        self.assertTrue(data["reading"]["sighted"])
        self.assertEqual(data["unaccounted_mib"], 300)
        self.assertEqual(self.req("sampler", "shared", 2000)[0], 0)

    def test_app_server_memory_is_unaccounted(self):
        self.setup_trainer(server=2300)
        self.assertEqual(self.j("status")[1]["unaccounted_mib"], 2300)
        self.assertEqual(self.req("other", "shared", 3000)[0], 3)

    def test_ancestor_start_time_must_match(self):
        self.setup_trainer()
        self.host.add_proc(100, 1, 999)  # a reused PID: another process now
        self.assertEqual(self.j("status")[1]["unaccounted_mib"], 17300)

    def test_sighted_needs_initial_namespace(self):
        self.setup_trainer()
        self.host.set_ns(OTHER_NS)
        data = self.j("status")[1]
        self.assertFalse(data["reading"]["sighted"])
        self.assertEqual(data["unaccounted_mib"], 17300)

    def test_unlisted_memory_counted(self):
        """Sighted, with memory the apps list does not show (within slack_card)."""
        self.host.add_proc(1, 0, 1)
        self.host.add_proc(300, 1, 60)
        self.host.apps = [[300, 1000]]
        self.host.used = 1000 + 512 + 800
        data = self.j("status")[1]
        self.assertTrue(data["reading"]["sighted"])
        self.assertEqual(data["unaccounted_mib"], 1800)

    def test_empty_readable_list_is_blind(self):
        self.host.apps = []
        self.host.used = 9000
        self.assertFalse(self.j("status")[1]["reading"]["sighted"])

    def test_blind_loaded_holder_refuses_shared(self):
        self.req("trainer", "shared", 18000)
        self.host.used = 17500
        self.assertEqual(self.req("sampler", "shared", 2000)[0], 3)

    def test_exact_cap_fits_an_idle_card(self):
        """The idle floor is counted once, in the reserve: total − reserve fits."""
        self.assertEqual(self.host.used, 512)
        self.assertEqual(self.req("whole", "exclusive", 24000 - 1024)[0], 0)

    def test_blind_quiet_card_grants(self):
        self.req("trainer", "shared", 18000)
        self.assertEqual(self.req("sampler", "shared", 2000)[0], 0)

    def test_measured_guard(self):
        """Sighted, all memory attributed, but the card's use plus the request is over."""
        self.setup_trainer(listed=22000, server=0)
        self.host.apps = [[102, 22000]]
        self.host.used = 22512
        self.assertEqual(self.j("status")[1]["unaccounted_mib"], 0)
        self.assertEqual(self.req("sampler", "shared", 1000)[0], 3)


class Sweep3(Case):
    config = {"grace_s": 1}

    def expire(self):
        self.req("old", "shared", 2000, 30, "--lease", 1)
        self.host.advance(3)

    def test_sighted_unattributed_app_keeps_it_stale(self):
        self.host.add_proc(400, 1, 70)
        self.host.apps = [[400, 1500]]
        self.host.used = 2012
        self.expire()
        self.req("x", "shared", 100)
        self.assertTrue(self.holds()["old"]["stale"])

    def test_sighted_all_attributed_reclaimed(self):
        self.host.add_proc(1, 0, 1)
        self.host.add_proc(500, 1, 80)
        self.host.apps = []
        self.host.used = 512
        self.req("live", "shared", 3000)
        st = self.state()
        st["holds"][0]["pids"] = [{"pid": 500, "start_ticks": 80}]
        Path(self.dir, "state.json").write_text(json.dumps(st))
        self.expire()
        self.host.apps = [[500, 2500]]
        self.host.used = 3012
        self.req("x", "shared", 100)
        self.assertNotIn("old", self.holds())

    def test_blind_coholder_keeps_it_stale(self):
        self.req("co", "shared", 3000)
        self.expire()
        self.req("x", "shared", 100)
        self.assertTrue(self.holds()["old"]["stale"])

    def test_blind_hold_granted_after_reading_left_out(self):
        self.expire()
        st = self.state()
        cfg = gs.load_config(self.dir)[0]
        reading = gs.take_reading(cfg)
        self.host.advance(0.5)
        later = dict(st["holds"][0], id="g-later", holder="later",
                     granted_bt=self.host.bt, renewed_bt=self.host.bt)
        st["holds"].append(later)
        ev = gs.sweep(st, reading, cfg, gs.clock(), self.host.boot)
        self.assertIn(("reclaimed", "lease-expired"), [(e[0], e[3]) for e in ev])

    def test_measure_false_keeps_it_stale(self):
        self.write_config({"measure": False, "total_mib": 24000})
        self.expire()
        self.req("x", "shared", 100)
        self.assertTrue(self.holds()["old"]["stale"])


class Freed(Case):
    """A reading older than the last release or reclaim grants nothing: the job that
    released may have loaded memory after the reading and left it behind."""

    def test_release_records_when(self):
        self.req("a", "exclusive")
        self.host.advance(7)
        self.j("release", "--holder", "a")
        self.assertEqual(self.state()["freed_bt"], self.host.bt)

    def test_reading_older_than_release_grants_nothing(self):
        self.req("a", "exclusive")
        self.req("b", "exclusive")
        cfg = gs.load_config(self.dir)[0]
        old = gs.take_reading(cfg)
        self.host.advance(1)
        st = self.state()
        st["holds"] = []
        st["freed_bt"] = self.host.bt
        self.assertEqual(gs.grant_pass(st, old, cfg, gs.clock()), [])
        self.assertEqual(len(st["tickets"]), 1)
        fresh = gs.take_reading(cfg)
        self.assertEqual([e[0] for e in gs.grant_pass(st, fresh, cfg, gs.clock())], ["granted"])


if __name__ == "__main__":
    unittest.main()
