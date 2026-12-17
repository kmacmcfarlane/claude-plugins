# Long-running work

The one home of the rule for work an agent starts itself and then waits on: a command run
with the Bash tool's `run_in_background`, a `nohup`, `setsid` or `&` start, a detached shell
chain, a build, test or training job that outlives one tool call. It applies to the
orchestrator's own runs (the checks at Land) and to every agent a brief sends off to start
such work. It does not replace the harness's own notices: a background agent or task the
harness reports on when it finishes needs no watcher of yours.

`agent-brief.md` and `review-brief.md` paste the block below, verbatim, into their
`## Long-running work` section, because each prompt must stand alone. SKILL.md § Step 5
(the checks at Land), the `librarian-mode` skill's `references/troubleshooting.md` and the
`implement` skill's Step 7 point here. Change the rule here and nowhere else.
`tests/test_long_running_work.py` holds the block to its parts and the pointers to this
file.

## The rule

```
This applies to work you start that outlives one tool call: a command run with the Bash
tool's `run_in_background`, a `nohup`, `setsid` or `&` start, a detached shell chain, a
build, test or training job. It does not replace the harness's own completion notices.

1. A wait or watcher fires on every way the work can end — success, failure, a crash, a
   kill. Wait on the process itself: the PID you recorded with `$!` and its exit code, or
   the harness's completion notice for a `run_in_background` command. Never wait only on
   a marker the job writes when it succeeds: a job that dies early never writes it.
2. When it ends, report the exit status and the tail of the log, whether the work
   succeeded or failed.
3. A detached shell chain runs under `set -euo pipefail`, with an EXIT trap that writes a
   final line carrying the exit code:
   trap 'rc=$?; echo "EXIT $rc" >> "$LOG"' EXIT
4. Syntax-check a generated script with `bash -n` before you detach it. That catches a
   syntax error and nothing else; it is not a watcher.
5. Never edit a script while it is running. Bash reads a script from its file a piece at
   a time, so an edit in place shifts the bytes under the running shell. Write a new file
   instead, or have the running script exec a separate file per stage.
6. Bound every wait, with a heartbeat: if the log has stopped growing for a set time,
   treat the work as stalled and act (read the log, check the process, report). Never
   wait indefinitely.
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
