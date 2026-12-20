"""inspect: what is on the card, whose it is, whether it is idle; read-only.

A fake reading, apps list and /proc (helpers.FakeHost); probes are real small commands run
by the real probe runner, with real timeouts. Each check has a mutant in test_mutants.py.
Invented figures, card of 24000 MiB, idle floor 512 MiB (slack_card 1200 MiB).
"""
import contextlib
import errno
import fcntl
import io
import json
import os
import shutil
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import Case, gs  # noqa: E402

PY = sys.executable


def probe(name, code=0, line="queue empty", pid_file=None, sleep=0, timeout=None):
    src = f"import sys, time; print({line!r}); sys.stdout.flush(); time.sleep({sleep}); sys.exit({code})"
    p = {"name": name, "cmd": [PY, "-I", "-c", src]}
    if pid_file:
        p["pid_file"] = pid_file
    if timeout is not None:
        p["timeout_s"] = timeout
    return p


class Inspect(Case):
    def setUp(self):
        super().setUp()
        h = self.host
        h.add_proc(1, 0, 1)
        h.apps, h.used = [], 512

    def config_with(self, **extra):
        self.write_config(extra)
        os.chmod(Path(self.dir, "config.json"), 0o600)

    def inspect(self, *extra):
        code, data = self.j("inspect", *extra)
        self.assertEqual(code, 0, data)
        return data

    def text(self, *extra):
        code, out, err = self.gs("inspect", *extra)
        self.assertEqual(code, 0)
        return out

    def server(self, mib=6000):
        """A resident app server, PID 300, whose worker 301 lists the memory."""
        self.host.add_proc(300, 1, 60, cmdline=b"/opt/srv/server\0--port\0")
        self.host.add_proc(301, 300, 61)
        self.host.apps, self.host.used = [[301, mib]], 512 + mib
        pf = self.tmp / "server.pid"
        pf.write_text("300\n")
        os.chmod(pf, 0o644)  # whatever the umask: a 002 umask makes it 664, which vouches for nothing
        return str(pf)

    # --- the memory test

    def test_idle_at_the_floor(self):
        data = self.inspect()
        self.assertEqual(data["mode"], "sighted")
        self.assertEqual(data["verdict"], "idle")

    def test_idle_within_the_slack(self):
        self.host.used = 612
        self.assertEqual(self.inspect()["verdict"], "idle")

    def test_failed_reading_is_unknown(self):
        self.host.smi_rc = 1
        data = self.inspect()
        self.assertEqual(data["verdict"], "unknown")
        self.assertIn("reading failed", data["evidence"][0])

    def test_measure_false_is_unknown(self):
        self.config_with(measure=False, total_mib=24000)
        self.assertEqual(self.inspect()["verdict"], "unknown")

    # --- what is loaded and whose it is

    def test_grandchild_of_a_hold_is_its_and_busy(self):
        h = self.host
        h.add_proc(100, 1, 50)
        h.add_proc(101, 100, 51)
        h.add_proc(102, 101, 52)
        self.req("trainer", "exclusive", 9000)
        self.j("attach", "--holder", "trainer", "--pid", 100)
        hid = self.holds()["trainer"]["id"]
        h.apps, h.used = [[102, 8000]], 8512
        out = self.text()
        self.assertIn(f"pid 102 job 8000 MiB: hold {hid} (trainer, test)", out)
        self.assertIn("verdict: busy", out)
        self.assertIn("a granted hold may load at any time", out)

    def test_unrelated_app_is_unattributed_and_busy(self):
        self.host.add_proc(500, 1, 80)
        self.host.apps, self.host.used = [[500, 3000]], 3512
        out = self.text()
        self.assertIn("pid 500 job 3000 MiB: unattributed", out)
        self.assertIn("verdict: busy", out)

    def test_unlisted_memory_shown(self):
        self.host.add_proc(500, 1, 80)
        self.host.apps, self.host.used = [[500, 3000]], 4000
        self.assertEqual(self.inspect()["unlisted_mib"], 488)
        self.assertIn("unlisted: 488 MiB", self.text())

    def test_holds_and_tickets_listed(self):
        self.req("a", "exclusive")
        self.req("b", "exclusive")
        out = self.text()
        self.assertIn("hold ", out)
        self.assertIn("ticket ", out)

    # --- blind

    def test_blind_high_memory_is_busy_and_says_what_it_cannot_see(self):
        self.host.apps, self.host.used = [], 9000
        data = self.inspect()
        self.assertEqual(data["mode"], "blind")
        self.assertEqual(data["verdict"], "busy")
        self.assertIn("owner not visible", data["evidence"][0])
        self.assertIn("apps on this card cannot be seen", self.text())

    def test_blind_at_the_floor_is_idle_by_memory_only(self):
        self.host.apps = None
        data = self.inspect()
        self.assertEqual(data["mode"], "blind")
        self.assertEqual(data["blind_reason"], "the apps list is not readable")
        self.assertEqual(data["verdict"], "idle")
        self.assertIn("memory only; processes not visible", data["evidence"][0])

    def test_blind_outside_the_host_namespace(self):
        self.host.set_ns("pid:[4026539999]")
        self.assertEqual(self.inspect()["blind_reason"],
                         "not in the host's initial PID namespace")

    # --- probes

    def test_idle_probe_on_the_resident_server(self):
        self.config_with(probes=[probe("srv", 0, pid_file=self.server())])
        data = self.inspect()
        self.assertEqual(data["verdict"], "idle-resident", data["evidence"])
        self.assertIn("probe srv: idle: queue empty", self.text())

    def test_busy_probe_on_the_resident_server(self):
        self.config_with(probes=[probe("srv", 1, "3 pending", pid_file=self.server())])
        self.assertEqual(self.inspect()["verdict"], "busy")

    def test_timed_out_probe_is_unknown(self):
        self.config_with(probes=[probe("srv", 0, pid_file=self.server(), sleep=30,
                                       timeout=0.5)])
        t0 = time.monotonic()
        data = self.inspect()
        self.assertLess(time.monotonic() - t0, 5)
        self.assertEqual(data["verdict"], "unknown")
        self.assertIn("timed out", data["probes"][0]["why"])

    def test_probe_exit_2_is_unknown(self):
        self.config_with(probes=[probe("srv", 2, pid_file=self.server())])
        self.assertEqual(self.inspect()["verdict"], "unknown")

    def test_probe_without_pid_file_covers_nothing(self):
        self.server()
        self.config_with(probes=[probe("srv", 0)])
        data = self.inspect()
        self.assertEqual(data["verdict"], "busy")
        self.assertIn("covers no app (no pid_file)", self.text())

    def test_no_probe_flag(self):
        self.config_with(probes=[probe("srv", 0, pid_file=self.server())])
        data = self.inspect("--no-probe")
        self.assertEqual(data["probes_skipped"], "--no-probe")
        self.assertEqual(data["verdict"], "busy")

    def test_writable_config_refused_and_nothing_run_from_it(self):
        """A config others can write could plant a reading command: refused whole, by
        inspect (unknown, nothing run) and by every other command (exit 8)."""
        for mode in (0o620, 0o602, 0o666):
            with self.subTest(mode=oct(mode)):
                self.config_with(probes=[probe("srv", 0, pid_file=self.server())])
                os.chmod(Path(self.dir, "config.json"), mode)
                before = self.host.readings
                data = self.inspect()
                self.assertEqual(data["verdict"], "unknown")
                self.assertIn("group- or world-writable", data["evidence"][0])
                self.assertNotIn("probes", data)
                self.assertEqual(self.gs("status")[0], 8)
                self.assertEqual(self.req("x", "exclusive")[0], 8)
                self.assertEqual(self.host.readings, before)  # no reading command ran

    def test_writable_state_dir_refused(self):
        os.chmod(self.dir, 0o770)
        self.addCleanup(os.chmod, self.dir, 0o700)
        before = self.host.readings
        self.assertEqual(self.gs("status")[0], 8)
        data = self.inspect()
        self.assertEqual(data["verdict"], "unknown")
        self.assertIn("group- or world-writable", data["evidence"][0])
        self.assertEqual(self.host.readings, before)

    def script(self, name, mode, body="echo queue empty; exit 0"):
        p = self.tmp / name
        p.write_text("#!/bin/sh\n" + body + "\n")
        os.chmod(p, mode)
        return str(p)

    def test_probe_program_others_can_write_is_refused(self):
        pf = self.server()
        self.config_with(probes=[{"name": "srv", "cmd": [self.script("ok", 0o755)],
                                  "pid_file": pf}])
        self.assertEqual(self.inspect()["verdict"], "idle-resident")
        for mode in (0o775, 0o757):
            with self.subTest(mode=oct(mode)):
                self.config_with(probes=[{"name": "srv", "cmd": [self.script("w", mode)],
                                          "pid_file": pf}])
                data = self.inspect()
                self.assertIn("refused, not run", data["probes"][0]["why"])
                self.assertEqual(data["verdict"], "unknown")

    def bin_dir(self, mode=0o700, name="bin"):
        b = self.tmp / name
        b.mkdir()
        os.chmod(b, mode)
        self.addCleanup(os.chmod, b, 0o700)
        return b

    def test_symlinked_probe_program_runs_its_real_file(self):
        pf = self.server()
        b = self.bin_dir()
        real = self.script("bin/ok", 0o755)
        link = self.tmp / "probe-link"
        os.symlink(real, link)
        self.config_with(probes=[{"name": "srv", "cmd": [str(link)], "pid_file": pf}])
        data = self.inspect()
        self.assertEqual(data["verdict"], "idle-resident", data["probes"])
        self.assertTrue(b.is_dir())

    def test_symlink_to_a_program_in_a_writable_folder_refused(self):
        pf = self.server()
        self.bin_dir(0o777, "open")
        real = self.script("open/ok", 0o755)
        link = self.tmp / "probe-link"
        os.symlink(real, link)
        self.config_with(probes=[{"name": "srv", "cmd": [str(link)], "pid_file": pf}])
        data = self.inspect()
        self.assertIn("is group- or world-writable", data["probes"][0]["why"])
        self.assertIn("refused, not run", data["probes"][0]["why"])
        self.assertEqual(data["verdict"], "unknown")

    def test_program_in_a_writable_folder_refused(self):
        pf = self.server()
        self.bin_dir(0o777, "open")
        prog = self.script("open/ok", 0o755)
        self.config_with(probes=[{"name": "srv", "cmd": [prog], "pid_file": pf}])
        data = self.inspect()
        self.assertIn("above", data["probes"][0]["why"])
        self.assertEqual(data["verdict"], "unknown")

    def test_a_swap_after_the_check_runs_the_checked_file(self):
        """cmd[0] is a symlink swapped to another program between the check and the run:
        the checked real file runs, never the name looked up again."""
        pf = self.server()
        self.bin_dir()
        good = self.script("bin/good", 0o755)
        bad = self.script("bin/bad", 0o755, "echo SWAPPED; exit 1")
        link = self.tmp / "probe-link"
        os.symlink(good, link)
        self.config_with(probes=[{"name": "srv", "cmd": [str(link)], "pid_file": pf}])
        real_probe = self.host.probe

        def swapping(argv, timeout, executable=None):
            os.unlink(link)
            os.symlink(bad, link)
            return real_probe(argv, timeout, executable=executable)
        self.host.probe = swapping
        data = self.inspect()
        self.assertEqual(data["probes"][0]["line"], "queue empty")
        self.assertEqual(data["verdict"], "idle-resident")

    def test_pid_file_others_can_write_vouches_for_nothing(self):
        pf = self.server()
        os.chmod(pf, 0o666)
        self.config_with(probes=[probe("srv", 0, pid_file=pf)])
        data = self.inspect()
        self.assertIsNone(data["probes"][0]["pid"])
        self.assertIn("others can write it", data["probes"][0]["pid_why"])
        self.assertEqual(data["verdict"], "busy")

    def test_stale_pid_file_vouches_for_nothing(self):
        pf = self.server()  # the server started 0.6 s after boot
        os.utime(pf, (1000000000 - 100, 1000000000 - 100))
        self.config_with(probes=[probe("srv", 0, pid_file=pf)])
        data = self.inspect()
        self.assertIsNone(data["probes"][0]["pid"])
        self.assertIn("older than the process", data["probes"][0]["pid_why"])
        self.assertEqual(data["verdict"], "busy")

    def test_probes_share_one_time_budget(self):
        self.addCleanup(setattr, gs, "PROBES_BUDGET_S", gs.PROBES_BUDGET_S)
        gs.PROBES_BUDGET_S = 1
        self.config_with(probes=[probe(f"p{i}", 0, sleep=5, timeout=0.6) for i in range(3)])
        t0 = time.monotonic()
        data = self.inspect()
        self.assertLess(time.monotonic() - t0, 3)
        self.assertIn("timed out", data["probes"][1]["why"])
        self.assertIn("for all probes is spent", data["probes"][2]["why"])

    def test_fifo_pid_file_never_blocks(self):
        self.server()
        fifo = self.tmp / "planted.pid"
        os.mkfifo(fifo)
        self.config_with(probes=[probe("srv", 0, pid_file=str(fifo))])
        data = self.inspect()
        self.assertEqual(data["probes"][0]["pid_why"], "pid_file is not a regular file")
        self.assertEqual(data["verdict"], "busy")

    def test_probe_output_capped(self):
        src = "import sys; sys.stdout.write('x' * 1000000 + '\\n' + 'y' * 1000000); sys.exit(0)"
        pf = self.server()
        self.config_with(probes=[{"name": "srv", "cmd": [PY, "-I", "-c", src],
                                  "pid_file": pf}])
        data = self.inspect()
        self.assertEqual(data["probes"][0]["line"], "x" * gs.STR_CAP)
        self.assertEqual(data["verdict"], "idle-resident")

    def test_probe_keeps_at_most_the_cap(self):
        src = "import sys; sys.stdout.write('z' * 300000); sys.exit(1)"
        rc, raw, why = gs.HOST.probe([PY, "-I", "-c", src], 10)
        self.assertEqual((rc, why), (1, None))
        self.assertEqual(len(raw), gs.PROBE_READ_CAP)

    def test_probe_child_holding_the_pipe_is_bounded(self):
        """The probe exits but leaves a child holding its output open: the timeout still
        ends the wait, and the group is killed."""
        src = ("import subprocess, sys; subprocess.Popen([sys.executable, '-c', "
               "'import time; time.sleep(30)']); print('started'); sys.exit(0)")
        t0 = time.monotonic()
        rc, raw, why = gs.HOST.probe([PY, "-I", "-c", src], 1)
        self.assertLess(time.monotonic() - t0, 4)
        self.assertIsNone(rc)
        self.assertIn("timed out", why)

    # --- the folders a probe's program is reached through

    def probe_cmd(self, cmd, pf=None):
        self.config_with(probes=[{"name": "srv", "cmd": [cmd], "pid_file": pf or self.server()}])
        return self.inspect()

    def test_symlink_sitting_in_a_writable_folder_refused(self):
        """The real program is safe, but the link to it sits where others can write, so
        they could point it elsewhere: refused."""
        self.bin_dir()
        real = self.script("bin/ok", 0o755)
        self.bin_dir(0o777, "open")
        link = self.tmp / "open" / "probe-link"
        os.symlink(real, link)
        data = self.probe_cmd(str(link))
        self.assertIn("the symlink", data["probes"][0]["why"])
        self.assertIn("refused, not run", data["probes"][0]["why"])
        self.assertEqual(data["verdict"], "unknown")

    def test_folder_link_on_the_programs_own_path_refused(self):
        """cmd[0]'s own path passes through a folder link that sits in a writable folder:
        refused, though the real file and its folders are safe."""
        self.bin_dir()
        self.script("bin/ok", 0o755)
        self.bin_dir(0o777, "open")
        os.symlink(self.tmp / "bin", self.tmp / "open" / "binlink")
        data = self.probe_cmd(str(self.tmp / "open" / "binlink" / "ok"))
        self.assertIn("binlink", data["probes"][0]["why"])
        self.assertIn("refused, not run", data["probes"][0]["why"])
        self.assertEqual(data["verdict"], "unknown")
        # the same program reached through a link in a safe folder runs
        os.symlink(self.tmp / "bin", self.tmp / "safelink")
        data = self.probe_cmd(str(self.tmp / "safelink" / "ok"))
        self.assertEqual(data["verdict"], "idle-resident", data["probes"])

    def test_link_spots_follow_relative_and_parent_targets(self):
        b = self.bin_dir()
        self.script("bin/ok", 0o755)
        os.symlink("bin", self.tmp / "rel")  # relative, resolved from its own folder
        os.symlink("../bin/ok", b / "up")
        spots, end, why = gs.link_spots(str(self.tmp / "rel" / "up"))
        self.assertIsNone(why)
        self.assertEqual([s for s, _ in spots], [str(self.tmp / "rel"), str(b / "up")])
        self.assertEqual({uid for _, uid in spots}, {os.getuid()})
        self.assertEqual(end, str(b / "ok"))

    def test_too_many_symlinks_refused(self):
        self.bin_dir()
        prev = self.script("bin/ok", 0o755)
        for i in range(gs.SYMLINK_HOPS + 1):
            link = self.tmp / f"l{i}"
            os.symlink(prev, link)
            prev = str(link)
        spots, end, why = gs.link_spots(prev)
        self.assertIsNone(spots)
        self.assertIn(f"more than {gs.SYMLINK_HOPS} symlinks", why)

    def test_interpreter_in_a_writable_folder_refused(self):
        """A script's #! interpreter is held to the same rule as the script."""
        self.bin_dir(0o777, "open")
        sh = self.tmp / "open" / "sh"
        shutil.copy("/bin/sh", sh)
        os.chmod(sh, 0o755)
        self.bin_dir()
        prog = self.tmp / "bin" / "ok"
        prog.write_text(f"#!{sh}\necho queue empty; exit 0\n")
        os.chmod(prog, 0o755)
        data = self.probe_cmd(str(prog))
        self.assertIn("interpreter", data["probes"][0]["why"])
        self.assertIn("refused, not run", data["probes"][0]["why"])
        self.assertEqual(data["verdict"], "unknown")
        # the same interpreter in a safe folder runs
        os.chmod(self.tmp / "open", 0o700)
        self.assertEqual(self.probe_cmd(str(prog))["verdict"], "idle-resident")

    def swap_on_walk(self, link, plant):
        """Before the walk runs, the link at link is replaced by plant(): a writer of that
        folder racing the check."""
        real_walk = gs.link_spots

        def walk(path):
            if link.is_symlink() and path.startswith(str(link)):
                os.unlink(link)
                plant()
            return real_walk(path)
        gs.link_spots = walk
        self.addCleanup(setattr, gs, "link_spots", real_walk)

    def test_link_swapped_for_a_file_before_the_walk_refused(self):
        """A link to a safe program, in a folder others can write, is swapped for a plain
        file just before the walk: the one walk ends at that file, whose folder is judged
        and refused; the safe program a second resolution would have found never runs."""
        self.bin_dir()
        real = self.script("bin/ok", 0o755)
        self.bin_dir(0o777, "open")
        link = self.tmp / "open" / "x"
        os.symlink(real, link)
        self.swap_on_walk(link, lambda: self.script("open/x", 0o755))
        data = self.probe_cmd(str(link))
        self.assertIn("refused, not run", data["probes"][0]["why"])
        self.assertIn("open", data["probes"][0]["why"])
        self.assertEqual(data["verdict"], "unknown")

    def test_pid_file_folder_link_swapped_before_the_walk_vouches_for_nothing(self):
        """The pid_file's folder is a link in a folder others can write, swapped for a
        real folder between the open and the walk: the walk ends elsewhere than the file
        opened, so it vouches for nothing."""
        pf = Path(self.server())
        self.bin_dir(0o777, "open")
        link = self.tmp / "open" / "d"
        os.symlink(pf.parent, link)

        def plant():
            link.mkdir(mode=0o700)
            (link / pf.name).write_text("300\n")
        self.swap_on_walk(link, plant)
        self.config_with(probes=[probe("srv", 0, pid_file=str(link / pf.name))])
        data = self.inspect()
        self.assertIsNone(data["probes"][0]["pid"])
        self.assertIn("a link on the way changed", data["probes"][0]["pid_why"])
        self.assertEqual(data["verdict"], "busy")

    def test_interpreter_split_at_space_and_tab_only(self):
        self.bin_dir()
        prog = self.tmp / "bin" / "s"
        prog.write_bytes(b"#! /x/a\x0bb\tc d\n")
        os.chmod(prog, 0o755)
        self.assertEqual(gs.interpreter(str(prog)), ("/x/a\x0bb", None))

    def test_interpreter_name_ends_at_nul(self):
        """The name ends at a NUL, as the kernel reads it: never a NUL handed to the walk
        (which would raise and crash inspect)."""
        self.bin_dir()
        prog = self.tmp / "bin" / "s"
        prog.write_bytes(b"#!/bin/sh\0junk\necho queue empty\n")
        os.chmod(prog, 0o755)
        self.assertEqual(gs.interpreter(str(prog)), ("/bin/sh", None))
        real, why = gs.trusted_exec(str(prog))
        self.assertIsNone(why)
        self.assertEqual(real, str(prog))

    def test_link_owned_by_another_user_refused(self):
        """A link in a root-owned sticky folder such as /tmp may belong to another user, who
        can point it anywhere: refused. The owner the check reads is faked (making a real
        link of another user's needs root)."""
        self.bin_dir()
        real = self.script("bin/ok", 0o755)
        link = self.tmp / "probe-link"
        os.symlink(real, link)
        self.assertEqual(gs.trusted_exec(str(link))[0], real)
        walk = gs.link_spots

        def foreign(path):
            spots, end, why = walk(path)
            return [(s, 4242) for s, _ in spots or []], end, why
        gs.link_spots = foreign
        self.addCleanup(setattr, gs, "link_spots", walk)
        got, why = gs.trusted_exec(str(link))
        self.assertIsNone(got)
        self.assertIn("belongs to uid 4242", why)

    def test_program_its_mode_bits_do_not_let_us_read_accepted_with_a_note(self):
        """An exec-only file of this user's, in trusted folders: accepted, and its evidence
        says its #! line went unchecked."""
        self.bin_dir()
        prog = self.script("bin/ok", 0o311)
        notes = []
        real, why = gs.trusted_exec(prog, notes=notes)
        self.assertIsNone(why)
        self.assertEqual(real, prog)
        self.assertEqual(len(notes), 1)
        self.assertIn("went unchecked", notes[0])
        self.config_with(probes=[{"name": "srv", "cmd": [prog], "pid_file": self.server()}])
        self.assertIn("#! line went unchecked", self.text())
        self.assertIn("went unchecked", self.inspect()["probes"][0]["notes"][0])

    def test_a_read_refused_despite_the_mode_bits_is_refused(self):
        """The mode bits let this user read the file, but the read fails anyway (an LSM's
        denial, faked): its #! line cannot be checked, so it is refused."""
        self.bin_dir()
        prog = self.script("bin/ok", 0o755)
        real_interp = gs.interpreter
        gs.interpreter = lambda path: (None, PermissionError(errno.EACCES, "Permission denied"))
        self.addCleanup(setattr, gs, "interpreter", real_interp)
        real, why = gs.trusted_exec(prog)
        self.assertIsNone(real)
        self.assertIn("could not be read", why)

    def test_missing_pid_file_names_no_symlink(self):
        self.server()
        self.config_with(probes=[probe("srv", 0, pid_file=str(self.tmp / "absent.pid"))])
        why = self.inspect()["probes"][0]["pid_why"]
        self.assertIn("cannot be read", why)
        self.assertNotIn("symlink", why)

    def test_self_naming_interpreter_bounded(self):
        """A script whose #! names itself is followed only to the kernel's depth."""
        self.bin_dir()
        prog = self.tmp / "bin" / "loop"
        prog.write_text(f"#!{prog}\n")
        os.chmod(prog, 0o755)
        real, why = gs.trusted_exec(str(prog))
        self.assertIsNone(real)
        self.assertIn(f"more than {gs.SHEBANG_DEPTH} deep", why)

    def test_relative_interpreter_refused(self):
        self.bin_dir()
        prog = self.tmp / "bin" / "ok"
        prog.write_text("#!sh\necho queue empty; exit 0\n")
        os.chmod(prog, 0o755)
        data = self.probe_cmd(str(prog))
        self.assertIn("not an absolute path", data["probes"][0]["why"])
        self.assertEqual(data["verdict"], "unknown")

    # --- the pid_file's own path

    def test_symlinked_pid_file_vouches_for_nothing(self):
        pf = self.server()
        link = self.tmp / "server-link.pid"
        os.symlink(pf, link)
        self.config_with(probes=[probe("srv", 0, pid_file=str(link))])
        data = self.inspect()
        self.assertIsNone(data["probes"][0]["pid"])
        self.assertIn("symlink", data["probes"][0]["pid_why"])
        self.assertEqual(data["verdict"], "busy")

    def test_pid_file_in_a_writable_folder_vouches_for_nothing(self):
        self.server()
        self.bin_dir(0o777, "open")
        pf = self.tmp / "open" / "server.pid"
        pf.write_text("300\n")
        os.chmod(pf, 0o644)
        self.config_with(probes=[probe("srv", 0, pid_file=str(pf))])
        data = self.inspect()
        self.assertIsNone(data["probes"][0]["pid"])
        self.assertIn("above pid_file", data["probes"][0]["pid_why"])
        self.assertEqual(data["verdict"], "busy")

    def test_pid_file_through_a_folder_link_in_a_writable_folder_vouches_for_nothing(self):
        pf = Path(self.server())
        self.bin_dir(0o777, "open")
        os.symlink(pf.parent, self.tmp / "open" / "dirlink")
        via = self.tmp / "open" / "dirlink" / pf.name
        self.config_with(probes=[probe("srv", 0, pid_file=str(via))])
        data = self.inspect()
        self.assertIsNone(data["probes"][0]["pid"])
        self.assertIn("the symlink", data["probes"][0]["pid_why"])
        self.assertEqual(data["verdict"], "busy")

    def test_probes_bounded_in_config(self):
        ok = probe("srv", 0)
        bad = [[ok] * 17, [dict(ok, timeout_s=0)], [dict(ok, timeout_s=61)],
               [dict(ok, timeout_s=float("nan"))], [dict(ok, cmd=["python3", "-c", "1"])],
               [dict(ok, cmd=[])], [dict(ok, pid_file="x.pid")], [dict(ok, extra=1)],
               [dict(ok, name="")], "not a list"]
        for v in bad:
            with self.subTest(v=str(v)[:60]):
                self.config_with(probes=v)
                self.assertEqual(self.gs("status")[0], 8)
                self.assertEqual(self.inspect()["verdict"], "unknown")

    # --- read-only

    def test_read_only_and_lock_free(self):
        self.req("a", "exclusive")
        path = Path(self.dir, "state.json")
        before = (path.read_bytes(), path.stat().st_mtime_ns, sorted(os.listdir(self.dir)))
        fd = os.open(os.path.join(self.dir, "lock"), os.O_RDONLY)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)  # another holder of the lock
        t0 = time.monotonic()
        self.inspect()
        self.assertLess(time.monotonic() - t0, 2)
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns,
                          sorted(os.listdir(self.dir))), before)

    def test_runs_before_init_and_creates_nothing(self):
        d = self.tmp / "never-made"
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = gs.main(["inspect", "--dir", str(d)])
        self.assertEqual(code, 0)
        self.assertIn(f"no protocol state at {d}", out.getvalue())
        self.assertIn("verdict: idle", out.getvalue())
        self.assertFalse(d.exists())

    def test_exit_0_for_every_verdict(self):
        seen = set()
        self.host.smi_rc = 1
        seen.add(self.inspect()["verdict"])
        self.host.smi_rc = 0
        seen.add(self.inspect()["verdict"])
        pf = self.server()
        seen.add(self.inspect()["verdict"])
        self.config_with(probes=[probe("srv", 0, pid_file=pf)])
        seen.add(self.inspect()["verdict"])
        self.assertEqual(seen, {"unknown", "idle", "busy", "idle-resident"})
        self.assertEqual(self.gs("inspect")[0], 0)

    def test_says_it_is_never_a_grant(self):
        self.assertIn("information, never a grant", self.text())


class ReadingCommands(Case):
    """smi_cmd and apps_cmd: a bare name is looked up on PATH once, to an absolute path, and
    the program found is held to the probes' rule; the checked file is what runs."""

    def setUp(self):
        super().setUp()
        self.mark = self.tmp / "ran"
        old_path = os.environ.get("PATH", "")
        self.addCleanup(os.environ.__setitem__, "PATH", old_path)

    def folder(self, name, mode=0o700):
        d = self.tmp / name
        d.mkdir()
        os.chmod(d, mode)
        self.addCleanup(os.chmod, d, 0o700)
        return d

    def smi(self, path, used=700, mode=0o755):
        Path(path).write_text(f"#!/bin/sh\ntouch '{self.mark}'\necho '{used}, 24000'\n")
        os.chmod(path, mode)
        return str(path)

    def reading(self, smi_cmd):
        self.write_config({"smi_cmd": [smi_cmd]})
        code, data = self.j("status")
        self.assertEqual(code, 0, data)
        return data["reading"]

    def test_absolute_program_checked_and_run(self):
        prog = self.smi(self.folder("bin") / "gs-smi")
        self.assertEqual(self.reading(prog)["used"], 700)
        self.assertTrue(self.mark.exists())

    def test_program_in_a_writable_folder_refused_and_not_run(self):
        prog = self.smi(self.folder("open", 0o777) / "gs-smi")
        r = self.reading(prog)
        self.assertIsNone(r["used"])
        self.assertIn("smi_cmd refused, not run", r["error"])
        self.assertFalse(self.mark.exists())

    def test_bare_name_found_on_path_and_checked(self):
        self.smi(self.folder("bin") / "gs-smi")
        self.smi(self.folder("open", 0o777) / "gs-smi-open")
        os.environ["PATH"] = f"{self.tmp / 'bin'}:{self.tmp / 'open'}:/usr/bin:/bin"
        self.assertEqual(self.reading("gs-smi")["used"], 700)
        self.mark.unlink()
        r = self.reading("gs-smi-open")
        self.assertIn("smi_cmd refused, not run", r["error"])
        self.assertFalse(self.mark.exists())
        self.assertIn("not found on PATH", self.reading("gs-no-such")["error"])

    def test_relative_path_entry_refused(self):
        self.smi(self.folder("bin") / "gs-smi")
        old = os.getcwd()
        os.chdir(self.tmp)
        self.addCleanup(os.chdir, old)
        os.environ["PATH"] = "bin"
        r = self.reading("gs-smi")
        self.assertIn("relative PATH entry", r["error"])
        self.assertFalse(self.mark.exists())

    def test_relative_program_path_refused(self):
        self.smi(self.folder("bin") / "gs-smi")
        old = os.getcwd()
        os.chdir(self.tmp)
        self.addCleanup(os.chdir, old)
        r = self.reading("bin/gs-smi")
        self.assertIn("is a relative path", r["error"])
        self.assertFalse(self.mark.exists())

    def test_a_swap_after_the_check_runs_the_checked_file(self):
        b = self.folder("bin")
        good, bad = self.smi(b / "good", 700), self.smi(b / "bad", 900)
        link = b / "gs-smi"
        os.symlink(good, link)

        def swap():
            os.unlink(link)
            os.symlink(bad, link)
        self.host.before_run = swap
        self.assertEqual(self.reading(str(link))["used"], 700)

    def test_apps_cmd_refused_reads_blind_and_runs_nothing(self):
        prog = self.smi(self.folder("open", 0o777) / "gs-apps")
        self.write_config({"apps_cmd": [prog]})
        code, data = self.j("status")
        self.assertEqual(code, 0, data)
        self.assertFalse(data["reading"]["sighted"])
        self.assertFalse(self.mark.exists())


if __name__ == "__main__":
    unittest.main()
