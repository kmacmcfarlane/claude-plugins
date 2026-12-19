#!/usr/bin/env bash
# The test harness of integration.md's watcher recipe: it supplies the recipe's job source
# and job, then runs the recipe (extracted from integration.md by its marker, with its
# placeholders filled by the test) as the watcher itself. Environment:
#   WATCH_DIR   a scratch folder: pending holds the job names waiting, one per line; each
#               job that runs writes ran.<job> with what it saw of its own hold
# Usage: watcher.sh <filled recipe file>
set -u
pending="$WATCH_DIR/pending"

next_job() {  # the first pending job, or nothing
  [ -s "$pending" ] && head -n 1 "$pending"
  return 0
}

run_job() {  # one job: wait (bounded) to see itself attached, record that, leave the queue
  local job=$1 me=$BASHPID seen=no
  for _ in $(seq 50); do
    if gpu_share status --json | tr -d ' \n' | grep -q "\"pid\":$me,"; then seen=yes; break; fi
    sleep 0.1
  done
  echo "attached=$seen pid=$me" > "$WATCH_DIR/ran.$job"
  sed -i 1d "$pending"
}

source "$1"
