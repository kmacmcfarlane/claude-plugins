"""Shared by the recipe tests: a host made of real processes and a fake reading, the
references' recipes extracted by their markers and filled, and bash runs, all bounded.

A recipe runs the script under test by the plugin root the test fills in (this copy of the
plugin, so a mutant run in a copy is what runs), with `python3` from PATH, against a real
state dir made by `init` whose config.json names a fake reading: an idle card of an invented
24000 MiB, its apps not listed (a blind reading, which grants on budgets alone).
"""
import json
import os
import signal
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from helpers import PLUGIN, SKILL, TESTS

REFS = SKILL / "references"
HOST = "test-inference-host"  # what the tests fill <inference-host> with
SCRIPT_REL = "skills/gpu-sharing/scripts/gpu_share.py"


def recipe(ref, name):
    """The fenced block after `<!-- recipe: name -->` in references/<ref>."""
    t = (REFS / ref).read_text(encoding="utf-8")
    m = re.search(r"<!-- recipe: " + re.escape(name) + r" -->\n```[a-z]*\n(.*?)^```", t,
                  re.S | re.M)
    if m is None:
        raise AssertionError(f"no recipe {name!r} in {ref}")
    return m.group(1)


def fill(text, values):
    """Fill every placeholder; one left unfilled is an error, not a silent pass."""
    for k, v in values.items():
        text = text.replace(k, str(v))
    left = re.findall(r"<[A-Za-z][A-Za-z .-]*>", text)
    if left:
        raise AssertionError(f"placeholders left unfilled: {sorted(set(left))}")
    return text


def write_exec(path, body):
    Path(path).write_text(body)
    os.chmod(path, 0o700)
    return str(path)


class HostCase(unittest.TestCase):
    """A temp host: a state dir, a fake reading, a bin dir with the fake ssh first on PATH."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gs-host-")).resolve()
        self.addCleanup(self.no_leftovers)  # runs last: after the temp dir is gone
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        shutil.copy(TESTS / "fake_ssh.sh", self.bin / "ssh")
        os.chmod(self.bin / "ssh", 0o700)
        # the host's own home: ssh starts the host's command with the host's environment,
        # so a remote command finds the state dir at its default under that home
        self.home = self.tmp / "hosthome"
        (self.home / ".local" / "state").mkdir(parents=True, mode=0o700)
        os.chmod(self.home / ".local", 0o700)
        os.chmod(self.home, 0o700)
        self.dir = str(self.home / ".local" / "state" / "gpu-sharing")
        self.log = self.tmp / "ssh.log"
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("GS_", "GPU_SHAR", "FAKE_SSH"))}
        self.env.update(PATH=f"{self.bin}:{os.environ.get('PATH', '/usr/bin:/bin')}",
                        PYTHONDONTWRITEBYTECODE="1", GPU_SHARING_DIR=self.dir,
                        FAKE_SSH_HOST=HOST, FAKE_SSH_LOG=str(self.log),
                        FAKE_SSH_HOME=str(self.home))
        self.procs = []
        self.addCleanup(self.reap)
        self.assertEqual(self.gs("init").returncode, 0)
        smi = write_exec(self.tmp / "fake-smi", "#!/bin/sh\necho '512, 24000'\n")
        apps = write_exec(self.tmp / "fake-apps", "#!/bin/sh\nexit 1\n")
        cfg = Path(self.dir, "config.json")
        cfg.write_text(json.dumps({"smi_cmd": [smi], "apps_cmd": [apps]}))
        os.chmod(cfg, 0o600)

    def leftovers(self):
        """(pid, argv) of every process whose command line names this test's temp dir (a
        fake ssh, a job, a driver), read from /proc."""
        mark, out = str(self.tmp).encode(), []
        for p in os.listdir("/proc"):
            if not p.isdigit() or int(p) == os.getpid():
                continue
            try:
                with open(f"/proc/{p}/cmdline", "rb") as f:
                    argv = f.read()
                with open(f"/proc/{p}/stat") as f:
                    state = f.read().rsplit(")", 1)[1].split()[0]
            except (OSError, IndexError):
                continue
            if mark in argv and state not in ("Z", "X"):
                out.append((int(p), argv))
        return out

    def no_leftovers(self):
        """No process started by this test outlives it. Any found is stopped by its PID,
        through a pidfd after its command line is checked again, and the test fails."""
        end = time.monotonic() + 3
        while self.leftovers() and time.monotonic() < end:
            time.sleep(0.1)
        left = self.leftovers()
        for pid, argv in left:
            stop_exact(pid, argv)
        self.assertEqual([a for _, a in left], [], "processes outlived the test")

    def reap(self):
        for p in self.procs:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)

    @property
    def script(self):
        return str(PLUGIN / SCRIPT_REL)

    def gs(self, *args, timeout=30):
        """The script under test, run locally on the host."""
        return subprocess.run(["python3", self.script] + [str(a) for a in args],
                              env=self.env, capture_output=True, text=True, timeout=timeout)

    def bash(self, text, *args, timeout=60, env=None, **kw):
        """Run a filled recipe (or any text) as a bash script file."""
        path = self.tmp / f"script-{time.monotonic_ns()}.sh"
        path.write_text(text)
        return subprocess.run(["bash", str(path)] + [str(a) for a in args],
                              env=env or self.env, capture_output=True, text=True,
                              timeout=timeout, **kw)

    def start_bash(self, text, *args, env=None):
        path = self.tmp / f"script-{time.monotonic_ns()}.sh"
        path.write_text(text)
        with open(self.tmp / f"{path.name}.out", "wb") as out:
            p = subprocess.Popen(["bash", str(path)] + [str(a) for a in args],
                                 env=env or self.env, stdout=out, stderr=subprocess.STDOUT)
        self.procs.append(p)
        return p

    def state(self):
        return json.loads(Path(self.dir, "state.json").read_text())

    def holds(self):
        return {h["holder"]: h for h in self.state()["holds"]}

    def tickets(self):
        return {t["holder"]: t for t in self.state()["tickets"]}

    def swept(self):
        """The holds after a sweep: a command that changes nothing else (a release by a
        name with no entry) reclaims every hold whose PIDs are all dead, and saves."""
        self.assertEqual(self.gs("release", "--holder", "nobody").returncode, 0)
        return self.holds()

    def entry(self, holder):
        return holder in self.holds() or holder in self.tickets()

    def until(self, cond, within=60.0, what="the condition"):
        """Poll cond until it holds. The bound is generous, since it is spent only on a
        failure: a loaded host (suites run in parallel) can take many seconds to start a
        bash recipe and the Python processes under it."""
        end = time.monotonic() + within
        while time.monotonic() < end:
            got = cond()
            if got:
                return got
            time.sleep(0.05)
        self.fail(f"{what} not met within {within} s")

    def take(self, holder, mode="exclusive", vram=1000, *extra):
        """Another session's hold, taken directly."""
        p = self.gs("acquire", "--holder", holder, "--purpose", "other", "--mode", mode,
                    "--vram", vram, "--est-min", 30, "--timeout", 0, *extra)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return p

    def ssh_calls(self):
        if not self.log.exists():
            return []
        return self.log.read_text().splitlines()


def stop_exact(pid, argv):
    """TERM one process, only while its command line is still exactly argv."""
    try:
        fd = os.pidfd_open(pid)
    except OSError:
        return
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            if f.read() == argv:
                signal.pidfd_send_signal(fd, signal.SIGTERM)
    except OSError:
        pass
    finally:
        os.close(fd)


def alive(pid):
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0] not in ("Z", "X")
    except (OSError, IndexError):
        return False
