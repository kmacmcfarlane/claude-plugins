---
name: gpu-sharing
description: Share one GPU host between agent sessions through a leased lock and a strict-order queue — request, wait for, renew and release shared or exclusive GPU slots with VRAM budgets and bounded waits, run on the GPU host, never handed over by chat. Use before starting GPU work on a host other sessions also use (a training run, an LLM server, image renders), when the user says "GPU slot", "wait for the GPU", "is the GPU free", "is the GPU idle", "what is on the GPU", "take the GPU", "release the GPU", "gpu-sharing", or when a peer offers the card in a message. Not for picking hardware, or for a GPU only this session uses.
---

# gpu-sharing: one GPU host, several agent sessions

Several sessions share one GPU host. Instead of handing the card over by chat, each runs
`gpu_share.py` **on the GPU host**: it keeps one state file there, guarded by a lock, with
the holds (shared or exclusive, each with a VRAM budget, an expected end and a lease) and a
queue in strict order. A waiter polls the state with a timeout and ends with the operator;
nobody waits on a message. The model, the accounting and why it is sound are in
`references/protocol.md`.

**Plugin root:** `${CLAUDE_PLUGIN_ROOT}`. Loading this skill fills in that absolute path; a
reference file read with a tool is not filled in, and the Bash tool's environment does not
carry the variable (https://code.claude.com/docs/en/plugins-reference § Environment
variables). The commands below run the script by that path; never run
`scripts/gpu_share.py` from the working directory, which is the checkout and may hold a file
of that name.

## Important

1. Start GPU work only under a grant you hold: exit 0 from `request`, `wait` or `acquire`, or inside `run`. Never on an ETA, a chat message, or a quiet `nvidia-smi`.
2. Every wait is bounded: `--timeout` on each call, `--max-wait` overall; past it, ask the operator with the status lines. Never wait on a chat message.
3. Never request while you hold, except one ticket that names every hold you have with `--after` or `--after-ok` (§ Dependencies); never wait on it while you hold. Otherwise one entry, a hold or a ticket, per `--holder`.
4. Release on every way your work ends: use `run`, or release in the EXIT trap of the shell that runs the work. Attach your job's PID for any job longer than one lease: the job's own long-lived process (`$!` of the backgrounded job, a unit's MainPID), never a shell or launcher that exits before the job does (`run` does it for you); renew a hold with no PIDs within each lease.
5. Kills and breaks of someone else's hold are the operator's decision; only by `kill` (a recorded PID, checked exactly) and `break`, each with `--operator-approved` after the operator's yes in this conversation; never `pkill`, `pgrep -f` or `killall`; never edit a running script.

## Setup, once per GPU host

The operator runs `init` on the GPU host; every other command refuses a missing state dir
rather than make one, so two sessions can never use two locks by accident.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/gpu-sharing/scripts/gpu_share.py" init
```

The state dir is `--dir`, else `GPU_SHARING_DIR`, else
`${XDG_STATE_HOME:-$HOME/.local/state}/gpu-sharing`, on a local filesystem of the GPU host
(a network mount is refused). The dir and its `config.json` must be the user's own and
writable by no one else, and so must every folder above the dir, or every command
refuses them: write `config.json` under `umask 077`, or as a new file renamed into place,
never written and then chmod'ed. An optional `config.json` there sets the host's values;
`assets/config.example.json` shows every key with its default. `config show` prints the
values in force and where each came from. `status` prints the state dir and its instance
id first, so sessions can check they share one protocol.

## Commands

Every command takes `--dir` and `--json` (one JSON object, with `exit`, `meaning` and
`next`; put `--json` before `run`'s `--`). Durations are given as lengths, never clock
times: the host's boot-time clock decides every lease and wait. Every number must be finite
and in range, or the command exits 2: `--est-min`, `--max-wait` and `--timeout` up to one
week, `--lease` 1 s to one day, `--ttl` 90 to 1800 s, `--poll` 0.1 to 3600 s, `--priority`
-100 to 100, `--vram` 0 or more and never above what the card can grant, `--pid` 1 to
4194304 (at most 64 on a hold), `kill`'s `--wait` 0 to 30 s, and `release`'s
`--verify-timeout` 0 to 3600 s. A ticket filed while the
reading fails that turns out larger than the card can grant is dropped at the next working
reading (its wait exits 5), so it never holds the queue.

| Command | Does |
|---|---|
| `init` | makes the state dir, its lock file and an empty state, once |
| `request --holder S --purpose P --mode shared\|exclusive --vram MIB --est-min M [--job J] [--lease S] [--priority N] [--max-wait M] [--ttl S] [--clean] [--after ID…] [--after-ok ID…] [--preemptible] [--preempt] [--cost-note T]` | queues a ticket and runs the grant pass: exit 0 `GRANTED` (the hold is yours), or exit 3 with the ticket id; `--clean` (with `--mode exclusive`) is a clean-measurement slot, granted only on a card `inspect` would call idle, and ended (exit 7) when no hold is left and the card still is not; `--after` and `--after-ok` place it only once other entries have ended (§ Dependencies); `--preemptible`, `--preempt` and `--cost-note` are in § Yielding at a break |
| `wait --ticket T --timeout S [--poll S] [--ttl S]` | polls until the ticket is granted (exit 0), the timeout passes (exit 3, ticket kept) or `--max-wait` does (exit 4, ticket cancelled); asking again about a hold already granted to T exits 0 |
| `acquire <request options> --timeout S [--poll S] [--keep-ticket]` | `request` then `wait`; at the timeout it cancels its ticket unless `--keep-ticket` |
| `renew --id H \| --holder S` | the lease heartbeat; exit 12 when the hold is gone; exit 10 or 11 (the lease renewed) when the ticket at the head of the queue asks you to yield (§ Yielding at a break); it also claims a hold granted to you that no wait has claimed yet |
| `release --id H \| --ticket T \| --holder S [--outcome ok\|failed] [--verify-timeout S]` | ends the hold, or cancels the ticket; `--outcome` records how the hold's work ended, for tickets filed `--after-ok` it (default `released`); `--holder` with no entry exits 0, and so does an id that has already ended; after ending a hold it watches the hold's memory leave the card (default 60 s) and exits 6 when it does not: report only, the release stands |
| `cancel ID [--unreported]` | cancels your ticket, or releases a hold whose grant was never reported to you (one no wait has claimed; a claimed one only with `--unreported`); a hold you were told of exits 7 (`release` it); an id that has already ended exits 0 |
| `attach --id H \| --holder S --pid P…` | records each PID on your hold (start time, a digest of its command line, its namespaces); a hold with a live PID never expires by lease |
| `detach --id H \| --holder S --pid P…` | removes those PIDs and renews the lease; `--holder` with no hold exits 0 |
| `extend --id H \| --holder S --est-min M` | moves your expected end to M minutes from now |
| `shrink --id H \| --holder S --vram MIB` | lowers your hold's budget (a raise exits 7; the same value changes nothing), renews its lease when it lowers the budget, and grants what now fits; prints the new budget and what the hold counts |
| `run <acquire options> [--detach] -- CMD…` | acquires, starts CMD with its output in the state dir's `runs/`, attaches itself and CMD, and releases on any exit, with outcome `ok` when CMD exits 0 and `failed` otherwise (an `EXIT <code>` line ends the log); `--detach` returns once CMD runs and is attached, printing the hold, the wrapper PID and the log |
| `run --id H [--detach] -- CMD…` | the same under a hold you already have: it detaches its PIDs at the end and never releases H |
| `run … --tag T -- CMD…` | also makes the state dir's `out/T/` (owner-only) before taking any hold, and gives CMD its path in `GPU_SHARING_OUT`, for the job's outputs |
| `fetch --tag T [--max-mib N]` | writes `out/T/` to stdout as a tar whose top entry is `T/`: folders and regular files only, at most 10000 entries, 32 deep and `--max-mib` (default 1024, at most 16384), refused whole when larger; no lock |
| `break --id H \| --holder S --operator-approved --reason R` | drops a hold no sweep can (a stale one); refused while any recorded PID is alive or not provably dead |
| `kill --id H \| --holder S --pid P --operator-approved [--signal TERM\|KILL] [--wait S]` | signals one recorded PID after checking its start time, command-line digest and PID namespace, through a pidfd; waits up to `--wait` and says `gone` or `STILL RUNNING`; never escalates |
| `status [--id ID]` | the reading, holds (each PID alive, dead or unknown, a run's log and EXIT line, and `counts N MiB` when measured above its budget), queue, overtime, the holds asked to yield and a head no yield can serve (§ Yielding at a break), each backfilled hold (`backfilled ahead of <id>`, and `backfill overran: delays <id>` once it runs past its promise), and what the next command would reclaim, read-only; `--id` shows one entry while it lives, then how it ended (its outcome, and why when it ended under its waiter), or `absent` (exit 5) |
| `inspect [--no-probe]` | what is loaded on the card, which hold each app belongs to, the holds and the queue, the host's probes, and a verdict (`idle`, `idle-resident`, `busy` or `unknown`) with its evidence; read-only, takes no lock, runs before `init`, always exits 0 |
| `config show` | the values in force and their source |

A typical slot is one `run`: it acquires, runs the job, and releases whatever happens to it.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/gpu-sharing/scripts/gpu_share.py" run --holder <you> --purpose "<what for>" --mode exclusive --vram <MiB> --est-min <minutes> --timeout 300 -- <command> <args>
```

Once the command has started, `run` exits with the command's own exit code (a signal as
128+n), and with `--json` it says `"ran": true`; before that, the codes below apply and
nothing was started. TERM, INT and HUP sent to `run` go to the command's process group. A
job that outlives the tool call runs with `--detach`: watch the wrapper PID it prints and
the `EXIT` line of its log, never only a marker the job writes when it succeeds.

Without `run`, the slot is three steps: start the job only after the first exits 0, then
attach the job's own process, and free the memory at the app level (unload the model, the
server's free call, or stop the server) before the release:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/gpu-sharing/scripts/gpu_share.py" acquire --holder <you> --purpose "<what for>" --mode exclusive --vram <MiB> --est-min <minutes> --timeout 300
python3 "${CLAUDE_PLUGIN_ROOT}/skills/gpu-sharing/scripts/gpu_share.py" attach --holder <you> --pid <the job's own long-lived PID>
python3 "${CLAUDE_PLUGIN_ROOT}/skills/gpu-sharing/scripts/gpu_share.py" release --holder <you>
```

Attach the job's own long-lived process (`$!` of the backgrounded job, a unit's MainPID),
never a shell or launcher that exits before the job does: a hold whose PIDs have all exited
is reclaimed while the job may still run. The job's children and grandchildren are then
counted as your hold's, wherever they sit below it, and the hold lives exactly as long
as one of its PIDs does; when they have all exited, the next command reclaims it. A hold
with no PIDs
lives by its lease: renew within each lease (default 10 min); past its lease plus grace it is
reclaimed only on proof that its memory is gone, and otherwise shown as stale to the
operator. Read the queue at any time:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/gpu-sharing/scripts/gpu_share.py" status
```

`--holder` is the identity that waits and holds: one entry each (a holder may also file one
ticket after its own holds, § Dependencies). Two jobs that wait
independently use two names. Each entry gets an id, `g-` and 16 hex digits; an id of 8 hex
digits names an entry an older script made, and is still accepted wherever an id is named.
At most 256 tickets wait at once: a request past that exits 7 (`the queue is full`): wait
and try again. At most 256 holds run at once; past that nothing more is granted until one
ends. `--vram` is the job's budget: what it may use at its peak, an
LLM server's whole reservation included. A hold counts at the larger of its budget and the
memory its processes are seen using; lower your budget with `shrink` when you know you need
less. `--est-min` is shown to the queue as your expected end; it is information for others,
never permission.

## Exit codes

| Exit | Meaning | Next step |
|---|---|---|
| 0 | done; granted | - |
| 2 | usage error | - |
| 3 | not granted yet; still queued (`acquire` cancels its ticket unless `--keep-ticket`) | re-run `wait --ticket T` within the ticket's TTL, or back off |
| 4 | total wait (`--max-wait`) reached; ticket cancelled | ask the operator, with the holders and queue shown |
| 5 | unknown ticket or hold (expired, reclaimed, released or cancelled) | do not start or keep GPU work under it |
| 6 | released, but the memory did not drop (report only: the release stands, nothing recorded) | free it at the app level; the operator if it stays |
| 7 | refused by a rule | the rule's sentence |
| 8 | state dir missing, unusable or not writable, config refused, or the lock not taken in 10 s | fail closed; the operator |
| 9 | the state was written by a newer format | update the plugin |
| 10 | renew: a ticket waits behind you and could run if you yielded | release at your next safe break if your run allows |
| 11 | renew: a ticket asks you to yield, and you are preemptible (a higher-priority ticket with `--preempt`, or the ticket you were backfilled ahead of) | release at your next safe break |
| 12 | renew: your hold is gone | stop starting GPU work under it; it was reclaimed or released |
| 13 | a dependency ended without success; ticket ended | check the dependency's outcome; file again if wanted |

A timed-out wait prints each holder, its purpose and mode, its expected end in host time
and minutes from now, the queue and your place in it, and `behind N higher-priority
tickets` when tickets of a higher priority wait ahead of yours, with `and M higher-priority
holds running` when holds of a higher priority run (`status` prints the same line under each
such ticket, and names the hold that gates it).

Priority is strict: a lower-priority ticket never runs while a higher-priority one waits,
even when it would fit. Nothing ages it upward: your `--timeout` (each call) and `--max-wait`
(overall) bound such a wait.

A small job of the waiting head's priority may run ahead of it (backfill) when the head waits
for memory, the job fits now, and it is `--preemptible` or its `--est-min` ends before the
head is expected to start; never once the head has waited `backfill_stop_min` (default 30),
and never past an exclusive hold or a head held back by a higher-priority hold
(`references/protocol.md` § Backfill). A backfilled job that runs past its promise is
flagged in `status` and warned at `renew`; nothing is stopped.

## Waiting long

A ticket lives while it is polled within its TTL (default 120 s; 90 to 1800 s with
`--ttl`), and `--max-wait` (default 60 min) bounds the whole wait. `request` warns when
`--max-wait` ends before the queue ahead is expected to clear. For a gap between long runs,
request with a `--max-wait` above that expected time plus your margin and a `--ttl` of a few
minutes, then either run one `wait --ticket T --timeout <long>` in the background (an
attended session, watching its exit code), or re-run `wait --ticket T --timeout <short>` in a
loop with each call under the tool call's own timeout and `--ttl` above the gap between
calls (an unattended session, whose background commands the harness stops at a time limit:
https://code.claude.com/docs/en/tools-reference#time-limit-for-background-commands). Keep a
foreground `wait --timeout` below the tool call's own timeout. A wait never sleeps longer
than half its ticket's TTL less the time two readings and a lock wait can take, whatever
`--poll` says, so it never lets its own ticket expire.

## Dependencies

`--after ID` (on `request`, `acquire` or `run`) files a ticket that is placed only once entry
ID has ended, however it ended; `--after-ok ID` only once it has ended `ok`. Each takes one or
more ids, at most 16 in all: the ids `request`, `acquire` and `run` print (`g-` and 16 hex
digits; 8 is still accepted, for an entry an older script made), of a live ticket or hold or
of an entry that ended recently, never a holder or job name (another form exits 2, an
unknown id 7). Until its dependencies are met a ticket holds
no place in the queue: it blocks nobody and is passed over by every grant. Its TTL and
`--max-wait` still run, so keep polling it.

Every end records an outcome: `ok` (`run`'s command exited 0, or `release --outcome ok`),
`failed` (`run`'s command exited non-zero or by a signal, or `release --outcome failed`),
`released` (a plain `release`), `cancelled` (a ticket cancelled, expired, past its
`--max-wait` or ended, or a hold a signalled wait or `cancel` released unused), `reclaimed`
(the sweep dropped it) or `broken`. An `--after-ok` dependency that ends any way but `ok` ends the
ticket: its wait exits 13 with `dependency <id> ended <end>`, and a ticket filed `--after-ok`
that ticket ends the same way. An id that has left no outcome (an older script ended it, or
a hand edit removed it) counts as met for `--after` and as failed for `--after-ok`. So a
holder whose work succeeded releases with `--outcome ok` when a ticket may wait on it with
`--after-ok`; `run` does it for you.

A holder with a hold may file one ticket that names every hold it has, to queue its next job
before it lets go: `request --holder S … --after <its hold id>`. Its `wait` exits 7 (`release
<id> first`) while that hold lives: release, then wait.

While any queued ticket carries a dependency, met or not, the state is written in format 3,
which an older gpu-sharing script refuses (exit 9) until no such ticket is left; `status`
names the ticket.
Update every session and the host copy before the first `--after`: a request with
dependencies warns when an older script has written the state within the last day.

## Yielding at a break

`renew` also tells you when you are in the way. A job that renews between steps (a series
of runs, a server between requests) learns there whether to give the card up:

- **exit 10**: the ticket at the head of the queue is waiting on your hold, and could run
  if you released it;
- **exit 11**: that ticket filed `--preempt` at a strictly higher priority than yours, and
  your hold is `--preemptible`; or your preemptible hold was backfilled ahead of that ticket,
  which could run if you released.

On 10 or 11, release at your next safe break if your run allows; then ask again for your
next step, and it waits its turn. The lease is renewed either way, and nothing is ever
killed or released for you: a hold that keeps running past 11 is flagged `PREEMPTION
IGNORED` in `status` once `preempt_grace_min` (default 15) has passed, and the operator
decides. A ticket of lower priority than your hold never asks you to yield, a ticket still
waiting on its dependencies asks nothing, and a head that could not fit even if every hold
ended asks no one (`request` and `status` flag it `unservable`).

`--preemptible` (on `request`, `acquire` or `run`) offers your hold to a higher-priority
`--preempt` ticket; `--preempt` asks preemptible lower-priority holds in your way to yield
with 11, and plain holds still get 10. `--cost-note T` is printed on every shared grant
made beside your hold and in `status`, to say what co-running costs your job.

## Releasing, clean slots and inspecting the card

`release` of a hold reads the card just before it, ends the hold, closes the lock, and then
polls the reading for up to `--verify-timeout` seconds: exit 0 once the hold's memory has
left the card, exit 6 when it has not, naming what it still sees. Exit 6 is advice: the
release stands, nothing is recorded, and the next reading counts whatever is still there as
memory no hold accounts for, so free it at the app level. `run` ends its hold without this
check, since its exit code is the command's.

`--clean` asks for an exclusive slot in which the card starts empty, for a measurement
another job's memory would spoil: it is granted only on a card that passes `inspect`'s idle
test, and waits behind holds. When no hold is left and the card still is not idle (a
resident app no hold owns), it ends at once with exit 7 rather than block the queue: free
the resident app, then ask again.

`inspect` tells you what is on the card and whether it is idle; it is information, never a
grant — start GPU work only under a grant.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/gpu-sharing/scripts/gpu_share.py" inspect
```

It takes one reading and reads the state without the lock, and prints the view (sighted or
blind, and why), each listed app with its MiB and the hold it belongs to by ancestry (or
`unattributed`), memory the list does not show, the holds and tickets, each probe's result,
then the verdict and its evidence. A probe the host's `config.json` declares can vouch that
a resident app server is idle (`references/integration.md` § Probes). Blind, it shows memory
but not owners, and says so.

## From another machine

A session whose GPU host is another machine streams this script to the host over ssh, one
command at a time, and fetches a job's outputs back as a tar: `references/remote.md`, with
tunnels to a server on the host and the host copy that service units run. Host-side recipes
(the wrapper, service units, a runner across a series, an unattended watcher, a server
launcher, the one-lock rule) are in `references/integration.md`.

## Sharing beside a loaded job

A job never starts beside a running job of higher priority; a higher-priority job may start
beside lower-priority ones when memory fits. Jobs of equal priority share when memory fits.
A ticket held back this way waits until that hold ends, even when it would fit (`status`
names the hold).

Co-running beside a loaded holder needs every caller in the host's PID namespace: run the
script on the host itself (the ssh stream form in `references/remote.md`, or the host copy),
never from a container on the GPU host. A blind reading (inside a
container) counts every holder's loaded memory as unattributed, so a shared request beside a
loaded holder is refused. A caller in a container can still take an exclusive slot, or a
shared one on a quiet card.

On the host itself (a sighted reading), a shared request beside a loaded holder works when
that holder attached its job's PID (or used `run`): the job's memory then counts as its own
hold's (at the larger of its budget and its measured use), not as unattributed. A hold with no PIDs attributes nothing, so its job's memory
counts twice (its budget and the unattributed memory), and a shared request beside it can be
refused.

Every grant checks the VRAM reading (default an `nvidia-smi` memory query, configurable; never
utilisation, which reads high on an idle card). A failed reading grants nothing until it
works, unless the host config turns measurement off, and then every grant says `unmeasured`.

## Processes, overtime and recovery

PIDs are attached as the caller sees them, and only your own account's: a PID whose real
uid is not yours is refused (exit 7, `belongs to another account`). Run `attach` on the GPU
host; a caller inside a
container there records its own view (the PID's `NSpid` list and namespaces), which a check
from the host's own PID namespace resolves to the host's PID. A hold is reclaimed on proof
of death only: every recorded PID gone, reused by another process (its start time differs)
or exited. A PID that cannot be judged from where the command runs (another namespace,
`hidepid`) is unknown: it keeps the hold, and `status` says the operator decides.

Past its expected end a hold is shown as overtime in `status`, in every wait's output and on
`renew`, which still renews; from max(10 min, 25 % of the estimate) over it is breakable.
Neither ends anything by itself. `extend` moves your own expected end. The order of recovery
for someone else's hold is in `references/recovery.md`: ask the holder's session, then its
own stop path, and `kill` or `break` only on the operator's word, passing
`--operator-approved` only after the operator said yes to that one in this conversation.

## References

- `references/protocol.md`: the model, the lock and atomic writes, the sweep and what
  reclaim needs as proof, recorded processes across PID namespaces, `run`, `kill` and
  `break`, the grant pass and why it cannot deadlock, yield and preemption, dependencies
  and outcomes, the state's format and older scripts, readings and the memory no hold
  accounts for, clean slots, release verification, `inspect` and its verdicts, the
  soundness of each mode, clocks and defaults.
- `references/recovery.md`: overtime, stale and unknown holds, preemption ignored, what to
  put to the operator, and the order of recovery.
- `references/integration.md`: how a host's own tools plug in: the wrapper, service units
  (one job per unit; one run of a series), a runner across a series and its yield at a
  break, an unattended watcher, a server launcher, the one-lock rule, what chat handover
  becomes; § Probes, the contract of an `inspect` probe and a generic example.
- `references/remote.md`: a session on another machine: the ssh stream form, outputs kept
  on the host and fetched as a tar, tunnels stopped only by their saved PID, the host copy.
- `assets/config.example.json`: the host config's keys, with their defaults.
