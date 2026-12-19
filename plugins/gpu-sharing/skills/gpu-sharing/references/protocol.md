# The gpu-sharing protocol

What `gpu_share.py` keeps, how it decides, and why each decision is safe. The commands and
exit codes are in SKILL.md.

## The state dir

One state dir per GPU device, on a local filesystem of the GPU host, made once by `init`:

| File | What it is |
|---|---|
| `lock` | the flock target; created by `init`, never deleted, replaced or created again |
| `state.json` | `format`, `boot_id`, `instance`, the holds and the tickets; replaced only by a temp file, fsync and rename, under the lock |
| `config.json` | optional, the operator's: the host's values (`assets/config.example.json`) |

The dir is `0700` and must belong to the user running the script. Every command other than
`init` refuses (exit 8) when the dir, `lock` or `state.json` is missing, printing the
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
control characters, since they are printed to agents. This version attaches no PIDs; a hold
with PIDs (from a later version, or a state written by one) is kept until its PIDs can be
judged.

## Locking

Every command that changes the state takes the VRAM reading first, outside the lock (a
subprocess with a 10 s timeout), then runs one **locked section**:

1. block TERM, INT and HUP;
2. open `lock` and take `flock(LOCK_EX)`, bounded at 10 s (exit 8 past it);
3. load the state, sweep, apply the command, run the grant pass, write the state by temp
   file and rename;
4. close the lock, then restore the signal mask: a signal that arrived inside is delivered
   now.

Inside a locked section nothing forks: no subprocess, no reading, no sleep, no wait. A
forked child would inherit the open file and with it the lock. The signal handlers of
`wait` and `acquire` only set a flag; the wait loop sleeps in slices of at most 0.5 s and,
seeing the flag, cancels its ticket (or releases a hold granted to it but not yet reported)
in its own locked section and exits 128+n. Nothing takes the lock from a signal handler.

`status` is read-only: it reads `state.json` without the lock (a rename is atomic) and
reports what the next sweep would do, without doing it.

## Sweep: reclaim needs proof

Run at the start of every locked section:

1. The state's `boot_id` differs from the host's: every hold and ticket is dropped (their
   processes died with the boot), and the last release time (`freed_bt`, a boot-time
   value) is forgotten.
2. A granted hold not claimed within its ticket's TTL (its waiter left): dropped.
3. A hold with no PIDs past `renewed + lease + grace`: dropped only when the reading proves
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
4. A ticket not polled within its TTL: dropped.

Anything not provably dead stays. Expiry is measured on the host's boot-time clock, never
the wall clock.

## The grant pass, strict order

Tickets in order of priority (higher first), then arrival. Walk from the head and stop at
the first ticket that cannot be granted: nothing passes the head, so nothing starves within
a priority.

- an *exclusive* ticket needs no hold at all;
- a *shared* ticket needs no exclusive hold;
- both need the accounting: `Σ(holds' vram) + U + vram_T ≤ total − reserve`, and the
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
hold its caller never saw; its lease (at most one day) bounds that, after which sweep 3
reclaims it on proof or shows it stale.

A ticket larger than `total − reserve` is refused by `request` when the reading works; one
filed while the reading failed is dropped by the first grant pass with a working reading
(event `over-cap`), so it never blocks the queue.

Each locked section in which a hold ends (a release, a reclaim, a signalled waiter's
release) records when, as `freed_bt`. A grant pass whose reading was taken before that time
grants nothing; the next poll reads again. So a release never grants on its own (older)
reading: the waiters' next polls do.

**Why it cannot deadlock:** because the walk stops at a waiting exclusive ticket, an
exclusive request blocks every shared request behind it and the shared holders drain; and a
holder never waits while holding (one entry per holder). So holders wait on nothing,
tickets wait only on holds and tickets ahead of them, and the wait-for graph has no cycle.
Every wait is bounded by its `--timeout` and `--max-wait`.

## Readings

A reading is `used` and `total` (MiB) from `smi_cmd`, and, when readable, the apps list (PID,
MiB) from `apps_cmd`; both default to `nvidia-smi` memory queries for the configured device.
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
grandchildren count against its budget. A process that daemonized away (re-parented to PID
1) is unattributed: conservative.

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

## Soundness

Assumptions: each hold's processes stay within its declared `vram`; memory belonging to no
hold grows only outside the protocol; `reserve ≥ idle_floor` (a config breaking this is
refused).

- **Lock:** every read-modify-write of the state runs under one flock on a file never
  replaced, with signals masked and no fork inside, and writes by temp-and-rename, so every
  decision sees one consistent state.
- **Sighted grants:** attributed memory is some hold's and within its budget, and `U` counts
  all other memory above the floor (listed or not), so `Σ budgets + U + vram_T ≤ total −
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
  holder's (inside its budget) or outside the protocol; memory a holder loaded after the
  reading and left behind when its hold ended is in neither the reading nor any budget, so
  a grant pass whose reading is older than the last hold's end grants nothing. With that,
  the up-to-10 s age loses no bound.
- **Reclaim:** a hold is dropped only on proof (a boot change, an unclaimed grant past its
  TTL, a sighted reading showing no unattributed app, or a blind reading showing the card at
  the floor with no other hold), so a live job's renewed or attached hold is never dropped.
- **Deadlock:** holders never wait (one entry per holder), and tickets wait only on holds
  and tickets ahead in a strict order, so the wait-for graph has no cycle; every wait is
  bounded by its timeout and `--max-wait`.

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
| `grace_s` | 300 | added to the lease before sweep 3 looks (0 to 86400) |
| `ticket_ttl_s` | 120 | how long a ticket lives unpolled (90 to 1800; per ticket with `--ttl`) |
| `poll_s` | 10 | how often a wait polls (0.1 to 3600) |
| `max_wait_min` | 60 | a wait's total bound (1 to 10080) |
| `reserve_mib` | 1024 | kept free on the card; at least `idle_floor_mib` (0 to 16777216) |
| `idle_floor_mib` | 512 | what an idle card uses (0 to 16777216) |
| `measure` | true | take readings; false needs `total_mib` |
| `total_mib` | from the reading | pins the card's size (above `reserve_mib`, up to 16777216) |
| `device` | 0 | the device index the reading commands query (0 to 1023) |
| `smi_cmd`, `apps_cmd` | `nvidia-smi` memory queries | argv lists; `{device}` is filled in |

Out of scope: several GPUs in one state dir (one dir per device), a state dir shared
between hosts, and hosts where the GPU users run as several OS accounts.
