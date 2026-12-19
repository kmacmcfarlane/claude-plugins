# Integration: plugging a host's own tools in

How a GPU host's own tools work with `gpu_share.py`. The commands are in SKILL.md; the
model, in `protocol.md`.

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
  it up to `/` (a root-owned sticky folder such as `/tmp` excepted). That checked real file
  is what runs. Keep probes in a folder only you or root can write, such as one in your
  home that is `0700` or `0755`.
- The `pid_file` must be no older than the process it names (written when the app started),
  and belong to the user or root, writable by neither group nor others, or it covers
  nothing.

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
