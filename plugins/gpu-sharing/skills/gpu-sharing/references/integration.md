# Integration: plugging a host's own tools in

How a GPU host's own tools work with `gpu_share.py`: a job under the wrapper, service
units, a runner across a series, an unattended watcher, a server launcher, the one-lock
rule, and `inspect`'s probes. The commands are in SKILL.md; the model, in `protocol.md`; a
session on another machine, in `remote.md`.

Every recipe here runs **on the GPU host**, in its own PID namespace (not in a container
there), since `attach` records PIDs as the caller sees them. The script is reached one of
two ways, both with an absolute path:

- by `<plugin root>`, the absolute path the gpu-sharing SKILL.md's **Plugin root** line
  gives once the skill is loaded, taken in a guard that refuses anything else (so a root
  left unfilled, or a relative one, never runs a file of that name from the working
  directory). The shell recipes define it once as a function:

  ```bash
  gpu_share() { R="<plugin root>"; case $R in /*) python3 "$R/skills/gpu-sharing/scripts/gpu_share.py" "$@";; *) echo "plugin root not absolute: $R" >&2; false;; esac; }
  ```

- by `<host copy path>`, a copy of the script on the host that service units run directly,
  installed and refreshed by the operator (`remote.md` § The host copy).

Placeholders are in angle brackets; fill each with a plain value (no spaces where a unit
line takes it). The host's notes, never this plugin, record which units and launchers a host
runs and what values they use.

## The wrapper: one job, one hold

`run` acquires, starts the job, attaches itself and the job, and releases on any exit; it
exits with the job's own code once the job has started:

<!-- recipe: wrapper -->
```bash
R="<plugin root>"; case $R in /*) python3 "$R/skills/gpu-sharing/scripts/gpu_share.py" run --holder <you> --purpose "<what for>" --mode exclusive --vram <MiB> --est-min <minutes> --timeout 300 -- <command> <args>;; *) echo "plugin root not absolute: $R" >&2; false;; esac
```

Add `--detach` (before `--`) for a job that outlives the tool call, and watch the wrapper PID
it prints and the `EXIT` line of its log. Add `--tag <tag>` to give the job a folder for its
outputs in the state dir (`GPU_SHARING_OUT`), which `fetch` returns as a tar.

## Service units

### A unit that is one job

The unit takes its hold before it starts, records its main process, and releases after it
stops, by its own name (`%n`, systemd's specifier for the unit's name), so no hold id has
to be carried between the lines. The lines go in the unit's `[Service]` section, with
`Type=exec` (or `simple`) so `$MAINPID` is the job itself:

<!-- recipe: unit-one-job -->
```ini
ExecStartPre=<host copy path> acquire --holder unit:%n --purpose <purpose> --mode <mode> --vram <MiB> --est-min <minutes> --timeout 0
ExecStartPost=<host copy path> attach --holder unit:%n --pid $MAINPID
ExecStopPost=-<host copy path> release --holder unit:%n --verify-timeout 30
```

- **Not granted:** `acquire --timeout 0` exits 3 (another hold is in the way) or 4, the unit
  does not start, and systemd still runs `ExecStopPost`, where `release --holder` with no
  entry exits 0. Start the unit again later; a unit that should wait instead takes a
  `--timeout` below its `TimeoutStartSec=`.
- **Running:** the hold lives exactly as long as the main process; its children's memory
  counts, by ancestry, as the unit's hold's (at the larger of its budget and its measured
  use). A crash or an OOM kill of the whole unit leaves a
  hold whose PIDs are dead, which the next command reclaims.
- **Stopped:** `release` ends the hold and watches the memory leave the card for up to
  30 s, below systemd's default stop timeout. The `-` before the path makes its report-only
  exit 6 a log line, not a failed stop. It hides every other exit of that line as well,
  among them 8 (the state dir unusable, the config refused, the lock not taken) and 9 (the
  state in a newer format: a stale host copy, `remote.md` § The host copy): after a stop,
  read the line's output in the unit's journal, and `status` shows whether the hold is gone.
  A hold left behind holds only dead PIDs, and the next command that can use the state dir
  reclaims it.
- **Its outcome:** the plain `release` above records `released`, so a ticket filed
  `--after-ok` the unit's hold always ends with exit 13 (SKILL.md § Dependencies). A unit
  whose dependents need its success releases with the job's own result instead. systemd
  passes `ExecStopPost=` the unit's result in `$SERVICE_RESULT` and the main process's end in
  `$EXIT_CODE` and `$EXIT_STATUS`
  (https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html), and `$$` hands
  a literal `$` to the shell. The line below records `ok` only when the unit's result is
  `success` and the job exited 0. Any other end records `failed`, including a unit systemd
  failed (a start `timeout`, a `watchdog`) whose job still exited 0:

  ```ini
  ExecStopPost=-/bin/sh -c 'o=failed; [ "$$SERVICE_RESULT" = success ] && [ "$$EXIT_CODE" = exited ] && [ "$$EXIT_STATUS" = 0 ] && o=ok; exec <host copy path> release --holder "$$1" --outcome "$$o" --verify-timeout 30' sh unit:%n
  ```

  The holder name goes in as the shell's `$1`, never inside its code. systemd fills in `%n`
  and applies its quoting and C-style escapes
  (https://www.freedesktop.org/software/systemd/man/latest/systemd.unit.html § Specifiers,
  https://www.freedesktop.org/software/systemd/man/latest/systemd.syntax.html § Quoting); a
  unit name may contain `\` (an escaped instance name), so a name expanded inside the quoted
  body could change the shell code, and as its own word `unit:%n` is read the same way as in
  the `acquire` and `attach` lines.

### A unit that is one run of a series

When a series driver (below) owns the hold, a unit that is one of its runs never acquires or
releases: its job runs under the driver's hold through `run --id`, which attaches the
wrapper and the job, and detaches both at the end. The driver passes the hold id in the
unit's environment (for example `systemd-run --user --setenv=GPU_SHARING_HOLD=<hold> …`):

```ini
ExecStart=<host copy path> run --id ${GPU_SHARING_HOLD} -- <job> <args>
```

The job's output goes to the run log in the state dir's `runs/`, with its `EXIT` line.

## A runner across a series

A series of runs (a training schedule, a batch of evaluations) holds the card once, from the
first run to the last, so no one else starts in the gap between two runs. The driver owns
the hold, attaches its own PID, runs each run under it with `run --id`, and releases in its
EXIT trap, whatever ends it. While the driver lives the hold cannot be reclaimed between
runs; if the driver is killed, its PID dies and the next command reclaims the hold. It runs
on the GPU host: a driver on another machine cannot attach itself.

Three details keep the hold from going while a job still uses the card, from being left
behind, or from going to the wrong owner (the launcher below uses the same ones):

- Every step that can take long, the `acquire` and each run, starts in the background and
  the driver `wait`s for it, and `pid` names it. `gpu_share_bg` `exec`s the script in the
  background child, so `$!` is the script itself, not a shell around it that a signal would
  end alone. The traps are set before the first `acquire`.
- A TERM, INT or HUP sent to the driver alone ends it with 128 plus the signal's number
  (143, 130, 129), and its EXIT trap, which also runs on a fatal signal no trap names (USR1,
  ALRM, PIPE), first signals the step in flight and waits for it, then releases. An
  `acquire` signalled while it waits cancels its ticket, and one signalled after its grant
  releases the grant it has not reported; a run passes the signal to its job and ends only
  when the job has. So the hold never goes while a job still runs, and a hold granted as the
  driver is stopped is released too, with one window left: a signal in the instant between
  `acquire`'s last locked section and its printed answer can still leave a claimed hold
  behind, bounded by its lease (`protocol.md` § The grant pass, strict order).
- The traps are set before the id file is made, and each signal trap first ignores TERM,
  INT and HUP, so a second signal cannot cut the EXIT trap short and leave the file or the
  hold behind.
- The hold id comes from `acquire --json` (written to a file the driver alone uses), never
  from text; the EXIT trap reads it from that file too when the signal came before `H` was
  set. The driver releases by that id, so a second driver of the same name, refused at
  `acquire` (one entry per holder), releases nothing.

<!-- recipe: series-driver -->
```bash
#!/usr/bin/env bash
# One hold across a series of runs, owned by this driver, released on any exit.
gpu_share() { R="<plugin root>"; case $R in /*) python3 "$R/skills/gpu-sharing/scripts/gpu_share.py" "$@";; *) echo "plugin root not absolute: $R" >&2; false;; esac; }
gpu_share_bg() { R="<plugin root>"; case $R in /*) exec python3 "$R/skills/gpu-sharing/scripts/gpu_share.py" "$@";; *) echo "plugin root not absolute: $R" >&2; false;; esac; }  # only as `gpu_share_bg … &`: exec makes $! the script itself
hold_id() { python3 -I -c 'import json, sys; print(json.load(sys.stdin)["hold"]["id"])' 2>/dev/null; }  # the hold id in a --json answer, or nothing
outcome() { [ "$1" -eq 0 ] && [ -z "$failed" ] && echo ok || echo failed; }  # the series' end: ok only when it exits 0 and every run did
holder="<series name>"; H=; pid=; res=; failed=
trap 'rc=$?; [ -n "$pid" ] && kill "$pid" 2>/dev/null; [ -n "$pid" ] && wait "$pid" 2>/dev/null; [ -n "$H" ] || H=$(hold_id < "${res:-/dev/null}"); [ -n "$H" ] && gpu_share release --id "$H" --outcome "$(outcome "$rc")" >/dev/null; [ -n "$res" ] && rm -f "$res"' EXIT
trap 'trap "" TERM INT HUP; exit 143' TERM; trap 'trap "" TERM INT HUP; exit 130' INT; trap 'trap "" TERM INT HUP; exit 129' HUP
res=$(mktemp) || exit 1
take() {  # acquire in the background (a signal reaches it), then attach this driver
  gpu_share_bg acquire --json --holder "$holder" --purpose "<series>" --mode exclusive --vram <MiB> --est-min <minutes left in the series> --timeout <seconds> > "$res" & pid=$!
  wait "$pid" || { cat "$res" >&2; pid=; return 1; }
  pid=; H=$(hold_id < "$res") && [ -n "$H" ] && gpu_share attach --id "$H" --pid $$ >/dev/null
}
take || exit 1
for run in <runs>; do
  gpu_share_bg run --id "$H" -- <run command> "$run" & pid=$!
  wait "$pid" || { echo "run $run: exit $?" >&2; failed=1; }
  pid=
  gpu_share renew --id "$H" >/dev/null
  case $? in
    0) ;;
    10) gpu_share release --id "$H" >/dev/null; H=; take || exit 1 ;;  # yield at this break
    11) gpu_share release --id "$H" >/dev/null; H=; take || exit 1 ;;  # preempted: yield at this break
    12) echo "the series' hold is gone: stopping" >&2; H=; exit 1 ;;
    *) exit 1 ;;
  esac
done
```

**Yielding at a break.** Between two runs the driver calls `renew`. Exit 10 asks it to yield:
the ticket at the head of the queue could run if this hold gave way, so the driver releases,
and its next `acquire` waits its turn behind it. Exit 11 asks the same with more weight: a
higher-priority ticket filed `--preempt`, or the ticket this hold was backfilled ahead of
(`protocol.md` § Backfill), and this hold is `--preemptible` (add `--preemptible` to the
`acquire` line to offer it); the driver yields the same way, and one
that ran on would be flagged `PREEMPTION IGNORED` in `status` for the operator. A driver
whose runs must not be split can skip the release on 10; with no ticket waiting, `renew`
exits 0 and the driver keeps the card (`protocol.md` § Yield). Exit 12 means the hold is
gone (reclaimed or broken): stop starting runs under it.

**Its outcome.** The EXIT trap releases with `--outcome ok` when the driver exits 0 and every
run exited 0, and `--outcome failed` otherwise (a signal included), so a ticket filed
`--after-ok` the series' hold (SKILL.md § Dependencies) starts only after a clean series and
ends (exit 13) after a failed one. A yield is a plain release (outcome `released`), which an
`--after-ok` ticket counts as failed. A yield releases the series' hold and takes a new one
with a new id, so no hold id stands for the whole series once it may yield: a ticket that
must start after the series waits on the series by other means.

## An unattended watcher

A watcher that starts GPU jobs by itself (a renderer that picks up queued requests, a
sampler run on a schedule) takes a **shared** slot per job, never a standing hold: each job
runs under `run --mode shared --timeout 0`, which acquires, starts the job only on a grant,
attaches it, passes TERM, INT and HUP on to it, and releases on any exit. When the slot is
not granted at once (an exclusive hold, an exclusive request waiting ahead of it that the job
cannot be backfilled past, no room in the budget) `run` exits 3 or 4 before anything
starts, and the watcher sleeps and tries later. The watcher itself never calls `release`: a release by name from a second watcher of
the same name would end the first one's live slot. It never acts on a chat message, an ETA
or a quiet card. Each pass is bounded (`<most passes>`); run it from a timer rather than as
an endless loop.

<!-- recipe: watcher -->
```bash
#!/usr/bin/env bash
# One shared slot per job, through run; back off when not granted; never act on a chat message.
gpu_share() { R="<plugin root>"; case $R in /*) python3 "$R/skills/gpu-sharing/scripts/gpu_share.py" "$@";; *) echo "plugin root not absolute: $R" >&2; false;; esac; }
gpu_share_bg() { R="<plugin root>"; case $R in /*) exec python3 "$R/skills/gpu-sharing/scripts/gpu_share.py" "$@";; *) echo "plugin root not absolute: $R" >&2; false;; esac; }  # only as `gpu_share_bg … &`: exec makes $! the script itself
holder="<watcher name>"; backoff=<seconds>; passes=<most passes>; pid=; res=
trap '[ -n "$pid" ] && kill "$pid" 2>/dev/null; [ -n "$pid" ] && wait "$pid" 2>/dev/null; [ -n "$res" ] && rm -f "$res"' EXIT
trap 'trap "" TERM INT HUP; exit 143' TERM; trap 'trap "" TERM INT HUP; exit 130' INT; trap 'trap "" TERM INT HUP; exit 129' HUP
res=$(mktemp) || exit 1
for ((i = 0; i < passes; i++)); do
  job=$(<next job>) || break
  [ -n "$job" ] || break
  gpu_share_bg run --json --holder "$holder" --purpose "<job kind>" --mode shared --vram <MiB> --est-min <minutes> --timeout 0 -- <run job> "$job" > "$res" & pid=$!
  wait "$pid"; rc=$?; pid=
  grep -q '"ran": true' "$res" && continue  # the job ran in its slot; rc is the job's own
  case $rc in
    3|4) sleep "$backoff" ;;  # not granted now: back off, try later
    *) echo "watcher: run exit $rc before any job started; stopping for the operator" >&2; exit "$rc" ;;
  esac
done
```

`<next job>` prints the next job waiting (nothing when none is); `<run job>` is the
executable that runs one. `"ran": true` in `run`'s JSON tells a job that ran (its exit code
is then the job's own, whatever it is) from a slot not granted. The job is attached, so its
memory counts as its own hold's (at the larger of its budget and its measured use), and a
shared request beside it from another session is judged correctly. The job runs in the background and the watcher `wait`s for it, so a
signal sent to the watcher alone (a fatal one no trap names included) is passed to `run`
from its EXIT trap, and `run` stops the job before it releases. A second watcher with the same name is refused by `run` (exit 7, one entry per
holder) and leaves the first one's slot alone.

## A server launcher

An app server (an LLM server, an image server) holds the card while it is up. Its launcher
takes the hold first, starts the server, attaches it, and releases when the server stops;
stopping the server is how the card is given back. It is built like the series driver:
traps set before the `acquire`, the `acquire` and the server in the background, the hold
released by the id from `acquire --json`, never by name. A server that reserves most of the card
when it starts declares that whole reservation as its `--vram`, not what one request uses.

<!-- recipe: launcher -->
```bash
#!/usr/bin/env bash
# A server that holds the GPU while it is up; stopping it releases the hold.
gpu_share() { R="<plugin root>"; case $R in /*) python3 "$R/skills/gpu-sharing/scripts/gpu_share.py" "$@";; *) echo "plugin root not absolute: $R" >&2; false;; esac; }
gpu_share_bg() { R="<plugin root>"; case $R in /*) exec python3 "$R/skills/gpu-sharing/scripts/gpu_share.py" "$@";; *) echo "plugin root not absolute: $R" >&2; false;; esac; }  # only as `gpu_share_bg … &`: exec makes $! the script itself
hold_id() { python3 -I -c 'import json, sys; print(json.load(sys.stdin)["hold"]["id"])' 2>/dev/null; }  # the hold id in a --json answer, or nothing
outcome() { [ "$1" -eq 0 ] && echo ok || echo failed; }  # from the launcher's exit code: the server's, or 128+n on a signal
holder="<server name>"; H=; pid=; res=
trap 'rc=$?; [ -n "$pid" ] && kill "$pid" 2>/dev/null; [ -n "$pid" ] && wait "$pid" 2>/dev/null; [ -n "$H" ] || H=$(hold_id < "${res:-/dev/null}"); [ -n "$H" ] && gpu_share release --id "$H" --outcome "$(outcome "$rc")" >/dev/null; [ -n "$res" ] && rm -f "$res"' EXIT
trap 'trap "" TERM INT HUP; exit 143' TERM; trap 'trap "" TERM INT HUP; exit 130' INT; trap 'trap "" TERM INT HUP; exit 129' HUP
res=$(mktemp) || exit 1
gpu_share_bg acquire --json --holder "$holder" --purpose "<server> up" --mode exclusive --vram <MiB of its whole reservation> --est-min <minutes up> --timeout <seconds> > "$res" & pid=$!
wait "$pid" || { rc=$?; pid=; exit "$rc"; }
pid=; H=$(hold_id < "$res") && [ -n "$H" ] || exit 1
<server command> & pid=$!
gpu_share attach --id "$H" --pid "$pid" >/dev/null || exit 1
wait "$pid"; rc=$?; pid=; exit "$rc"
```

Stop the server with TERM to the launcher (or `systemctl stop` when the launcher is a
unit's main process): its EXIT trap stops the server, waits for it, and releases, with
`--outcome ok` when the launcher exits 0 (the server exited 0) and `--outcome failed`
otherwise. A server stopped through its launcher by a signal ends `failed`, so a ticket
that should start after the server whatever its end names it with `--after`, not
`--after-ok`. Before stopping a server someone may be using, ask whether it is idle by its own signal, the probe
the host declares (§ Probes), which `inspect` runs:

```bash
R="<plugin root>"; case $R in /*) python3 "$R/skills/gpu-sharing/scripts/gpu_share.py" inspect;; *) echo "plugin root not absolute: $R" >&2; false;; esac
```

The idle verdict is information for that decision, never a grant to start GPU work.

## One lock

Every GPU user on the host goes through the one state dir: training, samplers, renders, and
the servers and routers that keep models loaded, each with a hold for the memory it may
use. No tool keeps a lock of its own beside it: two locks can each say yes to the same free
memory. Every caller uses the same `--dir` (or `GPU_SHARING_DIR`, or the default), and
`status` prints the instance id, so two callers can check they share one protocol. Take
the GPU hold before any app-level resource (a model server's own queue, a port, a dataset
lock) and release in the reverse order, so no caller holds one while it waits for the other.

## From chat handover

The messages sessions used to send become commands:

| The message | Now |
|---|---|
| "can I have the card?" | `acquire` (or `run`) with a timeout; the queue answers |
| "how long will you be?" | `status`: each holder's expected end, in host time and minutes |
| "I'm done, it's yours" | the holder's `release` (or `run`'s exit); the next waiter is granted |
| "are you still using it?" | `status`: its PIDs alive or dead, its lease, overtime |
| "please stop" | `recovery.md`: the holder's session first, the operator for a break or a kill |

## Probes

A probe tells `inspect` whether one resident app, typically an app server that keeps a model
loaded between jobs, is idle by that app's own signal: its queue is empty, no request is
being served. Without one, a resident app above 256 MiB makes the verdict `busy`, since
memory alone cannot tell a loaded, idle server from one at work. A probe only informs the
report: no grant, sweep or release reads its result.

**The contract.**

- It is an executable on the GPU host, named by an absolute path in `cmd` (an argv list; no
  shell runs it, so no pipes or variables in `cmd` itself: put them in the script).
- It exits 0 when the app is idle, 1 when it is busy, and anything else when it cannot tell
  (the app does not answer, the answer cannot be parsed). A timeout, a crash or a failed
  start is `unknown`, never idle.
- Its first output line is shown as evidence: say what it saw, in a few words.
- It answers within `timeout_s` (default 5 s, at most 60): past it, it is killed with its
  process group. All of one `inspect`'s probes share 60 s. It reads nothing from stdin.
- `pid_file` names the file holding the app's own PID, as the GPU host sees it. The probe
  covers that process and every app below it; a probe with no `pid_file` covers nothing and
  is shown only as evidence. An app server whose PID file holds a PID from inside a
  container covers nothing when `inspect` runs on the host: point `pid_file` at a file with
  the host's PID, or leave the verdict `busy`.
- `config.json` must belong to the user running the script and be neither group- nor
  world-writable, or every command refuses it (exit 8) and `inspect` runs nothing from it:
  the config names commands run as that user, so only that user may write it. A umask of
  002, the default on Fedora and some other distributions, makes a new file 664, and a file
  written and then chmod'ed is open to others in between: write it under `umask 077`, or
  write a new file with mode 600 beside it and rename it over `config.json`.
- The probe's program is resolved through every symlink; the real file must belong to the
  user or root and be writable by neither group nor others, and so must every folder above
  it up to `/` (a root-owned sticky folder such as `/tmp` excepted), and every folder a
  symlink on the way sits in, and each such link must belong to you or root. A script's
  `#!` interpreter is held to the same rule: name
  it by its absolute path (`#!/bin/sh`), not through `/usr/bin/env`, whose `PATH` lookup
  is not checked. That checked real file is what runs. Keep probes in a folder only you or
  root can write, such as one in your home that is `0700` or `0755`. An interpreter (or
  `nvidia-smi`, for the reading commands) that belongs to a third account, neither root nor
  you, is refused: copy it into a folder of your own and name the copy, or, for the
  readings, set `measure: false`. A program of yours or root's that you cannot read
  (exec-only) is accepted, with a note that its `#!` line went unchecked; it needs no copy.
  `binfmt_misc` handlers and a program's dynamic loader and libraries are not checked.
- The `pid_file` must be no older than the process it names (written when the app started),
  belong to the user or root, writable by neither group nor others, not be a symlink, and
  sit below folders only you or root can write, or it covers nothing.

**A generic example.** The host's `config.json`, with placeholders in angle brackets:

```json
{"probes": [{"name": "<app server>", "cmd": ["<absolute path>/probe-idle"],
             "pid_file": "<absolute path>/<app server>.pid", "timeout_s": 5}]}
```

and a probe for an app server that reports its pending requests over a local HTTP
endpoint:

```sh
#!/bin/sh
# exit 0 idle, 1 busy, 2 cannot tell
n=$(curl -fsS --max-time 3 "http://127.0.0.1:<port>/<queue path>" | jq -e '.pending') || exit 2
if [ "$n" -eq 0 ]; then echo "queue empty"; exit 0; fi
echo "$n requests pending"; exit 1
```

The endpoint, its path and its fields are the app's own; the host's notes, never this
plugin, record which app a host runs and how to ask it.
