"""The command seam and its groundwork (08ad D4): each mutating command's locked section is a
body, <cmd>_body(ctx, args), that reads and sleeps nothing; wait_step and verify_step are
one step each; entry ids (16 hex digits for every new entry, 8 still accepted for an older
script's), their idempotency, `cancel`, `status --id`, the target-uid check and the caps.

In-process on the fake host of helpers.py; invented figures on a card of 24000 MiB. Each
check has a mutant in test_mutants.py.
"""
import copy
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import Case, FakeHost, gs  # noqa: E402

ID_A, ID_B, ID_C = "g-00000000000000a1", "g-00000000000000b2", "g-00000000000000c3"


class SeamCase(Case):
    def args(self, *argv):
        return gs.parser().parse_args([argv[0], "--dir", self.dir] + [str(a) for a in argv[1:]])

    def env(self):
        d = gs.resolve_dir(self.dir)
        gs.open_dir(d)
        return d, gs.load_config(d)[0]

    def body(self, fn, args, reading=None):
        """fn(ctx, args) in one locked section, through the direct transport."""
        d, cfg = self.env()
        reading = reading or gs.take_reading(cfg)
        return gs.TRANSPORT.run(d, cfg, reading, lambda ctx: fn(ctx, args))[0]

    def step(self, tid, deadline, ttl_s=None, cancel=False):
        d, cfg = self.env()
        return gs.TRANSPORT.run(d, cfg, gs.take_reading(cfg),
                                lambda ctx: gs.wait_step(ctx, tid, deadline, ttl_s, cancel))[0]


class Seam(SeamCase):
    def compare(self, argv, run_body):
        """The CLI's --json answer, then the same command through its body from the same
        state and the same reading: equal, but for nothing."""
        path = Path(self.dir, "state.json")
        saved = path.read_bytes()
        path.write_bytes(saved)  # both runs start from the same file, written the same way
        code, cli = self.j(*argv)
        after = path.read_bytes()
        path.write_bytes(saved)
        bcode, bdata = run_body(self.args(*argv))
        self.assertEqual(bcode, code, argv)
        bdata = json.loads(json.dumps(bdata, sort_keys=True))
        for k in ("exit", "meaning", "next"):
            cli.pop(k, None)
        self.assertEqual(bdata, cli, argv)
        path.write_bytes(after)

    def test_bodies_match_cli_output(self):
        self.host.add_proc(1, 0, 1)
        self.host.add_proc(700, 1, 77)
        self.assertEqual(self.req("a", "exclusive", 1000, 30, "--entry-id", ID_A)[0], 0)

        def request(args):
            d, cfg = self.env()
            reading = gs.take_reading(cfg)
            code, x, extra = gs.TRANSPORT.run(
                d, cfg, reading, lambda ctx: gs.request_body(ctx, args))[0]
            return gs.request_out(d, reading, code, x, extra)[0::2]

        def plain(fn, prep=None):
            def run(args):
                if prep:
                    prep(args)
                code, _, data = self.body(fn, args)
                return code, data
            return run

        def records(args):
            args.records = [gs.pid_record(p) for p in gs.check_pids(args.pid)]

        def release(args):
            d, cfg = self.env()
            reading = gs.take_reading(cfg)
            timeout_s = gs.release_timeout(cfg, args)
            result = gs.TRANSPORT.run(d, cfg, reading, lambda ctx: gs.release_body(ctx, args))[0]
            return gs.release_out(d, cfg, reading, result, timeout_s)[0::2]

        self.compare(("request", "--holder", "b", "--purpose", "test", "--mode", "exclusive",
                      "--vram", 1000, "--est-min", 30, "--entry-id", ID_B), request)
        self.compare(("renew", "--holder", "a"), plain(gs.renew_body))
        self.compare(("extend", "--holder", "a", "--est-min", 10), plain(gs.extend_body))
        self.compare(("attach", "--holder", "a", "--pid", 700), plain(gs.attach_body, records))
        self.compare(("detach", "--holder", "a", "--pid", 700), plain(gs.detach_body))
        self.compare(("release", "--holder", "a", "--verify-timeout", 0), release)

    def test_no_body_reads_or_sleeps(self):
        self.host.add_proc(1, 0, 1)
        self.host.add_proc(700, 1, 77)
        self.assertEqual(self.req("a", "shared", 1000, 30, "--entry-id", ID_A)[0], 0)
        self.assertEqual(self.req("b", "exclusive", 1000, 30, "--entry-id", ID_B)[0], 3)
        d, cfg = self.env()
        reading = gs.take_reading(cfg)
        attach = self.args("attach", "--holder", "a", "--pid", 700)
        attach.records = [gs.pid_record(700)]

        def boom(*a, **k):
            raise AssertionError("a reading or a sleep inside a body")
        self.host.run = boom
        self.host.sleep = boom
        far = self.host.bt + 3600
        for fn, args in (
                (gs.request_body, self.args("request", "--holder", "c", "--purpose", "test",
                                            "--mode", "shared", "--vram", 0, "--est-min", 60,
                                            "--entry-id", ID_C)),  # 60: not backfilled (08ad D12)
                (gs.renew_body, self.args("renew", "--holder", "a")),
                (gs.extend_body, self.args("extend", "--holder", "a", "--est-min", 5)),
                (gs.attach_body, attach),
                (gs.detach_body, self.args("detach", "--holder", "a", "--pid", 700)),
                (gs.shrink_body, self.args("shrink", "--holder", "a", "--vram", 900)),
                (lambda ctx, a: gs.wait_step(ctx, ID_B, far, None, False), None),
                (gs.cancel_body, self.args("cancel", ID_C)),
                (gs.release_body, self.args("release", "--holder", "a"))):
            with self.subTest(body=getattr(fn, "__name__", "wait_step")):
                self.body(fn, args, reading)

    def test_wait_step_states(self):
        far = self.host.bt + 3600
        self.assertEqual(self.req("a", "exclusive", 1000, 30, "--entry-id", ID_A)[0], 0)
        self.assertEqual(self.req("b", "exclusive", 1000, 30, "--entry-id", ID_B)[0], 3)
        self.assertEqual(self.step(ID_B, far)[0], "waiting")
        kind, t, extra = self.step(ID_B, self.host.bt)
        self.assertEqual((kind, t["id"]), ("timeout", ID_B))
        self.assertIn(ID_B, self.tickets()["b"]["id"], "a step without cancel keeps it")
        with self.assertRaises(gs.Fail) as e:
            self.step("g-0123456789abcdef", far)
        self.assertEqual(e.exception.code, 5)
        # holding: a's next ticket names its own hold
        code, data = self.req("a", "exclusive", 1000, 30, "--after", ID_A, "--entry-id", ID_C)
        self.assertEqual(code, 3, data)
        kind, _, own = self.step(ID_C, far)
        self.assertEqual((kind, own), ("holding", ID_A))
        self.gs("release", "--ticket", ID_C)
        # granted: once fresh, then already claimed
        self.assertEqual(self.gs("release", "--id", ID_A, "--verify-timeout", 0)[0], 0)
        kind, h, extra = self.step(ID_B, far)
        self.assertEqual((kind, h["id"]), ("granted", ID_B))
        self.assertIs(extra["fresh"], True, "granted by release's grant pass, claimed here")
        kind, h, extra = self.step(ID_B, far)
        self.assertEqual((kind, extra["fresh"]), ("granted", False))
        # ended: an --after-ok dependency that failed
        code, data = self.req("c", "shared", 1000, 30, "--after-ok", ID_B)
        self.assertEqual(code, 3, data)
        tid = data["ticket"]["id"]
        self.assertEqual(self.gs("release", "--id", ID_B, "--outcome", "failed",
                                 "--verify-timeout", 0)[0], 0)
        kind, code, why = self.step(tid, far)
        self.assertEqual((kind, code), ("ended", 13))
        self.assertIn(f"dependency {ID_B} ended failed", why)
        # max-wait
        code, data = self.req("d", "exclusive", 1000, 30, "--max-wait", 1)
        self.assertEqual(self.req("e", "exclusive", 1000, 30, "--max-wait", 1)[0], 3)
        tid = self.tickets()["e"]["id"]
        self.host.advance(61)
        self.assertEqual(self.step(tid, far)[0], "max-wait")
        self.assertNotIn("e", self.tickets())

    def test_fresh_grant_step(self):
        """A grant made inside the step is fresh: this step claimed it."""
        far = self.host.bt + 3600
        self.assertEqual(self.req("a", "exclusive", 1000, 30, "--entry-id", ID_A)[0], 0)
        self.assertEqual(self.req("b", "exclusive", 1000, 30, "--entry-id", ID_B)[0], 3)
        st = self.state()
        st["holds"] = []
        Path(self.dir, "state.json").write_text(json.dumps(st))
        kind, h, extra = self.step(ID_B, far)
        self.assertEqual((kind, extra["fresh"], h["claimed"]), ("granted", True, True))


class Ids(SeamCase):
    def test_same_id_same_holder_returns_same_ticket(self):
        self.assertEqual(self.req("a", "exclusive")[0], 0)
        for _ in range(2):
            code, data = self.req("b", "exclusive", 1000, 30, "--entry-id", ID_B)
            self.assertEqual(code, 3, data)
            self.assertEqual(data["ticket"]["id"], ID_B)
        self.assertEqual([t["id"] for t in self.state()["tickets"]], [ID_B])

    def test_same_id_same_holder_after_its_grant_is_0(self):
        code, data = self.req("a", "exclusive", 1000, 30, "--entry-id", ID_A)
        self.assertEqual(code, 0)
        code, data = self.req("a", "exclusive", 1000, 30, "--entry-id", ID_A)
        self.assertEqual((code, data["hold"]["id"]), (0, ID_A))
        self.assertEqual(len(self.state()["holds"]), 1)

    def test_same_id_other_holder_7(self):
        self.assertEqual(self.req("a", "exclusive", 1000, 30, "--entry-id", ID_A)[0], 0)
        code, data = self.req("b", "exclusive", 1000, 30, "--entry-id", ID_A)
        self.assertEqual(code, 7, data)
        self.assertIn("another holder's", data["error"])
        self.assertEqual(self.tickets(), {})

    def test_ended_id_filed_again_is_5(self):
        self.assertEqual(self.req("a", "shared", 1000, 30, "--entry-id", ID_A)[0], 0)
        self.assertEqual(self.gs("release", "--id", ID_A, "--verify-timeout", 0)[0], 0)
        code, data = self.req("a", "shared", 1000, 30, "--entry-id", ID_A)
        self.assertEqual(code, 5, data)
        self.assertEqual(self.holds(), {})

    def test_bad_id_form_refused_2(self):
        for bad in ("g-XYZ", "g-123", "g-0123456789ab", "g-0123456789ABCDEF", "x-0123456789abcdef",
                    "g-0123456789abcdef0"):
            with self.subTest(bad=bad):
                code, data = self.req("a", "shared", 1000, 30, "--entry-id", bad)
                self.assertEqual(code, 2, data)
        self.assertEqual(self.state()["tickets"] + self.state()["holds"], [])
        for good in ("g-0123abcd", ID_A):
            with self.subTest(good=good):
                self.assertEqual(self.req("h" + good, "shared", 100, 30, "--entry-id", good)[0], 0)

    def test_release_of_ended_id_is_0(self):
        self.assertEqual(self.req("a", "shared", 1000, 30, "--entry-id", ID_A)[0], 0)
        self.assertEqual(self.gs("release", "--id", ID_A, "--verify-timeout", 0)[0], 0)
        code, data = self.j("release", "--id", ID_A)
        self.assertEqual((code, data["outcome"]), (0, "released"), data)
        self.assertEqual(self.j("release", "--ticket", ID_A)[0], 0)
        code, data = self.j("release", "--id", "g-0123456789abcdef")
        self.assertEqual(code, 5, data)

    def test_run_id_refuses_entry_id_2(self):
        self.assertEqual(self.req("a", "shared", 1000, 30, "--entry-id", ID_A)[0], 0)
        code, out, err = self.gs("run", "--id", ID_A, "--entry-id", ID_B, "--", "true")
        self.assertEqual(code, 2, out + err)
        self.assertIn("no request options with it", err)
        self.assertEqual(self.holds()["a"]["pids"], [])

    def test_new_ids_are_16_hex(self):
        code, data = self.req("a", "shared")
        self.assertEqual(code, 0)
        self.assertTrue(gs.LONG_ID_RE.fullmatch(data["hold"]["id"]), data["hold"]["id"])
        code, data = self.req("b", "exclusive")
        self.assertEqual(code, 3)
        self.assertTrue(gs.LONG_ID_RE.fullmatch(data["ticket"]["id"]), data["ticket"]["id"])


class Cancel(SeamCase):
    def test_cancel_ticket(self):
        self.assertEqual(self.req("a", "exclusive")[0], 0)
        self.assertEqual(self.req("b", "exclusive", 1000, 30, "--entry-id", ID_B)[0], 3)
        code, data = self.j("cancel", ID_B)
        self.assertEqual((code, data["outcome"]), (0, "cancelled"), data)
        self.assertEqual(self.tickets(), {})
        self.assertEqual(self.state()["outcomes"][ID_B]["end"], "cancelled")
        self.assertEqual(self.j("cancel", ID_B)[0], 0, "an ended id: done")
        self.assertEqual(self.j("cancel", "g-0123456789abcdef")[0], 5)
        self.assertEqual(self.j("cancel", "b")[0], 2)

    def unclaimed(self):
        """b granted by a's release, not yet claimed by a wait."""
        self.assertEqual(self.req("a", "exclusive", 1000, 30, "--entry-id", ID_A)[0], 0)
        self.assertEqual(self.req("b", "exclusive", 1000, 30, "--entry-id", ID_B)[0], 3)
        self.assertEqual(self.gs("release", "--id", ID_A, "--verify-timeout", 0)[0], 0)
        self.assertFalse(self.holds()["b"]["claimed"])

    def test_cancel_unclaimed_grant_released(self):
        self.unclaimed()
        code, data = self.j("cancel", ID_B)
        self.assertEqual(code, 0, data)
        self.assertEqual(self.holds(), {})
        self.assertEqual(self.state()["outcomes"][ID_B]["end"], "cancelled")

    def test_cancel_claimed_without_unreported_refused(self):
        self.assertEqual(self.req("a", "exclusive", 1000, 30, "--entry-id", ID_A)[0], 0)
        code, data = self.j("cancel", ID_A)
        self.assertEqual(code, 7, data)
        self.assertIn("the hold was reported: release it with `release", data["error"])
        self.assertIn("a", self.holds())

    def test_cancel_claimed_with_unreported_released(self):
        self.assertEqual(self.req("a", "exclusive", 1000, 30, "--entry-id", ID_A)[0], 0)
        self.assertEqual(self.req("b", "exclusive", 1000, 30, "--entry-id", ID_B)[0], 3)
        code, data = self.j("cancel", ID_A, "--unreported")
        self.assertEqual(code, 0, data)
        self.assertNotIn("a", self.holds())
        self.assertIn("b", self.holds(), "the grant pass ran after it")


class Status(SeamCase):
    def test_status_id_four_cases(self):
        self.assertEqual(self.req("a", "exclusive", 1000, 30, "--entry-id", ID_A)[0], 0)
        self.assertEqual(self.req("b", "exclusive", 1000, 30, "--after-ok", ID_A,
                                  "--entry-id", ID_B)[0], 3)
        # live
        code, data = self.j("status", "--id", ID_B)
        self.assertEqual(code, 0, data)
        self.assertEqual((data["entry"]["id"], data["outcome"], data["ended"], data["absent"]),
                         (ID_B, None, None, False))
        self.assertIs(data["id_match"], True)
        self.assertIsNone(data["foreign_bt"])
        # an outcome: a's release
        self.assertEqual(self.gs("release", "--id", ID_A, "--outcome", "failed",
                                 "--verify-timeout", 0)[0], 0)
        code, data = self.j("status", "--id", ID_A)
        self.assertEqual(code, 0, data)
        self.assertEqual((data["entry"], data["outcome"]["end"], data["ended"], data["absent"]),
                         (None, "failed", None, False))
        code, out, _ = self.gs("status", "--id", ID_A)
        self.assertIn(f"{ID_A} ended failed", out)
        # ended: b, whose --after-ok dependency failed
        self.gs("status")  # read-only: the next mutating command ends it
        self.gs("cancel", "g-0123456789abcdef")
        code, data = self.j("status", "--id", ID_B)
        self.assertEqual(code, 0, data)
        self.assertEqual((data["entry"], data["outcome"]["end"], data["absent"]),
                         (None, "cancelled", False))
        self.assertIn(f"dependency {ID_A} ended failed", data["ended"])
        # absent
        code, data = self.j("status", "--id", "g-0123456789abcdef")
        self.assertEqual(code, 5, data)
        self.assertEqual((data["entry"], data["outcome"], data["ended"], data["absent"]),
                         (None, None, None, True))
        # a hand edit since the last write: the written identity no longer matches
        path = Path(self.dir, "state.json")
        st = json.loads(path.read_text())
        path.write_text(json.dumps(st))
        self.assertIs(self.j("status", "--id", ID_A)[1]["id_match"], False)
        self.assertEqual(self.j("status", "--id", "b")[0], 2)


class Uid(SeamCase):
    def test_other_account_pid_refused(self):
        self.host.add_proc(1, 0, 1)
        self.host.add_proc(700, 1, 77, uid=os.geteuid() + 1)
        self.host.add_proc(701, 1, 78)
        self.assertEqual(self.req("a", "shared")[0], 0)
        code, data = self.j("attach", "--holder", "a", "--pid", 700)
        self.assertEqual(code, 7, data)
        self.assertIn("PID 700 belongs to another account", data["error"])
        self.assertEqual(self.holds()["a"]["pids"], [])
        self.assertEqual(self.j("attach", "--holder", "a", "--pid", 701)[0], 0)

    def test_unknown_owner_refused_as_such(self):
        """No Uid: line (or an unreadable status): refused, saying the owner is unknown."""
        self.host.add_proc(1, 0, 1)
        self.host.add_proc(700, 1, 77)
        status = Path(self.host.proc, "700", "status")
        status.write_text("".join(ln for ln in status.read_text().splitlines(True)
                                  if not ln.startswith("Uid:")))
        self.assertEqual(self.req("a", "shared")[0], 0)
        code, data = self.j("attach", "--holder", "a", "--pid", 700)
        self.assertEqual(code, 7, data)
        self.assertIn("PID 700: cannot read its owner", data["error"])
        self.assertEqual(self.holds()["a"]["pids"], [])


class Caps(SeamCase):
    def fill(self, kind, n, template):
        st = self.state()
        for i in range(n):
            x = dict(template, id=f"g-{i:016x}", holder=f"h{i}", seq=st["seq"] + i + 1)
            st[kind].append(x)
        st["seq"] += n
        Path(self.dir, "state.json").write_text(json.dumps(st))

    def test_ticket_cap_refused_7(self):
        self.assertEqual(self.req("a", "exclusive")[0], 0)
        self.assertEqual(self.req("b", "exclusive")[0], 3)
        t = self.tickets()["b"]
        st = self.state()
        st["tickets"] = []
        Path(self.dir, "state.json").write_text(json.dumps(st))
        self.fill("tickets", gs.TICKETS_MAX, t)
        before = self.state()["tickets"]
        code, data = self.req("z", "exclusive")
        self.assertEqual(code, 7, data)
        self.assertIn(f"the queue is full ({gs.TICKETS_MAX} tickets): wait and try again",
                      data["error"])
        self.assertEqual(self.state()["tickets"], before)

    def test_hold_cap_stops_grants(self):
        self.assertEqual(self.req("a", "shared", 0)[0], 0)
        h = self.holds()["a"]
        st = self.state()
        st["holds"] = []
        Path(self.dir, "state.json").write_text(json.dumps(st))
        self.fill("holds", gs.HOLDS_MAX, h)
        code, data = self.req("z", "shared", 0)
        self.assertEqual(code, 3, data)
        self.assertEqual(len(self.state()["holds"]), gs.HOLDS_MAX)

    def test_state_above_a_cap_refused_8(self):
        self.assertEqual(self.req("a", "shared", 0)[0], 0)
        h = self.holds()["a"]
        self.fill("holds", gs.HOLDS_MAX, h)
        code, data = self.j("status")
        self.assertEqual(code, 8, data)
        self.assertIn(f"holds {gs.HOLDS_MAX + 1} holds, over this script's cap of "
                      f"{gs.HOLDS_MAX} (an older script wrote it): cancel or release entries "
                      "with that older script, or remove them by hand", data["error"])
        self.assertNotIn("malformed", data["error"])


class Clean(SeamCase):
    def test_status_strips_controls(self):
        purpose = "a\x1b[31mb\nc\u202ed"
        code, _ = self.j("request", "--holder", "x\x1by", "--purpose", purpose, "--mode",
                         "shared", "--vram", 100, "--est-min", 5)
        self.assertEqual(code, 0)
        code, out, _ = self.gs("status")
        for ch in ("\x1b", "\u202e"):
            self.assertNotIn(ch, out)
        self.assertIn('purpose "a[31mbcd"', out)
        self.assertIn("hold ", out)
        self.assertIn(" xy ", out)


class Verify(SeamCase):
    def test_step_uses_injected_proc_view(self):
        view = FakeHost(self.tmp / "view")
        view.add_proc(700, 1, 77)
        self.assertIsNone(gs.start_ticks(700), "the local /proc lacks the app")
        procs = gs.Procs(view.proc)
        d, cfg = self.env()
        plan = (cfg, "per-pid", [(700, 5000, 77)], 256, {"ids": set()})
        now = {"ok": True, "apps": [[700, 5000]], "sighted": True, "used": 5512}
        freed, seen = gs.verify_step(plan, dict(now, used=5512), procs, None, now)
        self.assertFalse(freed)
        self.assertEqual(seen, ["pid 700 job still lists 5000 MiB"])
        # the same view without the app: freed
        view.rm_proc(700)
        self.assertTrue(gs.verify_step(plan, now, gs.Procs(view.proc), None, now)[0])

    def test_split_verification_matches_loop(self):
        h = self.host
        h.add_proc(1, 0, 1)
        h.add_proc(100, 1, 50)
        h.apps, h.used = [], 512
        self.assertEqual(self.req("a", "shared", 4000, 30, "--entry-id", ID_A)[0], 0)
        self.assertEqual(self.j("attach", "--holder", "a", "--pid", 100)[0], 0)
        h.apps, h.used = [[100, 4000]], 4512
        d, cfg = self.env()
        holds = copy.deepcopy(self.state()["holds"])
        before = gs.take_reading(cfg)
        ok, lines, info = gs.verify_release(d, cfg, before, ID_A, holds, 0)
        self.assertEqual((ok, info["branch"]), (False, "per-pid"))
        branch, arg = gs.verify_plan(cfg, before, ID_A, holds)
        plan = (cfg, branch, arg, gs.slack_hold(4000), {"ids": {x["id"] for x in holds}})
        procs, st = gs.verify_reads(d, plan)
        self.assertEqual(gs.verify_step(plan, before, procs, st, gs.take_reading(cfg)),
                         (False, info["seen"]))
        # blind: the same split for the drop test
        h.set_ns("pid:[4026539999]")
        before = gs.take_reading(cfg)
        ok, lines, info = gs.verify_release(d, cfg, before, ID_A, holds, 0)
        branch, arg = gs.verify_plan(cfg, before, ID_A, holds)
        self.assertEqual(branch, "blind")
        plan = (cfg, branch, arg, gs.slack_hold(4000), {"ids": {x["id"] for x in holds}})
        procs, st = gs.verify_reads(d, plan)
        self.assertEqual(gs.verify_step(plan, before, procs, st, gs.take_reading(cfg)),
                         (ok, info.get("seen", [])))


class OlderIds(SeamCase):
    """A state holding 8-hex entries an older script made keeps working: status, renew,
    wait, a dependency naming one, release and cancel."""

    OLD_A, OLD_B = "g-1234abcd", "g-5678ef01"

    def setUp(self):
        super().setUp()
        self.assertEqual(self.req("a", "exclusive")[0], 0)
        self.assertEqual(self.req("b", "exclusive")[0], 3)
        st = self.state()
        st["holds"][0]["id"], st["tickets"][0]["id"] = self.OLD_A, self.OLD_B
        Path(self.dir, "state.json").write_text(json.dumps(st))

    def test_short_ids_keep_working(self):
        code, out, _ = self.gs("status")
        self.assertEqual(code, 0)
        self.assertIn(self.OLD_A, out)
        self.assertEqual(self.j("status", "--id", self.OLD_B)[1]["entry"]["id"], self.OLD_B)
        self.assertIn(self.j("renew", "--id", self.OLD_A)[0], (0, 10))
        self.assertEqual(self.j("wait", "--ticket", self.OLD_B, "--timeout", 0)[0], 3)
        code, data = self.req("c", "shared", 1000, 30, "--after", self.OLD_A)
        self.assertEqual(code, 3, data)
        self.assertIn(self.OLD_A, data["ticket"]["after"])
        self.assertEqual(self.gs("release", "--id", self.OLD_A, "--verify-timeout", 0)[0], 0)
        code, data = self.j("status", "--id", self.OLD_A)
        self.assertEqual((code, data["outcome"]["end"]), (0, "released"))
        self.assertFalse(self.holds()["b"]["claimed"])
        self.assertEqual(self.j("cancel", self.OLD_B)[0], 0)
        self.assertEqual(self.j("release", "--id", self.OLD_B)[0], 0, "ended: done")


if __name__ == "__main__":
    unittest.main()
