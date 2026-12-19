---
name: gpu-sharing
description: Share one GPU host between agent sessions through a leased lock and a strict-order queue — request, wait for, renew and release shared or exclusive GPU slots with VRAM budgets and bounded waits, run on the GPU host, never handed over by chat. Use before starting GPU work on a host other sessions also use (a training run, an LLM server, image renders), when the user says "GPU slot", "wait for the GPU", "is the GPU free", "take the GPU", "release the GPU", "gpu-sharing", or when a peer offers the card in a message. Not for picking hardware, or for a GPU only this session uses.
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

1. Start GPU work only under a grant you hold: exit 0 from `request`, `wait` or `acquire`. Never on an ETA, a chat message, or a quiet `nvidia-smi`.
2. Every wait is bounded: `--timeout` on each call, `--max-wait` overall; past it, ask the operator with the status lines. Never wait on a chat message.
3. Never request while you hold; release first. One entry, a hold or a ticket, per `--holder`.
4. Release on every way your work ends: release in the EXIT trap of the shell that runs the work, and renew the hold while it runs.
5. Kills and breaks of someone else's hold are the operator's decision; never `pkill`, `pgrep -f` or `killall`; never edit a running script.

## Setup, once per GPU host

The operator runs `init` on the GPU host; every other command refuses a missing state dir
rather than make one, so two sessions can never use two locks by accident.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/gpu-sharing/scripts/gpu_share.py" init
```

The state dir is `--dir`, else `GPU_SHARING_DIR`, else
`${XDG_STATE_HOME:-$HOME/.local/state}/gpu-sharing`, on a local filesystem of the GPU host
(a network mount is refused). An optional `config.json` there sets the host's values;
`assets/config.example.json` shows every key with its default. `config show` prints the
values in force and where each came from. `status` prints the state dir and its instance
id first, so sessions can check they share one protocol.

## Commands

Every command takes `--dir` and `--json` (one JSON object, with `exit`, `meaning` and
`next`). Durations are given as lengths, never clock times: the host's boot-time clock
decides every lease and wait. Every number must be finite and in range, or the command
exits 2: `--est-min`, `--max-wait` and `--timeout` up to one week, `--lease` 1 s to one day,
`--ttl` 90 to 1800 s, `--poll` 0.1 to 3600 s, `--priority` -100 to 100, `--vram` 0 or more
and never above what the card can grant. A ticket filed while the reading fails that turns
out larger than the card can grant is dropped at the next working reading (its wait exits
5), so it never holds the queue.

| Command | Does |
|---|---|
| `init` | makes the state dir, its lock file and an empty state, once |
| `request --holder S --purpose P --mode shared\|exclusive --vram MIB --est-min M [--job J] [--lease S] [--priority N] [--max-wait M] [--ttl S]` | queues a ticket and runs the grant pass: exit 0 `GRANTED` (the hold is yours), or exit 3 with the ticket id |
| `wait --ticket T --timeout S [--poll S] [--ttl S]` | polls until the ticket is granted (exit 0), the timeout passes (exit 3, ticket kept) or `--max-wait` does (exit 4, ticket cancelled); asking again about a hold already granted to T exits 0 |
| `acquire <request options> --timeout S [--poll S] [--keep-ticket]` | `request` then `wait`; at the timeout it cancels its ticket unless `--keep-ticket` |
| `renew --id H \| --holder S` | the lease heartbeat; exit 12 when the hold is gone; it also claims a hold granted to you that no wait has claimed yet |
| `release --id H \| --ticket T \| --holder S` | ends the hold, or cancels the ticket; `--holder` with no entry exits 0 |
| `status [--id H]` | the reading, holds, queue and what the next command would reclaim, read-only |
| `config show` | the values in force and their source |

A typical slot, the hold released whatever happens to the job:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/gpu-sharing/scripts/gpu_share.py" acquire --holder <you> --purpose "<what for>" --mode exclusive --vram <MiB> --est-min <minutes> --timeout 300
python3 "${CLAUDE_PLUGIN_ROOT}/skills/gpu-sharing/scripts/gpu_share.py" renew --holder <you>
python3 "${CLAUDE_PLUGIN_ROOT}/skills/gpu-sharing/scripts/gpu_share.py" release --holder <you>
```

Run the job only after the first line exits 0. Renew within each lease (default 10 min); a
hold with no renewal past its lease plus grace is reclaimed only on proof that its memory is
gone, and otherwise shown as stale to the operator. Read the queue at any time:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/gpu-sharing/scripts/gpu_share.py" status
```

`--holder` is the identity that waits and holds: one entry each. Two jobs that wait
independently use two names. `--vram` is the job's budget: what it may use at its peak, an
LLM server's whole reservation included. `--est-min` is shown to the queue as your expected
end; it is information for others, never permission.

## Exit codes

| Exit | Meaning | Next step |
|---|---|---|
| 0 | done; granted | - |
| 2 | usage error | - |
| 3 | not granted yet; still queued (`acquire` cancels its ticket unless `--keep-ticket`) | re-run `wait --ticket T` within the ticket's TTL, or back off |
| 4 | total wait (`--max-wait`) reached; ticket cancelled | ask the operator, with the holders and queue shown |
| 5 | unknown ticket or hold (expired, reclaimed, released or cancelled) | do not start or keep GPU work under it |
| 7 | refused by a rule | the rule's sentence |
| 8 | state dir missing, unusable or not writable, config refused, or the lock not taken in 10 s | fail closed; the operator |
| 9 | the state was written by a newer format | update the plugin |
| 12 | renew: your hold is gone | stop starting GPU work under it; it was reclaimed or released |

A timed-out wait prints each holder, its purpose and mode, its expected end in host time
and minutes from now, the queue and your place in it.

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

## Sharing beside a loaded job

Co-running beside a loaded holder needs every caller in the host's PID namespace: run the
script on the host itself, never from a container on the GPU host. A blind reading (inside a
container) counts every holder's loaded memory as unattributed, so a shared request beside a
loaded holder is refused. A caller in a container can still take an exclusive slot, or a
shared one on a quiet card.

In this version no command attaches a job's PIDs to its hold, so every hold's loaded memory
is unattributed even on a sighted reading: a shared request beside a loaded holder is
refused in every mode until attaching lands with a later version.

Every grant checks the VRAM reading (default an `nvidia-smi` memory query, configurable; never
utilisation, which reads high on an idle card). A failed reading grants nothing until it
works, unless the host config turns measurement off, and then every grant says `unmeasured`.

## References

- `references/protocol.md`: the model, the lock and atomic writes, the sweep and what
  reclaim needs as proof, the grant pass and why it cannot deadlock, readings and the memory
  no hold accounts for, the soundness of each mode, clocks and defaults.
- `assets/config.example.json`: the host config's keys, with their defaults.
