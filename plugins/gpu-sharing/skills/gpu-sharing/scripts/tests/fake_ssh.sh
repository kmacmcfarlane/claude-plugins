#!/usr/bin/env bash
# A stand-in for ssh in the remote recipes' tests: no network, one known host.
#
# It parses its options as ssh does, then either runs the command words on "the host" the
# way sshd does (joined with spaces into one string and handed to a shell's -c, so the
# string is parsed again, as a remote login shell parses it), or, with -N, stands in for a
# tunnel: it runs until it is signalled. Environment:
#   FAKE_SSH_HOST   the one destination it serves; any other is refused (exit 255)
#   FAKE_SSH_LOG    a file it appends one line per call to: the destination and options
#   FAKE_SSH_BUSY   local ports a forward cannot bind (space-separated)
#   FAKE_SSH_HOME   the host's home: the command runs under `env -i` with only PATH and that
#                   HOME, as sshd starts it with the host's environment, never the caller's;
#                   a tunnel ends by itself once that folder is gone (the test's temp dir), so
#                   none outlives its test even when a test or a mutant never stops it
# Like ssh: without BatchMode=yes it would prompt, so it fails (exit 255, as a call with no
# terminal does); a forward that cannot bind ends it only with ExitOnForwardFailure=yes.
opts=() forwards=() tunnel=0
while [ $# -gt 0 ]; do
  case $1 in
    -o) opts+=("$2"); shift 2 ;;
    -o*) opts+=("${1#-o}"); shift ;;
    -L) forwards+=("$2"); shift 2 ;;
    -[bcDEeFIiJlmOpQRSWw]) shift 2 ;;
    -N) tunnel=1; shift ;;
    -[TtnfqvxXYAaCgKkMsV46]) shift ;;
    --) shift; break ;;
    -*) echo "fake ssh: unknown option $1" >&2; exit 255 ;;
    *) break ;;
  esac
done
host=$1; shift || true
[ -n "${FAKE_SSH_LOG-}" ] && printf 'host=%s tunnel=%s opts=%s\n' "$host" "$tunnel" "${opts[*]}" >> "$FAKE_SSH_LOG"
if [ -z "$host" ] || [ "$host" != "${FAKE_SSH_HOST-}" ]; then
  echo "fake ssh: Could not resolve hostname $host" >&2; exit 255
fi
has() { local o; for o in "${opts[@]}"; do [ "$o" = "$1" ] && return 0; done; return 1; }
if ! has BatchMode=yes; then
  echo "fake ssh: would prompt for a password (no BatchMode=yes)" >&2; exit 255
fi
if [ "$tunnel" = 1 ]; then
  for f in "${forwards[@]}"; do
    port=${f#*:}; port=${port%%:*}
    for b in ${FAKE_SSH_BUSY-}; do
      if [ "$b" = "$port" ]; then
        echo "fake ssh: bind [127.0.0.1]:$port: Address already in use" >&2
        has ExitOnForwardFailure=yes && exit 255
        echo "fake ssh: Could not request local forwarding." >&2
      fi
    done
  done
  while [ -d "${FAKE_SSH_HOME:?}" ]; do sleep 0.2; done
  exit 0
fi
[ $# -gt 0 ] || { echo "fake ssh: no command (an interactive login)" >&2; exit 255; }
exec env -i PATH="$PATH" HOME="${FAKE_SSH_HOME:?}" bash -c "$*"
