# Long-running work

The one home of the rule for work an agent starts itself and then waits on: a command run
with the Bash tool's `run_in_background`, a `nohup`, `setsid` or `&` start, a detached shell
chain, a build, test or training job that outlives one tool call. It applies to the
orchestrator's own runs (the checks at Land) and to every agent a brief sends off to start
such work. It does not replace the harness's own notices: a background agent, or a
`run_in_background` command whose job runs in that command's foreground, needs no watcher
of yours, since the harness reports when it finishes
(https://code.claude.com/docs/en/tools-reference). A job detached inside such a command
(`nohup … &`, `setsid`) is another matter: the notice fires when the launcher returns, not
when the job ends, so that job needs the watcher below.

`agent-brief.md` and `review-brief.md` paste the block below, verbatim, into their
`## Long-running work` section, because each prompt must stand alone. SKILL.md § Step 5
(the checks at Land), the `librarian-mode` skill's `references/troubleshooting.md` and the
`implement` skill's Step 7 and its `references/worktree-orchestration.md` § Dispatch point
here. Change the rule here and nowhere else. `tests/test_long_running_work.py` holds the
block to its parts and the pointers to this file.

## The rule

```
This applies to work you start that outlives one tool call: a command run with the Bash
tool's `run_in_background`, a `nohup`, `setsid` or `&` start, a detached shell chain, a
build, test or training job. It does not replace the harness's own completion notices
(https://code.claude.com/docs/en/tools-reference), but such a notice covers a job only
when the job runs in that command's foreground: for a job detached inside the command
(`nohup … &`, `setsid`) it fires when the launcher returns, so that job needs the
PID-and-EXIT-line watcher below.

1. A wait or watcher fires on every way the work can end — success, failure, a crash, a
   kill. Wait on the process itself, never only on a marker the job writes when it
   succeeds: a job that dies early never writes it. Record the PID with `$!` when you
   start the job. A later tool call cannot `wait` on it (it is not a child of that
   shell), so poll it with `kill -0 "$PID"` or `[ -d /proc/$PID ]`; once it is gone,
   take the exit code from the job's EXIT line (rule 3). A dead PID with no EXIT line
   means the job was killed, and is reported that way. From rule 6's watcher, a STALLED
   line means act on the stall (rule 6), and a STILL RUNNING line, with no STALLED, means
   the bound was reached with the job alive and still writing: watch it again; it was not
   killed.
2. When it ends, report the exit status and the tail of the log, whether the work
   succeeded or failed.
3. A detached shell chain runs under `set -euo pipefail`, with LOG set before the traps
   (under `set -u` an unset LOG fails the trap), and with an EXIT trap that writes a
   final line carrying the exit code, plus signal traps so a stopped chain records its
   real status:
   trap 'rc=$?; echo "EXIT $rc" >> "$LOG"' EXIT
   trap 'exit 129' HUP; trap 'exit 130' INT; trap 'exit 143' TERM
   A SIGKILL or an OOM kill runs no trap, so it leaves no EXIT line; rule 1 reads that.
4. Syntax-check a generated script with `bash -n` before you detach it. That catches a
   syntax error and nothing else; it is not a watcher.
5. Never edit a script while it is running. Bash reads a script from its file a piece at
   a time, so an edit in place shifts the bytes under the running shell. Write a new file
   instead, or have the running script exec a separate file per stage.
6. Bound every wait, with a heartbeat: if the log has stopped growing for a set time,
   treat the work as stalled and act (read the log, check the process, report). Never
   wait indefinitely. One watcher that fires on exit, kill, stall or timeout, run with
   `run_in_background` (PID and LOG exported, the bound and the stall time yours to set):
   timeout 4h bash -c 'last=-1; idle=0; while kill -0 "$PID" 2>/dev/null; do
     s=$(stat -c %s "$LOG"); if [ "$s" = "$last" ]; then idle=$((idle+60));
     else idle=0; last=$s; fi; [ "$idle" -ge 1800 ] && { echo STALLED; exit 3; };
     sleep 60; done'; rc=$?
   [ "$rc" -ne 3 ] && kill -0 "$PID" 2>/dev/null && echo "STILL RUNNING (bound reached)"
   tail -n 50 "$LOG"; grep '^EXIT' "$LOG" || echo "no EXIT line"
   Pass the Bash tool's `timeout` at least as long as the watcher's bound. In an
   unattended session (a `-p` run, an Agent SDK application, a CI job, a cloud session)
   the harness stops a background command at a time limit: 30 minutes by default, 10 in
   a `-p` run given a text prompt, and at most 2 hours whatever `timeout` you pass
   (https://code.claude.com/docs/en/tools-reference#time-limit-for-background-commands).
   There, keep the bound and the stall window under that limit, and when the harness
   stops the watcher, run it again.
7. Never match a process with `pgrep -f` or `pkill -f` on a pattern that appears in your
   own command line: it matches the command doing the matching. Use the PID you recorded.
```

## Why

From a real run: an agent started a detached shell chain and waited for the success marker
its last stage would write. The chain died early, so the marker never came, and the agent
kept waiting on it for hours while the GPU sat idle. The chain died because
the agent edited its script in place while bash was still running it, which ended in an
unexpected end of file; rule 5 forbids that edit. What would have caught it is rule 1: a
watcher on the process fires on that death as on any other, and rule 2 puts the log's tail
in front of the agent at once. `bash -n` (rule 4) would not have caught it: the script was
valid before the edit.
