"""Shared test helpers: load gpu_share.py, a fake host (clock, boot id, /proc, readings).

GPU_SHARE_SCRIPT, when set, names the script under test (the mutant runner sets nothing:
it copies the whole plugin and runs the copy's tests). All figures are invented, on a card
of at most 24000 MiB.
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
SCRIPTS = TESTS.parent
SKILL = SCRIPTS.parent
PLUGIN = SKILL.parent.parent
SCRIPT = Path(os.environ.get("GPU_SHARE_SCRIPT") or SCRIPTS / "gpu_share.py")
DRIVER = TESTS / "driver.py"


def load():
    spec = importlib.util.spec_from_file_location("gpu_share_under_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gs = load()
INIT = gs.INIT_PIDNS
OTHER_NS = "pid:[4026539999]"


class FakeHost(gs.Host):
    """An injected host: boot-time and wall clocks that advance only by sleep() or
    advance(), a boot id, a fake /proc and a fake VRAM reading."""

    def __init__(self, root):
        self.proc = str(root / "proc")
        self.bt, self.wall, self.boot = 5000.0, 1_700_000_000.0, "boot-a"
        self.used, self.total, self.apps, self.smi_rc = 512, 24000, None, 0
        self.slept = 0.0
        self.on_sleep = None  # a test's hook, called after each sleep with the host
        self.readings = 0
        self.before_run = None
        self.set_ns(INIT)
        self.mounts("ext4")
        # the boot time in wall seconds: a fake process started at tick N began N/100 s after
        Path(self.proc, "stat").write_text("cpu  0 0 0 0\nbtime 1000000000\n")

    def set_ns(self, ns):
        p = Path(self.proc, "self", "ns")
        p.mkdir(parents=True, exist_ok=True)
        link = p / "pid"
        if link.is_symlink():
            link.unlink()
        os.symlink(ns, link)

    def mounts(self, fstype, point="/"):
        Path(self.proc, "self", "mountinfo").write_text(
            f"22 1 0:21 / {point} rw,relatime shared:1 - {fstype} /dev/x rw\n")

    def proc_mount(self, opts):
        """Add a /proc mount line with these super options (hidepid=… or not)."""
        with open(Path(self.proc, "self", "mountinfo"), "a") as f:
            f.write(f"30 1 0:5 / /proc rw,nosuid - proc proc {opts}\n")

    def add_proc(self, pid, ppid, start, nspid=None, state="S", cmdline=b"job\0--x\0",
                 ns=None, threads=1, uid=None):
        """A process in the fake /proc: its NSpid list as the checker sees it (default just
        its PID), its state letter, its command line, its own PID namespace link and its real
        uid (default this test's own, which attach requires since 08ad D4)."""
        d = Path(self.proc, str(pid))
        d.mkdir(parents=True, exist_ok=True)
        ns_line = " ".join(str(x) for x in (nspid or [pid]))
        u = os.geteuid() if uid is None else uid
        (d / "status").write_text(f"Name:\tx\nPid:\t{pid}\nPPid:\t{ppid}\n"
                                  f"Uid:\t{u}\t{u}\t{u}\t{u}\nNSpid:\t{ns_line}\n"
                                  f"Threads:\t{threads}\n")
        # after ')': state, ppid, 17 more fields, then the start time (field 22)
        after = [state, str(ppid)] + ["0"] * 17 + [str(start)] + ["0"] * 5
        (d / "stat").write_text(f"{pid} (x) " + " ".join(after) + "\n")
        (d / "cmdline").write_bytes(cmdline)
        if ns is not None:
            (d / "ns").mkdir(exist_ok=True)
            link = d / "ns" / "pid"
            if link.is_symlink():
                link.unlink()
            os.symlink(ns, link)

    def rm_proc(self, pid):
        shutil.rmtree(Path(self.proc, str(pid)), ignore_errors=True)

    def boottime(self):
        return self.bt

    def walltime(self):
        return self.wall

    def boot_id(self):
        return self.boot

    def sleep(self, s):
        self.advance(s)
        if self.on_sleep:
            self.on_sleep(self)
        if self.slept > 1e6:
            raise AssertionError("a wait ran away: over 1e6 fake seconds slept")

    def advance(self, s):
        self.bt += s
        self.wall += s
        self.slept += s

    FAKES = ("nvidia-smi", "fake-smi", "fake-apps")

    def reader(self, name, notes=None):
        """The fake reading commands pass; any other is checked as on a real host."""
        return (name, None) if name in self.FAKES else gs.Host.reader(self, name, notes)

    def run(self, argv, timeout, executable=None):
        assert not gs.LOCK_HELD, "a subprocess under the lock"
        if argv[0] not in self.FAKES:  # a real program a test wrote: run as on a host
            if self.before_run:  # a test's hook, between the check and the run
                self.before_run()
            return gs.Host.run(self, argv, timeout, executable=executable)
        if argv[0] == "nvidia-smi":  # the defaults, when no config.json names the fakes
            argv = ["fake-smi" if "--query-gpu=memory.used,memory.total" in argv
                    else "fake-apps"]
        if argv[0] == "fake-smi":
            self.readings += 1
            return self.smi_rc, f"{self.used}, {self.total}\n"
        if argv[0] == "fake-apps":
            if self.apps is None:
                return 1, ""
            return 0, "".join(f"{p}, {m}\n" for p, m in self.apps)
        raise AssertionError(f"unexpected command {argv}")


FAKE_CONFIG = {"smi_cmd": ["fake-smi"], "apps_cmd": ["fake-apps"]}


class Case(unittest.TestCase):
    """A fresh state dir under a fake host for every test."""

    config = {}

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gs-test-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.host = FakeHost(self.tmp)
        self.real_host = gs.HOST
        self.addCleanup(gs.close_dirs)
        gs.HOST = self.host
        self.addCleanup(setattr, gs, "HOST", self.real_host)
        self.dir = str(self.tmp / "state")
        self.assertEqual(self.gs("init")[0], 0)
        self.write_config(self.config)

    def write_config(self, extra):
        cfg = dict(FAKE_CONFIG, **self.config)
        cfg.update(extra)
        path = Path(self.dir, "config.json")
        path.write_text(json.dumps(cfg))
        os.chmod(path, 0o600)  # owner-only, whatever the umask (a 002 umask makes it 664)

    def gs(self, *args):
        """Run a command in-process: (exit, stdout, stderr)."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = gs.main([args[0], "--dir", self.dir] + [str(a) for a in args[1:]])
        return code, out.getvalue(), err.getvalue()

    def j(self, *args):
        code, out, err = self.gs(*args, "--json")
        return code, json.loads(out) if out.strip() else {"stderr": err}

    def state(self):
        return json.loads(Path(self.dir, "state.json").read_text())

    def req(self, holder, mode="shared", vram=1000, est=30, *extra):
        return self.j("request", "--holder", holder, "--purpose", "test", "--mode", mode,
                      "--vram", vram, "--est-min", est, *extra)

    def acq(self, holder, mode="shared", vram=1000, timeout=0, *extra):
        return self.j("acquire", "--holder", holder, "--purpose", "test", "--mode", mode,
                      "--vram", vram, "--est-min", 30, "--timeout", timeout, *extra)

    def holds(self):
        return {h["holder"]: h for h in self.state()["holds"]}

    def tickets(self):
        return {t["holder"]: t for t in self.state()["tickets"]}


def driver_env(**kw):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GS_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["GPU_SHARE_SCRIPT"] = str(SCRIPT)
    for k, v in kw.items():
        env[k] = str(v)
    return env


def driver(args, **kw):
    """A subprocess running the script through driver.py with real time and test patches."""
    return subprocess.Popen([sys.executable, str(DRIVER)] + [str(a) for a in args],
                            env=driver_env(**kw), stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)


def real_dir(tmp, config=None):
    """A state dir made through the driver, for real-time subprocess tests."""
    d = str(tmp / "state")
    os.makedirs(tmp, mode=0o700, exist_ok=True)
    os.chmod(tmp, 0o700)  # whatever the umask: the folders above the state dir must be private
    p = driver(["init", "--dir", d])
    p.communicate(timeout=30)
    assert p.returncode == 0
    cfg = dict(FAKE_CONFIG, **(config or {}))
    Path(d, "config.json").write_text(json.dumps(cfg))
    os.chmod(Path(d, "config.json"), 0o600)
    return d
