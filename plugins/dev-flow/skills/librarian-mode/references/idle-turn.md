# Idle turn

Ready work is worked, not left waiting for the operator to notice it. This file holds the
detail behind SKILL.md's Idle turn rule: when it fires, the two tables, the dispatch, the
operator hold, and why a rate limit is not one.

## When it fires

A turn is **idle** when it would otherwise end — the Report is written, the request is
answered, or `start` has finished Rehydrate and passed the session-name gate
(`session-name.md`; a held gate is a wait on the operator, not an idle turn) — and no
background agent is in flight that can still produce work. A running implementer or
reviewer counts as in flight; an agent that returned `BLOCKED`, or an item waiting on the
operator's answer, does not. `status` never runs it: it is read-only.

A question to the operator does not make a turn busy: dispatch first, then close the turn
with the question — a numbered decision, never a modal (Intake step 3). The Report's
`decisions needed:` never waits on the queue, and the queue never waits on it.

## The tables

Gather from the store; never `ls` it by hand. `ls` reads open items only, and defaults to
`todo`, `doing`, `blocked` and `grooming`, leaving `parked` out by default (the
`work-items` skill's format reference, § Parked — its count shows on `wi prime`'s
`PARKED <n>` line); "open" below covers `parked` too. `wi needs-input` reads grooming,
parked and every other open status alike in one pass, so an unanswered `decision N:` on a
parked item still shows in Groom without a separate pass. Every command below exits 2 on
an empty result — read that as an empty table, not an error.

```bash
$WI ls --tag hold                    # active holds (closed ones drop out)
$WI ls --status blocked --plain      # blocked: operator, peers, holds — including a
                                     # legacy `blocked` item whose reason starts `PARKED`,
                                     # which predates the status (`wi migrate-parked
                                     # --apply` converts it)
$WI ls --status doing --plain        # the owner column marks your own
$WI ls --ready --plain               # ready, ranked
$WI needs-input --plain              # grooming items + unanswered decision N: lines,
                                     # open items and parked alike
$WI ls --dep <hold-id> --status todo,doing,blocked,grooming,parked --plain
                                     # the items a scoped hold holds, parked ones included
```

Print a `hold:` line first for each active hold, then two short tables, at most seven
rows each with `+N more` below. With the `operator-interaction:decisions` skill loaded,
Groom's `+N more` says the decisions block that closes the turn lists every open decision
with its recommendation (`+3 more — every open decision is in the list below`), so no
decision is cut off. Every item is named by its plain name and tag (SKILL.md § Report):
an item's own cell always carries its tag, and a later mention of an item the message has
already shown with its tag (a `next` cell, say) uses the name alone. The two tables
stack, since named rows no longer fit side by side:

```
hold: <plain name> (<tag>) — <scope>, until <end condition> ("<operator's words>"); holds <plain names (tags)>

Groom
| item                       | why                                             |
| flaky worktree test (ab12) | decision 46: <one line> — rec (b) → <effect>    |
| nightly export move (ef56) | blocked: operator review                        |

Work
| item                      | P | next                              |
| export fix (cd34)         | 1 | dispatch now                      |
| docs index rebuild (7890) | 2 | after the export fix (same files) |
| retry backoff (1a2b)      | 1 | after reset 14:05                 |
```

- **Groom** — items that need the operator: every row `wi needs-input` prints — a
  `grooming` item (its questions) or an unanswered `decision N:` line (no `answer N:`
  line with the same N in the same item; `answer N: <reply>`, `report.md` § The counter, is the
  only form it reads, so the librarian writes one whenever the operator answers) —
  plus `blocked` items with a reason that names the operator, which `needs-input`
  does not cover: including a free-text deferral such as "operator holding until
  spare time", which is not parked (below) and not a `hold` item.

  A decision's Groom row stays one line: its number, the `decision N:` question and its
  recommendation as the headline names it — `[recommended]` or an older mark, or a
  preference or authority label, read as the `work-items` skill's format reference,
  § Operator questions, lists them — one row per decision, never several folded into one
  row. With the `operator-interaction:decisions` skill loaded, the row ends with an
  effect at that skill's tag size, under about 10 words, read from the last card stored
  for N, its card record (`$WI show <id> --card N --json`; `decisions.md` § What the store
  records, **Reading a card**): the recommended option's own effect from the record's
  option, since the card has no card-level effect. The row already shows
  `rec (x)`, so the arrow follows that letter and the letter is not repeated: `— rec (b) →
  <effect>`. With no recommendation, each option's effect in a few words, `→ (a) …; (b) …`,
  from the options, never from a card-level effect. A legacy card (no `card:` line) gives
  the recommended option's effect from its option line, read as written, and never from the
  `impact:` line; a Groom row is no touch, so it never upgrades or backfills the card, and a
  card with no effect stored ends the row at its rec. It is read from the store since `wi
  needs-input` prints the headline only. A deferred one also shows its last `wake N:`,
  and stays a Groom row until the wake comes.
  With the `operator-interaction:decisions` skill loaded, a decision is put to the operator
  in full only when `decisions.md` § The Report's item 4 selects it (raised since the last
  Report, its wake come, not yet seen, after Rehydrate, a ⚠ one on first showing or to a
  cold reader, or raised by `expand`), in the decisions block that closes the turn, below
  the tables. It appears at most once in a message.

  A `hold` item is on the `hold:` line, not here. Items blocked on a peer or an external
  dependency are counted in one line under the table, not listed — except forwards
  (SKILL.md § Intake step 4, `forwarding.md`): each item blocked `forwarded to …`,
  `watching …` or `awaiting <repo> librarian` is named on one **forwards** line under the
  table, `forwards: <plain name> (<tag>) → <repo> <awaiting accept | watching <their id> | owner down>`,
  for as long as it waits. Before the tables, the Idle turn runs step 4's checks on them:
  a peer gone from ListAgents before it accepts, the silence bound, and a down owner now
  live, including an item blocked `operator: forward to <repo> owner down`, which is then
  sent and re-blocked `forwarded to <peer>, awaiting accept`. One that lands back leaves
  the line for a Groom row.
- **Work** — what can move without the operator:
  - ready items (`wi ls --ready`), minus held ones. `status: parked` items already never
    appear here — `--ready` leaves them out by itself (the `work-items` skill's format
    reference, § Parked) — so nothing else has to filter for them;
  - your own `doing` items with no agent in flight and no unanswered decision — an item
    handed off after a rate limit, or one whose decision the operator has since
    answered. dev-cycle claims before its Agent call, so these never show as ready.
  - **a foundation run**, as one row: its umbrella's. Every open phase item of an
    umbrella is folded into the umbrella's row, never a row of its own, and its decisions
    stay Groom rows. An umbrella (`foundation-phase`, its line `umbrella`) is
    **waiting**, never dispatched and never a resume row, while (a) any of its phase
    items holds an unanswered decision, (b) an open reopen of its series exists, or (c)
    its place is a phase step and its block reads `Driver: session`; its `next` then says
    `waiting (<decision N on <phase item> | reopen <plain name> | the session drives
    <phase>>)`, and a phase item under it is never dispatched. Otherwise the row's `next`
    is `dispatch now` or `resume`, and the dispatch runs the umbrella's record (the
    `dev-cycle` skill's Step 0.2). A reopen item (`reopen <what>`) is not a phase item:
    it is its own row and runs its own record.

  `next` says what happens to each row: `dispatch now`, `resume`, `after <plain name>`
  (a dependency or the same files; its tag too when the message has not yet shown that
  item with it), `after reset <time>` (a rate limit), or `held (<hold's plain name>)`
  (the `hold:` line above carries the hold's tag).

Nothing in either table: say so in one line and end the turn — that is a real idle.

**One-time migration of older replies.** Replies recorded before `answer N:` existed
take other forms — "decision 45 -> a", "OPERATOR <date>: decision 31 approved; 32 a",
"decision 14 ANSWERED", "- 43 → (a) …" — which `wi needs-input` cannot see, so their decisions
show as unanswered. The first time the Groom table runs on a store, read each item it
lists under `decision N:`; where the body already records the operator's reply, append
`answer N: <that reply> (migrated)` to the item and drop the row. After that pass, every
new reply is written as `answer N:` and no migration is needed again.

## The dispatch

Then, in the same turn, claim and dispatch the top Work rows through The cycle — a
`resume` row continues its own cycle from its handoff:

- **Rank order**: resumed items first, then `wi ls --ready` as printed.
- **File contention**: items whose Files in scope overlap run one at a time — the second
  waits for the first to land, because two worktrees editing the same file end in a
  merge conflict. Items with disjoint files run in parallel.
- **Dependency groups**: one message per group, as The cycle says; a later group starts
  only after everything it depends on has landed.
- **An active limit** (below) caps the tier and the number in flight.
- An item with no Files in scope yet is factored first (Factor), in the same turn.

The next idle turn — when these agents have landed and nothing else is in flight — prints
the tables again and takes the next rows.

## An operator hold

A hold is the operator telling the librarian to stop or slow dispatch: "pause this until
I go to bed", "nothing on fable today", "one agent at a time". Only it, and `start`'s
session-name gate while it waits (`session-name.md`), stops or caps the dispatch above.
It acts on new dispatch only: agents already in flight finish their cycle unless the
operator says otherwise. It is a request like
any other, so it becomes a work item — and that item is where the hold lives, so a
`/clear` or a compaction cannot lose it and the operator can always see why nothing is
moving.

**Recording it** — one `hold`-tagged item, kept `blocked` for as long as the hold stands.
Block it straight after `add`, before anything else: until it is blocked it is a P0 ready
item that a peer's `wi next --claim` could take.

```bash
$WI add "hold: <scope> until <end condition>" -t chore -p 0 --tag hold \
    --short-display-name "<scope> hold" \
    --desc "Operator <date>, verbatim: '<their words>'. Scope: <all dispatch | the items listed | a limit>. Ends: <end condition>." \
    --ref "operator <date>"
$WI block <hold-id> "HOLD: <scope> until <end condition>"
```

The short display name (`fable hold`, `one-agent hold`) never contains "until":
context-guard's rehydrate hook reads each HOLD line of a checkpoint manifest (the Holds
lines in `ending-the-session.md`) and takes its end condition from after the last
"until". Its length, and what each exit from `add` means, are as `intake.md` § Step 1
says.

It records three things:

- **The operator's words**, verbatim — the hold is theirs, not a paraphrase of it.
- **Scope**, one of:
  - `all dispatch` — nothing new goes out;
  - **named items** — each one depends on the hold, so it drops out of the ready queue
    by itself: `$WI block <held-id> --on <hold-id>`. List their ids in the hold's body
    too; the `hold:` line names them;
  - **a limit** that preserves quota — at most N agents in flight, no fable. A limit
    caps and does not stop: dispatch goes on inside it. It binds every dispatch while
    it stands — idle-turn dispatch, Intake, and every fix round (`cycle-bindings.md`
    § Hold). N counts every background agent in flight, implementers and
    reviewers alike: one item's implementer and reviewer never run at once, but a
    reviewer on one item and an implementer on another are two.
- **The end condition** — an event ("until the operator says bedtime"), a time ("until
  18:00"), or `until lifted` when the operator gave none; never invent one.

**A limit against a floor.** The operator's more recent instruction wins, but never
silently: when a limit caps below a floor a dispatch must meet — an item's `model:` pin
(a `model: fable` pin under "no fable"); the opus an item's `effort:` pin runs its
planners and implementers on, since its `-deep` files never run on sonnet (dev-cycle's
Step 2 rule 8, so a "sonnet only" limit clashes with every such dispatch); or the
reviewer's opus (dev-cycle's Step 2 rule 4, so a "sonnet only" limit clashes on every
review that is not a `review: self`) — that item is not downgraded: never a `-deep`
file on sonnet, and never the pin dropped for a lower file. It waits —
`next: held (<hold's plain name>)` — and the clash goes through the decision channel as
one `decision N:` on the item, carried under the next Report's `decisions needed`: keep
it waiting, lift the pin or loosen the limit, or exempt it from the hold.

Being `blocked`, the hold item never enters the ready queue and shows on `wi prime`'s
BLOCKED line; Rehydrate step 3 reads it explicitly with `$WI ls --tag hold`, since that
line lists only three blocked items. Every idle turn prints it on the `hold:` line.

**Lifting it** — on the end condition, or on the operator's word, close the item with
the reason. `wi done` closes a blocked item directly, keeps its HOLD reason on record,
and resolves the dependency every held item carries. Do not `wi unblock` it first: that
erases the reason and briefly makes the hold a ready P0 item.

```bash
$WI done <hold-id> --note "lifted: <operator's words, or the end condition met>"
```

A time-based end condition is lifted by the librarian at the first turn after it
passes, recorded the same way. Then the turn is an idle turn again, and dispatch resumes.

## A quota block is not a hold

A rate limit or an exhausted usage allowance is the harness saying *not yet*, not the
operator saying *stop*. Never open a hold for one, and never leave the queue idle after
it resets:

- **Fable unavailable**: as the `dev-cycle` skill's `references/model-routing.md`
  §§ Fallback, Fable cross-checks say. Meanwhile hand each waiting item off and take other
  work (The cycle).
- **Every tier limited**: hand each affected item off naming the limit and the reset
  time (`$WI handoff <id> --blocked "rate limit, resets <time>"`), say so in one line
  with the reset time, and resume dispatch at the first turn after the reset. The items
  stay `doing` and yours, so the Work table shows them as `after reset <time>` until
  then and `resume` after.
