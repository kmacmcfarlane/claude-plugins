"""remote.md's recipes through a fake ssh (fake_ssh.sh) that re-parses its command words as
a remote login shell does, so quoting is tested for real: the stream form with hostile
arguments, `run --detach` outliving the ssh call, outputs kept on the host and fetched as a
tar whose top entry is the tag, tunnels (ExitOnForwardFailure, BatchMode, stopped only by
their saved PID after an exact command-line check), the host copy, and every ssh in the
skill's text reaching only `<inference-host>`. Every wait is bounded.
"""
import os
import re
import shutil
import subprocess
import sys
import tarfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import PLUGIN, SKILL  # noqa: E402
from hosttools import HOST, HostCase, alive, fill, recipe, stop_exact, write_exec  # noqa: E402

ROOT = {"<plugin root>": str(PLUGIN), "<inference-host>": HOST}
HOSTILE = "a b; touch PWNED $(touch PWNED2) `touch PWNED3` 'q' \"d\" \\ * $HOME"


def stream():
    return fill(recipe("remote.md", "stream"), ROOT)


def bash_quote(s):
    return "'" + s.replace("'", "'\\''") + "'"


class Stream(HostCase):
    def test_hostile_arguments_arrive_intact_and_run_nothing(self):
        text = stream() + (
            f"gpu_share_remote request --holder h --purpose {bash_quote(HOSTILE)} --mode shared"
            " --vram 1000 --est-min 5\n"
            "gpu_share_remote status --json\n")
        p = self.bash(text, cwd=self.tmp)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.holds()["h"]["purpose"], HOSTILE)
        for f in ("PWNED", "PWNED2", "PWNED3"):
            self.assertFalse((self.tmp / f).exists(), f"the host's shell ran {f}")

    def test_only_the_inference_host_with_batch_mode(self):
        p = self.bash(stream() + "gpu_share_remote status\n")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        calls = self.ssh_calls()
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0].startswith(f"host={HOST} "), calls)
        self.assertIn("BatchMode=yes", calls[0])

    def test_unfilled_root_sends_nothing(self):
        text = recipe("remote.md", "stream").replace("<inference-host>", HOST)
        p = self.bash(text + "gpu_share_remote status\n")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("not absolute", p.stderr)
        self.assertEqual(self.ssh_calls(), [])

    def test_detach_outlives_ssh_and_fetch_returns_the_tag(self):
        job = write_exec(self.tmp / "job", """#!/bin/sh
mkdir -p "$GPU_SHARING_OUT/sub"
printf '%s' "$1" > "$GPU_SHARING_OUT/sub/args.txt"
sleep 1
echo done > "$GPU_SHARING_OUT/result.txt"
""")
        lines = fill(recipe("remote.md", "fetch"),
                     dict(ROOT, **{"<tag>": "t1", "<you>": "remote", "<what for>": "a b",
                                   "<MiB>": 1000, "<minutes>": 5, "<command>": job,
                                   "<args>": bash_quote("x y; z"), "<hold>": "HOLD",
                                   "<local dir>": str(self.tmp / "local")})).splitlines()
        run, status, fetch = lines
        (self.tmp / "local").mkdir()
        p = self.bash(stream() + run + "\n", timeout=60)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        hid = re.search(r"DETACHED (\S+):", p.stdout).group(1)
        self.assertIn("remote", self.holds(), "the job runs on after ssh returned")
        self.until(lambda: "remote" not in self.holds(), within=20,
                   what="the hold released when the job ended")
        p = self.bash(stream() + status.replace("HOLD", hid) + "\n")
        # gone, its outcome kept (08ad D4: status --id reports an ended entry's outcome)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn(f"{hid} ended ok", p.stdout)
        p = self.bash(stream() + fetch + "\n")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with tarfile.open(self.tmp / "local" / "t1.tar") as tar:
            names = tar.getnames()
        self.assertEqual(names[0], "t1")
        self.assertTrue(all(n == "t1" or n.startswith("t1/") for n in names), names)
        self.assertEqual((self.tmp / "local/t1/sub/args.txt").read_text(), "x y; z")
        self.assertEqual((self.tmp / "local/t1/result.txt").read_text(), "done\n")
        self.assertTrue(Path(self.dir, "out", "t1", "result.txt").exists(), "kept on the host")

    def test_host_copy_installed_whole_and_private(self):
        text = [b for b in re.findall(r"```bash\n(.*?)```",
                                      (SKILL / "references/remote.md").read_text(), re.S)
                if "<host copy path>" in b][0]
        dest = self.tmp / "copy" / "gpu_share.py"
        dest.parent.mkdir(mode=0o700)
        p = self.bash(fill(text, dict(ROOT, **{"<host copy path>": dest})))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(dest.read_bytes(), (PLUGIN / "skills/gpu-sharing/scripts/gpu_share.py")
                         .read_bytes())
        self.assertEqual(dest.stat().st_mode & 0o777, 0o700)
        self.assertFalse(Path(str(dest) + ".new").exists())
        p = subprocess.run([str(dest), "status"], env=self.env, capture_output=True,
                           text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


class Tunnels(HostCase):
    def setUp(self):
        super().setUp()
        self.td = self.tmp / "tunnels"
        self.vals = dict(ROOT, **{"<tunnel dir>": str(self.td), "<name>": "srv",
                                  "<local port>": 18080, "<remote port>": 8080})
        self.started = []  # (pid, argv) of each tunnel up, stopped by its PID at cleanup
        self.addCleanup(self.stop_started)

    def stop_started(self):
        for pid, argv in self.started:
            stop_exact(pid, argv)

    def start(self, env=None):
        p = self.bash(fill(recipe("remote.md", "tunnel-start"), self.vals), env=env)
        pidf, argvf = self.td / "srv.pid", self.td / "srv.argv"
        if not self.td.is_symlink() and pidf.exists() and argvf.exists():
            self.started.append((int(pidf.read_text()), argvf.read_bytes()))
        return p

    def stop(self):
        return self.bash(fill(recipe("remote.md", "tunnel-stop"), self.vals))

    def saved_pid(self):
        return int((self.td / "srv.pid").read_text())

    def test_start_then_stop_by_saved_pid(self):
        p = self.start()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        pid = self.saved_pid()
        self.assertTrue(alive(pid))
        call = self.ssh_calls()[0]
        self.assertTrue(call.startswith(f"host={HOST} tunnel=1 "), call)
        for opt in ("ExitOnForwardFailure=yes", "BatchMode=yes"):
            self.assertIn(opt, call)
        self.assertEqual((self.td / "srv.argv").read_bytes(),
                         Path(f"/proc/{pid}/cmdline").read_bytes())
        p = self.stop()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.until(lambda: not alive(pid), within=5, what="the tunnel stopped")
        self.assertFalse((self.td / "srv.pid").exists())

    def test_forward_failure_ends_the_start(self):
        p = self.start(env=dict(self.env, FAKE_SSH_BUSY="18080"))
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("not up", p.stderr)
        self.assertFalse((self.td / "srv.pid").exists(), "a tunnel without its forward saved")

    def test_a_reused_pid_is_never_signalled(self):
        p = self.start()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        other = subprocess.Popen(["sleep", "30"])
        self.procs.append(other)
        (self.td / "srv.pid").write_text(f"{other.pid}\n")  # the tunnel's PID, reused
        p = self.stop()
        self.assertIn("nothing signalled", p.stderr)
        self.assertIsNone(other.poll(), "another process was signalled")
        self.assertTrue(alive(other.pid))

    def test_a_tunnel_never_stopped_ends_with_its_home(self):
        """A tunnel a test (or a mutant) never stops ends once the test's temp home is gone,
        so none outlives the suite."""
        p = self.start()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        pid = self.saved_pid()
        self.started.clear()  # not stopped by its PID: only the home's removal ends it
        shutil.rmtree(self.home)
        self.until(lambda: not alive(pid), within=5, what="the tunnel ended with its home")

    def test_a_folder_others_can_write_is_refused(self):
        """Anyone who can write the tunnel dir can plant a PID with its own command line:
        a 0777 folder is refused by the start (no ssh) and by the stop (no signal)."""
        self.td.mkdir()
        os.chmod(self.td, 0o777)
        p = self.start()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("refused", p.stderr)
        self.assertEqual(self.ssh_calls(), [])
        victim = subprocess.Popen(["sleep", "30"])
        self.procs.append(victim)
        (self.td / "srv.pid").write_text(f"{victim.pid}\n")
        (self.td / "srv.argv").write_bytes(Path(f"/proc/{victim.pid}/cmdline").read_bytes())
        p = self.stop()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("refused", p.stderr)
        self.assertIsNone(victim.poll(), "a planted PID was signalled")

    def test_a_symlinked_folder_is_refused(self):
        real = self.tmp / "real"
        real.mkdir(mode=0o700)
        self.td.symlink_to(real)
        p = self.start()
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(self.ssh_calls(), [])


class Leftovers(HostCase):
    def test_a_leftover_fails_the_test_and_is_stopped(self):
        """Every HostCase test ends with the check that no process naming its temp dir
        (a fake ssh tunnel above all) outlives it; a leftover fails the test and is stopped
        by its PID after an exact command-line check."""
        # one process, no children, its temp dir in its command line
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)",
                              str(self.tmp / "stray")])
        self.procs.append(p)
        self.until(lambda: self.leftovers(), within=5, what="the stray seen")
        with self.assertRaises(AssertionError):
            self.no_leftovers()
        self.assertEqual(p.wait(timeout=5), -15, "the leftover was not stopped")


# ssh, its options (those that take a value with it), then the destination
TOK = r"(?:<[^>\n]*>|[^\s<])+"  # a word; a <placeholder> may hold spaces
SSH_WORD = re.compile(r"(?<![\w-])ssh((?:\s+(?:-[bcDEeFIiJLlmOopQRSWw]\s+" + TOK
                      + r"|-[A-Za-z46]+))*)\s+(" + TOK + ")")


def ssh_destinations(text):
    """The destination of every ssh command in fenced blocks and code spans."""
    out = []
    spans = re.findall(r"```[a-z]*\n(.*?)```", text, re.S) + re.findall(r"`([^`\n]+)`", text)
    for s in spans:
        for m in SSH_WORD.finditer(s):
            out.append(m.group(2))
    return out


class OnlyTheInferenceHost(unittest.TestCase):
    def files(self):
        return [SKILL / "SKILL.md"] + sorted((SKILL / "references").glob("*.md"))

    def test_every_ssh_reaches_only_the_inference_host(self):
        dests = []
        for f in self.files():
            dests += ssh_destinations(f.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(dests), 3)
        self.assertEqual(set(dests), {"<inference-host>"})

    def test_a_named_host_is_caught(self):
        self.assertEqual(ssh_destinations("`ssh -o BatchMode=yes gpu-box status`"),
                         ["gpu-box"])

if __name__ == "__main__":
    unittest.main()
