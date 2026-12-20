# The gpu-sharing protocol

What `gpu_share.py` keeps, how it decides, and why each decision is safe. The commands and
exit codes are in SKILL.md.

## The state dir

One state dir per GPU device, on a local filesystem of the GPU host, made once by `init`:

| File | What it is |
|---|---|
| `lock` | the flock target; created by `init`, never deleted, replaced or created again |
| `state.json` | `format`, `boot_id`, `instance`, the holds and the tickets; replaced only by a temp file, fsync and rename, under the lock |
| `config.json` | optional, the operator's: the host's values (`assets/config.example.json`); a regular file, owner-only |
| `runs/` | made by the first `run`: one owner-only log per run, `<hold>.<wrapper PID>.log`, the command's output between a `START` line and an `EXIT <code>` line |
| `out/` | made by the first `run --tag`: one owner-only folder per tag, the job's outputs (`GPU_SHARING_OUT`), read back by `fetch` and never deleted by the script |

The dir is `0700` and must belong to the user running the script, and neither it nor
`config.json` may be group- or world-writable: the config names the commands the script
runs (the reading commands, the probes), so a dir or config that others can write is
refused whole (exit 8; `inspect` says `unknown` and runs nothing from it), judged on the
descriptor actually opened. Every folder above the state dir, up to `/`, must belong to root
or the user and be writable by neither group nor others, except a root-owned sticky folder
such as `/tmp`, in which others cannot rename or replace an entry they do not own. Each
command opens the dir once and opens `state.json`, `config.json` and `lock` relative to that
descriptor, never through a symlink; `state.json.tmp` is unlinked if left over (a planted
symlink included, never followed) and made again exclusively; `init` sets the dir's mode
on the folder it opened (`fchmod`), then judges it as above. `runs/`, `out/` and each tag's
folder are opened the same way, relative to the state dir's descriptor (and each log
relative to `runs/`'s), each refused when it is a symlink, not a folder, another user's or
writable by others (exit 7; a refused `runs/` makes `run` start nothing, release, and exit
70); `fetch` walks a tag through descriptors only, packs folders
and regular files (a symlink, FIFO or device is left out, never opened), refuses a tag
above its bounds when it starts, before writing anything, and cuts files that grow while it
reads to the bounds; a failure part-way exits non-zero and may leave a truncated tar. Every command other than
`init` and `inspect` refuses (exit 8) when the dir, `lock` or `state.json` is missing, printing the
resolved absolute path; it never creates them, so two sessions cannot end up on two locks.
An `init` that fails part-way removes what it made, so it can be run again. A state file that
cannot be parsed, or whose fields do not have their types, is refused (exit 8) with the
first bad entry named, and left untouched. A
state dir on a network mount (`nfs*`, `cifs`, `smb*`, `fuse.sshfs`) is refused: flock and
the boot-time clock are per host. A container on the GPU host may bind-mount the dir (same
kernel, same lock, same clock), with the limits in § Readings.

A **ticket** is a queued request: holder, purpose, job, mode, `vram_mib` (its budget),
priority, `est_min`, lease, TTL and `max_wait`, with the time it was requested and last
polled. A granted ticket becomes a **hold** with the same id, adding when it was granted,
when it was last renewed, whether its waiter has claimed it, the PIDs attached to it, a
`stale` flag and `u_at_grant` (the unaccounted memory at grant, when that reading was
sighted). Holder, purpose and job strings are capped at 120 characters and stripped of
control characters, since they are printed to agents. The PIDs attached to a hold are
described in § Processes.

## Locking

Every command that changes the state takes the VRAM reading first, outside the lock (a
subprocess with a 10 s timeout), then runs one **locked section**:

1. block TERM, INT and HUP;
2. open `lock` and take `flock(LOCK_EX)`, bounded at 10 s (exit 8 past it);
3. load the state, sweep, apply the command, run the grant pass, write the state by temp
   file and rename;
   a command that refuses still writes what its sweep did (only when the sweep changed something), never its own partial changes;
4. close the lock, then restore the signal mask: a signal that arrived inside is delivered
   now.

Inside a locked section nothing forks: no subprocess, no reading, no sleep, no wait. A
forked child would inherit the open file and with it the lock. The signal handlers of
`wait` and `acquire` only set a flag; the wait loop sleeps in slices of at most 0.5 s and,
seeing the flag, cancels its ticket (or releases a hold granted to it but not yet reported)
in its own locked section and exits 128+n. Nothing takes the lock from a signal handler.

`run` never forks with a locked section open: it takes the grant first (one locked
section), then spawns the command (and, with `--detach`, double-forks its wrapper), and only
then takes the lock again to attach the wrapper's and the command's PIDs. Between the grant
and the attach the hold is claimed with a fresh lease, so nothing reclaims it. A forked child
would otherwise inherit the lock and hold it for the job's life. The lock file is also
opened close-on-exec. `kill` signals and waits with no lock at all.

`status` is read-only: it reads `state.json` without the lock (a rename is atomic) and
reports what the next sweep would do, without doing it. `inspect` is read-only the same way and takes no
lock at all (§ Inspect).

## Sweep: reclaim needs proof

Run at the start of every locked section:

1. The state's `boot_id` differs from the host's: every hold and ticket is dropped (their
   processes died with the boot), and the last release time (`freed_bt`, a boot-time
   value) is forgotten.
2. A granted hold not claimed within its ticket's TTL (its waiter left): dropped.
3. A hold with PIDs, every one of them proved dead (§ Processes): dropped, reason
   `pids-dead`. One PID alive or unknown keeps it, whatever its lease says: a hold with a
   live PID never expires by lease.
4. A hold with no PIDs past `renewed + lease + grace`: dropped only when the reading proves
   its job no longer uses the card (§ Readings), else marked **stale**. A stale hold keeps
   blocking exactly as before, and `status` shows it with "lease expired, memory still in
   use: ask the operator". It ends by `release`, by a later sweep that finds the proof, or,
   renewed, it is live again. With measurement off it is always stale.
   - *sighted:* reclaimed when no unattributed app lists more than 256 MiB and the unlisted
     memory is at most `slack_card` (the expired job, if it still used the card, would be an
     unattributed app: a hold with no PIDs attributes nothing);
   - *blind:* reclaimed when no other hold was granted before the reading was taken and
     `used ≤ idle_floor + slack_card`. Holds granted after the reading are left out: they may
     not have loaded yet.
5. A ticket not polled within its TTL: dropped.

Anything not provably dead stays. Expiry is measured on the host's boot-time clock, never
the wall clock.

## The grant pass, strict order

Tickets in order of priority (higher first), then arrival. Walk from the head and stop at
the first ticket that cannot be granted: nothing passes the head, so nothing starves within
a priority. Across priorities, a wait is the operator's design, not a bound. A lower-priority
ticket never runs while a higher-priority one waits, even when it would fit, and nothing ages
it upward: nothing but its own waiter (its `--timeout`, `--max-wait` or TTL) or a release
ends its wait.

**The priority gate.** A job never starts beside a running job of higher priority; a
higher-priority job may start beside lower-priority ones when memory fits. A ticket is not
granted while any hold the gate reads has a strictly higher priority (a hold with no stored
priority counts as 0); the gate reads every hold, server holds included, idle or not. Equal
priority shares when memory fits. A gated ticket at the head stops the walk like any head,
and the head's reason names the gating hold: `a higher-priority hold is running (<id>,
<holder>): starts when it ends`.

A ticket's `behind N higher-priority tickets` line (in `status` and a timed-out wait)
counts the tickets ahead of it with a strictly higher priority, and gains `and M
higher-priority holds running` when M holds of a strictly higher priority run (`behind M
higher-priority holds running` alone when N is 0); `status` also prints, under each gated
ticket, `gated:` and the gate's sentence.

- an *exclusive* ticket needs no hold at all, and a *clean* one (`--clean`) also a card that
  passes `inspect`'s idle test (§ Clean slots);
- a *shared* ticket needs no exclusive hold;
- after those, the gate: no hold of a strictly higher priority (above);
- both need the accounting: `Σ(holds' charges) + U + vram_T ≤ total − reserve`, where a
  hold's charge is `max(vram, its attributed use)` on a sighted reading and its `vram` on a
  blind or unmeasured one (blind, `U` already counts every hold's use); and the
  measured guard: `max(0, used − idle_floor) + Σ(this pass's grants) + vram_T ≤ total −
  reserve` (the floor counted once, inside the reserve);
- a ticket whose holder already holds is skipped and reported, never granted.

`request` refuses (exit 7) a holder that already has a hold or a ticket, and a `--vram`
above `total − reserve`, which could never be granted. A ticket granted by `request` itself
is claimed at once; one granted while its waiter sleeps is claimed by that waiter's next
locked section, which decides grant or timeout in one step: a grant made just before the
timeout is seen and claimed, never cancelled. A waiter signalled in the section that
granted or claimed its hold releases it before exiting, since it never reported the grant;
a hold already claimed before that wait is kept. A signal in the instant after the
command's last locked section and before it prints its answer can still leave a claimed
hold its caller never saw; its lease (at most one day) bounds that, after which sweep 4
reclaims it on proof or shows it stale.

A ticket larger than `total − reserve` is refused by `request` when the reading works; one
filed while the reading failed is dropped by the first grant pass with a working reading
(event `over-cap`), so it never blocks the queue.

`shrink` lowers a hold's budget to a whole number of MiB, never raises it (exit 7; the same
value changes nothing), and runs a grant pass in the same locked section, so what now fits
is granted at once. A hold whose processes are seen using more than its new budget still
counts at that use.

Each locked section in which a hold ends (a release, a reclaim, a signalled waiter's
release) records when, as `freed_bt`. A grant pass whose reading was taken before that time
grants nothing; the next poll reads again. So a release never grants on its own (older)
reading: the waiters' next polls do.

**Why it cannot deadlock:** because the walk stops at a waiting exclusive ticket, an
exclusive request blocks every shared request behind it and the shared holders drain; and a
holder never waits while holding (one entry per holder). So holders wait on nothing,
tickets wait only on holds and tickets ahead of them, and the wait-for graph has no cycle.
The gate keeps it acyclic: a gated ticket waits on a hold, and holders never wait.
Every wait is bounded by its `--timeout` and `--max-wait`.

## Readings

A reading is `used` and `total` (MiB) from `smi_cmd`, and, when readable, the apps list (PID,
MiB) from `apps_cmd`; both default to `nvidia-smi` memory queries for the configured device.
Each command's first word is an absolute path or a bare name. A bare name, such as the
default `nvidia-smi`, is looked up on the script's `PATH` once, before it runs, and only
an absolute hit counts (a relative `PATH` entry, such as `.`, is refused: the hit would
depend on the working folder); a relative path is refused. The file found is then held to
the probes' rule (§ Inspect, **Probes**: the real file, the folders above it, the folders
each symlink on the way sits in, its `#!` interpreter) and that checked file runs, never
the name looked up again. A refused `smi_cmd` is a failed reading, run never; a refused
`apps_cmd` leaves the reading blind. When the interpreter or `nvidia-smi` itself belongs to
a third account (neither root nor the user), or sits in a folder others can write, copy it
into a folder of your own (`0700` or `0755`) and name that copy, or set `measure: false`
(and pin `total_mib`). A program of the user's or root's that the user cannot read is
accepted as the probes' rule says, with a reading note; it needs no copy.
A reading command that outlives its 10 s timeout is killed with its process group, and the
caller gives up after a further second. A total at or below the reserve counts as a failed
reading. Memory only: utilisation is never read, because an idle card has been seen reading full
utilisation with nothing running. A reading that fails or cannot be parsed grants nothing
(fail closed) and says why. `measure: false` in the config turns readings off for a host
without one: the config must then pin `total_mib`, `U` is 0, every grant says
`unmeasured`, and an expired no-PID hold is always stale.

A reading is **sighted** when the script runs in the host's initial PID namespace, the apps
list is readable, and the listed memory covers `used − idle_floor − slack_card`; otherwise it
is **blind** (inside a container the list is empty or missing). `slack_card =
max(256 MiB, 5 % of total)`.

**Attribution (sighted).** A listed app belongs to hold H when the app, or an ancestor on its
parent chain (`PPid:` in `/proc/<pid>/status`, at most 64 steps), is one of H's attached
PIDs, compared by PID and start time (`stat` field 22). So a job's children and
grandchildren count as its hold's. A hold's attributed use is the sum of the listed MiB of
its apps, and the hold counts at the larger of its budget and that use (§ The grant pass):
a hold over its budget takes that much room from everyone. A process that daemonized away
(re-parented to PID 1) is unattributed: conservative.

**U, the memory no hold accounts for:**

- *sighted:* `U = Σ(listed MiB of unattributed apps) + max(0, used − idle_floor − Σ(listed
  MiB of all apps))`: the second term counts memory the list does not show;
- *blind:* `U = max(0, used − idle_floor)`: every hold's own memory included.

Blind, beside a loaded holder, the accounting counts that holder twice (its budget and `U`),
so a shared request is refused; on a quiet card it passes. That is why co-running beside a
loaded job needs every caller in the host's PID namespace.

**App servers.** An app server a holder renders through is not below the holder's PIDs, so
its memory is unattributed: always in sighted `U`, its resident base included. While the
borrower holds, its render memory is counted twice (budget and `U`): conservative, for the
length of the hold.

The reading is taken before the lock, so it is up to 10 s old when a grant uses it. There is
no leak state in any mode: each reading's `U` counts whatever is on the card now.

## Clean slots

`--clean` is a clean-measurement exclusive slot (it needs `--mode exclusive`): besides
having no hold beside it, it is granted only on a card that passes the idle test `inspect`
uses, one function for both: `used ≤ idle_floor + slack_card` and, on a sighted reading, no
listed app above 256 MiB. While a hold remains it waits at the head like any exclusive
ticket. With no hold left, a card that still fails the idle test holds memory nothing in the
protocol will free, so the clean ticket is ended at once (exit 7, "the card is not idle with
no holds: free the resident app (see inspect)", event `dropped`, the reason kept in the
state's `ended` list for its waiter) rather than holding the queue for its whole
`--max-wait`; only within 60 s of the last hold's end does it wait instead, while that
hold's memory may still be leaving. With `measure: false` there is no reading, and `request`
refuses it (exit 7). The hold carries `clean: true`, which `status` shows. The state is
written as format 2, so an older script refuses it (exit 9) instead of granting a clean
ticket as a plain one.

## Release verification

Report-only, in every mode. `release` takes a reading just before its locked section, ends
the hold there, closes the lock, and only then polls, every 2 s up to `--verify-timeout`
(default `verify_timeout_s`, 60 s), re-reading the card and the state on each poll, with no
lock. Which test applies is fixed from the reading before the release and the hold set
then:

- **sighted, and the apps attributed to H (by ancestry) listed more than `slack_H`:** freed
  when each of those apps, by PID and start time, lists at most `slack_H` or is gone;
  `slack_H = max(256 MiB, 5 % of H's vram)`;
- **sighted otherwise** (H rendered through an app server, or its job ran outside its
  attached PIDs): freed when a sighted reading's `U ≤ u_at_grant + slack_H`, `u_at_grant`
  being H's `U` at its grant on a sighted reading, plus the vram of holds granted after
  the release (they may load before attaching their PIDs); with none, the blind rule;
- **blind:** `expected = min(vram_H, max(0, used_before − Σ(other holds' vram) −
  idle_floor))`; freed when `used_now ≤ used_before − 0.9·expected + Σ(vram of holds granted
  after the release)`, so a hold granted while the poll runs does not turn a real drop into
  a failure.

Exit 0 when freed; exit 6 otherwise, with what it still sees (sighted: PID, name, MiB) and
"free it at the app level". **Nothing is recorded** either way: the next reading's `U`
counts whatever is still on the card. With measurement off, or when the reading before the
release failed, the release says it was not verified and exits 0. The exit code is advice:
when other apps grow or shrink during the poll it can be wrong either way, and no grant
depends on it. `run` ends its hold without verification: its exit code is the command's.

## Inspect

`inspect` reports what is on the card and whether it is idle. It takes one reading,
reads `state.json` without the lock when it exists, runs the host's probes, and prints:
the view (state dir and instance, or that there is none; the reading's mode and, when
blind, why: outside the host's initial PID namespace, the apps list unreadable, or the
listed memory below `used − idle_floor − slack_card`); each listed app with its PID, name,
MiB and the hold it belongs to by ancestry, or `unattributed`; the memory the list does not
show; when blind, what cannot be seen; the holds with their PIDs (alive, dead, unknown) and
the tickets, with a note that a granted hold may load at any time; each probe's result; and
the verdict with its evidence. It never takes the lock, writes nothing, creates nothing (it
runs before `init` and says there is no state), and exits 0 whatever the verdict: no script
should branch on idleness, since only a grant lets GPU work start.

**Verdicts.** An app *holds memory* above 256 MiB; `slack_card = max(256 MiB, 5 % of
total)`. The idle test is the one a clean slot is granted on.

- **`idle`:** `used ≤ idle_floor + slack_card` and, on a sighted reading, no listed app
  above 256 MiB. Blind, the same memory test, with the evidence "memory only; processes not
  visible".
- **`idle-resident`** (sighted only): every listed app above 256 MiB is covered by a probe
  that reported `idle`, and the memory above the floor outside those apps is at most
  `slack_card`. The evidence names each app and its probe.
- **`busy`:** a probe reported `busy`; or a listed app above 256 MiB that no probe covers;
  or memory above the floor that no idle-probed app holds beyond `slack_card`; or, blind,
  `used` above `idle_floor + slack_card` ("memory in use; owner not visible").
- **`unknown`:** the reading failed, `measure` is false, or the config or state dir cannot
  be used; or a probe covering a resident app timed out or failed: it never counts as idle.

**Probes.** Declared in `config.json` as `probes`, at most 16, each `{name, cmd, pid_file,
timeout_s}`: `cmd` an argv list whose first word is an absolute path, run with no shell,
stdin from `/dev/null`, in its own session, killed with its group at `timeout_s` (default
5, at most 60); exit 0 is `idle`, 1 `busy`, anything else, a timeout or a failed start
`unknown`. All the probes of one `inspect` share 60 s: past it, the rest are not run and
are `unknown`. A probe's program (`cmd[0]`) is resolved through every symlink, by one walk
whose end is the file judged and run (never a second resolution), and the real
file must be a regular file owned by the user or root and writable by neither group nor
others, and so must every folder above it up to `/` (the sticky `/tmp` rule above). The
same folder rule holds for every place a symlink sits on the way there, `cmd[0]`'s own
folders among them (whoever can write the folder a link sits in can point it elsewhere),
and each link must itself belong to the user or root (a link another user made in a
root-owned sticky folder such as `/tmp` is theirs to repoint; the script reads links
itself, so the kernel's `protected_symlinks` does not apply); at most 40 links are
followed. A script's interpreter is held to the same rule: the
first word of its `#!` line must be an absolute path, and that program is checked as
above, its own `#!` too, at most 4 deep; the name runs to the first space, tab, NUL or
end of line, as the kernel reads it. One rule covers a program the script cannot read:
when its mode bits deny the user read (an exec-only file of the user's or root's, in
trusted folders), it is accepted and its evidence says its `#!` line went unchecked (the
kernel reads that line without read permission); a read that fails for any other reason,
such as a security module's denial or an I/O error, is refused. An
interpreter that looks its program up again, such as `/usr/bin/env python3`, is checked
only as itself; the program it finds on `PATH` is not, so name the interpreter by its
absolute path. A script passed to an interpreter as an argument
(`cmd: [<python>, <script>]`) is only an argument and is not checked: make the script
`cmd[0]`, with its `#!` line. Not checked at all: `binfmt_misc` handlers, and a program's
dynamic loader and the libraries it loads. A program that fails any of this is refused,
not run, and `unknown`. The probe then runs that checked real file, never `cmd[0]` looked
up again, so a symlink swapped after the check changes nothing. Its
first output line (capped, control characters stripped) is shown; at most 4096 bytes of
output are kept. A probe covers an app only through its `pid_file`: the PID it holds and
every app below it, and only when the file is no older than that process (an older file is
stale and vouches for nothing) and belongs to the user or root, writable by neither group
nor others; it is opened without following a symlink at its own name, and the folders
above it, and those each symlink on the way sits in, follow the program's folder rule; a
walk of its path that ends anywhere but the file opened (a link changed between the two)
vouches for nothing. A probe with no `pid_file`, or one that cannot be read,
covers nothing and is shown as evidence only. Probes come only from an owner-only
`config.json` (§ The state dir). `--no-probe` runs none. The contract and an example
are in `integration.md` § Probes.

Utilisation is not read, not shown and not evidence: an idle card has been seen reading full
utilisation at low memory.

**Blind limits, stated.** Inside a container the apps on the card cannot be seen, so memory
in use cannot be assigned to a process or a hold; the output says so and names the fix: run
`inspect` in the GPU host's PID namespace, on the host itself.

## Soundness

Assumptions: a hold's attributed memory above its budget is counted at each sighted reading;
memory a hold adds above its budget after the reading is covered only by the next reading;
memory belonging to no hold grows only outside the protocol; `reserve ≥ idle_floor` (a
config breaking this is refused).

- **Lock:** every read-modify-write of the state runs under one flock on a file never
  replaced, with signals masked and no fork inside, and writes by temp-and-rename, so every
  decision sees one consistent state.
- **Sighted grants:** attributed memory is some hold's and within its charge, and `U` counts
  all other memory above the floor (listed or not), so `Σ charges + U + vram_T ≤ total −
  reserve` bounds the card's use after the grant by its total, the floor covered by the
  reserve.
- **Blind grants:** `U = used − floor` is at least all memory above the floor that belongs to
  no hold (hold memory is ≥ 0), so the same inequality bounds the card, at the price of
  counting holds' loaded memory twice.
- **Mixed callers:** each grant is decided by one caller's reading under the lock, and each
  mode's `U` is an upper bound on non-hold memory, so a sighted and a blind caller can
  alternate without either making the other's bound false.
- **Measured guard:** `used ≤ idle_floor + (used − idle_floor)`, so the guard bounds the
  card's use after the grant by `total − reserve + idle_floor ≤ total`; the floor is counted
  once, in the reserve, and a request of exactly `total − reserve` fits an idle card.
- **Reading age:** memory that appears between the reading and the lock is a live
  holder's (inside its budget, or above it and counted from the next reading, as the first
  assumption says) or outside the protocol; memory a holder loaded after the
  reading and left behind when its hold ended is in neither the reading nor any budget, so
  a grant pass whose reading is older than the last hold's end grants nothing. With that,
  the up-to-10 s age loses no bound.
- **Reclaim:** a hold is dropped only on proof (its PIDs dead by start time and `NSpid`
  tail, a boot change, an unclaimed grant past its TTL, a sighted reading showing no
  unattributed app, or a blind reading showing the card at the floor with no other hold), so
  a live job's renewed or attached hold is never dropped.
- **Deadlock:** holders never wait (one entry per holder), and tickets wait only on holds
  and tickets ahead in a strict order, so the wait-for graph has no cycle; every wait is
  bounded by its timeout and `--max-wait`.

## Processes

`attach` (and `run`) records, for each PID, as the recording process sees it:

| Field | What it is |
|---|---|
| `pid` | the PID in the recorder's PID namespace |
| `start_ticks` | field 22 of `/proc/<pid>/stat`, fixed for the process's life |
| `argv_sha256` | the SHA-256 of `/proc/<pid>/cmdline`; the command line itself is never stored, since it can carry secrets |
| `argv0` | the base name of its first word, for display |
| `pidns` | the recorder's own PID namespace (`/proc/self/ns/pid`) |
| `nspid` | the target's `NSpid` list as the recorder sees it: its PID in the recorder's namespace, then in each namespace nested below, down to its own |
| `target_ns` | the target's own PID namespace (`/proc/<pid>/ns/pid`), for `kill` |
| `host_pid` | the same as `pid` when the recorder runs in the host's initial PID namespace, else empty |

Attach the job's own long-lived process, never a shell or launcher that exits before the
job does: the hold lives only as long as one of its PIDs. A PID is refused when it is not
running, when it is the host's PID 1, when it is already
attached to another hold, or when the hold would carry more than 64.

**Alive, dead or unknown.** A record made in the checker's own namespace is alive when
`/proc/<pid>` exists, has the recorded start time, and still runs: a zombie is dead only when
its `Threads:` count is 1 or less (a process whose main thread exited while other threads run
shows as a zombie and is alive). Otherwise it is dead (a reused PID has another start time).
Only a missing entry (`ENOENT`, `ESRCH`) proves a process gone; an entry that is there but
cannot be read makes the record unknown. Each sweep drops the dead records from a hold that
still has a live or unknown PID, so crashed wrappers of `run --id` never pile up.

A record made in another namespace is judged only from the host's initial PID namespace,
with `/proc` not mounted `hidepid`: the host's processes are scanned for one whose `NSpid`
list ends in the recorded list and whose start time is the recorded one. A match is alive at
that host PID; no match anywhere is dead, unless some process's entry could not be read,
which makes it unknown. From anywhere else, or under `hidepid` (which may hide a live
process), the record is unknown: it keeps the hold and goes to the operator.

**Why no match proves death.** A process's `NSpid` entries and start time are fixed for its
life, and the host sees its whole list, which ends in exactly the entries the recorder saw,
however deep the recorder or the target sits; so a live recorded process always matches. A
wrong match needs another process with the same tail and the same start tick, and can only
make a dead PID look alive: the safe direction. Matching only the last entry would not do: a
target nested below the recorder's namespace ends in its innermost PID, not the one the
recorder saw.

**Attribution** (§ Readings) uses the PID each live record resolves to, so a job started
inside a container on the GPU host counts as its hold's when a host-side caller decides.

**`run`.** Without `--id`, it acquires, starts the command in a new session with stdin from
`/dev/null` and its output to its log, attaches its own PID and the command's, forwards TERM,
INT and HUP to the command's process group, and when the command ends, or the wrapper fails,
releases the hold in a `finally` and appends `EXIT <code>` (a signal as 128+n). With `--id
H` it attaches and at the end detaches its two PIDs, and never releases H: the series driver
that owns H releases it. A SIGKILL or an OOM kill of the wrapper runs nothing: the command's
PID keeps the hold while it runs, and when both are gone the next command reclaims it. A
command that ends before it could be attached leaves only the wrapper's PID to attach.

**Overtime.** Past `granted + est_min` a hold is overtime; from max(10 min, 25 % of
`est_min`) over it is breakable. `status`, every wait and `renew` say so; nothing ends by it.

**`break`** drops a hold only on `--operator-approved`, and refuses while any recorded PID is
alive or unknown, naming them, the holder to contact and the recovery order
(`references/recovery.md`); under the lock it reads no run log. A run log is read only when
it is a regular file, opened without blocking, so a FIFO planted at its path never stalls
`status`. Its use is the stale hold that no sweep can prove gone.

**`kill`** signals one recorded PID, only on `--operator-approved`, and refuses a state
written before the host's last boot (its PIDs died with that boot): it resolves the record
(refusing a dead or unknown one), opens a pidfd on the PID, then checks through `/proc` that
the start time, the command-line digest and the PID namespace still match the record
(refusing when the namespace cannot be read), and signals through the pidfd, so a PID reused
between the check and the signal is never hit. It then waits up to `--wait` seconds (at most
30) and reports `gone` or `STILL RUNNING`; it never escalates, and never signals a group or a
pattern. A kernel without pidfd refuses.

## Clocks

Clients pass durations (`--lease`, `--est-min`, `--timeout`, `--max-wait`, `--ttl`), never
clock times. The host applies them on its boot-time clock (`CLOCK_BOOTTIME`), so neither a
client's clock skew nor a step of the host's wall clock can expire or extend a lease. A state
written under another boot id is dead (sweep 1). Output shows host times as
`HH:MM host time (in N min)`, so a reader elsewhere reads the relative form. Not supported: a
container with its own time namespace, whose boot-time clock is offset.

## Defaults

Each is overridden by a key in the host's `config.json`. Every numeric key must be a finite
number in its range, or every command refuses the config (exit 8).

| Key | Default | What it is |
|---|---|---|
| `lease_s` | 600 | a hold's lease, renewed by `renew` (1 to 86400) |
| `grace_s` | 300 | added to the lease before sweep 4 looks (0 to 86400) |
| `ticket_ttl_s` | 120 | how long a ticket lives unpolled (90 to 1800; per ticket with `--ttl`) |
| `poll_s` | 10 | how often a wait polls (0.1 to 3600) |
| `max_wait_min` | 60 | a wait's total bound (1 to 10080) |
| `reserve_mib` | 1024 | kept free on the card; at least `idle_floor_mib` (0 to 16777216) |
| `idle_floor_mib` | 512 | what an idle card uses (0 to 16777216) |
| `measure` | true | take readings; false needs `total_mib` |
| `total_mib` | from the reading | pins the card's size (above `reserve_mib`, up to 16777216) |
| `device` | 0 | the device index the reading commands query (0 to 1023) |
| `verify_timeout_s` | 60 | how long `release` watches the memory leave (0 to 3600) |
| `probes` | none | `inspect`'s probes (§ Inspect): at most 16, each timeout above 0 and at most 60 s |
| `smi_cmd`, `apps_cmd` | `nvidia-smi` memory queries | argv lists; `{device}` is filled in; the first word an absolute path or a bare name found on `PATH`, held to the probes' folder rule (§ Readings) |

Out of scope: several GPUs in one state dir (one dir per device), a state dir shared
between hosts, and hosts where the GPU users run as several OS accounts.
