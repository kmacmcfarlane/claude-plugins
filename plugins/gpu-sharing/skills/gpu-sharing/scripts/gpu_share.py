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
import fcntl
import json
import math
import os
import secrets
import signal
import subprocess
import sys
import time

FORMAT = 1
STATE, LOCK, CONFIG = "state.json", "lock", "config.json"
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
    9: ("the state was written by a newer format", "update the plugin"),
    12: ("renew: your hold is gone", "stop starting GPU work under it; it was reclaimed or released"),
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

    def boot_id(self):
        with open(os.path.join(self.proc, "sys", "kernel", "random", "boot_id")) as f:
            return f.read().strip()

    def run(self, argv, timeout):
        """Run a reading command; never inside a locked section (no fork under the lock)."""
        if LOCK_HELD:
            raise RuntimeError("a subprocess was started inside a locked section")
        p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True, start_new_session=True)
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


HOST = Host()
LOCK_HELD = False
_SIGNALS = []


def _on_signal(signum, frame):
    _SIGNALS.append(signum)  # only a flag: nothing takes the lock from a handler


# ---------------------------------------------------------------- small helpers

def clean(s):
    """Strip control characters and cap the length: these strings are printed to agents."""
    s = "".join(ch for ch in str(s) if ch.isprintable())
    return s[:STR_CAP]


def clock():
    return {"bt": HOST.boottime(), "wall": HOST.walltime()}


def new_id(prefix):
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
    if os.stat(d).st_uid != os.getuid():
        raise Fail(8, f"the state dir {d} is owned by another user; refused")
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
}


def load_config(d):
    cfg, origin, ignored = dict(DEFAULTS), {k: "default" for k in DEFAULTS}, []
    path = os.path.join(d, CONFIG)
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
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
    if cfg["reserve_mib"] < cfg["idle_floor_mib"]:
        raise Fail(8, "config refused: reserve_mib must be at least idle_floor_mib "
                      "(the reserve covers the idle floor's own memory)")
    if cfg["total_mib"] is not None and cfg["total_mib"] <= cfg["reserve_mib"]:
        raise Fail(8, "config refused: total_mib must be above reserve_mib")
    if not cfg["measure"] and cfg["total_mib"] is None:
        raise Fail(8, "config refused: with measure false, total_mib must be set")
    return cfg, origin, ignored


def load_state(d):
    path = os.path.join(d, STATE)
    try:
        with open(path, encoding="utf-8") as f:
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
    if "freed_bt" in st and not _is(st["freed_bt"], NUM):
        return "freed_bt"
    for name, fields in (("holds", HOLD), ("tickets", TICKET)):
        for i, x in enumerate(st[name]):
            if not isinstance(x, dict):
                return f"{name}[{i}]"
            for k, t in fields.items():
                if not _is(x.get(k), t):
                    return f"{name}[{i}].{k}"
            if x["mode"] not in ("shared", "exclusive"):
                return f"{name}[{i}].mode"
            for j, rec in enumerate(x.get("pids") or []):
                if not (isinstance(rec, dict) and _is(rec.get("pid"), int)
                        and _is(rec.get("start_ticks"), int)):
                    return f"{name}[{i}].pids[{j}]"
    return None


def serialize(st):
    return json.dumps(st, indent=1, sort_keys=True) + "\n"


def save_state(d, st):
    """Temp file, fsync, rename: a reader sees the old state or the new, never a torn one."""
    path = os.path.join(d, STATE)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(serialize(st))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException as e:
        if tmp != path:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
        if isinstance(e, OSError):
            raise Fail(8, f"the state could not be written ({e}); the old state stands")
        raise
    with contextlib.suppress(OSError):
        fd = os.open(d, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


@contextlib.contextmanager
def locked(d):
    """One locked section: signals masked, the never-replaced lock file flocked, no fork."""
    global LOCK_HELD
    old = signal.pthread_sigmask(signal.SIG_BLOCK, MASKED)
    fd = -1
    try:
        try:
            fd = os.open(os.path.join(d, LOCK), os.O_RDONLY | os.O_CLOEXEC)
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


def own_pidns():
    try:
        return os.readlink(os.path.join(HOST.proc, "self", "ns", "pid"))
    except OSError:
        return None


def _argv(cmd, cfg):
    return [a.replace("{device}", str(cfg["device"])) for a in cmd]


def take_reading(cfg):
    """used, total and the apps list, taken before the lock (a subprocess, bounded)."""
    r = {"bt": HOST.boottime(), "measured": cfg["measure"], "ok": False, "error": None,
         "used": None, "total": cfg["total_mib"], "apps": None, "sighted": False}
    if not cfg["measure"]:
        r["ok"] = True
        return r
    try:
        rc, out = HOST.run(_argv(cfg["smi_cmd"], cfg), READ_TIMEOUT_S)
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
        rc, out = HOST.run(_argv(cfg["apps_cmd"], cfg), READ_TIMEOUT_S)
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


def _read(pid, name):
    try:
        with open(os.path.join(HOST.proc, str(pid), name)) as f:
            return f.read()
    except OSError:
        return None


def start_ticks(pid):
    """Field 22 of /proc/<pid>/stat: the start time, fixed for a process's life."""
    s = _read(pid, "stat")
    if not s or ")" not in s:
        return None
    try:
        return int(s[s.rindex(")") + 2:].split()[19])
    except (ValueError, IndexError):
        return None


def parent_of(pid):
    s = _read(pid, "status")
    for line in (s or "").splitlines():
        if line.startswith("PPid:"):
            try:
                return int(line.split()[1])
            except (ValueError, IndexError):
                return None
    return None


def ancestry(pid):
    """(pid, start) of the process and its ancestors, nearest first."""
    chain, p = [], pid
    for _ in range(ANCESTRY_STEPS):
        st = start_ticks(p)
        if st is None:
            break
        chain.append((p, st))
        if p <= 1:
            break
        p = parent_of(p)
        if p is None or p <= 0:
            break
    return chain


def attributed(app_pid, holds):
    """The hold an app belongs to: the app or an ancestor is one of the hold's attached
    PIDs, by host PID and start time. Records made in another PID namespace attribute
    nothing here."""
    own = own_pidns()
    keys = {}
    for h in holds:
        for rec in h.get("pids") or []:
            if rec.get("pidns") not in (None, own):
                continue
            keys[(rec.get("pid"), rec.get("start_ticks"))] = h["id"]
    for link in ancestry(app_pid):
        if link in keys:
            return keys[link]
    return None


def memory_view(reading, holds, cfg):
    """(U, unattributed apps, unlisted MiB): the memory no hold accounts for."""
    if not reading["measured"]:
        return 0, [], 0
    floor = cfg["idle_floor_mib"]
    if not reading["sighted"]:
        return max(0, reading["used"] - floor), [], 0
    apps = reading["apps"]
    un = [(pid, mib) for pid, mib in apps if attributed(pid, holds) is None]
    unlisted = max(0, reading["used"] - floor - sum(m for _, m in apps))
    return sum(m for _, m in un) + unlisted, un, unlisted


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


def sweep(st, reading, cfg, now, boot):
    """Drop what is provably dead; mark expired no-PID holds that are not, stale."""
    ev = []
    if st.get("boot_id") != boot:
        ev += [("reclaimed", h["id"], h["holder"], "boot-changed") for h in st["holds"]]
        ev += [("dropped", t["id"], t["holder"], "boot-changed") for t in st["tickets"]]
        st["holds"], st["tickets"], st["boot_id"] = [], [], boot
        st.pop("freed_bt", None)  # boot-time values of another boot mean nothing now
        return ev
    keep = []
    for h in st["holds"]:
        if not h["claimed"] and now["bt"] - h["granted_bt"] > h["ttl_s"]:
            ev.append(("reclaimed", h["id"], h["holder"], "unclaimed"))
        else:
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
        elif not h.get("stale"):
            h["stale"] = True
            ev.append(("stale", h["id"], h["holder"],
                       "lease expired, memory still in use: ask the operator"))
    keep = []
    for t in st["tickets"]:
        if now["bt"] - t["polled_bt"] > t["ttl_s"]:
            ev.append(("dropped", t["id"], t["holder"], "ticket-expired"))
        else:
            keep.append(t)
    st["tickets"] = keep
    return ev


def queue_order(tickets):
    return sorted(tickets, key=lambda t: (-t["priority"], t["seq"]))


def why_not(t, holds, U, passed, reading, cfg):
    """Why ticket t cannot be granted now; None when it can."""
    if reading["measured"] and not reading["ok"]:
        return reading["error"]
    if t["mode"] == "exclusive":
        if holds:
            return "exclusive: waits until no hold is left"
    elif any(h["mode"] == "exclusive" for h in holds):
        return "an exclusive hold is in place"
    cap = cap_of(reading, cfg)
    if sum(h["vram_mib"] for h in holds) + U + t["vram_mib"] > cap:
        return (f"does not fit: holds {sum(h['vram_mib'] for h in holds)} + unaccounted {U} "
                f"+ {t['vram_mib']} MiB > {cap} MiB")
    above = max(0, reading["used"] - cfg["idle_floor_mib"]) if reading["measured"] else 0
    if reading["measured"] and above + passed + t["vram_mib"] > cap:
        return (f"measured: {above} MiB in use above the idle floor + {t['vram_mib']} MiB "
                f"> {cap} MiB")
    return None


def grant_pass(st, reading, cfg, now):
    """Strict order: walk the queue from its head, stop at the first ticket that cannot run."""
    ev = []
    if reading["measured"] and not reading["ok"]:
        return ev
    if reading["measured"] and reading["bt"] < st.get("freed_bt", float("-inf")):
        return ev  # a hold ended after this reading: grant on the next, fresher one
    U = memory_view(reading, st["holds"], cfg)[0]
    passed = 0
    for t in queue_order(st["tickets"]):
        if t["vram_mib"] > cap_of(reading, cfg):
            st["tickets"].remove(t)
            ev.append(("dropped", t["id"], t["holder"],
                       f"over-cap: {t['vram_mib']} MiB can never be granted on this card"))
            continue
        if t["holder"] in {h["holder"] for h in st["holds"]}:
            ev.append(("skipped", t["id"], t["holder"], "its holder already has a hold"))
            continue
        if why_not(t, st["holds"], U, passed, reading, cfg) is not None:
            break  # strict head-of-line: nothing passes the head
        st["tickets"].remove(t)
        h = dict(t)
        for k in ("polled_bt", "max_wait_s"):
            h.pop(k, None)
        h.update(granted_bt=now["bt"], granted_wall=now["wall"], renewed_bt=now["bt"],
                 renewed_wall=now["wall"], claimed=False, pids=[], stale=False,
                 measured=reading["measured"],
                 u_at_grant=U if reading["sighted"] else None)
        st["holds"].append(h)
        passed += t["vram_mib"]
        ev.append(("granted", h["id"], h["holder"], h["mode"]))
    return ev


class Ctx:
    def __init__(self, st, now, reading, cfg):
        self.st, self.now, self.reading, self.cfg, self.events = st, now, reading, cfg, []
        self.start_ids = {h["id"] for h in st["holds"]}

    def mark_freed(self):
        """A hold that ended in this section (release, reclaim, signal) records when: a
        reading taken before then may miss memory its job loaded and left behind."""
        if self.start_ids - {h["id"] for h in self.st["holds"]}:
            self.st["freed_bt"] = max(self.st.get("freed_bt", 0), self.now["bt"])

    def grant(self):
        self.mark_freed()
        self.events += grant_pass(self.st, self.reading, self.cfg, self.now)


def transact(d, cfg, reading, body):
    """The reading was taken before; here one locked section: load, sweep, body, save."""
    with locked(d):
        st = load_state(d)
        ctx = Ctx(st, clock(), reading, cfg)
        ctx.events += sweep(st, reading, cfg, ctx.now, boot_id())
        out = body(ctx)
        ctx.mark_freed()
        save_state(d, st)
    return out, ctx.events


def find(items, key, value):
    for x in items:
        if x[key] == value:
            return x
    return None


def check_one_entry(st, holder):
    h = find(st["holds"], "holder", holder)
    if h is not None:
        raise Fail(7, f"{holder} already holds {h['id']}: release first; waiting while "
                      "holding can deadlock")
    t = find(st["tickets"], "holder", holder)
    if t is not None:
        raise Fail(7, f"{holder} already has ticket {t['id']}: one entry per holder; wait "
                      "on it or release it")


def entry_by_holder(st, holder):
    """The holder's one entry: ('hold', h), ('ticket', t) or (None, None)."""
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
    for o in queue_order(st["tickets"]):
        if o["id"] == t["id"]:
            break
        ahead += est(o)
    return (max(rem) if rem else 0) + ahead


# ---------------------------------------------------------------- views

def hold_line(h, now):
    s = (f"hold {h['id']} {h['holder']} {h['mode']} {h['vram_mib']} MiB "
         f"purpose \"{h['purpose']}\", expected end "
         f"{host_time(now, h['granted_bt'] + h['est_min'] * 60)}")
    if h.get("stale"):
        s += "; STALE: lease expired, memory still in use: ask the operator"
    if not h.get("claimed"):
        s += "; granted, not yet claimed"
    return s


def ticket_line(t, pos, now):
    return (f"ticket {t['id']} #{pos} {t['holder']} {t['mode']} {t['vram_mib']} MiB "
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


def queue_lines(st, now, mine=None):
    lines = [hold_line(h, now) for h in st["holds"]] or ["no holds"]
    for pos, t in enumerate(queue_order(st["tickets"]), 1):
        lines.append(ticket_line(t, pos, now) + (" (yours)" if t["id"] == mine else ""))
    return lines


# ---------------------------------------------------------------- commands

def bounded(name, v, lo, hi, lo_open=False):
    """A finite number within [lo, hi] (or (lo, hi]), else a usage error."""
    if not number(v, lo, hi, lo_open):
        raise Fail(2, f"{name} must be a finite number {'above' if lo_open else 'of at least'} "
                      f"{lo} and at most {hi}")
    return v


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
    st["seq"] += 1
    return {"id": new_id("g-"), "holder": holder, "purpose": clean(args.purpose),
            "job": clean(args.job or ""), "mode": args.mode, "vram_mib": args.vram,
            "priority": args.priority, "est_min": args.est_min,
            "lease_s": cfg["lease_s"] if args.lease is None else args.lease,
            "ttl_s": ttl, "max_wait_s": max_wait * 60, "seq": st["seq"],
            "requested_bt": now["bt"], "requested_wall": now["wall"], "polled_bt": now["bt"]}


def do_request(d, cfg, args, reading):
    def body(ctx):
        st, now = ctx.st, ctx.now
        check_one_entry(st, clean(args.holder))
        t = ticket_from(args, cfg, st, now)
        if reading["ok"] and reading["total"] is not None and args.vram > cap_of(reading, cfg):
            raise Fail(7, f"--vram {args.vram} MiB is above what the card can ever grant "
                          f"({cap_of(reading, cfg)} MiB: total less the reserve)")
        st["tickets"].append(t)
        ctx.grant()
        granted = find(st["holds"], "id", t["id"])
        if granted is not None:
            granted["claimed"] = True
            return 0, granted, None
        warn = None
        est = clear_estimate(st, now, t)
        if t["max_wait_s"] < est:
            warn = (f"--max-wait ends before the queue ahead is expected to clear (about "
                    f"{round(est / 60)} min); for a long gap use a --max-wait above that "
                    "plus your margin (SKILL.md, Waiting long)")
        U = memory_view(reading, st["holds"], cfg)[0] if reading["ok"] else 0
        why = why_not(queue_order(st["tickets"])[0], st["holds"], U, 0, reading, cfg)
        return 3, t, {"warning": warn, "why": why, "lines": queue_lines(st, now, t["id"]),
                      "head": head_lines(d, st)}
    return transact(d, cfg, reading, body)[0]


def granted_out(d, h, reading, prefix="GRANTED"):
    lines = [f"{prefix} {h['id']} {h['mode']} {h['vram_mib']} MiB for {h['holder']}"]
    if not reading["measured"]:
        lines.append("unmeasured: the host config turns the VRAM check off")
    return 0, lines, {"hold": h}


def queued_out(t, extra, cancelled=False, timeout=False):
    lines = list(extra["head"])
    if timeout:
        lines.append(f"timed out; ticket {t['id']} " + ("cancelled" if cancelled else
                     "kept: re-run `wait --ticket " + t["id"] + "` within its TTL"))
    else:
        lines.append(f"QUEUED {t['id']}")
    if extra.get("why"):
        lines.append(f"head of the queue waits: {extra['why']}")
    lines += extra["lines"]
    if extra.get("warning"):
        lines.append("warning: " + extra["warning"])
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


def wait_loop(d, cfg, tid, timeout_s, poll_s, ttl_s, cancel):
    """Poll until granted, timed out or past max-wait; every decision in one locked section."""
    check_wait(timeout_s, poll_s, ttl_s)
    deadline = HOST.boottime() + timeout_s
    while True:
        if _SIGNALS:
            return on_signal(d, cfg, tid)
        reading = take_reading(cfg)

        def body(ctx):
            st, now = ctx.st, ctx.now
            ctx.grant()
            h = find(st["holds"], "id", tid)
            if h is not None:
                fresh = not h["claimed"]
                h["claimed"] = True
                return "granted", h, fresh
            t = find(st["tickets"], "id", tid)
            if t is None:
                raise Fail(5, f"no ticket or hold {tid}: it expired, was reclaimed, released "
                              "or cancelled; do not start GPU work under it")
            t["polled_bt"] = now["bt"]
            if ttl_s is not None:
                t["ttl_s"] = ttl_s
            extra = {"head": head_lines(d, st), "lines": queue_lines(st, now, tid),
                     "why": why_not(queue_order(st["tickets"])[0], st["holds"],
                                    memory_view(reading, st["holds"], cfg)[0]
                                    if reading["ok"] else 0, 0, reading, cfg)}
            if now["bt"] - t["requested_bt"] >= t["max_wait_s"]:
                st["tickets"].remove(t)
                return "max-wait", t, extra
            if now["bt"] >= deadline:
                if cancel:
                    st["tickets"].remove(t)
                return "timeout", t, extra
            return "waiting", t, {"ttl_s": t["ttl_s"]}

        (kind, x, extra), _ = transact(d, cfg, reading, body)
        if kind == "granted":
            if _SIGNALS:
                return on_signal(d, cfg, tid, ours=extra)
            return granted_out(d, x, reading)
        if kind == "max-wait":
            lines = list(extra["head"]) + [
                f"MAX-WAIT reached; ticket {tid} cancelled: ask the operator, with these lines"]
            return 4, lines + extra["lines"], {"ticket": x}
        if kind == "timeout":
            return 3, queued_out(x, extra, cancelled=cancel, timeout=True), {
                "ticket": x, "cancelled": cancel}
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
            st["tickets"].remove(t)
            return f"ticket {tid} cancelled"
        h = find(st["holds"], "id", tid)
        if h is not None and (ours or not h["claimed"]):
            st["holds"].remove(h)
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
        os.chmod(d, 0o700)
        os.close(os.open(os.path.join(d, LOCK), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        made.append(os.path.join(d, LOCK))
        with locked(d):
            save_state(d, st)
    except BaseException:
        # a half-made dir would refuse the next init: take back what this one made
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
    if code == 0:
        return granted_out(d, x, reading)
    return 3, queued_out(x, extra), {"ticket": x, "warning": extra["warning"]}


def cmd_acquire(d, cfg, args):
    check_wait(args.timeout, poll_of(args, cfg))
    with signal_flags():
        reading = take_reading(cfg)
        code, x, extra = do_request(d, cfg, args, reading)
        if code == 0:
            if _SIGNALS:
                return on_signal(d, cfg, x["id"], ours=True)
            return granted_out(d, x, reading)
        code, lines, data = wait_loop(d, cfg, x["id"], args.timeout, poll_of(args, cfg),
                                      None, cancel=not args.keep_ticket)
        if code == 3 and extra.get("warning"):
            lines.append("warning: " + extra["warning"])
            data = dict(data, warning=extra["warning"])
        return code, lines, data


def cmd_wait(d, cfg, args):
    with signal_flags():
        return wait_loop(d, cfg, args.ticket, args.timeout, poll_of(args, cfg), args.ttl,
                         cancel=False)


def cmd_release(d, cfg, args):
    reading = take_reading(cfg)

    def body(ctx):
        st = ctx.st
        if args.holder is not None:
            kind, x = entry_by_holder(st, clean(args.holder))
            if kind is None:
                return 0, [f"no entry for {clean(args.holder)}; nothing to release"], {}
        else:
            key = args.id or args.ticket
            kind, x = "hold", find(st["holds"], "id", key)
            if x is None and args.ticket:
                kind, x = "ticket", find(st["tickets"], "id", key)
            if x is None:
                raise Fail(5, f"no {'hold' if args.id else 'ticket or hold'} {key}: it "
                              "expired, was reclaimed, released or cancelled")
        (st["holds"] if kind == "hold" else st["tickets"]).remove(x)
        ctx.grant()
        verb = "released" if kind == "hold" else "cancelled"
        return 0, [f"{verb} {x['id']} ({x['holder']})"], {kind: x}
    out, _ = transact(d, cfg, reading, body)
    return out


def cmd_renew(d, cfg, args):
    reading = take_reading(cfg)

    def body(ctx):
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
        return 0, [f"renewed {hold['id']}; lease until {until}"], {"hold": hold}
    out, _ = transact(d, cfg, reading, body)
    return out


def cmd_status(d, cfg, args):
    st = load_state(d)  # read-only: a rename is atomic, so no lock is needed
    reading = take_reading(cfg)
    now = clock()
    probe = copy.deepcopy(st)
    ev = sweep(probe, reading, cfg, now, boot_id())
    U = memory_view(reading, probe["holds"], cfg)[0] if reading["ok"] else 0
    holds, tickets = st["holds"], st["tickets"]
    if args.id:
        holds = [h for h in holds if h["id"] == args.id]
        tickets = [t for t in tickets if t["id"] == args.id]
        if not holds and not tickets:
            raise Fail(5, f"no ticket or hold {args.id}")
    shown = dict(st, holds=holds, tickets=tickets)
    lines = head_lines(d, st) + [reading_line(reading, U)] + queue_lines(shown, now)
    for kind, i, holder, why in ev:
        if kind != "granted":
            lines.append(f"next command would mark {i} ({holder}) {kind}: {why}")
    if reading["measured"] and reading["ok"] and not reading["sighted"]:
        lines.append("note: a blind reading counts loaded holds' memory as unaccounted, so "
                     "nothing shared is granted beside a loaded holder")
    data = {"dir": d, "instance": st.get("instance"), "reading": reading, "unaccounted_mib": U,
            "holds": holds, "queue": queue_order(tickets),
            "pending": [{"kind": k, "id": i, "holder": h, "why": w} for k, i, h, w in ev]}
    return 0, lines, data


def cmd_config(d, cfg, args, origin, ignored):
    lines = [f"{k} = {json.dumps(cfg[k])} ({origin[k]})" for k in DEFAULTS]
    if ignored:
        lines.append("ignored keys in config.json: " + ", ".join(sorted(ignored)))
    return 0, lines, {"config": cfg, "origin": origin, "ignored": ignored}


# ---------------------------------------------------------------- the command line

def parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--dir", help="state dir (default: $GPU_SHARING_DIR, else "
                        "${XDG_STATE_HOME:-$HOME/.local/state}/gpu-sharing)")
    common.add_argument("--json", action="store_true", help="print one JSON object")
    p = argparse.ArgumentParser(prog="gpu_share.py", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init", parents=[common], help="make the state dir, once")

    def req(sp):
        sp.add_argument("--holder", required=True, help="who waits and holds (one entry each)")
        sp.add_argument("--purpose", required=True)
        sp.add_argument("--mode", required=True, choices=("shared", "exclusive"))
        sp.add_argument("--vram", required=True, type=int, help="budget in MiB")
        sp.add_argument("--est-min", required=True, type=float, help="expected minutes")
        sp.add_argument("--job", default="")
        sp.add_argument("--lease", type=int, help="lease in seconds")
        sp.add_argument("--priority", type=int, default=0)
        sp.add_argument("--max-wait", type=float, help="total wait in minutes")
        sp.add_argument("--ttl", type=int, help="ticket TTL in seconds, at most 1800")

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
    s = sub.add_parser("status", parents=[common])
    s.add_argument("--id")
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
        d = resolve_dir(args.dir)
        open_dir(d)
        cfg, origin, ignored = load_config(d)
        if args.cmd == "config":
            return (*cmd_config(d, cfg, args, origin, ignored), js)
        fn = {"request": cmd_request, "acquire": cmd_acquire, "wait": cmd_wait,
              "release": cmd_release, "renew": cmd_renew, "status": cmd_status}[args.cmd]
        return (*fn(d, cfg, args), js)
    except Fail as e:
        return e.code, [e.msg], dict(e.data, error=e.msg), js


def main(argv=None):
    code, lines, data, js = run(sys.argv[1:] if argv is None else argv)
    if js:
        meaning = EXIT.get(code, ("", ""))
        print(json.dumps(dict(data, exit=code, meaning=meaning[0], next=meaning[1]),
                         sort_keys=True))
    else:
        stream = sys.stdout if code in (0, 3, 4) else sys.stderr
        for line in lines:
            print(line, file=stream)
        if code in EXIT and code not in (0, 2) and code < 128:
            print(f"exit {code}: {EXIT[code][0]}; next: {EXIT[code][1]}", file=stream)
    return code


if __name__ == "__main__":
    sys.exit(main())
