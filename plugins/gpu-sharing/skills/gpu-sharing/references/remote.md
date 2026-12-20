# Remote use: a session on another machine

How a session whose GPU host is another machine uses `gpu_share.py` over ssh: the script
streamed to the host, outputs fetched back, tunnels to a server on the host, and the host
copy that service units run. The commands are in SKILL.md; the host-side recipes, in
`integration.md`.

Two placeholders, both filled by the session:

- `<inference-host>`: the ssh destination of the GPU host, as the operator's host notes name
  it (an alias from the session machine's ssh config). It is the only host these commands
  reach; this plugin never names a real one.
- `<plugin root>`: the absolute path the gpu-sharing SKILL.md's **Plugin root** line gives
  once the skill is loaded, taken in a guard that refuses anything else, so a root left
  unfilled, or a relative one, never sends a file of that name from the working directory.

A session on the GPU host itself needs none of this: it runs SKILL.md's commands as they
are, or a reference's guarded form:

```bash
R="<plugin root>"; case $R in /*) python3 "$R/skills/gpu-sharing/scripts/gpu_share.py" status;; *) echo "plugin root not absolute: $R" >&2; false;; esac
```

## The stream form

Nothing is installed on the host for a session's own use: the session's copy of the script
is streamed over ssh into `python3 -I -` there, which reads the whole script from stdin
before it runs, so the host always runs the session's version. Every argument is quoted with
`printf '%q '`, so the host's shell parses each back to the same single word: a purpose with
spaces, quotes, `;` or `$(…)` reaches the script as text and runs nothing. Define it once in
the shell that runs the commands:

<!-- recipe: stream -->
```bash
gpu_share_remote() { R="<plugin root>"; case $R in /*) ssh -o BatchMode=yes -o ConnectTimeout=30 <inference-host> "python3 -I - $(printf '%q ' "$@")" < "$R/skills/gpu-sharing/scripts/gpu_share.py";; *) echo "plugin root not absolute: $R" >&2; false;; esac; }
```

Then every command in SKILL.md runs the same way, against the host's state dir. ssh starts
the command with the host's own environment, not the session's: the script finds the default
state dir (`${XDG_STATE_HOME:-$HOME/.local/state}/gpu-sharing` on the host), and a host
whose state dir is elsewhere needs `--dir <host state dir>` on every command (the host's
notes say which):

```bash
gpu_share_remote status
gpu_share_remote acquire --holder <you> --purpose "<what for>" --mode shared --vram <MiB> --est-min <minutes> --timeout 60
```

- `BatchMode=yes` makes ssh fail at once (exit 255) where it would otherwise prompt for a
  password, a passphrase or an unknown host key, so an unattended call never hangs on a
  prompt; `ConnectTimeout` bounds the connection. Exit 255 is ssh's own failure: nothing
  ran on the host, and nothing was granted. (A job under `run` that itself exits 255 looks
  the same; `status` tells them apart.)
- The host's login shell parses the quoted words. Control characters in an argument need a
  bash login shell there (`%q` writes them as `$'…'`); the script strips them from what it
  stores in any case.
- `attach` takes PIDs as the host sees them, so a session here cannot attach its own
  processes: run GPU work on the host under `run`, which attaches itself and the job. A job
  that outlives the tool call runs with `--detach`: the call returns once the job is
  attached, the job keeps running after ssh disconnects, and `status --id <hold>` shows its
  wrapper PID and the `EXIT` line of its log.
- Co-running beside a loaded holder needs every caller in the host's PID namespace: this
  form qualifies, since the script runs on the host itself. A session inside a container on
  the GPU host uses this form too (with the host as `<inference-host>`), never the script
  inside the container, whose reading is blind.

## Outputs stay on the host

A job's outputs stay under the host's state dir, never pushed anywhere by the script.
`run --tag <tag>` makes `<state dir>/out/<tag>/` (owner-only) and gives the job its path in
`GPU_SHARING_OUT`; the job writes its outputs there. `fetch --tag <tag>` writes that folder to
stdout as a tar whose top entry is the tag's own folder, so it unpacks into `<tag>/`:

<!-- recipe: fetch -->
```bash
gpu_share_remote run --tag <tag> --holder <you> --purpose "<what for>" --mode shared --vram <MiB> --est-min <minutes> --timeout 60 --detach -- <command> <args>
gpu_share_remote status --id <hold>
gpu_share_remote fetch --tag <tag> > "<local dir>/<tag>.tar" && tar -xf "<local dir>/<tag>.tar" -C "<local dir>"
```

Fetch once the `EXIT` line is in the log; a fetch during the run returns what is there. The
tar holds folders and regular files only: no symlink, device or FIFO is followed or packed,
and it carries no owner names. It is bounded: at most 10000 files and folders, 32 folders
deep, and 1024 MiB (`--max-mib`, up to 16384). A tag over the bounds when `fetch` starts is
refused (exit 7) before any output; files that grow while they are read are cut to the
bounds. A failure part-way (the host's disk, a dropped connection) can still leave a
truncated `.tar` behind: it exits non-zero, so the `&&` above never unpacks it; delete it
and fetch again. Every folder and file is opened relative to the state dir's descriptor, never
through a symlink, and the tag is one plain name (letters, digits, `.`, `_`, `-`). `fetch`
takes no lock. The script never deletes a tag; whoever owns the outputs removes the folder
on the host once fetched.

## Tunnels to a server on the host

A server on the host (an app server's HTTP port, bound to the host's loopback) is reached
from the session machine through a local forward. The tunnel runs in the background with
`ExitOnForwardFailure=yes`, so it exits at once when the forward cannot be set up (the local
port is taken) instead of running without it, and `BatchMode=yes`, so it never waits on a
prompt. Its PID and its exact command line are saved when it is up, in a folder only you
can write (`<tunnel dir>`, for example `$XDG_RUNTIME_DIR/gpu-sharing-tunnels`, under the
per-user runtime folder; never a shared folder such as `/tmp` itself). Its parent must not
be writable by others either, or someone could rename the folder away and put their own in
its place between the check and its use. Both recipes refuse
a `<tunnel dir>` that is a symlink, not a folder, not yours, or writable by group or others,
since anyone who could write there could plant a PID and a command line and have the stop
signal one of your processes. The tunnel is stopped only by that PID, after the PID's
command line is checked against the saved one byte for byte: a PID reused by another process
is never signalled. These lines use `/proc`, so the session machine is Linux; `cmp` reads
the live command line through a pipe, since it may judge two files by their sizes alone and a
`/proc` file reports none.

<!-- recipe: tunnel-start -->
```bash
t="<tunnel dir>"; [ -e "$t" ] || [ -L "$t" ] || mkdir -m 700 "$t"
if [ -L "$t" ] || [ ! -d "$t" ] || [ ! -O "$t" ] || [ -n "$(find "$t" -maxdepth 0 -perm /022)" ]; then
  echo "tunnel dir $t refused: it must be a folder of yours that no one else can write" >&2; false
else
  ssh -o ExitOnForwardFailure=yes -o BatchMode=yes -o ConnectTimeout=30 -N -L 127.0.0.1:<local port>:127.0.0.1:<remote port> <inference-host> </dev/null >/dev/null 2>"$t/<name>.err" & p=$!
  sleep 3
  if kill -0 "$p" 2>/dev/null; then
    echo "$p" > "$t/<name>.pid"; cat "/proc/$p/cmdline" > "$t/<name>.argv"
  else
    wait "$p"; echo "tunnel <name> not up (exit $?): $(head -c 300 "$t/<name>.err")" >&2; false
  fi
fi
```

<!-- recipe: tunnel-stop -->
```bash
t="<tunnel dir>"
if [ -L "$t" ] || [ ! -d "$t" ] || [ ! -O "$t" ] || [ -n "$(find "$t" -maxdepth 0 -perm /022)" ]; then
  echo "tunnel dir $t refused: it must be a folder of yours that no one else can write" >&2; false
else
  p=$(head -c 16 "$t/<name>.pid")
  case $p in
    ''|*[!0-9]*) echo "no saved PID for tunnel <name>" >&2 ;;
    *) if cat "/proc/$p/cmdline" 2>/dev/null | cmp -s - "$t/<name>.argv"; then kill "$p"; else echo "PID $p is not the saved tunnel <name> (gone, or another process): nothing signalled" >&2; fi ;;
  esac
  rm -f "$t/<name>.pid" "$t/<name>.argv"
fi
```

Use the forward only once the server answers through it, and only under a grant: a tunnel
reaches a server, it is not a slot. Stop it when the work is done; it never stops by itself.

## The host copy

Service units on the host (`integration.md` § Service units) run a copy of the script there,
since a unit has no session to stream it. The operator installs it, and refreshes it after
each plugin update, with one guarded line that streams the script into a new file and
renames it over the old, so a running unit keeps the version it started with:

```bash
R="<plugin root>"; case $R in /*) ssh -o BatchMode=yes -o ConnectTimeout=30 <inference-host> "umask 077 && cat > '<host copy path>.new' && chmod 700 '<host copy path>.new' && mv '<host copy path>.new' '<host copy path>'" < "$R/skills/gpu-sharing/scripts/gpu_share.py";; *) echo "plugin root not absolute: $R" >&2; false;; esac
```

`<host copy path>` is an absolute path with no `'` in it (the host's shell reads it inside
single quotes), in a folder only the operator's
account can write. A stale copy is caught only while the state is in a format newer than its
own: while any queued ticket carries dependencies (`protocol.md` § Versions), the old copy
refuses with exit 9 (update the plugin), and the refresh above is the fix. At other times
nothing refuses it: it shares the one state dir safely, but grants and answers by its own,
older rules (no priority gate or yield signals, say, if it predates them), so refresh it
after every plugin update rather than waiting for an exit 9.
