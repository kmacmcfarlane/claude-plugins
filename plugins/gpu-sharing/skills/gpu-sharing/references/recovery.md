# Recovery: overtime, stale and unknown holds

What to do when a hold looks stuck, and what to put to the operator. The commands are in
SKILL.md; why each state is what it is, in `protocol.md` § Processes and § Sweep.

Nothing here is automatic. The script reclaims a hold only on proof that its job is gone;
everything else waits for its holder or for the operator. Kills and breaks of someone else's
hold are the operator's decision, every time.

## What `status` can show

| State | What it means | Whose move |
|---|---|---|
| overtime | past its expected end, below the break threshold (max(10 min, 25 % of the estimate) over) | the holder: finish, or `extend` |
| overtime, breakable | past the break threshold | the holder first; then the operator |
| preemption ignored | a preemptible hold asked to yield (renew exit 11) that has run on past `preempt_grace_min` | the holder first; then the operator (§ The order) |
| backfill overran | a hold backfilled by its estimate has run past the head's expected start while that head still waits (`backfill_stop_min` stops further backfill) | the holder: finish, or release at the next safe break; then the operator (§ The order) |
| stale | a hold with no PIDs, its lease and grace passed, and memory still in use that no hold accounts for | the holder (`renew` or `release`); then the operator |
| a PID unknown | a recorded PID that cannot be judged from where the command ran: recorded in another PID namespace and checked from outside the host's, or `/proc` mounted `hidepid` | run `status` on the GPU host itself; then the operator |
| a PID dead | the next command reclaims the hold once every PID is dead | nobody |

An overtime hold is not wrong by itself: estimates are estimates. A hold whose PIDs are
alive is a job that is running.

## The order

1. **Ask the holder's session.** `status` names the holder and its purpose. Ask it whether
   the job is still doing useful work and when it ends; a job that is done but never
   released is the holder's to release.
2. **The holder's own stop path.** If the holder cannot answer, stop the job the way it was
   started: its service unit's stop, the app's own stop or unload, the series driver's own
   end. These leave the job's state consistent, and the hold is then released by the
   holder's trap or `run`, or reclaimed when its PIDs are gone.
3. **`kill`, on the operator's word.** Only for a recorded PID, `TERM` first. It checks the
   process is still the recorded one (start time, command-line digest, PID namespace) and
   signals through a pidfd; it never escalates. `--signal KILL` is a second decision for
   the operator, after `TERM` was given time.
4. **`break`, on the operator's word.** For a stale hold with no live PID: it drops the hold
   and runs the grant pass. It refuses while any recorded PID is alive or unknown: a break
   never ends a running job, so stop the job first (steps 1 to 3).

Never `pkill`, `pgrep -f` or `killall`: a pattern can match the wrong process, including
the one doing the matching. Never edit a script while it runs.

## What to put to the operator

A decision to kill or break carries the facts, so the operator can answer without looking:

- the hold: holder, purpose, mode, budget, how long it has held, and its expected end;
- why it looks stuck: overtime by how much, stale since when, or which PIDs are unknown and
  why;
- each recorded PID with its name and state (alive, dead, unknown), and for a `run`, its
  log and whether it has an `EXIT` line;
- what was tried: the holder's session asked (and its answer, or none), the stop path tried;
- what waits behind it: the queue's head and how long it has waited;
- the options: wait, `kill` with `TERM` (which PID), `break` (only when no PID lives), or
  decide later.

Pass `--operator-approved` only after the operator said yes to that one action in this
conversation. It is a speed bump, not a security boundary: anyone with the host account can
do what the account can.
