"""Dependencies, outcomes, the computed format and the foreign-writer marker.

A ticket filed `--after ID` is placed once that entry has ended, however; `--after-ok ID`
once it has ended ok, and is ended (its waiter exits 13) when it ends otherwise. Until then
the ticket holds no place in the queue. Every end records an outcome; the state is written
at format 3 while a ticket waits on a dependency (older scripts are refused), else at 2; a
write by an older script or a hand edit is detected by the file's identity.

In-process on the fake host of helpers.py, except the run class (real processes through
driver.py). Invented figures on a card of 24000 MiB. Each check has a mutant in
test_mutants.py.
"""
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import SCRIPT, Case, driver, gs, real_dir  # noqa: E402

GS = gs


def hid(data):
    return data["hold"]["id"]


def tid(data):
    return data["ticket"]["id"]


class DepCase(Case):
    def hold(self, holder, mode="shared", vram=1000, *extra):
        code, data = self.req(holder, mode, vram, 30, *extra)
        self.assertEqual(code, 0, data)
        return hid(data)

    def ticket(self, holder, mode="shared", vram=1000, *extra):
        code, data = self.req(holder, mode, vram, 30, *extra)
        self.assertEqual(code, 3, data)
        return tid(data)

    def release(self, *args):
        code, data = self.j("release", *args, "--verify-timeout", 0)
        self.assertEqual(code, 0, data)
        return data

    def wait(self, t, timeout=0):
        return self.j("wait", "--ticket", t, "--timeout", timeout, "--poll", 0.2)

    def outcome(self, xid):
        return (self.state().get("outcomes") or {}).get(xid, {}).get("end")


class Order(DepCase):
    def test_after_waits_for_dependency(self):
        """A shared ticket that would fit waits for the hold it names, then is granted."""
        a = self.hold("a")
        b = self.ticket("b", "shared", 1000, "--after", a)
        self.assertEqual(self.wait(b)[0], 3)
        code, out, _ = self.gs("status")
        self.assertIn(f"after {a} (waiting): waits on its dependencies", out)
        self.release("--id", a)
        self.assertEqual(self.wait(b)[0], 0)
        self.assertEqual(set(self.holds()), {"b"})
        self.assertNotIn("after", self.holds()["b"])

    def test_dependent_ahead_does_not_block_its_dependency(self):
        """A priority-5 dependent sits ahead of its own priority-0 dependency in queue order;
        it holds no place, so the dependency is granted when the card frees."""
        a = self.hold("a", "exclusive")
        d = self.ticket("d", "exclusive")
        self.ticket("x", "exclusive", 1000, "--priority", 5, "--after", d)
        self.release("--id", a)
        self.assertEqual(self.wait(d)[0], 0)
        self.assertEqual(set(self.holds()), {"d"})
        self.assertEqual(set(self.tickets()), {"x"})


class Fail(DepCase):
    def test_after_ok_failure_ends_dependent_13(self):
        a = self.hold("a")
        b = self.ticket("b", "shared", 1000, "--after-ok", a)
        self.release("--id", a, "--outcome", "failed")
        code, out, err = self.gs("wait", "--ticket", b, "--timeout", 0)
        self.assertEqual(code, 13)
        self.assertIn(f"ticket {b} ended: dependency {a} ended failed", out + err)
        self.assertEqual(self.outcome(b), "cancelled")
        self.assertEqual(self.tickets(), {})

    def test_chain_ends_in_one_sweep(self):
        """a's hold fails; b waits --after-ok a, c --after-ok b: both end in the release's own
        locked section, not one per later command."""
        a = self.hold("a")
        b = self.ticket("b", "shared", 1000, "--after-ok", a)
        c = self.ticket("c", "shared", 1000, "--after-ok", b)
        self.release("--id", a, "--outcome", "failed")
        self.assertEqual(self.tickets(), {})
        self.assertEqual((self.outcome(b), self.outcome(c)), ("cancelled", "cancelled"))
        self.assertEqual(self.wait(c)[0], 13)

    def test_run_exit_codes_record_ok_and_failed(self):
        """run records its command's end: ok on exit 0, failed on any other exit or a
        signal. Real processes through driver.py, on a state dir of their own."""
        tmp = Path(tempfile.mkdtemp(prefix="gs-deps-")).resolve()
        self.addCleanup(shutil.rmtree, tmp, True)
        d = real_dir(tmp)

        def run_cmd(holder, *cmd):
            p = driver(["run", "--dir", d, "--json", "--holder", holder, "--purpose", "p",
                        "--mode", "exclusive", "--vram", 1000, "--est-min", 5, "--timeout", 10,
                        "--", *cmd])
            out, _ = p.communicate(timeout=60)
            return json.loads(out)["hold"]
        ok = run_cmd("r1", "true")
        bad = run_cmd("r2", "false")
        sig = run_cmd("r3", "sh", "-c", "kill -TERM $$")
        outs = json.loads(Path(d, "state.json").read_text())["outcomes"]
        self.assertEqual([outs[x]["end"] for x in (ok, bad, sig)], ["ok", "failed", "failed"])

    def test_every_dependent_of_one_end_gets_13(self):
        """One end fails more dependents than ended keeps (ENDED_MAX): each waiter still
        exits 13 with the reason, from its outcome."""
        a = self.hold("a")
        ids = [self.ticket(f"t{i}", "shared", 100, "--after-ok", a, "--ttl", 1800)
               for i in range(2 * GS.ENDED_MAX)]
        self.release("--id", a, "--outcome", "failed")
        for t in ids:
            code, data = self.wait(t)
            self.assertEqual(code, 13, (t, data))
            self.assertEqual(data["ended"], f"dependency {a} ended failed")

    def test_dependency_ended_in_a_sweep(self):
        """A dependency reclaimed by the sweep (its lease long past, its memory gone) ends an
        --after-ok ticket at the next command."""
        a = self.hold("a")
        b = self.ticket("b", "shared", 1000, "--after-ok", a, "--ttl", 1800)
        self.host.advance(1000)
        code, out, err = self.gs("wait", "--ticket", b, "--timeout", 0)
        self.assertEqual(code, 13)
        self.assertIn("ended reclaimed", out + err)


class Outcomes(DepCase):
    def test_plain_release_does_not_meet_after_ok(self):
        a = self.hold("a")
        b = self.ticket("b", "shared", 1000, "--after-ok", a)
        self.release("--id", a)
        self.assertEqual(self.outcome(a), "released")
        self.assertEqual(self.wait(b)[0], 13)
        self.assertEqual(self.holds(), {})

    def test_release_outcome_flag(self):
        a = self.hold("a")
        b = self.ticket("b", "shared", 1000, "--after-ok", a)
        self.assertEqual(self.release("--id", a, "--outcome", "ok")["outcome"], "ok")
        self.assertEqual(self.outcome(a), "ok")
        self.assertEqual(self.wait(b)[0], 0)
        self.release("--holder", "b", "--outcome", "failed")
        self.assertEqual(self.outcome(b), "failed")
        self.assertEqual(self.j("release", "--holder", "a", "--outcome", "maybe")[0], 2)
        h = self.hold("h", "exclusive")
        t = self.ticket("t", "exclusive")
        code, data = self.j("release", "--ticket", t, "--outcome", "ok")
        self.assertEqual(code, 2)
        self.assertIn("--outcome applies to a hold", data["error"])
        self.assertIn("t", self.tickets())  # nothing done
        self.release("--ticket", h, "--outcome", "ok")  # --ticket names a hold too
        self.assertEqual(self.outcome(h), "ok")

    def test_every_end_records_an_outcome(self):
        """cancel, break, max-wait and the TTL each record theirs."""
        a = self.hold("a", "exclusive")
        t1 = self.ticket("t1", "exclusive")
        self.release("--ticket", t1)
        self.assertEqual(self.outcome(t1), "cancelled")
        t2 = self.ticket("t2", "exclusive")
        self.host.advance(200)  # past the default TTL of 120 s, unpolled
        self.assertEqual(self.j("renew", "--id", a)[0], 0)
        self.assertEqual(self.outcome(t2), "cancelled")
        code, _ = self.j("break", "--id", a, "--operator-approved", "--reason", "test")
        self.assertEqual(code, 0)
        self.assertEqual(self.outcome(a), "broken")

    def test_referenced_outcome_kept_past_24h(self):
        """An outcome a waiting ticket names outlives OUTCOME_KEEP_S: b waits --after-ok a
        and behind c's exclusive hold for 25 hours, polled within its TTL."""
        a = self.hold("a", "exclusive")
        c = self.ticket("c", "exclusive", 1000, "--ttl", 1800)
        b = self.ticket("b", "exclusive", 1000, "--after-ok", a, "--ttl", 1800,
                        "--max-wait", 2000)
        self.release("--id", a, "--outcome", "ok")
        # c is ahead of b and takes the card; b waits behind its exclusive hold
        self.assertEqual(self.wait(c)[0], 0)
        for _ in range(int(GS.OUTCOME_KEEP_S / 500) + 4):
            self.host.advance(500)  # inside c's lease and b's TTL
            self.assertEqual(self.j("renew", "--holder", "c")[0], 10)  # b, at the head, waits on c (protocol.md § Yield)
            self.assertEqual(self.wait(b)[0], 3)
        self.assertEqual(self.outcome(a), "ok")
        self.release("--holder", "c")
        self.assertEqual(self.wait(b)[0], 0)

    def test_unreferenced_outcome_dropped_after_24h(self):
        a = self.hold("a")
        self.release("--id", a)
        self.host.advance(GS.OUTCOME_KEEP_S + 1)
        self.hold("b")
        self.assertIsNone(self.outcome(a))

    def test_outcomes_bounded(self):
        """At most OUTCOMES_MAX unreferenced outcomes: the oldest go first."""
        st = self.state()
        st["outcomes"] = {f"g-{i:08x}": {"end": "released", "bt": self.host.bt - 100 + i * 0.01}
                          for i in range(GS.OUTCOMES_MAX)}
        Path(self.dir, "state.json").write_text(json.dumps(st))
        a = self.hold("a")
        self.release("--id", a)
        outs = self.state()["outcomes"]
        self.assertEqual(len(outs), GS.OUTCOMES_MAX)
        self.assertIn(a, outs)
        self.assertNotIn("g-00000000", outs)
        self.assertIn("g-00000001", outs)


class Prune(DepCase):
    """Every write keeps outcomes within their bound, a refused command's swept state
    included: a sweep adds outcomes and drops tickets, which lowers the bound."""

    def fill(self, bt):
        st = self.state()
        st["outcomes"] = {f"g-{i:08x}": {"end": "released", "bt": bt + i * 0.001}
                          for i in range(GS.OUTCOMES_MAX)}
        Path(self.dir, "state.json").write_text(json.dumps(st))

    def still_usable(self):
        self.assertLessEqual(len(self.state()["outcomes"]), GS.OUTCOMES_MAX)
        self.assertEqual(self.gs("status")[0], 0)
        self.assertEqual(self.req("z")[0], 0)

    def test_refused_request_after_a_sweep_stays_loadable(self):
        """The cap full of fresh outcomes; a hold whose lease is long past is reclaimed by the
        sweep of a request refused for an unknown dependency."""
        self.hold("a")
        self.fill(self.host.bt + 2000)
        self.host.advance(1000)
        self.assertEqual(self.req("b", "shared", 1000, 30, "--after", "g-ffffffff")[0], 7)
        self.still_usable()

    def test_reboot_then_refused_renew_stays_loadable(self):
        """The cap full, then a reboot: renew exits 12 (its hold died with the boot) and the
        state it leaves still loads."""
        a = self.hold("a")
        self.fill(self.host.bt - 10)
        self.host.boot = "boot-b"
        self.assertEqual(self.j("renew", "--id", a)[0], 12)
        self.still_usable()


class Compat(DepCase):
    def test_ticket_without_dependency_fields(self):
        """A ticket an older script filed has no after or after_ok: waits, status and new
        requests read it as one with no dependency."""
        self.hold("a", "exclusive")
        b = self.ticket("b", "exclusive")
        st = self.state()
        for k in ("after", "after_ok"):
            st["tickets"][0].pop(k)
        Path(self.dir, "state.json").write_text(json.dumps(st))
        self.assertEqual(self.wait(b)[0], 3)
        self.assertEqual(self.gs("status")[0], 0)
        self.assertEqual(self.acq("c", "exclusive", 100, 0)[0], 3)
        self.assertEqual(self.req("d", "exclusive", 100, 30, "--after", b)[0], 3)
        self.release("--holder", "a")
        self.assertEqual(self.wait(b)[0], 0)
        self.assertEqual(self.state()["format"], 3)  # d waits on b


class Refs(DepCase):
    def test_unknown_id_refused_7(self):
        for unknown in ("g-0123abcd", "g-0123456789abcdef"):
            code, data = self.req("b", "shared", 1000, 30, "--after", unknown)
            self.assertEqual(code, 7, data)
            self.assertIn(f"no ticket, hold or recorded outcome {unknown}", data["error"])
        self.assertEqual(self.tickets(), {})

    def test_names_and_other_forms_refused_2(self):
        self.hold("a")
        for bad in ("a", "trainer", "g-0123ABCD", "g-0123abc", "t-0123abcd", "g-0123abcd0"):
            code, data = self.req("b", "shared", 1000, 30, "--after-ok", bad)
            self.assertEqual(code, 2, (bad, data))

    def test_ended_id_in_outcomes_met_at_once(self):
        a = self.hold("a")
        self.release("--id", a, "--outcome", "ok")
        code, _ = self.req("b", "shared", 1000, 30, "--after-ok", a)
        self.assertEqual(code, 0)
        c = self.hold("c")
        self.release("--id", c, "--outcome", "failed")
        code, data = self.req("d", "shared", 1000, 30, "--after", c)
        self.assertEqual(code, 0, data)
        code, data = self.req("e", "shared", 1000, 30, "--after-ok", c)
        self.assertEqual(code, 13, data)
        self.assertIn(f"dependency {c} ended failed", data["ended"])

    def test_more_than_16_refused(self):
        a = self.hold("a")
        ids = [a] + [f"g-{i:08x}" for i in range(GS.DEPS_MAX)]
        code, data = self.req("b", "shared", 1000, 30, "--after", *ids)
        self.assertEqual(code, 7)
        self.assertIn(f"at most {GS.DEPS_MAX} dependencies", data["error"])
        code, data = self.req("b", "shared", 1000, 30, "--after", a, a, "--after-ok", a)
        self.assertEqual(code, 3, data)  # repeats count once per flag

    def test_own_or_future_id_refused(self):
        """The new ticket's own id does not exist when it is filed, nor does any later one."""
        own = "g-00000000deadbeef"
        real = GS.new_id
        GS.new_id = lambda prefix: own
        self.addCleanup(setattr, GS, "new_id", real)
        code, data = self.req("b", "shared", 1000, 30, "--after", own)
        self.assertEqual(code, 7, data)
        GS.new_id = real
        code, data = self.req("c", "shared", 1000, 30, "--after-ok", "g-ffffffff")
        self.assertEqual(code, 7, data)
        self.assertEqual(self.tickets(), {})


class Vanished(DepCase):
    def test_vanished_id_rules(self):
        """An id neither live nor in outcomes (an older script ended it): met for --after,
        failed for --after-ok."""
        a = self.hold("a")
        b = self.ticket("b", "shared", 1000, "--after", a)
        c = self.ticket("c", "shared", 1000, "--after-ok", a)
        st = self.state()
        st["holds"] = []
        st.pop("outcomes", None)
        Path(self.dir, "state.json").write_text(json.dumps(st))
        code, out, err = self.gs("wait", "--ticket", c, "--timeout", 0)
        self.assertEqual(code, 13)
        self.assertIn(f"dependency {a} ended vanished", out + err)
        self.assertEqual(self.wait(b)[0], 0)
        st = {"holds": [], "tickets": [], "outcomes": {}}
        self.assertEqual(GS.dep_state(st, a, "after"), "met")
        self.assertEqual(GS.dep_state(st, a, "after_ok"), "failed")


class OneEntry(DepCase):
    def test_holder_ticket_must_name_its_holds(self):
        a = self.hold("a")
        other = self.hold("o")
        for extra in ((), ("--after", other)):
            code, data = self.req("a", "shared", 1000, 30, *extra)
            self.assertEqual(code, 7, data)
            self.assertIn(f"already holds {a}", data["error"])
        nxt = self.ticket("a", "shared", 1000, "--after-ok", a)
        self.assertEqual(self.req("a", "shared", 1000, 30, "--after", a)[0], 7)  # one ticket
        self.release("--id", a, "--outcome", "ok")
        self.assertEqual(self.wait(nxt)[0], 0)
        self.assertEqual(self.holds()["a"]["id"], nxt)

    def test_wait_refused_while_holding_named_hold(self):
        a = self.hold("a")
        nxt = self.ticket("a", "shared", 1000, "--after", a)
        code, out, err = self.gs("wait", "--ticket", nxt, "--timeout", 1, "--poll", 0.2)
        self.assertEqual(code, 7)
        self.assertIn(f"release {a} first", out + err)
        self.assertIn("a", self.tickets())  # wait keeps the ticket
        self.release("--id", a)
        self.assertEqual(self.wait(nxt)[0], 0)

    def test_acquire_while_holding_named_hold_cancels(self):
        a = self.hold("a")
        code, data = self.acq("a", "shared", 1000, 5, "--after", a)
        self.assertEqual(code, 7)
        self.assertEqual(data["holding"], a)
        self.assertEqual(self.tickets(), {})
        self.assertEqual(set(self.holds()), {"a"})


def copy_with_format(tmp, n):
    """The script under test with FORMAT = n: an older (or newer) script's reader."""
    src = Path(SCRIPT).read_text(encoding="utf-8")
    text, k = re.subn(r"^FORMAT = \d+", f"FORMAT = {n}", src, count=1, flags=re.M)
    assert k == 1
    path = Path(tmp) / f"gpu_share_format{n}.py"
    path.write_text(text, encoding="utf-8")
    spec = importlib.util.spec_from_file_location(f"gpu_share_format{n}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Format(DepCase):
    def other(self, n, *args):
        """Run a command with the FORMAT = n copy, on the same fake host and state dir."""
        mod = copy_with_format(self.tmp, n)
        mod.HOST = self.host
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = mod.main([args[0], "--dir", self.dir] + [str(a) for a in args[1:]])
        finally:
            mod.close_dirs()
        return code, out.getvalue()

    def test_format2_copy_works_without_dependents(self):
        a = self.hold("a")
        self.release("--id", a, "--outcome", "ok")
        self.hold("b")
        self.assertEqual(self.state()["format"], 2)
        self.assertEqual(self.other(2, "renew", "--holder", "b")[0], 0)
        self.assertEqual(self.other(2, "status")[0], 0)
        self.assertEqual(self.other(2, "release", "--holder", "b", "--verify-timeout", 0)[0], 0)

    def test_format2_copy_locked_out_while_dependent(self):
        a = self.hold("a")
        self.ticket("b", "shared", 1000, "--after", a)
        self.assertEqual(self.state()["format"], 3)
        self.assertEqual(self.other(2, "renew", "--holder", "a")[0], 9)
        self.assertEqual(self.other(2, "release", "--holder", "a")[0], 9)
        self.release("--id", a)  # b is granted: no ticket waits on a dependency
        self.assertEqual(self.state()["format"], 2)
        self.assertEqual(self.other(2, "renew", "--holder", "b")[0], 0)
        self.assertEqual(self.other(2, "release", "--holder", "b", "--verify-timeout", 0)[0], 0)

    def test_older_format3_cannot_load_format4(self):
        st = self.state()
        st["format"] = 4
        Path(self.dir, "state.json").write_text(json.dumps(st))
        self.assertEqual(self.other(3, "status")[0], 9)
        self.assertEqual(self.other(3, "request", "--holder", "a", "--purpose", "p", "--mode",
                                    "shared", "--vram", 1000, "--est-min", 5)[0], 9)


def older_write(d):
    """Write the state as an older script does: re-stamped at format 2, temp and rename,
    with the file's own times; the D2 identity fields passed through untouched."""
    p = Path(d, "state.json")
    st = json.loads(p.read_text())
    st["format"] = 2
    tmp = Path(d, "state.json.tmp")
    tmp.write_text(json.dumps(st, indent=1, sort_keys=True) + "\n")
    os.replace(tmp, p)


def fd_name(fd):
    return os.readlink(f"/proc/self/fd/{fd}")


class Foreign(DepCase):
    def fstat(self, fn):
        self.host.fstat = fn
        self.addCleanup(vars(self.host).pop, "fstat", None)

    def test_format2_write_detected(self):
        a = self.hold("a")
        self.assertNotIn("foreign_bt", self.state())
        older_write(self.dir)
        code, out, _ = self.gs("request", "--holder", "b", "--purpose", "p", "--mode", "shared",
                               "--vram", 1000, "--est-min", 5, "--after", a)
        self.assertEqual(code, 3)
        self.assertEqual(self.state()["foreign_bt"], self.host.bt)
        self.assertIn("warning: " + GS.FOREIGN_WARN, out)

    def test_older_write_then_new_write_still_warns(self):
        a = self.hold("a")
        older_write(self.dir)
        self.assertEqual(self.j("renew", "--id", a)[0], 0)  # detects it, then writes anew
        self.host.advance(60)
        self.assertEqual(self.j("renew", "--id", a)[0], 0)  # the identity matches now
        code, data = self.req("b", "shared", 1000, 30, "--after", a)
        self.assertEqual(code, 3)
        self.assertEqual(data["foreign_warning"], GS.FOREIGN_WARN)
        self.release("--holder", "b")
        self.host.advance(GS.FOREIGN_KEEP_S)  # a is reclaimed meanwhile; its outcome stays
        d = self.hold("d")
        self.assertNotIn("foreign_bt", self.state())
        code, data = self.req("c", "shared", 1000, 30, "--after", d)
        self.assertEqual(code, 3)
        self.assertNotIn("foreign_warning", data)

    def test_no_warning_without_a_foreign_write(self):
        a = self.hold("a")
        code, out, _ = self.gs("request", "--holder", "b", "--purpose", "p", "--mode", "shared",
                               "--vram", 1000, "--est-min", 5, "--after", a)
        self.assertEqual(code, 3)
        self.assertNotIn(GS.FOREIGN_WARN, out)

    def test_inode_reuse_with_other_mtime_detected(self):
        """Another writer's file on the recorded inode, at another mtime: detected."""
        a = self.hold("a")
        rec = self.state()
        older_write(self.dir)

        def fake(fd):
            real = os.fstat(fd)
            if fd_name(fd).endswith("/state.json"):
                return types.SimpleNamespace(st_ino=rec["written_ino"],
                                             st_mtime_ns=rec["written_mtime_ns"] + 1)
            return real
        self.fstat(fake)
        self.assertEqual(self.j("renew", "--id", a)[0], 0)
        self.assertIn("foreign_bt", self.state())

    def test_inode_reuse_with_same_coarse_mtime_detected(self):
        """A fake fstat reports a file whose times were never set explicitly at its whole
        second T (a filesystem that stamps writes coarsely) and an explicitly set time
        exactly. The D2 writer's file is written under it; then an older writer's file gets
        the same inode and the same whole-second mtime T. Detected: the recorded
        written_mtime_ns carries the D2 writer's random nanoseconds."""
        a = self.hold("a")

        def coarse_unless_set(fd):
            real = os.fstat(fd)
            ns = real.st_mtime_ns
            if ns == real.st_ctime_ns:  # never set by utime: stamped at the whole second
                ns -= ns % 1_000_000_000
            return types.SimpleNamespace(st_ino=real.st_ino, st_mtime_ns=ns)
        self.fstat(coarse_unless_set)
        st = self.state()
        GS.save_state(self.dir, st)  # the D2 writer's write
        rec = self.state()
        whole = rec["written_mtime_ns"] - rec["written_mtime_ns"] % 1_000_000_000
        older_write(self.dir)

        def reused(fd):
            if fd_name(fd).endswith("/state.json"):
                return types.SimpleNamespace(st_ino=rec["written_ino"], st_mtime_ns=whole)
            return os.fstat(fd)
        self.fstat(reused)
        self.assertEqual(self.j("renew", "--id", a)[0], 0)
        self.assertIn("foreign_bt", self.state())

    def test_coarse_mtime_no_false_alarm(self):
        """A filesystem that keeps whole seconds only: the recorded mtime is the stored one,
        so the writer's own file always matches."""
        def coarse(fd):
            real = os.fstat(fd)
            return types.SimpleNamespace(st_ino=real.st_ino,
                                         st_mtime_ns=real.st_mtime_ns - real.st_mtime_ns % 1_000_000_000)
        self.fstat(coarse)
        GS.save_state(self.dir, self.state())  # written under the coarse filesystem
        a = self.hold("a")
        self.assertEqual(self.j("renew", "--id", a)[0], 0)
        code, data = self.req("b", "shared", 1000, 30, "--after", a)
        self.assertEqual(code, 3)
        self.assertNotIn("foreign_warning", data)
        self.assertNotIn("foreign_bt", self.state())
        self.assertEqual(self.state()["written_mtime_ns"] % 1_000_000_000, 0)


class Status(DepCase):
    def test_status_names_raising_ticket(self):
        a = self.hold("a")
        b = self.ticket("b", "shared", 1000, "--after-ok", a)
        code, out, _ = self.gs("status")
        self.assertEqual(code, 0)
        self.assertIn(f"format 3: raised by ticket {b} (b), which carries dependencies", out)
        self.assertIn(f"after-ok {a} (waiting): waits on its dependencies", out)
        code, data = self.j("status")
        self.assertEqual((data["format"], data["format_raised_by"]), (3, [b]))
        self.release("--id", a, "--outcome", "ok")
        code, out, _ = self.gs("status")
        self.assertNotIn("format 3", out)
        self.assertEqual(self.j("status")[1]["format"], 2)


if __name__ == "__main__":
    unittest.main()
