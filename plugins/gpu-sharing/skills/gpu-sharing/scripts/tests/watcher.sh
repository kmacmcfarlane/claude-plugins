#!/usr/bin/env bash
# The test harness of integration.md's watcher recipe, in two modes.
#
#   watcher.sh <filled recipe file>   supplies the recipe's job source (next_job), then runs
#                                     the recipe as the watcher itself
#   watcher.sh job <name>             one job, as `run` starts it: it waits (bounded) to see
#                                     itself attached, records that, leaves the queue; with
#                                     WATCH_SLOW set it then runs until signalled and records
#                                     whether its slot was still held when it ended
# Environment:
#   WATCH_DIR     a scratch folder: pending holds the job names waiting, one per line; a job
#                 writes ran.<job>, and end.<job> when it ends on a signal
#   WATCH_SCRIPT  the script under test, for the job's status reads
set -u
pending="$WATCH_DIR/pending"

held() {  # does any hold carry this PID?
  python3 "$WATCH_SCRIPT" status --json | tr -d ' \n' | grep -q "\"pid\":$1,"
}

if [ "${1-}" = job ]; then
  job=$2 seen=no
  for _ in $(seq 50); do
    if held $$; then seen=yes; break; fi
    sleep 0.1
  done
  # ran.<job> is the test's readiness mark: with WATCH_SLOW the TERM trap is set before it
  # is written, so a signal sent once the mark is seen always finds the trap in place
  if [ -n "${WATCH_SLOW-}" ]; then
    trap 'sleep 0.5; if held $$; then r=held; else r=free; fi; echo "$r" > "$WATCH_DIR/end.$job"; exit 143' TERM
  fi
  echo "attached=$seen pid=$$" > "$WATCH_DIR/ran.$job"
  sed -i 1d "$pending"
  if [ -n "${WATCH_SLOW-}" ]; then
    for _ in $(seq 600); do sleep 0.1; done
  fi
  exit 0
fi

next_job() {  # the first pending job, or nothing
  [ -s "$pending" ] && head -n 1 "$pending"
  return 0
}

source "$1"
