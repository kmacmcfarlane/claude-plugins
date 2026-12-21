#!/usr/bin/env python3
"""gpu_share.py: share one GPU host between agent sessions.

A leased lock, a strict-order queue, shared and exclusive holds with VRAM budgets, and
bounded waits. It runs on the GPU host, keeps its state in one directory made once by
`init`, and never runs a daemon: every command sweeps and grants lazily under one flock.

Standard library only; Linux. The protocol, its accounting and its soundness argument are
in the gpu-sharing skill's references/protocol.md; the commands and exit codes in its
SKILL.md.
"""
import argparse
import contextlib
import copy
import errno
import fcntl
import hashlib
import json
import math
import os
import re
import secrets
import select
import shutil
import signal
import stat
import subprocess
import sys
import tarfile
import time

FORMAT = 3  # the highest format this script reads; an older script refuses a higher one
# save_state stamps 3 while any ticket carries a dependency (an older script would grant
# past it), else 2 (clean tickets and ended records), so older scripts keep working until then
STATE, LOCK, CONFIG = "state.json", "lock", "config.json"
TMP = STATE + ".tmp"
INIT_PIDNS = "pid:[4026531836]"  # the kernel's initial PID namespace
NETWORK_FS = ("nfs", "cifs", "smb", "fuse.sshfs")  # flock and the boot clock are per host
LOCK_TIMEOUT_S = 10
READ_TIMEOUT_S = 10
KILL_WAIT_S = 1  # after a timed-out reading is killed
TTL_MAX_S = 1800
TTL_MIN_S = 90  # a wait's nap plus two readings and a lock wait stay inside it
DAY_S = 24 * 60 * 60  # the longest lease or grace
POLL_MAX_S = 3600
MAX_MIB = 1 << 24  # no card, budget or reserve is larger (16 TiB)
PRIORITY_MAX = 100  # --priority is -100 to 100
DEVICE_MAX = 1023
WEEK_MIN = 7 * 24 * 60  # the longest --est-min, --max-wait or --timeout accepted
POLL_MIN_S = 0.1
SLICE_S = 0.5  # a wait sleeps in slices this long, so a signal is acted on quickly
STR_CAP = 120
APP_MIN_MIB = 256  # a listed app "holds memory" above this
SLACK_MIN_MIB = 256
ANCESTRY_STEPS = 64
PID_MAX = 1 << 22  # the kernel's highest possible PID
MAX_PIDS = 64  # PIDs attached to one hold
NSPID_MAX = 33  # PID namespaces nest at most 32 deep
SYMLINK_HOPS = 40  # the kernel's own limit on the symlinks one lookup follows
SHEBANG_MAX = 256  # bytes of a script's #! line read
SHEBANG_DEPTH = 4  # interpreters the kernel nests at most
RUNS = "runs"  # the run logs, under the state dir
KILL_WAIT_MAX_S = 30
OVERTIME_MIN_S = 600  # a hold is breakable this long past its expected end, or 25 % of its estimate
REPORT_WAIT_S = 2 * READ_TIMEOUT_S + LOCK_TIMEOUT_S + 15  # a detached wrapper's attach report
VERIFY_MAX_S = 3600  # the longest release verification
VERIFY_POLL_S = 2  # how often a release verification reads again
PROBES_MAX = 16  # probes in config.json
PROBE_ARGS_MAX = 64  # words in one probe's argv
PROBE_ARG_LEN = 4096  # characters in one argv word or path
PROBE_TIMEOUT_MAX_S = 60
PROBE_TIMEOUT_S = 5  # a probe's default timeout
PROBE_READ_CAP = 4096  # bytes of a probe's output kept; the rest is read and dropped
APPS_SHOWN_MAX = 64  # apps inspect lists one by one
PROBES_BUDGET_S = 60  # every probe of one inspect together
CLEAN_SETTLE_S = 60  # after a hold ends, how long its memory may take to leave
ENDED_MAX = 32  # ended-ticket records kept for their waiters
OUT = "out"  # the state dir's folder of run outputs, one folder per tag
TAG_MAX = 64  # characters in a tag
FETCH_MIB = 1024  # fetch's default size bound
FETCH_MIB_MAX = 16384  # the largest --max-mib
FETCH_ENTRIES_MAX = 10000  # files and folders one fetch packs
FETCH_DEPTH_MAX = 32  # folders below the tag's own
FETCH_CHUNK = 1 << 20
DEPS_MAX = 16  # --after and --after-ok ids on one ticket, in all
OUTCOMES_MAX = 512  # unreferenced outcomes kept, the newest first
OUTCOME_KEEP_S = 24 * 60 * 60  # an outcome no ticket names is kept this long
FOREIGN_KEEP_S = 24 * 60 * 60  # how long an older writer's last write is remembered
# an entry id: g- and 16 hex digits for every entry this script makes; g- and 8 for an entry an
# older script made, still accepted wherever an id is named
ENTRY_ID_RE = re.compile(r"g-[0-9a-f]{8}(?:[0-9a-f]{8})?")
LONG_ID_RE, SHORT_ID_RE = re.compile(r"g-[0-9a-f]{16}"), re.compile(r"g-[0-9a-f]{8}")
ID_RE = ENTRY_ID_RE  # the only form a dependency takes
TICKETS_MAX = 256  # tickets in the queue; a request past it is refused (7)
HOLDS_MAX = 256  # holds at once; no grant is made past it
# the head's kinds (why_not_kind) that may be backfilled past: it waits for memory
BACKFILL_KINDS = ("fit", "measured", "exclusive-wait")
FOREIGN_WARN = ("an older gpu-sharing script has written this state; it will be locked out "
                "while this ticket waits: update every session and the host copy first")
NOT_IDLE = ("the card is not idle with no holds: free the resident app (see inspect); a "
            "clean slot is never granted beside it")
SIGNALS_BY_NAME = {"TERM": signal.SIGTERM, "KILL": signal.SIGKILL}
MASKED = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)

# Exit code -> (meaning, next step). SKILL.md's exit table equals this map.
EXIT = {
    0: ("done; granted", "-"),
    2: ("usage error", "-"),
    3: ("not granted yet; still queued (`acquire` cancels its ticket unless `--keep-ticket`)",
        "re-run `wait --ticket T` within the ticket's TTL, or back off"),
    4: ("total wait (`--max-wait`) reached; ticket cancelled",
        "ask the operator, with the holders and queue shown"),
    5: ("unknown ticket or hold (expired, reclaimed, released or cancelled)",
        "do not start or keep GPU work under it"),
    7: ("refused by a rule", "the rule's sentence"),
    8: ("state dir missing, unusable or not writable, config refused, or the lock not taken in 10 s",
        "fail closed; the operator"),
    6: ("released, but the memory did not drop (report only: the release stands, nothing "
        "recorded)", "free it at the app level; the operator if it stays"),
    9: ("the state was written by a newer format", "update the plugin"),
    10: ("renew: a ticket waits behind you and could run if you yielded",
         "release at your next safe break if your run allows"),
    11: ("renew: a ticket asks you to yield, and you are preemptible (a higher-priority ticket "
         "with `--preempt`, or the ticket you were backfilled ahead of)",
         "release at your next safe break"),
    12: ("renew: your hold is gone", "stop starting GPU work under it; it was reclaimed or released"),
    13: ("a dependency ended without success; ticket ended",
         "check the dependency's outcome; file again if wanted"),
}

DEFAULTS = {
    "total_mib": None,  # pin the card's size; else the reading's total
    "reserve_mib": 1024,
    "idle_floor_mib": 512,
    "measure": True,
    "device": 0,
    "smi_cmd": ["nvidia-smi", "--query-gpu=memory.used,memory.total",
                "--format=csv,noheader,nounits", "-i", "{device}"],
    "apps_cmd": ["nvidia-smi", "--query-compute-apps=pid,used_memory",
                 "--format=csv,noheader,nounits", "-i", "{device}"],
    "lease_s": 600,
    "grace_s": 300,
    "ticket_ttl_s": 120,
    "poll_s": 10,
    "max_wait_min": 60,
    "verify_timeout_s": 60,
    "preempt_grace_min": 15,
    "backfill_stop_min": 30,
    "probes": [],
}


class Fail(Exception):
    """A refusal or failure with its exit code; the message names the next step."""

    def __init__(self, code, msg, data=None):
        super().__init__(msg)
        self.code, self.msg, self.data = code, msg, data or {}


class Host:
    """The host facts the script reads. Tests swap HOST for a fake."""

    proc = "/proc"

    def boottime(self):
        return time.clock_gettime(time.CLOCK_BOOTTIME)

    def walltime(self):
        return time.time()

    def sleep(self, s):
        time.sleep(s)

    def fstat(self, fd):
        """The state file's identity (st_ino, st_mtime_ns) as the filesystem stores it."""
        return os.fstat(fd)

    def boot_id(self):
        with open(os.path.join(self.proc, "sys", "kernel", "random", "boot_id")) as f:
            return f.read().strip()

    def reader(self, name, notes=None):
        """A reading command's checked real file, or why it is refused (reader_exec)."""
        return reader_exec(name, notes)

    def run(self, argv, timeout, executable=None):
        """Run a reading command; never inside a locked section (no fork under the lock).
        executable is the checked real file; argv[0] is only the name it is shown by."""
        if LOCK_HELD:
            raise RuntimeError("a subprocess was started inside a locked section")
        p = subprocess.Popen(argv, executable=executable, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                             start_new_session=True)
        try:
            out, _ = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            # Its own new session: kill the group, so a grandchild holding the pipe goes
            # too; then wait briefly and give up rather than hang the caller.
            with contextlib.suppress(OSError):
                os.killpg(p.pid, signal.SIGKILL)
            with contextlib.suppress(subprocess.TimeoutExpired):
                p.communicate(timeout=KILL_WAIT_S)
            raise subprocess.TimeoutExpired(argv, timeout)
        return p.returncode, out

    def probe(self, argv, timeout, executable=None):
        """Run one inspect probe: no shell, stdin from /dev/null, its own session, a hard
        timeout, at most PROBE_READ_CAP bytes of output kept. (exit code or None on a
        timeout or a failed start, the output kept, why when there is no exit code)."""
        p, why = self.probe_start(argv, executable)
        if p is None:
            return None, b"", why
        return self.probe_collect(p, timeout)

    def probe_start(self, argv, executable=None):
        """Start one probe and return at once: (the process, None), or (None, why) when it
        could not start. A caller that waits on many (the daemon) collects each later."""
        if LOCK_HELD:
            raise RuntimeError("a probe was started inside a locked section")
        try:
            p = subprocess.Popen(argv, executable=executable, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 start_new_session=True)
        except (OSError, ValueError) as e:
            return None, f"could not start ({e})"
        return p, None

    def probe_collect(self, p, timeout):
        """Read a started probe's output and exit within timeout seconds, killing its group
        past it: (exit code or None, the output kept, why when there is no exit code)."""
        deadline, buf, why = time.monotonic() + timeout, b"", None
        fd = p.stdout.fileno()
        try:
            while True:
                left = deadline - time.monotonic()
                ready = select.select([fd], [], [], left)[0] if left > 0 else []
                if not ready:
                    why = f"timed out after {timeout:g} s"
                    break
                chunk = os.read(fd, 65536)
                if not chunk:
                    break
                buf += chunk[:max(0, PROBE_READ_CAP - len(buf))]  # the rest is dropped
            if why is None:
                try:
                    p.wait(timeout=max(0.0, deadline - time.monotonic()))
                except subprocess.TimeoutExpired:
                    why = f"timed out after {timeout:g} s"
        finally:
            if p.returncode is None:
                with contextlib.suppress(OSError):
                    os.killpg(p.pid, signal.SIGKILL)
                with contextlib.suppress(subprocess.TimeoutExpired):
                    p.wait(timeout=KILL_WAIT_S)
            p.stdout.close()
        return (None if why else p.returncode), buf, why


HOST = Host()
LOCK_HELD = False
_SIGNALS = []
_CHILD = []  # run: the job's process group, while it runs


def _on_signal(signum, frame):
    _SIGNALS.append(signum)  # only a flag: nothing takes the lock from a handler
    for pgid in _CHILD:  # run forwards the signal to its job; still no lock
        with contextlib.suppress(OSError):
            os.killpg(pgid, signum)


def fork_guard():
    """No fork while a locked section is open: the child would inherit the lock."""
    if LOCK_HELD:
        raise RuntimeError("a fork inside a locked section")


# ---------------------------------------------------------------- small helpers

def clean(s):
    """Strip control characters and cap the length: these strings are printed to agents."""
    s = "".join(ch for ch in str(s) if ch.isprintable())
    return s[:STR_CAP]


def clock():
    return {"bt": HOST.boottime(), "wall": HOST.walltime()}


def new_id(prefix):  # an older script's 8-hex form: no new entry is made with it
    return prefix + secrets.token_hex(4)


def slack_card(total):
    return max(SLACK_MIN_MIB, total * 5 // 100)


def host_time(now, bt):
    try:
        wall = now["wall"] + (bt - now["bt"])
        mins = round((bt - now["bt"]) / 60)
        hhmm = time.strftime("%H:%M", time.localtime(wall))
    except (TypeError, ValueError, OverflowError, OSError):
        return "an unknown host time (a bad stored value)"
    if mins >= 0:
        return f"{hhmm} host time (in {mins} min)"
    return f"{hhmm} host time ({-mins} min overtime)"


# ---------------------------------------------------------------- the state dir

def resolve_dir(arg):
    d = arg or os.environ.get("GPU_SHARING_DIR")
    if not d:
        base = os.environ.get("XDG_STATE_HOME") or os.path.join(
            os.path.expanduser("~"), ".local", "state")
        d = os.path.join(base, "gpu-sharing")
    return os.path.abspath(d)


def fs_type(path):
    """The filesystem type of the mount holding path, from mountinfo; None when unknown."""
    best, typ = "", None
    try:
        with open(os.path.join(HOST.proc, "self", "mountinfo")) as f:
            lines = f.read().splitlines()
    except OSError:
        return None
    for line in lines:
        left, _, right = line.partition(" - ")
        parts, rparts = left.split(), right.split()
        if len(parts) < 5 or not rparts:
            continue
        mp = parts[4].replace("\\040", " ")
        if (path == mp or path.startswith(mp.rstrip("/") + "/")) and len(mp) >= len(best):
            best, typ = mp, rparts[0]
    return typ


def refuse_network_fs(path):
    typ = fs_type(path)
    if typ and typ.startswith(NETWORK_FS):
        raise Fail(8, f"the state dir {path} is on a {typ} mount; flock and the boot-time "
                      "clock are per host, so it must be on a local filesystem of the GPU host")


def open_dir(d):
    """Check the state dir made by `init`; never create anything."""
    missing = [n for n in (d, os.path.join(d, LOCK), os.path.join(d, STATE))
               if not os.path.exists(n)]
    if missing:
        raise Fail(8, f"no gpu-sharing state at {d} (missing {', '.join(missing)}): run "
                      "`init` on the GPU host, once, as the operator's host notes say")
    dir_fd(d)  # opened and checked once for this command; every file is opened under it
    refuse_network_fs(os.path.realpath(d))


def number(v, lo, hi, lo_open=False):
    """A finite int or float (never a bool) within [lo, hi], or (lo, hi] when lo_open."""
    return (isinstance(v, (int, float)) and not isinstance(v, bool)
            and (isinstance(v, int) or math.isfinite(v)) and lo <= v <= hi and not (lo_open and v == lo))


# key -> (lowest, highest, whole number): every numeric config key is bounded and finite.
CONFIG_BOUNDS = {
    "total_mib": (1, MAX_MIB, True),
    "reserve_mib": (0, MAX_MIB, True),
    "idle_floor_mib": (0, MAX_MIB, True),
    "device": (0, DEVICE_MAX, True),
    "lease_s": (1, DAY_S, True),
    "grace_s": (0, DAY_S, True),
    "ticket_ttl_s": (TTL_MIN_S, TTL_MAX_S, True),
    "poll_s": (POLL_MIN_S, POLL_MAX_S, False),
    "max_wait_min": (1, WEEK_MIN, True),
    "verify_timeout_s": (0, VERIFY_MAX_S, False),
    "preempt_grace_min": (1, DAY_S // 60, True),
    "backfill_stop_min": (0, DAY_S // 60, True),
}


def owner_only(info, what):
    """Why a file or dir that names commands this script runs (config.json: the reading
    commands and the probes; the state dir that holds it) may not be trusted, or None: it
    must belong to this user and be neither group- nor world-writable. info is the fstat of
    the descriptor actually opened, never a re-stat of the path."""
    if info.st_uid != os.getuid():
        return f"{what} belongs to uid {info.st_uid}, not to this user"
    if info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        return f"{what} is group- or world-writable"
    return None


_DIRFD = {}  # state dir -> its descriptor, opened and checked once per command


def tree_problem(real, what):
    """Why the folders above a real (symlink-free) path are not safe, or None: each, up to
    /, must belong to root or this user and be writable by neither group nor others (as
    OpenSSH's StrictModes asks), except a root-owned sticky folder such as /tmp, in which
    others can neither rename nor replace an entry they do not own."""
    p = os.path.dirname(real)
    while True:
        try:
            info = os.lstat(p)
        except OSError as e:
            return f"{p}, above {what}, cannot be read ({e.strerror})"
        if not stat.S_ISDIR(info.st_mode):
            return f"{p}, above {what}, is not a folder (it changed while checked)"
        if info.st_uid not in (os.getuid(), 0):
            return f"{p}, above {what}, belongs to uid {info.st_uid}, neither this user nor root"
        sticky_root = info.st_uid == 0 and info.st_mode & stat.S_ISVTX
        if info.st_mode & (stat.S_IWGRP | stat.S_IWOTH) and not sticky_root:
            return f"{p}, above {what}, is group- or world-writable"
        if p == os.path.dirname(p):
            return None
        p = os.path.dirname(p)


def fd_path(fd, fallback):
    """The path the kernel holds for an open descriptor (the real one, whatever a symlink
    said when it was opened)."""
    try:
        return os.readlink(f"/proc/self/fd/{fd}")
    except OSError:
        return os.path.realpath(fallback)


def dir_fd(d):
    """The state dir's descriptor: its owner and mode judged by fstat, the folders above
    the folder it actually is judged by tree_problem. state.json, config.json and the lock
    are opened relative to it. Raises Fail(8) when refused."""
    if d in _DIRFD:
        return _DIRFD[d]
    return keep_dir(d, open_state_dir(d))


def open_state_dir(d):
    try:
        return os.open(d, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    except OSError as e:
        raise Fail(8, f"the state dir {d} cannot be opened ({e.strerror}); refused")


def keep_dir(d, fd):
    """Judge the state dir's open descriptor fd (closed when refused, Fail(8)), and keep it
    as d's descriptor for this command."""
    bad = owner_only(os.fstat(fd), f"the state dir {d}")
    if bad:
        bad += "; refused: chmod 700 it" if "writable" in bad else "; refused"
    else:
        bad = tree_problem(fd_path(fd, d), f"the state dir {d}")
        bad = bad and bad + "; refused: the state dir must sit where only you or root can write"
    if bad:
        os.close(fd)
        raise Fail(8, bad)
    _DIRFD[d] = fd
    return fd


def close_dirs():
    for fd in _DIRFD.values():
        with contextlib.suppress(OSError):
            os.close(fd)
    _DIRFD.clear()


def dir_problem(d):
    """Why the state dir is refused (another user's, writable by others, or below a folder
    others can write), or None."""
    try:
        dir_fd(d)
    except Fail as e:
        return e.msg
    return None


def link_spots(path):
    """(each place a symlink sits while path resolves, the symlink-free path the walk ended
    at, None), or (None, None, why). Each place is (a symlink-free folder plus the link's
    name, the link's owner as this walk's lstat read it): whoever can write that folder
    can retarget the link, so its folder chain is judged as the real file's is. Every folder the lookup passes through is above one of
    these places or above the end. The path is resolved by this one walk only: the end it
    returns is the real path its callers judge and open, never a second resolution, so a
    link swapped for a file between two walks cannot slip past both."""
    spots, cur, todo, hops = [], "/", path.split("/"), 0
    while todo:
        name = todo.pop(0)
        if name in ("", "."):
            continue
        if name == "..":
            cur = os.path.dirname(cur)
            continue
        nxt = os.path.join(cur, name)
        try:
            info = os.lstat(nxt)
        except OSError as e:
            return None, None, f"{nxt} cannot be read ({e.strerror})"
        if not stat.S_ISLNK(info.st_mode):
            cur = nxt
            continue
        hops += 1
        if hops > SYMLINK_HOPS:
            return None, None, f"{path} passes through more than {SYMLINK_HOPS} symlinks"
        try:
            target = os.readlink(nxt)
        except OSError as e:
            return None, None, f"{nxt} cannot be read ({e.strerror})"
        spots.append((nxt, info.st_uid))
        if target.startswith("/"):
            cur = "/"
        todo[:0] = target.split("/")
    return spots, cur, None


def links_problem(spots, real):
    """Why a symlink on the way to real (spots, from link_spots) may not be trusted, or
    None: it must belong to this user or root (a link another user planted in a root-owned
    sticky folder such as /tmp is theirs to point anywhere; the walk reads links itself, so
    the kernel's protected_symlinks never applies), and its own folder chain must pass
    tree_problem. With tree_problem on real, this covers path's own folders: each is above
    a link's place or above real."""
    for s, uid in spots:
        if uid not in (os.getuid(), 0):
            return (f"the symlink {s} on the way to {real} belongs to uid {uid}, neither "
                    "this user nor root")
        bad = tree_problem(s, f"the symlink {s} on the way to {real}")
        if bad:
            return bad
    return None


def interpreter(real):
    """(the interpreter a script's #! line names, None), (None, None) for a file with no
    #! line, or (None, the OSError) when the file could not be read. The name runs from
    after the #! and any spaces or tabs to the first space, tab, NUL or end of line, as
    the kernel reads it."""
    try:
        fd = os.open(real, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError as e:
        return None, e
    try:
        head = os.read(fd, SHEBANG_MAX)
    except OSError as e:
        return None, e
    finally:
        os.close(fd)
    if not head.startswith(b"#!"):
        return None, None
    line = head[2:].split(b"\n", 1)[0].lstrip(b" \t")
    end = min((i for i in (line.find(b" "), line.find(b"\t"), line.find(b"\0")) if i >= 0),
              default=len(line))
    return os.fsdecode(line[:end]), None


def mode_lets_read(info):
    """Whether a file's mode bits let this user read it (owner, then group, then others)."""
    if info.st_uid == os.getuid():
        return bool(info.st_mode & stat.S_IRUSR)
    if info.st_gid == os.getgid() or info.st_gid in os.getgroups():
        return bool(info.st_mode & stat.S_IRGRP)
    return bool(info.st_mode & stat.S_IROTH)


def trusted_exec(path, depth=0, notes=None):
    """(the real path to run, None), or (None, why): a program this script runs (a probe's,
    or a reading command's) is resolved through every symlink, and that real file must be
    a regular file owned by this user or root and writable by neither group nor others, and
    so must every folder above it (tree_problem) and every folder above each place a
    symlink sits on the way there (links_problem), path's own folders among them. A script's
    #! interpreter is held to the same rule, and so on to the kernel's depth. The program
    then runs that checked path, never the name it was given. notes, a list, collects what
    was accepted unchecked (a #! line this user's mode bits do not let it read)."""
    spots, real, why = link_spots(path)
    if why:
        return None, why
    try:
        fd = os.open(real, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError as e:
        return None, f"{path} cannot be opened ({e.strerror})"
    try:
        info = os.fstat(fd)
    finally:
        os.close(fd)
    if not stat.S_ISREG(info.st_mode):
        return None, f"{real} is not a regular file"
    if info.st_uid not in (os.getuid(), 0):
        return None, f"{real} belongs to uid {info.st_uid}, neither this user nor root"
    if info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        return None, f"{real} is group- or world-writable"
    bad = tree_problem(real, real) or links_problem(spots, real)
    if not bad:
        bad = interpreter_problem(real, info, depth, notes)
    return (None, bad) if bad else (real, None)


def interpreter_problem(real, info, depth, notes=None):
    """Why the #! interpreter of the script real is not trusted (trusted_exec), or None.
    One rule for a file that cannot be read: when its mode bits deny this user read (an
    exec-only file of this user's or root's, in trusted folders), it is accepted and a note
    says its #! line went unchecked; a read that fails for any other reason (an LSM's
    denial, an I/O error) is refused."""
    interp, err = interpreter(real)
    if err is not None:
        if err.errno == errno.EACCES and not mode_lets_read(info):
            if notes is not None:
                notes.append(f"{real} is not readable by this user (its mode bits), so its "
                             "#! line went unchecked")
            return None
        return f"{real} could not be read ({err.strerror}), so its #! line cannot be checked"
    if interp is None:
        return None
    if not os.path.isabs(interp):
        return f"{real} names an interpreter that is not an absolute path ({interp!r})"
    if depth >= SHEBANG_DEPTH:
        return f"{real} nests interpreters more than {SHEBANG_DEPTH} deep"
    why = trusted_exec(interp, depth + 1, notes)[1]
    return why and f"{real}'s interpreter: {why}"


def reader_exec(name, notes=None):
    """(the real path to run, None), or (None, why), for a reading command's first word
    (smi_cmd, apps_cmd): a bare name is looked up on PATH once, here, and only an absolute
    hit counts (a relative PATH entry would make the lookup depend on the working folder);
    then the file found is held to trusted_exec like a probe's program."""
    if "/" not in name:
        found = shutil.which(name)
        if found is None:
            return None, f"{name} is not found on PATH"
        if not os.path.isabs(found):
            return None, (f"{name} was found at {found}, through a relative PATH entry; "
                          "give its absolute path in the host config")
        name = found
    elif not os.path.isabs(name):
        return None, f"{name} is a relative path; give an absolute path or a bare name"
    return trusted_exec(name, notes=notes)


def probes_problem(v):
    """The first malformed probe entry, as a sentence; None when every one fits."""
    if not isinstance(v, list) or len(v) > PROBES_MAX:
        return f"probes must be a list of at most {PROBES_MAX}"
    for i, p in enumerate(v):
        at = f"probes[{i}]"
        if not isinstance(p, dict) or set(p) - {"name", "cmd", "pid_file", "timeout_s"}:
            return f"{at} must be an object with name, cmd, and optionally pid_file, timeout_s"
        name = p.get("name")
        if not (isinstance(name, str) and name.strip() and len(name) <= STR_CAP):
            return f"{at}.name must be a string of 1 to {STR_CAP} characters"
        cmd = p.get("cmd")
        if not (isinstance(cmd, list) and 0 < len(cmd) <= PROBE_ARGS_MAX
                and all(isinstance(a, str) and len(a) <= PROBE_ARG_LEN and "\0" not in a
                        for a in cmd) and os.path.isabs(cmd[0])):
            return (f"{at}.cmd must be an argv list of 1 to {PROBE_ARGS_MAX} strings, its "
                    "first an absolute path (no shell runs it)")
        pf = p.get("pid_file")
        if pf is not None and not (isinstance(pf, str) and os.path.isabs(pf)
                                   and len(pf) <= PROBE_ARG_LEN and "\0" not in pf):
            return f"{at}.pid_file must be an absolute path"
        if not number(p.get("timeout_s", PROBE_TIMEOUT_S), 0, PROBE_TIMEOUT_MAX_S, lo_open=True):
            return f"{at}.timeout_s must be a finite number above 0 and at most {PROBE_TIMEOUT_MAX_S}"
    return None


def load_config(d):
    cfg, origin, ignored = dict(DEFAULTS), {k: "default" for k in DEFAULTS}, []
    path = os.path.join(d, CONFIG)
    try:
        # under the dir's descriptor, never through a symlink, without blocking, judged on
        # the descriptor read: the config names the commands this script runs
        fd = os.open(CONFIG, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
                     dir_fd=dir_fd(d))
    except FileNotFoundError:
        fd = None
    except OSError as e:
        raise Fail(8, f"config refused: {path} cannot be opened ({e.strerror}; a symlink is "
                      "refused)")
    if fd is not None:
        try:
            with os.fdopen(fd, encoding="utf-8") as f:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode):
                    raise Fail(8, f"config refused: {path} is not a regular file")
                bad = owner_only(info, path)
                if bad:
                    raise Fail(8, f"config refused: {bad}; nothing from it is run (chmod 600 "
                                  "it, as its owner)")
                raw = json.load(f)
            if not isinstance(raw, dict):
                raise ValueError("not a JSON object")
        except (OSError, ValueError, RecursionError) as e:
            raise Fail(8, f"config refused: {path} is unreadable ({type(e).__name__})")
        for k, v in raw.items():
            if k in DEFAULTS:
                cfg[k], origin[k] = v, "config.json"
            else:
                ignored.append(k)
    for k, (lo, hi, whole) in CONFIG_BOUNDS.items():
        v = cfg[k]
        if k == "total_mib" and v is None:
            continue
        if not number(v, lo, hi) or (whole and not isinstance(v, int)):
            raise Fail(8, f"config refused: {k} must be a finite "
                          f"{'whole number' if whole else 'number'} from {lo} to {hi}")
    for k in ("smi_cmd", "apps_cmd"):
        if not (isinstance(cfg[k], list) and cfg[k] and all(isinstance(a, str) for a in cfg[k])):
            raise Fail(8, f"config refused: {k} must be a list of strings (an argv)")
    if not isinstance(cfg["measure"], bool):
        raise Fail(8, "config refused: measure must be true or false")
    bad = probes_problem(cfg["probes"])
    if bad:
        raise Fail(8, f"config refused: {bad}")
    if cfg["reserve_mib"] < cfg["idle_floor_mib"]:
        raise Fail(8, "config refused: reserve_mib must be at least idle_floor_mib "
                      "(the reserve covers the idle floor's own memory)")
    if cfg["total_mib"] is not None and cfg["total_mib"] <= cfg["reserve_mib"]:
        raise Fail(8, "config refused: total_mib must be above reserve_mib")
    if not cfg["measure"] and cfg["total_mib"] is None:
        raise Fail(8, "config refused: with measure false, total_mib must be set")
    return cfg, origin, ignored


def load_state(d, seen=None):
    """The state, parsed and checked. seen, a list, gains the opened file's fstat (its
    identity, for note_foreign under the lock)."""
    path = os.path.join(d, STATE)
    try:
        fd = os.open(STATE, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=dir_fd(d))
        with os.fdopen(fd, encoding="utf-8") as f:
            if seen is not None:
                seen.append(HOST.fstat(fd))
            st = json.load(f)
    except (OSError, ValueError, RecursionError) as e:
        raise Fail(8, f"the state file {path} is unreadable ({type(e).__name__}); "
                      "left untouched")
    if not isinstance(st, dict) or not isinstance(st.get("format"), int):
        raise Fail(8, f"the state file {path} has no format; left untouched")
    if st["format"] > FORMAT:
        raise Fail(9, f"the state at {path} was written by a newer format "
                      f"({st['format']} > {FORMAT}); update the plugin")
    if st["format"] < 1:
        raise Fail(8, f"the state file {path} has a bad format; left untouched")
    for k in ("holds", "tickets"):
        st.setdefault(k, [])
    st.setdefault("seq", 0)
    for k, cap in (("tickets", TICKETS_MAX), ("holds", HOLDS_MAX)):
        # well-formed but over this script's caps: only an older script could have written it
        if isinstance(st[k], list) and len(st[k]) > cap:  # check: cap-message
            raise Fail(8, f"the state file {path} holds {len(st[k])} {k}, over this script's "
                          f"cap of {cap} (an older script wrote it): cancel or release entries "
                          "with that older script, or remove them by hand; left untouched")
    bad = shape_problem(st)
    if bad:
        raise Fail(8, f"the state file {path} is malformed at {bad}; left untouched: fix "
                      "or remove that entry by hand, or ask the operator")
    return st


NUM = (int, float)
COMMON = {"id": str, "holder": str, "purpose": str, "job": str, "mode": str, "vram_mib": int,
          "priority": int, "est_min": NUM, "lease_s": NUM, "ttl_s": NUM, "seq": int,
          "requested_bt": NUM}
HOLD = dict(COMMON, granted_bt=NUM, renewed_bt=NUM, claimed=bool, pids=list, stale=bool)
TICKET = dict(COMMON, polled_bt=NUM, max_wait_s=NUM)


def _is(v, t):
    if t is int or t == NUM:
        return isinstance(v, t) and not isinstance(v, bool)
    return isinstance(v, t)


def shape_problem(st):
    """The first malformed field of a state, as a path; None when every field fits."""
    for k, t in (("boot_id", str), ("instance", str), ("seq", int), ("holds", list),
                 ("tickets", list)):
        if not _is(st.get(k), t):
            return k
    if len(st["tickets"]) > TICKETS_MAX:
        return "tickets"
    if len(st["holds"]) > HOLDS_MAX:
        return "holds"
    for k, t in (("freed_bt", NUM), ("foreign_bt", NUM), ("written_ino", int),
                 ("written_mtime_ns", int), ("gen", int)):
        if k in st and not _is(st[k], t):
            return k
    outcomes = st.get("outcomes", {})
    # unreferenced outcomes are capped at OUTCOMES_MAX; the ones a waiting ticket names are
    # kept beside them
    if not isinstance(outcomes, dict) or len(outcomes) > OUTCOMES_MAX + DEPS_MAX * len(
            st["tickets"]):
        return "outcomes"
    for oid, o in outcomes.items():
        if not (isinstance(o, dict) and _is(o.get("end"), str) and _is(o.get("bt"), NUM)
                and ("why" not in o or (_is(o["why"], str) and _is(o.get("code"), int)))):
            return f"outcomes.{clean(oid)}"
    ended = st.get("ended", [])
    if not isinstance(ended, list) or len(ended) > ENDED_MAX:
        return "ended"
    for i, e in enumerate(ended):
        if not (isinstance(e, dict) and _is(e.get("id"), str) and _is(e.get("why"), str)
                and _is(e.get("bt"), NUM) and ("code" not in e or _is(e["code"], int))):
            return f"ended[{i}]"
    for name, fields in (("holds", HOLD), ("tickets", TICKET)):
        for i, x in enumerate(st[name]):
            if not isinstance(x, dict):
                return f"{name}[{i}]"
            for k, t in fields.items():
                if not _is(x.get(k), t):
                    return f"{name}[{i}].{k}"
            if x["mode"] not in ("shared", "exclusive"):
                return f"{name}[{i}].mode"
            if "clean" in x and not isinstance(x["clean"], bool):
                return f"{name}[{i}].clean"
            for k, t in (("preempt", bool), ("preemptible", bool), ("cost_note", str),
                         ("preempt_since_bt", NUM), ("head_since_bt", NUM),
                         ("backfill_for", str), ("overran_notified", bool)):
                if k in x and not _is(x[k], t):
                    return f"{name}[{i}].{k}"
            if x.get("backfill_by_bt") is not None and not _is(x["backfill_by_bt"], NUM):
                return f"{name}[{i}].backfill_by_bt"
            deps = 0
            for k in ("after", "after_ok"):
                v = x.get(k, [])
                if not (isinstance(v, list) and all(isinstance(a, str) for a in v)):
                    return f"{name}[{i}].{k}"
                deps += len(v)
            if deps > DEPS_MAX:
                return f"{name}[{i}].after"
            for j, rec in enumerate(x.get("pids") or []):
                if not (isinstance(rec, dict) and _is(rec.get("pid"), int)
                        and _is(rec.get("start_ticks"), int)):
                    return f"{name}[{i}].pids[{j}]"
                for k in PID_TEXT:
                    if rec.get(k) is not None and not isinstance(rec[k], str):
                        return f"{name}[{i}].pids[{j}].{k}"
                ns = rec.get("nspid")
                if ns is not None and not (isinstance(ns, list) and 0 < len(ns) <= NSPID_MAX
                                           and all(_is(v, int) for v in ns)):
                    return f"{name}[{i}].pids[{j}].nspid"
    return None


PID_TEXT = ("pidns", "target_ns", "argv_sha256", "argv0", "role", "log")


def serialize(st):
    return json.dumps(st, indent=1, sort_keys=True) + "\n"


def save_state(d, st):
    """Temp file, fsync, rename: a reader sees the old state or the new, never a torn one.

    The format is computed: 3 while a ticket carries a dependency, else 2. The written
    file's identity is recorded in it (references/protocol.md § Versions): its times are
    set to a chosen value with random nanoseconds before the write, and the inode and the
    mtime as the filesystem stores them are written into the state, so the next load can
    tell whether another writer (an older script, a hand edit) wrote last."""
    st["format"] = 3 if any(t.get("after") or t.get("after_ok") for t in st["tickets"]) else 2  # check: computed-format
    # every write (a refusal's swept state included) keeps outcomes within their own bound:
    # a sweep adds outcomes and drops tickets, which lowers the bound shape_problem checks
    prune_outcomes(st, clock())  # check: prune-on-save
    dfd = dir_fd(d)
    tmp = TMP
    try:
        # a stale temp (or a planted symlink) is unlinked, never followed; the new one is
        # made exclusively, so nothing written here lands outside the dir
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp, dir_fd=dfd)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                     0o600, dir_fd=dfd)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            chosen = int(time.time()) * 1_000_000_000 + secrets.randbelow(999_999_999) + 1
            os.utime(fd, ns=(chosen, chosen))  # check: foreign-mtime
            info = HOST.fstat(fd)  # the value as stored: a coarse filesystem rounds it
            st["written_ino"], st["written_mtime_ns"] = info.st_ino, info.st_mtime_ns
            st["gen"] = st.get("gen", 0) + 1
            f.write(serialize(st))
            f.flush()
            os.utime(fd, ns=(info.st_mtime_ns, info.st_mtime_ns))  # the write moved them
            os.fsync(f.fileno())
        os.replace(tmp, STATE, src_dir_fd=dfd, dst_dir_fd=dfd)
    except BaseException as e:
        if tmp != STATE:
            with contextlib.suppress(OSError):
                os.unlink(tmp, dir_fd=dfd)
        if isinstance(e, OSError):
            raise Fail(8, f"the state could not be written ({e}); the old state stands")
        raise
    with contextlib.suppress(OSError):
        os.fsync(dfd)


@contextlib.contextmanager
def locked(d):
    """One locked section: signals masked, the never-replaced lock file flocked, no fork."""
    global LOCK_HELD
    old = signal.pthread_sigmask(signal.SIG_BLOCK, MASKED)
    fd = -1
    try:
        try:
            fd = os.open(LOCK, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=dir_fd(d))
        except OSError as e:
            raise Fail(8, f"the lock file in {d} cannot be opened ({e}); run `init` once")
        deadline = time.monotonic() + LOCK_TIMEOUT_S
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise Fail(8, f"the lock in {d} was not taken in {LOCK_TIMEOUT_S} s; "
                                  "fail closed and tell the operator")
                time.sleep(0.02)
        LOCK_HELD = True
        yield
    finally:
        LOCK_HELD = False
        if fd >= 0:
            os.close(fd)
        signal.pthread_sigmask(signal.SIG_SETMASK, old)


# ---------------------------------------------------------------- readings and memory

def boot_id():
    try:
        return HOST.boot_id()
    except OSError as e:
        raise Fail(8, f"the host's boot id cannot be read ({e}); fail closed")


def own_pidns(root=None):
    try:
        return os.readlink(os.path.join(root or HOST.proc, "self", "ns", "pid"))
    except OSError:
        return None


def _argv(cmd, cfg):
    return [a.replace("{device}", str(cfg["device"])) for a in cmd]


def run_reader(cfg, key, notes=None):
    """Run the reading command cfg[key]: its first word resolved and checked once
    (HOST.reader), then that checked file run, never the name looked up again."""
    argv = _argv(cfg[key], cfg)
    real, why = HOST.reader(argv[0], notes)
    if why:
        raise ValueError(f"{key} refused, not run: {why}")
    return HOST.run(argv, READ_TIMEOUT_S, executable=real)


def take_reading(cfg):
    """used, total and the apps list, taken before the lock (a subprocess, bounded)."""
    r = {"bt": HOST.boottime(), "measured": cfg["measure"], "ok": False, "error": None,
         "used": None, "total": cfg["total_mib"], "apps": None, "sighted": False,
         "notes": []}
    if not cfg["measure"]:
        r["ok"] = True
        return r
    try:
        rc, out = run_reader(cfg, "smi_cmd", r["notes"])
        if rc != 0:
            raise ValueError(f"exit {rc}")
        fields = out.strip().splitlines()[0].split(",")
        used, total = int(float(fields[0])), int(float(fields[1]))
        if used < 0 or not 0 < total <= MAX_MIB:
            raise ValueError(f"implausible values {used}, {total}")
        if (cfg["total_mib"] or total) <= cfg["reserve_mib"]:
            raise ValueError(f"a total of {total} MiB leaves nothing above the reserve")
    except (OSError, ValueError, IndexError, OverflowError, subprocess.SubprocessError) as e:
        r["error"] = (f"the VRAM reading failed ({e}); nothing is granted until it works, "
                      "or until the host config sets measure to false")
        return r
    r.update(ok=True, used=used, total=cfg["total_mib"] or total)
    apps = None
    try:
        rc, out = run_reader(cfg, "apps_cmd", r["notes"])
        if rc == 0:
            apps = []
            for line in out.splitlines():
                if line.strip():
                    pid, mib = line.split(",")[:2]
                    apps.append([int(pid), max(0, int(float(mib)))])
    except (OSError, ValueError, IndexError, OverflowError, subprocess.SubprocessError):
        apps = None
    r["apps"] = apps
    floor, listed = cfg["idle_floor_mib"], sum(m for _, m in apps or [])
    r["sighted"] = (own_pidns() == INIT_PIDNS and apps is not None
                    and listed >= used - floor - slack_card(r["total"]))
    return r


class Unreadable(Fail):
    """A /proc file that is there but cannot be read: the process is neither alive nor
    proved gone, so whoever asks treats it as unknown."""

    def __init__(self, pid, name, e):
        super().__init__(7, f"/proc/{pid}/{name} cannot be read ({e.strerror}): it may still "
                            "run; nothing decided on it")


GONE = (FileNotFoundError, ProcessLookupError)  # only these prove a process gone


def _read(pid, name, root=None):
    """/proc/<pid>/<name> under root (default HOST.proc); None when the process is gone."""
    try:
        with open(os.path.join(root or HOST.proc, str(pid), name)) as f:
            return f.read()
    except GONE:
        return None
    except OSError as e:
        raise Unreadable(pid, name, e)


def _stat(pid, root=None):
    """(state, start) from /proc/<pid>/stat: field 3 and field 22, the start time, which is
    fixed for a process's life. None when there is no such process."""
    s = _read(pid, "stat", root)
    if not s or ")" not in s:
        return None
    try:
        rest = s[s.rindex(")") + 2:].split()
        return rest[0], int(rest[19])
    except (ValueError, IndexError):
        return None


def start_ticks(pid, root=None):
    """For ancestry only: an unreadable entry ends the chain (unattributed: conservative)."""
    try:
        st = _stat(pid, root)
    except Unreadable:
        return None
    return st[1] if st else None


def threads(pid, root=None):
    for line in (_read(pid, "status", root) or "").splitlines():
        if line.startswith("Threads:"):
            try:
                return int(line.split()[1])
            except (ValueError, IndexError):
                return 0
    return 0


def live_start(pid, root=None):
    """The start time of a process that still runs, None when it is gone. A zombie whose
    last thread has exited is gone (it holds no memory and runs nothing); one whose main
    thread exited while other threads still run shows Z too, and is alive. Raises
    Unreadable when that cannot be told."""
    st = _stat(pid, root)
    if st is None or st[0] == "X" or (st[0] == "Z" and threads(pid, root) <= 1):
        return None
    return st[1]


def nspid_of(pid, root=None):
    """The NSpid line of /proc/<pid>/status: its PID in the reader's namespace, then in each
    namespace nested below, down to its own."""
    for line in (_read(pid, "status", root) or "").splitlines():
        if line.startswith("NSpid:"):
            try:
                ns = [int(x) for x in line.split()[1:]]
            except ValueError:
                return None
            return ns if 0 < len(ns) <= NSPID_MAX else None
    return None


def hidepid(root=None):
    """True when /proc may hide processes (mounted with hidepid), or that is not known."""
    try:
        with open(os.path.join(root or HOST.proc, "self", "mountinfo")) as f:
            lines = f.read().splitlines()
    except OSError:
        return True
    for line in lines:
        left, _, right = line.partition(" - ")
        parts, rparts = left.split(), right.split()
        if len(parts) < 6 or parts[4] != "/proc":
            continue
        opts = parts[5].split(",") + (rparts[2].split(",") if len(rparts) > 2 else [])
        for o in opts:
            if o.startswith("hidepid=") and o.split("=", 1)[1] not in ("0", "off"):
                return True
    return False


class Procs:
    """One look at the processes for one decision: is a recorded PID alive, dead, or not
    knowable from here, and at which PID does the checker see it. proc is the /proc it reads
    (default HOST.proc): every read for the decision goes through this view, so a caller
    that holds another view (the daemon) passes it in."""

    def __init__(self, proc=None):
        self.proc = proc or HOST.proc
        self.own = own_pidns(self.proc)
        self.initial = self.own == INIT_PIDNS
        self.hidden = hidepid(self.proc)
        self._index, self.unreadable = None, None

    def start(self, pid):
        """pid's start time in this view, None when it is gone or unreadable."""
        return start_ticks(pid, self.proc)

    def name(self, pid):
        """pid's first command-line word's base name in this view, for a line."""
        return app_name(pid, self.proc)

    def index(self):
        """Every visible process's NSpid list, by its innermost PID (read once, lazily).
        A process whose status cannot be read is noted: then no match proves nothing."""
        if self._index is None:
            self._index, self.unreadable = {}, None
            try:
                names = os.listdir(self.proc)
            except OSError as e:
                names = []  # nothing seen proves nothing: no match is then unknown
                self.unreadable = f"{self.proc} cannot be listed ({e.strerror})"
            for n in names:
                if n.isdigit():
                    try:
                        ns = nspid_of(int(n), self.proc)
                    except Unreadable as e:
                        self.unreadable = e.msg
                        continue
                    if ns:
                        self._index.setdefault(ns[-1], []).append((int(n), ns))
        return self._index

    def state(self, rec):
        """('alive', the PID here) | ('dead', None) | ('unknown', why). Dead needs proof."""
        try:
            return self._state(rec)
        except Unreadable as e:
            return "unknown", e.msg

    def _state(self, rec):
        pid, start = rec.get("pid"), rec.get("start_ticks")
        if rec.get("pidns") in (None, self.own):
            got = live_start(pid, self.proc)
            if got == start:
                return "alive", pid
            if got is None and self.hidden:
                return "unknown", "/proc may hide processes here (hidepid)"
            return "dead", None
        if not self.initial:
            return "unknown", ("recorded in another PID namespace, and this check does not "
                               "run in the host's")
        if self.hidden:
            return "unknown", "/proc may hide processes here (hidepid)"
        tail = rec.get("nspid")
        if not tail:
            return "unknown", "recorded with no NSpid list"
        for host_pid, ns in self.index().get(tail[-1], []):
            if ns[-len(tail):] == tail and live_start(host_pid, self.proc) == start:
                return "alive", host_pid
        if self.unreadable:
            return "unknown", self.unreadable
        return "dead", None  # a live process always matches its tail from the host


def argv_digest(pid):
    try:
        raw = _read_bytes(pid, "cmdline")
    except Unreadable:
        return None
    return None if raw is None else hashlib.sha256(raw).hexdigest()


def _read_bytes(pid, name, root=None):
    try:
        with open(os.path.join(root or HOST.proc, str(pid), name), "rb") as f:
            return f.read(1 << 20)
    except GONE:
        return None
    except OSError as e:
        raise Unreadable(pid, name, e)


def real_uid(pid):
    """The real uid of a process (the first field of /proc/<pid>/status's Uid: line), None
    when it is gone or the line is missing; Unreadable when it cannot be read."""
    for line in (_read(pid, "status") or "").splitlines():
        if line.startswith("Uid:"):
            try:
                return int(line.split()[1])
            except (ValueError, IndexError):
                return None
    return None


def pid_record(pid, role=None, log=None):
    """What attach stores: the PID as this process sees it, its start time, a digest of its
    command line (never the line: it can carry secrets) and its first word's basename, the
    recorder's PID namespace, the target's NSpid list as seen from here and its own PID
    namespace (for kill)."""
    own = own_pidns()
    if pid == 1 and own == INIT_PIDNS:
        raise Fail(7, "PID 1 is the host's init: never attached")
    start = live_start(pid)
    raw = _read_bytes(pid, "cmdline")
    nspid = nspid_of(pid)
    try:
        target_ns = os.readlink(os.path.join(HOST.proc, str(pid), "ns", "pid"))
    except OSError:
        target_ns = None
    if start is None or raw is None or live_start(pid) != start:
        raise Fail(7, f"PID {pid} is not running here (no /proc/{pid}, or it exited): nothing "
                      "attached; attach the PID as the GPU host sees it, while it runs")
    try:
        uid = real_uid(pid)
    except Unreadable:
        uid = None
    if uid is None:  # check: uid-unknown
        raise Fail(7, f"PID {pid}: cannot read its owner (no readable Uid: line in "
                      f"/proc/{pid}/status): nothing attached")
    # a process is attached only by its own account: a hold never vouches for another's
    if uid != os.geteuid():  # check: target-uid
        raise Fail(7, f"PID {pid} belongs to another account: nothing attached")
    if nspid is not None and nspid[0] != pid:
        nspid = None
    first = raw.split(b"\0", 1)[0].decode("utf-8", "replace")
    rec = {"pid": pid, "start_ticks": start, "argv_sha256": hashlib.sha256(raw).hexdigest(),
           "argv0": clean(os.path.basename(first)) or "?", "pidns": own, "nspid": nspid,
           "target_ns": target_ns, "host_pid": pid if own == INIT_PIDNS else None}
    if role:
        rec["role"] = role
    if log:
        rec["log"] = log
    return rec


def parent_of(pid, root=None):
    try:
        s = _read(pid, "status", root)
    except Unreadable:
        return None
    for line in (s or "").splitlines():
        if line.startswith("PPid:"):
            try:
                return int(line.split()[1])
            except (ValueError, IndexError):
                return None
    return None


def ancestry(pid, root=None):
    """(pid, start) of the process and its ancestors, nearest first."""
    chain, p = [], pid
    for _ in range(ANCESTRY_STEPS):
        st = start_ticks(p, root)
        if st is None:
            break
        chain.append((p, st))
        if p <= 1:
            break
        p = parent_of(p, root)
        if p is None or p <= 0:
            break
    return chain


def attribution_keys(holds, procs):
    """(PID here, start time) of every live attached process -> its hold. A record made in
    another PID namespace is first resolved to the PID the checker sees; one that cannot be
    resolved attributes nothing."""
    keys = {}
    for h in holds:
        for rec in h.get("pids") or []:
            alive, at = procs.state(rec)
            if alive == "alive":
                keys[(at, rec["start_ticks"])] = h["id"]
    return keys


def attributed(app_pid, keys, root=None):
    """The hold an app belongs to: the app or an ancestor is one of the hold's attached
    PIDs, by PID and start time."""
    for link in ancestry(app_pid, root):
        if link in keys:
            return keys[link]
    return None


def memory_view(reading, holds, cfg, procs=None):
    """(U, unattributed apps, unlisted MiB): the memory no hold accounts for, attributed
    through procs (default: a fresh look at HOST.proc)."""
    if not reading["measured"]:
        return 0, [], 0
    floor = cfg["idle_floor_mib"]
    if not reading["sighted"]:
        return max(0, reading["used"] - floor), [], 0
    apps = reading["apps"]
    procs = procs or Procs()
    keys = attribution_keys(holds, procs)
    un = [(pid, mib) for pid, mib in apps if attributed(pid, keys, procs.proc) is None]
    unlisted = max(0, reading["used"] - floor - sum(m for _, m in apps))
    return sum(m for _, m in un) + unlisted, un, unlisted


def hold_use(reading, holds, cfg):
    """{hold id: MiB its processes are seen using}: on a sighted reading, the listed apps
    attributed to each hold by ancestry, summed; {} otherwise (blind, unmeasured, failed)."""
    if not (reading["measured"] and reading["ok"] and reading["sighted"]):
        return {}
    keys, use = attribution_keys(holds, Procs()), {}
    for pid, mib in reading["apps"]:
        hid = attributed(pid, keys)
        if hid is not None:
            use[hid] = use.get(hid, 0) + mib
    return use


def charge(h, use, sighted):
    """The MiB a hold counts for: the larger of its budget and its attributed use on a
    sighted reading; its budget alone on a blind one, whose U already counts its use."""
    return max(h["vram_mib"], use.get(h["id"], 0)) if sighted else h["vram_mib"]  # check: charge-max


def cap_of(reading, cfg):
    return reading["total"] - cfg["reserve_mib"]


# ---------------------------------------------------------------- sweep and grant pass

def expired_job_gone(reading, others, cfg):
    """Proof that an expired no-PID hold's job no longer uses the card."""
    if not reading["measured"] or not reading["ok"]:
        return False
    floor, slack = cfg["idle_floor_mib"], slack_card(reading["total"])
    if reading["sighted"]:
        _, un, unlisted = memory_view(reading, others, cfg)
        return not any(m > APP_MIN_MIB for _, m in un) and unlisted <= slack
    before = [o for o in others if o["granted_bt"] < reading["bt"]]
    return not before and reading["used"] <= floor + slack


# ---------------------------------------------------------------- outcomes and dependencies

def record_outcome(st, xid, end, now, why=None, code=None):
    """How an entry ended (ok, failed, released, cancelled, reclaimed, broken), for the
    tickets that name it with --after or --after-ok; for a ticket ended under its waiter,
    also why and the exit code its wait gets (ended keeps only the newest ENDED_MAX)."""
    o = {"end": end, "bt": now["bt"]}
    if why is not None:
        o.update(why=why, code=code)
    st.setdefault("outcomes", {})[xid] = o


def prune_outcomes(st, now):
    """Keep an outcome while a waiting ticket names it, else for OUTCOME_KEEP_S; at most
    OUTCOMES_MAX unreferenced ones, the oldest dropped first."""
    outs = st.get("outcomes")
    if not outs:
        return
    referenced = {i for t in st["tickets"] for i in t.get("after", []) + t.get("after_ok", [])}
    kept = {}
    for oid, o in outs.items():
        if oid in referenced or now["bt"] - o["bt"] < OUTCOME_KEEP_S:  # check: outcome-keep
            kept[oid] = o
    loose = sorted((o["bt"], oid) for oid, o in kept.items() if oid not in referenced)
    for _, oid in loose[:max(0, len(loose) - OUTCOMES_MAX)]:
        del kept[oid]
    st["outcomes"] = kept


def after_ok_met(outcome):
    """--after-ok is met only by a success: a run that exited 0, or release --outcome ok."""
    return outcome == "ok"  # check: after-ok-needs-ok


def dep_state(st, did, kind):
    """One dependency of kind "after" or "after_ok": "waiting" while the id is a live
    ticket or hold, else "met" or "failed" by its outcome."""
    if any(x["id"] == did for x in st["holds"]) or any(x["id"] == did for x in st["tickets"]):
        return "waiting"
    o = st.get("outcomes", {}).get(did)
    if o is None:  # vanished: neither live nor recorded
        return "met" if kind == "after" else "failed"  # check: dep-vanished
    if kind == "after":
        return "met"
    return "met" if after_ok_met(o["end"]) else "failed"


def deps(t):
    return [(i, "after") for i in t.get("after", [])] + [(i, "after_ok") for i in t.get("after_ok", [])]


def deps_met(st, t):
    """Every dependency of t is met: until then t holds no place in the queue."""
    return all(dep_state(st, i, kind) == "met" for i, kind in deps(t))


def dep_failure(st, t):
    """The sentence ending t when an --after-ok dependency ended without success, else None."""
    for i, kind in deps(t):
        if dep_state(st, i, kind) == "failed":
            end = (st.get("outcomes", {}).get(i) or {}).get("end", "vanished")
            return f"dependency {i} ended {end}"
    return None


def end_dependent(st, t, failed, now):
    """End a ticket whose --after-ok dependency failed: its waiter exits 13."""
    end_ticket(st, t, failed, now, code=13)
    return [("dropped", t["id"], t["holder"], failed)]


def end_failed_deps(st, now):
    """End every ticket whose --after-ok dependency failed, repeated until nothing changes:
    an ended ticket is itself a failed dependency of the tickets after it."""
    ended, changed = [], True
    while changed:  # check: dep-fixpoint
        before = len(ended)
        for t, failed in [(t, dep_failure(st, t)) for t in list(st["tickets"])]:
            if failed: ended += end_dependent(st, t, failed, now)  # check: dep-failed-ends
        changed = len(ended) > before
    return ended


def dep_text(st, t):
    """t's dependencies and where each stands, for status and a wait's lines:
    "after-ok g-… (waiting)", "after g-… (met, ended failed)", "after-ok g-… (failed, vanished)"."""
    parts = []
    for i, kind in deps(t):
        o = st.get("outcomes", {}).get(i)
        state = dep_state(st, i, kind)
        how = "" if state == "waiting" else (f", ended {o['end']}" if o else ", vanished")
        parts.append(f"{kind.replace('_', '-')} {i} ({state}{how})")
    return ", ".join(parts)


def placed(st, t):
    """The tickets that hold a place in the queue as t sees it: t, and every other ticket
    whose dependencies are met."""
    return [o for o in st["tickets"] if o is t or deps_met(st, o)]


def head_ticket(st):
    """The first ticket in queue order that holds a place, or None."""
    for t in queue_order(st["tickets"]):
        if deps_met(st, t):
            return t
    return None


def note_foreign(st, info, now):
    """Under the lock, on every load: when the opened file is not the one this script's last
    write recorded (another inode, or another mtime to the nanosecond), an older script or a
    hand edit wrote last; remember when, for FOREIGN_KEEP_S."""
    if (info.st_ino, info.st_mtime_ns) != (st.get("written_ino"), st.get("written_mtime_ns")):  # check: foreign-compare
        st["foreign_bt"] = now["bt"]  # check: foreign-sticky
    elif _is(st.get("foreign_bt"), NUM) and now["bt"] - st["foreign_bt"] >= FOREIGN_KEEP_S:
        st.pop("foreign_bt")


def foreign_recent(st, now):
    return _is(st.get("foreign_bt"), NUM) and now["bt"] - st["foreign_bt"] < FOREIGN_KEEP_S


def sweep(st, reading, cfg, now, boot):
    """Drop what is provably dead; mark expired no-PID holds that are not, stale; end the
    tickets whose --after-ok dependency failed. Each drop records its outcome."""
    ev = []
    if st.get("boot_id") != boot:
        ev += [("reclaimed", h["id"], h["holder"], "boot-changed") for h in st["holds"]]
        ev += [("dropped", t["id"], t["holder"], "boot-changed") for t in st["tickets"]]
        # kept outcomes and the last foreign write count from this boot's clock
        for o in st.get("outcomes", {}).values():
            o["bt"] = now["bt"]
        if "foreign_bt" in st:
            st["foreign_bt"] = now["bt"]
        for x in st["holds"] + st["tickets"]:
            record_outcome(st, x["id"], "reclaimed", now)
        st["holds"], st["tickets"], st["boot_id"] = [], [], boot
        st.pop("freed_bt", None)  # boot-time values of another boot mean nothing now
        return ev
    keep = []
    for h in st["holds"]:
        if not h["claimed"] and now["bt"] - h["granted_bt"] > h["ttl_s"]:
            ev.append(("reclaimed", h["id"], h["holder"], "unclaimed"))
            record_outcome(st, h["id"], "reclaimed", now)
        else:
            keep.append(h)
    st["holds"] = keep
    procs, keep = Procs(), []
    for h in st["holds"]:
        states = [procs.state(r)[0] for r in h["pids"]]
        if h["pids"] and all(s == "dead" for s in states):
            ev.append(("reclaimed", h["id"], h["holder"], "pids-dead"))
            record_outcome(st, h["id"], "reclaimed", now)
        else:
            # records proved dead go (crashed `run --id` wrappers never pile up to the cap)
            h["pids"] = [r for r, s in zip(h["pids"], states) if s != "dead"]
            keep.append(h)
    st["holds"] = keep
    for h in list(st["holds"]):
        if h.get("pids"):
            continue
        if now["bt"] < h["renewed_bt"] + h["lease_s"] + cfg["grace_s"]:
            continue
        others = [o for o in st["holds"] if o is not h]
        if expired_job_gone(reading, others, cfg):
            st["holds"].remove(h)
            ev.append(("reclaimed", h["id"], h["holder"], "lease-expired"))
            record_outcome(st, h["id"], "reclaimed", now)
        elif not h.get("stale"):
            h["stale"] = True
            ev.append(("stale", h["id"], h["holder"],
                       "lease expired, memory still in use: ask the operator"))
    keep = []
    for t in st["tickets"]:
        if now["bt"] - t["polled_bt"] > t["ttl_s"]:
            ev.append(("dropped", t["id"], t["holder"], "ticket-expired"))
            record_outcome(st, t["id"], "cancelled", now)
        else:
            keep.append(t)
    st["tickets"] = keep
    ev += end_failed_deps(st, now)
    mark_preempt(st, reading, cfg, now)
    ev += mark_overran(st, now)
    return ev


def queue_order(tickets):
    """Higher priority first, then arrival. The grant pass walks this order and stops at the
    first ticket that cannot run, so priority is strict: a lower-priority ticket never runs
    while a higher-priority one waits, even when it would fit."""
    return sorted(tickets, key=lambda t: (-t["priority"], t["seq"]))


def behind_count(tickets, t):
    """How many tickets ahead of t have a strictly higher priority: the ones t waits behind
    whatever fits. Tickets of its own priority ahead of it are not counted."""
    order = queue_order(tickets)
    ahead = order[:[o["id"] for o in order].index(t["id"])]
    behind = sum(1 for o in ahead if o["priority"] > t["priority"])  # check: behind-count
    return behind


def gating_holds(holds):
    """The holds the priority gate reads: every hold, server holds included, idle or not
    (decision 431 (a)). The one flip point: (b) would drop a server hold whose last probe
    was idle, (c) every server hold."""
    return list(holds)  # check: gate-servers


def gate_count(holds, t):
    """How many holds the gate reads run at a strictly higher priority than t."""
    return sum(1 for h in gating_holds(holds) if h.get("priority", 0) > t["priority"])


def gate_reason(holds):
    """The gate's sentence, naming the highest-priority hold the gate reads (the first such
    one on a tie)."""
    h = max(gating_holds(holds), key=lambda x: x.get("priority", 0))
    return f"a higher-priority hold is running ({h['id']}, {h['holder']}): starts when it ends"


def behind_line(tickets, t, holds=()):
    """The "behind N higher-priority tickets" line, which gains "and M higher-priority holds
    running" when M > 0 (holds alone: "behind M higher-priority holds running"); None when
    both are 0."""
    n, m = behind_count(tickets, t), gate_count(holds, t)
    parts = [f"{n} higher-priority ticket{'' if n == 1 else 's'}"] if n else []
    if m:
        parts.append(f"{m} higher-priority hold{'' if m == 1 else 's'} running")
    return "behind " + " and ".join(parts) if parts else None


def idle_card(reading, cfg):
    """The one idle test, shared by inspect's verdict and clean slots: used ≤ idle_floor +
    slack_card and, on a sighted reading, no listed app above 256 MiB. (idle, why not)."""
    if not (reading["measured"] and reading["ok"]):
        return False, "no reading"
    floor, slack, used = cfg["idle_floor_mib"], slack_card(reading["total"]), reading["used"]
    if used > floor + slack:
        return False, f"{used} MiB used, above the idle floor {floor} + slack {slack} MiB"
    big = [(p, m) for p, m in reading["apps"] or [] if m > APP_MIN_MIB] if reading["sighted"] else []
    if big:
        return False, "listed apps above {} MiB: {}".format(
            APP_MIN_MIB, ", ".join(f"pid {p} {m} MiB" for p, m in big[:8]))
    return True, None


def clean_stuck(t, st, reading, cfg):
    """A clean head ticket that nothing in the protocol can clear: no hold is left, the
    last hold ended at least CLEAN_SETTLE_S before the reading, and the card still fails
    the idle test."""
    return (t.get("clean") and not st["holds"] and reading["measured"] and reading["ok"]
            and reading["bt"] >= st.get("freed_bt", float("-inf")) + CLEAN_SETTLE_S
            and not idle_card(reading, cfg)[0])


def end_ticket(st, t, why, now, code=7):
    """Drop a ticket and keep why, and the exit code its waiter gets, for its waiter (the
    newest ENDED_MAX, an hour at most); its outcome is cancelled."""
    st["tickets"].remove(t)
    record_outcome(st, t["id"], "cancelled", now, why, code)  # check: ended-in-outcome
    kept = [e for e in st.get("ended", []) if now["bt"] - e["bt"] < TTL_MAX_S * 2]
    st["ended"] = (kept + [{"id": t["id"], "why": why, "bt": now["bt"], "code": code}])[-ENDED_MAX:]


def ended_rec(st, tid):
    """Why ticket tid ended under its waiter, and its code: from ended, else from its
    outcome (one sweep may end more tickets than ended keeps)."""
    for e in st.get("ended", []):
        if e["id"] == tid:
            return e
    o = st.get("outcomes", {}).get(tid)
    return o if o and "why" in o else None


def ended_why(st, tid):
    e = ended_rec(st, tid)
    return e["why"] if e else None


def ended_code(st, tid):
    e = ended_rec(st, tid)
    return e.get("code", 7) if e else 7


def why_not_kind(t, holds, U, passed, reading, cfg, use):
    """Why ticket t cannot be granted now, as (kind, text); None when it can. use is
    hold_use's map for this reading: each hold counts at its charge. The kind is one of
    "reading" (the reading failed), "holds-cap" (HOLDS_MAX holds exist), "exclusive-wait"
    (an exclusive ticket waiting for the holds to end), "clean" (the card is not idle),
    "exclusive-hold" (a shared ticket behind an exclusive hold), "gate" (a higher-priority
    hold runs), "fit" (the accounting) or "measured" (the measured guard alone)."""
    if reading["measured"] and not reading["ok"]:
        return "reading", reading["error"]
    if len(holds) >= HOLDS_MAX:  # check: holds-cap-why
        return "holds-cap", (f"the hold cap is reached ({HOLDS_MAX} holds): nothing more is "
                             "granted until one ends")
    if t["mode"] == "exclusive":
        if holds:
            # still gated: it waits on the gate first, so no backfill
            if gate_count(holds, t):  # check: exclusive-gate
                return "gate", gate_reason(holds)
            return "exclusive-wait", "exclusive: waits until no hold is left"
        if t.get("clean"):
            idle, why = idle_card(reading, cfg)
            if not idle:
                return "clean", f"clean: waits until the card is idle ({why})"
    elif any(h["mode"] == "exclusive" for h in holds):
        return "exclusive-hold", "an exclusive hold is in place"
    if any(h.get("priority", 0) > t["priority"] for h in gating_holds(holds)):  # check: priority-gate
        return "gate", gate_reason(holds)
    cap = cap_of(reading, cfg)
    held = sum(charge(h, use, reading["sighted"]) for h in holds)
    if held + U + t["vram_mib"] > cap:
        return "fit", (f"does not fit: holds {held} + unaccounted {U} "
                       f"+ {t['vram_mib']} MiB > {cap} MiB")
    above = max(0, reading["used"] - cfg["idle_floor_mib"]) if reading["measured"] else 0
    if reading["measured"] and above + passed + t["vram_mib"] > cap:
        return "measured", (f"measured: {above} MiB in use above the idle floor + "
                            f"{t['vram_mib']} MiB > {cap} MiB")
    return None


def why_not(t, holds, U, passed, reading, cfg, use):
    """why_not_kind's text alone; None when t can be granted now."""
    why = why_not_kind(t, holds, U, passed, reading, cfg, use)
    return None if why is None else why[1]


def grant_ticket(st, t, reading, U, now):
    """Turn ticket t into a hold, granted now; the hold."""
    st["tickets"].remove(t)
    h = dict(t)
    for k in ("polled_bt", "max_wait_s", "after", "after_ok", "preempt", "head_since_bt"):
        h.pop(k, None)
    h.update(granted_bt=now["bt"], granted_wall=now["wall"], renewed_bt=now["bt"],
             renewed_wall=now["wall"], claimed=False, pids=[], stale=False,
             measured=reading["measured"],
             u_at_grant=U if reading["sighted"] else None)
    st["holds"].append(h)
    return h


def grant_pass(st, reading, cfg, now):
    """Strict order: walk the queue from its head, stop at the first ticket that cannot run.
    Across priorities that wait is by design, not a bound: a lower-priority ticket never runs
    while a higher-priority one waits. A later ticket of the head's priority passes it only
    by backfill. A ticket whose dependencies are not met is passed over: it holds no place
    and blocks nobody."""
    ev = []
    if reading["measured"] and not reading["ok"]:
        return ev
    if reading["measured"] and reading["bt"] < st.get("freed_bt", float("-inf")):
        return ev  # a hold ended after this reading: grant on the next, fresher one
    U = memory_view(reading, st["holds"], cfg)[0]
    use = hold_use(reading, st["holds"], cfg)  # once per pass, from this pass's reading
    passed = 0
    for t in queue_order(st["tickets"]):
        # at HOLDS_MAX nothing more is granted: why_not_kind's "holds-cap" stops the walk
        if t["vram_mib"] > cap_of(reading, cfg):
            st["tickets"].remove(t)
            record_outcome(st, t["id"], "cancelled", now)
            ev.append(("dropped", t["id"], t["holder"],
                       f"over-cap: {t['vram_mib']} MiB can never be granted on this card"))
            continue
        if not deps_met(st, t):
            continue  # check: dep-ineligible
        if t["holder"] in {h["holder"] for h in st["holds"]}:
            ev.append(("skipped", t["id"], t["holder"], "its holder already has a hold"))
            continue
        if clean_stuck(t, st, reading, cfg):
            end_ticket(st, t, NOT_IDLE, now)  # it must not hold the head for its max-wait
            ev.append(("dropped", t["id"], t["holder"], "not-idle: " + NOT_IDLE))
            continue
        why = why_not_kind(t, st["holds"], U, passed, reading, cfg, use)
        if why is not None:
            head, kind = t, why[0]
            head.setdefault("head_since_bt", now["bt"])  # check: head-since
            ev += backfill(st, head, kind, use, U, passed, reading, cfg, now)  # check: backfill-call
            break  # strict head-of-line: nothing of lower priority passes the head
        h = grant_ticket(st, t, reading, U, now)
        passed += t["vram_mib"]
        ev.append(("granted", h["id"], h["holder"], h["mode"]))
    return ev


# ---------------------------------------------------------------- backfill

def backfill_tier_ok(c, head, holds):
    """Whether candidate c is of a priority that may be backfilled past the head: decision
    429's one flip point. (a), built: the head's own priority, so the scan ends at the first
    lower-priority ticket. (b) would admit a lower-priority c whose priority equals every
    running hold's (and would need the strict-priority sentences reworded)."""
    return c["priority"] == head["priority"]  # check: backfill-tier


def hold_end(h):
    """A hold's expected end on the boot-time clock: its grant plus its estimate (no max
    with now: a hold past its end has an end in the past)."""
    return h["granted_bt"] + h["est_min"] * 60


def eta_end(h, head, now):
    """When hold h is expected to leave, for the head's expected start: its end, except a
    preemptible hold backfilled ahead of this same head, which is asked to yield (11) once
    the head would fit, so it counts as leaving now (its own end would make the start late
    and let a long job that really delays the head pass by rule 1)."""
    if h.get("preemptible") and h.get("backfill_for") == head["id"]: return now["bt"]  # check: eta-yields
    return hold_end(h)


def head_eta(st, head, kind, use, reading, cfg, now):
    """When the head is expected to start, from the holds' own estimates (eta_end); None
    when no estimate can say (the head fails only the measured guard, it could not fit even
    with every hold gone, or a stored estimate is bad). Exclusive: the last hold's leaving.
    Shared: the leaving of the first hold, in that order, whose leaving (with those before
    it) lets the head fit the accounting, every other hold at its charge and the
    unaccounted memory at u_whatif_of."""
    if kind == "measured": return None  # check: eta-measured
    holds = st["holds"]
    try:
        ends = {h["id"]: eta_end(h, head, now) for h in holds}
    except (TypeError, ValueError, OverflowError):
        return None
    if not holds or not all(isinstance(e, (int, float)) and math.isfinite(e)
                            for e in ends.values()):
        return None
    if head["mode"] == "exclusive":
        return max(ends.values())
    rest = list(holds)
    rest.sort(key=lambda x: ends[x["id"]])  # check: eta-order
    cap, sighted, removed = cap_of(reading, cfg), reading["sighted"], []
    while rest:
        h = rest.pop(0)
        removed.append(h)
        # the unaccounted memory as it would be with those holds gone (a hold's memory may
        # sit inside U: blind, or its processes not attached), as fits_without counts it
        u = u_whatif_of(reading, holds, cfg, removed)  # check: eta-whatif
        if sum(charge(x, use, sighted) for x in rest) + u + head["vram_mib"] <= cap:
            return ends[h["id"]]
    return None


def backfill(st, head, kind, use, U, passed, reading, cfg, now):
    """At a head waiting for memory (kind in BACKFILL_KINDS, never a --clean one), grant
    later tickets of its priority (backfill_tier_ok) that can run now and either are
    --preemptible or end, by their --est-min, before the head's expected start (head_eta);
    none once the head has waited backfill_stop_min since it first became the head (0 turns
    backfill off). Each backfilled hold carries backfill_for (the head's id) and, granted on
    the time rule, backfill_by_bt (the start it promised not to delay)."""
    ev = []
    if kind not in BACKFILL_KINDS or head.get("clean"): return ev  # check: backfill-kinds
    if cfg["backfill_stop_min"] == 0 or now["bt"] - head["head_since_bt"] >= cfg["backfill_stop_min"] * 60: return ev  # check: backfill-rule2
    eta = head_eta(st, head, kind, use, reading, cfg, now)
    order = queue_order(st["tickets"])
    for c in order[order.index(head) + 1:]:
        if not backfill_tier_ok(c, head, st["holds"]): break  # check: backfill-scan
        if not deps_met(st, c) or c.get("clean"):
            continue
        if c["holder"] in {h["holder"] for h in st["holds"]}:
            continue
        if why_not(c, st["holds"], U, passed, reading, cfg, use) is not None:
            continue
        ok_time = c.get("preemptible") or (eta is not None and now["bt"] + c["est_min"] * 60 <= eta)  # check: backfill-rule1
        if not ok_time:
            continue
        h = grant_ticket(st, c, reading, U, now)
        h["backfill_for"] = head["id"]
        h["backfill_by_bt"] = None if c.get("preemptible") else eta
        passed += c["vram_mib"]
        ev.append(("granted", h["id"], h["holder"], h["mode"]))
        ev.append(("backfilled", h["id"], h["holder"], f"ahead of {head['id']}"))
    return ev


def backfill_overran(st, h, now):
    """Whether hold h, backfilled on the time rule, has run past the start it promised and
    the ticket it was backfilled ahead of still waits."""
    by = h.get("backfill_by_bt")
    return (by is not None and now["bt"] > by
            and any(t["id"] == h.get("backfill_for") for t in st["tickets"]))


def mark_overran(st, now):
    """Kept by every sweep: the backfill-overran event, raised once per hold. Nothing is
    stopped: the hold's overtime and the operator's break apply as for any hold."""
    ev = []
    for h in st["holds"]:
        if backfill_overran(st, h, now):
            if not h.get("overran_notified"):  # check: backfill-overran-once
                h["overran_notified"] = True
                ev.append(("backfill-overran", h["id"], h["holder"],
                           f"delays {h['backfill_for']}"))
    return ev


# ---------------------------------------------------------------- yield and preemption

def u_whatif_of(reading, holds, cfg, B):
    """The memory no hold accounts for, as it would be with the holds in B gone (for a yield
    or the unservable flag only; a grant uses the live U). Sighted: the least U recorded at
    any of their grants, so an app server's temporary memory beside them is not treated as
    permanent; blind: U less their budgets, since a blind U counts their use."""
    U = memory_view(reading, holds, cfg)[0]
    if reading["sighted"]:
        u_whatif = min([U] + [h["u_at_grant"] for h in B if h.get("u_at_grant") is not None])  # check: whatif-sighted
    else:
        u_whatif = max(0, U - sum(h["vram_mib"] for h in B))
    return u_whatif


def fits_without(st, reading, cfg, t, B):
    """Whether ticket t fits the accounting with the holds in B gone and every other hold
    at its charge, the unaccounted memory at u_whatif_of."""
    holds, sighted = st["holds"], reading["sighted"]
    use, u_whatif = hold_use(reading, holds, cfg), u_whatif_of(reading, holds, cfg, B)
    gone = {h["id"] for h in B}
    others = [h for h in holds if h["id"] not in gone]
    cap = cap_of(reading, cfg)
    fits = sum(charge(h, use, sighted) for h in others) + u_whatif + t["vram_mib"] <= cap  # check: whatif-fits
    return fits


def blockers(st, reading, cfg):
    """(head, B): the head (the first ticket in queue order whose dependencies are met) and
    the holds that block it, each asked to yield at renew. B is the holds whose leaving would
    let the head run: every hold for an exclusive head, none while a higher-priority hold
    still gates it; the exclusive hold before a shared
    one; the higher-priority holds the gate reads for a gated one; every hold for one that
    does not fit; none for one that fits and fails only the measured guard. B counts only
    when the head would then fit (fits_without); otherwise it is empty, as it is when the
    head can run now or the reading failed."""
    head = next((t for t in queue_order(st["tickets"]) if deps_met(st, t)), None)  # check: head-eligible
    if head is None or (reading["measured"] and not reading["ok"]):
        return head, []
    holds = st["holds"]
    U = memory_view(reading, holds, cfg)[0]
    use = hold_use(reading, holds, cfg)
    if why_not(head, holds, U, 0, reading, cfg, use) is None:
        return head, []  # it can run now: the next grant pass grants it
    higher = [h for h in gating_holds(holds) if h.get("priority", 0) > head["priority"]]
    if head["mode"] == "exclusive":
        # still gated by a higher-priority hold: lower holds yielding would leave the card
        # idle, so no one is asked, as for a gated shared head (the librarian's decision)
        B = [] if higher else list(holds)  # check: exclusive-gated
    elif any(h["mode"] == "exclusive" for h in holds):
        B = [h for h in holds if h["mode"] == "exclusive"]
    elif higher:
        B = higher
    elif (sum(charge(h, use, reading["sighted"]) for h in holds) + U + head["vram_mib"]
          > cap_of(reading, cfg)):
        B = list(holds)
    else:
        B = []  # it fits the accounting and fails only the measured guard
    return head, (B if B and fits_without(st, reading, cfg, head, B) else [])


def yield_code(h, head, st, reading, cfg):
    """renew's code for a hold h in the head's B: 0 when h runs at a higher priority than the
    head (a lower-priority ticket never asks a higher-priority hold to yield), and 0 when h
    was backfilled ahead of an exclusive head while a hold it was not backfilled past still
    runs (its leaving would not start the head); 11 when the
    head carries --preempt at a strictly higher priority and h is preemptible, or when h was
    backfilled ahead of this head, is preemptible, and the head would fit with the holds
    backfilled ahead of it gone and every other hold at its charge (so a fresh backfill is
    not churned while the head still waits on other holds); else 10."""
    if h.get("priority", 0) > head["priority"]: return 0  # check: no-yield-up
    backfilled = [x for x in st["holds"] if x.get("backfill_for") == head["id"]]
    # an exclusive head starts only once every hold is gone: while a hold it was not
    # backfilled past still runs, a backfilled hold leaving would not start it (churn)
    if h.get("backfill_for") == head["id"] and head["mode"] == "exclusive" and len(backfilled) < len(st["holds"]): return 0  # check: backfill-yield-exclusive
    if h.get("backfill_for") == head["id"] and h.get("preemptible") and fits_without(st, reading, cfg, head, backfilled):  # check: backfill-yield
        return 11
    return 11 if (head.get("preempt") and head["priority"] > h.get("priority", 0) and h.get("preemptible")) else 10  # check: preempt-code


def asked_to_yield(st, reading, cfg):
    """(head, {hold id: 10 or 11}): the holds in the head's B that get a code."""
    head, B = blockers(st, reading, cfg)
    codes = {h["id"]: yield_code(h, head, st, reading, cfg) for h in B}
    return head, {k: v for k, v in codes.items() if v}


def mark_preempt(st, reading, cfg, now):
    """Kept by every sweep: preempt_since_bt is set when a hold first gets 11's condition and
    dropped when it lapses (the ticket granted, gone or no longer the head). A failed reading
    decides nothing, so it changes nothing."""
    if reading["measured"] and not reading["ok"]:
        return
    _, codes = asked_to_yield(st, reading, cfg)
    for h in st["holds"]:
        if codes.get(h["id"]) == 11:
            h.setdefault("preempt_since_bt", now["bt"])
        else:
            h.pop("preempt_since_bt", None)


def preempt_ignored(h, now, cfg):
    """status's flag for a hold asked to yield (11) for longer than preempt_grace_min."""
    if not _is(h.get("preempt_since_bt"), NUM):
        return None
    if now["bt"] - h["preempt_since_bt"] > cfg["preempt_grace_min"] * 60:  # check: preempt-ignored
        return (f"PREEMPTION IGNORED: asked to yield "
                f"{round((now['bt'] - h['preempt_since_bt']) / 60)} min ago, past the "
                f"{cfg['preempt_grace_min']} min grace: the operator decides "
                "(references/recovery.md)")
    return None


def unservable(st, reading, cfg, head):
    """The sentence flagging a head that cannot fit even with every hold gone (so no hold is
    asked to yield for it), else None."""
    if head is None or (reading["measured"] and not reading["ok"]):
        return None
    if fits_without(st, reading, cfg, head, st["holds"]):
        return None
    u = u_whatif_of(reading, st["holds"], cfg, st["holds"])
    return (f"unservable: ticket {head['id']} ({head['holder']}) at the head cannot fit even "
            f"with every hold gone ({head['vram_mib']} MiB + {u} MiB unaccounted > "
            f"{cap_of(reading, cfg)} MiB): no hold is asked to yield for it; it waits until "
            "memory no hold accounts for is freed, or until its --max-wait")


def cost_notes(st, h):
    """The other holds' cost notes, shown on a shared grant made beside them."""
    if h["mode"] != "shared":
        return []
    return [{"id": o["id"], "holder": o["holder"], "cost_note": o["cost_note"]}
            for o in st["holds"] if o["id"] != h["id"] and o.get("cost_note")]


class Ctx:
    """What a command's body (<cmd>_body(ctx, args)) is given: the loaded and swept state,
    the clock, the reading taken before the lock, the config and the state dir. A body takes
    no reading, runs nothing and never sleeps: every reading and wait is outside it."""

    def __init__(self, st, now, reading, cfg, d=None):
        self.st, self.now, self.reading, self.cfg, self.events = st, now, reading, cfg, []
        self.d = d
        self.start_ids = {h["id"] for h in st["holds"]}

    def mark_freed(self):
        """A hold that ended in this section (release, reclaim, signal) records when: a
        reading taken before then may miss memory its job loaded and left behind."""
        if self.start_ids - {h["id"] for h in self.st["holds"]}:
            self.st["freed_bt"] = max(self.st.get("freed_bt", 0), self.now["bt"])

    def grant(self):
        self.mark_freed()
        self.events += end_failed_deps(self.st, self.now)  # an entry that just ended may fail one
        self.events += grant_pass(self.st, self.reading, self.cfg, self.now)


def transact(d, cfg, reading, body):
    """The reading was taken before; here one locked section: load, sweep, body, save.

    A body that refuses (raises Fail) still leaves the sweep's work saved: the state as
    swept, never the body's partial changes, and only when the sweep changed something.
    The refusal itself goes out unchanged; a failed save of the swept state leaves the old
    state standing, as before, and never replaces the refusal."""
    with locked(d):
        seen = []
        st = load_state(d, seen)
        now = clock()
        note_foreign(st, seen[0], now)
        loaded = json.dumps(st, sort_keys=True)  # snapshots for a refusal, below
        ctx = Ctx(st, now, reading, cfg, d)
        ctx.events += sweep(st, reading, cfg, ctx.now, boot_id())
        ctx.mark_freed()
        swept = json.dumps(st, sort_keys=True)
        try:
            out = body(ctx)
        except Fail:
            if swept != loaded:
                with contextlib.suppress(Fail):
                    save_state(d, json.loads(swept))
            raise
        ctx.mark_freed()
        save_state(d, st)
    return out, ctx.events


class Transport:
    """How a command's body reaches the state: run(d, cfg, reading, body) applies body to the
    state in one locked section and returns (body's result, the section's events)."""

    def run(self, d, cfg, reading, body):
        raise NotImplementedError


class DirectTransport(Transport):
    """This process, under the lock (transact): the only transport before the daemon."""

    def run(self, d, cfg, reading, body):
        return transact(d, cfg, reading, body)


TRANSPORT = DirectTransport()


def find(items, key, value):
    for x in items:
        if x[key] == value:
            return x
    return None


def check_one_entry(st, holder, t):
    """One entry per holder, relaxed once: a holder with holds may file one ticket that
    names every hold it has with --after or --after-ok (it is not placed until they end).

    The new entry's id first: the same id filed again by the same holder returns that live
    entry (its current answer, nothing new filed); by another holder it is refused (7); an id
    that has already ended is refused (5). Returns the live entry so named, else None."""
    existing = find(st["holds"], "id", t["id"]) or find(st["tickets"], "id", t["id"])
    if existing is not None and existing["holder"] == holder:  # check: id-idempotent
        return existing
    if existing is not None:
        raise Fail(7, f"entry {t['id']} is another holder's: an entry id names one entry")
    ended = st.get("outcomes", {}).get(t["id"])
    if ended is not None:
        raise Fail(5, f"entry {t['id']} has already ended ({ended['end']}): read `status --id "
                      f"{t['id']}`; file again under a new id if wanted")
    own_hold_ids = [h["id"] for h in st["holds"] if h["holder"] == holder]
    if own_hold_ids:
        if not set(own_hold_ids) <= set(t["after"]) | set(t["after_ok"]):  # check: own-hold-after
            raise Fail(7, f"{holder} already holds {own_hold_ids[0]}: release first, or file "
                          f"the next ticket --after {own_hold_ids[0]}; waiting while holding "
                          "can deadlock")
    t = find(st["tickets"], "holder", holder)
    if t is not None:
        raise Fail(7, f"{holder} already has ticket {t['id']}: one entry per holder; wait "
                      "on it or release it")


def entry_by_holder(st, holder):
    """The holder's hold, else its ticket: ('hold', h), ('ticket', t) or (None, None)."""
    for kind, items in (("hold", st["holds"]), ("ticket", st["tickets"])):
        for x in items:
            if x["holder"] == holder:
                return kind, x
    return None, None


def clear_estimate(st, now, t):
    """Seconds until the queue ahead of t is expected to clear (bad stored values skipped)."""
    def est(x):
        v = x.get("est_min")
        return v * 60 if isinstance(v, (int, float)) and math.isfinite(v) else 0
    rem = []
    for h in st["holds"]:
        left = h["granted_bt"] + est(h) - now["bt"]
        rem.append(left if left > 0 else 0.25 * est(h))
    ahead = 0
    for o in queue_order(placed(st, t)):  # a ticket waiting on dependencies holds no place
        if o["id"] == t["id"]:
            break
        ahead += est(o)
    return (max(rem) if rem else 0) + ahead


# ---------------------------------------------------------------- views

def overtime(h, now):
    """(seconds past the expected end, the break threshold in seconds), or None while the
    hold is within its estimate. Bad stored values count as not overtime."""
    try:
        est = h["est_min"] * 60
        over = now["bt"] - (h["granted_bt"] + est)
        threshold = max(OVERTIME_MIN_S, 0.25 * est)
    except (TypeError, ValueError, OverflowError):
        return None
    if not (math.isfinite(over) and math.isfinite(threshold)) or over <= 0:
        return None
    return over, threshold


def overtime_text(h, now):
    ot = overtime(h, now)
    if ot is None:
        return None
    over, threshold = ot
    if over >= threshold:
        return (f"OVERTIME {round(over / 60)} min past its expected end: breakable; the "
                "operator decides (references/recovery.md)")
    return (f"OVERTIME {round(over / 60)} min past its expected end; breakable by the "
            f"operator after {round(threshold / 60)} min over")


def hold_line(h, now, charge_mib=None):
    s = (f"hold {h['id']} {h['holder']} {h['mode']}{' clean' if h.get('clean') else ''} "
         f"{h['vram_mib']} MiB "
         f"purpose \"{h['purpose']}\", expected end "
         f"{host_time(now, h['granted_bt'] + h['est_min'] * 60)}")
    if h["pids"]:
        s += f", {len(h['pids'])} PID{'s' if len(h['pids']) > 1 else ''} attached"
    if charge_mib is not None and charge_mib > h["vram_mib"]:
        s += f"; counts {charge_mib} MiB, measured above its {h['vram_mib']} MiB budget"
    ot = overtime_text(h, now)
    if ot:
        s += "; " + ot
    if h.get("stale"):
        s += "; STALE: lease expired, memory still in use: ask the operator"
    if not h.get("claimed"):
        s += "; granted, not yet claimed"
    return s


def ticket_line(t, pos, now):
    return (f"ticket {t['id']} #{pos} {t['holder']} {t['mode']}"
            f"{' clean' if t.get('clean') else ''} {t['vram_mib']} MiB "
            f"purpose \"{t['purpose']}\", waiting {round((now['bt'] - t['requested_bt']) / 60)} min")


def head_lines(d, st):
    return [f"state dir {d} (instance {st.get('instance', '?')})"]


def reading_line(reading, U):
    if not reading["measured"]:
        return "reading: unmeasured (measure is false in the host config)"
    if not reading["ok"]:
        return f"reading: {reading['error']}"
    mode = "sighted" if reading["sighted"] else "blind"
    return (f"reading: {mode}, {reading['used']} of {reading['total']} MiB used, "
            f"unaccounted {U} MiB")


def queue_lines(st, now, mine=None, under=None, behind=None, charges=None, gate=(),
                deps=None, flags=None, notes=None):
    """Each hold (with flags[h id] appended to its line, and the lines under(h) gives,
    indented), then the queue in order, with notes[t id] under a ticket; with
    behind (the whole state), each placed ticket's "behind N" line under it, counting the
    higher-priority holds in gate (the whole state's holds) too, and under a ticket the
    gate holds back the gate's sentence; with charges ({hold id: MiB}), each hold's charge
    when it is above its budget; with deps (the whole state), under each ticket that names
    dependencies, where they stand. A ticket whose dependencies are not met holds no
    place: it gets no behind or gated line."""
    lines = []
    for h in st["holds"]:
        lines.append("; ".join([hold_line(h, now, (charges or {}).get(h["id"]))]
                               + (flags or {}).get(h["id"], [])))
        lines += ["  " + ln for ln in (under(h) if under else [])]
    lines = lines or ["no holds"]
    full = deps if deps is not None else behind
    for pos, t in enumerate(queue_order(st["tickets"]), 1):
        lines.append(ticket_line(t, pos, now) + (" (yours)" if t["id"] == mine else ""))
        lines += ["  " + ln for ln in (notes or {}).get(t["id"], [])]
        if full is not None and (t.get("after") or t.get("after_ok")):
            met = deps_met(full, t)
            lines.append(f"  {dep_text(full, t)}: "
                         + ("dependencies met" if met else "waits on its dependencies, "
                            "holding no place in the queue"))
            if not met:
                continue
        ln = behind_line(placed(behind, t), t, gate) if behind is not None else None
        if ln:
            lines.append("  " + ln)
        if gate_count(gate, t):
            lines.append("  gated: " + gate_reason(gate))
    return lines


# ---------------------------------------------------------------- commands

def bounded(name, v, lo, hi, lo_open=False):
    """A finite number within [lo, hi] (or (lo, hi]), else a usage error."""
    if not number(v, lo, hi, lo_open):
        raise Fail(2, f"{name} must be a finite number {'above' if lo_open else 'of at least'} "
                      f"{lo} and at most {hi}")
    return v


def dep_args(args):
    """(after, after_ok) from --after and --after-ok: entry ids only, at most DEPS_MAX."""
    after = list(dict.fromkeys(getattr(args, "after", None) or []))
    after_ok = list(dict.fromkeys(getattr(args, "after_ok", None) or []))
    for i in after + after_ok:
        if not ID_RE.fullmatch(i):
            raise Fail(2, f"--after and --after-ok take entry ids (g- and 8 or 16 hex digits), "
                          f"never a name: {clean(i)!r}")
    if len(after) + len(after_ok) > DEPS_MAX:
        raise Fail(7, f"a ticket names at most {DEPS_MAX} dependencies in all")
    return after, after_ok


def check_deps(st, t):
    """Each dependency is a live ticket or hold, or an entry whose outcome is recorded: ids
    that exist at filing (and ids are random, never reused), so no cycle can form."""
    live = {x["id"] for x in st["holds"] + st["tickets"]}
    for i in t.get("after", []) + t.get("after_ok", []):
        if i not in live and i not in st.get("outcomes", {}):
            raise Fail(7, f"no ticket, hold or recorded outcome {i}: a dependency names an "
                          "entry that exists, by the id request, acquire or run printed")


def ticket_from(args, cfg, st, now):
    bounded("--vram", args.vram, 0, MAX_MIB)
    bounded("--priority", args.priority, -PRIORITY_MAX, PRIORITY_MAX)
    bounded("--est-min", args.est_min, 0, WEEK_MIN, lo_open=True)
    ttl = cfg["ticket_ttl_s"] if args.ttl is None else args.ttl
    bounded("--ttl", ttl, TTL_MIN_S, TTL_MAX_S)
    max_wait = cfg["max_wait_min"] if args.max_wait is None else args.max_wait
    bounded("--max-wait", max_wait, 0, WEEK_MIN, lo_open=True)
    if args.lease is not None:
        bounded("--lease", args.lease, 1, DAY_S)
    holder = clean(args.holder)
    if not holder:
        raise Fail(2, "--holder must name you")
    if getattr(args, "clean", False):
        if args.mode != "exclusive":
            raise Fail(2, "--clean is a clean-measurement exclusive slot: pass --mode exclusive")
        if not cfg["measure"]:
            raise Fail(7, "--clean needs a VRAM reading to see the card at its idle floor, and "
                          "measure is false on this host")
    after, after_ok = dep_args(args)
    if args.entry_id is not None:  # the caller's own id for the entry (a client's resend)
        if not ENTRY_ID_RE.fullmatch(args.entry_id):  # check: id-form
            raise Fail(2, f"--entry-id takes g- and 16 hex digits (8 for an older script's "
                          f"entry): {clean(args.entry_id)!r}")
    # the seq is taken only when the ticket is filed (request_body), so a resend changes none
    t = {"id": args.entry_id or ("g-" + secrets.token_hex(8)),  # check: long-ids
         "holder": holder, "purpose": clean(args.purpose),
         "job": clean(args.job or ""), "mode": args.mode, "vram_mib": args.vram,
         "priority": args.priority, "est_min": args.est_min,
         "lease_s": cfg["lease_s"] if args.lease is None else args.lease,
         "ttl_s": ttl, "max_wait_s": max_wait * 60, "seq": st["seq"] + 1,
         "requested_bt": now["bt"], "requested_wall": now["wall"], "polled_bt": now["bt"],
         "clean": bool(getattr(args, "clean", False)), "after": after, "after_ok": after_ok}
    # the yield options (protocol.md § Yield), stored only when given
    if getattr(args, "preempt", False):
        t["preempt"] = True
    if getattr(args, "preemptible", False):
        t["preemptible"] = True
    note = clean(getattr(args, "cost_note", None) or "")
    if note:
        t["cost_note"] = note
    return t


def request_body(ctx, args):
    """request's locked section (acquire's and run's too): file the ticket, or find the live
    entry its --entry-id already names, and run the grant pass. (code, entry, extra)."""
    st, now, reading, cfg = ctx.st, ctx.now, ctx.reading, ctx.cfg
    t = ticket_from(args, cfg, st, now)
    existing = check_one_entry(st, t["holder"], t)
    if existing is not None:
        t = existing  # the same entry filed again: its current answer, nothing new
    else:
        check_deps(st, t)
        if reading["ok"] and reading["total"] is not None and args.vram > cap_of(reading, cfg):
            raise Fail(7, f"--vram {args.vram} MiB is above what the card can ever grant "
                          f"({cap_of(reading, cfg)} MiB: total less the reserve)")
        if len(st["tickets"]) >= TICKETS_MAX:  # check: ticket-cap
            raise Fail(7, f"the queue is full ({TICKETS_MAX} tickets): wait and try again")
        st["seq"] = t["seq"]
        st["tickets"].append(t)
    ctx.grant()
    granted = find(st["holds"], "id", t["id"])
    if granted is not None:
        granted["claimed"] = True
        return 0, granted, {"beside": cost_notes(st, granted)}
    if ended_why(st, t["id"]):
        return ended_code(st, t["id"]), t, {"ended": ended_why(st, t["id"])}
    foreign = bool(t.get("after") or t.get("after_ok")) and foreign_recent(st, now)
    warn = None
    est = clear_estimate(st, now, t)
    if t["max_wait_s"] < est:
        warn = (f"--max-wait ends before the queue ahead is expected to clear (about "
                f"{round(est / 60)} min); for a long gap use a --max-wait above that "
                "plus your margin (SKILL.md, Waiting long)")
    U = memory_view(reading, st["holds"], cfg)[0] if reading["ok"] else 0
    head = head_ticket(st)
    why = why_not(head, st["holds"], U, 0, reading, cfg,
                  hold_use(reading, st["holds"], cfg)) if head else None
    return 3, t, {"warning": warn, "why": why, "foreign": foreign,
                  "unservable": unservable(st, reading, cfg, head),
                  "lines": queue_lines(st, now, t["id"], deps=st),
                  "head": head_lines(ctx.d, st)}


def do_request(d, cfg, args, reading):
    return TRANSPORT.run(d, cfg, reading, lambda ctx: request_body(ctx, args))[0]


def granted_out(d, h, reading, prefix="GRANTED", beside=()):
    """The grant's lines; beside, the cost notes of the holds a shared grant runs beside."""
    lines = [f"{prefix} {h['id']} {h['mode']} {h['vram_mib']} MiB for {h['holder']}"]
    if not reading["measured"]:
        lines.append("unmeasured: the host config turns the VRAM check off")
    for o in beside:
        lines.append(f"beside {o['holder']}: {o['cost_note']}")  # check: cost-note
    return 0, lines, {"hold": h, "beside": list(beside)}


def queued_out(t, extra, cancelled=False, timeout=False):
    lines = list(extra["head"])
    if timeout:
        lines.append(f"timed out; ticket {t['id']} " + ("cancelled" if cancelled else
                     "kept: re-run `wait --ticket " + t["id"] + "` within its TTL"))
        if extra.get("behind"):
            lines.append(extra["behind"])
    else:
        lines.append(f"QUEUED {t['id']}")
    if extra.get("why"):
        lines.append(f"head of the queue waits: {extra['why']}")
    lines += extra["lines"]
    if extra.get("warning"):
        lines.append("warning: " + extra["warning"])
    if extra.get("unservable"):
        lines.append("warning: " + extra["unservable"])
    if extra.get("foreign"):
        lines.append("warning: " + FOREIGN_WARN)
    return lines


def nap_cap(ttl_s):
    """The longest sleep between polls: with two readings and a full lock wait on top,
    the next poll still lands inside the ticket's TTL."""
    return max(1.0, ttl_s / 2 - 2 * READ_TIMEOUT_S - LOCK_TIMEOUT_S)


def poll_of(args, cfg):
    return cfg["poll_s"] if args.poll is None else args.poll


def check_wait(timeout_s, poll_s, ttl_s=None):
    bounded("--timeout", timeout_s, 0, WEEK_MIN * 60)
    bounded("--poll", poll_s, POLL_MIN_S, POLL_MAX_S)
    if ttl_s is not None:
        bounded("--ttl", ttl_s, TTL_MIN_S, TTL_MAX_S)


def wait_step(ctx, tid, deadline, ttl_s, cancel):
    """One poll of a wait on ticket tid, in one locked section: the grant pass, then where
    tid stands. (kind, entry, extra), kind one of granted (extra: fresh, whether this poll
    claimed it, and beside, the cost notes shown with it), ended (entry: its exit code,
    extra: why), holding (extra: the own hold it names), max-wait, timeout (extra: the
    lines), waiting (extra: its ttl_s); exit 5 when tid is gone. deadline is on the boot-time
    clock. A caller that waits (wait_loop, the daemon) sleeps between steps, never inside."""
    st, now, reading, cfg = ctx.st, ctx.now, ctx.reading, ctx.cfg
    ctx.grant()
    h = find(st["holds"], "id", tid)
    if h is not None:
        fresh = not h["claimed"]
        h["claimed"] = True
        return "granted", h, {"fresh": fresh, "beside": cost_notes(st, h)}
    t = find(st["tickets"], "id", tid)
    if t is None and ended_why(st, tid):
        return "ended", ended_code(st, tid), ended_why(st, tid)
    if t is None:
        raise Fail(5, f"no ticket or hold {tid}: it expired, was reclaimed, released "
                      "or cancelled; do not start GPU work under it")
    held = {h["id"] for h in st["holds"] if h["holder"] == t["holder"]}
    named = set(t.get("after", [])) | set(t.get("after_ok", []))  # check: stored-deps
    if held & named:  # check: wait-while-holding
        if cancel:
            st["tickets"].remove(t)
            record_outcome(st, tid, "cancelled", now)
        return "holding", t, sorted(held & named)[0]
    t["polled_bt"] = now["bt"]
    if ttl_s is not None:
        t["ttl_s"] = ttl_s
    head = head_ticket(st)
    extra = {"head": head_lines(ctx.d, st), "lines": queue_lines(st, now, tid, deps=st),
             "why": why_not(head, st["holds"],
                            memory_view(reading, st["holds"], cfg)[0]
                            if reading["ok"] else 0, 0, reading, cfg,
                            hold_use(reading, st["holds"], cfg)) if head else None,
             "behind": behind_line(placed(st, t), t, st["holds"]),
             "behind_n": behind_count(placed(st, t), t),
             "behind_holds": gate_count(st["holds"], t)}
    if now["bt"] - t["requested_bt"] >= t["max_wait_s"]:
        st["tickets"].remove(t)
        record_outcome(st, tid, "cancelled", now)
        return "max-wait", t, extra
    if now["bt"] >= deadline:
        if cancel:
            st["tickets"].remove(t)
            record_outcome(st, tid, "cancelled", now)
        return "timeout", t, extra
    return "waiting", t, {"ttl_s": t["ttl_s"]}


def wait_loop(d, cfg, tid, timeout_s, poll_s, ttl_s, cancel):
    """Poll until granted, timed out or past max-wait; every decision in one locked section
    (wait_step), every reading and sleep outside it."""
    check_wait(timeout_s, poll_s, ttl_s)
    deadline = HOST.boottime() + timeout_s
    while True:
        if _SIGNALS:
            return on_signal(d, cfg, tid)
        reading = take_reading(cfg)
        (kind, x, extra), _ = TRANSPORT.run(
            d, cfg, reading, lambda ctx: wait_step(ctx, tid, deadline, ttl_s, cancel))
        if kind == "ended":
            return x, [f"ticket {tid} ended: {extra}"], {"ticket": tid, "ended": extra}
        if kind == "holding":
            return 7, [f"release {extra} first: ticket {tid} names your own hold {extra}, and "
                       "is placed only once it ends; waiting while holding can deadlock"
                       + ("; ticket cancelled" if cancel else "")], {
                "ticket": x, "holding": extra, "cancelled": cancel}
        if kind == "granted":
            beside, extra = extra["beside"], extra["fresh"]
            if _SIGNALS:
                return on_signal(d, cfg, tid, ours=extra)
            return granted_out(d, x, reading, beside=beside)
        if kind == "max-wait":
            lines = list(extra["head"]) + [
                f"MAX-WAIT reached; ticket {tid} cancelled: ask the operator, with these lines"]
            return 4, lines + extra["lines"], {"ticket": x}
        if kind == "timeout":
            return 3, queued_out(x, extra, cancelled=cancel, timeout=True), {
                "ticket": x, "cancelled": cancel, "behind": extra["behind_n"],
                "behind_holds": extra["behind_holds"]}
        left = deadline - HOST.boottime()
        nap = max(POLL_MIN_S, min(poll_s, nap_cap(extra["ttl_s"]), left))
        while nap > 0 and not _SIGNALS:
            step = min(SLICE_S, nap)
            HOST.sleep(step)
            nap -= step


def on_signal(d, cfg, tid, ours=False):
    """Signalled while waiting: cancel the ticket, or release a hold granted but not used
    (ours: this process claimed it and has not yet reported the grant)."""
    signum = _SIGNALS[0]
    reading = take_reading(cfg)

    def body(ctx):
        st = ctx.st
        t = find(st["tickets"], "id", tid)
        if t is not None:
            record_outcome(st, tid, "cancelled", ctx.now)
            st["tickets"].remove(t)
            return f"ticket {tid} cancelled"
        h = find(st["holds"], "id", tid)
        if h is not None and (ours or not h["claimed"]):
            st["holds"].remove(h)
            record_outcome(st, tid, "cancelled", ctx.now)
            ctx.grant()
            return f"hold {tid} released before it was used"
        if h is not None:
            return f"hold {tid} kept: it was already yours before this wait"
        return f"nothing left under {tid}"
    what, _ = transact(d, cfg, reading, body)
    return 128 + signum, [f"signal {signum}: {what}"], {}


@contextlib.contextmanager
def signal_flags():
    del _SIGNALS[:]
    old = {s: signal.signal(s, _on_signal) for s in MASKED}
    try:
        yield
    finally:
        for s, h in old.items():
            signal.signal(s, h)


def cmd_init(args):
    try:
        return _init(args)
    except OSError as e:
        raise Fail(8, f"init failed ({e}); nothing is shared until `init` succeeds once")


def _init(args):
    d = resolve_dir(args.dir)
    if os.path.lexists(d):
        if not os.path.isdir(d) or os.listdir(d):
            raise Fail(7, f"{d} exists and is not empty: `init` runs once, on a missing or "
                          "empty dir")
    probe = d
    while not os.path.exists(probe):
        probe = os.path.dirname(probe)
    refuse_network_fs(os.path.realpath(probe))
    st = {"format": FORMAT, "boot_id": boot_id(), "instance": secrets.token_hex(8),
          "seq": 0, "holds": [], "tickets": []}
    made_dir = not os.path.exists(d)
    os.makedirs(d, mode=0o700, exist_ok=True)
    made = []
    try:
        fd = open_state_dir(d)
        try:
            os.fchmod(fd, 0o700)  # on the folder opened, then that same descriptor judged
        except OSError:
            os.close(fd)
            raise
        dfd = keep_dir(d, fd)  # refuses a dir below a folder others can write
        os.close(os.open(LOCK, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600,
                         dir_fd=dfd))
        made.append(os.path.join(d, LOCK))
        with locked(d):
            save_state(d, st)
    except BaseException:
        # a half-made dir would refuse the next init: take back what this one made
        close_dirs()
        for f in made + [os.path.join(d, STATE)]:
            with contextlib.suppress(OSError):
                os.unlink(f)
        if made_dir:
            with contextlib.suppress(OSError):
                os.rmdir(d)
        raise
    return 0, [f"initialised {d} (instance {st['instance']})"], {"dir": d,
                                                                  "instance": st["instance"]}


def cmd_request(d, cfg, args):
    with signal_flags():
        reading = take_reading(cfg)
        code, x, extra = do_request(d, cfg, args, reading)
        if _SIGNALS:  # the caller never saw this answer: undo it
            return on_signal(d, cfg, x["id"], ours=(code == 0))
    return request_out(d, reading, code, x, extra)


def request_out(d, reading, code, x, extra):
    """request's output from request_body's answer."""
    if code == 0:
        return granted_out(d, x, reading, beside=extra["beside"])
    if code != 3:
        return ended_out(code, x, extra)
    data = {"ticket": x, "warning": extra["warning"], "unservable": extra["unservable"]}
    if extra["foreign"]:
        data["foreign_warning"] = FOREIGN_WARN
    return 3, queued_out(x, extra), data


def ended_out(code, t, extra):
    """A ticket ended in the section that filed it: 7 (not idle) or 13 (a dependency)."""
    return code, [f"ticket {t['id']} ended: {extra['ended']}"], {"ticket": t,
                                                                 "ended": extra["ended"]}


def cmd_acquire(d, cfg, args):
    check_wait(args.timeout, poll_of(args, cfg))
    with signal_flags():
        return _acquire(d, cfg, args)


def _acquire(d, cfg, args):
    reading = take_reading(cfg)
    code, x, extra = do_request(d, cfg, args, reading)
    if code == 0:
        if _SIGNALS:
            return on_signal(d, cfg, x["id"], ours=True)
        return granted_out(d, x, reading, beside=extra["beside"])
    if code != 3:
        return ended_out(code, x, extra)
    code, lines, data = wait_loop(d, cfg, x["id"], args.timeout, poll_of(args, cfg),
                                  None, cancel=not getattr(args, "keep_ticket", False))
    if code == 3 and extra.get("warning"):
        lines.append("warning: " + extra["warning"])
        data = dict(data, warning=extra["warning"])
    if code == 3 and extra.get("unservable"):
        lines.append("warning: " + extra["unservable"])
        data = dict(data, unservable=extra["unservable"])
    if extra.get("foreign"):  # it was queued while an older script could write
        lines.append("warning: " + FOREIGN_WARN)
        data = dict(data, foreign_warning=FOREIGN_WARN)
    return code, lines, data


def cmd_wait(d, cfg, args):
    with signal_flags():
        return wait_loop(d, cfg, args.ticket, args.timeout, poll_of(args, cfg), args.ttl,
                         cancel=False)


def release_body(ctx, args):
    """release's locked section: end the hold (its outcome as given) or cancel the ticket.
    An id that has already ended answers 0 with its outcome (a resend finds its own end).
    ((code, lines, data), the hold set before the release for verification, or None)."""
    st = ctx.st
    if args.holder is not None:
        kind, x = entry_by_holder(st, clean(args.holder))
        if kind is None:
            return (0, [f"no entry for {clean(args.holder)}; nothing to release"], {}), None
    else:
        key = args.id or args.ticket
        kind, x = "hold", find(st["holds"], "id", key)
        if x is None and args.ticket:
            kind, x = "ticket", find(st["tickets"], "id", key)
        if x is None:
            oid = key
            if oid in st.get("outcomes", {}):  # check: release-outcome
                end = st["outcomes"][oid]["end"]
                return (0, [f"{oid} has already ended ({end}); nothing to release"],
                        {"id": oid, "outcome": end, "already_ended": True}), None
            raise Fail(5, f"no {'hold' if args.id else 'ticket or hold'} {key}: it "
                          "expired, was reclaimed, released or cancelled")
    if kind == "ticket" and args.outcome:
        raise Fail(2, "--outcome applies to a hold; a ticket that never ran records "
                      "cancelled")
    # the hold set as it was, for verification after the lock is closed
    before = copy.deepcopy(st["holds"]) if kind == "hold" else None
    (st["holds"] if kind == "hold" else st["tickets"]).remove(x)
    # a hold ends as the caller says (ok, failed) or plainly released; a ticket never ran
    end = (args.outcome or "released") if kind == "hold" else "cancelled"
    record_outcome(st, x["id"], end, ctx.now)
    ctx.grant()
    verb = "released" if kind == "hold" else "cancelled"
    line = f"{verb} {x['id']} ({x['holder']})" + (
        f", outcome {end}" if kind == "hold" and args.outcome else "")
    return (0, [line], {kind: x, "outcome": end}), before


def release_timeout(cfg, args):
    timeout_s = cfg["verify_timeout_s"] if args.verify_timeout is None else args.verify_timeout
    bounded("--verify-timeout", timeout_s, 0, VERIFY_MAX_S)
    return timeout_s


def release_out(d, cfg, reading, result, timeout_s):
    """release's output: the body's answer, then (for a hold) the verification, outside the
    lock: every reading and poll below runs after the section is closed."""
    out, before = result
    if before is None:
        return out
    code, lines, data = out
    ok, more, info = verify_release(d, cfg, reading, data["hold"]["id"], before, timeout_s)
    return (0 if ok else 6), lines + more, dict(data, verify=info)


def cmd_release(d, cfg, args):
    timeout_s = release_timeout(cfg, args)
    reading = take_reading(cfg)  # the reading before the release: verification's baseline
    result, _ = TRANSPORT.run(d, cfg, reading, lambda ctx: release_body(ctx, args))
    return release_out(d, cfg, reading, result, timeout_s)


def slack_hold(vram):
    return max(SLACK_MIN_MIB, vram * 5 // 100)


def app_name(pid, root=None):
    try:
        raw = _read_bytes(pid, "cmdline", root)
    except Unreadable:
        return "?"
    first = (raw or b"").split(b"\0", 1)[0].decode("utf-8", "replace")
    return clean(os.path.basename(first)) or "?"


def verify_plan(cfg, before, hid, holds):
    """How a release of hid is verified, from the reading taken just before it and the hold
    set then: ('per-pid', the hold's apps), ('unaccounted', U at grant), ('blind', the
    expected drop), or ('unverified', why). Reads /proc; never under the lock."""
    h = find(holds, "id", hid)
    if not before["measured"]:
        return "unverified", "measure is false on this host: no reading to verify against"
    if not before["ok"]:
        return "unverified", "the reading before the release failed: " + before["error"]
    slack = slack_hold(h["vram_mib"])
    if before["sighted"]:
        keys = attribution_keys(holds, Procs())
        mine = [(pid, mib, start_ticks(pid)) for pid, mib in before["apps"]
                if attributed(pid, keys) == hid]
        if sum(m for _, m, _ in mine) > slack:
            return "per-pid", mine
        if _is(h.get("u_at_grant"), NUM):
            return "unaccounted", h["u_at_grant"]
    others = sum(o["vram_mib"] for o in holds if o["id"] != hid)
    return "blind", min(h["vram_mib"], max(0, before["used"] - others - cfg["idle_floor_mib"]))


def verify_step(plan, reading, procs, st, now):
    """One poll of a release verification: (freed, what is still seen). plan is (cfg, branch,
    arg, slack, known) from verify_plan; reading the one taken just before the release; procs
    the /proc view and st the state as the caller read them for this poll (st None when it
    could not be read); now this poll's reading. Reads nothing itself: the CLI loops over it
    (verify_release), and a caller with another view of /proc passes that view."""
    cfg, branch, arg, slack, known = plan
    before = reading
    if not now["ok"]:
        return False, [f"reading: {now['error']}"]
    if branch == "per-pid":
        if now["apps"] is None:
            return False, ["the apps list cannot be read now"]
        listed = dict((p, m) for p, m in now["apps"])
        left = []
        for pid, _, rec_start in arg:
            alive = procs.start(pid) == rec_start  # check: verify-injected
            if listed.get(pid, 0) > slack and rec_start is not None and alive:
                left.append((pid, listed[pid]))
        return not left, [f"pid {p} {procs.name(p)} still lists {m} MiB" for p, m in left]
    holds = st["holds"] if st is not None else None
    # holds granted after the release may have loaded since (with no PIDs attached yet,
    # unattributed): allow for their budgets in both tests below
    new = sum(o["vram_mib"] for o in holds or [] if o["id"] not in known["ids"])
    if branch == "unaccounted":
        if not now["sighted"] or holds is None:
            return False, ["this reading is not sighted, or the state cannot be read"]
        U, un, _ = memory_view(now, holds, cfg, procs)
        lines = [f"pid {p} {procs.name(p)} lists {m} MiB, unattributed" for p, m in un]
        return U <= arg + slack + new, [f"unaccounted {U} MiB > {arg} MiB at grant + {slack} "
                                        f"MiB + {new} MiB granted since"] + lines
    target = before["used"] - 0.9 * arg + new
    return now["used"] <= target, [f"{now['used']} MiB used > {round(target)} MiB expected "
                                   f"after the release ({before['used']} before)"]


def verify_reads(d, plan):
    """What one poll of a verification reads, outside the lock: (the /proc view, the state
    or None). The per-PID test needs no state; the others read it (a rename is atomic)."""
    st = None
    if plan[1] != "per-pid":
        try:
            st = load_state(d)  # read-only: a rename is atomic
        except Fail:
            st = None
    return Procs(), st


def verify_release(d, cfg, before, hid, holds, timeout_s):
    """Report-only: poll the reading, outside the lock, until the released hold's memory has
    left the card or timeout_s passes. Nothing is recorded either way: the next reading's U
    counts whatever is still there. (ok, lines, data)."""
    branch, arg = verify_plan(cfg, before, hid, holds)
    if branch == "unverified":
        return True, [f"not verified: {arg}"], {"result": "unverified", "why": arg}
    h = find(holds, "id", hid)
    slack = slack_hold(h["vram_mib"])
    plan = (cfg, branch, arg, slack, {"ids": {o["id"] for o in holds}})
    deadline = HOST.boottime() + timeout_s
    while True:
        now = take_reading(cfg)
        procs, st = verify_reads(d, plan)
        ok, seen = verify_step(plan, before, procs, st, now)
        if ok:
            return True, [f"verified: its memory has left the card ({branch})"], {
                "result": "freed", "branch": branch}
        left = deadline - HOST.boottime()
        if left <= 0:
            break
        HOST.sleep(min(VERIFY_POLL_S, left))
    return False, ([f"NOT FREED after {timeout_s:g} s ({branch}): the release stands and "
                    "nothing is recorded, but the memory is still on the card"] + seen
                   + ["free it at the app level (unload the model, the server's free call, or "
                      "stop the app); the next reading counts whatever is still there"]), {
        "result": "not-freed", "branch": branch, "seen": seen}


def renew_body(ctx, args):
    """renew's locked section: a fresh lease, the overtime warning and the yield code."""
    st, now = ctx.st, ctx.now
    if args.holder is not None:
        kind, hold = entry_by_holder(st, clean(args.holder))
        hold = hold if kind == "hold" else None
    else:
        hold = find(st["holds"], "id", args.id)
    if hold is None:
        raise Fail(12, "your hold is gone: stop starting GPU work under it; it was "
                       "reclaimed or released")
    hold.update(renewed_bt=now["bt"], renewed_wall=now["wall"], stale=False)
    hold["claimed"] = True
    until = host_time(now, now["bt"] + hold["lease_s"])
    lines, data = [f"renewed {hold['id']}; lease until {until}"], {"hold": hold}
    ot = overtime(hold, now)
    if ot is not None:
        data["overtime_min"] = round(ot[0] / 60)
        data["break_threshold_min"] = round(ot[1] / 60)
        lines.append(f"warning: hold {hold['id']} is {round(ot[0] / 60)} min past its "
                     f"expected end; the operator may break it from {round(ot[1] / 60)} "
                     "min over: finish, or move the end with `extend`")
    if backfill_overran(st, hold, now):
        data["backfill_overran"] = hold["backfill_for"]
        lines.append(f"warning: backfill overran: your hold was backfilled ahead of ticket "
                     f"{hold['backfill_for']} to end before it could start, and now delays "
                     "it: finish, or release at your next safe break")
    # the yield signal (protocol.md § Yield): computed now, from the live queue
    head, codes = asked_to_yield(st, ctx.reading, ctx.cfg)
    code = codes.get(hold["id"], 0)
    if code:
        data.update(head=head["id"], head_holder=head["holder"])
        if code == 11 and hold.get("backfill_for") == head["id"]:
            lines.append(f"yield: ticket {head['id']} ({head['holder']}), which your hold "
                         "was backfilled ahead of, could run if you released, and your hold "
                         "is preemptible: release at your next safe break")
        elif code == 11:
            lines.append(f"yield: ticket {head['id']} ({head['holder']}, priority "
                         f"{head['priority']}, --preempt) asks you to yield, and your hold "
                         "is preemptible: release at your next safe break")
        else:
            lines.append(f"yield: ticket {head['id']} ({head['holder']}) waits at the head "
                         "of the queue and could run if you released: release at your "
                         "next safe break if your run allows")
    data["yield"] = code
    return code, lines, data


def cmd_renew(d, cfg, args):
    reading = take_reading(cfg)
    return TRANSPORT.run(d, cfg, reading, lambda ctx: renew_body(ctx, args))[0]


def cancel_body(ctx, args):
    """cancel's locked section: a ticket is cancelled; a hold whose grant was never reported
    to its caller is released (an unclaimed one always; a claimed one only with
    --unreported, the caller's word that it never reported it); a reported hold is refused
    (7: release it). An id that has already ended answers 0 with its outcome."""
    st, oid = ctx.st, args.entry
    t = find(st["tickets"], "id", oid)
    if t is not None:
        st["tickets"].remove(t)
        record_outcome(st, oid, "cancelled", ctx.now)
        ctx.grant()
        return 0, [f"cancelled {oid} ({t['holder']})"], {"ticket": t, "outcome": "cancelled"}
    h = find(st["holds"], "id", oid)
    if h is not None:
        if h["claimed"] and not args.unreported:  # check: cancel-reported
            raise Fail(7, f"the hold was reported: release it with `release --id {oid}`")
        st["holds"].remove(h)
        record_outcome(st, oid, "cancelled", ctx.now)
        ctx.grant()
        return 0, [f"released {oid} ({h['holder']}) before it was used"], {
            "hold": h, "outcome": "cancelled"}
    o = st.get("outcomes", {}).get(oid)
    if o is not None:
        return 0, [f"{oid} has already ended ({o['end']}); nothing to cancel"], {
            "id": oid, "outcome": o["end"], "already_ended": True}
    raise Fail(5, f"no ticket or hold {oid}: it expired, was reclaimed, released or cancelled")


def check_entry_id(v, what):
    """An id named on the command line: g- and 16 hex digits, or 8 for an older script's."""
    if not ENTRY_ID_RE.fullmatch(v):
        raise Fail(2, f"{what} takes an entry id (g- and 16 hex digits, or 8 for an entry an "
                      f"older script made): {clean(v)!r}")
    return v


def cmd_cancel(d, cfg, args):
    check_entry_id(args.entry, "cancel")
    reading = take_reading(cfg)
    return TRANSPORT.run(d, cfg, reading, lambda ctx: cancel_body(ctx, args))[0]


def status_of_id(d, st, seen, oid):
    """status --id for an id no live entry has: its outcome, why it ended, or absent (5).
    Also whether the state file is the one this script wrote last (id_match) and when an
    older writer last wrote it (foreign_bt): a client that lost its answer reads these."""
    info = seen[0]
    o = st.get("outcomes", {}).get(oid)
    why = ended_why(st, oid)
    data = {"dir": d, "instance": st.get("instance"), "id": oid, "entry": None,
            "outcome": o, "ended": why, "absent": o is None and why is None,
            "id_match": (info.st_ino, info.st_mtime_ns)
            == (st.get("written_ino"), st.get("written_mtime_ns")),
            "foreign_bt": st.get("foreign_bt")}
    if data["absent"]:
        raise Fail(5, f"absent: no ticket, hold or recorded outcome {oid}", data)
    line = f"{oid} ended {o['end'] if o else 'cancelled'}" + (f": {why}" if why else "")
    return 0, head_lines(d, st) + [line], data


def cmd_status(d, cfg, args):
    if args.id:
        check_entry_id(args.id, "status --id")
    seen = []
    st = load_state(d, seen)  # read-only: a rename is atomic, so no lock is needed
    if args.id and not any(x["id"] == args.id for x in st["holds"] + st["tickets"]):
        return status_of_id(d, st, seen, args.id)
    reading = take_reading(cfg)
    now = clock()
    probe = copy.deepcopy(st)
    ev = sweep(probe, reading, cfg, now, boot_id())
    U = memory_view(reading, probe["holds"], cfg)[0] if reading["ok"] else 0
    use = hold_use(reading, probe["holds"], cfg)
    charges = {h["id"]: charge(h, use, reading["sighted"]) for h in st["holds"]}
    holds, tickets = st["holds"], st["tickets"]
    if args.id:
        holds = [h for h in holds if h["id"] == args.id]
        tickets = [t for t in tickets if t["id"] == args.id]
    shown = dict(st, holds=holds, tickets=tickets)
    procs, pid_view = Procs(), {}

    # the yield view, from the swept copy: who is asked to yield, for how long, and a head
    # no yield can serve
    head, codes = asked_to_yield(probe, reading, cfg)
    swept = {h["id"]: h for h in probe["holds"]}
    flags = {}
    for h in st["holds"]:
        f = []
        if h.get("preemptible"):
            f.append("preemptible")
        if h.get("cost_note"):
            f.append(f"cost note: {h['cost_note']}")
        if h.get("backfill_for"):
            f.append(f"backfilled ahead of {h['backfill_for']}"
                     + (f" to end by {host_time(now, h['backfill_by_bt'])}"
                        if _is(h.get("backfill_by_bt"), NUM) else ""))
        if backfill_overran(probe, swept.get(h["id"], h), now):
            f.append(f"backfill overran: delays {h['backfill_for']}")
        if codes.get(h["id"]):
            f.append(f"asked to yield (renew exits {codes[h['id']]}) for ticket {head['id']}")
        ignored = preempt_ignored(swept.get(h["id"], {}), now, cfg)
        if ignored:
            f.append(ignored)
        flags[h["id"]] = f
    unserved = unservable(probe, reading, cfg, head)

    def under(h):
        pid_view[h["id"]] = views = pid_views(d, h, procs)
        return [v["line"] for v in views]
    raising = [t for t in queue_order(st["tickets"]) if t.get("after") or t.get("after_ok")]
    fmt = [f"format 3: raised by ticket {raising[0]['id']} ({raising[0]['holder']}), which "
           "carries dependencies" + (f" (and {len(raising) - 1} more)" if raising[1:] else "")
           + "; older gpu-sharing scripts are refused (exit 9) while any queued ticket "
           "carries dependencies, met or not"] if raising else []
    lines = head_lines(d, st) + fmt + [reading_line(reading, U)] + queue_lines(
        shown, now, under=under, behind=st, charges=charges, gate=st["holds"], flags=flags,
        notes={head["id"]: [unserved]} if unserved else None)
    for kind, i, holder, why in ev:
        if kind not in ("granted", "backfill-overran"):  # an overrun is the hold's own flag
            lines.append(f"next command would mark {i} ({holder}) {kind}: {why}")
    if reading["measured"] and reading["ok"] and not reading["sighted"]:
        lines.append("note: a blind reading counts loaded holds' memory as unaccounted, so "
                     "nothing shared is granted beside a loaded holder")
    data = {"dir": d, "instance": st.get("instance"), "reading": reading, "unaccounted_mib": U,
            "holds": [dict(h, charge_mib=charges[h["id"]]) for h in holds],
            "queue": queue_order(tickets), "pids": pid_view,
            "format": 3 if raising else 2, "format_raised_by": [t["id"] for t in raising],
            "behind": {t["id"]: behind_count(placed(st, t), t) for t in tickets},
            "behind_holds": {t["id"]: gate_count(st["holds"], t) for t in tickets},
            "yield": codes, "unservable": unserved,
            "preemption_ignored": [h["id"] for h in probe["holds"]
                                   if preempt_ignored(h, now, cfg)],
            "backfill_overran": {h["id"]: h["backfill_for"] for h in probe["holds"]
                                 if backfill_overran(probe, h, now)},
            "pending": [{"kind": k, "id": i, "holder": h, "why": w} for k, i, h, w in ev]}
    if args.id:
        info = seen[0]
        data.update(id=args.id, entry=(holds + tickets)[0], outcome=None, ended=None,
                    absent=False, id_match=(info.st_ino, info.st_mtime_ns)
                    == (st.get("written_ino"), st.get("written_mtime_ns")),
                    foreign_bt=st.get("foreign_bt"))
    return 0, lines, data


def cmd_config(d, cfg, args, origin, ignored):
    lines = [f"{k} = {json.dumps(cfg[k])} ({origin[k]})" for k in DEFAULTS]
    if ignored:
        lines.append("ignored keys in config.json: " + ", ".join(sorted(ignored)))
    return 0, lines, {"config": {k: cfg[k] for k in DEFAULTS}, "origin": origin,
                      "ignored": ignored}


# ---------------------------------------------------------------- inspect

NOT_A_GRANT = ("inspect is information, never a grant: start GPU work only under a grant "
               "(exit 0 from request, wait or acquire, or inside run)")


def read_pid_file(path):
    """(PID, None) from a probe's pid_file, or (None, why). A regular file only, opened
    without blocking and never through a symlink at its own name, below folders only this
    user or root can write (tree_problem, on the folder the kernel opened it in, and
    links_problem on the way there), its first 64 bytes read."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError as e:
        return None, (f"pid_file cannot be read ({e.strerror}"
                      + ("; a symlink is refused)" if e.errno == errno.ELOOP else ")"))
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            return None, "pid_file is not a regular file"
        if info.st_uid not in (os.getuid(), 0) or info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            return None, ("pid_file belongs to another user, or others can write it: it "
                          "vouches for nothing")
        real = fd_path(fd, path)
        spots, end, bad = link_spots(path)
        if not bad and end != real:
            bad = (f"{path} resolved to {end} when walked, but {real} was opened: a link on "
                   "the way changed")
        bad = bad or tree_problem(real, "pid_file") or links_problem(spots, real)
        if bad:
            return None, f"{bad}: the pid_file vouches for nothing"
        raw = os.read(fd, 64)
    except OSError as e:
        return None, f"pid_file cannot be read ({e.strerror})"
    finally:
        os.close(fd)
    try:
        pid = int(raw.split()[0])
    except (ValueError, IndexError):
        return None, "pid_file holds no PID"
    if not 1 < pid <= PID_MAX:
        return None, "pid_file holds no usable PID"
    began = started_wall(pid)
    if began is None:
        return None, f"the process {pid} in pid_file is not running, or its start is unknown"
    if info.st_mtime < began - 1:  # btime has whole-second granularity
        return None, (f"pid_file is older than the process {pid} it names: a stale file, "
                      "so it vouches for nothing")
    return pid, None


def started_wall(pid):
    """When a process started, in wall-clock seconds (the boot time from /proc/stat plus its
    start ticks), or None when that cannot be read."""
    ticks = start_ticks(pid)
    if ticks is None:
        return None
    try:
        with open(os.path.join(HOST.proc, "stat")) as f:
            btime = next(int(ln.split()[1]) for ln in f if ln.startswith("btime "))
        return btime + ticks / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError, StopIteration):
        return None


def run_probes(cfg):
    """Each probe's result: idle (exit 0), busy (exit 1), or unknown (anything else, a
    timeout, a failed start). Runs with no lock open."""
    out, end = [], time.monotonic() + PROBES_BUDGET_S
    for p in cfg["probes"]:
        left = end - time.monotonic()
        unchecked = []
        real, refused = trusted_exec(p["cmd"][0], notes=unchecked)
        if refused:
            rc, raw, why = None, b"", f"refused, not run: {refused}"
        elif left <= 0:
            rc, raw, why = None, b"", f"not run: the {PROBES_BUDGET_S} s for all probes is spent"
        else:  # the checked real file runs, never cmd[0] looked up again
            rc, raw, why = HOST.probe(list(p["cmd"]), min(p.get("timeout_s", PROBE_TIMEOUT_S),
                                                          left), executable=real)
        result = {0: "idle", 1: "busy"}.get(rc, "unknown") if why is None else "unknown"
        text = raw.decode("utf-8", "replace").splitlines()
        line = clean(text[0]) if text else ""
        pid, pid_why = read_pid_file(p["pid_file"]) if p.get("pid_file") else (None, None)
        out.append({"name": clean(p["name"]), "result": result, "line": line,
                    "why": why or (None if result != "unknown" else f"exit {rc}"),
                    "pid": pid, "pid_why": pid_why, "notes": unchecked})
    return out


def judge(reading, cfg, apps, probes):
    """(verdict, evidence lines): idle, idle-resident, busy or unknown, from memory and the
    probes only (how busy the cores read is never evidence). apps: dicts with pid, argv0,
    mib and the PIDs of its ancestry (chain, for resident apps on sighted readings)."""
    if not reading["measured"]:
        return "unknown", ["measure is false in the host config: there is no reading"]
    if not reading["ok"]:
        return "unknown", [reading["error"]]
    floor, slack, used = cfg["idle_floor_mib"], slack_card(reading["total"]), reading["used"]
    idle, _ = idle_card(reading, cfg)  # the same test a clean slot is granted on
    busy = [f"probe {p['name']} reports busy" for p in probes if p["result"] == "busy"]
    if not reading["sighted"]:
        if busy:
            return "busy", busy
        if idle:
            return "idle", [f"{used} MiB used, within the idle floor {floor} + slack {slack} "
                            "MiB: memory only; processes not visible"]
        return "busy", [f"{used} MiB used, above the idle floor {floor} + slack {slack} MiB: "
                        "memory in use; owner not visible"]
    if busy:
        return "busy", busy
    resident = [a for a in apps if a["mib"] > APP_MIN_MIB]
    if idle:
        return "idle", [f"{used} MiB used, within the idle floor {floor} + slack {slack} MiB; "
                        f"no listed app above {APP_MIN_MIB} MiB"]
    uncovered, unsure, covered = [], [], []
    for a in resident:
        cov = [p for p in probes if p["pid"] is not None and p["pid"] in a["chain"]]
        idle = [p for p in cov if p["result"] == "idle"]
        if idle:
            covered.append(f"app pid {a['pid']} {a['argv0']} {a['mib']} MiB: probe "
                           f"{idle[0]['name']} reports idle")
        elif cov:
            unsure.append(f"app pid {a['pid']} {a['argv0']} {a['mib']} MiB: probe "
                          f"{cov[0]['name']} {cov[0]['why'] or 'failed'}; never counted idle")
        else:
            uncovered.append(f"app pid {a['pid']} {a['argv0']} {a['mib']} MiB, no idle probe "
                             "covers it")
    if uncovered:
        return "busy", uncovered
    if unsure:
        return "unknown", unsure
    rest = used - floor - sum(a["mib"] for a in resident)
    if not resident or rest > slack:
        return "busy", [f"{max(0, rest)} MiB above the idle floor is not on an app an idle "
                        f"probe covers (slack {slack} MiB)"]
    return "idle-resident", covered + [f"{max(0, rest)} MiB else above the idle floor, within "
                                       f"slack {slack} MiB"]


def blind_reason(reading, cfg):
    if own_pidns() != INIT_PIDNS:
        return "not in the host's initial PID namespace"
    if reading["apps"] is None:
        return "the apps list is not readable"
    return "the apps listed cover less than used - idle_floor - slack_card"


def inspect_sources(d):
    """(config or None, state or None, view lines, notes): read only, never created."""
    view, notes, cfg, st = [], [], None, None
    if not os.path.isdir(d):
        view.append(f"no protocol state at {d}: attribution to holds unavailable")
        cfg = dict(DEFAULTS)
        return cfg, st, view, notes
    bad = dir_problem(d)
    if bad:
        view.append(f"{bad}: nothing read from it")
        return None, None, view, [bad]
    try:
        cfg = load_config(d)[0]
    except Fail as e:
        notes.append(e.msg)
    if os.path.exists(os.path.join(d, STATE)):
        try:
            st = load_state(d)  # no lock: a rename is atomic
            view.append(f"state dir {d} (instance {st.get('instance', '?')})")
        except Fail as e:
            view.append(f"state dir {d}: {e.msg}; attribution to holds unavailable")
    else:
        view.append(f"no protocol state at {d}: attribution to holds unavailable")
    return cfg, st, view, notes


def cmd_inspect(args):
    """What is on the card, whose it is, and whether it is idle. Read-only: no lock, no
    write, nothing created; exit 0 whatever the verdict."""
    try:
        return _inspect(args)
    except (Fail, OSError) as e:
        msg = e.msg if isinstance(e, Fail) else str(e)
        return 0, [msg, "verdict: unknown", "  " + msg, NOT_A_GRANT], {
            "verdict": "unknown", "evidence": [msg]}


def _inspect(args):
    d = resolve_dir(args.dir)
    cfg, st, lines, notes = inspect_sources(d)
    data = {"dir": d, "instance": (st or {}).get("instance"), "notes": notes}
    if cfg is None:
        lines += notes + ["verdict: unknown"] + ["  " + n for n in notes] + [NOT_A_GRANT]
        return 0, lines, dict(data, verdict="unknown", evidence=notes)
    reading = take_reading(cfg)
    holds = (st or {}).get("holds", [])
    floor = cfg["idle_floor_mib"]
    if not reading["measured"]:
        mode = "unmeasured"
    elif not reading["ok"]:
        mode = "failed"
    else:
        mode = "sighted" if reading["sighted"] else "blind"
    why_blind = blind_reason(reading, cfg) if mode == "blind" else None
    lines.append(f"reading: {mode}" + (f" ({why_blind})" if why_blind else "")
                 + (f", {reading['used']} of {reading['total']} MiB used, idle floor {floor} "
                    "MiB" if reading["ok"] and reading["measured"] else
                    (f": {reading['error']}" if mode == "failed" else "")))
    apps = []
    if reading["ok"] and reading["measured"] and reading["apps"] is not None:
        keys = attribution_keys(holds, Procs()) if mode == "sighted" else {}
        by_id, here = {h["id"]: h for h in holds}, own_pidns() == INIT_PIDNS
        for pid, mib in reading["apps"]:
            # listed PIDs are the host's: a name is read only in the host's PID namespace
            a = {"pid": pid, "mib": mib, "argv0": app_name(pid) if here else "?", "hold": None,
                 "chain": ([p for p, _ in ancestry(pid)]
                           if mode == "sighted" and mib > APP_MIN_MIB else [])}
            hid = attributed(pid, keys) if mode == "sighted" else None
            if hid is not None:
                h = by_id[hid]
                a.update(hold=hid, holder=h["holder"], purpose=h["purpose"])
            apps.append(a)
        lines.append(f"loaded: {len(apps)} listed app{'' if len(apps) == 1 else 's'}")
        for a in apps[:APPS_SHOWN_MAX]:
            owner = (f"hold {a['hold']} ({a['holder']}, {a['purpose']})" if a["hold"] else
                     "unattributed" if mode == "sighted" else "owner not visible (blind)")
            lines.append(f"  pid {a['pid']} {a['argv0']} {a['mib']} MiB: {owner}")
        if len(apps) > APPS_SHOWN_MAX:
            lines.append(f"  ... and {len(apps) - APPS_SHOWN_MAX} more (--json lists every one)")
    unlisted = None
    if reading["ok"] and reading["measured"]:
        unlisted = max(0, reading["used"] - floor - sum(a["mib"] for a in apps))
        if unlisted:
            lines.append(f"unlisted: {unlisted} MiB in use above the idle floor that no listed "
                         "app shows")
    if mode == "blind":
        lines.append("not visible from here: apps on this card cannot be seen; memory in use "
                     "cannot be assigned to a process or a hold; run inspect in the GPU host's "
                     "PID namespace (on the host itself) to see them")
    procs = Procs()
    for h in holds:
        lines.append(hold_line(h, clock()))
        lines += ["  " + v["line"] for v in pid_views(d, h, procs)]
    for pos, t in enumerate(queue_order((st or {}).get("tickets", [])), 1):
        lines.append(ticket_line(t, pos, clock()))
    if holds:
        lines.append("note: a granted hold may load at any time, whatever the card shows now")
    probes, skipped = [], None
    if cfg["probes"]:
        skipped = "--no-probe" if args.no_probe else None
        if skipped:
            lines.append(f"probes skipped: {skipped}")
        else:
            probes = run_probes(cfg)  # no lock is open: inspect takes none
    for p in probes:
        lines.append(f"probe {p['name']}: {p['result']}"
                     + (f" ({p['why']})" if p["why"] else "")
                     + (f": {p['line']}" if p["line"] else "")
                     + ("" if p["pid"] is not None else
                        f"; covers no app ({p['pid_why'] or 'no pid_file'})")
                     + "".join(f"; note: {n}" for n in p["notes"]))
    lines += [f"reading note: {n}" for n in reading.get("notes") or []]
    verdict, evidence = judge(reading, cfg, apps, probes)
    lines += notes + [f"verdict: {verdict}"] + ["  " + e for e in evidence] + [NOT_A_GRANT]
    return 0, lines, dict(data, reading={k: reading.get(k) for k in ("used", "total", "ok", "error",
                                                                     "notes")},
                          mode=mode, blind_reason=why_blind, idle_floor_mib=floor,
                          apps=apps, unlisted_mib=unlisted,
                          holds=holds, queue=queue_order((st or {}).get("tickets", [])),
                          probes=probes, probes_skipped=skipped, verdict=verdict,
                          evidence=evidence)


# ---------------------------------------------------------------- processes

def check_pids(pids):
    if not pids or len(pids) > MAX_PIDS:
        raise Fail(2, f"--pid takes 1 to {MAX_PIDS} PIDs")
    for p in pids:
        bounded("--pid", p, 1, PID_MAX)
    return list(dict.fromkeys(pids))


def hold_for(st, args):
    """The hold named by --id or --holder; exit 5 when there is none."""
    if getattr(args, "holder", None) is not None:
        kind, h = entry_by_holder(st, clean(args.holder))
        if kind != "hold":
            raise Fail(5, f"{clean(args.holder)} holds nothing now: it expired, was "
                          "reclaimed, released or broken, or is still queued")
        return h
    h = find(st["holds"], "id", args.id)
    if h is None:
        raise Fail(5, f"no hold {args.id}: it expired, was reclaimed, released or broken; "
                      "do not start or keep GPU work under it")
    return h


def touch(h, now):
    """The holder acted on its hold: a fresh lease, claimed, not stale."""
    h.update(renewed_bt=now["bt"], renewed_wall=now["wall"], claimed=True, stale=False)


def ident(rec):
    return rec.get("pidns"), rec["pid"], rec["start_ticks"]


def attach_records(st, h, recs, now):
    new = {ident(r) for r in recs}
    for o in st["holds"]:
        if o is not h and any(ident(r) in new for r in o["pids"]):
            raise Fail(7, f"a PID given is already attached to hold {o['id']} ({o['holder']}): "
                          "a process belongs to one hold")
    have = {ident(r) for r in h["pids"]}
    add = [r for r in recs if ident(r) not in have]
    if len(h["pids"]) + len(add) > MAX_PIDS:
        raise Fail(7, f"a hold carries at most {MAX_PIDS} PIDs: attach the job's own "
                      "long-lived process; its children count by ancestry")
    h["pids"] += add
    touch(h, now)
    return add


def detach_records(h, pids, now):
    own = own_pidns()
    gone = [r for r in h["pids"] if r["pid"] in pids and r.get("pidns") in (None, own)]
    h["pids"] = [r for r in h["pids"] if r not in gone]
    touch(h, now)
    return sorted({r["pid"] for r in gone})


def attach_body(ctx, args):
    """attach's locked section: args.records are the PID records validation made (outside
    the lock, from /proc)."""
    h = hold_for(ctx.st, args)
    add = attach_records(ctx.st, h, args.records, ctx.now)
    return 0, [f"attached {', '.join(str(r['pid']) for r in add) or 'nothing new'} to "
               f"{h['id']} ({h['holder']})"], {"hold": h}


def cmd_attach(d, cfg, args):
    args.records = [pid_record(p) for p in check_pids(args.pid)]
    reading = take_reading(cfg)
    return TRANSPORT.run(d, cfg, reading, lambda ctx: attach_body(ctx, args))[0]


def detach_body(ctx, args):
    pids = set(args.pid)
    if args.holder is not None and entry_by_holder(ctx.st, clean(args.holder))[0] != "hold":
        return 0, [f"no hold for {clean(args.holder)}; nothing to detach"], {}
    h = hold_for(ctx.st, args)
    done = detach_records(h, pids, ctx.now)
    lines = [f"detached {', '.join(map(str, done)) or 'nothing'} from {h['id']} "
             f"({h['holder']})"]
    missing = sorted(pids - set(done))
    if missing:
        lines.append(f"not attached here: {', '.join(map(str, missing))}")
    if not h["pids"]:
        lines.append("no PIDs left: renew within each lease, or release")
    return 0, lines, {"hold": h, "detached": done, "not_attached": missing}


def cmd_detach(d, cfg, args):
    args.pid = check_pids(args.pid)
    reading = take_reading(cfg)
    return TRANSPORT.run(d, cfg, reading, lambda ctx: detach_body(ctx, args))[0]


def extend_body(ctx, args):
    h, now = hold_for(ctx.st, args), ctx.now
    h["est_min"] = (now["bt"] - h["granted_bt"]) / 60 + args.est_min
    touch(h, now)
    return 0, [f"extended {h['id']}: expected end "
               f"{host_time(now, now['bt'] + args.est_min * 60)}"], {"hold": h}


def cmd_extend(d, cfg, args):
    bounded("--est-min", args.est_min, 0, WEEK_MIN, lo_open=True)
    reading = take_reading(cfg)
    return TRANSPORT.run(d, cfg, reading, lambda ctx: extend_body(ctx, args))[0]


def log_path(d, rec):
    name = rec.get("log")
    if not name or os.path.basename(name) != name or not name.endswith(".log"):
        return None
    return os.path.join(d, RUNS, name)


def runs_fd(d, create=False):
    """The run logs folder's descriptor, opened (made 0700 when create) relative to the
    state dir's descriptor, never through a symlink, and refused unless it is this
    user's and writable by no one else (sub_dir). Raises Fail(7)."""
    return sub_dir(dir_fd(d), RUNS, f"the run logs folder {os.path.join(d, RUNS)}", create)


def exit_line(d, name):
    """The last EXIT line of run log name, or None (still running, or killed by SIGKILL)."""
    try:
        runs = runs_fd(d)  # a runs/ that is a symlink, not a folder, or not private: unread
    except Fail:
        return None
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
                     dir_fd=runs)
    except OSError:
        return None
    finally:
        os.close(runs)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            return None  # a FIFO or device planted at the path is never read
        os.lseek(fd, max(0, info.st_size - 4096), os.SEEK_SET)
        tail = os.read(fd, 4096).decode("utf-8", "replace")
    except OSError:
        return None
    finally:
        os.close(fd)
    lines = [ln for ln in tail.splitlines() if ln.startswith("EXIT ")]
    return clean(lines[-1]) if lines else None


def pid_views(d, h, procs, logs=True):
    """One view per recorded PID. logs=False reads no run log: under the lock, nothing
    but the state is opened."""
    out = []
    for rec in h["pids"]:
        alive, at = procs.state(rec)
        v = {"pid": rec["pid"], "argv0": rec.get("argv0"), "state": alive,
             "role": rec.get("role")}
        line = f"pid {rec['pid']} {rec.get('argv0') or '?'}"
        if rec.get("role"):
            line += f" ({rec['role']})"
        if alive == "alive":
            v["host_pid"] = at
            line += ": alive" + (f" at PID {at} here" if at != rec["pid"] else "")
        elif alive == "dead":
            line += ": dead"
        else:
            v["why"] = at
            line += f": unknown, {at}: the operator decides (references/recovery.md)"
        path = log_path(d, rec) if logs else None
        if path:
            v["log"], v["exit_line"] = path, exit_line(d, rec["log"])
            line += f"; log {path}" + (f", {v['exit_line']}" if v["exit_line"] else "")
        v["line"] = line
        out.append(v)
    return out


def approved(args, what):
    if not args.operator_approved:
        raise Fail(7, f"{what} is the operator's decision: pass --operator-approved only after "
                      "the operator said yes to this one in this conversation")


def cmd_break(d, cfg, args):
    approved(args, "a break")
    reason = clean(args.reason).strip()
    if not reason:
        raise Fail(2, "--reason must say why")
    reading = take_reading(cfg)

    def body(ctx):
        h = hold_for(ctx.st, args)
        live = [v for v in pid_views(d, h, Procs(), logs=False) if v["state"] != "dead"]
        if live:
            raise Fail(7, "\n".join(
                [f"refused: {h['id']} ({h['holder']}) has a recorded PID that is alive or "
                 "not provably dead; a break never ends a running job"]
                + ["  " + v["line"] for v in live]
                + [f"next: ask {h['holder']}'s session to stop its job; then its own stop path "
                   "(its unit, its app-level stop); `kill` only on the operator's word "
                   "(references/recovery.md)"]), {"pids": live})
        ctx.st["holds"].remove(h)
        record_outcome(ctx.st, h["id"], "broken", ctx.now)
        ctx.grant()
        return 0, [f"broken {h['id']} ({h['holder']}): {reason}"], {"hold": h, "reason": reason}
    return transact(d, cfg, reading, body)[0]


def cmd_kill(d, cfg, args):
    approved(args, "a kill")
    bounded("--pid", args.pid, 1, PID_MAX)
    wait_s = bounded("--wait", KILL_WAIT_MAX_S if args.wait is None else args.wait, 0,
                     KILL_WAIT_MAX_S)
    sig = SIGNALS_BY_NAME[args.signal]
    st = load_state(d)  # read-only: kill changes no state, and never signals under the lock
    if st.get("boot_id") != boot_id():
        raise Fail(7, "the state was written before the host's last boot: every PID it "
                      "records died with that boot, and a PID now may be another process; "
                      "nothing signalled")
    h = hold_for(st, args)
    recs = [r for r in h["pids"] if r["pid"] == args.pid]
    if len(recs) != 1:
        raise Fail(7, f"PID {args.pid} is {'not recorded' if not recs else 'recorded twice'} "
                      f"on {h['id']}: kill signals only one recorded PID, never a group or a "
                      "pattern")
    rec = recs[0]
    alive, at = Procs().state(rec)
    if alive == "dead":
        raise Fail(7, f"PID {args.pid} ({rec.get('argv0')}) is not running: nothing signalled")
    if alive == "unknown":
        raise Fail(7, f"PID {args.pid} cannot be checked here ({at}): nothing signalled; run "
                      "kill on the GPU host, in its own PID namespace")
    gone = signal_checked(rec, at, sig, wait_s)
    what = f"{args.signal} sent to PID {args.pid} ({rec.get('argv0')}" + (
        f", PID {at} here)" if at != args.pid else ")")
    if gone:
        return 0, [what + ": gone"], {"hold": h["id"], "pid": args.pid, "gone": True}
    return 0, [what + f": STILL RUNNING after {wait_s:g} s; kill never escalates by itself: "
                      "ask the operator before --signal KILL"], {
        "hold": h["id"], "pid": args.pid, "gone": False}


def signal_checked(rec, pid, sig, wait_s):
    """Open a pidfd on pid first, then check it is the recorded process (start time, command
    line digest, PID namespace), then signal through the pidfd: a PID reused after the
    check is never hit. True when it is gone within wait_s."""
    if not (hasattr(os, "pidfd_open") and hasattr(signal, "pidfd_send_signal")):
        raise Fail(7, "this host has no pidfd (Linux 5.3 or later): kill refuses")
    try:
        fd = os.pidfd_open(pid)
    except OSError as e:
        raise Fail(7, f"PID {pid} cannot be opened ({e.strerror}): nothing signalled")
    try:
        if live_start(pid) != rec["start_ticks"]:
            raise Fail(7, f"PID {pid}'s start time differs from the record: another process "
                          "now; nothing signalled")
        if not rec.get("argv_sha256") or argv_digest(pid) != rec["argv_sha256"]:
            raise Fail(7, f"PID {pid}'s command line differs from the record: nothing signalled")
        try:
            ns = os.readlink(os.path.join(HOST.proc, str(pid), "ns", "pid"))
        except OSError:
            raise Fail(7, f"PID {pid}'s PID namespace cannot be read: nothing signalled")
        if not rec.get("target_ns") or ns != rec["target_ns"]:
            raise Fail(7, f"PID {pid}'s PID namespace differs from the record: nothing "
                          "signalled")
        try:
            signal.pidfd_send_signal(fd, sig)
        except ProcessLookupError:
            return True
        except OSError as e:
            raise Fail(7, f"the signal was refused ({e.strerror})")
        p = select.poll()
        p.register(fd, select.POLLIN)
        return bool(p.poll(int(wait_s * 1000)))
    finally:
        os.close(fd)


# ---------------------------------------------------------------- run

RUN_REQUIRED = ("holder", "purpose", "mode", "vram", "est_min", "timeout")
RUN_ACQUIRE = RUN_REQUIRED + ("job", "lease", "max_wait", "ttl", "poll", "after", "after_ok",
                              "cost_note", "entry_id")  # check: run-id-entry-id


def cmd_run(d, cfg, args):
    cmd = list(args.command)
    if cmd[:1] == ["--"]:
        cmd = cmd[1:]
    if not cmd:
        raise Fail(2, "run needs the command after --")
    if args.id is not None:
        extra = [k for k in RUN_ACQUIRE if getattr(args, k) is not None]
        if extra or args.priority or args.clean or args.preempt or args.preemptible:
            raise Fail(2, "run --id uses a hold you have: no request options with it")
    else:
        missing = [k for k in RUN_REQUIRED if getattr(args, k) is None]
        if missing:
            raise Fail(2, "run needs --id H, or the request options: missing "
                          + ", ".join("--" + k.replace("_", "-") for k in missing))
        check_wait(args.timeout, poll_of(args, cfg))
    env = None
    if args.tag is not None:  # made before any hold is taken, so a refusal leaves none
        env = dict(os.environ, GPU_SHARING_OUT=make_out(d, check_tag(args.tag)))
    with signal_flags():
        if args.id is not None:
            reading = take_reading(cfg)

            def body(ctx):
                h = hold_for(ctx.st, args)
                touch(h, ctx.now)
                return h["id"]
            hid, acquired = transact(d, cfg, reading, body)[0], False
        else:
            code, lines, data = _acquire(d, cfg, args)
            if code != 0:
                return code, lines, data
            hid, acquired = data["hold"]["id"], True
            if not args.json:  # the cost notes of the holds this one runs beside
                for o in data.get("beside") or []:
                    print(f"beside {o['holder']}: {o['cost_note']}", file=sys.stderr, flush=True)
        if _SIGNALS:
            if acquired:
                return on_signal(d, cfg, hid, ours=True)
            return 128 + _SIGNALS[0], [f"signal {_SIGNALS[0]}: nothing started"], {}
        if args.detach:
            return detach(d, cfg, hid, acquired, cmd, env)
        return supervise(d, cfg, hid, acquired, cmd, env=env)


def run_log(d, hid):
    name = f"{hid}.{os.getpid()}.log"
    return name, os.path.join(d, RUNS, name)


def end_hold(d, cfg, hid, acquired, pids, rc):
    """run's end: release the hold it acquired, its outcome ok when the command exited 0 and
    failed otherwise (a signal included), or detach its PIDs from one it was given."""
    reading = take_reading(cfg)

    def body(ctx):
        h = find(ctx.st["holds"], "id", hid)
        if h is None:
            return f"hold {hid} was already gone"
        if acquired:
            ctx.st["holds"].remove(h)
            end = "ok" if rc == 0 else "failed"
            record_outcome(ctx.st, hid, end, ctx.now)
            ctx.grant()
            return f"released {hid}, outcome {end}"
        detach_records(h, set(pids), ctx.now)
        return f"detached {', '.join(map(str, pids))} from {hid}; the hold stays yours"
    try:
        return transact(d, cfg, reading, body)[0]
    except Fail as e:
        return f"ending {hid} failed: {e.msg}"


def supervise(d, cfg, hid, acquired, cmd, report=None, env=None):
    """Run cmd under hold hid: spawn (never under the lock), then attach this process and
    the job, wait, and on any exit release (or detach) and write the EXIT line."""
    rc, notes, child, attached, path, name = None, [], None, [], None, None
    try:
        try:
            name, path = run_log(d, hid)
            log = open_log(d, name)
        except (OSError, Fail) as e:
            rc = 70
            notes.append(f"the run log could not be made ({e}); nothing started")
            log = None
        if log is not None:
            with log:
                log.write(f"START {hid} wrapper {os.getpid()}\n".encode())
                log.flush()
                fork_guard()
                try:
                    child = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log,
                                             stderr=subprocess.STDOUT, start_new_session=True,
                                             env=env)
                except (OSError, ValueError) as e:
                    rc = 127
                    notes.append(f"the command could not start: {e}")
        if child is not None:
            old = signal.pthread_sigmask(signal.SIG_BLOCK, MASKED)
            _CHILD.append(child.pid)
            for s in _SIGNALS:  # arrived before the job had a group to forward to
                with contextlib.suppress(OSError):
                    os.killpg(child.pid, s)
            signal.pthread_sigmask(signal.SIG_SETMASK, old)
            try:
                recs = [pid_record(os.getpid(), "wrapper", name)]
                with contextlib.suppress(Fail):  # a job that already ended needs no record
                    recs.append(pid_record(child.pid, "job"))
                reading = take_reading(cfg)

                def body(ctx):
                    h = find(ctx.st["holds"], "id", hid)
                    if h is None:
                        raise Fail(5, f"hold {hid} is gone; the job is stopped")
                    attach_records(ctx.st, h, recs, ctx.now)
                transact(d, cfg, reading, body)
                attached = [r["pid"] for r in recs]
            except Fail as e:
                notes.append(f"attach failed, so the job was stopped: {e.msg}")
                with contextlib.suppress(OSError):
                    os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    with contextlib.suppress(OSError):
                        os.killpg(child.pid, signal.SIGKILL)
            if report is not None:
                send_report(report, {"wrapper": os.getpid(), "job": child.pid, "log": path,
                                     "attached": bool(attached), "notes": notes})
                report = None
            rc = child.wait()
            rc = 128 - rc if rc < 0 else rc
    finally:
        del _CHILD[:]
        if report is not None:
            send_report(report, {"wrapper": os.getpid(), "job": None, "log": path,
                                 "attached": False, "notes": notes or ["did not start"]})
        if rc is None:
            rc = 70  # the wrapper itself failed
        notes.append(end_hold(d, cfg, hid, acquired, attached or [os.getpid()], rc))
        with contextlib.suppress(OSError, TypeError, Fail):
            with open_log(d, name) as log:
                log.write(f"EXIT {rc}\n".encode())
    lines = [f"ran under {hid}: EXIT {rc}; log {path}"] + notes
    data = {"hold": hid, "ran": child is not None, "child_exit": rc, "log": path,
            "notes": notes}
    if env is not None:
        lines.append(f"outputs in {env['GPU_SHARING_OUT']}")
        data["out"] = env["GPU_SHARING_OUT"]
    return rc, lines, data


def open_log(d, name):
    """Append to run log name, opened relative to the run logs folder's descriptor
    (runs_fd), never through a symlink and only to a regular file: a FIFO or device
    planted at the path is refused at once instead of blocking the wrapper."""
    runs = runs_fd(d, create=True)
    try:
        fd = os.open(name, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
                     | os.O_CLOEXEC, 0o600, dir_fd=runs)
    finally:
        os.close(runs)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError(f"run log {name} is not a regular file")
        fcntl.fcntl(fd, fcntl.F_SETFL, fcntl.fcntl(fd, fcntl.F_GETFL) & ~os.O_NONBLOCK)
    except BaseException:
        os.close(fd)
        raise
    return os.fdopen(fd, "ab")


def send_report(fd, data):
    with contextlib.suppress(OSError):
        os.write(fd, (json.dumps(data) + "\n").encode())
        os.close(fd)


def detach(d, cfg, hid, acquired, cmd, env=None):
    """Double-fork a wrapper that outlives the caller's session, then wait (bounded) for its
    report that the job started and is attached. Never forks under the lock."""
    sys.stdout.flush()
    sys.stderr.flush()
    r, w = os.pipe()
    fork_guard()
    pid = os.fork()
    if pid == 0:
        detached_wrapper(d, cfg, hid, acquired, cmd, r, w, env)
    os.close(w)
    os.waitpid(pid, 0)
    buf = b""
    with contextlib.suppress(OSError):
        end = time.monotonic() + REPORT_WAIT_S
        while b"\n" not in buf and time.monotonic() < end:
            ready, _, _ = select.select([r], [], [], max(0.0, end - time.monotonic()))
            if not ready:
                break
            chunk = os.read(r, 65536)
            if not chunk:
                break
            buf += chunk
    os.close(r)
    try:
        rep = json.loads(buf.decode("utf-8", "replace").splitlines()[0])
    except (ValueError, IndexError):
        raise Fail(8, f"the detached run under {hid} did not report within {REPORT_WAIT_S} s; "
                      f"read `status --id {hid}` and the runs/ log before starting anything")
    if not rep.get("attached"):
        return 8, [f"the detached run under {hid} did not start: "
                   + "; ".join(rep.get("notes") or [])], dict(rep, hold=hid)
    after = ("the hold is released when the job ends" if acquired
             else "the hold stays yours when the job ends")
    lines = [f"DETACHED {hid}: wrapper PID {rep['wrapper']}, job PID {rep['job']}, log "
             f"{rep['log']}; {after} (an EXIT line in the log)"]
    data = dict(rep, hold=hid)
    if env is not None:
        lines.append(f"outputs in {env['GPU_SHARING_OUT']}")
        data["out"] = env["GPU_SHARING_OUT"]
    return 0, lines, data


def detached_wrapper(d, cfg, hid, acquired, cmd, r, w, env=None):
    code = 70
    try:
        os.close(r)
        os.setsid()
        if os.fork() > 0:
            os._exit(0)
        null = os.open(os.devnull, os.O_RDWR)
        for fd in (0, 1, 2):
            os.dup2(null, fd)
        del _SIGNALS[:]
        code = supervise(d, cfg, hid, acquired, cmd, report=w, env=env)[0]
    except BaseException:
        pass
    finally:
        os._exit(code & 0xFF)


# ---------------------------------------------------------------- outputs: run --tag, fetch

def check_tag(tag):
    """A tag names one folder under out/: ASCII letters, digits, '.', '_' and '-', not
    starting with '.', at most TAG_MAX characters; never a path."""
    if not (isinstance(tag, str) and 0 < len(tag) <= TAG_MAX and tag[0] != "."
            and all(c.isascii() and (c.isalnum() or c in "._-") for c in tag)):
        raise Fail(2, f"--tag takes 1 to {TAG_MAX} letters, digits, '.', '_' or '-', not "
                      "starting with '.'")
    return tag


def sub_dir(parent, name, what, create):
    """A folder opened relative to its parent's descriptor, never through a symlink; it must
    be this user's and writable by no one else. create makes it (0700) when missing."""
    if create:
        with contextlib.suppress(FileExistsError):
            os.mkdir(name, 0o700, dir_fd=parent)
    try:
        fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                     dir_fd=parent)
    except FileNotFoundError:
        raise Fail(7, f"{what} does not exist: nothing was written under that tag")
    except OSError as e:
        raise Fail(7, f"{what} cannot be opened as a folder ({e.strerror}): a symlink or a "
                      "file there is refused")
    bad = owner_only(os.fstat(fd), what)
    if bad:
        os.close(fd)
        raise Fail(7, bad + "; refused")
    return fd


def out_fd(d, tag, create=False):
    """The descriptor of out/<tag>, opened relative to the state dir's descriptor."""
    fd = sub_dir(dir_fd(d), OUT, f"the outputs folder {os.path.join(d, OUT)}", create)
    try:
        return sub_dir(fd, tag, f"the outputs of tag {tag}", create)
    finally:
        os.close(fd)


def make_out(d, tag):
    """run --tag: make out/<tag> (outside the lock, before any hold) and return the path the
    kernel holds for it, for the job."""
    fd = out_fd(d, tag, create=True)
    try:
        return fd_path(fd, os.path.join(d, OUT, tag))
    finally:
        os.close(fd)


def walk_out(fd, visit, listed, depth=0, parts=()):
    """Visit every folder and regular file below fd in name order, through descriptors
    only: visit(parts, kind, parent fd, name, stat) returns False to stop. A symlink, a FIFO
    or a device is never opened (kind "other"). listed counts every entry listed so far, of
    any kind: past FETCH_ENTRIES_MAX, or a folder deeper than FETCH_DEPTH_MAX, is refused,
    so no listing grows without bound."""
    names = []
    with os.scandir(fd) as it:
        for e in it:
            names.append(e.name)
            listed[0] += 1
            if listed[0] > FETCH_ENTRIES_MAX:
                raise Fail(7, f"more than {FETCH_ENTRIES_MAX} files and folders under the "
                              "tag; refused: fetch a smaller tag")
    for name in sorted(names):
        try:
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            continue  # gone since it was listed
        here = parts + (name,)
        if stat.S_ISDIR(info.st_mode):
            if depth + 1 > FETCH_DEPTH_MAX:
                raise Fail(7, f"folders nest deeper than {FETCH_DEPTH_MAX} below the tag; "
                              "refused")
            if visit(here, "dir", fd, name, info) is False:
                return False
            try:
                sub = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
                              | os.O_CLOEXEC, dir_fd=fd)
            except OSError:
                continue  # replaced since it was listed
            try:
                if walk_out(sub, visit, listed, depth + 1, here) is False:
                    return False
            finally:
                os.close(sub)
        elif stat.S_ISREG(info.st_mode):
            if visit(here, "file", fd, name, info) is False:
                return False
        else:
            visit(here, "other", fd, name, info)
    return True


class Bounded:
    """A file as tar reads it: exactly `size` bytes, zeros when it shrank while read."""

    def __init__(self, fd, size):
        self.fd, self.left = fd, size

    def read(self, n=-1):
        n = self.left if n is None or n < 0 else min(n, self.left)
        if n <= 0:
            return b""
        try:
            b = os.read(self.fd, min(n, FETCH_CHUNK))
        except OSError:
            b = b""
        if not b:
            b = bytes(min(n, FETCH_CHUNK))
        self.left -= len(b)
        return b


def fetch_bounds(fd, tag, cap_mib):
    """The first pass: refuse a tag above the bounds before a byte of tar is written."""
    seen = {"entries": 0, "bytes": 0, "skipped": 0}

    def count(parts, kind, parent, name, info):
        if kind == "other":
            seen["skipped"] += 1
            return True
        seen["entries"] += 1
        seen["bytes"] += info.st_size if kind == "file" else 0
        if seen["bytes"] > cap_mib << 20:
            raise Fail(7, f"tag {tag} holds more than {cap_mib} MiB; refused: pass --max-mib "
                          f"(at most {FETCH_MIB_MAX}) or fetch a smaller tag")
        return True
    walk_out(fd, count, [0])
    return seen


def fetch_tar(fd, tag, out, entries, cap):
    """The second pass: stream the tar, never more entries or bytes than the first pass
    allowed, whatever was written in between. Returns (files, changed)."""
    left = {"entries": entries, "bytes": cap, "changed": 0, "files": 0}
    with tarfile.open(fileobj=out, mode="w|", format=tarfile.PAX_FORMAT) as tar:
        top = tarfile.TarInfo(tag)
        top.type, top.mode, top.mtime = tarfile.DIRTYPE, 0o700, int(os.fstat(fd).st_mtime)
        tar.addfile(top)

        def pack(parts, kind, parent, name, info):
            if kind == "other":
                return True
            if left["entries"] <= 0:
                left["changed"] += 1
                return False
            ti = tarfile.TarInfo("/".join((tag,) + parts))
            ti.mode, ti.mtime = info.st_mode & 0o777, int(info.st_mtime)
            if kind == "dir":
                ti.type = tarfile.DIRTYPE
                tar.addfile(ti)
                left["entries"] -= 1
                return True
            try:
                f = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                            dir_fd=parent)
            except OSError:
                left["changed"] += 1
                return True
            try:
                now = os.fstat(f)
                if not stat.S_ISREG(now.st_mode):
                    left["changed"] += 1
                    return True
                size = min(now.st_size, left["bytes"])
                if size < now.st_size:
                    left["changed"] += 1
                ti.size = size
                tar.addfile(ti, Bounded(f, size))
            finally:
                os.close(f)
            left["bytes"] -= size
            left["entries"] -= 1
            left["files"] += 1
            return True
        walk_out(fd, pack, [0])
    out.flush()
    return left["files"], left["changed"]


def cmd_fetch(d, cfg, args):
    """Write out/<tag> to stdout as a tar whose top entry is the tag's own folder. No lock,
    no fork: a read of the files runs wrote, bounded in entries, depth and bytes, opened
    relative to the state dir's descriptor and never through a symlink."""
    if args.json:
        raise Fail(2, "fetch writes a tar to stdout: no --json")
    tag = check_tag(args.tag)
    cap_mib = FETCH_MIB if args.max_mib is None else args.max_mib
    bounded("--max-mib", cap_mib, 1, FETCH_MIB_MAX)
    out = getattr(sys.stdout, "buffer", None)
    if out is None:
        raise Fail(2, "fetch needs a binary stdout")
    fd = out_fd(d, tag)
    try:
        seen = fetch_bounds(fd, tag, cap_mib)
        sys.stdout.flush()
        try:
            files, changed = fetch_tar(fd, tag, out, seen["entries"], cap_mib << 20)
        except BrokenPipeError:
            with contextlib.suppress(OSError):
                os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
            raise Fail(7, "the reader closed the stream before the tar ended")
    finally:
        os.close(fd)
    note = f"fetched tag {tag}: {files} files"
    if seen["skipped"]:
        note += f"; {seen['skipped']} symlinks or special files left out"
    if changed:
        note += f"; {changed} changed while read (cut to the bound or left out)"
    print(note, file=sys.stderr)
    return 0, [], {}


# ---------------------------------------------------------------- the command line

def shrink_body(ctx, args):
    h, now = hold_for(ctx.st, args), ctx.now
    if args.vram > h["vram_mib"]:  # check: shrink-only
        raise Fail(7, f"shrink only lowers a budget: {h['id']} has {h['vram_mib']} MiB; "
                      "for more, release and request again")
    same = args.vram == h["vram_mib"]
    if not same:
        h["vram_mib"] = args.vram
        touch(h, now)
        ctx.grant()  # check: shrink-grant
    c = charge(h, hold_use(ctx.reading, ctx.st["holds"], ctx.cfg), ctx.reading["sighted"])
    line = (f"budget of {h['id']} ({h['holder']}) unchanged at {h['vram_mib']} MiB" if same
            else f"shrunk {h['id']} ({h['holder']}) to a budget of {h['vram_mib']} MiB")
    line += f"; counts {c} MiB"
    if c > h["vram_mib"]:
        line += ", measured above its budget"
    return 0, [line], {"hold": h, "charge_mib": c, "unchanged": same}


def cmd_shrink(d, cfg, args):
    bounded("--vram", args.vram, 0, MAX_MIB)
    reading = take_reading(cfg)
    return TRANSPORT.run(d, cfg, reading, lambda ctx: shrink_body(ctx, args))[0]


def parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--dir", help="state dir (default: $GPU_SHARING_DIR, else "
                        "${XDG_STATE_HOME:-$HOME/.local/state}/gpu-sharing)")
    common.add_argument("--json", action="store_true", help="print one JSON object")
    p = argparse.ArgumentParser(prog="gpu_share.py", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init", parents=[common], help="make the state dir, once")

    def req(sp, need=True):
        sp.add_argument("--holder", required=need, help="who waits and holds (one entry each)")
        sp.add_argument("--purpose", required=need)
        sp.add_argument("--mode", required=need, choices=("shared", "exclusive"))
        sp.add_argument("--vram", required=need, type=int, help="budget in MiB")
        sp.add_argument("--est-min", required=need, type=float, help="expected minutes")
        sp.add_argument("--job", default="" if need else None)
        sp.add_argument("--lease", type=int, help="lease in seconds")
        sp.add_argument("--priority", type=int, default=0)
        sp.add_argument("--max-wait", type=float, help="total wait in minutes")
        sp.add_argument("--ttl", type=int, help="ticket TTL in seconds, at most 1800")
        sp.add_argument("--clean", action="store_true",
                        help="exclusive, granted only with the card at its idle floor")
        sp.add_argument("--after", action="extend", nargs="+", metavar="ID",
                        help="placed only once each of these entries has ended, however")
        sp.add_argument("--after-ok", action="extend", nargs="+", metavar="ID",
                        help="placed only once each has ended ok; ended otherwise (exit 13) "
                        "when one does not")
        sp.add_argument("--preemptible", action="store_true",
                        help="your hold may be asked to yield (renew exit 11) by a "
                        "higher-priority --preempt ticket")
        sp.add_argument("--preempt", action="store_true",
                        help="ask preemptible lower-priority holds in your way to yield")
        sp.add_argument("--cost-note", help="shown on every shared grant made beside your "
                        "hold, e.g. what co-running costs your job")
        # a client's own id for the entry, so a resend finds it (hidden: for clients)
        sp.add_argument("--entry-id", help=argparse.SUPPRESS)

    req(sub.add_parser("request", parents=[common], help="queue a ticket"))
    a = sub.add_parser("acquire", parents=[common], help="request, then wait")
    req(a)
    a.add_argument("--timeout", required=True, type=float, help="seconds")
    a.add_argument("--poll", type=float)
    a.add_argument("--keep-ticket", action="store_true")
    w = sub.add_parser("wait", parents=[common], help="wait on a ticket")
    w.add_argument("--ticket", required=True)
    w.add_argument("--timeout", required=True, type=float, help="seconds")
    w.add_argument("--poll", type=float)
    w.add_argument("--ttl", type=int)
    for name in ("release", "renew"):
        sp = sub.add_parser(name, parents=[common])
        g = sp.add_mutually_exclusive_group(required=True)
        g.add_argument("--id")
        g.add_argument("--holder")
        if name == "release":
            g.add_argument("--ticket")
            sp.add_argument("--verify-timeout", type=float,
                            help="seconds to watch the memory leave the card (report only)")
            sp.add_argument("--outcome", choices=("ok", "failed"),
                            help="how the hold's work ended, for --after-ok tickets; "
                            "without it, released")
    def target(sp):
        g = sp.add_mutually_exclusive_group(required=True)
        g.add_argument("--id")
        g.add_argument("--holder")
    for name in ("attach", "detach"):
        sp = sub.add_parser(name, parents=[common])
        target(sp)
        sp.add_argument("--pid", required=True, type=int, nargs="+")
    sp = sub.add_parser("extend", parents=[common])
    target(sp)
    sp.add_argument("--est-min", required=True, type=float, help="minutes from now")
    sp = sub.add_parser("shrink", parents=[common], help="lower your hold's budget")
    target(sp)
    sp.add_argument("--vram", required=True, type=int,
                    help="the new budget in MiB, at most the current one")
    sp = sub.add_parser("break", parents=[common])
    target(sp)
    sp.add_argument("--operator-approved", action="store_true")
    sp.add_argument("--reason", required=True)
    sp = sub.add_parser("kill", parents=[common])
    target(sp)
    sp.add_argument("--pid", required=True, type=int)
    sp.add_argument("--operator-approved", action="store_true")
    sp.add_argument("--signal", choices=tuple(SIGNALS_BY_NAME), default="TERM")
    sp.add_argument("--wait", type=float, help="seconds to wait for it to go, at most 30")
    r = sub.add_parser("run", parents=[common], help="run a command under a hold")
    req(r, need=False)
    r.add_argument("--timeout", type=float, help="seconds")
    r.add_argument("--poll", type=float)
    r.add_argument("--id", help="a hold you already have: attach, run, detach; never release")
    r.add_argument("--detach", action="store_true")
    r.add_argument("--tag", help="make the state dir's out/<tag>/ and pass it to the command "
                   "as GPU_SHARING_OUT")
    r.add_argument("command", nargs=argparse.REMAINDER)
    s = sub.add_parser("status", parents=[common])
    s.add_argument("--id", help="one entry: live, its outcome, why it ended, or absent (5)")
    c = sub.add_parser("cancel", parents=[common],
                       help="cancel a ticket, or release a hold whose grant was never reported")
    c.add_argument("entry", metavar="ID")
    c.add_argument("--unreported", action="store_true",
                   help="the hold's grant was claimed but never reported to the caller")
    i = sub.add_parser("inspect", parents=[common],
                       help="what is on the card and whether it is idle; read-only")
    i.add_argument("--no-probe", action="store_true", help="run no probe from config.json")
    f = sub.add_parser("fetch", parents=[common],
                       help="write out/<tag> to stdout as a tar; its top entry is the tag")
    f.add_argument("--tag", required=True)
    f.add_argument("--max-mib", type=int, help=f"size bound, at most {FETCH_MIB_MAX}")
    c = sub.add_parser("config", parents=[common])
    c.add_argument("what", choices=("show",))
    return p


def run(argv):
    try:
        args = parser().parse_args(argv)
    except SystemExit as e:
        return int(e.code or 0), [], {}, False
    js = args.json
    try:
        if args.cmd == "init":
            return (*cmd_init(args), js)
        if args.cmd == "inspect":  # read-only, before any state-dir check: runs before init
            return (*cmd_inspect(args), js)
        d = resolve_dir(args.dir)
        open_dir(d)
        cfg, origin, ignored = load_config(d)
        if args.cmd == "config":
            return (*cmd_config(d, cfg, args, origin, ignored), js)
        fn = {"request": cmd_request, "acquire": cmd_acquire, "wait": cmd_wait,
              "release": cmd_release, "renew": cmd_renew, "status": cmd_status,
              "attach": cmd_attach, "detach": cmd_detach, "extend": cmd_extend,
              "shrink": cmd_shrink, "cancel": cmd_cancel,
              "break": cmd_break, "kill": cmd_kill, "run": cmd_run,
              "fetch": cmd_fetch}[args.cmd]
        return (*fn(d, cfg, args), js)
    except Fail as e:
        return e.code, [e.msg], dict(e.data, error=e.msg), js
    finally:
        close_dirs()


def main(argv=None):
    code, lines, data, js = run(sys.argv[1:] if argv is None else argv)
    ran = data.get("ran") is True  # run: the job's own exit code, not the table's
    if js:
        meaning = (("the command's own exit code", "read its log") if ran
                   else EXIT.get(code, ("", "")))
        print(json.dumps(dict(data, exit=code, meaning=meaning[0], next=meaning[1]),
                         sort_keys=True))
    else:
        # 10 and 11 are a renewed lease with a request to yield: an answer, not a failure
        stream = sys.stdout if code in (0, 3, 4, 10, 11) or ran else sys.stderr
        for line in lines:
            print(line, file=stream)
        if code in EXIT and code not in (0, 2) and code < 128 and not ran:
            print(f"exit {code}: {EXIT[code][0]}; next: {EXIT[code][1]}", file=stream)
    return code


if __name__ == "__main__":
    sys.exit(main())
